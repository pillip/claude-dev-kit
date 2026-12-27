"""ISSUE-133 / SPEC-133 — containment for author-written reference paths.

The rule under test was chosen by measurement, not by argument: three candidates
over twelve reference shapes, where "no symlink component" refused a symlink to
a file that IS in the repo and "must be tracked by git" additionally refused a
PNG a designer had just added. Both failures are in the direction this
repository's rule never licenses, so the chosen rule accepts one escape — an
untracked hardlink — inside a boundary SPEC-133 states.

Every shape in that table appears here, in both directions.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import reference_paths as rp  # noqa: E402


@pytest.fixture()
def repo(tmp_path):
    """The fixture SPEC-133 measured against, rebuilt here.

    Outside the repo: a secret. Inside: an ordinary PNG and HTML board, an
    untracked PNG, a symlink out, a symlinked directory out, a symlink to an
    in-repo file, and a hardlink to a file outside.
    """
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("OUTSIDE SECRET", encoding="utf-8")

    root = tmp_path / "repo"
    (root / "design").mkdir(parents=True)
    (root / "design" / "home.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
    (root / "design" / "board.html").write_text("<h1>Pay now</h1>",
                                                encoding="utf-8")
    (root / "design" / "untracked.png").write_bytes(b"\x89PNG")
    os.symlink(str(outside / "secret.txt"), root / "design" / "link.txt")
    os.symlink(str(outside), root / "design" / "elsewhere")
    os.symlink("home.png", root / "design" / "alias.png")
    os.link(str(outside / "secret.txt"), root / "design" / "hard.txt")
    (root / ".gitignore").write_text("secrets.env\n", encoding="utf-8")
    (root / "secrets.env").write_text("TOKEN=abc", encoding="utf-8")

    for args in ("init -q -b main", "config user.email p@e",
                 "config user.name p", "config commit.gpgsign false"):
        subprocess.run(["git", *args.split()], cwd=str(root), check=True,
                       capture_output=True)
    subprocess.run(["git", "add", "design/home.png", "design/board.html",
                    "design/link.txt", "design/alias.png", ".gitignore"],
                   cwd=str(root), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-qm", "design"], cwd=str(root),
                   check=True, capture_output=True)
    return root


class TestTheMeasuredTable:
    """SPEC-133's twelve shapes, as assertions."""

    @pytest.mark.parametrize("entry", [
        "design/home.png",
        "design/board.html",
        # Present but UNTRACKED — the ordinary first state of a reference file,
        # and what disqualified the git-tracked candidate.
        "design/untracked.png",
        # A symlink to a file that IS in the repo — what disqualified the
        # no-symlink-component candidate.
        "design/alias.png",
        "./design/home.png",
    ])
    def test_a_contained_file_resolves(self, repo, entry):
        assert rp.contained(entry, repo) is not None, entry

    @pytest.mark.parametrize("entry", [
        "/etc/passwd",
        "../outside/secret.txt",
        "https://example.com/a.png",
        "design/../../outside/secret.txt",
        # `resolve()` follows these two out of the repository; a textual check
        # for `/` or `..` cannot see either.
        "design/link.txt",
        "design/elsewhere/secret.txt",
        "design/missing.png",
    ])
    def test_an_escape_or_a_miss_is_refused(self, repo, entry):
        assert rp.contained(entry, repo) is None, entry

    def test_the_hardlink_RESIDUAL_is_accepted_as_stated(self, repo):
        """The one escape the chosen rule allows, pinned so it stays a STATED
        boundary rather than becoming a surprise.

        There is no symlink for `resolve()` to follow, so the path stays under
        the root. SPEC-133 accepts it because the rule that catches it refuses
        two kinds of ordinary file, and blocking legitimate work is the one
        direction this repository never licenses.
        """
        assert rp.contained("design/hard.txt", repo) is not None
        assert (repo / "design" / "hard.txt").stat().st_nlink >= 2

    def test_the_gitignored_RESIDUAL_is_accepted_as_stated(self, repo):
        """Follows from admitting untracked files, which is deliberate."""
        assert rp.contained("secrets.env", repo) is not None


class TestExistsIsNotIsFile:
    """`exists()` admits three things ISSUE-133's AC-1 excludes."""

    @pytest.mark.parametrize("entry,what", [
        ("design", "a directory"),
        (".", "the repository root itself"),
        (".git/config", "the repo's own git config"),
        (".git", "the git directory"),
    ])
    def test_a_non_file_inside_the_root_is_refused(self, repo, entry, what):
        assert rp.contained(entry, repo) is None, (
            f"{entry!r} ({what}) resolved — AC-1 says a reference must name a "
            f"FILE, and `References: .` would hand the whole repo to a "
            f"sub-agent"
        )

    def test_the_exclusion_is_not_merely_the_is_file_check(self, repo):
        """`.git/config` IS a file, so `is_file()` alone does not refuse it."""
        assert (repo / ".git" / "config").is_file()
        assert rp.contained(".git/config", repo) is None


class TestGlobs:
    def test_a_glob_resolves_every_contained_match(self, repo):
        matches, problem = rp.resolve_entry("design/*.png", repo)
        assert problem is None, problem
        assert "design/home.png" in matches
        assert "design/untracked.png" in matches
        assert "design/alias.png" in matches

    def test_a_glob_match_outside_the_root_is_dropped(self, repo):
        """A glob is not a way around the rule: every match goes through it."""
        matches, _ = rp.resolve_entry("design/*.txt", repo)
        assert "design/link.txt" not in matches, (
            "a symlink out matched by a glob was accepted"
        )

    def test_a_glob_matching_nothing_is_an_ERROR(self, repo):
        """Not a silent drop. A reference that names nothing is a reference the
        developer never sees, and reporting zero matches as success is the
        non-action this repository treats as a defect."""
        matches, problem = rp.resolve_entry("design/*.svg", repo)
        assert matches == []
        assert problem is not None
        assert "matched no file" in problem

    def test_a_recursive_glob_stays_contained(self, repo):
        matches, problem = rp.resolve_entry("**/*.txt", repo)
        assert problem is None or matches, (matches, problem)
        for match in matches:
            assert rp.contained(match, repo) is not None, match


class TestTheFieldValue:
    @pytest.mark.parametrize("value", ["none", "None", "NONE", "", "  ", "-",
                                       "n/a"])
    def test_an_unset_field_has_no_entries(self, value):
        assert rp.entries(value) == []

    def test_entries_are_comma_separated_and_trimmed(self):
        assert rp.entries(" a.png , b.html ") == ["a.png", "b.html"]

    def test_resolve_all_reports_every_bad_entry_not_just_the_first(self, repo):
        _, problems = rp.resolve_all(
            "design/home.png, ../outside/secret.txt, design/missing.png", repo)
        assert len(problems) == 2, problems

    def test_a_duplicate_match_is_listed_once(self, repo):
        matches, _ = rp.resolve_all("design/home.png, design/home.png", repo)
        assert matches == ["design/home.png"]


class TestTheDiagnosticsAreDiagnosticsOnly:
    """SPEC-133's second measurement: the textual checks change no containment
    verdict. They exist to make a refusal actionable, and saying so is what
    stops a later reader from treating them as the defence."""

    @pytest.mark.parametrize("entry,needle", [
        ("/etc/passwd", "absolute"),
        ("../outside/secret.txt", "`..`"),
        ("https://example.com/a.png", "URL"),
        ("design/missing.png", "does not resolve"),
    ])
    def test_the_message_names_the_reason(self, entry, needle):
        assert needle in rp.describe(entry), rp.describe(entry)

    def test_removing_them_would_not_change_a_single_verdict(self, repo):
        """Asserted, not asserted-about: every shape in the table gets the same
        answer from `contained()`, which consults none of them."""
        for entry in ("/etc/passwd", "../outside/secret.txt",
                      "https://example.com/a.png",
                      "design/../../outside/secret.txt"):
            assert rp.contained(entry, repo) is None, entry
        source = (REPO / "scripts" / "reference_paths.py").read_text(
            encoding="utf-8")
        body = source[source.index("def contained("):source.index(
            "def resolve_entry(")]
        for textual in ('startswith("/")', '".." in', '"://" in'):
            assert textual not in body, (
                f"`contained` consults {textual!r}. SPEC-133 measured that it "
                f"changes no verdict, so having it there makes it look like "
                f"the control."
            )


class TestTheCli:
    def _run(self, value: str, cwd: Path):
        return subprocess.run(
            [sys.executable, str(REPO / "scripts" / "reference_paths.py"),
             value],
            cwd=str(cwd), capture_output=True, text=True)

    def test_it_prints_the_matches_one_per_line(self, repo):
        result = self._run("design/home.png, design/board.html", repo)
        assert result.returncode == 0, result.stderr
        assert result.stdout.split() == ["design/home.png",
                                         "design/board.html"]

    def test_a_failure_prints_NOTHING_on_stdout(self, repo):
        """A partial list handed to an agent as "the design references" is worse
        than none, because the reader cannot see what is missing from it."""
        result = self._run("design/home.png, ../outside/secret.txt", repo)
        assert result.returncode == 2
        assert result.stdout == "", result.stdout
        assert "secret.txt" in result.stderr

    def test_an_unset_field_exits_0_and_says_so(self, repo):
        result = self._run("none", repo)
        assert result.returncode == 0, result.stderr
        assert result.stdout == ""
        assert "no references" in result.stderr


class TestTheGateIsReachableAndBlocking:
    """ISSUE-132 shipped a verifier with NO call site and every test stayed
    green, because registration, classification and unit tests are all
    satisfied by a verifier nothing invokes. These read the GENERATED
    `SKILL.md`, which is the artefact the agent reads."""

    def test_the_gate_is_registered_and_blocking(self):
        import verify_checkpoint as vc  # noqa: PLC0415

        assert ("implement", "references") in vc.VERIFIERS
        assert ("implement", "references") not in vc.ADVISORY_PHASES, (
            "the references gate must block: step 2b pastes these files in as "
            "the design to match, so an unresolvable entry has nothing to put "
            "there"
        )

    def test_the_gate_is_CALLED_in_the_generated_skill(self):
        skill = (REPO / "skills" / "implement" / "SKILL.md").read_text(
            encoding="utf-8")
        lines = skill.splitlines()
        invocation = re.compile(r"--phase\s+references(?![A-Za-z0-9_-])")
        calls = [i for i, line in enumerate(lines)
                 if invocation.search(line) and "checkpoint" in line]
        assert len(calls) == 1, (
            f"expected exactly one references checkpoint invocation in the "
            f"generated implement/SKILL.md, found {len(calls)}"
        )
        gather = [i for i, line in enumerate(lines)
                  if line.startswith("2b) Gather context")]
        assert len(gather) == 1, gather
        assert calls[0] < gather[0], (
            "the gate must run BEFORE step 2b reads the files it proves "
            "readable"
        )

    def test_step_2b_runs_the_resolver(self):
        skill = (REPO / "skills" / "implement" / "SKILL.md").read_text(
            encoding="utf-8")
        body = skill[skill.index("2b) Gather context"):]
        body = body[:body.index("\n3)")] if "\n3)" in body else body
        assert "reference_paths.py" in body, (
            "step 2b must RUN the resolver, not just mention References"
        )
        flat = re.sub(r"\s+", " ", body)
        assert "Images as images" in flat, flat[:400]
        assert "HTML/CSS as text" in flat, flat[:400]

    def test_review_passes_the_references_to_the_SUBAGENT(self):
        """The orchestrator holding the list and the subagent judging the diff
        are different actors — ISSUE-132's `/review` half was a silent no-op
        for exactly this reason."""
        review = (REPO / "skills" / "review" / "SKILL.md").read_text(
            encoding="utf-8")
        section = review[review.index("3.11)"):review.index("3.12)")]
        # The bullet that RUNS the resolver must itself say the paths go into
        # the prompt. Searching the whole 3.11 section for "subagent prompt" is
        # satisfied by the pre-existing "inject them into the subagent prompt"
        # line above ours — mutation deleted our half and the test stayed
        # green, which is the substring-satisfaction class this session has hit
        # four times.
        bullet = next(line for line in section.splitlines()
                      if "reference_paths.py" in line)
        flat_bullet = re.sub(r"\s+", " ", bullet)
        assert "into the subagent prompt" in flat_bullet, flat_bullet
        assert "repository root" in flat_bullet, flat_bullet
        assert "Reference conformance" in re.sub(r"\s+", " ", section), section

    def test_the_agent_states_what_the_subsection_does_NOT_claim(self):
        agent = (REPO / "agents" / "ui-reviewer.md").read_text(encoding="utf-8")
        flat = re.sub(r"\s+", " ", agent)
        assert "Reference conformance" in flat
        assert "no screenshot of the implementation was taken" in flat, (
            "the subsection must state its limit, or it over-claims a "
            "comparison that was never performed"
        )


class TestOneContainmentRule:
    """No module may grow its own copy. ISSUE-132 shipped three copies of a
    grammar behind a comment claiming they were "kept identical", and the
    string-blocklist test written to catch that was defeated by a one-word
    rename — so this asserts BEHAVIOUR through every caller."""

    def test_every_caller_loads_the_same_FILE(self, repo):
        """Identity would be the wrong assertion: each caller loads the module
        by path under its own name, so the objects differ by construction. What
        must be identical is the FILE — and then the verdicts, pinned below."""
        import validate_issues as vi  # noqa: PLC0415
        import verify_checkpoint as vc  # noqa: PLC0415

        oracle = Path(rp.__file__).resolve()
        for module in (vi, vc):
            loaded = Path(module._reference_paths_module().__file__).resolve()
            assert loaded == oracle, (
                f"{module.__name__} loaded {loaded}, not the oracle at {oracle}"
            )

    @pytest.mark.parametrize("entry,allowed", [
        ("design/home.png", True),
        ("design/untracked.png", True),
        ("design/link.txt", False),
        ("../outside/secret.txt", False),
        ("design", False),
    ])
    def test_the_validator_and_the_gate_give_the_same_verdict(
        self, repo, entry, allowed
    ):
        import validate_issues as vi  # noqa: PLC0415

        problems = vi._reference_problems(entry, repo)
        assert (problems == []) is allowed, (entry, problems)
        assert (rp.contained(entry, repo) is not None) is allowed, entry


class TestTheGateItself:
    """Driving `verify_implement_references` directly.

    ISSUE-132 shipped a gate whose REFUSAL nothing asserted — mutation replaced
    its whole FAIL branch with `if False` and every test stayed green, because
    the only thing behind it was an ad-hoc probe and probes are not in the
    suite. I verified this gate the same way before writing these, and mutation
    found the same hole: five mutants on the gate and the validator survived.
    """

    @pytest.fixture()
    def project(self, tmp_path, monkeypatch):
        import verify_checkpoint as vc  # noqa: PLC0415

        (tmp_path / "design").mkdir()
        (tmp_path / "design" / "home.png").write_bytes(b"\x89PNG")
        monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
        return tmp_path

    def _issue(self, root: Path, references: str | None) -> None:
        field = f"- References: {references}\n" if references is not None else ""
        (root / "issues.md").write_text(
            "# Issues\n\n## Issue Detail\n\n### ISSUE-901: A thing\n\n"
            "- Track: platform\n" + field + "- Status: doing\n"
            "- Depends-On: none\n\n#### Acceptance Criteria (DoD)\n"
            "- [ ] Given a, when b, then c.\n", encoding="utf-8")

    def test_a_resolving_reference_passes(self, project, capsys):
        import verify_checkpoint as vc  # noqa: PLC0415

        self._issue(project, "design/home.png")
        assert vc.verify_implement_references("ISSUE-901") is True
        out = capsys.readouterr().out
        assert "design/home.png" in out, out

    @pytest.mark.parametrize("value,why", [
        ("design/nope.png", "names no file"),
        ("../outside.png", "escapes the project"),
        ("/etc/passwd", "is absolute"),
        ("design", "is a directory"),
        ("design/*.svg", "matches nothing"),
    ])
    def test_a_bad_reference_REFUSES(self, project, capsys, value, why):
        import verify_checkpoint as vc  # noqa: PLC0415

        self._issue(project, value)
        assert vc.verify_implement_references("ISSUE-901") is False, why
        out = capsys.readouterr().out
        assert "FAIL" in out, out
        assert "PASS" not in out, f"a FAIL and a PASS in one verdict:\n{out}"

    def test_a_mixed_value_refuses_on_the_bad_entry(self, project, capsys):
        import verify_checkpoint as vc  # noqa: PLC0415

        self._issue(project, "design/home.png, design/nope.png")
        assert vc.verify_implement_references("ISSUE-901") is False
        assert "design/nope.png" in capsys.readouterr().out

    @pytest.mark.parametrize("value", ["none", None])
    def test_an_unset_field_passes(self, project, capsys, value):
        import verify_checkpoint as vc  # noqa: PLC0415

        self._issue(project, value)
        assert vc.verify_implement_references("ISSUE-901") is True

    def test_an_UNREADABLE_issue_FAILS_rather_than_auto_passing(
        self, project, capsys
    ):
        """Fail CLOSED when the subject cannot be computed. ISSUE-132's first
        version returned True here, printing `FAIL:` from `_find_issue_block`
        and `PASS:` from itself, then exiting 0."""
        import verify_checkpoint as vc  # noqa: PLC0415

        self._issue(project, "design/home.png")
        assert vc.verify_implement_references("ISSUE-902") is False
        assert "PASS" not in capsys.readouterr().out

    def test_the_verdict_comes_FROM_the_oracle(self, project, monkeypatch):
        """Patch the seam: if this module ever decides for itself, the sentinel
        never comes back. A second `_contained` beside the loader survived
        mutation until this existed."""
        import verify_checkpoint as vc  # noqa: PLC0415

        self._issue(project, "design/home.png")
        oracle = vc._reference_paths_module()
        monkeypatch.setattr(oracle, "resolve_all",
                            lambda value, root: ([], ["SENTINEL"]))
        assert vc.verify_implement_references("ISSUE-901") is False


class TestTheValidatorItself:
    """`validate_errors` end to end, not `_reference_problems` in isolation.

    Three mutants survived because every assertion went through the helper:
    deleting the field from the parser, and blanking `references` inside
    `validate_errors`, both left the suite green.
    """

    def _issues(self, root: Path, references: str) -> list[dict]:
        import validate_issues as vi  # noqa: PLC0415

        text = (
            "# Issues\n\n## Issue Detail\n\n### ISSUE-901: A thing\n\n"
            "- Track: platform\n- Priority: P1\n- Estimate: 1d\n"
            f"- References: {references}\n- Status: doing\n"
            "- Depends-On: none\n- Spec-Required: false\n- Spec: none\n"
            "- PRD-Ref: none (probe)\n\n#### Goal\nx\n\n"
            "#### Acceptance Criteria (DoD)\n- [ ] Given a, when b, then c.\n"
            "- [ ] Given d, when e, then f.\n\n---\n"
        )
        (root / "issues.md").write_text(text, encoding="utf-8")
        return vi.parse_issues(text)

    def test_the_parser_carries_the_field(self, repo):
        parsed = self._issues(repo, "design/home.png")
        assert parsed[0]["references"] == "design/home.png", parsed[0]

    def test_a_bad_reference_is_an_ERROR(self, repo):
        import validate_issues as vi  # noqa: PLC0415

        parsed = self._issues(repo, "design/nope.png")
        errors = vi.validate_errors(parsed, repo)
        assert any("References" in e for e in errors), errors

    def test_an_escaping_reference_is_an_ERROR(self, repo):
        import validate_issues as vi  # noqa: PLC0415

        parsed = self._issues(repo, "../outside/secret.txt")
        errors = vi.validate_errors(parsed, repo)
        assert any("References" in e for e in errors), errors

    def test_a_resolving_reference_is_NOT_an_error(self, repo):
        import validate_issues as vi  # noqa: PLC0415

        parsed = self._issues(repo, "design/home.png")
        assert vi.validate_errors(parsed, repo) == []

    def test_an_unset_field_is_NOT_an_error(self, repo):
        import validate_issues as vi  # noqa: PLC0415

        parsed = self._issues(repo, "none")
        assert vi.validate_errors(parsed, repo) == []

    def test_the_exit_code_reflects_it(self, repo):
        """The ERROR class has to reach the exit code, or four skills branch on
        nothing."""
        import validate_issues as vi  # noqa: PLC0415

        self._issues(repo, "design/nope.png")
        assert vi.main([str(repo / "issues.md")]) == 1


class TestTheResolverEdges:
    def test_a_NUL_byte_is_refused_not_raised(self, repo):
        """`lstat` raises `ValueError` rather than returning a verdict, and a
        function that cannot establish where a path points must refuse."""
        assert rp.contained("design/home.png\x00.js", repo) is None

    def test_a_symlink_is_reported_AS_WRITTEN_not_as_its_target(self, repo):
        """Emitting the resolved target rewrites the author's reference into
        whatever it points at — measured as a duplicate `design/home.png` in
        the glob branch, with `design/alias.png` gone from the list."""
        matches, problem = rp.resolve_entry("design/alias.png", repo)
        assert problem is None
        assert matches == ["design/alias.png"], matches

    def test_a_dot_prefix_is_normalised(self, repo):
        matches, _ = rp.resolve_entry("./design/home.png", repo)
        assert matches == ["design/home.png"], matches
