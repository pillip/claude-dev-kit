# SPEC-138: Which `validate_issues.py` checks fail the run

> Linked Issue: ISSUE-138 (with ISSUE-125)
> Status: `accepted`
> Date: 2027-01-02
> Author: kit maintainer

## Problem

`validate_issues.py` printed every finding and exited 0 for all but two of
them. ISSUE-006 asked for a non-zero exit when a `done` issue marked
`Spec-Required: true` has no SPEC; it was never met, and ISSUE-132 merged in
exactly that state. ISSUE-125 adds a check (an issue registered in only one
of `## Board` and `## Issue Detail`) whose acceptance criteria also ask for a
non-zero exit. Four skills stop on exit 1, in every project that uses the
kit, so each promotion is a new refusal for other people's rosters.

## Context

- Callers that stop on exit 1: `/kickoff`, `/issue`, `/spec`, `/scan`
  (their `SKILL.md.tmpl`), and this repository's CI step.
- Repo rule: a check may not block work that is correct.
- Counts measured 2027-01-02 on this repository's `issues.md` (186 issues)
  and on 18 other rosters found on the maintainer's machine (807 issues):

| check | this repo | other rosters that fire |
|---|---|---|
| done without its SPEC | 1 (ISSUE-029: two paths in one field) | 0 of 18 |
| duplicate issue number | 0 | 0 of 18 |
| dangling `Depends-On` | 0 | 1 of 18 (7 findings) |
| dependency cycle | 0 | 0 of 18 |
| Board / Detail disagreement, checkbox-line form | 28 detail-only | 6 of the 9 that have a Board |
| estimate / AC count / AC format / empty PRD-Ref / empty Depends-On / chain depth | 21 in total | not counted: style |

- The six rosters that fail the Board comparison keep the Board as a table,
  as plain `- ISSUE-001 —` bullets, or with a range line (`ISSUE-001 ~
  ISSUE-026`). Three of them are in that state by design, not by omission.

## Options

### Option A: Promote every check to an error
- **Approach**: `validate()`'s findings all make the exit code 1.
- **Pros**:
  - One rule; ISSUE-006's criterion is met.
- **Cons**:
  - This repository fails on 21 style findings; the skills stop in other
    projects on an AC that is not Given/When/Then.
- **Trade-off**: +14 of 14 checks enforced, 7 of 18 other rosters newly
  blocked at minimum (6 Board + 1 dangling), +21 findings to fix here

### Option B: Classify per check, and scope the Board comparison to a flag
- **Approach**: A table in the script (`CHECK_CLASSES`) gives each check a
  class and a reason. Promoted: done-without-SPEC and duplicate number
  (0 of 18 other rosters fire on either). The Board comparison is an error
  only with `--board-parity`, which this repository's CI passes. The rest
  stay warnings. A test fires each check alone and asserts the exit code its
  class states.
- **Pros**:
  - ISSUE-006's criterion is met as written; ISSUE-125's is met where the
    Board shape it assumes exists.
  - No other roster measured changes verdict.
- **Cons**:
  - A half-registration in another project that does use this Board shape
    is not reported unless that project passes the flag.
- **Trade-off**: +2 checks enforced everywhere, +1 enforced here, 0 of 18
  other rosters newly blocked, +1 finding fixed here (ISSUE-029), +28 Board
  lines restored here

### Option C: Keep all warnings and amend ISSUE-006's criterion
- **Approach**: No code; ISSUE-006's AC is reworded to "prints a warning".
- **Pros**:
  - Nothing can be newly blocked.
- **Cons**:
  - The state ISSUE-132 merged in stays mergeable; ISSUE-125 cannot meet
    its criteria.
- **Trade-off**: +0 checks enforced, 0 of 18 rosters blocked, -2 acceptance
  criteria left unmet (ISSUE-006 AC-4, ISSUE-125 AC-1/2)

## Decision

**Chosen: Option B**

Its trade-off line is the only one with both a non-zero number of checks
enforced and `0 of 18 other rosters newly blocked`.

The classification is `CHECK_CLASSES` in `scripts/validate_issues.py`; the
script is the record, and `tests/test_issues_board_parity.py::
test_each_check_exits_as_its_class_says` holds it to the behaviour. The
reasons, per check:

| check | class | reason |
|---|---|---|
| section-style `PRD-Ref` unresolved | error | ISSUE-132: the section is quoted as authoritative |
| `References:` unresolved | error | ISSUE-133: the file is handed to a developer |
| `done` + `Spec-Required: true` + no readable SPEC | error | ISSUE-006 AC-4; observed on ISSUE-132; 0 of 18 |
| duplicate issue number | error | every reader keeps one of two sections; 0 of 19 |
| Board / Detail disagreement | error with `--board-parity` | the line shape is this kit's own; 6 of 9 other Boards differ |
| `doing`/`waiting` + no SPEC yet | warning | the SPEC is written on the branch after the status moves; an error would stop the flow that writes it |
| estimate vocabulary | warning | an annotated value still reads to a person |
| AC count, AC format | warning | authoring style |
| empty `PRD-Ref`, empty `Depends-On` | warning | a roster without a PRD is legitimate; the queue reads empty as none |
| dangling `Depends-On` | warning | 1 of 18 other rosters fires (7 findings) |
| dependency cycle | warning | 0 of 19 fire, and no harm observed to justify a new refusal |
| chain depth > 3 | warning | planning advice |
| a process AC whose command cannot run, or that claims more than a pass | warning | authoring advice; `/implement`'s test checkpoint refuses it (ISSUE-196) |
| Status / Board box disagreement | warning with `--board-parity` | 7 `done` issues unticked when it landed (ISSUE-197); exit code unchanged |

ISSUE-006's criterion ("exits non-zero with a clear error naming the
issue") is met without amendment.

The Board comparison reuses `registry_regression.parse` (ISSUE-143): Board
entries from the `## Board` section, detail headings outside fences. A file
that module cannot compare (an unclosed fence, an id with two sections) is
an error under the flag, not a pass.

Added by PR #232's review:
- A `### ISSUE-N:` heading inside a fenced code block is an example. It is
  left out of every check that fails the run.
- `Status` and `Spec-Required` are compared by their first word, so
  `done (PR #12)` is `done`.
- For the done-without-SPEC error, `Status`, `Spec-Required` and `Spec`
  are read from the metadata block only: the unfenced lines ahead of the
  issue's first `####`. A `Spec:` value may be backticked, annotated or a
  markdown link; the path it leads with names the file, and a file
  mentioned after it does not.
- For the comparison, the Board is the first `## Board` section of the
  file. An id listed on it twice is an error under the flag. The merge
  check (`registry_regression.regressions`) still reads every `## Board`
  section, as before.
- An unclosed code fence is one warning. The two promoted checks leave
  out every issue after it; the `PRD-Ref` and `References:` checks read
  every part, fenced or not, as they did before.
- A heading inside a multi-line `<!-- … -->` comment is an example too.
- For the comparison, the Board is chosen among the `## Board` sections
  ahead of the first issue when there is one, otherwise among all of them:
  the one with the most entries.
- A `Spec:` value must lead to a file, not a directory. Bold, italics, a
  `#anchor` and trailing punctuation around the path are not part of it.

Declined in review, and why:
- An unclosed code fence stays a warning, not an error. The two promoted
  checks cannot tell an example from an issue after it, and failing the
  run there would stop four skills on a stray fence in a body.
- Fields under a `####` sub-heading are not read by the done-without-SPEC
  error. The merge check reads the same block (ISSUE-143), because body
  bullets such as `- PR:` are common in this registry.
- A `### ISSUE-N:` line at column 0 inside a fence indented four or more
  spaces counts as a heading, as it does in the merge check.
- `--board-parity` with `--ui-without-references`, or without a current
  `registry_regression.py` beside the script, is exit 2 (could not run).

## Trade-offs Accepted

- A project whose `done` issue lost its SPEC file now stops `/issue`,
  `/kickoff`, `/spec` and `/scan` until the field or the file is fixed.
  None of the 18 rosters is in that state.
- `Spec:` holds one path. ISSUE-029 listed two; it now names one and its
  body names the other.
- Other projects get no Board comparison unless they pass `--board-parity`.
  No skill passes it.
- Dangling dependencies and cycles stay warnings although neither is ever
  correct. Promoting them is a separate decision with its own measurement.
- The 18 rosters are one maintainer's projects, not a sample of the kit's
  users.

## Migration

1. On `main`: restore the 28 missing Board lines and give ISSUE-029 one
   `Spec:` path (done ahead of this change, so CI passes when it lands).
2. Land the script, the flag in `.github/workflows/ci.yml` and the tests.

## Rollback

`git revert`. The flag disappears from CI with it. Trigger: a report of a
roster blocked by one of the two promoted checks. Under 10 minutes.

## Open Questions

- Should `/kickoff` write the Board in the checkbox-line form and the skills
  pass `--board-parity`? Owner: kit maintainer. By: when a field run reports
  a half-registration.
- Promote cycle and dangling-dependency? Owner: kit maintainer. By: when
  either is observed stalling a sprint queue.
