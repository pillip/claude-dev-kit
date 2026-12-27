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

This module is the single oracle both now call. Neither re-types the pattern.

Scope of the widening (SPEC-146 Migration step 2): `_detect_mobile_framework`
previously globbed `e2e/*.yaml` and `e2e/*.yml` at the TOP LEVEL only. Measured,
it returned `''` for `.maestro/chat.yaml` and for `e2e/flows/chat.yaml`. Routing
it through here widens it to both, which is a deliberate change to the gate's
detection and not a side effect of the checkpoint fix.
"""

from __future__ import annotations

import re
from pathlib import Path

#: Directories a Maestro flow lives in. `e2e/` is the convention the kit's own
#: failure messages have always named; `.maestro/` is Maestro's own default
#: (`maestro test .maestro/`). Matched at any depth, because a project with more
#: than a handful of flows groups them (`e2e/flows/chat.yaml`).
_FLOW_DIR_RE = re.compile(r"(?:^|/)(?:e2e|\.maestro)/")

#: Only these. A `.json` or `.js` under `e2e/` is a Detox test or a fixture, not
#: a flow, and calling it one would hand the gate the wrong runner.
FLOW_SUFFIXES: tuple[str, ...] = (".yaml", ".yml")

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

_ASSERTION_RE = re.compile(
    r"^\s*-?\s*(?:" + "|".join(re.escape(c) for c in ASSERTION_COMMANDS) + r")\b",
    re.MULTILINE,
)


def is_flow_path(path: str) -> bool:
    """Whether a repo-relative path names a Maestro flow.

    Takes a string rather than a `Path` because the checkpoint's input is
    `git diff --name-only` output and the gate's is a filesystem walk; a str is
    the shape both already have.
    """
    normalised = str(path).replace("\\", "/")
    return (normalised.endswith(FLOW_SUFFIXES)
            and bool(_FLOW_DIR_RE.search(normalised)))


def flows_among(paths) -> list[str]:
    """The Maestro flows in an arbitrary list of repo-relative paths."""
    return sorted({str(p) for p in paths if is_flow_path(str(p))})


def flows_under(project_path: Path) -> list[Path]:
    """Every Maestro flow in the project tree, sorted.

    `rglob` over the two flow directories rather than the whole tree: a
    `node_modules` dependency shipping its own `e2e/` is not this project's
    flow, and walking the whole tree to then discard it is the mistake
    ISSUE-147 fixed in the load gate.
    """
    out: list[Path] = []
    for directory in ("e2e", ".maestro"):
        root = project_path / directory
        if not root.is_dir():
            continue
        for suffix in FLOW_SUFFIXES:
            out.extend(path for path in root.rglob(f"*{suffix}")
                       if path.is_file())
    return sorted(set(out))


def has_assertion(text: str) -> bool:
    """Whether a flow's text contains at least one assertion command.

    A command-NAME check, not semantic validation. SPEC-146 states this
    boundary: a flow asserting something always true passes, exactly as
    `expect(true).toBe(true)` does in TypeScript today. What this closes is the
    launch-only flow.
    """
    return bool(_ASSERTION_RE.search(text))


def flow_has_assertion(path: Path) -> bool:
    """`has_assertion` over a file, False when it cannot be read.

    False rather than True on an unreadable file: the question is "has this flow
    been shown to assert something", and an answer that cannot be obtained is
    not a yes. Failing closed here blocks, which is the direction a blocking
    checkpoint should err in — the operator is told the file could not be read.
    """
    try:
        return has_assertion(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return False
