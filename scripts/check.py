#!/usr/bin/env python3
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True

import build_plugin  # noqa: E402

ROOT = build_plugin.ROOT
PLUGIN_DIR = build_plugin.PLUGIN_DIR
PLUGIN_DIR_IN_REPO = PLUGIN_DIR.relative_to(ROOT).as_posix()
MANIFEST_PATH = PLUGIN_DIR_IN_REPO + "/.claude-plugin/plugin.json"
PLUGIN_ID = "personal-workflows@vexuas-plugins"
INSTALL_HINT = "claude is not installed, run: npm install -g @anthropic-ai/claude-code"
TIMEOUT_SECONDS = 60


class CheckFailed(Exception):
    pass


class CheckSkipped(Exception):
    pass


def run_command(command: list, cwd: Path = ROOT, env: dict = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        command,
        cwd=str(cwd),
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
    )


def build_isolated_env(config_dir: str) -> dict:
    # An inherited API key would make a paid call, and an outer Claude session would interfere.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE"))}
    env["CLAUDE_CONFIG_DIR"] = config_dir
    return env


def run_claude(args: list, cwd: Path, env: dict) -> subprocess.CompletedProcess:
    result = run_command(["claude"] + args, cwd, env)
    if result.returncode != 0:
        raise CheckFailed("claude {} failed:\n{}{}".format(" ".join(args), result.stdout, result.stderr))
    return result


def check_validate() -> str:
    if not shutil.which("claude"):
        raise CheckFailed(INSTALL_HINT)
    with tempfile.TemporaryDirectory() as config_dir:
        env = build_isolated_env(config_dir)
        for target in (".", PLUGIN_DIR_IN_REPO):
            run_claude(["plugin", "validate", target], ROOT, env)
    return "marketplace and plugin are valid"


def parse_value(same_line: str, next_lines: list) -> str:
    """Read one frontmatter value, or return None if YAML could read it differently."""
    continued = [line.strip() for line in next_lines if line.strip()]
    if re.match(r"^[>|][-+]?$", same_line):
        return " ".join(continued)
    value = " ".join(([same_line] if same_line else []) + continued)
    if value.startswith('"'):
        quoted = re.match(r'^"((?:[^"\\]|\\["\\/ntr])*)"$', value)
        return re.sub(r'\\(["\\/])', r"\1", quoted.group(1)) if quoted else None
    if value.startswith("'"):
        quoted = re.match(r"^'((?:[^']|'')*)'$", value)
        return quoted.group(1).replace("''", "'") if quoted else None
    if re.search(r":(\s|$)|\s#", value) or re.match(r"[-?](\s|$)|[\[\]{}&*!%@`#,|>]", value):
        return None
    if value.lower() in ("~", "null"):
        return None
    return value


def parse_frontmatter(text: str) -> dict:
    lines = text.split("\n")
    if lines[0].rstrip() != "---" or "---" not in [line.rstrip() for line in lines[1:]]:
        raise CheckFailed("no frontmatter")
    end = [line.rstrip() for line in lines].index("---", 1)
    fields = {}
    key = None
    for line in lines[1:end]:
        match = re.match(r"^([A-Za-z0-9_-]+):(?:\s+(.*))?$", line.rstrip())
        if match:
            key = match.group(1)
            fields[key] = [(match.group(2) or "").strip()]
        elif key and (not line.strip() or line[0] in " \t-"):
            fields[key].append(line)
        elif line.strip() and not line.startswith("#"):
            raise CheckFailed("unparseable frontmatter line: " + line)
    parsed = {}
    for name in ("name", "description"):
        if name not in fields:
            raise CheckFailed(name + " is missing")
        parsed[name] = parse_value(fields[name][0], fields[name][1:])
        if parsed[name] is None:
            raise CheckFailed(name + " is unparseable, try quoting it")
        if not parsed[name].strip():
            raise CheckFailed(name + " is empty")
    return parsed


def read_skills_and_agents() -> tuple:
    names = {"skills": set(), "agents": set()}
    problems = []
    for folder in sorted(p for p in (PLUGIN_DIR / "skills").iterdir() if p.is_dir()):
        # macOS opens skill.md as SKILL.md, Linux does not.
        if "SKILL.md" not in os.listdir(folder):
            problems.append(folder.relative_to(ROOT).as_posix() + ": SKILL.md is missing")
    for kind, pattern in (("skills", "skills/*/SKILL.md"), ("agents", "agents/*.md")):
        for path in sorted(PLUGIN_DIR.glob(pattern)):
            relative_path = path.relative_to(ROOT).as_posix()
            try:
                fields = parse_frontmatter(path.read_text(encoding="utf-8"))
            except CheckFailed as error:
                problems.append("{}: {}".format(relative_path, error))
                continue
            names[kind].add(fields["name"])
            # claude.ai rejects the upload, and claude plugin validate does not notice.
            if "<" in fields["description"] or ">" in fields["description"]:
                problems.append(relative_path + ": description contains < or >")
    return names["skills"], names["agents"], problems


def check_descriptions() -> str:
    skills, agents, problems = read_skills_and_agents()
    if problems:
        raise CheckFailed("\n".join(problems))
    return "{} skills and {} agents have a clean name and description".format(len(skills), len(agents))


def check_one_version() -> str:
    version = json.loads((ROOT / MANIFEST_PATH).read_text()).get("version")
    if not version:
        raise CheckFailed("plugin.json has no version")
    catalog = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    if any("version" in entry for entry in catalog["plugins"]):
        raise CheckFailed("marketplace.json has a plugin version, it belongs only in plugin.json")
    return "version {} is set in plugin.json only".format(version)


def run_git(*args: str) -> str:
    result = run_command(["git"] + list(args))
    if result.returncode != 0:
        raise CheckFailed("git {} failed: {}".format(args[0], result.stderr.strip()))
    return result.stdout.strip()


def is_commit(ref: str) -> bool:
    return run_command(["git", "rev-parse", "--verify", "--quiet", ref + "^{commit}"]).returncode == 0


def check_version_bump() -> str:
    if not is_commit("HEAD"):
        raise CheckSkipped("there is no commit yet")
    base = os.environ.get("CHECK_BASE") or "origin/main"
    if set(base) == {"0"}:
        raise CheckSkipped("the base is all zeros")
    if not is_commit(base):
        raise CheckSkipped("base {} is not in the local history".format(base))
    merge_base = run_command(["git", "merge-base", base, "HEAD"]).stdout.strip()
    if not merge_base:
        raise CheckSkipped("no shared history with " + base)
    if run_command(["git", "cat-file", "-e", merge_base + ":" + MANIFEST_PATH]).returncode != 0:
        return "the plugin is new compared with " + base
    changed = run_git("diff", "--name-only", merge_base, "--", PLUGIN_DIR_IN_REPO)
    changed += run_git("ls-files", "--others", "--exclude-standard", "--", PLUGIN_DIR_IN_REPO)
    if not changed:
        return "no plugin changes since " + base
    old = json.loads(run_git("show", merge_base + ":" + MANIFEST_PATH)).get("version")
    new = json.loads((ROOT / MANIFEST_PATH).read_text()).get("version")
    if [int(part) for part in new.split(".")] <= [int(part) for part in old.split(".")]:
        raise CheckFailed("plugin files changed, so version {} must be higher than {}".format(new, old))
    return "version went from {} to {}".format(old, new)


def read_tree(folder: Path) -> dict:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if build_plugin.is_shipped(path, folder)
    }


def check_build() -> str:
    with tempfile.TemporaryDirectory() as temp:
        archive = build_plugin.build_plugin(Path(temp) / "plugin.zip")
        unzipped = Path(temp) / "unzipped"
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(unzipped)
        built, source = read_tree(unzipped), read_tree(PLUGIN_DIR)
    different = sorted(name for name in set(built) | set(source) if built.get(name) != source.get(name))
    if different:
        raise CheckFailed("build differs from the plugin folder: " + ", ".join(different))
    return "{} files match the plugin folder".format(len(source))


def check_tests() -> str:
    result = run_command([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"])
    if result.returncode != 0:
        raise CheckFailed(result.stderr.strip())
    return "the tests pass"


def find_init_message(output: str) -> dict:
    for line in output.splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if message.get("type") == "system" and message.get("subtype") == "init":
            return message
    raise CheckFailed("claude printed no init message")


def check_install() -> str:
    if not shutil.which("claude"):
        raise CheckFailed(INSTALL_HINT)
    skills, agents, _ = read_skills_and_agents()
    with tempfile.TemporaryDirectory() as config_dir, tempfile.TemporaryDirectory() as work_dir:
        env = build_isolated_env(config_dir)
        run_claude(["plugin", "marketplace", "add", str(ROOT)], Path(work_dir), env)
        run_claude(["plugin", "install", PLUGIN_ID], Path(work_dir), env)
        # Exits 1 when signed out, after it has already listed what it loaded.
        session = run_command(
            ["claude", "-p", "hi", "--output-format", "stream-json", "--verbose"], Path(work_dir), env
        )
    init = find_init_message(session.stdout)
    problems = []
    for kind, expected in (("skills", skills), ("agents", agents)):
        loaded = {n.split(":", 1)[1] for n in init.get(kind, []) if n.startswith("personal-workflows:")}
        if loaded != expected:
            problems.append(
                "{}: missing {}, unexpected {}".format(kind, sorted(expected - loaded), sorted(loaded - expected))
            )
    if problems:
        raise CheckFailed("\n".join(problems))
    return "installed with {} skills and {} agents".format(len(skills), len(agents))


CHECKS = (
    ("validate", check_validate),
    ("descriptions", check_descriptions),
    ("one version", check_one_version),
    ("version bump", check_version_bump),
    ("build", check_build),
    ("tests", check_tests),
    ("install", check_install),
)


def main() -> int:
    failed = False
    for name, check in CHECKS:
        try:
            status, message = "PASS", check()
        except CheckSkipped as skip:
            status, message = "SKIP", str(skip)
        except Exception as error:
            status, message = "FAIL", str(error)
            failed = True
        print("{} {}: {}".format(status, name, message), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
