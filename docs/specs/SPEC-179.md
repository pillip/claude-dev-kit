# SPEC-179: Refuse a RED run whose jest/vitest output says no test ran

> Linked Issue: ISSUE-179
> Status: `accepted`
> Date: 2026-12-31
> Author: kit maintainer

## Problem

`implement/red` certified RED for a jest project with a broken config. Jest
printed `● Validation Error:`, ran nothing and exited 1, and the gate wrote
"the branch's own tests fail as expected". The npm leg reads only the exit
code (`no_run_codes = ()`, `attributes_failures = False`), and its verdict
is inverted: any non-zero exit certifies RED. So every way to exit non-zero
without running a test is a fake pass.

Measured at real npm 11 with jest 30.5.2 and vitest 4.1.10. `npm test --
./a.test.js` was run, with `FORCE_COLOR=0` and `FORCE_COLOR=1`:

| Case | Exit | What the output says |
|---|---|---|
| jest, real failing test | 1 | `Tests:       1 failed, 1 total` |
| jest, invalid config | 1 | `● Validation Error:`, and no `Tests:` line |
| jest, syntax error in the test | 1 | `Test suite failed to run`, `Tests:       0 total` |
| jest, no matching file (flag withheld) | 1 | `No tests found, exiting with code 1` |
| vitest, real failing test | 1 | `Tests  1 failed (1)` |
| vitest, environment fails to load | 1 | `Test Files  no tests`, `Tests  no tests` |
| vitest, syntax error in the test | 1 | `Test Files  1 failed (1)`, `Tests  no tests` |
| vitest, no matching file | 1 | `No test files found, exiting with code 1` |
| jest, a file that defines no test | 1 | `Your test suite must contain at least one test.`, `Test Suites: 1 failed`, `Tests: 0 total` |
| vitest, a file that defines no test (flag withheld) | 1 | `Error: No test found in suite …`, `Test Files  1 failed (1)` |

With colour on, jest wraps every token in SGR codes, e.g.
`ESC[1mTests:       ESC[22m0 total`.

## Context

- SPEC-103 decided that output parsing on the RED leg is a **refusal
  filter**. It may only remove a PASS, never add one, because runner output
  varies by colour, monorepo prefix, reporter and version. This SPEC stays
  inside that rule.
- 0.13.4's npm leg (`verify_implement_red`, `scripts/verify_checkpoint.py`)
  certifies any non-zero exit. The only exceptions are a code the kit
  synthesised and a shell 127 `command not found`.
- ISSUE-122, 135, 173 and 176 show what injecting flags into an unknown
  `scripts.test` costs: a per-launcher table, and six review rounds. A
  design that needs a new flag pays that cost again.
- Out of scope: mocha (ISSUE-135 carries it) and the GREEN leg.

## Options

### Option A: Require positive evidence of a failing test
- **Approach**: For a jest or vitest project, certify RED only when the
  output contains a summary line with at least one failed test. Refuse
  otherwise.
- **Pros**:
  - Closes every no-run shape, including ones not measured here.
- **Cons**:
  - It refuses a genuine RED whenever the summary is missing or reshaped:
    `--silent` reporters, `--json`, a custom reporter, and a monorepo runner
    that prefixes every line (`pkg:test: Tests: …`). All of these pass today.
  - It turns the parse into evidence, which SPEC-103 declines.
- **Trade-off**: closes 6/6 measured no-run shapes; +4 known genuine-RED shapes refused that pass in 0.13.4 (silent, json, custom reporter, prefixed lines).

### Option B: Refuse only on a no-run marker, with no failure count anywhere
- **Approach**: After stripping SGR codes, look for a line-anchored no-run
  marker:
  - jest: `Tests: 0 total`, `● Validation Error`, `No tests found, exiting
    with code`.
  - vitest: `Test Files  no tests`, `No test files found, exiting with code`.

  Refuse when a marker is present **and** no line reports a failed test or
  failed test FILE count of at least 1 (jest `Tests: … N failed` /
  `Test Suites: N failed`, vitest `Tests  N failed` / `Test Files  N
  failed`). Otherwise the verdict is 0.13.4's.

  A test file that failed to LOAD is therefore not refused. This is the
  first RED in TDD: the test imports a module that is not written yet
  (`Cannot find module '../src/add'`). jest prints `Test Suites: 1 failed`
  beside `Tests: 0 total`, and vitest prints `Test Files  1 failed (1)`
  beside `Tests  no tests`. The pytest leg counts a collection error as RED
  the same way (added after the PR #221 review).

  A jest file that loads and DEFINES no test also counts as a failed
  suite, and prints `Your test suite must contain at least one test` once.
  The run is refused when no test failed and every failed suite is such a
  file. A failed suite beyond them, such as a file importing a module not
  written yet, is RED (PR #221 review rounds 2-3). vitest's `No test found
  in suite` repeats once per describe block, so it cannot be counted
  against files and is not read. Without `--passWithNoTests` that case
  keeps 0.13.4's verdict, and with the flag vitest exits 0.
- **Pros**:
  - It only ever removes a PASS, so it stays inside SPEC-103.
  - An unknown runner, a prefixed line, or a reporter with no summary keeps
    today's verdict.
  - The failure guard keeps a workspace run genuine when one package ran no
    tests and another failed: a jest/vitest failed test or test-file count,
    mocha's `N failing`, or TAP's `# fail N`. A failure printed in another
    runner's format is not read, and that run is refused. Disclosed in
    Trade-offs Accepted.
- **Cons**:
  - A prefixed monorepo line or an unlisted message still certifies a no-run.
    That is the 0.13.4 behaviour, not a new hole.
  - A failing test whose own output prints a line that looks exactly like a
    marker, with no real failure count anywhere, would be refused. That needs
    a run with no summary, which jest and vitest always print.
- **Trade-off**: closes 6/8 measured no-run shapes (the 2 load failures stay RED, as TDD needs); +0 refusals for a run that prints a failed test or file; +0 injected flags.

### Option C: Ask the runner for a machine-readable count
- **Approach**: Inject `--json --outputFile=<tmp>` (both runners support a
  JSON reporter) and read `numTotalTests` / `numFailedTests`.
- **Pros**:
  - Exact counts, with no text parsing.
- **Cons**:
  - It is a new injected flag. It needs ISSUE-173's launcher table again,
    and a script that wraps the runner (`dotenv -- jest`, `turbo run test`)
    cannot be reached.
  - Replacing the reporter changes what the developer sees in the RED output.
- **Trade-off**: closes 6/6 measured shapes only where the flag reaches the runner; +1 injected flag, +1 temp file, +1 launcher table (ISSUE-173 took 6 review rounds).

## Decision

**Chosen: Option B.** Its trade-off line is the only one with 0 new
refusals for a run that reports a failure, and 0 injected flags, while it
still closes every no-run shape in which no test file loaded. Option A's added refusals of
genuine REDs are the direction SPEC-103 forbids. Option C pays ISSUE-173's
cost again and still fails open behind a wrapper.

## Trade-offs Accepted

- A test file that fails to load is RED, whatever the cause: a missing
  module (TDD), and also a broken transform that fails every file. The
  two print the same summary. Telling them apart needs the error text,
  which varies by transformer.
- A workspace run where one package printed a no-run marker and another
  failed in a format the guard does not read (not jest, vitest, mocha or
  TAP) is refused. 0.13.4 certified it. This is the one refusal the change
  adds outside a no-run.
- A no-run that prints no listed marker is still certified, as in 0.13.4.
- The failure lines are not line-anchored, so that a monorepo prefix still
  counts. A log line that quotes `Tests: 1 failed` therefore keeps 0.13.4's
  verdict (fail-open).
- A run that exits non-zero with every test passing (a coverage threshold,
  vitest's unhandled errors) is still certified, as in 0.13.4. The marker
  list does not cover it, and the pytest leg's handling of it is a separate
  rule.
  This covers a prefixed monorepo line, a custom reporter, another runner,
  and a future message change.
- The markers are tied to the measured versions (jest 30.5.2, vitest
  4.1.10). A version that rewords them goes back to 0.13.4's verdict, which
  fails open, not closed.

## Migration

1. Add `_npm_no_test_ran(output)` next to `_failed_test_files`. It strips
   SGR codes, matches the markers and the failure-count lines, and returns
   the matched marker or `None`.
2. In `verify_implement_red`, before the npm leg's final
   `PASS … (per-file attribution unavailable …)`, refuse when it returns a
   marker:
   `FAIL: RED phase — <runner> exited N but its output says no test ran
   (<marker>)`.
   Add the scope line, and tell the developer to run it and fix the
   configuration or the load error.
3. Tests: unit rows over captured outputs, with colour on and off. Add a
   real-npm test, skipped when jest or vitest is not installed, for an
   invalid jest config and a genuinely failing test.

No data or config migration.

## Rollback

`git revert` the implementation commit. The signal would be a genuine RED
refused with "its output says no test ran". The cause would be a run that
printed a no-run marker and no failure count while a test really failed.
Rollback takes one commit and restores 0.13.4's verdict.

## Open Questions

- ~~Should mocha's `0 passing` with exit non-zero join the marker list?
  Owner: kit maintainer, by ISSUE-135.~~ **Answered 2027-01-01 (SPEC-135):
  no.** Measured on mocha 10.8.2 and 12.0.3, a file that defines no test
  prints `0 passing` and exits 0, which the gate already refuses as
  passing. mocha's `Error: No test files found` and `✖ ERROR:` lines joined
  the marker list instead.
- Should a prefixed monorepo line (`pkg:test: Tests: 0 total`) be matched?
  It needs a prefix grammar per tool. Owner: kit maintainer, when a field
  report shows one.

## Amendment — 2026-12-31 (a vitest config that does not load: deferred)

> Recorded so the next attempt starts from what was learned. Option B and
> its marker list are unchanged.

ISSUE-186 proposed vite's `failed to load config from` as a no-run marker
(vitest 4.1.10 and 5.1.2 print it, with a `Startup Error` block and no
summary, exit 1). PR #226's review rounds 1 and 3-5 found that a config can fail to load
because it imports the implementation the branch has not written yet — a
file (`Could not resolve './src/plugin.js'`, measured on 4.1.10; other
bundlers word it differently) or a workspace package (`Cannot find package
'my-plugin'`) — which is RED. `vite build` prints the same line for its own
config. No reading of the output separated those causes from an
environment problem without consulting the project's dependencies, so the
marker was taken out and the run keeps 0.13.7's verdict. Carried by
ISSUE-187.

**2027-01-01:** decided in `docs/specs/SPEC-187.md`, which consults the
project's dependencies: the run is refused only when the missing package is
declared with a registry range, is no package of the worktree, and is
absent from `node_modules`.
