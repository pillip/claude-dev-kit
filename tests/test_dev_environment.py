"""ISSUE-140: an unprovisioned environment says so at the end of the run.

The subject is ``tests/conftest.py::pytest_terminal_summary``. It is driven the way a
contributor meets it: a real repository, a real ``scripts/worktree.sh create``,
and a real ``pytest`` in the new worktree. The missing package is one that is
declared in the probe's ``pyproject.toml`` and installed nowhere, so nothing
here installs or removes anything and no network is used.
"""

import importlib.metadata
import importlib.util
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


def test_a_fresh_worktree_missing_a_dev_extra_names_it(tmp_path):
    wt = _worktree(tmp_path, ["pytest>=7.0", f"{ABSENT}>=1.0"])
    assert not (wt / ".venv").exists(), "worktree.sh copied the environment"

    result = _suite(wt)
    out = result.stdout + result.stderr

    # The run is not stopped: the probe's one test needs no extra and passes.
    assert result.returncode == 0, out
    assert "1 passed" in out, out
    assert "environment not provisioned" in result.stdout, out
    # Only the missing one is named; pytest, which is installed, is not.
    said = [ln for ln in result.stdout.splitlines() if "`dev` extra" in ln]
    assert len(said) == 1, out
    assert said[0].startswith(f"{ABSENT} from pyproject.toml"), out
    assert "uv sync --all-extras" in said[0], out
    assert "uv run pytest" in said[0], out


def test_a_worktree_whose_dev_extras_are_installed_says_nothing(tmp_path):
    """The other direction: a provisioned environment gets no warning."""
    wt = _worktree(tmp_path, ["pytest>=7.0"])

    result = _suite(wt)
    out = result.stdout + result.stderr

    assert result.returncode == 0, out
    assert "1 passed" in out, out
    assert "not provisioned" not in out, out


def test_a_missing_pyproject_is_not_reported_as_nothing_missing(tmp_path):
    """"Could not tell" is its own answer, not silence."""
    wt = _worktree(tmp_path, ["pytest>=7.0"])
    (wt / "pyproject.toml").unlink()

    result = _suite(wt)
    out = result.stdout + result.stderr

    assert "environment not provisioned" in result.stdout, out
    assert "could not read" in result.stdout, out
    assert "to check the dev extras" in result.stdout, out


def _check():
    spec = importlib.util.spec_from_file_location(
        "kit_conftest_under_test", KIT_ROOT / "tests" / "conftest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module._dev_extras_report


def _report(tmp_path: Path, body: str) -> str:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(body)
    return _check()(pyproject)


def _dev(*entries: str) -> str:
    listed = ", ".join(f'"{e}"' for e in entries)
    return f'[project]\nname = "p"\n[project.optional-dependencies]\ndev = [{listed}]\n'


def test_a_requirement_whose_marker_does_not_apply_is_not_expected(tmp_path):
    body = _dev("pytest>=7.0", f"{ABSENT}; python_version < '3.0'")
    assert _report(tmp_path, body) == ""


def test_a_requirement_whose_marker_applies_is_expected(tmp_path):
    body = _dev(f"{ABSENT}; python_version >= '3.0'")
    assert _report(tmp_path, body).startswith(f"{ABSENT} from pyproject.toml")


def test_an_installed_version_the_requirement_excludes_is_named(tmp_path):
    report = _report(tmp_path, _dev("pytest>=99999"))
    assert report.startswith("pytest>=99999 (found "), report


def test_a_lookup_that_raises_is_an_entry_it_could_not_read(tmp_path, monkeypatch):
    """A corrupt dist-info must not turn a passing run into an internal error."""
    def broken(name):
        raise RuntimeError("corrupt metadata")

    monkeypatch.setattr(importlib.metadata, "version", broken)
    report = _report(tmp_path, _dev("pytest>=7.0"))
    assert "could not read the dev-extra entry 'pytest>=7.0'" in report


def test_the_report_names_the_interpreter_it_checked(tmp_path):
    assert sys.executable in _report(tmp_path, _dev(f"{ABSENT}>=1"))


@pytest.mark.parametrize("body,said", [
    (_dev("pytest>=7.0", "=not a requirement="), "could not read the dev-extra entry"),
    ('[project]\nname = "p"\n', "declares no [project.optional-dependencies].dev"),
    ('[project]\nname = "p"\n[project.optional-dependencies]\ndev = "pytest"\n',
     "is not a list"),
    ("[project\n", "could not read"),
])
def test_what_the_check_cannot_read_is_said(tmp_path, body, said):
    assert said in _report(tmp_path, body)


def test_the_kits_own_dev_extra_is_readable():
    """The real pyproject.toml parses, so the check is not a silent no-op."""
    report = _check()(KIT_ROOT / "pyproject.toml")
    assert "could not" not in report and "declares no" not in report, report
