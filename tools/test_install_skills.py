#!/usr/bin/env python3
"""Check that the installer links every skill into every agent's skills directory.

Runs tools/install_skills.sh against a throwaway home directory. Nothing under
the real home is read or written.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
SCRIPT = TOOLS / "install_skills.sh"
TEST_BASH = os.environ.get("SKILLS_TEST_BASH", "bash")

if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from skill_lint import core  # noqa: E402


def links_work(root: Path) -> bool:
    """Whether this platform's bash makes real symlinks. Git Bash on Windows copies instead."""
    if os.name == "nt":
        return False
    probe = root / "probe-link"
    try:
        probe.symlink_to(root)
    except OSError:
        return False
    probe.unlink()
    return True


@unittest.skipUnless(shutil.which(TEST_BASH), "install_skills.sh requires bash")
class InstallSkillsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="install-skills-test-")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home"
        self.home.mkdir()
        if not links_work(Path(self.temp.name)):
            self.skipTest("this platform's bash does not make symlinks")
        self.skills = [skill.name for skill in core.discover_skills(REPO)]
        self.assertTrue(self.skills, "found no skills to install")

    def install(self, *args):
        env = {key: value for key, value in os.environ.items() if key not in ("SKILL_TARGETS", "SKILL_BACKUP_ROOT")}
        env["HOME"] = str(self.home)
        return subprocess.run(
            [TEST_BASH, str(SCRIPT), *args],
            cwd=str(REPO),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_default_targets_are_the_agent_skill_directories(self):
        """The installer and the linter must agree on where the agents look."""
        result = self.install("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        printed = [line for line in result.stdout.splitlines() if line and not line.startswith(" ")]
        expected = [str(self.home / rel) for rel in core.AGENT_SKILL_DIRS]
        self.assertEqual(printed, expected)
        self.assertEqual(list(self.home.iterdir()), [], "--dry-run must not write anything")

    def test_every_skill_is_linked_for_every_agent(self):
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        for rel in core.AGENT_SKILL_DIRS:
            for name in self.skills:
                with self.subTest(target=rel, skill=name):
                    link = self.home / rel / name
                    self.assertTrue(link.is_symlink(), "%s is not a symlink" % link)
                    self.assertEqual(link.resolve(), (REPO / name).resolve())
                    self.assertTrue((link / "SKILL.md").is_file(), "the agent cannot read SKILL.md through the link")
            installed = sorted(p.name for p in (self.home / rel).iterdir())
            self.assertEqual(installed, sorted(self.skills))

    def test_second_run_changes_nothing(self):
        self.assertEqual(self.install().returncode, 0)
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        actions = {line.split()[0] for line in result.stdout.splitlines() if line.startswith("  ")}
        self.assertEqual(actions, {"ok"}, result.stdout)
        self.assertFalse((self.home / ".skills-backup").exists())

    def test_link_to_a_retired_skill_is_removed(self):
        target = self.home / ".claude" / "skills"
        target.mkdir(parents=True)
        retired = target / "retired-skill"
        retired.symlink_to(REPO / "retired-skill")
        foreign = target / "someone-elses"
        foreign.symlink_to(self.home / "gone")
        self.assertIn("would: rm", self.install("--dry-run").stdout)
        self.assertTrue(retired.is_symlink(), "--dry-run must not remove anything")
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("remove  retired-skill", result.stdout)
        self.assertFalse(retired.is_symlink())
        self.assertTrue(foreign.is_symlink(), "a dangling link that points outside this repo is not ours to remove")

    def test_stale_copy_is_moved_aside_not_deleted(self):
        name = self.skills[0]
        stale = self.home / ".gemini" / "config" / "skills" / name
        stale.mkdir(parents=True)
        (stale / "SKILL.md").write_text("an old copy")
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(stale.is_symlink())
        kept = list((self.home / ".skills-backup").glob("*/config-skills/%s/SKILL.md" % name))
        self.assertEqual(len(kept), 1, "the old copy must survive in the backup directory")
        self.assertEqual(kept[0].read_text(), "an old copy")


if __name__ == "__main__":
    unittest.main()
