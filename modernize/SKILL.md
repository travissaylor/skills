---
name: modernize
description: Brings an old PR or branch up to date with its base and decides honestly whether it should still exist, reporting MODERNIZE, REWORK, or CLOSE. Use when asked to rebase an old PR, update a stale branch, or "modernize".
---

# Modernize

Update the idea, not just the branch. A clean rebase does not prove the PR still belongs.

## Guardrails

- Work in a disposable worktree (`git worktree add`) if the current checkout is dirty or in use.
- Push only a branch the user owns: the PR author is the user's GitHub login, or this work created the branch. For anyone else's branch, report the result and stop before pushing.
- Within that limit, this skill may rebase the PR branch and push it with `git push --force-with-lease=<branch>:<pre-rebase sha>`. It never merges, closes, retargets, or comments unless the user asks. Comments go through `leaving-pr-comments`.

## Check intent and drift

1. Fetch the base and the PR head. Record the head SHA before you touch anything.
2. Read the PR's goal, its reviews, and the full diff.
3. Read what landed on the base since the branch diverged: `git log <merge-base>..origin/<base>`, plus merged and open PRs that touch the same area. Ask:
   - Was the problem already solved or replaced?
   - Did the APIs, types, schemas, or ownership this PR relies on change?
   - Was the touched code deleted, moved, or simplified on purpose?
   - Would landing this bring back old behavior or create a second way to do the same thing?

## Choose before pushing

- **MODERNIZE:** the goal and the shape still fit. Rebase onto the fetched base. Resolve conflicts so the PR's intent and the base's newer rules both hold. If a conflict exposes a design clash, stop and reassess. Compare with `git range-diff`, read the final diff, run the checks for the touched area, then push with the lease.
- **REWORK:** the goal holds but a mechanical rebase keeps the wrong design. Describe the smallest rewrite and stop, unless the user asked for the rework.
- **CLOSE:** superseded, obsolete, or not worth its cost. Cite the evidence and stop. Do not rebase or close without permission.

## Report

Lead with the verdict and the reason in one line. Then the PR link, base-branch changes that matter, rebase and check results, and the decision still open or anything unverified.
