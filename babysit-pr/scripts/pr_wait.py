#!/usr/bin/env python3
"""pr_wait: block until a GitHub pull request needs attention, then report it.

    python3 pr_wait.py <pr> [--repo owner/name] [--until green|ready]
                       [--interval 30] [--timeout 540]

<pr> is a PR number or URL. Without --repo, the repo comes from the URL or from
the checkout in the current directory. The script polls with `gh` every
--interval seconds and returns as soon as there is something to report.

--until
  green   every check on the head commit finished and none failed. A PR with
          no checks is green at once.
  ready   green, not a draft, no unresolved review thread, and the branch is
          neither behind its base nor in conflict (default).

Exit codes
  0  the --until condition holds, or the PR merged
  1  needs action: a check failed, someone else commented or reviewed, the
     branch is BEHIND or conflicts, the PR closed, or (once green) the PR is a
     draft or has unresolved review threads
  2  bad input, unknown PR, or gh kept failing
  3  timeout with nothing new. Run it again.

Stdout carries only event lines, one per event, each starting with a tag:
CHECK_FAILED, CHECKS_DONE, COMMENT, REVIEW, UNRESOLVED, DRAFT, BEHIND,
CONFLICT, MERGED, CLOSED, GREEN, READY. Progress and retries go to stderr.

Comments, reviews, and review threads are reported once. The ids already seen
live in ~/.local/state/pr-wait/<owner>__<repo>__<n>.json, so a run after exit 3
still reports what arrived between runs. The first run for a PR, or a run after
six idle hours, records what exists and reports only what comes after. Items by
the gh user are never reported, nor are top-level comments from CI and deploy
bots, whose news the checks already carry.

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

STATE_DIR = Path.home() / ".local" / "state" / "pr-wait"
STATE_VERSION = 1
STALE_SECONDS = 6 * 3600
MAX_FAILURES = 5
SNIPPET = 100
STATUS_BOTS = ("github-actions", "vercel", "netlify")

TRANSIENT_RE = re.compile(
    r"HTTP (5\d\d|429)|rate limit|timed? ?out|connection (reset|refused)|EOF|"
    r"temporar|could not resolve host|TLS handshake|Something went wrong",
    re.IGNORECASE,
)
URL_RE = re.compile(r"github\.com/([^/\s]+/[^/\s]+)/pull/(\d+)")
REPO_RE = re.compile(r"^[\w.-]+/[\w.-]+$")

# Worst first when two runs share a check name.
RANK = {"fail": 4, "cancel": 3, "pending": 2, "pass": 1, "skip": 0}
RUN_CONCLUSIONS = {
    "SUCCESS": "pass",
    "NEUTRAL": "pass",
    "SKIPPED": "skip",
    "CANCELLED": "cancel",
}
CONTEXT_STATES = {
    "SUCCESS": "pass",
    "FAILURE": "fail",
    "ERROR": "fail",
    "PENDING": "pending",
    "EXPECTED": "pending",
}

THREADS_QUERY = """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100) {
        nodes {
          id
          isResolved
          path
          line
          comments(first: 1) { nodes { author { login } body } }
        }
      }
    }
  }
}
"""


class GhError(Exception):
    def __init__(self, message: str, transient: bool) -> None:
        super().__init__(message)
        self.transient = transient


class UsageError(Exception):
    pass


def log(message: str) -> None:
    print(f"pr_wait: {message}", file=sys.stderr, flush=True)


# --- pure helpers -------------------------------------------------------------


def parse_target(raw: str, repo: Optional[str]) -> tuple:
    """Return (repo or None, number) from a PR number, #number, or URL."""
    raw = raw.strip()
    if repo is not None and not REPO_RE.match(repo):
        raise UsageError(f"--repo must look like owner/name, got {repo!r}")
    match = URL_RE.search(raw)
    if match:
        url_repo, number = match.group(1), int(match.group(2))
        if repo and repo.lower() != url_repo.lower():
            raise UsageError(f"--repo {repo} disagrees with the URL's repo {url_repo}")
        return url_repo, number
    digits = raw[1:] if raw.startswith("#") else raw
    if digits.isdigit() and int(digits) > 0:
        return repo, int(digits)
    raise UsageError(f"not a PR number or URL: {raw!r}")


def login_of(node: Any) -> str:
    author = node.get("author") if isinstance(node, dict) else None
    if isinstance(author, dict):
        return str(author.get("login") or "")
    return ""


def is_status_bot(login: str) -> bool:
    name = login.lower()
    if name.endswith("[bot]"):
        name = name[: -len("[bot]")]
    return any(name == bot or name.startswith(bot + "-") for bot in STATUS_BOTS)


def snippet(body: str) -> str:
    text = re.sub(r"<!--.*?-->", " ", body or "", flags=re.DOTALL)
    text = " ".join(text.split())
    if len(text) > SNIPPET:
        text = text[: SNIPPET - 3] + "..."
    return text


def check_bucket(entry: dict) -> tuple:
    """Return (name, bucket, url) for one statusCheckRollup entry."""
    if entry.get("__typename") == "StatusContext" or "context" in entry:
        name = entry.get("context") or "status"
        bucket = CONTEXT_STATES.get(str(entry.get("state") or "").upper(), "pending")
        return name, bucket, entry.get("targetUrl") or ""
    name = entry.get("name") or "check"
    # A run with no conclusion yet is queued or in progress.
    conclusion = str(entry.get("conclusion") or "").upper()
    bucket = RUN_CONCLUSIONS.get(conclusion, "fail") if conclusion else "pending"
    return name, bucket, entry.get("detailsUrl") or ""


def collapse_checks(rollup: list) -> list:
    """One entry per check name, keeping the worst result."""
    worst: dict = {}
    for entry in rollup or []:
        if not isinstance(entry, dict):
            continue
        name, bucket, url = check_bucket(entry)
        old = worst.get(name)
        if old is None or RANK[bucket] > RANK[old["bucket"]]:
            worst[name] = {"name": name, "bucket": bucket, "url": url}
    return [worst[name] for name in sorted(worst)]


def normalize(pr: dict, threads: list) -> dict:
    """Turn `gh pr view` JSON and review thread nodes into one snapshot."""
    items = []
    for comment in pr.get("comments") or []:
        items.append({
            "id": f"c:{comment.get('id')}",
            "kind": "comment",
            "author": login_of(comment),
            "body": comment.get("body") or "",
        })
    for review in pr.get("reviews") or []:
        items.append({
            "id": f"r:{review.get('id')}",
            "kind": "review",
            "author": login_of(review),
            "body": review.get("body") or "",
            "state": str(review.get("state") or ""),
        })
    thread_list = []
    for thread in threads or []:
        if not isinstance(thread, dict):
            continue
        first = ((thread.get("comments") or {}).get("nodes") or [{}])[0] or {}
        entry = {
            "id": f"t:{thread.get('id')}",
            "kind": "thread",
            "author": login_of(first),
            "body": first.get("body") or "",
            "path": thread.get("path") or "",
            "line": thread.get("line"),
            "resolved": bool(thread.get("isResolved")),
        }
        items.append(entry)
        thread_list.append(entry)
    return {
        "state": str(pr.get("state") or "").upper(),
        "draft": bool(pr.get("isDraft")),
        "merge": str(pr.get("mergeStateStatus") or "").upper(),
        "head": str(pr.get("headRefOid") or ""),
        "checks": collapse_checks(pr.get("statusCheckRollup") or []),
        "items": items,
        "threads": thread_list,
    }


def where(item: dict) -> str:
    if item.get("path"):
        line = item.get("line")
        return f"{item['path']}:{line}" if line else item["path"]
    return "?"


def describe(item: dict) -> Optional[str]:
    """The event line for a new item, or None when it is not news."""
    who = f"@{item['author'] or 'ghost'}"
    text = snippet(item["body"])
    if item["kind"] == "comment":
        return f"COMMENT {who}: {text}"
    if item["kind"] == "thread":
        return f"COMMENT {who} (review comment) {where(item)}: {text}"
    state = item.get("state") or "COMMENTED"
    # A bodiless COMMENTED review only wraps inline comments, reported as threads.
    if state == "COMMENTED" and not text:
        return None
    return f"REVIEW {who} {state}: {text}" if text else f"REVIEW {who} {state}"


def fresh_state(now: float) -> dict:
    return {"version": STATE_VERSION, "updated": now, "seen": []}


def evaluate(snapshot: dict, state: Optional[dict], until: str, me: str, now: float) -> tuple:
    """Decide what to report for one poll.

    Returns (events, exit code or None to keep waiting, new state). Pure: no I/O.
    """
    stale = (
        not isinstance(state, dict)
        or state.get("version") != STATE_VERSION
        or now - float(state.get("updated") or 0) > STALE_SECONDS
    )
    seen = set() if stale else set(state.get("seen") or [])
    new_state = {"version": STATE_VERSION, "updated": now}
    events: list = []
    action = False

    new_ids = set()
    for item in snapshot["items"]:
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        if stale:
            continue
        if me and item["author"].lower() == me.lower():
            continue
        if item["kind"] == "comment" and is_status_bot(item["author"]):
            continue
        line = describe(item)
        if line:
            events.append(line)
            new_ids.add(item["id"])
            action = True
    new_state["seen"] = sorted(seen)

    if snapshot["state"] == "MERGED":
        return events + ["MERGED"], 0, new_state
    if snapshot["state"] == "CLOSED":
        return events + ["CLOSED"], 1, new_state

    checks = snapshot["checks"]
    failed = [c for c in checks if c["bucket"] in ("fail", "cancel")]
    pending = [c for c in checks if c["bucket"] == "pending"]
    for check in failed:
        events.append(f"CHECK_FAILED {check['name']} {check['url']}".rstrip())
        action = True

    if snapshot["merge"] == "DIRTY":
        events.append("CONFLICT")
        action = True
    elif snapshot["merge"] == "BEHIND":
        events.append("BEHIND")
        action = True

    green = not failed and not pending
    if green and until == "ready" and not action:
        for thread in snapshot["threads"]:
            if not thread["resolved"] and thread["id"] not in new_ids:
                who = f"@{thread['author'] or 'ghost'}"
                events.append(f"UNRESOLVED {who} {where(thread)}: {snippet(thread['body'])}")
                action = True
        if snapshot["draft"]:
            events.append("DRAFT")
            action = True

    if action:
        return events, 1, new_state
    if green:
        if checks:
            passed = sum(1 for c in checks if c["bucket"] in ("pass", "skip"))
            events.append(f"CHECKS_DONE {passed} passed, 0 failed on {snapshot['head'][:7]}")
        events.append("READY" if until == "ready" else "GREEN")
        return events, 0, new_state
    return events, None, new_state


def waiting_summary(snapshot: dict) -> str:
    pending = [c["name"] for c in snapshot["checks"] if c["bucket"] == "pending"]
    if pending:
        return f"waiting on {len(pending)} checks: {', '.join(pending[:5])}"
    return "waiting"


# --- gh and state I/O ---------------------------------------------------------


def gh(args: list) -> str:
    try:
        proc = subprocess.run(
            ["gh", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            timeout=60,
        )
    except FileNotFoundError:
        raise GhError("gh is not on PATH", transient=False)
    except subprocess.TimeoutExpired:
        raise GhError(f"gh {args[0]} timed out", transient=True)
    if proc.returncode != 0:
        message = (proc.stderr or proc.stdout or "").strip() or f"gh exited {proc.returncode}"
        raise GhError(message, transient=bool(TRANSIENT_RE.search(message)))
    return proc.stdout


def fetch_snapshot(repo: str, number: int) -> dict:
    fields = "state,isDraft,mergeStateStatus,headRefOid,statusCheckRollup,comments,reviews"
    pr = json.loads(gh(["pr", "view", str(number), "--repo", repo, "--json", fields]))
    owner, name = repo.split("/", 1)
    data = json.loads(gh([
        "api", "graphql",
        "-f", f"query={THREADS_QUERY}",
        "-f", f"owner={owner}",
        "-f", f"name={name}",
        "-F", f"number={number}",
    ]))
    threads = (
        (((data.get("data") or {}).get("repository") or {}).get("pullRequest") or {})
        .get("reviewThreads", {})
        .get("nodes")
    ) or []
    return normalize(pr, threads)


def state_path(repo: str, number: int) -> Path:
    owner, name = repo.split("/", 1)
    return STATE_DIR / f"{owner}__{name}__{number}.json"


def load_state(path: Path) -> Optional[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    os.replace(tmp, path)


def with_retries(call, failures: list):
    """Run call(). Count consecutive transient failures in failures[0]."""
    while True:
        try:
            result = call()
            failures[0] = 0
            return result
        except GhError as err:
            if not err.transient:
                raise
            failures[0] += 1
            log(f"gh failed ({failures[0]}/{MAX_FAILURES}): {err}")
            if failures[0] >= MAX_FAILURES:
                raise
            return None


def main(argv: Optional[list] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(prog="pr_wait.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("pr")
    parser.add_argument("--repo")
    parser.add_argument("--until", choices=("green", "ready"), default="ready")
    parser.add_argument("--interval", type=int, default=30)
    parser.add_argument("--timeout", type=int, default=540)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code == 0 else 2
    if args.interval < 1 or args.timeout < 0:
        log("--interval must be at least 1 and --timeout at least 0")
        return 2

    try:
        repo, number = parse_target(args.pr, args.repo)
        if repo is None:
            repo = json.loads(gh(["repo", "view", "--json", "nameWithOwner"]))["nameWithOwner"]
        me = gh(["api", "user", "--jq", ".login"]).strip()
    except UsageError as err:
        log(str(err))
        return 2
    except (GhError, ValueError, KeyError) as err:
        log(f"cannot resolve the PR or the gh user: {err}")
        return 2

    path = state_path(repo, number)
    state = load_state(path)
    deadline = time.monotonic() + args.timeout
    failures = [0]
    while True:
        try:
            snapshot = with_retries(lambda: fetch_snapshot(repo, number), failures)
        except GhError as err:
            log(f"giving up: {err}")
            return 2
        except ValueError as err:
            log(f"gh returned unreadable JSON: {err}")
            return 2
        if snapshot is not None:
            events, code, state = evaluate(snapshot, state, args.until, me, time.time())
            save_state(path, state)
            for line in events:
                print(line, flush=True)
            if code is not None:
                return code
            log(waiting_summary(snapshot))
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            log("timeout with nothing new, run again")
            return 3
        time.sleep(min(args.interval, remaining))


if __name__ == "__main__":
    sys.exit(main())
