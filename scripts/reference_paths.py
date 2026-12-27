#!/usr/bin/env python3
"""Resolve an issue's `References:` field to files inside the project root.

`References:` names local design reference files — PNGs, a static HTML board —
that `/implement` hands to the developer and `/review` hands to `ui-reviewer`.
It is **author-written text in `issues.md` that becomes a path a sub-agent
reads**, so the containment rule is the security-relevant part of ISSUE-133 and
SPEC-133 exists to decide it.

Usage::

    reference_paths.py 'design/home.png, design/board.html'
    reference_paths.py 'design/**/*.png'

Exit codes, because a machine consumes them:

* **0** — every entry resolved to at least one contained file; the files are on
  stdout, one per line, repo-relative, in the order the entries were written.
* **2** — an entry resolved outside the root, named no file, or matched nothing.
  Nothing is printed to stdout and the failing entry is named on stderr.

THE RULE, measured for SPEC-133 against twelve reference shapes where the two
stricter candidates each refused legitimate files:

    resolve()  +  is_relative_to(root)  +  is_file()

`resolve()` follows every symlink, which is what catches a link pointing out of
the repository — `design/link.txt -> /etc/passwd` and a symlinked directory both
land outside the resolved root. The textual rejections a reader expects beside
it (reject `/`, reject `..`, reject `://`) are **deliberately absent as
controls**: measured, none of them changes a containment verdict, and a guard
that cannot fire is forbidden here. They survive only in `describe()`, which
turns a refusal into a sentence an author can act on.

STATED RESIDUALS — each a false pass inside a boundary this module names,
because the alternative measured as blocking legitimate work:

* **TOCTOU.** This module resolves; the sub-agent reads afterwards. A symlink
  swapped in between is read as a different file.
* **A hardlink to a file outside the repository is accepted.** There is no
  symlink for `resolve()` to follow, so the path stays under the root. This is
  the one escape the rejected "must be tracked by git" rule would have caught,
  and it cost that rule two refusals of ordinary files.
* **A gitignored file is accepted.** The rule admits untracked files on purpose
  — refusing them is what disqualified the git-tracked candidate — so
  `References: .env` resolves and is handed to the agent without appearing in
  any diff.

`.git/` is excluded, and the root itself is not a file, so neither can be named.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

#: Entries are comma-separated. `none` (any case) means the field is unset.
_EMPTY = frozenset({"", "none", "n/a", "-"})

#: A glob entry. Checked only to decide whether zero matches is an error for
#: "this pattern matched nothing" or for "this file does not exist".
_GLOB_RE = re.compile(r"[*?\[]")

#: Never reachable through a reference, whatever the rule says about paths.
_EXCLUDED_DIRS = (".git",)


def entries(value: str) -> list[str]:
    """The reference entries in a `References:` field value, if any."""
    if value.strip().lower() in _EMPTY:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def describe(entry: str) -> str:
    """Why `entry` could not be used, in words an author can act on.

    Diagnostics only. `contained()` is the control; these three checks were
    measured to change no containment verdict, and saying so here is what keeps
    a later reader from "simplifying" the resolution away and leaving these
    behind as the whole defence.
    """
    if entry.startswith("/"):
        return "absolute paths are not allowed; make it repo-relative"
    if ".." in entry:
        return "`..` is not allowed; a reference must stay inside the project"
    if "://" in entry:
        return "a URL is not a local file; References names files in the repo"
    return "it does not resolve to a file inside the project root"


def contained(entry: str, root: Path) -> Path | None:
    """The resolved path if it is a file inside `root`, else None.

    `is_file()`, not `exists()`: measured, `exists()` admits a DIRECTORY
    (`References: design`), the repository root itself (`References: .`) and
    `.git/config`. ISSUE-133's AC-1 says "at least one existing FILE inside the
    repo", so a directory is refused even though it is contained.
    """
    try:
        target = (root / entry).resolve()
    except (OSError, ValueError):
        # A NUL byte raises `ValueError` from the stat layer rather than
        # returning a verdict. Refusing is the only safe reading: this function
        # could not establish where the path points.
        return None
    resolved_root = root.resolve()
    if not target.is_relative_to(resolved_root):
        return None
    relative = target.relative_to(resolved_root)
    if relative.parts and relative.parts[0] in _EXCLUDED_DIRS:
        return None
    if not target.is_file():
        return None
    return target


def _as_written(entry: str) -> str:
    """`entry` normalised LEXICALLY, staying in the author's path space.

    Deliberately not the resolved target. `contained()` resolves to decide the
    verdict, but emitting the resolved path would rewrite a reference into
    whatever it points at — so `design/alias.png`, a symlink to
    `design/home.png`, came back as a SECOND `design/home.png` and the entry the
    author wrote disappeared from the list. Measured as a duplicate in the glob
    branch before this existed.

    `normpath` collapses `.` and `..` textually without touching the
    filesystem, which is safe here only because `contained()` has already
    refused anything that escapes.
    """
    return os.path.normpath(entry)


def resolve_entry(entry: str, root: Path) -> tuple[list[str], str | None]:
    """``(repo-relative matches, problem)`` for one entry.

    A glob expands against the root and every match goes through the same rule,
    so there is one containment rule rather than two. A glob matching zero files
    is an error: a reference that names nothing is a reference the developer
    will never see, and silently dropping it is the non-action this repository
    treats as a defect.
    """
    resolved_root = root.resolve()
    if _GLOB_RE.search(entry):
        matches = []
        for path in sorted(resolved_root.glob(entry)):
            relative = str(path.relative_to(resolved_root))
            if contained(relative, root) is not None and relative not in matches:
                matches.append(relative)
        if not matches:
            return [], ("the pattern matched no file inside the project "
                        "(or every match was outside it)")
        return matches, None

    if contained(entry, root) is None:
        return [], describe(entry)
    return [_as_written(entry)], None


def resolve_all(value: str, root: Path) -> tuple[list[str], list[str]]:
    """``(matches, problems)`` for a whole `References:` value."""
    matches: list[str] = []
    problems: list[str] = []
    for entry in entries(value):
        found, problem = resolve_entry(entry, root)
        if problem is not None:
            problems.append(f"{entry!r}: {problem}")
        matches.extend(m for m in found if m not in matches)
    return matches, problems


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] in ("-h", "--help"):
        print(__doc__, file=sys.stderr)
        return 2
    matches, problems = resolve_all(argv[1], Path.cwd())
    if problems:
        # Nothing on stdout: a partial list handed to an agent as "the design
        # references" is worse than none, because the reader cannot see what is
        # missing from it. Same reason `prd_section.py` prints nothing on a
        # failing ref.
        for problem in problems:
            print(f"reference_paths.py: {problem}", file=sys.stderr)
        return 2
    if not matches:
        print("reference_paths.py: no references to resolve", file=sys.stderr)
        return 0
    for match in matches:
        print(match)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
