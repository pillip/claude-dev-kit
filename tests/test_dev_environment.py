"""ISSUE-140: an unprovisioned environment says so instead of failing tests.

The subject is ``tests/conftest.py::pytest_configure``. It is driven the way a
contributor meets it: a real repository, a real ``scripts/worktree.sh create``,
and a real ``pytest`` in the new worktree. The missing package is one that is
declared in the probe's ``pyproject.toml`` and installed nowhere, so nothing
here installs or removes anything and no network is used.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

KIT_ROOT = Path(__file__).resolve().parent.parent
ABSENT = "kit-issue-140-absent-distribution"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True,
    ).stdout.strip()


def _env() -> dict:
    """The parent's environment without what a running pytest exports."""
    return {
        k: v for k, v in os.environ.items()
        if not k.startswith("PYTEST_") and k not in (
            "CLAUDE_PLUGIN_ROOT", "KIT_WORKTREE_BASE",
        )
    }


def _worktree(tmp_path: Path, dev_extra: list[str]) -> Path:
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "scripts").mkdir()
    for script in (KIT_ROOT / "scripts").glob("*.sh"):
        shutil.copy(script, repo / "scripts" / script.name)
    shutil.copy(KIT_ROOT / "tests" / "conftest.py", repo / "tests" / "conftest.py")
    (repo / "tests" / "test_probe.py").write_text("def test_probe():\n    pass\n")
    listed = ", ".join(f'"{name}"' for name in dev_extra)
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "probe"\nversion = "0"\n\n'
        f"[project.optional-dependencies]\ndev = [{listed}]\n\n"
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
    )
    (repo / ".gitignore").write_text(".venv/\n.worktrees/\n")
    # The main checkout HAS an environment; the worktree must not inherit it.
    (repo / ".venv").mkdir()
    (repo / ".venv" / "marker").write_text("main's environment\n")

    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "probe@example.com")
    _git(repo, "config", "user.name", "Probe")
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")

    created = subprocess.run(
        ["bash", str(repo / "scripts" / "worktree.sh"), "create", "issue/X"],
        cwd=str(repo), capture_output=True, text=True, env=_env(), timeout=120,
    )
    assert created.returncode == 0, created.stderr
    return Path(created.stdout.strip())


def _suite(wt: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=str(wt), capture_output=True, text=True, env=_env(), timeout=120,
    )


def test_a_fresh_worktree_missing_a_dev_extra_says_so_and_runs_nothing(tmp_path):
    wt = _worktree(tmp_path, ["pytest>=7.0", f"{ABSENT}>=1.0"])
    assert not (wt / ".venv").exists(), "worktree.sh copied the environment"

    result = _suite(wt)
    out = result.stdout + result.stderr

    assert result.returncode == 4, out  # pytest's usage-error exit
    assert "not provisioned" in result.stderr, out
    assert ABSENT in result.stderr, out
    assert "uv sync --all-extras" in result.stderr, out
    # Only the missing one is named; pytest, which is installed, is not.
    assert f"the suite: {ABSENT} from pyproject.toml" in result.stderr, out
    assert "passed" not in out and "failed" not in out, out


def test_a_worktree_whose_dev_extras_are_installed_runs_the_suite(tmp_path):
    """The other direction: the check stops nothing when nothing is missing."""
    wt = _worktree(tmp_path, ["pytest>=7.0"])

    result = _suite(wt)
    out = result.stdout + result.stderr

    assert result.returncode == 0, out
    assert "1 passed" in out, out
    assert "not provisioned" not in out, out


def test_a_missing_pyproject_is_not_reported_as_nothing_missing(tmp_path):
    """"Could not tell" is its own answer, not "everything is installed"."""
    wt = _worktree(tmp_path, ["pytest>=7.0"])
    (wt / "pyproject.toml").unlink()

    result = _suite(wt)
    out = result.stdout + result.stderr

    assert result.returncode == 4, out
    assert "could not read" in result.stderr, out
    assert "to check the dev extras" in result.stderr, out
    assert "passed" not in out, out
