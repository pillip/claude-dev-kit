"""Unit tests for scripts/validate_issues.py."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import validate_issues as vi
from scripts.validate_issues import parse_issues, validate, validate_errors


def _make_issue(
    num: str = "001",
    title: str = "Do something",
    estimate: str = "1d",
    prd_ref: str = "FR-001",
    depends_on: str = "none",
    ac_items: list[str] | None = None,
    status: str = "backlog",
    spec_required: str | None = None,
    spec: str | None = None,
) -> str:
    """Build a minimal issue markdown block.

    spec_required / spec: if not None, the corresponding metadata field is emitted.
    """
    if ac_items is None:
        ac_items = [
            "Given a user is logged in, when they click save, then data is persisted",
            "Given a user is logged out, when they click save, then an error is shown",
        ]
    ac_lines = "\n".join(f"- [ ] {ac}" for ac in ac_items)
    spec_meta = ""
    if spec_required is not None:
        spec_meta += f"- Spec-Required: {spec_required}\n"
    if spec is not None:
        spec_meta += f"- Spec: {spec}\n"
    return f"""### ISSUE-{num}: {title}
- Track: product
- PRD-Ref: {prd_ref}
- Priority: P1
- Estimate: {estimate}
- Status: {status}
{spec_meta}- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: {depends_on}

#### Goal
Something is done.

#### Scope (In/Out)
- In: deliverable
- Out: nothing

#### Acceptance Criteria (DoD)
{ac_lines}

#### Implementation Notes
Some notes.

#### Tests
- [ ] Test case 1

#### Rollback
Revert the commit.
"""


class TestParseIssues:
    def test_parses_single_issue(self):
        text = _make_issue()
        issues = parse_issues(text)
        assert len(issues) == 1
        assert issues[0]["id"] == "ISSUE-001"
        assert issues[0]["num"] == "001"
        assert issues[0]["estimate"] == "1d"
        assert len(issues[0]["ac_items"]) == 2

    def test_parses_multiple_issues(self):
        text = _make_issue(num="001") + "\n" + _make_issue(num="002")
        issues = parse_issues(text)
        assert len(issues) == 2
        assert issues[0]["id"] == "ISSUE-001"
        assert issues[1]["id"] == "ISSUE-002"

    def test_parses_empty_text(self):
        assert parse_issues("") == []
        assert parse_issues("# Just a header\nSome text.") == []


class TestValidate:
    def test_valid_issue_no_warnings(self):
        text = _make_issue()
        issues = parse_issues(text)
        warnings = validate(issues)
        assert warnings == []

    def test_invalid_estimate(self):
        text = _make_issue(estimate="3d")
        issues = parse_issues(text)
        warnings = validate(issues)
        assert any("invalid estimate" in w for w in warnings)

    def test_too_few_ac(self):
        text = _make_issue(
            ac_items=["Given x, when y, then z"],
        )
        issues = parse_issues(text)
        warnings = validate(issues)
        assert any("only 1 AC" in w for w in warnings)

    def test_ac_not_gwt_format(self):
        text = _make_issue(
            ac_items=[
                "The button should be blue",
                "Users can log in",
            ],
        )
        issues = parse_issues(text)
        warnings = validate(issues)
        gwt_warnings = [w for w in warnings if "Given/When/Then" in w]
        assert len(gwt_warnings) == 2

    def test_empty_prd_ref(self):
        text = _make_issue(prd_ref="")
        issues = parse_issues(text)
        warnings = validate(issues)
        assert any("PRD-Ref is empty" in w for w in warnings)

    def test_empty_depends_on(self):
        text = _make_issue(depends_on="")
        issues = parse_issues(text)
        warnings = validate(issues)
        assert any("Depends-On is empty" in w for w in warnings)

    def test_duplicate_issue_numbers(self):
        text = _make_issue(num="001") + "\n" + _make_issue(num="001", title="Other task")
        issues = parse_issues(text)
        # An ERROR since SPEC-138, so it is not also a warning.
        assert not any("duplicate number" in w for w in validate(issues))
        assert validate_errors(issues, Path(".")) == [
            "ISSUE-001: duplicate number (also used by ISSUE-001)"]

    def test_depends_on_none_is_valid(self):
        text = _make_issue(depends_on="none")
        issues = parse_issues(text)
        warnings = validate(issues)
        assert warnings == []

    def test_multiple_violations_reported(self):
        text = _make_issue(estimate="5d", prd_ref="", depends_on="", ac_items=["bad ac"])
        issues = parse_issues(text)
        warnings = validate(issues)
        # invalid estimate, too few AC, bad AC format, empty PRD-Ref, empty Depends-On
        assert len(warnings) == 5


class TestSpecRequired:
    def test_no_warning_when_spec_required_false(self):
        text = _make_issue(spec_required="false", status="done")
        issues = parse_issues(text)
        warnings = validate(issues)
        assert not any("Spec-Required" in w for w in warnings)

    def test_no_warning_when_status_backlog(self):
        # Even with Spec-Required=true, backlog status does not enforce.
        text = _make_issue(spec_required="true", status="backlog", spec="none")
        issues = parse_issues(text)
        warnings = validate(issues)
        assert not any("Spec-Required" in w for w in warnings)

    def test_warns_when_doing_and_spec_none(self):
        text = _make_issue(spec_required="true", status="doing", spec="none")
        issues = parse_issues(text)
        warnings = validate(issues)
        assert any("Spec-Required" in w and "ISSUE-001" in w for w in warnings)

    @pytest.mark.parametrize("spec", ["", "none", "docs/specs/SPEC-404.md", None])
    def test_done_without_a_spec_is_an_error_not_a_warning(self, tmp_path, spec):
        """ISSUE-006's criterion, met by SPEC-138."""
        issues = parse_issues(_make_issue(spec_required="true", status="done", spec=spec))
        assert not any("Spec-Required" in w for w in validate(issues, tmp_path))
        errors = validate_errors(issues, tmp_path)
        assert len(errors) == 1 and errors[0].startswith(
            "ISSUE-001: Spec-Required=true and Status=done, but Spec: "), errors

    @pytest.mark.parametrize("status", ["doing", "waiting"])
    def test_a_spec_not_yet_written_stays_a_warning(self, tmp_path, status):
        """The SPEC is written on the branch after the status moves: an
        error here would stop the flow that writes it."""
        issues = parse_issues(_make_issue(spec_required="true", status=status, spec="none"))
        assert any("Spec-Required" in w for w in validate(issues, tmp_path))
        assert validate_errors(issues, tmp_path) == []

    @pytest.mark.parametrize("status,required", [
        ("backlog", "true"), ("todo", "true"), ("drop", "true"), ("done", "false")])
    def test_other_statuses_are_neither(self, tmp_path, status, required):
        issues = parse_issues(_make_issue(spec_required=required, status=status, spec="none"))
        assert not any("Spec-Required" in w for w in validate(issues, tmp_path))
        assert validate_errors(issues, tmp_path) == []

    def test_warns_when_waiting_and_spec_missing_file(self, tmp_path: Path):
        # File path is given but does not exist on disk.
        text = _make_issue(
            spec_required="true",
            status="waiting",
            spec="docs/specs/SPEC-001.md",
        )
        issues = parse_issues(text)
        warnings = validate(issues, issues_md_dir=tmp_path)
        assert any("Spec-Required" in w and "missing or unreadable" in w for w in warnings)

    def test_passes_when_spec_file_exists(self, tmp_path: Path):
        specs_dir = tmp_path / "docs" / "specs"
        specs_dir.mkdir(parents=True)
        (specs_dir / "SPEC-001.md").write_text("# SPEC-001\n", encoding="utf-8")
        text = _make_issue(
            spec_required="true",
            status="done",
            spec="docs/specs/SPEC-001.md",
        )
        issues = parse_issues(text)
        warnings = validate(issues, issues_md_dir=tmp_path)
        assert not any("Spec-Required" in w for w in warnings)


class TestSectionStylePrdRef:
    """ISSUE-132 — a `PRD-Ref` of the form `<file>.md#<anchor>` is an ERROR when
    it does not resolve to exactly one heading.

    An error, not a warning, because `/implement` quotes the named section to a
    developer as AUTHORITATIVE: a ref that cannot be quoted has nothing to put
    in its place, and a paraphrase of a derived doc is what the whole feature
    exists to stop being the only channel.

    The narrowness matters as much as the check. Every other violation in this
    file stays a warning — promoting them would fail this repository's own
    `issues.md` immediately (the script prints the count on every run), and
    blocking correct work
    is the direction the repo's rule never licenses.
    """

    def _prd(self, tmp_path: Path, body: str = None) -> None:
        (tmp_path / "PRD.md").write_text(
            body if body is not None else
            "# Product\n\n## 5. Checkout\n\nBody.\n\n## 6. Settings\n\nMore.\n",
            encoding="utf-8")

    def test_a_resolving_ref_is_not_an_error(self, tmp_path: Path):
        self._prd(tmp_path)
        issues = parse_issues(_make_issue(prd_ref="PRD.md#5-checkout"))
        assert validate_errors(issues, tmp_path) == []

    @pytest.mark.parametrize("ref,needle", [
        ("PRD.md#nope", "no heading matches"),
        ("missing.md#5-checkout", "cannot read"),
    ])
    def test_a_non_resolving_ref_is_an_error_naming_issue_and_ref(
        self, tmp_path: Path, ref: str, needle: str
    ):
        self._prd(tmp_path)
        issues = parse_issues(_make_issue(prd_ref=ref))
        errors = validate_errors(issues, tmp_path)
        assert len(errors) == 1, errors
        assert "ISSUE-001" in errors[0], errors[0]
        assert ref in errors[0], errors[0]
        assert needle in errors[0], errors[0]

    def test_an_AMBIGUOUS_ref_is_an_error(self, tmp_path: Path):
        """Two headings with the same anchor cannot be quoted as "the" section."""
        self._prd(tmp_path,
                  "# P\n\n## 5. A\n\nx\n\n## 5. A\n\ny\n")
        issues = parse_issues(_make_issue(prd_ref="PRD.md#5-a"))
        errors = validate_errors(issues, tmp_path)
        assert len(errors) == 1 and "ambiguous" in errors[0], errors

    @pytest.mark.parametrize("prd_ref", [
        "FR-001",
        "Story-3",
        "FR-001, Story-3",
        "none (kit self-development; measured 2026-12-26 — see PR #92)",
        "none",
    ])
    def test_a_ref_that_is_not_section_style_is_untouched(
        self, tmp_path: Path, prd_ref: str
    ):
        """Including the `none (… PR #92)` shape that makes up every existing
        field here — the `#` in a PR number must not make it a section ref.
        That mis-read is exactly how this issue's own blast-radius figure came
        out wrong before implementation.
        """
        self._prd(tmp_path)
        issues = parse_issues(_make_issue(prd_ref=prd_ref))
        assert validate_errors(issues, tmp_path) == []

    def test_a_mixed_value_checks_only_the_section_part(self, tmp_path: Path):
        self._prd(tmp_path)
        issues = parse_issues(_make_issue(prd_ref="FR-001, PRD.md#nope"))
        errors = validate_errors(issues, tmp_path)
        assert len(errors) == 1 and "PRD.md#nope" in errors[0], errors

    def test_the_warning_list_is_unchanged_by_this_check(self, tmp_path: Path):
        """`validate()` keeps its old return type and its old contents.

        Putting errors in it would have meant editing 17 existing call sites, a
        diff large enough to hide what actually changed.
        """
        self._prd(tmp_path)
        issues = parse_issues(_make_issue(prd_ref="PRD.md#nope"))
        warnings = validate(issues, issues_md_dir=tmp_path)
        assert isinstance(warnings, list)
        assert not any("PRD.md#nope" in w for w in warnings), warnings


class TestExitCode:
    """The script exited 0 unconditionally before ISSUE-132 — its docstring said
    so — and `scripts/` contains no caller of it — but that was the wrong place to
    look and the conclusion drawn from it was false. `.github/workflows/ci.yml`
    runs this script with no `|| true`, so its exit code gates the job.
    Nothing breaks today only because this repository's `issues.md` has no
    section-style ref to fail on, which is a fact about the data and not a
    property of the change. Only the section-ref error changes it."""

    def _write(self, tmp_path: Path, prd_ref: str, **kw) -> Path:
        path = tmp_path / "issues.md"
        path.write_text(_make_issue(prd_ref=prd_ref, **kw), encoding="utf-8")
        return path

    def _run(self, path: Path):
        import subprocess, sys
        script = Path(__file__).resolve().parents[1] / "scripts" / "validate_issues.py"
        return subprocess.run([sys.executable, str(script), str(path)],
                              capture_output=True, text=True)

    def test_a_non_resolving_section_ref_exits_1(self, tmp_path: Path):
        (tmp_path / "PRD.md").write_text("# P\n\n## 5. A\n\nx\n", encoding="utf-8")
        result = self._run(self._write(tmp_path, "PRD.md#nope"))
        assert result.returncode == 1, result.stdout
        assert "error(s)" in result.stdout
        assert "PRD.md#nope" in result.stdout

    def test_a_done_issue_without_its_spec_exits_1(self, tmp_path: Path):
        """ISSUE-006's acceptance criterion, promoted by SPEC-138 (ISSUE-132
        had left it unpromoted, and then merged in exactly this state)."""
        result = self._run(self._write(
            tmp_path, "FR-001", spec_required="true", status="done", spec="none"))
        assert result.returncode == 1, result.stdout
        assert "error(s)" in result.stdout
        assert "ISSUE-001: Spec-Required=true and Status=done" in result.stdout

    def test_a_doing_issue_without_its_spec_still_exits_0(self, tmp_path: Path):
        result = self._run(self._write(
            tmp_path, "FR-001", spec_required="true", status="doing", spec="none"))
        assert result.returncode == 0, result.stdout
        assert "Spec-Required" in result.stdout and "error(s)" not in result.stdout

    def test_a_clean_file_exits_0(self, tmp_path: Path):
        (tmp_path / "PRD.md").write_text("# P\n\n## 5. A\n\nx\n", encoding="utf-8")
        result = self._run(self._write(tmp_path, "PRD.md#5-a"))
        assert result.returncode == 0, result.stdout


class TestTheOracleBeingAbsent:
    """`prd_section.py` is the only thing that can decide whether a
    section-style ref resolves. When it is missing this script cannot establish
    the one condition it errors on.

    The first version had a graceful `is_file()` message in
    `_section_ref_problem` that could NOT FIRE — `validate_errors` reaches
    `_is_section_ref` first, which called `exec_module` with no guard — so the
    real behaviour was an uncaught `FileNotFoundError` traceback and exit 1:
    the right code with no actionable message, from a path whose handler was
    unreachable. Dead code and guards that cannot fire are forbidden here, and
    the graceful one was the dead one.
    """

    def _scripts_without_oracle(self, tmp_path: Path) -> Path:
        """A copy of `scripts/` with `prd_section.py` removed."""
        src = Path(__file__).resolve().parents[1] / "scripts"
        dst = tmp_path / "scripts"
        dst.mkdir()
        for name in ("validate_issues.py",):
            shutil.copy2(src / name, dst / name)
        return dst

    def _issues(self, tmp_path: Path) -> Path:
        path = tmp_path / "issues.md"
        path.write_text(
            "# Issues\n\n## Issue Detail\n\n### ISSUE-001: Thing\n\n"
            "- Track: platform\n- Priority: P1\n- Estimate: 1d\n"
            "- Status: doing\n- Depends-On: none\n- Spec-Required: false\n"
            "- Spec: none\n- PRD-Ref: PRD.md#1-one\n\n#### Goal\nx\n\n"
            "#### Acceptance Criteria (DoD)\n"
            "- [ ] Given a, when b, then c.\n- [ ] Given d, when e, then f.\n\n"
            "---\n", encoding="utf-8")
        (tmp_path / "PRD.md").write_text("# P\n\n## 1. One\n\nx\n",
                                         encoding="utf-8")
        return path

    def test_it_is_an_ERROR_with_a_named_reason_not_a_traceback(self, tmp_path):
        scripts = self._scripts_without_oracle(tmp_path)
        issues = self._issues(tmp_path)
        result = subprocess.run(
            [sys.executable, str(scripts / "validate_issues.py"), str(issues)],
            capture_output=True, text=True, cwd=str(tmp_path))
        assert result.returncode == 1, (
            f"exit {result.returncode}\n{result.stdout}\n{result.stderr}")
        assert "Traceback" not in result.stderr, result.stderr
        assert "error(s)" in result.stdout, result.stdout
        assert "prd_section.py" in result.stdout, (
            "the reason must name the missing oracle: " + result.stdout)

    def test_it_does_not_silently_report_a_pass(self, tmp_path):
        """Reporting "no errors" here would turn the check off silently — the
        boundary is "cites no section-style ref", not "could not check"."""
        scripts = self._scripts_without_oracle(tmp_path)
        issues = self._issues(tmp_path)
        result = subprocess.run(
            [sys.executable, str(scripts / "validate_issues.py"), str(issues)],
            capture_output=True, text=True, cwd=str(tmp_path))
        assert "passed validation" not in result.stdout, result.stdout


class TestTheExitCodeContract:
    """Four skills branch on this, so each code means exactly one thing. Exit 1
    was told to them as "an ERROR in issues.md"; a usage mistake reported under
    the same code hands the agent a specific, wrong diagnosis.
    """

    def test_no_argument_exits_2_not_1(self):
        assert vi.main([]) == 2

    def test_a_missing_file_exits_2_not_1(self, tmp_path):
        assert vi.main([str(tmp_path / "nope.md")]) == 2

    def test_a_clean_file_exits_0(self, tmp_path):
        path = tmp_path / "issues.md"
        path.write_text(
            "# Issues\n\n## Issue Detail\n\n### ISSUE-001: Thing\n\n"
            "- Track: platform\n- Priority: P1\n- Estimate: 1d\n"
            "- Status: doing\n- Depends-On: none\n- Spec-Required: false\n"
            "- Spec: none\n- PRD-Ref: none (probe)\n\n#### Goal\nx\n\n"
            "#### Acceptance Criteria (DoD)\n"
            "- [ ] Given a, when b, then c.\n- [ ] Given d, when e, then f.\n\n"
            "---\n", encoding="utf-8")
        assert vi.main([str(path)]) == 0


class TestGateCommandAc:
    """ISSUE-190: an AC that runs a gate command and expects it to pass is a
    process step. It is warned about at kickoff, before tests-written meets it."""

    MEASURED = ("Given the finished working tree, when `npx @expo/agent-cli "
                "typecheck`, `npx @expo/agent-cli lint`, `npm test` are run, then "
                "all three pass and the commands and output are in the PR")

    def _warnings(self, ac: str) -> list[str]:
        text = _make_issue(ac_items=[
            "Given a user is logged in, when they click save, then data is persisted",
            ac])
        return [w for w in validate(parse_issues(text)) if "gate command" in w]

    @pytest.mark.parametrize("ac", [
        MEASURED,
        "Given the tree, when `npm run typecheck`, `npm run lint` and `npm test` run, then all pass",
        "Given 완성된 작업 트리, when `npm run lint`와 `npm test`를 실행하면, then 모두 통과한다",
        "Given the branch, when `uv run pytest -q` is run, then it passes",
        "Given 작업 트리, when npm test를 실행하면, then 모두 통과한다",
        "Given 작업 트리, when 타입체크와 린트와 테스트를 실행하면, then 모두 통과한다",
        "Given the tree, when `npm run build` runs, then all tests passed",
        "Given the tree, when `ruff check .` runs, then it succeeds",
        "Given the tree, when `eslint src/` runs, then it passes",
        # One positive per alternative, so each is pinned alone (review round 2).
        "Given the tree, when `npx @expo/agent-cli typecheck` runs, then it passes",
        "Given 작업 트리, when 린트를 실행하면, then 통과한다",
        "Given 작업 트리, when 타입체크를 실행하면, then 모두 성공한다",
        "Given the tree, when typecheck, lint and test are run, then all three pass",
        "Given the tree, when `npm run test:unit` runs, then it passes",
        "Given the tree, when `cd app && npm test` runs, then it passes",
        "Given the tree, when `pnpm -w lint` runs, then it passes",
        "Given the tree, when `npm --prefix app test` runs, then it passes",
        "Given the tree, when `vitest run --config vitest.config.ts` runs, then it exits 0",
        "Given the tree, when `tsc -p tsconfig.test.json` runs, then it passes",
    ])
    def test_a_gate_command_expected_to_pass_is_warned(self, ac):
        warnings = self._warnings(ac)
        assert len(warnings) == 1, warnings
        assert warnings[0].startswith("ISSUE-001: AC #2 runs a gate command")
        assert "`#### Tests`" in warnings[0]

    @pytest.mark.parametrize("ac", [
        "Given the test user, when they log in, then the dashboard passes a11y checks",
        "Given a jest project, when the RED checkpoint runs, then it does not report PASS",
        "Given a lint-free file, when it is saved, then nothing is shown",
        "Given a user, when they click save, then data is persisted",
        # PR #243 review: lint or tests as the PRODUCT, not the gate.
        "Given a file with a trailing comma, when the user runs `mycli lint`, then valid files pass and invalid ones are listed",
        "Given a config, when the lint command of our CLI is invoked on a clean file, then the file passes",
        "Given x, when the user opens ruff.toml, then parsing succeeds",
        "Given a form, when the layout is prettier, then it passes review",
        "Given a fixture, when `pytest tests/test_kit_telemetry.py -k Containment` runs, then it passes",
        # The `then` half is required: a gate in the action, a non-pass outcome.
        "Given a broken fixture, when `pytest` runs under the RED checkpoint, then it reports FAIL",
        "Given a shell, when `test -f x` runs, then it passes",
        "Given a timeout, when `run_gate_unit` invokes pytest or npm test, then the timeout passed to the subprocess equals the override",
        "Given a lint plugin, when `eslint` runs with our plugin enabled, then it passes the AST to the rule",
        "Given a reporter, when the user's project runs npm test with our reporter, then failures are printed and passes are counted",
        "Given a file, when 사용자가 타입체크 버튼을 누르면, then 오류가 없는 파일은 통과로 표시된다",
        "Given a file, when the user triggers typecheck from the palette, then a file with no errors passes",
        "Given a suite, when `jest src/math.test.ts` runs, then it passes",
    ])
    def test_a_behavioural_ac_is_not_warned(self, ac):
        assert self._warnings(ac) == []

    def test_it_is_a_warning_not_an_error(self, tmp_path):
        issues = parse_issues(_make_issue(ac_items=[self.MEASURED, self.MEASURED]))
        assert not [e for e in validate_errors(issues, tmp_path) if "gate command" in e]

    def test_the_planner_is_told(self):
        text = (Path(__file__).resolve().parents[1] / "agents" / "planner.md").read_text(
            encoding="utf-8")
        assert "Gate commands (typecheck, lint, the test command, build) are **not** acceptance criteria" in text

class TestChainDepthIsReportedOnce:
    """ISSUE-192: a sequential-stage roster produced one depth warning per
    issue (35 on the measured one). It is reported once for the file."""

    @staticmethod
    def _chain(n: int) -> list[dict]:
        text = "\n".join(
            _make_issue(num=f"{i:03d}",
                        depends_on="none" if i == 1 else f"ISSUE-{i - 1:03d}")
            for i in range(1, n + 1))
        return parse_issues(text)

    def test_a_linear_chain_of_ten_gives_one_warning(self):
        depth_warnings = [w for w in validate(self._chain(10))
                          if "dependency chain depth" in w]
        assert depth_warnings == [
            "ISSUE-010: dependency chain depth is 9 (warning: > 3) — "
            "6 issue(s) deeper than 3, reported once for the file"]

    def test_a_chain_of_depth_three_gives_none(self):
        assert not [w for w in validate(self._chain(4))
                    if "dependency chain depth" in w]

    def test_it_stays_a_warning_not_an_error(self, tmp_path):
        assert not [e for e in validate_errors(self._chain(10), tmp_path)
                    if "depth" in e]

    def test_kickoff_does_not_retry_the_planner_on_it(self):
        root = Path(__file__).resolve().parents[1]
        for rel in ("skills/kickoff/SKILL.md.tmpl", "skills/kickoff/SKILL.md",
                    "skills/issue/SKILL.md.tmpl", "skills/issue/SKILL.md"):
            text = (root / rel).read_text(encoding="utf-8")
            assert ("The `dependency chain depth` warning alone is **not** a "
                    "reason to retry") in text, rel
