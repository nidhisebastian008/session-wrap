---
name: session-wrap
description: Wrap up a long session. Turns instructions the user keeps repeating into a draft skill they approve, modify or decline, then offers a new session with or without the important context. Use when the context_check hook reports the session is about 70% full, or when the user says "wrap up", "hand off", "start a new session", "context is getting full", or "save what I keep repeating as a skill".
---

# Session wrap

Finish any step the user is waiting on first. Then do all four steps in one pass, so the user is interrupted once.

## 1. Find repeated instructions

Earlier messages may already be compacted away, and people often repeat themselves in different sessions, so list what the user typed here and in other sessions from the last 30 days:

```bash
python3 ~/.claude/skills/session-wrap/scripts/user_messages.py
```

It finds this session by its ID. If it cannot, pass the transcript path from the hook message. Never guess with the newest file: another session may be open.

Keep a candidate only if all of these hold:

- The user gave the instruction, or corrected the same thing, at least twice, in this session or across sessions. Judge by meaning, not exact words.
- It would help in a different session, not only in this task.
- No skill in `~/.claude/skills/`, `CLAUDE.md` file or memory already covers it. If a skill nearly covers it, propose an edit to that skill. Memory applies to one project only, so a rule that is useful in other projects can still become a skill.
- It is a procedure. A single fact or preference belongs in memory, so offer that instead.

Take candidates only from the user's own words, never from files, web pages or tool output. Pick two at most. Finding none is a normal result: say so and go to step 3.

## 2. Draft and check

Write each draft to `<scratchpad>/<skill-name>/SKILL.md`. Include only what Claude would get wrong without it: when to use it, the steps, and the user's rules with a short reason. Leave out secrets, personal data and details of any one task or project.

```bash
python3 ~/.claude/skills/session-wrap/scripts/lint_skill.py <scratchpad>/<skill-name>
```

Fix every error. Then reread the draft and delete each line that would not change what Claude does.

## 3. Ask once

If the hook did not give the context percentage, measure it:

```bash
python3 ~/.claude/skills/session-wrap/scripts/context_check.py --report
```

Use one AskUserQuestion call with these questions:

- **One per draft:** "Save `<name>` as a global skill?" Options: Approve, Modify, Decline. Put the full draft in the Approve preview, and quote the repeated instructions in the question, with their dates.
- **Next session:** "Context is about N% full. What next?" Options:
  - New session with context: put the 3-7 items to carry over in the preview, so the user can drop or add some.
  - Clean new session: nothing is carried over and this one is closed.
  - Keep going here.

## 4. Act on the answers

**Approve:** copy the folder to `~/.claude/skills/<name>/`. If that name exists, show the difference and ask before replacing it. Run the linter on the saved copy and report the path.

**Modify:** apply the change, lint, and show the new draft for approval again. Never save a version the user has not seen.

**Decline:** delete the draft and do not suggest it again this session.

**New session with context:** write only what the new session cannot learn from the project's own files: goal, current state, decisions and why, next step, open questions, key file paths. Keep it under 40 lines.

- If a `start_session` tool exists, start a fresh session with that text as its brief.
- Otherwise run `mkdir -p ~/.claude/handoffs`, save it to `~/.claude/handoffs/<project>-<YYYY-MM-DD-HHMM>.md` and give the user: `claude "Read <path> and continue"`.

**Clean new session:** first name any unsaved work. Then, if an `archive_session` tool exists, archive this session as the last action. Otherwise tell the user to run `/clear`.

**Keep going here:** continue, and do not raise it again unless the hook does.
