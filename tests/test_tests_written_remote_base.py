"""ISSUE-182: `implement/tests-written` reads the branch's committed test
files in a clone whose default branch exists only as `origin/<base>`.

Before: the gate diffed against the bare name `develop`, `git diff develop`
failed, and a committed test was reported as never written (`FAIL: no test
files were created or modified.`). `implement/red` already resolved
`origin/<base>`; both gates now share `_resolve_delta_base`.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402

REAL = "def test_new_feature():\n    assert 1 + 1 == 2\n"
EMPTY_JS = "import { expect } from 'vitest'\nit('todo', () => {})\n"


def _git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True)
    assert r.returncode == 0, f"git {args} failed in {cwd}: {r.stderr}"
    return r.stdout.strip()


def _identity(repo: Path) -> None:
    _git(repo, "config", "user.email", "probe@example.com")
    _git(repo, "config", "user.name", "Probe")
    _git(repo, "config", "commit.gpgsign", "false")


def _develop_clone(root: Path, path: str, content: str) -> Path:
    """A bare origin with `HEAD -> develop`, a fresh clone on a branch cut
    from `origin/develop`, no local `develop`, and one committed test."""
    origin = root / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "develop", str(origin)], check=True)
    seed = root / "seed"
    seed.mkdir()
    _git(seed, "init", "-q", "-b", "develop")
    _identity(seed)
    (seed / "README.md").write_text("x\n")
    _git(seed, "add", "-A")
    _git(seed, "commit", "-q", "-m", "base")
    _git(seed, "remote", "add", "origin", str(origin))
    _git(seed, "push", "-q", "-u", "origin", "develop")
    clone = root / "clone"
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True)
    _identity(clone)
    _git(clone, "checkout", "-q", "-b", "issue/ISSUE-182-x")
    _git(clone, "branch", "-q", "-D", "develop")
    (clone / path).parent.mkdir(parents=True, exist_ok=True)
    (clone / path).write_text(content)
    _git(clone, "add", "-A")
    _git(clone, "commit", "-q", "-m", "test")
    # Fixture pins: the measured shape, not a clone where `develop` resolves.
    assert subprocess.run(["git", "rev-parse", "--verify", "--quiet", "develop"],
                          cwd=str(clone)).returncode != 0
    assert _git(clone, "symbolic-ref", "refs/remotes/origin/HEAD") == "refs/remotes/origin/develop"
    return clone


def _tests_written(clone: Path, monkeypatch, capsys) -> tuple[bool, str]:
    monkeypatch.chdir(clone)  # `_default_branch` reads the process's checkout
    monkeypatch.setattr(vc, "_find_worktree_path", lambda _i: str(clone))
    monkeypatch.setattr(vc, "_check_ac_test_coverage", lambda *a, **k: False)
    ok = vc.verify_implement_tests_written("ISSUE-182")
    return ok, capsys.readouterr().out


def test_a_committed_real_test_is_seen_without_a_local_default_branch(tmp_path, monkeypatch, capsys):
    clone = _develop_clone(tmp_path, "tests/test_new.py", REAL)
    ok, out = _tests_written(clone, monkeypatch, capsys)
    assert ok is True, out
    assert "no test files were created" not in out
    assert "UNVERIFIED" not in out, out


def test_a_committed_empty_js_test_is_refused_without_a_local_default_branch(tmp_path, monkeypatch, capsys):
    """The merge base comes from `origin/develop`, so ISSUE-177's refusal applies."""
    clone = _develop_clone(tmp_path, "tests/a.test.ts", EMPTY_JS)
    ok, out = _tests_written(clone, monkeypatch, capsys)
    assert ok is False, out
    assert "contain no real assertions: tests/a.test.ts" in out, out


def test_the_control_with_a_local_default_branch_agrees(tmp_path, monkeypatch, capsys):
    """Varying exactly one thing: the local `develop` exists."""
    clone = _develop_clone(tmp_path, "tests/test_new.py", REAL)
    _git(clone, "branch", "-q", "develop", "origin/develop")
    ok, out = _tests_written(clone, monkeypatch, capsys)
    assert ok is True, out


def test_no_resolvable_base_says_the_scope_is_partial(tmp_path, monkeypatch, capsys):
    """Neither `develop` nor `origin/develop`: the verdict is the old one (an
    untracked test is still seen), and the gate says committed files are not."""
    repo = tmp_path / "solo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "work")
    _identity(repo)
    (repo / "README.md").write_text("x\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    (repo / "tests").mkdir()
    (repo / "tests/test_new.py").write_text(REAL)
    monkeypatch.setattr(vc, "_default_branch", lambda: "develop")
    ok, out = _tests_written(repo, monkeypatch, capsys)
    assert ok is True, out
    assert ("UNVERIFIED scope: neither 'develop' nor 'origin/develop' resolves in the "
            "worktree, so only uncommitted and untracked files are seen") in out, out


def test_no_resolvable_base_refuses_nothing_new(tmp_path, monkeypatch, capsys):
    """With the branch's files unknown, ISSUE-177's refusal is not applied."""
    repo = tmp_path / "solo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "work")
    _identity(repo)
    (repo / "README.md").write_text("x\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    (repo / "tests").mkdir()
    (repo / "tests/a.test.ts").write_text(EMPTY_JS)
    monkeypatch.setattr(vc, "_default_branch", lambda: "develop")
    ok, out = _tests_written(repo, monkeypatch, capsys)
    assert ok is True, out


def test_a_base_without_a_fork_point_prints_the_two_dot_caveat(tmp_path, monkeypatch, capsys):
    """The base resolves but shares no history with HEAD (SPEC-114's caveat)."""
    repo = tmp_path / "orphan"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "develop")
    _identity(repo)
    (repo / "README.md").write_text("x\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "checkout", "-q", "--orphan", "issue/x")
    (repo / "tests").mkdir()
    (repo / "tests/test_new.py").write_text(REAL)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "orphan")
    monkeypatch.setattr(vc, "_default_branch", lambda: "develop")
    ok, out = _tests_written(repo, monkeypatch, capsys)
    assert "UNVERIFIED scope: HEAD has no merge base with 'develop'" in out, out


@pytest.mark.parametrize("local,remote,expected", [
    (True, True, "develop"),
    (False, True, "origin/develop"),
    (False, False, None),
])
def test_resolve_delta_base_prefers_the_local_form(local, remote, expected, monkeypatch):
    def unresolvable(wt, base):
        return not (local if base == "develop" else remote)
    monkeypatch.setattr(vc, "_delta_base_unresolvable", unresolvable)
    assert vc._resolve_delta_base("/wt", "develop") == expected
