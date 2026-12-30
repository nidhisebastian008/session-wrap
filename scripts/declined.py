#!/usr/bin/env python3
"""Remember skill ideas the user declined, so no later session offers them again.

usage: declined.py "<skill-name>: <the instruction in one line>"
Without an argument it prints the list.
"""
import sys
from datetime import date
from pathlib import Path

DECLINED = Path.home() / ".claude" / "state" / "session-wrap" / "declined.md"


def read():
    return DECLINED.read_text(encoding="utf-8").strip() if DECLINED.is_file() else ""


def add(idea):
    DECLINED.parent.mkdir(parents=True, exist_ok=True)
    with open(DECLINED, "a", encoding="utf-8") as f:
        f.write(f"- {date.today()} {' '.join(idea.split())}\n")


if __name__ == "__main__":
    if len(sys.argv) > 2:
        sys.exit(__doc__)
    if len(sys.argv) == 2:
        add(sys.argv[1])
    print(read() or "(none)")
