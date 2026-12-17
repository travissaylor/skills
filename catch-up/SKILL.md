---
name: catch-up
description: Decides whether an old thread's PR or branch is still worth finishing. Either drops it and cleans up, or brings it up to date and gives a 15-second summary of where it stands. Use when the user says "catch up" or "catch me up" about the work in the current thread or a named PR or branch.
---

# Catch up

Get the user back into an old piece of work with as little reading as possible, or clear it out if it is no longer needed.

This skill is about one piece of work: this thread's PR or branch, or the one the user names. To rebuild context across many sessions with no specific PR in mind, use `recall` instead.

Saying "catch up" authorizes these, and nothing more: closing this work's own PRs and issues, the courtesy comment on a teammate's PR described below, rebasing and pushing with `--force-with-lease` on a branch the user owns, and stopping processes this work started. Never merge, and never close a PR someone else opened. Post every GitHub comment through `leaving-pr-comments`.

## 1. Is it still needed?

Fetch `origin` and check against live GitHub and the current default branch:

- Did our PR already merge or close?
- Does the problem still exist on the default branch, or was it fixed, removed, or replaced?
- Is someone else further along, with a merged fix or a more complete open PR?
- Is it still worth the user's attention?

Choose **DROP** only when the evidence is clear. When it is borderline, choose **CONTINUE**.

## 2A. Drop

1. **Close** this work's open PRs, and issues we opened that are now obsolete, each with a one-line reason. If closing in favor of a teammate's open PR, leave the shared issue open for their PR to close.
2. **Notify.** When closing in favor of a teammate's open PR, comment on theirs: ours (linked) was closed in favor of it, and please tell the user directly if theirs will not merge.
3. **Clean up** what this work started: dev servers, watchers, tunnels, temporary databases or branches. Stop each one by the handle you recorded, such as a task id, a PID after checking its command line, or a branch name. Never stop things by port, process name, or pattern. Leave shared data and the user's uncommitted files alone, and list them. Stop any PR watch: `unwatch_pull_request` in T3 Code.
4. **Settle.** If every close and comment succeeded, report a short receipt. Inside T3 Code, make `t3_thread_organize` with `settle` your last tool call. If anything failed, report the blocker and leave the thread open.

## 2B. Continue

1. **Bring it up to date** with the `modernize` skill. Its verdict carries into the summary. If modernize returns CLOSE, show the evidence and ask the user to confirm a drop before running 2A. If there is no PR yet, rebase the clean local branch onto the latest base and leave uncommitted edits alone.
2. **Summarize** in plain language the user can scan in 15 seconds. No commit logs and no diff walkthrough.
   - **What this is:** one sentence on the problem and why it still matters.
   - **Where it is:** the PR or issue link, what is built, the modernize verdict, and live CI and review state.
   - **What is left:** one to three bullets of real remaining work or blockers.
   - **Next step:** one concrete action or one decision, recommendation first.

Leave the thread open so the user can pick it up.
