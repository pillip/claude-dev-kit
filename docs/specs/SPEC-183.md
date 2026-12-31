# SPEC-183: Accept that a JS/TS test which runs code and asserts nothing passes the file check, and pin what RED does about it

> Linked Issue: ISSUE-183
> Status: `accepted`
> Date: 2026-12-31
> Author: kit maintainer

## Problem

`_has_real_tests` passes `import { expect } from 'vitest'` +
`test('renders', () => { render(1) })`: the test runs code and asserts
nothing, and the word `expect` in the import is enough. ISSUE-177 refuses
only a file of nothing but imports, comments, `describe` wrappers and EMPTY
tests. Reading per test whether an assertion runs needs either a parser or
another discount over free-form JS, and PR #219 took 21 review rounds to
find that each discount regresses some real test.

## Context

- `_has_real_tests(…, refuse_empty_js=True)` is applied by the implement
  gates (RED, tests-written) to the branch's own files only;
  `review/test-quality` reads every test file and never refuses (ISSUE-177).
- The kit's runtime is Python 3.11+ with no dependency on node for its own
  checks; a JS project's node is the project's, not the kit's.
- Measured on 2026-12-31 with real vitest 4.1.10 through
  `verify_implement_red` (`tests/test_js_no_assert_boundary.py`):
  - the no-assert test against a stub `export function render() {}`:
    vitest exits 0, and RED is refused ("tests passed but should fail");
  - the same test with `src/render.js` missing, or with a stub that
    throws, or beside another test of the branch that fails: vitest exits
    1, and RED is certified. RED reads the run, not each test. After the
    implementation the test passes asserting nothing.
- PR #224 (ISSUE-185) re-measured the cost of reading test structure with
  patterns: seven review rounds over test titles, comments, skip markers
  and quoting, each fix exposing the next case.

## Options

### Option A: Parse JS/TS with a real parser and require an assertion per test
- **Approach**: Run a parser (acorn/@babel/parser via the project's node,
  or a Python port) over each test file, find each `test`/`it` callback,
  and refuse a callback whose body has no `expect`/`assert` call reachable
  without a helper.
- **Pros**:
  - Reads structure, not words: comments, strings and nesting are exact.
- **Cons**:
  - An added dependency, or a dependency on the project's node and its
    installed parser, which the kit does not own.
  - Assertions in helpers (`assertRendered(x)`), custom matchers, `t.is`
    (ava), `page.waitFor…` (playwright) and `expect.hasAssertions` all
    need a vocabulary, which is the word search again one level down.
- **Trade-off**: +1 runtime dependency (or +1 node subprocess per file), +1 assertion vocabulary to maintain, closes 1/1 measured no-assert shape.

### Option B: Attribute assertions to tests with brace matching over the text
- **Approach**: Find each `test(` call, match its callback's braces in
  the text, and require an assertion word inside that span.
- **Pros**:
  - No dependency.
- **Cons**:
  - Brace matching over free-form JS has to skip strings, template
    literals, regex literals and comments: the class of pattern PR #219
    (21 rounds) and PR #224 (7 rounds) found each fix of which regresses a
    real test or misses an evasion.
- **Trade-off**: closes 1/1 measured shape; +1 text scanner whose PR #219 analogue took 21 review rounds.

### Option C: Accept the boundary, document it, and pin what RED does
- **Approach**: Keep 0.13.6's file-level verdict. Document in README that
  a test which runs code and asserts nothing passes the file check, and
  that RED refuses it whenever the code it calls exists before the
  implementation and every other test in scope passes (a stub that
  returns), and not otherwise. Pin the RED outcomes on real vitest (run
  when `KIT_VITEST_NODE_MODULES` is set; CI does not set it) and the file
  verdict (always run).
- **Pros**:
  - 0 newly refused files (AC 2 holds trivially).
  - The protection that exists (RED on a stub) is stated and tested, not
    assumed.
- **Cons**:
  - A no-assert test whose import fails before the implementation passes
    every gate.
- **Trade-off**: closes 0/1 measured shape; +0 dependencies, +0 newly refused files, +5 pin tests (4 need a local vitest).

## Decision

**Chosen: Option C.** Its trade-off line is the only one with +0
dependencies and +0 newly refused files. Option A's own cons rebuild the
word search inside the parser (helpers, custom matchers), and Option B is
the scanner class whose two recent analogues took 21 and 7 review rounds.

## Trade-offs Accepted

- `test('x', () => { render(1) })` with any assertion word in the file
  passes `_has_real_tests`, as in 0.13.6.
- RED certifies such a test whenever the run fails for another reason: its
  import fails, its stub throws, or another test in scope fails. Nothing
  later reads it again. RED refuses it only when every test in scope
  passes against a stub that returns.
- The RED pins skip in CI, which installs no vitest; they are run where a
  vitest is provided (`KIT_VITEST_NODE_MODULES`).

## Migration

1. Add `tests/test_js_no_assert_boundary.py`: the RED outcomes on real
   vitest (a stub that returns; a missing module, a throwing stub, another
   failing test) and the file-level verdict.
2. Add the boundary to the README paragraph on JS/TS test files.

## Rollback

`git revert` the commit; it changes no gate.

## Open Questions

- Should RED suggest writing a stub first when the import fails? Owner:
  kit maintainer, when a field report shows a no-assert test that passed.
