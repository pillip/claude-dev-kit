"""ISSUE-199: one reader says which PRs a `PR:` field names; the ship gates
choose among several by head branch, asked of THIS repository."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import registry_reconcile as rc  # noqa: E402
import registry_regression as rr  # noqa: E402
import verify_checkpoint as vc  # noqa: E402

HERE = "https://github.com/o/r"


def _issue(tmp_path, pr, status="done", box="x"):
    (tmp_path / "issues.md").write_text(
        f"## Board\n- [{box}] ISSUE-001: T\n\n### ISSUE-001: T\n- Status: {status}\n"
        f"- Branch: issue/ISSUE-001-x\n- PR: {pr}\n", encoding="utf-8")


def _gh(heads: dict[str, str] | None = None, state="MERGED", default="issue/ISSUE-001-x"):
    """`gh pr view N` answers with `heads[N]` (or `default`); `gh repo view`
    with this repository."""
    heads = heads or {}

    def answer(cmd, *a, **k):
        if cmd[:3] == ["gh", "repo", "view"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"url": HERE}), stderr="")
        number = cmd[3]
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(
            {"headRefName": heads.get(number, default), "state": state}), stderr="")
    return patch.object(vc, "_run_with_retry", side_effect=answer)


@pytest.fixture()
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
    return tmp_path


def test_a_squash_annotated_field_is_read_and_its_head_checked(root, capsys):
    # ISSUE-199 AC-1
    _issue(root, "#185 (squash eb4ad85)")
    with _gh() as seam:
        assert vc.verify_ship_registry("ISSUE-001") is True
    assert seam.call_args[0][0][:4] == ["gh", "pr", "view", "185"]
    assert "could not be read" not in capsys.readouterr().out


def test_a_squash_annotated_spec_only_pr_is_now_caught(root):
    # ISSUE-199 AC-1
    _issue(root, "#185 (squash eb4ad85)")
    with _gh(default="issue/ISSUE-001-spec"):
        assert vc.verify_ship_registry("ISSUE-001") is False


@pytest.mark.parametrize("field", ["#184 (squash c6ef0b1); SPEC in #183", "SPEC #183; impl #184",
                                   "#183 (spec), #184 (impl)"])
def test_the_gates_check_the_pr_that_is_not_spec_only_in_any_order(root, field, capsys):
    """PR #254 review: "the first one named" checked the spec PR when it was
    listed first."""
    # ISSUE-199 AC-2
    _issue(root, field)
    with _gh({"183": "issue/ISSUE-001-spec"}) as seam:
        assert vc._extract_pr_number("ISSUE-001") == "184"
    asked = [c[0][0][3] for c in seam.call_args_list]
    assert sorted(asked) == ["183", "184"]
    assert "checking #184" in capsys.readouterr().out


def test_two_implementation_prs_fail_instead_of_choosing(root, capsys):
    # ISSUE-199 AC-2
    _issue(root, "#199 (items 2-6), #202 (item 1)")
    with _gh():
        assert vc._extract_pr_number("ISSUE-001") is None
    assert "2 of them are not spec-only" in capsys.readouterr().out


@pytest.mark.parametrize("url", ["https://github.com/attacker/repo/pull/42",
                                 "https://evil.example/o/r/pull/42",
                                 "[#42](https://github.com/attacker/repo/pull/42)"])
def test_a_url_in_another_repository_fails_the_gates(root, url, capsys):
    """Asked by number here, it would check whatever PR carries that number
    in this repository (PR #254 review: `ship/ci` passed on it)."""
    # ISSUE-199 AC-3
    _issue(root, url)
    with _gh() as seam:
        assert vc.verify_ship_checks("ISSUE-001") is False
    assert all(c[0][0][:3] != ["gh", "pr", "checks"] for c in seam.call_args_list)
    assert "not this repository" in capsys.readouterr().out


def test_a_url_in_this_repository_is_asked_by_number(root):
    # ISSUE-199 AC-3
    _issue(root, f"{HERE}/pull/42")
    with _gh() as seam:
        vc.verify_ship_merge("ISSUE-001")
    assert seam.call_args[0][0][:4] == ["gh", "pr", "view", "42"]


def test_the_repo_seam_reads_gh_repo_view():
    # ISSUE-199 AC-3
    with patch.object(vc, "_run_with_retry", return_value=subprocess.CompletedProcess(
            [], 0, stdout='{"url": "https://GitHub.com/O/R/"}', stderr="")) as seam:
        assert vc._this_repo_url() == HERE.replace("o/r", "o/r")
    assert seam.call_args[0][0] == ["gh", "repo", "view", "--json", "url"]
    with patch.object(vc, "_run_with_retry", return_value=subprocess.CompletedProcess(
            [], 1, stdout="", stderr="no")):
        assert vc._this_repo_url() is None


def test_both_tools_read_the_field_with_the_one_reader():
    """Neither keeps a parser of its own (the two used to disagree on 9 of
    138 fields of this registry)."""
    # ISSUE-199 AC-4
    import inspect
    for fn in (vc._extract_pr_number, rc.plan, rc.pr_number):
        source = inspect.getsource(fn)
        assert "pr_refs(" in source and not re.search(r"\bre\.(search|match|findall|finditer|fullmatch)\(", source), fn.__name__


def test_every_single_pr_field_of_this_registry_reads_the_same_in_both(root):
    # ISSUE-199 AC-4
    text = (ROOT / "issues.md").read_text(encoding="utf-8")
    issues = rr.parse(text)[0]
    single = {iid: f["PR"] for iid, f in issues.items() if len(rr.pr_refs(f["PR"])) == 1}
    assert len(single) > 100
    (root / "issues.md").write_text(text, encoding="utf-8")
    with patch.object(vc, "_this_repo_url", return_value="https://github.com/pillip/claude-dev-kit"):
        differ = {iid: (vc._extract_pr_number(iid), rc.pr_number(pr))
                  for iid, pr in single.items() if vc._extract_pr_number(iid) != rc.pr_number(pr)}
    assert differ == {}


@pytest.mark.parametrize("field,refs", [
    ("249", [("249", None)]),
    ("#185 (squash eb4ad85)", [("185", None)]),
    ("http://github.com/o/r/pull/216", [("216", "http://github.com/o/r")]),
    ("see https://GitHub.com/O/R/pull/9 then #3", [("9", "https://github.com/o/r"), ("3", None)]),
    ("[#12](https://github.com/o/r/pull/12)", [("12", "https://github.com/o/r")]),
    ("https://github.com/a/r/pull/12 https://github.com/b/r/pull/12",
     [("12", "https://github.com/a/r"), ("12", "https://github.com/b/r")]),
    ("https://github.com/o/r/pull/12/files", [("12", "https://github.com/o/r")]),
    ("2026-12-01 merged", []), ("squash eb4ad85", []), ("other/repo#12", []), ("PR#12", []),
    ("#12abc", []), ("see pull/#12", []), ("none (superseded by #12)", []), ("#１２", []),
])
def test_pr_refs_names_every_pr_once_in_order(field, refs):
    # ISSUE-199 AC-2
    assert rr.pr_refs(field) == refs


@pytest.mark.parametrize("head,issue,spec", [
    ("issue/ISSUE-001-spec", "ISSUE-001", True), ("issue/ISSUE-133-134-specs", "ISSUE-133", True),
    ("issue/ISSUE-001-x", "ISSUE-001", False), ("issue/ISSUE-0010-spec", "ISSUE-001", False),
    ("issue/ISSUE-001-spectrum", "ISSUE-001", False), (None, "ISSUE-001", False),
    ("issue/ISSUE-133-134-specs", "ISSUE-134", True), ("issue/ISSUE-133-134-specs", "ISSUE-135", False),
    ("issue/ISSUE-001-login-spec", "ISSUE-001", True), ("issue/ISSUE-0134-x-spec", "ISSUE-134", True)])
def test_is_spec_head(head, issue, spec):
    # ISSUE-199 AC-2
    assert rr.is_spec_head(head, issue) is spec


def test_ship_registry_accepts_any_of_several_implementation_prs(root, capsys):
    """It asks only whether the PR is spec-only; two implementation PRs both
    answer "no" (ISSUE-162's field)."""
    # ISSUE-199 AC-2
    _issue(root, "#199 (items 2-6), #202 (item 1)")
    with _gh():
        assert vc.verify_ship_registry("ISSUE-001") is True
    out = capsys.readouterr().out
    assert "FAIL" not in out and "one of the 2 that are not spec-only" in out, out
