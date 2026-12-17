# Agent Skills

Agent skills for Claude Code, Codex and Antigravity, and the Python tooling that tests them. Every skill is written to run in all three agents from one `SKILL.md`, and CI checks that it does. Most of the repo is Markdown instructions for agents. The three parts below have code, tests and CI behind them, so start there.

## Tested engineering work

- **[session-audit](session-audit/SKILL.md)** mines agent session history for repeated manual work, misfiring skills, tool failures and token waste. Three standard-library distillers parse transcripts from Claude Code (`mine-transcripts.py`), Codex (`mine-codex.py`) and Antigravity (`mine-agy.py`) and compute every count. Subagents on a mid-tier model then classify the flagged events, name the patterns and propose fixes, but never count. `verify-findings.py` checks each quote a subagent cites. A quote counts only if it is at least 20 characters long and the whole quote, whitespace-normalized, appears in that session's digest. The script recomputes session counts from verified quotes, marks a finding with none as `UNSUPPORTED` and exits 1, and the skill drops those findings before the report. A fixture test, `session-audit/scripts/test_mine_transcripts.py`, covers the Claude Code distiller and the verifier, and CI runs it.

- **[Skill linter](tools/README.md)** (`tools/skill_lint/`) checks every skill for structural defects such as broken links, unresolved paths and frontmatter that disagrees with its directory, for portability defects that would tie a skill to one agent, and for prose defects drawn from the writing skills below. It has 37 finding codes, 79 linter tests, a pre-commit hook, and a count-based baseline so the gate fires only on new findings. It uses the Python standard library only and makes no model calls.

- **[CI](.github/workflows/lint.yml)** runs on every push and pull request, in three jobs. On Ubuntu it compiles `tools/`, runs `make test`, runs the linter against the baseline, and validates every skill against the Agent Skills specification with the specification's own reference library. `make test` is 107 unit tests followed by the session-audit fixture test. The unit tests are the linter suite plus contract tests for the `handoff` store script, the `conductor-multi` executor launcher, the skill installer, and the agent loader check, all run against stand-in CLIs and temporary directories. A second Ubuntu job installs pinned Claude Code and Codex CLIs and has each one load every skill, with no login and no model call. On macOS it runs the 13 `handoff` tests and the 4 installer tests again under the system Bash, because those scripts must work on the Bash 3.2 that ships with macOS.

## One skill, three agents

Every skill here runs in Claude Code, Codex, and Antigravity from the same `SKILL.md`. Moving between agents needs no second copy and no rewrite.

**Where each agent finds a skill.** `make install` links every skill into all five directories.

| Directory | Read by |
|---|---|
| `~/.agents/skills` | Codex and Antigravity. The cross-agent convention. |
| `~/.claude/skills` | Claude Code |
| `~/.codex/skills` | Codex, its older location |
| `~/.gemini/skills` | Antigravity CLI |
| `~/.gemini/config/skills` | Antigravity app, CLI, and IDE |

**How to start a skill by name.**

| Agent | Type |
|---|---|
| **Claude Code** | `/handoff` |
| **Codex** | `$handoff`, or pick it from `/skills` |
| **Antigravity** | `/handoff`, or name the skill in the message |

Each agent can also pick a skill on its own from the skill's description. Codex 0.176 and later shows the model only skill names by default. To let it choose from descriptions too, set `omit_skill_descriptions = false` under `[features]` in `~/.codex/config.toml`.

**What a skill may assume.** A shell, git, and file tools. Where a step needs something agents do differently, such as starting subagents, running a background command, or publishing a page, the skill states the goal once and then says how each agent does it. A tool that exists in one agent is always named together with that agent.

**Manual-only skills.** `handoff`, `pickup`, and `recall` run only when the user asks. Claude Code reads that from `disable-model-invocation: true` in the frontmatter. Codex reads it from `agents/openai.yaml` in the skill directory. Both are set, and the linter fails when one is missing. Antigravity documents no such switch. In a test with its CLI 1.5.30, it kept the three out of the list it offers the model as well.

**What stays specific to one agent.** No skill is tied to a single agent. Three features are richer in one of them, and each skill says what the others do instead:

- **session-audit** has its deepest distiller for Claude Code transcripts. Codex and Antigravity history gets a lighter distiller each.
- **showcase** publishes the page with Claude Code's `Artifact` tool. Codex and Antigravity deliver the HTML file.
- **conductor-multi** launches Claude Code, Codex, and Antigravity as command-line executors from any of the three.

A future skill that only makes sense in one agent declares it with a `compatibility` line in its frontmatter, and only then may it switch the portability checks off. See [tools/README.md](tools/README.md).

## Skills

Install one skill with `npx skills@latest add travissaylor/skills/<name>`, or all of them from a clone with `make install`.

### Maintenance

- **session-audit**: Audit Claude Code session history, plus Codex and Antigravity history when present, for repeated manual work, skills that misfire, tool failures, and token waste. Runs from any of the three agents. A deterministic distiller does all counting, miner subagents on a mid-tier model classify and explain, and every finding is quote-verified and checked on the live machine. Local state (ledger, fixes, custom metrics) lives in `~/.claude/session-audit/`, outside the skill, and every agent shares it.

  ```
  npx skills@latest add travissaylor/skills/session-audit
  ```

### Execution

- **conductor**: Main-session orchestration for decomposable coding tasks: plan disjoint work units, fan out parallel executor subagents, adjudicate diffs in-session, run gates once per wave, commit. The skill carries a table of how Claude Code, Codex, and Antigravity each start a subagent.

  ```
  npx skills@latest add travissaylor/skills/conductor
  ```

- **conductor-multi**: Conductor with pluggable executors: each work unit runs on one of the orchestrating agent's own subagents, or on a Claude Code, OpenAI Codex, or Google Antigravity (agy) command-line process, launched in parallel by a small script that pins sandbox and output flags. Any of the three agents can orchestrate. Same in-session adjudication, gates, and commits.

  ```
  npx skills@latest add travissaylor/skills/conductor-multi
  ```

### Pull requests

Nine skills that take a change from finished code to a merged PR, and pick old work back up. The ideas come from [tstack](https://github.com/t3dotgg/tstack) (MIT), rewritten for three agents and for a setup where Claude carries most of the load and Codex and Gemini run on small plans. Reviews use Claude by default and reach for another provider only when the change is risky or the user asks. Personal settings, such as reviewer models and repos that may never be merged unattended, live in `~/.config/pr-workflow/settings.md`, outside the repo. Start from `review-loop/settings-template.md`. Install all nine together.

| Skill | Say | What it does |
|---|---|---|
| **full-send** | "full send" | Proves, reviews, files, and watches the change, then merges once the merge gate passes |
| **full-stop** | "full stop" | The same steps, but stops when the PR is ready for the user to merge |
| **review-loop** | "review loop" | Has a second model review the change in up to two rounds, from the cheapest tier that fits the risk |
| **second-opinion** | "second opinion" | One parallel round of critique from two or three providers, compared side by side |
| **file-pr** | "file a PR" | Opens a PR that leads with the problem and states how the change was proven |
| **babysit-pr** | "babysit" | Watches CI and review bots, fixes real findings, and dismisses false ones. Ships `pr_wait.py` for agents outside T3 Code |
| **modernize** | "modernize" | Rebases an old PR and decides whether it should still exist |
| **catch-up** | "catch up" | Drops a thread's obsolete work and cleans up, or updates it and summarizes where it stands |
| **leaving-pr-comments** | (automatic) | Formats comments an agent posts on the user's behalf |

```
for s in full-send full-stop review-loop second-opinion file-pr babysit-pr modernize catch-up leaving-pr-comments
do
  npx skills@latest add "travissaylor/skills/$s"
done
```

### Context

Three skills that carry a session across agents (Claude Code, Codex, Antigravity) and machines. Handoff documents live in `~/handoffs/<project>/` and sync between machines over rsync, so the same file is there whichever agent picks it up. The writing side never needs to know where the work goes next. The reading side, `pickup` or `recall`, works the same in any agent on any peer. Install all three together.

- **handoff**: Write a handoff document into the shared store, commit and push the branch so the tree travels too, and sync to peer machines. Written for any agent on any machine, so it takes no destination. Ships the store script the other two use.

  ```
  npx skills@latest add travissaylor/skills/handoff
  ```

- **pickup**: Sync the store, take the newest open handoff for this project, verify the tree matches it, mark it taken, and start. The fast path after a handoff, in whichever agent and on whichever machine the next session opens. Named `pickup` because `/resume` is already a built-in command in Claude Code.

  ```
  npx skills@latest add travissaylor/skills/pickup
  ```

- **recall**: Reconstruct recent working context from Claude Code, Codex, and Antigravity chat history, live state, and the shared record (tickets, docs, memory), then hand back a tight current-state brief. Checks the handoff store first. The fallback when no handoff exists.

  ```
  npx skills@latest add travissaylor/skills/recall
  ```

To sync between machines, list each peer's ssh host name in `~/handoffs/peers`, one per line. The first run of the store script creates the file.

### Writing

- **prose**: The entry point for anything written for a reader. Merged core of unslop (language), scannable (density + layout), and technical-writing (doc standards). Routes to those deep passes when needed. Install all four together.

  ```
  npx skills@latest add travissaylor/skills/prose
  ```

- **unslop**: Deep de-slopping pass: the full 31-pattern catalog of AI tells, applied to an existing draft.

  ```
  npx skills@latest add travissaylor/skills/unslop
  ```

- **scannable**: Deep restructuring pass: semantic density, typographic hierarchy, and ADHD re-orientation for walls of text.

  ```
  npx skills@latest add travissaylor/skills/scannable
  ```

- **technical-writing**: Deep documentation pass: Diátaxis structure, Google developer style, STE instruction rules, Global English syntax.

  ```
  npx skills@latest add travissaylor/skills/technical-writing
  ```

### Presenting work

- **showcase**: Build a self-contained HTML artifact with diagrams, screenshots, and short text that presents a body of work to someone who was not in the room. Six shapes (work explainer, option comparison, data model and ecosystem fit, PR companion, demo readout, research report), each with a skeleton, plus diagram rules and a render check at desktop and phone width that catch overlapping or clipped labels before publishing. Claude Code publishes the page as an artifact, and other agents deliver the HTML file. Written around one person's recurring corrections and one company's systems, so treat the specifics as a template.

  ```
  npx skills@latest add travissaylor/skills/showcase
  ```

## Installing from a clone

`make install` symlinks every skill in this repo into `~/.agents/skills`, `~/.claude/skills`, `~/.codex/skills`, `~/.gemini/skills`, and `~/.gemini/config/skills`, so Claude Code, Codex, and Antigravity each load the same versioned copy. Anything already at a target path is moved to `~/.skills-backup/<timestamp>/`, never deleted. Run it on each machine after cloning or pulling a skill that was added since.

## Running the skill linter

`tools/lint_skills.py` checks every skill in this repo for structural defects, portability defects, and prose defects. Structure: frontmatter that disagrees with its directory name, links and backticked paths that do not resolve, cross-skill references with no matching directory, hardcoded home paths, leftover markers, and Tailscale addresses in any text file. Portability: syntax that only one agent expands, a tool or model tier named without its agent, a manual-only flag set for one agent and not the other, frontmatter that a strict YAML parser rejects, and a body larger than the smallest loader limit. Prose: em dashes, semicolons, curly quotes, title-case headings, AI vocabulary, filler, and stacked hedging, all drawn from the writing skills above. It is a static check. No model calls, and no third-party dependencies, Python 3 standard library only.

See the full backlog:

```
make lint
```

Install the pre-commit hook, which blocks a commit that adds a new finding:

```
make install-hooks
```

Two more checks ask outside the linter. Both are part of `make check`, and each skips with a notice when its tool is missing:

```
make validate-spec
make check-agents
```

`make validate-spec` runs the reference library of the Agent Skills specification, when the `skills-ref` package is installed. `make check-agents` has the Claude Code and Codex CLIs on this machine load every skill.

Every finding code, how the baseline works, and the suppression directives are documented in [tools/README.md](tools/README.md).
