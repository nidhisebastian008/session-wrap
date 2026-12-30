"""Run with: python3 -m unittest discover tests"""
import json
import os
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
