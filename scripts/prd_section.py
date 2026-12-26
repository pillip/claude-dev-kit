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
#:
#: CommonMark: a fence is closed only by a run of the SAME character that is at
#: least as long as the opening run. The first version normalised the length
#: away (`marker[0] * 3`), so a four-backtick fence — the shape used to wrap a
#: markdown example, which is this repository's own house style — was closed by
#: the first three-backtick line inside it. Measured: the quote stopped at that
#: inner line, exit stayed 0, the blocking gate passed, and the developer was
#: handed a TRUNCATED block labelled authoritative. A false pass in the one
#: dimension the feature exists for.
_FENCE_RE = re.compile(r"^(?P<indent> {0,3})(?P<fence>`{3,}|~{3,})\s*(?P<info>.*)$")


def is_section_ref(part: str) -> bool:
    """Whether `part` is a ref this script will try to resolve.

    THE definition, and the only one. Three copies shipped in the first
    version — this module's `_REF_RE`, plus a narrower `_SECTION_REF_RE` in
    both `validate_issues.py` and `verify_checkpoint.py` whose comment claimed
    the two were "kept identical" with nothing enforcing it. The copy that
    mattered was never even claimed: the gate decided WHICH refs to check with
    the narrow grammar while this module decided which to RESOLVE with the wide
    one, so `my spec.md#2` or `PRD.md#a b` went unchecked by the gate and was
    then attempted by step 2b — whose prose reads a non-zero exit as "the PRD
    changed under you", the same false diagnosis from a second door.

    The two callers now import this, and `test_one_section_ref_grammar` fails
    if either grows its own again.
    """
    return _REF_RE.match(part.strip()) is not None


def _slug(text: str) -> str:
    """GitHub's anchor for a heading.

    Measured against GitHub rather than described: the first version called
    itself "GitHub-style" and disagreed on 5 of 14 realistic headings, in two
    classes that both arise from ordinary PRD punctuation —

    * ``Terms & Conditions`` → GitHub ``terms--conditions``. Punctuation
      SURROUNDED BY SPACES leaves two hyphens behind, because GitHub drops the
      punctuation and then maps each remaining space. Collapsing whitespace runs
      produced one. Same for ``/``, ``—``, ``+`` and ``:``.
    * ``4. API_Tokens`` → GitHub ``4-api_tokens``. An underscore is a word
      character, so it survives punctuation-stripping, and GitHub KEEPS it;
      hyphenating it was wrong.

    That mattered because the anchor an author copies from the rendered PRD then
    failed to resolve, and the gate reading it is MANDATORY — so the divergence
    blocked legitimate work rather than merely being inexact.

    The heading's own leading number is matched too (``## 5.4 Copy`` is
    reachable as ``5-4``); see `_numeric_key`.
    """
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    # Drop punctuation, keep underscores, then map each remaining space to one
    # hyphen — NOT each run of spaces, which is where the doubled hyphens come
    # from.
    slug = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"\s", "-", slug).strip("-")


def _numeric_key(text: str) -> str | None:
    """``5.4`` from ``## 5.4 Copy deck`` as ``5-4``, or None."""
    match = re.match(r"^(\d+(?:\.\d+)*)\.?\s", text)
    if match is None:
        return None
    return match.group(1).replace(".", "-")



def _available(headings: list[tuple[int, int, str]]) -> str:
    """The anchors that DO resolve, for a refusal to carry.

    Three things the first version got wrong, all of which made the list worse
    than useless to the reader it exists for:

    * it offered ``_numeric_key(h) or _slug(h)``, so a NUMBERED PRD — the exact
      case this feature exists for — listed only ``2, 3, 4`` and never the slug
      the author was more likely to be reaching for. Both forms resolve, so both
      are offered.
    * it sorted the strings, so a PRD past eight sections showed
      ``1, 10, 11, 12, 2, 3`` and truncated before section 9. Document order is
      the order the author is reading in.
    * it could name an anchor the script then REFUSES: a duplicated heading was
      offered, and replaying it returned "ambiguous". A duplicate cannot be
      quoted, so it is not advertised.
    """
    seen: dict[str, int] = {}
    for _, _, text in headings:
        for key in filter(None, (_numeric_key(text), _slug(text))):
            seen[key] = seen.get(key, 0) + 1
    usable = [key for key, count in seen.items() if count == 1]
    if not usable:
        return ""
    shown = ", ".join(usable[:8])
    return f" (available: {shown}{'…' if len(usable) > 8 else ''})"

def _headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """``(line index, level, text)`` for every ATX heading outside a fence."""
    out: list[tuple[int, int, str]] = []
    fence: str | None = None
    for index, line in enumerate(lines):
        fence_match = _FENCE_RE.match(line)
        if fence_match is not None:
            marker = fence_match.group("fence")
            if fence is None:
                # An opening fence may carry an info string; a CLOSING one may
                # not, which is why the two are not symmetric below.
                fence = marker
                continue
            if (marker[0] == fence[0] and len(marker) >= len(fence)
                    and not fence_match.group("info").strip()):
                fence = None
            # A shorter run, a different character, or anything with an info
            # string is CONTENT of the open fence, not its close.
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
        raise ValueError(
            f"{ref!r}: no heading matches {anchor!r} in {path}"
            + _available(headings))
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
    # The argument is a whole `PRD-Ref` VALUE, which legitimately mixes forms:
    # `FR-012, PRD.md#2-login` is valid, and both skills are told to pass the
    # value as-is. The first version split and then demanded every part be a
    # section ref, so that mixed value exited 2 — while the gate, which filters
    # to section-style parts, had already passed it. The skill's own prose then
    # told the model that a non-zero exit here "means the PRD changed under you;
    # stop and report it", so a correct, resolvable ref stopped the developer
    # with a false diagnosis. Non-section parts are simply not this script's
    # subject.
    parts = [r.strip() for r in argv[1].split(",") if r.strip()]
    if not parts:
        print("prd_section.py: no refs given", file=sys.stderr)
        return 2
    refs = [p for p in parts if _REF_RE.match(p)]
    if not refs:
        # Nothing to quote is not a failure; it is the ordinary case for an
        # issue that cites only `FR-012`. Saying so on stderr keeps the caller
        # from reading an empty stdout as a silent drop.
        print(f"prd_section.py: no section-style ref in {argv[1]!r} — "
              f"nothing to quote", file=sys.stderr)
        return 0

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
