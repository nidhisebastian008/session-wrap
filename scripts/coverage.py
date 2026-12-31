#!/usr/bin/env python3
"""Show whether an instruction is already saved somewhere, without opening
the notes of unrelated projects.

usage: coverage.py "<word|word>" "<project heading>" ["<project heading>" ...]
Headings are the ones user_messages.py prints after "##", with or without the
session ID in brackets.
"""
import json
import re
import sys
from pathlib import Path

CLAUDE = Path.home() / ".claude"
MAX_LINE = 240


def project_files(heading):
    """Return the memory files and CLAUDE.md of the projects with this heading."""
    name = re.sub(r"\s*\([\w-]+\)$", "", heading.strip().lstrip("# "))
    folders = [p for p in (CLAUDE / "projects").glob("*") if p.name[-40:] == name]
    if not folders:  # "(no match)" here would wrongly read as "not saved yet"
        sys.exit(f"Unknown project heading: {heading}")
    files = []
    for folder in folders:
        files += sorted((folder / "memory").glob("*.md"))
        for transcript in folder.glob("*.jsonl"):
            with open(transcript, encoding="utf-8") as f:
                for line in f:
                    try:
                        cwd = json.loads(line).get("cwd")
                    except (ValueError, AttributeError):
                        continue
                    if cwd:
                        files.append(Path(cwd) / "CLAUDE.md")
                        break
    return list(dict.fromkeys(files))


def show(title, files, pattern):
    print(f"# {title}")
    found = False
    for path in files:
        if not path.is_file():
            continue
        hits = [line.strip()[:MAX_LINE] for line in
                path.read_text(encoding="utf-8", errors="replace").splitlines()
                if pattern.search(line)]
        if hits:
            found = True
            name = path.parent.name if path.name == "SKILL.md" else path.name
            print(f"{name}: " + "\n  ".join(hits[:5]))
    print("" if found else "(no match)\n")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    try:
        pattern = re.compile(sys.argv[1], re.I)
    except re.error as error:
        sys.exit(f"Bad pattern: {error}")
    show("Global: covers it everywhere",
         [CLAUDE / "CLAUDE.md", *sorted((CLAUDE / "skills").glob("*/SKILL.md"))], pattern)
    for heading in sys.argv[2:]:
        show(f"Only in {heading}", project_files(heading), pattern)


if __name__ == "__main__":
    main()
