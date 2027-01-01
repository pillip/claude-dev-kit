# SPEC-143: Refuse a merge whose `issues.md` moves a record backwards

> Linked Issue: ISSUE-143
> Status: `accepted`
> Date: 2027-01-01
> Author: kit maintainer

## Problem

A squash merge replays one branch's view of `issues.md`. A branch that took
`main` in and kept its own copy of the file carries a diff that deletes what
`main` recorded since, and the merge applies it. On 2026-12-27 this reverted
a `done` status, two `Spec:` fields and a whole filed issue. CI was green
each time, because `validate_issues.py` checks one version's shape and a
record moving backwards is not a shape violation.

## Context

- Replayed over `main`'s history (`git log --first-parent -- issues.md`,
  186 commits): the comparison this SPEC adopts flags 4 commits and 0 of
  the other 182. The 4 are `d3e2c9f` (#184, the incident the issue
  describes: ISSUE-131 `done` → `backlog`, two `Spec:` fields, ISSUE-140
  gone) and three more from 2026-12-28 that nobody had noticed as such
  (`cd4475d`, `f8f3b11`, `eb4ad85`: ISSUE-148, 150 and 153 deleted, three
  `Branch:` fields emptied).
- `.github/workflows/ci.yml` runs on `pull_request` with `fetch-depth: 0`.
  `actions/checkout` leaves HEAD at the pull request's merge commit, so
  `HEAD^1` is the target and the working tree is what the merge would
  produce.
- A 3-way merge can only delete a target line when the branch's own diff
  against the merge base deletes it. So checking the merge of the branch's
  latest commit covers a later squash: lines the target adds afterwards are
  not in that diff.
- The repository's convention since 2026-12-28 is to edit `issues.md` on
  `main` only. That is an instruction; the three 2026-12-28 commits above
  happened under it.

## Options

### Option A: Require the branch to be up to date before a merge that touches `issues.md`
- **Approach**: A CI step (or branch protection's "require branches to be
  up to date") fails when the branch does not contain the target's tip.
- **Pros**:
  - No parsing of `issues.md`.
- **Cons**:
  - It does not catch the measured cause. The branch in #184 HAD taken
    `main` in; it kept its own copy of the file while doing so.
  - Every PR re-runs CI whenever `main` moves.
- **Trade-off**: 0 of the 4 replayed regressions caught, +1 CI run per PR
  per push to `main`.

### Option B: Compare each record on the target with the merge result
- **Approach**: `scripts/registry_regression.py <target> <merged>` parses
  both files and reports an issue that is gone, a `Status` that left `done`
  or `drop`, a Board box that went from `[x]` to `[ ]` or a Board entry
  that is gone, and a `Spec`/`PR`/`Branch`/`GH-Issue` that was set and is
  empty. A CI step runs it on pull requests against `HEAD^1`.
- **Pros**:
  - Catches all 4 replayed regressions and names the issue and both values.
  - A forward change, a new issue on either side, and any body edit pass.
- **Cons**:
  - Text the target added inside an issue's body and the merge dropped is
    not seen.
- **Trade-off**: +4 of 4 replayed regressions caught, +0 of 182 ordinary
  commits flagged, +1 script (about 130 lines), +1 CI step (< 1 s).

### Option C: Forbid pull requests from changing `issues.md` at all
- **Approach**: A CI step fails when the merge result's `issues.md`
  differs from the target's.
- **Pros**:
  - Catches every revert, body text included.
- **Cons**:
  - A branch that files an issue or moves a Status forward is refused.
    ISSUE-143's second and third acceptance criteria require those to pass.
  - The kit's own skills write the registry from a branch in consumer
    projects; the rule would be this repository's alone.
- **Trade-off**: 4 of 4 caught plus body text, and 100% of pull requests
  that legitimately edit the registry refused.

## Decision

**Chosen: Option B**

It catches 4 of 4 replayed regressions with 0 of 182 ordinary commits
flagged, and it is the only option that passes a forward Status change and
a new issue (Option C refuses both; Option A catches 0 of 4).

- Leaving a non-terminal state backwards (`doing` → `backlog`) is not
  reported: unassigning work is ordinary.
- `done` → `drop` is not reported: both are terminal.
- Exit 0 clean, 1 a record moved backwards, 2 a file could not be read or
  compared (a code fence never closed, an issue id with two sections, a
  merge conflict marker), or the target holds no issue section.
  Exit 2 exists so a wrong path or a half-read file cannot read as a pass.
- Fields are read from an issue's metadata block (before its first `####`),
  Board entries from the `## Board` section, and nothing from a fenced code
  block, so registry syntax quoted in a body is not a record (PR #230
  review).
- The CI step skips when the target has no `issues.md`.

## Trade-offs Accepted

- **Body text is not protected.** #184 also dropped amendments to
  ISSUE-134's Goal and Scope; this check would have flagged that merge for
  its other seven records, but a merge that dropped only body text passes.
- A branch that deliberately deletes an issue or reopens a `done` one is
  refused. The registry's convention is to drop an issue, not delete it,
  and to reopen under a new number.
- The check runs in CI on pull requests. A merge made outside a pull
  request (a local squash pushed to `main`) is not checked.
- `STATUS.md` and `CHANGELOG.md` are not compared.

## Migration

None for data. `ci.yml` gains one step; the next pull request runs it.

## Rollback

Remove the CI step, or `git revert` the commit. The signal would be a pull
request refused for a change its author intended, such as reopening a
`done` issue in place. Rollback takes one commit, and the registry returns
to being protected by the habit of grepping `main` after each merge.

## Open Questions

- [ ] Should `/ship`'s `checks` phase run the same comparison for consumer
  projects, using `git merge-tree` to build the merge result locally?
  Owner: kit maintainer, by: a field report of a reverted registry outside
  this repository.
- [ ] Should a per-issue body hash catch dropped body text? It would also
  fire on every legitimate edit made on both sides. Owner: kit maintainer,
  by: the next body-text revert.
