# Sprint State

## Meta
- Started: 2026-08-11 (sprint 2 — planner candidates ISSUE-048..052)
- Iteration: 2 / 20
- Parallel: 2
- Status: completed
- Note (iter2, FINAL batch): ISSUE-051 (PR #81 @ 7aae89a) + ISSUE-052 (PR #83 @ f0625f3) both shipped, smoke PASS. `sprint_queue.py next-action` returns DONE; `validate PIPELINE ISSUE-051,ISSUE-052` → valid. No backlog issues remain — sprint 2 complete.
- Note: sprint 1 (ISSUE-036..047, all shipped) archived at docs/sprint_state.archive-2026-08-11-iter8.md
- Note: PIPELINE batch ISSUE-048/049/050 — team-lead implements directly (mechanical script changes, precise design), reviewer subagents run per-issue for independence, merges serialized. ISSUE-051/052 not in this batch.

## Issue Progress
| Issue | Status | Attempts | Last Error | Phase |
|-------|--------|----------|------------|-------|
| ISSUE-048 | done | 1 | shipped: PR #77 squash-merged @ 286ff9d, post-merge smoke PASS | shipped |
| ISSUE-049 | done | 1 | shipped: PR #78 squash-merged @ cb3a132, post-merge smoke PASS | shipped |
| ISSUE-050 | done | 1 | shipped: PR #79 squash-merged @ 2b9dce4, post-merge smoke PASS (5 drift rows reconciled) | shipped |
| ISSUE-051 | done | 1 | shipped: PR #81 squash-merged @ 7aae89a, post-merge smoke PASS (unit 19.0s); registry done+[x]+CHANGELOG; no test gaps (source=.gitignore only) | shipped |
| ISSUE-052 | done | 1 | shipped: PR #83 squash-merged @ f0625f3, post-merge smoke PASS (unit 19.2s); idempotent guard verified on merged PR #83 → skip; registry done+[x]+CHANGELOG(Added); no test gaps (source=sprint_queue.py, covered) | shipped |

## Discovered Issues
- [iteration 1] Doc follow-up (from ISSUE-049 review, Low): the new env-var knob `KIT_ALLOW_BROWSER_INSTALL` is documented only in module docstrings + a runtime stderr hint, not in a user-facing doc (README / docs/troubleshooting.md). Matches the recurring env-knob-documentation review lesson (ISSUE-046/047 precedent, KIT_CHECKPOINT_TEST_TIMEOUT). Deferred off the 049 branch to avoid conflicting with the in-flight main-side troubleshooting/README edits. Frequency of this pattern is now ~3 but all occurrences are Low severity, so no lessons-escalation (criterion requires Critical/High). Candidate for a small P3 docs issue (planner).
- [iteration 1] Review Low nits recorded in each PR's docs/review_notes/ISSUE-0XX.md (non-blocking, not separate issues): 048 — strengthen the empty/detached merge-base fallback test with a real orphan-history repo; annotate `_existing`'s `files` param. 049 — pin stdout-clean on the unset-flag test. 050 — drop the `if fm_effort and` hollow-pass guard in the effort test; `[shrink]` `_agent_table_names` to reuse `_agent_table_rows`.

- [iteration 2] Doc follow-up (from ISSUE-052 review, Low): the new env-var knob `KIT_SPRINT_QUEUE_GH_TIMEOUT` (sprint_queue.py merge-probe timeout, default 10s) is documented only in the module docstring/constant comment, not a user-facing doc (README / docs/troubleshooting.md). Matches the recurring env-knob-documentation review lesson (ISSUE-046/047/049 precedent). Deferred off the 052 branch to avoid conflicting with main's in-flight uncommitted docs/troubleshooting.md / README edits (same rationale as the iteration-1 KIT_ALLOW_BROWSER_INSTALL follow-up). Frequency of this Low pattern is now ~4 but all occurrences are Low severity → no lessons-escalation (criterion requires Critical/High). Candidate for a small P3 docs issue (planner) that documents both KIT_ALLOW_BROWSER_INSTALL and KIT_SPRINT_QUEUE_GH_TIMEOUT.

## Escalations
