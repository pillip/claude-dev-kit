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


class TestNestedVersionFieldsAreNotTheSubject:
    """PR #159 review, the High: the span search must be depth-aware.

    The first implementation used `re.search('"version"…')` over the whole file
    for plugin.json, and bounded the marketplace entry with the next `}`. Both
    are wrong the moment a manifest carries a nested object — and the live
    `plugin.json` already carries an `author` object, so this was reachable,
    not theoretical.

    Measured with a pre-fix control on a fixture whose decoys sit BEFORE the
    real fields:

        field                   pre-fix        post-fix
        plugin.version          0.6.0 (stale)  0.7.0
        plugin.author.version   -> 0.7.0       1.0.0 (untouched)
        entry.version           0.6.0 (stale)  0.7.0
        entry.source.version    -> 0.7.0       9.9.9 (untouched)
        --check verdict          PASS          PASS

    The pre-fix row is the fail-open: it wrote the decoys, left both real
    fields stale, and `--check` then certified the exact drift this module
    exists to kill. "Still valid JSON" was true of the broken output too,
    which is why the post-write read-back verifies the SPECIFIC field.
    """

    PLUGIN = (
        '{\n'
        '  "name": "claude-dev-kit",\n'
        '  "author": {\n'
        '    "name": "someone",\n'
        '    "version": "1.0.0"\n'
        '  },\n'
        '  "version": "0.6.0"\n'
        '}\n'
    )
    MARKETPLACE = (
        '{\n'
        '  "name": "claude-dev-kit",\n'
        '  "description": "the marketplace name also matches the plugin name",\n'
        '  "plugins": [\n'
        '    {\n'
        '      "name": "decoy-first",\n'
        '      "source": "./other",\n'
        '      "version": "7.7.7"\n'
        '    },\n'
        '    {\n'
        '      "name": "claude-dev-kit",\n'
        '      "source": {\n'
        '        "source": "github",\n'
        '        "version": "9.9.9"\n'
        '      },\n'
        '      "version": "0.6.0"\n'
        '    }\n'
        '  ]\n'
        '}\n'
    )

    @pytest.fixture
    def nested(self, kit: Path) -> Path:
        (kit / ".claude-plugin" / "plugin.json").write_text(self.PLUGIN)
        (kit / ".claude-plugin" / "marketplace.json").write_text(self.MARKETPLACE)
        (kit / "VERSION").write_text("0.7.0\n")
        return kit

    def test_only_the_real_fields_move(self, nested):
        assert _load_module(nested).main([]) == 0

        plugin = json.loads((nested / ".claude-plugin" / "plugin.json").read_text())
        mkt = json.loads((nested / ".claude-plugin" / "marketplace.json").read_text())
        entry = next(p for p in mkt["plugins"] if p["name"] == "claude-dev-kit")
        decoy = next(p for p in mkt["plugins"] if p["name"] == "decoy-first")

        assert plugin["version"] == "0.7.0"
        assert plugin["author"]["version"] == "1.0.0", "a nested version was overwritten"
        assert entry["version"] == "0.7.0"
        assert entry["source"]["version"] == "9.9.9", "the object source was overwritten"
        assert decoy["version"] == "7.7.7", "the decoy entry was overwritten"

    def test_check_does_not_certify_stale_fields(self, nested):
        """The fail-open's signature: `--check` must not pass over drift."""
        assert _load_module(nested).main(["--check"]) == 1

    def test_an_object_source_is_not_a_refusal(self, nested):
        """The review's Medium: the documented github/git marketplace shape has
        an object `source`, and the bounded text search reported its entry as
        having no version at all — fail-closed, but it blocked a release."""
        rc = _load_module(nested).main(["--check"])
        assert rc == 1, "expected drift, not a structural refusal (exit 2)"


class TestManifestIoAndRefusalClass:
    """PR #159 review Mediums and Lows, each a contract-surface detail."""

    def test_line_endings_are_preserved(self, kit: Path):
        """AC-5's one-line diff dies if universal newlines rewrite the file."""
        for name in ("plugin.json", "marketplace.json"):
            path = kit / ".claude-plugin" / name
            path.write_bytes(path.read_text().replace("\n", "\r\n").encode())
        before = {
            name: (kit / ".claude-plugin" / name).read_bytes().count(b"\r\n")
            for name in ("plugin.json", "marketplace.json")
        }
        (kit / "VERSION").write_text("9.9.9\n")

        assert _load_module(kit).main([]) == 0
        for name, crlf in before.items():
            after = (kit / ".claude-plugin" / name).read_bytes()
            assert after.count(b"\r\n") == crlf, f"{name}: CRLF count changed"
            assert b"\n" not in after.replace(b"\r\n", b""), f"{name}: bare LF introduced"

    @pytest.mark.parametrize("breakage", ["directory", "unreadable", "not-utf8"])
    def test_a_broken_manifest_refuses_with_exit_2_not_exit_1(self, kit: Path, breakage):
        """Exit 1 means DRIFT to `--check`'s caller. A crash must not borrow it,
        or CI cannot tell "run the bumper" from "the bumper broke"."""
        path = kit / ".claude-plugin" / "plugin.json"
        if breakage == "directory":
            path.unlink()
            path.mkdir()
        elif breakage == "unreadable":
            path.chmod(0o000)
        else:
            path.write_bytes(b'{"name": "x", "version": "\xff\xfe"}')

        try:
            assert _load_module(kit).main([]) == 2
            assert _load_module(kit).main(["--check"]) == 2
        finally:
            if breakage == "unreadable":
                path.chmod(0o644)


class TestAmbiguousOrUnparseableManifestsRefuse:
    """PR #159 review round 2 — three Mediums, all the same shape as the High.

    Each one let the tool report success over a manifest a CONSUMER could not
    read the intended value from. Measured against the reviewed head:

        case                      before                 after
        duplicate `version` key   rc=0, consumer 0.6.0   rc=2, nothing written
        `\\u0076ersion` alias       rc=0, consumer 0.6.0   rc=2, nothing written
        marketplace trailing ,    rc=0, mkt INVALID      rc=2, nothing written
        marketplace // comments   rc=0, mkt INVALID      rc=2, nothing written
        unwritable manifest       rc=**1** (the DRIFT    rc=2
                                  code) + traceback

    The duplicate-key cases are the fourth time this repo has hit that shape.
    The standing lesson is to assert exactly ONE declaration exists before
    reading it rather than picking a winner — `json.loads` resolves a duplicate
    to the LAST and a first-wins scan to the first, so any choice makes the two
    oracles disagree.
    """

    @pytest.mark.parametrize(
        "plugin_body",
        [
            '{"name": "claude-dev-kit", "version": "DECOY", "version": "0.6.0"}',
            '{"name": "claude-dev-kit", "\\u0076ersion": "DECOY", "version": "0.6.0"}',
        ],
        ids=["literal-duplicate", "unicode-escape-alias"],
    )
    def test_a_duplicate_version_key_is_refused(self, kit: Path, plugin_body):
        path = kit / ".claude-plugin" / "plugin.json"
        path.write_text(plugin_body + "\n")
        before = path.read_bytes()
        (kit / "VERSION").write_text("0.7.0\n")
        mod = _load_module(kit)

        assert mod.main([]) == 2
        assert mod.main(["--check"]) == 2
        assert path.read_bytes() == before, "a refusal wrote to the file"

    def test_the_refusal_names_the_duplicate_key(self, kit: Path, capsys):
        """The guard must fire, not merely be present.

        It did not, at first: `_member_string_span` returned on the first match
        and abandoned the generator, so the second key was never scanned and
        the read-back caught these instead. A refusal that names the cause is
        worth more than one that says "the write did not land".
        """
        (kit / ".claude-plugin" / "plugin.json").write_text(
            '{"name": "claude-dev-kit", "version": "DECOY", "version": "0.6.0"}\n'
        )
        assert _load_module(kit).main(["--check"]) == 2
        err = capsys.readouterr().err
        assert "duplicate 'version' key" in err, err

    @pytest.mark.parametrize(
        "mkt_body",
        [
            '{"name": "claude-dev-kit", "plugins": [{"name": "claude-dev-kit",'
            ' "source": "./", "version": "0.6.0",}]}',
            '{\n  // not valid JSON\n  "name": "claude-dev-kit",\n'
            '  "plugins": [{"name": "claude-dev-kit", "source": "./", "version": "0.6.0"}]\n}',
        ],
        ids=["trailing-comma", "comments"],
    )
    def test_an_unparseable_marketplace_is_refused(self, kit: Path, mkt_body):
        """`plugin.json` was always parsed; the marketplace was only scanned, so
        the tool wrote and then certified a file no consumer can load."""
        path = kit / ".claude-plugin" / "marketplace.json"
        path.write_text(mkt_body + "\n")
        plugin = kit / ".claude-plugin" / "plugin.json"
        before = plugin.read_bytes()
        mod = _load_module(kit)

        assert mod.main([]) == 2
        assert mod.main(["--check"]) == 2
        assert plugin.read_bytes() == before, "the sibling manifest was written anyway"

    def test_an_unwritable_manifest_refuses_with_exit_2_not_the_drift_code(self, kit: Path):
        """Exit 1 means DRIFT to `--check`'s caller; a write failure must not
        borrow it. Raised in-line, `_write`'s `PermissionError` escaped as a
        traceback at exit 1."""
        (kit / "VERSION").write_text("9.9.9\n")
        path = kit / ".claude-plugin" / "plugin.json"
        path.chmod(0o444)
        try:
            assert _load_module(kit).main([]) == 2
        finally:
            path.chmod(0o644)

    def test_a_write_that_lands_elsewhere_reverts(self, kit: Path, monkeypatch):
        """The read-back is verified through `json`, the oracle a consumer uses
        — not through the scanner that produced the bytes. A scanner-only check
        is self-consistent and cannot catch a systematically mis-located span,
        which is the defect class this module has produced twice."""
        mod = _load_module(kit)
        path = kit / ".claude-plugin" / "plugin.json"
        before = path.read_bytes()
        (kit / "VERSION").write_text("9.9.9\n")

        # Force the write to land on a field no consumer reads.
        real_span = mod._version_span_plugin
        monkeypatch.setattr(
            mod, "_version_span_plugin",
            lambda text: (lambda s: (s[0] - 1, s[0] - 1, s[2]))(real_span(text)),
        )
        assert mod.main([]) == 2
        assert path.read_bytes() == before, "the failed write was not reverted"
