---
name: review-loop
description: Has a second model review a change in a short loop until it approves or the round budget runs out, using the cheapest reviewer that fits the risk. Use when the user says "review loop", "sol loop", "get this reviewed", or "have another model check this", and as the review step of full-stop and full-send.
---

# Review loop

Get a second model to read a change before it ships, without burning a small subscription or growing the diff to please the reviewer. The reviewer finds real bugs. You decide what is real, make the smallest fix, and stop.

## Settings

Read `~/.config/pr-workflow/settings.md` if it exists. It names the reviewer models, effort levels, and any extra risk triggers. When it is missing, use the defaults in this file. To create it, copy [settings-template.md](settings-template.md). The user's words in the current request override both.

## Pick the reviewer

The reviewer is never the session that wrote the code. Pick the first tier that fits.

| Tier | When | Reviewer |
|---|---|---|
| **1. Default** | Every review unless tier 2 applies | One fresh Claude reviewer at medium effort. If you are Claude, a new subagent that did not see this conversation. If you are Codex or Antigravity, a Claude reviewer reached as below. |
| **2. Second provider** | The user asks for another provider, or the diff touches auth, permissions, secrets, payments, data deletion, migrations, or concurrency | One reviewer from Codex or Gemini, whichever you judge fits the change better and did not write it. |

For tier 2, pick one provider, not both, and say why in one line in the report. If the one you picked fails on auth, quota, or rate limits, use the other once. If both fail, fall back to tier 1 and say so. Never upgrade to tier 2 just because tier 1 found something.

### How to reach the reviewer

The reviewer is read-only. Match the route to the reviewer's provider, not yours. First match wins:

1. **Inside T3 Code**, from any agent: `delegate_task` with the provider and model from settings, read-only, and the brief below as the task.
2. **The reviewer's provider is the same as yours:**
   - In Claude Code, an Agent tool call with a fresh general-purpose subagent.
   - In Codex, ask for one subagent with the brief.
   - In Antigravity, one `invoke_subagent` call with the `self` agent.
3. **The reviewer's provider differs from yours, outside T3:** run its CLI in the foreground from the repo root with the brief in a file:
   - Claude: `claude -p --allowedTools "Read,Grep,Glob,Bash(git diff:*),Bash(git log:*),Bash(git show:*),Bash(git status:*)" < brief.md`
   - Codex: `codex exec -s read-only -C <repo> -c model_reasoning_effort="medium" - < brief.md`, adding `-m <model>` when settings name one.
   - Antigravity (agy): `agy --print "$(cat brief.md)" --add-dir <repo> --mode plan`, adding `--model <model>` when settings name one. Plan mode is not a sandbox, so run `git status --porcelain` before and after and restore anything it touched.

If no route works, say so and stop. Do not review your own code and call it a second opinion.

## 1. Scope

1. Run `git status --short`. Keep unrelated changes out of the brief. If they overlap the change, stop and ask.
2. Find the base: `git fetch origin`, then `git merge-base HEAD origin/<default-branch>`. Use `HEAD` when the change is uncommitted only.
3. Run the repo's relevant checks and note the results.
4. Record `git diff --shortstat <base>` as the starting size.

## 2. Brief

Send this in round 1, filled in:

```
Review only. Do not edit files, commit, push, comment on PRs, or start subagents.
Repo: <absolute path>
Base: <sha>. Read the change with `git diff <base>` plus untracked files from `git status --short`.
Intent: <one or two sentences, in the user's terms>
Out of scope: <anything unrelated in the tree>
Checks: <what ran and the result, including anything missing or already failing>

Read the surrounding code, not just the diff. Report real bugs, broken callers, and mismatches with the intent.
Every finding must name a concrete failure: the input or state, and the wrong result it produces. A finding without one is a nit.
Flag code the change does not need: guards, options, helpers, or tests that could be deleted or folded.
Do not ask for tests of rare edge cases, style changes, or polish. Ask for a test only if you name the realistic regression it catches and why existing checks miss it.
Report at most 5 findings, most severe first.

Severity: blocker (the intent is broken), should (a real bug callers will hit), nit (everything else).
Reply format:
VERDICT: APPROVE or CHANGES
R1 [blocker|should|nit] <file>:<line> <issue>. Failure: <input or state> -> <wrong result>. Fix: <smallest fix>
```

A reply with only nits is an approval, whatever its verdict line says.

## 3. Handle findings

Check every finding against the code yourself before acting. The reviewer's label is a claim, not a fact.

- **Real:** make the smallest fix that removes the failure. Prefer deleting or narrowing code over adding helpers, options, or caches. Prove the fix. Keep a new test only if it clears the repo's testing bar.
- **Wrong:** note the evidence that refutes it, as `file:line`, a command, or its output.
- **Nit or out of scope:** decline in one line and list it as a possible follow-up.

Then rerun the checks and `git diff --shortstat <base>`. If review fixes grew the diff by more than about 20% over the starting size, stop and ask the user before doing more.

## 4. More rounds

Run another round only if a blocker or should is still open, or behavior code changed since the last round. The budget is 2 rounds for every tier. A tier 2 reviewer gets its second round only for an open blocker. Go past 2 rounds only when the user asks.

Each later round gets the original brief, what you fixed or disputed with evidence, and `git diff` since the last round. Ask the reviewer to mark each earlier ID `resolved` or `still open: <reason>` and to read only the changed code and open findings. Reuse the same reviewer session when your route allows it.

## 5. Finish

- **Approved:** no open blocker or should on the current diff.
- **Out of rounds or stuck:** give each side in two lines and let the user decide. Running out of rounds is not approval.

Do not push during the loop. Push afterwards only if the user or a calling skill asked for it.

Report in a few lines: tier, reviewer model and why, rounds, diff size before and after, what changed, what you declined, and whether you pushed. When the change has a PR, add one line to its description above the model attribution line: `Reviewed with review-loop: <N> rounds, <reviewer model>. Verdict: <approved | unresolved>.`
