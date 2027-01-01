# Telemetry Schema

> **Status**: schema documentation. ISSUE-001 (done) shipped the *hook-level*
> trace — `agent_state.py` writing shape-only events to `.claude/run/events.jsonl`
> plus `scripts/trace_query.py`. The **semantic delegation events** below
> (`research_delegated_to_deep_research`, `review_delegated_to_code_review`, …)
> are skill-emitted markers documented here as the source of truth; they are
> non-blocking local appends written by the kit's hardened emit layer
> (`scripts/kit_telemetry.py`, ISSUE-067 — see the Emit-site inventory for
> the per-site mechanism), a superset of the hook trace rather than a
> replacement. This file is the schema contract the SPEC-018/019
> guard tests assert against.

## Conventions

- One event per JSON object per line.
- Required fields on every event: `ts` (ISO-8601), `event_type`, `skill_or_script`, `issue_id?`.
- `payload` field carries event-specific data per the table below.
- `run_id_fallback?` is present only when the run id could not be resolved
  from `KIT_RUN_ID`; its value names the condition (see Append behavior).
  Consumers must tolerate the key being absent.
- Events are append-only; never edit historical lines.

## Event catalog

### ISSUE-018 — research grounding (brainstorm, bizanalysis)

| Event type                          | Owner skill         | Payload fields                                            | Notes |
|-------------------------------------|---------------------|-----------------------------------------------------------|-------|
| `research_delegated_to_deep_research` | brainstorm, bizanalysis | `dimension: str, question: str`                          | Emitted once per `/deep-research` invocation on the primary path. |
| `research_degraded_path_used`        | brainstorm, bizanalysis | `reason: "skill_missing" | "skill_unknown_inline_fail"`  | Emitted once when the runtime probe forces the degraded path. |
| `synthesis_claim_dropped`            | bizanalysis         | `section: str, upstream_excerpt: str`                     | From synthesizer-auditor finding. |
| `synthesis_claim_distorted`          | bizanalysis         | `section: str, kit_text: str, upstream_excerpt: str`      | From synthesizer-auditor finding. |
| `synthesis_audit_finding`            | brainstorm, bizanalysis | `verdict: str, finding_count: int`                       | Aggregate audit summary. |
| `research_quote_validated`           | brainstorm, bizanalysis | `claim_id: str`                                           | Degraded-path validator returned `ok`. |
| `research_quote_rejected`            | brainstorm, bizanalysis | `claim_id: str, verdict: str, reason: str`                | Degraded-path validator returned non-ok. |
| `research_source_stale`              | brainstorm, bizanalysis | `claim_id: str, age_days: int`                            | Sub-case of `research_quote_rejected` with verdict `stale`. |
| `research_triangulation_single`      | bizanalysis         | `section: str`                                            | TAM/SAM/SOM rendered as `range … [single-source]`. |
| `research_audit_finding`             | brainstorm, bizanalysis | `verdict: str, finding_count: int`                       | Degraded-path research-auditor summary. |

### ISSUE-019 — review delegation (emit call site: `scripts/review_context.py`, ISSUE-066)

| Event type                          | Owner skill | Payload fields                          | Notes |
|-------------------------------------|-------------|-----------------------------------------|-------|
| `review_delegated_to_code_review`    | review      | `pr_number: int | str`, `diff_bytes?: int`, `diff_sha256?: str`, `head_oid?: str` | Emitted when runtime `/code-review` is invoked. The three subject fields are added by `delegate` (ISSUE-096); the pre-096 `emit` call path writes `pr_number` only and those lines stay valid legacy. |
| `review_delegated_to_security_review`| review      | `pr_number: int | str`, `diff_bytes?: int`, `diff_sha256?: str`, `head_oid?: str` | Emitted when runtime `/security-review` is invoked. Same subject fields as above. |
| `review_degraded_path_used`          | review      | `dimension: "code" | "security", reason: "capability-absent" | "context-unreachable" | "inline-attempt-failed"` | One emission per degraded dimension. `reason` was added by ISSUE-066 — pre-066 lines without it are valid legacy. |

> ISSUE-066: `scripts/review_context.py` is the review path's single emit
> CALL SITE for all three review delegation events. Its `decide` subcommand
> emits the decide-time `review_degraded_path_used` events (reasons
> `capability-absent` / `context-unreachable`, ONCE per degraded dimension
> per review run); its `emit` subcommand is the prose-side call site for the
> delegated events and the `inline-attempt-failed` degradation.
>
> ISSUE-096: the delegated events gained `diff_bytes` / `diff_sha256` /
> `head_oid` — the subject the runtime reviewer actually read. Only the
> `delegate` subcommand writes them, and only when that reviewer echoes the
> digest back, so a delegation carrying them is one whose subject was
> verified at the CONSUMER rather than printed at the producer.
> `diff_sha256`, not `diff_bytes`, is the load-bearing field: one of the five
> observed misreads was of the wrong subject and NOT empty.
>
> **These three events are also a RECEIPT, not only telemetry.** `delegate`
> reads its line back and refuses if it is not there, and `record-subject`
> requires a line matching the issue, head oid, byte count and digest before
> writing the counter-evidence block into `docs/review_notes/<ISSUE>.md`.
> Three consequences for this stream: the run id is REQUIRED on that path
> rather than best-effort (`reason=verification-unconfigured`); the file is
> read as untrusted input (regular-file only, `O_NOFOLLOW`, non-blocking,
> byte-bounded tail read, malformed lines skipped); and the events are
> written under the resolved **branch worktree's** `.claude/runs/`, not the
> CWD's, co-located with the notes they attest to. The reason vocabulary
> below is UNCHANGED — an echo-gate rejection degrades through the existing
> `inline-attempt-failed`, and `SUBJECT_REASONS` is a disjoint set that is
> never written into an event.
>
> The shared emit SEAM is `scripts/kit_telemetry.py` (ISSUE-067) — that title
> moved there when ISSUE-067 landed. `review_context.py` still carries its own
> private hardened appender instead of calling the shared seam; the migration
> is **ISSUE-075**, deliberately deferred (see the Emit-site inventory row for
> why).

### ISSUE-058 — test-execution gate delegation (dormant until the runtime capability ships)

| Event type                    | Owner script              | Payload fields                                                                        | Notes |
|-------------------------------|---------------------------|----------------------------------------------------------------------------------------|-------|
| `gates_delegated_to_runtime`  | synthesize_gate_results   | `skill: str, gate_count: int`                                                           | Emitted when a valid `KIT_GATE_RESULTS_FILE` handoff artifact is synthesized into gate results. |
| `gates_degraded_path_used`    | synthesize_gate_results   | `reason: "skill_missing" | "capability_dormant" | "invalid_results" | "binding-rejected", detail?: str` | One emission per gate run that falls back to `verify_gates.py`. `invalid_results` carries a `detail` naming `KIT_GATE_RESULTS_FILE` (truncated to keep the event under the 4 KB append cap — padding must not drop the forensic record). `binding-rejected` (ISSUE-065) means the artifact was refused by the provenance/freshness/consume-once binding layer; its `detail` names the failed check (`consumed`/`mac`/`stale`) and `KIT_GATE_RESULTS_FILE`. |

### ISSUE-007 — spec gate (already emitted)

| Event type                          | Owner skill | Payload fields                                  | Notes |
|-------------------------------------|-------------|-------------------------------------------------|-------|
| `spec_gate_triggered`                | implement   | `issue_id: str, mode: "sprint" | "non-sprint"`  | Pre-existing per SPEC-007. |
| `spec_gate_hold`                     | implement   | `issue_id: str, choice: int`                    | Non-sprint HOLD outcome. |
| `spec_gate_auto_ran`                 | implement   | `issue_id: str, spec_path: str`                 | Sprint auto-run produced SPEC. |
| `spec_gate_bypassed`                 | implement   | `issue_id: str, reason: "skip_flag"`            | `--skip-spec-gate` invoked. |

## Append behavior

Until ISSUE-001 lands its collector, events land in the project-side
`.claude/runs/<run-id>.jsonl` — an `O_APPEND` write with the serialized
event kept under 4 KB to preserve POSIX atomicity. New emit sites must not
hand-roll that appender: call the shared emitter
(`scripts/kit_telemetry.py`, ISSUE-067) through its `emit_event` Python API
or its CLI, and see the Emit-site inventory below for the audited
exceptions. Each event line must validate against this schema; future
ingestion replays these files under the ISSUE-001 pipeline. The shared
emitter resolves the run-id from the `KIT_RUN_ID` env var and auto-creates
`.claude/runs/` inside the contained project root (below); an unset or
invalid run-id means the event is written under the explicit
`unattributed` run id with a top-level `run_id_fallback` field naming the
condition — never a silent no-op.

**Announcement scarcity (ISSUE-071).** ISSUE-067 also printed one
`[kit-telemetry]` stdout line for the unset-knob fallback. No kit surface
*sets* `KIT_RUN_ID`, so that line fired on 100% of runs and drowned the
announcements that matter — the same "no signal reads as all clear" shape
ISSUE-067 existed to fix, one level up. The split now is: an **unset** knob
is the default state, recorded only in the event body; an **invalid** knob
is a misconfiguration and still prints one stdout line naming the knob.
The durable record is read back by `scripts/trace_query.py summary`, which
since ISSUE-071 reads `.claude/runs/*.jsonl` alongside the ISSUE-001 hook
trace on its default path and reports a `script events` breakdown plus an
`unattributed events` count — the aggregate that replaces the per-emit
line. A write-only artifact is not an instrument.

The reader applies the writer's rules to the files the writer creates
(ISSUE-097): on the default path a run file must be a plain, singly linked
regular file named for a run id, under a `.claude/runs` that resolves inside
its checkout. It reads the main checkout and every linked worktree inside
it. What it skips, it names on stderr; see `KIT_TRACE_QUERY_MAX_BYTES` in
README's environment-variable list for the read bound.

**Containment (ISSUE-070).** The caller-supplied `project_path` is NOT its
own containment root. The root is derived independently of the caller — the
main git work-tree root of the process's current directory, else
`CLAUDE_PROJECT_DIR`, else the current directory — and a `project_path`
that resolves outside it is refused with a named reason. Only
`.claude/runs/` is auto-created, and only inside that root; the project root
itself is never created. See the `CLAUDE_PROJECT_DIR` entry in README's
environment-variable list for the user-facing rule.

Every remaining skip path in the shared emitter announces its named reason
on stdout: a containment violation (the project path, a resolved
`.claude/runs` that escapes the project root, or a directory on the way to
the event file that stopped being a plain directory after those checks —
the file is opened under directory handles walked from the root, so a
directory swapped for a symlink cannot move the append), a working
directory that no longer exists with no `CLAUDE_PROJECT_DIR` to stand in
as the root, a project root that is not an
existing directory, a serialized event past the 4 KB cap, a non-regular or
multiply-linked file planted at the event path (refused by the post-open
`fstat`; the open also carries `O_NONBLOCK` so a planted FIFO cannot hang
the emit), and any other write failure. A rejected containment violation
writes nothing anywhere, so the stdout line is its only signal. Telemetry
stays non-blocking: `emit_event` never raises — since ISSUE-070 that is a
contract pinned by tests rather than merely advertised, including the
closed-stdout case where the announcement itself would fail — so a telemetry
write error never fails the parent skill.

`.claude/runs/` is run-scoped scratch, not a tracked artifact. This repo
gitignores it; a consumer project should add the same line to its own
`.gitignore`.

## Emit-site inventory (ISSUE-067)

Audit of every telemetry emit call site: each site uses the shared emitter
(`scripts/kit_telemetry.py`) or carries a recorded justification — no
hand-rolled appender remains unexamined.

| Site | Mechanism | Status / justification |
|------|-----------|------------------------|
| `scripts/synthesize_gate_results.py` | `kit_telemetry.emit_event` (thin `_emit_telemetry` delegation) | Migrated to the shared helper. |
| `skills/review/SKILL.md.tmpl` delegation/degraded emits | `python3 scripts/review_context.py decide` / `emit` (ISSUE-066) | Superseded the shared-emitter CLI one-liners: ISSUE-066 shipped immediately after this audit and moved the review emits out of prose into `review_context.py`, which owns the decide-once contract. The prose no longer calls `kit_telemetry.py` directly. |
| `scripts/review_context.py` | own hardened `_emit_event` appender | **NOT YET migrated — ISSUE-075.** Per-control equivalence with `kit_telemetry.emit_event` was verified at review time, with two controls *stronger* (all-string-value truncation rather than `detail`-only; coercion inside the `try` so it never raises) — so this is duplication debt, not a hardening regression. Migration was deferred at ISSUE-066's ship because `emit_event`'s containment and "NEVER raises" contracts were then being rewritten by ISSUE-070, and two ISSUE-066 tests pin the opposite (pre-announcement) contract. **ISSUE-070 has since landed (PR #141)**: the containment root is now derived independently of the caller and "NEVER raises" is pinned by tests, so that half of the deferral is spent — ISSUE-075 migrates against a tested contract, and the two pre-announcement tests here are the remaining work. |
| `skills/bizanalysis/SKILL.md.tmpl` research emits | `python3 scripts/kit_telemetry.py` CLI one-liner | Migrated from prose instruction. |
| `skills/brainstorm/SKILL.md.tmpl` degraded emit | `python3 scripts/kit_telemetry.py` CLI one-liner | Migrated from prose instruction. |
| `scripts/spec_gate.py` | printed JSON decision object + the skill's stdout "telemetry-style" bypass line per SPEC-007 | JUSTIFIED, not migrated: no JSONL appender exists there — adding one is new scope (minimality). |
| `project/.claude/hooks/agent_state.py` | hook-trace appender to `.claude/run/events.jsonl` | JUSTIFIED: separate ISSUE-001 shape-only hook-trace stream with its own contract; ISSUE-001 analytics scope is explicitly Out. |
| `/ship` skill, `scripts/checkpoint.sh` / `verify_checkpoint.py` | — | JUSTIFIED: no emit call sites exist today (audited; nothing to migrate). |
| `scripts/trace_query.py` | — | Consumer, not an emitter. Since **ISSUE-071** it reads BOTH streams on its default path: the ISSUE-001 hook trace (`.claude/run/events.jsonl`) and this one (`.claude/runs/*.jsonl`), importing the path constant from `kit_telemetry.RUNS_SUBDIR` so the path written and the path read cannot drift. |

Events cataloged above without a live emit instruction (e.g.
`synthesis_*`, `research_quote_*`) have no call site to migrate; when a
skill gains one, it must use the shared emitter CLI.

## Updating this doc

- New event types require an entry in the table above, including owner
  skill, payload fields, and a one-line note.
- Removing or renaming an event type is a breaking change for downstream
  consumers (ISSUE-001 ingest, ISSUE-003 memory promotion). Record the
  change with a `Deprecated:` row before removal.
- The schema lives here, not inline in skill prompts. Skills cite event
  names; they do not redefine the schema.
