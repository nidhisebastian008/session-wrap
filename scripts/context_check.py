#!/usr/bin/env python3
"""Stop hook: once per fill-up, ask Claude to run session-wrap at 70% context.

70% is measured against the point where Claude Code auto-compacts, not the full
model window: 1M models compact near 400K by default, so 70% of 1M never comes.
Any failure exits silently, because a hook must not break the session.

By hand: context_check.py --report [transcript.jsonl] prints how full it is.
"""
import json
import os
import re
import sys
from pathlib import Path

THRESHOLD = float(os.environ.get("SESSION_WRAP_THRESHOLD", "0.70"))
DEFAULT_COMPACT = 400_000
TAIL_BYTES = 8_000_000
STATE = Path.home() / ".claude" / "state" / "session-wrap"


def last_usage(transcript):
    """Return (tokens, model) for the latest main-thread reply."""
    with open(transcript, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - TAIL_BYTES))
        lines = f.read().splitlines()
    for line in reversed(lines):
        if b'"usage"' not in line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("type") != "assistant" or row.get("isSidechain"):
            continue
        message = row.get("message", {})
        usage = message.get("usage") or {}
        tokens = sum(usage.get(k) or 0 for k in (
            "input_tokens", "cache_creation_input_tokens",
            "cache_read_input_tokens", "output_tokens"))
        if tokens:
            return tokens, message.get("model", "")
    return 0, ""


def parse_size(value):
    """Read 200000, "200k" or "1M"; return None for anything else."""
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([km]?)", str(value).strip().lower())
    if not match:
        return None
    return int(float(match[1]) * {"": 1, "k": 1_000, "m": 1_000_000}[match[2]])


def compact_limit(model, window):
    """Token count at which this session auto-compacts."""
    try:
        settings = json.loads((Path.home() / ".claude/settings.json").read_text())
    except (OSError, ValueError):
        settings = {}
    per_model = (settings.get("modelSettings") or {}).get(model) or {}
    for value in (os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW"),
                  per_model.get("autoCompactWindow"),
                  settings.get("autoCompactWindow")):
        size = parse_size(value)
        if size:
            return min(size, window)
    return min(DEFAULT_COMPACT, window)


def main():
    event = json.load(sys.stdin)
    if event.get("stop_hook_active") or event.get("agent_id"):
        return
    # Nobody can answer questions in a headless `claude -p` run.
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "sdk-cli":
        return
    # The turn is only paused while a subagent or workflow is still working.
    if any(t.get("type") in ("subagent", "workflow")
           for t in event.get("background_tasks") or []):
        return

    transcript = event["transcript_path"]
    tokens, model = last_usage(os.path.expanduser(transcript))
    window = (event.get("context_window") or {}).get("context_window_size")
    fill = tokens / compact_limit(model, window or 1_000_000)

    marker = STATE / re.sub(r"[^\w-]", "", event["session_id"])
    if fill < THRESHOLD:
        marker.unlink(missing_ok=True)  # compacted: allow one more reminder
        return
    if marker.exists():
        return
    STATE.mkdir(parents=True, exist_ok=True)
    marker.touch()
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "Stop",
        "additionalContext": (
            f"Context is {fill:.0%} full ({tokens:,} tokens, measured against "
            f"auto-compaction). Run the session-wrap skill now. "
            f"Transcript: {transcript}"),
    }}))


def report(path=None):
    """Print how full this session is, for runs the hook did not start."""
    from user_messages import current_transcript
    path = path or current_transcript()
    tokens, model = last_usage(path) if path else (0, "")
    if not tokens:
        sys.exit("Cannot measure context: transcript or usage not found.")
    # The transcript does not record the window size, so go by the model name.
    window = 200_000 if "haiku" in model else 1_000_000
    limit = compact_limit(model, window)
    print(f"Context is about {tokens / limit:.0%} full ({tokens:,} of "
          f"{limit:,} tokens before auto-compaction; the limit is assumed)")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--report"]:
        report(*sys.argv[2:3])
        sys.exit()
    try:
        main()
    except Exception:
        sys.exit(0)
