#!/usr/bin/env python3
"""Post a review file to a GitHub PR as a review.

On your own PR the review is published straight away (GitHub only lets an author leave a
"comment" review). On anyone else's it stays pending, visible only to you until you submit
it. GitHub's viewerDidAuthor decides which.

The review file is the one the reviewer brief in references/reviewer-brief.md produces. Each
anchored draft comment goes on its line. The main comment is built from the "Main comment"
line (plus verdict, issue list and "What changed" on your own PR), and holds any finding
GitHub cannot anchor. The TL;DR stays in the file.

    python3 post_review.py --repo owner/name --number N --sha <40 chars> --file <review.md> [--dry-run]

Always run with --dry-run first: every run without it posts. Requires an authenticated `gh`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

VERDICT_HEADINGS = {
    "approve": "### 🟢 Good to go",
    "approve with a chat": "### 🔵 Good to go after a chat",
    "needs changes": "### 🟡 Changes recommended",
    "blocked": "### 🔴 Blocked",
}
SEVERITY_LABELS = (
    ("🚫", "🚫 **Blocker:**"),
    ("💬", "💬 **Question:**"),
    ("super nit:", "**Super nit:**"),
    ("nit:", "**Nit:**"),
)
OWN_SIGN_OFF = "<sub>Claude copilot review 🤖</sub>"
THEIR_SIGN_OFF = "🤖"

HEADER_RE = re.compile(r"^\t*(?:-\s*)?\*\*(\d+)\.\s*(.+?)\*\*\s*$")
DRAFT_RE = re.compile(r"^\t*(?:-\s*)?\*\*Draft comment:\*\*\s*(.*)$")
GOING_RE = re.compile(r"^\t*(?:-\s*)?\*\*What's going on:\*\*\s*(.*)$")
CLEARED_RE = re.compile(r"^\t*(?:-\s*)?\*\*Checked & cleared:\*\*\s*(.*)$")
DETAIL_RE = re.compile(r"^\t*(?:-\s*)?\*\*Findings in detail:\*\*")
SECTION_HEADING_RE = re.compile(r"^\*\*[^*]+:\*\*")
BULLET_RE = re.compile(r"^\s*- ")
NONE_RE = re.compile(r"^\*\*Findings:\*\*\s*none", re.I | re.M)
SECTION_AFTER_WHAT_CHANGED_RE = re.compile(r"^\*\*(?:Findings|Checked & cleared)")
VERDICT_RE = re.compile(r"^verdict:[ \t]*(.*)$", re.M)
FINDINGS_COUNT_RE = re.compile(r"^findings:[ \t]*(.*)$", re.M)


def dedent_tabs(lines: list[str]) -> list[str]:
    kept = [l for l in lines if l.strip()]
    if not kept:
        return []
    depth = min(len(l) - len(l.lstrip("\t")) for l in kept)
    out = []
    for l in kept:
        l = l[depth:]
        if not l.lstrip("\t").startswith("- "):
            l = l[: len(l) - len(l.lstrip("\t"))] + "- " + l.lstrip("\t")
        out.append(l)
    return out


def parse_review(md: str) -> dict:
    """Only this function knows the file shape set in references/reviewer-brief.md."""
    verdict = ""
    counts = FINDINGS_COUNT_RE.findall(md)
    count = counts[-1].strip() if counts else ""
    verdict_lines = list(VERDICT_RE.finditer(md))
    if verdict_lines:
        md, verdict = md[:verdict_lines[-1].start()], verdict_lines[-1].group(1).strip()
    rows: dict[int, dict] = {}
    row_numbers = []
    for m in re.finditer(r"<tr>\s*<td>\s*(\d+)\.\s*(.*?)\s*</td>\s*<td>\s*(.*?)\s*</td>\s*</tr>", md, re.S):
        row_numbers.append(int(m.group(1)))
        rows[int(m.group(1))] = {"title": m.group(2).strip(), "anchor": m.group(3).strip()}
    out = {"scope": "", "main_comment": "", "is_main_comment_wrapped": False, "what_changed": [], "verdict": verdict,
           "row_numbers": row_numbers,
           "stated_count": int(count) if re.fullmatch(r"[0-9]+", count) else None,
           "none": bool(NONE_RE.search(md)), "findings": [], "cleared": []}
    section, cur = "head", None
    is_in_main_comment, drafted = False, None
    for l in md.split("\n"):
        if section == "changed":
            if not SECTION_AFTER_WHAT_CHANGED_RE.match(l):
                out["what_changed"].append(l)
                continue
            section = "head"
        if section == "head":
            if is_in_main_comment and l.strip():
                if SECTION_HEADING_RE.match(l):
                    is_in_main_comment = False
                else:
                    out["is_main_comment_wrapped"] = True
            if l.startswith("**Scope:**"):
                out["scope"] = l[len("**Scope:**"):].strip()
            elif l.startswith("**Main comment:**"):
                out["main_comment"] = l[len("**Main comment:**"):].strip()
                is_in_main_comment = True
            elif l.startswith("**What changed:**"):
                section = "changed"
                out["what_changed"].append(l[len("**What changed:**"):].strip())
            elif DETAIL_RE.match(l):
                section = "detail"
            elif CLEARED_RE.match(l):
                section = "cleared"
            continue
        if drafted and l.strip():
            if not any(r.match(l) for r in (BULLET_RE, HEADER_RE, SECTION_HEADING_RE, CLEARED_RE)):
                drafted["is_draft_wrapped"] = True
                continue
            drafted = None
        if CLEARED_RE.match(l):
            section, cur = "cleared", None
            continue
        if section == "detail":
            h = HEADER_RE.match(l)
            if h:
                n = int(h.group(1))
                row = rows.get(n, {})
                cur = {"n": n, "title": row.get("title") or h.group(2).strip(),
                       "anchor": row.get("anchor", ""), "draft": "", "is_draft_wrapped": False,
                       "details": []}
                out["findings"].append(cur)
                continue
            if cur is None or not l.strip():
                continue
            d = DRAFT_RE.match(l)
            if d:
                cur["draft"] = d.group(1).strip()
                drafted = cur
                continue
            g = GOING_RE.match(l)
            if g:
                if g.group(1).strip():
                    cur["details"].append("- " + g.group(1).strip())
                continue
            cur["details"].append(l)
        elif section == "cleared" and l.strip():
            out["cleared"].append(l.strip().lstrip("-").strip())
    for f in out["findings"]:
        f["details"] = dedent_tabs(f["details"])
    out["what_changed"] = "\n".join(out["what_changed"]).strip()
    return out


class GhError(Exception):
    pass


def gh(args: list[str], stdin: str | None = None) -> str:
    r = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True)
    if r.returncode != 0:
        raise GhError((r.stderr or r.stdout).strip()[:2000])
    return r.stdout


def gh_json(args: list[str], payload: dict | None = None) -> dict:
    extra = ["--input", "-"] if payload is not None else []
    out = gh(args + extra, json.dumps(payload) if payload is not None else None)
    return json.loads(out) if out.strip() else {}


PENDING_QUERY = """query($owner:String!,$repo:String!,$n:Int!){ repository(owner:$owner,name:$repo){
 pullRequest(number:$n){ headRefOid viewerDidAuthor
  reviews(first:50, states:[PENDING]){ nodes{ databaseId author{login} body lastEditedAt commit{oid}
   comments(first:100){ nodes{ databaseId path line originalLine body lastEditedAt } } } } } } }"""


def pull_state(owner: str, repo: str, n: int, me: str) -> dict:
    """The PR's head, whether you authored it, and your pending review (or None)."""
    data = gh_json(["api", "graphql", "-f", f"query={PENDING_QUERY}", "-F", f"owner={owner}",
                    "-F", f"repo={repo}", "-F", f"n={n}"])
    pr = data["data"]["repository"]["pullRequest"]
    mine = [r for r in pr["reviews"]["nodes"] if (r.get("author") or {}).get("login") == me]
    return {"head": pr["headRefOid"], "own": pr.get("viewerDidAuthor") is True,
            "pending": mine[0] if mine else None}


def diff_new_lines(diff_text: str) -> dict[str, set[int]]:
    """Per changed file, the new-side line numbers GitHub accepts an inline comment on
    (added lines and the context lines around them)."""
    files: dict[str, set[int]] = {}
    cur, ln, in_hunk = None, 0, False
    for l in diff_text.split("\n"):
        if l.startswith("diff --git "):
            m = re.match(r"diff --git a/(.*?) b/(.*)$", l)
            cur, in_hunk = (m.group(2) if m else None), False
            if cur:
                files.setdefault(cur, set())
            continue
        if l.startswith("+++ "):
            p = l[4:].strip()
            if p.startswith("b/"):
                cur = p[2:]
                files.setdefault(cur, set())
            continue
        if l.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", l)
            ln, in_hunk = (int(m.group(1)) if m else 0), bool(m)
            continue
        if not in_hunk or cur is None:
            continue
        if l.startswith("+"):
            files[cur].add(ln)
            ln += 1
        elif l.startswith("-") or l.startswith("\\"):
            continue
        else:
            files[cur].add(ln)
            ln += 1
    return files


def parse_anchor(anchor: str) -> tuple[str, int] | None:
    """`file.py:47` to (path, line). Backticks win, so folders like `app/(main)/` stay whole."""
    m = re.search(r"`([^`]+?):(\d+)[^`]*`", anchor or "") or re.search(r"([^\s`,()<>]+?):(\d+)", anchor or "")
    if not m:
        return None
    path, line = m.group(1).strip(), int(m.group(2))
    # Not lstrip("./"), which would also eat the dot of .github/ and .env.example.
    if path.startswith("./"):
        path = path[2:]
    return path, line


def resolve_changed_file(path: str, files: dict[str, set[int]]) -> str | None:
    """The changed file a full path or unique suffix refers to, or None."""
    cands = [path] if path in files else [p for p in files if p.endswith("/" + path)]
    return cands[0] if len(cands) == 1 else None


def resolve_anchor(anchor: str, files: dict[str, set[int]]) -> tuple[str, int] | None:
    """The anchor as (path, line) on the diff, snapping to the nearest diff line within 3, or
    None when GitHub would refuse it."""
    parsed = parse_anchor(anchor)
    if not parsed:
        return None
    path, line = resolve_changed_file(parsed[0], files), parsed[1]
    if path is None:
        return None
    if line in files[path]:
        return path, line
    near = [x for x in files[path] if abs(x - line) <= 3]
    return (path, min(near, key=lambda x: abs(x - line))) if near else None


def place_findings(findings: list[dict], files: dict[str, set[int]]) -> list[dict]:
    return [{**f, "diff_anchor": resolve_anchor(f["anchor"], files) if f["anchor"] else None} for f in findings]


def split_severity(title: str) -> tuple[str, str]:
    for marker, label in SEVERITY_LABELS:
        if title.lower().startswith(marker):
            return label, title[len(marker):].strip()
    return "", title


def build_file_link(finding: dict, files: dict[str, set[int]], repo: str, sha: str) -> tuple[str, str] | None:
    """(`path:line`, URL) for a finding that has no inline comment to carry it."""
    parsed = parse_anchor(finding["anchor"])
    if not parsed:
        return None
    path, line = resolve_changed_file(parsed[0], files) or parsed[0], parsed[1]
    return f"{path}:{line}", f"https://github.com/{repo}/blob/{sha}/{quote(path)}?plain=1#L{line}"


def build_issue_entry(finding: dict, files: dict[str, set[int]], repo: str, number: int, sha: str) -> str:
    label, title = split_severity(finding["title"])
    comment = ""
    if finding["diff_anchor"]:
        path, line = finding["diff_anchor"]
        digest = hashlib.sha256(path.encode()).hexdigest()
        title = f"[{title}](https://github.com/{repo}/pull/{number}/files#diff-{digest}R{line})"
    else:
        link = build_file_link(finding, files, repo, sha)
        if link:
            title = f"[{title}]({link[1]})"
        comment = finding["draft"]
    entry = f"- {label} {title}" if label else f"- {title}"
    return f"{entry}\n  > {comment}" if comment else entry


def build_own_pr_body(review: dict, findings: list[dict], files: dict[str, set[int]],
                      repo: str, number: int, sha: str) -> str:
    heading = VERDICT_HEADINGS[review["verdict"].lower()]
    if findings:
        issues_heading = f"{len(findings)} open issue" + ("" if len(findings) == 1 else "s")
        entries = "\n".join(build_issue_entry(f, files, repo, number, sha) for f in findings)
        issues = f"<details open>\n<summary><strong>{issues_heading}</strong></summary>\n\n{entries}\n\n</details>"
    else:
        issues = "**No open issues** 🎉"
    changed = ("<details>\n<summary><strong>What changed in this PR</strong></summary>\n\n"
               f"{review['what_changed']}\n\n</details>")
    return "\n\n".join([heading, review["main_comment"], issues, changed, OWN_SIGN_OFF])


def build_their_pr_body(review: dict, findings: list[dict], files: dict[str, set[int]], repo: str, sha: str) -> str:
    unplaced = [f for f in findings if not f["diff_anchor"]]
    if not unplaced:
        return f"{review['main_comment']} {THEIR_SIGN_OFF}"
    lines = []
    for f in unplaced:
        link = build_file_link(f, files, repo, sha)
        if link:
            lines.append(f"- [`{link[0]}`]({link[1]}): {f['draft']}")
        else:
            lines.append(f"- {split_severity(f['title'])[1]}: {f['draft']}")
    intro = "One that didn't fit on a line:" if len(unplaced) == 1 else "Ones that didn't fit on a line:"
    return "\n\n".join([review["main_comment"], intro + "\n" + "\n".join(lines), THEIR_SIGN_OFF])


def exit_if_unpostable(review: dict, is_own_pr: bool) -> None:
    if not review["main_comment"]:
        sys.exit('The review has no "**Main comment:**" line, not posting')
    parsed_count = len(review["findings"])
    if review["stated_count"] is None:
        sys.exit('The review has no "findings: <number>" trailer line, not posting')
    if review["stated_count"] != parsed_count:
        sys.exit(f"The review says {review['stated_count']} findings but {parsed_count} could be read, not posting")
    if not parsed_count and not review["none"]:
        sys.exit('No findings could be read and the review does not say "**Findings:** none", not posting')
    rows, details = sorted(review["row_numbers"]), sorted(f["n"] for f in review["findings"])
    if rows != details or len(set(rows)) != len(rows):
        sys.exit(f"Table rows {rows} and detail blocks {details} don't match, not posting")
    if review["is_main_comment_wrapped"]:
        sys.exit('The "**Main comment:**" has to be on one line, not posting')
    wrapped = [str(f["n"]) for f in review["findings"] if f["is_draft_wrapped"]]
    if wrapped:
        sys.exit(f"The draft comment for finding {', '.join(wrapped)} has to be on one line, not posting")
    undrafted = [str(f["n"]) for f in review["findings"] if not f["draft"]]
    if undrafted:
        sys.exit(f"No draft comment for finding {', '.join(undrafted)}, not posting")
    if not is_own_pr:
        return
    if not review["what_changed"]:
        sys.exit('The review has no "**What changed:**" block, not posting')
    if review["verdict"].lower() not in VERDICT_HEADINGS:
        sys.exit(f"Unknown verdict {review['verdict']!r} in the review trailer, not posting")


def github_plan(review_md: str, diff_text: str, repo: str, number: int, sha: str, is_own_pr: bool) -> dict:
    """fallback_body is the main comment to use if GitHub refuses the anchors."""
    review = parse_review(review_md)
    exit_if_unpostable(review, is_own_pr)
    files = diff_new_lines(diff_text)
    findings = place_findings(review["findings"], files)

    def build_body(body_findings: list[dict]) -> str:
        if is_own_pr:
            return build_own_pr_body(review, body_findings, files, repo, number, sha)
        return build_their_pr_body(review, body_findings, files, repo, sha)

    comments = [{"path": f["diff_anchor"][0], "line": f["diff_anchor"][1], "side": "RIGHT", "body": f["draft"]}
                for f in findings if f["diff_anchor"]]
    return {"body": build_body(findings), "comments": comments,
            "unanchored": [f["title"] for f in findings if not f["diff_anchor"]],
            "fallback_body": build_body([{**f, "diff_anchor": None} for f in findings])}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--number", type=int, required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--file", required=True, help="the review file to post")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true", help="post even if you already reviewed this commit")
    args = parser.parse_args()

    if len(args.sha) != 40:
        sys.exit("--sha must be the full 40-character head SHA")
    review = Path(args.file)
    if not review.is_file() or not review.read_text().strip():
        sys.exit(f"No review at {review}")

    diff = gh(["pr", "diff", str(args.number), "--repo", args.repo])
    me = gh(["api", "user", "--jq", ".login"]).strip()
    owner, name = args.repo.split("/", 1)
    live = pull_state(owner, name, args.number, me)
    is_own_pr = live["own"]
    plan = github_plan(review.read_text(), diff, args.repo, args.number, args.sha, is_own_pr)
    print(json.dumps({"format": "own PR" if is_own_pr else "someone else's PR",
                      "on_post": "publish" if is_own_pr else "leave pending",
                      "inline": len(plan["comments"]), "unanchored": plan["unanchored"],
                      "body": plan["body"], "comments": plan["comments"]}, indent=2, ensure_ascii=False))
    if args.dry_run:
        return 0

    if live["head"] != args.sha:
        sys.exit(f"PR moved to {live['head'][:7]} since the review at {args.sha[:7]}, not posting")
    if live["pending"]:
        sys.exit(f"You already have a pending review ({live['pending']['databaseId']}) on this PR, not touching it")
    reviews = json.loads(gh(["api", f"repos/{args.repo}/pulls/{args.number}/reviews", "--paginate"]))
    done = [r["id"] for r in reviews if (r.get("user") or {}).get("login") == me and r.get("commit_id") == args.sha]
    if done and not args.force:
        sys.exit(f"You already submitted a review on {args.sha[:7]} ({done[0]}), not posting again; --force to override")
    publish_fields = {"event": "COMMENT"} if is_own_pr else {}
    payload = {"commit_id": args.sha, "body": plan["body"], "comments": plan["comments"], **publish_fields}
    try:
        res = gh_json(["api", "-X", "POST", f"repos/{args.repo}/pulls/{args.number}/reviews"], payload)
    except GhError as error:
        if "HTTP 422" not in str(error) or not plan["comments"]:
            raise
        # GitHub refused an anchor: put every comment in the summary instead.
        payload = {"commit_id": args.sha, "body": plan["fallback_body"], **publish_fields}
        res = gh_json(["api", "-X", "POST", f"repos/{args.repo}/pulls/{args.number}/reviews"], payload)
        print("GitHub refused an anchor; every comment went into the summary")
    outcome = "published" if is_own_pr else "posted pending"
    print(f"{outcome} review {res.get('id')} state {res.get('state')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
