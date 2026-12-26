# SPEC-134: Plan a detailed PRD into issues without regenerating the derived docs

> Linked Issue: ISSUE-134
> Status: `draft`
> Date: 2026-12-27
> Author: pillip

## Problem

`/kickoff` always runs six subagents and re-running it overwrites every output.
When the PRD is itself the detailed spec — exact copy tables, token values, state
tables — the regenerated `docs/requirements.md`, `docs/ux_spec.md`,
`docs/architecture.md` and `docs/data_model.md` are paraphrases that can drift
from it, and nothing detects the drift. The project this kit is being prepared
for is exactly that shape, so the choice is forced now: either `/kickoff` gains
a mode that skips those four, or every Expo/RN issue is planned against four
documents that restate the PRD less precisely than the PRD does.

The decision that actually needs making is narrower than the feature. ISSUE-134's
own Implementation Notes flag it: *"The mode-aware gate is the risk, and it is
the shape this repo has been bitten by."* Three blocking checkpoints require the
four documents. If the mode makes them relax, the thing that disarms three
blocking gates is a marker in a file the author can edit.

## Context

**Measured 2026-12-27**, by running the real checkpoints against two fixture
projects that differ only in whether the four derived docs exist
(`verify_checkpoint.py --skill <s> --phase <p>`, both fixtures a git repo with
digest, `issues.md`, `docs/test_plan.md`, `STATUS.md`):

| checkpoint | derived docs present | absent |
|---|---|---|
| `implement/test-plan` | 0 | 0 |
| `implement/figma` | 0 | 0 |
| `implement/issue` | 0 | 0 |
| `implement/tests-written` | 1 | 1 |
| `kickoff/prd-digest` | 1 | 1 |
| `kickoff/requirements` | 0 | **1** |
| `kickoff/ux-architecture` | 0 | **1** |
| `kickoff/data-model` | 0 | **1** |
| `kickoff/planning` | **0** | **0** |

Four facts follow, and they bound every option below:

1. **No `/implement` checkpoint reads the four derived documents at all.** Every
   `implement/*` row has the same verdict in both columns; the two non-zero rows
   fail identically in both for unrelated reasons (no `GH-Issue` field, no
   worktree). So ISSUE-134's AC-3 — *"`/implement` runs with the four derived
   docs absent, its `test-plan` checkpoint passes and the phase completes"* — is
   **already true today**. It is a regression pin, not work.
2. **Exactly three checkpoints require them**, and all three are `kickoff/*`:
   `verify_kickoff_requirements`, `verify_kickoff_ux_architecture`,
   `verify_kickoff_data_model`. Each is reached only by a `{{CHECKPOINT_CMD}}`
   line inside `skills/kickoff/SKILL.md` — the step that produced the document it
   checks.
3. **`kickoff/planning` already passes without them.** The gate that guards the
   artifacts this mode exists to produce — `issues.md` and `docs/test_plan.md` —
   does not consult the four at all.
4. **No checkpoint reads `STATUS.md` today.** `grep -n "STATUS.md"
   scripts/verify_checkpoint.py` returns nothing. A mode marker there would be a
   new consumer of author-writable state, not an extension of an existing one.

Two standing constraints from this repository's own rules:

- A control may license a false pass only inside a boundary that is STATED, and
  it may **never** license blocking legitimate work.
- The recorded lesson behind ISSUE-134's warning: *"A gate whose subject is
  COMPUTED must distinguish 'computed and empty' from 'could not compute' — and
  the identity it computes against must not be author-writable local state."*
  And: *"An attestation that can satisfy a gate is forgeable — shape validation
  is not provenance."*

## Options

### Option A: Mode-aware gates reading a marker in `STATUS.md`

- **Approach**: `/kickoff --issues-only` writes a mode line into `STATUS.md`.
  The three checkpoints read it; in issues-only mode they pass with a line saying
  the document is absent by design. Absent or unparseable marker ⇒ require the
  full default set and name the marker that could not be read.
- **Pros**:
  - The gates keep running in both modes, so "I skipped it" and "it passed" stay
    distinguishable in the checkpoint log.
  - Matches ISSUE-134's AC-4 as literally written.
- **Cons**:
  - `STATUS.md` is author-writable, so **a present, well-formed marker disarms
    three blocking gates**. Fail-closed on absence does not help: the defeat is
    a valid marker, not a missing one. This is the exact shape the repo's lesson
    names, and the kit's own `/kickoff` prose instructs agents to write
    `STATUS.md`.
  - Adds the first `STATUS.md` consumer in `verify_checkpoint.py`, so every later
    gate inherits the precedent that a workspace file can relax a blocking gate.
- **Trade-off**: +3 relaxable blocking gates, +1 new author-writable trust
  dependency, +~120 lines of marker parsing and its fail-closed tests, 0 gates
  removed.

### Option B: The mode changes which checkpoints the skill RUNS; no gate is mode-aware

- **Approach**: `--issues-only` runs Phase 1, Phase 1.5, then `planner` and
  `qa-designer`, and simply never invokes `--phase requirements`,
  `--phase ux-architecture` or `--phase data-model`. The three checkpoints are
  not touched: they stay exactly as strict, and a project in this mode never
  claims to have passed them. `kickoff/planning` still runs and still gates, and
  it already passes without the four documents (measured). The mode is recorded
  in `STATUS.md` for the **reader**, explicitly as narrative with no gate
  consuming it.
- **Pros**:
  - **No gate can be relaxed by editing a file**, because no gate reads the mode.
    The attack surface Option A creates does not exist.
  - The three gates keep their current meaning exactly: "this document exists and
    has its sections". No new "absent by design" verdict to get wrong.
  - Smallest diff in `verify_checkpoint.py`: none.
- **Cons**:
  - A gate that is **not invoked** is indistinguishable from a gate an agent
    **forgot** to invoke. The protection is the skill prose naming which
    checkpoints each mode runs — a prose invariant, which this repo has
    repeatedly found weaker than a mechanical control.
  - ISSUE-134's AC-4 becomes vacuous and must be amended rather than silently
    satisfied.
- **Trade-off**: 0 relaxable blocking gates, 0 new author-writable trust dependencies, -120 lines vs Option A, 0 lines changed in `verify_checkpoint.py`; enforcement moves from a data field to skill prose, joining the 11 `/kickoff` checkpoint invocations already relying on it.

### Option C: Derive the mode from the artifacts, with no marker at all

- **Approach**: A gate infers issues-only mode when none of the four exist while
  the digest, `issues.md` and `docs/test_plan.md` do.
- **Pros**:
  - Nothing to forge: the "marker" is the file tree.
- **Cons**:
  - **"Absent by design" and "absent by accident" become the same input**, which
    is precisely what ISSUE-134's Goal says must be distinguishable. A project
    whose `/kickoff` crashed after Phase 1.5 looks identical to one planned in
    this mode, and the gate would pass it.
  - The file tree is author-writable too — `rm docs/requirements.md` relaxes the
    requirements gate.
- **Trade-off**: +0 lines of parsing but 3 blocking gates relaxed by `rm` alone, and 1 required distinction lost ("absent by design" vs "absent by accident"), which is the direction ISSUE-134's Scope rules out ("Out: auto-detecting a 'detailed' PRD").

## Decision

**Chosen: Option B**

The trade-off line that tips it is Option A's: *+3 relaxable blocking gates, +1
new author-writable trust dependency*. Any local record of the mode is forgeable,
so a design where the mode RELAXES a blocking gate is defeated by editing one
line of `STATUS.md` — and `/kickoff`'s own prose tells agents to write that file.
Option B pays for avoiding this with a prose invariant, which is a real cost, but
it is the cost the other ten `/kickoff` checkpoint invocations already carry; it
adds no new class of weakness, while Option A does.

Measurement decided the rest: because no `/implement` checkpoint reads the four
documents, and `kickoff/planning` already passes without them, Option B needs
**zero** changes to `verify_checkpoint.py`. The feature is a `/kickoff` skill
change plus tests, not a gate change.

## Trade-offs Accepted

- **The mode is enforced by skill prose, not by a mechanical control.** An agent
  that runs `--issues-only` and then also invokes `--phase requirements` gets a
  legitimate failure; an agent that runs default mode and silently skips those
  three checkpoints is not caught by anything this SPEC adds — exactly as it is
  not caught today.
- **`STATUS.md`'s mode line is inert.** It is for a human reading the project
  later. No gate may consult it; a future issue that wants to must first solve
  the forgeability problem, and this SPEC is the record that it was not solved
  here.
- **ISSUE-134's AC-4 is amended, not met.** As written it pins the fail-closed
  direction for "a mode-aware checkpoint". There are none, so the AC is replaced
  by one that asserts the absence: no checkpoint reads the mode marker, pinned by
  a test, so a later change cannot quietly introduce one.
- **No auto-detection**, per the issue's Scope. The flag stays explicit.

## Migration

No data migration. Ordered steps:

1. Add the `--issues-only` flag to `skills/kickoff/SKILL.md.tmpl`: a mode section
   naming exactly which phases and which checkpoint invocations each mode runs.
2. In that mode, pass the full PRD **and** the digest to `planner` and
   `qa-designer`, and pass any of the four derived docs that already exist as
   additional context — never create or overwrite them.
3. Require section-style `PRD-Ref`s from the planner in this mode (ISSUE-132's
   `prd_section.py` makes them resolvable and its `implement/prd-refs` gate makes
   them blocking — which is why ISSUE-134 depends on ISSUE-132).
4. Write the mode line into `STATUS.md` as narrative, with a comment in the
   template stating that no gate reads it.
5. Tests: the five-artifact assertion with pre-existing derived docs proven
   **byte-identical** afterwards; generated issues' refs resolve and
   `validate_issues.py` exits 0; a test asserting `verify_checkpoint.py` contains
   no reader of the mode marker; default-mode fixtures unchanged;
   `gen_skills.py --dry-run` clean.
6. Amend ISSUE-134's AC-3 (already true — pin it) and AC-4 (replace with the
   absence assertion), recording both amendments in `issues.md`.

## Rollback

`git revert`. The flag disappears, `/kickoff` returns to always running six
subagents, and `STATUS.md`'s mode line becomes inert text — which it already is
under this decision, so nothing downstream changes behaviour. A project planned
in this mode keeps its `issues.md` and `docs/test_plan.md`; only re-running
`/kickoff` behaves differently. Rollback is a single revert with no data
migration, so minutes.

Signal that would trigger it: an agent running `--issues-only` and then invoking
one of the three skipped checkpoints anyway, or reporting the mode as a reason a
checkpoint passed. Either means the prose invariant is not holding and the
mechanical control Option A was reaching for is needed after all — at which
point the forgeability problem has to be solved first, not worked around.

## Open Questions

- [ ] Should `/sprint` surface the mode in its own status output, given no gate
      consults it? — owner: pillip, by: before ISSUE-134 implementation starts
- [ ] Does `qa-designer` produce a usable `docs/test_plan.md` from a detailed PRD
      without `docs/requirements.md`? Measured only that the GATE passes; not that
      the content is good. — owner: pillip, by: ISSUE-134 implementation
- [ ] If a later issue wants a gate to read the mode, what non-forgeable carrier
      could hold it? — owner: pillip, by: whenever that issue is filed
- [ ] `scripts/validate_spec.py` warns without enforcing, the same shape
      ISSUE-138 owns for `validate_issues.py`. Measured while writing this SPEC:
      its first draft had two unmeasurable trade-off lines, and the script
      printed `2 violation(s) across 1 SPEC(s)` and **exited 0** — so the SPEC
      would have passed any caller reading only the exit code, including
      `/spec`'s own step 18 which says to re-run until the validator passes.
      Recorded here rather than in a PR body because ISSUE-138 does not exist on
      `main` yet; fold it into that issue's scope once ISSUE-132 lands, so the
      "which checks enforce" decision is made once for both scripts. —
      owner: pillip, by: ISSUE-138
