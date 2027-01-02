"""ISSUE-125 / ISSUE-138 / SPEC-138: a registration present in only one of
`## Board` and `## Issue Detail` is an error under `--board-parity`, and
every check in `validate_issues.py` has a recorded class.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import validate_issues as vi  # noqa: E402

SCRIPT = REPO / "scripts" / "validate_issues.py"
AC = ("#### Acceptance Criteria (DoD)\n- [ ] Given a, when b, then c.\n"
      "- [ ] Given d, when e, then f.\n")


def detail(n: int, status: str = "backlog", extra: str = "") -> str:
    return (f"### ISSUE-{n:03d}: Title {n}\n\n- Track: platform\n- Estimate: 1d\n"
            f"- Status: {status}\n- PRD-Ref: none (test)\n- Depends-On: none\n{extra}\n"
            f"#### Goal\n\nText.\n\n{AC}\n---\n\n")


def registry(board: list[int], details: list[int], body: str = "") -> str:
    lines = "".join(f"- [ ] ISSUE-{n:03d}: Title {n}\n" for n in board)
    return ("# Issues\n\n## Board\n\n### Backlog\n\n" + lines + "\n### Done\n\n---\n\n"
            "## Issue Detail\n\n" + body + "".join(detail(n) for n in details))


def run(tmp_path: Path, text: str, *flags: str) -> subprocess.CompletedProcess:
    path = tmp_path / "issues.md"
    path.write_text(text, encoding="utf-8")
    return subprocess.run([sys.executable, str(SCRIPT), *flags, str(path)],
                          capture_output=True, text=True)


# ── each direction, pinned separately (ISSUE-125 AC-1, AC-2, AC-5) ────────

def test_a_detail_with_no_board_line_is_an_error(tmp_path):
    result = run(tmp_path, registry([1], [1, 2]), "--board-parity")
    assert result.returncode == 1, result.stdout
    assert ("ISSUE-002: has a `### ISSUE-002:` detail section and no Board line"
            in result.stdout)
    assert "ISSUE-001" not in result.stdout


def test_a_board_line_with_no_detail_is_an_error(tmp_path):
    result = run(tmp_path, registry([1, 2], [1]), "--board-parity")
    assert result.returncode == 1, result.stdout
    assert ("ISSUE-002: has a Board line and no `### ISSUE-002:` detail section"
            in result.stdout)
    assert "ISSUE-001" not in result.stdout


def test_the_two_directions_are_two_messages():
    found = vi.board_parity(registry([1, 3], [1, 2]))
    assert len(found) == 2
    assert "ISSUE-002" in found[0] and "no Board line" in found[0]
    assert "ISSUE-003" in found[1] and "no `### ISSUE-003:` detail section" in found[1]


def test_every_disagreement_is_reported_in_one_run(tmp_path):
    result = run(tmp_path, registry([1, 7, 8, 9], [1, 2, 3, 10]), "--board-parity")
    assert result.returncode == 1
    assert "Found 6 error(s):" in result.stdout
    listed = re.findall(r"^  - (ISSUE-\d+):", result.stdout, re.M)
    # Detail-only first, then Board-only, each in number order.
    assert listed == ["ISSUE-002", "ISSUE-003", "ISSUE-010",
                      "ISSUE-007", "ISSUE-008", "ISSUE-009"]


def test_agreement_is_clean(tmp_path):
    result = run(tmp_path, registry([1, 2], [2, 1]), "--board-parity")
    assert result.returncode == 0, result.stdout
    assert "error(s)" not in result.stdout


def test_a_checked_box_is_a_registration():
    text = registry([1], [1]).replace("- [ ] ISSUE-001", "- [x] ISSUE-001")
    assert vi.board_parity(text) == []


# ── what is not a registration (AC-4) ─────────────────────────────────────

def test_a_fenced_board_line_or_heading_is_not_a_registration():
    fenced = ("```markdown\n- [ ] ISSUE-009: an example Board line\n"
              "### ISSUE-008: an example heading\n```\n\n")
    text = registry([1], [1], body=fenced)
    board_example = text.replace("### Backlog\n\n", "### Backlog\n\n" + fenced)
    assert vi.board_parity(text) == []
    assert vi.board_parity(board_example) == []


def test_a_checklist_line_in_an_issue_body_is_not_a_board_line():
    text = registry([1], [1]).replace("Text.\n", "Text.\n\n- [ ] ISSUE-009: a sub-task\n", 1)
    assert vi.board_parity(text) == []


def test_the_fence_reading_is_the_registry_modules_own():
    """Reused, not re-typed: the validator holds no fence pattern."""
    source = SCRIPT.read_text(encoding="utf-8")
    assert "_registry_module()" in source
    assert not re.search(r"`\{3|~\{3", source)


@pytest.mark.parametrize("text,why", [
    (registry([1], [1]).replace("Text.\n", "Text.\n\n```\nnever closed\n", 1),
     "is never closed"),
    (registry([1], [1, 1]), "ISSUE-001 has more than one section"),
])
def test_a_file_that_cannot_be_compared_is_an_error_not_a_pass(tmp_path, text, why):
    result = run(tmp_path, text, "--board-parity")
    assert result.returncode == 1, result.stdout
    assert "Board and Issue Detail cannot be compared" in result.stdout
    assert why in result.stdout


# ── PR #232 review ────────────────────────────────────────────────────────

FENCED_DONE = ("```markdown\n### ISSUE-001: Example\n\n- Status: done\n"
               "- Spec-Required: true\n- Spec: none\n```\n\n")


def test_a_fenced_example_heading_does_not_fail_the_run(tmp_path):
    """An issue body documents the format: the example is not a duplicate
    of ISSUE-001 and not a done issue without its SPEC."""
    text = registry([1, 2], [1]) + detail(2).replace("Text.\n", "Text.\n\n" + FENCED_DONE)
    for flags in ((), ("--board-parity",)):
        result = run(tmp_path, text, *flags)
        assert result.returncode == 0, result.stdout
        assert "error(s)" not in result.stdout


def test_the_same_lines_outside_a_fence_do_fail_it(tmp_path):
    """The control for the test above: it is the fence that excuses them."""
    unfenced = FENCED_DONE.replace("```markdown\n", "").replace("```\n", "")
    text = registry([1, 2], [1]) + detail(2).replace("Text.\n", "Text.\n\n" + unfenced)
    result = run(tmp_path, text)
    assert result.returncode == 1
    assert "duplicate number" in result.stdout and "Status=done" in result.stdout


def test_parse_issues_marks_a_fenced_heading():
    text = registry([1, 2], [1]) + detail(2).replace("Text.\n", "Text.\n\n" + FENCED_DONE)
    assert [(i["id"], i["fenced"]) for i in vi.parse_issues(text)] == [
        ("ISSUE-001", False), ("ISSUE-002", False), ("ISSUE-001", True)]


@pytest.mark.parametrize("status,required", [
    ("done (PR #12)", "true"), ("done", "true <!-- decided in review -->"),
    ("**done**", "true"), ("Done.", "TRUE"),
])
def test_an_annotated_done_or_true_is_still_done_and_true(tmp_path, status, required):
    text = registry([1], [1]).replace(
        "- Status: backlog", f"- Status: {status}\n- Spec-Required: {required}\n- Spec: none")
    result = run(tmp_path, text)
    assert result.returncode == 1, result.stdout
    assert "ISSUE-001: Spec-Required=true and Status=" in result.stdout


def test_an_annotated_doing_is_still_warned_not_failed(tmp_path):
    text = registry([1], [1]).replace(
        "- Status: backlog", "- Status: doing (since Monday)\n- Spec-Required: true\n- Spec: none")
    result = run(tmp_path, text)
    assert result.returncode == 0 and "Spec-Required" in result.stdout


@pytest.mark.parametrize("text", [registry([1], []), registry([1], [1, 2])])
def test_the_two_flags_together_are_a_usage_error(tmp_path, text):
    result = run(tmp_path, text, "--ui-without-references", "--board-parity")
    assert result.returncode == 2, result.stdout
    assert "Usage:" in result.stderr and result.stdout == ""


def test_the_flag_without_the_registry_module_is_exit_2(tmp_path):
    """Not exit 1: the skills read 1 as an error in issues.md, and this is
    a comparison that could not run."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in ("validate_issues.py", "prd_section.py", "reference_paths.py"):
        if (REPO / "scripts" / name).exists():
            (scripts / name).write_text((REPO / "scripts" / name).read_text())
    (tmp_path / "issues.md").write_text(registry([1], [1]))
    flagged = subprocess.run([sys.executable, str(scripts / "validate_issues.py"),
                              "--board-parity", str(tmp_path / "issues.md")],
                             capture_output=True, text=True)
    assert flagged.returncode == 2, flagged.stdout + flagged.stderr
    assert "registry_regression.py" in flagged.stderr and "Traceback" not in flagged.stderr
    plain = subprocess.run([sys.executable, str(scripts / "validate_issues.py"),
                            str(tmp_path / "issues.md")], capture_output=True, text=True)
    assert plain.returncode == 0, plain.stdout + plain.stderr


def test_an_issue_on_the_board_twice_is_an_error(tmp_path):
    text = registry([1, 2], [1, 2]).replace("### Done\n\n", "### Done\n\n- [x] ISSUE-001: Title 1\n")
    result = run(tmp_path, text, "--board-parity")
    assert result.returncode == 1, result.stdout
    assert "ISSUE-001: is on the Board 2 times" in result.stdout
    assert "ISSUE-002" not in result.stdout


FENCED_FIELDS = "```\n- Status: done\n- Spec-Required: true\n- Spec: none\n```\n"


def test_fields_quoted_in_a_fenced_block_are_not_the_issues_fields(tmp_path):
    """Round 2: a done issue whose body documents the field format, with
    no example heading, failed as done without its SPEC."""
    text = registry([1], [1]).replace("- Status: backlog", "- Status: done").replace(
        "Text.\n", "Text.\n\n" + FENCED_FIELDS, 1)
    result = run(tmp_path, text)
    assert result.returncode == 0, result.stdout
    assert "Spec-Required" not in result.stdout


def test_fields_fenced_inside_the_metadata_block_are_not_the_issues_fields(tmp_path):
    """Ahead of the first `####`, where only the fence excuses them."""
    text = registry([1], [1]).replace(
        "- Status: backlog",
        "- Status: done\n\n```\n- Spec-Required: true\n- Spec: none\n```\n")
    result = run(tmp_path, text)
    assert result.returncode == 0, result.stdout


def test_fields_below_the_first_sub_heading_are_not_the_issues_fields(tmp_path):
    text = registry([1], [1]).replace("- Status: backlog", "- Status: done").replace(
        "Text.\n", "Text.\n\n#### Notes\n\n- Spec-Required: true\n- Spec: none\n", 1)
    assert run(tmp_path, text).returncode == 0


def test_the_same_fields_in_the_metadata_block_do_fail(tmp_path):
    """The control for the two tests above."""
    text = registry([1], [1]).replace(
        "- Status: backlog", "- Status: done\n- Spec-Required: true\n- Spec: none")
    assert run(tmp_path, text).returncode == 1


def test_the_fenced_flag_is_looked_up_by_line_not_by_position():
    """Round 2: a titleless heading (skipped by the parse) and a form feed
    (a line break to `splitlines()` only) each shifted the flags by one, so
    the example read as a real issue and the real one after it as fenced."""
    text = (registry([1], [1])
            + "### ISSUE-002:\n\n- Status: backlog\n\n---\n\n"
            + detail(3).replace("Text.\n", "Text.\n\nx\x0c\x0c\x0cy\n\n```\n### ISSUE-001: example\n```\n")
            + detail(4))
    assert [(i["id"], i["fenced"]) for i in vi.parse_issues(text)] == [
        ("ISSUE-001", False), ("ISSUE-002", False), ("ISSUE-003", False),
        ("ISSUE-001", True), ("ISSUE-004", False)]


@pytest.mark.parametrize("written", ["`{path}`", "{path} (shared with ISSUE-125)",
                                     "`{path}` <!-- note -->", "{path}"])
def test_a_decorated_spec_value_that_names_an_existing_file_passes(tmp_path, written):
    (tmp_path / "docs" / "specs").mkdir(parents=True)
    (tmp_path / "docs" / "specs" / "SPEC-001.md").write_text("# spec\n")
    value = written.format(path="docs/specs/SPEC-001.md")
    text = registry([1], [1]).replace(
        "- Status: backlog", f"- Status: done\n- Spec-Required: true\n- Spec: {value}")
    result = run(tmp_path, text)
    assert result.returncode == 0, result.stdout


def test_a_decorated_spec_value_that_names_no_file_still_fails(tmp_path):
    text = registry([1], [1]).replace(
        "- Status: backlog",
        "- Status: done\n- Spec-Required: true\n- Spec: `docs/specs/SPEC-404.md` (soon)")
    assert run(tmp_path, text).returncode == 1


def test_an_older_registry_module_is_exit_2(tmp_path):
    """Round 2: a copy without `board_entries` gave a traceback and exit 1."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in ("validate_issues.py", "prd_section.py", "reference_paths.py"):
        if (REPO / "scripts" / name).exists():
            (scripts / name).write_text((REPO / "scripts" / name).read_text())
    (scripts / "registry_regression.py").write_text(
        "def parse(text):\n    return {}, {}\n\ndef unreadable(text):\n    return ''\n")
    (tmp_path / "issues.md").write_text(registry([1], [1]))
    flagged = subprocess.run([sys.executable, str(scripts / "validate_issues.py"),
                              "--board-parity", str(tmp_path / "issues.md")],
                             capture_output=True, text=True)
    assert flagged.returncode == 2, flagged.stdout + flagged.stderr
    assert "board_entries" in flagged.stderr and "Traceback" not in flagged.stderr
    plain = subprocess.run([sys.executable, str(scripts / "validate_issues.py"),
                            str(tmp_path / "issues.md")], capture_output=True, text=True)
    assert plain.returncode == 0, plain.stdout + plain.stderr


def test_a_board_that_comes_after_the_details_is_compared():
    text = "# Issues\n\n## Issue Detail\n\n" + detail(1) + detail(2) + (
        "## Board\n\n- [ ] ISSUE-001: Title 1\n")
    assert vi.board_parity(text) == [
        "ISSUE-002: has a `### ISSUE-002:` detail section and no Board line "
        "(`- [ ] ISSUE-002: …` under `## Board`)"]


def test_a_body_board_heading_above_a_trailing_board_is_not_the_board():
    """Round 3: with the details first, "the first `## Board`" was the one
    in ISSUE-001's body."""
    text = ("# Issues\n\n## Issue Detail\n\n"
            + detail(1).replace("Text.\n", "Text.\n\n## Board\n\n- [ ] ISSUE-009: sub\n")
            + detail(2) + "## Board\n\n- [ ] ISSUE-001: Title 1\n- [ ] ISSUE-002: Title 2\n")
    assert vi.board_parity(text) == []


def test_an_unclosed_fence_is_reported_as_itself(tmp_path):
    """Round 3: the fallback to "nothing is fenced" turned the example
    above the unclosed fence into a duplicate of ISSUE-001, and no line
    said why."""
    text = (registry([1, 2, 3], [1, 2])
            .replace("Text.\n", "Text.\n\n" + FENCED_DONE, 1))
    text += "\n```\nnever closed\n"
    result = run(tmp_path, text)
    assert result.returncode == 0, result.stdout
    assert "is never closed" in result.stdout
    assert "ISSUE-001: duplicate number" not in result.stdout
    assert "Status=done" not in result.stdout


def test_no_fence_warning_on_a_file_whose_fences_close(tmp_path):
    text = registry([1, 2], [1, 2]).replace("Text.\n", "Text.\n\n" + FENCED_FIELDS, 1)
    assert "never closed" not in run(tmp_path, text).stdout


@pytest.mark.parametrize("written", ["[SPEC-001]({path})", "{path}, docs/specs/SPEC-404.md",
                                     "[SPEC-001.md]({path})", "<{path}>"])
def test_a_link_or_a_list_that_names_an_existing_spec_passes(tmp_path, written):
    (tmp_path / "docs" / "specs").mkdir(parents=True)
    (tmp_path / "docs" / "specs" / "SPEC-001.md").write_text("# spec\n")
    value = written.format(path="docs/specs/SPEC-001.md")
    text = registry([1], [1]).replace(
        "- Status: backlog", f"- Status: done\n- Spec-Required: true\n- Spec: {value}")
    result = run(tmp_path, text)
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("written", [
    "none (see README.md)", "TBD, tracked in README.md", "`none` — README.md",
    "docs/specs/SPEC-404.md, README.md", "[README.md](docs/specs/SPEC-404.md)",
    "see README.md"])
def test_an_existing_file_mentioned_after_the_path_is_not_the_spec(tmp_path, written):
    """Round 4: any `.md` in the value satisfied the gate, so the reason
    for having no SPEC could name one."""
    (tmp_path / "README.md").write_text("# readme\n")
    text = registry([1], [1]).replace(
        "- Status: backlog", f"- Status: done\n- Spec-Required: true\n- Spec: {written}")
    result = run(tmp_path, text)
    assert result.returncode == 1, result.stdout


def test_an_unclosed_fence_does_not_switch_off_the_checks_that_ran_before(tmp_path):
    """Round 4: everything after the opener counted as fenced, and fenced
    issues skipped the `References:` check too."""
    text = registry([1, 2], [1, 2]).replace("Text.\n", "Text.\n\n```\nnever closed\n", 1)
    text = text.replace("- Status: backlog", "- Status: backlog\n- References: design/nope.png")
    result = run(tmp_path, text)
    assert result.returncode == 1, result.stdout
    assert result.stdout.count("References") >= 2 and "is never closed" in result.stdout


@pytest.mark.parametrize("written", ["**{path}**", "_{path}_", "{path}#decision", "{path}.",
                                     "{path}; see also x", "`{path}#decision`"])
def test_a_bold_anchored_or_punctuated_spec_path_passes(tmp_path, written):
    """Round 5: each of these was a warning before and failed the run."""
    (tmp_path / "docs" / "specs").mkdir(parents=True)
    (tmp_path / "docs" / "specs" / "SPEC-001.md").write_text("# spec\n")
    value = written.format(path="docs/specs/SPEC-001.md")
    text = registry([1], [1]).replace(
        "- Status: backlog", f"- Status: done\n- Spec-Required: true\n- Spec: {value}")
    result = run(tmp_path, text)
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("written", ["docs (pending)", "docs/specs/ (TBD)", "docs/specs", "."])
def test_a_directory_is_not_a_spec(tmp_path, written):
    (tmp_path / "docs" / "specs").mkdir(parents=True)
    text = registry([1], [1]).replace(
        "- Status: backlog", f"- Status: done\n- Spec-Required: true\n- Spec: {written}")
    assert run(tmp_path, text).returncode == 1


def test_the_error_prints_the_values_it_decided_on(tmp_path):
    """Round 5: the message printed the first `Status`/`Spec` anywhere in
    the part — here the fenced example's."""
    text = registry([1], [1]).replace(
        "- Status: backlog",
        "```\n- Status: backlog\n- Spec: docs/x.md\n```\n"
        "- Status: done\n- Spec-Required: true\n- Spec: none")
    result = run(tmp_path, text)
    assert result.returncode == 1
    assert "ISSUE-001: Spec-Required=true and Status=done, but Spec: 'none'" in result.stdout


def test_a_registry_module_that_fails_to_import_does_not_crash_the_plain_run(tmp_path):
    """Round 5: an ImportError from the sibling module escaped as a
    traceback and exit 1, on the plain run and the listing too."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in ("validate_issues.py", "prd_section.py", "reference_paths.py"):
        if (REPO / "scripts" / name).exists():
            (scripts / name).write_text((REPO / "scripts" / name).read_text())
    (scripts / "registry_regression.py").write_text("import nope_mod_for_this_test\n")
    (tmp_path / "issues.md").write_text(registry([1], [1]))
    cmd = [sys.executable, str(scripts / "validate_issues.py")]
    for flags, code in (((), 0), (("--ui-without-references",), 0), (("--board-parity",), 2)):
        result = subprocess.run([*cmd, *flags, str(tmp_path / "issues.md")],
                                capture_output=True, text=True)
        assert result.returncode == code, (flags, result.stdout, result.stderr)
        assert "Traceback" not in result.stderr


COMMENTED_DRAFT = ("<!--\n### ISSUE-001: old draft\n\n- Status: done\n"
                   "- Spec-Required: true\n-->\n")


def test_a_heading_inside_an_html_comment_is_not_an_issue(tmp_path):
    """Round 5: an old draft kept in a comment failed the run as a
    duplicate of ISSUE-001 and as done without its SPEC."""
    text = registry([1, 2], [1, 2]).replace("Text.\n", "Text.\n\n" + COMMENTED_DRAFT, 1)
    result = run(tmp_path, text)
    assert result.returncode == 0, result.stdout


def test_an_unclosed_html_comment_hides_nothing(tmp_path):
    text = registry([1, 2], [1, 2]).replace(
        "Text.\n", "Text.\n\n" + COMMENTED_DRAFT.replace("-->\n", ""), 1)
    result = run(tmp_path, text)
    assert result.returncode == 1 and "ISSUE-001: duplicate number" in result.stdout


def test_comment_flags():
    lines = ["a <!-- inline --> b", "<!--", "x", "--> y", "z <!-- open", "w", "-->", "v"]
    assert vi._comment_flags(lines) == [False, False, True, True, False, True, True, False]
    assert vi._comment_flags(["<!-- a --> <!--", "x", "-->"]) == [False, True, True]
    assert vi._comment_flags(["<!--", "x"]) == [False, False]


def test_a_longer_checklist_in_a_body_does_not_outvote_the_board():
    """Round 5: "the largest Board section" picked the body's."""
    text = registry([1], [1]).replace(
        "Text.\n", "Text.\n\n## Board\n\n- [ ] ISSUE-008: a\n- [ ] ISSUE-009: b\n", 1)
    assert vi.board_parity(text) == []


def test_a_link_that_names_no_file_still_fails(tmp_path):
    text = registry([1], [1]).replace(
        "- Status: backlog",
        "- Status: done\n- Spec-Required: true\n- Spec: [SPEC-404](docs/specs/SPEC-404.md)")
    assert run(tmp_path, text).returncode == 1


def test_a_form_feed_does_not_open_a_fence_or_a_section():
    """Round 3: the comparison split lines as `splitlines()` does, so
    `see<FF>```` opened a fence that is not in the file and
    `<FF>### ISSUE-009:` added a detail section."""
    text = registry([1, 2], [1, 2]).replace(
        "Text.\n", "Text. see\x0c```\n\nx\x0c### ISSUE-009: not a heading\n", 1)
    assert vi.board_parity(text) == []


def test_a_board_heading_inside_an_issue_body_is_not_the_board():
    body = "Text.\n\n## Board\n\n- [ ] ISSUE-009: a sub-task\n"
    text = registry([1], [1]).replace("Text.\n", body, 1)
    assert vi.board_parity(text) == []
    second = registry([1], [1]) + "## Board\n\n- [ ] ISSUE-009: later\n"
    assert vi.board_parity(second) == []


# ── scoped to the flag (SPEC-138) ─────────────────────────────────────────

@pytest.mark.parametrize("board,details", [([1], [1, 2]), ([1, 2], [1]), ([], [1, 2])])
def test_without_the_flag_the_comparison_does_not_run(tmp_path, board, details):
    """Measured on 18 other rosters: 6 of the 9 that have a Board keep it in
    another shape (a table, plain bullets, a range) and would fail."""
    result = run(tmp_path, registry(board, details))
    assert result.returncode == 0, result.stdout
    assert "Board" not in result.stdout


@pytest.mark.parametrize("board_text", [
    "| Backlog | Done |\n|---|---|\n| ISSUE-001 | |\n",
    "- ISSUE-001 \u2014 Scaffold\n",
    "- [x] ISSUE-001 ~ ISSUE-026: done\n",
])
def test_another_rosters_board_shape_passes_without_the_flag(tmp_path, board_text):
    text = "## Board\n\n" + board_text + "\n## Issue Detail\n\n" + detail(1) + detail(2)
    assert run(tmp_path, text).returncode == 0
    assert run(tmp_path, text, "--board-parity").returncode == 1


def test_the_flag_reports_a_board_with_no_detail_section_at_all(tmp_path):
    result = run(tmp_path, registry([1], []), "--board-parity")
    assert result.returncode == 1, result.stdout
    assert "ISSUE-001: has a Board line and no" in result.stdout


def test_the_flag_keeps_the_other_checks(tmp_path):
    text = registry([1], [1]).replace("- Estimate: 1d", "- Estimate: 9d")
    result = run(tmp_path, text, "--board-parity")
    assert result.returncode == 0
    assert "invalid estimate" in result.stdout


# ── this repository's own registry, and its caller (AC-3; ISSUE-138 AC-2, AC-4) ──

def test_this_repositorys_registry_passes_with_the_flag():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--board-parity", str(REPO / "issues.md")],
        capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-2000:]
    assert "error(s)" not in result.stdout


def _ci_command() -> str:
    text = (REPO / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines() if "validate_issues.py" in line]
    assert len(lines) == 1, lines
    return lines[0]


def test_ci_runs_the_validator_with_the_flag_and_reads_its_exit_code():
    command = _ci_command()
    assert command == "uv run python3 scripts/validate_issues.py --board-parity issues.md"


@pytest.mark.parametrize("text,code", [
    (registry([1], [1]), 0),
    (registry([1], [1, 2]), 1),
    (registry([1, 2], [1]), 1),
    (registry([1], [1]).replace("- Status: backlog",
                                "- Status: done\n- Spec-Required: true\n- Spec: none"), 1),
])
def test_the_ci_steps_own_command_fails_on_an_error(tmp_path, text, code):
    """Asserted at the caller: the command is read from ci.yml, with `uv
    run python3` replaced by this interpreter."""
    words = _ci_command().split()
    assert words[:3] == ["uv", "run", "python3"]
    (tmp_path / "issues.md").write_text(text, encoding="utf-8")
    result = subprocess.run([sys.executable, str(REPO / words[3]), *words[4:]],
                            cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == code, result.stdout


# ── the classification (ISSUE-138 AC-3, AC-5) ─────────────────────────────

TRIGGERS = {
    "done-without-spec": "- Status: done\n- Spec-Required: true\n- Spec: none",
    "spec-not-yet-written": "- Status: doing\n- Spec-Required: true\n- Spec: none",
    "estimate": "- Estimate: 9d",
    "prd-ref-empty": "- PRD-Ref:",
    "depends-on-empty": "- Depends-On:",
    "dangling-dependency": "- Depends-On: ISSUE-777",
    "cycle": "- Depends-On: ISSUE-001",
    "references": "- References: design/nope.png",
    "section-prd-ref": "- PRD-Ref: PRD.md#nope",
}
FIELD = {"done-without-spec": "- Status: backlog", "spec-not-yet-written": "- Status: backlog",
         "estimate": "- Estimate: 1d", "prd-ref-empty": "- PRD-Ref: none (test)",
         "depends-on-empty": "- Depends-On: none", "dangling-dependency": "- Depends-On: none",
         "cycle": "- Depends-On: none", "references": "- Depends-On: none",
         "section-prd-ref": "- PRD-Ref: none (test)"}


def _trigger(name: str) -> str:
    base = registry([1], [1])
    if name == "references":
        return base.replace(FIELD[name], FIELD[name] + "\n" + TRIGGERS[name])
    if name == "duplicate-number":
        return registry([1], [1, 1])
    if name == "ac-count":
        return base.replace("- [ ] Given d, when e, then f.\n", "")
    if name == "ac-format":
        return base.replace("- [ ] Given d, when e, then f.", "- [ ] It works.")
    if name == "chain-depth":
        text = registry([1, 2, 3, 4, 5], [1, 2, 3, 4, 5])
        for n in range(2, 6):
            text = text.replace(f"Title {n}\n\n- Track: platform\n- Estimate: 1d\n"
                                "- Status: backlog\n- PRD-Ref: none (test)\n- Depends-On: none",
                                f"Title {n}\n\n- Track: platform\n- Estimate: 1d\n"
                                "- Status: backlog\n- PRD-Ref: none (test)\n"
                                f"- Depends-On: ISSUE-{n - 1:03d}")
        return text
    if name == "board-parity":
        return registry([1], [1, 2])
    if name == "board-status-drift":
        return base.replace("- [ ] ISSUE-001:", "- [x] ISSUE-001:")
    if name == "gate-command-ac":
        return base.replace("- [ ] Given d, when e, then f.",
                            "- [ ] Given the tree, when typecheck and lint are run, then both pass.")
    return base.replace(FIELD[name], TRIGGERS[name], 1)


def test_every_check_has_a_class_and_a_reason():
    assert set(vi.CHECK_CLASSES) == set(TRIGGERS) | {
        "duplicate-number", "ac-count", "ac-format", "chain-depth", "board-parity",
        "gate-command-ac", "board-status-drift"}
    for name, (klass, why) in vi.CHECK_CLASSES.items():
        assert klass in ("error", "warning", "error, only with --board-parity",
                         "warning, only with --board-parity"), name
        assert len(why) > 20, name


@pytest.mark.parametrize("name", sorted(
    ["duplicate-number", "ac-count", "ac-format", "chain-depth", "board-parity",
     "gate-command-ac", "board-status-drift", *TRIGGERS]))
def test_each_check_exits_as_its_class_says(tmp_path, name):
    """The table is not prose: a check that fires alone exits 1 exactly when
    `CHECK_CLASSES` calls it an error. A warning leaves the exit code at 0
    (not a blanket promotion)."""
    klass = vi.CHECK_CLASSES[name][0]
    (tmp_path / "PRD.md").write_text("# P\n\n## 5. A\n\nx\n", encoding="utf-8")
    plain = run(tmp_path, _trigger(name))
    flagged = run(tmp_path, _trigger(name), "--board-parity")
    fired = "error(s)" in flagged.stdout or "violation(s)" in flagged.stdout
    assert fired, f"{name} did not fire: {flagged.stdout}"
    assert plain.returncode == (1 if klass == "error" else 0), plain.stdout
    assert flagged.returncode == (0 if klass.startswith("warning") else 1), flagged.stdout



# ── Status / Board box drift (ISSUE-197) ──────────────────────────────────

def _drift(text: str, tmp_path):
    result = run(tmp_path, text, "--board-parity")
    return result, [l for l in result.stdout.splitlines() if "Board box" in l]


def test_done_with_an_unticked_box_is_warned(tmp_path):
    # ISSUE-197 AC-1
    text = registry([1, 2], [1, 2]).replace(
        "Title 1\n\n- Track: platform\n- Estimate: 1d\n- Status: backlog",
        "Title 1\n\n- Track: platform\n- Estimate: 1d\n- Status: done", 1)
    result, lines = _drift(text, tmp_path)
    assert lines == ["  - ISSUE-001: Status is 'done' but its Board box is unticked "
                     "(`- [ ]`) — a finished issue is ticked"], result.stdout
    clean, _ = _drift(registry([1, 2], [1, 2]), tmp_path)
    assert result.returncode == clean.returncode == 0


def test_a_ticked_box_on_an_unfinished_issue_is_warned(tmp_path):
    # ISSUE-197 AC-2
    text = registry([1], [1]).replace("- [ ] ISSUE-001:", "- [x] ISSUE-001:")
    result, lines = _drift(text, tmp_path)
    assert lines == ["  - ISSUE-001: its Board box is ticked (`- [x]`) but Status is "
                     "'backlog' — only a done or dropped issue is ticked"], result.stdout
    assert result.returncode == 0


@pytest.mark.parametrize("status,box", [("drop (superseded)", "x"), ("doing", " "),
                                        ("**done**", "x"), ("done.", "x"), ("backlog", " ")])
def test_agreeing_status_and_box_are_quiet(tmp_path, status, box):
    # ISSUE-197 AC-3
    text = registry([1], [1]).replace("- [ ] ISSUE-001:", f"- [{box}] ISSUE-001:").replace(
        "- Status: backlog", f"- Status: {status}", 1)
    result, lines = _drift(text, tmp_path)
    assert lines == [], result.stdout


def test_drift_is_not_checked_without_the_flag(tmp_path):
    # ISSUE-197 AC-1
    text = registry([1], [1]).replace("- [ ] ISSUE-001:", "- [x] ISSUE-001:")
    assert "Board box" not in run(tmp_path, text).stdout


def test_the_check_is_classed_as_a_flagged_warning():
    # ISSUE-197 AC-4
    assert vi.CHECK_CLASSES["board-status-drift"][0] == "warning, only with --board-parity"


@pytest.mark.parametrize("first,second,status", [("x", " ", "done"), (" ", "x", "done"),
                                                 (" ", "x", "backlog"), ("x", " ", "backlog")])
def test_every_board_line_of_an_issue_counts(tmp_path, first, second, status):
    """`ship/registry` requires every line ticked; so does the drift check
    (PR #251 review). The duplicate is also a `board-parity` error."""
    # ISSUE-197 AC-1
    text = registry([1, 1], [1]).replace("- [ ] ISSUE-001: Title 1\n- [ ] ISSUE-001: Title 1",
                                         f"- [{first}] ISSUE-001: Title 1\n- [{second}] ISSUE-001: Title 1")
    text = text.replace("- Status: backlog", f"- Status: {status}", 1)
    _result, lines = _drift(text, tmp_path)
    assert len(lines) == 1, lines


def test_drift_is_listed_in_issue_order(tmp_path):
    # ISSUE-197 AC-2
    text = registry([2, 1], [1, 2]).replace("- [ ] ", "- [x] ")
    _result, lines = _drift(text, tmp_path)
    assert [l.split(":")[0].strip(" -") for l in lines] == ["ISSUE-001", "ISSUE-002"]


def test_a_board_checklist_inside_an_issue_body_is_not_the_board(tmp_path):
    """The Board is what `board_entries` reads: a longer `## Board` ahead of
    the details, never a short one inside an issue body."""
    # ISSUE-197 AC-3
    text = registry([1], [1], body="")
    text = text.replace("#### Acceptance Criteria", "## Board\n\n- [x] ISSUE-001: body copy\n\n#### Acceptance Criteria", 1)
    _result, lines = _drift(text, tmp_path)
    assert lines == [], lines
