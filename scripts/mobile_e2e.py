#!/usr/bin/env python3
"""The one definition of "a mobile e2e flow" (ISSUE-146 / SPEC-146).

`scripts/verify_checkpoint.py` and `scripts/verify_gates.py` disagreed about what
a mobile e2e test is, and the disagreement was load-bearing. Measured
2026-12-27 on an Expo project, against a real worktree:

    branch adds `e2e/chat.yaml` with `- assertVisible: "Send"`
      -> implement/tests-written: FAIL: no test files were created or modified.
    branch adds `e2e/chat.test.ts` with only `expect(true).toBe(true)`
      -> implement/tests-written: PASS: 1 test file(s) with real assertions

The checkpoint selected test files through `_TEST_NAME_RE`, which names no yaml
pattern at all, while its own failure message recommended
`Mobile: e2e/*.yaml or e2e/*.test.ts`. So the cheapest way past a BLOCKING gate
was a hollow `.test.ts` — which `verify_gates._detect_mobile_framework` then read
as Detox, flipping the runner the e2e gate would use.

This module is the single oracle both now call. Neither re-types any part of it.

**A flow is identified by its CONTENT, not only its path.** The first version of
this module keyed on the extension and the directory alone, and a review found
five ways that misfires: `.maestro/config.yaml` (Maestro's own workspace config),
`e2e/fixtures/users.yaml`, `e2e/docker-compose.yaml`, a GitHub-Actions file that
happens to contain the token `assertVisible`, and `e2e/chat.test.ts`'s sibling
fixtures flipping a Detox project to Maestro. Maestro requires every flow to
declare `appId:`, so that is the discriminator — it is one line, it is in the
file the author wrote, and it needs no YAML parser.

**No YAML parser on purpose.** `pyyaml` is a dev-only dependency in this
project's `pyproject.toml`, and `scripts/validate_frontmatter.py` carries a
degraded path for its absence. A BLOCKING checkpoint must not reach a different
verdict depending on whether an optional package is installed, so every rule
here is a deterministic line match.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

#: Directories whose contents are never the project's own source, at any depth.
#: A dependency shipping its own `e2e/` is not this project's flow — measured,
#: a branch whose ONLY change was `node_modules/some-pkg/e2e/smoke.yaml`
#: satisfied the blocking UI e2e rule while `_detect_mobile_framework` saw
#: nothing, so the screen was verified by nobody and the boundary was stated
#: nowhere.
#:
#: This set is applied by BOTH halves of this module. The first version applied
#: an exclusion in `flows_under` (by globbing two top-level directories) and
#: none in `is_flow_path`, which is how the two halves came to disagree while
#: the module's docstring claimed to be one definition.
EXCLUDED_PARTS: frozenset[str] = frozenset({
    ".git", ".worktrees", "node_modules", ".venv", "venv", "__pycache__",
    "site-packages", "vendor", "dist", "build", ".next", ".expo",
})

#: Directories a Maestro flow lives in. `e2e/` is the convention the kit's own
#: failure messages have always named; `.maestro/` is Maestro's own default
#: (`maestro test .maestro/`). Matched at any depth below the project root,
#: because a project with more than a handful of flows groups them
#: (`e2e/flows/chat.yaml`).
FLOW_DIRS: tuple[str, ...] = ("e2e", ".maestro")

_FLOW_DIR_RE = re.compile(
    r"(?:^|/)(?:" + "|".join(re.escape(d) for d in FLOW_DIRS) + r")/")

#: Only these. A `.json` or `.js` under `e2e/` is a Detox test or a fixture, not
#: a flow, and calling it one would hand the gate the wrong runner.
FLOW_SUFFIXES: tuple[str, ...] = (".yaml", ".yml")

#: Maestro requires `appId:` in every flow's HEADER — the document before the
#: first `---`. A YAML document under `e2e/` without it is a fixture, a config,
#: a compose file or a CI workflow, not something `maestro test` can run.
#:
#: The spelling is YAML's, not one fixed form. `appId : com.x` and
#: `"appId": com.x` are valid YAML that Maestro's own parser accepts, and the
#: first version of this pattern rejected both — measured, `e2e-mobile` went
#: from RUN on `main` to SKIP for a real project written that way, and a
#: skipped gate is a pass. Up to three leading spaces, optional quotes, and
#: space before the colon are all allowed.
_APP_ID_RE = re.compile(
    r"""^[ ]{0,3}(?P<q>["']?)appId(?P=q)[ \t]*:[ \t]*\S""", re.M)

#: Everything before the first `---` line. Searching the whole file let an
#: `appId:` in a SECOND document pass as a header, which Maestro does not
#: accept.
_DOC_SEPARATOR_RE = re.compile(r"^---[ \t]*$", re.M)

#: Maestro commands that make an observable claim. A flow built only from
#: navigation commands (`launchApp`, `tapOn`, `inputText`, `scroll`) asserts
#: nothing, exactly like a test function with no `expect`, and SPEC-146 decided
#: it fails for the same reason.
#:
#: `extendedWaitUntil` is here because its `visible:`/`notVisible:` form IS an
#: assertion with a timeout — a flow that waits for an element and fails if it
#: never appears has made a claim.
ASSERTION_COMMANDS: tuple[str, ...] = (
    "assertVisible",
    "assertNotVisible",
    "assertTrue",
    "assertNoDefectsInScreenshot",
    "assertWithAI",
    "extendedWaitUntil",
)

#: Commands that hand the assertion to another file. A flow of nothing but
#: `runFlow:` is Maestro's documented composition primitive and its assertions
#: live in the subflow — which may already be on the base branch, so this
#: checkpoint would never see it. Refusing those was measured as a false block.
DELEGATION_COMMANDS: tuple[str, ...] = ("runFlow", "runScript")


def _command_re(commands: tuple[str, ...]) -> re.Pattern[str]:
    """A command ITEM anywhere in the flow — a `- ` at any indentation.

    The dash is what matters, not the column. Maestro nests commands under
    `repeat:`, `retry:` and `when:`, so a flow whose only assertion is inside
    one of those blocks was reported as "built only from navigation commands
    (launchApp, tapOn, inputText, scroll)" — advice to add an assertion that was
    already there, the same wrong-cause class the `unreadable` state exists to
    avoid.

    Anchoring at column 0 was over-correction for an `e2e/ci.yaml` shaped like a
    GitHub Actions workflow whose `      - assertVisible: x` passed. That case
    is already closed by `is_flow`: a CI workflow declares no `appId:` header,
    so it is not a flow and never reaches here. What the dash still excludes is
    a block-scalar continuation (`- inputText: |` followed by indented text that
    merely contains the word), because those lines carry no `- `.
    """
    return re.compile(
        r"^[ \t]*-[ \t]*(?:" + "|".join(re.escape(c) for c in commands)
        + r")\b",
        re.M,
    )


_ASSERTION_RE = _command_re(ASSERTION_COMMANDS)
_DELEGATION_RE = _command_re(DELEGATION_COMMANDS)

#: Every command name this module knows, for callers that must not let the
#: vocabulary itself become evidence. `assertVisible` contains the substring
#: `visible`, the commonest word in a UI acceptance criterion, so a keyword
#: matcher fed raw flow text grants coverage for the command name alone.
ALL_COMMANDS: tuple[str, ...] = ASSERTION_COMMANDS + DELEGATION_COMMANDS + (
    "launchApp", "tapOn", "inputText", "scroll", "swipe", "back",
    "clearState", "stopApp", "takeScreenshot", "repeat", "waitForAnimationToEnd",
    "copyTextFrom", "eraseText", "hideKeyboard", "openLink", "pressKey",
    "setLocation", "travel", "evalScript", "startRecording", "stopRecording",
    "doubleTapOn", "longPressOn", "inputRandomText", "inputRandomEmail",
    "inputRandomNumber", "inputRandomPersonName", "killApp", "addMedia",
    "retry", "scrollUntilVisible", "waitForAnimationToEnd",
)

#: Only the camelCase COMPOUNDS are stripped. `assertVisible` contains
#: `visible`, a word it does not mean, and that substring was granting AC
#: coverage. A single lowercase command (`scroll`, `swipe`, `back`, `repeat`,
#: `travel`) IS the English word it names, so a flow that scrolls is legitimate
#: evidence for an AC about scrolling — stripping those too was an over-fire of
#: this fix, measured: `strip_commands("then the user can scroll the list")`
#: returned `"then the user can   the list"`.
_STRIPPED_COMMANDS: tuple[str, ...] = tuple(
    c for c in ALL_COMMANDS if re.search(r"[a-z][A-Z]", c))

#: At command position only. Unanchored, this removed command names from the
#: flow's own STRING ARGUMENTS: measured,
#: `- tapOn: "Go back to the message list"` became `-  : "Go   to the message
#: list"`, and an AC about tapping the back control then had no coverage from
#: the flow that taps it. The flow's content is the only real evidence it
#: carries, which is exactly what this function's own test says it must not eat.
_ALL_COMMANDS_RE = re.compile(
    r"^(?P<lead>[ \t]*-[ \t]*)(?:"
    + "|".join(re.escape(c) for c in _STRIPPED_COMMANDS) + r")\b",
    re.M)


def is_excluded(path: str) -> bool:
    """Whether a repo-relative path sits under a non-project directory."""
    parts = str(path).replace("\\", "/").split("/")
    return any(part in EXCLUDED_PARTS for part in parts[:-1])


def is_flow_path(path: str) -> bool:
    """Whether a repo-relative path COULD name a Maestro flow.

    Path-only. `is_flow` decides whether the file's content actually is one;
    both checks are required, and a caller that applies only this one accepts
    fixtures and config files.
    """
    normalised = str(path).replace("\\", "/")
    return (normalised.endswith(FLOW_SUFFIXES)
            and bool(_FLOW_DIR_RE.search(normalised))
            and not is_excluded(normalised))


def is_flow(text: str) -> bool:
    """Whether the document's HEADER declares `appId:`, as Maestro requires."""
    separator = _DOC_SEPARATOR_RE.search(text)
    head = text[: separator.start()] if separator else text
    return bool(_APP_ID_RE.search(head))


def assertion_state(text: str) -> str:
    """``"asserts"`` | ``"delegates"`` | ``"none"`` for a flow's text.

    Three answers, not two, because the refusal has to branch on WHICH: telling
    an author who wrote `- runFlow: shared/assert_home.yaml` that their flow
    "asserts nothing" is false, and the remedy it offers is wrong.
    """
    if _ASSERTION_RE.search(text):
        return "asserts"
    if _DELEGATION_RE.search(text):
        return "delegates"
    return "none"


def has_assertion(text: str) -> bool:
    """Whether a flow carries its own assertion command.

    A command-NAME check, not semantic validation. SPEC-146 states this
    boundary: a flow asserting something always true passes, exactly as
    `expect(true).toBe(true)` does in TypeScript today (ISSUE-149). What this
    closes is the launch-only flow.
    """
    return assertion_state(text) == "asserts"


def strip_commands(text: str) -> str:
    """Flow text with every Maestro command name removed.

    For callers that keyword-match a flow's content against acceptance
    criteria. Measured: `assertVisible` contains `visible`, so an AC reading
    "then the retry banner is visible" was scored as covered by a flow that
    asserts something else entirely — the command name was the evidence, not the
    flow.

    Only camelCase compounds go — see `_STRIPPED_COMMANDS`. Stripping the single
    lowercase commands was an over-fire: those ARE the English words they name.
    """
    return _ALL_COMMANDS_RE.sub(lambda m: m.group("lead"), text)


def read_flow(path: Path) -> tuple[str, str]:
    """``(state, text)`` for a candidate flow file.

    `state` is ``"asserts"``, ``"delegates"``, ``"none"``, ``"not-a-flow"``
    (no `appId:`) or ``"unreadable"``. Five answers because each needs a
    different sentence: the first version returned a bare bool and a `chmod 000`
    flow that DID contain `- assertVisible: "Send"` was reported as
    "A flow built only from navigation commands … asserts nothing. Add one of:
    assertVisible, …" — advice to add the thing that was already there, with no
    mention that the file could not be read.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "unreadable", ""
    if not is_flow(text):
        return "not-a-flow", text
    return assertion_state(text), text


def _within(project_root: Path, relative: str) -> bool:
    """Whether `relative` resolves to a file INSIDE the project.

    `is_excluded` is lexical and `read_flow` follows symlinks, so
    `e2e/chat.yaml` pointing at a file outside the repository satisfied the
    blocking UI gate with content that is in no other checkout and that
    `maestro test e2e` would not find in CI. A symlink into `node_modules/`
    reaches the same place the exclusion exists to block.
    """
    try:
        target = (project_root / relative).resolve()
        return target.is_relative_to(project_root.resolve())
    except (OSError, ValueError, RuntimeError):
        # `RuntimeError` is not defensive padding: `Path.resolve()` raises it
        # for a symlink LOOP on Python 3.12 and returns the path on 3.13
        # (measured on both). Catching only `OSError`/`ValueError` let that
        # propagate out of a BLOCKING checkpoint, so `tests-written` crashed on
        # 3.12 for a tree 3.13 merely reports as unreadable — a verdict that
        # differs by interpreter, which this project forbids. `ValueError` is
        # reachable too: a path carrying a NUL byte raises it from `lstat`.
        return False


def flows_among(paths, project_root: Path) -> list[str]:
    """The repo-relative paths in `paths` that are Maestro flows.

    Content is checked, so a fixture or a config file under `e2e/` is not
    returned. A path that cannot be read is returned — it looks like a flow and
    the caller must say so rather than silently dropping it.
    """
    out: list[str] = []
    for raw in paths:
        candidate = str(raw)
        if not is_flow_path(candidate):
            continue
        if not _within(project_root, candidate):
            continue
        state, _ = read_flow(project_root / candidate)
        if state != "not-a-flow":
            out.append(candidate)
    return sorted(set(out))


def flows_under(project_path: Path) -> list[Path]:
    """Every Maestro flow in the project tree, sorted.

    Calls `is_flow_path` on every candidate, so the two halves cannot diverge
    by construction. Two earlier versions diverged in OPPOSITE directions:

    * the first globbed two top-level directories here and excluded nothing in
      the path predicate, so `node_modules/some-pkg/e2e/smoke.yaml` satisfied
      the blocking checkpoint while this returned nothing;
    * the second added the exclusion to both but still globbed only
      `project_path / "e2e"` and `project_path / ".maestro"`, so a monorepo's
      `apps/mobile/e2e/login.yaml` satisfied the checkpoint and this returned
      nothing — the same Critical, pointing the other way.

    Sharing the predicate is what closes it. The walk is pruned on
    `EXCLUDED_PARTS` so a dependency tree is never entered, which is an
    optimisation, not the rule: `is_flow_path` rejects those paths anyway.
    """
    out: list[Path] = []
    for current, dirnames, filenames in os.walk(project_path):
        here = Path(current)
        relative_dir = here.relative_to(project_path)
        dirnames[:] = [d for d in dirnames if d not in EXCLUDED_PARTS]
        for name in filenames:
            relative = str(relative_dir / name)
            if not is_flow_path(relative):
                continue
            if not _within(project_path, relative):
                continue
            state, _ = read_flow(here / name)
            if state != "not-a-flow":
                out.append(here / name)
    return sorted(set(out))


def flow_roots(project_path: Path) -> list[str]:
    """The flow directories `maestro test` should be pointed at.

    `run_gate_e2e_mobile` hard-coded `maestro test e2e/`. Widening detection to
    `.maestro/` without widening this turned a `.maestro/`-only project from
    SKIP into a blocking FAIL — the runner was told to test a directory that
    does not exist, in a layout the kit's own failure message recommends.
    """
    roots = set()
    for flow in flows_under(project_path):
        parts = flow.relative_to(project_path).parts
        # The flow DIRECTORY, not the first path segment. `split("/")[0]`
        # returned `src` for `src/e2e/a.yaml`, so `maestro test src` would have
        # been handed a directory full of application code. Unreachable while
        # the walk missed nested trees; live the moment it stopped.
        for index, part in enumerate(parts):
            if part in FLOW_DIRS:
                roots.add("/".join(parts[: index + 1]))
                break
    return sorted(roots)
