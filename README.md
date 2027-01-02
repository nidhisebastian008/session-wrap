# session-wrap

**Stop telling Claude Code the same thing twice.**

![Demo: the same standup format is typed in two projects, session-wrap offers to save it as a skill, and after approval the next standup follows it](docs/demo.gif)

*A shortened replay of a real run, with made-up messages.*

You explain how you like your release notes. Next week, you explain it again. Then a long session fills up, you start a new one, and you explain the whole project again too.

session-wrap is a Claude Code skill that fixes both:

- **It notices what you keep repeating**, in this session and in others from the last 30 days, and drafts it as a skill. You approve, modify or decline it.
- **It hands over before the session fills up.** At about 70% of the way to auto-compaction, it offers a new session with the context that matters, a clean one, or staying where you are.

## What it looks like

You typed these a week apart:

> release notes for 2.4 please - breaking changes at the top, then added, then fixed. dont list refactors, customers dont care

> Write the release notes. Group them by Added, Fixed and Breaking, put breaking changes first, and leave out internal refactors.

session-wrap shows you this draft and asks before saving it:

```markdown
# Release notes

- Group entries under these headings, in this order: **Breaking**, **Added**, **Fixed**.
- Leave out internal refactors. The readers are customers.
```

Approve it, and you shouldn't have to explain it again.

## Why try it

- **You stay in control.** No skill is saved until you have seen it and approved it.
- **It stays quiet.** It reminds you once each time a session fills up. If you haven't repeated anything, it says so and drafts nothing.
- **It takes no for an answer.** Decline a draft and it is told not to offer it again, in this session or later ones.
- **It doesn't go over old ground.** It remembers when it last looked. After that, it offers a rule only if you have said it again since.
- **It uses your rules, not its own.** A draft should contain only what you said, and each rule must be one you gave at least twice.
- **It avoids clutter.** It drafts two skills at most, and skips anything your skills, `CLAUDE.md` or memory already cover.
- **It ignores words that aren't yours.** Pasted text, terminal output and automated prompts don't count as your instructions.

## Install

Paste this into Claude Code:

```text
Install the session-wrap skill from https://github.com/nidhisebastian008/session-wrap by following "Steps for the agent" in its README. Show me the change to settings.json before you make it.
```

You need Claude Code on your own computer, Git and Python 3.9 or later. There are no other packages to install.

**It works in local sessions only.** Cloud sessions run on another computer, so they can't see this skill, your past sessions or the reminder.

### Steps for the agent

1. If `~/.claude/skills/session-wrap` already exists, stop and ask the user before replacing it.
2. Clone the repository there:

   ```bash
   git clone https://github.com/nidhisebastian008/session-wrap ~/.claude/skills/session-wrap
   ```

3. Run the tests. If any fail, stop and show the user the output.

   ```bash
   cd ~/.claude/skills/session-wrap && python3 -m unittest discover tests
   ```

4. Back up `~/.claude/settings.json` if it exists. Then add this entry to the `hooks.Stop` list, creating the file or the list if needed. Keep every existing hook and setting, and don't add the entry twice. Show the user the change first.

   ```json
   {
     "hooks": [
       {
         "type": "command",
         "command": "python3 \"$HOME/.claude/skills/session-wrap/scripts/context_check.py\"",
         "timeout": 10
       }
     ]
   }
   ```

5. Check that `settings.json` is still valid JSON.
6. Tell the user to start a new session and type `/session-wrap` to try it.

The hook only provides the automatic reminder. Without it, `/session-wrap` still works by hand.

## Use it

- **Automatic:** keep working. It speaks up at about 70%.
- **By hand:** type `/session-wrap`, or say "wrap up" or "save what I keep repeating as a skill".

To change when it speaks up, set `SESSION_WRAP_THRESHOLD`, for example to `0.6`.

## Privacy

- The scripts run on your computer and make no network requests.
- To find repeats, they read your Claude Code transcripts from the last 30 days, **across all your projects**. The messages they list become part of your current Claude session, like anything else Claude reads.
- Common secret formats, such as GitHub tokens and AWS keys, are removed from that list. This won't catch every secret.

## Good to know

- This is an early version, tested by its author on macOS only.
- The 70% is an estimate. It assumes auto-compaction at 400,000 tokens, or your own `autoCompactWindow` setting if you have one.
- It judges repeats by meaning, so it can miss one or suggest something you don't want.
- Declined ideas are listed in `~/.claude/state/session-wrap/declined.md`. Delete a line to let it suggest that idea again.
- The time of the last review is in `~/.claude/state/session-wrap/last-review`. Delete that file to have it look at the last 30 days afresh. To save something you have said only once, just ask for it by name.

## Tell me how it went

After a week, please [open an issue](https://github.com/nidhisebastian008/session-wrap/issues) and tell me:

1. How many drafts did it suggest, and how many did you approve?
2. Have you used a skill it made?
3. Did it ever interrupt you at a bad time?
4. Would you miss it if it were gone?

"I uninstalled it because..." is just as useful. Please leave private details out, because issues are public.

## Update

Paste this into Claude Code:

```text
Update my session-wrap skill in ~/.claude/skills/session-wrap. If I have changed any files there, stop and ask me. Otherwise run git fetch, tell me in plain words what changed, and wait for my yes. Then run git pull --ff-only and the tests, and tell me if any fail.
```

Your settings, the skills you approved, the ideas you declined and the time of the last review stay as they are.

## Uninstall

Remove the `context_check.py` entry from `hooks.Stop` in `~/.claude/settings.json`, then delete `~/.claude/skills/session-wrap` and `~/.claude/state/session-wrap`. Skills you approved are kept.

If you handed over to a new session from the terminal, your handover notes are still in `~/.claude/handoffs`. They describe your projects, so delete any you don't need.

## License

[MIT](LICENSE)
