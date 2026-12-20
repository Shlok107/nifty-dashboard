"""Builds and sends the brief over SMTP: once per day, with retries, and never twice when in doubt."""

import asyncio
import logging
import smtplib
import ssl
import time
from datetime import date
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from pathlib import Path

from .. import clock
from ..settings import Settings
from .build import build_brief
from .render import chart_image, render

log = logging.getLogger(__name__)
RETRY_MINUTES = (1, 5, 15)
TIMEOUT = 60
CLAIM_SECONDS = 600  # longer than any single attempt
UNSURE = "The connection dropped while sending, so the email may have arrived. Check the inbox before sending again."


class NotConfigured(Exception):
    pass


class AlreadySent(Exception):
    pass


class SendFailed(Exception):
    pass


class MaybeSent(SendFailed):
    """The message was handed over, but the server never confirmed it. Sending again could duplicate it."""


def compose(s: Settings, subject: str, text: str, html: str | None = None, png: bytes | None = None) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, s.sender, ", ".join(s.recipients)
    msg["Reply-To"] = s.sender
    msg["Date"] = format_datetime(clock.now())
    msg["Message-ID"] = make_msgid(domain=s.sender.rpartition("@")[2].strip("> ") or "localhost")
    msg.set_content(text, cte="quoted-printable")
    if html:
        msg.add_alternative(html, subtype="html", cte="quoted-printable")
        if png:
            msg.get_payload()[1].add_related(png, "image", "png", cid="<nifty-chart>")
    return msg


def transmit(s: Settings, msg: EmailMessage) -> None:
    """One attempt. Always encrypted: the login is never sent in the clear."""
    context = ssl.create_default_context()
    if s.smtp_port == 465:
        smtp = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=TIMEOUT, context=context)
    else:
        smtp = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=TIMEOUT)
    handed_over = False
    send_data = smtp.data

    def data(body):
        nonlocal handed_over
        handed_over = True
        return send_data(body)

    smtp.data = data
    try:
        if s.smtp_port != 465:
            smtp.starttls(context=context)
        smtp.login(s.smtp_user, s.smtp_password)
        refused = smtp.send_message(msg)
    except smtplib.SMTPResponseException:
        raise  # a clear no from the server
    except (smtplib.SMTPServerDisconnected, OSError) as e:
        if handed_over:
            raise MaybeSent(UNSURE) from e
        raise
    finally:
        # the result is already known, so a failed goodbye must not turn success into failure
        try:
            smtp.quit()
        except (smtplib.SMTPException, OSError):
            smtp.close()
    if refused:
        log.warning("The mail server refused %d of %d recipients", len(refused), len(s.recipients))


def describe(e: Exception) -> str:
    """Safe to show on the dashboard: no addresses, no credentials."""
    if isinstance(e, SendFailed):
        return str(e)
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return "The mail server rejected SMTP_USER or SMTP_PASSWORD"
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return "The mail server refused every address in EMAIL_TO"
    if isinstance(e, smtplib.SMTPSenderRefused):
        return "The mail server refused EMAIL_FROM"
    if isinstance(e, OSError):
        return f"Could not reach the mail server ({type(e).__name__})"
    return f"Sending failed ({type(e).__name__})"


def _claim(folder: Path, day: date) -> Path:
    """Another process (the command line, a second server) cannot send the same day's brief at the same time."""
    path = folder / f"brief-{day.isoformat()}.claim"
    try:
        path.open("x").close()
    except FileExistsError:
        if time.time() - path.stat().st_mtime < CLAIM_SECONDS:
            raise AlreadySent("Today's brief is being sent, or was just sent, by another process") from None
        raise MaybeSent("An earlier attempt was cut off, so the email may have arrived. Check the inbox.") from None
    for old in folder.glob("brief-*.claim"):
        if old != path:
            old.unlink(missing_ok=True)
    return path


async def deliver(pipeline, force: bool = False, retry: bool = True) -> None:
    s, store = pipeline.s, pipeline.store
    if not s.smtp_ready:
        raise NotConfigured("Set SMTP_USER, SMTP_PASSWORD and EMAIL_TO in .env first")
    day = clock.now().date()

    def check_guard() -> None:
        if not force and store.state().get("last_brief_sent_date") == day.isoformat():
            raise AlreadySent("Today's brief was already sent")

    check_guard()
    try:
        await pipeline.build(force=True)
    except Exception:
        if pipeline.snapshot is None:
            raise
        log.exception("The refresh before the brief failed. Using the last snapshot.")
    brief = build_brief(pipeline.snapshot, s.dashboard_public_url)
    png = await chart_image(pipeline)
    text, html = render(brief, "cid:nifty-chart" if png else None)
    msg = compose(s, brief.subject, text, html, png)  # once, so every attempt carries the same Message-ID

    def attempt() -> None:
        check_guard()
        claim = None if force else _claim(s.data_dir, day)
        try:
            transmit(s, msg)
        except MaybeSent:
            raise  # the claim stays, so nothing sends this again by itself
        except Exception:
            if claim:
                claim.unlink(missing_ok=True)
            raise
        # recorded in the same thread, so a shutdown right now cannot lose it
        store.set_state(last_brief_sent_date=day.isoformat(), last_brief_failed_date=None, last_brief_error=None)

    waits = RETRY_MINUTES if retry else ()
    for wait in (*waits, None):
        try:
            await asyncio.to_thread(attempt)
            log.info("Brief sent to %d recipient(s)", len(s.recipients))
            return
        except AlreadySent:
            raise
        except Exception as e:
            error = describe(e)
            if wait is None or isinstance(e, MaybeSent):
                store.set_state(last_brief_failed_date=day.isoformat(), last_brief_error=error)
                raise (e if isinstance(e, MaybeSent) else SendFailed(error)) from None
            log.warning("%s. Trying again in %d min.", error, wait)
        await asyncio.sleep(wait * 60)
        if clock.now().date() != day:  # the laptop slept through the wait
            raise SendFailed("The day ended before the brief could be sent")


def send_test(s: Settings) -> None:
    if not s.smtp_ready:
        raise NotConfigured("Set SMTP_USER, SMTP_PASSWORD and EMAIL_TO in .env first")
    transmit(s, compose(s, "Nifty dashboard: test email", "Your morning brief email is set up correctly.\n"))
