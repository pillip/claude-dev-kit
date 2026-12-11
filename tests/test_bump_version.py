"""Tests for ISSUE-124: VERSION is the single source for both plugin manifests.

What these pin is the GENERATOR's output contract. The drift they exist to
prevent — `marketplace.json` advertising 0.6.0 while `VERSION` and
`plugin.json` said 0.7.0, for two months — happened because the derived field
was maintained by hand and nothing wrote it.

Every test runs the module against a COPY of the real committed manifests
rather than a hand-built fixture. A fixture that builds its own input drifts
the moment the real file's shape grows, and this repo has already been bitten
by that; copying the committed bytes means the round-trip assertions are about
the files a release actually ships.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "bump_version.py"


def _load_module(kit_root: Path):
    """Import bump_version with its KIT_ROOT pointed at a temp copy.

    The module resolves its paths at import time from its own location, so the
    copy has to carry the script too — which also means the test exercises the
    real resolution logic instead of monkeypatching around it.
    """
    spec = importlib.util.spec_from_file_location(
        f"bump_version_{kit_root.name}", kit_root / "scripts" / "bump_version.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def kit(tmp_path: Path) -> Path:
    """A minimal copy of the real repo: VERSION, both manifests, the script."""
    root = tmp_path / "kit"
    (root / "scripts").mkdir(parents=True)
    (root / ".claude-plugin").mkdir(parents=True)
    shutil.copy2(SCRIPT, root / "scripts" / "bump_version.py")
    shutil.copy2(ROOT / "VERSION", root / "VERSION")
    for name in ("plugin.json", "marketplace.json"):
        shutil.copy2(ROOT / ".claude-plugin" / name, root / ".claude-plugin" / name)
    return root


def _versions(root: Path) -> tuple[str, str]:
    plugin = json.loads((root / ".claude-plugin" / "plugin.json").read_text())["version"]
    mkt = json.loads((root / ".claude-plugin" / "marketplace.json").read_text())
    name = json.loads((root / ".claude-plugin" / "plugin.json").read_text())["name"]
    entry = next(p for p in mkt["plugins"] if p["name"] == name)
    return plugin, entry["version"]


def test_propagates_a_new_version_into_both_manifests(kit):
    (kit / "VERSION").write_text("9.9.9\n")
    mod = _load_module(kit)

    assert mod.main([]) == 0
    assert _versions(kit) == ("9.9.9", "9.9.9")


def test_the_diff_is_one_line_per_file(kit):
    """A reformat would make the release commit unreviewable (AC-5)."""
    before = {
        name: (kit / ".claude-plugin" / name).read_text().split("\n")
        for name in ("plugin.json", "marketplace.json")
    }
    (kit / "VERSION").write_text("9.9.9\n")
    _load_module(kit).main([])

    for name, old in before.items():
        new = (kit / ".claude-plugin" / name).read_text().split("\n")
        assert len(new) == len(old), f"{name}: line count changed"
        differing = [i for i, (a, b) in enumerate(zip(old, new)) if a != b]
        assert len(differing) == 1, f"{name}: {len(differing)} lines differ, expected 1"
        assert '"version"' in new[differing[0]], new[differing[0]]


def test_is_idempotent(kit, capsys):
    (kit / "VERSION").write_text("9.9.9\n")
    mod = _load_module(kit)
    assert mod.main([]) == 0
    after_first = {
        name: (kit / ".claude-plugin" / name).read_bytes()
        for name in ("plugin.json", "marketplace.json")
    }
    capsys.readouterr()

    assert mod.main([]) == 0
    out = capsys.readouterr().out
    assert "nothing to write" in out, out
    for name, blob in after_first.items():
        assert (kit / ".claude-plugin" / name).read_bytes() == blob, name


def _set_marketplace_version(root: Path, value: str) -> None:
    """Rewrite the core entry's version in the COPY, whatever it currently says.

    Derived from the file rather than hardcoded: a fixture that pins the
    committed value breaks on the next release, and this very module was
    written against `0.6.0` an hour before it became `0.7.0`.
    """
    path = root / ".claude-plugin" / "marketplace.json"
    name = json.loads((root / ".claude-plugin" / "plugin.json").read_text())["name"]
    mod = _load_module(root)
    text = path.read_text()
    start, stop, _current = mod._version_span_marketplace(text, name)
    path.write_text(text[:start] + value + text[stop:])


def test_a_hand_edited_manifest_is_overwritten_and_the_overwrite_is_ANNOUNCED(kit, capsys):
    """AC-3. A silent overwrite would hide that someone's edit was discarded."""
    _set_marketplace_version(kit, "3.3.3")
    (kit / "VERSION").write_text("9.9.9\n")

    assert _load_module(kit).main([]) == 0
    out = capsys.readouterr().out

    assert _versions(kit)[1] == "9.9.9"
    assert "'3.3.3' -> '9.9.9'" in out, out
    assert "marketplace.json" in out


def test_round_trip_restores_the_committed_bytes(kit):
    """Bump away and back; the files must be byte-identical to what shipped."""
    original = {
        name: (kit / ".claude-plugin" / name).read_bytes()
        for name in ("plugin.json", "marketplace.json")
    }
    committed = (ROOT / "VERSION").read_text().strip()

    (kit / "VERSION").write_text("9.9.9\n")
    _load_module(kit).main([])
    (kit / "VERSION").write_text(committed + "\n")
    _load_module(kit).main([])

    for name, blob in original.items():
        assert (kit / ".claude-plugin" / name).read_bytes() == blob, name


@pytest.mark.parametrize(
    "bad", ["", "   ", "\n", "v0.7.0", "0.7", "0.7.0.1", "0.7.0-rc1", "01.2.3",
            "latest", "0.7.0\n0.8.0"]
)
def test_a_malformed_version_is_refused_without_writing_anything(kit, bad):
    """AC: refuse before writing, never midway."""
    before = {
        name: (kit / ".claude-plugin" / name).read_bytes()
        for name in ("plugin.json", "marketplace.json")
    }
    (kit / "VERSION").write_text(bad)

    assert _load_module(kit).main([]) == 2
    for name, blob in before.items():
        assert (kit / ".claude-plugin" / name).read_bytes() == blob, (bad, name)


@pytest.mark.parametrize("raw", ["9.9.9", "9.9.9\n", "9.9.9 ", "  9.9.9\n\n", "\t9.9.9\t"])
def test_surrounding_whitespace_is_stripped_not_refused(kit, raw):
    """The counterpart to the refusal list: `VERSION` is read with `.strip()`.

    Pinned explicitly because an earlier draft of this module asserted the
    opposite for `"9.9.9 "`, and a refusal list is only meaningful next to the
    acceptance list it is drawn against.
    """
    (kit / "VERSION").write_text(raw)
    assert _load_module(kit).main([]) == 0
    assert _versions(kit) == ("9.9.9", "9.9.9")


def test_the_entry_is_located_by_name_not_by_index(kit):
    """AC-4's sibling: a decoy entry FIRST in the array must not be updated."""
    path = kit / ".claude-plugin" / "marketplace.json"
    doc = json.loads(path.read_text())
    core = json.loads((kit / ".claude-plugin" / "plugin.json").read_text())["name"]
    doc["plugins"].insert(0, {
        "name": "some-other-plugin", "source": "./other", "version": "1.1.1",
        "description": "a decoy that sits before the core entry",
    })
    path.write_text(json.dumps(doc, indent=2) + "\n")
    (kit / "VERSION").write_text("9.9.9\n")

    assert _load_module(kit).main([]) == 0
    entries = {p["name"]: p for p in json.loads(path.read_text())["plugins"]}
    assert entries["some-other-plugin"]["version"] == "1.1.1", "the decoy was rewritten"
    assert entries[core]["version"] == "9.9.9"


def test_a_missing_core_entry_is_refused_not_silently_skipped(kit):
    path = kit / ".claude-plugin" / "marketplace.json"
    doc = json.loads(path.read_text())
    doc["plugins"] = [p for p in doc["plugins"] if p["name"] != "claude-dev-kit"]
    path.write_text(json.dumps(doc, indent=2) + "\n")

    assert _load_module(kit).main([]) == 2


def test_check_mode_reports_drift_and_writes_nothing(kit, capsys):
    path = kit / ".claude-plugin" / "marketplace.json"
    _set_marketplace_version(kit, "0.1.0")
    before = path.read_bytes()

    assert _load_module(kit).main(["--check"]) == 1
    out = capsys.readouterr().out
    assert "marketplace.json" in out and "0.1.0" in out, out
    assert path.read_bytes() == before, "--check wrote to the file"


def test_check_mode_passes_once_the_manifests_agree(kit, capsys):
    (kit / "VERSION").write_text("9.9.9\n")
    mod = _load_module(kit)
    mod.main([])
    capsys.readouterr()

    assert mod.main(["--check"]) == 0
    assert "PASS" in capsys.readouterr().out


def test_the_real_repository_is_in_sync(capsys):
    """The regression pin for the drift this issue was filed about.

    Runs the committed script against the committed tree as a subprocess, so
    it asserts the state a release would actually ship rather than a copy.
    """
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--check"],
        cwd=str(ROOT), capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stdout + r.stderr
