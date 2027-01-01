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
# ─── Two independent reviews, and the second one rejected the first one's fix.
# Each property below is a behaviour some version of this function got wrong, so
# each is stated with the measurement rather than the intent.
#
# (1) THE WHOLE PIPELINE IS SET OPERATIONS ON NUL-DELIMITED STREAMS, NEVER A
#     PER-FILE MEMBERSHIP TEST. The first version tested membership with
#     `printf '%s\n' "$ignored" | grep -qxF -- "$rel"` per file, which SKIPPED
#     THE ADMITTED FILE past the 64 KiB pipe buffer — `grep -q` exits at its
#     first match, `printf` takes SIGPIPE, `pipefail` promotes it, and
#     `|| continue` treats it as a non-admission. Silent, and deterministic at
#     ~2500 ignored paths. The second version replaced the pipe with a bash
#     `case` over a newline-bracketed string, which is correct and QUADRATIC:
#     bash rebuilds and rescans that string per candidate. Measured on this
#     machine, 4x per doubling:
#
#         1000 paths  0.9s      4000 paths  14s
#         2000 paths  3.6s      8000 paths  57s      -> 100k paths ~ 2.5 hours
#
#     `wt_setup.sh` is on `/implement`'s critical path via `WT="$(...)"`, so the
#     caller blocks on this. A mid-size `.venv` is 5k-30k files and
#     `node_modules` 20k-200k, and the README documents the feature AT that
#     scale — so the second version could not finish the case it was written
#     for, which is the same defect as the first with a different mechanism.
#     `git check-ignore -z --stdin` answers the same question
#     `--exclude-standard` does but takes the candidate set on stdin, so each
#     intersection is ONE subprocess regardless of size: 100k paths in under a
#     second.
#
# (2) THE DESTINATION IS ASKED, NOT ASSUMED, AND IT IS ASKED THREE THINGS. The
#     first version removed an overwrite guard on the argument that an admitted
#     path is untracked and so cannot already exist in the worktree. That
#     evaluates "untracked" in the ROOT checkout and concludes about the
#     DESTINATION worktree, which is checked out at a different branch where the
#     same path can be tracked. Measured: the copy overwrote branch-tracked
#     content and `git status` in the worktree showed it staged for commit.
#     Worse with `cp` and a tracked SYMLINK at the path — `cp` dereferences the
#     destination, so the secret was written THROUGH the link to a file outside
#     the repository, destroying it, and `cmd_create` resolves branches from
#     `refs/remotes/origin/`, so the write target was chosen by committed branch
#     content. And `--exclude-standard` is evaluated against ROOT's
#     `.gitignore`: on a branch that predates the ignore rule the copy deposited
#     a secret as an untracked, NON-ignored file that `git add -A` would commit.
#
# (3) EVERY ADMITTED FILE THAT DOES NOT ARRIVE IS NAMED ON STDERR. The first
#     version's defects were invisible because a non-copy had no channel at all
#     — its one "warns" test asserted the exit code and never the warning, so
#     deleting the warning branch survived mutation. If a file reaches the copy
#     loop and does not arrive, a line says which file and why.
#
#     ADMITTED is the load-bearing word, and the earlier wording here got it
#     wrong twice over: it said "every non-arrival ... the rule now has no
#     exceptions ... silence means the file arrived", and then named an
#     exception two sentences later. A file matched by `.worktreeinclude` but
#     NOT gitignored is excluded by the AND — the same set operation that
#     selects — so it never enters the loop and there is nothing to report
#     about it. That is also the likeliest thing a user gets wrong, so both the
#     README and docs/troubleshooting.md now state it as the one silent case
#     rather than asserting the inverse. The absolute was repeated in both of
#     them, where it was a false promise pointed at the commonest mistake.
#
# (4) THE DIAGNOSTIC BRANCHES ON WHY. The second version refused any path git
#     quoted, with a message blaming a control character. git also quotes on `"`
#     and `\`, and those names resolve perfectly — so a declared, gitignored
#     file was refused and told the opposite of the truth. Reading with `-z`
#     removes the whole class: paths arrive raw, so there is nothing to unquote
#     and no name this function cannot handle, including one with a newline in
#     it (measured: a glob or a directory pattern CAN gitignore such a path, so
#     it does reach this loop).
#
# NOT retrofitted onto an existing worktree: `cmd_create` returns early when the
# directory exists, so adding an entry later does not reach worktrees already
# created. Stated in ISSUE-130's Scope as out.
#
# stdout is the worktree path and nothing else — callers do
# `WT="$(bash scripts/wt_setup.sh …)"` — so every line here goes to stderr. A
# copy that fails warns and does not fail creation: refusing to create a
# worktree because one optional file could not be copied would block legitimate
# work.
_WTI_LOG_CAP=20

# `git check-ignore --stdin` parses every record as a PATHSPEC, not as a
# pathname, and a leading `:` is pathspec magic. That is the fifth review's
# Critical and it broke in BOTH directions at once:
#
#   * `:(glob)x` and `:!x` are magic this command does not support, so it exits
#     128 — and batched over `--stdin` that aborts the whole stream, which is
#     the whole-set abort of rounds 3 and 4 for a third time, through a hazard
#     neither symlink control covers.
#   * a bare leading `:` is consumed as an EMPTY magic signature, so git answers
#     about the path minus the colon. Measured: `:secrets.env` is untracked and
#     NOT ignored (`git status` -> `?? :secrets.env`) while `secrets.env` is
#     ignored, and the oracle reported `:secrets.env` as ignored — so the AND
#     was defeated and the file was copied, landing a committable secret in the
#     worktree. That is the exact harm this feature's destination checks exist
#     to prevent.
#
# `--literal-pathspecs` is NOT the fix: `check-ignore` rejects it outright
# (`pathspec magic not supported by this command: 'literal'`) — measured. A
# leading `./` is, because it makes the record a path from the start. Measured
# at git 2.44.0, same repo: `./:secrets.env` -> exit 1, correctly NOT ignored;
# `./:(glob)x.keep` -> exit 0, correctly ignored, no fatal; ordinary paths
# unchanged. git echoes the prefix back verbatim and still in input order, so
# the lockstep below compares the prefixed form on both sides.
#
# It is also the same transform SPEC-114 route (c) already applies to the RED
# gate's scope, for the same reason: a path handed to git as an argument is a
# pathspec until you make it look like a path.
_WTI_SPEC_PREFIX="./"

# What is left to check once the pre-pass has screened the destination's
# symlinks, in the order whose diagnosis is correct: a path the branch TRACKS is
# reported as tracked rather than as "not gitignored", because `check-ignore`
# reports nothing for a tracked path and the ignore answer alone would misname
# it.
#
# The symlink cases are NOT here. They have to run before the batched
# `check-ignore` call, which fatals on a path beyond a symlink and loses the
# whole stream — see `_wti_dest_symlink`.
#
# Echoes the verdict rather than copying, so the caller owns the counters.
_wti_verdict() {
  local root="$1" wt_path="$2" rel="$3" dest_ignores="$4"
  if [ ! -f "$root/$rel" ]; then
    # Deliberately does NOT enumerate causes. The earlier wording named "a
    # dangling symlink, a directory, or a nested repository" and a symlink to a
    # device node is none of those, so the message asserted something false —
    # the same defect class as the quoted-path message this rework removed.
    echo "skip|$rel is declared and gitignored, but \`test -f\` does not see a" \
         "regular file at it in this checkout, so there is nothing to copy"
    return 0
  fi
  if [ -e "$wt_path/$rel" ]; then
    echo "skip|not copying $rel — the worktree already has it (the branch" \
         "tracks this path)"
    return 0
  fi
  if [ "$dest_ignores" != "1" ]; then
    echo "skip|not copying $rel — the worktree's branch does not gitignore it," \
         "so the copy would be committable"
    return 0
  fi
  echo "copy|"
}

# Ask one tree which of these paths it ignores, surviving a path it refuses to
# be asked about.
#
# THIS IS THE FOURTH TIME the same Critical has been reported, and the first
# three fixes were all the same shape: find the form that makes `check-ignore`
# fatal, and screen it out before the batch. A batched `--stdin` call abandons
# the whole stream on one fatal, so each time, one awkward path meant NO
# declared file arrived, with NO file named and exit 0 — the exact opposite of
# this function's stated contract. The forms, in the order they were found:
#
#   round 3  a tracked symlink in the leading path
#   round 4  a bare directory entry with a trailing slash (`vendor/`)
#   round 5  pathspec magic — `:(glob)x` and a bare leading `:`
#   round 6  a path under a SUBMODULE the destination branch tracks:
#            `fatal: Pathspec './sub/app.env' is in submodule 'sub'`
#
# Round 5 claimed to have "enumerated every hostile path form". Round 6 found
# another one, which settles the question: the enumeration is not the control.
# So the batch is no longer required to succeed. When it fails, each path is
# asked individually; whichever ones git refuses are refused BY NAME and the
# rest are answered normally. A fifth form needs no new screening.
#
# Cost: the fast path is unchanged (one subprocess). The fallback is one
# subprocess per candidate, and it runs only after a fatal — which is the right
# trade, because the alternative measured four times is losing the entire set.
_wti_ignored_in() {
  local dir="$1" in_file="$2" out_file="$3" refused_file="$4" label="$5"
  local rc=0
  : > "$out_file"
  : > "$refused_file"

  (cd "$dir" && git check-ignore -z --stdin) < "$in_file" \
      > "$out_file.spec" 2>/dev/null || rc=$?
  if [ "$rc" -lt 2 ]; then
    _wti_strip_records < "$out_file.spec" > "$out_file"
    return 0
  fi

  # A fatal names at most the path it choked on, and git may have stopped
  # anywhere in the stream, so nothing about the batch output is trustworthy.
  # Start over, one at a time.
  echo "worktree.sh: $label refused a path (git check-ignore exited $rc);" \
       "asking about each declared path separately" >&2
  local rec stripped
  while IFS= read -r -d '' rec; do
    [ -n "$rec" ] || continue
    stripped="${rec#"$_WTI_SPEC_PREFIX"}"
    rc=0
    printf '%s\0' "$rec" | (cd "$dir" && git check-ignore -z --stdin) \
        > /dev/null 2>&1 || rc=$?
    case "$rc" in
      0) printf '%s\0' "$stripped" >> "$out_file" ;;
      1) ;;
      *) printf '%s\0' "$stripped" >> "$refused_file" ;;
    esac
  done < "$in_file"
  return 0
}

# Make each NUL record a path rather than a pathspec, and undo it. Written with
# `sed -z`... no: `sed -z` is GNU-only and this repo has already shipped one
# BSD-only idiom that CI caught. `tr` cannot do it either, because it is a
# per-record prefix and not a character map. A read loop is the portable answer,
# and it runs once per record rather than per candidate, so it does not touch
# the constant-subprocess bound.
_wti_prefix_records() {
  local rec
  while IFS= read -r -d '' rec; do
    [ -n "$rec" ] || continue
    printf '%s%s\0' "$_WTI_SPEC_PREFIX" "$rec"
  done
}

# stdin minus the NUL records in $1, order preserved. Written as a shell loop
# over a bracketed string rather than `grep -z`, which is GNU-only, and `comm
# -z`, which does not exist — both measured earlier in this issue.
_wti_without_records() {
  local drop_file="$1" nl='
' dropped rec
  dropped="$nl$(tr '\0' '\n' < "$drop_file")$nl"
  while IFS= read -r -d '' rec; do
    [ -n "$rec" ] || continue
    case "$dropped" in
      *"$nl$rec$nl"*) continue ;;
    esac
    printf '%s\0' "$rec"
  done
}

_wti_strip_records() {
  local rec
  while IFS= read -r -d '' rec; do
    [ -n "$rec" ] || continue
    printf '%s\0' "${rec#"$_WTI_SPEC_PREFIX"}"
  done
}

# Does the worktree have a symlink AT `$rel`, or anywhere above it?
#
# `cp` writes through either, and `git check-ignore` refuses such a path outright
# (`fatal: pathspec '…' is beyond a symbolic link`), which with a batched
# `--stdin` call aborts the WHOLE stream — so one monorepo-shaped path was
# refusing every declared file and naming none of them. Checked here, per path,
# before the batch, so the refusal names the file and the rest of the set still
# arrives.
#
# Echoes which case it found, because the two have different messages: a symlink
# at the path is the file the project declared, a symlink above it is a
# directory the project did not mention.
#
# The trailing slash is stripped FIRST, and that is the whole of the fourth
# review's Critical. `git ls-files -o -i` emits a bare directory entry WITH a
# trailing slash at a nested-repository boundary (`vendor/`), and under that
# form both controls were blind: `[ -L "$wt/vendor/" ]` is FALSE because the
# slash dereferences, and splitting `vendor/` on `/` yields one component, so a
# walk that stops one short never ran. `check-ignore` still fatals on it, so the
# whole-set abort this function exists to prevent was reachable exactly as
# before — measured end to end, with `.env.local` absent and no file named.
_wti_dest_symlink() {
  local wt_path="$1" rel="$2" prefix=""
  # EVERY trailing slash, not one. `${2%/}` strips a single one, so `link//`
  # still reached the component walk as one empty-tailed path and reported
  # "no symlink" for a path that has one — found by re-running the mutant this
  # issue had excused as equivalent, which it was not.
  while [ "${rel%/}" != "$rel" ]; do
    rel="${rel%/}"
  done
  [ -n "$rel" ] || return 1
  if [ -L "$wt_path/$rel" ]; then
    echo "at"
    return 0
  fi
  # `set -f` is GLOBAL shell state, not function-local like `IFS` above, so it
  # is restored to what the caller had rather than switched off. Nothing in this
  # kit enables it today — measured — which is exactly why an unconditional
  # `set +f` would sit here unnoticed until something did.
  local restore_noglob=""
  case "$-" in *f*) restore_noglob="set -f" ;; esac
  local IFS=/
  set -f
  # Word splitting on `/` is the point; the glob guard above is why it is safe.
  # shellcheck disable=SC2086
  set -- $rel
  set +f
  # An explicit `if`, not `${restore_noglob:+$restore_noglob}`: `local IFS=/` is
  # still in scope here, so that expansion does NOT word-split and bash looked
  # for a command literally named `set -f`. Measured — the probe reported
  # `set -f: command not found` and the caller's noglob stayed off.
  [ -z "$restore_noglob" ] || set -f
  # Stops one short: the final component was tested above, as `at`.
  while [ "$#" -gt 1 ]; do
    prefix="$prefix$1"
    if [ -L "$wt_path/$prefix" ]; then
      echo "above"
      return 0
    fi
    prefix="$prefix/"
    shift
  done
  return 1
}

copy_worktree_includes() {
  local root="$1" wt_path="$2"
  local include="$root/.worktreeinclude"
  # ABSENT is silent: the project is not using the feature, so there is nothing
  # to report. PRESENT BUT UNUSABLE is not the same thing, and returning
  # silently there is the entry-point instance of the silence this function's
  # header forbids — a directory or a dangling symlink at that name means the
  # author meant to declare something.
  if [ ! -f "$include" ]; then
    if [ -e "$include" ] || [ -L "$include" ]; then
      echo "worktree.sh: WARNING no declared file was copied —" \
           ".worktreeinclude exists but is not a readable regular file" >&2
    fi
    return 0
  fi

  local tmp skipped_early=0
  if ! tmp="$(mktemp -d "${TMPDIR:-/tmp}/wti.XXXXXX" 2>/dev/null)"; then
    echo "worktree.sh: WARNING no declared file was copied — could not create a" \
         "temporary directory under ${TMPDIR:-/tmp}" >&2
    return 0
  fi
  # EXIT ONLY, and the signal list is the fourth review's High. A trap handler
  # without an `exit` RESUMES the interrupted command, so trapping HUP/INT/TERM
  # here SWALLOWED the signal: bash ran `rm -rf "$tmp"` and then carried on
  # through a function whose working files had just been deleted underneath it,
  # where every emptiness guard reads the deletion as "the project declares
  # nothing". Measured on this exact shape — SIGTERM mid-run gave rc 0, the
  # worktree path on stdout, and NOT ONE declared file copied, silently.
  #
  # EXIT alone is both sufficient and correct: bash runs an EXIT trap when it
  # dies from a fatal signal, so the directory is still removed, and the abort is
  # honoured. Measured, same harness: `EXIT HUP INT TERM` -> rc 0, resumed;
  # `EXIT` -> rc 143, not resumed, nothing leaked.
  #
  # What this does NOT cover (ISSUE-139): a signal that lands after `mktemp -d`
  # above and before this statement kills bash with no trap installed, and an
  # empty directory stays in TMPDIR. The window is two statements wide and the
  # cost is one empty directory, so it is left; the signal test sends its
  # signal from the copy's pause, after this line, for that reason.
  trap 'rm -rf "$tmp"' EXIT

  # 1. Declared AND untracked, listed FROM THE REPO ROOT — which is the premise
  #    the fatal-path analysis below rests on. Three forms make `check-ignore`
  #    fatal and none is screened by the pre-pass: `..`, `../x` and an absolute
  #    path. They are unreachable only because `ls-files` reports paths relative
  #    to the root. Measured: the same command run from a subdirectory emits
  #    `deep/a.env`, a path that resolves to nothing from the root, so if
  #    `$root` ever became the caller's cwd this would both miss files and
  #    fatal. (An empty record is guarded separately, in the loop.)
  #
  #    `-z` so git never quotes a path: with
  #    `core.quotePath=false` a non-ASCII name still arrives raw, but `"`, `\`
  #    and any control character are C-quoted regardless, and a quoted name
  #    resolves to nothing on disk (fix 4).
  #
  #    A FAILURE here is not an empty set. `.worktreeinclude` unreadable,
  #    `$TMPDIR` unwritable, or any other non-zero exit used to return silently,
  #    which is the same "failure read as emptiness" the two `check-ignore`
  #    calls below are guarded against — found by the re-review, which reached
  #    it three ways.
  local rc=0
  (cd "$root" && git ls-files -z -o -i --exclude-from="$include") \
      > "$tmp/matched" 2>/dev/null || rc=$?
  if [ "$rc" -ne 0 ]; then
    echo "worktree.sh: WARNING no declared file was copied — this checkout" \
         "could not be asked which declared paths it has (git ls-files exited" \
         "$rc; is .worktreeinclude readable?)" >&2
    rm -rf "$tmp"
    trap - EXIT
    return 0
  fi
  if [ ! -s "$tmp/matched" ]; then
    rm -rf "$tmp"
    trap - EXIT
    return 0
  fi

  # 2. ... AND gitignored HERE. rc=1 means "none of them are", which is not an
  #    error; rc>=2 is a real failure and must not be read as an empty set
  #    (fix 1).
  # Prefixed on the way in, and the prefix is stripped back off on the way
  # out, so everything downstream still works in plain repo-relative paths.
  _wti_prefix_records < "$tmp/matched" > "$tmp/matched.spec"
  rc=0
  _wti_ignored_in "$root" "$tmp/matched.spec" "$tmp/admitted" \
      "$tmp/root-refused" "this checkout" || rc=$?
  while IFS= read -r -d '' rel; do
    [ -n "$rel" ] || continue
    echo "worktree.sh: WARNING not copying $rel — this checkout refuses to say" \
         "whether it gitignores that path, so it is not admitted" >&2
    skipped_early=$((skipped_early + 1))
  done < "$tmp/root-refused"
  if [ ! -s "$tmp/admitted" ]; then
    rm -rf "$tmp"
    trap - EXIT
    return 0
  fi

  # 2b. Drop the paths the destination cannot even be ASKED about, before
  #     asking. `git check-ignore` applies PATHSPEC_SYMLINK_LEADING_PATH and
  #     dies with `fatal: pathspec '…' is beyond a symbolic link`, and because
  #     the candidates are batched over `--stdin` that fatal aborts the WHOLE
  #     stream — so one monorepo-shaped path (a branch tracking `config` as a
  #     symlink into a shared directory) was refusing every declared file and
  #     naming none of them. Refused by name here instead, which is also the
  #     right verdict on its own terms: `cp` writes through a leading symlink
  #     exactly as it writes through one at the path itself.
  local rel skipped=0 where
  : > "$tmp/candidates"
  skipped=$((skipped + skipped_early))
  while IFS= read -r -d '' rel <&3; do
    [ -n "$rel" ] || continue

    # A directory entry can never be copied — `cp` has no `-r` here — and it is
    # also the form that defeated both symlink tests, so it leaves before the
    # batch rather than being refused by `[ -f ]` after it.
    case "$rel" in
      */)
        echo "worktree.sh: WARNING not copying $rel — it is a directory entry" \
             "(git reports one at a nested repository), and this copier copies" \
             "files" >&2
        skipped=$((skipped + 1))
        continue
        ;;
    esac

    where="$(_wti_dest_symlink "$wt_path" "$rel")" || where=""
    case "$where" in
      at)
        echo "worktree.sh: WARNING refusing to copy $rel — the worktree has a" \
             "symlink there and copying would write through it" >&2
        skipped=$((skipped + 1))
        continue
        ;;
      above)
        echo "worktree.sh: WARNING refusing to copy $rel — the worktree has a" \
             "symlink in the path above it and copying would write through" \
             "that" >&2
        skipped=$((skipped + 1))
        continue
        ;;
    esac
    printf '%s\0' "$rel" >> "$tmp/candidates"
  done 3< "$tmp/admitted"
  if [ ! -s "$tmp/candidates" ]; then
    if [ "$skipped" -gt 0 ]; then
      echo "worktree.sh: $skipped declared file(s) not copied — see the" \
           "WARNING lines above" >&2
    fi
    rm -rf "$tmp"
    trap - EXIT
    return 0
  fi

  # 3. ... AND gitignored AT THE DESTINATION, which is a different branch with a
  #    different `.gitignore` (fix 2). Same distinction between "none" and
  #    "could not tell".
  _wti_prefix_records < "$tmp/candidates" > "$tmp/candidates.spec"
  rc=0
  _wti_ignored_in "$wt_path" "$tmp/candidates.spec" "$tmp/dest" \
      "$tmp/dest-refused" "the new worktree" || rc=$?
  # A path the destination refuses to answer about is refused by name, and the
  # direction is closed: an unknown ignore status is not a licence to deposit a
  # secret. It is removed from the candidate stream so the lockstep below still
  # lines up.
  if [ -s "$tmp/dest-refused" ]; then
    while IFS= read -r -d '' rel; do
      [ -n "$rel" ] || continue
      echo "worktree.sh: WARNING not copying $rel — the new worktree refuses" \
           "to say whether its branch gitignores that path" >&2
      # `skipped`, not `skipped_early`: this runs AFTER the pre-pass folded
      # `skipped_early` in, so incrementing that one here would drop these from
      # the summary count. Caught by the summary saying "1" for two refusals.
      skipped=$((skipped + 1))
    done < "$tmp/dest-refused"
    _wti_without_records "$tmp/dest-refused" < "$tmp/candidates" \
        > "$tmp/candidates.kept"
    mv "$tmp/candidates.kept" "$tmp/candidates"
  fi

  # `check-ignore` emits its matches in INPUT order (measured), so `dest` is a
  # subsequence of `admitted` and the two streams walk in lockstep — no
  # per-path membership test, and no pattern file, which a path containing a
  # newline could not appear in anyway. If the assumption ever broke, a
  # dest-ignored path would be read as not-ignored and REFUSED, so the failure
  # direction is to copy nothing; the leftover check after the loop reports it
  # rather than leaving it silent.
  exec 3< "$tmp/candidates"
  exec 4< "$tmp/dest"
  local pending=""
  IFS= read -r -d '' pending <&4 || pending=""

  local copied=0 verdict reason dest_ignores rel_dir
  while IFS= read -r -d '' rel <&3; do
    [ -n "$rel" ] || continue
    dest_ignores=0
    # No `[ -n "$pending" ]`: `rel` is already non-empty here, and an empty
    # `pending` can never equal it — a guard that cannot fire is the dead code
    # this repo forbids.
    if [ "$rel" = "$pending" ]; then
      dest_ignores=1
      IFS= read -r -d '' pending <&4 || pending=""
    fi

    verdict="$(_wti_verdict "$root" "$wt_path" "$rel" "$dest_ignores")"
    reason="${verdict#*|}"
    case "$verdict" in
      skip\|*)
        echo "worktree.sh: WARNING $reason" >&2
        skipped=$((skipped + 1))
        continue
        ;;
    esac

    # `$(dirname …)` strips every trailing newline from its output, so a
    # declared, gitignored, perfectly resolvable path whose DIRECTORY component
    # ends in a newline had `mkdir` create the wrong name and `cp` then fail —
    # blocking legitimate work AND leaving a spurious empty directory in the
    # worktree. Parameter expansion has no such loss, and removes a subprocess
    # per copied file as well. (`${rel%/*}` is the whole path when there is no
    # slash, hence the case.)
    case "$rel" in
      */*) rel_dir="${rel%/*}" ;;
      *) rel_dir="" ;;
    esac
    if { [ -z "$rel_dir" ] || mkdir -p "$wt_path/$rel_dir" 2>/dev/null; } &&
       cp "$root/$rel" "$wt_path/$rel" 2>/dev/null; then
      copied=$((copied + 1))
      if [ "$copied" -le "$_WTI_LOG_CAP" ]; then
        echo "worktree.sh: copied $rel" >&2
      fi
    else
      echo "worktree.sh: WARNING could not copy $rel into the worktree" >&2
      skipped=$((skipped + 1))
    fi
  done
  exec 3<&-
  exec 4<&-

  # A LEFTOVER answer means the destination reported a path the loop never
  # reached in that order, which is the only desync this can detect — and it is
  # enough, because `pending` can be empty only when every answer was matched in
  # order. The re-review asked for a count as well; a count cannot add anything,
  # since `pending` empty already implies `consumed == total`, and a guard that
  # cannot fire is the dead code this repo forbids.
  #
  # What it deliberately does NOT claim to catch is an answer the oracle never
  # gave. That is indistinguishable from "the branch does not ignore this path",
  # which is the correct reading of silence from `check-ignore` — so the refusal
  # printed in that case states exactly what the oracle reported, and the
  # direction is closed (nothing is copied).
  if [ -n "$pending" ]; then
    echo "worktree.sh: WARNING the destination reported an ignore answer for a" \
         "path this loop never reached in that order, so some declared files" \
         "were not copied — this is a bug in worktree.sh, not in your project" >&2
    skipped=$((skipped + 1))
  fi
  if [ "$copied" -gt "$_WTI_LOG_CAP" ]; then
    echo "worktree.sh: copied $copied file(s) total" \
         "($((copied - _WTI_LOG_CAP)) more not listed)" >&2
  fi
  if [ "$skipped" -gt 0 ]; then
    echo "worktree.sh: $skipped declared file(s) not copied — see the WARNING" \
         "lines above" >&2
  fi
  rm -rf "$tmp"
  trap - EXIT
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
