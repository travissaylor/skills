# Agent Skills

Agent skills for Claude Code, Codex and Antigravity, and the Python tooling that tests them. Every skill is written to run in all three agents from one `SKILL.md`, and CI checks that it does. Most of the repo is Markdown instructions for agents. The three parts below have code, tests and CI behind them, so start there.

## Tested engineering work

- **[session-audit](session-audit/SKILL.md)** mines agent session history for repeated manual work, misfiring skills, tool failures and token waste. Three standard-library distillers parse transcripts from Claude Code (`mine-transcripts.py`), Codex (`mine-codex.py`) and Antigravity (`mine-agy.py`) and compute every count. On a long window the Claude Code distiller samples what the subagents read (`--max-digests`, `--sample-episodes`) and still counts every session. Subagents on a mid-tier model then classify the flagged events, name the patterns and propose fixes, but never count. `verify-findings.py` checks each quote a subagent cites. A quote counts only if it is at least 20 characters long and the whole quote, whitespace-normalized, appears in that session's digest. The script recomputes session counts from verified quotes, marks a finding with none as `UNSUPPORTED` and exits 1, and the skill drops those findings before the report. A fixture test, `session-audit/scripts/test_mine_transcripts.py`, covers the Claude Code distiller and the verifier, and CI runs it.

- **[Skill linter](tools/README.md)** (`tools/skill_lint/`) checks every skill for structural defects such as broken links, unresolved paths and frontmatter that disagrees with its directory, for portability defects that would tie a skill to one agent, and for prose defects such as em dashes, filler and inflated vocabulary. `tools/lint_prose.py` runs the same prose checks on any draft. It has 37 finding codes, 79 linter tests, a pre-commit hook, and a count-based baseline so the gate fires only on new findings. It uses the Python standard library only and makes no model calls.

- **[CI](.github/workflows/lint.yml)** runs on every push and pull request, in three jobs. On Ubuntu it compiles `tools/`, runs `make test`, runs the linter against the baseline, and validates every skill against the Agent Skills specification with the specification's own reference library. `make test` is 135 unit tests followed by the session-audit fixture test. The unit tests are the linter suite plus contract tests for the prose command, the `babysit-pr` watcher, the skill installer, and the agent loader check, all run against stand-in CLIs and temporary directories. A second Ubuntu job installs pinned Claude Code and Codex CLIs and has each one load every skill, with no login and no model call. On macOS it runs the 5 installer tests again under the system Bash, because that script must work on the Bash 3.2 that ships with macOS.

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
| **Claude Code** | `/session-audit` |
| **Codex** | `$session-audit`, or pick it from `/skills` |
| **Antigravity** | `/session-audit`, or name the skill in the message |

Each agent can also pick a skill on its own from the skill's description. Codex 0.176 and later shows the model only skill names by default. To let it choose from descriptions too, set `omit_skill_descriptions = false` under `[features]` in `~/.codex/config.toml`.

**What a skill may assume.** A shell, git, and file tools. Where a step needs something agents do differently, such as starting subagents, running a background command, or publishing a page, the skill states the goal once and then says how each agent does it. A tool that exists in one agent is always named together with that agent.

**Manual-only skills.** No skill here is manual-only today. A skill that should run only when the user asks sets `disable-model-invocation: true` in its frontmatter, which Claude Code reads, and `allow_implicit_invocation: false` in `agents/openai.yaml` in the skill directory, which Codex reads. The linter fails when one is set without the other. Antigravity documents no such switch. In a test with its CLI 1.5.30, it kept manual-only skills out of the list it offers the model as well.

**What stays specific to one agent.** No skill is tied to a single agent. Two features are richer in one of them, and each skill says what the others do instead:

- **session-audit** has its deepest distiller for Claude Code transcripts. Codex and Antigravity history gets a lighter distiller each.
- **showcase** publishes the page with Claude Code's `Artifact` tool. Codex and Antigravity deliver the HTML file.

A future skill that only makes sense in one agent declares it with a `compatibility` line in its frontmatter, and only then may it switch the portability checks off. See [tools/README.md](tools/README.md).

## Skills

Install one skill with `npx skills@latest add travissaylor/skills/<name>`, or all of them from a clone with `make install`.

### Maintenance

- **session-audit**: Audit Claude Code session history, plus Codex and Antigravity history when present, for repeated manual work, skills that misfire, tool failures, and token waste. Runs from any of the three agents. A deterministic distiller does all counting, miner subagents on a mid-tier model classify and explain, and every finding is quote-verified and checked on the live machine. Local state (ledger, fixes, custom metrics) lives in `~/.claude/session-audit/`, outside the skill, and every agent shares it.

  ```
  npx skills@latest add travissaylor/skills/session-audit
  ```

### Execution

- **fan-out**: Five rules for splitting one coding task across parallel agents, whichever way the host starts them: one set of files per agent, one git writer, excerpts in the brief, the full checks once per batch, and no polling. It replaces the `conductor` and `conductor-multi` skills, whose step-by-step orchestration the agents and their hosts now do themselves.

  ```
  npx skills@latest add travissaylor/skills/fan-out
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

### Writing

- **prose**: Ten reader preferences for anything written for a person: answer first, the ask on its own line, concrete facts, one next action, and the least formatting that works. It is short on purpose. Current models already write plainly, so the skill holds only what a model would not know to apply.

  ```
  npx skills@latest add travissaylor/skills/prose
  ```

- **technical-writing**: Documentation standards for formal docs: Diátaxis structure, Google developer style, STE instruction rules, Global English syntax.

  ```
  npx skills@latest add travissaylor/skills/technical-writing
  ```

Hard rules such as "no em dashes" are checked by a script and not by a skill. From a clone, `python3 tools/lint_prose.py draft.md` runs the prose checks on any file, and `-` reads standard input.

### Presenting work

- **showcase**: Build a self-contained HTML artifact with diagrams, screenshots, and short text that presents a body of work to someone who was not in the room. Six shapes (work explainer, option comparison, data model and ecosystem fit, PR companion, demo readout, research report), each with a skeleton, plus diagram rules and a render check at desktop and phone width that catch overlapping or clipped labels before publishing. Claude Code publishes the page as an artifact, and other agents deliver the HTML file. Written around one person's recurring corrections and one company's systems, so treat the specifics as a template.

  ```
  npx skills@latest add travissaylor/skills/showcase
  ```

## Installing from a clone

`make install` symlinks every skill in this repo into `~/.agents/skills`, `~/.claude/skills`, `~/.codex/skills`, `~/.gemini/skills`, and `~/.gemini/config/skills`, so Claude Code, Codex, and Antigravity each load the same versioned copy. Anything already at a target path is moved to `~/.skills-backup/<timestamp>/`, never deleted. A link into this repo whose skill was retired is removed. Run it on each machine after cloning, and after pulling a change that adds or retires a skill.

## Running the skill linter

`tools/lint_skills.py` checks every skill in this repo for structural defects, portability defects, and prose defects. Structure: frontmatter that disagrees with its directory name, links and backticked paths that do not resolve, cross-skill references with no matching directory, hardcoded home paths, leftover markers, and Tailscale addresses in any text file. Portability: syntax that only one agent expands, a tool or model tier named without its agent, a manual-only flag set for one agent and not the other, frontmatter that a strict YAML parser rejects, and a body larger than the smallest loader limit. Prose: em dashes, semicolons, curly quotes, title-case headings, AI vocabulary, filler, and stacked hedging. The word lists live in `tools/skill_lint/checks_prose.py`. It is a static check. No model calls, and no third-party dependencies, Python 3 standard library only.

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
