"""ISSUE-145 — `References:` gets a producer, and the field list gets ONE source.

`References:` (ISSUE-133) shipped with five consumers and no producer: the only
field list the issue-authoring agents were briefed with lived in
`agents/planner.md`, where it had drifted — greenfield mode omitted
`Spec-Required`, `Spec` and `References`; evidence mode omitted `Platform` too.

Two things are pinned here, and they are different kinds of claim:

* **Mechanical** — the briefs carry the template's field list verbatim, built by
  reading `templates/issues.md` at test time, and `agents/planner.md` carries no
  list of its own. A field added to the template that is not regenerated into
  the briefs fails these tests and `gen_skills.py --dry-run` alike.
* **Textual** — each brief carries the `References:` INSTRUCTION, asserted
  inside a named window and against the GENERATED `SKILL.md`, which is the file
  the agent reads. Every window here excludes the field list itself: that list
  contains the line `- References: none | …`, so any assertion that merely looks
  for `References` in the same file is satisfied by the list and proves nothing
  about the instruction. That is the substring-satisfaction failure this
  repository has hit repeatedly.

Whether an agent then FILLS the field is LLM behaviour no test reaches. The
deterministic observation of it is `--ui-without-references`, pinned below.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

KIT_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = KIT_ROOT / "templates" / "issues.md"
VALIDATE = KIT_ROOT / "scripts" / "validate_issues.py"

sys.path.insert(0, str(KIT_ROOT / "scripts"))
import fragments as _fragments  # noqa: E402
from fragments import issue_field_names, issue_fields_fragment  # noqa: E402


def _load_from(path, name):
    """Load a COPY of a module from an arbitrary root, for attack trees."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
from gen_skills import RESOLVERS  # noqa: E402


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        name, KIT_ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module



def _harvest_from(template_text: str) -> str:
    """`issue_fields_fragment()` against a REPLACED `templates/issues.md`.

    A copy of the whole kit, so the oracle still scans the real `scripts/`.
    """
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp) / "kit"
        shutil.copytree(KIT_ROOT, copy, symlinks=True,
                        ignore=shutil.ignore_patterns(
                            ".git", ".venv", "__pycache__", ".worktrees",
                            "node_modules"))
        (copy / "templates" / "issues.md").write_text(template_text,
                                                      encoding="utf-8")
        module = _load_from(copy / "scripts" / "fragments.py", "fr_harvest")
        return module.issue_fields_fragment()

def _FIELD_LINE_RE_NAME(line: str) -> str:
    """The field name, read with the module's OWN pattern — not a second one."""
    import fragments  # noqa: PLC0415
    return fragments._FIELD_LINE_RE.match(line)["name"]


def _generated(skill: str) -> str:
    return (KIT_ROOT / "skills" / skill / "SKILL.md").read_text(
        encoding="utf-8")


def _window(text: str, start: str, end_pattern: str) -> str:
    """The slice from `start` to the next line matching `end_pattern`.

    Raises rather than returning the whole file: a window that silently became
    "everything" is how an assertion stops testing what it names.
    """
    assert text.count(start) == 1, f"window start {start!r} is not unique"
    body = text.split(start, 1)[1]
    match = re.search(end_pattern, body, re.M)
    assert match is not None, f"window end {end_pattern!r} never matched"
    return body[: match.start()]


#: Each window is the brief block that invokes an issue-authoring agent, in the
#: GENERATED skill. The end anchors were read off the generated files.
WINDOWS: dict[str, tuple[str, str, str]] = {
    "kickoff/planner": (
        "kickoff", "**planner → `issues.md`**",
        r"^\*\*qa-designer → "),
    "issue/issue-writer": (
        "issue", "7a) Invoke the `issue-writer` agent",
        r"^\*\*Batch mode:\*\*"),
    "issue/planner-append": (
        "issue", "7b) Invoke the `planner` agent in **append mode**",
        r"^7c\) \*\*Commit"),
    "scan/planner-evidence": (
        "scan", "**Step 6: planner (evidence mode) → `issues.md`**",
        r"^> \*\*CHECKPOINT"),
}


class TestTheFieldListHasOneSource:
    def test_the_fragment_is_the_templates_own_lines(self):
        """Read the template here, so the fixture can see drift."""
        body = TEMPLATE.read_text(encoding="utf-8")
        head = "### ISSUE-<NNN>: [imperative verb + object]"
        after = body.split(head, 1)[1].split("\n")[1:]
        # The MODULE's own pattern. Re-deriving it here with a narrower one
        # (no digits) put this test in direct contradiction with
        # `test_an_unusual_but_valid_field_is_harvested[- Figma2…]`, which
        # asserts such a field must be harvested.
        import fragments as _fragments  # noqa: PLC0415
        inside = body.split("```" + _fragments._FENCE_INFO + "\n", 1)[1]
        expected = [line for line in inside.split("```", 1)[0].split("\n")
                    if line.strip()]
        assert issue_fields_fragment() == "\n".join(expected)
        assert len(expected) >= 10, "the template's detail block lost its fields"

    def test_every_template_field_is_named(self):
        names = issue_field_names()
        assert names == list(dict.fromkeys(names)), "a field name repeats"
        for required in ("References", "Spec-Required", "Spec", "Platform"):
            assert required in names, (
                f"{required} is in templates/issues.md but not in the fragment")

    def test_the_token_is_registered(self):
        assert RESOLVERS["ISSUE_FIELDS"] is issue_fields_fragment

    @staticmethod
    def _fragment_over(tmp_path: Path, template_body: str):
        """`issue_fields_fragment` reading a template this test wrote."""
        fake = tmp_path / "scripts" / "fragments.py"
        fake.parent.mkdir()
        fake.write_text(
            (KIT_ROOT / "scripts" / "fragments.py").read_text(
                encoding="utf-8"), encoding="utf-8")
        (tmp_path / "templates").mkdir()
        (tmp_path / "templates" / "issues.md").write_text(
            template_body, encoding="utf-8")
        spec = importlib.util.spec_from_file_location("fragments_fake", fake)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.issue_fields_fragment

    #: (what is wrong with the template, its body, text the refusal must carry).
    #: Rows 1 and 3 exercise the heading-count branch at 0 and 2; row 2 is the
    #: field-count branch, which NEITHER of the others can reach — they raise
    #: before the fields are examined. Until row 2 existed, deleting the field
    #: count check entirely left the suite green (measured: that mutant was the
    #: single survivor of the ISSUE-145 run).
    #: The detail block, as the real template writes it, so a row below can
    #: change ONE thing about it.
    GOOD_BLOCK = (
        "# Issues\n\n## Issue Detail (copy & fill)\n\n"
        "### ISSUE-<NNN>: [imperative verb + object]\n\n"
        "```issue-fields\n"
        "- Track: product | platform\n"
        "- UI: true | false\n"
        "- Estimate: 0.5d | 1d | 1.5d\n"
        "- Status: backlog | doing\n"
        "- Depends-On: none\n"
        "```\n"
        "\n#### Goal\n[x]\n")

    def test_the_reference_block_harvests_cleanly(self, tmp_path):
        """The control for the rows below: this one must NOT refuse, or a row
        that refuses proves nothing about the thing it changed."""
        harvested = self._fragment_over(tmp_path, self.GOOD_BLOCK)()
        assert harvested.splitlines() == [
            "- Track: product | platform",
            "- UI: true | false",
            "- Estimate: 0.5d | 1d | 1.5d",
            "- Status: backlog | doing",
            "- Depends-On: none",
        ], harvested

    #: (what changes, the edit, text the refusal must carry). Each row is the
    #: reference block with ONE thing different.
    SILENT_TRUNCATIONS = [
        ("an indented field line",
         ("- Depends-On: none\n",
          "- Depends-On: none\n  - Indented-Field: x | y\n"),
         "not a `- Field: value` line"),
        ("prose inside the fence",
         ("- Depends-On: none\n",
          "Note: copied from the template\n- Depends-On: none\n"),
         "not a `- Field: value` line"),
        ("a two-line field value",
         ("- Estimate: 0.5d | 1d | 1.5d\n",
          "- Estimate: 0.5d | 1d | 1.5d\n  (> 1.5d must be split)\n"),
         "not a `- Field: value` line"),
        ("an HTML comment inside the fence",
         ("- Status: backlog | doing\n",
          "<!-- the status vocabulary -->\n- Status: backlog | doing\n"),
         "not a `- Field: value` line"),
        ("the same field twice",
         ("- UI: true | false\n", "- UI: true | false\n- UI: yes | no\n"),
         "more than once"),
        ("the same field in two CASES",
         ("- UI: true | false\n", "- UI: true | false\n- ui: yes | no\n"),
         "more than once"),
        # The attack that defeated all four position heuristics: split the list
        # in two, with a heading between the halves.
        ("the list split across two fences",
         ("- Status: backlog | doing\n",
          "```\n\n#### Tracking fields\n\n```issue-fields\n"
          "- Status: backlog | doing\n"),
         "fences. There must be exactly one"),
        ("a field OUTSIDE the fence",
         ("```\n\n#### Goal", "```\n- Forgotten: x\n\n#### Goal"),
         "sits OUTSIDE"),
        ("the fence never closed",
         ("- Depends-On: none\n```\n", "- Depends-On: none\n"),
         "never closed"),
    ]

    @pytest.mark.parametrize("label,edit,subject", SILENT_TRUNCATIONS)
    def test_a_partial_harvest_refuses_instead_of_truncating(
            self, tmp_path, label, edit, subject):
        """Measured on the first version: ONE blank line between `- Estimate:`
        and `- Status:` in `templates/issues.md` made the harvest return 10 of
        16 fields — `Status`, `Owner`, `Branch`, `GH-Issue`, `PR` and
        `Depends-On` gone from every brief — and then
        `gen_skills.py --dry-run` reported "All 20 SKILL.md files are fresh",
        the whole suite passed, and `len(fields) < 2` never fired. `Status` and
        `Depends-On` are what `sprint_queue` reads to dispatch and what
        `validate_issues.py` checks for dangling refs.
        """
        before, after = edit
        assert self.GOOD_BLOCK.count(before) == 1, "the edit anchor drifted"
        fragment = self._fragment_over(
            tmp_path, self.GOOD_BLOCK.replace(before, after, 1))
        with pytest.raises(ValueError, match=re.escape(subject)):
            fragment()

    #: Field shapes that must be HARVESTED, not quietly skipped. A name with a
    #: digit and an empty value were both unmatched by the first pattern.
    @pytest.mark.parametrize("line,name", [
        ("- Figma2: url | none", "Figma2"),
        ("- Owner-Team: platform | product", "Owner-Team"),
        ("- Reviewer:", "Reviewer"),
        ("- A1-b2: x", "A1-b2"),
    ])
    def test_an_unusual_but_valid_field_is_harvested(self, tmp_path, line,
                                                     name):
        body = self.GOOD_BLOCK.replace("- Depends-On: none\n",
                                       f"- Depends-On: none\n{line}\n", 1)
        harvested = self._fragment_over(tmp_path, body)()
        assert harvested.splitlines()[-1] == line, harvested
        assert name in [_FIELD_LINE_RE_NAME(l)
                        for l in harvested.splitlines()]

    BROKEN_TEMPLATES = [
        ("no detail block at all",
         "# Issues\n\n## Board\n- [ ] ISSUE-001: a\n",
         "expected exactly one"),
        ("an empty fence",
         "# Issues\n\n## Issue Detail (copy & fill)\n\n"
         "### ISSUE-<NNN>: [imperative verb + object]\n\n"
         "```issue-fields\n```\n\n#### Goal\n[x]\n",
         "yielded 0 field line"),
        ("no fence at all",
         "# Issues\n\n### ISSUE-<NNN>: [imperative verb + object]\n"
         "- Track: a\n- Depends-On: none\n\n#### Goal\n[x]\n",
         "no ```issue-fields fence"),
        ("two detail blocks",
         "# Issues\n\n### ISSUE-<NNN>: [imperative verb + object]\n\n"
         "```issue-fields\n- Track: a\n- Depends-On: none\n```\n\n"
         "### ISSUE-<NNN>: [imperative verb + object]\n- Track: b\n",
         "expected exactly one"),
    ]

    @pytest.mark.parametrize("label,body,subject", BROKEN_TEMPLATES)
    def test_a_template_it_cannot_harvest_from_refuses(self, tmp_path, label,
                                                       body, subject):
        """A brief silently missing its field list is the defect, not the fix.

        Returning a short or empty list would put a brief in front of an agent
        with no field list in it, and the issues it then writes would be missing
        fields that five consumers read — the silent non-action this project
        treats as a defect class. Each refusal names WHY, because "the template
        is broken" covering three different causes tells the author nothing
        about which one.
        """
        fragment = self._fragment_over(tmp_path, body)
        with pytest.raises(ValueError, match=subject):
            fragment()

    @pytest.mark.parametrize("key", sorted(WINDOWS))
    def test_the_brief_carries_the_list_verbatim(self, key):
        """The brief's fenced block must EQUAL the fragment, not contain it.

        `fragment in window` is a substring test: deleting the template's last
        field and not regenerating left it passing, because a tail-truncated
        list is still contained in the longer one. Only `--dry-run` caught that,
        while this test's own failure message advertised itself as the guard.
        """
        skill, start, end = WINDOWS[key]
        window = _window(_generated(skill), start, end)
        blocks = re.findall(r"^```markdown\n(.*?)^```$", window,
                            re.M | re.S)
        assert blocks, (
            f"{skill}/SKILL.md's {key} brief has no ```markdown block — the "
            f"field list is not there at all")
        expected = issue_fields_fragment()
        assert any(block.rstrip("\n") == expected for block in blocks), (
            f"{skill}/SKILL.md's {key} brief carries no block EQUAL to the "
            f"template's field list (found {[len(b.splitlines()) for b in blocks]} "
            f"line(s) vs {len(expected.splitlines())}) — regenerate with "
            f"scripts/gen_skills.py")
        # And no OTHER block in the window may be a field list. `any(... ==
        # ...)` alone accepts a stale, drifted copy sitting ahead of the
        # generated one, which is a second source the reader meets first.
        head = expected.splitlines()[0]
        others = [b for b in blocks if b.rstrip("\n") != expected
                  and head in b]
        assert not others, (
            f"{skill}/SKILL.md's {key} brief carries a SECOND field-list block "
            f"that is not the generated one: {others}")

    def test_the_planner_agent_carries_no_field_list_of_its_own(self):
        """The drift this issue is about was a SECOND copy, not a wrong one."""
        text = (KIT_ROOT / "agents" / "planner.md").read_text(encoding="utf-8")
        # Only the TEMPLATE's field names, not every `- Word:` bullet: this file
        # legitimately writes prose bullets like `- In:` and `- Ordering:`, and
        # a pattern that caught those would fail for a reason unrelated to the
        # duplication it exists to forbid.
        fields = set(issue_field_names()) | {"Type", "Evidence"}
        # `^\s*- Name:` — ANY indentation. The first version anchored the dash
        # at column 0, so re-adding the entire drifted list (References and
        # Status included) at three-space indent left 142 tests passing. The
        # file writes value GUIDANCE in the bold form `- **Track** — …`, which
        # `agents/issue-writer.md` already uses, so a `- Name:` line at any
        # indentation is unambiguously a schema line.
        # Any bullet, any indentation, bold or not, value or not. The first
        # version required `- Name: ` with a trailing SPACE, so `- Owner:`,
        # `- Branch:`, `- GH-Issue:` and `- PR:` — how the template writes 4 of
        # its 16 fields — were structurally invisible, and a 15-field list in
        # the bold `- **Track**: …` form (References dropped, the exact
        # ISSUE-133 drift) left the suite green.
        found = sorted({
            name for name in re.findall(
                r"^[ \t>]*[-*+][ \t]+\**([A-Za-z][A-Za-z0-9-]*)\**[ \t]*:",
                text, re.M)
            if name in fields})
        assert found == [], (
            f"agents/planner.md lists issue fields again: {found}. The brief "
            f"carries the list; a second copy is what drifted (ISSUE-145).")


class TestTheReferencesInstructionReachesTheAgent:
    """Asserted against the GENERATED SKILL.md, inside a named window."""

    @pytest.mark.parametrize("key", sorted(WINDOWS))
    def test_the_window_instructs_setting_references_on_ui_issues(self, key):
        skill, start, end = WINDOWS[key]
        window = _window(_generated(skill), start, end)
        # The field list inside this window contains `- References: none | …`.
        # Strip it first, so what remains can only satisfy the assertion with
        # prose the instruction is made of.
        prose = window.replace(issue_fields_fragment(), "")
        instruction = [
            line for line in prose.splitlines()
            if "`References:`" in line or "set `References:`" in line
        ]
        assert instruction, (
            f"{skill}/SKILL.md's {key} brief carries no References instruction "
            f"outside the field list")
        assert "UI: true" in prose, (
            f"{skill}/SKILL.md's {key} brief names References but not the "
            f"`UI: true` issues it applies to")

    @pytest.mark.parametrize("key", sorted(WINDOWS))
    def test_the_window_forbids_inventing_a_path(self, key):
        skill, start, end = WINDOWS[key]
        prose = _window(_generated(skill), start, end).replace(
            issue_fields_fragment(), "")
        assert "never invent" in prose, (
            f"{skill}/SKILL.md's {key} brief does not forbid inventing a "
            f"design-file path — an invented entry is an ERROR from "
            f"validate_issues.py, so the agent must be told not to guess")
        # NOT `"exist" in prose`: every window already contains that substring
        # for unrelated reasons — "docs that already exist", "existing issue
        # context", "max existing + 1", "(if exists)". Measured: deleting the
        # existence obligation from all three templates left 29 tests passing.
        # The obligation is a sentence about CONFIRMING a path, so the pin is
        # the verb next to the path.
        obligation = [
            line for line in prose.splitlines()
            if ("confirm" in line.lower() or "confirmed" in line.lower())
            and ("exist" in line.lower() or "listing it" in line.lower())
        ]
        assert obligation, (
            f"{skill}/SKILL.md's {key} brief does not tell the agent to CONFIRM "
            f"the path exists before writing it — 'exist' appears in these "
            f"windows for four unrelated reasons, so its presence proves "
            f"nothing:\n{prose}")


class TestTheListingIsInformationNotAGate:
    """`--ui-without-references`: the one deterministic observation of whether
    the instruction above was followed."""

    @staticmethod
    def _issues_md(root: Path) -> Path:
        (root / "design").mkdir()
        (root / "design" / "home.png").write_bytes(b"x")
        block = (
            "### ISSUE-{n}: {title}\n"
            "- UI: {ui}\n- References: {refs}\n- Priority: P1\n"
            "- Estimate: 1d\n- Status: backlog\n- PRD-Ref: none\n"
            "- Depends-On: none\n\n#### Acceptance Criteria (DoD)\n"
            "- [ ] Given a, when b, then c\n"
            "- [ ] Given d, when e, then f\n\n")
        body = "# Issues\n\n## Board\n"
        rows = [("001", "Build the home screen", "true", "none"),
                ("002", "Build the board screen", "true", "design/home.png"),
                ("003", "Add the rate limiter", "false", "none"),
                ("004", "Build the settings screen", "true",
                 "none (no design files yet)")]
        for num, title, _ui, _refs in rows:
            body += f"- [ ] ISSUE-{num}: {title}\n"
        body += "\n## Issue Detail\n\n"
        for num, title, ui, refs in rows:
            body += block.format(n=num, title=title, ui=ui, refs=refs)
        path = root / "issues.md"
        path.write_text(body, encoding="utf-8")
        return path

    def _run(self, root: Path, *flags: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(VALIDATE), *flags, "issues.md"],
            cwd=str(root), capture_output=True, text=True)

    def test_it_lists_exactly_the_ui_issues_missing_references(self, tmp_path):
        self._issues_md(tmp_path)
        result = self._run(tmp_path, "--ui-without-references")
        assert result.returncode == 0, result.stderr
        listed = set(re.findall(r"ISSUE-\d+", result.stdout))
        assert listed == {"ISSUE-001", "ISSUE-004"}, (
            f"listed {sorted(listed)}: 002 carries a reference, 003 is not a "
            f"UI issue, and 004's `none (reason)` is unset in "
            f"reference_paths.entries()'s own vocabulary")

    def test_a_decorated_none_counts_as_unset(self, tmp_path):
        """`none (no design files yet)` is `reference_paths`'s own concession."""
        reference_paths = _load("reference_paths")
        assert reference_paths.entries("none (no design files yet)") == []
        validate_issues = _load("validate_issues")
        issues = validate_issues.parse_issues(
            self._issues_md(tmp_path).read_text(encoding="utf-8"))
        ids = [i for i, _ in validate_issues.ui_without_references(issues)]
        assert ids == ["ISSUE-001", "ISSUE-004"]

    def test_it_returns_zero_even_when_it_lists_nothing(self, tmp_path):
        """Silence is not the answer: it states that nothing is missing."""
        root = tmp_path
        self._issues_md(root)
        text = (root / "issues.md").read_text(encoding="utf-8")
        text = text.replace("- References: none\n",
                            "- References: design/home.png\n")
        text = text.replace("- References: none (no design files yet)\n",
                            "- References: design/home.png\n")
        (root / "issues.md").write_text(text, encoding="utf-8")
        result = self._run(root, "--ui-without-references")
        assert result.returncode == 0
        assert not re.search(r"ISSUE-\d+", result.stdout)
        assert "All 3 UI: true issue(s) carry a References: entry." \
            in result.stdout, (
                f"an empty listing must SAY so, and say over HOW MANY — an "
                f"absence of output reads identically to the control not "
                f"having run: {result.stdout}")

    def test_no_ui_issues_at_all_is_a_DIFFERENT_answer_from_satisfied(
            self, tmp_path):
        """A computed subject that is EMPTY is not a computed subject that is
        SATISFIED.

        Measured on this repository's own registry: 147 issues, 0 of them
        `UI: true`, and the first version of this listing printed "Every
        UI: true issue carries a References: entry." — confirmation of a check
        it never performed, in `/kickoff` Phase 4 output a human reads.
        """
        self._issues_md(tmp_path)
        text = (tmp_path / "issues.md").read_text(encoding="utf-8")
        (tmp_path / "issues.md").write_text(
            text.replace("- UI: true\n", "- UI: false\n"), encoding="utf-8")
        result = self._run(tmp_path, "--ui-without-references")
        assert result.returncode == 0
        assert "No UI: true issues in these 4" in result.stdout, result.stdout
        assert "carry a References" not in result.stdout, (
            f"the empty case must not reuse the satisfied case's sentence: "
            f"{result.stdout}")

    def test_the_listing_does_not_change_the_validators_exit_status(
            self, tmp_path):
        """A UI issue with `References: none` is not an error, and listing it
        must not make it one."""
        self._issues_md(tmp_path)
        plain = self._run(tmp_path)
        assert plain.returncode == 0, (
            f"a UI issue with `References: none` became an ERROR:\n"
            f"{plain.stdout}{plain.stderr}")
        assert self._run(tmp_path, "--ui-without-references").returncode == 0

    def test_a_set_but_UNRESOLVABLE_reference_is_not_reported_as_satisfied(
            self, tmp_path):
        """"All N UI: true issue(s) carry a References: entry" was printed for
        an issue whose entry the validator ERRORS on — so an agent told to
        "report what it prints" reported satisfaction about the one issue that
        was broken. Carrying an entry and carrying a usable one are different
        answers."""
        self._issues_md(tmp_path)
        text = (tmp_path / "issues.md").read_text(encoding="utf-8")
        text = text.replace("- References: none\n",
                            "- References: design/nope.png\n")
        text = text.replace("- References: none (no design files yet)\n",
                            "- References: design/home.png\n")
        (tmp_path / "issues.md").write_text(text, encoding="utf-8")
        listing = self._run(tmp_path, "--ui-without-references")
        assert listing.returncode == 0, listing.stderr
        assert "does not resolve" in listing.stdout or \
            "do(es) not resolve" in listing.stdout, listing.stdout
        assert "ISSUE-001" in listing.stdout, listing.stdout
        # And the validator still calls it an ERROR, which is what the listing
        # now points at instead of contradicting.
        assert self._run(tmp_path).returncode == 1

    def test_a_registry_with_no_issue_blocks_gets_the_listings_own_sentence(
            self, tmp_path):
        """The three-answer contract had an unhandled fourth answer: a file
        parsing to zero issues returned before the listing branch and printed
        "Warning: no issues found in file" — a warning about something else, to
        a caller told to report what the listing prints."""
        (tmp_path / "issues.md").write_text(
            "# Issues\n\n## Board\n\n## Issue Detail\n", encoding="utf-8")
        result = self._run(tmp_path, "--ui-without-references")
        assert result.returncode == 0
        assert "nothing to check" in result.stdout, result.stdout
        assert "no issues found in file" not in result.stdout, result.stdout

    def test_an_unreadable_file_exits_2_not_1(self, tmp_path):
        """Exit 1 is the documented "at least one ERROR in issues.md" class,
        which four skills branch on and an agent acts on by EDITING the issue
        text. A file that cannot be decoded at all is not that — it is the
        could-not-run class, which is exit 2. Before this it was a raw
        `UnicodeDecodeError` traceback under exit 1, so the agent was handed a
        specific, wrong diagnosis."""
        path = tmp_path / "issues.md"
        path.write_bytes(
            b"# Issues\n\n### ISSUE-001: caf\xe9\n- UI: true\n")
        result = self._run(tmp_path, "--ui-without-references")
        assert result.returncode == 2, (
            f"exit {result.returncode}: {result.stdout}{result.stderr}")
        assert "cannot read" in result.stderr, result.stderr
        plain = self._run(tmp_path)
        assert plain.returncode == 2, (
            f"the plain run must agree: exit {plain.returncode}")
        assert "Traceback" not in plain.stderr, plain.stderr

    def test_a_missing_file_still_reports_usage_not_a_listing(self, tmp_path):
        result = self._run(tmp_path, "--ui-without-references")
        assert result.returncode == 2
        assert "not found" in result.stderr

    def test_the_flag_in_either_position_is_accepted(self, tmp_path):
        self._issues_md(tmp_path)
        trailing = subprocess.run(
            [sys.executable, str(VALIDATE), "issues.md",
             "--ui-without-references"],
            cwd=str(tmp_path), capture_output=True, text=True)
        assert trailing.returncode == 0
        assert "ISSUE-001" in trailing.stdout


class TestTheAddedFieldsAreAccepted:
    def test_a_block_carrying_every_template_field_validates_clean(
            self, tmp_path):
        """AC: the three fields the planner used to drop are accepted."""
        validate_issues = _load("validate_issues")
        values = {
            "Track": "platform", "UI": "false", "Platform": "web",
            "Manual": "false", "Spec-Required": "false", "Spec": "none",
            "PRD-Ref": "none", "References": "none", "Priority": "P1",
            "Estimate": "1d", "Status": "backlog", "Owner": "", "Branch": "",
            "GH-Issue": "", "PR": "", "Depends-On": "none",
        }
        names = issue_field_names()
        unknown = [n for n in names if n not in values]
        assert not unknown, (
            f"templates/issues.md grew {unknown}; this fixture builds its "
            f"input from the template's own field names, so give the new "
            f"field a value here rather than letting it fall out")
        lines = "\n".join(f"- {n}: {values[n]}".rstrip() for n in names)
        body = (f"# Issues\n\n## Board\n- [ ] ISSUE-001: Add a thing\n\n"
                f"## Issue Detail\n\n### ISSUE-001: Add a thing\n{lines}\n\n"
                f"#### Acceptance Criteria (DoD)\n"
                f"- [ ] Given a, when b, then c\n"
                f"- [ ] Given d, when e, then f\n")
        path = tmp_path / "issues.md"
        path.write_text(body, encoding="utf-8")
        issues = validate_issues.parse_issues(body)
        assert len(issues) == 1
        assert issues[0]["references"] == "none"
        assert issues[0]["ui"] == "false"
        assert validate_issues.validate_errors(issues, tmp_path) == []

    def test_parse_issues_carries_the_ui_field(self):
        validate_issues = _load("validate_issues")
        issues = validate_issues.parse_issues(
            "### ISSUE-001: x\n- UI: TRUE\n- References: none\n")
        assert issues[0]["ui"] == "true", "UI is compared lowercase"


class TestTheFieldListReachesActorsNoBriefCovers:
    """`agents/*.md` are hand-written; `gen_skills.py` globs
    `skills/*/SKILL.md.tmpl` only. `agents/team-lead.md` invokes the planner at
    six sites to author follow-up, dropped and re-sequenced issues, so deleting
    the planner's copy without giving THOSE paths a source made sprint mode
    strictly worse than the drift it fixed: the instruction "every field from
    the list in your brief" pointed at an input that did not exist.

    The list now reaches team-lead through `/sprint`'s prompt, not through a
    subprocess. The CLI rows below cover a DIAGNOSTIC entry point with no
    production caller — see `_main`'s docstring, which says so rather than
    claiming one."""

    def test_the_cli_prints_the_same_list_the_token_resolves_to(self):
        result = subprocess.run(
            [sys.executable, str(KIT_ROOT / "scripts" / "fragments.py"),
             "--issue-fields"], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert result.stdout.rstrip("\n") == issue_fields_fragment(), (
            "the CLI and the token must be the same list, or there are two "
            "sources again")

    def test_the_cli_refuses_anything_else(self):
        for args in ([], ["--nope"], ["--issue-fields", "extra"]):
            result = subprocess.run(
                [sys.executable, str(KIT_ROOT / "scripts" / "fragments.py"),
                 *args], capture_output=True, text=True)
            assert result.returncode == 2, (args, result.returncode)
            assert "--issue-fields" in result.stderr

    def test_team_lead_is_told_to_run_it_before_invoking_the_planner(self):
        text = (KIT_ROOT / "agents" / "team-lead.md").read_text(
            encoding="utf-8")
        assert "## Issue Field Schema" in text, (
            "agents/team-lead.md invokes the planner and carries no way to "
            "give it the field list — `{{ISSUE_FIELDS}}` cannot reach a "
            "hand-written agent file, so the list has to arrive in the prompt "
            "`/sprint` sends it")
        # BEFORE the first invocation it governs. The first version compared
        # against "**Registry write contract.**", a paragraph that is itself
        # downstream of all six `Invoke **planner**` sites — so the rule sat at
        # line 176 with every invocation above it and the test passed.
        import re as _re  # noqa: PLC0415
        # Case-insensitive: one of the six sites reads "invoke **planner**"
        # mid-sentence, and a case-sensitive count found five.
        invocations = [m.start() for m in
                       _re.finditer(r"invoke \*\*planner\*\*", text,
                                    _re.IGNORECASE)]
        assert len(invocations) >= 6, (
            f"{len(invocations)} planner invocations found, expected at least "
            f"6 — re-point this test if they moved")
        # NOT `worktree.sh root`. The previous version of this assertion
        # pinned that command as the required resolution — and it does not
        # resolve: in a plugin install `scripts/worktree.sh` is not in the
        # project (exit 127), and where it exists `root` returns
        # `git rev-parse --show-toplevel` of the CWD, i.e. the project under
        # test rather than the kit, so `$ROOT/scripts/fragments.py` exits 2.
        # The test pinned the broken answer, which is why six rounds of review
        # left it in place.
        schema_at = text.index("## Issue Field Schema")
        assert "exit 127" in text and "exits 2" in text, (
            "team-lead must say why it does not resolve a path itself, or the "
            "next editor reintroduces the command")
        assert "never let the planner invent the list" in text.lower(), (
            "team-lead must say what to do when the block is absent")
        assert schema_at < invocations[0], (
            "the field-list rule sits AFTER the first planner invocation it "
            "governs; a reader reaches the invocation first")

        # The producing end: `/sprint` must carry the block AND require it in
        # the prompt, or team-lead's instruction points at nothing. This is the
        # receiving-instruction half the planner's own text got wrong — a step
        # delegated to "the caller" is a no-op until the caller is told.
        sprint = (KIT_ROOT / "skills" / "sprint" / "SKILL.md").read_text(
            encoding="utf-8")
        assert "## Issue Field Schema" in sprint, sprint[:200]
        for name in issue_field_names():
            assert f"- {name}:" in sprint, (
                f"/sprint's schema block omits {name}, so team-lead forwards "
                f"a partial list")
        # The prompt carries a REFERENCE to the block, not the 16 lines: the
        # orchestrating model is told to paste the section that lives further
        # down the same brief. An earlier version of this assertion checked
        # `"## Issue Field Schema" in tail` over a 1800-byte window and was
        # satisfied by the heading alone — measured, `"- Track:" in tail` was
        # False. The window was also a magic constant with 1329 bytes of slack,
        # so unrelated prose added above would slide the heading out.
        prompt_at = sprint.index("You are the team-lead agent.")
        end = sprint.index("```", sprint.index("Do NOT loop.", prompt_at))
        prompt = sprint[prompt_at:end]
        assert "## Issue Field Schema" in prompt, (
            "/sprint carries the block but its team-lead prompt does not "
            "reference it")
        instruction = " ".join(
            prompt[prompt.index("## Issue Field Schema"):].split())
        assert "from this brief, verbatim" in instruction, (
            f"the prompt must say WHERE the block comes from and that it is "
            f"copied unchanged, or the model paraphrases it: {instruction}")
        assert "returns without writing an issue" in instruction, (
            "the prompt must say what happens without it")

    #: Harvested, not listed. The first version was ONE hard-coded row, so it
    #: proved nothing about any other call site: a repo-wide audit found
    #: `bash scripts/worktree.sh root` and `bash scripts/wt_cleanup.sh
    #: <branch>` ungranted in `/kickoff` — including the very command an
    #: earlier draft of this PR added to `agents/team-lead.md`.
    #:
    #: The command is captured WITH its arguments. Truncating at the script
    #: name produced 43 false positives, because a grant is `cmd *` and matches
    #: a command starting with `cmd ` — a test that over-refuses would block
    #: legitimate work, which this repo's rule never licenses.
    #: Inline backticks OR a fenced block. Keyed on inline backticks alone it
    #: missed every command in a ```bash fence — about thirty call sites across
    #: thirteen skills, one of them genuinely ungranted
    #: (`bash scripts/registry_edit.sh issues.md -- …` in `/kickoff`, four
    #: lines below the two gaps the inline-only version did catch). A harvest
    #: that silently covers one syntax reads as "every call site" when it is
    #: not.
    _BRIEF_COMMAND_RE = re.compile(
        r"(?:`|^)((?:bash|python3) (?:\$\{CLAUDE_PLUGIN_ROOT\}/)?"
        r"scripts/[^`\n]+?)(?:`|$)", re.M)

    @staticmethod
    def _grant_line(text: str) -> str:
        head = text.split("---", 2)[1] if text.startswith("---") else ""
        for line in head.split("\n"):
            if line.startswith("allowed-tools:"):
                return line.split(":", 1)[1]
        return ""

    @classmethod
    def _ungranted(cls, text: str) -> list[str]:
        grant_line = cls._grant_line(text)
        if re.search(r"\bBash\b(?!\()", grant_line):
            return []          # a bare `Bash` grant covers everything
        patterns = re.findall(r"Bash\(([^)]*)\)", grant_line)
        out = []
        for command in sorted({m.group(1)
                               for m in cls._BRIEF_COMMAND_RE.finditer(text)}):
            if not any(
                    (pattern.endswith("*")
                     and (command.startswith(pattern[:-1])
                          or command.rstrip() == pattern[:-1].rstrip()))
                    or command == pattern
                    for pattern in patterns):
                out.append(command)
        return out

    def test_no_brief_names_a_command_it_is_not_granted(self):
        """A denied tool call is neither exit 0 nor exit 2 — it is a third
        state no brief's fallback covers, so the step silently becomes a no-op
        that still reports success. Every generated skill, every call site."""
        gaps = {}
        for path in sorted(KIT_ROOT.glob("skills/*/SKILL.md")):
            ungranted = self._ungranted(path.read_text(encoding="utf-8"))
            if ungranted:
                gaps[path.parent.name] = ungranted
        assert not gaps, (
            f"briefs name commands their `allowed-tools` does not grant: "
            f"{gaps}")

    @pytest.mark.parametrize("skill,command", [
        ("kickoff", "python3 scripts/validate_issues.py "
                    "--ui-without-references issues.md"),
    ])
    def test_every_command_a_brief_names_is_granted(self, skill, command):
        """A denied tool call is neither exit 0 nor the output the brief tells
        the agent to report. `/kickoff` 6.4 was added by this change with no
        matching `allowed-tools` grant — the grants cover
        `${CLAUDE_PLUGIN_ROOT}/scripts/*` and the command is relative."""
        text = (KIT_ROOT / "skills" / skill / "SKILL.md").read_text(
            encoding="utf-8")
        assert command in text, f"{skill} does not run {command!r}"
        grants = next(l for l in text.splitlines()
                      if l.startswith("allowed-tools:"))
        script = command.split()[1]
        assert f"Bash(python3 {script} *)" in grants or \
            "Bash(python3 scripts/*)" in grants, (
            f"{skill} runs `{command}` and no grant matches it: {grants}")

    def test_the_planner_is_told_what_to_do_when_the_brief_has_no_list(self):
        text = (KIT_ROOT / "agents" / "planner.md").read_text(
            encoding="utf-8")
        assert "do not reconstruct the list" in text.lower(), (
            "the planner must refuse rather than invent a list — inventing one "
            "is exactly the drift this change deleted")


class TestTheCodeDerivedOracle:
    """The fence told the harvest where the list ENDS. It did not tell it
    whether a field had LEFT the list, and the check that was supposed to —
    a scan from the fence's close to the first `#` — had a window the template's
    author can shrink to nothing. Measured on the committed PR: closing the
    fence early and adding `#### Tracking fields` shipped 10 of 16 fields,
    `gen_skills.py --dry-run` reported all 20 skills fresh, and the full suite
    was byte-identical to baseline. Four position heuristics and then the fence
    itself: five defeats at the same spot, because every one of them was a
    CONTENT predicate over the document whose author is the adversary.

    `consumed_field_names()` is not a predicate over that document. It reads
    the kit's own `_extract_field(<block>, "<Name>")` call sites, and
    `templates/issues.md` cannot be edited to make `sprint_queue.py` stop
    reading `Status`.
    """

    def test_the_oracle_reads_code_not_the_template(self):
        consumed = issue_fields_fragment  # import guard
        assert consumed
        names = _fragments.consumed_field_names()
        assert names, "the oracle found no consumers at all"
        # Every name it returns is really read by a file under `scripts/`.
        for name in sorted(names):
            hits = [p.name for p in (KIT_ROOT / "scripts").rglob("*.py")
                    if f'"{name}"' in p.read_text(encoding="utf-8")
                    and "_extract_field" in p.read_text(encoding="utf-8")]
            assert hits, f"{name} is claimed as consumed by nothing"

    @pytest.mark.parametrize("field", [
        "Status", "Depends-On", "PR", "GH-Issue", "UI", "Spec-Required",
        "References", "PRD-Ref", "Estimate", "Priority", "Track", "Manual",
        "Spec",
    ])
    def test_dropping_a_consumed_field_from_the_fence_refuses(
            self, field, tmp_path, monkeypatch):
        """Each of these is read out of an issue block by the kit's own code.
        A brief that omits one produces issues missing it, and the reader then
        consumes a field the author was never told to write."""
        kit = tmp_path / "kit"
        (kit / "templates").mkdir(parents=True)
        (kit / "scripts").mkdir()
        template = KIT_ROOT / "templates" / "issues.md"
        body = template.read_text(encoding="utf-8")
        attacked = "\n".join(line for line in body.split("\n")
                             if not line.startswith(f"- {field}:"))
        assert attacked != body, f"{field} is not in the fence to begin with"
        (kit / "templates" / "issues.md").write_text(attacked, encoding="utf-8")
        (kit / "scripts" / "fragments.py").write_text(
            (KIT_ROOT / "scripts" / "fragments.py").read_text(encoding="utf-8"),
            encoding="utf-8")
        # A consumer that reads the field, so the oracle has a source.
        (kit / "scripts" / "fake_consumer.py").write_text(
            f'x = _extract_field(block, "{field}")\n', encoding="utf-8")

        module = _load_from(kit / "scripts" / "fragments.py", "fr_attacked")
        with pytest.raises(ValueError) as caught:
            module.issue_fields_fragment()
        assert field in str(caught.value), str(caught.value)

    def test_the_boundary_is_measured_not_claimed(self):
        """A disclosed residual is a CLAIM. This names exactly which template
        fields the oracle does NOT guarantee, so the gap is reviewable instead
        of implicit — and it narrows by itself the moment code starts reading
        one of them through `_extract_field`."""
        in_fence = set(issue_field_names())
        consumed = _fragments.consumed_field_names()
        unguarded = sorted(in_fence - consumed)
        # These three are load-bearing: the ENGINE closes 13 of 16 fields and
        # this list closes the other 3. Moving only `Owner` and `Branch` out of
        # the fence ships a 14-field list that `fragments.py` accepts and
        # `gen_skills.py` regenerates — the only thing that notices is this
        # assertion. `Platform` is not harmless either: `skills/implement/
        # SKILL.md` branches on it ("`mobile` -> `--mobile`, `desktop` ->
        # `--desktop`"), so dropping it makes `/implement` read a field the
        # author was never told to write. It is absent from the oracle only
        # because no `_extract_field` call reads it.
        # `Platform` left this list when ISSUE-146 merged: its
        # `_issue_platform` reads the field through `_extract_field`, so the
        # oracle now guards 14 of 16 rather than 13, and the guard narrowed by
        # itself exactly as its docstring says it would. Cause (d) below, and
        # the message named it correctly across the merge.
        # `Branch` left it with ISSUE-158: `_issue_branch_field` reads it
        # through `_extract_field` to pick the comparison target of
        # `implement/test-plan` (SPEC-158 §2). Cause (d) again; 15 of 16.
        assert unguarded == ["Owner"], (
            f"the set of template fields no `_extract_field` call reads has "
            f"changed to {unguarded}. Check which cause, in this order:\n"
            f"  (a) a field was REMOVED FROM THE FENCE. This is the defect the "
            f"whole guard exists to stop — measured, deleting `- Owner:` and "
            f"`- Branch:` regenerates 20 skills with rc 0 and only this "
            f"assertion objects. Do NOT shorten the expected list to make it "
            f"pass; put the fields back.\n"
            f"  (b) a NEW field was added to the fence and nothing reads it "
            f"yet — expected; add it here.\n"
            f"  (c) a consumer became UNPARSEABLE, so its names vanished from "
            f"the oracle — check the warning `consumed_field_names` prints.\n"
            f"  (d) a field gained a reader — coverage grew; remove it here.")
        assert consumed <= in_fence, sorted(consumed - in_fence)

    def test_the_oracle_harvests_every_literal_call_site(self):
        """Completeness, not just soundness.

        `test_the_oracle_reads_code_not_the_template` checks that every name
        the oracle returns is really consumed — and it PASSED on a tree where
        a commented-out `_extract_field(block, "Legacy")` had been added,
        because its check was `f'"{name}"' in text and "_extract_field" in
        text` over the same file. Soundness over a text match proves nothing
        about the direction that matters: UNDER-harvest silently disarms the
        guard.

        This walks every consumer's AST independently and compares.
        """
        import ast as _ast  # noqa: PLC0415
        expected: set[str] = set()
        for directory in ("scripts", "hooks"):
            base = KIT_ROOT / directory
            if not base.is_dir():
                continue
            for path in sorted(base.rglob("*.py")):
                if path.resolve() == (
                        KIT_ROOT / "scripts" / "fragments.py").resolve():
                    continue
                try:
                    tree = _ast.parse(path.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError, SyntaxError):
                    continue
                for node in _ast.walk(tree):
                    if (isinstance(node, _ast.Call)
                            and getattr(node.func, "id", None)
                            == "_extract_field"
                            and len(node.args) > 1
                            and isinstance(node.args[1], _ast.Constant)
                            and isinstance(node.args[1].value, str)):
                        expected.add(node.args[1].value)
        assert _fragments.consumed_field_names() >= expected, (
            f"the oracle missed literal call sites: "
            f"{sorted(expected - _fragments.consumed_field_names())}")

    @pytest.mark.parametrize("snippet,harvested", [
        ('# x = _extract_field(block, "Legacy")', False),
        ('"""see _extract_field(block, "Legacy")"""', False),
        ('x = _extract_field(part, "Legacy")', True),
        # Both FALSE, deliberately. Round 6 added a keyword-argument branch
        # and an `ast.Attribute` branch; measured, neither harvests anything on
        # this tree — all 13 names come from a positional argument to a bare
        # `_extract_field` — while both widen the only direction that matters,
        # refusing a correct template. An `ast.Attribute` branch makes ANY
        # method of that name on ANY object a seam call. If a real call site
        # ever uses either form, `test_the_oracle_harvests_every_literal_call
        # _site` fails and these rows flip with it.
        ('x = _extract_field(part, field_name="Legacy")', False),
        ('x = mod._extract_field(part, "Legacy")', False),
        ('x = [_extract_field(p, "Legacy") for p in ps]', True),
    ])
    def test_a_commented_out_call_is_not_a_call_site(self, snippet, harvested,
                                                     tmp_path):
        """A plain-text pattern made a COMMENT a call site: appending two
        commented lines to any file under `scripts/` made the harvest demand
        `Legacy` and `gen_skills.py` died on it — **no skill could be
        generated at all**, for a field nothing reads. A false refusal that
        blocks the whole build, which this repo's rules never license, and the
        likeliest author of such a line is a commit documenting this seam."""
        import ast as _ast  # noqa: PLC0415
        names = _fragments._literal_field_names(_ast.parse(snippet))
        assert ("Legacy" in names) is harvested, (snippet, names)

    def test_a_field_above_the_fence_is_caught_by_the_ORACLE(self):
        """Round 5 added a positional scan above the fence; round 6 removed it
        because it refused `- Note: every field below is required…`, an
        ordinary prose bullet, on a justification that was a claim about the
        document's current content. The case that matters is covered without
        it: a CONSUMED field above the fence is not inside the fence, so the
        oracle names it."""
        template = (KIT_ROOT / "templates" / "issues.md").read_text(
            encoding="utf-8")
        lines = template.split("\n")
        moved = [line for line in lines if not line.startswith("- Status:")]
        at = next(i for i, line in enumerate(moved)
                  if line.startswith("```issue-fields"))
        attacked = "\n".join(
            moved[:at] + ["- Status: backlog | doing"] + moved[at:])
        with pytest.raises(ValueError, match="Status"):
            _harvest_from(attacked)

        prose = "\n".join(
            lines[:at] + ["- Note: every field below is required."]
            + lines[at:])
        assert len(_harvest_from(prose).split("\n")) == 16, (
            "a prose bullet above the fence is not a dropped field")

    def test_an_example_fence_above_the_detail_heading_is_allowed(self):
        """The count ran over the whole FILE while the search ran over the
        detail block, so a commented-out example fence elsewhere refused with
        "a second block is a second half of the list" — wrong, and it blocks a
        template documenting its own schema. Reverting the window to `text`
        survived the full suite, so this is the pin it lacked."""
        template = (KIT_ROOT / "templates" / "issues.md").read_text(
            encoding="utf-8")
        example = ("<!-- example, not the schema:\n```issue-fields\n"
                   "- Decoy: x\n```\n-->\n\n")
        assert len(_harvest_from(example + template).split("\n")) == 16

    def test_the_above_fence_residual_is_asymmetric(self):
        """A disclosed residual is a CLAIM — this measures it.

        Round 6 removed the above-the-fence scan and its comment called the
        three positions equivalent. They are not: a field no code reads is
        refused immediately BELOW the fence close and carried silently
        immediately ABOVE the opening. The gap is real, narrow, and narrows to
        nothing the moment any code reads the field — but it is a fact, not a
        framing, so it is pinned here rather than asserted in a comment.
        """
        template = (KIT_ROOT / "templates" / "issues.md").read_text(
            encoding="utf-8")
        lines = template.split("\n")
        at = next(i for i, line in enumerate(lines)
                  if line.startswith("```issue-fields"))
        close = next(i for i in range(at + 1, len(lines))
                     if lines[i].strip() == "```")
        new_field = "- Rollout: canary | full"

        inside = "\n".join(lines[:close] + [new_field] + lines[close:])
        assert len(_harvest_from(inside).split("\n")) == 17, "inside: carried"

        below = "\n".join(lines[:close + 1] + [new_field] + lines[close + 1:])
        with pytest.raises(ValueError, match="Rollout"):
            _harvest_from(below)

        above = "\n".join(lines[:at] + [new_field] + lines[at:])
        carried = _harvest_from(above)
        assert "Rollout" not in carried, (
            "if this now refuses or carries Rollout, the residual changed — "
            "update the comment in `issue_fields_fragment` that states it")
        assert len(carried.split("\n")) == 16

    def test_a_bom_prefixed_consumer_is_still_scanned(self, tmp_path):
        """CPython's loader strips a BOM; `ast.parse(read_text("utf-8"))` does
        not. So a BOM-prefixed consumer kept importing and running while
        silently leaving the harvest: measured on `validate_issues.py`, the
        oracle dropped 13 names to 8 — losing `Estimate`, `PRD-Ref`,
        `References`, `Spec`, `Spec-Required` — and `--dry-run` still reported
        all 20 skills fresh."""
        import shutil  # noqa: PLC0415
        kit = tmp_path / "kit"
        shutil.copytree(KIT_ROOT, kit, symlinks=True,
                        ignore=shutil.ignore_patterns(
                            ".git", ".venv", "__pycache__", ".worktrees",
                            "node_modules"))
        target = kit / "scripts" / "validate_issues.py"
        target.write_bytes(b"\xef\xbb\xbf" + target.read_bytes())
        module = _load_from(kit / "scripts" / "fragments.py", "fr_bom")
        assert len(module.consumed_field_names()) == len(
            _fragments.consumed_field_names())

    def test_an_unparseable_consumer_is_recorded_not_swallowed(self, tmp_path):
        """"Computed and empty" and "could not compute" were the same answer."""
        import shutil  # noqa: PLC0415
        kit = tmp_path / "kit"
        shutil.copytree(KIT_ROOT, kit, symlinks=True,
                        ignore=shutil.ignore_patterns(
                            ".git", ".venv", "__pycache__", ".worktrees",
                            "node_modules"))
        (kit / "scripts" / "_broken.py").write_text("def f(:\n",
                                                    encoding="utf-8")
        module = _load_from(kit / "scripts" / "fragments.py", "fr_broken")
        module.consumed_field_names()
        assert any("_broken.py" in entry
                   for entry in module._UNPARSEABLE_CONSUMERS), (
            module._UNPARSEABLE_CONSUMERS)

    def test_a_python_hook_is_scanned(self, tmp_path):
        """`hooks/` holds one `hooks.json`, so after the glob narrowed to
        `*.py` the directory could not contribute even in principle and
        `_CONSUMER_DIRS = ("scripts",)` survived the suite. It is kept for a
        named future trigger, and this proves the path works rather than
        leaving a branch nobody can fire."""
        import shutil  # noqa: PLC0415
        kit = tmp_path / "kit"
        shutil.copytree(KIT_ROOT, kit, symlinks=True,
                        ignore=shutil.ignore_patterns(
                            ".git", ".venv", "__pycache__", ".worktrees",
                            "node_modules"))
        (kit / "hooks").mkdir(exist_ok=True)
        (kit / "hooks" / "on_issue.py").write_text(
            'def read(block):\n    return _extract_field(block, "Owner")\n',
            encoding="utf-8")
        module = _load_from(kit / "scripts" / "fragments.py", "fr_hook")
        assert "Owner" in module.consumed_field_names(), (
            "a Python hook under hooks/ is not scanned, so the directory in "
            "_CONSUMER_DIRS is a branch that cannot fire")

    @pytest.mark.parametrize("name", ["Design_Ref", "Design Ref", "2FA",
                                      "spec.path", ""])
    def test_a_name_the_fence_cannot_hold_is_not_harvested(self, name):
        """The UNSATISFIABLE refusal. Round 5's regex constrained the harvested
        name to `_FIELD_LINE_RE`'s alphabet; round 6 replaced it with "any
        non-empty str" and the two predicates deadlocked — the oracle demanded
        the field be moved INSIDE the fence and the fence check demanded it be
        moved OUT, so `gen_skills.py` could not complete and NO skill could be
        regenerated."""
        import ast as _ast  # noqa: PLC0415
        source = f'x = _extract_field(block, {name!r})\n'
        assert name not in _fragments._literal_field_names(_ast.parse(source))

    def test_a_consumer_in_a_SUBDIRECTORY_is_scanned(self, tmp_path):
        """`rglob("*.py")` -> `glob("*.py")` survived the suite: no test put a
        consumer anywhere but the top level of `scripts/`."""
        import shutil  # noqa: PLC0415
        kit = tmp_path / "kit"
        shutil.copytree(KIT_ROOT, kit, symlinks=True,
                        ignore=shutil.ignore_patterns(
                            ".git", ".venv", "__pycache__", ".worktrees",
                            "node_modules"))
        nested = kit / "scripts" / "readers" / "deep"
        nested.mkdir(parents=True)
        (nested / "reader.py").write_text(
            'def read(block):\n    return _extract_field(block, "Owner")\n',
            encoding="utf-8")
        module = _load_from(kit / "scripts" / "fragments.py", "fr_nested")
        assert "Owner" in module.consumed_field_names(), (
            "a consumer in a subdirectory is not scanned")

    def test_the_unparseable_warning_reaches_the_operator(self, tmp_path,
                                                          capsys):
        """Recording the list and not printing it is a silent no-op: deleting
        the report left the whole suite green because the sibling test reads
        `_UNPARSEABLE_CONSUMERS` directly. The subject being incomplete has to
        reach whoever runs `gen_skills.py`."""
        import shutil  # noqa: PLC0415
        import subprocess  # noqa: PLC0415
        kit = tmp_path / "kit"
        shutil.copytree(KIT_ROOT, kit, symlinks=True,
                        ignore=shutil.ignore_patterns(
                            ".git", ".venv", "__pycache__", ".worktrees",
                            "node_modules"))
        (kit / "scripts" / "_broken.py").write_text("def f(:\n",
                                                    encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(kit / "scripts" / "gen_skills.py"),
             "--dry-run"], capture_output=True, text=True, cwd=str(kit))
        assert result.returncode == 0, result.stderr
        assert "could not be parsed" in result.stderr, (
            f"the incomplete subject was not reported: {result.stderr!r}")
        assert "_broken.py" in result.stderr, result.stderr

    @pytest.mark.parametrize("kind", ["fifo", "directory"])
    def test_a_non_regular_py_file_does_not_hang_the_build(self, kind,
                                                           tmp_path):
        """`if not path.is_file(): continue` was deleted without being
        mentioned, and a non-regular `*.py` then hung the whole skill build:
        `mkfifo scripts/zz_pipe.py` made `gen_skills.py --dry-run` block in
        `open()` forever with no message and no exit code, and a directory
        named `*.py` printed `[Errno 21] Is a directory` five times, once per
        `{{ISSUE_FIELDS}}` call site."""
        import os as _os  # noqa: PLC0415
        import shutil  # noqa: PLC0415
        import subprocess  # noqa: PLC0415
        kit = tmp_path / "kit"
        shutil.copytree(KIT_ROOT, kit, symlinks=True,
                        ignore=shutil.ignore_patterns(
                            ".git", ".venv", "__pycache__", ".worktrees",
                            "node_modules"))
        target = kit / "scripts" / "zz_nonregular.py"
        if kind == "fifo":
            _os.mkfifo(target)
        else:
            target.mkdir()

        result = subprocess.run(
            [sys.executable, str(kit / "scripts" / "gen_skills.py"),
             "--dry-run"], capture_output=True, text=True, cwd=str(kit),
            timeout=60)
        assert result.returncode == 0, (result.stdout, result.stderr)
        assert "fresh" in result.stdout, result.stdout
        assert "Is a directory" not in result.stderr, result.stderr

    def test_a_name_with_a_trailing_newline_is_not_harvested(self):
        """Python's `$` matches BEFORE a trailing newline, so
        `_extract_field(b, "Owner\\n")` was harvested as `Owner\\n` and produced
        "the fence does not list ['Owner\\n'] … Move it back inside the fence"
        — a refusal no template edit can satisfy, because `_field_names` reads
        the fence line by line and a name can never contain a newline. The
        commit that added the pattern claimed it was "the SAME predicate, so
        the two sides cannot deadlock"; `$` made that false."""
        import ast as _ast  # noqa: PLC0415
        for name in ("Owner\n", "Owner\r\n", "Owner\n\n"):
            harvested = _fragments._literal_field_names(
                _ast.parse(f"x = _extract_field(block, {name!r})\n"))
            assert harvested == set(), (name, harvested)
        assert _fragments._literal_field_names(
            _ast.parse('x = _extract_field(block, "Owner")\n')) == {"Owner"}
