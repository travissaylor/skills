#!/usr/bin/env python3
"""Ask each agent's own CLI whether it loads the skills in this repo.

The linter reasons about what the agents accept. This script asks them. It
copies every skill into a throwaway project, in the directory each agent scans,
and runs the agent's own loader over it. No model is called and no login is
needed, so it runs in CI.

    python3 tools/check_agents.py [--require claude,codex] [ROOT]

Claude Code   claude plugin validate <project>/.claude --strict
Codex         codex debug prompt-input, which prints the skill list the model
              would see. Every skill must be in it, except a manual-only skill,
              which must be left out.
Antigravity   not checked. Its CLI lists skills only through a model call.

An agent whose CLI is not on PATH is skipped, unless --require names it, in
which case a missing CLI is a failure. Exit 0 when every check that ran passed,
1 when one failed, 2 on bad usage.

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from skill_lint import core  # noqa: E402

CHECKABLE = ("claude", "codex")
TIMEOUT = 180

_ROOT_RE = re.compile(r"^- `(r\d+)` = `(.+)`$", re.MULTILINE)
_ENTRY_RE = re.compile(r"^- ([a-z0-9][a-z0-9-]*): .*?\(file: (.+)/SKILL\.md\)$", re.MULTILINE)


def is_manual_only(skill) -> bool:
    flag = skill.frontmatter.get("disable-model-invocation")
    return isinstance(flag, str) and flag.strip().lower() == "true"


def build_project(skills, project: Path) -> None:
    """Copy every skill into the two directories the agents scan in a project."""
    for target in (".claude/skills", ".agents/skills"):
        for skill in skills:
            shutil.copytree(
                skill.dir,
                project / target / skill.name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
    # Codex walks up to the repository root, so give the project one of its own.
    subprocess.run(["git", "init", "-q", str(project)], check=False, capture_output=True)


def run(cmd: list, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=TIMEOUT,
        stdin=subprocess.DEVNULL,
    )


def check_claude(exe: str, skills, project: Path) -> list:
    result = run([exe, "plugin", "validate", str(project / ".claude"), "--strict"], project)
    if result.returncode == 0:
        print(f"PASS claude: its validator accepts all {len(skills)} skills")
        return []
    tail = (result.stdout + result.stderr).strip().splitlines()[-12:]
    return ["claude plugin validate --strict failed:"] + ["  " + line for line in tail]


def _texts(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _texts(value)
    elif isinstance(node, list):
        for value in node:
            yield from _texts(value)


def _norm(path: str) -> str:
    return path.replace("\\", "/").rstrip("/").lower()


def codex_listed(prompt_json: str, skills_dir: Path) -> set:
    """Names of the skills Codex lists from skills_dir in its model-visible prompt."""
    prompt = "\n".join(_texts(json.loads(prompt_json)))
    roots = {alias: path for alias, path in _ROOT_RE.findall(prompt)}
    # The same directory can be spelled two ways, such as /tmp and /private/tmp.
    wanted = {_norm(str(skills_dir)), _norm(str(skills_dir.resolve()))}
    listed = set()
    for name, location in _ENTRY_RE.findall(prompt):
        head, _, rest = location.partition("/")
        if head in roots:
            location = roots[head] + ("/" + rest if rest else "")
        parent = _norm(location).rsplit("/", 1)[0]
        if parent in wanted:
            listed.add(name)
    return listed


def check_codex(exe: str, skills, project: Path) -> list:
    result = run([exe, "debug", "prompt-input", "hi"], project)
    if result.returncode != 0:
        tail = result.stderr.strip().splitlines()[-6:]
        return ["codex debug prompt-input failed:"] + ["  " + line for line in tail]
    try:
        listed = codex_listed(result.stdout, project / ".agents" / "skills")
    except (ValueError, TypeError) as exc:
        return [f"codex debug prompt-input printed something this script cannot read: {exc}"]

    problems = []
    for skill in skills:
        if is_manual_only(skill):
            if skill.name in listed:
                problems.append(
                    f"codex offers {skill.name} to the model, but the skill is manual-only. "
                    "Check agents/openai.yaml"
                )
        elif skill.name not in listed:
            problems.append(f"codex does not list {skill.name}, so it did not load the skill")
    if not problems:
        manual = sum(1 for skill in skills if is_manual_only(skill))
        print(
            f"PASS codex: offers {len(skills) - manual} skills to the model "
            f"and keeps {manual} manual-only skills out of its list"
        )
    return problems


CHECKS = {"claude": check_claude, "codex": check_codex}


def find_cli(name: str) -> str | None:
    """Resolve the CLI to a path subprocess can start, including .cmd shims on Windows."""
    return shutil.which(name)


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        prog="check_agents.py",
        description="Ask each installed agent CLI whether it loads this repo's skills.",
    )
    parser.add_argument("path", nargs="?", default=None, metavar="ROOT", help="Repo root. Defaults to this repo.")
    parser.add_argument(
        "--require",
        default="",
        metavar="AGENTS",
        help="Comma-separated agents whose CLI must be present: claude, codex.",
    )
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code in (0, None) else 2

    required = {token.strip() for token in args.require.split(",") if token.strip()}
    unknown = required - set(CHECKABLE)
    if unknown:
        print(f"error: --require names an agent this script cannot check: {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2

    root = Path(args.path).resolve() if args.path else TOOLS.parent
    skills = core.discover_skills(root)
    if not skills:
        print(f"error: no skills found under {root}", file=sys.stderr)
        return 2

    failed = False
    with tempfile.TemporaryDirectory(prefix="skills-agent-check-") as tmp:
        project = Path(tmp) / "project"
        project.mkdir()
        build_project(skills, project)
        for agent in CHECKABLE:
            exe = find_cli(agent)
            if exe is None:
                if agent in required:
                    print(f"FAIL {agent}: CLI not on PATH, and --require names it")
                    failed = True
                else:
                    print(f"SKIP {agent}: CLI not on PATH")
                continue
            try:
                problems = CHECKS[agent](exe, skills, project)
            except (OSError, subprocess.TimeoutExpired) as exc:
                problems = [f"could not run the {agent} CLI: {exc}"]
            if problems:
                failed = True
                print(f"FAIL {agent}:")
                for line in problems:
                    print("  " + line)
    print("SKIP antigravity: its CLI lists skills only through a model call")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
