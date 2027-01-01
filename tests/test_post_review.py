import contextlib
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "plugins/personal-workflows/skills/review-my-pr/post_review.py"
)
spec = importlib.util.spec_from_file_location("post_review", SCRIPT)
post_review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(post_review)

REPO = "vexuas/balcony-garden"
SHA = "a" * 40

SENT_TWICE_DRAFT = "Really sorry to hold this up, but a retry sends the reminder twice. Can we mark it sent first?"
TIMEZONE_DRAFT = "OOC, should a garden with no timezone really get UTC?"
REMINDER_HOUR_DRAFT = "nit: let's keep the reminder hour in one place, so the two can't drift."
CLEANUP_DRAFT = "OOC, does anything tidy up last year's reminders? The table will keep growing otherwise."

OWN_NOTE = "The daily reminder works, though a failed send can go out twice."
THEIR_NOTE = "LGTM! Couple of questions below, mainly on the typo case"

FINDINGS = [
    ("🚫 Reminders can go out twice", "garden/reminders.py:2", SENT_TWICE_DRAFT),
    ("💬 Gardens with no timezone use UTC", "garden/schedule.py:1", TIMEZONE_DRAFT),
    ("nit: The reminder hour is set twice", "app/(main)/page.tsx:3", REMINDER_HOUR_DRAFT),
]
OFF_DIFF_FINDING = ("💬 Old reminders are never cleared", "garden/cleanup.py:12", CLEANUP_DRAFT)

CHANGED = """**What changed:**
Adds a daily reminder for thirsty plants.

| File | Description |
| ---- | ----------- |
| `garden/reminders.py` | Sends the reminder. |
"""


def build_diff(*paths: str) -> str:
    return "".join(
        "diff --git a/{0} b/{0}\n--- a/{0}\n+++ b/{0}\n@@ -0,0 +1,3 @@\n+one\n+two\n+three\n".format(p)
        for p in paths
    )


DIFF = build_diff("garden/reminders.py", "garden/schedule.py", "app/(main)/page.tsx")


def build_review(findings=FINDINGS, note=OWN_NOTE, changed=CHANGED, verdict="Needs changes") -> str:
    parts = ["**TL;DR:** Needs changes, the retry sends twice.", "**Scope:** The daily reminder."]
    if note:
        parts.append("**Main comment:** " + note)
    if changed:
        parts.append(changed)
    if findings:
        rows = "".join(
            "<tr>\n<td>{}. {}</td>\n<td>`{}`</td>\n</tr>\n".format(n, title, anchor)
            for n, (title, anchor, _) in enumerate(findings, 1)
        )
        parts.append("**Findings at a glance:**\n<table>\n<tr>\n<td>**Finding**</td>\n<td>**Anchor**</td>\n</tr>\n"
                     + rows + "</table>")
        parts.append("**Findings in detail:**")
        for n, (title, _, draft) in enumerate(findings, 1):
            parts.append("**{}. {}**\n\t- **What's going on:** detail\n\t- **Draft comment:** {}".format(n, title, draft))
    else:
        parts.append("**Findings:** none.")
    parts.append("**Checked & cleared:**\n- The schedule is fine.")
    blockers = sum(title.startswith("🚫") for title, _, _ in findings)
    parts.append("verdict: {}\nfindings: {}\nblockers: {}\ntldr: Needs changes.".format(verdict, len(findings), blockers))
    return "\n".join(parts) + "\n"


def build_inline_url(path: str, line: int) -> str:
    digest = hashlib.sha256(path.encode()).hexdigest()
    return "https://github.com/{}/pull/12/files#diff-{}R{}".format(REPO, digest, line)


def build_file_url(path: str, line: int) -> str:
    return "https://github.com/{}/blob/{}/{}?plain=1#L{}".format(REPO, SHA, path, line)


class FakeGh:
    def __init__(self, viewer_did_author, refuse_anchor=False, post_error=None):
        self.viewer_did_author, self.refuse_anchor, self.post_error = viewer_did_author, refuse_anchor, post_error
        self.posts = []

    def __call__(self, args, stdin=None):
        if args[:2] == ["pr", "diff"]:
            return DIFF
        if args[:2] == ["api", "user"]:
            return "vexuas\n"
        if args[:2] == ["api", "graphql"]:
            pr = {"headRefOid": SHA, "reviews": {"nodes": []}}
            if self.viewer_did_author is not None:
                pr["viewerDidAuthor"] = self.viewer_did_author
            return json.dumps({"data": {"repository": {"pullRequest": pr}}})
        if args[:3] == ["api", "-X", "POST"]:
            self.posts.append(json.loads(stdin))
            if self.refuse_anchor and len(self.posts) == 1:
                raise post_review.GhError("gh: Unprocessable Entity (HTTP 422)")
            if self.post_error:
                raise post_review.GhError(self.post_error)
            return json.dumps({"id": 1, "state": "PENDING"})
        if args[:1] == ["api"] and args[1].endswith("/reviews"):
            return "[]"
        raise AssertionError("unexpected gh call: {}".format(args))


class PostReviewTest(unittest.TestCase):
    def run_script(self, review, viewer_did_author, *flags, fake=None, **fake_options):
        fake = fake or FakeGh(viewer_did_author, **fake_options)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "review.md"
            path.write_text(review, encoding="utf-8")
            argv = ["post_review.py", "--repo", REPO, "--number", "12", "--sha", SHA, "--file", str(path), *flags]
            output = io.StringIO()
            with mock.patch.object(post_review, "gh", fake), mock.patch("sys.argv", argv):
                with contextlib.redirect_stdout(output):
                    post_review.main()
        return fake, output.getvalue()

    def post(self, review, viewer_did_author, **fake_options):
        fake, _ = self.run_script(review, viewer_did_author, **fake_options)
        return fake.posts

    def test_own_pr_opens_with_the_verdict_heading_and_the_note(self):
        headings = {
            "Approve": "### 🟢 Good to go",
            "Approve with a chat": "### 🔵 Good to go after a chat",
            "Needs changes": "### 🟡 Changes recommended",
            "Blocked": "### 🔴 Blocked",
        }
        for verdict, heading in headings.items():
            with self.subTest(verdict=verdict):
                findings = FINDINGS[1:] if verdict.startswith("Approve") else FINDINGS
                body = self.post(build_review(findings=findings, verdict=verdict), True)[0]["body"]
                self.assertTrue(body.startswith("{}\n\n{}\n".format(heading, OWN_NOTE)))

    def test_own_pr_links_each_issue_to_its_line(self):
        body = self.post(build_review(), True)[0]["body"]
        self.assertIn("<summary><strong>3 open issues</strong></summary>", body)
        self.assertIn("- 🚫 **Blocker:** [Reminders can go out twice]({})".format(
            build_inline_url("garden/reminders.py", 2)), body)
        self.assertIn("- 💬 **Question:** [Gardens with no timezone use UTC]({})".format(
            build_inline_url("garden/schedule.py", 1)), body)
        self.assertIn("- **Nit:** [The reminder hour is set twice]({})".format(
            build_inline_url("app/(main)/page.tsx", 3)), body)

    def test_own_pr_gets_the_file_table_and_sign_off(self):
        body = self.post(build_review(), True)[0]["body"]
        self.assertTrue(body.endswith(
            "| `garden/reminders.py` | Sends the reminder. |\n\n</details>\n\n<sub>Claude copilot review 🤖</sub>"))

    def test_someone_elses_pr_gets_the_note_and_robot_only(self):
        body = self.post(build_review(note=THEIR_NOTE, changed=""), False)[0]["body"]
        self.assertEqual(body, THEIR_NOTE + " 🤖")

    def test_own_pr_with_no_findings_says_no_open_issues(self):
        body = self.post(build_review(findings=[], verdict="Approve"), True)[0]["body"]
        self.assertIn("**No open issues** 🎉", body)

    def test_own_pr_keeps_the_full_comment_of_a_finding_off_the_diff(self):
        body = self.post(build_review(findings=FINDINGS + [OFF_DIFF_FINDING]), True)[0]["body"]
        self.assertIn("- 💬 **Question:** [Old reminders are never cleared]({})\n  > {}".format(
            build_file_url("garden/cleanup.py", 12), CLEANUP_DRAFT), body)

    def test_someone_elses_pr_keeps_the_full_comment_of_a_finding_off_the_diff(self):
        review = build_review(findings=FINDINGS + [OFF_DIFF_FINDING], note=THEIR_NOTE, changed="")
        body = self.post(review, False)[0]["body"]
        self.assertEqual(body, "{}\n\nOne that didn't fit on a line:\n- [`garden/cleanup.py:12`]({}): {}\n\n🤖".format(
            THEIR_NOTE, build_file_url("garden/cleanup.py", 12), CLEANUP_DRAFT))

    def test_own_pr_puts_every_finding_in_the_main_comment_after_a_422(self):
        retry = self.post(build_review(), True, refuse_anchor=True)[1]
        self.assertNotIn("comments", retry)
        for _, _, draft in FINDINGS:
            self.assertIn("  > " + draft, retry["body"])

    def test_someone_elses_pr_puts_every_finding_in_the_main_comment_after_a_422(self):
        retry = self.post(build_review(note=THEIR_NOTE, changed=""), False, refuse_anchor=True)[1]
        self.assertNotIn("comments", retry)
        for _, _, draft in FINDINGS:
            self.assertIn("): " + draft, retry["body"])
        self.assertTrue(retry["body"].endswith("\n\n🤖"))

    def test_dry_run_shows_the_own_pr_layout_and_posts_nothing(self):
        fake, output = self.run_script(build_review(), True, "--dry-run")
        printed = json.loads(output)
        self.assertEqual((printed["format"], printed["on_post"]), ("own PR", "publish"))
        self.assertEqual(fake.posts, [])

    def test_dry_run_shows_someone_elses_layout_and_posts_nothing(self):
        fake, output = self.run_script(build_review(note=THEIR_NOTE), False, "--dry-run")
        printed = json.loads(output)
        self.assertEqual((printed["format"], printed["on_post"]), ("someone else's PR", "leave pending"))
        self.assertEqual(fake.posts, [])

    def test_inline_comments_are_the_drafts_and_only_signed_on_your_own_pr(self):
        drafts = [SENT_TWICE_DRAFT, TIMEZONE_DRAFT, REMINDER_HOUR_DRAFT]
        for is_own_pr, sign_off in ((True, " 🤖"), (False, "")):
            with self.subTest(is_own_pr=is_own_pr):
                comments = self.post(build_review(), is_own_pr)[0]["comments"]
                self.assertEqual([c["body"] for c in comments], [draft + sign_off for draft in drafts])

    def test_someone_elses_pr_is_never_posted_with_an_event(self):
        # Anything but a real true from GitHub counts as someone else's.
        for viewer_did_author in (False, None, "false", "true", 1):
            for refuse_anchor in (False, True):
                with self.subTest(viewer_did_author=viewer_did_author, refuse_anchor=refuse_anchor):
                    posts = self.post(build_review(), viewer_did_author, refuse_anchor=refuse_anchor)
                    self.assertEqual(len(posts), 2 if refuse_anchor else 1)
                    for payload in posts:
                        self.assertNotIn("event", payload)

    def test_own_pr_is_published_as_a_comment(self):
        for refuse_anchor in (False, True):
            with self.subTest(refuse_anchor=refuse_anchor):
                posts = self.post(build_review(), True, refuse_anchor=refuse_anchor)
                self.assertEqual([p["event"] for p in posts], ["COMMENT"] * (2 if refuse_anchor else 1))

    def assert_refused(self, review, message, viewers=(True, False)):
        for viewer_did_author in viewers:
            for flags in ((), ("--dry-run",)):
                with self.subTest(viewer_did_author=viewer_did_author, flags=flags):
                    fake = FakeGh(viewer_did_author)
                    with self.assertRaisesRegex(SystemExit, message):
                        self.run_script(review, viewer_did_author, *flags, fake=fake)
                    self.assertEqual(fake.posts, [])

    def test_review_with_no_main_comment_is_refused(self):
        self.assert_refused(build_review(note=""), "Main comment")

    def test_own_pr_review_with_no_what_changed_is_refused(self):
        self.assert_refused(build_review(changed=""), "What changed", viewers=(True,))

    def test_review_with_an_unknown_verdict_is_refused(self):
        self.assert_refused(build_review(verdict="Looks fine"), "verdict")

    def test_review_whose_table_and_detail_numbers_differ_is_refused(self):
        review = build_review(findings=FINDINGS[:2])
        shifted = review.replace("**2. ", "**3. ").replace("**1. ", "**2. ")
        repeated = review.replace("<td>2. ", "<td>1. ").replace("**2. ", "**1. ")
        for name, broken in (("shifted", shifted), ("repeated", repeated)):
            with self.subTest(name):
                self.assert_refused(broken, "don't match")

    def test_review_with_a_markdown_pipe_table_is_refused(self):
        review = build_review()
        start, end = review.index("<table>"), review.index("</table>") + len("</table>")
        pipes = "| Finding | Anchor |\n| --- | --- |\n| 1. Twice | `garden/reminders.py:2` |"
        self.assert_refused(review[:start] + pipes + review[end:], "don't match")

    def test_review_with_a_wrapped_main_comment_is_refused(self):
        for rest in ("\nand it wraps.", "\n\nA second paragraph.", "\n**basel** still finds nothing."):
            with self.subTest(rest=rest):
                self.assert_refused(build_review(note=OWN_NOTE + rest), "Main comment.*one line")

    def test_review_with_a_wrapped_draft_comment_is_refused(self):
        for draft, rest in ((SENT_TWICE_DRAFT, "\n\n\tA second paragraph."), (REMINDER_HOUR_DRAFT, "\nand it wraps.")):
            with self.subTest(rest=rest):
                self.assert_refused(build_review().replace(draft, draft + rest), "draft comment.*one line")

    def test_review_with_a_draft_comment_continued_below_is_refused(self):
        rests = ("\n- first\n- second", "\n\t\t- first", "\n\n**Also:** one more thing.")
        for rest in rests:
            with self.subTest(rest=rest):
                review = build_review().replace(SENT_TWICE_DRAFT, SENT_TWICE_DRAFT + rest)
                self.assert_refused(review, "draft comment.*one line")

    def test_review_whose_blockers_count_is_wrong_is_refused(self):
        for line in ("", "blockers: one", "blockers: 0", "blockers: 2"):
            with self.subTest(line=line):
                self.assert_refused(build_review().replace("blockers: 1", line), "blockers")

    def test_approval_over_a_blocker_is_refused(self):
        for verdict in ("Approve", "Approve with a chat"):
            with self.subTest(verdict=verdict):
                self.assert_refused(build_review(verdict=verdict), "blocker")

    def test_asking_for_changes_with_no_findings_is_refused(self):
        for verdict in ("Needs changes", "Blocked"):
            with self.subTest(verdict=verdict):
                self.assert_refused(build_review(findings=[], verdict=verdict), "no findings")

    def test_network_error_with_422_in_the_url_is_not_retried(self):
        fake = FakeGh(True, post_error='Post "https://api.github.com/repos/vexuas/balcony-garden/pulls/422/reviews": EOF')
        with self.assertRaises(post_review.GhError):
            self.run_script(build_review(), True, fake=fake)
        self.assertEqual(len(fake.posts), 1)

    def test_review_with_a_garbled_findings_section_is_refused(self):
        review = build_review()
        start, end = review.index("**Findings at a glance:**"), review.index("**Checked & cleared:**")
        garbled = "**Findings at a glance:**\n| 1 | Reminders can go out twice |\n### 1. Reminders\n" + SENT_TWICE_DRAFT + "\n"
        self.assert_refused(review[:start] + garbled + review[end:], "findings")

    def test_review_whose_findings_count_does_not_match_is_refused(self):
        self.assert_refused(build_review().replace("findings: 3", "findings: 4"), "says 4 .* 3")

    def test_review_without_a_numeric_findings_count_is_refused(self):
        for line in ("", "findings: three"):
            with self.subTest(line=line):
                self.assert_refused(build_review().replace("findings: 3", line), "findings:")

    def test_review_with_a_finding_missing_its_draft_comment_is_refused(self):
        self.assert_refused(build_review().replace("**Draft comment:** " + REMINDER_HOUR_DRAFT, ""), "draft comment")

    def test_review_with_no_findings_must_say_none(self):
        review = build_review(findings=[], verdict="Approve").replace("**Findings:** none.\n", "")
        self.assert_refused(review, "Findings:\\*\\* none")


if __name__ == "__main__":
    unittest.main()
