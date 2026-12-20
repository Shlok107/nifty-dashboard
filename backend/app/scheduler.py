"""In-process jobs: refresh, 15:45 archive, 07:55 warm-up and the 08:00 brief with catch-up."""

import logging
from datetime import datetime, time, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from . import clock
from .brief import send
from .pipeline import Pipeline

log = logging.getLogger(__name__)
CATCH_UP = timedelta(hours=3)
TICK_SECONDS = 15


def brief_due(settings, state: dict, now: datetime) -> bool:
    """True from BRIEF_TIME for three hours, until today's brief is out."""
    start = clock.at(now.date(), time(*settings.brief_hour_minute))
    return (
        settings.brief_enabled
        and settings.smtp_ready
        and start <= now < start + CATCH_UP
        and (settings.brief_days == "daily" or clock.is_trading_day(now.date()))
        and state.get("last_brief_sent_date") != now.date().isoformat()
    )


class Scheduler:
    def __init__(self, pipeline: Pipeline) -> None:
        self.p = pipeline
        self._sending = False
        self._gave_up: str | None = None  # a restart tries again, for example after fixing the password
        self.jobs = AsyncIOScheduler(
            timezone=clock.IST, job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": None}
        )

    def start(self) -> None:
        hour, minute = self.p.s.brief_hour_minute
        warm = (hour * 60 + minute - 5) % 1440
        # Timers pause while a laptop sleeps. A short tick that checks the wall clock catches up within seconds.
        self.jobs.add_job(self.tick, IntervalTrigger(seconds=TICK_SECONDS), id="tick", next_run_time=clock.now())
        self.jobs.add_job(
            self.archive,
            CronTrigger(day_of_week="mon-fri", hour=15, minute=45, timezone=clock.IST),
            id="archive",
            misfire_grace_time=3600,
        )
        if self.p.s.brief_enabled:
            self.jobs.add_job(
                self.warm_up,
                CronTrigger(hour=warm // 60, minute=warm % 60, timezone=clock.IST),
                id="warm_up",
                misfire_grace_time=240,
            )
            self.jobs.add_job(
                self.send_brief,
                CronTrigger(hour=hour, minute=minute, timezone=clock.IST),
                id="brief",
                misfire_grace_time=int(CATCH_UP.total_seconds()),
            )
        self.jobs.start()

    def stop(self) -> None:
        self.jobs.shutdown(wait=False)

    def next_runs(self, now: datetime) -> dict[str, datetime | None]:
        runs = {job.id: job.next_run_time for job in self.jobs.get_jobs() if job.id in ("archive", "warm_up")}
        if self.p.built_at:
            runs["refresh"] = max(now, self.p.built_at + timedelta(seconds=clock.poll_interval(now)))
        # brief_status also skips holidays when BRIEF_DAYS=trading_days
        return runs | {"brief": self.p.brief_status(now).next_run_ist}

    async def tick(self) -> None:
        now = clock.now()
        if self._brief_wanted(now):
            # its own job, so retries that wait minutes never hold up the refresh
            self.jobs.add_job(self.send_brief, id="catch_up", replace_existing=True)
        last = self.p.built_at
        # a clock that was set back must not stop the updates
        if last is None or not timedelta(0) <= now - last < timedelta(seconds=clock.poll_interval(now)):
            await self.p.build()

    async def warm_up(self) -> None:
        await self.p.build(force=True)

    async def archive(self) -> None:
        """Every build after 15:45 files the day's row. This one makes sure that a build happens then."""
        if clock.is_trading_day(clock.now().date()):
            await self.p.build(force=True)

    def _brief_wanted(self, now: datetime) -> bool:
        return (
            not self._sending
            and self._gave_up != now.date().isoformat()
            and brief_due(self.p.s, self.p.store.state(), now)
        )

    async def send_brief(self) -> None:
        now = clock.now()
        if not self._brief_wanted(now):
            return
        self._sending = True
        try:
            await send.deliver(self.p)
        except send.AlreadySent as e:
            log.info("%s", e)
        except send.SendFailed as e:
            self._gave_up = now.date().isoformat()
            log.error("Morning brief failed: %s", e)
        finally:
            self._sending = False
