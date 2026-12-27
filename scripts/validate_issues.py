#!/usr/bin/env python3
"""Validate issues.md for structural quality.

Checks each issue for (References included since ISSUE-133):
- Estimate ∈ {0.5d, 1d, 1.5d}
- AC ≥ 2 items
- PRD-Ref not empty
- Depends-On not empty ("none" is valid)
- No duplicate ISSUE numbers
- AC uses Given/When/Then format
- Depends-On references exist (no dangling references)
- No circular dependencies (DAG validation)
- Dependency chain depth ≤ 3 (warning if exceeded)
- A section-style `PRD-Ref` (`<file>.md#<anchor>`) resolves to exactly one
  heading — an ERROR, because the cited section is quoted to a developer as
  authoritative and a ref that cannot be quoted has nothing to offer in its
  place.

Exit codes:

* **0** — no errors. Warnings may still have been printed; they are advisory and
  always have been.
* **1** — at least one ERROR. Introduced by ISSUE-132 for the section-ref check
  and extended by ISSUE-133 to `References:`; both share one reason —
  `/implement` hands the named thing to a developer as authoritative, so a
  name that cannot be resolved has nothing behind it. The narrowness is still
  deliberate: every other check here warns and does
  not enforce, and promoting those would fail this repository's own `issues.md`
  immediately — run `python3 scripts/validate_issues.py issues.md` for the
  current count; it is not written down here because a number with no generator
  in a document drifts and this repo keeps finding that defect in its own
  records.

  The old "always 0" contract DID have a reader, and the first version of this
  change said otherwise. `.github/workflows/ci.yml` runs this script with no
  `|| true`, so its exit code gates the job — the claim that `scripts/` holds no
  caller was true and the conclusion drawn from it was false, because the audit
  grepped one directory and was written up as if it had covered the repository.
  Nothing breaks today only because `issues.md` has no section-style ref to
  fail on, which is a fact about the data and not a property of the change.

  ISSUE-006's acceptance criterion asking for a non-zero exit on a
  `Spec-Required` violation is still unmet and belongs to its own carrier, not
  to this change. (ISSUE-007 is the SPEC skill; the criterion is ISSUE-006's,
  and attributing it to 007 was an error this change shipped in four places.)
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

VALID_ESTIMATES = {"0.5d", "1d", "1.5d"}
GWT_PATTERN = re.compile(r"given\s+.+,\s*when\s+.+,\s*then\s+", re.IGNORECASE)
SPEC_ENFORCED_STATUSES = {"doing", "waiting", "done"}


def parse_issues(text: str) -> list[dict]:
    """Parse issues.md into a list of issue dicts."""
    issues: list[dict] = []
    # Split on issue headers: ### ISSUE-NNN: ...
    parts = re.split(r"(?=^### ISSUE-\d+:)", text, flags=re.MULTILINE)

    for part in parts:
        header_match = re.match(r"^### (ISSUE-(\d+)):\s*(.+)", part)
        if not header_match:
            continue

        issue_id = header_match.group(1)
        issue_num = header_match.group(2)
        title = header_match.group(3).strip()

        # Extract metadata fields
        estimate = _extract_field(part, "Estimate")
        prd_ref = _extract_field(part, "PRD-Ref")
        references = _extract_field(part, "References")
        depends_on = _extract_field(part, "Depends-On")
        status = _extract_field(part, "Status").lower()
        spec_required = _extract_field(part, "Spec-Required").lower()
        spec_path = _extract_field(part, "Spec")
        ui = _extract_field(part, "UI").lower()

        # Extract AC items
        ac_section = _extract_section(part, "Acceptance Criteria")
        ac_items = re.findall(r"^- \[[ x]\] (.+)$", ac_section, re.MULTILINE)

        issues.append(
            {
                "id": issue_id,
                "num": issue_num,
                "title": title,
                "estimate": estimate,
                "prd_ref": prd_ref,
                "references": references,
                "depends_on": depends_on,
                "ac_items": ac_items,
                "status": status,
                "spec_required": spec_required,
                "spec_path": spec_path,
                "ui": ui,
            }
        )

    return issues


def _extract_field(text: str, field_name: str) -> str:
    """Extract a metadata field value from issue text."""
    match = re.search(rf"^- {field_name}:[ \t]*(.*)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _extract_section(text: str, section_name: str) -> str:
    """Extract content under a #### section header."""
    pattern = rf"#### {re.escape(section_name)}.*?\n(.*?)(?=\n####|\Z)"
    match = re.search(pattern, text, re.DOTALL)
    return match.group(1) if match else ""


def _spec_path_satisfied(spec_path: str, issues_md_dir: Path | None) -> bool:
    """A spec_path is satisfied if it is non-empty, not 'none', and the file exists.

    When issues_md_dir is None (in-memory test paths), only the non-empty/non-none
    check applies — we trust the test to set realistic values.
    """
    if not spec_path or spec_path.strip().lower() == "none":
        return False
    if issues_md_dir is None:
        return True
    spec_file = (issues_md_dir / spec_path).resolve()
    return spec_file.exists()



_PRD_SECTION = None


def _prd_section_module():
    """The `prd_section` module, loaded once by path.

    Three things this replaces, all found by the second review:

    * TWO byte-identical copies of this loader, in this file and in
      `verify_checkpoint.py`. Eliminating two regex copies produced two loader
      copies, which is the duplication this change was written to stop.
    * A guard that could NOT FIRE. `_section_ref_problem` checked
      `script.is_file()` and returned a graceful "prd_section.py is missing",
      but `validate_errors` reaches `_is_section_ref` first, which called
      `exec_module` with no guard — so the real behaviour with the file absent
      was an uncaught `FileNotFoundError` traceback and exit 1, which
      `checkpoint.sh` reads as FAIL. Dead code and guards that cannot fire are
      forbidden here, and the graceful path was the dead one.
    * Re-execution on every call. The module was not cached, so each call
      re-ran it: measured 119 us/call against 0.13 us for a direct call. Not
      hot-path at this repository's scale (~20 ms over 138 issues), which is
      why it is recorded as cleanliness rather than performance.

    Raises `FileNotFoundError` with the path, for callers to turn into a
    verdict. There is deliberately NO explicit `is_file()` check in front
    of `exec_module`: mutation showed it to be redundant — the loader
    already raises `FileNotFoundError` naming the path, the caller already
    catches it, and the only thing the check changed was the message's
    wording. A branch whose removal no test can see is the dead-guard class
    this repository forbids, and ISSUE-132's first fix had the GRACEFUL
    path dead for exactly the same reason, one layer up.
    """
    global _PRD_SECTION
    if _PRD_SECTION is None:
        script = Path(__file__).resolve().parent / "prd_section.py"
        spec = importlib.util.spec_from_file_location("_prd_section", script)
        if spec is None or spec.loader is None:  # pragma: no cover
            raise FileNotFoundError(f"cannot load {script}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _PRD_SECTION = module
    return _PRD_SECTION


def _is_section_ref(part: str) -> bool:
    """Delegate to `prd_section.py` — see `is_section_ref` there.

    Loaded by path rather than imported by name because these scripts are run
    standalone (`python3 scripts/<name>.py`) and `scripts/` is not a package;
    the path is the same one this module already uses to RUN the oracle, so a
    layout where the import works and the run does not cannot arise.
    """
    return _prd_section_module().is_section_ref(part)


_REFERENCE_PATHS = None


def _reference_paths_module():
    """The `reference_paths` module, loaded once by path.

    Same shape and same reason as `_prd_section_module` above: these scripts run
    standalone so `scripts/` is not a package, and a second copy of the
    containment rule would drift. ISSUE-132 shipped three copies of a grammar
    with a comment claiming they were "kept identical" and nothing enforcing it;
    `test_one_reference_rule` is this change's version of the test that closed
    that.
    """
    global _REFERENCE_PATHS
    if _REFERENCE_PATHS is None:
        script = Path(__file__).resolve().parent / "reference_paths.py"
        spec = importlib.util.spec_from_file_location("_reference_paths",
                                                      script)
        if spec is None or spec.loader is None:  # pragma: no cover
            raise FileNotFoundError(f"cannot load {script}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _REFERENCE_PATHS = module
    return _REFERENCE_PATHS


def _reference_problems(value: str, issues_md_dir: Path) -> list[str]:
    """Why this issue's `References:` entries cannot be used, if any."""
    _, problems = _reference_paths_module().resolve_all(value, issues_md_dir)
    return problems


def _section_refs(prd_ref: str) -> list[str]:
    """The section-style refs in a `PRD-Ref` value, if any.

    The grammar must exclude what every existing `PRD-Ref` here actually holds
    — `FR-012`, `Story-3`, and `none (kit self-development; … PR #92)`
    rationales. Measured on this repository: 0 section-style (count them with `grep -c "^- PRD-Ref:" issues.md`), so
    this check reports on nothing that exists today. Re-measured when the
    grammar widened to the oracle's: still 0 newly caught.
    """
    try:
        return [part.strip() for part in prd_ref.split(",")
                if _is_section_ref(part)]
    except FileNotFoundError:
        # The oracle is absent. Reporting no section refs would silently turn
        # this check off; the caller surfaces it as an ERROR instead.
        raise


def _section_ref_problem(ref: str, issues_md_dir: Path) -> str | None:
    """None if `ref` resolves to exactly one heading, else why it does not.

    Delegates to `prd_section.py` rather than re-implementing the resolution,
    because two implementations of "which heading does this name" drift and this
    repository has a lesson about exactly that: a hand-rolled parser claiming to
    mirror an oracle must match its edge cases. Here the oracle IS the thing
    `/implement` will run, so the check and the quote cannot disagree.
    """
    script = Path(__file__).resolve().parent / "prd_section.py"
    result = subprocess.run(
        [sys.executable, str(script), ref],
        cwd=str(issues_md_dir), capture_output=True, text=True,
    )
    if result.returncode == 0:
        return None
    detail = (result.stderr or result.stdout).strip().splitlines()
    first = detail[0] if detail else f"exit {result.returncode}"
    return first.replace("prd_section.py: ", "PRD-Ref ", 1)


def validate_errors(issues: list[dict], issues_md_dir: Path) -> list[str]:
    """Return ERROR messages — violations that make the exit code non-zero.

    One check lives here, and the narrowness is the design. Every other check in
    this file warns and does not enforce; promoting those would fail this
    repository's own `issues.md` immediately — the script prints the count on
    every run, so it is not duplicated here — which is
    the blocking direction this repo's rule never licenses. A section-style
    `PRD-Ref` is different in kind: `/implement` quotes the section it names to
    a developer as AUTHORITATIVE, so a ref that cannot be quoted has nothing to
    offer in its place.
    """
    errors: list[str] = []
    for issue in issues:
        iid = issue.get("id", "?")
        prd_ref = issue.get("prd_ref", "")
        for ref in _section_refs(prd_ref):
            problem = _section_ref_problem(ref, issues_md_dir)
            if problem is not None:
                errors.append(f"{iid}: {problem}")

        # References — ERROR, for the same reason the section-ref check is one:
        # `/implement` hands these files to the developer and `/review` hands
        # them to `ui-reviewer`, so an entry that names nothing is a reference
        # nobody reads while the issue claims the design was consulted. An entry
        # that resolves OUTSIDE the project is the containment case SPEC-133
        # exists for.
        references = issue.get("references", "")
        if references:
            for problem in _reference_problems(references, issues_md_dir):
                errors.append(f"{iid}: References {problem}")
    return errors


def validate(issues: list[dict], issues_md_dir: Path | None = None) -> list[str]:
    """Return a list of WARNING messages.

    Unchanged on purpose. ISSUE-132 added an error class, and putting it in this
    return value would have meant editing 17 existing call sites in
    `tests/test_validate_issues.py` and `tests/test_integration.py` — a diff
    large enough to hide what actually changed. Errors come from
    `validate_errors()` instead, and `main()` reports both.

    issues_md_dir: directory containing issues.md. Used to resolve Spec: paths
    when checking existence. Pass None to skip file-existence checks
    (unit tests).
    """
    warnings: list[str] = []
    seen_nums: dict[str, str] = {}

    for issue in issues:
        iid = issue["id"]

        # Duplicate check
        if issue["num"] in seen_nums:
            warnings.append(
                f"{iid}: duplicate number (also used by {seen_nums[issue['num']]})"
            )
        seen_nums[issue["num"]] = iid

        # Estimate
        if issue["estimate"] not in VALID_ESTIMATES:
            warnings.append(
                f"{iid}: invalid estimate '{issue['estimate']}' "
                f"(must be one of {sorted(VALID_ESTIMATES)})"
            )

        # AC count
        if len(issue["ac_items"]) < 2:
            warnings.append(
                f"{iid}: only {len(issue['ac_items'])} AC item(s) (minimum 2)"
            )

        # AC format (Given/When/Then)
        for i, ac in enumerate(issue["ac_items"], 1):
            if not GWT_PATTERN.search(ac):
                warnings.append(f"{iid}: AC #{i} not in Given/When/Then format")

        # PRD-Ref
        if not issue["prd_ref"]:
            warnings.append(f"{iid}: PRD-Ref is empty")

        # Depends-On
        if not issue["depends_on"]:
            warnings.append(f"{iid}: Depends-On is empty")

        # Spec-Required enforcement
        spec_required = issue.get("spec_required", "")
        status = issue.get("status", "")
        spec_path = issue.get("spec_path", "")
        if spec_required == "true" and status in SPEC_ENFORCED_STATUSES:
            if not _spec_path_satisfied(spec_path, issues_md_dir):
                warnings.append(
                    f"{iid}: Spec-Required=true and Status={status}, "
                    f"but Spec: '{spec_path or '<empty>'}' is missing or unreadable"
                )

    # Cross-issue validations
    all_ids = {issue["id"] for issue in issues}
    dep_graph = _build_dependency_graph(issues)

    # Check for dangling references
    for issue in issues:
        deps = _parse_depends_on(issue["depends_on"])
        for dep in deps:
            if dep not in all_ids:
                warnings.append(f"{issue['id']}: Depends-On references {dep} which does not exist")

    # Check for cycles
    cycles = _detect_cycles(dep_graph)
    for cycle in cycles:
        warnings.append(f"circular dependency detected: {' → '.join(cycle)}")

    # Check for deep dependency chains
    for issue in issues:
        depth = _max_chain_depth(issue["id"], dep_graph, all_ids)
        if depth > 3:
            warnings.append(
                f"{issue['id']}: dependency chain depth is {depth} (warning: > 3)"
            )

    return warnings


def ui_without_references(issues: list[dict]) -> list[tuple[str, str]]:
    """`(id, title)` for every `UI: true` issue whose `References:` is unset.

    ISSUE-133 gave `References:` five consumers; ISSUE-145 gave it a producer
    that is an LLM instruction, and no test reaches whether an agent actually
    filled the field. This is the observation that closes that gap: it is
    deterministic, it runs in `/kickoff` Phase 4 and `/issue` step 8.5, and it is
    shown as INFORMATION.

    Deliberately not a gate. `none` is a correct answer whenever the PRD names
    no design file for a screen — which is most of them on a PRD without a
    design appendix — so failing on it would block legitimate work, and a
    control may never do that. What it must not do instead is stay silent: an
    empty listing is printed as such, so "no UI issue is missing references" is
    an affirmative statement rather than an absence of output.

    "Unset" is `reference_paths.entries()`'s own answer, not a second opinion:
    that module already concedes `none (no design files yet)` is unset, and a
    narrower predicate here would report an issue as missing references that
    its consumers read as deliberately empty.
    """
    module = _reference_paths_module()
    out: list[tuple[str, str]] = []
    for issue in issues:
        if issue.get("ui", "") != "true":
            continue
        if not module.entries(issue.get("references", "")):
            out.append((issue["id"], issue["title"]))
    return out


def ui_with_unresolvable_references(issues: list[dict],
                                    issues_md_dir: Path) -> list[str]:
    """`UI: true` issues whose `References:` is set but does not RESOLVE.

    The listing said "All N UI: true issue(s) carry a References: entry" for an
    issue whose entry the validator ERRORS on — so an agent told to "report what
    it prints" reported satisfaction about the one issue that was broken.
    Carrying an entry and carrying a usable one are different answers.
    """
    return [issue["id"] for issue in issues
            if issue.get("ui", "") == "true"
            and _reference_problems(issue.get("references", ""), issues_md_dir)]


def _parse_depends_on(depends_on: str) -> list[str]:
    """Parse Depends-On field into a list of issue IDs.

    Tolerates inline notes like `ISSUE-002 (eval reports feed pattern extraction)` —
    extracts the bare `ISSUE-NNN` token from each comma-separated entry.
    """
    if not depends_on or depends_on.strip().lower() == "none":
        return []
    ids: list[str] = []
    for piece in depends_on.split(","):
        match = re.search(r"\bISSUE-\d+\b", piece)
        if match:
            ids.append(match.group(0))
    return ids


def _build_dependency_graph(issues: list[dict]) -> dict[str, list[str]]:
    """Build adjacency list: issue -> list of issues it depends on."""
    graph: dict[str, list[str]] = {}
    for issue in issues:
        graph[issue["id"]] = _parse_depends_on(issue["depends_on"])
    return graph


def _detect_cycles(graph: dict[str, list[str]]) -> list[list[str]]:
    """Detect cycles in the dependency graph using DFS."""
    cycles: list[list[str]] = []
    visited: set[str] = set()
    rec_stack: set[str] = set()

    def _dfs(node: str, path: list[str]) -> None:
        visited.add(node)
        rec_stack.add(node)
        path.append(node)

        for neighbor in graph.get(node, []):
            if neighbor not in visited:
                _dfs(neighbor, path)
            elif neighbor in rec_stack:
                # Found cycle: extract the cycle from path
                cycle_start = path.index(neighbor)
                cycle = path[cycle_start:] + [neighbor]
                cycles.append(cycle)

        path.pop()
        rec_stack.discard(node)

    for node in graph:
        if node not in visited:
            _dfs(node, [])

    return cycles


def _max_chain_depth(
    issue_id: str, graph: dict[str, list[str]], all_ids: set[str]
) -> int:
    """Calculate the maximum dependency chain depth for an issue."""
    visited: set[str] = set()

    def _depth(node: str) -> int:
        if node in visited or node not in all_ids:
            return 0
        visited.add(node)
        deps = graph.get(node, [])
        if not deps:
            return 0
        return 1 + max(_depth(d) for d in deps)

    return _depth(issue_id)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Exit codes — this is a machine-consumed contract and four skills now branch
    on it, so each code means exactly one thing:

    * **0** — no ERROR. Warnings may still have been printed.
    * **1** — at least one ERROR. Two classes today: a section-style
      `PRD-Ref` that cannot be resolved to one PRD section (or
      `prd_section.py` missing, so it cannot be checked at all), and a
      `References:` entry that does not resolve to a file inside the
      project.
    `--ui-without-references` switches to a LISTING: it prints the `UI: true`
    issues whose `References:` is unset and returns **0** whether or not it
    listed any. It is information for `/kickoff` Phase 4 and `/issue` step 8.5,
    not a gate — see :func:`ui_without_references`.

    * **2** — this script could not run: no argument, or the file named does
      not exist. Separated from 1 because the four skills were told that
      "exit 1 means an ERROR in issues.md", and a usage mistake reported under
      that code hands the agent a specific, wrong diagnosis.

    The docstring this replaces said "Returns 0 always (non-blocking)" — the
    contract from before ISSUE-132 — sitting directly above `return 1 if errors
    else 0`. The module docstring had been rewritten and this one had not, so
    the nearest statement of the contract to the code was the false one.
    """
    args = argv if argv is not None else sys.argv[1:]
    listing_only = "--ui-without-references" in args
    args = [a for a in args if a != "--ui-without-references"]
    if not args:
        print("Usage: validate_issues.py [--ui-without-references] <issues.md>",
              file=sys.stderr)
        return 2

    path = Path(args[0])
    if not path.exists():
        print(f"Error: {path} not found", file=sys.stderr)
        return 2

    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        # Exit 2, not 1. A raw traceback here exited 1 — the code four skills
        # read as "at least one ERROR in issues.md", which an agent acts on by
        # editing the issue text. The file could not be read at all, which is
        # the class exit 2 exists for.
        print(f"Error: cannot read {path} ({exc})", file=sys.stderr)
        return 2
    issues = parse_issues(text)

    if not issues:
        # The listing has its own sentence here. Falling through to
        # "Warning: no issues found" left its three-answer contract with an
        # unhandled fourth answer, and a caller told to "report what it prints"
        # reported a warning about something else.
        if listing_only:
            print(f"No `### ISSUE-NNN:` blocks parsed from {path} — this "
                  f"listing has nothing to check. (An empty registry, or a "
                  f"heading level other than `###`.)")
            return 0
        print("Warning: no issues found in file")
        return 0

    if listing_only:
        missing = ui_without_references(issues)
        ui_total = sum(1 for issue in issues if issue.get("ui", "") == "true")
        broken = (ui_with_unresolvable_references(issues,
                                                  path.resolve().parent)
                  if ui_total else [])
        if missing:
            print(f"{len(missing)} of {ui_total} UI issue(s) have no "
                  f"References:")
            for iid, title in missing:
                print(f"  - {iid}: {title}")
            if broken:
                # The MIXED case. `broken` used to be computed only in the
                # `elif`, so with one issue unset and another carrying a path
                # that does not resolve, the listing named the unset one and
                # said nothing about the broken one — while a plain
                # `validate_issues.py` run reports that same entry as an
                # ERROR. An agent told to "report what it prints" then reported
                # satisfaction about the issue that will fail the gate.
                print(f"Additionally, {len(broken)} UI issue(s) carry a "
                      f"References: entry that does NOT resolve: "
                      f"{', '.join(broken)} — `validate_issues.py` reports "
                      f"that as an ERROR.")
        elif ui_total:
            if broken:
                print(f"All {ui_total} UI: true issue(s) carry a References: "
                      f"entry, but {len(broken)} do(es) not resolve: "
                      f"{', '.join(broken)} — `validate_issues.py` reports "
                      f"that as an ERROR, so this listing is not the whole "
                      f"story for them.")
            else:
                print(f"All {ui_total} UI: true issue(s) carry a References: "
                      f"entry.")
        else:
            # "Every UI issue carries references" over an EMPTY set reads as
            # confirmation. Measured on this repository's own registry: 147
            # issues, 0 of them `UI: true`, and the sentence above printed
            # anyway. A computed subject that is empty is a different answer
            # from a computed subject that is satisfied, and conflating them is
            # how a check reports a pass it never performed.
            print(f"No UI: true issues in these {len(issues)} — nothing for "
                  f"this listing to check. (`References:` applies only to "
                  f"`UI: true` issues.)")
        # 0 in all three cases. See ui_without_references: `none` is a correct
        # answer, so this listing informs and never blocks.
        return 0

    issues_md_dir = path.resolve().parent
    warnings = validate(issues, issues_md_dir=issues_md_dir)
    try:
        errors = validate_errors(issues, issues_md_dir)
    except FileNotFoundError as exc:
        # The oracle that decides whether a section-style ref resolves is
        # absent, so this script cannot establish the one thing it errors on.
        # An ERROR, not a pass: reporting "no errors" here would turn the check
        # off silently. Before this, the same state produced an uncaught
        # traceback and exit 1 — the right code with no actionable message,
        # from a path whose graceful handler could not be reached.
        print(f"Found 1 error(s):\n  - section-style PRD-Refs cannot be "
              f"checked: {exc}")
        return 1

    if errors:
        print(f"Found {len(errors)} error(s):")
        for e in errors:
            print(f"  - {e}")
    if warnings:
        print(f"Found {len(warnings)} violation(s):")
        for w in warnings:
            print(f"  - {w}")
    if not errors and not warnings:
        print(f"All {len(issues)} issue(s) passed validation.")

    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
