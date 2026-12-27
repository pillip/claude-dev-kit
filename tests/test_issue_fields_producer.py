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
from fragments import issue_field_names, issue_fields_fragment  # noqa: E402
from gen_skills import RESOLVERS  # noqa: E402


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        name, KIT_ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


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
    the list in your brief" pointed at an input that did not exist."""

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
        assert "scripts/fragments.py\" --issue-fields" in text, (
            "agents/team-lead.md invokes the planner and carries no way to "
            "give it the field list — `{{ISSUE_FIELDS}}` cannot reach a "
            "hand-written agent file")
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
        assert "worktree.sh root" in text, (
            "team-lead must RESOLVE the kit root: a plugin install copies no "
            "files into the project, so a bare `python3 scripts/fragments.py` "
            "exits 2 — and the planner is told to return without writing, so a "
            "sprint REVIEW phase would author no follow-up issue at all")
        assert "never let the planner proceed without it" in text, (
            "team-lead must say what to do when the command fails")
        assert text.index('fragments.py" --issue-fields') < invocations[0], (
            "the field-list rule sits AFTER the first planner invocation it "
            "governs; a reader reaches the invocation first")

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
