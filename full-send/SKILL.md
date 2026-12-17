---
name: full-send
description: Takes a task all the way to a merged PR with nobody watching, running every full-stop step and then merging once the merge gate passes. Trigger only when the user says "full send".
---

# Full send

Do everything in `full-stop`, then merge. Assume this autonomy only when the user says "full send". Read `full-stop` and follow its steps, with the changes below.

## What changes from full-stop

- **You may merge** once the merge gate below passes. The full-stop rule "never merge" does not apply. Every other full-stop permission and guardrail does.
- **Do not merge** in a repo listed under "Repos where full-send may never merge" in `~/.config/pr-workflow/settings.md`. Stop at the full-stop gate there and say why.
- **No WIP dance.** Nobody is watching, so the full-stop pushback steps do not apply. If the user returns and pushes back, switch to `full-stop` from that point.

## Merge gate

All of these hold on the latest commit:

- Proof covers every change in the diff.
- `review-loop` approved, with no open blocker or should.
- Required checks are green. In a repo with no CI, the repo's own checks passed locally on this commit.
- Bots that commented or started a check on this head have finished, and each finding is fixed or dismissed with a reason. Do not wait on a bot that has not started. Ignore a bot's "needs human review" stamp if you are confident.
- No human review still requests changes.
- The branch is up to date with the default branch and mergeable. `BEHIND` or `DIRTY` means rebase, prove again, and check the gate again.

## Merging

Use the repo's normal method, as recent merged PRs show it. Without a convention, use the method in settings, or squash. Never use `--admin` or bypass branch protection. If the repo uses a merge queue or auto-merge, wait until GitHub shows the PR as merged.

Then fetch the default branch so the local copy includes the merge.

## Report

The PR link, the merge commit, the proof, the review outcome, and the decisions you made on your own.
