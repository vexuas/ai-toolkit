#!/usr/bin/env python3
"""Audit every git worktree and local branch of a repo and say what is safe to remove.

Read-only. Prints one TSV row per local branch (worktree-backed or not) and one per
detached worktree, with the facts the cleanup decision depends on, plus a suggested verdict. The verdict is a
starting point: rows marked `review:` need a human-shaped judgment call (read the
PR's closing comment, decide whether a demo snapshot matters) that the skill body
describes.

Usage:
    python3 audit.py [REPO_ROOT] [--no-fetch] [--json]

Requires `git` and an authenticated `gh`.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

ISO_WEEK = re.compile(r"^\d{4}-W\d{2}$")


def sh(args: list[str], cwd: str | None = None, check: bool = True) -> str:
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if check and result.returncode != 0:
        raise RuntimeError(f"{' '.join(args)}\n{result.stderr.strip()}")
    return result.stdout.strip()


def git(*args: str, cwd: str | None = None, check: bool = True) -> str:
    return sh(["git", *args], cwd=cwd, check=check)


@dataclass
class Row:
    branch: str
    worktree: str = ""
    tip: str = ""
    last_commit: str = ""
    remote: str = ""  # tracked | gone | none
    ahead: int = 0
    dirty: int = 0
    dirty_sample: str = ""
    pr: str = ""
    pr_state: str = ""
    pr_base: str = ""
    pr_merged: str = ""
    pr_title: str = ""
    tip_is_pr_head: str = ""  # yes | no | n/a
    release_tags: str = ""  # final vX.Y.Z tags only; an rc tag does not mean shipped
    rc_tags: str = ""
    other_remotes_containing: str = ""
    has_shared_history: bool = True
    own_files: int = 0
    own_files_differ_from_main: int = 0
    verdict: str = ""
    reasons: list[str] = field(default_factory=list)


def worktree_map(root: str) -> dict[str, str]:
    """branch -> worktree path, from `git worktree list --porcelain`."""
    mapping: dict[str, str] = {}
    path = ""
    for line in git("worktree", "list", "--porcelain", cwd=root).splitlines():
        if line.startswith("worktree "):
            path = line[len("worktree ") :]
        elif line.startswith("branch "):
            mapping[line[len("branch ") :].removeprefix("refs/heads/")] = path
    return mapping


def detached_worktrees(root: str) -> list[str]:
    paths = []
    path = ""
    for line in git("worktree", "list", "--porcelain", cwd=root).splitlines():
        if line.startswith("worktree "):
            path = line[len("worktree ") :]
        elif line == "detached":
            paths.append(path)
    return paths


def detached_row(path: str) -> Row:
    row = Row(branch="(detached)", worktree=path)
    if not Path(path).is_dir():
        row.verdict = "review: detached worktree, its folder is already gone"
        row.reasons.append("`git worktree prune` clears it")
        return row
    row.tip, row.last_commit = git("log", "-1", "--format=%h%x09%cs", cwd=path).split("\t")
    fill_dirty(row)
    row.verdict = "review: detached worktree"
    if row.dirty:
        row.reasons.append(f"{row.dirty} dirty path(s): {row.dirty_sample}")
    if not git("for-each-ref", "--contains", "HEAD", cwd=path):
        row.reasons.append("its commits are on no branch or tag, removing it loses them")
    return row


def fill_dirty(row: Row) -> None:
    status = [l for l in git("status", "--porcelain", cwd=row.worktree).splitlines() if l]
    row.dirty = len(status)
    row.dirty_sample = "; ".join(s.strip() for s in status[:3])


def local_branches(root: str) -> list[tuple[str, str, str, str, str]]:
    fmt = "%(refname:short)%09%(upstream:short)%09%(upstream:track)%09%(committerdate:short)%09%(objectname:short=9)"
    rows = []
    for line in git("for-each-ref", "refs/heads", f"--format={fmt}", cwd=root).splitlines():
        parts = line.split("\t")
        while len(parts) < 5:
            parts.append("")
        rows.append(tuple(parts))  # type: ignore[arg-type]
    return rows  # type: ignore[return-value]


def pr_for(repo: str, branch: str, root: str) -> dict | None:
    out = sh(
        [
            "gh", "pr", "list", "--repo", repo, "--head", branch, "--state", "all",
            "--limit", "5", "--json", "number,state,baseRefName,mergedAt,headRefOid,title,updatedAt",
        ],
        cwd=root,
        check=False,
    )
    try:
        prs = json.loads(out or "[]")
    except json.JSONDecodeError:
        return None
    if not prs:
        return None
    # Prefer a merged PR, then an open one, then the most recently updated.
    prs.sort(key=lambda p: (p["state"] != "MERGED", p["state"] != "OPEN", p["updatedAt"]), reverse=False)
    return prs[0]


def own_files_check(root: str, main_ref: str, branch: str) -> tuple[int, int] | None:
    """How many files the branch changed vs its merge-base, and how many of those
    still differ from main. 0 differing means main already holds everything.
    None means the branch shares no history with main."""
    base = git("merge-base", main_ref, branch, cwd=root, check=False)
    if not base:
        return None
    # -z because git escapes accented names otherwise, and the escaped name matches no file.
    files = [f for f in git("diff", "--name-only", "-z", base, branch, cwd=root).split("\0") if f]
    if not files:
        return 0, 0
    differing = [
        f for f in git("diff", "--name-only", "-z", main_ref, branch, "--", *files, cwd=root).split("\0") if f
    ]
    return len(files), len(differing)


def audit(root: str, fetch: bool) -> list[Row]:
    repo = sh(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"], cwd=root)
    if fetch:
        git("fetch", "--prune", "--quiet", "origin", cwd=root)
    main = git("symbolic-ref", "--short", "refs/remotes/origin/HEAD", cwd=root, check=False)
    main = main.removeprefix("origin/") if main else "main"
    main_ref = f"origin/{main}"
    worktrees = worktree_map(root)
    rows: list[Row] = []

    for branch, upstream, track, date, tip in local_branches(root):
        row = Row(branch=branch, tip=tip, last_commit=date, worktree=worktrees.get(branch, ""))
        if branch == main:
            row.verdict = "skip: default branch"
            rows.append(row)
            continue

        if not upstream:
            row.remote = "none"
        elif "gone" in track:
            row.remote = "gone"
        else:
            row.remote = "tracked"
            row.ahead = int(git("rev-list", "--count", f"{upstream}..{branch}", cwd=root) or 0)

        if row.worktree:
            fill_dirty(row)

        pr = pr_for(repo, branch, root)
        if pr:
            row.pr = f"#{pr['number']}"
            row.pr_state = pr["state"]
            row.pr_base = pr["baseRefName"]
            row.pr_merged = (pr.get("mergedAt") or "")[:10]
            row.pr_title = pr["title"]
            full_tip = git("rev-parse", branch, cwd=root)
            row.tip_is_pr_head = "yes" if full_tip == pr["headRefOid"] else "no"
        else:
            row.tip_is_pr_head = "n/a"

        tags = [t for t in git("tag", "--contains", tip, cwd=root, check=False).splitlines() if t]
        row.release_tags = " ".join(t for t in tags if "-rc" not in t)
        row.rc_tags = " ".join(t for t in tags if "-rc" in t)

        containing = [
            c.strip()
            for c in git("branch", "-r", "--contains", tip, cwd=root, check=False).splitlines()
            if c.strip() and c.strip() != f"origin/{branch}" and "->" not in c
        ]
        row.other_remotes_containing = " ".join(containing[:4])

        own_files = own_files_check(root, main_ref, branch)
        if own_files is None:
            row.has_shared_history = False
        else:
            row.own_files, row.own_files_differ_from_main = own_files
        decide(row, main)
        rows.append(row)
    rows.extend(detached_row(path) for path in detached_worktrees(root))
    return rows


def decide(row: Row, main: str) -> None:
    """Set the verdict. Uncommitted changes are never safe to remove without a look."""
    suggest(row, main)
    if row.dirty and row.verdict.startswith("remove: "):
        row.verdict = "review: uncommitted changes, otherwise " + row.verdict.removeprefix("remove: ")


def suggest(row: Row, main: str) -> None:
    r = row.reasons
    if row.ahead:
        r.append(f"{row.ahead} unpushed commit(s)")
    if row.dirty:
        r.append(f"{row.dirty} dirty path(s): {row.dirty_sample}")

    if row.worktree.endswith("-release"):
        row.verdict = "keep: the standing release worktree"
        return

    if row.pr_state == "OPEN":
        row.verdict = "keep: open PR"
        return

    if row.pr_state == "MERGED":
        if row.pr_base != main:
            row.verdict = f"review: PR merged into {row.pr_base}, not {main}"
            r.append("check whether that base ever reached main")
        elif row.tip_is_pr_head == "no":
            row.verdict = "review: merged but local tip moved past the PR head"
        else:
            row.verdict = f"remove: merged to {main}"
        return

    if row.pr_state == "CLOSED":
        row.verdict = "review: PR closed without merge"
        r.append("read the closing comment; remote branch " + ("stays on origin" if row.remote == "tracked" else "is already gone"))
        return

    # No PR at all.
    if ISO_WEEK.match(row.branch):
        if row.release_tags:
            row.verdict = f"remove: shipped release, tip tagged {row.release_tags}"
        elif row.rc_tags:
            row.verdict = f"keep: release in flight, only rc tags so far ({row.rc_tags})"
        else:
            row.verdict = "keep: release branch not yet tagged"
        return

    if not row.has_shared_history:
        row.verdict = "review: no PR and no shared history with main"
    elif row.own_files and row.own_files_differ_from_main == 0:
        row.verdict = "remove: no PR, but every file it touched matches main"
    elif row.own_files == 0 and row.worktree:
        row.verdict = "keep: fresh worktree, nothing committed yet"
    elif row.own_files == 0:
        row.verdict = "remove: no PR, no commits of its own"
    else:
        row.verdict = "review: no PR and content not on main"
        r.append(f"{row.own_files_differ_from_main}/{row.own_files} touched files differ from main")
        if row.other_remotes_containing:
            r.append(f"tip is contained in {row.other_remotes_containing}")


COLUMNS = [
    "branch", "worktree", "remote", "dirty", "last_commit", "pr", "pr_state", "pr_base",
    "pr_merged", "tip_is_pr_head", "release_tags", "verdict", "reasons",
]


def main_cli() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("root", nargs="?", default=None, help="repo root (default: toplevel of cwd)")
    parser.add_argument("--no-fetch", action="store_true", help="skip `git fetch --prune`")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of TSV")
    args = parser.parse_args()

    root = args.root or git("rev-parse", "--show-toplevel")
    rows = audit(root, fetch=not args.no_fetch)

    if args.json:
        print(json.dumps([asdict(r) for r in rows], indent=2))
        return 0

    # Empty cells print as "-" so `column -t -s $'\t'` keeps the columns aligned.
    print("\t".join(COLUMNS))
    for row in rows:
        d = asdict(row)
        d["worktree"] = d["worktree"].rsplit("/", 1)[-1] if d["worktree"] else ""
        d["reasons"] = " | ".join(d["reasons"])
        print("\t".join(str(d[c]) if d[c] not in ("", None) else "-" for c in COLUMNS))
    return 0


if __name__ == "__main__":
    sys.exit(main_cli())
