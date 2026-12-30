# SPEC-162: Say when a failed dependency install is the likely cause of a test-phase verdict

> Linked Issue: ISSUE-162 (item 1)
> Status: `accepted`
> Date: 2026-12-30
> Author: kit maintainer

## Problem

`verify_implement_test` calls `_ensure_deps_installed(wt, cwd)` and ignores the
`False` it returns (scripts/verify_checkpoint.py, `verify_implement_test`).
Measured 2026-12-30 with a project whose `npm ci` fails and whose test needs a
package the install would have provided. The phase prints:

```
  Installing JS dependencies in worktree (npm ci)...
  WARN: npm ci failed (exit 1)
FAIL: npm test failed (exit 1)
```

The verdict is right, since the tests did not pass. The FAIL line, however,
reads as a code failure, and the developer or agent acting on it starts
debugging the code. ISSUE-157 put "whether a failed install should fail the
phase" out of scope, because deciding it changes the phase's contract.

## Context

- **What "install failed" covers today** (`_ensure_deps_installed`):
  - JS: an install runs only when `package.json` exists and `node_modules/` does
    not. It fails on a non-zero exit, including an undeterminable yarn major
    (ISSUE-157).
  - Python: `uv sync` runs whenever `pyproject.toml` exists, with
    `pip install -e .` as the fallback. It fails when both exit non-zero.
- **Python's failure is often harmless.** `uv sync` runs on every invocation,
  so an offline run with an already-built `.venv` fails to sync and still has
  every dependency. A refusal there blocks legitimate work.
- **A pass after a failed install is not a new false pass.** For JS, a pass
  means every module resolved somewhere. When "somewhere" is a parent
  directory, SPEC-160's report already WARNs, and when the worktree has no
  `node_modules/` at all it says so. For Python, a pass means the existing
  environment had the modules.
- **The ISSUE-156 bar.** A finding is fixed only if it licenses a false pass or
  blocks legitimate work. This one does neither as the code stands. The
  defect is attribution: a FAIL whose stated cause is wrong.

## Options

### Option A: Fail the phase when the install fails
- **Approach**: If `_ensure_deps_installed` returns False, print
  `FAIL: dependency install failed` and return False before any test runs.
- **Pros**:
  - The verdict names the real cause, and no test time is spent.
- **Cons**:
  - It refuses the offline Python run with a working `.venv`, which passes
    today.
  - It changes the exit contract of a phase that `/implement` and `/review`
    both gate on.
- **Trade-off**: +1 new refusal class, covering every failed install including
  the offline-with-`.venv` Python case that passes today; 0 test runs after a
  failed install.

### Option B: Attribute, don't refuse
- **Approach**: Run the tests exactly as now, and remember that the install
  failed.
  - If the test phase then FAILs, the FAIL block adds one line saying the
    dependency install above failed and is a likely cause, so the install is
    the first thing to check.
  - If it passes, a WARN says the tests passed on dependencies this run's
    install did not provide.
  - Exit codes do not change.
- **Pros**:
  - No contract change. The offline Python case still passes, now with a WARN.
  - The misattribution measured above is fixed where the reader looks: on the
    FAIL itself.
- **Cons**:
  - Test time is still spent after a failed install.
- **Trade-off**: 0 exit-code changes; +1 output line on the failed-install path
  only; 0 lines on every run whose install succeeded or was skipped.

### Option C: Refuse only when the dependencies are verifiably absent
- **Approach**: Option B, plus a FAIL before the tests when the install failed
  and the project has no installed dependencies at all. For JS that is "no
  `node_modules/` after the attempt". Python keeps Option B, because its
  environment cannot be checked as cheaply.
- **Pros**:
  - It closes the JS run whose every package resolves from a parent
    directory, which today is a WARN-ed pass (SPEC-160).
- **Cons**:
  - It refuses a JS project whose `package.json` declares no dependencies and
    whose install fails. That project's tests pass today.
  - It adds a second refusal rule next to SPEC-160's report.
- **Trade-off**: +1 refusal, for JS runs with a failed install and no
  `node_modules/`; Python unchanged from Option B.

## Decision

**Chosen: Option B** (accepted by the owner, 2026-12-30)

The measured defect is attribution, not the verdict, and Option B fixes it
with "0 exit-code changes; +1 output line on the failed-install path only".
Option A's "+1 new refusal class" blocks the offline Python run, which is
legitimate work. Option C's one extra refusal covers a case SPEC-160 already
reports, and it would refuse a dependency-free project.

## Trade-offs Accepted

- Tests still run after a failed install, so the time is spent.
- A pass after a failed install remains a pass. The WARN says so, and SPEC-160
  covers the JS case where the modules came from a parent directory.
- The decision is only as good as the WARN's visibility: an agent that reads
  only exit codes sees no difference.

## Migration

1. `verify_implement_test` keeps the result of
   `_ensure_deps_installed(wt, cwd)`.
2. On every FAIL return that follows a failed install, the phase prints one
   line after the FAIL line. That line says the dependency install above
   failed, so the failure may be the install's and not the code's, and that
   the install is the thing to fix first.
3. On a pass that follows a failed install, the phase prints one WARN line
   saying the tests passed on dependencies this run's install did not provide.
4. Nothing else in the phase's output changes, and neither does any exit code.
5. Tests:
   - The measured shape (JS, failing install, failing test): the added line is
     present and the exit code is unchanged.
   - A failing install followed by a passing test: the WARN, exit 0.
   - A successful or skipped install followed by a failing test: no added line.
   - Python, `uv sync` and `pip` both failing with tests passing: the WARN,
     exit 0.
   - Mutation-check the condition that the install failed.
6. README "Gates and installing": one sentence describing the added line.

## Rollback

`git revert` of the implementation commit. Only output lines change, so
nothing downstream depends on them. The signal for rollback would be an agent
treating the added line as the verdict and skipping the tests' own output.

## Open Questions

- Whether Option C's JS refusal is worth adding if a field run shows a
  WARN-ed pass with no `node_modules/` reaching a merge. Owner: kit
  maintainer, by the next field run on a JS project.
