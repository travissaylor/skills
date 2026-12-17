#!/usr/bin/env python3
"""Fixture test for mine-transcripts.py + verify-findings.py. Run after any edit to either:
    python3 test_mine_transcripts.py
Each assertion pins a bug the first version had or a signal the audit depends on."""
import re
import json, os, subprocess, sys, tempfile
from pathlib import Path

# the scripts use the platform default encoding; on Windows (cp1252) they crash on "→". Run everything in UTF-8 mode.
os.environ["PYTHONUTF8"] = "1"  # unconditional: the miner subprocesses need it even when this run already has -X utf8
if not sys.flags.utf8_mode:
    sys.exit(subprocess.run([sys.executable, "-X", "utf8", __file__, *sys.argv[1:]]).returncode)

HERE = Path(__file__).parent
tmp = Path(tempfile.mkdtemp())
proj = tmp / "projects" / "-Users-x-projects-demo"
(proj / "memory").mkdir(parents=True)
U = dict(input_tokens=10, output_tokens=100, cache_creation_input_tokens=1000, cache_read_input_tokens=5000)


def rec(t, ts, **kw): return dict(type=t, timestamp=f"2026-09-20T10:{ts:02d}:00Z", version="9.9.9", **kw)
def user(ts, text): return rec("user", ts, message=dict(role="user", content=text))
def asst(ts, mid, blocks, skill=None):
    r = rec("assistant", ts, message=dict(id=mid, model="claude-test", usage=U, content=blocks))
    if skill: r["attributionSkill"] = skill
    return r
def tool(tid, name, **inp): return dict(type="tool_use", id=tid, name=name, input=inp)
def result(ts, tid, text, err=False):
    return rec("user", ts, message=dict(role="user", content=[dict(type="tool_result", tool_use_id=tid, content=text, is_error=err)]))


sess = [
    # compaction summary first: it must not take turn 1
    user(0, "This session is being continued from a previous conversation that ran out of context. "
            "Summary: we reverted the wrong file."),
    user(0, "run the standup instead of the digest"),  # steer wording, but it is the first typed prompt
    # one API response split over three lines: usage must count once
    asst(1, "m1", [dict(type="text", text="Loading the skill.")], skill="standup"),
    asst(1, "m1", [tool("t1", "Bash", command="cd /x && notion-cli query --db 1")], skill="standup"),
    asst(1, "m1", [tool("t2", "Bash", command="sleep 60")], skill="standup"),
    result(2, "t1", "Exit code 1\nError: no such column: Date", err=True),
    result(2, "t2", ""),
    asst(3, "m2", [tool("t3", "Read", file_path="/x/big.ts")], skill="standup"),
    result(4, "t3", "x" * 40_000),
    asst(5, "m3", [dict(type="text", text="Done.")], skill="standup"),
    # delegated-task result between the skill and the steer: must not break the steer's skill attribution
    user(6, "Delegated task node:delegated-task:abc123 (Check the fix) [completed]:\nThe fix didn't work, still broken."),
    user(6, "that's not what I asked, the Daily is wrong"),
    asst(7, "m4", [tool("t4", "Agent", subagent_type="Explore", model="opus", description="look", prompt="p")]),
    asst(7, "m4", [tool("t5", "mcp__claude_ai_Notion__notion-fetch", id="p", include_transcript=True)]),
    result(8, "t5", "short"),
    result(8, "t4", "ok"),
    user(9, "[Request interrupted by user]"),
    user(9, "Context handoff (full_thread_summary):\nProvider context handoff. The earlier approach was wrong."),
    # flagged summary without the prefix; its quoted interrupt must not count as a real one
    dict(user(9, "Summary of the earlier work: the user hit [Request interrupted by user] and the wrong approach was reverted."),
         isCompactSummary=True),
    rec("brand-new-type", 10),
    # 2.1.32x request-logging records: known, so no drift
    *[rec(t, 10) for t in ("session-owner", "api-request", "api-request-shape", "api-request-blob", "tools-used")],
    # 2.1.4xx request-routing and data-flow records: known as well
    *[rec(t, 10) for t in ("api-request-route", "call-started", "data-flow-records", "data-flow-incomplete", "derived-from")],
]
(proj / "aaaaaaaa-0000-0000-0000-000000000000.jsonl").write_text("\n".join(json.dumps(r) for r in sess))
sub_dir = proj / "aaaaaaaa-0000-0000-0000-000000000000" / "subagents"; sub_dir.mkdir(parents=True)
(sub_dir / "agent-b1.jsonl").write_text(json.dumps(asst(8, "s1", [tool("st1", "Grep", pattern="x")])))
# second subagent: one error per fix metric
(sub_dir / "agent-b2.jsonl").write_text("\n".join(json.dumps(r) for r in [
    asst(8, "s2", [tool("st2", "mcp__claude_ai_Notion__notion-query-data-sources", data={})]),
    result(8, "st2", 'Failed to execute query: no such column: "Date"', err=True),
    asst(9, "s3", [tool("st3", "Read", file_path="/x/digest-01.md")]),
    result(9, "st3", "File content (41717 tokens) exceeds maximum allowed tokens (25000).", err=True),
    asst(9, "s4", [tool("st4", "Bash", command='AB="agent-browser --session x"; $AB open u')]),
    result(9, "st4", "(eval):1: command not found: agent-browser --session x", err=True),
    asst(9, "s5", [tool("st5", "mcp__claude_ai_Notion__notion-fetch", id="p", include_transcript=True)]),
    result(9, "st5", "y" * 40_000)]))
(sub_dir / "agent-b2.meta.json").write_text(json.dumps(dict(agentType="general-purpose", model="sonnet", description="mine")))
(sub_dir / "agent-b1.meta.json").write_text(json.dumps(dict(agentType="Explore", model="opus", description="look")))
# out-of-window session: must not leak into any count
old = [dict(user(0, "old"), timestamp="2026-09-01T10:00:00Z"), dict(asst(1, "o1", [tool("o1t", "Bash", command="psql -c 1")]), timestamp="2026-09-01T10:01:00Z")]
(proj / "bbbbbbbb-0000-0000-0000-000000000000.jsonl").write_text("\n".join(json.dumps(r) for r in old))
(proj / "memory" / "MEMORY.md").write_text("- [A](a.md) — a\n- [Gone](gone.md) — missing\n")
(proj / "memory" / "a.md").write_text("---\nname: a\n---\nx")
(proj / "memory" / "orphan.md").write_text("no frontmatter")

out = tmp / "out"
data = tmp / "data"; data.mkdir()
(data / "metrics.json").write_text(json.dumps([  # config-driven metrics, one per matcher kind
    dict(name="raw_psql", tool="Bash", family="psql"),
    dict(name="notion_no_such_column", tool="query-data-sources", error="no such column"),
    dict(name="read_over_cap", tool="Read", error="exceeds maximum allowed tokens"),
    dict(name="ab_var_split", tool="Bash", error="command not found: agent-browser --session"),
    dict(name="main_transcript_fetches", tool="notion-fetch", input='"include_transcript": true', main_only=True),
]))
(data / "fixes.json").write_text(json.dumps([
    dict(id="late-fix", shipped="2026-09-25", metric="tool_errors", baseline=99, better="lower"),
    # accepted at an earlier close-out and never shipped: once this entry crashed the fix check
    dict(id="pending-fix", shipped=None, accepted="2026-09-10", metric="interrupts", baseline=2, better="lower")]))
r = subprocess.run([sys.executable, HERE / "mine-transcripts.py", out, "--root", tmp / "projects", "--since", "2026-09-15", "--data", data],
                   capture_output=True, text=True)
assert r.returncode == 0, r.stderr
sig = json.loads((out / "signals.json").read_text()); m = sig["metrics"]; stats = (out / "stats.md").read_text()
digest = (out / "digest-01.md").read_text()
checks = {
    "fix shipped mid-window is flagged unmeasured": "FIX late-fix" in stats and "UNMEASURED" in stats,
    "fix with no ship date is reported as pending": "FIX pending-fix: PENDING since 2026-09-10" in stats,
    "unsampled run mines every session": sig["sampling"] == dict(max_digests=None, mined=1, of=1, sample_episodes=None, episodes_left_out=0)
        and sig["sessions"]["aaaaaaaa"]["mined"] and "Digests cover all 1 sessions. Episodes cover every session." in stats,
    "one session in window": m["sessions"] == 1,
    "out-of-window psql not counted": m.get("raw_psql", 0) == 0,
    "usage deduped by message.id (4 main-thread responses, not 6 lines)": sig["sessions"]["aaaaaaaa"]["tokens"]["output_tokens"] == 400,
    "tool calls = 5 main + 5 sub": m["tool_calls"] == 10,
    "error captured": m["tool_errors"] == 4 and "TOOL! Bash" in digest and "no such column" in digest,
    "blind sleep ≥30s": m["blind_sleeps_30s"] == 1,
    "skill attributed": sig["skills"]["standup"]["api_calls"] == 3 and sig["skills"]["standup"]["errors"] == 1,
    "steer after skill": sig["skills"]["standup"]["steer_after"] == ["aaaaaaaa"] and "USER[steer?]" in digest,
    "interrupt recorded": m["interrupts"] == 1,
    "subagent model from meta.json": m["subagent_opus"] == 1,
    "big result carried cost ranked": "big.ts" in stats.split("## Largest tool results")[1][:400],
    # floor-div by 1M once printed every row as 0.0M
    # digests run ~2 bytes/token; 90KB chunks overflowed Read's 25k-token cap
    "chunk default fits Read cap": int(re.search(r"default (\d+)KB", subprocess.run([sys.executable, HERE / "mine-transcripts.py", "--help"], capture_output=True, text=True).stdout.replace("\n", " ")).group(1)) * 1000 / 2 <= 25_000,
    # Bash "no such column" must not count; only the Notion tool's
    "fix metrics count their errors": m["notion_no_such_column"] == 1 and m["read_over_cap"] == 1 and m["ab_var_split"] == 1 and "notion_no_such_column" in sig["rates"],
    # sub-thread fetch and sub-thread big result must not count
    "main-thread bulk reads counted": m["main_transcript_fetches"] == 1 and m["main_big_results"] == 1,
    "carried cost nonzero": re.search(r"^\s+[1-9]\d*k carried\s+10k tok .*big\.ts", stats, re.M) is not None,
    "schema canary fires": "brand-new-type" in stats,
    "request-logging types are not drift": "unknown record types {'brand-new-type': 1}" in stats,
    "only the one real steer is counted": m["steer_candidates"] == 1,
    "compaction summary is not a steer": "continued from a previous conversation" not in stats and "CONTEXT[" in digest
        and not re.search(r"USER.*continued from a previous", digest),
    "delegated-task result is not a steer": "Delegated task node" not in stats and "CONTEXT[2026-09-20T10:06]: Delegated task node:" in digest
        and not re.search(r"USER.*Delegated task node", digest),
    "context handoff is not a steer": "Context handoff" not in stats and "CONTEXT[2026-09-20T10:09]: Context handoff (" in digest,
    "first typed prompt after a summary is still turn 1": not re.search(r"USER\[steer\?\].*instead of the digest", digest),
    "synthetic messages are not user messages": m["user_msgs"] == 2,
    "memory hygiene": all(x in stats for x in ("orphan.md` not in MEMORY.md", "orphan.md` has no frontmatter", "missing `gone.md`")),
    "episode grouped under skill": "## standup:" in (out / "episodes-01.md").read_text(),
}
(out / "findings").mkdir()
(out / "findings" / "t.md").write_text("### real\n> aaaaaaaa | Error: no such column: Date\n### fake\n> aaaaaaaa | this line was never in any transcript\n### sloppy\n> aaaaaaaa | Error: no such column: Date\n> aaaaaaaa (stats.md) | anything\n")
v = subprocess.run([sys.executable, HERE / "verify-findings.py", out], capture_output=True, text=True)
checks["verifier keeps real, drops fake"] = v.returncode == 1 and "OK           1 verified sessions  [t] real" in v.stdout and "UNSUPPORTED" in v.stdout and "PARTIAL      1 verified sessions  [t] sloppy" in v.stdout


# ---- sampling: five sessions, digests cut to 2KB so one session is larger than a digest file
proj2 = tmp / "projects2" / "-Users-x-projects-demo"; proj2.mkdir(parents=True)
def write(sid, records): (proj2 / f"{sid}-0000-0000-0000-000000000000.jsonl").write_text("\n".join(json.dumps(r) for r in records))
write("cccccccc", [user(0, "quiet question"), asst(1, "c1", [dict(type="text", text="Quiet answer.")])])
write("dddddddd", [user(2, "deploy the thing"),
                   *[x for n in range(3) for x in (asst(3 + n, f"d{n}", [tool(f"dt{n}", "Bash", command=f"deployctl push --try {n}")]),
                                                   result(3 + n, f"dt{n}", f"Exit code 1\nError: deploy target {n} refused the push", err=True))],
                   user(7, "that's wrong, you missed the staging target")])
big = rec("assistant", 9, message=dict(id="e1", model="claude-test", usage=dict(U, output_tokens=50_000), content=[dict(type="text", text="A long answer.")]))
write("eeeeeeee", [user(8, "write the long report"), big])
def bash_err(ts, tid, cmd, msg, skill=None):
    return [asst(ts, "m" + tid, [tool(tid, "Bash", command=cmd)], skill=skill), result(ts, tid, f"Exit code 1\nError: {msg}", err=True)]
write("gggggggg", [user(52, "deploy again"),
                   *bash_err(53, "g1", "deployctl push --try 9", "deploy target 9 refused the push"),  # the signature dddddddd hit
                   *bash_err(54, "g2", "quotactl check", "disk quota exceeded"),                       # one session, no skill
                   *bash_err(55, "g3", "kubectl apply -f x.yaml", "forbidden by policy", skill="deployer")])  # one session, a skill's turn
write("ffffffff", [user(10, "walk every module"), *[asst(11 + n, f"f{n}", [dict(type="text", text=f"Module {n:02d} reviewed: " + "detail " * 18)]) for n in range(40)]])
out2 = tmp / "out2"
def distill(*flags):
    r = subprocess.run([sys.executable, HERE / "mine-transcripts.py", out2, "--root", tmp / "projects2", "--since", "2026-09-15", "--chunk-kb", "2", *flags],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads((out2 / "signals.json").read_text()), (out2 / "stats.md").read_text(), sorted(out2.glob("digest-[0-9]*.md"))
sig2, stats2, files2 = distill()
(out2 / "findings").mkdir()
(out2 / "findings" / "t.md").write_text("### tail\n> ffffffff | Module 39 reviewed: detail detail detail\n")
v2 = subprocess.run([sys.executable, HERE / "verify-findings.py", out2], capture_output=True, text=True)
checks["a session larger than one digest is cut to fit"] = len(files2) >= 4 and all(len(f.read_text()) <= 2000 for f in files2) \
    and any("## SESSION ffffffff (cont.)" in f.read_text() for f in files2)
checks["verifier reads a quote from a continued block"] = v2.returncode == 0 and "OK" in v2.stdout
sig3, stats3, files3 = distill("--max-digests", "1")
S3 = sig3["sessions"]
checks["cap holds and stale digests are removed"] = len(files3) == 1 and len(files2) > 1
checks["cap keeps the troubled session, drops the quiet one"] = S3["dddddddd"]["mined"] and S3["dddddddd"]["digest"] == 1 \
    and not S3["cccccccc"]["mined"] and S3["cccccccc"]["digest"] is None and "SESSION cccccccc" not in files3[0].read_text()
checks["capped run still counts every session"] = sig3["metrics"] == sig2["metrics"] and sig3["metrics"]["sessions"] == 5 \
    and sig3["sampling"]["of"] == 5 and 1 <= sig3["sampling"]["mined"] < 5 and f"Digests cover {sig3['sampling']['mined']} of 5 sessions" in stats3
ep3 = "".join(f.read_text() for f in sorted(out2.glob("episodes-*.md")))
checks["a digest cap leaves the episodes whole"] = S3["dddddddd"]["trouble"] == 8 and sig3["sampling"]["episodes_left_out"] == 0 \
    and "## (no skill): 6 episodes in 2 sessions" in ep3 and "### gggggggg" in ep3
sig4, stats4, _ = distill("--sample-episodes", "2")
ep4 = "".join(f.read_text() for f in sorted(out2.glob("episodes-*.md")))
# kept: one refused push from each session and the steer. Left out: the two repeats in dddddddd and the one-session quota error.
checks["episode sample keeps one per session per signature"] = sig4["sampling"]["episodes_left_out"] == 3 \
    and "## (no skill): 3 episodes in 2 sessions" in ep4 and "3 more left out (--sample-episodes 2)" in ep4 and "3 left out" in stats4
checks["episode sample keeps steers and one-off errors in a skill's turn"] = "USER[steer?]" in ep4 and "## deployer: 1 episodes in 1 sessions" in ep4 \
    and ep4.split("## deployer")[0].count("### gggggggg") == 1 and sig4["metrics"] == sig2["metrics"]

bad = [k for k, ok in checks.items() if not ok]
for k, ok in checks.items(): print(("PASS " if ok else "FAIL ") + k)
sys.exit(1 if bad else 0)
