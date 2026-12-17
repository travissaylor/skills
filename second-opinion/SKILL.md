---
name: second-opinion
description: Asks two or three models from different providers for one independent round of critique on a change, plan, or design decision, then compares where they agree and differ. One round, no loop, no score chasing. Use when the user says "second opinion", "council", "ask the other models", or wants several providers to weigh in before a big decision.
---

# Second opinion

One round of independent critique from more than one provider. The value is in where they disagree, not in a second round. This skill never loops until the models agree, because chasing agreement or a score rewards fixing nits and grows the change.

It is expensive. Run it only when the user asks. Never call it from another skill.

## Panel

Read `~/.config/pr-workflow/settings.md` for models and effort, as in `review-loop`. The default panel:

- **Claude** at high effort. If you are Claude, a fresh subagent, not yourself.
- **One of Codex or Gemini**, whichever you judge fits the question better. Say why in one line.

Add the third provider only when the user asks for all three, or says "council". Start every panelist the way `review-loop` describes under "How to reach the reviewer". All of them are read-only and start in parallel.

## Before the round

Run the repo checks. If a PR has open comments or failing checks, list them in the brief as known problems so the panel does not spend effort on them. Do not fix them here.

## Brief

Every panelist gets the same brief:

```
Critique only. Do not edit files, commit, push, comment on PRs, or start subagents.
Repo: <absolute path>
Subject: <the diff against <base sha>, or the plan or design doc at <path>>
Question: <what the user wants judged, in their words>
Known constraints: <what is already decided and out of scope>
Known problems: <open PR comments and failing checks, not up for review>

Give your independent view. Lead with your overall call in one sentence.
Then at most 5 points, most important first. Each one names a concrete consequence, not a preference.
Flag anything that should be deleted or not built at all.
Do not pad with style notes or tests for rare edge cases.
Optional: a score out of 10, with one line on what would raise it.
```

## Compare

Verify each point against the code yourself before reporting it. Then sort the points:

- **Agreed:** raised by two or more panelists. These are the likely real issues.
- **Contested:** one panelist says yes and another says no. Give both sides in one line each.
- **Single:** raised by one panelist only. Keep it only if you verified it.

Do not edit code during this skill. Give the user the comparison and your recommendation, then let them choose what to act on. If they ask for fixes, make the smallest ones and use `review-loop` for any follow-up check, not another panel.

## Report

Report in the thread. If a PR is open and the user wants it recorded, add a short table to the PR description above the model attribution line:

```markdown
## Second opinion

| Panelist | Call | Score |
| --- | --- | --- |
| <model> | <one line> | <n/10 or none> |
```

Write `none` for a missing score. Never invent one.
