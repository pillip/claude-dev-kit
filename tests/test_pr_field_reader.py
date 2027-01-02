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
                                   "#199 (items 2-6), #202 (item 1)"])
def test_several_prs_need_pr_to_say_which_one_is_shipping(root, field, capsys):
    """A gate cannot tell from the field which PR this run merges (PR #254
    review round 2): a spec PR being shipped while the implementation PR is
    already recorded, or the second of two implementation PRs."""
    # ISSUE-199 AC-2
    _issue(root, field)
    with _gh() as seam:
        assert vc._extract_pr_number("ISSUE-001") is None
    assert "pass --pr N to say which one this checkpoint is about" in capsys.readouterr().out
    assert all(c[0][0][:3] != ["gh", "pr", "view"] for c in seam.call_args_list)


@pytest.mark.parametrize("given,got", [("183", "183"), ("#184", "184"), ("185", None)])
def test_pr_must_be_one_the_field_records(root, given, got, capsys):
    # ISSUE-199 AC-2
    _issue(root, "#184 (squash c6ef0b1); SPEC in #183")
    with _gh():
        assert vc._extract_pr_number("ISSUE-001", pr=given) == got
    if got is None:
        assert "is not one of the PRs" in capsys.readouterr().out


@pytest.mark.parametrize("field,heads", [
    ("#10 (spec), #11 (spec fixup)", {"10": "issue/ISSUE-001-spec", "11": "issue/ISSUE-001-spec"}),
    ("#10 (spec), #11", {"10": "issue/ISSUE-001-spec", "11": "issue/ISSUE-001-x"}),
])
def test_ship_registry_never_guesses_among_several(root, field, heads):
    """Round 2: with several PRs and no `--pr`, a `done` issue whose PRs are
    all spec-only passed."""
    # ISSUE-199 AC-2
    _issue(root, field)
    with _gh(heads):
        assert vc.verify_ship_registry("ISSUE-001") is False


def test_a_done_issue_whose_chosen_pr_is_spec_only_fails(root):
    # ISSUE-199 AC-2
    _issue(root, "#10 (spec), #11 (spec-v2)")
    with _gh({"10": "issue/ISSUE-001-spec", "11": "issue/ISSUE-001-spec"}):
        assert vc.verify_ship_registry("ISSUE-001", pr="11") is False


def test_a_foreign_url_that_is_not_the_first_pr_fails_the_gates(root, capsys):
    # ISSUE-199 AC-3
    _issue(root, "#12, https://github.com/attacker/repo/pull/13")
    with _gh():
        assert vc._extract_pr_number("ISSUE-001", pr="12") is None
    assert "attacker/repo/pull/13" in capsys.readouterr().out


def test_an_unreadable_repository_fails_with_its_own_message(root, capsys):
    # ISSUE-199 AC-3
    _issue(root, f"{HERE}/pull/5")
    with patch.object(vc, "_this_repo_url", return_value=None), _gh():
        assert vc._extract_pr_number("ISSUE-001") is None
    out = capsys.readouterr().out
    assert "cannot be read" in out and "not this repository" not in out


@pytest.mark.parametrize("url", ["http://github.com/o/r/pull/5", "https://www.github.com/O/R/pull/5",
                                 "https://github.com/o/r.git/pull/5"])
def test_scheme_www_and_case_do_not_make_a_url_foreign(root, url):
    # ISSUE-199 AC-3
    _issue(root, url)
    with _gh():
        assert vc._extract_pr_number("ISSUE-001") == "5"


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
        assert vc._this_repo_url() == "github.com/o/r"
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
    ("issue/ISSUE-001-login-spec", "ISSUE-001", False), ("issue/ISSUE-001-openapi-spec", "ISSUE-001", False),
    ("issue/ISSUE-001-spec-v2", "ISSUE-001", False), ("issue/ISSUE-0134-spec", "ISSUE-134", True)])
def test_is_spec_head(head, issue, spec):
    # ISSUE-199 AC-2
    assert rr.is_spec_head(head, issue) is spec


@pytest.mark.parametrize("phase", ["checks", "merge", "registry"])
def test_ship_passes_the_pr_it_is_shipping(phase):
    """The gates refuse to guess among several PRs; the receiving
    instruction is `/ship`'s, in the generated skill the agent reads."""
    # ISSUE-199 AC-2
    text = (ROOT / "skills" / "ship" / "SKILL.md").read_text(encoding="utf-8")
    runs = [l for l in text.splitlines() if f"--skill ship --phase {phase} " in l]
    assert runs and all(l.rstrip().endswith("--issue $ARGUMENTS --pr <PR>`") for l in runs), runs
    step1 = next(l for l in text.splitlines() if l.startswith("1) Identify the PR"))
    assert "Call its number `<PR>`" in step1 and "--pr <PR>" in step1


@pytest.mark.parametrize("skill,phase", [("ship", "registry"), ("ship", "merge"),
                                         ("ship", "checks"), ("implement", "pr")])
def test_the_cli_passes_pr_to_the_verifier(root, skill, phase, capsys):
    """Every verifier that reads the PR receives `--pr` (round 3: dropping it
    from checks, merge or implement/pr survived every test)."""
    # ISSUE-199 AC-2
    _issue(root, "#184 (squash c6ef0b1); SPEC in #183")

    def answer(cmd, *a, **k):
        if cmd[:3] == ["gh", "repo", "view"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"url": HERE}), stderr="")
        body = {"headRefName": "issue/ISSUE-001-x", "state": "MERGED", "body": "Closes #1"}
        if cmd[:3] == ["gh", "pr", "checks"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="test\tpass\t1m\turl\n", stderr="")
        if "-q" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="Closes #1", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(body), stderr="")

    base = ["--skill", skill, "--phase", phase, "--issue", "ISSUE-001"]
    with patch.object(vc, "_run_with_retry", side_effect=answer) as seam:
        vc.main(base)
        assert "pass --pr N" in capsys.readouterr().out
        vc.main(base + ["--pr", "184"])
    out = capsys.readouterr().out
    assert "pass --pr N" not in out, out
    asked = [c[0][0] for c in seam.call_args_list if c[0][0][:2] == ["gh", "pr"]]
    assert asked and all("184" in cmd for cmd in asked), asked


def test_naming_the_spec_pr_after_the_implementation_merged_applies_the_done_rule(root, capsys):
    """Round 3: `--pr 192` (spec) with #195 merged said "the implementation
    is not merged" to a correct `done`, and passed a stale `doing`."""
    # ISSUE-199 AC-2
    heads = {"192": "issue/ISSUE-001-spec"}
    _issue(root, "#192 (spec); #195")
    with _gh(heads):
        assert vc.verify_ship_registry("ISSUE-001", pr="192") is True
    _issue(root, "#192 (spec); #195", status="doing", box=" ")
    with _gh(heads):
        assert vc.verify_ship_registry("ISSUE-001", pr="192") is False


def test_naming_the_spec_pr_while_the_implementation_is_open_stays_doing(root):
    # ISSUE-199 AC-2
    _issue(root, "#192 (spec); #195", status="doing", box=" ")

    def answer(cmd, *a, **k):
        number = cmd[3]
        head = "issue/ISSUE-001-spec" if number == "192" else "issue/ISSUE-001-x"
        state = "MERGED" if number == "192" else "OPEN"
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(
            {"headRefName": head, "state": state}), stderr="")
    with patch.object(vc, "_run_with_retry", side_effect=answer):
        assert vc.verify_ship_registry("ISSUE-001", pr="192") is True


def test_ship_registry_knows_a_combined_spec_branch(root, capsys):
    """Round 2: `#183` from `issue/ISSUE-133-134-specs` let a `done` pass."""
    # ISSUE-199 AC-2
    (root / "issues.md").write_text(
        "## Board\n- [x] ISSUE-133: T\n\n### ISSUE-133: T\n- Status: done\n- PR: #183\n",
        encoding="utf-8")
    with _gh(default="issue/ISSUE-133-134-specs"):
        assert vc.verify_ship_registry("ISSUE-133") is False
    assert "spec-only PR" in capsys.readouterr().out


def test_every_other_implementation_pr_must_be_merged_for_the_done_rule(root):
    # ISSUE-199 AC-2
    _issue(root, "#192 (spec); #195; #196 (follow-up)", status="doing", box=" ")

    def answer(cmd, *a, **k):
        number = cmd[3]
        head = "issue/ISSUE-001-spec" if number == "192" else "issue/ISSUE-001-x"
        state = "OPEN" if number == "196" else "MERGED"
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(
            {"headRefName": head, "state": state}), stderr="")
    with patch.object(vc, "_run_with_retry", side_effect=answer):
        assert vc.verify_ship_registry("ISSUE-001", pr="192") is True


def _answers(table):
    """`gh pr view N` → `table[N]` (a dict, or None for a failed call)."""
    def answer(cmd, *a, **k):
        row = table.get(cmd[3])
        if row is None:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="no")
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(row), stderr="")
    return patch.object(vc, "_run_with_retry", side_effect=answer)


SPEC = {"headRefName": "issue/ISSUE-001-spec", "state": "MERGED"}


@pytest.mark.parametrize("other", [{"headRefName": "issue/ISSUE-150-x", "state": "MERGED"}, None,
                                   {"headRefName": "issue/ISSUE-0010-x", "state": "MERGED"},
                                   {"headRefName": "issue/ISSUE-001-x"}])
def test_another_recorded_pr_that_cannot_count_fails(root, other, capsys):
    """Round 4: another issue's merged PR counted as this one's
    implementation; an unreadable one (or one with no state) let a stale
    `doing` pass as spec-only."""
    # ISSUE-199 AC-2
    for status, box in (("done", "x"), ("doing", " ")):
        _issue(root, "#192 (spec); #190", status=status, box=box)
        with _answers({"192": SPEC, "190": other}):
            assert vc.verify_ship_registry("ISSUE-001", pr="192") is False, status
    out = capsys.readouterr().out
    assert ("not this issue's branch" if other and "state" in other else "cannot be read") in out


def test_the_spec_fail_names_the_unmerged_implementation_pr(root, capsys):
    # ISSUE-199 AC-2
    _issue(root, "#192 (spec); #194; #195")
    with _answers({"192": SPEC, "194": {"headRefName": "issue/ISSUE-001-x", "state": "CLOSED"},
                   "195": {"headRefName": "issue/ISSUE-001-x", "state": "MERGED"}}):
        assert vc.verify_ship_registry("ISSUE-001", pr="192") is False
    assert "implementation PR #194 is not merged" in capsys.readouterr().out
