import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "plugins/personal-workflows/skills/weekly-retro/scripts/collect_messages.py"
)


def timestamp(days_ago: int = 0, minutes: int = 0) -> str:
    moment = datetime.datetime.now(datetime.timezone.utc)
    moment += datetime.timedelta(minutes=minutes, days=-days_ago)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def typed(uuid: str, content, **fields) -> dict:
    row = {
        "type": "user",
        "uuid": uuid,
        "timestamp": timestamp(),
        "cwd": "/nowhere/demo-repo",
        "entrypoint": "cli",
        "promptSource": "typed",
        "version": "9.9.9",
        "origin": {"kind": "human"},
        "message": {"role": "user", "content": content},
    }
    row.update(fields)
    return row


def replied(*blocks: dict) -> dict:
    return {
        "type": "assistant",
        "timestamp": timestamp(),
        "entrypoint": "cli",
        "message": {"role": "assistant", "content": list(blocks)},
    }


class CollectMessagesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.projects_dir = self.home / "projects"
        self.output = self.home / "retro" / "this-week.md"
        self.projects_dir.mkdir()

    def write_session(self, session_id: str, *rows) -> None:
        folder = self.projects_dir / "-nowhere-demo-repo"
        folder.mkdir(exist_ok=True)
        lines = [row if isinstance(row, str) else json.dumps(row) for row in rows]
        (folder / (session_id + ".jsonl")).write_text("\n".join(lines) + "\n")

    def collect(self, *options: str, exit_code: int = 0) -> str:
        command = [sys.executable, "-B", str(SCRIPT)]
        command += ["--projects-dir", str(self.projects_dir), "--output", str(self.output)]
        result = subprocess.run(
            command + list(options),
            env=dict(os.environ, HOME=str(self.home)),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, exit_code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def collected(self, *options: str) -> str:
        self.collect(*options)
        return self.output.read_text()

    def test_keeps_a_message_typed_in_the_terminal(self):
        self.write_session("one", typed("a", "use the shared button"))
        self.assertIn("[said] use the shared button", self.collected())

    def test_keeps_a_message_typed_in_the_desktop_app(self):
        row = typed("a", [{"type": "text", "text": "keep it short"}], entrypoint="claude-desktop", promptSource="sdk")
        self.write_session("one", row)
        self.assertIn("[said] keep it short", self.collected())

    def test_keeps_a_message_sent_while_the_agent_was_working(self):
        queued = {
            "type": "attachment",
            "uuid": "a",
            "timestamp": timestamp(),
            "entrypoint": "cli",
            "attachment": {"type": "queued_command", "origin": {"kind": "human"}, "prompt": "not that file"},
        }
        self.write_session("one", queued)
        self.assertIn("[said while working] not that file", self.collected())

    def test_names_the_tool_a_person_refused(self):
        call = {"type": "tool_use", "id": "call-1", "name": "Bash", "input": {"command": "git push --force"}}
        refusal = typed(
            "b",
            [{"type": "tool_result", "tool_use_id": "call-1", "content": "refused"}],
            toolDenialKind="user-rejected",
        )
        del refusal["origin"]
        self.write_session("one", typed("a", "ship it"), replied(call), refusal)
        self.assertRegex(self.collected(), r"\[refused\] Bash .*git push --force")

    def test_shows_what_the_agent_said_just_before(self):
        reply = replied({"type": "text", "text": "I added a new modal."})
        self.write_session("one", reply, typed("a", "reuse the old one"))
        self.assertIn("before: I added a new modal.", self.collected())

    def test_leaves_out_automated_sessions(self):
        self.write_session("one", typed("a", "from a person"))
        self.write_session("auto", typed("b", "from a scheduled run", entrypoint="sdk-cli"))
        collected = self.collected()
        self.assertIn("from a person", collected)
        self.assertNotIn("from a scheduled run", collected)

    def test_leaves_out_task_notifications(self):
        notification = typed("b", "background task finished", origin={"kind": "task-notification"})
        self.write_session("one", typed("a", "from a person"), notification)
        collected = self.collected()
        self.assertIn("from a person", collected)
        self.assertNotIn("background task finished", collected)

    def test_leaves_out_the_retros_own_session(self):
        self.write_session("one", typed("a", "from an earlier session"))
        self.write_session("retro", typed("b", "run the retro"))
        collected = self.collected("--skip-session", "retro")
        self.assertIn("from an earlier session", collected)
        self.assertNotIn("run the retro", collected)

    def test_leaves_out_messages_older_than_the_start_date(self):
        old = typed("a", "from last month", timestamp=timestamp(days_ago=30))
        self.write_session("one", old, typed("b", "from today"))
        collected = self.collected()
        self.assertIn("from today", collected)
        self.assertNotIn("from last month", collected)

    def test_replaces_pasted_text_with_a_marker(self):
        pasted = 'look <pasted_content id="1">a long log</pasted_content id="1"> here'
        self.write_session("one", typed("a", pasted))
        self.assertIn("look [pasted text] here", self.collected())

    def test_counts_a_repeated_message_once(self):
        self.write_session("one", typed("a", "same message"))
        self.write_session("resumed", typed("a", "same message"), typed("b", "a new one", timestamp=timestamp(minutes=1)))
        self.assertEqual(self.collected().count("same message"), 1)

    def test_fails_when_no_human_message_is_recognised(self):
        row = typed("a", "hello")
        del row["origin"]
        self.write_session("one", row)
        self.assertIn("format may have changed", self.collect(exit_code=1))
        self.assertFalse(self.output.exists())

    def test_warns_when_only_some_sessions_are_unrecognised(self):
        row = typed("b", "hello")
        del row["origin"]
        self.write_session("one", typed("a", "from a person"))
        self.write_session("two", row)
        printed = self.collect()
        self.assertIn("WARNING", printed)
        self.assertIn("9.9.9", printed)

    def test_reports_a_quiet_week_without_failing(self):
        self.write_session("one", typed("a", "from last month", timestamp=timestamp(days_ago=30)))
        self.assertIn("quiet week", self.collect())

    def test_skips_a_half_written_line(self):
        self.write_session("one", typed("a", "a whole line"), '{"type": "user", "uu')
        self.assertIn("unreadable lines: 1", self.collect())
        self.assertIn("a whole line", self.output.read_text())

    def test_prints_no_message_text_with_the_counts(self):
        reply = replied({"type": "text", "text": "private reply"})
        self.write_session("one", reply, typed("a", "private message"))
        printed = self.collect("--counts")
        self.assertIn("messages: 1", printed)
        self.assertNotIn("private", printed)
        self.assertFalse(self.output.exists())

    def test_keeps_the_reason_given_with_a_refusal(self):
        call = {"type": "tool_use", "id": "call-1", "name": "Bash", "input": {"command": "git push"}}
        reason = "Refused. To tell you how to proceed, the user said:\nopen a branch\nfirst <system-reminder>x</system-reminder>"
        refusal = typed(
            "b",
            [{"type": "tool_result", "tool_use_id": "call-1", "content": [{"type": "text", "text": reason}]}],
            toolDenialKind="user-rejected",
        )
        del refusal["origin"]
        self.write_session("one", typed("a", "ship it"), replied(call), refusal)
        self.assertRegex(self.collected(), r"\[refused\] Bash .*git push.* the user said: open a branch first\n")

    def test_skips_every_session_it_is_told_to(self):
        self.write_session("one", typed("a", "from an earlier session"))
        self.write_session("old-retro", typed("b", "last retro"))
        self.write_session("retro", typed("c", "this retro"))
        collected = self.collected("--skip-session", "old-retro", "--skip-session", "retro")
        self.assertIn("from an earlier session", collected)
        self.assertNotIn("last retro", collected)
        self.assertNotIn("this retro", collected)

    def test_fails_when_there_are_no_transcript_files(self):
        self.assertIn("no transcript files", self.collect(exit_code=1))
        self.assertFalse(self.output.exists())

    @unittest.skipIf(os.geteuid() == 0, "root can read every folder")
    def test_fails_when_a_project_folder_cannot_be_read(self):
        self.write_session("one", typed("a", "from a person"))
        locked = self.projects_dir / "-nowhere-locked"
        locked.mkdir()
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o700)
        printed = self.collect(exit_code=1)
        self.assertIn("could not read", printed)
        self.assertNotIn("Traceback", printed)
        self.assertFalse(self.output.exists())

    def test_fails_when_no_recent_file_has_a_readable_date(self):
        self.write_session("one", {"kind": "user", "time": timestamp()})
        self.assertIn("readable date", self.collect(exit_code=1))
        self.assertFalse(self.output.exists())

    def test_warns_when_one_session_uses_unfamiliar_keys(self):
        self.write_session("one", typed("a", "from a person"))
        self.write_session("two", {"kind": "user", "time": timestamp()})
        self.assertIn("WARNING", self.collect())

    def test_warns_when_one_session_has_no_readable_date(self):
        undated = typed("b", "hello")
        del undated["timestamp"]
        self.write_session("one", typed("a", "from a person"))
        self.write_session("two", undated)
        self.assertIn("WARNING", self.collect())

    def test_warns_when_one_session_has_only_broken_lines(self):
        self.write_session("one", typed("a", "from a person"))
        self.write_session("two", "not json")
        self.assertIn("WARNING", self.collect())

    def test_ignores_a_file_that_only_holds_metadata(self):
        self.write_session("one", typed("a", "from a person"))
        self.write_session("two", {"type": "ai-title", "aiTitle": "made up"})
        self.assertNotIn("WARNING", self.collect())

    def test_recognises_a_session_whose_only_human_message_is_old(self):
        old = typed("a", "from last month", timestamp=timestamp(days_ago=30))
        self.write_session("one", old, replied({"type": "text", "text": "still going"}))
        self.assertIn("no human message recognised: 0", self.collect())

    def test_warns_when_sessions_were_read_without_any_new_message(self):
        old = typed("a", "from last month", timestamp=timestamp(days_ago=30))
        self.write_session("one", old, replied({"type": "text", "text": "still going"}))
        self.assertIn("WARNING", self.collect())

    def test_marks_a_session_whose_folder_is_gone(self):
        self.write_session("one", typed("a", "from a removed worktree", cwd=str(self.home / "old-worktree")))
        self.assertIn("| old-worktree (folder gone) |", self.collected())

    def test_shows_the_repo_name_for_a_folder_that_still_exists(self):
        repo = self.home / "demo-repo"
        (repo / "src").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        self.write_session("one", typed("a", "from a live repo", cwd=str(repo / "src")))
        self.assertIn("| demo-repo |", self.collected())


if __name__ == "__main__":
    unittest.main()
