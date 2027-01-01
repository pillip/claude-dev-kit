# SPEC-135: Read which test files failed on the npm RED leg, and say so when they cannot be read

> Linked Issue: ISSUE-135 (and ISSUE-119, whose route (e) this decides)
> Status: `accepted`
> Date: 2027-01-01
> Author: kit maintainer

## Problem

`implement/red` on the npm leg certifies RED for any non-zero exit that the
SPEC-179 and SPEC-180 filters do not refuse. It does not know which tests
ran. Two measured consequences remained in 0.13.8:

- A run wider than the scope certifies RED off a standing failure while the
  branch's own test passes. `"test": "jest #"` does it: npm appends the
  scope after the `#`, the whole suite runs, and an unrelated failing file
  exits 1.
- A mocha run that executed nothing certifies RED, and a mocha project the
  kit cannot identify gets its scope deleted by the kit's own flag.

## Context

- SPEC-103: output parsing on this leg is a **refusal filter**. It may
  remove a PASS and may never add a refusal against legitimate work.
- SPEC-179: a test file that fails to LOAD is RED (TDD's first RED imports
  what is not written yet). A run that loaded no test file is not.
- ISSUE-137 (SPEC-137) already runs a first-command runner directly for
  compound scripts.
- Measured on npm 11.5.2, node v22.18.0, jest 30.5.2, vitest 4.1.10, mocha
  10.8.2 and 12.0.3. Every row below is a real run through
  `verify_implement_red`. Nothing is inferred from another runner.

### What the runners print about files

| Runner | A file that failed | A file that passed (multi-file run) | Count |
|---|---|---|---|
| jest 30.5.2 | `FAIL tests/standing.test.js` on its own line (stderr) | nothing | `Test Suites: 1 failed, 1 passed, 2 total` |
| vitest 4.1.10 | ` FAIL  tests/standing.test.js > s` (stderr); `… [ path ]` for a load failure | nothing | ` Test Files  1 failed \| 1 passed (2)` |
| mocha 10.8.2, 12.0.3 | no file name; `N failing` | nothing | `N passing` / `N failing` |

Colour on (`FORCE_COLOR=1`) wraps jest's `FAIL` and splits the path into
two SGR runs; stripped, the line is the same.

### ISSUE-119's script shapes (jest 30.5.2, one standing unrelated failure)

| `scripts.test` | Scope reached jest | Scoped test passes: 0.13.8 | Scoped test fails: 0.13.8 |
|---|---|---|---|
| `jest` | yes | refused (exit 0) | RED |
| `jest #` | **no** (`Ran all test suites.`) | **RED — false** | RED |
| `jest; true` | yes, direct run (ISSUE-137) | refused | RED |
| `jest && true` | yes, direct run | refused | RED |
| `jest \| cat` | yes, direct run | refused | RED |

`vitest run #` behaves as `jest #` (measured).

### Mocha no-run matrix (exit and output)

| Case | 10.8.2 | 12.0.3 | 0.13.8 verdict |
|---|---|---|---|
| Spec matches no file | exit 1, `Error: No test files found: "test"` | same | RED — false |
| Reporter cannot load | exit 1, `✖ ERROR: TypeError: Could not load reporter "x":` | same | RED — false |
| `--require` of a missing module | exit 1, `✖ ERROR: Error: Cannot find module 'x'` | exit 1, `✖ ERROR: Error [ERR_MODULE_NOT_FOUND]: Cannot find package 'x' …` | RED |
| File defines no test | exit 0, `0 passing` | same | refused (exit 0) |
| Test file fails to load (`.tsx`, no loader) | exit 1, ` Exception during run: Error [ERR_INTERNAL_ASSERTION] …` | exit 1, ` Exception during run: SyntaxError: …` | RED |
| Test file imports a missing module | exit 1, ` Exception during run: … Cannot find module '../src/add'` | same class | RED |
| Unparsable `.mocharc.json` | exit 1, a node stack trace, no mocha line | same | RED |

### Mocha behind a wrapper that `package.json` does not name

The kit sends `--passWithNoTests` when it cannot identify the runner.
`./run.sh --passWithNoTests ./tests/feature.test.js`:

| Default spec | Scoped test | 10.8.2, bare flag | 10.8.2, `--passWithNoTests=true` | 12.0.3, either form |
|---|---|---|---|---|
| fails | passes | default spec ran: **RED — false** | scoped ran: refused | scoped ran: refused |
| passes | fails | default spec ran: **refused — blocks a genuine RED** | scoped ran: RED | scoped ran: RED |
| fails | fails | default spec ran: RED | scoped ran: RED | RED |

mocha up to 10.8.2 reads a bare unknown option as taking the next word as
its value. `--passWithNoTests=true` with a scope that matches nothing still
exits 0 on jest 30.5.2 (`No tests found, exiting with code 0`) and vitest
4.1.10 (`No test files found, exiting with code 0`).

## Options

### Option A: Require the scoped file to be named as failed
- **Approach**: Certify RED only when the output names a scoped file as
  failed. Refuse everything else, including mocha and any reporter the kit
  cannot read.
- **Pros**:
  - Closes every wider-run and no-run shape at once.
- **Cons**:
  - Refuses every genuine RED on mocha, TAP, node:test, ava, a custom
    reporter and a prefixed monorepo run. SPEC-103 forbids that.
- **Trade-off**: +0 false passes on jest and vitest, and 4 of 4 mocha
  genuine-RED rows above turn from certified to refused.

### Option B: Refuse only when the failed set is complete and misses the scope; say so otherwise
- **Approach**: Read the failed files jest and vitest name. When the count
  lines agree that every failed file was named, and none is a scoped file,
  refuse. When the set cannot be read completely, keep the verdict and print
  that it rests on the exit code. Add mocha's two own no-run statements to
  SPEC-179's markers. Send the flag as `=true` to an unidentified runner.
- **Pros**:
  - Closes `jest #` and `vitest run #` without refusing the shape.
  - Fixes both wrong rows of the mocha wrapper table.
  - Adds no refusal where the kit cannot read the output.
- **Cons**:
  - mocha, TAP and custom reporters stay on the exit code.
  - Three more output formats to keep current.
- **Trade-off**: -5 measured false-RED rows, +1 blocked genuine RED
  restored, +0 genuine-RED rows refused across the 40 measured rows.

### Option C: Run the runner directly for every script shape
- **Approach**: Extend ISSUE-137's direct route to a trailing comment and
  to wrappers, so the scope always reaches the runner.
- **Pros**:
  - The run is really scoped, on mocha too.
- **Cons**:
  - The direct route already took six review rounds for compound scripts,
    and a wrapper script cannot be unwrapped at all.
- **Trade-off**: +1 shape (`#`) reached, 0 wrapper shapes reached, and +1
  re-join rule to maintain per shape.

## Decision

**Chosen: Option B**

It is the only option that closes the measured false passes while refusing
0 genuine-RED rows (Option A's trade-off line refuses 4 of 4 on mocha).

1. **Failed files.** `_npm_failed_files` returns the files jest
   (`FAIL <path>`) and vitest (`FAIL <path> > …` or `… [ … ]`) name, or
   None unless the set is complete: the `Test Suites: N failed` and `Test
   Files N failed` counts sum to the number of distinct files named; no
   failure evidence that names no file is present (mocha `N failing`, TAP,
   node:test, ava, vitest `Type Errors`, vitest `Errors`); npm named no more
   failed workspace packages than there are failing summaries.
2. **Refusal.** Complete set, and no failed file shares a file name
   (without its last extension) with a scoped file: refused as
   `failed-elsewhere`, naming the files. Name-without-extension is used
   because the runner may print a package-relative path or a compiled file.
   Three conditions keep the verdict instead (PR #229 review, each a
   genuine RED the first version refused):
   - `scripts.test` is not ONE jest or vitest command (or ISSUE-137's
     direct run of one). Beside another runner — `run-p test:unit
     test:e2e`, a wrapper, `playwright test && jest` — a failure the kit
     cannot read may be the branch's own.
   - A failed file's source names a scoped file: the branch's failing case
     sits in a shared file a suite loads, and the runner names the suite.
   - A failed file cannot be opened from the worktree (a package-relative
     path), so that could not be checked.
   Round 2 of the same review added four more, each again a genuine RED:
   - The run stopped early (`--bail`): jest's `N of M total`, or a vitest
     `Test Files` line whose counts do not add up to the bracketed total.
     The branch's own test never ran.
   - A scoped file is not one the runner runs as an entry by default
     (`.test.` / `.spec.` with a js/ts extension): a helper or
     `cases/index.js` is loaded by directory, glob or alias under the
     suite's name, which the source check cannot see.
   - A failed file is one the branch changed but the kit does not scope
     (`.test.mjs`), or loads one. The comparison is against every changed
     file, not the scope alone.
   Round 3: a vitest `Test Files` line with a `skipped` count is treated
   as a run that did not run everything; a changed file's name counts in a
   failed file's source only as a whole word, and a dotfile has none; a
   failed file is read only from inside the worktree, up to 1 MB.
   The check runs whenever a failed suite or file is counted, not only
   when a failed test is: a suite that fails to load elsewhere prints
   `Test Suites: 1 failed` beside `Tests: 1 passed`.
3. **Direction when unreadable.** The run is certified, and the output says
   so: `Which test files failed could not be read from this output, so the
   verdict rests on the exit code …`. Its first line no longer says the
   branch's own tests failed. When a scoped file IS named, the first line
   keeps that claim and the second quotes the file.
4. **Mocha markers.** `Error: No test files found` and `✖ ERROR: … Could
   not load reporter` join SPEC-179's no-run markers and its workspace
   count. No other `✖ ERROR:` line is read (see Trade-offs). Both are read
   only when `scripts.test` is one mocha command — beside another command
   that one may have failed the branch's test unread — and the first only
   without a stack line after it (an uncaught error can carry the same
   words).
5. **Flag form.** When nothing identified the runner, the flag is sent as
   `--passWithNoTests=true`. An identified jest or vitest gets the bare
   flag, unchanged.
6. **Route (e) (ISSUE-119).** Not closed at the route: `jest #` still runs
   the whole suite. Item 2 refuses it when the branch's test passes, item 3
   names the scoped file when it fails. The trailing-metacharacter refusal
   is **declined**: against `jest #` with a genuinely failing scoped test
   (certified today) it would refuse. Direct invocation for `#` is declined
   as Option C.

This layers over ISSUE-122's per-runner injection; it does not replace it.

## Trade-offs Accepted

- **ISSUE-135's second acceptance criterion is declined.** It asked that a
  mocha scope that cannot be loaded not be certified. SPEC-179 later
  decided that a file that fails to load is RED. mocha prints ` Exception
  during run:` for a `.tsx` with no loader and for a test importing a
  module not written yet alike, so the class stays certified.
- mocha, TAP, node:test, ava and any custom reporter: a wider run with a
  standing failure still certifies RED (`mocha #`, a `.mocharc` `spec` that
  mocha merges with the scope). The output now says the verdict rests on
  the exit code.
- A `✖ ERROR:` start-up failure other than a reporter that does not load
  keeps its verdict. A `--require`d setup file that fails on code the
  branch has not written yet prints one (`Cannot find module`, `does not
  provide an export named`, a ts-node `TSError`), and a dependency that is
  not installed prints the same line (ISSUE-187's ambiguity).
- A failed file is checked for a scoped file's name one level deep. A suite
  that reaches the changed shared file through a second file is refused.
- In a monorepo whose runner prints package-relative paths the failed files
  cannot be opened, so `jest #` there keeps the exit-code verdict.
- `jest #` keeps the exit-code verdict whenever the branch's scope holds a
  file without a `.test.`/`.spec.` name, the run used `--bail`, or a failed
  suite mentions any changed file's name (a changed `index.js` matches
  almost any source). The refusal is the narrow case; the PASS line says
  which files were named.
- `nyc mocha` or `cross-env … mocha` is not "one mocha command" to this
  reading, so mocha's no-run lines there keep 0.13.8's verdict.
- An unparsable `.mocharc` prints no mocha line and stays certified.
- A standing failure in a file with the same name as a scoped file, in
  another directory, still certifies RED.
- `--passWithNoTests=true` is measured on jest 30.5.2 and vitest 4.1.10
  only. On a version that did not read it as the flag, a scope matching
  nothing would exit 1 with a no-run line, which SPEC-179 refuses unless a
  monorepo prefix hides it.
- jest's and vitest's file lines are read from their default reporters.
  Another reporter makes the set unreadable, which keeps the verdict.

## Migration

None. No data or configuration changes; the next RED run uses the new
reading. `KIT_MOCHA_NODE_MODULES` joins `KIT_JEST_NODE_MODULES` and
`KIT_VITEST_NODE_MODULES` as an optional variable for the real-runner tests.

## Rollback

`git revert` the implementation commit. The signal would be a genuine RED
refused with "the test files its output names as failed are outside the
branch's own delta": a run where a scoped test failed and the runner named
every failed file but that one. Rollback takes one commit.

## Open Questions

- [ ] Should mocha's failing-test stack frames (`at Context.<anonymous>
  (test/standing.js:2:24)`) be read as file names? Async tests print none,
  so the set would not be complete. Owner: kit maintainer, by: a field
  report of a mocha false RED.
- [ ] Should `--passWithNoTests=true` replace the bare flag for identified
  jest and vitest too? Owner: kit maintainer, by: a measurement on jest 29
  and vitest 1–3.
