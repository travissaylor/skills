#!/usr/bin/env python3
"""Run the prose checks (SK201 to SK213) on any Markdown or text file.

The skill linter applies these checks to the skills in this repo. This entry
point applies the same checks to a draft: a PR description, a README, a reply
saved to a file. It makes no model call and needs only the standard library.

    python3 tools/lint_prose.py draft.md notes.md
    git log -1 --format=%B | python3 tools/lint_prose.py -

Exit 0 when the text is clean, 1 when a check fires, 2 on a path it cannot read.
"""
import argparse
import dataclasses
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skill_lint import checks_prose  # noqa: E402

STDIN_NAME = "<stdin>"


def main(argv) -> int:
    parser = argparse.ArgumentParser(
        prog="lint_prose.py",
        description="Run the prose checks on Markdown or text files.",
    )
    parser.add_argument("paths", nargs="+", metavar="FILE", help="File to check. Use - for standard input.")
    args = parser.parse_args(argv)

    findings = []
    for name in args.paths:
        if name == "-":
            # Bytes in, bytes out: a text-mode write would double the CR of a CRLF pipe on Windows.
            raw = sys.stdin.buffer.read()
            with tempfile.TemporaryDirectory() as tmp:
                draft = Path(tmp) / "stdin.md"
                draft.write_bytes(raw)
                found = checks_prose.run([draft], Path(tmp))
            findings.extend(dataclasses.replace(f, path=STDIN_NAME) for f in found)
            continue
        path = Path(name)
        if not path.is_file():
            print(f"lint_prose.py: cannot read {name}", file=sys.stderr)
            return 2
        found = checks_prose.run([path], path.resolve().parent)
        findings.extend(dataclasses.replace(f, path=name) for f in found)

    for f in findings:
        print(f"{f.path}:{f.line}: {f.code} {f.message}")
    checked = len(args.paths)
    print(f"{len(findings)} findings in {checked} file{'s' if checked != 1 else ''}", file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
