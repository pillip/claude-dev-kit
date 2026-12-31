"""Contract tests for the committed ``docs/specs/SPEC-088.md`` decision artifact.

ISSUE-088 is a DECISION issue: the SPEC is the deliverable. SPEC-088's Decision is
**Option C — DECLINE** the disarm-direction property, so this branch lands no engine,
no ``review/gate-evidence`` phase and no attestation surface. These tests therefore
drive the one real consumer that exists for the deliverable: ``scripts/validate_spec.py``,
through both its ``validate()`` entry point and its ``main()`` CLI.

**What these tests pin.** That the committed SPEC-088 is structurally a *decision*:
it carries at least 2 named options, every option carries a measurable trade-off
comparator, the required sections (Problem / Context / Options / Decision /
Trade-offs Accepted / Migration / Rollback / Open Questions) are present and
non-empty, and the Decision section names **exactly one** chosen option which is one
of the options actually declared. The disarm half — each property
mutated out of committed bytes, the validator required to refuse — and the
absent-path exit 2 now live in ``tests/test_validate_spec.py`` and run over
EVERY real SPEC (ISSUE-104), together with the empty-Decision rule this module
used to be the only guard of, and the directory-mode exit that CI relied on.

**What these tests do NOT pin, stated plainly so nobody reads more into them.**
They do not pin that DECLINE is the correct outcome; no test can, and SPEC-088's
"Trade-offs Accepted" says so. They do not assert occurrence counts of claim strings
across ``skills/review/SKILL.md.tmpl``, the generated ``skills/review/SKILL.md``,
``agents/team-lead.md`` or ``scripts/verify_gate_evidence.py``: that count is already
**0** on main because ISSUE-081 was dropped unmerged, so such an assertion would pass
trivially and could never fail. Commit ``2a93d09`` deflated exactly that
manufactured-record pattern in this repo, and documentation-accuracy tests are issue
generators. The record lives in SPEC-088's AC audit instead.

**ISSUE-088 ACs that are vacuous or unroutable on main, measured — not covered here
because they cannot be:** AC-4 (``_refusal_shaped`` / ``REFUSAL_PATTERNS`` /
``_CONSUMER_RE`` / ``BLOCKING_KINDS`` byte-unchanged) is vacuous because
``scripts/verify_gate_evidence.py`` does not exist. AC-5 and AC-6 drive
``bash scripts/checkpoint.sh --skill review --phase gate-evidence``, which exits 2 with
``unknown phase``; no detector-shaped gate fixture whose battery is written
``assert detected is True`` can be replayed through a consumer that is not registered,
and no gate-list hand-off is landed to mutate out. AC-7's four committed fixtures
(``issue_078_pre_fix`` 1, ``issue_078_post_fix`` 1, ``issue_074_non_gate`` 0,
``issue_056_colliding_main`` 1) do not exist on main, so the exit-code replay and its
blocking-versus-advisory finding split have nothing to replay and the tier is untouched
in either direction.
"""

import re
from pathlib import Path


from scripts.validate_spec import main, parse_spec, validate

SPEC_PATH = Path(__file__).resolve().parents[1] / "docs" / "specs" / "SPEC-088.md"

#: Mirror of the oracle's inline chosen-option regex (``validate_spec.py:110-112``),
#: which the module does not export. Used ONLY to count occurrences — ``parse_spec``
#: itself uses ``re.search`` and keeps the first match, so it cannot see a second
#: ``**Chosen:`` line. Every use pins the mirror against the oracle's own answer
#: first, so a drifted mirror fails loudly instead of counting the wrong thing.
_CHOSEN_RE = re.compile(r"\*\*Chosen:\s*Option\s+(\w+)\b", re.IGNORECASE)

#: Mirror of the oracle's trade-off regex (``validate_spec.py:100-102``). The oracle
#: does **not** require a ``- `` bullet, so a mutator that only strips bulleted lines
#: would silently under-cover; this matches the shape the oracle actually accepts.
_TRADEOFF_RE = re.compile(r"\*\*Trade-off\*\*:")


def _spec_text() -> str:
    return SPEC_PATH.read_text(encoding="utf-8")


def _errors(text: str) -> list[str]:
    return validate(parse_spec(text), str(SPEC_PATH))


class TestSpec088PassesTheRealValidator:
    """Arm direction: the committed artifact satisfies the oracle."""

    def test_committed_spec_088_has_no_violations(self):
        assert _errors(_spec_text()) == []

    def test_cli_exits_zero_on_the_committed_spec_088(self, capsys):
        assert main([str(SPEC_PATH)]) == 0
        capsys.readouterr()

    def test_the_decision_names_exactly_one_declared_option(self):
        """The ONLY assertion in this module that ``validate()`` does not already make:
        that SPEC-088's Decision names EXACTLY one option. An empty choice is a
        validator error since ISSUE-104; a second ``**Chosen:`` line is not.
        """
        spec = parse_spec(_spec_text())
        letters = {o["letter"] for o in spec["options"]}
        assert spec["chosen_option"], "Decision names no option — a deferral, not a decision"
        assert spec["chosen_option"] in letters, (
            f"chosen {spec['chosen_option']!r} not among declared options {sorted(letters)}"
        )
        assert len(spec["options"]) >= 2, "a decision needs a rejected alternative to be credible"

        # "Exactly one" was claimed but not tested until review: parse_spec uses
        # re.search and keeps only the FIRST match, so a second `**Chosen: Option A**`
        # left every assertion above green while the SPEC named two outcomes.
        # _CHOSEN_RE mirrors the oracle's inline regex (validate_spec.py:110-112),
        # which is not exported; the mirror is pinned against the oracle below so it
        # cannot drift into agreeing with nothing.
        named = _CHOSEN_RE.findall(spec["sections"]["Decision"])
        assert named[:1] == [spec["chosen_option"]], (
            f"mirror {named[:1]!r} disagrees with the oracle {spec['chosen_option']!r} — "
            "re-read validate_spec.py:110 before trusting the count below"
        )
        assert len(named) == 1, f"Decision names {len(named)} options {named}, expected exactly one"
