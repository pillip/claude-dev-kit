# SPEC-180: Refuse a RED run in which every test passed and jest named a coverage threshold, and keep a mixed workspace's RED

> Linked Issue: ISSUE-180 (also closes ISSUE-181)
> Status: `accepted`
> Date: 2026-12-31
> Author: kit maintainer

## Problem

`implement/red` certified RED for a jest project whose only test passed.
jest exits 1 when a coverage threshold is missed. Measured with jest 30.5.2,
`coverageThreshold: {global: {branches: 100}}` and one passing test, it
printed `Jest: Coverage for branches (50%) does not meet "global" threshold
(100%)` and `Tests: 1 passed, 1 total`. The gate wrote "the branch's own
tests fail as expected". RED's logic is inverted, so a test that already
passes is exactly what it exists to catch.

ISSUE-179's no-run filter (SPEC-179) has the opposite fault in a mixed npm
workspace. Package A prints jest's `No tests found`, package B fails in a
format the filter does not read (playwright's `1 failed`, a TAP `not ok`),
and RED is refused. 0.13.4 certified that run (ISSUE-181).

## Context

- The npm leg reads only the exit code and SPEC-179's no-run markers. The
  pytest leg already refuses the all-pass shape (`--cov-fail-under`).
- SPEC-103: reading runner output is a refusal FILTER. It may remove a PASS,
  and must not be the evidence a PASS rests on.
- Measured on 2026-12-31 at real npm 11, with `npm test`, not `--silent`:
  - jest, coverage threshold missed: exit 1, `Jest: Coverage for branches
    (50%) does not meet "global" threshold (100%)` and `Tests:       1
    passed, 1 total`. Read from the `@jest/reporters` sources: 30.5.2 prints
    `Coverage for … does not meet "global" threshold`, 29.7.0 prints
    `"global" coverage threshold for … not met`, and both print `Uncovered
    count for … exceeds … threshold` and `Coverage data for … was not
    found.` One run prints its messages as consecutive lines: jest 30.5.2
    missing three thresholds printed three adjacent `Jest:` lines on
    stderr, then `Test Suites:` (measured, PR #223 review round 7).
  - jest writes its summary, `No tests found` and the coverage message to
    **stderr**. The gate captures stdout and stderr separately.
  - vitest 4.1.10, a test that throws in a `setTimeout`: exit 1, `Tests  1
    passed (1)` and `Errors  1 error`. A broken vitest config prints the same
    `Errors  1 error` beside `Tests  no tests`.
  - npm workspaces (`"test": "npm test --workspaces"`): each package's run
    starts with a `> name@version test` header on stdout. npm 11 prints
    `npm error workspace <name>@<version>` on stderr for each package whose
    script failed; npm 8.19.4 and 9.9.4 print `npm ERR!   in workspace:
    <name>@<version>` (read from their `run-script.js`).

## Options

### Option A: Refuse any all-pass summary over the whole output
- **Approach**: A jest or vitest `Tests` summary that reports passed tests
  and no failed ones, with no failure evidence anywhere, is refused.
- **Pros**:
  - One pattern; covers every non-test exit cause, measured or not.
- **Cons**:
  - A script or workspace that also runs a runner the kit does not read
    (uvu, bun, a silent failure) is refused although that runner failed.
    0.13.6 certified those runs.
- **Trade-off**: closes 1/1 measured all-pass shape; +1 genuine-RED shape refused for every output that pairs a passing jest/vitest summary with an unread failing runner.

### Option B: Read the output package by package at npm's headers
- **Approach**: Split the output at `> name@version test` headers, classify
  each package, and refuse only when every package ran nothing or passed.
- **Pros**:
  - Attributes each summary to a package.
- **Cons**:
  - jest writes to stderr, captured apart from stdout, so its summary
    cannot be placed under a header. Measured by the PR #223 review: every
    package's jest output lands in the last stdout segment.
  - Merging the streams changes the gate's `_run` contract, which other
    checks in the same leg read (`command not found` is read from stderr).
- **Trade-off**: closes 0/1 measured jest workspace shapes as captured today; +1 change to the run contract to make it work.

### Option C: Re-run the scoped tests with the non-test checks turned off
- **Approach**: When the exit is non-zero, re-run with `--coverage=false`,
  and certify only if that run also fails.
- **Pros**:
  - It asks the runner, so no summary is parsed.
- **Cons**:
  - A second test run doubles RED's time, and it is an injected flag again
    (ISSUE-173's launcher table).
- **Trade-off**: closes 1/1 coverage shape; +1 full test run per RED, +1 injected flag (ISSUE-173 took 6 review rounds).

### Option D: Refuse an all-pass summary only beside jest's own coverage message, and excuse a workspace failure no marker explains
- **Approach**: Refuse as all-pass only when, with no failure evidence
  anywhere, the output has a jest/vitest all-pass summary **and** one of
  jest's coverage-threshold messages (line-anchored), and no vitest
  `Errors  N error` line. Separately, when npm names a failed workspace
  package, count the failed runs a marker explains, one line
  per run: each jest `Test Suites: N failed` line (its `Tests: 0 total`
  and empty files are not counted again), each `No tests found` or vitest
  no-run line with a non-zero exit code (`exiting with code 0` is a
  `--passWithNoTests` run that succeeded, though it still refuses a
  single run as in 0.13.6), each jest Validation Error, a bare `Tests: 0 total` (no
  `Test Suites:` line before it), each npm `Missing script:` (npm 11.5.2's
  `run.js` fails a package with no such script), and each block of
  consecutive coverage messages. When more packages
  failed than that, one failed in a format the kit may not read, and
  neither SPEC-179's refusal nor this one applies (ISSUE-181). When every
  failed package is explained (all ran nothing, or all missed coverage),
  the refusal stands. TAP's `not ok N` (not a `# TODO`/`# SKIP` one) and
  ava's `N test(s) failed` join SPEC-179's failure evidence.
- **Pros**:
  - The refusal rests on jest stating the non-test cause, not on the
    absence of anything else, so an unread runner beside it does not make a
    passing summary look like the whole story unless jest also missed its
    coverage.
  - npm's failed-workspace lines are on stderr with the rest, so stream
    order does not matter.
  - It is still a refusal filter (SPEC-103).
- **Cons**:
  - Other non-test exit causes (a later step in the script, an obsolete
    snapshot under `--ci`, vitest's coverage message, which was not measured)
    are still certified, as in 0.13.6.
  - pnpm, yarn and turbo print no `npm error workspace` line, so a mixed
    workspace under them keeps SPEC-179's refusal.
- **Trade-off**: closes 1/1 measured all-pass shape and ISSUE-181's measured npm shape; +0 genuine-RED shapes refused that 0.13.6 certified, except an unread failure beside a missed jest coverage threshold in ONE package script, or in a workspace whose failed-package lines are not read (pnpm, yarn, turbo, npm `--silent`).

## Decision

**Chosen: Option D.** Its trade-off line is the only one that closes the
measured all-pass shape with no new refusal across npm workspace packages.
Option A refuses every passing jest summary next to an unread runner.
Option B cannot attribute jest's stderr. Option C doubles RED's time for
one cause.

## Trade-offs Accepted

- Only jest's coverage messages make an all-pass run refusable. Any other
  non-test exit cause is certified, as in 0.13.6.
- vitest's `Errors  N error` stops an all-pass refusal: an unhandled error
  can come from the missing implementation. It is NOT a failure count,
  because a broken config prints it beside `Tests  no tests` (measured),
  and SPEC-179 refuses that run.
- One package script that runs jest with a missed coverage threshold and
  then another runner whose failure the kit does not read (`jest
  --coverage; uvu`) is refused. 0.13.6 certified it. TAP and ava failures
  are read and excuse it. playwright's bare `N failed` is not read (a log
  line can start the same way), so `jest; playwright test` in one script
  keeps SPEC-179's refusal, as in 0.13.6; in an npm workspace the failed-
  package count covers it.
- A run that prints two counted lines (two `● Validation Error` blocks, or
  an empty test file beside a missed coverage threshold) counts twice. It
  can then explain another package's unread failure, and the run is
  refused, as 0.13.6 refused every mixed workspace.
- A workspace whose failed-package lines the kit does not read — pnpm,
  yarn, turbo, or `npm test --workspaces --silent`, which prints neither
  headers nor `npm error workspace` lines — looks like one package
  script. There a missed jest coverage threshold in one package beside an
  unread failure in another is refused (0.13.6 certified it), and a no-run
  package beside an unread failure keeps SPEC-179's refusal (ISSUE-181 is
  closed for npm only). Nothing in that output tells the two apart (PR
  #223 review rounds 7 and 8).
- A failure line quoted in a log keeps the verdict, as SPEC-179 accepted.

## Migration

1. Add `_npm_red_refusal(output)`, which returns the refusal kind and the line
   that triggered it, or None. `_npm_no_test_ran` keeps its contract as the
   no-run kind of it.
2. Call it from `verify_implement_red` in place of `_npm_no_test_ran`. Keep
   SPEC-179's no-run message, and add an all-pass message that names the
   coverage threshold.
3. Pin the measured outputs, and run real jest, vitest and an npm workspace
   where available.

## Rollback

`git revert` the implementation commit. The signal would be a genuine RED
refused with "every test passed". The cause would be a missed jest coverage
threshold beside an unread failing runner. Rollback takes one commit and
restores 0.13.6's verdict.

## Open Questions

- Should a step that fails after the runner in the same script (`jest &&
  tsc`) be named in the message? Owner: kit maintainer, when a field report
  shows one.
- ~~Should vitest's coverage-threshold message join jest's?~~ Answered by
  the 2026-12-31 amendment below (ISSUE-186): yes.
- Should pnpm's and yarn's failed-package lines count like npm's? Owner:
  kit maintainer, when a field report shows one.

## Amendment — 2026-12-31 (vitest's coverage message, and a run whose tests were all skipped)

> Recorded as a dated amendment rather than a rewrite of the Decision above.
> Option D stands. ISSUE-186 measured what this SPEC left open.

- vitest's coverage-threshold lines are a stated non-test exit cause beside
  jest's. vitest 5.1.2 was measured (`@vitest/coverage-v8` 5.1.2); vitest
  4.1.10's coverage base provider (`vitest/dist/chunks/coverage.*.js`) has
  the same format strings: `ERROR: Coverage for K (N%) does not meet
  <global|"glob"> threshold (T%)` and, for a negative threshold, `ERROR:
  Uncovered K (N) exceed <global|"glob"> threshold (T)`, each with ` for
  <file>` under `perFile`. Line-anchored; a block of consecutive lines is
  one run, for the workspace count as for jest's.
- The summary beside a coverage message may count skipped or todo tests
  instead of passed ones (`Tests:       1 skipped, 1 total`, `Tests  1
  skipped (1)`): no test failed either way. The refusal's kind is then
  `all-skipped`, and the message says that no test failed rather than that
  every test passed. It quotes the coverage line it read instead of naming
  a runner.
- Accepted (PR #226 review): istanbul's own check (nyc, c8) prints the same
  `ERROR: Coverage for …` wording, so a script that runs a passing vitest
  and then a failing runner the kit does not read under `nyc
  --check-coverage` is refused, and in a workspace that line explains a
  failed package. A skipped-only summary can now pair with another run's
  coverage line in one script, as a passing one already could. Both are
  this SPEC's accepted class — an unread failure beside a stated coverage
  miss in ONE script — widened to vitest's wording and to skipped/todo.
- Accepted (PR #226 review round 3): vitest prints its coverage lines on
  stderr and its summary on stdout. When two workspace packages' coverage
  lines end up adjacent on stderr, they read as ONE block, so fewer failed
  packages are explained than failed and RED is kept — 0.13.7's verdict,
  the direction that refuses less. jest's blocks have the same property.
- Accepted (PR #226 review round 5): the opposite split. One run whose
  coverage lines come in two blocks — `nyc --check-coverage vitest run`,
  where nyc prints its own `ERROR: Coverage for …` after vitest's, or a line
  between two of vitest's — counts as two explained packages, so beside an
  unread failure in another package the run is refused. It needs istanbul's
  wording or interleaved output in the same script, the class above.
- Unchanged: failure evidence anywhere, a failed jest suite, or a vitest
  `Errors  N error` line keeps the verdict. Not measured: the istanbul
  provider, pnpm and yarn.
