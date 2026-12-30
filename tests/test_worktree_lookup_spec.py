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


def _lookup(root: Path, monkeypatch) -> str | None:
    monkeypatch.chdir(root)
    path, error = vc._worktree_lookup("ISSUE-007")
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


def test_a_leftover_spec_Branch_record_does_not_redirect_any_phase(
        tmp_path, monkeypatch):
    """PR #199 review rounds 1-3: `Branch:` cannot decide — /implement fills
    it only when empty, so a spec-phase value outlives the spec phase. The
    lookup does not read it; every phase gets the implementation tree."""
    root = _repo(tmp_path, SPEC, "issue/ISSUE-007-tighten-x", recorded=SPEC)
    assert _lookup(root, monkeypatch) == "issue-ISSUE-007-tighten-x"


def test_a_pruned_away_implementation_worktree_is_no_candidate(
        tmp_path, monkeypatch):
    """Its directory deleted without `git worktree prune`, git marks it
    `prunable`; the live -spec worktree is the one left."""
    import shutil
    root = _repo(tmp_path, SPEC, "issue/ISSUE-007-do-thing")
    shutil.rmtree(root / ".worktrees" / "issue-ISSUE-007-do-thing")
    assert _lookup(root, monkeypatch) == "issue-ISSUE-007-spec"


def test_a_lone_pruned_away_worktree_is_none(tmp_path, monkeypatch):
    import shutil
    root = _repo(tmp_path, "issue/ISSUE-007-do-thing")
    shutil.rmtree(root / ".worktrees" / "issue-ISSUE-007-do-thing")
    assert _lookup(root, monkeypatch) is None


def test_the_out_of_flow_case_is_the_one_the_spec_skill_rules_out():
    """The one layout the rule gets wrong (reviewing the SPEC PR while the
    implementation worktree exists) is outside /spec's instruction; pin the
    instruction the code comment relies on."""
    spec_skill = (Path(__file__).resolve().parents[1] / "skills" / "spec"
                  / "SKILL.md.tmpl").read_text(encoding="utf-8")
    assert "for spec-only review before `/implement` runs" in spec_skill
