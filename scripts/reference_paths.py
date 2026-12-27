#!/usr/bin/env python3
"""Resolve an issue's `References:` field to files inside the project root.

`References:` names local design reference files — PNGs, a static HTML board —
that `/implement` hands to the developer and `/review` hands to `ui-reviewer`.
It is **author-written text in `issues.md` that becomes a path a sub-agent
reads**, so the containment rule is the security-relevant part of ISSUE-133 and
SPEC-133 exists to decide it.

Usage::

    reference_paths.py --issue ISSUE-007          # reads the field itself
    reference_paths.py 'design/home.png, design/board.html'

**Prefer `--issue`.** The skills used to compose the author's field value into
a single-quoted shell command, and both halves of that were measured: a
legitimate filename containing an apostrophe (`design/it's.png`) closed the
quote and bash reported a syntax error, while a value spelled
``a.png'; echo PWNED >&2; echo '`` ran an arbitrary command AND EXITED 0, which
the agent reads as success. `scripts/gen_skills.py` says compound commands
belong inside the wrapper scripts; `--issue` is that wrapper, and no
author-written text reaches a command line.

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

#: Entries are comma-separated. The field is unset when the whole value —
#: or its FIRST TOKEN — is one of these. The first-token rule exists
#: because `none (reason)` is this field's sibling's house style: there
#: are 138 `- PRD-Ref: none (…)` lines in this repository alone, and
#: `_section_refs` tolerates the parenthetical by filtering rather than
#: rejecting. Treating `References: none (no design files yet)` as a path
#: made it a BLOCKING checkpoint failure and an exit-1 validator, which
#: `/scan` turns into "STOP and report" — blocking legitimate work over a
#: spelling the neighbouring field accepts.
_EMPTY = frozenset({"", "none", "n/a", "-"})

#: A glob entry. Checked only to decide whether zero matches is an error for
#: "this pattern matched nothing" or for "this file does not exist".
_GLOB_RE = re.compile(r"[*?\[]")

#: More matches than a developer reads as a reference list; see
#: `resolve_entry`. A judgement, not a measurement.
_GLOB_CAP = 20

#: Never reachable through a reference, whatever the rule says about
#: paths. Compared case-FOLDED: macOS/APFS and Windows are
#: case-insensitive by default, so `.GIT/config` is the same inode as
#: `.git/config` and an exact-case comparison accepted it — measured on
#: this repository, where `.git/config` routinely carries
#: `url = https://user:token@…` and `/implement` is told to write what it
#: took from each reference into the PR body. SPEC-133 recorded the
#: platform's case-insensitivity for `DESIGN/HOME.PNG` and did not carry
#: it through to here.
_EXCLUDED_DIRS = (".git",)


def entries(value: str) -> list[str]:
    """The reference entries in a `References:` field value, if any."""
    stripped = value.strip()
    if stripped.lower() in _EMPTY:
        return []
    # `none (no design files yet)` — see `_EMPTY`.
    if stripped.split()[0].lower().rstrip(",") in _EMPTY:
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
    if relative.parts and relative.parts[0].lower() in _EXCLUDED_DIRS:
        return None
    if not target.is_file():
        return None
    return target


def _as_written(entry: str, root: Path, target: Path) -> str | None:
    """`entry` lexically normalised, or None when that form is a DIFFERENT file.

    The verdict comes from `resolve()`; the name handed to the agent is the
    author's own spelling, because emitting the resolved path would rewrite a
    reference into whatever it points at — `design/alias.png`, a symlink to
    `design/home.png`, came back as a SECOND `design/home.png` and the author's
    entry vanished from the list.

    The two path spaces can DISAGREE, and the first version of this function
    asserted the opposite — it called the lexical normalisation safe on the
    grounds that the resolution step had already refused every escape.
    (Described rather than quoted: a grep for the old sentence should not match
    the paragraph explaining why it was wrong.) Measured counterexample, with
    `a/deep` an in-repo symlink to `x/y/z`:

        entry            a/deep/../../../t.png
        contained()      <root>/t.png            ← verified, inside, real PNG
        normpath()       ../t.png                ← emitted, OUTSIDE the root
        agent reads      <root>/../t.png         ← a different file entirely

    `contained()` refused nothing, because nothing RESOLVED outside — the escape
    is purely lexical, and `..` after a symlinked directory is where the two
    spaces part. The blocking gate signed it off and printed
    `resolved: ../t.png`.

    So the emitted form must be a FIXED POINT of this module's own rule: feeding
    it back in has to yield the same file. When it does not, the entry is
    refused rather than rewritten — refusing an exotic spelling is the
    non-blocking direction, and the alternative is handing an agent a path to a
    file nobody checked.
    """
    written = os.path.normpath(entry)
    # One check, not two. A `written.startswith("..")` pre-check was here and
    # mutation showed it DEAD: a lexical form that leaves the root cannot be a
    # fixed point either, because `contained()` refuses it — so the comparison
    # below already covers it, and the pre-check could be deleted with every
    # test green. A guard that cannot fire independently is forbidden here.
    if contained(written, root) != target:
        return None
    return written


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
        try:
            expanded = sorted(resolved_root.glob(entry))
        except (NotImplementedError, ValueError, OSError):
            # `Path.glob("/design/*.png")` raises `NotImplementedError:
            # Non-relative patterns are unsupported`, which escaped as exit 1
            # with a traceback and ABORTED `validate_errors` for the whole
            # file — so every other issue's errors went unreported. A
            # leading-slash typo on a glob is an ordinary mistake, and this
            # module documents exits 0 and 2 only.
            return [], describe(entry)
        matches = []
        for path in expanded:
            relative = str(path.relative_to(resolved_root))
            if contained(relative, root) is not None and relative not in matches:
                matches.append(relative)
        if not matches:
            return [], ("the pattern matched no file inside the project "
                        "(or every match was outside it)")
        if len(matches) > _GLOB_CAP:
            # SPEC-133 left "should a glob matching many files be capped?" to
            # this implementation. Answer: yes, with a LOUD refusal naming the
            # count. AC-1's own rationale is that `References: .` "would hand
            # the whole repo to a sub-agent" — and `References: **/*` does
            # exactly that one file at a time, each passing `is_file()`, so
            # without a cap the rationale is stated and not enforced. The
            # number is a judgement, not a measurement: more than this is not a
            # design reference list a developer reads, it is a directory.
            return [], (f"the pattern matched {len(matches)} files, more than "
                        f"the {_GLOB_CAP} a reference list is meant to carry — "
                        f"name the files, or narrow the pattern")
        return matches, None

    target = contained(entry, root)
    if target is None:
        return [], describe(entry)
    written = _as_written(entry, root, target)
    if written is None:
        return [], ("it resolves to a file inside the project, but its literal "
                    "spelling names a DIFFERENT file — rewrite it without `..` "
                    "so the path the developer is given is the path that was "
                    "checked")
    return [written], None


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


def _value_for_issue(issue_id: str, root: Path) -> tuple[str, str | None]:
    """``(field value, problem)`` — the issue's `References:` read from disk.

    The point of this mode: the caller names an ISSUE, so the author's text
    never crosses a shell boundary. "Could not read the issue" is a problem, not
    an empty field, for the same reason the gate fails closed there.
    """
    issues = root / "issues.md"
    try:
        text = issues.read_text(encoding="utf-8-sig")
    except OSError as exc:
        return "", f"cannot read {issues}: {exc.strerror}"
    match = re.search(rf"^### {re.escape(issue_id)}:.*?(?=^### |\Z)", text,
                      re.M | re.S)
    if match is None:
        return "", f"{issue_id} has no Issue Detail section in {issues.name}"
    field = re.search(r"^- References:\s*(.*)$", match.group(0), re.M)
    return (field.group(1).strip() if field else ""), None


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "--issue":
        value, problem = _value_for_issue(argv[2], Path.cwd())
        if problem is not None:
            print(f"reference_paths.py: {problem}", file=sys.stderr)
            return 2
    elif len(argv) == 2 and argv[1] not in ("-h", "--help"):
        value = argv[1]
    else:
        print(__doc__, file=sys.stderr)
        return 2
    matches, problems = resolve_all(value, Path.cwd())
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
