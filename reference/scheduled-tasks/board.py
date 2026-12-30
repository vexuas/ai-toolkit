#!/usr/bin/env python3
"""board.py: the one write path for the PR review routine.

State lives only in state.json and reviews/. The output you read is the PENDING review on
each PR. Every step is deterministic and can be rehearsed against a copy of state.json
(set BOARD_ROOT).

Before first use: edit the config block below, then create the state file with
    mkdir -p <ROOT> && echo '{"prs": {}}' > <ROOT>/state.json

Subcommands
  resolve GH.json [--now ISO]  apply GitHub facts, print what needs reviewing
  save-round KEY SHA FILE [--tag TAG]
  fail KEY "reason. To unstick: ..."
  review KEY | park KEY | unpark KEY | done KEY
                               your manual moves
  github-sync KEY [--diff F] [--dry-run] [--force]
                               put the current round on GitHub as your PENDING review (private until
                               you submit); replaces our earlier one, never one you edited
  github-check [KEY|--all]     did you submit or edit the pending review? (no posting)
  github-clear [KEY|--all] [--force]
                               delete our pending review and forget it
  counts                       numbers for the desktop notification
  show [KEY] [--all] [--keys]  one line per open PR; with KEY, its latest review and history;
                               --keys lists the tracked keys (the run's candidates)
  cleanup                      delete everything in the scratch dir except state and reviews
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# ---- config: the only block that should ever need editing -------------------------------

ROOT = Path(os.environ.get("BOARD_ROOT", os.path.expanduser("~/.claude/scheduled-tasks/_pr-review")))
STATE = ROOT / "state.json"
REVIEWS = ROOT / "reviews"
KEEP = {"state.json", "state.json.bak", "reviews", "worktrees"}

# The repo whose PRs are shown by number alone; PRs from other repos get a repo prefix.
MAIN_REPO = "owner/repo"
# Your GitHub login.
ME = "your-github-login"

STAGES = ["To review", "Ready for you", "Reviewed", "Parked", "Done"]
STATUSES = ["Draft", "In progress", "Ready", "Needs you"]
VERDICTS = ["Approve", "Approve with a chat", "Needs changes", "Blocked"]
# Authors whose PRs you always want reviewed, even after another human approved them.
NEVER_AUTO_PARK_AUTHORS: set[str] = set()
# PRs touching these paths are always yours to review, even after another human approved them.
# Empty means no path gets that treatment. Example: ("web/", "apps/frontend/").
FRONTEND_PREFIXES: tuple[str, ...] = ()
MY_REVIEW = {"APPROVED": "Approved", "CHANGES_REQUESTED": "Changes requested", "COMMENTED": "Commented"}

EXPIRY_DAYS = 14
ARCHIVE_DAYS = 7

# How `show` describes the pending review on GitHub, by the status we keep in state.
GITHUB_WORDS = {"pending": "pending", "edited": "you edited it", "submitted": "submitted"}

# ---- small helpers ------------------------------------------------------------------------


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def local_stamp(s: str) -> str:
    """'Sep 28, 10:21am' in the machine's local zone, for History lines."""
    dt = parse_iso(s).astimezone()
    return dt.strftime("%b %-d, %-I:%M%p").replace("AM", "am").replace("PM", "pm")


def slug(key: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", key).strip("-")


def short_repo(repo: str) -> str:
    return repo.split("/", 1)[-1]


def sha7(sha: str | None) -> str:
    return (sha or "")[:7]


def same_sha(stored: str | None, current: str | None) -> bool:
    """Prefix-tolerant: a 12-char sha in state must not look like new commits."""
    if not stored or not current:
        return False
    return current.startswith(stored) or stored.startswith(current)


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError) as error:
        sys.exit(f"cannot read {STATE}, not touching it: {error}")


def save_state(s: dict) -> None:
    tmp = STATE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(s, indent=2, ensure_ascii=False))
    os.replace(tmp, STATE)


def add_history(pr: dict, text: str, at: str | None = None) -> None:
    pr.setdefault("history", []).append({"at": at or iso(utcnow()), "text": text})
    touch(pr, at)


def touch(pr: dict, at: str | None = None, body: bool = True) -> None:
    """Something on this PR changed. (`body` is unused, kept so callers need no change.)"""
    pr["updated_at"] = at or iso(utcnow())


def review_path(key: str, sha: str) -> Path:
    return REVIEWS / slug(key) / f"{sha7(sha) or 'unknown'}.md"


def read_review(pr: dict, n: int = -1) -> str:
    rounds = pr.get("rounds") or []
    if not rounds:
        return ""
    p = ROOT / rounds[n]["file"]
    return p.read_text() if p.exists() else ""


# ---- review markdown: normalise + parse ------------------------------------------------------


def normalise(md: str) -> str:
    """Card-body form of a review: tables and tr/td unindented (they are top-level now),
    space indents turned into tabs at the review's own unit, no backticks inside bold."""
    lines = md.replace("\r", "").split("\n")
    runs = [len(m.group(1)) for l in lines for m in [re.match(r"^\t*( +)\S", l)] if m]
    unit = min(runs) if runs else 0
    out = []
    for l in lines:
        s = l.rstrip()
        if re.match(r"^\s*</?table", s) or re.match(r"^\s*</?t[rd]\b", s):
            s = s.strip()
        else:
            m = re.match(r"^(\t*)( *)(.*)$", s)
            tabs, spaces, rest = m.groups()
            n = len(tabs) + (len(spaces) // unit if unit else 0)
            s = "\t" * n + rest
        s = re.sub(r"\*\*([^*\n]+)\*\*", lambda m: "**" + m.group(1).replace("`", "") + "**", s)
        out.append(s)
    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip("\n")


TRAILER_KEYS = ("verdict", "findings", "blockers", "tldr")


def split_trailer(md: str) -> tuple[str, dict]:
    """The reviewer ends its file with `verdict:` / `findings:` / `blockers:` / `tldr:` lines.
    Returns (body without them, dict). Missing lines are derived later."""
    lines = md.rstrip("\n").split("\n")
    meta: dict = {}
    while lines:
        m = re.match(r"^\s*(verdict|findings|blockers|tldr)\s*:\s*(.*)$", lines[-1], re.I)
        if not m:
            break
        meta[m.group(1).lower()] = m.group(2).strip()
        lines.pop()
    return "\n".join(lines).rstrip("\n"), meta


def plain(s: str) -> str:
    s = re.sub(r"\*\*", "", s)
    s = s.replace("`", "")
    return re.sub(r"\s+", " ", s).strip()


def finding_rows(md: str) -> list[str]:
    """Column-1 cells of the findings table, e.g. '1. 🚫 Watering reminder has no pot id'."""
    cells = re.findall(r"<td>\s*(\d+\.\s.*?)\s*</td>", md, re.S)
    return [plain(c) for c in cells]


def derive(md: str) -> dict:
    rows = finding_rows(md)
    tl = re.search(r"\*\*TL;DR:\*\*\s*(.+)", md)
    tldr = plain(tl.group(1)) if tl else ""
    blockers = sum(1 for r in rows if "🚫" in r)
    return {
        "findings": len(rows),
        "blockers": blockers,
        "tldr": tldr,
        "verdict": guess_verdict(tldr, blockers),
    }


def guess_verdict(tldr: str, blockers: int = 0) -> str:
    """Fallback for reviews without a trailer. The trailer wins otherwise."""
    t = tldr.lower()
    first = re.split(r"[.!?]", t, maxsplit=1)[0]
    negated = re.search(r"\b(nothing|not|no|won't|isn't|without)\s+block", t)
    chatty = any(w in t for w in ("chat", "question", "heads-up", "heads up", "once ci", "one thing",
                                  "ooc", "quick check", "worth", "curious"))
    if blockers > 0:
        return "Blocked"
    if (re.search(r"\bblock(ed|ing|s)?\b", first) and not negated) or "can't merge" in t or "cannot merge" in t:
        return "Blocked"
    if first.startswith("approve") or first.startswith("safe to approve") or first.startswith("lgtm"):
        plain_ok = re.match(r"^(approve|safe to approve|lgtm)[\s.!]*$", first + ".") or first in ("approve", "safe to approve")
        return "Approve" if (plain_ok and not chatty) else "Approve with a chat"
    if any(w in t for w in ("tweak", "before merge", "still needs", "needs changes", "not yet",
                            "can't approve", "hold off", "sorted before")):
        return "Needs changes"
    if chatty:
        return "Approve with a chat"
    return "Needs changes"


def norm_summary(row: str) -> str:
    s = re.sub(r"^\d+\.\s*", "", row)
    s = re.sub(r"^(🚫|💬|super nit:|nit:)\s*", "", s)
    return s.lower().strip()


def diff_rounds(prev_md: str, cur_md: str) -> tuple[int, int, int]:
    """(carried, retracted, new) by fuzzy-matching finding summaries between rounds."""
    prev = [norm_summary(r) for r in finding_rows(prev_md)]
    cur = [norm_summary(r) for r in finding_rows(cur_md)]
    used: set[int] = set()
    carried = 0
    for c in cur:
        best, best_i = 0.0, -1
        for i, p in enumerate(prev):
            if i in used:
                continue
            r = difflib.SequenceMatcher(None, c, p).ratio()
            if r > best:
                best, best_i = r, i
        if best >= 0.55:
            used.add(best_i)
            carried += 1
    return carried, len(prev) - len(used), len(cur) - carried


# ---- rendering ------------------------------------------------------------------------------


def card_title(pr: dict) -> str:
    n, t = pr["number"], pr["title"]
    return f"#{n} {t}" if pr["repo"] == MAIN_REPO else f"{short_repo(pr['repo'])}#{n} {t}"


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
    contract; only this function has to know both shapes it comes in."""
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


# ---- GitHub: the draft comments as his pending review -----------------------------------------
# A pending review is visible only to its author until he submits it, so nothing here is
# public. One pending review per user per PR: a new round replaces ours, never one he edited.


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


def pull_state(owner: str, repo: str, n: int) -> dict:
    """The PR's head, whether he authored it, and his pending review (or None)."""
    data = gh_json(["api", "graphql", "-f", f"query={PENDING_QUERY}", "-F", f"owner={owner}",
                    "-F", f"repo={repo}", "-F", f"n={n}"])
    pr = data["data"]["repository"]["pullRequest"]
    mine = [r for r in pr["reviews"]["nodes"] if (r.get("author") or {}).get("login") == ME]
    return {"head": pr["headRefOid"], "own": bool(pr.get("viewerDidAuthor")), "pending": mine[0] if mine else None}


def review_touched(review: dict, stored: dict) -> bool:
    """He changed the pending review since we wrote it: an edit stamp on the review or any
    comment, or the comments no longer match what we posted (one deleted or added). A pending
    review we have no record of is his too."""
    if not stored or review.get("lastEditedAt"):
        return True
    comments = review["comments"]["nodes"]
    if any(c.get("lastEditedAt") for c in comments):
        return True
    if (review.get("body") or "").strip() != (stored.get("body") or "").strip():
        return True
    got = sorted((c["path"], c.get("line") or c.get("originalLine"), (c["body"] or "").strip()) for c in comments)
    want = sorted((c["path"], c["line"], c["body"].strip()) for c in stored.get("comments", []))
    return got != want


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
    # Drop a leading "./" only. A blanket lstrip("./") would also eat the dot of dotfiles such as
    # .github/workflows/x.yaml and .env.example, sending every finding on them to the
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


def github_plan(pr: dict, diff_text: str) -> dict:
    """What the pending review would contain: one inline comment per anchored finding, and the
    TL;DR plus every finding GitHub cannot anchor as the review summary."""
    r = parse_review(read_review(pr))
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
        # shows the anchor (where he would place it by hand) and the comment, not the title too.
        body += "\n\n" + "\n".join(
            f"- {f['anchor']}: {f['draft']}" if f["anchor"] and f["draft"]
            else f"- {f['draft'] or f['title']}" + (f" ({f['anchor']})" if f["anchor"] and not f["draft"] else "")
            for f in unanchored)
    return {"body": body, "comments": comments, "unanchored": [f["title"] for f in unanchored]}


def mark_not_pending(pr: dict, now: str) -> None:
    pr["github"] = {**(pr.get("github") or {}), "status": "submitted", "checked_at": now}
    add_history(pr, "Your pending review is no longer pending on GitHub (submitted or removed)", now)


def cmd_github_sync(a) -> None:
    s = load_state()
    pr = s["prs"].get(a.key)
    if not pr:
        raise SystemExit(f"unknown key {a.key}")
    rounds = pr.get("rounds") or []
    if not rounds:
        print(f"{a.key}: no review to post")
        return
    if pr["stage"] in ("Parked", "Done"):
        print(f"{a.key}: {pr['stage']}, not posting")
        return
    owner, repo = pr["repo"].split("/", 1)
    n, sha, now = pr["number"], rounds[-1]["sha"], iso(utcnow())
    stored = pr.get("github") or {}
    diff = Path(a.diff).read_text() if a.diff else gh(["pr", "diff", str(n), "--repo", pr["repo"]])
    plan = github_plan(pr, diff)
    if a.dry_run:
        print(json.dumps({"key": a.key, "sha": sha, "inline": len(plan["comments"]), "unanchored": plan["unanchored"],
                          "body": plan["body"], "comments": plan["comments"]}, indent=2, ensure_ascii=False))
        return
    live = pull_state(owner, repo, n)
    same_round = stored.get("sha") == sha
    if live["own"]:
        print(f"{a.key}: your own PR, not posting")
        return
    if live["pending"]:
        if review_touched(live["pending"], stored):
            if stored.get("status") != "edited":
                pr["github"] = {**stored, "status": "edited", "checked_at": now}
                add_history(pr, "Round not pushed to GitHub: you have edited the pending review, so it was left alone", now)
                save_state(s)
            print(f"{a.key}: pending review edited by you, left alone")
            return
        if same_round and not a.force:
            print(f"{a.key}: pending review for {sha7(sha)} already on GitHub")
            return
        gh(["api", "-X", "DELETE", f"repos/{owner}/{repo}/pulls/{n}/reviews/{live['pending']['databaseId']}"])
    else:
        if stored.get("status") == "pending":
            mark_not_pending(pr, now)
        if same_round and not a.force:
            save_state(s)
            print(f"{a.key}: round {sha7(sha)} was already posted and is no longer pending, not re-posting")
            return
    if live["head"] != sha:
        save_state(s)
        print(f"{a.key}: PR moved to {sha7(live['head'])} since the review at {sha7(sha)}, the next round will post")
        return
    payload = {"commit_id": sha, "body": plan["body"], "comments": plan["comments"]}
    try:
        res = gh_json(["api", "-X", "POST", f"repos/{owner}/{repo}/pulls/{n}/reviews"], payload)
    except GhError as e:
        if "422" not in str(e) or not plan["comments"]:
            raise
        # GitHub refused an anchor after all: everything goes in the summary instead.
        body = plan["body"] + "\n\n" + "\n".join(f"- `{c['path']}:{c['line']}`: {c['body']}" for c in plan["comments"])
        res = gh_json(["api", "-X", "POST", f"repos/{owner}/{repo}/pulls/{n}/reviews"], {"commit_id": sha, "body": body})
        plan = {"body": body, "comments": [], "unanchored": plan["unanchored"] + [c["path"] for c in plan["comments"]]}
    pr["github"] = {"review_id": res.get("id"), "sha": sha, "at": now, "body": plan["body"],
                    "comments": plan["comments"], "unanchored": plan["unanchored"], "status": "pending"}
    add_history(pr, f"Pending review on GitHub: {len(plan['comments'])} inline comment(s), "
                    f"{len(plan['unanchored'])} in the summary", now)
    save_state(s)
    print(f"{a.key}: pending review {res.get('id')} posted, {len(plan['comments'])} inline, {len(plan['unanchored'])} in the summary")


def cmd_github_check(a) -> None:
    """Status only, no posting: did he submit or edit what we posted?"""
    s = load_state()
    now = iso(utcnow())
    keys = [k for k, p in s["prs"].items() if (p.get("github") or {}).get("status") == "pending"] if a.all else [a.key]
    for key in keys:
        pr = s["prs"].get(key)
        if not pr:
            print(f"{key}: unknown")
            continue
        owner, repo = pr["repo"].split("/", 1)
        stored = pr.get("github") or {}
        live = pull_state(owner, repo, pr["number"])
        if not live["pending"]:
            if stored.get("status") == "pending":
                mark_not_pending(pr, now)
            print(f"{key}: no longer pending")
        elif review_touched(live["pending"], stored):
            if stored.get("status") != "edited":
                pr["github"] = {**stored, "status": "edited", "checked_at": now}
                add_history(pr, "You have edited the pending review on GitHub", now)
            print(f"{key}: edited by you")
        else:
            print(f"{key}: pending, untouched")
    save_state(s)


def cmd_github_clear(a) -> None:
    """Delete our pending review (never one he edited, unless --force) and forget it.
    --done sweeps every Done card (merged, closed, expired) whose draft is still pending, so a
    private draft never outlives its PR; edited drafts are kept unless --force."""
    s = load_state()
    now = iso(utcnow())
    if a.done:
        keys = [k for k, p in s["prs"].items()
                if p["stage"] == "Done" and p.get("closed_because") in ("merged", "closed", "expired")
                and (p.get("github") or {}).get("status") == "pending"]
    elif a.all:
        keys = [k for k, p in s["prs"].items() if (p.get("github") or {}).get("status") in ("pending", "edited")]
    else:
        keys = [a.key]
    cleared = kept = failed = 0
    for key in keys:
        pr = s["prs"].get(key)
        if not pr:
            print(f"{key}: unknown")
            continue
        owner, repo = pr["repo"].split("/", 1)
        stored = pr.get("github") or {}
        try:
            live = pull_state(owner, repo, pr["number"])
            if live["pending"]:
                if review_touched(live["pending"], stored) and not a.force:
                    if stored.get("status") != "edited":
                        pr["github"] = {**stored, "status": "edited", "checked_at": now}
                    print(f"{key}: pending review edited by you, kept (use --force)")
                    kept += 1
                    continue
                gh(["api", "-X", "DELETE", f"repos/{owner}/{repo}/pulls/{pr['number']}/reviews/{live['pending']['databaseId']}"])
        except (GhError, KeyError, TypeError) as e:
            print(f"{key}: failed, left as is ({str(e)[:200]})")
            failed += 1
            continue
        pr["github"] = None
        add_history(pr, "Pending review removed from GitHub", now)
        if not pr.get("archived"):
            touch(pr, now)
        cleared += 1
        print(f"{key}: cleared")
        if a.done or a.all:
            save_state(s)
    save_state(s)
    if a.done or a.all:
        print(f"github-clear: {cleared} cleared, {kept} kept (edited by you), {failed} failed")


# ---- commands ----------------------------------------------------------------------------------


MOVES = {"review": "To review", "unpark": "To review", "park": "Parked", "done": "Done"}


def cmd_move(a) -> None:
    """Your manual moves. `review` and
    `unpark` both ask for a fresh review next run (which also re-posts the pending draft)."""
    s = load_state()
    pr = s["prs"].get(a.key)
    if not pr:
        raise SystemExit(f"unknown key {a.key}")
    now, frm, to = iso(utcnow()), pr["stage"], MOVES[a.cmd]
    if to == "To review":
        pr.update({"force_review": True, "status": "Draft", "blocked_reason": None})
        text = "You un-parked it" if frm == "Parked" else "You asked for a fresh review"
    elif to == "Parked":
        text = "You parked it"
    else:
        pr.update({"closed_because": "you closed it", "closed_at": now})
        text = "You closed it"
    if frm == "Parked" and to != "Done":
        # He pulled it out of Parked on purpose, so the other-reviewer rule must not put it back.
        pr["no_auto_park"] = True
    # A park he made himself is his; the frontend rule only lifts parks the routine made.
    pr["auto_parked"] = False
    pr["stage"] = to
    pr["archived"] = False if to != "Done" else pr.get("archived", False)
    add_history(pr, text, now)
    save_state(s)
    print(f"{a.key}: {frm} -> {to}")


BOT_MARKERS = ("[bot]", "copilot", "dependabot", "github-actions", "app/")


def is_bot(login: str) -> bool:
    low = (login or "").lower()
    return any(m in low for m in BOT_MARKERS)


def other_reviews(view: dict) -> dict[str, str]:
    """Latest APPROVED / CHANGES_REQUESTED per human reviewer who is not him. Comments do not
    count (bots only ever comment, and a comment is not a review)."""
    out: dict[str, str] = {}
    for rv in view.get("reviews") or []:
        login = (rv.get("author") or {}).get("login") or ""
        if not login or login == ME or is_bot(login):
            continue
        if rv.get("state") in ("APPROVED", "CHANGES_REQUESTED"):
            out[login] = rv["state"]
    return out


def touches_frontend(view: dict, pr: dict) -> bool:
    """From the `files` field of `gh pr view`; falls back to what we last saw if it is missing."""
    files = view.get("files")
    if files is None:
        return bool(pr.get("frontend"))
    return any((f.get("path") or "").startswith(FRONTEND_PREFIXES) for f in files)


def my_review_of(view: dict) -> str | None:
    latest = None
    for rv in view.get("reviews") or []:
        if (rv.get("author") or {}).get("login") != ME:
            continue
        st = rv.get("state")
        if st in MY_REVIEW:
            latest = MY_REVIEW[st]
    return latest


def cmd_resolve(a) -> None:
    s = load_state()
    now_dt = parse_iso(a.now) if a.now else utcnow()
    now = iso(now_dt)
    cutoff = now_dt - timedelta(days=EXPIRY_DAYS)
    gh = json.loads(Path(a.gh).read_text())
    to_review, closed, notes, parked = [], [], [], []

    for key, view in gh.items():
        if not view:
            continue
        pr = s["prs"].get(key)
        created = parse_iso(view["createdAt"])
        st = view.get("state")
        draft = bool(view.get("isDraft"))

        if pr is None:
            if st != "OPEN" or draft or created < cutoff:
                continue
            repo, num = key.rsplit("#", 1)
            pr = {
                "key": key, "number": int(num), "repo": repo, "title": view["title"], "url": view["url"],
                "author": (view.get("author") or {}).get("login"), "created_at": view["createdAt"],
                "head_sha": None, "tag": None, "stage": "To review",
                "status": "Draft", "my_review": None, "closed_because": None, "closed_at": None,
                "blocked_reason": None, "rounds": [], "history": [],
                "updated_at": now, "archived": False, "force_review": False,
            }
            add_history(pr, "Found on GitHub, review requested", now)
            s["prs"][key] = pr

        author = (view.get("author") or {}).get("login") or pr.get("author")
        if (pr["title"], pr["url"], pr.get("author")) != (view["title"], view["url"], author):
            pr["title"], pr["url"], pr["author"] = view["title"], view["url"], author
            touch(pr, now, body=False)
        pr["remote_sha"] = view.get("headRefOid")
        was_done = pr["stage"] == "Done"

        if st == "MERGED" or st == "CLOSED" or draft:
            why = "merged" if st == "MERGED" else "closed"
            if not was_done or pr.get("closed_because") != why:
                pr.update({"stage": "Done", "closed_because": why, "closed_at": now,
                           "status": "Ready" if pr.get("rounds") else "Draft"})
                add_history(pr, "Back to draft" if draft else why.capitalize(), now)
                closed.append({"key": key, "why": why, "pending_draft": (pr.get("github") or {}).get("status") == "pending"})
            continue

        # A PR that was closed or went back to draft and is open again gets a fresh start.
        # An expired PR does not: it is still open and still old, and reviving it here would make
        # it bounce between Done and To review every run.
        if was_done and pr.get("closed_because") == "closed" and st == "OPEN":
            pr.update({"stage": "To review", "status": "Draft", "closed_because": None,
                       "closed_at": None, "archived": False})
            add_history(pr, "Ready for review again", now)
            was_done = False

        if created < cutoff and not was_done:
            pr.update({"stage": "Done", "closed_because": "expired", "closed_at": now,
                       "status": "Ready" if pr.get("rounds") else "Draft"})
            add_history(pr, f"Expired after {EXPIRY_DAYS} days", now)
            closed.append({"key": key, "why": "expired", "pending_draft": (pr.get("github") or {}).get("status") == "pending"})
            continue

        mine = my_review_of(view)
        if mine and mine != pr.get("my_review"):
            pr["my_review"] = mine
            if pr["stage"] in ("To review", "Ready for you"):
                pr["stage"] = "Reviewed"
            add_history(pr, f"You reviewed on GitHub: {mine}", now)
            if (pr.get("github") or {}).get("status") == "pending":
                pr["github"] = {**pr["github"], "status": "submitted", "checked_at": now}

        # Frontend PRs are always his to review. One that was auto-parked before it touched the
        # frontend comes back with a fresh review, so its pending draft, deleted at park time, is
        # posted again.
        frontend = touches_frontend(view, pr)
        pr["frontend"] = frontend
        if frontend and pr["stage"] == "Parked" and pr.get("auto_parked") and not pr.get("my_review"):
            pr.update({"stage": "To review", "auto_parked": False, "force_review": True})
            add_history(pr, "Un-parked: it changes the frontend, which you always review", now)

        # Another human has already approved or requested changes, so the PR is in their hands:
        # park it and stop reviewing. Never re-park a card he pulled out of Parked himself.
        others = other_reviews(view)
        if (others and pr["stage"] in ("To review", "Ready for you") and not pr.get("my_review")
                and not pr.get("no_auto_park") and not frontend
                and (pr.get("author") or "") not in NEVER_AUTO_PARK_AUTHORS):
            who = ", ".join(f"{login} ({'approved' if st == 'APPROVED' else 'requested changes'})"
                            for login, st in others.items())
            pr["stage"] = "Parked"
            pr["auto_parked"] = True
            if pr["status"] == "In progress":
                pr["status"] = "Ready" if pr.get("rounds") else "Draft"
            add_history(pr, f"Parked: {who} already reviewed this PR", now)
            parked.append({"key": key, "by": list(others),
                           "pending_draft": (pr.get("github") or {}).get("status") == "pending"})
            continue

        moved = not same_sha(pr.get("head_sha"), pr.get("remote_sha"))
        if moved and pr["stage"] in ("Parked", "Done"):
            if pr.get("noted_sha") != pr["remote_sha"]:
                pr["noted_sha"] = pr["remote_sha"]
                add_history(pr, f"New commits {sha7(pr['remote_sha'])}, not reviewed (parked)", now)
            continue
        needs = (not pr.get("rounds")) or pr.get("force_review") or moved
        if pr["status"] == "Needs you" and not (moved or pr.get("force_review")):
            needs = False
        if needs:
            pr["status"] = "In progress"
            touch(pr, now)
            to_review.append({"key": key, "repo": pr["repo"], "number": pr["number"], "url": pr["url"],
                              "sha": pr["remote_sha"], "round": len(pr["rounds"]) + 1,
                              "previous": (ROOT / pr["rounds"][-1]["file"]).as_posix() if pr["rounds"] else None,
                              "reason": "forced" if pr.get("force_review") else ("new commits" if pr["rounds"] else "new")})

    for key, pr in s["prs"].items():
        if pr["stage"] == "Done" and not pr.get("archived") and pr.get("closed_at"):
            if parse_iso(pr["closed_at"]) + timedelta(days=ARCHIVE_DAYS) <= now_dt:
                pr["archived"] = True
                touch(pr, now)
                notes.append({"key": key, "archived": True})

    save_state(s)
    print(json.dumps({"review": to_review, "closed": closed, "archived": notes, "parked": parked}, indent=2))


def cmd_save_round(a) -> None:
    s = load_state()
    pr = s["prs"].get(a.key)
    if not pr:
        raise SystemExit(f"unknown key {a.key}")
    if len(a.sha) != 40:
        print(f"warning: sha {a.sha!r} is not 40 chars, storing it anyway", file=sys.stderr)
    now = iso(utcnow())
    raw = Path(a.file).read_text()
    body, meta = split_trailer(raw)
    body = normalise(body)
    d = derive(body)
    verdict = meta.get("verdict") or d["verdict"]
    verdict = next((v for v in VERDICTS if v.lower() == verdict.lower()), d["verdict"])
    findings = int(meta["findings"]) if meta.get("findings", "").isdigit() else d["findings"]
    blockers = int(meta["blockers"]) if meta.get("blockers", "").isdigit() else d["blockers"]
    tldr = meta.get("tldr") or d["tldr"]

    prev_md = read_review(pr)
    carried = retracted = new = None
    if prev_md and pr.get("rounds"):
        carried, retracted, new = diff_rounds(prev_md, body)

    path = review_path(a.key, a.sha)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body + "\n")
    n = len(pr.get("rounds") or []) + 1
    pr.setdefault("rounds", []).append({
        "n": n, "at": now, "sha": a.sha, "verdict": verdict, "findings": findings, "blockers": blockers,
        "tldr": tldr, "file": str(path.relative_to(ROOT)), "carried": carried, "retracted": retracted, "new": new,
    })
    pr.update({"head_sha": a.sha, "verdict": verdict, "tldr": tldr, "findings": findings, "blockers": blockers,
               "last_reviewed": now, "status": "Ready", "blocked_reason": None, "force_review": False})
    if a.tag:
        pr["tag"] = a.tag
    if pr["stage"] == "To review":
        pr["stage"] = "Ready for you"
    line = f"Round {n} · reviewed at {sha7(a.sha)} · {findings} findings, {blockers} blockers · {verdict}"
    if carried is not None:
        line += f" · {carried} carried, {retracted} retracted, {new} new"
    add_history(pr, line, now)
    save_state(s)
    print(f"{a.key}: {line}")


def cmd_fail(a) -> None:
    s = load_state()
    pr = s["prs"].get(a.key)
    if not pr:
        raise SystemExit(f"unknown key {a.key}")
    pr.update({"status": "Needs you", "blocked_reason": a.reason, "force_review": False})
    add_history(pr, f"Could not review: {a.reason}")
    save_state(s)
    print(f"{a.key}: Needs you")


def cmd_counts(a) -> None:
    s = load_state()
    prs = [p for p in s["prs"].values() if not p.get("archived")]
    out = {st: sum(1 for p in prs if p["stage"] == st) for st in STAGES}
    out["needs_you"] = sum(1 for p in prs if p["status"] == "Needs you")
    out["notify"] = out["Ready for you"] + out["needs_you"]
    print(json.dumps(out))


def cmd_show(a) -> None:
    s = load_state()
    if a.keys:
        print("\n".join(k for k, p in s["prs"].items() if not p.get("archived")))
        return
    if a.key:
        pr = s["prs"].get(a.key)
        if not pr:
            raise SystemExit(f"unknown key {a.key}")
        gh_word = GITHUB_WORDS.get((pr.get("github") or {}).get("status"), "none")
        print(f"{card_title(pr)}\n{pr['url']}\n"
              f"{pr['stage']} · {pr['status']} · {pr.get('verdict') or 'no verdict'} · "
              f"round {len(pr.get('rounds') or [])} at {sha7(pr.get('head_sha'))} · pending draft: {gh_word}"
              + (" · frontend" if pr.get("frontend") else ""))
        if pr.get("blocked_reason"):
            print(f"Needs you: {pr['blocked_reason']}")
        md = read_review(pr)
        print("\n" + (md.strip() if md else "No review yet.") + "\n\nHistory")
        for h in pr.get("history", []):
            print(f"- {local_stamp(h['at'])} · {h['text']}")
        return
    rows = sorted(s["prs"].items(), key=lambda kv: (STAGES.index(kv[1]["stage"]), kv[1]["created_at"]))
    for key, pr in rows:
        if pr.get("archived") and not a.all:
            continue
        if pr["stage"] == "Done" and not a.all:
            continue
        gh_word = GITHUB_WORDS.get((pr.get("github") or {}).get("status"), "")
        fe = "FE" if pr.get("frontend") else "  "
        print(f"{pr['stage']:13} {fe} {str(pr.get('verdict') or '-'):19} {gh_word:14} "
              f"{card_title(pr)[:60]:60} {pr['url']}")


def cmd_cleanup(a) -> None:
    removed = []
    for p in ROOT.iterdir():
        if p.name in KEEP or p.name.startswith("state.json"):
            continue
        shutil.rmtree(p) if p.is_dir() else p.unlink()
        removed.append(p.name)
    print(f"removed {len(removed)} item(s): {', '.join(sorted(removed)) or 'nothing'}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("resolve"); p.add_argument("gh"); p.add_argument("--now"); p.set_defaults(fn=cmd_resolve)
    p = sub.add_parser("save-round"); p.add_argument("key"); p.add_argument("sha"); p.add_argument("file")
    p.add_argument("--tag"); p.set_defaults(fn=cmd_save_round)
    p = sub.add_parser("fail"); p.add_argument("key"); p.add_argument("reason"); p.set_defaults(fn=cmd_fail)
    for name in MOVES:
        p = sub.add_parser(name); p.add_argument("key"); p.set_defaults(fn=cmd_move)
    p = sub.add_parser("github-sync"); p.add_argument("key"); p.add_argument("--diff"); p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true"); p.set_defaults(fn=cmd_github_sync)
    p = sub.add_parser("github-check"); p.add_argument("key", nargs="?"); p.add_argument("--all", action="store_true"); p.set_defaults(fn=cmd_github_check)
    p = sub.add_parser("github-clear"); p.add_argument("key", nargs="?"); p.add_argument("--all", action="store_true")
    p.add_argument("--done", action="store_true")
    p.add_argument("--force", action="store_true"); p.set_defaults(fn=cmd_github_clear)
    sub.add_parser("counts").set_defaults(fn=cmd_counts)
    p = sub.add_parser("show"); p.add_argument("key", nargs="?"); p.add_argument("--all", action="store_true")
    p.add_argument("--keys", action="store_true", help="every tracked key that is not archived"); p.set_defaults(fn=cmd_show)
    sub.add_parser("cleanup").set_defaults(fn=cmd_cleanup)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
