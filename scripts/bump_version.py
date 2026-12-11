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
    """
    try:
        return json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))["name"]
    except FileNotFoundError:
        raise BumpError(f"{PLUGIN_JSON.relative_to(KIT_ROOT)} does not exist") from None
    except json.JSONDecodeError as exc:
        raise BumpError(f"{PLUGIN_JSON.relative_to(KIT_ROOT)} is not valid JSON: {exc}") from None
    except KeyError:
        raise BumpError(f"{PLUGIN_JSON.relative_to(KIT_ROOT)} has no 'name'") from None


def _version_span_plugin(text: str) -> tuple[int, int, str]:
    """Locate plugin.json's own top-level `version` value."""
    m = re.search(r'"version"\s*:\s*"([^"]*)"', text)
    if not m:
        raise BumpError(f"{PLUGIN_JSON.relative_to(KIT_ROOT)} has no \"version\" field")
    return m.start(1), m.end(1), m.group(1)


def _version_span_marketplace(text: str, name: str) -> tuple[int, int, str]:
    """Locate the `version` of the `plugins[]` entry named `name`.

    The entry is found by parsing (so the match is structural, not positional),
    then its version string is located textually WITHIN that entry's slice, so
    the write stays anchored to the right object even when several entries
    carry identical version values.
    """
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as exc:
        raise BumpError(f"{MARKETPLACE_JSON.relative_to(KIT_ROOT)} is not valid JSON: {exc}") from None

    plugins = doc.get("plugins")
    if not isinstance(plugins, list):
        raise BumpError(f"{MARKETPLACE_JSON.relative_to(KIT_ROOT)} has no 'plugins' array")

    index = next(
        (i for i, entry in enumerate(plugins)
         if isinstance(entry, dict) and entry.get("name") == name),
        None,
    )
    if index is None:
        raise BumpError(
            f"{MARKETPLACE_JSON.relative_to(KIT_ROOT)} has no plugins[] entry named {name!r}"
        )

    # Locate the entry textually by its own `"name": "<name>"`, searching only
    # from the `"plugins"` key onward. That bound matters: this marketplace's
    # TOP-LEVEL name is also "claude-dev-kit", so an unbounded search would
    # anchor on the document's name and then find the wrong version — or no
    # version at all.
    array_at = text.find('"plugins"')
    if array_at == -1:
        raise BumpError(
            f"{MARKETPLACE_JSON.relative_to(KIT_ROOT)}: 'plugins' parsed but not "
            "locatable in the source text"
        )
    anchor = re.search(r'"name"\s*:\s*"' + re.escape(name) + r'"', text[array_at:])
    if anchor is None:
        raise BumpError(
            f"{MARKETPLACE_JSON.relative_to(KIT_ROOT)}: entry {name!r} parsed but not "
            "locatable inside plugins[]"
        )
    anchor_start = array_at + anchor.start()

    # Entries are flat objects, so the next `}` closes the one we anchored in
    # and bounds the version search to this entry alone.
    end = text.find("}", anchor_start)
    if end == -1:
        end = len(text)
    m = re.search(r'"version"\s*:\s*"([^"]*)"', text[anchor_start:end])
    if not m:
        raise BumpError(
            f"{MARKETPLACE_JSON.relative_to(KIT_ROOT)}: entry {name!r} has no \"version\" field"
        )
    return anchor_start + m.start(1), anchor_start + m.end(1), m.group(1)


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
        if not path.is_file():
            raise BumpError(f"{path.relative_to(KIT_ROOT)} does not exist")
        text = path.read_text(encoding="utf-8")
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

    for path, start, stop, current in stale:
        text = path.read_text(encoding="utf-8")
        path.write_text(text[:start] + version + text[stop:], encoding="utf-8")
        # An overwrite is announced, never silent: a hand edit that disagreed
        # with VERSION has just been discarded and the author must see it.
        print(f"WROTE: {path.relative_to(KIT_ROOT)} {current!r} -> {version!r}")
    print(f"PASS: {len(stale)} manifest(s) updated to VERSION {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
