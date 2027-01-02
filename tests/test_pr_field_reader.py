"""ISSUE-199: one reader decides which PR a `PR:` field names."""
from __future__ import annotations

import json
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


def _issue(tmp_path, pr, status="done", box="x"):
    (tmp_path / "issues.md").write_text(
        f"## Board\n- [{box}] ISSUE-001: T\n\n### ISSUE-001: T\n- Status: {status}\n"
        f"- Branch: issue/ISSUE-001-x\n- PR: {pr}\n", encoding="utf-8")


def _gh(head="issue/ISSUE-001-x", state="MERGED"):
    return patch.object(vc, "_run_with_retry", return_value=subprocess.CompletedProcess(
        [], 0, stdout=json.dumps({"headRefName": head, "state": state}), stderr=""))


def test_a_squash_annotated_field_is_read_and_its_head_checked(tmp_path, monkeypatch, capsys):
    # ISSUE-199 AC-1
    monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
    _issue(tmp_path, "#185 (squash eb4ad85)")
    with _gh() as seam:
        assert vc.verify_ship_registry("ISSUE-001") is True
    assert seam.call_args[0][0][:4] == ["gh", "pr", "view", "185"]
    assert "could not be read" not in capsys.readouterr().out


def test_a_squash_annotated_spec_only_pr_is_now_caught(tmp_path, monkeypatch):
    """The check the unreadable field used to skip: a `done` issue whose PR
    is its spec-only PR fails."""
    # ISSUE-199 AC-1
    monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
    _issue(tmp_path, "#185 (squash eb4ad85)")
    with _gh(head="issue/ISSUE-001-spec"):
        assert vc.verify_ship_registry("ISSUE-001") is False


def test_the_first_pr_named_is_the_issues_in_both_tools(tmp_path, monkeypatch):
    # ISSUE-199 AC-2
    field = "#184 (squash c6ef0b1); SPEC in #183"
    monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
    _issue(tmp_path, field)
    with _gh() as seam:
        vc.verify_ship_registry("ISSUE-001")
    assert seam.call_args[0][0][3] == "184"
    assert rc.pr_number(field) == "184"


@pytest.mark.parametrize("url", ["https://github.com/o/r/pull/42",
                                 "https://evil.example/attacker/repo/pull/42"])
def test_the_ship_gates_ask_this_repository_by_number(tmp_path, monkeypatch, url):
    """A URL handed to `gh` as written would let the author-writable field
    point the merge gate at another repository's PR."""
    # ISSUE-199 AC-3
    monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
    _issue(tmp_path, url)
    with _gh() as seam:
        vc.verify_ship_merge("ISSUE-001")
    assert seam.call_args[0][0][:4] == ["gh", "pr", "view", "42"]


def test_both_tools_read_the_same_pr_from_every_field_of_this_registry(monkeypatch, capsys):
    # ISSUE-199 AC-4
    monkeypatch.setattr(vc, "_repo_root", lambda: ROOT)
    issues = rr.parse((ROOT / "issues.md").read_text(encoding="utf-8"))[0]
    fields = {iid: f["PR"] for iid, f in issues.items() if not rr._unset(f["PR"])}
    assert len(fields) > 100
    differ = {iid: (vc._extract_pr_number(iid), rc.pr_number(pr))
              for iid, pr in fields.items() if vc._extract_pr_number(iid) != rc.pr_number(pr)}
    assert differ == {}
    # Every recorded field names a PR.
    assert all(rc.pr_number(pr) for pr in fields.values()), \
        [iid for iid, pr in fields.items() if not rc.pr_number(pr)]


@pytest.mark.parametrize("field,ref", [
    ("249", "249"), ("#185 (squash eb4ad85)", "185"),
    ("https://github.com/o/r/pull/216", "https://github.com/o/r/pull/216"),
    ("see https://github.com/o/r/pull/9 then #3", "https://github.com/o/r/pull/9"),
    ("#3 then https://github.com/o/r/pull/9", "3"),
    ("https://github.com/o/r/pull/12#discussion_r99", "https://github.com/o/r/pull/12#discussion_r99"),
    ("2026-12-01 merged", None), ("squash eb4ad85", None), ("other/repo#12", None), ("PR#12", None),
])
def test_pr_ref_reads_the_first_pr_the_field_names(field, ref):
    # ISSUE-199 AC-2
    assert rr.pr_ref(field) == ref
