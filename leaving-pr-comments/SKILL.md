---
name: leaving-pr-comments
description: Formats and posts GitHub comments an agent writes on the user's behalf, with a model attribution note and a short, direct reply. Use whenever posting a PR comment, review reply, or issue comment for the user.
---

# Leaving PR comments

A comment an agent posts for the user says so up front, then gets to the point.

## Format

Start every comment with this note, then a blank line, then the reply:

```md
> [!NOTE]
> 🤖 **<model> responding on behalf of <login>**

The reply starts here.
```

- `<model>` is the human-readable name of the model writing the comment, as your agent reports it. Use the agent's name alone only when it reports no model. Never guess or substitute another model's name, and do not drop a name because it is newer than your training data.
- `<login>` is the GitHub login from `~/.config/pr-workflow/settings.md`, or `gh api user --jq .login`.
- Keep the attribution inside the note and nothing else. No heading, rule, signature, or second attribution.

Use the note on top-level PR comments, inline review comments, replies to bots and reviewers, and the reason you write before resolving or dismissing a thread. Leave it off PR descriptions, commit messages, and text the user asked you to post word for word.

## Writing the reply

Follow the `prose` skill. In short:

- Lead with the conclusion.
- Cite the code, check, or reproduction that backs it.
- Separate what you verified from what you judge.
- No thanks, filler, or status narration.

Replies to bots are short: what you changed, or why the finding does not apply, with evidence.

## Before and after posting

1. Check the whole comment, quotes and attachments included, for secrets and private details.
2. Post with `gh pr comment`, `gh api` for inline replies, or the T3 Code PR tools when you run inside T3.
3. Confirm GitHub returned a URL for the comment.
4. Resolve a review thread only after its reply posted.
