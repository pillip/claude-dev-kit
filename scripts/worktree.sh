#!/usr/bin/env bash
# worktree.sh — git worktree lifecycle manager
# Usage:
#   bash scripts/worktree.sh create <branch>   # create worktree, print path
#   bash scripts/worktree.sh path   <branch>   # print existing worktree path
#   bash scripts/worktree.sh remove <branch>   # remove worktree + branch
#   bash scripts/worktree.sh root              # print main repo root
#
# Branch resolution for `create` (ISSUE-083)
# ------------------------------------------
# Resolution order:  refs/heads/<branch>  ->  refs/remotes/origin/<branch>  ->  base
#
#   Before ISSUE-083 only `refs/heads/<branch>` was consulted, so re-creating a
#   worktree for a branch whose LOCAL ref had been deleted (which `remove`
#   below does unconditionally on every review-phase cleanup) but which still
#   existed on the remote carrying the reviewed commits silently re-rooted it
#   onto the caller's current HEAD, with no upstream, while reporting success.
#
# DIVERGENCE RESOLUTION — the LOCAL ref always wins. When both
#   `refs/heads/<branch>` and `refs/remotes/origin/<branch>` exist at different
#   shas, the worktree is created from the LOCAL ref and the divergence is
#   named on stderr with both short shas and which side is ahead. The remote is
#   never force-applied over a local ref: that would discard unpushed local
#   commits, which is a strictly worse failure than the one this fix removes.
#   Resolve it by hand (`git merge`, `git rebase`, or `git reset --hard`) after
#   reading the warning.
#
# FETCH DECISION — a `git fetch` runs on EXACTLY ONE path: when the branch is
#   remote-only (no local ref, a remote-tracking ref present). There the cached
#   `refs/remotes/origin/<branch>` is not trusted as the tip: the remote is
#   consulted live (`git ls-remote`, then a single-branch fetch) so the worktree
#   starts at the true remote tip. No fetch runs when a local ref exists or when
#   the branch is genuinely new, so `create` stays offline on those paths. The
#   consequence is named in output: the divergence warning states that the
#   origin side it compared against is the CACHED remote-tracking ref and may be
#   stale.
#
# FAIL-CLOSED — when the branch is remote-only but its tip cannot be established
#   (origin unreachable, no remote named `origin`, the branch gone from the
#   remote, or the consultation timing out), `create` refuses: non-zero exit, a
#   named `reason=` on stderr, no local branch created, no worktree directory,
#   and NOTHING on stdout, so a caller doing `WT="$(... create <branch>)"`
#   cannot proceed into a silently re-rooted tree.
#
# COUNTER-EVIDENCE — every successful resolution names its source on stderr
#   (`source=local-ref` / `source=remote-tip` / `source=new-from-base`). The
#   healthy and the defeated outputs were otherwise byte-identical, which is
#   what let the defect live undetected for the whole life of this script.
#
# Environment
# -----------
#   KIT_WORKTREE_FETCH_TIMEOUT — wall-clock seconds allowed for EACH remote
#     consultation on the remote-only create path (`git ls-remote`, then
#     `git fetch`). Default 60; invalid or non-positive values fall back to the
#     default. A timeout is reported as its own `reason=remote-fetch-timeout`
#     refusal rather than being folded into "unreachable", because an offline
#     remote stalls rather than failing fast. Requires `timeout` (or
#     `gtimeout`); where neither exists the consultation runs unbounded and
#     says so on stderr.
set -euo pipefail

WORKTREE_DIR=".worktrees"

# Default wall-clock bound for a single remote consultation, in seconds.
DEFAULT_REMOTE_TIMEOUT=60

# Convert branch name to filesystem-safe slug
# e.g. issue/ISSUE-001-login → issue-ISSUE-001-login
# Replaces / and other filesystem-unsafe characters with -
slug() {
  echo "$1" | tr '/\\*?[]:<>|'"'"'"' '-'
}

# Get the main repo root (the original working tree, not a worktree)
repo_root() {
  local root
  root="$(git rev-parse --show-toplevel)"
  # If we're inside a worktree, follow the commondir link
  local gitdir
  gitdir="$(git rev-parse --git-dir)"
  if [ -f "$gitdir/commondir" ]; then
    local commondir
    commondir="$(cat "$gitdir/commondir")"
    if [[ "$commondir" != /* ]]; then
      commondir="$gitdir/$commondir"
    fi
    # commondir points to the .git dir of the main repo
    root="$(cd "$commondir/.." && pwd)"
  fi
  echo "$root"
}

# Seconds allowed for one remote consultation. Honours
# KIT_WORKTREE_FETCH_TIMEOUT; anything that is not a positive number falls back
# to the default (same convention as KIT_CHECKPOINT_TEST_TIMEOUT).
remote_timeout() {
  local v="${KIT_WORKTREE_FETCH_TIMEOUT:-}"
  if [ -n "$v" ] \
     && printf '%s' "$v" | grep -Eq '^[0-9]+(\.[0-9]+)?$' \
     && ! printf '%s' "$v" | grep -Eq '^0+(\.0+)?$'; then
    printf '%s' "$v"
  else
    printf '%s' "$DEFAULT_REMOTE_TIMEOUT"
  fi
}

# Name of the available wall-clock bounding binary, or empty. `timeout` is GNU
# coreutils and is absent on a stock macOS, where Homebrew installs `gtimeout`.
timeout_bin() {
  if command -v timeout >/dev/null 2>&1; then
    printf 'timeout'
  elif command -v gtimeout >/dev/null 2>&1; then
    printf 'gtimeout'
  fi
}

# Run a command under the wall-clock bound when one is available. Exit 124 (the
# `timeout` convention) therefore reaches the caller as a distinct outcome.
run_bounded() {
  local tb
  tb="$(timeout_bin)"
  if [ -n "$tb" ]; then
    "$tb" "$(remote_timeout)" "$@"
  else
    "$@"
  fi
}

refuse_create() {
  local branch="$1" reason="$2" detail="$3"
  echo "worktree.sh: ERROR: refusing to create worktree for '$branch': reason=$reason — $detail" >&2
  echo "worktree.sh: refusing rather than re-rooting '$branch' onto the current base; no branch and no worktree were created." >&2
}

# Create the local branch at the live remote tip, with tracking set, or refuse.
# Only called when refs/heads/<branch> is absent and refs/remotes/origin/<branch>
# is present, i.e. the state a review-phase `remove` leaves behind.
resolve_from_remote() {
  local branch="$1"
  local to
  to="$(remote_timeout)"

  if [ -z "$(timeout_bin)" ]; then
    echo "worktree.sh: note: no 'timeout'/'gtimeout' binary found — the remote consultation for '$branch' runs unbounded (KIT_WORKTREE_FETCH_TIMEOUT has no effect)." >&2
  fi

  if ! git remote get-url origin >/dev/null 2>&1; then
    refuse_create "$branch" "no-remote-configured" \
      "a stale refs/remotes/origin/$branch exists but no remote named 'origin' is configured, so the remote tip cannot be established"
    return 1
  fi

  # `git ls-remote --exit-code` is git's own oracle for "can I reach the remote,
  # and does this ref exist there": 0 = found, 2 = no matching ref, non-zero
  # otherwise = could not talk to the remote. Classify from those exit codes
  # rather than by matching git's prose.
  local rc=0
  run_bounded git ls-remote --exit-code origin "refs/heads/$branch" >/dev/null 2>&1 || rc=$?
  case "$rc" in
    0) ;;
    2)
      refuse_create "$branch" "no-such-remote-ref" \
        "refs/remotes/origin/$branch is present locally but origin no longer has refs/heads/$branch (the remote branch was deleted); the cached ref is stale"
      return 1
      ;;
    124)
      refuse_create "$branch" "remote-fetch-timeout" \
        "consulting origin for refs/heads/$branch exceeded ${to}s — raise KIT_WORKTREE_FETCH_TIMEOUT if the remote is merely slow"
      return 1
      ;;
    *)
      refuse_create "$branch" "remote-unreachable" \
        "could not read refs/heads/$branch from origin (git ls-remote exit $rc); the remote tip cannot be established"
      return 1
      ;;
  esac

  rc=0
  run_bounded git fetch --quiet origin \
    "+refs/heads/$branch:refs/remotes/origin/$branch" || rc=$?
  if [ "$rc" -eq 124 ]; then
    refuse_create "$branch" "remote-fetch-timeout" \
      "fetching refs/heads/$branch from origin exceeded ${to}s — raise KIT_WORKTREE_FETCH_TIMEOUT if the remote is merely slow"
    return 1
  elif [ "$rc" -ne 0 ]; then
    refuse_create "$branch" "remote-fetch-failed" \
      "origin advertised refs/heads/$branch but fetching it failed (git fetch exit $rc)"
    return 1
  fi

  # HEAD and upstream in one step. Setting the upstream without re-pointing
  # HEAD (or the reverse) is the failure this fix exists to remove.
  git branch --quiet --track "$branch" "origin/$branch" >&2
}

# Both refs exist. Report the divergence instead of silently picking a side.
announce_divergence() {
  local branch="$1"
  local l r
  l="$(git rev-parse "refs/heads/$branch")"
  r="$(git rev-parse "refs/remotes/origin/$branch")"
  if [ "$l" = "$r" ]; then
    return 0
  fi

  local ls rs rel
  ls="$(git rev-parse --short "refs/heads/$branch")"
  rs="$(git rev-parse --short "refs/remotes/origin/$branch")"
  if git merge-base --is-ancestor "$l" "$r"; then
    rel="origin/$branch is ahead (fast-forwardable)"
  elif git merge-base --is-ancestor "$r" "$l"; then
    rel="the local ref is ahead"
  else
    rel="diverged (neither side is an ancestor of the other)"
  fi

  echo "worktree.sh: WARNING: divergence for '$branch': local $ls vs origin/$branch $rs — $rel; resolving to the LOCAL ref (see this script's header)." >&2
  echo "worktree.sh: the origin side above is the CACHED remote-tracking ref — no fetch runs when a local ref exists, so it may be stale." >&2
}


# ISSUE-130: copy the gitignored run-time files a project declares it needs.
#
# `git worktree add` gives you tracked content only, so `.env`, `.env.local` and
# friends are absent from `.worktrees/<branch>/`. Checkpoints already install
# `node_modules` there (verify_checkpoint.py), which left env files as the one
# remaining gap: API routes, scripts and tests that read them run unconfigured.
#
# Follows Claude Code's own convention rather than inventing a kit-specific one:
# a `.worktreeinclude` at the repo root, `.gitignore` syntax, where a file is
# copied only when it matches a pattern AND is gitignored.
#
# ─── Reworked after independent review of PR #175, which found three Criticals
# in the first version. Each fix is a behaviour, and each is named here because
# the first version's comment argued the opposite in two of the three cases.
#
# (1) THE MEMBERSHIP TEST MUST NOT USE A PIPE. The first version ran
#     `printf '%s\n' "$ignored" | grep -qxF -- "$rel"` per file. `grep -q` exits
#     at its first match; if `$ignored` exceeds the pipe buffer, `printf` takes
#     SIGPIPE and exits 141, `set -o pipefail` promotes that to the pipeline
#     status, and `|| continue` SKIPS THE ADMITTED FILE — with no warning, because
#     it is an admission skip rather than a copy failure. Measured threshold: the
#     64 KiB pipe buffer, i.e. ~2500 ignored paths. In the exact shape this
#     feature exists for — an Expo/Node repo with `node_modules/` gitignored,
#     3001 ignored paths, 90,011 bytes — `.env.local` was NOT copied and stderr
#     carried zero copy or warning lines. Membership is now a bash `case` over a
#     newline-bracketed string: no pipe, no subprocess, and whole-line matching
#     preserved by the surrounding newlines.
#
# (2) THE DESTINATION MUST BE CHECKED, NOT ASSUMED. The first version removed an
#     overwrite guard on the argument that an admitted path is untracked, so it
#     cannot already exist in the worktree. That reasoning evaluates "untracked"
#     in the ROOT checkout and concludes about the DESTINATION worktree, which is
#     checked out at a different branch where the same path can be tracked.
#     Reproduced: the copy overwrote branch-tracked content with the developer's
#     local file, and `git status` in the worktree showed it staged for commit.
#     Worse with `cp` and a tracked SYMLINK at the path: `cp` dereferences the
#     destination, so the secret was written THROUGH the link to a file outside
#     the repository, destroying it — and because `cmd_create` resolves branches
#     from `refs/remotes/origin/<branch>`, the write target was chosen by
#     committed branch content. Both are now refused by name.
#
# (3) THE IGNORE ORACLE MUST HOLD AT THE DESTINATION. `--exclude-standard` is
#     evaluated against ROOT's `.gitignore`; the file lands in a worktree governed
#     by the BRANCH's. When a branch predates the ignore rule, the copy deposited
#     a secret as an untracked, NON-ignored file that `git add -A` would commit.
#     The destination is now asked directly, once, via `check-ignore --stdin -z`.
#
# Also from that review: paths are read with `core.quotePath=false` so a
# non-ASCII name arrives raw instead of as `"caf\303\251.env"` and being
# silently skipped; and the per-file log is capped, because at `node_modules/`
# scale one line per file floods the caller's stderr.
#
# The residual of that last fix, measured rather than left as an unknown: git
# C-quotes a path containing a CONTROL character no matter what `quotePath`
# says, so a filename with a newline still arrives quoted. It is refused by
# name — see the loop — rather than skipped silently, because this loop reads
# one path per line and cannot represent that name at all.
#
# NOT retrofitted onto an existing worktree: `cmd_create` returns early when the
# directory exists, so adding an entry later does not reach worktrees already
# created. Stated in ISSUE-130's Scope as out.
#
# stdout is the worktree path and nothing else — callers do
# `WT="$(bash scripts/wt_setup.sh …)"` — so every line here goes to stderr. A
# copy that fails warns and does not fail creation: refusing to create a worktree
# because one optional file could not be copied would block legitimate work.
_WTI_LOG_CAP=20

copy_worktree_includes() {
  local root="$1" wt_path="$2"
  local include="$root/.worktreeinclude"
  [ -f "$include" ] || return 0

  local nl='
'
  local matched ignored
  matched="$(cd "$root" && git -c core.quotePath=false ls-files -o -i \
      --exclude-from="$include" 2>/dev/null)" || return 0
  [ -n "$matched" ] || return 0
  ignored="$(cd "$root" && git -c core.quotePath=false ls-files -o -i \
      --exclude-standard 2>/dev/null)" || return 0
  [ -n "$ignored" ] || return 0
  # Bracketed so a `case` match is a WHOLE line: a path that is a prefix of
  # another must not be admitted through the longer one's entry.
  local ignored_set="$nl$ignored$nl"

  # Which of these does the DESTINATION ignore? Asked once, of the worktree,
  # because root's answer is about root's `.gitignore` (fix 3). One subprocess
  # for the whole set rather than one per file.
  local dest_ignored
  dest_ignored="$(printf '%s' "$matched" | tr '\n' '\0' \
      | (cd "$wt_path" && git check-ignore -z --stdin 2>/dev/null) \
      | tr '\0' '\n')" || dest_ignored=""
  local dest_set="$nl$dest_ignored$nl"

  local rel copied=0 skipped=0
  while IFS= read -r rel; do
    [ -n "$rel" ] || continue

    # `core.quotePath=false` stops git quoting NON-ASCII names, but a CONTROL
    # character — a newline above all — is C-quoted regardless, arriving as the
    # literal 13 characters `"we\nird.env"`. Measured, not assumed. That name
    # resolves to nothing on disk, so the `[ -f ]` below would skip it
    # SILENTLY, which is the exact shape of the defect this rework exists to
    # remove. Refused by name instead, and the newline case additionally has to
    # be refused because the bracketing below and `read` both assume one path
    # per line.
    case "$rel" in
      '"'*)
        echo "worktree.sh: WARNING not copying $rel — git quoted this path, so" \
             "it contains a character (a newline or other control code) this" \
             "copier cannot resolve to a file" >&2
        skipped=$((skipped + 1))
        continue
        ;;
    esac

    # Matched AND gitignored in root. `case` rather than a pipe (fix 1).
    case "$ignored_set" in
      *"$nl$rel$nl"*) ;;
      *) continue ;;
    esac
    [ -f "$root/$rel" ] || continue

    # The destination decides whether it already owns this path (fix 2). A
    # symlink is refused rather than written through, and both are NAMED: a
    # silent skip here is what made the first version's defects invisible.
    if [ -L "$wt_path/$rel" ]; then
      echo "worktree.sh: WARNING refusing to copy $rel — the worktree has a" \
           "symlink there and copying would write through it" >&2
      skipped=$((skipped + 1))
      continue
    fi
    if [ -e "$wt_path/$rel" ]; then
      echo "worktree.sh: WARNING not copying $rel — the worktree already has" \
           "it (the branch tracks this path)" >&2
      skipped=$((skipped + 1))
      continue
    fi

    # And the destination must ignore it too, or the copy deposits a secret as
    # a committable file (fix 3).
    case "$dest_set" in
      *"$nl$rel$nl"*) ;;
      *)
        echo "worktree.sh: WARNING not copying $rel — the worktree's branch" \
             "does not gitignore it, so the copy would be committable" >&2
        skipped=$((skipped + 1))
        continue
        ;;
    esac

    if mkdir -p "$wt_path/$(dirname "$rel")" 2>/dev/null &&
       cp "$root/$rel" "$wt_path/$rel" 2>/dev/null; then
      copied=$((copied + 1))
      if [ "$copied" -le "$_WTI_LOG_CAP" ]; then
        echo "worktree.sh: copied $rel" >&2
      fi
    else
      echo "worktree.sh: WARNING could not copy $rel into the worktree" >&2
      skipped=$((skipped + 1))
    fi
  done <<EOF
$matched
EOF

  if [ "$copied" -gt "$_WTI_LOG_CAP" ]; then
    echo "worktree.sh: copied $copied file(s) total" \
         "($(($copied - _WTI_LOG_CAP)) more not listed)" >&2
  fi
  if [ "$skipped" -gt 0 ]; then
    echo "worktree.sh: $skipped file(s) not copied — see the WARNING lines above" >&2
  fi
}

cmd_create() {
  local branch="$1"
  local s
  s="$(slug "$branch")"
  local root
  root="$(repo_root)"
  local wt_path="$root/$WORKTREE_DIR/$s"

  if [ -d "$wt_path" ]; then
    echo "$wt_path"
    return 0
  fi

  local has_local=0 has_remote_ref=0
  if git show-ref --verify --quiet "refs/heads/$branch"; then
    has_local=1
  fi
  if git show-ref --verify --quiet "refs/remotes/origin/$branch"; then
    has_remote_ref=1
  fi

  if [ "$has_local" -eq 1 ]; then
    if [ "$has_remote_ref" -eq 1 ]; then
      announce_divergence "$branch"
    fi
    echo "worktree.sh: branch '$branch' source=local-ref $(git rev-parse --short "refs/heads/$branch")" >&2
  elif [ "$has_remote_ref" -eq 1 ]; then
    # Refuses (non-zero, nothing on stdout) when the remote tip cannot be
    # established, instead of falling through to the base.
    resolve_from_remote "$branch" || return 1
    echo "worktree.sh: branch '$branch' source=remote-tip origin/$branch $(git rev-parse --short "refs/heads/$branch") (upstream origin/$branch)" >&2
  else
    # Genuinely new branch. Unchanged on purpose: `default_branch` is really
    # `git symbolic-ref --short HEAD`, i.e. whatever branch the caller is on.
    local default_branch
    default_branch="$(git symbolic-ref --short HEAD 2>/dev/null || echo main)"
    git branch "$branch" "$default_branch"
    echo "worktree.sh: branch '$branch' source=new-from-base base='$default_branch' $(git rev-parse --short "refs/heads/$branch")" >&2
  fi

  # After resolution, so a refusal leaves no directory behind.
  mkdir -p "$root/$WORKTREE_DIR"

  git worktree add "$wt_path" "$branch" --quiet
  copy_worktree_includes "$root" "$wt_path"
  echo "$wt_path"
}

cmd_path() {
  local branch="$1"
  local s
  s="$(slug "$branch")"
  local root
  root="$(repo_root)"
  local wt_path="$root/$WORKTREE_DIR/$s"

  if [ -d "$wt_path" ]; then
    echo "$wt_path"
  else
    echo "error: worktree not found for branch '$branch'" >&2
    return 1
  fi
}

cmd_remove() {
  local branch="$1"
  local s
  s="$(slug "$branch")"
  local root
  root="$(repo_root)"
  local wt_path="$root/$WORKTREE_DIR/$s"

  # If CWD is inside the worktree being removed, cd to repo root first
  local cwd
  cwd="$(pwd -P)"
  local real_wt
  real_wt="$(cd "$wt_path" 2>/dev/null && pwd -P || echo "")"
  if [ -n "$real_wt" ] && [[ "$cwd" == "$real_wt"* ]]; then
    cd "$root"
  fi

  if [ -d "$wt_path" ]; then
    if ! git worktree remove "$wt_path" --force 2>&1; then
      echo "warning: failed to remove worktree at $wt_path, cleaning up manually" >&2
      rm -rf "$wt_path"
      git worktree prune 2>/dev/null || true
    fi
  fi

  # Clean up the branch (local only)
  if git show-ref --verify --quiet "refs/heads/$branch"; then
    git branch -D "$branch" >/dev/null 2>&1 || true
  fi

  # Print repo root so callers can update their CWD
  echo "$root"
}

cmd_root() {
  repo_root
}

# --- main ---
if [ $# -lt 1 ]; then
  echo "Usage: bash scripts/worktree.sh {create|path|remove|root} [branch]" >&2
  exit 1
fi

CMD="$1"
shift

case "$CMD" in
  create)
    [ $# -ge 1 ] || { echo "error: create requires <branch>" >&2; exit 1; }
    cmd_create "$1"
    ;;
  path)
    [ $# -ge 1 ] || { echo "error: path requires <branch>" >&2; exit 1; }
    cmd_path "$1"
    ;;
  remove)
    [ $# -ge 1 ] || { echo "error: remove requires <branch>" >&2; exit 1; }
    cmd_remove "$1"
    ;;
  root)
    cmd_root
    ;;
  *)
    echo "error: unknown command '$CMD'" >&2
    exit 1
    ;;
esac
