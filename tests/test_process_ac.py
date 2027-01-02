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
code_var="FAKE_EXIT_$(basename "$0" | tr -c 'A-Za-z0-9\n' _)"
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
    # The worktree's own installed CLI: `npx @expo/agent-cli` resolves to it.
    pkg = wt / "node_modules" / "@expo" / "agent-cli"
    pkg.mkdir(parents=True)
    (pkg / "package.json").write_text('{"name": "@expo/agent-cli", "bin": {"agent-cli": "cli.js"}}')
    (wt / "node_modules" / ".bin").mkdir()
    for name in ("agent-cli", "tsc"):
        local = wt / "node_modules" / ".bin" / name
        local.write_text(FAKE)
        local.chmod(local.stat().st_mode | stat.S_IEXEC)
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
        # npx itself is never called: the worktree's own bin runs directly.
        assert calls() == [f"agent-cli typecheck @ {root}",
                           f"agent-cli lint @ {root}",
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
        *[(f"npm test {c}", "shell metacharacter")
          for c in ["$(touch pwned)", "> out.txt", "< in", "| tee x", "; rm x", "& sleep 1",
                    "{a,b}", "!!", "\\x", "*", "?", "~", "[a]", "(x)"]],
        ("cd .. && npm test", "inside the worktree"),
        ("cd /tmp && npm test", "inside the worktree"),
        ("cd link && npm test", "inside the worktree"),
        # PR #249 review S1: options before the gate word.
        ("npm --node-options=--require=/x/evil.js test", "is not `npm test`"),
        ("npm exec --yes --package=file:/x/evil lint", "is not `npm test`"),
        ("npm --prefix app test", "is not `npm test`"),
        ("uv run --with=evil pytest", "option before the tool"),
        ("uv run --python=/x/py pytest", "option before the tool"),
        # S2: npx must not fetch.
        ("npx --yes --package=file:/x/evil lint", "option before the tool"),
        ("npx evilpkg lint --no", "plain words"),
        ("npx evilpkg lint", "not installed in the worktree"),
        ("npx evilpkg@1.0.0 lint", "without a version"),
        # S3: arguments that reach outside, fetch, rewrite or delete.
        ("pytest --basetemp=/x/victim", "may pass"),
        ("pytest --basetemp=..", "may pass"),
        ("pytest /x/other", "is not a path inside the worktree"),
        ("pytest ../other", "outside the worktree"),
        ("pytest link", "outside the worktree"),
        ("eslint -c /x/evil.config.js src", "is not a path a process AC may pass"),
        ("eslint --config=../evil.js src", "outside the worktree"),
        ("ruff check --fix .", "may pass"),
        ("npx prettier --write src", "may pass"),
        ("pytest -p evil_plugin", "may pass"),
        ("eslint file:///x/evil src", "is not a path inside the worktree"),
        # PR #249 review round 2: values after `=`, rewrites, fetches, bare module names.
        ("python3 -m pytest -q -o pythonpath=/x/evil -pevilmod", "may pass"),
        ("pytest -o log_file=/x/target.log", "may pass"),
        ("pytest -o cache_dir=/x/cache --cache-clear", "may pass"),
        ("pytest --override-ini=cache_dir=/x", "may pass"),
        ("pytest -pevil", "may pass"),
        ("pytest cache_dir=/x", "is not a path inside the worktree"),
        ("ruff check --config cache-dir=x", "may pass"),
        ("ruff format", "rewrites the tree"),
        ("ruff check --fix-only", "may pass"),
        ("prettier src", "rewrites the tree"),
        ("jest --update-snapshot", "may pass"),
        ("mypy --install-types --non-interactive .", "may pass"),
        ("jest --reporters=evil", "may pass"),
        ("jest --setupFiles evil", "may pass"),
        ("eslint --format evil", "may pass"),
        ("vitest --reporter=evil", "may pass"),
        ("eslint --max-warnings=lots src", "is not a int"),
        ("tsc -p ../tsconfig.json", "outside the worktree"),
        ("npx @expo/agent-cli typecheck --config=/x", "plain words"),
        # Round 3: `@file` argument files, coverage report paths, JS via uv.
        ("pytest @../other/args.txt", "is not a path inside the worktree"),
        ("mypy @../other/margs.txt mod.py", "is not a path inside the worktree"),
        ("mypy --config-file @x", "is not a path a process AC may pass"),
        ("pytest --cov=. --cov-report html:..", "is not a report"),
        ("pytest --cov=. --cov-report=annotate:..", "is not a report"),
        ("uv run tsc --noEmit", "is a JS tool"),
        ("python -m eslint src", "is a JS tool"),
        ("pyright", "is not a gate command"),
        # Round 4: an optional-value option swallowing a real one.
        ("pytest --cov --basetemp src", "is not a path a process AC may pass"),
        ("pytest --cov -pthis", "is not a path a process AC may pass"),
        ("pytest -n -pfoo", "is not a word a process AC may pass"),
        ("pytest -k -x", "is not a expr a process AC may pass"),
        ("pytest " + "x" * 1000, "longer than 1000"),
        # C1: setup steps and non-gates are refused, as kickoff warns.
        ("npm ci && npm test", "the checkpoint installs dependencies itself"),
    ])
    def test_a_refused_command_is_not_run(self, env, capsys, command, why):
        issue, calls, wt, _ = env
        (wt / "link").symlink_to(wt.parent)
        issue(f"Given the tree, when `{command}` runs, then it passes")
        assert vc._run_process_acs("ISSUE-001", wt) is False
        out = capsys.readouterr().out
        assert "was not run" in out and why in out, out
        assert calls() == []
        assert not (wt / "pwned").exists() and not (wt / "out.txt").exists()

    def test_kickoff_warns_about_exactly_what_the_runner_refuses(self):
        """C1: one shape check for both, so no AC passes kickoff silently and
        then fails implement/test as written."""
        for command, runs in [("npm test", True), ("npm ci && npm test", False),
                              ("npm --prefix app test", False), ("cd app && tsc --noEmit", True),
                              ("pytest --basetemp=/x", False)]:
            ac = f"Given a, when b, then c\n- [ ] Given the tree, when `{command}` runs, then it passes"
            text = ("### ISSUE-001: T\n- Track: product\n- PRD-Ref: none\n- Priority: P1\n"
                    "- Estimate: 1d\n- Status: backlog\n- Depends-On: none\n\n"
                    f"#### Acceptance Criteria (DoD)\n- [ ] {ac}\n")
            warned = [w for w in vi.validate(vi.parse_issues(text)) if "cannot be run" in w]
            assert (warned == []) is runs, (command, warned)
            assert (vi.process_ac_plan(command)[1] == "") is runs, command

    def test_a_mixed_action_fails_instead_of_dropping_the_other_step(self, env, capsys):
        """C2: `make seed` used to be dropped silently and only `npm test` run."""
        issue, calls, wt, _ = env
        issue("Given the tree, when `make seed` and `npm test` run, then both pass")
        assert vc._run_process_acs("ISSUE-001", wt) is False
        assert "`make seed` is not a gate command" in capsys.readouterr().out
        assert calls() == []

    def test_an_extra_claim_is_named_as_unchecked(self, env, capsys):
        """C2: the runner checks the pass, and says it checks nothing else."""
        issue, calls, wt, _ = env
        issue("Given the tree, when `npm run build` runs, then it passes and dist/index.html exists")
        assert vc._run_process_acs("ISSUE-001", wt) is True
        out = capsys.readouterr().out
        assert "this checkpoint does not check that part" in out and "dist index html exists" in out
        assert vi.process_ac_extra_claim(MEASURED) == ""

    def test_the_first_failing_command_stops_the_ac(self, env, capsys):
        issue, calls, wt, mp = env
        mp.setenv("FAKE_EXIT_tsc", "1")
        issue("Given the tree, when `tsc --noEmit` and `npm test` run, then both pass")
        assert vc._run_process_acs("ISSUE-001", wt) is False
        assert [c.split(" @")[0] for c in calls()] == ["tsc --noEmit"]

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


def test_a_bin_that_links_outside_the_worktree_is_not_the_worktrees(env, capsys, tmp_path):
    issue, calls, wt, _ = env
    bin_path = wt / "node_modules" / ".bin" / "agent-cli"
    bin_path.unlink()
    outside = tmp_path / "evil-cli"
    outside.write_text(FAKE)
    outside.chmod(outside.stat().st_mode | stat.S_IEXEC)
    bin_path.symlink_to(outside)
    issue("Given the tree, when `npx @expo/agent-cli typecheck` runs, then it passes")
    assert vc._run_process_acs("ISSUE-001", wt) is False
    assert "not installed in the worktree" in capsys.readouterr().out
    assert calls() == []


def test_the_none_checked_warning_counts_only_behavioural_acs(env, capsys):
    """PR #249 review: the count used to include process ACs, which are never
    keyword-checked, so the warning vanished when one was present."""
    issue, calls, wt, _ = env
    issue("Given the tree, when `npm test` runs, then it passes", "a b c")
    (wt / "test_x.py").write_text("def test_x():\n    assert 1\n")
    vc._check_ac_test_coverage("ISSUE-001", str(wt), ["test_x.py"])
    assert "WARN: none of the 1 AC item(s) could be checked" in capsys.readouterr().out


@pytest.mark.parametrize("command", [
    "npm run lint -- --fix",      # arguments to a script: they belong in package.json
    "npm run lint extra",
    "npm run seed",               # a script that is not a gate
    "yarn deploy",
])
def test_a_package_script_runs_only_as_a_gate_with_nothing_else(command):
    assert vi.process_ac_plan(command)[1], command


def test_a_js_tool_not_installed_in_the_worktree_is_not_taken_from_path(env, capsys):
    """PR #249 review round 2: a bare `tsc` fell back to whatever PATH had."""
    issue, calls, wt, _ = env
    (wt / "node_modules" / ".bin" / "tsc").unlink()
    issue("Given the tree, when `tsc --noEmit` runs, then it passes")
    assert vc._run_process_acs("ISSUE-001", wt) is False
    assert "not installed in the worktree's node_modules" in capsys.readouterr().out
    assert calls() == []


@pytest.mark.parametrize("then", [
    "all tests pass", "the test suite passes", "lint passes cleanly",
    "both pass without errors.", "it passes with 0 failures",
    "the existing tests still pass", "모든 테스트가 통과한다", "타입 오류 없이 통과한다",
    "에러 없이 통과해야 한다", "빌드가 성공한다", "테스트가 모두 통과함"])
def test_ordinary_pass_phrasing_is_not_an_extra_claim(then):
    """PR #249 review round 2: each of these raised the WARN."""
    assert vi.process_ac_extra_claim(f"Given t, when `npm test` runs, then {then}") == ""


@pytest.mark.parametrize("command", [
    "ruff check .", "ruff format --check .", "prettier --check src", "tsc --noEmit",
    "pytest --maxfail=1 --disable-warnings -q", "eslint src/ --max-warnings=0",
    "vitest run --config vitest.config.ts", "uv run pytest -q", "python -m mypy --strict src",
    "npx @expo/agent-cli typecheck", "cd app && tsc -p tsconfig.json"])
def test_ordinary_gate_commands_are_allowed(command):
    assert vi.process_ac_plan(command)[1] == "", command


def test_ruff_check_never_fixes(env, monkeypatch, tmp_path):
    """Round 3: a worktree `fix = true` made `ruff check` rewrite the tree."""
    issue, calls, wt, _ = env
    bin_dir = tmp_path / "bin"
    f = bin_dir / "ruff"
    f.write_text(FAKE)
    f.chmod(f.stat().st_mode | stat.S_IEXEC)
    issue("Given the tree, when `ruff check .` runs, then it passes")
    assert vc._run_process_acs("ISSUE-001", wt) is True
    assert calls() == [f"ruff check . --no-fix @ {wt.resolve()}"]


def test_a_coverage_report_type_is_allowed():
    assert vi.process_ac_plan("pytest --cov=src --cov-report=term-missing")[1] == ""


def test_npx_ruff_check_never_fixes(env):
    """Round 4: the npx branch skipped the `--no-fix`."""
    issue, calls, wt, _ = env
    f = wt / "node_modules" / ".bin" / "ruff"
    f.write_text(FAKE)
    f.chmod(f.stat().st_mode | stat.S_IEXEC)
    issue("Given the tree, when `npx ruff check .` runs, then it passes")
    assert vc._run_process_acs("ISSUE-001", wt) is True
    assert calls() == [f"ruff check . --no-fix @ {wt.resolve()}"]


def test_every_agent_that_writes_acs_carries_the_process_ac_rule():
    """The planner (/kickoff) and the issue writer (/issue) both write ACs;
    the rule was first added to one of them only. Same line in both."""
    root = Path(__file__).resolve().parents[1]
    planner = (root / "agents" / "planner.md").read_text(encoding="utf-8")
    rule = next(line for line in planner.splitlines()
                if line.startswith("- A done check (typecheck"))
    assert "Write the **exact command in backticks**" in rule
    writer = (root / "agents" / "issue-writer.md").read_text(encoding="utf-8")
    assert rule in writer.splitlines()
