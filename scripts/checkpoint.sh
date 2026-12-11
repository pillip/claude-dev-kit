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
# Which python runs the VERIFIER — a kit concern, not a project one.
#
# Two corrections from the PR #169 review, both measured:
#
# 1. The candidate must PROVE it is a Python 3 interpreter, not merely fail to
#    error. Accepting it on `-x && -f` alone let a stub `.venv/bin/python`
#    containing `exit 0` be exec'd in place of the verifier, so EVERY blocking
#    checkpoint exited 0 with no output — and the skills' contract is "if exit
#    code != 0: STOP", so exit 0 means PROCEED. Measured against main, which
#    exits 1 on the same fixture. `.venv/` is untracked, so the state that
#    defeats it never appears in a diff.
#
# 2. It resolves the KIT's interpreter, not the PROJECT's. The first version
#    preferred the venv under the caller's working directory, which conflates
#    two different jobs: the
#    verifier is kit code (stdlib plus its own siblings), while the project's
#    environment is what its TESTS must run under — and that second choice is
#    made inside Python by `_pytest_prefix`, where it belongs. The withdrawn
#    form read the venv under the CALLER's working directory; it is described
#    rather than quoted here, because a test asserts that path's literal is
#    absent from this file and quoting a detector's own trigger defeats it.
#    Measured cost of
#    the conflation: a `venv.create()`-made venv whose `bin/python` cannot load
#    its own dylib made `checkpoint.sh` die at **exit 134** with no output,
#    which is another added refusal. ISSUE-126's AC-4 asked for "the resolved
#    one"; this is the resolution that does not make the kit depend on a
#    project environment it never needed.
#
# The probe demands counter-evidence — a specific value on stdout — because a
# control whose defeated output is indistinguishable from its legitimate quiet
# output is not a control. `|| true` is load-bearing: under `set -e` a failing
# command substitution exits the script, which is how the 134 above became a
# silent blocking failure rather than a fallback.
KIT_PY="python3"
for candidate in "$KIT_ROOT/.venv/bin/python" "$KIT_ROOT/.venv/bin/python3"; do
  [ -x "$candidate" ] && [ -f "$candidate" ] || continue
  probe="$("$candidate" -c 'import sys; print("KITPY%d" % sys.version_info[0])' 2>/dev/null || true)"
  if [ "$probe" = "KITPY3" ]; then
    KIT_PY="$candidate"
    break
  fi
done

# Provenance, for the same reason the gates print theirs: a resolution nobody
# can see is the defect ISSUE-126 is about. On stderr so nothing parsing stdout
# can mistake it for a verifier verdict.
if [ -n "${KIT_CHECKPOINT_VERBOSE:-}" ]; then
  echo "checkpoint.sh: verifier interpreter $KIT_PY" >&2
fi

exec "$KIT_PY" "$KIT_ROOT/scripts/verify_checkpoint.py" "$@"
