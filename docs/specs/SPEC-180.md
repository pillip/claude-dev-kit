# SPEC-180: Refuse a RED run in which every test passed, and read a workspace run package by package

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
  - jest, coverage threshold missed: exit 1, `Tests:       1 passed, 1 total`.
  - vitest 4.1.10, a test that throws in a `setTimeout`: exit 1, `Tests  1
    passed (1)` and `Errors  1 error`. vitest itself says the error "might
    cause false positive tests".
  - npm workspaces (`"test": "npm test --workspaces"`): every package's run
    starts with a `> name@version test` header, followed by the command
    line. A package with no `version` prints `> test`. pnpm adds the
    package path after `test`.

## Options

### Option A: Refuse an all-pass summary over the whole output
- **Approach**: Add a third refusal next to SPEC-179's. A jest or vitest
  `Tests` summary that reports passed tests and no failed ones, with no
  failure evidence anywhere in the output, is refused as "every test
  passed".
- **Pros**:
  - One pattern and one call site.
- **Cons**:
  - In a workspace where package A passes all its tests and package B fails
    in a format the filter does not read, a genuine RED is refused. That is
    ISSUE-181's over-refusal, and it is far more common for an all-pass
    package than for a no-run one.
- **Trade-off**: closes 1/1 measured all-pass shape; +1 genuine-RED shape refused for every workspace that mixes a jest/vitest package with any other runner.

### Option B: Read the output package by package, and refuse only when every package is explained
- **Approach**: Split the output at npm's `> [name@version] test` headers.
  Text before the first header (a `pretest`) is not read. With no header
  (a single package, or a runner the kit ran directly, SPEC-137) the whole
  output is one segment. Classify each segment:
  - **failed**: any failure evidence. That is SPEC-179's list (jest/vitest
    failed tests or test files, mocha `N failing`, TAP `# fail N`, node:test
    `ℹ fail N`), plus playwright and ava (`1 failed`, `1 test failed`), and
    a jest `Test Suites: N failed` count beyond the files that define no
    test.
  - **no-run**: a SPEC-179 marker.
  - **all-pass**: a jest or vitest `Tests` summary with passed tests and no
    failed ones, and no vitest `Errors  N error` line.
  - **unknown**: none of the above. Another runner, a prefixed line.
  - A segment with nothing but npm's command line (a workspace root that
    only delegates) is not counted.

  Refuse when every counted segment is no-run or all-pass. Any failed or
  unknown segment keeps 0.13.6's verdict.
- **Pros**:
  - It closes the all-pass shape and ISSUE-181 with one rule.
  - An unread runner in another package is now unknown, so that package
    keeps the old verdict instead of being refused.
  - It is still a refusal filter (SPEC-103).
- **Cons**:
  - Two runners in ONE package script (`jest; ava`) print no header between
    them, so they are one segment. The jest no-run or all-pass marker is
    then read and an ava failure next to it is not (unless it is in the
    failure list). That run stays refused, as in 0.13.6.
  - A workspace tool that prints no npm header (turbo, lerna, nx, yarn
    berry) prefixes its lines, so no marker is read at line start. Those
    runs keep the old verdict, as before.
- **Trade-off**: closes 1/1 measured all-pass shape and ISSUE-181's measured shape; +0 genuine-RED shapes refused across npm-workspace packages; +1 retained over-refusal (two runners in one script, unchanged from 0.13.6).

### Option C: Re-run the scoped tests with the non-test checks turned off
- **Approach**: When the exit is non-zero, re-run with `--coverage=false`
  (jest and vitest), and certify only if that run also fails.
- **Pros**:
  - It asks the runner, so no summary is parsed.
- **Cons**:
  - A second test run doubles RED's time.
  - It is an injected flag again, with ISSUE-173's launcher table and its
    reach problem behind `dotenv --`, `turbo`.
  - It covers coverage only. Unhandled errors, obsolete snapshots under
    `--ci` and a failing step after the runner still pass.
- **Trade-off**: closes 1/3 non-test exit causes; +1 full test run per RED, +1 injected flag (ISSUE-173 took 6 review rounds).

## Decision

**Chosen: Option B.** Its trade-off line is the only one that closes the
all-pass shape with 0 new genuine-RED refusals across workspace packages,
and it also removes ISSUE-181's refusal. Option A's
"+1 genuine-RED shape refused for every mixed workspace" is the direction
SPEC-103 forbids. Option C doubles the run time and still certifies 2 of 3
measured non-test exit causes.

## Trade-offs Accepted

- vitest's `Errors  N error` stops an all-pass refusal: an unhandled error
  can come from the missing implementation, so it stays RED, and a test
  that already passes but leaks an async error is still certified. It is
  NOT read as a failure count, because a broken config prints it beside
  `Tests  no tests` (measured), and SPEC-179 refuses that run.
- Two runners in one package script are one segment (see Option B's Cons).
  This is 0.13.6's behaviour, and the one ISSUE-181 shape left.
- A failure line that another runner prints in the middle of a jest or
  vitest segment (a log line quoting `Tests: 1 failed`) still excuses the
  refusal. SPEC-179 accepted this fail-open, so that a monorepo prefix
  still counts.
- A workspace tool that prefixes lines (turbo `pkg:test:`) is not read, as
  in SPEC-179.

## Migration

1. Add `_npm_red_refusal(output)`, which returns the refusal kind and the line
   that triggered it, or None. It reuses SPEC-179's markers per segment.
2. Replace the `_npm_no_test_ran` call in `verify_implement_red` with it.
   Keep SPEC-179's no-run message, and add an all-pass message: the
   runner's output says every test passed, so the exit came from something
   other than a failing test (a coverage threshold, a later step).
3. Pin the measured outputs (jest coverage, vitest unhandled error, the npm
   workspace of ISSUE-181) and run real jest and vitest where available.

## Rollback

`git revert` the implementation commit. The signal would be a genuine RED
refused with "every test passed". The cause would be a passing summary and
an unread failure in the same segment. Rollback takes one commit and
restores 0.13.6's verdict.

## Open Questions

- Should a step that fails after the runner in the same script (`jest &&
  tsc`) be named in the message? Owner: kit maintainer, when a field report
  shows one.
- Should turbo/pnpm line prefixes be stripped so their segments are read?
  Owner: kit maintainer, with SPEC-179's same open question.
