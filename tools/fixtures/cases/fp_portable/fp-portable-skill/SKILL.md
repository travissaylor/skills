---
name: fp-portable-skill
description: "A fixture skill that names agent tools the allowed way: each one on a line that says which agent has it."
disable-model-invocation: true
---

# Fixture

Start a subagent the way your agent does it.

| Agent | How |
|---|---|
| **Claude Code** | The Agent tool with `model: haiku` and `run_in_background: true` |
| **Codex** | A `worker` subagent, or `$fp-portable-skill` to start this skill |
| **Antigravity** | One `invoke_subagent` call |

In Claude Code the user can also type /fp-portable-skill to start it.

Read the instruction files first: `AGENTS.md`, `CLAUDE.md`, and `GEMINI.md`.

The opening hours are 9:00 to 17:00, and a path such as skills/fp-portable-skill/notes is not an invocation.

Claude Code expands the two forms below, so they stay inside a fenced block as examples only.

```
!`cat state.json`
Work on $ARGUMENTS
```
