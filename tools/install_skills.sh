#!/usr/bin/env bash
# install_skills.sh: symlink every skill in this repo into the skill directories
# of each coding agent on this machine, so Claude Code, Codex, Antigravity, and
# anything else that reads ~/.agents/skills all load the same versioned copy.
#
# Usage: tools/install_skills.sh [--dry-run]
#
# Targets (SKILL_TARGETS overrides, space separated):
#   ~/.agents/skills         the cross-agent convention: Codex and Antigravity
#   ~/.claude/skills         Claude Code
#   ~/.codex/skills          Codex, its older location
#   ~/.gemini/skills         Antigravity CLI
#   ~/.gemini/config/skills  Antigravity app, CLI, and IDE
# The linter keeps the same list in tools/skill_lint/core.py, and a test holds
# the two equal. A link that already points here is left alone.
# Anything else at the target path, a copy or a link elsewhere, is moved to
# ~/.skills-backup/<timestamp>/<target dir name>/<name> before the link is
# made, outside every directory the agents scan, so a stale SKILL.md cannot
# keep loading under the same skill name. Nothing is deleted, with one
# exception: a link into this repo whose skill no longer exists is removed, so
# a retired skill stops showing up after the next install.
set -u

REPO=$(cd "$(dirname "$0")/.." && pwd)
TARGETS="${SKILL_TARGETS:-$HOME/.agents/skills $HOME/.claude/skills $HOME/.codex/skills $HOME/.gemini/skills $HOME/.gemini/config/skills}"
DRY=0; [ "${1:-}" = "--dry-run" ] && DRY=1
STAMP=$(date +%Y%m%d-%H%M%S)
BACKUP_ROOT="${SKILL_BACKUP_ROOT:-$HOME/.skills-backup}"

run() { if [ "$DRY" = 1 ]; then echo "  would: $*"; else "$@"; fi; }

for target in $TARGETS; do
  echo "$target"
  run mkdir -p "$target"
  for skill_md in "$REPO"/*/SKILL.md; do
    dir=$(dirname "$skill_md"); name=$(basename "$dir"); dest="$target/$name"
    if [ -L "$dest" ] && [ "$(readlink "$dest")" = "$dir" ]; then
      echo "  ok      $name"; continue
    fi
    if [ -e "$dest" ] || [ -L "$dest" ]; then
      bdir="$BACKUP_ROOT/$STAMP/$(basename "$(dirname "$target")")-$(basename "$target")"
      echo "  replace $name (moved old to $bdir/$name)"
      run mkdir -p "$bdir"
      run mv "$dest" "$bdir/$name"
    else
      echo "  link    $name"
    fi
    run ln -s "$dir" "$dest"
  done
  for dest in "$target"/*; do
    [ -L "$dest" ] && [ ! -e "$dest" ] || continue
    case "$(readlink "$dest")" in
      "$REPO"/*) echo "  remove  $(basename "$dest") (its skill left this repo)"; run rm "$dest" ;;
    esac
  done
done
