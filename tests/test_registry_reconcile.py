"""ISSUE-198: finish the record of a PR merged outside /ship."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import registry_reconcile as rc  # noqa: E402
import registry_regression as rr  # noqa: E402
import verify_checkpoint as vc  # noqa: E402


def registry(*issues: tuple[str, str, str]) -> str:
    """`(status, box, pr)` per issue, numbered from 1."""
    board = "".join(f"- [{box}] ISSUE-{n:03d}: T{n}\n" for n, (_s, box, _p) in enumerate(issues, 1))
    details = "".join(
        f"### ISSUE-{n:03d}: T{n}\n\n- Status: {s}\n- Branch: issue/ISSUE-{n:03d}-x\n- PR: {p}\n\n"
        f"#### Goal\n\nx\n\n---\n\n" for n, (s, _b, p) in enumerate(issues, 1))
    return f"# Issues\n\n## Board\n\n{board}\n## Issue Detail\n\n{details}"


@pytest.fixture()
def gh():
    """PR number -> `gh pr view` answer (None: gh cannot say)."""
    answers: dict[str, dict | None] = {}
    with patch.object(rc, "_gh_pr", side_effect=lambda n, cwd: answers.get(n)) as seam:
        yield answers, seam


def run(tmp_path, text, *flags):
    path = tmp_path / "issues.md"
    path.write_text(text, encoding="utf-8")
    code = rc.main([*flags, str(path)])
    return code, path.read_text(encoding="utf-8")


MERGED = {"state": "MERGED", "headRefName": "issue/ISSUE-001-x"}


def test_a_dry_run_plans_and_writes_nothing(tmp_path, gh, capsys):
    # ISSUE-198 AC-1
    answers, seam = gh
    answers["42"] = MERGED
    text = registry(("doing", " ", "42"))
    code, after = run(tmp_path, text)
    out = capsys.readouterr().out
    assert code == 0 and after == text
    assert "PLAN: ISSUE-001: doing -> done, Board ticked (PR #42 merged from issue/ISSUE-001-x)" in out
    assert seam.call_args[0][0] == "42"


def test_apply_finishes_the_record_and_nothing_else(tmp_path, gh, capsys, monkeypatch):
    # ISSUE-198 AC-2
    answers, _ = gh
    answers["42"] = MERGED
    text = registry(("doing", " ", "https://github.com/o/r/pull/42"), ("backlog", " ", ""))
    code, after = run(tmp_path, text, "--apply")
    assert code == 0
    expected = text.replace("- [ ] ISSUE-001:", "- [x] ISSUE-001:").replace(
        "- Status: doing", "- Status: done", 1)
    assert after == expected
    # ship/registry, the /ship gate, passes on the result.
    monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
    with patch.object(vc, "_run_with_retry", return_value=subprocess.CompletedProcess(
            [], 0, stdout=json.dumps({"headRefName": "issue/ISSUE-001-x"}), stderr="")):
        assert vc.verify_ship_registry("ISSUE-001") is True


def test_a_done_issue_with_an_unticked_box_only_gets_the_tick(tmp_path, gh):
    # ISSUE-198 AC-3
    answers, _ = gh
    answers["185"] = MERGED
    text = registry(("done (merged by hand)", " ", "#185 (squash eb4ad85)"))
    _code, after = run(tmp_path, text, "--apply")
    # The Status line, decoration and all, is untouched.
    assert after == text.replace("- [ ] ISSUE-001:", "- [x] ISSUE-001:")


def test_a_done_and_ticked_issue_is_not_even_asked_about(tmp_path, gh):
    # ISSUE-198 AC-3
    _answers, seam = gh
    text = registry(("done", "x", "7"))
    _code, after = run(tmp_path, text, "--apply")
    assert after == text and seam.call_count == 0


@pytest.mark.parametrize("answer", [
    {"state": "MERGED", "headRefName": "issue/ISSUE-001-spec"},
    {"state": "OPEN", "headRefName": "issue/ISSUE-001-x"},
])
def test_a_spec_only_or_open_pr_is_left_alone(tmp_path, gh, answer, capsys):
    # ISSUE-198 AC-4
    answers, seam = gh
    answers["42"] = answer
    text = registry(("doing", " ", "42"))
    _code, after = run(tmp_path, text, "--apply")
    assert after == text and seam.call_count == 1
    assert "PLAN" not in capsys.readouterr().out


@pytest.mark.parametrize("answer,why", [
    ({"state": "CLOSED", "headRefName": "issue/ISSUE-001-x"}, "closed without merging"),
    (None, "cannot read PR #42 with `gh`"),
])
def test_closed_or_unreadable_is_reported_not_changed(tmp_path, gh, answer, why, capsys):
    # ISSUE-198 AC-5
    answers, _ = gh
    answers["42"] = answer
    text = registry(("doing", " ", "42"))
    _code, after = run(tmp_path, text, "--apply")
    out = capsys.readouterr().out
    assert after == text
    assert f"REPORT: ISSUE-001:" in out and why in out, out


def test_apply_skips_a_record_that_moved_since_the_plan(tmp_path):
    # ISSUE-198 AC-2
    text = registry(("backlog", " ", "42"))
    new, skipped = rc.apply(text, [("ISSUE-001", "done+tick", "x")])
    assert new == text and skipped == ["ISSUE-001"]


def test_only_the_board_line_is_ticked_not_a_body_checklist(tmp_path, gh):
    # ISSUE-198 AC-2
    answers, _ = gh
    answers["42"] = MERGED
    text = registry(("doing", " ", "42")).replace(
        "#### Goal\n\nx\n", "#### Goal\n\n- [ ] ISSUE-001: a body line, not the Board\n")
    _code, after = run(tmp_path, text, "--apply")
    assert "- [ ] ISSUE-001: a body line, not the Board" in after
    assert "- [x] ISSUE-001: T1" in after


@pytest.mark.parametrize("field,number", [("249", "249"), ("#185 (squash eb4ad85)", "185"),
                                          ("https://github.com/o/r/pull/216", "216"), ("tbd", None)])
def test_the_pr_number_is_read_from_each_recorded_shape(field, number):
    # ISSUE-198 AC-1
    assert rc.pr_number(field) == number


def test_the_gh_seam_runs_gh_and_reads_its_json(tmp_path, monkeypatch):
    # ISSUE-198 AC-5
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "gh"
    fake.write_text('#!/bin/sh\necho "$*" > "$GH_LOG"\n'
                    'echo \'{"state": "MERGED", "headRefName": "issue/ISSUE-001-x"}\'\n')
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("GH_LOG", str(tmp_path / "log"))
    assert rc._gh_pr("42", tmp_path) == MERGED
    assert (tmp_path / "log").read_text().split() == [
        "pr", "view", "42", "--json", "state,headRefName"]
    fake.write_text("#!/bin/sh\nexit 1\n")
    assert rc._gh_pr("42", tmp_path) is None


def test_an_unreadable_registry_exits_2(tmp_path, gh):
    # ISSUE-198 AC-5
    code, _ = run(tmp_path, registry(("doing", " ", "42")) + "```\nopen fence\n")
    assert code == 2


def test_locate_agrees_with_the_readers_on_this_repository():
    # ISSUE-198 AC-2
    text = (SCRIPTS.parent / "issues.md").read_text(encoding="utf-8")
    status_line, board_lines = rr.locate(text)
    lines = rr.lines_of(text)
    flat = sorted((i, iid) for iid, ix in board_lines.items() for i in ix)
    assert [iid for _, iid in flat] == [iid for iid, _ in rr.board_entries(text)]
    details = rr.parse(text)[0]
    for iid, index in status_line.items():
        assert lines[index].split(":", 1)[1].strip() == details[iid]["Status"]


def test_only_the_board_the_readers_read_is_ticked(tmp_path, gh):
    """A second `## Board` after the details (an archive, a copy) is not THE
    Board: `board_entries` reads the one ahead of the first issue."""
    # ISSUE-198 AC-2
    answers, _ = gh
    answers["42"] = MERGED
    text = registry(("doing", " ", "42")) + "## Board\n\n- [ ] ISSUE-001: stale copy\n"
    _code, after = run(tmp_path, text, "--apply")
    assert "- [x] ISSUE-001: T1" in after and "- [ ] ISSUE-001: stale copy" in after


def test_the_places_a_hand_merge_happens_name_the_command():
    # ISSUE-198 AC-1
    root = SCRIPTS.parent
    for rel in ("skills/implement/SKILL.md.tmpl", "skills/implement/SKILL.md",
                "docs/troubleshooting.md"):
        text = (root / rel).read_text(encoding="utf-8")
        assert "registry_reconcile.py --apply issues.md" in text, rel
        assert "registry_edit.sh issues.md --" in text, rel
