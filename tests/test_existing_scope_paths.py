"""ISSUE-121: `_existing` returns regular files of the worktree only, and a
non-ASCII path arrives from git as itself."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402

PY_FAIL = "def test_x():\n    assert 1 == 2\n"
UNI = "tests/test_uni_\ud55c\uae00_\u00e9.py"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=repo, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "pyproject.toml").write_text("[tool.pytest.ini_options]\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    return repo


def _branch(repo: Path, files: dict) -> Path:
    wt = repo.parent / "wt" / "issue-001-x"
    _git(repo, "worktree", "add", "-q", "-b", "issue/ISSUE-001-x", str(wt), "HEAD")
    for rel, source in files.items():
        path = wt / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    _git(wt, "add", "-A")
    _git(wt, "commit", "-q", "-m", "tests")
    return wt


# ── type (AC-1, AC-2) ─────────────────────────────────────────────────────

def test_a_directory_named_like_a_test_is_not_returned(tmp_path):
    (tmp_path / "tests" / "test_link.py").mkdir(parents=True)
    (tmp_path / "tests" / "test_real.py").write_text(PY_FAIL)
    assert vc._existing(str(tmp_path), {"tests/test_link.py", "tests/test_real.py"}) == {
        "tests/test_real.py"}


def test_a_symlink_to_a_directory_is_not_returned(tmp_path):
    (tmp_path / "tests" / "real_dir").mkdir(parents=True)
    os.symlink(tmp_path / "tests" / "real_dir", tmp_path / "tests" / "test_link.py")
    assert vc._existing(str(tmp_path), {"tests/test_link.py"}) == set()


def test_the_symlink_policy(tmp_path):
    """Followed; what it leads to must be a regular file inside the tree."""
    wt = tmp_path / "wt"
    (wt / "tests").mkdir(parents=True)
    (wt / "shared.py").write_text(PY_FAIL)
    (tmp_path / "outside.py").write_text(PY_FAIL)
    os.symlink(wt / "shared.py", wt / "tests" / "test_inside.py")
    os.symlink(tmp_path / "outside.py", wt / "tests" / "test_outside.py")
    os.symlink(wt / "nowhere.py", wt / "tests" / "test_dangling.py")
    names = {"tests/test_inside.py", "tests/test_outside.py", "tests/test_dangling.py",
             "../outside.py", str(tmp_path / "outside.py")}
    assert vc._existing(str(wt), names) == {"tests/test_inside.py"}


def test_containment_does_not_rest_on_has_real_tests(tmp_path):
    """AC-2: with `_has_real_tests` softened to allow anything, the
    directory is still out of the scope."""
    (tmp_path / "tests" / "test_link.py").mkdir(parents=True)
    with patch.object(vc, "_has_real_tests", lambda *a, **k: True):
        files = vc._existing(str(tmp_path), {"tests/test_link.py"})
        assert vc._branch_test_files(files, str(tmp_path)) == []


def test_an_unreadable_probe_is_not_a_file(tmp_path, monkeypatch):
    def boom(self, *a, **k):
        raise PermissionError(13, "denied")
    monkeypatch.setattr(Path, "is_file", boom)
    assert vc._existing(str(tmp_path), {"x.py"}) == set()


def test_ordinary_paths_are_unchanged(tmp_path):
    """AC-5: no new refusal for plain files, nested ones, spaces and dashes."""
    names = {"tests/test_a.py", "src/pkg/mod.py", "tests/- weird.test.js",
             "tests/with space/test_b.py", "README.md"}
    for rel in names:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x")
    assert vc._existing(str(tmp_path), names | {"gone.py", ""}) == names


# ── encoding (AC-3, AC-4) ─────────────────────────────────────────────────

def test_the_pre_fix_control_git_quotes_a_non_ascii_path_by_default(repo):
    """Recorded, so the fix below is not vacuous: without the setting the
    path arrives C-quoted and names nothing on disk."""
    wt = _branch(repo, {UNI: PY_FAIL})
    raw = _git(wt, "diff", "--name-only", "main").strip()
    assert raw.startswith('"tests/test_uni_\\') and raw.endswith('.py"')
    assert not (wt / raw).exists()


def test_a_non_ascii_path_arrives_as_itself(repo):
    wt = _branch(repo, {UNI: PY_FAIL})
    (wt / "tests" / "\u00fc_untracked.py").write_text("x")
    changed = vc._changed_files_vs_base(str(wt), "main")
    assert UNI in changed and "tests/\u00fc_untracked.py" in changed
    assert vc._existing(str(wt), changed) == {UNI, "tests/\u00fc_untracked.py"}


def test_red_finds_a_branch_whose_only_test_has_a_non_ascii_name(repo, capsys, monkeypatch):
    """AC-3, at the real consumer: real git, real pytest."""
    wt = _branch(repo, {UNI: PY_FAIL})
    monkeypatch.chdir(repo)
    ok = vc.verify_implement_red("ISSUE-001")
    out = capsys.readouterr().out
    assert "no test files found" not in out, out
    assert ok is True, out


@pytest.mark.parametrize("name", ["tests/test_a\nFAIL: forged.py", "tests/test_\x1b[2Kb.py",
                                  'tests/test_"q".py', "tests/test_b\\s.py"])
def test_a_control_character_quote_or_backslash_stays_c_quoted(repo, name):
    """AC-4: `quotePath=false` leaves these quoted, so a newline or an ESC
    in a file name cannot reach a gate's output as itself. `-z` would
    deliver them raw."""
    wt = _branch(repo, {name: PY_FAIL})
    changed = vc._changed_files_vs_base(str(wt), "main")
    assert name not in changed
    assert all("\n" not in path and "\x1b" not in path for path in changed)
    assert len(changed) == 1 and next(iter(changed)).startswith('"')
    assert vc._existing(str(wt), changed) == set()


def test_the_setting_is_appended_to_an_existing_git_config_env(monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_COUNT", "2")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "user.name")
    env = vc._unquoted_paths_env()
    assert env["GIT_CONFIG_COUNT"] == "3" and env["GIT_CONFIG_KEY_0"] == "user.name"
    assert (env["GIT_CONFIG_KEY_2"], env["GIT_CONFIG_VALUE_2"]) == ("core.quotePath", "false")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "junk")
    assert vc._unquoted_paths_env()["GIT_CONFIG_COUNT"] == "1"


def test_the_git_commands_themselves_are_unchanged(repo):
    """Every test double in this suite matches on `cmd[:2]`."""
    wt = _branch(repo, {"tests/test_a.py": PY_FAIL})
    seen, real = [], vc._run

    def run(cmd, **kw):
        seen.append((cmd, kw.get("env", {}).get("GIT_CONFIG_COUNT")))
        return real(cmd, **kw)

    with patch.object(vc, "_run", side_effect=run):
        vc._changed_files_vs_base(str(wt), "main")
    readers = [(cmd, n) for cmd, n in seen if cmd[1] in ("diff", "ls-files")]
    assert len(readers) == 4
    assert all(cmd[0] == "git" and "-z" not in cmd and "-c" not in cmd for cmd, _ in readers)
    assert all(n is not None for _, n in readers)
