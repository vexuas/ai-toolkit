#!/usr/bin/env python3
"""Stop Claude pushing to a default branch, merging a PR, changing its draft state or reviewing it.

It only reads the command text, so it catches mistakes. It is not a security wall.
"""

import json
import os
import re
import shlex
import subprocess
import sys

MESSAGE_PREFIX = "Blocked by the personal-workflows plugin: "
UNCLEAR_BRANCH_MESSAGE = (
    MESSAGE_PREFIX + "couldn't tell which branch this pushes to. "
    "Name the branch, like `git push origin my-branch`."
)
UNREADABLE_BODY_MESSAGE = (
    MESSAGE_PREFIX + "couldn't read what this sends to GitHub. "
    "Put the text itself in the command, or in a file that exists before the command runs."
)

MERGE = "merging a pull request"
AUTO_MERGE = "turning on auto-merge"
REVIEW = "submitting a pull request review"
DRAFT_CHANGE = "changing a pull request's draft state"
OFF_SWITCH_CHANGE = "changing the setting that turns these blocks off"

BLOCKED_LINEAR_TOOLS = {
    "MergePullRequest": MERGE,
    "EnablePullRequestAutoMerge": AUTO_MERGE,
    "SubmitPullRequestReview": REVIEW,
}
BLOCKED_MUTATIONS = {
    "mergePullRequest": MERGE,
    "enqueuePullRequest": MERGE,
    "enablePullRequestAutoMerge": AUTO_MERGE,
    "convertPullRequestToDraft": DRAFT_CHANGE,
    "markPullRequestReadyForReview": DRAFT_CHANGE,
    "submitPullRequestReview": REVIEW,
}
REVIEW_EVENTS = "APPROVE|REQUEST_CHANGES|COMMENT"

OFF_SWITCH = "personal-workflows.allowRiskyActions"
PROTECTED_BRANCHES = {"main", "master", "develop"}
SHELL_WORDS = {"if", "then", "do", "else", "elif", "while", "until", "!", "{", "{}"}
WRAPPERS = {"sudo", "env", "command", "exec", "time", "nohup", "timeout", "xargs"}
GH_VALUE_OPTIONS = {"-R", "--repo", "-b", "--body", "-F", "--body-file", "-t", "--subject", "-A", "--author-email"}
GH_VALUE_OPTIONS |= {"--match-head-commit"}
GH_API_VALUE_OPTIONS = {"-X", "--method", "-f", "--raw-field", "-F", "--field", "-H", "--header", "-q", "--jq"}
GH_API_VALUE_OPTIONS |= {"-t", "--template", "-p", "--preview", "--input", "--hostname", "--cache"}
SEPARATORS = ";&|()\n"


def build_block_message(action: str) -> str:
    return (
        MESSAGE_PREFIX + action + ". Claude can't do this, even when asked. Don't look for another way. "
        "Tell the user they'll have to do this one themselves."
    )


def run_git(folder, *args):
    """The output of a git command, or None if it failed or we don't know the folder."""
    if folder is None:
        return None
    try:
        result = subprocess.run(["git", "-C", folder] + list(args), capture_output=True, text=True, timeout=5)
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def has_blocks_turned_off(folder) -> bool:
    # Without this, a --global setting would count outside a repo too.
    if run_git(folder, "rev-parse", "--git-dir") is None:
        return False
    return run_git(folder, "config", "--type=bool", "--get", OFF_SWITCH) == "true"


def resolve_path(folder, path: str):
    if "$" in path or "`" in path:
        return None
    path = os.path.expanduser(path)
    if os.path.isabs(path):
        return path
    return None if folder is None else os.path.join(folder, path)


def strip_heredocs(text: str) -> str:
    # A stray quote in a heredoc would throw off the split into commands.
    lines = text.split("\n")
    kept = []
    index = 0
    while index < len(lines):
        line = lines[index]
        kept.append(line)
        index += 1
        for dash, delimiter in re.findall(r"(?<!<)<<(-?)\s*['\"]?\\?(\w+)", line):
            for end in range(index, len(lines)):
                if (lines[end].lstrip("\t") if dash else lines[end]) == delimiter:
                    index = end + 1
                    break
    return "\n".join(kept)


def strip_comments(text: str) -> str:
    # Quoted text is matched first, so a # inside it stays.
    quoted_or_comment = r"""('[^']*'|"(?:\\.|[^"\\])*"|\\.)|(?<![^\s;&|()])#[^\n]*"""
    return re.sub(quoted_or_comment, lambda match: match.group(1) or "", text)


def tokenise(text: str) -> list:
    lexer = shlex.shlex(text, posix=True, punctuation_chars=SEPARATORS)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def split_commands(command: str) -> list:
    text = strip_comments(strip_heredocs(command.replace("\\\n", "")))
    text = re.sub(r"\$\(\s*git (branch --show-current|rev-parse --abbrev-ref HEAD)\s*\)", "HEAD", text)
    text = re.sub(r"\$\(\s*git rev-parse --show-toplevel\s*\)", ".", text)
    # Otherwise the & in 2>&1 would look like the end of a command.
    text = re.sub(r">&|&>", ">", text)
    try:
        tokens = tokenise(text)
    except ValueError:
        tokens = []
        for line in text.split("\n"):
            try:
                tokens += tokenise(line)
            except ValueError:
                tokens += line.split()
            tokens.append("\n")
    commands = [[]]
    for token in tokens:
        if token and all(char in SEPARATORS for char in token):
            # Brackets stay in the list, because a cd inside them ends with them.
            commands.extend([char] for char in token if char in "()")
            commands.append([])
        else:
            commands[-1].append(token)
    return [drop_prefixes(drop_redirects(words)) for words in commands if words]


def drop_redirects(words: list) -> list:
    kept = []
    is_redirect_file = False
    for word in words:
        redirect = re.match(r"([^<>\s]*)[<>]+(\S*)$", word)
        if is_redirect_file:
            is_redirect_file = False
        elif redirect:
            if redirect.group(1) and not redirect.group(1).isdigit():
                kept.append(redirect.group(1))
            is_redirect_file = not redirect.group(2)
        else:
            kept.append(word)
    return kept


def drop_prefixes(words: list) -> list:
    has_wrapper = False
    for index, word in enumerate(words):
        if word in WRAPPERS:
            has_wrapper = True
        elif not (
            word in SHELL_WORDS
            or re.match(r"[A-Za-z_]\w*\+?=", word)
            or (has_wrapper and re.match(r"-|\d+(\.\d+)?[smhd]?$", word))
        ):
            return words[index:]
    return []


class ShellState:
    """What earlier commands in the line will have changed, since none of them has run yet."""

    def __init__(self, folder):
        self.folder = folder
        self.branches = {}
        self.previous_branches = {}

    def copy(self):
        state = ShellState(self.folder)
        state.branches = dict(self.branches)
        state.previous_branches = dict(self.previous_branches)
        return state

    def get_repo(self, folder):
        return run_git(folder, "rev-parse", "--show-toplevel") or folder

    def get_branch(self, folder):
        """The branch we'd be on by now, or None if we can't tell."""
        repo = self.get_repo(folder)
        if repo in self.branches:
            return self.branches[repo]
        return run_git(folder, "symbolic-ref", "--short", "-q", "HEAD") or None

    def get_previous_branch(self, folder):
        repo = self.get_repo(folder)
        if repo in self.previous_branches:
            return self.previous_branches[repo]
        return run_git(folder, "rev-parse", "--abbrev-ref", "@{-1}") or None

    def change_branch(self, folder, branch):
        repo = self.get_repo(folder)
        self.previous_branches[repo] = self.get_branch(folder)
        self.branches[repo] = branch


def find_command_blocks(command: str, state: ShellState, full_command: str):
    """Yield (message, folder) for each block. With None as the folder, the off switch doesn't count."""
    outer_folders = []
    for words in split_commands(command):
        if words == ["("]:
            outer_folders.append(state.folder)
        elif words == [")"] and outer_folders:
            state.folder = outer_folders.pop()
        name, args = os.path.basename(words[0]) if words else "", words[1:]
        if name == "cd":
            paths = [arg for arg in args if arg == "-" or not arg.startswith("-")]
            path = paths[0] if paths else "~"
            state.folder = None if path == "-" else resolve_path(state.folder, path)
        elif name == "git":
            yield from find_git_blocks(args, state)
        elif name == "gh":
            if split_options(args, GH_VALUE_OPTIONS)[1][:2] == ["pr", "checkout"]:
                state.change_branch(state.folder, None)
            message = resolve_gh_message(args, state.folder, full_command)
            if message:
                yield message, state.folder
        elif name in ("bash", "sh", "zsh"):
            flags = [i for i, arg in enumerate(args) if re.match(r"-[a-z]*c$", arg)]
            if flags and len(args) > flags[0] + 1:
                yield from find_command_blocks(args[flags[0] + 1], state.copy(), full_command)


def find_git_blocks(args: list, state: ShellState):
    folder = state.folder
    index = 0
    while index < len(args) and args[index].startswith("-"):
        value = args[index + 1] if index + 1 < len(args) else ""
        if args[index] == "-C":
            folder = resolve_path(folder, value)
        if args[index] == "-c" and value.lower().split("=")[0] == OFF_SWITCH.lower():
            yield build_block_message(OFF_SWITCH_CHANGE), None
        index += 2 if args[index] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
    if index >= len(args):
        return
    subcommand, args = args[index], args[index + 1:]
    if subcommand == "push":
        message = resolve_push_message(args, folder, state)
        if message:
            yield message, folder
    elif subcommand in ("checkout", "switch"):
        track_branch_change(subcommand, args, folder, state)
    elif subcommand == "config" and is_off_switch_change(args):
        yield build_block_message(OFF_SWITCH_CHANGE), None


def split_options(args: list, value_options: set) -> tuple:
    """The options as (name, value) pairs, and the plain words."""
    options, positionals = [], []
    rest = iter(args)
    for arg in rest:
        if arg == "-" or not arg.startswith("-"):
            positionals.append(arg)
        elif arg[:2] in value_options and len(arg) > 2:
            value = arg[2:]
            options.append((arg[:2], value[1:] if value.startswith("=") else value))
        else:
            name, has_value, value = arg.partition("=")
            if not has_value and name in value_options:
                value = next(rest, "")
            options.append((name, value))
    return options, positionals


def is_off_switch_change(args: list) -> bool:
    options, positionals = split_options(args, {"--type", "-f", "--file", "--blob", "--default", "--comment"})
    names = {name for name, _ in options}
    if OFF_SWITCH.lower() not in [word.lower() for word in positionals]:
        return False
    if names & {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "--list", "-l"} or positionals[0] == "get":
        return False
    return len(positionals) > 1 or bool(names & {"--unset", "--unset-all"})


def track_branch_change(subcommand: str, args: list, folder, state: ShellState) -> None:
    # --create=x is the same as --create x.
    joined = r"--(create|force-create|orphan)="
    args = [part for arg in args for part in (arg.split("=", 1) if re.match(joined, arg) else [arg])]
    create_flags = r"-\w*[bB]$|--orphan$" if subcommand == "checkout" else r"-\w*[cC]$|--(create|force-create|orphan)$"
    for flag, branch in zip(args, args[1:]):
        if re.match(create_flags, flag):
            state.change_branch(folder, branch)
            return
    names = [arg for arg in args if arg == "-" or not arg.startswith("-")]
    # With -- or several names it's restoring files, and HEAD stays where we are.
    if "--" in args or len(names) != 1 or names[0] == "HEAD":
        return
    branch = names[0]
    if branch == "-":
        state.change_branch(folder, state.get_previous_branch(folder))
        return
    if any(re.match(r"-\w*t$|--track", arg) for arg in args):
        state.change_branch(folder, re.sub(r"^(refs/)?(remotes/)?[^/]+/", "", branch))
        return
    refs = ("refs/heads/" + branch, "refs/remotes/*/" + branch)
    if branch in PROTECTED_BRANCHES or run_git(folder, "for-each-ref", *refs):
        state.change_branch(folder, branch)
        return
    path = resolve_path(folder, branch)
    if path is None or not os.path.exists(path):
        state.change_branch(folder, None)


def resolve_push_message(args: list, folder, state: ShellState):
    options, positionals = split_options(args, {"-o", "--push-option", "--repo", "--receive-pack", "--exec"})
    names = {name for name, _ in options}
    refs = positionals[1:]
    if names & {"--dry-run", "-n", "--help", "-h"} or (names & {"--tags", "--delete", "-d"} and not refs):
        return None
    if names & {"--all", "--branches", "--mirror"} or any("*" in ref or ref in (":", "+:") for ref in refs):
        return build_block_message("pushing several branches at once")

    known_defaults = run_git(folder, "for-each-ref", "--format=%(symref:lstrip=3)", "refs/remotes/*/HEAD")
    protected = PROTECTED_BRANCHES | set((known_defaults or "").split())
    targets = []
    for ref in refs:
        target = re.sub(r"^(refs/)?heads/", "", ref.lstrip("+").split(":")[-1])
        targets.append(state.get_branch(folder) if target in ("HEAD", "@") else target)
    if not refs:
        branch = state.get_branch(folder)
        targets.append(branch)
        if branch:
            upstream = run_git(folder, "rev-parse", "--abbrev-ref", branch + "@{push}")
            if upstream:
                targets.append(upstream.split("/", 1)[-1])
    for target in targets:
        if target in protected:
            return build_block_message("pushing to {}".format(target))
    if any(target is None or "$" in target or "`" in target for target in targets):
        return UNCLEAR_BRANCH_MESSAGE
    return None


def resolve_gh_message(args: list, folder, full_command: str):
    options, positionals = split_options(args, GH_VALUE_OPTIONS)
    names = {name for name, _ in options}
    group, action = (positionals + ["", ""])[:2]
    if group == "api":
        return resolve_gh_api_message(args[args.index("api") + 1 :], folder, full_command)
    if group != "pr" or names & {"--help", "-h"}:
        return None
    if action == "merge" and "--disable-auto" not in names:
        return build_block_message(MERGE)
    if action == "ready":
        return build_block_message(DRAFT_CHANGE)
    if action == "review":
        return build_block_message(REVIEW)
    return None


def read_file(folder, path: str):
    full_path = resolve_path(folder, path)
    if full_path is None or path.startswith("/dev/") or not os.path.isfile(full_path):
        return None
    with open(full_path, errors="replace") as file:
        return file.read()


def has_review_event(text: str) -> bool:
    events = r"\b({})\b".format(REVIEW_EVENTS)
    if re.search(r"""event[\\"']*\s*[=:]\s*[\\"']*""" + events, text):
        return True
    # The event can also be a GraphQL variable, with its value somewhere else.
    return bool(re.search(r"\bevent\s*:\s*\$", text) and re.search(events, text))


def read_body(fields: list, input_files: list, folder, full_command: str, inline_body: str) -> tuple:
    """Everything this could send, and whether some of it couldn't be read."""
    # The command as typed, so a heredoc or a piped echo counts too.
    text = full_command
    has_unreadable_part = False
    sources = [("", "@" + path) for path in input_files]
    sources += [(key, value) for key, _, value in fields if key in ("query", "event")]
    for key, value in sources:
        content = read_file(folder, value[1:]) if value.startswith("@") else None
        if content is not None:
            text += "\n{}={}".format(key, content)
        elif key == "event" and value.startswith(("$", "`")):
            # Nothing else in the command can tell us what the variable holds.
            has_unreadable_part = True
        elif value.startswith(("@", "$", "`")) and not re.search(inline_body, full_command):
            has_unreadable_part = True
    return text, has_unreadable_part


def resolve_gh_api_message(args: list, folder, full_command: str):
    options, positionals = split_options(args, GH_API_VALUE_OPTIONS)
    fields = [value.partition("=") for name, value in options if name in ("-f", "--raw-field", "-F", "--field")]
    input_files = [value for name, value in options if name == "--input"]
    methods = [value.upper() for name, value in options if name in ("-X", "--method")]
    method = methods[-1] if methods else "POST" if fields or input_files else "GET"
    endpoint_path = (positionals + [""])[0].split("?")[0].rstrip("/")

    if re.search(r"pulls/[^/]+/merge$", endpoint_path):
        return build_block_message(MERGE) if method == "PUT" else None
    if method != "POST":
        return None
    if re.search(r"pulls/[^/]+/reviews/[^/]+/events$", endpoint_path):
        return build_block_message(REVIEW)

    if endpoint_path.endswith("graphql"):
        inline_body = r"\b(query|mutation)\b(\s+\w+)?\s*[({]"
        text, has_unreadable_part = read_body(fields, input_files, folder, full_command, inline_body)
        for mutation, action in BLOCKED_MUTATIONS.items():
            if re.search(r"\b{}\b".format(mutation), text):
                return build_block_message(action)
        is_review = re.search(r"\baddPullRequestReview\b", text) and has_review_event(text)
    elif re.search(r"pulls/[^/]+/reviews$", endpoint_path):
        inline_body = r"""\{\s*(\\?["}]|\w+\s*:)"""
        text, has_unreadable_part = read_body(fields, input_files, folder, full_command, inline_body)
        is_review = has_review_event(text)
    else:
        return None
    if is_review:
        return build_block_message(REVIEW)
    return UNREADABLE_BODY_MESSAGE if has_unreadable_part else None


def find_bash_blocks(full_command: str, folder):
    lowered = full_command.lower()
    if any(word in lowered for word in ("push", "gh", OFF_SWITCH.lower())):
        yield from find_command_blocks(full_command, ShellState(folder), full_command)


def find_linear_blocks(tool: str, tool_input: dict, folder):
    action = tool.rsplit("__", 1)[-1]
    if action in BLOCKED_LINEAR_TOOLS:
        yield build_block_message(BLOCKED_LINEAR_TOOLS[action]), folder
    elif action == "UpdatePullRequest" and tool_input.get("statusAction") in ("convertToDraft", "markReadyForReview"):
        yield build_block_message(DRAFT_CHANGE), folder


def main() -> None:
    payload = json.load(sys.stdin)
    tool, tool_input, folder = payload["tool_name"], payload["tool_input"], payload.get("cwd")
    if "command" in tool_input and not tool.startswith("mcp__"):
        blocks = find_bash_blocks(tool_input["command"], folder)
    else:
        blocks = find_linear_blocks(tool, tool_input, folder)
    for message, action_folder in blocks:
        if not has_blocks_turned_off(action_folder):
            decision = {"permissionDecision": "deny", "permissionDecisionReason": message}
            print(json.dumps({"hookSpecificOutput": dict(decision, hookEventName="PreToolUse")}))
            return


if __name__ == "__main__":
    main()
