"""Unit tests for scripts/verify_checkpoint.py."""

from __future__ import annotations

import builtins
import json
import os
import re
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import sys

# Import the module under test
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc


# ── helpers ───────────────────────────────────────────────────────────


def _mock_run(returncode=0, stdout="", stderr=""):
    """Create a mock CompletedProcess."""
    result = MagicMock(spec=subprocess.CompletedProcess)
    result.returncode = returncode
    result.stdout = stdout
    result.stderr = stderr
    return result


def _setup_issues(tmp_path: Path, content: str) -> None:
    """Write issues.md and patch _repo_root to return tmp_path."""
    (tmp_path / "issues.md").write_text(content)


@pytest.fixture(autouse=True)
def _this_repository(monkeypatch):
    """The fixtures' pull URLs name `org/repo`; the gates compare a URL's
    repository with `gh repo view` (ISSUE-199), tested in
    tests/test_pr_field_reader.py."""
    monkeypatch.setattr(vc, "_this_repo_url", lambda: "https://github.com/org/repo")


@pytest.fixture()
def repo_root(tmp_path, monkeypatch):
    """Fixture that patches _repo_root to return tmp_path."""
    monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
    return tmp_path


# ── _extract_field ────────────────────────────────────────────────────


class TestExtractField:
    def test_extracts_existing_field(self):
        text = "- Status: done\n- PR: https://github.com/org/repo/pull/42\n"
        assert vc._extract_field(text, "Status") == "done"
        assert vc._extract_field(text, "PR") == "https://github.com/org/repo/pull/42"

    def test_returns_empty_for_missing_field(self):
        text = "- Status: doing\n"
        assert vc._extract_field(text, "PR") == ""

    def test_handles_empty_value(self):
        text = "- Branch:\n- Status: backlog\n"
        assert vc._extract_field(text, "Branch") == ""

    def test_handles_whitespace_around_value(self):
        text = "- GH-Issue:   #55  \n"
        assert vc._extract_field(text, "GH-Issue") == "#55"


# ── _run — FileNotFoundError handling ─────────────────────────────────


class TestRun:
    def test_returns_127_when_command_not_found(self):
        result = vc._run(["nonexistent_binary_xyz_123"])
        assert result.returncode == 127
        assert "command not found" in result.stderr
        # ISSUE-117: the code is SYNTHESISED, and callers must be able to tell.
        # A child is free to choose 127 itself, and npm forwards it verbatim.
        assert vc._synthesised_reason(result) == "binary-absent"

    def test_normal_command_works(self):
        result = vc._run(["python3", "--version"])
        assert result.returncode == 0
        assert vc._synthesised_reason(result) is None

    def test_a_child_that_chooses_127_is_not_tagged(self):
        """ISSUE-117 — the disarm direction for the tag above.

        Without this, ``_synthesised_reason`` could return ``"binary-absent"``
        for every 127 and both the assertion above and the gate that reads it
        would still pass.
        """
        result = vc._run(["python3", "-c", "import sys; sys.exit(127)"])
        assert result.returncode == 127
        assert vc._synthesised_reason(result) is None


# ── _repo_root ────────────────────────────────────────────────────────


class TestRepoRoot:
    def test_returns_path(self):
        """_repo_root should return a Path (basic smoke test)."""
        root = vc._repo_root()
        assert isinstance(root, Path)


# ── _default_branch ──────────────────────────────────────────────────


class TestDefaultBranch:
    def test_detects_main(self):
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout="refs/remotes/origin/main\n")):
            assert vc._default_branch() == "main"

    def test_detects_master(self):
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout="refs/remotes/origin/master\n")):
            assert vc._default_branch() == "master"

    def test_fallback_to_main(self):
        """When symbolic-ref fails, fall back to checking refs/heads."""
        call_count = {"n": 0}

        def side_effect(cmd, **kwargs):
            call_count["n"] += 1
            if "symbolic-ref" in cmd:
                return _mock_run(1)
            if "main" in cmd:
                return _mock_run(0)
            return _mock_run(1)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc._default_branch() == "main"


# ── _find_issue_block ─────────────────────────────────────────────────


class TestFindIssueBlock:
    def test_returns_block_for_existing_issue(self, repo_root):
        _setup_issues(
            repo_root,
            "### ISSUE-001: First issue\n"
            "- Status: doing\n"
            "- GH-Issue: #1\n"
            "\n"
            "### ISSUE-002: Second issue\n"
            "- Status: backlog\n",
        )
        block = vc._find_issue_block("ISSUE-001")
        assert block is not None
        assert "First issue" in block
        assert "Second issue" not in block

    def test_returns_last_issue_without_trailing_newline(self, repo_root):
        _setup_issues(
            repo_root,
            "### ISSUE-001: First\n"
            "- Status: doing\n"
            "### ISSUE-002: Last\n"
            "- Status: done\n"
            "- PR: #99",  # no trailing newline
        )
        block = vc._find_issue_block("ISSUE-002")
        assert block is not None
        assert "PR: #99" in block

    def test_returns_none_for_missing_issue(self, repo_root):
        _setup_issues(repo_root, "### ISSUE-001: Only issue\n- Status: doing\n")
        assert vc._find_issue_block("ISSUE-999") is None

    def test_returns_none_when_file_missing(self, repo_root):
        # issues.md not created — repo_root points to empty tmp_path
        assert vc._find_issue_block("ISSUE-001") is None


# ── _find_worktree_path ───────────────────────────────────────────────


class TestFindWorktreePath:
    def test_finds_exact_match(self):
        stdout = "worktree /tmp/wt/issue/issue-001-slug\nbranch refs/heads/issue/issue-001-slug\n"
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=stdout)):
            assert vc._find_worktree_path("ISSUE-001") == "/tmp/wt/issue/issue-001-slug"

    def test_does_not_match_similar_ids(self):
        """ISSUE-001 must NOT match worktree for ISSUE-0010."""
        stdout = "worktree /tmp/wt/issue/issue-0010-other\nbranch refs/heads/issue/issue-0010-other\n"
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=stdout)):
            assert vc._find_worktree_path("ISSUE-001") is None

    def test_returns_none_when_no_worktree(self):
        stdout = "worktree /main\n"
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=stdout)):
            assert vc._find_worktree_path("ISSUE-001") is None


# ── Implement verifiers ──────────────────────────────────────────────


class TestVerifyImplementIssue:
    def test_pass_when_issue_exists(self, repo_root):
        _setup_issues(
            repo_root,
            "### ISSUE-001: Test issue\n"
            "- GH-Issue: https://github.com/org/repo/issues/1\n"
            "- Status: doing\n",
        )
        with patch.object(vc, "_run", return_value=_mock_run(0)):
            assert vc.verify_implement_issue("ISSUE-001") is True

    def test_fail_when_no_gh_issue_field(self, repo_root):
        _setup_issues(repo_root, "### ISSUE-001: Test issue\n- Status: doing\n")
        assert vc.verify_implement_issue("ISSUE-001") is False

    def test_fail_when_issues_md_missing(self, repo_root):
        assert vc.verify_implement_issue("ISSUE-001") is False

    def test_fail_when_gh_view_fails(self, repo_root):
        _setup_issues(
            repo_root,
            "### ISSUE-001: Test issue\n"
            "- GH-Issue: #1\n",
        )
        with patch.object(vc, "_run", return_value=_mock_run(1, stderr="not found")):
            assert vc.verify_implement_issue("ISSUE-001") is False


class TestVerifyImplementWorktree:
    def test_pass_when_worktree_exists(self):
        stdout = "worktree /tmp/wt/issue/issue-001-slug\nbranch refs/heads/issue/issue-001-slug\n"
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=stdout)):
            assert vc.verify_implement_worktree("ISSUE-001") is True

    def test_fail_when_no_matching_worktree(self):
        stdout = "worktree /tmp/wt/issue/issue-999-other\n"
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=stdout)):
            assert vc.verify_implement_worktree("ISSUE-001") is False

    def test_no_false_positive_on_similar_id(self):
        """ISSUE-001 must NOT match ISSUE-0010."""
        stdout = "worktree /tmp/wt/issue/issue-0010-feature\n"
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=stdout)):
            assert vc.verify_implement_worktree("ISSUE-001") is False


class TestVerifyImplementCode:
    @pytest.fixture(autouse=True)
    def _patch_default_branch(self, monkeypatch):
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")

    def test_pass_with_committed_non_docs_changes(self):
        wt_path = "/tmp/wt/issue/issue-001-slug"

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=f"worktree {wt_path}\n")
            if cmd[:2] == ["git", "diff"] and "main" in cmd:
                return _mock_run(0, stdout="src/main.py\ntests/test_main.py\n")
            return _mock_run(0, stdout="")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_code("ISSUE-001") is True

    def test_pass_with_untracked_files(self):
        wt_path = "/tmp/wt/issue/issue-001-slug"

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=f"worktree {wt_path}\n")
            if "ls-files" in cmd:
                return _mock_run(0, stdout="src/new_file.py\n")
            return _mock_run(0, stdout="")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_code("ISSUE-001") is True

    def test_fail_with_only_docs_changes(self):
        wt_path = "/tmp/wt/issue/issue-001-slug"

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=f"worktree {wt_path}\n")
            if cmd[:2] == ["git", "diff"] and "main" in cmd:
                return _mock_run(0, stdout="docs/readme.md\ndocs/notes.md\n")
            return _mock_run(0, stdout="")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_code("ISSUE-001") is False

    def test_fail_with_no_changes_at_all(self):
        wt_path = "/tmp/wt/issue/issue-001-slug"

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=f"worktree {wt_path}\n")
            return _mock_run(0, stdout="")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_code("ISSUE-001") is False


class TestHasRealTests:
    """Tests for _has_real_tests() — hollow test detection."""

    def test_empty_python_file_fails(self, tmp_path):
        (tmp_path / "test_empty.py").write_text("")
        assert vc._has_real_tests("test_empty.py", str(tmp_path)) is False

    def test_pass_only_python_file_fails(self, tmp_path):
        (tmp_path / "test_stub.py").write_text("def test_nothing():\n    pass\n")
        assert vc._has_real_tests("test_stub.py", str(tmp_path)) is False

    def test_python_file_with_assert_passes(self, tmp_path):
        (tmp_path / "test_real.py").write_text(
            "def test_addition():\n    assert 1 + 1 == 2\n"
        )
        assert vc._has_real_tests("test_real.py", str(tmp_path)) is True

    def test_python_file_with_mock_passes(self, tmp_path):
        (tmp_path / "test_mock.py").write_text(
            "from unittest.mock import mock\n"
            "def test_with_mock():\n    mock.call()\n"
        )
        assert vc._has_real_tests("test_mock.py", str(tmp_path)) is True

    def test_python_file_with_pytest_raises_passes(self, tmp_path):
        (tmp_path / "test_raises.py").write_text(
            "import pytest\n"
            "def test_error():\n    with pytest.raises(ValueError): pass\n"
        )
        assert vc._has_real_tests("test_raises.py", str(tmp_path)) is True

    def test_python_file_without_test_functions_fails(self, tmp_path):
        (tmp_path / "test_no_funcs.py").write_text(
            "# Just a comment\nprint('hello')\n"
        )
        assert vc._has_real_tests("test_no_funcs.py", str(tmp_path)) is False

    def test_js_file_with_expect_passes(self, tmp_path):
        (tmp_path / "app.test.ts").write_text(
            "describe('app', () => {\n"
            "  it('works', () => { expect(true).toBe(true); });\n"
            "});\n"
        )
        assert vc._has_real_tests("app.test.ts", str(tmp_path)) is True

    def test_js_file_without_expect_fails(self, tmp_path):
        (tmp_path / "app.test.ts").write_text(
            "describe('app', () => {\n"
            "  it('empty', () => {});\n"
            "});\n"
        )
        assert vc._has_real_tests("app.test.ts", str(tmp_path)) is False

    def test_js_file_without_test_block_fails(self, tmp_path):
        (tmp_path / "app.test.js").write_text("console.log('no tests');\n")
        assert vc._has_real_tests("app.test.js", str(tmp_path)) is False

    def test_nonexistent_file_fails(self, tmp_path):
        assert vc._has_real_tests("missing.py", str(tmp_path)) is False

    def test_unknown_extension_passes(self, tmp_path):
        (tmp_path / "test_file.rb").write_text("# ruby file")
        assert vc._has_real_tests("test_file.rb", str(tmp_path)) is True


class TestCheckAcTestCoverage:
    """Tests for _check_ac_test_coverage() — advisory AC matching."""

    def test_warns_on_uncovered_ac(self, repo_root, capsys):
        _setup_issues(
            repo_root,
            "### ISSUE-001: Login feature\n"
            "- Status: doing\n"
            "#### AC\n"
            "- [ ] User should authenticate with valid credentials\n"
            "- [ ] Invalid password returns error message\n",
        )
        # Write a test that only covers authentication
        tests_dir = repo_root / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_login.py").write_text(
            "def test_authenticate():\n    assert True\n"
        )
        result = vc._check_ac_test_coverage(
            "ISSUE-001", str(repo_root), ["tests/test_login.py"]
        )
        captured = capsys.readouterr()
        # Should fail on uncovered AC (blocking check)
        assert "FAIL" in captured.out
        assert result is True  # True means failure detected

    def test_no_warning_when_all_covered(self, repo_root, capsys):
        _setup_issues(
            repo_root,
            "### ISSUE-001: Login feature\n"
            "- Status: doing\n"
            "- [ ] authenticate with credentials\n",
        )
        tests_dir = repo_root / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_login.py").write_text(
            "def test_authenticate_with_credentials():\n    assert True\n"
        )
        vc._check_ac_test_coverage(
            "ISSUE-001", str(repo_root), ["tests/test_login.py"]
        )
        captured = capsys.readouterr()
        assert "WARN" not in captured.out

    def test_no_crash_when_issue_missing(self, repo_root, capsys):
        _setup_issues(repo_root, "### ISSUE-002: Other\n- Status: doing\n")
        vc._check_ac_test_coverage("ISSUE-001", str(repo_root), [])
        # Should not crash, just return silently


class TestVerifyImplementTestsWrittenStrengthened:
    """Tests for strengthened verify_implement_tests_written — hollow test rejection."""

    @pytest.fixture(autouse=True)
    def _patch_default_branch(self, monkeypatch):
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")

    def test_fail_with_hollow_test_file(self, repo_root, tmp_path):
        """Test file exists but contains no assertions — should FAIL."""
        wt_path = tmp_path / "wt" / "issue" / "issue-001-slug"
        wt_path.mkdir(parents=True)

        tests_dir = wt_path / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_hollow.py").write_text("def test_nothing():\n    pass\n")

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=f"worktree {wt_path}\n")
            if cmd[:2] == ["git", "diff"] and "main" in cmd:
                return _mock_run(0, stdout="tests/test_hollow.py\n")
            return _mock_run(0, stdout="")

        _setup_issues(repo_root, "### ISSUE-001: Test\n- Status: doing\n")
        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_tests_written("ISSUE-001") is False

    def test_pass_with_real_test_file(self, repo_root, tmp_path):
        """Test file with real assertions — should PASS."""
        wt_path = tmp_path / "wt" / "issue" / "issue-001-slug"
        wt_path.mkdir(parents=True)

        tests_dir = wt_path / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_real.py").write_text(
            "def test_addition():\n    assert 1 + 1 == 2\n"
        )

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=f"worktree {wt_path}\n")
            if cmd[:2] == ["git", "diff"] and "main" in cmd:
                return _mock_run(0, stdout="tests/test_real.py\n")
            return _mock_run(0, stdout="")

        _setup_issues(repo_root, "### ISSUE-001: Test\n- Status: doing\n")
        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_tests_written("ISSUE-001") is True


    def test_integration_advice_names_the_counted_path_not_a_pytest_marker(
            self, repo_root, tmp_path, capsys):
        """ISSUE-159 item 2. A JS-only project with a High-risk test plan got
        "with @pytest.mark.integration" — a marker this check never reads.
        The advice must name what it counts: a file under `integration/`."""
        wt_path = tmp_path / "wt" / "issue" / "issue-001-slug"
        (wt_path / "__tests__").mkdir(parents=True)
        (wt_path / "package.json").write_text('{"scripts": {"test": "jest"}}')
        (wt_path / "__tests__" / "sum.test.ts").write_text(
            "it('adds', () => { expect(1 + 1).toBe(2); });\n")

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=f"worktree {wt_path}\n")
            if cmd[:2] == ["git", "diff"] and "main" in cmd:
                return _mock_run(0, stdout="__tests__/sum.test.ts\n")
            return _mock_run(0, stdout="")

        _setup_issues(repo_root, "### ISSUE-001: Test\n- Status: doing\n")
        with patch.object(vc, "_run", side_effect=side_effect), \
                patch.object(vc, "_test_plan_has_high_risk", return_value=True):
            vc.verify_implement_tests_written("ISSUE-001")

        out = capsys.readouterr().out
        assert "no integration tests found" in out, out
        advice = [l for l in out.splitlines() if "Consider adding" in l]
        assert len(advice) == 1, out
        assert "`integration/` directory" in advice[0], advice
        assert "pytest" not in advice[0], advice


class TestVerifyImplementTest:
    def test_pass_when_pytest_succeeds(self, tmp_path):
        wt_path = str(tmp_path)
        # Create markers so the function detects Python project
        (tmp_path / "pyproject.toml").write_text("[tool.pytest]\n")
        wt_stdout = f"worktree {wt_path}\n"

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=wt_stdout)
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            # Guard (TC-047g): without this patch, the slug-less worktree mock
            # makes _find_worktree_path return None -> wt = Path.cwd() (real
            # repo root) -> _run_verify_gates spawns a real recursive
            # full-suite pytest in-process.
            with patch.object(vc, "_run_verify_gates", return_value=True) as mock_gates:
                assert vc.verify_implement_test("ISSUE-001") is True
            mock_gates.assert_called_once()

    def test_fail_when_pytest_fails(self, tmp_path):
        wt_path = str(tmp_path)
        (tmp_path / "pyproject.toml").write_text("[tool.pytest]\n")
        wt_stdout = f"worktree {wt_path}\n"

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=wt_stdout)
            return _mock_run(1, stdout="FAILED")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_test("ISSUE-001") is False

    def test_runs_in_worktree_cwd(self, tmp_path):
        """Verify pytest is invoked with cwd set to the worktree path."""
        # Create a worktree-like path that contains the issue slug
        wt_dir = tmp_path / "wt" / "issue" / "issue-001-slug"
        wt_dir.mkdir(parents=True)
        (wt_dir / "pyproject.toml").write_text("[tool.pytest]\n")
        wt_path = str(wt_dir)
        wt_stdout = f"worktree {wt_path}\n"
        captured_cwds = []

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=wt_stdout)
            captured_cwds.append(kwargs.get("cwd"))
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            vc.verify_implement_test("ISSUE-001")

        # At least one call should use the worktree path as cwd
        assert wt_path in captured_cwds

    def test_fallback_when_pytest_cov_missing(self, tmp_path):
        """When pytest-cov is not installed, should fall back to plain pytest."""
        wt_path = str(tmp_path)
        (tmp_path / "pyproject.toml").write_text("[tool.pytest]\n")
        wt_stdout = f"worktree {wt_path}\n"
        call_count = {"n": 0}

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=wt_stdout)
            call_count["n"] += 1
            if call_count["n"] == 1 and "--cov=." in cmd:
                # First call with coverage fails
                return _mock_run(1, stderr="unrecognized arguments: --cov")
            return _mock_run(0)  # Fallback plain pytest passes

        with patch.object(vc, "_run", side_effect=side_effect):
            # Guard (TC-047g): without this patch, the slug-less worktree mock
            # makes _find_worktree_path return None -> wt = Path.cwd() (real
            # repo root) -> _run_verify_gates spawns a real recursive
            # full-suite pytest in-process.
            with patch.object(vc, "_run_verify_gates", return_value=True) as mock_gates:
                assert vc.verify_implement_test("ISSUE-001") is True
            mock_gates.assert_called_once()


class TestVerifyImplementPush:
    def test_pass_when_remote_branch_exists(self):
        def side_effect(cmd, **kwargs):
            if "fetch" in cmd:
                return _mock_run(0)
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout="worktree /tmp/wt/issue/issue-001-slug\n")
            return _mock_run(0, stdout="  origin/issue/issue-001-slug\n  origin/main\n")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_push("ISSUE-001") is True

    def test_fail_when_no_remote_branch(self):
        def side_effect(cmd, **kwargs):
            if "fetch" in cmd:
                return _mock_run(0)
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout="worktree /tmp/wt/issue/issue-001-slug\n")
            return _mock_run(0, stdout="  origin/main\n")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_push("ISSUE-001") is False

    def test_no_false_positive_on_similar_branch(self):
        """ISSUE-001 must NOT match origin/issue/issue-0010-feature."""
        def side_effect(cmd, **kwargs):
            if "fetch" in cmd:
                return _mock_run(0)
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout="")
            return _mock_run(0, stdout="  origin/issue/issue-0010-feature\n")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_push("ISSUE-001") is False


class TestVerifyImplementPr:
    def test_pass_when_pr_has_closes_ref(self, repo_root):
        _setup_issues(
            repo_root,
            "### ISSUE-001: Test\n"
            "- PR: https://github.com/org/repo/pull/42\n",
        )
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout="Closes #1\nSome description")):
            assert vc.verify_implement_pr("ISSUE-001") is True

    def test_pass_when_pr_has_fixes_ref(self, repo_root):
        """GitHub also accepts 'Fixes #N' as a closing keyword."""
        _setup_issues(
            repo_root,
            "### ISSUE-001: Test\n"
            "- PR: https://github.com/org/repo/pull/42\n",
        )
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout="Fixes #1\nSome description")):
            assert vc.verify_implement_pr("ISSUE-001") is True

    def test_pass_when_pr_has_resolves_ref(self, repo_root):
        """GitHub also accepts 'Resolves #N' as a closing keyword."""
        _setup_issues(
            repo_root,
            "### ISSUE-001: Test\n"
            "- PR: https://github.com/org/repo/pull/42\n",
        )
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout="Resolves #1\nSome description")):
            assert vc.verify_implement_pr("ISSUE-001") is True

    def test_fail_when_no_closing_keyword(self, repo_root):
        _setup_issues(
            repo_root,
            "### ISSUE-001: Test\n"
            "- PR: https://github.com/org/repo/pull/42\n",
        )
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout="Just a PR body")):
            assert vc.verify_implement_pr("ISSUE-001") is False


class TestVerifyImplementRegistry:
    def test_fail_when_done_while_the_pr_is_open(self, repo_root, capsys):
        # ISSUE-105: `done` means merged and is written by /ship.
        _setup_issues(
            repo_root,
            "### ISSUE-001: Test\n"
            "- Status: done\n"
            "- PR: https://github.com/org/repo/pull/42\n",
        )
        assert vc.verify_implement_registry("ISSUE-001") is False
        assert "/ship sets 'done' after the merge" in capsys.readouterr().out

    def test_pass_when_doing_with_pr(self, repo_root):
        # /implement opens a PR but does not merge, so `doing` is the normal
        # terminal state for the implement phase.
        _setup_issues(
            repo_root,
            "### ISSUE-001: Test\n"
            "- Status: doing\n"
            "- PR: https://github.com/org/repo/pull/42\n",
        )
        assert vc.verify_implement_registry("ISSUE-001") is True

    def test_fail_when_status_invalid(self, repo_root):
        _setup_issues(
            repo_root,
            "### ISSUE-001: Test\n"
            "- Status: backlog\n"
            "- PR: https://github.com/org/repo/pull/42\n",
        )
        assert vc.verify_implement_registry("ISSUE-001") is False

    def test_fail_when_no_pr(self, repo_root):
        _setup_issues(
            repo_root,
            "### ISSUE-001: Test\n- Status: doing\n",
        )
        assert vc.verify_implement_registry("ISSUE-001") is False


class TestVerifyShipRegistry:
    """ISSUE-105: /ship writes `done` after the merge, and ticks the Board."""

    BOARD = "## Board\n- [{mark}] ISSUE-001: Test\n\n"

    @pytest.fixture(autouse=True)
    def _head(self):
        """The merged PR's head branch, as `gh pr view` reports it."""
        self.head = "issue/ISSUE-001-thing"

        def fake(cmd, *a, **k):
            if self.head is None:
                return _mock_run(1, stderr="gh: not logged in")
            return _mock_run(0, stdout=json.dumps({"headRefName": self.head}))

        with patch.object(vc, "_run_with_retry", side_effect=fake) as m:
            self.gh = m
            yield

    def test_a_spec_only_pr_requires_doing(self, repo_root, capsys):
        # PR #248 review round 2: the exception is decided here, from the head.
        self.head = "issue/ISSUE-001-spec"
        _setup_issues(repo_root, self.BOARD.format(mark=" ")
                      + "### ISSUE-001: Test\n- Status: doing\n- PR: 42\n")
        assert vc.verify_ship_registry("ISSUE-001") is True
        assert "spec-only PR" in capsys.readouterr().out
        assert self.gh.call_args[0][0][:4] == ["gh", "pr", "view", "42"]

    def test_a_spec_only_pr_refuses_done(self, repo_root, capsys):
        self.head = "issue/ISSUE-001-spec"
        _setup_issues(repo_root, self.BOARD.format(mark="x")
                      + "### ISSUE-001: Test\n- Status: done\n- PR: 42\n")
        assert vc.verify_ship_registry("ISSUE-001") is False
        assert "Status must stay 'doing'" in capsys.readouterr().out

    def test_the_exception_is_not_granted_to_another_head(self, repo_root):
        # A misapplied exception (`doing` after the implementation PR) fails.
        self.head = "issue/ISSUE-001-spec-followup"
        _setup_issues(repo_root, self.BOARD.format(mark=" ")
                      + "### ISSUE-001: Test\n- Status: doing\n- PR: 42\n")
        assert vc.verify_ship_registry("ISSUE-001") is False

    def test_an_unreadable_head_still_requires_done_and_says_so(self, repo_root, capsys):
        self.head = None
        _setup_issues(repo_root, self.BOARD.format(mark=" ")
                      + "### ISSUE-001: Test\n- Status: doing\n- PR: 42\n")
        assert vc.verify_ship_registry("ISSUE-001") is False
        assert "head branch could not be read" in capsys.readouterr().out

    def test_an_unclosed_fence_is_a_fail_line_not_a_traceback(self, repo_root, capsys):
        _setup_issues(repo_root, self.BOARD.format(mark="x")
                      + "### ISSUE-001: Test\n- Status: done\n- PR: 42\n\n```\nopen\n")
        assert vc.verify_ship_registry("ISSUE-001") is False
        assert "cannot read the Board" in capsys.readouterr().out

    def test_pass_when_done_with_pr_and_board_ticked(self, repo_root):
        _setup_issues(repo_root, self.BOARD.format(mark="x")
                      + "### ISSUE-001: Test\n- Status: done\n- PR: 42\n")
        assert vc.verify_ship_registry("ISSUE-001") is True

    def test_pass_when_done_with_pr_and_no_board_line(self, repo_root):
        _setup_issues(repo_root, "### ISSUE-001: Test\n- Status: done\n- PR: 42\n")
        assert vc.verify_ship_registry("ISSUE-001") is True

    def test_fail_when_still_doing(self, repo_root):
        _setup_issues(repo_root, self.BOARD.format(mark="x")
                      + "### ISSUE-001: Test\n- Status: doing\n- PR: 42\n")
        assert vc.verify_ship_registry("ISSUE-001") is False

    def test_fail_when_board_unticked(self, repo_root, capsys):
        _setup_issues(repo_root, self.BOARD.format(mark=" ")
                      + "### ISSUE-001: Test\n- Status: done\n- PR: 42\n")
        assert vc.verify_ship_registry("ISSUE-001") is False
        assert "Board line is not ticked" in capsys.readouterr().out

    def test_fail_when_no_pr(self, repo_root):
        _setup_issues(repo_root, "### ISSUE-001: Test\n- Status: done\n")
        assert vc.verify_ship_registry("ISSUE-001") is False

    def test_a_ticked_line_in_a_fenced_block_does_not_count(self, repo_root):
        _setup_issues(repo_root, self.BOARD.format(mark=" ")
                      + "### ISSUE-001: Test\n- Status: done\n- PR: 42\n\n"
                      "```\n- [x] ISSUE-001: Test\n```\n")
        assert vc.verify_ship_registry("ISSUE-001") is False

    def test_every_board_line_of_the_issue_must_be_ticked(self, repo_root):
        _setup_issues(repo_root, "## Board\n- [x] ISSUE-001: Test\n- [ ] ISSUE-001: Test\n\n"
                      "### ISSUE-001: Test\n- Status: done\n- PR: 42\n")
        assert vc.verify_ship_registry("ISSUE-001") is False


class TestStatusDoneContract:
    """ISSUE-105 AC-1: no document instructs a `Status` write another forbids.
    Occurrence counts over the exact strings this change removed."""

    ROOT = Path(__file__).resolve().parents[1]
    REMOVED = {
        "skills/implement/SKILL.md.tmpl": "set Status=done",
        "skills/implement/SKILL.md": "set Status=done",
        "skills/diagnose/SKILL.md.tmpl": "Status: done (PR already created)",
        "skills/diagnose/SKILL.md": "Status: done (PR already created)",
        "skills/refactor/SKILL.md.tmpl": "Status: done (PR already created)",
        "skills/refactor/SKILL.md": "Status: done (PR already created)",
        "skills/testgen/SKILL.md.tmpl": "Status: done (PR already created)",
        "skills/testgen/SKILL.md": "Status: done (PR already created)",
        "skills/ship/SKILL.md.tmpl": "most recent done issue PR",
        "skills/ship/SKILL.md": "most recent done issue PR",
        "skills/implement/SKILL.md.tmpl#keep": "keep Status=doing",
    }

    def test_the_removed_instructions_are_gone(self):
        for rel, s in self.REMOVED.items():
            path = self.ROOT / rel.split("#")[0]
            assert path.read_text(encoding="utf-8").count(s) == 0, rel

    def test_implement_keeps_doing_and_ship_writes_done(self):
        for suffix in (".tmpl", ""):
            impl = (self.ROOT / f"skills/implement/SKILL.md{suffix}").read_text(encoding="utf-8")
            ship = (self.ROOT / f"skills/ship/SKILL.md{suffix}").read_text(encoding="utf-8")
            assert "set Status=doing" in impl
            assert "6.5) **Registry finalization** (ISSUE-105)" in ship
            assert "--skill ship --phase registry" in ship
            # Ordered: the step AND its checkpoint after the smoke checkpoint,
            # so `done` follows a green main.
            smoke = ship.index("--phase smoke")
            assert smoke < ship.index("6.5) **Registry finalization**")
            assert smoke < ship.index("--phase registry")
            # The spec-only exception is the checkpoint's, never a skip.
            assert "Run the checkpoint either way" in ship
            assert "skip this step and its" not in ship
            # Smoke failure and revert leave the registry truthful.
            assert "  4. Leave the issue at `doing` (step 6.5 has not run)." in ship
            assert "  5. Set the issue's `Status: backlog` and untick its Board line" in ship
            # Step 1 finds the PR by the issue's PR field, not by Status.
            assert "most recent done issue PR" not in ship
            assert "from the `PR:` field of `$ARGUMENTS`'s block" in ship

    def test_the_records_write_doing_and_carry_their_branch(self):
        for s in ("diagnose", "refactor", "testgen"):
            for suffix in (".tmpl", ""):
                text = (self.ROOT / f"skills/{s}/SKILL.md{suffix}").read_text(encoding="utf-8")
                assert "   - Status: doing (the PR is open" in text, (s, suffix)
                assert "   - Branch: `<branch>`" in text, (s, suffix)

    def test_developer_writes_doing(self):
        dev = (self.ROOT / "agents/developer.md").read_text(encoding="utf-8")
        assert "Set Branch/GH-Issue/PR and `Status: doing`" in dev

    def test_team_lead_forbids_done_before_merge_and_points_at_ship(self):
        lead = (self.ROOT / "agents/team-lead.md").read_text(encoding="utf-8")
        assert "Mark an issue as \"done\" unless it has been shipped (PR merged)" in lead
        assert "The ship skill's registry step (6.5) has set `Status: done`" in lead


class TestDetectTestRunners:
    def test_js_repo_with_fixtures_dir_is_not_python(self, tmp_path):
        # A JS/TS repo with a tests/ fixtures dir must NOT be forced through
        # pytest just because tests/ exists (the original false-positive).
        (tmp_path / "package.json").write_text('{"scripts": {"test": "vitest run"}}')
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "fixtures.json").write_text("{}")

        has_python, has_js = vc._detect_test_runners(tmp_path)
        assert (has_python, has_js) == (False, True)

    def test_python_repo_via_pyproject(self, tmp_path):
        (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\n")
        has_python, has_js = vc._detect_test_runners(tmp_path)
        assert (has_python, has_js) == (True, False)

    def test_package_json_without_test_script_is_not_js(self, tmp_path):
        (tmp_path / "package.json").write_text('{"scripts": {"build": "tsc"}}')
        has_python, has_js = vc._detect_test_runners(tmp_path)
        assert has_js is False

    def test_loose_python_fallback_only_without_js(self, tmp_path):
        (tmp_path / "script.py").write_text("print('hi')\n")
        has_python, has_js = vc._detect_test_runners(tmp_path)
        assert (has_python, has_js) == (True, False)


# ── Review verifiers ─────────────────────────────────────────────────


class TestVerifyReviewReview:
    def test_pass_with_markdown_header_sections(self, tmp_path):
        wt_stdout = f"worktree {tmp_path}/wt/issue/issue-001-slug\n"
        notes_dir = tmp_path / "wt" / "issue" / "issue-001-slug" / "docs"
        notes_dir.mkdir(parents=True)
        (notes_dir / "review_notes.md").write_text(
            "# Code Review\nFindings here.\n\n# Security Findings\nNone.\n\n"
            "# Over-Engineering\nLean already. Ship.\n"
        )

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is True

    def test_pass_with_h2_headers(self, tmp_path):
        wt_stdout = f"worktree {tmp_path}/wt/issue/issue-001-slug\n"
        notes_dir = tmp_path / "wt" / "issue" / "issue-001-slug" / "docs"
        notes_dir.mkdir(parents=True)
        (notes_dir / "review_notes.md").write_text(
            "## Code Review\nFindings.\n\n## Security Findings\nNone.\n\n"
            "## Over-Engineering\nLean already. Ship.\n"
        )

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is True

    def test_pass_with_per_issue_path(self, tmp_path):
        # Per-issue file (docs/review_notes/<ISSUE>.md) avoids parallel-merge
        # conflicts on a single shared docs/review_notes.md.
        wt_stdout = f"worktree {tmp_path}/wt/issue/issue-001-slug\n"
        notes_dir = tmp_path / "wt" / "issue" / "issue-001-slug" / "docs" / "review_notes"
        notes_dir.mkdir(parents=True)
        (notes_dir / "ISSUE-001.md").write_text(
            "# Code Review\nFindings.\n\n# Security Findings\nNone.\n\n"
            "# Over-Engineering\nLean already. Ship.\n"
        )

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is True

    def test_fail_missing_over_engineering_section(self, tmp_path):
        """Code Review + Security present but Over-Engineering missing must fail."""
        wt_stdout = f"worktree {tmp_path}/wt/issue/issue-001-slug\n"
        notes_dir = tmp_path / "wt" / "issue" / "issue-001-slug" / "docs"
        notes_dir.mkdir(parents=True)
        (notes_dir / "review_notes.md").write_text(
            "# Code Review\nFindings.\n\n# Security Findings\nNone.\n"
        )

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is False

    def test_fail_missing_sections(self, tmp_path):
        wt_stdout = f"worktree {tmp_path}/wt/issue/issue-001-slug\n"
        notes_dir = tmp_path / "wt" / "issue" / "issue-001-slug" / "docs"
        notes_dir.mkdir(parents=True)
        (notes_dir / "review_notes.md").write_text("# Some other section\n")

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is False

    def test_fail_when_text_not_header(self, tmp_path):
        """Plain text 'Code Review' without markdown header prefix should fail."""
        wt_stdout = f"worktree {tmp_path}/wt/issue/issue-001-slug\n"
        notes_dir = tmp_path / "wt" / "issue" / "issue-001-slug" / "docs"
        notes_dir.mkdir(parents=True)
        (notes_dir / "review_notes.md").write_text(
            "No Code Review was needed.\nNo Security Findings found.\n"
        )

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is False


class TestVerifyReviewRequiresTheSubjectBinding:
    """ISSUE-096: the ``## Review Subject`` block is required whenever this run
    recorded a ``review_delegated_to_*`` receipt.

    Without it the binding chain is prose-gated at the point of use: a review
    that never invoked ``delegate`` passed this checkpoint byte-identically to
    one that did — the same omission ISSUE-096 documents five times. Pinned in
    BOTH directions (review lesson 16).
    """

    SECTIONS = (
        "# Code Review\nFindings.\n\n# Security Findings\nNone.\n\n"
        "# Over-Engineering\nLean already. Ship.\n"
    )
    BLOCK = f"\n## Review Subject\n\n- diff_bytes: 810\n- head_oid: {'a' * 40}\n"

    @staticmethod
    def _wt(tmp_path: Path, body: str) -> str:
        """Notes in a worktree; returns the ``git worktree list`` stdout."""
        wt = tmp_path / "wt" / "issue" / "issue-001-slug"
        (wt / "docs" / "review_notes").mkdir(parents=True)
        (wt / "docs" / "review_notes" / "ISSUE-001.md").write_text(body)
        return f"worktree {wt}\n"

    @staticmethod
    def _runs(tmp_path: Path) -> Path:
        runs = tmp_path / "wt" / "issue" / "issue-001-slug" / ".claude" / "runs"
        runs.mkdir(parents=True)
        return runs

    @classmethod
    def _receipt(cls, tmp_path: Path, issue_id: str = "ISSUE-001") -> None:
        (cls._runs(tmp_path) / "review-ISSUE-001.jsonl").write_text(
            json.dumps(
                {
                    "event_type": "review_delegated_to_code_review",
                    "skill_or_script": "review_context",
                    "issue_id": issue_id,
                    # ISSUE-107: all three of `review_context.SUBJECT_FIELDS`,
                    # so this receipt is one `record-subject` COULD satisfy.
                    # It used to carry `diff_bytes` alone, which the issue's own
                    # text named as the defect in these tests: "both of the new
                    # tests plant `payload: {diff_bytes: 810}` and pin only the
                    # trigger, so the gap is untested in exactly the arm that
                    # matters". An unsatisfiable receipt makes the gate proceed
                    # (correctly, since demanding `record-subject` would wedge
                    # the phase), so these tests were asserting the wedge.
                    "payload": {
                        "head_oid": "a" * 40,
                        "diff_sha256": "b" * 64,
                        "diff_bytes": 810,
                    },
                }
            )
            + "\n"
        )

    def test_fail_when_a_receipt_exists_but_the_block_does_not(self, tmp_path):
        wt_stdout = self._wt(tmp_path, self.SECTIONS)
        self._receipt(tmp_path)
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is False

    def test_pass_when_the_receipt_cannot_satisfy_record_subject(self, tmp_path, capsys):
        """ISSUE-107's wedge, pinned at this gate's own seam.

        The legacy pre-ISSUE-096 emit path writes a delegation receipt with none
        of the subject fields. Demanding `record-subject` for it wedged the
        phase — `record-subject` refuses such a receipt at exit 2 and review
        step 5 forbids hand-editing the notes. The gate proceeds, and DISCLOSES.
        """
        (self._runs(tmp_path) / "review-ISSUE-001.jsonl").write_text(
            json.dumps({
                "event_type": "review_delegated_to_code_review",
                "skill_or_script": "review_context",
                "issue_id": "ISSUE-001",
                "payload": {"pr_number": "7"},
            }) + "\n"
        )
        wt_stdout = self._wt(tmp_path, self.SECTIONS)
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is True
        assert "unverified rather than verified-clean" in capsys.readouterr().out

    def test_pass_when_a_receipt_exists_and_so_does_the_block(self, tmp_path):
        wt_stdout = self._wt(tmp_path, self.SECTIONS + self.BLOCK)
        self._receipt(tmp_path)
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is True

    @pytest.mark.parametrize(
        "arrange,why",
        [
            (lambda cls, tp: cls._runs(tp),
             "runs dir exists but no run file: a fully degraded review cannot "
             "produce the block, so it is not demanded"),
            (lambda cls, tp: None,
             "no runs dir at all — the DISCLOSED blind spot, pinned so it is "
             "not read as an accident"),
            (lambda cls, tp: cls._receipt(tp, issue_id="ISSUE-777"),
             "a receipt for another issue is not this issue's delegation"),
        ],
        ids=["no-run-file", "no-runs-dir", "other-issue"],
    )
    def test_pass_without_the_block_when_no_receipt_triggers_it(
        self, tmp_path, arrange, why
    ):
        wt_stdout = self._wt(tmp_path, self.SECTIONS)
        arrange(type(self), tmp_path)
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is True, why

    def test_fail_loudly_when_the_receipt_cannot_be_read(self, tmp_path, capsys):
        """Unreadable is never a silent pass: a planted FIFO or a symlink at
        the run file would otherwise disarm the trigger (review lesson 5)."""
        wt_stdout = self._wt(tmp_path, self.SECTIONS)
        os.mkfifo(self._runs(tmp_path) / "review-ISSUE-001.jsonl")
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is False
        assert "verification-unreadable" in capsys.readouterr().out

    def test_fail_loudly_when_review_context_cannot_be_imported(
        self, tmp_path, monkeypatch, capsys
    ):
        """A gate that cannot load its own matcher has checked nothing."""
        wt_stdout = self._wt(tmp_path, self.SECTIONS)
        self._receipt(tmp_path)
        monkeypatch.setitem(sys.modules, "review_context", None)
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is False
        assert "review_context" in capsys.readouterr().out

    def test_fail_when_the_notes_carry_two_blocks(self, tmp_path):
        """Two records cannot both be THE record."""
        wt_stdout = self._wt(tmp_path, self.SECTIONS + self.BLOCK + self.BLOCK)
        self._receipt(tmp_path)
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_review("ISSUE-001") is False


# ── _is_ui_issue ─────────────────────────────────────────────────────


class TestIsUiIssue:
    def test_detects_ui_track(self, repo_root):
        _setup_issues(
            repo_root,
            "### ISSUE-001: Add login\n"
            "- Track: UI\n"
            "- Status: doing\n",
        )
        assert vc._is_ui_issue("ISSUE-001") is True

    def test_detects_component_in_title(self, repo_root):
        _setup_issues(
            repo_root,
            "### ISSUE-001: Build dashboard component\n"
            "- Status: doing\n",
        )
        assert vc._is_ui_issue("ISSUE-001") is True

    def test_detects_screen_keyword(self, repo_root):
        _setup_issues(
            repo_root,
            "### ISSUE-001: Design settings screen\n"
            "- Status: doing\n",
        )
        assert vc._is_ui_issue("ISSUE-001") is True

    def test_returns_false_for_backend_issue(self, repo_root):
        _setup_issues(
            repo_root,
            "### ISSUE-001: Add rate limiting to API\n"
            "- Track: Backend\n"
            "- Status: doing\n",
        )
        assert vc._is_ui_issue("ISSUE-001") is False

    def test_returns_false_when_issue_missing(self, repo_root):
        _setup_issues(repo_root, "### ISSUE-002: Other\n- Status: doing\n")
        assert vc._is_ui_issue("ISSUE-001") is False


# ── Review UI-review verifier ─────────────────────────────────────────


class TestVerifyReviewUiReview:
    def test_pass_with_required_sections(self, tmp_path, repo_root):
        # Setup as UI issue
        _setup_issues(repo_root, "### ISSUE-001: Build dashboard component\n- Status: doing\n")

        wt_stdout = f"worktree {tmp_path}/wt/issue/issue-001-slug\n"
        notes_dir = tmp_path / "wt" / "issue" / "issue-001-slug" / "docs"
        notes_dir.mkdir(parents=True)
        (notes_dir / "ui_review_notes.md").write_text(
            "# UI Review Notes\n\n"
            "## State Coverage\nAll screens covered.\n\n"
            "## Copy Compliance\nAll copy matches guide.\n\n"
            "## Design Token Compliance\nNo issues.\n"
        )

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_ui_review("ISSUE-001") is True

    def test_fail_when_file_missing(self, tmp_path, repo_root):
        _setup_issues(repo_root, "### ISSUE-001: Build UI screen\n- Status: doing\n")

        wt_stdout = f"worktree {tmp_path}/wt/issue/issue-001-slug\n"
        wt_dir = tmp_path / "wt" / "issue" / "issue-001-slug" / "docs"
        wt_dir.mkdir(parents=True)

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_ui_review("ISSUE-001") is False

    def test_fail_when_sections_missing(self, tmp_path, repo_root):
        _setup_issues(repo_root, "### ISSUE-001: Build UI screen\n- Status: doing\n")

        wt_stdout = f"worktree {tmp_path}/wt/issue/issue-001-slug\n"
        notes_dir = tmp_path / "wt" / "issue" / "issue-001-slug" / "docs"
        notes_dir.mkdir(parents=True)
        (notes_dir / "ui_review_notes.md").write_text(
            "# UI Review Notes\n\n## Some Other Section\nContent.\n"
        )

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_ui_review("ISSUE-001") is False

    def test_fail_when_no_worktree(self, repo_root):
        _setup_issues(repo_root, "### ISSUE-001: Build UI screen\n- Status: doing\n")

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout="worktree /main\n")):
            assert vc.verify_review_ui_review("ISSUE-001") is False

    def test_auto_skip_for_non_ui_issue(self, repo_root):
        """Non-UI issues should auto-pass the ui-review checkpoint."""
        _setup_issues(
            repo_root,
            "### ISSUE-001: Add rate limiting to API\n"
            "- Track: Backend\n"
            "- Status: doing\n",
        )
        assert vc.verify_review_ui_review("ISSUE-001") is True


# ── Ship verifiers ───────────────────────────────────────────────────


# A faithful pytest short-summary line for the test file the RED-gate fixtures
# below write. The RED gate attributes a non-zero exit to the branch's own test
# files by parsing that section (`-rfE`), so a fixture whose stdout is the bare
# token "FAILED" models an exit code with nobody to blame — which ISSUE-103's F1
# contract refuses as inconclusive. Measured form, pytest 8.3.4 and 9.0.3.
_RED_FAILED_SUMMARY = "FAILED tests/test_feature.py::test_new_feature - assert False"


class TestVerifyImplementRed:
    """Tests for TDD Red phase verifier — tests should exist but FAIL."""

    @pytest.fixture(autouse=True)
    def _patch_default_branch(self, monkeypatch):
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")

    def test_pass_when_tests_fail(self, tmp_path):
        """Tests exist with assertions and pytest fails — RED phase PASS."""
        wt_path = tmp_path / "wt" / "issue" / "issue-001-slug"
        wt_path.mkdir(parents=True)
        (wt_path / "pyproject.toml").write_text("[tool.pytest]\n")
        tests_dir = wt_path / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_feature.py").write_text(
            "def test_new_feature():\n    assert False  # not implemented yet\n"
        )

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=f"worktree {wt_path}\n")
            if cmd[:2] == ["git", "diff"] and "main" in cmd:
                return _mock_run(0, stdout="tests/test_feature.py\n")
            if "pytest" in cmd:
                # Tests fail = good for RED
                return _mock_run(1, stdout=_RED_FAILED_SUMMARY)
            return _mock_run(0, stdout="")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_red("ISSUE-001") is True

    def test_fail_when_tests_pass(self, tmp_path):
        """Tests exist and pass — RED phase FAIL (tests should fail before implementation)."""
        wt_path = tmp_path / "wt" / "issue" / "issue-001-slug"
        wt_path.mkdir(parents=True)
        (wt_path / "pyproject.toml").write_text("[tool.pytest]\n")
        tests_dir = wt_path / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_feature.py").write_text(
            "def test_trivial():\n    assert True  # passes without implementation\n"
        )

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=f"worktree {wt_path}\n")
            if cmd[:2] == ["git", "diff"] and "main" in cmd:
                return _mock_run(0, stdout="tests/test_feature.py\n")
            if "pytest" in cmd:
                return _mock_run(0)  # Tests pass = bad for RED
            return _mock_run(0, stdout="")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_red("ISSUE-001") is False

    def test_fail_when_no_test_files(self, tmp_path):
        """No test files found — RED phase FAIL."""
        wt_path = tmp_path / "wt" / "issue" / "issue-001-slug"
        wt_path.mkdir(parents=True)

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=f"worktree {wt_path}\n")
            return _mock_run(0, stdout="")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_red("ISSUE-001") is False

    def test_fail_when_tests_are_hollow(self, tmp_path):
        """Test files exist but have no assertions — RED phase FAIL."""
        wt_path = tmp_path / "wt" / "issue" / "issue-001-slug"
        wt_path.mkdir(parents=True)
        tests_dir = wt_path / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_empty.py").write_text("def test_nothing():\n    pass\n")

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=f"worktree {wt_path}\n")
            if cmd[:2] == ["git", "diff"] and "main" in cmd:
                return _mock_run(0, stdout="tests/test_empty.py\n")
            return _mock_run(0, stdout="")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_red("ISSUE-001") is False


class TestVerifyReviewTestQuality:
    """Tests for verify_review_test_quality — hollow test detection during review."""

    def test_pass_with_real_tests(self, tmp_path):
        wt_path = tmp_path / "wt" / "issue" / "issue-001-slug"
        wt_path.mkdir(parents=True)
        tests_dir = wt_path / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_good.py").write_text(
            "def test_addition():\n    assert 1 + 1 == 2\n"
        )

        wt_stdout = f"worktree {wt_path}\n"
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_test_quality("ISSUE-001") is True

    def test_fail_with_hollow_tests(self, tmp_path):
        wt_path = tmp_path / "wt" / "issue" / "issue-001-slug"
        wt_path.mkdir(parents=True)
        tests_dir = wt_path / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_hollow.py").write_text("def test_nothing():\n    pass\n")

        wt_stdout = f"worktree {wt_path}\n"
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_test_quality("ISSUE-001") is False

    def test_pass_when_no_test_files(self, tmp_path):
        """No test files at all — should still pass (some repos may not have tests)."""
        wt_path = tmp_path / "wt" / "issue" / "issue-001-slug"
        wt_path.mkdir(parents=True)

        wt_stdout = f"worktree {wt_path}\n"
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=wt_stdout)):
            assert vc.verify_review_test_quality("ISSUE-001") is True


class TestVerifyShipSmoke:
    """Tests for verify_ship_smoke — post-merge regression test on main."""

    def test_pass_when_tests_pass_on_main(self, tmp_path, monkeypatch):
        monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")
        (tmp_path / "pyproject.toml").write_text("[tool.pytest]\n")

        def side_effect(cmd, **kwargs):
            if cmd == ["git", "branch", "--show-current"]:
                return _mock_run(0, stdout="main\n")
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_ship_smoke("ISSUE-001") is True

    def test_fail_when_not_on_main(self, monkeypatch):
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout="feature-branch\n")):
            assert vc.verify_ship_smoke("ISSUE-001") is False

    def test_fail_when_tests_fail(self, tmp_path, monkeypatch):
        monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")
        (tmp_path / "pyproject.toml").write_text("[tool.pytest]\n")

        def side_effect(cmd, **kwargs):
            if cmd == ["git", "branch", "--show-current"]:
                return _mock_run(0, stdout="main\n")
            if "pytest" in cmd:
                return _mock_run(1, stdout="FAILED")
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_ship_smoke("ISSUE-001") is False

    def test_a_failing_smoke_does_not_print_the_PASS_line(self, tmp_path, monkeypatch, capsys):
        """PR #169 review H1, and the reason an exit code is not enough.

        An earlier revision dedented the PASS line out of its `if ok:` block,
        so a FAILING post-merge smoke printed
        `PASS: post-merge smoke test passed on main` as its LAST line while
        still returning False. The mechanical gate held — exit 1 — but that
        literal is quoted as smoke evidence in six shipped
        `docs/sprint_state.archive-*.md` rows, and `verify_checkpoint.py`
        already names a forged `PASS:` line as a threat it defends against.

        The sibling test above asserts only `is False` and never looked at the
        output, which is why mutation found this and the suite did not: the
        mutant that reproduces the bug survived a 15-test control.
        """
        monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")
        (tmp_path / "pyproject.toml").write_text("[tool.pytest]\n")

        def side_effect(cmd, **kwargs):
            if cmd == ["git", "branch", "--show-current"]:
                return _mock_run(0, stdout="main\n")
            if "pytest" in cmd:
                return _mock_run(1, stdout="FAILED")
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_ship_smoke("ISSUE-001") is False

        out = capsys.readouterr().out
        assert "FAIL: post-merge smoke test failed on main" in out, out
        assert "PASS: post-merge smoke test passed on main" not in out, (
            "a failing smoke printed the PASS line — the literal six shipped "
            "sprint rows quote as evidence"
        )


    @pytest.mark.parametrize("failing", [None, "pytest", "npm"])
    def test_every_smoke_message_names_the_resolved_default_branch(
            self, tmp_path, monkeypatch, capsys, failing):
        """ISSUE-159 item 3. On a `master` repository the smoke phase passed
        and printed "passed on main". Every message that names a branch must
        name the one `_default_branch()` resolved."""
        monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
        monkeypatch.setattr(vc, "_default_branch", lambda: "master")
        monkeypatch.setattr(vc, "_run_verify_gates", lambda *a, **k: True)
        (tmp_path / "pyproject.toml").write_text("[tool.pytest]\n")
        (tmp_path / "package.json").write_text('{"scripts": {"test": "jest"}}')

        def side_effect(cmd, **kwargs):
            if cmd == ["git", "branch", "--show-current"]:
                return _mock_run(0, stdout="master\n")
            if failing == "pytest" and "pytest" in cmd:
                return _mock_run(1, stdout="FAILED")
            if failing == "npm" and cmd[:2] == ["npm", "test"]:
                return _mock_run(1, stdout="FAILED")
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_ship_smoke("ISSUE-001") is (failing is None)

        out = capsys.readouterr().out
        expected = {
            None: "PASS: post-merge smoke test passed on master",
            "pytest": "FAIL: post-merge smoke test failed on master",
            "npm": "FAIL: npm test failed on master",
        }[failing]
        assert expected in out, out
        assert "on main" not in out, out


class TestVerifyShipChecks:
    def test_pass_when_checks_green(self, repo_root):
        _setup_issues(repo_root, "### ISSUE-001: Test\n- PR: #42\n")

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout="build\tpass\t1m\ntest\tpass\t2m\n")):
            assert vc.verify_ship_checks("ISSUE-001") is True

    def test_skip_when_no_checks_configured(self, repo_root):
        """Empty stdout from gh pr checks means no CI is registered.

        This is legitimate for deploy-only repos (workflows all on
        workflow_dispatch), so it is a non-blocking SKIP/PASS — not a failure.
        """
        _setup_issues(repo_root, "### ISSUE-001: Test\n- PR: #42\n")

        with patch.object(vc, "_run", return_value=_mock_run(0, stdout="")):
            assert vc.verify_ship_checks("ISSUE-001") is True

    def test_fail_when_checks_fail(self, repo_root):
        # Failing checks DO emit rows to stdout (with a non-zero exit), so they
        # must still FAIL — distinct from the "no checks at all" SKIP case.
        _setup_issues(repo_root, "### ISSUE-001: Test\n- PR: #42\n")

        with patch.object(vc, "_run", return_value=_mock_run(1, stdout="build\tfail\n")), \
                patch.object(vc.time, "sleep", lambda *_a, **_k: None):
            assert vc.verify_ship_checks("ISSUE-001") is False


class TestVerifyShipMerge:
    """The gate is driven through its own subprocess seam (`vc._run`)."""

    BRANCH = "issue/ISSUE-001-feature"

    @staticmethod
    def _answer(state="MERGED", head="issue/ISSUE-001-feature"):
        answer = {"state": state}
        if head is not None:
            answer["headRefName"] = head
        return _mock_run(0, stdout=json.dumps(answer))

    def _board(self, repo_root, branch_line="- Branch: issue/ISSUE-001-feature\n",
               pr="https://github.com/org/repo/pull/42"):
        _setup_issues(repo_root, f"### ISSUE-001: Test\n{branch_line}- PR: {pr}\n")

    def test_pass_when_merged(self, repo_root, capsys):
        self._board(repo_root)
        with patch.object(vc, "_run", return_value=self._answer()) as run:
            assert vc.verify_ship_merge("ISSUE-001") is True
        assert run.call_args[0][0] == ["gh", "pr", "view", "42", "--json",
                                       "state,headRefName"]
        assert capsys.readouterr().out == (
            "PASS: PR #42 is merged (from issue/ISSUE-001-feature)\n")

    def test_fail_when_open(self, repo_root):
        self._board(repo_root)
        with patch.object(vc, "_run", return_value=self._answer(state="OPEN")):
            assert vc.verify_ship_merge("ISSUE-001") is False

    def test_a_merged_pr_of_another_branch_is_not_this_issues(self, repo_root, capsys):
        """ISSUE-077: `PR: 93` is a merged PR of the repository and satisfied
        this gate for any issue that carried the number."""
        self._board(repo_root, pr="93")
        with patch.object(vc, "_run",
                          return_value=self._answer(head="chore/release-0.6.0")):
            assert vc.verify_ship_merge("ISSUE-001") is False
        out = capsys.readouterr().out
        assert "'chore/release-0.6.0'" in out and "'issue/ISSUE-001-feature'" in out
        assert "PASS" not in out

    @pytest.mark.parametrize("head", [None, "", 5, ["x"],
                                      "issue/ISSUE-0010-feature",
                                      "issue/ISSUE-002-feature",
                                      "ISSUE/ISSUE-001-FEATURE"])
    def test_a_branch_that_is_neither_the_boards_nor_the_issues_fails(
            self, head, repo_root, capsys):
        self._board(repo_root)
        with patch.object(vc, "_run", return_value=self._answer(head=head)):
            assert vc.verify_ship_merge("ISSUE-001") is False
        out = capsys.readouterr().out
        assert "PASS" not in out
        # It states what disagrees. Which field is wrong it cannot know,
        # and it does not say which one to edit.
        assert out.splitlines()[-1] == (
            "  The issue's `PR:` and `Branch:` fields in issues.md disagree.")

    @pytest.mark.parametrize("branch_line", [
        "", "- Branch:\n", "- Branch: issue/ISSUE-001-spec\n",
        "- Branch: --repo attacker/evil\n"])
    @pytest.mark.parametrize("head", ["issue/ISSUE-001-tighten-x",
                                      "issue/ISSUE-001-002-specs",
                                      "issue/ISSUE-001-로그인-수정"])
    def test_a_branch_that_names_the_issue_passes_whatever_the_board_says(
            self, branch_line, head, repo_root, capsys):
        """PR #239 review: `Branch:` is filled in once. A spec-phase value
        that outlived its phase failed the ship of a merged PR."""
        self._board(repo_root, branch_line=branch_line)
        with patch.object(vc, "_run", return_value=self._answer(head=head)):
            assert vc.verify_ship_merge("ISSUE-001") is True
        assert capsys.readouterr().out == f"PASS: PR #42 is merged (from {head})\n"

    @pytest.mark.parametrize("branch", ["feature/foo+bar", "chore/릴리즈", "a@b#c=d"])
    def test_any_branch_name_the_board_records_is_compared_not_judged(
            self, branch, repo_root):
        self._board(repo_root, branch_line=f"- Branch: {branch}\n")
        with patch.object(vc, "_run", return_value=self._answer(head=branch)):
            assert vc.verify_ship_merge("ISSUE-001") is True
        with patch.object(vc, "_run", return_value=self._answer(head=branch + "x")):
            assert vc.verify_ship_merge("ISSUE-001") is False

    def test_a_row_with_no_branch_answers_as_before_and_says_so(self, repo_root, capsys):
        """Failing here would block the ship of a `fix/…` PR for a row
        nobody gave a branch. The gate passes, and does not claim a check
        it could not make."""
        for line in ("", "- Branch:\n", "- Branch:   \n"):
            self._board(repo_root, branch_line=line)
            with patch.object(vc, "_run",
                              return_value=self._answer(head="fix/anything")):
                assert vc.verify_ship_merge("ISSUE-001") is True
            out = capsys.readouterr().out
            assert out.startswith("PASS: PR #42 is merged\n"), out
            assert "does not name ISSUE-001" in out and "not checked" in out, out

    def test_a_row_with_no_branch_and_another_issues_pr_fails(self, repo_root, capsys):
        """PR #239 review: `fix/…` names nobody; `issue/ISSUE-002-…` names
        somebody else, and that is not a thing the gate could not check."""
        for line in ("", "- Branch:\n"):
            self._board(repo_root, branch_line=line)
            with patch.object(vc, "_run",
                              return_value=self._answer(head="issue/ISSUE-002-other")):
                assert vc.verify_ship_merge("ISSUE-001") is False
            out = capsys.readouterr().out
            assert "names another issue" in out and "PASS" not in out

    def test_an_echoed_branch_is_bounded(self, repo_root, capsys):
        long = "x" * 5000
        self._board(repo_root, branch_line=f"- Branch: {long}\n")
        with patch.object(vc, "_run", return_value=self._answer(head="y" * 5000)):
            assert vc.verify_ship_merge("ISSUE-001") is False
        assert len(capsys.readouterr().out) < 500

    @pytest.mark.parametrize("stdout", ["MERGED", "", "null", "[]", '"MERGED"'])
    def test_an_answer_that_is_not_an_object_fails(self, stdout, repo_root, capsys):
        self._board(repo_root)
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=stdout)):
            assert vc.verify_ship_merge("ISSUE-001") is False
        assert "did not return a JSON object" in capsys.readouterr().out

    def test_gh_failing_fails(self, repo_root):
        self._board(repo_root)
        with patch.object(vc, "_run", return_value=_mock_run(1)), \
                patch.object(vc.time, "sleep", lambda *_a, **_k: None):
            assert vc.verify_ship_merge("ISSUE-001") is False


class TestVerifyShipCleanup:
    def test_pass_when_no_worktree(self):
        stdout = "worktree /main\n"
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=stdout)):
            assert vc.verify_ship_cleanup("ISSUE-001") is True

    def test_fail_when_worktree_exists(self):
        stdout = "worktree /tmp/wt/issue/issue-001-slug\n"
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=stdout)):
            assert vc.verify_ship_cleanup("ISSUE-001") is False

    def test_no_false_positive_on_similar_id(self):
        """ISSUE-001 cleanup should pass even if ISSUE-0010 worktree exists."""
        stdout = "worktree /tmp/wt/issue/issue-0010-feature\n"
        with patch.object(vc, "_run", return_value=_mock_run(0, stdout=stdout)):
            assert vc.verify_ship_cleanup("ISSUE-001") is True


# ── CLI main() ────────────────────────────────────────────────────────


class TestMain:
    def test_returns_0_on_pass(self):
        with patch.dict(vc.VERIFIERS, {("implement", "issue"): lambda *a, **k: True}):
            assert vc.main(["--skill", "implement", "--phase", "issue", "--issue", "ISSUE-001"]) == 0

    def test_returns_1_on_fail(self):
        # implement/issue became advisory in ISSUE-031; use a blocking phase.
        with patch.dict(vc.VERIFIERS, {("implement", "red"): lambda *a, **k: False}):
            assert vc.main(["--skill", "implement", "--phase", "red", "--issue", "ISSUE-001"]) == 1

    def test_advisory_phase_returns_0_on_fail(self):
        with patch.dict(vc.VERIFIERS, {("implement", "issue"): lambda *a, **k: False}):
            assert vc.main(["--skill", "implement", "--phase", "issue", "--issue", "ISSUE-001"]) == 0

    def test_returns_2_on_unknown_phase(self):
        assert vc.main(["--skill", "implement", "--phase", "nonexistent", "--issue", "ISSUE-001"]) == 2

    def test_returns_2_on_missing_args(self):
        assert vc.main([]) == 2


# ── Timeout handling ──────────────────────────────────────────────────


class TestRunTimeout:
    def test_timeout_returns_124(self):
        """_run should return exit code 124 on timeout."""
        # Use a command that sleeps longer than the timeout
        result = vc._run(["sleep", "10"], timeout=1)
        assert result.returncode == 124
        assert "timed out" in result.stderr
        # ISSUE-117: SYNTHESISED, and tagged as such — 124 is also a code a
        # child may choose, and npm forwards it verbatim.
        assert vc._synthesised_reason(result) == "timeout"

    def test_a_child_that_chooses_124_is_not_tagged(self):
        """ISSUE-117 — the disarm direction for the tag above."""
        result = vc._run(["python3", "-c", "import sys; sys.exit(124)"], timeout=30)
        assert result.returncode == 124
        assert vc._synthesised_reason(result) is None

    def test_default_timeout_is_30(self):
        """_run should accept timeout parameter with default of 30."""
        import inspect
        sig = inspect.signature(vc._run)
        assert "timeout" in sig.parameters
        assert sig.parameters["timeout"].default == 30


# ── Retry helper ──────────────────────────────────────────────────────


class TestRunWithRetry:
    def test_retries_on_failure(self):
        """_run_with_retry should retry failed commands."""
        call_count = {"n": 0}
        original_run = vc._run

        def counting_run(cmd, **kwargs):
            call_count["n"] += 1
            if call_count["n"] < 2:
                return _mock_run(1, stderr="transient error")
            return _mock_run(0, stdout="success")

        with patch.object(vc, "_run", side_effect=counting_run):
            result = vc._run_with_retry(["some", "cmd"], max_retries=2, delay=0)
            assert result.returncode == 0
            assert call_count["n"] == 2

    def test_gives_up_after_max_retries(self):
        """_run_with_retry should stop retrying after max_retries."""
        with patch.object(vc, "_run", return_value=_mock_run(1, stderr="persistent error")):
            result = vc._run_with_retry(["some", "cmd"], max_retries=3, delay=0)
            assert result.returncode == 1

    def test_no_retry_on_success(self):
        """_run_with_retry should not retry on success."""
        call_count = {"n": 0}

        def counting_run(cmd, **kwargs):
            call_count["n"] += 1
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=counting_run):
            result = vc._run_with_retry(["some", "cmd"], max_retries=3, delay=0)
            assert result.returncode == 0
            assert call_count["n"] == 1


# ── verify_gates integration ──────────────────────────────────────────


# Import verify_gates for mocking
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_gates as vg


def _make_gate_result(gate: str, status: str, blocking: bool = True) -> vg.GateResult:
    """Create a GateResult for testing."""
    return vg.GateResult(gate=gate, status=status, blocking=blocking, output="test output", duration_s=0.1)


class TestRunVerifyGates:
    """Tests for _run_verify_gates() — gate integration helper.

    Project paths are pinned to the tmp_path fixture root (not a literal
    /tmp path): since ISSUE-067 the delegation consult's telemetry emitter
    auto-creates <project>/.claude/runs/, so a shared literal path would
    leak writes onto the host filesystem.
    """

    def test_returns_false_when_import_fails_and_blocking(self, monkeypatch, tmp_path):
        """If verify_gates can't be imported and blocking=True, FAIL."""
        import builtins
        original_import = builtins.__import__

        def fail_import(name, *args, **kwargs):
            if name == "verify_gates":
                raise ImportError("no verify_gates")
            return original_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", fail_import)
        assert vc._run_verify_gates(str(tmp_path), blocking=True) is False

    def test_returns_true_when_import_fails_and_non_blocking(self, monkeypatch, tmp_path):
        """If verify_gates can't be imported and blocking=False, pass."""
        import builtins
        original_import = builtins.__import__

        def fail_import(name, *args, **kwargs):
            if name == "verify_gates":
                raise ImportError("no verify_gates")
            return original_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", fail_import)
        assert vc._run_verify_gates(str(tmp_path), blocking=False) is True

    #: (status, blocking, must the output be printed?). A `pass`'s output is
    #: the tool's own stdout and carries nothing to act on; every other status
    #: carries a reason the operator cannot get anywhere else.
    OUTPUT_VISIBILITY = [
        ("fail", True, True),
        ("fail", False, True),
        ("skip", False, True),
        ("skip", True, True),
        ("warn", False, True),
        ("pass", False, False),
    ]

    @pytest.mark.parametrize("status,blocking,shown", OUTPUT_VISIBILITY)
    def test_the_gate_output_reaches_the_operator(self, tmp_path, capsys,
                                                  status, blocking, shown):
        """ISSUE-147's whole remediation lived in `GateResult.output`, and this
        loop printed it only on `fail`.

        Measured at this consumer: a project with `perf/smoke.k6.js` and
        `locustfile.py` and neither tool on PATH printed
        `GATE SKIP: load (0.0s)` while the GateResult carried 367 characters of
        install instructions — `brew install k6`, `uv tool install locust`. The
        comment forty lines above this loop already records the same mistake
        about `verify_gates.main()`: this is the consumer the kit actually has,
        so a message that only exists in the dataclass reaches nobody.
        """
        import verify_gates as vg_mod  # noqa: PLC0415

        needle = "BREADCRUMB-brew-install-k6"
        result = vg_mod.GateResult(
            gate="load", status=status, blocking=blocking,
            output=f"k6 is not installed. {needle}", duration_s=0.0)
        with patch.object(vc, "_run_verify_gates_delegated", create=True), \
             patch.object(vg_mod, "run_applicable_gates",
                          return_value=[result]):
            vc._run_verify_gates(str(tmp_path), blocking=False)
        printed = capsys.readouterr().out
        assert (needle in printed) is shown, (
            f"status={status!r} blocking={blocking!r}: the remediation was "
            f"{'not ' if shown else ''}printed:\n{printed}")

    def test_returns_true_when_no_gates(self, tmp_path):
        """Empty results → pass."""
        with patch.object(vg, "run_applicable_gates", return_value=[]):
            assert vc._run_verify_gates(str(tmp_path), blocking=True) is True

    def test_non_blocking_returns_true_on_gate_failure(self, tmp_path):
        """Non-blocking mode: gate failure is a warning, returns True."""
        results = [_make_gate_result("e2e-web", "fail", blocking=True)]
        with patch.object(vg, "run_applicable_gates", return_value=results):
            assert vc._run_verify_gates(str(tmp_path), blocking=False) is True

    def test_blocking_returns_false_on_gate_failure(self, tmp_path):
        """Blocking mode: gate failure returns False."""
        results = [_make_gate_result("e2e-web", "fail", blocking=True)]
        with patch.object(vg, "run_applicable_gates", return_value=results):
            assert vc._run_verify_gates(str(tmp_path), blocking=True) is False

    def test_blocking_returns_true_when_all_pass(self, tmp_path):
        """All gates pass → True regardless of blocking mode."""
        results = [
            _make_gate_result("unit", "pass"),
            _make_gate_result("e2e-web", "pass"),
        ]
        with patch.object(vg, "run_applicable_gates", return_value=results):
            assert vc._run_verify_gates(str(tmp_path), blocking=True) is True

    def test_skip_gates_dont_block(self, tmp_path):
        """Skipped gates should not cause failures."""
        results = [_make_gate_result("e2e-mobile", "skip", blocking=True)]
        with patch.object(vg, "run_applicable_gates", return_value=results):
            assert vc._run_verify_gates(str(tmp_path), blocking=True) is True

    def test_non_blocking_gate_failure_doesnt_block(self, tmp_path):
        """A non-blocking gate failure shouldn't block even in blocking mode."""
        results = [_make_gate_result("load", "fail", blocking=False)]
        with patch.object(vg, "run_applicable_gates", return_value=results):
            assert vc._run_verify_gates(str(tmp_path), blocking=True) is True

    def test_exception_in_gates_returns_false_when_blocking(self, tmp_path):
        """Unexpected exception in gates + blocking=True → FAIL."""
        with patch.object(vg, "run_applicable_gates", side_effect=RuntimeError("boom")):
            assert vc._run_verify_gates(str(tmp_path), blocking=True) is False

    def test_exception_in_gates_returns_true_when_non_blocking(self, tmp_path):
        """Unexpected exception in gates + blocking=False → pass."""
        with patch.object(vg, "run_applicable_gates", side_effect=RuntimeError("boom")):
            assert vc._run_verify_gates(str(tmp_path), blocking=False) is True


class TestVerifyGatesIntegration:
    """Integration tests: gates are called from implement_test and ship_smoke."""

    def test_implement_test_runs_gates_as_warning(self, tmp_path, monkeypatch):
        """verify_implement_test calls _run_verify_gates with blocking=False
        when the plan has no High/Critical flow.

        The decision is pinned to "no High": the mocked worktree path holds no
        issue id, so the lookup fell back to the kit's OWN checkout and read
        its docs/test_plan.md, whose `**High**` Risk cell 0.12.0 could not
        see — the test passed only because of that miss (ISSUE-161 review
        round 4).
        """
        monkeypatch.setattr(vc, "_test_plan_has_high_risk", lambda _root: False)
        wt_path = str(tmp_path)
        (tmp_path / "pyproject.toml").write_text("[tool.pytest]\n")
        wt_stdout = f"worktree {wt_path}\n"

        def run_side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=wt_stdout)
            return _mock_run(0)

        gate_calls = []

        def mock_gates(project_path, blocking=False):
            gate_calls.append({"path": str(project_path), "blocking": blocking})
            return True

        with patch.object(vc, "_run", side_effect=run_side_effect), \
             patch.object(vc, "_run_verify_gates", side_effect=mock_gates):
            result = vc.verify_implement_test("ISSUE-001")
            assert result is True
            assert len(gate_calls) == 1
            assert gate_calls[0]["blocking"] is False

    def test_ship_smoke_runs_gates_blocking(self, tmp_path, monkeypatch):
        """verify_ship_smoke calls _run_verify_gates with blocking=True."""
        monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")
        (tmp_path / "pyproject.toml").write_text("[tool.pytest]\n")

        def run_side_effect(cmd, **kwargs):
            if cmd == ["git", "branch", "--show-current"]:
                return _mock_run(0, stdout="main\n")
            return _mock_run(0)

        gate_calls = []

        def mock_gates(project_path, blocking=False):
            gate_calls.append({"path": str(project_path), "blocking": blocking})
            return True

        with patch.object(vc, "_run", side_effect=run_side_effect), \
             patch.object(vc, "_run_verify_gates", side_effect=mock_gates):
            result = vc.verify_ship_smoke("ISSUE-001")
            assert result is True
            assert len(gate_calls) == 1
            assert gate_calls[0]["blocking"] is True

    def test_gates_skip_gracefully_when_no_platforms(self, tmp_path):
        """When verify_gates detects no platforms, gates return empty and pass."""
        wt_path = str(tmp_path)
        (tmp_path / "pyproject.toml").write_text("[tool.pytest]\n")
        wt_stdout = f"worktree {wt_path}\n"

        def run_side_effect(cmd, **kwargs):
            if cmd[:2] == ["git", "worktree"]:
                return _mock_run(0, stdout=wt_stdout)
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=run_side_effect), \
             patch.object(vg, "run_applicable_gates", return_value=[]):
            result = vc.verify_implement_test("ISSUE-001")
            assert result is True


# ── ISSUE-046: test-phase timeout config & RED exit-124 handling ─────
#
# The test-run call sites (_run_python_tests_with_coverage cov + fallback,
# verify_implement_red pytest/npm, _run_js_tests_in_worktree npm) must use a
# configurable timeout: env var KIT_CHECKPOINT_TEST_TIMEOUT (seconds), read
# at CALL time, defaulting to 600. verify_implement_red must treat _run's
# exit-124 timeout sentinel as inconclusive (FAIL), not as a RED pass.

_TIMEOUT_ENV = "KIT_CHECKPOINT_TEST_TIMEOUT"
_DEFAULT_TEST_TIMEOUT = 600  # new default for test-phase subprocess runs


def _make_red_worktree(tmp_path: Path) -> Path:
    """Create a worktree dir that satisfies verify_implement_red's pre-checks.

    Python project (pyproject.toml, no package.json) so the pytest branch is
    reached, plus one real (non-hollow) test file.
    """
    wt_path = tmp_path / "wt" / "issue" / "issue-001-slug"
    wt_path.mkdir(parents=True)
    (wt_path / "pyproject.toml").write_text("[tool.pytest]\n")
    tests_dir = wt_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_feature.py").write_text(
        "def test_new_feature():\n    assert False  # not implemented yet\n"
    )
    return wt_path


def _red_side_effect(wt_path: Path, pytest_result, timeouts: list):
    """Build a _run side effect for verify_implement_red that records the
    timeout kwarg of the pytest invocation and returns pytest_result for it."""

    def side_effect(cmd, **kwargs):
        if cmd[:2] == ["git", "worktree"]:
            return _mock_run(0, stdout=f"worktree {wt_path}\n")
        if cmd[:2] == ["git", "diff"] and "main" in cmd:
            return _mock_run(0, stdout="tests/test_feature.py\n")
        if "pytest" in cmd:
            timeouts.append(kwargs.get("timeout"))
            return pytest_result
        return _mock_run(0, stdout="")

    return side_effect


class TestGreenGateResult:
    """TC-046a — GREEN verifier pass/fail contract (mocked _run, no children)."""

    def test_green_gate_passes_on_exit_zero(self):
        """Cov run exits 0 → GREEN gate returns True."""
        calls = []

        def side_effect(cmd, **kwargs):
            calls.append(cmd)
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc._run_python_tests_with_coverage("/tmp/wt") is True
        assert len(calls) == 1  # no fallback triggered on success

    def test_green_gate_fails_on_genuine_failure(self):
        """Exit 1 with stderr NOT matching the pytest-cov-missing pattern →
        genuine failure → returns False (and no fallback rerun)."""
        calls = []

        def side_effect(cmd, **kwargs):
            calls.append(cmd)
            return _mock_run(1, stdout="FAILED tests/test_x.py", stderr="assertion error")

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc._run_python_tests_with_coverage("/tmp/wt") is False
        assert len(calls) == 1  # stderr didn't match fallback pattern → no rerun


class TestRedGateExitCodeMatrix:
    """TC-046b — RED gate must distinguish timeout (124) from genuine failure."""

    @pytest.fixture(autouse=True)
    def _patch_default_branch(self, monkeypatch):
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")

    def test_red_gate_timeout_124_fails_inconclusive(self, tmp_path, capsys):
        """Exit 124 (timeout sentinel) is NOT evidence tests fail — RED must
        FAIL and report the run as timed out / inconclusive.

        **Updated by ISSUE-117 (AC-3), premise changed, verdict unchanged.**
        The sentinel is no longer the integer: it is the tag ``_run`` attaches
        when IT gave up on the child. This used to pass a hand-built
        ``CompletedProcess(…, 124)`` with a stderr that merely *looked* like
        the sentinel, which after ISSUE-117 reads as a code the child chose
        (npm forwards 124 verbatim) and certifies RED. Measured: left as it
        was, this test flips to a failure. The disarm twin lives in
        ``tests/test_red_gate_scoping.py::TestSynthesisedVersusChosenExitCodes``.
        """
        wt_path = _make_red_worktree(tmp_path)
        timeouts: list = []
        # A result `_run` REALLY synthesised, not one shaped to resemble it.
        synthesised = vc._run(["sleep", "10"], timeout=1)
        assert synthesised.returncode == 124
        assert vc._synthesised_reason(synthesised) == "timeout"
        side_effect = _red_side_effect(wt_path, synthesised, timeouts)

        with patch.object(vc, "_run", side_effect=side_effect):
            result = vc.verify_implement_red("ISSUE-001")

        assert result is False
        out_lower = capsys.readouterr().out.lower()
        assert "inconclusive" in out_lower
        assert "timed out" in out_lower or "timeout" in out_lower

    def test_red_gate_genuine_failure_exit_1_passes(self, tmp_path):
        """Exit 1 (real test failures) → RED PASS (inverted-logic contract)."""
        wt_path = _make_red_worktree(tmp_path)
        timeouts: list = []
        side_effect = _red_side_effect(
            wt_path, _mock_run(1, stdout=_RED_FAILED_SUMMARY), timeouts
        )

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_red("ISSUE-001") is True

    def test_red_gate_exit_zero_fails(self, tmp_path):
        """Exit 0 (tests already pass) → RED FAIL (inverted-logic contract)."""
        wt_path = _make_red_worktree(tmp_path)
        timeouts: list = []
        side_effect = _red_side_effect(wt_path, _mock_run(0), timeouts)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_implement_red("ISSUE-001") is False


class TestKitCheckpointTestTimeoutEnvOverride:
    """TC-046c — KIT_CHECKPOINT_TEST_TIMEOUT env var overrides the test-run
    timeout at every fixed call site (read at CALL time)."""

    def test_kit_checkpoint_test_timeout_env_override_cov_run(self, monkeypatch):
        monkeypatch.setenv(_TIMEOUT_ENV, "45")
        timeouts: list = []

        def side_effect(cmd, **kwargs):
            timeouts.append(kwargs.get("timeout"))
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc._run_python_tests_with_coverage("/tmp/wt") is True
        assert timeouts == [45]

    def test_kit_checkpoint_test_timeout_env_override_fallback_run(self, monkeypatch):
        monkeypatch.setenv(_TIMEOUT_ENV, "45")
        timeouts: list = []

        def side_effect(cmd, **kwargs):
            timeouts.append(kwargs.get("timeout"))
            if len(timeouts) == 1:
                # cov run fails with the pytest-cov-missing pattern → fallback
                return _mock_run(1, stderr="unrecognized arguments: --cov")
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc._run_python_tests_with_coverage("/tmp/wt") is True
        assert len(timeouts) == 2  # cov run + plain fallback run
        assert timeouts[0] == 45
        assert timeouts[1] == 45

    def test_kit_checkpoint_test_timeout_env_override_red_python_run(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setenv(_TIMEOUT_ENV, "45")
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")
        wt_path = _make_red_worktree(tmp_path)
        timeouts: list = []
        side_effect = _red_side_effect(
            wt_path, _mock_run(1, stdout=_RED_FAILED_SUMMARY), timeouts
        )

        with patch.object(vc, "_run", side_effect=side_effect):
            vc.verify_implement_red("ISSUE-001")
        assert timeouts == [45]

    def test_kit_checkpoint_test_timeout_env_override_npm_run(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setenv(_TIMEOUT_ENV, "45")
        (tmp_path / "package.json").write_text('{"scripts": {"test": "vitest run"}}')
        timeouts: list = []

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["npm", "test"]:
                timeouts.append(kwargs.get("timeout"))
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc._run_js_tests_in_worktree(str(tmp_path)) is True
        assert timeouts == [45]


class TestKitCheckpointTestTimeoutDefault:
    """TC-046d — env unset → default timeout is 600s (suite takes ~4.5 min)."""

    def test_green_gate_timeout_default_600(self, monkeypatch):
        monkeypatch.delenv(_TIMEOUT_ENV, raising=False)
        timeouts: list = []

        def side_effect(cmd, **kwargs):
            timeouts.append(kwargs.get("timeout"))
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc._run_python_tests_with_coverage("/tmp/wt") is True
        assert timeouts[0] >= 600
        assert timeouts[0] == _DEFAULT_TEST_TIMEOUT

    def test_red_gate_timeout_default_600(self, tmp_path, monkeypatch):
        monkeypatch.delenv(_TIMEOUT_ENV, raising=False)
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")
        wt_path = _make_red_worktree(tmp_path)
        timeouts: list = []
        side_effect = _red_side_effect(
            wt_path, _mock_run(1, stdout=_RED_FAILED_SUMMARY), timeouts
        )

        with patch.object(vc, "_run", side_effect=side_effect):
            vc.verify_implement_red("ISSUE-001")
        assert timeouts[0] >= 600
        assert timeouts[0] == _DEFAULT_TEST_TIMEOUT

    def test_js_gate_timeout_default_600(self, tmp_path, monkeypatch):
        monkeypatch.delenv(_TIMEOUT_ENV, raising=False)
        (tmp_path / "package.json").write_text('{"scripts": {"test": "vitest run"}}')
        timeouts: list = []

        def side_effect(cmd, **kwargs):
            if cmd[:2] == ["npm", "test"]:
                timeouts.append(kwargs.get("timeout"))
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc._run_js_tests_in_worktree(str(tmp_path)) is True
        assert timeouts[0] >= 600
        assert timeouts[0] == _DEFAULT_TEST_TIMEOUT


class TestKitCheckpointTestTimeoutInvalidEnv:
    """TC-046e — non-numeric env value falls back to the default, no crash."""

    def test_invalid_env_falls_back_to_default_without_raising(self, monkeypatch):
        monkeypatch.setenv(_TIMEOUT_ENV, "abc")
        timeouts: list = []

        def side_effect(cmd, **kwargs):
            timeouts.append(kwargs.get("timeout"))
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            # Must not raise despite the garbage env value
            assert vc._run_python_tests_with_coverage("/tmp/wt") is True
        assert timeouts[0] == _DEFAULT_TEST_TIMEOUT


class TestKitCheckpointTestTimeoutImplementTestFallback:
    """TC-046f — verify_implement_test's no-runner fallback pytest run must
    use the configurable test-phase timeout (same seam, scope addition)."""

    def _run_fallback(self, tmp_path):
        timeouts: list = []

        def side_effect(cmd, **kwargs):
            if "pytest" in cmd:
                timeouts.append(kwargs.get("timeout"))
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect), \
             patch.object(vc, "_find_worktree_path", return_value=str(tmp_path)), \
             patch.object(vc, "_ensure_deps_installed", return_value=True), \
             patch.object(vc, "_detect_test_runners", return_value=(False, False)), \
             patch.object(vc, "_test_plan_has_high_risk", return_value=False), \
             patch.object(vc, "_run_verify_gates", return_value=True):
            assert vc.verify_implement_test("ISSUE-001") is True
        return timeouts

    def test_implement_test_fallback_timeout_default_600(self, tmp_path, monkeypatch):
        monkeypatch.delenv(_TIMEOUT_ENV, raising=False)
        assert self._run_fallback(tmp_path) == [_DEFAULT_TEST_TIMEOUT]

    def test_implement_test_fallback_timeout_env_override(self, tmp_path, monkeypatch):
        monkeypatch.setenv(_TIMEOUT_ENV, "45")
        assert self._run_fallback(tmp_path) == [45]


class TestKitCheckpointTestTimeoutShipSmoke:
    """TC-046g — verify_ship_smoke's full-suite pytest and npm runs must use
    the configurable test-phase timeout (scope addition). No special 124
    handling there — a timeout simply remains a smoke-gate failure."""

    def _run_smoke(self, tmp_path, monkeypatch):
        monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")
        (tmp_path / "pyproject.toml").write_text("[tool.pytest]\n")
        (tmp_path / "package.json").write_text('{"scripts": {"test": "vitest run"}}')
        timeouts: dict = {}

        def side_effect(cmd, **kwargs):
            if cmd == ["git", "branch", "--show-current"]:
                return _mock_run(0, stdout="main\n")
            if "pytest" in cmd:
                timeouts["pytest"] = kwargs.get("timeout")
            if cmd[:2] == ["npm", "test"]:
                timeouts["npm"] = kwargs.get("timeout")
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect), \
             patch.object(vc, "_run_verify_gates", return_value=True):
            assert vc.verify_ship_smoke("ISSUE-001") is True
        return timeouts

    def test_ship_smoke_timeouts_default_600(self, tmp_path, monkeypatch):
        monkeypatch.delenv(_TIMEOUT_ENV, raising=False)
        timeouts = self._run_smoke(tmp_path, monkeypatch)
        assert timeouts["pytest"] == _DEFAULT_TEST_TIMEOUT
        assert timeouts["npm"] == _DEFAULT_TEST_TIMEOUT

    def test_ship_smoke_timeouts_env_override(self, tmp_path, monkeypatch):
        monkeypatch.setenv(_TIMEOUT_ENV, "45")
        timeouts = self._run_smoke(tmp_path, monkeypatch)
        assert timeouts["pytest"] == 45
        assert timeouts["npm"] == 45


class TestSupportModulesUnderTestsAreNotTestFiles:
    """ISSUE-094: editing `tests/conftest.py` must not redden a blocking gate.

    `_TEST_DIR_RE` classified every `.py` under `tests/` as a test file, so
    `_has_real_tests` was asked about `conftest.py`, answered False, and both
    `implement/tests-written` and `implement/red` refused with "test files have
    no real assertions: tests/conftest.py".

    Measured at the real consumer on a fresh ordinary project, the only
    variable being whether conftest.py was in the delta:

        delta = [tests/conftest.py, tests/test_envguard.py]  red FAIL -> PASS
        delta = [tests/test_envguard.py]  (control)          red PASS -> PASS

    Both branches carry the same genuinely failing test, so the first row was
    blocking legitimate work — and this repo's own review lessons instruct
    implementers to put hermetic env guards in `conftest.py`, i.e. the kit
    reddened its own gate over an edit it asked for.
    """

    @pytest.mark.parametrize(
        "name, body, defines",
        [
            ("tests/conftest.py", "import sys\nsys.path.insert(0, 'src')\n", False),
            ("tests/__init__.py", "", False),
            ("tests/helpers.py", "def build_user():\n    return {}\n", False),
            ("tests/factories.py", "TEST_USER = {'id': 1}\n", False),
            ("tests/test_real.py", "def test_x():\n    assert 1 == 1\n", True),
            ("tests/test_async.py", "async def test_y():\n    assert True\n", True),
            # A non-conventional NAME that does define a test: still a test
            # file, which is the whole reason `_TEST_DIR_RE` exists.
            ("tests/mytests.py", "def test_hidden():\n    assert 1\n", True),
            ("tests/setup.ts", "export const x = 1;\n", False),
            ("tests/thing.ts", "it('works', () => { expect([1].length).toBe(1); });\n", True),
            ("tests/suite.ts", "describe.each([1])('x', () => {});\n", True),
        ],
    )
    def test_classification(self, tmp_path, name, body, defines):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        assert vc._defines_test_functions(name, str(tmp_path)) is defines, name

    def test_an_unreadable_file_is_still_classified(self, tmp_path):
        """Fails TOWARD the refusal: an unreadable file stays in the set so
        `_has_real_tests` judges it, rather than being silently dropped and
        shrinking the scope."""
        assert vc._defines_test_functions("tests/gone.py", str(tmp_path)) is True

    def test_conftest_is_dropped_but_the_real_test_survives(self, tmp_path):
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "conftest.py").write_text("import os\n")
        (tmp_path / "tests" / "test_a.py").write_text("def test_a():\n    assert 1\n")
        got = vc._branch_test_files(
            ["tests/conftest.py", "tests/test_a.py"], str(tmp_path)
        )
        assert got == ["tests/test_a.py"], got

    def test_a_delta_of_only_support_modules_still_refuses(self, tmp_path):
        """The gate must not go green on a branch that wrote no test.

        It refuses for the ACCURATE reason now — the caller prints "no test
        files found" instead of "no real assertions" — but it still refuses.
        """
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "conftest.py").write_text("import os\n")
        assert vc._branch_test_files(["tests/conftest.py"], str(tmp_path)) == []

    def test_a_hollow_test_with_a_nonconventional_name_is_still_caught(self, tmp_path):
        """The fail-open this narrowing must not open.

        `_TEST_DIR_RE` exists so a hollow test cannot hide in a file whose name
        does not match the test-naming convention. Such a file DEFINES a test,
        so it is still classified — and `_has_real_tests` still demands an
        assertion of it.
        """
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "mytests.py").write_text(
            "def test_hollow():\n    pass\n"
        )
        classified = vc._branch_test_files(["tests/mytests.py"], str(tmp_path))
        assert classified == ["tests/mytests.py"], classified
        assert vc._has_real_tests("tests/mytests.py", str(tmp_path)) is False

    def test_a_conventionally_named_file_is_classified_without_reading_it(self, tmp_path):
        """`_TEST_NAME_RE` is unchanged: a `test_*.py` that defines no test is
        still a test file, so `_has_real_tests` still refuses it as hollow.
        Narrowing that path too would have been the real fail-open."""
        (tmp_path / "test_empty.py").write_text("# nothing here\n")
        assert vc._branch_test_files(["test_empty.py"], str(tmp_path)) == ["test_empty.py"]
        assert vc._has_real_tests("test_empty.py", str(tmp_path)) is False

    def test_neither_gate_re_implements_the_classification(self):
        """The duplication is gone, asserted at the DELEGATION SEAM.

        `implement/tests-written` and `implement/red` carried byte-identical
        classification blocks; this repo's standing lesson is that the fix
        belongs in the shared helper, because otherwise the two drift and only
        one gate gets fixed.

        The first version of this test counted the string `= _branch_test_files(`
        and expected exactly 2. The PR #163 review was right to call that
        spelling rather than behaviour: it breaks on a legitimate third caller
        and is evaded by `all_test_files=_branch_test_files(`.

        What this asserts instead is an ABSENCE with an unambiguous oracle —
        neither gate body contains a classification of its own — and it does
        not pretend to be the behavioural pin. The behavioural evidence is
        recorded where it was taken: at the real consumer on a fresh ordinary
        project, BOTH `tests-written` and `red` refused a conftest-carrying
        delta before this change and neither mentions conftest after it, and
        the mutation battery kills the narrowing from this module's tests.
        """
        src = Path(vc.__file__).read_text(encoding="utf-8")
        assert "test_dir_pattern" not in src, (
            "a local copy of the classification survived the extraction"
        )

        # Neither gate may re-implement the classification inline: the shared
        # helper is the only place the patterns are consumed.
        helper_start = src.index("def _branch_test_files(")
        helper_end = src.index("def _has_real_tests(")
        for gate_name in ("verify_implement_tests_written", "verify_implement_red"):
            start = src.index(f"def {gate_name}(")
            end = min(
                (src.index(f"\ndef {n}(", start)
                 for n in ("verify_implement_test", "verify_implement_push",
                           "_summary_section_suppressed", "verify_implement_pr")
                 if f"\ndef {n}(" in src[start:]),
                default=len(src),
            )
            body = src[start:end]
            for pattern in ("_TEST_DIR_RE", "_TEST_NAME_RE", "_TEST_SOURCE_SUFFIXES"):
                assert pattern not in body, (
                    f"{gate_name} consumes {pattern} directly — the classification "
                    "belongs to the shared helper"
                )
        # And the helper is where they ARE consumed, so the absence above is
        # not satisfied by the patterns having been deleted outright.
        helper = src[helper_start:helper_end]
        for pattern in ("_TEST_DIR_RE", "_TEST_NAME_RE", "_TEST_SOURCE_SUFFIXES"):
            assert pattern in helper, f"{pattern} is consumed nowhere"


class TestTheClassifierReadsWhatPytestCollects:
    """PR #163 review — the High, plus the two bounds it exposed.

    The classifier decides what the blocking gates see, so anything it drops is
    a refusal added. Each row below was measured; the BOM row is the one that
    changed a gate verdict in the forbidden direction.
    """

    def test_a_bom_does_not_hide_a_test_on_line_one(self, tmp_path):
        """The High. `\\ufeff` is not `\\s`, so with a plain utf-8 read a
        `def test_` on LINE 1 of a BOM'd file never matched the `^` anchor.

        Measured at the real consumer against a main control: main
        `PASS: 1 test file(s) with real assertions`, branch
        `FAIL: no test files were created or modified` — a genuinely failing,
        pytest-collected test dropped from the set, and the gate refusing with
        a reason that was not true.
        """
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "suite.py").write_bytes(
            b"\xef\xbb\xbfdef test_bom():\n    assert 1 == 2\n"
        )
        assert vc._defines_test_functions("tests/suite.py", str(tmp_path)) is True
        assert vc._branch_test_files(["tests/suite.py"], str(tmp_path)) == [
            "tests/suite.py"
        ]
        # And the quality check agrees, so it is not classified-then-refused.
        assert vc._has_real_tests("tests/suite.py", str(tmp_path)) is True

    def test_the_indent_class_is_bounded(self, tmp_path):
        """`\\s` matches a newline, so under MULTILINE every blank line is one
        more anchor that can scan to EOF.

        The pathological shape is BLANK LINES, not whitespace generally — a
        file of only spaces is one line and one anchor, which is why a
        spaces-only fixture let the unbounded pattern survive this test's first
        version. Measured directly on the two patterns, 160 KB each:

            spaces only (1 line)   bounded 0.0017s   unbounded 0.0015s
            blank lines            bounded 0.0024s   unbounded  70.43s
            space+newline pairs    bounded 0.0022s   unbounded  35.08s

        A blank-line-heavy test file is entirely ordinary, a blocking gate reads
        every changed test file, and 70 s per file is a gate that stops
        finishing — so this is a bound, not a micro-optimisation.
        """
        import time

        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "big.py").write_text("\n" * 160_000)
        start = time.monotonic()
        assert vc._defines_test_functions("tests/big.py", str(tmp_path)) is False
        elapsed = time.monotonic() - start
        assert elapsed < 1.0, f"{elapsed:.3f}s — the indent class is unbounded again"

    @pytest.mark.parametrize(
        "body, defines",
        [
            ("it.skip('x', () => { expect([1].length).toBe(1); });\n", True),
            ("it.each([1])('x', () => { expect([1].length).toBe(1); });\n", True),
            ("describe.only('x', () => { it('y', () => expect([1].length).toBe(1)); });\n", True),
            ("it.each`a`('x', () => { expect([1].length).toBe(1); });\n", True),
            ("export const helper = 1;\n", False),
        ],
    )
    def test_the_js_classifier_and_the_quality_check_agree(self, tmp_path, body, defines):
        """They had drifted: the classifier accepted a member call like
        `it.skip(` and `_has_real_tests` did not, so such a file was classified
        and THEN refused for having "no real assertions" — precisely the
        misleading refusal ISSUE-094 exists to remove. One shared pattern now.
        """
        (tmp_path / "tests").mkdir()
        path = tmp_path / "tests" / "thing.ts"
        path.write_text(body)
        assert vc._defines_test_functions("tests/thing.ts", str(tmp_path)) is defines
        if defines:
            assert vc._has_real_tests("tests/thing.ts", str(tmp_path)) is True, (
                "classified as a test and then refused as hollow"
            )


class TestTheBlockingGatesPinTheirInterpreter:
    """ISSUE-126 — this file's blocking gates resolved `python3` from PATH.

    ISSUE-118 fixed `verify_gates.py` and this file was out of its scope, so
    twelve call sites kept shelling bare `python3`, four of them on BLOCKING
    paths: `implement/red`, `implement/test` (and its coverage body) and
    `ship/smoke`. `scripts/checkpoint.sh` also `exec python3`, so even the
    verifier PROCESS was selected by PATH.

    Measured at the real consumer with a shim named `python3` first on PATH
    that reports `Python 3.99.0` and refuses to run anything:

        gate              pre-fix              post-fix (healthy venv)
        implement/red     exit 97, no verdict  PASS, identical to clean PATH
        implement/test    exit 97, no verdict  PASS
        ship/smoke        exit 97, no verdict  PASS
        (broken env)      —                    FAIL environment-unavailable,
                                               interpreter named

    The drift is not hypothetical: on one host `tests/test_spec_gate.py` is
    5 failed / 77 passed under `/opt/homebrew/bin/python3` (3.14.7) and 83
    passed under the canonical 3.11.13, and `docs/sprint_state.md` records that
    exact signature as a post-merge smoke failure an orchestrator overrode.
    """

    def test_the_project_venv_wins_over_path(self, tmp_path):
        (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "0.1.0"\n')
        argv, provenance, refusal = vc._pytest_prefix(tmp_path, gate="probe")
        assert refusal == "" or "environment-unavailable" in refusal
        assert provenance, "a verdict with no provenance is the defect"
        if not refusal:
            assert argv and argv != ["python3"] or "PATH python3" in provenance

    def test_a_project_with_no_declaration_keeps_path_python3(self, tmp_path):
        """The direction that must NOT become a refusal: a plain project has no
        canonical interpreter to diverge from, so PATH is its environment."""
        (tmp_path / "tests").mkdir()
        argv, provenance, refusal = vc._pytest_prefix(tmp_path, gate="probe")
        assert refusal == "", f"a plain project was refused: {refusal}"
        assert argv == ["python3"], argv
        assert "no locked env declared" in provenance or "PATH python3" in provenance

    def test_an_unimportable_sibling_falls_back_visibly(self, tmp_path, monkeypatch):
        """Better than a crash, and the provenance makes it visible rather than
        silent — a fallback nobody can see is the shape this issue is about."""
        import builtins

        real_import = builtins.__import__

        def no_verify_gates(name, *a, **kw):
            if name == "verify_gates":
                raise ImportError("simulated")
            return real_import(name, *a, **kw)

        monkeypatch.setattr(builtins, "__import__", no_verify_gates)
        argv, provenance, refusal = vc._pytest_prefix(tmp_path, gate="probe")
        assert refusal == ""
        assert argv == ["python3"]
        assert "verify_gates unavailable" in provenance, provenance

    @pytest.mark.parametrize("break_it", ["dangling", "no-pytest", "non-executable"])
    def test_a_declared_but_unconstructable_env_DEGRADES_rather_than_refusing(
        self, tmp_path, break_it
    ):
        """The PR #169 review's H3, and the direction that decides this change.

        Refusing here was the first version, and it was an ADDED REFUSAL: three
        project shapes that `main` runs were blocked at `implement/red`, which
        is not in `ADVISORY_PHASES` and so has no override. The first is an
        ordinary pip/requirements project whose `.venv` is simply not what runs
        its tests.

        So the declared environment is preferred and its failure DEGRADES to
        PATH with the reason stated — ISSUE-118's own chosen mitigation,
        visibility rather than prohibition — which adds no new false pass
        because PATH is what all three shapes already ran on.
        """
        (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "0.1.0"\n')
        (tmp_path / ".venv" / "bin").mkdir(parents=True)
        target = tmp_path / ".venv" / "bin" / "python"
        if break_it == "dangling":
            target.symlink_to("/nonexistent/python")
        elif break_it == "no-pytest":
            target.write_text("#!/bin/sh\nexit 1\n")
            target.chmod(0o755)
        else:
            target.write_text("#!/bin/sh\nexit 0\n")
            target.chmod(0o644)

        argv, provenance, refusal = vc._pytest_prefix(tmp_path, gate="implement/red")
        assert refusal == "", f"{break_it} was refused: {refusal}"
        assert argv == ["python3"], argv
        # Degraded, and SAID so — a silent fallback is the defect, not the fix.
        assert "DEGRADED" in provenance, provenance
        assert "environment-unavailable" in provenance, provenance

    def test_no_blocking_pytest_argv_still_shells_bare_python3(self):
        """An absence check over the four blocking sites.

        Phrased as an absence because the positive form — counting call sites —
        is the brittle shape the ISSUE-094 review rejected. The six remaining
        `"python3"` literals belong to the auto-skipped design verifiers and the
        advisory debt harvester, which ISSUE-126's Scope-Out excludes.
        """
        src = Path(vc.__file__).read_text(encoding="utf-8")
        assert '["python3", "-m", "pytest"' not in src, (
            "a blocking pytest run still resolves python3 from PATH"
        )
        assert '"python3", "-m", "pytest"' not in src, (
            "a blocking pytest run still resolves python3 from PATH"
        )
        for prefix in ("red_argv", "cov_argv", "test_argv", "smoke_argv"):
            assert f"*{prefix}, \"-m\", \"pytest\"" in src, f"{prefix} is not used"

    def test_checkpoint_sh_resolves_the_KITs_interpreter_and_probes_it(self):
        """Two corrections the PR #169 review measured.

        (1) The candidate must PROVE it is Python 3. Accepting it on
        `-x && -f` alone let a stub `.venv/bin/python` containing `exit 0` be
        exec'd in place of the verifier, so every blocking checkpoint exited
        **0 with no output** — and the skills' contract reads exit 0 as
        PROCEED. (2) It resolves the KIT's interpreter, not `$PWD`'s: the
        verifier is kit code, while the project's environment is what its TESTS
        run under, and that choice is made inside Python by `_pytest_prefix`.
        A `venv.create()` venv that could not load its own dylib made the
        `$PWD` version die at exit 134 with no output.
        """
        sh = (Path(vc.__file__).parent / "checkpoint.sh").read_text(encoding="utf-8")
        assert "exec python3 " not in sh, "checkpoint.sh still execs bare python3"
        assert 'exec "$KIT_PY"' in sh, sh[-400:]
        # The KIT's venv, not the project's.
        assert '$KIT_ROOT/.venv/bin/python' in sh
        assert '$PWD/.venv/bin/python' not in sh, (
            "the verifier must not be run under the project's environment"
        )
        # Only an executable REGULAR file, and it must then prove itself.
        assert '[ -x "$candidate" ] && [ -f "$candidate" ]' in sh
        assert 'KITPY%d' in sh and '"$probe" = "KITPY3"' in sh, (
            "the candidate is accepted without counter-evidence"
        )
        # `|| true` is load-bearing: under `set -e` a failing command
        # substitution exits the script, which is how the 134 became a silent
        # blocking failure instead of a fallback.
        assert "|| true)" in sh, "the probe can still kill the script under set -e"
        # The header must stop describing a resolution the script never did.
        assert "worktree.sh root`\" && python3" not in sh


# ── verify_implement_prd_refs (ISSUE-132) ─────────────────────────────


class TestVerifyImplementPrdRefs:
    """The gate that proves a cited PRD section can be quoted before step 2b
    pastes it in as authoritative.

    Added after mutation: with only the end-to-end probe behind it, replacing
    this gate's whole FAIL branch with `if False` left every test green. A gate
    nothing asserts the REFUSAL of is the same defect as a gate nothing calls —
    and that one was found in this same change, by grepping the template for the
    phase name and getting zero.
    """

    def _issue(self, prd_ref: str) -> str:
        return (
            "### ISSUE-901: A thing\n\n"
            "- Track: platform\n"
            f"- PRD-Ref: {prd_ref}\n"
            "- Status: doing\n"
            "- Depends-On: none\n\n"
            "#### Acceptance Criteria (DoD)\n"
            "- [ ] Given a, when b, then c.\n"
        )

    def _prd(self, root: Path, body: str | None = None) -> None:
        (root / "PRD.md").write_text(
            body if body is not None
            else "# Product\n\n## 5. Checkout\n\nPay now.\n\n## 6. Next\n\nx\n",
            encoding="utf-8")

    def _scripts(self, root: Path) -> None:
        """`prd_section.py` is resolved next to `verify_checkpoint.py`, not under
        the patched root, so nothing needs copying — asserted here so the test
        fails loudly if that resolution ever changes."""
        assert (Path(vc.__file__).resolve().parent / "prd_section.py").is_file()

    def test_no_section_ref_auto_passes(self, repo_root, capsys):
        _setup_issues(repo_root, self._issue("none (kit self-development)"))
        assert vc.verify_implement_prd_refs("ISSUE-901") is True
        assert "cites no section-style" in capsys.readouterr().out

    def test_an_FR_ref_is_not_a_section_ref(self, repo_root, capsys):
        _setup_issues(repo_root, self._issue("FR-001, Story-3"))
        assert vc.verify_implement_prd_refs("ISSUE-901") is True

    def test_a_PR_number_in_a_rationale_is_not_a_section_ref(
        self, repo_root, capsys
    ):
        """The `#` in `PR #92` is how this issue's own blast-radius figure came
        out wrong before implementation, so the gate pins it too."""
        _setup_issues(repo_root, self._issue(
            "none (kit self-development; measured 2026-12-26 — see PR #92)"))
        assert vc.verify_implement_prd_refs("ISSUE-901") is True
        assert "cites no section-style" in capsys.readouterr().out

    def test_a_resolving_ref_passes_and_names_it(self, repo_root, capsys):
        self._scripts(repo_root)
        self._prd(repo_root)
        _setup_issues(repo_root, self._issue("PRD.md#5-checkout"))
        assert vc.verify_implement_prd_refs("ISSUE-901") is True
        out = capsys.readouterr().out
        assert "resolved: PRD.md#5-checkout" in out
        assert "all 1 section-style" in out

    def test_a_NON_RESOLVING_ref_FAILS_and_names_the_ref(self, repo_root, capsys):
        """The refusal itself — the thing the surviving mutant proved was
        unasserted."""
        self._scripts(repo_root)
        self._prd(repo_root)
        _setup_issues(repo_root, self._issue("PRD.md#nope"))
        assert vc.verify_implement_prd_refs("ISSUE-901") is False
        out = capsys.readouterr().out
        assert "FAIL" in out
        assert "PRD.md#nope" in out
        assert "no heading matches" in out
        assert "authoritative" in out, (
            "the refusal must say WHY it cannot be waved through"
        )

    def test_an_AMBIGUOUS_ref_FAILS(self, repo_root, capsys):
        self._scripts(repo_root)
        self._prd(repo_root, "# P\n\n## 5. A\n\nx\n\n## 5. A\n\ny\n")
        _setup_issues(repo_root, self._issue("PRD.md#5-a"))
        assert vc.verify_implement_prd_refs("ISSUE-901") is False
        assert "ambiguous" in capsys.readouterr().out

    def test_a_MISSING_prd_file_FAILS(self, repo_root, capsys):
        self._scripts(repo_root)
        _setup_issues(repo_root, self._issue("PRD.md#5-checkout"))
        assert vc.verify_implement_prd_refs("ISSUE-901") is False
        assert "cannot read" in capsys.readouterr().out

    def test_one_bad_ref_among_several_FAILS(self, repo_root, capsys):
        self._scripts(repo_root)
        self._prd(repo_root)
        _setup_issues(repo_root, self._issue("PRD.md#5-checkout, PRD.md#nope"))
        assert vc.verify_implement_prd_refs("ISSUE-901") is False
        out = capsys.readouterr().out
        assert "PRD.md#nope" in out
        assert "cites 1 PRD section(s)" in out, out

    def test_an_UNREADABLE_issue_FAILS_rather_than_auto_passing(
        self, repo_root, capsys
    ):
        """Fail CLOSED when the subject cannot be computed.

        The first version returned True here, which printed `FAIL: ISSUE-901
        not found in issues.md` (from `_find_issue_block`) and `PASS: …` in the
        same breath, then exited 0. The stated boundary is "cites no
        section-style ref"; "could not read the issue at all" is a different
        thing, and a gate that could not read its subject has checked nothing.
        Every other consumer of `_find_issue_block` returns False here.
        """
        _setup_issues(repo_root, "### ISSUE-902: Other\n\n- PRD-Ref: none\n")
        assert vc.verify_implement_prd_refs("ISSUE-901") is False
        out = capsys.readouterr().out
        assert "PASS" not in out, f"a FAIL and a PASS in one verdict:\n{out}"

    def test_an_issue_with_no_PRD_Ref_FIELD_auto_passes(self, repo_root, capsys):
        """Distinct from the case above: the issue IS readable and cites
        nothing. That is ordinary, so it passes."""
        self._scripts(repo_root)
        _setup_issues(repo_root, "### ISSUE-901: Thing\n\n- Status: doing\n")
        assert vc.verify_implement_prd_refs("ISSUE-901") is True
        assert "no PRD-Ref field" in capsys.readouterr().out

    def test_the_gate_is_CALLED_in_the_generated_skill_not_only_registered(self):
        """Reachability, asserted against the GENERATED file.

        This change registered the verifier and shipped with no call site once
        already, so the gate could never run and every test still passed —
        registration, classification and the unit tests above are all satisfied
        by a verifier nothing invokes. The template is not the artefact the
        agent reads; `skills/implement/SKILL.md` is.
        """
        repo = Path(__file__).resolve().parents[1]
        skill = (repo / "skills" / "implement" / "SKILL.md").read_text(
            encoding="utf-8")
        lines = skill.splitlines()
        # The INVOCATION, not any prose that mentions the phase name — step 2b
        # itself refers to "the `prd-refs` checkpoint above", so a substring
        # search finds a hit even with the call site deleted.
        # The phase name must match EXACTLY, not as a substring: mutating the
        # call to `--phase prd-refsXX` left a line that still contains
        # `--phase prd-refs`, so a substring search called the deleted gate
        # present. This repo's own lesson about append-defeated blocklists.
        invocation = re.compile(r"--phase\s+prd-refs(?![A-Za-z0-9_-])")
        calls = [i for i, line in enumerate(lines)
                 if invocation.search(line) and "checkpoint" in line]
        assert len(calls) == 1, (
            f"expected exactly one prd-refs checkpoint invocation in the "
            f"generated implement/SKILL.md, found {len(calls)} — the gate "
            f"cannot run without one"
        )
        gather = [i for i, line in enumerate(lines)
                  if line.startswith("2b) Gather context")]
        assert len(gather) == 1, f"step 2b not found: {gather}"
        assert calls[0] < gather[0], (
            f"the prd-refs gate is called at line {calls[0] + 1}, AFTER step "
            f"2b at line {gather[0] + 1}. It must run before the step that "
            f"quotes the sections it exists to prove resolvable."
        )

    def test_one_section_ref_grammar(self):
        """All THREE deciders agree, asserted behaviourally.

        Three copies shipped originally: this module's and
        `validate_issues.py`'s narrow `_SECTION_REF_RE`, whose comment claimed
        they were "kept identical" with nothing enforcing it, plus
        `prd_section.py`'s `_REF_RE` — the one that actually decides what gets
        RESOLVED.

        The first fix asserted `"_SECTION_REF_RE" not in source`, which is a
        substring blocklist over source text: review reinstalled the exact
        original defect in `validate_issues.py` under the name `_SEC_REF` and
        all 261 tests stayed green. The behavioural half missed it too, because
        it exercised `prd_section` and `verify_checkpoint` and never
        `validate_issues._is_section_ref` — the module that had re-diverged.
        All three are driven here, so re-diverging has to fail an assertion
        about behaviour rather than about spelling.
        """
        import prd_section  # noqa: PLC0415
        import validate_issues  # noqa: PLC0415

        for part, expected in [
            ("docs/PRD.md#2-login", True),
            ("PRD.md#5-4", True),
            ("FR-012", False),
            ("none (kit self-development; superseded by PR #92)", False),
            # Narrowed for the shapes a real project writes — see `_REF_RE`.
            ("PRD.md#2-login (copy deck)", False),
            ("[PRD 2](docs/PRD.md#2-login)", False),
            ("see PRD.md#2-login", False),
            ("https://github.com/acme/app/blob/main/PRD.md#2-login", False),
        ]:
            assert prd_section.is_section_ref(part) is expected, part
            assert vc._is_section_ref(part) is expected, part
            assert validate_issues._is_section_ref(part) is expected, part

    def test_the_gate_is_registered_as_blocking(self):
        """Registration AND classification. The first version of this change
        registered the verifier and never added a call site, so it could never
        run; `test_partition_is_exact` then caught the missing classification.
        """
        assert ("implement", "prd-refs") in vc.VERIFIERS
        assert ("implement", "prd-refs") not in vc.ADVISORY_PHASES

class TestWatchModePreflight:
    """Every path that spawns `npm test` refuses a watch command first.

    Four paths, not the three ISSUE-131 named: the RED leg, the GREEN leg, the
    `unit` gate (in `test_verify_gates.py`) and the post-merge ship smoke. The
    smoke was found by grepping for `"npm", "test"` rather than by reading the
    issue — a watch command hangs there exactly as it does everywhere else, and
    covering three of four would have been a silent non-action.
    """

    WATCH = json.dumps({"name": "p", "scripts": {"test": "jest --watchAll"}})
    SINGLE = json.dumps({"name": "p", "scripts": {"test": "jest --ci"}})

    def test_the_GREEN_leg_refuses_without_spawning(self, tmp_path, capsys):
        (tmp_path / "package.json").write_text(self.WATCH, encoding="utf-8")
        with patch.object(vc, "_run") as run:
            assert vc._run_js_tests_in_worktree(str(tmp_path)) is False
        assert run.call_count == 0, run.call_args_list
        assert "--watchAll" in capsys.readouterr().out

    def test_the_GREEN_leg_is_UNCHANGED_for_a_single_run_script(
        self, tmp_path, capsys
    ):
        (tmp_path / "package.json").write_text(self.SINGLE, encoding="utf-8")
        with patch.object(vc, "_run", return_value=_mock_run(0)) as run:
            assert vc._run_js_tests_in_worktree(str(tmp_path)) is True
        assert run.call_count == 1, run.call_args_list

    def test_the_SHIP_SMOKE_refuses_without_spawning_npm(
        self, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")
        (tmp_path / "package.json").write_text(self.WATCH, encoding="utf-8")

        spawned = []

        def side_effect(cmd, **kwargs):
            spawned.append(cmd)
            if cmd == ["git", "branch", "--show-current"]:
                return _mock_run(0, stdout="main\n")
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            assert vc.verify_ship_smoke("ISSUE-001") is False
        assert not any("npm" in c for c in spawned), spawned
        assert "--watchAll" in capsys.readouterr().out

    def test_the_SHIP_SMOKE_still_PASSES_an_ordinary_js_project(
        self, tmp_path, monkeypatch, capsys
    ):
        """The regression this class exists to pin as much as the refusal.

        Adding the guard re-indented the block below it by one level, which put
        `ok = False` OUTSIDE `if result.returncode != 0:` — so every JS project
        failed its post-merge smoke regardless of its tests. `ast.parse`
        accepted it and counting the call sites accepted it; only running the
        healthy path sees it. Every pre-existing smoke test used a
        `pyproject.toml`, so the JS branch had no passing-case coverage at all.
        """
        monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
        monkeypatch.setattr(vc, "_default_branch", lambda: "main")
        (tmp_path / "package.json").write_text(self.SINGLE, encoding="utf-8")

        def side_effect(cmd, **kwargs):
            if cmd == ["git", "branch", "--show-current"]:
                return _mock_run(0, stdout="main\n")
            return _mock_run(0)

        with patch.object(vc, "_run", side_effect=side_effect):
            with patch.object(vc, "_run_verify_gates", return_value=True):
                assert vc.verify_ship_smoke("ISSUE-001") is True, (
                    capsys.readouterr().out
                )

    def test_the_decision_is_DELEGATED_asserted_at_the_seam(
        self, tmp_path, monkeypatch
    ):
        """The wrapper must return what `verify_gates` decided.

        The first version asserted `"_WATCH_MODE_TOKENS" not in source`, which
        is a substring blocklist over source text. Review defeated it with a
        one-word rename: a second, WIDER copy named `_WATCH_FLAG_SET` — widened
        with two flags measured to exit — passed all 577 tests. Deleting the
        constant outright satisfies it too. And its behavioural half used two
        scripts both copies agree on, which is this repo's lesson that a
        fixture whose candidate sources already AGREE cannot test which one was
        consulted.

        Patching the seam is the only assertion that cannot be satisfied by a
        second implementation: if this module ever decides for itself, the
        sentinel never comes back.
        """
        import verify_gates as vg_mod  # noqa: PLC0415

        (tmp_path / "package.json").write_text(self.SINGLE, encoding="utf-8")
        monkeypatch.setattr(vg_mod, "npm_watch_mode_refusal",
                            lambda project: "SENTINEL")
        assert vc._npm_watch_mode_refusal(tmp_path) == "SENTINEL", (
            "verify_checkpoint decided for itself instead of delegating"
        )

    def test_a_None_project_is_not_a_crash(self, tmp_path):
        """`verify_implement_test` sets `cwd = wt_path if wt_path else None`.

        The first version passed that `cwd` straight through to `Path(...)`, so
        an issue with no registered worktree got `TypeError` — a traceback
        instead of a verdict, for every JS project on the GREEN leg, including
        one whose `scripts.test` is the measured-safe `jest --ci`.
        """
        assert vc._npm_watch_mode_refusal(None) is None

    def test_the_GREEN_leg_survives_a_missing_worktree(self, tmp_path, capsys):
        """The call site, not just the helper: the leg passed `cwd` where `wt`
        was already resolved three lines above."""
        (tmp_path / "package.json").write_text(self.SINGLE, encoding="utf-8")
        with patch.object(vc, "_run", return_value=_mock_run(0)):
            assert vc._run_js_tests_in_worktree(None) is True

    def test_a_watch_script_in_the_CWD_is_refused_when_cwd_is_None(
        self, tmp_path, monkeypatch, capsys
    ):
        """`wt = Path(cwd) if cwd else Path.cwd()` — so with `cwd=None` this
        function still READS and TESTS the CWD's `package.json`, and the
        preflight has to check that same file.

        Passing `cwd` instead gives the preflight `None`, which it answers with
        "nothing to check" — so a watch script in the CWD-rooted project is let
        through and `npm test` is spawned. The `None` guard in the helper makes
        that mutation harmless to any test that supplies its own path, which is
        why this one changes directory instead: mutation survived until it did.
        """
        (tmp_path / "package.json").write_text(self.WATCH, encoding="utf-8")
        monkeypatch.chdir(tmp_path)
        with patch.object(vc, "_run") as run:
            assert vc._run_js_tests_in_worktree(None) is False
        assert run.call_count == 0, run.call_args_list
        assert "--watchAll" in capsys.readouterr().out

    def test_a_non_utf8_package_json_does_not_escape(self, tmp_path):
        """`UnicodeDecodeError` is a `ValueError`, not a `JSONDecodeError`.

        A cp949 `package.json` with a non-ASCII `author` raised it past the
        handler: a traceback at the three `verify_checkpoint` sites, and at
        `run_gate_unit` the consumer's blanket handler turned it into
        "verify_gates raised an error" and dropped EVERY gate while the
        non-blocking path still returned True.
        """
        body = ('{"name":"p","author":"\ud64d\uae38\ub3d9",'
                '"scripts":{"test":"jest --watchAll"}}')
        (tmp_path / "package.json").write_bytes(body.encode("cp949"))
        # Still refused: the bytes that failed to decode are replaced, and
        # `scripts.test` is ASCII, so the watch flag is still found.
        assert vc._npm_watch_mode_refusal(tmp_path) is not None

    def test_an_unavailable_verify_gates_does_NOT_refuse(
        self, tmp_path, capsys
    ):
        """The fallback direction that cannot block.

        A checkout missing the sibling behaves exactly as it does today instead
        of refusing every JS project — `_pytest_prefix` makes the same call for
        the same reason.
        """
        (tmp_path / "package.json").write_text(self.WATCH, encoding="utf-8")
        real_import = builtins.__import__

        def no_verify_gates(name, *args, **kwargs):
            if name == "verify_gates":
                raise ImportError("simulated")
            return real_import(name, *args, **kwargs)

        with patch.object(builtins, "__import__", side_effect=no_verify_gates):
            assert vc._npm_watch_mode_refusal(tmp_path) is None
        # And it must SAY so. The first version pinned the silence: it asserted
        # the return value and nothing about output, so a blocking safety check
        # turned itself off with no trace — unlike `_pytest_prefix`, whose
        # provenance names the fallback, and `_run_verify_gates`, which prints
        # `WARN: verify_gates.py not available`.
        assert "WARN: verify_gates unavailable" in capsys.readouterr().out
