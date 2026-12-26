"""Tests for scripts/prd_section.py — quoting a PRD section verbatim.

The point of the script is that a developer reads the PRD's OWN words rather
than an LLM paraphrase of a derived document, so the tests are about fidelity
and about refusing when fidelity cannot be guaranteed:

* the section is byte-identical to the source, fence contents included;
* an ambiguous or missing ref is an ERROR, not a first match;
* a failing ref prints nothing on stdout, because a partial answer pasted in as
  authoritative is worse than none.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

_HERE = os.path.dirname(__file__)
SCRIPT = os.path.join(_HERE, "..", "scripts", "prd_section.py")

#: A PRD shaped like the ones this feature exists for: numbered sections, an
#: exact copy table, a DUPLICATED heading, and a fenced block whose contents
#: look exactly like a heading.
PRD = """# Product

Intro paragraph.

## 5. Checkout

Checkout intro.

### 5.4 Copy deck

| key | text |
|---|---|
| cta | Pay now |

Exact strings above are authoritative.

### 5.5 States

Idle, pending, failed.

## 6. Settings

Settings intro.

### 5.4 Copy deck

A DUPLICATE heading, deliberately.

## 7. Fenced

```python
# 5.4 Copy deck
def f(): ...
```

Real content after the fence.
"""


def _run(ref: str, cwd: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, SCRIPT, ref],
        cwd=cwd, capture_output=True, text=True,
    )


@pytest.fixture()
def prd(tmp_path):
    (tmp_path / "PRD.md").write_text(PRD, encoding="utf-8")
    return str(tmp_path)


class TestResolution:
    def test_a_section_is_quoted_verbatim_to_the_next_peer_heading(self, prd):
        """From its own heading to the line before the next heading of the same
        or a higher level — not to the next heading of ANY level, which would
        truncate a section at its first subsection."""
        result = _run("PRD.md#5-checkout", prd)
        assert result.returncode == 0, result.stderr
        body = result.stdout
        assert "## 5. Checkout" in body
        assert "### 5.4 Copy deck" in body, "a subsection must not truncate it"
        assert "| cta | Pay now |" in body, "the exact copy table is the point"
        assert "### 5.5 States" in body
        assert "## 6. Settings" not in body, "the next PEER heading ends it"

    def test_the_quoted_text_is_byte_identical_to_the_source(self, prd):
        """Fidelity is the whole feature, so this compares against the file
        rather than against a re-typed expectation."""
        result = _run("PRD.md#5-5", prd)
        assert result.returncode == 0, result.stderr
        source = PRD.split("### 5.5 States", 1)[1].split("## 6. Settings", 1)[0]
        expected = "### 5.5 States" + source.rstrip("\n")
        emitted = result.stdout.split("\n", 1)[1].rstrip("\n")
        assert emitted == expected, f"{emitted!r} != {expected!r}"

    def test_a_numbered_section_is_reachable_by_its_NUMBER(self, prd):
        """`PRD.md#5-5` means section 5.5. An author citing a numbered spec
        writes the number, not the slug of its title — and the slug still
        works."""
        by_number = _run("PRD.md#5-5", prd)
        by_slug = _run("PRD.md#55-states", prd)
        assert by_number.returncode == 0, by_number.stderr
        assert by_slug.returncode == 0, by_slug.stderr
        assert by_number.stdout.split("\n", 1)[1] == by_slug.stdout.split("\n", 1)[1]

    def test_a_heading_inside_a_FENCE_is_not_a_heading(self, prd):
        """A `#` inside a code fence is code. Treating it as a section would
        truncate the section the caller asked for, and would make an ordinary
        Python comment collide with a real heading — which this fixture has, on
        purpose: `# 5.4 Copy deck` appears inside the fence."""
        result = _run("PRD.md#7-fenced", prd)
        assert result.returncode == 0, result.stderr
        assert "def f(): ..." in result.stdout
        assert "Real content after the fence." in result.stdout, (
            "the fence's interior must not end the section"
        )

    def test_several_refs_are_quoted_in_order(self, prd):
        result = _run("PRD.md#5-5,PRD.md#6-settings", prd)
        assert result.returncode == 0, result.stderr
        assert result.stdout.index("5.5 States") < result.stdout.index("6. Settings")

    def test_each_section_is_labelled_with_the_ref_it_came_from(self, prd):
        """The output is pasted into a developer's context beside derived docs
        that may contradict it, so each block says which ref produced it and
        that it is authoritative."""
        result = _run("PRD.md#5-5", prd)
        assert "PRD.md#5-5" in result.stdout
        assert "authoritative" in result.stdout


class TestFences:
    """A fence is closed only by a run of the SAME character, at least as long,
    with no info string. The first version normalised the length away
    (`marker[0] * 3`), so a four-backtick fence — the shape that wraps a
    markdown example, this repository's own house style — was closed by the
    first three-backtick line inside it. The quote then stopped at that inner
    line and exit stayed 0, so the gate passed and the developer was handed a
    TRUNCATED block labelled authoritative: a false pass in the one dimension
    the feature exists for.
    """

    LONG = (
        "# Product\n\n## 1. One\n\n"
        "````\n```python\n# 5. Fake heading\ndef f(): ...\n```\n````\n\n"
        "Real body of section one.\n\n## 2. Two\n\nx\n"
    )

    @pytest.fixture()
    def nested(self, tmp_path):
        (tmp_path / "A.md").write_text(self.LONG, encoding="utf-8")
        return str(tmp_path)

    def test_a_longer_fence_is_not_closed_by_a_shorter_run_inside_it(
        self, nested
    ):
        result = _run("A.md#1-one", nested)
        assert result.returncode == 0, result.stderr
        assert "Real body of section one." in result.stdout, (
            "the quote was truncated at the inner ``` line:\n" + result.stdout
        )
        # The END boundary, not only the start. Normalising the length to a
        # minimum of three closes the 4-fence at the bare ``` and then REOPENS
        # one at the real closing ````, which hides `## 2. Two` and makes
        # section one swallow the rest of the document. Asserting only that the
        # body survived cannot see that.
        assert "## 2. Two" not in result.stdout, (
            "section one ran past its next peer heading — a fence is still "
            "open when it should have closed:\n" + result.stdout
        )

    def test_a_heading_inside_a_longer_fence_is_not_a_section(self, nested):
        result = _run("A.md#5", nested)
        assert result.returncode == 2, result.stdout
        assert "no heading matches" in result.stderr

    def test_a_closing_fence_may_not_carry_an_info_string(self, tmp_path):
        """``` ruby mid-block opens nothing and closes nothing; treating it as
        a close would expose the rest of the block to heading parsing."""
        (tmp_path / "B.md").write_text(
            "# P\n\n## 1. One\n\n```\n```ruby\n# 9. Fake\n```\n\nBody.\n\n"
            "## 2. Two\n\nx\n", encoding="utf-8")
        assert _run("B.md#9", str(tmp_path)).returncode == 2

    def test_an_UNCLOSED_fence_does_not_hide_every_later_heading(self, tmp_path):
        (tmp_path / "U.md").write_text(
            "# P\n\n## 1. One\n\n```\nunclosed\n\n## 2. Two\n\nbody\n",
            encoding="utf-8")
        result = _run("U.md#1-one", str(tmp_path))
        assert result.returncode == 0, result.stderr


class TestSlugMatchesGitHub:
    """Measured against GitHub, not described as "GitHub-style".

    The first version disagreed on 5 of 14 realistic headings, in two classes
    that both arise from ordinary PRD punctuation. It mattered because an
    anchor copied from the rendered PRD then failed to resolve — and the gate
    reading it is BLOCKING, so the divergence blocked legitimate work.
    """

    @pytest.mark.parametrize("heading,anchor", [
        # Punctuation surrounded by spaces leaves TWO hyphens: GitHub drops the
        # punctuation, then maps each remaining space. Collapsing runs gave one.
        ("Terms & Conditions", "terms--conditions"),
        ("3. Login / Signup", "3-login--signup"),
        ("5. Checkout — the flow", "5-checkout--the-flow"),
        ("6. Errors: retry + backoff", "6-errors-retry--backoff"),
        # An underscore is a word character, so it survives punctuation
        # stripping and GitHub KEEPS it. Hyphenating it was wrong.
        ("4. API_Tokens", "4-api_tokens"),
        ("Simple Heading", "simple-heading"),
        ("7. Rate-limits", "7-rate-limits"),
    ])
    def test_the_anchor_github_would_generate_resolves(
        self, tmp_path, heading, anchor
    ):
        (tmp_path / "G.md").write_text(
            f"# Doc\n\n## {heading}\n\nBody here.\n", encoding="utf-8")
        result = _run(f"G.md#{anchor}", str(tmp_path))
        assert result.returncode == 0, (
            f"GitHub renders {heading!r} as #{anchor}; this refused it:\n"
            f"{result.stderr}"
        )
        assert "Body here." in result.stdout


class TestAvailableAnchors:
    """A refusal carries the anchors that DO resolve. Three things the first
    version got wrong made that list worse than useless to its reader.
    """

    NUMBERED = "# Doc\n\n" + "".join(
        f"## {n}. Section {n}\n\nBody {n}.\n\n" for n in range(1, 13))

    def test_both_the_number_AND_the_slug_are_offered(self, tmp_path):
        """It offered `_numeric_key(h) or _slug(h)`, so a NUMBERED PRD — the
        case this feature exists for — listed only `1, 2, 3` and never the slug
        the author was more likely reaching for. Both resolve, so both are
        offered."""
        (tmp_path / "N.md").write_text(self.NUMBERED, encoding="utf-8")
        err = _run("N.md#nope", str(tmp_path)).stderr
        assert "1-section-1" in err, err
        assert "1," in err or "1 " in err, err

    def test_the_list_is_in_DOCUMENT_order_not_sorted(self, tmp_path):
        """Sorting the strings showed `1, 10, 11, 12, 2, 3` and truncated
        before section 9."""
        (tmp_path / "N.md").write_text(self.NUMBERED, encoding="utf-8")
        err = _run("N.md#nope", str(tmp_path)).stderr
        offered = err.split("available:", 1)[1]
        assert offered.index("1,") < offered.index("2"), offered
        assert "10" not in offered.split("2")[0], (
            "sorted, not document order: " + offered
        )

    def test_an_anchor_the_script_would_REFUSE_is_not_offered(self, prd):
        """A duplicated heading was advertised, and replaying it returned
        "ambiguous" — the correction sent the reader into a second refusal."""
        err = _run("PRD.md#nope", prd).stderr
        assert "5-4" not in err, (
            "the duplicated 5.4 heading cannot be quoted, so it must not be "
            "offered as available:\n" + err
        )


class TestRefusal:
    @pytest.mark.parametrize("ref,needle", [
        ("PRD.md#5-4", "ambiguous"),
        ("PRD.md#9-9", "no heading matches"),
        ("missing.md#1", "cannot read"),
    ])
    def test_a_ref_that_cannot_be_quoted_exits_2_and_names_itself(
        self, prd, ref, needle
    ):
        result = _run(ref, prd)
        assert result.returncode == 2, (
            f"{ref!r} must be an error, got {result.returncode}:\n"
            f"{result.stdout}"
        )
        assert ref in result.stderr, result.stderr
        assert needle in result.stderr, result.stderr

    @pytest.mark.parametrize("value", [
        "FR-012",
        "Story-3",
        "PRD.md",
        "FR-012, Story-3",
        "none (kit self-development; superseded by PR #92)",
    ])
    def test_a_value_with_no_section_ref_exits_0_and_says_so(self, prd, value):
        """NOT an error. Both skills are told to pass the whole `PRD-Ref`
        value, and most values cite no section at all. The first version split
        the value and demanded every part be a section ref, so `FR-012` exited
        2 — and the skill prose reads a non-zero exit as "the PRD changed under
        you; stop and report it". That blocked legitimate work with a false
        diagnosis, which this repository's rule never licenses.

        Exit 0 with nothing on stdout would be indistinguishable from a silent
        drop, so the reason goes to stderr.
        """
        result = _run(value, prd)
        assert result.returncode == 0, (
            f"{value!r} cites no section; that is not a failure:\n"
            f"{result.stderr}"
        )
        assert result.stdout == "", result.stdout
        assert "no section-style ref" in result.stderr, result.stderr

    def test_a_mixed_value_quotes_the_section_and_ignores_the_rest(self, prd):
        """`FR-012, PRD.md#2-scope` is a legitimate value. The section is
        quoted; the `FR-012` part is not an error."""
        result = _run("FR-012, PRD.md#5-5, Story-3", prd)
        assert result.returncode == 0, result.stderr
        assert "PRD.md#5-5" in result.stdout
        assert "States" in result.stdout
        assert "FR-012" not in result.stderr

    def test_a_DUPLICATED_heading_is_an_error_not_a_first_match(self, prd):
        """Both occurrences are named, with line numbers.

        First-match would be worse than failing: the caller pastes the result in
        as "the section you asked for", and "one of the sections you might have
        meant" is not interchangeable with that.
        """
        result = _run("PRD.md#5-4", prd)
        assert result.returncode == 2
        assert "line 9" in result.stderr and "line 25" in result.stderr, (
            f"both occurrences must be located:\n{result.stderr}"
        )
        assert "line 32" not in result.stderr, (
            "the third `5.4` is inside a code fence and is not a heading"
        )

    def test_a_missing_anchor_names_the_anchors_that_DO_exist(self, prd):
        """A ref is usually a typo, and the fix is one of the available
        anchors — so the refusal carries them rather than only saying no."""
        result = _run("PRD.md#states", prd)
        assert result.returncode == 2
        assert "available:" in result.stderr, result.stderr
        assert "5-5" in result.stderr, result.stderr

    def test_one_failing_ref_prints_NOTHING_on_stdout(self, prd):
        """Even though the first ref resolved.

        A partial quote pasted in as authoritative is worse than none, because
        the caller cannot see what is missing from it.
        """
        result = _run("PRD.md#5-5,PRD.md#9-9", prd)
        assert result.returncode == 2
        assert result.stdout == "", (
            f"a partial answer reached stdout: {result.stdout!r}"
        )
        assert "9-9" in result.stderr

    def test_a_SETEXT_heading_is_refused_rather_than_guessed(self, tmp_path):
        """`Title\\n=====` has no level marker on its own line. Rather than
        guess, the anchor simply does not resolve — and the refusal lists what
        does, so the author can switch to an ATX heading."""
        (tmp_path / "PRD.md").write_text(
            "Overview\n========\n\nBody.\n\n## 2. Real\n\nMore.\n",
            encoding="utf-8")
        result = _run("PRD.md#overview", str(tmp_path))
        assert result.returncode == 2
        assert "no heading matches" in result.stderr
        assert "2" in result.stderr, "the ATX heading must still be offered"


class TestInvocation:
    @pytest.mark.parametrize("args", [[], ["a", "b"]])
    def test_wrong_arity_exits_2_with_usage(self, prd, args):
        result = subprocess.run(
            [sys.executable, SCRIPT, *args],
            cwd=prd, capture_output=True, text=True)
        assert result.returncode == 2
        assert "<file>.md#<anchor>" in result.stderr or "Usage" in result.stderr

    def test_an_empty_ref_list_is_an_error(self, prd):
        result = _run(" , ", prd)
        assert result.returncode == 2
        assert result.stdout == ""
