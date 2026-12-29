# SPEC-158: One copy of `docs/test_plan.md` per `/implement` run — the worktree's — and a WARN when the copy a new worktree will get is not the one on disk

> Linked Issue: ISSUE-158
> Status: `draft`
> Date: 2026-12-30
> Author: kit maintainer

## Problem

During `/implement` the same document is read from two places
(`scripts/verify_checkpoint.py`, tag `claude-dev-kit--v0.12.0`):

| reader | phase | copy it reads |
|---|---|---|
| `verify_implement_test_plan` | `test-plan` | main checkout (`_repo_root()`) |
| `_test_plan_has_high_risk(_repo_root())` | `tests-written` (integration-test WARN) | main checkout |
| `_test_plan_has_high_risk(_repo_root())` | `test` (are gates blocking?) | main checkout |
| `_e2e_gate_disabled(platform, wt_path)` | `tests-written` (SPEC-146 relaxation) | issue worktree |
| `_run_verify_gates(str(wt))` → `read_gate_config` | `test` (Gate Overrides) | issue worktree |

The worktree's copy is what the branch carries and what merges. The main
checkout's copy is whatever is on disk there, committed or not. `worktree.sh
create` cuts a new branch from `git symbolic-ref --short HEAD` of the main
checkout (`source=new-from-base`); `.worktreeinclude` copies gitignored files
only. So the two copies differ whenever the main checkout's plan is untracked
or has uncommitted edits. That is the state the documented flow leaves: the
kickoff skill has no commit step, and the README invites editing the plan to
override defaults.

Measured 2026-12-29 on an Expo SDK 58 project (issues `Platform: mobile`),
plan untracked on the base branch with Gate Overrides `e2e-web | no`,
`e2e-mobile | no`, `load | no`, and a fresh worktree that therefore has no plan:

- `--phase test-plan` → `PASS: test_plan.md exists with 4 risk-assessed flow(s)`;
- `--phase tests-written`, `UI: true` issue with a unit test only →
  `FAIL: ISSUE-003 is a UI issue but no e2e test files found` — the SPEC-146
  relaxation is not applied, because the worktree has no Gate Overrides;
- `--phase test` → "High-risk flows detected in test_plan.md — gates are
  BLOCKING" (main checkout's Risk Matrix), then `GATE SKIP: e2e-web [blocking]
  … No tests/e2e/ directory found` instead of "Disabled by gate_overrides in
  test_plan.md" (worktree's absent Gate Overrides).

One run took the Risk Matrix from one copy and the gate switches from the
other, and no line said which.

## Options

### Option A: the worktree's copy is authoritative for every reader

Every reader that runs once a worktree exists reads the worktree's copy, as
`_e2e_gate_disabled` already does (SPEC-146; the comment above its
`read_gate_config` call records why). `test-plan`, which runs before the
worktree exists, additionally checks the copy a worktree WILL get against the
one on disk. Once a worktree exists, a reader says which copy it read whenever
the two differ or the worktree has none. `/kickoff` ends by listing what must
be committed before `/implement`.

Sub-choice: what `test-plan` does when the copies will differ — FAIL or WARN.

### Option B: fall back to the main checkout's copy when the worktree has none

Cheapest. Brings back "answered about a different file" for exactly that case
(the gate itself still runs against the worktree), and does nothing for a plan
that is tracked but modified.

### Option C: `/kickoff` commits the planning documents

Removes the common case at its source. Changes kickoff's contract, which today
writes and never commits; and anything else that writes the plan (a user
editing it by hand, per README) is still uncovered.

### Rejected: copy `docs/test_plan.md` into the worktree via `.worktreeinclude`

Recorded so it is not re-proposed. The copy would sit uncommitted in the
worktree: the run would see the right configuration, but the branch would not
carry it, so it vanishes at merge and the next branch is back in the measured
state. It also makes a tracked file look like a gitignored one to
`.worktreeinclude`, which exists for files that cannot be committed.

## Trade-offs

- **FAIL vs WARN in `test-plan` is coupled to Option C.** Under Option A with
  FAIL and without Option C, the documented flow — kickoff, then `/implement`,
  nothing committed in between — fails its first `/implement` every time. That
  is a control blocking legitimate work. FAIL is only defensible together with
  a kickoff that commits.
- **WARN leaves the gap open to an agent that ignores it.** The run continues
  on the worktree's copy. Mitigation: the WARN names the remedy, and every later
  phase repeats which copy it read while the copies differ, so the state is
  stated at every reader rather than once.
- **Option A changes which Risk Matrix decides blocking** when the two copies
  differ: the branch's. If the main checkout has uncommitted High rows the
  branch lacks, gates that were blocking in 0.12.0 become non-blocking. That is
  the configuration the branch will merge with; the line that decides it names
  the file.

## Decision

**Option A + WARN; kickoff lists, does not commit.**

1. **Readers once a worktree exists** (`tests-written`, `test`) read
   `<worktree>/docs/test_plan.md` for the Risk Matrix, as they already do for
   Gate Overrides.
   - When the worktree's copy and the main checkout's copy differ (byte
     comparison), or the worktree has none while the main checkout has one,
     the phase prints one line naming the copy it read and where the other one
     is. Identical copies print nothing new.
   - When copies differ, the "gates are BLOCKING" line names the file the
     decision was read from.
   - **One fail-closed exception.** When the worktree has NO copy and the main
     checkout has one, the blocking decision in `test` (and the integration-test
     WARN in `tests-written`) uses the main checkout's Risk Matrix, as 0.12.0
     did. Reading "no Risk Matrix" as "no High risks" would turn blocking gates
     non-blocking because a file is missing — a relaxation reached by accident.
     Gate Overrides are not affected: the gates read the worktree, which has
     none, so they run with defaults, which is the stricter configuration.
     The line from 1. says so.
2. **`test-plan` checks the copy the worktree will be read from**, and prints
   `WARN:` instead of `PASS:` — exit 0 either way — when it differs from the
   main checkout's file. The comparison target depends on how `worktree.sh
   create` will source the branch:

   | state | worktree.sh source | compared against |
   |---|---|---|
   | an issue worktree already exists | — | that worktree's `docs/test_plan.md` on disk |
   | a local `issue/<ISSUE-ID>…` branch exists | `local-ref` | `git show <branch>:docs/test_plan.md` |
   | only `origin/issue/<ISSUE-ID>…` exists | `remote-tip` | `git show origin/<branch>:docs/test_plan.md` |
   | neither | `new-from-base` | `HEAD`: `git ls-files --error-unmatch`, then `git diff --quiet HEAD --` |

   Branches are matched on `issue/<ISSUE-ID>` followed by `-`, `/` or the end
   of the name (the slug boundary `_find_worktree_path` uses). When several
   branches match — a Spec-Required issue has `-spec` and an implementation
   branch — each is compared, and the WARN names every one that differs. A
   comparison that cannot be made (a `git` call fails) is a WARN, never a PASS.
   Risk Matrix validation (FAIL on missing file or empty matrix) is unchanged.
3. **`/kickoff`'s final report** lists the files it wrote that `/implement`
   reads from the issue branch, and says to commit them on the base branch
   before `/implement`. Kickoff does not commit.

Not changed: `issues.md` is still read from the main checkout by design;
what a gate does once configured.

## Migration

None. A project whose plan is tracked, clean, and identical in the worktree
sees 0.12.0's output. A project in the measured state sees a WARN in
`test-plan` and one extra line in `tests-written` and `test`.

## Rollback

`git revert` of the implementation PR restores 0.12.0's readers. This SPEC
stays as the decision record.

## Open Questions

- Whether the WARN should become a FAIL once a later release makes kickoff
  commit (Option C). Deferred: needs its own SPEC because it changes kickoff's
  contract.
