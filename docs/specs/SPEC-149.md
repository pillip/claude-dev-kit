# SPEC-149: What a "real assertion" means in a JS/TS test file

> Linked Issue: ISSUE-149
> Status: `accepted`
> Date: 2027-01-01
> Author: kit maintainer

## Problem

`implement/tests-written` passes this file as "1 test file(s) with real
assertions":

```js
describe('chat', () => {
  it('works', () => { expect(true).toBe(true); });
});
```

`_has_real_tests` looks for a test block and an assertion word. Both are
there, and neither says anything about the code under test. ISSUE-146
closed the same hole for Maestro flows, where the assertion commands are a
closed vocabulary. JS has no such vocabulary: `expect(x).toBe(y)` is the
shape of every real assertion and of every empty one.

## Context

- ISSUE-177 already refuses a JS/TS file of EMPTY tests. PR #219 took
  fifteen review rounds of guessing which parts of free-form JS to discount,
  and each guess refused a real test. It ended as a whitelist: the file is
  refused only when it consists of nothing but imports of known test
  libraries, `describe` wrappers and empty tests. Any other statement ends
  the read and the old verdict stands (`_js_only_empty_tests`).
- The refusal applies in `implement/red` and `implement/tests-written`, and
  only when the branch's delta has a merge base. `review/test-quality` reads
  the whole worktree and never applies it.
- Repo rule: a check may not block work that is correct. ISSUE-149 asks for
  the false-positive direction to be measured before a rule is chosen.
- Out of scope by the issue: a substring blocklist of known tautologies,
  and the Python side.
- Measured 2027-01-01 with a script that is not committed, over every
  `*.test.*` and `*.spec.*` JS/TS file on the maintainer's machine: 6675
  found, 6673 read (2 over 400 KB skipped). 3131 are projects' own source,
  in 40 project directories, and 3544 are shipped inside `node_modules`.
  6300 pass today's word search. 12 are already refused as empty.

| candidate rule | files newly refused | in projects' own source | what they are |
|---|---|---|---|
| A: whitelist plus literal expectations | 29 | 0 | 3 distinct zod placeholder files (`expect(2).toBe(2)`, `expect(true).toBe(true)`), 29 copies |
| B: free scan, every `expect()` has a literal actual | 6 | 0 | 1 of the same 3; the other 2 hold commented-out code with `expect(schema…)` |
| C: the file imports nothing but test libraries | 63 | 31 | Playwright specs that use the `page` fixture, tests of a function defined in the file |

- This repository's own suite under rule A: 36 tests failed. All used a
  literal expectation as a stand-in for "a test" in a fixture
  (`expect(1).toBe(2)` 59 times, `assert.equal(1, 2)`,
  `assert.strictEqual(1 + 1, 2)`, `expect("a\"b").toBe('x')`). None is a
  test of a subject. Each was rewritten to read a value
  (`expect([1].length)`), and the suite passes.

## Options

### Option A: Extend the whitelist with expectations over literals

- **Approach**: A test body may hold, besides nothing, statements of the
  form `expect(<literal>).<comparison>(<literal>)` or
  `assert.<method>(<literal>, …)`. A literal is a keyword constant, a
  number, a string or a template without `${}`, an array of those, or
  arithmetic, comparison or logic between them. The comparison is one of
  the built-in matchers of jest, vitest and chai, and the method one of
  node's and chai's `assert` methods: a closed list, because a matcher the
  kit does not know may be the subject
  (`expect(100).toBeWithinRange(90, 110)`) or may read the world
  (`expect('dist/a.js').to.be.a.file()`). A test written as one arrow
  expression (`it('works', () => expect(true).toBe(true))`) is read the
  same way. A file made only of such
  tests (and empty ones) is refused. One identifier, call, regex or keyed
  object anywhere in a statement ends the read, as any unlisted statement
  does today.
- **Pros**: It is a grammar, not a list: `expect(7).toBe(7)` and
  `expect([]).toEqual([])` are the same rule. It inherits the whitelist's
  property that an unknown shape is never refused.
- **Cons**: A literal behind a name (`const t = true; expect(t).toBe(true)`)
  is not refused. A toolchain smoke test written as `expect(1 + 1).toBe(2)`
  is refused when it is the whole file.
- **Trade-off**: +29 files refused of 6673 (0 of 3131 own-source files, 0
  real tests among the 29), +1 refused class in real use (a literal-only
  smoke test), -0 coverage of renamed literals.

### Option B: Scan the whole file for `expect()` calls with a literal actual

- **Approach**: Refuse when the file has `expect(` calls and every one has a
  literal first argument, wherever it appears.
- **Pros**: No statement whitelist to maintain. Catches a literal
  expectation beside setup code.
- **Cons**: Reads comments and strings as code, which is the approach PR
  #219 abandoned. It already misses 2 of the 3 placeholder files because
  their commented-out code mentions a real `expect`. A file whose real
  assertions use `assert` or `should` needs a second free-form exemption.
- **Trade-off**: +6 files refused of 6673 (1 of the 3 distinct placeholders
  found, so -2 against Option A), 0 own-source files, +1 free-form scan of
  the kind that cost 15 review rounds.

### Option C: Require an assertion about something imported

- **Approach**: A file is real only when it imports a module that is not a
  test library, on the view that the subject under test must come from
  somewhere.
- **Pros**: Also refuses a literal behind a name, when nothing is imported.
- **Cons**: Refuses Playwright and Detox specs, whose subject is a fixture
  or a device, and tests of a function defined in the test file.
- **Trade-off**: +63 files refused of 6673, 31 of them in projects' own
  source and all 31 real tests; +1 class closed (renamed literal, partly).

## Decision

**Chosen: Option A.**

The line that decided it: Option A refuses 0 of 3131 own-source files and
no real test among the 29 it refuses, while Option C refuses 31 real tests
and Option B finds 1 of the 3 distinct placeholders.

What "real" means after this change, for `.ts`, `.tsx`, `.js` and `.jsx` in
the two implement gates: a file is NOT real when every test in it is empty
or holds only expectations whose operands are all literals. Everything
else keeps the verdict it had. A literal-only file fails the gate only when
no other test file in the branch's delta is real; an empty one always does
(ISSUE-177, unchanged).

The gates print one more line for such a file: that every expectation in it
compares literals and so holds or fails whatever the code under test does.
The line states the fact and gives no advice on what to write instead.

## Trade-offs Accepted

- A literal behind a name is not refused. `const t = true;
  expect(t).toBe(true)` passes. Closing it needs data flow through free-form
  JS, which Option C approximates at the cost of 31 real tests.
- A smoke test that is only literal arithmetic is refused when the branch's
  delta holds no real test file. Beside a real test file (or, at
  `tests-written`, an asserting Maestro flow) it is excused: the gate
  prints that it was not counted, and RED leaves it out of the scope it
  hands the runner.
- Where the project's script runs an excused file anyway, RED tells its
  failure apart only when the run names its failed files (one jest or
  vitest command) by the path the branch changed. When every failed file
  is an excused one, RED is refused; a failed file printed under another
  path (a display name, a package-relative path) keeps the old reading. Behind mocha or a compound script the exit code
  decides, so a failing literal there still certifies RED, as it does on
  main.
- A file with an empty test and a literal one is a literal-only file:
  refused alone, excused beside a real test. Refusing it as an empty file
  was tried and withdrawn: 0.13.8 passes that file outright, so a branch
  that touched it and added a real test would have been blocked.
- RED has no notion of a Maestro flow. A mobile branch whose delta is a
  flow and a literal smoke file passes `tests-written` and fails RED; on
  main it failed RED too, because the smoke test passes before the
  implementation. None exists in the 3131 own-source
  files; the closest (`6duck/tests/unit/smoke.test.ts`) also checks a typed
  constant and passes.
- A keyed object literal (`expect({a: 1}).toEqual({a: 1})`), a regex
  argument, and a matcher outside the closed list (`toMatchSnapshot`,
  `resolves`, any custom one) are not in the grammar, so such a file
  passes.
- `expect(1).toBe(2)`, a deliberately failing literal, is refused at RED
  too. It fails whatever the code does, so it certifies nothing.

## Migration

1. `_js_only_empty_tests` accepts literal expectations inside a test body.
2. The two gates print the literal-only line.
3. This repository's fixtures that used a literal expectation as a stand-in
   read a value instead.

No project setting changes. A branch whose only JS test file is literal-only
fails `implement/tests-written` and `implement/red` after the upgrade.

## Rollback

`git revert` the commit. A literal-only file satisfies both gates again.
Signal to roll back: a field report of a real test refused with the
literal-only line. It takes one revert and a patch release.

## Open Questions

- The Python side (`assert True`, `assert 1 == 1`). Owner: kit maintainer.
  By: when it is measured the same way; ISSUE-149 leaves it out.
- A literal behind a name. Owner: kit maintainer. By: when a field run
  shows an agent writing one to pass the gate.
