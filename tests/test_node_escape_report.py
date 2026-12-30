"""ISSUE-160 / SPEC-160 — `implement/test` names the Node packages an issue
worktree can resolve only through the main checkout's `node_modules/`.

Real directory trees, no registry: a package is a directory with a
`package.json`, which is all Node's resolver needs.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402

WARN_PREFIX = "WARN: "
MARK = "can resolve only through a parent directory's node_modules"


def _pkg(node_modules: Path, name: str) -> None:
    d = node_modules / name
    d.mkdir(parents=True)
    (d / "package.json").write_text('{"name":"%s","main":"i.js"}' % name)
    (d / "i.js").write_text("module.exports = 1\n")


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _layout(tmp_path: Path, main_pkgs, wt_pkgs, nested=True):
    """A real main checkout and a real `git worktree add` worktree."""
    main = tmp_path / "main"
    main.mkdir()
    _git(main, "init", "-q")
    _git(main, "config", "user.email", "t@example.invalid")
    _git(main, "config", "user.name", "t")
    (main / ".gitignore").write_text("node_modules/\n.worktrees/\n")
    _git(main, "add", "-A")
    _git(main, "commit", "-qm", "init")
    if main_pkgs is not None:
        (main / "node_modules").mkdir()
        for p in main_pkgs:
            _pkg(main / "node_modules", p)
    wt = (main / ".worktrees" / "br") if nested else (tmp_path / "elsewhere" / "br")
    wt.parent.mkdir(parents=True, exist_ok=True)
    _git(main, "worktree", "add", "-q", "-b", "br", str(wt))
    if wt_pkgs is not None:
        (wt / "node_modules").mkdir()
        for p in wt_pkgs:
            _pkg(wt / "node_modules", p)
    return main, wt


def _report(main: Path, wt: Path, capsys) -> str:
    vc._report_parent_node_modules_escapes(wt)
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
        assert "not installed in" in out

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

    def test_a_worktree_with_no_node_modules_gets_its_own_message(
            self, tmp_path, capsys):
        """Review round 1: a wholesale miss is not an over-report."""
        main, wt = _layout(tmp_path, ["a", "b"], None)
        out = _report(main, wt, capsys)
        assert _warns(out) == []
        assert "this worktree has no node_modules/" in out
        assert "every package resolves from a parent directory" in out

    def test_a_half_installed_entry_is_a_miss(self, tmp_path, capsys):
        """Review round 1: the name exists, the package does not — Node walks up."""
        main, wt = _layout(tmp_path, ["@rn/jest-preset", "jest"], ["jest"])
        (wt / "node_modules" / "@rn" / "jest-preset").mkdir(parents=True)  # empty
        if shutil.which("node"):  # the claim is Node's: check it against Node
            r = subprocess.run(
                ["node", "-e", "console.log(require.resolve('@rn/jest-preset'))"],
                cwd=wt, capture_output=True, text=True)
            assert r.returncode == 0, r.stderr
            assert str((main / "node_modules").resolve()) in str(Path(r.stdout.strip()).resolve())
        warns = _warns(_report(main, wt, capsys))
        assert len(warns) == 1 and "@rn/jest-preset" in warns[0]

    def test_the_message_says_where_not_why(self, tmp_path, capsys):
        main, wt = _layout(tmp_path, ["a"], [])
        out = _report(main, wt, capsys)
        assert "not installed in" in out
        assert "this branch's package.json or an install that did not finish" in out
        assert "clean clone of this branch would not have" not in out

    def test_a_stray_node_modules_between_worktree_and_main_is_reported(
            self, tmp_path, capsys):
        """Review round 3: Node walks EVERY ancestor, not only the main
        checkout's — `.worktrees/node_modules` is one of them."""
        main, wt = _layout(tmp_path, ["a", "deep"], ["a"])
        _pkg(main / ".worktrees" / "node_modules", "stray")
        out = _report(main, wt, capsys)
        warns = _warns(out)
        assert len(warns) == 1 and "2 package(s)" in warns[0]
        assert "stray" in warns[0] and "deep" in warns[0]  # nearest AND farther
        assert str((main / ".worktrees" / "node_modules").resolve()) in out

    def test_no_git_is_needed(self, tmp_path, capsys):
        """The check is about the filesystem Node walks, not about git."""
        _pkg(tmp_path / "node_modules", "above")
        lone = tmp_path / "plain" / "dir"
        (lone / "node_modules").mkdir(parents=True)
        vc._report_parent_node_modules_escapes(lone)
        warns = _warns(capsys.readouterr().out)
        assert len(warns) == 1 and "above" in warns[0]

    def test_the_main_checkout_is_found_from_the_worktree_not_the_cwd(
            self, tmp_path, capsys, monkeypatch):
        main, wt = _layout(tmp_path, ["only-main"], [])
        monkeypatch.chdir(tmp_path)  # a cwd that is in no repository
        warns = _warns(_report(main, wt, capsys))
        assert len(warns) == 1 and "only-main" in warns[0]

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
             patch.object(vc, "_report_parent_node_modules_escapes",
                          side_effect=lambda wt: calls.append(wt)), \
             patch.object(vc, "_test_plan_has_high_risk", return_value=False), \
             patch.object(vc, "_run_verify_gates", return_value=True):
            vc.verify_implement_test("ISSUE-001")
        return calls

    def test_a_js_project_is_checked(self, tmp_path):
        assert self._run_phase(tmp_path, has_js=True) == [Path(tmp_path)]

    def test_a_python_only_project_is_not(self, tmp_path):
        assert self._run_phase(tmp_path, has_js=False) == []


def test_a_submodule_style_common_dir_still_finds_the_main_checkout(tmp_path, capsys):
    """Review round 2: with `--separate-git-dir` the common dir's parent is not
    the main checkout; the main worktree entry is."""
    gitdir = tmp_path / "elsewhere.git"
    main = tmp_path / "main"
    main.mkdir()
    _git(tmp_path, "init", "-q", f"--separate-git-dir={gitdir}", str(main))
    _git(main, "config", "user.email", "t@example.invalid")
    _git(main, "config", "user.name", "t")
    (main / ".gitignore").write_text("node_modules/\n.worktrees/\n")
    _git(main, "add", "-A")
    _git(main, "commit", "-qm", "init")
    _pkg(main / "node_modules", "only-main")
    wt = main / ".worktrees" / "br"
    wt.parent.mkdir(parents=True)
    _git(main, "worktree", "add", "-q", "-b", "br", str(wt))
    (wt / "node_modules").mkdir()
    out = _report(main, wt, capsys)
    assert len(_warns(out)) == 1 and "only-main" in out


def test_a_submodule_worktree_finds_its_own_checkout(tmp_path, capsys):
    """Review round 2: a submodule's common dir is `<super>/.git/modules/<name>`."""
    lib = tmp_path / "lib-src"
    lib.mkdir()
    _git(lib, "init", "-q")
    _git(lib, "config", "user.email", "t@example.invalid")
    _git(lib, "config", "user.name", "t")
    (lib / ".gitignore").write_text("node_modules/\n.worktrees/\n")
    _git(lib, "add", "-A")
    _git(lib, "commit", "-qm", "init")
    sup = tmp_path / "super"
    sup.mkdir()
    _git(sup, "init", "-q")
    _git(sup, "config", "user.email", "t@example.invalid")
    _git(sup, "config", "user.name", "t")
    _git(sup, "-c", "protocol.file.allow=always", "submodule", "add", "-q",
         str(lib), "sub")
    sub = sup / "sub"
    _pkg(sub / "node_modules", "only-in-sub")
    wt = sub / ".worktrees" / "br"
    wt.parent.mkdir(parents=True)
    _git(sub, "worktree", "add", "-q", "-b", "br", str(wt))
    (wt / "node_modules").mkdir()
    out = _report(sub, wt, capsys)
    assert len(_warns(out)) == 1 and "only-in-sub" in out


def test_an_ancestor_from_another_repository_is_reported_too(tmp_path, capsys):
    """Repo A's worktree inside repo B's directory: Node walks into B's
    node_modules, so the report names what it would find there."""
    (tmp_path / "a").mkdir()
    a_main, _ = _layout(tmp_path / "a", ["x"], [])
    b = tmp_path / "b"
    b.mkdir()
    _git(b, "init", "-q")
    _pkg(b / "node_modules", "only-in-b")
    wt = b / "wt-of-a"
    _git(a_main, "worktree", "add", "-q", "-b", "other", str(wt))
    (wt / "node_modules").mkdir()
    if shutil.which("node"):
        r = subprocess.run(["node", "-e", "console.log(require.resolve('only-in-b'))"],
                           cwd=wt, capture_output=True, text=True)
        assert r.returncode == 0 and "only-in-b" in r.stdout
    warns = _warns(_report(a_main, wt, capsys))
    assert len(warns) == 1 and "only-in-b" in warns[0]
