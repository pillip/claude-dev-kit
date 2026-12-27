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

#: Maestro requires `appId:` in every flow. A YAML document under `e2e/` without
#: it is a fixture, a config, a compose file or a CI workflow — not something
#: `maestro test` can run.
_APP_ID_RE = re.compile(r"^appId:\s*\S", re.M)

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
    "extendedWaitUntil",
)

#: Commands that hand the assertion to another file. A flow of nothing but
#: `runFlow:` is Maestro's documented composition primitive and its assertions
#: live in the subflow — which may already be on the base branch, so this
#: checkpoint would never see it. Refusing those was measured as a false block.
DELEGATION_COMMANDS: tuple[str, ...] = ("runFlow", "runScript")


def _command_re(commands: tuple[str, ...]) -> re.Pattern[str]:
    """A command at the TOP level of the flow's command list.

    The dash is anchored at column 0. A deeper-indented occurrence is either a
    block-scalar continuation (`- inputText: |` followed by indented text that
    merely contains the word) or a line in some other YAML document whose
    commands are nested under a key — measured, an `e2e/ci.yaml` shaped like a
    GitHub Actions workflow and containing `      - assertVisible: x` passed
    the first version of this rule with no flow in the project at all.
    """
    return re.compile(
        r"^-\s*(?:" + "|".join(re.escape(c) for c in commands) + r")\b",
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

_ALL_COMMANDS_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(c) for c in _STRIPPED_COMMANDS) + r")\b")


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
    """Whether the document declares `appId:`, as Maestro requires of a flow."""
    return bool(_APP_ID_RE.search(text))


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
    return _ALL_COMMANDS_RE.sub(" ", text)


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
            if not is_flow_path(str(relative_dir / name)):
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
    roots = {str(flow.relative_to(project_path)).split("/")[0]
             for flow in flows_under(project_path)}
    return sorted(roots)
