"""The brief's content, the sending rules and the schedule. Nothing here talks to a real mail server."""

import asyncio
import os
import smtplib
import socket
from datetime import datetime, timedelta
from email import message_from_bytes, policy
from pathlib import Path

import pytest
import time_machine
from aiosmtpd.controller import Controller
from aiosmtpd.smtp import AuthResult
from fastapi.testclient import TestClient

from app import clock
from app.brief import __main__ as cli
from app.brief import send
from app.brief.build import build_brief, num, signed
from app.brief.render import render
from app.main import app
from app.pipeline import Pipeline
from app.scheduler import Scheduler, brief_due
from app.settings import get_settings
from app.store import Store

GOLDEN = Path(__file__).parent / "brief.txt"
MONDAY = datetime(2026, 12, 21, 8, 0, 5, tzinfo=clock.IST)
DAY = "2026-12-21"


@pytest.fixture
def mail(monkeypatch):
    """Complete SMTP settings plus a recorder in place of the network."""
    for key, value in {
        "SMTP_USER": "sender@example.com",
        "SMTP_PASSWORD": "top-secret-pw",
        "SMTP_HOST": "127.0.0.1",
        "EMAIL_TO": "one@example.com, two@example.com",
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    sent = []
    monkeypatch.setattr(send, "transmit", lambda s, msg: sent.append(msg))
    monkeypatch.setattr(send, "RETRY_MINUTES", (0, 0, 0))
    return sent


@pytest.fixture
def pipeline(settings):
    s = get_settings()
    return Pipeline(s, Store(s.data_dir))


@pytest.fixture
def monday():
    with time_machine.travel(MONDAY, tick=False):
        yield


# ---------- content ----------


async def test_text_version_matches_the_golden_file(pipeline, monday):
    """To accept a deliberate change: delete brief.txt, run once, and read the new file."""
    text, html = render(build_brief(await pipeline.build()))
    if not GOLDEN.exists():
        GOLDEN.write_text(text, encoding="utf-8", newline="\n")
        pytest.fail("wrote a new golden file; read it, then run again")
    assert text == GOLDEN.read_text(encoding="utf-8")
    assert html.lstrip().startswith("<!DOCTYPE html>") and html.rstrip().endswith("</html>")
    assert "<script" not in html and "SEBI" in html and "SEBI" in text


async def test_subject_and_weekend_edition(pipeline):
    with time_machine.travel(MONDAY, tick=False):
        weekday = build_brief(await pipeline.build())
    assert weekday.subject == "Nifty 50 Morning Brief · Mon 21 Dec 2026 · Range · Bias +55 · Simulated data"
    assert weekday.calendar_title == "Today's calendar (IST)"
    with time_machine.travel(MONDAY - timedelta(days=1), tick=False):
        sunday = build_brief(await pipeline.build())
    assert sunday.calendar_title == "The week ahead (IST)" and sunday.calendar
    assert "Nifty this week" in [f.label for f in sunday.headline]


async def test_banner_is_honest(pipeline, monday):
    snap = await pipeline.build()
    for m in snap.modules:
        m.meta.mode, m.meta.source, m.meta.partial, m.meta.is_stale = "live", "yahoo", [], False
    assert build_brief(snap).mode == "Live"
    snap.modules[4].meta.partial = ["India 10Y yield: simulated"]
    mixed = build_brief(snap)
    assert mixed.mode == "Partly simulated" and "India 10Y yield: simulated" in mixed.mode_detail
    snap.modules[4].meta.partial = []
    snap.modules[3].meta.mode = "cached"
    assert build_brief(snap).mode == "Partly cached"
    assert "Simulated data" not in build_brief(snap).subject


async def test_headlines_are_escaped_and_links_kept_safe(pipeline, monday):
    snap = await pipeline.build()
    snap.modules[7].data.news[0].title = '<img src=x onerror="alert(1)">'
    snap.modules[7].data.news[0].impact = "High"
    brief = build_brief(snap, "javascript:alert(1)")
    _, html = render(brief)
    assert "<img" not in html and "&lt;img" in html and "javascript:" not in html


def test_numbers():
    assert [num(v) for v in (1234567.891, -999, 0, None, -0.001)] == ["12,34,567.89", "−999.00", "0.00", "n/a", "0.00"]
    assert [signed(4126, 0, " cr"), signed(-0.5), signed(0.001)] == ["+4,126 cr", "−0.50%", "0.00%"]


# ---------- sending ----------


async def test_sends_once_per_day(pipeline, mail, monday):
    pipeline = Pipeline(get_settings(), pipeline.store)
    await send.deliver(pipeline)
    assert pipeline.store.state()["last_brief_sent_date"] == DAY
    assert pipeline.brief_status(clock.now()).state == "sent"
    with pytest.raises(send.AlreadySent):
        await send.deliver(pipeline)
    assert len(mail) == 1
    await send.deliver(pipeline, force=True)
    assert len(mail) == 2
    msg = mail[0]
    assert msg["Reply-To"] == msg["From"] == "sender@example.com"
    assert msg["Message-ID"].endswith("@example.com>") and msg["Date"]
    assert [p.get_content_type() for p in msg.iter_parts()] == ["text/plain", "text/html"]


async def test_a_second_process_cannot_send_at_the_same_time(mail, settings, monday):
    s = get_settings()
    (s.data_dir / f"brief-{DAY}.claim").touch()
    os.utime(s.data_dir / f"brief-{DAY}.claim", (MONDAY.timestamp(),) * 2)
    p = Pipeline(s, Store(s.data_dir))
    with pytest.raises(send.AlreadySent):
        await send.deliver(p)
    assert mail == [] and p.store.state() == {}


async def test_an_interrupted_send_is_not_repeated(mail, settings, monday, monkeypatch):
    s = get_settings()
    (s.data_dir / f"brief-{DAY}.claim").touch()
    monkeypatch.setattr(send, "CLAIM_SECONDS", -(10**10))
    p = Pipeline(s, Store(s.data_dir))
    with pytest.raises(send.MaybeSent):
        await send.deliver(p)
    assert mail == [] and p.brief_status(clock.now()).state == "failed"


async def test_retries_then_reports_failure(mail, settings, monday, monkeypatch, caplog):
    s = get_settings()
    p, tries = Pipeline(s, Store(s.data_dir)), []

    def refuse(_, msg):
        tries.append(msg["Message-ID"])
        raise smtplib.SMTPAuthenticationError(535, b"bad top-secret-pw")

    monkeypatch.setattr(send, "transmit", refuse)
    with pytest.raises(send.SendFailed):
        await send.deliver(p)
    assert len(tries) == 4 and len(set(tries)) == 1
    status = p.brief_status(clock.now())
    assert status.state == "failed" and "rejected SMTP_USER" in status.error
    assert "top-secret-pw" not in caplog.text and "top-secret-pw" not in repr(s)
    # once the password is right, sending works and clears the banner
    monkeypatch.setattr(send, "transmit", lambda *_: None)
    await send.deliver(p)
    assert p.brief_status(clock.now()).state == "sent"


async def test_no_retry_when_the_email_may_have_arrived(mail, settings, monday, monkeypatch):
    s = get_settings()
    p, tries = Pipeline(s, Store(s.data_dir)), []

    def vanish(*_):
        tries.append(1)
        raise send.MaybeSent(send.UNSURE)

    monkeypatch.setattr(send, "transmit", vanish)
    for _ in range(2):
        with pytest.raises((send.MaybeSent, send.AlreadySent)):
            await send.deliver(p)
    assert len(tries) == 1 and p.brief_status(clock.now()).state == "failed"


async def test_not_configured(pipeline):
    with pytest.raises(send.NotConfigured):
        await send.deliver(pipeline)


# ---------- the SMTP conversation ----------


class FakeSMTP:
    calls: list[str] = []
    fail_in: str | None = None
    error: Exception = OSError()

    def __init__(self, *a, **k):
        type(self).calls = ["connect"]

    def _step(self, name):
        self.calls.append(name)
        if self.fail_in == name:
            raise self.error

    def starttls(self, context):
        assert context.check_hostname
        self._step("starttls")

    def login(self, *_):
        self._step("login")

    def data(self, _):
        self._step("data")

    def send_message(self, _):
        self._step("rcpt")
        self.data(b"")
        return {}

    def quit(self):
        self._step("quit")

    def close(self):
        pass


@pytest.mark.parametrize(
    ("step", "error", "expected"),
    [
        (None, None, None),
        ("quit", TimeoutError(), None),  # already delivered
        ("starttls", smtplib.SMTPNotSupportedError(), smtplib.SMTPNotSupportedError),
        ("rcpt", smtplib.SMTPServerDisconnected(), smtplib.SMTPServerDisconnected),
        ("data", smtplib.SMTPDataError(554, b"spam"), smtplib.SMTPDataError),
        ("data", TimeoutError(), send.MaybeSent),
        ("data", smtplib.SMTPServerDisconnected(), send.MaybeSent),
    ],
)
def test_transmit_outcomes(monkeypatch, settings, step, error, expected):
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(FakeSMTP, "fail_in", step)
    monkeypatch.setattr(FakeSMTP, "error", error)
    s = settings.model_copy(update={"smtp_user": "a@example.com", "smtp_password": "x"})
    msg = send.compose(s, "Hi", "text")
    if expected:
        with pytest.raises(expected):
            send.transmit(s, msg)
    else:
        send.transmit(s, msg)
        assert FakeSMTP.calls == ["connect", "starttls", "login", "rcpt", "data", "quit"]
    if step == "starttls":
        assert "login" not in FakeSMTP.calls  # no password without encryption


def test_real_smtp_conversation(monkeypatch, settings):
    """A local server receives the message. Only the TLS upgrade is skipped, because it has no certificate."""
    inbox, logins = [], []

    class Handler:
        async def handle_DATA(self, server, session, envelope):
            inbox.append(envelope)
            return "250 OK"

    def check(server, session, envelope, mechanism, data):
        logins.append((data.login, data.password))
        return AuthResult(success=True)

    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = Controller(
        Handler(),
        hostname="127.0.0.1",
        port=port,
        server_hostname="localhost",  # otherwise it looks up this machine's full name, which stalls on macOS
        authenticator=check,
        auth_require_tls=False,
    )
    monkeypatch.setattr(smtplib.SMTP, "starttls", lambda self, context: None)
    s = settings.model_copy(
        update={
            "smtp_host": "127.0.0.1",
            "smtp_port": port,
            "smtp_user": "a@example.com",
            "smtp_password": "pw",
            "email_to": "x@example.com,y@example.com",
        }
    )
    server.start()
    try:
        send.transmit(s, send.compose(s, "Brief · ₹", "text ₹ ▲", "<p>₹ ▲</p>" + "x" * 2000, b"png"))
    finally:
        server.stop()
    assert logins == [(b"a@example.com", b"pw")] and inbox[0].rcpt_tos == ["x@example.com", "y@example.com"]
    got = message_from_bytes(inbox[0].content, policy=policy.default)
    assert got["Subject"] == "Brief · ₹"
    assert got.get_body(("plain",)).get_content().strip() == "text ₹ ▲"
    assert "<p>₹ ▲</p>" in got.get_body(("html",)).get_content()
    assert [p["Content-ID"] for p in got.walk() if p.get_content_type() == "image/png"] == ["<nifty-chart>"]


# ---------- schedule ----------


@pytest.mark.parametrize(
    ("hhmm", "due"), [((7, 59), False), ((8, 0), True), ((10, 59), True), ((11, 0), False), ((23, 0), False)]
)
def test_catch_up_window(mail, hhmm, due):
    now = MONDAY.replace(hour=hhmm[0], minute=hhmm[1], second=0)
    assert brief_due(get_settings(), {}, now) is due
    assert brief_due(get_settings(), {"last_brief_sent_date": DAY}, now) is False
    assert brief_due(get_settings(), {"last_brief_sent_date": "2026-12-20"}, now) is due


def test_brief_days(mail, settings):
    trading = get_settings().model_copy(update={"brief_days": "trading_days"})
    sunday = MONDAY - timedelta(days=1)
    assert brief_due(get_settings(), {}, sunday) and not brief_due(trading, {}, sunday)
    christmas = MONDAY + timedelta(days=4)
    assert brief_due(trading, {}, MONDAY) and not brief_due(trading, {}, christmas)
    assert not brief_due(settings, {}, MONDAY)  # no SMTP settings


async def _until(condition):
    for _ in range(2000):
        if condition():
            return
        await asyncio.sleep(0.01)
    pytest.fail("timed out")


@pytest.mark.parametrize(("hour", "sent"), [(9, 1), (12, 0)])
async def test_waking_up_late_sends_once(mail, settings, hour, sent):
    with time_machine.travel(MONDAY.replace(hour=hour), tick=True):
        s = get_settings()
        sched = Scheduler(Pipeline(s, Store(s.data_dir)))
        sched.start()
        try:
            await _until(lambda: sched.p.snapshot and len(mail) >= sent)
            for _ in range(3):
                await sched.tick()
                await asyncio.sleep(0.05)
        finally:
            sched.stop()
    assert len(mail) == sent


async def test_gives_up_for_the_day_after_a_failure(mail, settings, monday, monkeypatch):
    s, tries = get_settings(), []
    sched = Scheduler(Pipeline(s, Store(s.data_dir)))
    monkeypatch.setattr(send, "transmit", lambda *_: tries.append(1) or (_ for _ in ()).throw(OSError()))
    await sched.send_brief()
    await sched.send_brief()
    assert len(tries) == 4 and not sched._brief_wanted(clock.now())


async def test_refresh_follows_the_poll_interval(settings):
    sched = Scheduler(Pipeline(get_settings(), Store(settings.data_dir)))
    noon = MONDAY.replace(hour=12)
    built = []
    for offset in (0, 30, 61):
        with time_machine.travel(noon + timedelta(seconds=offset), tick=False):
            await sched.tick()
            built.append(sched.p.built_at)
    assert built[0] == built[1] < built[2]


# ---------- API and command line ----------


def test_health_lists_the_next_brief(settings):
    with time_machine.travel(MONDAY.replace(hour=13), tick=True), TestClient(app) as c:
        runs = c.get("/api/health").json()["next_runs"]
    assert runs["brief"] == "2026-12-22T08:00:00+05:30"
    assert runs["warm_up"] == "2026-12-22T07:55:00+05:30" and runs["archive"] == "2026-12-21T15:45:00+05:30"


def test_brief_preview_endpoint(settings):
    with TestClient(app) as c:
        assert c.get("/api/brief").json()["mode"] == "Simulated"
        page = c.get("/api/brief", params={"format": "html"})
        assert "<!DOCTYPE html>" in page.text and "default-src 'none'" in page.headers["content-security-policy"]
        assert "SCENARIOS" in c.get("/api/brief", params={"format": "text"}).text
        assert c.get("/api/brief", params={"format": "pdf"}).status_code == 422


def test_send_endpoint_needs_the_token(mail, monkeypatch):
    with time_machine.travel(MONDAY.replace(hour=13), tick=True):
        with TestClient(app) as c:
            assert c.post("/api/brief/send", headers={"X-Admin-Token": ""}).status_code == 403
        monkeypatch.setenv("ADMIN_TOKEN", "tok")
        get_settings.cache_clear()
        with TestClient(app) as c:
            assert c.post("/api/brief/send").status_code == 401
            assert c.post("/api/brief/send", headers={"X-Admin-Token": "no"}).status_code == 401
            assert mail == []
            assert c.post("/api/brief/send", headers={"X-Admin-Token": "tok"}).json() == {"ok": True}
            assert c.post("/api/brief/send", headers={"X-Admin-Token": "tok"}).status_code == 409
    assert len(mail) == 1


def test_cli(mail, capsys):
    data = get_settings().data_dir
    assert cli.main(["--preview"]) == 0
    assert "SCENARIOS" in capsys.readouterr().out and mail == []
    assert "<!DOCTYPE html>" in (data / "brief_preview.html").read_text(encoding="utf-8")
    assert cli.main(["--test-smtp"]) == 0 and len(mail) == 1
    assert cli.main(["--send"]) == 0 and len(mail) == 2
    assert cli.main(["--send"]) == 0 and len(mail) == 2
    assert cli.main(["--send", "--force"]) == 0 and len(mail) == 3


def test_cli_without_smtp(settings):
    assert cli.main(["--send"]) == 2 and cli.main(["--test-smtp"]) == 2
