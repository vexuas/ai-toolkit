import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Optional

SETUP_DIR = Path(__file__).resolve().parent.parent / "laptop-setup" / "session-names"
SCRIPT = SETUP_DIR / "name-session.py"

FAKE_CLAUDE = """#!/bin/sh
printf '%s\\0' "$@" > "$FAKE_DIR/args"
printf '%s\\n' "$AI_TOOLKIT_NAMING_SESSION" "$PWD" > "$FAKE_DIR/context"
printf '%s' "$FAKE_ANSWER"
echo "a warning" >&2
exit "${FAKE_EXIT:-0}"
"""

SHORT_TIMEOUT_RUN = """
import importlib.util, sys
spec = importlib.util.spec_from_file_location("name_session", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.HAIKU_TIMEOUT_SECONDS = 0.2
module.main()
"""


def load_script():
    spec = importlib.util.spec_from_file_location("name_session", str(SCRIPT))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_user_row(content: str, **fields) -> dict:
    return dict({"type": "user", "message": {"role": "user", "content": content}}, **fields)


class TempFolderTestCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()


class NameSessionTest(TempFolderTestCase):
    def setUp(self):
        super().setUp()
        fake = self.temp / "bin" / "claude"
        fake.parent.mkdir()
        fake.write_text(FAKE_CLAUDE)
        fake.chmod(0o755)
        self.transcript = self.temp / "session.jsonl"
        self.install_folder = self.temp / ".claude" / "session-names"
        self.install_folder.mkdir(parents=True)
        (self.install_folder / "ticket-prefixes.txt").write_text("demo\nSHOP\n")
        self.env = {
            "PATH": str(fake.parent) + os.pathsep + os.environ["PATH"],
            "HOME": str(self.temp),
            "FAKE_DIR": str(self.temp),
            "TMPDIR": tempfile.gettempdir(),
            "FAKE_ANSWER": "fix the login\n",
            "CLAUDE_CODE_ENTRYPOINT": "cli",
        }

    def run_hook(self, stdin: str, command: list = None) -> str:
        result = subprocess.run(
            command or [sys.executable, "-B", str(SCRIPT)],
            input=stdin,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return result.stdout

    def build_payload(self, message: str, **fields) -> str:
        data = {"prompt": message, "cwd": str(self.temp), "transcript_path": str(self.transcript)}
        data.update(fields)
        return json.dumps(data)

    def run_and_read_title(self, message: str, **fields) -> Optional[str]:
        output = self.run_hook(self.build_payload(message, **fields))
        if not output:
            return None
        specific = json.loads(output)["hookSpecificOutput"]
        self.assertEqual(specific["hookEventName"], "UserPromptSubmit")
        return specific["sessionTitle"]

    def claude_args(self) -> list:
        return (self.temp / "args").read_text().split("\0")[:-1]

    def claude_context(self) -> list:
        return (self.temp / "context").read_text().splitlines()

    def was_claude_called(self) -> bool:
        return (self.temp / "args").exists()

    def make_repo(self, branch: str) -> str:
        repo = self.temp / "repo"
        for command in (["init", "-q", str(repo)], ["-C", str(repo), "checkout", "-q", "-b", branch]):
            subprocess.run(["git"] + command, env=self.env, check=True, capture_output=True)
        return str(repo)

    def test_takes_the_ticket_from_a_linear_link(self):
        message = "look at https://linear.app/demo-team/issue/demo-12/fix-login please"
        self.assertEqual(self.run_and_read_title(message), "[DEMO-12] Fix the login")

    def test_takes_the_ticket_from_a_lower_case_branch(self):
        repo = self.make_repo("feature/demo-34-fix-login")
        self.assertEqual(self.run_and_read_title("the login is broken", cwd=repo), "[DEMO-34] Fix the login")

    def test_prefers_the_message_over_the_branch(self):
        repo = self.make_repo("feature/demo-34-fix-login")
        self.assertEqual(self.run_and_read_title("do DEMO-12", cwd=repo), "[DEMO-12] Fix the login")

    def test_uses_just_the_words_without_a_ticket(self):
        self.assertEqual(self.run_and_read_title("the login is broken"), "Fix the login")

    def test_sends_only_the_start_of_a_long_message(self):
        self.run_and_read_title("a" * 1999 + "yz")
        self.assertIn("a" * 1999 + "y\n</message>", self.claude_args()[1])

    def test_calls_haiku_without_our_settings_or_tools(self):
        self.run_and_read_title("the login is broken")
        args = self.claude_args()
        self.assertIn("--setting-sources=", args)
        self.assertIn("--strict-mcp-config", args)
        self.assertEqual(args[args.index("--tools") + 1], "")

    def test_marks_the_haiku_call_as_our_own(self):
        self.run_and_read_title("the login is broken")
        self.assertEqual(self.claude_context()[0], "1")

    def test_runs_haiku_outside_the_project(self):
        self.run_and_read_title("the login is broken")
        self.assertEqual(Path(self.claude_context()[1]).resolve(), Path(tempfile.gettempdir()).resolve())

    def test_tidies_what_haiku_says(self):
        answers = {
            '"Fix the login."': "[DEMO-12] Fix the login",
            "fix-login-mobile-bug": "[DEMO-12] Fix login mobile bug",
            "DEMO-12: fix the login": "[DEMO-12] Fix the login",
            "demo-12-fix-login": "[DEMO-12] Fix login",
            "fix the sign-in page": "[DEMO-12] Fix the sign-in page",
            "**Fix login**": "[DEMO-12] Fix login",
            "**Fix login**.": "[DEMO-12] Fix login",
        }
        for answer, expected in answers.items():
            with self.subTest(answer=answer):
                self.env["FAKE_ANSWER"] = answer
                self.assertEqual(self.run_and_read_title("DEMO-12 login"), expected)

    def test_gives_no_name_when_haiku_rambles(self):
        answers = ["", "  \n", '""', "DEMO-12", "fix login\nor maybe not", "here is a name for this coding session"]
        for answer in answers:
            with self.subTest(answer=answer):
                self.env["FAKE_ANSWER"] = answer
                self.assertIsNone(self.run_and_read_title("DEMO-12 login"))

    def test_gives_no_name_when_haiku_replies_to_the_message(self):
        answers = [
            "I can't help with that",
            "I\u2019m not sure",
            "Please share the message",
            "**Sorry, no message**",
            "sure thing",
            "Unfortunately I cannot",
        ]
        for answer in answers:
            with self.subTest(answer=answer):
                self.env["FAKE_ANSWER"] = answer
                self.assertIsNone(self.run_and_read_title("DEMO-12 login"))

    def test_keeps_names_that_only_look_like_a_reply(self):
        for answer in ("I/O errors", "i18n setup", "iOS crash"):
            with self.subTest(answer=answer):
                self.env["FAKE_ANSWER"] = answer
                self.assertEqual(self.run_and_read_title("the login is broken"), answer)

    def read_last_error(self) -> str:
        return (self.install_folder / "last-error.txt").read_text()

    def test_saves_why_haiku_failed_without_the_message(self):
        self.env.update(FAKE_EXIT="1", FAKE_ANSWER="Not logged in")
        self.assertIsNone(self.run_and_read_title("the login is broken"))
        self.assertIn("exit code 1: Not logged in", self.read_last_error())
        self.assertNotIn("the login is broken", self.read_last_error())

    def test_waits_when_there_is_no_task_yet(self):
        self.env["FAKE_ANSWER"] = "NONE\n"
        self.assertIsNone(self.run_and_read_title("hi"))

    def test_uses_just_the_ticket_without_a_task(self):
        self.env["FAKE_ANSWER"] = "None."
        self.assertEqual(self.run_and_read_title("DEMO-12"), "[DEMO-12]")

    def test_only_links_count_as_tickets_without_prefixes(self):
        (self.install_folder / "ticket-prefixes.txt").unlink()
        self.assertEqual(self.run_and_read_title("do DEMO-12"), "Fix the login")
        link = "do https://linear.app/demo-team/issue/DEMO-12"
        self.assertEqual(self.run_and_read_title(link), "[DEMO-12] Fix the login")

    def test_gives_no_name_when_claude_is_missing(self):
        self.env["PATH"] = str(self.temp / "nothing-here")
        self.assertIsNone(self.run_and_read_title("DEMO-12 the login is broken"))
        self.assertIn("Couldn't find claude", self.read_last_error())

    def test_gives_no_name_when_haiku_is_too_slow(self):
        (self.temp / "bin" / "claude").write_text("#!/bin/sh\nexec sleep 30\n")
        command = [sys.executable, "-B", "-c", SHORT_TIMEOUT_RUN, str(SCRIPT)]
        self.assertEqual(self.run_hook(self.build_payload("the login is broken"), command), "")
        self.assertIn("Haiku took longer than", self.read_last_error())

    def test_leaves_a_named_session_alone(self):
        self.assertIsNone(self.run_and_read_title("DEMO-12", session_title="my name"))
        self.assertFalse(self.was_claude_called())

    def write_earlier_messages(self, count: int) -> None:
        self.transcript.write_text((json.dumps(build_user_row("hi", origin={"kind": "human"})) + "\n") * count)

    def test_tries_again_on_the_next_message(self):
        self.write_earlier_messages(2)
        self.assertEqual(self.run_and_read_title("the login is broken"), "Fix the login")

    def test_stops_trying_after_the_third_message(self):
        self.write_earlier_messages(3)
        self.assertIsNone(self.run_and_read_title("DEMO-12"))
        self.assertFalse(self.was_claude_called())

    def test_leaves_a_scripted_run_alone(self):
        self.env["CLAUDE_CODE_ENTRYPOINT"] = "sdk-cli"
        self.assertIsNone(self.run_and_read_title("DEMO-12"))
        self.assertFalse(self.was_claude_called())

    def test_leaves_our_own_call_alone(self):
        self.env["AI_TOOLKIT_NAMING_SESSION"] = "1"
        self.assertIsNone(self.run_and_read_title("DEMO-12"))
        self.assertFalse(self.was_claude_called())

    def test_names_the_first_message_after_a_command(self):
        rows = [
            build_user_row("<command-name>/model</command-name>"),
            build_user_row("<bash-input>ls</bash-input>"),
            {"type": "assistant", "message": {"role": "assistant", "content": []}},
        ]
        self.transcript.write_text("".join(json.dumps(row) + "\n" for row in rows) + "not json\n[1]\n")
        self.assertEqual(self.run_and_read_title("the login is broken"), "Fix the login")

    def test_lets_the_message_through_on_odd_input(self):
        inputs = {
            "nothing": "",
            "not JSON": "{oops",
            "a list": "[1]",
            "no fields": "{}",
            "no transcript path": json.dumps({"prompt": "hi"}),
            "a number for a message": self.build_payload(12),
            "an empty message": self.build_payload("  "),
            "a folder for a transcript": self.build_payload("hi", transcript_path=str(self.temp)),
            "a null byte": self.build_payload("hi\0there"),
            "a broken character": self.build_payload("hi \ud800"),
        }
        for name, stdin in inputs.items():
            with self.subTest(name):
                self.assertEqual(self.run_hook(stdin), "")

    def test_names_the_session_when_the_folder_is_gone(self):
        self.assertEqual(self.run_and_read_title("DEMO-12", cwd=str(self.temp / "gone")), "[DEMO-12] Fix the login")


class FindTicketTest(unittest.TestCase):
    def setUp(self):
        script = load_script()
        self.find_ticket = lambda message, branch: script.find_ticket(message, branch, {"DEMO"})

    def test_ignores_lookalikes_in_a_message(self):
        message = "UTF-8, PR-12, STEP-1, CVE-2027-1234, demo-12, MY-DEMO-12"
        self.assertIsNone(self.find_ticket(message, ""))

    def test_finds_a_ticket_after_a_lookalike(self):
        self.assertEqual(self.find_ticket("keep UTF-8 for DEMO-12.", ""), "DEMO-12")

    def test_ignores_lookalikes_in_a_branch(self):
        for branch in (
            "release-2", "fix/utf-8", "python-3-upgrade", "feature/next-15", "sprint-12", "fix-demo-12", "main", "",
        ):
            with self.subTest(branch=branch):
                self.assertIsNone(self.find_ticket("", branch))

    def test_finds_a_ticket_in_a_later_part_of_a_branch(self):
        self.assertEqual(self.find_ticket("", "release-2/demo-12_login"), "DEMO-12")


class ApplyTest(TempFolderTestCase):
    def setUp(self):
        super().setUp()
        self.settings = self.temp / ".claude" / "settings.json"
        self.installed_script = self.temp / ".claude" / "session-names" / "name-session.py"
        self.settings.parent.mkdir()

    def apply(self, *prefixes: str, exit_code: int = 0) -> str:
        result = subprocess.run(
            ["bash", str(SETUP_DIR / "apply.sh"), *prefixes],
            env={"HOME": str(self.temp), "PATH": os.environ["PATH"]},
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(result.returncode, exit_code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def read_hook_commands(self) -> list:
        groups = json.loads(self.settings.read_text())["hooks"]["UserPromptSubmit"]
        return [hook["command"] for group in groups for hook in group["hooks"]]

    def test_adds_only_our_hook_when_run_twice(self):
        other = {"hooks": [{"type": "command", "command": "echo other"}]}
        before = {"model": "demo", "hooks": {"UserPromptSubmit": [other], "Stop": [other]}}
        self.settings.write_text(json.dumps(before))
        self.apply()
        self.apply()
        after = json.loads(self.settings.read_text())
        ours = after["hooks"]["UserPromptSubmit"].pop()["hooks"]
        self.assertEqual(after, before)
        self.assertEqual(len(ours), 1)
        self.assertEqual((ours[0]["type"], ours[0]["timeout"]), ("command", 10))
        self.assertIn('/usr/bin/python3 "$HOME/.claude/session-names/name-session.py"', ours[0]["command"])
        self.assertEqual(self.installed_script.read_bytes(), SCRIPT.read_bytes())

    def test_keeps_the_prefixes_when_run_again_without_any(self):
        self.assertIn("No ticket prefixes yet", self.apply())
        self.apply("DEMO", "SHOP")
        self.assertNotIn("No ticket prefixes yet", self.apply())
        prefixes = self.installed_script.parent / "ticket-prefixes.txt"
        self.assertEqual(prefixes.read_text().split(), ["DEMO", "SHOP"])

    def test_works_on_a_new_laptop(self):
        shutil.rmtree(self.settings.parent)
        self.apply()
        self.assertEqual(len(self.read_hook_commands()), 1)

    def test_backs_up_the_old_files(self):
        self.settings.write_text('{"model": "demo"}')
        self.installed_script.parent.mkdir()
        self.installed_script.write_text("old script")
        output = self.apply()
        (backup,) = (self.installed_script.parent / "backups").iterdir()
        self.assertIn(str(backup), output)
        self.assertEqual((backup / "claude-settings.json").read_text(), '{"model": "demo"}')
        self.assertEqual((backup / "name-session.py").read_text(), "old script")

    def test_leaves_broken_settings_alone(self):
        for broken in ("{oops", "", "[]"):
            with self.subTest(settings=broken):
                self.settings.write_text(broken)
                self.assertIn("Nothing was changed", self.apply(exit_code=1))
                self.assertEqual(self.settings.read_text(), broken)
                self.assertFalse(self.installed_script.parent.exists())

    def test_hook_lets_the_message_through_without_the_script(self):
        self.apply()
        shutil.rmtree(self.installed_script.parent)
        (command,) = self.read_hook_commands()
        result = subprocess.run(
            command,
            shell=True,
            input="{}",
            env={"HOME": str(self.temp), "PATH": os.environ["PATH"]},
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual((result.returncode, result.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
