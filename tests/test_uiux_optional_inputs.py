"""ISSUE-142: the `*-uiux` skills name the inputs `/kickoff --issues-only`
does not write as optional, and never recommend a bare `/kickoff` re-run.

Asserted against the GENERATED `SKILL.md` (what the agent reads), for all
three skills. The text is pinned VERBATIM by position (PR #253 review): a
keyword predicate over free prose let a bare "run /kickoff" through in
nine ways, so every line that mentions kickoff is listed here and any other
fails."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_checkpoint as vc  # noqa: E402

SKILLS = ("uiux", "mobile-uiux", "desktop-uiux")

PREREQ = '- `/kickoff` must be run first. What it leaves depends on its mode (ISSUE-142):\n  - `docs/ux_spec.md` (core input — IA, flows, screen inventory) — written in every mode; the one **required** input.\n  - `docs/requirements.md` (functional/non-functional requirements) and `docs/architecture.md` (tech stack reference) — **optional**. Only the default `/kickoff` writes them; `/kickoff --issues-only` does not, because there the PRD is already the detailed spec. When they are absent, use the PRD instead. Their absence is by design, not a failure.\n- The PRD file is supplementary reference, and the primary one when the two optional documents are absent. If `docs/ux_spec.md` is missing, follow Phase 1 step 3.'
STEP1 = "1) Read kickoff outputs:\n   - `docs/ux_spec.md` (**required**) — extract screen inventory, IA, flows\n   - `docs/requirements.md` (**optional** — not written by `/kickoff --issues-only`; when absent, take UI elements and NFRs from the PRD's functional and non-functional sections) — identify UI elements from functional requirements\n   - `docs/architecture.md` (**optional** — not written by `/kickoff --issues-only`; when absent, take the tech stack and API endpoints from the PRD, or from existing code) — confirm tech stack, API endpoints\n   If an optional document is absent, tell the user once, before Phase 2, that it is absent and which source replaces it. It is not an error: continue."
STEP3 = '3) If `docs/ux_spec.md` does not exist:\n   - Stop and tell the user: "Kickoff outputs are missing." Give the remedy that fits the project:\n     - No `issues.md` yet: "Please run `/kickoff PRD.md` first (or `/kickoff PRD.md --issues-only` if the PRD is already the detailed spec)."\n     - `issues.md` already exists: tell the user a re-run is not safe to assume. `/kickoff`\'s Rollback says a re-run overwrites all of its outputs (`docs/ux_spec.md`, `docs/test_plan.md`, `docs/prd_digest.md`, `STATUS.md`, and in the default mode the derived documents). Whether it regenerates `issues.md` is unsettled: `/kickoff` runs the planner in both modes, and `agents/planner.md` step 10 forbids regenerating an existing `issues.md` (ISSUE-200). Ask the user to commit their planning files first, and let them decide.'
EXCEPTION = "   - Exception: if the user explicitly wants to skip kickoff, proceed with PRD only (warn about limited context)."
ERR = '- If `docs/ux_spec.md` not found: stop and give the Phase 1 step 3 remedy (unless the user explicitly opts to skip). A missing `docs/requirements.md` or `docs/architecture.md` is not an error.'
NEW_ISSUES = '- New UI issues are added to `issues.md` by hand. Do NOT re-run `/kickoff` for them: see Phase 1 step 3 for what a re-run overwrites.'
#: uiux only, pre-existing: design work surfaces issues `/kickoff` did not.
UIUX_GAPS = '- However, design work routinely surfaces new screens, components, states, or flows that were not anticipated when `/kickoff` generated `issues.md`. Phase 5.5 step 22.5 detects these gaps and Phase 6 reports them.'


def _skill(name: str) -> str:
    return (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")


def _between(text: str, start: str, end: str) -> str:
    i = text.index(start)
    return text[i:text.index(end, i)]


@pytest.mark.parametrize("skill", SKILLS)
def test_prerequisites_are_pinned(skill):
    # ISSUE-142 AC-1
    text = _skill(skill)
    assert _between(text, "- `/kickoff` must be run first.", "\n\n## Algorithm") == PREREQ


@pytest.mark.parametrize("skill", SKILLS)
def test_phase1_step1_names_the_two_documents_optional_with_a_fallback(skill):
    # ISSUE-142 AC-1
    assert _between(_skill(skill), "1) Read kickoff outputs", "\n2) Read PRD") == STEP1


@pytest.mark.parametrize("skill", SKILLS)
def test_the_missing_outputs_remedy_is_pinned(skill):
    # ISSUE-142 AC-2
    text = _skill(skill)
    assert _between(text, "3) If `docs/ux_spec.md` does not exist:", "\n   - Exception:") == STEP3
    assert ERR in text.splitlines()


@pytest.mark.parametrize("skill", SKILLS)
def test_every_line_that_mentions_kickoff_is_one_of_these(skill):
    """With or without backticks, any verb: a line naming kickoff that is
    not in this list is a new recommendation nobody reviewed."""
    # ISSUE-142 AC-2
    text = _skill(skill)
    body = text[text.index("\n---\n", 4):]          # past the frontmatter
    found = [l for l in body.splitlines() if "kickoff" in l.lower()]
    expected = [l for l in (PREREQ + "\n" + STEP1 + "\n" + STEP3).splitlines()
                if "kickoff" in l.lower()] + [EXCEPTION]
    if skill == "uiux":
        expected.append(UIUX_GAPS)
    expected.append(NEW_ISSUES)
    assert found == expected


def test_kickoff_no_longer_reports_the_uiux_inputs_as_required():
    # ISSUE-142 AC-1
    step8 = _skill("kickoff")
    step8 = step8[step8.index("8) Report summary"):]
    assert "as required reading" not in step8
    assert ("Their Phase 1 names `docs/requirements.md` and `docs/architecture.md` as optional "
            "and falls back to the PRD when they are absent (ISSUE-142)") in step8


@pytest.mark.parametrize("skill", SKILLS)
def test_the_context_gate_still_needs_only_ux_spec(skill, tmp_path, monkeypatch):
    # ISSUE-142 AC-3
    monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "ux_spec.md").write_text("# UX\n", encoding="utf-8")
    assert vc.VERIFIERS[(skill, "context")]("none") is True
    (tmp_path / "docs" / "ux_spec.md").unlink()
    assert vc.VERIFIERS[(skill, "context")]("none") is False
