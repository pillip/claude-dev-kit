"""ISSUE-142: the `*-uiux` skills name the inputs `/kickoff --issues-only`
does not produce as optional, and never recommend a bare `/kickoff` re-run.

Asserted against the GENERATED `SKILL.md` (what the agent reads), for all
three skills — the rule has to hold in every sibling."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_checkpoint as vc  # noqa: E402

SKILLS = ("uiux", "mobile-uiux", "desktop-uiux")


def _skill(name: str) -> str:
    return (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")


def _phase1_step1(text: str) -> str:
    start = text.index("### Phase 1")
    block = text[start:]
    return block[block.index("1) Read kickoff outputs"):block.index("\n2) ")]


@pytest.mark.parametrize("skill", SKILLS)
def test_phase1_names_the_two_documents_optional_with_a_fallback(skill):
    # ISSUE-142 AC-1
    step = _phase1_step1(_skill(skill))
    assert "(required)" not in step.split("\n", 1)[0], "the header still calls all three required"
    for doc, fallback in (("docs/requirements.md", "PRD"), ("docs/architecture.md", "docs/prd_digest.md")):
        line = next(l for l in step.splitlines() if f"`{doc}`" in l)
        assert "**optional**" in line and "--issues-only" in line and fallback in line, line
    ux = next(l for l in step.splitlines() if "`docs/ux_spec.md`" in l)
    assert "**required**" in ux, ux


@pytest.mark.parametrize("skill", SKILLS)
def test_prerequisites_say_the_absence_is_by_design(skill):
    # ISSUE-142 AC-1
    text = _skill(skill)
    pre = text[text.index("## Prerequisites"):text.index("## Algorithm")]
    assert "**optional**" in pre and "never does" in pre and "by design" in pre, pre


_KICKOFF_RE = re.compile(r"[^\n]*`/kickoff[^`]*`[^\n]*")


@pytest.mark.parametrize("skill", SKILLS)
def test_no_line_recommends_a_bare_kickoff_rerun(skill):
    """Every line that tells the user to run or re-run `/kickoff` either says
    what a default re-run overwrites, is the fresh-project remedy (no
    `issues.md` yet), or forbids the re-run."""
    # ISSUE-142 AC-2
    text = _skill(skill)
    offenders = []
    for line in _KICKOFF_RE.findall(text):
        lower = line.lower()
        if not re.search(r"\b(run|re-run|rerun)\b", lower):
            continue
        if ("resets" in lower or "no `issues.md` yet" in lower or "do not re-run" in lower
                or "never recommend a bare" in lower or "do not suggest" in lower
                or "must be run first" in lower):
            continue
        offenders.append(line.strip())
    assert offenders == [], offenders


@pytest.mark.parametrize("skill", SKILLS)
def test_the_existing_project_remedy_says_what_a_rerun_overwrites(skill):
    # ISSUE-142 AC-2
    text = _skill(skill)
    line = next(l for l in text.splitlines() if "`issues.md` already exists" in l)
    assert "resets issue numbering, Status, GH-Issue and PR" in line, line
    assert "--issues-only" in line and "rewrites `issues.md`" in line, line


@pytest.mark.parametrize("skill", SKILLS)
def test_the_context_gate_still_needs_only_ux_spec(skill, tmp_path, monkeypatch, capsys):
    # ISSUE-142 AC-3
    monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "ux_spec.md").write_text("# UX\n", encoding="utf-8")
    assert vc.VERIFIERS[(skill, "context")]("none") is True
    (tmp_path / "docs" / "ux_spec.md").unlink()
    assert vc.VERIFIERS[(skill, "context")]("none") is False


@pytest.mark.parametrize("skill", SKILLS)
def test_new_ui_issues_are_added_by_hand_not_by_a_kickoff_rerun(skill):
    """Design work that finds new screens adds issues; it never re-runs
    `/kickoff` (uiux already said so; mobile and desktop offered it)."""
    # ISSUE-142 AC-2
    text = _skill(skill)
    lines = [l for l in text.splitlines() if "re-run `/kickoff`" in l.lower() or "re-run `/kickoff" in l]
    assert lines and all(re.search(r"do not re-run|never recommend", l, re.I) for l in lines), lines
