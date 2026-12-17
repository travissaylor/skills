# PR workflow settings

Copy this file to `~/.config/pr-workflow/settings.md` and edit it. The `review-loop`, `second-opinion`, `full-stop`, and `full-send` skills read it. Every line is optional. A missing line falls back to the default in the skill.

## Reviewers

| Tier | Provider | Model | Effort |
|---|---|---|---|
| 1, default | Claude | the agent's default mid-tier model | medium |
| 2, Codex option | Codex | the CLI default | medium |
| 2, Gemini option | Gemini | the CLI default | medium |

Name models the way your tools list them. In T3 Code, `orchestrator_capabilities` lists them. Outside T3, use each CLI's model list.

## Extra risk triggers

Paths or topics that always get a tier 2 review in addition to the defaults in `review-loop`. One per line.

## Merging

- Merge method when the repo has no convention: squash
- Repos where `full-send` may never merge:

## Identity

- GitHub login used in `leaving-pr-comments` attributions:
