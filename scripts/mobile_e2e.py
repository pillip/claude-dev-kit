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
import stat
import time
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
#: `maestro` is IN the tuple, not bolted onto the regex. Round 5 added it as
#: `FLOW_DIRS + ("maestro",)` inside `_FLOW_DIR_RE` only, so `flow_roots` —
#: which keys on `FLOW_DIRS` — never saw it: a `maestro/`-only project was
#: DETECTED (gate runs, blocking) and then handed `maestro test e2e`, a
#: directory that does not exist. Measured as a blocking FAIL, which is
#: verbatim the regression `flow_roots`' own docstring claims to have closed.
#: One tuple, three readers.
FLOW_DIRS: tuple[str, ...] = ("e2e", ".maestro", "maestro")

#: Case-INSENSITIVE, and `maestro/` without the dot is accepted. macOS ships a
#: case-insensitive filesystem by default, so a project that writes `E2E/` runs
#: fine under `maestro test e2e` and was invisible here: measured, `flows_under`
#: returned `[]` and `tests-written` printed "no test files were created or
#: modified" — a false RED, which this repo's rule never licenses. `maestro/` is
#: the same directory name Maestro's own docs use without the dot.
#:
#: What is NOT accepted, and is stated rather than silently refused: a flow at
#: the PROJECT ROOT (`smoke.yaml`), and one under a directory this module
#: excludes by name (`packages/build/e2e/x.yaml` — `build` is excluded at any
#: depth). Accepting a root-level `*.yaml` would turn this reader's input from
#: two named directories into a whole-tree glob, which makes every leniency in
#: the content check reachable from any file in the repository. See
#: `docs/specs/SPEC-146.md` for the boundary.
_FLOW_DIR_RE = re.compile(
    r"(?:^|/)(?:" + "|".join(re.escape(d) for d in FLOW_DIRS) + r")/",
    re.IGNORECASE)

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
#: A trailing comment is legal on `l-document-start` too. Round 5 conceded
#: `c-b-block-header`'s comment for `_BLOCK_SCALAR_RE` and declined the
#: identical concession here IN THE SAME COMMIT, so `--- # the commands` left
#: no separator matched: `_header` returned the whole document, the command
#: window came out EMPTY, and the gate reported "Maestro flow(s) with no
#: assertion" for a flow whose assertions were right there. `yaml.safe_load_all`
#: confirms the two forms parse to the identical document stream.
_DOC_SEPARATOR_RE = re.compile(r"^---[ \t]*(?:#[^\n]*)?$", re.M)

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
    # Same property as `extendedWaitUntil`, by this module's own stated
    # criterion: a flow that scrolls until an element appears and fails if it
    # never does has made a claim. Round 2 added it to `ALL_COMMANDS` as
    # navigation in the same commit, so a flow whose only check was
    # `- scrollUntilVisible:` was told to add an assertion it already made.
    "scrollUntilVisible",
)

#: Commands that hand the assertion to another file. A flow of nothing but
#: `runFlow:` is Maestro's documented composition primitive and its assertions
#: live in the subflow — which may already be on the base branch, so this
#: checkpoint would never see it. Refusing those was measured as a false block.
DELEGATION_COMMANDS: tuple[str, ...] = ("runFlow", "runScript")


#: Lines that open a block scalar. Everything indented under one is literal
#: text the app types or displays, not a command — and it CAN contain dash-led
#: lines. Measured: a flow whose `- inputText: |` body contained
#: `    - assertVisible: the send button` was credited as asserting, on a
#: blocking gate, for text the app types. Round 2 traded the column-0 anchor for
#: a property of YAML it does not have.
#: YAML's `c-b-block-header` permits a COMMENT after the indicator, and the
#: first version required the indicator to be the last thing on the line — so
#: ` # note` appended to `- inputText: |` defeated the blanking entirely and
#: re-opened the exact input this regex exists to close. A keyless sequence
#: item (`- |`) is a block scalar too and was not recognised at all, so its
#: body was credited as commands.
#: `[^#\n]` in the key: the first version's `\S[^\n]*?:` matched any colon,
#: including one inside a trailing COMMENT, so `- repeat: # note: |` was read
#: as a block-scalar opener and blanked the nested commands under it —
#: `- assertVisible: "Done"` disappeared and the gate advised adding it. That
#: is the same erase-a-real-assertion defect the comment allowance was paired
#: with closing, re-opened by the allowance itself.
_BLOCK_SCALAR_RE = re.compile(
    r"^(?P<indent>[ \t]*)-?[ \t]*(?:[^#\n]*?:)?[ \t]*"
    r"[|>][-+0-9]*[ \t]*(?:#[^\n]*)?$")

#: A YAML comment line. It can never OPEN a block scalar, and testing it as if
#: it could erased real commands: a column-0 `# TODO: |` above a nested
#: `      - assertVisible: "Send message"` blanked that command, and the gate
#: then advised adding an assertion that was already there — a false RED on a
#: blocking gate. Comments are skipped before the opener test, not matched by
#: it.
_YAML_COMMENT_RE = re.compile(r"^[ \t]*#")


def _command_lines(text: str) -> str:
    """`text` with every block-scalar body blanked out.

    The body is whatever is indented deeper than the line that opened it, which
    is the one rule YAML gives for finding it without a parser. Blanked rather
    than deleted, so line numbers survive for the refusals that quote them.
    """
    out: list[str] = []
    body_indent: int | None = None
    for line in text.split("\n"):
        if body_indent is not None:
            bare = line.lstrip()
            if bare and (len(line) - len(bare)) <= body_indent:
                body_indent = None
            else:
                out.append("")
                continue
        if not _YAML_COMMENT_RE.match(line):
            opening = _BLOCK_SCALAR_RE.match(line)
            if opening:
                body_indent = len(opening.group("indent"))
        out.append(line)
    return "\n".join(out)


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
    so it is not a flow and never reaches here. A block-scalar body is excluded by
    `_command_lines`, which blanks it — NOT by the dash, because a block scalar
    CAN contain dash-led lines, and a flow typing
    `    - assertVisible: the send button` was credited as asserting on a
    blocking gate.
    """
    # The key may be QUOTED (`- "assertVisible": "Send"`) and the item may
    # carry an anchor (`- &check` then `  assertVisible: "Send"`), both valid
    # YAML. This module already concedes that `appId` can be quoted; declining
    # the same concession for commands made the two halves inconsistent in a
    # direction that UNDER-credits a real assertion.
    # The dash is REQUIRED. Round 5 made the whole dash group optional so that
    # an anchored item (`- &check` / newline / `  assertVisible: "x"`) would be
    # credited, and that admitted any line whose text is a bare command name:
    #
    #     - inputText:
    #         assertVisible          <- a plain multi-line scalar the app types
    #     - runFlow:
    #         labels:
    #           - assertVisible      <- a sequence VALUE; STILL CREDITED, see
    #                                   below
    #
    # The FIRST was closed by requiring the dash; the second is dash-led, so
    # requiring the dash excludes nothing and its answer is unchanged. An
    # earlier draft of this comment presented the dash rule as the fix for
    # both. The sequence-value case is the residual `docs/specs/SPEC-146.md`
    # records and ISSUE-151 carries; distinguishing a list item that IS a
    # command from one that is a command NAME used as data needs a real parse,
    # not a sixth regex. That is the Critical's own class — text the app types
    # credited as an assertion — reached through a plain scalar, which
    # `_command_lines` does not blank because a plain scalar is not a block
    # scalar. The anchored form is the stated loss: it is rare, and an
    # over-credit on a blocking gate is worse than an under-credit on a shape
    # almost nobody writes.
    return re.compile(
        r"^[ \t]*-[ \t]*[\"']?(?:"
        + "|".join(re.escape(c) for c in commands)
        # A colon OR end of line: `- assertNoDefectsInScreenshot` takes no
        # argument, and requiring the colon would have dropped it — an
        # under-credit is a false RED on a blocking gate.
        + r")[\"']?[ \t]*(?::|$)",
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
    "retry",
)

#: Maestro's sub-keys. `extendedWaitUntil`'s documented form REQUIRES
#: `visible:`/`notVisible:`, and `scrollUntilVisible` nests `element:`/`text:`
#: — so stripping only the command NAMES left the engine's own vocabulary
#: supplying `visible`, the commonest word in a UI acceptance criterion.
#: Measured, same two ACs ("…the retry banner is visible", "…the receipt is
#: visible"): a flow asserting `"Send message"` FAILED AC coverage, and a flow
#: whose only check was `- extendedWaitUntil:` + `    visible: "Loading"`
#: PASSED — covered by the engine's own key.
#: Maestro's SELECTOR keys are in here too. The first list held the two keys
#: its fixture happened to use, so every other key in the engine's own
#: vocabulary still supplied AC evidence: measured with identical ACs ("…then
#: the retry banner is **enabled**"), a flow whose only content was
#: `- assertVisible:` + `    id: "nothing-to-do-with-it"` + `    enabled: true`
#: PASSED AC coverage while a flow asserting `"Send message"` FAILED. `enabled`,
#: `checked`, `selected` and `focused` are as AC-shaped as `visible`.
#:
#: Stripping this aggressively is safe only because the strip is applied PER
#: FILE and only to flows (see `verify_checkpoint.py`). Applied to a
#: TypeScript source, removing `text`/`id`/`index`/`width` would delete
#: ordinary English from legitimate evidence.
_SUB_KEYS: tuple[str, ...] = (
    # assertion / wait sub-keys
    "visible", "notVisible", "element", "timeout", "speed", "direction",
    "centerElement", "label", "optional", "retryTapIfNoChange",
    # selector keys — `assertVisible`/`tapOn` accept all of these
    "text", "id", "index", "point", "enabled", "checked", "focused",
    "selected", "width", "height", "tolerance", "instance",
    # relative selectors
    "childOf", "containsChild", "containsDescendants",
    "below", "above", "leftOf", "rightOf",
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

#: A sub-key at the START of its line, so the flow's own VALUES survive:
#: `visible: "Send message"` loses `visible` and keeps `Send message`.
_SUB_KEY_RE = re.compile(
    r"^(?P<lead>[ \t]*-?[ \t]*)(?:"
    + "|".join(re.escape(k) for k in _SUB_KEYS) + r")[ \t]*:",
    re.M)


#: Case-folded, like `_FLOW_DIR_RE`. Folding one and not the other is how
#: `Build/pkg/e2e/chat.yaml` became a flow: measured, `is_flow_path` said True
#: and `is_excluded` said False for `Build/`, `Node_Modules/`, `Dist/`,
#: `Vendor/` and `.Expo/`. The IGNORECASE was added BECAUSE macOS is
#: case-insensitive — where `Build/` and `build/` are one directory — so an
#: Xcode build output satisfied the blocking UI e2e rule, which is the exact
#: case `EXCLUDED_PARTS` exists to close.
_EXCLUDED_FOLDED = frozenset(part.lower() for part in EXCLUDED_PARTS)


def is_excluded(path: str) -> bool:
    """Whether a repo-relative path sits under a non-project directory."""
    parts = str(path).replace("\\", "/").split("/")
    return any(part.lower() in _EXCLUDED_FOLDED for part in parts[:-1])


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


def _header(text: str) -> str:
    """The document before the first `---` that is not the document START.

    A leading `---` is YAML's explicit document-start marker and is legal in a
    Maestro flow: it produces the same two-document stream as omitting it. The
    first version windowed on the FIRST separator unconditionally, so such a
    flow had an EMPTY header, `is_flow` returned False, and the file was
    dropped by both halves — `flows_under` and `flows_among` alike. Measured
    end-to-end: `tests-written` printed "no test files were created or
    modified. Every new behavior must have at least one test." while the author
    was looking at the flow they had just written, and `e2e-mobile` skipped
    because `_detect_mobile_framework` returned `''`.

    This module already concedes that the `appId` KEY is decorated — quoted,
    spaced, BOM-prefixed. The DOCUMENT can be decorated too.
    """
    for separator in _DOC_SEPARATOR_RE.finditer(text):
        if not text[: separator.start()].strip():
            # The document-start marker, not a document boundary. Keep looking.
            continue
        return text[: separator.start()]
    # No separator other than a leading marker: the whole remainder is header.
    first = _DOC_SEPARATOR_RE.search(text)
    return text[first.end():] if first and not text[:first.start()].strip() \
        else text


def is_flow(text: str) -> bool:
    """Whether the document's HEADER declares `appId:`, as Maestro requires."""
    return bool(_APP_ID_RE.search(_header(text)))


#: `- &name` on its own line, whose command sits on the NEXT line. Valid YAML,
#: and `_command_re` requires the dash, so the command was invisible: measured,
#: `- &check` + `  assertVisible: "Send"` reported `none` and the gate said
#: "Maestro flow(s) with no assertion", advising the author to add an assertion
#: that is right there. Round 6 recorded that as an accepted loss; this repo's
#: rule admits no licensable form of blocking legitimate work, so it is folded
#: instead — a bounded two-line rewrite, not a relaxation of the dash rule that
#: credited bare scalar VALUES.
_ANCHOR_ITEM_RE = re.compile(r"^(?P<indent>[ \t]*)-[ \t]*&\S+[ \t]*$", re.M)


def _fold_anchor_items(text: str) -> str:
    """`- &name` followed by its command, rewritten as `- <command>`."""
    lines = text.split("\n")
    out: list[str] = []
    index = 0
    while index < len(lines):
        match = _ANCHOR_ITEM_RE.match(lines[index])
        if match and index + 1 < len(lines) and lines[index + 1].strip():
            indent = match.group("indent")
            out.append(f"{indent}- {lines[index + 1].strip()}")
            out.append("")          # keep the line count, for quoted refusals
            index += 2
            continue
        out.append(lines[index])
        index += 1
    return "\n".join(out)


def _commands_only(text: str) -> str:
    """The flow's command list: after the header's `---`, block scalars blanked.

    `is_flow` windows to the header (before the first `---`) and
    `assertion_state` scanned the WHOLE document, so `tags:` followed by
    `  - assertVisible` in the header counted as an assertion. The window rule
    was added to one and not the other in the same commit.

    The boundary is `_header`'s, not "the first `---`" — the two must agree, or
    a flow opening with an explicit document-start marker has its header read
    as its command list and vice versa.
    """
    head = _header(text)
    if text.startswith(head) and len(head) < len(text):
        rest = text[len(head):]
        separator = _DOC_SEPARATOR_RE.search(rest)
        return _command_lines(_fold_anchor_items(
            rest[separator.end():] if separator else rest))
    # `_header` fell through to the leading-marker case: the command list is
    # whatever follows the header it returned.
    at = text.find(head)
    if at >= 0:
        rest = text[at + len(head):]
        separator = _DOC_SEPARATOR_RE.search(rest)
        return _command_lines(_fold_anchor_items(
            rest[separator.end():] if separator else rest))
    return _command_lines(_fold_anchor_items(text))


def assertion_state(text: str) -> str:
    """``"asserts"`` | ``"delegates"`` | ``"none"`` for a flow's text.

    Three answers, not two, because the refusal has to branch on WHICH: telling
    an author who wrote `- runFlow: shared/assert_home.yaml` that their flow
    "asserts nothing" is false, and the remedy it offers is wrong.
    """
    commands = _commands_only(text)
    if _ASSERTION_RE.search(commands):
        return "asserts"
    if _DELEGATION_RE.search(commands):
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
    stripped = _ALL_COMMANDS_RE.sub(lambda m: m.group("lead"), text)
    return _SUB_KEY_RE.sub(lambda m: m.group("lead"), stripped)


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
        # A REGULAR file, checked before opening. `open()` on a writer-less
        # FIFO blocks forever and never raises, so `except OSError` did not
        # catch it: measured on both 3.12.7 and 3.13.6, one `os.mkfifo`'d
        # `e2e/pipe.yaml` made `flows_under` — and therefore
        # `_detect_mobile_framework` and the blocking gate — never return. A
        # directory cap bounds the COUNT of directories, not time, so no cap
        # could have saved this.
        if not stat.S_ISREG(os.lstat(path).st_mode):
            if not (path.is_symlink() and path.is_file()):
                return "unreadable", ""
        # `utf-8-sig`: a BOM is legal at a YAML stream start and PyYAML
        # parses it, but it shifted `appId:` off column 0 so `is_flow`
        # said False — and because `all_flows` was then empty too, the
        # author got no signal at all that their flow had been seen and
        # rejected.
        text = path.read_text(encoding="utf-8-sig", errors="replace")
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
    # `os.path.realpath`, not `Path.resolve()`. `resolve()` raises
    # `RuntimeError` for a symlink loop on 3.11/3.12 and returns the unresolved
    # path on 3.13, so EVERY answer built on it diverged by interpreter. Round
    # 5 "fixed" that by returning True on `RuntimeError` with the rationale
    # that "a loop is made of link entries that are THEMSELVES inside the
    # project" — a property the code cannot establish, and measured false: with
    # `e2e/chat.yaml -> /outside/x` and `/outside/x <-> /outside/y`, 3.12 raised
    # (admitted, reported `unreadable`) while 3.13 resolved to `/outside/x`
    # (excluded). `realpath` never raises and gives one best-effort answer on
    # every supported runtime, so the verdict stops depending on the
    # interpreter instead of depending on it differently.
    try:
        target = Path(os.path.realpath(project_root / relative))
        root = Path(os.path.realpath(project_root))
    except (OSError, ValueError):
        # A NUL byte in the path raises `ValueError` from `lstat`.
        return False
    if not target.is_relative_to(root):
        return False
    # The RESOLVED path must also not land in a directory the exclusion
    # vocabulary names. Containment alone is not enough: `node_modules/` is
    # INSIDE the project, so `e2e -> node_modules/pkg/e2e` (a directory
    # symlink, newly followed since `followlinks=True`) and
    # `e2e/vendor.yaml -> ../node_modules/pkg/e2e/smoke.yaml` both satisfied
    # the blocking UI gate with a dependency's own flow. `_within`'s own
    # docstring asserted this was blocked; it was not.
    # `parent` parts only. `is_excluded(rel + "/x")` tested `parts[:-1]` of
    # `[…dirs…, basename, "x"]`, so the resolved file's OWN NAME was checked as
    # if it were a directory: a file literally named `vendor` or `build`
    # holding a real flow was refused, while `is_flow_path("e2e/vendor.yaml")`
    # says True. The two predicates disagreed about whether a basename counts.
    relative_dirs = str(target.relative_to(root).parent)
    return not is_excluded(f"{relative_dirs}/x")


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
    readable, _unreadable, _blind, _truncated = _walk_flows(project_path)
    return readable


def unreadable_under(project_path: Path) -> tuple[list[Path], list[str]]:
    """`(flow-shaped files that could not be READ, directories not ENTERED)`.

    "Computed and empty" and "could not compute" were the same answer. Two
    measured consequences:

    * `flows_under` kept any state other than `not-a-flow`, so `unreadable`
      counted as a flow and `_detect_mobile_framework` returned `maestro` for
      an ordinary Detox project carrying one stale dangling symlink
      (`e2e/old.yaml -> deleted.yaml`) — the runner became
      `maestro test e2e` instead of `npx detox test`, on 3.12 and 3.13 alike.
      A `chmod 000` FIXTURE did the same.
    * `os.walk` ran with the default `onerror=None`, which swallows every
      directory error, so `chmod 000 e2e/flows` holding an asserting flow gave
      `flows_under == []`, `_detect_mobile_framework == ''` and `flow_roots ==
      []` — the gate SKIPped (a skipped blocking gate is a pass) and
      `tests-written` printed "no test files were created or modified".

    `read_flow` grew a five-state answer so that an unreadable FILE gets its
    own sentence. This is the same for the directory, and it is why
    `flows_under` now returns only what it could actually read.
    """
    _readable, unreadable, blind, _truncated = _walk_flows(project_path)
    # Truncation is NOT folded into `blind`. It was, and the gate then printed
    # "1 directory could not be entered … `<scan stopped after 5000
    # directories>/`" — a sentence about a directory, with a `/` appended to a
    # sentinel. It is its own state; `scan_was_truncated()` carries it.
    return unreadable, blind


def _revisits_an_ancestor(here: Path, seen: dict[str, str]) -> bool:
    """Whether `here` resolves to a directory it is already inside.

    That is a cycle. A symlink pointing at a SIBLING resolves to somewhere the
    walk may also reach by another name, which is an alias and must still be
    walked — the flows are only reachable under the aliased name.

    `seen` maps an already-visited directory path to its realpath, so this
    costs ONE `realpath` syscall per directory and O(depth) dict lookups. The
    first version called `realpath` once per ancestor per directory: with the
    walk capped at 20 000 directories that was ~240 000 syscalls, measured at
    29-50 s on an adversarial fan-out — for a gate that runs on every
    checkpoint of every project.
    """
    try:
        real = os.path.realpath(here)
    except (OSError, ValueError):
        return False
    seen[str(here)] = real
    return any(seen.get(str(parent)) == real for parent in here.parents)


#: Bounds on the walk, and the reason each is where it is.
#:
#: A DIRECTORY COUNT was the wrong instrument. At 5 000 an ordinary monorepo —
#: 26 areas x 220 packages = 5 748 directories, no symlinks, no `node_modules`
#: — truncated: `flows_under` returned `[]` for a tree holding a real asserting
#: flow, `_detect_mobile_framework` returned `''`, and the BLOCKING
#: `e2e-mobile` gate reported `skip`, which is a pass. Blocking or silently
#: passing legitimate work has no licensable form, so the ceiling moved to
#: where no real project reaches it and TIME became the real bound: measured,
#: that 5 748-directory tree scans in ~0.3 s, while the adversarial
#: two-symlinks-per-level fan-out the cap exists for is slow per directory
#: rather than numerous.
#:
#: Neither bound is silent: `scan_was_truncated()` reports the last walk's
#: state and BOTH gate paths consult it — the earlier version surfaced it only
#: through `unreadable_under`, which `run_gate_e2e_mobile` calls only when no
#: framework was detected, so a truncated scan that DID find a flow ran a
#: partial suite and reported `pass`.
_WALK_DIR_LIMIT = 200_000
_WALK_SECONDS_LIMIT = 10.0

#: Whether the last `_walk_flows` stopped early. Module state because four
#: callers need the same answer about the same walk and none of them should be
#: able to read the flows without being able to read this.
_SCAN_TRUNCATED: list[str] = []


def scan_was_truncated() -> str:
    """Why the last flow scan stopped early, or `""` if it completed."""
    return _SCAN_TRUNCATED[0] if _SCAN_TRUNCATED else ""


def bounded_walk(project_path: Path, onerror=None):
    """`os.walk` with this module's bounds, for any caller that needs them.

    `verify_gates._detox_tests` copied `followlinks=True`, the ancestor cycle
    guard and the folded exclusion vocabulary and copied NEITHER bound, so the
    bounded flow walk handed off to an unbounded sibling inside the same
    blocking gate. Measured on the two-symlink-per-level fan-out these bounds
    exist for: at 10 levels `flows_under` stopped at 10.0 s and `_detox_tests`
    took 24.6 s; at 12 levels, 265.9 s; at 14 it did not return in 170 s.

    Exported rather than re-implemented, because "copy three of the four
    guards" is exactly how that happened.
    """
    visited = 0
    started = time.monotonic()
    seen_real: dict[str, str] = {}
    for current, dirnames, filenames in os.walk(project_path, onerror=onerror,
                                                followlinks=True):
        here = Path(current)
        if _revisits_an_ancestor(here, seen_real):
            dirnames[:] = []
            continue
        visited += 1
        if visited > _WALK_DIR_LIMIT or (
                time.monotonic() - started > _WALK_SECONDS_LIMIT):
            dirnames[:] = []
            return
        dirnames[:] = [d for d in dirnames
                       if d.lower() not in _EXCLUDED_FOLDED]
        yield here, dirnames, filenames


def _walk_flows(
    project_path: Path,
) -> tuple[list[Path], list[Path], list[str], bool]:
    """One walk, four answers: read, unreadable, not entered, truncated."""
    readable: list[Path] = []
    unreadable: list[Path] = []
    blind: list[str] = []
    visited = 0
    truncated = ""
    started = time.monotonic()
    seen_real: dict[str, str] = {}
    _SCAN_TRUNCATED.clear()

    def _onerror(error: OSError) -> None:
        # No `<unnamed: …>` arm. Across five error classes — EACCES on a
        # `chmod 000` directory, ENOENT from one removed mid-walk, ENOTDIR, a
        # missing top, ENAMETOOLONG — on both 3.12.7 and 3.13.6, `os.walk`
        # hands `onerror` an error whose `filename` is always non-empty, so the
        # arm could not fire and had no test. `str(name)` is the fallback and
        # `None` would read as a directory called `None/`, which is why
        # `getattr`'s default is the empty string: an empty entry is dropped by
        # the caller rather than printed as a path.
        name = getattr(error, "filename", "") or ""
        if not name:
            return
        try:
            blind.append(str(Path(name).relative_to(project_path)))
        except (TypeError, ValueError):
            blind.append(str(name))

    # `followlinks=True`: `os.walk` does not follow directory symlinks and
    # `read_flow` does, so the two halves answered differently for a project
    # keeping its flows behind a symlinked `e2e/` — a normal monorepo pattern,
    # and one `maestro test e2e` follows. Measured: `flows_under` returned `[]`
    # while `flows_among(["e2e/x.yaml"])` returned the file. Sharing
    # `is_flow_path` never addressed this: the divergence was in the
    # ENUMERATION, not the predicate, so "cannot diverge by construction" was
    # false. Today's practical result is a false RED plus a silent SKIP.
    #
    # A cycle guard is what `followlinks=True` requires — a directory loop
    # would otherwise walk forever — and `_within` still excludes anything
    # resolving outside the project, so following a link cannot widen the
    # subject beyond the repository.
    #
    # The guard tests ANCESTORS, not a global seen-set. Deduplicating by
    # realpath treats an ALIAS as a cycle: with `e2e -> shared_flows`, the
    # target sorts first, so `e2e/` was pruned as "already seen" and its flows
    # stayed invisible — the very false RED this change exists to close.
    for current, dirnames, filenames in os.walk(project_path,
                                                onerror=_onerror,
                                                followlinks=True):
        here = Path(current)
        if _revisits_an_ancestor(here, seen_real):
            dirnames[:] = []
            continue
        visited += 1
        if visited > _WALK_DIR_LIMIT:
            truncated = (f"scan stopped after {_WALK_DIR_LIMIT} directories")
            dirnames[:] = []
            break
        if time.monotonic() - started > _WALK_SECONDS_LIMIT:
            truncated = (f"scan stopped after {_WALK_SECONDS_LIMIT:.0f}s "
                         f"({visited} directories)")
            dirnames[:] = []
            break
        relative_dir = here.relative_to(project_path)
        # Folded, like `is_excluded`. Unfolded, a `Build/` or `Node_Modules/`
        # tree was walked in full — the files were rejected by `is_flow_path`,
        # so the verdict was right, but the directory BUDGET was spent on a
        # dependency tree.
        dirnames[:] = [d for d in dirnames
                       if d.lower() not in _EXCLUDED_FOLDED]
        for name in filenames:
            relative = str(relative_dir / name)
            if not is_flow_path(relative):
                continue
            if not _within(project_path, relative):
                continue
            state, _ = read_flow(here / name)
            if state == "unreadable":
                unreadable.append(here / name)
            elif state != "not-a-flow":
                readable.append(here / name)
    # Deduplicated by PHYSICAL file, not by path. Two flow-directory symlinks
    # to one directory returned `['.maestro/chat.yaml', 'e2e/chat.yaml']` for a
    # single file, so `flow_roots` named both and `maestro test .maestro e2e`
    # ran it twice. The shortest path wins, then alphabetical, so the answer is
    # deterministic.
    if truncated:
        _SCAN_TRUNCATED.append(truncated)
    return (_one_path_per_file(readable), _one_path_per_file(unreadable),
            sorted(set(blind)), truncated)


def _one_path_per_file(paths: list[Path]) -> list[Path]:
    """One path per physical file, chosen deterministically."""
    best: dict[str, Path] = {}
    for path in sorted(set(paths), key=lambda p: (len(p.parts), str(p))):
        try:
            key = os.path.realpath(path)
        except (OSError, ValueError):
            key = str(path)
        best.setdefault(key, path)
    return sorted(best.values())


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
        folded = frozenset(d.lower() for d in FLOW_DIRS)
        for index, part in enumerate(parts):
            if part.lower() in folded:
                roots.add("/".join(parts[: index + 1]))
                break
    return sorted(roots)
