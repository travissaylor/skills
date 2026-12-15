"""Portability checks: SK301 to SK307.

A skill in this repo is installed into Claude Code, Codex, and Antigravity from
one directory, so every agent reads the same SKILL.md. These checks catch text
that only one of them understands: syntax another agent reads as literal text,
a tool that exists in one harness, frontmatter a stricter loader rejects, and a
body a smaller loader truncates.

The rules come from each agent's published skill loader behavior and from the
Agent Skills specification. Nothing here runs an agent.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import core
from .core import Finding

# The three agents every skill must work in, with the words that name each one
# in prose. A line that names the agent is talking about that agent on purpose.
AGENTS = {
    "Claude Code": re.compile(r"\bClaude\b"),
    "Codex": re.compile(r"\bCodex\b"),
    "Antigravity": re.compile(r"\bAntigravity\b|\bagy\b"),
}
_ANY_AGENT_RE = re.compile(r"\bClaude\b|\bCodex\b|\bAntigravity\b|\bagy\b")

# Antigravity keeps the top 24,000 bytes of a preloaded skill body and drops the
# rest. It is the smallest hard limit among the three loaders.
BODY_BYTES_MAX = 24000
COMPATIBILITY_MAX = 500

# --- SK301: syntax only Claude Code expands -----------------------------------

_INJECTION_RE = re.compile(r"(?<![\w`])!`[^`\n]+`")
_INJECTION_FENCE_RE = re.compile(r"^[ \t]*(?:`{3,}|~{3,})!")
_ARGUMENTS_RE = re.compile(r"\$ARGUMENTS\b|\$\{ARGUMENTS\}")
_CLAUDE_VAR_RE = re.compile(r"\$\{?CLAUDE_[A-Z_]+\}?")

# --- SK302: one agent's tool, parameter, or model tier ------------------------
#
# (agent, pattern, what the reader sees). Matching runs on text with fenced
# blocks and blockquotes blanked out, inline code kept, because tool names sit
# in code spans.

_AGENT_TOKENS = (
    ("Claude Code", re.compile(r"\b(?:Agent|Task|Skill) tool\b"), "tool"),
    ("Claude Code", re.compile(r"\bsubagent_type\b"), "parameter"),
    ("Claude Code", re.compile(r"\brun_in_background\b"), "parameter"),
    ("Claude Code", re.compile(r"\b(?:AskUserQuestion|TodoWrite|ExitPlanMode)\b"), "tool"),
    ("Claude Code", re.compile(r"`(?:Monitor|Artifact)`"), "tool"),
    ("Claude Code", re.compile(r"\b(?:sonnet|opus|haiku)\b", re.IGNORECASE), "model tier"),
    ("Codex", re.compile(r"\bspawn_agent\b"), "tool"),
    ("Codex", re.compile(r"\ballow_implicit_invocation\b"), "setting"),
    ("Antigravity", re.compile(r"\b(?:invoke_subagent|define_subagent)\b"), "tool"),
    ("Antigravity", re.compile(r"\bdisable-slash-command\b"), "setting"),
)

# Claude Code reads CLAUDE.md and nothing else. Codex and Antigravity read
# AGENTS.md. A line that names only one of the two leaves an agent out.
_CLAUDE_MD_RE = re.compile(r"\bCLAUDE\.md\b")
_AGENTS_MD_RE = re.compile(r"\bAGENTS\.md\b")

# --- SK303: invocation policy -------------------------------------------------

OPENAI_YAML = "agents/openai.yaml"
_IMPLICIT_RE = re.compile(
    r"^[ \t]*allow_implicit_invocation:[ \t]*(true|false)[ \t]*(?:#.*)?$", re.MULTILINE
)

# --- SK304: frontmatter a strict YAML parser reads differently -----------------

_FM_LINE_RE = re.compile(r"^([A-Za-z0-9_-]+):[ \t]*(.*?)[ \t]*$")
# A plain scalar may not start with any of these indicator characters.
_YAML_LEADING_INDICATORS = "!&*|>%@`{[#,"

_SKIP_PORTABILITY_RE = re.compile(r"<!--\s*lint-skip-file:\s*([^>]*?)\s*-->")
_PORTABILITY_CODES = {"SK301", "SK302", "all"}


def run(skills: list, root: Path) -> list:
    """Every portability finding for the discovered skills."""
    root = Path(root).resolve()
    names = {skill.name for skill in skills}
    findings: list = []
    for skill in skills:
        path = _rel(skill.skill_md, root)
        findings.extend(_agent_syntax_checks(skill, path))
        findings.extend(_agent_token_checks(skill, root, names))
        findings.extend(_invocation_policy_checks(skill, path))
        findings.extend(_strict_yaml_checks(skill, path))
        findings.extend(_size_checks(skill, path))
        findings.extend(_compatibility_checks(skill, path))
    findings.sort(key=lambda f: (f.path, f.line, f.code, f.message))
    return findings


def _rel(path: Path, root: Path) -> str:
    try:
        return Path(path).resolve().relative_to(root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _quote(value: str, limit: int = 60) -> str:
    flat = " ".join(str(value).split())
    if len(flat) > limit:
        flat = flat[: limit - 3] + "..."
    return flat


# --- SK301 --------------------------------------------------------------------


def _agent_syntax_checks(skill, path: str) -> list:
    """Syntax Claude Code expands before the model reads the skill.

    Codex and Antigravity hand the same characters to the model untouched, so
    the skill silently loses a step there.
    """
    out: list = []
    raw_lines = skill.text.split("\n")
    masked_lines = core.mask_blockquotes(core.mask_fenced(skill.text)).split("\n")
    for idx, (raw, masked) in enumerate(zip(raw_lines, masked_lines), start=1):
        if idx <= skill.body_offset:
            continue
        if _INJECTION_FENCE_RE.match(raw):
            out.append(_syntax_finding(path, idx, "a shell injection block"))
            continue
        for regex, label in (
            (_INJECTION_RE, "a shell injection"),
            (_ARGUMENTS_RE, "an argument substitution"),
            (_CLAUDE_VAR_RE, "a Claude Code variable"),
        ):
            match = regex.search(masked)
            if match:
                out.append(_syntax_finding(path, idx, f"{label} {_quote(match.group(0), 40)}"))
    return out


def _syntax_finding(path: str, line: int, what: str) -> Finding:
    return Finding(
        "SK301",
        "error",
        path,
        line,
        f"{what} is expanded by Claude Code only, other agents read it as literal text",
    )


# --- SK302 --------------------------------------------------------------------


def _agent_token_checks(skill, root: Path, names: set) -> list:
    out: list = []
    targets = [skill.skill_md] + [p for p in skill.bundled if p.suffix == ".md"]
    invocation_res = _invocation_patterns(names)
    for target in targets:
        try:
            text = skill.text if target == skill.skill_md else target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        path = _rel(target, root)
        masked = core.mask_urls(core.mask_blockquotes(core.mask_fenced(text)))
        for idx, line in enumerate(masked.split("\n"), start=1):
            if not line.strip():
                continue
            out.extend(_tokens_in_line(path, idx, line, invocation_res))
    return out


def _invocation_patterns(names: set) -> tuple:
    """Regexes for /name and $name, the invocation syntax of single agents."""
    if not names:
        return None, None
    alternation = "|".join(sorted((re.escape(n) for n in names), key=len, reverse=True))
    slash = re.compile(r"(?<![\w/.~<>-])/(" + alternation + r")(?![\w/.-])")
    dollar = re.compile(r"(?<![\w$])\$(" + alternation + r")(?![\w-])")
    return slash, dollar


def _tokens_in_line(path: str, idx: int, line: str, invocation_res: tuple) -> list:
    out: list = []
    seen: set = set()

    def report(token: str, kind: str, agent: str) -> None:
        if token.lower() in seen:
            return
        seen.add(token.lower())
        out.append(
            Finding(
                "SK302",
                "error",
                path,
                idx,
                f"{agent} {kind} {_quote(token, 40)} on a line that does not name {agent}, "
                "say which agent it belongs to or describe the step for every agent",
            )
        )

    for agent, regex, kind in _AGENT_TOKENS:
        if AGENTS[agent].search(line):
            continue
        for match in regex.finditer(line):
            report(match.group(0).strip("`"), kind, agent)

    has_claude_md = _CLAUDE_MD_RE.search(line)
    has_agents_md = _AGENTS_MD_RE.search(line)
    if has_claude_md and not has_agents_md and not AGENTS["Claude Code"].search(line):
        report("CLAUDE.md", "instruction file", "Claude Code")
    if has_agents_md and not has_claude_md and not (
        AGENTS["Codex"].search(line) or AGENTS["Antigravity"].search(line)
    ):
        report("AGENTS.md", "instruction file", "Codex")

    slash, dollar = invocation_res
    if slash is not None and not _ANY_AGENT_RE.search(line):
        for match in slash.finditer(line):
            report(match.group(0), "invocation syntax", "Claude Code")
    if dollar is not None and not AGENTS["Codex"].search(line):
        for match in dollar.finditer(line):
            report(match.group(0), "invocation syntax", "Codex")
    return out


# --- SK303 --------------------------------------------------------------------


def _invocation_policy_checks(skill, path: str) -> list:
    """Manual-only must be declared for every agent that has a switch for it.

    Claude Code reads disable-model-invocation from the frontmatter. Codex
    ignores that key and reads policy.allow_implicit_invocation from
    agents/openai.yaml. A skill that sets one and not the other is manual-only
    in one agent and fires on its own in the other.
    """
    flag = skill.frontmatter.get("disable-model-invocation")
    claude_manual = isinstance(flag, str) and flag.strip().lower() == "true"

    codex_manual = False
    policy_file = skill.dir / "agents" / "openai.yaml"
    if policy_file.is_file():
        try:
            match = _IMPLICIT_RE.search(policy_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            match = None
        codex_manual = bool(match) and match.group(1) == "false"

    if claude_manual == codex_manual:
        return []
    if claude_manual:
        line = skill.fm_lines.get("disable-model-invocation", 1)
        message = (
            "disable-model-invocation is true for Claude Code, but "
            f"{OPENAI_YAML} does not set allow_implicit_invocation: false, "
            "so Codex still invokes the skill on its own"
        )
    else:
        line = 1
        message = (
            f"{OPENAI_YAML} sets allow_implicit_invocation: false for Codex, but the "
            "frontmatter has no disable-model-invocation: true, "
            "so Claude Code still invokes the skill on its own"
        )
    return [Finding("SK303", "error", path, line, message)]


# --- SK304 --------------------------------------------------------------------


def _strict_yaml_checks(skill, path: str) -> list:
    """Frontmatter values a strict YAML parser rejects or reads differently.

    This linter parses "key: value" by hand and Claude Code falls back to a
    lenient reader. Codex and the Agent Skills reference validator use strict
    parsers. A skill that only the lenient ones accept never loads elsewhere.
    """
    if skill.fm_error:
        return []
    out: list = []
    lines = skill.text.split("\n")
    for idx in range(2, skill.body_offset):
        raw = lines[idx - 1]
        match = _FM_LINE_RE.match(raw)
        if not match:
            continue
        problem = _yaml_problem(match.group(2))
        if problem:
            out.append(
                Finding(
                    "SK304",
                    "error",
                    path,
                    idx,
                    f"frontmatter value of {match.group(1)} {problem}, "
                    "wrap the value in double quotes",
                )
            )
    return out


def _yaml_problem(value: str) -> str | None:
    """Why a strict parser would not read this value as the same plain string."""
    if not value:
        return None
    first = value[0]
    if first == '"':
        if len(value) < 2 or value[-1] != '"':
            return "opens a double quote that never closes"
        if re.search(r'(?<!\\)"', value[1:-1]):
            return "holds an unescaped double quote inside a double-quoted string"
        return None
    if first == "'":
        if len(value) < 2 or value[-1] != "'":
            return "opens a single quote that never closes"
        if "'" in value[1:-1].replace("''", ""):
            return "holds a lone single quote inside a single-quoted string"
        return None
    if first == "[" and value.endswith("]"):
        return None  # the inline list form this linter already parses
    if first in _YAML_LEADING_INDICATORS:
        return f"starts with the YAML indicator {first!r}"
    if value.startswith(("- ", "? ")):
        return f"starts with the YAML indicator {first!r}"
    if ": " in value or value.endswith(":"):
        return 'holds ": ", which strict YAML reads as a nested key'
    if " #" in value:
        return 'holds " #", which strict YAML reads as the start of a comment'
    return None


# --- SK305 --------------------------------------------------------------------


def _size_checks(skill, path: str) -> list:
    size = len(skill.body.encode("utf-8"))
    if size <= BODY_BYTES_MAX:
        return []
    return [
        Finding(
            "SK305",
            "error",
            path,
            skill.body_offset + 1,
            f"body is {size} bytes, over the {BODY_BYTES_MAX} byte preload limit in Antigravity, "
            "which drops everything past it. Move detail into a reference file",
        )
    ]


# --- SK306, SK307 -------------------------------------------------------------


def _compatibility_checks(skill, path: str) -> list:
    out: list = []
    value = skill.frontmatter.get("compatibility")
    line = skill.fm_lines.get("compatibility", 1)
    if value is not None:
        if not isinstance(value, str) or not value.strip():
            out.append(Finding("SK306", "error", path, line, "compatibility is empty or is not a string"))
        elif len(value) > COMPATIBILITY_MAX:
            out.append(
                Finding(
                    "SK306",
                    "error",
                    path,
                    line,
                    f"compatibility is {len(value)} characters, over the {COMPATIBILITY_MAX} limit "
                    "in the Agent Skills specification",
                )
            )

    skipped = set()
    for match in _SKIP_PORTABILITY_RE.finditer(skill.text):
        skipped |= {token.strip() for token in match.group(1).split(",")} & _PORTABILITY_CODES
    if skipped and not (isinstance(value, str) and _ANY_AGENT_RE.search(value)):
        out.append(
            Finding(
                "SK307",
                "error",
                path,
                line,
                "portability checks are switched off here, so the frontmatter must carry a "
                "compatibility line that names the one agent this skill is written for",
            )
        )
    return out
