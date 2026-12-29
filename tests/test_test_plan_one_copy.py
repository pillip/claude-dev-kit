"""ISSUE-158 / SPEC-158: one copy of `docs/test_plan.md` per /implement run.

Real git fixtures throughout: the defect is about which CHECKOUT a reader
opens, and a mocked filesystem cannot have two checkouts.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))
import verify_checkpoint as vc  # noqa: E402

ENV = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1"}


def _plan(risk: str) -> str:
    return ("# Test Plan\n\n## Risk Matrix\n\n"
            "| Flow | Likelihood | Impact | Risk | Coverage Level |\n"
            "|---|---|---|---|---|\n"
            f"| Login | High | High | {risk} | unit |\n")


HIGH = _plan("High")
LOW = _plan("Low")


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(cwd), check=True,
                          capture_output=True, text=True, env=ENV)


def _repo(tmp_path: Path, plan: str | None = None, *,
          commit_plan: bool = True) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    for args in (("init", "-q", "-b", "main"),
                 ("config", "user.email", "p@e"), ("config", "user.name", "p"),
                 ("config", "commit.gpgsign", "false")):
        _git(root, *args)
    (root / "issues.md").write_text(
        "# Issues\n\n## Issue Detail\n\n"
        "### ISSUE-001: Build the thing\n"
        "- Track: product\n- UI: false\n- Platform: web\n"
        "- Priority: P1\n- Estimate: 1d\n- Status: doing\n"
        "- PRD-Ref: none\n- References: none\n- Depends-On: none\n\n"
        "#### Acceptance Criteria (DoD)\n"
        "- [ ] Given a number, when doubled, then it is twice as big\n",
        encoding="utf-8")
    (root / ".gitignore").write_text(".worktrees/\n", encoding="utf-8")
    if plan is not None and commit_plan:
        (root / "docs").mkdir()
        (root / "docs" / "test_plan.md").write_text(plan, encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "init")
    if plan is not None and not commit_plan:
        (root / "docs").mkdir()
        (root / "docs" / "test_plan.md").write_text(plan, encoding="utf-8")
    return root


def _checkpoint(root: Path, phase: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "verify_checkpoint.py"),
         "--skill", "implement", "--phase", phase, "--issue", "ISSUE-001"],
        cwd=str(root), capture_output=True, text=True, env=ENV, timeout=180)


def _set_plan(root: Path, text: str) -> None:
    (root / "docs").mkdir(exist_ok=True)
    (root / "docs" / "test_plan.md").write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- test-plan

class TestTestPlanPhase:
    def test_untracked_plan_is_a_WARN_naming_file_reason_and_remedy(
            self, tmp_path):
        root = _repo(tmp_path, HIGH, commit_plan=False)
        r = _checkpoint(root, "test-plan")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "PASS:" not in r.stdout, r.stdout
        assert "WARN: docs/test_plan.md" in r.stdout
        assert "not committed on `main`" in r.stdout
        assert "will not contain it" in r.stdout
        assert "Remedy: commit docs/test_plan.md" in r.stdout

    def test_tracked_but_modified_plan_is_a_WARN(self, tmp_path):
        root = _repo(tmp_path, LOW)
        _set_plan(root, HIGH)
        r = _checkpoint(root, "test-plan")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "PASS:" not in r.stdout, r.stdout
        assert "uncommitted changes" in r.stdout
        assert "Remedy:" in r.stdout

    def test_tracked_clean_plan_keeps_the_0_12_0_output(self, tmp_path):
        root = _repo(tmp_path, HIGH)
        r = _checkpoint(root, "test-plan")
        assert r.returncode == 0, r.stdout + r.stderr
        assert r.stdout == ("PASS: test_plan.md exists with 1 risk-assessed "
                            "flow(s)\n"), r.stdout

    def test_missing_plan_still_FAILS(self, tmp_path):
        root = _repo(tmp_path, None)
        r = _checkpoint(root, "test-plan")
        assert r.returncode != 0
        assert "FAIL: docs/test_plan.md not found" in r.stdout

    # -- an existing branch is the comparison target, not HEAD. Both
    # directions: each fixture would get the OTHER verdict against HEAD.

    def test_local_branch_with_a_different_plan_WARNS_though_HEAD_is_clean(
            self, tmp_path):
        root = _repo(tmp_path, HIGH)
        _git(root, "branch", "issue/ISSUE-001-thing")
        _git(root, "checkout", "-q", "issue/ISSUE-001-thing")
        _set_plan(root, LOW)
        _git(root, "commit", "-qam", "branch plan")
        _git(root, "checkout", "-q", "main")
        r = _checkpoint(root, "test-plan")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "PASS:" not in r.stdout, r.stdout
        assert "branch `issue/ISSUE-001-thing`" in r.stdout
        assert "different docs/test_plan.md" in r.stdout

    def test_local_branch_matching_the_disk_PASSES_though_HEAD_differs(
            self, tmp_path):
        root = _repo(tmp_path, LOW)
        _git(root, "branch", "issue/ISSUE-001-thing")
        _git(root, "checkout", "-q", "issue/ISSUE-001-thing")
        _set_plan(root, HIGH)
        _git(root, "commit", "-qam", "branch plan")
        _git(root, "checkout", "-q", "main")
        _set_plan(root, HIGH)  # uncommitted on main, == the branch's copy
        r = _checkpoint(root, "test-plan")
        assert r.returncode == 0, r.stdout + r.stderr
        assert r.stdout.startswith("PASS:"), r.stdout

    def test_a_branch_of_a_different_issue_is_not_a_target(self, tmp_path):
        root = _repo(tmp_path, HIGH)
        _git(root, "branch", "issue/ISSUE-0010-other")
        _git(root, "checkout", "-q", "issue/ISSUE-0010-other")
        _set_plan(root, LOW)
        _git(root, "commit", "-qam", "other")
        _git(root, "checkout", "-q", "main")
        r = _checkpoint(root, "test-plan")
        assert r.stdout.startswith("PASS:"), r.stdout

    def test_remote_only_branch_is_compared_via_origin(self, tmp_path):
        root = _repo(tmp_path, HIGH)
        origin = tmp_path / "origin.git"
        _git(tmp_path, "init", "-q", "--bare", str(origin))
        _git(root, "remote", "add", "origin", str(origin))
        _git(root, "checkout", "-q", "-b", "issue/ISSUE-001-thing")
        _set_plan(root, LOW)
        _git(root, "commit", "-qam", "branch plan")
        _git(root, "push", "-q", "origin", "issue/ISSUE-001-thing")
        _git(root, "checkout", "-q", "main")
        _git(root, "branch", "-q", "-D", "issue/ISSUE-001-thing")
        r = _checkpoint(root, "test-plan")
        assert "PASS:" not in r.stdout, r.stdout
        assert "branch `issue/ISSUE-001-thing`" in r.stdout

    def test_an_existing_worktree_is_compared_directly(self, tmp_path):
        root = _repo(tmp_path, HIGH)
        wt = root / ".worktrees" / "issue-ISSUE-001-thing"
        _git(root, "worktree", "add", "-q", str(wt), "-b",
             "issue/ISSUE-001-thing")
        _set_plan(wt, LOW)  # uncommitted in the worktree: still what is read
        r = _checkpoint(root, "test-plan")
        assert "PASS:" not in r.stdout, r.stdout
        assert f"the issue worktree {wt}" in r.stdout


# ------------------------------------------------- readers once a worktree is


def _worktree(root: Path, plan: str | None) -> Path:
    wt = root / ".worktrees" / "issue-ISSUE-001-thing"
    _git(root, "worktree", "add", "-q", str(wt), "-b", "issue/ISSUE-001-thing")
    plan_file = wt / "docs" / "test_plan.md"
    if plan is None:
        if plan_file.exists():
            _git(wt, "rm", "-q", "docs/test_plan.md")
    else:
        _set_plan(wt, plan)
    (wt / "tests").mkdir(exist_ok=True)
    (wt / "tests" / "test_double.py").write_text(
        "def test_doubled_is_twice_as_big():\n    assert 2 * 2 == 4\n",
        encoding="utf-8")
    _git(wt, "add", "-A")
    _git(wt, "commit", "-qm", "work")
    return wt


class TestTestsWrittenSaysWhichCopy:
    def test_worktree_without_a_plan_says_so_and_names_the_other_copy(
            self, tmp_path):
        root = _repo(tmp_path, HIGH, commit_plan=False)
        wt = _worktree(root, None)
        r = _checkpoint(root, "tests-written")
        notes = [l for l in r.stdout.splitlines()
                 if l.startswith("WARN: docs/test_plan.md:")]
        assert len(notes) == 1, r.stdout
        assert "read from the issue worktree" in notes[0]
        assert "the worktree has none" in notes[0]
        assert str(wt / "docs" / "test_plan.md") in notes[0]
        assert str(root / "docs" / "test_plan.md") in notes[0]

    def test_identical_copies_print_no_note(self, tmp_path):
        root = _repo(tmp_path, HIGH)
        _worktree(root, HIGH)
        r = _checkpoint(root, "tests-written")
        assert "docs/test_plan.md:" not in r.stdout, r.stdout


# ---------------------------------------------------------------- test phase


def _run_test_phase(root: Path, wt: Path):
    """`verify_implement_test` with the runner mocked and the plan readers
    REAL: `_repo_root` and the worktree are the fixture's two checkouts."""
    gates = MagicMock(return_value=True)
    proc = subprocess.CompletedProcess([], 0)
    proc.stdout, proc.stderr = "", ""
    with patch.object(vc, "_run", return_value=proc), \
         patch.object(vc, "_repo_root", return_value=root), \
         patch.object(vc, "_find_worktree_path", return_value=str(wt)), \
         patch.object(vc, "_ensure_deps_installed", return_value=True), \
         patch.object(vc, "_detect_test_runners", return_value=(False, False)), \
         patch.object(vc, "_run_verify_gates", gates):
        vc.verify_implement_test("ISSUE-001")
    return gates


class TestTestPhaseReadsTheGatesCopy:
    def test_worktree_HIGH_main_LOW_blocks_and_names_the_worktree_file(
            self, tmp_path, capsys):
        root = _repo(tmp_path, LOW)
        wt = _worktree(root, HIGH)
        gates = _run_test_phase(root, wt)
        out = capsys.readouterr().out
        assert gates.call_args.kwargs == {"blocking": True}
        assert (f"High-risk flows detected in {wt / 'docs' / 'test_plan.md'}"
                f" — gates are BLOCKING") in out

    def test_worktree_LOW_main_HIGH_does_not_block(self, tmp_path, capsys):
        root = _repo(tmp_path, LOW)
        wt = _worktree(root, LOW)
        _set_plan(root, HIGH)  # uncommitted edit in the main checkout
        gates = _run_test_phase(root, wt)
        out = capsys.readouterr().out
        assert gates.call_args.kwargs == {"blocking": False}
        assert "gates are BLOCKING" not in out
        assert "differs and is not read" in out

    def test_worktree_without_a_plan_fails_closed_to_the_main_risk_matrix(
            self, tmp_path, capsys):
        root = _repo(tmp_path, HIGH, commit_plan=False)
        wt = _worktree(root, None)
        gates = _run_test_phase(root, wt)
        out = capsys.readouterr().out
        assert gates.call_args.kwargs == {"blocking": True}
        assert "the worktree has none" in out
        assert (f"High-risk flows detected in "
                f"{root / 'docs' / 'test_plan.md'} — gates are BLOCKING") in out

    def test_identical_copies_keep_the_0_12_0_line(self, tmp_path, capsys):
        root = _repo(tmp_path, HIGH)
        wt = _worktree(root, HIGH)
        gates = _run_test_phase(root, wt)
        out = capsys.readouterr().out
        assert gates.call_args.kwargs == {"blocking": True}
        assert ("  High-risk flows detected in test_plan.md — gates are "
                "BLOCKING\n") in out
        assert "docs/test_plan.md:" not in out


# ------------------------------------------------------------------ kickoff


def test_kickoff_report_lists_the_plan_to_commit_and_does_not_commit():
    for name in ("SKILL.md.tmpl", "SKILL.md"):
        text = (REPO / "skills" / "kickoff" / name).read_text(encoding="utf-8")
        report = text.split("8) Report summary to the user:", 1)[1]
        report = report.split("\n## ", 1)[0]
        assert "**Files to commit before `/implement`**: list " \
               "`docs/test_plan.md`" in report, name
        assert "Do not commit it yourself" in report, name
