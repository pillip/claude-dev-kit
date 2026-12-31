"""Unit tests for scripts/validate_spec.py."""

import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.validate_spec import (
    REQUIRED_SECTIONS,
    is_measurable_tradeoff,
    main,
    parse_spec,
    validate,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_SPECS = sorted((REPO_ROOT / "docs" / "specs").glob("SPEC-*.md"))
# An empty glob would parametrize every disarm test below to nothing, and
# pytest would skip them green (PR #216 review).
assert len(REAL_SPECS) >= 30, REAL_SPECS


def _spec(
    options: list[tuple[str, str, str]] | None = None,
    chosen: str = "A",
    title: str = "SPEC-007: Pick storage layer",
    linked: str = "ISSUE-007",
    status: str = "draft",
    date: str = "2026-06-13",
    omit_section: str | None = None,
) -> str:
    """Build a SPEC markdown string.

    options: list of (letter, name, tradeoff)
    omit_section: if set, that ## section is missing from output (for negative tests)
    """
    if options is None:
        options = [
            ("A", "Postgres", "+20% write latency, -1 service dep"),
            ("B", "DynamoDB", "+3 days impl, -50ms p99 read"),
        ]
    sections = {
        "Problem": "Storage layer choice forces a one-way decision.",
        "Context": "Current API is read-heavy; latency budget is 100ms p99.",
        "Options": "\n".join(
            f"### Option {l}: {n}\n- **Approach**: x\n- **Pros**:\n  - p\n- **Cons**:\n  - c\n- **Trade-off**: {t}\n"
            for l, n, t in options
        ),
        "Decision": f"**Chosen: Option {chosen}**\n\nBecause trade-off tipped it.",
        "Trade-offs Accepted": "- Acceptance",
        "Migration": "1. step",
        "Rollback": "Revert the schema.",
        "Open Questions": "- [ ] q",
    }
    if omit_section and omit_section in sections:
        del sections[omit_section]

    body = f"# {title}\n\n> Linked Issue: {linked}\n> Status: `{status}`\n> Date: {date}\n\n"
    for name, content in sections.items():
        body += f"## {name}\n\n{content}\n\n"
    return body


class TestParseSpec:
    def test_extracts_title_and_metadata(self):
        spec = parse_spec(_spec())
        assert spec["title"] == "SPEC-007"
        assert spec["linked_issue"] == "ISSUE-007"
        assert spec["status"] == "draft"
        assert spec["date"] == "2026-06-13"

    def test_extracts_options(self):
        spec = parse_spec(_spec())
        assert len(spec["options"]) == 2
        assert spec["options"][0]["letter"] == "A"
        assert spec["options"][0]["name"] == "Postgres"
        assert "+20%" in spec["options"][0]["tradeoff"]

    def test_extracts_chosen_option(self):
        spec = parse_spec(_spec(chosen="B"))
        assert spec["chosen_option"] == "B"


class TestMeasurableTradeoff:
    @pytest.mark.parametrize(
        "line",
        [
            "+20% write latency",
            "-50ms p99",
            "+3 days impl",
            "2x faster",
            "10 fewer dependencies",
            "+1 service",
        ],
    )
    def test_accepts_measurable(self, line: str):
        assert is_measurable_tradeoff(line)

    @pytest.mark.parametrize(
        "line",
        [
            "more flexible",
            "simpler to understand",
            "robust",
            "",
            "feels right",
        ],
    )
    def test_rejects_vague(self, line: str):
        assert not is_measurable_tradeoff(line)


class TestValidate:
    def test_passes_valid_spec(self):
        spec = parse_spec(_spec())
        assert validate(spec) == []

    def test_flags_single_option(self):
        text = _spec(options=[("A", "Only", "+1 day, -1 service")])
        spec = parse_spec(text)
        errs = validate(spec)
        assert any("minimum 2" in e for e in errs)

    def test_flags_vague_tradeoff(self):
        text = _spec(
            options=[
                ("A", "Vague", "more flexible"),
                ("B", "Concrete", "+20%, -1 dep"),
            ]
        )
        spec = parse_spec(text)
        errs = validate(spec)
        assert any("not measurable" in e for e in errs)
        # Concrete option B is OK; only A should flag.
        assert sum("not measurable" in e for e in errs) == 1

    def test_flags_missing_section(self):
        spec = parse_spec(_spec(omit_section="Rollback"))
        errs = validate(spec)
        assert any("Rollback" in e and "missing" in e for e in errs)

    def test_flags_chosen_not_in_options(self):
        spec = parse_spec(_spec(chosen="Z"))
        errs = validate(spec)
        assert any("Option Z" in e for e in errs)

    def test_flags_missing_linked_issue(self):
        spec = parse_spec(_spec(linked=""))
        # `Linked Issue:` with empty value still produces empty linked_issue string.
        errs = validate(spec)
        assert any("Linked Issue" in e for e in errs)


class TestValidatorCli:
    def test_cli_passes_on_valid_file(self, tmp_path: Path):
        spec_file = tmp_path / "SPEC-007.md"
        spec_file.write_text(_spec(), encoding="utf-8")
        from scripts.validate_spec import main

        rc = main([str(spec_file)])
        assert rc == 0

    def test_cli_fails_on_invalid_file(self, tmp_path: Path):
        spec_file = tmp_path / "SPEC-007.md"
        spec_file.write_text(
            _spec(options=[("A", "Only", "more flexible")]), encoding="utf-8"
        )
        from scripts.validate_spec import main

        rc = main([str(spec_file)])
        assert rc == 1



# ── ISSUE-104: the validator enforces, through its real consumer ─────────


def _ci_command(target: Path) -> list[str]:
    """The CI step's validate_spec command, exactly as `.github/workflows/
    ci.yml` writes it, with `uv run python3` as this interpreter and the
    `docs/specs/` target swapped for `target`. The defect lived in the
    invocation (a directory exited 0), so the invocation is what runs."""
    ci = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    lines = [line.strip() for line in ci.splitlines() if "validate_spec.py" in line]
    assert len(lines) == 1, lines
    argv = shlex.split(lines[0])
    assert argv[:3] == ["uv", "run", "python3"], argv
    argv = [sys.executable, *argv[3:]]
    assert argv.count("docs/specs/") == 1, argv
    return [str(target) if a == "docs/specs/" else a for a in argv]


def _run_ci(target: Path) -> subprocess.CompletedProcess:
    return subprocess.run(_ci_command(target), cwd=REPO_ROOT,
                          capture_output=True, text=True)


class TestTheCiInvocationEnforces:
    def test_a_directory_with_a_violation_fails(self, tmp_path):
        (tmp_path / "SPEC-001.md").write_text(_spec(), encoding="utf-8")
        (tmp_path / "SPEC-120.md").write_text(_spec(chosen="Z"), encoding="utf-8")
        r = _run_ci(tmp_path)
        assert r.returncode == 1, (r.stdout, r.stderr)
        assert "SPEC-120.md" in r.stdout and "SPEC-001.md" not in r.stdout

    def test_a_directory_of_valid_specs_passes(self, tmp_path):
        for n in (1, 2):
            (tmp_path / f"SPEC-00{n}.md").write_text(_spec(), encoding="utf-8")
        r = _run_ci(tmp_path)
        assert r.returncode == 0, (r.stdout, r.stderr)

    def test_the_repositorys_own_specs_pass(self):
        r = _run_ci(REPO_ROOT / "docs" / "specs")
        assert r.returncode == 0, r.stdout

    def test_strict_is_still_accepted(self, tmp_path, capsys):
        (tmp_path / "SPEC-001.md").write_text(_spec(chosen="Z"), encoding="utf-8")
        assert main(["--strict", str(tmp_path)]) == 1
        capsys.readouterr()


def test_a_decision_that_names_no_option_is_an_error():
    errors = validate(parse_spec(_spec().replace("**Chosen: Option A**", "We will decide later.")))
    assert any("Decision names no option" in e for e in errors), errors


def test_an_absent_path_exits_2(tmp_path, capsys):
    assert main([str(tmp_path / "SPEC-404.md")]) == 2
    capsys.readouterr()


# Disarm direction from every real SPEC (folded from ISSUE-088's bespoke
# module): each property, mutated out of committed bytes, makes the
# validator refuse — so the arm half (`test_the_repositorys_own_specs_pass`)
# cannot be a hollow pass. These pin the VALIDATOR, not the documents' prose.

_TRADEOFF_LINE = re.compile(r"\*\*Trade-off\*\*:")
_CHOSEN = re.compile(r"\*\*Chosen:\s*Option\s+\w+", re.IGNORECASE)
_spec_ids = [p.name for p in REAL_SPECS]


def _errors(text: str) -> list[str]:
    return validate(parse_spec(text))


@pytest.fixture(params=REAL_SPECS, ids=_spec_ids)
def real(request) -> str:
    text = request.param.read_text(encoding="utf-8")
    assert _errors(text) == [], request.param.name
    return text


def test_stripping_the_trade_off_lines_is_refused(real):
    kept = [line for line in real.splitlines() if not _TRADEOFF_LINE.search(line)]
    # Mirror-vs-oracle pin (ISSUE-088 review): the mutator removes every line
    # the oracle accepts as a trade-off, bulleted or not.
    removed = len(real.splitlines()) - len(kept)
    assert removed == len(_TRADEOFF_LINE.findall(real)) >= 2, removed
    errors = _errors("\n".join(kept))
    letters = [o["letter"] for o in parse_spec(real)["options"]]
    for letter in letters:
        assert any(f"Option {letter} (" in e and "missing **Trade-off:** line" in e
                   for e in errors), (letter, errors)


def _option_tradeoff_spans(text: str) -> list[tuple[str, int, int]]:
    """(letter, start, end) of each option's own `**Trade-off**:` text,
    found the way `parse_spec` finds it: the first one in the option body."""
    options = re.search(r"^##\s+Options\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    spans = []
    for m in re.finditer(r"^###\s+Option\s+(\w+):?\s*.+?$(.*?)(?=^###|\Z)",
                         options.group(1), re.M | re.S):
        t = re.search(r"\*\*Trade-off\*\*:\s*(.+?)$", m.group(2), re.M)
        base = options.start(1) + m.start(2)
        spans.append((m.group(1), base + t.start(1), base + t.end(1)))
    return spans


def test_each_options_vague_trade_off_is_refused_by_name(real):
    """One option at a time (PR #216 review): a validator that checked only
    the first option's trade-off would survive a whole-document rewrite."""
    spans = _option_tradeoff_spans(real)
    assert len(spans) == len(parse_spec(real)["options"]) >= 2
    for letter, start, end in spans:
        mutated = real[:start] + "cheaper and more honest" + real[end:]
        errors = _errors(mutated)
        assert [e for e in errors if "not measurable" in e] and all(
            f"Option {letter} " in e for e in errors), (letter, errors)


def test_an_unbulleted_trade_off_is_still_accepted(real):
    """Negative control (ISSUE-088 review's 14th mutant): the oracle needs
    no `- ` bullet, so un-bulleting honest input must not make it refuse."""
    assert _errors(real.replace("- **Trade-off**:", "**Trade-off**:")) == []


def test_reducing_the_spec_to_one_option_is_refused(real):
    count = 0

    def demote(m):
        nonlocal count
        count += 1
        return m.group(0) if count == 1 else "### Alternative"
    mutated = re.sub(r"^###\s+Option", demote, real, flags=re.M)
    assert count >= 2, "mutation did not apply"
    assert any("minimum 2 required" in e for e in _errors(mutated))


def test_a_decision_naming_an_undeclared_option_is_refused(real):
    mutated = _CHOSEN.sub("**Chosen: Option ZZ", real, count=1)
    assert mutated != real, "mutation did not apply"
    assert any("but options defined are" in e for e in _errors(mutated))


def test_a_decision_naming_no_option_is_refused(real):
    """ISSUE-104 Route 2: before, this mutation of every real SPEC left 0
    errors."""
    mutated = _CHOSEN.sub("**Undecided", real)
    assert mutated != real, "mutation did not apply"
    assert any("Decision names no option" in e for e in _errors(mutated))


@pytest.mark.parametrize("section", REQUIRED_SECTIONS)
def test_removing_a_required_section_is_refused(real, section):
    mutated, n = re.subn(rf"^##\s+{re.escape(section)}\s*$", "## Removed", real, flags=re.M)
    assert n == 1, "mutation did not apply"
    assert any(f"`## {section}` is missing or empty" in e for e in _errors(mutated))


def test_the_chosen_line_is_matched_case_insensitively():
    text = _spec().replace("**Chosen: Option A**", "**chosen: option A**")
    assert validate(parse_spec(text)) == []


def test_a_missing_date_is_an_error():
    errors = validate(parse_spec(_spec(date="")))
    assert any("missing `Date:`" in e for e in errors), errors
