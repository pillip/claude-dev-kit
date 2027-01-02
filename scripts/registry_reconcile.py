#!/usr/bin/env python3
"""Finish the registry record of a PR that was merged outside `/ship` (ISSUE-198).

Usage:
    python3 scripts/registry_reconcile.py <issues.md>            # dry run
    bash scripts/registry_edit.sh issues.md -- \\
        python3 scripts/registry_reconcile.py --apply issues.md  # write, under the lock

Since ISSUE-105, `/implement` leaves `Status: doing` with the PR recorded and
`/ship` writes `done` and ticks the Board after the merge. A PR merged any
other way (the GitHub UI, a standalone `/implement` merged by hand) stays
`doing`. For every issue with a `PR:` field this asks `gh` for the PR's state
and head branch, and plans:

  - `doing` + merged           -> `Status: done`, Board box ticked
  - `done`  + merged + unticked -> Board box ticked
  - `doing` + merged from `issue/<ID>-spec` -> nothing: a spec-only PR
    merges no implementation, so the issue stays `doing` (as `ship/registry`
    requires)
  - `doing` + closed unmerged  -> reported, not written: the owner decides
    between `backlog` and a new PR
  - open, or `gh` cannot say   -> nothing; the latter is reported

Only the `- Status:` line and the issue's Board lines change. `--apply`
re-reads the file and changes a record only if it is still in the state the
plan saw.

Exit 0: ran (changes planned or applied, or none). Exit 2: the file could not
be read or compared record by record, or no argument.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import registry_regression as rr  # noqa: E402

_PR_NUMBER_RE = re.compile(r"(?:/pull/|#|^)\s*(\d+)\b")


def pr_number(field: str) -> str | None:
    """The PR number in a `PR:` field — `249`, `#185 (squash eb4ad85)` or a
    pull URL — or None."""
    m = _PR_NUMBER_RE.search(field.strip())
    return m.group(1) if m else None


def _gh_pr(number: str, cwd: Path) -> dict | None:
    """`{"state": ..., "headRefName": ...}` for a PR, or None when `gh`
    cannot say (not installed, not logged in, no such PR). The one seam to
    the network."""
    try:
        result = subprocess.run(
            ["gh", "pr", "view", number, "--json", "state,headRefName"],
            cwd=str(cwd), capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout)
    except ValueError:
        return None
    return data if isinstance(data, dict) and "state" in data else None


def plan(text: str, cwd: Path) -> tuple[list[tuple[str, str, str]], list[str]]:
    """`(changes, reports)`. A change is `(issue, what, reason)` with `what`
    in {"done+tick", "tick"}; a report is a line for the owner."""
    issues, _board = rr.parse(text)
    board = {}
    for iid, ticked in rr.board_entries(text):
        board[iid] = board.get(iid, True) and ticked      # every line ticked
    number = lambda iid: int(iid.split("-")[1])
    changes: list[tuple[str, str, str]] = []
    reports: list[str] = []
    for iid in sorted(issues, key=number):
        fields = issues[iid]
        state = rr._state(fields.get("Status", ""))
        if rr._unset(fields.get("PR", "")):
            continue
        if state not in ("doing", "done") or (state == "done" and board.get(iid, True)):
            continue
        pr = pr_number(fields["PR"])
        if pr is None:
            reports.append(f"{iid}: PR field {fields['PR']!r} names no PR number")
            continue
        info = _gh_pr(pr, cwd)
        if info is None:
            reports.append(f"{iid}: cannot read PR #{pr} with `gh` — not changed")
            continue
        head = info.get("headRefName", "")
        if info["state"] == "MERGED":
            if state == "doing" and head == f"issue/{iid}-spec":
                continue
            what = "done+tick" if state == "doing" else "tick"
            changes.append((iid, what, f"PR #{pr} merged from {head or '(unknown branch)'}"))
        elif info["state"] == "CLOSED" and state == "doing":
            reports.append(f"{iid}: PR #{pr} was closed without merging — set "
                           f"`Status: backlog` or record a new PR (not changed)")
    return changes, reports


def apply(text: str, changes: list[tuple[str, str, str]]) -> tuple[str, list[str]]:
    """The text with `changes` made, and the issues skipped because they are
    no longer in the state the plan saw."""
    issues, _ = rr.parse(text)
    status_line, board_lines = rr.locate(text)
    lines = rr.lines_of(text)
    skipped = []
    for iid, what, _reason in changes:
        state = rr._state(issues.get(iid, {}).get("Status", ""))
        expected = "doing" if what == "done+tick" else "done"
        if state != expected or iid not in board_lines:
            skipped.append(iid)
            continue
        if what == "done+tick":
            lines[status_line[iid]] = "- Status: done"
        for index in board_lines[iid]:
            lines[index] = re.sub(r"^- \[ \]", "- [x]", lines[index], count=1)
    return "\n".join(lines), skipped


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    write = "--apply" in args
    args = [a for a in args if a != "--apply"]
    if len(args) != 1:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    path = Path(args[0])
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Error: cannot read {path} ({exc})", file=sys.stderr)
        return 2
    why = rr.unreadable(text)
    if why:
        print(f"Error: {path} cannot be reconciled: {why}", file=sys.stderr)
        return 2
    changes, reports = plan(text, path.resolve().parent)
    for iid, what, reason in changes:
        action = "doing -> done, Board ticked" if what == "done+tick" else "Board ticked"
        print(f"{'APPLY' if write else 'PLAN'}: {iid}: {action} ({reason})")
    for line in reports:
        print(f"REPORT: {line}")
    if not changes and not reports:
        print("Nothing to reconcile: every issue with a merged PR is done and ticked.")
    if write and changes:
        # Re-read: under the lock the file may have moved since the plan.
        new_text, skipped = apply(path.read_text(encoding="utf-8"), changes)
        path.write_text(new_text, encoding="utf-8")
        for iid in skipped:
            print(f"SKIPPED: {iid}: no longer in the state the plan saw")
        print(f"Applied {len(changes) - len(skipped)} change(s) to {path}.")
    elif changes:
        print("Dry run — nothing written. Re-run with --apply (through "
              "scripts/registry_edit.sh) to write.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
