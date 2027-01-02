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
    answers: dict[str, dict | None] = {"repo": "https://github.com/o/r"}
    with patch.object(rc, "_gh_pr", side_effect=lambda n, cwd: answers.get(n)) as seam, \
            patch.object(rc, "_this_repo", side_effect=lambda cwd: answers["repo"]):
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
    monkeypatch.setattr(vc, "_this_repo_url", lambda: "https://github.com/o/r")
    with patch.object(vc, "_run_with_retry", return_value=subprocess.CompletedProcess(
            [], 0, stdout=json.dumps({"headRefName": "issue/ISSUE-001-x"}), stderr="")):
        assert vc.verify_ship_registry("ISSUE-001") is True


def test_a_done_issue_with_an_unticked_box_only_gets_the_tick(tmp_path, gh):
    # ISSUE-198 AC-3
    answers, _ = gh
    answers["185"] = MERGED
    text = registry(("done", " ", "#185 (squash eb4ad85)"))
    code, after = run(tmp_path, text, "--apply")
    assert code == 0
    assert after == text.replace("- [ ] ISSUE-001:", "- [x] ISSUE-001:")


@pytest.mark.parametrize("status,answer,why", [
    ("done (merged by hand)", MERGED, "not exactly `done`"),
    ("done", {"state": "MERGED", "headRefName": "issue/ISSUE-001-spec"}, "spec-only"),
    ("done", {"state": "CLOSED", "headRefName": "issue/ISSUE-001-x"}, "closed without merging"),
])
def test_a_done_record_ship_registry_would_reject_is_reported_not_ticked(
        tmp_path, gh, status, answer, why, capsys):
    """Ticking these would leave a record `ship/registry` still rejects
    (PR #252 review)."""
    # ISSUE-198 AC-3
    answers, _ = gh
    answers["42"] = answer
    text = registry((status, " ", "42"))
    code, after = run(tmp_path, text, "--apply")
    out = capsys.readouterr().out
    assert code == 1 and after == text
    assert "REPORT: ISSUE-001:" in out and why in out, out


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
    code, after = run(tmp_path, text, "--apply")
    out = capsys.readouterr().out
    assert code == 1 and after == text
    assert "REPORT: ISSUE-001:" in out and why in out, out


def test_apply_writes_nothing_if_the_file_changed_since_the_plan(tmp_path, gh, capsys):
    # ISSUE-198 AC-2
    answers, _ = gh
    answers["42"] = MERGED
    path = tmp_path / "issues.md"
    text = registry(("doing", " ", "42"))
    path.write_text(text, encoding="utf-8")
    moved = text.replace("- PR: 42", "- PR: 50")
    real_plan = rc.plan

    def plan_then_someone_writes(*a, **k):
        result = real_plan(*a, **k)
        path.write_text(moved, encoding="utf-8")
        return result

    with patch.object(rc, "plan", side_effect=plan_then_someone_writes):
        code = rc.main(["--apply", str(path)])
    assert code == 1 and path.read_text(encoding="utf-8") == moved
    assert "changed while the plan was made" in capsys.readouterr().err


def test_a_doing_issue_with_no_board_line_is_still_finished(tmp_path, gh):
    # ISSUE-198 AC-2
    answers, _ = gh
    answers["42"] = MERGED
    text = registry(("doing", " ", "42")).replace("- [ ] ISSUE-001: T1\n", "")
    code, after = run(tmp_path, text, "--apply")
    assert code == 0 and after == text.replace("- Status: doing", "- Status: done")


def test_a_done_issue_with_no_board_line_is_not_asked_about(tmp_path, gh):
    # ISSUE-198 AC-3
    _answers, seam = gh
    text = registry(("done", " ", "42")).replace("- [ ] ISSUE-001: T1\n", "")
    run(tmp_path, text, "--apply")
    assert seam.call_count == 0


def test_every_board_line_of_a_done_issue_is_ticked(tmp_path, gh):
    # ISSUE-198 AC-3
    answers, _ = gh
    answers["42"] = MERGED
    text = registry(("done", " ", "42")).replace(
        "- [ ] ISSUE-001: T1\n", "- [ ] ISSUE-001: T1\n- [x] ISSUE-001: T1 again\n")
    _code, after = run(tmp_path, text, "--apply")
    assert "- [x] ISSUE-001: T1\n- [x] ISSUE-001: T1 again" in after


def test_crlf_line_endings_are_kept(tmp_path, gh):
    # ISSUE-198 AC-2
    answers, _ = gh
    answers["42"] = MERGED
    text = registry(("doing", " ", "42"), ("backlog", " ", "")).replace("\n", "\r\n")
    path = tmp_path / "issues.md"
    path.write_bytes(text.encode())
    assert rc.main(["--apply", str(path)]) == 0
    expected = text.replace("- [ ] ISSUE-001:", "- [x] ISSUE-001:").replace(
        "- Status: doing\r\n", "- Status: done\r\n", 1)
    assert path.read_bytes() == expected.encode()


@pytest.mark.parametrize("head", ["issue/ISSUE-002-other", "main", ""])
def test_a_pr_merged_from_another_branch_is_reported(tmp_path, gh, head, capsys):
    """The PR must be this issue's (PR #252 review): a foreign head names
    someone else's work."""
    # ISSUE-198 AC-5
    answers, _ = gh
    answers["42"] = {"state": "MERGED", "headRefName": head}
    text = registry(("doing", " ", "42"))
    code, after = run(tmp_path, text, "--apply")
    assert code == 1 and after == text
    assert "not this issue's branch" in capsys.readouterr().out


def test_the_branch_field_is_accepted_as_the_issue_branch(tmp_path, gh):
    # ISSUE-198 AC-2
    answers, _ = gh
    answers["42"] = {"state": "MERGED", "headRefName": "feature/custom"}
    text = registry(("doing", " ", "42")).replace(
        "- Branch: issue/ISSUE-001-x", "- Branch: feature/custom")
    code, after = run(tmp_path, text, "--apply")
    assert code == 0 and "- Status: done" in after


def test_a_pull_url_in_this_repository_is_asked_about_by_number(tmp_path, gh):
    """By number, in this repository, once the URL's repository is checked:
    the ship gates ask the same way (ISSUE-199)."""
    # ISSUE-198 AC-1
    answers, seam = gh
    url = "https://github.com/O/R/pull/5"
    answers["5"] = MERGED
    run(tmp_path, registry(("doing", " ", url)))
    assert seam.call_args[0][0] == "5"


def test_two_status_lines_are_reported_not_rewritten(tmp_path, gh, capsys):
    """`_scan` reads the first non-empty one and `ship/registry` the first:
    no single write satisfies both (PR #252 review round 2)."""
    # ISSUE-198 AC-5
    answers, _ = gh
    answers["42"] = MERGED
    text = registry(("doing", " ", "42")).replace("- Status: doing", "- Status:\n- Status: doing")
    code, after = run(tmp_path, text, "--apply")
    assert code == 1 and after == text
    assert "2 `- Status:` lines" in capsys.readouterr().out


def test_an_empty_head_branch_never_matches(tmp_path, gh, capsys):
    # ISSUE-198 AC-5
    answers, _ = gh
    answers["42"] = {"state": "MERGED", "headRefName": None}
    text = registry(("doing", " ", "42")).replace("- Branch: issue/ISSUE-001-x", "- Branch:")
    code, after = run(tmp_path, text, "--apply")
    assert code == 1 and after == text


def test_issue_1_does_not_claim_issue_10s_branch(tmp_path, gh, capsys):
    """`issue/ISSUE-001-` is a prefix; `issue/ISSUE-0010-x` is another issue."""
    # ISSUE-198 AC-5
    answers, _ = gh
    answers["42"] = {"state": "MERGED", "headRefName": "issue/ISSUE-0010-x"}
    text = registry(("doing", " ", "42")).replace("- Branch: issue/ISSUE-001-x", "- Branch:")
    code, after = run(tmp_path, text, "--apply")
    assert code == 1 and after == text
    assert "not this issue's branch" in capsys.readouterr().out


@pytest.mark.parametrize("repo", ["https://github.com/someone/other-kit-project",
                                  "https://evil.example/o/r", None])
def test_a_pull_url_in_another_repository_is_reported(tmp_path, gh, repo, capsys):
    """`None`: `gh repo view` failed, so the URL's repository is unknown."""
    # ISSUE-198 AC-5
    answers, seam = gh
    answers["repo"] = repo
    url = "https://github.com/o/r/pull/5"
    answers["5"] = MERGED
    text = registry(("doing", " ", url))
    code, after = run(tmp_path, text, "--apply")
    out = capsys.readouterr().out
    assert code == 1 and after == text and seam.call_count == 0
    assert ("cannot be read" if repo is None else "not this repository") in out, out


def test_a_spec_only_pr_prints_a_note_and_exits_0(tmp_path, gh, capsys):
    # ISSUE-198 AC-4
    answers, _ = gh
    answers["42"] = {"state": "MERGED", "headRefName": "issue/ISSUE-001-spec"}
    code, _after = run(tmp_path, registry(("doing", " ", "42")), "--apply")
    out = capsys.readouterr().out
    assert code == 0 and "NOTE: ISSUE-001: PR #42 is spec-only — stays doing" in out


def test_a_write_error_exits_2_and_leaves_the_file(tmp_path, gh, capsys):
    # ISSUE-198 AC-5
    answers, _ = gh
    answers["42"] = MERGED
    path = tmp_path / "issues.md"
    text = registry(("doing", " ", "42"))
    path.write_text(text, encoding="utf-8")
    with patch.object(rc.os, "replace", side_effect=PermissionError("read-only")):
        assert rc.main(["--apply", str(path)]) == 2
    assert path.read_text(encoding="utf-8") == text
    assert "cannot write" in capsys.readouterr().err


def test_a_clean_run_exits_0_and_says_so(tmp_path, gh, capsys):
    # ISSUE-198 AC-1
    code, _ = run(tmp_path, registry(("done", "x", "7"), ("backlog", " ", "")))
    assert code == 0 and "Nothing to reconcile" in capsys.readouterr().out


def test_only_the_board_line_is_ticked_not_a_body_checklist(tmp_path, gh):
    # ISSUE-198 AC-2
    answers, _ = gh
    answers["42"] = MERGED
    text = registry(("doing", " ", "42")).replace(
        "#### Goal\n\nx\n", "#### Goal\n\n- [ ] ISSUE-001: a body line, not the Board\n")
    _code, after = run(tmp_path, text, "--apply")
    assert "- [ ] ISSUE-001: a body line, not the Board" in after
    assert "- [x] ISSUE-001: T1" in after


@pytest.mark.parametrize("field,number", [
    ("249", "249"), ("#185 (squash eb4ad85)", "185"), ("https://github.com/o/r/pull/216", "216"),
    ("tbd", None), ("2026-12-01 merged as #77", "77"), ("other/repo#12", None),
    # Several PRs: `pr_number` names one only when the field does.
    ("#12, #13", None), ("https://github.com/o/r/pull/12, again https://github.com/o/r/pull/12", "12"),
    ("[#12](https://github.com/o/r/pull/12)", "12")])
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
    assert set(status_line) == {iid for iid, f in details.items() if f["Status"]}
    for iid, index in status_line.items():
        assert lines[index].split(":", 1)[1].strip() == details[iid]["Status"]


def test_locate_takes_the_first_status_line_of_the_metadata():
    # ISSUE-198 AC-2
    text = registry(("doing", " ", "42")).replace("- Status: doing", "- Status: doing\n- Status: done")
    status_line, _ = rr.locate(text)
    assert rr.lines_of(text)[status_line["ISSUE-001"]] == "- Status: doing"


def test_only_the_board_the_readers_read_is_ticked(tmp_path, gh):
    """A second `## Board` after the details (an archive, a copy) is not THE
    Board: `board_entries` reads the one ahead of the first issue."""
    # ISSUE-198 AC-2
    answers, _ = gh
    answers["42"] = MERGED
    # The later Board is LONGER, so only the ahead-of-the-first-issue rule
    # keeps it from being chosen.
    text = registry(("doing", " ", "42")) + (
        "## Board\n\n- [ ] ISSUE-001: stale copy\n- [ ] ISSUE-002: x\n- [ ] ISSUE-003: y\n")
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


def test_the_repo_seam_runs_gh_repo_view(tmp_path, monkeypatch):
    # ISSUE-198 AC-5
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "gh"
    fake.write_text('#!/bin/sh\necho "$*" > "$GH_LOG"\necho \'{"url": "https://github.com/Pillip/Kit/"}\'\n')
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("GH_LOG", str(tmp_path / "log"))
    assert rc._this_repo(tmp_path) == "github.com/pillip/kit"
    assert (tmp_path / "log").read_text().split() == ["repo", "view", "--json", "url"]
    fake.write_text("#!/bin/sh\nexit 1\n")
    assert rc._this_repo(tmp_path) is None


def _both(answers, first, second):
    answers["12"], answers["13"] = first, second


@pytest.mark.parametrize("second,planned", [
    ({"state": "OPEN", "headRefName": "issue/ISSUE-001-part2"}, False),
    ({"state": "MERGED", "headRefName": "issue/ISSUE-001-part2"}, True),
])
def test_every_implementation_pr_must_be_merged(tmp_path, gh, second, planned, capsys):
    """PR #254 review: `#12 (items 2-6), #13 (item 1)` with #13 open is not
    finished — the first PR named being merged is not enough."""
    # ISSUE-198 AC-4
    answers, seam = gh
    _both(answers, {"state": "MERGED", "headRefName": "issue/ISSUE-001-part1"}, second)
    text = registry(("doing", " ", "#12 (items 2-6), #13 (item 1)"))
    code, after = run(tmp_path, text, "--apply")
    assert [c[0][0] for c in seam.call_args_list] == ["12", "13"]
    assert (after != text) is planned and code == 0
    if planned:
        assert "PR #12, #13 merged" in capsys.readouterr().out


def test_a_spec_pr_listed_first_is_set_aside(tmp_path, gh):
    # ISSUE-198 AC-4
    answers, _ = gh
    _both(answers, {"state": "MERGED", "headRefName": "issue/ISSUE-001-spec"},
          {"state": "OPEN", "headRefName": "issue/ISSUE-001-x"})
    text = registry(("doing", " ", "SPEC #12; impl #13"))
    _code, after = run(tmp_path, text, "--apply")
    assert after == text                       # the implementation PR is open


def test_a_closed_pr_among_several_says_to_remove_it(tmp_path, gh, capsys):
    # ISSUE-198 AC-5
    answers, _ = gh
    _both(answers, {"state": "CLOSED", "headRefName": "issue/ISSUE-001-x"},
          {"state": "MERGED", "headRefName": "issue/ISSUE-001-x"})
    text = registry(("doing", " ", "#12 → #13 (reopened)"))
    code, after = run(tmp_path, text, "--apply")
    out = capsys.readouterr().out
    assert code == 1 and after == text and "remove the closed one from `PR:`" in out, out


def test_a_markdown_link_to_another_repository_is_refused(tmp_path, gh, capsys):
    """The link text `#12` starts first; the URL must still be checked."""
    # ISSUE-198 AC-5
    answers, seam = gh
    answers["12"] = MERGED
    text = registry(("doing", " ", "[#12](https://github.com/attacker/repo/pull/12)"))
    code, after = run(tmp_path, text, "--apply")
    assert code == 1 and after == text and seam.call_count == 0
    assert "not this repository" in capsys.readouterr().out


def test_an_abandoned_spec_pr_does_not_hold_back_a_merged_implementation(tmp_path, gh):
    # ISSUE-198 AC-4
    answers, _ = gh
    _both(answers, {"state": "CLOSED", "headRefName": "issue/ISSUE-001-spec"},
          {"state": "MERGED", "headRefName": "issue/ISSUE-001-x"})
    text = registry(("doing", " ", "SPEC #12 (closed); impl #13"))
    code, after = run(tmp_path, text, "--apply")
    assert code == 0 and "- Status: done" in after


def test_a_foreign_url_that_is_not_the_first_pr_is_refused(tmp_path, gh, capsys):
    # ISSUE-198 AC-5
    answers, seam = gh
    _both(answers, MERGED, MERGED)
    text = registry(("doing", " ", "#12, https://github.com/attacker/repo/pull/13"))
    code, after = run(tmp_path, text, "--apply")
    assert code == 1 and after == text and seam.call_count == 0
    assert "attacker/repo/pull/13" in capsys.readouterr().out


@pytest.mark.parametrize("spec_head", ["issue/ISSUE-001-spec", "issue/ISSUE-001-002-specs"])
def test_a_field_of_only_spec_prs_is_spec_only(tmp_path, gh, spec_head, capsys):
    """PR #254 review round 2: the fallback judged every PR as work when all
    were spec-only, and a combined `-specs` branch then finished the issue."""
    # ISSUE-198 AC-4
    answers, _ = gh
    _both(answers, {"state": "MERGED", "headRefName": spec_head},
          {"state": "MERGED", "headRefName": spec_head})
    text = registry(("doing", " ", "#12 (spec), #13 (spec fix)"))
    code, after = run(tmp_path, text, "--apply")
    assert code == 0 and after == text
    assert "PR #12, #13 are spec-only — stays doing" in capsys.readouterr().out


def test_an_open_pr_on_a_branch_that_only_ends_in_spec_holds_the_issue(tmp_path, gh):
    """`…-openapi-spec` is an implementation branch, not a spec-only one."""
    # ISSUE-198 AC-4
    answers, _ = gh
    _both(answers, {"state": "OPEN", "headRefName": "issue/ISSUE-001-openapi-spec"}, MERGED)
    text = registry(("doing", " ", "#12, #13"))
    _code, after = run(tmp_path, text, "--apply")
    assert after == text


def test_a_second_pr_from_another_issues_branch_is_reported(tmp_path, gh, capsys):
    # ISSUE-198 AC-5
    answers, _ = gh
    _both(answers, MERGED, {"state": "MERGED", "headRefName": "issue/ISSUE-002-y"})
    text = registry(("doing", " ", "#12, #13"))
    code, after = run(tmp_path, text, "--apply")
    assert code == 1 and after == text
    assert "PR #13 is from 'issue/ISSUE-002-y'" in capsys.readouterr().out


def test_a_non_string_head_is_not_a_crash(tmp_path, gh, capsys):
    # ISSUE-198 AC-5
    answers, _ = gh
    answers["42"] = {"state": "MERGED", "headRefName": 7}
    code, _after = run(tmp_path, registry(("doing", " ", "42")), "--apply")
    assert code == 1 and "not this issue's branch" in capsys.readouterr().out


@pytest.mark.parametrize("second,report", [({"state": "OPEN"}, None),
                                           ({"state": "CLOSED"}, "closed without merging")])
def test_an_all_spec_field_waits_for_every_spec_pr(tmp_path, gh, second, report, capsys):
    """Round 3: with every PR spec-only, an open or closed one is judged too."""
    # ISSUE-198 AC-4
    answers, _ = gh
    spec = "issue/ISSUE-001-spec"
    _both(answers, {"state": "MERGED", "headRefName": spec}, {**second, "headRefName": spec})
    text = registry(("doing", " ", "#12, #13"))
    code, after = run(tmp_path, text, "--apply")
    out = capsys.readouterr().out
    assert after == text and "stays doing" not in out
    assert (report in out) if report else out.strip() == "Nothing to reconcile."


def test_a_url_is_compared_by_host_and_path(tmp_path, gh):
    # ISSUE-198 AC-5
    answers, _ = gh
    answers["12"] = MERGED
    text = registry(("doing", " ", "http://www.github.com/O/R/pull/12"))
    code, after = run(tmp_path, text, "--apply")
    assert code == 0 and "- Status: done" in after
