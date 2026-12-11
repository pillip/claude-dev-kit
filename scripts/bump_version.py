#!/usr/bin/env python3
"""Propagate `VERSION` into the plugin manifests (ISSUE-124).

`VERSION` is the single source. Two derived fields have to agree with it:

* `.claude-plugin/plugin.json` -> `version`
* `.claude-plugin/marketplace.json` -> the `plugins[]` entry whose `name`
  matches `plugin.json`'s `name`, its `version`

They drifted because they were maintained by hand in three places: every
release from 0.3.0 through 0.6.0 bumped all three, and the 0.7.0 release
commit (`16151da`) bumped two. `marketplace.json` then advertised 0.6.0 for
two months with nothing to notice, because the suite pinned `plugin.json`'s
version against `VERSION` and said nothing about the marketplace entry.

So the fix is to WRITE the derived fields rather than to check them: a release
edits one file and runs this. `--check` exists for CI, and what it pins is
this generator's output contract — not a human-maintained number.

Why a targeted substitution rather than `json.load`/`json.dump`: a reformat
would rewrite every line of both manifests and make the release commit
unreviewable. The write is anchored on the located span so key order,
indentation and trailing newline survive untouched.

Usage:
    python3 scripts/bump_version.py            # propagate VERSION -> manifests
    python3 scripts/bump_version.py --check    # exit 1 if anything is stale
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = KIT_ROOT / "VERSION"
PLUGIN_JSON = KIT_ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE_JSON = KIT_ROOT / ".claude-plugin" / "marketplace.json"

# Deliberately strict. This value is written into files a package manager
# reads, so a leading `v`, a pre-release suffix or stray whitespace is refused
# rather than propagated — the first coercion of file-authored text needs a
# bounded pattern, not a try/except.
_SEMVER = re.compile(r"^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$")


class BumpError(RuntimeError):
    """A refusal. Raised before anything is written, never midway."""


def read_version() -> str:
    """The single source, validated."""
    if not VERSION_FILE.is_file():
        raise BumpError(f"{VERSION_FILE.relative_to(KIT_ROOT)} does not exist")
    raw = VERSION_FILE.read_text(encoding="utf-8")
    value = raw.strip()
    if not value:
        raise BumpError(f"{VERSION_FILE.relative_to(KIT_ROOT)} is empty")
    if not _SEMVER.match(value):
        raise BumpError(
            f"{VERSION_FILE.relative_to(KIT_ROOT)} is not a bare N.N.N version: "
            f"{value!r} — refusing to propagate it"
        )
    return value


def _plugin_name() -> str:
    """The name the marketplace entry is located BY.

    Addressed by name rather than by index so that adding a second plugin
    entry later cannot silently retarget the write to the wrong one.

    Every failure here is a BumpError, i.e. exit 2. That matters because
    `--check` uses exit 1 for DRIFT: a traceback escaping at exit 1 would make
    CI unable to tell "stale, run the bumper" from "the bumper crashed".
    `_read` already converts a directory, an unreadable file and invalid UTF-8;
    only the JSON and key failures are left to convert here.
    """
    try:
        return json.loads(_read(PLUGIN_JSON))["name"]
    except json.JSONDecodeError as exc:
        raise BumpError(f"{PLUGIN_JSON.relative_to(KIT_ROOT)} is not valid JSON: {exc}") from None
    except (KeyError, TypeError):
        raise BumpError(f"{PLUGIN_JSON.relative_to(KIT_ROOT)} has no 'name'") from None


def _read(path: Path) -> str:
    """Read a manifest, preserving line endings.

    `newline=""` matters: Python's universal-newline translation turns a CRLF
    manifest into LF on read, and the write-back then rewrites EVERY line —
    destroying the one-line-diff property this module promises, and flipping a
    Windows checkout's endings as a side effect of a version bump.
    """
    try:
        with path.open("r", encoding="utf-8", newline="") as fh:
            return fh.read()
    except IsADirectoryError:
        raise BumpError(f"{path.relative_to(KIT_ROOT)} is a directory, not a file") from None
    except OSError as exc:
        raise BumpError(f"{path.relative_to(KIT_ROOT)} is unreadable: {exc.strerror or exc}") from None
    except UnicodeDecodeError:
        raise BumpError(f"{path.relative_to(KIT_ROOT)} is not valid UTF-8") from None


def _write(path: Path, text: str) -> None:
    """Write a manifest, preserving line endings.

    Converts `OSError` the way `_read` does. Without this a read-only or
    otherwise unwritable manifest escaped as a traceback at exit **1** — the
    code `--check` uses for DRIFT — so CI could not tell "stale, run the
    bumper" from "the bumper could not write".
    """
    try:
        with path.open("w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    except OSError as exc:
        raise BumpError(
            f"{path.relative_to(KIT_ROOT)} is not writable: {exc.strerror or exc}"
        ) from None


def _skip_string(text: str, i: int) -> int:
    """Index just past the string literal starting at `text[i] == '"'`."""
    assert text[i] == '"'
    i += 1
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == '"':
            return i + 1
        i += 1
    raise BumpError("unterminated string in manifest")


def _members(text: str, obj_start: int):
    """Yield `(key, value_start, object_end)` for the object at `obj_start`.

    A real scanner rather than a regex, because the regex version was the PR
    #157-era defect in this module: `re.search('"version"…')` over the whole
    file matched a NESTED `version` (inside an `author` object, say), and
    bounding the marketplace entry with the next `}` found a nested object's
    brace. The result wrote the wrong field and left `--check` reporting PASS
    over the exact drift this module exists to kill — a fail-open.

    Only depth-1 members of this one object are yielded, so a nested object can
    never be mistaken for the subject. `value_start` points at the first
    character of the value.

    A key that appears TWICE at this depth — literally, or spelled through a
    `\\u` escape such as `"\\u0076ersion"` — is REFUSED rather than resolved.
    `json.loads` resolves a duplicate mapping key to the LAST one while a
    first-wins scan takes the first, so the two oracles disagree and the write
    lands on a field no consumer reads: measured, that made the tool report
    `WROTE … -> '0.7.0'` while `json.loads` still saw the stale version, and
    `--check` then certified it. That is the same fail-open class as the
    whole-file regex this scanner replaced, and this repo has now hit the
    duplicate-key shape four times — the standing lesson is to assert exactly
    ONE declaration exists before reading it, not to pick a winner.
    """
    assert text[obj_start] == "{", "object must start at a brace"
    i = obj_start + 1
    depth = 0
    key: str | None = None
    seen: set[str] = set()
    while i < len(text):
        c = text[i]
        if c == '"':
            j = _skip_string(text, i)
            if depth == 0:
                literal = text[i:j]
                # A key is a string followed by a colon; anything else at this
                # depth is a value we are not asked about.
                k = j
                while k < len(text) and text[k] in " \t\r\n":
                    k += 1
                if k < len(text) and text[k] == ":":
                    key = json.loads(literal)
                    if key in seen:
                        raise BumpError(
                            f"duplicate {key!r} key in a manifest object — refusing "
                            "to guess which one a consumer reads"
                        )
                    seen.add(key)
                    k += 1
                    while k < len(text) and text[k] in " \t\r\n":
                        k += 1
                    yield key, k, None
                    i = k
                    continue
            i = j
            continue
        if c in "{[":
            depth += 1
        elif c in "]":
            depth -= 1
        elif c == "}":
            if depth == 0:
                yield None, -1, i
                return
            depth -= 1
        i += 1
    raise BumpError("unterminated object in manifest")


def _string_span_at(text: str, value_start: int) -> tuple[int, int, str]:
    """The content span of the string value beginning at `value_start`."""
    if value_start >= len(text) or text[value_start] != '"':
        raise BumpError("expected a string value")
    end = _skip_string(text, value_start)
    return value_start + 1, end - 1, json.loads(text[value_start:end])


def _member_string_span(text: str, obj_start: int, key: str, where: Path):
    """Span of `key`'s string value, among the depth-1 members of one object.

    The object is scanned to its END before a span is returned. Returning on
    the first match abandoned the generator, so the duplicate-key refusal in
    `_members` never ran and a `{"version": decoy, "version": real}` object
    resolved to the decoy — exactly the disagreement with `json.loads`
    (which takes the LAST) that the refusal exists to prevent. Found because
    the probe showed the read-back catching these instead of the guard.
    """
    found = None
    for k, value_start, end in _members(text, obj_start):
        if end is not None:
            break
        if k == key and found is None:
            found = _string_span_at(text, value_start)
    if found is None:
        raise BumpError(
            f'{where.relative_to(KIT_ROOT)}: no "{key}" field where one is required'
        )
    return found


def _version_span_plugin(text: str) -> tuple[int, int, str]:
    """Locate plugin.json's own TOP-LEVEL `version` value, and only that."""
    try:
        obj_start = text.index("{")
    except ValueError:
        raise BumpError(f"{PLUGIN_JSON.relative_to(KIT_ROOT)} is not a JSON object") from None
    return _member_string_span(text, obj_start, "version", PLUGIN_JSON)


def _version_span_marketplace(text: str, name: str) -> tuple[int, int, str]:
    """Span of the `plugins[]` entry named `name`, by structure not by text.

    The entry is found by walking the array's objects and comparing each one's
    own depth-1 `name`, so a `name` appearing in a description, the
    marketplace's own top-level `name` (which is also "claude-dev-kit"), a
    decoy entry earlier in the array, and an entry whose `source` is an object
    carrying its own `version` are all handled by construction rather than by
    a bounded text search.
    """
    try:
        root = text.index("{")
    except ValueError:
        raise BumpError(f"{MARKETPLACE_JSON.relative_to(KIT_ROOT)} is not a JSON object") from None

    array_start = None
    for k, value_start, _end in _members(text, root):
        if k == "plugins":
            array_start = value_start
            break
    if array_start is None or text[array_start] != "[":
        raise BumpError(
            f"{MARKETPLACE_JSON.relative_to(KIT_ROOT)} has no 'plugins' array"
        )

    i = array_start + 1
    while i < len(text):
        c = text[i]
        if c == "]":
            break
        if c == '"':
            i = _skip_string(text, i)
            continue
        if c == "{":
            entry_name = None
            version_span = None
            entry_end = None
            for k, value_start, end in _members(text, i):
                if end is not None:
                    entry_end = end
                    break
                if k == "name" and text[value_start] == '"':
                    entry_name = _string_span_at(text, value_start)[2]
                elif k == "version" and text[value_start] == '"':
                    version_span = _string_span_at(text, value_start)
            if entry_name == name:
                if version_span is None:
                    raise BumpError(
                        f"{MARKETPLACE_JSON.relative_to(KIT_ROOT)}: entry {name!r} "
                        'has no "version" field'
                    )
                return version_span
            if entry_end is None:
                raise BumpError("unterminated plugins[] entry")
            i = entry_end + 1
            continue
        i += 1

    raise BumpError(
        f"{MARKETPLACE_JSON.relative_to(KIT_ROOT)} has no plugins[] entry named {name!r}"
    )


def plan() -> list[tuple[Path, int, int, str]]:
    """Where each derived version lives, and what it currently says.

    Computed for BOTH files before either is touched, so a failure to locate
    the second one cannot leave the first one written.
    """
    name = _plugin_name()
    out = []
    for path, locate in (
        (PLUGIN_JSON, lambda t: _version_span_plugin(t)),
        (MARKETPLACE_JSON, lambda t: _version_span_marketplace(t, name)),
    ):
        if path.is_dir():
            raise BumpError(f"{path.relative_to(KIT_ROOT)} is a directory, not a file")
        if not path.exists():
            raise BumpError(f"{path.relative_to(KIT_ROOT)} does not exist")
        text = _read(path)
        # Both manifests are PARSED before either is written. `_plugin_name`
        # already did this for plugin.json; marketplace.json was only ever
        # scanned, so a file with `//` comments, a trailing comma or a BOM was
        # written happily and then certified by `--check` — over a file no
        # consumer can load. The scanner is deliberately NOT the arbiter of
        # validity here: `json` is.
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            raise BumpError(
                f"{path.relative_to(KIT_ROOT)} is not valid JSON: {exc}"
            ) from None
        start, stop, current = locate(text)
        out.append((path, start, stop, current))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Propagate VERSION into the plugin manifests (ISSUE-124)."
    )
    ap.add_argument(
        "--check", action="store_true",
        help="report drift and exit 1 without writing anything",
    )
    args = ap.parse_args(argv)

    try:
        version = read_version()
        entries = plan()
    except BumpError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2

    stale = [(p, s, e, cur) for (p, s, e, cur) in entries if cur != version]

    if args.check:
        if stale:
            for path, _start, _stop, current in stale:
                print(
                    f"FAIL: {path.relative_to(KIT_ROOT)} says {current!r}, "
                    f"VERSION says {version!r}"
                )
            print("Run: python3 scripts/bump_version.py")
            return 1
        print(f"PASS: both manifests carry VERSION {version}")
        return 0

    if not stale:
        print(f"PASS: both manifests already carry VERSION {version} — nothing to write")
        return 0

    try:
        _apply(stale, version)
    except BumpError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    print(f"PASS: {len(stale)} manifest(s) updated to VERSION {version}")
    return 0


def _apply(stale: list[tuple[Path, int, int, str]], version: str) -> None:
    """Write each stale manifest, verifying the result against `json` itself.

    Split out so every refusal below is raised inside a caller that converts it
    to exit 2. Raised in-line it escaped as a traceback at exit 1 — the code
    `--check` uses for DRIFT — so CI could not tell "stale, run the bumper"
    from "the bumper broke", which is the distinction this module's own
    docstring promises.
    """
    for path, start, stop, current in stale:
        text = _read(path)
        updated = text[:start] + version + text[stop:]
        _write(path, updated)

        # Read-back verification through `json` — the oracle a CONSUMER uses,
        # not the scanner that just wrote the bytes. The review called the
        # earlier self-consistent version out correctly: re-locating with the
        # same scanner catches a stale offset or a truncated write, and cannot
        # catch a systematically mis-located span, which is the exact defect
        # class this whole module has now produced twice.
        after = _read(path)
        try:
            doc = json.loads(after)
        except json.JSONDecodeError as exc:
            _write(path, text)
            raise BumpError(
                f"{path.relative_to(KIT_ROOT)}: the write produced invalid JSON "
                f"({exc}) — reverted, nothing changed"
            ) from None

        if path == PLUGIN_JSON:
            landed = doc.get("version")
        else:
            entries = [
                e for e in doc.get("plugins", [])
                if isinstance(e, dict) and e.get("name") == _plugin_name()
            ]
            landed = entries[0].get("version") if entries else None

        if landed != version:
            _write(path, text)
            raise BumpError(
                f"{path.relative_to(KIT_ROOT)}: the write did not land on the "
                f"field a consumer reads (it sees {landed!r}, expected "
                f"{version!r}) — reverted, nothing changed"
            )

        # An overwrite is announced, never silent: a hand edit that disagreed
        # with VERSION has just been discarded and the author must see it.
        print(f"WROTE: {path.relative_to(KIT_ROOT)} {current!r} -> {version!r}")


if __name__ == "__main__":
    sys.exit(main())
