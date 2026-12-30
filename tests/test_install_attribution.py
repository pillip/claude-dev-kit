"""SPEC-162 (ISSUE-162 item 1): a failed dependency install changes no exit
code of `implement/test`, but the verdict says when the install may be its
cause — a line under a FAIL, a WARN on a pass."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402

ATTRIBUTION = "dependency install above failed, so this failure may be"
PASS_WARN = "WARN: the tests passed although the "


def _failed(deps_ok, runners):
    """The ecosystems whose install failed: those of the runners in play."""
    if deps_ok:
        return set()
    py, js = runners
    return {e for e, on in (("python", py), ("js", js)) if on} or {"python"}


def _phase(tmp_path, capsys, *, deps_ok, tests_ok, runners=(False, True),
           refusal="", failed=None):
    # A Python project, so the Python run is the coverage one (ISSUE-171).
    (tmp_path / "pyproject.toml").write_text("")
    failed = _failed(deps_ok, runners) if failed is None else failed
    with patch.object(vc, "_find_worktree_path", return_value=str(tmp_path)), \
         patch.object(vc, "_install_failures", return_value=failed), \
         patch.object(vc, "_detect_test_runners", return_value=runners), \
         patch.object(vc, "_report_parent_node_modules_escapes"), \
         patch.object(vc, "_pytest_prefix", return_value=(["python3"], "", refusal)), \
         patch.object(vc, "_run_js_tests_in_worktree", return_value=tests_ok), \
         patch.object(vc, "_run_python_tests_with_coverage", return_value=tests_ok), \
         patch.object(vc, "_plan_risk_decision", return_value=(False, [], [])), \
         patch.object(vc, "_run_verify_gates", return_value=True):
        result = vc.verify_implement_test("ISSUE-001")
    return result, capsys.readouterr().out


@pytest.mark.parametrize("runners", [(False, True), (True, False), (True, True)],
                         ids=["js", "python", "both"])
def test_a_FAIL_after_a_failed_install_names_the_install(tmp_path, capsys, runners):
    result, out = _phase(tmp_path, capsys, deps_ok=False, tests_ok=False,
                         runners=runners)
    assert result is False
    assert out.count(ATTRIBUTION) == 1
    assert PASS_WARN not in out


def test_a_pass_after_a_failed_install_WARNs_and_still_passes(tmp_path, capsys):
    result, out = _phase(tmp_path, capsys, deps_ok=False, tests_ok=True)
    assert result is True
    assert "PASS: tests passed" in out
    assert out.count(PASS_WARN) == 1
    assert ATTRIBUTION not in out


@pytest.mark.parametrize("tests_ok", [True, False])
def test_a_successful_or_skipped_install_adds_nothing(tmp_path, capsys, tests_ok):
    result, out = _phase(tmp_path, capsys, deps_ok=True, tests_ok=tests_ok)
    assert result is tests_ok
    assert ATTRIBUTION not in out and PASS_WARN not in out


def test_an_interpreter_refusal_after_a_failed_install_names_the_install(tmp_path, capsys):
    """A `uv sync` that failed can be why no project interpreter exists."""
    result, out = _phase(tmp_path, capsys, deps_ok=False, tests_ok=True,
                         runners=(True, False), refusal="no project interpreter")
    assert result is False
    assert "FAIL: no project interpreter" in out
    assert out.count(ATTRIBUTION) == 1


def test_the_no_runner_fallback_after_a_failed_install_names_the_install(tmp_path, capsys):
    def fake(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", "")
    with patch.object(vc, "_run", side_effect=fake):
        result, out = _phase(tmp_path, capsys, deps_ok=False, tests_ok=True,
                             runners=(False, False))
    assert result is False
    assert "FAIL: pytest failed" in out and out.count(ATTRIBUTION) == 1


def test_a_failed_gate_after_a_passing_test_is_not_blamed_on_the_install(tmp_path, capsys):
    """The attribution is about the TESTS' verdict; a blocking gate's FAIL
    after the tests passed is not the install's to explain."""
    with patch.object(vc, "_find_worktree_path", return_value=str(tmp_path)), \
         patch.object(vc, "_install_failures", return_value={"js"}), \
         patch.object(vc, "_detect_test_runners", return_value=(False, True)), \
         patch.object(vc, "_report_parent_node_modules_escapes"), \
         patch.object(vc, "_run_js_tests_in_worktree", return_value=True), \
         patch.object(vc, "_plan_risk_decision", return_value=(True, [], [])), \
         patch.object(vc, "_run_verify_gates", return_value=False):
        assert vc.verify_implement_test("ISSUE-001") is False
    out = capsys.readouterr().out
    assert ATTRIBUTION not in out and out.count(PASS_WARN) == 1


def _stub(bin_dir: Path, name: str, body: str) -> None:
    p = bin_dir / name
    p.write_text("#!/bin/sh\n" + body)
    p.chmod(p.stat().st_mode | stat.S_IEXEC)


def test_the_measured_shape_end_to_end(tmp_path, capsys, monkeypatch):
    """The SPEC's measurement: `npm ci` fails, the test needs what it would
    have installed. Real `_ensure_deps_installed` and real `npm test` argv,
    through a stub `npm` on PATH."""
    wt = tmp_path / "wt"
    wt.mkdir()
    (wt / "package.json").write_text('{"name":"p","scripts":{"test":"node t.js"}}')
    (wt / "package-lock.json").write_text("{}\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _stub(bin_dir, "npm", 'case "$1" in ci) exit 1;; test) echo "Cannot find module left-pad"; exit 1;; esac\nexit 0\n')
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    with patch.object(vc, "_find_worktree_path", return_value=str(wt)), \
         patch.object(vc, "_report_parent_node_modules_escapes"), \
         patch.object(vc, "_plan_risk_decision", return_value=(False, [], [])), \
         patch.object(vc, "_run_verify_gates", return_value=True):
        assert vc.verify_implement_test("ISSUE-001") is False
    out = capsys.readouterr().out
    assert "WARN: npm ci failed (exit 1)" in out
    assert "FAIL: npm test failed (exit 1)" in out
    # The attribution sits after the FAIL, where the reader looks.
    assert out.index("FAIL: npm test failed") < out.index(ATTRIBUTION)


def test_python_uv_and_pip_both_failing_with_passing_tests_WARNs(tmp_path, capsys):
    (tmp_path / "pyproject.toml").write_text("[project]\nname='p'\n")

    def fake(cmd, **kwargs):
        rc = 1 if cmd[:2] in (["uv", "sync"], ["pip", "install"]) else 0
        return subprocess.CompletedProcess(cmd, rc, "", "")
    with patch.object(vc, "_run", side_effect=fake), \
         patch.object(vc, "_find_worktree_path", return_value=str(tmp_path)), \
         patch.object(vc, "_detect_test_runners", return_value=(True, False)), \
         patch.object(vc, "_pytest_prefix", return_value=(["python3"], "", "")), \
         patch.object(vc, "_plan_risk_decision", return_value=(False, [], [])), \
         patch.object(vc, "_run_verify_gates", return_value=True):
        assert vc.verify_implement_test("ISSUE-001") is True
    out = capsys.readouterr().out
    assert "dependency install failed (uv sync and pip install both failed)" in out
    assert out.count(PASS_WARN) == 1


# ── PR #202 review round 1 ───────────────────────────────────────────


@pytest.mark.parametrize("failed,runners,py_ok,js_ok", [
    ({"js"}, (True, True), False, True),
    ({"python"}, (True, True), True, False),
], ids=["js-install-python-fail", "python-install-js-fail"])
def test_a_FAIL_is_not_blamed_on_the_other_ecosystems_install(
        tmp_path, capsys, failed, runners, py_ok, js_ok):
    # A Python project, so the Python run is the coverage one (ISSUE-171).
    (tmp_path / "pyproject.toml").write_text("")
    with patch.object(vc, "_find_worktree_path", return_value=str(tmp_path)), \
         patch.object(vc, "_install_failures", return_value=failed), \
         patch.object(vc, "_detect_test_runners", return_value=runners), \
         patch.object(vc, "_report_parent_node_modules_escapes"), \
         patch.object(vc, "_pytest_prefix", return_value=(["python3"], "", "")), \
         patch.object(vc, "_run_python_tests_with_coverage", return_value=py_ok), \
         patch.object(vc, "_run_js_tests_in_worktree", return_value=js_ok):
        assert vc.verify_implement_test("ISSUE-001") is False
    assert ATTRIBUTION not in capsys.readouterr().out


def test_a_watch_mode_refusal_is_not_blamed_on_the_install(tmp_path, capsys):
    (tmp_path / "package.json").write_text('{"name":"p","scripts":{"test":"jest --watchAll"}}')
    with patch.object(vc, "_find_worktree_path", return_value=str(tmp_path)), \
         patch.object(vc, "_install_failures", return_value={"js"}), \
         patch.object(vc, "_detect_test_runners", return_value=(False, True)), \
         patch.object(vc, "_report_parent_node_modules_escapes"):
        assert vc.verify_implement_test("ISSUE-001") is False
    out = capsys.readouterr().out
    assert "watch" in out.lower() and ATTRIBUTION not in out


def test_the_attribution_gives_no_remedy(tmp_path, capsys):
    """It may be the code's; a line that says "fix the install" is wrong then."""
    _, out = _phase(tmp_path, capsys, deps_ok=False, tests_ok=False)
    line = next(l for l in out.splitlines() if ATTRIBUTION in l)
    assert line.strip() == ("The JS dependency install above failed, so this "
                            "failure may be the install's rather than the "
                            "code's (SPEC-162).")


def _absent(cmd):
    r = subprocess.CompletedProcess(cmd, 127, "", f"{cmd[0]}: command not found")
    setattr(r, vc._SYNTHESISED_ATTR, vc._SYNTHESISED_BINARY_ABSENT)
    return r


def test_no_python_installer_on_PATH_is_not_a_failed_install(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\nname='p'\n")
    with patch.object(vc, "_run", side_effect=lambda cmd, **k: _absent(cmd)):
        assert vc._install_failures(tmp_path, str(tmp_path)) == set()


def test_one_absent_installer_and_one_real_failure_is_a_failure(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\nname='p'\n")

    def fake(cmd, **k):
        return _absent(cmd) if cmd[0] == "uv" else subprocess.CompletedProcess(cmd, 1, "", "")
    with patch.object(vc, "_run", side_effect=fake):
        assert vc._install_failures(tmp_path, str(tmp_path)) == {"python"}


def test_ensure_deps_installed_keeps_its_bool_contract(tmp_path):
    with patch.object(vc, "_install_failures", return_value={"js"}):
        assert vc._ensure_deps_installed(tmp_path, None) is False
    with patch.object(vc, "_install_failures", return_value=set()):
        assert vc._ensure_deps_installed(tmp_path, None) is True


def test_the_pass_WARN_names_the_install_that_failed(tmp_path, capsys):
    _, out = _phase(tmp_path, capsys, deps_ok=False, tests_ok=True,
                    runners=(True, True), failed={"js", "python"})
    assert "although the JS and Python dependency install above failed" in out


@pytest.mark.parametrize("failed,runners,warned", [
    ({"js"}, (True, False), False),
    ({"python"}, (False, True), False),
    ({"js", "python"}, (True, False), "Python"),
    ({"js", "python"}, (False, True), "JS"),
    ({"python"}, (False, False), "Python"),
], ids=["js-fail-python-ran", "python-fail-js-ran", "both-fail-python-ran",
        "both-fail-js-ran", "python-fail-fallback-ran"])
def test_the_pass_WARN_names_only_installs_whose_tests_ran(
        tmp_path, capsys, failed, runners, warned):
    """#202 review round 2: a failed install of a runner that never ran says
    nothing about the pass."""
    def fake(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, "", "")
    with patch.object(vc, "_run", side_effect=fake):
        result, out = _phase(tmp_path, capsys, deps_ok=False, tests_ok=True,
                             runners=runners, failed=failed)
    assert result is True
    if warned:
        assert f"although the {warned} dependency install above failed" in out
    else:
        assert PASS_WARN not in out
