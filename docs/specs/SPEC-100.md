# SPEC-100: Decline the decidable half of gate-evidence and retire its branch

> Linked Issue: ISSUE-100
> Status: `draft`
> Date: 2026-12-22
> Author: pillip

## Problem

SPEC-088 declined gate-evidence's disarm-*direction* property on 2026-10-31 and
left two Open Questions owned only by the role "next sprint planner": whether
the remaining **detection-only** half should ship on its own, and whether
`issue/ISSUE-081-gate-evidence` keeps living. Those are one question asked from
both ends — the branch exists *because* the lift might happen — and deciding
them separately is how one of them becomes permanent by default. The branch is
**24 commits and 15,341 insertions across 17 files with no consumer**, and
ISSUE-081 is `Status: drop` while still being named by **10 open issues**.

## Context

Every figure below is re-derived from this repository, not quoted from
ISSUE-100, and the ones that exist only on the branch are **recorded here so the
branch can be deleted without losing them** — which is what ISSUE-100's Goal
asks for.

**The branch, measured at `6aeaf3d1c31977aedf8a53fd574d395166a37774`:**

| | |
|---|---|
| commits ahead of `main` | 24 |
| insertions / files | 15,341 / 17 |
| files absent from `main` | 8 |
| `scripts/verify_gate_evidence.py` | 1,881 lines |
| `tests/test_gate_evidence_contract.py` | 5,908 lines |
| `tests/fixtures/gate_evidence/` | 4 diffs + README, ~6,376 lines |
| `docs/review_notes/ISSUE-081.md` | 105 lines |

**`SPEC-081` is NOT among the losses.** `main` carries **632 lines** of it
against the branch's **551** — the 2026-10-31 amendment that declined the
direction property is on `main` and absent from the branch. The authoritative
SPEC record is already on trunk; the branch's copy is the stale one.

**What the review found at the point of withdrawal — the measurement that
decides this, and the one that exists only on the branch.**
`docs/review_notes/ISSUE-081.md` records **24 findings: 3 Critical, 4 High,
7 Medium, 10 Low**, unresolved when the work was dropped. Two Criticals are
decisive:

- *"A blocking review gate is silently disarmed by author-writable local refs
  that are invisible in the diff"* — the gate does not gate.
- *"AC-9.3's widening produces a FALSE blocking finding on honest repos with no
  attacker — an AC-3 violation"*, measured through the real consumer on a
  remote-less repo (`git init`, no remote).

The second is the direction this repository forbids outright: a control may
license a false pass inside a stated boundary and may **never** block legitimate
work. A third Critical has detection mis-bucketing a `def`-shaped line inside a
string literal, so a real gate-adding diff reads as gate-free.

**The prior measurements that bound the value of shipping anyway**, from
SPEC-081 and SPEC-088 and still on `main`: the blocking half re-derived at
**0 of 6** historical instances; detection recall **1 of 5** against the symbol
that actually failed open; the human handed an **empty list** on **2 of 5**; and
the one measured widening moves recall 1→2 of 5 while taking the whole-tree gate
count from **101 to 152**.

**What shipping the decidable half would still cost**, from ISSUE-100: the
detection-only dependency closure is **23 symbols / 268 definition lines**
against 1,310 for the full engine — small enough that this is a real question —
plus a new `review/gate-evidence` entry in `VERIFIERS` and the four committed
fixtures.

**Out of scope by construction.** ISSUE-088 declined the direction property with
a falsifier and a re-opener recorded in SPEC-088's Decision. This SPEC does not
re-litigate it.

## Options

> ISSUE-100's Scope In fixes the outcome at exactly two.

### Option A: ROUTE — ship the detection-only half as a `review/gate-evidence` phase

- **Approach**: Lift the 23-symbol / 268-line detection closure from the branch,
  register `("review", "gate-evidence")` in `VERIFIERS`, commit the four
  fixtures, and route it as a blocking phase that reports which gates a diff
  adds without asserting anything about their disarm direction.
- **Pros**:
  - The detection closure is genuinely small — 268 lines against the 1,310-line
    full engine — so the lift fits a normal issue budget.
  - Ten currently unevidenced shipped gates would at least be *enumerated*
    mechanically rather than from an author's memory.
- **Cons**:
  - The three Criticals are unresolved and two of them are in the detection path
    itself: the string-literal mis-bucket is a detection defect, and the
    author-writable-ref disarm defeats any blocking phase built on it.
  - The false-blocking-on-honest-repos Critical is an AC-3 violation that must
    be fixed before anything routes, and its fix is the same ref-resolution
    rework the direction property needed.
  - A phase that enumerates gates without judging them produces a list the
    human must then act on — and that list was measured **empty on 2 of 5** of
    the instances it exists for.
- **Trade-off**: +268 engine lines, +1 blocking phase, +6,376 fixture lines,
  +3 Criticals to resolve first (2 in the detection path), -0 of 6 historical
  instances covered, list empty on 2 of 5 target instances.

### Option B: DECLINE — retire the branch, preserve the measurements on trunk

- **Approach**: Record this decision and the branch's measurements in the SPEC
  record, delete `issue/ISSUE-081-gate-evidence` local and remote, close
  ISSUE-100, and state in `issues.md` that the ten shipped gates remain
  unevidenced with the figure that bounds the cost.
- **Pros**:
  - Removes 15,341 lines of unconsumed code whose only three Criticals include
    one that silently disarms it and one that blocks honest repos.
  - Closes a decision that has been open since 2026-10-31 and converts
    ISSUE-085's premise from "backfill evidence" to "there is no evidence
    mechanism to backfill into", which is a decision rather than a default.
  - Costs nothing to reverse: the SHA is recorded here and the branch is one
    `git push origin <sha>:refs/heads/<name>` away from returning.
- **Cons**:
  - **Ten shipped blocking gates stay unevidenced.** That is the accepted cost
    and it is the whole of it.
  - The 268-line detection closure is discarded along with the rest, so a future
    attempt re-derives it.
- **Trade-off**: -15,341 lines, -24 commits, -1 open decision, -3 unresolved
  Criticals, +10 gates left unevidenced, recovery cost 1 command from a recorded
  SHA.

## Decision

**Chosen: Option B — DECLINE**

Option A's trade-off line settles it: `+3 Criticals to resolve first (2 in the
detection path)`. The lift's whole appeal is that the detection closure is small
and self-contained, and two of the three unresolved Criticals are *in that
closure* — the string-literal mis-bucket makes detection miss real gate-adders,
and the author-writable-ref disarm makes any blocking phase built on it
defeatable by state invisible in the diff. The third, a false blocking finding on
a remote-less repo with no attacker, is an outright violation of the rule that a
control may never block legitimate work, and its fix is the same ref-resolution
rework the already-declined direction property required. Against that, Option A
buys a list measured **empty on 2 of 5** of the instances it is for and `0 of 6`
historical coverage. Paying three Criticals for that is not a trade.

## Trade-offs Accepted

- **Ten shipped blocking gates remain unevidenced, permanently as far as this
  decision goes.** This is the cost, stated plainly rather than softened: the kit
  ships blocking guards for which no disarm battery attributes a test to the
  guard. SPEC-081 and SPEC-088 hold the reasoning for why the mechanisms that
  would have fixed that were declined; this SPEC adds the last of them.
- **The 268-line detection closure is discarded.** A future attempt re-derives
  it rather than lifting it. The dependency-closure figures are preserved above
  so that attempt starts from a measured estimate.
- **`docs/review_notes/ISSUE-081.md` is not migrated to trunk.** Its 24 findings
  are summarised here with the three Criticals quoted; the file itself goes with
  the branch, and the SHA is recorded for anyone who needs the full text.
- **ISSUE-085's premise changes rather than being answered.** This SPEC does not
  close ISSUE-085; it makes its subject non-existent, which is a different act
  and is noted on the issue rather than performed silently.

## Migration

No code change and no data migration — this decision removes a branch and adds a
record. Ordered:

1. This SPEC lands on `main` carrying the branch's measurements (done by the
   commit that adds this file).
2. `issues.md`: ISSUE-100 → `Status: done`, `Spec: docs/specs/SPEC-100.md`, with
   the DECLINE and the retired SHA recorded in the issue body.
3. `issues.md`: ISSUE-085 gains a note that its premise is now void — the
   evidence mechanism it would backfill into is declined — so it is re-scoped or
   closed as a deliberate act, not left to be discovered.
4. Append a closing amendment to `docs/specs/SPEC-081.md` pointing at this SPEC,
   so a reader arriving at SPEC-081 learns the theme concluded.
5. Delete the branch: `git branch -D issue/ISSUE-081-gate-evidence` and
   `git push origin --delete issue/ISSUE-081-gate-evidence`.

## Rollback

The branch tip is **`6aeaf3d1c31977aedf8a53fd574d395166a37774`**, and it is kept
reachable by an annotated tag pushed to `origin`:

```
retired/ISSUE-081-gate-evidence -> 6aeaf3d
```

**The tag, not the recorded SHA, is what makes this reversible**, and the
distinction was corrected during execution rather than reasoned about: deleting
the branch on both sides leaves the objects unreachable from any ref, so a
recorded SHA whose objects have since been garbage-collected is a note, not a
rollback plan. The tag keeps them permanently fetchable while its name says the
decision is made rather than pending — which is the actual thing ISSUE-100
objected to about a living branch.

To restore:

```
git push origin retired/ISSUE-081-gate-evidence^{}:refs/heads/issue/ISSUE-081-gate-evidence
```

One command, byte-identical, under a minute. Verified after retirement: the
1,881-line engine and the 105-line review record are both still fetchable
through the tag.

**Trigger for rollback**: a measured fail-open instance that the detection half
would have caught, i.e. a gate added without an attributed battery where
`detect_gates` would have named the symbol. One such instance re-opens the
question; the recall figures above (1 of 5, empty on 2 of 5) are the prediction
this trigger tests.

## Open Questions

- **Does ISSUE-085 close or re-scope?** Its subject — backfilling paired evidence
  for ten gates — has no mechanism to backfill into once this lands. Closing it
  is defensible and so is re-scoping it to "state the ten unevidenced gates in
  the README". Owner: pillip, by the next registry pass.
- **Does ISSUE-116 (`M14`) survive this?** It is a mutation-survivor verdict in
  the same theme; whether it is independent of the declined mechanism is
  unchecked. Owner: pillip, when ISSUE-116 is scheduled.
- **Should the ten unevidenced gates be NAMED somewhere a user reads?** This SPEC
  accepts leaving them unevidenced but does not decide whether that residual is
  disclosed in `README.md` or only in the SPEC record. Owner: pillip, with the
  ISSUE-085 decision above.
