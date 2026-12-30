#!/usr/bin/env python3
"""Post a review file as YOUR pending review on a GitHub PR.

A pending review is visible only to its author until they submit it, so nothing here is
public. The review file is the one the reviewer brief in references/reviewer-brief.md
produces: TL;DR, Scope, a findings table with anchors, findings in detail (each with a
"Draft comment"), and Checked & cleared. Each anchored draft comment goes on its line; the
TL;DR and anything GitHub cannot anchor go in the review summary.

    python3 post_pending.py --repo owner/name --number N --sha <40 chars> --file <review.md> [--dry-run]

Always run with --dry-run first: every run without it posts. Requires an authenticated `gh`.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HEADER_RE = re.compile(r"^\t*(?:-\s*)?\*\*(\d+)\.\s*(.+?)\*\*\s*$")
DRAFT_RE = re.compile(r"^\t*(?:-\s*)?\*\*Draft comment:\*\*\s*(.*)$")
GOING_RE = re.compile(r"^\t*(?:-\s*)?\*\*What's going on:\*\*\s*(.*)$")
CLEARED_RE = re.compile(r"^\t*(?:-\s*)?\*\*Checked & cleared:\*\*\s*(.*)$")
DETAIL_RE = re.compile(r"^\t*(?:-\s*)?\*\*Findings in detail:\*\*")
NONE_RE = re.compile(r"^\*\*Findings:\*\*\s*none", re.I | re.M)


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
    """Pull a review apart so the pending review can lay it out its own way. The reviewer's file format
    (TL;DR, Scope, findings table, findings in detail, checked & cleared) stays the stable
    contract; only this function has to know its shape."""
    rows: dict[int, dict] = {}
    for m in re.finditer(r"<tr>\s*<td>\s*(\d+)\.\s*(.*?)\s*</td>\s*<td>\s*(.*?)\s*</td>\s*</tr>", md, re.S):
        rows[int(m.group(1))] = {"title": m.group(2).strip(), "anchor": m.group(3).strip()}
    out = {"tldr": "", "scope": "", "none": bool(NONE_RE.search(md)), "findings": [], "cleared": []}
    section, cur = "head", None
    for l in md.split("\n"):
        if section == "head":
            if l.startswith("**TL;DR:**"):
                out["tldr"] = l[len("**TL;DR:**"):].strip()
            elif l.startswith("**Scope:**"):
                out["scope"] = l[len("**Scope:**"):].strip()
            elif DETAIL_RE.match(l):
                section = "detail"
            elif CLEARED_RE.match(l):
                section = "cleared"
            continue
        if CLEARED_RE.match(l):
            section, cur = "cleared", None
            continue
        if section == "detail":
            h = HEADER_RE.match(l)
            if h:
                n = int(h.group(1))
                row = rows.get(n, {})
                cur = {"n": n, "title": row.get("title") or h.group(2).strip(),
                       "anchor": row.get("anchor", ""), "draft": "", "details": []}
                out["findings"].append(cur)
                continue
            if cur is None or not l.strip():
                continue
            d = DRAFT_RE.match(l)
            if d:
                cur["draft"] = d.group(1).strip()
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
    if not out["findings"] and rows:
        out["findings"] = [{"n": n, **r, "draft": "", "details": []} for n, r in sorted(rows.items())]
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
    return {"head": pr["headRefOid"], "own": bool(pr.get("viewerDidAuthor")), "pending": mine[0] if mine else None}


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


def resolve_anchor(anchor: str, files: dict[str, set[int]]) -> tuple[str, int] | None:
    """`file.py:47` (full path or a unique suffix) to (path, line) on the diff, snapping to the
    nearest diff line within 3, or None when GitHub would refuse it."""
    m = re.search(r"([^\s`,()<>]+?):(\d+)", anchor or "")
    if not m:
        return None
    path, line = m.group(1), int(m.group(2))
    # Drop a leading "./" only. A blanket lstrip("./") also ate the dot of dotfiles such as
    # .github/workflows/x.yaml and .env.example, which sent every finding on them to the
    # review summary instead of its line.
    if path.startswith("./"):
        path = path[2:]
    cands = [path] if path in files else [p for p in files if p.endswith("/" + path)]
    if len(cands) != 1:
        return None
    p = cands[0]
    if line in files[p]:
        return p, line
    near = [x for x in files[p] if abs(x - line) <= 3]
    return (p, min(near, key=lambda x: abs(x - line))) if near else None


def github_plan(review_md: str, diff_text: str) -> dict:
    """What the pending review would contain: one inline comment per anchored finding, and the
    TL;DR plus every finding GitHub cannot anchor as the review summary."""
    r = parse_review(review_md)
    files = diff_new_lines(diff_text)
    comments, unanchored = [], []
    for f in r["findings"]:
        text = f["draft"] or f["title"]
        hit = resolve_anchor(f["anchor"], files) if f["anchor"] else None
        if hit:
            comments.append({"path": hit[0], "line": hit[1], "side": "RIGHT", "body": text})
        else:
            unanchored.append(f)
    body = r["tldr"]
    if unanchored:
        # The draft comment already carries its severity tag and stands alone, so the summary
        # shows the anchor (where you would place it by hand) and the comment, not the title too.
        body += "\n\n" + "\n".join(
            f"- {f['anchor']}: {f['draft']}" if f["anchor"] and f["draft"]
            else f"- {f['draft'] or f['title']}" + (f" ({f['anchor']})" if f["anchor"] and not f["draft"] else "")
            for f in unanchored)
    return {"body": body, "comments": comments, "unanchored": [f["title"] for f in unanchored]}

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
    plan = github_plan(review.read_text(), diff)
    print(json.dumps({"inline": len(plan["comments"]), "unanchored": plan["unanchored"],
                      "body": plan["body"], "comments": plan["comments"]}, indent=2, ensure_ascii=False))
    if args.dry_run:
        return 0

    me = gh(["api", "user", "--jq", ".login"]).strip()
    owner, name = args.repo.split("/", 1)
    live = pull_state(owner, name, args.number, me)
    if live["head"] != args.sha:
        sys.exit(f"PR moved to {live['head'][:7]} since the review at {args.sha[:7]}, not posting")
    if live["pending"]:
        sys.exit(f"You already have a pending review ({live['pending']['databaseId']}) on this PR, not touching it")
    reviews = json.loads(gh(["api", f"repos/{args.repo}/pulls/{args.number}/reviews", "--paginate"]))
    done = [r["id"] for r in reviews if (r.get("user") or {}).get("login") == me and r.get("commit_id") == args.sha]
    if done and not args.force:
        sys.exit(f"You already submitted a review on {args.sha[:7]} ({done[0]}), not posting again; --force to override")
    payload = {"commit_id": args.sha, "body": plan["body"], "comments": plan["comments"]}
    try:
        res = gh_json(["api", "-X", "POST", f"repos/{args.repo}/pulls/{args.number}/reviews"], payload)
    except GhError as error:
        if "422" not in str(error) or not plan["comments"]:
            raise
        # GitHub refused an anchor: put every comment in the summary instead.
        lines = "\n".join(f"- `{c['path']}:{c['line']}`: {c['body']}" for c in plan["comments"])
        payload = {"commit_id": args.sha, "body": plan["body"] + "\n\n" + lines}
        res = gh_json(["api", "-X", "POST", f"repos/{args.repo}/pulls/{args.number}/reviews"], payload)
        print("GitHub refused an anchor; every comment went into the summary")
    print(f"posted pending review {res.get('id')} state {res.get('state')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
