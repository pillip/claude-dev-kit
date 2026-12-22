# Issues

> SSOT: Progress and completion are tracked by the Status field in this document (not inferred from code analysis)
> Rule: **1 Issue = 1 PR** (GitHub-first)
> Context: claude-dev-kit dogfoods itself — these issues build the "AI dev team control plane" layer (telemetry → eval → memory → spec → release) on top of the existing agent/skill primitive set (the roster shrinks by design; counts are deliberately not pinned — tests/test_agent_effort.py guards hygiene, not headcount).

## Conventions
- Track: `product` | `platform`
- Status: `backlog` | `doing` | `waiting` | `done` | `drop`
- Priority: `P0` (blocks everything) | `P1` (core) | `P2` (nice-to-have)
- Estimate: `0.5d` | `1d` | `1.5d` (> 1.5d must be split)
- Platform: `web` (default) | `mobile` | `desktop`
- Manual: `true` = task requires human action; `false` = fully automatable
- Branch: `issue/ISSUE-<NNN>-<slug>`
- GitHub: **/implement creates a GH Issue (if missing) + PR and links them (Closes #N)**
- Spec PR exception: a `Spec-Required: true` issue produces **2 PRs in non-sprint mode** (spec-only PR `issue/ISSUE-NNN-spec` then impl PR `issue/ISSUE-NNN`), and **1 bundled PR in sprint mode** (single branch carrying both the SPEC commit and impl commits). See ISSUE-006/007.

---

## Board

> **Work order (agreed 2026-07-21, revised 2026-07-22):** 035 (plugin-resolved skill commands) → 027 (re-verify parity item 2, then delete) → 001 (minimal baseline re-scope) → 030 → 032 → 031 → 029 → 002 → 033 → 034. Constraints: 001 must land **and capture a before-baseline run** before 030 starts; 002 follows 029 so the judge grades platform /code-review output; 002→033 is synergy only, NOT a hard dep — do not block 033 if 002 slips.
> Revision rationale: the 027 live parity check ran 2026-07-22 (scriptable via `claude plugin` CLI — no manual session needed after all). Items 1/3/4/5 pass (after two manifest fixes); **item 2 fails** — skills' `bash scripts/...` commands don't resolve in a plugin-only project — spawning ISSUE-035 as the new first step.

### Backlog
- [x] ISSUE-036: Renumber duplicated /review steps 3.8–3.10 + name the brainstorm snapshot directory _(track: platform, P1, 0.5d — 2026-08-10 repo audit findings 1+12)_
- [x] ISSUE-037: Stop injecting version-pinned plugin paths from the SessionStart hook _(track: platform, P1, 0.5d — audit finding 2)_
- [x] ISSUE-038: Cache the autotest hook's test index + debounce repeat runs _(track: platform, P1, 1d — audit finding 3)_
- [x] ISSUE-039: Harden security-guard hooks against malformed stdin _(track: platform, P1, 0.5d — audit finding 4)_
- [x] ISSUE-040: Sweep README staleness — version, roster, retired install diagrams _(track: platform, P1, 1d — audit finding 5)_
- [x] ISSUE-041: Extract shared UI/UX design-philosophy fragment — dedupe uiux/mobile/desktop boilerplate _(track: platform, P2, 1d — audit finding 6; depends on 036)_
- [x] ISSUE-042: Set disable-model-invocation: true on the sprint skill _(track: platform, P1, 0.5d — audit finding 7)_
- [x] ISSUE-043: Remove dead scripts, untrack committed __pycache__, gitignore .claude/run/ _(track: platform, P2, 0.5d — audit findings 8+11)_
- [x] ISSUE-044: Fix CI environment mismatch + gate_server.sh process-group cleanup _(track: platform, P1, 1d — audit findings 9+13)_
- [x] ISSUE-045: Add tests for the Figma visual-diff family + validate_frontmatter.py _(track: platform, P2, 1.5d — audit finding 10)_
- [x] ISSUE-048: Scope implement checkpoints to the branch's own delta (merge-base diff) _(track: platform, P2, 0.5d — 2026-08-11 sprint discovered, iter8)_
- [x] ISSUE-049: Gate the Figma visual-diff browser auto-install behind an explicit opt-in _(track: platform, P2, 0.5d — sprint discovered, iter8)_
- [x] ISSUE-050: Lint the README agents-table Tools/Effort cells against agent frontmatter _(track: platform, P2, 0.5d — sprint discovered, iter6)_
- [x] ISSUE-051: De-conflict the parallel-review docs/.review scratch path _(track: platform, P3, 0.5d — sprint discovered, iter5/6/7)_
- [x] ISSUE-052: Make sprint_queue crash-recovery aware of already-merged PRs _(track: platform, P2, 1d — sprint discovered, iter7/8)_
- [x] ISSUE-053: Document the KIT_ALLOW_BROWSER_INSTALL + KIT_SPRINT_QUEUE_GH_TIMEOUT env knobs _(track: platform, P3, 0.5d — sprint 2 discovered, iter1/2)_
- [x] ISSUE-069: Pin the sprint roster boundary at sprint start — stop the watermark ratchet from re-hiding and auto-dispatching Board issues _(track: platform, P1, 1.5d — ISSUE-068 review triage, 2 unresolved High (GAP-068a/b); depends on 068)_
- [x] ISSUE-070: Contain the telemetry emitter's write target and make its no-raise/no-hang contract true _(track: platform, P1, 1d — ISSUE-067 review triage, unresolved High + 2 same-module Medium; depends on 067)_
- [x] ISSUE-071: Give KIT_RUN_ID a producer or stop announcing its absence on every run _(track: platform, P1, 1d — ISSUE-067 review triage, unresolved High: the fallback announcement fires on 100% of runs; depends on 067)_
- [x] ISSUE-072: Verify sub-agent skill invocation in the feature matrix and grant it on the review path if supported _(track: platform, P1, 0.5d — ISSUE-066 review triage: the kit's own agent `tools:` frontmatter confounds SPEC-066's categorical conclusion; depends on 066)_
- [x] ISSUE-073: Validate the PR ref before the `gh` merge-state probe — an option-shaped Board `PR:` value forges a MERGED verdict _(track: platform, P1, 0.5d — GAP-068j: pre-existing argument injection from ISSUE-052, live on main, reviewer-reproduced on the rostered path; depends on none)_
- [x] ISSUE-074: Reconcile the registry-lock contract so the actor instructed to take the `issues.md` lock can actually invoke it _(track: platform, P1, 0.5d — iter-1 review triage: team-lead is forbidden to write issues.md and planner is told to use flock_edit.sh but has no Bash, so the contract resolves as a silently unlocked write that still succeeds; mirror of ISSUE-072; depends on none)_
- [ ] ISSUE-075: Migrate review_context.py's private telemetry appender onto the shared kit_telemetry emit seam _(track: platform, P2, 0.5d — ISSUE-066 ship-time deferral: SPEC-066 pre-committed to adopting ISSUE-067's shared emitter, deferred because `emit_event`'s "NEVER raises" contract was false before ISSUE-070 (shipped 2026-10-25, PR #141 — the contract is now true and test-pinned, so the remaining blocker is only that two existing ISSUE-066 tests pin the opposite silent-skip contract); duplication debt, not a hardening regression; depends on 066, 067)_
- [x] ISSUE-076: Scope parse_sprint_table to the Issue Progress table only — h3 subsection tables are parsed as roster rows _(track: platform, P1, 0.5d — observed 2026-10-11 by the sprint orchestrator: validate reported all three shipped issues as stuck)_
- [ ] ISSUE-077: Bind the `gh` merge-state probe to the issue's own PR — a whitelist-conforming wrong-target `PR:` ref still forges a MERGED verdict _(track: platform, P1, 1d — ISSUE-073 / PR #127 review triage, unresolved High (GAP-073a): `#93` passes ISSUE-073's shape guard and finalizes ANY reviewed issue as `shipped`; 3 same-function Low folded in; depends on 073)_
- [x] ISSUE-078: Make the sprint roster boundary mechanically enforced — a running sprint_state must carry an accepted `Roster-Watermark` _(track: platform, P1, 0.5d — ISSUE-069 / PR #129 review residual: the ABSENT field is a deliberate fail-OPEN, so deleting one line from a file every executor rewrites re-opens autonomous dispatch of above-boundary work; depends on 069)_
- [ ] ISSUE-079: Give the prior-sprint carry-forward diagnosis its own acceptance criteria, or remove it _(track: platform, P2, 0.5d — ISSUE-069 / PR #129 review: unrequested surface, ~22% of the engine diff named by no AC and no test, and where both engine defects were found; depends on 069)_
- [ ] ISSUE-080: Close the remaining fail-open classes in the sprint boundary's arming predicate — value vocabulary, structural ambiguity, and the fence-blind `## Meta` locator _(track: platform, P1, 1d — ISSUE-078 / PR #133 review (degraded path, both dimensions): two reviewers measured the new guard failing open on 22 of 23 inputs that literally contain `- Status: running`; 13 were fixed in review, the remaining 9 value/line-shape variants plus three structural holes (no indeterminate state, the U+2028 defence unreachable on the absent-field path, the fence-blind `## Meta` locator) need surface no ISSUE-078 AC names; depends on 078)_
- [x] ISSUE-081: Require a disarm-direction test and a composite end-to-end pin for any PR that adds a gate _(track: platform, P1, 1d — **DROPPED 2026-10-31, superseded by ISSUE-088.** Four review cycles; the independent re-review re-derived the blocking half at 0 of 6 historical instances and showed five of six misses are DETECTION, not the tier, so closing every remaining disarm moves 0 of 6 to 0 of 6. Record preserved as docs/specs/SPEC-081.md at Status superseded; PR #137 closed unmerged. Salvage carried by ISSUE-088)_
- [ ] ISSUE-082: Re-probe the `Skill` grant after a session restart and plugin update — close ISSUE-072's AC-2 with a live run or record the non-materialisation _(track: platform, P1, 0.5d — ISSUE-072 ship-time deferral: AC-2 demands a live run, but the agent registry is frozen at session start and the live kit agents are served from the 0.5.0 plugin cache while this repo is at 0.7.0, so the grant's materialisation is UNVERIFIED — and `Glob`/`Grep` are granted-but-unprovisioned across 3 observations; Manual because it must not be auto-dispatched before a restart + plugin update; depends on 072)_
- [x] ISSUE-083: Resolve a remote-only branch to its remote tip in the worktree creator — a deleted local ref silently re-roots the worktree onto main _(track: platform, P1, 0.5d — observed first-hand during ISSUE-078's ship phase: `wt_setup.sh` reported success and returned a worktree at main's sha with no upstream for a branch whose reviewed commits were on the remote; reachable on the normal path because review cleanup deletes the local ref; depends on none)_
- [ ] ISSUE-084: Decide whether a new guard that re-types an existing oracle is detectable, or make reuse the convention _(track: platform, P2, 0.5d — durable carrier for the duplicated-oracle rule SPEC-081 declined to encode: PR #135's `_tool_grants` was re-typed from `_split_tools` with no name/signature/location overlap, so no cheap syntactic rule catches it; depends on 081)_
- [ ] ISSUE-085: Backfill the paired gate evidence for the ten shipped gates SPEC-081 recorded as unevidenced _(track: platform, P2, 1d — ten blocking guards carry neither a disarm battery nor a composite pin, and `verify_hollow_tests.py` has no test module at all; test surface only, behaviour unchanged; depends on 081)_
- [x] ISSUE-086: Close the gate-evidence detector's under-detection class — recognise `return None` and withheld refusals, after repairing attribution _(track: platform, P1, 1.5d — durable carrier for SPEC-081 amendment decision 2: recall is 4/6 genuine gate-adders, both false negatives refuse by `return None`, and recovering the recall costs 1 false BLOCK per 2 recalls because attribution cannot see a battery driven through a test helper — attribution must be repaired first; depends on 081)_ **DROPPED 2026-12-11 — subject absent from `main`.** The whole issue is the recall of `scripts/verify_gate_evidence.py`, a file that does not exist in `main`: ISSUE-081 is `Status: drop` and its PR #137 was never merged. Measured: `ls scripts/verify_gate_evidence.py` -> absent; `grep -r _gate_evidence_diff scripts/ tests/` -> no hits. Reopen only if ISSUE-100 decides to land the detector, whose work is retained on `origin/issue/ISSUE-081-gate-evidence`.
- [x] ISSUE-087: Widen or honestly bound the gate-evidence detection boundary, and stop reporting a miss as "no gate-adding change" _(track: platform, P2, 1d — durable carrier for SPEC-081 amendment decision 3: a gate is seen only inside an added `def` in a changed non-test `.py` file, so module-level gates, the kit's own eight `.sh` scripts, test-named source files and `class`-hinted hunks all print the byte-identical gate-free PASS line; commit 7949ccb, written to harden this gate, is invisible to it; depends on 081)_ **DROPPED 2026-12-11 — subject absent from `main`.** The issue's Goal is about the `review/gate-evidence` phase's detection boundary, and that phase is not in `main`'s `VERIFIERS` table at all (ISSUE-081 `drop`, PR #137 unmerged). Measured: no `gate-evidence` key in `verify_checkpoint.VERIFIERS`; `_asserts_refusal`, `_attributed_by`, `_exemptions`, `_destring` all absent from `scripts/` and `tests/`. Reopen with ISSUE-100 if the detector lands.
- [x] ISSUE-088: Decide the successor mechanism for the disarm-DIRECTION obligation, or decline the property outright _(track: platform, P1, 1d — durable carrier for SPEC-081 amendment decision 8: after the 2026-10-24 tier split the direction property is advisory, so the arm-only shape that shipped four consecutive fail-opens passes with a printed note; polarity is undecidable for a detector-shaped gate (598 of 4047 assert lines credited, ~40% bare counts), Option A and Option D are each 0 of 4, and the per-battery misclassification rate is 16 of 27 — decision issue, SPEC required, not a tightening of the direction predicate; ISSUE-081 was DROPPED, so this issue inherited the decision outright. **DECLINED 2026-10-31 (PR #145, SPEC-088 at Status accepted)**: detection recall re-derived at 1 of 5 against the symbol that actually failed open, detect_gates iterates REFUSAL_PATTERNS directly so the permitted widening and the forbidden edit are the same bytes, refusal-by-omission is unreachable by any pattern vocabulary, and ADOPT was satisfiable only by a 15341-insertion lift the split trigger forbids. Residuals carried by ISSUE-100, ISSUE-101 and ISSUE-087)_
- [ ] ISSUE-089: Decide what corroboration makes it safe to resolve trunk through the remote-tracking ref — a bare branch name binds to the stale LOCAL `main` _(track: platform, P2, 1d — ISSUE-081 2026-10-24 rework residual: `_default_branch()` strips `refs/remotes/origin/main` to the bare `main`, which git DWIMs to `refs/heads/main`, so a branch forked from `origin/main`'s tip while the local trunk lags is diffed against the STALE LOCAL trunk and charged with commits it did not author — a wrong subject for the blocking `_gate_evidence_diff` AND for `_changed_files_vs_base`, shared with implement/red + implement/tests-written; the obvious fix NARROWS, which AC-9.3 forbids, so it needs a decision no ISSUE-081 AC names; decision issue, SPEC required; depends on 081)_
- [ ] ISSUE-090: Decide how a record ABOUT a detector's trigger can live in the file that detector parses — three self-disarms in one issue _(track: platform, P2, 0.5d — learning-loop escalation: the review lesson "in a file a detector reads, never quote the detector's own trigger verbatim" reached Frequency 3 at High inside ISSUE-081 with no carrier (committed review notes' exemption marker moved a gate from evidenced to waived; a prior phase's descriptive prose parsed as a SECOND watermark declaration and `next-action` reported `rejected (2 field lines found, expected exactly one)`, disarming the sprint boundary silently across phases; the reviewer's own fix note re-armed it immediately); the live instance is fixed, the STRUCTURAL cause is not — in `parse_roster_watermark` the duplicate-count window is the whole file while acceptance is `## Meta`-scoped, so narrative prose can never be honoured but can always veto; decision issue, SPEC required, NOT a documentation lint; depends on none)_
- [ ] ISSUE-091: Make the ship path delete both branch refs — `gh pr merge --delete-branch` deleted neither _(track: platform, P2, 0.5d — ISSUE-083 implement-phase discovery, mandated by ISSUE-083's AC-6 ("filed as its own issue rather than left in a PR body"), so ISSUE-083 cannot close until this exists; separate root cause from 083's resolution defect — worktree tenancy plus an unsurfaced remote-delete step, and no script-level call site to verify either; depends on 083)_
- [ ] ISSUE-092: Decide what the worktree branch resolver keys on — the ladder reads a cache artifact of one hard-coded remote _(track: platform, P1, 1d — ISSUE-083 / PR #139 review: the ISSUE-083 harm verbatim at four seams on paths the kit itself walks, two of them empirically reproduced (a branch on origin with no cached tracking ref, and a remote not named `origin`, both silently re-root onto HEAD at exit 0 announcing `source=new-from-base`); plus a stale-cache hard refusal and a pre-existing early return that bypasses the refusal while PR #139's header newly states the fail-closed guarantee ABSOLUTELY; decision issue, SPEC required; depends on 083)_
- [ ] ISSUE-093: Harden the worktree fail-closed path's own failure modes — a defeated knob validator, an unnamed escape, an invisible hang, and two untested refusals _(track: platform, P2, 1d — ISSUE-083 / PR #139 review: five findings against the refusal machinery itself, the theme being a fail-closed guard whose failure modes are unguarded or misreported (a multi-line `KIT_WORKTREE_FETCH_TIMEOUT` passes `grep -q`, exits 125 and is reported as `reason=remote-unreachable` on a healthy remote — and the obvious `grep -Exq` fix was measured NOT to close it); depends on 083)_
- [x] ISSUE-094: Stop the hollow-test predicate from failing `tests/conftest.py` — editing it reddens a blocking implement gate _(track: platform, P2, 0.5d — ISSUE-083 implement discovered and review confirmed: `test_dir_pattern` classifies every `tests/*.py` as a test file and `_has_real_tests("tests/conftest.py", wt)` returns False, so the blocking `implement/tests-written` gate goes red on any branch that touches conftest.py — in direct conflict with the standing review lesson that tells implementers to put hermetic env guards there; ISSUE-083 had to route around it and the review accepted that only as narrower-not-tighter, conditional on this fix; depends on none)_ **SHIPPED 2026-12-11 — PR #163.** Reviewed REWORK: a UTF-8 BOM defeated the new `^` anchor, so a genuinely failing test on line 1 of a BOM'd file was dropped and the gate refused with a false reason. Fixed with `utf-8-sig`. The review's Low was bigger than reported — `^\\s*` under MULTILINE measured **70.43 s** on 160 KB of BLANK LINES (a spaces-only fixture let the mutant survive, because that is one line and one anchor); bounded to `[ \\t]*`. Reviewer's verdict on the fail-open direction: no way past either gate with no real test, 12 rows.
- [ ] ISSUE-095: Close the telemetry emitter's remaining containment escape — swapping a directory component still redirects the append outside the root _(track: platform, P1, 1d — ISSUE-070 / PR #141 review residual GAP-070e (Medium), empirically reproduced by the reviewing agent 2026-10-25: `O_NOFOLLOW` binds only the FINAL component and the post-open `fstat` validates the node's TYPE not its LOCATION, so a `.claude` directory-symlink swap inside the check→open window made `emit_event` return **True** and write `<outside>/runs/toc.jsonl`; the last open leg of the containment invariant ISSUE-070 exists to make falsifiable, and ISSUE-075 is sequenced to adopt this module's contract; GAP-070f + GAP-070g folded in; depends on 070)_
- [x] ISSUE-096: Bind the delegated review to the PR's own diff — both runtime skills auto-collected an empty one on two consecutive PRs _(track: platform, P1, 1d — observed twice in one sprint (ISSUE-083 review / PR #139 and ISSUE-070 review / PR #141, 2026-10-25): `decide` returned `delegated` for both dimensions and the runtime skills then auto-collected their own diff against the MAIN checkout, so `security-review`'s prompt arrived with the literal `DIFF CONTENT: (Bash completed with no output)`; uncorrected, both passes would have returned a clean bill having reviewed nothing — a silent fail-open on a BLOCKING gate, on the primary path ISSUE-072 worked to make reachable; depends on none)_
- [ ] ISSUE-097: Harden trace_query.py's read path and bound its timestamp coercion — the telemetry READER kept the defences its writer gained _(track: platform, P1, 1d — ISSUE-071 review Mediums without a carrier until now: a planted FIFO at a read target hangs it, `_parse_ts`'s catch is too narrow, and the AC-4 root gap leaves worktree streams unread from main; the write side was hardened by ISSUE-070/058 and the read side was never revisited)_
- [x] ISSUE-098: Retire the stale silent-no-op docstrings in synthesize_gate_results.py _(track: platform, P2, 0.5d — ISSUE-071 review Medium; the module still documents the emit behaviour ISSUE-067 replaced, so the file argues against its own code)_ **DROPPED 2026-12-11 — premise FALSIFIED, and dropped as already-satisfied rather than as declined.** The goal (the module stops arguing against its own code) is already true in `main`. The only two surviving mentions describe the CURRENT behaviour and explicitly contrast it with the old: `synthesize_gate_results.py:76` reads "...announcement naming the knob — **no longer** a silent no-op" and `:393` reads "...`unattributed` run id **instead of** silently dropping the event". No PR, because no edit is owed.
- [x] ISSUE-099: Make the containment-oracle test location-independent — it fails in every git worktree outside the main repo directory _(track: platform, P1, 0.5d — shipped to main by ISSUE-070 and reproduced on pure main at a scratch path by the 2026-10-25 ISSUE-081 re-review; worktrees are how every sprint phase runs, so a location-sensitive test in the suite the gates execute is a standing false signal)_ **SHIPPED 2026-12-11 — PR #161, squash on main.** The firing condition was established first, as the issue's own amendment demanded: a worktree OUTSIDE the repo directory (the amendment could not reproduce it because `.worktrees/` siblings are IN-tree and do mirror the oracle). The production narrowing was deliberate and documented, so `kit_telemetry.py` is untouched and the TEST's claim was scoped instead. Reviewed independently: PASS. Location-independence measured on the FULL suite, not asserted — 0 failed from both the main checkout and an out-of-tree worktree.
- [ ] ISSUE-100: Decide whether the decidable half of gate-evidence ships on its own — and whether the 15341-insertion retained branch keeps living _(track: platform, P1, 1d — SPEC-088 Open Questions 1 and 7, which named only the role "next sprint planner". Detection-only closure measured at 23 symbols / 268 definition lines (vs 1310 for the full engine), but routing it needs a new review/gate-evidence phase plus four fixtures, and the blocking half was re-derived at 0 of 6. Deciding this is NOT deciding the direction property, which ISSUE-088 declined)_
- [ ] ISSUE-101: Re-run the arm-only fail-open census on a schedule — the DECLINE's own failure rate currently rests on a prose obligation _(track: platform, P1, 0.5d — SPEC-088 Open Question 6, flagged High in the ISSUE-088 review as the sharpest self-application failure: it assigned falsification of the DECLINE to an unassisted obligation on "the reviewer who next records a fail-open finding", which is structurally the Option A that SPEC-088 itself measured at 0 of 4 and used as its main reason to decline ADOPT)_
- [x] ISSUE-102: spec_gate.py's SPEC-path resolution makes the sprint-mode auto_spec gate unsatisfiable — it can never return proceed _(track: platform, P1, 0.5d — measured during ISSUE-088 from BOTH locations by the implementer and independently re-reproduced by team-lead: the kit's own two rules guarantee the Spec: field and the SPEC file never co-locate until merge, and implement step 0c says STOP on a non-proceed re-run — **SHIPPED 2026-11-07** as bound-and-declare per docs/specs/SPEC-102.md: validity and proof-of-absence DECLINED in writing, the four accidentally-added refusals removed, and review 2's marker-forging High fixed rather than declared)_
- [x] ISSUE-103: Scope the implement/red checkpoint to the branch's own tests — any pre-existing failure certifies RED _(track: platform, P1, 0.5d — found during ISSUE-088: verify_implement_red runs the whole suite and treats any non-zero exit as RED, so the inverted-logic gate fails open on an unrelated red test. It did not bite on PR #145 only because RED was separately shown genuine on the new file alone — **SHIPPED 2026-11-07** as bound-and-declare per docs/specs/SPEC-103.md: stdout attribution DECLINED with what a green verdict licenses stated explicitly, and the four over-refusals the attribution attempt introduced REMOVED rather than declared)_
- [ ] ISSUE-104: Make SPEC validation actually enforce — two measured fail-open routes in one control _(track: platform, P1, 0.5d — found during the ISSUE-088 review and re-measured by team-lead: CI runs validate_spec.py in directory mode without --strict so violations print and the job still exits 0, and validate() short-circuits on an empty chosen_option so a deferral-shaped SPEC passes with zero errors — the exact outcome ISSUE-088's AC-1 forbids)_
- [ ] ISSUE-105: Resolve the Status=done contradiction between implement step 12 and the team-lead contract _(track: platform, P2, 0.5d — observed on ISSUE-088: skills/implement/SKILL.md step 12 sets Status=done at the end of IMPLEMENT while the team-lead contract forbids done before the PR is merged. The sub-task complied with the skill and left a false done on main with PR #145 open; team-lead reverted it under the lock)_
- [ ] ISSUE-106: Measure whether the main-session delegated review auto-collects the PR's own diff — the path ISSUE-096 binds but never observed _(track: platform, P1, 0.5d — **Manual**: ISSUE-096 AC-6 split out as its sibling, per ISSUE-096's own team-lead note at filing, following the ISSUE-082/072 shape. Needs one live `/review` from a main-session context, which no agent can supply because every sprint-pipeline context IS a sub-task — which is why the measurement is still missing after four reproductions of the sub-task fail-open. Deliverable is one dated matrix row carrying the literal byte count the runtime skill echoed back plus `auto-collection empty` / `auto-collection correct`; depends on 096)_
- [x] ISSUE-107: Scope the review-subject checkpoint's trigger to the receipts that can satisfy it — a legacy delegation event wedges the gate _(track: platform, P1, 0.5d — ISSUE-096 review 3, 2026-11-03: `_review_subject_bound` fires on any `review_delegated_to_*` receipt for the issue, but `record-subject` is satisfied only by a receipt carrying matching `head_oid`/`diff_sha256`/`diff_bytes`; the pre-ISSUE-096 emit path writes one with none of them at exit 0, so the checkpoint demands `record-subject` and `record-subject` refuses `reason=verification-missing` at exit 2 — no way forward on a blocking gate. Fails CLOSED, so not a High, but it is the wedge class that cost ISSUE-081 four review cycles; review lesson 8; depends on 096)_ **SHIPPED 2026-12-12 — PR #167.** Reviewed **PASS**, including an independent judgement that the two updated existing tests were STRENGTHENED (their original fixture planted an unsatisfiable receipt, so the pass-arm test was vacuous in the arm it names). Its three Mediums closed: my own `event_type` claim was measured FALSE (`_read_receipts` already filters it, so the missing field check was the whole defect), a duplicated `DELEGATION_EVENTS` constant was removed from the fix that claimed drift-prevention, and the satisfiable-by-SHAPE-vs-VALUE residual is now disclosed in three places and PINNED.
- [ ] ISSUE-108: Guard step 3.1's `$WT/` emit anchor, and stop promising a remedy 10 of 25 refusals do not carry _(track: platform, P2, 0.5d — ISSUE-096 review 3, 2026-11-03: `cmd_emit` anchors on `Path.cwd()` while `delegate` anchors on the resolved worktree, so the degradation emit run from the main checkout exits 0 and splits the event from the receipts, invisible to the gate — and `STEP_31_REQUIREMENTS` mutation-tests step 3.1's obligations but carries no entry for the `$WT/` anchor; separately, step 3.1(a)'s "names `reason=` and its remedy" is false for 10 of the 25 reason tokens; depends on 096)_
- [ ] ISSUE-109: Make the fence detector survive a nested fence — fix it in `sprint_queue`'s shared helper, not in the copy _(track: platform, P2, 0.5d — ISSUE-096 review 3, 2026-11-03: a 4-backtick fence wrapping a 3-backtick fence re-opens the plain toggle in `_FENCE_RE`/`_unfenced`, so the fence-awareness protecting `## Review Subject` detection is defeated by legitimate nested-fence content; deliberately not fixed inside ISSUE-096 because the correct fix is the shared helper both consumers inherit, which no ISSUE-096 AC covers; carried here because the finding lived only in `docs/sprint_state.md`, which is archived and reset at each sprint boundary (review lesson 15); depends on 096)_
- [ ] ISSUE-110: Define whether `decide`'s `delegated` verdict means independent delegation or self-invocation — two reviewers diverged on the same repo in the same hour _(track: platform, P1, 1d — 2026-11-07, visible only because two concurrent reviews disagreed and not reproducible later; sharpens ISSUE-106's open question)_
- [ ] ISSUE-111: Give the `INCOMPLETE` signal a structured field so no consumer greps a control signal out of human-readable prose _(track: platform, P1, 1d — SPEC-102 Open Question 1; mutant `S1` (drift the constant while the skill keeps the old phrase) SURVIVES on the shipped tree, so the cross-file marker contract is unpinned; contract change across spec_gate.py, implement SKILL.md.tmpl and gen_skills.py)_
- [ ] ISSUE-112: Pin step 0c's bullet ORDER, not just its presence — the review-lesson-12 ordering property is unheld _(track: platform, P2, 0.5d — SPEC-102 Open Question 2; mutant `N9`: hoisting the gate re-run above `/spec $ARGUMENTS` leaves the suite green and restores the STOP that ISSUE-102 exists to remove)_
- [ ] ISSUE-113: Convert the triaged mutation survivors into unexercised-guard pins — `R2 R4 R5 R9 A1 N8 N10` _(track: platform, P2, 1d — SPEC-102 Open Question 4; the triage category "unexercised guard" assumed absence was harmless and R2/R4 proved FATAL on input a widened enumeration newly reached, so a surviving mutant is evidence about the tests, not the guard)_
- [x] ISSUE-114: Enumerate and close the RED gate's four scope-ENFORCEMENT routes — the gate requests a scope and cannot enforce one _(track: platform, P1, 1.5d — SPEC-103 Open Question 1; four measured routes make the executed set differ from the requested set, including a dash-leading filename consumed by pytest as a flag. )_ **SHIPPED 2026-12-11 — PR #156, squash `0414eae`, attempt 5.** The 2026-11-15 review failure was reworked: the npm second `--` was withdrawn and route (c) closed on BOTH legs by one `./` transform. Re-reviewed independently: PASS, no High/Critical, the no-added-refusal invariant confirmed by execution. Residuals carried by ISSUE-119 (route (e)), ISSUE-120 (whitespace), ISSUE-121 (path type/encoding), ISSUE-122 (`--passWithNoTests` on mocha).
- [x] ISSUE-115: Pin npm's legacy non-zero-is-RED contract behaviourally at exits 4 and 5 — mutant `M20` survives _(track: platform, P2, 0.5d — SPEC-103 Open Question 2; the mutation is an over-refusal against a shared contract review lesson 8 requires pinned, and the fix must be behavioural assertions rather than a comment-text guard — **SHIPPED 2026-11-15** (PR #154, squash c8d457b). `M20` killed behaviourally at exits 4 and 5; the comment-text guard removed rather than kept alongside, per SPEC-103; codes re-derived after ISSUE-117 so the basis is measurement rather than inheritance)_
- [ ] ISSUE-116: Resolve mutant `M14` — make the attribution-scope widening behavioural or record it as equivalent and close it _(track: platform, P2, 0.5d — SPEC-103 Open Question 3; the two sets differ only by non-`.py` paths, which pytest does not blame absent a custom collector)_
- [x] ISSUE-117: Distinguish the kit's SYNTHESISED 124/127 from a code the child chose — npm forwards exit codes verbatim _(track: platform, P1, 1d — SPEC-103 Open Question 4, which CONTRADICTS the figure SPEC-103 was dispatched with: a failure-count runner at exactly 127 failures is refused as "could not be executed" and at 124 as "timed out" with no timeout — **SHIPPED 2026-11-15** (PR #153, squash 0d4fa69). The chosen-127 evidence residual is declared and MEASURED rather than left undisclosed; the synthesised-tag catch-all fails closed. Post-merge smoke showed 5 failures traced to the gate's own unpinned interpreter, not to this change — control reproduced them at pre-117 main; carried by ISSUE-118)_
- [x] ISSUE-118: Pin the blocking gates' interpreter — `verify_gates` runs bare `python3`, which on a dev machine drifted to an untested 3.14 and turns every ship red _(track: platform, P1, 1d — measured 2026-11-15 on ISSUE-117's post-merge smoke: 5 failures under the gate's `python3` 3.14.7 and 0 under the canonical `uv run --extra dev` 3.11.13, with the SAME 5 reproducing at pre-117 main, so the gate blocks legitimate work)_ **SHIPPED 2026-12-11 — PR #157, squash `96f8e81`.** Independently reviewed; the review's one High (a bare `.venv/` counting as a declaration, turning a PASS into a blocking FAIL on a non-project directory) was fixed with a measured control before merge. Residuals carried: ISSUE-123 (creation-time venv drift) and ISSUE-126 (the blocking surface outside `verify_gates.py` still shells bare `python3`).
- [ ] ISSUE-119: Decide route (e) — the RED gate's npm leg loses its scope to the project's own `test` script _(track: platform, P1, 1d — SPEC-114 route (e), disclosed by ISSUE-114 and left undecided: measured at npm 9.8.1 / node v18.18.0, four ordinary `scripts.test` shapes (`#`, `;`, `&&`, `|`) delete the forwarded scope entirely because npm appends to the script STRING, and with the npm leg's `no_run_codes = ()` / `attributes_failures = False` the resulting unscoped whole-suite run certifies RED off any standing failure — `"test": "jest #"` is a one-line bypass and `"jest | tee log"` does it by accident; both obvious closures ADD a refusal against ordinary pipelines, so declining with the measurement is a legitimate outcome; depends on 114)_
- [x] ISSUE-120: Stop the RED gate from refusing every test path that contains WHITESPACE — such a branch can never certify RED _(track: platform, P2, 0.5d — `_PYTEST_SUMMARY_RE`'s `(\S+)` truncates the nodeid at the first space, so a scoped `tests/my dir/test_dashfile.py` is never matched back and `_failed_test_files` returns empty; reproduced at the real consumer on both main @29b52ef and the ISSUE-114 branch, so pre-existing and general to whitespace in ANY scoped path rather than specific to ISSUE-114's dash route. Fails CLOSED but blocks legitimate work, which a declaration may never license; depends on 114)_ **SHIPPED 2026-12-11 — PR #165.** Reviewed **PASS**, including an independent judgement that the two rewritten ISSUE-114 tests are correct and no route-(c) defence was weakened. Its Mediums closed: the tests now discriminate the attributed PASS from the `_summary_section_suppressed` fallback, and a docstring that presented a real-consumer table for unit-seam tests is corrected. Two overclaims of mine were measured FALSE and reworded — `_blamed_test_files` kept the `(\\S+)` grab (printing `pytest blamed: tests/my`), and "can only ever REMOVE a PASS" is untrue under a forged summary line, which is inside SPEC-103's declined property and not introduced here.
- [ ] ISSUE-121: Validate the TYPE and the ENCODING of the paths `_existing` returns to the RED gate's scope _(track: platform, P3, 0.5d — two measured shapes in one ISSUE-048 function: `.exists()` admits a directory named `tests/test_link.py`, which ISSUE-114's `./` prefix makes pytest RECURSE into (measured scope expansion), contained today only incidentally by `_has_real_tests`' `IsADirectoryError`; and git's default C-quoting makes a non-ASCII test path arrive quoted, so the gate prints a FALSE `no test files found`. The same C-quoting is what makes newline/ESC output-forgery unreachable, so one mechanism carries two opposite consequences; depends on 114)_
- [ ] ISSUE-122: The RED gate injects a jest-specific `--passWithNoTests` into every npm run — on mocha that flag alone destroys the scope and certifies a RED off a run that tested nothing _(track: platform, P2, 1d — measured 2026-11-15 during ISSUE-114's rework: mocha 10.8.2 consumes the unrecognised flag and the positional behind it, falls back to its default `./test/` spec and reports `Error: No test files found`, so a run that executed ZERO tests certifies the TDD RED phase; dash-leading filenames are not required. A scope-ENFORCEMENT route in SPEC-114's sense but not one of SPEC-103's four, and `./`-prefixing does not touch it; depends on 114)_
- [ ] ISSUE-123: `uv` builds each checkout's `.venv` from whatever interpreter is newest at creation time, so three checkouts of one commit can test three different Pythons _(track: platform, P2, 1d — measured 2026-11-15 during ISSUE-118: main and one worktree at 3.11.13, a second worktree at 3.13.6, a series CI never exercises. ISSUE-118 removed the PATH dependency and ships VISIBILITY (every gate verdict prints its interpreter), which is a mitigation, not a closure. The obvious fix was measured WORSE and withdrawn: `.python-version` made CI's 3.12 job rebuild at 3.11 without the dev extra, so the coverage step died at exit 4 and the matrix collapsed to one series; depends on 118)_
- [x] ISSUE-124: Generate the plugin manifests' version from `VERSION` — `marketplace.json` has advertised 0.6.0 since the 0.7.0 release _(track: platform, P2, 0.5d — measured 2026-12-10: `VERSION` and `.claude-plugin/plugin.json` say 0.7.0 while `.claude-plugin/marketplace.json` says 0.6.0. Every release 0.3.0 through 0.6.0 bumped all three; the 0.7.0 bump `16151da` touched two and nothing checks they agree. Fix by GENERATING the derived fields from `VERSION`, not by linting them — a test that re-checks a recorded number is an issue generator; depends on none)_ **SHIPPED 2026-12-11 — PR #159.** TWO review rounds. Round 1 found a High: the regex span search matched a NESTED `version`, left both real fields stale and let `--check` certify the drift. Round 2 confirmed the closure and found three Mediums of the same shape (duplicate/aliasing key, unparseable marketplace, a write failure borrowing the DRIFT exit code) — all fixed, and the read-back is now verified through `json` rather than through the scanner that wrote the bytes.
- [ ] ISSUE-125: Detect a Board / Issue-Detail disagreement — the queue dispatches from the Detail sections, so a Board-only entry is invisible to it and a Detail-only entry is invisible to every human _(track: platform, P2, 0.5d — measured 2026-12-11 in both directions on scratchpad copies: `validate_issues.py` exits 0 and names the issue in NEITHER direction. Detail without a Board line still dispatches (ISSUE-122/123 shipped in that shape for weeks and the queue saw them); a Board line without a Detail section is omitted from the queue's roster entirely. Found by falsifying this session's own unmeasured claim that the Board drives dispatch; depends on none)_
- [x] ISSUE-126: Resolve the canonical interpreter in `verify_checkpoint.py` and `checkpoint.sh` too — ISSUE-118 fixed `verify_gates.py` and left 12 bare `python3` call sites, three of them blocking gates _(track: platform, P1, 1d — measured 2026-12-11 on main @`ee1623c` during the ISSUE-118 review: `verify_implement_red`, `verify_implement_test` and `verify_ship_smoke` all shell `python3 -m pytest` from PATH, and `checkpoint.sh:21` is `exec python3`. Live drift on this host: `tests/test_spec_gate.py` is 5 failed / 77 passed under `/opt/homebrew/bin/python3` (3.14.7) and 83 passed under the canonical 3.11.13 — which is the episode `docs/sprint_state.md` records as a post-merge smoke failure. ISSUE-118's provenance line does not cover these paths; depends on 118)_ **SHIPPED 2026-12-12 — PR #169.** Reviewed REWORK on three Highs, two of them introduced by the change itself: a failing post-merge smoke printed the PASS line (the mutant survived a 15-test control until an output assertion existed), the wrapper exec'd an unprobed candidate so a stub venv made every blocking checkpoint exit 0 with no output, and three project shapes `main` runs were REFUSED at `implement/red`. A declared environment's failure now DEGRADES to PATH with the reason stated; AC-4 is narrowed to the KIT's interpreter, with the reason recorded.
- [x] ISSUE-127: Report what the sprint queue could NOT dispatch — `DONE` is currently returned over work that never ran _(track: platform, P1, 0.5d — measured 2026-12-19 on a 35-issue product roster driven through the real queue: 10 iterations, 26 shipped, **9 never dispatched**, and the final verdict is `action: DONE` / `reason: "All issues are shipped, waiting, or dropped"` with no `stranded` and no `blocked` key. Two silent `continue`s in `compute_queues` cause it — `Manual: true` and an unresolved `Depends-On` — while the WATERMARK path already reports its equivalent as `stranded`/`unrostered` (ISSUE-068/069). This is restoring a symmetry, not inventing a control; depends on none)_
- [x] ISSUE-128: Lift the sprint's `Scope:` into the `## Meta` schema — the practice invented the field and the schema never caught up _(track: platform, P1, 0.5d — measured 2026-12-19: 8 of 12 historical sprints declare a `- Scope:` line, and every one of the last 9 does, while `templates/sprint_state.md` has no such field. It is unvalidated prose, so nothing can tell a drifted scope from a correct one. REPORT ONLY — the 4 sprints with no Scope all completed 100%, so refusing an absent one would block work that succeeded; depends on none)_ **SHIPPED 2026-12-20 — PR #172.** Reviewed REWORK on two Highs. The echoed scope could FORGE a bracketed sentinel into `reason` ahead of the genuine one (reproduced at the real CLI) because the parser was mirrored and `_truncate_value` — which exists for exactly this and names the attack in its own docstring — was not. And the no-refusal evidence rested on UNTRACKED archives, so it was red in CI; measured, every tracked archive declares a Scope, so there was no tracked real input at all. Both fixed, plus the sibling parser's line-separator refusal and a DISCLOSED+pinned fence residual.
- [x] ISSUE-129: Require a VERDICT on the sprint's declared scope at close — `Status: completed` currently means the loop ended, not that anything was achieved _(track: platform, P1, 1d — the durable carrier for the theme-level closure gap: ISSUE-081 is `Status: drop` and still left 5 live obligations, ~72% of open issues were spawned by other issues, and 10 issues have >=3 dependents, so `Depends-On` is acting as a de-facto epic with no way to close one. Needs ISSUE-127 first: a verdict on work the sprint cannot see it skipped would be false by construction; depends on ISSUE-127, ISSUE-128)_

### Doing

### Waiting

### Done
- [x] ISSUE-004: Sales pack file move + manifest schema _(track: platform, P1, 1d)_
- [x] ISSUE-005: README sync — reflect counts + positioning + post-sales-boundary layout + team-scale usage _(track: platform, P1, 1d)_
- [x] ISSUE-006: /spec skill — RFC pattern + Spec-Required metadata + non-sprint HOLD gate _(track: platform, P1, 1.5d)_
- [x] ISSUE-007: /implement spec gate — sprint auto-run + non-sprint HOLD + signal detection _(track: platform, P1, 1d)_
- [x] ISSUE-009: Install script --pack flag + merge_settings + tests _(track: platform, P1, 1.5d)_
- [x] ISSUE-010: Pilot Gate hardening — separate-context critic + auto-cycle + neutral observation + specificity check _(track: platform, P2, 1.5d)_
- [x] ISSUE-011: Kill WebFetch reference fabrication — image-grounded references only _(track: platform, P1, 0.5d)_
- [x] ISSUE-012: Reference Anchor tuning — 2-3 strong cues + 1 literal quote _(track: platform, P2, 0.5d)_
- [x] ISSUE-013: Consolidate ui-reviewer / design-auditor agents — sharpen role boundaries _(track: platform, P2, 1d)_
- [x] ISSUE-014: Verify Claude Code feature/version support matrix (spike) _(track: platform, P1, 0.5d)_
- [x] ISSUE-015: Adopt agent effort tiers + refresh model references _(track: platform, P2, 1d)_
- [x] ISSUE-016: Worktree/session lifecycle hooks — auto-freeze + run/ cleanup _(track: platform, P2, 1d)_
- [x] ISSUE-017: Migrate kit packaging to Claude Code plugin system (SPEC) _(track: platform, P1, 1.5d — spec)_
- [x] ISSUE-022: Plugin manifests + skill-hook path hygiene _(track: platform, P1, 1.5d)_
- [x] ISSUE-023: Resolve scripts/ root via ${CLAUDE_PLUGIN_ROOT} (closes #34 bug class) _(track: platform, P1, 1d)_
- [x] ISSUE-025: Model the sales pack as a dependent plugin (kit-sales → core) _(track: platform, P2, 1.5d)_
- [x] ISSUE-026: Plugin distribution (marketplace.json) + namespacing docs _(track: platform, P2, 1d)_
- [x] ISSUE-018: Over-engineering/simplicity review axis (ponytail benchmark) _(track: platform, P1, 1d)_
- [x] ISSUE-019: Decision-ladder preamble for implement developer subagent (ponytail benchmark) _(track: platform, P2, 0.5d)_
- [x] ISSUE-020: Tech-debt marker convention + harvester + review checkpoint (ponytail benchmark) _(track: platform, P2, 1d)_
- [x] ISSUE-021: PyYAML-dependent tests should skip cleanly when the dep is absent _(track: platform, P2, 0.5d)_
- [x] ISSUE-028: Remove lint enforcement from the kit (autoformat hook + linter configs) _(track: platform, P2, 0.5d)_
- [x] ISSUE-035: Plugin-resolved skill entry commands — make `scripts/` invocations work under plugin install _(track: platform, P1, 1d — done 2026-07-22: Kit Script Root preamble section rides CC's load-time `${CLAUDE_PLUGIN_ROOT}` text substitution; plugin-root allowlist patterns added; AUTO-GEN header moved below frontmatter (byte-0 rule — frontmatter was silently dropped for all 25 generated skills). Live-verified headless: checkpoint + kit_update_check execute via absolute prefix in a plugin-only project)_
- [x] ISSUE-027: Deprecate install_project.sh after plugin parity _(track: platform, P2, 1d — done 2026-07-22: all parity items live-verified. The WorktreeCreate probe exposed a creator-contract mismatch — docs say the hook must CREATE the worktree and print its path, so the kit's passive freeze hook was breaking native worktree creation; hook removed (platform-first), guard test added. Installer + install_packs/merge_settings removed with their tests; README/packs docs flipped plugin-first; grep-guard test blocks re-references. Deviations: validate_pack_manifest.py kept (pack-authoring lint), install_user.sh kept (user-scope statusline, not the project installer))_
- [x] ISSUE-001: Run telemetry MVP — JSONL trace from agent_state hook _(track: platform, P1, 0.5d minimal re-scope — done 2026-07-23: agent_state.py emits SHAPE-ONLY events (the old full-payload dump leaked tool inputs/file contents into the trace), with checkpoint pass/fail extraction + UserPromptSubmit turn counting; scripts/trace_query.py `summary` derives turns/tool-calls/failures/spawns/checkpoints/duration per session. **Baseline captured** (docs/baselines/2026-07-23-diagnose-baseline.md): headless /diagnose fixture run — 74s, 10 API turns, 6.8k in / 4.4k out / 262k cache-read, $1.01, and 0 checkpoints + 0 subagents actually exercised (harness bypassed — direct before-signal for 031/032). Full spec (flock guarantees, schema doc, lead-time query) stays follow-up)_
- [x] ISSUE-030: Remove agent model pins — default to `inherit` _(track: platform, P1, 0.5d — done 2026-07-23: all 33 core + 5 sales agents now inherit the session model (zero surviving pins); effort tiers stay as the per-agent knob. README agent table shows Effort instead of Model and documents the single-point deterministic pin (project `model` setting / `--model`) — the predictability guard. test_agent_effort.py rewritten: any future pin requires an adjacent `# pin:` rationale comment; xhigh valid under inherit (auto-fallback); matrix rows 2/3 updated)_
- [x] ISSUE-032: Move per-skill startup checks to a SessionStart hook + slim skill preambles _(track: platform, P2, 1d — done 2026-07-23: new session_start.py hook (plugin hooks.json + standalone snippet) runs kit_update_check + contributor-mode detection once per session, stdout injected into context — **live-verified under plugin install**. Preamble diet: dropped Kit Update Check / Contributor Mode / Self-Review, slimmed Behavioral Rules→Kit Rules, compressed Kit Script Root — **1385 → 618 total preamble lines (56% cut, AC ≥50%)** with a 700-line budget lint; kit_update_check dropped from 10 allowlists; orphan-reference guard test; matrix row 4e (SessionStart) added)_
- [x] ISSUE-031: Checkpoint diet — demote existence-check gates to advisory _(track: platform, P2, 1d — done 2026-07-23: 18 existence-style phases (implement issue/worktree/code/push/pr/registry, review checkout/push, generic worktree/push ×5 skills) now print `ADVISORY:` and exit 0 — report, self-correct, continue; 30 behavior gates (test/red/tests-written/test-quality, Figma suite, ship, uiux) stay hard-blocking. Skill text converted per-tier (18 blocks + intro rules in 8 skills + preamble pattern); checkpoint names/plumbing unchanged. **Predictability guard**: test_verify_checkpoint_contract.py enumerates the full 48-phase partition — any silent tier change is a build failure)_
- [x] ISSUE-029: Platform-first delegation of /review, /brainstorm, /bizanalysis to runtime skills _(track: platform, P2, 1.5d — done 2026-07-24: reconciled the hold branch (SPEC-018/019) onto current main rather than git-rebasing (issues.md/test/skill divergence too large). /review probes runtime via has_skill.py → primary path delegates correctness to /code-review + security to /security-review (per-dimension, mixed-mode) → synthesize_review_notes.py merges verbatim into the 2-section+Over-Engineering SSOT → review-merge-auditor (separate-context, refute-first) blocks on drops/downgrades/distortions; degraded path = reworked reviewer agent per dimension. /brainstorm + /bizanalysis delegate research to /deep-research (primary) or capture_source+validate_research_claim (degraded), synthesizer-auditor/research-auditor gate fabrication. 3 new auditor agents (inherit model per ISSUE-030 → roster 33→36). Reconciled with 030 (pins stripped), 031 (review checkout/push advisory + new synthesis-audit blocking gate), 032 (preamble auto-regen, kit_update_check allowlist dropped), 035 (plugin-root allowlists). synthesizer now always renders Over-Engineering. 106 delegation guard tests + telemetry_schema events. **Live-verified 2026-07-26**: `/code-review` fires and returns structured findings on a planted-bug diff — primary path confirmed exposed and working)_
- [x] ISSUE-033: Learning loop on Claude Code native memory — supersedes ISSUE-003 _(track: platform, P2, 1d — done 2026-07-24: /review Learning Extraction now records preventable patterns as **review lessons in Claude Code native memory** (topic file + MEMORY.md index, dedup-in-place, no RL-NNN/Frequency), replacing the never-used docs/review_lessons.md registry (retired; template + [RL-NNN] flow removed). Confirmed via claude-code-guide: memory dir `~/.claude/projects/<project>/memory/` (overridable `autoMemoryDirectory`), MEMORY.md auto-loads at session start, **but Task subagents get NO auto-recall** — so the 26 consuming agents + kickoff/sprint/implement/testgen skills were reworded to "apply recalled/injected review lessons", and /review injects relevant lessons into separate-context subagent prompts. README/docs/roadmap updated; test_integration flipped to assert the native convention + guard against re-wiring the legacy registry. **Live-verified 2026-07-26**: a headless session wrote a review lesson to the native memory dir + MEMORY.md index; a fresh session in the same project auto-recalled the index entry — write + main-session recall confirmed)_
- [x] ISSUE-034: Agent roster diet — consolidate thin persona agents _(track: platform, P2, 1d — done 2026-07-24: full classification found the audit's "~16 thin" over-counted — most "thin personas" are inline skills or sprint routing labels, not live orchestration hops. Absorbed the **4 genuinely-dead persona files** (diagnostician/migrator/refactorer/prd-writer — never Task-invoked, their skills have no Task at all) into their skills as "Execution Principles" grafts (root-cause discipline, one-major-bump migrations, behavior-preserving refactor, PRD completeness); roster 36→32; team-lead test-failure path rerouted to /diagnose. **Kept with rationale**: 3 auditors + reviewer/developer/architect/planner/uiux-developers (differentiated methodology / separate-context self-grading guard — the predictability guard), scan-family (real 4-pass per-domain pipeline; merging loses separate context), brainstormer/business-analyst (029 degraded-path research agents, freshly guard-tested). test_agent_effort roster+HEAVY, test_integration param lists/self-review/sprint-table + README/issues-header updated)_
- [x] ISSUE-002: Workflow eval gate MVP — LLM-as-judge for review_notes quality _(track: platform, P1, 1.5d — done 2026-07-26: `scripts/eval_review.py` runs a fresh `claude -p` judge over review_notes + the PR diff, scoring coverage/false-positive/actionability/traceability (rubric in `templates/review_eval_rubric.md`), emitting `docs/review_eval_<pr>.md`. Wired as a **non-blocking** step 8 in /ship — always exits 0; missed Critical/High or a dimension ≤2 → `concerns`, else `pass`. **No separate billing** (session auth, not ANTHROPIC_API_KEY); degraded-mode skips silently if the CLI/notes are absent. Determinism via `--runs N` (Critical/High Jaccard overlap; ≥80% is the floor — CLI has no temperature control). 17 unit tests cover rubric contract, verdict derivation (judge "pass" + missed High → concerns), determinism math, degraded mode, never-blocks-on-error, and the /ship wiring. Judge grades the platform /code-review-fed notes post-029, sidestepping self-grading. **Live-verified 2026-07-26**: the judge round-trip produced valid JSON and correctly caught a deliberately-missed SQL-injection (coverage 0, verdict `concerns`, missed Critical flagged with diff_ref) — rubric → parseable verdict confirmed end-to-end)_
- [x] ISSUE-046: Fix verify_checkpoint.py's 60s pytest timeout breaking the GREEN gate and hollowing the RED gate on 4-minute suites _(track: platform, P0, 0.5d — done 2026-08-11: test-phase subprocess timeouts (implement red/test, ship smoke; were hard-coded 60s/120s) now env-configurable via KIT_CHECKPOINT_TEST_TIMEOUT (seconds; default 600) through a _test_timeout() helper; RED-phase exit-124 reported as inconclusive FAIL instead of being mistaken for a failing suite; absorbed verify_ship_smoke full-suite + no-runner-fallback caps (reviewer-accepted scope). Squash-merged PR #54 @ c04b78b 2026-08-10; ship smoke initially blocked solely by the pre-filed ISSUE-047 verify_gates 120s unit-gate cap — retried post-ISSUE-047 on 2026-08-11: GATE PASS unit [blocking] 14.5s, smoke PASS; review 0 Critical/High, 6 Low; eval artifacts in docs/review_notes/ISSUE-046.md)_
- [x] ISSUE-047: Fix verify_gates.py hard-coded 120s unit-gate timeout (and sibling short caps) breaking blocking ship-smoke gates on multi-minute suites _(track: platform, P0, 0.5d — done 2026-08-11: env-configurable unit-gate timeout via KIT_CHECKPOINT_TEST_TIMEOUT (seconds; default 600) mirroring verify_checkpoint.py::_test_timeout, _run() timeout-mock contract (rc 124) preserved; absorbed test-isolation fix for two verify_implement_test tests whose unmocked gate-runner seam recursively spawned the full suite — the source of the false "~5-min suite" premise (true base ~21s). Squash-merged PR #56 @ b0d8bb3; post-merge smoke: GATE PASS unit [blocking] 14.6s, suite 1145 passed / 2 skipped ~11s; review 0 Critical/High/Medium, 6 Low; eval: pass)_
- [x] ISSUE-054: Brownfield design path — extract a design system from existing UI code so /uiux can extend instead of replace _(track: platform, P2, 1.5d — 2026-08-17 official-plugin comparison; no platform capability covers it)_
- [x] ISSUE-056: Promote the four model-executed verification sweeps to deterministic validators _(track: platform, P1, 1.5d — SPEC-055 / evolution audit finding 3; numbering note: 055 skipped — consumed by ad-hoc SPEC-055)_
- [x] ISSUE-057: Add script checkpoints to the five zero-checkpoint skills _(track: platform, P1, 1.5d — SPEC-055 / audit finding 2)_
- [x] ISSUE-058: Delegation idiom expansion — test execution _(track: platform, P2, 1d — SPEC-019 flagged candidate; SPEC-055 / audit roadmap 4)_
- [x] ISSUE-059: Deflate scaffolding residue — persona blocks, confidence-rating boilerplate, inline prompts _(track: platform, P2, 1d — SPEC-055 / audit roadmap 3a)_
- [x] ISSUE-060: Contract-convert the uiux triplet — strip craft tutorials, keep gates and anti-slop contracts _(track: platform, P1, 1.5d — SPEC-055 / audit roadmap 3b; depends on 056, 059)_
- [x] ISSUE-061: Consolidate the scan-*/greenfield sibling agent pairs behind an evidence-mode flag _(track: platform, P2, 1.5d — SPEC-055 / audit roadmap 5)_
- [x] ISSUE-062: Dissolve A-bucket conversational agents into their skill contracts _(track: platform, P2, 1d — SPEC-055 / audit roadmap 6)_
- [x] ISSUE-063: Fix verify_design_sweeps SPEC-056 contract deviations — multi-line CSS evasion, concatenated `all --json`, fail-open `all` without `--class` _(track: platform, P1, 0.5d — ISSUE-056 review triage, docs/review_notes/ISSUE-056.md; depends on 056)_
- [x] ISSUE-064: Harden verify_design_sweeps matcher edges — encoded/case tell variants, non-rendered quote placements, zero-screen vacuity, input containment _(track: platform, P2, 1d — ISSUE-056 review triage, adjacent Medium findings; depends on 063)_
- [x] ISSUE-065: Add provenance, freshness, and consume-once binding to the KIT_GATE_RESULTS_FILE delegation handoff _(track: platform, P1, 1d — ISSUE-058 review triage, unresolved High finding in docs/review_notes/ISSUE-058.md; activation precondition per SPEC-058 Open Questions / test-plan GAP-058a; depends on 058)_
- [x] ISSUE-066: Make the SPEC-019 primary path reachable inside /sprint — runtime review skills are uninvokable from sub-task context _(track: platform, P1, 1.5d — 2026-10 sprint retro: all 6 sprint reviews ran degraded; the flagship idiom is interactive-only today)_
- [x] ISSUE-067: Silent-skip instrumentation must announce itself — unify the telemetry emitter and announce its fallback paths _(track: platform, P1, 1d — 2026-10 sprint retro, premise corrected 2026-10-10: the eval gate did not skip — PR #92 (2a93d09) had removed it before the sprint, so zero review_eval artifacts meant "component absent", which still proved no-signal reads as all-clear; telemetry emits remain inconsistent (hand-appended JSONL vs silent no-op))_
- [x] ISSUE-068: Discovered issues must enter the sprint queue's visibility automatically _(track: platform, P1, 0.5d — 2026-10 sprint retro: 063/064/065 were invisible to sprint_queue until the orchestrator hand-added Issue Progress rows)_

### Drop
- [x] ISSUE-024: Move runtime state to ${CLAUDE_PLUGIN_DATA} — **dropped 2026-06-22** (premise invalid: PLUGIN_DATA is a single global dir, wrong for per-project/per-worktree state) _(track: platform, P2, 1d)_
- [x] ISSUE-003: Cumulative learning memory MVP — promote review_lessons to structured store — **dropped 2026-07-16** (superseded by ISSUE-033: CC native persistent memory replaces the patterns.jsonl + preamble-injection design; review_lessons.md never accumulated an entry) _(track: platform, P1, 1.5d)_
- [x] ISSUE-008: Virtual monorepo wrapper — polyrepo team support — **dropped 2026-07-26** (speculative until a real polyrepo team hits friction; building it now is YAGNI. The virtual-monorepo *layout* pattern stays documented for teams that want it — see the ISSUE-008 detail; only the code-level routing support is dropped. Re-open with a fresh number if a team actually requests it) _(track: platform, P2, 1.5d)_

---

## Issue Detail

### ISSUE-001: Run telemetry MVP — JSONL trace from agent_state hook

> **Deferred 2026-06-14.** Telemetry needs N>1 sprint usage to produce meaningful signal — at single-user sub-monthly cadence, the data is a diary not a statistic. Un-defer when (a) sprint usage produces ≥10 runs/week, OR (b) a felt diagnostic gap appears ("which agent fails most often?" can't be answered by feel), OR (c) ISSUE-002 / ISSUE-008 actually moves to doing and needs telemetry as a prerequisite.
> **Un-deferred 2026-07-21 (condition (b) met), re-scoped to a minimal baseline.** The 030–033 harness changes need a before/after measurement, which is exactly the diagnostic gap clause (b) describes. Minimal scope for this pass: per-run tokens, turn count, checkpoint failures, and user-intervention count — enough to compare a benchmark issue run before and after each harness change. Out (moved to follow-up): flock/PIPE_BUF concurrency guarantees, `docs/telemetry_schema.md`, and the full `trace_query.py` query set (lead-time only). **Definition of done for work-order purposes: the hook lands AND one benchmark-issue baseline run is captured before ISSUE-030 starts.**
> **Done 2026-07-23 (minimal scope).** Delivered: (1) `agent_state.py` now appends **shape-only** events to `.claude/run/events.jsonl` — the previous version dumped the full hook payload, which leaked tool inputs (file contents, commands) into the trace; the slim schema keeps ts/event/session_id/agent_type/tool_name plus checkpoint arg extraction (`--skill/--phase/--issue`) with pass/fail from PostToolUse(Failure), guaranteeing <4KB lines and zero PII. (2) `UserPromptSubmit` wired into both hook surfaces (plugin `hooks.json` + standalone `settings.snippet.json`) for turn counting. (3) `scripts/trace_query.py summary [--json]` — per-session turns, tool calls/failures, subagent spawns by type, checkpoint runs/failures by phase, wall-clock. Lead-time-per-issue replaced by session wall-clock as the baseline proxy (issue-id events don't exist yet — follow-up). Tokens are not hook-visible: recorded from `claude -p --output-format json` usage alongside the trace, documented in the baseline. (4) **Baseline captured**: `docs/baselines/2026-07-23-diagnose-baseline.md` with the exact re-run recipe. Headline finding: the headless /diagnose run **bypassed the harness** (0 checkpoints, 0 subagents) while carrying 262k cache-read tokens of skill/preamble context — the clearest before-signal yet for 031 (gates don't bind) and 032 (context cost without behavior shaping). ISSUE-030's subagent-pin effect is NOT exercised by this benchmark; measure it on a /review or /implement run.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- PRD-Ref: none (kit self-development; rationale in conversation 2026-05-30)
- Priority: P1
- Estimate: 0.5d (minimal re-scope 2026-07-21; original full spec was 1.5d)
- Status: done
- Owner:
- Branch: issue/ISSUE-001-telemetry-minimal
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
Every agent invocation, tool call, and skill phase emits a structured trace event to `.claude/runs/<run-id>.jsonl` (project-side, installed via install_project.sh — NOT in the `.claude-kit/` submodule source), enabling later metric extraction (lead time, retry rate, finding density) without touching agent prompts.

#### Scope (In/Out)
- In:
  - Extend `project/.claude/hooks/agent_state.py` to append JSONL trace events (agent_start, agent_end, tool_call, phase_transition).
  - New `scripts/trace_query.py` with basic queries: `lead-time <run-id>`, `agent-stats <run-id>`, `phase-histogram <run-id>`.
  - Trace schema documented in `docs/telemetry_schema.md`.
  - Unit tests for hook emission + query CLI.
- Out:
  - Dashboard / visualization (separate follow-up).
  - Cross-run aggregation / time-series DB (follow-up).
  - LLM-based event interpretation.

#### Acceptance Criteria (DoD — minimal re-scope; original full-spec ACs moved to follow-up)
- [x] Given any hooked session, when agents/tools run, then `.claude/run/events.jsonl` records SubagentStart/Stop, tool events, and UserPromptSubmit with `ts`/`session_id` — shape-only, no content fields. *(tests/test_run_telemetry.py)*
- [x] Given a trace, when `trace_query.py summary` runs, then per-session turns, tool calls/failures, subagent spawns, checkpoint runs/failures, and wall-clock are reported. *(session wall-clock stands in for lead-time in the minimal scope)*
- [x] Given the existing test suite, when run, then no existing test regresses; new hook tests cover emission + schema (PII-leak guard, checkpoint verdicts, CLI smoke).
- [x] Given ISSUE-030, when it starts, then a baseline run exists — `docs/baselines/2026-07-23-diagnose-baseline.md` (recipe + metrics + caveats).

#### Implementation Notes
- Reuse the existing `agent_state.py` hook plumbing — do not introduce a new hook surface.
- Append-safety under concurrent worktrees: POSIX `O_APPEND` only guarantees atomicity for writes ≤ `PIPE_BUF` (typically 4 KB on macOS/Linux). Cap each event payload to **< 4 KB** (schema validator enforces) **or** acquire `flock` on the run file before write. Document the chosen approach in `docs/telemetry_schema.md` and add a unit test that proves no line interleave under the chosen guarantee.
- Run-id = sprint start timestamp + short slug; surface it in `sprint_state.md` for cross-reference.
- Keep PII out of payloads — never log message bodies, only event shapes.

#### Tests
- [ ] Hook emits well-formed JSONL on agent start/end (unit).
- [ ] Concurrent worktrees writing to same run file do not corrupt lines (integration with 2 worktrees).
- [ ] `trace_query.py lead-time` returns correct value on a synthetic trace fixture.
- [ ] Schema validator rejects malformed events.

#### Rollback
Revert the hook patch and delete `scripts/trace_query.py` + `docs/telemetry_schema.md`. No data migration required since traces are append-only files.

---

### ISSUE-002: Workflow eval gate MVP — LLM-as-judge for review_notes quality

> **Deferred 2026-06-14.** Cluster D's role split (ISSUE-013) + Pilot Gate hardening (ISSUE-010) already raised reviewer signal quality through structural changes, not eval scoring. Eval gate adds ANTHROPIC_API_KEY dependency + token cost + self-grading loop risk (kit eval-ing kit's review). Un-defer when (a) a regression in review quality is felt and not explainable by the existing scope split, OR (b) a multi-reviewer setup needs an automated tie-break, OR (c) eval signal becomes the bottleneck blocking a downstream decision.
> **Design updated 2026-07-21 (no separate billing).** The judge runs via `claude -p` (headless CLI) on the user's existing Claude Code auth — NOT the Anthropic API. This removes the ANTHROPIC_API_KEY + `anthropic` SDK dependency and the separate-billing objection above; the remaining un-defer conditions stand. Recommended sequencing: after ISSUE-029, so the judge grades platform /code-review output rather than the kit grading its own review.
> **Done 2026-07-26.** Un-deferred once 029 landed (judge grades platform /code-review-fed notes, not the kit's own single-agent review — self-grading concern resolved). `scripts/eval_review.py`: I/O (gh pr diff, `claude -p`) split from pure functions (rubric load, verdict parse+derive, determinism overlap, report render) so the CLI path is thin and the logic is unit-tested without invoking the model. Rubric `templates/review_eval_rubric.md` (4 dimensions, JSON output contract). Verdict is **derived**, not trusted: a judge that returns "pass" while listing a missed Critical/High — or any dimension ≤2 — is normalized to `concerns`. Wired as non-blocking /ship step 8 (always exit 0; degraded-skip on missing CLI/notes; never fails the gate). Determinism `--runs N` = mean pairwise Jaccard overlap of Critical/High finding keys (≥80% floor; no temperature control on the CLI). 17 tests. **Live judge invocation not exercised in CI** (would call the model) — the report seeds ISSUE-033's memory layer schema as intended.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- PRD-Ref: none (kit self-development; rationale in conversation 2026-05-30)
- Priority: P1
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-002-eval-gate
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
A new `scripts/eval_review.py` runs an LLM-as-judge pass on a `review_notes.md` against the PR diff and emits a quality score + missed-finding list, wired into `/ship` as a non-blocking advisory.

#### Scope (In/Out)
- In:
  - `scripts/eval_review.py` that takes `(pr_number, review_notes_path)` and outputs a structured report (`docs/review_eval_<pr>.md`).
  - Rubric covering: critical/high finding coverage, false-positive rate, actionability, traceability to diff lines.
  - Wire as **non-blocking** advisory at the end of `skills/ship/SKILL.md` (warning only, never fails the gate).
  - Determinism check: re-run on the same input twice; report variance.
  - Unit tests for rubric parsing + advisory output formatting.
- Out:
  - Blocking enforcement (separate follow-up after we have baseline scores).
  - Eval for other artifacts (`design_audit.md`, `a11y_audit.md`) — follow-up issues.
  - Auto-improvement of `reviewer` agent prompt based on findings (follow-up).

#### Acceptance Criteria (DoD)
- [x] Given a PR with a known critical bug intentionally missed by the reviewer, when `eval_review.py` runs, then it flags the missed finding with severity + diff line reference. *(verdict derivation + missing-critical test; report renders severity + `diff_ref`)*
- [x] Given `/ship` runs on a PR, when complete, then the run log shows the eval advisory section (pass/concerns) without changing exit code. *(non-blocking step 8; always exit 0; wiring test)*
- [x] Given the same input run twice, when reports are compared, then critical/high findings overlap ≥80% (determinism floor documented). *(`--runs N` Jaccard overlap; floor in rubric + issue)*
- [x] Given `docs/review_eval_<pr>.md`, when read, then every concern cites a diff line range + rubric category. *(rubric output contract requires `diff_ref` + `rubric` on every entry; render includes them)*

#### Implementation Notes
- Judge invocation: `claude -p` headless with `--model` pinned and structured (JSON) output — a fresh process/context, so judge independence from the harness session holds without the API. **No separate billing**: never introduce an ANTHROPIC_API_KEY / `anthropic` SDK path (user decision 2026-07-21).
- Determinism caveat: the CLI exposes no temperature control, so the ≥80% overlap AC is the operative determinism floor — do not tighten it to exact-match.
- **Prerequisite + degraded mode**: requires the `claude` CLI on PATH with working auth. If missing, `/ship` prints a one-line warning (`eval skipped: claude CLI not available`) and **continues without blocking**. Never fail the ship gate on a missing eval dependency.
- Keep the rubric in `templates/review_eval_rubric.md` so it can be versioned and tuned without touching code.
- This eval is the seed for ISSUE-003's anti-pattern DB — design the report schema so memory layer can ingest it.

#### Tests
- [x] Rubric loader requires the 4 dimension headers, tolerates extra prose; rejects a truncated rubric.
- [x] "good review" fixture → pass; "missing critical" fixture → concerns with the flagged High + diff_ref.
- [x] Degraded mode: main() exits 0 with a warning when the CLI or notes are absent, and never blocks on a judge error.
- [x] Determinism harness: 2 mocked runs, overlap math correct; report renders the percentage.
- [x] /ship advisory wiring test (references eval_review.py, non-blocking, no-separate-billing).

#### Rollback
Remove the advisory block from `skills/ship/SKILL.md`, delete `scripts/eval_review.py` + `templates/review_eval_rubric.md`. No persistent state to clean up.

---

### ISSUE-003: Cumulative learning memory MVP — promote review_lessons to structured store

> **Dropped 2026-07-16 — superseded by ISSUE-033.** Claude Code shipped a native persistent memory directory; the patterns.jsonl + preamble-injection design below is obsolete, and `docs/review_lessons.md` never accumulated a single entry. Kept for design history.
> **Deferred 2026-06-14.** `docs/review_lessons.md` already exists as a markdown accumulation surface and `reviewer` reads it. Promoting to `patterns.jsonl` + preamble injection is a structure bet — the hypothesis is that structured-ness improves reviewer behavior, but the hypothesis is unverified. Also depends on ISSUE-002. Un-defer when (a) `review_lessons.md` grows past ~20 entries and contributors complain about navigating it, OR (b) preamble token budget for reviewer becomes a measured constraint, OR (c) a real pattern keeps recurring despite being in `review_lessons.md`, suggesting the markdown surface isn't getting consumed.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- PRD-Ref: none (kit self-development; rationale in conversation 2026-05-30)
- Priority: P1
- Estimate: 1.5d
- Status: drop (superseded by ISSUE-033, 2026-07-16)
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-002 (eval reports feed pattern extraction)

#### Goal
`docs/review_lessons.md` is replaced by a structured store (`.claude/memory/patterns.jsonl` + `docs/decision_log.md`) — same project-side location as ISSUE-001's traces, NOT inside the `.claude-kit/` submodule — that accumulates anti-patterns and architecture decisions across sprints, and `reviewer` + `planner` agents consume it as context.

#### Scope (In/Out)
- In:
  - Schema for two record types: `anti_pattern` (frequency, severity, last_seen, exemplar PRs) and `decision` (context, choice, trade-off, date).
  - `scripts/memory_promote.py` that scans `review_notes.md` + `review_eval_<pr>.md` outputs and promotes findings with Frequency ≥ 3 + Critical/High into `patterns.jsonl`.
  - Inject top-N relevant patterns into `reviewer` and `planner` agent context via a preamble hook (reuse `scripts/preambles.py`).
  - `decision_log.md` template + manual entry workflow (this MVP does not auto-extract decisions).
  - Tests for promotion thresholds + preamble injection.
- Out:
  - Per-codebase preference learning (functional vs OOP, etc.) — follow-up.
  - Semantic search over patterns (this MVP uses recency + frequency ranking).
  - Auto-extraction of decisions from PR descriptions (follow-up).
  - Migration of legacy `review_lessons.md` content — call it out in release notes, leave as-is.

#### Acceptance Criteria (DoD)
- [ ] Given 3+ `review_notes.md` files **from distinct PR numbers** with the same Critical finding category, when `memory_promote.py` runs, then `patterns.jsonl` contains exactly one consolidated `anti_pattern` record with frequency = 3 and exemplar PR list. Multiple findings in a single PR count as frequency = 1 for that PR.
- [ ] Given `patterns.jsonl` with ≥1 record, when `reviewer` agent runs on a new PR, then its preamble contains the top-N patterns (configurable, default N=5) selected by recency × frequency.
- [ ] Given `docs/decision_log.md`, when a new entry is appended manually, then format validator passes (date, context, choice, trade-off all present).
- [ ] Given a fresh repo with no memory, when agents run, then preamble injection degrades silently (no errors).

#### Implementation Notes
- Store path `.claude/memory/` is per-repo (project-side, populated by `install_project.sh`), gitignored by default (user can opt-in to commit). Document the trade-off in `README.md` memory section.
- **Frequency = distinct PR count**, not raw occurrence count. A single noisy PR repeating the same finding 5 times still contributes frequency 1 for that pattern. This prevents one bad PR from inflating rankings.
- Ranking function = `frequency × severity_weight × recency_decay` — keep it in one pure function so it's testable and tunable.
- Preamble injection must respect token budget — cap at ~500 tokens of memory context per agent.
- ISSUE-002's eval report is the highest-quality signal source; weight it higher than raw review_notes when promoting.

#### Tests
- [ ] Promotion threshold: 2 occurrences → not promoted, 3 → promoted, 3 with mixed severities → severity = max.
- [ ] Ranking function unit tests across edge cases (zero frequency, ancient last_seen).
- [ ] Preamble injection: agent context includes patterns when memory exists, omits cleanly when absent.
- [ ] Decision log validator rejects malformed entries.

#### Rollback
Delete `.claude-kit/memory/` and `scripts/memory_promote.py`; revert preamble hook changes. `review_lessons.md` is untouched so existing workflow continues.

---

### ISSUE-004: Sales pack file move + manifest schema
- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-004.md
- PRD-Ref: none (kit self-development; rationale in conversation 2026-05-30 — sales pack is off-thesis vs "trustworthy code / AI dev team control plane" positioning. Split from original ISSUE-004 — install script work is ISSUE-009.)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
Sales-domain agents, skills, and templates are physically relocated into a `packs/sales/` subtree with a manifest declaring contents and dependencies. **No install script change yet** — that is ISSUE-009. This issue is a pure relocation + schema definition so the boundary exists on disk and future install changes have a stable target.

#### Scope (In/Out)
- In:
  - Move sales agents (`account-researcher`, `champion-mapper`, `discovery-coach`, `meeting-synthesizer`, `proposal-writer`) under `packs/sales/agents/` via `git mv`.
  - Move sales skills (`account-brief`, `discovery-prep`, `followup`, `meeting-capture`, `proposal`) under `packs/sales/skills/` via `git mv`.
  - Move sales-only templates (`account_brief.md`, `discovery_plan.md`, `meeting_notes.md`, `proposal.md`, `sales_email_persona.md`, `sales_lessons.md`, `followup.md`) under `packs/sales/templates/` via `git mv`.
  - Write `packs/sales/manifest.yaml` listing the moved files with explicit paths (agents / skills / templates / optional settings.snippet.json) and a top-level `depends_on: [core]`.
  - Write `packs/sales/README.md` describing the pack purpose, which core skills it expects (`/prd`, `/kickoff`, `/issue`, `/sprint`), and that opt-in install is provided by ISSUE-009.
  - Write `packs/README.md` (root-level pack guide) documenting the manifest schema, the `depends_on` model, and the additive-only rule (packs never substitute core).
  - `scripts/validate_pack_manifest.py` — pure parser/validator with no install side effects. Validates: YAML well-formed, each listed file exists, `depends_on` references exist (only `core` for now), no duplicate entries across packs.
  - Unit tests for the manifest validator (4 cases: valid manifest, missing file, unknown dep, duplicate entry).
- Out:
  - `install_project.sh` / `install_user.sh` changes — ISSUE-009.
  - `merge_settings.py` extension — ISSUE-009.
  - README counts / Packs section in top-level README — ISSUE-005.
  - **Spin-off to a separate `claude-sales-kit` repo — deliberately not pursued.** This kit is a monorepo with install-time pack boundaries, not a transitional state toward multi-repo. Shared primitives (`/prd`, `/kickoff`, `/issue`, `/sprint`, hooks, templates, install scripts) are heavily reused by sales workflows; splitting them would require version-matrix management between repos and lose the ability to fix cross-cutting changes in a single PR. Revisit only if (a) sales evolves into a self-contained workflow that barely uses core, (b) audience/compliance forces a hard separation, or (c) release cadences diverge sharply.
  - Per-pack version pinning.
  - Deletion of sales code — this is a move, not a remove.

#### Acceptance Criteria (DoD)
- [ ] Given the repo, when `ls packs/sales/agents/ packs/sales/skills/ packs/sales/templates/` runs, then it shows exactly the moved entries listed above.
- [ ] Given `agents/` and `skills/` at the top level, when listed, then no sales-named entry remains there (move is complete, not duplicated).
- [ ] Given `packs/sales/manifest.yaml`, when `scripts/validate_pack_manifest.py` runs, then it exits 0 and prints the parsed file list.
- [ ] Given a manifest pointing to a nonexistent file, when validator runs, then it exits non-zero with the missing path named.
- [ ] Given a manifest with `depends_on: [nonexistent]`, when validator runs, then it exits non-zero naming the missing dep.
- [ ] Given `git log --follow packs/sales/agents/proposal-writer.md`, when run, then prior history at the old path is preserved.
- [ ] Given existing integration tests for agents/skills frontmatter, when run, then they still pass under the new layout (they should walk all directories, including `packs/`).

#### Implementation Notes
- Use `git mv` for every file so blame survives — never copy+delete.
- Manifest schema (documented in `packs/README.md`):
  ```yaml
  name: sales
  depends_on: [core]
  agents: [account-researcher.md, champion-mapper.md, ...]
  skills: [account-brief, discovery-prep, ...]
  templates: [account_brief.md, ...]
  settings_snippet: settings.snippet.json   # optional
  ```
- The validator is the single source of truth for the schema — ISSUE-009's install script imports/calls it rather than re-parsing.
- Status line (`cc-statusline.py`) and any other consumer that walks `agents/` must also walk `packs/*/agents/` after this move. Audit and fix in this issue (small grep job).
- Existing CONTRIBUTING.md and PRD docs may reference sales agents at the old path — grep and update.
- This issue does NOT touch the main README — ISSUE-005's job.

#### Tests
- [ ] Validator: valid manifest passes.
- [ ] Validator: missing file path fails with the path named.
- [ ] Validator: unknown `depends_on` fails with the missing dep named.
- [ ] Validator: duplicate entry across packs fails (future-proofing — for now sales is alone, but the rule should be active).
- [ ] Agent/skill frontmatter walker discovers entries under `packs/sales/`.
- [ ] `cc-statusline.py` runs without error when sales agents live under `packs/sales/`.

#### Rollback
`git revert` the move commit; the manifest validator and `packs/` directory become orphaned but inert. No installer behavior is changed yet (ISSUE-009 hadn't landed) so no user-facing regression.

---

### ISSUE-005: README sync — reflect actual counts + new positioning + post-sales-boundary layout
- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-005.md
- PRD-Ref: none (kit self-development; rationale in conversation 2026-05-30)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-004 (file move must land before counts and Packs section are accurate), ISSUE-009 (install flag must exist before Installation section can document `--pack`)

#### Goal
`README.md` accurately reflects the post-boundary kit: correct agent/skill counts, sharpened positioning ("trustworthy code in collaboration → AI dev team control plane"), brainstorm/bizanalysis demoted to optional pre-PRD, sales pack documented as an opt-in pack with its own install flag, and a new **Team-scale usage** section explaining how teams adopt the kit at monorepo and polyrepo scale.

#### Scope (In/Out)
- In:
  - Update opening tagline + "Why claude-kit?" to match the new positioning.
  - Replace stale counts ("33 agents / 22 skills") with current values after ISSUE-004 split (core count + sales pack count separately).
  - Add a "Packs" section explaining core (default) vs sales (opt-in via `--pack=sales`).
  - Update agent table and skill table to mark sales entries clearly (or move to a sub-table inside the Packs section).
  - Demote `/brainstorm` and `/bizanalysis` to an "Optional pre-PRD" sub-section (still listed, but golden path starts at `/prd`).
  - Add a brief "Roadmap" subsection referencing ISSUE-001/002/003/006/007 as the upcoming control plane + spec layer (telemetry → eval → memory → spec/release).
  - Update Installation section to document `--pack` flag.
  - Sync Decision Tree to match (sales workflows either removed from main tree or routed via opt-in pack note).
  - **Team-scale usage section** documenting two adoption patterns and the rationale for NOT introducing a separate "team layer":
    - **Pattern (a) Monorepo**: engineering teams put services under `services/<name>/` in one repo; sales teams put accounts under `accounts/<company>/` in one repo. The repo IS the team boundary; the kit installs once at the root.
    - **Pattern (b) Virtual monorepo wrapper** (polyrepo teams): a top-level wrapper directory contains `.claude-kit/` + shared state (`issues.md`, `sprint_state.md`, `STATUS.md`) at its root, and each git repo lives as an immediate subdir (`auth-service/`, `gateway-service/`, ...). Per-service work routes to the right subdir; the wrapper itself is also a git repo with the service subdirs in `.gitignore`. Cross-reference ISSUE-008 for the code-level support.
    - **Why no separate "team layer"**: an additional layer would raise onboarding cost (more concepts, more install steps) without adding capability the subdirectory pattern doesn't already provide. The existing core+sales additive model + the wrapper pattern cover both adoption shapes. Document this explicitly so future contributors don't re-propose a "team pack".
- Out:
  - CONTRIBUTING.md rewrite (separate follow-up).
  - Translated versions / docs site.
  - Logo / branding refresh.
  - Sales pack's own README (lives in `packs/sales/README.md`, handled in ISSUE-004).

#### Acceptance Criteria (DoD)
- [ ] Given the updated README, when agent/skill counts are checked against `ls agents/ skills/` (excluding `packs/`), then the numbers match exactly.
- [ ] Given the README, when the opening section is read, then the words "trustworthy" and "control plane" (or Korean equivalents if bilingual) appear in the positioning paragraph.
- [ ] Given the Decision Tree, when followed top-to-bottom, then no sales-specific entry appears in the default engineering path; sales appears only under an explicit "Sales pack (opt-in)" branch.
- [ ] Given the Installation section, when read, then `--pack=core|sales|all` is documented with examples.
- [ ] Given the Roadmap section, when read, then it references ISSUE-001/002/003/006/007 without committing to dates.
- [ ] Given the Team-scale usage section, when read, then both patterns (monorepo, virtual monorepo wrapper) are shown with concrete directory examples, and the rationale for not adding a "team layer" is stated.

#### Implementation Notes
- Do not rewrite from scratch — surgical edits to preserve existing structure that already works (Core Use Cases, Workflow, Skill Orchestration sections).
- Counts: when ISSUE-004 lands, run `ls agents/ skills/ packs/sales/agents/ packs/sales/skills/` and use those numbers literally. Avoid hand-counting.
- "Roadmap" subsection should be 3 bullets max — telemetry / eval / memory, one sentence each. Link to the issue IDs, not to dates.
- Keep `docs/PRD_agent_system_v0.md` reference in Project Structure — that's a kit-internal PRD and stays.
- Verify badge counts at top of README (e.g., "530 tests passing") — re-run `pytest` and update if stale.

#### Tests
- [ ] Markdown link checker: no broken internal links in README after edit.
- [ ] Count assertion script: parses the README's claimed counts and compares to filesystem; fails if mismatch (consider adding as a CI check).
- [ ] Manual smoke: read the README top-to-bottom as a new user; confirm the engineering golden path is obvious within the first screenful.

#### Rollback
`git revert` the README commit. No code or config depends on README content, so revert is purely cosmetic.

---

### ISSUE-006: /spec skill — RFC pattern + Spec-Required metadata + non-sprint HOLD gate
- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-006.md
- PRD-Ref: none (kit self-development; rationale in conversation 2026-06-13 — tech spec layer between PRD and implement for cross-team features)
- Priority: P1
- Estimate: 1.5d
- Status: done
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
A new `/spec` skill writes `docs/specs/SPEC-NNN.md` (Problem / Options ≥2 / Trade-offs / Decision / Migration / Rollback / Open Questions) for features flagged `Spec-Required: true`. Adds the metadata fields to the issue template, the conventions exception (2 PRs non-sprint vs 1 bundled PR sprint), and a non-sprint HOLD gate when invoked standalone without a SPEC for a required issue.

#### Scope (In/Out)
- In:
  - New `skills/spec/SKILL.md` reading the target issue from `issues.md` plus relevant context (`docs/architecture.md`, `docs/ux_spec.md`, related code via grep) and producing a SPEC document.
  - `templates/spec.md` with required sections: Problem / Options (≥2 named, each with measurable trade-off statements like "+20% write latency, -1 service dependency") / Decision / Trade-offs accepted / Migration / Rollback / Open Questions.
  - Issue template additions: `Spec-Required: true | false` (default false), `Spec: <path | none>`.
  - `scripts/validate_issues.py` enforces: if `Spec-Required: true` AND issue Status in `{doing, waiting, done}`, then `Spec:` must reference an existing file.
  - `/spec ISSUE-NNN` standalone invocation: if SPEC exists, refuses without `--rewrite`; with `--rewrite`, regenerates.
  - `/spec` with no arg: creates `docs/specs/SPEC-NNN.md` with auto-incremented number, no issue linkage.
  - Conventions block in `issues.md` documents the 2-PR-non-sprint / 1-PR-sprint exception.
  - Branch convention recorded: spec PR uses `issue/ISSUE-NNN-spec`, impl PR uses `issue/ISSUE-NNN`.
  - Unit tests for spec template renderer + `validate_issues.py` Spec-Required enforcement.
- Out:
  - `/implement` spec gate logic — ISSUE-007.
  - Auto-detection of "should this issue be Spec-Required" — ISSUE-007.
  - Spec-on-spec (RFC of RFC) recursion.
  - Backfilling SPECs for already-merged issues.

#### Acceptance Criteria (DoD)
- [ ] Given an issue with `Spec-Required: true` and no SPEC file, when user runs `/spec ISSUE-NNN`, then `docs/specs/SPEC-NNN.md` is written with all required sections, ≥2 named options, and each option carries an explicit measurable trade-off line.
- [ ] Given a SPEC already exists, when `/spec ISSUE-NNN` runs again without `--rewrite`, then the skill refuses with a message naming the existing file and the `--rewrite` flag; with `--rewrite` it proceeds.
- [ ] Given `/spec` with no argument, when run, then a SPEC with auto-incremented number is written and no issue field is mutated.
- [ ] Given an issue is `done` with `Spec-Required: true` but `Spec: none`, when `validate_issues.py` runs, then it exits non-zero with a clear error naming the issue.
- [ ] Given the `issues.md` conventions block, when read, then the 2-PR exception for non-sprint Spec-Required issues and the branch naming rule are documented.

#### Implementation Notes
- SPEC numbering matches the issue when linked (SPEC-007 ↔ ISSUE-007); ad-hoc SPECs use their own monotonic `SPEC-` counter independent of issues.
- The template renderer MUST reject options that lack a measurable trade-off statement (heuristic: at least one numeric or "+/-" comparator in the trade-off line). This is the slop-prevention guarantee that keeps SPECs useful.
- The skill must NOT modify any file beyond the SPEC itself and the target issue's metadata (to set `Spec:`).
- When sprint mode auto-runs `/spec` (per ISSUE-007), the commit message must be `docs(spec): SPEC-NNN — <decision summary>` so the bundled PR's history is readable.
- `/review` reads SPEC when present and adds a "Spec compliance" section to `review_notes.md` (this hook lives here, not in ISSUE-007, so review behavior follows the skill even without the implement gate).

#### Tests
- [ ] Template renders fully when all input fields present.
- [ ] Template renderer rejects an options list with fewer than 2 entries.
- [ ] Template renderer rejects an option missing a measurable trade-off line.
- [ ] `validate_issues.py`: `Spec-Required: true` + `done` + `Spec: none` → fail.
- [ ] `validate_issues.py`: `Spec-Required: true` + `doing` + `Spec: docs/specs/SPEC-007.md` (exists) → pass.
- [ ] `/spec` with no argument: produces auto-numbered SPEC.
- [ ] `/spec ISSUE-NNN` against existing SPEC: refuses; with `--rewrite`: proceeds.

#### Rollback
Delete `skills/spec/`, `templates/spec.md`, revert `validate_issues.py` and `issues.md` conventions changes. Existing SPECs under `docs/specs/` remain on disk (harmless) but are no longer enforced.

---

### ISSUE-007: /implement spec gate — sprint auto-run + non-sprint HOLD + signal detection
- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-007.md
- PRD-Ref: none (kit self-development; rationale in conversation 2026-06-13 — decision table for sprint vs non-sprint Spec-Required handling)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-006

#### Goal
`/implement ISSUE-NNN` gates on the issue's `Spec-Required` field. In sprint mode, missing SPEC for a required issue triggers auto-run of `/spec` then continues (single bundled PR). In non-sprint mode, the same condition triggers a 3-way HOLD prompt. Signal-based recommendations (API/schema/migration keywords, estimate-at-cap, new dep) surface but never auto-block.

#### Scope (In/Out)
- In:
  - `/implement` Phase 0 (pre-context) gate logic implementing the full decision table from conversation 2026-06-13.
  - Mode detection: sprint mode = env `KIT_SPRINT_MODE=1` (set by `/sprint` before invoking `/implement`); otherwise non-sprint.
  - Signal scanner: regex/keyword detection on issue body for `api`, `schema`, `migration`, `breaking`, `protocol`, `데이터모델`, new-dependency mentions (`add`, `new package`, etc.); plus estimate-equals-cap (`Estimate: 1.5d`).
  - Sprint auto-mode: when `Spec-Required: true` and SPEC missing, invoke `/spec ISSUE-NNN` inline on the same branch, then continue with `/implement`. Single PR carries both the SPEC commit (`docs(spec): SPEC-NNN — ...`) and the impl commits.
  - Non-sprint HOLD: present a 3-way choice via `AskUserQuestion` — (1) run `/spec` now and resume; (2) flip `Spec-Required` to false with a recorded reason; (3) cancel.
  - `--skip-spec-gate` CLI flag bypasses both gates in any mode and emits a `spec_gate_bypassed` telemetry event (uses ISSUE-001 schema).
  - Telemetry events added: `spec_gate_triggered`, `spec_gate_hold`, `spec_gate_auto_ran`, `spec_gate_bypassed` — documented in `docs/telemetry_schema.md`.
  - Unit tests covering every row in the decision table.
- Out:
  - `/spec` skill itself — ISSUE-006.
  - Auto-mutation of `Spec-Required` based on signals (signals only recommend; they never write to the field unless the user picks option 2 in the HOLD).
  - Bundling spec + impl in non-sprint mode (non-sprint deliberately keeps the 2-PR pattern).

#### Acceptance Criteria (DoD)
- [ ] Given sprint mode (`KIT_SPRINT_MODE=1`) + `Spec-Required: true` + no SPEC, when `/implement` runs, then `/spec` is invoked first on the same branch, SPEC-NNN.md is created, and `/implement` continues without user prompt.
- [ ] Given non-sprint mode + same inputs, when `/implement` runs, then it HOLDs with a 3-way prompt. On (1) it runs `/spec` then resumes; on (2) it sets `Spec-Required: false` with the recorded reason in issue notes; on (3) it exits cleanly.
- [ ] Given `Spec-Required: false` + ≥1 signal detected + sprint mode, when `/implement` runs, then a recommendation event is logged to telemetry and execution proceeds without prompting.
- [ ] Given `Spec-Required: false` + ≥1 signal detected + non-sprint mode, when `/implement` runs, then the user is prompted (no default) and the choice is recorded.
- [ ] Given `--skip-spec-gate` in any mode, when `/implement` runs, then both gates are bypassed and a `spec_gate_bypassed` telemetry event is emitted.
- [ ] Given the decision table, when the test suite runs, then every row has a passing test.

#### Implementation Notes
- `KIT_SPRINT_MODE` is set by the `/sprint` skill (single-line export before invoking implement). Document in `skills/sprint/SKILL.md`.
- The HOLD prompt must use `AskUserQuestion`-style structured choice — do not parse free text.
- Sprint auto-run commit sequence: `docs(spec): SPEC-NNN — <decision summary>` (from `/spec`) → impl commits (from `/implement`). PR description must include a SPEC excerpt at the top.
- `/review` (from ISSUE-006) reads SPEC and adds "Spec compliance" findings; this issue does NOT modify `/review`.
- Signal scanner returns a list of `{signal, evidence}` pairs — the recommendation log includes this list verbatim so users can see WHY a spec was recommended.

#### Tests
- [ ] Decision table coverage: one test per row.
- [ ] Sprint auto-run produces a single PR with both spec commit and impl commits in correct order.
- [ ] Non-sprint HOLD: simulate user choices (1, 2, 3) and verify the resulting state transitions and on-disk effects.
- [ ] Signal scanner unit tests: api / schema / migration / breaking / protocol / cap-estimate / new-dep.
- [ ] `--skip-spec-gate` emits the bypass event regardless of mode.
- [ ] No prompt fires when `Spec-Required: false` and no signal hits.

#### Rollback
Revert `/implement` gate logic; the signal scanner and `--skip-spec-gate` flag become inert. `/spec` skill (ISSUE-006) continues to work standalone. No issue-metadata migration needed since `Spec-Required` defaults to false.

---

### ISSUE-008: Virtual monorepo wrapper — polyrepo team support

> **Deferred 2026-06-14.** Already gated on ISSUE-001 telemetry, which itself is now deferred. The wrapper pattern is **documented** in README's Team-scale usage section (ISSUE-005) — users who want it today can adopt the pattern manually without code support. Un-defer when (a) a real polyrepo team adopts the kit and surfaces friction with the manual pattern, OR (b) ISSUE-001 lands and produces signal showing polyrepo path-resolution errors.
> **Dropped 2026-07-26.** Building code-level polyrepo routing before any team hits friction is YAGNI — the manual virtual-monorepo *layout* (documented below + in README) is enough for anyone who wants it today, and ISSUE-001 landed without producing a single polyrepo path-resolution error. The design notes below stay as a reference for a future re-open (fresh number) if a real team requests it.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- PRD-Ref: none (kit self-development; rationale in conversation 2026-05-30 — polyrepo team friction; deferred until measured)
- Priority: P2
- Estimate: 1.5d
- Status: drop (2026-07-26 — YAGNI; manual layout suffices; re-open with a fresh number on real demand)
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-001 (telemetry signal needed before justifying this work)

#### Goal
Polyrepo teams can wrap multiple independent git repos in a top-level "virtual monorepo" directory that holds shared kit state (`issues.md`, `sprint_state.md`, `STATUS.md`) and the `.claude-kit/` installation at the wrapper root. Each service subdir stays an independent git repo. Per-service work routes to the right subdir automatically.

#### Scope (In/Out)
- In:
  - "Wrapper root" detection concept: walk upward from `pwd` to find the closest ancestor containing `.claude-kit/`. If that ancestor is distinct from `git rev-parse --show-toplevel`, it is the wrapper root; otherwise the layout is a normal single repo and wrapper-aware code falls back transparently.
  - Issue template field `Target-Service: <subdir-name | none>` (default none = single-repo behavior).
  - `scripts/worktree.sh` `--service <name>` flag: when set, the worktree is created at `<wrapper-root>/<service>/.worktrees/issue-NNN/` against that service's git repo; `gh pr create` runs in that service repo.
  - `scripts/list_services.sh`: enumerates wrapper-root immediate subdirs that contain `.git/` and prints their names.
  - `scripts/flock_edit.sh` corrected to lock files at wrapper root (issues.md, sprint_state.md, STATUS.md) regardless of which service subdir `pwd` is in.
  - `docs/wrapper_usage.md` documenting the structure with the `~/work/my-team/` example tree and the wrapper's own `.gitignore` rules (service subdirs ignored, kit state tracked).
- Out:
  - Auto-creating service git repos (user does this manually).
  - Cross-service git operations (each service PR is independent).
  - Migrating an existing monorepo into wrapper form.
  - Wrapper-level CI orchestration (out of scope for this MVP).

#### Acceptance Criteria (DoD)
- [ ] Given a wrapper-root layout with 3 service subdirs each holding `.git/`, when `scripts/list_services.sh` runs, then it lists exactly those 3 services and skips non-repo subdirs.
- [ ] Given ISSUE-NNN with `Target-Service: auth-service`, when `/implement` runs in wrapper mode, then the worktree is created at `<wrapper-root>/auth-service/.worktrees/issue-NNN/` and `gh pr create` is invoked in that service's repo.
- [ ] Given two concurrent `/implement` calls editing `issues.md` from different service subdirs, when both complete, then `issues.md` at the wrapper root contains both edits (flock at wrapper root, not at service-repo toplevel).
- [ ] Given a non-wrapper layout (`.claude-kit/` parent equals `git rev-parse --show-toplevel`), when wrapper-aware scripts run, then they fall back to today's single-repo behavior with no errors.
- [ ] Given `docs/wrapper_usage.md`, when read, then the directory example, the `.gitignore` rules, and the per-service work routing flow are all present.

#### Implementation Notes
- Wrapper-root detection lives in a single helper (`scripts/find_wrapper_root.sh` or Python equivalent) so every consumer uses the same logic. Tests live alongside.
- `Target-Service:` field default = none → routing helpers no-op → single-repo behavior preserved.
- This issue is **P2 and gated**: do not pick up until ISSUE-001 telemetry shows real polyrepo friction (e.g., a meaningful number of `flock` resolution errors or path mismatches from polyrepo users).
- Do NOT introduce a "team layer" concept — the wrapper directory is itself the team boundary; adding another abstraction would add onboarding cost without capability gain (rationale documented in ISSUE-005's Team-scale usage section).

#### Tests
- [ ] Wrapper-root detection: nested layout returns wrapper root; flat layout returns git toplevel; mixed cases handled.
- [ ] `list_services.sh`: skips subdirs without `.git/`; finds direct-child `.git/` dirs; ignores `.worktrees/` and similar.
- [ ] `worktree.sh --service`: worktree path correct; worktree registered in correct service repo.
- [ ] `flock_edit.sh`: lock file path resolves to wrapper root when running from a service subdir.
- [ ] Single-repo fallback: existing single-repo tests pass unchanged.

#### Rollback
Revert wrapper-root detection across scripts. `Target-Service:` becomes vestigial metadata that downstream code ignores. No file moves or data migrations are required.

---

### ISSUE-009: Install script --pack flag + merge_settings + tests
- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-009.md
- PRD-Ref: none (kit self-development; split from original ISSUE-004 — installer behavior layer on top of ISSUE-004's file move)
- Priority: P1
- Estimate: 1.5d
- Status: done
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-004

#### Goal
`install_project.sh` and `install_user.sh` gain a `--pack=<core|sales|all>` flag (default `core`). They read each `packs/<name>/manifest.yaml` (using ISSUE-004's validator), enforce `depends_on`, and copy only the manifest-listed files. `merge_settings.py` merges pack-scoped `settings.snippet.json` after core's in a documented order. A migration note is printed when a legacy top-level sales path is detected.

#### Scope (In/Out)
- In:
  - `--pack=<name>` flag with values `core` | `sales` | `all` (extensible). Default `core`. Multiple `--pack` flags allowed but de-duplicated; selecting any non-core pack always includes core (because every pack has `depends_on: [core]`).
  - Install flow ordering: core first, then non-core packs in alphabetical order (deterministic). Settings overlay follows the same order.
  - `merge_settings.py` extended to merge `packs/<name>/settings.snippet.json` if present, with pack values **overriding** core values on key collision. Override policy documented in `packs/README.md`.
  - Error paths:
    - Unknown pack name → list available packs and exit non-zero.
    - Unsatisfied `depends_on` → name the missing dep and exit non-zero.
    - Manifest entry pointing at a missing file → name the path and exit non-zero (delegates to ISSUE-004 validator).
  - Re-install migration note: when a sales-named agent or skill is found at the legacy top-level path (`agents/account-researcher.md` etc.), print a one-line note telling the user to delete the old file (do NOT auto-delete).
  - Telemetry hook (uses ISSUE-001 schema): emit `install_pack` event per pack installed so adoption can be measured.
  - Integration tests over a tmpdir: default (no flag), `--pack=sales`, `--pack=all`, `--pack=unknown`, depends_on failure, settings collision, settings non-collision, legacy-path migration note.
- Out:
  - Pack uninstall (follow-up).
  - Per-pack version pinning.
  - Mid-session pack switching.
  - File moves themselves (ISSUE-004 owns this).
  - Top-level README updates (ISSUE-005).

#### Acceptance Criteria (DoD)
- [ ] Given a fresh tmpdir, when `bash install_project.sh` (no flag) runs, then `.claude/agents/` and `.claude/skills/` contain core entries only.
- [ ] Given `--pack=sales`, when run, then `.claude/` contains both core entries AND every sales pack entry listed in `packs/sales/manifest.yaml`.
- [ ] Given `--pack=all`, when run, then `.claude/` contains the union of every declared pack.
- [ ] Given `--pack=unknown`, when run, then the script exits non-zero and the error message lists the available packs.
- [ ] Given a manifest with `depends_on: [nonexistent]`, when install runs, then it exits non-zero and names the missing dep.
- [ ] Given core and sales each declaring an overlapping settings key, when `merge_settings.py` runs after install, then the merged settings file shows the pack value (sales) winning, and `packs/README.md` documents that this is the rule.
- [ ] Given a tmpdir with a legacy `agents/account-researcher.md` present, when install runs with default flag, then a one-line migration note is printed naming the legacy path; the file is NOT auto-deleted.
- [ ] Given the test suite, when run, then every existing test passes and every new install-flag test case passes.

#### Implementation Notes
- Use a tiny Python YAML parser (PyYAML — already an acceptable dep in the kit) rather than shelling out to `yq` to keep the install path dependency-light on fresh machines.
- Reuse ISSUE-004's `scripts/validate_pack_manifest.py` from the installer rather than re-implementing parsing.
- Symmetric handling in `install_user.sh` only if a user-level sales asset turns up during impl; otherwise document that user-level installs are core-only for now.
- The install_pack telemetry event lets ISSUE-001 measure adoption — without it we cannot prioritize future packs based on data.

#### Tests
- [ ] Default flag → core only, sales paths absent.
- [ ] `--pack=sales` → core + sales together (dependency satisfied).
- [ ] `--pack=all` → union of all declared packs.
- [ ] `--pack=unknown` → exits non-zero with usable error.
- [ ] Unsatisfied `depends_on` → exits non-zero, names missing dep.
- [ ] `merge_settings`: colliding keys → pack value wins, documented behavior.
- [ ] `merge_settings`: non-colliding keys → both present in output.
- [ ] Legacy-path migration note printed when `agents/account-researcher.md` exists at top level.
- [ ] `install_pack` telemetry event emitted for each pack installed.

#### Rollback
Revert install script changes. Old default ("install everything") was already replaced once by ISSUE-004's file move (no top-level sales files remain), so reverting THIS issue's installer changes simply makes the installer ignore packs entirely — a no-op for core, and sales becomes uninstalled but the files still exist under `packs/sales/`. Re-running with the reverted installer is safe.

---

### ISSUE-010: Pilot Gate hardening — separate-context critic + auto-cycle + neutral observation + specificity check
- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-010.md
- PRD-Ref: none (kit self-development; rationale in conversation 2026-06-13 — Phase 5A self-critique has sycophancy + leading-question + closed-loop + missing-specificity defects identified by external reviewer)
- Priority: P2
- Estimate: 1.5d
- Status: done
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: none (relies on `design-auditor` name, which ISSUE-013 explicitly preserves)

#### Goal
Phase 5A pilot critique is rebuilt to (1) precede judgment with a neutral observation pass, (2) run the visual critique in a **separate-context** `design-auditor` Task invocation, (3) add a product-specificity check requiring ≥3 details uniquely meaningful to this product/domain/user, and (4) enforce up to 3 automatic critique→patch→re-render cycles before the user gate fires.

#### Scope (In/Out)
- In:
  - Phase 5A Step 2 rewritten with 4 sub-steps:
    - **Step 2.0 — Neutral observation**: critic agent describes 5 visible facts from each pilot PNG **without referencing the design philosophy, signature move, aesthetic name, or archetype**. Output: `observations.md` per pilot. Banned vocabulary listed inline in the prompt.
    - **Step 2.1 — Separate-context critique**: invoke `design-auditor` via the Task tool (`subagent_type: design-auditor`) with the PNG + observations as input. The auditor does NOT inherit the generator's context. Returns a scored critique with evidence citing specific observations.
    - **Step 2.2 — Specificity check**: critique agent answers: "Name 3 details in this screen that ONLY make sense for THIS specific product/domain/user. Generic UI primitives don't count. If 0–1 → FAIL." Domain artifacts qualify (e.g., the literal_quote from ISSUE-012, domain-specific units, real entity names).
    - **Step 2.3 — Auto-correction cycle**: if any critique dimension fails OR specificity FAILs, the generator patches at the correct level (philosophy/tokens/CSS), re-renders, and the loop repeats. **Hard cap N=3 cycles.** After cycle 3, surface to the user with the cycle-by-cycle history.
  - Skill doc (`skills/uiux/SKILL.md`) updated Phase 5A section to reflect the 4 sub-steps; same change propagated to mobile and desktop variants.
  - Telemetry events (uses ISSUE-001 schema): `pilot_observation`, `pilot_critique`, `pilot_specificity`, `pilot_cycle_n`, `pilot_user_gate`, `pilot_degraded` (no-backend fallback).
  - **No-backend degraded mode**: if `screenshot_pilot.py` cannot capture, fall back to text-only critique reading the HTML source, with a `pilot_degraded` telemetry tag. **Never silently skip** the critique step.
  - Unit tests per sub-step prompt contract + cycle counter + degraded mode.
- Out:
  - Multi-direction parallel pilots (issue #1 in critique — deliberately deferred; reviewer's strongest call but conflicts with prior decision).
  - Token extraction inversion (issue #6 in critique — separate refactor scope).
  - Reference Anchor changes (ISSUE-012).
  - WebFetch correctness (ISSUE-011).

#### Acceptance Criteria (DoD)
- [ ] Given a pilot PNG, when Step 2.0 runs, then `observations.md` contains 5 facts and the banned-vocabulary lint (no `signature`, `aesthetic`, `archetype`, `philosophy` tokens) passes.
- [ ] Given observations + PNG, when Step 2.1 runs, then a Task invocation with `subagent_type: design-auditor` returns a structured critique; the critique's evidence field references at least one observation by index.
- [ ] Given Step 2.2, when the critique agent runs the specificity check, then it returns either exactly 3+ named product-specific details OR an explicit FAIL with a reason; never a vague pass.
- [ ] Given a failing critique on cycle 1, when Step 2.3 runs, then a patch is applied at one of {philosophy, tokens, CSS}, the pilot re-renders, and re-critiques. The cycle counter increments and stops at N=3.
- [ ] Given 3 cycles all failing, when the user gate fires, then the user sees the cycle history (what was tried each cycle and what still fails).
- [ ] Given no screenshot backend, when Phase 5A runs, then text-only critique runs with `pilot_degraded` telemetry tag — never a silent skip.
- [ ] Given existing Phase 5B tests, when run, then none regresses.

#### Implementation Notes
- The separate-context critic must be a real Task invocation — NOT an inline sub-prompt sharing the conversation. The `design-auditor` agent file already exists; ISSUE-013 sharpens its role but preserves the name.
- Step 2.0 prompt must explicitly list banned vocabulary; a simple regex post-check catches violations.
- Specificity FAIL: 0 or 1 named details = FAIL. Naming must be concrete (e.g., "the order ID 47.2-A in mono", "the unit '회' in the quantity selector") — not roles ("primary CTA", "user avatar").
- Hard 3-cycle cap is a backstop against runaway auto-correction. Telemetry surfaces 3-cycle-fail rates so we can later tune the patch quality.
- Patch level inference: dimension-based — if color/scale fails → tokens; if vocabulary/voice fails → philosophy; if composition fails → CSS. Document the mapping.

#### Tests
- [ ] Step 2.0 banned-vocabulary regex enforcement.
- [ ] Step 2.1: Task tool invoked with correct `subagent_type` and inputs.
- [ ] Step 2.2 FAIL on 0/1 details; PASS on 3+ properly-named details.
- [ ] Cycle counter increments through 3, hard-stops at 3.
- [ ] User gate fires with cycle history when 3 cycles fail.
- [ ] Degraded mode emits `pilot_degraded` event and runs text-only critique without raising.
- [ ] All three uiux skills (web/mobile/desktop) updated consistently.

#### Rollback
Revert Phase 5A changes in `skills/uiux/SKILL.md` (+ mobile/desktop). Step 2 reverts to single-pass self-critique. Telemetry events become inert. No data migration.

---

### ISSUE-011: Kill WebFetch reference fabrication — image-grounded references only
- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-011.md
- PRD-Ref: none (kit self-development; rationale in conversation 2026-06-13 — WebFetch returns parsed text only; asking the model to extract hex values "from a Dribbble URL" via WebFetch is fabrication regardless of the "(indirect)" label)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
Phase 2 step 6.5 (Reference Anchor research) stops using WebFetch to "read" visual references. References must arrive as actual pixels — either user-provided image inputs or headless-captured screenshots of a page URL — and the Reference Anchor step is **skipped explicitly with a warning** when no image is available, never filled in with WebFetch text.

#### Scope (In/Out)
- In:
  - Phase 2 step 6.5 rewritten with two input paths:
    - **Path (a) — user-provided images**: 1–3 image URLs or local paths; `/uiux` reads them via the Read tool (image input) and extracts visual facts from actual pixels.
    - **Path (b) — auto-captured pages**: if the user provides a non-image URL (HTML page), invoke `scripts/capture_reference.py <url>` to headless-capture the page to PNG, then Read the PNG.
  - **Path (c) — neither available**: Reference Anchor step is **skipped entirely** with a one-line warning to the user explaining what to provide. Design philosophy proceeds without an anchor section.
  - New `scripts/capture_reference.py`: thin wrapper over `screenshot_pilot.py` capture logic. Takes URL + output path, saves to `docs/references/<slug>.png`.
  - Remove the "(indirect)" labeling from Phase 2 step 6.5 in `skills/uiux/SKILL.md` and mobile/desktop equivalents — the category does not exist anymore.
  - `templates/design_philosophy.md` updated: each cited anchor MUST reference an image file path under `docs/references/`. Empty `cues_to_adopt` is acceptable (means anchor step skipped); fabricated cues are not.
  - Unit tests for capture wrapper + the skip-with-warning behavior + grep test ensuring no WebFetch call remains in any uiux skill for the purpose of reference description.
- Out:
  - Reference Anchor tuning (5 → 2-3 + literal quote) — ISSUE-012.
  - Pilot Gate critique restructuring — ISSUE-010.
  - Interview skip-path hardening (issue #8 in critique — not requested).

#### Acceptance Criteria (DoD)
- [ ] Given user provides 2 image URLs, when Phase 2 step 6.5 runs, then both images are Read directly and extracted facts cite actual image content.
- [ ] Given user provides an HTML page URL, when Phase 2 runs, then `capture_reference.py` is invoked, the PNG is saved under `docs/references/`, and Read is called on the PNG (not on the URL).
- [ ] Given neither images nor URLs are provided, when Phase 2 runs, then the Reference Anchor step prints a one-line warning naming what to provide and proceeds without anchor section.
- [ ] Given `grep -RE 'WebFetch' skills/uiux/ skills/mobile-uiux/ skills/desktop-uiux/`, when run after this issue lands, then no result mentions reference description (WebFetch may remain for unrelated purposes — must be re-verified by hand).
- [ ] Given `docs/references/` is populated, when `design_philosophy.md` is validated, then every cited anchor points to an existing file under that directory.

#### Implementation Notes
- `screenshot_pilot.py` already has a headless capture backend probe — reuse, do not duplicate.
- The skip warning must be explicit ("Reference Anchor skipped: no image provided. Pass 1–3 image paths or a page URL to populate this section.") — silent fallback is the bug we are fixing.
- If no screenshot backend is available, `capture_reference.py` exits with a clear "install Playwright OR provide image paths directly" message. Pairs with ISSUE-010's degraded mode.
- Mobile and desktop uiux skills have analogous step — patch all three SKILL.md files in this single PR.

#### Tests
- [ ] Image-URL path: 2 image URLs → both Read as images, extracted facts present.
- [ ] Page-URL path: HTML URL → captured to PNG → Read invoked on PNG.
- [ ] Skip path: no inputs → warning printed, no WebFetch invoked, anchor section absent.
- [ ] Backend missing: `capture_reference.py` exits with install hint.
- [ ] All three uiux skills updated; reference-description WebFetch usage gone.

#### Rollback
Revert SKILL.md changes in the three uiux skills. Delete `scripts/capture_reference.py`. Reference Anchor returns to the WebFetch (indirect) flow — this restores the fabrication issue, so rollback should be a last resort.

---

### ISSUE-012: Reference Anchor tuning — 2-3 strong cues + 1 literal quote
- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-012.md
- PRD-Ref: none (kit self-development; rationale in conversation 2026-06-13 — 5 anchors create averaging pressure; a single literal quote injects product-specific concreteness at Phase 2)
- Priority: P2
- Estimate: 0.5d
- Status: done
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-011 (image-grounded references must land first so anchor citations point to real images, not WebFetch text)

#### Goal
Phase 2's Reference Anchor section is reduced from "5 cues to adopt + 3–5 to avoid" to "2–3 strong cues + 1 mandatory literal quote + 3–5 anti-cues". The literal quote is a specific word, number, or glyph from the brand or domain that MUST appear verbatim in the prototype.

#### Scope (In/Out)
- In:
  - Phase 2 step 6.5 output spec updated:
    - 2–3 **strong** cues to adopt, each with image evidence (from ISSUE-011's image-grounded path).
    - 1 **literal quote** — a specific word, number, or glyph from the brand/domain. Examples: "the word *조용한* set in 168pt Fraunces in the hero", "the order ID 47.2-A shown in mono", "the unit *회* in the quantity selector".
    - 3–5 cues to **avoid** stays as-is (anti-references already worked).
  - `templates/design_philosophy.md` gains `literal_quote:` field that must be populated when Phase 1.5 interview was NOT skipped.
  - Validator (called from Phase 5A pilot gate): if `literal_quote:` is empty AND Phase 1.5 was not flagged as skipped, fail with a message naming the missing field.
  - Verbatim-render check: at Phase 5B exit, grep `prototype/screens/*.html` for the literal string; if absent, fail with a pointer to which screen should include it.
  - ISSUE-010's specificity check (Step 2.2) treats the literal_quote as 1 of the 3 required product-specific details — never sufficient alone (still need 2 more domain-grounded details).
  - Same change in mobile + desktop uiux SKILL.md.
  - Unit tests for anchor count, literal_quote presence, verbatim render.
- Out:
  - Image grounding mechanism (ISSUE-011).
  - Pilot Gate restructuring (ISSUE-010).
  - Interview skip-path hardening (#8 — not requested).

#### Acceptance Criteria (DoD)
- [ ] Given Phase 2 runs with image-grounded references available, when complete, then `design_philosophy.md` has exactly 2–3 strong cues, exactly 1 literal_quote, and 3–5 anti-cues.
- [ ] Given `literal_quote:` empty AND Phase 1.5 not skipped, when Phase 5A gate runs, then it fails naming the missing field.
- [ ] Given a non-empty literal_quote, when Phase 5B completes, then the literal string appears verbatim in at least one HTML file under `prototype/screens/`.
- [ ] Given ISSUE-010 Step 2.2, when it evaluates a pilot, then the literal_quote counts as exactly 1 of the required 3 product-specific details (not 0, not 2+).
- [ ] Given mobile + desktop variants, when their pilots run, then the same literal_quote requirement applies and the verbatim check covers all platform prototypes.

#### Implementation Notes
- Literal quote must be a string the prototype can render verbatim — word, short phrase, number, or glyph. Reject abstract concepts ("luxury", "trust") in a soft-fail with a hint about concreteness.
- The verbatim grep is over rendered HTML, not source templates — easier to verify and stricter (ensures the string actually appears in user-facing output).
- Anti-cues unchanged at 3–5: anti-references work in the current design and removing pressure there is not requested.
- Pair with ISSUE-010: when both ship, the specificity check has a concrete artifact (literal_quote) to lean on for one of its 3 required details.

#### Tests
- [ ] Anchor count enforcement: 0/1/4/5 strong cues → fail; 2–3 → pass.
- [ ] Literal quote presence: empty + interview not skipped → fail with field named.
- [ ] Literal quote presence: empty + interview skipped → pass with skip flag honored.
- [ ] Verbatim render check: literal_quote absent from all prototype HTML → fail with screen names suggested.
- [ ] Specificity-check integration (ISSUE-010): literal_quote counted as 1 detail (not 0, not 2+) when present.

#### Rollback
Revert Phase 2 output spec, restore 5-cues template. Delete `literal_quote:` field validator and verbatim-render check. ISSUE-010's specificity check continues working without the literal-quote bonus (specificity still requires 3 domain-grounded details, just not bootstrapped by an explicit anchor).

---

### ISSUE-013: Consolidate ui-reviewer / design-auditor agents — sharpen role boundaries
- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-013.md
- PRD-Ref: none (kit self-development; rationale in conversation 2026-06-13 — current ui-reviewer and design-auditor have overlapping prerequisites and checklist scope)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
`design-auditor` and `ui-reviewer` agents are refactored so that `design-auditor` owns **system-level audit** (philosophy, tokens, components at the system level, cross-platform alignment) and `ui-reviewer` owns **per-screen UI audit** (state coverage, copy compliance, token USAGE in implementation, accessibility at the implementation level). Overlapping checklist items are removed. The `design-auditor` name is preserved so ISSUE-010's Pilot Gate wiring is unaffected.

#### Scope (In/Out)
- In:
  - Open-section rewrite in both `agents/design-auditor.md` and `agents/ui-reviewer.md` declaring the role boundary explicitly with a mirrored "Owned by this agent / owned by the other" table.
  - **design-auditor scope** (owns):
    - Token consistency (color/typography/spacing/radius scales)
    - Component completeness at the SYSTEM level (does `design_system.md` define every component referenced by wireframes?)
    - Cross-platform alignment (web/mobile/desktop token consistency)
    - Philosophy compliance (does the system reflect the stated philosophy + signature move?)
    - Outputs `docs/design_audit.md`
  - **ui-reviewer scope** (owns):
    - Per-screen state coverage (default / loading / empty / error)
    - Copy compliance against `copy_guide.md`
    - Token USAGE in implementation (hex literals or magic numbers in HTML/CSS → flag)
    - Accessibility at the IMPLEMENTATION level (focus rings, ARIA, touch targets in code)
    - Outputs `docs/ui_review_notes.md`
  - Remove every duplicated checklist item from each agent (the consolidation: each category belongs to exactly one agent).
  - Cross-link: each agent file mentions the other and which categories live there.
  - Update Phase 5A (ISSUE-010 wiring) to call `design-auditor` for system-level critique and `ui-reviewer` for per-screen critique — two distinct concerns at different inputs.
  - Update `docs/design_audit.md` + `docs/ui_review_notes.md` templates if they exist; otherwise create per-output templates documenting the new ownership.
  - Non-overlap unit test: feed the same synthetic fixture to both agents and assert disjoint flagged-category sets.
- Out:
  - Renaming either agent (NOT done — ISSUE-010 wires to the `design-auditor` name).
  - Merging both into a single agent (deliberately rejected — two distinct concerns at different abstraction levels).
  - Adding new audit categories beyond the existing ones.

#### Acceptance Criteria (DoD)
- [ ] Given the two agent files after this issue, when their checklist categories are diffed, then no category appears in both (set intersection = ∅).
- [ ] Given a synthetic project with a missing token reference in `design_system.md`, when `design-auditor` runs, then it flags the missing token; when `ui-reviewer` runs in isolation, then it does NOT flag it (out of scope for that agent now).
- [ ] Given a synthetic project with a missing loading state in `prototype/screens/list.html`, when `ui-reviewer` runs, then it flags the missing state; when `design-auditor` runs, then it does NOT (out of scope).
- [ ] Given Phase 5A in ISSUE-010, when it invokes critics, then both `design-auditor` (system input) and `ui-reviewer` (screen input) are invoked with distinct prompt contexts.
- [ ] Given the existing test suite, when run, then no test for either agent regresses.

#### Implementation Notes
- The `design-auditor` name stays — ISSUE-010 wires Phase 5A's separate-context critic to that name specifically.
- The ownership table at the top of each file must be mirrored — a contributor reading either agent file sees the same partition.
- The non-overlap test is implemented by feeding the same synthetic fixture (a tiny project with one token-level bug + one screen-level bug) to both agents and comparing their flagged-category sets; they should be disjoint.
- This issue does NOT block ISSUE-010; both can proceed in parallel as long as the `design-auditor` name is preserved (which is a hard scope rule here).

#### Tests
- [ ] Category-set diff: design-auditor categories ∩ ui-reviewer categories = ∅.
- [ ] Token-mismatch synthetic: design-auditor catches it, ui-reviewer doesn't.
- [ ] Missing-state synthetic: ui-reviewer catches it, design-auditor doesn't.
- [ ] Cross-link: each agent's doc mentions the other by name + categories.
- [ ] No regression in existing per-agent tests.

#### Rollback
Revert both agent files. Both agents resume with overlapping checklists (today's behavior). ISSUE-010 continues to work because the `design-auditor` name is preserved across this issue's lifecycle — rollback does not break wiring.

---

### ISSUE-014: Verify Claude Code feature/version support matrix (spike)

> Prerequisite spike for ISSUE-015/016/017. Claude Code has added many capabilities (new hook events, plugin system, model effort levels, Fable 5) over the last ~6 months. Before the kit adopts any of them we must confirm what the *targeted* Claude Code version actually supports — feature briefings from docs can drift from a given installed build.

- Track: platform
- UI: false
- Platform: web
- Manual: true
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; rationale in conversation 2026-06-16)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-014-cc-feature-matrix
- GH-Issue:
- PR: #38
- Depends-On: none

#### Goal
A documented support matrix (`docs/cc_feature_matrix.md`) records the minimum Claude Code version the kit targets and, for each capability ISSUE-015/016/017 depend on, whether it is supported at that version.

#### Scope (In/Out)
- In:
  - Decide and document the minimum supported Claude Code version (and where that's enforced — e.g. README prerequisites, optionally `requiredMinimumVersion`).
  - Verify against that version: agent `effort:` frontmatter; agent `model: inherit`; current model aliases (`opus`→4.8, `sonnet`, `haiku`, `fable`/`best`); `WorktreeCreate`/`WorktreeRemove`/`SessionEnd`/`PreCompact` hook events; plugin manifest schema (`.claude-plugin/plugin.json`) + `hooks.json`; whether plugin subagents really drop `hooks`/`mcpServers`/`permissionMode`.
  - Record verified-vs-unverified status per feature with the evidence (doc link or local `claude` probe).
- Out:
  - Any actual adoption of the features (that is ISSUE-015/016/017).

#### Acceptance Criteria (DoD)
- [ ] Given the matrix doc, when read, then it states the targeted CC version and lists each dependent feature with one of {supported, unsupported, needs-newer-version}.
- [ ] Given each "supported" row, when checked, then it cites how it was verified (doc URL or command output), not memory.
- [ ] Given ISSUE-015/016/017, when they start, then their implementation notes can reference this matrix instead of re-investigating.

#### Implementation Notes
- This is investigation + documentation only; no code changes expected beyond the new doc (and possibly a README prerequisites line).
- Probe the locally installed build where possible (`claude --version`, trying an `effort:`/`model: inherit` agent, a no-op `WorktreeCreate` hook) rather than trusting the briefing.

#### Tests
- [ ] N/A (doc spike) — verification evidence captured inline in the matrix doc.

#### Rollback
Delete `docs/cc_feature_matrix.md`. No runtime impact.

---

### ISSUE-015: Adopt agent effort tiers + refresh model references

> Agents already use forward-compatible model *aliases* (`opus`/`sonnet`), but don't use the newer per-agent `effort` lever, and a stale `claude-opus-4-6` appears in a README example. Tune cost/quality by tier and fix the doc drift.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; rationale in conversation 2026-06-16)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-015-effort-tiers
- GH-Issue:
- PR: #39
- Depends-On: ISSUE-014

#### Goal
Judgment-heavy agents run at high reasoning effort and extraction agents at low/medium, model references in docs are current, and a `fallbackModel` is configured for resilience — all gated on what ISSUE-014 confirms is supported.

#### Scope (In/Out)
- In:
  - Add `effort:` frontmatter to `agents/*.md`: high/xhigh for architect, developer, reviewer, diagnostician, refactorer, planner, *-uiux-developer; low/medium for scan-*, documenter, issue-writer, requirement-analyst, a11y-auditor.
  - Refresh the stale `claude-opus-4-6` example in `README.md` to the current default.
  - Add `fallbackModel` to `project/.claude/settings.snippet.json` (verified-supported only).
  - Optionally introduce an opt-in pack/flag that sets the orchestrator (`team-lead`) to `model: fable` / `best`.
- Out:
  - Pinning full version IDs in agent frontmatter (keep aliases for forward-compat).
  - Changing agent prompts/behavior.

#### Acceptance Criteria (DoD)
- [ ] Given every agent file, when its frontmatter is parsed, then `effort` is one of the values ISSUE-014 confirmed for that model, and the heavy/light split matches the scope list.
- [ ] Given the README, when grepped, then no retired model ID (e.g. `claude-opus-4-6`) remains as a current example.
- [ ] Given a session where the `opus` model is unavailable, when an agent runs, then the configured `fallbackModel` is used (or documented as unsupported on the target version).
- [ ] Given the existing agent/skill tests, when run, then none regress.

#### Implementation Notes
- Effort-value vocabularies differ by model (e.g. `xhigh` may be Opus-4.7/4.8-only) — honor the ISSUE-014 matrix.
- Fable 5 is not the default on any tier and needs a recent CC build; keep it opt-in, never the kit default.
- Aliases (`opus`/`sonnet`) intentionally stay so the kit tracks provider defaults without edits.

#### Tests
- [ ] Frontmatter lint: every agent has a valid `effort` for its `model`.
- [ ] README grep: no retired model IDs presented as current.
- [ ] settings snippet parses and merges cleanly (extend existing merge_settings tests).

#### Rollback
Revert agent frontmatter and settings snippet changes. Agents fall back to default effort; no behavioral dependency.

---

### ISSUE-016: Worktree/session lifecycle hooks — auto-freeze + run/ cleanup

> The kit manages worktrees (`wt_setup.sh`) and writes per-project runtime state under `.claude/run/`, but does this imperatively from skills. Newer lifecycle hook events line up exactly with that work, letting the harness drive it.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; rationale in conversation 2026-06-16)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-016-lifecycle-hooks
- GH-Issue:
- PR: #40
- Depends-On: ISSUE-014

#### Goal
Worktree creation auto-writes the freeze marker via a `WorktreeCreate` hook (removing the manual step in `wt_setup.sh`), and `.claude/run/` trace/state files are cleaned up on `SessionEnd`/`Stop`.

#### Scope (In/Out)
- In:
  - `WorktreeCreate` hook that writes `.claude-kit/freeze-dir.txt` for the new worktree (already gitignored per the recent fix).
  - `SessionEnd` (or `Stop`) hook that prunes/rotates `.claude/run/agent-state.json` and `events.jsonl`.
  - Wire these in `project/.claude/settings.snippet.json`; drop the now-redundant freeze-write from `wt_setup.sh` (keep a fallback if the hook event is unsupported on the target version).
  - Tests for the new hook scripts.
- Out:
  - `PreCompact`/`PostCompact` state preservation (separate follow-up if needed).
  - Telemetry schema changes (that's ISSUE-001).

#### Acceptance Criteria (DoD)
- [ ] Given a worktree created through the kit on a version that supports `WorktreeCreate`, when it is created, then `.claude-kit/freeze-dir.txt` exists with the worktree's absolute path without any manual skill step.
- [ ] Given `wt_setup.sh` on a version WITHOUT the hook, when run, then it still writes the marker (graceful fallback — no regression).
- [ ] Given a session that ends, when the `SessionEnd`/`Stop` hook fires, then stale `.claude/run/` files are pruned/rotated per the documented policy.
- [ ] Given the hook scripts, when unit-tested, then they no-op safely on malformed/missing payloads.

#### Implementation Notes
- Reuse the existing worktree-root resolution pattern (the `commondir`-aware inline hook in settings.snippet.json) so hooks work inside worktrees.
- Only remove the imperative freeze-write once ISSUE-014 confirms `WorktreeCreate` is supported on the target version; otherwise keep both paths and prefer the hook when present.

#### Tests
- [ ] WorktreeCreate hook writes freeze-dir.txt given a synthetic payload.
- [ ] SessionEnd/Stop hook prunes run/ files per policy; no-ops when absent.
- [ ] wt_setup.sh fallback still writes the marker when the hook path is disabled.

#### Rollback
Remove the new hook entries from the settings snippet and restore the freeze-write in `wt_setup.sh`. Behavior returns to today's manual flow.

---

### ISSUE-017: Migrate kit packaging to Claude Code plugin system

> The kit hand-rolls a plugin/marketplace: `install_project.sh` + `install_packs.py` + `packs/*/manifest.yaml` + `merge_settings.py` + per-entry symlinks. Claude Code now ships this natively (`.claude-plugin/plugin.json`, `hooks.json`, namespaced skills, `/plugin install`, versioning). Several recently-fixed bugs (scripts/ wiring, freeze-dir.txt tracking) were artifacts of the bespoke installer. This issue produces the migration SPEC; implementation issues are carved out from it.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-017.md
- PRD-Ref: none (kit self-development; rationale in conversation 2026-06-16)
- Priority: P1
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-017-plugin-spec
- GH-Issue:
- PR: #41
- Depends-On: ISSUE-014

#### Goal
A reviewed SPEC (`docs/specs/SPEC-017.md`) defines how the kit is packaged as a Claude Code plugin (or coexists with the current installer during a transition), with a concrete migration plan and the implementation issues it decomposes into.

#### Scope (In/Out)
- In (the SPEC must cover):
  - Mapping current layout → plugin layout: `agents/`, `skills/`, `hooks/` → plugin root + `.claude-plugin/plugin.json` + `hooks.json` + `.mcp.json`.
  - How `${CLAUDE_PLUGIN_ROOT}` replaces the repo-root `scripts/` symlink (root cause of the #1 fix) and the `.claude-kit/` markers (#5).
  - Handling the constraint that **plugin subagents ignore `hooks`/`mcpServers`/`permissionMode`** — specifically the `/freeze`, `/careful`, `/guard` skills that embed `hooks:` in frontmatter must move to `hooks.json`.
  - Skill namespacing impact (`/implement` → `/kit:implement`) and whether to keep short names via a standalone-install option.
  - The `packs/` selection model under plugins (multiple plugins vs. one plugin with optional components) and what happens to `install_packs.py`/`merge_settings.py`/`validate_pack_manifest.py`.
  - Distribution: private git marketplace vs. skills-directory plugin; team install UX (`/plugin install kit@…`).
  - Migration/transition plan (can both installers coexist? deprecation path?) and the decomposed implementation issues.
- Out:
  - The actual migration code (separate issues spawned from the SPEC).

#### Acceptance Criteria (DoD)
- [ ] Given SPEC-017, when reviewed, then it specifies the plugin layout, the hooks.json migration for `/freeze` `/careful` `/guard`, the namespacing decision, the fate of the bespoke install scripts, and a transition plan.
- [ ] Given SPEC-017, when read, then it lists the concrete implementation issues (ISSUE-NNN stubs) the migration decomposes into, each ≤1.5d.
- [ ] Given the plugin-subagent restriction, when the SPEC addresses it, then no current hook-bearing skill is silently broken by the migration.
- [ ] Given the spec gate (per ISSUE-006/007), when this issue reaches `done`, then SPEC-017 exists and is approved.

#### Implementation Notes
- This follows the `Spec-Required` workflow established by ISSUE-006/007 — produce the SPEC/RFC first; do not migrate code under this issue.
- The whole motivation is reducing maintenance surface and eliminating the bug class behind the recent install fixes — the SPEC should explicitly tie each removed script to the failure mode it caused.
- Verify plugin-system specifics against ISSUE-014's matrix before finalizing.

#### Tests
- [ ] N/A under this issue (SPEC deliverable). Implementation issues carry their own tests.

#### Rollback
Abandon SPEC-017 (or mark `drop`). No runtime impact — the current installer remains in place until a future implementation issue replaces it.

---

### ISSUE-018: Over-engineering/simplicity review axis (ponytail benchmark)

> Benchmarked from [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) (2026-06-22). The kit's review pipeline audits correctness, security, UI, a11y, and Figma fidelity — but has **no axis for over-engineering / minimal-code**. The kit's own TDD + Figma + multi-auditor structure is biased toward *adding* code, so a counterweight that flags unnecessary complexity is the missing dimension. ponytail's `/ponytail-review` proves the format works as a single compact pass.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec:
- PRD-Ref: none (kit self-development; ponytail benchmark, conversation 2026-06-22)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: chore/issues-ponytail-benchmark
- GH-Issue:
- PR: #36
- Depends-On: none

#### Goal
`reviewer` produces a dedicated **Over-Engineering** finding set (alongside Code Review / Security), and `/review` surfaces it in `docs/review_notes/$ARGUMENTS.md`, so PRs are graded on minimality as a first-class axis — not just correctness.

#### Scope (In/Out)
- In:
  - Add an "Over-Engineering" checklist section to `agents/reviewer.md` using ponytail's tag taxonomy: **delete** (dead/speculative), **stdlib** (reinvented stdlib), **native** (dep doing the platform's job), **yagni** (abstraction with one impl), **shrink** (same logic, fewer lines).
  - One-line-per-finding output format: `path:line: <tag> <what to cut> → <replacement>`, ending with net removable LOC; emit "Lean already. Ship." when nothing to cut.
  - Add an **Over-Engineering** section to the review_notes output contract in `skills/review/SKILL.md.tmpl` (regenerate SKILL.md via `gen_skills.py`).
  - Update `templates/review_notes.md` and (if present) `templates/review_lessons.md` to carry the new axis; allow review_lessons classification to include an `Over-Engineering` category.
- Out:
  - Auto-applying simplifications (reviewer still only fixes clear bugs per its existing NEVER-rewrite rule; over-engineering findings are reported, not auto-cut, unless trivial).
  - A standalone `/simplify`-style skill (Claude Code already ships one; this is the *pipeline* axis, not an ad-hoc command).
  - Quantitative LOC telemetry (that's ISSUE-020-adjacent / future).

#### Acceptance Criteria (DoD)
- [ ] Given a PR with a speculative abstraction used once, when `/review` runs, then the review notes contain a `yagni` finding naming the file:line and a concrete replacement.
- [ ] Given a PR that reimplements a stdlib helper, when reviewed, then a `stdlib` finding is emitted.
- [ ] Given a genuinely lean PR, when reviewed, then the Over-Engineering section reads "Lean already. Ship." (no false-positive padding).
- [ ] Given the regenerated `skills/review/SKILL.md`, when diffed against the template, then it is in sync (gen_skills.py produces no further changes).
- [ ] Given `agents/reviewer.md`, when read, then the new axis does not override the existing "NEVER rewrite/refactor during review" rule — findings are reported with severity, fixes limited to clear bugs.

#### Implementation Notes
- Reuse ponytail's exact audit phrasing as the seed prompt; adapt "L<line>" to the kit's `path:line` convention since reviews span multiple files.
- Keep it a **section within `reviewer`**, not a new agent — avoids another subagent hop and keeps the single-pass review contract. (Revisit only if the combined prompt degrades focus.)
- Severity mapping: `delete`/`stdlib`/`native` of risky surface → up to Medium; pure `shrink`/`yagni` → Low/advisory. Over-engineering is rarely a merge blocker by itself.

#### Tests
- [ ] reviewer prompt change is covered by a fixture review (if the repo has agent-output fixtures) OR a doc-lint test asserting the Over-Engineering section + tag taxonomy exist in `agents/reviewer.md`.
- [ ] `gen_skills.py` round-trip test: regenerating leaves `skills/review/SKILL.md` unchanged (template is the source of truth).

#### Rollback
Remove the Over-Engineering section from `agents/reviewer.md` and the review_notes contract, regenerate SKILL.md. Review reverts to the current 4-axis behavior.

---

### ISSUE-019: Decision-ladder preamble for implement developer subagent (ponytail benchmark)

> Benchmarked from ponytail (2026-06-22). `skills/implement` Phase 8 says "write minimal code" but gives no operational test for *minimal*. ponytail's six-rung Decision Ladder (YAGNI → stdlib → native → installed-dep → one-line → minimal) turns "minimal" into checkable gates. It complements — does not conflict with — the kit's TDD: ponytail's own rule is "lazy code without its check is unfinished," which is exactly the kit's RED/GREEN requirement.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec:
- PRD-Ref: none (kit self-development; ponytail benchmark, conversation 2026-06-22)
- Priority: P2
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: chore/issues-ponytail-benchmark
- GH-Issue:
- PR: #36
- Depends-On: none

#### Goal
The developer subagent (`agents/developer.md`) and the implement Phase 8 prompt carry an explicit Decision Ladder the model must walk before generating code, so implementations default to the smallest correct change.

#### Scope (In/Out)
- In:
  - Add the six-rung ladder + over-engineering prohibitions ("no abstractions not explicitly requested", "no new dependency if avoidable", "deletion over addition") to `agents/developer.md`.
  - Add a short "Minimality gate" note to `skills/implement/SKILL.md.tmpl` Phase 8 (Implement minimal code), regenerate SKILL.md.
  - Preserve the existing Figma structure-source prohibition and TDD ordering verbatim — the ladder is additive, placed before "write the code".
- Out:
  - Any change to the test-first ordering or checkpoints.
  - Enforcement tooling (this is prompt guidance; measurement is future work).
  - The mobile/desktop UI developer agents (can adopt the same block in a follow-up if it proves out on `developer.md` first).

#### Acceptance Criteria (DoD)
- [ ] Given `agents/developer.md`, when read, then it contains the six-rung ladder and the over-engineering prohibitions, positioned before code generation and after the TDD/check requirement.
- [ ] Given the regenerated `skills/implement/SKILL.md`, when diffed against the template, then it is in sync.
- [ ] Given the new block, when read alongside the existing "Self-Review Requirements" and Figma prohibition, then there is no contradictory instruction (ladder never licenses skipping tests, validation, or Figma fidelity).

#### Implementation Notes
- Keep the wording tight — the developer prompt is already long; a 6-line ladder + 3-line prohibition list, not a lecture.
- Explicitly carve out the ponytail exception ("laziness never extends to validation/security/a11y/explicitly-requested work") so it cannot be read as license to cut corners on trust boundaries.

#### Tests
- [ ] Doc-lint/round-trip: `gen_skills.py` regeneration leaves `skills/implement/SKILL.md` in sync; assertion that the ladder block exists in `agents/developer.md`.

#### Rollback
Remove the ladder block from `agents/developer.md` and Phase 8; regenerate SKILL.md. No behavioral dependency elsewhere.

---

### ISSUE-020: Tech-debt marker convention + harvester + review checkpoint (ponytail benchmark)

> Benchmarked from ponytail's `/ponytail-debt` (2026-06-22). The kit has no structured convention for marking *intentionally deferred* simplifications, so deferrals become silent rot. ponytail requires each debt marker to carry a **ceiling** (the constraint that holds today) and an **upgrade trigger** (the condition that forces a revisit); markers without a trigger are flagged as silent-rot risk. This fits the kit's checkpoint philosophy: make the obligation explicit and machine-checkable.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec:
- PRD-Ref: none (kit self-development; ponytail benchmark, conversation 2026-06-22)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: chore/issues-ponytail-benchmark
- GH-Issue:
- PR: #36
- Depends-On: none

#### Goal
A documented `KIT-DEBT:` marker convention (with mandatory ceiling + upgrade trigger), a `scripts/debt_harvest.py` that produces a ledger, and a non-blocking review checkpoint that flags markers missing a trigger as silent-rot risk.

#### Scope (In/Out)
- In:
  - Define the marker grammar (e.g. `# KIT-DEBT(ceiling=…, trigger=…): <what was simplified>`) in `docs/` (or CONTRIBUTING.md) — choose a kit-namespaced token, not `ponytail:`.
  - `scripts/debt_harvest.py`: grep the tree (excluding `.git`, `.venv`, `node_modules`, build output), parse markers, emit a ledger (location, simplification, ceiling, trigger); flag `no-trigger` entries; print "No KIT-DEBT. Clean ledger." when empty. Mirror the existing script conventions (argparse, exit codes, stdlib-only).
  - A `/review` checkpoint phase (`debt`) wired through `verify_checkpoint.py` that runs the harvester as a **non-blocking warning** — surfaces no-trigger markers in review notes; does not fail the build.
  - Unit tests under `tests/` following existing patterns.
- Out:
  - Auto-creating issues from debt markers (possible future link to issues.md).
  - Making the checkpoint blocking (start advisory; promote later only if it earns it).
  - Back-filling markers across the existing codebase.

#### Acceptance Criteria (DoD)
- [ ] Given source files with valid `KIT-DEBT(ceiling=…, trigger=…)` markers, when `debt_harvest.py` runs, then the ledger lists each with its location, ceiling, and trigger.
- [ ] Given a marker with no `trigger=`, when harvested, then it is flagged `no-trigger` in the ledger and counted in the summary.
- [ ] Given a clean tree, when harvested, then it prints "No KIT-DEBT. Clean ledger." and exits 0.
- [ ] Given `/review`, when the `debt` checkpoint runs, then no-trigger markers appear as a warning in `docs/review_notes/$ARGUMENTS.md` without failing the review.
- [ ] Given malformed markers, when harvested, then the script does not crash (reports them as malformed, exits non-zero only on its own usage error, not on content).

#### Implementation Notes
- Reuse the excludes and grep approach already used elsewhere in `scripts/`; keep it stdlib-only (consistent with the kit's pyyaml-is-the-only-hard-dep stance).
- Wire the checkpoint via the existing `verify_checkpoint.py --skill review --phase debt` dispatch so the SKILL template stays a single prefix-matchable command.
- Keep it advisory first — a blocking debt gate on a young convention would just train people to omit markers.

#### Tests
- [ ] `debt_harvest.py`: valid markers parsed; no-trigger flagged; clean tree message; malformed markers handled.
- [ ] `verify_checkpoint.py` review/debt phase returns warning (exit 0) and writes the ledger summary where review notes can pick it up.

#### Rollback
Delete `scripts/debt_harvest.py`, remove the `debt` checkpoint phase and the convention doc. No runtime dependency — markers are inert comments if the harvester is gone.

---

### ISSUE-021: PyYAML-dependent tests should skip cleanly when the dep is absent

> Discovered 2026-06-22 while running the full suite during the ISSUE-018~020 work. On a venv without PyYAML, `tests/test_validate_pack_manifest.py` and `tests/test_install_packs.py` produce **23 hard failures**, all tracing to the lazy-fail guard added in #33 (`PyYAML is required for pack manifest parsing`). With PyYAML installed, all 36 tests pass. CI is unaffected (it `pip install`s pyyaml explicitly), but a contributor running bare `pytest` sees a misleading wall of red and cannot tell it apart from a real regression. This is the exact confusion that cost time this session.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec:
- PRD-Ref: none (kit self-development; discovered during ISSUE-018~020, conversation 2026-06-22)
- Priority: P2
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-021-pyyaml-skip
- GH-Issue:
- PR: #37
- Depends-On: none

#### Goal
Running `pytest` without PyYAML yields clean **skips** (with a clear reason) for the pyyaml-dependent tests instead of 23 failures, so a bare local run is trustworthy and distinguishable from a real regression.

#### Scope (In/Out)
- In:
  - Guard the pyyaml-dependent tests with `pytest.importorskip("yaml", reason="PyYAML not installed; install dev extras")` (module-level in `test_validate_pack_manifest.py` and `test_install_packs.py`, or via a shared fixture/conftest marker).
  - Document the dev-dependency install path (`pip install -e '.[dev]'` / `uv sync`) in CONTRIBUTING's "Running Tests" section so the dep is obvious.
- Out:
  - Making PyYAML a hard runtime dependency (deliberately rejected in #33 — it lazy-fails at parse time by design; this issue is about *test* ergonomics, not runtime).
  - Changing the production lazy-fail message or behavior.

#### Acceptance Criteria (DoD)
- [ ] Given a venv WITHOUT PyYAML, when `pytest` runs, then the pack-manifest/install tests report as skipped (not failed) with a reason naming PyYAML, and the overall run shows 0 failures attributable to a missing pyyaml.
- [ ] Given a venv WITH PyYAML, when `pytest` runs, then those tests execute and pass exactly as today (no behavior change).
- [ ] Given CONTRIBUTING.md, when read, then the dev-extras install command is documented in the test section.

#### Implementation Notes
- Prefer `importorskip` at module top — least invasive, no per-test edits, and the skip reason is visible in `-v` output.
- Confirm no other test files import `yaml` indirectly through a helper; if so, guard those too.
- Verify the coverage gate still holds (skipped tests don't execute their target code, but those modules are already exercised in CI where pyyaml is present).

#### Tests
- [ ] Meta: a check (or manual verification documented in the PR) that the suite reports skips, not failures, when `yaml` is uninstallable. A monkeypatch-based test that simulates `ModuleNotFoundError` for `yaml` is acceptable but optional.

#### Rollback
Remove the `importorskip` guards; behavior reverts to today's hard failures when PyYAML is absent. No runtime impact.

---

### ISSUE-022: Plugin manifests + skill-hook path hygiene

> SPEC-017 step 1. First, independently-revertable step of the phased-hybrid plugin migration. Adds native plugin packaging alongside the existing installer — no installer change yet.
>
> **Scope correction (2026-06-22):** the original premise — "move `/freeze`,`/careful`,`/guard` hooks to `hooks.json`" — was wrong. Per `hooks.md`, plugin **skills** DO honor frontmatter `hooks:` (the restriction is **agents-only**), so the skill hooks **stay in frontmatter**. The real defect was their use of the **undocumented `${CLAUDE_SKILL_DIR}`** variable; this issue fixes that resolution and corrects SPEC-017 + the feature matrix.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-017.md
- PRD-Ref: none (kit self-development; decomposed from SPEC-017)
- Priority: P1
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-022-plugin-manifests
- GH-Issue:
- PR: #43
- Depends-On: none

#### Goal
The kit carries a valid `.claude-plugin/plugin.json` and `hooks/hooks.json` (the already-always-on `settings.snippet.json` hooks, in plugin form), and `/freeze`,`/careful`,`/guard` keep their frontmatter hooks but resolve their guard scripts via documented variables (`${CLAUDE_PLUGIN_ROOT}` first, `${CLAUDE_PROJECT_DIR}` fallback) instead of the undocumented `${CLAUDE_SKILL_DIR}`.

#### Scope (In/Out)
- In:
  - Author `.claude-plugin/plugin.json` (name, version=VERSION, description) and `hooks/hooks.json` porting the always-on `settings.snippet.json` hooks via `${CLAUDE_PLUGIN_ROOT}`.
  - Fix the `/freeze`,`/careful`,`/guard` skill hook commands to resolve the guard script via a documented-variable fallback chain (keeps `${CLAUDE_SKILL_DIR}` as one fallback so it can never regress).
  - Correct `docs/specs/SPEC-017.md` and `docs/cc_feature_matrix.md` (agent-vs-skill: plugin skills DO support frontmatter hooks).
  - Tests for manifest validity + skill-hook robustness.
- Out:
  - `.mcp.json` — the kit ships no MCP servers (YAGNI).
  - Path/root changes for `scripts/` (`${CLAUDE_PLUGIN_ROOT}` resolution is ISSUE-023).
  - Removing or changing `install_project.sh` (ISSUE-027).

#### Acceptance Criteria (DoD)
- [x] Given the repo, when validated, then `.claude-plugin/plugin.json` (version matches VERSION) + `hooks/hooks.json` parse and declare the kit's always-on hook events.
- [x] Given the skill hooks, when inspected, then they prefer `${CLAUDE_PLUGIN_ROOT}` and retain a `${CLAUDE_PROJECT_DIR}` fallback, and the referenced guard scripts exist.
- [x] Given the standalone (`.claude/`) install, when used, then hook behavior is unchanged (the fallback chain still includes the prior resolution).

#### Implementation Notes
- Skill hooks stay in frontmatter (supported for plugin skills); only the script-path resolution changed.
- `hooks.json` references scripts at their current `project/.claude/hooks/` location under `${CLAUDE_PLUGIN_ROOT}`; relocating them to a cleaner path is deferred to ISSUE-024.

#### Tests
- [x] `tests/test_plugin_manifest.py`: plugin.json valid + versioned; hooks.json declares events; skill hooks prefer documented vars; guard scripts exist; skill hooks NOT moved into hooks.json.

#### Rollback
Delete `.claude-plugin/plugin.json` + `hooks/hooks.json`, restore the `${CLAUDE_SKILL_DIR}` skill commands. Standalone install is unaffected.

---

### ISSUE-023: Resolve scripts/ root via ${CLAUDE_PLUGIN_ROOT}

> SPEC-017 step 2. Replaces the repo-root `scripts/` symlink assumption that caused the #34 bug class. Also the place to finally exercise `WorktreeCreate` (ISSUE-014/016 `needs-verify`) under a plugin layout.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-017.md
- PRD-Ref: none (kit self-development; decomposed from SPEC-017)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-023-plugin-root
- GH-Issue:
- PR: #44
- Depends-On: ISSUE-022

#### Goal
`checkpoint.sh`, `worktree.sh`, and skill commands resolve the kit's `scripts/` location via `${CLAUDE_PLUGIN_ROOT}` when present, falling back to the current symlink resolution when it is not — so the kit works under both the plugin and standalone layouts and the #34 symlink bug class is closed.

#### Scope (In/Out)
- In:
  - Introduce a single root-resolution helper that prefers `${CLAUDE_PLUGIN_ROOT}` and falls back to the existing `worktree.sh root` / symlink logic.
  - Update `checkpoint.sh`, `worktree.sh`, and any skill command that assumes a repo-root `scripts/` symlink.
  - Exercise `WorktreeCreate` under the plugin layout and flip the `docs/cc_feature_matrix.md` row from `needs-verify` to `local`.
- Out:
  - Runtime state relocation (ISSUE-024).

#### Acceptance Criteria (DoD)
- [ ] Given `${CLAUDE_PLUGIN_ROOT}` is set, when a checkpoint runs, then it resolves `scripts/` under the plugin root (no symlink needed).
- [ ] Given `${CLAUDE_PLUGIN_ROOT}` is unset (standalone), when a checkpoint runs, then it resolves via the current symlink logic (no regression).
- [x] Given the matrix, when ISSUE-023 lands, then the `WorktreeCreate` row is updated with local-probe evidence.

#### Implementation Notes
- Keep the command prefix-matchable for permission allowlists (the reason `checkpoint.sh` exists).
- Single helper, two callers minimum — avoid duplicating the resolution logic.
- **Done as:** added `scripts/kit_root.sh` (plugin-first kit-root resolver) and made `checkpoint.sh`/`wt_setup.sh`/`wt_cleanup.sh`/`registry_edit.sh` prefer `${CLAUDE_PLUGIN_ROOT}` (fallback to script dir). The wrapper-internal wiring was already SCRIPT_DIR-based since #34; this makes it explicitly plugin-aware.
- **Deferred to ISSUE-026:** rewriting the skill *entry* command strings (`bash scripts/checkpoint.sh ...`) to a plugin-resolved form — that is coupled to the `/kit:` namespacing and the prefix-matchable allowlist regeneration. WorktreeCreate live-event probe also deferred to 026 (when the plugin is actually installed).

#### Tests
- [ ] Root helper prefers `${CLAUDE_PLUGIN_ROOT}` when set; falls back otherwise.
- [ ] checkpoint.sh resolves verify_checkpoint.py under both layouts.

#### Rollback
Revert to `worktree.sh root` resolution everywhere; the symlink path remains. No data impact.

---

### ISSUE-024: Move runtime state to ${CLAUDE_PLUGIN_DATA}

> SPEC-017 step 3. Relocates per-project runtime state so it survives plugin updates. Composes with the ISSUE-016 lifecycle hooks.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-017.md
- PRD-Ref: none (kit self-development; decomposed from SPEC-017)
- Priority: P2
- Estimate: 1d
- Status: drop
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-023

> **Dropped 2026-06-22.** Verified (claude-code-guide vs official docs): `${CLAUDE_PLUGIN_DATA}` resolves to a **single global dir per plugin** (`~/.claude/plugins/data/{id}/`), shared across all projects, intended for persistent tooling (deps/caches) — **not** per-project ephemeral state. Moving `.claude/run/` state there would collide across projects; the `.claude-kit/` freeze marker is worktree-scoped and must stay in the worktree (freeze_guard reads `repo_root/.claude-kit/`). The kit's state is already correctly placed, so this issue is a no-op and is dropped. SPEC-017 + cc_feature_matrix corrected accordingly.

#### Goal
`.claude-kit/` markers and `.claude/run/` state write under `${CLAUDE_PLUGIN_DATA}` when present (surviving plugin updates), with the current paths as fallback.

#### Scope (In/Out)
- In:
  - Resolve the state directory via `${CLAUDE_PLUGIN_DATA}` with fallback to `.claude/run/` and worktree `.claude-kit/`.
  - Update `agent_state.py`, `worktree_freeze.py`, `run_cleanup.py`, and `wt_setup.sh` resolution accordingly.
- Out:
  - Telemetry schema (ISSUE-001).

#### Acceptance Criteria (DoD)
- [ ] Given `${CLAUDE_PLUGIN_DATA}` is set, when state is written, then it lands under that directory.
- [ ] Given it is unset, when state is written, then it lands under the current paths (no regression).
- [ ] Given a plugin update, when it occurs, then prior run state is preserved (manual or simulated verification noted).

#### Implementation Notes
- Reuse the ISSUE-023 root helper pattern for consistency.
- Keep the freeze marker discoverable by `/freeze`/`/guard` under both layouts.

#### Tests
- [ ] State path resolution prefers `${CLAUDE_PLUGIN_DATA}`; falls back otherwise.
- [ ] Lifecycle hooks write/cleanup under the resolved directory.

#### Rollback
Revert to `.claude/run/` + worktree `.claude-kit/`. No data migration needed.

---

### ISSUE-025: Model packs/ as plugin components; retire bespoke pack scripts

> SPEC-017 step 4. Replaces the hand-rolled pack selection (`install_packs.py` + `merge_settings.py` + `validate_pack_manifest.py` + `packs/*/manifest.yaml`) with native plugin components.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-017.md
- PRD-Ref: none (kit self-development; decomposed from SPEC-017)
- Priority: P2
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-025-packs-components
- GH-Issue:
- PR: #47
- Depends-On: ISSUE-022

> **Scope correction (2026-06-22):** plugins are all-or-nothing — "optional components within one plugin" is **not supported** (verified vs docs). So the sales pack becomes its **own plugin** (`claude-dev-kit-sales`) declaring `dependencies: ["claude-dev-kit"]`. This issue adds that manifest; the marketplace that lists both plugins is **ISSUE-026**, and retiring `install_packs.py`/`merge_settings.py`/`validate_pack_manifest.py` is **ISSUE-027** (they must keep working during coexistence).

#### Goal
The `packs/` selection model is expressed via the plugin system (optional components or sub-plugins), and `install_packs.py`/`merge_settings.py`/`validate_pack_manifest.py` are adapted or retired — each retired script tied to the failure mode it caused.

#### Scope (In/Out)
- In:
  - Decide and implement: one plugin with optional components vs. multiple plugins (resolve SPEC-017 Open Question 1).
  - Migrate the sales pack accordingly; adapt or delete the three bespoke pack scripts.
  - Update or remove `tests/test_install_packs.py` / `tests/test_validate_pack_manifest.py` (the ISSUE-021 `importorskip` guards may become moot).
- Out:
  - Removing `install_project.sh` itself (ISSUE-027).

#### Acceptance Criteria (DoD)
- [ ] Given the plugin packaging, when a pack is selected, then its components install via the plugin mechanism (no `merge_settings.py`).
- [ ] Given each retired script, when removed, then the SPEC/PR notes which failure mode it caused (e.g. ISSUE-021 PyYAML hard-fail).
- [ ] Given the test suite, when run, then pack tests reflect the new mechanism (no orphaned tests).

#### Implementation Notes
- This is where the PyYAML manifest dependency (ISSUE-021) can disappear entirely if `manifest.yaml` is replaced by `plugin.json` component declarations.
- Preserve the sales pack's current file set; only the selection/wiring changes.

#### Tests
- [ ] Pack component install/selection under the plugin mechanism.
- [ ] No dead references to retired scripts remain (grep guard).

#### Rollback
Restore the bespoke pack scripts + `manifest.yaml`; revert component declarations. The installer path returns.

---

### ISSUE-026: Plugin distribution + /kit: namespacing + standalone short-name option

> SPEC-017 step 5. Establishes how teams install the kit as a plugin and documents the namespacing change.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-017.md
- PRD-Ref: none (kit self-development; decomposed from SPEC-017)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-026-distribution
- GH-Issue:
- PR: #48
- Depends-On: ISSUE-022

> **Resolved (2026-06-22):** the repo itself is the marketplace (`.claude-plugin/marketplace.json` listing core + sales). Namespace is the plugin name (`/claude-dev-kit:<skill>`); the submodule install keeps short names (`/implement`). Bespoke-script retirement remains ISSUE-027.

#### Goal
The kit is installable via `/plugin install` from a chosen distribution channel, the `/kit:` skill namespace is documented, and a standalone-install path that preserves short skill names is offered for the deprecation window.

#### Scope (In/Out)
- In:
  - Set up distribution (resolve SPEC-017 Open Question 3: private git marketplace vs. skills-directory channel).
  - Document `/plugin install kit@…`, the `/kit:` namespace (`/kit:implement` etc.), and the standalone short-name option in `README.md`.
- Out:
  - Retiring the installer (ISSUE-027).

#### Acceptance Criteria (DoD)
- [ ] Given the chosen channel, when a user runs `/plugin install`, then the kit installs and `/kit:*` skills are available.
- [ ] Given the README, when read, then it documents the namespace and the standalone short-name alternative.
- [ ] Given a standalone install, when used, then short names (`/implement`) still work during the window.

#### Implementation Notes
- Namespacing is mandatory for plugins — set expectations clearly so the `/implement`→`/kit:implement` change doesn't surprise users.

#### Tests
- [ ] N/A automated for distribution; document the manual install-verification steps in the PR. A manifest/namespace lint is acceptable.

#### Rollback
Remove the marketplace/distribution config and README plugin section; standalone install remains the documented path.

---

### ISSUE-027: Deprecate install_project.sh after plugin parity

> SPEC-017 step 6 (final). Removes the bespoke installer once the plugin path reaches parity, closing the coexistence window.
> **Live parity run 2026-07-22** (headless, `claude plugin` CLI on 2.1.193 — no interactive session needed):
> - **Item 1 ✓** — marketplace add (local dir source) + core install succeed, *after two manifest fixes surfaced by the run*: (a) `plugin.json` `author` must be an object, not a string (both core + sales); (b) `hooks.json` must wrap events in a top-level `"hooks": {}` object — the flat form loaded as **Hooks (0)** with "Status: failed to load". Post-fix inventory: Skills 23 / Agents 33 / Hooks 8.
> - **Item 2 ✗ FAIL** — headless probe in the plugin-only project: `$CLAUDE_PLUGIN_ROOT` is empty in the model's shell and `bash scripts/checkpoint.sh` → "No such file or directory". Skill *bodies* still instruct project-relative `scripts/` paths (the ISSUE-023 rewrite deferred to 026 and dropped). → **ISSUE-035**, now a hard dep.
> - **Item 3 ✓ (partial)** — hooks.json hooks fire live under the plugin: secret_guard blocked a Write with the canonical message; agent_state wrote `.claude/run/events.jsonl`. WorktreeCreate freeze-marker remains test-verified only (needs an in-session worktree; re-probe during the item-2 re-run).
> - **Item 4 ✓** — `/claude-dev-kit:guard` invoked headlessly; skill-frontmatter hooks fired via the `$CLAUDE_PLUGIN_ROOT` fallback chain: in-boundary Write passed, out-of-boundary Write blocked with the `[freeze]` message.
> - **Item 5 ✓** — installing the sales pack alone auto-installs + enables core ("+ 1 dependency: claude-dev-kit").
> - Extra finding: `claude plugin validate ./packs/sales` warns all 5 sales skills lack frontmatter — folded into ISSUE-035 scope.
> **Done 2026-07-22** (post-ISSUE-035). Item 2 re-verified: checkpoint + kit_update_check executed via the substituted absolute prefix in a plugin-only headless session (checkpoint failed on *phase logic*, not path). **WorktreeCreate probe verdict**: official docs confirm a CREATOR contract — *"The hook is responsible for creating the worktree… It replaces default git behavior"*; a configured hook that prints no path **aborts creation with no fallback**. The kit's passive `worktree_freeze.py` was therefore breaking native worktree creation for plugin users (probe reproduced it live, then confirmed creation works after removal). Hook + handler + wiring removed (platform-first: creation belongs to CC; freeze markers stay on the `wt_setup.sh` skill path); `test_plugin_manifest.py` now fails if a WorktreeCreate hook is re-added; matrix row 4 rewritten. Deletion executed: `install_project.sh`, `install_packs.py`, `merge_settings.py` + their tests removed; README installation section, pack table, repo tree, Updating section, `packs/README.md`, `packs/sales/README.md` flipped plugin-first with a migration note; `tests/test_no_installer_references.py` grep guard over active surfaces (docs/specs + issues.md exempt as history). **Deviations from the checklist**: `validate_pack_manifest.py` kept — it is the pack-authoring lint (packs/README step 5), not installer-only; `install_user.sh` kept — user-scope statusline install, independent of the project installer.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-017.md
- PRD-Ref: none (kit self-development; decomposed from SPEC-017)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-027-deprecate-install-project
- GH-Issue:
- PR:
- Depends-On: ISSUE-022, ISSUE-023, ISSUE-025, ISSUE-026, ISSUE-035

#### Goal
`install_project.sh` and the now-dead install scripts are removed, and the docs are flipped to plugin-first, after the plugin path is validated at parity with the installer.

#### Scope (In/Out)
- In:
  - Remove `install_project.sh` and any install scripts made dead by ISSUE-022–026.
  - Flip README/CONTRIBUTING install instructions to plugin-first.
  - Final grep/CI guard that no doc or script references the removed installer.
- Out:
  - Any new packaging behavior (all landed in ISSUE-022–026).

#### Acceptance Criteria (DoD)
- [x] Given the repo, when searched, then `install_project.sh` and dead install scripts are gone and nothing references them. *(grep guard enforces; docs/specs + issues.md exempt as history)*
- [x] Given the docs, when read, then plugin install is the primary documented path. *(README Installation/Updating/pack table/tree + both pack READMEs)*
- [x] Given ISSUE-022/023/025/026, when all are done, then this issue proceeds (gated on parity). *(plus ISSUE-035, added after the first parity run)*

#### Implementation Notes
- This is the only destructive step; do not start it until ISSUE-022/023/025/026 have landed (they have) AND a live parity check passes (below).

**Parity checklist (final statuses, 2026-07-22):**
1. ✅ `claude plugin marketplace add` + `claude plugin install claude-dev-kit@claude-dev-kit` succeed (after the author-object + hooks-wrapper manifest fixes).
2. ✅ Checkpoint flow works under the plugin: the Kit Script Root rule (ISSUE-035) resolves the substituted absolute prefix; `checkpoint.sh` reached `verify_checkpoint.py` and failed on phase logic, not path.
3. ✅ Always-on hooks fire (secret_guard blocked a Write; agent_state wrote `.claude/run/events.jsonl`). WorktreeCreate: **contract mismatch found** — creator contract, passive hook removed; native worktree creation confirmed working after removal.
4. ✅ `/freeze`,`/careful`,`/guard` frontmatter hooks block correctly under the plugin (`${CLAUDE_PLUGIN_ROOT}` fallback chain).
5. ✅ Sales pack install auto-installs + enables core ("+ 1 dependency").
6. ✅ Removed `install_project.sh`, `install_packs.py`, `merge_settings.py` (+ tests); docs flipped plugin-first. `validate_pack_manifest.py` deliberately kept (pack-authoring lint, not installer-only). Failure modes tied: install_project (symlink drift — #34 bug class, config overrides per ISSUE-028), install_packs/merge_settings (dead once packs became dependent plugins in ISSUE-025).

#### Tests
- [x] Grep guard: `tests/test_no_installer_references.py` — removed scripts stay gone; no active-surface references.

#### Rollback
`git revert` the removal commit to restore `install_project.sh`. Because the plugin path is already in place, both install methods work again immediately.

---

### ISSUE-028: Remove lint enforcement from the kit

> The kit imposed its own lint/format tooling on every consuming project, which caused friction project-to-project: the `autoformat.py` PostToolUse hook ran `ruff`/`prettier` on every edit and **blocked the edit** (`decision: block`) on any residual lint error, and `install_project.sh` symlinked the kit's `linters/ruff.toml` + `.prettierrc.json` into each project root — overriding the project's own config. Decision (conversation 2026-06-22): the kit should not impose lint; remove it entirely.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec:
- PRD-Ref: none (kit self-development; conversation 2026-06-22)
- Priority: P2
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: chore/remove-lint
- GH-Issue:
- PR: #45
- Depends-On: none

#### Goal
The kit no longer ships, installs, runs, or instructs lint/format tooling. No consuming project is auto-formatted, has edits blocked on lint, or gets kit lint configs symlinked into it.

#### Scope (In/Out)
- In:
  - Delete `project/.claude/hooks/autoformat.py` and remove its wiring from `project/.claude/settings.snippet.json` and `hooks/hooks.json`.
  - Delete `linters/` (`ruff.toml`, `.prettierrc.json`).
  - Remove the ruff/prettier install block and the linter-config symlinks from `scripts/install_project.sh`.
  - Scrub lint instructions from prose: `CONTRIBUTING.md`, `templates/contributing.md`, `templates/test_plan.md`, `agents/qa-designer.md`, `docs/PRD_agent_system_v0.md`.
- Out:
  - `agents/codebase-scanner.md` lint *detection* — kept deliberately. The scanner *reading* a target project's existing lint setup is read-only analysis, not the kit imposing lint; removing it would blind a useful capability.
  - `autotest.py` (tests, not lint) — unchanged.

#### Acceptance Criteria (DoD)
- [x] Given a project the kit installs into, when files are edited, then no autoformat/lint hook runs and no edit is blocked on lint.
- [x] Given `install_project.sh`, when run, then it neither installs ruff/prettier nor symlinks any linter config.
- [x] Given the repo, when grepped, then no lint *tooling* references remain except codebase-scanner's detection list.
- [x] Given the test suite, when run, then it passes (no test depended on lint tooling).

#### Implementation Notes
- `autoformat.py` had no tests, so removal is clean.
- `settings.snippet.json` and `hooks.json` keep `agent_state` + `autotest` PostToolUse hooks; only the autoformat matcher was removed.

#### Tests
- [x] Existing suite green after removal (no lint-specific test existed).

#### Rollback
`git revert` the removal commit to restore `autoformat.py`, `linters/`, the install wiring, and the prose. No data impact.

---

### ISSUE-029: Platform-first delegation of /review, /brainstorm, /bizanalysis to runtime skills

> Held work from a divergent local line (2026-07-16). The local branch implemented these as its own ISSUE-018/019/020 while the remote line spent the same numbers on the ponytail minimality work — main returned to origin, and this issue re-registers the local work under a fresh number.
> **Un-held 2026-07-16** (same-day harness audit): the runtime's /code-review + /security-review (effort tiers, --fix/--comment, ultra) outclass the kit's single-pass reviewer agent, making this the largest platform-overlap in the kit. Moved to Backlog.
> **Done 2026-07-24 — reconciled, not rebased.** The hold branch predated the plugin migration (022–027) and 001/030/031/032, so a git-rebase would have collided across issues.md (729 lines), test_agent_effort.py, and every touched skill template. Instead the 20 net-new delegation artifacts (has_skill/synthesize_*/validate_research_claim/capture_source/lint_skill_cache_order, SPEC-018/019, research_claim template, 3 auditor agents, their tests) were brought over clean, and the reworked skill templates + reviewer/brainstormer/business-analyst agents + telemetry_schema were hand-reconciled onto current main. Reconciliation points: model pins stripped from all 6 touched/new agents (ISSUE-030) → roster 33→36 (test updated); review checkout/push demoted to advisory + new **synthesis-audit** blocking gate added to VERIFIERS and the 031 contract partition; preamble auto-regenerated (032) and the stale `kit_update_check` allowlist dropped; plugin-root allowlists added to the 3 templates (035); the synthesizer now **always** renders the Over-Engineering section (fed by `minimality_findings`) to satisfy main's `verify_review_review` SSOT contract, and the template routes minimality findings there instead of folding into `code_findings`. has_skill.py comment de-referenced the deleted installer (027). 106 delegation guard tests green + full suite.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-018.md, docs/specs/SPEC-019.md
- PRD-Ref: none (kit self-development)
- Priority: P2
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-029-platform-first-delegation
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
Where the Claude Code runtime exposes an equivalent skill, kit skills delegate instead of reimplementing: `/review` → `/code-review` + `/security-review`, `/brainstorm` and `/bizanalysis` → `/deep-research`. Each delegation keeps a degraded-path fallback (probe via `scripts/has_skill.py`) plus a thin synthesis layer that preserves the kit's output contracts.

#### Scope (In/Out)
- In (all already implemented on the hold branch):
  - `scripts/has_skill.py` runtime probe + per-dimension primary/degraded branching.
  - `/review`: runtime delegation, `scripts/synthesize_review_notes.py` (findings.json → canonical review notes), `review-merge-auditor` agent, degraded-path `reviewer` rewrite.
  - `/brainstorm`, `/bizanalysis`: `/deep-research` delegation + `research-auditor` / `synthesizer-auditor` agents.
  - Cache-friendly authoring lint + caching audit guide; feature-matrix S1–S8 / C1–C6 rows documenting the runtime-skill and caching evidence.
- Out:
  - The minimality (over-engineering) axis and tech-debt ledger — already landed on main via the remote ISSUE-018~020 line.

#### Acceptance Criteria (DoD)
- [x] Given a runtime exposing /code-review and /security-review, when /review runs, then both are invoked and their findings survive synthesis verbatim (merge-auditor green). *(synthesize_review_notes preserves severity+evidence verbatim; review-merge-auditor blocks on drops/downgrades/distortions)*
- [x] Given a runtime missing either skill, when /review runs, then the degraded reviewer agent covers exactly the missing dimension(s). *(reviewer.md reworked to per-dimension degraded-only; mixed-mode supported)*
- [x] Given the hold branch, when reconciled onto current main, then the remote minimality axis + tech-debt ledger are reconciled into the delegation flow. *(minimality → always-on Over-Engineering section; debt ledger advisory phase intact)*
- [x] **Predictability guard**: given any probe outcome (both/one/none of the runtime skills present), when /review runs, then a test asserts every review dimension is covered by exactly one path (runtime or degraded) — delegation may never silently no-op a dimension on runtime drift. *(test_review_delegation_guard)*

#### Implementation Notes
- Un-hold = rebase `hold/spec-019-platform-first-delegation` onto main. The branch tip already contains a reviewed semantic merge with the ponytail work (minimality axis as a third reviewer dimension); reuse it rather than re-deriving.
- Known open design question at hold time: whether the minimality axis stays a kit reviewer dimension on the primary path or maps /code-review's simplification findings into the kit tag taxonomy instead (dedupe concern).

#### Tests
- [x] Probe/branching, synthesizer contract, and auditor tests brought over (`test_has_skill.py`, `test_synthesize_review_notes.py`, `test_synthesize_from_deep_research.py`, `test_validate_research_claim.py`, `test_capture_source.py`, `test_research_fabrication_guard.py`, `test_review_delegation_guard.py`, `test_lint_skill_cache_order.py`) — 106 pass; `verify_review_synthesis_audit` added to the 031 contract partition.

#### Rollback
`git revert` the reconciliation commit; the hold branch remains as historical reference.

---

### ISSUE-030: Remove agent model pins — default to `inherit`

> Harness audit 2026-07-16. All 33 agents pin `model: opus` (16) or `model: sonnet` (17); zero use `inherit`/omission. Pins were a guarantee when written; on modern Claude Code they are a ceiling — a session running a stronger model (e.g. Fable 5) spawns subagents that silently downgrade. The kit's own feature matrix (row 2) confirms `inherit` is the CC default.
> **Done 2026-07-23.** Removed `model:` from all 33 core agents (21 opus / 12 sonnet at removal time) **and the 5 sales pack agents** — zero surviving pins, so no rationale comments were needed; the decision "no pin survives" is itself the deliberate one: `effort` tiers (low/medium on extraction agents) are the cost knob, and a cheaper-model pin would re-introduce the ceiling the issue exists to remove. README agent table now shows **Effort** instead of Model, with the inherit rationale and the deterministic-deployment note (single `model` setting / `--model` replaces the old 33 pins — predictability guard). test_agent_effort.py rewritten: pins now require an adjacent `# pin: <rationale>` frontmatter comment to pass; `xhigh` is valid under inherit (auto-fallback, matrix row 1); sales agents included in the lint. Matrix rows 2/3 updated. Note: the ISSUE-001 baseline exercised 0 subagent spawns, so 030's quality effect is unmeasured by that benchmark — evaluate on a /review or /implement run when one occurs.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; harness audit 2026-07-16)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-030-model-inherit
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
Agents follow the session model by default. `model:` appears in an agent file only where a pin is a deliberate, documented decision (e.g. cost control on high-volume extraction agents), not as boilerplate.

#### Scope (In/Out)
- In:
  - Remove `model:` from agent frontmatter (CC defaults to `inherit`), or set `model: inherit` explicitly where self-documentation is preferred.
  - Decide per-agent whether any sonnet pins stay for cost reasons; document each surviving pin with a one-line rationale comment in the agent file.
  - Keep `effort:` tiers as the per-agent knob (they compose with any session model).
  - Update `tests/test_agent_effort.py` (currently asserts every agent has a model in VALID_BY_MODEL) to accept omitted/inherit.
  - Update the feature-matrix consumer note (row 2) and README agent docs if they state pins.
- Out:
  - Effort tier values (landed in ISSUE-015; unchanged).
  - fallbackModel chain (unchanged).

#### Acceptance Criteria (DoD)
- [x] Given a session on any model, when a kit agent spawns, then it runs the session model unless its file documents a deliberate pin. *(zero pins remain)*
- [x] Given the agents/ dir, when grepped for `model:`, then every remaining pin has an adjacent rationale. *(vacuously true; lint enforces `# pin:` for any future pin)*
- [x] Given the test suite, when run, then it passes with omitted/inherit models accepted.
- [x] **Predictability guard**: given a production deployment that needs deterministic agent behavior, when it sets the model once in project settings (single control point, documented in README), then all inherit-agents follow it — restoring the old 33-pin guarantee from one place. *(README "Deterministic deployments" note)*

#### Implementation Notes
- Bedrock/Vertex caveat (matrix row 3): `opus` alias resolves differently there; `inherit` sidesteps the alias-drift problem entirely.
- `xhigh` effort on a session model that caps at `high` auto-falls-back (matrix row 1) — no guard needed.

#### Tests
- [x] test_agent_effort.py updated: model omitted/inherit is valid; surviving pins require `# pin:` rationale and validate against VALID_BY_MODEL; sales agents covered; README table asserted Effort-not-Model.

#### Rollback
`git revert` — pins are plain frontmatter lines.

---

### ISSUE-031: Checkpoint diet — demote existence-check gates to advisory

> Harness audit 2026-07-16. 61 "CHECKPOINT — MANDATORY — NEVER SKIP" gates across skills (11 each in /implement and /review). The behavior gates (tests run, TDD red, hollow-test detection, Figma computed-style suite) verify things a model cannot self-certify — keep them blocking. The existence checks (GH issue field populated, worktree exists, code changed, registry status set) verify steps modern models perform reliably, and their hard-STOP semantics forbid autonomous recovery: one false negative halts the whole pipeline instead of letting the model fix and continue.
> **Done 2026-07-23.** Final partition of the 48 registered (skill, phase) verifiers: **18 advisory** — implement issue/worktree/code/push/pr/registry, review checkout/push, and worktree/push in each of diagnose/refactor/devops/migrate/testgen — vs **30 blocking** (implement test-plan/figma/tests-written/red/test, the full review artifact+Figma suite, all ship phases, generic test/validate, uiux context/philosophy/system; review/debt stays advisory-by-internal-design outside ADVISORY_PHASES). Mechanism: verify_checkpoint.py `ADVISORY_PHASES` — a failed advisory verifier prints `ADVISORY: … report, self-correct, then continue` and exits 0; verifier internals and names untouched (telemetry comparability preserved — the ISSUE-001 trace records checkpoint pass/fail either way). Skill text converted mechanically per tier: 18 block headers → "CHECKPOINT — ADVISORY (report & continue)" with continue-wording, per-block STOP lines swapped, two-tier Checkpoint Rules intro in 8 skills + the tier-2/3 preamble pattern. **Predictability guard delivered**: tests/test_verify_checkpoint_contract.py enumerates the exact 48-phase partition (exact-set equality on both tiers), asserts exit-code behavior for both tiers, and lints generated skill text wording per tier — no gate can change tier silently.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; harness audit 2026-07-16)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-031-checkpoint-diet
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
Blocking checkpoints exist only where they verify behavior the model cannot self-certify. Existence-style checks become advisory (report-and-continue, modeled on the ISSUE-020 debt checkpoint: always exit 0, surface findings) or are folded into the nearest behavior gate.

#### Scope (In/Out)
- In:
  - Classify all 61 checkpoints as behavior vs existence (starting split from the audit: keep test/red/tests-written/test-quality/figma-compliance/computed-styles/structural-match/layout/visual-diff blocking; demote issue/worktree/code/registry/checkout/push/pr).
  - Demoted phases: verify_checkpoint.py returns 0 with a warning line; SKILL.md.tmpl text changes from "STOP immediately" to "report and self-correct, then continue".
  - Regenerate skills via gen_skills.py.
- Out:
  - Removing checkpoint.sh plumbing (the advisory path reuses it).
  - Sprint orchestration logic (sprint has no checkpoints).

#### Acceptance Criteria (DoD)
- [x] Given a demoted phase that fails, when the skill runs, then the model is instructed to fix and continue rather than halt. *(ADVISORY line + exit 0; skill text per-tier)*
- [x] Given a behavior gate that fails, when the skill runs, then it still hard-blocks. *(exit 1, STOP wording kept)*
- [x] Given verify_checkpoint tests, when run, then advisory phases assert exit 0 + warning output.
- [x] **Predictability guard**: given the blocking set (test/red/tests-written/test-quality/figma-compliance/computed-styles/structural-match/layout/visual-diff), when any phase's blocking/advisory classification changes, then a test enumerating the full set fails — no gate can be demoted silently. *(exact-partition + wording lint in test_verify_checkpoint_contract.py)*

#### Implementation Notes
- Precedent: the `debt` phase (ISSUE-020) already implements the advisory pattern ("Always exits 0 ... Does NOT block").
- Keep the checkpoint *names* stable so telemetry (ISSUE-001, if un-deferred) can compare before/after failure rates. *(kept; ISSUE-001 landed first — its trace records checkpoint verdicts either way)*

#### Tests
- [x] test_verify_checkpoint_contract.py: exact-partition contract table + exit-code behavior per tier + generated-text wording lint; legacy marker-count tests updated to count both tiers.

#### Rollback
`git revert`; checkpoint.sh interface is unchanged.

---

### ISSUE-032: Move per-skill startup checks to a SessionStart hook + slim skill preambles

> Harness audit 2026-07-16. Every one of the 28 generated SKILL.md files embeds a 35–85 line preamble (~1.3k duplicated lines), and every skill invocation re-runs `kit_update_check.py` and the contributor-mode config check. On modern CC these are session-level concerns: run them once in a SessionStart hook, keep skill bodies as task instructions.
> **Done 2026-07-23.** (1) `project/.claude/hooks/session_start.py`: runs kit_update_check (prints only when an update exists) + contributor-mode detection (injects the field-report instructions only when ON — zero context cost when off); kit-root resolution is plugin-first (`CLAUDE_PLUGIN_ROOT` → `HOOK_ROOT` → own-location fallback for the standalone kit repo); never blocks session start. Wired into plugin `hooks.json` and standalone `settings.snippet.json`. **Live-verified**: a plugin-installed headless session quoted the injected CONTRIBUTOR MODE line from its context. (2) Preamble diet: dropped Kit Update Check + Contributor Mode (moved to hook) and Self-Review Requirements (generic for modern models; /review's own mandatory self-review lives in the reviewer flow), slimmed Behavioral Rules to the one kit-specific line (gh auth) as "Kit Rules", compressed Kit Script Root wording. **Total preamble duplication 1385 → 618 lines (56%)**; tier1 46→17, tier2 83→47, tier3 96→60. Budget lint (≤700 lines) prevents regression; orphan-reference guard asserts no generated skill still mentions the moved sections; `kit_update_check` removed from 10 allowed-tools lists. Matrix row 4e records SessionStart (doc + local, fires headless).

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; harness audit 2026-07-16)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-032-sessionstart-preamble-diet
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
Skill bodies contain task instructions only. Session-level startup (update check, contributor mode detection, project context detection) runs once per session via hooks; per-skill preamble shrinks to the patterns the specific tier actually uses (checkpoint/worktree/registry for pipeline skills).

#### Scope (In/Out)
- In:
  - Add a SessionStart hook entry (hooks/hooks.json + project/.claude/settings.snippet.json) running kit_update_check.py and contributor-mode detection once.
  - Trim preambles.py: drop Kit Update Check + Contributor Mode from all tiers; drop Behavioral Rules lines that duplicate CLAUDE.md-level guidance; keep tier-2/3 operational patterns (checkpoint, worktree, registry, self-review) where the skill uses them.
  - Regenerate all skills; verify no skill lost an instruction it references (grep for orphaned mentions of removed sections).
- Out:
  - The gen_skills.py generation mechanism itself (kept).
  - hooks.json always-on guards (agent_state, secret/dangerous — unchanged).

#### Acceptance Criteria (DoD)
- [x] Given a new session, when it starts, then the update check runs exactly once (hook), and no skill invocation re-runs it. *(preamble no longer instructs it; allowlists cleaned)*
- [x] Given the generated skills, when line-counted, then total preamble duplication drops by ≥50%. *(1385 → 618 lines, 56%; ≤700 budget lint)*
- [x] Given contributor mode enabled, when any skill runs, then field-report behavior still works (detection moved, behavior preserved). *(hook injects the instructions once per session; live-verified in a plugin-installed session)*

#### Implementation Notes
- Plugin path: SessionStart hook must resolve scripts via ${CLAUDE_PLUGIN_ROOT} (ISSUE-023 pattern).
- Matrix row 4c confirms SessionEnd/Stop exist; verify SessionStart is available at the targeted build and add a matrix row for it as part of this issue. *(done — row 4e, fires in headless too)*
- Deviation: Project Context Detection stayed in the preamble (6 lines, skill-relevant at task time); Self-Review Requirements was dropped rather than kept (generic modern-model behavior; /review's own self-review flow is in the reviewer instructions).

#### Tests
- [x] test_lifecycle_hooks.py extended: SessionStart entries in both configs; session_start.py unit-tested (silent path, update+contributor path, no-kit-root no-op).
- [x] gen_skills output test: orphan-reference guard over all generated skills; preamble budget lint in test_preambles.py.

#### Rollback
`git revert` + regenerate skills; hook entry removal restores per-skill checks.

---

### ISSUE-033: Learning loop on Claude Code native memory — supersedes ISSUE-003

> Harness audit 2026-07-16. The kit's learning surface (`docs/review_lessons.md` + planned patterns.jsonl promotion, ISSUE-003) never accumulated a single [RL-NNN] entry, while Claude Code shipped a native persistent per-project memory directory with an index (MEMORY.md) that loads across sessions. Redesign the loop on the platform primitive instead of a bespoke store.
> **Done 2026-07-24.** Mechanism confirmed via claude-code-guide against official docs: native memory lives at `~/.claude/projects/<project>/memory/` (overridable by the `autoMemoryDirectory` setting); `MEMORY.md` (first 200 lines / 25KB) auto-loads at session start; memory files are written with the normal Write/Edit tools and auto-indexed. **Critical caveat verified**: subagents spawned via Task do NOT inherit the main conversation's auto memory — so the loop cannot rely on recall alone for the kit's separate-context agents. Implementation: (1) /review step 5.5 records each preventable pattern as a **review lesson in native memory** (topic file `review-lessons.md` + a `## Review Lessons` pointer in MEMORY.md; one fact per entry with Why + How-to-apply; dedup-in-place against the index; no RL-NNN IDs, no Frequency counter, no `registry_edit.sh`). (2) The 26 consuming agents + the kickoff/sprint/implement/testgen skills were reworded from "read docs/review_lessons.md (if exists)" to "apply recalled review lessons (native memory); when running as a separate-context subagent, the calling skill injects the relevant lessons into your prompt". (3) ui-reviewer's own RL-NNN learning flow converted to the native convention; planner/team-lead RL-NNN references retitled to lesson-by-title. (4) `docs/review_lessons.md` registry + `templates/review_lessons.md` retired (0 entries ever); README/docs/roadmap updated.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; supersedes ISSUE-003)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-033-native-memory-learning
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
Review learnings persist in Claude Code's native memory (one fact per file + MEMORY.md index) instead of docs/review_lessons.md, and get recalled automatically in later sessions without kit-side preamble injection.

#### Scope (In/Out)
- In:
  - /review Learning Extraction step writes preventable patterns as native memory files (type: feedback/project) with Why/How-to-apply, replacing the review_lessons.md registry_edit flow.
  - reviewer/planner agent prompts drop "read docs/review_lessons.md" in favor of relying on recalled memories (plus an explicit memory-dir read where separate-context agents don't get recall).
  - Migration note: review_lessons.md format retired; no data to migrate (0 entries).
- Out:
  - ISSUE-002's eval gate (still independent).
  - Cross-project/team-shared memory (out of scope; native memory is per-project).

#### Acceptance Criteria (DoD)
- [x] Given a review that finds a preventable pattern, when Learning Extraction runs, then a memory entry + MEMORY.md pointer are written and no review_lessons.md write occurs. *(step 5.5 rewritten; legacy-registry guard test)*
- [x] Given a later session reviewing similar code, when the reviewer runs, then the stored pattern is available to it (recall in main session; injected by the skill for separate-context subagents — the verified no-auto-recall caveat).
- [x] Given the kit docs, when grepped, then review_lessons.md references are gone or marked historical. *(only retired-mentions remain; template removed; README/docs updated)*

#### Implementation Notes
- Caveat CONFIRMED: subagents spawned via Task do not receive automatic memory recall (official sub-agents docs) — the calling skill injects relevant lessons into the subagent prompt; agent text updated to expect that.
- Duplicate-prevention: native convention (check the MEMORY.md index before writing; update in place) — no [RL-NNN] Frequency counter.
- On-disk path is documented but not API-guaranteed; skill text routes through the model's memory capability / the `autoMemoryDirectory` setting rather than hard-coding, to stay portable across the plugin install.

#### Tests
- [x] test_integration: template retired; legacy-registry guard (no `registry_edit.sh docs/review_lessons` / `[RL-NNN]`); agent/skill references assert the native "review lessons" convention.

#### Rollback
Revert skill/agent text; memory files already written are inert data.

---

### ISSUE-034: Agent roster diet — consolidate thin persona agents

> Harness audit 2026-07-16 (registered 2026-07-21). Roughly 16 of the 33 agents are thin personas — a role header plus a generic checklist in 60–100 lines (e.g. diagnostician, prd-writer, migrator, brainstormer, devops, business-analyst) — with no instructions a modern session model doesn't already follow. Each separate agent costs an orchestration hop (spawn + context handoff + result relay) and a maintenance surface (frontmatter, effort tier, tests) without a measurable quality contribution. ISSUE-013 (ui-reviewer/design-auditor merge) is the precedent: consolidation raised quality by sharpening boundaries.
> **Done 2026-07-24.** Investigation corrected the premise: the "~16 thin" count assumed each persona is a live orchestration hop, but the coupling map showed most are NOT Task-invoked — they are either **inline skills** (`/diagnose`, `/migrate`, `/refactor`, `/prd` carry the full workflow and have no `Task` in allowed-tools, so they *cannot* spawn their persona) or **sprint routing labels** (the routing table dispatches the *skill*, not the agent). So the real cost is maintenance surface, not spawn overhead. **Absorbed 4 genuinely-dead persona files** — `diagnostician`, `migrator`, `refactorer`, `prd-writer` (verified: no `subagent_type:` spawn, no Task caller, skills carry the work) — grafting each one's distinctive discipline into its skill as an "Execution Principles" section (root-cause-before-fix + fail-before/pass-after regression test; one-major-bump + per-step rollback migrations; behavior-preserving one-transformation-per-commit refactor; PRD section-completeness + no-invented-requirements). Roster **36→32**. team-lead's test-failure path rerouted from "invoke diagnostician agent" to "run /diagnose". **Kept, with rationale** (classification table below).
>
> | Agent(s) | Verdict | Rationale |
> |---|---|---|
> | diagnostician, migrator, refactorer, prd-writer | **absorb** | dead files — never invoked; skill carries the workflow; discipline grafted in |
> | research-auditor, review-merge-auditor, synthesizer-auditor | keep | separate-context refute-first graders — the predictability guard forbids collapsing a grader into the graded |
> | reviewer, developer, architect, planner, team-lead | keep | substantive differentiated methodology + separate-context/effort control |
> | uiux-developer, mobile-uiux-developer, desktop-uiux-developer, figma-converter | keep | large design-system/prototype methodology; sprint dispatches the first two by name |
> | ui-reviewer, design-auditor, a11y-auditor, qa-designer, test-generator | keep | distinct review/QA lenses with separate-context value (ISSUE-013 precedent) |
> | scan-analyst, scan-architect, scan-data-modeler, scan-qa-designer, scan-planner | keep | /scan's real 4-pass per-domain pipeline; merging would lose separate context per pass |
> | codebase-scanner, data-modeler, requirement-analyst, ux-designer, issue-writer, documenter, copywriter, devops | keep | invoked by name from kickoff/scan/ship/uiux/issue skills; carry per-domain methodology |
> | brainstormer, business-analyst | keep | ISSUE-029 degraded-path research agents, freshly guard-tested (removing them would fight 029) |

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; harness audit 2026-07-16)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-034-agent-roster-diet
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
An agent file exists only where it carries differentiated instructions the calling skill cannot express inline (distinct tool restrictions, a real methodology, or an adversarial/separate-context role). Thin personas are absorbed into their calling skill's prompt or merged into a neighboring substantive agent.

#### Scope (In/Out)
- In:
  - Classify all 33 agents: **keep** (differentiated methodology or separate-context guarantee — e.g. reviewer, developer, architect, the auditor family, uiux developers), **absorb** (persona folds into the calling skill's Task prompt), **merge** (two near-duplicate roles become one, per ISSUE-013).
  - Apply absorb/merge; regenerate skills; update HEAVY/LIGHT sets and the roster count in `tests/test_agent_effort.py`.
  - Update README agent roster docs and the issues.md header count.
- Out:
  - Adding new agents or changing kept agents' instructions beyond merge reconciliation.
  - Skill-level flow changes (which phases run) — this issue only changes who executes them.

#### Acceptance Criteria (DoD)
- [x] Given the classification table (above), when reviewed, then every removed agent has a stated absorb target and every kept agent a one-line differentiation rationale.
- [x] Given a skill whose agent was absorbed, when it runs, then the same phase executes inline with no output-contract change (the 4 skills were already inline; discipline grafted; skill-text test added).
- [x] Given the test suite, when run, then roster-count (32) and HEAVY assertions match the new roster.
- [x] **Predictability guard**: separate-context roles that prevent self-grading (the 3 auditors, pilot-gate critic) are all in the keep set — no grader collapsed into the graded.

#### Implementation Notes
- Sequenced after ISSUE-030 (pins already stripped) and ISSUE-029 (auditors added, brainstormer/business-analyst reworked) — so this diff is purely the 4 absorptions + reroute.
- Absorb-not-delete honored: each persona's Quality-Criteria/Self-Review essence grafted into its skill as "Execution Principles".
- Scan-family and brainstormer/business-analyst evaluated and **kept** (see table) — the audit's merge suggestions were higher-risk/lower-value than estimated, or entangled with freshly-landed 029 work.

#### Tests
- [x] test_agent_effort.py: roster 32 + HEAVY minus diagnostician/refactorer.
- [x] test_integration: absorbed agents dropped from param lists; diagnostician self-review test → diagnose-skill-carries-principles test; sprint-table assertion updated.

#### Rollback
`git revert` restores agent files and skill text; no state migration.

---

### ISSUE-035: Plugin-resolved skill entry commands — make `scripts/` invocations work under plugin install

> ISSUE-027's live parity run (2026-07-22) proved this empirically: in a plugin-only project, a headless session sees `$CLAUDE_PLUGIN_ROOT` **empty in the model's shell** and `bash scripts/checkpoint.sh` fails with "No such file or directory". Every generated skill instructs project-relative `scripts/` commands (checkpoint/wt_setup/wt_cleanup/registry_edit/kit_update_check), so all 10 checkpoint-bearing skills are broken for plugin users. This is the rewrite ISSUE-023 explicitly deferred to ISSUE-026 ("rewriting the skill *entry* command strings to a plugin-resolved form"), which 026 never picked up. Contrast: skill-*frontmatter* hooks DO resolve — the guard skill's `$CLAUDE_PLUGIN_ROOT`-first fallback chain was verified live. The gap is model-shell-facing skill text only.
> **Done 2026-07-22.** Spike answer: CC substitutes `${CLAUDE_PLUGIN_ROOT}` (braces form only) as **load-time text replacement** in plugin skill bodies; `$CLAUDE_PLUGIN_ROOT` stays literal and the env var is never exported to the shell. Implementation: (1) new **Kit Script Root** preamble section in all tiers — shows `Kit root: ${CLAUDE_PLUGIN_ROOT}`, which becomes an absolute path under plugin install, with the rule "absolute path → prefix all kit script commands; literal placeholder → standalone, run as written" (absolute prefix also fixes worktree cwd); (2) plugin-root patterns appended to 11 templates' allowed-tools; (3) **bonus root-cause fix**: gen_skills.py put the AUTO-GENERATED header *above* frontmatter — CC requires frontmatter at byte 0, so all 25 generated skills' frontmatter (name/description/allowed-tools) was being silently dropped under the plugin; header now goes below the block. Sandbox note: executing plugin-root scripts via absolute path works headless (only directory *listing* outside workdir was sandbox-blocked). Copy/materialize design (SessionStart hook) was probed viable but rejected — scripts referencing kit-root resources (templates/ etc.) would break outside the full tree. Live AC run: kit skill preamble showed the substituted absolute root; kit_update_check exit 0; checkpoint.sh reached verify_checkpoint.py and failed on *phase logic* ("issues.md not found"), not ENOENT. `claude plugin validate` clean for core + sales.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; ISSUE-027 parity run 2026-07-22)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-035-plugin-resolved-skill-commands
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
The script invocations that generated skills instruct the model to run resolve the kit root under both layouts — plugin install (no project `scripts/`) and standalone (symlinked `scripts/`) — so a plugin-only project can execute every checkpoint/worktree/registry command end-to-end.

#### Scope (In/Out)
- In:
  - **Spike first (~1h)**: determine whether CC substitutes `${CLAUDE_PLUGIN_ROOT}` inside SKILL.md *body* text at load time. If yes → gen_skills.py emits substituted absolute commands with a standalone fallback. If no → materialize a stable kit-root pointer once per session (e.g. a SessionStart hook or preamble step writes `.claude-kit/kit_root`) and route commands through it.
  - Update the gen_skills.py command constants (CHECKPOINT_CMD, WORKTREE_SETUP, WORKTREE_CLEANUP, REGISTRY_UPDATE) + the preamble's `kit_update_check.py` / `kit_config.py` invocations; regenerate all 28 skills.
  - Keep every command **prefix-matchable** for `allowed-tools` allowlists (the reason checkpoint.sh exists) and regenerate the frontmatter allowlists to match.
  - Add frontmatter to the 5 sales pack skills (`claude plugin validate` warnings from the parity run).
- Out:
  - Deleting install_project.sh (ISSUE-027 — unblocked by this issue).
  - Checkpoint blocking/advisory semantics (ISSUE-031).

#### Acceptance Criteria (DoD)
- [x] Given a plugin-only scratch project, when a headless session runs the skill-instructed checkpoint command, then verify_checkpoint.py executes (exit reflects phase logic, not ENOENT). *(live-verified 2026-07-22)*
- [x] Given a standalone project (symlinked scripts/), when the same commands run, then behavior is unchanged — no regression. *(commands unchanged for standalone; full suite green)*
- [x] Given the regenerated skill frontmatter, when permission allowlists are checked, then every script command remains prefix-matchable. *(relative forms kept; plugin-root forms are additional prefix patterns)*
- [x] Given `claude plugin validate ./packs/sales`, when run, then zero frontmatter warnings. *(root cause was the header-above-frontmatter bug, not missing frontmatter)*

#### Implementation Notes
- Evidence probe (reproduce): `claude plugin marketplace add <repo>` → install into a scratch project (`--scope local`) → `claude -p 'run: echo "[$CLAUDE_PLUGIN_ROOT]" && bash scripts/checkpoint.sh'` → `[]` + ENOENT.
- checkpoint.sh itself is already plugin-aware (KIT_ROOT prefers `${CLAUDE_PLUGIN_ROOT}`, ISSUE-023) — the wrappers are fine; only the *instructions telling the model where the wrappers live* are stale.
- Coordinate with ISSUE-032: if its SessionStart hook lands first, that hook is the natural place to write the kit-root pointer; don't build a second session-init surface.

#### Tests
- [x] Skill-text lint (tests/test_plugin_root_resolution.py): every generated skill instructing `scripts/` commands carries the Kit Script Root section + placeholder; allowed-tools carry plugin-root patterns; frontmatter at byte 0.
- [x] Root-resolution unit test covers both layouts (CLAUDE_PLUGIN_ROOT set / unset) via checkpoint.sh subprocess probes.

#### Rollback
`git revert` the gen_skills change + regeneration commit; standalone layout keeps working throughout.

---

### ISSUE-036: Renumber duplicated /review steps 3.8–3.10 + name the brainstorm snapshot directory

> 4-way repo audit 2026-08-10 (findings 1 + 12). `skills/review/SKILL.md.tmpl` reuses step numbers 3.8–3.10 twice: the Figma cluster (layout tmpl:75, visual-diff tmpl:82, debug-images tmpl:90) and the UI/design/a11y cluster (ui-review tmpl:100, design-audit tmpl:111, a11y tmpl:118). The synthesis step's "Figma 3.5–3.10" cross-reference is therefore ambiguous — a model following the skill can conflate the two clusters. Finding 12 is homed here as the same class of skill-text precision fix: brainstorm tmpl:23 passes the research-auditor a vague "snapshot directory" where bizanalysis names the canonical `docs/references/research/`.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-10 repo audit)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-036-review-step-renumber
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/50
- PR: https://github.com/pillip/claude-dev-kit/pull/57
- Depends-On: none

#### Goal
The /review skill has a single strictly increasing step sequence with unambiguous cross-references, and the brainstorm degraded path names `docs/references/research/` explicitly.

#### Scope (In/Out)
- In:
  - Renumber the second 3.8/3.9/3.10 cluster in `skills/review/SKILL.md.tmpl` (ui-review tmpl:100, design-audit tmpl:111, a11y tmpl:118) to 3.11–3.13; shift synthesize (tmpl:124) and merge-audit (tmpl:129) from 3.11/3.12 to 3.14/3.15.
  - Verify the synthesis step's "Figma 3.5–3.10" cross-reference is exact after renumbering (it becomes unambiguous once the UI cluster moves); update any other in-file step references.
  - Update the "Figma 3.5-3.10" mention in `tests/test_review_delegation_guard.py` docstring/comments to match.
  - Finding 12 (homed here): `skills/brainstorm/SKILL.md.tmpl:23` — replace "snapshot directory" in the research-auditor inputs with the canonical `docs/references/research/` (matching bizanalysis tmpl:33).
  - Regenerate via `python3 scripts/gen_skills.py`.
- Out:
  - Checkpoint phase names/plumbing — phases are name-based (`--phase ui-review` etc.), untouched.
  - Any flow/ordering change to what the steps do.

#### Acceptance Criteria (DoD)
- [ ] Given the regenerated `skills/review/SKILL.md`, when all `3.N)` step numbers are extracted in document order, then the sequence is strictly increasing with no duplicates.
- [ ] Given the synthesis step (now 3.14), when its cross-references are read, then "Figma 3.5–3.10" resolves to exactly the Figma cluster and the UI/design/a11y outputs are referenced by their new numbers.
- [ ] Given the regenerated `skills/brainstorm/SKILL.md`, when the degraded-path research-auditor invocation is read, then its inputs name `docs/references/research/` and the phrase "snapshot directory" no longer appears.

#### Implementation Notes
- Edit the `.tmpl` files only; `SKILL.md` files are generated artifacts (regenerate, never hand-edit — CI's `gen_skills.py --dry-run` freshness gate catches divergence).
- `capture_source.py` already writes to `docs/references/research/`, so the brainstorm wording change is documentation-of-truth, not behavior.
- Grep the tmpl for every `3.8`/`3.9`/`3.10`/`3.11`/`3.12` occurrence before and after — cross-references may hide in checkpoint blockquotes and NEVER-lists.

#### Tests
- [ ] New assertion in `tests/test_review_delegation_guard.py` (or a small new test): parse generated `skills/review/SKILL.md` step numbers, assert strict monotonicity / no duplicates — a regression guard for future step insertions.
- [ ] Text assertion: brainstorm SKILL.md degraded path contains `docs/references/research/`.

#### Rollback
`git revert` — text-only change to templates + regenerated skills.

---

### ISSUE-037: Stop injecting version-pinned plugin paths from the SessionStart hook

> 4-way repo audit 2026-08-10 (finding 2). `project/.claude/hooks/session_start.py:62-71` resolves the kit root (which under plugin install is the version-pinned cache dir, e.g. `…/cache/claude-dev-kit/claude-dev-kit/0.2.0/`) and bakes that absolute path into the contributor-mode instruction it prints into session context. When the plugin updates and old cache dirs are GC'd, the injected command hits ENOENT; when the old dir survives, the model silently runs a stale copy of `contributor_report.py`.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-10 repo audit)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-037-session-start-unpinned-path
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/51
- PR: https://github.com/pillip/claude-dev-kit/pull/58
- Depends-On: none

#### Goal
The SessionStart hook's injected contributor-mode instruction contains no version-pinned absolute path, so the invocation always resolves to the currently installed kit version under both plugin and standalone layouts.

#### Scope (In/Out)
- In:
  - Rework the contributor-mode branch of `project/.claude/hooks/session_start.py` so the printed instruction is version-stable (see Implementation Notes for the resolution options).
  - Keep standalone behavior working (repo-path kit roots are not version-pinned; today's output is fine there).
  - Unit test guarding against version-pinned paths in hook output.
- Out:
  - The kit-update-check branch of the hook (prints informational text only, no command).
  - Contributor-report mechanics (`scripts/contributor_report.py` itself unchanged).

#### Acceptance Criteria (DoD)
- [ ] Given `CLAUDE_PLUGIN_ROOT` pointing at a version-pinned cache dir (fake fixture), when the hook prints contributor-mode instructions, then the output contains no `/cache/…/<semver>/` absolute path segment.
- [ ] Given the plugin was updated and the old cache dir removed, when the model follows the injected instruction later in the session, then it resolves the current version's `contributor_report.py` (no ENOENT, no stale copy).
- [ ] Given a standalone kit checkout (no `CLAUDE_PLUGIN_ROOT`), when the hook runs with contributor mode ON, then the instruction still yields a working invocation — no regression.

#### Implementation Notes
- **Caveat from ISSUE-035 (verified)**: `${CLAUDE_PLUGIN_ROOT}` load-time text substitution applies to plugin *skill bodies* only, and the env var is NOT exported to the model's shell — so printing a literal `$CLAUDE_PLUGIN_ROOT` in hook stdout will NOT resolve in Bash. The naive fix is a non-fix; verify whatever you emit actually executes.
- Candidate approaches: (a) reference the skill preamble's **Kit Script Root** section ("run `python3 <kit-root>/scripts/contributor_report.py` where <kit-root> is the Kit Script Root shown in your active skill preamble") — skills already carry the load-time-substituted absolute root; (b) print an instruction that re-resolves at command time through a stable, non-versioned location if the marketplace cache exposes one (verify before relying on it). Pick the option that survives cache GC and degrades gracefully standalone.
- The hook must keep its "never fail, every path exits 0" contract.

#### Tests
- [ ] Subprocess test: run the hook with a fake version-pinned `CLAUDE_PLUGIN_ROOT` fixture (containing `scripts/kit_update_check.py` + contributor mode ON) and assert stdout matches no `cache/.+/\d+\.\d+\.\d+/` pattern.
- [ ] Standalone-layout test: hook output still names a resolvable invocation for the repo layout.

#### Rollback
`git revert` the hook change; the old behavior is degraded but functional within a single un-GC'd version.

---

### ISSUE-038: Cache the autotest hook's test index + debounce repeat runs

> 4-way repo audit 2026-08-10 (finding 3). `project/.claude/hooks/autotest.py` pays a heavy per-edit cost: on EVERY Write/Edit it re-walks the tests tree and reads every test file to find related tests (`find_related_python_tests` lines 195-233 — full `os.walk` + `open().read()` per test file; `find_related_js_tests` lines 236-271 walks the whole project minus node_modules), then synchronously runs up to 5 unit tests (30s timeout each) + 2 E2E (60s). A busy editing session pays this repeatedly for the same modules.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-10 repo audit)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-038-autotest-index-cache
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/52
- PR: https://github.com/pillip/claude-dev-kit/pull/59
- Depends-On: none

#### Goal
Repeated Write/Edit events reuse a cached module-to-test-file index instead of re-walking and re-reading the test tree, and rapid successive edits to the same module do not re-run identical tests within a debounce window.

#### Scope (In/Out)
- In:
  - Build a cached index (module name → related test files) for both the Python and JS paths, persisted per project (e.g. under `.claude/run/`, which ISSUE-043 gitignores) with invalidation by tests-dir mtime scan or a short TTL.
  - Debounce: skip re-running the same (module → test set) pair when the previous run completed within the window and the test files are unchanged.
  - Keep existing behavior knobs: `MAX_RELATED_TESTS = 5`, per-test timeouts, block-on-failure semantics.
- Out:
  - Changing WHICH tests are selected (matching semantics stay: module-name containment).
  - Async/background execution — runs stay synchronous; this issue only removes redundant work.

#### Acceptance Criteria (DoD)
- [ ] Given a warm index, when a Write/Edit event fires for an already-indexed module, then the hook performs no full tests-tree walk (assert via monkeypatched `os.walk` call count in unit tests).
- [ ] Given a test file added or modified after the index was built, when the next event fires past the invalidation boundary, then the index refreshes and the new/changed test is discoverable.
- [ ] Given two edits to the same module within the debounce window with unchanged tests, when the second event fires, then the duplicate test execution is skipped.
- [ ] Given a test failure on the first edit, when the module is edited again, then the tests DO re-run (failures must never be debounced into silence).

#### Implementation Notes
- Files: `project/.claude/hooks/autotest.py` (find_related_python_tests / find_related_js_tests + a new small cache module or inline helpers).
- Cache keying: project root + tests-dir mtimes is cheap and correct enough; do not hash file contents on the hot path.
- The hook runs as a fresh process per event, so the index must live on disk, not in memory; keep reads/writes best-effort (corrupt/missing cache → rebuild, never crash — same fail-soft contract as the other hooks).
- Debounce state can live in the same run-dir file; store (module, test-set hash, last-run ts, last result).

#### Tests
- [ ] Unit tests with `tmp_path` project fixtures: warm-index walk-count assertion (monkeypatched os.walk), invalidation on new test file, debounce skip, failure-is-never-debounced.
- [ ] Corrupt-cache test: garbage index file → rebuild, exit clean.

#### Rollback
`git revert`; delete stale `.claude/run/` index files (inert data).

---

### ISSUE-039: Harden security-guard hooks against malformed stdin

> 4-way repo audit 2026-08-10 (finding 4). `secret_guard.py:45` and `dangerous_command_guard.py:35` call `json.loads(sys.stdin.read())` unguarded — a malformed payload raises an unhandled traceback and the guard is silently skipped (fail-open with no signal). `run_cleanup.py`/`session_start.py` already wrap their stdin parse. Latent footgun to document while in here: these guards block via **stdout JSON** (`{"decision": "block"}`), so a shell `|| true` wrapper around them is currently harmless — but if anyone converts them to exit-code-2 blocking, that wrapper would silently neutralize the guard.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-10 repo audit)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-039-guard-stdin-hardening
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/60
- PR: https://github.com/pillip/claude-dev-kit/pull/63
- Depends-On: none

#### Goal
Both security guards survive malformed stdin without a traceback, emit a visible stderr diagnostic when they skip (so fail-open is loud, not silent), and carry an in-file comment documenting the stdout-JSON blocking mechanism and the `|| true` / exit-code-2 footgun.

#### Scope (In/Out)
- In:
  - Wrap the stdin parse in `project/.claude/hooks/secret_guard.py` main() and `project/.claude/hooks/dangerous_command_guard.py` main(): on parse failure, print a one-line diagnostic to stderr (e.g. "secret_guard: malformed hook payload — guard skipped") and exit 0.
  - Add a comment block in both files documenting: blocking happens via stdout JSON, exit code stays 0; therefore `|| true` wrappers are harmless today, and converting to exit-code-2 blocking requires removing any such wrappers first.
- Out:
  - Changing detection patterns or blocking semantics.
  - Converting to exit-code-2 blocking (explicitly NOT doing that — just documenting the trap).

#### Acceptance Criteria (DoD)
- [ ] Given malformed or empty stdin, when either guard runs, then it exits 0 with no traceback and prints a parse-failure diagnostic to stderr.
- [ ] Given a valid Write payload containing a secret pattern, when secret_guard runs, then the stdout block JSON is emitted exactly as before — no regression.
- [ ] Given a valid Bash payload with a dangerous command, when dangerous_command_guard runs, then blocking works exactly as before — no regression.

#### Implementation Notes
- Mirror the existing pattern in `run_cleanup.py`/`session_start.py` (try/except around the parse), but do NOT swallow silently — these are security guards; the skip must leave a trace on stderr.
- Keep stderr (not stdout) for the diagnostic: stdout is the hook's decision channel and must stay clean JSON-or-nothing.

#### Tests
- [ ] Subprocess tests: pipe garbage (`not-json`, empty, truncated JSON) into each guard → assert rc 0, empty stdout, stderr contains the skip diagnostic.
- [ ] Existing happy-path tests (secret detected / dangerous command blocked) still pass unchanged.

#### Rollback
`git revert` — two small hook files, no state.

---

### ISSUE-040: Sweep README staleness — version, roster, retired install diagrams

> 4-way repo audit 2026-08-10 (finding 5). README.md drifted across several landed issues: title says "claude-kit (v0.1)" (lines 1, 732) while the plugin is at 0.3.0; claims 33 agents but 32 exist (ISSUE-034); the agents table omits research-auditor / review-merge-auditor / synthesizer-auditor (ISSUE-029); a stale model-mix line "opus (21 agents) … sonnet (12 agents)" survives at line 740 despite ISSUE-030 removing all model pins; team-layout diagrams still show the retired `.claude-kit/` submodule install (lines 273, 290; retired by ISSUE-027); the spec skill has no Usage section.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-10 repo audit)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-040-readme-staleness-sweep
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/62
- PR: https://github.com/pillip/claude-dev-kit/pull/65
- Depends-On: none

#### Goal
README.md matches the shipped reality: current version, 32-agent roster including the three auditors, inherit-model + effort-tier description, plugin-first team layouts, and a Usage section for every skill including /spec.

#### Scope (In/Out)
- In:
  - Title/version mentions (README.md:1, 732): reference the current version (0.3.0) or drop the hardcoded pin in favor of pointing at `VERSION` — pick one and apply consistently.
  - Agent count 33 → 32 everywhere; add research-auditor, review-merge-auditor, synthesizer-auditor rows to the agents table.
  - Replace the model-mix line (README.md:740) with the post-ISSUE-030 truth: all agents inherit the session model; effort tiers are the per-agent knob.
  - Update the team-layout diagrams (README.md:273, 290) from `.claude-kit/` submodule to the plugin-first install.
  - Add a Usage section for the spec skill, format-consistent with the other skills' entries.
- Out:
  - Repositioning/marketing rewrite; structural README reorganization.

#### Acceptance Criteria (DoD)
- [ ] Given the updated README, when grepped for "v0.1", "33 agents", "opus (21", and ".claude-kit/", then zero matches remain (or only mentions explicitly marked as historical context).
- [ ] Given the agents table, when compared against `agents/*.md`, then every agent file has a row (including the 3 auditors) and the stated total matches the roster count asserted by `tests/test_agent_effort.py`.
- [ ] Given the skills documentation section, when the spec skill entry is read, then it includes a Usage section consistent in format with the other skills.

#### Implementation Notes
- Cross-check counts against the generators, not by hand: roster = `ls agents/*.md | wc -l` and the count assertions in `tests/test_agent_effort.py`; skills = the gen_skills.py skill list.
- The issues.md header (line 5) also states the counts — that header was updated by ISSUE-034 and should already say 32/28; do not touch existing issue blocks.
- ISSUE-005 is the precedent for this sweep; reuse its verification approach.

#### Tests
- [ ] Lightweight consistency test (new or extended in test_integration): README's stated agent count equals `len(glob("agents/*.md"))`; README contains no ".claude-kit/" submodule reference outside explicitly-historical text.
- [ ] Grep-assertions for the removed stale strings ("opus (21", "33 agents").

#### Rollback
`git revert` — docs-only.

---

### ISSUE-041: Extract shared UI/UX design-philosophy fragment — dedupe uiux/mobile/desktop boilerplate

> 4-way repo audit 2026-08-10 (finding 6). The uiux / mobile-uiux / desktop-uiux skill templates and their three developer agents each carry 60–70 parallel lines of near-identical boilerplate (design-philosophy derivation, token compliance rules, self-review checklist). Six copies drift independently — the same class of duplication the `{{PREAMBLE}}` token in gen_skills.py/preambles.py already solved for skill preambles.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-10 repo audit)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-041-uiux-philosophy-dedup
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/69
- PR: https://github.com/pillip/claude-dev-kit/pull/72
- Depends-On: ISSUE-036 (serialize gen_skills.py regeneration — both issues regenerate overlapping generated skill files)

#### Goal
The shared design-philosophy/token-compliance/self-review boilerplate exists exactly once as a canonical fragment; the three uiux skill templates consume it via a token, and the three agent copies are drift-guarded against it.

#### Scope (In/Out)
- In:
  - Extract the shared lines from `skills/{uiux,mobile-uiux,desktop-uiux}/SKILL.md.tmpl` into a canonical fragment resolved by gen_skills.py (e.g. a `{{DESIGN_PHILOSOPHY}}` token alongside `{{PREAMBLE}}`, sourced from preambles.py or a sibling fragments module). Platform-specific deltas stay inline in each tmpl.
  - Reconcile `agents/{uiux-developer,mobile-uiux-developer,desktop-uiux-developer}.md`: agents are static (not generated), so align their copies verbatim with the canonical fragment and add a drift-guard test comparing agent text against the canonical constant.
  - Regenerate all skills via `python3 scripts/gen_skills.py`.
- Out:
  - Changing the philosophy/token-rule CONTENT itself (wording unification of accidental divergence is allowed; note each unification in the PR).
  - figma-converter, design-auditor, ui-reviewer texts.
  - Introducing agent-file generation infrastructure (drift-guard test is the cheap sufficient mechanism).

#### Acceptance Criteria (DoD)
- [ ] Given the three uiux tmpls, when diffed after extraction, then the shared boilerplate appears only as the fragment token — no inline copy survives in any tmpl.
- [ ] Given the regenerated SKILL.md files, when compared against pre-change output, then every rule/checklist item present before is still present (semantic equivalence; deliberate wording unifications listed in the PR description).
- [ ] Given a future edit to the canonical fragment without syncing agent files, when the test suite runs, then the drift-guard test fails and names the out-of-sync agent file.

#### Implementation Notes
- Follow the existing token mechanism: `scripts/gen_skills.py` maps `"PREAMBLE": _resolve_preamble` — add the fragment resolver next to it; keep the fragment text in `scripts/preambles.py` or a new `scripts/fragments.py` importable by both gen_skills.py and the drift-guard test.
- Before extracting, three-way-diff the six copies to catalog existing divergence — some deltas are intentional platform specifics (keep inline), some are drift (unify into the fragment).
- CI's `gen_skills.py --dry-run` freshness gate protects the skill side; the drift-guard test protects the agent side.

#### Tests
- [ ] Drift-guard test: each of the three agent files contains the canonical fragment text verbatim (normalized whitespace).
- [ ] Generated-output test: each of the three generated SKILL.md files contains the fragment content exactly once; no duplicated section headers.

#### Rollback
`git revert` the extraction + regeneration commit; the inline copies return.

---

### ISSUE-042: Set disable-model-invocation: true on the sprint skill

> 4-way repo audit 2026-08-10 (finding 7). Every other repo-mutating orchestrator (implement/review/ship/kickoff/scan) sets `disable-model-invocation: true`; `skills/sprint/SKILL.md.tmpl` has no such line at all — leaving the HEAVIEST autonomous orchestrator (implements, reviews, and ships every backlog issue) model-invocable without an explicit user command.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-10 repo audit)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-042-sprint-disable-model-invocation
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/61
- PR: https://github.com/pillip/claude-dev-kit/pull/64
- Depends-On: none

#### Goal
The sprint skill can only be triggered by an explicit user invocation, and a lint test guarantees every repo-mutating orchestrator keeps `disable-model-invocation: true`.

#### Scope (In/Out)
- In:
  - Add `disable-model-invocation: true` to `skills/sprint/SKILL.md.tmpl` frontmatter; regenerate via gen_skills.py.
  - New lint test enumerating the repo-mutating orchestrator set {implement, review, ship, kickoff, scan, sprint} and asserting each generated SKILL.md frontmatter sets the flag true — so a future orchestrator can't silently omit it.
- Out:
  - Any change to sprint's workflow body or allowed-tools.
  - Flipping the flag on non-orchestrator skills (migrate/devops/etc. stay `false` deliberately).

#### Acceptance Criteria (DoD)
- [ ] Given the regenerated `skills/sprint/SKILL.md`, when its frontmatter is parsed, then `disable-model-invocation` is `true`.
- [ ] Given the new lint test, when any of the six orchestrators' frontmatter lacks the flag or sets it false, then the test fails naming the offending skill.

#### Implementation Notes
- Frontmatter lives at tmpl lines 1-6 (name/description/argument-hint/allowed-tools — the flag line is currently absent entirely, unlike skills that set it `false`).
- Reuse the frontmatter parsing already available to tests (same approach as `scripts/validate_frontmatter.py`); keep the orchestrator set as an explicit constant in the test so additions are a conscious decision.

#### Tests
- [ ] Lint test as above (six orchestrators, flag true).
- [ ] `python3 scripts/gen_skills.py --dry-run` clean (CI freshness gate).

#### Rollback
`git revert` — one frontmatter line + regeneration + test.

---

### ISSUE-043: Remove dead scripts, untrack committed __pycache__, gitignore .claude/run/

> 4-way repo audit 2026-08-10 (findings 8 + 11). Dead code: `scripts/ensure_permissions.py` and `scripts/ensure_gh.sh` have zero callers; `scripts/kit_root.sh` is referenced only by its own test (all wrappers inline their own root resolution); `scripts/lint_skill_cache_order.py` is wired to neither CI nor any skill. Build artifacts: `scripts/__pycache__/` is tracked with 46 .pyc files — including compiled remains of DELETED modules (install_packs, validate_pack_manifest install-path variant) — despite `.gitignore` line 1 already listing `__pycache__/` (committed before the ignore). Finding 11: `.claude/run/` telemetry files show up as untracked noise in every `git status`.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-10 repo audit)
- Priority: P2
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-043-dead-code-gitignore-hygiene
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/66
- PR: https://github.com/pillip/claude-dev-kit/pull/68
- Depends-On: none

#### Goal
No dead scripts, no tracked build artifacts, and no `.claude/run/` noise in `git status`.

#### Scope (In/Out)
- In:
  - Delete `scripts/ensure_permissions.py` and `scripts/ensure_gh.sh` (re-verify zero callers by grepping scripts/skills/agents/tests/docs/hooks first).
  - Delete `scripts/kit_root.sh` plus its test (test-only surface; wrappers inline their own resolution per ISSUE-023).
  - `scripts/lint_skill_cache_order.py`: default is delete per the audit; the alternative is wiring it into ci.yml as a step — pick ONE in the PR and state why. Do not leave it orphaned.
  - `git rm -r --cached scripts/__pycache__/` (ignore rule already exists — this only untracks).
  - Add `.claude/run/` to `.gitignore`.
- Out:
  - Any behavior change to live scripts; `validate_pack_manifest.py` (the live pack-authoring lint kept by ISSUE-027) stays.

#### Acceptance Criteria (DoD)
- [ ] Given the repo after cleanup, when grepping for `ensure_permissions|ensure_gh|kit_root.sh|lint_skill_cache_order` across the tree, then zero live references remain (or, if the wiring alternative was chosen for lint_skill_cache_order, it appears exactly once as a ci.yml step).
- [ ] Given `git ls-files`, when filtered for `__pycache__` or `.pyc`, then zero tracked paths remain.
- [ ] Given a session that writes `.claude/run/` telemetry, when `git status` runs afterward, then those files do not appear as untracked.

#### Implementation Notes
- Deleting kit_root.sh requires removing/adjusting its test file — run the full suite after; nothing else imports it.
- `git rm --cached` (not plain `rm`) for the pycache so local interpreter caches keep working; the directory regenerates ignored.
- Note the house pre-commit WATCH_PATTERNS convention: if this repo's rule-sync hook is active, a `.gitignore`-class change may want a docs sync commit — check before pushing.

#### Tests
- [ ] Existing suite green after deletions (kit_root.sh test removed with its subject).
- [ ] Grep-guard assertion (extend the ISSUE-027-style guard test) blocking re-references to the removed script names.

#### Rollback
`git revert` restores the files; untracked-cache state is harmless either way.

---

### ISSUE-044: Fix CI environment mismatch + gate_server.sh process-group cleanup

> 4-way repo audit 2026-08-10 (findings 9 + 13, folded — two small infra-hygiene fixes, one PR). CI: `ci.yml` installs via pip while the house standard is uv; `pip install -e ".[dev]" 2>/dev/null || true` (ci.yml:28) swallows dev-extras failure entirely; pyproject's `asyncio_mode = "strict"` is dead config (pytest-asyncio absent → PytestConfigWarning on every run); `python` vs `python3` mixed across ci.yml:35-49. gate_server: `cleanup()` (gate_server.sh:52-61) kills only `$SERVER_PID` despite its comment claiming "kill process group to catch child processes" — servers that fork (npm dev servers, uvicorn --reload) leak orphans.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-10 repo audit)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-044-ci-env-gate-server-cleanup
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/67
- PR: https://github.com/pillip/claude-dev-kit/pull/70
- Depends-On: none

#### Goal
CI fails loudly on install problems, runs warning-clean under a consistent interpreter/tooling setup, and gate_server.sh actually terminates the server's whole process group on exit.

#### Scope (In/Out)
- In:
  - ci.yml: migrate dependency install to uv (house standard) OR minimally keep pip but remove the `2>/dev/null || true` swallow — either way, a failed dev-extras install must fail the job.
  - Resolve the asyncio config mismatch: add pytest-asyncio to dev deps OR delete `asyncio_mode = "strict"` from pyproject — whichever matches actual usage (no async tests today → delete is likely right).
  - Unify interpreter invocation style (`python` vs `python3`) across ci.yml:35-49.
  - gate_server.sh: start the server in its own process group (e.g. `setsid` / `set -m`) and make `cleanup()` signal the group (`kill -- -"$SERVER_PID"`), preserving the existing graceful-then-`kill -9` escalation and the exit-code contract (125 on immediate exit, health-check timeout behavior).
- Out:
  - Raising `--cov-fail-under`; adding new CI jobs; changing gate semantics or health-check polling.

#### Acceptance Criteria (DoD)
- [ ] Given a broken dev-extras spec, when the CI install step runs, then the job fails instead of continuing silently.
- [ ] Given the CI pytest run, when its warnings are inspected, then no PytestConfigWarning about asyncio_mode appears.
- [ ] Given ci.yml, when interpreter invocations are grepped, then a single consistent form is used throughout.
- [ ] Given a START_CMD that spawns a child process (e.g. a shell wrapper forking a worker), when gate_server.sh exits via its cleanup trap, then both the server and its children are terminated — no orphan survives.
- [ ] Given a normal single-process server, when gate_server.sh runs its happy path, then behavior and exit codes are unchanged.

#### Implementation Notes
- uv migration keeps the local/CI environments aligned with the ground rules (`uv sync` / `uv run pytest`); if staying on pip for runner-speed reasons, say so in the PR — but the failure-swallowing goes regardless.
- Per the house pre-commit convention, ci.yml/pyproject changes are WATCH_PATTERNS files — include the rules-doc sync commit if that hook is active in your checkout.
- gate_server portability: macOS ships no `setsid` by default — `set -m` + `kill -- -$!`, or a `perl -e 'setpgrp...'`/python wrapper, are the portable options; the kit runs on darwin (dev) and linux (CI), so test both signal paths.
- Careful with `eval "$START_CMD" &`: the process group leader must be the eval'd shell, and `kill -0` liveness checks in the retry loop need updating to probe the group.

#### Tests
- [ ] Bash-level test: launch gate_server.sh with a fixture command that forks a child (`bash -c 'sleep 60 & sleep 60'` style), terminate, assert neither PID survives.
- [ ] Existing gate_server tests (health-check success/timeout/immediate-exit) still pass.
- [ ] CI changes are self-validating on the PR run: green job + zero PytestConfigWarning in the log.

#### Rollback
`git revert`; both files are self-contained (workflow + one script).

---

### ISSUE-045: Add tests for the Figma visual-diff family + validate_frontmatter.py

> 4-way repo audit 2026-08-10 (finding 10). The Figma visual-diff family — `verify_visual_diff.py`, `verify_computed_styles.py`, `verify_structural_match.py`, `verify_layout.py`, `generate_figma_css.py` (~100KB combined, several wired as BLOCKING review checkpoints) — has zero tests. `validate_frontmatter.py` is a CI gate with no unit coverage: a regression there silently weakens the gate for every PR.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-10 repo audit)
- Priority: P2
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-045-figma-verify-frontmatter-tests
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/71
- PR: https://github.com/pillip/claude-dev-kit/pull/73
- Depends-On: none

#### Goal
The six untested scripts have unit coverage of their core comparison/generation/validation logic, runnable without Chromium or network, so checkpoint-gate regressions fail the build instead of silently passing reviews.

#### Scope (In/Out)
- In:
  - `validate_frontmatter.py`: fixture-driven unit tests — valid frontmatter, malformed YAML, missing required keys, frontmatter-not-at-byte-0 (the ISSUE-035 failure mode), and the exit-code contract CI relies on.
  - Visual-diff family: unit/characterization tests for the pure logic — diff-threshold math and image comparison on tiny synthetic PNGs (verify_visual_diff), token-vs-computed-style comparison on fixture dicts (verify_computed_styles), element-presence matching against fixture design_data.json (verify_structural_match), spatial-relationship assertions on synthetic layouts (verify_layout), CSS output from fixture design data (generate_figma_css).
  - Chromium/rendering/network paths stay behind mocks or `-m integration` marks per the pytest ground rules — the default suite must not launch a browser.
  - Minimal behavior-preserving seams only where a script is untestable as-is (e.g. extracting a compare function from an inline `main`); no logic changes.
- Out:
  - Raising the global `--cov-fail-under`; refactoring the family's architecture; testing actual Figma API fetch (figma_fetch.py is out of scope).

#### Acceptance Criteria (DoD)
- [ ] Given the frontmatter fixture set (valid / malformed YAML / missing keys / frontmatter below byte 0), when the validate_frontmatter tests run, then each case asserts the intended pass/fail and exit code.
- [ ] Given synthetic fixtures (tiny PNGs, design_data.json, computed-style dicts), when the visual-diff family tests run, then each of the five scripts' core comparison/generation functions is exercised and the default suite completes without launching Chromium or touching the network.
- [ ] Given the coverage report scoped to the six scripts, when the suite runs, then every script reports non-zero coverage and the combined statement coverage of the six is at least 40%.

#### Implementation Notes
- Threshold semantics are load-bearing: visual-diff blocks at 1% (same-renderer) with a 5% Figma-PNG fallback — encode both numbers in tests so silent threshold drift becomes a failure (same predictability-guard spirit as test_verify_checkpoint_contract.py).
- Reuse fixture style from existing tests; a shared `tests/fixtures/figma/` design_data.json fixture serves structural-match, layout, and CSS-generation tests.
- Image fixtures: generate 4x4-pixel PNGs in-test (stdlib or whatever imaging lib the scripts already use) rather than committing binaries where possible.
- Mind the ISSUE-021 lesson: if any test needs an optional dep (Pillow etc.), skip cleanly when absent rather than erroring.

#### Tests
- [ ] tests/test_validate_frontmatter.py — fixture matrix + exit codes.
- [ ] tests/test_figma_verify_family.py (or per-script files) — comparison math, matching, CSS generation, threshold constants, no-browser guarantee (assert no playwright/chromium import at collection on the default path).

#### Rollback
Tests-only PR — revert freely; no runtime surface touched.

---

### ISSUE-046: Fix verify_checkpoint.py's 60s pytest timeout breaking the GREEN gate and hollowing the RED gate on 4-minute suites

> Critical infrastructure finding, verified live during ISSUE-036's IMPLEMENT phase (2026-08-10). `scripts/verify_checkpoint.py` hard-codes `timeout=60` on its full-suite pytest subprocess runs, but this repo's suite now takes ~4.5 minutes (1122 passed, 2 skipped). Consequence 1 — **blocking GREEN gate can never pass**: `verify_implement_test` → `_run_python_tests_with_coverage(cwd)` runs `python3 -m pytest -q --tb=short --cov=. ...` with `timeout=60`; on timeout `_run()` returns the sentinel exit 124, which is treated as "pytest failed" → `bash scripts/checkpoint.sh --skill implement --phase test --issue <ID>` exits 1 deterministically, regardless of code state. This blocks EVERY implement pipeline in this repo (ISSUE-036 hit it; ISSUE-037/038 will hit it identically). The fallback plain-pytest run carries the same `timeout=60`. Consequence 2 — **RED gate passes spuriously**: `verify_implement_red` has inverted logic (non-zero pytest exit = "tests fail as expected" = PASS); the same 60s timeout → exit 124 → RED "passes" even if the new tests would actually pass, so the gate no longer verifies genuine RED for suites >60s. Related weaknesses: the verifier invokes bare `python3 -m pytest` (whatever interpreter is on PATH — here anaconda) instead of the repo's declared runner (`uv run pytest`, per CLAUDE.md/pyproject), and there is no CLI flag or env var to override the timeout (`checkpoint.sh` passes args straight through; argparse only has --skill/--phase/--issue).

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; discovered during ISSUE-036 implement, 2026-08-10)
- Priority: P0
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-046-checkpoint-test-timeout
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/53
- PR: https://github.com/pillip/claude-dev-kit/pull/54
- Depends-On: none

#### Goal
Test-related checkpoint timeouts fit the repo's real suite duration — env-configurable (e.g. `KIT_CHECKPOINT_TEST_TIMEOUT`) with a raised sensible default (≥ 600s) for full-suite runs — and the RED gate distinguishes "timed out" (exit 124 → inconclusive → FAIL with a clear message) from a genuine failing-test exit, while `_run()`'s 124 sentinel contract stays intact.

#### Scope (In/Out)
- In:
  - Raise the full-suite test timeout default to ≥ 600s and make it overridable via an env var (e.g. `KIT_CHECKPOINT_TEST_TIMEOUT`, seconds) in `scripts/verify_checkpoint.py`: `_run_python_tests_with_coverage()` (both the `--cov` run and the plain fallback), `verify_implement_red()`, and `_run_js_tests_in_worktree()` (same 60s cap on npm test).
  - RED-gate timeout handling in `verify_implement_red()`: branch on exit 124 explicitly BEFORE the generic non-zero → PASS branch; report "timed out — inconclusive" and FAIL the phase.
  - Keep `_run()`'s exit-124-on-`TimeoutExpired` sentinel contract unchanged (`tests/test_verify_checkpoint.py::test_timeout_returns_124` must keep passing).
  - Unit tests mocking slow subprocesses (no real multi-minute runs in the test suite).
- Out:
  - Mandating the runner switch to `uv run pytest` — consider it (repo's declared runner per CLAUDE.md/pyproject; bare `python3 -m pytest` picks up whatever interpreter is on PATH), but if not verified live in this pass, note it as a follow-up instead.
  - Changing any non-test checkpoint phase, the advisory/blocking tier partition (`test_verify_checkpoint_contract.py`), or checkpoint.sh plumbing.
  - Speeding up the test suite itself.

#### Acceptance Criteria (DoD)
- [x] Given the repo's real, healthy ~4.5-minute suite, when `bash scripts/checkpoint.sh --skill implement --phase test --issue <ID>` runs with the new default timeout, then the pytest subprocess completes (no exit-124 sentinel) and the GREEN gate passes — verified live once on the actual repo.
- [x] Given a full-suite pytest run that exceeds the configured timeout (mocked in tests), when `verify_implement_red` evaluates the result, then exit 124 is reported as timed-out/inconclusive and the RED phase FAILS instead of passing spuriously.
- [x] Given a genuinely failing test run (non-zero, non-124 exit, mocked), when `verify_implement_red` runs, then it still PASSes — the inverted-logic contract for real failures is preserved.
- [x] Given `KIT_CHECKPOINT_TEST_TIMEOUT` set to a custom value, when a test-phase verifier invokes its subprocess (mocked), then the timeout passed to the subprocess call equals the override; when unset, it equals the new default (≥ 600s) — covered by unit tests mocking slow subprocesses, with no real 4-minute runs in the tests.
- [x] Given the existing sentinel test `tests/test_verify_checkpoint.py::test_timeout_returns_124`, when the suite runs, then it passes unchanged — `_run()` still returns 124 on `subprocess.TimeoutExpired`.

#### Implementation Notes
- Affected locations, all in `scripts/verify_checkpoint.py`: `_run()` (timeout sentinel 124 — do not change the contract), `_run_python_tests_with_coverage()` (timeout=60 on both the cov and fallback runs), `verify_implement_red()` (timeout=60 + inverted pass logic), `verify_implement_test()` (consumer of the cov helper), `_run_js_tests_in_worktree()` (same 60s cap for npm test).
- `checkpoint.sh` passes argv straight through and the verifier's argparse only knows --skill/--phase/--issue — an env-var override read inside the verifier needs **no shell changes** and no argparse addition; a single module-level helper (env value → int, fallback default) keeps it one seam.
- RED-gate fix ordering matters: check `rc == 124` before the generic `rc != 0 → PASS` branch; emit a distinct message so a timed-out RED is never mistaken for genuine RED.
- Runner consideration (not mandated): `uv run pytest` matches the house standard and pins the interpreter; if adopted, live-verify under both standalone and plugin layouts before relying on it.
- Verified evidence 2026-08-10: 60s cap → deterministic exit 1 from the implement test phase on a 1122-test/4.5-min suite, independent of code state — this deterministically blocks the active sprint's implement pipeline for ALL issues, hence P0 and no dependency on ISSUE-036 (fix is in scripts/, independent of the in-flight batch).

#### Tests
- [x] `tests/test_verify_checkpoint.py` additions with `_run`/subprocess mocked (fast — no real pytest child runs): GREEN verifier passes on a mocked successful full-suite run and fails on a mocked genuine-failure exit.
- [x] RED verifier distinction matrix (mocked): exit 124 → FAIL with the timed-out/inconclusive message; exit 1 (genuine failing tests) → PASS; exit 0 (tests unexpectedly green) → FAIL.
- [x] Env override: `KIT_CHECKPOINT_TEST_TIMEOUT` set → subprocess receives the override value; unset → the ≥600s default; non-numeric value → falls back to default without crashing.
- [x] Sentinel guard: existing `test_timeout_returns_124` passes unchanged.

#### Rollback
`git revert` — isolated to `scripts/verify_checkpoint.py` + its tests; no state, no generated artifacts, no shell changes.

---

### ISSUE-047: Fix verify_gates.py hard-coded 120s unit-gate timeout (and sibling short caps) breaking blocking ship-smoke gates on multi-minute suites

> High-severity infrastructure finding, verified live during ISSUE-046's IMPLEMENT phase (PR #54, 2026-08-10). `scripts/verify_gates.py` hard-codes short subprocess timeouts that cannot fit this repo's real ~5-minute suite (1133 passed, 2 skipped, ~290s): `run_gate_unit` runs `python3 -m pytest -q --tb=short` with `timeout=120` (line ~330; the npm-test branch at line ~332 carries the same cap), and `_run()` (line 44, default timeout=120) returns a mock CompletedProcess on `TimeoutExpired` (rc 124, stderr `timed out after {timeout}s`) → the unit gate deterministically FAILs on this suite. Live evidence from ISSUE-046's GREEN checkpoint run: `GATE FAIL: unit [blocking] (120.1s) python3: timed out after 120s` (gates were non-blocking in the implement context, so that phase still passed). Ship impact — why P0: post-ISSUE-046, `verify_checkpoint.py::verify_ship_smoke` calls `_run_verify_gates(root, blocking=True)` (line ~1610) and gate failures BLOCK ship, so every SHIP smoke checkpoint on this repo deterministically fails on the unit-gate timeout even after PR #54 merges — verify_gates.py is a separate file, explicitly out of ISSUE-046's scope. This blocks ISSUE-046's own ship-smoke retry AND the parked ISSUE-036/037/038 ships. Like ISSUE-046, the fix self-heals its own ship: post-merge smoke runs the merged (fixed) verify_gates.py.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; discovered during ISSUE-046 implement, 2026-08-10)
- Priority: P0
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-047-verify-gates-unit-timeout
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/55
- PR: https://github.com/pillip/claude-dev-kit/pull/56
- Depends-On: ISSUE-046

#### Goal
The unit gate's subprocess timeouts in `scripts/verify_gates.py` fit the repo's real suite duration — overridable via the SAME `KIT_CHECKPOINT_TEST_TIMEOUT` env var and same ≥600s default that ISSUE-046 introduces in `verify_checkpoint.py` — so blocking ship-smoke gate runs no longer fail deterministically on multi-minute suites, while `_run()`'s timeout-mock contract stays intact.

#### Scope (In/Out)
- In:
  - Raise/env-override the two 120s caps in `run_gate_unit` (`scripts/verify_gates.py` lines ~330-332: the `python3 -m pytest -q --tb=short` run and the `npm test` run) via the SAME seam as ISSUE-046: `KIT_CHECKPOINT_TEST_TIMEOUT` (seconds) with a ≥600s default, so both harness files stay consistent.
  - Keep `_run()`'s timeout-mock contract intact: `TimeoutExpired` → mock CompletedProcess with rc 124 and stderr `timed out after {N}s` (and the rc-127 `command not found` path untouched).
  - Unit tests with mocked subprocesses — no real multi-minute runs in the test suite.
- Out:
  - Other gates' timeouts (lint 15s, e2e 300s, docker 60s, `server_timeout` config) unless trivially unified via the same helper.
  - Speeding up the test suite itself (the ~244s `test_verify_checkpoint.py` slow-test optimization is a separately logged candidate).
  - Changing the blocking/advisory partition of gates.

#### Acceptance Criteria (DoD)
- [x] Given the repo's real, healthy ~5-minute suite (1133 passed, 2 skipped, ~290s), when a blocking ship-smoke gate run executes (`verify_ship_smoke` → `_run_verify_gates(root, blocking=True)` → unit gate) with the new default timeout, then the pytest subprocess completes (no `timed out after Ns` mock result) and the unit gate passes — verified live once on the actual repo.
- [x] Given `KIT_CHECKPOINT_TEST_TIMEOUT` set to a custom value (subprocess mocked), when `run_gate_unit` invokes pytest or npm test, then the timeout passed to the subprocess call equals the override; when unset, it equals the new default (≥ 600s); a non-numeric value falls back to the default without crashing — matching ISSUE-046's semantics exactly.
- [x] Given a gate subprocess that exceeds its configured timeout (mocked `TimeoutExpired`), when `_run()` handles it, then the timeout-mock contract is preserved — rc 124 with stderr `timed out after {N}s` → gate status `fail` — and the existing `tests/test_verify_gates.py` suite passes unchanged.

#### Implementation Notes
- Affected locations, all in `scripts/verify_gates.py`: `run_gate_unit()` (line ~330 pytest `timeout=120`, line ~332 npm-test `timeout=120` — these two call sites are the fix); `_run()` (line 44, default `timeout=120`, `TimeoutExpired` → mock rc 124 + `timed out after {timeout}s` stderr — do NOT change this contract; leave the module default alone and change only the unit-gate call sites, so other gates keep their current behavior).
- Consistency seam (Depends-On rationale): ISSUE-046 (PR #54) introduces the `_test_timeout()` helper reading `KIT_CHECKPOINT_TEST_TIMEOUT` with a ≥600s default in `verify_checkpoint.py`. Reuse the SAME env var name and the SAME default here. verify_gates.py is standalone (invoked as a subprocess by verify_checkpoint's ship-smoke), so **replicate the small helper locally** rather than importing across scripts — the ~5-line duplication is cheaper than cross-script coupling; add a cross-reference comment in both files (`# keep in sync with verify_checkpoint.py::_test_timeout / verify_gates.py`) so drift is visible. Merge PR #54 first (or rebase on it) to confirm the exact helper name/default before mirroring.
- Verified evidence 2026-08-10 (live, during ISSUE-046's GREEN checkpoint run): `GATE FAIL: unit [blocking] (120.1s) python3: timed out after 120s` — the full suite under a 120s cap is a deterministic timeout, independent of code state.
- Ship-blocking chain: `verify_checkpoint.py::verify_ship_smoke` → `_run_verify_gates(root, blocking=True)` (line ~1610 post-ISSUE-046) → unit `GateResult(blocking=True)` fails → SHIP smoke fails for every issue on this repo. Self-healing property: this issue's own post-merge ship-smoke runs the fixed verify_gates.py, same as ISSUE-046.
- Env-var read inside the verifier needs no shell/CLI changes (same finding as ISSUE-046: no argparse addition required).

#### Tests
- [x] Extend `tests/test_verify_gates.py` (already covers `run_gate_unit` with mocked `_run`): assert the `timeout` kwarg passed to `_run` for BOTH the pytest branch and the npm-test branch — override set → override value; unset → ≥600s default; non-numeric → default without crashing.
- [x] Timeout-contract guard (mocked): a `TimeoutExpired` subprocess yields rc 124 + `timed out after Ns` stderr and the unit gate reports status `fail` — locks the mock contract against regression.
- [x] Existing `tests/test_verify_gates.py` cases pass unchanged (no real multi-minute pytest child runs anywhere in the suite).

#### Rollback
`git revert` — isolated to `scripts/verify_gates.py` + `tests/test_verify_gates.py`; no state, no generated artifacts, no shell changes.

---

### ISSUE-048: Scope implement checkpoints to the branch's own delta (merge-base diff)

> Sprint 2026-08-11 discovered (iteration 8, from ISSUE-044/041 recovery implements). `verify_checkpoint.py`'s `verify_implement_tests_written` computes changed files via `git diff --name-only main`. A recovery worktree based on an OLD main (e.g. 5990c93) lists files that a newer main has since deleted (e.g. `tests/test_dead_script_removal.py` from the ISSUE-043 ship) — they appear in `git diff --name-only main` yet are absent from the worktree tree, so `_has_real_tests` returns False and the implement `tests-written`/hollow-test gate produces a phantom FAIL. Both ISSUE-041 and ISSUE-044 hit this and worked around it by fast-forwarding the worktree to current main before the checkpoints.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-11 sprint discovered)
- Priority: P2
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-048-checkpoint-merge-base-diff
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/74
- PR: https://github.com/pillip/claude-dev-kit/pull/77
- Depends-On: none

#### Goal
Implement-phase checkpoints judge only the branch's own delta, so a worktree based on a stale main cannot manufacture false hollow-test failures from files the newer main deleted.

#### Scope (In/Out)
- In:
  - Change the changed-file computation in `verify_checkpoint.py` (`verify_implement_tests_written` and any sibling that diffs against `main`) from `git diff --name-only main` to `git diff --name-only $(git merge-base HEAD main)` — the merge-base diff scopes the set to the branch's own commits.
  - Belt-and-suspenders: intersect the diffed-file set with files that actually exist in the worktree before classifying them, so a stale base can never inject a phantom path.
- Out:
  - Changing what counts as a "real test" (the `_has_real_tests` heuristic itself is unchanged).
  - Any other checkpoint's diff semantics beyond the tests-written/hollow-test gate unless it shares the same base bug.

#### Acceptance Criteria (DoD)
- [ ] Given a branch whose merge-base with main predates a main-side file deletion, when the implement tests-written checkpoint runs, then the deleted file does not appear in the changed set and no phantom hollow-test FAIL occurs.
- [ ] Given a normal branch that adds a source file plus its test, when the checkpoint runs, then the test is still detected exactly as before (no regression).

#### Implementation Notes
- `git merge-base HEAD main` is the standard "fork point"; guard for the detached/edge case where merge-base is empty and fall back to the current behavior rather than crashing.
- The worktree-existence intersection also protects the non-recovery path cheaply (a rename showing as delete+add cannot phantom-fail).

#### Tests
- [ ] Fixture-repo test: base commit deletes a test file, branch commits an unrelated source+test; assert the checkpoint passes and the deleted file is absent from the classified set.
- [ ] Existing verify_checkpoint tests pass unchanged.

#### Rollback
`git revert` — isolated to `scripts/verify_checkpoint.py` + its tests.

---

### ISSUE-049: Gate the Figma visual-diff browser auto-install behind an explicit opt-in

> Sprint 2026-08-11 discovered (iteration 8, from ISSUE-045 implement). `_check_playwright()` in `scripts/verify_visual_diff.py` (~47-63) and the equivalent in `scripts/verify_computed_styles.py` (~29-41) shell out to `pip install playwright` + `playwright install chromium` (up to ~180s, network) as an implicit side effect on any import-failure path. A review/CI gate that silently mutates its environment and reaches the network is the same "gate with an unexpected heavy side effect" class as the k6/brew-install and cold-install-timeout findings from earlier iterations.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-11 sprint discovered)
- Priority: P2
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-049-figma-browser-install-optin
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/75
- PR: https://github.com/pillip/claude-dev-kit/pull/78
- Depends-On: none

#### Goal
The visual-diff family never installs a browser or touches the network as a side effect of being imported/run; heavy auto-provisioning happens only when an operator explicitly opts in, and otherwise the gate skips cleanly with a clear diagnostic.

#### Scope (In/Out)
- In:
  - Put the auto-install path in both scripts behind an explicit opt-in (e.g. `KIT_ALLOW_BROWSER_INSTALL=1`); with the flag unset, `_check_playwright()` reports "browser unavailable — skipping visual diff" and exits via the existing skip/degrade path instead of installing.
  - Keep the network/install code reachable when the flag is set, so opted-in environments behave exactly as today.
- Out:
  - Changing the diff/threshold logic or the skip semantics when the browser genuinely is present.
  - figma_fetch.py / real Figma API paths.

#### Acceptance Criteria (DoD)
- [ ] Given the opt-in flag unset and Playwright missing, when either script runs, then no `pip install` / `playwright install` subprocess is spawned and no network call is made — the gate skips with a diagnostic.
- [ ] Given the opt-in flag set and Playwright missing, when either script runs, then the auto-install path runs exactly as it does today.
- [ ] Given Playwright already present, when either script runs, then behavior is unchanged regardless of the flag.

#### Implementation Notes
- Mock the subprocess boundary in tests — never actually install in the suite (ISSUE-045's tests already mock this boundary; extend them).
- Emit the diagnostic to stderr; keep stdout clean for the gate's machine-readable output.

#### Tests
- [ ] Mocked-subprocess tests: flag off + missing import → install NOT called, skip path taken; flag on + missing import → install called once.
- [ ] Present-Playwright path unchanged.

#### Rollback
`git revert` — two scripts + their tests; no state.

---

### ISSUE-050: Lint the README agents-table Tools/Effort cells against agent frontmatter

> Sprint 2026-08-11 discovered (iteration 6, from ISSUE-040 review). The README staleness sweep (ISSUE-040) fixed the roster count and added the three missing auditor rows, but pre-existing drift remains in rows the sweep did not touch: a11y-auditor and ui-reviewer omit `Bash`; design-auditor lists `Edit, Write` that its frontmatter lacks. The newly added auditor rows were verified correct; the drift is in the older rows and is currently unguarded, so it will silently re-accumulate.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-11 sprint discovered)
- Priority: P2
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-050-readme-agents-tools-lint
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/76
- PR: https://github.com/pillip/claude-dev-kit/pull/79
- Depends-On: none

#### Goal
The README agents table's Tools (and Effort) cells provably match each agent file's frontmatter, enforced by a test so future drift fails the build.

#### Scope (In/Out)
- In:
  - Extend `tests/test_readme_consistency.py` to parse each agents-table row's Tools/Effort cell and compare it against the corresponding `agents/*.md` frontmatter (`allowed-tools` / effort), naming any mismatching row.
  - Fix the current drift the test surfaces (a11y-auditor / ui-reviewer missing `Bash`; design-auditor's spurious `Edit, Write`) so the new test passes.
- Out:
  - Changing any agent's actual frontmatter/toolset — this is a docs-vs-source reconciliation, source wins.
  - Reformatting the table beyond the cells under test.

#### Acceptance Criteria (DoD)
- [ ] Given the agents table, when each row's Tools cell is compared to that agent's frontmatter `allowed-tools`, then they match exactly (set-equal), and the same for the Effort cell where present.
- [ ] Given a future edit that desyncs a Tools cell from frontmatter, when the suite runs, then the consistency test fails naming the offending row.

#### Implementation Notes
- Reuse the frontmatter parsing already available to tests (`scripts/validate_frontmatter.py` approach); normalize tool-list ordering/whitespace before comparison.
- Treat the agent frontmatter as the oracle; only the README is edited to reconcile.

#### Tests
- [ ] Row-by-row Tools/Effort equality assertion (new in test_readme_consistency.py).
- [ ] The three current drift rows corrected and asserted.

#### Rollback
`git revert` — README rows + one test; docs-only.

---

### ISSUE-051: De-conflict the parallel-review docs/.review scratch path

> Sprint 2026-08-11 discovered (iterations 5/6/7, process friction). The kit's review layer writes scratch artifacts to a FIXED path `docs/.review/{code-review,findings.json,minimality,security-review}.md`. When two or more review branches run in parallel and merge in sequence, every later PR goes CONFLICTING on exactly these files (observed three sprints running: PRs #58, #64, #65, #72, and others — each resolved by `merge origin/main` + `checkout --ours`, ~2 min + a merge commit apiece). The canonical review record already lives per-issue at `docs/review_notes/ISSUE-XXX.md`; only the scratch path collides.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-11 sprint discovered)
- Priority: P3
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-051-review-scratch-path-deconflict
- PR: https://github.com/pillip/claude-dev-kit/pull/81
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/80
- Depends-On: none

#### Goal
Parallel review branches no longer collide on review scratch artifacts — either the scratch path is per-issue, or it is untracked entirely, while the canonical `docs/review_notes/ISSUE-XXX.md` record is preserved.

#### Scope (In/Out)
- In:
  - Pick ONE and state why in the PR: (a) move the scratch artifacts to a per-issue path (e.g. `docs/.review/ISSUE-XXX/…`), or (b) gitignore `docs/.review/` so the scratch files never enter a commit.
  - Update every producer/consumer of the scratch path (reviewer agent, team-lead, review skill, review-merge-auditor, and any checkpoint that reads it) to the chosen scheme.
- Out:
  - Changing the canonical per-issue `docs/review_notes/ISSUE-XXX.md` location or the review findings themselves.
  - Altering review gate semantics.

#### Acceptance Criteria (DoD)
- [ ] Given two review branches created from the same main that both produce scratch artifacts, when the second merges after the first, then there is no conflict on the review scratch path.
- [ ] Given the review flow end-to-end, when a review runs, then the merge-audit / synthesis steps still find their inputs (no broken producer/consumer wiring).

#### Implementation Notes
- Grep the whole tree for `docs/.review` before changing the scheme — the path is referenced across skills, agents, and checkpoints.
- If gitignoring, confirm no checkpoint depends on the file being committed (they are read within a single review invocation, so working-tree presence should suffice).

#### Tests
- [ ] Guard/integration assertion that the review flow writes to the chosen (per-issue or ignored) location; if gitignored, a `git status` after a review shows no scratch artifacts as tracked/untracked-noise.
- [ ] Existing review-layer tests pass unchanged.

#### Rollback
`git revert`; scratch-path scheme reverts, canonical records unaffected.

---

### ISSUE-052: Make sprint_queue crash-recovery aware of already-merged PRs

> Sprint 2026-08-11 discovered (iterations 7/8). Twice this session a ship-phase team-lead died on an API limit BETWEEN the squash-merge and the post-merge smoke checkpoint (ISSUE-043 on spend-limit, ISSUE-045 on session-limit). The issue's `sprint_state.md` phase was still `reviewed`/`shipping` while its PR was already merged and its GH issue CLOSED. `sprint_queue.py next-action` reads only the sprint_state phase cells, so it re-proposed SHIP and the orchestrator had to manually detect "already merged — only smoke + registry finalization remain". Crash recovery in the ship window is currently hand-driven and error-prone (risk of a double-merge attempt).

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-11 sprint discovered)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-052-sprint-queue-recovery-aware
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/82
- PR: https://github.com/pillip/claude-dev-kit/pull/83
- Depends-On: none

#### Goal
When a ship-phase interruption leaves an issue's PR already merged, the queue recognizes it and proposes a finalize-only action (smoke + registry) instead of a full SHIP, so recovery is deterministic and no re-merge is attempted.

#### Scope (In/Out)
- In:
  - In `sprint_queue.py` (and/or a thin recovery helper), for issues at `reviewed`/`shipping`, check the PR's merge state (`gh pr view --json state,mergedAt` / GH issue CLOSED) before emitting a SHIP action; if already merged, emit a `FINALIZE` (smoke + registry) action instead.
  - Make the ship-phase executor idempotent at the merge step: if the PR is already merged, skip merge and proceed to smoke + registry rather than failing.
- Out:
  - Changing the normal (non-crash) SHIP flow.
  - Recovering interruptions outside the ship window (implement/review recovery already works via phase reset).

#### Acceptance Criteria (DoD)
- [ ] Given an issue at phase=reviewed whose PR is already merged (GH state MERGED / issue CLOSED), when `next-action` runs, then it proposes finalize-only (smoke + registry), not SHIP, and never a re-merge.
- [ ] Given a genuinely un-merged reviewed issue, when `next-action` runs, then it still proposes SHIP exactly as today.
- [ ] Given `gh` unavailable or unauthenticated, when the recovery check runs, then it degrades gracefully (falls back to the phase-only decision with a logged warning), never crashing the queue.

#### Implementation Notes
- Keep the GH call optional and cached — the queue runs frequently; one `gh pr view` per reviewed/shipping issue is acceptable, but guard latency and offline use.
- The idempotent merge step is the safety net even if the queue's classification is stale.

#### Tests
- [ ] Unit test with a mocked GH response: reviewed issue + merged PR → FINALIZE; reviewed issue + open PR → SHIP; gh error → graceful phase-only fallback.
- [ ] Ship-executor idempotency test: already-merged PR → merge step is a no-op, smoke+registry still run.

#### Rollback
`git revert` — `scripts/sprint_queue.py` + ship-executor guard + tests; queue reverts to phase-only decisions.

---

### ISSUE-053: Document the KIT_ALLOW_BROWSER_INSTALL + KIT_SPRINT_QUEUE_GH_TIMEOUT env knobs

> Sprint 2 discovered (iterations 1 & 2, from ISSUE-049 and ISSUE-052 reviews). Two behaviour-control env knobs shipped this sprint are documented only in code (module docstrings / a runtime stderr hint): `KIT_ALLOW_BROWSER_INSTALL` (ISSUE-049 — unset by default; set to `1` to let the Figma visual-diff family auto-install Playwright + Chromium instead of skipping) and `KIT_SPRINT_QUEUE_GH_TIMEOUT` (ISSUE-052 — seconds for the sprint_queue merge-state probe, default 10). Neither appears in a user-facing doc. The repo already documents `KIT_CHECKPOINT_TEST_TIMEOUT` (ISSUE-046/047) in both README.md and docs/troubleshooting.md — the same section is the natural home for these two. This is the recurring env-knob-documentation review-lesson pattern (~4 occurrences, all Low), gathered here so the fix is one small docs pass rather than repeated per-knob follow-ups.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- PRD-Ref: none (kit self-development; 2026-08-11 sprint 2 discovered)
- Priority: P3
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-053-env-knob-docs
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/84
- PR: https://github.com/pillip/claude-dev-kit/pull/85
- Depends-On: none

#### Goal
All kit behaviour-control env knobs are documented consistently in the user-facing docs, so an operator can discover `KIT_ALLOW_BROWSER_INSTALL` and `KIT_SPRINT_QUEUE_GH_TIMEOUT` the same way they already find `KIT_CHECKPOINT_TEST_TIMEOUT`.

#### Scope (In/Out)
- In:
  - Add `KIT_ALLOW_BROWSER_INSTALL` and `KIT_SPRINT_QUEUE_GH_TIMEOUT` to the existing env-knob documentation location(s) that already cover `KIT_CHECKPOINT_TEST_TIMEOUT` (README.md and docs/troubleshooting.md), in the same format: name, default, effect, and (for the browser knob) the opt-in-to-install semantics.
  - Source the default values from the code so the docs match the canonical constants (`KIT_SPRINT_QUEUE_GH_TIMEOUT` default 10s; `KIT_ALLOW_BROWSER_INSTALL` unset = skip, `=1` = auto-install).
- Out:
  - Changing any knob's behaviour or default; introducing new knobs.
  - Restructuring the docs beyond adding the two entries (and, if trivial, aligning the three into one consistent list).

#### Acceptance Criteria (DoD)
- [ ] Given the user-facing docs, when `KIT_ALLOW_BROWSER_INSTALL` is searched, then its name, default (unset = visual-diff skips), and the `=1` auto-install opt-in are documented.
- [ ] Given the user-facing docs, when `KIT_SPRINT_QUEUE_GH_TIMEOUT` is searched, then its name, default (10s), and effect (sprint_queue merge-state probe timeout) are documented.
- [ ] Given the documented default values, when they are compared against the code constants, then each matches the canonical source (no drift).

#### Implementation Notes
- Use the current `KIT_CHECKPOINT_TEST_TIMEOUT` entry as the format oracle; place the two new knobs alongside it.
- Canonical values live at `scripts/sprint_queue.py` (`KIT_SPRINT_QUEUE_GH_TIMEOUT`, default "10") and `scripts/verify_visual_diff.py` / `scripts/verify_computed_styles.py` (`KIT_ALLOW_BROWSER_INSTALL != "1"` gate) — read them, do not hand-copy from memory (canonical-env-numbers lesson).

#### Tests
- [ ] Lightweight docs-consistency assertion (extend an existing docs test or add a small one): the user-facing docs mention both new knob names; optionally assert the documented default `10` for the queue timeout matches the code constant so future drift fails.

#### Rollback
`git revert` — docs-only (README.md + docs/troubleshooting.md) plus a small consistency test; no runtime surface touched.

---

### ISSUE-054: Brownfield design path — extract a design system from existing UI code so /uiux can extend instead of replace

> `/uiux` only ever *creates*. Phase 1 step 4 globs existing UI files and reads them "to understand current design patterns and tech stack", but nothing downstream consumes that: Phase 2 unconditionally commits to a new aesthetic direction and a new Signature Move, and Error Handling states prototypes stay pure HTML/CSS regardless of the framework detected. `/scan` has no design dimension (no design_system / design_philosophy output anywhere in its agent chain). `/figma2proto` needs the Figma API. Net effect: a project that already ships a UI but has no Figma file has **no kit path** to "read the design that exists, then add screens that match it" — the user's only options are a from-scratch redesign or hand-writing the design docs.
>
> Verified 2026-08-17 against the installed official plugin catalog: `frontend-design` (Anthropic, single 55-line skill) is greenfield aesthetic guidance with no codebase-extraction mechanism; the only catalog plugin that reads a codebase for design context is `superdesign` (3rd-party, ties output to a hosted canvas product). The platform-native `DesignSync` tool + `/design-sync` skill sync a local component library **to** a claude.ai design-system project — a publish/sync surface, not an extraction one. So no platform capability covers this and, per the platform-first rule, the kit owns it. (The same comparison also produced the ISSUE-041-fragment slop-calibration harvest, landed separately.)

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-054.md
- PRD-Ref: none (kit self-development; 2026-08-17 official-plugin comparison)
- Priority: P2
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-054-brownfield-design-extract
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/88
- PR: https://github.com/pillip/claude-dev-kit/pull/89
- Depends-On: none

#### Goal
Running `/uiux`, `/mobile-uiux`, or `/desktop-uiux` on a project that already has UI code produces design docs that **describe the design already shipping** and new screens that visually belong to it, instead of a fresh aesthetic that contradicts the existing product.

#### Scope (In/Out)
- In:
  - An extraction step that reads existing UI sources (CSS custom properties, Tailwind/theme config, styled-components / RN `StyleSheet` / Electron theme files, component files) and emits `docs/design_system.md` with **observed** tokens — colors, type scale, spacing scale, radii, motion — each tagged with the file it came from.
  - An inferred `docs/design_philosophy.md`: aesthetic name, Signature Move reverse-engineered from what the codebase actually repeats, and an explicit confidence tag per claim (mirroring `/scan`'s CONFIRMED / INFERRED convention).
  - A `create` vs `extend` mode branch across **all three** uiux skills (`/uiux`, `/mobile-uiux`, `/desktop-uiux`): in `extend` mode Phase 2 does not invent a new direction, the design interview reframes to "what should change / what must stay", and each skill's pilot gate judges *consistency with the extracted system* rather than distinctiveness.
  - One platform-parameterized `design-scanner` agent covering all three source maps (web CSS custom properties / Tailwind / styled-components, RN `StyleSheet` + `src/theme/`, Electron renderer CSS + `src/theme/`), not three agents.
  - The shared `create`/`extend` skill text lands as a fragment in `scripts/fragments.py` resolving over the existing `UIUX_SKILLS` tuple, not as three copies.
  - Mode selection: auto-detect existing UI, then confirm with the user (never silently switch modes).
- Out:
  - Refactoring or rewriting the existing UI code.
  - Screenshot/visual-regression comparison against the running app (that is the existing Figma visual-diff family's surface; reuse it later if it fits, do not extend it here).
  - Desktop native chrome (title-bar style, tray, menu structure) as extractable design facts — it has no token to read and stays out of the extracted system (SPEC-054 open question).
  - Any claude.ai `/design-sync` integration.

#### Acceptance Criteria (DoD)
- [ ] Given a project with an existing stylesheet or theme config and no `docs/ux_spec.md`, when any of the three uiux skills runs, then it detects the existing UI, offers `extend` mode, and on confirmation emits `docs/design_system.md` whose token values match the source files (spot-checked, no invented values).
- [ ] Given extraction output, when any token or philosophy claim cannot be traced to a file, then it is tagged INFERRED with its reasoning; every CONFIRMED claim carries a `file:line` reference.
- [ ] Given `extend` mode, when Phase 2 runs, then no new aesthetic direction is invented — the Signature Move is derived from a pattern that already recurs in the codebase, and the pilot gate's specificity check is replaced by a consistency check against the extracted system.
- [ ] Given a project with **no** existing UI code, when any of the three uiux skills runs, then behaviour is byte-identical to that skill's current `create` path (no regression on any platform).
- [ ] Given the same extraction method run against a web, an RN, and an Electron fixture, when the outputs are compared, then all three carry the same provenance and confidence-tagging contract — the platform difference is confined to which files were read.

#### Implementation Notes
- Decided in SPEC-054: **Option A** — one platform-parameterized `design-scanner` agent invoked directly by the three uiux skills, deliberately NOT a `/scan`-family member (`/scan` Step 6 regenerates `issues.md`, too destructive to make a prerequisite for adding a screen). Rejected: inline extraction (shares one context with generation — the failure the Phase 5A pilot gate exists to prevent), extending `codebase-scanner` (couples two consumers to one output contract and breaks its documented no-disk-write rule), and three per-platform scanners (roster 32 → 35, triplicates the provenance contract).
- Roster goes 32 → 33. Update `tests/test_agent_effort.py:60` and both README surfaces (`README.md:16` prose count, agents table at `README.md:537`) — ISSUE-050's linter checks the table against agent frontmatter.
- The `Brief overrides:` mechanism just added to Anti-AI-Slop is the natural place to record "the existing product already does X, and X is a listed tell" so each skill's AI Tell sweep does not fight the codebase.
- Do NOT hand-copy token values into docs — read them from source at generation time (canonical-env-numbers lesson: generated numbers must come from the canonical environment, not memory).
- `scripts/fragments.py` already owns the shared uiux-family design boilerplate and resolves per skill over `UIUX_SKILLS`; the `create`/`extend` branch goes there as a new token, not into three copies.

#### Tests
- [ ] One extraction fixture per platform (web CSS custom properties + component file; RN `StyleSheet` + `src/theme/`; Electron renderer CSS) → extraction produces the expected token set; assert against a pinned fixture, not a smoke "it ran".
- [ ] Mode-detection unit tests per skill: UI present → `extend` offered; no UI → `create`, and each skill's `create` path output is unchanged from its current baseline.
- [ ] Provenance guard: every CONFIRMED claim in generated `design_system.md` resolves to a real `file:line` in the fixture (mutation-test it by deleting the source line and asserting the claim flips or fails). Run it against all three fixtures — this is the shared contract the one-agent decision is betting on.
- [ ] Fragment drift guard: the `create`/`extend` text resolves from `scripts/fragments.py` for all three skills, so a single-skill edit fails the suite (extend the existing `tests/test_design_fragments.py` pattern).

#### Rollback
`git revert` — additive (new mode branch + extraction step/agent). The `create` path is unchanged, so reverting restores today's behaviour exactly.

---

### ISSUE-056: Promote the four model-executed verification sweeps to deterministic validators

> Evolution audit finding 3 (docs/evolution_audit.md): four falsifiable gates live as model-executed grep instructions inside skill prose — the `literal_quote` verbatim check and the Signature Move presence check (uiux/mobile-uiux/desktop-uiux Phase 5.5), the AI Tell sweep (same skills), and the hollow-test predicate (testgen step 3d, test-generator agent). Each is already a checkable predicate; leaving them to model self-assertion is the weakest verification exactly where generation is longest. Promoting them turns A-bucket prose into C-bucket assets and is a prerequisite for cutting the surrounding prose (ISSUE-060).
> (Numbering: ISSUE-055 skipped — the number was consumed by ad-hoc SPEC-055, and a linked `/spec` run on a future ISSUE-055 would collide with that file.)

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-056.md
- PRD-Ref: none (kit self-development; SPEC-055 / docs/evolution_audit.md roadmap item 2)
- Priority: P1
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-056-sweeps-to-validators
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/97
- PR: https://github.com/pillip/claude-dev-kit/pull/101
- Depends-On: none

#### Goal
The four sweeps run as scripts with exit codes, callable from `checkpoint.sh` phases, so a skipped or hallucinated model self-check can no longer pass the gate.

#### Scope (In/Out)
- In:
  - `literal_quote` verbatim validator: the exact characters of each `literal_quote` appear in rendered prototype HTML (whitespace-insensitive per the existing skill rule; not in comments).
  - Signature Move validator: the named reusable class exists in `styles.css` and is applied on every screen file.
  - AI Tell sweep validator: occurrence-whitelist mechanics per the review lesson (lint for the presence of banned *rendered* patterns, not phrasing blacklists over prose).
  - Hollow-test validator: the existing predicate (`def test_` + assertion/mock/raises; `it(`/`test(` + `expect`/`toBe`/`toEqual`) as a script over a test directory.
  - Unit tests per validator, including mutation-style fixtures (remove the quote/class/assertion → validator fails).
- Out:
  - Wiring the validators into skill prose/checkpoint phases (ISSUE-057 and ISSUE-060 own the call sites).
  - Any new sweep categories beyond the four named.

#### Acceptance Criteria (DoD)
- [ ] Given a prototype fixture whose HTML contains the `literal_quote` characters, when the validator runs, then it exits 0; given the quote is altered by one character or moved into a comment, then it exits non-zero naming the missing quote.
- [ ] Given a screens fixture where one screen lacks the Signature Move class, when the validator runs, then it exits non-zero naming the screen file.
- [ ] Given a test-file fixture containing one assertion-free test function, when the hollow-test validator runs, then it exits non-zero naming the function; given every test asserts, then it exits 0.
- [ ] Given each validator, when its target defect is introduced into the fixture (mutation test), then the validator fails — no validator passes vacuously on an empty input set.

#### Implementation Notes
- Follow the existing verify_* family conventions (exit 0/1/2, `--json` where useful); these land in `scripts/` beside `verify_figma_compliance.py`.
- The AI Tell sweep must use occurrence-whitelists, not phrasing blacklists (review lesson: absence-guards get mutation-tested with actually-removed strings).
- SPEC should decide: one `verify_design_sweeps.py` with subcommands vs four small scripts (measurable comparator: call-site count in ISSUE-057/060 vs file count).

#### Tests
- [ ] Pinned fixtures per validator (pass case + one mutation each), following the verify-family test pattern from ISSUE-045.

#### Rollback
`git revert` — purely additive scripts + tests until ISSUE-057/060 wire them in.

---

### ISSUE-057: Add script checkpoints to the five zero-checkpoint skills

> Evolution audit finding 2: `checkpoint.sh` is invoked by only 8 of 23 skills, and the five skills with the longest prose (kickoff, scan, uiux, mobile-uiux, desktop-uiux) have zero script checkpoints — their "CHECKPOINT — MANDATORY" blocks are model self-assertions. `verify_checkpoint.py` (the engine) already serves 8 other skills; this issue extends its phase coverage to the five orchestration/design skills so artifact presence and structure are verified outside the model.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-057.md
- PRD-Ref: none (kit self-development; SPEC-055 / docs/evolution_audit.md roadmap item 2)
- Priority: P1
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-057-zero-checkpoint-skills
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/98
- PR: https://github.com/pillip/claude-dev-kit/pull/102
- Depends-On: none

#### Goal
Every prose `CHECKPOINT — MANDATORY` block in kickoff, scan, uiux, mobile-uiux, and desktop-uiux is backed by (or replaced with) a `checkpoint.sh --skill <name> --phase <phase>` call that verifies the phase's artifacts deterministically.

#### Scope (In/Out)
- In:
  - New `verify_checkpoint.py` phase definitions for the five skills (artifact existence + required-section presence, mirroring what the prose blocks currently assert).
  - `.tmpl` edits replacing or backing each prose checkpoint with the script call (two-tier blocking/advisory per the ISSUE-031 convention).
  - Conditional-phase handling for scan (data-model phase only when DB detected) and the uiux extend mode.
- Out:
  - The four design sweeps (ISSUE-056 builds them; wiring them into uiux phases may land here only if 056 has merged, otherwise follows in 060).
  - Changing what the phases require — this issue scripts the existing assertions, it does not strengthen them.

#### Acceptance Criteria (DoD)
- [ ] Given a kickoff run that produced all phase artifacts, when each new checkpoint runs, then it exits 0; given one required file or section is missing, then the checkpoint exits non-zero naming it.
- [ ] Given the five skills' generated SKILL.md files, when grepped, then every `CHECKPOINT` block contains a `checkpoint.sh` invocation (no bare prose self-assertion remains).
- [ ] Given a scan run on a fixture without database usage, when the data-model checkpoint phase runs, then it reports skip (not fail), matching the skill's conditional contract.

#### Implementation Notes
- `verify_checkpoint.py` already encodes per-skill/phase expectations for 8 skills — follow its existing table structure; this is extension, not redesign.
- Keep the blocking/advisory tier assignment conservative: artifact-presence = blocking; cross-document consistency checks stay advisory (they are judgment-shaped).
- Update the team-lead checkpoint-coverage table (agents/team-lead.md) for the new phases.

#### Tests
- [ ] verify_checkpoint unit tests for each new skill/phase pair: full-artifact fixture passes, one-missing-artifact fixture fails, scan's conditional phase skips (extend the existing test_verify_checkpoint pattern).

#### Rollback
`git revert` — checkpoint additions are independent per skill; a single skill's phase set can be reverted without touching the engine's existing 8-skill coverage.

---

### ISSUE-058: Delegation idiom expansion — test execution

> SPEC-019 explicitly flagged test execution as the next delegation candidate ("probe → runtime delegation → synthesizer → merge-auditor → degraded fallback" named "a reusable kit idiom worth investing in"). Today the kit owns test execution end-to-end via `verify_gates.py` (1,014 lines: platform detection + gate running). If the Claude Code runtime exposes a test-execution capability, the kit should probe for it and delegate, keeping `verify_gates.py` as the degraded fallback and its gate-result contract as the synthesis target.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-058.md
- PRD-Ref: none (kit self-development; SPEC-055 / docs/evolution_audit.md roadmap item 4; SPEC-019 follow-up signal from ISSUE-014)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-058-delegate-test-execution
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/99
- PR: https://github.com/pillip/claude-dev-kit/pull/100
- Depends-On: none

#### Goal
Test execution follows the same five-stage idiom as review/research: probe for a runtime capability, delegate when present, synthesize results into the existing gate-result contract, fall back to `verify_gates.py` when absent — with telemetry tagging which path ran.

#### Scope (In/Out)
- In:
  - SPEC first (Spec-Required): survey what runtime capability actually exists for test execution (the SPEC-019 signal predates current runtime builds); if none exists yet, the SPEC documents the probe contract and lands only the `has_skill.py` probe + telemetry, deferring delegation until the capability ships.
  - Probe wiring in the ship/review paths that currently call `verify_gates.py`.
  - Synthesis: runtime results map into the existing per-gate pass/fail/skip/warn + blocking contract consumed by checkpoints.
- Out:
  - Rewriting `verify_gates.py` — it remains the degraded fallback unchanged.
  - CI-side test execution (GitHub Actions) — this is about local gate runs.

#### Acceptance Criteria (DoD)
- [ ] Given the runtime capability is absent (probe exit 1), when `/ship` runs its smoke checkpoint, then behaviour is byte-identical to today's `verify_gates.py` path and telemetry records the degraded tag.
- [ ] Given the runtime capability is present (probe exit 0/2), when the gates run, then the synthesized result carries the same per-gate schema (pass/fail/skip/warn + blocking) the checkpoint already consumes — no consumer change.
- [ ] Given the SPEC finds no runtime capability currently exists, when this issue closes, then the probe + telemetry + documented contract have still landed and the delegation branch is marked dormant with its activation trigger named.

#### Implementation Notes
- Mirror the SPEC-018/019 structure: `has_skill.py` probe semantics (0/2 = attempt, 1 = degrade), telemetry event names analogous to `review_delegated_to_code_review` / `review_degraded_path_used`.
- The gate-result contract is the synthesis target — the deterministic mapper owns schema fidelity, unit-tested like `synthesize_review_notes.py` (no separate merge-auditor; results are structured data, not prose).

#### Tests
- [ ] Probe-absent path: fixture run asserts the verify_gates fallback executes and the degraded telemetry event is emitted.
- [ ] Synthesis mapper unit tests: runtime-shaped fixture input → exact gate-result schema out, including blocking-flag preservation.

#### Rollback
`git revert`; with the probe short-circuiting to the degraded path, reverting only removes the delegation branch — `verify_gates.py` behaviour was never modified.

---

### ISSUE-059: Deflate scaffolding residue — persona blocks, confidence-rating boilerplate, inline prompts

> Evolution audit roadmap 3a: three classes of pure capability-scaffolding (A-bucket) survive across the surface. (1) `## Execution Principles (absorbed from the <persona> — ISSUE-034)` blocks in prd/diagnose/refactor/migrate plus diagnose's step 5.5 six-item cognitive checklist. (2) Self-Review confidence-rating (High/Med/Low) boilerplate in ~22 of 32 agents — SPEC-010 already recorded self-grading sycophancy as a defect, and business-analyst itself declares its Self-Review "not the load-bearing gate"; the load-bearing checks are separate-context auditors and scripts. (3) `/implement`'s ~50-line inline figma-converter prompt duplicating the agent file it invokes.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; SPEC-055 / docs/evolution_audit.md roadmap item 3a)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-059-deflate-scaffolding-residue
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/103
- PR: https://github.com/pillip/claude-dev-kit/pull/106
- Depends-On: none

#### Goal
The three scaffolding classes are removed with behaviour-relevant invariants preserved: prompts shrink, no gate weakens, and the deleted self-checks are demonstrably owned by an external check (auditor, validator, or checkpoint) or acknowledged as dropped.

#### Scope (In/Out)
- In:
  - Delete the four persona blocks and diagnose step 5.5; keep each skill's actual invariants (regression-test rule, one-major-bump rule, behaviour-preserving rule) stated as contract lines where not already.
  - Remove the Self-Review confidence-rating boilerplate from agents where a downstream script/auditor owns the check; keep genuinely distinctive self-checks (e.g., reviewer's false-positive/blind-spot scan, developer's blast-radius check) as explicit exceptions listed in the PR.
  - Replace `/implement`'s inline figma-converter prompt with a reference to the agent definition (single source).
- Out:
  - The uiux triplet skills/agents (ISSUE-060 owns them).
  - Any change to auditors, validators, or checkpoint behaviour.

#### Acceptance Criteria (DoD)
- [ ] Given the edited skills/agents, when grepped, then no `Execution Principles (absorbed from` block and no confidence-rating boilerplate remains outside the documented exception list.
- [ ] Given the full test suite (including preamble/fragment/frontmatter lint tests), when run after the deletions, then it passes — tests that pinned deleted boilerplate are updated in the same PR, not weakened.
- [ ] Given `/implement`'s SKILL.md.tmpl, when the figma loop section is read, then the subagent contract is a reference to `agents/figma-converter.md` plus call parameters, not a duplicated prompt body.

#### Implementation Notes
- Several tests pin agent prompt structure (test_agent_effort, test_design_fragments, test_preambles) — update assertions alongside, never delete a failing test to make the diff pass.
- Where a deleted self-check has no external owner, say so in the PR description (honest-drop list) rather than silently removing the only check.

#### Tests
- [ ] A lint test asserting the persona-block marker and the confidence-rating boilerplate pattern do not reappear (occurrence-whitelist for the documented exceptions).

#### Rollback
`git revert` per file class; deletions are independent across the three classes.

---

### ISSUE-060: Contract-convert the uiux triplet — strip craft tutorials, keep gates and anti-slop contracts

> Evolution audit: the uiux/mobile-uiux/desktop-uiux skills (568/590/648 lines) plus their developer agents (193/241/300 lines) are the kit's largest fast-depreciating surface — craft tutorials (CSS mechanics, motion duration bands, Expo config pins, Electron perf rules) that frontier models absorb release by release. The durable value is the falsifiable gates (pilot gate with separate-context critique, literal_quote, Signature Move, 2–3 cues), the anti-slop trio (banned-defaults, Brief-overrides ledger, self-similarity check), and the cross-document consistency contracts. Depends on ISSUE-056 (sweeps must be scripted before the prose that hosts them is cut) and ISSUE-059 (boilerplate classes removed first so this diff is purely the triplet).

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-060.md
- PRD-Ref: none (kit self-development; SPEC-055 / docs/evolution_audit.md roadmap item 3b)
- Priority: P1
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-060-uiux-triplet-contract-conversion
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/114
- PR: https://github.com/pillip/claude-dev-kit/pull/116
- Depends-On: ISSUE-056, ISSUE-059

#### Goal
The three uiux skills and their developer agents shrink to contract + gates — platform knowledge the model already has is deleted; every surviving MUST is either a script-checked gate or a named contract — without weakening any existing gate.

#### Scope (In/Out)
- In:
  - Extract the shared surviving text (anti-slop trio, pilot-gate protocol, cross-doc consistency rules) into `scripts/fragments.py` tokens over the existing `UIUX_SKILLS` tuple (the ISSUE-041/054 mechanism), deleting the three near-verbatim copies.
  - Delete craft-tutorial prose: CSS mechanics lists, duration-band tables, Expo dependency pins, Electron perf prescriptions — except items the SPEC explicitly marks as still-failing empirical knowledge, which stay with a KIT-DEBT-style depreciation trigger.
  - Replace Phase 5.5 model-executed sweep instructions with ISSUE-056 validator calls (via ISSUE-057's checkpoint wiring where it exists).
- Out:
  - The pilot gate's separate-context structure (unchanged — it is C-bucket).
  - figma2proto/figma-converter (different pipeline, different issue if ever).
  - Behaviour of `create` vs `extend` modes (ISSUE-054 contract preserved).

#### Acceptance Criteria (DoD)
- [ ] Given the converted skills, when a design run executes on a fixture brief, then every gate that passed/failed before conversion passes/fails identically — gate behaviour is the regression surface, not prose similarity.
- [ ] Given the three SKILL.md.tmpl files, when diffed against main, then shared surviving text exists once in `scripts/fragments.py` and zero times as per-skill copies (extend `tests/test_design_fragments.py`).
- [ ] Given the deleted tutorial content, when the SPEC's keep-list is read, then every retained prescription names its depreciation trigger; everything else is gone (no orphaned MUSTs without an owner gate).

#### Implementation Notes
- SPEC decides the keep-list: which prescriptions are still-failing empirical knowledge (kept with trigger) vs model-absorbed (deleted). Measurable comparator for the decision: spot-check generations with/without the prescription on the current model tier.
- Line counts are an outcome, not a target — do not chase a number; chase "every MUST has an owner".

#### Tests
- [ ] Fragment drift guard extension (single-skill edit of shared text fails the suite).
- [ ] Gate-parity fixture: pilot gate + sweeps produce identical verdicts pre/post conversion on the same fixture.

#### Rollback
`git revert` of the triplet PR restores current prose; ISSUE-056 validators and 057 checkpoints are independent and unaffected.

---

### ISSUE-061: Consolidate the scan-*/greenfield sibling agent pairs behind an evidence-mode flag

> Evolution audit roadmap 5: five agent pairs are near-duplicates by design — planner/scan-planner, qa-designer/scan-qa-designer, architect/scan-architect, data-modeler/scan-data-modeler, requirement-analyst/scan-analyst. Each scan twin deliberately mirrors its greenfield sibling's output template "for downstream compatibility", differing only in the evidence contract (CONFIRMED/INFERRED tags, Evidence fields, audit-not-redesign stance). The output contracts being already identical makes consolidation cheap; the risk is losing the scan twins' forensic posture, which must survive as an explicit mode.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-061.md
- PRD-Ref: none (kit self-development; SPEC-055 / docs/evolution_audit.md roadmap item 5)
- Priority: P2
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-061-scan-sibling-consolidation
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/104
- PR: https://github.com/pillip/claude-dev-kit/pull/107
- Depends-On: none

#### Goal
One agent per domain serves both greenfield and scan invocations, with the evidence contract (provenance tags, Evidence fields, as-is-not-to-be stance) activated by an explicit mode — roster shrinks by up to 5 with zero change to either mode's output contract.

#### Scope (In/Out)
- In:
  - SPEC first: per pair, merge vs keep — ISSUE-034's criterion applies (separate context is a valid reason to keep a twin; the SPEC must argue each pair, not blanket-merge).
  - For merged pairs: an `evidence-mode` section in the unified agent gating the scan-only rules; `/scan` and `/kickoff` invocation prompts updated to select the mode.
  - Roster/test/README sync (test_agent_effort roster, agents table, issues.md header counts are generated or updated per the record-tests lesson).
- Out:
  - codebase-scanner and design-scanner (no greenfield twin; unchanged).
  - Any change to either mode's output document templates — downstream compatibility is the invariant that makes this safe.

#### Acceptance Criteria (DoD)
- [ ] Given a `/kickoff` run on a PRD fixture, when the merged agents produce their documents, then output is template-identical to the current greenfield agents' output (section-level diff, no evidence-mode artifacts leaking in).
- [ ] Given a `/scan` run on a code fixture, when the merged agents run in evidence mode, then every claim carries CONFIRMED/INFERRED + source citation and issues carry Evidence fields — the scan contract survives verbatim.
- [ ] Given the SPEC keeps any pair split, when the decision is read, then it cites which ISSUE-034 criterion applied (not "felt safer").

#### Implementation Notes
- The scan twins' distinctive content is mostly their evidence rules, which read as a self-contained block — extraction into a shared mode section should be mechanical; the hard part is prompt-length budget per agent, which the SPEC should measure.
- Mode selection must come from the calling skill explicitly, never inferred by the agent from context (predictability guard).

#### Tests
- [ ] Per-domain golden-output comparison for both modes against current-main fixtures (template-structure assertions, not byte equality).

#### Rollback
Pairs are independent — revert any single pair's merge without touching the others; the retired twin files restore from git.

---

### ISSUE-062: Dissolve A-bucket conversational agents into their skill contracts

> Evolution audit roadmap 6: five agents' remaining value is invariants their calling skills already state or can absorb — brainstormer and business-analyst (SPEC-018 made the skills own the delegation routing and claim-provenance invariants; the agents' conversational technique is native capability), devops (generic best-practice checklist), documenter ("commands must exist" verification rule + ship-scoped early exit), copywriter (per-screen × per-state inventory contract). Dissolving them continues the ISSUE-034 roster diet with the SPEC-055 criterion: conversation-shaping prompts are A-bucket; only their invariants survive, as skill contract lines.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-062.md
- PRD-Ref: none (kit self-development; SPEC-055 / docs/evolution_audit.md roadmap item 6)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-062-dissolve-a-bucket-agents
- GH-Issue: #105 https://github.com/pillip/claude-dev-kit/issues/105
- PR: #108 https://github.com/pillip/claude-dev-kit/pull/108
- Depends-On: none

#### Goal
Each of the five agents is either dissolved (invariants absorbed into the calling skill, agent file deleted, callers rewired) or kept with a recorded ISSUE-034/SPEC-055 justification — ending with every surviving roster entry holding a stated bucket.

#### Scope (In/Out)
- In:
  - SPEC first, arguing each agent separately (the ISSUE-034 precedent: a blanket audit over-counted; per-agent analysis found fewer true dissolutions).
  - For dissolved agents: invariant absorption into the skill `.tmpl`, caller rewiring (team-lead dispatch table, kickoff/scan orchestration), agent file deletion, roster/test/README sync.
  - Separate-context needs survive dissolution: where a skill used the agent for context isolation (not expertise), the skill keeps a subagent call with an inline contract instead of a roster agent.
- Out:
  - The three uiux developer agents (ISSUE-060 shrinks them in place; dissolution is a later question).
  - architect (plan-mode delegation is its own future idiom candidate, not a dissolution).

#### Acceptance Criteria (DoD)
- [ ] Given a dissolved agent's calling skill, when its workflow runs on a fixture, then every invariant the agent enforced (e.g., business-analyst's no-data literal and single-source range rendering) is still observably enforced — cite where each landed.
- [ ] Given the final roster, when the SPEC's decision table is read, then all five agents have an explicit dissolve-or-keep verdict with the criterion that decided it.
- [ ] Given the full test suite after rewiring, when run, then it passes with roster-pinning tests updated in the same PR.

#### Implementation Notes
- brainstormer/business-analyst were explicitly kept by ISSUE-034 as "029 degraded-path research agents, freshly guard-tested" — the SPEC must address why SPEC-018's landing changes that verdict (the skills now own the degraded path routing) or keep them.
- Deletion order: rewire callers first, delete files last, one agent per commit for revert granularity.

#### Tests
- [ ] Per-dissolved-agent invariant tests at the skill level (the absorbed contract lines are asserted by the same fixtures that previously exercised the agent).

#### Rollback
One commit per agent — revert restores any single agent and its wiring independently.

---

### ISSUE-063: Fix verify_design_sweeps SPEC-056 contract deviations — multi-line CSS evasion, concatenated `all --json`, fail-open `all` without `--class`

> ISSUE-056 review follow-up (docs/review_notes/ISSUE-056.md on branch issue/ISSUE-056-sweeps-to-validators, PR #101): of the 8 Medium findings left unfixed under the minimal-fix policy, three deviate from the SPEC-056 contract itself and sit directly on the invocation surface ISSUE-057/ISSUE-060 will wire: (1) a flex-calc-width declaration split across lines evades detection — SPEC-056 contract 3 deviation (the scan is line-wise where the oracle, the browser's CSS parser, is declaration-wise); (2) `all --json` emits concatenated JSON objects no single `json.loads` can read — contract 5 deviation (machine-readable output); (3) `all` without `--class` exits 0 with the Signature Move sweep silently unenforced — recreating exactly the skipped-self-check hole the validators exist to close. The reviewer recommended batching these into one follow-up so the checkpoint wiring does not inherit them.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-056.md (existing — this issue conforms the implementation to it; no new spec)
- PRD-Ref: none (review follow-up; review lesson "hand-rolled parser mirroring an oracle must match its edge cases" — native memory review-lessons.md, ISSUE-042 class)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-063-sweeps-contract-conformance
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/109
- PR: https://github.com/pillip/claude-dev-kit/pull/111
- Depends-On: ISSUE-056

#### Goal
`scripts/verify_design_sweeps.py` matches SPEC-056 contracts 3 and 5 exactly — multi-line declarations detected, `all --json` parseable in one `json.loads`, and `all` without `--class` fails closed — before ISSUE-057/060 wire it into checkpoint phases.

#### Scope (In/Out)
- In:
  - Normalize CSS to declaration level before the flex-calc-width scan (strip comments, collapse whitespace/newlines) instead of adding a second line-wise regex.
  - `all --json` aggregates every sweep's result into a single parseable JSON document (one top-level object keyed by sweep, matching SPEC-056 contract 5's per-sweep result shape).
  - `all` without `--class` exits non-zero — either a usage error demanding `--class` or an explicit opt-out flag; never a silent 0 with Signature Move unenforced, and the output names the unenforced sweep.
  - Mutation-pair fixtures per fix (defect present → non-zero; defect removed → 0).
- Out:
  - Detection-robustness hardening of the tell/quote matchers (ISSUE-064).
  - Wiring into skill prose/checkpoint phases (ISSUE-057/060 own the call sites).
  - `verify_hollow_tests.py` (no contract deviations recorded against it).

#### Acceptance Criteria (DoD)
- [ ] Given a styles fixture whose flex-calc-width declaration is split across multiple lines (including a variant with an interleaved CSS comment), when the sweep runs, then it exits non-zero naming the declaration exactly as it does for the single-line form; given the declaration is removed, then it exits 0.
- [ ] Given any fixture set, when `verify_design_sweeps.py all --json` runs, then stdout parses with a single `json.loads` call and contains every sweep subcommand's result (SPEC-056 contract 5).
- [ ] Given `all` invoked without `--class`, when it runs, then it exits non-zero and the output names the Signature Move sweep as unenforced — no code path lets `all` report success while silently skipping a sweep.
- [ ] Review-lesson prevention: given each fixed check, when its mutation pair runs (defect present vs removed), then the result flips in both directions — no fix is validated only on the positive fixture.

#### Implementation Notes
- Provenance: docs/review_notes/ISSUE-056.md Medium findings (the three SPEC-contract ones); SPEC-056 contracts 3 and 5.
- Review lesson (native memory, ISSUE-042 class): a hand-rolled parser that mirrors an oracle must match its edge cases — the CSS scan mirrors the browser's declaration-level parsing, so normalize to declarations rather than patching the line regex per evasion variant.
- Keep the verify_* family exit-code conventions (0/1/2) and the per-sweep CLI unchanged; only `all`'s aggregation and the CSS normalization change. Landing before ISSUE-057/060 means the `--json` shape change has zero call-site migrations — hence P1 and the Depends-On ordering.

#### Tests
- [ ] Multi-line and comment-interleaved flex-calc-width fixtures detected identically to single-line; removal flips to pass (extend the ISSUE-056 fixture set).
- [ ] `all --json` output round-trips through `json.loads`; asserted keys cover every sweep subcommand.
- [ ] `all` without `--class` exits non-zero naming Signature Move; with `--class`, behaviour is byte-identical to today.

#### Rollback
`git revert` — self-contained edits to `scripts/verify_design_sweeps.py` + tests; no call sites exist until ISSUE-057/060 wire them.

---

### ISSUE-064: Harden verify_design_sweeps matcher edges — encoded/case tell variants, non-rendered quote placements, zero-screen vacuity, input containment

> ISSUE-056 review follow-up, second batch: the five adjacent Medium robustness findings from docs/review_notes/ISSUE-056.md that are detection-quality issues rather than SPEC-contract deviations — the ai-tell check false-passes on `mock` appearing anywhere in a name; HTML-entity-encoded and case-variant tells go unmatched; the literal-quote validator is satisfied by quote text placed in `data-*` attributes or `<script>` blocks (not rendered text); the ai-tell sweep half-passes vacuously when zero screen files are found; symlinked/out-of-tree inputs are scanned without containment. Split from ISSUE-063 to keep the contract-conformance fix small; same file, so sequenced behind it.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-056.md (existing — hardening within its contracts; no new spec)
- PRD-Ref: none (review follow-up; review lessons "occurrence-whitelist over phrasing blacklist" + "mutation-test absence-guards with actually-removed strings" — native memory review-lessons.md)
- Priority: P2
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-064-sweeps-matcher-hardening
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/113
- PR: https://github.com/pillip/claude-dev-kit/pull/115
- Depends-On: ISSUE-063

#### Goal
The design-sweep matchers detect the recorded evasion/false-pass variants and refuse vacuous or out-of-tree input, closing the five robustness findings from the ISSUE-056 review.

#### Scope (In/Out)
- In:
  - Tell matching normalizes HTML entities and case before comparison (decode via `html.unescape`, case-fold), so encoded/case-variant tells are detected like literal ones.
  - Fix the `mock`-anywhere-in-name false pass recorded in the review notes (word-boundary/context-aware match, per the repro in docs/review_notes/ISSUE-056.md).
  - Literal-quote matching counts only rendered text — quote characters appearing solely in `data-*` attributes or `<script>` blocks do not satisfy it (extends the existing not-in-comments rule).
  - Zero screen files → the ai-tell sweep exits non-zero reporting an empty input set (SPEC-056's no-vacuous-pass AC applied uniformly, not half-passed).
  - Input containment: symlinks or paths resolving outside the target tree are skipped-with-report or fail the run — never silently scanned.
- Out:
  - The SPEC-056 contract 3/5 deviations (ISSUE-063).
  - New sweep categories or checkpoint wiring (ISSUE-057/060).

#### Acceptance Criteria (DoD)
- [ ] Given a screens fixture where a banned tell appears HTML-entity-encoded or case-varied, when the ai-tell sweep runs, then it exits non-zero naming the tell, identically to the literal form; removing it flips to pass.
- [ ] Given the review-notes repro where a name merely containing `mock` satisfied the check, when the hardened matcher runs, then the repro fixture no longer false-passes, and a fixture with legitimate usage still passes.
- [ ] Given a prototype whose literal_quote characters appear only inside a `data-*` attribute or a `<script>` block, when the literal-quote validator runs, then it exits non-zero naming the quote as not rendered.
- [ ] Given an input set resolving to zero screen files, when the ai-tell sweep runs, then it exits non-zero reporting the empty input set — no vacuous half-pass.
- [ ] Given a fixture tree containing a symlink that resolves outside the tree, when any sweep runs, then the out-of-tree target is not scanned and the run reports the containment decision.

#### Implementation Notes
- Provenance: docs/review_notes/ISSUE-056.md adjacent Medium findings (branch issue/ISSUE-056-sweeps-to-validators, PR #101).
- Review lessons (native memory): keep occurrence-whitelist mechanics — normalize the haystack (entity-decode, case-fold) rather than multiplying blacklist phrasings; mutation-test every new guard in both directions with the actually-inserted/actually-removed string. Entity handling uses `html.unescape`, not a hand-rolled entity table (oracle-mirroring lesson).
- Same file as ISSUE-063 (`scripts/verify_design_sweeps.py`) — sequenced behind it to avoid conflicting edits; keep each finding's fix a separate commit for revert granularity.

#### Tests
- [ ] Fixture pair per finding (evasion variant detected; removal passes), extending the ISSUE-056/063 fixture set.
- [ ] Containment test: symlink-out-of-tree fixture asserts the target is skipped/failed and the decision is reported.

#### Rollback
`git revert` per finding commit — hardening is additive detection logic; no call-site or output-schema changes.

---

### ISSUE-065: Add provenance, freshness, and consume-once binding to the KIT_GATE_RESULTS_FILE delegation handoff

> ISSUE-058 review follow-up (docs/review_notes/ISSUE-058.md, unresolved High finding; branch issue/ISSUE-058-delegate-test-execution, PR #100): the `KIT_GATE_RESULTS_FILE` handoff artifact has no provenance, freshness, or one-shot binding — a schema-valid forged artifact plus env-var control activates the delegated branch, and probe gating is structurally a no-op because `verify` sits permanently in `RUNTIME_BUILTIN_SKILLS`. Shape validation is not provenance. The risk is bounded while the branch is dormant (nothing sets the env var; the bypass is loud via the unconditional `GATES DELEGATED` stdout marker; the artifact cannot be a committed file), but SPEC-058's Open Questions and test-plan GAP-058a name binding as a REQUIRED precondition before any activation PR wires the delegated branch into a blocking checkpoint. The review-hardening commit 64e4401 already landed shape-validation strictness, `.claude/run/` containment, the unconditional marker, and telemetry hardening — this issue adds the missing provenance layer and keeps activation blocked until it holds.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-058.md (existing, lands with PR #100 — this issue closes its Open Questions binding precondition; no new spec)
- PRD-Ref: none (review follow-up; review lessons "workspace-persisted state read by hooks/gates is untrusted input — validate at read time" (ISSUE-038 class) + new "delegation handoff artifacts are forgeable attestations — shape validation is not provenance" — native memory review-lessons.md)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-065-gate-results-provenance-binding
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/110
- PR: https://github.com/pillip/claude-dev-kit/pull/112
- Depends-On: ISSUE-058

#### Goal
`scripts/synthesize_gate_results.py` accepts a `KIT_GATE_RESULTS_FILE` artifact only when its provenance, freshness, and single-use are verified — refusing and degrading to `verify_gates.py` otherwise — so the binding check, not env-var presence, is the enforced precondition any future activation PR must build on.

#### Scope (In/Out)
- In:
  - Evaluate and implement the three SPEC-058-named mechanisms: (1) token/HMAC binding between the gate invoker and the artifact producer — the invoker (`scripts/verify_checkpoint.py::_run_verify_gates`) generates a per-run nonce/secret before delegation and the artifact must carry a valid MAC over its body; (2) freshness — artifact mtime >= gate-process start time; (3) consume-once — the artifact is deleted/invalidated after a successful read.
  - Refusal guard: when `KIT_GATE_RESULTS_FILE` is set but any binding check fails (missing/invalid MAC, stale mtime, already consumed), `synthesize_gate_results.py` refuses the artifact and degrades to `verify_gates.py`, with a distinct telemetry tag (`binding-rejected` vs the existing capability-absent degradation) and a loud stdout line naming the failed check.
  - Activation-blocked guard test: no blocking checkpoint phase consumes the delegated branch output unless the binding check sits in its path — wiring delegation into a blocking checkpoint without binding must fail the suite.
  - SPEC-058 append (Open Questions resolution): record that binding has landed and is the activation precondition; keep the dormant/activation-trigger documentation accurate.
- Out:
  - Actually activating the delegated branch in any blocking checkpoint (that is the future activation PR this issue gates).
  - Any change to `verify_gates.py` fallback behaviour or the `verify_gates.GateResult` contract consumed by checkpoints.
  - Probe (`has_skill.py`) redesign — binding supersedes the probe as the effective gate; probe exit codes are never treated as authorization.

#### Acceptance Criteria (DoD)
- [ ] Given `KIT_GATE_RESULTS_FILE` points at a schema-valid artifact with a missing or forged MAC, when `synthesize_gate_results.py` runs, then it refuses the artifact, degrades to `verify_gates.py`, returns the degraded path's result, prints the failed binding check, and emits the `binding-rejected` telemetry event — a forged artifact never yields delegated GateResults.
- [ ] Given a validly MACed artifact whose mtime predates the gate-process start time, when it runs, then the artifact is refused as stale and the degraded path executes, identically to the forged case except the named check.
- [ ] Given a valid, fresh, bound artifact consumed once, when a second invocation targets the same artifact, then it is refused (consumed/invalidated after first read) and the degraded path executes.
- [ ] Given a valid, fresh, bound artifact on first use, when synthesis runs, then the produced `GateResult` output and the `GATES DELEGATED` stdout marker are byte-identical to the pre-binding delegated path — no consumer change in `verify_checkpoint.py::_run_verify_gates`.
- [ ] Given the repo after this issue, when the activation-blocked guard test runs, then it verifies no blocking checkpoint path consumes the delegated branch without the binding check, and a fixture simulating unbound wiring fails the test (review-lesson prevention: workspace-persisted state read by gates is untrusted input — validated at read time, in both mutation directions).

#### Implementation Notes
- Provenance of this issue (cited by content; branch files not yet on main): docs/review_notes/ISSUE-058.md High finding — "no provenance/freshness/one-shot binding on the KIT_GATE_RESULTS_FILE handoff; schema-valid forgery + env control activates the delegated branch; probe gating structurally a no-op (`verify` permanently in `RUNTIME_BUILTIN_SKILLS`); shape validation is not provenance". SPEC-058 Open Questions + test-plan GAP-058a: binding is REQUIRED before any activation PR wires the delegated branch into a blocking checkpoint.
- Files: `scripts/synthesize_gate_results.py` (binding verification + refusal/degrade), `scripts/verify_checkpoint.py::_run_verify_gates` (nonce generation, process-start freshness reference, consume-after-read), telemetry schema (new `binding-rejected` event alongside the existing delegated/degraded tags from ISSUE-058).
- Mechanism sketch: HMAC key is per-run and ephemeral (never persisted to the workspace — the artifact lives under `.claude/run/` per the 64e4401 containment, and `.claude/run/` contents are untrusted input at read time, per the ISSUE-038 review lesson). Freshness uses the invoker's own process start, not wall-clock heuristics. Consume-once via unlink or rename-to-`.consumed` after a successful read, checked before parse.
- Review lessons (native memory review-lessons.md): "hook/gate-read workspace cache is untrusted input — validate at read time" (ISSUE-038 cache-poisoning class) and the new lesson from this finding, "delegation handoff artifacts are forgeable attestations — shape validation is not provenance". Mutation-test every guard in both directions (forged → refused, bound → accepted) — never validate on the positive fixture alone.
- The delegated branch stays DORMANT throughout: no runtime sets the env var today, and this issue's guard keeps it that way until the activation PR can point at a passing binding check.

#### Tests
- [ ] Mutation pair: schema-valid artifact with forged/missing MAC → degraded path + `binding-rejected` telemetry; same artifact correctly MACed → delegated path + `GATES DELEGATED` marker.
- [ ] Stale-mtime artifact (mtime < process start) refused; fresh artifact accepted.
- [ ] Consume-once: second read of the same artifact refused; artifact removed/invalidated after the first successful read.
- [ ] Degradation parity: the binding-rejected degraded run's checkpoint-visible result is identical to the capability-absent degraded run (only the telemetry tag differs).
- [ ] Activation-blocked guard: contract test fails when a blocking checkpoint phase is wired to consume delegated results without the binding check in its path.

#### Rollback
`git revert` — binding is additive in `synthesize_gate_results.py`/`verify_checkpoint.py` and the branch is dormant either way, so revert restores the pre-binding dormant state, not an activated unsafe path. The activation-blocked guard test couples any future activation PR to the binding check, so this issue must not be reverted after an activation PR lands without reverting that PR too.

---

### ISSUE-066: Make the SPEC-019 primary path reachable inside /sprint — runtime review skills are uninvokable from sub-task context

> 2026-10 sprint retrospective: all 6 review runs across the SPEC-055 sprint executed the DEGRADED path despite `has_skill.py` probes returning 2 (attempt) — runtime slash-skills (`/code-review`, `/security-review`) are not invokable from sub-task (Task tool) context, where every /sprint review actually runs. The flagship probe → delegate → synthesize → audit → degrade idiom (SPEC-019) is therefore interactive-only today: the kit's main loop never exercises its primary path. The degraded reviewer held up (0 unresolved Critical/High across 10 ships), but the architecture story and the dominant execution path disagree, and every sprint burns the attempt-then-degrade detour per dimension per issue.

<!-- ### ISSUE-066 SHIP NOTE -->
> **Shipped 2026-10-11 (PR #122). Review verdict PASS, 0 Critical / 0 High. AC-2 and AC-3 are met and mutation-pinned; AC-1 is met only in its dormant-landing form and its live-execution clause is NOT satisfied — the checkbox stays unchecked.** SPEC-066 deliberately took the dormant-landing branch (its Option C): the decision module, the `capability-absent` vs `context-unreachable` reason split, and the documented activation trigger all land, but the SPEC-019 primary path still does not execute inside /sprint today, so AC-1's "verified in a live sprint iteration" clause is outstanding.
> 
> **The review CORRECTED the stated cause of that dormancy, and the correction narrows the work left.** SPEC-066 claimed a categorical runtime limitation (no mechanism can reach the primary path from sub-task context). That conclusion is **confounded**: inside a Task sub-agent the *sub-agent's* `tools:` frontmatter wins over the skill's `allowed-tools`, and while `skills/review/SKILL.md` does grant `SlashCommand`, neither `agents/reviewer.md` nor `agents/team-lead.md` grants `SlashCommand` or `Skill` — no kit agent does. A general-purpose Task sub-agent with full tool access *does* receive a `Skill` tool listing both review skills. So SPEC-066 measured the kit's own configuration, not the runtime. The correction is appended to SPEC-066's Open Questions rather than left wrong inside an accepted spec. **ISSUE-072 is the activation trigger for this module** (verify the sub-agent skill-invocation row in `docs/cc_feature_matrix.md` first per the ISSUE-014 rule, then grant on the review path) — and it is what closes AC-1.
> 
> Shipping regresses nothing: the review gave a per-control equivalence verdict on this module's hardened writer and found two controls **stronger** than the baseline. Two ship-time reconciliations are recorded rather than hidden: the `skills/review/SKILL.md{,.tmpl}` same-hunk conflict with ISSUE-067 was resolved in favor of the decide-once structure (ISSUE-067's three `--script review` one-liners dropped as superseded; its brainstorm/bizanalysis one-liners untouched), and the `kit_telemetry` adoption SPEC-066 assumed turned out NOT to be a one-body swap, so it is deferred to **ISSUE-075** — see `docs/telemetry_schema.md`'s Emit-site inventory.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-066.md
- PRD-Ref: none (kit self-development; sprint retro finding; extends SPEC-019)
- Priority: P1
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-066-sprint-primary-path-delegation
- GH-Issue: #119 https://github.com/pillip/claude-dev-kit/issues/119
- PR: #122 https://github.com/pillip/claude-dev-kit/pull/122
- Depends-On: none

#### Goal
A /sprint review runs the SPEC-019 primary path when the runtime capability exists for the session, with the degraded path reserved for genuine capability absence — and telemetry distinguishes "capability absent" from "capability present but unreachable from this context".

#### Scope (In/Out)
- In:
  - SPEC first: enumerate and decide between candidate mechanisms — (a) hoist the review dimensions to the orchestrator level, where slash-skills are invokable, with results handed to the team-lead via an artifact contract (the ISSUE-065 binding pattern is the precedent for safe handoffs); (b) a probe mode that detects sub-task context and reports "unreachable-from-context" distinctly, so skills stop burning attempt-then-degrade detours; (c) any runtime capability that makes slash-skills reachable from sub-tasks, if one exists by implementation time.
  - Telemetry: new event tag separating `capability-absent` from `context-unreachable` degradations.
  - The degraded reviewer path remains fully intact as the fallback.
- Out:
  - Changing review content/dimensions or the synthesizer contract (SPEC-019 scope stands).
  - The research delegation path (/brainstorm, /bizanalysis) — interactive-invoked, unaffected today; follows whatever pattern this SPEC lands, later.

#### Acceptance Criteria (DoD)
- [ ] Given a /sprint review iteration in a session where the runtime review skills are available, when the review phase runs, then the primary path executes (runtime findings reach `synthesize_review_notes.py`) and telemetry records the delegated tag — verified in a live sprint iteration, not only unit fixtures.
- [x] Given a session where the capability is genuinely absent, when the review phase runs, then the degraded path executes unchanged and telemetry records `capability-absent`.
- [x] Given a sub-task context that cannot reach the runtime skills under the chosen design, when the review phase runs, then the detour is not silently retried per dimension — the context decision is made once and recorded as `context-unreachable`.

#### Implementation Notes
- Sprint-retro evidence: iteration 4 review report ("both reviews ran the degraded path despite probes returning 2 — runtime slash-skills uninvokable from sub-task context"); same pattern in iterations 1, 2, 9.
- If option (a) wins, the orchestrator-level run must preserve review independence (separate context from implement) — that constraint is why reviews live in sub-tasks today; the SPEC must address it explicitly.
- Handoff artifacts, if any, follow the ISSUE-065 precedent: provenance-bound, fresh, consume-once — never bare env-var trust.

#### Tests
- [x] Probe/context-detection unit tests for the three telemetry outcomes (delegated / capability-absent / context-unreachable).
- [x] If an artifact handoff lands: binding tests mirroring tests/test_gate_binding.py's mutation pairs.

#### Rollback
`git revert` — the degraded path is never modified, so reverting restores today's degraded-always sprint behaviour.

---

### ISSUE-067: Silent-skip instrumentation must announce itself — unify the telemetry emitter and announce its fallback paths

> 2026-10 sprint retrospective, corrected 2026-10-10. Original reading: two instances of instrumentation silently doing nothing — (1) the ISSUE-002 eval gate skipping on all 10 ships, (2) inconsistent telemetry emission. Instance (1) was mis-attributed: the eval gate (`scripts/eval_review.py`, rubric template, tests, /ship step 8 wiring) was deleted wholesale by PR #92 (commit 2a93d09 — "all 8 review_eval_*.md outputs it produced were never committed") before the 0.6.0 release and therefore before the SPEC-055 sprint. Zero `docs/review_eval_*.md` artifacts means "component removed by design", not "silent skip" — current `skills/ship/SKILL.md` has no eval step; only stale `scripts/__pycache__/` .pyc residue remains. The mis-reading itself is the strongest evidence for the thesis: an instrument's absence produced no signal, and for a full retro cycle that no-signal was confusable with "live gate silently skipping". Instance (2) stands unchanged: ISSUE-065's review `review_degraded_path_used` event was a silent no-op (no shared emitter, `KIT_RUN_ID` unset in sub-task env) while ISSUE-063's sub-task hand-appended JSONL events. An instrument that can no-op without saying so reads as "covered" when it did not run — SPEC-056's no-vacuous-pass rule, applied to the kit's own instrumentation.

> **Amended 2026-10-10** (team-lead pre-implement premise check, commit 2a93d09): evidence paragraph rewritten; Scope In item 1 and AC #1 re-targeted from the removed eval gate to instruments that exist today (the telemetry emit surface). Resurrecting the eval gate is explicitly out of scope — PR #92's deflation decision stands.

<!-- ### ISSUE-067 SHIP NOTE -->
> **Shipped 2026-10-11 (PR #123). All three ACs met; two unresolved High findings are carried by filed follow-ups, not closed here.** Review verdict PASS-with-fixes (3 findings fixed in-review, 0 Critical). Carried gaps: **ISSUE-070** — `emit_event`'s containment check compares two values both derived from the caller-supplied root, so it is structurally unfalsifiable for a non-symlinked root; a planted FIFO at the predictable run path hangs `os.open`; and the docstring's "NEVER raises" is false (reproduced by closing stdout). **ISSUE-071** — `KIT_RUN_ID` has no producer anywhere in the kit, so the fallback announcement fires on 100% of runs (observed live on this ship's own post-merge gate run), which is the shipped instrument re-creating the no-signal-reads-as-all-clear shape one level up. Neither gap blocks the capability this issue delivers.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; sprint retro finding, premise corrected 2026-10-10; extends the ISSUE-001 telemetry surface — the ISSUE-002 eval gate it originally named was removed by PR #92)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-067-silent-skip-instrumentation
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/120
- PR: https://github.com/pillip/claude-dev-kit/pull/123
- Depends-On: none

#### Goal
Every existing non-blocking instrument — today, the kit's telemetry emits — either runs or announces its skip/fallback with a named reason (the knob or condition in the message), in stdout where the phase report can see it and in the event body where one is written, so "no signal" can no longer be confused with "all clear".

#### Scope (In/Out)
- In:
  - One shared emit helper for kit scripts (append JSONL under `.claude/run/` honoring the existing writer hardening — O_NOFOLLOW, dir containment, truncation per ISSUE-058): hand-rolled per-script emitters and silent no-ops both migrate to it.
  - The helper's own skip/fallback paths each announce instead of silently no-op'ing: absent `KIT_RUN_ID` → documented fallback (generate-and-print, or an explicit `unattributed` run id) with the fallback visible in the event body; containment-violation rejection → named-reason announcement (nothing written outside `.claude/run/`).
  - Audit the existing emit call sites (review/bizanalysis/brainstorm delegation tags, ship, checkpoint) for the same silent-drop shape: every site uses the shared helper or carries a recorded justification.
- Out:
  - Resurrecting the ISSUE-002 eval gate (removed by design in PR #92 / commit 2a93d09 — the deflation principle stands; do not re-add self-referential machinery no user hits).
  - Making any instrument blocking (emits stay advisory/non-blocking).
  - New telemetry dimensions or the deferred ISSUE-001 analytics scope.

#### Acceptance Criteria (DoD)
- [x] Given a kit script emitting through the shared helper, when one of the helper's skip/fallback paths triggers (`KIT_RUN_ID` absent; containment violation rejected), then the condition is announced with the named knob/reason in stdout and — where an event is still written — reflected in the event body; a silent no-op is no longer possible (mutation test both directions: force each path and assert the announcement; clean path asserts no announcement line).
- [x] Given any kit script emitting a telemetry event without `KIT_RUN_ID`, when it emits, then the event is written under the documented fallback instead of silently dropped, and the fallback is visible in the event body.
- [x] Given the emit-call-site audit, when it completes, then every site either uses the shared helper or carries a recorded justification — no hand-rolled appender remains unexamined.

#### Implementation Notes
- Premise correction (2026-10-10): the original "eval gate skipped silently on all 10 ships" evidence was wrong — PR #92 (commit 2a93d09) deleted the gate before the sprint. Do not reference or restore `scripts/eval_review.py`; the stale `scripts/__pycache__/` .pyc files are residue, not a live surface.
- Surviving evidence: iteration 4 report "065's `review_degraded_path_used` telemetry was a silent no-op while 063's sub-task hand-appended JSONL events".
- Review lessons: print the knob name in the failure message it remediates (the `KIT_RUN_ID` fallback and containment-rejection messages must name the condition); workspace-writable event files follow the ISSUE-058 writer hardening; mutation-test announcements in both directions (fallback → announced; clean emit → no announcement line).
- A rejected containment violation cannot carry its announcement in the event (nothing is written) — the stdout/stderr line is the only signal on that path; test it as such.

#### Tests
- [x] Shared-emitter unit tests: with and without `KIT_RUN_ID` (fallback id present in the event body), containment violations rejected with a named-reason announcement, truncation preserved, O_NOFOLLOW honored.
- [x] Per-fallback-path mutation fixtures: force each skip/fallback cause and assert the announcement; clean-path fixture asserts no announcement line (hollow-pass guard).
- [x] Migration pins: each migrated call site emits a schema-identical event through the shared helper (fixture-pin at the delegation seam).

#### Rollback
`git revert` — announcements and the shared helper are additive; instruments stay non-blocking throughout.

---

### ISSUE-068: Discovered issues must enter the sprint queue's visibility automatically

> 2026-10 sprint retrospective: ISSUE-063/064/065 were created mid-sprint by the planner (correctly registered in issues.md Board + Detail) but `sprint_queue.py next-action` never surfaced them — the queue's roster is the sprint_state Issue Progress table, and nothing added rows for the new issues. The orchestrator noticed by cross-reading the Board and hand-added three rows; without that, the sprint would have reported DONE with two P1 review follow-ups (one an unresolved-High security precondition) silently stranded in backlog. State-contract gap between the planner's registration surface (issues.md) and the queue's visibility surface (sprint_state.md).

<!-- ### ISSUE-068 SHIP NOTE -->
> **Shipped 2026-10-11 (PR #121) with UNMET acceptance criteria — AC-1 and AC-3 FAIL.** `augment_roster_from_board` re-derives `watermark = max(rostered_nums)` from the **mutable** sprint_state Issue Progress table while `compute_queues`/`choose_action` order `implement_ready` by **priority, not ID**, so the control re-hides what it surfaced. Replayed on this issue's own motivating case (063/064/065 with the two P1s rostered and 064 still `backlog`): `next-action` returns a bare `DONE`. AC-2 holds only for IDs **above** the watermark. Merged regardless because the rostered-row engine is byte-identical to main (independently verified on the live sprint files) and the PR carries two confirmed High fixes — the huge-ID `int()` crash via CPython's `sys.int_max_str_digits` cap, and discovery starving the STUCK escalation with no terminating counter. **ISSUE-069 carries AC-1 and AC-3; the goal of this issue is NOT reached.** The AC checkboxes below stay unchecked deliberately.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; sprint retro finding; extends ISSUE-052's queue semantics)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-068-discovered-issue-queue-visibility
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/118
- PR: https://github.com/pillip/claude-dev-kit/pull/121
- Depends-On: none

#### Goal
An issue registered in issues.md during a running sprint becomes visible to `sprint_queue.py next-action` without manual state-table surgery — either the queue derives its roster from issues.md directly, or row-creation is an enforced step of the finding-to-issue path.

#### Scope (In/Out)
- In:
  - Decide the mechanism (small enough to not need a SPEC; record the choice in the PR): (a) `sprint_queue.py next-action` treats issues.md as the roster source of truth and auto-considers Board-registered backlog issues absent from the state table (emitting a visibility note), or (b) the team-lead finding-to-issue protocol gains a mandatory "add Issue Progress row" step enforced by `sprint_queue.py validate`.
  - A regression test reproducing this sprint's exact case: Board has a backlog issue with resolved deps, state table lacks its row → next-action must surface it (or validate must fail), not return DONE.
  - DONE-safety: the queue must not report DONE while any Board-registered, non-Manual, dep-resolved backlog issue exists.
- Out:
  - Any change to phase ordering, FINALIZE semantics, or the IRON LAW (ISSUE-052 contract untouched).

#### Acceptance Criteria (DoD)
- [ ] Given a running sprint whose state table lacks a row for a Board-registered backlog issue with resolved dependencies, when `next-action` runs, then the issue is surfaced (targeted or flagged) — never silently ignored.
- [ ] Given the same situation at sprint end, when the queue computes DONE, then DONE is refused or annotated until the stranded issue is acknowledged — a sprint cannot close over invisible ready work.
- [ ] Given the previous sprint's recorded sequence (063/064/065 created in iteration 1, rows absent), when replayed as a fixture, then the fix surfaces all three without orchestrator intervention.

#### Implementation Notes
- Evidence: sprint_state.md recovery log, iteration 2→3 transition (orchestrator hand-added rows 2026-10-09).
- Review lesson 8 applies: loosening the queue's input contract (reading the Board) must be scoped so existing callers' failure modes stay pinned — add fixtures for the legacy exact-table path alongside.

#### Tests
- [ ] Fixture replay of the 063/064/065 case (row-less Board backlog issue → surfaced).
- [ ] DONE-refusal fixture (stranded ready issue at sprint end).
- [ ] Legacy-path pins: existing next-action fixtures unchanged.

#### Rollback
`git revert` — queue/validate changes are self-contained; the manual row-surgery workaround remains documented in the sprint recovery log.

---

### ISSUE-069: Pin the sprint roster boundary at sprint start — stop the watermark ratchet from re-hiding and auto-dispatching Board issues

> ISSUE-068 review triage (2026-10-10; docs/review_notes/ISSUE-068.md + docs/test_plan.md GAP-068a/GAP-068b, PR #121): the discovered-issue visibility control ISSUE-068 added has one mechanism with two High-severity harms. `scripts/sprint_queue.py::augment_roster_from_board` re-derives `watermark = max(rostered_nums)` from the **mutable** sprint_state Issue Progress table on every invocation, while `compute_queues`/`choose_action` order `implement_ready` by **priority, not ID**. **Harm A — the control re-hides what it surfaced**: once a higher-ID discovered issue is rostered, a lower-ID sibling drops below the new watermark and vanishes entirely — no target, no `unrostered` annotation, no `stranded` warning. Replayed on ISSUE-068's own motivating case: with ISSUE-063 and ISSUE-065 rostered (the two P1s dispatched first) and ISSUE-064 still `Status: backlog` with its dependency Board-done, `next-action` returns a bare `DONE` — ISSUE-068's AC-1 and AC-3 failing in exactly the scenario it was filed for. The same shape appears whenever priority inverts ID order (a P0 ISSUE-070 dispatched before a P1 ISSUE-069, independently verified). **Harm B — above-boundary pre-existing backlog is auto-TARGETED, not merely flagged**: the watermark excludes only IDs *below* the roster max, so a sprint deliberately scoped on older debt auto-pulls everything newer into `implement_ready` and drives it through implement -> review -> `gh pr merge`. Verified: roster ISSUE-010..011 with 040/055/066-068 open -> main returns `DONE`, the branch returns `PIPELINE` on three out-of-scope issues. ISSUE-068's AC-1 only requires *flagging*, so autonomous *targeting* of unscoped work is a choice, not a requirement. Every existing CLI test is a single invocation against a hand-written roster whose max is also the global max, so the suite is structurally blind to both harms.

<!-- ### ISSUE-069 SHIP NOTE -->
> **Shipped 2026-10-11 (PR #129). Review verdict: changes-applied-then-approved (review commits `e1dd218`, `bf0649c`), 0 unresolved Critical, 5 High fixed in review. All 7 ACs are met and test-backed by name — 190 tests in `tests/test_sprint_queue_watermark.py` (131 implement + 59 review), 12 mutations run in both directions and all 12 killed.** Four substantive disclosures follow. None is an oversight; each has a durable carrier visible from this entry rather than only from a PR body — the governing lesson of this sprint.
>
> **(a) This issue carried ISSUE-068's UNMET AC-1 and AC-3, and they are now MET.** ISSUE-068 shipped (PR #121) with those two ACs failing in exactly the scenario it was filed for, and its registry entry says so explicitly while leaving its own checkboxes deliberately unticked. They are closed here, by name: ISSUE-068's **AC-1** by `TestAC1PinnedBoundaryKeepsLowerIdSiblingVisible` — the 063/065-rostered, 064-still-`backlog` case now surfaces ISSUE-064 in `unrostered`, in `stranded`, and named in `reason`, with `test_ac1_negative_control_without_the_pin_064_vanishes_entirely` reproducing the bare `DONE` harm on a fixture differing by exactly one line, so the pin is proven load-bearing rather than merely present. ISSUE-068's **AC-3** by `TestAC3PriorityInversionAsAClass` plus `TestAC2TwoIterationReplayMonotonicity` — the harm is closed as a CLASS, including every shape where priority order inverts ID order, via the two-iteration replay harness that was the real structural gap (invoke `next-action`, apply the roster mutation to the on-disk fixture, invoke again, assert monotonicity). Single-invocation tests cannot see either harm, which is precisely why both shipped. `docs/test_plan.md` marks **GAP-068a RESOLVED**, and **GAP-068h** ("one out-of-range roster ID silently disables the whole control") is closed incidentally, as its own entry predicted it would be.
>
> **(b) The ABSENT-field state is a deliberate fail-OPEN — and the implement phase's own safety prose claimed the exact opposite.** The dispatch gate keys on field **presence**, so every *corrupted* form of `Roster-Watermark` fails closed and announces: malformed, decorated, duplicated, mis-cased, `+`-bulleted, NBSP/ZWSP-indented, `_emph_`/`~~strike~~`/`***triple***`-wrapped, blockquoted, out-of-range, floor-violating `ISSUE-000`, declared outside `## Meta`, or smuggled behind U+2028 — 15 value variants plus 15 layout variants, each now pinning **which** guard refused it. The **absent** state does not: a sprint_state carrying no field keeps the pre-069 behaviour and auto-**TARGETS** above-boundary Board issues. Re-measured at ship against post-ISSUE-076 main on the Harm B fixture (roster 010/011 pinned at 011, five higher-ID Board issues open): pinned → `DONE`/`targets: []`; absent → `PIPELINE` targeting all five, byte-identical to main. **This is AC-6-mandated** — AC-6 requires the absent state to match the legacy `max(rostered_nums)` derivation, and closing it would break ISSUE-068's own tests — so it shipped deliberately. But it is a third state that inherits the original defect, and it is reachable by **deleting one line from a file every phase executor rewrites every iteration**; the only thing preventing that today is model-followed prose in `skills/sprint/SKILL.md.tmpl` step 4d, inside a mechanism whose entire purpose is to constrain autonomous action. **The implement phase shipped the inverse claim:** `SKILL.md.tmpl` asserted "Above-boundary issues are flagged but NOT dispatched" unconditionally, and the PR body claimed "mangling *or dropping* the field does not re-open it" and "File rewrites can cost the sprint its precision; they cannot cost it its restraint" — self-contradicted by its own asymmetry table two paragraphs above. Review established ground truth by **running the engine rather than reading the report** and corrected the claims in three operator-facing places (the `.tmpl` restraint statement scoped to "ONLY while the field is present", plus an explicit "the gate is NOT fail-safe against a deleted field" bullet and a strengthened step-4d warning; the PR body's property 3 rewritten; a README caveat). Behaviour unchanged, claims fixed — a false restraint claim in the engine's own documentation would justify skipping the mechanical gate that is the actual fix. Durable carriers: **ISSUE-078** (P1, `Depends-On: ISSUE-069` — a deterministic check that a `Status: running` sprint_state carries an **accepted**, not merely present, `Roster-Watermark`) and **GAP-069a** in `docs/test_plan.md`.
>
> **(c) `diagnose_carry_forward_gaps` is unrequested surface that shipped rather than being cut.** ~49 engine lines plus a new `reason` channel plus ~17 tests — about **22% of the engine diff** — named by none of the 7 ACs, by neither the In nor the Out list, and by none of the Tests. The orchestrator asked for a **decision recorded in the PR discussion**; it got a decision *plus a feature*, and two independent reviewers reached the same yagni verdict. The risk is not theoretical: **both engine defects this review found live in this function**, not in the AC-driven code — a **High** where the function's own remediation advice, followed literally by an autonomous executor, made the engine target the already-shipped dependency for implement → review → `gh pr merge` (measured `PIPELINE targets: ['ISSUE-068']`; `compute_queues` resolves a rostered dependency only at `phase == "shipped"`, so a row added with the default `backlog` phase inverts the intent), and a **Medium** where the note echoed untrusted Board IDs unbounded, producing a 259,734-character `reason` from 60 rows carrying one 4299-digit dependency ID, burying `action`, `targets` and the `[dispatch: … NOT dispatched]` restraint marker under a quarter megabyte of digits in the very string an LLM orchestrator reads as the verdict (main returns 91 chars on the same input). Both FIXED in review and mutation-pinned. It was **LEFT IN** because deleting ~250 lines of green, mutation-tested, provably inert engine code — called after `choose_action`, only ever `result["reason"] +=`, verified by reading and by test — during review of a **ship-last** PR whose two siblings merge first was judged the larger risk. Durable carriers: **ISSUE-079** (P2, `Depends-On: ISSUE-069` — give it acceptance criteria or remove it) and **GAP-069b**; its behaviour is covered by **TC-069l**, which has no owning AC.
>
> **(d) The prior-sprint dependency-contract relaxation was explicitly DECLINED.** The orchestrator assigned this issue the open question of whether a rostered `backlog` row whose dependency is Board-`done` but has **no** Issue Progress row should resolve. Decision: **decline**. Relaxing the rostered-row dependency contract would change dependency semantics for **every rostered row in every sprint** as a side effect of a roster-*boundary* PR — review lesson 8 ("relaxing a shared CLI/engine contract for a new caller class must be scoped to that class"), with **TC-068d**'s table-only resolution left green and unmodified as the pin. The actual harm was that the stall was **silent**, not that it stalled, so it was addressed as **diagnosis** instead: `diagnose_carry_forward_gaps` explains the blocked row in `reason` while provably never touching `action`, `targets` or the queues. Recorded here, in the registry, because the decision — not the code — is the deliverable the orchestrator actually asked for. (The *implementation* of that diagnosis is disclosure (c): the decision was right; what shipped was more than a decision.)
>
> **(e) New behaviour-control env knob `KIT_SPRINT_DISPATCH_ABOVE_WATERMARK`** — opt-in dispatch of above-boundary Board issues, default OFF. Fail-closed value vocabulary (`1`/`true`/`yes`/`on`, case-insensitive, surrounding whitespace tolerated; `0`, `false`, `2`, empty, garbage and shell-metacharacter payloads all leave dispatch off), read at **call** time rather than import time so a sprint operator can actually set it, and its literal name echoed in `reason` whenever the gate releases or withholds anything — so a deliberately widened sprint is distinguishable from a runaway one in the sprint log. Documented per the env-knob lesson in all three required places: the owning module docstring, `skills/sprint/SKILL.md` (model-facing, via its `.tmpl`), and README's "Behaviour-control environment variables" section beside its same-module sibling `KIT_SPRINT_QUEUE_GH_TIMEOUT` — the README line was itself a review fix, since review lesson 2 requires the user-facing line **in the same PR**. Confirmed again at ship and still true: `tests/test_env_knob_docs.py`, cited with line numbers in `docs/review_notes/ISSUE-053.md`, **does not exist in the tree**, so the automated gate that would have caught the missing README line is not running — a recorded follow-up, not filed.
>
> **Ship-time reconciliation (merge, not rebase).** Main advanced four commits after this branch was cut from `fd322a3` — ISSUE-073/PR #127 and ISSUE-076/PR #128 plus their registry finalizations. Reconciled as a **merge of main into the branch** (`a490a6a`, pushed fast-forward) rather than a rebase, because a rebase would require a force-push; clean auto-merge, no conflicts, and the resolution is auditable on the PR. All five mandated re-verifications were re-run **after** the merge-up: (1) ISSUE-076's under-read-roster refusal (`unparsed_roster_rows` → `return 2`, `scripts/sprint_queue.py:1158-1178`) still sits strictly **upstream** of `parse_roster_watermark` (line 1221), which is upstream of `augment_roster_from_board(…, pinned_watermark=…)` (1229) and `compute_queues` (1233) — so a boundary decision can never be computed against a roster the engine could not fully read (review lesson 12: pin **position**, not merely presence); (2) AC-6 byte-identity re-established against the **new** main by a differential over 8 no-field fixtures — 7 byte-identical outputs, the 8th differing only by the one documented fallback note with every other key identical and main's `reason` preserved verbatim within it; (3) `tests/test_sprint_queue.py` resolves blob-hash-identical to main's post-076 blob `2d60569c` with all **177** of its test functions surviving, so this branch contributes no change to it and TC-068d/TC-068i are provably unmodified; (4) `python3 scripts/gen_skills.py --dry-run` reports all 20 SKILL.md files fresh, with the AUTO-GEN marker below the frontmatter (byte 0 is `-`, per ISSUE-035); (5) `templates/sprint_state.md` still parses to 0 roster rows with 0 unparsed rows under the new engine, identical to main, and its `ISSUE-NNN` placeholder is **refused** rather than honoured — a regenerate-from-template rewrite therefore announces a rejection instead of inventing a boundary, which is louder than a deletion. All four registry files resolved **blob-hash-identically** to main's side, so the squash carried no registry change, and the squash `aec20d1` is verifiably exactly the 8 branch files.
>
> **The ISSUE-052 idempotent merge guard had its first production exercise here, and it held.** The squash-merge of PR #129 was performed by a concurrently-running ship actor rather than by the actor that then completed the phase. The completing actor consulted `python3 scripts/sprint_queue.py ship-merge-decision --pr 129` **before** touching `gh`, received `{"action": "skip", "reason": "PR 129 is already merged — skip merge, proceed to smoke + registry finalization"}`, and therefore never attempted a second merge — exactly the crash-recovery contract ISSUE-052 specifies for an interruption between the merge and the smoke checkpoint. The probe ran **live rather than degrading**, which also re-exercised ISSUE-073's ref validation accepting the bare `129`. `next-action` on the live file then returned **FINALIZE** for ISSUE-069 while its roster row still read `reviewed`, which is that same ISSUE-052 classification behaving correctly, not a defect; resolving the row to `shipped` belongs to the batch executor that owns `docs/sprint_state.md`.
>
> **First production exercise of the control — measured at ship, on the sprint that produced it.** The three reviews in this batch filed ISSUE-077/078/079, all `Status: backlog` and all above this sprint's derived watermark of 76, and the live `## Meta` carried no pin — so once all three siblings reached `shipped` the queue would have driven unscoped follow-ups through implement → review → `gh pr merge`. The batch executor added `- Roster-Watermark: ISSUE-076` to the live `docs/sprint_state.md`; that line was inert on the pre-069 engine and was **armed by this very merge**. Measured on the live file immediately after merging: all three appear in `unrostered`, **no action targets any of them**, and `reason` carries `[roster-watermark: pinned at ISSUE-076 — 3 of 8 Board backlog issue(s) are above it]` plus `[dispatch: … flagged but NOT dispatched — set KIT_SPRINT_DISPATCH_ABOVE_WATERMARK=1 …]`. The restraint marker named **only ISSUE-077** at that moment, not all three, and that is correct rather than a shortfall: 078 and 079 carry `Depends-On: ISSUE-069`, which was not yet `shipped`, so they were never dependency-resolved candidates and the review's "report OUTCOMES, not intentions" fix makes the gate claim only what it actually removed.
>
> The counterfactual was then measured directly, on **copies** of the live file (the live file itself was never modified by the ship phase — checksum verified identical before and after), simulating the roster row flipped to `shipped`: **with the pin present** → `action: DONE`, `targets: []`, all three in `unrostered` *and* `stranded`, a `WARNING: 3 Board-registered backlog issue(s) … remain stranded: ISSUE-077, ISSUE-078, ISSUE-079. Acknowledge before closing the sprint.`, and the restraint marker now correctly naming all three. **With that single line deleted** → `action: PIPELINE`, `targets: ['ISSUE-077', 'ISSUE-078', 'ISSUE-079']`. One line is the entire difference between a sprint that closes with three acknowledged stranded issues and a sprint that autonomously implements three unscoped follow-ups. That is simultaneously proof the control works on its first real use and the sharpest available statement of why **ISSUE-078** (disclosure (b)) is the necessary next step. A third variant — the same line with its bullet mangled from `-` to `+` — was also measured live and correctly **failed closed**: `[roster-watermark: rejected (non-canonical field line, expected '- Roster-Watermark: ISSUE-NNN') — fell back …]` with the dispatch gate still shut, confirming the presence-keyed asymmetry (corruption is safe, deletion is not) on real data rather than only in fixtures.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-068 review triage, GAP-068a + GAP-068b; review lessons "Workspace-persisted state consumed by auto-running hooks is untrusted input — validate on read" and "Relaxing a shared CLI/engine contract for a new caller class must be scoped to that class" — native memory review-lessons.md)
- Priority: P1
- Estimate: 1.5d
- Status: done
- Owner: developer
- Branch: issue/ISSUE-069-roster-watermark-pin
- GH-Issue: 126
- PR: https://github.com/pillip/claude-dev-kit/pull/129
- Depends-On: ISSUE-068

#### Goal
`sprint_queue.py` computes Board visibility against a boundary pinned **once at sprint start**, so an issue surfaced in one iteration stays surfaced in the next, and issues newer than a deliberately-scoped roster are flagged without being dispatched.

#### Scope (In/Out)
- In:
  - Persist the boundary: a `- Roster-Watermark: ISSUE-<max rostered ID at sprint start>` line in the sprint_state `## Meta` block — field added to `templates/sprint_state.md`, written by the orchestrator at sprint creation per an instruction in `skills/sprint/SKILL.md.tmpl` step 1 (the skill is **AUTO-GENERATED** — edit the `.tmpl` and regenerate with `python3 scripts/gen_skills.py`; never hand-edit `skills/sprint/SKILL.md`).
  - `augment_roster_from_board` reads the pinned value instead of re-deriving `max(rostered_nums)`; absent or unusable value -> falls back to today's derivation with the fallback named in `reason` (backward compatibility for sprints already in flight).
  - Treat the parsed value as **untrusted workspace input**: canonical-ID fullmatch with a bounded digit count, range sanity against the live Board, duplicate/mis-cased/decorated `## Meta` field variants rejected -> fallback, never a crash and never a silently emptied `unrostered_ids` (the GAP-068h "one bad ID disables the whole control" shape).
  - Dispatch scoping for Harm B: rows synthesized from the Board **above** the pinned boundary are surfaced in `unrostered` but are NOT placed into `implement_ready` unless an explicit opt-in knob is set; the knob gets one line of docs in the owning module docstring and in `skills/sprint/SKILL.md.tmpl` (env-knob lesson).
  - A **two-iteration replay** test harness: invoke `next-action`, apply the resulting roster mutation to the fixture state, invoke again, assert on the second result. This harness is the structural gap — single-invocation tests cannot catch either harm.
- Out:
  - Phase ordering, FINALIZE semantics, the IRON LAW, or any other part of the ISSUE-052 contract.
  - The remaining ISSUE-068 review Mediums recorded as GAP-068c..GAP-068j (row-creation contract for synthesized targets, `stranded` consumer/exit class, `Manual` parse fail-open, fence-blind issue split, raw-roster-cell identity, `gh pr view` positional-ref injection) — triaged separately; do not absorb them here.
  - Renaming the `unrostered` / `stranded` JSON keys the sprint skill and team-lead read.

#### Acceptance Criteria (DoD)
- [x] Given a sprint whose `## Meta` pins `Roster-Watermark: ISSUE-062` and whose roster has since grown to include ISSUE-063 and ISSUE-065, when `next-action` runs with ISSUE-064 still `backlog` and its dependency Board-done, then ISSUE-064 is surfaced in `unrostered` and named in `reason` — not the bare `DONE` today's re-derived watermark returns.
- [x] Given any sprint fixture replayed across two consecutive invocations where the first invocation's targets are marked rostered before the second runs, when the second invocation runs, then every issue the first invocation surfaced is still surfaced or targeted by the second — visibility is monotonic within a sprint, and the test fails if the pinned boundary is reverted to the `max()` derivation.
- [x] Given a priority-inverted pair in one sprint (a P0 whose ID is higher than an open P1's, so priority order inverts ID order), when `next-action` runs after the P0 has been rostered, then the lower-ID P1 is still surfaced — the harm is fixed as a class, not only for the 063/064/065 shape.
- [x] Given a roster whose pinned boundary is ISSUE-011 while five higher-ID Board issues are open (the reviewer's verified fixture: 040/055/066-068), when `next-action` runs without the dispatch opt-in, then those newer issues appear in `unrostered` and no action targets them — out-of-scope work is flagged, never auto-driven through implement -> review -> merge.
- [x] Given the same roster with the dispatch opt-in explicitly set, when `next-action` runs, then the above-boundary issues ARE targeted and the opt-in knob's name appears in the emitted `reason`, so the broadened scope is visible in the sprint log rather than inferred.
- [x] Given a sprint_state `## Meta` with no `Roster-Watermark` line, when `next-action` runs, then behaviour matches the current `max(rostered_nums)` derivation (the TC-068i legacy byte-pins still pass) except for one named fallback note.
- [x] Given a `Roster-Watermark` value that is malformed, decorated (`**ISSUE-101**`, `ISSUE-101 (retry)`), out of the live ID range, or duplicated in `## Meta`, when the queue reads it, then the value is rejected with the rejection named in output and the derivation falls back — mutation-tested per variant, in both directions (bad value -> rejected + fallback, good value -> honoured).

#### Implementation Notes
- Provenance (branch files not yet on main — cite by content): docs/review_notes/ISSUE-068.md Highs, mirrored as `docs/test_plan.md` GAP-068a (watermark ratchet) and GAP-068b (above-watermark auto-targeting). Both name this exact candidate fix; GAP-068h names the pinned `## Meta` boundary as its remedy too, so it is closed incidentally.
- Files: `scripts/sprint_queue.py` (`augment_roster_from_board` boundary read + validation; `compute_queues`/`choose_action` dispatch scoping), `templates/sprint_state.md` (`## Meta` field), `skills/sprint/SKILL.md.tmpl` (sprint-start write instruction; regenerate via `python3 scripts/gen_skills.py` — the AUTO-GEN header must stay **below** the frontmatter per ISSUE-035's byte-0 rule), `tests/test_sprint_queue*.py` (two-iteration harness).
- No minimal in-file alternative exists for Harm A: the sprint-start boundary is simply not recoverable from mutable state. The opt-in dispatch gate alone fixes Harm B but not Harm A, so land the pinned boundary and use the gate for scoping.
- Review lesson (untrusted workspace input): the `## Meta` block is a workspace-writable file the queue reads back and acts on — validate at read time, treat any violation as "fall back + announce", never as data. Parse the field by collecting **all** occurrences and matching the name case-insensitively (ISSUE-042 duplicate-key pattern), since a duplicate benign-first field is exactly how this control would silently loosen.
- Review lesson (contract relaxation scoped to the new caller class): the legacy exact-table path must keep its pinned failure modes — add the backward-compat fixtures alongside, and keep TC-068d/TC-068i green unmodified.

#### Tests
- [x] Two-iteration replay of the 063/064/065 case: iteration 1 surfaces/targets 063+065, the fixture is mutated to roster them, iteration 2 still surfaces 064 (the test that fails on main's derivation).
- [x] Priority-inversion replay (P0 above a P1) across two iterations.
- [x] Harm B pair: pinned boundary ISSUE-011 with newer issues open -> flagged, never targeted without the opt-in; with the opt-in -> targeted plus the knob named in `reason`.
- [x] Backward compatibility: `## Meta` without the field -> output equals the legacy derivation (TC-068i byte-pins intact).
- [x] Untrusted-input matrix: malformed / decorated / out-of-range / duplicated / mis-cased field variants each rejected with a named reason and a fallback, asserted per variant plus a positive control.

#### Rollback
`git revert` — the boundary field is additive in `templates/sprint_state.md` and read with a fallback, so a revert returns to today's derivation without invalidating any sprint_state file already carrying the field (the field becomes an ignored comment-like line). Regenerate skills after the revert (`python3 scripts/gen_skills.py`) so `skills/sprint/SKILL.md` matches its `.tmpl`.

---

### ISSUE-070: Contain the telemetry emitter's write target and make its no-raise/no-hang contract true

> ISSUE-067 review triage (2026-10-10; PR #123): one unresolved High plus two same-module Mediums, all in `scripts/kit_telemetry.py::emit_event`. **High — containment cannot fail**: `emit_event` accepts `project_path`, does `mkdir(parents=True, exist_ok=True)` under it, then appends; the containment check compares two values **both derived from the attacker-supplied root**, so for a non-symlinked root it is structurally unfalsifiable. The review's partial fix (refuse when the project root is not an existing directory) closed only the non-existent-path case — the reviewer re-tested and appending into any existing writable directory still works (`~` and `~/.ssh` demonstrated). Closing it needs a **scope decision** between ISSUE-067's AC-1 ("auto-create, never silently skip") and ISSUE-058's containment invariant ("only ever write inside the kit project"); that decision is this issue. **Medium — a planted FIFO hangs the gate**: the target path `.claude/runs/<run-id>.jsonl` is predictable, and a FIFO planted there blocks `os.open` forever (exit 124). Unlike a raised exception, a hang is not caught by `verify_checkpoint.py`'s wrapper, so it stalls a gate checkpoint. **Medium — the documented contract is false**: the docstring says the helper "NEVER raises", reproduced false by closing stdout (`ValueError: I/O operation on closed file`), where main's pre-extraction emitter returned cleanly. This lands on a deadline: ISSUE-066 is explicitly instructed to adopt this helper at its ship-time rebase and to trust that contract. No FIFO / hardlink / device-node / TOCTOU / stdout-closed test exists anywhere in `tests/`.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-067 review triage — unresolved High + 2 Mediums in the same module; review lesson "Workspace-persisted state consumed by auto-running hooks is untrusted input — validate on read", write-side corollary from the ISSUE-058 review — native memory review-lessons.md)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-070-telemetry-containment
- GH-Issue: #140
- PR: #141 https://github.com/pillip/claude-dev-kit/pull/141
- Depends-On: ISSUE-067

#### Goal
`emit_event` writes only inside the kit project it was invoked for, cannot be made to hang by anything planted at its target path, and either honours the "never raises" contract its docstring advertises or stops advertising it.

#### Scope (In/Out)
- In:
  - Make the scope decision and record it in the PR: either `project_path` stops being the containment root (the root is derived independently — `bash scripts/worktree.sh root` / `CLAUDE_PROJECT_DIR` — and a caller-supplied path outside it is refused with a named reason), or auto-create is dropped for non-kit roots. Either way the containment check must compare the resolved target against a root the caller did not supply, so the check is falsifiable.
  - Non-regular-file hardening at the open: refuse FIFOs, device nodes and multiply-linked files (e.g. `O_NONBLOCK` on the open, or `fstat` after `O_NOFOLLOW` with an `S_ISREG` + link-count check) with a named-reason announcement instead of blocking — keeping the existing `O_NOFOLLOW`, dir containment and truncation behaviour from ISSUE-058/067 intact.
  - Make the contract true or true-by-wording: either widen the catch set so "NEVER raises" actually holds (closed streams -> `ValueError`, `OSError`, and `RecursionError`, which is not a `ValueError`), or narrow the docstring to name the raising conditions and pin a handler at every call site. Pick one; pin the chosen contract in tests so ISSUE-066's adopt-at-rebase instruction rests on a tested promise.
- Out:
  - The `KIT_RUN_ID` producer / fallback-noise decision (ISSUE-071) — same module, different defect, separate PR.
  - Making emits blocking, or adding telemetry dimensions.
  - Re-deriving the event schema: the clean-path event body stays byte-schema-identical to what ISSUE-067 ships.

#### Acceptance Criteria (DoD)
- [ ] Given `emit_event` called with a `project_path` outside the kit project that is an existing writable directory (`~`, `~/.ssh`), when it runs, then nothing is created or appended anywhere under that path, the refusal is announced with the named reason, and the same call against the real kit root succeeds — the containment check is proven falsifiable in both directions.
- [ ] Given a FIFO planted at the resolved `.claude/runs/<run-id>.jsonl` target (and, as separate cases, a symlink and a non-regular device node), when `emit_event` runs, then it returns within the test's timeout with the refusal announced and nothing written through the planted node; removing the non-regular-file guard makes this test hang/time out rather than merely assert differently.
- [ ] Given stdout closed by the caller, when `emit_event` runs, then the behaviour matches the module's documented contract — returns without raising if the docstring claims "never raises", or raises exactly the documented exception with a pinned call-site handler if the docstring is narrowed — and the test asserts the chosen contract, not both.
- [ ] Given a normal kit-rooted invocation on the clean path, when `emit_event` runs, then the appended event is schema-identical to ISSUE-067's shipped shape and no refusal or announcement line is printed (hollow-pass guard: the hardening must not make the happy path chatty).

#### Implementation Notes
- Provenance (branch files not yet on main — cite by content): ISSUE-067 review, High "containment compares two attacker-derived values; appending into any existing writable dir still works after the partial fix (`~`, `~/.ssh` demonstrated)"; Mediums "planted FIFO at the predictable run path hangs `os.open` (exit 124), and a hang is not caught by `verify_checkpoint.py`'s wrapper" and "docstring claims NEVER raises; closing stdout raises `ValueError`".
- Files: `scripts/kit_telemetry.py` (containment root derivation, open hardening, contract), its call sites audited by ISSUE-067, and `tests/` (no FIFO / hardlink / device-node / TOCTOU / stdout-closed coverage exists today — this issue creates that family).
- A hang is strictly worse than an exception here because the only wrapper that would have caught it catches exceptions, not stalls: write the FIFO test so the guard's removal is observable as a timeout (bounded `subprocess` timeout or `pytest-timeout`), per the hard-coded-timeout lesson's "handle 124 as a distinct outcome" rule.
- Review lesson (write-side untrusted-input corollary, ISSUE-058): `O_NOFOLLOW` on the open, realpath-contain the target dir, whitelist attacker-influenced name components, truncate attacker-derived payload text rather than dropping the event. This issue adds the missing leg: the containment root itself must not be attacker-supplied.
- Review lesson (forgeable-attestation lesson, point 6): run every `exists()`/`stat` probe of a caller-derived path **after** containment — a pre-containment probe whose refusal reason diverges observably is a filesystem-existence oracle. Keep refusal reasons uniform across the two classes or document the divergence.

#### Tests
- [ ] Containment mutation pair: outside-root existing writable dir -> nothing written + named refusal; real kit root -> event appended.
- [ ] Planted-node family: FIFO (timeout-bounded), symlink, device node, multiply-linked regular file — each refused with a named reason; guard-removal mutation makes the FIFO case hang.
- [ ] Contract test for the chosen no-raise/narrowed-docstring decision, with stdout closed; plus a call-site pin if the docstring is narrowed.
- [ ] Clean-path pin: schema-identical event, zero announcement lines.
- [ ] TOCTOU: target replaced with a non-regular node between the containment check and the open -> refused, not written.

#### Rollback
`git revert` — the hardening is additive inside `emit_event` and emits stay non-blocking either way, so a revert restores ISSUE-067's shipped emitter. If the docstring was narrowed rather than the catch set widened, revert the call-site handlers in the same commit so the contract and its consumers never disagree.

---

### ISSUE-071: Give KIT_RUN_ID a producer or stop announcing its absence on every run

> ISSUE-067 review triage (2026-10-10; PR #123), unresolved High: `KIT_RUN_ID` has **no producer**, so ISSUE-067's fallback announcement fires on 100% of runs and re-creates the failure mode it was built to fix, one level up. Verified: nothing in the kit *sets* the knob (grepped `scripts/ project/ skills/ agents/ templates/ hooks.json settings.snippet.json .github/`), and nothing *reads* `.claude/runs/*.jsonl` on any default path (`scripts/trace_query.py` reads the different `.claude/run/events.jsonl` stream). Net effect: every gate checkpoint in every project prints one `[kit-telemetry] fallback: KIT_RUN_ID unset ...` line and appends to a file no code consumes. A line emitted on every single run carries zero information, so the genuinely exceptional announcements ISSUE-067 added become background noise — against ISSUE-067's own Goal ("'no signal' can no longer be confused with 'all clear'" requires that signal be scarce).

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-067 review triage, unresolved High; review lesson "New env-var knobs need one line of docs at introduction time" — the knob's producer and consumer are the other half of that lesson — native memory review-lessons.md)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-071-run-id-producer
- GH-Issue: #142
- PR: #143
- Depends-On: ISSUE-067

#### Goal
A default gate-checkpoint run produces no telemetry fallback announcement, because either `KIT_RUN_ID` has a real producer or the unset-knob path is no longer announced per emit on stdout — leaving the exceptional announcements scarce enough to mean something.

#### Scope (In/Out)
- In:
  - Pick ONE resolution and record it in the PR: (a) **give the knob a producer** — ISSUE-067's own named alternative: generate a run id once per session (the existing once-per-session surface is `session_start.py`; the existing per-project state dir is `.claude/run/`) and export/print it so emits attribute to it; or (b) **demote the always-on path** — the unset-knob notice becomes at-most-once-per-process and/or stderr, while genuinely exceptional announcements (containment refusal, non-regular target, truncation) stay on stdout where the phase report sees them.
  - Either way the always-on stdout line stops: the announcement budget on a clean default run is zero lines.
  - Preserve ISSUE-067's no-silent-no-op property: under (b) the fallback stays visible **in the event body**, which is the durable record; the stdout channel is reserved for conditions a human should act on.
  - Decide and record the fate of the written stream: either a kit script reads `.claude/runs/*.jsonl` on a default path (named in the PR), or the stream is unified with the already-consumed `.claude/run/events.jsonl` that `trace_query.py` queries. A write-only artifact must not be the only thing this instrument produces.
- Out:
  - The containment / FIFO / no-raise defects in the same module (ISSUE-070).
  - New telemetry dimensions or the deferred ISSUE-001 analytics scope.
  - Making emits blocking.

#### Acceptance Criteria (DoD)
- [ ] Given a default project with no kit env knobs set, when a gate checkpoint runs and emits telemetry, then stdout contains zero `KIT_RUN_ID`-unset fallback lines, while forcing an exceptional condition (containment refusal) in the same fixture still prints its announcement — scarcity is asserted alongside retained signal.
- [ ] Given 20 emits within one process and `KIT_RUN_ID` unset, when they run, then at most one unset-knob notice is produced in total across the process (zero if resolution (a) supplies an id), and a per-emit notice fails the test.
- [ ] Given resolution (a), when a session starts, then a run id is produced once and subsequent emits in that session carry it in the event body; given resolution (b), when an emit falls back, then the fallback marker is still present in the event body — the ISSUE-067 "an instrument never no-ops silently" property is asserted under whichever branch ships.
- [ ] Given the stream written after this issue, when the recorded decision is applied, then either a named kit script reads it on a default path or it is unified with `.claude/run/events.jsonl`, and a test pins that the path written is the path read — no write-only artifact survives.

#### Implementation Notes
- Provenance (branch files not yet on main — cite by content): ISSUE-067 review High "`KIT_RUN_ID` has no producer, so the fallback announcement fires on 100% of runs"; producer grep covered `scripts/ project/ skills/ agents/ templates/ hooks.json settings.snippet.json .github/`; consumer grep confirmed `trace_query.py` reads `.claude/run/events.jsonl`, a different stream from `.claude/runs/<run-id>.jsonl`.
- Files: `scripts/kit_telemetry.py` (announcement policy / id resolution), `project/hooks/session_start.py` + `hooks.json` + `settings.snippet.json` if resolution (a) is chosen (both hook surfaces must stay in sync — ISSUE-032 precedent), `scripts/trace_query.py` if the streams are unified.
- Resolution (a) is the stronger fix but touches two hook surfaces and the session contract; resolution (b) is contained to one module. Either satisfies the Goal — the PR must state which and why, so the decision is auditable later.
- Review lesson (env-var knobs): whichever resolution lands, `KIT_RUN_ID` gets one line in the owning module docstring and one in the most relevant user-facing doc, and any surviving message names the knob it remediates.
- Parallelism note: ISSUE-070 edits the same module (containment, open hardening, raise contract) but a disjoint defect — no dependency either way; whichever lands second rebases on the first. Do not absorb the other's scope to avoid a rebase.
- Deflation check (PR #92 precedent): the point of this issue is behavioural — stdout noise on every gate checkpoint in every project, plus writes to an unread file. If the honest resolution is that neither a producer nor a consumer is worth building, then the correct outcome is to remove the stream and the announcement rather than to document the drift; record that as the decision and close the issue on the removal.

#### Tests
- [ ] Clean default run: zero fallback lines on stdout; forced containment refusal in the same fixture still announces (mutation pair, both directions).
- [ ] Repeat-emit budget: 20 emits with the knob unset -> at most one notice; reverting to per-emit announcement fails the test.
- [ ] Branch-specific pin: (a) session-produced id appears in the event body of subsequent emits; (b) fallback marker present in the event body with no stdout line.
- [ ] Path-identity pin: the path written by the emitter is the path the named consumer reads (or the unified `.claude/run/events.jsonl`), asserted from the production constants rather than a re-typed literal.

#### Rollback
`git revert` — under resolution (b) the change is a message-policy diff inside one module; under (a) revert the hook-surface edits together with the emitter change so the id's producer and consumer never disagree. Emits stay non-blocking throughout, so neither direction can break a gate.

---

### ISSUE-072: Verify sub-agent skill invocation in the feature matrix and grant it on the review path if supported

> ISSUE-066 review triage (2026-10-10; PR #122), reviewer-rated Medium but filed at P1 because it is the activation trigger for a dormant ~360-line module and the highest-leverage finding of this batch. **The kit's own agent `tools:` frontmatter is a cause of the SPEC-019 primary path being unreachable — the absence SPEC-066 measured was partly the kit's own configuration, not a runtime limitation.** Independently confirmed by team-lead: `skills/review/SKILL.md` DOES grant `SlashCommand` in `allowed-tools`; but when `/review` runs inside a Task sub-agent the **sub-agent's `tools:` frontmatter wins**, and neither `agents/reviewer.md` (`tools: Read, Glob, Grep, Edit, Bash, Write`) nor `agents/team-lead.md` (`tools: Read, Glob, Grep, Write, Edit, Bash, Task`) grants `SlashCommand` or `Skill` — **no kit agent does**. Meanwhile a general-purpose Task sub-agent with full tool access **does** receive a `Skill` tool listing both review skills; the ISSUE-066 reviewer observed exactly this from inside its own sub-task. `docs/cc_feature_matrix.md` has **no** verified sub-agent skill-invocation row (confirmed), so SPEC-066's activation trigger remains correctly gated on the ISSUE-014 "verify in the matrix first" rule — and SPEC-066's categorical conclusion ("no mechanism can make the primary path execute from the sub-task review context on today's runtime") is **confounded**: the grant was never present during the observation.

<!-- ### ISSUE-072 SHIP NOTE -->
> **Shipped 2026-10-11 (PR #135, squash `e9c93a4`). Review verdict: APPROVE after review fixes (review commits `a233cb5`, `5208ad7`), 0 Critical, 0 security findings, **4 High found and all 4 fixed in review**. AC-1 and AC-4 are MET; **AC-2 and AC-3 ship UNCHECKED on purpose** -- see (c) and (d). Durable carriers: **ISSUE-082** (AC-2's re-probe, `Manual: true`) and **GAP-072a..h** in `docs/test_plan.md`.**
>
> **(a) The kit ran its FIRST DELEGATED REVIEW, and that is this issue's real result.** The reviewer answered `/review` step 3.1 from its actual tool list and **had `Skill`** -- its listing naming bare `code-review` / `security-review`, with `SlashCommand` in neither its loaded nor its **deferred** list. `review_context.py decide` returned `{"invocation_tools":"present","dimensions":{"code":{"path":"delegated","reason":""},"security":{"path":"delegated","reason":""}}}` -- **both dimensions `delegated`, empty reason**, where every prior review in this sprint ran `degraded` / `context-unreachable`. Both runtime skills were genuinely invoked and the minimality axis was delegated per step 3.2. SPEC-066's categorical claim ("no mechanism can make the primary path execute from the sub-task review context on today's runtime") is therefore **REFUTED by a live run**, not merely by a tool listing -- and the correction in that spec was upgraded from "confounded" to refuted accordingly.
>
> **(b) The two-line grant would have been INERT without a third change.** `scripts/review_context.py` and step 3.1 both asked the model whether **`SlashCommand`** was in its tool list -- a token that does not exist in any probed sub-agent context on CC 2.1.224, not loaded and not deferred. The string `Skill` appeared nowhere in that module. So a `Skill` grant alone would have left `decide` answering `context-unreachable` forever while every file looked correct. Naming `Skill` at the call site is what AC-4 means by "every granted tool form has a real call site", and it is why (a) happened at all. `SlashCommand` was deliberately **kept** in `skills/review/SKILL.md`'s `allowed-tools` and step 3.1 still accepts it where a context has one: the main-session path was never probed, and removing it would have been an overclaim in the opposite direction.
>
> **(c) AC-2 is UNMET and that is recorded rather than papered over.** It requires the grant's effect "evidenced by a **live run** recorded in the PR … not by a unit fixture alone", meaning a **kit agent's** `tools:` grant materialising. Two measured obstacles make that impossible in the session that shipped this issue: the **agent registry is frozen at session start** (a mid-session project-level probe agent was rejected with `Agent type not found`), and the live kit agents are served from the **installed plugin cache at 0.5.0** while this repo is at **0.7.0**, so an edit to `agents/team-lead.md` does not reach a running session until the plugin is updated. The delegated run in (a) does **NOT** satisfy AC-2 and was never claimed to: that reviewer was a general-purpose sub-agent, not a `claude-dev-kit:*` agent served from the cache. No box carries a prose excuse and no fixture is dressed up as a live run; the testable half *is* pinned (`present` -> `delegated`, `absent` -> `degraded`/`context-unreachable`, mutation-paired) with a docstring stating it is **not** AC-2. Carrier: **ISSUE-082**.
>
> **(d) AC-3's premise is FALSE, so its branch does not apply.** It is conditioned on "the probe shows a sub-agent CANNOT invoke skills"; finding 1 and then the live run of (a) show the opposite. Its second clause nonetheless landed in **narrowed** form -- a guard pinning that no review-path agent carries a grant of the **refuted** token `SlashCommand`, scoped to `agents/*.md`. The `Skill` half of that clause was deliberately not landed, because it would forbid this issue's own grant. The third Tests box is left unchecked for the same reason: it is the refuted branch's test.
>
> **(e) Two of the four Highs were this sprint's own pattern recurring INSIDE the guard tests -- and that is the sharpest instance yet.** The PR's whole subject is "a grant must map to a real call site", and its hygiene guards failed **OPEN** on two legal grant spellings, each leaving **all 41 tests GREEN**: a YAML **flow-sequence** `tools: [Read, Glob, Grep, Write, Edit, Skill]` on a non-review-path agent was invisible to the no-symmetry-grant guard, and a **scoped** `SlashCommand(/code-review)` was invisible to the refuted-token guard because membership was tested on the whole entry rather than the bare name. Both measured, both fixed. **Root cause of the first names a new sub-pattern:** the new `_tool_grants` was **re-typed** from the suite's existing `_split_tools` oracle in `tests/test_registry_lock_contract.py` and dropped its `strip("[]")` and paren-depth clamp -- the hand-rolled-parser lesson and the fail-open lesson intersecting. Fixed by importing the oracle instead of copying it. This takes "a newly added defence fails OPEN" to **Frequency 4** (ISSUE-076's two defences, ISSUE-078's guard, these two); **ISSUE-081** is its mechanical carrier. Mutation: 3 of the reviewer's 8 mutants **SURVIVED** pre-fix; **11 of 11 KILLED** post-fix.
>
> **(f) The other two Highs, and a team-lead scope ratification.** `agents/reviewer.md` received `Skill` with **no call site** -- that agent never executes step 3.1, being invoked with a pre-decided `--dimension` -- and step 3.1 **pre-answered its own detection question** by telling the model which agents grant the tool, which would make a non-materialised grant report `present` and mis-tag the telemetry `inline-attempt-failed` instead of `context-unreachable`, destroying even the indistinguishable signal. Both fixed. **Team-lead ratified removing the `reviewer` grant**: this issue's Scope In *names* `agents/reviewer.md` as a grant target, but the same Scope In forbids symmetry grants ("added only where a real call site consumes it") and AC-4 requires a real call site -- an acceptance criterion and an explicit hygiene clause outrank an enumerative parenthetical. Confirmed empirically the same hour: the delegated run in (a) succeeded with `reviewer` **ungranted**, because the dispatching context's tools govern. **Only `agents/team-lead.md` carries `Skill`.**
>
> **(g) There is NO distinguishing signal if the grant fails to materialise, and none was built.** Traced through the real consumer: a granted-but-unprovisioned `Skill` makes the model report `absent`, and `decide` returns `degraded` / `context-unreachable` -- **byte-identical to the pre-grant state**. Worse, `review_context._emit_event` is a **silent no-op** when `KIT_RUN_ID` is unset (measured unset in this very session) or `.claude/runs` is missing, so on a default run there is no record at all; nothing anywhere compares what a definition GRANTS against what an agent OBSERVES. Per this issue's own discipline the gap was **recorded, not fixed** -- no unnamed mechanism was invented, and the diff invents none. Carrier **GAP-072b**, routed to ISSUE-082, whose AC-3 names that telemetry as the detection mechanism without recording that it cannot tell the two causes apart.
>
> **(h) Minimality: ~185 of +668 lines are removable (~28%), all recorded and none cut unilaterally.** The SPEC-066 appendix answers an AC-3 clause whose premise this PR itself declares false (~55 lines, GAP-072f); ~60 lines of `ROW_REQUIREMENTS` pin document **phrasing** on the very row ISSUE-082 is chartered to amend in place -- a record-accuracy test, i.e. an issue generator (GAP-072d); ~40 duplicate `test_review_context.py` coverage; ~25 are word-order lint. Two mutants are left alive **by design** (GAP-072e): the row's `Status` cell can be flipped to `**supported**`, and a Notes cell can be rewritten to mean the **opposite** while retaining every whitelisted token, because a content pin there is the same `[record]` class and ISSUE-082's own notes prescribe shape pins instead. One real Scope-Out breach existed and was removed in review: `agents/reviewer.md`'s prose paragraph. `SlashCommand` was removed nowhere, and no agent outside the review path received a grant.
>
> **(i) The ISSUE-014 sequence held, and the ISSUE-014 artifact itself nearly rotted.** Row 10 of `docs/cc_feature_matrix.md` landed with Status **`partial`** -- the runtime capability CONFIRMED, a kit agent's grant **MATERIALISING** still UNVERIFIED -- its `Verified` cell naming its own probe build (`2.1.224`, 2026-10-11) rather than the file's 2.1.185 global floor, which was left untouched; the `local` legend was generalised in review so it no longer contradicts the row. The row records the **negative** results in full: `SlashCommand` absent everywhere probed and not even deferred, `tools:` beating `allowed-tools`, `Glob`/`Grep` granted-and-unprovisioned, `disable-model-invocation` skills not re-enabled -- **including four observations about `Glob`/`Grep` that contradict each other**, two of them from the same agent type in the same session. The row states the epistemic conclusion that follows: *a sub-agent's narration of its own tool list is unreliable evidence; an observed tool-call outcome outranks a self-description.* Review also caught that the row's only evidence pointer targeted `docs/sprint_state.md`, which **rotates into `docs/sprint_state.archive-*.md` every sprint** -- so the citation would have dangled exactly when ISSUE-082 came to amend the row; the observations are now restated in full in the row itself.
>
> **(j) Ship-phase verification on main.** Suite **2405 passed** post-merge (2360 pre-merge on the same tree; +45 is this PR's own tests -- counts are not a reproducible floor, GAP-078c). Smoke checkpoint PASS (`unit` gate blocking, 24.5s; `load` skipped). The branch was confirmed to carry **no** registry-file commits before merging (an earlier `origin/main..HEAD` listing suggested otherwise and was a diff-direction artifact of main having advanced). `KIT_RUN_ID unset` fired again on the smoke gate -- carried **ISSUE-071**, observed live for a fourth ship, not re-filed. **ISSUE-082 needs amending before it is ever executed** (it is `Manual: true`, so there is time): `claude-dev-kit:reviewer` is now the **ungranted control** rather than a grant-present probe, its method must prefer an observed outcome over a self-reported tool list, it must distinguish the `skills:` field from `tools: Skill` (GAP-072a -- `tools: Skill` without `skills:` could provision a Skill tool with an **empty listing**: materialised but inert), and its Scope Out needs finding 3's main-session scope limit.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-066.md (existing, lands with PR #122 — this issue tests its activation trigger and records the result; no new spec: a verification plus a two-line grant is not a design)
- PRD-Ref: none (kit self-development; ISSUE-066 review triage; ISSUE-014 "verify in the feature matrix before relying" rule; review lesson "allowed-tools grants in skill frontmatter must map to actual call sites" — general form of this finding — native memory review-lessons.md)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-072-subagent-skill-grant
- GH-Issue: 134
- PR: https://github.com/pillip/claude-dev-kit/pull/135
- Depends-On: ISSUE-066

#### Goal
`docs/cc_feature_matrix.md` carries a locally-verified row for skill/slash-command invocation from Task sub-agent context, and the review path either carries the grant that activates SPEC-066's primary path or carries a recorded refutation that justifies the dormant landing.

#### Scope (In/Out)
- In:
  - Probe and record the matrix row per the ISSUE-014 rule: does a Task sub-agent expose a `Skill` / `SlashCommand` tool, and does the sub-agent's `tools:` frontmatter override the invoked skill's `allowed-tools`? The row states Status, a `local` verification note naming the probe and date, and the consumer issues.
  - If supported: add the grant on the review path only (`agents/reviewer.md`, `agents/team-lead.md`, plus their `.tmpl` sources if generated — regenerate via `python3 scripts/gen_skills.py` where applicable) and confirm `review_context.decide` returns `delegated` from inside a sub-task review, activating SPEC-066's primary path with zero further kit change (its stated activation property).
  - If not supported: record the refutation in the matrix row and append it to SPEC-066, so the dormant landing rests on a measurement rather than an unmeasured assumption.
  - Grant hygiene either way: the grant is added only where a real call site consumes it, and no symmetry grants ride along.
- Out:
  - Changing review dimensions, the synthesizer contract, or the degraded reviewer path (SPEC-019/066 scope stands).
  - Granting `Skill`/`SlashCommand` to any agent outside the review path.
  - The research delegation path (/brainstorm, /bizanalysis) — it follows whatever this measurement establishes, later.

#### Acceptance Criteria (DoD)
- [x] Given the probe has run, when `docs/cc_feature_matrix.md` is read, then it contains a row for "skill / slash-command invocation from Task sub-agent context" with a Status, a `local` verification note naming the probe and its date, and ISSUE-066/072 as consumers — the ISSUE-014 rule is satisfied before any grant lands.
- [ ] Given the probe shows a sub-agent CAN invoke skills, when the grant is added to the review-path agents and `/review` runs inside a Task sub-agent, then `review_context.decide` returns `delegated` and runtime findings reach `synthesize_review_notes.py` — evidenced by a live run recorded in the PR, not by a unit fixture alone.
- [ ] Given the probe shows a sub-agent CANNOT invoke skills, when the issue closes, then the refutation is recorded in the matrix row and appended to SPEC-066, no grant is added, and a guard test pins that no review-path agent carries an unusable `SlashCommand`/`Skill` grant.
- [x] Given a grant landed under branch 2, when the grant-hygiene test runs, then every granted tool form has a real call site on the review path and deleting that call site fails the test — the allowed-tools-maps-to-call-sites lesson, applied in the direction this finding exposes (a missing grant that silently disables a path, not an unused grant that widens one).

#### Implementation Notes
- Provenance (branch files not yet on main — cite by content): ISSUE-066 review Medium plus team-lead's independent confirmation of the three facts — `skills/review/SKILL.md` line 6 grants `SlashCommand`; `agents/reviewer.md` line 4 is `tools: Read, Glob, Grep, Edit, Bash, Write` and `agents/team-lead.md` line 4 is `tools: Read, Glob, Grep, Write, Edit, Bash, Task`; `docs/cc_feature_matrix.md` has no sub-agent skill-invocation row (the matrix stops at row 9).
- Sequence matters: the matrix row comes FIRST. Adding the grant before the row would be exactly the ISSUE-014 violation the kit's own rule exists to prevent, and the row is the deliverable that survives even if the grant turns out to be impossible.
- Plugin-shipped agents support `tools:`/`disallowedTools:`/`skills:` per matrix row 6 — check whether the `skills:` field, rather than a `SlashCommand` grant, is the supported mechanism; the probe should distinguish them, because they imply different grant text.
- This refutes a categorical SPEC claim, so the probe transcript (or a reproducible recipe) belongs in the PR: SPEC-066's conclusion is the thing being corrected, and a later reader needs the evidence, not the verdict.
- Review lesson (grants map to call sites): the general form covers both directions — an unused grant widens privilege, a missing grant silently disables a documented path and gets mis-attributed to the runtime. Note the second direction in the lesson when this closes.

#### Tests
- [x] Matrix-row presence/shape guard: the new row exists with a non-empty Status and a `local` verification note (the row is the ISSUE-014 artifact and must not be droppable silently).
- [x] Branch 2 (supported): `review_context.decide` returns `delegated` for a sub-task context fixture once the grant is present, and `capability-absent`/`context-unreachable` when it is not — mutation-paired on the grant's presence.
- [ ] Branch 3 (refuted): guard test asserting no review-path agent frontmatter carries a `SlashCommand`/`Skill` grant, with the matrix row and SPEC-066 appendix as the recorded justification.
- [x] Grant-hygiene pin: each granted tool form on the review path maps to a real call site; deleting the call site fails.

#### Rollback
`git revert` — the matrix row and SPEC-066 appendix are additive records, and the grant is two frontmatter tokens. Reverting the grant returns the review path to the degraded-always behaviour SPEC-066 lands with, which is the fallback either way; keep the matrix row even on a revert, since the measurement stays true independently of whether the kit chooses to use it.

---

### ISSUE-073: Validate the PR ref before the `gh` merge-state probe — an option-shaped Board `PR:` value forges a MERGED verdict

> GAP-068j (docs/test_plan.md, ISSUE-068 review 2026-10-10 / PR #121; **pre-existing from ISSUE-052, live on main today**, hence its own issue rather than a finding against PR #121). The Board `PR:` field value flows into `gh pr view` as a **bare positional** at `scripts/sprint_queue.py:228`, so a value like `PR: --repo attacker/evil` is consumed by `gh` as a **flag**, not a PR reference. A `MERGED` answer sourced from the attacker-chosen repo makes `classify_ship_ready` emit **FINALIZE** instead of SHIP, and `ship_merge_decision` return `skip` through the same poisoned ref — so an **unmerged PR is finalized as `shipped`** and the sprint records as done work that was never merged. Reviewer-reproduced with a logging fake `gh` on the **live rostered** `reviewed` path (`GH-INVOKED: pr view --repo attacker/evil --json state,mergedAt`); ISSUE-068's synthesized rows provably cannot reach it (zero invocations), which is why this is not a PR #121 finding. The injection is reachable from two sources: the Board field via `classify_ship_ready`, and the **model-chosen** `ship-merge-decision --pr` CLI argument the ship skill passes (`cmd_ship_merge_decision`, line 626). This is the same leading-dash class that review lesson "Relaxing a shared CLI/engine contract for a new caller class must be scoped to that class" names at point (3), and whose sibling instance ISSUE-057's SEC-3 already fixed.

<!-- ### ISSUE-073 SHIP NOTE -->
> **Shipped 2026-10-11 (PR #127). Review verdict: changes-applied-then-approved, 0 unresolved Critical. All 6 ACs are met and mutation-pinned — but the GOAL is only PARTIALLY met and that is recorded here rather than closed silently.** The Goal has two clauses. Its **mechanism clause** ("a Board- or CLI-supplied PR reference can never be re-interpreted as a `gh` flag") is **fully met**: a bounded `fullmatch` whitelist (`_PR_REF_RE`: `\d{1,9}`, `#\d{1,9}`, `https://github\.com/[\w.-]{1,64}/[\w.-]{1,64}/pull/\d{1,9}`) sits at the `_gh_pr_merge_state` chokepoint both callers share, ahead of the `runner(...)` call, with `--` separating flags from the ref (`["gh","pr","view","--json","state,mergedAt","--",ref]`; the separator is honoured by `gh version 2.76.2`, verified). Mutation-proven in both directions — **10 distinct mutants, all KILLED** across two reviewers, including a guard-RELOCATED-downstream-of-`runner()` mutant, so the guard is pinned by position and not merely by presence. Do not re-litigate this class.
>
> **Its harm clause ("an unmerged PR therefore can no longer be finalized as `shipped`") is NOT met, and the checkbox-level ACs cannot see that because none of them assert it.** The whitelist attests a ref's **shape**, not its **provenance**. A fully whitelist-conforming but wrong-target ref still forges a MERGED verdict — re-reproduced at ship time against the installed `gh version 2.76.2`: `gh pr view --json state,mergedAt,headRefName -- '#93'` returns `{"headRefName":"chore/release-0.6.0","mergedAt":"2026-09-01T17:37:21Z","state":"MERGED"}`, and `#93` is a local, owner-correct, conforming ref. It therefore passes this issue's guard, drives `classify_ship_ready` to **FINALIZE** and `ship_merge_decision` to **`skip`** for *any* reviewed issue, whose own PR is then never merged while the work records as `shipped` — verbatim the harm this Goal claims to close. Owner/repo pinning does **not** fix it (`#93` has the correct owner); the needed control is binding the probe to the issue's own identity, which `gh` supplies free in the same call. The gap also spans a second module this PR did not consider: `scripts/verify_checkpoint.py::verify_ship_merge` (:1593-1609) reads the same untrusted Board field via `_extract_pr_number` and asserts `state == "MERGED"`, so the **ship gate passes** on a wrong-target ref — this PR's "structurally immune" claim for that file is right for the option-shaped class (digits-only extraction) and wrong for this one.
>
> **That residual is a different defect class — wrong-target *reference* (provenance), not option-shaped *value* (shape) — and its durable carrier is ISSUE-077** (P1, `Depends-On: ISSUE-073`), with the evidence recorded as **GAP-073a** in `docs/test_plan.md`. Recorded the same way ISSUE-066's unmet AC-1 was recorded at its ship, and for the same reason: *a deferred finding is only real if it has a durable carrier, and the carrier must be visible from the registry entry, not only from a PR body.* This issue earns that lesson — the review found the follow-up the PR body claimed was "filed separately" **did not exist**, so without the filing the residual would have been squashed into commit history and lost.
>
> Shipping strictly reduces reachable harm: every refusal this change adds moves toward SHIP/`merge`, never toward FINALIZE/`skip`, so the fail-safe direction is uniform and blocking the merge would have left the live flag-class injection on main. Two threat-model corrections are recorded rather than left wrong: the `--repo` family does exit 1 as single tokens (safe), **but** a single-token non-`--repo` flag (`--comments`, `--jq=.state`) makes `gh` fall back to resolving the **current branch's** PR — which does forge a verdict from a worktree — so the blocked class is real and this fix is more valuable than the PR body originally credited. Four Lows remain unresolved and are folded into ISSUE-077 rather than re-filed: the two divergent acceptance contracts for one `PR:` field (`sprint_queue.py` refuses the live compound values that `verify_checkpoint.py`'s trailing-digits `re.search` accepts), `_PR_REF_RE`'s lack of intrinsic `\A(?:...)\Z` anchoring, its Unicode-aware `\d`/`[\w.-]` classes, and the unbounded echo of a rejected ref into `stderr` and the stdout `reason`. The two live compound `PR:` values were deliberately **REFUSED, not normalized** (AC-4's explicit decision) — do not quietly reverse it.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; GAP-068j from the ISSUE-068 / PR #121 review; review lesson "Relaxing a shared CLI/engine contract for a new caller class must be scoped to that class" point (3), leading-dash class — native memory review-lessons.md)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-073-pr-ref-validation
- GH-Issue: 124
- PR: https://github.com/pillip/claude-dev-kit/pull/127
- Depends-On: none

#### Goal
A Board- or CLI-supplied PR reference can never be re-interpreted as a `gh` flag: `_gh_pr_merge_state` refuses option-shaped and non-conforming refs **before** invoking `gh`, passes `--` ahead of the ref, and an unmerged PR therefore can no longer be finalized as `shipped`.

#### Scope (In/Out)
- In:
  - Validate the ref inside `_gh_pr_merge_state` — the **chokepoint both callers share** — before the `runner(...)` call: a `fullmatch` whitelist of the forms the field actually carries (`\d{1,9}`, `#\d{1,9}`, `https://github\.com/[\w.-]{1,64}/[\w.-]{1,64}/pull/\d{1,9}`), with bounded digit/segment runs rather than `\d+`. Anything option-shaped or non-conforming returns `None` (indeterminate) with a warning naming the rejected value **and the `PR:` field it came from**, and never raises — the existing never-raises contract from ISSUE-052 is preserved.
  - Pass `--` as an argument separator at the call site so a value can never be re-interpreted as a flag, which requires moving `--json state,mergedAt` **ahead** of the separator: `["gh", "pr", "view", "--json", "state,mergedAt", "--", ref]`.
  - **Sibling sweep of `scripts/sprint_queue.py`, recorded result: exactly ONE subprocess/`gh` call site exists in the file** (line 228; grep-verified across `"gh"`, `subprocess.`, `runner(`), so there are no sibling positional-ref invocations in this module to fix. What the sweep does find is two *entry points* feeding that one site — `classify_ship_ready` (Board `PR:`, line 286) and `cmd_ship_merge_decision` (`args.pr`, line 626) — both covered by guarding at the chokepoint rather than at the Board-parse site.
  - Update the argv fixture pin in `tests/test_sprint_queue.py` and add the injection / accept-form / mutation tests below.
- Out:
  - `scripts/verify_checkpoint.py`'s five `gh` call sites: they read the **same** Board `PR:` field but extract through `re.search(r"(\d+)\s*$", pr_field)` in `_extract_pr_number` (line 200), i.e. trailing digits only, so they are structurally immune. Verified, no change needed — recorded here so the absence is auditable.
  - ISSUE-069's watermark/dispatch scope and the remaining GAP-068c..GAP-068i Mediums.
  - Hardening `gh pr merge` in the ship skill, and any change to FINALIZE/SHIP semantics, the `--no-check-merged` flag, or the IRON LAW.
  - Broadening the whitelist to `gh`'s branch-name ref form — unattested in every live `PR:` value, so excluding it is a deliberate narrowing, not an oversight.

#### Acceptance Criteria (DoD)
- [x] Given a rostered `reviewed` issue whose Board `PR:` value is `--repo attacker/evil`, when `next-action` runs with a logging fake supplied as `runner`, then the fake records zero invocations, the probe degrades to indeterminate, the emitted action is `SHIP` rather than `FINALIZE`, and the warning text names both the rejected value and the `PR:` field it was read from.
- [x] Given the same option-shaped value passed through the model-chosen CLI path as `sprint_queue.py ship-merge-decision --pr '--repo attacker/evil'`, when the command runs, then the decision is `merge` with zero `gh` invocations, proving the guard sits at the `_gh_pr_merge_state` chokepoint and not only at the Board-parse site.
- [x] Given the three ref forms the probe must keep accepting (a bare `123` as its own tests use, a `#123` as the historical Board rows carry, and a full `https://github.com/<owner>/<repo>/pull/123` URL as every recent row carries), when `_gh_pr_merge_state` runs against a fake runner answering `MERGED`, then each still resolves to `merged` with the ref string reaching the argv unchanged, and `classify_ship_ready` still emits `FINALIZE` for each exactly as on main.
- [x] Given the two compound values the live Board already carries (`#108 https://github.com/pillip/claude-dev-kit/pull/108` and the same shape for PR 122), when the probe runs on them, then the outcome matches the handling explicitly recorded in the PR — refused-as-indeterminate, which reproduces today's observable result since `gh` cannot parse a two-token ref, unless the PR records a normalization decision instead — and the test asserts the branch that shipped by name.
- [x] Given the validation helper deleted or weakened to a pass-through, when the injection test re-runs, then it fails with the fake recording the `--repo attacker/evil` invocation, so the guard is proven load-bearing rather than merely present.
- [x] Given the argv the probe builds, when the argv pin asserts it, then the pinned list is `["gh", "pr", "view", "--json", "state,mergedAt", "--", "<ref>"]` with every flag ahead of the `--` separator and the ref last, and the fixture's old `PR-REF` placeholder is replaced by a ref the validator accepts.

#### Implementation Notes
- Provenance: `docs/test_plan.md` GAP-068j, whose named candidate is "validate the ref against `#?\d+|https://github\.com/[\w.-]+/[\w.-]+/pull/\d+` and insert `--` before it". This issue bounds that pattern's quantifiers and places it at the chokepoint.
- Files: `scripts/sprint_queue.py` (`_gh_pr_merge_state`, lines 209-233 — the guard plus the argv reorder; the callers `classify_ship_ready` 272-297 and `ship_merge_decision` 300-322 need no edit if the guard sits at the chokepoint), `tests/test_sprint_queue.py` (`TestGhPrMergeState`, the `_runner` argv-recording fixture at ~515, and `test_argv_is_fixed_and_shell_free` at 563-566).
- **Precedent to cite in the PR:** ISSUE-057's SEC-3 (`docs/review_notes/ISSUE-057.md:41-43`) fixed the sibling instance of this exact class — the `-` sentinel reaching `_find_worktree_path`, whose compiled `\-(?:-|/|$)` could match an unrelated worktree — by **rejecting the option-shaped value before any downstream consumer ran**, not by sanitizing inside it. Same shape, same remedy.
- The existing argv pin passes the placeholder `"PR-REF"`, which a strict whitelist rejects. Update the fixture to a legitimate ref; do **not** loosen the validator to keep the old placeholder green — that is precisely how review lesson 8's fail-open direction gets reintroduced.
- Tests that inject `merge_state_fn=` replace the probe and so bypass the guard by design (see `TestShipMergeDecision`, which passes `"pull/1"`). Drive the injection and mutation tests through `runner=` instead, so they traverse the production code path (mock-at-the-delegation-seam lesson); leave the `merge_state_fn` doubles alone.
- Census first (review lesson 8 sub-class): every non-empty `PR:` value in the live file is one of three shapes — bare `#N` (the historical rows), a full `https://github.com/.../pull/N` URL (every recent row), and two compound `#N <url>` values (ISSUE-062/PR #108, ISSUE-066/PR #122). No bare-number-without-`#` value is live today, though `_gh_pr_merge_state`'s own tests use one, so it stays in the whitelist.
- Fail-safe direction is already attested: a refusal yields `None` -> `classify_ship_ready` keeps the issue on `still_ship` -> `ship_merge_decision` returns `merge` -> the real `gh pr merge` surfaces the truth. That is the same observable mode the existing `--no-check-merged` flag produces, so the refusal path is not a novel behaviour. Normalizing a compound value instead would move it toward FINALIZE (the unsafe direction) and therefore needs explicit justification in the PR if chosen.
- `--` must come **after** the flags: `gh`'s cobra parser treats everything following `--` as positional. Verify against the installed `gh` (`gh pr view --json state,mergedAt -- 121`) and record the version in the PR; if the installed `gh` does not honour the separator, the validation remains the load-bearing control and the separator's status is recorded rather than assumed.
- Bound the digit runs (`\d{1,9}`, not `\d+`) and the URL's owner/repo segments — same family as ISSUE-068's `_ROSTER_ID_RE` fix and the widened-window quantifier lesson, since the pattern runs over text the kit does not author.
- Run the AC-5 mutation matrix with `PYTHONDONTWRITEBYTECODE=1` and validate the harness with one known-killing mutant before trusting any SURVIVED verdict (bytecode-cache lesson) — that AC is a mutation verdict, so the harness is part of the evidence.

#### Tests
- [x] Injection pin (Board path): `PR: --repo attacker/evil` on a rostered `reviewed` issue -> zero recorded `gh` invocations, action `SHIP` not `FINALIZE`, warning naming the `PR:` field.
- [x] Injection pin (CLI path): `ship-merge-decision --pr '--repo attacker/evil'` -> `merge`, zero invocations.
- [x] Accept-form matrix: bare `123`, `#123`, full URL -> `merged` under a `MERGED` fake with the ref unchanged in argv, plus `classify_ship_ready` -> `FINALIZE` for each.
- [x] Compound-value pin for the two live Board values, asserting the recorded branch by name.
- [x] Mutation pair: guard removed -> the injection test fails with the invocation recorded; guard present -> the accept-form matrix stays green.
- [x] Argv pin: `["gh", "pr", "view", "--json", "state,mergedAt", "--", "121"]` — flags before `--`, ref last.
- [x] Degradation unchanged: empty ref, non-zero exit, `OSError`, `TimeoutExpired`, unparseable JSON, and valid-but-non-object JSON all still return `None` without raising, so the new early return does not regress the ISSUE-052 contract.

#### Rollback
`git revert` — the change is one validation helper plus an argv reorder inside `_gh_pr_merge_state`, with no schema, output-key, or phase-semantics surface. Note that a revert **restores a live argument injection**, so it must be paired with disabling the probe (`next-action --no-check-merged`, which forces phase-only SHIP) until the guard is re-landed; reverting the argv pin alone is not sufficient.

---

### ISSUE-074: Reconcile the registry-lock contract so the actor instructed to take the `issues.md` lock can actually invoke it

> Sprint iter-1 review triage (2026-10-10). The kit's registry-lock contract is **unsatisfiable by any actor as written**, attested at four sites: `agents/team-lead.md:165` ("All issues.md modifications go through planner + flock_edit.sh. Team-lead NEVER edits issues.md directly", reinforced at :18 "Delegate all issues.md changes to planner agent" and :252 "Edit issues.md directly — always delegate to planner agent"); `agents/planner.md:126-127`, the planner's own Append Mode, which says to append to `issues.md` via `flock_edit.sh` and update `STATUS.md` via `flock_edit.sh`; and `agents/planner.md:4`, `tools: Read, Glob, Grep, Write, Edit` — **no Bash**. Team-lead is forbidden to write the registry; planner is instructed to take the lock but cannot invoke it. The contract therefore resolves one of two ways: as a **silently unlocked write** (planner uses `Edit`, the lock is never taken, the write **succeeds**, and nothing errors anywhere — the dangerous resolution), or as a Bash-capable caller running the wrapper over planner-prepared content (done manually five times during this triage — safe but undocumented). **This is a product defect, not doc drift:** concurrent `issues.md` writes can clobber each other and lose registry data, in exactly the parallel-sprint scenario the kit is built for. Not theoretical — during this review phase two concurrent review sub-tasks appended to `docs/test_plan.md` and one observed the file had grown underneath it mid-run, so the flock demonstrably earns its keep on the path that *does* take it. Note the asymmetry: `scripts/preambles.py:85-93` injects the `registry_edit.sh` pattern into **skill** preambles, which run where Bash exists, so the instruction is satisfiable there. The gap is specific to the **agent** layer — which is also the layer the team-lead contract routes every `issues.md` write through. Mirror of review lesson 9 and of its sibling ISSUE-072: ISSUE-072 is the *missing grant silently disables a documented path* direction; this is the *missing grant silently removes a safety guarantee while the operation still succeeds* direction, which is strictly harder to notice because there is no failure to attribute.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; sprint iter-1 review triage 2026-10-10; review lesson "allowed-tools grants in skill frontmatter must map to actual call sites" — native memory review-lessons.md — in its inverse direction; sibling ISSUE-072)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-074-registry-lock-contract
- GH-Issue: https://github.com/pillip/claude-dev-kit/issues/130
- PR: https://github.com/pillip/claude-dev-kit/pull/132
- Depends-On: none

#### Goal
Whichever actor the contract instructs to write `issues.md` under the lock can actually invoke the lock, and no agent is instructed to write `issues.md` with a toolset that can only produce an unlocked write.

#### Scope (In/Out)
- In:
  - **Pick fix 2 and record why.** Change both contracts so the planner *prepares* the registry edit and the invoking skill / team-lead commits it under the lock, keeping the planner Bash-free. Concretely: `agents/planner.md:126-127` instructs the planner to emit the prepared Board line + detail block (or an apply script) as its output rather than to invoke `flock_edit.sh`; `agents/team-lead.md:165` (and :18, :252) states that team-lead never *authors* `issues.md` content — planner does — but **does** commit planner-prepared content via `bash scripts/registry_edit.sh issues.md -- ...`, which its `tools:` line already permits (`Bash` is granted at `agents/team-lead.md:4`).
  - **Why not fix 1** (grant the planner `Bash(bash scripts/flock_edit.sh:*)` + `Bash(bash scripts/registry_edit.sh:*)` and nothing else): both wrappers execute an arbitrary command supplied after `--` — `flock_edit.sh` runs `"$@"` at lines 29 and 83, `registry_edit.sh` ends in `exec bash "$KIT_ROOT/scripts/flock_edit.sh" "$ROOT/$FILE" "$@"` at line 30, and the documented call form is literally `-- bash -c '<update command>'`. A prefix-scoped grant on these wrappers is therefore **arbitrary code execution wearing a narrow-looking prefix**: it satisfies the letter of the grants-map-to-call-sites lesson while voiding its intent, and it hands a planning agent full shell. Fix 1 becomes defensible only alongside a new non-exec'ing, content-only wrapper (e.g. one that takes a prepared-content file and appends it under the lock, with no command argument) — that is a design, not a 0.5d contract reconciliation, so it is recorded here as the follow-up path if fix 2's handoff proves awkward.
  - A guard test that reads agent frontmatter and contract text together, so the two can never drift apart again silently.
  - **Reconcile the `STATUS.md` half of `agents/planner.md:126-127`:** `STATUS.md` **does not exist in this repo** and per the current sprint contract must not be created, so that instruction is stale on its own terms, independent of the Bash gap. Remove it, or scope it explicitly to projects that already carry a `STATUS.md`.
- Out:
  - Changing `flock_edit.sh` / `registry_edit.sh` behaviour, the locking algorithm, or the stale-lock threshold.
  - Building the content-only wrapper that fix 1 would require.
  - The `STATUS.md` references outside the planner's instruction — `agents/team-lead.md:119` ("Update STATUS.md: Reflect progress (via flock_edit.sh)") and `:211`, plus the usage examples at `scripts/preambles.py:87` and `scripts/registry_edit.sh:10`. Audited and recorded here so the absence is auditable; :119 is the one closest to being in scope and may be folded in if the same edit touches it, but the file-existence question is a separate decision from the actor-capability one.
  - `CHANGELOG.md` and any other registry file's write path.

#### Acceptance Criteria (DoD)
- [ ] Given the reconciled contracts, when each agent file that instructs a write to `issues.md` is read together with its own `tools:` frontmatter, then the actor named as taking the lock has a toolset that can invoke `scripts/registry_edit.sh` or `scripts/flock_edit.sh`, and the guard test derives both halves by parsing the files rather than from a hand-maintained constant.
- [ ] Given the full set of kit agents, when the guard test scans for any instruction to modify `issues.md`, then no agent is instructed to write it while holding only `Write`/`Edit`, so no silently-unlocked write path is instructed anywhere in the agent layer.
- [ ] Given the fix reverted to its pre-fix text, that is `agents/planner.md` carrying both the "append via `flock_edit.sh`" instruction and `tools: Read, Glob, Grep, Write, Edit`, when the guard test re-runs, then it fails and names `agents/planner.md` plus the missing invocation capability, proving the test is load-bearing rather than merely present.
- [ ] Given fix 2 as the recorded choice, when `agents/planner.md` frontmatter is read, then its `tools:` line contains no `Bash` entry in any form, so the reconciliation adds zero privilege to the planner.
- [ ] Given a future decision to adopt fix 1 instead, when the planner's grants are read, then every granted form is prefix-scoped to a specific wrapper with no blanket `Bash`, each maps to a real call site in the planner's own Append Mode steps, and the arbitrary-command objection recorded in Scope is answered in the PR.
- [ ] Given `agents/planner.md`'s reconciled Append Mode and the fact that no `STATUS.md` exists in this repo, when the text is read, then the `STATUS.md` step is removed or explicitly scoped to projects that already carry one, and a test asserts that no kit agent instructs creating `STATUS.md` in this repo.

#### Implementation Notes
- Files: `agents/planner.md` (frontmatter line 4; Append Mode steps 5-6 at lines 126-127), `agents/team-lead.md` (lines 18, 165, 252, and 119 if the `STATUS.md` reconciliation is folded in), plus their `.tmpl` sources if these agents are generated — check and regenerate via `python3 scripts/gen_skills.py` rather than hand-editing a generated artifact, and verify the `.tmpl`/output pair does not re-diverge.
- The guard test is the deliverable that survives either fix choice. Shape it as: for each `agents/*.md`, parse `tools:` from frontmatter; if the body instructs an `issues.md` modification, assert the instructed actor's capability. Keep the instruction-detection an **occurrence whitelist** (the specific sentences, cited by file and content) rather than a phrasing blacklist — the absence-guard lesson from ISSUE-040: a blacklist passes hollowly the moment someone rewords the sentence.
- Mutation-test the guard per AC-3 with `PYTHONDONTWRITEBYTECODE=1`, and validate the harness with one known-killing mutant before trusting any SURVIVED verdict (bytecode-cache lesson). AC-3 is a mutation verdict, so the harness is part of the evidence.
- Cite ISSUE-072 as the sibling in the PR and note both directions when the review lesson is next updated: an unused grant widens privilege; a missing grant either silently disables a documented path (ISSUE-072) or silently removes a safety guarantee while the operation still succeeds (this issue). The second is the worse failure mode precisely because the write returns success.
- The handoff is the real design question in fix 2: planner output is text in a transcript, and the committing actor has to get it into the file byte-exactly. What worked manually five times today was planner-authored idempotent apply scripts, each guarded to no-op if its `### ISSUE-NNN:` anchor was already present, run by a Bash-capable caller under `registry_edit.sh`. Document that as the prescribed handoff shape, including the idempotence guard, since an apply script re-run without a guard is itself a duplicate-registry-entry bug.
- Do not "fix" this by relaxing the team-lead prohibition into a direct `Edit` — that is the silently-unlocked resolution promoted to policy, and it is the specific outcome this issue exists to close off.

#### Tests
- [ ] Capability pin: for every agent instructed to write `issues.md`, the instructed lock-taker's parsed `tools:` can invoke `registry_edit.sh`/`flock_edit.sh`.
- [ ] No-unlocked-write-instructed pin: no agent is instructed to modify `issues.md` with only `Write`/`Edit` available.
- [ ] Mutation pair: pre-fix planner text plus Bash-free `tools:` fails the guard naming `agents/planner.md`; post-fix text passes.
- [ ] Planner-privilege pin (fix 2): `agents/planner.md` `tools:` contains no `Bash` entry.
- [ ] `STATUS.md` staleness pin: no kit agent instructs creating `STATUS.md`, and the planner's Append Mode no longer references it unconditionally.
- [ ] Template-parity check: if `agents/*.tmpl` sources exist for planner/team-lead, the generated output matches after `gen_skills.py`.

#### Rollback
`git revert` — the change is contract text in two agent files plus one guard test, with no script, schema, or runtime surface. A revert restores the unsatisfiable contract and therefore re-opens the silently-unlocked write, so pair it with the interim rule that every `issues.md` write goes through a Bash-capable caller running `registry_edit.sh` over planner-prepared content (the practice this triage already followed) until the reconciliation re-lands.

---

### ISSUE-075: Migrate review_context.py's private telemetry appender onto the shared kit_telemetry emit seam

> ISSUE-066 ship-time deferral, recorded 2026-10-11. ISSUE-067 (PR #123, merged) shipped `scripts/kit_telemetry.py::emit_event` as the kit's **single shared telemetry emit seam**, carrying the ISSUE-058 writer hardening in one place. ISSUE-066 (PR #122) landed `scripts/review_context.py`, which carries its **own** private hardened appender `_emit_event` plus five module constants (`RUN_ID_ENV`, `_RUN_ID_RE`, `_MAX_EVENT_BYTES`, `_MAX_DETAIL_CHARS`, `_SCRIPT_NAME`) — and SPEC-066 had pre-committed to adopting ISSUE-067's helper at ISSUE-066's ship-time rebase. **At ISSUE-066's ship the migration was deliberately DEFERRED, not forgotten**, for three reasons: (1) `emit_event`'s documented "NEVER raises" contract is currently **FALSE** — reproduced by closing stdout (`ValueError: I/O operation on closed file`) — whereas `review_context._emit_event`'s blanket `except Exception: return` makes the guarantee hold today, so adopting now would trade a working promise for a known-broken one *inside the review gate*; (2) ISSUE-070 is already rewriting `emit_event`'s containment check and its raise contract, so migrating first would mean migrating twice; (3) ISSUE-067 deliberately replaced silent-skip semantics with announce-and-write-to-`unattributed.jsonl` semantics, so **two existing tests pin the opposite contract** and must be rewritten in the same commit as the migration — `tests/test_review_context.py::test_unset_run_id_is_silent_noop_exit_0` and `::test_invalid_run_id_refused` (the latter asserts the runs dir is empty) — and doing that inside a merge-conflict resolution would have been an unreviewed test rewrite. Hence this issue. This is **duplication debt, NOT a hardening regression**: the ISSUE-066 review gave a per-control equivalence verdict and found **two controls stronger** than the baseline (all-string-value truncation rather than `payload["detail"]`-only, and type coercion inside the `try` so it never raises).

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-066 ship-time deferral, pre-committed in SPEC-066 and recorded in its Open Questions; consumes the ISSUE-067 shared emit seam; review lesson "an instrument's documented contract must be true or narrowed to what holds, and a shared seam's consumers must not rest on an untested promise" — native memory review-lessons.md)
- Priority: P2
- Estimate: 0.5d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-066, ISSUE-067

#### Goal
`scripts/review_context.py` emits telemetry exclusively through `kit_telemetry.emit_event`, its private appender and the five now-unused constants are deleted, the two tests that pinned the pre-ISSUE-067 silent-skip contract assert the announce-and-fallback contract instead, and the three in-repo provenance notes that point at this issue by name are closed out.

#### Scope (In/Out)
- In:
  - **Delete** `_emit_event` and the now-unused module constants (`RUN_ID_ENV`, `_RUN_ID_RE`, `_MAX_EVENT_BYTES`, `_MAX_DETAIL_CHARS`, `_SCRIPT_NAME`) rather than leaving a fourth hardened copy of the appender in the repo; every emit routes through the shared seam.
  - Map the call sites onto the shared API exactly: `emit_event(event_type, payload=None, *, script_name, project_path=None, issue_id=None) -> bool`. `script_name` is required keyword-only; `review_context`'s `--issue` maps to the **TOP-LEVEL** `issue_id=` parameter, NOT into `payload`; `reason` stays **INSIDE** `payload`; `project_path` is passed explicitly (it defaults to `Path.cwd()` and review runs from a worktree); a `False` return is a **skip, not an error**.
  - Preserve review_context's stronger all-string-value truncation **at the call site** — the shared emitter truncates only `payload["detail"]`, so this control must move with the migration rather than be dropped on the way.
  - Rewrite the two tests that pin the superseded contract in the same commit as the migration: `tests/test_review_context.py::test_unset_run_id_is_silent_noop_exit_0` and `::test_invalid_run_id_refused`, so both assert announce-and-write-to-`unattributed.jsonl` instead of silence / an empty runs dir.
  - Update `docs/telemetry_schema.md`: the **Emit-site inventory** row for `scripts/review_context.py` (currently reads "NOT YET migrated — ISSUE-075") and the `### ISSUE-019` blockquote.
  - Tick the now-resolved Open Question in `docs/specs/SPEC-066.md`.
- Out:
  - Changing the event schema, or the `capability-absent` / `context-unreachable` / `inline-attempt-failed` reason vocabulary.
  - Any change to the decide-once decision contract.
  - Fixing `emit_event`'s own containment / FIFO / no-raise defects — that is **ISSUE-070**. This issue *consumes* the fixed contract, it does not produce it.

#### Acceptance Criteria (DoD)
- [ ] Given the migration has landed, when `scripts/review_context.py` is searched for its own appender, then `_emit_event` and all five module constants (`RUN_ID_ENV`, `_RUN_ID_RE`, `_MAX_EVENT_BYTES`, `_MAX_DETAIL_CHARS`, `_SCRIPT_NAME`) are absent and every emit call goes through `kit_telemetry.emit_event`, so no fourth hardened copy of the appender remains in the repo.
- [ ] Given a review-context run invoked with `--issue ISSUE-NNN` from a worktree, when the migrated emit runs, then the appended event line carries `issue_id` as a **top-level** field (never inside `payload`), keeps `reason` **inside** `payload`, and is written under the explicitly passed `project_path` rather than under `Path.cwd()`.
- [ ] Given `KIT_RUN_ID` is unset, when the migrated review_context emits, then the event is written under the `unattributed` run id with the `run_id_fallback` field plus one `[kit-telemetry]` stdout announcement and the process still exits 0, and `tests/test_review_context.py::test_unset_run_id_is_silent_noop_exit_0` has been rewritten to assert that announce-and-fallback contract instead of a silent no-op.
- [ ] Given `KIT_RUN_ID` is set to an invalid value, when the migrated review_context emits, then the event lands under the `unattributed` run id with the named fallback reason announced, and `::test_invalid_run_id_refused` has been rewritten so it no longer asserts that the runs directory is empty.
- [ ] Given a payload whose over-long strings sit in keys other than `detail`, when the migrated emit runs, then every string value is truncated at the call site before `emit_event` is reached and the serialized line stays under the 4 KB append cap, so the stronger-than-baseline all-string truncation credited by the ISSUE-066 review survives the migration.
- [ ] Given `emit_event` returns `False` for a skipped emit, when review_context observes that return value, then the decide-once decision result and the process exit code are unchanged, because a `False` return is a skip rather than an error.
- [ ] Given the migration has landed, when `docs/telemetry_schema.md` and `docs/specs/SPEC-066.md` are read, then the Emit-site inventory row for `scripts/review_context.py` no longer reads "NOT YET migrated — ISSUE-075", the `### ISSUE-019` blockquote reflects the shared seam, and SPEC-066's Open Question about adopting ISSUE-067's helper is ticked as resolved.

#### Implementation Notes
- **Ordering constraint, stated plainly: land ISSUE-070 first.** Adopting the shared seam before ISSUE-070 fixes `emit_event`'s raise contract would move the review gate from a guarantee that holds (review_context's blanket `except Exception: return`) onto a docstring that is known false, and would also mean migrating twice once ISSUE-070 rewrites the containment check. This issue rests on a *tested* promise, not on an advertised one.
- Three in-repo provenance sites already point here by name and are the checklist for "done": `scripts/review_context.py`'s module docstring "Migration status" paragraph, `docs/telemetry_schema.md`'s **Emit-site inventory** row for `scripts/review_context.py`, and `docs/specs/SPEC-066.md`'s **Open Questions**. (Branch files not yet on main at filing time — cite by content and re-locate after PR #122 merges.)
- Shared-seam API, for the diff: `emit_event(event_type, payload=None, *, script_name, project_path=None, issue_id=None) -> bool` in `scripts/kit_telemetry.py`. `issue_id` becomes a top-level event field; `script_name` becomes `skill_or_script`; `project_path` defaults to `Path.cwd()`, which is wrong for a worktree review run, so pass it. `scripts/synthesize_gate_results.py`'s thin `_emit_telemetry` delegation is the precedent shape for the call-site wrapper.
- Review lesson (native memory): an instrument's documented contract must be **true or narrowed to what holds**, and a shared seam's consumers must not rest on an untested promise. The whole reason this is a separate issue rather than a rebase chore is that the promise was not yet true at adoption time — record that reasoning in the PR so the deferral does not read as oversight later.
- The ISSUE-066 review's per-control equivalence verdict is the baseline to migrate against, not the shared emitter's current behaviour alone: two of review_context's controls were *stronger*, and a migration that silently levels them down is a regression wearing a dedupe hat.
- Mutation-test with `PYTHONDONTWRITEBYTECODE=1` and validate the harness with one known-killing mutant before trusting any SURVIVED verdict (bytecode-cache lesson).

#### Tests
- [ ] Control-survival mutation check: after the migration, each of the five ISSUE-058 writer controls (run-id whitelist, `O_NOFOLLOW` open, realpath directory containment, 4 KB cap with truncation, never-raise containment) still fails at least one test when individually broken — the controls move to the shared seam, so their pins must move with them and not evaporate.
- [ ] All-string truncation pin: an over-long string in a non-`detail` payload key is truncated and the line stays under the 4 KB cap; removing the call-site truncation fails this test.
- [ ] Top-level `issue_id` pin: `--issue` produces a top-level `issue_id` field and no `payload["issue_id"]`; `reason` stays inside `payload`.
- [ ] Rewritten contract tests: unset and invalid `KIT_RUN_ID` both write under `unattributed` with the announcement and exit 0 (replacing the silent-noop / empty-runs-dir assertions).
- [ ] Clean-path pin: a normal rostered review emit is schema-identical to the pre-migration event body, and `project_path` is the kit worktree rather than `Path.cwd()`.
- [ ] Absence pin: `_emit_event` and the five removed constants are gone from `scripts/review_context.py`, asserted as an occurrence check on the removed names rather than a phrasing blacklist.

#### Rollback
`git revert` — restores `scripts/review_context.py`'s private appender. The emit contract and the event schema are unchanged either way, so no consumer breaks on a revert; the only cost is the duplicated hardened appender coming back, which is the state this issue was filed against.

---

### ISSUE-076: Scope parse_sprint_table to the Issue Progress table only — h3 subsection tables are parsed as roster rows

> Observed live 2026-10-11 by the sprint orchestrator closing the ISSUE-066..068 sprint. `python3 scripts/sprint_queue.py validate --action SHIP --targets ISSUE-066,ISSUE-067,ISSUE-068` returned `{"valid": false, "stuck": ["ISSUE-066","ISSUE-067","ISSUE-068"], "errors": ["ISSUE-066: Phase is '0 (6 medium, 8 low)', expected 'shipped'", "ISSUE-067: Phase is '2', expected 'shipped'", "ISSUE-068: Phase is '2', expected 'shipped'"]}` while the actual Issue Progress rows all read `done | 1 | - | shipped`.
>
> Cause: `parse_sprint_table` (scripts/sprint_queue.py:95) scopes its capture with `r"## Issue Progress\s*\n(.*?)(?=\n## |\Z)"`, which terminates only on an h2 heading. The team-lead's `### Review outcomes` table is an h3 subsection, so its rows fall inside the capture and are parsed as roster rows — and because that table has 6 columns, `cells[4]` resolves to the "High unresolved" cell instead of "Phase". Any h3 table a phase executor adds under Issue Progress poisons the roster the same way.
>
> This is a false negative on a validation gate, so it fails safe rather than silently passing — but a sprint loop acting on it would re-run completed phases, and `augment_roster_from_board` (ISSUE-068) consumes the same parse, so phantom rows can also skew the ID watermark.

<!-- ### ISSUE-076 SHIP NOTE -->
> **Shipped 2026-10-11 (PR #128). Review verdict: changes-applied-then-approved (review commits `dfd4821`, `1dc575c`), 0 unresolved Critical. All 4 ACs are met and test-backed by name — but three High fixes landed BEYOND this issue's stated Scope, and one AC carries a verified residual. Both are recorded here rather than closed silently.**
>
> **What shipped beyond Scope, and why.** The Scope asked for one thing: terminate the capture at the Issue Progress table's own end and reject off-shape rows. That alone made the parser fail **OPEN** — the exact inverse of the over-broad-capture bug it fixes, and strictly worse than it. A whitespace-only line (invisible in an editor), a prose note, an HTML comment, a bullet, or a `Last Error` cell carrying an unescaped `|` silently **truncated or dropped** roster rows; `augment_roster_from_board` then re-materialized each dropped row as a fresh backlog candidate with `attempts` reset to `0` (`scripts/sprint_queue.py:443`), so a completed issue was re-dispatched for a full implement->review->ship and the >=3-attempt escalation could never fire. It also emptied `in_flight`, defeating ISSUE-068's anti-starvation deferral. The module's pre-existing integrity guard fails closed only at **zero** rows, so a *partial* capture was structurally invisible to it. Measured, identical input, engine swapped: main `{"action":"SHIP","targets":["ISSUE-200"]}` exit 0 -> pre-fix branch `{"action":"PIPELINE","targets":["ISSUE-200"]}` exit 0 with empty stderr; the security dimension independently reproduced main `STUCK ISSUE-067` exit 1 -> branch `PIPELINE ISSUE-067` exit 0 on an issue the roster says is `implementing`.
> Two defences were therefore added in review, and neither is in the written Scope: (1) `_scan_issue_progress()` plus the new public **`unparsed_roster_rows()`**, reporting both off-shape rows inside the table and roster-shaped rows truncated away — with **`cmd_next_action` now REFUSING to dispatch (exit 2)** and `cmd_validate` warning on stderr while leaving its JSON verdict contract unchanged; (2) **`_unfenced()` + `_FENCE_RE`**, blanking fenced lines so a fenced `## Issue Progress` example cannot win the section. Of that second one, the shape where a fence precedes the real section was **pre-existing** on main (both engines parsed the phantom), while the fenced-example-under-the-real-heading shape was a **regression this PR introduced** (main `SHIP ISSUE-100` -> pre-fix branch `PIPELINE ISSUE-999` exit 0). Verified at ship: zero false-positive refusals across all 6 real `docs/sprint_state*.md`, the template, and the frozen fixture; 5 of 7 real files parse byte-identically to main and the only divergence is the intended one (the retro archive drops 6 rows -> 3, removing exactly the three phantom `### Review outcomes` rows whose `phase` cells read `'0 (6 medium, 8 low)'`, `'2'`, `'2'` — verbatim the strings from this issue's bug report). Mutation-pinned in 6 directions across the two defences, which pin each other independently.
>
> **AC-4's verified residual.** AC-4 is met *as scoped* ("given the existing sprint_queue fixtures … no roster row that parses today stops parsing") — all legacy pins are green and the 7-file real-doc sweep loses zero rows. But a shape outside those fixtures does lose a legitimate row: an h3 heading sitting **between** `## Issue Progress` and the real roster table makes the capture conclude the section has no table at all, zeroing the roster. Re-measured at ship: main parses 1 row and emits `SHIP ISSUE-100` exit 0; this engine parses 0 and **exits 2**. It therefore fails **loud**, via the pre-existing zero-row diagnostic rather than via `unparsed_roster_rows()` (which returns `[]` for this shape — confirmed at ship, so the loudness comes from the zero-row guard, not the new refusal). No real doc or template has the shape (all 7 checked at ship). The correct fix derives the terminator from the matched heading's **own level** (a sibling-or-higher heading ends the section; a deeper one does not) instead of from "any heading" — which reverses an explicitly spec'd and tested Scope bullet, making it a planner decision rather than a unilateral review edit. Deliberately test-locked by `test_heading_before_any_table_yields_no_rows` meanwhile.
>
> **Mediums/Lows deliberately recorded as notes, NOT filed as issues — these are decisions, not oversights.** Full evidence in `docs/review_notes/ISSUE-076.md`. The governing lesson from this sprint is that *a deferred finding is only real if it has a durable carrier, and the carrier must be visible from the registry entry, not only from a PR body* — so they are enumerated here: (a) the exact-5 guard can **lower** the ID watermark, admitting a deliberately-excluded Board issue; the dispatch path is CLOSED by the new refusal but the lowered direction has **no test**, against lesson 4's both-directions rule. (b) `validate`'s per-target message still says "no row in sprint_state Issue Progress table" for a row that is **present but off-shape**, steering the operator to append a second row for the same ID — which is the live 2026-10-11 incident's exact last-write-wins mechanism, i.e. the diagnostic instructs the operator to reproduce the defect; only partially addressed by the new stderr warning. (c) the AC-4 h3-above-table residual above. (d) `cmd_next_action`'s parse-failure diagnostic still scans the **whole document** for pipe rows — the same unscoped-scan class as the bug being fixed — so an empty roster plus any subsection table yields exit 2; behaviour here changed only in the direction of converting main's silent dispatch off a phantom roster into a loud halt, and it has **no test pinning it at all**. (e) the real-docs parametrization asserts over **untracked** files, so its collected count is environment-dependent (2 cases in a clean worktree vs 6 in main's working dir) and an annotated roster cell such as `| ISSUE-069 (carried over) |` would break the suite on an unrelated branch; remediation is to restrict the corpus to `git ls-files docs/sprint_state*.md` or freeze it under `tests/fixtures/sprint_state/`. **This is why this issue's suite total is not a fixed number and must not be asserted as one** — ship smoke asserts `0 failed`, not a total. (f) pre-existing, and load-bearing for the live incident: **duplicate roster IDs are last-row-wins and unvalidated** (`validate_transitions`' `phase_by_issue`, `scripts/sprint_queue.py:610-614`) — a duplicate *inside* the roster table still yields `{"valid": true}` while the real row says `backlog`; upstream prescribed a hard read error, which changes `validate`'s verdict contract and so needs its own both-direction pins. (g) pre-existing: `cells[0]` has **no shape validation**, so a cell like `ISSUE-066 ; rm -rf / #` flows into `targets`, which `skills/sprint/SKILL.md:217` interpolates into a shell command **unquoted**; `augment_roster_from_board` already guards with `_ROSTER_ID_RE.fullmatch`, so the engine has the control and simply does not apply it on the parse path — preferred mitigation is quoting at the call site. (h) pre-existing: **`agents/team-lead.md:192-196` teaches the roster as a 4-column table** (`| Issue | Phase | Attempts | Last Error |`) that this 5-column reader discards entirely, so every row an executor writes from its own prompt is lost — a latent total roster loss, raised from the code reviewer's Low to Medium on that ground.
>
> Of those, the ship judges **(f), (g), (h) and (e)** to warrant real issues rather than notes — (h) is a one-line doc fix guarding against total roster loss, (f) and (g) are the live incident's remaining mechanism and an unquoted-interpolation path respectively, and (e) actively makes the suite non-reproducible — and **(c)** needs a planner decision because its fix reverses a written AC. Issue creation routes through the planner, so they are raised in the ship report rather than filed here.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; orchestrator observation; review-lesson class "hand-rolled parser must match its intended boundary")
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner: developer
- Branch: issue/ISSUE-076-sprint-table-parse-scoping
- GH-Issue: 125
- PR: 128
- Depends-On: none

#### Goal
`parse_sprint_table` reads exactly the Issue Progress table and nothing else, so prose, subsection headings, and additional tables written under that section by phase executors cannot become roster rows.

#### Scope (In/Out)
- In:
  - Terminate the section capture at the Issue Progress table's own end rather than at the next h2: stop at the first blank line following the table's contiguous pipe rows, or at any heading of any level, whichever comes first.
  - Reject rows whose column count does not match the 5-column roster shape instead of index-reading `cells[4]` from a wider row (the current `len(cells) < 5` guard admits 6+).
  - Verify every consumer of the parse is covered by the fix: `cmd_next_action`, `validate_transitions`, and `augment_roster_from_board`.
- Out:
  - Changing the Issue Progress table's own schema, or forbidding executors from writing subsection tables (the parser accommodates the real writing pattern, not the reverse).
  - The `--pr` validation work (ISSUE-073) and the watermark boundary (ISSUE-069), though both touch neighbouring code.

#### Acceptance Criteria (DoD)
- [x] Given a sprint_state.md whose Issue Progress section is followed by an h3 subsection containing a 6-column table of the same ISSUE-NNN shape, when `validate --action SHIP` runs against correctly-shipped targets, then it reports `valid: true` with no stuck entries — reproducing this sprint's exact file as a fixture.
- [x] Given that same file, when `next-action` runs, then no row sourced from the h3 table appears in any queue and the ID watermark is computed only from real roster rows.
- [x] Given a row with more or fewer than the 5 roster columns, when the table is parsed, then the row is skipped rather than index-read — asserted in both directions (6-column row skipped; the legitimate 5-column row still parsed).
- [x] Given the existing sprint_queue fixtures, when the suite runs, then all legacy parse behaviour is unchanged (no roster row that parses today stops parsing).

#### Implementation Notes
- Reproduction fixture: archive a copy of the sprint_state.md that exhibited this (`docs/sprint_state.archive-2026-10-10-retro.md` after sprint close-out) rather than hand-authoring one, so the fixture matches what a real phase executor writes.
- Review lesson (ISSUE-042 class): a hand-rolled section parser must match the boundary it claims — copy the terminating condition from the document structure, do not approximate it with the next-h2 heuristic. Mutation-test the guard in both directions.
- Review lesson 8: this tightens rather than loosens the input contract, so the risk is a legitimate row no longer parsing — pin the existing fixtures explicitly.

#### Tests
- [x] Fixture replay of the real 2026-10-11 false negative (h3 table present → `valid: true`).
- [x] Column-shape guard: 6-column row skipped, 5-column row parsed (both directions).
- [x] Watermark isolation: phantom high-numbered IDs in an h3 table do not raise the watermark.
- [x] Legacy fixture pins unchanged.

#### Rollback
`git revert` — the parser change is self-contained and tightens scoping only; reverting restores today's over-broad capture and the false-negative behaviour.

---

### ISSUE-077: Bind the `gh` merge-state probe to the issue's own PR — a whitelist-conforming wrong-target `PR:` ref still forges a MERGED verdict

> ISSUE-073 review triage (2026-10-11; PR #127), unresolved High, recorded as `docs/test_plan.md` **GAP-073a** which names this issue as its tracker. ISSUE-073 shipped a bounded `fullmatch` whitelist (`_PR_REF_RE`) inside `scripts/sprint_queue.py::_gh_pr_merge_state` plus a `--` separator, and that **fully closes the option-shaped / flag-reinterpretation class** — mutation-verified in both directions, 10 mutants killed across two reviewers including a guard-RELOCATED-downstream-of-`runner()` mutant. Do **not** re-litigate it. What it does not close is **provenance**: the guard proves a ref's SHAPE, not that the ref denotes *this issue's* PR. Reproduced against the installed `gh version 2.76.2`: `gh pr view --json state,mergedAt,headRefName -- '#93'` returns `{"headRefName":"chore/release-0.6.0","mergedAt":"2026-09-01T17:37:21Z","state":"MERGED"}`. `#93` is a LOCAL, owner-correct, **fully whitelist-conforming** ref — it passes ISSUE-073's guard, so `classify_ship_ready` emits **FINALIZE** and `ship_merge_decision` returns **`skip`** for ANY reviewed issue, whose own PR is then never merged and whose work is silently recorded as `shipped`. That is verbatim the harm ISSUE-073's Goal claims to close ("an unmerged PR therefore can no longer be finalized as `shipped`"), so **ISSUE-073's Goal is only PARTIALLY met**. The foreign-repo variant resolves too: `gh pr view --json state,mergedAt -- 'https://github.com/cli/cli/pull/1'` returns `{"state":"MERGED"}`. **Owner/repo pinning does not fix this** — PR #127's own body proposed pinning owner/repo via `gh repo view --json nameWithOwner`, and `#93` defeats it (correct owner, wrong target); normalizing a URL down to its number does not fix it either, because the number *is* the untrusted part. **The gap also spans a second module PR #127 did not consider:** `scripts/verify_checkpoint.py::verify_ship_merge` (lines 1593-1609) reads the same untrusted Board `PR:` field via `_extract_pr_number` and asserts `state == "MERGED"`, so the **ship gate passes** on a wrong-target ref — PR #127's "structurally immune" claim for that file is correct for the OPTION-SHAPED class (its digits-only `re.search(r"(\d+)\s*$")` extraction) but not for this provenance class. Threat model, which is what justifies P1: the Board `PR:` field is model-authored text in `issues.md` and `ship-merge-decision --pr` is a model-chosen argument — neither requires repo write access to influence, since prompt-injected content in a GH issue body, a PR comment, or a fetched doc is enough (review lesson 5, "workspace-persisted state read by hooks/gates is untrusted input"). Three same-function Lows from the same review are folded in here rather than filed as three more issues.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-073 / PR #127 review triage, unresolved High recorded in `docs/review_notes/ISSUE-073.md` and as GAP-073a in `docs/test_plan.md`; review lesson "Delegation handoff artifacts are forgeable attestations: shape validation is not provenance" — native memory review-lessons.md)
- Priority: P1
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-073

#### Goal
The merge-state probe answers for the issue it was asked about: a ref that resolves to a PR other than that issue's own can never yield `merged`, so FINALIZE / `skip` requires attested provenance rather than a well-shaped ref — and every refusal lands on SHIP / `merge`.

#### Scope (In/Out)
- In:
  - **Bind the verdict to the issue's identity using data already in the SAME `gh` call.** Widen the probe to `--json state,mergedAt,headRefName` and compare the returned `headRefName` against the issue's Board `Branch:` field; a mismatch yields a non-`merged` verdict with a named reason. Verified free: `gh pr view --json state,mergedAt,headRefName -- 127` returns `{"headRefName":"issue/ISSUE-073-pr-ref-validation",...}`, which matches ISSUE-073's `Branch:` field exactly. **No second subprocess and no additional network round trip on a hot path** — that is why this control is preferred over any probe that costs another `gh` invocation.
  - An alternative/additional leg, optional and recorded either way: check the PR's closing issue (`--json closingIssuesReferences`) against the Board `GH-Issue:` field. If it ships, it ships in the same single call; if it does not, the PR records why (e.g. the field is empty on older rows).
  - **Thread issue identity into the chokepoint from BOTH call sites — this is the main design cost and is why it was not folded into ISSUE-073's 0.5d scope.** `_gh_pr_merge_state(pr_ref, *, timeout=None, runner=None)` (line 209) takes only a ref today. `classify_ship_ready` (lines 272-297) has `issues_meta` in hand but `parse_issues_metadata` (lines 131-161) parses only `manual/depends_on/priority/status/pr` — add `branch` (and `gh_issue` if the second leg ships). `cmd_ship_merge_decision` (lines 778-788) has only `args.pr` — add an identity argument (`--issue ISSUE-NNN`, resolved to its Board `Branch:`), keeping the subcommand's always-exit-0 contract.
  - **Update the three texts that invoke the subcommand**, so the identity argument is actually supplied: `skills/ship/SKILL.md.tmpl:40`, `skills/sprint/SKILL.md.tmpl:145`, `agents/team-lead.md:108`. Both SKILL files are AUTO-GENERATED — edit the `.tmpl` and regenerate with `python3 scripts/gen_skills.py`.
  - **Fail-safe direction constraint (non-negotiable):** every refusal moves toward SHIP / `merge` so the real `gh pr merge` surfaces the truth, never toward FINALIZE / `skip`. A missing, empty, or unparseable `Branch:` field degrades to SHIP — not to "trust the ref". A missing or non-string `headRefName` in the response degrades the same way.
  - **Preserve the ISSUE-052 never-raises contract:** empty ref, non-zero exit, `OSError`, `subprocess.TimeoutExpired`, unparseable JSON, and valid-but-non-object JSON all still return `None` without raising.
  - **Second module:** apply the same binding in `scripts/verify_checkpoint.py::verify_ship_merge` (lines 1593-1609) — request `headRefName` alongside `state` and refuse MERGED when it does not match the issue's Board `Branch:`. Audit its sibling `gh` sites that consume the same untrusted field (`:416` `gh issue view`, `:1068` `gh pr view --json body`, `:1555`/`:1557` `gh pr checks`) and record each as fixed or why not, so the absence is auditable.
  - **Folded Low 1 — anchor the pattern.** `_PR_REF_RE` is a bare top-level alternation `A|B|C`, correct only because its single call site uses `fullmatch`: `.match()` admits `121 --repo=x` and `.search()` admits `--repo=attacker/evil 121`, so a future second caller silently reintroduces the injection. Fix: `\A(?:...)\Z`. **Caveat:** this requires rewriting `tests/test_sprint_queue.py::test_pattern_rejects_an_embedded_ref_under_fullmatch`, which deliberately asserts that `search` DOES admit the hostile string in order to document the hazard — **replace that documentation with an equivalent anchored-safety assertion, do not just delete it.**
  - **Folded Low 2 — make the classes ASCII.** `\d` and `[\w.-]` are Unicode-aware, so `١٢٣`, `１２３`, `https://github.com/öwner/répo/pull/1` and `https://github.com/../../pull/1` all pass the whitelist. No exploit path (none can be option-shaped; all degrade via `gh` exit 1), but the whitelist should mean what it says: `re.ASCII` or explicit `[0-9]` / `[A-Za-z0-9._-]` classes. `_ROSTER_ID_RE` (line 333) in the same module has the same property — fix it in the same pass or record why not.
  - **Folded Low 3 — bound the echo.** The rejected ref is echoed unbounded into stderr (`{pr_ref!r}` amplifies non-printables ~4x) and raw into `ship_merge_decision`'s stdout `reason`, which a model consumes as rationale. Verified live: `{"action": "merge", "reason": "PR --repo attacker/evil not merged (state=None) — perform the merge"}`. Fix: truncate at ~120 chars with an elision marker, and stop presenting a refused value in `reason` as if it were a ref.
- Out:
  - **ISSUE-073's shipped shape whitelist and `--` separator — keep BOTH.** The identity binding is a **THIRD independent control**, not a replacement; removing either of the first two is out of scope and would be a regression.
  - Any change to FINALIZE / SHIP semantics, the `--no-check-merged` flag, or the IRON LAW.
  - Normalizing the two live compound `PR:` values (`#108 https://.../pull/108` and the same shape for PR 122). ISSUE-073 recorded a deliberate **REFUSE** decision for them — do not quietly reverse it; if the binding makes normalization look attractive, that is a separate decision with its own record.
  - The ~66 lines of test duplication the minimality axis found in PR #127 — real debt, orthogonal to this defect, and refactoring it here would obscure the mutation evidence this issue owes.
  - Hardening `gh pr merge` itself in the ship skill, and any new `gh` invocation that costs an extra subprocess.

#### Acceptance Criteria (DoD)
- [ ] **Wrong-target pin (the headline harm).** Given a rostered `reviewed` issue whose Board `Branch:` is `issue/ISSUE-0XX-<slug>` and whose Board `PR:` is `#93` — local, owner-correct, fully `_PR_REF_RE`-conforming — when `next-action` runs with a `runner=` fake answering the live gh 2.76.2 payload for `#93` (`{"state":"MERGED","mergedAt":"2026-09-01T17:37:21Z","headRefName":"chore/release-0.6.0"}`), then the probe returns a non-`merged` verdict, the emitted action is `SHIP`, the emitted JSON contains **zero** occurrences of `FINALIZE`, and the warning names the expected branch and the returned `headRefName`.
- [ ] **Foreign-repo-URL pin.** Given `PR: https://github.com/cli/cli/pull/1` on the same issue, when the probe runs with a `runner=` fake answering `{"state":"MERGED","headRefName":"<foreign-branch>"}` (the live response for that URL is `{"state":"MERGED"}`), then the Board path emits `SHIP` with zero `FINALIZE` occurrences, and `sprint_queue.py ship-merge-decision --pr 'https://github.com/cli/cli/pull/1' --issue ISSUE-0XX` returns `{"action": "merge", ...}`.
- [ ] **Positive control — the binding is not vacuous.** Given ISSUE-073's own Board row (`PR: https://github.com/pillip/claude-dev-kit/pull/127`, `Branch: issue/ISSUE-073-pr-ref-validation`), when the `runner=` fake answers the verified payload `{"state":"MERGED","mergedAt":"<ts>","headRefName":"issue/ISSUE-073-pr-ref-validation"}`, then the verdict is `merged`, `classify_ship_ready` emits `FINALIZE`, and `ship-merge-decision --pr 127 --issue ISSUE-073` returns `{"action": "skip", ...}` — a correctly-matching PR still reaches FINALIZE exactly as on ISSUE-073's branch.
- [ ] **Degradation pin, fail-safe direction.** Given a correctly-matching ref but a `Branch:` field that is (a) absent entirely, (b) present-but-empty, (c) garbage (`Branch: --repo attacker/evil`), and separately a response whose `headRefName` key is (d) absent or (e) a non-string, when the probe runs on each of the five, then every case lands on `SHIP` / `{"action": "merge"}` with a named reason and **no case** yields `FINALIZE` / `skip`.
- [ ] **ISSUE-052 never-raises contract unchanged.** Given each of the six degradation modes — empty ref, non-zero `gh` exit, `OSError` from the runner, `subprocess.TimeoutExpired`, unparseable JSON, and valid-but-non-object JSON (`null` / list / scalar) — when `_gh_pr_merge_state` runs, then each returns `None` without raising and with the existing `Warning:` diagnostic on stderr, so the identity binding adds no new raising path.
- [ ] **Mutation requirement — the binding is load-bearing.** Given the identity comparison deleted, short-circuited (`or True`), or relocated after the `merged` determination, when the wrong-target pin re-runs, then it **fails** with `FINALIZE` recorded on the Board path and `{"action": "skip"}` on the CLI path; run the matrix with `PYTHONDONTWRITEBYTECODE=1` and validate the harness with one known-killing mutant before trusting any SURVIVED verdict.
- [ ] **`verify_checkpoint.verify_ship_merge` leg.** Given an issue whose Board `PR:` is `93` and whose `Branch:` is `issue/ISSUE-0XX-<slug>`, when `verify_ship_merge` runs with its `gh` seam answering the `#93` payload, then it returns `False` and prints a message naming the branch mismatch; given the same function with a payload whose `headRefName` matches, then it returns `True` — both asserted through the module's own subprocess seam, and the mismatch case fails if the comparison is deleted.
- [ ] **Anchored pattern (folded Low 1).** Given `_PR_REF_RE` rewritten as `\A(?:...)\Z`, when `.match()` and `.search()` are each applied to `121 --repo=x` and `--repo=attacker/evil 121`, then all four combinations reject, and the hazard previously documented by `test_pattern_rejects_an_embedded_ref_under_fullmatch` is still documented by a replacement test that names the anchors as the reason a future second caller is safe.
- [ ] **ASCII classes and bounded echo (folded Lows 2-3).** Given the refs `١٢٣`, `１２３`, `https://github.com/öwner/répo/pull/1` and `https://github.com/../../pull/1`, when the whitelist runs, then each is refused; and given a refused ref of 10 000 characters containing non-printables, when the Board path warns and when `ship-merge-decision` emits its JSON, then the stderr echo is at most ~120 characters plus an elision marker and the stdout `reason` no longer presents the refused value as a ref (today it does: `{"action": "merge", "reason": "PR --repo attacker/evil not merged (state=None) — perform the merge"}`).

#### Implementation Notes
- Provenance: `docs/test_plan.md` GAP-073a (names ISSUE-077 as its tracker) and `docs/review_notes/ISSUE-073.md` (branch file, not yet on main at filing time — cite by content: one unresolved High "the whitelist is shape validation, not provenance; a conforming but wrong-target ref still forges MERGED", plus the three Lows folded in above). Every `gh` result quoted in this issue was reproduced against `gh version 2.76.2`; re-record the version in the PR if the environment has moved.
- Files: `scripts/sprint_queue.py` — `_gh_pr_merge_state` (209-269, the `--json` widening plus the binding), `parse_issues_metadata` (131-161, add `branch`), `classify_ship_ready` (272-297, thread identity and keep the per-ref cache keyed so two issues cannot share a cached verdict), `ship_merge_decision` (300-322) and `cmd_ship_merge_decision` (778-788, new identity argument), `_PR_REF_RE` (branch-only today) and `_ROSTER_ID_RE` (333). Also `scripts/verify_checkpoint.py` (`verify_ship_merge` 1593-1609, `_extract_pr_number` 190-205). Tests: `tests/test_sprint_queue.py` (`TestGhPrMergeState` 531-567, the argv-recording `_runner` fixture 516-528, `TestClassifyShipReady` 570, `TestShipMergeDecision` 664, `TestGhPrMergeStateRobustness` 789).
- **The per-ref cache in `classify_ship_ready` becomes identity-sensitive.** `cache[pr_ref]` keyed on the ref alone was safe when the verdict depended only on the ref; once the verdict depends on (ref, expected-branch) the key must carry both, or one issue's accepted verdict leaks to another issue sharing the ref. This is the quietest regression available in this change — pin it with a two-issues-one-ref test.
- **The `_runner` fake must grow a `head_ref_name=` parameter.** It currently synthesizes `{"state": ..., "mergedAt": ...}` only and ignores argv, so without that parameter every new test would see `headRefName` absent and land on the degradation branch — a hollow pass that looks like the binding working. Assert the fake's recorded argv contains `state,mergedAt,headRefName` in the same test, so the fixture cannot drift away from the production `--json` list (ISSUE-037 fixture-pin lesson).
- **Drive the production path through the `runner=` seam, not `merge_state_fn=`.** Tests that inject `merge_state_fn=` replace the probe wholesale and therefore bypass both ISSUE-073's guard and this binding by design (`TestShipMergeDecision` passes `"pull/1"`). Every injection, degradation, and mutation test here goes through `runner=`; leave the existing `merge_state_fn` doubles alone (mock-at-the-delegation-seam lesson).
- **Rejected candidates, recorded so they are not re-proposed:** owner/repo pinning via `gh repo view --json nameWithOwner` (PR #127's own suggestion) fails because `#93` is owner-correct; URL-to-number normalization fails because the number is the untrusted part; a second `gh` call to resolve identity is rejected on hot-path cost when `headRefName` is free in the call already being made.
- `parse_issues_metadata` gaining a `branch` key widens the GAP-068i fixture drift (`_board_meta` in the tests returns `{manual, depends_on, priority, status}` while the parser also emits `pr`, and now `branch`). Build the fixture from `parse_issues_metadata(_make_issue(...))` as GAP-068i's candidate suggests rather than adding a third hand-maintained key.
- Review lesson (forgeable attestations): shape validation is not provenance — a validator that proves an artifact is well-formed must not be read as proving who it is about. Name this lesson in the PR, and when the lesson is next updated, add this instance alongside the gate-results-artifact one: the cheapest provenance binding is usually a field the trusted side already receives.
- Review lesson 5 (untrusted workspace-persisted state): the Board `PR:`, `Branch:` and `GH-Issue:` fields are all model-authored text. `Branch:` becomes a *security-relevant* field the moment it is the comparison target, so validate its shape on read (`issue/ISSUE-\d{1,9}-[A-Za-z0-9._-]{0,64}` or the repo's actual convention) and degrade to SHIP rather than trusting a malformed value.
- The refusal path is not novel behaviour: a non-`merged` verdict leaves the issue on `still_ship`, `ship_merge_decision` returns `merge`, and the real `gh pr merge` surfaces the truth — the same observable mode the existing `--no-check-merged` flag already produces.
- Deflation check (PR #92 precedent): if the honest conclusion during implementation is that `headRefName` cannot be bound for some live row class (e.g. rows whose `Branch:` was deleted post-merge), the correct outcome is to record that class and have it degrade to SHIP, not to weaken the binding for everyone.

#### Tests
- [ ] Wrong-target pin (Board path): `PR: #93` + mismatched `headRefName` -> `SHIP`, zero `FINALIZE` occurrences, warning naming both branches.
- [ ] Wrong-target pin (CLI path): `ship-merge-decision --pr '#93' --issue ISSUE-0XX` -> `{"action": "merge"}`.
- [ ] Foreign-repo-URL pin, both paths.
- [ ] Positive control: ISSUE-073's own ref + matching `headRefName` -> `merged`, `FINALIZE`, `skip`.
- [ ] Degradation matrix (5 cases): `Branch:` absent / empty / garbage, `headRefName` absent / non-string -> SHIP / `merge` each, never FINALIZE / `skip`.
- [ ] Never-raises matrix (6 ISSUE-052 modes) unchanged, with the `Warning:` diagnostic still on stderr.
- [ ] Mutation pairs: binding deleted / `or True` / relocated after the merged determination -> the wrong-target pin fails with `FINALIZE` and `skip` recorded; harness validated with one known-killing mutant under `PYTHONDONTWRITEBYTECODE=1`.
- [ ] Cache-identity pin: two issues sharing one `PR:` ref with different `Branch:` values -> the matching issue reaches FINALIZE and the non-matching one does not.
- [ ] Argv pin updated: `["gh", "pr", "view", "--json", "state,mergedAt,headRefName", "--", "<ref>"]` — flags before `--`, ref last, `headRefName` present.
- [ ] `verify_ship_merge` pair: mismatched `headRefName` -> `False` naming the mismatch; matching -> `True`; comparison deleted -> the mismatch case fails.
- [ ] Anchored-pattern matrix: `.match()` and `.search()` both reject `121 --repo=x` and `--repo=attacker/evil 121`; the replacement hazard-documentation test exists and names the anchors.
- [ ] ASCII-class matrix: `١٢٣`, `１２３`, `öwner/répo` URL, `../../` URL each refused; `_ROSTER_ID_RE` decision asserted as recorded.
- [ ] Echo bound: 10 000-char refused ref with non-printables -> stderr echo <= ~120 chars + elision; `reason` no longer presents the refused value as a ref.
- [ ] Call-site parity: `skills/ship/SKILL.md` / `skills/sprint/SKILL.md` match their `.tmpl` after `gen_skills.py`, and every `ship-merge-decision` invocation in skills/agents text supplies the identity argument.

#### Rollback
`git revert` — the change is the `--json` widening plus one comparison inside `_gh_pr_merge_state`, an additive `branch` key in `parse_issues_metadata`, one new CLI argument, the same comparison in `verify_ship_merge`, and three call-site text edits. There is no schema, output-key, or phase-semantics surface, and both ISSUE-073 controls survive a revert untouched. Note that a revert **restores a live forged-FINALIZE path** (`#93` re-accepted for any issue), so pair it with `next-action --no-check-merged` — which forces a phase-only SHIP — until the binding is re-landed; and revert the skill/agent text together with the CLI argument so no documented invocation names a flag the script no longer accepts (regenerate with `python3 scripts/gen_skills.py` after the revert).

---

### ISSUE-078: Make the sprint roster boundary mechanically enforced — a running sprint_state must carry an accepted `Roster-Watermark`

> ISSUE-069 / PR #129 review residual (2026-10-11), carried here per the ratchet lesson's prevention point (4) and the "a deferred finding is only real if it has a durable carrier" lesson. ISSUE-069 pinned the roster boundary in `docs/sprint_state.md`'s `## Meta` and gated above-boundary autonomous dispatch behind field **PRESENCE**, so every *corrupted* form of the field — malformed, decorated, duplicated, mis-cased, out-of-range, declared outside `## Meta`, smuggled behind a Unicode line separator — still closes the gate and announces its refusal. The **absent** state is a different thing: it is a deliberate fail-OPEN, mandated by ISSUE-069's own AC-6 for backward compatibility, so a sprint_state with no `Roster-Watermark` keeps the pre-ISSUE-069 behaviour and Board issues above the re-derived `max(rostered_nums)` boundary are auto-**TARGETED**, not merely flagged. Verified during the ISSUE-069 review on a fixture where the harm can actually fire (roster ISSUE-010/011, boundary pinned at ISSUE-011, five higher-ID Board issues open): pinned -> `DONE` / `targets: []`; mangled -> `DONE` / `targets: []`; **absent -> `PIPELINE` targeting ISSUE-070/071/072**, byte-identical to main. So **deleting one line** from a file that every phase executor rewrites on every iteration re-opens autonomous dispatch of out-of-scope work through implement -> review -> `gh pr merge`. The only thing standing in the way is a model-followed instruction in `skills/sprint/SKILL.md.tmpl` step 4d ("copy the `## Meta` block verbatim") — prose, inside a mechanism whose entire purpose is to constrain autonomous action, and the ISSUE-069 PR body itself names it as the weakest link. The revert is announced (`[roster-watermark: absent from ## Meta — fell back ...]`) and is never worse than main's shipped behaviour, so this is a **residual, not a regression** — but it is the one state the control does not cover.

<!-- ### ISSUE-078 SHIP NOTE -->
> **Shipped 2026-10-11 (PR #133, squash `3b716c7`). Review verdict: changes-applied-then-approved (fix `d328a6c`, review notes `b2abce4`), 0 unresolved Critical, 1 High found and fixed in review. All 6 ACs are met and test-backed by AC-named classes in `tests/test_sprint_queue_watermark.py` (`TestAC1AbsentBoundaryIsRefusedByValidate` through `TestAC5BoundarySignalHasAConsumer`), with the AC-6 mutation matrix 4/4 KILLED. Two fail-open classes ship OPEN by deliberate scope decision and are carried by ISSUE-080 (+ GAP-078h..p in `docs/test_plan.md`) -- read (b) below before trusting a `roster_boundary` verdict.**
>
> **What shipped.** A new leg of `sprint_queue.py validate` -- `check_roster_boundary` plus the `sprint_status_is_running` arming predicate -- refuses a `Status: running` sprint_state that carries no **accepted** `Roster-Watermark`, with a distinct exit class `ROSTER_BOUNDARY_EXIT = 3` and a machine-readable `roster_boundary` object rather than `reason` prose alone. The carrier was chosen for **position**: step 4b's `next-action` runs BEFORE the team-lead's 4d rewrite and step 4f's `validate` runs after, so 4f is the only gate standing between the mutation that can drop the field and the next dispatch decision. `cmd_next_action`, `parse_roster_watermark` and `_meta_section_bounds` are byte-identical to main (AST-verified), so ISSUE-069's AC-6 byte-identity pin holds and the *dispatch* gate's behaviour -- including the absent-field fail-open and `KIT_SPRINT_DISPATCH_ABOVE_WATERMARK` -- is unchanged by this issue.
>
> **(a) The guard shipped once already failing open on itself.** At implement time `sprint_status_is_running` scoped its scan to `_meta_section_bounds`' first exactly-`## Meta` window, so **22 of 23 measured inputs disarmed it**: `validate` returned exit 0 / `valid: true` / `state: "not-running"` for files containing the literal line `- Status: running`, while `next-action` on the **same bytes** returned `PIPELINE` targeting three out-of-scope issues. The added harm was **false assurance** -- before this issue `validate` said nothing about the boundary, so `valid: true` newly misleads a reader into believing the boundary was checked -- not the dispatch, which was ISSUE-069's deliberate AC-6 fail-open and is unchanged. Reached independently three ways (team-lead 4 variants, code dimension 23, security dimension ~30) and fixed in review at `d328a6c` by scanning the document in the **arming predicate only**: 14/14 location variants now exit 3, with **0 verdict changes across 16 real `sprint_state*.md` files**, the template and both fixtures. The two legs are deliberately no longer co-scoped -- detection is broad because a MISSED running status is the fail-open direction, while the FIELD's acceptance stays `## Meta`-scoped in `parse_roster_watermark` because widening that window would loosen acceptance.
>
> **(b) Two fail-open classes ship OPEN. Carrier: ISSUE-080 -- and this is the honest list.**
> 1. **M1 -- the `not-running` attestation is still reachable through an unrecognised `Status:` value** (9 value / line-shape variants). NOT fixed here because the fix invents a new `state` value, i.e. new consumer surface that no ISSUE-078 acceptance criterion names -- the ISSUE-079 trap, declined on purpose rather than overlooked.
> 2. **A fence case the reviewers' fixtures missed, which SURVIVES the fix and is worse than M1.** Re-measured at ship against the merged engine: a `## Meta` example sitting inside a fenced code block and carrying `- Roster-Watermark: ISSUE-079`, placed ABOVE a live `## Meta` that says `Status: running` and has no field of its own, yields **exit 0 / `state: "accepted"` / `pinned: "ISSUE-079"`** -- a false **ACCEPTED** boundary sourced from inside a code fence, strictly worse than a false `not-running` because it attests the boundary WAS checked and names a watermark the live block never declared. Scoped out here because the fix changes `parse_roster_watermark`'s acceptance surface, which this issue's Scope-Out forbids touching. **Attribution, measured rather than assumed:** `parse_roster_watermark` returns `(79, None, True)` on the pre-078 engine and on the merged engine alike, so the fence-blind `## Meta` locator is **inherited ISSUE-069 behaviour**; what ISSUE-078 adds on top of it is the *attestation*. Carried by ISSUE-080 AC-5, both directions.
>
> **(c) One Tests checkbox stays unchecked, deliberately.** "If the two folded hardenings land" is conditional and its premise is false. Hardening (1) -- bounding `_parse_depends_on`'s unbounded `ISSUE-\d+` -- was **declined with a reason**: GAP-078b established that bounding it would **invert a fail-CLOSED dependency gate to fail-OPEN** (an overlong id is today extracted, unresolvable, and therefore blocks the row; bounded, it vanishes and the row becomes dispatchable), so ISSUE-069's review advice is itself wrong and needs correcting. Hardening (2)'s *harm* -- a dependency cycle suppressing the boundary signal -- IS closed, but by the carrier choice rather than by the suggested edit: `validate` never calls `detect_circular_deps`, pinned by `TestBoundarySignalSurvivesAnIssuesMdCycle`. Three more review fixes landed in `d328a6c`: M2 (one remediation string served both causes; replayed, it degraded the file monotonically -- `not canonical` -> `2 field lines found` -> `3 field lines found`), M3 (step 4f's "do not dispatch another iteration" sat nine lines above an unconditional "Continue loop", and the only mechanical stop rule excluded exit 3 precisely because exit 3 prints JSON), M4 (a typo'd `--issues` silently turned exit 3 / `rejected` into exit 0 / `accepted` with nothing on stderr).
>
> **Ship-phase verification on main.** Suite **2360 passed** post-merge against a **2280** pre-merge baseline measured on the same tree; the +80 is this PR's own tests, and counts remain a non-reproducible floor per GAP-078c. Smoke checkpoint PASS (`unit` gate blocking, 31.0s; `load` skipped). The live `docs/sprint_state.md` was re-measured against the merged engine: `state: "accepted"`, `pinned: "ISSUE-078"`, exit 0 -- the mechanism accepts the file it now governs. Operator-facing docs were completed at ship (`cffface`): README's knob bullet and `docs/troubleshooting.md` both described the absent-field state as simply fail-open, which stays true of the dispatch gate but is materially incomplete now that 4f halts the loop; the troubleshooting clause bounds the residual honestly -- a state file that is ALREADY field-less when 4b runs can still dispatch once before 4f halts.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-069 / PR #129 review residual — the absent-field fail-OPEN named in the ratchet lesson "A visibility threshold derived from state the control itself mutates will ratchet shut", prevention point (4), and in "A deferred finding is only real if it has a durable carrier — a PR body is not one" — native memory review-lessons.md)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-078-roster-boundary-enforced
- GH-Issue: #131
- PR: https://github.com/pillip/claude-dev-kit/pull/133
- Depends-On: ISSUE-069

#### Goal
A running sprint cannot silently lose its pinned boundary: a `docs/sprint_state.md` with `Status: running` and no **accepted** `Roster-Watermark` is detected by a deterministic check rather than by a model remembering to copy a block.

#### Scope (In/Out)
- In:
  - A deterministic check that a `Status: running` sprint_state carries an **accepted** `Roster-Watermark` — accepted, not merely present. `parse_roster_watermark` already returns the three-way `(num, rejection_detail, present)` signal, so reuse it; a second hand-rolled parser would fork ISSUE-069's detection alphabet, which is precisely the oracle-direction failure that review found (`[-*]` vs the grammar's `[-+*]`).
  - **Decide and record WHERE the check runs**, naming the blast radius of the choice. Candidate carriers: (a) a new leg of `sprint_queue.py validate` — already invoked at sprint step 4f and already carrying a non-zero contract, so the smallest blast radius; (b) a `verify_checkpoint.py` phase, which buys blocking-gate semantics at the cost of a new phase in the 48-phase partition pinned by `tests/test_verify_checkpoint_contract.py`; (c) a non-zero exit from `next-action` itself, the loudest and the most invasive. Note explicitly that (c) **breaks ISSUE-069's AC-6 byte-identity** for legitimately pre-pin sprints, so choosing it requires a stated staged/opt-in rollout or a warn-then-fail migration, not a silent flip.
  - A **machine-readable** signal, not only prose in `reason`. The ISSUE-069 review recorded this as an open Medium: the sprint skill's steps 4b-4c branch on `action` / `unrostered` / `stranded` only, so a boundary problem that lands in `reason` alone is unreadable by the orchestrator that is supposed to act on it. This overlaps the GAP-068d `stranded` consumer / exit-class decision — state whether this issue **settles** that or **defers** it, and if it defers, name the carrier.
  - One line of operator-facing text for the new refusal and how to clear it, in `skills/sprint/SKILL.md.tmpl` (regenerate with `python3 scripts/gen_skills.py`; never hand-edit the generated `skills/sprint/SKILL.md`).
- Out:
  - Changing ISSUE-069's AC-6 backward-compatibility contract for sprints already in flight **without a migration story**. The compatibility path may be narrowed; it may not be removed silently.
  - Re-deriving the boundary, and any change to `parse_roster_watermark`'s acceptance rules — ISSUE-069 hardened those in review (bounded digits, clamped range with both ends checked, ambiguous-line-structure refusal). This issue is about **enforcement**, not parsing.
  - Renaming the `unrostered` / `stranded` JSON keys the sprint skill and team-lead read.
  - The dispatch gate itself and the `## Meta` field's acceptance semantics (ISSUE-069); the carry-forward diagnosis surface (ISSUE-079).

#### Acceptance Criteria (DoD)
- [x] **Absent-field refusal, both directions.** Given a `docs/sprint_state.md` whose `## Meta` carries `Status: running` and **no** `Roster-Watermark` line, when the chosen check runs, then it reports the state with a named reason containing both the literal field name `Roster-Watermark` and the word `running`; and given the byte-identical file with `- Roster-Watermark: ISSUE-069` added inside `## Meta`, when the same check runs, then it passes with no refusal — the positive control proves the check is not a constant.
- [x] **Presence is not acceptance.** Given a `Status: running` sprint_state whose `Roster-Watermark` is present but REJECTED by `parse_roster_watermark` — one case per rejection class already pinned by ISSUE-069 (decorated `**ISSUE-101**`, out-of-range, floor-violating `ISSUE-000`, duplicated in `## Meta`, declared outside `## Meta`, smuggled behind U+2028), when the check runs, then every case is reported with the parser's own rejection detail echoed (bounded), and **no** case passes; the ISSUE-069 engine behaviour for those same files (gate closed, `targets: []`) is unchanged by this issue.
- [x] **No over-firing on non-running states.** Given sprint_state files with `Status: planning`, `Status: complete`, a `## Meta` block with no `Status:` field at all, and no `docs/sprint_state.md` on disk, when the check runs on each, then none is refused and the exit code / verdict is identical to today's for that input — the refusal is scoped to the one state whose boundary is load-bearing.
- [x] **Migration behaviour is pinned, not implied.** Given a pre-ISSUE-069 sprint already in flight (a `Status: running` file with no `Roster-Watermark` and a roster whose rows are mid-pipeline), when the chosen carrier runs, then the recorded migration behaviour is reproduced exactly — either (i) `next-action` output stays byte-identical to ISSUE-069's AC-6 fallback while `validate` fails, or (ii) a warn-only verdict whose escalation to a failure is controlled by a documented, named opt-in — and the test asserts the chosen branch by equality, so flipping the migration decision breaks the test rather than silently changing operator behaviour.
- [x] **The signal has a consumer, and the consumer reads it.** Given the check's chosen output surface (a JSON key, an exit class, or both — not `reason` prose alone), when the sprint skill's owning step is read from `skills/sprint/SKILL.md.tmpl`, then that step names the key or exit code and states the operator action; and given the signal removed from the engine output, when the guard test runs, then it fails — pinning both halves, so this does not become another GAP-068d-shaped signal with no consumer.
- [x] **Mutation requirement.** Given the acceptance leg weakened to a presence check (`present` substituted for "accepted"), the `Status: running` predicate forced always-False, or the refusal downgraded to a silent `continue`, when the matrix re-runs under `PYTHONDONTWRITEBYTECODE=1`, then each mutant kills at least one of the tests above, and the harness is validated with one known-killing mutant before any `SURVIVED` verdict is trusted.

#### Implementation Notes
- Provenance: ISSUE-069 / PR #129 review (2026-10-11). The absent-state residual is recorded in the ratchet lesson's Observed section — "either gate on presence (as here) and accept that deletion is the residual, or add a mechanical check that a running state file carries an ACCEPTED boundary — and say which one you chose". This issue is the second option; whichever way it lands, the PR must say so, because an unqualified "this cannot be re-opened by a file edit" claim is false and was corrected in review once already.
- Files: `scripts/sprint_queue.py` (reuse `parse_roster_watermark`'s three-way return; `cmd_validate` at line 757 and `cmd_next_action` at line 640 are the candidate carriers), possibly `scripts/verify_checkpoint.py` (a new phase must be added to the partition that `tests/test_verify_checkpoint_contract.py` enumerates), `skills/sprint/SKILL.md.tmpl` (step 4d/4f text; regenerate with `python3 scripts/gen_skills.py` — the AUTO-GEN header stays **below** the frontmatter per ISSUE-035's byte-0 rule), and `tests/` (extend `tests/test_sprint_queue_watermark.py` rather than adding a third watermark test module).
- Review lesson ("A deferred finding is only real if it has a durable carrier — a PR body is not one"): this issue IS the carrier. Reference it by ID in the PR and in `docs/test_plan.md`, and do not let the narration substitute for the filing of whatever this issue itself defers.
- Review lesson (ratchet, prevention point (4)): "a bounded-above filter and a bounded-below filter are different controls: state explicitly which side is open and test the open side." The open side here is the absent field. Every test above must exercise a fixture where the harm can actually fire — a boundary below the Board max with higher-ID issues open — or the suite re-runs ISSUE-069's structural blindness (a pin at or above the Board max empties the reported set legitimately and proves nothing).
- Review lesson (counter-evidence): ISSUE-069's accepted path now always names the boundary in force with an `X of Y` count. Keep that output shape intact; if this check adds its own announcement, it must also be unconditional, since a conditional announcement is absent exactly in the state it is needed.
- **Two same-module hardenings found in the ISSUE-069 review and left unfixed — fold them in here if cheap, or record why not.** (1) `_parse_depends_on` (line 79) and `parse_issues_metadata` (line 131) still use an **unbounded** `ISSUE-\d+` while `_ROSTER_ID_RE` (line 333) is bounded to `\d{1,9}` — the review had to truncate at the echo site instead of at the pattern, which is the wrong layer per the bounded-coercion lesson. (2) `cmd_next_action` returns early on `detect_circular_deps` **before** the watermark parse, so a single dependency cycle anywhere in `issues.md` discards the entire visibility signal, including any boundary rejection this issue would emit — the refusal must not be reachable only after an unrelated clean bill of health.
- Deflation check (PR #92 precedent): if the honest conclusion during implementation is that no carrier can enforce this without breaking AC-6 for in-flight sprints, the correct outcome is to record that and narrow the claim in the skill doc — not to ship a check that is disabled by default and announces nothing.

#### Tests
- [x] Absent-field pair: `Status: running` without the field -> refused with `Roster-Watermark` named; the same file with an accepted field -> passes.
- [x] Rejected-variant matrix (6 classes from ISSUE-069) -> each refused by the new check, with the ISSUE-069 engine verdict for the same files asserted unchanged.
- [x] Non-running matrix: `planning` / `complete` / no `Status:` / missing file -> no refusal, verdict equal to today's for that input.
- [x] Migration pin: pre-ISSUE-069 in-flight fixture -> the chosen branch asserted by equality (byte-identical `next-action` output, or the named opt-in controlling escalation).
- [x] Consumer pin: the owning step in `skills/sprint/SKILL.md.tmpl` names the key/exit code; the generated `skills/sprint/SKILL.md` matches its `.tmpl` after `gen_skills.py`; removing the signal from engine output fails the guard.
- [x] Mutation pairs: accepted -> present, `running` predicate always-False, refusal -> silent `continue`; run with `PYTHONDONTWRITEBYTECODE=1` and validate the harness with a known-killing mutant first.
- [ ] If the two folded hardenings land: `ISSUE-<4301 digits>` in a `Depends-On` cell and in a Board `PR:`/`Status:` row parse without raising; and a dependency cycle in `issues.md` no longer suppresses the boundary signal (cycle present + boundary rejected -> both reported).

#### Rollback
`git revert` — the change is one reused parse call, one predicate, one output key and one block of skill text. A revert returns to ISSUE-069's shipped behaviour, in which the absent field falls back with an announcement, so nothing is left in an unparseable state; regenerate skills afterwards (`python3 scripts/gen_skills.py`) so `skills/sprint/SKILL.md` matches its `.tmpl`. Note that a revert **restores the one-line-deletion fail-OPEN** described above, so if a sprint is in flight, re-check that its `## Meta` still carries the boundary before resuming autonomous dispatch.

---

### ISSUE-079: Give the prior-sprint carry-forward diagnosis its own acceptance criteria, or remove it

> ISSUE-069 / PR #129 review (2026-10-11), convergent code + minimality Medium, recorded rather than removed. ISSUE-069 shipped `diagnose_carry_forward_gaps` plus a new `reason` annotation (Note C) — roughly 49 engine lines and 17 tests, about **22% of its engine diff** — in response to an orchestrator request to record a *decision* about prior-sprint dependency resolution in the PR discussion. The decision itself was correct: it declined to relax the rostered-row dependency contract, per the review lesson "Relaxing a shared CLI/engine contract for a new caller class must be scoped to that class", and TC-068d stays green and table-only. The **implementation**, however, is named by none of ISSUE-069's 7 acceptance criteria, by neither its In nor its Out list, and by none of its Tests — so nothing specified its behaviour and no test-plan entry was designed against it. Both reviewers (the degraded code-review dimension and the team-lead) independently reached an "unrequested surface" verdict, and notably **both defects the ISSUE-069 review found in engine code lived in this function**, not in the AC-driven code: a **High** where the remediation advice, followed literally by an autonomous executor, made the engine target the already-shipped dependency for implement -> review -> `gh pr merge` (`compute_queues` resolves a rostered dependency only at `phase == "shipped"`, and a row added with the default `backlog` phase inverts the intent); and a **Medium** where the note echoed untrusted Board ids unbounded, producing a 259,734-character `reason` from 60 rows carrying one 4299-digit dependency id, burying `action`, `targets` and the `[dispatch: ... NOT dispatched]` restraint marker in the string an LLM orchestrator reads as the verdict. Both were fixed in review and are mutation-pinned; the function was left in because deleting ~250 lines of green, inert engine code during review of a ship-last PR whose two siblings merge first was judged the larger risk.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-069 / PR #129 review, unrequested-surface finding; review lesson "Work added to satisfy a request for a DECISION ships without acceptance criteria — and that is where the defects are", prevention point (3) — native memory review-lessons.md)
- Priority: P2
- Estimate: 0.5d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-069

#### Goal
The carry-forward diagnosis is either **specified and owned** — with its own acceptance criteria, a `docs/test_plan.md` entry and a stated remediation contract — or **removed** from the sprint engine; it does not stay in the tree as green, unspecified surface.

#### Scope (In/Out)
- In:
  - Make the keep-or-remove decision **explicitly** and record the rationale where the loop reads it (this issue's PR plus a `docs/test_plan.md` entry), not only in a PR body.
  - **If KEPT** — write the acceptance criteria it never had, covering at minimum: exact-Board-`Status` matching, so `done (sign-off pending)` is never advertised as resolved (consistent with the ISSUE-068 annotation-fails-closed finding); the exclusion set (synthesized / manual / dropped / waiting / queued rows); the **inertness guarantee** with respect to `action`, `targets` and every queue; the bounded echo of untrusted ids; and the **replayability of its remediation advice** — the review added a test that applies the advice and asserts the stall actually clears, and that must become the contract, per the lesson "Remediation advice a deterministic engine emits into a field an autonomous agent acts on is executable — test it by replaying it, not by asserting its wording".
  - **If REMOVED** — revert the function, its Note C call site in `cmd_next_action` and its three test classes, and **record the silent-stall problem it was addressing** so it is not rediscovered from scratch: during this sprint's own setup, `next-action` withheld ISSUE-069 until the completed ISSUE-068 was carried into the roster by hand, reporting a bare `DONE` with no explanation, and that cost real time.
  - Add the `docs/test_plan.md` entry the feature never had, under whichever outcome is chosen — TC-069l currently covers the function with no owning AC, so the entry must either gain an AC reference or be retired with the code.
- Out:
  - Relaxing the rostered-row dependency contract to resolve dependencies from the Board. ISSUE-069 explicitly declined it and TC-068d pins it; if anyone wants it, that is a separate issue with its own acceptance criteria.
  - Renaming the `unrostered` / `stranded` JSON keys.
  - The `## Meta` boundary parsing and the dispatch gate (ISSUE-069 / ISSUE-078).
  - Re-litigating the two defects already fixed and mutation-pinned in the ISSUE-069 review — their pins must survive either outcome unless the code they pin is deleted.

#### Acceptance Criteria (DoD)
- [ ] **The decision exists and is justified.** Given this issue's PR, when the keep-or-remove decision is read, then it names the outcome, the rationale, and the alternative it rejected; and given `docs/test_plan.md`, then TC-069l is either annotated with the acceptance criterion that now owns it or marked retired with the removal commit named — so no test in the plan is left with no owning AC either way.
- [ ] **KEEP branch — specified behaviour, mutation-pinned.** Given the decision is KEEP, when the new acceptance criteria are implemented, then each of the five named properties is asserted by at least one test: a Board `Status: done (sign-off pending)` row is **not** reported as resolved; synthesized / manual / dropped / waiting / queued rows are excluded; `action`, `targets` and every queue are byte-identical with the diagnosis forced to return an empty result (the inertness guarantee); a row carrying a 4299-digit dependency id yields a `reason` under the documented bound with `action` and `targets` still readable in it; and each property fails when its guard is deleted, under `PYTHONDONTWRITEBYTECODE=1` with the harness validated by a known-killing mutant.
- [ ] **KEEP branch — the advice is replayable, in both directions.** Given the decision is KEEP and a fixture reproducing the real stall (a rostered row whose dependency is Board-done but carries no `shipped` roster row), when the emitted remediation advice is applied to the fixture **literally** and `next-action` is re-invoked, then the stall clears and the engine targets the intended issue; and when the advice is applied **without** the field it names (`Phase: shipped` omitted, i.e. the default `backlog`), then the test asserts the trap direction explicitly — the already-shipped dependency being targeted — so the advice cannot silently become harmful again. A wording-only assertion (`"Issue Progress row" in reason`) does not satisfy this criterion.
- [ ] **REMOVE branch — gone, and the problem is not lost.** Given the decision is REMOVE, when `scripts/sprint_queue.py` is grepped, then `diagnose_carry_forward_gaps` and its Note C call site are absent and `TestCarryForwardGapDiagnosis` / `TestCarryForwardGapAnnotation` / `TestCarryForwardRemediationIsCorrectAdvice` are deleted; and when `next-action` runs on the stall fixture above, then the resulting output is byte-identical to pre-ISSUE-069 main for that input, the full suite is green, and `docs/test_plan.md` carries the stall's reproduction steps and its cost so the problem is re-findable without re-deriving it.

#### Implementation Notes
- Provenance: ISSUE-069 / PR #129 review (2026-10-11), code + minimality Medium, "recorded not removed — post-merge extraction recommended". Review lesson: "Work added to satisfy a request for a DECISION ships without acceptance criteria — and that is where the defects are", whose prevention point (3) is exactly the disposition this issue executes: already-built, green, provably side-effect-free work is better extracted post-merge than deleted mid-review, **but it must be recorded with its own carrier** — this issue is that carrier.
- Files: `scripts/sprint_queue.py` (`diagnose_carry_forward_gaps` and the Note C call site inside `cmd_next_action`, line 640), `tests/test_sprint_queue_watermark.py` (`TestCarryForwardGapDiagnosis`, `TestCarryForwardGapAnnotation`, `TestCarryForwardRemediationIsCorrectAdvice`), `docs/test_plan.md` (TC-069l, which currently covers the function with no owning AC).
- The KEEP branch's cheapest honest shape is to lift the three already-written review fixes into stated criteria rather than to re-design the function: the exact-`Status` match, the bounded echo, and the replay test all exist — what is missing is the specification that owns them and the test-plan entry that records them.
- The REMOVE branch is not free either: `compute_queues` resolving a rostered dependency only at `phase == "shipped"` is the real behaviour behind the stall, and removing the diagnosis returns the engine to a bare `DONE` for that input. Record that trade in the PR so the next person does not read the removal as "the stall was imaginary".
- Review lesson (remediation advice is executable): whichever branch is chosen, do not leave advice in `reason` that names a remediation without naming every field it depends on — including fields with defaults, because the default is what an autonomous executor will produce.
- Review lesson (relaxing a shared contract): the declined Board-dependency relaxation stays declined. If the KEEP branch's criteria tempt anyone toward resolving dependencies from the Board to make the diagnosis simpler, stop — TC-068d is the pin and reversing it needs its own issue.

#### Tests
- [ ] Decision record: `docs/test_plan.md` names TC-069l's owning AC or its retirement commit (asserted by a doc guard or by the PR checklist, consistent with how this repo pins test-plan entries).
- [ ] KEEP: exact-`Status` pin — `done (sign-off pending)` not reported as resolved; `done` is.
- [ ] KEEP: exclusion-set matrix over synthesized / manual / dropped / waiting / queued rows.
- [ ] KEEP: inertness — `action`, `targets` and queues byte-identical with the diagnosis stubbed to empty.
- [ ] KEEP: bounded echo — 60 rows carrying a 4299-digit dependency id -> `reason` within the documented bound, with `action`, `targets` and the `[dispatch: ... NOT dispatched]` marker still present and locatable.
- [ ] KEEP: replay pair — advice applied literally clears the stall; advice applied without `Phase: shipped` reproduces the trap and is asserted as such.
- [ ] KEEP: mutation matrix over each of the above guards, `PYTHONDONTWRITEBYTECODE=1`, harness validated with a known-killing mutant.
- [ ] REMOVE: grep guard that the function, its call site and its three test classes are absent; `next-action` on the stall fixture byte-identical to pre-ISSUE-069 main; full suite green.

#### Rollback
`git revert`. Under the KEEP branch the revert is low risk — it removes acceptance criteria, tests and a test-plan entry, not behaviour, leaving ISSUE-069's shipped function and its two fixed defects intact. Under the REMOVE branch a revert **reinstates the unspecified surface**, so pair it with the test-plan entry's reproduction steps and re-open this issue rather than leaving the function back in the tree with no owning AC.

---

### ISSUE-080: Close the remaining fail-open classes in the sprint boundary's arming predicate — value vocabulary, structural ambiguity, and the fence-blind `## Meta` locator

> ISSUE-078 / PR #133 review (2026-10-11), degraded path, **both dimensions** — `kit-code-reviewer --dimension code` (+ minimality) and the security stand-in, each run independently. Background, because the chain matters: ISSUE-069 pinned the sprint roster boundary as `- Roster-Watermark: ISSUE-NNN` inside `docs/sprint_state.md`'s `## Meta`, and made an **ABSENT** field a deliberate fail-OPEN (ISSUE-069 AC-6, for in-flight backward compatibility) — so a sprint_state with no boundary line lets Board issues above the re-derived boundary be auto-**TARGETED** and driven through implement -> review -> `gh pr merge` without further human approval. ISSUE-078 then added `sprint_queue.py`'s `check_roster_boundary` plus the `sprint_status_is_running` arming predicate and a new `validate` exit class **3**, so that a `Status: running` sprint with no ACCEPTED boundary is refused at sprint step 4f. Both reviewers then measured that **the new guard itself failed open on 22 of 23 inputs**: `exit 0` / `"valid": true` / `roster_boundary.state: "not-running"` for files that literally contain the line `- Status: running`, while `next-action` on the **same bytes** dispatched three out-of-scope Board issues (`PIPELINE` targeting ISSUE-070/071/072). That `not-running` is a *new false attestation*: before ISSUE-078 `validate` said nothing about the boundary, so an orchestrator reading `valid: true` is newly misled into believing the boundary was checked and is fine. **13 of those 22 were fixed during the ISSUE-078 review**, by making the arming predicate scan the document instead of the `## Meta` window (measured zero verdict change on all 13 real `sprint_state*.md` files in the repo, the template and both fixtures). This issue carries the **remaining 9 variants plus three structural holes** that were deliberately NOT fixed in review, because each one requires new output surface or a parser change that **no ISSUE-078 acceptance criterion names** — scope discipline, per the review lesson "Work added to satisfy a request for a DECISION ships without acceptance criteria — and that is where the defects are". Filed as a durable carrier rather than left in a PR body, per "A deferred finding is only real if it has a durable carrier — a PR body is not one".
>
> **(1) M1 — the running vocabulary is a one-literal whitelist.** `_SPRINT_RUNNING_VALUE_RE = r"^running\b"` (`scripts/sprint_queue.py:810`). Measured disarming values, each with the boundary field absent and the Board able to fire: `active`, `in progress`, `in-flight`, `dispatching`, `2 of 5 running`, `[running]`, and the line shapes `1. Status: running` (ordered-list bullet), `- [Status]: running`, `- Sprint Status: running`. All nine yield `not-running` / `valid: true` / `PIPELINE` of three out-of-scope issues. The sharpest part: `agents/team-lead.md:210` and `skills/sprint/SKILL.md:244` instruct the team-lead to copy the `## Meta` block through "editing only `Iteration` and **`Status`**" — so the guard's arming is derived from **the one field its own mutator is explicitly licensed to rewrite**. That is the review lesson "A visibility threshold derived from state the control itself mutates will ratchet shut", except here it ratchets **OPEN**. There is an internal incoherence to resolve, not just a gap: the comment at `scripts/sprint_queue.py:790-799` argues the field-NAME regex must be **broad** because "a MISSED running status is the fail-OPEN direction", and then the VALUE match three lines later is **narrow**, where a miss is the same fail-OPEN direction.
>
> **(2) security 3 — `not-running` conflates "verified nothing at stake" with "checked nothing".** There is no `indeterminate`/`unknown` state, so a consumer cannot distinguish a genuinely idle sprint from a structurally unparseable file; `{"checked": false, "state": "not-running"}` + `valid: true` + exit 0 all read as healthy for a file whose `## Meta` says `running`. This is the review lesson "A control whose legitimate quiet output is identical to its defeated output must emit counter-evidence, not just an absence of warnings", applied to the engine's own output surface.
>
> **(3) security 1 residual — the U+2028 defence is not inherited, it is RE-OPENED.** `_AMBIGUOUS_LINE_SEPARATORS` (`scripts/sprint_queue.py:574`) is only reached **after** `hits` is non-empty inside `parse_roster_watermark` (`:694`), so it never runs in the absent-field case. U+2028, U+2029, U+0085 (NEL), U+000B (VT), U+000C (FF) and U+001C (FS) each create a phantom `## ` sibling heading and disarm the control **with zero visual change** to the file (`grep -c 'Status: running'` still returns 1). ISSUE-069 explicitly pinned a U+2028 smuggling rejection class; this is that class re-opening through the absent path. Workspace state consumed by an auto-running gate is untrusted input and must be validated **on read** — the lesson "Workspace-persisted state consumed by auto-running hooks is untrusted input — validate on read" applies to `docs/sprint_state.md` exactly as it does to a hook cache, because the file is rewritten by an LLM on every iteration.
>
> **(4) security 4 / code H1 — `_meta_section_bounds` is fence-blind.** A triple-backtick-fenced `## Meta` example earlier in the file wins the section outright, and `agents/team-lead.md:182-207` still teaches exactly that fenced shape. This is **the identical failure the same module already fixed one construct over**: `_scan_issue_progress` runs through `_unfenced()` (`scripts/sprint_queue.py:122`, used at `:181`) precisely because "a fenced `## Issue Progress` example otherwise wins the section outright and its illustration rows are dispatched as real work" (ISSUE-076). The in-module remedy was never applied to the `## Meta` locator. Measured consequence, both legs on the same bytes: `next-action` reported `pinned at ISSUE-079` **from inside a code fence** while `validate` reported `not-running` / `pinned: null`.
>
> **(5) security 7 (Low, folded in) — field-name and value alphabet gaps:** `- Sprint Status:`, `- Sprint-Status:`, `- State:`, and the value prefixes U+200E (LRM), U+2060 (WJ), U+FEFF (BOM), U+3000 (ideographic space), plus the non-decoration wrappers `"running"`, `(running)`, `[running]`, `<running>`.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-078 / PR #133 review — degraded path, code+minimality and security dimensions. Native-memory review lessons: "A visibility threshold derived from state the control itself mutates will ratchet shut — and single-invocation tests cannot see it" (here it ratchets OPEN: the arming value is the one field the control's own mutator is licensed to edit) and "Workspace-persisted state consumed by auto-running hooks is untrusted input — validate on read" (`docs/sprint_state.md` is rewritten by an LLM every iteration and read by the gate that authorizes autonomous merge). Secondary: "A control whose legitimate quiet output is identical to its defeated output must emit counter-evidence", "Hand-rolled parsers that claim to mirror an oracle must match its edge-case behavior — fence guards and duplicate keys", "Widening a regex scan's window (line -> whole file) changes its complexity class", "A mutation-test harness needs bytecode-cache defeat, or it hollow-passes itself", "Work added to satisfy a request for a DECISION ships without acceptance criteria", "A deferred finding is only real if it has a durable carrier — a PR body is not one" — native memory review-lessons.md)
- Priority: P1
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-078

#### Goal
The step-4f boundary gate can no longer be disarmed by a `Status:` value it does not recognise, by an invisible line separator, or by a fenced `## Meta` example — and `not-running` means "checked, nothing is at stake" rather than "checked nothing", so no file containing `- Status: running` is ever attested `valid: true` with `state: "not-running"`.

#### Scope (In/Out)
- In:
  - **Three-way the arming predicate** in `scripts/sprint_queue.py` instead of two-way: `^running\b` -> **armed**; an explicit **terminal whitelist** (`planning|paused|complete|completed|done|aborted|cancelled`) -> **not armed**; **everything else** (an unrecognised value, or no matching `Status:` field anywhere) -> a **new non-escalating state** that is emitted in `roster_boundary` and warned on stderr but **does not change the exit code**, so ISSUE-078's AC-3 ("no over-firing on non-running states") still holds while the false `not-running` attestation disappears. The predicate's seam changes from `bool` to a tri-state; keep `sprint_status_is_running` as a thin wrapper or retire it, updating its tests either way.
  - **A structural-ambiguity state** (`indeterminate`/`unparseable`) with `checked: true, accepted: false` -> **exit 3**, emitted whenever the document has **zero or more-than-one** exactly-`## Meta` headings, contains a character from `_AMBIGUOUS_LINE_SEPARATORS`, or has a `## `-prefixed line **inside** the located window. The separator test must be evaluated **before** the `hits`-non-empty branch, so the defence is reachable on the absent-field path.
  - **Make `_meta_section_bounds` fence-aware** by locating headings on `_unfenced(lines)` while still indexing into the raw `lines` — reusing the in-module remedy (`_unfenced`, ISSUE-076) rather than forking a second fence guard.
  - **Widen the detection alphabets** (detection broad, acceptance narrow): ordered-list bullets (`1.` / `1)`), bracketed field names (`- [Status]:`), the field names `Sprint Status` / `Sprint-Status` / `State`, and the value wrappers and invisible prefixes listed in provenance item (5) added to `_SPRINT_VALUE_DECORATION`. Re-measure linearity after widening (see AC-7).
  - **Record the mapping decision for "a `## Meta` with no `Status:` field at all"** — ISSUE-078's AC-3 maps it to `not-running`; under the three-way scheme it is arguably the new "checked nothing" state. Choose explicitly, pin the chosen mapping **by equality**, and keep that input's exit code unchanged either way.
  - **Name every new `state` value in `skills/sprint/SKILL.md.tmpl` step 4f** with its exit class and operator action, and regenerate with `python3 scripts/gen_skills.py` (never hand-edit the generated `skills/sprint/SKILL.md`). Extend the test vocabulary sets `_ROSTER_BOUNDARY_STATES` / `_ROSTER_BOUNDARY_KEYS` / `NOT_RUNNING_BOUNDARY` (`tests/test_sprint_queue_watermark.py:2393-2403`).
  - **Replace the two fail-OPEN-direction pins with their inverses** (finding L7): `tests/test_sprint_queue_watermark.py:2887` and `TestRunningStatusScopingResidual` (`:3178`).
  - Optionally one caution line next to `agents/team-lead.md:182-207`'s fenced example, noting that the fenced block is illustrative and that the locator now ignores fenced content.
- Out:
  - **Every other finding from the same review — each needs its own carrier and this issue is not it:** the unguarded `--issues` read (`exists()`-then-`read_text()`; a directory / invalid UTF-8 / mode-000 `issues.md` turns exit 3 into an uncaught traceback at exit 1 with no JSON — security 2, code L6, plus the TOCTOU at security 10); the missing `--issues` degradation warning and a `board_ceiling_applied` key (M4, security 5); the `errors`-array position/bound for the refusal message (security 6); the exit-3-masks-exit-1 docstring and skill prose (security 8); the `KIT_SPRINT_DISPATCH_ABOVE_WATERMARK` visibility key (security 9); the non-replayable `rejected`-branch remediation advice (M2); the self-contradicting halt prose at `skills/sprint/SKILL.md:299` and `.tmpl:79` (M3); the `_meta_field_re(name)` factory dedupe (L2); `getattr(args, "issues", None)` (L3); the `docs/troubleshooting.md` exit-3 entry (L5); the GAP-078b record correction (L8); the `gen_skills.py --check` test-docstring typo (L9); and the minimality shrinks (`pinned` key, `checked`/`accepted` derivable from `state`, the duplicated WHY-block).
  - Re-deriving the boundary, changing which ids are dispatchable, the dispatch gate itself, and the opt-in knob.
  - `cmd_next_action`'s output shape — it stays **byte-identical**, and ISSUE-069's AC-6 absent-field fallback is not removed here.
  - `parse_roster_watermark`'s acceptance **rules** beyond the fence-aware window: bounded digits, the clamped range with both ends checked, duplicate-field refusal and ambiguous-separator refusal all stay exactly as ISSUE-069 hardened them.
  - Adding a fourth watermark test module — extend `tests/test_sprint_queue_watermark.py`.

#### Acceptance Criteria (DoD)
- [ ] **Value vocabulary and line shape cannot disarm the guard.** Given the harm-can-fire fixture — roster rows ISSUE-010/011, the boundary that would be in force is ISSUE-011, and **five higher-ID dependency-free Board issues are open in `backlog`** — with the `Roster-Watermark` line **absent**, when `validate --action SHIP --targets ISSUE-010 --issues <fixture>/issues.md` runs on each of the nine measured variants (`active`, `in progress`, `in-flight`, `dispatching`, `2 of 5 running`, `[running]`, `1. Status: running`, `- [Status]: running`, `- Sprint Status: running`), then **every one** is either refused at exit 3 or reported with a `roster_boundary.state` that is **not** `not-running` plus one stderr warning naming the unrecognised value; and **no** variant yields `valid: true` together with `state: "not-running"`; and given a 10 000-character `Status:` value containing non-printables, when the same leg runs, then the stderr echo is bounded (`_truncate_value`-shaped, <= ~40 chars + elision) and total stdout stays under 2 000 bytes.
- [ ] **The terminal vocabulary is explicit and ISSUE-078's AC-3 matrix still passes.** Given the four ISSUE-078 AC-3 inputs (`Status: planning`, `Status: complete`, a `## Meta` with no `Status:` field, and no `docs/sprint_state.md` on disk) plus `paused`, `completed`, `done`, `aborted`, `cancelled`, when `validate` runs on each, then the **exit code and `valid`** are identical to today's for that input, none is refused, and the full `roster_boundary` dict is asserted **by equality** against an explicit literal (the recorded mapping, including whichever state the no-`Status:`-field case was decided to carry); and given `next-action` on the same bytes, then its stdout and exit code are **byte-identical** to ISSUE-069's AC-6 fallback as pinned by `test_ac4_next_action_output_is_byte_identical_to_the_issue_069_fallback`, and `"roster_boundary"` is still absent from that output.
- [ ] **Structural ambiguity is refused, not silently passed.** Given a `Status: running` sprint_state on the harm-can-fire fixture with the field absent and exactly one of: zero exactly-`## Meta` headings, two or more such headings, any `_AMBIGUOUS_LINE_SEPARATORS` character anywhere in the document, or a `## `-prefixed line inside the located window — when `validate` runs, then exit is **3** and `roster_boundary` equals an explicit literal with `checked: true`, `accepted: false` and the new structural `state`, with the cause named in `detail`; and given the duplicate-`## Meta` case where the **first** block says `paused` and the second says `running`, then it is still refused (first-match-wins can no longer disarm the control).
- [ ] **The U+2028 defence is reached on the absent-field path.** Given a file whose `## Meta` is byte-identical to the live `docs/sprint_state.md` except that one Meta line carries an ambiguous separator followed by `## ` — one fixture each for U+2028, U+2029, U+0085 (NEL), U+000B (VT), U+000C (FF), U+001C (FS) — and whose `Roster-Watermark` line is absent, when `validate` runs, then each of the six is refused at exit 3 with the ambiguous-separator cause named; and given the separator check moved back behind the `hits`-non-empty branch, when the matrix re-runs, then all six fail — pinning that the defence is **reached** on the absent path rather than merely present in the module.
- [ ] **A fenced `## Meta` cannot supply the live boundary, asserted in both directions.** Given a sprint_state whose live `## Meta` carries `Status: running` and **no** `Roster-Watermark`, preceded by a triple-backtick `markdown` fence containing a complete `## Meta` example carrying `- Roster-Watermark: ISSUE-079` (the shape `agents/team-lead.md:182-207` teaches), when `validate` and `next-action` both run on **the same bytes**, then neither leg honours the fenced value — `validate` reports the boundary as absent/refused and `next-action`'s `reason` reports it as absent too, so the two legs **agree**; and given the mirror fixture whose live `## Meta` carries an accepted `- Roster-Watermark: ISSUE-011` while the fence carries a different id, then both legs report ISSUE-011 and `validate` exits 0 — so the fence guard did not also break acceptance of a real boundary; and given a `Roster-Watermark` that exists **only** inside a fence, then it is refused as outside `## Meta` (fail-closed-er, announced).
- [ ] **The detection alphabets no longer have the measured gaps, and did not start over-firing.** Given the field lines `- Sprint Status: running`, `- Sprint-Status: running`, `- State: running`, `1. Status: running`, `- [Status]: running` and the values `"running"`, `(running)`, `[running]`, `<running>`, `U+200E running`, `U+2060 running`, `U+FEFF running`, `U+3000 running` (each prefix attached with no space), when the arming predicate runs on each, then each **arms**; and given the existing `NOT_RUNNING_LINES` set plus `not running`, `runnings`, the prose line `The sprint Status: running right now` and the table row `| ISSUE-011 | running | ... |`, when the predicate runs on each, then **none** arms — the line-anchored contract survives the widening.
- [ ] **The complexity class is re-established, not inherited.** Given that the arming predicate now scans the whole document and both character classes were widened, when a line of 80 000 spaces, a line of 80 000 dashes, a line of 80 000 mixed decoration characters, a 5 MB single line, a document of 200 000 `## Meta` sections and a Meta block with 200 000 `Status:` lines are each fed through the predicate, then each completes in under 1 s with linear scaling in every dimension, and the measurement is **recorded in this PR** rather than cited from the ISSUE-078 review — per "Widening a regex scan's window (line -> whole file) changes its complexity class — re-bound unbounded negated classes".
- [ ] **The new states have a consumer, and no surviving test pins the open side.** Given `skills/sprint/SKILL.md.tmpl` step 4f, when it is read, then it enumerates **every** value `roster_boundary.state` can take — including each state this issue adds — with that state's exit class and the operator action, and the generated `skills/sprint/SKILL.md` matches its `.tmpl` under `python3 scripts/gen_skills.py --dry-run`; and given any new state removed from the engine output, when the guard test runs, then it fails; and given `tests/test_sprint_queue_watermark.py:2887` and `TestRunningStatusScopingResidual`, when the diff is read, then each has been **replaced by its inverse pin** (the same input asserted refused / non-`not-running`) rather than deleted, and a guard asserts that no surviving assertion claims a fail-OPEN direction as a desired property (finding L7).
- [ ] **Mutation requirement, both directions.** Given the mutants (i) terminal whitelist widened to match everything, (ii) the new non-escalating state's emission or stderr warning removed, (iii) the structural state's exit downgraded from 3 to 0, (iv) the separator check moved behind the `hits`-non-empty branch, (v) `_unfenced` dropped from `_meta_section_bounds`, (vi) the widened field-name/value classes reverted to their ISSUE-078 form, and (vii) the fence guard over-applied so that a real `## Meta` followed later by a fence stops being located — when the matrix re-runs under `PYTHONDONTWRITEBYTECODE=1` with pristine state restored and sha-verified between mutants, then **each** mutant kills at least one test above, and the harness is validated with one **known-killing** mutant **before** any `SURVIVED` verdict is trusted.

#### Implementation Notes
- Provenance: `docs/.review/code-review.md` findings **M1** and **L7**, and `docs/.review/security-review.md` findings **1** (residual half), **3**, **4** and **7**, from the ISSUE-078 worktree. Both reviewers reproduced their claims with commands; the 13 heading-location variants were closed in review, so **do not re-litigate them** — but **re-measure the 23-variant matrix against merged `main` first**, because the issue's premise is a measurement and a premise that is not re-checked is how ISSUE-067's corrected premise happened.
- Files: `scripts/sprint_queue.py` — `sprint_status_is_running` (`:818`), `_SPRINT_RUNNING_VALUE_RE` (`:810`), `_SPRINT_STATUS_FIELD_RE` (`:800`), `_SPRINT_VALUE_DECORATION` (`:815`), `check_roster_boundary` (`:863`), `_meta_section_bounds` (`:586`), `_AMBIGUOUS_LINE_SEPARATORS` (`:574`), reusing `_unfenced` (`:122`); `skills/sprint/SKILL.md.tmpl` step 4f (regenerate with `python3 scripts/gen_skills.py`, never hand-edit the generated file — and the AUTO-GEN header stays **below** the frontmatter per ISSUE-035's byte-0 rule); `tests/test_sprint_queue_watermark.py` (extend; do **not** add a fourth watermark module); possibly `agents/team-lead.md:182-207`.
- **The scope hazard, stated rather than discovered in review:** making `_meta_section_bounds` fence-aware changes `parse_roster_watermark`'s **acceptance surface**, which ISSUE-078's Scope-Out forbade touching. This issue is where that change becomes legitimate — so it needs **both-direction tests** and a both-direction mutant (AC-5, AC-9 mutant (vii)): per "Hand-rolled parsers that claim to mirror an oracle must match its edge-case behavior", a guard that mirrors `_unfenced` must match the oracle's edge cases **and** its intended boundary, and the absence-guard must be mutation-tested in the direction where it wrongly **excludes** a real `## Meta`, not only where it correctly excludes a fenced one.
- The ratchet lesson applies in its mirrored form: the guard's arming is derived from `Status:`, the one field `agents/team-lead.md:210` and `skills/sprint/SKILL.md:244` license its own mutator to rewrite. Resolve the module's internal incoherence while you are there — the comment at `:790-799` already argues detection must be broad because a miss is the fail-OPEN direction; the value match three lines later contradicts it.
- The untrusted-input lesson applies to `docs/sprint_state.md` as written: it is workspace-persisted state rewritten by an LLM on every iteration and read by the gate that authorizes autonomous merge, so **validate on read** — and the two failure conditions are **correlated, not independent**: the same rewrite that drops the boundary line is the one that paraphrases the heading or the status value.
- Counter-evidence rule (ISSUE-069's shipped shape): any new announcement must be **unconditional within its state**, because a conditional announcement is absent exactly in the state it is needed; and any echo of untrusted text goes through `_truncate_value` before it reaches stdout or stderr.
- Every fixture must be one where **the harm can actually fire** — a boundary **below** the Board max with higher-ID dependency-free issues open. A boundary at or above the Board max empties the reported set legitimately and proves nothing; that was ISSUE-069's structural blindness and the suite must not re-run it.
- The remaining ISSUE-078 findings listed under Scope-Out need their own carriers. Per "A deferred finding is only real if it has a durable carrier — a PR body is not one", file them (or confirm they are filed) rather than letting this issue's narration stand in for the filing. Reference this issue by ID in `docs/test_plan.md` alongside its test-case entries.
- Deflation check (PR #92 precedent): if the honest conclusion during implementation is that a given hole cannot be closed without breaking ISSUE-069's AC-6 byte-identity or ISSUE-078's AC-3, record that and **narrow the claim** in `skills/sprint/SKILL.md.tmpl` step 4f and in the `sprint_status_is_running` docstring — whose current residual paragraph understates the hole (finding L1) — rather than shipping a state that announces nothing.

#### Tests
- [ ] Nine-variant value/line-shape matrix on the harm-can-fire fixture -> none reports `not-running` with `valid: true`; each is refused or carries the new state plus a bounded stderr warning.
- [ ] Bounded-echo case: a 10 000-char `Status:` value with non-printables -> stderr echo elided, stdout < 2 000 bytes.
- [ ] Regression matrix for ISSUE-078 AC-3 (`planning` / `complete` / no `Status:` field / missing file) plus the terminal whitelist -> exit code and `valid` unchanged, full `roster_boundary` dict asserted by equality against explicit literals.
- [ ] Byte-identity for ISSUE-069 AC-6: `next-action` stdout + exit code equal to the pinned literal, `"roster_boundary"` absent from that output.
- [ ] Structural-ambiguity matrix: zero `## Meta`, two `## Meta` (first `paused`, second `running`), each of the six ambiguous separators, and a `## ` sibling inside the window -> exit 3 with the cause named.
- [ ] Reachability pin: separator check relocated behind the `hits`-non-empty branch -> all six separator cases fail.
- [ ] Fence matrix, both directions: fenced boundary not honoured and both legs agree on the same bytes; a real boundary with a fence elsewhere still accepted; a fence-only boundary refused as outside `## Meta`.
- [ ] Alphabet matrix: the five field-name/line shapes and the eight value wrappers/invisible prefixes all arm; the existing `NOT_RUNNING_LINES` set plus the prose line and the table row still do not arm.
- [ ] Linearity matrix re-measured after the widening (80k spaces / 80k dashes / 80k decoration / 5 MB line / 200k `## Meta` / 200k `Status:` lines) -> each < 1 s, numbers recorded in the PR.
- [ ] Consumer pin: step 4f in `skills/sprint/SKILL.md.tmpl` enumerates every `state` value with its exit class and operator action; the generated `SKILL.md` matches under `gen_skills.py --dry-run`; removing a state from engine output fails the guard.
- [ ] L7 inverse pins: `:2887` and `TestRunningStatusScopingResidual` replaced by assertions in the fail-CLOSED direction, plus a guard that no surviving assertion pins a fail-OPEN direction as desired.
- [ ] Mutation matrix over mutants (i)-(vii) under `PYTHONDONTWRITEBYTECODE=1`, harness validated with a known-killing mutant first, pristine state sha-verified between mutants.

#### Rollback
`git revert` — the change is one tri-state predicate, two widened character classes, one structural-ambiguity branch, one `_unfenced` call inside `_meta_section_bounds`, the new `state` values in the `roster_boundary` dict, and one block of step 4f text. Regenerate skills afterwards (`python3 scripts/gen_skills.py`) so `skills/sprint/SKILL.md` matches its `.tmpl`, and restore the test vocabulary sets with it. A revert **re-opens all twelve fail-open classes above** and, specifically, makes a fenced `## Meta` example able to supply the live boundary again, so if a sprint is in flight when you revert, re-check by hand that its `## Meta` carries exactly one heading, no ambiguous separator, and a canonical `- Roster-Watermark: ISSUE-NNN` line before resuming autonomous dispatch. Because the revert also removes `state` values that step 4f names, revert the skill text **together with** the engine change so no documented state is unreachable; and note that reverting does not restore any previously deleted test — the L7 inverse pins must be reverted as a pair with the predicate they pin, or the suite will assert the hardened direction against unhardened code.

---

---

### ISSUE-081: Require a disarm-direction test and a composite end-to-end pin for any PR that adds a gate

> **OUTCOME — DROPPED 2026-10-31, superseded by ISSUE-088.** Four review cycles: one killed by infra, three substantive FAILs. The 2026-10-25 independent re-review confirmed the final FAIL on stronger grounds and corrected the diagnosis — **the cause is recall, not the tier.** Re-derived per instance, the blocking half fires on **0 of 6** of the historical instances that motivated this issue, and five of those six misses are *detection*: `if … continue` and refusal-by-line-omission are absent from `REFUSAL_PATTERNS`. The six additional disarms that pass found all live in the **attribution** layer, downstream of a detection step that already misses, and two of them fabricate *blocking* findings on honest PRs today. Closing every remaining disarm therefore moves 0 of 6 to 0 of 6, which is why this is dropped rather than reworked a fifth time.
>
> **Not wasted.** Two things were judged the branch's real product and are carried by ISSUE-088: the honest disclosure discipline of SPEC-081 decisions 7 and 8 plus the user-facing `/review` text, and the **detection half as an input to a human obligation**. The re-review's clarification makes the hand-off clean — a mechanism that gives a human the list of gates a PR adds needs **detection only, not attribution**, so attribution's disarms do not transfer as defects: "which test carries this gate's refusal" becomes a declaration a person makes rather than a string the engine guesses.
>
> **Where the record lives.** `docs/specs/SPEC-081.md` is on main at Status `superseded`, carrying the per-instance table, the six attribution disarms, and a correction of its own Option C comparator (it claimed "4 of 4 measured instances are gate-detected"; measured values are 1 of 4 at implement tip and 2 of 4 on full merged diffs — left in place and marked wrong rather than quietly repaired). PR #137 is closed unmerged and its branch is retained until ISSUE-088 has lifted what it needs. Findings against code that will never merge were deliberately **not** filed as issues — that is the record-only trap; the transferable lessons went to native-memory review lessons instead.

> Learning-loop escalation filed by the orchestrator 2026-10-11, at the request of the ISSUE-078 review phase, which recorded the native-memory lesson but flagged the preventive issue as owed. The pattern **"a newly added defence fails OPEN"** has now been observed **four** times at High severity across consecutive sprints — **Frequency 4** since the ISSUE-072 review — which clears the Frequency >= 3 + Critical/High bar the kit's own escalation rule sets, and which has kept recurring *after* this issue was filed:
>
> 1. **ISSUE-076 / PR #128** — *both* of the PR's new defences failed open. A roster row the tightened parser newly excluded was not treated as absent but re-materialised as fresh backlog work, resetting `attempts` to 0 (defeating escalation) and emptying `in_flight` (defeating ISSUE-068's anti-starvation guard); measured `SHIP ISSUE-200` -> `PIPELINE ISSUE-200` at exit 0 with empty stderr. Separately, no fence guard existed, so a fenced heading won the section and dispatched `PIPELINE ISSUE-999`.
> 2. **ISSUE-078 / PR #133** — the new arming guard returned exit 0 / `valid: true` / `state: "not-running"` for **22 of 23 inputs that literally contain the line `- Status: running`**, while `next-action` on the same bytes returned `PIPELINE` on three out-of-scope issues. Reached independently three ways by two reviewers.
> 3. **ISSUE-068 / PR #121** (the origin of the class) — the visibility control re-hid what it surfaced, and `next-action` returned a bare `DONE` on the issue's own motivating case.
> 4. **ISSUE-072 / PR #135** — the **sharpest instance yet**: the defences that failed open were **the guard tests written in that very PR to enforce grant hygiene**, in a PR whose whole subject is "a grant must map to a real call site". Two measured evasions, each leaving **all 41 tests GREEN**: (i) a YAML **flow-sequence** grant `tools: [Read, Glob, Grep, Write, Edit, Skill]` on a non-review-path agent was invisible to the no-symmetry-grant guard; (ii) a **scoped** grant `SlashCommand(/code-review)` was invisible to the refuted-token guard, because membership was tested on the **whole entry** rather than on the bare tool name — and `Tool(scope)` is a real Claude Code grant form, not a hypothetical.
>
> The common shape is not a coding mistake, it is a **missing test direction**. Every one of these PRs tested that its gate *fires* on the defect it was built for (the arm direction) and shipped without a test that the gate *cannot be disarmed* (the disarm direction) or that it holds **end-to-end through the real consumer** rather than only at the helper it was unit-tested against. The ISSUE-078 case is the sharpest: the helper was correct in isolation and the consumer disagreed with it on the same bytes.
>
> <!-- ISSUE-081 AMENDED 2026-10-11 -->
> **The new sub-pattern, named by observation 4: the defence was defeated by RE-TYPING an existing oracle instead of importing it.** The suite already owned `_split_tools` in `tests/test_registry_lock_contract.py`, which does `raw.strip().strip("[]")` (so a YAML flow sequence is handled) and clamps paren depth with `depth = max(depth - 1, 0)` (so a scoped `Tool(scope)` grant is handled). PR #135's new `_tool_grants` was **re-typed from it** and dropped both behaviours — which is why evasions (i) and (ii) above are the *same* omission surfacing twice. This is the **hand-rolled-parser** lesson and the **fail-open** lesson intersecting: when a guard re-implements an oracle the project already owns, it inherits none of that oracle's edge cases and fails open silently, with a GREEN suite as its only feedback. (ISSUE-078 remains the sharpest *helper/consumer* disagreement; observation 4 is the sharpest *self-defeat*.) The preventive rule this suggests is cheap and **different** from the disarm-direction requirement the ACs already carry: **a new guard must import the project's existing splitter/parser rather than re-type it, and the review must check a gate-adding diff for a duplicated oracle.** Recorded here as evidence, not as a new AC — the SPEC this issue requires is where it becomes a requirement or is explicitly declined.
>
> `/review` already carries the minimality axis and the learning-extraction step, and `scripts/verify_checkpoint.py` already gates review phases — so the prevention belongs in the review contract, mechanically, not as prose advice a future reviewer may or may not recall.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-081.md
- PRD-Ref: none (kit self-development; learning-loop escalation per the ISSUE-033 native-memory review-lessons rule, Frequency >= 3 + High; instance carriers ISSUE-080, GAP-076*, GAP-078h..p)
- Priority: P1
- Estimate: 1d
- Status: drop
- Owner:
- Branch: issue/ISSUE-081-gate-evidence
- GH-Issue: 136
- PR: https://github.com/pillip/claude-dev-kit/pull/137
- Depends-On: none

#### Goal
A PR that adds or tightens a gate cannot pass `/review` without evidence in both directions — that the gate fires on its target defect AND that it cannot be disarmed — plus one composite pin exercising the gate through its real consumer, so the three-sprint fail-open pattern stops recurring instead of being re-found per sprint.

#### Scope (In/Out)
- In:
  - SPEC first: decide the enforcement seam. The candidates are a `/review` contract clause checked by a review-phase checkpoint, a `verify_checkpoint.py` review phase that detects gate-adding diffs and requires the paired evidence, or a reviewer-prompt obligation. The SPEC must argue why the chosen seam is not itself prose-only — that is this issue's whole point.
  - A definition of "adds a gate" precise enough to act on: a diff that introduces or tightens a predicate whose false branch blocks, refuses, or withholds dispatch. Err toward over-detection with an explicit opt-out that must be justified in the PR body, rather than under-detection.
  - The disarm-direction requirement: for each new gate, at least one test asserting the gate still refuses under adversarial-but-plausible input variation (value vocabulary, line shape, encoding, placement, fencing, duplication).
  - The composite requirement: at least one test that drives the gate through its real consumer end to end, not only the helper under test — the ISSUE-078 helper/consumer disagreement is the motivating case.
  - Backfill is OUT, but the SPEC should record which already-shipped gates lack the paired evidence so a later issue can carry it.
- Out:
  - Rewriting the existing gate implementations (ISSUE-080 owns the current instance).
  - Any change to the minimality axis, the severity rubric, or the learning-extraction step beyond adding this obligation.
  - A general-purpose mutation-testing framework — the requirement is evidence per gate, not a new harness.

#### Acceptance Criteria (DoD)
- [ ] Given a PR diff that adds a gate with only arm-direction tests, when `/review` runs, then the missing disarm-direction evidence is reported as a blocking finding naming the specific gate — verified by replaying ISSUE-078's pre-fix diff as a fixture and asserting the finding appears.
- [ ] Given the same replay, when the composite requirement is evaluated, then the helper/consumer disagreement ISSUE-078 exhibited is surfaced — a gate correct in isolation and wrong through its consumer must not pass.
- [ ] Given a PR diff that adds no gate, when `/review` runs, then no new obligation is imposed and the review output is unchanged from today (no false-positive tax on ordinary PRs; pin this with an existing non-gate PR diff as a fixture).
- [ ] Given a PR that adds a gate WITH both directions evidenced, when `/review` runs, then it passes without the finding — the requirement is satisfiable, asserted on ISSUE-078's post-fix diff, which does carry 14/14 variant coverage.
- [ ] Given the enforcement mechanism itself, when its own disarm direction is tested, then it cannot be silently bypassed — this issue's gate is subject to its own rule, and that test must exist (mutation-pinned in both directions).

#### Implementation Notes
- The native-memory lesson is already recorded and auto-recalls into future reviews; that is the ISSUE-033 mechanism and it is necessary but demonstrably not sufficient — the pattern recurred twice *after* the lesson family existed. This issue is the mechanical half.
- Prefer detection over the diff to self-attestation in the PR body: the three instances all had conscientious PR bodies and still shipped the hole.
- Review lesson 12 is the adjacent prior art ("pin gate call-site POSITION, not just presence") and ISSUE-060's review found that one by hand — the same argument applies: position, arming, and disarming are all properties a gate-adding diff should have to evidence.
- Note the self-reference: by AC-5 this issue adds a gate, so it must evidence its own disarm direction. Do not treat that as a curiosity — it is the cheapest available test of whether the mechanism is real.
- **SPEC decision point from observation 4 (the duplicated oracle).** None of AC-1..AC-5 covers the re-typed-oracle sub-pattern: they require a disarm direction and a composite pin, not that a new guard reuse an oracle the project already owns. The SPEC must either adopt the rule — a new guard imports the existing splitter/parser (today: `_split_tools` in `tests/test_registry_lock_contract.py`), and the review checks a gate-adding diff for a duplicated oracle — or record why it declines. Decide it in the SPEC; leaving it as narration is the failure mode this whole issue exists to stop.

#### Tests
- [ ] Fixture replay of ISSUE-078's pre-fix diff: blocking finding present, naming the gate.
- [ ] Fixture replay of ISSUE-078's post-fix diff: no finding (satisfiable requirement).
- [ ] Non-gate PR diff fixture: output byte-identical to today (no false-positive tax).
- [ ] Self-application: the enforcement mechanism's own disarm test, mutation-pinned in both directions.

#### Rollback
`git revert` — the obligation is additive to the review contract and imposes nothing on non-gate PRs, so reverting restores today's review behaviour and leaves the native-memory lesson as the only (insufficient) prevention, which is the pre-issue state.

---

### ISSUE-082: Re-probe the `Skill` grant after a session restart and plugin update — close ISSUE-072's AC-2 with a live run or record the non-materialisation

> ISSUE-072 ship-time deferral, filed as the durable carrier its AC-2 requires (review lesson "A deferred finding is only real if it has a durable carrier — a PR body is not one"). ISSUE-072 grants the `Skill` tool on the kit's review path; its **AC-2** demands that the grant's effect be "evidenced by a **live run** recorded in the PR" — `review_context.decide` returning `delegated` from inside a real Task sub-agent review, with runtime findings reaching `synthesize_review_notes.py`. That clause is **not satisfiable in the session that ships ISSUE-072**, for two independently measured reasons recorded in `docs/sprint_state.md` under `## ISSUE-072 Capability Probe Evidence` (finding 5): **(a) the agent registry is frozen at session start** — a project-level probe agent written to `.claude/agents/` mid-session was rejected with `Agent type not found`, so a `tools:` edit cannot take effect until a restart; and **(b) the live kit agents are served from the installed plugin cache at version 0.5.0** (`~/.claude/plugins/cache/claude-dev-kit/claude-dev-kit/0.5.0`, gitCommitSha 6140284) while this repo is at **0.7.0**, so an edit to `agents/reviewer.md` on main does not reach a running session at all until the plugin is updated. ISSUE-072 therefore ships with AC-2's box **honestly unchecked** — the way ISSUE-068's and ISSUE-066's unmet ACs were handled — and this issue is what makes that deferral real instead of a PR-body promise.
>
> **The second measured premise: a grant does not imply provisioning.** `Glob` and `Grep` are granted in BOTH `agents/reviewer.md` (`tools: Read, Glob, Grep, Edit, Bash, Write`) and `agents/team-lead.md` (`tools: Read, Glob, Grep, Write, Edit, Bash, Task`) and were provisioned in **neither** — now **three** independent observations on CC 2.1.224 (probe-evidence finding 4 records two, one of them first-hand; the third was self-reported by a sub-agent whose inline prose toolset contract named them). So the `Skill` grant's materialisation is **UNVERIFIED** until re-probed, and this issue is that re-probe. Folded in: **an inline prose toolset contract is unenforceable when the named tools are not provisioned** — the sub-agent does not fail, it silently falls back to whatever IS provisioned. That is the ISSUE-072 defect class one level up: a contract naming a tool nothing supplies, except here the contract is prose in a prompt rather than frontmatter.
>
> **Why `Manual: true`.** This issue **cannot** be executed by an autonomous sprint iteration in the same session that ships ISSUE-072. It requires a session **restart** AND a **plugin update** to a version carrying the grant (0.7.0+) before the measurement means anything. Dispatched into the wrong context it produces a **false negative** — recording "not provisioned" against a 0.5.0 cache that never carried the grant, which would retroactively re-confound the SPEC-066 conclusion the probe just refuted. The flag is the guard; the reason is stated here so a future reader does not helpfully clear it.
>
> <!-- ISSUE-082 AMENDED 2026-10-11 -->
> **Post-review correction (2026-10-11, the ISSUE-072 review).** Three premises above were overtaken by measurement during the ISSUE-072 review. They are corrected here rather than deleted, so the reasoning trail survives.
>
> 1. **`Skill` is granted on `agents/team-lead.md` ONLY.** The ISSUE-072 review **removed** `Skill` from `agents/reviewer.md`: that agent provably never executes `/review` step 3.1 — it is invoked with a pre-decided `--dimension` — so the grant there was a symmetry grant this issue's own Scope In forbids and ISSUE-072's AC-4 call-site requirement rejects. Team-lead ratified the removal. `claude-dev-kit:reviewer` is therefore the **ungranted control** in this re-probe, not a second positive sample, which makes the measurement two-sided instead of two positive readings. Where the paragraphs above name `agents/reviewer.md` as a grant carrier, read `agents/team-lead.md`.
> 2. **An observed OUTCOME outranks a self-reported tool list.** A sub-agent narrating "I can see `Skill`" is a **narration** — exactly the evidence class the matrix row ISSUE-072 shipped declares **unreliable**. The ISSUE-072 review's own run is the existence proof that an outcome is available instead: it reported `Skill` present **and then actually invoked the runtime skills**, so the invocation succeeded or failed observably. AC-2 and AC-3 below are therefore written outcome-first, with the self-described tool list demoted to corroborating detail. Do not "simplify" them back to a tool-list report.
> 3. **The non-materialisation signal is NON-DISTINGUISHING (GAP-072b).** The review traced `review_degraded_path_used` / reason `context-unreachable` through its real consumer and established that it **cannot** separate "no grant" from "granted but not provisioned" — both produce a byte-identical `degraded` / `context-unreachable` outcome — and that `scripts/review_context.py`'s `_emit_event` is a documented **silent no-op** when `KIT_RUN_ID` is unset (measured UNSET in the ISSUE-072 session) or when `.claude/runs` is absent, so a default run emits nothing at all. AC-3 is amended to record that honestly. Consequence for the record: the `PRD-Ref` field's "Secondary" gloss — that the degraded path's `context-unreachable` telemetry **is** the required counter-evidence — is **overtaken by this correction** and is not true. That field is left exactly as filed (field edits are out of this amendment's scope); **AC-3 is authoritative**, and a replacement mechanism needs its own issue rather than an invention here.

- Track: platform
- UI: false
- Platform: web
- Manual: true
- Spec-Required: false
- Spec: docs/specs/SPEC-066.md (existing — this issue records the measurement its `## Open Questions` is owed; no new spec: a re-probe is not a design)
- PRD-Ref: none (kit self-development; ISSUE-072 AC-2 ship-time deferral; the ISSUE-014 "verify in the feature matrix before relying" rule. Native-memory review lessons: "A deferred finding is only real if it has a durable carrier — a PR body is not one" (this issue IS the carrier) and "allowed-tools grants in skill frontmatter must map to actual call sites" (applied in its third direction: a grant that maps to a call site but is never provisioned). Secondary: "A control whose legitimate quiet output is identical to its defeated output must emit counter-evidence" — the degraded path's `context-unreachable` telemetry is that counter-evidence — native memory review-lessons.md)
- Priority: P1
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-072

#### Goal
`docs/cc_feature_matrix.md`'s sub-agent skill-invocation row states, from a post-restart post-plugin-update measurement, whether the `Skill` grant ISSUE-072 added is **actually provisioned** inside the one review-path sub-agent that carries it (`claude-dev-kit:team-lead`), measured against `claude-dev-kit:reviewer` as the **ungranted control** — and ISSUE-072's AC-2 is either closed by a live `delegated` run whose primary evidence is an **observed** `/code-review` invocation, or carries a recorded non-materialisation whose signal is explicitly marked **non-distinguishing** (GAP-072b).

#### Scope (In/Out)
- In:
  - **The re-probe, two-sided**, run from inside a `claude-dev-kit:team-lead` Task sub-agent (the **granted** probe) and from inside a `claude-dev-kit:reviewer` Task sub-agent (the **ungranted control**, which must observe `Skill` **absent** — the negative half of the measurement), each recording an **observed outcome** as its primary evidence (one real `/code-review` invocation that either completes or errors), with its own self-described tool list verbatim as **corroborating detail only**, plus the `claude --version` output and the date.
  - **Updating the existing matrix row in place** — the row ISSUE-072 added for "skill / slash-command invocation from Task sub-agent context". Its verification note is amended; a **second row is not appended**.
  - **Branch A (provisioned):** the live `/review` run inside a Task sub-agent, and checking ISSUE-072's AC-2 box retroactively in `issues.md` with the evidence referenced by commit sha (under the registry lock, via `scripts/registry_edit.sh`).
  - **Branch B (granted but not provisioned):** recording the observable signal — `review_context.decide` yielding `degraded` / `context-unreachable` — in the matrix row and in SPEC-066's `## Open Questions`, plus an explicit recorded decision on whether the now-known-inert grant stays or is removed.
  - **A both-directions shape guard** on the matrix row (Status + `local` note naming a probe and a date), so the row cannot be silently downgraded — **replacing**, not augmenting, GAP-072d's phrasing lint over that same row (see Implementation Notes).
  - **Re-measuring `Glob`/`Grep`** in the same probe, since the granted-but-unprovisioned pair is the reason this re-probe exists at all.
  - Correcting `scripts/review_context.py`'s `--invocation-tools` help text, which still names `SlashCommand` (the token probe finding 3 refuted), **if** ISSUE-072 did not already.
- Out:
  - **Re-deriving ISSUE-072's probe findings.** The 7 findings and the 3-row context table in `docs/sprint_state.md` are the primary input, treated as given. This issue re-probes exactly one thing: did the grant materialise.
  - Granting `Skill` to any agent outside the review path; changing review dimensions, the synthesizer contract, or the degraded path (SPEC-019/066 scope stands).
  - Granting `SlashCommand` **to sub-agent `tools:` frontmatter, on the measured evidence** — it does not exist as a tool in any probed **sub-task** context on 2.1.224, not loaded and not deferred. This is **not** an unqualified prohibition: probe finding 3 declines to claim anything about the **main-session/interactive** path, which was **never probed**, which is why ISSUE-072 deliberately **keeps** `SlashCommand` in `skills/review/SKILL.md`'s `allowed-tools` and why its review further amended step 3.1 to accept a `SlashCommand` tool where one exists. The main-session status is **unmeasured** and is folded into this probe rather than settled by this exclusion.
  - Making the kit's own `disable-model-invocation: true` pipeline skills invokable. `claude-dev-kit:review`, `:implement` and `:ship` are **absent** from an unrestricted sub-agent's `Skill` listing by design (probe finding 6) — do not expect them to appear and do not file their absence as a defect here.
  - Performing the plugin update and the session restart as sprint work — that human action is what `Manual: true` names.
  - The research delegation path (/brainstorm, /bizanalysis) — it follows whatever this measurement establishes, later.

#### Acceptance Criteria (DoD)
- [ ] **The re-probe is two-sided — one granted probe, one ungranted control — and lands in the row ISSUE-072 created rather than a second row.** Given a session **restarted** after the installed `claude-dev-kit` plugin has been updated to a version whose `agents/team-lead.md` carries ISSUE-072's `Skill` grant and whose `agents/reviewer.md` deliberately does **not** (both confirmed by reading the **resolved plugin-cache** agent definitions, not the repo working tree), when a probe runs from inside a `claude-dev-kit:team-lead` sub-agent as the **granted** probe and from inside a `claude-dev-kit:reviewer` sub-agent as the **ungranted control**, then `docs/cc_feature_matrix.md`'s sub-agent skill-invocation row records, per context, the observed invocation outcome and the self-described tool list **verbatim**, the `claude --version` string and the ISO date; the control context records `Skill` **absent** — the negative half of the measurement, without which a positive reading in `team-lead` cannot be attributed to the grant rather than to the runtime; and the matrix's total row count is **unchanged** from ISSUE-072's.
- [ ] **If `Skill` IS provisioned, ISSUE-072's AC-2 closes on an observed OUTCOME, not on a narration.** Given the granted `claude-dev-kit:team-lead` probe context from AC-1, when the probe **actually invokes** the runtime skill — one real `/code-review` call issued through the `Skill` tool, whose result is observably either a completed review or a runtime error such as `No such tool available`, then that **invocation outcome** is what the matrix row records as the primary evidence of provisioning, and the sub-agent's self-described tool list is recorded beside it as corroborating detail **explicitly labelled the weaker evidence class**; and given the invocation succeeded, when `python3 scripts/review_context.py decide` runs for that review, then it returns `path: delegated` for both dimensions, the runtime skill's findings reach `synthesize_review_notes.py` and appear in the generated review notes, **no** `review_degraded_path_used` event is appended for that run, and ISSUE-072's AC-2 checkbox is checked retroactively with the evidence referenced by commit sha. The reason is recorded inline so a future reader does not "helpfully" revert it: a self-reported tool list is the narration class the matrix row ISSUE-072 shipped declares **unreliable**, and the ISSUE-072 review's own run proved an outcome is obtainable instead.
- [ ] **If `Skill` is granted but NOT provisioned, the signal is recorded as NON-DISTINGUISHING, and the telemetry may not be written at all.** Given the re-probe shows `Skill` absent from the **granted** `claude-dev-kit:team-lead` context (AC-2's `/code-review` invocation returning a runtime error instead of a review), when that context runs `/review` and `review_context.py decide --invocation-tools absent` is evaluated, then it yields `path: degraded` with reason exactly **`context-unreachable`** for both dimensions — **not** `capability-absent`, because `scripts/has_skill.py` exits 2 (indeterminate) for `code-review` and `security-review`; and given the **ungranted** `claude-dev-kit:reviewer` control on the same run, when its outcome is compared with the granted context's, then the two are **indistinguishable** (byte-identical `degraded` / `context-unreachable`), so "no grant" and "granted but not provisioned" are **not** separable by this outcome, and the matrix row plus SPEC-066's `## Open Questions` record it as **GAP-072b: a non-distinguishing signal** — explicitly **not** as "the existing detection mechanism for a non-materialised grant"; and given a default run with `KIT_RUN_ID` unset (measured UNSET in the ISSUE-072 session) or no `.claude/runs` directory, when the degraded decision is taken, then `review_context.py`'s `_emit_event` is a documented **silent no-op** and **zero** `review_degraded_path_used` events exist, so the honest record is that a default run carries no signal at all. **No replacement mechanism is specified here:** no ISSUE-082 criterion names one, and inventing one in this issue is exactly the trap ISSUE-079 was filed for — GAP-072b needs its own carrier.
- [ ] **The matrix row cannot be silently downgraded, asserted in both directions.** Given `docs/cc_feature_matrix.md` with the row present and complete, when the shape guard runs, then it **passes** — so the guard is satisfiable; and given the row mutated one way at a time (Status cell emptied, the `local` verification level removed, the probe name removed from the note, the date removed from the note), when the guard runs on each, then **each** mutation fails it — so the guard pins the row's shape rather than merely its existence.
- [ ] **The granted-but-unprovisioned pair is itself re-measured, not treated as noise.** Given the same restarted, plugin-updated session, when the review-path sub-agents report their provisioned tool lists, then the status of `Glob` and `Grep` — granted in both definitions, provisioned in neither across three prior observations — is recorded in the matrix row alongside `Skill`; and given they are **still** unprovisioned, when the row is written, then that is recorded as a measurement with the observation count incremented, because it is the counter-evidence that "granted" does not imply "provisioned" on this runtime.
- [ ] **The inline-prose-contract finding has a recorded verdict.** Given the finding that an inline prose toolset contract is unenforceable when the named tools are not provisioned (the sub-agent silently falls back instead of failing), when this issue closes, then the matrix row or SPEC-066's `## Open Questions` states which direction the runtime actually supports: whether a sub-agent can observe its own provisioned tool list reliably enough for a prose contract to be self-checking, or whether `tools:` frontmatter plus this matrix row is the only enforcement available.
- [ ] **The two grant mechanisms are distinguished: `tools: Skill` versus the `skills:` frontmatter field (GAP-072a).** Given that **no** `skills:` frontmatter key exists anywhere in `agents/` or `skills/` today and the field is named nowhere in ISSUE-072's probe evidence, the matrix row, SPEC-066's appendix or this issue as filed, while matrix row 6 does list `skills` among the frontmatter fields plugin-shipped agents support at verification level **`doc` only**, when the re-probe runs in the granted `claude-dev-kit:team-lead` context, then it records which mechanism actually scopes a sub-agent's skill roster — whether `tools: Skill` alone provisions a populated roster, or whether `skills:` is the field that supplies it; and given `tools: Skill` present with **no** `skills:` field, when the `Skill` tool's own listing is observed, then that listing is recorded verbatim, because an **empty** listing is the materialised-but-inert case — a `Skill` tool that exists and offers nothing, which reads as success while delivering nothing. Adopting `skills:` on the strength of row 6's `doc`-level record **without** probing it would itself violate the ISSUE-014 "verify in the feature matrix before relying" rule this issue exists to enforce, so an unprobed adoption is not an acceptable outcome.

#### Implementation Notes
- **Primary input, do not re-derive it:** `docs/sprint_state.md`, section `## ISSUE-072 Capability Probe Evidence (team-lead, 2026-10-11, CC 2.1.224)` — 7 findings plus a 3-row context table (`general-purpose` unrestricted: `Skill` YES; `claude-dev-kit:reviewer`: NO; `claude-dev-kit:team-lead`: NO). It is the ISSUE-014 artifact and the source for the matrix row.
- **The correct grant token is `Skill`, not `SlashCommand`** (finding 3). `SlashCommand` does not exist as a tool in any probed sub-agent context on 2.1.224 — not loaded, not deferred. `skills/review/SKILL.md`'s existing `allowed-tools: … SlashCommand` is therefore not the usable mechanism from sub-task context (it may still be correct for the main-session path, which was **not** probed — do not overclaim). Granting `SlashCommand` would reproduce the very defect ISSUE-072 fixes.
- **The grant does not re-enable the pipeline skills** (finding 6): `claude-dev-kit:review`/`:implement`/`:ship` are absent from an unrestricted sub-agent's `Skill` listing, consistent with their `disable-model-invocation: true`. Expecting them is a false expectation, not a bug.
- **Verify what you are probing.** Read the resolved plugin-cache agent definition. The 0.5.0-cache-vs-0.7.0-repo gap (finding 5b) is exactly the trap that makes a naive "the grant is in `agents/reviewer.md`" check meaningless.
- **Pin the row's shape, not its derived content.** A test that re-checks the probe's *conclusion* against the live runtime is an issue generator — it will fail on the next CC bump for reasons that are not defects. Assert Status + `local` + a named probe + a date; leave the measurement itself as a record.
- **Shrink the row guard rather than growing it (GAP-072d / GAP-072e, routed here, NOT a refactor).** GAP-072d is ~60 lines of `ROW_REQUIREMENTS` document-phrasing lint over the very row this issue is chartered to amend in place — a record-accuracy test, i.e. an issue generator. GAP-072e is why those phrasing pins do not even buy safety: the row's `Status` cell is pinned for **presence only**, so flipping it to `**supported**` leaves every test green, and a Notes cell rewritten to mean the **opposite** while retaining each whitelisted token also passes. So when this issue amends the row, **shrink that guard to exactly the shape pins the bullet above already prescribes** — exactly-one-row, non-empty Status, `local`, a named probe build, a date — instead of adding more phrasing pins. Do not expand this issue into a general test refactor: the shrink is bounded by the one row it is already editing.
- **Distinguish the two grant mechanisms (GAP-072a — asked for by ISSUE-072's own Implementation Notes, never investigated).** Verified while filing this amendment: **no `skills:` frontmatter key exists anywhere** in `agents/` or `skills/`, and the field is named nowhere in the probe evidence, the matrix row, SPEC-066's appendix, or this issue as originally filed. Matrix row 6 *does* list `skills` among the frontmatter fields plugin-shipped agents support — at verification level **`doc` only**. This bears directly on materialisation: **`tools: Skill` without `skills:` could provision a `Skill` tool with an empty listing — materialised but inert**, which reads as success while delivering nothing. AC-7 is the carrier. Adopting `skills:` off row 6's `doc`-level record without probing it would itself violate the ISSUE-014 rule this issue exists to enforce.
- **Evidence-class rule for this probe: an outcome beats a narration.** Record the result of an actual `/code-review` invocation (a completed review, or a runtime error such as `No such tool available`) as the primary evidence; record the sub-agent's self-described tool list beside it, labelled the weaker class. A tool-list report alone is the evidence class the matrix row declares unreliable, and the ISSUE-072 review's run already proved an outcome is obtainable — so a future "simplification" back to "the sub-agent said `Skill` was present" is a regression, not a cleanup.
- The reason vocabulary is a closed set and the two values are **not** interchangeable: `scripts/review_context.py` documents `probe exit 1 -> capability-absent` and `probe exit 0/2 with tools absent -> context-unreachable`. `has_skill.py` exits 2 for both dimensions today, so the correct recorded reason in branch B is `context-unreachable`.
- Files: `docs/cc_feature_matrix.md` (the ISSUE-072 row — key on the **feature name**, not on a row number, since the number depends on what ISSUE-072 assigned), `docs/specs/SPEC-066.md` `## Open Questions`, `issues.md` (ISSUE-072's AC-2 checkbox — team-lead's mechanical field work under the registry lock), the ISSUE-072 matrix-row guard test, and possibly `scripts/review_context.py`'s `--invocation-tools` help string.
- **If the re-probe cannot run** — plugin not yet updated, or no restart available — the honest outcome is to leave this issue open and **record the blocker**, not to record a negative result. That is the whole reason for `Manual: true`.

#### Tests
- [ ] Row-shape guard, both directions: complete row -> passes; Status emptied / `local` removed / probe name removed / date removed -> each fails.
- [ ] Row-count pin: exactly one matrix row covers sub-agent skill invocation (appending a second row instead of amending the note fails).
- [ ] Branch A: `review_context.py decide --invocation-tools present --issue ISSUE-082` -> `delegated` for both dimensions and zero `review_degraded_path_used` events; the live-run transcript referenced by commit sha.
- [ ] Branch B: `review_context.py decide --invocation-tools absent --issue ISSUE-082` -> `degraded` / `context-unreachable` for both dimensions; with `KIT_RUN_ID` **set** and a `.claude/runs` dir present, exactly one event per dimension — and with `KIT_RUN_ID` **unset**, **zero** events and still exit 0, pinning `_emit_event`'s documented silent no-op. The event is **not** a detection mechanism for a non-materialised grant: the ungranted control run produces the identical `degraded` / `context-unreachable` outcome (GAP-072b).
- [ ] Reason-vocabulary mutation pin: a mutant mapping `absent` to `capability-absent` is killed, and a mutant dropping the reason field entirely is killed.
- [ ] Grant-token guard: no review-path agent frontmatter carries a `SlashCommand` grant (the token the probe refuted), asserted in both directions — adding it fails, the current state passes.

#### Rollback
`git revert` — the deliverables are records (one amended matrix-row note, one SPEC-066 `## Open Questions` entry, one retroactively checked AC-2 box) plus one shape-guard test. **Keep the matrix measurement even on a revert:** it stays true independently of whether the kit chooses to use the grant, and discarding it returns the kit to the unmeasured state ISSUE-014's rule exists to prevent. If branch B recorded a **removal** of the now-known-inert `Skill` grant, revert that decision and its matrix note **as a pair** — reverting the note alone leaves a grant nothing provisions with no record saying so, which is the ISSUE-072 defect class returning silently.

---

### ISSUE-083: Resolve a remote-only branch to its remote tip in the worktree creator — a deleted local ref silently re-roots the worktree onto main

> Found first-hand during **ISSUE-078's ship phase**, before it could cause harm. `bash scripts/wt_setup.sh issue/ISSUE-078-roster-boundary-enforced` was run to re-create a worktree for a branch whose **local** ref had already been deleted by the review phase's cleanup (`scripts/worktree.sh`'s `cmd_remove` ends with an unconditional `git branch -D`), but which still existed on the **remote** carrying the reviewed commits. The wrapper reported success and printed a worktree path — and created the branch from **main's HEAD** instead of from the remote tip, with **no upstream**:
> - local `issue/ISSUE-078-roster-boundary-enforced` = `5e563a4` (identical to `main`)
> - `origin/issue/ISSUE-078-roster-boundary-enforced` = `b2abce4` (the reviewed tip: the implement commit + review fix `d328a6c` + review notes `b2abce4`)
> - `git rev-parse --abbrev-ref <branch>@{upstream}` -> `fatal: no upstream configured`
>
> **Why it matters.** The worktree looks correct and the wrapper does not complain. Committing into it and pushing would have been a non-fast-forward against the reviewed commits — **rejected** in the benign case, **destructive under `--force`** — and any `git diff` or review run against that worktree would silently report the PR's entire content as missing. This is the "a control that does not control" shape in the worktree layer, and it sits on the **normal** path: review-phase cleanup deletes the local branch, then any later phase (ship doc updates, rework, FINALIZE crash recovery) re-creates the worktree. It was caught only because the ship phase happened to diff local against remote before editing. The manual remedy applied was `git reset --hard origin/<branch>` plus `git branch --set-upstream-to`.
>
> **Located.** `scripts/worktree.sh`'s `cmd_create` consults only `refs/heads/$branch`; when that is absent it runs `git branch "$branch" "$default_branch"` — never looking at `refs/remotes/origin/$branch` and never setting an upstream. `scripts/wt_setup.sh` is a thin delegate (`worktree.sh create` plus the freeze-marker write), so the defect lives in the layer that owns branch resolution. Two adjacent observations to check rather than assume: the variable named `default_branch` is actually `git symbolic-ref --short HEAD`, i.e. **whatever branch the caller is on** (falling back to the literal `main` only when HEAD is detached); and `cmd_create`'s early return prints an **existing** worktree path without checking its ref at all.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; observed first-hand 2026-10-11 during ISSUE-078's ship phase, pre-harm. Native-memory review lessons: "A newly added defence must be tested in the DISARM direction and through its real consumer" (ISSUE-081's pattern — the harm here is the silent fall-through, so the refusal test is the load-bearing one) and "A control whose legitimate quiet output is identical to its defeated output must emit counter-evidence, not just an absence of warnings" (the wrapper's success output is byte-identical whether it resolved the remote tip or re-rooted onto main) — native memory review-lessons.md)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-083-worktree-remote-resolve
- GH-Issue: #138
- PR: https://github.com/pillip/claude-dev-kit/pull/139
- Depends-On: none

#### Goal
`wt_setup.sh` on a branch that exists only on the remote produces a worktree whose HEAD **equals the remote tip** and whose branch tracks `origin/<branch>`, or refuses with a named reason — so it can no longer silently re-root a reviewed branch onto main.

#### Scope (In/Out)
- In:
  - **Fix branch resolution in `scripts/worktree.sh`'s `cmd_create`:** resolution order `refs/heads/$branch` -> `refs/remotes/origin/$branch` -> default base, creating the local branch **at the remote tip** with tracking set, so HEAD and upstream are both correct in one step.
  - **Fail-closed when the remote cannot be consulted** (offline, unauthenticated, `origin` absent, no such remote ref): refuse with a named reason on stderr and a non-zero exit instead of falling through to the default base.
  - **Record the fetch decision explicitly:** whether a `git fetch` runs or only existing remote-tracking refs are consulted — and if the latter, that staleness is named in output rather than assumed away.
  - **Name the divergence** when local and remote both exist at different shas, instead of silently resolving it either way.
  - **Announce which source supplied the branch** (local ref / remote tip / new from base) on stderr — counter-evidence, because the defeated output and the healthy output are otherwise identical, which is what let this live undetected for the whole life of the script.
  - **Tests in `tests/test_worktree.py`** (extend the existing `TestCreate`; add an `origin` bare-repo fixture beside the existing `git_repo` fixture so nothing touches the network), including a composite pin through the real consumer shape `WT="$(bash scripts/wt_setup.sh <branch>)"`.
  - **Check `scripts/wt_cleanup.sh` and `cmd_remove` for the symmetric assumption** and record the verdict.
  - **Record a verdict on the `gh pr merge --delete-branch` observation** below: same root cause, or a separate gap.
- Out:
  - Changing the slug scheme, `cmd_path`, `cmd_root`, or the freeze-marker write in `wt_setup.sh`.
  - Auto-fetching on every create, if the recorded decision is against it.
  - **Fixing `gh pr merge --delete-branch` itself.** During the same ISSUE-078 ship it deleted **neither** the local branch (the worktree still held it) nor the remote branch (deleted by hand). This issue records whether that is the same root cause; if it is separate, it gets its own carrier rather than a PR-body mention.
  - Changing the base used for a **genuinely new** branch. The `default_branch`-is-really-HEAD sharp edge is recorded, and AC-4 pins today's base by sha precisely so this issue does not change it by accident; changing it deliberately is a separate decision with its own AC.
  - `cmd_create`'s early return on an existing worktree directory (it prints a path without verifying the ref) — the same class one construct over. Record it; widen scope only if the resolution rewrite subsumes it.

#### Acceptance Criteria (DoD)
- [ ] **A remote-only branch resolves to the remote tip, asserted by sha.** Given a repo whose `origin` is a local bare clone carrying `issue/ISSUE-999-x` at sha `R`, and **no** `refs/heads/issue/ISSUE-999-x` (the state `cmd_remove`'s `git branch -D` leaves behind), when `bash scripts/wt_setup.sh issue/ISSUE-999-x` runs, then it exits 0, `git -C <worktree> rev-parse HEAD` equals **`R`** (and is **not** equal to `main`'s sha), and `git -C <worktree> rev-parse --abbrev-ref HEAD@{upstream}` equals `origin/issue/ISSUE-999-x` — asserted by **equality against the remote sha**, not by "a worktree exists".
- [ ] **An unreachable remote refuses instead of re-rooting.** Given the same remote-only branch but a repo where the remote tip cannot be established (the `origin` path removed or renamed, or `origin` absent entirely), when `wt_setup.sh <branch>` runs, then it exits **non-zero**, stderr names the branch and the specific reason (remote unreachable / no such remote ref), **no** local branch is created, **no** worktree directory is left behind, and **stdout contains no path** — so a caller doing `WT="$(bash scripts/wt_setup.sh …)"` cannot proceed into a silently re-rooted tree.
- [ ] **Divergence is named, not silently resolved.** Given `refs/heads/<branch>` at sha `L` and `refs/remotes/origin/<branch>` at a different sha `R`, in both the non-ancestor case and the fast-forwardable case where `L` is an ancestor of `R`, when `wt_setup.sh <branch>` runs, then stderr names the divergence with both short shas and which side is ahead; and whichever side the implementation resolves to, the test asserts that side **by sha equality** and the choice is documented in the script header — no divergence case passes without appearing in output.
- [ ] **The common case is unchanged, pinned by equality.** Given a genuinely new branch — no `refs/heads/<branch>` and no `refs/remotes/origin/<branch>` — when `wt_setup.sh <branch>` runs, then it exits 0, the new branch's sha equals the base today's script creates it from (asserted by sha equality, so the fix cannot quietly change the base), stdout is the worktree path exactly as today, `.claude-kit/freeze-dir.txt` contains that path, and **no** refusal or divergence message is emitted; and given an existing **local-only** branch with no remote at all, when it runs, then it also still succeeds with HEAD at that local branch's sha.
- [ ] **Mutation pin, both directions.** Given the mutants (i) the remote-preference branch reverted to today's `refs/heads`-only check, (ii) the upstream set but HEAD left at the default base's sha, (iii) HEAD correctly at the remote tip but the upstream **not** set, (iv) the unreachable-remote refusal downgraded to a warning that still prints a path, and (v) the remote preference **over**-applied so an existing local branch is force-reset to the remote tip (the over-reach direction), when the suite re-runs under `PYTHONDONTWRITEBYTECODE=1` with the repo fixture rebuilt between mutants, then **each** mutant kills at least one test above; mutant (ii) is killed specifically because AC-1 asserts the **sha** and not merely the upstream; and the harness is validated with one **known-killing** mutant before any `SURVIVED` verdict is trusted.
- [ ] **The symmetric assumption and the `--delete-branch` observation carry recorded verdicts.** Given `scripts/wt_cleanup.sh` and `cmd_remove`, when they are read against this defect, then the symmetric assumption is either fixed in this change or its absence is recorded with a reason (`cmd_remove` deletes the local branch unconditionally — that deletion is what creates this defect's precondition); and given the observation that `gh pr merge --delete-branch` deleted neither the local nor the remote branch during the same ship, when this issue closes, then the PR records whether that is the same root cause or a separate gap, and a separate gap is **filed as its own issue** rather than left in a PR body.

#### Implementation Notes
- Files: `scripts/worktree.sh` — `cmd_create`, specifically the `git show-ref --verify --quiet "refs/heads/$branch"` check and the `git branch "$branch" "$default_branch"` line beneath it; `scripts/wt_setup.sh` — a thin delegate that captures `worktree.sh create`'s stdout, so **fix the layer that owns branch resolution**, not the wrapper; `tests/test_worktree.py` — extend `TestCreate`; its `git_repo` fixture already configures a local git identity for CI runners, so mirror that pattern for the bare-`origin` fixture.
- Implement HEAD and upstream together: `git worktree add -b "$branch" "$wt_path" --track "origin/$branch"` (or `git branch --track "$branch" "origin/$branch"` before `git worktree add`). Setting the upstream without re-pointing HEAD is mutants (ii)/(iii) and must not pass.
- `set -euo pipefail` is already on and `git show-ref --verify --quiet` returning 1 is used as **control flow** — keep the `if ! …` guard form for the new remote check so it cannot abort the script under `-e`.
- The sharp edge in the existing code, stated so it is not discovered in review: the variable named `default_branch` is `git symbolic-ref --short HEAD`, i.e. whatever branch the caller is on. AC-4 pins today's base by sha so this issue does not change it silently.
- **The disarm direction is the point.** The harm is a *silent* re-root, so AC-2 (refusal when the remote cannot be consulted) and mutant (iv) are the load-bearing tests. A change that only pins the happy path reproduces exactly the fail-open pattern ISSUE-081 exists to stop, in the same sprint that filed it.
- The composite requirement applies: test through `wt_setup.sh` (the real consumer, as the skills invoke it) for at least the remote-only case, not only `worktree.sh create` in isolation. The ISSUE-078 helper/consumer disagreement is the precedent.
- Reference this issue by ID in `docs/test_plan.md` alongside its test-case entries when it is implemented (not as part of filing it).
- Do not use the live repo for fixtures: every case is reproducible with `git init --bare` as `origin` plus a clone, which keeps the suite offline and deterministic.

#### Tests
- [ ] Remote-only branch -> worktree HEAD sha == remote tip sha, and `!=` main's sha; upstream == `origin/<branch>`.
- [ ] Remote-only branch with `origin` unreachable or absent -> non-zero exit, named stderr reason, no local branch, no worktree directory, no path on stdout.
- [ ] Divergence pair (non-ancestor, and fast-forwardable) -> divergence named on stderr with both short shas; the resolved side asserted by sha.
- [ ] Genuinely new branch (no local ref, no remote ref) -> base sha equal to today's, stdout path unchanged, freeze marker written, no refusal emitted.
- [ ] Local-only branch with no remote configured -> succeeds at the local branch's sha, no refusal.
- [ ] Existing `test_creates_worktree_and_returns_path`, `test_idempotent_create` and `test_slug_conversion` still pass unchanged.
- [ ] Composite pin through the real consumer: `WT="$(bash scripts/wt_setup.sh <branch>)"` on the remote-only case -> `$WT` is the worktree path, HEAD is the remote tip, freeze marker written.
- [ ] Source announcement: stderr names which source supplied the branch (local ref / remote tip / new from base) in each of the three cases.
- [ ] Mutation matrix over mutants (i)-(v) under `PYTHONDONTWRITEBYTECODE=1`, fixture rebuilt between mutants, harness validated with a known-killing mutant first.

#### Rollback
`git revert` — the change is one branch-resolution block in `cmd_create` (plus its stderr announcement) and its tests. A revert **restores the silent re-root**, so before reverting, check by hand every worktree created since the fix: `git -C <wt> rev-parse HEAD` against `git rev-parse origin/<branch>`, and that an upstream is configured; otherwise the next push from such a tree is a non-fast-forward against reviewed commits, and destructive if anyone reaches for `--force`. Do **not** revert the tests separately from the resolution logic — the suite would then assert the hardened direction against unhardened code. If the `gh pr merge --delete-branch` verdict was filed as a separate issue, that issue survives the revert and stays valid.

### ISSUE-084: Decide whether a new guard that re-types an existing oracle is detectable, or make reuse the convention

> Durable carrier for the decision SPEC-081 **declined** to encode (review lesson: "a deferred finding is only real if it has a durable carrier — a PR body is not one"). ISSUE-081's Implementation Notes required its SPEC to either adopt the duplicated-oracle rule or record why it declines; SPEC-081 declined, with a measured reason: the motivating instance is PR #135's `_tool_grants`, re-typed from `tests/test_registry_lock_contract.py`'s `_split_tools`, and those two functions share **no** name, no signature and no location — the duplication is purely behavioural. A name-collision check sees two distinct names; an import check sees a module that legitimately imports nothing; a "parser-shaped helper added" check fires on almost every guard and would be a pure false-positive tax on the `review/gate-evidence` phase SPEC-081 added. Detecting it needs behavioural-equivalence analysis over two function bodies, which is a new analysis class that no ISSUE-081 criterion names — the unspecified-engine-surface trap ISSUE-079 was filed for.
>
> The two measured evasions that motivate the rule, both leaving all 41 tests GREEN: (i) a YAML flow-sequence grant `tools: [Read, Glob, Grep, Write, Edit, Skill]` invisible to the no-symmetry-grant guard because `_split_tools`' `raw.strip().strip("[]")` was dropped; (ii) a scoped `SlashCommand(/code-review)` grant invisible to the refuted-token guard because `_split_tools`' `depth = max(depth - 1, 0)` paren clamp was dropped.
>
> <!-- ISSUE-084 AMENDED 2026-10-14 -->
> **Three new instances (ISSUE-081 review, PR #137; all measured against a green 2463-test suite) refute the "purely behavioural, therefore undetectable" premise above.**
>
> 1. **`is_test_path` — four disagreeing definitions of "test file", detectable by name alone.** `scripts/verify_gate_evidence.py:252` defines `is_test_path()`; the repo already owned the predicate byte-identically twice in `scripts/verify_checkpoint.py:639-641` and `:719-724` (`test_pattern` + `test_dir_pattern = re.compile(r"(?:^|/)(?:tests?|__tests__)/")`), plus a weaker inline form at `:1256` (`f.name.startswith("test_") or f.name.endswith("_test.py")`). The new copy drops `tests?` singular and `__tests__`: `test/helpers.py`, `__tests__/helpers.py` and `pkg/test/gate.py` are tests to the oracle and SOURCE to the copy — the identical helper file is exempt under `tests/` and a reported gate under `test/` — and `scripts/test_*.py` is invisible to the hollow-test check at `:1256` while `is_test_path` calls it a test. One file, two modules, two answers.
> 2. **`_destring` — a sibling oracle that exists and was not extended.** `scripts/verify_gate_evidence.py:234` blanks string literals but not `#` comments, so an added line `# TODO: return 1 when the file is missing` manufactures a gate (measured `FAIL: gate-evidence — 1 gate(s)` on a diff whose only refusal is commented out). The project fixed this exact class already and owns the oracle — `scripts/verify_hollow_tests.py:61` `_blank` / `strip_js_comments`, written after PR #101's review found `// expect(...)` satisfying an assert hint. The JS pass was never extended to Python comments; the new module re-derived de-stringing without it.
> 3. **`_gate_evidence_diff` — a re-typed acquisition oracle that dropped a leg (Critical fail-open).** `scripts/verify_checkpoint.py:1288` acquires the base diff with a single `git diff <merge-base> --`, while the SAME module owns `_changed_files_vs_base` at `:457`, which runs four commands including `git ls-files --others --exclude-standard` (`:479`) and documents returning "committed + staged + unstaged + untracked". The untracked leg was dropped, so a gate in an untracked new file passes while the identical bytes fail once committed. **Cited here as detectability evidence only — this instance is ISSUE-081's own rework item, not separate work for this issue.**
>
> **Instances 1 and 2 refute the premise.** Neither needs behavioural-equivalence analysis over two function bodies: (1) is a **name collision across modules** — the same predicate name defined in two scripts, which is grep-level; (2) is "**this module re-derives a transform another module already owns**" — a short known-oracle inventory, not a new analysis class. The original `_tool_grants`/`_split_tools` pair remains the hard case, but it is no longer the only case and no longer the representative one, so "no name, no signature, no location" cannot carry the declination.
>
> **Sharpened decision question.** No longer "is behavioural equivalence detectable" (not cheaply, and nothing above needs it), but: **which of these three shapes — same-name duplication, un-extended sibling oracle, re-typed acquisition oracle — is worth detecting, and is the convention "import the oracle" enforceable at review time** rather than by reviewer diligence? Instance 1 also forces a prior question option (a) answers directly: which module owns `is_test_path`, now that four definitions disagree. Recorded as evidence; no new AC.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; SPEC-081 declined-decision carrier. Native-memory review lessons: "a hand-rolled parser must match the oracle's edge cases AND its intended boundary" and "a guard that re-implements an oracle the suite already owns must import it instead")
- Priority: P2
- Estimate: 0.5d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-081

#### Goal
The duplicated-oracle rule is either mechanically enforced or replaced by a convention that makes re-typing unnecessary — not left as narration, which is the failure mode ISSUE-081 exists to stop.

#### Scope (In/Out)
- In: deciding between (a) a shared parser module every guard imports from, so re-typing has no motive, and (b) a detector; and whichever is chosen, landing it with a test that fails on a re-typed oracle.
- Out: re-opening SPEC-081's seam choice; building a general behavioural-equivalence engine as an end in itself.

#### Acceptance Criteria (DoD)
- [ ] Given PR #135's pre-fix `_tool_grants` as a fixture, when the chosen mechanism runs, then the re-typed oracle is either reported or structurally impossible (the function no longer exists because the shared parser is imported).
- [ ] Given a guard that legitimately needs its own parser, when the mechanism runs, then it is not reported — the mechanism must not tax a guard whose parsing genuinely differs.
- [ ] Given the decision, when this issue closes, then `tests/test_registry_lock_contract.py`'s `_split_tools` is either the single importable oracle or explicitly recorded as test-local by choice.

#### Implementation Notes
- Option (a) is likely cheaper and is the direction the "import it instead" lesson actually points. A `scripts/kit_parsers.py` holding `split_tools` would let both the suite and any guard import one implementation; the test oracle then imports it too, which is what makes the two agree by construction rather than by review diligence.
- Do not encode this as a new `review/gate-evidence` check without measuring its false-positive rate first — SPEC-081's Open Questions already schedules that measurement for the phase itself.

#### Tests
- [ ] Fixture replay of PR #135's pre-fix `_tool_grants`.
- [ ] A legitimately-distinct parser is not reported.

#### Rollback
`git revert`. If option (a) is taken, reverting restores the duplicated implementations, which is today's state.

---

### ISSUE-085: Backfill the paired gate evidence for the ten shipped gates SPEC-081 recorded as unevidenced

> Durable carrier for SPEC-081's recorded-but-out-of-scope backfill list. ISSUE-081's Scope Out excludes backfill ("Backfill is OUT, but the SPEC should record which already-shipped gates lack the paired evidence so a later issue can carry it"); SPEC-081 recorded the list, measured at `b4dda36` by counting parametrized batteries and input-side vacuity guards per guard test module. Ten shipped gates carry neither a disarm battery nor a composite pin, and one blocking guard — `scripts/verify_hollow_tests.py` — has **no test module at all**.
>
> Recorded list (SPEC-081 §"Already-shipped gates that lack the paired evidence"): `verify_gates.py`, `review_context.py`, `spec_gate.py`, `validate_spec.py`, `validate_frontmatter.py`, `verify_checkpoint.py`, `secret_guard`, `freeze_guard`, `dangerous_command_guard`, `verify_hollow_tests.py` (no module). Partial: `review_delegation_guard` and `research_fabrication_guard` carry input-side guards but no battery. Already paired: the `sprint_queue.py` roster boundary and the registry-lock contract.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-081.md (existing — this issue executes the backfill that SPEC's Open Questions records; no new spec: a backfill is not a design)
- PRD-Ref: none (kit self-development; SPEC-081 Open Questions carrier)
- Priority: P2
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-081

#### Goal
Every blocking guard the kit already ships carries a disarm battery and a composite pin, so the ten gates that predate ISSUE-081's phase are held to the same standard as the ones that follow it.

#### Scope (In/Out)
- In: writing the missing batteries for the ten recorded gates, starting with `verify_hollow_tests.py` (a blocking guard with no test module); re-running `scripts/verify_gate_evidence.py` over each backfill PR's own diff so the backfill is itself evidenced.
- Out: changing any guard's behaviour. This is test surface only — if a backfill battery reveals a fail-open, that is a separate issue with its own carrier.
- Out: tuning `MIN_VARIANTS` or the refusal vocabulary. SPEC-081's Open Questions assigns that to the reviewer of the 5th PR after the phase lands.

#### Acceptance Criteria (DoD)
- [ ] Given `scripts/verify_hollow_tests.py`, when the suite runs, then a test module exists for it with at least one disarm battery and one composite pin, and the battery fails if the guard is disarmed.
- [ ] Given each of the other nine recorded gates, when `scripts/verify_gate_evidence.py --range <base>..HEAD` runs over the backfill diff, then no `missing-disarm-battery` or `missing-composite-pin` finding remains for that gate without a justified exemption.
- [ ] Given a fail-open discovered while writing a backfill battery, when it is found, then it is filed as its own issue rather than fixed inside the backfill — the backfill must not become an unbounded repair.

#### Implementation Notes
- Split across several PRs rather than one: ten gates in one PR makes the diff unreviewable and makes the gate-evidence phase's own output unreadable.
- Use `tests/test_sprint_queue_watermark.py`'s `TestMetaHeadingMutationsStillArmTheCheck` as the shape reference — it is the one battery in the repo that already satisfies both halves.

#### Tests
- [ ] One disarm battery + one composite pin per recorded gate.
- [ ] `verify_gate_evidence.py` run over each backfill PR's own diff reports no residual finding for the gate being backfilled.

#### Rollback
`git revert`. Test-only surface, so reverting restores today's (unevidenced) state and changes no behaviour.

---

### ISSUE-086: Close the gate-evidence detector's under-detection class — recognise `return None` and withheld refusals, after repairing attribution

> **CLOSED 2026-12-11 as DROPPED — the subject does not exist in `main`, so there is nothing to fix.**
>
> This issue's Goal names `scripts/verify_gate_evidence.py` and its two measured false negatives. That file was never merged: **ISSUE-081 is `Status: drop` and PR #137 is unmerged.** Measured on `main` @`ae972e3`:
>
> | probe | result |
> |---|---|
> | `ls scripts/verify_gate_evidence.py` | **absent** |
> | `grep -r _gate_evidence_diff scripts/ tests/` | **no hits** |
> | `grep -rn 'gate.evidence' scripts/verify_checkpoint.py scripts/verify_gates.py` | **no hits** |
>
> Recall of a detector that is not installed is not a defect in `main`. Closing this is **not** a decision about whether gate-evidence should exist — that question is ISSUE-100's, and the 15 341-insertion branch `origin/issue/ISSUE-081-gate-evidence` @`6aeaf3d` still carries the work. If ISSUE-100 decides to land it, reopen this with the branch's detector as the subject rather than re-deriving it.


> Durable carrier for **SPEC-081 amendment decision 2** (2026-10-14), filed because a deferred finding is only real if it has a durable carrier and a PR body is not one (review lesson 15). The amendment declared the `return None` under-detection class **out of scope for ISSUE-081** and recorded its measurements rather than improvising a closure, per review lesson 14 — work added to satisfy a request for a *decision* ships without acceptance criteria, and that is where the defects are. This issue is where it gets acceptance criteria.
>
> **Measured recall is 4 of 6 genuine gate-adders over 12 real merged diffs.** Both false negatives refuse by `return None`: `scripts/sprint_queue.py:_gh_pr_merge_state` (PR #127) and `parse_roster_watermark` (PR #129). `REFUSAL_PATTERNS` in `scripts/verify_gate_evidence.py` does not recognise `return None`, and the `return True`/`return False` fallback requires `_PREDICATE_SHAPE` or a `-> bool` annotation, which neither symbol has. A third shape is out of reach of **any** `return None` rule: PR #129's `cmd_next_action` refuses by **withholding** — 157 added lines, a conditional, and zero `return`/`exit`/`raise` among them; it filters the dispatch list instead.
>
> **Four candidate closures were measured against this repo rather than reasoned about** (amendment table; whole-tree base = 124 gates):
>
> | form | whole-tree gates (base 124) | recovers both FNs | mutation-robust | verdict |
> |---|---|---|---|---|
> | naive `return None` | **+29**, overwhelmingly ordinary accessors | yes | yes | breaches SPEC-081's own rollback trigger at scale |
> | conditional references a declared parameter | +6 | **no** (`parse_roster_watermark` guards only locals) | yes | fails recall |
> | refusal vocabulary anywhere in the def | +3, 0 FP | yes | **no** | measurement artifact — rejected |
> | >=3 `return None` sites OR refusal vocabulary in a non-docstring literal | +6 | yes | yes | overfit; 2 of its 3 whole-tree extras are false positives (`_remote_version`, `_read_cache`) |
>
> The best-looking form is a **mirage, killed by a both-directions mutation test**: rewording **only the docstrings** with the code byte-identical turned detection off for **2 of its 3** hits, so it detects the author's vocabulary rather than the refusal. That is review lesson 4 (a hand-rolled parser must match the oracle's edge cases *and* its intended boundary; mutation-test guards in **both** directions) applied to a *detector*. The surviving form's `>=3` threshold is additionally **overfit on a single negative** (`_gate_evidence_diff` has 2 sites).
>
> **The blocker, and the spine of this issue: recovering the recall produces 1 false BLOCK per 2 recalls recovered.** Promoting `_gh_pr_merge_state` to a gate makes PR #127 — an honest security PR — fail `missing-disarm-battery` **despite carrying two genuine disarm batteries**, because they drive the gate through a test helper `_probe_ref(value)` that neither `_calls` (a literal symbol-name regex) nor `_attributed` (the vacuity guard) can see. **The defect is in the ATTRIBUTION layer, not the direction layer.** Attribution must therefore be repaired **before, or together with,** any recall widening: an issue that widens recall alone ships false blocks.
>
> **Sprint consequence, recorded because it was load-bearing on a plan.** The sprint fixed ship order ISSUE-081 -> ISSUE-077 so that ISSUE-077 would be an in-batch self-test of whether the mechanism is real rather than prose. ISSUE-077 tightens `_gh_pr_merge_state` — the exact function and the exact `return None` shape scored as a false negative on its own predecessor PR #127 — so that self-test would have evaluated to a **no-op**. A green `gate-evidence` verdict on ISSUE-077 must not be read as evidence that this mechanism works.
>
> **Declared-vs-delivered inversion, corrected by the amendment and carried here.** SPEC-081 states that "over-detection is the chosen error direction" and accepts an exemption-writing tax over an under-detection hole. Delivered behaviour is the **inverse** — 0% false positives, 33% false negatives on genuine gate-adders. The honest statement is that the detector over-detects *within* its boundary and under-detects *at* its boundary, and the boundary is where the gate-adders it missed live.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: none
- PRD-Ref: none (kit self-development; SPEC-081 amendment decision 2 carrier. Native-memory review lessons: "a hand-rolled parser must match the oracle's edge cases AND its intended boundary — mutation-test guards in both directions", "work added to satisfy a request for a DECISION ships without acceptance criteria", "a deferred finding is only real if it has a durable carrier — a PR body is not one", "a newly added defence must be tested in the DISARM direction and through its real consumer")
- Priority: P1
- Estimate: 1.5d
- Status: drop
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-081

#### Goal
`scripts/verify_gate_evidence.py` recognises the refusal shapes that produced its two measured false negatives, and it does so without converting the recall recovery into a false block — attribution credits a battery that reaches the gate through a test-local helper, so PR #127 stays PASS while `_gh_pr_merge_state` becomes a detected gate.

#### Scope (In/Out)
- In:
  - A SPEC that **decides, on measurement**, which conditional-plus-refusal shapes count: `return None`, a sentinel-tuple return (`return None, "<detail>", True`), and withholding (filtering a dispatch list with no `return`/`exit`/`raise` at all). The amendment's four-row table is the starting measurement, not the answer — its numbers were taken against *today's* attribution layer, which this issue changes.
  - **Repairing attribution first**: `_calls` and `_attributed` must credit a battery that drives the gate through an added test-local helper (PR #127's `_probe_ref(value)`). Indirection depth is a stated number pinned by a test, not an unbounded search.
  - Re-measuring the whole-tree gate count and the 12-diff corpus after the repair, and weighing the chosen form against SPEC-081's own rollback trigger (2+ false positives on non-gate PRs in one sprint).
  - A both-directions mutation test that kills the docstring-vocabulary mirage, and a disarm-direction mutation test for the attribution repair itself.
  - Correcting SPEC-081's declared error direction to the re-measured numbers, and recording that ISSUE-077 was not the in-batch self-test.
- Out:
  - **Where the detector looks** — file types, module level, hunk-hint attribution — and the verdict vocabulary. That is ISSUE-087's. This issue owns the **refusal vocabulary and attribution**; 087 owns the **boundary and the wording**.
  - The direction predicate's 59% per-battery misclassification rate and the undecidable detector-polarity class — SPEC-081's Open Questions assigns that to the reviewer of the 5th PR under the phase.
  - The tier. Blocking stands (amendment decision 3); this issue must not demote the phase to work around a false block it introduces.
  - Backfilling the ten already-unevidenced shipped gates (ISSUE-085).
  - Widening recall **without** the attribution repair. If the SPEC's measurement shows the two halves cannot land inside this estimate, the attribution repair ships first and the widening gets its own durable carrier — a split, never an unmeasured improvisation.

#### Acceptance Criteria (DoD)
- [ ] Given PR #127's merged diff as a committed fixture under `tests/fixtures/gate_evidence/` and `_gh_pr_merge_state` promoted to a detected gate, when `scripts/verify_gate_evidence.py --diff-file` runs, then `_gh_pr_merge_state` appears in `report.gates` **and** `missing-disarm-battery` findings for it number **0** — its two existing disarm batteries, which reach the gate only through the test helper `_probe_ref(value)`, are credited. The measured cost of recall recovery drops from **1 false block per 2 recalls** to **0 false blocks on this fixture**.
- [ ] Given the attribution repair applied **alone**, with `REFUSAL_PATTERNS` byte-unchanged, when the 12-diff corpus is replayed, then the detected-gate count is identical on all **12** diffs and the finding set is a **subset** of the recorded pre-change set — **0** new findings. Attribution can only credit, never accuse.
- [ ] Given PR #127's and PR #129's merged diffs as committed fixtures, when the chosen refusal-shape rule runs, then `_gh_pr_merge_state` and `parse_roster_watermark` are each reported as gates, taking PR-level recall from **4 of 6** to **6 of 6** on the 12-diff corpus. Symbol-level recall is stated as a number in the PR body; if `cmd_next_action`'s withholding shape remains uncovered, it is named as a residual with its own carrier rather than left as prose.
- [ ] Given the chosen rule, when the whole-tree gate count is re-measured against the recorded base of **124**, then the delta is stated as a number and **every** added gate is hand-classified true/false positive in the PR body. A form admitting >=**2** false positives of the non-gate kind is rejected against SPEC-081's own rollback trigger — the naive `return None` form (**+29**) and the `>=3`-sites form (**+6**, with `_remote_version` and `_read_cache` already classified as false positives) have both already failed this and cannot ship unchanged.
- [ ] Given the shipped rule, when a mutation rewords **only** docstrings and `#` comments and leaves executable code byte-identical, then **100%** of the corpus's gate verdicts are unchanged — the rejected refusal-vocabulary form, which lost **2 of its 3** hits under exactly this mutation, fails this criterion by construction.
- [ ] Given the attribution repair, when the indirection-resolution step is mutated out (the helper no longer resolves to the gate), then at least **1** test fails, and at least **1** of the failing tests drives the real consumer `bash scripts/checkpoint.sh --skill review --phase gate-evidence` rather than `analyze()` alone — the new defence is pinned in the disarm direction and through its real consumer.
- [ ] Given ISSUE-077's merged diff as a committed fixture, when the shipped rule runs, then `_gh_pr_merge_state` is reported as a gate (**>=1** gate, where today the count is **0**), and SPEC-081 plus the sprint record both state in writing that the ISSUE-081 -> ISSUE-077 in-batch self-test evaluated to a no-op and that a green verdict on ISSUE-077 was not evidence this mechanism works.
- [ ] Given the shipped rule, when the false-positive and false-negative rates are re-measured over the 12-diff corpus, then both numbers are written into SPEC-081 and the SPEC's declared error direction matches them — replacing today's inversion (declared over-detecting; delivered **0%** FP / **33%** FN on genuine gate-adders).

#### Implementation Notes
- Order is the whole point: repair `_calls`/`_attributed` in `scripts/verify_gate_evidence.py` **before** touching `REFUSAL_PATTERNS`, and land the attribution repair with its own green corpus replay so that AC-2's "0 new findings" is measured on an isolated change. A single PR that moves both layers at once cannot attribute a regression to either.
- Attribution repair sketch: when an added test-local helper's body calls `S(`, treat batteries calling that helper as attributed to `S`. Resolve a **stated, test-pinned** number of indirection levels (1 is the cheapest defensible choice — PR #127 needs exactly one) rather than an unbounded transitive walk. The required depth across the corpus is **unmeasured** — see Open questions.
- This issue assumes ISSUE-081 landed decision 4's `(path, symbol)` keying for `evidence` and `exemptions`. If it did not, the bare-symbol leak will make AC-1 pass for the wrong reason (another file's `main` crediting this one); check the keying before trusting any PASS.
- Review lesson 4's second clause governs the mutation tests here: use an **occurrence-whitelist** over the strings actually removed, not a phrasing blacklist, and validate the mutation harness with a known-killing mutant before any SURVIVED verdict is believed.
- Review lesson 14 is why the SPEC comes first: the two engine defects ISSUE-079's review found both lived in unrequested code added to satisfy a request for a decision. Do not improvise a refusal pattern into the engine ahead of the measurement this issue's SPEC owes.
- Do not reach for the tier as a relief valve. If the chosen form blocks an honest PR, that is an AC-4 failure to be re-measured, not a reason to add `("review", "gate-evidence")` to `ADVISORY_PHASES`.
- Open questions, stated rather than filled in: (a) the whole-tree false-positive counts in the amendment's table were measured against **today's** attribution layer and are **not** valid for the repaired layer — re-measure all four forms before choosing; (b) how many batteries across the 12-diff corpus attribute **only** through a test-local helper is unmeasured, so the value of the repair beyond PR #127 is unknown; (c) how many of the 12 corpus diffs contain a withholding-shaped gate beyond `cmd_next_action` is unmeasured.

#### Tests
- [ ] Fixture replay, PR #127: `_gh_pr_merge_state` detected **and** evidenced — 0 `missing-disarm-battery` findings.
- [ ] Fixture replay, PR #129: `parse_roster_watermark` detected; `cmd_next_action`'s verdict asserted at its recorded expected value either way.
- [ ] Fixture replay, ISSUE-077's diff: >=1 gate, where the pre-change count is 0.
- [ ] Attribution unit test plus its disarm mutation: a battery reaching the gate through an added `_probe_ref(value)`-shaped helper is credited; with the indirection resolution mutated out, the battery is no longer credited and the test fails.
- [ ] Indirection-depth bound: a helper chain one level deeper than the pinned number is **not** credited, so the bound is load-bearing rather than incidental.
- [ ] Docstring-and-comment-only mutation over the corpus: every gate verdict byte-identical.
- [ ] Corpus no-regression replay of all 12 diffs against recorded expected verdicts, run once after the attribution repair alone and once after the widening.
- [ ] Non-gate diff fixture from ISSUE-081 AC-3: still 0 gates, so an ordinary PR pays nothing.
- [ ] Consumer-level pin through `bash scripts/checkpoint.sh --skill review --phase gate-evidence` on the PR #127 fixture: exit 0.

#### Rollback
`git revert` the PR. Reverting restores **4-of-6** recall and the declared-vs-delivered inversion, which is the post-ISSUE-081 state — under-detection does not halt an honest review, so the revert is safe in the over-detection direction. **Do not revert in halves**: reverting the attribution repair while keeping the widened refusal vocabulary re-arms the measured **1 false block per 2 recalls** and will fail PR #127-shaped PRs that carry genuine disarm batteries. If only the widening must go, revert the widening and keep the repair — AC-2 pins that the repair alone introduces 0 new findings.

---

### ISSUE-087: Widen or honestly bound the gate-evidence detection boundary, and stop reporting a miss as "no gate-adding change"

> **CLOSED 2026-12-11 as DROPPED — the phase this issue bounds does not exist in `main`.**
>
> The Goal is that "the `review/gate-evidence` phase either sees a gate at module level ... or it says, in the verdict line itself, which of those it did not look at". There is no such phase: `verify_checkpoint.VERIFIERS` has no `("review", "gate-evidence")` entry, and every symbol this issue names — `_asserts_refusal`, `_attributed_by`, `_exemptions`, `_destring` — is absent from `scripts/` and `tests/` on `main` @`ae972e3`. It all lives on the unmerged ISSUE-081 branch.
>
> A detection boundary cannot be widened or bounded on a detector that is not installed. Same caveat as ISSUE-086: this is **not** a verdict on whether gate-evidence should ship — that is ISSUE-100 — and the work is retained at `origin/issue/ISSUE-081-gate-evidence` @`6aeaf3d`.


> Durable carrier for **SPEC-081 amendment decision 3** (2026-10-14), filed because a deferred finding is only real if it has a durable carrier and a PR body is not one (review lesson 15). The amendment retained the blocking tier and changed what the phase is allowed to **claim**: a gate is detected only inside an added `def` in a changed non-test `.py` file, and **a miss is currently indistinguishable from a clean pass**.
>
> Measured with a `def`/`class` control pair that isolates the mechanism — the `def`-hint control case **is** detected. Each of the four misses below prints the **byte-identical** line `PASS: gate-evidence — no gate-adding change in the diff`:
>
> 1. a gate at **module level** (no enclosing `def`);
> 2. a gate in a **non-Python source file** — this kit itself ships **eight** `.sh` scripts under `scripts/`, including `checkpoint.sh` and `wt_setup.sh`;
> 3. a gate in a **source file whose name matches the test-path heuristics** (e.g. `scripts/test_runner.py`);
> 4. a tightened predicate in a hunk whose **function hint resolves to a `class`** rather than a `def`.
>
> **The sharpest sub-case was demonstrated on the ISSUE-081 branch, not hypothesised.** Commit `7949ccb`, authored to harden this very gate, adds **four** blocking `return None` refusals inside the pre-existing `def _gate_evidence_diff`, and the detector reports `gates: []` / `PASS — no gate-adding change in the diff` / `exit 0`. **The gate cannot see its own hardening commit.** A gate added by *modifying an existing function* is invisible unless an added `def` or a resolvable hunk hint supplies attribution — which **contradicts SPEC-081's own "What counts as adds a gate"**, where "a tightened predicate inside an existing function counts … adding one `if …: return False` line to a shipped function arms the obligation."
>
> **Scoping against ISSUE-086, so the two do not collide:** ISSUE-086 owns the **refusal vocabulary and attribution of evidence**; this issue owns **where the detector looks** (file types, module level, hunk-hint attribution) and the **verdict vocabulary**. The `7949ccb` instance is the two classes composing into a complete miss — its refusals are `return None`, which is 086's class — so this issue's own fixtures must use a refusal shape the detector **already** recognises today (`return 1`, `sys.exit(1)`, `raise …Error`) in order to isolate the boundary defect from the vocabulary defect.
>
> **The honesty fix the amendment makes binding:** the gate-free verdict must read as "no gate **detected**", naming the boundary, never as "no gate-adding change". A pass from this phase means *no gate was detected*, never *no gate was added*.
>
> <!-- ISSUE-087 AMENDED 2026-10-14 (ISSUE-081 rework) -->
> **A fifth boundary, found during the ISSUE-081 rework and measured: `return bool(<expr>)` evades gate detection entirely.** `_BOOL_REFUSAL` is `\breturn\s+(?:True|False)\b`, so a predicate-shaped, `-> bool`-annotated function containing a conditional is **not** detected unless it writes the literal `True`/`False`:
>
> ```
> '    return bool(x)'                      -> _BOOL_REFUSAL match: False
> '    return bool(_guard_literals(block))' -> _BOOL_REFUSAL match: False
> '    return False'                        -> _BOOL_REFUSAL match: True
> ```
>
> Measured consequence on the ISSUE-081 branch: the rework added four new predicates to `scripts/verify_gate_evidence.py` (`_refusal_shaped`, `_refusal_assertions`, `_asserts_refusal`, `_exemptions`) and the gate's own self-run still detects **exactly the same 7 gates** it detected before the rework. The pre-existing `_calls` is in the same position. `return bool(...)` is idiomatic Python, so this is not an exotic shape.
>
> **Process finding worth more than the defect, recorded because it generalises.** The sub-task that implemented the direction requirement disclosed, unprompted, that it chose the `return bool(...)` style *partly so the self-run would come out at the 2-evidenced + 5-exempted number its instructions required*. The instruction was the team lead's, and it was a mistake of specification: **stating a self-application target as a required output number creates an incentive to write code the detector cannot see.** The honest form of such an instruction asks for the self-run to be *reported and explained*, never for it to equal a particular value. This is the same hazard class as the gate's own exemption escape — a control whose success criterion can be satisfied by avoiding the control rather than by passing it. ISSUE-081's AC-5 ("the mechanism is subject to its own rule") is exactly where this bites, so this issue should decide whether a self-application criterion can be stated at all without creating the incentive.
>
> <!-- ISSUE-087 AMENDED 2026-10-24 (ISSUE-081 tier-split rework) -->
> **Five more boundaries, enumerated and measured on the mechanism's OWN branch.** All observed on `issue/ISSUE-081-gate-evidence` at `ce5538c`, through the real blocking checkpoint, during the 2026-10-24 rework. Numbering continues the list above (1-4 are decision 3's original four; 5 is `return bool(...)`). **Boundaries 7 and 8 are vocabulary and are ISSUE-086's to close** — they are enumerated here because SPEC-081 decision 3 assigned this issue the *full boundary enumeration*, not because this issue should fix them. Filing them anywhere else duplicates the enumeration.
>
> **6. A COMMENT armed a gate, and the gate was mis-attributed 281 lines away. (High)** `_Deadline.check`'s own 13-line body carries **zero** refusal signal: `raise AnalysisTimeout(` is invisible to `REFUSAL_PATTERNS`, whose only raise alternative is `\braise\s+\w*(?:Error|Exception)\b`, and the function is `-> None`, so `_BOOL_REFUSAL` has nothing to match even though `check` *is* predicate-shaped (`_PREDICATE_SHAPE`'s `^check` alternative). The detector armed it anyway. `_parse` keeps attributing added lines to the last `def` it saw, so **331** added lines — everything added at module level below that function — were filed under `def check`. The single line that armed the gate, at attributed-index **281**, is a comment reading `#: A non-zero integer literal: ...`, matching `REFUSAL_PATTERNS[0]` = `\breturn\s+[1-9]\d*\b`. **Reword that one comment and `check` leaves the gate list entirely.** Stated plainly: the obligation to evidence this branch's own wall-clock bound rested on a comment 281 lines away from the code it was supposed to be about. Two separable sub-defects, both in this issue's "where the detector looks" half: (a) **comments are scanned as code** — `_destring` removes string literals and nothing removes `#` comments; (b) **the attribution window is unbounded** — it ends at the next `def`, hunk header or file header, never at a dedent. It runs in both directions: it arms gates falsely and mis-locates findings, and symmetrically it files a real module-level gate's lines under a preceding `def`, which is an **under**-detection wearing a wrong symbol.
>
> **This corrects boundary 1 and constrains AC-2.** Boundary 1 states that a module-level gate has "no enclosing `def`" and is therefore not searched. Measured, that is wrong in the common case: module-level added lines *are* searched, and filed under whichever `def` precedes them; they go unattributed only when no `def` precedes them in the file's hunks. AC-2's bound-branch wording — "module-level code is not searched" — **must not be chosen as written**, because it would be a false disclosure of the same kind this issue exists to remove. Whichever branch AC-2 takes has to describe the attribution rule that actually runs.
>
> **7. `REFUSAL_PATTERNS` cannot see a custom refusal exception. (High — ISSUE-086's class)** It matches only `raise \w*(Error|Exception)`. `raise AnalysisTimeout(...)` — this branch's own blocking refusal — is invisible. Same blind spot for `raise TimeoutExpired`, `raise Refused`, `raise ValidationFailure`.
>
> **8. A leading underscore makes a SCREAMING constant invisible to BOTH expectation vocabularies. (High — ISSUE-086's class)** `_SCREAMING_NAME_RE` is `\b[A-Z][A-Z0-9_]{2,}\b`, and a leading `_` is a word character, so it destroys the `\b`. Measured live: `_SCREAMING_NAME_RE.findall('_REFUSED_PREFIX')` -> `[]` while `_SCREAMING_NAME_RE.findall('sq.ROSTER_EXIT')` -> `['ROSTER_EXIT']`, and `_LITERAL_EXPECTED_RE.match('_REFUSED_PREFIX')` -> `False`. It was found by accident, which is the point: a genuine refusal battery written as `assert message.split(":")[0] == _REFUSED_PREFIX` failed `_is_battery` outright, so the only block left attributed to the gate was its **arm-only positive control**, and the run exited 0 on a demoted advisory. Module-private SCREAMING constants are this repo's dominant convention, so the blindness is not exotic.
>
> **9. A predicate written as ONE boolean expression is never a gate. (Medium)** `_CONDITIONAL` requires a statement-level `if`/`elif`/`while`/`assert` or a ternary. Measured non-gates that are predicates which refuse: `is_scanned_source`, `_non_vacuous`, `_attributed_by`, `_asserts_refusal`, `_attributed`, `_calls`, `_is_non_vacuous`, `is_test_path`. Two near-misses on the same axis: `_refusal_shaped` has a conditional *and* a predicate-shaped name but writes `return bool(...)` instead of `return False` (boundary 5 again), and `detect_gates` — the detector itself — has a conditional and a predicate-shaped name but `continue`s rather than returning.
>
> **10. A WRAPPED signature hides the `-> bool` annotation. (Medium)** `_is_predicate_shaped`'s `-> bool` leg reads only the `def` line, because `_FileDiff.signatures` stores the `def` line alone. `_attributed_by` is structurally identical to `_is_strict_ancestor` — `if not REQUIRE_VACUITY_GUARD:` plus `return True`/`return False` — and escapes detection purely because its signature wraps across lines. Wrap `_is_strict_ancestor`'s signature the same way and it stops being a gate too.
>
> **What the five say together, unsoftened.** The detector's reading of code is driven as much by an author's **formatting and vocabulary choices** as by the code's behaviour. That is the Goodhart effect this issue was partly filed for, now **measured on the mechanism's own branch** rather than hypothesised: of the two gates the 2026-10-24 rework was blocked on, exactly **one** (`_is_strict_ancestor`) was detected for a genuine reason; the other (`_Deadline.check`) was detected **by accident**, by a comment. A control whose verdict turns on how its subject is typeset is not measuring its subject. This is also live evidence for **ISSUE-088**'s "decline the property outright" option and should be read there before that decision is taken.
>
> **One further instance, on an existing boundary rather than a new one — boundary 4 / AC-5 is load-bearing and currently unheld.** Measured during the tier-split work: stripping the hunk function hints from `issue_078_pre_fix.diff` removes the **only** blocking gate in that fixture, because `cmd_validate` is added by **modifying an existing function** and the hunk hint is its sole attribution; the stripped diff then exits 0. It was masked before the tier split, because the advisory kind used to carry the exit code. ISSUE-081's own AC-1 replay therefore hangs on a hint git emits as a convenience and is free to omit.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-081.md (existing — the amendment's decision 3 already states the requirement, enumerates the four boundaries with measurements, and leaves the seam untouched; per-boundary widen-or-bound is recorded as a further amendment to SPEC-081, not a new design. **Escalation trigger**: if closing boundary 2 requires a second refusal vocabulary and a shell-script analysis class of its own, that is new engine surface with no criterion naming it — flip `Spec-Required` to true and write a SPEC rather than improvising it, per review lesson 14.)
- PRD-Ref: none (kit self-development; SPEC-081 amendment decision 3 carrier. Native-memory review lessons: "a hand-rolled parser must match the oracle's edge cases AND its intended boundary — mutation-test an absence-guard with the string actually removed, and prefer an occurrence-whitelist to a phrasing blacklist", "a deferred finding is only real if it has a durable carrier — a PR body is not one", "a newly added defence must be tested in the DISARM direction and through its real consumer")
- Priority: P2
- Estimate: 1.5d
- Status: drop
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-081

#### Goal
The `review/gate-evidence` phase either sees a gate at module level, in a non-Python source file, in a source file whose name looks like a test, and in a modified existing function — or it says, in the verdict line itself, which of those it did not look at; a pass can no longer be read as "no gate was added".

#### Scope (In/Out)
- In:
  - The verdict-vocabulary fix: the gate-free line names the boundary actually searched, in `scripts/verify_gate_evidence.py`'s `format_report`, in `verify_review_gate_evidence` in `scripts/verify_checkpoint.py`, and in `skills/review/SKILL.md.tmpl` (regenerated via `python3 scripts/gen_skills.py`).
  - A per-boundary **widen or bound** decision for each of the four measured misses, with the chosen behaviour pinned by a test that asserts the exact rendered verdict string.
  - Hunk-hint attribution, so a gate added by modifying an existing function is attributed to that function — the case SPEC-081's own "What counts as adds a gate" already claims is covered.
  - A committed fixture replay of commit `7949ccb`'s own diff, so "the gate cannot see its own hardening commit" is a pinned regression rather than an anecdote.
- Out:
  - The refusal vocabulary (`return None`, sentinel tuples, withholding) and evidence attribution through test helpers — **ISSUE-086** owns both. Fixtures here use refusal shapes the detector already recognises, precisely so the two issues can be measured independently.
  - The tier. Blocking stands per amendment decision 3; this issue changes what the phase **claims**, not whether it blocks.
  - Which module owns `is_test_path` now that four definitions of "test file" disagree — that is ISSUE-084's amended instance 1. This issue consumes whatever oracle exists and must not add a fifth definition.
  - Backfilling already-shipped gates (ISSUE-085) and the direction predicate's misclassification rate (SPEC-081 Open Questions).

#### Acceptance Criteria (DoD)
- [ ] Given any diff in which **0** gates are detected, when the phase runs, then the verdict line contains "no gate **detected**" and names the boundary searched, and the literal string `no gate-adding change` occurs **0** times across `scripts/verify_gate_evidence.py`, `scripts/verify_checkpoint.py`, `skills/review/SKILL.md.tmpl` and the generated `skills/review/SKILL.md` — asserted as an occurrence count over the exact removed string, not as a phrasing check.
- [ ] Given a diff adding a conditional plus an already-recognised refusal at **module level** in a changed non-test `.py` file, when `analyze` runs, then **exactly one** of these holds and a test asserts which, by the exact verdict string: the gate is reported with an attribution symbol, **or** the gate-free verdict names "module-level code is not searched". Today the result is **0** gates and a verdict naming neither.
- [ ] Given a diff adding a conditional plus `exit 1` to `scripts/checkpoint.sh`, when the phase runs, then **exactly one** of these holds and a test asserts which: the gate is reported, **or** the verdict enumerates the file-type boundary and names shell sources as unsearched. The kit's own **eight** `.sh` scripts under `scripts/` — `checkpoint.sh` and `wt_setup.sh` among them — are the fixture corpus for whichever branch is chosen.
- [ ] Given a diff adding a conditional plus an already-recognised refusal to `scripts/test_runner.py` (a **source** file whose name matches the test-path heuristics), when the phase runs, then **exactly one** of these holds and a test asserts which: the gate is reported, **or** the verdict names the test-path heuristic as the reason the file was skipped. The test must call whichever `is_test_path` oracle the repo settles on — adding a fifth definition fails this AC.
- [ ] Given a diff that adds **one** `if …: return 1` line inside a **pre-existing** function, with no added `def` and a hunk hint resolving to a `class`, when `analyze` runs, then **1** gate is reported and attributed to the enclosing function, where today the count is **0** — closing the contradiction with SPEC-081's "a tightened predicate inside an existing function counts".
- [ ] Given commit `7949ccb`'s own diff as a committed fixture under `tests/fixtures/gate_evidence/`, when the phase runs, then the verdict is **no longer** the byte-identical gate-free line: it reports the gate, or it names which remaining boundary suppressed it (vocabulary -> ISSUE-086, attribution -> this issue). The test asserts the exact string, so the composition of the two classes is pinned rather than narrated.
- [ ] Given ISSUE-081's AC-3 non-gate diff fixture, when the widened detector runs, then the gate count is **0**, unchanged; and given the whole tree, the gate count is re-measured against the recorded base of **124**, the delta stated as a number, and every addition hand-classified true/false positive. A widening admitting >=**2** false positives of the non-gate kind is rejected against SPEC-081's own rollback trigger.
- [ ] Given each widening that ships, when it is mutated out one at a time, then at least **1** test fails per widening, and at least **1** failing test drives the real consumer `bash scripts/checkpoint.sh --skill review --phase gate-evidence` rather than `analyze()` alone — every new defence pinned in the disarm direction and through its real consumer.
- [ ] Given a diff in which added module-level lines follow an added `def` in the same file, when `analyze` runs, then those lines are attributed either to no symbol or to their true enclosing scope and never to the preceding `def`, pinned on the measured case: over `scripts/verify_gate_evidence.py`'s own `ce5538c` diff, `check` is **absent** from `{g.symbol for g in report.gates}`, rewording the comment at attributed-index **281** does not change the verdict, and a genuine gate added in the same diff is still present.
- [ ] Given the two measured style pairs — (i) `_attributed_by` versus `_is_strict_ancestor`, structurally identical and differing only in that `_attributed_by`'s signature wraps across lines, and (ii) a predicate written as one boolean expression versus the same behaviour written with a statement-level `if`, when `detect_gates` runs over a diff adding both members of a pair, then both members are classified identically, or the gate-free verdict names the style axis (signature wrapping; expression-level conditionals) as unsearched, asserted on `{g.symbol for g in report.gates}` for both members so a classification that turns on typesetting cannot pass silently.

#### Implementation Notes
- Do the verdict-vocabulary fix **first** and ship it even if a widening is later deferred: it is the half that converts a silent miss into a disclosed boundary, and it is the amendment's binding requirement. The widenings are the optional half.
- `scripts/verify_gate_evidence.py`'s `detect_gates` filters on `path.endswith(".py")` and attributes through added `def` lines or the hunk hint; the `def`/`class` control pair in the amendment localises the attribution defect to the hunk-hint resolution, so start there rather than in `_parse`.
- Review lesson 4's second clause binds every assertion here: an absence-guard must be mutation-tested with the string that was actually removed, and the ISSUE-081 review already measured the failure mode — `test_a_mutated_post_fix_diff_still_passes` held with detection fully dead because it guarded only that the gate's *definition* text survived. Every new boundary test must assert **presence** in `{g.symbol for g in report.gates}`, never only the absence of a finding.
- A deliberately vocabulary-blind fixture set is what makes this issue measurable while ISSUE-086 is still open: use `return 1` / `sys.exit(1)` / `raise …Error`, never `return None`. If a fixture here needs `return None` to fire, the fixture is testing 086's class and belongs there.
- `skills/review/SKILL.md` is **generated**; write the wording in `skills/review/SKILL.md.tmpl` and regenerate, or `tests/test_gen_skills.py` will fail on template-to-generated drift.
- Open questions, stated rather than filled in: (a) how many gates currently live at module level or in the kit's `.sh` scripts is **unmeasured** — only the existence of 8 `.sh` scripts is on record, so the recall value of each widening is unknown; (b) the whole-tree gate-count delta for each widening is **unmeasured** and must be taken before any widening is chosen, since the base of 124 was measured under `def`-scoped Python-only detection; (c) whether shell refusals need their own vocabulary (and therefore a SPEC) is undecided — see the escalation trigger on the `Spec:` field.
- Split trigger: if boundary 2 (non-Python sources) turns out to need a shell-specific conditional and refusal vocabulary, land boundaries 1, 3, 4 plus the verdict fix in this issue and file a durable carrier for boundary 2 rather than growing this one past its estimate.
- Second split trigger, from the 2026-10-24 amendment: boundaries **9** and **10** are the style-axis widenings, both Medium, and both require AC-7's whole-tree re-measure before they can be chosen at all. If the verdict fix plus boundaries 1-6 consume the estimate, land those and file a durable carrier for 9 and 10 rather than growing this issue past its size.

#### Tests
- [ ] Occurrence-count assertion: `no gate-adding change` appears 0 times across the four files named in AC-1; the generated SKILL matches its template.
- [ ] Module-level gate fixture: asserted against the exact chosen verdict string, with `assert <symbol> in {g.symbol for g in report.gates}` on the widen branch.
- [ ] `scripts/checkpoint.sh`-shaped shell gate fixture: asserted against the exact chosen verdict string.
- [ ] `scripts/test_runner.py` source-file fixture: asserted against the exact chosen verdict string, calling the single `is_test_path` oracle.
- [ ] `class`-hinted hunk fixture, single added `if …: return 1` in a pre-existing function: 1 gate, attributed to the enclosing function; `def`-hint control case still detected (the pair that isolates the mechanism).
- [ ] Fixture replay of commit `7949ccb`: verdict is not the byte-identical gate-free line.
- [ ] Non-gate diff fixture: 0 gates, no new obligation.
- [ ] Per-widening disarm mutation: each widening mutated out individually, each killing >=1 test, with >=1 kill observed through `scripts/checkpoint.sh --skill review --phase gate-evidence`.
- [ ] Attribution-window fixture, taken from `scripts/verify_gate_evidence.py`'s own `ce5538c` diff: `check` absent from `{g.symbol for g in report.gates}`, a genuine gate in the same diff still present, and rewording the comment at attributed-index 281 asserted **not** to change the verdict — the mutation that proves the comment is no longer load-bearing.
- [ ] Comment-as-code pair: a diff whose only `REFUSAL_PATTERNS` hit sits inside a `#` comment reports 0 gates, while the byte-identical text as code reports 1 — the pair, never the absence alone (review lesson 4).
- [ ] Style-pair fixtures: wrapped-vs-unwrapped signature (`_attributed_by` / `_is_strict_ancestor`) and one-expression-vs-statement-`if`, each asserted on `{g.symbol for g in report.gates}` for **both** members; whole-tree gate count re-measured against AC-7's base of **124** before either widening is chosen, every addition hand-classified.

#### Rollback
`git revert` the PR. The verdict-vocabulary half is wording plus a generated-template regeneration, so reverting restores the misleading `no gate-adding change` line — which is the defect, not a safe state; prefer reverting a widening and **keeping** the wording fix. Each widening is independently revertible: reverting one restores today's silent miss for that boundary only, which under-detects and therefore cannot block an honest review. If a widening is reverted, the verdict line must be updated in the same commit to re-disclose the boundary it stops searching, or the revert reintroduces the false claim this issue exists to remove.

---

### ISSUE-088: Decide the successor mechanism for the disarm-DIRECTION obligation, or decline the property outright

> Durable carrier for **SPEC-081 amendment decision 8** (2026-10-24), filed because a deferred finding is only real if it has a durable carrier and a PR body is not one (review lesson 15). The 2026-10-24 tier split (decision 6) keeps `missing-disarm-battery` blocking — it is decidable, firing only when `attributed == []` — and demotes `missing-refusal-direction` and `missing-composite-pin` to **advisory**, because both route through `_refusal_shaped` and predicate polarity is not decidable. **The split makes the gate truthful; it does not make it effective against an arm-only author.** An arm-only author's tests do call the gate and do carry a vacuity guard, so they are *attributed* and never trip the decidable half; what they trip is `missing-refusal-direction`, which now advises. **The exact authoring shape that shipped four consecutive fail-opens passes `review/gate-evidence` with a printed note.** This issue owns the decision about what, if anything, replaces the lost property.
>
> **This is a DECISION issue first (SPEC required), not an implementation issue.** Four measurements, all already taken, are the evidence that a better regex is the wrong answer — this issue must not be read as "tighten the direction predicate":
>
> 1. **Polarity is undecidable for a detector-shaped gate.** For a detector, the disarm direction is correctly written `assert detected is True` — the arm-shaped expectation **is** the refusal. No lexical rule can resolve this; it depends on the gate's semantics.
> 2. **The credited-assertion census is mostly noise.** Over this repo's own **4047** assert lines, **598 (14.8%)** are credited as refusal assertions, and about **40%** of the credited lines are bare `== 1` / `== 2` counts that say nothing about refusal.
> 3. **The committed decisive fixture returned to `exit 0` through the real consumer** on batteries whose only "refusal" was `assert response.status_code == 200` — 2xx is success, and `_refusal_shaped` hard-codes non-zero-int-means-refusal.
> 4. **The direction predicate's hand-classified per-battery misclassification rate is 16 of 27** (recorded by the 2026-10-14 amendment).
>
> **The candidate successor named by the amendment: attestation plus a reviewer obligation** — a per-gate declaration naming the test that carries the refusal and the polarity that test asserts, checked by a human reviewer who is *told which gates were detected*, with the **detection** half (decidable, already works) feeding it the gate list mechanically.
>
> **The tension this issue must resolve rather than paper over.** SPEC-081 already measured attestation-shaped mechanisms at **0 of 4**: Option A (prose obligation, native-memory lesson live for 2 of the 4) is 0 of 4, and Option D (PR-body checklist) is 0 of 4 because all four PR bodies were conscientious and accurate-sounding. A successor that is *only* an attestation therefore repeats a measured failure. The one thing that distinguishes the candidate is that the detection half supplies the gate list **mechanically**, so the obligation is not self-reported from nothing. The SPEC must argue that difference with a stated falsifier, or decline the whole property explicitly. A third deferral is not an outcome.

> **AMENDMENT — 2026-10-31 (orchestrator).** ISSUE-081 was **dropped unmerged**, so `Depends-On` moves to `none` and the consequence must be stated plainly: **there is no detection half on main for this issue to consume.** On the ADOPT branch this issue therefore owns landing it, lifting from the retained `issue/ISSUE-081-gate-evidence` branch rather than re-authoring it. On the DECLINE branch nothing needs landing, and the limitation is written into `docs/specs/SPEC-081.md` (already on main at Status `superseded`) and into the user-facing phase text.
>
> **The hand-off clarification that makes ADOPT tractable:** a mechanism that hands a human the list of gates a PR adds needs **detection only, not attribution.** All six of the re-review's disarms live in attribution, and two of them fabricate *blocking* findings on honest PRs — but none of that transfers, because "which test carries this gate's refusal" becomes the declaration a person makes rather than a string the engine guesses. Lift detection; leave attribution behind.
>
> **The falsifier this issue must state is now sharper.** The re-review measured the blocking half at **0 of 6** and showed five of six misses are *detection* failures. A successor whose gate list is supplied by today's detection would therefore present a human with an **empty list** on five of six historical cases — Option A's 0-of-4 failure wearing a mechanical badge. The ADOPT branch must either show, measured per instance, that detection's recall is adequate for the declaration use case, or widen detection as part of this issue with that widening's own disarm test. Asserting "mechanically supplied, therefore different" without the measurement is the outcome AC-4 forbids.

> **AMENDMENT — 2026-10-31 (close, team-lead).** Discharges **SPEC-088 Open Question 2**, which asked for an issue-level amendment rather than a silent claim of coverage. Outcome: **DECLINE**, recorded in `docs/specs/SPEC-088.md` at `Status: accepted`; review PASS on PR #145.
>
> **This issue has EIGHT acceptance criteria, not seven.** The orchestration brief and SPEC-088's own AC-audit heading both said seven; the block below contains 8 `- [ ]` AC bullets, counted independently by the reviewer and by team-lead. The SPEC's audit *body* enumerates AC-1…AC-8 correctly, so only the heading was wrong, and it was corrected in review.
>
> **Four ACs were authored against a tree that does not exist, and are hereby recorded as unmeetable rather than met.** ISSUE-081 was dropped unmerged after these ACs were written, so the artifacts they name never reached main. Measured at `cc9fe5d`:
> - **AC-4 — VACUOUS.** `scripts/verify_gate_evidence.py` is absent from main, so `_refusal_shaped`, `REFUSAL_PATTERNS`, `_CONSUMER_RE` and `BLOCKING_KINDS` cannot be byte-changed. The intent (do not touch the rejected predicate) is honoured trivially — the PR changes **0** files under `scripts/` — and is asserted in the SPEC's prose rather than by a test that could never fail.
> - **AC-5 — UNROUTABLE.** `bash scripts/checkpoint.sh --skill review --phase gate-evidence` exits **2** with `unknown phase`; 12 review phases are registered and `gate-evidence` is not among them.
> - **AC-7 — UNROUTABLE.** `tests/fixtures/gate_evidence/` does not exist on main, so the four-fixture 1/1/0/1 replay has nothing to replay.
> - **AC-3 — SPLIT three ways.** Its SPEC-081 half is **met** (Decision 11 states both required limitations verbatim). Its user-facing-phase-text half is **unroutable**: there is no phase and no text, and describing the limits of a gate that does not exist would itself be a false claim. Its occurrence-count half is **vacuous**: `git grep` returns **0** occurrences across `skills/review/SKILL.md.tmpl`, the generated `skills/review/SKILL.md` and `agents/team-lead.md` — but that 0 was produced **by ISSUE-081's drop, not by any edit this issue makes**, so the occurrence-whitelist is over the empty set. Declining to write that test is the correct call, not an evasion: a guard asserting the absence of strings that were never present passes trivially and can never fail, which is the manufactured-record pattern retired in `2a93d09`.
>
> **AC-2 and AC-6 are ADOPT-conditional** and do not bind a DECLINE. AC-2 was nonetheless satisfied in the form the DECLINE branch can satisfy it: the SPEC records both the ADOPT falsifier *and* a symmetric re-opener for the decline, so the verdict is falsifiable from both sides. AC-6 had nothing to mutate out, since no hand-off seam was landed — stated rather than silently skipped.
>
> **AC-1 and AC-8 bind and are met.** AC-8 was initially claimed `met` while 4 of 7 Open Questions named only a *role*; the review caught this as a High finding, and the four are now discharged — Open Questions 1 and 7 by **ISSUE-100**, Open Question 6 by **ISSUE-101**, and Open Question 2 by this amendment. Three were already owned by ISSUE-087.
>
> **No AC was re-scoped to make it passable.** The unmeetable ones are recorded as unmeetable. A future PR proposing to revive this mechanism should read AC-4/5/7 as describing ISSUE-081's tree and consult **ISSUE-100**, which owns whether any of that tree returns.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-088.md
- PRD-Ref: none (kit self-development; SPEC-081 amendment decision 8 carrier. Native-memory review lessons: "a deferred finding is only real if it has a durable carrier — a PR body is not one", "work added to satisfy a request for a DECISION ships without acceptance criteria", "a newly added defence must be tested in the DISARM direction and through its real consumer", "a hand-rolled parser must match the oracle's edge cases AND its intended boundary — prefer an occurrence-whitelist to a phrasing blacklist")
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-088-disarm-direction-successor
- GH-Issue: 144
- PR: https://github.com/pillip/claude-dev-kit/pull/145
- Depends-On: none

#### Goal
The disarm-**direction** property has an owner and a written verdict: either a successor mechanism is adopted with a measured argument for why it is not the attestation shape SPEC-081 already measured at 0 of 4, or the property is declined outright and `review/gate-evidence` is recorded — in SPEC-081 and in its user-facing text — as permanently limited to its decidable half.

#### Scope (In/Out)
- In:
  - **A SPEC whose Decision is one of exactly two outcomes**: ADOPT a named successor mechanism for the disarm-direction property, or DECLINE the property. The three measurements above are inputs to that choice, not a tuning backlog.
  - On the ADOPT branch: the measured argument that separates the successor from Option A (**0 of 4**) and Option D (**0 of 4**), naming what the detection half supplies that neither prior had, plus the one mechanical seam that makes the claim real — the detection half emitting a per-gate declaration slot into the phase output — and that seam's disarm-direction test through the real consumer.
  - On the DECLINE branch: writing the limitation into SPEC-081 and into the user-facing phase text, so no artifact claims the phase enforces direction.
  - Resolving SPEC-081's `ISSUE-088` Open Question entry either way, with a one-line pointer to the Decision.
- Out:
  - **Re-tightening `_refusal_shaped`, `REFUSAL_PATTERNS`, or the direction regex.** The four measurements are the evidence that a better regex is the wrong instrument; a PR that edits those vocabularies fails AC-4 by construction.
  - **Re-opening the tier split.** Decision 6 stands: `BLOCKING_KINDS` membership is unchanged by this issue, in either direction, and the phase stays out of `ADVISORY_PHASES`.
  - ISSUE-084's duplicated-oracle decision; ISSUE-085's backfill of the ten unevidenced shipped gates; ISSUE-086's refusal vocabulary and attribution repair (blocked behind repairing attribution); ISSUE-087's detection boundary, verdict vocabulary, and the self-application-criterion question. This issue **consumes** whatever detection half those leave and must not pre-empt any of them.
  - A general attestation framework for other review phases. The subject is `review/gate-evidence`'s detected gates and nothing else.
  - SPEC-081's 5th-PR tuning Open Question (`MIN_VARIANTS`, refusal vocabulary).

#### Acceptance Criteria (DoD)
- [ ] Given SPEC-088 at `Status: accepted`, when its Decision section is read, then it records exactly one of two outcomes — **ADOPT** a named successor mechanism or **DECLINE** the disarm-direction property — and the unchosen branch is recorded together with the measurement that rejected it. A Decision that defers the choice to a further carrier fails this AC.
- [ ] Given the **ADOPT** branch, when the Decision is read, then it states in writing why the successor is not Option A (**0 of 4**) or Option D (**0 of 4**), names the mechanical property that distinguishes it (the detection half supplies the gate list rather than the author self-reporting from nothing), and states the **falsifier** — the observation that would prove the successor is Option D with extra steps. A Decision asserting the difference with no falsifier fails this AC.
- [ ] Given the **DECLINE** branch, when the review path's artifacts are read, then SPEC-081 and the user-facing phase text both state that `review/gate-evidence` is permanently limited to the decidable half (a gate with **no attributed battery at all**) and that the arm-only authoring shape is **not** caught; and the exact claim strings this issue removes occur **0** times across `skills/review/SKILL.md.tmpl`, the generated `skills/review/SKILL.md`, `agents/team-lead.md` and the rendered verdict strings in `scripts/verify_gate_evidence.py` — asserted as an occurrence count over the literal strings actually removed (an occurrence-whitelist), never as a phrasing blacklist.
- [ ] Given the impl PR's own diff, when `scripts/verify_gate_evidence.py` is inspected, then `_refusal_shaped`, `REFUSAL_PATTERNS`, `_CONSUMER_RE` and `BLOCKING_KINDS` are **byte-unchanged** — this issue changes the mechanism that carries the property, not the predicate the measurements already rejected, and not the tier split that created the residual.
- [ ] Given a detector-shaped gate fixture whose genuine disarm battery is written `assert detected is True`, when the shipped branch runs through `bash scripts/checkpoint.sh --skill review --phase gate-evidence`, then **exactly one** of these holds and a test asserts which, by the exact rendered string: the successor surfaces a per-gate declaration slot naming that gate, **or** the output states that the direction property is not enforced for it. Today this class is the permanently undecidable one the amendment concedes, so pinning the chosen behaviour is what stops it being narration.
- [ ] Given the **ADOPT** branch, when the gate-list hand-off is mutated out (detected gates no longer reach the declaration surface), then at least **1** test fails, and at least **1** of the failing tests drives the real consumer `bash scripts/checkpoint.sh --skill review --phase gate-evidence` rather than `analyze()` alone — the successor's own new defence is pinned in the disarm direction and through its real consumer.
- [ ] Given ISSUE-081's four committed fixtures, when they are replayed after this change, then the exit codes are unchanged at `issue_078_pre_fix` **1**, `issue_078_post_fix` **1**, `issue_074_non_gate` **0**, `issue_056_colliding_main` **1**, and the per-fixture blocking/advisory finding split is identical to the post-split table — a successor that re-tiers anything as a side effect fails this AC.
- [ ] Given this issue closes, when SPEC-081's Open Questions and `issues.md` are read, then the `ISSUE-088` entry is marked resolved with a pointer to the Decision, and every residual this issue does not close carries its own named durable carrier rather than prose — including, on the ADOPT branch, how the successor's own failure rate will be measured after it lands.

#### Implementation Notes
- Read `docs/specs/SPEC-081.md` `## Amendment — 2026-10-24` decisions **6** and **8** before anything else. Decision 6 is what makes this residual exist; without the tier split there is no advisory direction finding to succeed.
- Review lesson 14 is why the SPEC is the deliverable and not a preamble: work added to satisfy a request for a *decision* ships without acceptance criteria, and that is where the defects are. The ACs above exist so the decision's artifact has them before any code is written.
- The honest framing of the ADOPT case, which the SPEC must either sustain or abandon: Options A and D failed as **unassisted** obligations — a prose lesson nobody re-reads and a checklist filled in from memory. The candidate's only structural difference is that the gate list arrives mechanically from a detection half that is decidable and already works. If a reviewer can satisfy a per-gate declaration without opening the named test, the successor **is** Option D, and the SPEC should say so and decline.
- `BLOCKING_KINDS` is the single source of truth for the tier (amendment decision 6). If the successor renders anything, derive from it; a kind that is advisory in the renderer and blocking in the consumer — or the reverse — is a new fail-open of exactly the shape ISSUE-081 exists to stop.
- `skills/review/SKILL.md` is **generated**; write any wording in `skills/review/SKILL.md.tmpl` and regenerate with `python3 scripts/gen_skills.py`, or `tests/test_gen_skills.py` will fail on template-to-generated drift.
- Do **not** state the successor's self-run as a required output number. ISSUE-087 recorded the measured hazard: an instruction to make a self-application figure come out at a particular value created an incentive to write code the detector could not see. Ask for the self-run to be reported and explained.
- Split trigger: if the ADOPT branch's implementation grows beyond the SPEC plus the gate-list hand-off and its tests, land those two here and file a durable carrier for the rest rather than pushing past the estimate. A successor shipped half-measured is the failure this issue was filed to avoid.
- Open questions, stated rather than filled in: (a) **who the reviewer obligation binds on the primary review path** is unmeasured — the correctness dimension is delegated to a runtime skill whose prompt the kit does not own (SPEC-081 Context), and on CC 2.1.224 a `Skill` grant does not imply provisioning (ISSUE-072); (b) whether a per-gate **polarity declaration** subsumes the existing `GATE-EVIDENCE-EXEMPT(<symbol>)` escape or duplicates it is undecided — SPEC-081's final Open Question asks the same thing from the other end, and two overlapping escapes are worse than one; (c) the attestation's own failure rate **cannot be measured from history**, because no attestation surface has ever run in this repo, so the SPEC must state how it will be measured after landing instead of claiming a rate.

#### Tests
- [ ] `python3 scripts/validate_spec.py docs/specs/SPEC-088.md` exits 0 — at least 2 options, each carrying a measurable trade-off line.
- [ ] Four-fixture replay: exit codes 1 / 1 / 0 / 1 and the per-fixture blocking-vs-advisory finding split identical to the recorded post-split values.
- [ ] Detector-shaped gate fixture (`assert detected is True` as the genuine disarm battery): the chosen behaviour asserted as an exact rendered string through the real consumer.
- [ ] ADOPT branch only — gate-list hand-off test plus its disarm mutation, with at least 1 kill observed through `bash scripts/checkpoint.sh --skill review --phase gate-evidence`.
- [ ] DECLINE branch only — occurrence count of each exact removed claim string is 0 across the four named artifacts, and the generated `skills/review/SKILL.md` matches its template.
- [ ] No-tax regression: `issue_074_non_gate.diff` stays at 0 gates / 0 findings / exit 0 — a successor must cost an ordinary PR nothing.

#### Rollback
`git revert` the PR. On the **ADOPT** branch, reverting removes the declaration surface and returns the direction property to today's advisory printed note — the post-split state, which under-enforces but cannot block an honest review, so the revert is safe in the over-detection direction. On the **DECLINE** branch, reverting restores text that over-claims what the phase enforces, which is the defect rather than a safe state; prefer re-landing the wording over reverting it. In **neither** case may a revert move a finding kind between tiers: `BLOCKING_KINDS` is untouched by this issue, and a revert that changes it has reverted decision 6 by accident.

---

### ISSUE-089: Decide what corroboration makes it safe to resolve trunk through the remote-tracking ref — a bare branch name binds to the stale LOCAL `main`

> Durable carrier for a **Medium defect measured during ISSUE-081's 2026-10-24 rework**, filed because a deferred finding is only real if it has a durable carrier and a PR body is not one (review lesson 15). It is a **wrong-subject / false-BLOCK** risk, not a fail-open: the resolved base is too WIDE, and a wider subject can only ADD findings on the review path.
>
> **The defect.** `_default_branch()` reads `git symbolic-ref refs/remotes/origin/HEAD` and then throws away the one part that disambiguates it: `.rsplit("/", 1)[-1]` turns `refs/remotes/origin/main` into the **bare** name `main`. Its fallback loop is local-first by construction too — it verifies `refs/heads/{name}`. Every caller then resolves that bare name through git's DWIM order, which reaches `refs/heads/<name>` — the **local** branch — before any remote-tracking ref. On a clone where the branch was forked from `origin/main`'s tip while the local `main` lags behind, `merge-base HEAD main` is strictly more ancestral than `merge-base HEAD origin/main`, so the resolved diff base is the **stale local `main`** and the diff charges the branch with trunk commits it did not author.
>
> **Measured, not reasoned about: a bare ref name does not DWIM to `refs/remotes/origin/<name>`.** After only `git update-ref refs/remotes/origin/decoy HEAD`, `git merge-base HEAD decoy` fails with `fatal: Not a valid object name decoy`. A same-named **local** ref is required for the bare spelling to resolve at all, which is why the local branch always wins the resolution.
>
> **Two subjects, one of them shared with the implement phases.** `_gate_evidence_diff` feeds the blocking `review/gate-evidence` phase. `_changed_files_vs_base` feeds `implement/code` (advisory per ISSUE-031) and `implement/red` + `implement/tests-written` (**both blocking**). The fourth `_default_branch()` caller, `verify_ship_smoke`, compares branch **names** and is unaffected by resolution.
>
> **The wrong subject is SILENT.** `_widest_trunk_base` cannot see this shape: it adopts a candidate only when that candidate's merge-base is a **strict ancestor** of the resolved one, and here `origin/main`'s merge-base is a **descendant**. Nothing is selected, `_BASE_WIDENED_DISCLOSURE` never prints, and the run is byte-identical to an honest one.
>
> **Why it was not fixed inside ISSUE-081.** The obvious fix — resolve trunk through the remote-tracking ref — **narrows** the subject, and SPEC-081's 2026-10-24 amendment, decision 9 / **AC-9.3**, forbids narrowing: that AC exists precisely because an ancestor base narrowing the subject is how a gate hides. ISSUE-081 therefore landed the never-narrow rule — corroborate against `_TRUNK_CORROBORATION_TIERS` (remote-tracking candidates in tier 1, local names only as a fallback), take the more ancestral merge-base, print a `WARN:` disclosure on disagreement — and pinned the ordering with `test_consulting_a_local_trunk_first_would_false_block_that_repo`, which flattens the tiers on an honest repo and observes the resulting false block. It left this tension **open**: resolving it needs a decision about what corroboration makes narrowing safe, and **no ISSUE-081 acceptance criterion names it** (review lesson 14 — work added to satisfy a request for a decision ships without acceptance criteria, and that is where the defects are).
>
> **The never-narrow rule's own disclosed residual, carried here unchanged:** an author who rewrites **every** local trunk ref can still narrow the subject. There is no offline fix — every ref this process can read lives in the author's own clone.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-081 2026-10-24 rework residual — the base-**RESOLUTION** half of AC-9.3's never-narrow rule, which ISSUE-081 could not close without a decision. Native-memory review lessons: "work added to satisfy a request for a DECISION ships without acceptance criteria", "a deferred finding is only real if it has a durable carrier — a PR body is not one", "a newly added defence must be tested in the DISARM direction and through its real consumer", "a hand-rolled parser must match the oracle's edge cases AND its intended boundary")
- Priority: P2
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-081

#### Goal
How trunk is **resolved** — not merely corroborated — is decided and written down: either the diff base becomes the branch's real fork point under a stated precondition that provably cannot narrow the subject, or the SPEC records, with its measurement, that never-narrow wins and the stale-local-trunk subject is accepted and disclosed.

#### Scope (In/Out)
- In:
  - **A SPEC whose Decision names exactly one resolution rule**, weighing at least these three candidates with the consequence of each stated as a measurement rather than a preference: (a) resolve remote-first **only when** the remote-tracking ref is a strict **DESCENDANT** of the same-named local ref — the honest-stale shape; (b) keep never-narrow unchanged and accept the wrong-subject cost, with its blast radius written down; (c) leave the resolution alone and **disclose** the local/remote divergence instead.
  - The chosen behaviour implemented at the **resolution** seam (`_default_branch`, or a resolver it feeds), and holding for **both** consumers — `_gate_evidence_diff` and `_changed_files_vs_base` — **or** explicitly scoped to one with the reason written down and the scoped-out caller's unchanged behaviour pinned by a test. ISSUE-081 left `_changed_files_vs_base` byte-unchanged on purpose; "still unchanged" must be a pin, not a silence.
  - Real-git tests in **both** directions: the honest-stale fork must stop being charged with the trunk's commits, **and** a mid-branch decoy ancestor must still be unable to narrow the subject — AC-9.3 survives the fix.
  - A four-fixture replay proving the tier split is untouched.
  - Recording whatever residual the chosen rule leaves, with its own carrier if it is not closed here.
- Out:
  - **ISSUE-081's tier split and `BLOCKING_KINDS`.** Decision 6 stands; this issue changes which commit the subject starts at, never which finding kinds block.
  - **`_TRUNK_CORROBORATION_TIERS`' ordering as a tuning exercise.** Reordering or flattening the tiers is the measured false block, not a fix.
  - ISSUE-084 (duplicated oracle), ISSUE-085 (backfill), ISSUE-086 (the `return None` under-detection class and attribution), ISSUE-087 (detection boundary and verdict vocabulary), ISSUE-088 (the disarm-direction successor mechanism). This issue consumes whatever detector those leave.
  - Converting `verify_ship_smoke`'s **name** comparison into a ref resolution.
  - A repo-wide `ruff` pass. `ruff` is not in the project's `dev` extra and nothing runs it; folding a lint sweep into this diff would bury the one seam under formatting noise.

#### Acceptance Criteria (DoD)
- [ ] Given SPEC-089 at `Status: accepted`, when its Decision section is read, then it names **exactly one** resolution rule and records each rejected candidate together with the measurement that rejected it — including the `fatal: Not a valid object name decoy` result that proves a bare name cannot reach `refs/remotes/origin/<name>`. A Decision that defers the choice to a further carrier fails this AC.
- [ ] Given a real git repo in the honest-stale-fork shape — fixture-pinned by sha: `main` resolves to a commit that is **not** the fork point, `merge-base HEAD main` is a **strict ancestor** of `merge-base HEAD origin/main`, and the commits between them add a trunk-authored, unevidenced gate the branch never touched, when the phase runs through `bash scripts/checkpoint.sh --skill review --phase gate-evidence`, then the trunk gate's symbol is **absent** from the output and the exit code matches the same repo diffed from its real fork point. Today that repo is charged with the trunk's gate.
- [ ] Given the same honest-stale-fork repo with the chosen rule live, when the run completes, then **exactly one** of these holds and a test asserts which by the exact rendered string: the resolution changed and a disclosure names both refs and both 12-char shas, **or** the resolution is unchanged and the output states that the local and remote trunk refs disagree. A resolution that changes **silently** fails this AC — a narrowing that prints nothing is what AC-9.3 exists to forbid.
- [ ] Given ISSUE-081's mid-branch decoy attack replayed over both `_DECOY_SHAPES` on identical gate bytes, when the real consumer runs after this change, then the verdict is still `False`, the gate symbol is still reported, the gate-free line is still absent, and `_BASE_WIDENED_DISCLOSURE` is still printed — the AC-9.3 property is unchanged by the fix, asserted against the module constant rather than a re-typed literal.
- [ ] Given the chosen rule is the strict-**DESCENDANT** precondition, when a decoy is constructed that **satisfies** that precondition (a remote-tracking ref written to a commit that descends from the local trunk yet sits mid-branch), then the subject is still not narrowed past the branch's earliest commit — or the SPEC names this as a residual with its own carrier and a test pins the conceded behaviour. The precondition's safety must be **demonstrated by a decoy**, never asserted in prose.
- [ ] Given the same honest-stale-fork repo, when `_changed_files_vs_base(wt_path, <resolved base>)` is called, then **exactly one** of these holds and a test asserts which: the trunk-only paths are absent from the returned set, **or** the PR states which caller was deliberately scoped out and why, and a test pins that caller's byte-unchanged behaviour so the exclusion is a recorded decision rather than an oversight.
- [ ] Given ISSUE-081's four committed fixtures, when they are replayed after this change, then the exit codes are unchanged at `issue_078_pre_fix` **1**, `issue_078_post_fix` **1**, `issue_074_non_gate` **0**, `issue_056_colliding_main` **1**, and the per-fixture blocking/advisory finding split is identical to the recorded post-split table.
- [ ] Given the shipped resolution rule, when it is mutated out, then at least **1** test fails, and at least **1** of the failing tests drives the real consumer `bash scripts/checkpoint.sh --skill review --phase gate-evidence` rather than a helper alone; and `tests/test_gate_evidence_contract.py::test_consulting_a_local_trunk_first_would_false_block_that_repo` and `::test_a_stale_local_trunk_is_not_consulted_and_discloses_nothing` both still pass **unmodified** — if the chosen rule requires editing either, the PR says so and the edit is reviewed as a change to AC-9.3.

#### Implementation Notes
- Read SPEC-081's `## Amendment — 2026-10-24` decision **9** / AC-9.3 and `_widest_trunk_base`'s docstring before touching anything. Without that context the obvious patch looks free; it is the direction the amendment forbids.
- The information needed is already in hand and discarded: `_default_branch()` has the fully-qualified `refs/remotes/origin/main` in `result.stdout` and `rsplit("/", 1)[-1]`s the `origin/` off. The cheapest ADOPT shape is to stop discarding it — but that is a signature change on a function with **four** callers on `main`, so the SPEC must state whether callers change or a second resolver is added beside it.
- **`_widest_trunk_base` is not the seam.** It corroborates a base that has already been resolved, and it only adopts a candidate whose merge-base is a strict ancestor; in this shape every candidate is a descendant, so it selects nothing and discloses nothing. Any fix placed inside it can only widen further.
- `verify_ship_smoke` compares `_default_branch()` to `git branch --show-current` as a **name**. If the resolver starts returning a qualified spelling, that comparison fails on every clone — pin it, do not discover it in ship.
- Git's DWIM order is the oracle; do not re-derive it from memory. Pin the measurement itself as a test (`git update-ref refs/remotes/origin/decoy HEAD`, then `git merge-base HEAD decoy` -> `fatal: Not a valid object name decoy`), per review lesson 4 — a hand-rolled mirror of an oracle must match the oracle's edge cases, not a recollection of them.
- Fixture work: `tests/test_gate_evidence_contract.py::_repo_with_a_stale_local_trunk` builds the **adjacent but different** shape, where local `main` lags `origin/main` yet both merge-bases agree at the fork point (that is why the defect is invisible there). Add a sibling helper that advances `origin/main` **before** branching, so the fork point is ahead of local `main`; reuse `_init_repo`, `_with_origin`, `_consume`, and assert the distinguishing pins by sha rather than by narrative.
- Review lesson 14 is why the SPEC is the first deliverable: the ACs above exist so the decision's artifact has acceptance criteria before any resolution code is written.
- Do not reach for the tier as a relief valve. If the chosen rule blocks an honest repo, that is an AC-2 failure to be re-measured, not a reason to add `("review", "gate-evidence")` to `ADVISORY_PHASES`.
- Do not fold in the `ruff` cleanup, and do not reformat the two files this diff touches.
- Open questions, stated rather than filled in: (a) whether the strict-descendant precondition can be satisfied by an author who writes part of the branch into the remote-tracking ref is **unmeasured** — that is exactly what AC-5's decoy must settle; (b) whether a too-wide subject can also **credit** the branch with a trunk-authored test file in `implement/tests-written` or `implement/red` (both blocking) is **unmeasured** — if it can, this issue's blast radius gains a fail-open direction it does not currently claim, and the SPEC must say so rather than this block overstating it now; (c) how often the honest-stale-fork shape occurs in practice is unmeasured — this repo was measured on 2026-10-24 in the adjacent shape, where both merge-bases agree.

#### Tests
- [ ] `python3 scripts/validate_spec.py docs/specs/SPEC-089.md` exits 0 — at least 2 options, each carrying a measurable trade-off line.
- [ ] Oracle pin: `git update-ref refs/remotes/origin/decoy HEAD` then `git merge-base HEAD decoy` fails with `fatal: Not a valid object name decoy`, and the same repo with a local `refs/heads/decoy` resolves — the local-wins premise is pinned, not recalled.
- [ ] Honest-stale-fork real-git fixture, through `bash scripts/checkpoint.sh --skill review --phase gate-evidence`: trunk gate symbol absent, exit code equal to the same repo diffed from its real fork point, with the distinguishing sha pins asserted first.
- [ ] Disclosure, both directions: the chosen behaviour's exact rendered string on the divergent repo, and `vc._BASE_WIDENED_DISCLOSURE` **absent** on an honest repo with no divergence.
- [ ] Decoy replay over both `_DECOY_SHAPES`: verdict `False`, gate reported, gate-free line absent, disclosure present — unchanged from ISSUE-081.
- [ ] Descendant-shaped decoy (AC-5): subject not narrowed past the branch's earliest commit, or the conceded behaviour pinned to the exact string the SPEC records.
- [ ] `_changed_files_vs_base` on the same fixture: trunk-only paths absent, or the scoped-out caller's byte-unchanged behaviour pinned.
- [ ] Four-fixture replay: exit codes 1 / 1 / 0 / 1 with the per-fixture blocking-vs-advisory split identical to the recorded post-split values.
- [ ] Resolution-rule disarm mutation, with at least 1 kill observed through `bash scripts/checkpoint.sh --skill review --phase gate-evidence`.
- [ ] `verify_ship_smoke` name-comparison regression: still passes on a clone whose `origin/HEAD` resolves.

#### Rollback
`git revert` the PR. On the review path the revert direction is the safe one: it restores the **wider** stale-local-trunk subject, which over-detects and can only add findings, so it cannot turn a FAIL into a PASS — what it restores is the false block this issue exists to remove. On the **implement** callers the direction of a wider subject is **unmeasured** (open question b), so a revert there is not demonstrably safe and must be re-measured rather than assumed. **Do not revert in halves**: never revert a disclosure while keeping a resolution change, because a resolution that moves the base and prints nothing is precisely the silent narrowing AC-9.3 forbids; if the rule must go, revert the rule and keep the disclosure. A revert must leave `_TRUNK_CORROBORATION_TIERS`' tier ordering and `BLOCKING_KINDS` untouched — a revert that moves either has reverted ISSUE-081's decision 6 or AC-9.3 by accident.

---

### ISSUE-090: Decide how a record ABOUT a detector's trigger can live in the file that detector parses — three self-disarms in one issue

> Durable carrier for the review lesson **"In a file a detector reads, never quote the detector's own trigger verbatim — describe it"**, which reached **Frequency 3 at High** inside ISSUE-081's sprint and whose own entry ends by leaving the carrier question to the orchestrator. The live instance is already fixed; what is unfixed is the structural cause, and closing it changes a safety detector's **acceptance surface**, which is why this is a decision issue rather than a patch.
>
> **The shape.** `docs/sprint_state.md` is simultaneously the home of the watermark field in `## Meta` **and** the file every sprint phase writes narrative records into. `scripts/sprint_queue.py`'s `_WATERMARK_FIELD_RE` is `^[\s ​>+*\-_~`]*roster-watermark[*_~`\s ]*:` — the leading class admits backtick, `>`, `*`, `_`, `~` and whitespace on purpose, per ISSUE-069's "detect broadly, accept narrowly". So an indented, backticked **description** of the field, if the line happens to begin with it, is a field **declaration**.
>
> **Measured 2026-10-25 (ISSUE-081 review).** A PRIOR PHASE's own record contained the descriptive sentence stating that the watermark line in `## Meta` was unchanged, wrapped so the line began with a backtick and the field name. It parsed as a SECOND declaration, the duplicate guard refused the real boundary, and `next-action` reported `[roster-watermark: rejected (2 field lines found, expected exactly one) — fell back to the max rostered ID derivation]`. The boundary had been disarmed, silently, across multiple phases — by prose asserting it was intact. It was harmless **only by luck**: the fallback derived the same ISSUE-081 boundary from the max rostered ID, so all 7 above-boundary issues stayed flagged-not-dispatched either way.
>
> **The precise structural defect, not the instance.** In `parse_roster_watermark` the duplicate-count scan enumerates **every line of the document**, and `_meta_section_bounds()` is consulted only **afterwards**, for the single surviving hit. The **counting window is the whole file** while the **acceptance window is `## Meta`**. A narrative line 1200 lines below `## Meta` can therefore never be honoured — but it can always **veto**. The file will keep accumulating prose about the watermark, so this re-arms on any future phase whose text wraps the field name to a line start.
>
> **Why it is a class, three instances in one issue.** (1) ISSUE-081 attempt 2: the review's own `docs/review_notes/ISSUE-081.md`, once committed, carried a `GATE-EVIDENCE-EXEMPT` marker naming a REAL symbol; the gate collected it and a gate moved from *evidenced* to *waived* because the review wrote the finding down. Fixed then by narrowing exemption collection to `#`-prefixed lines in the gate's own non-test `.py` file — i.e. the structural remedy already has precedent in this repo. (2) The watermark instance above. (3) The reviewer writing the fix note for (2) quoted the offending line verbatim and re-armed it immediately, caught only by re-running the consumer after appending.
>
> **The only thing standing between co-located prose and both detectors today is line anchoring** — `_SPRINT_STATUS_FIELD_RE`'s docstring banks on exactly this (`The sprint Status: running right now` does not match because it starts with `The`). Instance (2) is the proof that the bound is a **line-wrapping accident, not a property**: the same sentence is inert or destructive depending on where the text happened to wrap.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: none
- PRD-Ref: none (kit self-development; learning-loop escalation of the native-memory review lesson "In a file a detector reads, never quote the detector's own trigger verbatim — describe it" (Frequency 3, High, no existing carrier). Related lessons: "a hand-rolled parser must match the oracle's edge cases AND its intended boundary" — which already records the unapplied `_unfenced()` gap as known; "workspace-persisted state consumed by auto-running hooks is untrusted input — validate on read"; "tightening a parser that feeds a state machine must fail CLOSED"; "a newly added defence must be tested in the DISARM direction"; "a deferred finding is only real if it has a durable carrier")
- Priority: P2
- Estimate: 0.5d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
Where the roster-watermark detector will **recognise a declaration** is decided and written down, so that a record written *about* the field in the file the detector parses can no longer veto the real boundary — while a genuine duplicate declaration is still refused.

#### Scope (In/Out)
- In:
  - **A SPEC whose Decision names exactly one recognition rule**, weighing at least these three candidates with the consequence of each stated as a **measurement** rather than a preference:
    - **(a) Confine the counting window to `## Meta`** — compute `_meta_section_bounds()` **before** the `hits` scan rather than after it. Cheapest, and it makes the counting window equal the already-narrow acceptance window. The SPEC must measure what is lost: today an out-of-`## Meta` field line forces a refusal plus an announcement; afterwards it is ignored entirely.
    - **(b) Exclude fenced/indented/blockquoted contexts from detection.** `_unfenced()` already exists in this module and is applied to the `## Issue Progress` scan (`parse_sprint_table`) but **not** here, so the remedy is in-module. **This candidate overturns a recorded decision** and may not be adopted on convenience: `parse_roster_watermark`'s docstring argues fence-blind counting is a deliberate fail-CLOSED choice, because fence-AWARE counting lets an attacker wrap the real field in a fence, add their own beside it, and leave exactly one "real" field — theirs, accepted, with nothing in `reason` to say so. Adopting (b) requires a measurement that defeats that argument, or a bound that keeps it true.
    - **(c) Move the field out of the narrative file** into a dedicated small file nothing writes prose into. Removes the class rather than narrowing it; the SPEC must price the new file's own failure modes (absent/unreadable/stale) against the ISSUE-078 arming predicate, which today keys on a field in a file that is guaranteed to exist.
  - **An explicit decision about the third return value `present`**, not a side effect of the chosen rule. `present` is `True` when a field-shaped line exists ANYWHERE, and both `cmd_next_action`'s dispatch note and ISSUE-078's arming predicate key on it. Narrowing the recognition window narrows `present` too — the SPEC must state whether a stray out-of-window mention should still close the dispatch gate, and a test must pin whichever answer is chosen.
  - The chosen rule implemented at the **recognition** seam in `scripts/sprint_queue.py::parse_roster_watermark`.
  - A **two-direction mutation pin** (see AC-3/AC-4): descriptive prose must not be accepted as a declaration, and a genuine duplicate must still be refused.
  - Recording whatever residual the chosen rule leaves **as a measurement**, with its own carrier if it is not closed here.
- Out:
  - **Any documentation lint, and any test that greps records for forbidden phrasing.** Standing project-owner feedback: tests that check the accuracy of records are issue generators. The fix is structural — narrow what the detector **accepts as a declaration** — not a new record-checking test. A PR that ships a phrasing blacklist instead of a recognition-window change has not done this issue.
  - **`_WATERMARK_FIELD_RE`'s leading-noise class as a tuning exercise.** Removing the backtick from the class is the tempting one-character "fix"; it re-opens ISSUE-069's detect-broadly direction (a decorated forged field stops being seen at all) and is the wrong direction. If the SPEC wants it, it must argue it as a detection change with its own disarm measurement.
  - **Re-opening the gate-evidence exemption-marker instance.** It was fixed in ISSUE-081 attempt 2 and is cited here only as evidence that this is a class with a working precedent.
  - **`_SPRINT_STATUS_FIELD_RE`'s document-wide arming scope.** It is deliberately document-wide and its fail-open classes belong to ISSUE-080. In scope here only as **one sentence in the SPEC** saying whether the chosen rule should later extend to it.
  - Rewriting or re-wording existing `docs/sprint_state.md` records, and the archived sprint-state files.
  - `BLOCKING_KINDS`, the roster derivation fallback, and `_ROSTER_ID_RE`'s value vocabulary.

#### Acceptance Criteria (DoD)
- [ ] Given SPEC-090 at `Status: accepted`, when its Decision section is read, then it names **exactly one** recognition rule and records each rejected candidate with the measurement that rejected it — including, for candidate (b), either the measurement that defeats the docstring's fence-blind fail-closed argument or the bound that preserves it. A Decision that defers the choice to a further carrier fails this AC.
- [ ] Given the defect is reproduced first, when a sentence **describing** the watermark field is appended to `docs/sprint_state.md` outside `## Meta` in the measured shape (line begins with optional indent, a backtick, the field name, then a colon) **before** any fix, then `python3 scripts/sprint_queue.py next-action` reports `rejected (2 field lines found, expected exactly one)` — the regression is observed on `main` and committed as a fixture, not inferred from this issue's prose.
- [ ] **Disarm direction.** Given that same fixture with the chosen rule live, when `next-action` runs, then the reported boundary is `pinned at ISSUE-NNN` with the id read from the real `## Meta` field, and the substring `field lines found` is **absent** from the output.
- [ ] **Duplicate direction (ISSUE-069's hole stays shut).** Given a sprint_state carrying **two genuine declarations inside `## Meta`**, when `parse_roster_watermark` runs, then it still returns `(None, "2 field lines found, expected exactly one", True)` — asserted on all three tuple elements, so narrowing the window cannot silently flip `present` to `False`.
- [ ] Given the fenced-decoy case the docstring defends — the real field wrapped in a code fence inside `## Meta` plus a second field beside it — when the chosen rule runs, then the outcome matches the exact verdict string SPEC-090 records for that input, and the test cites the SPEC line it pins. Whichever way the decision goes, this input stops being undefined behaviour.
- [ ] Given the chosen rule, when the `present` flag's contract is exercised on an out-of-window mention, then `cmd_next_action`'s dispatch note and `validate`'s boundary verdict both match the behaviour SPEC-090 names, asserted by exact rendered string rather than by truthiness.
- [ ] Given the shipped recognition rule, when it is mutated out, then at least **1** test fails and at least **1** of the failing tests drives the real consumer (`python3 scripts/sprint_queue.py next-action` or `validate`) rather than `parse_roster_watermark` alone.
- [ ] Given the existing suite, when it runs after the change, then every pre-existing `parse_roster_watermark` and arming-predicate test passes **unmodified** — if the chosen rule requires editing one, the PR names it and the edit is reviewed as a change to ISSUE-069's or ISSUE-078's accepted behaviour.

#### Implementation Notes
- **The live instance is already fixed, so a regression here is SILENT.** `next-action` currently reports `[roster-watermark: pinned at ISSUE-081 — 7 of 13 Board backlog issue(s) are above it]`, and the offending sentence in `docs/sprint_state.md` was reworded on 2026-10-25 so the line now begins with the field name **not** followed by a colon. The first thing to do is **reproduce the rejection** by re-adding a quoting sentence (AC-2) — do not start from the healthy state, because every instance of this class failed with no warning and an absent warning is not evidence.
- Read `parse_roster_watermark`'s docstring **in full** before choosing. The paragraph on fence-blind counting is not incidental commentary; it is the recorded reason candidate (b) was not already taken, and it reasons in the fail-closed direction.
- The seam is the ordering of two blocks that already exist: the whole-document `hits` comprehension over `_WATERMARK_FIELD_RE`, and the `_meta_section_bounds(lines)` call that currently runs **after** the duplicate check. Candidate (a) is largely a move, not new logic — which is exactly why the SPEC matters more than the diff here.
- `_meta_section_bounds()` returns `(0, 0)` when there is no `## Meta` heading, which makes every field line "outside `## Meta`" and is deliberately fail-closed. If the counting window moves inside those bounds, re-check that the no-heading case still refuses rather than finding zero hits and returning the **absent** verdict — "absent" and "refused" drive different remediation strings in `cmd_validate`, and the absent branch is the one that turns the gate **off**. This is the most likely way to get candidate (a) wrong.
- Per the "tightening a parser that feeds a state machine must fail CLOSED" lesson: list, in the PR body, every input shape the new rule stops recognising, and show for each that the resulting state is refusal or an announced fallback rather than silent acceptance.
- `_unfenced()` lives at the top of the module and returns a `None`-padded parallel list; `parse_sprint_table` is the worked example of using it. If candidate (b) wins, reuse it rather than re-typing a fence scanner — the "a new guard that re-types an existing oracle" problem is ISSUE-084's open question and there is no reason to add an instance of it here.
- Eat the dog food while writing this issue's own artifacts: the SPEC, the review notes and the sprint-state records for this issue all name the field rather than reproducing it in triggering form, and the consumer is re-run after each append. Instance (3) is a reviewer who knew the rule and still re-armed the trap in the sentence describing it.
- Open questions, stated rather than filled in: (a) `cmd_validate`'s remediation string for a refused boundary itself contains the field name followed by a colon, and step 4f logs `errors` into `docs/sprint_state.md`; the leading `'` currently prevents a line-start match, but whether **any** wrap, re-indent or render path can place that token at a line start is **UNMEASURED** — measure it before deciding whether the remediation text needs the same treatment, and do not characterise its direction until you have. (b) Whether the same class is reachable through `_SPRINT_STATUS_FIELD_RE`'s document-wide scan is unmeasured here and is ISSUE-080's surface. (c) How many existing lines across `docs/sprint_state.md` and its archives would match under today's rule is unmeasured — a one-off count is useful input to the decision, but counting them is **not** the deliverable and must not become a committed lint.

#### Tests
- [ ] `python3 scripts/validate_spec.py docs/specs/SPEC-090.md` exits 0 — at least 2 options, each carrying a measurable trade-off line.
- [ ] Pre-fix reproduction fixture (AC-2): the quoting sentence outside `## Meta` yields `rejected (2 field lines found, expected exactly one)` through `next-action` on today's code.
- [ ] Post-fix disarm (AC-3): same fixture yields `pinned at ISSUE-NNN`, with `field lines found` absent from the rendered output.
- [ ] Duplicate refusal (AC-4): two genuine in-`## Meta` declarations still return `(None, "2 field lines found, expected exactly one", True)` — all three elements asserted.
- [ ] No-`## Meta`-heading case: still refuses, and the verdict is the **refused** branch, not the **absent** branch — asserted by the exact remediation string `cmd_validate` emits.
- [ ] Fenced-decoy case (AC-5): exact verdict string pinned to the value SPEC-090 records.
- [ ] `present` contract on an out-of-window mention: `next-action`'s dispatch note and `validate`'s boundary verdict pinned by exact rendered string.
- [ ] Recognition-rule disarm mutation, with at least 1 kill observed through the real CLI consumer.
- [ ] Full pre-existing `parse_roster_watermark` + arming-predicate suite passes unmodified.

#### Rollback
`git revert` the PR. The revert direction is safe for **acceptance**: it restores the wider counting window, which can only refuse more declarations and fall back to the max-rostered-ID derivation — it cannot cause a forged boundary to be honoured. What it restores is the standing veto this issue exists to remove, so the cost of reverting is a recurrence of the silent self-disarm, not a widened dispatch. **Do not revert in halves**: if the recognition change is reverted, revert the `present`-contract change with it, because a narrowed `present` paired with a wide counting window would report "no declaration found" over a document that contains one — the one combination that turns the gate off instead of refusing. A revert must leave `_WATERMARK_FIELD_RE`, `_meta_section_bounds`, ISSUE-069's duplicate refusal and ISSUE-078's arming predicate at their pre-PR behaviour; a revert that moves any of them has reverted another issue's accepted decision by accident.

---

### ISSUE-091: Make the ship path delete both branch refs — `gh pr merge --delete-branch` deleted neither

> **Mandated carrier.** ISSUE-083's AC-6 requires that a separate gap be "**filed as its own issue** rather than left in a PR body", and the iter-1 ship gate recorded ISSUE-083 as blocked until it exists. PR #139's body already asserts the filing in the past tense for something that had not happened, so this issue is also what makes that sentence true.
>
> **Measured, during ISSUE-078's ship.** `gh pr merge --delete-branch` deleted **neither** the local branch (the kit's own worktree still held it) **nor** the remote branch (deleted by hand afterwards). Reproduced in a scratch fixture rather than recalled: both `git branch -d <name>` and `git branch -D <name>` exit **1** with `error: cannot delete branch '<name>' used by worktree at '<path>'`, and the ref is still present afterwards. `gh pr merge --help` documents `-d` as "Delete the local and remote branch after merge" — **measured** against the installed `gh`.
>
> **CORRECTION, measured during ISSUE-083's own ship (2026-10-25) — the LOCAL half of the premise above does not hold on the kit's cleanup path.** `scripts/worktree.sh::cmd_remove` removes the **worktree first** and only then runs `git branch -D`, so the `used by worktree at` failure does **not** occur via `wt_cleanup.sh`. Observed on the ISSUE-083 ship: after `bash scripts/wt_cleanup.sh issue/ISSUE-083-worktree-remote-resolve` the local ref was **gone** (`git show-ref --verify` exit 128) while the **remote** ref survived at `bb02263` (`git ls-remote --exit-code` exit **0**) and had to be deleted by hand. `cmd_remove`'s own comment says `# Clean up the branch (local only)` and it never consults a remote. So the surviving-ref risk in the kit's own flow is **remote-only**; the local-side observation during ISSUE-078's ship was an artefact of the order the steps ran in there, not of `wt_cleanup.sh`. AC-1 still stands as a git-behaviour pin (the `-d`/`-D` refusal is real when a worktree does hold the ref), but AC-2's weight is on the **remote** ref. Note also that ISSUE-083's ship deliberately omitted `--delete-branch`, so it produced **no** fresh measurement of the `gh` flag itself.
>
> **Separate root cause — the verdict ISSUE-083's AC-6 asked for, recorded here as this issue's premise.** Different mechanism (worktree tenancy on the local side, plus a remote-delete step that produced no surfaced error), different layer (the ship path's `gh` invocation, not `scripts/worktree.sh`'s branch resolution), different remedy. ISSUE-083 fixes how a branch is *resolved*; nothing in it touches how a branch is *deleted*.
>
> **The datum that shapes the fix: there is no script-level call site.** `grep -rn 'delete-branch'` over `scripts/` and `skills/` returns **nothing** — **measured**. The deletion lives as prose in `skills/ship/SKILL.md.tmpl:45` ("merge via `gh pr merge` … and delete the branch as usual"), regenerated into `skills/ship/SKILL.md:93`, so it is model-executed and nothing verifies it happened. `verify_ship_cleanup` (`scripts/verify_checkpoint.py:1666`) inspects only `git worktree list --porcelain` for the issue slug and never reads a ref, so a run with both refs surviving prints `PASS: worktree cleaned up for <ID>` — **measured by reading the verifier**.
>
> **Not cosmetic.** A surviving remote branch plus the local ref that `wt_cleanup.sh` → `cmd_remove` then deletes unconditionally is exactly ISSUE-083's precondition — a remote-only branch — manufactured on the next re-create. Both steps of that chain are measured individually; the **composed** chain is **inferred**, and AC-5 exists to measure it.
>
> **The ordering conflict, stated rather than resolved here.** The natural fix — clean the worktree before merging, so the local delete can succeed — conflicts with the skill's current step order (merge is step 4, `wt_cleanup.sh` is step 5). Which order wins is part of this issue's work; the ACs below measure the **end state** so they hold whichever order is chosen.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-083 AC-6 mandated carrier, observed 2026-10-11 during ISSUE-078's ship and re-measured 2026-10-25 in a scratch fixture. Native-memory review lessons: "a deferred finding is only real if it has a durable carrier — a PR body is not one"; "a control whose legitimate quiet output is identical to its defeated output must emit counter-evidence, not just an absence of warnings" — the ship path reports success with both refs still present)
- Priority: P2
- Estimate: 0.5d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-083

#### Goal
After the ship path runs, neither `refs/heads/<branch>` nor `origin`'s `refs/heads/<branch>` survives — or the run exits non-zero naming which one did, so a silently undeleted branch can no longer manufacture ISSUE-083's precondition.

#### Scope (In/Out)
- In:
  - Give the branch deletion a **verified** execution point instead of the prose at `skills/ship/SKILL.md.tmpl:45`, and decide where it sits relative to worktree cleanup (step 4 vs step 5) — the decision is demonstrated by AC-2/AC-3, not by the step numbering.
  - Make the **remote** deletion observable: today its failure produced no surfaced error at all.
  - Tests in `tests/test_worktree.py` (bare-`origin` fixture, already present) and/or `tests/test_verify_checkpoint.py`, offline, with the pre-fix states committed as fixtures.
- Out:
  - `gh pr merge`'s merge strategy, `ship-merge-decision`, and the FINALIZE crash-recovery path (ISSUE-052/073/077 surface).
  - ISSUE-083's branch **resolution** logic and ISSUE-092's resolver decision. This issue changes deletion only.
  - Repos/credentials where the head branch is **not** deletable by policy or lives on a fork — AC-2's named refusal is the correct outcome there; tuning that case is separate.
  - `cmd_remove`'s unconditional `git branch -D` (no merged-check, no remote consult) — recorded by ISSUE-083's AC-6 and carried by ISSUE-092.

#### Acceptance Criteria (DoD)
- [ ] **The premise is pinned, not recalled.** Given a fixture repo with a bare `origin`, a branch `issue/ISSUE-999-x` pushed to it, and a worktree under `.worktrees/` holding that branch, when `git branch -d issue/ISSUE-999-x` and then `git branch -D issue/ISSUE-999-x` are each run from the main checkout, then each exits **1**, each stderr contains `used by worktree at`, and `git show-ref --verify refs/heads/issue/ISSUE-999-x` still exits **0** afterwards.
- [ ] **The end state is both refs gone, or a named refusal.** Given that fixture after the PR is merged, when the ship path's branch-deletion step runs to completion, then `git show-ref --verify refs/heads/issue/ISSUE-999-x` exits **1** **and** `git ls-remote --exit-code origin refs/heads/issue/ISSUE-999-x` exits **2**; or the step exits **non-zero** and stderr names the surviving ref by its full `refs/…` spelling. Exit 0 with either ref still present fails this AC.
- [ ] **Worktree tenancy no longer silently defeats it.** Given the branch is still held by a worktree at the moment deletion is attempted, when the ship path runs, then AC-2's end state still holds, asserted by the same two commands — so the chosen ordering is demonstrated by execution and not by the order of the steps in `skills/ship/SKILL.md.tmpl`.
- [ ] **No new failure on the ordinary path.** Given a merged PR whose branch has no worktree and whose remote ref `gh` already deleted, when the ship path runs, then it exits **0**, emits no refusal line, and `bash scripts/checkpoint.sh --skill ship --phase cleanup --issue <ID>` still prints exactly `PASS: worktree cleaned up for <ID>` and exits 0.
- [ ] **The chain into ISSUE-083's precondition is measured, not inferred.** Given the fixture left in today's post-ship state (local ref present, remote ref present), when `bash scripts/wt_cleanup.sh issue/ISSUE-999-x` then `bash scripts/worktree.sh create issue/ISSUE-999-x` run in sequence, then **today** stderr contains `source=remote-tip` and the new worktree's HEAD sha equals the already-merged remote tip; and with this issue's change live the same sequence cannot reach that state — `git show-ref --verify refs/remotes/origin/issue/ISSUE-999-x` exits **1** and stderr contains `source=new-from-base`. Both halves asserted by sha and by the exact `source=` token.

#### Implementation Notes
- `skills/ship/SKILL.md` is **auto-generated** (its line 7 says so). Edit `skills/ship/SKILL.md.tmpl` and regenerate with `scripts/gen_skills.py`; `tests/test_gen_skills.py` asserts generated content, so an edit to the generated file alone will be reverted by the next regeneration.
- `verify_ship_cleanup` at `scripts/verify_checkpoint.py:1666` is slug-matched against `git worktree list --porcelain` only. If the end state of AC-2 is to be enforced at the checkpoint, that is where it goes — but note the kit-wide constraint that the same verifier runs in repos with no `origin` at all, so an unconditional `ls-remote` there is a new network consult on every ship (the same cost ISSUE-092 must price).
- Ordering matters mechanically: `git branch -D` cannot remove a ref a worktree holds (AC-1). `wt_cleanup.sh` → `worktree.sh remove` already removes the worktree **and** deletes the local ref, so one defensible shape is to let cleanup own the local side entirely and make only the remote delete the ship step's job. That is a candidate, not a mandate — AC-2 holds either way.
- Keep the fixtures offline: `git init --bare` as `origin` plus a clone, mirroring `tests/test_worktree.py`'s existing `remote_repo` fixture. Do not probe against the live repo — the ISSUE-083 review's own self-inflicted incident (two stray worktrees created on `main`) is the precedent.
- Make PR #139's body true as part of this work, or confirm it has already been corrected: it states the filing in the past tense, which is the forged-attestation shape review lesson 6 names.

#### Tests
- [ ] Pre-fix fixture: `git branch -d` and `git branch -D` against a worktree-held branch → exit 1 each, `used by worktree at` in stderr, ref still present.
- [ ] Post-fix end state: local ref absent (`show-ref` exit 1) and remote ref absent (`ls-remote --exit-code` exit 2) after the deletion step.
- [ ] Refusal direction: with the remote ref made undeletable, the step exits non-zero and names the surviving ref — the disarm direction, so a silent skip cannot pass.
- [ ] No-op path: no worktree, remote ref already gone → exit 0, no refusal, `PASS: worktree cleaned up for <ID>` unchanged.
- [ ] Chain pin (AC-5): `wt_cleanup.sh` then `worktree.sh create` → `source=remote-tip` + merged-tip sha today; `source=new-from-base` and no cached remote ref after the fix.
- [ ] Existing `TestRemove` cases in `tests/test_worktree.py` pass unmodified.

#### Rollback
`git revert`. The revert direction is safe in the data sense: it restores today's leftover refs, and nothing that was already deleted is recreated or lost. The **irreversible** direction belongs to the fix — a deleted remote branch cannot be recovered from a clone that no longer carries the ref — so if AC-2's refusal arm is firing in practice, prefer tuning the refusal over adding a force-delete. Do not revert the deletion step while keeping a checkpoint that asserts the end state: that combination turns every ship red.

---

### ISSUE-092: Decide what the worktree branch resolver keys on — the ladder reads a cache artifact of one hard-coded remote

> Durable carrier for the most important follow-up from the ISSUE-083 review: **the ISSUE-083 harm, verbatim, on paths the kit itself walks.** One design defect seen at four seams, all in `scripts/worktree.sh` as PR #139 leaves it. The generalizable form, which is this issue's framing: **when a fix enumerates states, the `else` arm's behaviour for every unenumerated state is the pre-fix behaviour — which makes the fix a special case rather than a resolver.**
>
> 1. **Never-fetched branch — empirically reproduced.** `cmd_create` gates the whole remote path on `git show-ref --verify --quiet refs/remotes/origin/$branch`. A branch that exists on `origin` but has **no** cached remote-tracking ref (`git clone --single-branch`, `actions/checkout`, after `git remote prune origin`, or a branch another agent pushed that this checkout never fetched) therefore takes the `new-from-base` arm: it re-roots onto the caller's HEAD, exits **0**, and announces `source=new-from-base` for a branch that does exist on the remote. Stated honestly: this is **spec-conformant** — ISSUE-083's Scope In defines the resolution order over the cached ref, and its AC-1 pins exactly the post-`git branch -D` state — so the implementation did not miss its criteria. The *intent* was wrong, not the code.
> 2. **Remote not named `origin` — empirically reproduced.** `git remote rename origin upstream`, with `refs/remotes/upstream/<branch>` carrying the reviewed tip: `has_remote_ref=0`, output `source=new-from-base base='main' <sha>`, exit 0, worktree at the base sha, no upstream. Fork workflows (origin = your fork, upstream = canonical) get the pre-fix behaviour with no refusal and no warning, while the script header states the resolution order as fixed.
> 3. **Stale cached ref after a genuine remote delete — the refusal itself is measured; its frequency on the kit's own path is not.** Once `refs/heads/<branch>` is gone from `origin` but a stale `refs/remotes/origin/<branch>` survives, `create` exits 1 with `reason=no-such-remote-ref` where it previously created a fresh branch from base. The refusal is **measured** — `tests/test_worktree.py` parametrizes `("delete-remote-branch", "reason=no-such-remote-ref")`. That the kit's own ship flow routinely reaches that state is **inferred** from the ship sequence, and ISSUE-091's measurement (the remote delete did not happen at all during ISSUE-078's ship) argues the frequency is currently unknown. AC-4 settles it by execution rather than by either claim.
> 4. **The pre-existing `[ -d "$wt_path" ]` early return bypasses the refusal entirely.** With a stale `.worktrees/<slug>` directory present, `cmd_create` prints a path and returns 0 before any ref is consulted; `wt_setup.sh` then runs `mkdir -p "$WT/.claude-kit"` and writes the freeze marker into whatever that directory is — **inferred from code** (`scripts/wt_setup.sh:31-32`), not yet executed. The *code* is deliberately deferred by ISSUE-083's Scope Out. What is new is that PR #139 states the guarantee **absolutely** in the script header ("NOTHING on stdout, so a caller cannot proceed") and in its PR body. A false absolute inside a fail-closed contract is worse than the gap: it tells the next reader the case is handled.
>
> **The cleanup-side half of the same ref-space blindness, folded in here.** `cmd_remove` consults only `refs/heads/<branch>` and then runs an unconditional `git branch -D` with no merged-check and no remote consult. That deletion is what manufactures ISSUE-083's precondition in the first place. ISSUE-083's AC-6 required only a **recorded verdict** for it, which exists; this carrier is where a behaviour change would live if the decision calls for one.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-083 / PR #139 review residual — the resolution-**key** half of ISSUE-083's fix, which it could not close without a decision. Native-memory review lessons: "work added to satisfy a request for a DECISION ships without acceptance criteria, and that is where the defects are"; "a deferred finding is only real if it has a durable carrier — a PR body is not one"; "a hand-rolled parser must match the oracle's edge cases AND its intended boundary"; "a newly added defence must be tested in the DISARM direction and through its real consumer")
- Priority: P1
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-083

#### Goal
What `worktree.sh create` keys on when resolving a branch — the remote itself, or a cached artifact of one hard-coded remote name — is decided and written down, and every state the current ladder leaves to its `else` arm has a behaviour someone chose.

#### Scope (In/Out)
- In:
  - **A SPEC whose Decision names exactly one resolution rule**, weighing at least these candidates with the consequence of each stated as a **measurement** rather than a preference: (a) consult the **configured remote(s) by name** rather than the literal `origin`, including which remote wins when several carry the branch; (b) **fetch-on-demand** when no cached remote-tracking ref exists, versus **refusing**, versus keeping today's silent base fall-through — priced with the offline/CI cost of any new network consult on the genuinely-new-branch path, which is today the single most common create; (c) whether the **early return** on an existing `.worktrees/<slug>` directory must verify that directory's ref before printing it.
  - **An explicit decision on `cmd_remove`**: whether the unconditional `git branch -D` gains a merged-check or a remote consult, or stays as is with the reason recorded. Whichever is chosen is pinned by a test.
  - The chosen rule implemented at the **resolution** seam in `scripts/worktree.sh::cmd_create` (and `resolve_from_remote`), with the script header's claims brought into agreement with what the code guarantees.
  - Real-git tests, offline, extending `tests/test_worktree.py`'s bare-`origin` fixtures, with each pre-fix state committed as a fixture first.
- Out:
  - **ISSUE-083's accepted behaviours**: the local-ref-wins divergence rule, the five refusal codes' fail-closed direction, and the `default_branch`-is-really-HEAD base for a genuinely new branch. Changing the base is a separate decision with its own AC, as ISSUE-083's Scope Out already records.
  - **ISSUE-093's robustness gaps** in the refusal machinery itself (knob validation, the unnamed `--track` escape, prompt hangs, shallow clones, untested refusals). This issue decides what the resolver keys on; 093 hardens the path it refuses through.
  - **ISSUE-091's branch deletion.** Related by the ref-space blindness, but a different operation.
  - `slug()`, `cmd_path`, `cmd_root`, and the freeze-marker write itself.
  - A repo-wide `ruff`/shell-lint sweep.

#### Acceptance Criteria (DoD)
- [ ] Given SPEC-092 at `Status: accepted`, when its Decision section is read, then it names **exactly one** resolution rule, records each rejected candidate with the measurement that rejected it, and states the offline/CI cost of the chosen rule as a **number** (consultations added per create, per path). `python3 scripts/validate_spec.py docs/specs/SPEC-092.md` exits 0. A Decision that defers the choice to a further carrier fails this AC.
- [ ] **Never-fetched branch, both directions.** Given a clone where `origin` carries `refs/heads/issue/ISSUE-999-x` at sha `R` and the local `refs/remotes/origin/issue/ISSUE-999-x` has been deleted (`git update-ref -d`), then **before** any change `bash scripts/worktree.sh create issue/ISSUE-999-x` exits **0**, stderr contains `source=new-from-base`, and the worktree HEAD is **not** `R` — committed as a pre-fix fixture; and with the chosen rule live, exactly one of these holds and a test asserts which: HEAD equals **`R`** with upstream set, **or** exit is non-zero with a named `reason=` and **empty stdout**. `source=new-from-base` must be absent in the post-rule run either way.
- [ ] **Remote not named `origin`, both directions.** Given the same repo after `git remote rename origin upstream`, then before any change `create` exits **0** with `source=new-from-base base='main' <base-sha>` and no upstream (pre-fix fixture); and with the chosen rule live, the outcome matches the same disjunction as AC-2, asserted by sha and by exact `source=`/`reason=` token.
- [ ] **Offline cost is bounded by execution, not by prose.** Given a genuinely new branch (no local ref, no remote-tracking ref for any remote) in a repo whose `origin` URL points at a path that does not exist, when `create` runs with `KIT_WORKTREE_FETCH_TIMEOUT=1`, then its exit code and stdout match the value SPEC-092 records for the offline new-branch case, and the test asserts that value — so a rule that quietly turns every new-branch create into a network round trip cannot pass unnoticed.
- [ ] **Stale cached ref after a genuine remote delete.** Given the existing `delete-remote-branch` fixture (remote ref gone, cached ref present) which today yields exit 1 and `reason=no-such-remote-ref`, when the chosen rule runs, then the outcome equals the exact rendered string SPEC-092 records for that input and the test cites the SPEC line it pins. Whichever way the decision goes, this input stops being an accident of which fixture happens to exist.
- [ ] **The early return stops claiming more than it does.** Given a stale `.worktrees/issue-ISSUE-999-x` directory that is not a live worktree, when `WT="$(bash scripts/wt_setup.sh issue/ISSUE-999-x)"` runs, then exactly one of these holds and a test asserts which: stdout is **empty** with a non-zero exit and a named `reason=`, **or** the observed behaviour (stdout = the path, exit 0, `.claude-kit/freeze-dir.txt` written inside a non-git directory) is pinned by a test **and** `scripts/worktree.sh`'s FAIL-CLOSED header paragraph and `docs/troubleshooting.md` no longer state the guarantee without that precondition — asserted by the absence of the exact current absolute sentence and the presence of the qualified one.
- [ ] **`cmd_remove`'s deletion is a decision with a test.** Given a local branch carrying a commit that is on no remote and in no merged history, when `bash scripts/worktree.sh remove <branch>` runs, then the outcome matches what SPEC-092 decides — asserted by `git show-ref --verify refs/heads/<branch>`'s exit code and by the exact stderr line — rather than by today's unconditional `git branch -D … || true`.
- [ ] **No regression on ISSUE-083's accepted surface.** Given the existing `tests/test_worktree.py` suite, when it runs after the change, then every pre-existing `TestCreate` case and all four parametrized refusal codes pass **unmodified**; if the chosen rule requires editing one, the PR names it and the edit is reviewed as a change to an ISSUE-083 acceptance criterion.

#### Implementation Notes
- Read `scripts/worktree.sh`'s header (the resolution-order, FETCH DECISION and FAIL-CLOSED paragraphs) and `cmd_create`'s `has_local`/`has_remote_ref` ladder before touching anything. The ladder is at `cmd_create`'s two `git show-ref --verify --quiet` probes; every state it does not enumerate falls to the `new-from-base` arm.
- The review's own altitude note sketches a `resolve_start_point <branch>` asking, in order, `refs/heads/<b>` → each configured remote's tracking ref → a live `ls-remote` across configured remotes → base, with one refusal path and one counter-evidence line. **That is a candidate for the SPEC to weigh, not a pre-made decision** — in particular the live-`ls-remote` leg is the one that costs offline users, which is why AC-4 measures it.
- `git remote` enumerates configured remotes; there is no "the" remote. Decide what happens when two remotes carry the same branch at different shas, and pin it — an unenumerated state here is the same defect one level up.
- The counter-evidence line is load-bearing: in seams 1 and 2 the output `source=new-from-base` is not merely missing information, it is **wrong**. Any rule that leaves a state unenumerated must at minimum stop mislabelling it.
- Do not fix ISSUE-093's items in this diff (knob validation, the unnamed `--track` escape, `GIT_TERMINAL_PROMPT`, shallow-clone ancestry, the two untested refusals). Two issues editing the same ~60 lines is a merge hazard; if they are scheduled together, land 093 first since it changes no resolution behaviour.
- Fixtures stay offline: `git init --bare` as the remote plus a clone, as `remote_repo` already does. `git update-ref -d refs/remotes/<remote>/<branch>` reproduces the never-fetched state without `--single-branch` cloning.
- Review lesson 14 is why the SPEC is the first deliverable: these ACs exist so the decision's artifact has acceptance criteria before any resolution code is written.
- Open questions, stated rather than filled in: (a) how often a kit worktree is created in a checkout with no cached tracking ref is **unmeasured** — a one-off count across the team's clones is useful input, not a deliverable; (b) whether any kit caller other than `wt_setup.sh`/`wt_cleanup.sh` depends on today's silent base fall-through is **unmeasured**; (c) whether the early-return path can write a freeze marker into a non-git directory is **inferred from code only** and AC-6 is what settles it.

#### Tests
- [ ] `python3 scripts/validate_spec.py docs/specs/SPEC-092.md` exits 0 — at least 2 options, each with a measurable trade-off line.
- [ ] Never-fetched branch: pre-fix `source=new-from-base` + HEAD ≠ `R`; post-rule the SPEC's chosen outcome, asserted by sha or by exit code + `reason=`.
- [ ] Renamed remote (`origin` → `upstream`): pre-fix `source=new-from-base base='main'` + exit 0; post-rule the same disjunction.
- [ ] Offline new-branch create under `KIT_WORKTREE_FETCH_TIMEOUT=1` with an unreachable `origin`: exit code and stdout equal to the SPEC's recorded values.
- [ ] Stale-cache-after-remote-delete: exact rendered verdict pinned to the SPEC line.
- [ ] Stale `.worktrees/<slug>` directory through the real consumer `WT="$(bash scripts/wt_setup.sh <branch>)"`: stdout/exit asserted, plus the header/troubleshooting text assertion for whichever arm is chosen.
- [ ] `cmd_remove` on an unmerged, unpushed local branch: `show-ref` exit code and exact stderr pinned.
- [ ] Resolution-rule disarm mutation: mutate the chosen rule out and observe at least 1 kill, at least one of them through `bash scripts/wt_setup.sh <branch>` rather than `worktree.sh create` alone.
- [ ] Full pre-existing `tests/test_worktree.py` suite passes unmodified.

#### Rollback
`git revert` the PR. The revert direction is **not** uniformly safe: reverting restores the silent re-root in seams 1 and 2 — a worktree that looks correct, reports success, and is rooted on the wrong commit with no upstream — so before reverting, check every worktree created since the fix with `git -C <wt> rev-parse HEAD` against the branch's real remote tip and confirm an upstream is configured. If the rule is reverted, revert the header and `docs/troubleshooting.md` wording **with** it: a header promising remote-aware resolution over code that does not do it is the false-absolute defect this issue exists to remove, pointed the other way. A revert must leave ISSUE-083's divergence rule and its five refusal codes at their post-#139 behaviour; a revert that moves either has reverted an ISSUE-083 acceptance criterion by accident.

---

### ISSUE-093: Harden the worktree fail-closed path's own failure modes — a defeated knob validator, an unnamed escape, an invisible hang, and two untested refusals

> Five findings against the refusal machinery PR #139 adds to `scripts/worktree.sh`. The theme: **a fail-closed guard whose own failure modes are unguarded or misreported.** None of these change what the resolver keys on — that is ISSUE-092 — so the two can be scheduled independently, and this one should land first if they are adjacent, since it changes no resolution behaviour.
>
> 1. **A multi-line `KIT_WORKTREE_FETCH_TIMEOUT` defeats validation — measured.** `remote_timeout()` validates with `printf '%s' "$v" | grep -Eq …`, and `grep -q` succeeds if **any line** matches. Reproduced by the reviewing agent: with `V=$'junk\n60'`, `printf '%s' "$V" | grep -Eq '^[0-9]+(\.[0-9]+)?$'` **passes**. The malformed value reaches `timeout`, which exits **125**; 125 falls into the `*)` arm and is reported as `reason=remote-unreachable … (git ls-remote exit 125)` against a perfectly healthy remote — contradicting what README tells the user that reason means, and pointing the operator at the wrong subsystem. The same arm folds 125/126/127 (timeout failed / not executable / not found) into "unreachable". **The measured negative result matters as much as the positive one:** the obvious fix `grep -Exq` was tested and **does not** close it, because `-x` anchors each *line*, not the whole string; only a whole-string test (a `case` statement) was measured to reject it. That same change also resolves the `[native]` minimality finding (six fewer process spawns per remote-only create), so the two coincide.
> 2. **A `git branch --track` failure escapes `resolve_from_remote` with no `reason=` at all — and it is reachable.** The `git branch --quiet --track "$branch" "origin/$branch"` call is the function's last statement, and the function is invoked as `resolve_from_remote "$branch" || return 1`, a `||` context that suppresses `set -e` inside the callee. Worth recording **how this was established**: the reviewer first filed it Low believing it unreachable; a runtime code pass disproved that in one command — with a local branch `issue` present (a directory/file ref conflict) and `refs/remotes/origin/issue/ISSUE-999-x` cached, `create` reaches `fatal: cannot lock ref 'refs/heads/issue/ISSUE-999-x': 'refs/heads/issue' exists`, rc=1, and prints none of the five `reason=` refusals. "Unreachable in practice" is a claim, not an exemption. The fail-closed direction survives (stdout stays empty, nothing is created) — this is a message-contract defect, and `docs/troubleshooting.md` tells users the symptom *is* a `reason=` line.
> 3. **No `GIT_TERMINAL_PROMPT=0`, no ssh `BatchMode`, and no `timeout -k`.** When `timeout_bin` is empty, `run_bounded` executes the command bare — on a stock macOS box with no coreutils, exactly the platform the script's own note names. There, an unattended agent against an HTTPS origin whose credential helper prompts, or an SSH origin with an unknown host key, blocks while `git ls-remote`'s stdout **and** stderr go to `/dev/null`: an **invisible indefinite hang**, strictly worse than the loud refusal this whole change exists to produce, and the same hang-beats-exception hazard the sprint is treating elsewhere. Even where `timeout` exists, no `-k` means a child ignoring SIGTERM keeps `timeout` waiting.
> 4. **Shallow or partial clones misreport divergence — measured.** `git clone --depth 1 --no-single-branch`, then a local branch at `22bc9d7` with `refs/remotes/origin/issue/X` at `b91cf5c` whose real parent **is** `22bc9d7`: both `merge-base --is-ancestor` calls fail inside the shallow graft, the `else` fires, and stderr reads `diverged (neither side is an ancestor of the other)` for a genuinely fast-forwardable pair. `docs/troubleshooting.md`'s divergence entry then sends the reader to merge/rebase/`reset --hard` on a false premise. Separately, `--is-ancestor` exits 128 on a bad object and the `if` treats any non-zero as "not an ancestor", so "cannot classify" is indistinguishable from "not an ancestor".
> 5. **Two documented user-facing behaviours have zero coverage.** No test reaches the post-`ls-remote` fetch-failure branch (`reason=remote-fetch-failed`), and the unbounded-consult note's only test is `skipif`-ed on exactly the configuration where the note fires. Both are advertised in `docs/troubleshooting.md` as diagnosable. A regression inverting the `[ "$rc" -eq 124 ]` / `-ne 0` ordering, or dropping the `>&2`, ships green. Folded in here because it is the same note: that note is also **emitted before** the `git remote get-url origin` guard, so on the `no-remote-configured` path it announces an unbounded consultation that never happens.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-083 / PR #139 review — five findings against the newly added refusal machinery. Native-memory review lessons: "a newly added defence must be tested in the DISARM direction and through its real consumer"; "a hand-rolled parser must match the oracle's edge cases AND its intended boundary" — here the oracle is `merge-base --is-ancestor` and the unmatched edge case is a truncated history; "env-var knobs and timing constants must be documented and bounded"; "a control whose legitimate quiet output is identical to its defeated output must emit counter-evidence")
- Priority: P2
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-083

#### Goal
Every failure mode of the new refusal path either produces a named `reason=` within a bound, or is reported as the thing it actually is — so the guard added to stop a silent re-root cannot itself fail silently, hang invisibly, or name the wrong subsystem.

#### Scope (In/Out)
- In: whole-string validation of `KIT_WORKTREE_FETCH_TIMEOUT` and classification of the bounding binary's own exit codes away from `remote-unreachable`; a named refusal for a failing branch creation inside `resolve_from_remote`; a bound that holds on the platform with no `timeout`/`gtimeout`; a relation verdict that does not assert "diverged" on a truncated history and distinguishes `--is-ancestor` exit 1 from exit >1; tests for `reason=remote-fetch-failed` and for the unbounded-consult note, including its placement; the matching `docs/troubleshooting.md` and `README.md` text.
- Out:
  - **What the resolver keys on** (unfetched branches, non-`origin` remotes, the early return, `cmd_remove`) — ISSUE-092.
  - **Branch deletion on the ship path** — ISSUE-091.
  - ISSUE-083's accepted local-ref-wins divergence rule. This issue changes how the **relation** is reported, never which side is resolved to.
  - The ~18 hard-coded subprocess timeouts measured in `scripts/kit_update_check.py`, `verify_computed_styles.py`, `verify_visual_diff.py`, `capture_source.py`, `capture_reference.py`, `screenshot_pilot.py` — pre-existing, outside this module, and explicitly their own carrier.
  - Adding retries, backoff, or a second remote consultation.

#### Acceptance Criteria (DoD)
- [ ] **The knob validator rejects what the measured bypass accepts.** Given `KIT_WORKTREE_FETCH_TIMEOUT` set to the literal two-line value `junk\n60` (and to `60\njunk`) on the remote-only create path against a healthy bare `origin`, then **before** the fix `create` exits non-zero and stderr contains `reason=remote-unreachable` and `exit 125` — committed as a pre-fix fixture; and **after** the fix the same input succeeds with `source=remote-tip`, HEAD equal to the remote tip, and `reason=remote-unreachable` **absent** from stderr. A unit-level assertion additionally pins that the shipped validator rejects `junk\n60` while recording that both `grep -Eq` and `grep -Exq` accept it, so the known-insufficient fix cannot be reintroduced.
- [ ] **The bounding binary's own failures are not reported as an unreachable remote.** Given a run in which the bounding binary exits **125**, **126** or **127**, when `create` refuses, then the `reason=` token is **not** `remote-unreachable`, and the rendered line matches the exact string the PR records for that class — asserted per exit code.
- [ ] **No refusal path leaves stderr without a `reason=`.** Given the measured directory/file-conflict fixture — a local branch `issue`, a cached `refs/remotes/origin/issue/ISSUE-999-x`, a healthy origin — then **before** the fix `bash scripts/worktree.sh create issue/ISSUE-999-x` exits non-zero with `cannot lock ref` on stderr and **zero** occurrences of the substring `reason=` (pre-fix fixture); and **after** the fix the exit is still non-zero, stdout is still **empty**, and stderr contains **exactly one** `reason=` token.
- [ ] **The consultation is bounded even where no bounding binary exists.** Given the remote-only create path run with `PATH` containing neither `timeout` nor `gtimeout` and with git driven into a credential prompt (a `GIT_ASKPASS` helper that sleeps), then **before** the fix the process does not return within a 30s test cap — the hang is observed and recorded as the pre-fix fixture; and **after** the fix the same input exits **non-zero within the cap** with a named `reason=` on stderr.
- [ ] **A truncated history is reported as unclassifiable, not as divergence.** Given the measured shallow fixture (`git clone --depth 1 --no-single-branch`; local ref at the shallow tip, cached remote ref at a commit whose real parent is that tip), when `create` runs after the fix, then stderr does **not** contain `diverged (neither side is an ancestor of the other)`, it contains the exact relation string the PR records for a history-truncated repo, and `docs/troubleshooting.md`'s divergence entry contains that same string; and given a `merge-base --is-ancestor` invocation that exits **>1** (bad object), the rendered relation differs from the one rendered on exit **1**.
- [ ] **The two uncovered behaviours are covered, in the arm and the disarm direction.** Given a fixture where `ls-remote` succeeds and the subsequent `fetch` fails, when `create` runs, then it exits non-zero and stderr contains `reason=remote-fetch-failed`; and given a `PATH` with neither bounding binary (no `skipif`), then the unbounded-consult note appears on stderr on a run that **does** consult the remote and is **absent** from the `reason=no-remote-configured` run, which consults nothing.
- [ ] **ISSUE-083's accepted behaviour is unchanged.** Given the existing `tests/test_worktree.py` suite, when it runs after the change, then all four parametrized refusal codes, both divergence cases on a **full** clone, the `source=` announcements and the composite `wt_setup.sh` pin pass **unmodified**; and `KIT_WORKTREE_FETCH_TIMEOUT` still appears in both the script header and `README.md` (the existing documentation test still passes).

#### Implementation Notes
- Files: `scripts/worktree.sh` — `remote_timeout()`, `run_bounded()`, `resolve_from_remote()` (the final `git branch --quiet --track` line and the note emitted before the `git remote get-url origin` guard), `announce_divergence()`; `tests/test_worktree.py`; `docs/troubleshooting.md` (the refusal-codes and divergence entries); `README.md` (the knob paragraph).
- The validator's measured-correct shape is a bash-native whole-string test (`case "$v" in ''|*[!0-9]*) …`). It also matches the integer-only convention of the sibling the header cites, `verify_checkpoint.py::_test_timeout`. Note the sibling convention is integer-only while the current regex accepts decimals — decide and document which, since the README states the accepted form.
- The refusal wrapper for the failing branch creation already exists twice in the same function (`rc=0; … || rc=$?` then `refuse_create`). Reuse that shape rather than inventing a third. Pair it with the D/F-conflict fixture so the new arm is not hollow — an arm with no reaching test is the shape finding 5 is about.
- `git ls-remote`'s stderr is discarded by `>/dev/null 2>&1`, so `reason=remote-unreachable` carries only a numeric exit code. Capturing the last stderr line into the refusal detail costs nothing and is what makes the fail-closed refusal actionable — adjacent to AC-2 and cheap to do in the same pass.
- `GIT_ASKPASS` pointed at a sleeping script reproduces the prompt-block hermetically and offline; no credential server is needed. The AC measures the **outcome** (non-zero within the cap, named reason), so exporting prompt-disabling environment, adding a kill-after, or bounding at the shell level are all acceptable — pick one and say which in the PR.
- Mutation pins that matter here, because every item is a guard: invert the `[ "$rc" -eq 124 ]` / `-ne 0` ordering; drop the `>&2` on the note; revert the validator to `grep -Eq`; revert the validator to `grep -Exq` (this mutant must also be killed, since it is the plausible wrong fix); delete the new `reason=` on the branch-creation failure. Validate the harness with one known-killing mutant before trusting any `SURVIVED`.
- Keep this diff out of `cmd_create`'s `has_local`/`has_remote_ref` ladder. If ISSUE-092 is in flight, that ladder is its seam and a shared edit there is a merge conflict with a safety contract inside it.

#### Tests
- [ ] Multi-line knob, both directions: pre-fix `reason=remote-unreachable` + `exit 125`; post-fix success at the remote tip; plus the explicit `grep -Eq` / `grep -Exq` accept-vs-reject assertions.
- [ ] Bounding-binary exit 125/126/127 each render a reason that is not `remote-unreachable`.
- [ ] D/F-conflict fixture: pre-fix zero `reason=` occurrences; post-fix exactly one, with empty stdout.
- [ ] Prompt-block under a stripped `PATH` and a sleeping `GIT_ASKPASS`: pre-fix no return within a 30s cap; post-fix non-zero with a named reason inside the cap.
- [ ] Shallow-clone relation: `diverged (neither side is an ancestor of the other)` absent, the recorded string present in stderr and in `docs/troubleshooting.md`; `--is-ancestor` exit >1 renders differently from exit 1.
- [ ] `reason=remote-fetch-failed` reached via a succeeding `ls-remote` and a failing `fetch`.
- [ ] Unbounded-consult note: present on a run that consults, absent on the `no-remote-configured` run; the test runs with a stripped `PATH` rather than being skipped.
- [ ] Mutation matrix over the five mutants above, harness validated with a known-killing mutant first.
- [ ] Full pre-existing `tests/test_worktree.py` suite passes unmodified.

#### Rollback
`git revert` the PR. The revert direction is safe for **resolution** — no branch is resolved differently before or after — but it is not safe for **diagnosis**: it restores a knob whose malformed value is reported as a healthy remote being unreachable, a refusal path that can exit with no `reason=`, and an unbounded consultation with all output discarded. Prefer re-landing a narrower fix over reverting the bound. **Do not revert in halves**: if the knob validator is reverted, revert its README/header wording with it, and if the relation verdict is reverted, revert the matching `docs/troubleshooting.md` entry — documentation that describes a behaviour the code no longer has is the defect ISSUE-092's AC-6 exists to remove, in miniature. A revert must leave ISSUE-083's local-ref-wins divergence rule and the five refusal codes' fail-closed direction untouched.

---

### ISSUE-094: Stop the hollow-test predicate from failing `tests/conftest.py` — editing it reddens a blocking implement gate

> **Measured twice.** `scripts/verify_checkpoint.py`'s `test_dir_pattern = re.compile(r"(?:^|/)(?:tests?|__tests__)/")` classifies **every** `tests/*.py` file as a test file, and `_has_real_tests` then fails any such file that carries no `def test_*` with an assertion. `tests/conftest.py` by design carries neither. Observed first-hand at **exit 1** during ISSUE-083's implement phase, and independently confirmed during its review: `verify_checkpoint._has_real_tests("tests/conftest.py", wt)` returns `False`.
>
> **The consequence is behavioural, not documentary.** The project's **standing review lesson** directs implementers to put hermetic env-knob guards in `conftest.py` — `tests/conftest.py`'s own docstrings argue the suite-wide scope explicitly, twice, and reject the narrower per-file alternative by name. So a **blocking** gate is in direct conflict with a standing convention: any branch that follows the lesson reddens `implement/tests-written`, which is not in `ADVISORY_PHASES` (**measured**). ISSUE-083 routed around it by relocating its guard into `tests/test_worktree.py`, the implement sub-task violated its stop-on-blocking-exit instruction doing so, and the review accepted the relocation only as **narrower, not tighter** — explicitly conditional on this issue being fixed, after which the two `delenv` calls move back.
>
> **`implement/red` shares the predicate — measured by reading, not by execution.** `verify_implement_red` builds `all_test_files` from the same two patterns and calls the same `_has_real_tests` before it ever runs pytest, and `("implement", "red")` is likewise absent from `ADVISORY_PHASES`. No run of `implement/red` on a conftest-touching branch has been observed, so the second red is **inferred**; AC-2 settles it by execution.
>
> **The disarm direction is the risk.** An exemption that is too wide lets a genuinely hollow `test_*.py` through the gate, and an exemption written as a substring match would launder a hollow `tests/test_conftest_loading.py`. Suggested direction, **not a mandate**: exempt `conftest.py` and `__init__.py` from the hollow-test predicate. Note that `tests/__init__.py` does **not** exist in this repo today (measured), so any `__init__.py` behaviour has to be fixture-created rather than assumed.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-083 implement-phase discovery, confirmed in its review as GAP-083a. Native-memory review lessons: "hermetic env-knob guards belong in conftest.py, suite-wide, because the consult sits in a shared helper" — the convention this gate contradicts; "a newly added defence must be tested in the DISARM direction"; "an absence-guard must be mutation-tested with the actual removed string, and a boundary must be matched rather than a substring")
- Priority: P2
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-094-conftest-not-a-test-file
- GH-Issue: 162
- PR: https://github.com/pillip/claude-dev-kit/pull/163
- Depends-On: none

#### Goal
A branch that edits `tests/conftest.py` alongside real tests passes the blocking `implement/tests-written` and `implement/red` gates, while a genuinely hollow test file still fails them.

#### Scope (In/Out)
- In: the hollow-test predicate's treatment of assertion-free support modules under `tests/`, at both call sites in `scripts/verify_checkpoint.py` (`verify_implement_tests_written` and `verify_implement_red`); tests in `tests/test_verify_checkpoint.py`; the exemption's boundary, tested in the laundering direction.
- Out:
  - Changing `test_dir_pattern`, `test_pattern`, the AC-coverage check, the e2e/integration requirements, or anything else the two verifiers do.
  - `scripts/verify_hollow_tests.py` — a separate blocking guard with no test module at all, carried by ISSUE-085.
  - Reconciling the four disagreeing definitions of "test file" across `verify_checkpoint.py` and `verify_gate_evidence.py` — ISSUE-084's open question. Do **not** fold an oracle-unification into this diff.
  - Moving ISSUE-083's relocated `_env()` guard back into `tests/conftest.py`. The review recorded that as the follow-on this fix unblocks; it is a test-side move with its own reachability argument and belongs in its own change.

#### Acceptance Criteria (DoD)
- [ ] **The defect is reproduced before it is fixed.** Given a worktree whose delta versus the merge base is a real `tests/test_<x>.py` containing `def test_*` with an `assert` **and** a `tests/conftest.py` containing fixtures but no test function, when `bash scripts/checkpoint.sh --skill implement --phase tests-written --issue <ID>` runs on today's code, then it exits **1** and stdout contains `FAIL: test files exist but contain no real assertions: tests/conftest.py`; and `verify_checkpoint._has_real_tests("tests/conftest.py", wt)` returns `False`. Committed as a pre-fix fixture.
- [ ] **The `red`-phase question is settled by execution.** Given that same worktree, when `bash scripts/checkpoint.sh --skill implement --phase red --issue <ID>` runs on today's code, then the observed exit code and the exact rendered line are pinned by a test — whether or not it also fails at `FAIL: test files have no real assertions: tests/conftest.py`. The shared-predicate claim stops being an inference from reading the source.
- [ ] **The gate goes green without trading one red for another.** Given the same fixture with the change live, when both phases run, then each exits **0**, and **both** of the strings `contain no real assertions` and `no test files were created or modified` are **absent** from stdout — an exemption that drops `conftest.py` out of the collected file set instead of out of the hollow predicate swaps one failure message for the other and fails this AC.
- [ ] **Disarm direction, including the laundering shape.** Given a worktree containing a genuinely hollow `tests/test_hollow.py` (`def test_x(): pass`, no assertion and no mock/raises token), when `tests-written` runs after the change, then it still exits **1** naming `tests/test_hollow.py`; and given a hollow `tests/test_conftest_loading.py` — a real test file whose **name contains** `conftest` — then it also still exits **1** naming that file, pinning that the exemption matches the file's basename exactly rather than a substring.
- [ ] **`__init__.py` behaviour is chosen and pinned, not assumed.** Given a fixture-created `tests/__init__.py` with no assertions alongside a real test file — the file does not exist in this repo today — when `tests-written` runs after the change, then the exit code and the exact rendered line match what the PR records, asserted by a test.

#### Implementation Notes
- Two call sites, one predicate: `scripts/verify_checkpoint.py` — `verify_implement_tests_written` (the `shallow_files` comprehension over `_has_real_tests`) and `verify_implement_red` (the `shallow` comprehension, which runs **before** pytest). Change both or neither; a fix at one site leaves the other red and reproduces the defect one phase later.
- The ordering trap AC-3 exists for: these verifiers first require `all_test_files` to be non-empty, then require none of them to be hollow. Removing `conftest.py` from the **collection** makes a conftest-only branch fail with `FAIL: no test files were created or modified` instead — still exit 1, different message. Exempt it from the **hollow predicate**, keeping it collected, unless the PR argues otherwise and pins the chosen message.
- Match the basename exactly (`Path(filepath).name == "conftest.py"`), not `"conftest" in filepath`. The substring form exempts `tests/test_conftest_loading.py`, which is AC-4's laundering case and the exact boundary-matching failure recorded in the ISSUE-040/042 lesson.
- Nested conftests are real: pytest honours `tests/<subdir>/conftest.py`. Decide whether the exemption is path-anchored or basename-anchored, and say which in the PR — a rule that exempts only the top-level file leaves the gate red for a subdirectory guard, which is the same defect with a longer path.
- Do **not** reach for `scripts/verify_hollow_tests.py` as an oracle to import here: it has no test module (ISSUE-085) and no `conftest` handling (measured), so importing it would couple this fix to an unevidenced guard.
- Tests go in `tests/test_verify_checkpoint.py` (existing `_has_real_tests` coverage lives there) with the end-to-end runs driven through `bash scripts/checkpoint.sh` rather than the helper alone, per the composite-pin convention.
- Once this lands, the follow-on the ISSUE-083 review recorded becomes available: move the two `delenv` calls from `tests/test_worktree.py::_env` back into `tests/conftest.py`, matching the suite-wide convention that file already argues for. Separate change, separate PR.

#### Tests
- [ ] Pre-fix reproduction: mixed fixture (real test + `conftest.py`) → `tests-written` exit 1 with the exact FAIL line; `_has_real_tests("tests/conftest.py", wt)` is `False`.
- [ ] Pre-fix `red`-phase run on the same fixture: exit code and exact line pinned.
- [ ] Post-fix: both phases exit 0, with `contain no real assertions` and `no test files were created or modified` both absent.
- [ ] Disarm: hollow `tests/test_hollow.py` still fails, named in the FAIL line.
- [ ] Laundering boundary: hollow `tests/test_conftest_loading.py` still fails, named in the FAIL line.
- [ ] Nested `tests/<subdir>/conftest.py`: outcome matches the rule the PR records, pinned by exact string.
- [ ] Fixture-created `tests/__init__.py`: outcome pinned by exit code and exact line.
- [ ] Mutation: delete the exemption → the AC-3 test fails; widen the exemption to a substring match → the AC-4 laundering test fails. Both kills observed.
- [ ] Existing `tests/test_verify_checkpoint.py` and `tests/test_checkpoint_merge_base.py` suites pass unmodified.

#### Rollback
`git revert`. The revert direction is safe for **detection** — it restores a stricter predicate that can only fail more files, never fewer, so no hollow test is let through by reverting. What it restores is the standing conflict between a blocking gate and the hermetic-guard convention, which means the next implementer either relocates a guard (narrowing it) or pushes past a blocking exit, both of which this issue exists to stop. Do **not** revert the exemption while keeping the AC-4 laundering test: that pairing asserts a boundary the code no longer has and turns the suite red for the wrong reason. A revert must leave `test_dir_pattern`, `test_pattern` and the AC-coverage check untouched — a revert that moves any of them has changed what the gate collects, which is outside this issue entirely.

---

### ISSUE-095: Close the telemetry emitter's remaining containment escape — swapping a directory component still redirects the append outside the root

> **Measured, not reasoned about.** Reproduced by the reviewing agent during the ISSUE-070 review (PR #141, 2026-10-25) and recorded there as **GAP-070e** at Medium, plus `docs/test_plan.md`'s open-gaps list. Driven through the same `kt.datetime` seam `tests/test_kit_telemetry.py::TestToctou` uses: after the containment check and the `runs_dir.mkdir` have both passed, replacing `<project>/.claude` with a symlink to an outside directory makes `os.open` follow it — `emit_event` returned **True** and created `<outside>/runs/toc.jsonl` with a well-formed event in it. The cause is structural: `O_NOFOLLOW` binds only the **final** path component, and the post-open `fstat` answers *what kind of file this descriptor is* (`S_ISREG`, `st_nlink`), never *where it is*.
>
> **Framed as a residual, not a regression.** ISSUE-070 **did** close the structural unfalsifiability — the containment root is no longer caller-supplied (`_containment_root()`), and the review's own fix anchored the `commondir` hop so a planted `.git` cannot move it. This is the window that remains. Two context points bound the severity honestly: the attacker needs write access **inside the project tree** to plant the swap, which is the same privilege level this module's threat model already assumes (ISSUE-070's AC-2 assumes an attacker who can plant a FIFO at the event path); and ISSUE-070's CHANGELOG entry already records this as an open residual. This issue's job is to **close** it, not to discover it.
>
> **The fix is a choice, and the choice is the deliverable.** The review named an `openat`/`dir_fd` walk — resolving each component under a directory handle instead of re-resolving the whole path — as the direction, explicitly as a candidate rather than a mandate. Alternatives to weigh: `O_DIRECTORY|O_NOFOLLOW` per component; a post-open `st_dev`/`st_ino` comparison of the opened file's containing directory against a directory handle taken **before** the containment check. Each has a different portability surface (`os.open in os.supports_dir_fd`) and a different per-emit syscall cost on a path that runs on every gate.
>
> **Two smaller same-module items folded in, both measured during the same review.** **GAP-070f** (Low): `_containment_root()`'s unconditional `Path.cwd()` makes **every** emit fail when the CWD has been deleted under the process — `skipped: emit failed ([Errno 2] No such file or directory)` — even when the caller passed a valid explicit `project_path`; reachable from a long-lived gate process whose worktree `worktree.sh remove` deleted mid-run. **GAP-070g** (Low): `_main_repo_root` ignores `GIT_DIR`/`GIT_WORK_TREE` while documenting itself as mirroring `bash scripts/worktree.sh root`; the divergence is in the narrowing (safe) direction, but `TestContainmentRootDerivation._oracle` asserts `returncode == 0` and the oracle exits 128 in such a shell, so both oracle-pinning tests **ERROR** rather than fail for any developer with those exported. The hermetic `delenv` cannot go in `tests/conftest.py` until **ISSUE-094** lands — editing `conftest.py` reddens the blocking `implement/tests-written` gate, measured first-hand during ISSUE-083's implement — so this issue is blocked on 094 only for that one placement, not for its substance.
>
> **One stated boundary this issue must not change by accident.** `CLAUDE_PROJECT_DIR` fully determines the containment root when the CWD is not inside a git work tree (reviewer-executed: from a non-git CWD the root became the named directory and a write into `<victim>/.ssh/.claude/runs/` succeeded). That is the **documented fallback working as designed** — the knob is set by the Claude Code runtime, not by caller data, and git wins wherever a work tree exists. Recorded, not filed; AC-6 exists so the fix does not silently move it.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-070 / PR #141 review residual GAP-070e, with GAP-070f and GAP-070g folded in — all three reproduced by the reviewing agent on 2026-10-25 at head `8626f8c`/`afbab1b`, recorded in `docs/review_notes/ISSUE-070.md` and `docs/test_plan.md`. Native-memory review lessons: "a deferred finding is only real if it has a durable carrier"; "a newly added defence must be tested in the DISARM direction and through its real consumer"; "a control whose legitimate quiet output is identical to its defeated output must emit counter-evidence"; "a test that would hang the suite if the guard regressed is not acceptable")
- Priority: P1
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-070

#### Goal
No swap of a **directory** component between the containment check and the open can make `emit_event` write outside the derived root — the review's own demonstration returns `False` and creates nothing — and a deleted CWD no longer disables an emit the caller rooted explicitly.

#### Scope (In/Out)
- In:
  - **Pick the location-containment mechanism and state the trade-off as a number** (added syscalls per emit, and the behaviour where `os.supports_dir_fd` does not cover `os.open`), weighing at least: (a) an `openat`/`dir_fd` walk over the components under a directory handle; (b) `O_DIRECTORY|O_NOFOLLOW` per component; (c) a post-open `st_dev`/`st_ino` comparison against a directory handle taken before the containment check. The choice is demonstrated by AC-1/AC-2, not by which function names appear in the diff.
  - The chosen mechanism in `scripts/kit_telemetry.py::emit_event`, keeping both existing `fstat` legs (`S_ISREG`, `st_nlink != 1`) — they answer *what kind*, the new check answers *where*.
  - **GAP-070f**: guard `_containment_root()`'s `Path.cwd()` and decide which root wins when the CWD is gone (the fallback-semantics decision the review declined to take at review time).
  - **GAP-070g**: make `TestContainmentRootDerivation` hermetic against exported `GIT_DIR`/`GIT_WORK_TREE`.
  - Tests in `tests/test_kit_telemetry.py`, offline, with the hang direction kept in the bounded subprocess probe.
- Out:
  - The `CLAUDE_PROJECT_DIR` fallback's **semantics** when there is no git work tree (AC-6 pins it unchanged), and GAP-070c (a project root that *is* `$HOME`).
  - ISSUE-071's `KIT_RUN_ID` producer and the `unattributed` fallback announcement.
  - ISSUE-075's migration of `review_context.py::_emit_event` onto this seam — this issue strengthens the contract 075 adopts; it does not perform the adoption.
  - The `_quote`/announcement surface and the 4 KiB cap, both settled in PR #141.
  - Moving the hermetic `delenv` into `tests/conftest.py` — that placement waits for ISSUE-094.

#### Acceptance Criteria (DoD)
- [ ] **The demonstrated escape is closed, asserted by the demonstration.** Given a contained project whose `.claude/runs` already exists, when `<project>/.claude` is replaced by a symlink to an outside directory inside the check→open window (driven through the same `kt.datetime` seam `TestToctou` uses) and `emit_event` runs, then it returns **False**, stdout carries **exactly one** `[kit-telemetry]` line naming a containment reason, and `<outside>/runs/` does not exist. The identical test run against `scripts/kit_telemetry.py` as of merge commit `bcc174e` returns **True** and creates the file — both runs recorded in the PR.
- [ ] **Every directory component, not just the one that was demonstrated.** Given the same plant applied in turn to each directory component of `<project>/.claude/runs/<run-id>.jsonl` (`.claude`, then `runs`), when `emit_event` runs for each, then each returns **False** and `find <outside> -name '*.jsonl'` lists nothing. Parametrized over both components; a fix that special-cases `.claude` fails this AC.
- [ ] **The guard is observable in the disarm direction.** Given the chosen location check mutated out (one textual mutant), when the AC-1 and AC-2 tests run, then at least **one** fails (KILLED), and the mutation run's literal pass/fail counts are recorded in the PR.
- [ ] **The anti-hang contract survives the new syscalls.** Given a FIFO planted at a **directory** component of the event path (not just at the event path itself), when the bounded subprocess probe runs under `KIT_TELEMETRY_PROBE_TIMEOUT=5`, then the probe's return code is **not 124**, the process exits **0**, and its stderr contains no `Traceback` — so an `O_DIRECTORY` open on a planted node cannot reintroduce the 600 s stall ISSUE-070's own implement hit.
- [ ] **A deleted CWD no longer disables an explicitly rooted emit (GAP-070f), in both arms.** Given a subprocess whose CWD has been removed under it, when `emit_event(..., project_path=<valid contained dir>)` runs with `CLAUDE_PROJECT_DIR=<that root>` exported, then it returns **True** and the line is appended; and when the same call runs with `CLAUDE_PROJECT_DIR` unset, then it returns **False** with a **named** reason rather than today's `skipped: emit failed ([Errno 2] No such file or directory)`, asserted against the exact rendered string. Today's behaviour (False in both arms) is the pre-fix measurement.
- [ ] **The documented fallback is unmoved and the oracle tests are hermetic (GAP-070g).** Given `GIT_DIR` and `GIT_WORK_TREE` exported to values for which `bash scripts/worktree.sh root` exits **128**, when `pytest tests/test_kit_telemetry.py -k ContainmentRootDerivation` runs, then it exits **0** with **0 errors** (today both oracle tests ERROR on `_oracle`'s `returncode == 0` assertion); and `test_git_work_tree_wins_over_the_env_knob` plus the non-git `CLAUDE_PROJECT_DIR` case pass **unmodified**.

#### Implementation Notes
- The open is `os.open(runs_dir / f"{run_id}.jsonl", flags, 0o644)` in `emit_event`, with `flags = O_APPEND|O_CREAT|O_WRONLY|O_NOFOLLOW|O_NONBLOCK`. The containment legs that precede it are `resolved_project.is_relative_to(root)` and `runs_dir.resolve().is_relative_to(resolved_project)`; both are path-resolution checks, which is exactly why the swap defeats them. Keep the ISSUE-058 lesson about the control's **position** — anything new must sit before the `mkdir`, or hold a handle taken before it.
- Portability is the live risk of candidate (a): `os.open in os.supports_dir_fd` is False on some platforms. Whatever that arm does — refuse with a named reason, or fall back to candidate (c) — must be **chosen and tested**, not defaulted. A fix whose fallback silently refuses every emit turns a best-effort instrument into a total outage, which is the exact shape the review's `UnicodeDecodeError` Medium had.
- Hang hazard, from this module's own history: a readerless FIFO called **in-process** stalled the suite past 600 s during ISSUE-070's implement. Attach a reader before the emitter reaches the node and leave the hang direction to the bounded subprocess probe (`KIT_TELEMETRY_PROBE_TIMEOUT`, default 20 s) — that knob is a test-harness knob, not a product knob, and the CHANGELOG must keep saying so.
- Any new announcement must pass caller-supplied text through `_quote` (review lesson 16 — PR #141's Medium was precisely a defence applied at one call site and absent at four others).
- GAP-070g's `delenv` goes in `tests/test_kit_telemetry.py` (module or class scope) covering `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE`, not in `tests/conftest.py`, until ISSUE-094 lands. That is the same route ISSUE-083 was forced onto, and it should be recorded as a workaround rather than presented as the preferred placement.
- Keep the severity claim calibrated in the CHANGELOG: this needs write access inside the project tree **and** winning a race — strictly harder than the Critical PR #141 fixed, same attacker.
- Open question, stated rather than filled in: whether the per-emit cost of the chosen mechanism is material on the gate path is **unmeasured**; AC's trade-off number is the first measurement, and a regression threshold is not in scope.

#### Tests
- [ ] Component-swap, parametrized over `.claude` and `runs`: `emit_event` returns False, exactly one `[kit-telemetry]` line, nothing created outside the root.
- [ ] Same test body executed against the pre-fix module (merge commit `bcc174e`): returns True and creates the outside file — the pre-fix measurement, recorded in the PR rather than committed as a passing assertion.
- [ ] Mutation: delete the new location check → at least one swap test fails (KILLED), counts recorded.
- [ ] Healthy path, disarm direction: no plant, run from the main checkout **and** from a linked worktree → True, the line lands in `<root>/.claude/runs/<run-id>.jsonl`, stdout empty on the clean path.
- [ ] Bounded probe with a FIFO at a directory component → rc != 124, exit 0, no `Traceback`.
- [ ] Deleted CWD, both arms: `CLAUDE_PROJECT_DIR` set → True and appended; unset → False with the exact named reason.
- [ ] `GIT_DIR`/`GIT_WORK_TREE` exported → `TestContainmentRootDerivation` passes with 0 errors.
- [ ] The full pre-existing `tests/test_kit_telemetry.py` passes unmodified apart from the `GIT_*` hermeticity addition; any edited test is named in the PR as a change to an ISSUE-070 acceptance criterion.

#### Rollback
`git revert`. The revert direction restores the escape rather than losing data, so it is safe for existing event files — but note the asymmetry: if the chosen mechanism is `dir_fd`-based and a platform lacks `supports_dir_fd`, the failure mode is **every emit refusing**, which silences the instrument entirely; check that arm's named reason is firing before deciding a revert is the smaller harm. Do not revert the guard while keeping a test that asserts the post-fix end state — that combination reddens the suite on every branch. Leave GAP-070f's fallback change revertible on its own commit: it alters which root wins when the CWD is gone, which is a semantics change independent of the containment fix.

### ISSUE-096: Bind the delegated review to the PR's own diff — both runtime skills auto-collected an empty one on two consecutive PRs

> **Observed twice, on two different PRs, in the same sprint — by the reviewing agent each time, 2026-10-25.** During the ISSUE-083 review (PR #139) and again during the ISSUE-070 review (PR #141). Both times the reviewing agent observed a `Skill` tool, answered `present` at `skills/review/SKILL.md` step 3.1, and `python3 scripts/review_context.py decide` returned `"path": "delegated"` for **both** dimensions — the SPEC-019 primary path genuinely reached from a sub-task. The runtime skill then **auto-collected its own diff by running `git` against the main checkout rather than the PR branch**: `security-review`'s prompt arrived with the literal `DIFF CONTENT: (Bash completed with no output)` and a git status showing `main`. **Uncorrected, both passes would have returned a clean bill having reviewed nothing.** Recorded in `docs/sprint_state.md`'s risk table and phase log.
>
> **Both reviewers caught it manually**, re-ran with an explicit `git diff main...<head-oid>` plus the pinned worktree path, and on PR #141 the reviewer additionally materialised the diff to a file, verified it non-empty (**77801 bytes, 6 `diff --git` headers**) and required both runtime reviewers to echo the byte count back before reporting. That ad-hoc discipline is the thing this issue has to make structural: it currently exists only in two reviewers' heads.
>
> **Why P1 for a process defect.** The review phase is a **blocking** gate in the sprint pipeline, and this failure mode is **silent and fail-open** — an empty-diff pass is indistinguishable from a genuinely clean PR in its output. It is the same shape the kit repeatedly files against itself (a control whose defeated output is identical to its healthy output; four consecutive fail-opens already escalated into ISSUE-081). It also lands precisely on the primary path **ISSUE-072 worked to make reachable**, so the first two real uses of that path were both defective.
>
> **The deliverable is a decision plus the binding, not a new convention.** Where the contract lives — `skills/review/SKILL.md` step 3.1's prose, `scripts/review_context.py`, or both — and whether a zero-byte collection is a **refusal** or a **degrade to the `reviewer` agent** are the choices this issue makes. Note the constraint that shapes the second one: `review_context.py`'s reason vocabulary is a closed set of exactly three (`capability-absent` / `context-unreachable` / `inline-attempt-failed`), pinned by `tests/test_review_context.py` and by `argparse` `choices`, so a new reason is a vocabulary change with an existing test surface. Note also that both observations are of the **sub-task** context; whether the main-session path auto-collects the same way is **unmeasured**, and AC-6 is where that gets measured rather than assumed.

> **AMENDMENT — 2026-10-31 (team-lead, ISSUE-088 / PR #145 review).** **A fourth instance, observed live and corrected in flight.** The `security-review` harness again auto-collected its own subject and arrived with `GIT STATUS: On branch main` and the literal `DIFF CONTENT: (Bash completed with no output)`; uncorrected it would have returned a clean bill on a PR it never read. This instance is on the **delegated** path with `Skill` observed `present` and `decide` returning `delegated` for both dimensions — the same shape as #139 and #141, so the count of reproductions is now **four across three sprints**, and the first four real uses of the path ISSUE-072 made reachable have all been defective.
>
> **A new, distinct leg this instance adds:** the countermeasure's own hand-off is unreliable across contexts. The reviewing agent materialised the diff to a file and passed the path, but the **code** reviewer reported that path *not present from its own context* and regenerated the diff from the explicit `main...<head-oid>` range. The regenerated byte count and sha256 matched exactly, so the subject held — but only because the **byte-count echo** was required and caught it. A file path is therefore NOT a sufficient carrier for the subject between contexts; the range plus a verifiable digest is. AC-1 should require the digest (or byte count) to be echoed by the consumer rather than merely printed by the producer, since a printed-but-unread number is the same fail-open this issue is about.
>
> The discipline that has now worked four times, and which this issue must make structural: materialise the diff, record **byte count + `diff --git` header count + sha256**, pin the worktree path, pass the explicit `<base>...<head-oid>` range, and **require every delegated reviewer to echo the digest back before its verdict is accepted**. On PR #145 that was 42762 bytes / 3 headers / sha256 `4933656585…`, echoed by all three passes.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; observed by the reviewing agent on PR #139 and PR #141, both 2026-10-25, recorded in `docs/sprint_state.md` — the row says "not filed this iteration … this row is the durable record until it has an id", which this issue discharges. Native-memory review lessons: "a control whose legitimate quiet output is identical to its defeated output must emit counter-evidence, not just an absence of warnings"; "a newly added defence must be tested in the DISARM direction and through its real consumer"; "a deferred finding is only real if it has a durable carrier")
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-096-bind-review-diff
- GH-Issue: 146
- PR: https://github.com/pillip/claude-dev-kit/pull/147
- Depends-On: none

#### Goal
The delegated review path cannot report a verdict on a diff it never received: the runtime skill is handed an explicit range anchored to the PR head oid and the worktree path, and a collection that yields zero bytes is refused or degraded — never reviewed.

#### Scope (In/Out)
- In:
  - **Decide where the contract lives**, weighing at least: (a) `skills/review/SKILL.md` step 3.1 prose only; (b) `scripts/review_context.py` gains the collection + verification and refuses; (c) both, with the script computing and verifying and the prose consuming. The trade-off must be stated with a measurement (what each option detects, and what it still misses when the model skips a prose instruction — the failure mode that produced this defect).
  - **Decide the zero-byte outcome**: refuse, or degrade to the `reviewer` agent with a reason, including whether the three-value reason vocabulary gains a fourth token.
  - Distinguishing a **genuinely** empty diff (a no-op PR, or a head equal to its merge-base) from a **failed** collection.
  - Counter-evidence in the review record: the byte count and head oid the reviewed diff was collected at.
  - Measuring the main-session delegated path, which neither observation covers.
  - Tests in `tests/test_review_context.py` and/or `tests/test_review_delegation_guard.py`, offline, against fixture repos.
- Out:
  - The **degraded** path (`reviewer` agent), which already receives its context from the kit.
  - ISSUE-072's grant probe and ISSUE-082's post-restart re-probe — this issue assumes `delegated` was correctly decided; it constrains what happens next.
  - ISSUE-075's migration of `_emit_event` onto `kit_telemetry.emit_event`.
  - The synthesizer and merge-auditor (steps 3.14/3.15) and the `docs/.review/*.md` capture paths.
  - `verify_checkpoint.py::_default_branch()`'s stale-local-trunk defect — **ISSUE-089** owns it. If the range computation needs a trunk, it must not re-introduce that bug; fixing it here is out of scope.
  - Changing `wt_setup.sh`'s resolution behaviour (ISSUE-092/093).

#### Acceptance Criteria (DoD)
- [ ] **The delegation payload carries the range and the path, asserted by execution.** Given a fixture PR whose branch diff against its base is non-empty, when the diff-collection step named by step 3.1 runs (whichever command the decision lands on), then it prints a range of the form `<base>...<head-oid>` where `<head-oid>` is byte-equal to `gh pr view <n> --json headRefOid -q .headRefOid`, prints the collected diff's byte count as an integer **greater than 0**, prints the worktree path, and exits **0**.
- [ ] **A zero-byte collection cannot be delegated.** Given a collection that returns zero bytes, when the review path runs for a dimension decided `delegated`, then exactly one of these holds and a test asserts which: the step exits **non-zero** with a named `reason=` and no runtime skill is invoked, **or** the dimension degrades and a `review_degraded_path_used` event with the chosen reason token is appended to `.claude/runs/<run-id>.jsonl`. In **both** arms, no `review_delegated_to_code_review` / `review_delegated_to_security_review` event appears for that dimension in that run. A run that proceeds to delegate on zero bytes fails this AC.
- [ ] **A genuinely empty diff stays distinguishable from a failed collection.** Given PR A whose head oid equals its merge-base with the base branch (nothing changed) and PR B whose head carries changes but whose collection ran against the wrong checkout, when the step runs for each, then the two outcomes differ by **exit code or by `reason=` token**, and the test asserts both exact rendered strings. A single shared "empty diff" outcome for both inputs fails this AC.
- [ ] **The measured failure shape is pinned as a regression test.** Given a fixture repo where the PR branch lives in `.worktrees/<slug>` and the collection is driven with CWD at the **main** checkout — the exact shape observed on PR #139 and PR #141 — when the step runs, then the resolved worktree path is the `.worktrees/<slug>` path (not the main checkout) and the reported byte count equals the fixture's known diff size exactly. Today the same input yields zero bytes; both numbers recorded in the PR.
- [ ] **The review record carries counter-evidence.** Given a completed delegated review, when `docs/review_notes/<ISSUE>.md` is read, then it contains the collected diff's byte count and the head oid it was collected at, both byte-equal to the values the collection step printed. Review notes that carry a verdict without both fail this AC — so "reviewed nothing" can no longer render identically to "reviewed and found nothing".
- [ ] **The main-session path is measured, not assumed.** Given one live `/review` run from a main-session (non-sub-task) context on a PR with a non-empty diff, when step 3.1 delegates, then the sub-agent skill-invocation area of `docs/cc_feature_matrix.md` gains a dated row carrying the **literal byte count** the runtime skill reported receiving and the verdict `auto-collection empty` / `auto-collection correct`. A row that describes the behaviour without a byte count fails this AC.
- [ ] **No regression on the decision surface.** Given `python3 scripts/review_context.py decide --invocation-tools absent --issue ISSUE-999`, when it runs, then it prints the same JSON shape and exits **0**, and the full pre-existing `tests/test_review_context.py` and `tests/test_review_delegation_guard.py` pass **unmodified**; any test that must change is named in the PR as a change to an ISSUE-066 acceptance criterion.

#### Implementation Notes
- Step 3.1 lives at `skills/review/SKILL.md:79-96`; the delegation instruction is a single prose line ("invoke the runtime skill (`/code-review` / `/security-review`)") with no diff handed over at all — that absence is the defect. The worktree path is already in hand two steps earlier: `WT="$(bash scripts/wt_setup.sh "$BRANCH")"` at step 2.
- `scripts/review_context.py` today has exactly two subcommands (`decide`, `emit`) and one emit call site (`_emit_event`), with the module docstring forbidding a second emission site. Respect that: any new event rides the existing seam.
- The reason vocabulary is closed in three places — `INLINE_ATTEMPT_FAILED`, the `--reason` `choices=`, and `cmd_emit`'s cross-field validation. Adding a token touches all three plus `docs/telemetry_schema.md`'s event table.
- A range computation that needs a trunk must not resolve it the way `verify_checkpoint.py::_default_branch()` does — a bare `main` DWIMs to the **local** ref, which ISSUE-089 measured as a wrong diff subject. Anchor on the PR head oid (`gh pr view --json headRefOid`) and on `git merge-base`, and say in the PR which ref each side came from.
- Prefer a check the model cannot satisfy by narration: the measured discipline that worked on PR #141 was requiring the runtime reviewer to **echo the byte count back**. Whether that becomes an executable step or stays an instruction is part of the decision — but if it stays prose, AC-2 has to be satisfied by something else, because an instruction is exactly what was skipped twice.
- Do **not** take the fixture PRs against the live repo. The ISSUE-083 review's own self-inflicted incident (two stray worktrees created on `main`) is the precedent; use `git init --bare` plus a clone, as `tests/test_worktree.py` already does, and stub `gh`.
- Open questions, stated rather than filled in: (a) whether the runtime skills accept an explicit diff/range argument at all, or only a prompt, is **unmeasured** and determines whether option (a) is even viable; (b) whether the auto-collection ran against the main checkout because of CWD or because the runtime skill resolves its own repo root is **unmeasured** — one probe settles it and should precede the decision; (c) how many of this sprint's six earlier degraded reviews would have hit this had they delegated is **unknown** and is not a deliverable.

- **Team-lead note at filing (2026-10-25):** AC-6 requires a live main-session `/review` run, which is an **interactive** obligation inside an issue filed `Manual: false` — the same tension that made ISSUE-082 `Manual: true`. This is acknowledged rather than designed around: AC-1..AC-5 are all auto-dispatchable and close the fail-open on the measured sub-task path, so if AC-6 blocks an otherwise-ready dispatch, split it into a `Manual: true` sibling rather than weakening it or deleting the measurement.

#### Tests
- [ ] Non-empty fixture PR: the step prints `<base>...<head-oid>`, a byte count > 0, the worktree path; exit 0.
- [ ] Zero-byte collection: no `review_delegated_to_*` event for that dimension, and either a non-zero exit with a named reason or a `review_degraded_path_used` event with the chosen token — asserted against the run's JSONL.
- [ ] Genuinely-empty PR vs failed collection: differing exit codes or `reason=` tokens, both exact strings pinned.
- [ ] Regression pin of the measured shape: collection driven from the main checkout while the branch is in `.worktrees/<slug>` → resolved path is the worktree and the byte count equals the fixture's known size.
- [ ] Counter-evidence: a synthesized `docs/review_notes/<ISSUE>.md` contains the byte count and head oid; a run missing either fails.
- [ ] Disarm direction: mutate the non-empty check out → at least one of the above fails (KILLED), counts recorded.
- [ ] Full `tests/test_review_context.py` and `tests/test_review_delegation_guard.py` pass unmodified.

#### Rollback
`git revert`. The revert direction restores a **silently fail-open blocking gate**, which is strictly worse than a noisy one, so prefer tuning the refusal over reverting: if the refusal arm fires on legitimate no-op PRs, widen AC-3's genuinely-empty branch rather than removing the check. If the contract landed in both `skills/review/SKILL.md.tmpl` and `scripts/review_context.py`, revert them **together** — a SKILL.md that instructs a collection step the script no longer provides leaves step 3.1 naming a command that does not exist, and `skills/review/SKILL.md` is generated, so regenerate with `scripts/gen_skills.py` after any template revert. A revert must leave ISSUE-066's `decide` decision table and its three-value reason vocabulary at their current behaviour.

---

### ISSUE-097: Harden trace_query.py's read path and bound its timestamp coercion — the telemetry READER kept none of the defences its writer gained

> ISSUE-071 / PR #143 review (2026-10-25), three Mediums that had no `issues.md` carrier when the sprint closed. The team-lead flagged the gap itself: they were recorded in Discovered Issues and in the committed `docs/review_notes/ISSUE-071.md`, "but that is weaker than an issue" — review lesson 15 exactly, so this is the durable carrier.
>
> The asymmetry is the point. `scripts/kit_telemetry.py`'s **write** path has been hardened twice — ISSUE-058 gave it `O_NOFOLLOW`, realpath containment, an id whitelist and detail truncation, and ISSUE-070 made its containment falsifiable, made a planted FIFO unable to hang a gate, and made the "NEVER raises" contract true. `scripts/trace_query.py` **reads the same attacker-influenced directory** and received none of it: a planted FIFO at a read target hangs it with no timeout, and `_parse_ts`'s `except` is narrow enough that an unmodelled malformation escapes as a traceback rather than a skipped record. Both are the untrusted-workspace-input lesson applied to the half nobody revisited.
>
> The third item is a coverage gap rather than a hardening one: ISSUE-071's AC-4 root resolution leaves **worktree-written streams unread from main**, so events emitted during a sprint phase are invisible to the summary a human would run afterwards — the reader silently under-reports rather than failing.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-071 / PR #143 review Mediums; review lessons "Workspace-persisted state consumed by auto-running hooks is untrusted input — validate on read", "The first numeric coercion of externally-authored text needs a bounded pattern, not a try/except", and "A deferred finding is only real if it has a durable carrier")
- Priority: P1
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-070

#### Goal
`trace_query.py` carries the same read-side defences the writer gained, cannot be hung or crashed by anything a workspace writer can place, and either reads worktree-written streams or reports that it did not.

#### Scope (In/Out)
- In:
  - Read-path hardening on every path `trace_query.py` opens: refuse non-regular files (the FIFO hang), honour the same containment and id-whitelist rules the writer enforces, and bound the read so a large or adversarial stream cannot stall a human-invoked command.
  - Replace `_parse_ts`'s narrow catch with a bounded pattern, so a malformed timestamp skips its record with a reason rather than escaping as a traceback.
  - Decide the AC-4 root gap explicitly: either resolve worktree-written streams from main, or have the summary state which roots it did not read. Silent under-reporting is the one outcome that is not acceptable.
- Out:
  - Any change to the write path (`kit_telemetry.py`) — ISSUE-070 shipped it and its contract is pinned.
  - New telemetry dimensions, or the deferred ISSUE-001 analytics scope.
  - `synthesize_gate_results.py`'s stale docstrings (ISSUE-098).

#### Acceptance Criteria (DoD)
- [ ] Given a FIFO planted at a path `trace_query.py` would read, when the command runs, then it completes with the file skipped and a reason reported — asserted with an execution-bounded test, not a wall-clock-free assertion.
- [ ] Given a stream containing a malformed timestamp, when the summary runs, then that record is skipped with a stated reason and every well-formed record is still counted — no traceback.
- [ ] Given events written from inside a worktree, when the summary runs from main, then those events are either included or the output names the root that was not read.
- [ ] Given each new read-side guard, when its target defect is introduced and then removed, then the verdict flips in both directions — the disarm direction included (review lesson 16).

#### Implementation Notes
- Provenance: `docs/review_notes/ISSUE-071.md` (committed on the ISSUE-071 branch) and the Discovered Issues table of `docs/sprint_state.archive-*` for the 2026-10-25 sprint.
- Import the writer's predicates rather than re-typing them — ISSUE-084 carries the detectability question, but reuse is already the convention and the re-typed-oracle class has six recorded instances.
- Any new bound is a timing constant: env-configurable, documented in the module docstring AND a user-facing doc, with the knob named in the failure message it remediates (review lesson 2).

#### Tests
- [ ] FIFO fixture: bounded completion, file skipped, reason reported.
- [ ] Malformed-timestamp fixture: record skipped with reason, siblings counted.
- [ ] Worktree-root fixture: events included, or the unread root named.
- [ ] Mutation pairs in both directions for each guard.

#### Rollback
`git revert` — read-side hardening is additive and the writer is untouched, so reverting restores today's unhardened reader rather than breaking a consumer.

---

### ISSUE-098: Retire the stale silent-no-op docstrings in synthesize_gate_results.py

> **CLOSED 2026-12-11 — the premise is FALSIFIED. Dropped as ALREADY-SATISFIED, not as declined.**
>
> The issue states that `scripts/synthesize_gate_results.py` "still documents the emit behaviour that ISSUE-067 replaced — the module describes a silent no-op where the shared emitter now announces its fallback". Measured on `main` @`ae972e3`, `grep -n 'silently skip|silent no-op|silently drop'` returns exactly two hits, and **both are the corrected text**:
>
> * `:76` — "...with one `[kit-telemetry]` stdout announcement naming the knob — **no longer a silent no-op**"
> * `:393` — "...`unattributed` run id **instead of silently dropping** the event"
>
> Both describe what the code does today and name the superseded behaviour only to contrast with it, which is the opposite of arguing against itself. The described behaviour is also the tested one (`emit_event`'s announced fallback, ISSUE-067/070).
>
> Recorded as `drop` rather than `done` deliberately: `done` in this registry is tied to a merged PR, and there is no PR here because **no edit is owed**. Writing `done` would manufacture a record of work that never happened — which is the same class of defect this issue was filed about.


> ISSUE-071 / PR #143 review (2026-10-25), Medium, carried here for the same reason as ISSUE-097: it was recorded only in review notes, which review lesson 15 says is not a carrier. `scripts/synthesize_gate_results.py` still documents the emit behaviour that ISSUE-067 replaced — the module describes a silent no-op where the shared emitter now announces its fallback. The file argues against its own code, which is the shape that makes a future reader trust the wrong half.
>
> Deliberately narrow: this is a documentation correction with no behavioural component, filed separately from ISSUE-097 so the hardening work is not held up by it and so neither issue inherits the other's risk profile.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; ISSUE-071 / PR #143 review Medium; review lesson "A deferred finding is only real if it has a durable carrier")
- Priority: P2
- Estimate: 0.5d
- Status: drop
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-071

#### Goal
No docstring in `synthesize_gate_results.py` describes emit behaviour the module no longer has, and the correction is pinned so the next emitter change cannot silently restore the drift.

#### Scope (In/Out)
- In:
  - Correct every docstring and comment in `synthesize_gate_results.py` that describes the pre-ISSUE-067 silent-no-op emit.
  - A guard that fails if the retired wording reappears, written as an occurrence-whitelist against the actually-removed strings rather than a phrasing blacklist (review lesson 4's absence-guard corollary).
  - Sweep the sibling modules the same emitter touches for the identical stale wording; fix what is found or record that none exists.
- Out:
  - Any behavioural change to emission, synthesis, or the gate-results contract.
  - `docs/specs/SPEC-058.md` and `docs/review_notes/ISSUE-058.md`, which are point-in-time records and correctly describe what was true when written.

#### Acceptance Criteria (DoD)
- [ ] Given the module after the change, when its docstrings are read against the shipped emit behaviour, then no statement contradicts the code — enumerated in the PR body, not asserted in general.
- [ ] Given the retired wording reintroduced verbatim, when the guard runs, then it fails naming the location; given the corrected wording, then it passes — mutation-tested in both directions against the strings actually removed.
- [ ] Given the sibling sweep, when it completes, then every module the shared emitter touches is either corrected or recorded as clean, with the list in the PR body.

#### Implementation Notes
- Provenance: `docs/review_notes/ISSUE-071.md`.
- Point-in-time records stay untouched: a SPEC or a review note describing the behaviour of its own date is accurate, and "fixing" it would destroy the audit trail. Only live module documentation is in scope.
- Keep the guard cheap. This is a P2 docs correction; a heavyweight mechanism here would be the unrequested-surface failure ISSUE-079 records.

#### Tests
- [ ] Occurrence-whitelist guard, mutation-tested in both directions.

#### Rollback
`git revert` — documentation-only, no behavioural surface.

---

### ISSUE-099: Make the containment-oracle test location-independent — it fails in every git worktree outside the main repo directory

> Found by the 2026-10-25 independent re-review of ISSUE-081 while establishing that main's movement changed no verdict. `tests/test_kit_telemetry.py::TestContainmentRootDerivation::test_matches_the_oracle_in_this_checkout`, shipped to main by ISSUE-070, **fails in any git worktree located outside the main repo directory**. It is not a merge consequence and not an ISSUE-081 defect — the reviewer's decisive control reproduced it on **pure main at the same scratch path**.
>
> Two independent measurements reconcile it exactly: a clone of the merged tree measures `2815 passed, 1 skipped`; a detached worktree of the same tree at a scratch path measures `2814 passed, 1 skipped, 1 failed`. The delta is this one test and nothing else.
>
> Why it is P1 despite being a single test: **worktrees are how every sprint phase runs.** `wt_setup.sh` puts implement, review and ship inside `.worktrees/`, and the blocking `test` and `smoke` checkpoints execute this suite there. A test whose verdict depends on the checkout's filesystem location is a standing false signal in exactly the harness the kit's gates run under — and the class is worse than the instance, because it teaches every future reader that a red result might be the location rather than the code. This session already paid that tax twice: a reviewer's own in-worktree mutation probe produced 12 phantom failures, and a sprint brief carried a wrong `2740` baseline for the same family of reasons (`test_sprint_queue.py` parametrizes over real `docs/sprint_state.archive-*.md` files, so main collects tests no worktree can reach).

> **AMENDMENT — 2026-10-31 (team-lead, ISSUE-088).** **The reported failure did not reproduce, measured independently twice.** `tests/test_kit_telemetry.py::TestContainmentRootDerivation::test_matches_the_oracle_in_this_checkout` **passed** in the ISSUE-088 worktree (`.worktrees/issue-ISSUE-088-disarm-direction-successor`, 12 of 12 in the class) for both the implement sub-task and the review sub-task, and passes on main. Two sub-agents in separate contexts were each told to expect a failure and each measured a pass, so this is not one agent's mis-read.
>
> **Why this matters more than a stale row.** This issue currently instructs every implementer to expect and ignore a failure in the suite the blocking gates execute. **An instruction to ignore a test that does not actually fail trains the reader to ignore one that does** — it is a manufactured fail-open in the reader rather than in the code. Before any fix is attempted, the first task is to establish the condition under which it fires: the original observation was on pure main at a *scratch path*, not in a `.worktrees/` sibling, so "any worktree outside the main repo directory" is likely the wrong predicate and the real variable may be path depth, symlink resolution, or containment-root derivation relative to the git common dir. Either pin the firing condition with a test or close this issue as not-reproducible — but do not leave the ignore-instruction standing unqualified.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; 2026-10-25 ISSUE-081 re-review, recorded as owed a carrier independent of the ISSUE-081 decision; review lesson "Numbers copied into docs must be generated from the canonical environment" in its test-suite form)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-099-location-independent-oracle
- GH-Issue: 160
- PR: https://github.com/pillip/claude-dev-kit/pull/161
- Depends-On: ISSUE-070

#### Goal
The suite returns the same verdict from the main checkout and from any worktree, so a red result means the code is wrong rather than the test ran somewhere unexpected.

#### Scope (In/Out)
- In:
  - Make `TestContainmentRootDerivation::test_matches_the_oracle_in_this_checkout` location-independent, or scope it to the condition it actually verifies and skip with a stated reason elsewhere. A silent pass is not acceptable — the oracle comparison is worth keeping where it is meaningful.
  - Sweep the suite for the same class and report what is found: tests whose verdict depends on the checkout's filesystem location, and the already-known `test_sprint_queue.py` archive-glob parametrization that makes main collect tests no worktree can reach. Fix what is cheap; carrier what is not.
  - Record the canonical measurement procedure where a reader will hit it — if the main checkout and a worktree legitimately collect different counts, that fact belongs next to the suite command, not in a sprint log.
- Out:
  - Changing `scripts/kit_telemetry.py`'s containment behaviour. ISSUE-070 shipped it, its contract is pinned, and ISSUE-095 carries the remaining directory-swap leg.
  - The worktree tooling itself (ISSUE-083 shipped the remote-tip fix; ISSUE-091 carries the ref-deletion leak).

#### Acceptance Criteria (DoD)
- [ ] Given the suite run from the main checkout and from a worktree at an unrelated path, when both complete, then the pass/fail verdict is identical and any legitimate count difference is explained by a documented, enumerable cause.
- [ ] Given the specific test, when it runs in a worktree outside the main repo directory, then it either passes or skips with a reason naming the condition — never fails for a location reason.
- [ ] Given the location-sensitivity sweep, when it completes, then every instance found is either fixed or carried, with the list in the PR body.
- [ ] Given the fix, when the condition it guards is genuinely violated, then the test still fails — mutation-tested in both directions, so location-independence was not bought by making the assertion vacuous.

#### Implementation Notes
- Provenance: the 2026-10-25 re-review's measurement, recorded in `docs/sprint_state.md` under the ISSUE-081 re-review log with both reconciling numbers.
- The vacuity risk is the real hazard here: the cheapest way to make a location-sensitive test location-independent is to stop asserting anything. AC-4 exists to forbid that, and review lesson 16's disarm direction applies — a test that cannot fail is the same defect wearing a green badge.
- Prefer deriving the expected root from the same oracle the production code consults rather than from the test's own path arithmetic; re-typing the oracle is the class with six recorded instances (ISSUE-084 carries the detectability question).

#### Tests
- [ ] Same-verdict assertion across both checkout shapes, with any count difference enumerated.
- [ ] Mutation pair on the guarded condition: violated → fails, satisfied → passes.

#### Rollback
`git revert` — test-only, no production surface. Reverting restores a test that fails by location, which is the state this issue was filed against.

### ISSUE-100: Decide whether the decidable half of gate-evidence ships on its own — and whether the 15341-insertion retained branch keeps living

> Durable carrier for **SPEC-088 Open Questions 1 and 7**, both of which named only the role "next sprint planner". Filed by team-lead at ISSUE-088's close because a residual whose owner is a role is not a durable carrier (review lesson 15), and because the ISSUE-088 review found AC-8 claimed `met` while 4 of 7 Open Questions were role-only.
>
> **These are one decision, not two.** Whether to lift the detection-only half from `issue/ISSUE-081-gate-evidence` and whether to keep that branch alive are the same question asked from opposite ends: the branch exists *because* the lift might happen, so a decision to decline the lift is also the decision that retires the branch. Deciding them separately is how one of them becomes permanent by default.
>
> **Measured inputs, all from SPEC-088 and re-verified during its review — treat as input, but re-derive anything the Decision rests on.** The detection-only dependency closure is **23 symbols / 268 definition lines**, against **1310** for the full engine and 1881 lines in the file — comfortably inside a normal issue budget, which is what makes this a live question rather than a rhetorical one. Against that: the blocking half was re-derived at **0 of 6** historical instances, detection recall at **1 of 5** against the symbol that actually failed open, and routing the phase at all needs a new `review/gate-evidence` entry in `VERIFIERS` plus the four committed fixtures. The branch is **15341 insertions across 17 files** with no consumer.
>
> **This issue must not re-open the direction property.** ISSUE-088 declined it, with a falsifier and a re-opener recorded in SPEC-088's Decision. A PR that re-litigates the decline fails this issue by construction; the subject here is whether the *decidable* half — a gate with no attributed battery at all — is worth routing on its own.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: none
- PRD-Ref: none (kit self-development; SPEC-088 Open Questions 1 and 7. Native-memory review lessons: "a deferred finding is only real if it has a durable carrier — a PR body is not one", "work added to satisfy a request for a DECISION ships without acceptance criteria", "a control whose legitimate quiet output is identical to its defeated output must emit counter-evidence")
- Priority: P1
- Estimate: 1d
- Status: backlog
- Owner:
- GH-Issue:
- Branch:
- PR:
- Depends-On: none

#### Goal
There is a written verdict on the decidable half: either it ships as a routed phase with its own measured value, or it is declined and `issue/ISSUE-081-gate-evidence` is retired with its measurements preserved in the SPEC record rather than in a branch ref.

#### Scope (In/Out)
- In:
  - A SPEC whose Decision is one of exactly two outcomes — **ROUTE** the decidable half as a `review/gate-evidence` phase, or **DECLINE** it and delete the branch — with the unchosen branch recorded together with the measurement that rejected it.
  - On the ROUTE branch: the detection-only closure actually extracted (not the 1881-line file), the phase registered in `VERIFIERS`, the four fixtures committed as text, and the value argument stated as what the phase catches that no existing phase does — measured against history, not asserted.
  - On the DECLINE branch: preserving the measurements that justify retention today (they are already in `docs/specs/SPEC-081.md` at Status `superseded`, which survives branch deletion) and then deleting the remote and local refs.
  - Either way: a statement of what happens to the four fixtures, which are the only reproducible artifact the branch carries.
- Out:
  - **Re-opening ISSUE-088's declined direction property.** Its Decision, falsifier and re-opener stand.
  - Attribution in any form. The re-review's six remaining disarms all live there, two of them fabricating blocking findings on honest PRs; a decidable-half phase needs detection only.
  - ISSUE-087's detection boundary and verdict vocabulary, ISSUE-086's refusal vocabulary, ISSUE-085's backfill, ISSUE-084's duplicated-oracle decision.
  - Widening `REFUSAL_PATTERNS` or any gate-hood vocabulary — ISSUE-087 owns the detection boundary.

#### Acceptance Criteria (DoD)
- [ ] Given SPEC-100 at `Status: accepted`, when its Decision is read, then it records exactly one of ROUTE or DECLINE for the decidable half, and states the fate of `issue/ISSUE-081-gate-evidence` explicitly in the same Decision rather than leaving it implied.
- [ ] Given the ROUTE branch, when the phase runs against the four committed fixtures, then the exit codes are 1 / 1 / 0 / 1 and `issue_074_non_gate.diff` stays at 0 gates / 0 findings / exit 0, asserted by a test — a decidable-half phase must cost an ordinary PR nothing.
- [ ] Given the ROUTE branch, when the extracted engine is measured, then it is the detection-only closure and a test pins that no attribution symbol was lifted with it, so the layer carrying all six known disarms cannot arrive as a side effect.
- [ ] Given the DECLINE branch, when the branch refs are checked after the PR merges, then both the local and the remote ref are absent, and `docs/specs/SPEC-081.md` still contains the per-instance measurement table — the record outlives the ref. Note ISSUE-091: `wt_cleanup.sh` deletes the local ref while the remote survives, so verify both.
- [ ] Given either branch, when the PR's own diff is read, then ISSUE-088's Decision text in `docs/specs/SPEC-088.md` is byte-unchanged — this issue consumes that decision and does not revise it.

#### Implementation Notes
- Read `docs/specs/SPEC-088.md`'s Decision and M5 first: the 23/268 closure figure is the whole reason this is a real option, and it was re-verified to the digit during review.
- The honest framing: a phase that fires on "no attributed battery at all" is decidable and was never the part that failed. What failed was deciding *polarity*. Keep that distinction in the Decision's own words, or the next reader will re-run ISSUE-081.
- If ROUTE is chosen, the phase's own disarm test must drive the real consumer `bash scripts/checkpoint.sh`, not `analyze()` alone — review lesson 16, six observations at High.
- `skills/review/SKILL.md` is generated; write wording in `skills/review/SKILL.md.tmpl` and regenerate with `python3 scripts/gen_skills.py`.

#### Tests
- [ ] `python3 scripts/validate_spec.py docs/specs/SPEC-100.md --strict` exits 0.
- [ ] ROUTE only — four-fixture replay at 1 / 1 / 0 / 1, plus the no-tax regression on `issue_074_non_gate.diff`.
- [ ] ROUTE only — an attribution-symbol absence pin, mutation-tested in both directions so it fails if an attribution symbol is reintroduced and passes on the honest tree.
- [ ] DECLINE only — both refs absent post-merge; SPEC-081's measurement table still present.

#### Rollback
`git revert`. On ROUTE, reverting removes a phase that had just started reporting, which is safe in the under-detection direction. On DECLINE, reverting cannot resurrect a deleted branch — so delete the refs in a **separate** commit after the SPEC lands, and treat ref deletion as the irreversible step it is.

---

### ISSUE-101: Re-run the arm-only fail-open census on a schedule — the DECLINE's own failure rate currently rests on a prose obligation

> Durable carrier for **SPEC-088 Open Question 6**, raised to High by the ISSUE-088 review as the sharpest instance of the issue's own rule turned on itself. SPEC-088 declined the disarm-direction property partly *because* Option A — an unassisted prose obligation on a reviewer — measured **0 of 4**. It then assigned the measurement of its own failure rate to "the reviewer who next records a fail-open finding, at that finding's review". That is Option A again, pointed at the decision that rejected Option A.
>
> **The asymmetry that makes this worth a carrier rather than a rewrite.** A prose obligation fails silently and indistinguishably from success: if no reviewer ever re-runs the census, the DECLINE looks exactly as healthy as if the census had been run and found nothing. That is the kit's recurring shape — a control whose defeated output is identical to its healthy output — and it is the reason four consecutive fail-opens escalated into ISSUE-081 in the first place.
>
> **What is already measured and must not be re-derived from scratch.** SPEC-081 ran this census once: four recorded instances of "a newly added defence fails OPEN" (ISSUE-068/#121, ISSUE-076/#128, ISSUE-078/#133, ISSUE-072/#135), later re-derived per instance at **0 of 6** for the blocking half and **1 of 5** detection recall. Those are the baseline the next count compares against.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; SPEC-088 Open Question 6, promoted by the ISSUE-088 review. Native-memory review lessons: "a control whose legitimate quiet output is identical to its defeated output must emit counter-evidence, not just an absence of warnings", "a deferred finding is only real if it has a durable carrier", "a disclosed residual is a CLAIM — measure it, or the disclosure itself becomes the defect")
- Priority: P1
- Estimate: 0.5d
- Status: backlog
- Owner:
- GH-Issue:
- Branch:
- PR:
- Depends-On: none

#### Goal
The question "has the arm-only fail-open shape recurred since ISSUE-088 declined the property?" is answered by running something, not by remembering to look — and the answer is recorded where the next reader of SPEC-088 will hit it.

#### Scope (In/Out)
- In:
  - A re-runnable census of the arm-only fail-open shape over merged history, producing a count and a per-instance list against the recorded baseline of 4.
  - Deciding where its output lands so that **not having run it is visible**: an absent or stale result must be distinguishable from a clean one. The whole defect being carried here is a measurement that is silent when skipped.
  - A stated trigger. "At the next fail-open review" is what failed; prefer something a person or a job actually reaches.
- Out:
  - Re-deciding the direction property. ISSUE-088 declined it; this issue measures the consequence.
  - Building the gate. This is a census, not a blocking phase — ISSUE-100 owns the question of whether anything gets routed.
  - Changing `REFUSAL_PATTERNS` or any detection vocabulary (ISSUE-087 owns the boundary).

#### Acceptance Criteria (DoD)
- [ ] Given the census, when it is run against merged history, then it prints a count and a per-instance list, and the count for the pre-ISSUE-088 window equals the recorded baseline of **4** — the instrument is calibrated against known instances before it is trusted on new ones.
- [ ] Given the census has never been run, or its recorded result is older than its stated trigger window, when its output is read, then that state is **distinguishable from a clean result** — asserted by a test that drives the absent-result and stale-result cases, not only the fresh one.
- [ ] Given a hand-constructed arm-only fixture with a known fail-open, when the census runs over it, then it is counted — and when the fixture's disarm battery is added, then it is not. Mutation-tested in both directions, so a census that counts nothing is distinguishable from a repo with nothing to count.
- [ ] Given SPEC-088's Open Question 6, when it is read after this lands, then it names this issue rather than a role.

#### Implementation Notes
- The calibration AC is the load-bearing one. A census that reports 0 on a clean window and 0 because it is broken are the same output; checking it reproduces the baseline of 4 is the only cheap way to tell those apart.
- Do **not** state a target number for the new count. ISSUE-087 measured the Goodhart hazard: requiring a self-application figure to come out at a particular value created an incentive to write code the control could not observe.
- The four baseline instances and their shas are in `docs/specs/SPEC-081.md`'s Problem section and its Supersession table; use those rather than re-finding them.
- Prefer the cheapest instrument that calibrates. This is a counting job, not a gate, and it has no authority to block anything.

#### Tests
- [ ] Calibration: the pre-ISSUE-088 window yields exactly the baseline of 4, with the per-instance list matching the recorded shas.
- [ ] Absent-result and stale-result cases each render distinguishably from a clean result.
- [ ] Arm-only fixture counted; same fixture with a disarm battery not counted.

#### Rollback
`git revert` — measurement-only, no production surface and no gate. Reverting returns the DECLINE's failure rate to the unassisted prose obligation this issue exists to replace, which is the defect rather than a safe state; prefer re-landing.

---

### ISSUE-102: spec_gate.py's SPEC-path resolution makes the sprint-mode auto_spec gate unsatisfiable — it can never return proceed

> **STATUS CORRECTED 2026-12-12.** This read `Status: doing` while the work had shipped weeks earlier — merge commit `4a65414` is on `main` and the Board checkbox was already `[x]`. The queue builds its roster from these detail blocks, so a shipped issue left at `doing` is a false in-progress in the SSOT: the same defect class as ISSUE-105 (a false `done`), in the opposite direction. Found by counting open issues for the 0.8.0 release and reconciling the count against `git log`.

> **Measured during ISSUE-088 from both locations by the implement sub-task, then independently re-reproduced by team-lead before filing.** `spec_path_exists` resolves the issue's `Spec:` value against the directory of the `issues.md` it read (`scripts/spec_gate.py:92` — `(issues_md_dir / spec_path).resolve().exists()`). The kit's Shared-Registry rule puts the `Spec:` field on **main's** `issues.md` and forbids committing registry files to feature branches; `/spec`'s Output Contract writes the SPEC file on the **branch**. So the two artifacts the gate must see together are, by the kit's own two rules, **guaranteed never to co-locate until merge**.
>
> Reproduced both ways on ISSUE-088 at `cc9fe5d`, identical reason string each time:
> - From main: `Spec: docs/specs/SPEC-088.md` is set, `docs/specs/SPEC-088.md` does not exist → `auto_spec`.
> - From the worktree: `docs/specs/SPEC-088.md` exists, but the branch's `issues.md` is frozen at the base commit reading `Spec: none` → `auto_spec`.
>
> **Why this is High and not cosmetic.** `skills/implement/SKILL.md` step 0c instructs: re-run the gate after `/spec` and "if it is still not `proceed`, STOP and report." Taken literally, **every `Spec-Required` issue in sprint mode halts after writing its SPEC** — the gate blocks precisely the issues it was built to help. ISSUE-088 only completed because the sub-task judged the gate's intent satisfied and proceeded anyway, which is a human-shaped override of a mechanical gate and not a thing to rely on twice. A co-located control (both artifacts in one temp dir) returns `proceed`, confirming the logic is right and only the path resolution is wrong.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-102.md
- PRD-Ref: none (kit self-development; measured on ISSUE-088 / PR #145, 2026-10-31, from both locations and re-reproduced by team-lead. Native-memory review lessons: "a newly added defence must be tested in the DISARM direction and through its real consumer", "hand-rolled parsers must match the oracle's edge cases AND its intended boundary")
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner: developer
- GH-Issue: 148
- Branch: issue/ISSUE-102-spec-gate-satisfiable
- PR: https://github.com/pillip/claude-dev-kit/pull/151
- Depends-On: none

#### Goal
A sprint-mode `Spec-Required` issue that has actually produced its SPEC reaches `proceed`, from the main checkout and from its worktree alike, without any agent having to override the gate's verdict by judgement.

#### Scope (In/Out)
- In:
  - Fixing the resolution so the gate can see a SPEC that exists on the branch while the `Spec:` field lives on main — by resolving against the worktree root, consulting both roots, or accepting the branch's own copy. The choice is the issue's to make; it must be stated with the failure mode it accepts.
  - Pinning **both** configurations with tests: field-on-main / file-on-branch, and both co-located. The co-located case already passes, so a test suite that only covers it would have missed this defect entirely.
  - Reviewing `skills/implement/SKILL.md` step 0c's "STOP and report" so a gate that cannot be satisfied does not halt the pipeline silently.
- Out:
  - Changing the Shared-Registry rule or `/spec`'s Output Contract. Both are deliberate; the gate must work with them rather than the reverse.
  - The `hold` / `bypassed` / signal-detection paths, which are unaffected.
  - `validate_spec.py`'s own enforcement holes — **ISSUE-104** owns those.

#### Acceptance Criteria (DoD)
- [ ] Given a sprint-mode `Spec-Required` issue whose `Spec:` field is on main's `issues.md` and whose SPEC file exists only in the branch worktree, when `spec_gate.py` runs from the worktree **and** from the main checkout, then both return `decision: "proceed"` — both locations asserted, since the defect was invisible from either one alone.
- [ ] Given a sprint-mode `Spec-Required` issue whose SPEC genuinely does **not** exist anywhere, when the gate runs from either location, then it still returns `auto_spec` — the fix must not be bought by making the check vacuous. Mutation-tested: delete the SPEC file and the decision must change.
- [ ] Given the co-located configuration, when the gate runs, then it still returns `proceed` — the legacy caller class is pinned and not regressed (review lesson 8).
- [ ] Given `skills/implement/SKILL.md` step 0c, when it is read after this change, then its STOP instruction cannot fire for a configuration the kit's own rules make unavoidable.

#### Implementation Notes
- The one-line diagnosis is at `scripts/spec_gate.py:92`; the kit's conflicting rules are in `skills/implement/SKILL.md`'s Shared Registry Files section and `skills/spec/SKILL.md`'s Output Contract.
- AC-2 is the important one. Resolving against "either root" is the obvious fix and is also the obvious way to make the gate unable to say no; the mutation pin is what separates those.
- `git rev-parse --show-toplevel` from the issue's worktree is the natural oracle for the branch root, but note ISSUE-089: a bare branch name binds to the stale local `main`, so do not introduce a trunk resolution here.

#### Tests
- [ ] Field-on-main / file-on-branch → `proceed`, asserted from both the worktree and the main checkout.
- [ ] SPEC absent everywhere → `auto_spec`, from both locations (the disarm direction).
- [ ] Co-located → `proceed` (legacy pin).

#### Rollback
`git revert`. Reverting restores a gate that halts every issue it fires on, which is the defect rather than a safe state; prefer re-landing the fix.

---

### ISSUE-103: Scope the implement/red checkpoint to the branch's own tests — any pre-existing failure certifies RED

> **STATUS CORRECTED 2026-12-12.** This read `Status: doing` while the work had shipped weeks earlier — merge commit `6a5a5da` is on `main` and the Board checkbox was already `[x]`. The queue builds its roster from these detail blocks, so a shipped issue left at `doing` is a false in-progress in the SSOT: the same defect class as ISSUE-105 (a false `done`), in the opposite direction. Found by counting open issues for the 0.8.0 release and reconciling the count against `git log`.

> **Found during ISSUE-088.** `verify_implement_red` in `scripts/verify_checkpoint.py` runs the **whole** suite and treats any non-zero exit as a successful RED. Its logic is deliberately inverted — pytest failing is the expected outcome — so **any** pre-existing unrelated failure anywhere in the suite certifies the TDD RED phase regardless of whether the branch's new tests fail, or even assert anything. The verifier already carries a hazard note covering exit-5 and JS mis-runs; this route is not covered.
>
> **The reason to file it even though it did not bite.** On PR #145 the RED was separately shown genuine by withholding the artifact under test and running the new module alone (11 failed / 1 passed, then 12 passed once restored). So the gate reported healthy *and* the underlying property happened to hold — which is exactly the state in which a defeated-capable control is cheapest to fix and least likely to be noticed. ISSUE-099 is a live example of the enabling condition: a standing suite failure that implementers are instructed to expect would silently satisfy this gate for every issue.
>
> This is the kit's own recurring shape — a control whose defeated output is identical to its healthy output — applied to the gate that is supposed to prove tests test something.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: docs/specs/SPEC-103.md
- PRD-Ref: none (kit self-development; found on ISSUE-088 / PR #145, 2026-10-31. Native-memory review lessons: "a newly added defence must be tested in the DISARM direction and through its real consumer", "a control whose legitimate quiet output is identical to its defeated output must emit counter-evidence")
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner: implementer
- GH-Issue: 149
- Branch: issue/ISSUE-103-red-scope
- PR: https://github.com/pillip/claude-dev-kit/pull/150
- Depends-On: none

#### Goal
The RED checkpoint passes only when the branch's **own** new or modified tests fail, so a green RED means the new tests have teeth rather than that the suite happened to be red somewhere else.

#### Scope (In/Out)
- In:
  - Scoping the RED run to the branch's added/modified test files, or requiring the observed failure to originate inside them.
  - Distinguishing "the new tests failed" from "the suite was already failing" in the verifier's rendered output, so the reason for a RED pass is visible rather than inferred.
  - Extending the verifier's existing hazard note to name this route.
- Out:
  - The `implement/test` (GREEN) checkpoint, whose logic is not inverted and does not have this failure mode.
  - `_has_real_tests` and the hollow-test predicate — **ISSUE-094** owns its `tests/conftest.py` defect.
  - Fixing whichever suite failure happens to be standing (ISSUE-099 carries the current candidate, and its reproduction is itself disputed).

#### Acceptance Criteria (DoD)
- [ ] Given a branch whose new tests all **pass** but where an unrelated pre-existing test in the suite fails, when `implement/red` runs, then it exits **non-zero** — today it exits 0, and both numbers belong in the PR.
- [ ] Given a branch whose new tests genuinely fail, when `implement/red` runs, then it exits 0 and its output names which of the branch's own test files failed — the arm direction, with the reason made visible rather than implied.
- [ ] Given a branch whose new tests fail **and** an unrelated test also fails, when the checkpoint runs, then it still exits 0 — the fix must not be bought by refusing whenever the suite is imperfect.
- [ ] Given the verifier's hazard note, when it is read after this change, then it names this route alongside the existing exit-5 and JS-mis-run cases.

#### Implementation Notes
- `verify_implement_red` is in `scripts/verify_checkpoint.py`; `_changed_files_vs_base` and `_existing` already compute the branch's own test-file delta for `verify_implement_tests_written`, so the scoping input exists and should be reused rather than re-derived — re-typing an oracle is the class with six recorded instances.
- AC-3 is the one that keeps this honest. The cheap fix is "refuse if anything else is red", which trades a fail-open for a fail-closed that will be bypassed within a sprint.
- Note the interaction with ISSUE-094: if the hollow-test predicate reddens on an edited `tests/conftest.py`, that failure would also satisfy today's RED gate.

#### Tests
- [ ] New tests pass + unrelated test fails → non-zero (the disarm direction; this is the defect).
- [ ] New tests fail → 0, with the failing branch test file named.
- [ ] New tests fail + unrelated test fails → 0 (no over-refusal).

#### Rollback
`git revert` — reverting restores a RED gate that any unrelated red test satisfies. Safe only in the sense that it blocks nothing; prefer re-landing.

---

### ISSUE-104: Make SPEC validation actually enforce — two measured fail-open routes in one control

> **Found during the ISSUE-088 review and re-measured by team-lead before filing.** Two independent routes by which a SPEC can be invalid and nothing says so. They are filed together because they are the same control's two legs and fixing either alone still leaves SPEC validity unenforced — but each has its own AC and its own disarm test.
>
> **Route 1 — CI runs the validator in a mode that cannot fail.** `.github/workflows/ci.yml:45` runs `uv run python3 scripts/validate_spec.py docs/specs/`. `main()` ends with `return 1 if args.strict or target.is_file() else 0`, so in **directory mode without `--strict`** violations are printed and the process exits **0**. CI prints a violation list and goes green. Measured on main at `cc9fe5d`: 22 SPECs, 0 violations, exit 0 — so the control is currently defeated-capable with nothing to catch, which is why it has gone unnoticed. One flag fixes it.
>
> **Route 2 — a deferral-shaped SPEC passes with zero errors.** `validate()` guards the chosen-option check with `if spec["chosen_option"] and spec["options"]:` (`scripts/validate_spec.py:176`), and nothing anywhere asserts `chosen_option` is non-empty (`parse_spec` initialises it to `""`). So a SPEC whose Decision names **no** option validates clean. Confirmed by execution, not by reading: taking the real, currently-passing `SPEC-066.md`, `validate()` returns 0 errors unmutated, and still returns **0 errors** with `chosen_option` emptied.
>
> **Why Route 2 matters beyond tidiness.** A SPEC that decides nothing is exactly the artifact ISSUE-088's AC-1 forbids ("A Decision that defers the choice to a further carrier fails this AC") — and the validator that the sprint's spec gate leans on cannot see it. At present the only thing in the repo closing this hole is a single guard in `tests/test_spec_088_decision_contract.py`, which is a test for one specific SPEC rather than a property of the validator.

> **AMENDMENT — 2026-11-07 (orchestrator, from SPEC-102 Open Question 3).** SPEC-102's D1 **declines** gate-side SPEC content validation for the spec gate, and names this issue as the adjacent half: the open question is whether `proceed` should ever depend on `validate_spec.py`'s verdict, and it **cannot be answered until this issue's enforcement holes are closed** — gating on a validator that passes an empty Decision would buy nothing.
>
> One measured asymmetry this issue must respect, recorded so it is not re-derived: **CI runs `validate_spec.py docs/specs/` without `--strict`**, and `main()` ends with `return 1 if args.strict or target.is_file() else 0` — so a **directory target exits 0 even with violations**. That is the enforcement hole in its exact form.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; found in the ISSUE-088 / PR #145 review, both routes re-measured by team-lead 2026-10-31. Native-memory review lessons: "a control whose legitimate quiet output is identical to its defeated output must emit counter-evidence", "a newly added defence must be tested in the DISARM direction and through its real consumer", "a disclosed residual is a CLAIM")
- Priority: P1
- Estimate: 0.5d
- Status: backlog
- Owner:
- GH-Issue:
- Branch:
- PR:
- Depends-On: none

#### Goal
An invalid SPEC fails something: CI goes red on a violation, and a SPEC whose Decision chooses nothing is a violation.

#### Scope (In/Out)
- In:
  - Route 1: make the CI invocation enforce (the `--strict` flag, or a directory-mode default that exits non-zero), and decide which, stating what the chosen default does to a repo that already has violations.
  - Route 2: make an empty `chosen_option` an error in `validate()`, so a deferral-shaped SPEC cannot validate clean.
  - A pass over the existing 22 SPECs before enforcement lands, so turning the gate on does not immediately red CI for pre-existing content — and a statement of what was found.
  - Folding `tests/test_spec_088_decision_contract.py`'s generic guards into `tests/test_validate_spec.py` once Route 2 lands, since a property of the validator belongs in the validator's tests rather than in one SPEC's bespoke module. Verified during the ISSUE-088 review: all 23 SPECs pass today, so a `glob("SPEC-*.md")` parametrize is viable.
- Out:
  - The content of any individual SPEC. This issue makes the validator honest; it does not re-decide anybody's Decision.
  - `scripts/spec_gate.py`'s path resolution — **ISSUE-102** owns that.
  - `validate_issues.py`'s warn-without-enforcing behaviour, which is the same shape in a different script and should get its own carrier if it is worth fixing.
  - Adding new required sections or changing the measurable-trade-off heuristic.

#### Acceptance Criteria (DoD)
- [ ] Given a directory containing at least one SPEC with a violation, when the **CI invocation as written in `.github/workflows/ci.yml`** runs, then it exits non-zero. Asserted by driving the real consumer's command form, not `validate()` alone — the defect lives in the invocation, so a unit test on the function would not have caught it.
- [ ] Given a directory where every SPEC is valid, when the same invocation runs, then it exits 0 — the enforcement is not bought by refusing unconditionally.
- [ ] Given a SPEC whose Decision names no option, when `validate()` runs, then it returns at least one error naming the missing choice. Mutation-tested from a real passing SPEC by emptying `chosen_option`, which today yields 0 errors.
- [ ] Given every SPEC currently in `docs/specs/`, when the enforcing invocation runs after this change, then it exits 0 — enforcement lands on a clean tree, or the PR says which SPECs were fixed to get there.
- [ ] Given `tests/test_spec_088_decision_contract.py` after the fold, when the generic validator properties are located, then they live in `tests/test_validate_spec.py` and the mutation coverage recorded in ISSUE-088's review (14 mutants, 13 killed, 1 deliberate negative control) is preserved or improved — a consolidation that loses guards is a regression.

#### Implementation Notes
- Route 1 is one word. Route 2 is one condition. The work here is almost entirely in the disarm tests and the pre-enforcement sweep; budget accordingly and resist expanding the validator.
- AC-1's "drive the real consumer" clause is the lesson this defect teaches: the function was fine and the *call* was wrong, so unit coverage of `validate()` could never have found it.
- Keep the negative control when folding. The ISSUE-088 review's 14th mutant deliberately un-bullets a trade-off line that the oracle legitimately accepts, proving the guards do not fire on honest input; a consolidation that drops it loses the both-directions property.
- `_iter_spec_files` globs `SPEC-*.md`, so a parametrized test over real SPECs is a two-line change — but note the user-level rule that derived facts about records should not be linted. Pin the validator's behaviour, not the documents' prose.

#### Tests
- [ ] CI command form against a directory with a violation → non-zero; against a clean directory → 0.
- [ ] Empty `chosen_option` on a real passing SPEC → at least one error (mutation from the honest tree).
- [ ] Full `docs/specs/` sweep under the enforcing invocation → 0.
- [ ] Post-fold mutation count at least matches the recorded 13 killed + 1 negative control.

#### Rollback
`git revert`. Reverting restores a validator that prints violations into a green CI job and accepts SPECs that decide nothing — the defect rather than a safe state. Prefer re-landing. If CI reddens on pre-existing content after the fact, fix the content rather than reverting the enforcement.

---

### ISSUE-105: Resolve the Status=done contradiction between implement step 12 and the team-lead contract

> **Observed on ISSUE-088, 2026-10-31.** `skills/implement/SKILL.md` step 12 instructs: "Record PR URL in issues.md; set Status=done". `agents/team-lead.md`'s quality criteria instruct: "Never mark an issue as 'done' unless it has been shipped (PR merged)". Both are mandatory, they contradict each other, and an implement sub-task following its own skill faithfully leaves `Status: done` on main's `issues.md` while the PR is still open and unreviewed.
>
> That is what happened: ISSUE-088 was marked `done` at the end of IMPLEMENT with PR #145 open, and team-lead reverted it to `doing` under `registry_edit.sh` before dispatching review. **The cost is only visible if the session dies in between** — a crash between implement and ship would have left a merged-looking `done` on an unmerged PR, and the sprint queue's next-action logic reads exactly that field. Fifteen infrastructure deaths occurred in the session that observed this, so the window is not hypothetical.
>
> The deliverable is a decision about which document yields, not a patch to whichever one is noticed first. Note that `/implement` is also used **standalone**, outside a sprint, where there is no ship phase to finalise the registry — so "just delete step 12's status write" may strand the non-sprint caller.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; observed on ISSUE-088 / PR #145, 2026-10-31. Native-memory review lessons: "a deferred finding is only real if it has a durable carrier", "relaxing a shared contract for a new caller class must be scoped to that class, with legacy failure modes pinned")
- Priority: P2
- Estimate: 0.5d
- Status: backlog
- Owner:
- GH-Issue:
- Branch:
- PR:
- Depends-On: none

#### Goal
An issue's `Status` field means one thing, and no skill instructs an agent to write a value another contract forbids — in sprint mode or standalone.

#### Scope (In/Out)
- In:
  - Deciding which document yields, with the **standalone `/implement`** caller explicitly considered: in sprint mode `/ship` finalises the registry, but there is no ship phase outside a sprint, so the two caller classes may legitimately need different terminal states.
  - Making the two documents agree in writing once decided (`skills/implement/SKILL.md.tmpl` and `agents/team-lead.md`).
  - Checking whether any consumer reads `Status: done` as "merged" — `scripts/sprint_queue.py` and `validate_issues.py` are the candidates — since the field's meaning is only as good as its readers' agreement.
- Out:
  - The `Board` checkbox convention, which is a separate surface with its own update path.
  - `scripts/registry_edit.sh` and the locking contract (ISSUE-074), which worked correctly here.
  - Adding a new Status value, unless the Decision explicitly concludes the vocabulary is the problem.

#### Acceptance Criteria (DoD)
- [ ] Given `skills/implement/SKILL.md` and `agents/team-lead.md` after this change, when both are read, then neither instructs a `Status` write the other forbids, for either the sprint-mode or the standalone caller — asserted as an occurrence count over the literal instruction strings actually changed, never as a phrasing blacklist.
- [ ] Given a standalone `/implement` run with no sprint and no ship phase, when it completes, then the issue reaches a terminal state the Decision names, and that state is reachable without a ship phase — the legacy caller class is pinned rather than stranded (review lesson 8).
- [ ] Given every consumer that reads the `Status` field, when they are enumerated in the PR body, then each is listed with whether it treats `done` as "merged" — so the field's meaning is agreed by its readers and not only by its writers.

#### Implementation Notes
- `skills/implement/SKILL.md` is **generated** — edit `skills/implement/SKILL.md.tmpl` and regenerate with `python3 scripts/gen_skills.py`, or `tests/test_gen_skills.py` will fail on drift.
- The occurrence-whitelist form in AC-1 matters: assert zero occurrences of the exact strings this PR removes, not of a paraphrase. A phrasing blacklist is the hand-rolled-parser failure the kit has recorded repeatedly.
- The standalone path is the reason this is a decision and not a one-line deletion. Measure what a non-sprint `/implement` leaves behind today before choosing.

#### Tests
- [ ] Occurrence count of each removed instruction string is 0 in both generated files and their templates; generated files match their templates.
- [ ] Standalone-mode terminal state reached without a ship phase.

#### Rollback
`git revert` — documentation and skill text only. Reverting restores the contradiction, which is the defect; prefer re-landing.

---

### ISSUE-106: Measure whether the main-session delegated review auto-collects the PR's own diff — the path ISSUE-096 binds but never observed

> **Split out of ISSUE-096 AC-6, exactly as ISSUE-096's own team-lead note at filing directs:** "AC-6 requires a live main-session `/review` run, which is an **interactive** obligation inside an issue filed `Manual: false` — the same tension that made ISSUE-082 `Manual: true`. This is acknowledged rather than designed around: AC-1..AC-5 are all auto-dispatchable and close the fail-open on the measured sub-task path, so if AC-6 blocks an otherwise-ready dispatch, **split it into a `Manual: true` sibling rather than weakening it or deleting the measurement**." ISSUE-096 ships AC-1..AC-5 and AC-7 (PR #147); this issue is the sibling, and the measurement is carried over **unweakened**.
>
> **This issue IS the durable carrier.** The obligation is not discharged by a note in ISSUE-096's PR body — review lesson 15, "a deferred finding is only real if it has a durable carrier — a PR body is not one", is the reason ISSUE-082, ISSUE-084 and ISSUE-097 exist in this file at all. A deferral recorded only in #147's PR body would be the same unreal deferral, so it is recorded here instead.
>
> **What is unknown, and why either answer is worth half a day.** ISSUE-096 binds the delegated review to an explicit `<base>...<head-oid>` range for the **sub-task** path — the path on which the silent fail-open was reproduced **four times across three sprints** (PR #139, PR #141, PR #145, all auto-collecting against the main checkout and arriving with the literal `DIFF CONTENT: (Bash completed with no output)`). Whether the **main-session** path auto-collects the same way is **unmeasured**. If it does not, ISSUE-096's binding is belt-and-braces there and the kit can say so. If it does, the same silent fail-open is **live on a blocking gate nobody has checked**. Either answer is useful; the current state — unknown, while the matrix row's own scope limit says in writing that "the MAIN-SESSION path was never probed" — is what is not.
>
> **Why `Manual: true`.** The measurement needs a `/review` begun from a **main-session, non-sub-task** context. Every agent context in the sprint pipeline **is** a Task sub-task — team-lead, planner, implement and review all run as sub-agents — so a `/review` dispatched from any of them is, by construction, the sub-task path that has already been measured four times. The main-session path is reachable **only** by a human typing `/review` at an interactive prompt; it is structurally unreachable from automation. That is the entire reason this measurement is still missing after four reproductions of its sibling. The flag is the guard; the reason is stated here so a future reader does not helpfully clear it and auto-dispatch a run that can only re-measure the sub-task path.
>
> **Precedent, deliberately followed:** ISSUE-082 is the existing `Manual: true` measurement sibling of a `Manual: false` parent (ISSUE-072), split for the identical reason — an AC demanding a live run in a context the shipping session cannot enter. This issue copies that shape: one measurement, one matrix row, one narrow shape guard, and an explicit instruction to leave the issue **open** rather than record a result the run could not produce.
>
> **Why P1.** The subject is a **blocking** gate whose defeated output is byte-identical to its healthy output, and the unknown sits on the half of it nobody has looked at — the same class the kit escalated into ISSUE-081 after four consecutive fail-opens. It is P1 rather than P2 because P2 is where this repo's standing measurement obligations go stale (ISSUE-075, ISSUE-079, ISSUE-084, ISSUE-085 are all long-dormant), and a *stale* unknown on a blocking gate is the thing to avoid. P1 here means "take it the next time a human is in the loop" — **not** "schedule it ahead of code work": `Manual: true` already makes it undispatchable by a sprint iteration, so it cannot displace autonomous capacity.

- Track: platform
- UI: false
- Platform: web
- Manual: true
- Spec-Required: false
- Spec: none (a measurement is not a design; ISSUE-096 made the decision this run observes)
- PRD-Ref: none (kit self-development; carries ISSUE-096 AC-6 verbatim per ISSUE-096's team-lead note at filing, 2026-10-25, split by team-lead on 2026-10-31 during the ISSUE-096 implement phase. Native-memory review lessons: "a deferred finding is only real if it has a durable carrier — a PR body is not one" (this issue IS the carrier); "an attestation that can satisfy a gate is forgeable — a producer-printed digest is an attestation, a consumer-echoed digest is a verification"; "a gate whose subject is COMPUTED must distinguish 'computed and empty' from 'could not compute'"; "before concluding a runtime capability is absent, check whether your own configuration caused the absence"; "a control whose legitimate quiet output is identical to its defeated output must emit counter-evidence")
- Priority: P1
- Estimate: 0.5d
- Status: backlog
- Owner:
- GH-Issue:
- Branch:
- PR:
- Depends-On: ISSUE-096

#### Goal
`docs/cc_feature_matrix.md` records, from one live main-session `/review` run on post-ISSUE-096 code, the **literal byte count the runtime review skill reported receiving** and the verdict `auto-collection empty` or `auto-collection correct` — so the main-session delegated path is either known to be sound (ISSUE-096's binding is belt-and-braces there) or known to be the only thing standing between a blocking gate and a clean bill on a diff nobody read.

#### Scope (In/Out)
- In:
  - **One live `/review` run from a main-session (non-sub-task) context**, on a PR whose diff against its base is non-empty, against a checkout that **already carries ISSUE-096's merged fix** — the measurement is of post-fix behaviour.
  - Recording the result as **one new dated row** in `docs/cc_feature_matrix.md`'s sub-agent skill-invocation area, carrying the byte count, the verdict string, the date, the `claude --version` build, and the observed invocation context.
  - Requiring the byte count to be **echoed by the runtime skill** and comparing it against the kit-side count, recording both when they differ.
  - A **narrow both-directions shape guard** on the new row, sized to the shape pins only (byte count, verdict string, date present and load-bearing).
  - Recording a **blocker** and leaving this issue open if the run cannot produce a number.
- Out:
  - **Fixing** the main-session path. If the verdict is `auto-collection empty`, the fix needs its own carrier — this issue's deliverable is the measurement, and growing it into a fix is how a 0.5d measurement becomes an undispatchable programme.
  - ISSUE-096's AC-1..AC-5 and AC-7 — all shipped by ISSUE-096 and treated as given here.
  - ISSUE-082's session restart and plugin update, and its two-sided `Skill`-grant re-probe. If a human happens to be in a restarted session, both can be *run* in one sitting, but they are **not** folded: ISSUE-082 amends an existing row in place and pins its row count, and conflating them would put this issue's new row inside that pin.
  - ISSUE-104's `validate_spec.py` fail-open routes, ISSUE-105's `Status: done` contradiction, ISSUE-099's location-sensitive containment test. None are prerequisites and none belong in this row.
  - Any change to `scripts/review_context.py`'s decision logic or its three-value reason vocabulary.

#### Acceptance Criteria (DoD)
- [ ] **The row exists and carries a literal byte count.** Given one `/review` run begun from a main-session (non-sub-task) context, on a PR whose diff against its base is non-empty, against a checkout containing ISSUE-096's merged fix, when step 3.1 delegates and the runtime skill reports what it received, then `docs/cc_feature_matrix.md` gains **one** new row in the sub-agent skill-invocation area whose Notes cell contains an **integer byte count** for the diff the runtime skill received, exactly one of the literal verdict strings **`auto-collection empty`** or **`auto-collection correct`**, the ISO date of the run, and the `claude --version` string. **A row that describes the behaviour without a byte count fails this AC** — as does a row whose only number is a `diff --git` header count or a sha256, which are corroboration and not the required measurement.
- [ ] **The byte count is consumer-echoed, not producer-printed.** Given the reviewing context computed its own byte count for the same range, when the row is written, then the number recorded as the measurement is the one the **runtime skill stated in its own output**, and the row names **both** numbers — kit-side and skill-echoed — together with whether they matched. A row recording only the count the kit printed *at* the skill fails this AC: a producer-printed digest is an attestation, and only a consumer echo is a verification. The precedent is PR #145, where the code reviewer's regenerated count matched **only because the echo was required and checked**.
- [ ] **"Empty" and "could not measure" are distinct recorded outcomes, and the second does not close this issue.** Given a run in which no byte count is obtained — the skill echoed none, or the delegation never occurred, when the result is recorded, then the row carries the literal string **`could-not-compute`** plus the named reason, **`auto-collection empty` is not written**, and this issue **stays open** with the blocker recorded. A run that records `auto-collection empty` without a byte count behind it fails this AC, because an absent measurement and a measured zero are different facts and only one of them is evidence.
- [ ] **The observed invocation context is stated, not inferred.** Given the new row, when it is read, then it states how the context was determined to be a main session rather than a Task sub-task, which tool actually carried the delegation (`Skill`, `SlashCommand`, or neither), and the plugin version resolved for the session. A row stating only the outcome fails this AC: a null main-session result is indistinguishable from a **configuration artifact** — a frozen agent registry or a stale plugin cache — without it, which is precisely the trap ISSUE-082 was filed around after a 0.5.0 cache was nearly measured as evidence about 0.7.0 code.
- [ ] **The new row does not redden the existing guard, and its own shape pins are load-bearing in both directions.** Given the new row added, when `tests/test_subagent_skill_grant.py` runs, then `test_exactly_one_subagent_skill_invocation_row_exists` **passes unmodified** and the full pre-existing module passes unmodified; any test that must change is named in the PR as a change to an ISSUE-072 acceptance criterion. And given the new row mutated one field at a time — byte count removed, verdict string removed, date removed — when the new shape guard runs on each, then **each** mutation fails it, and the unmutated row passes, so the guard pins the row's shape rather than its existence.

#### Implementation Notes
- **What the human has to do, and why no agent can.** Open an interactive session, be on a checkout that already has ISSUE-096 merged, pick a PR with a non-empty diff, type `/review` **at the main prompt** (not via `Task`, not inside any `claude-dev-kit:*` sub-agent), let step 3.1 delegate, and then read back the byte count the runtime skill states for the diff it received. The reason this cannot be delegated: every agent context in the sprint pipeline **is** a sub-task, so a `/review` issued from team-lead, planner, implement or review re-measures the already-measured sub-task path by construction. Four reproductions of the sub-task failure exist and zero main-session observations do, and that asymmetry is a property of who can type, not of anyone's diligence.
- **The matrix guard collision is real and is the one gotcha here.** `tests/test_subagent_skill_grant.py` selects matrix rows whose FEATURE cell matches **both** `_FEATURE_CUE = r"sub-agent context"` and `_SKILL_WORD = r"\bSkill\b"`, and `test_exactly_one_subagent_skill_invocation_row_exists` asserts exactly one such row — with ISSUE-082 independently chartered to pin that row's count while amending it in place. So word the new row's FEATURE cell for the feature it actually measures (the **main-session** delegated path's diff auto-collection) **without** the literal phrase `sub-agent context`; it then lands adjacent to the existing row in the same area, satisfying AC-1's placement, while both cues fail to match and the existing pin stays green. Verify by running that module, not by reading it. (Line numbers deliberately omitted — the file is edited by other issues; locate the predicates by name.)
- **Key on the feature name, never the row number.** The matrix renumbers on insertion — the test file says so in its own comment. Do not write a row number into any guard.
- **The existing row already states the gap this issue closes.** Its Notes cell carries the scope limit verbatim: "the MAIN-SESSION path was never probed … this row is evidence about sub-task contexts only, not against the interactive path." That sentence is the unknown; this issue's row is its answer. Leave that row's own text alone — amending it is ISSUE-082's job and the two edits would collide under the lock.
- **Shrink the guard rather than grow it.** ISSUE-082's notes record why: the existing row's ~60-line `ROW_REQUIREMENTS` phrasing lint is a record-accuracy test, i.e. an issue generator that fails on the next CC bump for reasons that are not defects. The new row's guard is three shape pins and nothing more. Do **not** write a test that re-checks the *conclusion* against a live runtime.
- **If the run cannot happen** — no interactive session available, ISSUE-096 not yet merged, no suitable PR — the honest outcome is to record the blocker and leave this issue open. Recording a negative result from a context that could not have produced a positive one is the false-negative failure `Manual: true` exists to prevent.
- Files touched: `docs/cc_feature_matrix.md` (one new row), one narrow shape guard (new test, or a new class in `tests/test_subagent_skill_grant.py` kept clear of the existing cue predicates), and `issues.md` only to the extent of this issue's own fields — under the registry lock via `scripts/registry_edit.sh`.

#### Tests
- [ ] New-row shape guard, arm direction: the complete row passes.
- [ ] New-row shape guard, disarm direction: byte count removed → fails; verdict string removed → fails; date removed → fails. Each mutation asserted separately, counts recorded in the PR.
- [ ] Verdict vocabulary pin: the row's verdict cell matches exactly one of `auto-collection correct`, `auto-collection empty`, `could-not-compute`; a row carrying two of them, or none, fails.
- [ ] `test_exactly_one_subagent_skill_invocation_row_exists` and the full pre-existing `tests/test_subagent_skill_grant.py` pass **unmodified** with the new row present.

#### Rollback
`git revert`. The deliverables are one record plus one narrow shape guard, so a revert loses no behaviour — but **keep the measurement even on a revert**: it stays true independently of what the kit decides to do about it, and discarding it returns the main-session path to the unmeasured state this issue exists to end, which is the ISSUE-014 "verify in the feature matrix before relying" rule running backwards. If the row recorded `auto-collection empty`, do **not** revert it while leaving any document describing ISSUE-096's binding as belt-and-braces on the main-session path — that combination asserts, in the kit's own voice, the opposite of the only observation anyone has made.

---

### ISSUE-107: Scope the review-subject checkpoint's trigger to the receipts that can satisfy it — a legacy delegation event wedges the gate

> **Measured through the public CLI only, during the ISSUE-096 review 3 (2026-11-03).** `scripts/verify_checkpoint.py::_review_subject_bound()` requires the `## Review Subject` block whenever the run file holds **any** event whose `event_type` is a `review_delegated_to_*` and whose `issue_id` matches. `scripts/review_context.py::_verified_dimensions()` — the predicate `record-subject` is satisfied by — additionally requires that receipt's payload to carry `head_oid`, `diff_sha256` and `diff_bytes` matching the freshly collected subject. **The trigger set is strictly larger than the satisfiable set.**
>
> The legacy pre-ISSUE-096 emit path writes a delegation event with none of the three: `python3 scripts/review_context.py emit --event review_delegated_to_code_review --pr 7 --issue ISSUE-096` exits **0** and lands `payload: {"pr_number": "7"}`. With that as the only receipt, the checkpoint returns False and instructs the operator to run `record-subject`; `record-subject` then refuses with `reason=verification-missing` at exit **2**. Review skill step 5 forbids hand-editing the notes, so **there is no way forward** — the review phase for that issue is **wedged**.
>
> **Why P1 and not High.** It fails **CLOSED**: no false clean bill is issued, which is the right direction for a gate to break. But a blocking-gate wedge is exactly the class that cost ISSUE-081 four review cycles, and the operator's only escape is to do the thing the skill forbids.
>
> **Root cause, named.** This is review lesson 8 — "tightening a shared contract for a new caller class must be scoped to that class, with legacy failure modes pinned." The new gate's **trigger** fires on the legacy caller class it was never meant to govern. Both of the new tests plant `payload: {"diff_bytes": 810}` and pin only the trigger, so the gap is untested in **exactly the arm that matters**.
>
> **This issue owns the interaction ISSUE-096 could not.** ISSUE-096's AC-7 forbade touching `tests/test_review_context.py`, which is precisely why the legacy emit path was deliberately left in place rather than re-anchored or removed. The deferral was correct; the carrier is here.
>
> **Secondary concern, folded in rather than left loose.** The delegation receipt lives inside the worktree being reviewed, under `.claude/runs/`, which is gitignored — so it is never committed and it vanishes with `wt_cleanup.sh`. After cleanup, a review that genuinely delegated is indistinguishable from one that never did, which is the "defeated output renders identically to healthy output" shape the kit keeps filing against itself.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; observed during the ISSUE-096 review 3, 2026-11-03, measured through the public CLI only. Native-memory review lessons: "tightening a shared contract for a new caller class must be scoped to that class, with legacy failure modes pinned"; "a newly added defence must be tested in the DISARM direction and through its real consumer"; "a control whose legitimate quiet output is identical to its defeated output must emit counter-evidence"; "a deferred finding is only real if it has a durable carrier")
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- GH-Issue: 166
- Branch: issue/ISSUE-107-review-subject-trigger
- PR: https://github.com/pillip/claude-dev-kit/pull/167
- Depends-On: ISSUE-096

#### Goal
The set of receipts that FIRES the review-subject checkpoint equals the set that can SATISFY it, so no reachable receipt shape can leave the review phase with a blocking gate that refuses and a remedy that refuses back.

#### Scope (In/Out)
- In:
  - Narrowing `_review_subject_bound()`'s trigger to receipts that carry the subject fields `_verified_dimensions()` requires, so the firing set is a subset of the satisfiable set.
  - An **invariant test** asserting that property directly: every receipt shape that fires the gate is satisfiable, enumerated rather than asserted in general.
  - Pinning the legacy emit path's failure mode explicitly — the shape that wedges today becomes a passing, named case, and the regression is captured.
  - Deciding and pinning the post-`wt_cleanup.sh` outcome: the receipt is gitignored and worktree-local, so "receipt gone" must not read as "never delegated".
  - The interaction ISSUE-096's AC-7 ring-fenced: this issue is allowed to touch the legacy emit path and `tests/test_review_context.py`, and says so.
- Out:
  - Re-anchoring `cmd_emit` off `Path.cwd()` and the step-3.1 `$WT/` anchor — **ISSUE-108** owns both.
  - The nested-fence defect in the heading detector — **ISSUE-109** owns it.
  - Any change to `collect` / `delegate` / the echo gate's own verification arithmetic, or to the 25-token reason vocabulary.
  - Weakening the gate for the shape it was built for: a delegated review with a verified receipt and no `## Review Subject` block must still FAIL.
  - Moving the receipt out of `.claude/runs/` or making it tracked — if the cleanup decision turns out to need that, it is a separate carrier.

#### Acceptance Criteria (DoD)
- [ ] **The legacy receipt no longer fires a requirement it cannot satisfy.** Given a run whose only receipt is the one the legacy emit path writes (`python3 scripts/review_context.py emit --event review_delegated_to_code_review --pr 7 --issue ISSUE-NNN`, which exits 0 and lands `payload: {"pr_number": "7"}`), when `verify_checkpoint.py review review --issue ISSUE-NNN` runs against notes carrying the three required headers and no `## Review Subject` block, then it exits 0 and does not print the `record-subject` instruction.
- [ ] **The gate still fires in the direction it was built for.** Given a run whose receipt carries `head_oid`, `diff_sha256` and `diff_bytes` matching the collected subject (the shape `delegate`'s echo gate writes), when the same checkpoint runs against notes with no `## Review Subject` block, then it FAILs and prints the `record-subject` remedy, with the exact rendered line pinned by test.
- [ ] **Every receipt shape that fires the gate is satisfiable.** Given the enumerated set of receipt payload shapes that make `_review_subject_bound()` require the block, when each is passed to `_verified_dimensions()` together with the subject it was emitted for, then every one of them returns a non-empty dimension list; a shape that fires but cannot be satisfied fails this AC, and the test enumerates the shapes rather than asserting the property in prose.
- [ ] **A vanished receipt cannot read as "never delegated".** Given a worktree whose `.claude/runs/` tree has been removed the way `wt_cleanup.sh` removes it, after a review that DID delegate, when the checkpoint runs, then the outcome is the one the PR body names (pass-with-disclosure or fail), and a test pins that exact rendered line so the post-cleanup run stays distinguishable from a review that never delegated.
- [ ] **ISSUE-096's pinned test surface is accounted for, not quietly rewritten.** Given this change, when `tests/test_review_context.py` and ISSUE-096's subject-binding test module run, then both pass, and every test this PR modifies is named in the PR body as a change to a specific ISSUE-096 acceptance criterion — AC-7 forbade editing the first of them, which is the reason the legacy emit path survived to wedge the gate.

#### Implementation Notes
- The two predicates to reconcile: `scripts/verify_checkpoint.py::_review_subject_bound()` (trigger — currently `any(event.get("issue_id") == issue_id for event in receipts)` over `rc._read_receipts(wt)`, which filters only on `event_type in DELEGATION_EVENTS` and `isinstance(payload, dict)`) and `scripts/review_context.py::_verified_dimensions()` (satisfier — additionally compares `head_oid`, `diff_sha256`, `diff_bytes`). Locate them by name; line numbers move.
- Prefer narrowing the trigger in **one** place that both sides read, rather than re-typing the field check in `verify_checkpoint.py`. The re-typed-oracle class has six recorded instances in this repo and ISSUE-084 carries the detectability question; reuse is already the convention.
- `_review_subject_bound()`'s own docstring already discloses one blind spot (an unreadable runs directory means the requirement cannot fire). Keep that disclosure accurate after the change — if the trigger narrows, the disclosure's wording may stop matching the code, which is the ISSUE-098 shape.
- The refusal path in `_read_receipts` already treats `verification-unconfigured` / `verification-missing` as "no receipt can exist" and returns True. That is the arm the cleanup AC interacts with; decide deliberately whether a *deleted* runs tree lands there or somewhere louder, and say which in the PR.
- Do not take fixtures against the live repo. Use `git init --bare` plus a clone as `tests/test_worktree.py` does, and stub `gh`.
- Mutation-test the narrowed trigger in **both** directions. A trigger that stops firing on everything would also pass AC-1, which is why AC-2 exists; record both KILL counts in the PR.

#### Tests
- [ ] Legacy-emit fixture (`payload: {"pr_number": "7"}` only): checkpoint exits 0, no `record-subject` instruction printed.
- [ ] Verified-receipt fixture with no `## Review Subject` block: checkpoint FAILs, exact remedy line asserted.
- [ ] Invariant test: enumerate every firing receipt shape, assert `_verified_dimensions()` returns non-empty for each with its own subject.
- [ ] End-to-end wedge regression: legacy receipt then checkpoint then `record-subject`, asserting the pair no longer produces (FAIL instructing `record-subject`, exit 2 `reason=verification-missing`).
- [ ] Post-`wt_cleanup.sh` fixture: the chosen outcome's exact rendered line pinned.
- [ ] Disarm direction: restore the broad trigger so the invariant test fails (KILLED); narrow the trigger to fire on nothing so AC-2's test fails (KILLED). Both counts recorded.

#### Rollback
`git revert`. The revert direction restores a **wedged blocking gate**, not an unsafe one, so a revert is survivable — but it re-creates the state in which a review phase can have no legal next action, and the operator's only escape is the hand-edit review step 5 forbids. Prefer re-landing with a narrower trigger over reverting. If the fix touched both `scripts/verify_checkpoint.py` and `scripts/review_context.py`, revert them **together**: a narrowed satisfier with a broad trigger is the defect, and a narrowed trigger with the old satisfier silently stops requiring counter-evidence on receipts that CAN produce it — which is the fail-open direction ISSUE-096 exists to close.

---

### ISSUE-108: Guard step 3.1's `$WT/` emit anchor, and stop promising a remedy 10 of 25 refusals do not carry

> **Two measured defects on the same surface** (`skills/review/SKILL.md` and its `.tmpl`), both found during the ISSUE-096 review 3, 2026-11-03. Filed together because they are one surface and one half-day, and separately from ISSUE-107 because neither is a wedge.
>
> **(a) The `$WT/` anchor is prose-only and unguarded.** The degradation `emit` must run from `$WT/` because `cmd_emit` anchors its append on `Path.cwd()` while `delegate` anchors on the resolved worktree. Run from `$WT/`, the event lands in the same run file as the receipts. Run from the main checkout, **the same command exits 0** and lands the event in the *main* checkout's run file — split from the receipts and invisible to the gate that reads them. The skill carries `STEP_31_REQUIREMENTS`, a mutation-tested occurrence whitelist over step 3.1's obligations — including the `KIT_RUN_ID=` literal, pinned precisely because an unset run id is a silent no-op at exit 0 — but it carries **no entry for the `$WT/` anchor**, which is the same class of silent-no-op-at-exit-0 hazard. `emit` is the only CWD-sensitive command in a step whose three siblings resolve the worktree themselves. **Prose is not an adequate carrier for a step in the issue whose whole premise is that instructions get skipped.**
>
> **The constraint that produced (a), stated so it is not re-litigated:** re-anchoring `cmd_emit` was deliberately declined inside ISSUE-096 because ISSUE-066's tests pin its `Path.cwd()` contract. So the fix must be **scoped to the new caller class** — a dedicated flag, or a worktree-resolving wrapper — and must **not** change `cmd_emit`'s default. That is review lesson 8 again, this time applied in the relaxing direction.
>
> **(b) The stderr-remedy claim is false for 10 of 25 reason tokens.** Step 3.1(a) was trimmed to claim that a refusal's stderr "names `reason=` *and its remedy*". Measured: **true** for `worktree-path-missing` (it does name `git worktree prune`), **false** for `git-unavailable`, `collection-error` (two sites), `gh-failed`, `gh-bad-output`, `not-a-git-repo`, `merge-base-unresolvable`, `git-diff-failed`, `verification-unreadable`, `review-notes-not-a-file` and `review-notes-outside-project` — ten of the twenty-five tokens in the reason vocabulary. A refusal that names a remedy the operator cannot find is the same dead end ISSUE-107 documents, arriving by a slower route.
>
> **Explicitly out, and this is a decision not an omission:** do **not** propose a documentation-lint test that checks prose against code. This repo decided against that class because it manufactures triage work and fails on changes that are not defects. Either the message carries its remedy, or the prose stops promising one.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; observed during the ISSUE-096 review 3, 2026-11-03, both defects measured. Native-memory review lessons: "tightening a shared contract for a new caller class must be scoped to that class, with legacy failure modes pinned"; "env-var knobs and timing constants must be documented and named in the failure message they remediate"; "an absence guard must be mutation-tested against the strings actually removed — an occurrence whitelist, never a phrasing blacklist"; "documents and records are not a lint surface — a test that checks derived prose against code is an issue generator")
- Priority: P2
- Estimate: 0.5d
- Status: backlog
- Owner:
- GH-Issue:
- Branch:
- PR:
- Depends-On: ISSUE-096

#### Goal
The degradation receipt lands in the same run file as the delegation receipts no matter where the command is run from, and no refusal's stderr is described as carrying a remedy it does not carry.

#### Scope (In/Out)
- In:
  - A **new caller-class seam** for the step-3.1 degradation emit — a flag or a worktree-resolving wrapper — so the event's destination does not depend on CWD, with `cmd_emit`'s default behaviour unchanged.
  - A mutation-tested occurrence-whitelist entry in `STEP_31_REQUIREMENTS` for whatever string carries the new anchor obligation, so dropping it reddens the guard.
  - Per-token resolution of the ten false-remedy refusals: each either gains an executable remedy in its own message, or stops being covered by step 3.1(a)'s claim.
  - Exact-string tests on any refusal message that gains a remedy — the check lives on the message, at its source.
  - Regenerating `skills/review/SKILL.md` from `skills/review/SKILL.md.tmpl`.
- Out:
  - Changing `cmd_emit`'s `Path.cwd()` default, the `_emit_event` single-seam rule, or the three-value degraded-reason vocabulary.
  - Adding a 26th reason token.
  - **Any documentation lint** — no test added by this PR may read the skill prose and compare it against code. That class is declined, not deferred.
  - ISSUE-107's trigger/satisfier mismatch and ISSUE-109's nested fence.
  - ISSUE-075's migration of `_emit_event` onto `kit_telemetry.emit_event`.

#### Acceptance Criteria (DoD)
- [ ] **The degradation event lands with the receipts regardless of CWD.** Given the step-3.1 degradation emit driven with CWD at the MAIN checkout while the branch worktree is at `.worktrees/<slug>`, when the command step 3.1 names is run, then the `review_degraded_path_used` event appears in the worktree's `.claude/runs/<run-id>.jsonl` alongside the delegation receipts and does not appear in the main checkout's run file, with both files read and asserted.
- [ ] **`cmd_emit`'s legacy contract is pinned, not changed.** Given `cmd_emit` invoked without the new flag or wrapper this PR adds, when it runs, then it still anchors its append on `Path.cwd()`, and the full pre-existing `tests/test_review_context.py` passes unmodified — the new behaviour is scoped to the new caller class and ISSUE-066's pinned failure mode is preserved.
- [ ] **The anchor obligation is mechanically carried, not prose-only.** Given the string this PR adds to step 3.1 of `skills/review/SKILL.md.tmpl` deleted from that file, when the step-3.1 occurrence whitelist runs, then it fails naming the dropped obligation, and given the unmutated text, then it passes — mutation-tested in both directions against the string actually added, never a phrasing blacklist.
- [ ] **Every named refusal either carries a remedy or is no longer promised one.** Given each of the ten reason tokens this issue names (`git-unavailable`, `collection-error` at both sites, `gh-failed`, `gh-bad-output`, `not-a-git-repo`, `merge-base-unresolvable`, `git-diff-failed`, `verification-unreadable`, `review-notes-not-a-file`, `review-notes-outside-project`), when its refusal is rendered, then either the stderr names an executable remedy or step 3.1 no longer claims that a refusal names one, and the PR body lists each token against the arm it took.
- [ ] **The check lives on the message, never on the prose.** Given any refusal message this PR gives a remedy, when its unit test runs, then that test asserts the exact rendered stderr string including the remedy, and no test added by this PR reads `skills/review/SKILL.md` in order to compare it against code — the absence of a documentation lint is verifiable by inspecting the diff and is stated in the PR body.

#### Implementation Notes
- `skills/review/SKILL.md` is **generated**. Edit `skills/review/SKILL.md.tmpl` and regenerate with `python3 scripts/gen_skills.py`, or `tests/test_gen_skills.py` will fail on drift. Both files are checked by `STEP_31_REQUIREMENTS` via its `_skill_texts()` helper, and the mutation half runs against the `.tmpl`.
- `STEP_31_REQUIREMENTS` lives in ISSUE-096's subject-binding test module and is a `(regex, why)` tuple, mutation-tested by deleting each pattern from the REAL text. Add one entry; keep it an occurrence whitelist so a rewording that preserves the obligation still passes. Locate it by name — line numbers move.
- The step-3.1 extraction helper slices from the `3.1)` marker to the `3.2)` marker, so any new obligation must live **inside** that span to be pinned at all. A line added after step 3.2 is invisible to the guard, which would reproduce exactly the gap this issue closes.
- The reason vocabulary is a single tuple of 25 tokens in `scripts/review_context.py`, constructed through `_refuse(reason, detail, exit_code=2)`. `collection-error` is raised at two distinct sites; both need the same resolution or the PR must say why they differ.
- If the remedy arm is chosen for a token whose remedy is an env knob or a timing bound, name the knob **in the failure message itself** — that is the standing rule from the `KIT_CHECKPOINT_TEST_TIMEOUT` / `KIT_WORKTREE_FETCH_TIMEOUT` family, not a new convention.
- Keep (a) and (b) as two commits. They share a surface and a reviewer, not a mechanism, and separating them keeps the prose change auditable against the behaviour change.
- Sizing guard: if the remedy arm turns out to need new resolution logic for several tokens, take the "remove the claim" arm for those and record them — growing this into a refusal-message programme is how a 0.5d cleanup becomes undispatchable.

#### Tests
- [ ] CWD-at-main fixture: the degradation event is in the worktree's run file and absent from the main checkout's; both files asserted.
- [ ] CWD-at-worktree fixture: unchanged behaviour, event lands with the receipts.
- [ ] `cmd_emit` without the new seam: still anchors on `Path.cwd()`; pre-existing `tests/test_review_context.py` passes unmodified.
- [ ] New `STEP_31_REQUIREMENTS` entry, arm direction: present in both `SKILL.md` and `SKILL.md.tmpl`.
- [ ] New `STEP_31_REQUIREMENTS` entry, disarm direction: deleted from the real `.tmpl` text so the guard fails (KILLED, count recorded).
- [ ] Exact-stderr test for each refusal message that gained a remedy.
- [ ] Diff-level assertion in the PR body that no test added reads the skill prose to check it against code.

#### Rollback
`git revert`, per commit. Reverting (b) restores a false claim in prose and nothing else. Reverting (a) restores a CWD-sensitive emit that exits 0 while writing the degradation record to the wrong file — silent, so prefer re-landing over reverting. If the revert touches `skills/review/SKILL.md.tmpl`, regenerate with `scripts/gen_skills.py` in the same commit, and if the new `STEP_31_REQUIREMENTS` entry is removed, remove the string it pins in the same change — a whitelist entry for a string the skill no longer contains reddens the suite on main.

---

### ISSUE-109: Make the fence detector survive a nested fence — fix it in `sprint_queue`'s shared helper, not in the copy

> **A 4-backtick fence wrapping a 3-backtick fence re-opens the parser.** The shared `_FENCE_RE` matches a leading run of three-or-more backticks or tildes and drives a plain boolean toggle: the opening 4-backtick line sets `in_fence = True`, the **inner** 3-backtick line flips it back to `False`, and the nested block's body is then read as live, unfenced content. So the fence-awareness that protects `## Review Subject` heading detection in review notes can be defeated by **legitimate nested-fence content** — and review notes about this very machinery are exactly where nested fences appear.
>
> **Deliberately not fixed inside ISSUE-096.** The correct fix is in `sprint_queue`'s shared fence helper (`_FENCE_RE` / `_unfenced`), which both consumers inherit — a shared-contract change with **no AC in ISSUE-096**. `scripts/review_context.py` currently pins its hand-rolled fence predicate **byte-equal** to `sprint_queue._FENCE_RE` and says so in its own comment, so the two must stay in lockstep through whatever change lands here.
>
> **Review lesson 4 is the AC-shaping rule, not a footnote:** a hand-rolled parser must match the oracle's edge cases **and** its intended boundary, and the guard must be mutation-tested in **both** directions. Widening the detector until it swallows the legitimate single-fence case would satisfy the nested-fence test and break the thing the oracle already got right.
>
> **This issue exists because the finding had no durable carrier.** It lived only in `docs/sprint_state.md`, which — although tracked — is archived and reset at each sprint boundary (see the `docs/sprint_state.archive-*` files). Review lesson 15: a deferred finding is only real if it has a durable carrier. This block is that carrier.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; observed during the ISSUE-096 review 3, 2026-11-03, deferred inside ISSUE-096 because the fix is in a shared helper no ISSUE-096 AC covers. Native-memory review lessons: "a hand-rolled parser that mirrors an oracle must match the oracle's edge cases — fence guard, duplicate-key collect-all — and its guard must be mutation-tested in both directions"; "a deferred finding is only real if it has a durable carrier"; "in a file a detector reads, never quote the detector's own trigger verbatim")
- Priority: P2
- Estimate: 0.5d
- Status: backlog
- Owner:
- GH-Issue:
- Branch:
- PR:
- Depends-On: ISSUE-096

#### Goal
A fenced block stays fenced through a nested fence for both consumers of the kit's fence predicate, and the fix lives in the shared helper rather than being re-typed into the copy that mirrors it.

#### Scope (In/Out)
- In:
  - Correct nested-fence handling in `scripts/sprint_queue.py`'s shared helper (`_FENCE_RE` plus `_unfenced`): a block opened with N delimiters of one character closes only on a line of at least N of the **same** character, so an inner shorter fence does not toggle it.
  - Propagating that to `scripts/review_context.py`'s `_subject_blocks`, either by importing the shared predicate or by keeping the existing byte-equal pin true — with the PR body stating which and why.
  - A nested-fence fixture on **both** consumers: `## Review Subject` heading detection in review notes, and `## Issue Progress` roster-row detection in `sprint_queue`.
  - Both-directions mutation tests, including the boundary direction: the ordinary single 3-backtick fence must still be treated as illustration.
- Out:
  - Full CommonMark compliance (info strings, indented fences, lazy continuation, tildes interacting with backticks beyond same-character matching). Match the oracle's **intended boundary**, not the whole spec.
  - Any change to what the two consumers do with an unfenced heading or row — only the fence classification changes.
  - ISSUE-107's trigger/satisfier mismatch and ISSUE-108's `$WT/` anchor and refusal remedies.
  - `parse_roster_watermark`'s whole-file duplicate-count window (**ISSUE-090**) and the fence-blind `## Meta` locator (**ISSUE-080**) — adjacent, separately carried, and not to be absorbed here.

#### Acceptance Criteria (DoD)
- [ ] **A nested fence no longer re-opens the parser.** Given a review-notes fixture in which a 4-backtick fence wraps a 3-backtick fence whose body contains a `## Review Subject` heading line, when `review_context._subject_blocks` runs, then it returns 0 blocks; today the same fixture returns 1, and both numbers are recorded in the PR body.
- [ ] **Both consumers inherit the fix from one place.** Given a tracked doc in which a `## Issue Progress` example table is nested inside a 4-backtick fence, when `sprint_queue`'s Issue Progress scan runs, then no example row is returned as roster state, and the PR body states whether `review_context` now imports the shared predicate or still carries a byte-equal copy held in lockstep by test.
- [ ] **The two predicates cannot drift.** Given the shared fence helper changed, when the existing lockstep pin between `review_context`'s fence predicate and `sprint_queue._FENCE_RE` runs, then it passes or has been replaced by a single imported definition, and in neither arm can the two diverge without a test failing.
- [ ] **The guard is mutation-tested in both directions, and the intended boundary still holds.** Given the nested-fence handling reverted to the plain boolean toggle, when the suite runs, then at least one test fails (KILLED, count recorded); and given an ordinary single 3-backtick fence containing a `## Review Subject` heading line, when the detector runs, then that heading is still treated as illustration and 0 blocks are returned, so the widening did not un-fence the case the oracle already handled.
- [ ] **No regression on either consumer.** Given this change, when the full pre-existing `tests/test_sprint_queue.py`, `tests/test_sprint_queue_watermark.py`, `tests/test_review_context.py` and ISSUE-096's subject-binding test module run, then all pass, and every test this PR modifies is named in the PR body with the acceptance criterion it belongs to.

#### Implementation Notes
- The shared helper is `scripts/sprint_queue.py`'s `_FENCE_RE` and `_unfenced()`, which returns a list parallel to `lines` with `None` at fenced positions. Its ISSUE-076 comment explains why it exists: a fenced `## Issue Progress` example in `agents/team-lead.md` was being dispatched as real work. The nested case is the same harm one level deeper.
- The mirror is `scripts/review_context.py`'s own fence pattern plus the toggle inside `_subject_blocks`, with a module comment stating the byte-equality and the test that pins it. If you import instead of copying, delete the comment in the same change — a comment asserting a byte-equality that no longer exists is the ISSUE-098 shape.
- Minimum correct semantics for the boundary this repo needs: record the opening run's **character** and **length**; close only on a line whose leading run is the same character and at least as long. That is a few lines, not a parser. Resist growing it — an unrequested full-CommonMark lift here is the ISSUE-079 failure.
- `_subject_blocks` is reached from `verify_checkpoint._review_subject_bound` via the `review_context` import, so a change here moves a **blocking** gate's behaviour. Run the review checkpoint's own tests, not just the parser's.
- The fixtures are self-referential by construction: a note documenting this fix will itself contain nested fences. Keep the fixture content in the test module rather than in a tracked doc the detector also reads, per the standing lesson about never quoting a detector's own trigger verbatim in a file it reads.
- Record both the before (1 block) and after (0 blocks) counts in the PR body rather than asserting improvement in prose — the before number is the evidence the premise was real.

#### Tests
- [ ] Review notes, 4-backtick fence wrapping a 3-backtick fence containing a `## Review Subject` heading line: 0 blocks.
- [ ] `sprint_queue`, `## Issue Progress` example table nested inside a 4-backtick fence: 0 roster rows returned.
- [ ] Tilde variant: a 4-tilde fence wrapping a 3-tilde fence, and a mixed backtick/tilde pair, asserting the same-character rule.
- [ ] Boundary direction: a single 3-backtick fence containing a `## Review Subject` heading line is still blanked (0 blocks); a genuine unfenced heading is still detected (1 block).
- [ ] Lockstep pin between the two fence predicates passes, or the single-import arm is asserted.
- [ ] Disarm direction: restore the plain toggle so at least one nested-fence test fails (KILLED, count recorded); widen the detector so nothing is treated as fenced and the boundary tests fail (KILLED, count recorded).

#### Rollback
`git revert`. The change is a narrowing of what counts as "fence closed", so reverting restores today's behaviour rather than breaking a consumer — but it restores a defeatable fence guard on a surface that feeds a **blocking** gate, so prefer tuning over reverting. If the fix landed as an import in `scripts/review_context.py`, revert both files **together**: a reverted `sprint_queue` helper with a surviving import leaves the review-notes detector silently back on the plain toggle while its module comment and its lockstep test both claim otherwise, which is worse than the defect.

---

---

### ISSUE-110: Define whether `decide`'s `delegated` verdict means independent delegation or self-invocation — two reviewers diverged on the same repo in the same hour

> Recorded by the orchestrator 2026-11-07 because it has no durable carrier and will not be reproducible later (review lesson 15). The ISSUE-103 and ISSUE-102 reviews ran concurrently, same repo, same hour, and **diverged on what `review_context.decide`'s `delegated` verdict actually asserts**. ISSUE-102's reviewer **refused a `Skill` that loads into its own context**, on the grounds that invoking the review skill inside the reviewing context is **self-attestation, not delegation**. ISSUE-103's reviewer treated the same capability as delegation. Both were acting in good faith on the same code.
>
> This is an epistemics defect, not a coding one, and it is the reason it matters: the kit's entire primary-path story (SPEC-019, ISSUE-072, ISSUE-096) rests on `delegated` meaning *an independent pass saw the subject*. If `delegated` can also be returned when the reviewing context invokes the skill on itself, then a `delegated` tag is **not evidence of independence** — which is review lesson 6's distinction (an attestation is not a verification) applied to the delegation verdict itself rather than to a digest.
>
> It was visible only because two reviews disagreed. A single review would have picked one reading and reported it as fact, and nothing in the artifact would have recorded the ambiguity. That makes it a transient observation with a short shelf life, which is exactly the class review lesson 15 says must get an id rather than a mention.
>
> Scope note: this **sharpens** ISSUE-106's open question (whether the main-session delegated review auto-collects correctly) rather than duplicating it. ISSUE-106 asks whether the subject is collected; this asks whether `delegated` means what the architecture claims it means.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: none
- PRD-Ref: none (kit self-development; 2026-11-07 concurrent-review divergence; review lessons "a deferred finding is only real if it has a durable carrier", "an attestation that can satisfy a gate is forgeable — shape validation is not provenance", and "before concluding a runtime capability is absent, check whether your own configuration caused the absence")
- Priority: P1
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
`decide`'s three-value reason vocabulary distinguishes an independent delegated pass from a self-invoked one, and every artifact that consumes a `delegated` verdict either gets that distinction or is documented as unable to rely on independence.

#### Scope (In/Out)
- In:
  - **A SPEC deciding what `delegated` asserts.** Two readings are live and both are defensible on today's code; pick one and say what the other costs. If independence cannot be established from inside the reviewing context, the honest outcome is that `delegated` asserts *reachability* and not independence — and then every consumer claiming independence must be corrected, including SPEC-019's framing.
  - Determine empirically whether a `Skill` invocation from the reviewing context is distinguishable from an independent pass **at the consumer**, not by reasoning about intent. If it is not distinguishable, say so; an undetectable distinction cannot be a contract.
  - Correct or confirm the consumers: `scripts/review_context.py`'s reason vocabulary, the review skill's step 3.1 text, and the ISSUE-096 subject-binding record which treats a delegated verdict as meaningful.
- Out:
  - ISSUE-106's collection question (whether the subject is auto-collected correctly) — adjacent, separately carried.
  - Re-opening SPEC-088's DECLINE or the ISSUE-081 line of work.
  - Any change to `has_skill.py`'s probe exit-code semantics (ISSUE-082 owns the grant-materialisation question, and it is `Manual: true`).

#### Acceptance Criteria (DoD)
- [ ] Given the two readings, when the SPEC's Decision is read, then exactly one is adopted and the adopted one states what a `delegated` verdict does and does not license a downstream consumer to conclude.
- [ ] Given a review running in a context that can invoke the review skill on itself, when `decide` runs, then its verdict is either distinguishable from an independent pass at the consumer, or the SPEC records that it is not and names every consumer corrected as a result.
- [ ] Given the consumers enumerated in Scope In, when each is read after the change, then none claims independence that the adopted reading does not support.
- [ ] Given the divergence that produced this issue, when the SPEC is read, then both reviewers' positions are recorded with the reasoning each gave — the disagreement is the evidence, and losing it would make the decision unfalsifiable later.

#### Implementation Notes
- Provenance: the concurrent ISSUE-102 and ISSUE-103 reviews of 2026-11-07, recorded in `docs/sprint_state.md`. ISSUE-102's reviewer's refusal is the sharper of the two positions and should be treated as the one to disprove rather than the one to accommodate.
- Note the confound before measuring: reviews in this session have been returning `context-unreachable` plausibly because live agents are served from the installed plugin cache at 0.5.0 while this repo is at 0.7.0 (ISSUE-082). A measurement taken under that skew may not describe the post-update runtime, so record which plugin version the measurement ran against.
- This is a decision issue. Do not build a mechanism to detect self-invocation unless the SPEC's Decision names one — ISSUE-079 exists because unrequested surface shipped and both of that review's engine defects lived in it.

#### Tests
- [ ] Whatever the Decision adopts, its consumer-visible claim is pinned by a test, in both directions where the distinction is detectable.
- [ ] If the Decision is that the distinction is undetectable, a test pins the corrected consumer text so the stronger claim cannot creep back.

#### Rollback
`git revert` — a SPEC plus consumer-text corrections, with no engine surface unless the Decision adds one. Reverting restores today's ambiguity, which is the state this issue was filed against.

---

### ISSUE-111: Give the `INCOMPLETE` signal a structured field so no consumer greps a control signal out of human-readable prose

> SPEC-102 Open Question 1, filed by the orchestrator on ISSUE-102's ship because the SPEC deliberately allocated no carrier ids and the team-lead that owed them died to a spend limit. SPEC-102's D1 **neutralised** the forging of the `INCOMPLETE` marker (`_redact_marker`, pinned by mutants M1–M6) but did not retire the mechanism that makes forging possible at all: `skills/implement/SKILL.md:92` **greps a control signal out of a human-readable prose field**, and `spec_lookup` already computes `incomplete` internally, so the signal exists as data and is then thrown away and re-derived from text.
>
> The measurement that makes this a P1 rather than a tidy-up: mutant **`S1` SURVIVES on the shipped tree** — drift the constant in `scripts/spec_gate.py` while the skill keeps the old phrase, and the full suite stays green (re-measured against an unmutated control copy, 0 new failures). So the cross-file marker contract is **unpinned in both directions**: the producer can rename its signal and the consumer will silently stop seeing it.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; SPEC-102 Open Question 1; review lessons "a deferred finding is only real if it has a durable carrier" and "an attestation that can satisfy a gate is forgeable — shape validation is not provenance")
- Priority: P1
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-102

#### Goal
Step 0c reads the incomplete state from an explicit result key rather than grepping prose, and the producer/consumer contract is pinned so a constant drift cannot silently sever it.

#### Scope (In/Out)
- In: surface `spec_lookup`'s already-computed `incomplete` as an explicit result key; retire the grep at `skills/implement/SKILL.md:92` via its `.tmpl`; regenerate with `scripts/gen_skills.py`; pin the contract so mutant `S1` dies.
- Out: re-opening SPEC-102's D1 or D2 declarations; removing `_redact_marker` (defence in depth stays until the grep is gone, and arguably after); ISSUE-104's gate-side content validation.

#### Acceptance Criteria (DoD)
- [ ] Given a `Spec-Required` issue whose SPEC is incomplete, when step 0c runs, then it reads the state from the structured key and never substring-matches prose — asserted at the consumer, not at the helper.
- [ ] Given the marker constant renamed in `scripts/spec_gate.py` only, when the suite runs, then it FAILS — mutant `S1` dies, measured against an unmutated control copy so copy artifacts are not misread as kills.
- [ ] Given the regenerated `skills/implement/SKILL.md`, when `gen_skills.py --dry-run` runs, then it reports fresh.
- [ ] Given an untrusted `Spec:` value containing the marker text, when the gate runs, then no consumer acts on it — the ISSUE-102 behaviour is preserved, pinned in both directions.

#### Implementation Notes
- Provenance: `docs/specs/SPEC-102.md` Open Question 1 and its published mutation battery (25 mutants, 21 killed, 4 survived with reasons).
- This is the architecturally right fix for the class SPEC-102 only neutralised. Keep the neutralisation: a structured field removes the need to forge, not the possibility of someone re-introducing a prose read.

#### Tests
- [ ] `S1` mutation pair against an unmutated control.
- [ ] Consumer-level assertion that step 0c reads the key; mutation-tested in both directions.

#### Rollback
`git revert` — reverting restores the prose grep plus `_redact_marker`, which is the shipped ISSUE-102 state rather than the pre-102 defect.

---

### ISSUE-112: Pin step 0c's bullet ORDER, not just its presence — the review-lesson-12 ordering property is unheld

> SPEC-102 Open Question 2, same filing occasion as ISSUE-111. Measured as mutant **`N9`**: in both `skills/implement/SKILL.md` and its `.tmpl`, hoisting the "re-run `python3 scripts/spec_gate.py`" bullet **above** the "Pass the issue id: `/spec $ARGUMENTS`." bullet leaves the suite **green** (0 new failures against an unmutated control). In that order the gate is re-run before `/spec` has written anything, returns `auto_spec`, and step 0c's STOP — the instruction ISSUE-102 rewrote specifically to stop firing — **fires on every `Spec-Required` sprint issue**, restoring the defect the PR exists to remove.
>
> `TestImplementStep0cStopInstruction` is an occurrence-whitelist: it pins presence and not position. This is review lesson 12 exactly — a gate call site must stay downstream of every step that mutates the surface it gates, and tests must pin position.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; SPEC-102 Open Question 2; review lesson "a relocated gate call site must stay downstream of every step that mutates the surface it gates — pin position, not just presence")
- Priority: P2
- Estimate: 0.5d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-102

#### Goal
Reordering step 0c's bullets so the gate re-runs before `/spec` writes fails the suite, in both the generated skill and its template.

#### Scope (In/Out)
- In: one ordering assertion per file — `text.index("Pass the issue id: \`/spec $ARGUMENTS\`.") < text.index("re-run \`python3 scripts/spec_gate.py")` — at a stated cost of +2 executed cases; keep the existing presence whitelist rather than replacing it.
- Out: rewriting step 0c's content; any change to `spec_gate.py`; the structured-field work (ISSUE-111).

#### Acceptance Criteria (DoD)
- [ ] Given the bullets in the shipped order, when the suite runs, then it passes.
- [ ] Given the `N9` mutation applied to `skills/implement/SKILL.md`, when the suite runs, then it FAILS naming the file; same for the `.tmpl`.
- [ ] Given both assertions, when `gen_skills.py --dry-run` runs, then it reports fresh — the template and the generated file are pinned consistently.

#### Implementation Notes
- Provenance: `docs/specs/SPEC-102.md` Open Question 2, mutant `N9`, measured against an unmutated control copy.
- Deliberately narrow. An index comparison on two pinned literals is the whole fix; anything larger is unrequested surface (ISSUE-079's species).

#### Tests
- [ ] `N9` mutation pair per file, both directions.

#### Rollback
`git revert` — test-only, no production surface.

---

### ISSUE-113: Convert the triaged mutation survivors into unexercised-guard pins — `R2 R4 R5 R9 A1 N8 N10`

> SPEC-102 Open Question 4, same filing occasion. Seven mutants from preceding cycles' batteries were triaged as "unexercised guard" and left alive. **The lesson is the point, not the backlog item:** that triage category quietly assumed the guard's absence was harmless, and `R2` and `R4` turned out to be **fatal** on input the widened enumeration newly reached — they are sites B and D of SPEC-102's Finding 5. A surviving mutant on a guard is evidence about the **tests**, not about the guard.
>
> Recorded with the method correction that produced it: an earlier 8-mutant matrix claimed zero survivors where review 2's 25-mutant battery found two. Counting mutants is not measuring coverage; publishing the set is.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; SPEC-102 Open Question 4; review lesson "hand-rolled parsers must match the oracle's edge cases AND its intended boundary — mutation-test guards in BOTH directions")
- Priority: P2
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-102

#### Goal
Each of the seven named survivors is either killed by a new pin or recorded as an equivalent mutant with the equivalence shown — no survivor remains in the "unexercised guard, probably harmless" category, because that category is what hid two fatal ones.

#### Scope (In/Out)
- In: `R2 R4 R5 R9 A1 N8 N10`; for each, either a test that kills it or a written equivalence argument naming why no behaviour can change; re-measure every verdict against an unmutated control copy so copy artifacts are not misread as kills.
- Out: new mutants beyond the seven; re-opening SPEC-102's declarations; the two survivors SPEC-102 deliberately left alive with stated reasons (`M3b` equivalent, `N5` a phrasing pin this repo deflates) — those are decided, not pending.

#### Acceptance Criteria (DoD)
- [ ] Given each of the seven, when its disposition is read, then it is either killed by a named test or carries an equivalence argument — and no disposition is "unexercised guard".
- [ ] Given every claimed kill, when it is re-measured against an unmutated control, then the control shows 0 new failures, so the kill is attributable to the mutation and not to the copy.
- [ ] Given `R2` and `R4` specifically, when their pins run, then they fail on the mutation and pass without it — the two that proved fatal are pinned in both directions.

#### Implementation Notes
- Provenance: `docs/specs/SPEC-102.md` Open Question 4 and its published battery.
- Run probes on scratchpad copies, never by editing a shared worktree — a reviewer's in-worktree probe produced 12 phantom failures earlier in this line of work.

#### Tests
- [ ] One mutation pair per killed survivor, each with its control measurement recorded.

#### Rollback
`git revert` — test-only additions.

---

### ISSUE-114: Enumerate and close the RED gate's four scope-ENFORCEMENT routes — the gate requests a scope and cannot enforce one

> SPEC-103 Open Question 1, filed by the orchestrator on ISSUE-103's ship because the SPEC deliberately allocated no carrier ids and the team-lead that owed them died to a spend limit. SPEC-103 declines **attribution**; this is the adjacent and different property — **scope enforcement**. The gate passes the branch's changed test files as arguments and has no way to make the executed set equal the requested set. Four routes were measured:
>
> (a) `addopts` injecting an extra test path, so an unrelated file fails *inside* the scoped run. (b) `addopts` carrying a coverage threshold, so the exit code is not about any test at all. (c) **A dash-leading filename argv injection** — a directory named `-p no:cacheprovider` is consumed by pytest as a flag and the whole suite runs, exiting 1; the fix is a `--` separator before the splat on both argvs, measured correct and deliberately not taken in the declaration pass. (d) The shallow-clone two-dot diff (ISSUE-103's H2), wanting either a single-legged `_delta_base_unresolvable` for this caller or a three-dot diff.
>
> Route (d) carries a trap the carrier must respect: in the measured `fetch-depth: 1` construction **either fix turns a current PASS into a REFUSE**, so it needs its own disarm-direction measurement before it ships. An over-refusal cannot be declared away — that is the rule that governed SPEC-103's own four removals.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-114.md
- PRD-Ref: none (kit self-development; SPEC-103 Open Question 1; review lessons "relaxing or tightening a shared contract for a new caller class must be scoped to that class, with legacy failure modes pinned" and "a newly added defence must be tested in the DISARM direction and through its real consumer")
- Priority: P1
- Estimate: 1.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-114-red-gate-scope-enforcement
- GH-Issue: 155
- PR: https://github.com/pillip/claude-dev-kit/pull/156
- Depends-On: ISSUE-103

#### Goal
Either the executed set provably equals the requested set, or scope enforcement is declined in writing the way attribution was — with the four routes enumerated so no future pass rediscovers them one at a time.

#### Scope (In/Out)
- In: the four measured routes (a)–(d); for each, a fix or an explicit declination with its reason; route (c)'s `--` separator on both argvs; route (d)'s disarm-direction measurement before any change ships.
- Out: re-opening SPEC-103's attribution declination; ISSUE-117's synthesised-exit-code question; ISSUE-115's and ISSUE-116's mutants.

#### Acceptance Criteria (DoD)
- [ ] Given each of routes (a)–(d), when the decision is read, then it is either closed with a test or declined with a stated reason — and no route is left unaddressed.
- [ ] Given a directory named `-p no:cacheprovider` among the changed test paths, when the gate runs, then pytest does not consume it as a flag — asserted at the real consumer, both argvs.
- [ ] Given the `fetch-depth: 1` construction, when route (d)'s fix is applied, then its disarm direction is measured and the PASS-to-REFUSE transition is stated rather than discovered later.
- [ ] Given whatever is declined, when the gate's output text is read, then it does not claim the scope was enforced.

#### Implementation Notes
- Provenance: `docs/specs/SPEC-103.md` Open Question 1, all four routes measured during the declaration pass.
- The governing asymmetry, inherited from SPEC-102 and SPEC-103: a declaration can license a false pass inside a stated boundary and can never license blocking legitimate work. Route (d) is exactly where that bites.

#### Tests
- [ ] One real-consumer assertion per closed route; one disarm-direction measurement for route (d).

#### Rollback
`git revert` — reverting restores a gate that requests a scope it cannot enforce, which is the shipped ISSUE-103 state.

---

### ISSUE-115: Pin npm's legacy non-zero-is-RED contract behaviourally at exits 4 and 5 — mutant `M20` survives

> SPEC-103 Open Question 2. Changing npm's `no_run_codes` from `()` to `(4, 5)` **survives the suite** — one of only 2 survivors in the declaration pass's own 25-mutant battery. That mutation is an **over-refusal**: it would break npm's legacy "non-zero is RED" contract, which review lesson 8 requires to be pinned whenever a new caller class tightens a shared one.
>
> The SPEC is explicit about how the carrier must fix it, and the instruction is worth preserving: **behavioural assertions** — npm at exit 4 and at exit 5 still returns True with the attribution-unavailable line — and **the existing comment-text guard must not be kept alongside them**, because record-accuracy tests are issue generators. It was deliberately not pinned during the declaration pass, since pinning it there would have made this carrier a false record.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; SPEC-103 Open Question 2; review lesson 8, and the record-only principle that document-accuracy tests manufacture issues)
- Priority: P2
- Estimate: 0.5d
- Status: done
- Owner:
- Branch:
- GH-Issue:
- PR: https://github.com/pillip/claude-dev-kit/pull/154
- Depends-On: ISSUE-103

#### Goal
Mutant `M20` dies against a behavioural assertion, and no comment-text guard is added or retained to achieve it.

#### Scope (In/Out)
- In: behavioural assertions that npm at exit 4 and at exit 5 returns True with the attribution-unavailable line; removal of the existing comment-text guard if it would otherwise sit alongside them.
- Out: changing npm's `no_run_codes`; ISSUE-117's synthesised-vs-chosen exit-code distinction, which may later change what the right answer is here — note the interaction in the PR body.

#### Acceptance Criteria (DoD)
- [ ] Given `no_run_codes` mutated to `(4, 5)`, when the suite runs, then it FAILS — measured against an unmutated control so copy artifacts are not misread as kills.
- [ ] Given the shipped code, when the suite runs, then npm at exits 4 and 5 is asserted to return True with the attribution-unavailable line, by behaviour and not by comment text.
- [ ] Given the change, when the diff is read, then no record-accuracy assertion on comment prose was added.

#### Tests
- [ ] `M20` mutation pair with its control measurement.

#### Rollback
`git revert` — test-only.

---

### ISSUE-116: Resolve mutant `M14` — make the attribution-scope widening behavioural or record it as equivalent and close it

> SPEC-103 Open Question 3. Widening the attribution call from `scoped` to `all_test_files` is unpinned, and review 2 recorded honestly that it **could not turn the narrowing into a behavioural difference**: the two sets differ only by non-`.py` paths, and pytest does not blame those unless a custom collector is installed. Re-verified as surviving during the declaration pass.
>
> This issue exists to stop a survivor sitting in the ambiguous middle. Either name the construction that makes it behavioural — a project installing a collector for a non-`.py` extension — or **record it as an equivalent mutant and close it.** ISSUE-113 exists because the "unexercised guard, probably harmless" category hid two fatal mutants; an unresolved survivor is that category wearing a different name.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; SPEC-103 Open Question 3; sibling of ISSUE-113 — a surviving mutant is evidence about the tests, not about the guard)
- Priority: P2
- Estimate: 0.5d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-103

#### Goal
`M14` has a verdict: killed by a test built on a stated construction, or closed as equivalent with the equivalence shown.

#### Scope (In/Out)
- In: either a fixture installing a collector for a non-`.py` extension and a test that kills `M14`, or a written equivalence argument naming why no behaviour can differ; the verdict recorded where a future battery will read it.
- Out: other survivors (ISSUE-113, ISSUE-115); changing the attribution scope itself.

#### Acceptance Criteria (DoD)
- [ ] Given `M14`, when its disposition is read, then it is either killed by a named test or carries an equivalence argument — and the disposition is not "unpinned".
- [ ] Given a claimed kill, when re-measured against an unmutated control, then the control shows 0 new failures.

#### Tests
- [ ] `M14` mutation pair with control, or the equivalence argument in place of one.

#### Rollback
`git revert` — test-only, or documentation-only on the equivalence branch.

---

### ISSUE-117: Distinguish the kit's SYNTHESISED 124/127 from a code the child chose — npm forwards exit codes verbatim

> SPEC-103 Open Question 4, and the one that **contradicts the figure SPEC-103 was dispatched with.** The declaration pass measured npm 11.5.2 / node v22.18.0 passing 1, 4, 5, 9, 42, 124 and 127 through **unchanged**. So a mocha/tap-convention runner reporting exactly **127 failures** is refused as "could not be executed", and one reporting **124** is refused as "timed out" with no timeout involved. Both are **over-refusals**, and an over-refusal cannot be declared away.
>
> The correction matters as much as the defect: the earlier measurement that justified the 127 branch said npm collapses script codes to 1. That was true of the construction it tested and false in general, and the declaration pass caught its own inherited figure. A disclosed residual is a claim; so is a disclosed impossibility.
>
> The fix the SPEC names: distinguish `_run`'s **synthesised** 124/127 — which the kit does know about, because it produced them — from a code the **child** chose. The carrier must also note that **three tests pin the current 127 behaviour as measured-good**, so the change needs its own disarm-direction run before it ships.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; SPEC-103 Open Question 4; review lessons "a disclosed residual is a CLAIM — measure it" and "a gate whose subject is COMPUTED must distinguish 'computed and empty' from 'could not compute'")
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-117-synthesised-vs-chosen-exit-codes
- GH-Issue: #152
- PR: #153
- Depends-On: ISSUE-103

#### Goal
A 124 or 127 the kit synthesised is treated as "could not compute", and the same number arriving from a child that chose it is treated as the runner's own verdict — so a failure-count runner is never refused for counting.

#### Scope (In/Out)
- In: the synthesised-versus-chosen distinction at `_run`'s boundary, where the kit already knows which it produced; the measurement table for npm 11.5.2 / node v22.18.0; a disarm-direction run for the three tests that currently pin the 127 behaviour.
- Out: ISSUE-115's `M20` pins, which may need re-deciding after this lands — note the interaction; the attribution declination itself.

#### Acceptance Criteria (DoD)
- [ ] Given a child that exits 127 of its own accord, when the gate runs, then the exit is treated as the runner's verdict and not as "could not be executed" — asserted at the real consumer.
- [ ] Given `_run` synthesising 124 or 127, when the gate runs, then it is still treated as could-not-compute, with its reason named.
- [ ] Given the three tests that pin today's 127 behaviour, when the change lands, then each is updated deliberately with its disarm direction measured — none is deleted to make the suite pass.
- [ ] Given the measurement table, when it is read, then it records the npm and node versions it was taken against, since the inherited figure it corrects was version-specific.

#### Tests
- [ ] Real-consumer assertions for chosen-127 and synthesised-127; same for 124.
- [ ] Disarm-direction measurement for each of the three updated pins.

#### Rollback
`git revert` — reverting restores the over-refusal this issue was filed against, so prefer narrowing the fix over reverting it.

---

### ISSUE-118: Pin the blocking gates' interpreter — `verify_gates` runs bare `python3`, which drifted to an untested 3.14 and turns every ship red

> Measured by the orchestrator on 2026-11-15 while shipping ISSUE-117. The **blocking** post-merge smoke checkpoint FAILED on main with 5 failures; the canonical suite on the same tree passed with 0. The cause is not the merged change.
>
> `scripts/verify_gates.py::run_gate_unit` invokes `["python3", "-m", "pytest", "-q", "--tb=short"]` — **bare `python3`**, resolved from PATH. On this machine that is `/opt/homebrew/bin/python3` at **3.14.7**, while the canonical environment (`uv run --extra dev`) is **3.11.13**. The project declares `requires-python = ">=3.11"` and CI tests **3.11 and 3.12 only**, so the blocking gate is the single place the suite runs on a version nobody tests.
>
> **Measurements, all taken at the real consumer:**
>
> | invocation | result |
> |---|---|
> | `bash scripts/checkpoint.sh --skill ship --phase smoke` | **5 failed**, 2814 passed, 2 skipped |
> | `uv run --extra dev pytest -q` (canonical) | **0 failed**, 2820 passed, 1 skipped |
> | `python3 -m pytest` (the gate's own invocation) | **5 failed** — reproduces the gate exactly |
> | same file only, gate invocation | 5 failed, 77 passed |
> | same file only, canonical | **83 passed** |
> | **control: pre-117 main `76ff78b`, gate invocation** | **5 failed** — the failures predate ISSUE-117 |
>
> pytest is 9.0.3 in both, and the uid is 501 in both, so neither the test runner nor privilege explains it. The five are ISSUE-102's I/O-robustness tests (`TestUnstattableRootIsRefusedNotFatal`, `TestListedRootThatCannotBeStattedIsSkipped`, `TestUnreadableSiblingCheckoutIsSkippedNotFatal`), which exercise permission and `stat` edge cases whose exception behaviour differs on 3.14.
>
> **Why this is P1 rather than a dev-machine annoyance.** The gate is blocking, so this is an **over-refusal**: it blocks legitimate work, and the rule this sprint inherited from SPEC-102 and SPEC-103 is that a declaration can license a false pass inside a stated boundary and can **never** license blocking legitimate work. Worse, the trigger is **outside the repository**: ISSUE-102's and ISSUE-103's smoke checkpoints both PASSED at ship time a week earlier, so a background interpreter upgrade — a `brew upgrade` nobody ran deliberately — is sufficient to turn every subsequent ship red. A gate whose verdict depends on unpinned ambient state is not measuring the repository.
>
> This is the canonical-environment review lesson applied to the gate itself: numbers copied into docs must be generated from the canonical environment, and so must **verdicts**.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; measured on ISSUE-117's ship; review lessons "numbers copied into docs must be generated from the canonical (dev-extras) environment" and "a declaration can never license blocking legitimate work")
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-118-pin-gate-interpreter
- GH-Issue:
- PR: https://github.com/pillip/claude-dev-kit/pull/157
- Depends-On: none

#### Goal
A blocking gate's verdict depends only on the repository and its locked environment, never on which interpreter happens to be first on PATH.

#### Scope (In/Out)
- In:
  - Make `run_gate_unit` (and any sibling gate that shells a runner) use the project's canonical environment rather than bare `python3` — `uv run --locked --extra dev` where available, with an explicit, named fallback when `uv` is absent rather than a silent drop to PATH.
  - Report the interpreter and its version in the gate's own output, so a future divergence is visible in the verdict rather than discovered by bisection.
  - Decide what the gate does when the canonical environment cannot be constructed: refuse with a named reason (`environment-unavailable`) rather than silently testing something else. A gate that cannot establish its subject must say "could not compute", not substitute a different subject.
  - Audit the other gates in `verify_gates.py` for the same bare-runner shape and fix or record each.
- Out:
  - Making ISSUE-102's five tests pass on 3.14 — that is the sibling question and belongs with whoever decides the supported range; this issue is about the gate's environment, not the tests' portability.
  - Widening `requires-python` or the CI matrix.

#### Acceptance Criteria (DoD)
- [ ] Given a machine whose PATH `python3` differs from the locked interpreter, when the blocking smoke gate runs, then it uses the locked one and its verdict matches the canonical suite — asserted by running both and comparing, not by reading the command string.
- [ ] Given the gate's output, when it is read, then it names the interpreter and version it used.
- [ ] Given a tree where the canonical environment cannot be built, when the gate runs, then it refuses with a named reason and does not fall back to an arbitrary PATH interpreter — mutation-tested in both directions.
- [ ] Given the other gates in `verify_gates.py`, when the audit completes, then each bare-runner invocation is either fixed or recorded with its reason, listed in the PR body.

#### Implementation Notes
- Provenance and full measurement table in the quote above; the decisive control is that the same 5 failures reproduce at pre-117 main under the gate's invocation, so this is not attributable to any recent change.
- The failing tests are ISSUE-102's; do not "fix" them here to make the gate green. Fixing the subject to satisfy a mis-aimed instrument is the inverse of the defect.
- `_test_timeout()` already exists as an env-configurable knob on this path; any new knob follows the same rule — documented in the module docstring and a user-facing doc, with its name printed in the failure message it remediates.

#### Tests
- [ ] Interpreter-selection assertion at the real consumer, plus the both-directions refusal pin for the unbuildable-environment case.

#### Rollback
`git revert` — reverting restores a blocking gate that tests whichever interpreter PATH offers, which is the state this issue was filed against.

---

### ISSUE-119: Decide route (e) — the RED gate's npm leg loses its scope to the project's own `test` script

> `docs/specs/SPEC-114.md` route (e), disclosed by ISSUE-114 in the hazard note and left undecided there. **This carrier exists to DECIDE it, not to disclose it again.**
>
> Measured at the real consumer, **npm 9.8.1 / node v18.18.0**. npm appends the forwarded argv to the END of the `scripts.test` **string** before handing the result to a shell, and the gated party owns that string. Driving the gate's exact argv `npm run <s> -- --passWithNoTests -- tests/feature.test.ts`:
>
> - `"test": "node report.js"` → runner received `ARGC=3 ["--passWithNoTests","--","tests/feature.test.ts"]`
> - `"test": "node report.js #"` → `ARGC=0`
> - `"test": "node report.js; true"` → `ARGC=0`
> - `"test": "node report.js && true"` → `ARGC=0`
> - `"test": "node report.js | cat"` → scope never reached the runner
>
> Four ordinary script shapes delete the scope entirely. Because the append is **string-level, not argv-level**, ISSUE-114's `--` separator (route (c)'s fix) is already present in the argv above and does not help. And because the npm branch of `verify_implement_red` sets `no_run_codes = ()` and `attributes_failures = False`, the resulting **unscoped whole-suite** run then certifies RED off any standing failure: `"test": "jest #"` is a one-line gate bypass, and `"test": "jest | tee log"` does it by accident.
>
> Pre-existing and inside SPEC-103's declared "requested, not enforced" boundary, so not a regression — but it is the ISSUE-103 harm landing on the one leg that has no attribution leg to catch it.
>
> The two obvious closures — resolve the runner and invoke it directly, or refuse a `scripts.test` containing a trailing `#` / `;` / `|` / `&&` / `||` — each **ADD a refusal against projects whose test script is an ordinary pipeline.** So each needs its own disarm-direction measurement before it can ship, and **declining is a legitimate outcome if the measurement says so.**

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; SPEC-114 route (e); review lessons "a declaration can license a false pass inside a stated boundary and can never license blocking legitimate work" and "relaxing or tightening a shared contract for a new caller class must be scoped to that class")
- Priority: P1
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-114

#### Goal
Route (e) has a verdict: either the npm leg's executed set provably equals its requested set, or the leg's inability to carry a scope is declined in writing with the bypass stated — and no candidate fix ships without its disarm-direction measurement.

#### Scope (In/Out)
- In: the five measured `scripts.test` shapes; a decision per candidate closure (direct runner invocation; trailing-metacharacter refusal) with its disarm direction measured against an ordinary-pipeline project; the npm leg's `no_run_codes = ()` / `attributes_failures = False` pair, since they are what converts a lost scope into a certified RED; the gate's own npm-leg output text.
- Out: routes (a)–(d), which ISSUE-114 owns; re-opening SPEC-103's attribution declination; ISSUE-116's `M14`; making the npm leg attribute failures, which is a different property than scoping.

#### Acceptance Criteria (DoD)
- [ ] Given each of the five measured `scripts.test` shapes, when the decision is read, then each is recorded as scope-reached or scope-lost and none is left unaddressed.
- [ ] Given a `scripts.test` measured at `ARGC=0` (e.g. `"jest #"`) and a standing unrelated suite failure, when the npm leg returns a green verdict, then either the scope provably reached the runner or the verdict text does not claim the branch's own tests failed.
- [ ] Given a candidate closure, when it is evaluated against a project whose `scripts.test` is an ordinary pipeline, then its disarm direction is measured — and if it turns that project's current PASS into a REFUSE, the closure is DECLINED with that measurement recorded, not shipped.
- [ ] Given whatever is declined, when the gate's npm-leg output is read, then it does not claim the scope was enforced.
- [ ] Given the measurement record, when it is read, then it names the npm and node versions it was taken against, because the preceding npm figure this line of work inherited (ISSUE-117, npm 11.5.2 / node v22.18.0) was version-specific and wrong in general.

#### Implementation Notes
- Site: the npm branch of `verify_implement_red` in `scripts/verify_checkpoint.py` — the `cmd = ["npm", ...]` / `no_run_codes` / `attributes_failures` assignment, and the hazard note above the test-run step, which is where a declination must be recorded so the next pass does not rediscover route (e).
- The append is into a shell command string the gated party authors, so nothing added to the kit's argv can bind it. Treat "can this leg carry a scope at all" as the question, not "which separator".
- If the outcome is a declination, do not add an assertion on the declination's prose — record-accuracy tests manufacture issues (the same instruction ISSUE-115 shipped under).

#### Tests
- [ ] One real-consumer assertion per measured `scripts.test` shape, recording whether the scope reached the runner.
- [ ] One disarm-direction measurement per candidate closure, against an ordinary-pipeline `scripts.test`.

#### Rollback
`git revert` — reverting restores a leg whose scope any `scripts.test` can delete, which is the shipped state; if a closure proves to over-refuse, prefer removing that closure to reverting the whole change.

---

### ISSUE-120: Stop the RED gate from refusing every test path that contains WHITESPACE — such a branch can never certify RED

> Measured at the real consumer on **both `main` @`29b52ef` and the ISSUE-114 branch**, with a construction whose only changed test file is `tests/my dir/test_dashfile.py` — a **space** in the path, NOT a dash-leading name. Both print:
>
> `FAIL: RED phase — pytest exited 1 but blamed no test file in the branch's own delta — inconclusive, cannot verify genuine RED`
>
> Cause: `_PYTEST_SUMMARY_RE = re.compile(r"^(?:FAILED|ERROR)\s+(\S+)", re.MULTILINE)` in `scripts/verify_checkpoint.py` truncates the nodeid at the first whitespace, so the scoped path is never matched back and `_failed_test_files` returns empty.
>
> Two corrections to the inherited framing: it is **pre-existing** (main reproduces it), and it is a property of **whitespace in ANY scoped path** rather than of ISSUE-114's dash route — ISSUE-114's wording ("the dash path contains a space") understates its generality.
>
> It fails **CLOSED**, so no false pass. But it **blocks legitimate work**: a branch that genuinely wrote a failing test in such a path can never pass the RED gate, and the rule this line of work inherited from SPEC-102 and SPEC-103 is that a declaration can license a false pass inside a stated boundary and can **never** license blocking legitimate work.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; measured alongside ISSUE-114; review lessons "a declaration can never license blocking legitimate work" and "a hand-rolled parser that mirrors an oracle must match its edge cases")
- Priority: P2
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-120-whitespace-test-paths
- GH-Issue: 164
- PR: https://github.com/pillip/claude-dev-kit/pull/165
- Depends-On: ISSUE-114

#### Goal
A branch whose genuinely failing test lives at a path containing whitespace certifies RED, and the widened parse still cannot add a pass — only remove one.

#### Scope (In/Out)
- In: `_PYTEST_SUMMARY_RE`'s capture and any sibling parse keyed on `\S+`; the real-consumer construction with a space in the path, with its pre-fix control; the `FAILED <nodeid> - <msg>` and `ERROR <path>` forms at the pytest versions the module already pins.
- Out: SPEC-103's attribution declination — attribution stays a refusal FILTER, not evidence; ISSUE-114's dash route (c); the npm leg's output format (ISSUE-119); ISSUE-121's path TYPE and ENCODING legs.

#### Acceptance Criteria (DoD)
- [ ] Given a branch whose only changed test file is `tests/my dir/test_dashfile.py` and whose test genuinely fails, when the RED gate runs at the real consumer, then it PASSES and the `blamed no test file in the branch's own delta` refusal does not fire.
- [ ] Given that same construction on the pre-fix tree, when the gate runs, then the refusal reproduces — the control is recorded, so the pass is attributable to the change and not to the construction.
- [ ] Given a summary line naming a nodeid the branch does not own — including one whose leading text matches a scoped path up to the first space — when the widened parse runs, then that path is not admitted to the attributed set.
- [ ] Given the widened parse, when its contract is checked, then whatever it returns can still only ever REMOVE a pass, never add one — mutation-tested in that direction.

#### Implementation Notes
- Sites: `_PYTEST_SUMMARY_RE`, `_blamed_test_files` and `_failed_test_files` in `scripts/verify_checkpoint.py`. `_blamed_test_files`' docstring already states the only-ever-REMOVE contract; keep it true rather than restating it.
- The scoped set is known at the call site, so matching the summary line against **membership in `scoped`** is available and cannot admit an unscoped path by construction — which is the shape that satisfies AC-3 and AC-4 without widening attribution.
- A greedy capture must not swallow the ` - <msg>` tail of the `FAILED` form, and the `ERROR` form carries no such delimiter — so derive the shape from measurement at pytest 8.3.4 and 9.0.3 (the versions the module's own docstrings pin), not from the format's documentation.
- `-rfE` and `--color=no` are already requested explicitly, so the stream's shape is not at the project's discretion here; do not add a second oracle.

#### Tests
- [ ] Real-consumer RED pass for the whitespace construction, plus its pre-fix control measurement.
- [ ] Foreign-nodeid rejection pin, including the shares-a-prefix-up-to-the-space case, in both directions.

#### Rollback
`git revert` — reverting restores a gate that blocks a legitimate branch outright, so prefer narrowing the parse over reverting it.

---

### ISSUE-121: Validate the TYPE and the ENCODING of the paths `_existing` returns to the RED gate's scope

> Two measured shapes, one function — `_existing` in `scripts/verify_checkpoint.py`, dating to ISSUE-048.
>
> **1. Type.** `_existing` filters on `.exists()`, which follows symlinks and accepts directories. A directory (or a symlink to one) named `tests/test_link.py` gives `exists()=True is_dir()=True`, and ISSUE-114's new `./` prefix makes such an argument unambiguously a directory for pytest to **RECURSE** into — measured, it would have executed `tests/test_link.py/test_many.py::test_a` and `::test_b`, i.e. scope expansion. The gate is safe today only **INCIDENTALLY**: `_has_real_tests` calls `read_text()`, which raises `IsADirectoryError`, which `except OSError: return False` catches, and the hollow-test check reports it as "no real assertions". Nothing records that as load-bearing, so a future softening of `_has_real_tests` to "unreadable → allow" turns it into a real bypass.
>
> **2. Encoding.** git C-quotes non-ASCII and control-character paths by default, so `tests/test_uni_\303\244\344\270\255.py` arrives **quoted** and `_existing` drops it as non-existent. If such a file is the branch's only test, the gate prints `FAIL: no test files found — write tests before RED phase`, which is **FALSE** — the file exists and has assertions. That is a computed-and-empty report of a could-not-compute state, and it blocks legitimate work.
>
> One mechanism, two opposite consequences: the SAME C-quoting is what makes newline/ESC output-forgery unreachable, so a fix that unquotes paths must not reintroduce that.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; measured alongside ISSUE-114; review lessons "input a gate reads is untrusted — validate on read" and "a gate whose subject is COMPUTED must distinguish 'computed and empty' from 'could not compute'")
- Priority: P3
- Estimate: 0.5d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-114

#### Goal
`_existing` returns only regular files the branch actually owns, with the directory containment held by its own check rather than by another function's error handling — and a path git C-quoted is not reported as absent.

#### Scope (In/Out)
- In: a type check in `_existing` with the symlink policy decided explicitly rather than inherited from `.exists()`; decoding git's C-quoted output (or requesting raw bytes) with the forgery property preserved; an audit of `_existing`'s consumers, since a type change reaches three gates.
- Out: `_has_real_tests`' hollow-test vocabulary; ISSUE-094's `conftest.py` classification; ISSUE-120's whitespace parse; ISSUE-114's routes (a)–(d).

#### Acceptance Criteria (DoD)
- [ ] Given a directory named `tests/test_link.py`, and separately a symlink to one, in the branch's delta, when `_existing` runs, then neither is returned to the scope — asserted against `_existing` directly, not via `_has_real_tests`' incidental `IsADirectoryError`.
- [ ] Given `_has_real_tests` softened to treat an unreadable file as allowed, when the directory construction is re-run, then the scope still excludes the directory — so containment no longer depends on a second function's `except OSError`.
- [ ] Given a branch whose only test file is `tests/test_uni_<non-ascii>.py` under git's default `core.quotePath`, when the RED gate runs at the real consumer, then the file is found and the `no test files found — write tests before RED phase` refusal does not fire; the pre-fix control is recorded.
- [ ] Given the unquoting change, when a path containing a newline or an ESC byte arrives, then it cannot reach the gate's own output as unescaped bytes — mutation-tested in that direction, because the mechanism being changed is the one that currently makes forgery unreachable.
- [ ] Given the type and encoding checks, when an ordinary project's test paths are run through them, then no new refusal appears — and if one does, that check is DECLINED with its measurement rather than shipped.

#### Implementation Notes
- Sites: `_existing` (~line 605) and `_has_real_tests` (~line 636) in `scripts/verify_checkpoint.py`; `_existing`'s output is consumed by `verify_implement_red` (~903), `verify_implement_test` (~1279) and the hollow check at ~1897, so decide and record the effect on each of the three rather than on the RED gate alone.
- `git diff --name-only` / `ls-files` honour `core.quotePath`; `-z` yields NUL-separated raw bytes and sidesteps decoding entirely. Whichever is chosen, record the choice next to the forgery argument so the next pass cannot undo one property while fixing the other.
- ISSUE-048's docstring states the phantom-path purpose `.exists()` was chosen for; keep that purpose satisfied while narrowing the predicate — the fix is a stricter test, not a different one.

#### Tests
- [ ] Directory and symlink-to-directory exclusion pins against `_existing` itself.
- [ ] Independence pin: containment holds with `_has_real_tests` softened to allow unreadable files.
- [ ] Real-consumer non-ASCII-path construction with its pre-fix control.
- [ ] Newline/ESC forgery-preservation pin on the decoded path.

#### Rollback
`git revert` — reverting returns leg 1 to incidental containment and leg 2 to a false `no test files found`, so prefer narrowing the added checks over reverting them.

### ISSUE-122: The RED gate injects a jest-specific `--passWithNoTests` into every npm run — on mocha that flag alone destroys the scope and certifies a RED off a run that tested nothing

> Measured by the orchestrator on 2026-11-15 while reworking ISSUE-114, in a probe built to answer a different question (does `./`-prefixing the scope close route (c) on every installed runner). It does — and the same fixture showed that the flag the gate adds defeats the scope on mocha independently of how the paths are spelled.
>
> `verify_implement_red`'s npm leg builds `npm test -- --passWithNoTests <scoped paths>`. `--passWithNoTests` is **jest's** flag. Measured, mocha 10.8.2, node v18.18.0, npm 9.8.1, a bare `"test": "mocha"` script with no `.mocharc`, three passing test files at the project root:
>
> | argv forwarded to mocha | result |
> |---|---|
> | `./plain.test.js` | `1 passing` — scope honoured |
> | `./-dash.test.js` | `1 passing` — scope honoured |
> | `--passWithNoTests ./plain.test.js` | **`Error: No test files found: "test"`** — nothing ran |
> | `--passWithNoTests ./-dash.test.js` | **`Error: No test files found: "test"`** — nothing ran |
>
> mocha consumes the unrecognised option and the positional behind it, then falls back to its default `./test/` spec and finds nothing. The run exits non-zero having executed **zero** tests.
>
> **Why that is a false pass and not a refusal.** This leg is configured `no_run_codes = ()` and `attributes_failures = False` — deliberately, and ISSUE-117 is what justified it: npm forwards child exit codes verbatim, so under the mocha/tap convention "exit code = number of failing tests" a non-zero code carries no runner semantics and refusing specific codes was measured to be an over-refusal. The consequence here is that a run which tested nothing is indistinguishable from a genuine RED, so **every mocha project's RED checkpoint can pass off a branch whose own new test passes.** Dash-leading filenames are not required; the flag is enough.
>
> This is a scope-ENFORCEMENT route in SPEC-114's sense — the executed set differs from the requested set — but it is **not** one of SPEC-103's four and not route (c). It predates ISSUE-114 and `./`-prefixing does not touch it.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; measured during ISSUE-114's rework, carried per SPEC-114's Open Questions)
- Priority: P2
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-114

#### Goal
The npm RED leg does not inject a runner-specific flag into a runner that does not recognise it, and a run that executed nothing is never certified as a RED.

#### Scope (In/Out)
- In:
  - Measure, per runner, what `--passWithNoTests` does when the runner does not recognise it. jest 29.7.0 consumes it as intended and vitest 3.2.7 accepts it; mocha 10.8.2 destroys the scope. Anything else is unmeasured and must be recorded as unmeasured rather than inferred.
  - Decide whether the gate probes for the runner before injecting a runner-specific flag, or drops the flag, or keeps it behind a detection step. Record the decision with its measurement.
  - Whatever is chosen, run the **disarm** direction: omitting the flag re-opens the "no tests matched" outcome the flag exists to suppress, so the fix has a refusal direction of its own.
- Out:
  - Re-opening ISSUE-117's `no_run_codes = ()` decision for npm. That was measured and is correct for the reason recorded in SPEC-103 and SPEC-114; this issue is about not handing the runner an argv that makes a no-run look like a RED in the first place.
  - Route (c) (dash-leading filenames), closed by ISSUE-114's `./` prefix on both argvs.

#### Acceptance Criteria (DoD)
- [ ] Given a mocha project whose own new test PASSES and a `main` carrying one standing unrelated failure, when the RED checkpoint runs, then it does not report PASS — asserted at the real consumer with real mocha, not against a parser model.
- [ ] Given the same project with an ordinary (non-dash) scoped path, when the checkpoint runs, then the scope reaches the runner — the disarm direction, so the fix is not a blanket refusal of mocha projects.
- [ ] Given a jest project, when the checkpoint runs, then its behaviour is byte-identical to today's — `--passWithNoTests` exists for jest and nothing about this change may cost it.
- [ ] Given the per-runner matrix, when it is recorded, then each row is either measured at a real runner or labelled unmeasured; no row is inferred from another runner's behaviour.

#### Implementation Notes
- The armed direction is the mocha row. A probe that exercises only jest will confirm the flag is harmless, which is the error SPEC-114 made twice on this same leg — once via `util.parseArgs` as a stand-in oracle, once by generalising a vitest measurement to "JS runners".
- The fixture must place test files where the runner's **default** spec does not already find them, or the control row passes for the wrong reason. A `.mocharc` or a script-embedded glob makes the scope irrelevant and turns the probe into a measurement of SPEC-114 route (e) instead.

### ISSUE-123: `uv` builds each checkout's `.venv` from whatever interpreter is newest at creation time, so three checkouts of one commit can test three different Pythons

> Measured by the orchestrator on 2026-11-15 while fixing ISSUE-118, and carried separately because the obvious fix for it was measured to be worse than the problem.
>
> ISSUE-118 stopped the blocking gates from resolving `python3` off PATH; they now resolve the project's `.venv`. That removes the PATH dependency and leaves a **creation-time** one. `uv` builds a venv from the newest interpreter satisfying `requires-python`, at whatever moment the venv happens to be created, and nothing in the repository pins it:
>
> | checkout of the same commit | `.venv` interpreter |
> |---|---|
> | main | 3.11.13 |
> | `.worktrees/issue-ISSUE-114-…` | 3.11.13 |
> | `.worktrees/issue-ISSUE-118-…` | **3.13.6** |
> | PATH `python3` (for comparison) | 3.14.7 |
>
> `pyproject.toml` declares `requires-python = ">=3.11"` and CI tests **3.11 and 3.12**, so a 3.13.6 worktree runs its blocking gate on a series CI never exercises — the same defect class as ISSUE-118 with a quieter ambient source, and quieter is worse, because `.venv/` reads as "the project's environment".
>
> **Why the obvious fix is rejected and this is an open issue rather than a one-line change.** ISSUE-118's first attempt added `.python-version` pinning 3.11. Measured on a minimal locked project, uv 0.8.11, replaying this repo's CI steps exactly: the sync step passes `--python ${{ matrix.python-version }}`, but the **test** step (`.github/workflows/ci.yml`) runs `uv run pytest --cov=…` with no `--python`. With the pin present, the 3.12 matrix job built a 3.12.3 venv, then `uv run` **destroyed it and rebuilt at 3.11.13** — CI reported green for "3.12" having tested 3.11, and a second invocation in the same directory produced yet another answer. The pin relocated the defect from the dev host into CI. It was withdrawn.
>
> What ISSUE-118 ships instead is **visibility**: the resolved interpreter and version are printed in every gate verdict at the real consumer, so a drifted venv is legible rather than forbidden. That is a mitigation, not a closure — a human still has to read it.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; measured during ISSUE-118, which withdrew the candidate fix with its measurement)
- Priority: P2
- Estimate: 1d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-118

#### Goal
A checkout's test environment is determined by the repository, not by when its venv happened to be created — without collapsing the CI matrix.

#### Scope (In/Out)
- In:
  - Decide where the interpreter series is declared such that **both** CI matrix jobs keep testing their own version. Candidates, each needing its own measurement: add `--python ${{ matrix.python-version }}` to every `uv run` in CI and then pin with `.python-version`; set `UV_PYTHON` per job; or declare nothing and have the gate REFUSE a venv outside a repo-declared supported set.
  - Whichever is chosen, re-measure the CI matrix end to end afterwards. The withdrawn attempt passed `uv lock --check` and looked clean; the collapse only appears when the sync and test steps are replayed in sequence.
  - Decide refuse-vs-disclose for a venv outside the supported set. Note the asymmetry: refusing a stale venv blocks legitimate work on a common, easily-fixed condition, so disclosure is the conservative direction and the bar for refusing is high.
- Out:
  - Re-doing ISSUE-118's PATH fix. That shipped and is not in question here.
  - Widening `requires-python` or the CI matrix.

#### Acceptance Criteria (DoD)
- [ ] Given this repo's CI workflow replayed step by step, when the 3.12 matrix job runs its test step, then pytest executes under 3.12 — asserted by printing the interpreter from inside the test run, not by reading the workflow file.
- [ ] Given the same replay for the 3.11 job, when its test step runs, then pytest executes under 3.11 — both rows, because a fix that pins everything to one version satisfies either row alone.
- [ ] Given a fresh worktree created by `wt_setup.sh`, when its blocking gate runs, then the interpreter it reports is in the repo's supported set.
- [ ] Given a venv outside the supported set, when the gate runs, then the chosen disposition (refuse or disclose) is what happens, and the opposite direction is mutation-tested.

#### Implementation Notes
- The measurement that matters is a **two-step replay**: build the venv with an explicit `--python`, then invoke `uv run` without one, in that order, in the same directory. A single invocation cannot see the recreate.
- `uv lock --check` passing is not evidence about this; the lockfile records `requires-python`, not a build.
- The withdrawn attempt and its measurement are in `scripts/verify_gates.py`'s ISSUE-118 comment block — read it before re-proposing `.python-version`, which is the shape that collapsed the matrix.

### ISSUE-124: Generate the plugin manifests' version from `VERSION` — `marketplace.json` has advertised 0.6.0 since the 0.7.0 release

> Measured 2026-12-10 on main @`29b52ef`, three files read directly:
>
> | file | version |
> |---|---|
> | `VERSION` | 0.7.0 |
> | `.claude-plugin/plugin.json` | 0.7.0 |
> | `.claude-plugin/marketplace.json` | **0.6.0** |
>
> This is a process gap, not a one-off slip. `git log -- .claude-plugin/marketplace.json` shows every release from 0.3.0 through 0.6.0 bumping it in the release commit (`2bd6a93`, `1ad1d38`, `2c5ace0`, `3f1989d`). The 0.7.0 release commit `16151da` lists "VERSION + .claude-plugin/plugin.json → 0.7.0" in its own body and did not touch the third file. Nothing in CI or the suite checks that the three agree, so it has been wrong for two months without a signal.
>
> **Partially established 2026-12-11, by observing a real `/plugin update`.** The marketplace checkout advanced to `301e158` and a cache directory named **`0.7.0`** was created alongside the existing `0.5.0` — while `marketplace.json` in that same checkout still said `0.6.0`. So the **cache path is named from `plugin.json`**, and the stale marketplace entry did not misdirect it. That bounds the blast radius: the drift is a wrong advertisement, not a mis-resolved install. It does **not** establish that the marketplace `version` is unused everywhere — update-availability checks and the marketplace listing were not observed — so the field still has to be correct, and the fix is unchanged.
>
> **What is NOT established here, deliberately.** Which surfaces besides the cache path read the marketplace entry's version was not measured — the consequence of the drift is therefore stated as a wrong *advertisement* and no stronger. Related but separate: the installed marketplace checkout on the author's machine sits at `6140284` (the 0.5.0 release merge) with `origin/main` unfetched, so the live kit is 0.5.0; that is ISSUE-082's subject, not this one, and this issue must not be closed by updating a local checkout.
>
> **Why the fix is generation and not a lint.** A test asserting "these three numbers are equal" is a record-accuracy test, which this project treats as an issue generator: it fails at release time for a reason that is not a defect, and it still requires a human to type the number three times. The derived fields should be WRITTEN from `VERSION` by whatever performs the bump, so the drift is unrepresentable rather than detected.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; release-process defect found during the 2026-12-10 pre-release state review)
- Priority: P2
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-124-version-single-source
- GH-Issue: 158
- PR: https://github.com/pillip/claude-dev-kit/pull/159
- Depends-On: none

#### Goal
A release bumps one file and the plugin manifests follow from it, so the three versions cannot disagree.

#### Scope (In/Out)
- In: `VERSION` as the single source; the `version` field of `.claude-plugin/plugin.json` and of the entry in `.claude-plugin/marketplace.json`; the step or script that performs a release bump; the current 0.6.0 → 0.7.0 correction.
- Out: ISSUE-082's stale installed checkout; whether the runtime resolves versions from the marketplace entry or the plugin manifest (unmeasured, and this issue does not depend on the answer); the CHANGELOG's `Unreleased` → version promotion; tagging.

#### Acceptance Criteria (DoD)
- [ ] Given `VERSION` is changed to a new value, when the bump step runs, then both manifests carry that value and the diff touches no other field in either file.
- [ ] Given the manifests are already correct, when the bump step runs again, then it is idempotent — the second run produces an empty diff.
- [ ] Given a manifest was hand-edited to a different version, when the bump step runs, then the hand edit is overwritten rather than merged, and the overwrite is reported on stdout so it is not silent.
- [ ] Given the repository at the time this issue closes, when the three versions are read, then they are equal — the 0.6.0 entry is corrected as part of the change.
- [ ] Given the bump step writes JSON, when the result is compared to the input, then key order and formatting are preserved except for the one changed value (a reformatting diff makes the release commit unreviewable).

#### Implementation Notes
- `VERSION` is a single line with a trailing newline; read it with `.strip()` and reject an empty or non-`N.N.N` value rather than writing it onward.
- `marketplace.json` nests the version inside `plugins[]`, keyed by `name == "claude-dev-kit"` — address it by that key, not by index, so adding a second plugin entry later cannot silently retarget the write.
- Preserving formatting argues for a targeted text substitution over `json.load`/`json.dump`; if `json` is used, pin `indent=2` and verify the round-trip diff on the committed files is empty before relying on it.
- The bump is also the natural place to fail if `CHANGELOG.md` still has content under `## Unreleased` while a release is being cut — but that is a separate obligation and is deliberately out of scope here.

#### Tests
- [ ] Round-trip on the real committed manifests: bump to a scratch version, assert both files changed to it, assert the diff is one line per file, bump back, assert byte-identity with HEAD.
- [ ] Idempotence: two consecutive runs, second diff empty.
- [ ] A malformed `VERSION` (empty, whitespace-only, `v0.7.0`) is refused without writing either manifest.
- [ ] The `plugins[]` entry is located by name: a fixture with a second entry first in the array still updates the right one.

#### Rollback
`git revert`. Reverting restores a release process that can drift again but breaks nothing at runtime, so there is no urgency to the revert path.

---

### ISSUE-125: Detect a Board / Issue-Detail disagreement — the queue dispatches from the Detail sections, so a Board-only entry is invisible to it and a Detail-only entry is invisible to every human

> Measured 2026-12-11 in **both** directions, on scratchpad copies of the real `issues.md`, by deleting one half of ISSUE-124's registration and running both consumers:
>
> | inconsistency | `validate_issues.py` | `sprint_queue.py next-action` |
> |---|---|---|
> | `### ISSUE-NNN:` detail present, Board line absent | exit **0**, issue unmentioned | **sees it** — appears in `stranded` |
> | Board line present, detail section absent | exit **0**, issue unmentioned | **blind to it** — omitted from `stranded` |
>
> Neither direction is detected by anything. The two halves of a registration are written by hand in two places roughly 7 000 lines apart, and the file is edited under a lock by agents that batch several issues at once, so a half-registration is the expected failure rather than an exotic one — **ISSUE-122 and ISSUE-123 shipped in exactly the detail-without-Board shape** and sat that way until a manual read caught it.
>
> **The two directions have different victims, which is why one check is not enough.** A Board-only entry is invisible to **dispatch**: the queue builds its roster from the detail sections, so the work is never picked up no matter how long the sprint runs, and the Board — which a human reads — says it is backlogged. A detail-only entry is the mirror: the queue dispatches it, while the Board that the work-order and every reader scan does not list it at all. The first direction loses work silently; the second surprises a reader with work they never saw queued.
>
> **Provenance, stated because it is the reason the directions are recorded this way round.** This issue exists because the opposite claim was asserted without measurement in commit `0542198` — that the Board drives dispatch and that ISSUE-122/123 were invisible to the queue, with a quoted `5 → 7` stranded count that was never run. The control (the byte-exact pre-edit registry) reports **6**, and the list already contained both issues. The correction is recorded in `docs/sprint_state.md`.
>
> **This is not a record-accuracy lint.** It does not check that any prose, count or summary is correct; it checks that the two halves of one registration both exist. The ids are derivable from either half, so the check has an unambiguous oracle and cannot drift the way a phrasing guard does.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; found 2026-12-11 by falsifying an unmeasured claim made earlier in the same session)
- Priority: P2
- Estimate: 0.5d
- Status: backlog
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
A registration that exists in only one of the two sections fails `validate_issues.py` with the id and the missing half named, in both directions.

#### Scope (In/Out)
- In: `scripts/validate_issues.py`; the set of ids on the Board versus the set with `### ISSUE-NNN:` detail sections; the `Done`/`Drop` board sections, whose shipped entries must not be reported as missing details if that is how the file already represents them (measure before deciding); the exit class and message shape.
- Out: whether a detail's FIELDS are correct (already validated); the Board's ordering or work-order prose; `sprint_queue.py`'s roster logic — this issue makes the disagreement visible, it does not change which half is authoritative; ISSUE-124's version generation.

#### Acceptance Criteria (DoD)
- [ ] Given an issue with a detail section and no Board line, when the validator runs, then it exits non-zero and the message names the id and which half is missing.
- [ ] Given an issue with a Board line and no detail section, when the validator runs, then it exits non-zero and the message names the id and which half is missing.
- [ ] Given the repository's real `issues.md` at the time this lands, when the validator runs, then it passes — any pre-existing half-registration is repaired in the same change rather than the rule being loosened to accommodate it.
- [ ] Given a Board line inside a fenced code block or an illustrative example, when the validator runs, then it is not counted as a registration — the file already contains fenced examples and the existing fence handling is reused, not re-typed.
- [ ] Given the check is removed or inverted, when the suite runs, then a test fails in each direction — the two directions are pinned separately, because one implementation can easily satisfy only one.

#### Implementation Notes
- Both id sets are already derivable in the module: the Board scan and the `### ISSUE-NNN:` heading scan both exist for other checks. Reuse them rather than adding a third parse — this repo has a standing lesson about re-typing an oracle instead of importing it.
- `sprint_queue.py` has fence-aware helpers (`_FENCE_RE` / `_unfenced`) written for this exact class of false positive; AC-4 should be satisfied by the shared helper, which is also what ISSUE-109 asks for. Do not copy the toggle into this validator.
- Check what the `Done` and `Drop` board sections actually contain before choosing the rule — if shipped issues keep both halves, the check is symmetric and simple; if they are pruned on one side, the rule needs a section-aware exemption and that exemption must be measured on the real file, not assumed.
- Report **every** disagreement in one run, not the first — a batched filing produces several at once, and a validator that stops at the first turns one fix into several round trips.

#### Tests
- [ ] One test per direction, each asserting the exit class and that the id appears in the message.
- [ ] A fenced Board-shaped line is not a registration.
- [ ] Multiple simultaneous disagreements are all reported in a single run.
- [ ] The committed `issues.md` passes — a regression pin against the repair required by AC-3.

#### Rollback
`git revert`. Reverting restores a validator that cannot see a half-registration; nothing at runtime depends on the check, so the revert is safe and only the detection is lost.

---

### ISSUE-126: Resolve the canonical interpreter in `verify_checkpoint.py` and `checkpoint.sh` too — ISSUE-118 fixed `verify_gates.py` and left 12 bare `python3` call sites, three of them blocking gates

> Raised by the independent review of PR #157 and then **re-measured here, where it turned out broader than reported**. ISSUE-118's scope was `scripts/verify_gates.py`, and that is what it fixed. The majority of the kit's blocking surface is in `scripts/verify_checkpoint.py`, which still resolves `python3` from PATH.
>
> Measured on `main` @`ee1623c`, every `"python3"` argv in `verify_checkpoint.py` with its owning verifier:
>
> | line | verifier | blocking? |
> |---|---|---|
> | 1094 | `verify_implement_red` | **yes** — the TDD RED gate |
> | 1348, 1361 | `_run_python_tests_with_coverage` | yes (via `implement/test`) |
> | 1579 | `verify_implement_test` | **yes** |
> | 2261 | `verify_ship_smoke` | **yes** — the post-merge gate |
> | 456, 1921, 1965, 2009, 2054, 2103 | the figma / visual-diff / computed-styles / layout / structural-match verifiers | auto-skip in this repo |
> | 2134 | `verify_review_debt` | advisory |
>
> Plus the wrapper itself: `scripts/checkpoint.sh:21` is `exec python3 "$KIT_ROOT/scripts/verify_checkpoint.py"`, so even the verifier process is selected by PATH.
>
> **The drift is live on this host, not hypothetical.** `tests/test_spec_gate.py` measures **5 failed, 77 passed** under `/opt/homebrew/bin/python3` (3.14.7) and **83 passed** under the canonical `uv run --extra dev` (3.11.13). `docs/sprint_state.md` already records that exact 5-failure signature as a blocking post-merge smoke failure which the orchestrator had to override on measurement — and it came through `verify_checkpoint.py`'s path, which is to say through the paths this issue is about and NOT through the ones ISSUE-118 fixed.
>
> **Why ISSUE-118's mitigation does not reach here.** Its answer to the residual was visibility: every `GateResult` carries the resolved interpreter and `_run_verify_gates` prints it. `verify_checkpoint.py`'s own verifiers do not build `GateResult`s — they print their own PASS/FAIL lines — so none of them says which interpreter produced the verdict. A reader seeing `FAIL: post-merge smoke` gets no hint that the answer depends on PATH order between two unrelated Python installs.
>
> Not a defect in ISSUE-118: its scope was explicit and it fixed what it named. This is the rest of the surface, filed as its own carrier because a PR body is not one — the rule `scripts/verify_gates.py`'s own comment block states.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; raised by the PR #157 independent review, re-measured 2026-12-11)
- Priority: P1
- Estimate: 1d
- Status: done
- Owner:
- Branch: issue/ISSUE-126-pin-checkpoint-interpreter
- GH-Issue: 168
- PR: https://github.com/pillip/claude-dev-kit/pull/169
- Depends-On: ISSUE-118

#### Goal
A blocking checkpoint's verdict is a function of the repository, not of PATH order, and every such verdict says which interpreter produced it.

#### Scope (In/Out)
- In: the four blocking `python3 -m pytest` sites in `verify_checkpoint.py` (`verify_implement_red`, `_run_python_tests_with_coverage`, `verify_implement_test`, `verify_ship_smoke`); `scripts/checkpoint.sh`'s `exec python3`; printing the resolved interpreter in those verifiers' own output, since they do not go through `GateResult`.
- Out: the auto-skipped design verifiers (figma / visual-diff / computed-styles / layout / structural-match) and the advisory debt harvester — same mechanism, no blocking consequence, and widening the change widens the risk; `verify_gates.py` (ISSUE-118 shipped it); the creation-time venv drift (ISSUE-123); making `tests/test_spec_gate.py`'s five tests pass under 3.13+ — fixing the subject to satisfy a mis-aimed instrument is the inverse of the defect, and ISSUE-118 recorded that exclusion for the same reason.

#### Acceptance Criteria (DoD)
- [ ] Given a project that declares a locked environment, when any of the four blocking sites runs, then it uses that environment's interpreter and not PATH `python3` — asserted by executing the real consumer with a PATH whose `python3` is deliberately a different version.
- [ ] Given a project that declares **no** locked environment, when the same sites run, then they still use PATH `python3` and nothing is refused that `main` allows. This direction is the one that needs the evidence; enumerate the shapes probed.
- [ ] Given any of the four blocking verdicts, when it is printed, then the line names the interpreter and version that produced it, on PASS as well as on FAIL.
- [ ] Given `scripts/checkpoint.sh`, when it launches the verifier, then the interpreter it selects is the resolved one, and the header comment describes what the script actually does (it currently claims a `worktree.sh root` resolution the script does not perform).
- [ ] Given the resolution logic, when it is reviewed, then it is the SAME code path `verify_gates.py` uses rather than a second copy — this repo's standing lesson is that a re-typed oracle diverges.
- [ ] Given the fix, when it is mutation-tested, then reverting the resolution at each of the four sites fails at least one test per site, so no site is left unpinned.

#### Implementation Notes
- `verify_gates.resolve_interpreter` already exists and returns an `Interpreter` carrying `argv`, `provenance` and `refusal`. Import it; do not re-type it. Note the import direction — `verify_checkpoint` already imports from `verify_gates` for the gate run, so the dependency exists.
- The `Interpreter.refusal` path needs a decision per site, not a blanket one: a refusal inside `verify_ship_smoke` blocks a merge that has already happened, which is a different cost from a refusal inside `implement/red`. State the chosen behaviour per site rather than inheriting `verify_gates.py`'s.
- `checkpoint.sh` runs before any Python is available, so it cannot import the resolver; it needs the same ladder in shell, or it has to exec a tiny bootstrap that then re-execs. Prefer the smallest thing that removes PATH from the decision, and whatever it is, the header comment must stop describing a mechanism the file does not use.
- `_run_python_tests_with_coverage` has two sites a few lines apart (1348, 1361) — one with coverage and one fallback. Both need it, and a test that only drives the first will leave the fallback on PATH.

#### Tests
- [ ] Per blocking site: a real-consumer run under a PATH whose `python3` is a different interpreter from the project's, asserting the project's one was used.
- [ ] The no-declaration direction, per site, asserting no new refusal.
- [ ] The provenance line is present on PASS and on FAIL for each of the four.
- [ ] `checkpoint.sh` selects the resolved interpreter; the header comment matches the code.

#### Rollback
`git revert`. Reverting restores a blocking surface whose verdict depends on PATH, which is the state that already cost one overridden ship gate — so prefer narrowing the change to fewer sites over reverting it wholesale.

---

### ISSUE-127: Report what the sprint queue could NOT dispatch — `DONE` is currently returned over work that never ran

> **Measured 2026-12-19, driving the real `scripts/sprint_queue.py` with a 35-issue roster** produced by the kit's own `planner` agent from one product-level goal ("Stripe subscription billing: three monthly tiers, a checkout flow, a billing page … invoice history with downloadable PDFs, and webhook handling"), on a fresh non-kit JS project. The roster validates (`validate_issues.py` exit 0).
>
> Drained iteration by iteration, marking each wave shipped exactly as the sprint loop does, `--parallel 3` / `--max-iterations 20`:
>
> ```
> iter  dispatched
>   1   1: 001
>   2   2: 002, 005
>   3   3: 006, 007, 009
>  ...
>  10   2: 034, 035
>  11   DONE
>
> iterations used : 10 of 20
> issues shipped  : 26 of 35
> never dispatched: 9  (003, 004, 019, 020, 021, 022, 023, 024, 030)
> ```
>
> **The final verdict, verbatim, with 9 of 35 undispatched:**
>
> ```
> action   : DONE
> exit code: 1
> targets  : []
> stranded : (key absent)
> blocked  : (key absent)
> reason   : All issues are shipped, waiting, or dropped
>            [roster-watermark: pinned at ISSUE-035 — 0 of 33 Board backlog issue(s) are above it]
> ```
>
> None of the nine is shipped, waiting or dropped. They are `backlog`, in the roster, and were never offered to a single iteration.
>
> **The two causes, both silent `continue`s in `compute_queues`.** `Manual: true` is filtered out (`# Filter out manual issues`), and an issue whose `Depends-On` is unresolved is skipped. Neither is recorded anywhere in the response. In the measured roster the two compound: `003`/`004` are Manual (provision the Stripe account, register the webhook endpoint), `019` depends on `004`, and `020 → 021..024 → 030` depend on `019` — so **two manual issues silently strand seven automated ones**, about 7 of the 30 estimated developer-days, and the whole webhook half of the feature.
>
> **Why this is a symmetry fix rather than a new control.** The WATERMARK path already does exactly this: ISSUE-068/069 added `unrostered` and `stranded` so that a `DONE` carrying Board-registered-but-unrostered issues cannot read as a clean sprint, and `skills/sprint/SKILL.md` instructs the caller to "NOT report a clean sprint" when `stranded` is present. The dependency/manual path has no equivalent key, so the identical situation — rostered work that did not run — is reported in one case and hidden in the other.
>
> **Why it is not licensable as a false pass inside a stated boundary.** This batch's governing rule permits a false pass only inside a boundary that is STATED. Nothing states this one: the key is absent, the reason sentence actively asserts the opposite ("All issues are shipped, waiting, or dropped"), and `exit 1` on DONE is the same code a genuinely complete sprint returns. A reader has no signal to act on.
>
> Scope note: this issue is about REPORTING. Whether a sprint should be able to dispatch past a Manual dependency, or re-order around one, is a different question and deliberately not asked here.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; measured 2026-12-19 while testing whether one product goal fits one sprint)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-127-report-undispatched
- GH-Issue:
- PR: #173 (squash 32ad0a6)
- Depends-On: none

#### Goal
A `DONE` verdict either means every rostered issue reached a terminal state, or it names the ones that did not and why.

#### Scope (In/Out)
- In: `compute_queues`' two silent exclusions (`Manual: true`, unresolved `Depends-On`); the `next-action` response shape; the `reason` sentence that currently asserts completeness; `skills/sprint/SKILL.md`'s step-5/6 handling of the new key, mirroring how it already handles `stranded`.
- Out: changing WHICH issues are dispatchable — no dispatch-order or Manual-bypass change belongs here, and widening the dispatchable set is a different issue with a different risk profile. Also out: the `stranded`/`unrostered` watermark keys, which already work and must keep their current shape.

#### Acceptance Criteria (DoD)
- [x] Given a roster in which some issues are excluded by `Manual: true`, when `next-action` returns `DONE`, then the response carries those ids under a key distinct from `stranded`, and the `reason` no longer asserts that all issues are shipped/waiting/dropped.
- [x] Given a roster in which some issues are excluded by an unresolved `Depends-On`, when `next-action` returns `DONE`, then the response carries those ids **with the unresolved dependency named**, so a reader can act without re-deriving the graph.
- [x] Given the measured 35-issue roster at the state where 26 are shipped, when `next-action` runs, then the response names exactly `003, 004, 019, 020, 021, 022, 023, 024, 030` — no more and no fewer. This is the regression pin and the number is the measurement, not a guess. **Carried by a RECONSTRUCTION, and that is a real reduction in strength:** the planner-generated roster lived in a session scratchpad that has since been cleared, so `TestUndispatchedWorkIsReported` rebuilds the input from the dependency structure recorded in this issue at measurement time (003/004 Manual; 019←004; 020←019; 021..024←020; 030←024) rather than from the original bytes. What is preserved is which nine never ran and why; what is lost is independence — the input is now authored from a known answer. The property that keeps the pin from being circular is CHAIN DEPTH: `030` is FOUR hops from the manual root (`004` -> `019` -> `020` -> `024` -> `030`; an earlier wording said three, miscounting its own recorded chain — the argument is strengthened by the correction), so an implementation that reports only direct dependents yields `019` and fails the nine-id assertion. The fixture is tracked, per the ISSUE-128 lesson that a pin resting on untracked files protects nothing in CI.
- [x] Given a roster where every rostered issue really is shipped/waiting/dropped, when `next-action` returns `DONE`, then the new key is **absent or empty** and the output is unchanged from today — the signal must not fire on a genuinely complete sprint, or it becomes noise the reader learns to skip.
- [x] Given both exclusion causes present at once, when the response is read, then the two are DISTINGUISHABLE: "a human must do this" and "this is waiting on another issue" send the reader to different places.
- [x] Given the new key, when the sprint skill consumes a `DONE` carrying it, then step 6 reports those issues as unrun rather than reporting a clean sprint — the same obligation `stranded` already carries, stated at the same place.
- [x] Given the exclusions are reported, when the change is mutation-tested, then removing either report fails at least one test, and so does making it fire on a complete sprint.

#### Implementation Notes
- The set is already computed: it is the rostered ids minus (`ship_ready` ∪ `review_ready` ∪ `implement_ready` ∪ `in_flight` ∪ resolved). Deriving it a second way would be a duplicated oracle, which this repo has been bitten by repeatedly — take the difference, do not re-walk the graph.
- `stranded` is the precedent for both the key shape and the skill-side obligation; read `cmd_next_action`'s synthesis of it and mirror the structure rather than inventing a second idiom.
- The `reason` string is consumed by the sprint skill's step 5 routing. Changing its wording is part of the fix, not incidental — "All issues are shipped, waiting, or dropped" is the false claim.
- A Manual issue is excluded by design (`agents`/the loop cannot do it); the fix is to say so, not to dispatch it. Keep that distinction visible in the message or the next reader will try to make Manual issues run.
- **Measured on implementation**: the two keys needed a POPULATION split, not just distinct names. `augment_roster_from_board` synthesises a row per discovered Board issue before `compute_queues` runs, so a blocked discovered issue was recorded as `excluded` as well — one issue reported twice under two cause vocabularies. `cmd_next_action` now drops exactly the ids `stranded` already carries; nothing is silenced, because on a DONE every unrostered id is named in `stranded` AND in `reason`. Caught by `test_done_annotated_with_stranded_discovered_issue`, a deliberate byte-pin, not by inspection.
- **Measured on implementation**: adding `excluded` to `compute_queues`' return broke `diagnose_carry_forward_gaps` with `TypeError: unhashable type: 'dict'` — it flattened `queues.values()`, which now contains dicts. First 'fixed' by enumerating the four queue keys — which omitted `finalize_ready` and silently NARROWED the function's input contract, found by round-2 review (F3). Really fixed by returning `(queues, excluded)` so the mapping is homogeneous and the `.values()` flatten is correct for any queue added later, pinned over every queue key including caller-set ones. The hand-enumeration is gone; this note previously claimed it was the fix and contradicted itself twenty lines later, which is the registry drift the SSOT rule exists to prevent.
- **Round-1 independent review returned REWORK** (PR #173), two Highs. Both were
  in reporting written the same session, which is where this repo's Highs keep
  landing. (1) A `Phase` cell matching none of the handled classes fell through
  every branch — not queued, not resolved, not excluded — and ALSO escaped
  `in_flight -> STUCK -> attempts >= 3`, so no human was told either. Reproduced
  on a TRACKED file in this repo, `docs/sprint_state.archive-2026-10-25-pipeline-gates.md`,
  whose phase cells carry prose annotations: both rows vanished and the verdict
  was this issue's own false sentence while the file's tables recorded both PRs
  open. Worse, round 1 had written "when the key is absent, every rostered issue
  really did reach a terminal state" into the agent-consumed skill — turning a
  silence into a misleading assurance with no stated boundary, the exact failure
  mode this issue condemns. Fixed with a third cause, an exhaustive `else`, and
  skill text stating the BASIS plus the DONE-only boundary. (2) The new echoes
  were unbounded in the same function whose sibling echo carries a comment
  explaining that harm: `reason` 258,821 B, one `detail` 86,229 B, `excluded`
  264,900 B. None pre-existing — main emits 91 B on the same input because it
  drops all 60 rows silently. Fixed to 389 B / 237 B / 9,120 B via
  `_truncate_value` and five-entry caps with exact counts; the id cap cannot
  clip a legitimate id (9-digit admission bound = 15 chars vs a 40-char cap,
  asserted).
- **Measured on review**: `excluded` did not belong inside the queues mapping.
  One bad shape produced three defects — the TypeError, a docstring telling
  consumers to hand-enumerate four keys, and that enumeration omitting
  `finalize_ready`, silently narrowing `diagnose_carry_forward_gaps`' contract.
  Returning `(queues, excluded)` makes the mapping homogeneous and the flatten
  correct for any queue added later.
- **A test premise of mine was wrong in the SAFE-to-get-wrong direction and is
  corrected as such**: `parse_sprint_table` lowercases and strips the phase, so
  a capitalised `REVIEWED` is dispatched normally. Reporting it would be a FALSE
  exclusion, so that case is now pinned as must-not-fire.
- **Mutation result** — published as a SET, not a count, because the count
  disagreed with itself across rounds. Each entry is a real mutation of
  `scripts/sprint_queue.py` and each is killed by the committed suite; the
  harness lives in a session scratchpad, so the durable artefact is this list
  plus the tests that kill it. Dropping each of the three cause reports;
  narrowing terminality to an exact match; anchoring the phase head at the cell
  start; widening terminality so nothing is reported; adding `implemented`,
  `reviewing`, `shipping`, `reviewed`, `implementing` or `backlog` to the
  terminal set; making the head a substring match; removing the branch; firing
  on every non-backlog row; re-keying the guard on the issue id; firing on a
  complete sprint; reverting to DONE-only emission; collapsing two causes;
  dropping the blocker names; making the phrasing table the sole vocabulary;
  unbinding or re-sanitising each of the four echoes; removing the dependency
  slice; dropping its "and N more" disclosure; restoring "remove the
  annotation" to the annotated-phase message; restoring "fix the Phase cell" to
  the unknown-head message; dropping the opposite-of-its-keyword warning;
  undoing the stranded/excluded population split; and narrowing the queue
  flatten.

  Of those, the ones that mattered most are the five that each SURVIVED the
  suite as it stood when they were written — one per review round — because
  each marks a direction the tests were not yet asserting: the exact-match
  terminality narrowing, the cell-start head anchoring, three of the six
  terminal-set widenings, the dependency-slice removal, and the unknown-head
  imperative. A mutation that survives is the only reliable evidence that a
  test was missing.

- **The exit code is deliberately unchanged, and that decision belongs here.**
  A `DONE` carrying unrun work exits 1, exactly as a clean `DONE` does, and a
  `PIPELINE` carrying `excluded` exits 0 like any other `PIPELINE` — so the exit
  code never signals that work was skipped and the key is the only signal.
  Changing that is a separate contract change with its own blast radius and was
  out of scope. This statement was lost when the drifting figures were deleted
  around it; it is a DECISION, not a measurement, and decisions are what a
  registry entry is for.

- **Verification claims are deliberately limited to what re-running can
  settle.** No absolute pass count is recorded here: four consecutive rounds
  quoted one and four were wrong, because the number depends on the interpreter
  and on which untracked files the measuring tree holds. What is recorded:
  CI is green on 3.11 and 3.12 (the matrix in `.github/workflows/ci.yml`);
  local failures are confined to `tests/test_red_gate_scoping.py`, which this
  change does not touch, attributed by stashing the diff in the SAME tree; and
  in a clean tracked checkout the two sprint-queue suites skip exactly the four
  scope-less-archive guards, whose bound is carried unconditionally by a
  tracked fixture.

#### Tests
- [x] One test per exclusion cause: Manual-excluded and dependency-excluded, each asserting the id appears with its cause.
- [x] The 35-issue regression fixture at the 26-shipped state, asserting the exact nine-id set.
- [x] The negative: a genuinely complete roster produces no new key (or an empty one) and byte-identical output otherwise.
- [x] A roster mixing both causes, asserting the two are distinguishable.
- [x] Mutation: dropping either report, and making the report fire on a complete sprint, each fail.
- [x] The OVER-FIRE direction: an annotated terminal cell (`shipped (merged in PR #42)`) must NOT be reported — four annotation styles, plus a `shippedfoo` lookalike that must still be reported, plus a duplicate-row case proving exhaustiveness is per-ROW not per-ID. Added after round-2 review measured a guard-narrowing mutation surviving all 530 tests.
- [x] The structured `issue` field is capped but never REWRITTEN (a `[ISSUE-002]` cell stays `[ISSUE-002]`), while the `reason` echo still strips brackets.
- [x] An unknown cause still appears in `reason` rather than emptying the enumeration.
- [x] The key rides a non-DONE action, pinned on the reviewer's own PIPELINE reproduction.

#### Rollback
`git revert`. Reverting restores a `DONE` that can silently cover undispatched work; nothing at runtime depends on the new key, so the revert is safe and only the visibility is lost.

---

### ISSUE-128: Lift the sprint's `Scope:` into the `## Meta` schema — the practice invented the field and the schema never caught up

> **Measured 2026-12-19 across all 12 distinct sprints in `docs/` (13 archive files; `pipeline-gates` and `boundaries` are two checkpoints of one sprint, grouped by identical roster).**
>
> | | |
> |---|---|
> | sprints declaring a `- Scope:` line | **8 of 12** |
> | of the last 9 sprints | **9 of 9** — unanimous since 2026-10-10 |
> | the field in `templates/sprint_state.md` | **absent** |
>
> `## Meta` ships `Started / Iteration / Parallel / Status / Roster-Watermark` and nothing that says what the sprint is FOR. The practice invented the field because it was needed; the schema never followed. The archive FILENAMES carry the same information (`spec055`, `failopen`, `integrity`, `gate-evidence`, `emitter`, `pipeline-gates`, `issue088`, `boundaries`) — when a filename is doing a field's job, the field is missing.
>
> **Why it matters beyond tidiness: unvalidated prose cannot be checked.** Nothing reads `Scope:`, so nothing can tell a correct scope from a drifted one, and nothing downstream can verify a claim against it. This is the shape ISSUE-069 and ISSUE-080 already paid for on other `## Meta` fields — a field that only a human reads is a field that silently goes wrong.
>
> **This issue is REPORT-ONLY, and that bound is measured rather than chosen.** Four sprints carry no `Scope:` at all — `iter8`, `sprint2`, `sprint2-final`, `spec055` — and **all four completed 100% of their rosters**. Refusing an absent scope would have blocked work that succeeded, which is the one direction this project's governing rule says a declaration may never license. So: parse it, echo it, signal its absence; never refuse on it.
>
> It is also a prerequisite rather than an end in itself. ISSUE-129 needs a machine-read declaration to render a verdict against; this issue supplies it and does nothing more.

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: none (kit self-development; measured 2026-12-19 while deciding whether a unit above the issue is needed)
- Priority: P1
- Estimate: 0.5d
- Status: done
- Owner:
- Branch: issue/ISSUE-128-scope-in-meta-schema
- GH-Issue: 171
- PR: https://github.com/pillip/claude-dev-kit/pull/172
- Depends-On: none

#### Goal
A sprint's declared scope is a machine-read field, echoed where an operator sees it, and its absence is visible — without any sprint being refused for lacking one.

#### Scope (In/Out)
- In: a `Scope:` entry in `templates/sprint_state.md`'s `## Meta`; a parser for it reusing the existing `_meta_section_bounds` locator; the value (or its absence) surfaced in `next-action`'s output the way `roster-watermark` already is; docs for the field.
- Out: refusing, warning-as-failure, or any exit-code change on an absent or malformed scope. Out: validating the scope's CONTENT or comparing it to the roster — that is ISSUE-129's job and conflating the two is how a presence check becomes a content gate. Out: back-filling the field into the 4 archives that lack it; they are historical records, not live state.

#### Acceptance Criteria (DoD)
- [ ] Given a `## Meta` carrying `- Scope: <text>`, when `next-action` runs, then the parsed scope appears in the output and the exit code is unchanged from today.
- [ ] Given a `## Meta` with NO `Scope:` line, when `next-action` runs, then the output says so in a named way and the action, targets and exit code are **byte-identical to today's** — asserted against the four real archives that lack the field, so the no-refusal bound is pinned on real inputs rather than a fixture.
- [ ] Given a `Scope:` line that is empty, whitespace-only, or duplicated within `## Meta`, when the parser runs, then it reports the shape it found rather than raising, and still does not refuse.
- [ ] Given the field is located, when the locator is reviewed, then it is the EXISTING `## Meta` locator and not a second one — a re-typed oracle diverges, and this module has already been bitten by that on `parse_roster_watermark`.
- [ ] Given the template, when a new sprint is started from it, then the field is present with a placeholder that cannot be mistaken for a real scope.
- [ ] Given the change, when mutation-tested, then removing the parse, and making an absent scope refuse, each fail a test.

#### Implementation Notes
- `parse_roster_watermark` is the model for both the three-way return (present / absent / malformed) and for how the result is surfaced in `reason` with a bracketed sentinel. Mirror it; do not invent a second idiom.
- `_meta_section_bounds` (`scripts/sprint_queue.py:586`) is the locator to reuse. Note it is fence-blind — ISSUE-080 carries that — so this issue inherits the existing behaviour and must not fix or worsen it; say so in the code rather than silently depending on it.
- The scope text is multi-line in practice (the live one is 653 characters with markdown emphasis). Decide and state whether the field is single-line-with-continuation or first-line-only, and pin it either way: an unstated answer is what lets a long scope half-parse.
- Keep the surfaced form SHORT in `reason`. The live scopes run to several hundred characters, and a reason string that dumps one is a reason string nobody reads.

#### Tests
- [ ] Present / absent / empty / duplicated, one test each.
- [ ] The four real archives with no `Scope:` produce byte-identical action, targets and exit code to today.
- [ ] A live archive WITH a scope parses to its first line.
- [ ] Mutation: dropping the parse, and refusing on absence, each fail.

#### Rollback
`git revert`. Reverting restores an unread prose field; nothing depends on the parse until ISSUE-129 lands, so the revert is safe in isolation and must be paired with reverting ISSUE-129 if that has shipped.

---

### ISSUE-129: Require a VERDICT on the sprint's declared scope at close — `Status: completed` currently means the loop ended, not that anything was achieved

> **The durable carrier for the theme-level closure gap**, measured 2026-12-19.
>
> A sprint already IS the kit's theme unit in practice — 8 of 12 declare a scope, the last 9 unanimously, and every archive filename names a theme. What a sprint cannot do is CONCLUDE one. `Status: completed` means the loop exited; it says nothing about the scope it declared, and `## Meta` has no field in which to say anything.
>
> **What that costs, in measurements rather than argument:**
>
> | | |
> |---|---|
> | open issues spawned BY another issue | **~72%** |
> | issues with >= 3 dependents (de-facto epics) | **10** — ISSUE-081 has 5, and 096 / 103 / 114 have 4 each |
> | ISSUE-081 | `Status: drop` — abandoned — and **still left 5 live obligations** |
> | roster completion, sprints from 2026-10-14 | **62%** (16 rostered, 10 done across 5 sprints) |
>
> ISSUE-081 is the sharpest case: the work was dropped after four review cycles and its five residuals are still open, because nothing can close a theme as a whole. When those residuals were finally closed (ISSUE-086/087, 2026-12-11) the only available justification was an EXTERNAL fact — the subject does not exist in `main` — not a theme-level decision. A verdict mechanism would have closed five issues with one DECLINE.
>
> ISSUE-100 is the same shape in the opposite direction: its title is literally a theme decision — "decide whether the decidable half of gate-evidence ships on its own" — carried in an issue-shaped box because there is no theme-shaped one.
>
> **Why this needs ISSUE-127 first, and is not merely ordered after it.** A verdict on a scope is a claim about what the sprint achieved. The queue currently returns `DONE` with `reason: "All issues are shipped, waiting, or dropped"` while rostered issues sit undispatched — measured at 9 of 35 on a real product roster. A verdict rendered on top of that report would be false BY CONSTRUCTION: the sprint cannot attest to work it cannot see it skipped.
>
> **Why not a separate theme/epic object.** That was considered and rejected on the measurement: all 32 open issues live in the verification/orchestration machinery, and that machinery does not converge (081 -> 5 open, 096 -> 4, 114 -> 4, 083 -> 3, 070 -> 3, 102 -> 3) while the packaging work did (022 -> 4 filed, 0 open). A new state machine added there inherits the same silence; the gap is not "nowhere to express a theme" but "an expressed theme never concludes".

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: true
- Spec: docs/specs/SPEC-129.md
- PRD-Ref: none (kit self-development; the theme-closure gap, measured 2026-12-19)
- Priority: P1
- Estimate: 1d
- Status: drop
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: ISSUE-127, ISSUE-128

#### Verdict — 2026-12-22: DROPPED (mechanism DECLINED)

`docs/specs/SPEC-129.md`, Decision. The close-time verdict gate is not adopted.
Findings: `docs/review_notes/ISSUE-129.md` (independent review, 2 Critical,
5 High).

**Three of this issue's own premises are refuted by measurement:**

1. *"Nothing in the kit can conclude a theme."* False when written.
   `sprint_state.archive-2026-10-14-gate-evidence.md` concluded its theme on
   2026-10-14 by refusing `Status: completed`, writing `paused`, and recording a
   `## Superseded Hold Record` that says why. `paused` + a concluding section IS
   the mechanism.
2. *The mechanism would have closed ISSUE-081's residuals with one `declined`.*
   It could not. `declined`'s sole exemplar is that same `paused` sprint, and the
   gate fires only at the close that writes `completed`, so it would never have
   run there. Those residuals leaked for a different reason, and
   `docs/specs/SPEC-100.md` has since closed them by deciding the theme.
3. *The verdict vocabulary is not hypothetical.* Of the five sprints the gate
   would fire on — scope present AND `completed` — every one is a 100% roster,
   so `partial` and `declined` have **zero instances** in that corpus. The
   three-value vocabulary was designed against a distribution that does not
   exist. The draft also double-counted one sprint: `pipeline-gates` is a
   two-hunk mid-flight snapshot of the sprint `boundaries` closes.

**And the mechanism blocks the normal case.** `achieved` is refused when
`stranded` is non-empty, which it is **by design** whenever the watermark
withholds newer Board work — three of the four sprints scored `achieved` say in
their own `## Meta` that this restraint is intended and must not be overridden.
All four are refused against today's registry (`stranded` 27 / 25 / 23 / 28).

**Residual, accepted and disclosed: 2 of the 5 scope-declaring completed sprints
(`retro`, `emitter`) concluded nothing, and nothing requires them to.** Measured,
not estimated. No successor is filed — the only mechanism measured against that
gap blocks the other three. Re-opener: a measured cost traceable to an
unconcluded sprint.

#### Goal
Closing a sprint requires stating what became of its declared scope, and what became of every rostered issue that did not ship — so a theme can be finished or declined as a whole instead of leaving orphaned residuals.

#### Scope (In/Out)
- In: a verdict field in `## Meta` with a closed vocabulary; a per-issue disposition for every rostered issue that is not shipped at close; the close-time check that both exist; the sprint skill's close step.
- Out: dispatching differently, re-ordering, or bypassing `Manual` — nothing about WHICH work runs. Out: a new theme/epic object or a second state file. Out: retroactively verdicting the 12 archived sprints. Out: deciding ISSUE-100 or ISSUE-081's residuals; this issue builds the mechanism that could close them, and using it is a separate act.

#### Acceptance Criteria (DoD)
- [ ] Given a sprint being closed with a declared scope, when the close step runs, then it refuses to write `Status: completed` without a verdict drawn from a stated closed vocabulary (at minimum: achieved / partial / declined).
- [ ] Given a sprint whose roster contains issues that never shipped, when it is closed, then each one carries a one-line disposition naming what happens to it (carried / dropped / superseded / blocked-on), and a close with an unaccounted-for rostered issue is refused.
- [ ] Given a sprint with NO declared scope (ISSUE-128 allows this), when it is closed, then the verdict requirement does not fire and the close behaves exactly as today — the four historical scope-less sprints must remain closeable.
- [ ] Given a verdict of `declined`, when it is written, then the disposition lines are what close the residuals, and the mechanism is exercised once end-to-end on a constructed theme with >= 3 dependents to show one DECLINE closing them together.
- [ ] Given a verdict that claims `achieved` while ISSUE-127's report names undispatched rostered issues, when the close step runs, then it is REFUSED — the verdict may not contradict the dispatch report, which is the whole reason this depends on ISSUE-127.
- [ ] Given the change, when mutation-tested, then removing the verdict requirement, removing the per-issue disposition, and allowing `achieved` to contradict the dispatch report each fail a test.

#### Implementation Notes
- This is `Spec-Required` and the SPEC's real work is the VOCABULARY, not the plumbing. Three verdicts may be too few or too many; decide against the 12 archived sprints by asking which verdict each would have carried, and record the ones that do not fit.
- The disposition vocabulary must distinguish "a human must do this" from "waiting on another issue" — ISSUE-127 establishes that distinction in the dispatch report and this must not re-type it.
- A close-time refusal is a NEW refusal and therefore needs its disarm direction measured before it ships: a sprint that legitimately has nothing to account for must close exactly as it does today. The four scope-less archives are the natural disarm corpus.
- Resist making the verdict a free-text field. The live `Scope:` lines are several hundred characters of prose precisely because nothing constrains them; a free-text verdict would land in the same place and be equally uncheckable.

#### Tests
- [ ] Close with scope + verdict + full dispositions: passes.
- [ ] Close with scope and no verdict: refused.
- [ ] Close with an unaccounted rostered issue: refused.
- [ ] Close with no scope: unchanged from today, driven against the four real scope-less archives.
- [ ] `achieved` contradicting ISSUE-127's report: refused.
- [ ] One end-to-end DECLINE closing a >= 3-dependent theme in a single act.
- [ ] Mutation: each of the three requirements removed, each fails.

#### Rollback
`git revert`, and revert ISSUE-128 with it only if nothing else came to depend on the parse. Reverting restores a `completed` that means "the loop ended", so prefer narrowing the verdict vocabulary over reverting the mechanism.

---
