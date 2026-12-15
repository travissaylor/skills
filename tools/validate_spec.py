#!/usr/bin/env python3
"""Validate every skill against the Agent Skills specification.

Claude Code, Codex, and Antigravity all load the open Agent Skills format
(https://agentskills.io/specification). This script runs the specification's
own reference library, skills-ref, over each skill. It reads the frontmatter
with a strict YAML parser, which the hand-written parser in the linter is not.

    python3 tools/validate_spec.py [--require] [ROOT]

skills-ref is the one third-party package in this repo's checks, so it is kept
out of the linter and the pre-commit hook. Without it this script prints a skip
notice and exits 0. With --require, as in CI, a missing library is a failure.
Install it with: python3 -m pip install skills-ref

Exit 0 when every skill is valid, 1 when one is not, 2 on bad usage or a
missing library under --require.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from skill_lint import core  # noqa: E402

# Frontmatter keys outside the specification that this repo allows, with the
# agent that reads each one. The other agents ignore a key they do not know, so
# an extension key is safe as long as the skill still works without it. The
# linter's SK303 check holds disable-model-invocation to its Codex counterpart.
EXTENSION_KEYS = {
    "disable-model-invocation": "Claude Code",
    "argument-hint": "Claude Code",
}


def validate_skill(skill_dir: Path, parse_frontmatter, validate_metadata) -> list:
    """Specification errors for one skill, with the allowed extension keys set aside."""
    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    metadata, _ = parse_frontmatter(text)
    standard = {key: value for key, value in metadata.items() if key not in EXTENSION_KEYS}
    return list(validate_metadata(standard, skill_dir))


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        prog="validate_spec.py",
        description="Validate every skill against the Agent Skills specification.",
    )
    parser.add_argument("path", nargs="?", default=None, metavar="ROOT", help="Repo root. Defaults to this repo.")
    parser.add_argument("--require", action="store_true", help="Fail when skills-ref is not installed.")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code in (0, None) else 2

    try:
        from skills_ref.errors import ParseError
        from skills_ref.parser import parse_frontmatter
        from skills_ref.validator import validate_metadata
    except ImportError:
        if args.require:
            print("error: skills-ref is not installed. Run: python3 -m pip install skills-ref", file=sys.stderr)
            return 2
        print("skills-ref is not installed, skipping the Agent Skills specification check")
        return 0

    root = Path(args.path).resolve() if args.path else TOOLS.parent
    skills = core.discover_skills(root)
    if not skills:
        print(f"error: no skills found under {root}", file=sys.stderr)
        return 2

    invalid = 0
    for skill in skills:
        try:
            errors = validate_skill(skill.dir, parse_frontmatter, validate_metadata)
        except ParseError as exc:
            errors = [str(exc)]
        if errors:
            invalid += 1
            print(f"FAIL {skill.name}")
            for error in errors:
                print(f"  {error}")
    print(f"{len(skills) - invalid} of {len(skills)} skills are valid against the Agent Skills specification")
    return 1 if invalid else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
