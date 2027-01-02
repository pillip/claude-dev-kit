"""ISSUE-196: a process AC is satisfied by running its command.

Real subprocesses: `npm`, `npx` and `tsc` are fake executables on PATH that
log their argv and their cwd, and exit with the code their env asks for.
"""
from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import validate_issues as vi  # noqa: E402
import verify_checkpoint as vc  # noqa: E402

FAKE = """#!/bin/sh
echo "$(basename "$0") $* @ $(pwd)" >> "$FAKE_LOG"
code_var="FAKE_EXIT_$(basename "$0")"
eval "code=\\${$code_var:-0}"
exit "$code"
"""


@pytest.fixture()
def env(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("npm", "npx", "tsc"):
        f = bin_dir / name
        f.write_text(FAKE)
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "calls.log"
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LOG", str(log))
    wt = tmp_path / "wt"
    (wt / "app").mkdir(parents=True)
    monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)

    def issue(*acs: str) -> None:
        body = "".join(f"- [ ] {a}\n" for a in acs)
        (tmp_path / "issues.md").write_text(
            "### ISSUE-001: T\n- Status: doing\n\n#### Acceptance Criteria (DoD)\n" + body)

    def calls() -> list[str]:
        return log.read_text().splitlines() if log.exists() else []

    return issue, calls, wt, monkeypatch


MEASURED = ("Given the finished working tree, when `npx @expo/agent-cli typecheck`, "
            "`npx @expo/agent-cli lint`, `npm test` are run, then all three pass")


class TestTheOracle:
    def test_commands_are_read_from_the_action_in_order(self):
        assert vi.process_ac_commands(MEASURED) == [
            "npx @expo/agent-cli typecheck", "npx @expo/agent-cli lint", "npm test"]

    def test_a_gate_in_words_only_has_no_command(self):
        assert vi.process_ac_commands(
            "Given the tree, when typecheck, lint and test are run, then all three pass") == []

    def test_a_behavioural_ac_is_not_a_process_ac(self):
        assert vi.process_ac_commands(
            "Given a user, when they click save, then data is persisted") is None


class TestRunProcessAcs:
    def test_every_command_runs_and_passes(self, env, capsys):
        issue, calls, wt, _ = env
        issue(MEASURED)
        assert vc._run_process_acs("ISSUE-001", wt) is True
        root = wt.resolve()
        assert calls() == [f"npx --no @expo/agent-cli typecheck @ {root}",
                           f"npx --no @expo/agent-cli lint @ {root}",
                           f"npm test @ {root}"]
        out = capsys.readouterr().out
        assert out.count("PASS: process AC command") == 3

    def test_a_failing_command_fails_naming_it_and_its_exit_code(self, env, capsys):
        issue, calls, wt, mp = env
        mp.setenv("FAKE_EXIT_npm", "3")
        issue(MEASURED)
        assert vc._run_process_acs("ISSUE-001", wt) is False
        assert "FAIL: process AC command `npm test` exited 3" in capsys.readouterr().out

    def test_a_chain_stops_at_the_first_failure_and_cd_moves_the_cwd(self, env):
        issue, calls, wt, mp = env
        mp.setenv("FAKE_EXIT_tsc", "2")
        issue("Given the tree, when `cd app && tsc --noEmit && npm test` runs, then it passes")
        assert vc._run_process_acs("ISSUE-001", wt) is False
        assert calls() == [f"tsc --noEmit @ {(wt / 'app').resolve()}"]

    def test_an_unquoted_process_ac_fails_with_the_fix(self, env, capsys):
        issue, calls, wt, _ = env
        issue("Given the tree, when typecheck, lint and test are run, then all three pass")
        assert vc._run_process_acs("ISSUE-001", wt) is False
        out = capsys.readouterr().out
        assert "process AC names no command to run" in out
        assert "exact command in backticks" in out
        assert calls() == []

    @pytest.mark.parametrize("command,why", [
        ("npm test $(touch pwned)", "shell metacharacter"),
        ("npm test > out.txt", "shell metacharacter"),
        ("npm test | tee x", "shell metacharacter"),
        ("npm test; rm -rf x", "shell metacharacter"),
        ("npm test & sleep 1", "shell metacharacter"),
        ("cd .. && npm test", "inside the worktree"),
        ("cd /tmp && npm test", "inside the worktree"),
    ])
    def test_a_refused_command_is_not_run(self, env, capsys, command, why):
        issue, calls, wt, _ = env
        issue(f"Given the tree, when `{command}` runs, then it passes")
        assert vc._run_process_acs("ISSUE-001", wt) is False
        out = capsys.readouterr().out
        assert "was not run" in out and why in out, out
        assert calls() == []
        assert not (wt / "pwned").exists() and not (wt / "out.txt").exists()

    def test_a_chain_part_that_is_not_a_gate_is_refused(self, env, capsys):
        issue, calls, wt, _ = env
        issue("Given the tree, when `npm test && curl example.com` runs, then it passes")
        assert vc._run_process_acs("ISSUE-001", wt) is False
        assert "is not a gate command" in capsys.readouterr().out
        assert calls() == []

    def test_no_process_ac_is_a_pass_that_runs_nothing(self, env):
        issue, calls, wt, _ = env
        issue("Given a user, when they click save, then data is persisted")
        assert vc._run_process_acs("ISSUE-001", wt) is True
        assert calls() == []

    def test_the_timeout_knob_is_the_test_phase_one(self, env, capsys):
        issue, calls, wt, mp = env
        issue("Given the tree, when `npm test` runs, then it passes")
        seen = {}
        real = vc._run

        def spy(cmd, timeout=30, **kw):
            seen["timeout"] = timeout
            return real(cmd, timeout=timeout, **kw)

        mp.setattr(vc, "_run", spy)
        mp.setenv("KIT_CHECKPOINT_TEST_TIMEOUT", "77")
        assert vc._run_process_acs("ISSUE-001", wt) is True
        assert seen["timeout"] == 77


class TestTestsWrittenDoesNotKeywordMatchThem:
    def test_a_process_ac_is_listed_not_matched(self, env, capsys):
        issue, calls, wt, _ = env
        issue(MEASURED, "Given a number, when doubled, then it is twice as big")
        (wt / "test_double.py").write_text("def test_doubled_twice(): assert 2 * 2 == 4\n")
        failed = vc._check_ac_test_coverage("ISSUE-001", str(wt), ["test_double.py"])
        out = capsys.readouterr().out
        assert failed is False, out
        assert "NOTE: 1 process AC item(s) are not matched against the tests" in out
        assert "have no corresponding test coverage" not in out
        assert calls() == []

    def test_without_the_skip_the_measured_ac_blocks(self, env, capsys, monkeypatch):
        """The control: the same input blocked before ISSUE-196."""
        issue, _, wt, _ = env
        issue(MEASURED)
        (wt / "test_double.py").write_text("def test_doubled_twice(): assert 2 * 2 == 4\n")
        # The module verify_checkpoint will import at CALL time: another test
        # may have re-imported `validate_issues`, so the one bound above can be
        # a stale object (seen in the full-suite run).
        import importlib
        live = importlib.import_module("validate_issues")
        monkeypatch.setattr(live, "process_ac_commands", lambda ac: None)
        assert vc._check_ac_test_coverage("ISSUE-001", str(wt), ["test_double.py"]) is True


class TestTheWarningAndThePlanner:
    def test_the_warning_fires_only_without_a_command(self):
        def warnings(ac):
            text = ("### ISSUE-001: T\n- Track: product\n- PRD-Ref: none\n- Priority: P1\n"
                    "- Estimate: 1d\n- Status: backlog\n- Depends-On: none\n\n"
                    "#### Acceptance Criteria (DoD)\n"
                    "- [ ] Given a, when b, then c\n"
                    f"- [ ] {ac}\n")
            return [w for w in vi.validate(vi.parse_issues(text)) if "gate" in w]
        assert warnings(MEASURED) == []
        words = warnings("Given the tree, when typecheck and lint are run, then both pass")
        assert len(words) == 1 and "names no command" in words[0]

    def test_no_text_moves_a_gate_command_out_of_the_ac_list(self):
        root = Path(__file__).resolve().parents[1]
        planner = (root / "agents" / "planner.md").read_text(encoding="utf-8")
        assert "are **not** acceptance criteria" not in planner
        assert "Put such a done check as a bullet under `#### Tests`" not in planner
        assert "Write the **exact command in backticks**" in planner


class TestImplementTestRunsThem:
    """Through `verify_implement_test`: the runner plumbing is stubbed, the
    process-AC run is real."""

    @pytest.fixture()
    def stubbed(self, env, monkeypatch):
        issue, calls, wt, _ = env
        monkeypatch.setattr(vc, "_find_worktree_path", lambda _i: str(wt))
        monkeypatch.setattr(vc, "_install_failures", lambda *_a: set())
        monkeypatch.setattr(vc, "_detect_test_runners", lambda _w: (False, True))
        monkeypatch.setattr(vc, "_report_parent_node_modules_escapes", lambda _w: None)
        monkeypatch.setattr(vc, "_plan_risk_decision", lambda _w: (False, [], []))
        monkeypatch.setattr(vc, "_risk_vocabulary_warning", lambda _r: [])
        monkeypatch.setattr(vc, "_run_verify_gates", lambda *_a, **_k: True)
        self.suite_ok = True
        monkeypatch.setattr(vc, "_run_js_tests_in_worktree", lambda _c: self.suite_ok)
        return issue, calls

    def test_a_failing_process_ac_fails_the_checkpoint(self, stubbed, monkeypatch):
        issue, calls = stubbed
        monkeypatch.setenv("FAKE_EXIT_npm", "1")
        issue("Given the tree, when `npm test` runs, then it passes")
        assert vc.verify_implement_test("ISSUE-001") is False
        assert len(calls()) == 1

    def test_a_passing_process_ac_passes_the_checkpoint(self, stubbed):
        issue, calls = stubbed
        issue("Given the tree, when `npm test` runs, then it passes")
        assert vc.verify_implement_test("ISSUE-001") is True
        assert len(calls()) == 1

    def test_a_failing_suite_stops_before_the_process_acs(self, stubbed):
        issue, calls = stubbed
        self.suite_ok = False
        issue("Given the tree, when `npm test` runs, then it passes")
        assert vc.verify_implement_test("ISSUE-001") is False
        assert calls() == []


def test_the_implement_skill_tells_the_agent_not_to_move_the_ac():
    root = Path(__file__).resolve().parents[1]
    for rel in ("skills/implement/SKILL.md.tmpl", "skills/implement/SKILL.md"):
        text = (root / rel).read_text(encoding="utf-8")
        i = text.index("**Process ACs**")
        assert i < text.index("--skill implement --phase test --issue"), rel
        assert "never move the AC out of the\n   list to get past it" in text, rel
