#!/usr/bin/env python3
"""Acceptance suite for the skill linter.

Run from the repo root:

    python3 tools/test_skill_lint.py

Standard library only. Three groups of tests carry the weight:

1. Seeded-defect fixtures under tools/fixtures/cases. Each fixture directory is
   a miniature repo root holding one planted defect. Every test asserts both
   that the expected code fires and that no other code fires, because a check
   that reports on everything is as useless as one that reports on nothing.
2. False-positive fixtures. These cover the misfires that would get the linter
   switched off, so each one asserts silence.
3. The real repo corpus. The backlog is cleared, so these tests guard that it
   stays cleared and that the remaining known gaps stay anchored.
"""

from __future__ import annotations

import importlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
CASES = TOOLS / "fixtures" / "cases"
GAPS_FILE = TOOLS / "fixtures" / "known_gaps.json"
ENTRY = TOOLS / "lint_skills.py"

if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


# --- Recorded corpus state: the backlog is cleared ----------------------------
#
# Raw character counts, straight off disk. Every recorded occurrence has been
# fixed, so both maps are empty and every corpus assertion reads as a zero.
# That is the point. The counts are still computed from the files rather than
# from the maps, so a new em dash or semicolon in the repo fails the suite
# instead of quietly rebuilding the backlog. A file absent from a map is
# recorded as zero, and a map naming a file that is no longer scanned fails too.

EM_DASH_RAW: dict[str, int] = {}
SEMICOLON_RAW: dict[str, int] = {}

# What the linter itself reports, one finding per prose-view occurrence. The
# linter reads a masked view where a character inside a code span is blanked
# out, so its numbers can be lower than the raw ones. Both are zero today.
EM_DASH_LINTER = dict(EM_DASH_RAW)
SEMICOLON_LINTER = dict(SEMICOLON_RAW)
EM_DASH_PROSE_VIEW_TOTAL = 0
SEMICOLON_PROSE_VIEW_TOTAL = 0

EM_DASH = "—"
EN_DASH = "–"

# The multi-occurrence fixture that the count-map baseline is tested against.
# Four em dashes and two semicolons in one file, so both keys start above one.
COUNTED_CASE = "baseline_counts"
COUNTED_MD = "counted-skill/SKILL.md"
COUNTED_EM_DASH_LINES = (8, 9, 10, 11)
COUNTED_SEMICOLON_LINES = (13, 14)
EM_DASH_KEY = "SK201\t%s\tem dash, use a period or a comma" % COUNTED_MD
SEMICOLON_KEY = "SK203\t%s\tsemicolon, use a period instead" % COUNTED_MD
NEW_EM_DASH_LINE = "The cleanup runs after %s the archive follows." % EM_DASH
BUG_LINE = "A new line with an em dash %s and a semicolon; plus TODO." % EM_DASH

# The skill that still disables model invocation. SK105 must stay silent on it,
# and the check must stay reachable, so the condition itself is asserted.
DISABLED_INVOCATION_PATH = "recall/SKILL.md"
DISABLED_INVOCATION_KEY = "disable-model-invocation: true"


# --- Module loading -----------------------------------------------------------


def load(name: str):
    """Import a linter module, turning a missing unit into a clear failure."""
    try:
        return importlib.import_module("skill_lint." + name)
    except ImportError as exc:
        raise AssertionError(
            "skill_lint.%s is missing or fails to import: %s" % (name, exc)
        ) from exc


def run_structure(skills, root, check_installed=False):
    structure = load("checks_structure")
    if check_installed:
        return list(structure.run(skills, root, check_installed=True))
    return list(structure.run(skills, root))


def lint_tree(root, check_installed=False):
    """Findings for one tree, matching what the CLI reports."""
    core = load("core")
    prose = load("checks_prose")
    portability = load("checks_portability")
    root = Path(root).resolve()
    skills = core.discover_skills(root)
    md_paths = core.repo_markdown(root)
    findings = run_structure(skills, root, check_installed=check_installed)
    findings += list(portability.run(skills, root))
    findings += list(prose.run(md_paths, root, {s.name for s in skills}))
    text_by_path = {
        path.resolve().relative_to(root).as_posix(): path.read_text(encoding="utf-8")
        for path in md_paths
    }
    return list(core.apply_suppressions(findings, text_by_path))


def codes_of(findings) -> set:
    return {f.code for f in findings}


def lines_of(findings, code, path=None) -> set:
    return {
        f.line
        for f in findings
        if f.code == code and (path is None or f.path == path)
    }


def cli(*args, cwd=None):
    """Run the linter entry point and return the completed process."""
    if not ENTRY.is_file():
        raise AssertionError("%s is missing, the CLI unit has not landed" % ENTRY)
    return subprocess.run(
        [sys.executable, str(ENTRY), *[str(a) for a in args]],
        cwd=str(cwd or REPO),
        capture_output=True,
        text=True,
    )


def parse_json_output(text: str):
    """Pull the finding list out of JSON-format CLI output."""
    start = text.find("[")
    end = text.rfind("]")
    if start < 0 or end < start:
        raise AssertionError("no JSON list in CLI output: %r" % text[:400])
    return json.loads(text[start : end + 1])


# --- Seeded-defect fixtures ---------------------------------------------------


class SeededDefectTest(unittest.TestCase):
    """One planted defect per fixture, asserted with no collateral findings.

    Line policy. Body-level codes get an exact line assertion. Frontmatter-level
    codes get a small set of acceptable lines, because a parse failure or a
    missing key has no single offending line. Whole-skill codes such as the word
    budget and the routing collision get no line assertion at all.
    """

    def check(self, case, code, lines=None, allowed_lines=None, check_installed=False):
        findings = lint_tree(CASES / case, check_installed=check_installed)
        self.assertEqual(
            codes_of(findings),
            {code},
            "%s: expected only %s, got %s"
            % (case, code, sorted(str(f) for f in findings)),
        )
        got = lines_of(findings, code)
        if lines is not None:
            self.assertEqual(got, set(lines), "%s: wrong lines for %s" % (case, code))
        elif allowed_lines is not None:
            self.assertTrue(
                got <= set(allowed_lines),
                "%s: %s reported lines %s, expected within %s"
                % (case, code, sorted(got), sorted(allowed_lines)),
            )
            self.assertTrue(got, "%s: %s reported no line at all" % (case, code))
        return findings

    def test_clean_skill_is_silent(self):
        findings = lint_tree(CASES / "clean")
        self.assertEqual(findings, [], "clean fixture must produce zero findings")

    def test_sk001_frontmatter_parse_failure(self):
        self.check("sk001", "SK001", allowed_lines={0, 1, 3})

    def test_sk002_name_not_kebab_case(self):
        self.check("sk002", "SK002", allowed_lines={0, 2})

    def test_sk003_name_does_not_match_directory(self):
        self.check("sk003", "SK003", allowed_lines={0, 2})

    def test_sk004_description_missing(self):
        self.check("sk004", "SK004", allowed_lines={0, 1, 2, 3})

    def test_sk005_description_too_short(self):
        self.check("sk005", "SK005", allowed_lines={0, 3})

    def test_sk006_link_to_missing_local_file(self):
        self.check("sk006", "SK006", lines={8})

    def test_sk007_backticked_path_does_not_resolve(self):
        self.check("sk007", "SK007", lines={8})

    def test_sk008_cross_skill_name_without_directory(self):
        # Line 9 names a sibling that does exist and must stay quiet.
        self.check("sk008", "SK008", lines={8})

    def test_sk009_banned_patterns(self):
        # One banned pattern per line: foreign personal path, hardcoded
        # /Users path, TODO, FIXME.
        self.check("sk009", "SK009", lines={8, 9, 10, 11})

    def test_sk011_tailnet_addresses(self):
        # SKILL.md: line 8 has an IP, line 9 a MagicDNS name, line 10 an IP that
        # ends a sentence, line 11 an IPv6 address, line 17 an IP in a fence.
        # Lines 12 to 14 hold lookalikes, ranges and shared addresses that must
        # stay quiet. The workflow file proves non-markdown files are scanned.
        findings = self.check("sk011", "SK011")
        skill = "sk011-skill/SKILL.md"
        workflow = ".github/workflows/deploy.yml"
        self.assertEqual(lines_of(findings, "SK011", skill), {8, 9, 10, 11, 17})
        self.assertEqual(lines_of(findings, "SK011", workflow), {7})
        for f in findings:
            self.assertNotIn("100.", f.message, "SK011 must not echo the address")
            self.assertNotIn("example-tailnet", f.message, "SK011 must not echo the name")

    def test_sk101_unknown_frontmatter_key(self):
        self.check("sk101", "SK101", lines={4})

    def test_sk102_body_over_word_budget(self):
        self.check("sk102", "SK102")

    def test_sk103_routing_collision(self):
        self.check("sk103", "SK103")

    def test_sk104_bundled_file_never_referenced(self):
        self.check("sk104", "SK104")

    def test_sk105_disabled_invocation_with_trigger_description(self):
        self.check("sk105", "SK105", allowed_lines={0, 3, 4})

    def test_sk106_skill_not_installed(self):
        self.check("sk106", "SK106", check_installed=True)

    def test_sk106_stays_off_by_default(self):
        findings = lint_tree(CASES / "sk106")
        self.assertEqual(findings, [], "SK106 must not fire without check_installed")

    def test_sk201_em_dash(self):
        self.check("sk201", "SK201", lines={8})

    def test_sk202_en_dash_as_dash(self):
        self.check("sk202", "SK202", lines={8})

    def test_sk203_semicolon(self):
        self.check("sk203", "SK203", lines={8})

    def test_sk204_parenthesised_plural(self):
        self.check("sk204", "SK204", lines={8})

    def test_sk205_slash_construction(self):
        # Line 9 pins digit-bearing tokens like browser/E2E, which the first
        # letters-only pattern missed.
        self.check("sk205", "SK205", lines={8, 9})

    def test_sk206_title_case_heading(self):
        self.check("sk206", "SK206", lines={8})

    def test_sk207_ai_vocabulary(self):
        self.check("sk207", "SK207", lines={8})

    def test_sk207_skips_own_skill_name_as_identifier(self):
        # name:, /showcase, and **showcase** are identifiers. Line 12 is prose.
        self.check("fp_skill_names", "SK207", lines={12})

    def test_sk208_decorative_emoji(self):
        self.check("sk208", "SK208", lines={8})

    def test_sk209_curly_quote(self):
        self.check("sk209", "SK209", lines={8})

    def test_sk210_filler_phrase(self):
        self.check("sk210", "SK210", lines={8})

    def test_sk211_excessive_hedging(self):
        self.check("sk211", "SK211", lines={8})

    def test_sk212_abstract_metaphor_noun(self):
        self.check("sk212", "SK212", lines={8})

    def test_sk301_syntax_only_one_agent_expands(self):
        self.check("sk301", "SK301", lines={9, 11})

    def test_sk302_agent_tool_without_its_agent(self):
        findings = self.check("sk302", "SK302", lines={8, 10, 12, 14})
        kinds = sorted(f.message.split(" on a line")[0] for f in findings)
        self.assertEqual(
            kinds,
            [
                "Claude Code instruction file CLAUDE.md",
                "Claude Code invocation syntax /sk302-skill",
                "Claude Code model tier sonnet",
                "Claude Code tool Agent tool",
            ],
        )

    def test_sk303_manual_only_in_one_agent(self):
        self.check("sk303", "SK303", lines={4})

    def test_sk304_frontmatter_strict_yaml_rejects(self):
        self.check("sk304", "SK304", lines={3})

    def test_sk305_body_over_smallest_preload_limit(self):
        self.check("sk305", "SK305")

    def test_sk306_compatibility_over_spec_limit(self):
        self.check("sk306", "SK306", lines={4})

    def test_sk307_portability_switched_off_without_naming_an_agent(self):
        self.check("sk307", "SK307")

    def test_sk213_fancy_word(self):
        self.check("sk213", "SK213", lines={8})


# --- False-positive guards ----------------------------------------------------


class FalsePositiveTest(unittest.TestCase):
    """Misfires that would get the linter switched off. Each asserts silence."""

    def silent(self, case, code=None):
        findings = lint_tree(CASES / case)
        if code is not None:
            self.assertNotIn(
                code,
                codes_of(findings),
                "%s: %s must not fire here" % (case, code),
            )
        self.assertEqual(
            findings,
            [],
            "%s: expected no findings, got %s"
            % (case, sorted(str(f) for f in findings)),
        )

    def test_bare_script_name_is_not_a_path(self):
        # budget.mjs has no directory part, so it is not path-like.
        self.silent("fp_budget", "SK007")

    def test_skill_name_in_free_prose_is_not_a_reference(self):
        # "compare them in prose" is English, not a pointer at the prose skill.
        self.silent("fp_prose_words", "SK008")

    def test_proper_noun_headings_are_not_title_case(self):
        # Global English, Markdown file, Phase 2.
        self.silent("fp_headings", "SK206")

    def test_duty_pattern_and_date_are_not_slash_constructions(self):
        # 24/7 and 2026/08/26.
        self.silent("fp_slashes", "SK205")

    def test_fenced_and_quoted_text_triggers_nothing(self):
        self.silent("fp_fenced")

    def test_agent_tools_on_lines_that_name_the_agent_are_portable(self):
        # A table row per agent, a policy file that matches the frontmatter,
        # and agent syntax quoted inside a fenced block.
        self.silent("fp_portable", "SK302")

    def test_a_declared_single_agent_skill_may_switch_the_checks_off(self):
        self.silent("fp_declared_agent", "SK307")


# --- Real repo corpus ---------------------------------------------------------


class RepoCorpusTest(unittest.TestCase):
    """The acceptance corpus, now clean.

    Every defect this suite was written against has been fixed, so these tests
    no longer name individual defects. Their job is to keep the corpus clean:
    each one recomputes from the files on disk and fails if a finding comes
    back. The defects that static analysis cannot reach live in
    tools/fixtures/known_gaps.json and are held by KnownGapsTest below.
    """

    @classmethod
    def setUpClass(cls):
        cls.findings = lint_tree(REPO)

    def corpus_paths(self):
        """Relative paths of every markdown file the linter scans in this repo."""
        core = load("core")
        root = Path(REPO).resolve()
        return [
            path.resolve().relative_to(root).as_posix()
            for path in core.repo_markdown(root)
        ]

    def prose_view_count(self, rel_path, needle):
        core = load("core")
        view = core.prose_view((REPO / rel_path).read_text(encoding="utf-8"))
        return view.count(needle)

    def test_corpus_is_lint_clean(self):
        """The whole point of the project. No findings anywhere in the repo."""
        self.assertTrue(self.corpus_paths(), "found no corpus markdown to lint")
        self.assertEqual(
            self.findings,
            [],
            "the repo must stay lint clean, got %s"
            % sorted(str(f) for f in self.findings),
        )

    def test_raw_character_counts_at_head(self):
        """Guards the corpus itself. A failure here means the repo drifted."""
        paths = self.corpus_paths()
        self.assertTrue(paths, "found no corpus markdown to count")
        for rel in paths:
            text = (REPO / rel).read_text(encoding="utf-8")
            self.assertEqual(
                text.count(EM_DASH),
                EM_DASH_RAW.get(rel, 0),
                "%s raw em dash count drifted" % rel,
            )
            self.assertEqual(
                text.count(";"),
                SEMICOLON_RAW.get(rel, 0),
                "%s raw semicolon count drifted" % rel,
            )
        stale = (set(EM_DASH_RAW) | set(SEMICOLON_RAW)) - set(paths)
        self.assertEqual(stale, set(), "the record names files nobody scans")
        self.assertEqual(sum(EM_DASH_RAW.values()), 0)
        self.assertEqual(sum(SEMICOLON_RAW.values()), 0)

    def test_prose_view_counts_match_the_linter(self):
        """The masked view and the reported findings must agree, at zero."""
        for code, record, total, needle in (
            ("SK201", EM_DASH_LINTER, EM_DASH_PROSE_VIEW_TOTAL, EM_DASH),
            ("SK203", SEMICOLON_LINTER, SEMICOLON_PROSE_VIEW_TOTAL, ";"),
        ):
            reported = {}
            for finding in self.findings:
                if finding.code == code:
                    reported[finding.path] = reported.get(finding.path, 0) + 1
            self.assertEqual(reported, record, "%s findings drifted" % code)
            self.assertEqual(sum(reported.values()), total)
            for rel in self.corpus_paths():
                self.assertEqual(
                    self.prose_view_count(rel, needle),
                    record.get(rel, 0),
                    "%s: prose view %s count is not recorded" % (rel, code),
                )

    def test_sk105_fires_nowhere(self):
        """recall still disables model invocation, but its description no longer
        reads as an auto-trigger, so the check has nothing left to report."""
        text = (REPO / DISABLED_INVOCATION_PATH).read_text(encoding="utf-8")
        self.assertIn(
            DISABLED_INVOCATION_KEY,
            text,
            "%s no longer disables model invocation, so this test proves nothing"
            % DISABLED_INVOCATION_PATH,
        )
        self.assertEqual(
            {f.path for f in self.findings if f.code == "SK105"},
            set(),
            "SK105 fired again, a description drifted back to trigger phrasing",
        )

    @unittest.skipUnless(
        all(
            (Path.home() / rel).is_dir()
            for rel in importlib.import_module("skill_lint.core").AGENT_SKILL_DIRS
        ),
        "SK106 checks every agent's skills directory on this machine. CI has none, "
        "and a machine missing one needs make install",
    )
    def test_sk106_fires_on_no_skill(self):
        """Every skill here is linked into every agent's skills directory."""
        core = load("core")
        skills = core.discover_skills(REPO)
        self.assertTrue(skills, "found no skills, so SK106 had nothing to check")
        findings = lint_tree(REPO, check_installed=True)
        flagged = sorted(
            {f.path.split("/")[0] for f in findings if f.code == "SK106"}
        )
        self.assertEqual(
            flagged, [], "these skills are missing from an agent's skills directory"
        )

    def test_repo_run_exits_zero(self):
        result = cli(REPO)
        self.assertEqual(
            result.returncode,
            0,
            "the repo is clean and the CLI must exit 0: %s"
            % (result.stdout + result.stderr),
        )
        self.assertIn("across", result.stdout, "missing the summary line")


# --- Portability ----------------------------------------------------------------


class PortabilityTest(unittest.TestCase):
    """Rules that keep one SKILL.md working in Claude Code, Codex, and Antigravity."""

    def skill_tree(self, frontmatter, body="# Fixture\n\nNothing to see here.\n", policy=None):
        temp = tempfile.TemporaryDirectory(prefix="portability-test-")
        self.addCleanup(temp.cleanup)
        skill = Path(temp.name) / "temp-skill"
        skill.mkdir()
        (skill / "SKILL.md").write_text(
            "---\nname: temp-skill\n%s\n---\n\n%s" % (frontmatter, body), encoding="utf-8"
        )
        if policy is not None:
            (skill / "agents").mkdir()
            (skill / "agents" / "openai.yaml").write_text(policy, encoding="utf-8")
        return Path(temp.name)

    DESCRIPTION = "description: A temporary skill that exists only for one portability test."

    def test_strict_yaml_problems(self):
        portability = load("checks_portability")
        accepted = (
            "A plain sentence with no trap in it.",
            '"Quoted: colons and # marks are fine inside quotes."',
            "'Single quoted, with a doubled '' quote inside.'",
            "[a, b]",
            "true",
            "Use 9:30 or a/b ratios freely, and a URL like https://example.com too.",
        )
        rejected = (
            "A trap: the colon and space.",
            "Ends with a colon:",
            "Has a # comment marker after a space.",
            "*starts with an indicator",
            "@starts with a reserved one",
            '"opens a quote that never closes',
            '"holds an "unescaped" quote"',
            "'holds a lone ' quote'",
            "- starts like a list item",
        )
        for value in accepted:
            with self.subTest(accepted=value):
                self.assertIsNone(portability._yaml_problem(value))
        for value in rejected:
            with self.subTest(rejected=value):
                self.assertTrue(portability._yaml_problem(value))

    def test_policy_file_without_the_frontmatter_key_is_also_a_mismatch(self):
        root = self.skill_tree(self.DESCRIPTION, policy="policy:\n  allow_implicit_invocation: false\n")
        findings = lint_tree(root)
        self.assertEqual(codes_of(findings), {"SK303"}, sorted(str(f) for f in findings))
        self.assertIn("Claude Code still invokes", findings[0].message)

    def test_policy_file_that_allows_implicit_use_changes_nothing(self):
        root = self.skill_tree(self.DESCRIPTION, policy="policy:\n  allow_implicit_invocation: true\n")
        self.assertEqual(lint_tree(root), [])

    def test_matching_policy_in_both_agents_is_silent(self):
        root = self.skill_tree(
            self.DESCRIPTION + "\ndisable-model-invocation: true",
            policy="# manual only\npolicy:\n  allow_implicit_invocation: false  # same as the frontmatter\n",
        )
        self.assertEqual(lint_tree(root), [])

    def test_agent_token_must_name_its_own_agent(self):
        """Naming a different agent on the line does not excuse the token."""
        root = self.skill_tree(
            self.DESCRIPTION,
            body="# Fixture\n\nIn Codex, call `invoke_subagent` once per unit.\n",
        )
        findings = lint_tree(root)
        self.assertEqual(codes_of(findings), {"SK302"}, sorted(str(f) for f in findings))
        self.assertIn("Antigravity tool invoke_subagent", findings[0].message)

    def test_skill_paths_are_not_invocation_syntax(self):
        root = self.skill_tree(
            self.DESCRIPTION,
            body="# Fixture\n\nThe script sits at ~/.agents/skills/temp-skill/run.sh, next to ../temp-skill/notes.\n",
        )
        self.assertEqual(lint_tree(root), [])

    def test_every_manual_only_skill_here_is_manual_in_codex_too(self):
        """The corpus side of SK303, asserted directly so the check cannot go quiet."""
        core = load("core")
        manual = [
            skill
            for skill in core.discover_skills(REPO)
            if str(skill.frontmatter.get("disable-model-invocation", "")).lower() == "true"
        ]
        self.assertTrue(manual, "no manual-only skill left, so this test proves nothing")
        for skill in manual:
            policy = skill.dir / "agents" / "openai.yaml"
            self.assertTrue(policy.is_file(), "%s has no agents/openai.yaml" % skill.name)
            self.assertIn("allow_implicit_invocation: false", policy.read_text(encoding="utf-8"))

    def test_installer_targets_match_the_linter(self):
        """tools/install_skills.sh and SK106 must look in the same directories."""
        core = load("core")
        script = (TOOLS / "install_skills.sh").read_text(encoding="utf-8")
        line = next(l for l in script.splitlines() if l.startswith("TARGETS="))
        targets = tuple(
            token.replace("$HOME/", "")
            for token in line.split(":-", 1)[1].rstrip('}"').split()
        )
        self.assertEqual(targets, core.AGENT_SKILL_DIRS)

    def test_pre_portability_corpus_would_have_failed(self):
        """The patterns this repo used to hold must stay caught."""
        root = self.skill_tree(
            self.DESCRIPTION,
            body=(
                "# Fixture\n\n"
                "Send every `Agent` call in one message: `model: sonnet`, `subagent_type: general-purpose`.\n\n"
                "If you need a machine condition, use `Monitor` with a timeout.\n\n"
                "Publish private by default with the `Artifact` tool.\n"
            ),
        )
        findings = lint_tree(root)
        self.assertEqual(codes_of(findings), {"SK302"})
        self.assertEqual(lines_of(findings, "SK302"), {8, 10, 12})


# --- Zero-match guard ---------------------------------------------------------


class ZeroMatchGuardTest(unittest.TestCase):
    """A suite that can pass against nothing is worse than no suite."""

    def test_empty_directory_reports_sk010(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = cli(tmp)
            self.assertIn("SK010", result.stdout + result.stderr)
            self.assertNotEqual(result.returncode, 0)

    def test_empty_directory_discovers_nothing(self):
        core = load("core")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(core.discover_skills(Path(tmp)), [])


# --- Baseline -----------------------------------------------------------------


class BaselineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def copy_case(self, case, name):
        dest = self.root / name
        shutil.copytree(CASES / case, dest)
        return dest

    def test_baseline_suppresses_then_catches_new_defect(self):
        tree = self.copy_case("sk201", "tree")
        baseline = self.root / "baseline.json"

        written = cli(tree, "--write-baseline", baseline)
        self.assertEqual(written.returncode, 0, written.stderr)
        self.assertTrue(baseline.is_file(), "baseline file was not written")
        data = json.loads(baseline.read_text(encoding="utf-8"))
        self.assertEqual(data.get("version"), 2)
        self.assertTrue(data.get("counts"), "baseline holds no counts")

        clean = cli(tree, "--baseline", baseline)
        self.assertEqual(
            clean.returncode, 0, "a run against its own baseline must exit 0"
        )

        skill_md = tree / "sk201-skill" / "SKILL.md"
        skill_md.write_text(
            skill_md.read_text(encoding="utf-8")
            + "\nThe build ran; the report followed.\n",
            encoding="utf-8",
        )
        after = cli(tree, "--baseline", baseline, "--format", "json")
        self.assertNotEqual(after.returncode, 0, "a new error must fail the run")
        reported = parse_json_output(after.stdout)
        self.assertEqual(
            {row["code"] for row in reported},
            {"SK203"},
            "only the new finding may be reported",
        )

    def test_finding_key_is_line_number_independent(self):
        source = self.copy_case("sk201", "source")
        baseline = self.root / "shift.json"
        written = cli(source, "--write-baseline", baseline)
        self.assertEqual(written.returncode, 0, written.stderr)

        shifted = self.copy_case("sk201", "shifted")
        target = shifted / "sk201-skill" / "SKILL.md"
        lines = target.read_text(encoding="utf-8").split("\n")
        # Push the offending line down without changing its text.
        lines[7:7] = ["", "", "", "", ""]
        target.write_text("\n".join(lines), encoding="utf-8")

        result = cli(shifted, "--baseline", baseline, "--format", "json")
        self.assertEqual(
            result.returncode,
            0,
            "a baselined finding must still match after its line moves",
        )
        self.assertEqual(parse_json_output(result.stdout), [])

    def test_key_excludes_the_line_number(self):
        core = load("core")
        first = core.Finding("SK201", "error", "a/SKILL.md", 8, "em dash in prose")
        second = core.Finding("SK201", "error", "a/SKILL.md", 99, "em dash in prose")
        self.assertEqual(first.key(), second.key())
        self.assertNotIn("8", first.key().split("\t")[0])


# --- Baseline counting --------------------------------------------------------


class UnsuppressibleTest(unittest.TestCase):
    """SK011 ignores skip directives and never enters a baseline."""

    def test_sk011_survives_directives_and_baseline(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tree = Path(tmp.name) / "tree"
        shutil.copytree(CASES / "sk011", tree)
        skill_md = tree / "sk011-skill" / "SKILL.md"
        text = skill_md.read_text(encoding="utf-8")
        skill_md.write_text(
            text.replace("# Fixture\n", "# Fixture\n<!-- lint-skip-file: all -->\n", 1),
            encoding="utf-8",
        )
        baseline = Path(tmp.name) / "baseline.json"

        written = cli(tree, "--write-baseline", baseline)
        self.assertEqual(written.returncode, 1, "a baseline write must fail while SK011 fires")
        data = json.loads(baseline.read_text(encoding="utf-8"))
        self.assertFalse(
            [k for k in data["counts"] if k.startswith("SK011")],
            "the baseline must never record SK011",
        )

        gated = cli(tree, "--baseline", baseline, "--format", "json")
        self.assertEqual(gated.returncode, 1)
        codes = {f["code"] for f in parse_json_output(gated.stdout)}
        self.assertEqual(codes, {"SK011"})


class BaselineCountTest(unittest.TestCase):
    """The count map, which is what makes the pre-commit gate worth running.

    Finding.key() deliberately carries no line number, so a baselined finding
    survives unrelated edits above it. The cost is that every em dash in one
    file collapses into a single key. A baseline that stores only the set of
    keys therefore swallows an eighth em dash in a file that already had seven,
    which is exactly what a developer produces when editing a file that already
    has findings. Storing a count per key closes that hole while keeping the
    line-shift immunity, so both properties are pinned here.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tree = self.root / "tree"
        shutil.copytree(CASES / COUNTED_CASE, self.tree)
        self.md = self.tree / COUNTED_MD
        self.baseline = self.root / "baseline.json"

        written = cli(self.tree, "--write-baseline", self.baseline)
        self.assertEqual(written.returncode, 0, written.stderr)
        self.assertTrue(self.baseline.is_file(), "baseline file was not written")
        settled = cli(self.tree, "--baseline", self.baseline)
        self.assertEqual(
            settled.returncode, 0, "a run against its own baseline must exit 0"
        )

    # --- fixture helpers ---

    def lines(self):
        return self.md.read_text(encoding="utf-8").split("\n")

    def write(self, lines):
        self.md.write_text("\n".join(lines), encoding="utf-8")

    def occurrence_lines(self, needle):
        """1-based file lines currently holding needle."""
        return [
            idx for idx, line in enumerate(self.lines(), start=1) if needle in line
        ]

    def gate(self):
        """Run the gate the way a git hook does and return (process, findings)."""
        result = cli(self.tree, "--baseline", self.baseline, "--format", "json")
        return result, parse_json_output(result.stdout)

    # --- tests ---

    def test_extra_occurrence_of_a_baselined_type_is_caught(self):
        """The regression that shipped. One more of an already-baselined type."""
        lines = self.lines()
        lines[-1:] = [NEW_EM_DASH_LINE, ""]
        self.write(lines)

        present = self.occurrence_lines(EM_DASH)
        self.assertEqual(
            len(present),
            len(COUNTED_EM_DASH_LINES) + 1,
            "fixture edit did not add exactly one em dash",
        )

        result, reported = self.gate()
        self.assertNotEqual(
            result.returncode,
            0,
            "an extra occurrence of a baselined type must fail the gate, "
            "otherwise the baseline hides every repeat offence",
        )
        self.assertEqual(
            len(reported),
            1,
            "only the excess occurrence may be reported, got %s" % reported,
        )
        row = reported[0]
        self.assertEqual(row["code"], "SK201")
        self.assertEqual(row["path"], COUNTED_MD)
        self.assertIn(
            row["line"],
            present,
            "the reported line must name a real em dash, not a placeholder",
        )
        # Pinned rule: sort by line, skip the first baseline_count occurrences.
        self.assertEqual(row["line"], present[-1])

    def test_removing_an_occurrence_still_passes(self):
        lines = self.lines()
        del lines[COUNTED_EM_DASH_LINES[-1] - 1]
        self.write(lines)
        self.assertEqual(
            len(self.occurrence_lines(EM_DASH)), len(COUNTED_EM_DASH_LINES) - 1
        )

        result, reported = self.gate()
        self.assertEqual(
            result.returncode,
            0,
            "a count below the baseline is progress and must exit 0: %s" % result.stdout,
        )
        self.assertEqual(reported, [])

    def test_line_shift_without_a_count_change_still_passes(self):
        """Line-shift immunity is the reason key() omits the line. Guard it."""
        lines = self.lines()
        lines[4:4] = ["", "", "", "", ""]  # just after the closing frontmatter ---
        self.write(lines)

        shifted = self.occurrence_lines(EM_DASH)
        self.assertEqual(
            shifted,
            [line + 5 for line in COUNTED_EM_DASH_LINES],
            "the edit must move every finding, or the test proves nothing",
        )
        self.assertEqual(
            self.occurrence_lines(";"),
            [line + 5 for line in COUNTED_SEMICOLON_LINES],
        )

        result, reported = self.gate()
        self.assertEqual(
            result.returncode,
            0,
            "moving a baselined finding must not fail the gate: %s" % result.stdout,
        )
        self.assertEqual(reported, [])

    def test_one_key_rises_while_another_falls(self):
        lines = self.lines()
        del lines[COUNTED_SEMICOLON_LINES[-1] - 1]
        lines[-1:] = [NEW_EM_DASH_LINE, ""]
        self.write(lines)
        self.assertEqual(len(self.occurrence_lines(EM_DASH)), 5)
        self.assertEqual(len(self.occurrence_lines(";")), 1)

        result, reported = self.gate()
        self.assertNotEqual(result.returncode, 0, "the risen key must fail the gate")
        self.assertEqual(
            [row["code"] for row in reported],
            ["SK201"],
            "only the key whose count rose may be reported, got %s" % reported,
        )
        self.assertEqual(reported[0]["line"], self.occurrence_lines(EM_DASH)[-1])

    def test_version_1_baseline_is_rejected_loudly(self):
        """A stale baseline must stop the run, never be misread as empty."""
        legacy = self.root / "legacy.json"
        legacy.write_text(
            json.dumps({"version": 1, "keys": [EM_DASH_KEY, SEMICOLON_KEY]}, indent=2)
            + "\n",
            encoding="utf-8",
        )
        result = cli(self.tree, "--baseline", legacy)
        self.assertEqual(
            result.returncode,
            2,
            "a version 1 baseline is a usage error, not a clean run: %s"
            % (result.stdout + result.stderr),
        )
        self.assertIn(
            "make baseline",
            result.stdout + result.stderr,
            "the message must tell the user how to regenerate the baseline",
        )

    def test_write_baseline_emits_version_2_counts(self):
        raw = self.baseline.read_text(encoding="utf-8")
        self.assertTrue(raw.endswith("\n"), "the baseline file must end with a newline")

        data = json.loads(raw)
        self.assertEqual(data.get("version"), 2)
        self.assertNotIn("keys", data, "the version 1 key list must be gone")

        counts = data.get("counts")
        self.assertIsInstance(counts, dict, "counts must be a key to count object")
        for key, value in counts.items():
            self.assertIsInstance(key, str)
            self.assertIsInstance(value, int)
            self.assertNotIsInstance(value, bool)
            self.assertGreater(value, 0)
        self.assertEqual(
            list(counts), sorted(counts), "counts keys must be written sorted"
        )
        self.assertEqual(counts.get(EM_DASH_KEY), len(COUNTED_EM_DASH_LINES))
        self.assertEqual(counts.get(SEMICOLON_KEY), len(COUNTED_SEMICOLON_LINES))


class RealRepoGateTest(unittest.TestCase):
    """End to end on a copy of the real repo, the scenario that shipped broken.

    The bug was count blindness. A file already recorded in the baseline could
    take on unlimited new copies of the same defect and the gate still exited 0.
    The copy gets a freshly written baseline, so this holds whatever the repo's
    own backlog happens to be.
    """

    def test_new_defects_in_an_already_baselined_file_fail_the_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "repo"
            shutil.copytree(
                REPO, copy, ignore=shutil.ignore_patterns(".git", "node_modules")
            )
            baseline = Path(tmp) / "baseline.json"

            written = cli(copy, "--write-baseline", baseline)
            self.assertEqual(written.returncode, 0, written.stderr)
            settled = cli(copy, "--baseline", baseline)
            self.assertEqual(
                settled.returncode,
                0,
                "an untouched copy must match its own baseline: %s" % settled.stdout,
            )

            # SK009 covers repo markdown no skill owns, the root README included,
            # so the same line fires all three codes in both files.
            for rel in ("README.md", "conductor/SKILL.md"):
                target = copy / rel
                target.write_text(
                    target.read_text(encoding="utf-8") + "\n" + BUG_LINE + "\n",
                    encoding="utf-8",
                )

            result = cli(copy, "--baseline", baseline, "--format", "json")
            self.assertNotEqual(
                result.returncode,
                0,
                "brand new defects in a baselined file must fail the gate",
            )
            reported = parse_json_output(result.stdout)
            self.assertEqual(
                {row["code"] for row in reported},
                {"SK201", "SK203", "SK009"},
                "the gate must name every new code, got %s" % reported,
            )
            by_path = {}
            for row in reported:
                by_path.setdefault(row["path"], set()).add(row["code"])
            self.assertEqual(
                by_path,
                {
                    "README.md": {"SK201", "SK203", "SK009"},
                    "conductor/SKILL.md": {"SK201", "SK203", "SK009"},
                },
                "no file beyond the two edited ones may be reported",
            )
            self.assertEqual(
                len(reported), 6, "one finding per new defect, got %s" % reported
            )


# --- Masking invariants -------------------------------------------------------


class MaskingInvariantTest(unittest.TestCase):
    """Every reported line number rests on these two properties."""

    @classmethod
    def sources(cls):
        core = load("core")
        paths = list(core.repo_markdown(REPO))
        paths += sorted(CASES.rglob("*.md"))
        return paths

    def test_masking_preserves_length_and_line_count(self):
        core = load("core")
        helpers = [
            core.mask_fenced,
            core.mask_inline_code,
            core.mask_blockquotes,
            core.mask_urls,
            core.prose_view,
        ]
        paths = self.sources()
        self.assertTrue(paths, "found no markdown to check")
        for path in paths:
            text = path.read_text(encoding="utf-8")
            for helper in helpers:
                out = helper(text)
                self.assertEqual(
                    len(out),
                    len(text),
                    "%s changed length in %s" % (helper.__name__, path),
                )
                self.assertEqual(
                    out.count("\n"),
                    text.count("\n"),
                    "%s changed line count in %s" % (helper.__name__, path),
                )

    def test_masking_replaces_with_spaces_only(self):
        core = load("core")
        text = (REPO / "README.md").read_text(encoding="utf-8")
        view = core.prose_view(text)
        for original, masked in zip(text, view):
            self.assertTrue(
                masked == original or masked == " ",
                "masking must only blank characters out",
            )


# --- Discovery skips the linter's own tree ------------------------------------


class DiscoveryTest(unittest.TestCase):
    def test_discovery_skips_tools(self):
        core = load("core")
        names = {skill.name for skill in core.discover_skills(REPO)}
        self.assertNotIn("tools", names)
        self.assertIn("conductor", names)

    def test_repo_markdown_skips_tools(self):
        core = load("core")
        paths = core.repo_markdown(REPO)
        offenders = [p for p in paths if "tools" in p.resolve().parts]
        self.assertEqual(offenders, [], "fixtures must stay out of the repo run")
        self.assertIn(REPO / "README.md", [p.resolve() for p in paths])


# --- Documented gaps ----------------------------------------------------------


class KnownGapsTest(unittest.TestCase):
    """Remaining corpus defects are not statically checkable here.

    Faking a test for them would be worse than admitting the gap. The manifest
    records each one, and this test keeps its locations honest so the gaps stay
    visible instead of rotting away.
    """

    def test_manifest_parses_and_locations_still_exist(self):
        self.assertTrue(GAPS_FILE.is_file(), "%s is missing" % GAPS_FILE)
        data = json.loads(GAPS_FILE.read_text(encoding="utf-8"))
        gaps = data["gaps"]
        self.assertEqual(
            {gap["id"] for gap in gaps},
            {
                "defect-6-cross-skill-self-modification",
            },
        )
        for gap in gaps:
            for field in ("defect", "why_not_checkable", "what_would_catch_it"):
                self.assertTrue(gap.get(field), "%s: %s is empty" % (gap["id"], field))
            for location in [gap] + list(gap.get("related", [])):
                self.check_location(gap["id"], location)

    def check_location(self, gap_id, location):
        path = REPO / location["path"]
        self.assertTrue(path.is_file(), "%s: %s is gone" % (gap_id, location["path"]))
        lines = path.read_text(encoding="utf-8").split("\n")
        self.assertGreaterEqual(
            len(lines),
            location["line"],
            "%s: %s is now shorter than line %s"
            % (gap_id, location["path"], location["line"]),
        )
        anchor = location["anchor"]
        found = [i + 1 for i, line in enumerate(lines) if anchor in line]
        self.assertTrue(
            found,
            "%s: anchor text has vanished from %s"
            % (gap_id, location["path"]),
        )
        # Anchor must sit at the recorded line. Whole-file matching lets the
        # recorded line rot silently, which is the drift this manifest exists to stop.
        self.assertIn(
            location["line"],
            found,
            "%s: %s line %s no longer holds the anchor, it moved to %s"
            % (gap_id, location["path"], location["line"], found),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
