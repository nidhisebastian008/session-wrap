#!/usr/bin/env python3
"""Check a skill folder before it is saved globally. Exit 1 if there are errors."""
import re
import sys
from pathlib import Path

MAX_BODY_LINES = 120
SECRET = re.compile(
    r"sk-[\w-]{16,}|gh[pousr]_\w{20,}|AKIA[0-9A-Z]{16}|xox[abprs]-[\w-]{10,}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY|(?:password|api[_-]?key|token)\s*[:=]\s*['\"]?[\w-]{12,}",
    re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", re.I)
HOME_PATH = re.compile(r"/(?:Users|home)/[a-z][\w.-]+", re.I)
PLACEHOLDER = re.compile(r"\b(?:TODO|FIXME|TBD|lorem ipsum)\b", re.I)
FILLER = re.compile(
    r"\b(?:delve|leverage|seamless(?:ly)?|robust|comprehensive|cutting-edge|"
    r"best practices|it is important to note|in order to|world-class)\b", re.I)


def lint(folder):
    errors, warnings = [], []
    path = folder / "SKILL.md"
    if not path.is_file():
        return ["SKILL.md is missing"], []
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not match:
        return ["frontmatter must start on line 1 between two --- lines"], []
    head, body = match.groups()

    fields = {}
    for line in head.splitlines():
        field = re.match(r"([\w-]+):\s*(.*)", line)
        if field:
            fields[field[1]] = field[2].strip().strip("\"'")
            value = field[2]
            if value[:1] not in ("\"", "'", "|", ">") and re.search(r":\s| #", value):
                errors.append(f"quote '{field[1]}': it contains ': ' or ' #'")
    name, description = fields.get("name", ""), fields.get("description", "")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or len(name) > 64:
        errors.append("name must be kebab-case, 64 characters at most")
    if name != folder.resolve().name:
        errors.append(f"name '{name}' must match folder '{folder.resolve().name}'")
    if not 40 <= len(description) <= 1024:
        errors.append(f"description must be 40-1024 characters (is {len(description)})")
    if not re.search(r"\bwhen(?:ever)?\b", description, re.I):
        errors.append("description must say when to use the skill")

    lines = body.strip().splitlines()
    if not lines:
        errors.append("body is empty")
    if len(lines) > MAX_BODY_LINES:
        warnings.append(f"body is {len(lines)} lines; aim for {MAX_BODY_LINES} or fewer")
    if body.count("```") % 2:
        errors.append("a code block is not closed")
    if re.search(r"[ \t]+$", text, re.M):
        errors.append("trailing whitespace")
    if "\n\n\n" in text:
        errors.append("more than one blank line in a row")
    if not text.endswith("\n"):
        errors.append("file must end with a newline")

    for label, pattern in (("possible secret", SECRET), ("email address", EMAIL),
                           ("personal home path", HOME_PATH),
                           ("unfinished text", PLACEHOLDER)):
        if pattern.search(text):  # do not print the match: it may be a secret
            errors.append(label)
    filler = sorted({m.lower() for m in FILLER.findall(text)})
    if filler:
        warnings.append("filler words: " + ", ".join(filler))
    long_lines = [s.strip() for s in lines if len(s.strip()) > 30]
    if len(long_lines) != len(set(long_lines)):
        warnings.append("a line is repeated")
    for link in re.findall(r"\]\((?!https?:|#)([^)\s]+)\)", body):
        if not (folder / link).exists():
            errors.append(f"broken link: {link}")
    return errors, warnings


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: lint_skill.py <skill-folder>")
    errors, warnings = lint(Path(sys.argv[1]))
    for item in errors:
        print(f"ERROR  {item}")
    for item in warnings:
        print(f"WARN   {item}")
    if not errors:
        print("OK")
    sys.exit(bool(errors))


if __name__ == "__main__":
    main()
