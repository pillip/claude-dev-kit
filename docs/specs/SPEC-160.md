# SPEC-160: Report the Node packages an issue worktree can only resolve through the main checkout

> Linked Issue: ISSUE-160
> Status: `draft`
> Date: 2026-12-30
> Author: kit maintainer

## Problem

An issue worktree lives at `<main checkout>/.worktrees/<slug>`
(`WORKTREE_DIR=".worktrees"`, scripts/worktree.sh:62), and Node's resolver walks
every parent directory's `node_modules/`. Any package the worktree's own
`node_modules/` lacks is therefore found in `<main checkout>/node_modules/`. In
the ISSUE-157 field run (Expo SDK 58, 2026-12-29), `@react-native/jest-preset`
was missing from the worktree, `require.resolve` found the main checkout's copy,
and `implement/test` reported `PASS: tests passed` and `GATE PASS: unit`. The same
tree copied outside the checkout failed. This is a false pass: the gate certifies
dependencies that a clean clone of the branch does not have.

## Context

- **Resolution measured here** (node v22.18.0, hand-built packages, no
  registry). From `main/.worktrees/br`:
  - A package only in `main/node_modules/` resolves to the main checkout's copy.
  - With `NODE_PATH` set to the worktree's `node_modules` only, it still
    resolves there: `NODE_PATH` adds directories and removes none.
  - With an empty `main/.worktrees/node_modules/` as a guard, it still
    resolves there: a miss continues upward.
  - From the same tree outside `main/`, it is `NOT FOUND`.

  Node has no switch that disables the parent walk.
- **The worktree location is a contract.** 15 lines in 5 scripts and README
  name `.worktrees`:
  - `worktree.sh` creates it.
  - `kit_telemetry.py` relies on `<main-root>/.worktrees/<slug>` resolving to
    the main root.
  - `review_context.py` explains prunable registrations by it.
  - `verify_gates.py` and `mobile_e2e.py` prune it from their walks.
  - README documents it in three places.

  `.gitignore` carries `.worktrees/`.
- **The agent works inside the main checkout.** `/implement` cuts the worktree
  under the session's working directory and writes `.claude-kit/freeze-dir.txt`
  for it. In this session's harness, a `cd` outside the working directories does
  not persist, and an edit outside them is a permission decision. A worktree
  outside the checkout would sit outside the scope the agent runs in. That is
  read from the harness's behaviour, not measured against every client.
- **What already moved.** ISSUE-157 (merged, PR #193) removed the measured
  trigger: the worktree install no longer rewrites the lockfile. Every other way
  a branch can lack a dependency remains:
  - a package removed from `package.json` on the branch;
  - a failed or partial worktree install, which `verify_implement_test`
    continues past (ISSUE-162 item 1);
  - a peer the branch's lockfile does not carry.
- **Python is not affected.** Each worktree gets its own `.venv`, and Python's
  import system does not walk parent directories.
- **The ISSUE-156 bar.** A finding counts if it licenses a false pass or blocks
  legitimate work. Any control chosen here must not add the second kind while
  closing the first.

## Options

### Option A: Report the packages that resolve only through the main checkout

- **Approach**: In `implement/test`, after the dependency install and only for
  a JS project, compare the top-level package names (scoped names included)
  of every ancestor `node_modules/` of the worktree, the main checkout's among
  them, with those of `<wt>/node_modules/`. A worktree entry counts as present only
  if it has a `package.json`: an empty or half-extracted directory, or a broken
  link, is a miss for Node, which then walks up. Every name present in the
  first set and not present in the second is a package the worktree can
  resolve only through the parent walk. Print one `WARN` naming them (capped,
  with a count). The message says WHERE the packages are missing, not WHY. The
  same list can come from the branch dropping a dependency or from an install
  that did not finish, and the message must not assert either cause. The phase
  result is unchanged.
- **Pros**:
  - The measured case is reported: the preset was in main's `node_modules` and
    not in the worktree's.
  - Two directory listings, no subprocess and no runner configuration. Covers
    every tool that uses Node-style resolution (jest, metro, `npx` bins, plain
    `node`), because it describes the filesystem those tools walk rather than
    one resolver.
  - Silent when the two sets agree. The phase's output is then byte-identical
    to today's, so no legitimate run changes.
- **Cons**:
  - It reports what CAN escape, not what DID. A package main has and the
    branch does not use is listed too, for example on a branch behind `main`
    that predates a dependency.
  - It stays a WARN: the false pass becomes visible, not impossible.
  - Only top-level names are compared. A nested
    `node_modules/<pkg>/node_modules/<dep>` difference is not seen.
- **Trade-off**: ~0.5d impl, +2 directory listings per JS `implement/test`
  (0.88 ms each, measured on a 1,000-name tree with 25 scopes, APFS), 0 files moved, 0 contract changes;
  the false pass goes from silent to 1 WARN line but still exits 0.

### Option B: Create issue worktrees outside the main checkout

- **Approach**: Change `WORKTREE_DIR` to a sibling directory
  (`<parent>/<repo>.worktrees/<slug>`), so the worktree has no parent
  `node_modules/` to fall back on. Update every consumer of the `.worktrees`
  path, and migrate or keep reading existing worktrees.
- **Pros**:
  - Closes the false pass for every resolver at once: a missing package fails
    the run, as it would on a clean clone.
  - It also removes the class for anything else that walks upward from the
    worktree (`.npmrc`, `tsconfig` `extends`, `.babelrc` lookup), none of which
    was measured.
- **Cons**:
  - Breaks 15 path references in 5 scripts plus README, and
    `kit_telemetry.py`'s main-root resolution, which assumes nesting.
  - The worktree leaves the agent session's working directory, so every `cd`
    and edit into it crosses the scope the harness enforces (Context, third
    bullet).
  - Existing `.worktrees/` checkouts in user projects need a migration path.
- **Trade-off**: ~2.5d impl + migration, 6 files changed, 1 contract changed
  (the worktree location), and +1 permission boundary per worktree operation;
  closes the false pass for 100% of resolvers instead of making it visible.

### Option C: Fail when a module actually resolves into the main checkout

- **Approach**: Run the JS test command with
  `NODE_OPTIONS=--require <kit>/scripts/resolve_guard.js`. The guard wraps
  `Module._resolveFilename`, records every resolution that lands in
  `<main>/node_modules/` from inside the worktree, and makes the phase FAIL
  naming them.
- **Pros**:
  - Reports what DID escape, not what could, so there are no false positives
    for unused packages.
  - The measured preset was loaded at Jest config time through Node's own
    resolver, so this option would have caught it.
- **Cons**:
  - Jest resolves test-file imports with its own resolver (`jest-resolve`), and
    Metro uses its own too. An escape inside a test file is not seen, so a
    failing control looks the same as a quiet one.
  - `NODE_OPTIONS` is inherited by every child process and collides with a
    project's own `NODE_OPTIONS`. Patching a private Node API
    (`Module._resolveFilename`) is a maintenance liability across Node majors.
  - A FAIL from a partial signal can block a run whose only escape is a
    harmless dev tool.
- **Trade-off**: ~1.5d impl, +1 env var on every JS test run, covers Node's
  resolver only (0 of Jest's and Metro's test-file resolutions); FAIL instead
  of WARN.

### Option D (rejected): Hide the main checkout's `node_modules/` during the run

- **Approach**: Rename `<main>/node_modules/` away for the duration of the test
  run, then restore it.
- **Trade-off**: ~0.5d impl, but it mutates the main checkout. Any concurrent
  session, dev server or sibling worktree run loses its dependencies for the
  whole test run, and a crash leaves them gone; rejected on that alone.

## Decision

**Chosen: Option A**

Option A is the only option that is both silent for every run where nothing
can escape and free of new permission boundaries or contract changes: "0 files
moved, 0 contract changes". It reports the measured case, and it describes the
filesystem every resolver walks rather than one resolver's behaviour, which
Option C cannot do ("0 of Jest's and Metro's test-file resolutions").

Option B closes the defect outright, but it costs a changed worktree location
and a permission boundary on every worktree operation. That is the larger
change, and it is left as the escalation if the WARN proves not enough (Open
Questions).

## Trade-offs Accepted

- **The false pass is made visible, not closed.** `implement/test` still exits
  0 when a test passes only because of a package from the main checkout. The
  WARN is the counter-evidence: a quiet run and a defeated run no longer print
  the same thing.
- **Over-reporting.** A package the main checkout has and the branch does not
  use is named too. The message must therefore say "can resolve only through",
  not "resolved through".
- **Top-level names only.** A difference inside a package's own nested
  `node_modules/` is not compared.
- **Scope of the report.** Every ancestor's `node_modules/` is compared, not
  only the main checkout's, because that is what Node walks: a stray
  `.worktrees/node_modules`, a monorepo root, or `~/node_modules`. This was
  revised in review round 3 of PR #197; the first version disclosed this as a
  boundary, and closing it was cheaper than keeping the disclosure true. A
  worktree with no ancestor `node_modules/` gets no report, because nothing
  can be escaped to.

## Migration

1. Add the comparison to `verify_implement_test`, after
   `_ensure_deps_installed`, for a project with JS tests.
   - **The directories compared are the worktree's ancestors**, nearest
     first: every `<ancestor>/node_modules/` that exists. No git lookup is
     involved. Review round 2 had resolved "the main checkout" from git. Round
     3 made that unnecessary: the question is which directories Node walks,
     and the filesystem answers it directly.
   - It is silent only when the answer is known and empty: no ancestor has a
     `node_modules/`, or the sets agree.
   - When a directory cannot be listed, print one `NOTE:` saying the check did
     not run and why. "Could not compute" must not read like "computed and
     empty".
   - Read both top-level directories:
     - a `@scope/` entry contributes its children;
     - dot-entries such as `.bin` and `.package-lock.json` are ignored;
     - a worktree entry counts only with a `package.json`.
2. Messages:
   - **The worktree has no `node_modules/` at all.** One `WARN:` saying so,
     and name every ancestor `node_modules/` it resolves from instead. It does not
     list them, because a wholesale miss is not an over-report.
   - **Otherwise.** One `WARN:` naming at most 20 packages, then
     `and N more`. A second line says they are not present in
     `<wt>/node_modules/` and name the ancestor directories they resolve from,
     and
     that the cause can be the branch's `package.json` or an install that did
     not finish.

   Nothing else in the phase's output changes.
3. Tests, on real directory trees with no registry:
   - The measured shape: the package exists in main only and is reported.
   - Identical sets: no output change.
   - No ancestor has a `node_modules/`: no report.
   - A stray `.worktrees/node_modules`, plus a package only in a farther
     ancestor: both are reported.
   - A `--separate-git-dir` clone, a submodule, and a worktree inside another
     repository's directory: reported by the same rule.
   - A worktree entry with no `package.json`: reported, and checked against
     Node's actual resolution.
   - The worktree has no `node_modules/`: the distinct message.
   - Scoped names are handled.
   - The 20-name cap holds.
   - Mutation-check the nesting condition and the set difference.
4. README: one paragraph next to "Gates and installing" describing the report
   and its over-reporting.

No data or API migration. Existing worktrees need nothing.

## Rollback

`git revert` of the implementation PR. The change adds output only and changes
no exit code, so reverting it cannot break a run that passes today. Roll back
if the WARN fires on most JS runs with packages nobody uses: measured
over-reporting that trains readers to ignore it. Rollback takes one revert
commit.

## Open Questions

- [ ] Escalate to Option B (worktrees outside the checkout) if the WARN is
  observed to be ignored, or if a second false pass of this class is measured
  — owner: kit maintainer, by: the next field run on a JS project after this
  ships.
- [ ] Whether a non-empty report should FAIL once over-reporting has been
  measured on real projects — owner: kit maintainer, by: 0.13.0 planning.
- [ ] Whether the e2e gates (Playwright, Maestro, Detox) and `npx` lookups
  resolve the same way. Not measured. Option A's report covers them only
  because it describes the filesystem — owner: kit maintainer, by: before
  closing ISSUE-160.
