"""ISSUE-134 / SPEC-134 — `/kickoff --issues-only`.

SPEC-134's decision is that the mode changes WHICH checkpoints the skill runs
and that NO gate becomes mode-aware, so almost everything testable here is a
property of the GENERATED `skills/kickoff/SKILL.md` — the artefact the agent
reads — plus one absence assertion standing in for the acceptance criterion the
SPEC amended.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
SKILL = REPO / "skills" / "kickoff" / "SKILL.md"
TMPL = REPO / "skills" / "kickoff" / "SKILL.md.tmpl"

#: The documents `--issues-only` must never create or overwrite. THREE, not
#: four: `docs/ux_spec.md` IS generated, because it is read by three BLOCKING
#: gates outside `/kickoff` — `uiux/context`, `mobile-uiux/context`,
#: `desktop-uiux/context` — and this skill's own last step suggests those
#: skills. The first version skipped all four on a count taken over nine of
#: sixty-three checkpoints and written up as a total.
DERIVED = ("docs/requirements.md", "docs/architecture.md",
           "docs/data_model.md")

#: Generated even in this mode, for the reason above.
KEPT_DOC = "docs/ux_spec.md"

#: `ux_spec.md`'s blocking consumers outside `/kickoff` — the measurement that
#: decided `ux-designer` stays.
UX_SPEC_CONSUMERS = (("uiux", "context"), ("mobile-uiux", "context"),
                     ("desktop-uiux", "context"))

#: The checkpoint invocations the mode skips. `ux-architecture` is NOT run
#: either — it verifies both `ux_spec.md` and `architecture.md`, and only the
#: first exists here — but it is listed separately because the reason differs.
SKIPPED_PHASES = ("requirements", "data-model")

#: The checkpoints the mode still runs.
KEPT_PHASES = ("prd-digest", "planning")


def _flat(text: str) -> str:
    """Prose with whitespace collapsed.

    The template is wrapped markdown, so a sentence the generator emits may be
    split across lines. Asserting on the raw text makes a test fail when the
    prose is merely reflowed, which teaches the next author to assert on
    something weaker instead.
    """
    return re.sub(r"\s+", " ", text)


@pytest.fixture(scope="module")
def skill() -> str:
    return SKILL.read_text(encoding="utf-8")


class TestNoGateReadsTheMode:
    """Stands in for ISSUE-134's AC-4, which SPEC-134 amended rather than met.

    AC-4 as filed pinned the fail-closed direction for "a mode-aware
    checkpoint". There are none, so meeting it literally is impossible and
    satisfying it silently would be worse. This asserts the ABSENCE instead, so
    a later change cannot quietly introduce a gate that relaxes on a line in an
    author-writable file — the defeat SPEC-134 chose the whole design to avoid.
    """

    #: Anything a gate could key the mode off.
    MARKERS = ("issues-only", "Kickoff mode", "kickoff_mode", "ISSUES_ONLY")

    @pytest.mark.parametrize("script", ["verify_checkpoint.py",
                                        "verify_gates.py", "checkpoint.sh"])
    @pytest.mark.parametrize("marker", MARKERS)
    def test_no_verifier_mentions_the_mode(self, script, marker):
        source = (REPO / "scripts" / script).read_text(encoding="utf-8")
        assert marker not in source, (
            f"{script} mentions {marker!r}. SPEC-134's decision is that no gate "
            f"reads the mode: `STATUS.md` is author-writable and this skill is "
            f"told to write it, so a checkpoint keyed on it is disarmed by "
            f"editing one line — and failing closed on an ABSENT marker does "
            f"not help, because the defeat is a present, well-formed one."
        )

    def test_no_verifier_reads_STATUS_md_at_all(self):
        """The narrower fact SPEC-134 measured: `STATUS.md` has no reader among
        the gates today, so the mode line introduces no new trust dependency."""
        for script in ("verify_checkpoint.py", "verify_gates.py"):
            source = (REPO / "scripts" / script).read_text(encoding="utf-8")
            assert "STATUS.md" not in source, (
                f"{script} now reads STATUS.md — if that is intended, SPEC-134's "
                f"trade-off has to be re-decided, not inherited"
            )


class TestTheGeneratedSkillCarriesTheMode:
    """The template is not the artefact the agent reads."""

    def test_the_flag_is_in_the_argument_hint(self, skill):
        """The `argument-hint` LINE, not the frontmatter window.

        The window also holds the `description`, which this change made mention
        the flag — so asserting on the window was satisfied by either source and
        could not tell which one was consulted. Mutation proved it: removing the
        flag from `argument-hint` left the test green.
        """
        hint = next(line for line in skill.splitlines()
                    if line.startswith("argument-hint:"))
        assert "--issues-only" in hint, hint

    def test_the_mode_table_names_every_phase_decision(self, skill):
        modes = skill[skill.index("## Modes"):skill.index("## Algorithm")]
        # A CHECKPOINT row, not any mention: `data-modeler` contains
        # `data-model`, so a whole-section search was satisfied by the Step 4
        # row even after `data-model` was dropped from the checkpoint row.
        # Mutation proved it — fourth instance of substring satisfaction in this
        # file, all of them created by the mode table naming everything.
        checkpoint_rows = " ".join(line for line in modes.splitlines()
                                   if "checkpoint" in line)
        for phase in SKIPPED_PHASES + KEPT_PHASES:
            assert re.search(rf"`{re.escape(phase)}`", checkpoint_rows), (
                f"{phase!r} has no checkpoint row in the mode table:\n"
                f"{checkpoint_rows}"
            )
        for doc in DERIVED + (KEPT_DOC,):
            name = doc.split("/")[-1]
            assert name in modes, f"{name!r} is not in the mode table"

    @pytest.mark.parametrize("step", [
        "requirement-analyst", "architect", "data-modeler"])
    def test_each_skipped_subagent_is_marked_at_its_own_site(self, skill, step):
        """A reader going linearly must not have to remember the table. The
        four skipped subagents appear in two steps and two pairs, so the marking
        is checked per subagent rather than per heading."""
        # Search BELOW the mode table. `skill.index(step)` finds the first
        # mention, which is inside that table — where every row says
        # `--issues-only` — so the assertion was reading the table rather than
        # the step site it is named for. Mutation proved it: deleting Step 4's
        # marking left the test green.
        body = skill[skill.index("## Algorithm"):]
        index = body.index(step)
        window = body[max(0, index - 400):index + 400]
        assert "--issues-only" in window, (
            f"{step} is skipped in this mode but its site below the mode table "
            f"does not say so:\n{window}"
        )

    def test_the_mode_forbids_creating_the_four_documents(self, skill):
        assert "NEVER created or overwritten" in _flat(skill), (
            "AC-1 requires a pre-existing derived doc to be byte-identical "
            "afterwards; the skill must say so in words"
        )

    def test_section_style_prd_refs_are_required_in_this_mode(self, skill):
        """AC-2. The PRD is the only spec this mode has, so a plain `FR-012`
        points at a document that was never generated."""
        planner = skill[skill.index("**planner → `issues.md`**"):]
        planner = planner[:planner.index("**qa-designer")]
        assert "section-style" in _flat(planner), planner
        assert "prd_section.py" in planner or "prd-refs" in planner, planner

    def test_the_mode_line_is_declared_INERT(self, skill):
        assert "Kickoff mode:" in skill
        index = skill.index("Kickoff mode:")
        window = skill[index:index + 400]
        assert "No gate reads this line" in _flat(window), (
            "the mode line must be marked narrative where it is written, not "
            "only in the Modes section: " + window
        )

    def test_the_required_outputs_list_does_not_demand_the_four(self, skill):
        verify = skill[skill.index("7) Verify all required outputs exist:"):]
        verify = verify[:verify.index("8) Report summary")]
        assert "default mode only" in _flat(verify), verify
        for doc in ("docs/test_plan.md", "issues.md", "STATUS.md"):
            assert doc in verify, f"{doc} must still be required: {verify}"

    def test_the_cross_document_checks_skip_absent_inputs(self, skill):
        """An absent input is not a mismatch — reporting one would make the
        mode's ordinary state look like a finding."""
        assert "absent by design" in _flat(skill), (
            "Phase 4's cross-document checks must say what to do when an input "
            "was never generated"
        )


class TestDefaultModeIsUnchanged:
    """AC-5: the mode is opt-in, and nothing about the default path moves."""

    def test_every_checkpoint_invocation_still_exists(self, skill):
        for phase in SKIPPED_PHASES + KEPT_PHASES:
            pattern = re.compile(rf"--phase\s+{re.escape(phase)}"
                                 rf"(?![A-Za-z0-9_-])")
            assert pattern.search(skill), (
                f"the {phase!r} checkpoint invocation is gone. The mode SKIPS "
                f"it conditionally; it must still be there for default mode."
            )

    def test_all_six_subagents_are_still_invoked(self, skill):
        """Below the mode table, which names all six and so satisfies a
        whole-file search even when an invocation is renamed away."""
        body = skill[skill.index("## Algorithm"):]
        for agent in ("requirement-analyst", "ux-designer", "architect",
                      "data-modeler", "planner", "qa-designer"):
            # The INVOCATION shape — `<agent> → <output>` — not a bare mention.
            # Each subagent is also named in its step's checkpoint note ("retry
            # the requirement-analyst subagent"), so a bare search survived
            # renaming the invocation itself. Third instance of the same class
            # in this file; the mode table added by this change made every
            # whole-file search vacuous.
            assert f"{agent} → " in body, (
                f"{agent} is mentioned but no longer invoked with an output in "
                f"the algorithm"
            )

    def test_the_generated_file_is_fresh(self):
        """The template is the source; a hand-edited `SKILL.md` would make every
        assertion above a statement about a file the generator will overwrite."""
        result = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "gen_skills.py"),
             "--dry-run"],
            cwd=str(REPO), capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "fresh" in result.stdout, result.stdout


class TestTheTemplateAndTheSkillAgree:
    def test_the_mode_block_came_from_the_template(self):
        """Guards against someone fixing a failure above by editing the
        generated file."""
        assert "## Modes" in TMPL.read_text(encoding="utf-8")


class TestImplementRunsWithoutTheFourDocuments:
    """ISSUE-134's AC-3, pinned as a regression rather than built as work.

    SPEC-134 measured that NO `/implement` checkpoint reads the four derived
    documents — every `implement/*` phase returns the same verdict with and
    without them. So AC-3 was already true the day it was written. Asserting it
    here is what stops a later change from quietly making the mode's output
    unusable: an `/implement` gate that starts requiring `docs/architecture.md`
    would break every project planned in this mode, and nothing else would say
    so.
    """

    ISSUE = """# Issues

## Board

- [ ] ISSUE-001: Add the thing _(track: platform, P1, 1d — measured; depends on none)_

## Issue Detail

### ISSUE-001: Add the thing

- Track: platform
- UI: false
- Platform: web
- Manual: false
- Spec-Required: false
- Spec: none
- PRD-Ref: PRD.md#1-one
- Priority: P1
- Estimate: 1d
- Status: doing
- Owner:
- Branch:
- GH-Issue:
- PR:
- Depends-On: none

#### Goal
Add the thing.

#### Scope (In/Out)
- In: the thing.
- Out: everything else.

#### Acceptance Criteria (DoD)
- [ ] Given a thing, when it is added, then it exists.
- [ ] Given no thing, when it is absent, then nothing breaks.

#### Rollback
`git revert`.

---
"""

    #: The kit's own template shape — five columns. A three-column matrix is
    #: not what `verify_implement_test_plan` parses, and the way it fails is
    #: itself a defect: see ISSUE-141.
    TEST_PLAN = ("# Test Plan\n\n## Strategy\n\nRisk-based.\n\n"
                 "## Critical Flows\n\n- login\n\n## Risk Matrix\n\n"
                 "| Flow | Likelihood | Impact | Risk | Coverage Level |\n"
                 "|---|---|---|---|---|\n"
                 "| Login | High | High | Critical | unit + e2e |\n")

    @pytest.fixture()
    def issues_only_project(self, tmp_path):
        """What `--issues-only` leaves behind: five artifacts, no derived docs."""
        (tmp_path / "docs").mkdir()
        (tmp_path / "docs" / "prd_digest.md").write_text(
            "# PRD Digest\n\n## Goals\n\n- Ship it.\n\n## Target User\n\n- Dev.\n\n"
            "## Must-have Features\n\n- The thing.\n\n## Key NFRs\n\n- Fast.\n\n"
            "## Scope Boundaries\n\n- In: thing.\n- Out: the rest.\n",
            encoding="utf-8")
        (tmp_path / "docs" / "test_plan.md").write_text(self.TEST_PLAN,
                                                        encoding="utf-8")
        (tmp_path / "docs" / "README.md").write_text("# Docs\n", encoding="utf-8")
        (tmp_path / "issues.md").write_text(self.ISSUE, encoding="utf-8")
        (tmp_path / "STATUS.md").write_text(
            "# Status\n\nKickoff mode: issues-only\n", encoding="utf-8")
        (tmp_path / "PRD.md").write_text(
            "# Product\n\n## 1. One\n\nThe exact copy: Pay now.\n",
            encoding="utf-8")
        for name in ("init -q -b main", "config user.email p@e",
                     "config user.name p", "config commit.gpgsign false"):
            subprocess.run(["git", *name.split()], cwd=str(tmp_path),
                           check=True, capture_output=True)
        subprocess.run(["git", "add", "-A"], cwd=str(tmp_path), check=True,
                       capture_output=True)
        subprocess.run(["git", "commit", "-qm", "kickoff"], cwd=str(tmp_path),
                       check=True, capture_output=True)
        return tmp_path

    def _checkpoint(self, project: Path, phase: str):
        return subprocess.run(
            [sys.executable, str(REPO / "scripts" / "verify_checkpoint.py"),
             "--skill", "implement", "--phase", phase, "--issue", "ISSUE-001"],
            cwd=str(project), capture_output=True, text=True, timeout=180)

    def test_the_test_plan_checkpoint_passes(self, issues_only_project):
        result = self._checkpoint(issues_only_project, "test-plan")
        assert result.returncode == 0, result.stdout + result.stderr

    def test_the_prd_refs_checkpoint_passes_on_a_section_style_ref(
        self, issues_only_project
    ):
        """The mode requires section-style refs, so the gate ISSUE-132 added is
        the one that actually runs on this project's issues."""
        result = self._checkpoint(issues_only_project, "prd-refs")
        assert result.returncode == 0, result.stdout + result.stderr
        assert "resolve" in result.stdout, result.stdout

    def test_none_of_the_four_documents_exists(self, issues_only_project):
        """Guards the fixture itself: if a future `/kickoff` change starts
        writing one of these, the two assertions above stop proving anything."""
        for doc in DERIVED:
            assert not (issues_only_project / doc).exists(), doc


class TestWhyUxSpecIsNotSkipped:
    """The measurement that re-decided this mode's scope.

    SPEC-134's first version said "exactly three checkpoints require the four
    documents, and all three are `kickoff/*`", measured over NINE of the
    registry's sixty-three entries and written up as a total. Review ran all
    sixty-three: NINE verifiers read one of the four, six of them outside
    `/kickoff`, and three of those are BLOCKING gates on `docs/ux_spec.md` that
    this skill's own last step sends the user to.

    These tests pin the facts the decision rests on, so a later change that
    makes `ux_spec.md` skippable has to confront them.
    """

    @pytest.mark.parametrize("skill_phase", UX_SPEC_CONSUMERS)
    def test_the_ux_spec_consumers_are_registered_and_BLOCKING(
        self, skill_phase
    ):
        import verify_checkpoint as vc  # noqa: PLC0415

        assert skill_phase in vc.VERIFIERS, skill_phase
        assert skill_phase not in vc.ADVISORY_PHASES, (
            f"{skill_phase} is advisory now. If that is deliberate, this mode "
            f"may skip ux-designer after all — re-decide it in SPEC-134 rather "
            f"than inheriting it."
        )

    def test_those_gates_really_read_ux_spec(self, tmp_path):
        """Not "the function mentions the filename" — run it."""
        import verify_checkpoint as vc  # noqa: PLC0415

        (tmp_path / "docs").mkdir()
        monkey = getattr(vc, "_repo_root")
        try:
            vc._repo_root = lambda: tmp_path  # noqa: SLF001
            assert vc.verify_uiux_context("ISSUE-001") is False
        finally:
            vc._repo_root = monkey

    def test_kickoff_still_sends_the_user_to_those_skills(self, skill):
        """Which is what makes their failure this mode's problem."""
        step8 = skill[skill.index("8) Report summary"):]
        assert "/mobile-uiux" in step8, step8
        assert "/uiux" in step8, step8

    def test_the_mode_generates_ux_spec(self, skill):
        modes = skill[skill.index("## Modes"):skill.index("## Algorithm")]
        row = next(line for line in modes.splitlines()
                   if "ux-designer" in line)
        assert "| run | run |" in row, (
            f"the mode table says ux-designer is skipped, which guarantees "
            f"{UX_SPEC_CONSUMERS[0][0]}/context fails: {row}"
        )
        assert KEPT_DOC not in " ".join(DERIVED), (
            "ux_spec.md must not be in the never-generated list"
        )

    def test_the_reason_is_recorded_where_the_decision_is(self, skill):
        flat = _flat(skill)
        assert "NOT skipped" in flat, (
            "the mode section must say WHY ux-designer survives, or the next "
            "author will skip it again for the same reason I did"
        )
        assert "mobile-uiux/context" in flat or "uiux/context" in flat, flat


class TestTheRetainedSubagentsToleratePartialInputs:
    """F3. The mode keeps `planner` and `qa-designer`, and both were told to
    load documents the mode guarantees are absent — so the mode as first
    specified could not execute step 1 of either."""

    @pytest.mark.parametrize("agent", ["planner", "qa-designer"])
    def test_the_input_contract_is_conditional(self, agent):
        text = (REPO / "agents" / f"{agent}.md").read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if "Read inputs" in l)
        assert "only if it exists" in line, (
            f"agents/{agent}.md loads the derived docs unconditionally, and "
            f"`/kickoff --issues-only` does not generate them:\n{line}"
        )

    def test_qa_designer_names_a_fallback_for_the_platform_signal(self):
        """`qa-designer` selects the E2E framework from
        `docs/architecture.md`'s tech stack — the one document this mode never
        generates — so it needs a stated fallback, not silence."""
        text = (REPO / "agents" / "qa-designer.md").read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if "Read inputs" in l)
        assert "PRD" in line, line
