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
_OVERRIDES = ("\n## Verify Gates Configuration\n\n### Gate Overrides\n"
              "| Gate | Enabled | Blocking | Notes |\n"
              "|------|---------|----------|-------|\n"
              "| unit | yes | yes | |\n"
              "| integration | {enabled} | yes | |\n")
LOW = _plan("Low")


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(cwd), check=True,
                          capture_output=True, text=True, env=ENV)


def _repo(tmp_path: Path, plan: str | None = None, *,
          commit_plan: bool = True, branch_field: str = "") -> Path:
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
        "- PRD-Ref: none\n- References: none\n"
        f"- Branch: {branch_field}\n- Depends-On: none\n\n"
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
        # ISSUE-162 item 6: the WARN must not imply only the worktree's copy
        # decides the gates (SPEC-158 round 3: High in EITHER copy blocks).
        assert "reads BOTH copies" in r.stdout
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

    def test_recorded_branch_matching_the_disk_PASSES_though_HEAD_differs(
            self, tmp_path):
        root = _repo(tmp_path, LOW, branch_field="issue/ISSUE-001-thing")
        _git(root, "branch", "issue/ISSUE-001-thing")
        _git(root, "checkout", "-q", "issue/ISSUE-001-thing")
        _set_plan(root, HIGH)
        _git(root, "commit", "-qam", "branch plan")
        _git(root, "checkout", "-q", "main")
        _set_plan(root, HIGH)  # uncommitted on main, == the branch's copy
        r = _checkpoint(root, "test-plan")
        assert r.returncode == 0, r.stdout + r.stderr
        assert r.stdout.startswith("PASS:"), r.stdout

    # -- review round 1, finding 3: a stale matching branch must not vouch
    # for the NEW branch /implement may cut from the base.

    def test_stale_branch_with_the_plan_does_not_hide_an_untracked_plan(
            self, tmp_path):
        root = _repo(tmp_path, HIGH)
        _git(root, "branch", "issue/ISSUE-001-old")  # has the plan
        _git(root, "rm", "-q", "docs/test_plan.md")
        _git(root, "commit", "-qm", "drop plan on main")
        _set_plan(root, HIGH)  # untracked on main, == the stale branch's
        r = _checkpoint(root, "test-plan")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "PASS:" not in r.stdout, r.stdout
        assert ("if /implement creates a NEW branch for this issue, it is "
                "cut from `main`'s committed tip") in r.stdout
        assert "not committed on `main`" in r.stdout
        assert "branch `issue/ISSUE-001-old`" not in r.stdout, r.stdout

    def test_recorded_branch_that_does_not_exist_yet_compares_the_base(
            self, tmp_path):
        root = _repo(tmp_path, HIGH, commit_plan=False,
                     branch_field="issue/ISSUE-001-new")
        _git(root, "branch", "issue/ISSUE-001-old")  # unrelated, stale
        r = _checkpoint(root, "test-plan")
        assert "PASS:" not in r.stdout, r.stdout
        assert "not committed on `main`" in r.stdout
        assert "if /implement creates" not in r.stdout, r.stdout
        assert "issue/ISSUE-001-old" not in r.stdout, r.stdout

    # -- finding 4: a detached HEAD compares against `main`, as worktree.sh
    # cuts a new branch from `main` then.

    def test_detached_HEAD_compares_against_main_agreeing(self, tmp_path):
        root = _repo(tmp_path, None)
        _set_plan(root, HIGH)
        _git(root, "add", "-A")
        _git(root, "commit", "-qm", "plan")
        _git(root, "checkout", "-q", "--detach", "HEAD~1")  # no plan here
        _set_plan(root, HIGH)  # == main's committed copy
        r = _checkpoint(root, "test-plan")
        assert r.stdout.startswith("PASS:"), r.stdout

    def test_detached_HEAD_compares_against_main_differing(self, tmp_path):
        root = _repo(tmp_path, LOW)
        _git(root, "checkout", "-q", "--detach")
        _set_plan(root, HIGH)
        r = _checkpoint(root, "test-plan")
        assert "PASS:" not in r.stdout, r.stdout
        assert "committed on `main`" in r.stdout, r.stdout
        assert "`HEAD`" not in r.stdout, r.stdout

    # -- finding 5: bytes, not locale-decoded text.

    def test_non_ascii_plan_on_a_matching_branch_PASSES_under_latin1_locale(
            self, tmp_path):
        korean = HIGH.replace("Login", "로그인")
        root = _repo(tmp_path, korean, branch_field="issue/ISSUE-001-thing")
        _git(root, "branch", "issue/ISSUE-001-thing")
        env = {**ENV, "LC_ALL": "en_US.ISO8859-1", "LANG": "en_US.ISO8859-1",
               "PYTHONUTF8": "0", "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run(
            [sys.executable, str(SCRIPTS / "verify_checkpoint.py"),
             "--skill", "implement", "--phase", "test-plan",
             "--issue", "ISSUE-001"],
            cwd=str(root), capture_output=True, text=True, env=env,
            timeout=180)
        assert r.returncode == 0, r.stdout + r.stderr
        assert r.stdout.startswith("PASS:"), r.stdout

    # -- review round 2, finding 3: blob ids, so eol conversion is not a
    # difference.

    def test_clean_committed_plan_with_crlf_checkout_PASSES(self, tmp_path):
        root = _repo(tmp_path, None)
        (root / ".gitattributes").write_text(
            "docs/test_plan.md text eol=crlf\n", encoding="utf-8")
        _set_plan(root, HIGH)
        _git(root, "add", "-A")
        _git(root, "commit", "-qm", "plan")
        (root / "docs" / "test_plan.md").unlink()
        _git(root, "checkout", "--", "docs/test_plan.md")
        assert b"\r\n" in (root / "docs" / "test_plan.md").read_bytes()
        assert _git(root, "status", "--porcelain").stdout == ""
        r = _checkpoint(root, "test-plan")
        assert r.stdout.startswith("PASS:"), r.stdout

    def test_crlf_checkout_with_a_real_edit_still_WARNS(self, tmp_path):
        root = _repo(tmp_path, None)
        (root / ".gitattributes").write_text(
            "docs/test_plan.md text eol=crlf\n", encoding="utf-8")
        _set_plan(root, LOW)
        _git(root, "add", "-A")
        _git(root, "commit", "-qm", "plan")
        _set_plan(root, HIGH)
        r = _checkpoint(root, "test-plan")
        assert "PASS:" not in r.stdout, r.stdout
        assert "differs from the version committed on `main`" in r.stdout

    # -- finding 4: a failed worktree lookup is a divergence, never FAIL+PASS.

    def test_failed_worktree_lookup_is_a_WARN_not_FAIL_then_PASS(
            self, tmp_path, monkeypatch, capsys):
        root = _repo(tmp_path, HIGH)
        monkeypatch.chdir(root)
        real_run = vc._run

        def run(cmd, *a, **kw):
            if cmd[:3] == ["git", "worktree", "list"]:
                proc = subprocess.CompletedProcess(cmd, 128)
                proc.stdout, proc.stderr = "", "fatal: boom"
                return proc
            return real_run(cmd, *a, **kw)

        with patch.object(vc, "_run", side_effect=run), \
             patch.object(vc, "_repo_root", return_value=root):
            assert vc.verify_implement_test_plan("ISSUE-001") is True
        out = capsys.readouterr().out
        assert "FAIL" not in out, out
        assert "PASS:" not in out, out
        assert "could not list worktrees to compare against (fatal: boom)" \
            in out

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
        # finding 2: the comparison is against the CACHED ref, and says so.
        assert ("compared against the cached `origin/issue/ISSUE-001-thing` "
                "ref, without fetching") in r.stdout
        assert "live remote tip" in r.stdout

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

    def test_main_checkouts_High_still_asks_for_integration_tests(self, tmp_path):
        """The branch's LOW copy does not silence the advisory either."""
        root = _repo(tmp_path, HIGH)
        _worktree(root, LOW)
        r = _checkpoint(root, "tests-written")
        assert "High-risk flows in test_plan.md but no integration tests" in r.stdout, r.stdout

    def test_integration_disabled_in_gate_overrides_drops_the_advice(
            self, tmp_path):
        """ISSUE-193: a plan that turned `integration` off is not told to add
        an `integration/` directory."""
        plan = HIGH + _OVERRIDES.format(enabled="no")
        root = _repo(tmp_path, plan)
        _worktree(root, plan)
        r = _checkpoint(root, "tests-written")
        assert "Consider adding a test file under an `integration/`" not in r.stdout, r.stdout
        assert "but no integration tests found" not in r.stdout, r.stdout
        assert ("`integration` is disabled in docs/test_plan.md's Gate "
                "Overrides") in r.stdout, r.stdout

    def test_integration_enabled_in_gate_overrides_keeps_the_advice(
            self, tmp_path):
        plan = HIGH + _OVERRIDES.format(enabled="yes")
        root = _repo(tmp_path, plan)
        _worktree(root, plan)
        r = _checkpoint(root, "tests-written")
        assert "High-risk flows in test_plan.md but no integration tests found" in r.stdout, r.stdout
        assert "Consider adding a test file under an `integration/`" in r.stdout, r.stdout
        assert "is disabled in docs/test_plan.md's Gate Overrides" not in r.stdout

    def test_unreadable_gate_config_keeps_the_advice(self, tmp_path, monkeypatch,
                                                     capsys):
        """Through the real tests-written entry point, in process so the
        parse can be made to fail (PR #246 review)."""
        plan = HIGH + _OVERRIDES.format(enabled="no")
        root = _repo(tmp_path, plan)
        _worktree(root, plan)
        monkeypatch.chdir(root)
        import verify_gates
        with patch.object(verify_gates, "read_gate_config",
                          side_effect=OSError("boom")):
            vc.verify_implement_tests_written("ISSUE-001")
        out = capsys.readouterr().out
        assert "High-risk flows in test_plan.md but no integration tests found" in out, out
        assert "is disabled in docs/test_plan.md's Gate Overrides" not in out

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

    def test_a_branch_cannot_lower_the_main_checkouts_risk(self, tmp_path, capsys):
        """Review round 3: the worktree's copy says LOW, the main checkout's
        HIGH. Taking the worktree's alone let a branch switch its own blocking
        gates to non-blocking by editing its plan."""
        root = _repo(tmp_path, HIGH)
        wt = _worktree(root, LOW)
        gates = _run_test_phase(root, wt)
        out = capsys.readouterr().out
        assert gates.call_args.kwargs == {"blocking": True}
        assert (f"High-risk flows detected in {root / 'docs' / 'test_plan.md'}"
                f" — gates are BLOCKING") in out
        assert "a branch cannot lower the risk" in out

    def test_differing_copies_with_no_High_in_either_do_not_block(
            self, tmp_path, capsys):
        root = _repo(tmp_path, LOW)
        wt = _worktree(root, LOW.replace("| Login |", "| Checkout Flow |"))
        gates = _run_test_phase(root, wt)
        out = capsys.readouterr().out
        assert gates.call_args.kwargs == {"blocking": False}
        assert "gates are BLOCKING" not in out
        assert "the worktree's copy differs" in out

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

    def test_worktree_copy_without_risk_rows_fails_closed_to_main(
            self, tmp_path, capsys):
        """Review round 1, finding 1: a copy with no Risk Matrix rows cannot
        turn the main checkout's High into non-blocking gates."""
        root = _repo(tmp_path, HIGH)
        wt = _worktree(root, "# Test Plan\n\n## Risk Matrix\n\n"
                             "| Flow | Likelihood | Impact | Risk | "
                             "Coverage Level |\n|---|---|---|---|---|\n")
        gates = _run_test_phase(root, wt)
        out = capsys.readouterr().out
        assert gates.call_args.kwargs == {"blocking": True}
        assert (f"High-risk flows detected in "
                f"{root / 'docs' / 'test_plan.md'} — gates are BLOCKING") in out

    def test_rows_of_ANOTHER_table_do_not_count_as_risk_rows(
            self, tmp_path, capsys):
        """Review round 2, finding 1: the template's 6-column Test Cases table
        matched the 5-cell row shape, so an empty Risk Matrix plus filled
        Test Cases defeated the fail-closed fallback."""
        root = _repo(tmp_path, HIGH)
        wt = _worktree(root, (
            "# Test Plan\n\n## Risk Matrix\n"
            "| Flow | Likelihood | Impact | Risk | Coverage Level |\n"
            "|------|-----------|--------|------|----------------|\n\n"
            "## Critical Flows (ordered by risk)\n\n### Flow: Login\n\n"
            "#### Test Cases\n"
            "| ID | Platform | Precondition | Action | Expected Result | Type |\n"
            "|----|----------|-------------|--------|-----------------|------|\n"
            "| TC-1 | web | none | log in | home | e2e |\n"))
        gates = _run_test_phase(root, wt)
        out = capsys.readouterr().out
        assert gates.call_args.kwargs == {"blocking": True}

    def test_both_copies_with_High_name_both_files(self, tmp_path, capsys):
        root = _repo(tmp_path, HIGH)
        wt = _worktree(root, HIGH.replace("| Login |", "| Signup |"))
        _run_test_phase(root, wt)
        out = capsys.readouterr().out
        assert (f"High-risk flows detected in {wt / 'docs' / 'test_plan.md'} and "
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
