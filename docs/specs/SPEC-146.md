# SPEC-146: Accept Maestro flows as mobile e2e tests, and decide what `tests-written` requires when the e2e gate is off

> Linked Issue: ISSUE-146
> Status: `draft`
> Date: 2026-12-27
> Author: kit maintainer

## Problem

On an Expo project, `implement/tests-written` — a **blocking** checkpoint —
rejects the kind of test its own failure message recommends, and accepts a file
that tests nothing. Measured 2026-12-27 against a real git worktree:

| the branch adds | `tests-written` |
|---|---|
| `e2e/chat.yaml` with `- assertVisible: "Send"` | `FAIL: no test files were created or modified.` |
| `e2e/chat.test.ts` containing only `expect(true).toBe(true)` | `PASS: 1 test file(s) with real assertions: e2e/chat.test.ts` |

The failure message prints
`Web: tests/e2e/*.spec.ts | Mobile: e2e/*.yaml or e2e/*.test.ts`
(`scripts/verify_checkpoint.py`), while the selector it fails on,
`_TEST_NAME_RE`, is
`(?:^|/)(?:test_[^/]+\.py|[^/]+_test\.py|[^/]+\.(?:spec|test)\.(?:ts|tsx|js|jsx))$`
— **no yaml pattern anywhere**, and `_TEST_SOURCE_SUFFIXES` is
`('.py', '.ts', '.tsx', '.js', '.jsx')`.

So the cheapest way past a blocking gate on a mobile UI issue is an empty
`.test.ts` under `e2e/`. That file also flips
`verify_gates.py::_detect_mobile_framework` from `maestro` to `detox`
(measured: `'detox'` for the hollow file), so the hollow test does not merely
pass — it changes which runner the e2e gate would use.

A blocking control that refuses the right artefact and accepts a hollow one
teaches the agent to write the hollow one. That is the behaviour this decision
has to end.

## Context

- **Two modules disagree about what a mobile e2e test is, with no shared
  definition.** `_mobile_e2e` appears in neither `scripts/verify_checkpoint.py`
  nor `scripts/verify_gates.py`. The checkpoint selects test files through
  `_branch_test_files()` (name match or `_defines_test_functions`); the gate
  classifies the framework in `_detect_mobile_framework()`.
- **The gate's own detection is narrower than the issue assumes.** Measured on
  four fixtures:

  | fixture | `_detect_mobile_framework` |
  |---|---|
  | `e2e/chat.yaml` (with assertion) | `maestro` |
  | `e2e/chat.yaml` (`launchApp` only) | `maestro` |
  | `.maestro/chat.yaml` | `''` |
  | `e2e/flows/chat.yaml` (nested) | `''` |

  It globs `e2e/*.yaml` and `e2e/*.yml` at the top level only, and it cannot
  tell an asserting flow from a launch-only one. ISSUE-146's Scope proposes the
  shared definition cover `e2e/**/*.yaml|yml` **and** `.maestro/**/*.yaml|yml`,
  so routing both callers through one helper **widens the gate's detection**
  as a side effect. Relaxing a shared contract for a new caller must be a
  decision, not a side effect — it is called out in Open Questions below.
- **`verify_checkpoint.py` reads neither of the two fields this decision needs.**
  Measured on `main`: `'Platform' in source` is `False`, and it never calls
  `read_gate_config` nor mentions `Gate Overrides`. So *any* platform-aware or
  gate-aware rule here is new input, not a new branch over input it already has.
- **`verify_implement_tests_written` has 8 conditionals today** (`ast.If`
  inside the function, measured on `main`). Every option below adds to that
  count; the number is the budget this decision spends.

  **Correction, measured after the third review:** Option B's trade-off line
  below says `8 -> 12 (+4)`, and the shipped implementation has **22** —
  `ast.If` plus `ast.IfExp` over `verify_implement_tests_written`. The metric
  is named because it changes the answer: `ast.If` alone gives 20, and adding
  comprehension `if`s gives 28. Measured per commit on this branch under
  `If + IfExp`: 13, 18, 18, 18, 21, 22, 22, 22. No commit is credited with the
  rise, because the two an earlier draft credited both landed when the count
  was already 22.
  The estimate was wrong by a factor of three, and it was wrong in the
  direction that matters: conditionals are what this SPEC calls its budget, and
  the budget was overrun without the overrun being noticed until a reviewer
  re-derived it. Most of the excess is not Option B — it is the refusal
  and reporting branches successive review rounds added. The ones in THIS
  function are the three flow states, the two WARN paths and the both-causes
  refusal; the block-scalar window and the sub-key strip live entirely in
  `scripts/mobile_e2e.py` and contribute nothing to this count.

  Three earlier drafts of this paragraph were themselves wrong, which is the
  point it is making. The first said "the ten", listed six items summing to
  eight, and attributed two of them to a file the count does not measure. The
  second deleted the figure as unverifiable and replaced it with "well over
  twice that" — more than 24, when the value was 22 — plus "it has grown again
  with each review round", which was false. The third stated a figure that is
  right and a history that is wrong under every metric: "20 for three review
  rounds" matches no commit on this branch under `If + IfExp` (13, 18, 18, 18,
  21, 22, 22, 22) and no commit under `If` alone (12, 16, 16, 16, 19, 20, 20,
  20) shows a 20 -> 22 transition at all. Unchecked numbers, three drafts
  running, in the paragraph about unchecked numbers — which is why the metric
  is now named and the whole series is printed rather than summarised.
  Recorded rather than re-estimated: a number stated as a budget and then not
  checked is the defect, not the number.
- **`References:` has only just acquired a producer** (ISSUE-145, in flight).
  On this repository's own registry — 147 issues — **0** are `UI: true`, so
  there is no corpus here from which to measure how often a `References:` entry
  would be present. Option C's cost is therefore estimated, not measured, and
  the SPEC says so rather than inventing a figure.
- `Platform: mobile` is already in `templates/issues.md` and is now emitted by
  the planner (ISSUE-145), so the field this decision keys on will be present
  on new issues. **Correction, measured after the first review:** it is also
  present on nearly all existing ones — of 147 `### ISSUE-` blocks, 142 carry
  `- Platform:` (141 `web`, 1 `mobile`), and only 5 lack it. The conclusion the
  `web` default rests on survives and is in fact stronger: those 141 say `web`
  explicitly, so the default changes nothing for them. The original claim that
  the field was absent was wrong.

## Options

The accept-a-Maestro-flow half is not in dispute — it is the issue's Goal, and
every option below includes it. What these options decide is the **gate-off
case**: what `tests-written` requires from a `UI: true` issue when
`docs/test_plan.md`'s Gate Overrides disable the e2e gate for its platform, so
nothing will ever run the file being demanded.

### Option A: Keep requiring the file (today's behaviour)

- **Approach**: Add Maestro flows to the accepted set and require at least one
  assertion command, and change nothing about the gate-off case. A `UI: true`
  issue must produce an e2e file whether or not anything runs it. The
  checkpoint continues to read neither `Platform` nor the Gate Overrides table.
- **Pros**:
  - The smallest change: one shared helper, one assertion check, one corrected
    message. No new input source for the checkpoint.
  - No new way for a UI issue to satisfy a blocking gate, so no new hollow-pass
    surface beyond what the assertion check closes.
  - Nothing to measure about `References:` coverage, which is currently
    unmeasurable here (0 `UI: true` issues).
- **Cons**:
  - The gate-off case stays incoherent: the project has said "do not run e2e
    for this platform" and the checkpoint still blocks on an e2e file. That is a
    control blocking legitimate work — the one thing this repository's rules
    say a control may never do.
  - A team that disabled the gate because it has no device farm is pushed back
    toward the hollow file, which this option's assertion check now rejects for
    yaml but still accepts for `.test.ts` with a trivially true expectation.
- **Trade-off**: +0 new input sources, +2 conditionals (8 → 10), +0 days over
  the baseline fix; leaves 1 known case where a blocking checkpoint demands an
  artefact that 0 gates will execute.

### Option B: Downgrade to a WARN that names the disabled gate

- **Approach**: The checkpoint learns the issue's `Platform` and calls
  `verify_gates.read_gate_config()` for the Gate Overrides table. When the e2e
  gate for that platform is disabled, the UI rule becomes a WARN that prints
  which override turned it off and which file would have satisfied it; exit
  status is unchanged by that WARN. When the gate is enabled, Option A's rule
  applies unchanged.
- **Pros**:
  - Removes the one case where the checkpoint blocks work nothing can verify,
    without weakening the rule where the gate does run.
  - The WARN names the override, so the next reader sees *why* the rule relaxed
    rather than finding it silently absent — the difference between a stated
    boundary and a hole.
  - Reuses an existing parser (`read_gate_config`) rather than adding a second
    reader of `docs/test_plan.md`.
- **Cons**:
  - Makes `docs/test_plan.md` — an author-writable in-tree file — able to
    relax a blocking checkpoint. Anyone who can edit the repo can already edit
    the checkpoint's inputs, but this is the first time that file reaches
    `tests-written`.
  - +1 new input source and a new coupling from `verify_checkpoint.py` to
    `verify_gates.py`.
  - A `UI: true` mobile issue with the gate off can now ship with no e2e
    artefact at all, and the only thing standing between it and an unreviewed
    screen is the reviewer reading the WARN.
- **Trade-off**: +1 new input source (Gate Overrides) and +1 cross-module
  dependency, +4 conditionals (8 → 12), +0.5 day over Option A; converts 1
  false block into 1 warned pass, and makes 1 author-writable file able to
  relax a blocking checkpoint.

### Option C: Require a non-empty `References:` when the gate is off

- **Approach**: Option B's detection, but instead of warning, the rule
  *substitutes*: with the e2e gate off, a `UI: true` issue satisfies
  `tests-written` only if `References:` resolves to at least one existing design
  file (ISSUE-133's `reference_paths.contained()`). The issue then carries
  either a runnable e2e test or a cited design for a human to review the screen
  against — never neither.
- **Pros**:
  - The only option under which "the gate is off" does not reduce what a UI
    issue must carry. It swaps one obligation for another instead of dropping
    it.
  - Gives `References:` a second consumer with teeth, which is what ISSUE-145
    built the producer for.
  - The reviewer's hand-check becomes bounded and named — open these files,
    compare them to the screen — instead of open-ended.
- **Cons**:
  - **Its cost cannot be measured yet.** `References:` acquired a producer only
    in ISSUE-145, and this repository has 0 `UI: true` issues, so how often a
    real project's UI issue carries a resolvable reference is unknown. If the
    answer is "rarely", this option replaces a false block with a *different*
    false block — strictly worse than Option A, because the new one is harder to
    diagnose.
  - Depends on an unmerged change (ISSUE-145) and on LLM behaviour no test
    reaches (whether the planner fills the field).
  - The failure message has to explain a substitution, which is the hardest
    kind of refusal to write clearly: two causes, two remedies.
- **Trade-off**: +1 new input source, +1 hard dependency on unmerged ISSUE-145,
  +6 conditionals (8 → 14), +1 day over Option A; converts 1 false block into
  either 0 or 1 false blocks depending on an unmeasured `References:` fill rate,
  with no corpus available to measure it before shipping.

## Decision

**Chosen: Option B**

Option C's trade-off line is the one that settles it: it costs +1 hard
dependency on an unmerged change and +6 conditionals to convert one false block
into *"either 0 or 1 false blocks depending on an unmeasured fill rate"*. A
decision whose benefit cannot be stated as a number before shipping is not
ready, and this repository's rule is that a disclosed residual must be measured
or it is itself the defect. Option A's line concedes the thing the rules forbid
outright — a blocking checkpoint demanding an artefact that 0 gates will
execute, which is a control blocking legitimate work.

Option B spends +1 input source and +4 conditionals to remove exactly that case
while keeping the rule intact wherever the gate actually runs, and it states the
relaxation in the output rather than leaving it to be discovered.

Option C is not rejected on its merits — it is deferred until the fill rate it
depends on can be measured. That measurement is named in Open Questions.

## Flow Location Boundary (what `is_flow_path` accepts)

A flow is a `*.yaml`/`*.yml` under an `e2e/`, `.maestro/` or `maestro/`
directory at **any depth**, matched case-insensitively (macOS ships a
case-insensitive filesystem, so a project writing `E2E/` runs fine under
`maestro test e2e`). The exclusion vocabulary folds case for the same reason —
`Build/` and `build/` are one directory there, and an Xcode build output must
not satisfy a blocking UI gate.

Deliberately **not** accepted, stated here because `scripts/mobile_e2e.py`
points at this section for it:

- **A flow at the project root** (`smoke.yaml`). `maestro test smoke.yaml` is a
  valid invocation, but accepting it would turn this reader's input from three
  named directories into a whole-tree glob over every `*.yaml` in the
  repository, which makes every leniency in the content check reachable from
  any file. A project that wants root flows can point the gate at them with
  `mobile_test_framework` in `docs/test_plan.md`.
- **A flow under a directory the exclusion vocabulary names**
  (`packages/build/e2e/x.yaml`). `build` is excluded at any depth. A monorepo
  package genuinely called `build` is the cost.

**Residual, measured.** A dash-led string inside a nested sequence *value* is
credited as a command: `- tapOn:` / `    labels:` / `      - assertVisible`
reports `asserts`. The command check is a regex over lines, so it cannot tell a
list item that IS a command from a list item that is a command NAME appearing
as data. Narrowing it defeated four rounds of review in alternating directions;
a real YAML parse is the fix and `pyyaml` is already a declared dependency, but
`verify_checkpoint.py` runs under whatever `python3` the agent has, so a
parser-backed oracle needs a decision about the no-PyYAML path rather than a
second oracle beside the first. **ISSUE-151** carries it.

## Trade-offs Accepted

- `docs/test_plan.md` can now relax a blocking checkpoint. This is accepted
  because the file is already the gate's own configuration and is in the same
  tree as the code, but it is a real widening: before this, nothing an author
  wrote in a doc could change what `tests-written` demanded. The WARN names the
  override precisely so this is visible at the moment it happens.
- With the gate off, a mobile `UI: true` issue can reach `/ship` with no e2e
  artefact. We accept an unverified screen in exchange for not blocking on a
  file nothing runs; the reviewer carries it, told so by name.
- `verify_checkpoint.py` gains a dependency on `verify_gates.py`. Accepted over
  a second Gate Overrides parser: two parsers of one table is the drift this
  issue exists to fix, one module up.
- A `UI: true` issue with no `Platform` is treated as **web**, i.e. the current
  rule, so this change cannot relax anything retroactively. That is deliberately
  the conservative default. (Measured after the first review: 142 of 147
  existing issues DO carry the field — 141 of them `web` — so the default
  applies to 5 issues, all of them non-UI platform work.)
- A Maestro flow's assertion check is a **command-name** check
  (`assertVisible`, `assertNotVisible`, `assertTrue`, `assertNoDefectsInScreenshot`, `assertWithAI`, `extendedWaitUntil`, `scrollUntilVisible`), not
  semantic validation. A flow asserting something always true passes, exactly as
  `expect(true).toBe(true)` does today in TypeScript. This option does not close
  that; it closes the *launch-only* flow.

## Migration

1. Add `_mobile_e2e_flows(files)` and `_flow_has_assertion(path)` to one module
   and import it in the other, so `verify_checkpoint.py` and `verify_gates.py`
   both classify a flow through the same code. A test must assert **both**
   callers reach it, not merely that it exists.
2. Scope the widening explicitly: the helper recognises `e2e/**/*.yaml|yml` and
   `.maestro/**/*.yaml|yml`. `_detect_mobile_framework` today sees only
   top-level `e2e/*.yaml`, so this widens the gate — land it with a test naming
   each newly-recognised location, and a line in `README.md`'s gate table.
3. Add `_issue_platform(issue_id)` to `verify_checkpoint.py` (it reads no
   `Platform` field today), defaulting to `web` when absent.
4. Add the Gate Overrides lookup via `verify_gates.read_gate_config()`, guarded
   so a missing or unparseable `docs/test_plan.md` leaves the rule at its
   current, stricter behaviour — fail closed.
5. Rewrite the failure message so every form it names is a form the rule
   accepts, and feed each named form back through the rule in a test. The
   current message names `e2e/*.yaml`, which the rule rejects.
6. Add the WARN path and pin that it does **not** change the exit status.

No data or schema migration. No change to `templates/issues.md`.

## Rollback

`git revert`. The signal that would trigger it: a mobile UI issue shipping with
neither an e2e flow nor a reviewed screen, traced to the WARN having been
ignored — that is Option B's accepted risk becoming a real defect. Rollback
returns `tests-written` to demanding an e2e file in the gate-off case and to
rejecting Maestro flows; it is a single revert with no state to unwind, so
minutes.

If rollback happens, the follow-up is Option C with the fill rate measured, not
Option A — the false block is still a defect.

## Open Questions

- **What fraction of real `UI: true` issues carry a resolvable `References:`
  entry?** This is the number Option C needs and this repository cannot produce
  (0 `UI: true` issues of 147). Owner: kit maintainer, by the first `/kickoff`
  run on the Expo PRD — `validate_issues.py --ui-without-references` (ISSUE-145)
  reports it directly. If the answer is high, revisit Option C.
- **Should widening `_detect_mobile_framework` to `.maestro/` and nested
  `e2e/**` be its own change?** It is a gate behaviour change riding on a
  checkpoint fix. Owner: kit maintainer, at implementation time — if the test
  matrix for step 2 exceeds the rest of the change, split it.
- **Does a launch-only flow deserve FAIL or WARN?** This SPEC says FAIL, by
  analogy with a test file that defines no assertions. Owner: kit maintainer, at
  implementation; revisit if it blocks a legitimate smoke-only flow.
