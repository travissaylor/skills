#!/usr/bin/env python3
"""Contract tests for tools/lint_prose.py, the prose checks on any file."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
SCRIPT = TOOLS / "lint_prose.py"

EM_DASH = "\u2014"
CLEAN = "# Restore a backup\n\nRun the restore. Then verify the row counts.\n"
DIRTY = (
    "# Restore a backup\n\n"
    "Run the restore %s then verify.\n"
    "In order to utilize the tool, set the key.\n" % EM_DASH
)


def run(*args, stdin=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def codes(stdout: str) -> set:
    return {line.split(": ", 1)[1].split(" ", 1)[0] for line in stdout.splitlines() if ": SK" in line}


class LintProseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, name: str, text: str) -> str:
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_clean_file_exits_zero(self):
        result = run(self.write("clean.md", CLEAN))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "")

    def test_dirty_file_reports_each_rule_with_its_line(self):
        path = self.write("dirty.md", DIRTY)
        result = run(path)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        # em dash, filler phrase, fancy word
        self.assertEqual(codes(result.stdout), {"SK201", "SK210", "SK213"})
        self.assertIn("%s:3: SK201" % path, result.stdout)
        self.assertIn("%s:4: SK210" % path, result.stdout)

    def test_code_spans_and_fences_are_not_prose(self):
        text = "Use `a %s b` here.\n\n```\nin order to; utilize %s\n```\n" % (EM_DASH, EM_DASH)
        result = run(self.write("code.md", text))
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_reads_standard_input(self):
        result = run("-", stdin=DIRTY)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("<stdin>:3: SK201", result.stdout)

    def test_missing_file_exits_two(self):
        result = run(str(self.root / "absent.md"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot read", result.stderr)

    def test_one_dirty_file_among_clean_ones_fails_the_run(self):
        result = run(self.write("clean.md", CLEAN), self.write("dirty.md", DIRTY))
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("clean.md", result.stdout)


if __name__ == "__main__":
    unittest.main()
