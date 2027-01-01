"""ISSUE-143 / SPEC-143: a merge may not move an `issues.md` record backwards.

The subject is a pair of files, so every case constructs the pair. The last
test runs the script from the CI step's own command line, on a real merge
commit in a throwaway repository.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "registry_regression.py"
CI_YML = REPO / ".github" / "workflows" / "ci.yml"

sys.path.insert(0, str(REPO / "scripts"))
import registry_regression as rr  # noqa: E402


def issue(num: int, status: str = "backlog", **fields: str) -> str:
    extra = "".join(f"- {k.replace('_', '-')}: {v}\n" for k, v in fields.items())
    return (f"### ISSUE-{num:03d}: Title {num}\n\n- Status: {status}\n{extra}"
            f"\n#### Goal\n\nText.\n\n---\n\n")


def registry(*sections: str, board: str = "") -> str:
    return "# Issues\n\n## Board\n\n" + board + "\n## Issue Detail\n\n" + "".join(sections)


def box(num: int, checked: bool) -> str:
    return f"- [{'x' if checked else ' '}] ISSUE-{num:03d}: Title {num} _(P1)_\n"


def test_a_done_status_the_target_has_and_the_branch_lacks_is_named_with_both_values():
    base = registry(issue(131, "done"), issue(132))
    merged = registry(issue(131, "backlog"), issue(132))
    assert rr.regressions(base, merged) == [
        "ISSUE-131: Status went from 'done' on the target to 'backlog' in the "
        "merged file"]


@pytest.mark.parametrize("was,now", [
    ("backlog", "doing"), ("backlog", "done"), ("todo", "doing"),
    ("doing", "waiting"), ("doing", "done"), ("waiting", "done"),
    ("backlog", "drop"), ("done", "done"),
    # Terminal to terminal is a decision, not a revert.
    ("done", "drop (superseded by ISSUE-200)"),
    # Leaving a non-terminal state backwards is ordinary work (unassigning).
    ("doing", "backlog"), ("waiting", "doing"),
])
def test_a_forward_or_non_terminal_change_passes(was, now):
    assert rr.regressions(registry(issue(1, was)), registry(issue(1, now))) == []


@pytest.mark.parametrize("was,now", [
    ("done", "backlog"), ("done", "doing"), ("done", ""), ("Done", "todo"),
    ("drop (2026-07-26 — YAGNI)", "backlog"), ("done", "waiting"),
])
def test_leaving_a_terminal_status_is_reported(was, now):
    found = rr.regressions(registry(issue(1, was)), registry(issue(1, now)))
    assert len(found) == 1 and found[0].startswith("ISSUE-001: Status went from"), found


def test_both_sides_new_issues_survive_and_pass():
    """The branch filed ISSUE-201 while the target filed ISSUE-200: a merge
    that holds both is clean."""
    base = registry(issue(1), issue(200))
    merged = registry(issue(1), issue(200), issue(201))
    assert rr.regressions(base, merged) == []


def test_an_issue_the_target_filed_and_the_merge_dropped_is_reported():
    base = registry(issue(1), issue(200, "todo"))
    merged = registry(issue(1), issue(201))
    assert rr.regressions(base, merged) == [
        "ISSUE-200: the target has this issue (Status: todo) and the merged "
        "file does not"]


@pytest.mark.parametrize("field,was,now", [
    ("Spec", "docs/specs/SPEC-133.md", "none"),
    ("Spec", "docs/specs/SPEC-133.md", ""),
    ("PR", "#182", ""),
    ("Branch", "issue/ISSUE-147-x", ""),
    ("GH_Issue", "#67", ""),
])
def test_an_identity_field_the_target_set_and_the_merge_emptied_is_reported(field, was, now):
    base = registry(issue(1, "doing", **{field: was}))
    merged = registry(issue(1, "doing", **{field: now}))
    found = rr.regressions(base, merged)
    name = field.replace("_", "-")
    assert found == [f"ISSUE-001: {name} went from '{was}' on the target to "
                     f"'{now or '(empty)'}' in the merged file"]


@pytest.mark.parametrize("field,was,now", [
    ("Spec", "none", "docs/specs/SPEC-1.md"), ("Spec", "", "none"),
    ("PR", "#1", "#2"), ("Branch", "", "issue/x"),
])
def test_an_identity_field_set_or_changed_passes(field, was, now):
    base = registry(issue(1, "doing", **{field: was}))
    merged = registry(issue(1, "doing", **{field: now}))
    assert rr.regressions(base, merged) == []


def test_a_board_box_that_was_checked_and_is_not_is_reported():
    base = registry(issue(1, "done"), board=box(1, True) + box(2, False))
    merged = registry(issue(1, "done"), board=box(1, False) + box(2, True))
    assert rr.regressions(base, merged) == [
        "ISSUE-001: its Board box went from [x] on the target to [ ] in the "
        "merged file"]


def test_a_board_entry_that_is_gone_is_reported():
    base = registry(issue(1), board=box(1, False))
    merged = registry(issue(1), board="")
    assert rr.regressions(base, merged) == [
        "ISSUE-001: the target's Board lists it ([ ]) and the merged Board "
        "does not"]


FENCED_EXAMPLE = ("```markdown\n### ISSUE-002: an example in a fence\n\n"
                  "- Status: backlog\n- [x] ISSUE-002: not a Board line\n```\n")


def test_registry_syntax_quoted_in_a_fence_is_not_read():
    """ISSUE-001's body documents the format above the real ISSUE-002. The
    quoted header must not become ISSUE-002's section (PR #230 review)."""
    body = issue(1, "doing").replace("Text.\n", "Text.\n\n" + FENCED_EXAMPLE)
    issues, board = rr.parse(registry(body, issue(2, "done")))
    assert sorted(issues) == ["ISSUE-001", "ISSUE-002"]
    assert issues["ISSUE-002"]["Status"] == "done"
    assert board == {}


def test_a_revert_below_a_fenced_example_of_the_same_id_is_still_reported():
    body = issue(1, "doing").replace("Text.\n", "Text.\n\n" + FENCED_EXAMPLE)
    base = registry(body, issue(2, "done"))
    merged = registry(body, issue(2, "backlog"))
    assert rr.regressions(base, merged) == [
        "ISSUE-002: Status went from 'done' on the target to 'backlog' in the "
        "merged file"]


def test_deleting_a_fenced_example_from_a_body_is_a_body_edit():
    body = issue(1, "doing").replace(
        "Text.\n", "Text.\n\n" + FENCED_EXAMPLE.replace("ISSUE-002", "ISSUE-999"))
    assert rr.regressions(registry(body), registry(issue(1, "doing"))) == []


def test_a_longer_fence_holds_a_shorter_one():
    nested = ("````markdown\n```\n### ISSUE-002: nested\n```\n"
              "### ISSUE-003: still fenced\n````\n")
    body = issue(1).replace("Text.\n", "Text.\n\n" + nested)
    assert sorted(rr.parse(registry(body))[0]) == ["ISSUE-001"]


@pytest.mark.parametrize("prose", [
    "```code``` is inline, not a fence",
    "``` and then `this` on the same line",
])
def test_a_prose_line_that_starts_with_backticks_does_not_open_a_fence(prose):
    """PR #230 review: read as an opener, it hid every issue below it."""
    body = issue(1).replace("Text.\n", f"Text.\n\n{prose}\n")
    base = registry(body, issue(2, "done"))
    assert sorted(rr.parse(base)[0]) == ["ISSUE-001", "ISSUE-002"]
    assert rr.regressions(base, registry(body)) == [
        "ISSUE-002: the target has this issue (Status: done) and the merged "
        "file does not"]


def test_a_tilde_fence_and_an_info_string_are_fences():
    for opener, closer in (("~~~", "~~~"), ("```markdown title", "```"), ("~~~ a`b", "~~~~")):
        fenced = f"{opener}\n### ISSUE-002: quoted\n{closer}\n"
        body = issue(1).replace("Text.\n", "Text.\n\n" + fenced)
        assert sorted(rr.parse(registry(body))[0]) == ["ISSUE-001"], opener


def test_a_fence_that_never_closes_cannot_be_compared():
    body = issue(1, "done").replace("Text.\n", "Text.\n\n```\nnever closed\n")
    with pytest.raises(rr.UnclosedFence, match="opened on line"):
        rr.parse(registry(body, issue(2, "done")))


@pytest.mark.parametrize("was", ["done.", "done, PR #5", "**done**", "`done`", "DONE"])
def test_a_decorated_terminal_status_is_terminal(was):
    found = rr.regressions(registry(issue(1, was)), registry(issue(1, "backlog")))
    assert len(found) == 1 and "Status went from" in found[0], found
    # And decorating a terminal status is not leaving it.
    assert rr.regressions(registry(issue(1, "done")), registry(issue(1, was))) == []


def test_a_checklist_line_in_a_body_is_not_a_board_entry():
    body = issue(1).replace("Text.\n", "Text.\n\n- [x] ISSUE-007: a sub-task\n")
    reworded = issue(1).replace("Text.\n", "Text.\n\n- a sub-task, reworded\n")
    assert rr.parse(registry(body))[1] == {}
    assert rr.regressions(registry(body), registry(reworded)) == []


BODY_BOARD = "Text.\n\n## Board\n\n- [x] ISSUE-007: a sub-task\n"


def test_board_entries_is_the_first_board_section_only():
    """PR #232 review: for the Board/detail comparison a `## Board` heading
    in an issue body must not add entries to the Board."""
    text = registry(issue(1).replace("Text.\n", BODY_BOARD), board="- [ ] ISSUE-001: a\n")
    assert rr.board_entries(text) == [("ISSUE-001", False)]
    second = ("## Board\n\n- [ ] ISSUE-001: a\n\n## Notes\n\n## Board\n\n"
              "- [ ] ISSUE-009: quoted from an old plan\n\n## Issue Detail\n\n" + issue(1))
    assert rr.board_entries(second) == [("ISSUE-001", False)]


def test_a_board_that_comes_after_the_issues_is_still_the_board():
    """Round 2: scoping the Board to "ahead of the first issue" emptied it
    for a roster laid out the other way, and the merge check then saw no
    Board regression at all."""
    base = "## Issue Detail\n\n" + issue(1) + "## Board\n\n- [x] ISSUE-001: T\n"
    merged = "## Issue Detail\n\n" + issue(1) + "## Board\n\n"
    assert rr.board_entries(base) == [("ISSUE-001", True)]
    assert rr.parse(base)[1] == {"ISSUE-001": True}
    assert rr.regressions(base, merged) != []


def test_board_entries_is_the_largest_board_section():
    text = ("## Issue Detail\n\n" + issue(1).replace("Text.\n", BODY_BOARD) + issue(2)
            + "## Board\n\n- [ ] ISSUE-001: a\n- [ ] ISSUE-002: b\n")
    assert rr.board_entries(text) == [("ISSUE-001", False), ("ISSUE-002", False)]
    assert rr.board_entries("# nothing\n") == []


def test_crlf_line_endings_parse_as_lf_does():
    """The lines are broken at `\\n` now; a `\\r` left on each must not
    cost a heading, a field, a Board line or a fence."""
    text = registry(issue(1, "done", PR="#5").replace("Text.\n", "Text.\n\n```\n### ISSUE-009: x\n```\n"),
                    issue(2), board="- [x] ISSUE-001: a\n- [ ] ISSUE-002: b\n")
    assert rr.parse(text.replace("\n", "\r\n")) == rr.parse(text)
    assert rr.unreadable(text.replace("\n", "\r\n")) == ""
    assert set(rr.parse(text)[0]) == {"ISSUE-001", "ISSUE-002"}


def test_fence_flags_can_mark_everything_after_an_unclosed_opener():
    lines = ["a", "```", "b", "```", "c", "~~~", "d", "### ISSUE-001: x"]
    assert rr.fence_flags(lines, unclosed_ok=True) == [
        False, True, True, True, False, True, True, True]
    with pytest.raises(rr.UnclosedFence):
        rr.fence_flags(lines)


def test_parse_still_reads_every_board_section():
    """What `regressions` compares is unchanged by `board_entries`."""
    text = registry(issue(1).replace("Text.\n", BODY_BOARD), board="- [ ] ISSUE-001: a\n")
    assert rr.parse(text)[1] == {"ISSUE-001": False, "ISSUE-007": True}


def test_board_entries_keeps_repeats_and_fence_flags_follow_the_callers_lines():
    text = ("## Board\n\n- [ ] ISSUE-001: a\n- [x] ISSUE-001: a again\n\n## Issue Detail\n\n"
            + issue(1))
    assert rr.board_entries(text) == [("ISSUE-001", False), ("ISSUE-001", True)]
    assert rr.parse(text)[1] == {"ISSUE-001": False}
    assert rr.fence_flags(["a", "```", "### ISSUE-002: example", "```", "b"]) == [
        False, True, True, True, False]
    # A form feed is a line break to `splitlines()` and not to the caller.
    assert rr.fence_flags(["x\x0c```", "y"]) == [False, False]
    with pytest.raises(rr.UnclosedFence):
        rr.fence_flags(["```", "never closed"])


def test_an_annotated_none_shortened_to_none_is_not_an_emptied_field():
    base = registry(issue(106, Spec="none (a measurement is not a design)"))
    assert rr.regressions(base, registry(issue(106, Spec="none"))) == []


def test_a_field_is_read_from_the_metadata_block_not_the_body():
    """The merge dropped `- PR: #5`; a `- PR:` bullet in the body's notes
    must not stand in for it."""
    notes = "#### Notes\n\n- PR: see #5 for the history\n\n---\n\n"
    base = registry(issue(1, "doing", PR="#5").replace("---\n\n", notes))
    merged = registry(issue(1, "doing").replace("---\n\n", notes))
    assert rr.parse(merged)[0]["ISSUE-001"]["PR"] == ""
    assert rr.regressions(base, merged) == [
        "ISSUE-001: PR went from '#5' on the target to '(empty)' in the "
        "merged file"]


def test_this_repositorys_registry_parses_to_one_record_per_header():
    """Every `### ISSUE-N:` header in the real file yields a record with a
    Status — the parser is not silently reading a subset."""
    text = (REPO / "issues.md").read_text(encoding="utf-8")
    issues, board = rr.parse(text)
    assert len(issues) > 100 and len(board) > 100
    assert [k for k, v in issues.items() if not v["Status"]] == []


# ── the command line ─────────────────────────────────────────────────────

def _cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args],
                          capture_output=True, text=True)


def _write(tmp_path: Path, name: str, text: str) -> str:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_cli_exits_1_and_names_the_issue_and_both_values(tmp_path):
    base = _write(tmp_path, "base.md", registry(issue(131, "done")))
    merged = _write(tmp_path, "merged.md", registry(issue(131, "backlog")))
    result = _cli(base, merged)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "1 record(s) moved backwards" in result.stdout
    assert "ISSUE-131: Status went from 'done' on the target to 'backlog'" in result.stdout


def test_cli_exits_0_on_a_forward_change(tmp_path):
    base = _write(tmp_path, "base.md", registry(issue(1, "backlog")))
    merged = _write(tmp_path, "merged.md", registry(issue(1, "done", PR="#9"), issue(2)))
    result = _cli(base, merged)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "no record moved backwards" in result.stdout


@pytest.mark.parametrize("make_base", [
    lambda tmp: str(tmp / "absent.md"),
    # A base with no issue section is "nothing to compare", not a pass.
    lambda tmp: _write(tmp, "empty.md", "# Issues\n"),
])
def test_cli_exits_2_when_it_could_not_compare(tmp_path, make_base):
    merged = _write(tmp_path, "merged.md", registry(issue(1)))
    result = _cli(make_base(tmp_path), merged)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "no record moved backwards" not in result.stdout


@pytest.mark.parametrize("unclosed", ["base", "merged"])
def test_cli_exits_2_when_a_fence_never_closes(tmp_path, unclosed):
    """PR #230 review: the issues after it would be skipped, and a deleted
    ISSUE-002 read as a clean pass."""
    broken = registry(issue(1, "done").replace("Text.\n", "Text.\n\n```\nopen\n"),
                      issue(2, "done"))
    whole = registry(issue(1, "done"), issue(2, "done"))
    base = _write(tmp_path, "base.md", broken if unclosed == "base" else whole)
    merged = _write(tmp_path, "merged.md", broken if unclosed == "merged" else whole)
    result = _cli(base, merged)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "is never closed" in result.stderr
    assert "no record moved backwards" not in result.stdout


@pytest.mark.parametrize("merged_text,why", [
    # The stale copy second: the first copy alone would read as intact.
    (registry(issue(1, "done"), issue(1, "backlog")), "ISSUE-001 has more than one section"),
    (registry("<<<<<<< HEAD\n" + issue(1, "done") + "=======\n"
              + issue(1, "backlog") + ">>>>>>> b\n"), "merge conflict marker"),
    (registry(issue(1, "done")) + ">>>>>>> branch\n", "merge conflict marker"),
])
def test_cli_exits_2_on_a_record_with_two_candidate_values(tmp_path, merged_text, why):
    base = _write(tmp_path, "base.md", registry(issue(1, "done")))
    merged = _write(tmp_path, "merged.md", merged_text)
    result = _cli(base, merged)
    assert result.returncode == 2, result.stdout + result.stderr
    assert why in result.stderr
    assert "no record moved backwards" not in result.stdout


def test_a_conflict_marker_or_second_header_quoted_in_a_fence_is_readable():
    quoted = "```\n<<<<<<< HEAD\n### ISSUE-001: quoted\n>>>>>>> b\n```\n"
    text = registry(issue(1).replace("Text.\n", "Text.\n\n" + quoted))
    assert rr.unreadable(text) == ""


def test_this_repositorys_registry_is_readable():
    assert rr.unreadable((REPO / "issues.md").read_text(encoding="utf-8")) == ""


def test_cli_exits_2_on_the_wrong_number_of_arguments():
    assert _cli("one").returncode == 2


# ── the CI step, replayed on a real merge commit ─────────────────────────

def _ci_step_commands() -> str:
    """The `run:` block of the CI step that calls the script."""
    text = CI_YML.read_text(encoding="utf-8")
    match = re.search(
        r"- name: [^\n]*\(ISSUE-143\)\n(?P<head>(?: {8}[^\n]*\n)*?) {8}run: \|\n"
        r"(?P<body>(?: {10}[^\n]*\n|\n)+)", text)
    assert match, "ci.yml has no ISSUE-143 step with a `run: |` block"
    assert "github.event_name == 'pull_request'" in match.group("head"), (
        "the step must run on pull requests, where HEAD is the merge commit")
    return "\n".join(line[10:] for line in match.group("body").splitlines())


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(cwd), check=True,
                          capture_output=True, text=True).stdout.strip()


def _merge_commit(tmp_path: Path, branch_resolution: str) -> Path:
    """A repo whose HEAD is a merge of `branch` into `main`, as
    `actions/checkout` leaves a pull request. `main` marked ISSUE-131 done
    after the fork; the branch edited the same line, and resolved the
    conflict with `branch_resolution` as its issues.md."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.email", "p@example.com"), ("user.name", "P"),
                       ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)
    (repo / "scripts").mkdir()
    (repo / "scripts" / "registry_regression.py").write_text(SCRIPT.read_text())
    (repo / "issues.md").write_text(registry(issue(131, "doing"), issue(132)))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "checkout", "-q", "-b", "branch")
    (repo / "issues.md").write_text(registry(issue(131, "doing", Branch="b"), issue(132)))
    _git(repo, "commit", "-q", "-am", "branch: its own view")
    _git(repo, "checkout", "-q", "main")
    (repo / "issues.md").write_text(registry(issue(131, "done", PR="#182"), issue(132)))
    _git(repo, "commit", "-q", "-am", "registry: ISSUE-131 done")
    # The branch takes main in and keeps ITS copy of the file.
    _git(repo, "checkout", "-q", "branch")
    subprocess.run(["git", "merge", "-q", "main"], cwd=str(repo), capture_output=True)
    (repo / "issues.md").write_text(branch_resolution)
    _git(repo, "commit", "-q", "-am", "merge main")
    # What the pull request's merge ref is: main + branch.
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge ref", "branch")
    return repo


def _run_ci_step(repo: Path) -> subprocess.CompletedProcess:
    commands = _ci_step_commands().replace("uv run python3", sys.executable)
    return subprocess.run(["bash", "-eo", "pipefail", "-c", commands],
                          cwd=str(repo), capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin:/usr/local/bin",
                               "RUNNER_TEMP": str(repo.parent)})


def test_the_ci_step_refuses_a_merge_that_kept_the_branchs_older_copy(tmp_path):
    repo = _merge_commit(tmp_path, registry(issue(131, "doing", Branch="b"), issue(132)))
    result = _run_ci_step(repo)
    out = result.stdout + result.stderr
    assert result.returncode == 1, out
    assert "ISSUE-131: Status went from 'done' on the target to 'doing'" in out
    assert "ISSUE-131: PR went from '#182' on the target to '(empty)'" in out


def test_the_ci_step_passes_a_merge_that_kept_the_targets_lines(tmp_path):
    repo = _merge_commit(
        tmp_path, registry(issue(131, "done", PR="#182", Branch="b"), issue(132)))
    result = _run_ci_step(repo)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "no record moved backwards" in result.stdout
