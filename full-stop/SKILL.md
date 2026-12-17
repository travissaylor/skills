---
name: full-stop
description: Takes a task end to end to an open PR that is proven, reviewed, green, and ready for the user to merge, without merging it. Trigger only when the user says "full stop", even as a closing "Full stop." that reads like emphasis.
---

# Full stop

Finish the task, prove it, get it reviewed, file it, and watch it until it is ready to merge. Then stop. The user merges.

`full-send` runs these same steps and then merges. Everything here applies to it too.

## Permissions

- Commit, push, rebase, and `git push --force-with-lease` on this task's branch.
- Run whatever direct proof the change needs without asking first: tests, the app, a dev server, a browser, a device. This overrides "ask before testing" rules, not repo rules on how to test or which tests to keep.
- **Never merge.** Do not enable auto-merge, enter a merge queue, push to the default branch, or ask another agent to merge. Turn off auto-merge and leave any merge queue before starting and before each push.

## Steps

1. **Finish the change.** If you are on the default branch, create a branch. Make the smallest change that solves the goal.
2. **Prove it.** Verify every part of the diff directly: a repro before and after, the repo's checks, or running the app for UI and runtime changes. Delete throwaway repro tests unless they clear the repo's testing bar.
3. **Review it.** Run `review-loop` on the change. It picks the reviewer tier from the risk. Fix what it confirms and prove the fixes.
4. **Open the PR.** Rebase onto the latest default branch, then use `file-pr`. Add the review-loop line to the description.
5. **Watch to ready.** Use `babysit-pr`. Prove every fix before pushing it.
6. **Stop at the gate.** Check live GitHub. The PR must be open, not a draft, not titled `WIP:`, up to date with its base, mergeable, with auto-merge off, required checks green, and bot findings and human change requests resolved. Stop watching.

## If the user pushes back

If the PR is open and the user disagrees, asks for changes, or questions the diff, mark it work in progress before investigating:

1. `gh pr ready --undo` and prefix the title with `WIP:`.
2. Confirm auto-merge is off and it is not in a merge queue. If it already merged or closed, stop and report.
3. Iterate. Once resolved and pushed, remove `WIP:` and run `gh pr ready` so CI and bots run again, then return to step 5.

## Blockers

If you cannot prove the change, the goal is ambiguous, the PR looks obsolete, or the next step is out of scope (production, deleting data), stop watching and ask the user with your agent's question tool, recommendation first. Decide everything else yourself and list those calls in the report.

## Report

The PR link and head SHA, its state (ready, waiting on human approval, or blocked), the proof, the review outcome, any risks, and an explicit statement that the PR is open and unmerged and whether it is a draft.
