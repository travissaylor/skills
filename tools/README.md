# Skill linter

`tools/lint_skills.py` checks every skill in this repo for structural defects, portability defects, and prose defects. It exists because the agents' own validators catch almost nothing. `claude plugin validate --strict` accepts a skill whose `name` disagrees with its directory, whose links point at missing files, whose body is full of em dashes and semicolons, and whose steps only work in Claude Code.

The linter is a static check. It reads files, matches patterns, and prints findings. It makes no model calls and reaches no network.

Two companion scripts ask outside the linter whether a skill works in every agent. `tools/validate_spec.py` runs the reference library of the Agent Skills specification. `tools/check_agents.py` has the installed agent CLIs load every skill. Both are described under [Working in every agent](#working-in-every-agent).

## Run it

| Command | What it does |
|---|---|
| `make lint` | Prints the full backlog, no baseline filtering. Use it to see the real state. |
| `make lint-ci` | Prints only findings beyond the baseline. This is the commit gate and the CI gate. |
| `make test` | Runs the linter and helper script test suites, then the session-audit fixture test. |
| `make baseline` | Rewrites `tools/lint_baseline.json` from current findings. Run it after a deliberate fix. |
| `make install-hooks` | Points `core.hooksPath` at `.githooks` and marks the pre-commit hook runnable. |
| `make validate-spec` | Validates every skill against the Agent Skills specification. Skips with a notice when `skills-ref` is not installed. |
| `make check-agents` | Has the Claude Code and Codex CLIs on this machine load every skill. Skips an agent whose CLI is missing. |
| `make check` | Compile check, then `make test`, `make lint-ci`, `make validate-spec`, and `make check-agents`. Run it before pushing. |

`make check` is the default target, so bare `make` runs it.

`make lint` exits 1 whenever it finds an error. The backlog is empty today, so `make lint`, `make lint-ci`, and bare `make` all pass.

Every target is a one line wrapper. For the lint targets the underlying command is `python3 tools/lint_skills.py` with flags.

## What it scans

Skills are every immediate subdirectory of the repo root that holds a `SKILL.md`, skipping dotted directories and `tools`. Prose checks run over every markdown file in the repo, skipping dotted directories, `tools`, and `node_modules`. That is 16 files today: the root `README.md`, twelve `SKILL.md` files, the two `session-audit` reference files, and `fleet/machine-template.md`. SK011 alone reads wider: every UTF-8 text file in the repo, dotted directories and `tools` included, skipping `.git`, `node_modules`, `__pycache__`, and `tools/fixtures`.

Portability checks read each `SKILL.md` and the markdown files bundled beside it, with fenced blocks and blockquotes blanked out and inline code kept, because tool names sit in code spans.

Prose checks run on a masked view of each file. Fenced code blocks, blockquotes, inline code spans, and URLs are blanked out first, with line numbers and character offsets preserved. A semicolon inside a code sample is not a finding.

## Flags

    python3 tools/lint_skills.py [PATH] [options]

| Flag | Behavior |
|---|---|
| `PATH` | Repo root to lint. Defaults to the repo holding the script. |
| `--baseline FILE` | Suppress up to the per-key count recorded in FILE. Report the rest. |
| `--write-baseline FILE` | Write current findings to FILE as a baseline, then exit 0. SK011 findings are never written, and the command exits 1 while any remain. |
| `--format {text,json}` | Output format. `text` is grouped by file, `json` is a flat list of finding objects. |
| `--warnings-as-errors` | Let warnings drive the exit code alongside errors. |
| `--max-words N` | Body word budget for the SK102 check. Default 5000. |
| `--check-installed` | Also emit SK106 for a skill missing from any agent's skills directory under the home directory. |
| `--only CODES` | Comma-separated finding codes. Report only these. |
| `--quiet` | Print only the summary line. |
| `--timing` | Print elapsed run time to stderr. |

Text output is one line per finding, `path:line: LEVEL CODE message`, sorted by path then line then code. The last line is always the summary, `N errors, M warnings across K files`, where K counts the markdown files scanned, not the files with findings.

Exit codes: `0` clean, `1` findings, `2` bad usage or internal error.

## Finding codes

Codes are frozen. A new check gets a new code, and a retired check leaves its number unused.

### Structure errors

| Code | What it catches |
|---|---|
| SK001 | Frontmatter failed to parse. |
| SK002 | `name` is missing, is not a string, is not kebab-case, or runs over 64 characters. |
| SK003 | `name` does not equal the directory name. |
| SK004 | `description` is missing or is not a string. |
| SK005 | `description` is shorter than 40 characters or longer than 1024. |
| SK006 | A markdown link points at a local file that does not resolve. |
| SK007 | A backticked path-like token points at a file that does not resolve. |
| SK008 | A backticked or bolded cross-skill name has no sibling skill directory. |
| SK009 | A banned pattern: a foreign dotted directory such as `.william/`, a hardcoded `/Users/<name>/` path, or a leftover `TODO` or `FIXME`. |
| SK010 | No skills were discovered under the root. This guards against a linter that silently checks nothing. |
| SK011 | A Tailscale IPv4 address from `100.64.0.0/10`, an IPv6 address from `fd7a:115c:a1e0::/48`, or a `*.ts.net` MagicDNS name, in any text file. Fenced code counts, because a private address is just as public in a code block. Ranges in CIDR notation and the shared resolver `100.100.100.100` are allowed. The message never repeats the address. Skip directives and the baseline cannot hide SK011. Machine facts belong in local files, as the `fleet` skill does with `~/.config/fleet/`. |

### Structure warnings

| Code | What it catches |
|---|---|
| SK101 | A frontmatter key outside the known set: the Agent Skills specification fields, the Claude Code keys `disable-model-invocation` and `argument-hint`, and three keys this repo reserves. |
| SK102 | The skill body runs over the word budget set by `--max-words`. English prose reaches the byte limit of SK305 before the default budget, so SK305 usually fires first. |
| SK103 | Two descriptions are more than 60 percent similar, so routing between them is a coin flip. |
| SK104 | A bundled file in the skill directory is never referenced from `SKILL.md`. `agents/openai.yaml` is exempt, because Codex loads it from that fixed path. |
| SK105 | `disable-model-invocation: true` while the description still reads like auto-trigger phrasing, so those phrases can never fire. |
| SK106 | The skill has no entry in one of the five directories the agents read: `~/.agents/skills`, `~/.claude/skills`, `~/.codex/skills`, `~/.gemini/skills`, or `~/.gemini/config/skills`. The message lists the missing ones, and `make install` fixes all of them. Emitted only under `--check-installed`. It depends on one machine's home directory, so it never runs in CI. |

### Portability errors

One `SKILL.md` is installed into Claude Code, Codex, and Antigravity. These codes catch text that only one of them understands.

| Code | What it catches |
|---|---|
| SK301 | Syntax that Claude Code expands before the model reads the skill: a shell injection written as an exclamation mark and a backticked command, an injection fence, `$ARGUMENTS`, or a `${CLAUDE_...}` variable. Codex and Antigravity pass the same characters to the model as literal text, so the step silently disappears there. |
| SK302 | One agent's tool, parameter, model tier, instruction file, or invocation syntax on a line that does not name that agent. The table of tokens is in `tools/skill_lint/checks_portability.py`. Examples: `subagent_type` and `sonnet` need "Claude" on the line, `invoke_subagent` needs "Antigravity", and a line that names `CLAUDE.md` must also name `AGENTS.md`. A slash or dollar sign in front of a skill name counts as invocation syntax. |
| SK303 | A skill that is manual-only in one agent and not the other. `disable-model-invocation: true` in the frontmatter needs `agents/openai.yaml` with `allow_implicit_invocation: false`, and the reverse. |
| SK304 | A frontmatter value that a strict YAML parser rejects or reads differently: an unquoted value that holds a colon followed by a space, holds a space followed by a hash, starts with a YAML indicator, or has unbalanced quotes. This linter and Claude Code read such a value leniently. Codex and the specification's validator do not. |
| SK305 | A body over 24,000 bytes. Antigravity keeps that much of a preloaded skill body and drops the rest, which is the smallest hard limit among the three loaders. |
| SK306 | A `compatibility` value that is empty or over the 500 characters the Agent Skills specification allows. |
| SK307 | SK301 or SK302 switched off with a `lint-skip-file` directive in a skill whose `compatibility` line does not name an agent. |

SK302 reads one line at a time and knows a fixed list of tokens. It cannot tell that a paragraph assumes a feature without naming it, and it accepts a line that names the agent in passing. Treat a clean run as "no known single-agent token is unlabeled", and read new skills with the other agents in mind.

**Writing a step that agents do differently.** State the goal once, in words every agent can act on. Then give one line or one table row per agent that names the agent and its mechanism. `conductor/SKILL.md` has the pattern for subagents.

**A skill for one agent only.** Say so in the frontmatter with a `compatibility` line that names the agent, as the Agent Skills specification intends, then switch the two checks off for that file:

```
compatibility: Designed for Claude Code. It needs the Artifact tool.
```

```
<!-- lint-skip-file: SK301,SK302 -->
```

No skill in this repo does this today.

### Prose errors

| Code | What it catches |
|---|---|
| SK201 | An em dash. Use a period or a comma. |
| SK202 | An en dash used as a dash. A numeric range such as `1–5` is allowed. |
| SK203 | A semicolon. Use a period. HTML entities are masked, so `&amp;` is not a hit. |
| SK204 | A plural formed with `(s)`. Write the plural out. |
| SK205 | A slash construction such as `and/or`. Write "a, b, or both". |
| SK208 | A decorative emoji in a heading or a bullet. Arrows are treated as punctuation and allowed. |
| SK209 | A curly quote. Use a straight quote. |

### Prose warnings

| Code | What it catches |
|---|---|
| SK206 | A title-case heading. Two or more capitalized non-proper nouns that are not sentence-initial count as evidence. |
| SK207 | AI vocabulary such as "delve", "crucial", "tapestry". A word that is also a skill name in this repo is skipped where it is an identifier: the `name:` line, `/name`, or `**name**`. |
| SK210 | A filler phrase such as "in order to" or "it is important to note that". |
| SK211 | Two or more hedges stacked on one line, such as "could potentially". |
| SK212 | An abstract metaphor noun such as "substrate", "flywheel", "north star". |
| SK213 | A fancy word with a plain replacement, such as "utilize" for "use". |

## The baseline

The backlog is cleared. `make lint` reports 0 errors and 0 warnings across all 16 files, and `tools/lint_baseline.json` records zero findings, so the gate blocks the first new defect anywhere in the repo. After any future deliberate suppression-worthy state, the same mechanism applies: record it, then burn it down.

The mechanism stays because it is what lets a linter land on a repo that already has a backlog. Without a baseline the pre-commit hook blocks every commit from the day it is installed. A hook that always fails gets deleted within a week, and then nothing is checked at all. The baseline records what is already broken so the gate only fires on what a commit adds.

The file is `tools/lint_baseline.json`. It carries a version and one count per finding key:

```json
{
  "version": 2,
  "counts": {
    "SK201\tsome-skill/SKILL.md\tem dash, use a period or a comma": 7
  }
}
```

Two properties matter:

**Keys carry no line number.** A key is `code`, `path`, and `message`, tab separated. Editing an unrelated paragraph shifts every line below it. If keys held line numbers, that edit would churn the whole baseline and bury the one finding that matters. Without them, the baseline stays still.

**Matching is by count, not by presence.** Suppose the baseline allows 7 em dashes in a file. An 8th is reported and fails the gate, even though an em dash in that file is already a recorded violation. Presence matching would let a file accumulate unlimited new copies of a defect it already had.

When the baseline filters a key, it skips the lowest line numbers first, so the findings it does report carry real line numbers you can jump to.

After a deliberate fix, run `make baseline` and commit the regenerated file in the same change. The version field is checked on load. A baseline written by an older linter is rejected with an error telling you to regenerate it, rather than being silently misread.

## Suppression directives

Two HTML comments turn off checks in a file:

```
<!-- lint-skip-file: SK207,SK212 -->
<!-- lint-skip-next-line: SK205 -->
```

`lint-skip-file` may appear anywhere in the file and applies to the whole file. `lint-skip-next-line` applies to the line that follows it. The token `all` suppresses every code except SK011, which no directive or baseline can hide. A suppressed privacy finding is still published, and a baselined one would write the address into `tools/lint_baseline.json`.

**The rule: suppress a check only when the file is a legitimate exception, never to hide a defect.**

Four skills carry file-wide suppressions today. `prose`, `unslop`, and `technical-writing` are dictionaries of banned words, and `scannable` quotes filler and hedging phrases as counter-examples. They must quote "delve" and "utilize" and "It is also worth noting" to teach an agent to avoid them, so vocabulary checks fire on the rules they define. Each of the four carries:

```
<!-- lint-skip-file: SK207,SK210,SK211,SK212,SK213 -->
```

That list is the word-list codes and nothing else. The punctuation codes SK201 through SK205 are never suppressed this way, in these files or any other. A rule-source file has no reason to contain a real em dash or a real semicolon, and those codes are exactly the backlog the linter exists to report. Suppressing them would make the tool agree with itself while the defects stay.

`technical-writing/SKILL.md` also carries one `lint-skip-next-line: SK205`, on the line where the no-slashes rule quotes `a/b` as the example of what not to write.

## Working in every agent

The linter's SK3xx codes are the static half. Two scripts are the other half, and both are part of `make check`.

**`tools/validate_spec.py`** validates every skill against the [Agent Skills specification](https://agentskills.io/specification), the format all three agents load. It calls `skills-ref`, the specification's reference library, which parses frontmatter with a strict YAML parser. The specification allows six frontmatter fields. This repo also uses two keys that only Claude Code reads, `disable-model-invocation` and `argument-hint`. The script sets those two aside, by name, before it validates. Any other unknown key fails. `skills-ref` is the one third-party package among the repo's checks, so the script skips with a notice when the package is missing. CI installs a pinned version and passes `--require`, which turns a missing package into a failure.

**`tools/check_agents.py`** asks the agents themselves. It copies every skill into a throwaway project, under `.claude/skills` and `.agents/skills`, and runs each CLI's own loader there. It needs no login and calls no model.

| Agent | What runs | What must hold |
|---|---|---|
| Claude Code | `claude plugin validate <project>/.claude --strict` | Exit 0 |
| Codex | `codex debug prompt-input`, which prints the prompt the model would see | Every skill is in the skill list, except a manual-only skill, which must be absent |
| Antigravity | Nothing | Its CLI lists skills only through a model call, so the SK3xx codes and the specification check stand in |

An agent whose CLI is not on PATH is skipped. `--require claude,codex` turns a missing CLI into a failure, which is how the `agent-loaders` CI job runs it, against pinned CLI versions.

The skill installer has its own test, `tools/test_install_skills.py`. It runs `tools/install_skills.sh` against a throwaway home directory and asserts that every skill is linked into every directory in `core.AGENT_SKILL_DIRS`.

## Known gaps

One remaining defect in the acceptance corpus cannot be caught by static analysis. It is recorded in `tools/fixtures/known_gaps.json` and held under test in `KnownGapsTest`:

| Gap | The defect | What would catch it |
|---|---|---|
| `defect-6-cross-skill-self-modification` | `technical-writing/SKILL.md:21` instructs the agent to edit another skill's rule list. That is unbounded cross-skill self-modification with no guard on what may be written. | A policy check over write targets, driven by a declared per-skill write scope in frontmatter. |

Each entry states the path, the anchor text, why the linter cannot reach it, and what would. The test suite asserts the anchors still appear at those paths, so a gap entry cannot rot into a stale claim about a file that changed.

## Zero dependencies

The linter imports Python 3 standard library only, and it will stay that way.

It runs inside a pre-commit hook, which means it runs on every developer's machine on every commit. A hook that needs `pip install` fails on the first machine with a different Python, a stale virtualenv, or no network. A hook that fails on a commit that is fine gets disabled, and once it is disabled nobody turns it back on.

The tradeoff is real. There is no YAML parser, so `core.parse_frontmatter` handles only the subset these files use: `key: value` lines with optional quotes, plus inline `[a, b]` lists. Anything else is an SK001 error rather than a silent misparse. That is the correct failure for a check whose job is to be trusted.

## Layout

    tools/lint_skills.py              entry point, fixes sys.path and calls cli.main
    tools/skill_lint/core.py          Finding, Skill, frontmatter parsing, masking, suppressions
    tools/skill_lint/checks_structure.py  SK001 to SK011, SK101 to SK106
    tools/skill_lint/checks_portability.py  SK301 to SK307
    tools/skill_lint/checks_prose.py  SK201 to SK213
    tools/skill_lint/cli.py           flags, output formatting, baseline, exit codes
    tools/test_skill_lint.py          the test suite
    tools/validate_spec.py            Agent Skills specification check, needs skills-ref
    tools/check_agents.py             has the installed agent CLIs load every skill
    tools/test_check_agents.py        contract tests for check_agents.py, with stand-in CLIs
    tools/install_skills.sh           links every skill into each agent's skills directory
    tools/test_install_skills.py      installer test against a throwaway home directory
    tools/fixtures/cases/             per-check fixture skills
    tools/fixtures/known_gaps.json    remaining non-checkable defects
    tools/lint_baseline.json          recorded counts of existing findings

Check modules return `list[Finding]`. They never print, never exit, and never write files. All output and all exit-code logic lives in `cli.py`.
