"""
Entry point. Run this to (maybe) make a new digest and rebuild the page.

    python main.py            # scheduled behaviour: only runs if the last
                              # digest is UPDATE_EVERY_DAYS old (see settings.py)
    python main.py --force    # refresh now, whatever the date
    python main.py --rebuild  # no API call: clean the current digest and
                              # rebuild the page (after code/template fixes)
    python main.py --sample   # build the page from sample data, no API call

The GitHub workflow runs `python main.py` every morning. "Run workflow"
runs `--force` (new digest) or `--rebuild` (page only), depending on the
mode you pick.
"""

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()  # reads ANTHROPIC_API_KEY from a .env file if there is one (laptop only)

from src import settings
from src.clean import clean_digest
from src.render import render_page


def load_previous():
    """Read the last digest we published, if there is one."""
    if not os.path.exists(settings.DATA_FILE):
        return None
    with open(settings.DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


def save_and_render(digest):
    """Write the digest data and rebuild the page from it."""
    with open(settings.DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(digest, f, ensure_ascii=False, indent=2)
    render_page(digest, settings.PAGE_FILE)


def is_due(previous, now) -> bool:
    """True if enough days have passed since the last digest."""
    if previous is None:
        return True
    last = datetime.fromisoformat(previous["generated_at"])
    # Allow a few hours of slack: GitHub's scheduler can start a little late
    # or early, and we don't want a gap a few minutes short of the full
    # interval to push the update back a whole day.
    return now - last >= timedelta(days=settings.UPDATE_EVERY_DAYS, hours=-6)


def report(updated: bool):
    """Tell the GitHub workflow whether to publish (it reads this file)."""
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"updated={'true' if updated else 'false'}\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="refresh now")
    parser.add_argument("--rebuild", action="store_true",
                        help="clean the current digest and rebuild the page, no API")
    parser.add_argument("--sample", action="store_true", help="use sample data, no API")
    args = parser.parse_args()

    now = datetime.now(ZoneInfo(settings.TIMEZONE))

    if args.sample:
        with open("sample/sample_digest.json", encoding="utf-8") as f:
            digest = json.load(f)
        digest["generated_at"] = now.isoformat()
        render_page(digest, settings.PAGE_FILE)
        return

    previous = load_previous()

    if args.rebuild:
        # Free: reuses the stories we already paid for. The dates stay the
        # same, so the 5-day schedule isn't affected.
        if previous is None:
            print("No digest to rebuild yet.")
            report(updated=False)
            return
        save_and_render(clean_digest(previous))
        report(updated=True)
        return

    if not args.force and not is_due(previous, now):
        print(f"Last digest is under {settings.UPDATE_EVERY_DAYS} days old; skipping.")
        report(updated=False)
        return

    # Imported here so --sample works even before the anthropic package is set up.
    from src.generate import generate_digest

    try:
        digest = generate_digest(now, days_covered=settings.UPDATE_EVERY_DAYS)
    except Exception as e:
        # The old page stays up; the workflow shows as failed so you notice.
        print(f"Digest failed, keeping the previous page. Reason: {e}")
        report(updated=False)
        sys.exit(1)

    save_and_render(digest)
    report(updated=True)


if __name__ == "__main__":
    main()
