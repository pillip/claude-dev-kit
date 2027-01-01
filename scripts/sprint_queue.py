#!/usr/bin/env python3
"""Sprint pipeline queue computation and transition validation.

Deterministic replacement for LLM-driven queue computation in sprint skill
steps 4b-c (next action selection) and 4f (phase transition validation).

Subcommands:
  next-action  Compute the highest-priority action from sprint_state.md
  validate     Verify that phase transitions occurred after a team-lead run

Exit codes:
  0 — success (JSON output on stdout)
  1 — operational issue (nothing actionable, validation failure)
  2 — usage error (missing files, malformed input)
  3 — `validate` only: a `running` sprint carries no ACCEPTED roster boundary
      (ISSUE-078). A distinct class because the operator action differs from a
      transition failure — restore the field, do NOT dispatch another iteration —
      and `stuck` is empty, so an exit 1 would send the loop hunting for a target
      to retry.

Environment:
  KIT_SPRINT_DISPATCH_ABOVE_WATERMARK — 1/true/yes/on widens autonomous dispatch
    to Board issues ABOVE the pinned sprint roster boundary (default: off — they
    are flagged in `unrostered` but never targeted)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path


# ── Valid phase values (pipeline order) ─────────────────────────────

PHASES = [
    "backlog",
    "implementing",
    "implemented",
    "reviewing",
    "reviewed",
    "shipping",
    "shipped",
]

# Expected end-phase after each action completes
ACTION_END_PHASE: dict[str, str] = {
    "PIPELINE": "shipped",
    "IMPLEMENT": "implemented",
    "REVIEW": "reviewed",
    "SHIP": "shipped",
    # FINALIZE (ISSUE-052): a reviewed issue whose PR was already merged before a
    # ship-phase crash — only smoke + registry remain, which still ends at shipped.
    "FINALIZE": "shipped",
}

# ISSUE-052 crash-recovery: timeout (seconds) for the optional `gh pr view` merge
# probe. The queue runs frequently, so an offline/hung `gh` must never block it —
# on timeout the probe degrades to a phase-only decision. Overridable and
# documented via the env knob below (env-knob-documentation review lesson).
#   KIT_SPRINT_QUEUE_GH_TIMEOUT — seconds for the merge-state probe (default 10)
GH_MERGE_PROBE_TIMEOUT: float = float(
    os.environ.get("KIT_SPRINT_QUEUE_GH_TIMEOUT", "10")
)

# Phases that count as "in-flight" (actively being worked on)
IN_FLIGHT_PHASES = {"implementing", "reviewing", "shipping"}

# Priority sort order (lower = higher priority)
PRIORITY_ORDER = {"p0": 0, "p1": 1, "p2": 2, "p3": 3}


# ── Markdown parsing helpers ────────────────────────────────────────


def _extract_field(text: str, field_name: str) -> str:
    """Extract a metadata field value from issue text.

    Reused pattern from validate_issues.py.
    """
    match = re.search(rf"^- {field_name}:[ \t]*(.*)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _parse_depends_on(raw: str) -> list[str]:
    """Parse a Depends-On field value into a list of issue IDs.

    Handles: "ISSUE-001, ISSUE-002", "ISSUE-001", "none", "".
    """
    if not raw or raw.lower() == "none":
        return []
    return [dep.strip() for dep in re.findall(r"ISSUE-\d+", raw)]


_ISSUE_PROGRESS_HEADING_RE = re.compile(r"^#{2,6}\s+Issue Progress\s*$")
_ATX_HEADING_RE = re.compile(r"^#{1,6}\s")

# The roster table is exactly: Issue | Status | Attempts | Last Error | Phase.
ROSTER_COLUMN_COUNT = 5

# A roster row's first cell is an issue ID. Used only to tell a row the roster
# MEANT to carry from the record-table rows the boundary must exclude. Header and
# separator lines never match it.
_ROSTER_ROW_SHAPE_RE = re.compile(r"^\|\s*ISSUE-\d+\s*\|")

# A fenced code block is illustration, never roster state. ISSUE-076 review:
# `agents/team-lead.md` teaches the writer agent a FENCED `## Issue Progress`
# example, and without this the first fenced heading wins the section and its
# example rows are dispatched as real work (identically broken on main).
_FENCE_RE = re.compile(r"^(?:`{3,}|~{3,})")


def _row_cells(line: str) -> list[str]:
    """Split a GFM table row into stripped cells."""
    return [c.strip() for c in line.strip("|").split("|")]


def _unfenced(lines: list[str]) -> list[str | None]:
    """Blank out every fenced line (and the fence delimiters themselves).

    Returns a list parallel to ``lines`` where a fenced position holds ``None``.
    ``None`` is deliberately neither a table row nor a heading, so a fence
    terminates a table exactly as any other non-row line does — which is what a
    GFM renderer does with it.
    """
    out: list[str | None] = []
    in_fence = False
    for line in lines:
        stripped = line.strip()
        if _FENCE_RE.match(stripped):
            in_fence = not in_fence
            out.append(None)
        else:
            out.append(None if in_fence else stripped)
    return out


def _fenced_strict(lines: list[str]) -> list[bool]:
    """Which lines are fenced, by CommonMark's rule rather than `_unfenced`'s
    toggle: a fence is closed only by a run of the SAME character at least as
    long, with nothing after it, and a backtick fence cannot carry a backtick
    in its info string.

    Separate from `_unfenced` on purpose (ISSUE-080 review, twice). The
    toggle reads a `~~~` block containing a ``` line as closed halfway; this
    rule reads a fence "closed" by ```` ``` (end of example) ```` as open to
    the end. Each is wrong about documents the other gets right, and the
    roster scan has always used the toggle — so it keeps it, and only the
    `## Meta` locator consults both (`_meta_fenced`).
    """
    out: list[bool] = []
    opened: tuple[str, int] | None = None
    for line in lines:
        stripped = line.strip()
        fence = _FENCE_RE.match(stripped)
        if fence is None:
            out.append(opened is not None)
            continue
        char, length = stripped[0], fence.end()
        rest = stripped[length:]
        if opened is None:
            if char == "`" and "`" in rest:
                out.append(False)  # inline code, not a fence
                continue
            opened = (char, length)
        elif char == opened[0] and length >= opened[1] and not rest.strip():
            opened = None
        out.append(True)
    return out


def _meta_fenced(lines: list[str]) -> list[bool]:
    """Which lines the ``## Meta`` locator treats as fenced.

    The strict rule when it leaves a ``## Meta`` heading standing; otherwise
    the toggle. So a document is refused for having no readable ``## Meta``
    only when NEITHER reading of its fences finds one.
    """
    strict = _fenced_strict(lines)
    if any(not strict[i] and line.rstrip() == "## Meta"
           for i, line in enumerate(lines)):
        return strict
    return [entry is None for entry in _unfenced(lines)]


def _scan_issue_progress(text: str) -> tuple[list[str], list[str]]:
    """Scan the Issue Progress section once.

    Returns ``(table_lines, unparsed_roster_lines)``.

    ISSUE-076: the boundary is the table's own end, NOT the next h2. Phase
    executors write a `### Review outcomes` subsection table under Issue
    Progress, and a next-h2 capture swallowed it — its 6-column rows were then
    read as roster rows, with `cells[4]` ("High unresolved") taken as the Phase.
    A GFM table ends at the first line that is not a table row, so terminate
    there: blank line, prose, or a heading of any level.

    ISSUE-076 review: both of the new defences FAIL OPEN. They are correct about
    what to exclude but SILENT about it, and silence here is destructive, because
    a roster row that fails to parse is not merely absent — an in-flight issue
    keeps ``Status: backlog`` on the Board, so `augment_roster_from_board`
    re-materializes it as a fresh backlog candidate and a completed
    implement/review is run again from scratch (the synthesized row also resets
    ``attempts`` to 0, so the ≥3-attempt escalation never fires). Two triggers:

    * the boundary ``break`` discards EVERY row below a stray line inside the
      roster — and the line can be whitespace-only, hence invisible in an editor;
    * the exact-5 column guard discards a SINGLE off-shape row, e.g. one whose
      ``Last Error`` cell contains an unescaped ``|`` (error text is executor
      output, so this is not hypothetical).

    The parse contract is unchanged — both exclusions are the issue's specified
    behaviour. The second return value makes them loud, so a caller can refuse to
    dispatch off an under-read roster (review lesson 5: workspace-persisted state
    read by a gate is untrusted input, so validate on read).

    Rows beyond the next heading of ANY level belong to a different table — the
    `### Review outcomes` pattern this issue exists to exclude — and are never
    reported.

    Fenced code blocks are excluded throughout (review lesson 4's fence clause):
    a fenced `## Issue Progress` example otherwise wins the section outright and
    its illustration rows are dispatched as real work.
    """
    lines = _unfenced(text.splitlines())
    start = next(
        (
            i
            for i, line in enumerate(lines)
            if line is not None and _ISSUE_PROGRESS_HEADING_RE.match(line)
        ),
        None,
    )
    if start is None:
        return [], []

    rest = lines[start + 1 :]
    table: list[str] = []
    stop = len(rest)
    for offset, line in enumerate(rest):
        if line is not None and line.startswith("|") and line.endswith("|"):
            table.append(line)
        elif table or (line is not None and _ATX_HEADING_RE.match(line)):
            # The table ended — or a heading was reached before it ever began,
            # meaning this section carries no table at all.
            stop = offset
            break
    if not table:
        return [], []

    # (a) off-shape rows the column guard drops from INSIDE the table.
    unparsed = [
        line
        for line in table
        if _ROSTER_ROW_SHAPE_RE.match(line)
        and len(_row_cells(line)) != ROSTER_COLUMN_COUNT
    ]
    # (b) rows the boundary truncated away, up to the next heading of any level.
    for line in rest[stop:]:
        if line is None:
            continue
        if _ATX_HEADING_RE.match(line):
            break
        if _ROSTER_ROW_SHAPE_RE.match(line):
            unparsed.append(line)
    return table, unparsed


def _issue_progress_table_lines(text: str) -> list[str]:
    """The contiguous table rows directly under the Issue Progress heading."""
    return _scan_issue_progress(text)[0]


def unparsed_roster_rows(text: str) -> list[str]:
    """Rows the Issue Progress roster MEANT to carry that the parse dropped.

    Non-empty means the parse is an under-read — the roster was truncated by a
    stray line, or a row was off-shape — see `_scan_issue_progress`. Callers must
    refuse to dispatch work off such a roster rather than silently acting on the
    surviving fragment.
    """
    return _scan_issue_progress(text)[1]



def _phase_head(cell: str) -> str:
    """The leading word of a ``Phase`` cell, decoration stripped.

    ``**shipped**`` -> ``shipped``; ``shipped (merged in PR #42)`` ->
    ``shipped``; ``✅ shipped`` -> ``shipped``; ``shippedfoo`` ->
    ``shippedfoo``; ``not shipped`` -> ``not``. The parser has already
    lowercased and stripped the cell.

    **For REPORTING only.** Dependency resolution and dispatch keep their exact
    match, which ISSUE-068 made exact deliberately: an annotation usually says
    the opposite of its keyword, so ``done (security sign-off still pending)``
    must not resolve a dependency. That reasoning is about an ADMISSION FILTER,
    where failing closed is the safe side. Reporting is the other direction —
    failing closed there tells an orchestrator that finished work never ran,
    and the sprint skill turns that into "do NOT report a clean sprint", so a
    complete sprint can no longer be closed. The two directions cannot share
    one predicate, which is why this is a second, named one.

    Round-2 review caught the first version of this (an exact match, so
    ``shipped (merged in PR #42)`` was reported as unrun). Round-3 review caught
    the second (``match()`` on ``shipped(?![a-z0-9])``, so any decoration BEFORE
    the word defeated it: ``**shipped**``, ``` `shipped` ```, ``~~shipped~~``,
    ``✅ shipped``). Both were regressions against main on a complete sprint.
    This module already conceded the point — `_SPRINT_VALUE_DECORATION` exists
    "so ``**running**`` … read as running" — and `agents/team-lead.md` presents
    the phase vocabulary to the writing agent in bold. Take the leading word;
    do not try to enumerate ornaments.
    """
    match = _PHASE_HEAD_RE.match(cell)
    return match.group(1) if match else ""



def _unrecognised_detail(phase: str) -> str:
    """Why this row was skipped — accurate for BOTH shapes it can have.

    Round-3 review asked for a non-self-contradicting message and round-4
    review found the fix had created a worse contradiction: appending "reads as
    <head>" made the sentence refute itself for every annotated NON-terminal
    cell, which is the PR's own motivating case. ``implementing — SPEC-102 …``
    produced *"reads as implementing, which is not one of backlog,
    implementing, …"* — and the pin written for the property used ``[blocked]``,
    the one head word that genuinely is not a phase, so it could not see it.

    There are two distinct reasons a row reaches this branch, and conflating
    them is what produced the false sentence:

    * the head IS a known phase, but dispatch matches the cell EXACTLY, so an
      annotation makes the row invisible — the vocabulary is fine, the
      decoration is the problem;
    * the head is not a phase at all — the cell is wrong.

    Both messages end at the same place (the row never dispatched and never
    escalated), because that consequence is what the reader has to act on.

    **The rule both branches follow: state the condition, name the consequence,
    warn — and prescribe no edit.** It is stated as a rule rather than as a
    claim about this function because the claim form went stale twice: round 5
    asserted it of both branches while only the first obeyed, and round 6
    measured that. If you are adding a third message here, the rule is the thing
    to satisfy; `test_the_message_does_not_tell_an_agent_to_strip_a_WARNING`
    enforces it over both branches and is where a new one must be added.

    The two measurements behind the rule. Round-4 review
    established, by replaying it, that "remove the annotation" destroys
    information when the annotation is a warning. The fix applied that to the
    dependency note and then put the identical imperative in the first branch
    here, in the same commit. Round-5 review replayed that and measured the
    cost: following it turns ``reviewed — ROLLED BACK, do not ship`` into
    ``SHIP`` and ``backlog (blocked — do NOT auto-dispatch)`` into
    ``PIPELINE`` — the second being this module's OWN example, quoted below at
    the Board-status comparison as the reason dispatch matching is exact. The
    "keep the note in Last Error" half mitigated nothing: ``Last Error`` is
    parsed and read by nothing, and team-lead is told to overwrite it.

    Round-6 review then found the fix had generalised itself: the docstring
    claimed NEITHER branch prescribed while the second still ended "fix the
    Phase cell", with the legal vocabulary spelled out beside it. Replayed on
    ``blocked — ROLLED BACK, do not ship`` that yields PIPELINE, REVIEW or SHIP
    depending on which listed value is chosen, and
    ``done (security sign-off still pending)`` — the canonical example — routes
    HERE, not to the first branch. Worse, the test written to forbid the
    imperative listed "fix the Phase cell" among its forbidden strings while
    every one of its cells routed to the first branch, so that entry was
    unreachable in the test and live in the module.

    So, for both branches: state the condition, name the consequence, and warn.
    The vocabulary list stays — a reader does need to know what is legal — but
    the engine does not tell anyone to overwrite the cell. It cannot tell
    bookkeeping from a warning, and the consumer executes what it reads.
    """
    head = _phase_head(phase)
    cell = _cap_value(phase) or "(empty)"
    if head in PHASES:
        return (
            f"Phase {cell} reads as {head}, a real phase, but dispatch matches "
            "the cell exactly, so this row never dispatched and never "
            "escalated. Read the cell before changing it: an annotation often "
            "says the opposite of its keyword"
        )
    return (
        f"Phase {cell} reads as {head or '(nothing)'}, which is not one of "
        f"{', '.join(PHASES)}, so this row never dispatched and never "
        "escalated. Read the cell before changing it: an annotation often says "
        "the opposite of its keyword"
    )


def parse_sprint_table(text: str) -> list[dict[str, str]]:
    """Parse the Issue Progress table from sprint_state.md.

    Returns list of dicts with keys: issue, status, attempts, last_error, phase.
    """
    rows: list[dict[str, str]] = []
    for line in _issue_progress_table_lines(text):
        cells = _row_cells(line)
        # Off-shape rows are skipped, never index-read (they stay inside the
        # table, so a stray wide row does not truncate the roster).
        if len(cells) != ROSTER_COLUMN_COUNT:
            continue
        # Skip header and separator rows
        if cells[0].lower() in ("issue", "") or cells[0].startswith("-"):
            continue
        if all(c.replace("-", "").strip() == "" for c in cells):
            continue

        rows.append(
            {
                "issue": cells[0],
                "status": cells[1].lower(),
                "attempts": cells[2],
                "last_error": cells[3],
                "phase": cells[4].lower().strip(),
            }
        )

    return rows


def parse_issues_metadata(text: str) -> dict[str, dict]:
    """Parse issues.md to extract Manual, Depends-On, Priority, and Status per issue.

    Returns dict keyed by issue ID with sub-dict:
      manual: bool, depends_on: list[str], priority: str, status: str
    """
    issues: dict[str, dict] = {}
    parts = re.split(r"(?=^### ISSUE-\d+:)", text, flags=re.MULTILINE)

    for part in parts:
        header_match = re.match(r"^### (ISSUE-\d+):", part)
        if not header_match:
            continue

        issue_id = header_match.group(1)
        manual_raw = _extract_field(part, "Manual")
        depends_raw = _extract_field(part, "Depends-On")
        priority_raw = _extract_field(part, "Priority")
        status_raw = _extract_field(part, "Status")
        pr_raw = _extract_field(part, "PR")
        branch_raw = _extract_field(part, "Branch")

        issues[issue_id] = {
            "manual": manual_raw.lower() == "true",
            "depends_on": _parse_depends_on(depends_raw),
            "priority": priority_raw.lower() if priority_raw else "p2",
            "status": status_raw.lower() if status_raw else "",
            # PR ref (URL or number) — used by the ISSUE-052 merge-state probe.
            "pr": pr_raw.strip(),
            # The branch the issue's own PR is from — what the probe's
            # answer is compared with (ISSUE-077).
            "branch": branch_raw.strip(),
        }

    return issues


# ── Dependency validation ───────────────────────────────────────────


def detect_circular_deps(issues_meta: dict[str, dict]) -> list[str]:
    """Detect circular Depends-On chains using DFS.

    Returns the cycle as a list of issue IDs if found, empty list otherwise.
    """
    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[str, int] = {iid: WHITE for iid in issues_meta}
    parent: dict[str, str] = {}

    def _dfs(node: str) -> list[str]:
        color[node] = GRAY
        for dep in issues_meta.get(node, {}).get("depends_on", []):
            if dep not in color:
                continue  # dependency references an issue not in issues_meta
            if color[dep] == GRAY:
                # Found a cycle — reconstruct it
                cycle = [dep, node]
                cur = node
                while parent.get(cur) and parent[cur] != dep:
                    cur = parent[cur]
                    cycle.append(cur)
                cycle.reverse()
                return cycle
            if color[dep] == WHITE:
                parent[dep] = node
                result = _dfs(dep)
                if result:
                    return result
        color[node] = BLACK
        return []

    for issue_id in issues_meta:
        if color[issue_id] == WHITE:
            result = _dfs(issue_id)
            if result:
                return result
    return []


# ── Crash-recovery: already-merged PR awareness (ISSUE-052) ─────────

# ISSUE-073 PR-ref shape. This is a ``fullmatch`` WHITELIST, not a sanitizer:
# nothing is stripped or normalized, a ref either matches one of the three
# attested forms or it is refused. Both inputs that reach the probe are
# untrusted text — the Board ``PR:`` field (hand-written, and not always a bare
# ref) and the model-chosen ``ship-merge-decision --pr`` argument — and both
# arrive at ``gh`` as a command argument, where an option-shaped value such as
# ``--repo attacker/evil`` would be re-read as a flag. The digit runs and the
# owner/repo segments are BOUNDED on purpose (never ``\d+`` / unbounded ``+``)
# for the same reason as ``_ROSTER_ID_RE`` below: the pattern runs over text the
# kit does not author, so a pathological cell must simply fail to match rather
# than drive the regex engine over an arbitrarily long run. ``gh``'s
# branch-name ref form is deliberately EXCLUDED — it is unattested in every
# live ``PR:`` value, and admitting it would mean admitting near-arbitrary text.
#
# ISSUE-077: the pattern carries its own anchors, so it means the same under
# ``match`` and ``search`` as under ``fullmatch`` — a second caller cannot
# reopen the injection by picking the wrong method. The classes are spelled
# out in ASCII: ``\d`` and ``\w`` also match every other script's digits and
# letters. An owner or repository made only of dots is not a name.
_PR_REF_RE = re.compile(
    r"\A(?:"
    r"[0-9]{1,9}"
    r"|#[0-9]{1,9}"
    r"|https://github\.com/(?!\.+/)[A-Za-z0-9._-]{1,64}/(?!\.+/)[A-Za-z0-9._-]{1,64}"
    r"/pull/[0-9]{1,9}"
    r")\Z"
)

# How a PR's branch names the issue(s) it is for: the kit cuts
# ``issue/ISSUE-<NNN>-<slug>``, and a PR for two issues is
# ``issue/ISSUE-133-134-specs``. ASCII and bounded, like every pattern here
# that reads text a model wrote.
_ISSUE_BRANCH_RE = re.compile(r"\Aissue/ISSUE-([0-9]{1,9}(?:-[0-9]{1,9}){0,15})(?=-|\Z)")


def pr_is_issues_own(head, issue_id, board_branch="") -> bool:
    """Whether a PR from branch ``head`` is ``issue_id``'s own (ISSUE-077).

    Either the branch names the issue — ``issue/ISSUE-007-…``, which is what
    ``/implement`` cuts — or it is the very branch the Board's ``Branch:``
    records. Both, because neither is enough alone, measured on this
    repository's Board (115 rows with a PR): ``Branch:`` is filled in once
    and 4 rows carry a value their PR was not merged from (a spec-phase
    branch that outlived its phase, a PR shared by two issues, an empty
    field), and 8 rows were merged from a ``chore/`` or shared branch that
    does not name them. Together the two rules accept all 115.

    Nothing here is passed to a command, so the values are compared and
    never shape-checked: a branch name git accepts is a branch name.

    Not told apart: a slug that starts with a number as wide as the id.
    ``issue/ISSUE-012-404-page`` reads as a PR for ISSUE-012 and ISSUE-404,
    exactly as ``issue/ISSUE-133-134-specs`` is one for two issues.
    Counting only the first number refuses the shared PR, and a refusal is
    what blocks a ship.
    """
    if not isinstance(head, str) or not head:
        return False
    if isinstance(board_branch, str):
        # The Board's own legend writes the value in backticks.
        recorded = board_branch.strip().strip("`").strip()
        if recorded and head == recorded:
            return True
    own = _ROSTER_ID_RE.fullmatch(issue_id) if isinstance(issue_id, str) else None
    return bool(own and own.group(1) in _issues_named(head))


def _issues_named(head: str) -> list[str]:
    """The issue numbers a kit branch names: the first, and those after it
    that are written like it. ``issue/ISSUE-133-134-specs`` names two;
    ``issue/ISSUE-070-2026-10-11-retro`` and ``issue/ISSUE-001-2fa`` name
    one, because an id is padded to one width and a date or a count is not.
    """
    named = _ISSUE_BRANCH_RE.match(head)
    if not named:
        return []
    numbers = named.group(1).split("-")
    ids = [numbers[0]]
    for number in numbers[1:]:
        if len(number) != len(numbers[0]):
            break
        ids.append(number)
    return ids


def pr_is_another_issues(head, issue_id, board_branch="") -> bool:
    """Whether ``head`` is positively somebody else's: a branch the kit cut
    for other issue(s), ``issue/ISSUE-002-…``, that is not this issue's own.
    A ``fix/…`` branch names nobody and is not."""
    return (isinstance(head, str) and bool(_ISSUE_BRANCH_RE.match(head))
            and not pr_is_issues_own(head, issue_id, board_branch))

#: Longest echo of a refused value. ``repr`` of a non-printable is 4x or
#: more, so the cut is taken after it.
_ECHO_CHARS = 120


def _echo(value) -> str:
    """A refused value, quoted and cut, for a warning line."""
    text = repr(value)
    if len(text) <= _ECHO_CHARS:
        return text
    return f"{text[:_ECHO_CHARS]}…[{len(text) - _ECHO_CHARS} more]"


def _gh_pr_merge_state(pr_ref, expected_branch=None, *, issue_id=None,
                       timeout=None, runner=None):
    """Whether the issue's own PR is merged: ``"merged"``, ``"open"``,
    ``"other-branch"`` or ``None``.

    Uses ``gh pr view --json state,mergedAt,headRefName -- <ref>``. A PR
    counts as merged when ``state == "MERGED"`` OR a ``mergedAt`` timestamp is
    present, AND it is the issue's own (`pr_is_issues_own`): its branch
    names ``issue_id``, or is the Board ``Branch:`` (``expected_branch``).
    A well-formed ref proves nothing about whose PR it names: ``#93`` is a
    merged PR of this repository and was accepted as the answer for any
    issue that carried it (ISSUE-077). The branch arrives in the same ``gh``
    call, so the binding costs no second one.

    Never ``"merged"`` without the binding:

    - ``"other-branch"`` — the PR is positively somebody else's, merged or
      not: the Board records a ``Branch:`` and the PR is from neither that
      branch nor one that names the issue, or the PR's branch names other
      issue(s). The caller must not merge it: an open one is somebody
      else's work, and ``gh pr merge --delete-branch`` on a merged one
      deletes its branch.
    - ``"unattributed"`` — merged, no ``Branch:`` is known, and the PR's
      branch names nobody (``fix/…``): nothing says whose it is. Also a
      merged PR asked about without naming the issue. (The same PR still
      open is ``"open"``: the ordinary ship of a hand-made row.)

    Not closed: a ``https://github.com/<other>/<repo>/pull/N`` ref. The
    branch name carries no owner, so a merged PR in another repository from
    a branch of the right name is accepted.

    Degrades to ``None`` — never raises — on an empty ref, a missing or
    unauthenticated ``gh``, a non-zero exit, a timeout, unparseable JSON, or
    a merged answer that does not say which branch it is from. Offline-safe:
    the probe is timeout-guarded (see ``GH_MERGE_PROBE_TIMEOUT``).

    Only three ref forms are accepted (ISSUE-073): ``123``, ``#123``, and
    ``https://github.com/<owner>/<repo>/pull/123``. A non-conforming or
    option-shaped ref is refused before ``gh`` is invoked.

    ``runner`` (defaults to ``subprocess.run``) is injectable for testing.
    """
    if not pr_ref:
        return None
    if not isinstance(pr_ref, str) or not _PR_REF_RE.fullmatch(pr_ref):
        print(
            f"Warning: refusing PR ref {_echo(pr_ref)} read from the issues.md `PR:` "
            "field (or `ship-merge-decision --pr`) — not one of the accepted forms "
            "`123`, `#123`, `https://github.com/<owner>/<repo>/pull/123`; "
            "falling back to phase-only decision",
            file=sys.stderr,
        )
        return None
    runner = runner or subprocess.run
    if timeout is None:
        timeout = GH_MERGE_PROBE_TIMEOUT
    try:
        proc = runner(
            ["gh", "pr", "view", "--json", "state,mergedAt,headRefName", "--", pr_ref],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        print(
            f"Warning: gh merge-state probe failed for {pr_ref}: {exc}; "
            "falling back to phase-only decision",
            file=sys.stderr,
        )
        return None
    if proc.returncode != 0:
        print(
            f"Warning: `gh pr view` exited {proc.returncode} for {pr_ref}: "
            f"{proc.stderr.strip()}; falling back to phase-only decision",
            file=sys.stderr,
        )
        return None
    try:
        data = json.loads(proc.stdout)
    except (ValueError, TypeError) as exc:
        print(
            f"Warning: `gh pr view` returned unparseable JSON for {pr_ref}: {exc}; "
            "falling back to phase-only decision",
            file=sys.stderr,
        )
        return None
    if not isinstance(data, dict):
        # Valid JSON that is not an object (null / list / scalar) — treat as
        # indeterminate rather than raising, so AC3's "never crashes" holds.
        print(
            f"Warning: `gh pr view` JSON for {pr_ref} was not an object; "
            "falling back to phase-only decision",
            file=sys.stderr,
        )
        return None
    state = str(data.get("state") or "").upper()
    merged = state == "MERGED" or bool(data.get("mergedAt"))
    # The binding sits BEFORE the only `return "merged"`: whose PR this is
    # decides whether its being merged means anything for the issue.
    head = data.get("headRefName")
    if not isinstance(head, str) or not head:
        if not merged:
            return "open"
        print(
            f"Warning: `gh pr view` did not say which branch PR {pr_ref} is "
            "from, so it cannot be attributed to the issue; falling back to "
            "phase-only decision",
            file=sys.stderr,
        )
        return None
    if pr_is_issues_own(head, issue_id, expected_branch):
        return "merged" if merged else "open"
    # "Somebody else's" needs a somebody: with no issue named (the old call
    # form, a mistyped `--issue`) a kit branch contradicts nothing.
    another = bool(issue_id) and pr_is_another_issues(head, issue_id)
    if not expected_branch and not another:
        if not merged:
            # A row nobody gave a branch, and a `fix/…` PR: the ordinary
            # hand-made ship. Nothing contradicts it.
            return "open"
        print(
            f"Warning: PR {pr_ref} is merged, from branch {_echo(head)}, which "
            f"does not name the issue ({_echo(issue_id or '')}), and no "
            "`Branch:` is known for it — nothing says whose PR it is; "
            "falling back to phase-only decision",
            file=sys.stderr,
        )
        return "unattributed"
    print(
        f"Warning: PR {pr_ref} is from branch {_echo(head)}; the issue's "
        f"`Branch:` is {_echo(expected_branch or '')} — not this issue's PR; "
        "falling back to phase-only decision",
        file=sys.stderr,
    )
    return "other-branch"


def classify_ship_ready(ship_ready, issues_meta, *, merge_state_fn=None):
    """Split reviewed/ship-ready issues into ``(finalize_ready, ship_ready)``.

    An issue whose PR is already MERGED (a crash between the squash-merge and the
    post-merge smoke checkpoint) goes to ``finalize_ready`` — only smoke +
    registry remain, and no re-merge must be attempted. Un-merged or indeterminate
    (``gh`` error / no PR ref / a PR that is not the issue's own) issues stay in
    ``ship_ready`` (phase-only fallback). Order is preserved and the probe is
    cached per (PR ref, issue): the verdict depends on both, so two issues
    that share a ref do not share an answer.
    """
    finalize_ready: list[str] = []
    still_ship: list[str] = []
    cache: dict[tuple, str | None] = {}
    for issue_id in ship_ready:
        meta = issues_meta.get(issue_id, {})
        pr_ref = meta.get("pr", "")
        if not pr_ref:
            # No PR recorded — cannot probe; leave it on the normal ship path.
            still_ship.append(issue_id)
            continue
        branch = meta.get("branch", "")
        # An injected double answers for the ref alone, so it is asked once
        # per ref, as it always was.
        key = pr_ref if merge_state_fn else (pr_ref, issue_id)
        if key not in cache:
            cache[key] = (merge_state_fn(pr_ref) if merge_state_fn
                          else _gh_pr_merge_state(pr_ref, expected_branch=branch,
                                                  issue_id=issue_id))
        if cache[key] == "merged":
            finalize_ready.append(issue_id)
        else:
            still_ship.append(issue_id)
    return finalize_ready, still_ship


def ship_merge_decision(pr_ref, expected_branch=None, *, issue_id=None,
                        merge_state_fn=None):
    """Idempotent ship-merge decision (ISSUE-052 crash-recovery safety net).

    Returns ``{"action": "skip"|"merge"|"stop", "reason": str}``. ``"skip"``
    when the PR is merged AND is the issue's own (ISSUE-077) — the ship
    executor then proceeds straight to smoke + registry without a second
    merge. ``"stop"`` when the PR is somebody else's, or is merged and
    cannot be tied to the issue: merging it is not the answer either
    (``gh pr merge --delete-branch`` on a merged PR deletes its branch).
    ``"merge"`` otherwise, INCLUDING every case where ``gh`` gave no answer
    (let the real ``gh pr merge`` surface any failure). This guard is the safety net even if the queue's
    classification is stale.
    """
    state = (merge_state_fn(pr_ref) if merge_state_fn
             else _gh_pr_merge_state(pr_ref, expected_branch=expected_branch,
                                     issue_id=issue_id))
    # ``reason`` is read by a model as rationale. A value the whitelist
    # refused is not a PR, and is not shown as one.
    known = isinstance(pr_ref, str) and bool(_PR_REF_RE.fullmatch(pr_ref))
    if state == "merged":
        return {
            "action": "skip",
            "reason": (
                f"PR {pr_ref} is already merged — skip merge, proceed to "
                "smoke + registry finalization"
            ),
        }
    if not known:
        return {
            "action": "merge",
            "reason": "the PR reference given was refused (not a PR number or "
                      "URL) — perform the merge",
        }
    if state == "other-branch":
        return {
            "action": "stop",
            "reason": f"PR {pr_ref} is another issue's: its branch is "
                      "neither this issue's `Branch:` nor one that names this "
                      "issue — do not merge it, and do not finalize the issue",
        }
    if state == "unattributed":
        return {
            "action": "stop",
            "reason": f"PR {pr_ref} is already merged, its branch does not "
                      "name this issue, and no `Branch:` is known for the "
                      "issue — nothing says it is this issue's. Do not merge "
                      "it and do not finalize the issue; a person has to "
                      "confirm whose pull request it is and record the "
                      "issue's `Branch:`",
        }
    if state == "open":
        return {
            "action": "merge",
            "reason": f"PR {pr_ref} not merged (state=open) — perform the merge",
        }
    return {
        "action": "merge",
        "reason": f"the merge state of PR {pr_ref} could not be determined — "
                  "perform the merge",
    }


# ── Queue computation ───────────────────────────────────────────────

# ISSUE-068 roster-ID shape. The digit run is BOUNDED on purpose: CPython 3.11+
# caps str→int conversion at ``sys.int_max_str_digits`` (4300), so an unbounded
# ``\d+`` fed to ``int()`` turns a pathological Board/roster cell into an
# uncaught ValueError — i.e. a traceback instead of JSON from the script that
# drives the sprint loop. A cell wider than the bound simply does not match and
# is ignored (no watermark contribution, not a candidate).
#
# ``[0-9]`` and NOT ``\d`` (review fix, ISSUE-069): for ``str`` patterns Python's
# ``\d`` matches every Unicode decimal-digit (category Nd), and ``int()`` accepts
# them, so ``ISSUE-０５５`` (fullwidth) and ``ISSUE-٠١١`` (Arabic-Indic) were
# honoured as canonical ids. AC-7 requires a CANONICAL-id fullmatch, and a
# validator over untrusted workspace input must not accept a spelling no
# generator in this repo emits.
_ROSTER_ID_RE = re.compile(r"ISSUE-([0-9]{1,9})")

#: ISSUE-127: the terminal phases, for REPORTING only. Dependency resolution
#: keeps the EXACT match ISSUE-068 gave it on purpose — see `_phase_head`.
_TERMINAL_PHASES = frozenset({"shipped"})

#: The leading word of a `Phase` cell, with decoration removed.
#: `[^a-z0-9]*` rather than `strip(_SPRINT_VALUE_DECORATION)` because the
#: round-3 review measured `✅ shipped` defeating the decoration set — the
#: writer is an LLM and the set cannot enumerate every ornament it reaches for.
#: Leading non-alphanumerics are never part of a phase name, so skipping them
#: all is both wider and simpler than a character allowlist.
_PHASE_HEAD_RE = re.compile(r"[^a-z0-9]*([a-z0-9]+)")

# Board ``Status`` comparisons below are deliberately EXACT, not prefix matches.
# Real issues.md entries do annotate the field (this repo carries
# ``drop (superseded by ISSUE-033, 2026-07-16)``), and tolerating the annotation
# looks like a robustness win — but both comparisons gate autonomous dispatch,
# and an annotation is usually written to say the opposite of its keyword:
# ``backlog (blocked — do NOT auto-dispatch)`` would be admitted, and
# ``done (security sign-off still pending)`` would resolve a dependency that is
# not actually met. Exact matching fails CLOSED in both directions, which is the
# safe side for an admission filter and a dependency gate. The excluded-by-
# annotation cases are pinned by TestAnnotatedBoardStatusFailsClosed.

# ── Roster watermark pin (ISSUE-069) ────────────────────────────────

# The ONLY accepted spelling of the sprint_state ``## Meta`` field that holds the
# sprint-start boundary. Acceptance is exact (see parse_roster_watermark).
_WATERMARK_CANONICAL_NAME = "- Roster-Watermark"

# Detection is deliberately BROAD — an occurrence-whitelist, not a phrasing
# blacklist: line-anchored, case-insensitive, and tolerant of every bullet
# marker, indentation and emphasis form the line could carry. A field-shaped line
# the detector MISSES is the worst outcome available: it is honoured-by-OMISSION,
# because `watermark_present` goes False, which (a) re-opens the above-boundary
# dispatch gate in `cmd_next_action` and (b) makes the engine affirmatively
# report `[roster-watermark: absent from ## Meta]` about a field that is plainly
# there. Decoration and indentation are therefore DETECTED and then rejected as
# non-canonical by the `_WATERMARK_CANONICAL_NAME` check — being found-then-
# refused is the whole point, because it fails closed and announces.
#
# Review fix (ISSUE-069): the previous pattern enumerated only `[-*]` as bullet
# markers and only `[ \t]` as whitespace, so eleven field-shaped lines slipped
# past it — `+` (CommonMark's third bullet marker), NBSP/ZWSP indentation,
# `_emphasis_`, `~~strike~~`, `***triple***`, and blockquoted `> - `. Each
# rendered identically to the canonical line and each silently re-opened
# dispatch; a single byte (`-` → `+`) turned `DONE`/`targets: []` into a
# `PIPELINE` on three out-of-scope issues. The duplicate guard inherited the same
# blind spot, so a canonical field plus a `+`-bulleted second copy counted as ONE
# hit and honoured the first — the exact silent loosening the duplicate rule
# exists to stop.
#
# Folding the leading run into ONE character class also removes the adjacent
# greedy quantifiers (`[ \t]*` … `[ \t]*` around an optional atom) that made the
# old pattern backtrack quadratically: a line of 80k spaces took 66s, and this
# scan runs over untrusted workspace input on every iteration of the sprint loop
# with no timeout wrapper. The class form is linear.
_WATERMARK_FIELD_RE = re.compile(
    r"^[\s\u00a0\u200b>+*\-_~`]*roster-watermark[*_~`\s\u00a0]*:",
    re.IGNORECASE,
)

# `str.splitlines()` also breaks on VT, FF, FS, GS, RS, NEL, LS and PS, none of
# which `Path.read_text`'s universal-newline translation normalizes. That let a
# whole field declaration — or even a `## Meta` heading — be smuggled INSIDE a
# physical `\n`-delimited line, where this parser saw and honoured it but `grep`,
# a line-based linter and a human reading the file could not find it. Detection
# stays broad (the smuggled field IS found, so the gate closes), and acceptance
# refuses it: a document whose line structure is ambiguous does not get to pin
# the boundary. No generator in this repo emits these characters.
_AMBIGUOUS_LINE_SEPARATORS = (
    "\x0b\x0c\x1c\x1d\x1e\u0085\u2028\u2029"
)

# Board ids are compared against the pinned value as a range check, and
# `board_max` is a `max()` over ids read from `issues.md` — also untrusted. One
# inert `### ISSUE-999999999:` heading would otherwise raise the ceiling far
# enough to make any forged boundary "in range", silencing the whole control.
# Real ids in this repo are 3 digits; 4 leaves generous headroom.
_MAX_PLAUSIBLE_BOARD_ID = 9999


def _meta_section_bounds(lines: list[str]) -> tuple[int, int]:
    """Half-open ``[start, end)`` line range of the ``## Meta`` section body.

    The terminating condition is copied from the structure of ``## Meta``
    ITSELF, not from any other scan in this module: ``## Meta`` is a
    bullet-list section, and a markdown section of that shape ends at its next
    SIBLING heading (``## `` → EOF). So an h3 sub-heading does not close it —
    an h3 nested inside ``## Meta`` is still ``## Meta`` — while a stray paste
    under a sibling ``## `` heading is correctly outside it. ``(0, 0)`` — an
    empty range — when there is no ``## Meta`` heading at all, which makes
    every field line "outside ## Meta" and therefore refused (fail-closed).

    Deliberately NOT the same terminator ``parse_sprint_table`` uses. That scan
    reads a GFM *table*, whose structure ends it at the first line that is not a
    table row (blank line, prose, or a heading of ANY level — ISSUE-076). Two
    different markdown constructs, so two different terminators, each taken from
    the construct it parses. Do not "unify" them.
    """
    headings = _meta_heading_lines(lines)
    if not headings:
        return 0, 0
    start = headings[0]
    fenced = _meta_fenced(lines)
    for end in range(start + 1, len(lines)):
        # A `## ` line inside a fence is an example, not a sibling heading:
        # it neither opens the section nor closes it (ISSUE-080).
        if not fenced[end] and lines[end].startswith("## "):
            return start + 1, end
    return start + 1, len(lines)


#: The parser's reason when a field line sits outside the located section.
_OUTSIDE_META_DETAIL = "field is outside the ## Meta section"


def _meta_heading_lines(lines: list[str]) -> list[int]:
    """Indexes of the ``## Meta`` heading lines that are NOT inside a code
    fence (ISSUE-080).

    `agents/team-lead.md` teaches the section with a fenced ``## Meta``
    example. While the locator was fence-blind, a copy of that example
    pasted above the live section WAS the section: its
    ``- Roster-Watermark:`` line supplied the boundary. Fences are found
    with `_meta_fenced`; the heading test itself is the raw line, so nothing
    else about what counts as the heading moves.
    """
    fenced = _meta_fenced(lines)
    # ``rstrip()`` (review fix): ``parse_sprint_table``'s heading match is
    # ``r"## Issue Progress\s*\n"``, i.e. it tolerates trailing whitespace.
    # An exact ``==`` here was stricter than that oracle, so a cosmetic
    # trailing space on the heading moved every field line "outside
    # ## Meta" and cost the sprint its pin on every run (announced, and the
    # gate stays closed — degradation, not unsafety, but needless).
    return [index for index, line in enumerate(lines)
            if not fenced[index] and line.rstrip() == "## Meta"]


def meta_structure_problem(sprint_text: str) -> tuple[str, str] | None:
    """``(detail, remedy)`` when the document does not have ONE readable
    ``## Meta`` section, else ``None`` (ISSUE-080).

    Three ways a reader and this parser can disagree about where ``## Meta``
    is, each of which made "the boundary is absent" or "the boundary is X" a
    statement about a section nobody could point at:

    - a line separator `str.splitlines()` breaks on and a line-based reader
      does not (`_AMBIGUOUS_LINE_SEPARATORS`);
    - no ``## Meta`` heading, or more than one (first-match-wins let a stale
      first block answer for the live one);
    - a ``## `` line inside a fence within the section, which a reader
      takes for the section's end.

    ``remedy`` is advice an agent will act on, so each is the edit that
    removes THAT cause and none adds a field line.
    """
    text = sprint_text or ""
    found = [sep for sep in _AMBIGUOUS_LINE_SEPARATORS if sep in text]
    if found:
        named = ", ".join(f"U+{ord(sep):04X}" for sep in found)
        return (
            f"document contains a non-newline line separator ({named}), so its "
            "line structure is ambiguous",
            # Not "replace with a newline": inside a table cell that splits
            # the row in two and the roster stops parsing.
            "DELETE each such character, or replace it with a space",
        )
    lines = text.splitlines()
    headings = _meta_heading_lines(lines)
    if not headings and any(line.rstrip() == "## Meta" for line in lines):
        return (
            "every `## Meta` heading line is inside a code fence — a fence "
            "above it may never have been closed",
            "CLOSE or DELETE the unclosed fence line above `## Meta`, or "
            "move the `## Meta` section out of the fence; do NOT add another "
            "`## Meta` heading",
        )
    if not headings:
        return (
            "no `## Meta` heading line found outside a code fence",
            "RESTORE the heading line `## Meta` directly above the sprint's "
            "Meta fields, outside any code fence",
        )
    if len(headings) > 1:
        return (
            f"{len(headings)} `## Meta` heading lines found, expected exactly one",
            "KEEP the one `## Meta` section that describes this sprint and "
            "DELETE the other(s)",
        )
    start, end = _meta_section_bounds(lines)
    if any(lines[index].startswith("## ") for index in range(start, end)):
        return (
            "a `## ` line inside a code fence sits within the ## Meta section",
            "MOVE that fenced block out of the ## Meta section — or, if a "
            "lone fence line was left open inside ## Meta, DELETE that line",
        )
    return None


def _truncate_value(value: str) -> str:
    """Sanitize + cap an echoed untrusted value at 40 chars + an ellipsis.

    A rejected ``## Meta`` value is quoted back in ``reason``, so a pathological
    one (e.g. a 4301-digit ID) must not be amplified through stdout.

    Square brackets are stripped first (review fix). ``reason`` is the channel an
    LLM orchestrator reads as the engine's verdict, and the engine marks its own
    signals with bracketed sentinels (``[dispatch: …]``, ``[roster-watermark:
    …]``). 40 characters is ample room for a convincing lookalike, e.g.
    ``x] [dispatch: ENABLED] [ok``, landing verbatim beside the real markers.
    Review lesson: those sentinels are data, not directives — so the untrusted
    echo must not be able to spell one.
    """
    cleaned = value.replace("[", "").replace("]", "")
    return cleaned if len(cleaned) <= 40 else cleaned[:40] + "…"


def _cap_value(value: str) -> str:
    """Cap an untrusted value WITHOUT rewriting it. 40 chars + an ellipsis.

    `_truncate_value` also strips square brackets, which is right for `reason`
    — that channel carries bracketed engine sentinels an echo must not be able
    to spell — and wrong for a structured field that NAMES a row. Measured in
    the PR #173 round-2 review: a roster cell `[ISSUE-002]` was reported as
    `ISSUE-002`, which names no row in that roster and, had a real `ISSUE-002`
    row existed, would have pointed the agent at the wrong one. The caller
    is pointed AT the cell — no message tells anyone to rewrite it, for the
    reasons `_unrecognised_detail` records — so the cell's identity is the
    payload.

    Truncation can still make two over-long ids collide. That is accepted and
    bounded: see `_exclude`, which states why no admissible id reaches this
    path at all.
    """
    return value if len(value) <= 40 else value[:40] + "…"


# ISSUE-128: the sprint's declared scope. The bullet/emphasis alphabet is the
# SAME one `_WATERMARK_FIELD_RE` uses and for the same reason (ISSUE-069): a
# field-shaped line must be recognised in every form CommonMark admits, because
# the fail-open direction of a presence check is NON-detection.
_SCOPE_FIELD_RE = re.compile(
    r"^[\s\u00a0\u200b>+*\-_~`]*scope[*_~`\s\u00a0]*:",
    re.IGNORECASE,
)


def parse_sprint_scope(sprint_text: str) -> tuple[str | None, str | None, bool]:
    """Read the sprint's declared scope from sprint_state's ``## Meta``.

    Returns ``(scope, note, present)``, mirroring `parse_roster_watermark`'s
    three-way shape so the two cannot drift into different idioms:
      * ``scope`` — the text after the colon when exactly one usable field was
        found, else ``None``.
      * ``note`` — ``None`` when absent or accepted; a short reason when a field
        was found but could not be used (empty, or duplicated).
      * ``present`` — whether a field-shaped line exists in ``## Meta`` at all.

    **This function never causes a refusal, and that bound is measured.** Four
    of the twelve archived sprints carry no ``Scope:`` at all — `iter8`,
    `sprint2`, `sprint2-final`, `spec055` — and all four completed 100% of
    their rosters. Refusing an absent scope would have blocked work that
    succeeded, which this project's governing rule never licenses. The caller
    reports; it does not gate.

    **The field is ONE physical line**, however long. Measured on the live
    record: 554 characters on a single line. A continuation convention is
    deliberately NOT invented here — an unstated answer is what lets a long
    scope half-parse, so the answer is stated and pinned instead.

    Scope-OUT, kept explicit because conflating them turns a presence check
    into a content gate: this does not validate what the scope SAYS, and does
    not compare it to the roster. That is ISSUE-129's job.

    **Known cost, accepted — fence blindness.** `_meta_section_bounds` ignores
    a fenced ``## Meta`` HEADING (ISSUE-080), but a field line is still read
    wherever it sits inside the located section, so a FENCED example inside
    the live ``## Meta`` parses as a real declaration: measured, a fenced ``- Scope: illustration
    only`` returns ``('illustration only', None, True)``, and a fenced example
    alongside a real field returns the duplicate refusal. Stated here because
    `parse_roster_watermark` states its own version of this and a residual that
    only one of two sibling parsers discloses is a residual nobody reads. It is
    tolerable HERE specifically because this field is report-only: a wrong scope
    misleads a reader, where a wrong boundary would mis-gate dispatch.
    """
    lines = sprint_text.splitlines()
    start, end = _meta_section_bounds(lines)
    hits = [
        lines[i] for i in range(start, end)
        if _SCOPE_FIELD_RE.match(lines[i])
    ]
    if not hits:
        return (None, None, False)

    # The same refusal `parse_roster_watermark` makes, and omitting it was a
    # divergence rather than a simplification: `str.splitlines()` breaks on
    # separators a line-based reader does not, so a `Scope:` smuggled inside a
    # physical line is parsed here and invisible to `grep`. Measured: the
    # engine read a forged value that `grep -n '^- Scope:'` could not find.
    # A declaration only this parser can see is not one an operator can audit.
    if any(sep in sprint_text for sep in _AMBIGUOUS_LINE_SEPARATORS):
        return (None, (
            "document contains a non-newline Unicode line separator, so a Scope "
            "line here is not visible to a line-based reader"
        ), True)

    if len(hits) > 1:
        # Same rule as the watermark field: a duplicate is refused rather than
        # resolved, because `json`-style last-wins and a first-wins scan
        # disagree and either choice is a silent pick.
        return (None, f"{len(hits)} Scope field lines found, expected exactly one", True)
    # No `":" in hits[0]` guard: `_SCOPE_FIELD_RE` terminates in a colon, so a
    # match cannot lack one. The guard an earlier revision had was dead code.
    value = hits[0].split(":", 1)[1].strip()
    if not value:
        return (None, "Scope field is empty", True)
    return (value, None, True)


def parse_roster_watermark(
    sprint_text: str,
    issues_meta: dict[str, dict],
) -> tuple[int | None, str | None, bool]:
    """Read the sprint-start roster boundary pinned in sprint_state's ``## Meta``.

    Returns ``(num, rejection_detail, present)``:
      * ``num`` — the pinned boundary when a canonical field passed every
        validation, else ``None`` (the caller then falls back to the ISSUE-068
        max-rostered-ID derivation).
      * ``rejection_detail`` — ``None`` when the field is absent or accepted; a
        short human-readable reason when it was found and refused.
      * ``present`` — ``True`` when a field-shaped line exists ANYWHERE in the
        document, accepted or not. The dispatch gate in ``cmd_next_action`` keys
        on this rather than on acceptance, so "we found a boundary declaration
        and refused it" stays distinguishable from "there is none".

    ``## Meta`` is workspace-writable state every phase executor rewrites, i.e.
    untrusted input this script reads back and acts on: detection is broad,
    acceptance is narrow, and everything in between falls back with the reason
    named in the output. Occurrence counting is deliberately FENCE-BLIND — a copy
    inside a code fence still counts as a duplicate — and the reason is that the
    two rules do NOT degrade alike, so this is a safety choice rather than a
    simplicity one. Fence-AWARE counting would discard the fenced copy and
    HONOUR the remaining one, which hands an attacker (or a careless rewrite) a
    silent loosening: wrap the real field in a fence, add your own beside it, and
    exactly one "real" field remains — yours, accepted, with nothing in `reason`
    to say so. Fence-BLIND counting sees two declarations, refuses both, and
    announces. Refusing is the fail-closed direction, so it wins; it also cannot
    be defeated by wrapping a second field in backticks. Known cost, accepted: a
    field line that exists ONLY inside a fence (a doc example under ``## Meta``
    with no real field anywhere) is read as a real declaration. That direction is
    announced — ``reason`` names the boundary it pinned — and the dispatch gate
    closes either way, so it costs precision, never restraint.

    Never raises: every step is total for a ``str``/``dict`` pair, and both digit
    runs handed to ``int()`` are bounded by ``_ROSTER_ID_RE``.
    """
    text = sprint_text or ""
    # `splitlines()` is deliberate here, NOT `split("\n")`: it also breaks on the
    # separators in `_AMBIGUOUS_LINE_SEPARATORS`, which is what lets this scan
    # FIND a field smuggled inside a physical line. Finding it is what closes the
    # dispatch gate; the acceptance check below is what refuses to honour it.
    lines = text.splitlines()
    hits = [
        (index, line)
        for index, line in enumerate(lines)
        if _WATERMARK_FIELD_RE.match(line)
    ]
    if not hits:
        return None, None, False
    if len(hits) > 1:
        return None, f"{len(hits)} field lines found, expected exactly one", True

    # A field was found, so the gate is already closed from here on. Refuse to
    # HONOUR it if the document's line structure is ambiguous: a declaration that
    # only this parser can see is not a declaration an operator can audit.
    if any(sep in text for sep in _AMBIGUOUS_LINE_SEPARATORS):
        return None, (
            "document contains a non-newline Unicode line separator, so a field "
            "line here is not visible to a line-based reader"
        ), True

    index, line = hits[0]
    meta_start, meta_end = _meta_section_bounds(lines)
    if not meta_start <= index < meta_end:
        return None, _OUTSIDE_META_DETAIL, True

    name, _, raw_value = line.partition(":")
    if name != _WATERMARK_CANONICAL_NAME:
        return None, (
            f"non-canonical field line, expected "
            f"'{_WATERMARK_CANONICAL_NAME}: ISSUE-NNN'"
        ), True

    value = raw_value.strip()
    match = _ROSTER_ID_RE.fullmatch(value)
    if not match:
        return None, (
            f"value {_truncate_value(value)!r} is not a canonical "
            "ISSUE-<digits> id"
        ), True
    num = int(match.group(1))

    # Lower end of the range (review fix): AC-7 names "out of the live ID range",
    # and a range has two ends — the upper bound alone let ``ISSUE-000`` through.
    # Canonical issue ids start at 001, and a boundary below every real id is the
    # mirror failure of one above every real id: instead of silencing the control
    # it maximally OPENS it (the whole Board backlog lands in
    # ``unrostered``/``stranded``, and with the opt-in set it becomes a Board-wide
    # dispatcher). Checked before the Board scan because it needs no Board at all.
    if num < 1:
        return None, (
            f"ISSUE-{num:03d} is below the lowest possible Board id ISSUE-001"
        ), True

    # Range sanity against the LIVE Board: a boundary above every real ID
    # silences the whole control while looking perfectly well-formed. Skipped
    # when no Board key is parseable, so an unrelated issues.md problem cannot
    # cost the sprint its pinned boundary. The bound on `_ROSTER_ID_RE` is
    # load-bearing on this scan too — an overlong Board heading reaching `int()`
    # is the same CPython 4300-digit crash via a different input file.
    #
    # The ceiling is clamped to `_MAX_PLAUSIBLE_BOARD_ID` (review fix): `issues.md`
    # is untrusted too, so without a clamp a single inert
    # `### ISSUE-999999999:` heading raised `board_max` high enough to make any
    # forged boundary "in range" — and a boundary above every real id silences the
    # whole control, which is precisely what this guard exists to stop. Ids beyond
    # the clamp are ignored for ceiling purposes rather than failing the check, so
    # one implausible heading cannot cost the sprint its pin either.
    board_nums = [
        int(board_match.group(1))
        for board_match in (_ROSTER_ID_RE.fullmatch(key) for key in issues_meta)
        if board_match
    ]
    plausible = [n for n in board_nums if n <= _MAX_PLAUSIBLE_BOARD_ID]
    if plausible:
        board_max = max(plausible)
        if num > board_max:
            return None, (
                f"ISSUE-{num:03d} is above the highest Board id "
                f"ISSUE-{board_max:03d}"
            ), True

    return num, None, True


# ── Roster boundary enforcement (ISSUE-078) ─────────────────────────
#
# ISSUE-069 gates above-boundary autonomous dispatch on field PRESENCE, so every
# CORRUPTED form of the field fails closed. The ABSENT state is a deliberate
# fail-OPEN (AC-6, backward compatibility): with no field, above-boundary Board
# issues are auto-TARGETED and driven through implement → review → `gh pr merge`.
# Deleting one line from a file every phase executor rewrites therefore re-opens
# autonomous dispatch of out-of-scope work, and until this issue the only thing
# preventing it was model-followed prose in `skills/sprint/SKILL.md.tmpl` step 4d.
#
# The carrier is `validate`, not `next-action`, because of POSITION rather than
# presence. Within one sprint iteration `next-action` runs at step 4b — BEFORE
# the team-lead rewrites `docs/sprint_state.md` at 4d — and `validate` runs at 4f,
# AFTER it. The rewrite IS the mutation that can drop the field, so only the 4f
# leg sits between that mutation and the next dispatch decision (4b of iteration
# N+1): a field dropped by iteration N's rewrite is refused at 4f of iteration N,
# before anything is dispatched on it. A check inside `next-action` would be
# positioned upstream of the mutation it guards. `validate` also never calls
# `detect_circular_deps`, so this refusal stays reachable even when an `issues.md`
# cycle makes `cmd_next_action` return early.

#: `validate`'s refusal exit class. Deliberately NOT the transition-failure exit
#: (1): `stuck` is empty on a boundary refusal, so reusing exit 1 would send the
#: loop looking for a target to retry instead of restoring the field.
ROSTER_BOUNDARY_EXIT = 3

# Detection is deliberately BROAD: a MISSED running status is the fail-OPEN
# direction — the boundary check never arms, and a sprint that lost its scope
# boundary is confirmed as healthy. Acceptance of the BOUNDARY stays narrow
# (`parse_roster_watermark`); only the arming predicate is broad.
#
# ISSUE-080 widened both halves, after measuring 18 line and value shapes an
# operator reads as "running" and this predicate read as not: an ordered-list
# bullet (`1. Status:`), a bracketed name (`- [Status]:`), the names `Sprint
# Status` / `Sprint-Status` / `State`, and a value in quotes, brackets or
# behind an invisible character. The writer is an LLM, so the shape is "a
# status NAME with nothing but non-letters before it", not a list of bullets:
#
#   leading run   any non-letters (digits and punctuation included), except
#                 `|` and `#` — a table row and a heading are not fields;
#   the name      `status` or `state`, optionally after `sprint`;
#   up to `:`     non-letters again.
#
# Letters are what keep it line-anchored: prose (`The sprint Status: running
# right now`) and a near-miss name (`- Statuses:`) still do not match.
#
# LINEAR on purpose — this runs over untrusted workspace input with no timeout
# wrapper (a line of 80k spaces took 66s under an older nested form, see
# `_WATERMARK_FIELD_RE`). Each starred run is one character class, and the two
# runs are separated by a literal that neither class can match.
_SPRINT_STATUS_FIELD_RE = re.compile(
    r"^(?:(?![|#])[\W\d_])*(?:sprint[\W_]{0,3})?(?:status|state)(?:(?![:|])[\W_])*:",
    re.IGNORECASE,
)

#: The ISSUE-078 shape, read document-wide: a plain `Status:` bullet.
_SPRINT_STATUS_PLAIN_RE = re.compile(
    r"^[\s\u00a0\u200b>+*\-_~`]*status[*_~`\s\u00a0]*:", re.IGNORECASE
)


def _alnum_core(value: str) -> str:
    """``value`` lowercased, without the non-alphanumerics at either end.
    Index loops, not a regex: a trailing-run pattern is quadratic on a long
    run that does not reach the end."""
    start, end = 0, len(value)
    while start < end and not value[start].isalnum():
        start += 1
    while end > start and not value[end - 1].isalnum():
        end -= 1
    return value[start:end].lower()


#: The values that mean "a sprint exists and nothing is being dispatched", so
#: no boundary is load-bearing. EXPLICIT (ISSUE-080): the predicate used to be
#: "running, or else not running", which made every value it did not know —
#: `active`, `in progress`, `dispatching` — a confident `not-running`.
_SPRINT_TERMINAL_VALUES = frozenset({
    "planning", "paused", "complete", "completed", "done", "aborted", "cancelled",
})

#: No longer read here — the value is taken by its leading word, as
#: `_phase_head` does. Kept because that function's notes cite it by name.
_SPRINT_VALUE_DECORATION = " \t*_~`\u00a0\u200b"

#: `sprint_status` reasons a caller branches on.
_NO_STATUS_DETAIL = "no Status field found"
_STATUS_OUTSIDE_PREFIX = "the only Status line"

#: `sprint_status` results.
SPRINT_RUNNING, SPRINT_TERMINAL, SPRINT_UNKNOWN = "running", "terminal", "unknown"


def sprint_status(sprint_text: str, *, meta_only: bool = False) -> tuple[str, str | None]:
    """``(kind, why)`` — what sprint_state says the sprint is doing, read
    ANYWHERE in the document.

    - ``running`` — some ``Status`` line's value is ``running``. ANY such line
      arms the check: a duplicated or edited block must not be able to disarm
      it by adding a second line.
    - ``terminal`` — ``## Meta`` has ``Status`` lines and the whole value of
      every one is a word from `_SPRINT_TERMINAL_VALUES`.
    - ``unknown`` — a ``Status`` value this check does not recognise, or no
      ``Status`` line at all. ``why`` says which, with the value bounded by
      `_truncate_value`. Nothing was established, and the caller says so
      instead of reporting ``not-running``.

    ``running`` is read by the value's LEADING WORD, skipping everything that
    is not a letter or digit before it (`_PHASE_HEAD_RE`, the concession this module
    already made for the ``Phase`` cell): ``**running**``, ``"running"``,
    ``[running]``, ``<running>`` and a value behind U+200E / U+2060 / U+FEFF /
    U+3000 are all ``running``, and ``not running``, ``runnings`` and
    ``2 of 5 running`` are not.

    DOCUMENT-WIDE, deliberately NOT co-scoped with the boundary FIELD (ISSUE-078
    review). The field's acceptance is ``## Meta``-scoped and fails CLOSED when
    the window moves; a status scoped the same way failed OPEN, and both
    failures come from the same rewrite of the same block.

    ``meta_only`` reads nothing outside ``## Meta`` (ISSUE-189). Arming is
    document-wide so that a stray ``Status: running`` can only make the
    boundary check run; the sprint loop's decision to STOP is the other
    direction, and a ``Status: running`` in somebody's notes must not
    outvote the ``paused`` a person wrote in ``## Meta``.

    Never raises; total for any ``str``.
    """
    terminal = False
    unrecognised: str | None = None
    lines = (sprint_text or "").splitlines()
    meta_start, meta_end = _meta_section_bounds(lines)
    no_meta = meta_start == meta_end
    outside: str | None = None
    for index, line in enumerate(lines):
        in_meta = meta_start <= index < meta_end
        if meta_only and not in_meta:
            continue
        # The broad shapes are a field's shapes, so they are read where the
        # fields are. Outside `## Meta` a notes line such as `**State:** PR
        # stays a draft` or `- 12:00 state: running review` is prose, and
        # only the plain `Status:` shape ISSUE-078 made document-wide is read.
        # With NO section located there is no "inside" to read them in, so
        # the broad shapes are read everywhere — still only to arm.
        field = (_SPRINT_STATUS_FIELD_RE if in_meta or no_meta
                 else _SPRINT_STATUS_PLAIN_RE).match(line)
        if not field:
            continue
        value = line[field.end():]
        head = _PHASE_HEAD_RE.match(value.lower())
        if head and head.group(1) == "running":
            return SPRINT_RUNNING, None
        if not in_meta:
            # Out of the section a line can ARM the check and nothing else:
            # it neither certifies the sprint finished nor makes it unknown.
            if outside is None and _SPRINT_STATUS_PLAIN_RE.match(line):
                outside = value.strip()
            continue
        # The WHOLE value must be the terminal word. A leading word is not
        # enough: `paused -> running` and `completed (except ISSUE-011 still
        # running)` start with one and say the opposite.
        if _alnum_core(value) in _SPRINT_TERMINAL_VALUES:
            terminal = True
        elif unrecognised is None:
            unrecognised = value.strip()
    if unrecognised is not None:
        return SPRINT_UNKNOWN, (
            f"Status value {_truncate_value(unrecognised)!r} is not one this "
            "check recognises"
        )
    if terminal:
        return SPRINT_TERMINAL, None
    if outside is not None:
        return SPRINT_UNKNOWN, (
            f"{_STATUS_OUTSIDE_PREFIX} (value {_truncate_value(outside)!r}) is "
            "outside the ## Meta section"
        )
    return SPRINT_UNKNOWN, _NO_STATUS_DETAIL


def status_is_annotated_terminal(sprint_text: str) -> bool:
    """True when every ``Status`` value in ``## Meta`` STARTS with a terminal
    word and none mentions ``running`` (ISSUE-188).

    `sprint_status` calls such a value unknown — ``completed — all shipped``
    is not the bare word — and a hand-run ``validate`` warns. A dispatching
    loop must not REFUSE it: the team-lead's last rewrite of a sprint that
    finished cleanly writes exactly this, and a hard stop there reports a
    lost boundary on a finished sprint. The ``running`` test is what keeps
    ``paused -> running`` and ``completed (except ISSUE-011 still running)``
    refused.
    """
    lines = (sprint_text or "").splitlines()
    meta_start, meta_end = _meta_section_bounds(lines)
    seen = False
    for line in lines[meta_start:meta_end]:
        field = _SPRINT_STATUS_FIELD_RE.match(line)
        if not field:
            continue
        value = line[field.end():].lower()
        head = _PHASE_HEAD_RE.match(value)
        if (not head or head.group(1) not in _SPRINT_TERMINAL_VALUES
                or "running" in value):
            return False
        seen = True
    return seen


def sprint_status_is_running(sprint_text: str) -> bool:
    """True when sprint_state declares a running sprint anywhere in the
    document. False says only that: see `sprint_status` for whether the
    sprint is known NOT to be running."""
    return sprint_status(sprint_text)[0] == SPRINT_RUNNING


def check_roster_boundary(
    sprint_text: str,
    issues_meta: dict[str, dict],
) -> dict[str, object]:
    """The `roster_boundary` signal `validate` emits UNCONDITIONALLY.

    ``{"checked", "state", "accepted", "detail", "pinned"}``, where ``state`` is
    exactly one of:

    ==================  =======  ========  ====================================
    state               checked  accepted  meaning
    ==================  =======  ========  ====================================
    ``accepted``        True     True      running, and the boundary is pinned
    ``absent``          True     False     running, no boundary field
    ``rejected``        True     False     running, field found and refused
    ``indeterminate``   True     False     running, and ``## Meta`` cannot be
                                           located unambiguously
    ``not-running``     False    False     every Status value is a terminal one
    ``status-unknown``  False    False     a Status value this check does not
                                           know, or no Status field
    ==================  =======  ========  ====================================

    ``checked and not accepted`` is the refusal (`ROSTER_BOUNDARY_EXIT`).
    ``status-unknown`` does not refuse: it is what ``not-running`` used to be
    for every value the predicate did not know, said honestly (ISSUE-080).

    Emitted on every `validate` call, including non-running states: a key that
    appears only when it has something to say is absent exactly in the state it
    is needed, so the consumer cannot tell "checked and fine" from "not emitted"
    from "this build has no boundary leg".

    ``state`` is DERIVED from `parse_roster_watermark`'s existing three-way
    ``(num, rejection_detail, present)`` return rather than re-deciding anything,
    and ``detail`` is the parser's OWN ``rejection_detail`` verbatim. A second,
    hand-rolled explanation could describe a refusal the parser never made — and
    the parser's string is already bounded by `_truncate_value`, so reusing it is
    also what keeps this new output surface from re-opening the echo
    amplification.
    """
    kind, why = sprint_status(sprint_text)
    if kind != SPRINT_RUNNING:
        return {
            "checked": False,
            "state": "not-running" if kind == SPRINT_TERMINAL else "status-unknown",
            "accepted": False,
            "detail": why,
            "pinned": None,
        }

    num, detail, _present = parse_roster_watermark(sprint_text, issues_meta)
    # Asked whether or not a field line was found: on the ABSENT path the
    # parser returns before its own separator check, so a document whose
    # `## Meta` a reader cannot locate was reported as merely lacking a field.
    structure = meta_structure_problem(sprint_text)
    # `detail` alone distinguishes rejected from absent (`present` adds nothing
    # once it does), so the mapping is read off the two values the caller acts on.
    if detail is not None and not (
        structure is not None and detail == _OUTSIDE_META_DETAIL
    ):
        state = "rejected"
    elif structure is not None:
        return {
            "checked": True,
            "state": "indeterminate",
            "accepted": False,
            "detail": structure[0],
            "pinned": None,
        }
    elif num is not None:
        state = "accepted"
    else:
        state = "absent"
    return {
        "checked": True,
        "state": state,
        "accepted": num is not None,
        "detail": detail,
        "pinned": None if num is None else f"ISSUE-{num:03d}",
    }


# ISSUE-069 opt-in knob: widen autonomous dispatch to Board issues ABOVE the
# pinned boundary (out-of-scope work). Read at CALL time, deliberately NOT via
# the module-level import-time pattern `GH_MERGE_PROBE_TIMEOUT` uses above: a
# constant snapshotted at import is unreachable by monkeypatch (the module is
# imported long before any test runs) and unsettable by an operator who exports
# the knob after the interpreter starts. The split in convention is intentional.
#   KIT_SPRINT_DISPATCH_ABOVE_WATERMARK — 1/true/yes/on dispatches above-boundary
#   issues (default off: they are flagged in `unrostered` but never targeted)
DISPATCH_ABOVE_WATERMARK_ENV = "KIT_SPRINT_DISPATCH_ABOVE_WATERMARK"
_DISPATCH_TRUTHY = frozenset({"1", "true", "yes", "on"})


def _dispatch_above_watermark_enabled() -> bool:
    """True only for the documented truthy vocabulary — everything else is OFF."""
    raw = os.environ.get(DISPATCH_ABOVE_WATERMARK_ENV, "")
    return raw.strip().lower() in _DISPATCH_TRUTHY


def augment_roster_from_board(
    sprint_rows: list[dict[str, str]],
    issues_meta: dict[str, dict],
    *,
    pinned_watermark: int | None = None,
) -> tuple[list[dict], list[str]]:
    """Synthesize roster rows for Board-registered backlog issues (ISSUE-068).

    Rationale: ``next-action``'s roster is the sprint_state Issue Progress
    table, so issues registered in issues.md MID-SPRINT (e.g. by /triage or
    /plan while the loop runs) were invisible — the queue could emit DONE with
    actionable work still on the Board. This augmentation makes next-action
    auto-consider them without touching any rostered row.

    Watermark scoping: an issue counts as mid-sprint-registered if and only if
    its numeric ID is above EVERY sprint-start rostered ID. ``pinned_watermark``
    (ISSUE-069) IS that boundary when given — the roster max is then not
    consulted at all, so the boundary cannot drift upward as the roster grows and
    re-hide a lower-ID sibling it already surfaced. Without a pin the boundary is
    derived as ``max`` of the rostered ``ISSUE-<digits>`` cells, byte-identically
    to ISSUE-068: no rostered ID → no watermark → no synthesis. Pre-existing
    Board backlog below the boundary was deliberately excluded at sprint planning
    and stays invisible.

    The legacy empty-table DONE path is preserved in both cases: the
    ``if not sprint_rows`` short-circuit stays FIRST and a pin does not bypass it,
    so an un-started sprint never becomes a Board-wide dispatcher. A pin DOES
    deliberately override the narrower ``not rostered_nums`` no-op, i.e. a roster
    that HAS rows but no canonical ``ISSUE-<digits>`` cell (all cells decorated or
    mangled) synthesizes under a pin where legacy returned early. That is
    intended — it keeps the Board visible when the roster text is corrupted
    instead of reporting a false DONE — and it is reachable only via the new
    field, so no pre-feature file changes behaviour. It is also non-dispatching:
    the presence-keyed gate in ``cmd_next_action`` withholds every synthesized id
    unless the opt-in knob is set.

    Synthesized candidates must be: above the watermark, not already rostered,
    Board ``Status: backlog``, and not ``Manual: true``. Each synthesized row
    is a backlog-phase row tagged ``unrostered: True`` so compute_queues can
    scope its Board-resolved dependency loosening to this caller class only.

    Returns ``(augmented_rows, unrostered_ids)``: the original rows unchanged
    (never mutated) with synthesized rows appended in ascending numeric-ID
    order, and the same sorted ID list.
    """
    if not sprint_rows:
        return sprint_rows, []

    rostered_ids: set[str] = set()
    rostered_nums: list[int] = []
    for row in sprint_rows:
        cell = row.get("issue", "")
        rostered_ids.add(cell)
        match = _ROSTER_ID_RE.fullmatch(cell)
        if match:
            rostered_nums.append(int(match.group(1)))

    if pinned_watermark is None:
        if not rostered_nums:
            return sprint_rows, []
        watermark = max(rostered_nums)
    else:
        watermark = pinned_watermark

    candidates: list[tuple[int, str]] = []
    for issue_id, meta in issues_meta.items():
        match = _ROSTER_ID_RE.fullmatch(issue_id)
        if not match:
            continue
        num = int(match.group(1))
        if num <= watermark:
            continue
        if issue_id in rostered_ids:
            continue
        if meta.get("status") != "backlog":
            continue
        if meta.get("manual", False):
            continue
        candidates.append((num, issue_id))

    candidates.sort()
    unrostered_ids = [issue_id for _, issue_id in candidates]
    synthesized = [
        {
            "issue": issue_id,
            "status": "active",
            "attempts": "0",
            "last_error": "-",
            "phase": "backlog",
            "unrostered": True,
        }
        for issue_id in unrostered_ids
    ]
    return sprint_rows + synthesized, unrostered_ids


def compute_queues(
    sprint_rows: list[dict[str, str]],
    issues_meta: dict[str, dict],
) -> tuple[dict[str, list[str]], list[dict[str, str]]]:
    """Compute the pipeline queues and the rostered work this pass cannot run.

    Returns ``(queues, excluded)``:

    * ``queues`` — ``ship_ready``, ``review_ready``, ``implement_ready``,
      ``in_flight``, each a list of issue ids. HOMOGENEOUS: every value is a
      list of strings, so flattening ``.values()`` is safe.
    * ``excluded`` (ISSUE-127) — a list of ``{issue, cause, detail}`` dicts
      naming the rostered issues this pass could not dispatch, and why.

    ``excluded`` is returned SEPARATELY rather than as a fifth key, which the
    PR #173 review asked for and which the first revision got wrong. Putting a
    list-of-dicts inside the queues dict is what produced a
    ``TypeError: unhashable type: 'dict'`` in `diagnose_carry_forward_gaps`,
    then a defensive docstring telling consumers to enumerate four keys by
    hand, and then — because that hand-written enumeration omitted one — a
    silently NARROWED input contract that stopped counting ``finalize_ready``.
    Three defects from one shape. A heterogeneous value does not belong in a
    homogeneous mapping; the caller unpacks two things because there are two.

    Every active row reaches exactly one of: a queue, a TERMINAL state, or
    ``excluded``. That exhaustiveness is the whole basis on which an ABSENT
    ``excluded`` may be read as "every rostered issue reached a terminal
    state", so the ``else`` branch below is load-bearing, not defensive.

    "Terminal" here means dropped/waiting by status, or ``_phase_head`` in
    ``_TERMINAL_PHASES`` — NOT membership in ``resolved_issues``. The round-2
    fix made those two different sets, and this docstring went on claiming the
    narrower one for a round: a row reading ``shipped — ROLLED BACK`` reached
    neither a queue, nor ``resolved_issues``, nor ``excluded``, so the stated
    invariant was false and round 1's silent-drop shape was re-opened for
    shipped-prefixed cells (round-3 review, F3). Deliberate consequence of the
    wider set: such a row is treated as finished HERE while still failing to
    resolve a dependency, so its dependents name the annotation in their own
    ``detail`` rather than this row being called unrun.
    """
    # Build a set of resolved issues (shipped or dropped in sprint state)
    resolved_phases = {"shipped"}
    resolved_statuses = {"dropped", "waiting"}
    resolved_issues: set[str] = set()
    for row in sprint_rows:
        if row["phase"] in resolved_phases or row["status"] in resolved_statuses:
            resolved_issues.add(row["issue"])

    ship_ready: list[str] = []
    review_ready: list[str] = []
    implement_ready: list[str] = []
    # ISSUE-127: rostered issues this pass could not dispatch, with the cause.
    excluded: list[dict[str, str]] = []
    in_flight: list[str] = []

    def _row_is_terminal(row: dict[str, str]) -> bool:
        """Is this ROW finished, for REPORTING purposes? See `_phase_head`.

        Keyed on the ROW, not the issue id: the round-1 version asked whether
        the ID appeared in `resolved_issues`, so one terminal row immunised
        every other row with the same id and a duplicate fell through silently
        (round-2 review, F4).

        The dropped/waiting statuses are NOT tested here. The loop `continue`s
        on them before any branch, so a leg for them is unreachable — round-3
        review proved it by replacing the leg with `raise AssertionError` and
        watching the suite pass. Terminal-by-status is handled upstream.
        """
        return _phase_head(row["phase"]) in _TERMINAL_PHASES

    def _exclude(issue_id: str, cause: str, detail: str) -> None:
        """Record one exclusion, with the echoed id capped.

        PR #173 review, F2, second half. The first fix bounded `reason` and
        `detail` but not the `issue` field, and `excluded` is on stdout too:
        60 rows carrying 4309-char ids still produced **264,900 bytes** of
        `excluded` (measured; `reason` was 421 B beside it). That size is
        entirely attributable to this change — main emits 91 B on the same
        input, because main silently drops all 60, which is the defect.

        The cap cannot clip a legitimate id: the canonical form is `ISSUE-` plus
        at most 9 digits (`_ROSTER_ID_RE`), so 15 characters against a cap of
        40. Note what that argument does NOT rest on — `parse_sprint_table`
        takes cell 0 VERBATIM and never applies `_ROSTER_ID_RE`, which is
        exactly why 4309-character ids reached this output in the first place.
        An earlier version of this docstring claimed only ids "exceeding this
        module's own admission bound" are touched, which was false about this
        path; the conclusion survives because no canonical id is long enough to
        clip, not because anything upstream enforces it.

        `_cap_value`, not `_truncate_value`: the latter also strips square
        brackets, and rewriting the id a reader is told to go fix is a defect in
        its own right (round-2 review, F3). Two over-long ids can still collide
        after capping; both are already non-canonical, and the `detail` sends
        the reader to the roster cell either way.
        """
        excluded.append({
            "issue": _cap_value(issue_id),
            "cause": cause,
            "detail": detail,
        })

    for row in sprint_rows:
        issue_id = row["issue"]
        phase = row["phase"]
        status = row["status"]

        # Skip non-active issues
        if status in ("dropped", "waiting"):
            continue

        if phase == "reviewed":
            ship_ready.append(issue_id)
        elif phase == "implemented":
            review_ready.append(issue_id)
        elif phase in IN_FLIGHT_PHASES:
            in_flight.append(issue_id)
        elif phase == "backlog":
            meta = issues_meta.get(issue_id, {})
            # ISSUE-127: both exclusions below used to be SILENT `continue`s, so
            # a rostered issue could sit out every iteration and the run would
            # still report `DONE / "All issues are shipped, waiting, or
            # dropped"`. Measured on a 35-issue product roster: 10 iterations,
            # 26 shipped, 9 never dispatched, no key naming any of them. The
            # WATERMARK path has reported its equivalent since ISSUE-068/069 as
            # `unrostered`/`stranded`; this is the missing symmetry.
            #
            # A Manual issue is excluded BY DESIGN — the loop cannot do it — so
            # the fix is to say so, not to dispatch it. The two causes stay
            # distinguishable because they send the reader to different places:
            # "a human must do this" versus "this is waiting on another issue".
            if meta.get("manual", False):
                _exclude(
                    issue_id,
                    "manual",
                    "Manual: true — a person must do this; the loop cannot",
                )
                continue
            # Filter out issues with unresolved dependencies
            deps = meta.get("depends_on", [])
            dep_resolved = resolved_issues
            if row.get("unrostered"):
                # ISSUE-068: synthesized (unrostered) rows ONLY also accept
                # Board-resolved deps — issues done/dropped on the Board that
                # never had a sprint row. Rostered rows keep the legacy
                # table-only resolution semantics byte-identically.
                dep_resolved = resolved_issues | {
                    iid
                    for iid, m in issues_meta.items()
                    if m.get("status") in ("done", "drop", "dropped")
                }
            if deps and not all(d in dep_resolved for d in deps):
                # The unresolved deps are NAMED, so a reader can act without
                # re-walking the graph (AC-2). In the measured roster two Manual
                # issues stranded seven automated ones through exactly this
                # chain, and the chain was invisible.
                blocking = [d for d in deps if d not in dep_resolved]
                # Bounded echo (PR #173 review, F2). `_parse_depends_on` uses an
                # UNBOUNDED `ISSUE-\d+` over untrusted files, unlike
                # `_ROSTER_ID_RE`. Unbounded here, 60 rows carrying 20 huge dep
                # ids each produced 5.1 MB of stdout with an 86 KB `detail` —
                # the same harm the carry-forward note below was already fixed
                # for, in the same function, with the same two tools. Caps at
                # five because that note caps at five; a reader who needs the
                # sixth blocker reads `issues.md`.
                # Round-3 review (F8): a blocker whose own Phase cell is an
                # ANNOTATED terminal one is silent in this report — it reads as
                # finished — while this row is reported as waiting on it, so
                # the reader looks up a row that says shipped and learns
                # nothing. Naming the condition here, rather than reporting the
                # blocker itself, keeps the over-fire closed.
                #
                # Round-4 review then replayed the first version's ADVICE, which
                # said "remove the annotation", and measured what following it
                # does: on `shipped — ROLLED BACK, needs re-ship` it erases the
                # only record of the rollback and dispatches the dependent onto
                # it. So this states the FACT and prescribes nothing. The engine
                # cannot know whether an annotation is bookkeeping or a warning,
                # and a remediation an agent executes must not depend on which.
                annotated = {
                    r["issue"] for r in sprint_rows
                    if r["issue"] in set(blocking)
                    and _phase_head(r["phase"]) in _TERMINAL_PHASES
                }
                shown = [
                    _truncate_value(d)
                    + (" (its Phase cell reads as a finished phase but is"
                       " annotated, and dispatch matches exactly, so it does"
                       " not resolve this dependency — read the cell before"
                       " changing it)"
                       if d in annotated else "")
                    for d in blocking[:5]
                ]
                if len(blocking) > 5:
                    shown.append(f"and {len(blocking) - 5} more")
                _exclude(
                    issue_id,
                    "unresolved-dependency",
                    "waiting on " + ", ".join(shown),
                )
                continue
            implement_ready.append(issue_id)
        elif not _row_is_terminal(row):
            # F1 from the PR #173 review, and the reason this branch is not
            # defensive padding. The four branches above handle `reviewed`,
            # `implemented`, the three IN_FLIGHT phases and `backlog`. ANY
            # other `Phase` cell used to fall through all of them: not queued,
            # not resolved, not reported. `PHASES` exists in this module and is
            # referenced nowhere, and no path validates the phase vocabulary,
            # so nothing upstream catches it either.
            #
            # Reproduced on a TRACKED file in this repository, not a fixture:
            # `docs/sprint_state.archive-2026-10-25-pipeline-gates.md` carries
            # ANNOTATED phase cells ("implementing — SPEC-102 ... IN FLIGHT at
            # `5a285c7`"). Both rows vanished and the verdict was `DONE / "All
            # issues are shipped, waiting, or dropped"` while the same file's
            # tables recorded both PRs open. Stripping only the annotation
            # suffixes — nothing else — turns the verdict into `SHIP`.
            #
            # This shape is WORSE than the two causes this issue was filed for:
            # a fallen-through `implementing` row also escapes the
            # `in_flight -> STUCK -> attempts >= 3` escalation, so its Attempts
            # counter never moves and no human is ever told.
            #
            # Terminal rows are excepted because `shipped` is SUPPOSED to match
            # nothing here — reporting those would make the key fire on every
            # completed issue, the "noise a reader learns to skip" failure the
            # omit-when-empty rule guards against. `_row_is_terminal` is why
            # that exception survives an ANNOTATED terminal cell, which the
            # first version of this branch got wrong in the forbidden
            # direction; read its docstring before narrowing it.
            _exclude(
                issue_id,
                "unrecognised-phase",
                _unrecognised_detail(phase),
            )

    # Sort implement_ready by priority (P0 first)
    implement_ready.sort(
        key=lambda iid: PRIORITY_ORDER.get(
            issues_meta.get(iid, {}).get("priority", "p2"), 99
        )
    )

    # `excluded` is collected at the POINT of exclusion rather than re-derived
    # by the caller: taking the complement from outside would be a second
    # oracle, which this module has been bitten by before. It is returned
    # alongside the queues, not inside them — see the docstring.
    return {
        "ship_ready": ship_ready,
        "review_ready": review_ready,
        "implement_ready": implement_ready,
        "in_flight": in_flight,
    }, excluded


def diagnose_carry_forward_gaps(
    sprint_rows: list[dict[str, str]],
    issues_meta: dict[str, dict],
    queues: dict[str, list[str]],
) -> list[tuple[str, list[str]]]:
    """Explain rostered backlog rows stalled by a PRIOR-sprint dependency.

    A rostered row resolves its ``Depends-On`` from the Issue Progress table
    ONLY. ISSUE-068's Board-resolved loosening deliberately covers synthesized
    (``unrostered``) rows only, and TC-068d pins that. So a rostered row whose
    dependency was satisfied in an earlier sprint — Board ``done``/``drop``/
    ``dropped`` with no row in this sprint's table — is undispatchable and
    nothing says why.

    This is a DIAGNOSIS, not a relaxation: the rostered-row contract stays
    table-only. The helper mutates nothing, and the caller may only feed it into
    ``reason`` — never into ``action``, ``targets`` or a queue.

    Returns ``[(issue_id, [dep_ids])]`` in Issue Progress table order. Board
    ``Status`` is matched EXACTLY, consistently with the ISSUE-068 filters:
    ``done (sign-off pending)`` does not resolve a dependency, so calling it
    "Board-resolved, only the row is missing" would be false advice.
    """
    rostered = {row.get("issue", "") for row in sprint_rows}
    # EVERY queue, not a hand-written subset. An earlier ISSUE-127 revision put
    # the `excluded` dicts inside this mapping, which made a blanket flatten
    # raise `TypeError: unhashable type: 'dict'`; the enumeration written to
    # dodge that listed four keys and silently omitted `finalize_ready`, which
    # `cmd_next_action` also sets — so a caller-set queue stopped suppressing
    # the carry-forward advice it used to suppress. Returning `excluded`
    # separately makes the mapping homogeneous again and the flatten correct by
    # construction: a queue added later is covered without editing this line.
    queued = {issue_id for queue in queues.values() for issue_id in queue}

    gaps: list[tuple[str, list[str]]] = []
    for row in sprint_rows:
        if row.get("unrostered"):
            continue
        if row.get("phase") != "backlog":
            continue
        if row.get("status") in ("dropped", "waiting"):
            continue
        issue_id = row.get("issue", "")
        if issue_id in queued:
            continue
        meta = issues_meta.get(issue_id, {})
        if meta.get("manual", False):
            continue
        carried = [
            dep
            for dep in meta.get("depends_on", [])
            if dep not in rostered
            and issues_meta.get(dep, {}).get("status") in ("done", "drop", "dropped")
        ]
        if carried:
            gaps.append((issue_id, carried))
    return gaps


def choose_action(
    queues: dict[str, list[str]],
    max_parallel: int,
    excluded: list[dict[str, str]] | None = None,
) -> dict:
    """Apply strict priority to choose ONE action.

    Priority order: FINALIZE > SHIP > REVIEW > IMPLEMENT > STUCK > DONE.
    Caps targets at max_parallel.
    """
    # FINALIZE (ISSUE-052): reviewed issues whose PR is already merged are half-
    # shipped — clear them first (smoke + registry only) so the pipeline reaches a
    # clean state and no re-merge is ever attempted. `.get` keeps callers that
    # build queues without this key (compute_queues) working unchanged.
    if queues.get("finalize_ready"):
        targets = queues["finalize_ready"][:max_parallel]
        return {
            "action": "FINALIZE",
            "targets": targets,
            "reason": (
                f"{len(queues['finalize_ready'])} reviewed issue(s) whose PR is "
                "already merged — finalize only (smoke + registry), no re-merge"
            ),
        }

    if queues["ship_ready"]:
        targets = queues["ship_ready"][:max_parallel]
        return {
            "action": "SHIP",
            "targets": targets,
            "reason": f"{len(queues['ship_ready'])} issue(s) in reviewed status — must ship before other work",
        }

    if queues["review_ready"]:
        targets = queues["review_ready"][:max_parallel]
        return {
            "action": "REVIEW",
            "targets": targets,
            "reason": f"{len(queues['review_ready'])} issue(s) in implemented status — must review before implementing new issues",
        }

    if queues["implement_ready"]:
        targets = queues["implement_ready"][:max_parallel]
        return {
            "action": "PIPELINE",
            "targets": targets,
            "reason": f"{len(queues['implement_ready'])} issue(s) ready for full pipeline — implement→review→ship in one invocation",
        }

    if queues["in_flight"]:
        return {
            "action": "STUCK",
            "targets": queues["in_flight"],
            "reason": f"{len(queues['in_flight'])} issue(s) stuck in progress: {', '.join(queues['in_flight'])}",
        }

    # ISSUE-127: a DONE that covers undispatched rostered work must say so, and
    # must stop claiming the opposite. The old sentence — "All issues are
    # shipped, waiting, or dropped" — was measured FALSE on a 35-issue roster
    # where 9 rostered issues had never been offered to a single iteration.
    #
    # The key is OMITTED when there is nothing to report, which is this
    # command's convention (`unrostered`/`stranded` do the same and the pins in
    # `test_sprint_queue_watermark.py` assert their absence by full-dict
    # equality). A genuinely complete sprint is therefore byte-identical to
    # before — the signal must not fire on it, or it becomes noise a reader
    # learns to skip.
    if not excluded:
        return {
            "action": "DONE",
            "targets": [],
            "reason": "All issues are shipped, waiting, or dropped",
        }

    # Bounded echo (PR #173 review, F2). Issue ids come from untrusted files
    # through an unbounded `ISSUE-\d+`; unbounded here, 60 rostered rows with
    # 4301-digit ids produced a 258 KB `reason` that buried `action` and
    # `targets` under a quarter megabyte of digits — in the exact string an LLM
    # orchestrator reads as the verdict. The counts stay exact; only the
    # enumeration is capped, so "a count is not a set" is not reintroduced: the
    # full set is in `excluded`, which is machine-read and need not be capped.
    def _listed(ids: list[str]) -> str:
        shown = [_truncate_value(i) for i in ids[:5]]
        if len(ids) > 5:
            shown.append(f"and {len(ids) - 5} more")
        return ", ".join(shown)

    # The phrasing table is a CONVENIENCE, not the vocabulary. Grouping walks
    # the causes actually present, so a cause added to `compute_queues` and not
    # added here still appears — under its own slug rather than prose. The
    # round-2 review measured the alternative: with a hand-written tuple as the
    # only source, renaming or adding a cause produced an exact count beside an
    # EMPTY enumeration and no error. A count is not a set, so the set must not
    # be able to silently empty itself.
    phrasing = {
        "manual": "need a person",
        "unresolved-dependency": "waiting on another issue",
        "unrecognised-phase": "carry an unrecognised Phase",
    }
    grouped: dict[str, list[str]] = {}
    for entry in excluded:
        grouped.setdefault(entry["cause"], []).append(entry["issue"])
    parts = []
    for cause, ids in grouped.items():
        parts.append(
            f"{len(ids)} {phrasing.get(cause, f'have cause {cause}')} "
            f"({_listed(ids)})"
        )
    return {
        "action": "DONE",
        "targets": [],
        "reason": (
            f"No issue is dispatchable, but {len(excluded)} rostered issue(s) "
            f"never ran: {'; '.join(parts)}. They are NOT shipped, waiting or "
            "dropped — see `excluded` for the cause of each."
        ),
    }


# ── Transition validation ───────────────────────────────────────────


def validate_transitions(
    sprint_rows: list[dict[str, str]],
    action: str,
    targets: list[str],
) -> dict:
    """Validate that target issues transitioned to the expected end-phase.

    Returns dict: {valid, transitioned, stuck, errors}.
    """
    expected_phase = ACTION_END_PHASE.get(action)
    if not expected_phase:
        return {
            "valid": False,
            "transitioned": [],
            "stuck": targets,
            "errors": [f"Unknown action: {action}"],
        }

    # Build lookup from sprint rows
    phase_by_issue: dict[str, str] = {}
    status_by_issue: dict[str, str] = {}
    for row in sprint_rows:
        phase_by_issue[row["issue"]] = row["phase"]
        status_by_issue[row["issue"]] = row["status"]

    transitioned: list[str] = []
    stuck: list[str] = []
    errors: list[str] = []

    # For PIPELINE, any progress beyond backlog counts as "progressed" (not stuck).
    # The issue may have stopped mid-pipeline due to a phase failure, which is
    # expected — it will be picked up by a standalone REVIEW or SHIP retry.
    pipeline_progress_phases = {
        "implementing", "implemented", "reviewing", "reviewed", "shipping", "shipped",
    }

    for issue_id in targets:
        if issue_id not in phase_by_issue:
            # ISSUE-068: a target entirely absent from the Issue Progress table
            # (e.g. a Board-discovered issue never written into sprint_state)
            # is reported explicitly instead of as an empty-phase mismatch.
            stuck.append(issue_id)
            errors.append(
                f"{issue_id}: no row in sprint_state Issue Progress table "
                f"(expected '{expected_phase}')"
            )
            continue

        current_phase = phase_by_issue[issue_id]
        current_status = status_by_issue.get(issue_id, "")

        # Issue marked as waiting/dropped counts as "handled" (escalated)
        if current_status in ("waiting", "dropped"):
            transitioned.append(issue_id)
            continue

        if current_phase == expected_phase:
            transitioned.append(issue_id)
        elif action == "PIPELINE" and current_phase in pipeline_progress_phases:
            # Pipeline made progress but stopped before shipped (phase failure).
            # This is not stuck — the issue will be retried via REVIEW or SHIP.
            transitioned.append(issue_id)
        else:
            stuck.append(issue_id)
            errors.append(
                f"{issue_id}: Phase is '{current_phase}', expected '{expected_phase}'"
            )

    return {
        "valid": len(stuck) == 0,
        "transitioned": transitioned,
        "stuck": stuck,
        "errors": errors,
    }


# ── CLI subcommand handlers ─────────────────────────────────────────


def cmd_next_action(args: argparse.Namespace) -> int:
    """Handler for 'next-action' subcommand."""
    sprint_path = Path(args.sprint_state)
    issues_path = Path(args.issues)

    if not sprint_path.exists():
        print(f"Error: {sprint_path} not found", file=sys.stderr)
        return 2
    if not issues_path.exists():
        print(f"Error: {issues_path} not found", file=sys.stderr)
        return 2

    sprint_text = sprint_path.read_text(encoding="utf-8")
    issues_text = issues_path.read_text(encoding="utf-8")

    # ISSUE-076 review: an under-read roster must never be acted on — the
    # surviving fragment re-dispatches completed work as fresh backlog.
    unparsed = unparsed_roster_rows(sprint_text)
    if unparsed:
        print(
            f"Error: {len(unparsed)} Issue Progress roster row(s) were not "
            "parsed — refusing to dispatch off an under-read roster",
            file=sys.stderr,
        )
        print(
            "  Causes: a stray blank/whitespace-only or prose line inside the "
            "table (it ends there, per GFM, dropping every row beneath), or a "
            "row whose cell count is not 5 (e.g. an unescaped '|' in Last "
            "Error).",
            file=sys.stderr,
        )
        print(f"  First unparsed row: {unparsed[0]}", file=sys.stderr)
        print(
            "  Fix: delete the stray line, escape '|' as '\\|' inside cells, or "
            "move non-roster rows under their own heading.",
            file=sys.stderr,
        )
        return 2

    sprint_rows = parse_sprint_table(sprint_text)
    if not sprint_rows:
        # Distinguish between empty table and parse failure:
        # Count non-header, non-separator data rows with pipe delimiters
        import re as _re
        data_lines = [
            line for line in sprint_text.splitlines()
            if line.strip().startswith("|") and line.strip().endswith("|")
            and not _re.match(r"^\|[\s\-|]+\|$", line.strip())
            and "Issue" not in line and "Phase" not in line
        ]
        if data_lines:
            print("Error: sprint_state.md has data rows but parsing returned 0 rows", file=sys.stderr)
            print("  Check table format: | Issue | Status | Attempts | Last Error | Phase |", file=sys.stderr)
            return 2
        result = {
            "action": "DONE",
            "targets": [],
            "reason": "No issues found in sprint_state.md Issue Progress table",
        }
        print(json.dumps(result))
        return 1

    issues_meta = parse_issues_metadata(issues_text)

    # Detect circular dependencies before computing queues
    cycle = detect_circular_deps(issues_meta)
    if cycle:
        print(f"Error: Circular Depends-On detected: {' → '.join(cycle)}", file=sys.stderr)
        result = {
            "action": "STUCK",
            "targets": cycle,
            "reason": f"Circular dependency: {' → '.join(cycle)}. Break the cycle in issues.md.",
        }
        print(json.dumps(result))
        return 1

    # ISSUE-069: the roster boundary is PINNED at sprint start in sprint_state's
    # ## Meta, so it cannot drift upward as the roster grows and re-hide a
    # lower-ID sibling it already surfaced. An absent or refused pin falls back
    # to the ISSUE-068 max-rostered-ID derivation, named in `reason` below.
    pinned_watermark, watermark_detail, watermark_present = parse_roster_watermark(
        sprint_text, issues_meta
    )

    # ISSUE-068: surface Board-registered backlog issues that are absent from
    # the sprint roster (registered mid-sprint, above the roster ID watermark).
    # Synthesis happens BEFORE compute_queues so discovered issues can be
    # targeted; rostered rows and the empty-table path above are untouched.
    sprint_rows, unrostered_ids = augment_roster_from_board(
        sprint_rows, issues_meta, pinned_watermark=pinned_watermark
    )

    queues, excluded_rows = compute_queues(sprint_rows, issues_meta)

    # ISSUE-052 crash-recovery: for reviewed/ship-ready issues, probe the PR merge
    # state before proposing SHIP. An already-merged PR (a crash between merge and
    # the smoke checkpoint) is reclassified as FINALIZE (smoke + registry only).
    # Guarded so an offline/hung/unauthenticated `gh` never blocks or crashes the
    # frequently-run queue: probes are timeout-bounded and degrade to phase-only.
    # `--no-check-merged` opts out entirely (offline/deterministic runs).
    if not getattr(args, "no_check_merged", False) and queues["ship_ready"]:
        finalize_ready, still_ship = classify_ship_ready(
            queues["ship_ready"], issues_meta
        )
        queues["finalize_ready"] = finalize_ready
        queues["ship_ready"] = still_ship

    # ISSUE-068 (review): a synthesized row must never pre-empt the in-flight
    # STUCK escalation. `choose_action` checks implement_ready before in_flight,
    # so letting Board-discovered work populate implement_ready turns a STUCK on
    # an issue wedged in implementing/reviewing/shipping into a PIPELINE on new
    # work — and because the synthesized row is rebuilt with `attempts: "0"` on
    # every invocation, that starvation has no terminating counter: the wedged
    # issue's Attempts freezes and the >=3-attempt human escalation never fires.
    # Withholding only the synthesized ids keeps rostered-row outcomes identical
    # and still satisfies AC-1 (the issue stays surfaced via `unrostered`), so
    # discovery is deferred until the pipeline drains rather than dropped.
    if unrostered_ids and queues["in_flight"]:
        deferred = set(unrostered_ids)
        queues["implement_ready"] = [
            iid for iid in queues["implement_ready"] if iid not in deferred
        ]

    # ISSUE-069 (Harm B): above-boundary Board issues are FLAGGED, never
    # auto-driven through implement → review → `gh pr merge`. A sprint
    # deliberately scoped on older debt otherwise pulls in everything newer.
    #
    # The gate keys on field PRESENCE, not on acceptance: a REJECTED pin closes
    # it too. This is the one place where "fall back" does NOT mean "behave
    # exactly like legacy", and it is deliberate — a mangled ## Meta line must
    # never silently re-enable autonomous dispatch of unscoped work, or
    # corrupting one line becomes a way to widen a sprint's scope without opting
    # in. An ABSENT field is a legitimate pre-feature sprint and keeps the legacy
    # dispatch behaviour byte-identically (AC-6). Do NOT "simplify" this to key
    # on `pinned_watermark is not None`.
    #
    # Applied ALONGSIDE the in-flight deferral above, and only to the
    # synthesized ids, so rostered-row outcomes stay identical and the issues
    # remain visible in `unrostered`/`stranded`.
    #
    # `withheld_ids` records what this gate ACTUALLY removed, not what it decided
    # (review fix). Note B used to be driven by the decision, so it overstated in
    # both directions: with the opt-in set it claimed "dispatched" even when the
    # in-flight deferral above had already removed every synthesized id, and with
    # the opt-in unset it counted above-boundary issues that were never in
    # `implement_ready` anyway (e.g. an unresolved dependency) and promised the
    # knob would dispatch them. AC-5 exists so the log distinguishes a
    # deliberately widened sprint from a runaway one, so the log reports the
    # outcome.
    dispatch_above = _dispatch_above_watermark_enabled()
    withheld_ids: list[str] = []
    if unrostered_ids and watermark_present and not dispatch_above:
        withheld = set(unrostered_ids)
        withheld_ids = [iid for iid in queues["implement_ready"] if iid in withheld]
        queues["implement_ready"] = [
            iid for iid in queues["implement_ready"] if iid not in withheld
        ]

    # What the gate let through: synthesized ids still dispatchable at this point.
    dispatched_above_ids = [
        iid for iid in queues["implement_ready"] if iid in set(unrostered_ids)
    ]

    # ISSUE-127: `excluded` and `unrostered`/`stranded` must name DISJOINT
    # populations. `augment_roster_from_board` above synthesises a row for every
    # discovered Board issue, so by the time `compute_queues` runs it cannot
    # tell a synthesised row from a real roster row and will record a
    # dependency-blocked discovered issue as `excluded` too. That id is already
    # reported — on DONE, every unrostered id lands in `stranded` AND is named
    # in `reason` — so keeping it here would report one issue twice under two
    # keys with two different cause vocabularies, which is what AC-1's "a key
    # distinct from `stranded`" exists to prevent. Nothing is lost by dropping
    # it: the ONLY ids removed are ids `stranded`/`unrostered` carry.
    #
    # What remains in `excluded` is therefore exactly ISSUE-127's measured
    # population: issues in the sprint's own roster that never ran.
    if unrostered_ids:
        discovered = set(unrostered_ids)
        excluded_rows = [
            e for e in excluded_rows if e["issue"] not in discovered
        ]

    result = choose_action(queues, args.max_parallel, excluded_rows)

    # ISSUE-127 round-2 review, F2. The key used to be emitted on DONE only,
    # and the skill disclosed that boundary with a remediation — "run
    # `next-action` once more at close" — which the reviewer measured as FALSE:
    # re-running does not change the state, so the second run returns the same
    # non-DONE action and the same absent key. A sprint that ends by exhausting
    # `--max-iterations`, or that parks on STUCK, therefore reported its
    # undispatched rostered work NOWHERE.
    #
    # Disclosing a boundary whose stated workaround does not work is worse than
    # having no workaround, so the boundary is CLOSED instead: the key is
    # attached to every action, still omitted when empty. The `reason` rewrite
    # stays DONE-only, because "All issues are shipped, waiting, or dropped" is
    # the only sentence that was actively false.
    #
    # This cannot fire on a quiet run: `excluded_rows` is empty whenever no
    # rostered row was skipped, which is what keeps every `reason` byte-pin and
    # the complete-sprint byte-identity intact.
    if excluded_rows:
        result["excluded"] = excluded_rows

    # ISSUE-068: annotate the result whenever unrostered Board issues exist.
    # Without them, the output stays byte-identical to the legacy behavior.
    if unrostered_ids:
        result["unrostered"] = unrostered_ids
        if result["action"] == "DONE":
            # Discovered issues exist but none is actionable (e.g. unresolved
            # deps) — DONE must not be silent about them.
            result["stranded"] = unrostered_ids
            result["reason"] += (
                f" — WARNING: {len(unrostered_ids)} Board-registered backlog "
                "issue(s) absent from the sprint roster remain stranded: "
                f"{', '.join(unrostered_ids)}. Acknowledge before closing "
                "the sprint."
            )
        else:
            result["reason"] += (
                " [visibility: Board-registered issue(s) absent from the "
                f"sprint roster auto-considered: {', '.join(unrostered_ids)}]"
            )

    # ISSUE-069: every watermark signal lands in `reason` rather than in a new
    # key, which the sprint skill and team-lead read. Only the ABSENT-field
    # state stays quiet when there is nothing above the boundary, which is what
    # keeps the legacy `reason` byte-pins intact (a legacy sprint_state has no
    # field at all).
    #
    # This comment used to assert that the top-level key set "stays frozen at
    # {action, targets, reason, unrostered, stranded}". That stopped being true
    # the moment ISSUE-128 added `scope` and ISSUE-127 added `excluded` — and it
    # was still asserting it roughly forty lines after `excluded` was put into
    # the payload (PR #173 review, F4). The durable rule is not a frozen key
    # list, it is: **every key is omitted when it has nothing to say**, so a
    # run with nothing to report is byte-identical to a legacy run and the
    # `reason` byte-pins hold. Add keys freely; do not emit empty ones.

    # Note A — which boundary was in force, and why.
    #
    # Review fix: a FOUND field is announced unconditionally — rejected OR
    # accepted — and NOT only when `unrostered` is non-empty. An accepted pin at
    # or above the Board max legitimately empties `unrostered`, and the old
    # `elif unrostered_ids and …` guard made that case emit nothing at all, so a
    # boundary that had silenced the entire control was byte-indistinguishable
    # from a healthy sprint with nothing to report. That is the GAP-068h
    # "one value disables the whole control with no signal" shape the issue's
    # Scope rules out ("never a silently emptied `unrostered_ids`"), reached via
    # a VALID value rather than a bad one. The boundary in force is the audit
    # record for a restraint mechanism: always state it.
    # ISSUE-128: the declared scope.
    #
    # It goes in a structured KEY, and reaches `reason` only when there is
    # something actionable to say. The first version appended a sentinel on
    # every run, including `[scope: not declared]`, and broke seven pins in
    # `test_sprint_queue_watermark.py` — correctly. Those tests assert the
    # reason string by FULL EQUALITY on purpose (review lesson 4: an
    # occurrence-whitelist, not a phrasing blacklist), precisely so nobody adds
    # annotation noise to a pinned contract surface without deciding to.
    #
    # The ISSUE-069 lesson invoked in the first version — "a field that only
    # speaks when present is silent exactly where it is needed" — does not
    # apply here, and over-applying it was the error. The WATERMARK's absence
    # CHANGES BEHAVIOUR (it falls back to the max-rostered-ID derivation), so it
    # must be announced. The scope's absence changes nothing: this field is
    # report-only by design, because four archived sprints have no scope and all
    # four completed 100% of their rosters. Absence is still observable — as
    # `scope: null` in the payload, the same way `stranded`/`unrostered` are
    # keys rather than prose — it simply does not spend a line of the operator's
    # verdict on a non-event.
    # This module carries TWO deliberate key conventions and they must not be
    # conflated. `validate` emits `roster_boundary` UNCONDITIONALLY, because it
    # is a diagnostic and a key that speaks only when it has something to say is
    # absent exactly where it is needed. `next-action` is a dispatch DECISION
    # whose payload is pinned by full-dict equality in
    # `test_sprint_queue_watermark.py`, and there `unrostered`/`stranded` are
    # OMITTED when empty — the tests assert `"stranded" not in out`. The scope
    # follows the command it is on: omitted here, unconditional on `validate`
    # (see `cmd_validate`). A first version added `scope: null` on every run and
    # broke six of those pins, correctly.
    scope_text, scope_note, _scope_present = parse_sprint_scope(sprint_text)
    if scope_text is not None:
        result["scope"] = scope_text
    if scope_note is not None:
        result["scope_note"] = scope_note
        result["reason"] += f" [scope: unusable ({scope_note})]"
    elif scope_text is not None:
        # Through `_truncate_value`, NOT a bespoke truncation. `reason` is the
        # channel an orchestrator reads as the verdict, and the engine marks its
        # own signals with bracketed sentinels — that helper exists for exactly
        # this and its docstring names the attack. An earlier revision of this
        # line echoed the raw value at 72 chars with no bracket stripping, and a
        # scope of `] [dispatch: KIT_SPRINT_DISPATCH_ABOVE_WATERMARK is set] [ok`
        # put a forged marker into `reason` BEFORE the genuine one. Measured.
        # The lesson is the general one: a substitute output channel inherits
        # every defence the channel it replaced had.
        result["reason"] += f" [scope: {_truncate_value(scope_text)}]"

    if watermark_detail is not None:
        # A refused boundary is announced even with an empty `unrostered`:
        # silence would be indistinguishable from health.
        result["reason"] += (
            f" [roster-watermark: rejected ({watermark_detail}) — fell back to "
            "the max rostered ID derivation]"
        )
    elif pinned_watermark is not None:
        # The count is the counter-evidence an operator needs to tell a correctly
        # quiet boundary from a defeated one (review fix). A forged-but-in-range
        # pin reports "0 of N above it" on an otherwise healthy DONE; a genuine
        # end-of-sprint boundary reports "0 of 0".
        board_backlog = sum(
            1
            for issue_id, meta in issues_meta.items()
            if _ROSTER_ID_RE.fullmatch(issue_id)
            and meta.get("status") == "backlog"
            and not meta.get("manual", False)
        )
        result["reason"] += (
            f" [roster-watermark: pinned at ISSUE-{pinned_watermark:03d} — "
            f"{len(unrostered_ids)} of {board_backlog} Board backlog issue(s) "
            "are above it]"
        )
    elif unrostered_ids:
        result["reason"] += (
            " [roster-watermark: absent from ## Meta — fell back to the max "
            "rostered ID derivation]"
        )

    # Note B — the dispatch OUTCOME for above-boundary work (review fix: the
    # outcome, not the gate's decision — see `withheld_ids` above). Omitted
    # entirely when the field is absent: the gate is off in that state, so naming
    # a knob that would change nothing is noise. Also omitted when the gate
    # neither withheld nor released anything, because then the knob is not what
    # is holding the work back — something upstream is (an in-flight deferral, an
    # unresolved dependency), and pointing at the knob would send the operator to
    # the wrong lever.
    if watermark_present:
        if dispatch_above and dispatched_above_ids:
            result["reason"] += (
                f" [dispatch: {DISPATCH_ABOVE_WATERMARK_ENV} is set — "
                f"{len(dispatched_above_ids)} above-boundary issue(s) "
                f"dispatched: {', '.join(dispatched_above_ids)}]"
            )
        elif withheld_ids:
            result["reason"] += (
                f" [dispatch: {len(withheld_ids)} above-boundary issue(s) "
                "flagged but NOT dispatched — set "
                f"{DISPATCH_ABOVE_WATERMARK_ENV}=1 to dispatch them: "
                f"{', '.join(withheld_ids)}]"
            )

    # Note C — rostered rows stalled on a dependency satisfied in a PRIOR sprint.
    # Diagnosis only: `action`, `targets` and the queues are already decided.
    gaps = diagnose_carry_forward_gaps(sprint_rows, issues_meta, queues)
    if gaps:
        # Bounded echo (review fix). Both the row ids and the dep ids come from
        # untrusted files, and `_parse_depends_on`/`parse_issues_metadata` use an
        # UNBOUNDED `ISSUE-\d+`, unlike `_ROSTER_ID_RE`. Unbounded, this note
        # reached 259 KB of `reason` from 60 rows carrying one 4299-digit dep id —
        # burying `action`, `targets` and the `[dispatch: … NOT dispatched]`
        # restraint marker under a quarter megabyte of digits in the string an
        # LLM orchestrator reads as the verdict.
        shown, extra = gaps[:5], len(gaps) - 5
        listed = ", ".join(
            f"{_truncate_value(issue_id)} "
            f"(dep {', '.join(_truncate_value(dep) for dep in deps[:5])})"
            for issue_id, deps in shown
        )
        if extra > 0:
            listed += f", and {extra} more"
        # The remediation names `Phase: shipped` explicitly. A row added with the
        # DEFAULT `backlog` phase does the OPPOSITE of the intent: `compute_queues`
        # resolves a dependency only at `phase == "shipped"` (or status
        # dropped/waiting), so a plain row makes the already-DONE dependency itself
        # a fresh `implement_ready` candidate and an autonomous consumer re-runs
        # implement → review → `gh pr merge` on shipped work. Verified: advice
        # followed literally → PIPELINE targeting the DONE dependency; advice with
        # `Phase: shipped` → PIPELINE targeting the blocked row, as intended.
        result["reason"] += (
            f" [carry-forward gap: {listed} — the dependency is resolved on the "
            "Board but has no Issue Progress row, and a rostered row resolves "
            "dependencies from that table only, so the row cannot dispatch. "
            "Carry the dependency forward by adding its Issue Progress row with "
            "Phase `shipped` (a row added with the default `backlog` phase makes "
            "the completed dependency a dispatch target instead), or drop the "
            "dependency.]"
        )

    print(json.dumps(result))
    return 0 if result["action"] not in ("DONE", "STUCK") else 1


def cmd_validate(args: argparse.Namespace) -> int:
    """Handler for 'validate' subcommand."""
    sprint_path = Path(args.sprint_state)

    if not sprint_path.exists():
        print(f"Error: {sprint_path} not found", file=sys.stderr)
        return 2

    sprint_text = sprint_path.read_text(encoding="utf-8")
    sprint_rows = parse_sprint_table(sprint_text)

    # ISSUE-076 review: warn but do not change the verdict — validate already
    # fails safe (a dropped target reports stuck). This names the cause.
    unparsed = unparsed_roster_rows(sprint_text)
    if unparsed:
        print(
            f"Warning: {len(unparsed)} Issue Progress roster row(s) were not "
            "parsed (stray line inside the table, or a non-5-column row); "
            f"first: {unparsed[0]}",
            file=sys.stderr,
        )

    targets = [t.strip() for t in args.targets.split(",") if t.strip()]
    if not targets:
        print("Error: --targets is empty", file=sys.stderr)
        return 2

    # ISSUE-078: a `running` sprint must carry an ACCEPTED roster boundary. This
    # leg runs AFTER the `sprint_path.exists()` guard above on purpose — a missing
    # file has nothing to check and nothing to say, so it keeps exiting 2 with no
    # `roster_boundary` key at all.
    #
    # `--issues` is optional, and its absence degrades in ONE documented way:
    # `parse_roster_watermark` uses the Board only for its range ceiling, which it
    # already skips when no Board id is parseable, so without `--issues` the
    # above-the-Board-max rejection class is not detected here while every other
    # acceptance rule still applies. That is ISSUE-069's own documented ceiling
    # skip inherited, not a new rule — which is why the sprint skill's step 4f
    # always passes `--issues issues.md`. A non-existent path degrades the same
    # way rather than failing: an unrelated `issues.md` problem must not cost the
    # sprint its boundary verdict.
    issues_arg = getattr(args, "issues", None)
    issues_path = Path(issues_arg) if issues_arg else None
    issues_meta = (
        parse_issues_metadata(issues_path.read_text(encoding="utf-8"))
        if issues_path is not None and issues_path.exists()
        else {}
    )
    boundary = check_roster_boundary(sprint_text, issues_meta)
    # ISSUE-128: the diagnostic command reports the scope on EVERY call,
    # including when it is absent — the same reasoning `roster_boundary`
    # carries. `state` is one of declared / absent / unusable so a consumer can
    # tell "checked and absent" from "this build has no scope leg".
    # Mirrors `check_roster_boundary`'s shape EXACTLY, `not-running` included:
    # a non-running sprint is not checked, and saying "absent" about a file that
    # was never examined would be a claim the code did not make. Re-deriving a
    # different state vocabulary here is the re-typed-oracle mistake this module
    # has paid for before, so the four-way split is copied, not reinvented.
    if not boundary["checked"]:
        scope_text, scope_note = None, None
        scope_state = boundary["state"]
        if scope_state == "status-unknown":
            # Unconditional within its state: the one line that says this run
            # established nothing about the boundary (ISSUE-080).
            print(
                f"Warning: the roster boundary was NOT checked — "
                f"{boundary['detail']}. Recognised Status values: running "
                f"(checked), {', '.join(sorted(_SPRINT_TERMINAL_VALUES))} "
                "(nothing is being dispatched).",
                file=sys.stderr,
            )
    else:
        scope_text, scope_note, _present = parse_sprint_scope(sprint_text)
        scope_state = (
            "unusable" if scope_note is not None
            else "declared" if scope_text is not None
            else "absent"
        )

    # Review fix (M4): the degradation above is a recorded decision, but it used
    # to be SILENT — a single mistyped character in `--issues` turned a rejected
    # above-the-Board-max boundary into exit 0 / `accepted`, while `next-action`
    # hard-exits 2 on the identical argv. The verdict and the exit code stay
    # exactly as the recorded decision has them; only the silence was wrong. The
    # flag is named literally so the message is actionable (the stderr-warning
    # precedent is the unparsed-roster warning above).
    if boundary["checked"] and not issues_meta:
        print(
            "Warning: --issues not supplied or unreadable "
            f"({issues_arg if issues_arg else 'flag omitted'}) — the Board-range "
            "rejection class (a boundary above the highest Board id) was NOT "
            "checked on this run",
            file=sys.stderr,
        )

    result = validate_transitions(sprint_rows, args.action, targets)
    result["roster_boundary"] = boundary
    # ISSUE-128: unconditional, beside the boundary it mirrors.
    result["scope"] = {
        "state": scope_state,
        "text": scope_text,
        "detail": scope_note,
    }

    # `stuck` and `transitioned` are deliberately NOT touched: a lost boundary is
    # not a stuck target, and putting one there would make the loop retry a phase
    # that succeeded. The consequences are the verdict, one error string, and the
    # exit class — which WINS over the transition exit, because a sprint whose
    # boundary is gone must not be reported merely as "a target is stuck".
    boundary_refused = boundary["checked"] and not boundary["accepted"]
    # ISSUE-188 item 8. The sprint loop calls this step only while it is
    # dispatching, and says so with `--dispatching`. There, a status this
    # check cannot read is not "nothing is being dispatched": the same
    # rewrite that reworded `Status: running` is the one that drops the
    # boundary line, and on exit 0 the loop went on to the next iteration
    # with a stderr line as the only signal. Without the flag the state
    # stays a warning, so a finished sprint whose status carries an
    # annotation is never refused by a hand-run `validate`.
    unknown_in_loop = (
        getattr(args, "dispatching", False)
        and boundary["state"] == "status-unknown"
        # A finished or paused sprint whose status carries a note is not
        # refused: it keeps its warning and the loop reaches its own end.
        and not status_is_annotated_terminal(sprint_text)
    )
    if unknown_in_loop:
        boundary_refused = True
        why = boundary["detail"] or ""
        # One remedy per cause (review): "make the line one word" cannot be
        # followed when there is no line, or when the line is one word
        # already and merely sits outside the section.
        if why == _NO_STATUS_DETAIL:
            fix = "ADD one '- Status: <word>' line inside ## Meta"
        elif why.startswith(_STATUS_OUTSIDE_PREFIX):
            fix = ("MOVE that Status line into ## Meta, or restore the "
                   "'## Meta' heading above it — do NOT add a second Status "
                   "line")
        else:
            fix = ("MAKE the Status line in ## Meta one recognised word with "
                   "nothing after it")
        result["valid"] = False
        result["errors"].append(
            "Sprint status cannot be read while the sprint is dispatching "
            f"({why}), so the roster boundary was NOT checked. Do NOT "
            f"dispatch another iteration. {fix}. The word is 'running' only "
            "if this loop is the one dispatching — then re-run validate. If "
            "a person paused or finished the sprint, the word is theirs "
            "(paused, completed): END the loop now and do not re-run "
            "validate to continue. No target is retried because of this — "
            "`stuck` is unaffected."
        )
    elif boundary_refused:
        # The remediation branches on the CAUSE (review fix M2). One string for
        # both causes always said "restore the line", which on a REJECTED
        # boundary adds a SECOND field line and makes the state strictly worse on
        # every round: measured `rejected (not a canonical id)` → `2 field lines
        # found` → `3 field lines found`. This string lands in `errors`, step 4f
        # logs it into sprint_state.md, and the next iteration's agent acts on
        # it — so it is executable advice, and advice that degrades the file it
        # is repairing is a defect, not a wording nit.
        detail = boundary["detail"]
        if boundary["state"] == "indeterminate":
            # The remedy is the structure's own, and adds no field line:
            # "restore the field" on a document with two `## Meta` sections
            # or none is advice that cannot be followed correctly.
            cause = f"cannot be read ({detail})"
            remediation = (meta_structure_problem(sprint_text) or ("", "FIX the "
                           "structure of ## Meta"))[1]
        elif detail is None:
            cause = "absent from ## Meta"
            remediation = (
                "ADD '- Roster-Watermark: ISSUE-<max rostered ID at sprint "
                "start>' inside ## Meta"
            )
        else:
            cause = f"rejected ({detail})"
            remediation = (
                "MOVE the one '- Roster-Watermark:' line this file has into "
                "## Meta, outside any code fence — do NOT add a second field "
                "line, because two are refused as a duplicate"
            ) if detail == _OUTSIDE_META_DETAIL else (
                "FIX the '- Roster-Watermark:' line already in ## Meta so the "
                f"parser accepts it ({detail}) — do NOT add a second field line, "
                "because two are refused as a duplicate and every extra copy "
                "degrades this state further"
            )
        result["valid"] = False
        result["errors"].append(
            # "this sprint_state declares", not "## Meta declares" (review fix):
            # the arming predicate is document-wide, so the message must not
            # assert a location it no longer checks. `cause` still says
            # "absent from ## Meta", which is accurate — the FIELD is
            # ## Meta-scoped even though the Status that arms the check is not.
            f"Roster-Watermark {cause}: this sprint_state declares Status: "
            "running, so the sprint is dispatching with no scope boundary and "
            "above-boundary Board issues can be auto-targeted. Do NOT dispatch "
            f"another iteration. {remediation}. Then re-run validate. No target "
            "is retried because of this — `stuck` is unaffected."
        )

    print(json.dumps(result))
    if boundary_refused:
        return ROSTER_BOUNDARY_EXIT
    return 0 if result["valid"] else 1


# ── ISSUE-189: `## Meta` is written by this script ──────────────────
#
# Every detector above (ISSUE-069/078/080/188) catches what a phase
# executor's rewrite of sprint_state.md got wrong in `## Meta` AFTER it was
# written. These three commands stop it at the source: the orchestrator
# changes `Status` / `Iteration` with `set-meta`, saves the block before it
# dispatches an executor, and puts it back afterwards.

#: Exit class for "refused, nothing written". Distinct from 2 (missing file).
META_REFUSED_EXIT = 1

#: The values `set-meta --status` writes: the one that arms the boundary
#: check, and the terminal vocabulary `sprint_status` recognises.
META_STATUS_VALUES = tuple(sorted({"running"} | _SPRINT_TERMINAL_VALUES))

_ITERATION_VALUE_RE = re.compile(r"[0-9]{1,6} / [0-9]{1,6}\Z")
_ITERATION_FIELD_RE = re.compile(
    r"^[\s\u00a0\u200b>+*\-_~`]*iteration[*_~`\s\u00a0]*:", re.IGNORECASE
)

#: Bounds on a saved block. A real `## Meta` is under ten short lines.
_META_SAVE_MAX_BYTES = 16 * 1024
_META_SAVE_MAX_LINES = 64

#: A heading a rewrite turned `## Meta` into: renamed, re-levelled,
#: mis-cased, indented, or with its space dropped.
_META_LOOKALIKE_RE = re.compile(r"^\s*#{1,6}\s*(?:[^\W\d_]+\s+)?meta\s*$", re.IGNORECASE)


def _read_exact(path: Path) -> str:
    """The file's text with its line endings untouched."""
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def _write_atomic(path: Path, text: str, *, follow: bool = True) -> None:
    """Replace ``path`` with ``text``: a temporary file beside it, then a
    rename, so a reader sees the old content or the new and never half."""
    import stat
    import tempfile

    # Through a symlink to the file it names, and with that file's mode:
    # `mkstemp` creates 0600, and a rename over the link would leave the
    # real file untouched and a private copy in its place.
    if follow:
        path = Path(os.path.realpath(path))
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        if path.exists():
            os.chmod(tmp, stat.S_IMODE(path.stat().st_mode))
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _line_ending(line: str) -> str:
    return line[len(line.rstrip("\r\n")):]


def _meta_refusal(payload: dict, message: str) -> int:
    payload["error"] = message
    print(json.dumps(payload))
    print(f"Error: {message}", file=sys.stderr)
    return META_REFUSED_EXIT


def _set_meta_field(lines: list[str], start: int, end: int, fenced: list[bool],
                    field_re: re.Pattern, name: str, value: str) -> str | None:
    """Set one field inside ``lines[start:end]`` in place. Returns an error
    string, or None. ``lines`` keep their endings."""
    block_end = _meta_block_end(lines, start - 1)
    hits = [i for i in range(start, block_end) if field_re.match(lines[i])]
    stranded = [i for i in range(block_end, end)
                if not fenced[i] and field_re.match(lines[i])]
    if not hits and stranded:
        # Rewriting it would set the status on a line `meta-save` does not
        # cover; adding a second one would leave two.
        return (f"the {name} line in ## Meta ({_truncate_value(lines[stranded[0]].strip())!r}) "
                "is not among the field lines directly under the heading — "
                "MOVE it up to directly under `## Meta`, or reword it if it "
                "is a note, then run this again")
    if len(hits) > 1:
        return (f"{len(hits)} {name} lines found in ## Meta, expected one — "
                f"DELETE the extra {name} line(s), then run this again")
    if hits:
        index = hits[0]
        line = lines[index]
        head = line[:field_re.match(line).end()]
        lines[index] = f"{head} {value}{_line_ending(line) or chr(10)}"
        return None
    # No such line: add one at the end of the managed block, so that
    # `meta-save` covers it. (The end of the SECTION can be under a
    # sub-heading, which the saved block stops short of.)
    at = block_end
    ending = _line_ending(lines[start - 1]) or "\n"
    if at > 0 and not _line_ending(lines[at - 1]):
        lines[at - 1] += ending
    lines.insert(at, f"- {name}: {value}{ending}")
    return None


def _managed_status(lines: list[str]) -> str:
    """What the field lines directly under `## Meta` say the sprint's status
    is. The loop's decision to go on reads this and nothing else: not a
    `Status: running` in the notes, under a sub-heading, or in a fenced
    example — none of which `set-meta` writes or `meta-save` covers."""
    start, end = _meta_section_bounds(lines)
    if start == end:
        return SPRINT_UNKNOWN
    block = lines[start - 1:_meta_block_end(lines, start - 1)]
    # A stop beside a leftover `running` line is a stop: `sprint_status`
    # alone lets any running line win, which is the arming direction.
    if _terminal_status_line(_block_body(block)) is not None:
        return SPRINT_TERMINAL
    return sprint_status("".join(block), meta_only=True)[0]


def cmd_set_meta(args: argparse.Namespace) -> int:
    """Handler for 'set-meta' — change `Status` and/or `Iteration` in the one
    `## Meta` block, and nothing else in the file."""
    out: dict = {"written": False, "changed": [], "status": None, "error": None}
    path = Path(args.sprint_state)
    if not path.is_file():
        print(f"Error: {path} not found", file=sys.stderr)
        return 2
    if args.status is None and args.iteration is None:
        return _meta_refusal(out, "nothing to set: give --status and/or --iteration")
    if args.iteration is not None and not _ITERATION_VALUE_RE.match(args.iteration):
        return _meta_refusal(
            out, "--iteration must look like '3 / 20' (digits, space, slash, "
                 "space, digits)")
    text = _read_exact(path)
    problem = meta_structure_problem(text)
    if problem is not None:
        return _meta_refusal(
            out, f"## Meta cannot be edited ({problem[0]}). {problem[1]}, "
                 "then run this again")
    lines = text.splitlines(keepends=True)
    original = list(lines)
    for name, field_re, value in (
        ("Status", _SPRINT_STATUS_FIELD_RE, args.status),
        ("Iteration", _ITERATION_FIELD_RE, args.iteration),
    ):
        if value is None:
            continue
        start, end = _meta_section_bounds(lines)
        error = _set_meta_field(lines, start, end, _meta_fenced(lines),
                                field_re, name, value)
        if error is not None:
            return _meta_refusal(out, error)
        out["changed"].append(name)
    # What the sprint's status reads as AFTER this call — the loop stops
    # on anything but `running`, so a person's `paused` is honoured.
    out["status"] = _managed_status(lines)
    if lines == original:
        out["changed"] = []
        print(json.dumps(out))
        return 0
    _write_atomic(path, "".join(lines))
    out["written"] = True
    print(json.dumps(out))
    return 0


#: A list item `- name: value`. The name is anything without a colon, so `- Max iterations (cap): 20` is one.
_META_BULLET_FIELD_RE = re.compile(
    r"^[\s\u00a0\u200b>]*(?:[-*+]|[0-9]{1,3}[.)])[ \t]+(?P<name>[^:\n]{1,60}):"
)


def _is_meta_field(line: str) -> bool:
    """Whether ``line`` is a `## Meta` field line: a list item
    ``- name: value`` whose name does not carry an issue id, or any line the
    Status / Iteration / Roster-Watermark readers accept (so the block never
    stops short of a field those readers act on). ``- ISSUE-004: 3
    consecutive failures``, ``- [iteration 1] ISSUE-050: found``, a sentence
    (``Note: …`` without a list marker), a table row, a heading and a fence
    are not field lines."""
    if (_SPRINT_STATUS_FIELD_RE.match(line) or _ITERATION_FIELD_RE.match(line)
            or _WATERMARK_FIELD_RE.match(line)):
        return True
    hit = _META_BULLET_FIELD_RE.match(line)
    return bool(hit) and not _ROSTER_ID_RE.search(hit.group("name"))


def _meta_block_end(lines: list[str], heading: int) -> int:
    """The end of the MANAGED block that starts at ``heading``: the heading
    and the field lines (`_is_meta_field`) under it, with any blank
    lines between them. It ends before the first line that is neither.

    Three earlier extents each lost something (ISSUE-189 review): up to the
    next ``## `` deleted the roster when the following heading was
    re-levelled; up to the first blank line duplicated every field when an
    executor put a blank line under the heading; "every line directly
    under" swallowed a table whose heading and blank line had been dropped.
    Nothing outside this run of lines is written or removed by
    `meta-restore`.
    """
    end = index = heading + 1
    while index < len(lines):
        line = lines[index]
        if _is_meta_field(line):
            index += 1
            end = index
        elif not line.strip():
            index += 1
        else:
            break
    return end


def _meta_blocks(lines: list[str]) -> list[tuple[int, int]]:
    """``(heading_index, end)`` of the managed block under every ``## Meta``
    heading that is outside a code fence."""
    return [(heading, _meta_block_end(lines, heading))
            for heading in _meta_heading_lines(lines)]


def _block_body(lines: list[str]) -> list[str]:
    """The block's lines without endings and without blank lines. Blank
    lines inside the block are layout: they are neither saved nor restored,
    and a block that differs only in them is not a changed block."""
    return [line.rstrip("\r\n") for line in lines if line.strip()]


def _saved_block_problem(text: str) -> str | None:
    """Why ``text`` is not one managed ``## Meta`` block, or None.

    The saved block is workspace state read back later, so it is validated
    as input: being stored where the save step writes does not make it a
    `## Meta` block.
    """
    if len(text.encode("utf-8", errors="replace")) > _META_SAVE_MAX_BYTES:
        return f"it is larger than {_META_SAVE_MAX_BYTES} bytes"
    if any(sep in text for sep in _AMBIGUOUS_LINE_SEPARATORS):
        return "it contains a non-newline line separator"
    raw = text.splitlines()
    while raw and not raw[-1].strip():
        raw.pop()
    body = _block_body(raw)
    if not raw or raw[0].rstrip() != "## Meta":
        return "its first line is not `## Meta`"
    if len(raw) != len(body):
        return "it contains a blank line"
    if len(body) > _META_SAVE_MAX_LINES:
        return f"it has more than {_META_SAVE_MAX_LINES} lines"
    if len(body) < 2:
        return "it has no `Name: value` line under the heading"
    if _meta_block_end(body, 0) != len(body):
        return ("it is more than a `## Meta` heading and the `Name: value` "
                "lines under it")
    return None


def _status_lines(body: list[str]) -> list[int]:
    return [i for i, line in enumerate(body) if _SPRINT_STATUS_FIELD_RE.match(line)]


def _terminal_status_line(body: list[str]) -> str | None:
    """The block's first ``Status`` line that says the sprint is stopped
    (a person who adds ``Status: paused`` above the old line has paused it):
    its value starts with a terminal word and does not mention ``running``
    (`status_is_annotated_terminal`'s rule — ``paused (until Monday)`` is a
    pause). Else None."""
    for index in _status_lines(body):
        line = body[index]
        value = line[_SPRINT_STATUS_FIELD_RE.match(line).end():].lower()
        head = _PHASE_HEAD_RE.match(value)
        if head and head.group(1) in _SPRINT_TERMINAL_VALUES and "running" not in value:
            return line
    return None


def _consume(snapshot: Path) -> None:
    """Delete the saved block once it has been applied. A saved block that
    is still on disk then means exactly one thing — a phase was dispatched
    and its restore never ran — which is what lets a resume restore from
    it without undoing edits a person made after the loop stopped."""
    try:
        snapshot.unlink()
    except OSError:
        pass


def _meta_command(handler):
    """Turn an I/O failure inside a meta command into its documented
    refusal: JSON with ``error`` on stdout, the same text on stderr, exit
    `META_REFUSED_EXIT`. A traceback exits 1 too, and reads as a refusal
    with nothing to follow."""
    def wrapped(args: argparse.Namespace) -> int:
        try:
            return handler(args)
        except (OSError, UnicodeError) as exc:
            return _meta_refusal(
                {"error": None},
                f"{type(exc).__name__} while reading or writing: "
                f"{_truncate_value(str(exc))}. Nothing was changed by this "
                "command beyond what it already reported")
    wrapped.__doc__ = handler.__doc__
    return wrapped


@_meta_command
def cmd_meta_save(args: argparse.Namespace) -> int:
    """Handler for 'meta-save' — copy the managed `## Meta` block to a file
    the orchestrator restores from after a phase executor has run."""
    out: dict = {"saved": False, "lines": 0, "error": None}
    path = Path(args.sprint_state)
    snapshot = Path(args.snapshot)
    if not path.is_file():
        print(f"Error: {path} not found", file=sys.stderr)
        return 2

    def refuse(message: str) -> int:
        # A refused save must not leave an OLDER block behind as the one
        # the next restore trusts.
        try:
            if snapshot.is_file() or snapshot.is_symlink():
                snapshot.unlink()
        except OSError:
            pass
        return _meta_refusal(out, message)

    text = _read_exact(path)
    problem = meta_structure_problem(text)
    if problem is not None:
        return refuse(f"## Meta was not saved ({problem[0]}). {problem[1]}, "
                      "then run this again")
    lines = text.splitlines(keepends=True)
    status = _managed_status(lines)
    if status != SPRINT_RUNNING:
        # A block is saved for a dispatch, and a dispatch needs a running
        # sprint. Saving a stopped one would leave a block on disk that a
        # later resume restores over whatever a person edits meanwhile.
        return refuse(f"## Meta was not saved: its Status reads {status}, "
                      "not running. A block is saved only right before a "
                      "phase executor is dispatched — do not dispatch")
    heading, end = _meta_blocks(lines)[0]
    block = "\n".join(_block_body(lines[heading:end])) + "\n"
    problem_text = _saved_block_problem(block)
    if problem_text is not None:
        return refuse(f"## Meta was not saved: {problem_text}. Fix that in "
                      "## Meta, then run this again")
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    # The saved block is the kit's own file: a link there is replaced, not
    # followed, so the save cannot overwrite what the link names — and the
    # restore, which refuses a link, can read what was saved.
    _write_atomic(snapshot, block, follow=False)
    out["saved"] = True
    out["lines"] = block.count("\n")
    print(json.dumps(out))
    return 0


#: What a refused restore says next. It must not send the reader to
#: `meta-save`: after a phase executor has run, saving stores the block as
#: the executor left it, and the restore that follows then reports it clean.
_NOT_RESTORED_ADVICE = (
    "Nothing was restored. Do NOT run meta-save now — it would save the "
    "block as it is. Go on to validate, which checks ## Meta")


@_meta_command
def cmd_meta_restore(args: argparse.Namespace) -> int:
    """Handler for 'meta-restore' — make the sprint_state's managed `## Meta`
    block the saved one again, and the only one."""
    out: dict = {"restored": False, "changes": [], "error": None}
    path = Path(args.sprint_state)
    snapshot = Path(args.snapshot)
    if not path.is_file():
        print(f"Error: {path} not found", file=sys.stderr)
        return 2
    try:
        if not snapshot.is_file() or snapshot.is_symlink():
            raise OSError("not a regular file")
        if snapshot.stat().st_size > _META_SAVE_MAX_BYTES:
            raise ValueError(f"it is larger than {_META_SAVE_MAX_BYTES} bytes")
        saved_text = _read_exact(snapshot)
    except (OSError, ValueError) as exc:
        return _meta_refusal(
            out, f"the saved ## Meta block at {snapshot} cannot be used "
                 f"({_truncate_value(str(exc))}); sprint_state was not changed. "
                 + _NOT_RESTORED_ADVICE)
    problem = _saved_block_problem(saved_text)
    if problem is not None:
        return _meta_refusal(
            out, f"the saved ## Meta block at {snapshot} cannot be used "
                 f"({problem}); sprint_state was not changed. "
                 + _NOT_RESTORED_ADVICE)
    saved = _block_body(saved_text.splitlines())

    text = _read_exact(path)
    lines = text.splitlines(keepends=True)
    ending = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    blocks = _meta_blocks(lines)
    fenced = _meta_fenced(lines)

    if not blocks:
        # The heading itself was rewritten. A heading that still looks like
        # it is taken for it only when it is the ONLY one and the lines
        # under it include one of the saved field lines — `### PR Meta`
        # over somebody's notes is not the sprint's Meta.
        fields = set(saved[1:])
        lookalikes = []
        for index, line in enumerate(lines):
            if fenced[index] or not _META_LOOKALIKE_RE.match(line):
                continue
            end = _meta_block_end(lines, index)
            if fields & set(_block_body(lines[index + 1:end])):
                lookalikes.append((index, end))
        if len(lookalikes) == 1:
            blocks = lookalikes
            out["changes"].append(
                "restored the heading `## Meta` (found "
                f"{_truncate_value(lines[blocks[0][0]].strip())!r})")

    if blocks:
        heading, end = blocks[0]
        current = _block_body(lines[heading:end])
        # A terminal Status that appeared while the saved one says running
        # is a person (or the executor) stopping the sprint. Undoing it
        # would restart dispatch against their word, so it is kept: the
        # direction that stops.
        kept = _terminal_status_line(current)
        saved_status = _status_lines(saved)
        if kept is not None and len(saved_status) == 1 and kept != saved[saved_status[0]] \
                and _terminal_status_line(saved) is None:
            saved = list(saved)
            saved[saved_status[0]] = kept
            out["changes"].append(
                f"kept: {_truncate_value(kept)!r} (a Status that stops the "
                "sprint is not undone)")
        if len(blocks) == 1 and current == saved:
            # Nothing to write. (A look-alike heading never gets here: its
            # first line is not `## Meta`.)
            _consume(snapshot)
            print(json.dumps(out))
            return 0
        block = [line + ending for line in saved]
        dropped = [line for line in saved if line not in current]
        added = [line for line in current if line not in saved]
        for label, group in (("put back", dropped), ("removed", added)):
            for line in group[:5]:
                out["changes"].append(f"{label}: {_truncate_value(line)!r}")
            if len(group) > 5:
                out["changes"].append(f"{label}: and {len(group) - 5} more line(s)")
        if not dropped and not added and current != saved:
            out["changes"].append("restored the order of the ## Meta lines")
        new = lines[:heading] + block + lines[end:]
        # Later `## Meta` blocks go, last first so indexes stay valid.
        offset = len(block) - (end - heading)
        lost = [line for extra_heading, extra_end in blocks[1:]
                for line in _block_body(lines[extra_heading + 1:extra_end])
                if line not in saved]
        for extra_heading, extra_end in reversed(blocks[1:]):
            first, last = extra_heading + offset, extra_end + offset
            # Take the blank line before it too when one would otherwise be
            # left doubled, or dangling at the end of the file.
            if (first > 0 and not new[first - 1].strip()
                    and (last >= len(new) or not new[last].strip())):
                first -= 1
            del new[first:last]
        if len(blocks) > 1:
            out["changes"].append(
                f"removed {len(blocks) - 1} extra ## Meta block(s)")
            for line in lost[:5]:
                out["changes"].append(
                    f"removed with it: {_truncate_value(line)!r}")
            if len(lost) > 5:
                out["changes"].append(
                    f"removed with it: and {len(lost) - 5} more line(s)")
    else:
        # Nothing to replace: put the block under the title line.
        block = [line + ending for line in saved]
        at = 1 if lines and lines[0].startswith("# ") else 0
        follows_blank = at < len(lines) and not lines[at].strip()
        new = (lines[:at] + ([ending] if at else []) + block
               + ([] if follows_blank else [ending]) + lines[at:])
        out["changes"].append(
            "inserted the ## Meta block — none was found, so if an old block "
            "remains under another heading, delete it")
    _write_atomic(path, "".join(new))
    _consume(snapshot)
    out["restored"] = True
    print(json.dumps(out))
    return 0


def cmd_ship_merge_decision(args: argparse.Namespace) -> int:
    """Handler for 'ship-merge-decision' — idempotent merge guard (ISSUE-052).

    Emits the JSON decision (``skip`` if the PR is already merged, else ``merge``)
    that the ship executor consults before running ``gh pr merge``, so crash
    recovery in the ship window never attempts a second merge. Always exits 0 —
    a ``gh``-indeterminate probe yields ``merge`` and lets the real merge surface
    any failure.
    """
    issue_id, branch = _board_issue(args)
    print(json.dumps(ship_merge_decision(args.pr, branch, issue_id=issue_id)))
    return 0


def _registry_path(args: argparse.Namespace) -> Path:
    """``--issues``, or ``./issues.md`` — read from the MAIN checkout when
    the working directory is inside a linked worktree. The registry is
    edited on main only, so a worktree's copy is the one as of its branch
    point: a row's ``Branch:`` there is whatever it was before
    ``/implement`` filled it in.

    The same relative place is kept (a project in ``tools/app/`` of a
    larger repository reads ``<main>/tools/app/issues.md``). A worktree
    created outside the main checkout's tree resolves to itself, and its
    own copy is read.
    """
    given = getattr(args, "issues", None)
    if given:
        return Path(given)
    here = Path("issues.md")
    try:
        cwd = Path.cwd().resolve()
        top = next((d for d in (cwd, *cwd.parents) if (d / ".git").exists()), None)
        if top is None or (top / ".git").is_dir():
            return here  # not a linked worktree
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import kit_telemetry
        main = kit_telemetry._main_repo_root(cwd)
    except (OSError, RuntimeError, ValueError, ImportError):
        return here
    if main is None or main == top:
        return here
    return main / cwd.relative_to(top) / "issues.md"


def _board_issue(args: argparse.Namespace) -> tuple[str, str]:
    """``(issue id, its Board Branch:)`` for ``--issue``; ``""`` for what is
    not known. Never raises: this subcommand always exits 0."""
    issue_id = getattr(args, "issue", None) or ""
    if not _ROSTER_ID_RE.fullmatch(issue_id):
        if issue_id:
            print(f"Warning: --issue {_echo(issue_id)} is not an issue id",
                  file=sys.stderr)
        return "", ""
    path = _registry_path(args)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except (OSError, ValueError) as exc:
        print(f"Warning: cannot read {_echo(str(path))}: "
              f"{exc.__class__.__name__}", file=sys.stderr)
        return issue_id, ""
    meta = parse_issues_metadata(text)
    if issue_id not in meta:
        # `ISSUE-77` for `ISSUE-077`: well formed, and nobody's.
        print(f"Warning: {issue_id} has no row in {_echo(str(path))}",
              file=sys.stderr)
    return issue_id, meta.get(issue_id, {}).get("branch", "")


# ── CLI entry point ─────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Sprint pipeline queue computation and transition validation",
    )
    subparsers = parser.add_subparsers(dest="command")

    # next-action subcommand
    na = subparsers.add_parser(
        "next-action",
        help="Compute the highest-priority action from sprint state",
    )
    na.add_argument(
        "--sprint-state",
        required=True,
        help="Path to docs/sprint_state.md",
    )
    na.add_argument(
        "--issues",
        required=True,
        help="Path to issues.md",
    )
    na.add_argument(
        "--max-parallel",
        type=int,
        default=3,
        help="Maximum issues to process in parallel (default: 3)",
    )
    na.add_argument(
        "--no-check-merged",
        action="store_true",
        help=(
            "Skip the ISSUE-052 `gh pr view` merge-state probe for reviewed "
            "issues (offline / deterministic runs). Reviewed issues then always "
            "propose SHIP (phase-only), never FINALIZE."
        ),
    )

    # validate subcommand
    va = subparsers.add_parser(
        "validate",
        help="Verify that phase transitions occurred",
    )
    va.add_argument(
        "--sprint-state",
        required=True,
        help="Path to docs/sprint_state.md",
    )
    va.add_argument(
        "--action",
        required=True,
        choices=["SHIP", "REVIEW", "IMPLEMENT", "PIPELINE", "FINALIZE"],
        help="The action that was executed",
    )
    va.add_argument(
        "--targets",
        required=True,
        help="Comma-separated issue IDs (e.g. ISSUE-001,ISSUE-002)",
    )
    va.add_argument(
        "--dispatching",
        action="store_true",
        help="The caller is a sprint loop that is dispatching: refuse "
             "(exit 3) when the sprint's Status cannot be read, instead of "
             "warning",
    )
    # `default=None`, deliberately NOT "issues.md" (ISSUE-078): a CWD-dependent
    # default would make the acceptance verdict depend on where the process was
    # started. Omitting it skips only the Board-range ceiling check, exactly as
    # `parse_roster_watermark` already skips it when no Board id is parseable.
    va.add_argument(
        "--issues",
        default=None,
        help=(
            "Path to issues.md. Optional: supplies the Board-range check for the "
            "ISSUE-078 `roster_boundary` leg. Without it (or with a path that "
            "does not exist) a boundary ABOVE the highest Board id is not "
            "detected here, while every other acceptance rule still applies — "
            "pass it (sprint step 4f does) for full parity with `next-action`."
        ),
    )

    # ship-merge-decision subcommand (ISSUE-052 idempotent merge guard)
    sm = subparsers.add_parser(
        "set-meta",
        help="Set Status and/or Iteration in the one ## Meta block",
    )
    sm.add_argument("--sprint-state", required=True,
                    help="Path to docs/sprint_state.md")
    sm.add_argument("--status", choices=META_STATUS_VALUES, default=None,
                    help="The sprint's status, one recognised word")
    sm.add_argument("--iteration", default=None,
                    help="Iteration as 'N / MAX', e.g. '3 / 20'")
    for name, text in (
        ("meta-save", "Save the ## Meta block before dispatching a phase executor"),
        ("meta-restore", "Put the saved ## Meta block back, as the only one"),
    ):
        mp = subparsers.add_parser(name, help=text)
        mp.add_argument("--sprint-state", required=True,
                        help="Path to docs/sprint_state.md")
        mp.add_argument("--snapshot", required=True,
                        help="Path of the saved block, e.g. "
                             ".claude/run/sprint_meta.md")

    smd = subparsers.add_parser(
        "ship-merge-decision",
        help="Emit skip/merge for a PR so ship recovery never re-merges",
    )
    smd.add_argument(
        "--pr",
        required=True,
        help="PR ref (number or URL) to probe for an already-merged state",
    )
    smd.add_argument(
        "--issue",
        default=None,
        help=(
            "The issue being shipped (ISSUE-NNN). A merged PR counts as this "
            "issue's when its branch names the issue or is the issue's Board "
            "`Branch:`. Without it a merged PR is `stop`, never `skip`."
        ),
    )
    smd.add_argument(
        "--issues",
        default=None,
        help="Path to issues.md (default: the main checkout's, also when "
             "run from a worktree)",
    )

    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2

    if not args.command:
        parser.print_help()
        return 2

    if args.command == "next-action":
        return cmd_next_action(args)
    elif args.command == "validate":
        return cmd_validate(args)
    elif args.command == "set-meta":
        return _meta_command(cmd_set_meta)(args)
    elif args.command == "meta-save":
        return cmd_meta_save(args)
    elif args.command == "meta-restore":
        return cmd_meta_restore(args)
    elif args.command == "ship-merge-decision":
        return cmd_ship_merge_decision(args)

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
