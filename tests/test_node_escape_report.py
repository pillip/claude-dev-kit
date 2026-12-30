"""ISSUE-160 / SPEC-160 — `implement/test` names the Node packages an issue
worktree can resolve only through the main checkout's `node_modules/`.

Real directory trees, no registry: a package is a directory with a
`package.json`, which is all Node's resolver needs.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402

WARN_PREFIX = "WARN: "
MARK = "can resolve only through the main checkout's node_modules"


def _pkg(node_modules: Path, name: str) -> None:
    d = node_modules / name
    d.mkdir(parents=True)
    (d / "package.json").write_text('{"name":"%s","main":"i.js"}' % name)
    (d / "i.js").write_text("module.exports = 1\n")


def _layout(tmp_path: Path, main_pkgs, wt_pkgs, nested=True):
    main = tmp_path / "main"
    main.mkdir()
    if main_pkgs is not None:
        (main / "node_modules").mkdir()
        for p in main_pkgs:
            _pkg(main / "node_modules", p)
    wt = (main / ".worktrees" / "br") if nested else (tmp_path / "elsewhere" / "br")
    wt.mkdir(parents=True)
    if wt_pkgs is not None:
        (wt / "node_modules").mkdir()
        for p in wt_pkgs:
            _pkg(wt / "node_modules", p)
    return main, wt


def _report(main: Path, wt: Path, capsys) -> str:
    with patch.object(vc, "_repo_root", return_value=main):
        vc._report_main_checkout_escapes(wt)
    return capsys.readouterr().out


def _warns(out: str) -> list[str]:
    return [l for l in out.splitlines() if l.startswith(WARN_PREFIX) and MARK in l]


class TestEscapeReport:
    def test_the_measured_shape_is_reported(self, tmp_path, capsys):
        """ISSUE-160: the preset existed in the main checkout only."""
        main, wt = _layout(tmp_path, ["jest", "@react-native/jest-preset"], ["jest"])
        out = _report(main, wt, capsys)
        warns = _warns(out)
        assert len(warns) == 1
        assert "1 package(s)" in warns[0]
        assert "@react-native/jest-preset" in warns[0]
        assert "jest," not in warns[0] and not warns[0].endswith(": jest")
        assert "A clean clone of this branch would not have them" in out

    def test_the_report_matches_what_node_actually_resolves(self, tmp_path, capsys):
        """The claim is about Node's resolver: check it against Node."""
        node = subprocess.run(["which", "node"], capture_output=True, text=True)
        if node.returncode != 0:
            pytest.skip("node not on PATH")
        main, wt = _layout(tmp_path, ["only-in-main", "both"], ["both"])
        r = subprocess.run(
            ["node", "-e", "console.log(require.resolve('only-in-main'))"],
            cwd=wt, capture_output=True, text=True)
        assert r.returncode == 0
        assert str((main / "node_modules").resolve()) in str(Path(r.stdout.strip()).resolve())
        assert "only-in-main" in _warns(_report(main, wt, capsys))[0]

    def test_identical_sets_print_nothing(self, tmp_path, capsys):
        main, wt = _layout(tmp_path, ["a", "@s/b"], ["a", "@s/b"])
        assert _report(main, wt, capsys) == ""

    def test_extra_packages_in_the_worktree_print_nothing(self, tmp_path, capsys):
        main, wt = _layout(tmp_path, ["a"], ["a", "new-on-branch"])
        assert _report(main, wt, capsys) == ""

    def test_a_worktree_outside_the_checkout_is_not_reported(self, tmp_path, capsys):
        main, wt = _layout(tmp_path, ["a"], [], nested=False)
        assert _report(main, wt, capsys) == ""

    def test_the_main_checkout_itself_is_not_reported(self, tmp_path, capsys):
        main, _ = _layout(tmp_path, ["a"], None)
        assert _report(main, main, capsys) == ""

    def test_no_main_node_modules_prints_nothing(self, tmp_path, capsys):
        main, wt = _layout(tmp_path, None, [])
        assert _report(main, wt, capsys) == ""

    def test_a_worktree_with_no_node_modules_lists_every_main_package(
            self, tmp_path, capsys):
        main, wt = _layout(tmp_path, ["a", "b"], None)
        warns = _warns(_report(main, wt, capsys))
        assert len(warns) == 1 and "2 package(s)" in warns[0]
        assert "a, b" in warns[0]

    def test_scoped_packages_compare_by_full_name(self, tmp_path, capsys):
        main, wt = _layout(tmp_path, ["@s/one", "@s/two"], ["@s/one"])
        warns = _warns(_report(main, wt, capsys))
        assert len(warns) == 1 and "@s/two" in warns[0] and "@s/one" not in warns[0]

    def test_dot_entries_are_not_packages(self, tmp_path, capsys):
        main, wt = _layout(tmp_path, ["a"], ["a"])
        (main / "node_modules" / ".bin").mkdir()
        (main / "node_modules" / ".package-lock.json").write_text("{}")
        (main / "node_modules" / "@s").mkdir()
        (main / "node_modules" / "@s" / ".cache").mkdir()
        assert _report(main, wt, capsys) == ""

    def test_the_list_is_capped(self, tmp_path, capsys):
        main, wt = _layout(tmp_path, [f"p{n:02d}" for n in range(25)], [])
        warns = _warns(_report(main, wt, capsys))
        assert len(warns) == 1
        assert "25 package(s)" in warns[0] and "and 5 more" in warns[0]
        assert warns[0].count(", ") == vc._ESCAPES_SHOWN - 1

    @pytest.mark.skipif(os.geteuid() == 0, reason="root reads unreadable dirs")
    def test_an_unreadable_node_modules_says_it_was_not_checked(
            self, tmp_path, capsys):
        main, wt = _layout(tmp_path, ["a"], ["a"])
        (wt / "node_modules").chmod(0)
        try:
            out = _report(main, wt, capsys)
        finally:
            (wt / "node_modules").chmod(0o755)
        assert "were not checked" in out
        assert _warns(out) == []


class TestWiring:
    def _run_phase(self, tmp_path, has_js):
        calls: list = []
        proc = subprocess.CompletedProcess([], 0, "", "")
        with patch.object(vc, "_run", return_value=proc), \
             patch.object(vc, "_find_worktree_path", return_value=str(tmp_path)), \
             patch.object(vc, "_ensure_deps_installed", return_value=True), \
             patch.object(vc, "_detect_test_runners", return_value=(not has_js, has_js)), \
             patch.object(vc, "_report_main_checkout_escapes",
                          side_effect=lambda wt: calls.append(wt)), \
             patch.object(vc, "_test_plan_has_high_risk", return_value=False), \
             patch.object(vc, "_run_verify_gates", return_value=True):
            try:
                vc.verify_implement_test("ISSUE-001")
            except Exception:  # noqa: BLE001 - only the call matters here
                pass
        return calls

    def test_a_js_project_is_checked(self, tmp_path):
        assert self._run_phase(tmp_path, has_js=True) == [Path(tmp_path)]

    def test_a_python_only_project_is_not(self, tmp_path):
        assert self._run_phase(tmp_path, has_js=False) == []
