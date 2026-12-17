---
name: babysit-pr
description: Watches a pull request through CI, review bots, and reviewer comments, fixing real findings and dismissing false ones until the PR is ready. Use when the user asks to monitor, watch, or babysit a PR, and as the watch step of full-stop and full-send.
---

# Babysit PR

Stay with a PR until it is ready: checks green, feedback answered, branch current. Fix what is real, dismiss what is not, and keep the PR small.

## First look

Before waiting on anything, read the current state: `gh pr view <pr> --json state,isDraft,mergeStateStatus,statusCheckRollup,reviews,comments` and the unresolved review threads. Handle what is already there.

If the repo has no CI workflows and no review bots have ever commented, there is nothing to wait for. Confirm the branch is up to date and mergeable, then report it ready.

## Waiting

Use one watcher per PR. Never write your own `sleep` or polling loop.

- **Inside T3 Code**, from any agent: call `watch_pull_request` and end your turn. It wakes you on change. Call `unwatch_pull_request` before you hand off, stop on a blocker, or ask the user a question.
- **Anywhere else:** run the bundled script in the foreground from the repo:

  ```
  python3 <skill-dir>/scripts/pr_wait.py <pr> [--repo owner/name] [--until ready|green]
  ```

  `<skill-dir>` is the directory holding this file. Run it in the foreground. It returns within about 9 minutes and prints one line per event. It remembers what it has reported in `~/.local/state/pr-wait/`, so a rerun reports only what is new.

  | Exit | Meaning | Do |
  |---|---|---|
  | 0 | Ready, or green with `--until green`, or merged | Go to "Before calling it ready" |
  | 1 | Needs action: failed check, new comment or review (an approval counts), `UNRESOLVED` thread, `DRAFT`, `BEHIND`, `CONFLICT`, or `CLOSED` | Handle the printed events, then wait again |
  | 2 | Bad input, or `gh` kept failing | Read stderr. Check `gh api rate_limit` |
  | 3 | Nothing new before the timeout | Run it again |

  After two hours with no event, stop and report the PR as waiting on CI or reviewers. If the only events left are `UNRESOLVED` threads you have already answered and cannot resolve yourself, stop and report the PR as waiting on that reviewer.

If a wake needs no action, wait again without posting anything. Never post "still waiting".

If `gh` hits GraphQL rate limits, check `gh api rate_limit --jq .resources.graphql` and use REST endpoints such as `gh api repos/<owner>/<repo>/pulls/<n>` and `.../commits/<sha>/check-runs` until it resets.

## Checks and feedback

- Act only on checks and comments newer than your last push.
- Tell real failures from flakes. Rerun a flaky check once. Fix a real one, prove the fix locally, then push.
- Verify every bot and reviewer finding against the code before changing anything. Bots are often wrong about intent.
- Wait only for bots that have already commented or started a check on this head. Never wait on a bot that has not started. Advisory bots, CodeRabbit for example, never block. Fix the real bugs they find, but never wait for them.
- If the repo has bot instructions, such as `.coderabbit.yaml` or a review-agent folder, read them before replying to that bot.
- Dismiss a false positive or a low-value ask with a short written reason through `leaving-pr-comments`, then resolve the thread.
- Keep the PR small. Prefer deleting or narrowing code over adding it, and keep a new test only if it clears the repo's bar. If review fixes start growing the PR noticeably, stop and check with the user.

## Before calling it ready

1. `git fetch` and compare with the base. `watch_pull_request` and `pr_wait.py` report conflicts, but a branch can fall behind quietly. Rebase if it is `BEHIND`, `DIRTY`, or new base commits touch this PR's files, then prove the change again.
2. If another PR made this one obsolete, stop watching, report it, and ask before closing.
3. Merge only if the user or a calling skill explicitly asked. Otherwise stop watching and report the PR ready, with its link and head SHA.
