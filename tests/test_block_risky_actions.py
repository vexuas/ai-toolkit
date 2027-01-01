import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parent.parent / "plugins" / "personal-workflows"
SCRIPT = PLUGIN_DIR / "hooks" / "block_risky_actions.py"
HOOKS_JSON = PLUGIN_DIR / "hooks" / "hooks.json"
UNCLEAR_BRANCH = "Name the branch"
UNREADABLE_BODY = "couldn't read what this sends"
ENV = dict(
    os.environ,
    GIT_CONFIG_GLOBAL=os.devnull,
    GIT_AUTHOR_NAME="Sam",
    GIT_AUTHOR_EMAIL="sam@example.com",
    GIT_COMMITTER_NAME="Sam",
    GIT_COMMITTER_EMAIL="sam@example.com",
)


def git(folder, *args):
    subprocess.run(["git", "-C", str(folder)] + list(args), env=ENV, check=True, capture_output=True)


def make_repo(root: Path, name: str, default: str = "main") -> Path:
    """A clone of a local bare origin, checked out on the default branch."""
    origin, seed, clone = root / (name + "-origin.git"), root / (name + "-seed"), root / name
    git(root, "init", "--bare", "-b", default, str(origin))
    git(root, "init", "-b", default, str(seed))
    git(seed, "commit", "--allow-empty", "-m", "start")
    git(seed, "push", str(origin), default)
    git(root, "clone", str(origin), str(clone))
    return clone


def run_hook(payload, command=None, env=ENV):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run(
        command or [sys.executable, "-B", str(SCRIPT)],
        input=text,
        env=env,
        shell=isinstance(command, str),
        capture_output=True,
        text=True,
    )


class HookTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name).resolve()
        cls.repo = make_repo(cls.root, "repo")

    def read_reason(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        if not result.stdout:
            return None
        output = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(output["permissionDecision"], "deny")
        return output["permissionDecisionReason"]

    def bash(self, command, folder=None):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(folder or self.repo)}
        return self.read_reason(run_hook(payload))

    def linear(self, tool, tool_input, folder=None):
        payload = {"tool_name": "mcp__linear__" + tool, "tool_input": tool_input, "cwd": str(folder or self.repo)}
        return self.read_reason(run_hook(payload))

    def assert_blocked(self, commands, folder=None, message="Blocked by the personal-workflows plugin"):
        for command in commands:
            with self.subTest(command=command):
                self.assertIn(message, self.bash(command, folder) or "allowed")

    def assert_allowed(self, commands, folder=None):
        for command in commands:
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command, folder))


class LinearToolTest(HookTestCase):
    def test_blocked_tools(self):
        matcher = json.loads(HOOKS_JSON.read_text())["hooks"]["PreToolUse"][1]["matcher"]
        for tool, tool_input in (
            ("MergePullRequest", {}),
            ("EnablePullRequestAutoMerge", {}),
            ("SubmitPullRequestReview", {}),
            ("UpdatePullRequest", {"statusAction": "convertToDraft"}),
            ("UpdatePullRequest", {"statusAction": "markReadyForReview"}),
        ):
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertRegex("mcp__claude_ai_Linear__" + tool, matcher)
                self.assertIn("Blocked by the personal-workflows plugin", self.linear(tool, tool_input) or "allowed")

    def test_title_update_is_allowed(self):
        self.assertIsNone(self.linear("UpdatePullRequest", {"title": "Fix the parser"}))


class PushTest(HookTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.on_feature = make_repo(cls.root, "on-feature")
        git(cls.on_feature, "switch", "-c", "feature/y")
        git(cls.on_feature, "push", "-u", "origin", "feature/y")
        cls.tracks_main = make_repo(cls.root, "tracks-main")
        git(cls.tracks_main, "switch", "-c", "feature/z", "--track", "origin/main")
        git(cls.tracks_main, "config", "push.default", "upstream")
        cls.trunk = make_repo(cls.root, "trunk", "trunk")
        cls.detached = make_repo(cls.root, "detached")
        git(cls.detached, "switch", "--detach")

    def test_bare_pushes_on_main(self):
        self.assert_blocked([
            "git push",
            "git push origin HEAD",
            "git push -u origin @",
            "git add -A && git commit -m x && git push",
            "git push -o ci.skip origin",
            'git push origin "$(git branch --show-current)"',
            'cd "$(git rev-parse --show-toplevel)" && git push',
            "git checkout -- README.md && git push",
        ])

    def test_pushes_to_main_from_anywhere(self):
        self.assert_blocked([
            "git push origin main",
            "git push origin master",
            "git push origin develop",
            "git push origin HEAD:develop",
            "git push origin HEAD:main",
            "git push origin +HEAD:refs/heads/main",
            "git push origin --delete main",
            "git push origin :main",
            "git push --all",
            "git push --branches",
            "git push --mirror",
            "git push origin 'refs/heads/*'",
            "git push origin :",
            "git push origin main 2>&1 | cat",
            "git push origin main>/dev/null",
            "git push --repo origin origin main",
            "git checkout main && git push",
            "git switch main && git push origin HEAD",
            "git checkout -b main && git push",
            'bash -c "git push origin main"',
            "sh -lc 'git push origin main'",
            "FOO=1 sudo git push origin main",
            "timeout 60 git push origin main",
            "if true; then git push origin main; fi",
            "git \\\n  push origin main",
            "cat <<EOF\nit's fine\nEOF\ngit push origin main",
            "echo 'unclosed\ngit push origin main",
            f"git -C {self.repo} push",
            f"cd {self.repo} && git push",
        ], self.on_feature)

    def test_going_back_to_the_branch_we_were_on(self):
        self.assert_allowed([
            "git checkout main && git pull && git checkout - && git merge main && git push",
            "git switch main && git switch - && git push",
            "git checkout HEAD && git push",
            "git checkout . && git push",
        ], self.on_feature)
        self.assert_blocked(["git checkout - && git push", "git checkout -t origin/main && git push"], self.on_feature)

    def test_new_branches(self):
        push = " feature/q && git push -u origin HEAD"
        self.assert_allowed([
            "git switch --create" + push,
            "git switch --create=feature/q && git push -u origin HEAD",
            "git switch --force-create" + push,
            "git switch --orphan" + push,
            "git checkout --orphan" + push,
            "git checkout -qb" + push,
            "git switch -qc" + push,
            "git checkout -t origin/feature/new && git push",
            "git checkout --track=direct origin/feature/new && git push",
        ])

    def test_branch_we_cannot_follow(self):
        self.assert_blocked([
            "gh pr checkout 12 && git push",
            "gh -R sam/demo pr checkout 12 && git push origin HEAD",
            "git checkout some-other && git push",
            'git switch "$BRANCH" && git push',
        ], self.on_feature, UNCLEAR_BRANCH)

    def test_apostrophes_in_comments(self):
        self.assert_blocked(["# What's on main\ngit push origin main\n# that's it"], self.on_feature)
        self.assert_allowed([
            "# don't\ngit commit -m 'notes\ngit push origin main'",
            "git push origin feature/y # it's fine",
        ], self.on_feature)

    def test_branch_cleanup(self):
        self.assert_allowed([
            "git branch --merged | xargs -r git push origin --delete",
            "git push origin -d",
            "git push --delete origin",
            "git push -h",
        ])
        self.assert_blocked(["git push origin -d main", "git push -o --help origin main"])

    def test_message_names_what_was_blocked(self):
        for command, action in (
            ("git push origin develop", "pushing to develop."),
            ("git push origin 'refs/heads/*'", "pushing several branches at once."),
        ):
            with self.subTest(command=command):
                reason = self.bash(command) or "allowed"
                self.assertIn(action, reason)
                self.assertTrue(reason.endswith("they'll have to do this one themselves."), reason)

    def test_cd_inside_brackets_does_not_carry_on(self):
        self.assert_blocked([
            f"(cd {self.on_feature} && git status); git push",
            f"echo $(cd {self.on_feature} && pwd) && git push",
        ])

    def test_unclear_target(self):
        self.assert_blocked([
            "git push origin $BRANCH",
            'git push origin "$(cat branch.txt)"',
            'cd "$SOMEWHERE" && git push',
            "git -C missing push origin HEAD",
        ], self.on_feature, UNCLEAR_BRANCH)
        self.assert_blocked(["git push", "git push origin HEAD"], self.detached, UNCLEAR_BRANCH)

    def test_default_branch_git_knows_about(self):
        self.assert_blocked(["git push", "git push origin trunk"], self.trunk)

    def test_feature_branch_tracking_main(self):
        self.assert_blocked(["git push"], self.tracks_main)

    def test_safe_pushes_on_a_feature_branch(self):
        self.assert_allowed([
            "git push -u origin HEAD --force-with-lease 2>&1 | cat",
            "git push --force-with-lease",
            "git push",
            'git push -u origin "$(git branch --show-current)"',
            "git push origin $(git rev-parse --abbrev-ref HEAD)",
            "git push origin main:feature/y",
            "git push origin feature/main-menu # not main",
        ], self.on_feature)

    def test_safe_commands_on_main(self):
        self.assert_allowed([
            "git switch -c feature/x && git push -u origin HEAD",
            "git checkout -B feature/x && git push",
            "git push --dry-run origin main",
            "git push -n",
            "git push --help",
            "git push --tags",
            "git push origin --tags",
            "git merge feature/x && git commit -m push",
            'git commit -m "docs: never git push origin main"',
            "git commit -F - <<'EOF'\nit's about git push origin main\ngit push origin main\nEOF",
            'git commit -m "$(cat <<\'EOF\'\ngit push origin main\nEOF\n)"',
            "echo git push origin main",
        ])


class SwitchTest(HookTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.blocks_off = make_repo(cls.root, "blocks-off")
        git(cls.blocks_off, "config", "personal-workflows.allowRiskyActions", "true")
        cls.blocks_on = make_repo(cls.root, "blocks-on")
        git(cls.blocks_on, "config", "personal-workflows.allowRiskyActions", "false")
        cls.not_boolean = make_repo(cls.root, "not-boolean")
        git(cls.not_boolean, "config", "personal-workflows.allowRiskyActions", "sometimes")

    def test_switch_allows_everything_in_that_repo(self):
        self.assert_allowed(["git push", "git push origin main", "gh pr merge 12"], self.blocks_off)
        self.assertIsNone(self.linear("MergePullRequest", {}, self.blocks_off))
        self.assert_allowed([
            f"git -C {self.blocks_off} push",
            f"cd {self.blocks_off} && git push origin main",
        ])

    def test_other_repos_stay_blocked(self):
        self.assert_blocked([f"git -C {self.blocks_off} push && git push"])
        self.assert_blocked([
            f"git -C {self.repo} push",
            f"cd {self.repo} && git push",
            f"cd {self.repo} && gh pr merge 12",
        ], self.blocks_off)

    def test_false_or_not_a_boolean_keeps_the_blocks(self):
        self.assert_blocked(["git push"], self.blocks_on)
        self.assert_blocked(["git push"], self.not_boolean)

    def test_global_switch_needs_a_repo(self):
        config = self.root / "global-config"
        config.write_text("[personal-workflows]\n\tallowRiskyActions = true\n")
        env = dict(ENV, GIT_CONFIG_GLOBAL=str(config))
        for folder, allowed in ((self.repo, True), (self.root, False), (self.root / "missing", False)):
            with self.subTest(folder=folder):
                payload = {"tool_name": "Bash", "tool_input": {"command": "git push origin main"}, "cwd": str(folder)}
                self.assertEqual(self.read_reason(run_hook(payload, env=env)) is None, allowed)

    def test_claude_cannot_flip_the_switch(self):
        self.assert_blocked([
            "git config personal-workflows.allowRiskyActions true",
            "git config --global personal-workflows.allowriskyactions true",
            "git config --type=bool PERSONAL-WORKFLOWS.ALLOWRISKYACTIONS true",
            "git config set personal-workflows.allowRiskyActions true",
            "git config --add personal-workflows.allowRiskyActions true",
            "git config --unset personal-workflows.allowRiskyActions",
            "git config unset personal-workflows.allowRiskyActions",
            "git -c personal-workflows.allowRiskyActions=true push origin main",
        ])
        self.assert_blocked(["git config --unset personal-workflows.allowRiskyActions"], self.blocks_off)

    def test_reading_the_switch_is_allowed(self):
        self.assert_allowed([
            "git config personal-workflows.allowRiskyActions",
            "git config --get personal-workflows.allowRiskyActions",
            "git config --type bool personal-workflows.allowRiskyActions",
            "git config get personal-workflows.allowRiskyActions",
        ])


class GHTest(HookTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        files = {
            "pending.json": '{"body": "one nit", "comments": []}',
            "approve.json": '{"event": "APPROVE"}',
            "merge.graphql": "mutation { mergePullRequest(input: {}) { clientMutationId } }",
            "view.graphql": "query { viewer { login } }",
            "verdict.txt": "APPROVE",
        }
        for name, text in files.items():
            (cls.repo / name).write_text(text)

    def test_gh_pr(self):
        self.assert_blocked([
            "gh pr merge",
            "gh pr -R sam/demo merge 12",
            "gh -R sam/demo pr merge 12",
            "gh pr merge 12 --auto",
            "gh pr ready 12",
            "gh pr ready 12 --undo",
            "gh pr review 12 --approve",
            "git fetch && gh pr merge 12",
            'bash -c "gh pr merge 12"',
        ])

    def test_gh_api(self):
        pulls = "gh api repos/sam/demo/pulls/12"
        self.assert_blocked([
            f"{pulls}/merge -X PUT",
            f"{pulls}/merge --method=put",
            f"{pulls}/merge -XPUT",
            "gh api -X PUT /repos/{owner}/{repo}/pulls/$N/merge",
            f"{pulls}/reviews/99/events -f event=APPROVE",
            f"{pulls}/reviews/99/events -X POST",
            f"{pulls}/reviews -f event=APPROVE",
            f"{pulls}/reviews -f 'event=REQUEST_CHANGES' -f body=no",
            f"{pulls}/reviews --input approve.json",
            f"{pulls}/reviews -F event=@approve.json",
            f"""echo '{{"event":"COMMENT"}}' | {pulls}/reviews --input -""",
            f"""{pulls}/reviews --input - <<'EOF'\n{{"event": "APPROVE"}}\nEOF""",
            f"""cat > new.json <<'EOF'\n{{"event": "APPROVE"}}\nEOF\n{pulls}/reviews --input new.json""",
        ])
        mutations = (
            "mergePullRequest",
            "enablePullRequestAutoMerge",
            "enqueuePullRequest",
            "convertPullRequestToDraft",
            "markPullRequestReadyForReview",
            "submitPullRequestReview",
        )
        self.assert_blocked([f"gh api graphql -f query='mutation {{ {name}(input: {{}}) }}'" for name in mutations])
        self.assert_blocked([
            "gh api graphql -f query='mutation { addPullRequestReview(input: {event: APPROVE}) }'",
            "gh api graphql -f query='mutation($e: E) { addPullRequestReview(input: {event: $e}) }' -f e=COMMENT",
            "gh api graphql -F query=@merge.graphql",
            "cat <<'EOF' | gh api graphql -F query=@-\nmutation { mergePullRequest(input: {}) }\nEOF",
        ])

    def test_body_we_cannot_read(self):
        pulls = "gh api repos/sam/demo/pulls/12"
        self.assert_blocked([
            f"{pulls}/reviews --input missing.json",
            f"cat approve.json | {pulls}/reviews --input -",
            f'{pulls}/reviews -f event="$EVENT"',
            "gh api graphql -F query=@missing.graphql",
            'gh api graphql -f query="$QUERY"',
            'gh api graphql -f query="$(cat merge.graphql)"',
            "gh api graphql --input missing.json",
        ], message=UNREADABLE_BODY)

    def test_ordinary_graphql_and_pending_reviews(self):
        pulls = "gh api repos/sam/demo/pulls/12"
        graphql = "gh api graphql"
        self.assert_allowed([
            f"""QUERY='query($n: Int!) {{ viewer {{ login }} }}'; {graphql} -f query="$QUERY\"""",
            f"""{graphql} -f query="$(cat <<'EOF'\nquery {{ viewer {{ login }} }}\nEOF\n)\"""",
            f"""{graphql} -F query=@- <<'EOF'\nquery Threads($n: Int!) {{ viewer {{ login }} }}\nEOF""",
            f"{pulls}/reviews -f body='@sam one nit'",
            f"{pulls}/reviews -F body=@new.md",
            f"jq -n '{{body: $b}}' | {pulls}/reviews --input -",
        ])

    def test_the_same_shapes_with_a_merge_or_an_event(self):
        pulls = "gh api repos/sam/demo/pulls/12"
        graphql = "gh api graphql"
        merge = "mergePullRequest(input: {}) { clientMutationId }"
        self.assert_blocked([
            f"""QUERY='mutation {{ {merge} }}'; {graphql} -f query="$QUERY\"""",
            f"""{graphql} -f query="$(cat <<'EOF'\nmutation {{ {merge} }}\nEOF\n)\"""",
            f"""{graphql} -F query=@- <<'EOF'\nmutation Land($n: Int!) {{ {merge} }}\nEOF""",
            f"{pulls}/reviews -f body='@sam one nit' -f event=APPROVE",
            f"{pulls}/reviews -F body=@new.md -f event=COMMENT",
            f"{pulls}/reviews -F event=@verdict.txt",
            f"jq -n --arg e APPROVE '{{event: $e}}' | {pulls}/reviews --input -",
        ])
        self.assert_blocked([
            f"""{pulls}/reviews -f event="$EVENT" --jq '{{state: .state}}'""",
        ], message=UNREADABLE_BODY)

    def test_gh_through_xargs_and_help(self):
        self.assert_blocked([
            "gh pr list --json number -q '.[].number' | xargs -n1 gh pr merge --squash",
            "cat numbers.txt | xargs -I {} gh pr merge {}",
            "gh pr merge 12 --body --help",
            "gh pr merge 12 -b -h",
        ])
        self.assert_allowed(["gh pr merge -h", "gh pr ready -h", "gh pr review 12 -h"])

    def test_safe_gh_commands(self):
        pulls = "gh api repos/sam/demo/pulls/12"
        self.assert_allowed([
            "gh pr create --draft --title 'Merge the parsers'",
            "gh pr view 12",
            "gh pr merge --help",
            "gh pr merge 12 --disable-auto",
            "gh pr comment 12 -b 'gh pr merge is next'",
            f"{pulls}/merge",
            f"{pulls}/reviews",
            f"{pulls}/reviews -f body=nit",
            f"{pulls}/reviews -X POST",
            f"{pulls}/reviews --input pending.json",
            f"{pulls}/reviews -F body=@pending.json",
            f"""echo '{{"body":"nit"}}' | {pulls}/reviews --input -""",
            f"""{pulls}/reviews --input - <<'EOF'\n{{"body": "nit"}}\nEOF""",
            "gh api graphql -f query='query($n: Int!) { viewer { login } }' -F n=1",
            "gh api graphql -F query=@view.graphql",
            "gh api graphql -f query='mutation { addPullRequestReview(input: {body: \"nit\"}) }'",
            "gh api graphql -f query='mutation { addPullRequestReviewThread(input: {}) }'",
            "gh api repos/sam/demo/issues/12/comments -f body=hello",
        ])


class HooksJSONTest(HookTestCase):
    def run_configured_command(self, plugin_root):
        command = json.loads(HOOKS_JSON.read_text())["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        payload = {"tool_name": "Bash", "tool_input": {"command": "git push origin main"}, "cwd": str(self.repo)}
        return run_hook(payload, command, dict(ENV, CLAUDE_PLUGIN_ROOT=str(plugin_root)))

    def test_configured_command_denies_a_push_to_main(self):
        self.assertIn("pushing to main", self.read_reason(self.run_configured_command(PLUGIN_DIR)) or "allowed")

    def test_broken_input_exits_1(self):
        self.assertEqual(run_hook("not json").returncode, 1)

    def test_missing_script_exits_1_because_exit_2_would_block_every_command(self):
        self.assertEqual(self.run_configured_command(self.root / "nowhere").returncode, 1)


if __name__ == "__main__":
    unittest.main()
