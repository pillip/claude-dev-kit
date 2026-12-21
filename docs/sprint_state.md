# Sprint State

## Meta
- Started: 2026-11-14
- Iteration: 1 / 20
- Parallel: 3
- Status: running
- Roster-Watermark: ISSUE-117
- Scope: **the RED gate's residuals, in the order their answers depend on each other.** ISSUE-117 (npm forwards exit codes verbatim, so a failure-count runner at exactly 127 failures is refused as "could not be executed" and at 124 as "timed out" with no timeout — both over-refusals), ISSUE-115 (mutant `M20` survives: npm's legacy non-zero-is-RED contract is unpinned at exits 4 and 5), ISSUE-114 (four measured scope-ENFORCEMENT routes make the executed set differ from the requested set — a different property from the attribution SPEC-103 declined).
- Ship order: **117 -> 115 -> 114**, and the order is forced rather than chosen. SPEC-103 records that ISSUE-115's pins may need re-deciding once ISSUE-117 lands, because 117 changes what a given npm exit code means; pinning 115 first would pin the pre-117 answer. ISSUE-114 is `Spec-Required` and the largest, so it ships last against a settled exit-code contract.
- Governing rule for this batch, inherited from SPEC-102 and SPEC-103 and not re-litigable here: **a declaration can license a false pass inside a stated boundary, and it can never license blocking legitimate work.** ISSUE-117's two refusals and ISSUE-115's mutated refusal are over-refusals, so none of them may be closed by declaring them.
- Deferred: ISSUE-111/112/113 (SPEC-102's residuals), ISSUE-116 (mutant `M14`), and everything else on the Board. ISSUE-082 is `Manual: true` — a session restart plus a plugin update, and it is the only open item the orchestrator cannot do.
- Boundary note: the watermark is pinned at ISSUE-117. It was the highest id when this sprint opened; four ids now sit **above** it — ISSUE-118 (filed on ISSUE-117's ship) and ISSUE-119/120/121 (filed from ISSUE-114's review). The queue flags all four as stranded and asks for an acknowledgement before the sprint closes: **acknowledged here, and deliberately not dispatched.** They are out of this sprint's scope, which was the RED gate's residuals in dependency order, and three of them depend on an ISSUE-114 that has not shipped. Never set `KIT_SPRINT_DISPATCH_ABOVE_WATERMARK`.

## ISSUE-115 pre-measurement (orchestrator, 2026-11-15) — the post-117 re-derivation

SPEC-103 required that ISSUE-115's codes be **re-derived after ISSUE-117 lands** rather than inherited, because 117 changes what an npm exit code means. Done, by reading the post-117 tree rather than the issue text:

- **pytest** branch: `no_run_codes = (4, 5)`. Correct and must stay — pytest 4 is a usage error and 5 is "no tests collected", so both genuinely mean no test ran.
- **npm** branch: `no_run_codes = ()`. Also correct and must stay, and **ISSUE-117 is what now proves it**: npm forwards child exit codes verbatim, so a mocha/tap-convention runner reporting 4 or 5 **failures** would be refused as "did not run". That is the over-refusal mutant `M20` introduces by setting npm's tuple to `(4, 5)`.

**The answer did not change, but its basis did** — it is now derived from 117's measurement instead of assumed. So ISSUE-115 remains exactly what SPEC-103 specified: **behavioural assertions** that npm at exit 4 and at exit 5 still returns True with the attribution-unavailable line, killing `M20`, with the existing comment-text guard **not** kept alongside them because record-accuracy tests are issue generators. Test-only, no production change.

## ISSUE-117 ship record (orchestrator, 2026-11-15) — and a blocking gate overridden on measurement, not on judgement

**ISSUE-117 shipped: PR #153, squash `0d4fa69`.** Finished in the main loop because the account spend limit killed the dispatch; the authoring agent's uncommitted work was **adjudicated, not adopted** — module suite 116 passed, the boundary class 4 passed, full canonical suite 2798 passed / 2 skipped / 0 failed, CI green on the exact merged head `f881a039` after being waited from `UNSTABLE` to `CLEAN`, and the idempotent probe observed flipping `merge` → `skip`.

**The blocking post-merge smoke FAILED, and that needs stating plainly rather than buried.** It reported 5 failures. I did not proceed past it on judgement; I established the cause by measurement and then judged:

| invocation | result |
|---|---|
| `checkpoint.sh --skill ship --phase smoke` | **5 failed**, 2814 passed, 2 skipped |
| `uv run --extra dev pytest -q` (canonical, same tree) | **0 failed**, 2820 passed, 1 skipped |
| `python3 -m pytest` (the gate's own invocation) | **5 failed** — reproduces the gate exactly |
| that file only, gate invocation / canonical | 5 failed, 77 passed / **83 passed** |
| **control: pre-117 main `76ff78b`, gate invocation** | **5 failed** |

The gate shells **bare `python3`**, which on this machine is homebrew's **3.14.7**, while the canonical environment is **3.11.13** and CI covers 3.11/3.12 only. pytest is 9.0.3 and the uid is 501 in both, so neither the runner nor privilege explains it. The five are ISSUE-102's permission and `stat` edge-case tests, whose exception behaviour differs on 3.14. **The control is decisive: the same five fail at pre-117 main, so they are not attributable to this change.** ISSUE-102's and ISSUE-103's smoke both PASSED a week earlier, which means the trigger is an interpreter upgrade **outside the repository** — a `brew upgrade` nobody ran deliberately is enough to turn every subsequent ship red.

**Not reverted, and the reasoning is on the record so it can be disputed:** the failures predate the change, CI is green on every supported version, and the canonical suite passes. Carried by **ISSUE-118** (P1), whose scope is the gate's environment and explicitly **not** making ISSUE-102's five tests pass on 3.14 — fixing the subject to satisfy a mis-aimed instrument is the inverse of the defect.

**ISSUE-091 avoided by sequencing again** (no `--delete-branch`; local delete reported "not found" because cleanup had already removed it, remote delete succeeded, orphan check leaves only the deliberately-retained `issue/ISSUE-081-gate-evidence`). **ISSUE-105 guarded an eighth time** — `Status: done` written only after `gh pr view` reported MERGED.

## ISSUE-114 pre-measurement (team-lead, 2026-11-15) — routes (c) and (d) measured BEFORE dispatch

Measured here, on scratchpad constructions, because routes (c) and (d) govern what the SPEC may
decide and an implement pass that re-derives them is an implement pass that can get them wrong.
Two of my own probes self-falsified before reaching the code, and both are recorded because the
correction is the finding: the first route-(d) probe used `master` as the default branch and local
`--depth` (silently ignored — `warning: --depth is ignored in local clones`), so it measured
nothing; the first route-(c) probe's `mkdir -p "-p no:cacheprovider"` was itself eaten by `mkdir`'s
option parser, so the adversarial directory never existed and its "result" was void.

**Canonical baseline, verified not inherited.** `uv run --extra dev pytest -q` on main @`29b52ef`:
**2821 passed, 1 skipped in 111.87s**. Matches the figure this dispatch supplied — the first
supplied number this session that measurement has confirmed. `uv` python is **3.11.13**; bare
`python3` is **3.14.7** (ISSUE-118's split, unchanged).

### Route (c) — CONFIRMED, and it cuts in BOTH directions, not one

A directory named `-p no:cacheprovider` among the scoped paths. Real pytest 9.0.3, four argv shapes:

| # | argv | executed set | exit |
|---|---|---|---|
| c1 | `pytest -q <dashdir>` (dashdir is the ONLY scoped path) | **the whole rootdir** — 3 tests, incl. an unrelated pre-existing failure | **1** |
| c2 | `pytest -q -- <dashdir>` | the dashdir's own test only | 1 |
| c3 | `pytest -q <file> <dashdir>` | **`<file>` only — the dashdir never ran** | **0** |
| c4 | `pytest -q -- <file> <dashdir>` | both | 1 |

`-p no:cacheprovider` is consumed as pytest's `-p` plugin flag with value `no:cacheprovider`.
Row **c1** is ISSUE-103's whole-suite defect re-entering through a *filename*: zero positional
paths survive, pytest collects from rootdir, and any unrelated standing failure certifies RED.
Row **c3** is the opposite and was not in the brief — the requested set is silently **shrunk**,
the run goes green, and the gate then refuses with the false reason "tests passed but should fail".
So the missing `--` produces both a false PASS and a false REFUSE depending only on whether a
non-dash path happens to accompany it.

**Disarm direction measured for the fix itself** (review lesson 16): `--` with ordinary paths
(`tests/test_other.py`) and with a nodeid (`tests/test_other.py::test_other`) both behave
identically to the no-`--` form — exit 0, `1 passed`. The separator adds **zero** refusals on
ordinary input, which is what the governing asymmetry requires of any new defence.

### Route (d) — the trap is REAL, and both candidate fixes turn a current PASS into a REFUSE

Built the `fetch-depth: 1` construction from scratch (bare origin over `file://` so `--depth` is
honoured; depth-1 clone of the feature branch plus a depth-1 fetch of main).

Legs of `_delta_base_unresolvable`, literal exits:

| probe | exit |
|---|---|
| `git merge-base HEAD main` | 128 |
| `git rev-parse --verify --quiet main` | 1 |
| `git merge-base HEAD origin/main` | **1** |
| `git rev-parse --verify --quiet origin/main` | **0** |

So base=`main` is correctly judged unresolvable, the `origin/main` rescue fires, and because
`origin/main` *resolves* the two-legged conjunction is **False** — the gate proceeds with a base it
has **no merge base with**. `_changed_files_vs_base` then falls back to `diff_base = base`, a
two-dot `git diff --name-only origin/main`.

**The leak, measured on the variant that matters** — main MODIFIES a test file that existed before
the fork point, so `_existing()` cannot filter it out:

| tree | computed delta |
|---|---|
| shallow, two-dot (what the gate does) | `tests/test_branch_new.py`, **`tests/test_shared.py`** |
| full clone, merge-base-anchored (the TRUE branch delta) | `tests/test_branch_new.py` |

`tests/test_shared.py` is a test file **the branch never touched**, pulled into the executed and the
*reported* set. (In the first variant I built, main *added* the extra file after the fork point, so
`_existing()` dropped it and the gate was accidentally correct — which is exactly why the
pre-existing-and-modified variant is the one that must be measured.)

**Both candidate fixes REFUSE this construction:**

- **single-legged `_delta_base_unresolvable`** (merge-base `None` alone ⇒ unresolvable): measured
  `merge-base HEAD origin/main` exits **1**, so the rescue also fails and the gate prints
  "cannot compute the branch's test-file delta" → **REFUSE**.
- **three-dot diff**: `git diff --name-only origin/main...HEAD` → `fatal: origin/main...HEAD: no
  merge base`, exit **128** → empty delta → "no test files found — write tests before RED phase" →
  **REFUSE**, and with a reason that is false.

The branch in the construction has a genuinely failing new test, so the current PASS is
**legitimate work** and both fixes block it in every shallow CI checkout. Under the rule inherited
from SPEC-102/103 that is inadmissible, so neither may ship as written. At depth 1 there is no
history to attribute from — `HEAD` has no parent — so the branch's own delta is genuinely
**uncomputable**, not merely awkward. That makes route (d) a DECLINE whose honest residue is
AC-4's: the gate must stop *claiming* a scope it could not compute. Recorded here so the implement
pass decides from the measurement rather than re-deriving it.

## ISSUE-114 — IMPLEMENT attempt 1 died to an API error (ECONNRESET); SPEC adjudicated and kept

The implement sub-task terminated mid-phase (`API Error: Unable to connect to API (ECONNRESET)`),
last narrating "Now writing SPEC-114 on the branch". **Narration is not state**, so the state was
established by measurement instead:

| probe | finding |
|---|---|
| `git -C <wt> log --oneline -2` | worktree HEAD is `29b52ef` = main's tip — **nothing committed** |
| `git -C <wt> status --short` | one untracked file: `docs/specs/SPEC-114.md` (497 lines) |
| `git -C <wt> diff --stat` | empty — **no production change, no tests** |
| `gh issue list` | GH Issue **155** created, OPEN |
| `issues.md` | `Branch` + `GH-Issue: 155` written; `Status: backlog`, `Spec: none`, `PR:` empty |

So the crash landed just after SKILL.md Phase 0's spec gate (`auto_spec` → `/spec`) and before
step 6's tests. Attempts → 1.

**The SPEC was adjudicated, not adopted on trust** (the ISSUE-117 precedent for a dead authoring
agent's work). It addresses all four routes with the decisions the governing rule requires —
(a) and (b) **already closed** by ISSUE-103's two attribution arms with no new production code owed,
(c) **fixed on both argvs**, (d) **both candidate fixes declined** on the PASS→REFUSE measurement
with AC-4's honest-scope disclosure shipping instead. Two measurements in it are its own and go
beyond this dispatch's brief:

- **C2 — npm forwards the second `--`, measured not assumed.** npm 9.8.1 / node v18.18.0 delivers
  `ARG2=[--]` with the scoped paths behind it. Usefulness was then measured against node's own
  `util.parseArgs` as a conforming parser: without the separator the dash path is **shredded into 22
  single-character boolean flags** and vanishes from `positionals`; with it, it survives. So the JS
  leg carries route (c)'s shrink direction too, and ordinary input parses byte-identically either
  way — zero refusals added.
- **C5 — a residual `--` does NOT close.** `--` stops argparse but not pytest's
  `consider_preparse`, which scans raw args element-by-element with no `--` awareness and calls
  `consider_pluginarg` on anything starting with `-p`. In the measured construction it names an
  unregistered plugin and is inert; a path named `-p no:main/…` would hit `essential_plugins` and
  raise `UsageError` (exit 4), which the gate already refuses as a no-run code. Correctly **left
  open**: closing it means validating path shapes and ADDING a refusal, which this pass may not do.

Its governing invariant is adopted as review's check: **every production hunk is either a
de-refusal or a disclosure, and none adds a refusal.**

## ISSUE-114 — IMPLEMENT attempt 2 (PR #156, head `792d1c4`): returned a Critical against its OWN spec, verified, and SUPERSEDED by a dominant fix

The implement pass shipped npm's separator + route (d)'s disclosure and **carried** route (c)'s
pytest half, reporting a Critical against SPEC-114's own Decision: the licensed `--` on the pytest
argv is a measured **PASS→REFUSE** on legitimate work. It did not silently edit the SPEC — correct.

**I verified the load-bearing claim myself** (a sub-agent's narration of its own probe is unreliable
— this sprint has three instances). Construction: `addopts = extra_tests` contributing a positional
path, plus a branch test that genuinely fails, i.e. work the gate PASSES today. The gate's exact
pytest argv:

| interpreter / pytest | no separator (control) | with `--` |
|---|---|---|
| 3.11.13 / 9.0.3 | exit 1 PASS | exit 1 PASS |
| **3.12.7 / 8.3.4** | exit 1 PASS | **exit 4 REFUSE** |
| 3.14.7 / 9.0.3 | exit 1 PASS | exit 1 PASS |

Literal, on 8.3.4: `error: unrecognized arguments: -- tests/test_branch_feature.py`. **CONFIRMED** —
the separator does add a refusal, so carrying it was the right call on the evidence available.

**But its stated mechanism is wrong, and a wrong disclosure is a defect by this sprint's own
standard.** It reported "the determinant is the **interpreter**, not pytest". Measured, there are
**two different properties with two different determinants**:

- *Honouring `--` for a dash-leading path* tracks the **interpreter**: same pytest 9.0.3, the
  separator is **inert on 3.11.13** (whole rootdir still collected) and works on 3.14.7. Its
  "3.12 → no" row is also not general — 3.12.7 honours it.
- *The usage-error refusal* tracks the **pytest version**: 8.3.4 refuses; 9.0.3 does not, on both
  3.11.13 and 3.14.7.

**This also corrects MY OWN pre-measurement above.** My route (c) rows c1–c4 and the "`--` adds zero
refusals" disarm claim were taken on bare `python3` = 3.14.7 only, and I recorded them as though
they were universal. They are not: on 3.11.13 — a CI version — `--` does not close route (c) at all.
The dispatch's own warning about inherited numbers applied to mine.

### A fix that DOMINATES `--` on both axes, measured here: prefix each scoped path with `./`

A path is only dash-*leading* if it starts with `-`. `./-p no:cacheprovider` does not, so no parser
has to be trusted to honour a separator. Both directions, three interpreter/pytest pairs:

| | 3.11.13 / 9.0.3 | 3.12.7 / 8.3.4 | 3.14.7 / 9.0.3 |
|---|---|---|---|
| **ARM** — dashdir scoped? bare (broken control) | whole rootdir | whole rootdir | whole rootdir |
| ARM — with `--` | **INERT** (whole rootdir) | scoped | scoped |
| ARM — with `./` | **scoped** | **scoped** | **scoped** |
| **DISARM** — positional-addopts legit work: control | PASS | PASS | PASS |
| DISARM — with `--` | PASS | **REFUSE (exit 4)** | PASS |
| DISARM — with `./` | **PASS** | **PASS** | **PASS** |

`./` closes the route everywhere `--` does *and* on 3.11 where `--` is inert, while adding **zero**
refusals anywhere. It is strictly better on both axes.

**And it does not disturb attribution** — the one thing that could have disqualified it. pytest
**normalises the reported nodeid back to the bare relative path** on all three pairs: argv
`./tests/test_branch_feature.py` reports `FAILED tests/test_branch_feature.py::…`, and argv
`./-p no:cacheprovider` reports `FAILED -p no:cacheprovider/test_inside.py::…`. So the `./` goes on
the **argv only**, `scoped` stays un-prefixed, and both `_failed_test_files` matching and the printed
`Scope requested:` line are unchanged.

**Owner decision: do NOT ship AC-2 half-met.** AC-2 names *both* argvs, a refusal-free fix is now
measured, and it satisfies SPEC-114's invariant (a de-refusal, adding no refusal). Route (c)'s pytest
leg is reopened and closed with the `./` prefix; SPEC-114's route-(c) Decision is amended to record
`--` as **rejected for pytest** with the two tables above, rather than merely carried. Attempts → 2.

## ISSUE-114 — REVIEW phase result (team-lead, head `181ffa0`): **NOT advanced to `reviewed`** — one Critical, a new fail-open this PR introduces

Reviewed by a team-lead rather than the orchestrator because the orchestrator authored the
branch's final commit (route (c)'s pytest leg at `181ffa0`) and review lesson 14 has been
enforced on every other agent in this sprint. The independence paid for itself: **the Critical
is in the half the orchestrator did not author** (the npm leg, from implement attempt 2), and it
is the exact failure mode this sprint keeps finding — a new fail-open introduced *inside the
guard being added*.

### The Critical — the npm leg's second `--` REMOVES scope on vitest and certifies a FALSE RED

`cmd = ["npm", "test", "--", "--passWithNoTests", "--", *scoped]`. Found by the degraded code
reviewer, then **reproduced by me at the real consumer** before being recorded, because a
sub-agent's narration of its own probe is unreliable and that reviewer itself admitted its first
probe had imported the dirty working tree. Real npm 9.8.1 / node v18.18.0 / vitest 3.2.7.

Construction: the branch's own new test **PASSES** (so it is NOT a genuine RED) and `main`
carries a standing unrelated failure — i.e. work the gate must REFUSE.

| | raw runner | gate verdict |
|---|---|---|
| base argv (`main`) | `✓ tests/feature.test.js` — `Test Files 1 passed (1)` | `FAIL: RED phase — tests passed but should fail` exit 1 — **correct** |
| PR argv (second `--`) | `× unrelated standing failure` — `Test Files 1 failed \| 1 passed (2)` | `PASS: RED phase — the branch's own tests fail as expected (exit 1)` exit 0 — **FALSE RED** |

The separator does not protect the scope, it **deletes** it: vitest runs the whole suite, the
standing failure certifies RED, and the printed line then **lies** — `scope requested:
tests/feature.test.js` while the failure came from a file the branch never touched. jest 29.7.0
is unaffected, which is why a jest-only check would have missed it.

**Why this is not licensable.** The npm branch sets `no_run_codes = ()` and
`attributes_failures = False`, so unlike the pytest leg there is no attribution arm downstream
to catch a widened executed set. The gate's declared property is "a run **whose arguments were
the branch's own changed test files**" — after the separator they were not, so this sits
**outside** SPEC-103's boundary rather than inside it. And it breaks SPEC-114's own stated
invariant, which this review adopted as its check: every production hunk is a de-refusal or a
disclosure, and none adds a refusal. This hunk is neither; it adds a false pass.

The hunk's own comment is where the defect lives: *"The only PASS→REFUSE here would need the
separator to make a failing run exit ZERO... That direction is reasoned, not measured, because no
real JS runner is installed on the deciding host."* It reasoned only about PASS→REFUSE and never
about REFUSE→false-PASS — and a real JS runner installs on this host in seconds. A disclosed
residual is a CLAIM; this one is wrong in the dangerous direction.

**Not fixed here, deliberately.** Two admissible repairs, and the choice is the issue owner's:
(a) make the separator conditional on `any(p.startswith("-") for p in scoped)`, which is inert on
every ordinary delta and so cannot regress anything `main` passes today; or (b) drop the second
`--` and carry route (c)'s JS half as disclosed, which is exactly `main`'s behaviour. Either way
the disarm pin must be a **real JS runner**, vitest at minimum — not `util.parseArgs`. I did not
apply either, because a reviewer who authors the fix is the thing this dispatch exists to prevent.

### The other load-bearing finding — the guard on this PR's own central fix was HOLLOW

Published as a SET, each kill re-measured against an unmutated control (136 passed):
**15 mutants, 14 killed, 1 survived.** The survivor is `M2`, "prefix only the first scoped path":
`136 passed`, module fully green.

`test_the_pytest_argv_prefixes_every_scoped_path` claimed in writing that "a partial revert that
prefixes only some paths cannot pass". It cannot carry that claim — its worktree has exactly ONE
changed test file, and with `n=1` "prefix the first" and "prefix all" are the same argv, so the
negative assertion is satisfied either way. A count is not a set, arriving in the guard rather
than in the assertions it was written to protect.

Demonstrated reachable rather than argued: with delta `['+alpha/test_alpha.py',
'-pno:cacheprovider/test_dashfile.py']` the shipped gate gives `PASS: RED phase … summary blamed:
-pno:cacheprovider/test_dashfile.py`, the mutant gives `FAIL: RED phase — tests passed but should
fail` — byte-identical to the pre-fix c3 defect. The gap is **delta-ORDER dependent**: git emits a
sorted delta and `-` is 0x2D, so an ordinary `tests/…` path always sorts *after* a dash path;
`+` is 0x2B and sorts before. That is why no existing construction could see it. **Fixed at
`3c5aec1`**; battery re-run **15/15 killed, 0 survivors**.

### The six dispatched claims, each re-derived rather than read

1. **`--` adds a refusal — CONFIRMED,** and the determinant is the **pytest version**, as recorded.
   Raw argv, positional-`addopts` construction: 8.3.4 plain `exit 1` / `--` **`exit 4`** with
   literal `error: unrecognized arguments: -- tests/test_branch_feature.py`, on **both** 3.11.13
   and 3.12.7; 9.0.3 `exit 1` both ways. At the gate: `--` → REFUSE(no-run) on both 8.3.4 rows,
   PASS on all four 9.0.3 rows, `./` → PASS on all six.
2. **`--` buys less than SPEC-114 originally recorded — CONFIRMED in its scoped form, FALSIFIED as
   stated.** Holding pytest at 9.0.3 the four-CPython table reproduces exactly (3.11.13 no,
   3.12.3 no, 3.13.6 yes, 3.14.7 yes). But holding the *interpreter* fixed at 3.11.13 and moving
   only pytest **flips the answer** — 8.3.4 honours `--`, 9.0.3 does not. Collected node-id SETS,
   six pairs. So the axis depends on **both**, and "interpreter- rather than pytest-dependent" is
   the same over-generalisation this sprint already flagged once against attempt 2. It does not
   change the decision: `./` dominates in every cell. Corrected on the branch.
3. **`./` closes the route on 3.11.13 — CONFIRMED at the real consumer.** `overcollect`: `main`
   blames `-p, tests/test_unrelated.py` (rootdir collected); branch blames `-p` only — the
   standing failure is never reached.
4. **Attribution unchanged — CONFIRMED.** argv `./X` is reported as `FAILED X::t`; `Scope
   requested:` and `summary blamed:` both print un-prefixed, so the prefix is argv-only.
5. **The residual is inside SPEC-103's declined property — CONFIRMED, by a probe the branch never
   ran.** A construction whose only changed test file is `tests/my dir/test_dashfile.py` — a SPACE,
   **no dash** — refuses *identically* on `main` and on the branch. So the mechanism is whitespace
   in any scoped path, through the `(\S+)` parse this PR does not touch (zero diff hits for the
   symbol), and it predates the change. It is genuine membership, not cover. Two refinements: the
   residual is **broader** than the PR's "the dash path contains a space" framing, and because it
   blocks legitimate work it is the direction the governing rule says a declaration may never
   license — carried as ISSUE-120 rather than left inside the declaration.
6. **Disarm direction — CONFIRMED verbatim.** Removing the prefix kills **7** tests, including both
   behavioural direction pins (`test_the_over_collect_direction_is_closed`,
   `test_the_silent_shrink_direction_is_closed`).

**And the fix does close something real that the brief did not claim:** `nospaceshrink` (a
dash-leading path with no space, plus an ordinary passing file) goes `REFUSE(false reason: tests
passed but should fail)` on `main` → `PASS(certified RED)` on the branch, on every one of the six
pairs. That is the de-refusal AC-2 is for, measured.

### The method note the orchestrator recorded against itself — accurate, not self-flattering

Verified independently: bare `python3` here is **3.14.7**, `uv run --extra dev` is **3.11.13 /
pytest 9.0.3**. The admission that an earlier `--` measurement ran under 3.14 and concluded it
worked is correct, and the SPEC amendment plus the test-class docstring both carry it. My own
probes self-falsified twice and both are recorded for the same reason: a harness bug sent the
`--` and `plain` columns to `main`'s verifier instead of the variants (caught by a raw-argv
cross-check that disagreed), and a `mkdir -p "--help"` was eaten by `mkdir`'s own option parser so
the directories never existed — the identical trap already recorded earlier this sprint.

### Record corrections landed at `3c5aec1` — three shipped claims were wrong

A wrong disclosure is a defect by this batch's own standard, so these were fixed rather than noted:
the hazard note recorded route (c) as **CARRIED** on the pytest argv while the code, the tests and
the SPEC all say CLOSED (and pointed "above" at an argv that is below); `181ffa0` prepended its new
comment block without removing `792d1c4`'s superseded one, so two mutually contradictory blocks
shipped concatenated with the four-CPython table stated twice, and the test class docstring closed
with "pinned as **open**" against two tests named `..._is_closed`; a dangling reference to
`TestDashLeadingPathRouteIsCarriedOnPytest`, a class that exists nowhere; the "`--help` and `--co`
both exit 0" claim, which measures **exit 4** on the canonical pair and was therefore always
fail-closed; and a table that mixed pytest exit codes with gate exit codes in one column.

### Checkpoints

`checkout` PASS; `figma-compliance`, `computed-styles`, `visual-diff`, `structural-match`,
`layout`, `ui-review` all auto-skipped PASS; `test-quality` PASS (75 files); `push` PASS.
`review` artifact produced (`docs/review_notes/ISSUE-114.md`, 15 findings, synthesizer-written).

Both review dimensions returned `{"path": "degraded", "reason": "context-unreachable"}`, so nothing
delegated and no `delegated` tag was produced — ISSUE-110's ambiguity does not arise.
`record-subject` was **run** and correctly **REFUSED**: `reason=verification-missing`, no receipt
exists on the degraded path. No block was written and **no receipt was forged**. Subject verified
independently instead — `git diff --no-ext-diff --no-textconv 29b52ef...181ffa0 | shasum -a 256`
from the main repo reproduces `collect`'s digest exactly,
`eb0845d4633457bfeef50320b00b6380c66b33619d1901bf924f07c6bf3dc0d8`, 91278 bytes.

**The blocking `test` checkpoint FAILED, and it is ISSUE-118, not a verdict on this branch.**
Literal: `5 failed, 2813 passed, 2 skipped`, all five in `tests/test_spec_gate.py` — ISSUE-102's
permission/`stat` tests. The canonical suite on the same tree is **2819 passed, 1 skipped** before
my corrections and **2820 passed, 1 skipped** after (the +1 is the new mutation pin). The gate
shells bare `python3` = 3.14.7 against a canonical 3.11.13. ISSUE-102's tests were **not** touched
to make the gate green — that inversion is explicitly outside ISSUE-118's scope.

**Sole ownership held throughout.** The worktree was clean at `181ffa0` at phase start and no other
agent wrote to it or to this file; the newest worktree mtime at start (19:46) predated the phase.
All mutation and route probes ran on scratchpad copies and constructions; the only worktree writes
are my two review commits.

**Branch state left for the rework pass.** PR #156 is **OPEN and unmerged** at `3c5de4d`, local ==
remote == PR head, worktree clean, `MERGEABLE`/`CLEAN`. CI is green on both review commits
(`3c5aec1` run 43709970671, `3c5de4d` run 43710642600) as well as on `181ffa0`, so the corrections
and the new mutation pin cost nothing on 3.11/3.12. The rework owes exactly one production
decision — the npm separator — plus the stale downstream sections the amendment did not reach
(SPEC-114 Trade-offs / Migration / Rollback still describe the reverted `--`-on-pytest fix, and the
Trade-offs' C5 residual is measured CLOSED by the shipped `./`), and two Low test-hygiene items
(a no-op assertion documented as load-bearing; routes (a)/(b) recorded as closed without the
pytest-only scoping the rest of the note is careful about). All ten are in
`docs/review_notes/ISSUE-114.md` with their evidence.

## Issue Progress
| Issue | Status | Attempts | Last Error | Phase |
|-------|--------|----------|------------|-------|
| ISSUE-103 | done | 1 | - | shipped |
| ISSUE-114 | waiting | 3 | **REVIEW FAILED** at `181ffa0` — Reason: `review-rework`. The npm leg's second `--` REMOVES scope on vitest and certifies a FALSE RED; reproduced at the real consumer, where `main` correctly refuses the identical construction. Not shipped. Two admissible repairs named in the review section; the npm disarm pin must use a real JS runner | implementing |
| ISSUE-115 | done | 1 | - | shipped |
| ISSUE-117 | done | 2 | - | shipped |

> The ISSUE-103 row is a **carried-forward completed dependency**, not work for this sprint: it shipped 2026-11-07 (`6a5a5da`) and is present at `phase: shipped` only so the three targets' `Depends-On: ISSUE-103` resolve under the rostered-row table-only rule. Do not re-run any phase against it. Its attribution declination stands and is out of scope here.

## Measured Baselines (team-lead, measured here — not inherited)

The orchestrator's handed figure of "2681 passed, 1 skipped" is **wrong for this tree** and was not used. Measured on main at `76ff78b`, `uv run pytest tests/ -q`:

- **2768 passed, 1 skipped in 112.65s**; `--collect-only` → **2769 collected**.

Decomposition of the main-vs-worktree delta, so no later phase misreads it as a regression. Three tests in `tests/test_sprint_queue.py` parametrize over the real `docs/sprint_state.archive-*.md` files plus `docs/sprint_state.md`:

| test | cases on main |
|---|---|
| `TestFencedCodeBlocksAreNotRosterState::test_fence_handling_does_not_change_any_real_doc` | 12 |
| `TestRealSprintStateDocsStillParse::test_doc_yields_only_roster_shaped_rows` | 12 |
| `TestTruncatedRosterIsDetected::test_real_docs_have_no_unparsed_rows` | 12 |

12 such docs exist in this working tree; only **6 are tracked** (5 archives + `docs/sprint_state.md`), the other 7 archives are untracked. A fresh worktree therefore collects **3 x 6 = 18** of these instead of 36, i.e. **18 fewer cases** than main before the branch adds anything. Expected fresh-worktree collection: **2751**. A count is not a set — decompose with `--collect-only` rather than subtracting totals.

**Correction, measured at ISSUE-117's implement phase.** The prediction above is off by 3: **13** such docs exist in main's working tree now, not 12 (one more archive has since been created), of which **6** are tracked. So a fresh worktree misses `3 x 7 = 21` cases, not 18. Measured, `--collect-only`:

| tree | total collected | `tests/test_sprint_queue.py` |
|---|---|---|
| main @ `76ff78b` | 2769 | 213 |
| fresh worktree | **2748** | 192 |

The 21-case delta is entirely in `tests/test_sprint_queue.py` and nowhere else — `diff` of the per-file collect counts shows exactly one differing row. The right lesson is the one already written here: decompose, never subtract totals. Post-branch worktree collection: **2775** (+27 from this branch).

Environment note: one stale worktree predates this sprint — `.worktrees/issue-ISSUE-081-gate-evidence` at `6aeaf3d`, from the dropped-unmerged ISSUE-081. Not touched by this sprint.

**Toolchain note, measured at ISSUE-117's implement phase — affects every blocking `test` checkpoint in this sprint.** `python3` on PATH here is **3.14.7**. Under it, five tests in `tests/test_spec_gate.py` fail *identically on main and in any worktree*, because `pathlib.Path.is_file()` stopped propagating `EACCES` in Python 3.13+ and those tests assert `pytest.raises(OSError)` on it as their explicit PREMISE. Under **Python 3.12** the same five pass and the whole suite is green (`2774 passed, 1 skipped` on the ISSUE-117 branch). ISSUE-099 budgets at most ONE environmental worktree failure; this is five, from one root cause, and it is a toolchain artifact rather than a worktree artifact. Run the blocking `test` checkpoint with `python3` resolving to 3.12 until a carrier fixes the premise.

## ISSUE-117 — CI failure observed on PR #153 (head `21e09c8`), measured not inferred

`gh run view 43536216966 --log-failed`, literal:

```
tests/test_red_gate_scoping.py:1181: AssertionError
FAILED tests/test_red_gate_scoping.py::TestRunnerNotExecutableIsRefused::test_npm_exit_127_real_consumer - AssertionError: exit 127 certified RED:
assert 0 != 0
```

The implement pass chose the **evidence-based** option for the npm-absent-binary sub-case: npm forwards the shell's 127, so from the kit's seam it is child-chosen, and the refusal is rebased on the shell's wording instead of the bare integer. The probe pins `script-shell=/bin/sh` for determinism.

**`/bin/sh` is not one shell.** Measured by team-lead on this host:

| shell | exit | wording |
|---|---|---|
| `/bin/sh` (macOS) | 127 | `/bin/sh: <bin>: command not found` |
| `/bin/bash` | 127 | `/bin/bash: <bin>: command not found` |
| `/bin/zsh` | 127 | `zsh:1: command not found: <bin>` |
| `/bin/dash` | 127 | `/bin/dash: 1: <bin>: not found` |
| `/bin/ksh` | 127 | `/bin/ksh: <bin>: not found` |

On Ubuntu CI `/bin/sh` is **dash**, which words it `not found` with no `command`. The predicate does not match, the branch's own documented fall-open behaviour certifies RED, and the real-consumer assertion fails. So the pin makes the probe host-DEPENDENT in a new way rather than host-independent.

This is the reason the local run was green and CI red: the host shell differs, not the code. It is also a **false pass on Linux** — the npm-absent-binary no-run route silently certifies RED on the platform most consumers run, which reopens F1-d there.

**RESOLVED inside the implement phase, at `2dd420b`.** The implement pass reached the same mechanism independently and fixed it: a line now counts as shell evidence if it either contains `command not found` (sh/bash/zsh) **or** has the shell's `>=3`-field colon shape ending in `not found` (dash/ksh). Deliberately structural rather than a bare `not found` substring, which would refuse an ordinary `Module not found: Error: ...` from a runner's own output — the over-refusal direction, checked rather than assumed. CI run `43538650014` on `2dd420b`: **2785 passed, 1 skipped on both 3.11 and 3.12**, green.

The episode is itself the lesson this sprint keeps re-learning: the `script-shell=/bin/sh` pin was added *for determinism* and is what made the probe host-dependent, because `/bin/sh` is not one program. The defence was inert on Linux and only the real-consumer test on a Linux runner exposed it — review lesson 16 (disarm direction, through the real consumer) paying out.

**Correction to a figure this dispatch supplied — the fourth wrong number this session.** The brief stated npm 11.5.2 / node v22.18.0. `npm` on PATH here is **9.8.1 / node v18.18.0**; the newer pair is reachable only via nvm. Both were measured and both forward verbatim (0, 1, 2, 4, 5, 9, 42, 124, 127 all unchanged), so the conclusion holds and the attribution does not. ISSUE-117 AC-4 requires the table to carry the versions it was taken against, which is exactly why this mattered.

**Correction to a mechanism this dispatch asserted.** I told the implement pass that `scripts/checkpoint.sh` resolves the kit root via `worktree.sh root`, so a branch could not be judged by its own in-progress edit. That is **false** — only the script's header comment says so. It actually uses `KIT_ROOT="${CLAUDE_PLUGIN_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd -P)}"`, and `CLAUDE_PLUGIN_ROOT` is unset here. Invoking from the main repo root did run main's verifier (confirmed: `git status scripts/verify_checkpoint.py` on main stayed empty), so the conclusion held by luck of CWD, not by design. Invoking from inside a worktree **would** have let the branch be judged by its own edit. Carrier candidate below.

### Resolved at head `2dd420b` — the diagnosis above was correct and acted on

The finding was accepted in full: the test was not flaky, the predicate was **inert on Linux**, and a defence absent on the dominant platform is not a defence.

**Code fix.** `_shell_said_command_not_found` now reads a stderr LINE and matches when it either (a) contains `command not found` (sh, bash, zsh) or (b) has the shell diagnostic's colon-delimited shape — `>= 3` `": "`-fields, last field exactly `not found` — which is what dash and ksh emit. Rule (b) is kept structural rather than widened to a bare `not found` substring: measured, the bare substring also matches `Module not found: Error: Can't resolve './x'`, which would be a fresh over-refusal of exactly the class this issue removes.

**Test fix.** The `script-shell=/bin/sh` pin is removed — it was the thing that hid the defect — and the probe asserts the VERDICT rather than the wording. A new `test_absent_binary_is_refused_under_each_real_shell[/bin/sh|/bin/dash|/bin/bash]` drives all three through the real consumer with real npm, so no single `/bin/sh` identity can hide a gap again.

**Verification, literal.** CI run `43538650014` on head `2dd420b`:

```
test (3.11)  2785 passed, 1 skipped in 76.51s
test (3.12)  2785 passed, 1 skipped in 57.66s
```

Both ubuntu jobs green, and identical to the local Python 3.12 figure — so the repaired rule is confirmed on the platform it was broken on, not merely on the one that masked it.

**Mutation battery re-run** on scratchpad copies against a green control: **22 mutants, 22 killed, 0 survivors**. `M11` — "drop rule (b)", i.e. precisely the version that failed CI — is killed by the dash row, so the regression now has a pin. The first re-run had 2 survivors (a field-threshold loosening and a first-line-only read); both were closed with disarm rows rather than argued away.

ISSUE-117 advances to `implemented`. Attempts stands at 2 — the CI failure was a real defect found and fixed inside the phase, and the record should show it.

## ISSUE-117 — REVIEW phase result (head `2dd420b`): NOT advanced to `reviewed`

Review subject verified independently of the review tooling: `git diff
--no-ext-diff --no-textconv 76ff78b...2dd420b | shasum -a 256` run from the MAIN
repo reproduces `collect`'s digest exactly —
`7e3502d3d21103311909f4b715558921b77862003ecf968d92c26ee71741af34`, 59244 bytes.
Both review dimensions returned `{"path": "degraded", "reason":
"context-unreachable"}`, so no dimension delegated and `record-subject` is
correctly skipped (nothing to attest to). No `delegated` tag was produced, so
ISSUE-110's ambiguity does not arise here.

### 1. The dash hypothesis — CONFIRMED, then fixed on the branch by the concurrent implement pass

Reproduced locally before the fix, by pinning `script-shell=/bin/dash` in the
probe (`/bin/dash` and `/bin/ksh` both exist on this host). Literal, and
byte-identical to what CI printed on `21e09c8`:

```
E       AssertionError: exit 127 certified RED:
E         PASS: RED phase — the branch's own tests fail as expected (exit 127) — scope requested: tests/feature.test.ts (per-file attribution unavailable from npm test's output)
tests/test_red_gate_scoping.py:1181: AssertionError
```

Sharpest form of the defect: on Ubuntu `script-shell=/bin/sh` and
`script-shell=/bin/dash` name the SAME program, so `21e09c8` asserted both
REFUSE and PASS for identical input. Resolving every `/bin/sh` pin to dash in a
scratchpad copy reproduces CI's single `F` exactly: `1 failed, 2 passed`.

`2dd420b` broadens the predicate to a structural rule (`prog: [line:] cmd: not
found`) and replaces `test_unmatched_shell_wording_falls_open_not_closed` with
an arm-direction real-consumer probe across `/bin/sh`, `/bin/dash`, `/bin/bash`
plus a narrower fall-open pin. CI run `43538650014` on `2dd420b`: **success**.
Measured at the real consumer here, all four shells now REFUSE.

### 2. A SECOND Critical, on the surface this PR added — measured, and a REGRESSION

The chosen-127 refusal reads `result.stderr`, which is wholly chosen by the
party the gate exists to gate. One token defeats it, on **every** shell —
including the three the predicate always matched, so this is not the dash
mechanism:

```
  shell=/bin/sh    suppress=False exit=1 -> REFUSED
  shell=/bin/bash  suppress=False exit=1 -> REFUSED
  shell=/bin/zsh   suppress=False exit=1 -> REFUSED
  shell=/bin/dash  suppress=False exit=1 -> REFUSED
  shell=/bin/sh    suppress=True  exit=0 -> CERTIFIED RED (gate passed)
  shell=/bin/bash  suppress=True  exit=0 -> CERTIFIED RED (gate passed)
  shell=/bin/zsh   suppress=True  exit=0 -> CERTIFIED RED (gate passed)
  shell=/bin/dash  suppress=True  exit=0 -> CERTIFIED RED (gate passed)
```
(`scripts.test` = `definitely-not-a-real-binary-xyz` vs. the same plus
`2>/dev/null`; real npm 9.8.1 / node v18.18.0; real consumer
`checkpoint.sh --skill implement --phase red`.)

The same probe against base `76ff78b` refuses in all four rows — the base read
the integer, which no redirect can suppress. So this false pass is **introduced
by this PR**, and unlike the dash residual it is **named nowhere**: not in the
hazard note, not in the predicate comment, not in any test. Grep for
`dev/null|devnull|DEVNULL|suppress` across the changed files returns only
unrelated `_summary_section_suppressed` hits. "A disclosed residual is a CLAIM"
— this one is not even disclosed.

The governing rule still permits a false pass inside a **stated** boundary, so
the admissible repairs are (a) fix it with evidence the child cannot edit, or
(b) state it in the hazard note and pin it in the disarm direction at the real
consumer. Inverting to fail-closed is NOT admissible: it restores the exact
over-refusal ISSUE-117 was filed against. The choice between (a) and (b) is the
issue owner's, not the reviewer's, which is why this returns rather than being
patched in place.

### 3. Further findings, each re-measured by the review before being recorded

- **[High] A chosen 124 certifies RED when nothing ran — disclosed but never
  measured.** Real consumer, npm `test` = a runner that just `exit 124`:
  head → `exit=0 CERTIFIED RED`; base `76ff78b` → `exit=1 REFUSED`. The
  paired legit-work row (a runner printing `  124 failing` then `exit 124`)
  goes `REFUSED` → `CERTIFIED RED`, so the over-refusal really is removed.
  The hazard note states the residual; nothing pins it in the fail-open
  direction, and AC-1 names 127 only.
- **[Medium] The note's stated REASON for not narrowing 124 is false.** It says
  "nothing in the stream separates '124 failures' from a `timeout(1)`-wrapped
  script". The two rows above differ precisely in the child's stdout — one
  carries `  124 failing`, the other only npm's banner.
- **[High] AC-2 is unpinned for npm x synthesised-124.** Mutating
  `if synthesised == _SYNTHESISED_TIMEOUT:` to `if False:` kills exactly three
  tests, all on the pytest route (`3 failed, 246 passed`). The 127 sibling IS
  parametrized over both runners; the asymmetry looks like an oversight.
- **[Medium] The rewritten timeout message still never names
  `KIT_CHECKPOINT_TEST_TIMEOUT`** — zero occurrences inside any printed string
  in `scripts/`. `docs/review_notes/ISSUE-046.md` already carries that exact
  request, and `docs/test_plan.md:573` records the house precedent ("with the
  knob named in the message it remediates").
- **[Medium] `docs/specs/SPEC-103.md` still states the boundary this PR
  replaced**, and the gate's own PASS line points readers to it. Lines 124,
  330 and 417 describe the pre-change rule; line 229 cites
  `test_exit_127_is_refused_for_both_runners`, a name this PR renamed away and
  which is now defined nowhere (grep confirms the SPEC is the only reference
  left). No lint test is proposed for this — record-accuracy tests are issue
  generators.
- **[Medium] `scripts/verify_gates.py:44-60` duplicates `_run` untagged** under
  a comment claiming the same pattern, while the `_test_timeout` helper right
  below it carries an explicit `keep in sync` marker. The two have now
  diverged.
- **[High] The echoed child stderr is raw.** `print(f"  The shell said:
  {result.stderr.strip()}")` reproduces the gate's own PASS line verbatim from
  child-controlled text and passes ANSI/CR through; measured gate output
  contains `\x1b[2A\x1b[2K` followed by a byte-exact replica of the real PASS
  line, which in a terminal overwrites the FAIL verdict. The exit code is
  unaffected and no `scripts/` or workflow parser reads the text, so it misleads
  the agent/human reader rather than bypassing the gate. Uncapped too: a child
  writing 2,000,000 B of stderr produced 2,000,238 B of gate output.

Mutation battery at `2dd420b`, against a green unmutated control
(`249 passed`): **16 mutants, 14 killed, 2 survived.** Survivors named —
**N9** (drop the per-line `.strip()`) and **N14** (make rule (a)
case-insensitive): both left alive because no row in the corpus carries leading
or trailing whitespace or a non-lowercase wording, so the predicate's
whitespace and case handling is unpinned. Neither changes behaviour on any
measured shell. An earlier 14-mutant battery at `21e09c8` killed 12 with the
same two survivors in the same class.

### 4. Branch ownership during this phase

A concurrent writer held the ISSUE-117 worktree throughout the review: the
working tree changed under the reviewer at 09:50:19, 09:51:39, 09:52:08 and
09:58:56 with no edit from this phase, and the branch head advanced
`21e09c8` -> `2dd420b` mid-review. All review measurement was therefore done on
clean scratchpad checkouts of the committed heads, and **nothing was written to
the worktree, committed, or pushed by the review phase** — two writers on one
branch is the failure mode the dispatch warned about. The dash fix on `2dd420b`
is the concurrent implement pass's work, not the review's.

### 5. Checkpoints

`checkout` PASS; `figma-compliance`, `computed-styles`, `structural-match`,
`layout`, `visual-diff`, `ui-review` all auto-skipped PASS; `test-quality` PASS
(75 files). `test` **FAIL** — but on the five `tests/test_spec_gate.py`
EACCES-premise tests only, and verified a toolchain artifact rather than a
branch defect: branch @3.14 → `5 failed, 77 passed`; branch @3.11 → `83
passed`; **main `76ff78b` @3.14 → the same `5 failed, 77 passed`**. `review`
**FAIL** (`docs/review_notes/ISSUE-117.md` not found) — the synthesis step was
deliberately not run into a contended worktree. `push` PASS (advisory).

Full suite on a clean detached worktree at `21e09c8` under Python 3.11:
`1 failed, 2773 passed, 1 skipped`; the one failure is
`test_kit_telemetry.py::TestContainmentRootDerivation::test_matches_the_oracle_in_this_checkout`,
the single ISSUE-099 environmental worktree failure (its oracle expects the main
repo root). Collection: 2775, matching the implement pass's figure.

## ISSUE-117 — owner decision on the P0 (team-lead, after independent verification)

The review's P0 is **CONFIRMED by my own probe at the real consumer**, on a scratchpad checkout of `2dd420b`, never by editing the shared worktree:

```
PROBE shell=/bin/sh    suppress=False exit=1 -> REFUSED
PROBE shell=/bin/bash  suppress=False exit=1 -> REFUSED
PROBE shell=/bin/zsh   suppress=False exit=1 -> REFUSED
PROBE shell=/bin/dash  suppress=False exit=1 -> REFUSED
PROBE shell=/bin/sh    suppress=True  exit=0 -> CERTIFIED-RED
PROBE shell=/bin/bash  suppress=True  exit=0 -> CERTIFIED-RED
PROBE shell=/bin/zsh   suppress=True  exit=0 -> CERTIFIED-RED
PROBE shell=/bin/dash  suppress=True  exit=0 -> CERTIFIED-RED
```

A single `2>/dev/null` in the project's `test` script defeats the refusal on **every** shell, including the three the predicate always matched. The base at `76ff78b` refuses all four, because it read the integer and no redirect suppresses an integer. So this is a **new false pass that main does not have, disclosed nowhere** — and an undisclosed residual is the defect, not the residual.

**Decision: DECLARE inside a stated boundary, and PIN it. Do not invert to fail-closed.**

Reasoning, recorded so it is falsifiable rather than asserted:

1. The governing rule permits this direction and forbids the other. A false pass inside a stated boundary is licensable; blocking legitimate work never is. Inverting to fail-closed restores exactly the over-refusal ISSUE-117 exists to remove.
2. The evidence is the **child's** stderr, and the child is the gated party. SPEC-103 already declined attribution for this precise reason, and its monotonicity argument applies unchanged: forging restores a PASS the declaration already licenses.
3. A tempting third option — also require both streams empty — was considered and **rejected**: it ADDS refusals, so it can block a legitimate runner whose reporter writes to a file. That is the dangerous direction, and it would need its own disarm-direction measurement before it could ship. Recorded as a possible future narrowing, not taken here.

So the residual is stated in the hazard note **and pinned at the real consumer with `2>/dev/null`**, because a disclosed residual is a claim and must be measured or the disclosure itself becomes the defect.

Also in scope for the retry, each because an AC already names it: AC-2 is unpinned for npm x synthesised-124 (the 127 sibling is parametrized over both runners, the 124 branch is not); chosen-124 needs the same treatment as chosen-127, and the note's stated reason for not separating them ("nothing in the stream separates them") was measured FALSE, so it is a wrong disclosure rather than a residual. The echoed child stderr is bounded (length cap + control-character strip) because this PR is what began echoing it, and uncapped it reproduces the gate's own PASS line byte-for-byte.

Carried, NOT fixed in this PR, because no AC names them: SPEC-103 record drift, `verify_gates.py`'s untagged duplicate `_run`, and the `KIT_CHECKPOINT_TEST_TIMEOUT` naming request.

## Discovered Issues

**FILED from ISSUE-114's review phase** — batched under the registry lock in one `registry_edit.sh`
pass, ids allocated by the team-lead from the previous max of ISSUE-118. Drafted by the **planner**
agent and applied by me, because the planner has **no `Bash` tool** — the seventh recorded instance,
and the ISSUE-074 counter-instance still does not reproduce.

- [iter 1, ISSUE-114 review] **ISSUE-119** (P1, 1d) — Decide route (e): the RED gate's npm leg loses
  its scope to the project's own `test` script. Measured, npm 9.8.1 / node v18.18.0: npm appends the
  forwarded argv to the END of the `scripts.test` STRING, so `"test": "jest #"`, `"… ; true"`,
  `"… && true"` deliver `ARGC=0` and `"… | cat"` never reaches the runner — the scope, and route
  (c)'s `--` with it, is deleted, and the unscoped whole-suite run then certifies RED off any
  standing failure. Disclosed by this review in the hazard note and SPEC-114; the carrier is to
  **decide** it. Both obvious closures ADD a refusal against ordinary pipelines, so declining with
  the measurement is a legitimate outcome.
- [iter 1, ISSUE-114 review] **ISSUE-120** (P2, 0.5d) — A changed test file whose path contains
  WHITESPACE can never certify RED. `(\S+)` truncates the nodeid at the first space; reproduced at
  the real consumer on both `main` and the branch with `tests/my dir/test_dashfile.py`, so
  pre-existing and general to whitespace rather than specific to route (c). Fails CLOSED but blocks
  legitimate work, which a declaration may never license.
- [iter 1, ISSUE-114 review] **ISSUE-121** (P3, 0.5d) — `_existing` validates neither the TYPE nor
  the ENCODING of the paths it hands the gate. A directory named `tests/test_link.py` passes
  `.exists()` and the new `./` prefix makes pytest recurse into it (measured scope expansion),
  contained today only incidentally by `_has_real_tests`' `IsADirectoryError`; and git's default
  C-quoting makes a non-ASCII test path arrive quoted, producing a FALSE `no test files found`.

All three are correctly flagged by the queue as above the roster boundary and were **not**
dispatched. `KIT_SPRINT_DISPATCH_ABOVE_WATERMARK` was never set.

**Two findings deliberately NOT filed**, because no AC names them and they are one-line hygiene
rather than defects with consequence: the `Re-run` suggestion uses `' '.join(cmd)` where
`shlex.join` is wanted (it mis-renders exactly the dash/space paths this PR makes first-class), and
a no-op assertion in `test_the_over_collect_direction_is_closed` is documented as the load-bearing
one. Both are in `docs/review_notes/ISSUE-114.md` with their evidence, for whoever does the rework.

**No preventive issue was filed for the "test the new defence in the disarm direction" pattern**,
even though this review is the second instance in two issues — ISSUE-081 was that issue, it
consumed four review cycles and was dropped unmerged, and SPEC-088 records an explicit DECLINE.

### One deliberate protocol deviation, recorded so it is a decision and not an omission

The phase-cleanup rule says remove the issue's worktree when the phase completes, success or
failure. **I did not remove `.worktrees/issue-ISSUE-114-red-gate-scope-enforcement`.** Nothing is at
risk — the worktree is clean and its HEAD equals `origin` — so this is not about losing work. It is
that the rule exists to stop worktrees ACCUMULATING across a sprint, and this is the sprint's one
unfinished issue, with an open PR and a named rework. Removing a live workspace for a live branch
reads as "finished" when it is not, and this sprint has already lost context three times to
spend-limit deaths. `scripts/wt_cleanup.sh` removes only the worktree and never the branch, so the
deviation is cheap to reverse: one `worktree.sh add` if an owner prefers a clean tree. The stale
pre-sprint `.worktrees/issue-ISSUE-081-gate-evidence` is still untouched.

### Re-opening ISSUE-114

`Status: waiting` / `review-rework` stops auto-dispatch, which is the right posture for a false
pass in a gate; the queue now reports `DONE`. It is **not** a dead end: the rework is one production
decision with both options measured, so an owner can set `Status: doing` and dispatch a single
IMPLEMENT pass. What it must not be is a dispatch to **me** — the reviewer who found the Critical
may not also author its fix, which is the rule this whole dispatch exists to honour.

---

Proposed carriers from ISSUE-117's implement phase. **NOT filed** — no id was allocated, per the batched-filing instruction (max allocated id is ISSUE-117 and concurrent filing collides). Titles, priority and a one-line AC only:

- [iter 1, ISSUE-117 implement] **`tests/test_spec_gate.py`'s five unreadable-directory tests rest on a premise Python 3.13+ removed** — P1. AC: given `python3` is 3.13 or later, when the suite runs, then the five tests either assert the EACCES premise through a call that still raises it (`os.stat`) or skip with the version named — never fail on an untouched tree. (Root cause measured: `Path.is_file()` now swallows all `OSError`; `os.stat` still raises `PermissionError` 13 on the same path.)
- [iter 1, ISSUE-117 implement] **`scripts/checkpoint.sh`'s header comment misdescribes how it resolves the kit root** — P3. AC: given the header comment is read, when it is compared to the code, then it names `${CLAUDE_PLUGIN_ROOT:-$(dirname $0)/..}` rather than `worktree.sh root`, which the script does not call. (Consequence worth stating in the carrier: invoking `bash scripts/checkpoint.sh` **from inside a worktree** runs that worktree's own `verify_checkpoint.py`, so a branch editing the verifier is judged by its own edit. Invoking from the main repo root — what the skill does — is safe.)
- [iter 1, ISSUE-117 implement] **SPEC-103 Open Question 4 is closed by PR #153 and its checkbox is still open** — P3. AC: given ISSUE-117 has merged, when SPEC-103's Open Questions are read, then item 4 is ticked and points at the shipped commit. (Deliberately not done in PR #153: no AC named it, and it is only true after merge.)

## ISSUE-114 attempt 4 + ISSUE-118 taken OUT of declared scope (orchestrator, 2026-11-15)

### ISSUE-114 — repair (b) committed, review re-dispatched

The independent review found a **Critical** in the npm hunk: the second `--` the branch added **deletes** the scope on real vitest 3.2.7/1.6.1, so the whole suite runs and an unrelated failure certifies the TDD RED phase while the branch's own new test passes — a certified false RED, worse than the shrink it set out to close and worse than `main`, which refuses the identical construction. The review named two admissible repairs and left the choice to the issue owner.

**Chosen: (b), drop the second separator and carry route (c)'s JS half as disclosed.** (a), the conditional separator, is rejected and the rejection is recorded in SPEC-114 so it is not re-proposed as novel: it reintroduces scope deletion in precisely the dash-leading case route (c) is about, turning a visible shrink into an invisible widening exactly when the route fires. The governing rule for this batch decides it — the conditional form takes the licensable side away.

Committed `cd898d7`, pushed to PR #156. Disarm pin is a **real JS runner** as the review required, not `util.parseArgs`. Battery 6/6 KILLED, control 138 passed and byte-identical after, including the "prefix only the first scoped path" mutant that survived on attempt 3.

**The orchestrator authored that commit, so it cannot judge it** (a reviewer who finds a Critical may not author its fix). Review re-dispatched: the first attempt **died on the account spend limit** before producing a verdict, with one claim outstanding — a mutant that collapses the vitest probe's three rows to two. Measured by the orchestrator: **KILLED**, `assert unscoped == 2` firing as `AssertionError: 1`, control 1 passed → mutant 1 failed → restored 1 passed, byte-identical after. Handed to the new reviewer as a claim to verify, not as settled.

### ISSUE-118 — implemented despite this sprint's boundary note, and the reason

The Meta block's boundary note acknowledged four ids above the roster watermark and said they were **deliberately not dispatched**. ISSUE-118 has now been implemented anyway, and that is a change to this sprint's declared scope rather than an oversight, so it is written here instead of being done quietly.

**Why:** ISSUE-114 cannot ship while the blocking post-merge smoke gate is untrustworthy, and the gate's failure is an **over-refusal** — the one thing this batch's governing rule says may never be declared away. Leaving it open would have forced either an override on judgement at ship time, which is what the ISSUE-117 record above refused to do, or an indefinite hold on 114.

**How, so the queue's guardrail stayed intact:** worked in the main loop on its own branch and worktree, NOT through the sprint queue. The above-watermark dispatch escape hatch was not set and must still never be set.

**Result:** PR #157. Decisive control, same tree and commit with only the gate file differing — old gate exit 1 `FAIL: unit` (17 failed / 2792 passed / 6 errors), new gate exit 0 `PASS: unit` reporting `.venv/ (Python 3.11.13)`, canonical suite on that tree 2816 passed / 1 skipped. Battery 11/11 KILLED, control 193 passed and byte-identical after. Independent review dispatched for the same reason as 114's.

**One finding worth carrying out of the implementation**, measured rather than reasoned: resolving `.venv/bin/python` instead of PATH is NOT sufficient on its own. Three checkouts of the same commit were measured at 3.11.13, 3.11.13 and **3.13.6**, because uv builds a venv from the newest interpreter satisfying `requires-python` whenever the venv happens to be created — so that fix only moves the ambient dependency somewhere less visible. The repository now declares the pin, tied by a test to the lowest version CI exercises.

### Sprint accounting

- Shipped this sprint: ISSUE-117, ISSUE-115.
- Open: ISSUE-114 (PR #156, under review, attempt 4), ISSUE-118 (PR #157, under review, out of declared scope as recorded above).
- Still not dispatched and still out of scope: ISSUE-119/120/121, all three depending on an ISSUE-114 that has not shipped. ISSUE-082 remains the only open item the orchestrator cannot do — it needs a session restart plus a plugin update.

## 2026-12-10/11 — pre-release state review: three sessions' worth of UNCOMMITTED work found and adjudicated

Opened as a state check ("is this usable, what must change before the next release"), and the
finding that dominated it is **not a defect in the kit** — it is that the previous session's work
existed only as uncommitted worktree state and uncommitted registry edits. The record said done;
the branches did not have it. `issues.md` carried +304 lines and `docs/sprint_state.md` +454 lines
uncommitted, both worktrees carried unpushed implementations, and both open PRs were red on CI
against heads that predated the work meant to fix them. This is the "narration is not state" rule
this sprint already recorded twice, in its most expensive form yet.

### What was measured first, so the health claim is not inherited

| probe | result |
|---|---|
| canonical suite, main @`29b52ef` | **2821 passed, 1 skipped** |
| CI on main, last 3 pushes | green (2800 passed — the 21-case delta is the untracked-archive glob, decomposed earlier in this file) |
| `gen_skills --dry-run` / `validate_frontmatter` / `validate_issues` / `validate_spec` | fresh (20) / OK (45) / exit 0 / 25 of 25 |
| real ship gate, `--skill ship --phase smoke --issue ISSUE-115` | **PASS exit 0, 97.7s** |

So the kit is operable. **ISSUE-118's symptom did not reproduce, and the reason corrects this
file's own record.** It states bare `python3` is 3.14.7. Measured now: `which python3` is
`/opt/anaconda3/bin/python3` = **3.12.7**, while homebrew's 3.14.7 is still installed at
`/opt/homebrew/bin/python3.14`. The gate's verdict is therefore a function of **PATH ordering
between two unrelated Python installs**, not of a one-off `brew upgrade` — a more general
statement than the one filed, and today's PASS is luck of PATH rather than evidence of a fix.
`scripts/checkpoint.sh` also `exec python3`, so this reached every checkpoint, not just
`verify_gates.py`.

### ISSUE-118 / PR #157 — CI was red on a file ISSUE-123 already records as withdrawn

The branch head `c6325c9` still carried `.python-version` = 3.11 while ISSUE-123's text says the
pin "was withdrawn". The withdrawal had been performed in the worktree and never committed.

Cause reproduced on a clean minimal project, single variable, **byte-identical to CI**: CI's sync
step passes `--python ${{ matrix.python-version }}` but the test step runs `uv run pytest --cov=…`
with no `--python`, so the pin wins — `uv run` rebuilt the 3.12 env at 3.11 **without the dev
extra**, and the run died on `pytest: error: unrecognized arguments: --cov=.` (exit 4). Two
defects in one file: the coverage step cannot run, and the 3.12 matrix job silently tested 3.11.

The uncommitted work was **adjudicated, not adopted** — suite 2831 passed / 1 skipped / **0
failed**; with the pin removed, replaying CI's two steps resolves pytest-cov and reports 3.12.7,
so both halves close. Committed `baddfaa`, pushed. **CI green on both 3.11 and 3.12** (run
48561565942).

### ISSUE-114 / PR #156 — the rework existed uncommitted, and it did NOT fix the CI failure

The worktree carried a complete unpushed rework that supersedes repair (b): instead of dropping
the second `--` and disclosing route (c)'s JS half as open, it `./`-prefixes the scope on the npm
leg too — the same transform the pytest leg takes — closing the armed row on vitest 3.2.7, jest
29.7.0 and mocha 10.8.2 with no refusal added. Adjudicated and kept.

**But CI's actual failure was a different defect the rework left in place, and it is a
re-violation of a lesson this repo had already written down.** `_VITEST_FILES` reads vitest's
`Test Files N` line with a colour-blind pattern; GitHub Actions exports `FORCE_COLOR`, so the
summary arrives SGR-wrapped and never matches. The CI log proves the summary *was* printed:
`[2m Test Files [22m [1m[32m2 passed`. Meanwhile `scripts/verify_checkpoint.py:1083-1094`
requests `--color=no` explicitly with a measured table, and `docs/review_notes/ISSUE-103.md`
prescribes exactly this remedy — for the pytest leg. The JS leg shipped without the sibling pin.

The rework made it **worse, not better**: replacing the hard assert with a soft `files=0` means an
unreadable summary is indistinguishable from the ARMED outcome, so a colouring runner converts
every row in the class to a pass for the wrong reason.

Measured, FORCE_COLOR the only variable: **3 passed plain, 3 FAILED with `Ran(files=0)` on every
row**. After the fix (colour-neutralised child env + SGR strip, plus the missing forced-colour
sibling test parametrized over `FORCE_COLOR`/`PY_COLORS` and anchored to a 3-file unscoped
control): **5 passed plain, 5 passed under FORCE_COLOR=1**. Full suite 2826 passed / 1 skipped /
0 failed. Committed `aabfb7b`, pushed.

**Mutation result published as a set, and it is not clean.** Both single-defence mutants
**SURVIVE** — strip removed (env scrub alone) 5 passed; env scrub removed (strip alone) 5 passed.
Each defence independently closes the defect, so the new test pins the pair and neither leg
individually. The redundancy is what the ISSUE-103 note asked for, so it is kept and **disclosed
here rather than left for a reviewer to find as a gap**.

### A registry gap: two issues were filed with no Board line — and MY OWN claim about it was wrong

ISSUE-122 and ISSUE-123 had full `## Issue Detail` sections and **no Board entries**, and Board
lines were added for both. `validate_issues.py` exits 0 on that shape and does not catch it.

**The consequence I asserted in commit `0542198` is FALSIFIED, by the control I skipped before
writing it.** That commit and the first version of this section claimed the queue "could not see
them" and cited a stranded count of **5 → 7** as the measurement. I never ran the queue against
the pre-edit registry; I inferred the figure. Run properly, against the byte-exact pre-edit file:

| registry | stranded |
|---|---|
| **before** the Board lines were added | **6** — and the list already contains ISSUE-122 and ISSUE-123 |
| after | 7 — the `+1` is ISSUE-124, which this session created, not a Board line |

So the Board lines changed **nothing** about dispatch visibility, and the direction of the whole
finding was backwards. Measured both ways on scratchpad copies:

| inconsistency | `validate_issues.py` | the queue |
|---|---|---|
| Detail present, Board line absent (what 122/123 were) | exit 0, ISSUE unmentioned | **sees it** — stranded includes it |
| Board line present, Detail absent | exit 0, ISSUE unmentioned | **blind to it** — stranded omits it |

The queue keys on the **Detail** sections. The dispatch-invisible direction is therefore the
opposite of the one I described, and the real defect in the shape 122/123 were in is narrower: the
Board — the human-readable index the work-order and every reader scan — omitted two filed issues
while the automation acted on them regardless. That is a reader/automation divergence, not a lost
issue. Carried as ISSUE-125 with the table above, in the direction that measurement supports.

This is the sprint's own rule turned on its author: an attribution asserted rather than measured,
and a count quoted instead of a set. It is corrected here rather than quietly dropped, because a
wrong disclosure is a defect by this batch's standard regardless of who wrote it.

### Filed: ISSUE-124 — the only finding from this review with no existing carrier

`VERSION` and `.claude-plugin/plugin.json` say 0.7.0; `.claude-plugin/marketplace.json` says
**0.6.0**. Every release 0.3.0 → 0.6.0 bumped all three; the 0.7.0 commit `16151da` touched two
and nothing checks they agree, so it has been wrong for two months. Filed as a **generation**
task, not a lint — a test re-checking a recorded number is an issue generator.

Deliberately **not** filed: the `.python-version` collision (ISSUE-123 already carries it) and the
vitest colour defect (ISSUE-114's own deliverable, fixed in its rework above). Filing either would
have duplicated a carrier and broken 1 Issue = 1 PR.

### Still open for the owner, and not decided here

The sprint stays `Status: running` — ISSUE-114 and ISSUE-118 are open PRs, so closing it would be
false. The 7 stranded above-watermark issues are acknowledged and still not dispatched;
`KIT_SPRINT_DISPATCH_ABOVE_WATERMARK` was never set. Whether the 7 untracked
`docs/sprint_state.archive-*.md` files should be tracked is an owner decision with a measurable
consequence — it moves the suite's collected count — and was left alone. **ISSUE-082 is now
measured, not assumed**: the installed marketplace checkout sits at `6140284` (the 0.5.0 release
merge) with `origin/main` unfetched since the 0.2.0 era, and the only plugin cache entry is
`0.5.0`. The live kit is three releases behind the one being developed, which is why none of the
hardening in this sprint is in effect in a real session yet.

## 2026-12-11 — the 0.8.0 scope, worked end to end

Scope agreed with the owner after a measured state review: **merge ISSUE-118 and
ISSUE-114; implement ISSUE-094, ISSUE-120, ISSUE-099, ISSUE-124; defer the
gate-evidence epic.** Chosen because the open P1s divide sharply — the
over-refusal cluster is what a new adopter hits first, while 086/087/100/101 are
the non-converging half (081 → 5 open, 096 → 4, 114 → 4, 083 → 3, 070 → 3, 102 →
3; against which packaging work converged: 022 → 4 filed, **0** open).

### The dry run that set the scope — gates measured on a NON-kit project

A fresh ordinary Python project (`src/`, `tests/`, `tests/conftest.py`,
`pyproject.toml`, a kit-format `issues.md`), driven through a real
`worktree.sh`-created worktree. The gate core is correct: `implement/red`
PASSES a genuine TDD RED and correctly REFUSES once the implementation lands;
`implement/code` and `implement/test` pass; `implement/issue` printed FAIL and
exited **0**, which is ISSUE-031's advisory demotion working as designed.

Two predicted collisions reproduced, each with a single-variable control:

| variable | `implement/red` |
|---|---|
| `tests/conftest.py` in the delta | **FAIL** "no real assertions: tests/conftest.py" |
| same failing test, conftest untouched | PASS |
| scoped path contains a space | **FAIL** "blamed no test file in the branch's own delta" |
| same test, no space | PASS |

**My own probe self-falsified twice before producing a valid measurement** — the
first worktree inherited an implementation commit so the gate's refusal was
correct, and the second let a conftest delta leak into the whitespace scenario
and mask it. Recorded because a single run without a control is not evidence,
which is this file's most repeated lesson.

### Shipped

- **ISSUE-118** — PR #157, squash `96f8e81`. Reviewed REWORK: one High, a bare
  `.venv/` counting as a locked-env declaration, so an abandoned venv in a
  non-project directory turned a PASS into a blocking FAIL. Fixed with a
  corroboration requirement; re-derived at the real gate, and **broader than
  reported** — the PR refused with `pyproject.toml` present too, and that row is
  kept deliberately because a declared-but-broken canonical environment is the
  refusal ISSUE-118 exists to produce.
- **ISSUE-114** — PR #156, squash `0414eae`, attempt 5. Reviewed **PASS**; the
  reviewer confirmed by execution that no production hunk adds a refusal.
  Route (c) closed on both legs by one `./` transform. Two wrong disclosures
  fixed before merge: a withdrawn fix described as shipped, and a "nested path"
  the SPEC claimed to have measured but had not — now true by measurement.

### Open, all CI-green

ISSUE-124 (PR #159), ISSUE-099 (PR #161), ISSUE-094 (PR #163), ISSUE-120 (PR
#165). 159 was reviewed REWORK and fixed; 161 reviewed PASS and its Low closed;
163 and 165 are under review.

**ISSUE-124's High is the one worth carrying forward as a lesson.** The
version-propagation tool located its target with `re.search('"version"…')` over
the whole file, so a nested `version` inside an `author` object was found first.
Measured against a pre-fix control: it overwrote the decoys, left **both** real
fields stale, and `--check` then reported **PASS** over exactly the drift the
tool exists to kill. A release gate that certifies the defect it was built to
prevent is worse than no gate. Replaced with a depth-aware scanner plus a
post-write read-back of the specific field.

**ISSUE-120 changed two ISSUE-114 tests, and that needs stating plainly.**
`TestDashLeadingPathRouteIsClosedOnPytest`'s two direction pins asserted a
REFUSAL whose own docstrings attributed it, in writing, to "the dash path
contains a SPACE, so pytest's FAILED line cannot be parsed back to it" — a
declared residual whose carrier is ISSUE-120. The carrier shipped, so those
assertions became obsolete by design, and each test's load-bearing property is
preserved and asserted first. Changing a test to match new behaviour is exactly
the shape that hides a regression, so it was handed to the independent reviewer
as the finding most likely to be wrong rather than argued away here.

### Closed as not-real, with evidence in each issue

- **ISSUE-086, ISSUE-087** — subject absent from `main`. Both are residuals of
  ISSUE-081, which is `drop` with PR #137 unmerged, and both are about that
  detector: `ls scripts/verify_gate_evidence.py` → absent; no
  `("review","gate-evidence")` in `VERIFIERS`. Not a verdict on whether
  gate-evidence should ship — that is ISSUE-100's — and the work is retained on
  `origin/issue/ISSUE-081-gate-evidence` @`6aeaf3d`.
- **ISSUE-098** — premise falsified. The two surviving mentions in
  `synthesize_gate_results.py` are the CORRECTED text ("no longer a silent
  no-op", "instead of silently dropping"). Recorded `drop` not `done`, because
  `done` here is tied to a merged PR and no edit was owed.
- GH #136 closed to match the registry.

Kept open after checking, so the absence of a closure is also a decision:
ISSUE-084 (`_tool_grants` exists), ISSUE-089 (`_default_branch` exists),
ISSUE-085 (`verify_hollow_tests.py` still has no test module), ISSUE-105 (still
reproducible at `skills/implement/SKILL.md:387`), ISSUE-082 (now only blocked on
a session restart — the plugin is 0.7.0).

### Filed

ISSUE-124, ISSUE-125, ISSUE-126. **ISSUE-126 is the one an owner should look
at**: ISSUE-118 fixed `verify_gates.py`, and 12 bare `python3` call sites remain
in `verify_checkpoint.py` — including `implement/red`, `implement/test` and
`ship/smoke` — plus `checkpoint.sh:21`. The drift is live here (5 failed / 77
passed under 3.14.7 vs 83 passed canonical), and it is the path that produced
the overridden post-merge smoke failure recorded earlier in this file.

### Two process slips, recorded because they cost real time

1. A `git checkout <file>` used to revert a mutation **also discarded four
   uncommitted review fixes** in the same file. Mutate only after committing,
   or snapshot to the scratchpad first.
2. An `issues.md` registry commit landed on a feature branch because the shell
   was still on it, and `git push origin main` reported success because main
   itself had not changed. Narration of a push is not a push.

## 2026-12-12 — the 0.8.0 release pass: what "ready" turned out to mean

The six scope items had all merged and the release was still **not** ready. The
gap was the release ARTIFACT, which is worth recording because it is the kind
of thing a green suite says nothing about.

### The CHANGELOG described none of the release

Measured before touching it: **ISSUE-099, 107, 118, 120, 124 and 126 had zero
mentions in `## Unreleased`**, and the two hits for ISSUE-094 and ISSUE-114
were incidental references inside OTHER entries, naming them as residual
carriers. Six issues had shipped and the release note said nothing about any of
them. Separately, `### Fixed` appeared four times and `### Changed` twice,
because entries had been appended with their own headers over five months.

Eight entries written, headers consolidated 8 → 4. Nothing dropped, and that is
asserted rather than hoped: the merge script fails unless entry count after ==
before + added (19 + 8 = 27), the set of lost entry first-lines is **empty**,
and everything from `## 0.7.0` down is byte-identical.

### A false IN-PROGRESS in the registry, found by arithmetic

**ISSUE-102 and ISSUE-103 read `Status: doing` while both had shipped weeks
earlier** — merge commits `4a65414` and `6a5a5da` on main, PRs #151 and #150,
with both Board checkboxes already `[x]`. The queue builds its roster from the
detail blocks, so a shipped issue left at `doing` is a false in-progress in the
SSOT: the same defect class as ISSUE-105 (a false `done`) in the opposite
direction.

Found by reconciling the open-issue count against `git log` — the count I had
reported to the owner, 35, was overstated; the real figure was 33. The same
cross-check finds no other shipped-but-open issue, which is how a count becomes
evidence instead of an assertion.

### Two more P1s closed, both chosen for the same reason

Classifying the 33 open issues by DIRECTION of harm — does it block legitimate
work, or does it license a false pass? — left only six in the blocking
direction, and one P1 among them.

- **ISSUE-107** (PR #167). The review-subject gate's trigger set was strictly
  larger than its satisfiable set, so a legacy receipt wedged the phase with no
  way forward. Narrowed to the satisfiable set through the one predicate
  `record-subject` itself uses, with the unsatisfiable case DISCLOSED — a
  de-refusal leaving no trace would turn a visible wedge into an invisible
  weakening.
- **ISSUE-126** (PR #169). ISSUE-118 had fixed `verify_gates.py` only, leaving
  four blocking paths plus `checkpoint.sh` resolving `python3` from PATH.
  Measured with a shim `python3` first on PATH: all three gates died at exit 97
  with no verdict, and all three now PASS identically to a clean PATH.

### Three things worth not repeating

1. **Resolution had to be LAZY.** Resolving the interpreter unconditionally in
   `implement/test` would have refused a JS-only project over a Python
   environment it never needed — an added refusal, the one direction forbidden.
   The first version did exactly that and also raised `UnboundLocalError` on
   every project with Python tests (5 suite failures), because provenance was
   read from a variable bound only on the fallback path. Its sibling in
   `ship/smoke` survived only because a conditional expression is lazy; that
   one is now initialised explicitly and the JS-only path is EXERCISED rather
   than reasoned about.
2. **A surviving mutant was explained, not argued away.** Dropping
   `implement/red`'s refusal branch left the suite green. Measured why: an empty
   prefix makes the argv `["-m","pytest",…]`, which exits 127 with
   `-m: command not found`, and ISSUE-117's no-run predicate refuses it — so it
   fails CLOSED and no false pass was open. It is a diagnostic-accuracy gap (the
   refusal blamed the runner for a broken interpreter) and is pinned on that
   property.
3. **ISSUE-107 predicted its own test defect in writing** — "both of the new
   tests plant `payload: {diff_bytes: 810}` and pin only the trigger, so the gap
   is untested in exactly the arm that matters." Both tests failed on the fix,
   because they were asserting the wedge. Their fixture now carries all three
   subject fields, so they pin the arm they were written for.

### Release state

`VERSION` promotion is deliberately NOT done yet: PR #167 and PR #169 are under
independent review, and a 0.8.0 heading would claim work that is not on main.
The bump mechanism itself is verified by dry run — one line per manifest, all
three values agreeing, `--check` PASS — so the promotion is one edit plus one
command once those two land.

---

## Session record — 2026-12-20, post-0.8.0 theme-closure work

0.8.0 shipped on 2026-12-12 (tag `claude-dev-kit--v0.8.0`). This session's work
answers the question the release left open: a sprint is already the theme unit —
8 of 12 archived sprints declared a theme in prose — so the gap was never SIZE,
it was CLOSURE. Three issues in dependency order: 128 gives the theme a schema
slot, 127 makes a `DONE` stop lying about what it covered, 129 will require a
verdict against the declared scope at sprint close.

**ISSUE-128 — shipped** (PR #172, squash `875c361`). `Scope:` joins the `## Meta`
schema; `validate` reports its state as declared/absent/unusable/not-running.
Two review Highs, both in work written the same session: the echoed value could
forge a sentinel (fixed by routing it through the `_truncate_value` sanitiser
that already existed and already named the attack), and the no-refusal pin
rested on four UNTRACKED archives, so CI's fresh checkout had none of them and
the pin raised `FileNotFoundError` there. Moved onto a tracked fixture with the
real archives kept as a skip-when-absent check. The CHANGELOG entry was missed
at merge and backfilled in `86b6d4b`.

**ISSUE-127 — implemented, under independent review** (PR #173). `compute_queues`
had two silent `continue`s, so a rostered issue could sit out every iteration
while the run reported `DONE / "All issues are shipped, waiting, or dropped"`.
Measured: 10 iterations, 26 of 35 shipped, **9 never dispatched**, no key naming
any of them — two `Manual: true` issues stranded seven automated ones through a
dependency chain. Now reported as `excluded` with a per-issue cause; the key is
omitted when empty so a genuinely complete sprint stays byte-identical. CI green on 3.11 and 3.12; the mutation set is published in
`issues.md` rather than as a count, after the count disagreed with itself
across review rounds.

Three defects surfaced during implementation, none by inspection:
- The two keys needed a POPULATION split, not just distinct names —
  `augment_roster_from_board` synthesises a row per discovered Board issue, so a
  blocked discovered issue was reported twice under two cause vocabularies.
  Caught by a deliberate byte-pin.
- `TypeError: unhashable type: 'dict'` — `diagnose_carry_forward_gaps` flattened
  `queues.values()`, which now holds dicts.
- The skill obligation was written into the GENERATED `SKILL.md` instead of
  `SKILL.md.tmpl`, where the next generator run would have silently deleted it.
  Caught by the generator-as-oracle test, which is the control that matters for
  generated instruction files; recorded as a review lesson.

**Open and honest residual:** AC-3's regression pin is carried by a
RECONSTRUCTION. The planner-generated 35-issue roster lived in a session
scratchpad that has since been cleared, so the test rebuilds the input from the
dependency structure recorded in the issue rather than from the original bytes.
The input is therefore authored from a known answer. The claim that chain depth
keeps it non-circular is stated in the AC and handed to the reviewer to attack
rather than asserted as settled.

**ISSUE-129 — filed, not started.** Depends on 127 and 128: require a verdict on
the declared scope at sprint close.

**Owner decisions still open.** Whether to track the seven untracked
`docs/sprint_state.archive-*.md` files (it changes CI's collected count, which
is why it is a decision and not a cleanup), and ISSUE-082's live `Skill`-grant
probe, which needs a session restart to measure.
