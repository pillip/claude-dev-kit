"""ISSUE-141 + ISSUE-161: `implement/test-plan` counts the rows of the Risk
Matrix table, and only those.

The parser this replaces matched a five-cell shape across LINE BREAKS anywhere
in the file (ISSUE-141: pipes elsewhere passed an empty matrix; a three-column
matrix failed) and dropped every row containing `Flow` (ISSUE-161: a filled
matrix of "… Flow" rows failed as empty).

Fixtures are the kit's own template and the shapes `agents/qa-designer.md`
emits, not invented tables. The end-to-end tests run the real checkpoint CLI on
a real git repo with the plan committed, so the copy-divergence WARN of
SPEC-158 does not apply and the PASS/FAIL line is the whole verdict.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))
import verify_checkpoint as vc  # noqa: E402

ENV = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1"}
TEMPLATE = (REPO / "templates" / "test_plan.md").read_text(encoding="utf-8")
TEMPLATE_MATRIX = ("| Flow | Likelihood | Impact | Risk | Coverage Level |\n"
                   "|------|-----------|--------|------|----------------|\n")


def _filled_template(*rows: str) -> str:
    """The real template with data rows added under its Risk Matrix header."""
    assert TEMPLATE.count(TEMPLATE_MATRIX) == 1, "template matrix moved"
    return TEMPLATE.replace(TEMPLATE_MATRIX,
                            TEMPLATE_MATRIX + "".join(r + "\n" for r in rows))


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(cwd), check=True,
                   capture_output=True, text=True, env=ENV)


def _checkpoint(tmp_path: Path, plan: str) -> subprocess.CompletedProcess:
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "test_plan.md").write_text(plan, encoding="utf-8")
    (root / "issues.md").write_text(
        "# Issues\n\n### ISSUE-001: Thing\n- Status: doing\n- Branch:\n",
        encoding="utf-8")
    for args in (("init", "-q", "-b", "main"),
                 ("config", "user.email", "p@e"), ("config", "user.name", "p"),
                 ("config", "commit.gpgsign", "false"),
                 ("add", "-A"), ("commit", "-qm", "init")):
        _git(root, *args)
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "verify_checkpoint.py"),
         "--skill", "implement", "--phase", "test-plan", "--issue", "ISSUE-001"],
        cwd=str(root), capture_output=True, text=True, env=ENV, timeout=180)


# ------------------------------------------------- end to end, the AC wording

class TestCheckpoint:
    def test_ISSUE_161_a_Flow_named_row_is_a_flow(self, tmp_path):
        r = _checkpoint(tmp_path, _filled_template(
            "| Checkout Flow | High | High | Critical | e2e |"))
        assert r.returncode == 0, r.stdout + r.stderr
        assert r.stdout == ("PASS: test_plan.md exists with 1 risk-assessed "
                            "flow(s)\n")

    def test_the_unfilled_template_is_empty_despite_its_other_tables(
            self, tmp_path):
        """ISSUE-141/161: Gate Overrides has six filled rows; they are not
        the Risk Matrix."""
        r = _checkpoint(tmp_path, TEMPLATE)
        assert r.returncode == 1
        assert "Risk Matrix is empty" in r.stdout

    def test_an_empty_matrix_beside_an_unrelated_table_is_empty(self, tmp_path):
        plan = ("# Test Plan\n\n## Risk Matrix\n" + TEMPLATE_MATRIX +
                "\n## Appendix\n| key | value |\n|---|---|\n| a | b |\n"
                "| c | d |\n")
        r = _checkpoint(tmp_path, plan)
        assert r.returncode == 1
        assert "Risk Matrix is empty" in r.stdout

    def test_no_Risk_Matrix_section_and_no_rows_names_the_missing_section(
            self, tmp_path):
        """ISSUE-141 AC-2, as decided 2026-12-30: with nothing 0.12.0 could
        count either, the FAIL names the missing section, not an empty one."""
        r = _checkpoint(tmp_path, "# Test Plan\n\nNo matrix yet.\n| a | b |\n")
        assert r.returncode == 1
        assert "no Risk Matrix section" in r.stdout
        assert "is empty" not in r.stdout

    def test_no_heading_falls_back_to_0_12_0_with_a_WARN(self, tmp_path):
        """Owner decision 2026-12-30: a plan 0.12.0 passed must not start
        failing because its heading is not recognised; it gets a WARN that
        says which rule counted it."""
        plan = "# Test Plan\n\n| a | b | c | d | e |\n|---|---|---|---|---|\n" \
               "| 1 | 2 | 3 | 4 | 5 |\n"
        r = _checkpoint(tmp_path, plan)
        assert r.returncode == 0, r.stdout
        assert r.stdout.startswith("WARN: docs/test_plan.md has no `Risk Matrix` "
                                   "heading"), r.stdout
        assert "with 0.12.0's rule" in r.stdout

    def test_a_Korean_plan_passes_as_it_did_with_a_WARN(self, tmp_path):
        plan = ("# 테스트 계획\n\n## 리스크 매트릭스\n"
                "| 플로우 | 가능성 | 영향 | 위험도 | 커버리지 |\n|---|---|---|---|---|\n"
                "| 결제 | 높음 | 높음 | 높음 | e2e |\n")
        r = _checkpoint(tmp_path, plan)
        assert r.returncode == 0, r.stdout
        assert "WARN: docs/test_plan.md has no `Risk Matrix` heading" in r.stdout

    def test_an_empty_exact_section_wins_and_the_FAIL_names_it(self, tmp_path):
        """Owner decision 2026-12-30: the exact heading decides even when an
        earlier `Risk Matrix overview` is filled — failing closed, with the
        heading read named so the author sees why."""
        plan = ("## Risk Matrix overview\n" + TEMPLATE_MATRIX +
                "| Pay | H | H | High | e2e |\n\n## Appendix\n### Risk Matrix\nTBD\n")
        r = _checkpoint(tmp_path, plan)
        assert r.returncode == 1
        assert "no table under `### Risk Matrix` with a `Risk` column" in r.stdout

    def test_the_template_shape_with_one_row_passes_unchanged(self, tmp_path):
        """ISSUE-141 AC-3."""
        r = _checkpoint(tmp_path, _filled_template(
            "| Login | High | High | Critical | unit + e2e |"))
        assert r.returncode == 0
        assert r.stdout == ("PASS: test_plan.md exists with 1 risk-assessed "
                            "flow(s)\n")

    def test_a_three_column_matrix_passes(self, tmp_path):
        """ISSUE-141 AC-4, the verdict stated: any column count is a matrix.
        The gate's subject is "the developer knows which flows are high-risk";
        the column set is the template's business, not this check's."""
        plan = ("# Test Plan\n\n## Risk Matrix\n| Flow | Risk | Coverage |\n"
                "|---|---|---|\n| Login | High | e2e |\n")
        r = _checkpoint(tmp_path, plan)
        assert r.returncode == 0, r.stdout
        assert "1 risk-assessed flow(s)" in r.stdout


# ------------------------------------------------------------- the parser

class TestRows:
    def test_scan_evidence_mode_shape(self):
        """agents/qa-designer.md evidence mode: header `Module/Flow` — the old
        `Flow` substring rule happened to drop it; now it is row 1."""
        rows = vc._risk_matrix_rows(
            "## Risk Matrix\n"
            "| Module/Flow | Complexity | Test Coverage | Risk | Priority |\n"
            "|-------------|-----------|---------------|------|----------|\n"
            "| auth | High | none | High | P0 |\n")
        assert rows == ["| auth | High | none | High | P0 |"]

    def test_qa_designer_indented_example_without_separator(self):
        """agents/qa-designer.md's greenfield example: indented, no separator."""
        rows = vc._risk_matrix_rows(
            "## Risk Matrix\n"
            "  | Flow | Likelihood | Impact | Risk | Coverage Level |\n"
            "  | User login | Medium | Critical | High | Unit + Integration + E2E |\n"
            "\n## Critical Flows (ordered by risk)\n")
        assert rows == ["| User login | Medium | Critical | High | "
                        "Unit + Integration + E2E |"]

    def test_every_data_row_counts_and_the_section_ends_at_a_peer_heading(self):
        rows = vc._risk_matrix_rows(
            "# Plan\n## Risk Matrix\n" + TEMPLATE_MATRIX +
            "| A Flow | H | H | High | e2e |\n| B | L | L | Low | unit |\n"
            "## Next\n| x | y | z | w | v |\n")
        assert [r.split("|")[1].strip() for r in rows] == ["A Flow", "B"]

    def test_a_subheading_inside_the_section_does_not_end_it(self):
        rows = vc._risk_matrix_rows(
            "## Risk Matrix\n### Notes\nsee below\n\n" + TEMPLATE_MATRIX +
            "| A | H | H | High | e2e |\n")
        assert len(rows) == 1

    def test_every_table_of_the_section_counts(self):
        """Round 2: a matrix split under subheadings is one matrix. A table
        inside the Risk Matrix section is a risk table by the document's own
        structure; the section boundary is what keeps others out."""
        rows = vc._risk_matrix_rows(
            "## Risk Matrix\n### Web\n" + TEMPLATE_MATRIX +
            "| A | L | L | Low | unit |\n\n### Mobile\n" + TEMPLATE_MATRIX +
            "| B | H | H | Critical | e2e |\n\n## Next\n| x | y |\n|---|---|\n"
            "| 1 | 2 |\n")
        assert [r.split("|")[1].strip() for r in rows] == ["A", "B"]

    def test_a_blank_row_is_not_a_flow(self):  # noqa: D102
        assert vc._risk_matrix_rows(
            "## Risk Matrix\n" + TEMPLATE_MATRIX + "|  |  |  |  |  |\n") == []

    def test_alignment_separators_are_recognised(self):
        assert vc._risk_matrix_rows(
            "## Risk Matrix\n| Flow | Risk |\n|:---|---:|\n| A | High |\n"
        ) == ["| A | High |"]

    @pytest.mark.parametrize("text", [
        "# Plan\nno matrix here\n",
        "```\n## Risk Matrix\n| a | b |\n|---|---|\n| 1 | 2 |\n```\n",
    ], ids=["absent", "only-inside-a-code-fence"])
    def test_no_heading_is_None_not_empty(self, text):
        assert vc._risk_matrix_rows(text) is None

    def test_the_heading_is_matched_case_insensitively_at_any_level(self):
        assert vc._risk_matrix_rows(
            "#### risk matrix\n| F | Risk |\n|---|---|\n| A | High |\n"
        ) == ["| A | High |"]

    def test_a_section_with_no_table_does_not_borrow_the_next_sections(self):
        """The false-pass direction: an empty Risk Matrix section must not
        take its rows from whatever table follows the next heading."""
        rows = vc._risk_matrix_rows(
            "## Risk Matrix\nTBD\n\n## Critical Flows\n"
            "| Flow | Likelihood | Impact | Risk | Coverage Level |\n"
            "|---|---|---|---|---|\n| Login | High | High | High | e2e |\n")
        assert rows == []

    def test_a_code_fence_after_the_table_ends_it(self):
        rows = vc._risk_matrix_rows(
            "## Risk Matrix\n" + TEMPLATE_MATRIX + "| A | H | H | High | e2e |\n"
            "```\nexample\n```\n| B | L | L | Low | unit |\n")
        assert rows == ["| A | H | H | High | e2e |"]


# ------------------------------------- the blocking decision reads the same table

def _high(tmp_path: Path, plan: str) -> bool:
    (tmp_path / "docs").mkdir(exist_ok=True)
    (tmp_path / "docs" / "test_plan.md").write_text(plan, encoding="utf-8")
    return vc._test_plan_has_high_risk(tmp_path)


class TestHighRisk:
    """PR #198 review: a matrix the count accepts must be one the gate
    decision can read — otherwise a Critical flow passes with gates as
    warnings."""

    def test_a_three_column_Critical_row_blocks(self, tmp_path):
        assert _high(tmp_path, "## Risk Matrix\n| Flow | Risk | Coverage |\n"
                               "|---|---|---|\n| Payments | Critical | e2e |\n")

    @pytest.mark.parametrize("risk, expected", [
        ("High", True), ("Critical", True), ("critical", True),
        ("Low", False), ("Medium", False), ("High-ish", False)])
    def test_the_template_Risk_column_decides(self, tmp_path, risk, expected):
        assert _high(tmp_path, _filled_template(
            f"| Login | High | High | {risk} | e2e |")) is expected

    def test_High_likelihood_with_Low_risk_does_not_block(self, tmp_path):
        assert not _high(tmp_path, _filled_template(
            "| Login | High | Critical | Low | unit |"))

    def test_scan_evidence_header_finds_Risk_by_name(self, tmp_path):
        plan = ("## Risk Matrix\n"
                "| Module/Flow | Complexity | Test Coverage | Risk | Priority |\n"
                "|---|---|---|---|---|\n| auth | High | none | Low | P1 |\n")
        assert not _high(tmp_path, plan)
        assert _high(tmp_path, plan.replace("| Low | P1", "| High | P1"))

    def test_a_Risk_first_table_is_no_matrix_but_the_0_12_0_floor_holds(
            self, tmp_path):
        """Round 8: a risk-named FIRST column is a legend's shape, so the table
        is not a risk table. This plan still blocks — through 0.12.0's own
        rule, which matches across the line breaks here, as it always did."""
        plan = "## Risk Matrix\n| Risk | Flow |\n|---|---|\n| Critical | Pay |\n"
        assert vc._risk_matrix_tables(plan) == []
        assert _high(tmp_path, plan)

    def test_a_table_with_no_Risk_column_is_judged_as_0_12_0_judged_it(
            self, tmp_path):
        """Rounds 7-8: without a usable Risk column the count is 0.12.0's.
        A two-column matrix failed there, so it fails here."""
        plan = "## Risk Matrix\n| Flow | Severity |\n|---|---|\n| Pay | High |\n"
        assert vc._risk_matrix_rows(plan) == []
        r = _checkpoint(tmp_path, plan)
        assert r.returncode == 1
        assert ("no table under `## Risk Matrix` with a `Risk` column has a "
                "data row") in r.stdout

    def test_a_section_with_no_table_at_all_is_still_empty(self, tmp_path):
        """The fallback reads the section only: TBD plus the rest of the
        template (Gate Overrides) must not pass."""
        plan = TEMPLATE.replace(TEMPLATE_MATRIX, "TBD\n")
        r = _checkpoint(tmp_path, plan)
        assert r.returncode == 1
        assert "Risk Matrix is empty" in r.stdout

    def test_never_less_blocking_than_0_12_0(self, tmp_path):
        """Round 3: 0.12.0's whole-file rule is kept, so a High 4th cell in
        any 5-cell row still blocks — over-blocking costs a re-run."""
        assert _high(tmp_path, _filled_template("| Login | Low | Low | Low | unit |")
                     + "\n## Extra\n| a | b | c | High | e |\n")

    @pytest.mark.parametrize("plan", [
        "## Risks\n| Flow | L | I | Risk | C |\n|---|---|---|---|---|\n"
        "| Pay | H | H | Critical | e2e |\n",
        "Risk Matrix\n===\n" + TEMPLATE_MATRIX + "| Pay | H | H | Critical | e2e |\n",
    ], ids=["other-heading", "setext-heading"])
    def test_an_unrecognised_heading_still_blocks_as_before(self, tmp_path, plan):
        assert _high(tmp_path, plan)


# --------------------------------------------------- review round 2 repros

class TestRound2:
    def test_a_Critical_in_a_second_subtable_blocks(self, tmp_path):
        plan = ("## Risk Matrix\n### Web\n" + TEMPLATE_MATRIX +
                "| Browse | L | L | Low | unit |\n\n### Mobile\n" +
                TEMPLATE_MATRIX + "| Pay | High | High | Critical | e2e |\n")
        assert _high(tmp_path, plan)

    @pytest.mark.parametrize("prefix", [
        "```bash\n~~~\n```\n",          # ~~~ inside a ``` block
        "~~~\n```\n~~~\n",              # the converse
        "````\n```\n````\n",            # a shorter fence does not close
    ], ids=["tilde-in-backtick", "backtick-in-tilde", "shorter-fence"])
    def test_mixed_fences_do_not_invert_the_parse(self, tmp_path, prefix):
        plan = prefix + "\n## Risk Matrix\n" + TEMPLATE_MATRIX + \
            "| Pay | H | H | Critical | e2e |\n"
        assert vc._risk_matrix_rows(plan) == ["| Pay | H | H | Critical | e2e |"]
        assert _high(tmp_path, plan)

    def test_a_Risk_Matrix_inside_a_fence_is_not_the_section(self):
        plan = ("````\n## Risk Matrix\n```\n| a | b |\n````\n"
                "## Risk Matrix\n| F | Risk |\n|---|---|\n| Real | High |\n")
        assert vc._risk_matrix_rows(plan) == ["| Real | High |"]

    @pytest.mark.parametrize("cell", [r"A \| B", "`a|b`", "``a|`b``"],
                             ids=["escaped-pipe", "code-span", "double-tick-span"])
    def test_a_pipe_inside_a_cell_does_not_shift_the_Risk_column(
            self, tmp_path, cell):
        plan = _filled_template(f"| {cell} | Low | Medium | Critical | e2e |")
        assert _high(tmp_path, plan)

    def test_an_unclosed_backtick_is_literal(self, tmp_path):
        assert _high(tmp_path, _filled_template(
            "| a`b | Low | Medium | Critical | e2e |"))

    @pytest.mark.parametrize("heading", [
        "## 3. Risk Matrix", "## **Risk Matrix**", "## Risk  Matrix (v2)",
        "### 2.1 risk matrix"])
    def test_a_decorated_heading_is_the_section(self, tmp_path, heading):
        plan = (f"{heading}\n" + TEMPLATE_MATRIX +
                "| Pay | H | H | Critical | e2e |\n")
        assert vc._risk_matrix_rows(plan) == ["| Pay | H | H | Critical | e2e |"]
        assert _high(tmp_path, plan)

    def test_cells_keeps_the_text_of_every_cell(self):
        assert vc._cells(r"| A \| B | `x|y` | c |") == [r"A \| B", "`x|y`", "c"]


# --------------------------------------------------- review round 3 repros

class TestRound3:
    def test_a_legend_beside_an_empty_matrix_supplies_no_flows(self, tmp_path):
        plan = ("## Risk Matrix\n| F | Risk |\n|---|---|\n\n**Legend**\n\n"
                "| Level | Meaning |\n|---|---|\n| High | bad |\n")
        assert vc._risk_matrix_rows(plan) == []
        assert _checkpoint(tmp_path, plan).returncode == 1

    def test_a_level_1_matrix_does_not_take_the_Gate_Overrides_rows(
            self, tmp_path):
        plan = TEMPLATE.replace("## Risk Matrix", "# Risk Matrix")
        assert vc._risk_matrix_rows(plan) == []
        assert _checkpoint(tmp_path, plan).returncode == 1

    def test_an_inline_triple_backtick_span_is_not_a_fence(self, tmp_path):
        plan = ("```foo``` intro\n\n## Risk Matrix\n" + TEMPLATE_MATRIX +
                "| Pay | H | H | Critical | e2e |\n")
        assert vc._risk_matrix_rows(plan) == ["| Pay | H | H | Critical | e2e |"]

    def test_a_heading_that_only_mentions_the_matrix_does_not_hide_it(
            self, tmp_path):
        plan = ("## Strategy (see Risk Matrix below)\nprose\n\n## Risk Matrix\n"
                + TEMPLATE_MATRIX + "| Pay | H | H | Critical | e2e |\n")
        assert vc._risk_matrix_rows(plan) == ["| Pay | H | H | Critical | e2e |"]

    @pytest.mark.parametrize("comment", [
        "<!-- example\n| F | Risk |\n|---|---|\n| A | High |\n-->\n",
        "<!-- one line -->\n",
    ], ids=["multi-line", "single-line"])
    def test_rows_in_an_HTML_comment_are_not_rendered(self, tmp_path, comment):
        plan = "## Risk Matrix\n" + comment + "| F | Risk |\n|---|---|\n"
        assert vc._risk_matrix_rows(plan) == []
        assert _checkpoint(tmp_path, plan).returncode == 1

    def test_the_line_after_a_single_line_comment_is_read(self):
        plan = ("## Risk Matrix\n<!-- note -->\n| F | Risk |\n|---|---|\n"
                "| A | High |\n")
        assert vc._risk_matrix_rows(plan) == ["| A | High |"]


# --------------------------------------------------- review round 4 repros

class TestRound4:
    @pytest.mark.parametrize("value", ["**Critical**", "Critical 🔴", "`High`",
                                       "High (payments)"])
    def test_a_decorated_Risk_value_blocks(self, tmp_path, value):
        assert _high(tmp_path, "## Risk Matrix\n| Flow | Risk | C |\n|---|---|---|\n"
                               f"| Pay | {value} | e2e |\n")

    @pytest.mark.parametrize("value", ["Highway", "Low", "Not rated"])
    def test_a_value_that_is_not_High_does_not(self, tmp_path, value):
        assert not _high(tmp_path, "## Risk Matrix\n| Flow | Risk | C |\n"
                                   f"|---|---|---|\n| Pay | {value} | e2e |\n")

    @pytest.mark.parametrize("name", ["Risk Level", "**Risk**", "Risk Score",
                                      "Overall risk"])
    def test_a_Risk_header_variant_is_the_Risk_column(self, tmp_path, name):
        plan = ("## Risk Matrix\n"
                f"| Flow | Likelihood | Impact | {name} | Coverage |\n"
                "|---|---|---|---|---|\n| Login | H | H | High | e2e |\n")
        assert vc._risk_matrix_rows(plan) == ["| Login | H | H | High | e2e |"]
        assert _checkpoint(tmp_path, plan).returncode == 0

    def test_an_appendix_example_does_not_fill_the_real_empty_matrix(
            self, tmp_path):
        plan = ("## Risk Matrix\nTBD\n\n## Appendix: Risk Matrix example\n"
                + TEMPLATE_MATRIX + "| Login | H | H | High | e2e |\n")
        assert vc._risk_matrix_rows(plan) == []
        assert _checkpoint(tmp_path, plan).returncode == 1

    @pytest.mark.parametrize("underline", ["-----", "====="])
    def test_a_setext_heading_ends_the_section(self, tmp_path, underline):
        plan = ("## Risk Matrix\nTBD\n\nOther\n" + underline + "\n"
                + TEMPLATE_MATRIX + "| Login | H | H | High | e2e |\n")
        assert vc._risk_matrix_rows(plan) == []

    def test_a_thematic_break_after_a_blank_line_does_not_end_it(self):
        plan = ("## Risk Matrix\nintro\n\n---\n\n" + TEMPLATE_MATRIX +
                "| Login | H | H | High | e2e |\n")
        assert vc._risk_matrix_rows(plan) == ["| Login | H | H | High | e2e |"]

    def test_an_indented_code_block_table_is_not_the_matrix(self, tmp_path):
        plan = ("## Risk Matrix\nExample:\n\n    | Flow | Risk |\n    |---|---|\n"
                "    | Login | High |\n")
        assert vc._risk_matrix_rows(plan) == []
        assert _checkpoint(tmp_path, plan).returncode == 1

    def test_a_BOM_before_the_heading_is_ignored(self, tmp_path):
        plan = "\ufeff## Risk Matrix\n" + TEMPLATE_MATRIX + \
            "| Pay | H | H | Critical | e2e |\n"
        assert vc._risk_matrix_rows(plan) == ["| Pay | H | H | Critical | e2e |"]
        r = _checkpoint(tmp_path, plan)
        assert r.returncode == 0, r.stdout


# --------------------------------------------------- review round 5 repros

class TestRound5:
    @pytest.mark.parametrize("underline", ["===", "---"])
    def test_a_setext_Risk_Matrix_heading_is_the_section(self, tmp_path,
                                                         underline):
        plan = (f"Risk Matrix\n{underline}\n" + TEMPLATE_MATRIX +
                "| Pay | H | H | Critical | e2e |\n")
        assert vc._risk_matrix_rows(plan) == ["| Pay | H | H | Critical | e2e |"]
        r = _checkpoint(tmp_path, plan)
        assert r.returncode == 0, r.stdout

    @pytest.mark.parametrize("before", ["- Scored by QA", "### Web", "> note",
                                        "1. first"])
    def test_a_rule_under_a_non_paragraph_line_does_not_end_the_section(
            self, tmp_path, before):
        plan = (f"## Risk Matrix\n{before}\n---\n| Flow | Risk | C |\n"
                "|---|---|---|\n| Pay | Critical | e2e |\n")
        assert vc._risk_matrix_rows(plan) == ["| Pay | Critical | e2e |"]
        assert _high(tmp_path, plan)

    @pytest.mark.parametrize("header, row", [
        ("| Risk Area | Risk | Coverage |", "| Payments | Critical | e2e |"),
        ("| Risk ID | Flow | Risk |", "| R1 | Pay | Critical |"),
    ], ids=["risk-area-first", "risk-id-first"])
    def test_every_risk_named_column_is_read(self, tmp_path, header, row):
        n = header.count("|") - 1
        plan = f"## Risk Matrix\n{header}\n|{'---|' * n}\n{row}\n"
        assert _high(tmp_path, plan)

    @pytest.mark.parametrize("value", ["🔴 Critical", "⚠️ High", "P0 – Critical"])
    def test_a_leading_decoration_still_blocks(self, tmp_path, value):
        assert _high(tmp_path, "## Risk Matrix\n| Flow | Risk | C |\n"
                               f"|---|---|---|\n| Pay | {value} | e2e |\n")

    @pytest.mark.parametrize("value", ["Low (was High)", "High-ish"])
    def test_the_word_rule_has_its_stated_reach(self, tmp_path, value):
        """A standalone High/Critical word blocks, wherever it sits in a risk
        cell: `Low (was High)` blocks too — over-blocking costs a re-run."""
        blocks = value == "Low (was High)"
        assert _high(tmp_path, "## Risk Matrix\n| Flow | Risk | C |\n"
                               f"|---|---|---|\n| Pay | {value} | e2e |\n") is blocks

    def test_outside_the_section_only_0_12_0s_rule_blocks(self, tmp_path):
        """Round 7 bound: outside the Risk Matrix section the decision is
        0.12.0's, no less and no more."""
        assert _high(tmp_path, "## Something else\n| a | b | c | Critical | e |\n")
        assert not _high(tmp_path, "## Something else\n| Flow | Risk | C |\n"
                                   "|---|---|---|\n| Pay | Critical | e2e |\n")


# --------------------------------------------------- review round 6 repros

class TestRound6:
    def test_a_comment_between_rows_does_not_split_the_table(self, tmp_path):
        plan = ("## Risk Matrix\n" + TEMPLATE_MATRIX + "<!-- TODO -->\n"
                "| a | b | c | High | d |\n")
        assert vc._risk_matrix_rows(plan) == ["| a | b | c | High | d |"]
        two_col = ("## Risk Matrix\n| Flow | Risk |\n|---|---|\n<!-- x\ny -->\n"
                   "| Pay | Critical |\n")
        assert _high(tmp_path, two_col)

    def test_a_fence_between_rows_still_ends_the_table(self):
        plan = ("## Risk Matrix\n" + TEMPLATE_MATRIX + "| A | H | H | High | e |\n"
                "```\nx\n```\n| B | L | L | Low | u |\n")
        assert vc._risk_matrix_rows(plan) == ["| A | H | H | High | e |"]

    @pytest.mark.parametrize("indent", ["\t", "  \t", " \t"])
    def test_a_tab_indented_table_is_code(self, indent):
        plan = (f"## Risk Matrix\nExample:\n\n{indent}| Flow | Risk |\n"
                f"{indent}|---|---|\n{indent}| Pay | High |\n")
        assert vc._risk_matrix_rows(plan) == []

    def test_a_two_space_indent_is_still_a_table(self):
        plan = "## Risk Matrix\n  | Flow | Risk |\n  |---|---|\n  | Pay | High |\n"
        assert vc._risk_matrix_rows(plan) == ["| Pay | High |"]


# --------------------------------------------------- review round 7 repros

class TestRound7:
    def test_a_risks_and_mitigations_table_does_not_block_a_Low_plan(
            self, tmp_path):
        plan = ("## Risk Matrix\n| Flow | Risk | C |\n|---|---|---|\n"
                "| Pay | Low | e2e |\n\n## Risks and mitigations\n"
                "| Risk | Mitigation |\n|---|---|\n| High traffic on launch | autoscale |\n")
        assert not _high(tmp_path, plan)

    @pytest.mark.parametrize("header", [
        "| 플로우 | 가능성 | 영향 | 위험도 | 커버리지 |",
        "| Flow | Likelihood | Impact | Score | Coverage |"], ids=["korean", "score"])
    def test_a_found_section_without_a_risk_column_passes_with_a_WARN(
            self, tmp_path, header):
        plan = (f"## Risk Matrix\n{header}\n|---|---|---|---|---|\n"
                "| Pay | H | H | 9 | e2e |\n")
        r = _checkpoint(tmp_path, plan)
        assert r.returncode == 0, r.stdout
        assert "WARN: no table under `## Risk Matrix` has a `Risk` column" in r.stdout

    @pytest.mark.parametrize("indent", ["    ", "\t"])
    def test_an_indented_comment_opener_is_code(self, tmp_path, indent):
        plan = (f"Example of a comment:\n\n{indent}<!-- hidden\n\n## Risk Matrix\n"
                "| Flow | Risk | C |\n|---|---|---|\n| Pay | Critical | e2e |\n")
        assert vc._risk_matrix_rows(plan) == ["| Pay | Critical | e2e |"]
        assert _high(tmp_path, plan)


# --------------------------------------------------- review round 8 repros

class TestRound8:
    def test_a_three_column_Severity_matrix_fails_as_in_0_12_0(self, tmp_path):
        plan = ("## Risk Matrix\n| Flow | Severity | C |\n|---|---|---|\n"
                "| Pay | Critical | e2e |\n")
        assert _checkpoint(tmp_path, plan).returncode == 1

    def test_an_exact_example_section_does_not_hide_the_real_Critical(
            self, tmp_path):
        plan = ("## Risk Matrix (v2)\n| Flow | Risk | C |\n|---|---|---|\n"
                "| Pay | Critical | e2e |\n\n## Appendix\n### Risk Matrix\n"
                "| Flow | Risk |\n|---|---|\n| Example | Low |\n")
        assert _high(tmp_path, plan)

    def test_a_heading_that_only_mentions_the_matrix_falls_back_to_the_whole_plan(
            self, tmp_path):
        plan = ("## How to read the Risk Matrix\nprose\n\n## Risks\n"
                "| Flow | Likelihood | Impact | Severity | Coverage |\n"
                "|---|---|---|---|---|\n| Pay | H | H | Critical | e2e |\n")
        r = _checkpoint(tmp_path, plan)
        assert r.returncode == 0, r.stdout
        assert "counted 1 row(s) with 0.12.0's rule" in r.stdout

    def test_a_Risk_first_legend_does_not_fill_an_empty_matrix(self, tmp_path):
        plan = ("## Risk Matrix\n" + TEMPLATE_MATRIX + "\n**Legend**\n\n"
                "| Risk | Meaning |\n|---|---|\n| High | must e2e |\n"
                "| Low | unit ok |\n")
        assert vc._risk_matrix_rows(plan) == []
        assert _checkpoint(tmp_path, plan).returncode == 1


# ------------------------------------ ISSUE-163: the fallback skips template tables

def _unfilled_renamed(title: str) -> str:
    """The template with its matrix renamed and emptied: the round-8 repro."""
    return (TEMPLATE.replace("# Test Plan", title, 1)
            .replace("## Risk Matrix\n" + TEMPLATE_MATRIX, "## Risk Assessment\nTBD\n"))


class TestIssue163:
    def test_AC1_the_round_8_reproduction_fails_as_empty(self, tmp_path):
        r = _checkpoint(tmp_path, _unfilled_renamed("# Test Plan and Risk Matrix"))
        assert r.returncode == 1, r.stdout
        assert "Risk Matrix is empty" in r.stdout

    def test_an_unfilled_plan_with_no_matrix_heading_fails_too(self, tmp_path):
        r = _checkpoint(tmp_path, _unfilled_renamed("# Test Plan"))
        assert r.returncode == 1, r.stdout
        assert "no Risk Matrix section" in r.stdout

    def test_AC2_a_Korean_matrix_still_passes_with_the_WARN(self, tmp_path):
        plan = (_unfilled_renamed("# 테스트 계획") +
                "\n## 리스크 매트릭스\n| 플로우 | 가능성 | 영향 | 위험도 | 커버리지 |\n"
                "|---|---|---|---|---|\n| 결제 | 높음 | 높음 | 높음 | e2e |\n")
        r = _checkpoint(tmp_path, plan)
        assert r.returncode == 0, r.stdout
        assert "with 0.12.0's rule" in r.stdout
        # 0.12.0's rule counts the Korean header too (it has no "Flow"), so
        # 2 — and not 8: Gate Overrides' six rows are no longer among them.
        assert "counted 2 row(s)" in r.stdout

    def test_the_excluded_tables_are_exactly_the_templates(self):
        """ISSUE-164: the constant is pinned against the template, so a
        template edit fails HERE instead of silently changing the gate."""
        found, under, prev = {}, "", False
        for line in TEMPLATE.splitlines():
            h = vc._ATX_TEXT_RE.match(line)
            if h:
                under = vc._plain(h.group(1)).lower()
            is_pipe = line.strip().startswith("|")
            if is_pipe and not prev:
                key = vc._table_key(line.strip())
                if not vc._risk_columns(line.strip()):
                    found[under] = key
            prev = is_pipe
        assert found == vc._TEMPLATE_NON_RISK_TABLES

    def test_without_the_exclusion_the_count_is_0_12_0s(self, monkeypatch):
        monkeypatch.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
        assert len(vc._legacy_risk_rows(TEMPLATE)) == 6

    @pytest.mark.parametrize("text", [
        "| Dependency | Failure Mode | Expected Behavior |\n|---|---|---|\n"
        "|---|---|\ntext\n| p | q | r | s | t |\n",
        "x\x0c| p | q | r | s | t |\n",
        TEMPLATE,
        _filled_template("| Login | High | High | Critical | unit + e2e |"),
    ], ids=["swallowed-row", "form-feed", "template", "filled-template"])
    def test_every_counted_row_is_a_row_outside_the_template_tables(self, text):
        """The property kept (rounds 1-2): what is counted is a real row of
        five or more cells that does not belong to a template table — never a
        cross-line splice that starts inside one."""
        rows = vc._legacy_risk_rows(text)
        spans = vc._template_table_spans(text)
        for r in rows:
            first = r.split("\n", 1)[0]
            at = text.find(first)
            assert at != -1 and not any(a <= at < b for a, b in spans), r

    @pytest.mark.parametrize("text", [
        "| Dependency | Failure Mode | Expected Behavior |\n|---|---|---|\n"
        "| DB | down | retry |\n| 결제 | 높음 | 높음 | 높음 | e2e |\n",
        "| Dependency | Failure Mode | Expected Behavior |\n|---|---|---|\n"
        "| DB | down | retry |\n\n| 결제 | 높음 | 높음 | 높음 | e2e |\n",
        "| Endpoint | Expected RPS | Latency P95 | Tool |\n|---|---|---|---|\n"
        "| 결제 | 높음 | 높음 | 높음 | e2e |\n| 로그인 | 높음 | 중간 | 높음 | e2e |\n",
    ], ids=["swallowed-by-last-row", "after-a-blank", "pasted-under-a-table"])
    def test_a_real_risk_row_next_to_a_template_table_is_counted(self, text):
        """Round 2: excluding a template table must not take a real row
        with it."""
        rows = vc._legacy_risk_rows(text)
        assert any("결제" in r for r in rows), rows

    def test_a_CRLF_plan_excludes_the_template_tables_too(self):
        """Offsets are computed on `\\n` splits, so `\\r\\n` lines do not drift
        the excluded ranges off the tables (a Windows-saved plan)."""
        crlf = TEMPLATE.replace(TEMPLATE_MATRIX, "").replace("\n", "\r\n")
        assert vc._legacy_risk_rows(crlf) == []
        assert vc._legacy_risk_rows(TEMPLATE.replace(TEMPLATE_MATRIX, "")) == []

    def test_a_short_separator_stays_inside_the_template_table(self):
        """A separator of another width is still the template table's line;
        ending the span there would let it splice onto the real row below."""
        text = ("| Dependency | Failure Mode | Expected Behavior |\n|---|---|---|\n"
                "|---|---|\ntext\n| p | q | r | s | t |\n")
        assert vc._legacy_risk_rows(text) == ["| p | q | r | s | t |"]


class TestIssue164:
    """The template tables are recognised by the heading they sit under as
    well as by header, and the gate does not read the template at run time."""

    # Translated, at the template's width (4). 0.12.0's cross-line match
    # pairs its four-cell rows, so it counts them (3 matches) — the pass
    # ISSUE-164 closes.
    KO_GATES = ("| 게이트 | 활성 | 차단 | 비고 |\n|---|---|---|---|\n"
                + "".join(f"| g{i} | 예 | 아니오 | - |\n" for i in range(6)))

    def _plan(self, gates_heading="### Gate Overrides"):
        # The round-8 shape: the matrix heading renamed, its header the
        # template's (0.12.0 skips a "Flow" row), no data row. (A TRANSLATED
        # matrix header is itself one 0.12.0 row — ISSUE-163's Korean case.)
        return ("# Test Plan\n\n## 리스크 매트릭스\n"
                "| Flow | Likelihood | Impact | Risk | Coverage Level |\n|---|---|---|---|---|\n\n"
                f"{gates_heading}\n{self.KO_GATES}")

    def test_AC1_a_translated_Gate_Overrides_table_does_not_fill_the_plan(
            self, tmp_path, monkeypatch):
        with monkeypatch.context() as m:  # 0.12.0 passed this plan
            m.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
            assert vc._legacy_risk_rows(self._plan())
        r = _checkpoint(tmp_path, self._plan())
        assert r.returncode != 0, r.stdout
        assert "no Risk Matrix section" in r.stdout

    @pytest.mark.parametrize("heading", ["### Gate Overrides", "## 4. Gate Overrides",
                                         "### **Gate Overrides**", "### Gate Overrides ###"])
    def test_a_decorated_template_heading_still_marks_its_table(self, heading):
        assert vc._legacy_risk_rows(self._plan(heading)) == []

    def test_the_same_table_under_another_heading_is_counted_as_0_12_0_did(
            self, monkeypatch):
        text = self._plan("### 게이트")
        rows = vc._legacy_risk_rows(text)
        monkeypatch.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
        assert rows == vc._legacy_risk_rows(text) and rows

    def test_a_real_risk_row_after_the_template_section_is_counted(self):
        text = self._plan() + "\n## Appendix\n| 결제 | 높음 | 높음 | 높음 | e2e |\n"
        assert any("결제" in r for r in vc._legacy_risk_rows(text))

    def test_a_CRLF_heading_still_marks_its_table(self):
        assert vc._legacy_risk_rows(self._plan().replace("\n", "\r\n")) == []

    def test_AC2_the_gate_does_not_read_the_template(self, monkeypatch):
        real = Path.read_text

        def guarded(self, *a, **k):
            assert self.name != "test_plan.md" or "templates" not in self.parts, \
                "the gate read the template at run time"
            return real(self, *a, **k)
        monkeypatch.setattr(Path, "read_text", guarded)
        assert vc._legacy_risk_rows(TEMPLATE) == []
        assert len(vc._legacy_risk_rows(_filled_template(
            "| Login | High | High | Critical | unit + e2e |"))) == 1

    # ── PR #203 review round 1: the heading marks ONE table, narrowly ──

    ROW = "| 결제 | 높음 | 높음 | 높음 | e2e |\n"

    @pytest.mark.parametrize("text", [
        "### Gate Overrides\n| Gate | Enabled | Blocking | Notes |\n|---|---|---|---|\n"
        "| a | b | c | d |\n\n리스크\n======\n" + ROW,
        "### Test Cases\nSee below.\n\n" + ROW,
        "### Gate Overrides\n| Gate | Enabled | Blocking | Notes |\n|---|---|---|---|\n\n"
        "Our real matrix:\n\n" + ROW,
        "### Gate Overrides\n\n| Flow area | Likelihood | Impact | Risk | Tests |\n"
        "|---|---|---|---|---|\n" + ROW,
        "```yaml\n# gate overrides\n```\n" + ROW,
        "```\n## Test Cases\n```\n\n" + ROW,
    ], ids=["after-a-setext-heading", "after-prose", "a-later-table",
            "a-risk-table-under-the-heading", "yaml-comment-in-a-fence",
            "heading-in-a-fence"])
    def test_a_real_risk_row_near_a_template_heading_is_counted(self, text):
        assert any("결제" in r for r in vc._legacy_risk_rows(text)), text

    def test_blank_lines_between_heading_and_table_still_mark_it(self):
        text = "### Gate Overrides\n\n\n" + self.KO_GATES
        assert vc._legacy_risk_rows(text) == []

    # ── PR #203 review round 2 ──

    @pytest.mark.parametrize("text", [
        "```md\n## Gate Overrides\n" + ROW + "```\n",
        "#### Test Cases\n| 흐름 | 가능성 | 영향 | 위험도 | 커버리지 |\n"
        "|---|---|---|---|---|\n" + ROW,
    ], ids=["template-heading-in-a-fence", "translated-matrix-under-Test-Cases"])
    def test_round_2_rows_0_12_0_counted_still_count(self, text):
        assert any("결제" in r for r in vc._legacy_risk_rows(text)), text

    def test_a_CRLF_heading_with_closing_hashes_marks_its_table(self):
        text = ("### Gate Overrides ###\n" + self.KO_GATES).replace("\n", "\r\n")
        assert vc._legacy_risk_rows(text) == []

    def test_a_table_wider_than_the_template_one_is_not_taken_by_heading(self):
        """The disclosed boundary: Gate Overrides with an extra fifth column
        looks like a matrix, so it keeps 0.12.0's count."""
        text = ("### Gate Overrides\n| 게이트 | 활성 | 차단 | 비고 | 담당 |\n"
                "|---|---|---|---|---|\n| g | 예 | 아니오 | - | 나 |\n")
        assert len(vc._legacy_risk_rows(text)) == 2

    def test_a_risk_table_at_the_template_width_is_not_taken_by_heading(
            self, monkeypatch):
        text = ("### Gate Overrides\n| Flow | Risk | Tests | Owner |\n"
                "|---|---|---|---|\n| 결제 | High | e2e | me |\n| 로그인 | Low | unit | me |\n")
        rows = vc._legacy_risk_rows(text)
        monkeypatch.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
        assert rows and rows == vc._legacy_risk_rows(text)

    def test_a_template_width_table_after_prose_is_not_taken_by_heading(
            self, monkeypatch):
        """Only the table DIRECTLY under the heading is the template's: one
        after prose keeps 0.12.0's count even at the template's width."""
        text = ("### Load & Performance\nOur flows, scored:\n\n"
                "| 흐름 | 가능성 | 영향 | 위험도 |\n|---|---|---|---|\n"
                "| 결제 | 높음 | 높음 | 높음 |\n| 로그인 | 낮음 | 낮음 | 낮음 |\n")
        rows = vc._legacy_risk_rows(text)
        monkeypatch.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
        assert rows and rows == vc._legacy_risk_rows(text)

    # ── PR #203 review round 3 ──

    def test_a_six_wide_matrix_under_Test_Cases_is_counted(self, monkeypatch):
        text = ("#### Test Cases\n| 흐름 | 가능성 | 영향 | 위험도 | 커버리지 | 담당 |\n"
                "|---|---|---|---|---|---|\n| 결제 | 높음 | 높음 | 높음 | e2e | 나 |\n")
        rows = vc._legacy_risk_rows(text)
        monkeypatch.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
        assert any("결제" in r for r in rows) and rows == vc._legacy_risk_rows(text)

    def test_the_template_Test_Cases_table_is_still_excluded_by_header(self):
        text = ("#### Test Cases\n| ID | Platform | Precondition | Action | Expected Result | Type |\n"
                "|---|---|---|---|---|---|\n| TC-1 | web | a | b | c | e2e |\n")
        assert vc._legacy_risk_rows(text) == []

    # ── PR #203 review round 4: the accepted boundary (owner, 2026-12-30) ──

    def test_a_template_width_matrix_DIRECTLY_under_a_template_heading_fails(
            self, tmp_path):
        """Indistinguishable by shape from a translated Gate Overrides table,
        so it is taken (owner decision, 2026-12-30). 0.12.0 passed it only by
        its cross-line match. The FAIL is true and its remedy works: a
        `## Risk Matrix` heading over the table."""
        matrix = ("| 흐름 | 가능성 | 영향 | 위험도 |\n|---|---|---|---|\n"
                  "| 결제 | 높음 | 높음 | 높음 |\n| 로그인 | 낮음 | 낮음 | 낮음 |\n")
        r = _checkpoint(tmp_path, "# Test Plan\n\n### Gate Overrides\n" + matrix)
        assert r.returncode != 0 and "no Risk Matrix section" in r.stdout
        assert "Add a `## Risk Matrix` heading" in r.stdout
        # The remedy, replayed: the heading over the table makes it pass.
        fixed = _checkpoint(tmp_path / "fixed", "# Test Plan\n\n## Risk Matrix\n" + matrix)
        assert fixed.returncode == 0, fixed.stdout


class TestIssue166:
    """The template-heading match covers a BOM before the heading, an HTML
    comment between heading and table, and setext headings."""

    MATRIX = ("## 리스크 매트릭스\n"
              "| Flow | Likelihood | Impact | Risk | Coverage Level |\n"
              "|---|---|---|---|---|\n\n")
    GATES = TestIssue164.KO_GATES
    ROW = "| 결제 | 높음 | 높음 | 높음 | e2e |\n"

    SHAPES = {
        "bom": "\ufeff### Gate Overrides\n{t}",
        "one-line-comment": "### Gate Overrides\n<!-- fill in -->\n{t}",
        "multi-line-comment": "### Gate Overrides\n<!--\n  fill in\n-->\n\n{t}",
        "setext-dash": "Gate Overrides\n--------------\n{t}",
        "setext-equals": "Gate Overrides\n===\n\n{t}",
        "crlf-setext": "Gate Overrides\r\n---\r\n{t}",
    }

    def _plan(self, shape, table):
        head = self.SHAPES[shape].format(t=table)
        # the BOM must sit at byte 0 of the plan
        return head + "\n" + self.MATRIX if shape == "bom" else \
            "# Test Plan\n\n" + self.MATRIX + head

    @pytest.mark.parametrize("shape", list(SHAPES))
    def test_AC1_each_shape_marks_the_translated_table(self, shape, monkeypatch):
        text = self._plan(shape, self.GATES)
        assert vc._legacy_risk_rows(text) == [], shape
        monkeypatch.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
        assert vc._legacy_risk_rows(text), "0.12.0 passed this plan"

    @pytest.mark.parametrize("shape", ["bom", "one-line-comment", "setext-dash"])
    def test_AC1_through_the_checkpoint(self, shape, tmp_path):
        r = _checkpoint(tmp_path, self._plan(shape, self.GATES))
        assert r.returncode != 0 and "no Risk Matrix section" in r.stdout, r.stdout

    @pytest.mark.parametrize("shape", list(SHAPES))
    def test_AC2_a_real_five_cell_row_still_counts(self, shape):
        text = self._plan(shape, "| 흐름 | 가능성 | 영향 | 위험도 | 커버리지 |\n"
                                 "|---|---|---|---|---|\n" + self.ROW)
        assert any("결제" in r for r in vc._legacy_risk_rows(text)), shape

    def test_a_thematic_break_after_a_table_is_no_setext_heading(self, monkeypatch):
        text = ("| a | b | c | d | e |\n|---|---|---|---|---|\n---\n" + self.GATES)
        rows = vc._legacy_risk_rows(text)
        monkeypatch.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
        assert rows == vc._legacy_risk_rows(text)

    def test_prose_between_heading_and_table_still_ends_the_heading(self, monkeypatch):
        """Only a COMMENT is transparent; prose keeps ending it (ISSUE-164's
        after-prose pin)."""
        text = "### Gate Overrides\nA note.\n" + self.GATES
        rows = vc._legacy_risk_rows(text)
        monkeypatch.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
        assert rows and rows == vc._legacy_risk_rows(text)

    @pytest.mark.parametrize("head", [
        "1. Gate Overrides\n---\n",
        "<!--\n### Gate Overrides\n-->\n",
        "<!--\nGate Overrides\n---\n-->\n",
        "### Gate Overrides\n    <!-- indented: code, not a comment -->\n",
    ], ids=["list-item-over-a-rule", "atx-in-a-comment", "setext-in-a-comment",
            "indented-comment"])
    def test_these_are_not_a_template_heading_over_the_table(self, head, monkeypatch):
        text = head + self.GATES
        rows = vc._legacy_risk_rows(text)
        monkeypatch.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
        assert rows and rows == vc._legacy_risk_rows(text), head

    @pytest.mark.parametrize("fence", ["```html\n<!-- start\n```\n",
                                       "~~~\n<!-- start\n~~~\n"])
    def test_an_unclosed_comment_in_a_fence_does_not_hide_later_headings(self, fence):
        """#204 review: the comment opener in a fence is code."""
        text = "# Test Plan\n\n" + fence + "\n" + self.MATRIX + "### Gate Overrides\n" + self.GATES
        assert vc._legacy_risk_rows(text) == []

    def test_a_comment_after_a_closed_fence_is_still_a_comment(self):
        text = "```\ncode\n```\n### Gate Overrides\n<!-- x -->\n" + self.GATES
        assert vc._legacy_risk_rows(text) == []

    # ── PR #204 review round 2: one fence/comment state machine ──

    @pytest.mark.parametrize("before", [
        "### Gate Overrides\n<!--\n| x | y |\n-->\n",
        "~~~~\n~~~\n<!--\n~~~\n~~~~\n### Gate Overrides\n",
        "````\n```\n<!-- x\n```\n````\n### Gate Overrides\n<!-- c -->\n",
        "```x``` text\n### Gate Overrides\n<!-- c -->\n",
        "```\n``` py\n<!-- open\n```\n### Gate Overrides\n",
    ], ids=["row-in-a-comment", "shorter-tilde-inside", "shorter-backtick-inside",
            "inline-code-is-no-fence", "info-string-is-no-closer"])
    def test_fence_and_comment_shapes_keep_the_heading(self, before):
        assert vc._legacy_risk_rows(before + self.GATES) == [], before

    @pytest.mark.parametrize("text", [
        "```\n### Gate Overrides\n" + TestIssue164.KO_GATES + "```\n",
        "\ufeff```\n### Gate Overrides\n" + TestIssue164.KO_GATES + "```\n",
    ], ids=["heading-in-a-fence", "bom-before-a-fence"])
    def test_a_heading_that_does_not_render_marks_nothing(self, text, monkeypatch):
        rows = vc._legacy_risk_rows(text)
        monkeypatch.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
        assert rows and rows == vc._legacy_risk_rows(text)

    # ── PR #204 review round 3 ──

    EN_GATES = ("| Gate | Enabled | Blocking | Notes |\n|---|---|---|---|\n"
                + "".join(f"| g{i} | yes | no | - |\n" for i in range(6)))

    @pytest.mark.parametrize("text", [
        "<!--\n### Gate Overrides\n" + EN_GATES + "-->\n",
        "<!-- TODO\n### Gate Overrides\n" + TestIssue164.KO_GATES,
        "### Gate Overrides\n<!-->\n" + TestIssue164.KO_GATES,
        "### Gate Overrides\n<!--->\n" + TestIssue164.KO_GATES,
    ], ids=["template-table-in-a-comment", "unclosed-comment", "empty-comment",
            "empty-comment-dash"])
    def test_round_3_template_tables_stay_excluded(self, text):
        assert vc._legacy_risk_rows(text) == [], text

    @pytest.mark.parametrize("head", [
        "Some notes on\nGate Overrides\n---\n",
        "### Gate Overrides\n<!-- x --> Real prose note.\n",
    ], ids=["multi-line-setext-paragraph", "prose-after-a-comment"])
    def test_round_3_these_end_or_are_not_the_heading(self, head, monkeypatch):
        text = head + self.GATES
        rows = vc._legacy_risk_rows(text)
        monkeypatch.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
        assert rows and rows == vc._legacy_risk_rows(text), head


class TestIssue167:
    """A setext heading after a non-paragraph line, and a heading followed
    by an unclosed comment, still mark the translated template table."""

    G = TestIssue164.KO_GATES

    @pytest.mark.parametrize("before", [
        "```\ncode\n```\nGate Overrides\n---\n",
        "<!--\nx\n-->\nGate Overrides\n---\n",
        "Title\n===\nGate Overrides\n---\n",
        "***\nGate Overrides\n---\n",
        "<!-- a\nb -->\nGate Overrides\n===\n",
        "### Gate Overrides\n<!-- TODO\n",
        "### Gate Overrides\n<!-- fill -->\n<!-- TODO\n",
        "### Gate Overrides\n<!--\nx\n-->\n<!-- TODO\n",
    ], ids=["after-a-fence", "after-a-comment", "after-a-setext-underline",
            "after-a-thematic-break", "after-a-comment-closer-with-text",
            "unclosed-comment", "closed-then-unclosed",
            "multi-line-closed-then-unclosed"])
    def test_AC1_the_heading_still_marks_the_table(self, before):
        assert vc._legacy_risk_rows(before + self.G) == [], before

    @pytest.mark.parametrize("head", [
        "Some notes on\nGate Overrides\n---\n",
        "Intro line\n***\nmore\nGate Overrides\n---\n",
        "Intro\n\n===\nGate Overrides\n---\n",
        "Intro\n\n--\nGate Overrides\n---\n",
    ], ids=["two-line-paragraph", "two-line-paragraph-after-a-break",
            "equals-line-is-paragraph-text", "dash-pair-is-paragraph-text"])
    def test_AC2_a_multi_line_paragraph_is_no_heading(self, head, monkeypatch):
        text = head + self.G
        rows = vc._legacy_risk_rows(text)
        monkeypatch.setattr(vc, "_TEMPLATE_NON_RISK_TABLES", {})
        assert rows and rows == vc._legacy_risk_rows(text), head

    def test_rows_after_an_unclosed_opener_still_count_as_0_12_0_did(self, monkeypatch):
        """The lines after the opener are text: a real five-cell row there
        counts, as 0.12.0 counted it."""
        text = "<!-- TODO\n| 결제 | 높음 | 높음 | 높음 | e2e |\n"
        assert any("결제" in r for r in vc._legacy_risk_rows(text))


# ------------------------------------------------ ISSUE-168: rating vocabulary

VOCAB_WARN = ("WARN: these Risk Matrix rating cells contain none of "
              "Critical, High, Medium or Low")


def _matrix(*risks: str) -> str:
    return _filled_template(*(f"| Flow {i} | High | High | {r} | e2e |"
                              for i, r in enumerate(risks)))


def _test_phase(wt: Path, root: Path, capsys) -> tuple[bool, str, list]:
    """`--phase test` with tests passing and the real plan decision."""
    from unittest.mock import patch
    gates: list = []
    with patch.object(vc, "_find_worktree_path", return_value=str(wt)), \
         patch.object(vc, "_repo_root", return_value=root), \
         patch.object(vc, "_install_failures", return_value=set()), \
         patch.object(vc, "_detect_test_runners", return_value=(False, True)), \
         patch.object(vc, "_report_parent_node_modules_escapes"), \
         patch.object(vc, "_run_js_tests_in_worktree", return_value=True), \
         patch.object(vc, "_run_verify_gates",
                      side_effect=lambda p, blocking=False:
                      gates.append(blocking) or True):
        result = vc.verify_implement_test("ISSUE-001")
    return result, capsys.readouterr().out, gates


def _write(d: Path, plan: str) -> Path:
    (d / "docs").mkdir(parents=True, exist_ok=True)
    (d / "docs" / "test_plan.md").write_text(plan, encoding="utf-8")
    return d


class TestIssue168:
    """A Risk cell the gate decision cannot read is named, and nothing else
    changes."""

    def test_a_Korean_only_Risk_cell_is_named_once_and_the_exit_is_unchanged(
            self, tmp_path):
        r = _checkpoint(tmp_path, _matrix("높음"))
        assert r.returncode == 0, r.stdout + r.stderr
        assert r.stdout.count(VOCAB_WARN) == 1
        assert "  - docs/test_plan.md: `높음`\n" in r.stdout
        assert r.stdout.endswith(
            "PASS: test_plan.md exists with 1 risk-assessed flow(s)\n")

    @pytest.mark.parametrize("cell", [
        "High", "high", "HIGH", "**High**", "Critical", "_medium_", "low",
        "High (blocking)", "High/높음", "높음 (High)", "Medium-High",
        "Semi-High"])
    def test_a_recognised_cell_leaves_the_output_as_it_was(self, tmp_path, cell):
        r = _checkpoint(tmp_path, _matrix(cell))
        assert r.stdout == ("PASS: test_plan.md exists with 1 risk-assessed "
                            "flow(s)\n")

    @pytest.mark.parametrize("cell", ["Highest", "Below", "Lower", "Med",
                                      "Severe", "P0", "상", "매우 높음"])
    def test_a_word_that_only_CONTAINS_a_rating_is_named(self, tmp_path, cell):
        """Pinned against a plain-substring match: `Highest` contains High,
        `Below` contains low, and neither is read as a rating."""
        assert vc._unrecognised_risk_cells(_write(tmp_path, _matrix(cell))) \
            == [cell]

    def test_repeats_are_named_once_and_an_empty_cell_is_shown(self, tmp_path):
        d = _write(tmp_path, _matrix("높음", "High", "높음", "", "중간"))
        assert vc._unrecognised_risk_cells(d) == ["높음", "(empty)", "중간"]

    def test_a_second_Risk_Matrix_section_is_read_too(self, tmp_path):
        """The decision reads every Risk-Matrix-headed section, not only the
        one `test-plan` counts — so the WARN does."""
        plan = _matrix("High") + (
            "\n## Risk Matrix (mobile)\n" + TEMPLATE_MATRIX
            + "| Offline sync | 상 | 상 | 상 | e2e |\n")
        r = _checkpoint(tmp_path, plan)
        assert "  - docs/test_plan.md: `상`\n" in r.stdout
        assert "1 risk-assessed flow(s)" in r.stdout

    def test_a_Risk_Area_column_is_not_a_rating_to_warn_about(self, tmp_path):
        """A descriptive risk-named column is not rated; its words neither
        warn (`Auth`) nor excuse the rating beside them (PR #207 review:
        `Low latency path` hid `높음`)."""
        plan = ("# T\n\n## Risk Matrix\n| Flow | Risk Area | Risk | Coverage |\n"
                "|---|---|---|---|\n| A | Auth | High | unit |\n"
                "| B | Low latency path | 높음 | unit |\n"
                "| C | 보안 |  | unit |\n")
        assert vc._unrecognised_risk_cells(_write(tmp_path, plan)) \
            == ["높음", "(empty)"]

    def test_a_readable_rating_in_a_second_rating_column_excuses_nothing(
            self, tmp_path):
        """PR #207 review: `Inherent Risk: Low` must not hide
        `Residual Risk: 높음`."""
        plan = ("# T\n\n## Risk Matrix\n"
                "| Flow | Inherent Risk | Residual Risk | Cov |\n"
                "|---|---|---|---|\n| Pay | Low | 높음 | e2e |\n")
        assert vc._unrecognised_risk_cells(_write(tmp_path, plan)) == ["높음"]

    @pytest.mark.parametrize("header", [
        "Residual Risk (after mitigation)", "Risk (see notes)",
        "Risk Level (by type)", "Risk Rating", "Risk Factor Rating"])
    def test_a_descriptive_word_elsewhere_in_a_rating_header_exempts_nothing(
            self, tmp_path, header):
        """PR #207 review round 2: the noun must qualify Risk as the whole
        header, not merely appear in it."""
        plan = (f"# T\n\n## Risk Matrix\n| Flow | {header} | Cov |\n"
                "|---|---|---|\n| A | 높음 | e2e |\n")
        assert vc._unrecognised_risk_cells(_write(tmp_path, plan)) == ["높음"]

    @pytest.mark.parametrize("header", [
        "Risk Area", "risk notes", "**Risk Category**", "Category of Risk"])
    def test_a_header_that_names_the_risk_is_not_rated(self, tmp_path, header):
        plan = (f"# T\n\n## Risk Matrix\n| Flow | {header} | Risk | Cov |\n"
                "|---|---|---|---|\n| A | Payments | High | e2e |\n")
        assert vc._unrecognised_risk_cells(_write(tmp_path, plan)) == []

    def test_a_first_column_Risk_names_risks_and_is_not_rated(self, tmp_path):
        """PR #207 review round 2 / round 8's rule: `| Risk | ... |` lists
        risk names in column 0; only the later risk column rates."""
        plan = ("# T\n\n## Risk Matrix\n"
                "| Risk | Likelihood | Impact | Residual Risk |\n"
                "|---|---|---|---|\n"
                "| Payment double charge | High | High | Medium |\n"
                "| Session fixation | Low | High | 낮음 |\n")
        assert vc._unrecognised_risk_cells(_write(tmp_path, plan)) == ["낮음"]

    def test_a_plan_without_a_Risk_Matrix_heading_gets_no_vocabulary_WARN(
            self, tmp_path):
        plan = ("# T\n\n## Risks\n| Flow | Likelihood | Impact | Risk | Cov |\n"
                "|---|---|---|---|---|\n| A | 상 | 상 | 높음 | e2e |\n")
        r = _checkpoint(tmp_path, plan)
        assert "no `Risk Matrix` heading" in r.stdout
        assert VOCAB_WARN not in r.stdout

    def test_test_phase_blocks_as_before_and_names_only_the_unread_cell(
            self, tmp_path, capsys):
        wt = _write(tmp_path / "wt", _matrix("높음", "High"))
        ok, out, gates = _test_phase(wt, wt, capsys)
        assert ok and gates == [True]
        assert "gates are BLOCKING" in out
        assert "  - docs/test_plan.md: `높음`\n" in out
        assert out.count(VOCAB_WARN) == 1

    def test_test_phase_warns_when_gates_do_not_block(self, tmp_path, capsys):
        wt = _write(tmp_path / "wt", _matrix("높음"))
        ok, out, gates = _test_phase(wt, wt, capsys)
        assert gates == [False]
        assert "  - docs/test_plan.md: `높음`\n" in out

    def test_test_phase_names_each_differing_copy_by_path(self, tmp_path,
                                                          capsys):
        wt = _write(tmp_path / "wt", _matrix("상"))
        root = _write(tmp_path / "root", _matrix("높음", "Low"))
        ok, out, gates = _test_phase(wt, root, capsys)
        assert gates == [False]
        assert f"  - {wt / 'docs' / 'test_plan.md'}: `상`\n" in out
        assert f"  - {root / 'docs' / 'test_plan.md'}: `높음`\n" in out
        assert out.count(VOCAB_WARN) == 1

    def test_test_phase_output_is_unchanged_when_every_cell_is_read(
            self, tmp_path, capsys):
        wt = _write(tmp_path / "wt", _matrix("High", "low"))
        with pytest.MonkeyPatch.context() as m:
            m.setattr(vc, "_unrecognised_risk_cells", lambda d: [])
            _, before, _ = _test_phase(wt, wt, capsys)
        _, after, _ = _test_phase(wt, wt, capsys)
        assert after == before and VOCAB_WARN not in after

    @pytest.mark.parametrize("heading", [
        "## Output Structure (`docs/test_plan.md`)",
        "### Output Structure (evidence mode)"])
    def test_qa_designer_states_the_literal_words_in_both_templates(
            self, heading):
        text = (REPO / "agents" / "qa-designer.md").read_text(encoding="utf-8")
        after = text.split(heading + "\n", 1)[1].lstrip("\n")
        assert after.startswith("Rating vocabulary: ")
        first = after.split("\n", 1)[0]
        assert "exactly one of the English words Critical, High, Medium or " \
               "Low, whatever language the rest of the plan is in" in first
        assert "High/Med/Low" not in text
