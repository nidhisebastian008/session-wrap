#!/usr/bin/env python3
"""Remember when messages were last reviewed, so old ones are not offered again.

usage: reviewed.py "<List made time printed by user_messages.py>"
Without an argument it prints the last review.
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

REVIEWED = Path.home() / ".claude" / "state" / "session-wrap" / "last-review"


def stamp(when):
    """Format a time the way transcripts do, so the two compare as text."""
    return when.astimezone(timezone.utc).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def parse(text):
    """Return text as a stamp, or an empty string if it is not a full time."""
    try:
        when = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        return ""
    return stamp(when) if when.tzinfo else ""


def read():
    try:
        return parse(REVIEWED.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""


def save(text):
    made = parse(text)
    if not made or made > stamp(datetime.now(timezone.utc)):
        sys.exit("Not saved: pass the 'List made' time from user_messages.py.")
    # Another session may have saved a later review in the meantime.
    REVIEWED.parent.mkdir(parents=True, exist_ok=True)
    REVIEWED.write_text(max(made, read()) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) > 2:
        sys.exit(__doc__)
    if len(sys.argv) == 2:
        save(sys.argv[1])
    print(read() or "(none)")
