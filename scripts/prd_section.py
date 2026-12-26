#!/usr/bin/env python3
"""Print one section of a Markdown document, verbatim, for a `PRD-Ref`.

`/implement` step 2b reads `docs/prd_digest.md` and the other derived documents
and **never the PRD itself** — measured, `skills/implement/SKILL.md.tmpl`. When
the PRD is itself a detailed spec (exact copy tables, token values, state
tables), those details reach the developer and the reviewer only through an LLM
paraphrase of a derived document, and nothing detects the drift. This is the
mechanism that lets an issue cite a PRD section and have that section's own text
arrive unaltered.

Usage::

    prd_section.py PRD.md#5-4
    prd_section.py 'PRD.md#5-4,PRD.md#6-1'

Exit codes, because a machine consumes them:

* **0** — every ref resolved; the sections are on stdout.
* **2** — a ref is malformed, its file is missing or unreadable, its heading
  does not exist, or the heading is DUPLICATED. Nothing is printed to stdout and
  the failing ref is named on stderr.

Ambiguity is an error rather than a first-match, because the caller is pasting
the result into a developer's context as authoritative: "the section you asked
for" and "one of the sections you might have meant" are not interchangeable
there.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

#: A ref is `<path>#<anchor>`. The path must end in `.md` — the grammar is
#: deliberately narrow, so `FR-012`, `Story-3` and the `none (…)` rationales
#: that make up every existing `PRD-Ref` in this repo are not mistaken for it.
#: Measured before implementing: of 136 `PRD-Ref` fields here, 0 are
#: section-style, so nothing that exists today changes meaning.
_REF_RE = re.compile(r"^(?P<path>[^#]+\.md)#(?P<anchor>.+)$")

#: ATX headings only. A Setext heading (`===` / `---` underline) has no level
#: marker on its own line and cannot be addressed unambiguously by this scheme;
#: refusing it is better than guessing, and the refusal names it.
_HEADING_RE = re.compile(r"^(?P<hashes>#{1,6})\s+(?P<text>.*?)\s*#*\s*$")

#: Fenced code can contain lines that look exactly like headings. A `#` inside a
#: fence is Python, not a section, and treating it as one would truncate the
#: section the caller asked for.
_FENCE_RE = re.compile(r"^\s*(?P<fence>```+|~~~+)")


def _slug(text: str) -> str:
    """GitHub-style anchor for a heading.

    Lower-cased, non-alphanumerics dropped, spaces to hyphens. It is matched
    against the ref's anchor, and so is the heading's own leading number
    (``## 5.4 Copy`` is reachable as ``5-4``) — a PRD author writing
    ``PRD.md#5-4`` means the numbered section, not the slug of its title.
    """
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    slug = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"[\s_]+", "-", slug).strip("-")


def _numeric_key(text: str) -> str | None:
    """``5.4`` from ``## 5.4 Copy deck`` as ``5-4``, or None."""
    match = re.match(r"^(\d+(?:\.\d+)*)\.?\s", text)
    if match is None:
        return None
    return match.group(1).replace(".", "-")


def _headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """``(line index, level, text)`` for every ATX heading outside a fence."""
    out: list[tuple[int, int, str]] = []
    fence: str | None = None
    for index, line in enumerate(lines):
        fence_match = _FENCE_RE.match(line)
        if fence_match is not None:
            marker = fence_match.group("fence")[0] * 3
            if fence is None:
                fence = marker
            elif marker == fence:
                fence = None
            continue
        if fence is not None:
            continue
        heading = _HEADING_RE.match(line)
        if heading is not None:
            out.append((index, len(heading.group("hashes")),
                        heading.group("text")))
    return out


def resolve(ref: str) -> str:
    """The section ``ref`` names, verbatim. Raises ``ValueError`` otherwise."""
    match = _REF_RE.match(ref.strip())
    if match is None:
        raise ValueError(
            f"{ref!r} is not a section ref — expected <file>.md#<anchor>")
    path = Path(match.group("path"))
    anchor = match.group("anchor").strip()

    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"{ref!r}: cannot read {path} ({exc.strerror})") from exc

    lines = text.split("\n")
    headings = _headings(lines)
    wanted = anchor.lower()
    hits = [h for h in headings
            if _slug(h[2]) == wanted or _numeric_key(h[2]) == wanted]

    if not hits:
        available = ", ".join(
            sorted({_numeric_key(h[2]) or _slug(h[2]) for h in headings})[:8])
        raise ValueError(
            f"{ref!r}: no heading matches {anchor!r} in {path}"
            + (f" (available: {available}…)" if available else ""))
    if len(hits) > 1:
        at = ", ".join(f"line {h[0] + 1}" for h in hits)
        raise ValueError(
            f"{ref!r}: {anchor!r} matches {len(hits)} headings in {path} "
            f"({at}) — ambiguous, so the section cannot be quoted as "
            f"authoritative")

    start, level, _ = hits[0]
    end = len(lines)
    for index, other_level, _ in headings:
        if index > start and other_level <= level:
            end = index
            break
    return "\n".join(lines[start:end]).rstrip("\n")


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] in ("-h", "--help"):
        print(__doc__, file=sys.stderr)
        return 2
    refs = [r.strip() for r in argv[1].split(",") if r.strip()]
    if not refs:
        print("prd_section.py: no refs given", file=sys.stderr)
        return 2

    sections = []
    for ref in refs:
        try:
            sections.append((ref, resolve(ref)))
        except ValueError as exc:
            # Nothing on stdout: a partial answer pasted in as authoritative is
            # worse than none, because the caller cannot see what is missing.
            print(f"prd_section.py: {exc}", file=sys.stderr)
            return 2

    for position, (ref, body) in enumerate(sections):
        if position:
            print()
        print(f"<!-- {ref} — verbatim from the PRD; authoritative -->")
        print(body)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
