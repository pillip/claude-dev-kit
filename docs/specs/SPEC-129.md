# SPEC-129: Decline the close-time verdict gate and record the residual, rather than add a verdict vocabulary

> Linked Issue: ISSUE-129
> Status: `accepted` — the DECISION is accepted; the mechanism it decides on is DECLINED.
> Date: 2026-12-22
> Author: pillip

## Decision — 2026-12-22: DECLINE

**The close-time verdict gate is not adopted, and ISSUE-129 is retired.** The
mechanism drafted below — a `Verdict:` field with a closed vocabulary, a per-row
`Disposition`, and a `close` subcommand that refuses `Status: completed` without
them — is declined on its own measurements, re-derived after an independent
review in a separate context returned REWORK with two Criticals and five Highs
(`docs/review_notes/ISSUE-129.md`).

### Why the mechanism is declined

**It blocks the normal case on the entire corpus it would run against.**
`achieved` is refused when `stranded` is non-empty, and `stranded` is non-empty
**by design** whenever the `Roster-Watermark` withholds newer Board work. Three
of the four sprints the draft scores `achieved` say so in their own `## Meta` —
*"That restraint is the intended behaviour here — do not override it with
`KIT_SPRINT_DISPATCH_ABOVE_WATERMARK`."* Measured against today's registry, all
four are refused (`stranded` 27 / 25 / 23 / 28). A control that blocks legitimate
work is the one direction this repository forbids outright, and the draft's own
disarm battery — the four scope-less archives — structurally could not have seen
it, because those never reach the verdict branch.

**Its premise was false when written.** `docs/sprint_state.archive-2026-10-14-gate-evidence.md`
concluded its theme on 2026-10-14 by refusing `Status: completed`, writing
`Status: paused` instead, and recording a `## Superseded Hold Record` that says
why. `paused` plus a concluding section **is** the mechanism; the draft's Problem
statement asserts no such mechanism exists and never weighs it.

**Its motivating case is unreachable.** `declined`'s sole exemplar is that same
`gate-evidence` sprint, which is `paused`. The gate fires at the close that
writes `completed`, so it would never have run there — and with retroactive
verdicts out of scope, the mechanism built to close ISSUE-081's residuals with
one `declined` could not be applied to them, then or now.

### What the measurement actually shows

Re-derived with the kit's own parser, correcting three figures the draft
presents as evidence. Of the 12 archived sprint states, only **9** carry
`Status: completed`; `pipeline-gates` is a two-hunk mid-flight snapshot of the
sprint `boundaries` closes, so the draft counts one sprint twice. The sprints the
gate would actually fire on — scope present **and** `completed` — number
**five**, and the real question is how many of those concluded their scope:

| sprint | roster | concluding section |
|---|---|---|
| `retro` | 3/3 | **none** |
| `failopen` | 5/5 | yes |
| `integrity` | 4/4 | yes |
| `emitter` | 4/4 | **none** |
| `boundaries` | 3/3 | yes |

So the convention exists and is followed on **3 of 5**. The gap is real and it is
**two sprints**, not the systemic silence the draft describes — and every one of
the five is a 100% roster, which means `partial` and `declined` have **zero
instances** in the corpus the gate would see. A three-value vocabulary was
designed against a distribution that does not exist.

### The residual, accepted and disclosed

**Two of five scope-declaring completed sprints concluded nothing, and nothing in
the kit requires them to.** That is the accepted cost. It is not fixed by this
decision and no successor is filed, because the only mechanism measured against
it blocks the other three.

**Re-opener:** a measured cost traceable to an unconcluded sprint — an obligation
orphaned, or work redone, because a scope was never concluded. The ISSUE-081
case that motivated this issue is NOT such an instance: that sprint concluded
correctly via `paused` + hold record, and its residuals leaked for a different
reason, which `docs/specs/SPEC-100.md` has since closed by deciding the theme.

### What survives for a future attempt

The observation that `Status: completed` says nothing about the declared scope
is true and unaddressed. A future attempt starts from: five firing sprints all at
100% rosters; `paused` + a concluding section as the existing mechanism to
require rather than replace; the per-row `Reason: <failure-type>` the engine
**already writes** into `sprint_state.md` at five documented sites, instead of a
parallel `Disposition` column; and a definition of `achieved` that survives a
watermark legitimately stranding work.

---

## The draft below, kept as the record of what was proposed

Everything from here down is the original SPEC-129 draft, unedited, as the
reasoning of its date. It is retained because a declined design is worth more on
trunk than in a deleted branch — the next attempt should be able to read what was
tried and which of its measurements were wrong. Do **not** implement from it: its
Problem statement, three of its Context premises and its Decision's stated
discriminator are all refuted above and in `docs/review_notes/ISSUE-129.md`.



## Problem

A sprint's `Status: completed` means the loop exited; it says nothing about the
scope the sprint declared. Measured on this repository: **ISSUE-081 was dropped
after four review cycles and is still named by 10 open issues**, two of which
(ISSUE-085, ISSUE-100) have its subject as their own, and its branch
`issue/ISSUE-081-gate-evidence` is still on the remote at `6aeaf3d`. When two of
its residuals were finally closed (ISSUE-086/087, 2026-12-11) the only available
justification was an external fact — the subject does not exist in `main` — not
a decision about the theme. Nothing in the kit can conclude a theme, so a
declined theme leaks obligations into the backlog one issue at a time.

## Context

Constraints that bound the choice, each measured rather than assumed:

- **`Status: completed` is written by nobody.** `git grep` finds the vocabulary
  only in `templates/sprint_state.md:7` (`running | paused | completed`). The
  close is step 6 of `skills/sprint/SKILL.md`, which **reports** and does not
  write or gate. `sprint_queue.py` exposes `next-action`, `validate` and
  `ship-merge-decision`; `validate` is called at step 4f mid-loop, never at
  close. **There is no code surface at close to hook, so one must be added.**
- **ISSUE-128 made `Scope:` optional and that bound is load-bearing.** Four
  archived sprints (`iter8`, `sprint2`, `sprint2-final`, `spec055`) declare no
  scope and each completed 100% of its roster (12/12, 5/5, 1/1, 10/10). All four
  are now tracked (commit `2c0e473`), so they are a usable disarm corpus in CI.
- **ISSUE-127 is a hard prerequisite, not an ordering preference.** Until
  `32ad0a6`, `next-action` returned `DONE / "All issues are shipped, waiting, or
  dropped"` while rostered issues sat undispatched — 9 of 35 on a real product
  roster. A verdict rendered on that report would have been false by
  construction.
- **The vocabulary must be decided against the archives, not invented.** The 12
  archived sprints, scored by roster disposition:

  | verdict it would carry | archives | roster |
  |---|---|---|
  | (requirement does not fire — no scope) | `iter8`, `sprint2`, `sprint2-final`, `spec055` | 12/12, 5/5, 1/1, 10/10 |
  | `achieved` | `failopen`, `integrity`, `emitter`, `issue088` | 5/5, 4/4, 4/4, 1/1 |
  | `partial` | `retro`, `pipeline-gates`, `boundaries` | 3/9, 1/7, 1/7 |
  | `declined` | `gate-evidence` | 1/3 |

  Three verdicts cover all eight scope-declaring archives with none left over,
  and `declined`'s single instance is **ISSUE-081's own sprint** — the case whose
  residuals are still open. The vocabulary is not hypothetical.
- **The kit's own rule applies to the new refusal.** A declaration may license a
  false pass inside a stated boundary and may never block legitimate work, so a
  sprint with nothing to account for must close exactly as it does today.

## Options

### Option A: Close-time gate — a `close` subcommand the skill must call

- **Approach**: Add `sprint_queue.py close --sprint-state … --issues …`, which
  reads `## Meta`, the Issue Progress table, and the final `next-action`
  response. It exits non-zero unless either (a) no `Scope:` is declared, or
  (b) a `Verdict:` field carries one of `achieved | partial | declined` **and**
  every rostered row that is not shipped carries a one-line
  `Disposition:` drawn from `carried | dropped | superseded | blocked-on`.
  `achieved` is additionally refused when `excluded` or `stranded` is non-empty.
  Step 6 of the sprint skill calls it before writing `Status: completed`.
- **Pros**:
  - The check sits where the claim is made, so a verdict cannot be written
    without it — the failure mode is a non-zero exit, not a missed instruction.
  - Reuses ISSUE-127's `excluded` as the contradiction oracle instead of
    re-deriving undispatched work, so there is no second oracle to drift.
  - The scope-less path is a single early return, which makes the disarm
    direction one branch rather than a behaviour spread over the gate.
- **Cons**:
  - Adds a fourth subcommand and the kit's first close-time refusal; a new
    refusal is the thing most likely to block legitimate work.
  - The skill must be edited to call it, and the two pinned skill blocks exist
    precisely because that file is agent-read.
- **Trade-off**: +1 subcommand, +1 blocking gate, +~180 engine lines, +4 refusal
  classes, −10 orphaned obligations closable in 1 act, 0 change on the 4
  scope-less archives.

### Option B: Validator extension — fold the requirement into `validate_issues.py`

- **Approach**: Extend the existing registry validator to refuse a sprint-state
  file whose `Status` is `completed` while a declared `Scope:` has no `Verdict:`.
  No new subcommand; the check rides the validator the sprint already runs.
- **Pros**:
  - No new CLI surface, and the validator is already invoked by CI and by
    `/implement`, so the check runs in more places for free.
  - Zero skill edits, which avoids touching the two pinned agent-read blocks.
- **Cons**:
  - `validate_issues.py` validates `issues.md`, not `docs/sprint_state.md` —
    the subject is wrong, and widening it couples two files that are currently
    independent.
  - It fires **after** the close is written, so it reports a bad close rather
    than preventing one; the verdict is already in the file by then.
  - No access to the final `next-action` response, so AC-5 (an `achieved` that
    contradicts the dispatch report) cannot be checked at all.
- **Trade-off**: −1 subcommand, −0 skill edits, but −1 of 6 acceptance criteria
  checkable (AC-5 unimplementable) and +1 file coupling; detection moves from
  before-the-fact to after-the-fact.

### Option C: Report-only — extend step 6's report, add no gate

- **Approach**: Leave the close ungated. Step 6 additionally prints the declared
  scope, the roster disposition counts and a suggested verdict, and the operator
  writes whatever they choose.
- **Pros**:
  - Cannot block legitimate work, because it blocks nothing.
  - ~20 lines, no new refusal class, no new subcommand.
- **Cons**:
  - This is the status quo with more prose. The measured failure is not that
    nobody knows the theme is unresolved — ISSUE-100's title *is* the
    unresolved decision — it is that nothing requires resolving it.
  - Thirteen rounds of review on ISSUE-127 established that an obligation
    carried only by prose in an agent-read file is satisfied by a model that
    skips it, which is why that file now has two block-pinned paragraphs.
- **Trade-off**: +20 lines, 0 new refusals, 0 of 6 acceptance criteria
  mechanically enforced — the same 10 orphaned obligations remain open.

## Decision

**Chosen: Option A**

Option B's trade-off line is decisive against it: `−1 of 6 acceptance criteria
checkable (AC-5 unimplementable)`. AC-5 — that an `achieved` verdict may not
contradict ISSUE-127's dispatch report — is the entire reason this issue depends
on ISSUE-127, and a validator that cannot see the `next-action` response cannot
enforce it. Option C's `0 of 6 acceptance criteria mechanically enforced` is the
status quo restated. Option A pays +1 blocking gate and +4 refusal classes to get
all six enforceable, and its scope-less early return keeps the cost off the four
archives that must stay closeable.

## Trade-offs Accepted

- **The verdict attests the ROSTER, not the prose scope.** The engine cannot
  judge whether a several-hundred-character `Scope:` line was achieved; it can
  only check that the verdict does not contradict what the dispatch report
  observed. A sprint whose roster shipped completely but whose theme was not
  actually advanced can still write `achieved`. This bound is stated here
  because it is the one a reader will otherwise assume away.
- **A fourth subcommand and the kit's first close-time refusal.** The refusal
  surface grows, and a new refusal is the highest-risk thing this repo ships.
- **Retroactive verdicts are out.** The 12 archived sprints keep their current
  closes; the table above is an input to the vocabulary, not a backfill plan.
- **The disposition vocabulary is fixed at four values.** `carried | dropped |
  superseded | blocked-on` will not fit every case; the SPEC prefers a closed
  set that is checkable over free text that is not, having watched `Scope:`
  become several hundred characters of prose for exactly that reason.
- **Using the mechanism is a separate act.** This builds what could close
  ISSUE-081's residuals with one `declined`; it does not close them, and
  ISSUE-100 remains the decision.

## Migration

No data migration — `## Meta` gains optional fields and existing files parse
unchanged. Ordered steps:

1. Add `parse_sprint_verdict()` and `parse_row_dispositions()` to
   `scripts/sprint_queue.py`, mirroring `parse_sprint_scope()`'s three-way
   `(value, note, present)` shape so the two cannot drift into different idioms.
2. Add the `close` subcommand: scope-less → exit 0 with a `verdict: not-required`
   payload; scope present → the four checks, each with its own named refusal
   reason.
3. Wire AC-5 by passing the final `next-action` response (or re-computing it
   with the same arguments) and refusing `achieved` when `excluded` or
   `stranded` is non-empty.
4. Add `- Verdict:` and the per-row `Disposition` column to
   `templates/sprint_state.md`, both optional.
5. Edit `skills/sprint/SKILL.md.tmpl` step 6 to call `close` before writing
   `Status: completed`, regenerate, and update the pinned
   `REPORT_BLOCK` literal in `tests/test_sprint_queue.py` — the pin will fail
   until it is updated, which is the intended human review step.
6. Disarm battery against the four tracked scope-less archives: each must close
   exactly as today.
7. One end-to-end `declined` on a constructed theme with ≥ 3 dependents.

## Rollback

`git revert` the implementation commit. The `close` subcommand disappears, step
6 returns to reporting, and `Verdict:`/`Disposition` become inert text that the
parsers ignore — no sprint-state file becomes unreadable, because both fields
are optional additions to `## Meta` and to a table the parser already tolerates
extra columns in. Rollback is one revert plus `gen_skills.py`, under 5 minutes.

**Trigger for rollback**: any measured instance of the gate refusing a close
that a human judges legitimate. That is the direction this repo's rule forbids,
and one confirmed case outweighs the orphaned-obligation benefit.

## Open Questions

- **Does `partial` need to distinguish "work remains and is carried" from "work
  was abandoned mid-theme"?** The per-row dispositions carry that today, so the
  verdict does not repeat it — but three archives would have been `partial` with
  6 unaccounted rows each, and whether a reader can act on `partial` + 6
  dispositions is untested. Owner: pillip, by first real `partial` close.
- **Should `close` also refuse `declined` when the roster is 100% shipped?** A
  theme can be declined after its roster succeeded, so a blanket refusal is
  wrong; whether any contradiction check applies to `declined` at all is
  undecided. Owner: pillip, before implementation starts.
- **Does ISSUE-111's `INCOMPLETE` structured field belong in the same payload?**
  Both are close-time signals currently carried in prose. Deliberately not
  bundled here to keep this issue's blast radius at one gate. Owner: pillip,
  when ISSUE-111 is scheduled.
