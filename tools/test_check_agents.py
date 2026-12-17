#!/usr/bin/env python3
"""Check the agent loader script against stand-in CLIs, without real agent calls."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
SCRIPT = TOOLS / "check_agents.py"

if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import check_agents  # noqa: E402

# A stand-in for both CLIs. As codex it prints the prompt Codex 0.177 prints:
# a roots table, then one entry per skill it would offer the model. It leaves
# out a skill whose policy file turns implicit invocation off, as Codex does,
# unless FAKE_MODE says to misbehave.
FAKE_CLI = r'''
import json
import os
import sys
from pathlib import Path

mode = os.environ.get("FAKE_MODE", "ok")
name = Path(sys.argv[0]).name
if name == "claude":
    assert sys.argv[1:3] == ["plugin", "validate"] and sys.argv[-1] == "--strict", sys.argv
    assert (Path(sys.argv[3]) / "skills").is_dir(), sys.argv
    if mode == "claude-rejects":
        print("description: No description in frontmatter.")
        sys.exit(1)
    print("Validation passed")
    sys.exit(0)

assert sys.argv[1:3] == ["debug", "prompt-input"], sys.argv
root = Path.cwd() / ".agents" / "skills"
lines = ["### Skill roots", "- `r0` = `/somewhere/else/skills`", "- `r1` = `%s`" % root.as_posix(), "### Available skills"]
lines.append("- prose: (file: r0/prose/SKILL.md)")
for skill in sorted(p for p in root.iterdir() if p.is_dir()):
    policy = skill / "agents" / "openai.yaml"
    manual = policy.is_file() and "allow_implicit_invocation: false" in policy.read_text()
    if manual and mode != "codex-offers-manual":
        continue
    if mode == "codex-drops-one" and skill.name == "prose":
        continue
    lines.append("- %s: a description (file: r1/%s/SKILL.md)" % (skill.name, skill.name))
print(json.dumps([{"role": "developer", "content": [{"type": "input_text", "text": "\n".join(lines)}]}]))
'''


class CodexPromptParsingTest(unittest.TestCase):
    def prompt(self, text):
        return json.dumps([{"content": [{"text": text}]}])

    def test_only_entries_under_the_wanted_root_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / ".agents" / "skills"
            root.mkdir(parents=True)
            text = "\n".join(
                [
                    "### Skill roots",
                    "- `r0` = `/home/someone/.codex/skills`",
                    "- `r1` = `%s`" % root.as_posix(),
                    "### Available skills",
                    "- handoff: (file: r0/handoff/SKILL.md)",
                    "- prose: (file: r1/prose/SKILL.md)",
                    "- unslop: Deep pass (with parentheses) in it (file: r1/unslop/SKILL.md)",
                ]
            )
            self.assertEqual(check_agents.codex_listed(self.prompt(text), root), {"prose", "unslop"})

    def test_absolute_locations_work_without_a_roots_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / ".agents" / "skills"
            root.mkdir(parents=True)
            text = "- prose: (file: %s/prose/SKILL.md)" % root.as_posix()
            self.assertEqual(check_agents.codex_listed(self.prompt(text), root), {"prose"})


@unittest.skipIf(os.name == "nt", "the stand-in CLIs are shebang scripts")
class CheckAgentsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="check-agents-test-")
        self.addCleanup(self.temp.cleanup)
        self.bin = Path(self.temp.name) / "bin"
        self.bin.mkdir()

    def skill_tree(self) -> str:
        """A repo root with one ordinary skill and one manual-only skill.

        The real repo has no manual-only skill today, so the manual-only path
        is checked here.
        """
        root = Path(self.temp.name) / "repo"
        for name, extra in (("prose", ""), ("ship-it", "disable-model-invocation: true\n")):
            (root / name).mkdir(parents=True)
            (root / name / "SKILL.md").write_text(
                "---\nname: %s\ndescription: A stand-in skill. Use when a test needs one.\n%s---\n\n# Stand-in\n" % (name, extra)
            )
        (root / "ship-it" / "agents").mkdir()
        (root / "ship-it" / "agents" / "openai.yaml").write_text("policy:\n  allow_implicit_invocation: false\n")
        return str(root)

    def stand_in(self, *names):
        for name in names:
            path = self.bin / name
            path.write_text("#!" + sys.executable + "\n" + FAKE_CLI)
            path.chmod(0o755)

    def invoke(self, *args, mode="ok"):
        # Only the stand-ins and git are reachable, so a real CLI never runs.
        git_dir = str(Path(subprocess.run(["which", "git"], capture_output=True, text=True).stdout.strip()).parent)
        env = {**os.environ, "PATH": str(self.bin) + os.pathsep + git_dir, "FAKE_MODE": mode}
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], cwd=str(REPO), env=env, capture_output=True, text=True, timeout=120
        )

    def test_both_agents_pass_on_this_repo(self):
        self.stand_in("claude", "codex")
        result = self.invoke("--require", "claude,codex")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS claude", result.stdout)
        self.assertRegex(result.stdout, r"PASS codex: offers [1-9]\d* skills to the model and keeps \d+ manual-only")

    def test_manual_only_skill_stays_out_of_the_codex_list(self):
        self.stand_in("claude", "codex")
        result = self.invoke(self.skill_tree(), "--require", "claude,codex")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS claude: its validator accepts all 2 skills", result.stdout)
        self.assertIn("PASS codex: offers 1 skills to the model and keeps 1 manual-only", result.stdout)

    def test_missing_cli_is_a_skip_unless_required(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("SKIP claude", result.stdout)
        self.assertIn("SKIP codex", result.stdout)
        result = self.invoke("--require", "codex")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("FAIL codex: CLI not on PATH", result.stdout)

    def test_each_failure_is_reported(self):
        self.stand_in("claude", "codex")
        root = self.skill_tree()
        for mode, message in (
            ("claude-rejects", "claude plugin validate --strict failed"),
            ("codex-drops-one", "codex does not list prose"),
            ("codex-offers-manual", "but the skill is manual-only"),
        ):
            with self.subTest(mode=mode):
                result = self.invoke(root, mode=mode)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(message, result.stdout)

    def test_unknown_required_agent_is_a_usage_error(self):
        result = self.invoke("--require", "antigravity")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("cannot check", result.stderr)


if __name__ == "__main__":
    unittest.main()
