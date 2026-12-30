"""ISSUE-165: SPEC-162's attribution after a partial `npm ci` (a later run
retries the install the last one failed) and after a pip fallback that may
have installed outside the test interpreter."""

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


def _git_project(tmp_path: Path) -> Path:
    wt = tmp_path / "wt"
    wt.mkdir()
    subprocess.run(["git", "init", "-q", str(wt)], check=True)
    (wt / ".gitignore").write_text("node_modules/\n")
    (wt / "package.json").write_text('{"name":"p","scripts":{"test":"node t.js"}}')
    (wt / "package-lock.json").write_text("{}\n")
    return wt


def _npm(bin_dir: Path, ci_body: str) -> None:
    bin_dir.mkdir(exist_ok=True)
    p = bin_dir / "npm"
    p.write_text("#!/bin/sh\ncase \"$1\" in\n"
                 f"  ci) {ci_body};;\n"
                 "  test) echo 'Cannot find module left-pad'; exit 1;;\n"
                 "esac\nexit 0\n")
    p.chmod(p.stat().st_mode | stat.S_IEXEC)


def _phase(wt):
    with patch.object(vc, "_find_worktree_path", return_value=str(wt)), \
         patch.object(vc, "_report_parent_node_modules_escapes"), \
         patch.object(vc, "_plan_risk_decision", return_value=(False, [], [])), \
         patch.object(vc, "_run_verify_gates", return_value=True):
        return vc.verify_implement_test("ISSUE-001")


def test_AC1_a_partial_npm_ci_is_retried_and_still_attributed(tmp_path, capsys, monkeypatch):
    wt = _git_project(tmp_path)
    bin_dir = tmp_path / "bin"
    # `npm ci` leaves a half-extracted node_modules/ and fails.
    _npm(bin_dir, "mkdir -p node_modules/half; exit 1")
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    assert _phase(wt) is False
    first = capsys.readouterr().out
    assert (wt / "node_modules").is_dir() and ATTRIBUTION in first
    # Run 2: node_modules/ exists, but the last install failed, so it is
    # retried, fails again, and the FAIL is still attributed.
    assert _phase(wt) is False
    second = capsys.readouterr().out
    assert "WARN: npm ci failed (exit 1)" in second and ATTRIBUTION in second


def test_AC3_a_completed_install_clears_the_memory(tmp_path, capsys, monkeypatch):
    wt = _git_project(tmp_path)
    bin_dir = tmp_path / "bin"
    _npm(bin_dir, "mkdir -p node_modules/half; exit 1")
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    _phase(wt)
    _npm(bin_dir, "mkdir -p node_modules/left-pad; exit 0")
    _phase(wt)  # retried: node_modules/ exists but the last install failed
    out = capsys.readouterr().out
    assert out.count("Installing JS dependencies") == 2
    # Run 3: the last install succeeded, so node_modules/ is trusted again.
    calls = []
    real = vc._run

    def spy(cmd, **k):
        calls.append(list(cmd))
        return real(cmd, **k)
    with patch.object(vc, "_run", side_effect=spy):
        assert _phase(wt) is False  # the stub test still fails
    out = capsys.readouterr().out
    assert ["npm", "ci"] not in calls and ATTRIBUTION not in out


def test_the_memory_is_outside_the_working_tree(tmp_path, monkeypatch):
    wt = _git_project(tmp_path)
    bin_dir = tmp_path / "bin"
    _npm(bin_dir, "exit 1")
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    _phase(wt)
    marker = vc._js_install_failed_marker(wt)
    assert marker is not None and marker.exists()
    assert wt / ".git" in marker.parents
    status = subprocess.run(["git", "status", "--porcelain", "--ignored"],
                            cwd=wt, capture_output=True, text=True).stdout
    assert vc._JS_INSTALL_FAILED_MARKER not in status


def test_no_git_checkout_means_no_memory_and_no_error(tmp_path):
    assert vc._js_install_failed_marker(tmp_path) is None or \
        not vc._js_install_failed_marker(tmp_path).exists()


# ── Python: the pip fallback ─────────────────────────────────────────


def _py(tmp_path, *, same_env, pip_rc=0):
    (tmp_path / "pyproject.toml").write_text("[project]\nname='p'\n")

    def fake(cmd, **kwargs):
        if cmd[:2] == ["uv", "sync"]:
            return subprocess.CompletedProcess(cmd, 1, "", "")
        if cmd[:2] == ["pip", "install"]:
            return subprocess.CompletedProcess(cmd, pip_rc, "", "")
        if cmd == ["pip", "--version"]:
            return subprocess.CompletedProcess(cmd, 0, "pip 24 from /sys/site-packages/pip\n", "")
        if cmd[1:] == ["-m", "pip", "--version"]:
            out = ("pip 24 from /sys/site-packages/pip\n" if same_env
                   else "pip 24 from /proj/.venv/site-packages/pip\n")
            return subprocess.CompletedProcess(cmd, 0, out, "")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    with patch.object(vc, "_run", side_effect=fake), \
         patch.object(vc, "_pytest_prefix", return_value=([".venv/bin/python"], "", "")):
        return vc._install_failures(tmp_path, str(tmp_path))


def test_AC2_pip_outside_the_test_interpreter_is_a_python_failure(tmp_path, capsys):
    assert _py(tmp_path, same_env=False) == {"python"}
    assert "could not be confirmed to have installed into" in capsys.readouterr().out


def test_AC3_pip_into_the_test_interpreter_is_a_success(tmp_path, capsys):
    assert _py(tmp_path, same_env=True) == set()
    assert "WARN" not in capsys.readouterr().out


def test_a_test_interpreter_without_pip_is_not_confirmed(tmp_path):
    """A uv-made `.venv` has no pip: `-m pip --version` fails."""
    (tmp_path / "pyproject.toml").write_text("[project]\nname='p'\n")

    def fake(cmd, **kwargs):
        rc = 1 if cmd[:2] == ["uv", "sync"] or cmd[1:] == ["-m", "pip", "--version"] else 0
        return subprocess.CompletedProcess(cmd, rc, "pip 24 from /x\n", "")
    with patch.object(vc, "_run", side_effect=fake), \
         patch.object(vc, "_pytest_prefix", return_value=([".venv/bin/python"], "", "")):
        assert vc._install_failures(tmp_path, str(tmp_path)) == {"python"}


def test_a_refused_interpreter_is_not_confirmed(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\nname='p'\n")
    with patch.object(vc, "_run", side_effect=lambda cmd, **k: subprocess.CompletedProcess(
            cmd, 1 if cmd[:2] == ["uv", "sync"] else 0, "pip 24 from /x\n", "")), \
         patch.object(vc, "_pytest_prefix", return_value=([], "", "no interpreter")):
        assert vc._install_failures(tmp_path, str(tmp_path)) == {"python"}


def test_a_successful_uv_sync_asks_nothing_of_pip(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\nname='p'\n")
    calls = []

    def fake(cmd, **k):
        calls.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, "", "")
    with patch.object(vc, "_run", side_effect=fake):
        assert vc._install_failures(tmp_path, str(tmp_path)) == set()
    assert not any(c[0] == "pip" or "pip" in c for c in calls)


def test_two_empty_answers_do_not_confirm_the_same_pip(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\nname='p'\n")
    with patch.object(vc, "_run", side_effect=lambda cmd, **k: subprocess.CompletedProcess(
            cmd, 1 if cmd[:2] == ["uv", "sync"] else 0, "", "")), \
         patch.object(vc, "_pytest_prefix", return_value=(["python3"], "", "")):
        assert vc._install_failures(tmp_path, str(tmp_path)) == {"python"}
