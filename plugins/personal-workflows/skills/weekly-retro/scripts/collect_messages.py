#!/usr/bin/env python3
"""Pull what the human typed out of the local Claude Code transcripts into one short file.

Read-only on transcripts. The counts it prints never include message text.

Usage:
    python3 collect_messages.py [--since YYYY-MM-DD] [--skip-session ID ...] [--counts]
                                [--projects-dir DIR] [--output FILE]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path

MESSAGE_LIMIT = 1500
BEFORE_LIMIT = 300
TOOL_INPUT_LIMIT = 200
REFUSAL_REASON_MARKER = "the user said:"
RETRO_DIR = Path("~/.claude/weekly-retro").expanduser()


@dataclass
class Message:
    moment: datetime
    kind: str
    text: str
    before: str
    cwd: str


@dataclass
class Session:
    session_id: str
    is_automated: bool = False
    is_dated: bool = False
    has_content: bool = False
    is_in_window: bool = False
    has_human_message: bool = False
    versions: set = field(default_factory=set)
    messages: list = field(default_factory=list)


@dataclass
class Totals:
    sessions: list = field(default_factory=list)
    automated: int = 0
    unreadable_lines: int = 0
    transcript_files: int = 0
    recent_files_with_content: int = 0
    dated_recent_files: int = 0

    def message_count(self) -> int:
        return sum(message.kind != "refused" for session in self.sessions for message in session.messages)

    def unrecognised(self) -> list:
        return [session for session in self.sessions if not session.has_human_message]


def squash(text: str) -> str:
    return " ".join(text.split())


def read_text(content) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    return "\n".join(
        block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text"
    )


def read_blocks(row: dict) -> list:
    content = (row.get("message") or {}).get("content")
    return [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []


def read_slash_command(text: str) -> str:
    name = re.search(r"<command-name>(.*?)</command-name>", text, re.S)
    if not text.lstrip().startswith("<command-") or not name:
        return text
    args = re.search(r"<command-args>(.*?)</command-args>", text, re.S)
    rest = re.sub(r"<command-(name|message|args)>.*?</command-\1>", "", text, flags=re.S)
    return " ".join(["/" + name.group(1).strip().lstrip("/"), args.group(1) if args else "", rest])


def clean(text: str) -> str:
    text = re.sub(r"<pasted_content\b[^>]*>.*?</pasted_content\b[^>]*>", "[pasted text]", text, flags=re.S)
    text = re.sub(r"<system-reminder>.*?</system-reminder>", "", text, flags=re.S)
    text = squash(read_slash_command(text))
    return text if len(text) <= MESSAGE_LIMIT else text[:MESSAGE_LIMIT] + "[cut]"


def parse_timestamp(value) -> datetime:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment.astimezone()


def read_rows(path: Path) -> tuple:
    rows, unreadable = [], 0
    with path.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                row = None
            if isinstance(row, dict):
                rows.append(row)
            else:
                unreadable += 1
    return rows, unreadable


def find_human_text(row: dict) -> tuple:
    """Return the kind and raw text of a message the human sent, or None."""
    if row.get("type") == "user" and (row.get("origin") or {}).get("kind") == "human":
        return "said", read_text((row.get("message") or {}).get("content"))
    attachment = row.get("attachment") or {}
    if (
        row.get("type") == "attachment"
        and attachment.get("type") == "queued_command"
        and (attachment.get("origin") or {}).get("kind") == "human"
    ):
        return "said while working", read_text(attachment.get("prompt"))
    return None


def find_refusals(row: dict, tool_calls: dict) -> list:
    if row.get("type") != "user" or row.get("toolDenialKind") != "user-rejected":
        return []
    refusals = []
    for block in read_blocks(row):
        if block.get("type") == "tool_result":
            call = tool_calls.get(block.get("tool_use_id"), {})
            tool_input = squash(json.dumps(call.get("input", {}), ensure_ascii=False))
            refusal = "{} {}".format(call.get("name", "unknown tool"), tool_input[:TOOL_INPUT_LIMIT])
            reason = clean(read_text(block.get("content")).partition(REFUSAL_REASON_MARKER)[2])
            refusals.append("{} {} {}".format(refusal, REFUSAL_REASON_MARKER, reason) if reason else refusal)
    return refusals


def is_metadata_only(rows: list, unreadable: int) -> bool:
    conversation_types = ("user", "assistant", "attachment")
    return not unreadable and all(
        isinstance(row.get("type"), str) and row["type"] not in conversation_types for row in rows
    )


def describe_session(session_id: str, rows: list, moments: list, unreadable: int, since: datetime) -> Session:
    is_dated = any(moments)
    has_content = bool(rows or unreadable)
    if is_dated:
        is_in_window = any(moment and moment >= since for moment in moments)
    else:
        # A file we cannot date may be a format change, which must not look like a quiet week.
        is_in_window = has_content and not is_metadata_only(rows, unreadable)
    return Session(
        session_id,
        is_automated={row["entrypoint"] for row in rows if row.get("entrypoint")} == {"sdk-cli"},
        is_dated=is_dated,
        has_content=has_content,
        is_in_window=is_in_window,
        versions={str(row["version"]) for row in rows if row.get("version")},
    )


def find_tool_calls(row: dict) -> dict:
    return {block.get("id"): block for block in read_blocks(row) if block.get("type") == "tool_use"}


def find_last_reply(row: dict) -> str:
    replies = [block.get("text", "") for block in read_blocks(row) if block.get("type") == "text"]
    return next((squash(reply)[-BEFORE_LIMIT:] for reply in reversed(replies) if reply.strip()), "")


def read_session(session_id: str, rows: list, unreadable: int, since: datetime, seen: set) -> Session:
    moments = [parse_timestamp(row.get("timestamp")) for row in rows]
    session = describe_session(session_id, rows, moments, unreadable, since)
    tool_calls, said_before = {}, ""
    for row, moment in zip(rows, moments):
        if row.get("isSidechain") or row.get("isMeta") or row.get("isCompactSummary"):
            continue
        if row.get("type") == "assistant":
            tool_calls.update(find_tool_calls(row))
            said_before = find_last_reply(row) or said_before
            continue
        human = find_human_text(row)
        if human and human[1].strip() and moment:
            session.has_human_message = True
        uuid = row.get("uuid")
        if not moment or moment < since or uuid in seen:
            continue
        if uuid:
            seen.add(uuid)
        found = [(human[0], clean(human[1]))] if human else []
        found += [("refused", refusal) for refusal in find_refusals(row, tool_calls)]
        session.messages += [
            Message(moment, kind, text, said_before, row.get("cwd") or "") for kind, text in found if text
        ]
    return session


def find_transcripts(projects_dir: Path) -> list:
    # Listed by hand because glob skips folders it cannot read without saying so.
    return [
        path
        for folder in projects_dir.iterdir()
        if folder.is_dir()
        for path in folder.iterdir()
        if path.suffix == ".jsonl"
    ]


def collect(projects_dir: Path, since: datetime, skip_sessions: list) -> Totals:
    totals, seen = Totals(), set()
    # Oldest first, so a message repeated by a resumed session stays with the original.
    paths = sorted(find_transcripts(projects_dir), key=lambda path: path.stat().st_mtime)
    totals.transcript_files = len(paths)
    for path in paths:
        if path.stem in skip_sessions or path.stat().st_mtime < since.timestamp():
            continue
        rows, unreadable = read_rows(path)
        totals.unreadable_lines += unreadable
        session = read_session(path.stem, rows, unreadable, since, seen)
        totals.recent_files_with_content += session.has_content
        totals.dated_recent_files += session.is_dated
        if not session.is_in_window:
            continue
        if session.is_automated:
            totals.automated += 1
        else:
            totals.sessions.append(session)
    return totals


def find_repo_name(cwd: str) -> str:
    if not cwd:
        return "unknown"
    if not Path(cwd).is_dir():
        # Often a deleted worktree, and git can no longer say which repo it belonged to.
        return "{} (folder gone)".format(Path(cwd).name)
    try:
        result = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True,
            text=True,
        )
    except OSError:
        return Path(cwd).name
    if result.returncode != 0 or not result.stdout.strip():
        return Path(cwd).name
    return Path(result.stdout.strip()).parent.name


def format_sessions(sessions: list) -> str:
    sections = []
    with_messages = [session for session in sessions if session.messages]
    for session in with_messages:
        session.messages.sort(key=lambda message: message.moment)
    for session in sorted(with_messages, key=lambda session: session.messages[0].moment):
        first = session.messages[0]
        lines = ["## {} | {} | {:%Y-%m-%d}".format(session.session_id, find_repo_name(first.cwd), first.moment)]
        for message in session.messages:
            lines.append("- {:%Y-%m-%d %H:%M} [{}] {}".format(message.moment, message.kind, message.text))
            lines.append("  before: " + (message.before or "(nothing)"))
        sections.append("\n".join(lines) + "\n")
    return "\n".join(sections)


def write_private(output: Path, text: str) -> None:
    folder = output.parent
    is_ours_to_lock = not folder.exists() or folder == RETRO_DIR
    folder.mkdir(parents=True, exist_ok=True)
    if is_ours_to_lock:
        folder.chmod(0o700)
    descriptor = os.open(str(output), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", errors="replace") as file:
        os.fchmod(file.fileno(), 0o600)
        file.write(text)


def print_counts(totals: Totals) -> None:
    messages = [message for session in totals.sessions for message in session.messages]
    refusals = sum(message.kind == "refused" for message in messages)
    unrecognised = totals.unrecognised()
    versions = sorted(set().union(*(session.versions for session in unrecognised)))
    print("sessions read: {}".format(len(totals.sessions)))
    print("automated sessions skipped: {}".format(totals.automated))
    print("messages: {}".format(totals.message_count()))
    print("refusals: {}".format(refusals))
    print("unreadable lines: {}".format(totals.unreadable_lines))
    print(
        "sessions with no human message recognised: {}{}".format(
            len(unrecognised),
            " (Claude Code {})".format(", ".join(versions) or "version unknown") if unrecognised else "",
        )
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--since", type=date.fromisoformat, default=date.today() - timedelta(days=7))
    parser.add_argument("--skip-session", action="append", default=[])
    parser.add_argument("--projects-dir", type=Path, default=Path("~/.claude/projects").expanduser())
    parser.add_argument("--output", type=Path, default=RETRO_DIR / "this-week.md")
    parser.add_argument("--counts", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.projects_dir.is_dir():
        print("ERROR: there is no projects folder at {}".format(args.projects_dir), file=sys.stderr)
        return 1
    since = datetime.combine(args.since, time.min).astimezone()
    try:
        totals = collect(args.projects_dir, since, args.skip_session)
    except OSError as error:
        print("ERROR: could not read {}: {}. Nothing was written.".format(error.filename, error.strerror), file=sys.stderr)
        return 1
    if not totals.transcript_files:
        print("ERROR: there are no transcript files in {}. Nothing was written.".format(args.projects_dir), file=sys.stderr)
        return 1
    print_counts(totals)
    if totals.recent_files_with_content and not totals.dated_recent_files:
        print(
            "ERROR: no recent transcript has a readable date, the format may have changed. Nothing was written.",
            file=sys.stderr,
        )
        return 1
    unrecognised = len(totals.unrecognised())
    if totals.sessions and unrecognised == len(totals.sessions):
        print(
            "ERROR: no human message recognised in any interactive session, "
            "the transcript format may have changed. Nothing was written.",
            file=sys.stderr,
        )
        return 1
    if unrecognised:
        print("WARNING: {} sessions had no human message we recognised, so some may be missing.".format(unrecognised))
    if totals.sessions and not totals.message_count():
        print(
            "WARNING: read {} sessions but collected no messages, so we may be missing some.".format(
                len(totals.sessions)
            )
        )
    if not totals.sessions:
        print("No interactive sessions since {}, it was a quiet week.".format(args.since))
    if not args.counts:
        write_private(args.output, format_sessions(totals.sessions))
        print("wrote {}".format(args.output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
