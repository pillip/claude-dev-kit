#!/usr/bin/env python3
"""Refuse an `issues.md` in which a record moved backwards (ISSUE-143, SPEC-143).

Usage:
    python3 scripts/registry_regression.py <base issues.md> <merged issues.md>

`base` is the file on the merge target; `merged` is the file the merge would
produce. A squash merge replays one branch's view of `issues.md`, and a
branch that resolved a conflict by keeping its own copy deletes what the
target recorded since. Each issue's shape stays valid, so
`validate_issues.py` cannot see it: this compares the two versions.

Reported, per issue, naming both values:
  - an issue the base has and the merged file lacks;
  - a `Status` that left `done` or `drop`;
  - a Board box that went from `[x]` to `[ ]`, or a Board entry that is gone;
  - a `Spec`, `PR`, `Branch` or `GH-Issue` the base had set and the merged
    file has empty (or `none`).

Not reported: a forward Status change, a new issue, a changed title or body.
Text the target added inside an issue body and the merge dropped is NOT
detected (SPEC-143, Trade-offs).

Exit 0: nothing moved backwards. Exit 1: something did. Exit 2: a file
could not be read, or the base holds no issue at all.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

#: A record in one of these states is finished; leaving it is the regression.
TERMINAL = ("done", "drop")
#: Fields that identify delivered work. Set on the base and empty after the
#: merge is the `Spec:` revert PR #181 made.
IDENTITY_FIELDS = ("Spec", "PR", "Branch", "GH-Issue")

_SECTION_RE = re.compile(r"(?=^### ISSUE-\d+:)", re.MULTILINE)
_HEADER_RE = re.compile(r"^### (ISSUE-\d+):")
_BOARD_RE = re.compile(r"^- \[([ xX])\] (ISSUE-\d+):", re.MULTILINE)


def _field(section: str, name: str) -> str:
    match = re.search(rf"^- {re.escape(name)}:[ \t]*(.*)$", section, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _state(status: str) -> str:
    """The first word of a Status value, lowercased: `drop (superseded …)`
    is `drop`."""
    words = status.lower().split()
    return words[0] if words else ""


def _unset(value: str) -> bool:
    return value.strip().lower() in ("", "none")


def parse(text: str) -> tuple[dict[str, dict[str, str]], dict[str, bool]]:
    """`(issues, board)`: each issue's Status and identity fields by id, and
    each Board entry's checked state by id."""
    issues: dict[str, dict[str, str]] = {}
    for section in _SECTION_RE.split(text):
        header = _HEADER_RE.match(section)
        if not header:
            continue
        fields = {name: _field(section, name) for name in IDENTITY_FIELDS}
        fields["Status"] = _field(section, "Status")
        # A duplicated id keeps its first section, as `validate_issues` reads it.
        issues.setdefault(header.group(1), fields)
    board: dict[str, bool] = {}
    for box, issue_id in _BOARD_RE.findall(text):
        board.setdefault(issue_id, box.lower() == "x")
    return issues, board


def regressions(base_text: str, merged_text: str) -> list[str]:
    """One line per record that moved backwards from `base` to `merged`."""
    base, base_board = parse(base_text)
    merged, merged_board = parse(merged_text)
    found: list[str] = []
    for issue_id, was in base.items():
        now = merged.get(issue_id)
        if now is None:
            found.append(
                f"{issue_id}: the target has this issue (Status: "
                f"{was['Status'] or '(none)'}) and the merged file does not")
            continue
        if _state(was["Status"]) in TERMINAL and _state(now["Status"]) not in TERMINAL:
            found.append(
                f"{issue_id}: Status went from '{was['Status']}' on the target "
                f"to '{now['Status'] or '(none)'}' in the merged file")
        for name in IDENTITY_FIELDS:
            if not _unset(was[name]) and _unset(now[name]):
                found.append(
                    f"{issue_id}: {name} went from '{was[name]}' on the target "
                    f"to '{now[name] or '(empty)'}' in the merged file")
    for issue_id, checked in base_board.items():
        if issue_id not in merged_board:
            found.append(
                f"{issue_id}: the target's Board lists it "
                f"({'[x]' if checked else '[ ]'}) and the merged Board does not")
        elif checked and not merged_board[issue_id]:
            found.append(
                f"{issue_id}: its Board box went from [x] on the target to [ ] "
                "in the merged file")
    return found


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        base_text = Path(args[0]).read_text(encoding="utf-8")
        merged_text = Path(args[1]).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"registry_regression: could not read a file: {exc}", file=sys.stderr)
        return 2
    if not parse(base_text)[0]:
        # "Nothing moved backwards" and "there was nothing to compare" are
        # different answers; a wrong path must not read as a pass.
        print(f"registry_regression: {args[0]} holds no `### ISSUE-N:` section, "
              "so there is nothing to compare against", file=sys.stderr)
        return 2
    found = regressions(base_text, merged_text)
    if not found:
        print("registry_regression: no record moved backwards")
        return 0
    print(f"registry_regression: {len(found)} record(s) moved backwards "
          f"between {args[0]} and {args[1]}:")
    for line in found:
        print(f"  - {line}")
    print("The branch's copy of issues.md is older than the target's. Merge the "
          "target into the branch and keep the target's lines, or restore them, "
          "then push again.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
