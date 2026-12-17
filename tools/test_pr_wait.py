#!/usr/bin/env python3
"""Check the babysit-pr watcher's decisions on canned gh output, with no network."""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "babysit-pr/scripts/pr_wait.py"
# Loading by path would otherwise leave a __pycache__ in the skill directory.
sys.dont_write_bytecode = True
_SPEC = importlib.util.spec_from_file_location("pr_wait", SCRIPT)
pr_wait = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(pr_wait)

ME = "me"
NOW = 1_000_000.0
HEAD = "abc1234def5678"


def run(name, conclusion="SUCCESS", status="COMPLETED"):
    return {
        "__typename": "CheckRun",
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "detailsUrl": f"https://ci.example/{name}",
    }


def context(name, state):
    return {"__typename": "StatusContext", "context": name, "state": state, "targetUrl": ""}


def comment(cid, login, body="hello"):
    return {"id": cid, "author": {"login": login}, "body": body}


def review(rid, login, state, body=""):
    return {"id": rid, "author": {"login": login}, "state": state, "body": body}


def thread(tid, login, resolved=False, path="src/app.py", line=12, body="nit here"):
    return {
        "id": tid,
        "isResolved": resolved,
        "path": path,
        "line": line,
        "comments": {"nodes": [{"author": {"login": login}, "body": body}]},
    }


def pr(state="OPEN", draft=False, merge="CLEAN", checks=(), comments=(), reviews=()):
    return {
        "state": state,
        "isDraft": draft,
        "mergeStateStatus": merge,
        "headRefOid": HEAD,
        "statusCheckRollup": list(checks),
        "comments": list(comments),
        "reviews": list(reviews),
    }


def known(*ids):
    """A live state that has already seen these item ids."""
    return {"version": pr_wait.STATE_VERSION, "updated": NOW - 60, "seen": list(ids)}


FRESH = object()


def evaluate(raw, threads=(), state=FRESH, until="ready", now=NOW):
    """Evaluate one poll. The default state is live and empty. Pass None for a first run."""
    if state is FRESH:
        state = known()
    snapshot = pr_wait.normalize(raw, list(threads))
    return pr_wait.evaluate(snapshot, state, until, ME, now)


class ChecksTest(unittest.TestCase):
    def test_zero_checks_is_green_at_once(self):
        events, code, _ = evaluate(pr(), until="green")
        self.assertEqual(code, 0)
        self.assertEqual(events, ["GREEN"])

    def test_zero_checks_is_ready_at_once(self):
        events, code, _ = evaluate(pr())
        self.assertEqual((events, code), (["READY"], 0))

    def test_all_passed_reports_summary(self):
        events, code, _ = evaluate(pr(checks=[run("lint"), run("test", "SKIPPED")]), until="green")
        self.assertEqual(code, 0)
        self.assertEqual(events, ["CHECKS_DONE 2 passed, 0 failed on abc1234", "GREEN"])

    def test_failed_check_needs_action(self):
        events, code, _ = evaluate(pr(checks=[run("lint", "FAILURE"), run("test")]), until="green")
        self.assertEqual(code, 1)
        self.assertEqual(events, ["CHECK_FAILED lint https://ci.example/lint"])

    def test_failure_reported_while_others_pending(self):
        checks = [run("lint", "FAILURE"), run("test", None, "IN_PROGRESS")]
        _, code, _ = evaluate(pr(checks=checks))
        self.assertEqual(code, 1)

    def test_cancelled_counts_as_failed(self):
        _, code, _ = evaluate(pr(checks=[run("lint", "CANCELLED")]), until="green")
        self.assertEqual(code, 1)

    def test_pending_checks_keep_waiting(self):
        checks = [run("lint"), run("test", None, "QUEUED"), context("deploy", "PENDING")]
        events, code, _ = evaluate(pr(checks=checks))
        self.assertIsNone(code)
        self.assertEqual(events, [])

    def test_duplicate_names_collapse_to_worst(self):
        collapsed = pr_wait.collapse_checks([run("lint"), run("lint", "FAILURE"), run("lint", None, "IN_PROGRESS")])
        self.assertEqual([(c["name"], c["bucket"]) for c in collapsed], [("lint", "fail")])

    def test_status_context_states(self):
        collapsed = pr_wait.collapse_checks([context("ci/a", "SUCCESS"), context("ci/b", "ERROR")])
        self.assertEqual([c["bucket"] for c in collapsed], ["pass", "fail"])


class ReadyTest(unittest.TestCase):
    def test_unresolved_thread_blocks_ready(self):
        state = known("t:T1")
        events, code, _ = evaluate(pr(), threads=[thread("T1", "alice")], state=state)
        self.assertEqual(code, 1)
        self.assertEqual(events, ["UNRESOLVED @alice src/app.py:12: nit here"])

    def test_unresolved_thread_does_not_block_green(self):
        events, code, _ = evaluate(pr(), threads=[thread("T1", "alice")], state=known("t:T1"), until="green")
        self.assertEqual((events, code), (["GREEN"], 0))

    def test_resolved_thread_does_not_block(self):
        _, code, _ = evaluate(pr(), threads=[thread("T1", "alice", resolved=True)], state=known("t:T1"))
        self.assertEqual(code, 0)

    def test_behind_blocks_ready(self):
        events, code, _ = evaluate(pr(merge="BEHIND"))
        self.assertEqual((events, code), (["BEHIND"], 1))

    def test_dirty_reports_conflict(self):
        events, code, _ = evaluate(pr(merge="DIRTY"))
        self.assertEqual((events, code), (["CONFLICT"], 1))

    def test_draft_blocks_ready_once_green(self):
        events, code, _ = evaluate(pr(draft=True))
        self.assertEqual((events, code), (["DRAFT"], 1))

    def test_draft_waits_while_checks_pending(self):
        _, code, _ = evaluate(pr(draft=True, checks=[run("test", None, "QUEUED")]))
        self.assertIsNone(code)


class TerminalStateTest(unittest.TestCase):
    def test_merged_exits_zero(self):
        events, code, _ = evaluate(pr(state="MERGED", checks=[run("lint", "FAILURE")]))
        self.assertEqual((events, code), (["MERGED"], 0))

    def test_closed_needs_action(self):
        events, code, _ = evaluate(pr(state="CLOSED"))
        self.assertEqual((events, code), (["CLOSED"], 1))


class ItemsTest(unittest.TestCase):
    def test_first_run_baselines_existing_items(self):
        raw = pr(comments=[comment("C1", "alice")], reviews=[review("R1", "bob", "CHANGES_REQUESTED", "fix it")])
        events, code, state = evaluate(raw, threads=[thread("T1", "carol", resolved=True)], state=None)
        self.assertEqual((events, code), (["READY"], 0))
        self.assertEqual(state["seen"], ["c:C1", "r:R1", "t:T1"])

    def test_new_comment_from_another_user_needs_action(self):
        raw = pr(comments=[comment("C1", "alice"), comment("C2", "bob", "please  rename\nthis")])
        events, code, state = evaluate(raw, state=known("c:C1"))
        self.assertEqual(code, 1)
        self.assertEqual(events, ["COMMENT @bob: please rename this"])
        self.assertIn("c:C2", state["seen"])

    def test_seen_comment_is_not_reported_again(self):
        raw = pr(comments=[comment("C2", "bob")])
        _, _, state = evaluate(raw, state=known())
        events, code, _ = evaluate(raw, state=state)
        self.assertEqual((events, code), (["READY"], 0))

    def test_new_review_and_thread(self):
        raw = pr(reviews=[review("R1", "bob", "CHANGES_REQUESTED", "needs work")])
        events, code, _ = evaluate(raw, threads=[thread("T1", "coderabbitai[bot]")])
        self.assertEqual(code, 1)
        self.assertEqual(events, [
            "REVIEW @bob CHANGES_REQUESTED: needs work",
            "COMMENT @coderabbitai[bot] (review comment) src/app.py:12: nit here",
        ])

    def test_bodiless_commented_review_is_not_news(self):
        events, code, state = evaluate(pr(reviews=[review("R1", "bob", "COMMENTED")]))
        self.assertEqual((events, code), (["READY"], 0))
        self.assertIn("r:R1", state["seen"])

    def test_bodiless_approval_is_news(self):
        events, code, _ = evaluate(pr(reviews=[review("R1", "bob", "APPROVED")]))
        self.assertEqual((events, code), (["REVIEW @bob APPROVED"], 1))

    def test_own_items_are_skipped(self):
        raw = pr(comments=[comment("C1", "Me")], reviews=[review("R1", "me", "COMMENTED", "done")])
        events, code, state = evaluate(raw)
        self.assertEqual((events, code), (["READY"], 0))
        self.assertEqual(state["seen"], ["c:C1", "r:R1"])

    def test_status_bot_comments_are_skipped(self):
        raw = pr(comments=[comment("C1", "github-actions[bot]"), comment("C2", "vercel"), comment("C3", "netlify[bot]")])
        events, code, _ = evaluate(raw)
        self.assertEqual((events, code), (["READY"], 0))

    def test_new_thread_not_double_reported_as_unresolved(self):
        events, code, _ = evaluate(pr(), threads=[thread("T1", "alice")])
        self.assertEqual(code, 1)
        self.assertEqual(len(events), 1)
        self.assertTrue(events[0].startswith("COMMENT @alice (review comment)"))

    def test_stale_state_rebaselines(self):
        raw = pr(comments=[comment("C1", "alice"), comment("C2", "bob")])
        old = {"version": pr_wait.STATE_VERSION, "updated": NOW - pr_wait.STALE_SECONDS - 1, "seen": ["c:C1"]}
        events, code, state = evaluate(raw, state=old)
        self.assertEqual((events, code), (["READY"], 0))
        self.assertEqual(state["seen"], ["c:C1", "c:C2"])
        self.assertEqual(state["updated"], NOW)

    def test_wrong_version_rebaselines(self):
        raw = pr(comments=[comment("C1", "alice")])
        events, _, _ = evaluate(raw, state={"version": 0, "updated": NOW, "seen": []})
        self.assertEqual(events, ["READY"])

    def test_snippet_strips_html_comments_and_truncates(self):
        body = "<!-- hidden -->" + "word " * 50
        text = pr_wait.snippet(body)
        self.assertNotIn("hidden", text)
        self.assertEqual(len(text), pr_wait.SNIPPET)
        self.assertTrue(text.endswith("..."))


class ParseTargetTest(unittest.TestCase):
    def test_number(self):
        self.assertEqual(pr_wait.parse_target("12", None), (None, 12))
        self.assertEqual(pr_wait.parse_target("#12", "o/r"), ("o/r", 12))

    def test_url(self):
        url = "https://github.com/travissaylor/skills/pull/12/files"
        self.assertEqual(pr_wait.parse_target(url, None), ("travissaylor/skills", 12))
        self.assertEqual(pr_wait.parse_target(url, "TravisSaylor/Skills"), ("travissaylor/skills", 12))

    def test_url_repo_mismatch(self):
        with self.assertRaises(pr_wait.UsageError):
            pr_wait.parse_target("https://github.com/a/b/pull/3", "c/d")

    def test_bad_input(self):
        for raw in ("abc", "0", "", "12x"):
            with self.assertRaises(pr_wait.UsageError):
                pr_wait.parse_target(raw, None)
        with self.assertRaises(pr_wait.UsageError):
            pr_wait.parse_target("12", "not-a-repo")


class MainLoopTest(unittest.TestCase):
    """Drive main() with fetching stubbed out, to cover retries, timeout, and state files."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patches = [
            mock.patch.object(pr_wait, "STATE_DIR", Path(self.tmp.name)),
            mock.patch.object(pr_wait.time, "sleep", lambda s: None),
            mock.patch.object(pr_wait, "gh", lambda args: "me\n"),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def main(self, fetch, *args):
        with mock.patch.object(pr_wait, "fetch_snapshot", fetch):
            return pr_wait.main(["5", "--repo", "o/r", *args])

    def test_transient_failures_then_give_up(self):
        calls = []

        def fetch(repo, number):
            calls.append(1)
            raise pr_wait.GhError("HTTP 502: bad gateway", transient=True)

        self.assertEqual(self.main(fetch, "--timeout", "999"), 2)
        self.assertEqual(len(calls), pr_wait.MAX_FAILURES)

    def test_permanent_failure_exits_two_at_once(self):
        def fetch(repo, number):
            raise pr_wait.GhError("Could not resolve to a PullRequest", transient=False)

        self.assertEqual(self.main(fetch), 2)

    def test_timeout_exits_three_and_keeps_state(self):
        snapshot = pr_wait.normalize(pr(checks=[run("test", None, "QUEUED")], comments=[comment("C1", "alice")]), [])
        self.assertEqual(self.main(lambda r, n: snapshot, "--timeout", "0"), 3)
        saved = json.loads((Path(self.tmp.name) / "o__r__5.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["seen"], ["c:C1"])

    def test_bad_interval(self):
        self.assertEqual(self.main(lambda r, n: None, "--interval", "0"), 2)


if __name__ == "__main__":
    unittest.main()
