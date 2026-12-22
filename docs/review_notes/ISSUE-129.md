# Review Notes — PR #174 (SPEC-129, spec-only)

_Independent review in a separate context, 2026-12-22. Verdict: **REWORK**._
_Filed here because a deferred finding is only real if it has a durable carrier._

The reviewer used the kit's own parser as its oracle
(`parse_sprint_table` / `parse_sprint_scope` / `parse_issues_metadata` /
`compute_queues`), which is what SPEC-129's proposed `close` subcommand would
use. Three of its findings falsify measurements the SPEC presents as its
evidence; I re-derived those three myself before recording them, and one came
back **worse** than reported.

## Critical

### C1 — the gate refuses `achieved` on every sprint it would fire on

`SPEC-129.md` specifies that `achieved` is refused when `excluded` or `stranded`
is non-empty. But `stranded` is non-empty **by design** whenever the
`Roster-Watermark` withholds newer Board work — and three of the four archives
the SPEC scores `achieved` say so in their own `## Meta`, in their own words:

- `failopen`: *"That restraint is the intended behaviour here — do not override
  it with `KIT_SPRINT_DISPATCH_ABOVE_WATERMARK`."*
- `emitter`: *"That restraint is intended — never set
  `KIT_SPRINT_DISPATCH_ABOVE_WATERMARK`."*
- `issue088`: same sentence.

Re-derived here, and this is where it is worse than the review reported — the
review measured `integrity` as permitted; against today's registry **all four**
are refused:

| archive | `stranded` | `achieved` |
|---|---|---|
| `failopen` | 27 | **REFUSED** |
| `emitter` | 25 | **REFUSED** |
| `issue088` | 23 | **REFUSED** |
| `integrity` | 28 | **REFUSED** |

A sprint that discovers work mid-flight and correctly declines to dispatch it is
the normal, well-run case. The gate as specified makes `achieved` unreachable
for all of it. That is a control blocking legitimate work — the one direction
this repository forbids outright — and the Migration's disarm battery (the four
scope-less archives) structurally cannot see it, because those never reach the
verdict branch at all.

### C2 — `boundaries` would be refused `achieved` and required to write a disposition the vocabulary cannot express

`docs/sprint_state.archive-2026-11-07-boundaries.md` carries its own close-out:
*"3 of 3 shipped. ISSUE-096 `f3d4ed6`, ISSUE-102 `4a65414`, ISSUE-103
`6a5a5da`."* The registry agrees — all three are `Status: done`. But the Issue
Progress table was never updated, so `compute_queues` reports
`excluded: [(ISSUE-102, unrecognised-phase), (ISSUE-103, unrecognised-phase)]`.

The gate would refuse `achieved` — the only true verdict — and demand a
`Disposition` on two rows that **shipped**. None of
`carried | dropped | superseded | blocked-on` means "shipped". The operator's
options are a false verdict, a false disposition, or editing the Phase cell — and
editing the cell on an instruction is exactly what this repo's pinned
`ROUTING_BLOCK` and `skills/sprint/SKILL.md` step 4c forbid.

## High

### H1 — the Decision's single stated decisive reason is false

Option B was rejected on `-1 of 6 acceptance criteria checkable (AC-5
unimplementable)`. AC-5's oracle is a **pure function of the two files** —
`compute_queues(parse_sprint_table(text), parse_issues_metadata(issues_text))` —
with no CLI, no subprocess and no recorded response needed. The reviewer ran it.
`validate_issues.py` is in the same directory and `import sprint_queue` is a
two-line change. The SPEC's own Migration step 3 concedes the recomputation path,
which means A and B rest on the same recomputation. Option B still loses on the
wrong-subject and after-the-fact cons, but the line the Decision calls decisive
does not hold, so the Decision must be remade on different grounds.

### H2 — the verdict table's denominators are not derivable

Claimed `partial` rows: `retro` 3/9, `pipeline-gates` 1/7, `boundaries` 1/7.
Measured with the kit's parser: **3/3, 1/3, 1/3**. No reading of the files
produces 9 or 7. Under the SPEC's own criterion (100% roster → `achieved`),
`retro` belongs in `achieved`, not `partial`. The `achieved` and no-scope rows
all reproduce exactly; only the three `partial` rows do not.

### H3 — three of the "12 archived sprints" were never closed, and two are the same sprint

Re-derived here: `gate-evidence` is `Status: paused`; `pipeline-gates` and
`issue088` are `Status: running`. Only **9 of 12** carry `completed`. And
`pipeline-gates` versus `boundaries` is **exactly two diff hunks** — the `Status:`
line and the added close-out — with identical `Started:`, `Scope:`,
`Roster-Watermark:` and a byte-identical Issue Progress table. It is a mid-flight
snapshot of the sprint `boundaries` closes, counted by the SPEC as an independent
`partial` data point.

Net: of the sprints the gate would actually fire on — scope present **and**
`Status: completed` — there are **five**, and every one is a 100% roster.
**`partial` and `declined` have zero instances in the corpus the gate would
see.** The SPEC's claim that "the vocabulary is not hypothetical" is the opposite
of what the archives show for two of its three verdicts.

### H4 — the gate can never reach its own motivating case, and `paused` already does the job

`declined`'s sole exemplar is `gate-evidence`, whose own file says *"Status
`paused`, not `completed` — the scope was not delivered and the record must say
so."* The gate fires at the close that writes `completed`; it would never have
run there. Combined with "retroactive verdicts are out", the mechanism built to
close ISSUE-081's residuals with one `declined` cannot be applied to them, then
or now.

This also refutes the SPEC's Problem statement. `gate-evidence` **concluded its
theme** — by refusing `completed` and writing a `## Superseded Hold Record`
saying why. "Nothing in the kit can conclude a theme" is false; `paused` plus a
hold record is the existing mechanism, and the SPEC never weighs it before
dismissing Option C as "the status quo with more prose".

### H5 — the "only in `templates/sprint_state.md:7`" premise is false, and it changes who writes `Status`

`git grep "running | paused | completed"` returns **6 hits**, including
`agents/team-lead.md:192` — which `sprint_queue.py:1092`'s own docstring already
says. It matters because `agents/team-lead.md` carries a second copy of the
`## Meta` template and instructs team-lead to rewrite the file "editing only
`Iteration` and `Status`" at **step 4d, on every phase**. So the actor that
writes `Status` is team-lead at 4d, not the skill at step 6 — and a
`Status: completed` written at 4d is already in the file when step 6 runs. That
is precisely the con used to reject Option B.

## Medium

- **M1** — Migration step 5's claim that the pinned test will fail is
  conditionally false. A `close` call added as a separate paragraph immediately
  before `6) Report sprint results to user:` passes the pin, because
  `REPORT_BLOCK` is a paragraph-equality guard and anything outside that one
  paragraph is invisible to it.
- **M2** — the disposition vocabulary re-types oracles the kit owns: `dropped` ↔
  `Status: drop`, `blocked-on` ↔ `Status: waiting`, `superseded` ↔ prose +
  `drop`. And the engine **already writes a per-row disposition** —
  `Status=waiting, Reason=<failure-type>` — documented at five sites. SPEC-129
  never mentions `Reason`; a parallel `Disposition` column gives one fact two
  writers in two files, and `boundaries` already shows those two disagreeing.
- **M3** — a real disposition the four values cannot express: **"handed to a
  human for a decision"**. ISSUE-129's own Implementation Notes *require*
  distinguishing "a human must do this" from "waiting on another issue", and
  nothing covers ISSUE-127's `manual` cause. It occurs on real rows in three of
  the eight scope-declaring archives.
- **M4** — `stranded` rides only `DONE`, so a sprint that exits by exhausting
  `--max-iterations` is held to a *looser* bar than one that completes. Inverted
  direction, unaddressed.

## Low

- **L1** — "−10 orphaned obligations closable in 1 act" is unsupported: 17 blocks
  mention ISSUE-081, 9 open, but only 5 carry `Depends-On: ISSUE-081` and 3 of
  those are open. A `declined` verdict cannot close an issue that merely mentions
  it in prose.
- **L2** — the SPEC validator passed on form: `MEASURABLE_PATTERN` matches any
  `[+-]\s*\d+\s+\w+`, so `-0 skill edits` satisfies it. The lines are *shaped*
  measurable; two of the load-bearing numbers in them are the ones refuted above.

## What the reviewer verified as TRUE

Nothing in code writes `Status: completed`; `sprint_queue.py` exposes exactly
three subcommands; `validate` is invoked only at step 4f; step 6 reports and does
not gate; four archives declare no `Scope:` and each completed 100% of its
roster; `issue/ISSUE-081-gate-evidence` was on the remote at `6aeaf3d`;
ISSUE-081 is `Status: drop`; the `REPORT_BLOCK` pin exists and fires for in-block
edits; `achieved`'s four rows and `declined`'s one row reproduce exactly.

## Disposition

**SPEC-129 is not patchable into correctness.** Its Problem statement is refuted
(H4), three of its Context premises are false or underived (H2, H3, H5), its
Decision's only stated discriminator does not hold (H1), and the gate it
specifies blocks the normal case on the entire corpus it would run against (C1).
What survives is the underlying observation — that `Status: completed` says
nothing about the declared scope — and the archives, now correctly measured.

A rewrite would have to start from: five sprints the gate would fire on, all at
100% rosters; `paused` + hold record as the existing conclusion mechanism; the
existing `Reason` field instead of a parallel `Disposition`; and a definition of
`achieved` that survives a watermark legitimately stranding work.
