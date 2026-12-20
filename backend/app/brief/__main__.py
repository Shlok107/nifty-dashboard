"""python -m app.brief --preview | --send [--force] | --test-smtp"""

import argparse
import asyncio
import logging
import sys

from ..cache import atomic_write
from ..pipeline import Pipeline
from ..providers.live import LiveSources
from ..settings import Settings, get_settings
from ..store import Store
from . import send
from .build import build_brief
from .render import chart_image, data_uri, render


async def run(args: argparse.Namespace, s: Settings) -> int:
    live = LiveSources(s) if s.data_mode == "auto" else None
    pipeline = Pipeline(s, Store(s.data_dir), live)
    try:
        if args.send:
            await send.deliver(pipeline, force=args.force)
            print("Brief sent.")
            return 0
        brief = build_brief(await pipeline.build(), s.dashboard_public_url)
        text, html = render(brief, data_uri(await chart_image(pipeline)))
        path = s.data_dir / "brief_preview.html"
        atomic_write(path, html)
        print(f"Subject: {brief.subject}\n\n{text}\nHTML preview: {path}")
        return 0
    finally:
        if live:
            await live.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.brief", description="The Nifty morning brief email")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--preview", action="store_true", help="write data/brief_preview.html and print the text")
    action.add_argument("--send", action="store_true", help="send now, at most once per day")
    action.add_argument("--test-smtp", action="store_true", help="send a one-line test email to EMAIL_TO")
    parser.add_argument("--force", action="store_true", help="with --send: send even if today's brief already went out")
    args = parser.parse_args(argv)
    if args.force and not args.send:
        parser.error("--force only works with --send")
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to a code page without ₹ or ▲
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    s = get_settings()
    try:
        if args.test_smtp:
            send.send_test(s)
            print("Test email sent.")
            return 0
        return asyncio.run(run(args, s))
    except send.AlreadySent as e:
        print(f"{e}. Use --force to send it anyway.")
        return 0
    except send.NotConfigured as e:
        print(e, file=sys.stderr)
        return 2
    except Exception as e:
        logging.debug("details", exc_info=True)
        print(send.describe(e), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
