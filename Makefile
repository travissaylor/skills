.PHONY: check lint lint-ci test baseline install-hooks install validate-spec check-agents

.DEFAULT_GOAL := check

# Full findings, no baseline, use to see the real backlog.
lint:
	python3 tools/lint_skills.py

# Baseline-filtered findings, use in commit and CI gates.
lint-ci:
	python3 tools/lint_skills.py --baseline tools/lint_baseline.json

# Runs the linter and helper script test suites, then the session-audit fixture test.
test:
	python3 -m unittest discover -s tools -p 'test_*.py'
	python3 session-audit/scripts/test_mine_transcripts.py

# Regenerates the baseline from current findings, run after a deliberate fix.
baseline:
	python3 tools/lint_skills.py --write-baseline tools/lint_baseline.json

# Points git at the version-controlled hooks dir and makes the hook runnable.
install-hooks:
	git config core.hooksPath .githooks
	chmod +x .githooks/pre-commit

# Symlinks every skill into the skill directories of Claude Code, Codex, and Antigravity.
install:
	tools/install_skills.sh

# Validates every skill against the Agent Skills specification. Skips with a
# notice when the skills-ref package is not installed. CI installs it.
validate-spec:
	python3 tools/validate_spec.py

# Asks each agent CLI on this machine whether it loads the skills. Skips an
# agent whose CLI is not installed. Calls no model.
check-agents:
	python3 tools/check_agents.py

# Compile check, test, the baseline-filtered lint, then the two cross-agent
# checks. Run before pushing.
check:
	python3 -m compileall -q tools/
	$(MAKE) test
	$(MAKE) lint-ci
	$(MAKE) validate-spec
	$(MAKE) check-agents
