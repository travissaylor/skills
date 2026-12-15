---
name: conductor
description: Main-session orchestration for decomposable coding tasks. The main agent plans disjoint work units, fans out parallel executor subagents that edit the repo directly, adjudicates each unit's diff itself in-session, runs deterministic gates once per wave, and commits, looping until the whole plan lands. Use when the user says "conductor", or wants a sizable coding task decomposed and executed by parallel agents with fast in-session verification.
---

# Conductor: main-session plan → execute → adjudicate

You are the orchestrator. You plan, dispatch parallel executors as subagents, judge their diffs yourself, run the gates, and commit. There is no planner subagent, no adjudicator subagent, no integration subagent, no workflow engine, and no worktrees. That is what makes this fast. Quality comes from disjoint file ownership, acceptance checklists, skeptical diff review, and one full gate run per wave.

## Subagents in your agent

This skill runs in any agent that can start subagents. The steps below say "dispatch a subagent" and mean the row for the agent you are running in.

| Agent | Dispatch one executor | Run a wave at once | Model per unit |
|---|---|---|---|
| **Claude Code** | One Agent tool call with `subagent_type: general-purpose` | Send every Agent call of the wave in one message | The `model` parameter: `sonnet` for normal, `opus` for complex |
| **Codex** | Ask for one `worker` subagent per unit. Codex delegates when a skill's instructions request it | Request every subagent of the wave in the same turn | The configured subagent model, unless you name one when you spawn |
| **Antigravity** | One `invoke_subagent` call with the `self` agent and the `inherit` workspace | Issue every call of the wave together. Subagents run concurrently | Set in the subagent's definition: `inherit`, `flash`, or `pro`. Create one with `define_subagent` when a unit needs a different model |

If your agent is not in the table, use its subagent mechanism the same way: one fresh-context executor per unit, all started together. If it has none, use the `conductor-multi` skill, which launches executors as command-line processes.

## Preconditions

- Must be a git repository. The working tree must be CLEAN (`git status --porcelain` empty): executors edit the tree directly, and a dirty tree makes diff attribution impossible. If dirty, stop and ask the user to commit or stash first.
- Record the baseline: `git rev-parse HEAD` and the current branch. All diff review is against this baseline until commits start landing.
- Only YOU touch git. Executors are forbidden from running any git write command (add, commit, checkout, restore, stash, merge, rebase, worktree), because concurrent index writes race.
- You must be able to write to `.git`. A sandboxed session can be barred from it, as Codex is in its `workspace-write` sandbox. Check with `touch .git/conductor-probe && rm .git/conductor-probe`. If that fails, ask the user to approve git writes before you plan.

## Phase 1: plan (in-session)

If the user hasn't stated a goal, ask. Do not guess.

Orient first: read the project's docs if you haven't already this session (the README and the instruction files `AGENTS.md`, `CLAUDE.md`, and `GEMINI.md`, whichever exist), survey the code the task touches, and skim existing tests to know what test slices exist.

While orienting, build the **context pack**: for every file the task touches that is over ~300 lines, or that two or more units will read, keep the exact excerpts you read (symbol name + ±40 lines, with line numbers) in a scratch file `context-pack.md`. Executors start from zero and will otherwise each `cat` the same 1-3k-line service file. In one run, six executors each read the same service file in full. The pack is what stops that.

Detect the **gates** from the repo manifest, unless the user supplied them. Gates are the deterministic shell commands that must pass before work is committed: build, lint, typecheck, and test scripts, preferring a combined check script and skipping long e2e or integration suites. Gates are YOUR job to run, once per wave. Executors never run the full suite.

Derive a SHORT **constraints** list stamped into every executor prompt: the master goal itself, hard rules from the repo docs, and "match surrounding file style and conventions". Include any user-supplied constraints verbatim. A subagent may load a different instruction file than you did, or none, so copy every hard rule into the list instead of assuming the executor read it.

Break the task into **units** (coarse-grained, roughly 3–7). Each unit has:

- `id`: short kebab-case
- `title`
- `scope`: what to build and what NOT to touch
- `owned files`: the EXCLUSIVE file set it may create or edit
- `acceptance`: a concrete checklist verifiable by reading code or running checks
- `dependsOn`: unit ids that must land first (keep the graph shallow)
- `complexity`: `normal` (your agent's standard coding model) or `complex` (its strongest model, only if the unit genuinely needs it)
- `scoped checks`: the fastest deterministic commands relevant to that unit alone (a targeted test file, a cheap typecheck). Optional. Keep them fast.
- `context`: which context-pack excerpts this unit needs (by symbol). Every unit that touches a long file names at least one.

**Hard rule:** units running in the same wave MUST have disjoint owned-file sets. If two units need the same file, sequence them with `dependsOn` or merge them into one unit. A scoping mistake here is the failure mode of this whole architecture, so spend planning effort getting ownership right.

Do NOT include as units: browser or E2E verification, DB reseeding, deployments, or PR creation. Those happen outside this skill.

Track progress with a unit table in your messages: one line per unit with its current status, reposted as verdicts land, so the user can follow along.

## Phase 2: execute a wave (parallel subagents)

A wave is every remaining unit whose `dependsOn` are all landed or dropped.

Dispatch the wave as **one batch, one subagent per unit**, with the model each unit's complexity calls for. Start them together, the way the table above gives for your agent. Executors started one after another run in series, and running them at once is the whole point.

**Waiting on the wave:** do nothing until each executor reports back. Never `sleep`, never `until … pgrep` loops, never `cat` a task output file. If you need a machine condition (port, file, process), wait on it with one bounded command or your agent's background-task monitor, and always set a timeout.

Each executor starts with zero context. The prompt must be self-contained:

- The overall task (context only, build ONLY your unit).
- The unit: title, scope, the exact owned-file list, the acceptance checklist.
- The constraints list, verbatim.
- **The unit's context-pack excerpts, inline** (paths, line numbers, the code you already read), ≤ ~150 lines per unit. Then the rule: "Trust these excerpts. For anything else, `grep -n` for the symbol and read ±40 lines. Never read a file over 300 lines in full."
- Retry notes from a previous attempt, if any (see Phase 3).
- Rules, verbatim:
  - "Edit ONLY the files in your owned-file list. Other agents own other files. Touching theirs corrupts the run."
  - "Run NO git commands of any kind. The orchestrator owns git."
  - "Do not run dev servers, browsers, docker, deployments, database writes, or long e2e or integration suites."
- Run only the unit's scoped checks (if any) and fix failures you caused.
- Report a tight structured summary: files changed (paths only), status of each acceptance item, scoped check results (pass or fail, with trimmed failure output), and blockers. No diffs, no file contents.

## Phase 3: adjudicate (in-session, per unit)

You grade every unit yourself. Be skeptical: a "done" claim with a vague change list or failing scoped checks is a red flag.

For each unit in the wave:

1. **Verify the footprint.** `git status --porcelain` plus `git diff --stat -- <owned files>`: the changed files must match the report, and nothing outside the unit's ownership may be touched. Out-of-scope edits: restore the stray files with `git checkout -- <stray files>`, delete stray untracked files, and note it in the retry.
2. **Spot-read the diff** of load-bearing files (`git diff -- <file>`. `git diff` shows nothing for new files, so read those directly). Check the acceptance items the gates cannot verify: intent, constraint adherence, semantic drift from the overall task. Use `--stat` first and read full diffs only where needed, to keep your context lean.
3. **Verdict:**
   - **pass**: proceeds to gating.
   - **retry**: fixable. Write concrete fix notes. The retry executor fixes the existing attempt IN PLACE (its edits stay in the tree). Do not discard work, because incremental fixes are a key speed win. Only restore the files first if the attempt is unsalvageable.
   - **drop**: not worth doing. Restore its owned files with `git checkout -- <owned files>` (and delete files it created).
   - **replan**: the unit's plan itself is wrong. Revise the remaining plan yourself, in-session, keeping ids stable where scope is unchanged and ownership disjoint.

Dispatch all retries for the wave in one parallel message, re-adjudicate, and repeat until every unit in the wave is pass or dropped. **Max 3 attempts per unit**, then drop it with an explanation.

## Phase 4: gate, fix, commit (per wave)

Only when every unit in the wave is pass or dropped (dropped files restored):

1. Run the full gate suite once in the shell.
2. On failure: if the fix is trivial (an import, a format run, an adjacent-edit seam between two units), fix it inline yourself, which is faster than a retry round-trip. Otherwise attribute the failure to a unit and dispatch a retry with the failing output (counts toward its 3 attempts). Re-run the failed gate after fixing.
3. Commit per unit, in dependency order: `git add <owned files>` then commit with a descriptive message. End it with the co-author trailer your own agent normally adds to commits. Never write a trailer that names a different agent.

   Per-unit commits keep attribution clean and make any later revert surgical. Fold your own inline gate fixes into the responsible unit's commit.

## Loop

Repeat Phases 2–4 until all units land or drop. If a round produces no runnable units, report the dependency deadlock and stop.

## Final report

Summarize: what landed (unit → commit), what was dropped or unfinished and why, and the final gate status. This skill does not push, open PRs, or run browser or E2E verification. Offer those as follow-ups.

## Tradeoffs

Fast by design: no worktrees, so no per-worktree dependency installs and no merge step. Planning, adjudication, and integration happen in the main session. One full gate run per wave replaces one per executor. Retries fix work in place instead of starting fresh. The orchestrator hot-fixes trivial gate failures directly. The cost is no hard isolation: executors edit the shared tree and are trusted to respect their owned-file lists, and gates run against the combined wave rather than each unit in a pristine tree. If a task truly needs per-unit isolation, give each executor its own git worktree (`git worktree add`, or your agent's built-in worktree isolation for subagents) and merge manually.
