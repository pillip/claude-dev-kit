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
  - open                       -> nothing
  - reported, never written: a PR closed unmerged; a PR `gh` cannot read; a
    `PR:` field naming no PR or more than one; a merged head branch that is
    not the issue's (not its `Branch:` field, not `issue/<ID>-…`); a `done`
    whose Status is decorated (`ship/registry` wants exactly `done`) or whose
    PR was spec-only (it wants `doing` there)

Only the `- Status:` line (rewritten to exactly `- Status: done`, so an
annotation on it is dropped) and the issue's Board lines change; line
endings are kept. Run it from the main checkout: `registry_edit.sh` locks
main's issues.md. `--apply` re-reads the file after planning and writes
nothing if it changed.

Exit 0: nothing to report (changes planned or applied, or none needed).
Exit 1: at least one REPORT line, or the file changed between plan and
apply — an owner must look. Exit 2: the file could not be read or compared
record by record, or bad arguments.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import registry_regression as rr  # noqa: E402

_URL_RE = re.compile(r"https?://\S+/pull/(\d+)\S*")
_HASH_RE = re.compile(r"(?<![\w/])#(\d+)\b")


def pr_ref(field: str) -> tuple[str | None, str]:
    """`(ref, why)`: what to hand `gh pr view` for a `PR:` field — a pull URL
    as written (so `gh` reads the repository it names), else the number of a
    `#N` or a bare `N` — or `(None, reason)` when the field names no PR or
    more than one (PR #252 review: a date's digits are not a PR)."""
    value = field.strip()
    urls = _URL_RE.findall(value)
    hashes = _HASH_RE.findall(value)
    numbers = set(urls) | set(hashes)
    if re.fullmatch(r"\d+", value):
        return value, ""
    if len(numbers) > 1 or len(_URL_RE.findall(value)) > 1:
        return None, f"names more than one PR ({', '.join(sorted(numbers, key=int))})"
    if urls:
        return _URL_RE.search(value).group(0), ""
    if hashes:
        return hashes[0], ""
    return None, "names no PR"


def pr_number(field: str) -> str | None:
    """The PR number a `PR:` field names, or None."""
    ref, _ = pr_ref(field)
    if ref is None:
        return None
    return ref if ref.isdigit() else _URL_RE.match(ref).group(1)


def _gh_pr(ref: str, cwd: Path) -> dict | None:
    """`{"state": ..., "headRefName": ...}` for a PR, or None when `gh`
    cannot say (not installed, not logged in, no such PR). The one seam to
    the network."""
    try:
        result = subprocess.run(
            ["gh", "pr", "view", ref, "--json", "state,headRefName"],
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
    board: dict[str, bool] = {}
    for iid, ticked in rr.board_entries(text):
        board[iid] = board.get(iid, True) and ticked      # every line ticked
    number = lambda iid: int(iid.split("-")[1])
    changes: list[tuple[str, str, str]] = []
    reports: list[str] = []
    for iid in sorted(issues, key=number):
        fields = issues[iid]
        status = fields.get("Status", "")
        state = rr._state(status)
        if rr._unset(fields.get("PR", "")):
            continue
        # `done` with every Board line ticked (or none) is finished: not asked.
        if state not in ("doing", "done") or (state == "done" and board.get(iid, True)):
            continue
        ref, why = pr_ref(fields["PR"])
        if ref is None:
            reports.append(f"{iid}: PR field {fields['PR']!r} {why} — not changed")
            continue
        shown = ref if ref.isdigit() else pr_number(fields["PR"])
        info = _gh_pr(ref, cwd)
        if info is None:
            reports.append(f"{iid}: cannot read PR #{shown} with `gh` — not changed")
            continue
        head = info.get("headRefName") or ""
        if info["state"] == "OPEN":
            continue
        if info["state"] != "MERGED":
            reports.append(f"{iid}: PR #{shown} was closed without merging — "
                           + ("set `Status: backlog` or record a new PR" if state == "doing"
                              else "Status says done; check the record")
                           + " (not changed)")
            continue
        branch = fields.get("Branch", "").strip().strip("`")
        if head != branch and not head.startswith(f"issue/{iid}-"):
            reports.append(f"{iid}: PR #{shown} was merged from {head or '(unknown branch)'!r}, "
                           f"not this issue's branch — not changed")
            continue
        spec_only = head == f"issue/{iid}-spec"
        if state == "doing":
            if not spec_only:
                changes.append((iid, "done+tick", f"PR #{shown} merged from {head}"))
        elif spec_only:
            reports.append(f"{iid}: Status is done but PR #{shown} is spec-only "
                           f"(`ship/registry` requires doing) — not changed")
        elif status.strip() != "done":
            reports.append(f"{iid}: Status {status!r} is not exactly `done` "
                           f"(`ship/registry` requires it) — not changed")
        else:
            changes.append((iid, "tick", f"PR #{shown} merged from {head}"))
    return changes, reports


def apply(text: str, changes: list[tuple[str, str, str]]) -> str:
    """The text with `changes` made: the Status line of a `done+tick`, and
    every Board line of each issue. Line endings are kept."""
    status_line, board_lines = rr.locate(text)
    lines = rr.lines_of(text)
    for iid, what, _reason in changes:
        if what == "done+tick":
            index = status_line[iid]
            ending = "\r" if lines[index].endswith("\r") else ""
            lines[index] = "- Status: done" + ending
        for index in board_lines.get(iid, []):
            lines[index] = re.sub(r"^- \[ \]", "- [x]", lines[index])
    return "\n".join(lines)


def _read(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as handle:
        return handle.read()


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    write = "--apply" in args
    args = [a for a in args if a != "--apply"]
    if len(args) != 1 or args[0].startswith("-"):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    path = Path(args[0])
    try:
        text = _read(path)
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
        print(f"PLAN: {iid}: {action} ({reason})")
    for line in reports:
        print(f"REPORT: {line}")
    if not changes and not reports:
        print("Nothing to reconcile: every issue with a merged PR is done and ticked.")
    if write and changes:
        # Under the lock nothing should have moved; if something did (a
        # writer that skipped the lock), the plan is stale: write nothing.
        if _read(path) != text:
            print(f"Error: {path} changed while the plan was made — nothing "
                  f"written; re-run.", file=sys.stderr)
            return 1
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.write(apply(text, changes))
        print(f"Applied {len(changes)} change(s) to {path}.")
    elif changes:
        print("Dry run — nothing written. Re-run with --apply (through "
              "scripts/registry_edit.sh, from the main checkout) to write.")
    return 1 if reports else 0


if __name__ == "__main__":
    raise SystemExit(main())
