"""Run with: python3 -m unittest discover tests"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
NOW = datetime.now(timezone.utc)


def typed(uuid, text, days_ago=0, **extra):
    stamp = (NOW - timedelta(days=days_ago)).isoformat()
    return {"type": "user", "uuid": uuid, "timestamp": stamp,
            "origin": {"kind": "human"}, "message": {"content": text}, **extra}


class ScriptTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def session(self, name, rows, project="proj-a", age_days=0):
        path = self.home / ".claude/projects" / project / f"{name}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        when = (NOW - timedelta(days=age_days)).timestamp()
        os.utime(path, (when, when))
        return path

    def run_script(self, script, *args, session="current", stdin=""):
        env = {"HOME": str(self.home), "PATH": os.environ["PATH"]}
        if session:
            env["CLAUDE_CODE_SESSION_ID"] = session
        return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                              env=env, input=stdin, capture_output=True, text=True)

    def test_uses_session_id_not_newest_file(self):
        self.session("current", [typed("1", "mine")], age_days=1)
        self.session("newer", [typed("2", "other")])
        out = self.run_script("user_messages.py", "--days", "0").stdout
        self.assertIn("mine", out)
        self.assertNotIn("other", out)

    def test_unknown_session_fails_instead_of_guessing(self):
        self.session("newer", [typed("2", "other")])
        for session in ("missing", None):
            result = self.run_script("user_messages.py", session=session)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("other", result.stdout)

    def test_reads_other_recent_sessions_only(self):
        self.session("current", [typed("1", "mine")])
        self.session("b", [typed("2", "recent"), typed("3", "ancient", 45)], "proj-b")
        self.session("c", [typed("4", "stale", 50)], "proj-b", age_days=50)
        out = self.run_script("user_messages.py").stdout
        self.assertIn("recent", out)
        self.assertNotIn("ancient", out)
        self.assertNotIn("stale", out)

    def test_copied_message_counts_once(self):
        self.session("current", [typed("1", "same words")])
        self.session("copy", [typed("1", "same words")])
        out = self.run_script("user_messages.py").stdout
        self.assertEqual(out.count("same words"), 1)

    def test_same_words_typed_twice_count_twice(self):
        self.session("current", [typed("1", "same words")])
        self.session("b", [typed("2", "same words")])
        out = self.run_script("user_messages.py").stdout
        self.assertEqual(out.count("same words"), 2)

    def test_skips_text_the_user_did_not_type(self):
        self.session("current", [
            typed("1", 'keep <pasted_content id="x">PASTED</pasted_content id="x">'),
            typed("2", "<bash-stdout>TERMINAL</bash-stdout>"),
            typed("3", "SUGGESTED", promptSource="suggestion_accepted"),
            typed("4", "HEADLESS", entrypoint="sdk-cli"),
            typed("5", "ROBOT", origin={"kind": "scheduled"}),
            typed("6", "[Request interrupted by user]"),
            typed("7", "Task (from the session that started this one): BRIEF")])
        lines = self.run_script("user_messages.py", "--days", "0").stdout.splitlines()
        typed_lines = [line for line in lines if line.startswith("- ")]
        self.assertEqual(len(typed_lines), 1)
        self.assertTrue(typed_lines[0].endswith(" keep"))

    def test_removes_secrets(self):
        secret = "ghp_" + "a" * 30
        self.session("current", [typed("1", f"use {secret} now")])
        out = self.run_script("user_messages.py").stdout
        self.assertNotIn(secret, out)
        self.assertIn("[secret removed]", out)

    def test_declined_ideas_are_remembered_in_later_sessions(self):
        self.session("current", [typed("1", "mine")])
        self.session("later", [typed("2", "hello")])
        self.assertIn("(none)", self.run_script("user_messages.py").stdout)
        self.run_script("declined.py", "standup-update: blockers first")
        self.run_script("declined.py", "release-notes: breaking first")
        out = self.run_script("user_messages.py", session="later").stdout
        self.assertIn("standup-update: blockers first", out)
        self.assertIn("release-notes: breaking first", out)

    def test_every_session_names_its_project(self):
        self.session("current", [typed("1", "mine")], "proj-a")
        self.session("older", [typed("2", "other")], "proj-b")
        out = self.run_script("user_messages.py").stdout
        self.assertIn("## proj-a (current)", out)
        self.assertIn("## proj-b (older)", out)

    def test_coverage_never_opens_unrelated_projects(self):
        work = self.home / "work"
        work.mkdir()
        (work / "CLAUDE.md").write_text("standup rule in project file")
        self.session("current", [typed("1", "mine", cwd=str(work))], "proj-a")
        self.session("b", [typed("2", "other")], "proj-b")
        for project, text in (("proj-a", "standup A"), ("proj-b", "standup SECRET")):
            memory = self.home / ".claude/projects" / project / "memory"
            memory.mkdir()
            (memory / "notes.md").write_text(text)
        skill = self.home / ".claude/skills/daily"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("write the standup")
        out = self.run_script("coverage.py", "standup|daily", "proj-a").stdout
        self.assertIn("daily: write the standup", out)
        self.assertIn("standup A", out)
        self.assertIn("standup rule in project file", out)
        self.assertNotIn("SECRET", out)
        with_id = self.run_script("coverage.py", "standup|daily", "proj-a (current)")
        self.assertIn("standup A", with_id.stdout)
        unknown = self.run_script("coverage.py", "standup|daily", "proj-x")
        self.assertNotEqual(unknown.returncode, 0)

    def typed_lines(self, *args):
        out = self.run_script("user_messages.py", *args).stdout
        return [line for line in out.splitlines() if line.startswith("- ")]

    def review(self, days_ago):
        when = (NOW - timedelta(days=days_ago)).isoformat()
        return self.run_script("reviewed.py", when)

    def test_nothing_is_marked_new_without_a_review(self):
        self.session("current", [typed("1", "mine")])
        self.session("b", [typed("2", "other", 5)], "proj-b")
        self.assertEqual(len(self.typed_lines()), 2)
        self.assertFalse([x for x in self.typed_lines() if "NEW" in x])
        self.assertIn("# Last review: none", self.run_script("user_messages.py").stdout)

    def test_only_messages_since_the_review_are_marked_new(self):
        self.session("current", [typed("1", "old here", 4), typed("2", "new here", 1)])
        self.session("b", [typed("3", "old there", 5), typed("4", "new there", 2)], "proj-b")
        self.review(3)
        for text, new in (("old here", False), ("new here", True),
                          ("old there", False), ("new there", True)):
            line = next(x for x in self.typed_lines() if x.endswith(text))
            self.assertEqual(line.startswith("- NEW "), new, line)

    def test_list_time_can_be_saved_and_covers_the_listed_messages(self):
        self.session("current", [typed("1", "mine")])
        out = self.run_script("user_messages.py").stdout
        made = re.match(r"# List made (\S+)\n", out)[1]
        self.assertEqual(self.run_script("reviewed.py", made).stdout.strip(), made)
        later = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
        self.session("current", [typed("1", "mine"),
                                 dict(typed("2", "typed later"), timestamp=later)])
        lines = self.typed_lines()
        self.assertFalse(lines[0].startswith("- NEW "))
        self.assertTrue(lines[1].startswith("- NEW "))

    def test_listing_alone_saves_nothing(self):
        self.session("current", [typed("1", "mine")])
        self.run_script("user_messages.py")
        self.assertFalse((self.home / ".claude/state").exists())

    def test_review_never_moves_back_and_rejects_bad_times(self):
        self.review(1)
        saved = self.run_script("reviewed.py").stdout
        self.assertEqual(self.review(3).stdout, saved)
        for bad in ("yesterday", "2026-01-01", (NOW + timedelta(days=1)).isoformat()):
            self.assertNotEqual(self.run_script("reviewed.py", bad).returncode, 0)
        self.assertEqual(self.run_script("reviewed.py").stdout, saved)

    def test_damaged_review_file_counts_as_no_review(self):
        self.session("current", [typed("1", "mine")])
        self.review(3)
        (self.home / ".claude/state/session-wrap/last-review").write_bytes(b"\xff?")
        out = self.run_script("user_messages.py")
        self.assertEqual(out.returncode, 0)
        self.assertIn("# Last review: none", out.stdout)

    def test_new_messages_come_before_old_ones_when_space_is_short(self):
        self.session("current", [typed("1", "mine")])
        big = [typed(f"b{i}", "filler " * 50, 5) for i in range(150)]
        self.session("big", big + [typed("n1", "new in big", 1)], "proj-b")
        self.session("small", [typed("s1", "old in small", 5),
                               typed("s2", "new in small", 1)], "proj-c", age_days=1)
        self.review(3)
        out = self.run_script("user_messages.py").stdout
        self.assertIn("new in big", out)
        self.assertIn("new in small", out)
        self.assertNotIn("old in small", out)
        self.assertIn("left out to save space", out)

    def usage(self, tokens):
        return {"type": "assistant", "message": {
            "model": "claude-opus", "usage": {"input_tokens": tokens}}}

    def test_context_report(self):
        self.session("current", [self.usage(100_000)])
        out = self.run_script("context_check.py", "--report").stdout
        self.assertIn("25% full", out)

    def test_hook_fires_once_at_threshold(self):
        path = self.session("current", [self.usage(300_000)])
        event = json.dumps({"session_id": "current", "transcript_path": str(path)})
        first = self.run_script("context_check.py", stdin=event).stdout
        second = self.run_script("context_check.py", stdin=event).stdout
        self.assertIn("75% full", first)
        self.assertEqual(second, "")

    def test_hook_quiet_below_threshold(self):
        path = self.session("current", [self.usage(100_000)])
        event = json.dumps({"session_id": "current", "transcript_path": str(path)})
        self.assertEqual(self.run_script("context_check.py", stdin=event).stdout, "")


if __name__ == "__main__":
    unittest.main()
