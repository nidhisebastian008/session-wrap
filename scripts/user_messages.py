#!/usr/bin/env python3
"""Print what the user typed: this session first, then other recent sessions.

usage: user_messages.py [transcript.jsonl] [--days N]
Without a path it uses the current session. --days 0 leaves other sessions out.
Messages typed since the last review are marked NEW.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from declined import read as declined_ideas
from lint_skill import SECRET
from reviewed import read as last_review, stamp as to_stamp

PROJECTS = Path.home() / ".claude" / "projects"
MAX_CHARS = 600         # per message in this session
MAX_CHARS_OTHER = 300   # per message in other sessions
MAX_TOTAL_OTHER = 40_000
NEW = "- NEW "
# Blocks the app adds around or in place of the user's own words.
INJECTED = re.compile(
    r"<(system-reminder|task-notification|side-sessions-event|ci-monitor-event|"
    r"local-command-\w+|command-\w+|bash-\w+|pasted_content)\b.*?</\1[^>]*>", re.S)
# Whole messages the user did not write: stop markers and session briefs.
NOT_TYPED = re.compile(
    r"\[Request interrupted by user|Task \(from the session that started this one\)")


def current_transcript():
    """Return this session's transcript, or None if it cannot be identified."""
    session = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not re.fullmatch(r"[\w-]+", session):
        return None
    return next(PROJECTS.glob(f"*/{session}.jsonl"), None)


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content if b.get("type") == "text")


def typed_text(row):
    """Return what the user typed in this row, or an empty string."""
    if row.get("entrypoint") == "sdk-cli":  # headless run: nobody typed it
        return ""
    queued = row.get("attachment") or {}
    if queued.get("type") == "queued_command":  # sent while Claude was working
        human = (queued.get("origin") or {}).get("kind") == "human"
        return text_of(queued.get("prompt", "")) if human else ""
    if row.get("type") != "user" or any(
            row.get(k) for k in ("isMeta", "isSidechain", "isCompactSummary")):
        return ""
    if (row.get("origin") or {}).get("kind", "human") != "human":
        return ""
    if row.get("promptSource") == "suggestion_accepted":  # Claude's wording
        return ""
    return text_of(row["message"]["content"])


def messages(path, seen, limit, reviewed, since=""):
    """Yield one line per typed message, skipping rows copied between sessions."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                row = json.loads(line)
                text = INJECTED.sub("", typed_text(row)).strip()
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            stamp = row.get("timestamp") or ""
            key = row.get("uuid") or (stamp, text)
            if not text or NOT_TYPED.match(text) or key in seen or stamp < since:
                continue
            seen.add(key)
            text = SECRET.sub("[secret removed]", " ".join(text.split()))
            mark = NEW if reviewed and stamp > reviewed else "- "
            yield f"{mark}{stamp[:16]} {text[:limit]}"


def other_sessions(current, days):
    """Return other sessions' transcripts changed in the last N days, newest first."""
    cutoff = time.time() - days * 86400
    found = [(p.stat().st_mtime, p) for p in PROJECTS.glob("*/*.jsonl")
             if p.resolve() != current.resolve()]
    return [p for changed, p in sorted(found, reverse=True) if changed >= cutoff]


def block(path, lines):
    return f"\n## {path.parent.name[-40:]} ({path.stem[:8]})\n" + "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", nargs="?", type=Path)
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    current = args.transcript or current_transcript()
    if not current or not current.is_file():
        sys.exit("Cannot identify this session's transcript. Pass its path.")

    made, reviewed = to_stamp(datetime.now(timezone.utc)), last_review()
    print(f"# List made {made}\n")
    print(f"# Last review: {reviewed}. Later messages are marked NEW.\n" if reviewed
          else "# Last review: none. Every message counts.\n")
    print(f"# Declined before: do not offer again\n{declined_ideas() or '(none)'}\n")
    seen = set()
    lines = list(messages(current, seen, MAX_CHARS, reviewed))
    print("# This session\n" + block(current, lines or ["(nothing typed)"]))
    if args.days <= 0:
        return

    since = (datetime.now(timezone.utc) - timedelta(days=args.days)).isoformat()
    print(f"\n# Other sessions, last {args.days} days, newest first")
    used, full = 0, False
    for path in other_sessions(current, args.days):
        lines = list(messages(path, seen, MAX_CHARS_OTHER, reviewed, since))
        if not lines:
            continue
        if full or used + len(block(path, lines)) > MAX_TOTAL_OTHER:
            full = True  # from here on, spend the space on NEW messages only
            lines = [line for line in lines if line.startswith(NEW)]
        text = block(path, lines)
        if not lines or used + len(text) > MAX_TOTAL_OTHER:
            continue
        used += len(text)
        print(text)
    if full:
        print("\n(older messages left out to save space)")
    elif not used:
        print("(none)")


if __name__ == "__main__":
    main()
