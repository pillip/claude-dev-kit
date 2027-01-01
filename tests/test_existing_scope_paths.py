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
    """Followed; what it leads to must be a regular file. A link to a file
    outside the tree stays in scope — pytest collects it, so the hollow-test
    check must read it (PR #233 review round 2)."""
    wt = tmp_path / "wt"
    (wt / "tests").mkdir(parents=True)
    (wt / "shared.py").write_text(PY_FAIL)
    (tmp_path / "outside.py").write_text("def test_hollow():\n    pass\n")
    os.symlink(wt / "shared.py", wt / "tests" / "test_inside.py")
    os.symlink(tmp_path / "outside.py", wt / "tests" / "test_outside.py")
    os.symlink(wt / "nowhere.py", wt / "tests" / "test_dangling.py")
    names = {"tests/test_inside.py", "tests/test_outside.py", "tests/test_dangling.py"}
    kept = vc._existing(str(wt), names)
    assert kept == {"tests/test_inside.py", "tests/test_outside.py"}
    # And the hollow file behind the outside link is still read as hollow.
    assert vc._has_real_tests("tests/test_outside.py", str(wt)) is False
    assert vc._has_real_tests("tests/test_inside.py", str(wt)) is True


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
    # Stated, not inherited: a developer's global `core.quotePath=false`
    # would otherwise fail this control on correct code.
    raw = _git(wt, "-c", "core.quotePath=true", "diff", "--name-only", "main").strip()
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


@pytest.mark.parametrize("sep", ["\u2028", "\u2029", "\u0085"])
def test_a_unicode_line_separator_in_a_name_does_not_split_it(repo, sep):
    """PR #233 review: `splitlines()` cut `x<U+2028>tests/test_real.py` in
    two, and the second half was a real file the branch never touched."""
    (repo / "tests").mkdir()
    (repo / "tests" / "test_real.py").write_text(PY_FAIL)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a base test")
    wt = _branch(repo, {f"x{sep}tests/test_real.py": "x"})
    changed = vc._changed_files_vs_base(str(wt), "main")
    assert "tests/test_real.py" not in changed and "x" not in changed
    assert len(changed) == 1
    assert vc._existing(str(wt), changed) == set()


@pytest.mark.parametrize("ch", ["\u009b", "\u202e", "\u2066", "\u200f", "\u061c",
                                "\u2028", "\x7f",
                                # Round 3: invisible format characters.
                                "\u200b", "\u2060", "\ufeff", "\U000e0041"])
def test_a_control_or_format_character_git_does_not_quote_is_escaped(repo, ch):
    """PR #233 review: git quotes bytes below 0x20, 0x7f, `"` and `\\`
    only. U+009B is a one-character CSI and U+202E reverses the text after
    it; both reached a gate's output raw."""
    name = f"tests/test_{ch}2Kb.py"
    wt = _branch(repo, {name: PY_FAIL})
    changed = vc._changed_files_vs_base(str(wt), "main")
    assert len(changed) == 1
    (path,) = changed
    assert path.isascii() and path.isprintable() and ch not in path, repr(path)
    assert vc._existing(str(wt), changed) == set()


def test_printable_path_leaves_ordinary_names_alone():
    for name in ("tests/test_a.py", UNI, "tests/\u00e9 \U0001f600.py", "a b/- c.js",
                 "tests/\u4e2d\u6587/test_\u3042.ts",
                 # Round 2: format characters that are ordinary spelling
                 # (ZWNJ in Persian, ZWJ in an emoji sequence, a soft hyphen),
                 "tests/test_\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645.py",
                 "tests/test_\U0001f468\u200d\U0001f469\u200d\U0001f467.py",
                 "tests/test_co\u00adop.py",
                 # and code points an older interpreter calls unassigned or
                 # private: the answer must not depend on its Unicode tables.
                 "tests/test_\U0001fae8.py", "tests/test_\ue000.py",
                 "tests/test_\U000e0100.py"):
        assert vc._printable_path(name) == name
    assert vc._printable_path("a\udce9.py") == '"a\\udce9.py"'


def test_a_name_that_is_not_utf8_is_read_not_raised(repo):
    """PR #233 review: raw path bytes under a strict decode raised
    UnicodeDecodeError out of every gate that reads the delta."""
    wt = _branch(repo, {"tests/test_a.py": PY_FAIL})
    raw = os.fsencode(str(wt / "tests")) + b"/caf\xe9.py"
    try:
        with open(raw, "wb") as handle:
            handle.write(b"x")
    except OSError:
        pytest.skip("this filesystem refuses a non-UTF-8 file name")
    changed = vc._changed_files_vs_base(str(wt), "main")
    assert "tests/test_a.py" in changed
    others = changed - {"tests/test_a.py"}
    assert len(others) == 1 and next(iter(others)).isascii()


def test_run_replaces_what_the_locale_cannot_decode(tmp_path):
    """Round 3: a runner printing UTF-8 under a euc-kr locale raised an
    uncaught UnicodeDecodeError out of the gate."""
    result = vc._run([sys.executable, "-c",
                      "import sys; sys.stdout.buffer.write(b'ok \\xff\\xfe end')"],
                     encoding="ascii")
    assert result.returncode == 0 and result.stdout.startswith("ok ")
    assert result.stdout.endswith(" end")


def test_the_delta_is_decoded_with_the_filesystem_encoding(repo):
    wt = _branch(repo, {UNI: PY_FAIL})
    seen, real = [], vc._run

    def run(cmd, **kw):
        seen.append((kw.get("encoding"), kw.get("errors")))
        return real(cmd, **kw)

    with patch.object(vc, "_run", side_effect=run):
        assert UNI in vc._changed_files_vs_base(str(wt), "main")
    # `os.fsdecode`'s pair, so the name encodes back to the bytes on disk.
    assert seen[-4:] == [(sys.getfilesystemencoding(), sys.getfilesystemencodeerrors())] * 4


def test_a_symlink_loop_is_not_a_file(tmp_path):
    """PR #233 review: `resolve()` raises RuntimeError on a loop in Python
    3.11 and 3.12; `.exists()` answered False."""
    (tmp_path / "tests").mkdir()
    os.symlink("test_loop.py", tmp_path / "tests" / "test_loop.py")
    assert vc._existing(str(tmp_path), {"tests/test_loop.py"}) == set()


@pytest.mark.parametrize("error", [RuntimeError("Symlink loop"), ValueError("embedded null")])
def test_a_probe_that_raises_is_not_a_file(tmp_path, monkeypatch, error):
    (tmp_path / "a.py").write_text("x")

    def is_file(self, *a, **k):
        raise error

    monkeypatch.setattr(Path, "is_file", is_file)
    assert vc._existing(str(tmp_path), {"a.py"}) == set()


@pytest.mark.parametrize("name", [
    "tests/test_\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645.py",
    "tests/test_\U0001f468\u200d\U0001f469.py"])
def test_a_name_with_a_joiner_is_found(repo, name):
    wt = _branch(repo, {name: PY_FAIL})
    changed = vc._changed_files_vs_base(str(wt), "main")
    assert vc._existing(str(wt), changed) == {name}


@pytest.mark.parametrize("encoding", ["latin-1", "ascii", "cp949", "utf-8"])
def test_a_gate_prints_its_verdict_whatever_stdout_can_encode(repo, encoding):
    """PR #233 review round 2: naming tests/test_한글.py on a latin-1 stdout
    raised UnicodeEncodeError instead of printing PASS or FAIL. The real
    CLI, real git."""
    _branch(repo, {UNI: PY_FAIL})
    script = Path(__file__).resolve().parents[1] / "scripts" / "verify_checkpoint.py"
    env = {**os.environ, "PYTHONIOENCODING": encoding, "PYTHONUTF8": "0"}
    result = subprocess.run(
        [sys.executable, str(script), "--skill", "implement", "--phase", "tests-written",
         "--issue", "ISSUE-001"], cwd=repo, env=env, capture_output=True)
    out = result.stdout.decode(encoding, "replace") + result.stderr.decode(encoding, "replace")
    assert "Traceback" not in out and "UnicodeEncodeError" not in out, out
    assert result.returncode == 0, out
    assert "PASS" in out and "test_uni_" in out, out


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
