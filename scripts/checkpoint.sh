#!/usr/bin/env bash
# checkpoint.sh — resolve main repo root and run verify_checkpoint.py
#
# Wraps the common compound command:
#   <project-venv-or-PATH python3> "$KIT_ROOT/scripts/verify_checkpoint.py" [args]
#
# NOTE: this previously described a `bash scripts/worktree.sh root` resolution
# the script does not perform — it resolves ${CLAUDE_PLUGIN_ROOT} or its own
# directory. ISSUE-117's implement phase recorded the discrepancy and the
# consequence: invoking this from INSIDE a worktree runs that worktree's own
# verify_checkpoint.py, so a branch editing the verifier is judged by its own
# edit. Invoking from the main repo root — what the skills do — is safe.
#
# Usage:
#   bash scripts/checkpoint.sh --skill implement --phase code --issue 123
#
# Exists so that skill templates can use a single prefix-matchable command
# (Bash(bash scripts/checkpoint.sh *)) instead of an inline compound that
# Claude Code's permission matcher cannot reliably allowlist.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# Resolve the kit root, preferring ${CLAUDE_PLUGIN_ROOT} (plugin install) and
# falling back to this script's own directory (standalone / symlinked scripts/).
# verify_checkpoint.py lives under <kit-root>/scripts/, so this works under both
# layouts without a repo-root symlink — closes the #34 bug class. ISSUE-023.
KIT_ROOT="${CLAUDE_PLUGIN_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd -P)}"

# Which python runs the verifier itself (ISSUE-126). This wrapper runs before
# any Python is available, so it cannot import `verify_gates.resolve_interpreter`
# — it applies the same ladder in shell, narrowed to the one step that removes
# PATH from the decision: the PROJECT's own venv, if it has one.
#
# The project is the CWD the caller invoked from, not $KIT_ROOT: under a plugin
# install the kit lives elsewhere entirely, and it is the project's environment
# that must judge the project. A project with no venv keeps PATH `python3`,
# because it has no canonical interpreter to diverge from and refusing there
# would block every plain project — the direction this repo's rule forbids.
#
# Only an EXECUTABLE regular file is accepted: a dangling `.venv/bin/python`
# symlink is exactly what a `brew upgrade` removing `python@3.11` leaves
# behind, and it was the originating trigger of ISSUE-118.
KIT_PY="python3"
for candidate in "$PWD/.venv/bin/python" "$PWD/.venv/bin/python3"; do
  if [ -x "$candidate" ] && [ -f "$candidate" ]; then
    KIT_PY="$candidate"
    break
  fi
done

exec "$KIT_PY" "$KIT_ROOT/scripts/verify_checkpoint.py" "$@"
