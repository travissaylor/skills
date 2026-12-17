---
name: file-pr
description: Files a short pull request whose title says why the change matters and whose description leads with the problem, not a list of edits. Use when the user asks to file, open, or create a PR, and as the PR step of full-stop and full-send.
---

# File PR

A PR a reviewer can understand in ten seconds: the problem, the fix, and how you know it works.

## Before filing

1. Check whether this branch already has a PR: `gh pr view --json url,state`. If it does, update it instead of opening a second one.
2. Fetch and diff against the base branch, usually `origin/main`. Make sure the diff matches the goal and holds nothing unrelated.
3. Push the branch.

## Title

PR titles often become commit messages, so match the repo's convention. Read a few recent merged PRs and `git log --oneline` to find it. Then say what the change does for someone, not which mechanism moved.

- Weak: `perf(server): negotiate permessage-deflate on the websocket`
- Strong: `perf(server): cut websocket frame size by 70% with compression`

## Description

Write it with the `prose` skill. Three short parts:

1. **Problem.** What was wrong or missing, in the user's terms, from their original request. One to three sentences.
2. **Fix.** What changed, briefly. Not a file-by-file inventory.
3. **Verification.** How you proved it: a command and its output, a before and after, a scenario you ran, or screenshots when they help and you can upload them. When no permanent test cleared the repo's testing bar, write `Tests kept: none` and show the proof instead.

End with one attribution line naming the model and the agent app that made the change, such as `Created with <model> in <app>.` Name every model that wrote part of the change, subagents included, using the human-readable names your agent reports. If your agent gives its own PR attribution text, use that instead.

Check the title, description, and attachments for secrets and private details before submitting.

## Filing

Open a real PR, not a draft, so review bots run: `gh pr create --title ... --body-file <file>`. Inside T3 Code, its PR create tool works too. If `gh pr create` fails on the GraphQL rate limit, use REST: `gh api repos/<owner>/<repo>/pulls -f title=... -f head=... -f base=... -F body=@<file>`.

Report the PR URL. If the user asked you to watch it, continue with `babysit-pr`. Do not post a follow-up comment unless the request needs one, and then use `leaving-pr-comments`.
