---
name: fan-out
description: Rules for splitting one coding task across parallel agents, whichever way the host starts them (subagents, delegated child threads, or a swarm). Covers file ownership, who writes to git, what goes in each brief, when to run the checks, and how to wait. Use when the user says "fan out", "swarm", "use subagents", or "parallelize this", or when you are about to start two or more agents on one task.
---

# Fan out

Start parallel agents the way your host does it. This skill does not pick the mechanism, the model, or the number of agents. It holds five rules that keep parallel work from colliding.

Decide first whether to fan out at all. Parallel agents pay off when the units are independent and each one costs more to do than to brief. A task with one hard part and a few chores is one agent's work.

1. **Give each agent its own files.** List the exact files an agent may create or edit. Agents that run at the same time in one tree get lists that do not overlap. If two units need the same file, run them one after the other or merge them. An agent in its own worktree or checkout owns that whole tree, so the lists matter only for agents that share one.
2. **Keep one git writer.** In a shared tree only you stage, commit, restore, and switch branches. Tell every agent to run no git command that writes. Two writers race on the index.
3. **Put what you already read in the brief.** A new agent starts from zero. Give it the goal, its unit, its file list, the acceptance checks, the hard rules from the repo's instruction files, and the excerpts it needs with paths and line numbers. Without the excerpts, every agent rereads the same long files.
4. **Run the full checks once per batch.** An agent runs only the fast checks for its own unit. When the whole batch has reported and you have read each diff, run the build, lint, and tests once. Fix small seams between units yourself, then commit each unit separately.
5. **Wait for the completion notice.** Do not sleep, poll, or read an agent's output file while it runs. Use the time to review the agents that have already reported.

When an agent reports, check the work before you trust the report. Compare the files it changed with the files it owns, and read the diff of every file the task depends on. A report that says "done" with a vague file list is a reason to look closer.

Fit the model to each unit: a cheap one for lookups and mechanical edits, a stronger one where the unit needs judgment. Do not set one model for every agent.
