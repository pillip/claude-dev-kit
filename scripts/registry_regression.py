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
  - a Board box that went from `[x]` to `[ ]`, or a Board entry that is gone
    (entries are read from the `## Board` section);
  - a `Spec`, `PR`, `Branch` or `GH-Issue` the base had set and the merged
    file has empty (or `none`).

Not reported: a forward Status change, a new issue, a changed title or body.
Text the target added inside an issue body and the merge dropped is NOT
detected (SPEC-143, Trade-offs).

Exit 0: nothing moved backwards. Exit 1: something did. Exit 2: a file
could not be read or compared record by record (a code fence never closed,
an issue id with two sections, a merge conflict marker), or the base holds
no issue at all.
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

_HEADER_RE = re.compile(r"^### (ISSUE-\d+):")
_BOARD_RE = re.compile(r"^- \[([ xX])\] (ISSUE-\d+):")
#: A fence opener (CommonMark): three or more backticks with no backtick
#: after them on the line, or three or more tildes. "```code``` is inline"
#: is prose, and read as an opener it hid every issue below it (PR #230).
_FENCE_RE = re.compile(r"^ {0,3}(?:(`{3,})[^`]*|(~{3,}).*)$")


class UnclosedFence(ValueError):
    """A fenced block opened and never closed: everything after it would be
    skipped, so the file cannot be compared."""



def _unfenced(text: str):
    """Yield `(line, fenced)` for each line. A fenced code block quotes
    registry syntax without being registry content: an issue that documents
    the format in its body must not be read as two issues. A fence closes on
    a line of only the same character, at least as many as opened it, so a
    longer fence can hold a shorter one. Raises `UnclosedFence` when the
    text ends inside one."""
    yield from _walk(lines_of(text))


def lines_of(text: str) -> list[str]:
    """The lines of a registry: broken at `\\n` only, as `^` is in a
    multi-line pattern and as `validate_issues.parse_issues` splits.
    `str.splitlines()` also breaks at a form feed, a vertical tab and
    U+2028, so a body line `see\\x0c```` opened a fence that is not there."""
    return text.split("\n")


def fence_flags(lines: list[str], unclosed_ok: bool = False) -> list[bool]:
    """Whether each of `lines` is inside a fenced code block. The caller
    chooses how the text was split, so its line numbers and these flags
    cannot disagree. Raises `UnclosedFence` like `_unfenced`, unless
    `unclosed_ok`: then every line from the unclosed opener on is fenced."""
    flags: list[bool] = []
    try:
        for _, fenced in _walk(lines):
            flags.append(fenced)
    except UnclosedFence:
        if not unclosed_ok:
            raise
    return flags


def _walk(lines):
    opened, at = "", 0
    for number, line in enumerate(lines, 1):
        fence = _FENCE_RE.match(line)
        marker = (fence.group(1) or fence.group(2)) if fence else ""
        if opened:
            yield line, True
            if (marker and marker[0] == opened[0] and len(marker) >= len(opened)
                    and not line.strip().strip(opened[0])):
                opened = ""
        elif marker:
            opened, at = marker, number
            yield line, True
        else:
            yield line, False
    if opened:
        raise UnclosedFence(f"a code fence opened on line {at} is never closed")


def _state(status: str) -> str:
    """The first word of a Status value, lowercased and without markdown
    decoration: `drop (superseded …)` is `drop`, `**done**` and `done.` are
    `done`."""
    match = re.match(r"[^a-z]*([a-z]+)", status.lower())
    return match.group(1) if match else ""


def _unset(value: str) -> bool:
    """Empty, or `none` with or without a reason after it."""
    return re.match(r"(?:none\b.*)?$", value.strip().lower(), re.DOTALL) is not None


def parse(text: str) -> tuple[dict[str, dict[str, str]], dict[str, bool]]:
    """`(issues, board)`: each issue's Status and identity fields by id, and
    each Board entry's checked state by id.

    A field is read from the issue's metadata block only — the lines between
    its `### ISSUE-N:` header and its first `####` sub-heading — so a `- PR:`
    bullet in the body is not the field. Board entries are read from the
    `## Board` section only, so a checklist line in a body is not one.
    Nothing inside a fenced code block is read."""
    issues, entries, _ = _scan(text)
    board: dict[str, bool] = {}
    for iid, checked in entries:
        board.setdefault(iid, checked)
    return issues, board


def board_entries(text: str) -> list[tuple[str, bool]]:
    """The lines of THE Board as `(id, checked)`, in order and with
    repeats. Among the `## Board` sections ahead of the first issue when
    there is one — a heading of that name in an issue body cannot outvote
    it, however long its checklist — and otherwise among all of them (the
    Board may sit after the details): the one with the most entries, the
    first on a tie. Narrower than `parse`, which reads every `## Board`
    section — that is what `regressions` has always compared."""
    boards = _scan(text)[2]
    ahead = [entries for before, entries in boards if before]
    return max(ahead or [entries for _, entries in boards], key=len, default=[])


def _scan(text: str) -> tuple[dict[str, dict[str, str]], list[tuple[str, bool]],
                              list[tuple[bool, list[tuple[str, bool]]]]]:
    wanted = ("Status", *IDENTITY_FIELDS)
    issues: dict[str, dict[str, str]] = {}
    board: list[tuple[str, bool]] = []
    current: dict[str, str] | None = None   # the issue whose metadata is open
    in_board = False
    # One `(ahead of the first issue, entries)` per `## Board` section.
    boards: list[tuple[bool, list[tuple[str, bool]]]] = []
    for line, fenced in _unfenced(text):
        if fenced:
            continue
        header = _HEADER_RE.match(line)
        if header:
            in_board = False
            # A duplicated id keeps its first section here; `unreadable`
            # is what refuses such a file before it is compared.
            current = {name: "" for name in wanted}
            issues.setdefault(header.group(1), current)
            continue
        if line.startswith("## "):
            in_board = line.strip().lower() == "## board"
            if in_board:
                boards.append((not issues, []))
            current = None
            continue
        if line.startswith("#"):
            current = None          # `####` ends the metadata block
            continue
        if current is not None:
            field = re.match(r"- ([A-Za-z-]+):[ \t]*(.*)$", line)
            if field and field.group(1) in wanted and not current[field.group(1)]:
                current[field.group(1)] = field.group(2).strip()
        elif in_board:
            entry = _BOARD_RE.match(line)
            if entry:
                board.append((entry.group(2), entry.group(1).lower() == "x"))
                boards[-1][1].append(board[-1])
    return issues, board, boards


def locate(text: str) -> tuple[dict[str, int], dict[str, list[int]]]:
    """`(status_line, board_lines)`: the 0-based index, in `lines_of(text)`,
    of each issue's metadata `- Status:` line, and of each of its lines on
    THE Board — the section `board_entries` reads, chosen the same way. For a
    writer that must change exactly the line a reader reads (ISSUE-198).
    Raises `UnclosedFence` like the readers."""
    status_line: dict[str, int] = {}
    sections: list[tuple[bool, dict[str, list[int]], int]] = []
    current: str | None = None
    in_board = False
    seen_issue = False
    for index, (line, fenced) in enumerate(_walk(lines_of(text))):
        if fenced:
            continue
        header = _HEADER_RE.match(line)
        if header:
            in_board = False
            seen_issue = True
            current = header.group(1) if header.group(1) not in status_line else None
            if current is not None:
                status_line.setdefault(current, -1)
            continue
        if line.startswith("## "):
            in_board = line.strip().lower() == "## board"
            if in_board:
                sections.append((not seen_issue, {}, 0))
            current = None
            continue
        if line.startswith("#"):
            current = None
            continue
        if current is not None:
            # The first NON-EMPTY `- Status:` line, as `_scan` reads it: an
            # empty one above the real one is not the field (PR #252 review).
            if (re.match(r"- Status:[ \t]*\S", line)
                    and status_line.get(current, -1) == -1):
                status_line[current] = index
        elif in_board:
            entry = _BOARD_RE.match(line)
            if entry:
                ahead, lines, count = sections[-1]
                lines.setdefault(entry.group(2), []).append(index)
                sections[-1] = (ahead, lines, count + 1)
    ahead = [s for s in sections if s[0]]
    chosen = max(ahead or sections, key=lambda s: s[2], default=(True, {}, 0))
    return {k: v for k, v in status_line.items() if v >= 0}, chosen[1]


#: A pull URL: group 1 is its repository (`https://host/owner/name`).
PR_URL_RE = re.compile(r"(https?://[^/\s]+/[^/\s]+/[^/\s]+)/pull/([0-9]+)\S*")
#: `#N` not inside a word or a path (`pull/12#34`, `repo#12`, `PR#12`).
_PR_HASH_RE = re.compile(r"(?<![\w/])#([0-9]+)\b")


def pr_refs(field: str) -> list[tuple[str, str | None]]:
    """Every PR a `PR:` field names, in order, each once: `(number, repo)`
    where `repo` is the lowercased `https://host/owner/name` of a pull URL,
    or None for a `#N` or a bare `N`. Digits that are neither (a date, a
    squash hash) are not a PR; an unset field (`none …`) names none.

    The ONE reader of the field (ISSUE-199): `ship/registry` and the other
    ship gates and `registry_reconcile` all call it. It does not choose
    between several PRs — which one is the issue's is decided from their
    head branches by the caller (PR #254 review: "the first one named"
    checked a spec PR listed first, and finished an issue whose second
    implementation PR was still open)."""
    value = field.strip()
    if _unset(value):
        return []
    if re.fullmatch(r"[0-9]+", value):
        return [(value, None)]
    found = [(m.start(), m.group(2), m.group(1).lower()) for m in PR_URL_RE.finditer(value)]
    found += [(m.start(), m.group(1), None) for m in _PR_HASH_RE.finditer(value)]
    refs: list[tuple[str, str | None]] = []
    for _at, number, repo in sorted(found, key=lambda f: f[0]):
        same = [i for i, (n, _r) in enumerate(refs) if n == number]
        if not same:
            refs.append((number, repo))
        elif repo is not None:
            # `[#12](…/pull/12)` is one PR; the same number in a second
            # repository is another PR (and a foreign one).
            if refs[same[0]][1] is None:
                refs[same[0]] = (number, repo)
            elif all(refs[i][1] != repo for i in same):
                refs.append((number, repo))
    return refs


def repo_key(url: str) -> str:
    """A repository URL compared by host and path only: lowercased, no
    scheme, no `www.`, no trailing `/` or `.git`."""
    key = re.sub(r"^[a-z]+://", "", url.strip().lower())
    key = re.sub(r"^www\.", "", key).rstrip("/")
    return key[:-4] if key.endswith(".git") else key


def is_spec_head(head: str, issue_id: str) -> bool:
    """A spec-only PR's branch that names this issue: exactly
    `issue/<ID>-spec`, or a combined `issue/ISSUE-133-134-specs` for every
    issue it lists. Nothing looser (PR #254 review: `…-openapi-spec` is an
    implementation branch that happens to end in `-spec`)."""
    if not isinstance(head, str):
        return False
    m = re.fullmatch(r"issue/ISSUE-([0-9]+)((?:-[0-9]+)*)-specs?", head)
    if m is None:
        return False
    numbers = [int(m.group(1))] + [int(n) for n in m.group(2).split("-") if n]
    return int(issue_id.split("-")[1]) in numbers


def unreadable(text: str) -> str:
    """Why this text cannot be compared record by record, or `""`: a fence
    that never closes, an issue id with two sections, or a conflict marker.
    Each means one record has two candidate values (or none), and picking
    one would let the other go unchecked (PR #230 review)."""
    seen: set[str] = set()
    try:
        for line, fenced in _unfenced(text):
            if fenced:
                continue
            header = _HEADER_RE.match(line)
            if header and header.group(1) in seen:
                return f"{header.group(1)} has more than one section"
            if header:
                seen.add(header.group(1))
            if line.startswith(("<<<<<<< ", ">>>>>>> ")):
                return f"it holds a merge conflict marker ({line.strip()[:40]!r})"
    except UnclosedFence as exc:
        return f"{exc}, so the issues after it cannot be compared"
    return ""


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
    for name, text in zip(args, (base_text, merged_text)):
        why = unreadable(text)
        if why:
            print(f"registry_regression: {name} cannot be compared: {why}",
                  file=sys.stderr)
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
