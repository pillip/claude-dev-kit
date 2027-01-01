# SPEC-187: A vitest config that cannot load because a declared dependency is not installed

> Linked Issue: ISSUE-187
> Status: `accepted`
> Date: 2027-01-01
> Author: kit maintainer

## Problem

`implement/red` certifies a vitest run in which the config did not load and
no test ran. Measured on vitest 4.1.10: a `vitest.config.js` importing
`nope-not-installed` exits 1 with `failed to load config from
<worktree>/vitest.config.js`, a `Startup Error` rule and `Cannot find package
'nope-not-installed'`, and the gate reports RED. ISSUE-186 tried to refuse
on the first line alone and four review rounds showed that the same output
is a genuine RED when the config imports what the branch has not written.

## Context

- SPEC-103 / SPEC-179: output parsing on the npm leg may only remove a
  PASS, and never blocks a run that may be the branch's own failure.
- SPEC-179's 2026-12-31 amendment records the causes that share the line:
  `vite build` loading its own config (no `Startup Error` rule), a config
  importing an unwritten file (`Could not resolve './src/plugin.js'`), and
  a config importing a workspace package the branch is adding (`Cannot find
  package 'my-plugin'`, the same words as a missing dependency).
- Since SPEC-135 (`scripts/verify_checkpoint.py`, `_npm_red_refusal`) the
  parser receives the worktree path, and the gate knows whether
  `scripts.test` is one command (`_sole_test_binary`).
- Measured output shape (4.1.10), blank lines included: `failed to load
  config from <abs path>`, blank, `⎯⎯⎯ Startup Error ⎯⎯⎯`, `Error
  [ERR_MODULE_NOT_FOUND]: Cannot find package '<name>' imported from
  <temp file>`. `<name>` is the package name for a deep import
  (`nope/plugin` prints `nope`) and for a scoped one (`@acme/nope`).

## Options

### Option A: Refuse on the `failed to load config` line when a `Startup Error` rule follows
- **Approach**: Add the two-line shape to SPEC-179's no-run markers. The
  rule separates vitest from `vite build`.
- **Pros**:
  - No file is read; the parser stays a function of the output.
- **Cons**:
  - A config importing an unwritten file or a workspace package the branch
    is adding prints the same two lines and is refused.
- **Trade-off**: +1 of 1 false RED refused, -2 of the 3 genuine-RED causes
  in SPEC-179's amendment still certified (1 of 3), +0 files read

### Option B: Refuse only when the missing package is declared in `package.json`, is not a local package, and is absent from `node_modules`
- **Approach**: Read a block only when it has all three measured lines and
  names a package. Then consult the project: the config is inside the
  worktree, the nearest `package.json` declares that name with a registry
  range (not `workspace:`, `file:`, `link:`, `portal:` or a path), no
  `package.json` in the worktree outside `node_modules` carries that
  `name`, and no `node_modules/<name>` exists between the config and the
  worktree root. Every `Startup Error` rule in the output must belong to
  such a block. Applied only when `scripts.test` is one vitest command.
- **Pros**:
  - The three genuine-RED causes print a different third line or fail a
    project check, so each keeps 0.13.8's verdict.
  - The refusal names the package, which is the remedy (`npm ci`).
- **Cons**:
  - Reads `package.json` files under the worktree (bounded walk).
  - An undeclared missing import keeps the false RED.
- **Trade-off**: +1 of 1 false RED refused when declared, +3 of 3
  genuine-RED causes certified, +1 bounded directory walk (<= 20000
  directories) on runs that print the block, 0 on every other run

### Option C: Keep 0.13.8's verdict and document it
- **Approach**: No code. README states that a config-load failure is
  certified.
- **Pros**:
  - No new refusal, so no new way to block a genuine RED.
- **Cons**:
  - The false RED the issue was filed for stays.
- **Trade-off**: +0 of 1 false RED refused, +3 of 3 genuine-RED causes
  certified, +0 lines of code

## Decision

**Chosen: Option B**

Its trade-off line is the only one with both `+1 of 1` and `+3 of 3`.
Option A's `1 of 3` is the result PR #226 already reached and withdrew.
Option C leaves the issue open.

The rule, each clause pinned by a test in
`tests/test_red_vitest_config_load.py`:

1. **Block.** `failed to load config from <path>`, then the `Startup Error`
   rule, then `Cannot find package '<name>'`, with only blank lines
   between. `Cannot find module '<path>'` and `Could not resolve` are not
   this block.
2. **Every rule accounted for.** The number of `Startup Error` rules equals
   the number of such blocks. One block that does not qualify keeps the
   verdict for the whole output.
3. **Declared.** The nearest `package.json` at or above the config's
   directory, inside the worktree, lists `<name>` in `dependencies`,
   `devDependencies`, `peerDependencies` or `optionalDependencies` with a
   value that is not a `workspace:`/`file:`/`link:`/`portal:` protocol or a
   path.
4. **Not local.** No `package.json` under the worktree (outside
   `node_modules` and dot-directories) has `"name": "<name>"`. A walk that
   passes 20000 directories gives up and keeps the verdict.
5. **Absent.** No `node_modules/<name>/package.json` from the config's
   directory up to the worktree root.
6. **One vitest command.** `scripts.test` (or ISSUE-137's direct run) is
   one vitest command. Beside another command, that one may have failed
   the branch's test without a line the kit reads (SPEC-135).
7. **The branch changed only its tests.** No JavaScript, TypeScript or
   JSON file other than the scoped test files is in the branch's whole
   delta — deleted files and both sides of a rename included
   (`_whole_delta`, read with `--no-renames`). When that delta is not
   known (no merge base, or a git reading failed) nothing is refused
   (PR #231 review, rounds 1-2). With the config, the manifest and whatever
   they load as the base branch has them, a config that cannot load is the
   environment's failure. A branch that touched any of them may be adding
   the package it imports — declared by it or by an earlier change,
   written or not — and keeps the verdict.
8. **No failure evidence.** As for every SPEC-179 marker, a counted failed
   test or file keeps the verdict, and so does a jest `Test Suites: N
   failed` line (a suite that failed to load is RED under SPEC-179).

A qualifying run is refused as `no-run`, quoting `failed to load config
from <path> — Cannot find package '<name>'`. Each block counts as one
explained failed run in SPEC-179's workspace count.

## Trade-offs Accepted

- An import of a package that is **not declared** keeps 0.13.8's false RED.
  It cannot be told from a package the branch is about to add.
- A branch that changed any JavaScript, TypeScript or JSON file besides
  its scoped tests keeps 0.13.8's verdict, so a dependency the branch
  itself added and did not install is still a false RED. The refusal is
  for the worktree whose install is stale or missing.
- The local-package walk skips `node_modules` and dot-directories, does
  not follow symlinked directories, and keeps the verdict — without a line
  saying so — past 20000 directories, on a directory or `package.json` it
  cannot read, and when the root's `workspaces` reach into a
  dot-directory.
- A config outside the worktree, a `.ts` config whose failure prints a
  different third line, and vitest behind a wrapper (`cross-env … vitest`,
  `npm run unit`) keep 0.13.8's verdict.
- Clause 7 counts untracked and unstaged files too, and a test the kit
  does not scope (`feature.test.mjs`). A stray `results.json`, or a
  `package-lock.json` rewritten by an install in the worktree, keeps the
  false RED with no line saying why (PR #231 review round 5, declined:
  narrowing the set is what rounds 1-4 showed to be unsafe).
- pnpm and yarn are out of scope (ISSUE-187): the gate runs npm.
- The shape was measured on vitest 4.1.10 only in this change; the issue
  records the same three lines on 5.1.2. A release that rewords any of
  them returns to 0.13.8's verdict, not to a refusal.

## Migration

None. The change adds a refusal on one output shape; no flag, file or
stored state changes.

## Rollback

`git revert` of the implementing commit restores 0.13.8's verdict for the
shape. Trigger: a report of a genuine RED refused with `failed to load
config`. Under 10 minutes.

## Open Questions

- Should `implement/red` run `npm ci` itself when it sees this block?
  Owner: kit maintainer. By: when ISSUE-187's refusal is first reported in
  a field run.
