"""ISSUE-162 item 2: the checkpoints find an issue's IMPLEMENTATION worktree
even when its `-spec` worktree also exists.

`git worktree list` orders worktrees by name, so `issue-ISSUE-007-spec` came
first whenever the implementation slug sorted after "spec". Real worktrees,
both creation orders, both sides of the sort.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import verify_checkpoint as vc  # noqa: E402

ENV = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1"}


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(cwd), check=True,
                   capture_output=True, text=True, env=ENV)


def _repo(tmp_path: Path, *branches: str, recorded: str = "") -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "issues.md").write_text(
        f"# Issues\n\n### ISSUE-007: Thing\n- Status: doing\n"
        f"- Branch: {recorded}\n- PR:\n", encoding="utf-8")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "-c", "user.email=p@e", "-c", "user.name=p",
         "commit", "-q", "--allow-empty", "-m", "i")
    for b in branches:
        _git(root, "worktree", "add", "-q", "-b", b,
             str(root / ".worktrees" / b.replace("/", "-")))
    return root


def _lookup(root: Path, monkeypatch, *, review: bool = False) -> str | None:
    monkeypatch.chdir(root)
    path, error = vc._worktree_lookup("ISSUE-007",
                                      follow_recorded_branch=review)
    assert error is None
    return None if path is None else Path(path).name


SPEC = "issue/ISSUE-007-spec"


@pytest.mark.parametrize("impl", ["issue/ISSUE-007-tighten-x",
                                  "issue/ISSUE-007-do-thing"],
                         ids=["sorts-after-spec", "sorts-before-spec"])
@pytest.mark.parametrize("spec_first", [True, False],
                         ids=["spec-created-first", "impl-created-first"])
def test_the_implementation_worktree_wins(tmp_path, monkeypatch, impl,
                                          spec_first):
    order = (SPEC, impl) if spec_first else (impl, SPEC)
    root = _repo(tmp_path, *order)
    assert _lookup(root, monkeypatch) == impl.replace("/", "-")


def test_a_lone_spec_worktree_is_still_found(tmp_path, monkeypatch):
    """Unchanged behaviour: when only the -spec worktree exists, it is the
    issue's worktree."""
    root = _repo(tmp_path, SPEC)
    assert _lookup(root, monkeypatch) == "issue-ISSUE-007-spec"


def test_a_slug_that_merely_starts_with_spec_is_an_implementation(
        tmp_path, monkeypatch):
    """`-spec` is the whole suffix, not a prefix: `-specify-x` is real work."""
    root = _repo(tmp_path, SPEC, "issue/ISSUE-007-specify-x")
    assert _lookup(root, monkeypatch) == "issue-ISSUE-007-specify-x"


@pytest.mark.parametrize("recorded, expected", [
    (SPEC, "issue-ISSUE-007-spec"),
    ("issue/ISSUE-007-do-thing", "issue-ISSUE-007-do-thing"),
    ("issue/ISSUE-007-gone", "issue-ISSUE-007-do-thing"),
    (f"origin/{SPEC}", "issue-ISSUE-007-spec"),
    (f"refs/heads/{SPEC}", "issue-ISSUE-007-spec"),
    (f"`{SPEC}` (spec PR)", "issue-ISSUE-007-spec"),
], ids=["records-spec", "records-impl", "records-a-branch-with-no-worktree",
        "origin-prefix", "refs-heads-prefix", "trailing-note"])
def test_a_review_phase_follows_the_recorded_Branch(tmp_path, monkeypatch,
                                                    recorded, expected):
    """PR #199 review: reviewing the SPEC PR while the implementation
    worktree exists must read the spec tree — the record says which."""
    root = _repo(tmp_path, SPEC, "issue/ISSUE-007-do-thing", recorded=recorded)
    assert _lookup(root, monkeypatch, review=True) == expected


def test_an_implement_phase_ignores_a_leftover_spec_Branch(tmp_path,
                                                           monkeypatch):
    """Round 2: /implement fills `Branch:` only when empty, so a spec-phase
    value can outlive the spec phase; implement checkpoints must still read
    the implementation tree."""
    root = _repo(tmp_path, SPEC, "issue/ISSUE-007-tighten-x", recorded=SPEC)
    assert _lookup(root, monkeypatch) == "issue-ISSUE-007-tighten-x"


def test_the_recorded_Branch_of_another_issue_is_not_consulted(
        tmp_path, monkeypatch):
    root = _repo(tmp_path, SPEC, "issue/ISSUE-007-tighten-x")
    with (root / "issues.md").open("a", encoding="utf-8") as f:
        f.write(f"\n### ISSUE-008: Other\n- Branch: {SPEC}\n")
    assert _lookup(root, monkeypatch, review=True) == "issue-ISSUE-007-tighten-x"


@pytest.mark.parametrize("review", [False, True], ids=["implement", "review"])
def test_a_pruned_away_implementation_worktree_is_no_candidate(
        tmp_path, monkeypatch, review):
    """Round 2: its directory deleted without `git worktree prune`, git marks
    it `prunable`; the live -spec worktree is the one left."""
    import shutil
    root = _repo(tmp_path, SPEC, "issue/ISSUE-007-do-thing")
    shutil.rmtree(root / ".worktrees" / "issue-ISSUE-007-do-thing")
    assert _lookup(root, monkeypatch, review=review) == "issue-ISSUE-007-spec"


def test_review_callers_follow_the_record_and_implement_callers_do_not():
    """Which callers follow `Branch:` is the whole decision; pin it."""
    import inspect
    import re
    src = inspect.getsource(vc)
    follow, plain = set(), set()
    for m in re.finditer(r"^def (\w+)\(", src, re.M):
        name = m.group(1)
        end = src.find("\ndef ", m.end())
        body = src[m.end(): end if end != -1 else len(src)]
        if "_find_worktree_path(issue_id, follow_recorded_branch=True)" in body:
            follow.add(name)
        elif "_find_worktree_path(issue_id)" in body:
            plain.add(name)
    assert follow and all(n.startswith("verify_review_")
                          or n == "verify_generic_validate" for n in follow)
    assert plain and all(n.startswith("verify_implement_") for n in plain)
