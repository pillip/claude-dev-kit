"""ISSUE-146 / SPEC-146 — Maestro flows count, and the two callers share one rule.

`implement/tests-written` is BLOCKING. Measured 2026-12-27 against a real git
worktree on an Expo-shaped project:

    e2e/chat.yaml with `- assertVisible: "Send message"`
      -> FAIL: no test files were created or modified.
    e2e/chat.test.ts with only `expect(true).toBe(true)`
      -> PASS: 1 test file(s) with real assertions

The checkpoint's own failure message recommended `Mobile: e2e/*.yaml`, which its
selector (`_TEST_NAME_RE`, no yaml pattern) rejected. A blocking control that
refuses the right artefact and accepts a hollow one teaches the agent to write
the hollow one.

Every fixture here drives the REAL CLI against a REAL git worktree. The
checkpoint resolves the branch's files through `git worktree list`
(`_find_worktree_path`), so a plain branch in the repo root reports
"no worktree found" — and any assertion about failure would then pass for the
wrong reason.

**Fixture keywords survive `strip_commands`.** An earlier version's acceptance
criteria matched only through `visible` inside `assertVisible`, so once command
names stopped being their own evidence every fixture failed AC coverage. That
WAS the defect, found by review: the Maestro vocabulary granted the coverage,
not the flow. Fixtures now share the word `message`, which no command contains.
"""

from __future__ import annotations

import importlib
import os
import stat
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

KIT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = KIT_ROOT / "scripts"
ENV = {k: v for k, v in os.environ.items() if k != "NODE_OPTIONS"}

sys.path.insert(0, str(SCRIPTS))


def _load(name: str):
    """The module `scripts/` provides, imported ONCE per session.

    An earlier version built a fresh module with `spec_from_file_location` and
    wrote it into `sys.modules[name]` on every call. That clobbered the
    `verify_gates` object other test files had already imported, so
    `patch.object(vg, "run_applicable_gates")` in
    `tests/test_verify_checkpoint.py` patched one module while
    `verify_checkpoint` imported another — measured,
    `test_blocking_returns_false_on_gate_failure` failed with `GATE SKIP: load`
    in its captured output whenever this file was collected first. This is a
    CONSUMER of the import cache, not a writer to it.
    """
    if name in sys.modules:
        return sys.modules[name]
    return importlib.import_module(name)


mobile_e2e = _load("mobile_e2e")

#: Every fixture carries the word `message`, which no Maestro command contains.
FLOW = ('appId: com.example.app\n---\n- launchApp\n'
        '- assertVisible: "Send message"\n')
FLOW_LAUNCH_ONLY = ('appId: com.example.app\n---\n- launchApp\n'
                    '- tapOn: "Send message"\n')
FLOW_DELEGATING = ("appId: com.example.app\n---\n"
                   "- runFlow: shared/assert_message_home.yaml\n")
#: A flow whose only assertion sits inside a block scalar — literal data, not a
#: command. The dash at column 0 is what separates them.
FLOW_BLOCK_SCALAR = ('appId: com.example.app\n---\n- launchApp\n'
                     '- inputText: |\n    assertVisible: "Send message"\n')

#: YAML under a flow directory that is NOT a flow. None declares `appId:`.
MAESTRO_CONFIG = "flows:\n  - e2e/*.yaml\n"
DOCKER_COMPOSE = "services:\n  db:\n    image: postgres\n"
CI_WORKFLOW = ("on: [push]\njobs:\n  test:\n    steps:\n"
               "      - assertVisible: x\n")
FIXTURE_DATA = "users:\n  - name: a message\n"

SPEC_TS = ("import { test, expect } from '@playwright/test';\n"
           "test('chat', async ({ page }) => {\n"
           "  await page.goto('/chat');\n"
           "  await expect(page.getByText('Send message')).toBeVisible();\n"
           "  await expect(page.getByTestId('message-list')).toBeVisible();\n"
           "});\n")
DETOX_TS = ("describe('chat', () => {\n"
            "  it('shows the Send message control', async () => {\n"
            "    await expect(element(by.text('Send message'))).toBeVisible();\n"
            "  });\n"
            "  it('renders the message list', async () => {\n"
            "    await expect(element(by.id('message-list'))).toBeVisible();\n"
            "  });\n});\n")
PY_TEST = ("def test_message_control_appears():\n"
           "    message = 'Send message'\n"
           "    assert message\n\n"
           "def test_message_list_renders():\n"
           "    assert ['message'] == ['message']\n")

DEFAULT_ACS = [
    "Given the chat screen, when it opens, then the Send message control appears",
    "Given the chat screen, when it settles, then the message list renders",
]

GATE_OFF = """# Test Plan

## Verify Gates Configuration

### Gate Overrides

| Gate | Enabled | Blocking |
|------|---------|----------|
| e2e-mobile | no | no |
"""


def _mock_ok() -> MagicMock:
    proc = MagicMock()
    proc.returncode = 0
    proc.stdout = "ok"
    proc.stderr = ""
    return proc


def _project(tmp_path: Path, files: dict[str, str], *, ui: str = "true",
             platform: str = "mobile", test_plan: str | None = None,
             root_test_plan: str | None = None,
             acs: list[str] | None = None) -> tuple[Path, Path]:
    """`(repo root, worktree)` — a real worktree whose path carries the id."""
    root = tmp_path / "repo"
    root.mkdir()
    for args in ("init -q -b main", "config user.email p@e",
                 "config user.name p", "config commit.gpgsign false"):
        subprocess.run(["git", *args.split()], cwd=str(root), check=True,
                       capture_output=True)
    (root / "issues.md").write_text(
        "# Issues\n\n## Issue Detail\n\n"
        "### ISSUE-001: Build the chat screen\n"
        f"- Track: product\n- UI: {ui}\n- Platform: {platform}\n"
        "- Priority: P1\n- Estimate: 1d\n- Status: doing\n"
        "- PRD-Ref: none\n- References: none\n- Depends-On: none\n\n"
        "#### Acceptance Criteria (DoD)\n"
        + "".join(f"- [ ] {a}\n" for a in (acs or DEFAULT_ACS)),
        encoding="utf-8")
    (root / "package.json").write_text('{"name":"app","version":"1.0.0"}\n',
                                       encoding="utf-8")
    if root_test_plan is not None:
        (root / "docs").mkdir(exist_ok=True)
        (root / "docs" / "test_plan.md").write_text(root_test_plan,
                                                    encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=str(root), check=True,
                   capture_output=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=str(root), check=True,
                   capture_output=True)

    wt = root / ".worktrees" / "issue-ISSUE-001-chat"
    subprocess.run(["git", "worktree", "add", "-q", str(wt), "-b",
                    "issue/ISSUE-001-chat"], cwd=str(root), check=True,
                   capture_output=True)
    if test_plan is not None:
        (wt / "docs").mkdir(exist_ok=True)
        (wt / "docs" / "test_plan.md").write_text(test_plan, encoding="utf-8")
    for rel, body in files.items():
        path = wt / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=str(wt), check=True,
                   capture_output=True)
    subprocess.run(["git", "commit", "-qm", "work"], cwd=str(wt), check=True,
                   capture_output=True)
    return root, wt


def _tests_written(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "verify_checkpoint.py"),
         "--skill", "implement", "--phase", "tests-written",
         "--issue", "ISSUE-001"],
        cwd=str(root), capture_output=True, text=True, env=ENV)


def _tree(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(body, encoding="utf-8")
    return root


class TestTheOracleItself:
    @pytest.mark.parametrize("path,expected", [
        ("e2e/chat.yaml", True),
        ("e2e/chat.yml", True),
        ("e2e/flows/chat.yaml", True),
        (".maestro/chat.yaml", True),
        (".maestro/nested/chat.yml", True),
        ("apps/mobile/e2e/login.yaml", True),
        ("e2e/chat.test.ts", False),
        ("e2e/fixtures.json", False),
        ("src/e2e.yaml", False),
        ("docs/e2e-notes.yaml", False),
        ("tests/e2e/chat.spec.ts", False),
        # Not the project's own source, at any depth. A dependency shipping
        # its own `e2e/` satisfied the blocking UI rule before this exclusion
        # existed in BOTH halves of the module.
        ("node_modules/some-pkg/e2e/smoke.yaml", False),
        ("packages/web/node_modules/p/e2e/a.yaml", False),
        ("vendor/dep/.maestro/flow.yaml", False),
        (".venv/lib/python3.11/site-packages/p/e2e/a.yaml", False),
        (".worktrees/issue-9/e2e/chat.yaml", False),
        ("dist/e2e/chat.yaml", False),
    ])
    def test_which_paths_could_be_flows(self, path, expected):
        assert mobile_e2e.is_flow_path(path) is expected

    @pytest.mark.parametrize("text,expected", [
        (FLOW, True),
        (FLOW_LAUNCH_ONLY, True),
        (FLOW_DELEGATING, True),
        ("appId: com.x\n", True),
        # Every one of these sits under a flow directory and was treated as a
        # flow before `appId:` became the discriminator.
        (MAESTRO_CONFIG, False),
        (DOCKER_COMPOSE, False),
        (CI_WORKFLOW, False),
        (FIXTURE_DATA, False),
        ("", False),
        ("# appId: com.x\n", False),
        # Valid YAML that Maestro's own parser accepts. Rejecting these made
        # `e2e-mobile` go from RUN on `main` to SKIP for a real project — and a
        # skipped gate is a pass.
        ("  appId: com.x\n", True),
        ("appId : com.x\n", True),
        ('"appId": com.x\n', True),
        ("'appId': com.x\n", True),
        # The HEADER is the document before the first `---`. An `appId:` in a
        # second document is not a Maestro header.
        ("- assertVisible: x\n---\nappId: com.x\n", False),
    ])
    def test_which_documents_are_flows(self, text, expected):
        assert mobile_e2e.is_flow(text) is expected

    @pytest.mark.parametrize("text,expected", [
        (FLOW, "asserts"),
        ('appId: x\n---\n- assertNotVisible: "Spinner"\n', "asserts"),
        ("appId: x\n---\n- assertTrue: ${output.ok}\n", "asserts"),
        ('appId: x\n---\n- extendedWaitUntil:\n    visible: "Send"\n',
         "asserts"),
        (FLOW_DELEGATING, "delegates"),
        ("appId: x\n---\n- runScript: check.js\n", "delegates"),
        (FLOW_LAUNCH_ONLY, "none"),
        ("appId: x\n---\n- launchApp\n", "none"),
        # A block scalar is literal data, not a command.
        (FLOW_BLOCK_SCALAR, "none"),
        # A longer identifier that merely starts with a command name.
        ('appId: x\n---\n- assertVisibleSoon: "Send"\n', "none"),
        ("appId: x\n---\n- assertTrueish: ${x}\n", "none"),
        # A comment is not a command.
        ("appId: x\n---\n# assertVisible is what we should add\n", "none"),
        # Maestro nests commands under `repeat:`, `retry:` and `when:`. A flow
        # whose only assertion is inside one was reported as "built only from
        # navigation commands" — advice to add what was already there. The
        # column-0 anchor was over-correction for a CI-workflow yaml, which
        # `is_flow` already rejects for having no `appId:` header.
        ("appId: x\n---\n- repeat:\n    - assertVisible: x\n", "asserts"),
        ("appId: x\n---\n- retry:\n    commands:\n"
         "      - assertTrue: ${x}\n", "asserts"),
    ])
    def test_the_assertion_state(self, text, expected):
        assert mobile_e2e.assertion_state(text) == expected

    #: A block scalar's body is literal text the app types or displays. It
    #: CAN contain dash-led lines, which is the property round 2's dash anchor
    #: assumed YAML does not have.
    BLOCK_SCALARS = [
        ("a typed checklist",
         'appId: com.x\n---\n- launchApp\n- tapOn: "Compose"\n'
         '- inputText: |\n    Checklist for the message screen:\n'
         '    - assertVisible: the send button\n'),
        ("a folded scalar",
         "appId: com.x\n---\n- inputText: >\n    - assertTrue: nope\n"),
        ("a header tags list",
         "appId: com.x\ntags:\n  - assertVisible\n---\n- launchApp\n"),
    ]

    @pytest.mark.parametrize("label,text", BLOCK_SCALARS)
    def test_literal_text_is_not_a_command(self, label, text):
        """Measured on round 2's rule: a flow whose `- inputText: |` body
        contained `    - assertVisible: the send button` was credited as
        asserting — on a BLOCKING gate, for text the app types. And
        `assertion_state` scanned the whole document while `is_flow` windowed
        to the header, so `tags:` + `  - assertVisible` counted too: the window
        rule was added to one and not the other in the same commit."""
        assert mobile_e2e.assertion_state(text) == "none", label

    @pytest.mark.parametrize("label,text", [
        ("top level", 'appId: com.x\n---\n- assertVisible: "a"\n'),
        ("nested in repeat",
         'appId: com.x\n---\n- repeat:\n    commands:\n'
         '      - assertVisible: "a"\n'),
        ("after a block scalar",
         'appId: com.x\n---\n- inputText: |\n    text\n'
         '- assertVisible: "a"\n'),
        ("scrollUntilVisible",
         'appId: com.x\n---\n- scrollUntilVisible:\n    element:\n'
         '      text: "Send"\n'),
    ])
    def test_a_real_assertion_still_counts(self, label, text):
        """The opposite direction. `scrollUntilVisible` is here because it has
        the same property this module's own rationale gives for
        `extendedWaitUntil` — it fails if the element never appears — and round
        2 filed it as navigation, so a flow whose only check was
        `- scrollUntilVisible:` was told to add an assertion it already made."""
        assert mobile_e2e.assertion_state(text) == "asserts", label

    @pytest.mark.parametrize("flow,gone,kept", [
        ('appId: x\n---\n- extendedWaitUntil:\n    visible: "Loading"\n',
         "visible", "Loading"),
        ('appId: x\n---\n- assertVisible: "the retry banner"\n',
         "visible", "retry banner"),
        ('appId: x\n---\n- scrollUntilVisible:\n    element:\n'
         '      text: "Send message"\n', "element", "Send message"),
    ])
    def test_the_engines_own_subkeys_are_not_ac_evidence(self, flow, gone,
                                                         kept):
        """`extendedWaitUntil`'s documented form REQUIRES `visible:`, so
        stripping only the command NAMES left the engine supplying `visible` —
        the commonest word in a UI acceptance criterion. Measured with the same
        two ACs, a flow asserting "Send message" FAILED AC coverage while a
        flow whose only check was `extendedWaitUntil: visible:` PASSED."""
        stripped = mobile_e2e.strip_commands(flow)
        assert gone not in stripped.lower(), stripped
        assert kept in stripped, (
            f"the flow's own VALUE must survive — it is the only real evidence "
            f"a flow carries: {stripped!r}")

    def test_a_bom_does_not_hide_a_flow(self, tmp_path):
        """A BOM is legal at a YAML stream start and PyYAML parses it, but it
        shifted `appId:` off column 0 so `is_flow` said False — and because
        `all_flows` was empty too, the author got no signal their flow had been
        seen and rejected."""
        root = _tree(tmp_path / "p", {})
        (root / "e2e").mkdir(parents=True, exist_ok=True)
        (root / "e2e" / "chat.yaml").write_bytes(
            ("\ufeff" + FLOW).encode("utf-8"))
        assert [str(p.relative_to(root)) for p in
                mobile_e2e.flows_under(root)] == ["e2e/chat.yaml"]

    def test_strip_commands_removes_the_vocabulary_and_nothing_else(self):
        stripped = mobile_e2e.strip_commands(FLOW)
        assert "assertVisible" not in stripped
        assert "launchApp" not in stripped
        assert "Send message" in stripped, (
            "stripping must not eat the flow's own content — that content is "
            "the only real AC evidence a flow carries")

    @pytest.mark.parametrize("word", ["scroll", "swipe", "back", "repeat",
                                      "travel"])
    def test_a_plain_command_IN_THE_FLOW_survives_stripping(self, word):
        """At COMMAND position, which is the only place the strip fires.

        The plain-prose version of this test could not see the camelCase
        filter: `strip_commands` is anchored on `- `, so a bare word in a
        sentence was never a candidate. A flow that scrolls is legitimate
        evidence for an AC about scrolling, and stripping its own command took
        that away.
        """
        line = f"- {word}"
        assert mobile_e2e.strip_commands(line) == line, (
            f"the flow's own `{line}` command was stripped, so an AC about "
            f"{word} loses the evidence the flow provides")

    @pytest.mark.parametrize("word", ["scroll", "swipe", "back", "repeat",
                                      "travel"])
    def test_a_plain_command_word_in_prose_survives_stripping(self, word):
        """Only camelCase compounds contain a word they do not mean.

        `assertVisible` contains `visible`; `scroll` IS scroll. Stripping the
        single lowercase commands too was an over-fire of this fix — measured,
        `strip_commands("then the user can scroll the list")` returned
        `"then the user can   the list"`, so an AC about scrolling became
        uncovered by a flow that scrolls.
        """
        text = f"then the user can {word} the list"
        assert mobile_e2e.strip_commands(text) == text

    @pytest.mark.parametrize("command", [
        "assertVisible", "assertNotVisible", "extendedWaitUntil", "launchApp",
        "inputText", "takeScreenshot", "waitForAnimationToEnd", "runFlow",
    ])
    def test_every_camelcase_command_is_stripped(self, command):
        assert command not in mobile_e2e.strip_commands(f"- {command}: x")

    @pytest.mark.parametrize("state,body", [
        ("asserts", FLOW),
        ("none", FLOW_LAUNCH_ONLY),
        ("delegates", FLOW_DELEGATING),
        ("not-a-flow", MAESTRO_CONFIG),
    ])
    def test_read_flow_names_each_state(self, tmp_path, state, body):
        path = tmp_path / f"{state}.yaml"
        path.write_text(body, encoding="utf-8")
        assert mobile_e2e.read_flow(path)[0] == state

    def test_a_missing_flow_is_unreadable(self, tmp_path):
        assert mobile_e2e.read_flow(tmp_path / "missing.yaml")[0] \
            == "unreadable"

    def test_an_unreadable_flow_is_its_own_state(self, tmp_path):
        """NOT `none`. A `chmod 000` flow that DOES assert was reported as
        "asserts nothing. Add one of: assertVisible, …" — advice to add what
        was already there, with no mention that the file could not be read."""
        path = tmp_path / "chat.yaml"
        path.write_text(FLOW, encoding="utf-8")
        path.chmod(0o000)
        try:
            assert mobile_e2e.read_flow(path)[0] == "unreadable"
        finally:
            path.chmod(stat.S_IRUSR | stat.S_IWUSR)

    def test_both_halves_apply_the_same_rule(self, tmp_path):
        """`flows_among` and `flows_under` must agree about every path.

        They did not: `flows_under` excluded dependency trees by globbing two
        top-level directories, `is_flow_path` excluded nothing, and a branch
        whose only change was `node_modules/p/e2e/smoke.yaml` satisfied the
        blocking rule while the gate saw nothing to run.
        """
        files = {
            "e2e/chat.yaml": FLOW,
            "node_modules/p/e2e/smoke.yaml": FLOW,
            ".maestro/config.yaml": MAESTRO_CONFIG,
            "e2e/flows/deep.yaml": FLOW,
            "e2e/docker-compose.yaml": DOCKER_COMPOSE,
            # A MONOREPO. Round 1's fix put the exclusion in both halves but
            # left `flows_under` globbing `project_path / "e2e"` only, so this
            # file satisfied the blocking checkpoint while the gate returned
            # nothing — the same Critical, pointing the other way. Without this
            # row the fixture cannot see it.
            "apps/mobile/e2e/login.yaml": FLOW,
            "packages/app/.maestro/smoke.yml": FLOW,
        }
        root = _tree(tmp_path / "proj", files)
        under = {str(p.relative_to(root)) for p in
                 mobile_e2e.flows_under(root)}
        among = set(mobile_e2e.flows_among(files, root))
        assert under == among, (
            f"the two halves disagree: only in flows_under "
            f"{sorted(under - among)}, only in flows_among "
            f"{sorted(among - under)}")
        assert under == {"e2e/chat.yaml", "e2e/flows/deep.yaml",
                         "apps/mobile/e2e/login.yaml",
                         "packages/app/.maestro/smoke.yml"}, sorted(under)

    def test_a_symlink_loop_does_not_crash_or_count(self, tmp_path):
        """`Path.resolve()` raises **RuntimeError** for a loop on Python 3.12
        and returns the path on 3.13 — measured on both. Catching only
        `OSError`/`ValueError` let that propagate out of a BLOCKING
        checkpoint, so `tests-written` crashed on 3.12 for a tree 3.13 merely
        reports as unreadable: a verdict that differs by interpreter.

        What must hold on every version is that the loop never counts as
        asserting evidence. Whether it is excluded (3.12) or surfaces as
        `unreadable` (3.13) is the interpreter's business, and both answers
        refuse.
        """
        root = tmp_path / "proj"
        (root / "e2e").mkdir(parents=True)
        (root / "e2e" / "a.yaml").symlink_to(root / "e2e" / "b.yaml")
        (root / "e2e" / "b.yaml").symlink_to(root / "e2e" / "a.yaml")
        among = mobile_e2e.flows_among(["e2e/a.yaml"], root)
        under = mobile_e2e.flows_under(root)
        # `all(...)` over `among` was True on 3.12 because `among` was EMPTY
        # there — a guard that happily encodes "assert nothing". The list is
        # asserted first.
        assert among, "the loop's own entries are inside the project"
        assert all(mobile_e2e.read_flow(root / f)[0] == "unreadable"
                   for f in among), among
        assert under == [], (
            f"an unreadable file is not a flow: {under}")

    @pytest.mark.parametrize("raised", [OSError, ValueError])
    def test_containment_fails_closed_when_it_cannot_be_established(
            self, tmp_path, raised):
        """A dangling target, an unreadable parent or a NUL byte leaves the
        resolved location UNKNOWN, so the path is excluded.

        Patches `os.path.realpath`, not `Path.resolve`: `resolve()` answers
        differently per interpreter for a symlink loop, so containment is no
        longer built on it."""
        with patch.object(mobile_e2e.os.path, "realpath",
                          side_effect=raised("x")):
            assert mobile_e2e._within(tmp_path, "e2e/chat.yaml") is False

    def test_a_symlink_loop_gives_the_SAME_verdict_on_every_interpreter(
            self, tmp_path):
        """Catching `RuntimeError` beside `OSError` did not close the
        interpreter divergence — it moved it.

        `Path.resolve()` raises `RuntimeError` for a loop on 3.11/3.12 and
        returns the unresolved path on 3.13. With all three caught and
        answered `False`, 3.12 gave `flows_under == []` and
        `_detect_mobile_framework == ''` (the gate SKIPs, and a skipped
        blocking gate is a pass) while 3.13 gave two flows and ran
        `maestro test e2e`. The old pin asserted fail-closed and so AGREED
        with the divergence; and the fixture-based sibling asserted
        `all(... == "unreadable" for f in among)` over a list that is EMPTY on
        3.12, which `all([])` reports as True.

        A loop is made of link entries that are themselves inside the project,
        so containment holds: the answer is `True` on every runtime, and
        `read_flow` then classifies it `unreadable` — a state that does not
        vary by interpreter.
        """
        # No patching of the exception at all now: `os.path.realpath` does not
        # raise for a loop on ANY supported runtime, which is why containment
        # was moved onto it. Round 5 answered `True` on `RuntimeError` with the
        # rationale that "a loop is made of link entries THEMSELVES inside the
        # project" — a property the code cannot establish, and measured false:
        # with `e2e/chat.yaml -> /outside/x` and `/outside/x <-> /outside/y`,
        # 3.12 admitted the path and reported it `unreadable` while 3.13
        # excluded it. Both runtimes now exclude it.
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "x").symlink_to(outside / "y")
        (outside / "y").symlink_to(outside / "x")
        escaped = tmp_path / "escaped"
        (escaped / "e2e").mkdir(parents=True)
        (escaped / "e2e" / "chat.yaml").symlink_to(outside / "x")
        assert mobile_e2e._within(escaped, "e2e/chat.yaml") is False, (
            "a loop whose entries are OUTSIDE the project is not contained")

        root = tmp_path / "proj"
        (root / "e2e").mkdir(parents=True)
        (root / "e2e" / "a.yaml").symlink_to(root / "e2e" / "b.yaml")
        (root / "e2e" / "b.yaml").symlink_to(root / "e2e" / "a.yaml")
        # NOT `all(...)` over a possibly-empty list. Both halves must SEE the
        # files and both must call them unreadable.
        among = mobile_e2e.flows_among(["e2e/a.yaml", "e2e/b.yaml"], root)
        assert sorted(among) == ["e2e/a.yaml", "e2e/b.yaml"], among
        unreadable, _blind = mobile_e2e.unreadable_under(root)
        assert sorted(f.name for f in unreadable) == ["a.yaml", "b.yaml"], (
            unreadable)
        assert mobile_e2e.flows_under(root) == [], (
            "an unreadable file is not evidence of a flow")

    def test_containment_fails_closed_on_a_nul_byte(self, tmp_path):
        """`ValueError` is reachable without patching: `lstat` raises it."""
        assert mobile_e2e._within(tmp_path, "e2e/\x00bad.yaml") is False

    def test_flow_roots_names_the_directories_the_runner_must_test(self,
                                                                   tmp_path):
        assert mobile_e2e.flow_roots(
            _tree(tmp_path / "a", {".maestro/chat.yaml": FLOW})) == [".maestro"]
        assert mobile_e2e.flow_roots(
            _tree(tmp_path / "b", {"e2e/a.yaml": FLOW,
                                   ".maestro/b.yaml": FLOW})) == \
            [".maestro", "e2e"]
        assert mobile_e2e.flow_roots(
            _tree(tmp_path / "c", {"e2e/config.yaml": MAESTRO_CONFIG})) == []
        # NESTED. `split("/")[0]` returned `src`, so `maestro test src` would
        # have been handed a directory full of application code. A fixture of
        # top-level directories cannot see that — there the first segment and
        # the flow directory are the same string.
        assert mobile_e2e.flow_roots(
            _tree(tmp_path / "d", {"src/e2e/a.yaml": FLOW})) == ["src/e2e"]
        assert mobile_e2e.flow_roots(
            _tree(tmp_path / "e", {"apps/mobile/e2e/a.yaml": FLOW,
                                   "packages/x/.maestro/b.yml": FLOW})) == \
            ["apps/mobile/e2e", "packages/x/.maestro"]


class TestWhatTestsWrittenAccepts:
    #: (label, branch files, UI, platform, expected exit 0?)
    MATRIX = [
        ("a flow with an assertion", {"e2e/chat.yaml": FLOW},
         "true", "mobile", True),
        ("a flow under .maestro/", {".maestro/chat.yaml": FLOW},
         "true", "mobile", True),
        ("a nested flow", {"e2e/flows/chat.yml": FLOW},
         "true", "mobile", True),
        ("a delegating flow", {"e2e/chat.yaml": FLOW_DELEGATING},
         "true", "mobile", True),
        ("a launch-only flow, alone", {"e2e/chat.yaml": FLOW_LAUNCH_ONLY},
         "true", "mobile", False),
        ("a block-scalar flow, alone", {"e2e/chat.yaml": FLOW_BLOCK_SCALAR},
         "true", "mobile", False),
        ("a Detox test", {"e2e/chat.test.ts": DETOX_TS},
         "true", "mobile", True),
        ("a flow on a web issue", {"e2e/chat.yaml": FLOW},
         "true", "web", False),
        ("a Playwright spec on a web issue",
         {"tests/e2e/chat.spec.ts": SPEC_TS}, "true", "web", True),
        # A dependency's flow is not this project's test.
        ("only a dependency's flow",
         {"node_modules/p/e2e/smoke.yaml": FLOW}, "true", "mobile", False),
        # YAML under a flow directory that is not a flow, alone.
        ("only a compose file", {"e2e/docker-compose.yaml": DOCKER_COMPOSE},
         "true", "mobile", False),
    ]

    @pytest.mark.parametrize("label,files,ui,platform,should_pass", MATRIX)
    def test_the_accept_matrix(self, tmp_path, label, files, ui, platform,
                               should_pass):
        root, _ = _project(tmp_path, files, ui=ui, platform=platform)
        result = _tests_written(root)
        passed = result.returncode == 0
        assert passed == should_pass, (
            f"{label} (UI: {ui}, Platform: {platform}) -> "
            f"{'PASS' if passed else 'FAIL'}, expected "
            f"{'PASS' if should_pass else 'FAIL'}\n{result.stdout}"
            f"{result.stderr}")

    #: (label, branch files, UI, platform). Each of these has NO asserting
    #: evidence, so each must FAIL — the unlock and the credit must use one
    #: set. Guarding the unlock on `flows` (every state) while everything
    #: downstream counted `asserting` printed
    #: `PASS: 0 test file(s) with real assertions:` two lines below its own
    #: "was not counted" note, on a blocking gate. Measured on a `UI: false`,
    #: `Platform: mobile` issue — which is what ISSUE-146 itself is.
    ZERO_EVIDENCE = [
        ("a launch-only flow on a UI: false issue",
         {"e2e/open.yaml": FLOW_LAUNCH_ONLY}, "false", "mobile"),
        ("a launch-only flow on a UI: true issue",
         {"e2e/open.yaml": FLOW_LAUNCH_ONLY}, "true", "mobile"),
        ("a block-scalar flow alone",
         {"e2e/open.yaml": FLOW_BLOCK_SCALAR}, "false", "mobile"),
        ("an appId-only flow",
         {"e2e/open.yaml": "appId: com.example.app\n"}, "false", "mobile"),
    ]

    @pytest.mark.parametrize("label,files,ui,platform", ZERO_EVIDENCE)
    def test_it_never_passes_on_zero_counted_evidence(self, tmp_path, label,
                                                      files, ui, platform):
        root, _ = _project(tmp_path, files, ui=ui, platform=platform)
        result = _tests_written(root)
        assert result.returncode != 0, (
            f"{label} PASSED with nothing counted:\n{result.stdout}")
        assert "PASS: 0 test file(s)" not in result.stdout, (
            f"a blocking gate printed a pass over an empty set:\n"
            f"{result.stdout}")
        assert "no assertion" in result.stdout, result.stdout

    def test_an_unreadable_flow_alone_also_fails_with_its_own_cause(self,
                                                                    tmp_path):
        root, wt = _project(tmp_path, {"e2e/open.yaml": FLOW}, ui="false")
        target = wt / "e2e" / "open.yaml"
        target.chmod(0o000)
        try:
            result = _tests_written(root)
        finally:
            target.chmod(stat.S_IRUSR | stat.S_IWUSR)
        assert result.returncode != 0, result.stdout
        assert "could not be read" in result.stdout, result.stdout
        assert "PASS: 0 test file(s)" not in result.stdout, result.stdout

    @pytest.mark.parametrize("relative", ["e2e/chat.yaml",
                                          ".maestro/chat.yaml"])
    def test_a_symlink_out_of_the_tree_is_not_this_projects_flow(
            self, tmp_path, relative):
        """`is_excluded` is lexical and `read_flow` follows symlinks, so a link
        to a file OUTSIDE the repository satisfied the blocking UI gate with
        content that is in no other checkout and that `maestro test e2e` would
        not find in CI. A link into `node_modules/` reaches the same place the
        exclusion exists to block."""
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "real.yaml").write_text(FLOW, encoding="utf-8")
        # A real test file too, so the branch has SOMETHING to commit and the
        # refusal below is about the symlink rather than about an empty delta.
        root, wt = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                            ui="true")
        target = wt / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(outside / "real.yaml")
        subprocess.run(["git", "add", "-A"], cwd=str(wt), check=True,
                       capture_output=True)
        subprocess.run(["git", "commit", "-qm", "link"], cwd=str(wt),
                       check=True, capture_output=True)
        result = _tests_written(root)
        assert result.returncode != 0, (
            f"a flow outside the repository satisfied the blocking gate:\n"
            f"{result.stdout}")
        assert mobile_e2e.flows_among([relative], wt) == []
        assert mobile_e2e.flows_under(wt) == []

    def test_a_flows_string_argument_survives_stripping(self, tmp_path):
        """Unanchored, the strip removed command names from the flow's own
        STRING ARGUMENTS: `- tapOn: "Go back to the message list"` became
        `-  : "Go   to the message list"`, and an AC about tapping the back
        control then had no coverage from the flow that taps it."""
        flow = ('appId: com.example.app\n---\n'
                '- tapOn: "Go back to the message list"\n'
                '- assertVisible: "the message list"\n')
        assert "Go back to the message list" in \
            mobile_e2e.strip_commands(flow)
        root, _ = _project(
            tmp_path, {"e2e/chat.yaml": flow},
            acs=["Given the chat, when the user taps back, then the message "
                 "list appears",
                 "Given the chat, when it settles, then the message list "
                 "renders"])
        assert _tests_written(root).returncode == 0, (
            "a flow whose own text covers the AC was reported as uncovered")

    def test_a_passing_flow_is_listed_under_e2e(self, tmp_path):
        root, _ = _project(tmp_path, {"e2e/chat.yaml": FLOW})
        result = _tests_written(root)
        assert result.returncode == 0, result.stdout
        assert "e2e: e2e/chat.yaml" in result.stdout, result.stdout

    def test_an_asserting_flow_excuses_a_literal_smoke_test(self, tmp_path):
        """PR #235 review round 3: the flow is the real evidence, and it
        lives outside the test-file list the excuse counted."""
        smoke = "test('toolchain', () => { expect(1 + 1).toBe(2) })\n"
        root, _ = _project(tmp_path, {"e2e/chat.yaml": FLOW,
                                      "tests/smoke.test.ts": smoke})
        result = _tests_written(root)
        assert result.returncode == 0, result.stdout
        assert ("NOTE: tests/smoke.test.ts compares only literals and was not "
                "counted as a test.") in result.stdout
        assert "PASS: 1 test file(s) with real assertions: e2e/chat.yaml" in result.stdout

    def test_a_launch_only_flow_does_not_excuse_it(self, tmp_path):
        smoke = "test('toolchain', () => { expect(1 + 1).toBe(2) })\n"
        root, _ = _project(tmp_path, {"e2e/chat.yaml": FLOW_LAUNCH_ONLY,
                                      "tests/smoke.test.ts": smoke})
        result = _tests_written(root)
        assert result.returncode != 0
        assert "no real assertions: tests/smoke.test.ts" in result.stdout, result.stdout

    def test_a_launch_only_flow_is_named_with_both_remedies(self, tmp_path):
        root, _ = _project(tmp_path, {"e2e/chat.yaml": FLOW_LAUNCH_ONLY})
        result = _tests_written(root)
        assert result.returncode != 0
        assert "no assertion" in result.stdout, result.stdout
        assert "e2e/chat.yaml" in result.stdout
        for command in mobile_e2e.ASSERTION_COMMANDS:
            assert command in result.stdout, result.stdout
        for command in mobile_e2e.DELEGATION_COMMANDS:
            assert command in result.stdout, (
                f"the refusal must name {command} too — a flow that delegates "
                f"to a subflow already on the base branch is not launch-only, "
                f"and this checkpoint cannot see that subflow: {result.stdout}")

    def test_an_unreadable_flow_gets_its_own_sentence(self, tmp_path):
        root, wt = _project(tmp_path, {"e2e/chat.yaml": FLOW})
        target = wt / "e2e" / "chat.yaml"
        target.chmod(0o000)
        try:
            result = _tests_written(root)
        finally:
            target.chmod(stat.S_IRUSR | stat.S_IWUSR)
        assert result.returncode != 0
        assert "could not be read" in result.stdout, result.stdout
        assert "asserts nothing" not in result.stdout, (
            f"telling the author to add an assertion that is already in the "
            f"file is the wrong remedy: {result.stdout}")

    def test_a_web_issue_is_told_why_its_flow_did_not_count(self, tmp_path):
        root, _ = _project(tmp_path, {"e2e/chat.yaml": FLOW},
                           platform="web")
        result = _tests_written(root)
        assert result.returncode != 0
        assert "Platform: web" in result.stdout, result.stdout
        assert "Platform: mobile" in result.stdout, result.stdout

    @pytest.mark.parametrize("platform", [
        "mobile", "Mobile", "  MOBILE  ", "mobile (React Native/Expo)",
        "`mobile`", "Mobile (Expo)", "mobile, web",
    ])
    def test_every_spelling_the_template_documents_is_accepted(self, tmp_path,
                                                               platform):
        """`templates/issues.md` documents this field as "`web` (default) |
        `mobile` (React Native/Expo) | `desktop` (Electron/Tauri)", so an
        author who copies it writes `- Platform: mobile (React Native/Expo)`.
        Strict equality rejected that and the asserting flow then failed — the
        exact defect this issue fixes, surviving for the most template-shaped
        value."""
        root, _ = _project(tmp_path, {"e2e/chat.yaml": FLOW},
                           platform=platform)
        result = _tests_written(root)
        assert result.returncode == 0, (
            f"Platform: {platform!r} was not read as mobile:\n"
            f"{result.stdout}{result.stderr}")


class TestANonAssertingFlowIsNotAVeto:
    """The paired over-fire. An earlier version refused unconditionally over
    every flow in the delta, BEFORE `_is_ui_issue` and before
    `_has_real_tests`."""

    #: All of these passed on `main` and must pass here — the yaml is
    #: incidental, and real evidence carries the issue.
    NOT_A_VETO = [
        ("a real Playwright spec plus a launch-only helper",
         {"tests/e2e/chat.spec.ts": SPEC_TS,
          "e2e/helpers/open_app.yaml": FLOW_LAUNCH_ONLY}, "true"),
        ("a real Detox test plus a compose file",
         {"e2e/chat.test.ts": DETOX_TS,
          "e2e/docker-compose.yaml": DOCKER_COMPOSE}, "true"),
        ("a UI: false Python issue that touched a flow directory",
         {"tests/test_chat.py": PY_TEST,
          "e2e/nav.yaml": FLOW_LAUNCH_ONLY}, "false"),
        ("an asserting flow plus Maestro's own workspace config",
         {"e2e/chat.yaml": FLOW,
          ".maestro/config.yaml": MAESTRO_CONFIG}, "true"),
        ("an asserting flow plus a launch-only helper",
         {"e2e/chat.yaml": FLOW,
          "e2e/helpers/open_app.yaml": FLOW_LAUNCH_ONLY}, "true"),
    ]

    @pytest.mark.parametrize("label,files,ui", NOT_A_VETO)
    def test_it_does_not_block_a_branch_that_has_real_evidence(
        self, tmp_path, label, files, ui
    ):
        root, _ = _project(tmp_path, files, ui=ui)
        result = _tests_written(root)
        assert result.returncode == 0, (
            f"{label} was blocked:\n{result.stdout}{result.stderr}")

    def test_the_uncounted_flow_is_still_mentioned(self, tmp_path):
        """Not a failure, but not silent either — silence reads as "it
        counted"."""
        root, _ = _project(tmp_path, {
            "e2e/chat.yaml": FLOW,
            "e2e/helpers/open_app.yaml": FLOW_LAUNCH_ONLY})
        result = _tests_written(root)
        assert result.returncode == 0, result.stdout
        assert "was not counted" in result.stdout, result.stdout
        assert "e2e/helpers/open_app.yaml" in result.stdout, result.stdout

    def test_a_launch_only_AND_an_unreadable_flow_both_get_named(self,
                                                                tmp_path):
        """One round trip, not two. The first refusal site returned after the
        launch-only branch, so a branch carrying one of each named only the
        launch-only file — while the sibling site below already printed both."""
        root, wt = _project(tmp_path, {"e2e/open.yaml": FLOW_LAUNCH_ONLY,
                                       "e2e/broken.yaml": FLOW})
        broken = wt / "e2e" / "broken.yaml"
        broken.chmod(0o000)
        try:
            result = _tests_written(root)
        finally:
            broken.chmod(stat.S_IRUSR | stat.S_IWUSR)
        assert result.returncode != 0
        assert "e2e/open.yaml" in result.stdout, result.stdout
        assert "e2e/broken.yaml" in result.stdout, (
            f"the unreadable flow was never mentioned: {result.stdout}")

    def test_it_still_blocks_when_the_flow_IS_the_evidence(self, tmp_path):
        """The other direction, in the same class."""
        root, _ = _project(tmp_path, {"e2e/chat.yaml": FLOW_LAUNCH_ONLY})
        assert _tests_written(root).returncode != 0


class TestBothCallersShareOneDefinition:
    def test_the_gate_uses_the_oracles_ANSWER_not_just_its_call(self,
                                                               tmp_path):
        """A spy on `call_count` is satisfied by a DISCARDED call.

        Measured: a mutant that called `mobile_e2e.flows_under(pp)`, threw the
        answer away and then ran its own `glob("**/*.yaml")` left 58 tests
        passing — and it detects `maestro` for any project carrying a
        `pubspec.yaml` or a `.github/workflows/ci.yaml`. The pin has to be the
        RESULT: with the oracle answering "no flows", the gate must answer "no
        framework", even though yaml files are right there.
        """
        verify_gates = _load("verify_gates")
        root = _tree(tmp_path / "p", {"e2e/chat.yaml": FLOW,
                                      "e2e/extra.yaml": FLOW})
        assert verify_gates._detect_mobile_framework(root) == "maestro"
        with patch.object(verify_gates.mobile_e2e, "flows_under",
                          return_value=[]):
            assert verify_gates._detect_mobile_framework(root) == "", (
                "the gate reached `maestro` without the oracle agreeing — it "
                "is classifying flows with a rule of its own again")

    def test_the_runner_targets_what_the_oracle_found(self, tmp_path):
        """`maestro test e2e/` was a literal. Widening detection to
        `.maestro/` without widening this turned a `.maestro/`-only project
        from SKIP into a blocking FAIL — the runner was pointed at a directory
        that does not exist, in the layout the kit's own message recommends."""
        verify_gates = _load("verify_gates")
        root = _tree(tmp_path / "p", {".maestro/chat.yaml": FLOW,
                                      "app.json": "{}"})
        # `_check_mobile_device` is pinned too: on Linux CI `adb devices`
        # finds none and the gate returns before the runner is ever reached, so
        # without this the test passed on macOS and failed in CI — an
        # environment-dependent verdict, which this project forbids.
        with patch.object(verify_gates, "_ensure_tool", return_value=True), \
             patch.object(verify_gates, "_check_mobile_device",
                          return_value=("android", "emulator-5554")), \
             patch.object(verify_gates, "_run",
                          return_value=_mock_ok()) as run:
            verify_gates.run_gate_e2e_mobile(root)
        argvs = [c.args[0] for c in run.call_args_list if c.args]
        maestro = [a for a in argvs
                   if a and a[0] == "maestro" and "test" in a]
        assert maestro, argvs
        assert ".maestro" in maestro[0], (
            f"the runner was pointed at {maestro[0]} for a project whose "
            f"flows live in .maestro/")

    @pytest.mark.parametrize("files,expected", [
        ({"e2e/chat.yaml": FLOW}, "maestro"),
        ({".maestro/chat.yaml": FLOW}, "maestro"),
        ({"e2e/flows/chat.yaml": FLOW}, "maestro"),
        # A Detox project does not become a Maestro project because it gained
        # a fixture. That flip is the defect this issue exists to fix, in the
        # other direction.
        ({"e2e/chat.test.ts": DETOX_TS,
          "e2e/fixtures/users.yaml": FIXTURE_DATA}, "detox"),
        ({".maestro/config.yaml": MAESTRO_CONFIG}, ""),
        ({"e2e/docker-compose.yaml": DOCKER_COMPOSE}, ""),
        ({"e2e/ci.yaml": CI_WORKFLOW}, ""),
        ({"node_modules/p/e2e/smoke.yaml": FLOW}, ""),
        # A monorepo. The gate globbed only the two top-level directories, so
        # it answered "no framework" for a project the checkpoint accepted.
        ({"apps/mobile/e2e/login.yaml": FLOW}, "maestro"),
        ({"packages/app/.maestro/smoke.yml": FLOW}, "maestro"),
    ])
    def test_the_gates_detection_matrix(self, tmp_path, files, expected):
        verify_gates = _load("verify_gates")
        assert verify_gates._detect_mobile_framework(
            _tree(tmp_path / "p", files)) == expected

    def test_neither_file_matches_flow_files_itself(self):
        """A second copy of the rule is the defect, not a wrong copy.

        AST over every `.glob`/`.rglob`/`.match` call, because the substring
        blocklist this replaces listed four spellings and missed
        `glob("**/*.yaml")`, `rglob('*.yaml')`, `glob(f"*{suffix}")` and
        `Path.match`.
        """
        import ast  # noqa: PLC0415

        for name in ("verify_checkpoint", "verify_gates"):
            source = (SCRIPTS / f"{name}.py").read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                attr = getattr(node.func, "attr", None)
                if attr not in ("glob", "rglob", "match", "endswith"):
                    continue
                for arg in ast.walk(node):
                    if not (isinstance(arg, ast.Constant)
                            and isinstance(arg.value, str)):
                        continue
                    assert ".yaml" not in arg.value \
                        and ".yml" not in arg.value, (
                        f"scripts/{name}.py calls .{attr}({arg.value!r}) — it "
                        f"is matching flow files itself instead of asking "
                        f"scripts/mobile_e2e.py")


class TestTheGateOffCase:
    """SPEC-146 Option B. Every row was measured through the real CLI."""

    #: (label, the Enabled cell as written, expected exit). Only an explicit
    #: negative turns the gate off: `read_gate_config` collapses every
    #: non-affirmative value to False, so an empty cell, `maybe`, or a stray
    #: row from an unrelated table relaxed a BLOCKING checkpoint while the
    #: WARN asserted the project had disabled it.
    #: (label, the Enabled cell as written, expected exit). The rule is
    #: FOLLOW THE RUNNER: `read_gate_config` is the parse
    #: `run_applicable_gates` itself uses, so whatever it calls disabled is
    #: what will not run — and demanding an artefact nothing will execute is
    #: the block Option B exists to remove. Keying on a second, WIDER
    #: yes-vocabulary put the two into disagreement: measured,
    #: `| e2e-mobile | on | no |` made the runner skip the gate while the
    #: checkpoint BLOCKED, with no WARN because `on` was on the checkpoint's
    #: recognised-yes list and not the runner's.
    ENABLED_CELLS = [
        ("explicit no", "no", 0),
        ("explicit false", "false", 0),
        ("explicit off", "off", 0),
        ("explicit yes", "yes", 1),
        ("explicit true", "true", 1),
        ("1", "1", 1),
        # Everything else is DISABLED to the runner, so the requirement is
        # relaxed — and said so, because `[yes/no]` left unfilled reads as off.
        ("empty", "", 0),
        ("garbage", "maybe", 0),
        ("TBD", "TBD", 0),
        ("on — a yes to a human, a no to read_gate_config", "on", 0),
        ("enabled — likewise", "enabled", 0),
    ]

    @pytest.mark.parametrize("label,cell,expected", ENABLED_CELLS)
    def test_only_an_explicit_negative_relaxes_the_rule(self, tmp_path, label,
                                                        cell, expected):
        plan = GATE_OFF.replace("| e2e-mobile | no | no |",
                                f"| e2e-mobile | {cell} | no |")
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           test_plan=plan)
        result = _tests_written(root)
        assert result.returncode == expected, (
            f"Enabled={cell!r} ({label}) -> exit {result.returncode}, "
            f"expected {expected}:\n{result.stdout}")

    @pytest.mark.parametrize("cell", ["", "maybe", "TBD", "on", "enabled"])
    def test_an_unrecognised_cell_says_which_you_meant(self, tmp_path, cell):
        """Relaxing SILENTLY on a value nobody wrote as a negative is how
        `[yes/no]` left unfilled would turn a gate off without anyone
        noticing."""
        plan = GATE_OFF.replace("| e2e-mobile | no | no |",
                                f"| e2e-mobile | {cell} | no |")
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           test_plan=plan)
        out = _tests_written(root).stdout
        assert "reads as DISABLED" in out, out
        assert "Write `yes` or `no` to say which you meant" in out, out

    def test_a_disabled_gate_warns_instead_of_blocking(self, tmp_path):
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           test_plan=GATE_OFF)
        result = _tests_written(root)
        assert result.returncode == 0, (
            f"the checkpoint blocked on an e2e file for a gate the project "
            f"disabled:\n{result.stdout}{result.stderr}")
        assert "WARN" in result.stdout
        assert "e2e-mobile" in result.stdout, result.stdout
        assert "unverified" in result.stdout, result.stdout

    def test_an_enabled_gate_still_blocks(self, tmp_path):
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS})
        result = _tests_written(root)
        assert result.returncode != 0, result.stdout
        assert "no e2e test files found" in result.stdout

    def test_a_disabled_WEB_gate_does_not_relax_a_MOBILE_issue(self, tmp_path):
        root, _ = _project(
            tmp_path, {"src/chat.test.ts": DETOX_TS},
            test_plan=GATE_OFF.replace("e2e-mobile", "e2e-web"))
        assert _tests_written(root).returncode != 0

    def test_the_WORKTREES_test_plan_decides_not_the_repo_roots(self,
                                                               tmp_path):
        """The checkpoint read `_repo_root()`'s copy while the gate it speaks
        for is run against the worktree — so a branch that re-enabled the gate
        still got "nothing would run one", and one that disabled it could not
        take effect until merged."""
        enabled = GATE_OFF.replace("| e2e-mobile | no | no |",
                                   "| e2e-mobile | yes | yes |")
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           root_test_plan=GATE_OFF, test_plan=enabled)
        assert _tests_written(root).returncode != 0, (
            "the repo root's disabled override relaxed a branch that "
            "re-enabled the gate in its own worktree")

    def test_an_unparseable_test_plan_fails_closed(self, tmp_path):
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           test_plan="# Test Plan\n\nNo configuration.\n")
        assert _tests_written(root).returncode != 0

    def test_a_raising_gate_config_fails_closed_and_says_so(self, capsys):
        verify_checkpoint = _load("verify_checkpoint")
        verify_gates = _load("verify_gates")
        with patch.object(verify_gates, "read_gate_config",
                          side_effect=RuntimeError("malformed table")):
            assert verify_checkpoint._e2e_gate_disabled("mobile", ".") is None
        out = capsys.readouterr().out
        assert "could not read Gate Overrides" in out, out
        assert "stays in force" in out, out

    def test_a_missing_verify_gates_fails_closed_and_says_so(self, capsys):
        verify_checkpoint = _load("verify_checkpoint")
        real = __import__

        def _no_verify_gates(name, *args, **kwargs):
            if name == "verify_gates":
                raise ImportError("not here")
            return real(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=_no_verify_gates):
            assert verify_checkpoint._e2e_gate_disabled("mobile", ".") is None
        out = capsys.readouterr().out
        assert "verify_gates unavailable" in out, out
        assert "stays in force" in out, out

    def test_an_override_for_a_gate_the_kit_lacks_relaxes_nothing(
            self, tmp_path):
        verify_checkpoint = _load("verify_checkpoint")
        (tmp_path / "docs").mkdir()
        (tmp_path / "docs" / "test_plan.md").write_text(
            GATE_OFF.replace("e2e-mobile", "e2e-ios"), encoding="utf-8")
        assert verify_checkpoint._e2e_gate_disabled("ios", tmp_path) is None


class TestThePlatformField:
    def test_it_defaults_to_web_when_absent(self, tmp_path):
        """The conservative default. 142 of this repository's 147 issues carry
        the field explicitly (141 of them `web`); the 5 that do not are non-UI
        platform work, so a `mobile` default would relax them silently."""
        verify_checkpoint = _load("verify_checkpoint")
        (tmp_path / "issues.md").write_text(
            "### ISSUE-001: x\n- UI: true\n- Priority: P1\n",
            encoding="utf-8")
        with patch.object(verify_checkpoint, "_repo_root",
                          return_value=tmp_path):
            assert verify_checkpoint._issue_platform("ISSUE-001") == "web"

    @pytest.mark.parametrize("written,expected", [
        ("mobile", "mobile"), ("Mobile", "mobile"), ("  MOBILE  ", "mobile"),
        ("mobile (React Native/Expo)", "mobile"), ("`mobile`", "mobile"),
        ("web", "web"), ("desktop", "desktop"),
        ("mobile, web", "mobile"), ("", "web"),
    ])
    def test_it_is_read_as_its_first_token(self, tmp_path, written, expected):
        verify_checkpoint = _load("verify_checkpoint")
        (tmp_path / "issues.md").write_text(
            f"### ISSUE-001: x\n- UI: true\n- Platform: {written}\n",
            encoding="utf-8")
        with patch.object(verify_checkpoint, "_repo_root",
                          return_value=tmp_path):
            assert verify_checkpoint._issue_platform("ISSUE-001") == expected


class TestTheDocsEnumerateWhatTheModuleAccepts:
    """A list of command names written into prose is a derived fact.

    Round 2 added `assertNoDefectsInScreenshot` and `assertWithAI`, and round 3
    added `scrollUntilVisible`; the README and SPEC kept naming four. These
    assertions read `ASSERTION_COMMANDS` at test time, so the fixture can see
    the drift.
    """

    @pytest.mark.parametrize("rel", ["README.md", "docs/specs/SPEC-146.md"])
    def test_every_accepted_command_is_named(self, rel):
        text = (KIT_ROOT / rel).read_text(encoding="utf-8")
        if "assertVisible" not in text:
            pytest.skip(f"{rel} does not enumerate the commands")
        for command in mobile_e2e.ASSERTION_COMMANDS:
            assert command in text, (
                f"{rel} does not name `{command}`, which the module accepts — "
                f"an author reading it will not know to use it")

    def test_all_commands_has_no_duplicates(self):
        names = list(mobile_e2e.ALL_COMMANDS)
        dupes = sorted({n for n in names if names.count(n) > 1})
        assert dupes == [], dupes


class TestTheKitsOwnTemplateDoesNotDisableTheGates:
    """`templates/test_plan.md` shipped `[yes/no]` for five gates.

    `read_gate_config` reads anything that is not an explicit yes as DISABLED,
    so every project that copied the template and did not fill it in had
    `integration`, `e2e-web`, `e2e-mobile`, `api` and `load` turned off — and
    after ISSUE-146 the checkpoint follows that parse, so it also relaxed the
    e2e requirement and printed the "which did you mean" WARN on a fresh
    project. A template that ships a control in the off position is worse than
    one that ships no control.
    """

    def test_no_enabled_cell_is_an_unfilled_placeholder(self):
        import re as _re  # noqa: PLC0415

        text = (KIT_ROOT / "templates" / "test_plan.md").read_text(
            encoding="utf-8")
        section = text.split("### Gate Overrides", 1)
        assert len(section) == 2, "the Gate Overrides table moved"
        rows = [line for line in section[1].splitlines()
                if line.startswith("|") and not _re.match(r"^\|[-| ]+\|$",
                                                          line)]
        verify_gates = _load("verify_gates")
        for row in rows[1:]:
            cells = [c.strip() for c in row.split("|")]
            gate, enabled = cells[1], cells[2]
            if gate.lower() in ("gate", ""):
                continue
            assert enabled.lower() in ("yes", "true", "1"), (
                f"`{gate}` ships Enabled={enabled!r}, which "
                f"`read_gate_config` reads as DISABLED — the template would "
                f"turn the gate off in every project that copies it")
            assert gate in verify_gates.GATE_REGISTRY, (
                f"the template names `{gate}`, which is not a gate — a row "
                f"for a gate the kit does not have configures nothing")


class TestThePlatformsWithNoGate:
    """`GATE_REGISTRY` has `e2e-web` and `e2e-mobile`. There is no
    `e2e-desktop`, so a desktop UI issue was blocked on an artefact ZERO gates
    execute."""

    def test_a_desktop_ui_issue_is_not_blocked_on_a_gate_that_cannot_run(
            self, tmp_path):
        root, _ = _project(tmp_path, {"src/app.test.ts": DETOX_TS},
                           platform="desktop")
        result = _tests_written(root)
        assert result.returncode == 0, (
            f"a desktop UI issue was blocked on an e2e artefact no gate "
            f"executes:\n{result.stdout}")
        assert "no e2e gate NAMED for `Platform: desktop`" \
            in result.stdout, result.stdout
        # NOT "so nothing would run one". Gate selection is by PROJECT
        # DETECTION, not by the issue's `Platform:` field: measured, an
        # Electron project (`devDependencies.electron` + `dependencies.react`)
        # has `detect_platforms() == {'web'}` and `e2e-web` IS selected. The
        # requirement is DROPPED on this premise, so the premise must be one
        # the code cannot contradict — "a disclosed residual is a CLAIM".
        assert "nothing would run one" not in result.stdout.split(
            "is disabled in docs/test_plan.md")[0], result.stdout
        assert "what the PROJECT detects as" in result.stdout, result.stdout
        assert "is disabled in docs/test_plan.md" not in result.stdout, (
            f"the desktop path asserts a file said something it did not — the "
            f"first version returned the SENTENCE 'no e2e gate exists for "
            f"Platform: desktop' into the slot the caller interpolates as a "
            f"gate name: {result.stdout}")
        assert "re-enable" not in result.stdout, (
            f"'re-enable `no e2e gate exists …`' is unactionable: "
            f"{result.stdout}")

    def test_the_relabel_advice_is_gone_because_it_was_wrong(self, tmp_path):
        """A desktop issue whose only change is a Maestro flow still FAILS —
        there is no runnable test for an Electron app in that branch, and that
        is a different answer from "the e2e gate cannot run".

        What must be gone is the ADVICE. The refusal used to end "Set that
        field if it should", and replaying it literally — editing
        `Platform: desktop` to `mobile` — made the same branch pass. An engine
        whose remediation is "mislabel your platform" is worse than no advice,
        and this repository treats remediation an agent acts on as executable.
        """
        root, _ = _project(tmp_path, {"e2e/chat.yaml": FLOW},
                           platform="desktop")
        result = _tests_written(root)
        assert result.returncode != 0, result.stdout
        # SHAPE, not one wording. The advice was removed from one site and
        # survived at another with different words, which a substring check
        # misses. What must never appear is an instruction to SET the field.
        import re as _re  # noqa: PLC0415
        advice = _re.search(
            r"(?i)\b(set|change|switch|use)\b[^\n]{0,40}`?Platform",
            result.stdout)
        assert advice is None, (
            f"the engine advises relabelling the platform "
            f"({advice.group(0)!r}): {result.stdout}")
        assert "Platform: desktop" in result.stdout, (
            f"the refusal must still say which platform it read: "
            f"{result.stdout}")

    def test_relabelling_the_platform_DOES_rescue_that_branch(
            self, tmp_path):
        """Replay the deleted advice. Even if an author tries it, the flow is
        the only change — so `tests-written` now has to judge it as a mobile
        issue, which it does, and the flow asserts, so it passes. That is not a
        defect; it is why the advice was dangerous: the engine was telling the
        author how to make an Electron app satisfy a mobile check."""
        root, _ = _project(tmp_path, {"e2e/chat.yaml": FLOW},
                           platform="mobile")
        assert _tests_written(root).returncode == 0, (
            "relabelled to mobile the branch passes — which is exactly what "
            "made the old advice an instruction to mislabel")

    def test_a_web_ui_issue_with_other_tests_gets_no_relabel_advice(self,
                                                                   tmp_path):
        """The RIGHT WINDOW for the surviving advice.

        `test_the_relabel_advice_is_gone_because_it_was_wrong` uses
        `Platform: desktop` with only a flow, which falls into the
        no-test-files branch and never reaches the e2e-evidence branch where
        the second copy of the advice lived. This fixture has a real unit test,
        so `all_test_files` is non-empty and the refusal comes from the branch
        that actually carried it.
        """
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS,
                                      "e2e/chat.yaml": FLOW},
                           platform="web")
        result = _tests_written(root)
        assert result.returncode != 0, result.stdout
        import re as _re  # noqa: PLC0415
        advice = _re.search(
            r"(?i)\b(set|change|switch|use)\b[^\n]{0,40}`?Platform",
            result.stdout)
        assert advice is None, (
            f"the engine advises relabelling the platform "
            f"({advice.group(0)!r}): {result.stdout}")
        assert "`Platform: web`" in result.stdout, (
            f"the refusal must still name the platform it read: "
            f"{result.stdout}")

    def test_there_really_is_no_e2e_desktop_gate(self):
        verify_gates = _load("verify_gates")
        assert "e2e-desktop" not in verify_gates.GATE_REGISTRY, (
            "an e2e-desktop gate now exists — the WARN above is no longer "
            "correct and must become a requirement")


class TestAcCoverageIsNotTheVocabulary:
    def test_a_command_name_does_not_cover_an_unrelated_ac(self, tmp_path):
        """`assertVisible` contains `visible`, the commonest word in a UI
        acceptance criterion. Measured: ACs about a retry banner and a receipt
        were scored as covered by a flow asserting "Send message"."""
        root, _ = _project(
            tmp_path, {"e2e/chat.yaml": FLOW},
            acs=["Given a failure, when it retries, then the retry banner is "
                 "visible",
                 "Given a purchase, when it completes, then the receipt is "
                 "visible"])
        result = _tests_written(root)
        assert result.returncode != 0, (
            f"a flow covered two ACs it says nothing about:\n{result.stdout}")
        assert "no corresponding test coverage" in result.stdout

    def test_a_flows_own_content_still_covers_its_ac(self, tmp_path):
        """The other direction: stripping the vocabulary must not eat the
        flow's own text, which is the only real evidence it carries."""
        root, _ = _project(tmp_path, {"e2e/chat.yaml": FLOW})
        assert _tests_written(root).returncode == 0


class TestRedIsUnchanged:
    def test_a_flow_is_not_handed_to_implement_red(self, tmp_path):
        """`_branch_test_files` feeds `implement/red`, which RUNS what it
        returns. A yaml flow is not a runnable pytest/jest target."""
        verify_checkpoint = _load("verify_checkpoint")
        files = ["e2e/chat.yaml", ".maestro/chat.yml", "src/chat.test.ts"]
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "chat.test.ts").write_text(DETOX_TS,
                                                       encoding="utf-8")
        selected = verify_checkpoint._branch_test_files(files, str(tmp_path))
        assert selected == ["src/chat.test.ts"], selected


#: The vocabularies, written out HERE. Parametrising over the module's own
#: tuples is what the first attempt did, and it is hollow: removing an entry
#: removes its test row, so the suite went 428 -> 427 and stayed green. The
#: repo's own lesson, verbatim — "a guard whose expected value was CAPTURED
#: from the file will happily encode 'assert nothing'".
#:
#: These literals are an EXTERNAL contract (Maestro's documented commands and
#: selector keys), not a copy of a derived fact. Adding a command to the module
#: without adding it here fails `test_the_vocabulary_matches_this_contract`,
#: which is the review the addition needs.
MAESTRO_ASSERTIONS = (
    "assertVisible", "assertNotVisible", "assertTrue",
    "assertNoDefectsInScreenshot", "assertWithAI", "extendedWaitUntil",
    "scrollUntilVisible",
)
MAESTRO_DELEGATIONS = ("runFlow", "runScript")
NOT_THE_PROJECTS_SOURCE = (
    ".git", ".worktrees", "node_modules", ".venv", "venv", "site-packages",
    "vendor", "dist", "build", ".next", ".expo", "__pycache__",
)
MAESTRO_SELECTOR_KEYS = (
    "visible", "notVisible", "element", "timeout", "speed", "direction",
    "centerElement", "label", "optional", "retryTapIfNoChange",
    "text", "id", "index", "point", "enabled", "checked", "focused",
    "selected", "width", "height", "tolerance", "instance",
    "childOf", "containsChild", "containsDescendants",
    "below", "above", "leftOf", "rightOf",
)
EXPLICIT_NEGATIVES = ("no", "false", "0", "off", "disabled")


class TestTheEnumerationsAreGuardedEntryByEntry:
    """A round-4 review mutated nineteen single entries out of this module's
    vocabularies and **thirteen survived the whole suite**. The surviving ones
    were every entry no fixture happened to use: `assertNoDefectsInScreenshot`,
    `assertWithAI`, `build`, `.expo`, `__pycache__`, `notVisible`, `timeout`,
    `label`, `retry`, and both primary members of `_EXPLICIT_OFF`.

    The only membership guard was `test_every_accepted_command_is_named`, which
    is one-directional (a removal is invisible) AND self-disabling — it opens
    `if "assertVisible" not in text: pytest.skip(...)`, so deleting the
    enumeration from the docs turns the guard off instead of failing it.

    These are BEHAVIOURAL and per entry: remove a name and its own row fails.
    """

    @pytest.mark.parametrize("command", MAESTRO_ASSERTIONS)
    def test_each_assertion_command_is_credited(self, command):
        text = f'appId: com.x\n---\n- launchApp\n- {command}: "Send message"\n'
        assert mobile_e2e.is_flow(text)
        assert mobile_e2e.assertion_state(text) == "asserts", command

    @pytest.mark.parametrize("command", MAESTRO_DELEGATIONS)
    def test_each_delegation_command_is_credited(self, command):
        text = f"appId: com.x\n---\n- launchApp\n- {command}: sub.yaml\n"
        assert mobile_e2e.assertion_state(text) == "delegates", command

    @pytest.mark.parametrize("command", [
        "launchApp", "tapOn", "inputText", "scroll", "swipe", "back",
        "clearState", "stopApp", "takeScreenshot", "repeat", "retry",
        "waitForAnimationToEnd", "copyTextFrom", "eraseText", "hideKeyboard",
        "openLink", "pressKey", "setLocation", "travel", "evalScript",
        "startRecording", "stopRecording", "doubleTapOn", "longPressOn",
        "inputRandomText", "inputRandomEmail", "inputRandomNumber",
        "inputRandomPersonName", "killApp", "addMedia",
    ])
    def test_no_navigation_command_is_credited_as_an_assertion(self, command):
        text = f'appId: com.x\n---\n- launchApp\n- {command}: "x"\n'
        assert mobile_e2e.assertion_state(text) == "none", command

    @pytest.mark.parametrize("part", sorted(NOT_THE_PROJECTS_SOURCE))
    def test_each_excluded_directory_hides_a_flow(self, part, tmp_path):
        """`build`, `.expo` and `__pycache__` mutations all survived: no
        fixture put a flow under any of them."""
        root = tmp_path / "proj"
        target = root / part / "pkg" / "e2e"
        target.mkdir(parents=True)
        (target / "chat.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")
        assert mobile_e2e.flows_under(root) == [], part
        assert not mobile_e2e.is_flow_path(f"{part}/pkg/e2e/chat.yaml"), part

    @pytest.mark.parametrize("directory", ["e2e", ".maestro", "maestro"])
    def test_each_flow_directory_is_found_at_any_depth(self, directory,
                                                       tmp_path):
        """`FLOW_DIRS + ("maestro",)` — adding an entry survived, because
        nothing asserted the set it keeps."""
        root = tmp_path / "proj"
        target = root / "apps" / "mobile" / directory
        target.mkdir(parents=True)
        (target / "chat.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")
        found = [str(f.relative_to(root)) for f in mobile_e2e.flows_under(root)]
        assert found == [f"apps/mobile/{directory}/chat.yaml"], (
            directory, found)

    @pytest.mark.parametrize("key", MAESTRO_SELECTOR_KEYS)
    def test_each_sub_key_is_stripped_from_flow_text(self, key):
        """Maestro's own key vocabulary must not be AC evidence. Four
        single-key mutations survived and an ADDITION of two keys survived,
        because the fixture used only `visible` and `element`."""
        text = f'- assertVisible:\n    {key}: "Send message"\n'
        stripped = mobile_e2e.strip_commands(text)
        assert key not in stripped, (key, stripped)
        assert "Send message" in stripped, (
            "the VALUE is evidence; only the engine's key is not")

    def test_a_selector_key_does_not_cover_an_ac_by_itself(self):
        """The measured pair: identical ACs, one flow asserting `"Send
        message"` FAILED coverage while a flow whose only content was
        `- assertVisible:` + `id:` + `enabled: true` PASSED — covered by the
        engine's own key."""
        flow = ('appId: com.x\n---\n- assertVisible:\n'
                '    id: "nothing-to-do-with-it"\n    enabled: true\n')
        stripped = mobile_e2e.strip_commands(flow)
        for word in ("enabled", "visible", "id"):
            assert word not in stripped, (word, stripped)

    def test_the_vocabulary_matches_this_contract(self):
        """The module's tuples against the literals above. Without this, a
        DELETION from either side is invisible: the behavioural rows above are
        parametrised over the literals, so a name the module dropped simply
        stops being exercised — unless the two are compared directly."""
        assert set(mobile_e2e.ASSERTION_COMMANDS) == set(MAESTRO_ASSERTIONS), (
            sorted(set(mobile_e2e.ASSERTION_COMMANDS)
                   ^ set(MAESTRO_ASSERTIONS)))
        assert set(mobile_e2e.DELEGATION_COMMANDS) == set(
            MAESTRO_DELEGATIONS)
        assert set(mobile_e2e.EXCLUDED_PARTS) == set(
            NOT_THE_PROJECTS_SOURCE), (
            sorted(set(mobile_e2e.EXCLUDED_PARTS)
                   ^ set(NOT_THE_PROJECTS_SOURCE)))
        assert set(mobile_e2e._SUB_KEYS) == set(MAESTRO_SELECTOR_KEYS), (
            sorted(set(mobile_e2e._SUB_KEYS) ^ set(MAESTRO_SELECTOR_KEYS)))
        # `maestro` is IN the tuple, not bolted onto `_FLOW_DIR_RE` only:
        # `flow_roots` keys on `FLOW_DIRS`, so a `maestro/`-only project was
        # DETECTED and then handed `maestro test e2e`, a directory that does
        # not exist — a blocking FAIL.
        assert set(mobile_e2e.FLOW_DIRS) == {"e2e", ".maestro", "maestro"}
        # `retry` is a navigation command, not an assertion: a flow that only
        # retries has asserted nothing. Its removal from `ALL_COMMANDS`
        # survived the whole suite.
        assert "retry" in mobile_e2e.ALL_COMMANDS
        assert set(mobile_e2e.ASSERTION_COMMANDS) <= set(
            mobile_e2e.ALL_COMMANDS)
        assert set(mobile_e2e.DELEGATION_COMMANDS) <= set(
            mobile_e2e.ALL_COMMANDS)

    @pytest.mark.parametrize("cell", EXPLICIT_NEGATIVES)
    def test_an_explicit_negative_relaxes_WITHOUT_the_nag(self, cell,
                                                          tmp_path):
        """The set's whole purpose is deliberate-vs-accidental, and nothing
        pinned either direction: removing `off` AND removing `no` — its primary
        member — each left the full suite green. `test_only_an_explicit_negative
        _relaxes_the_rule` checks the exit code, which the WARN does not change,
        and the unrecognised-cell test is parametrised only over cells OUTSIDE
        the set. So an author who wrote `no` could be told to "say which you
        meant" with no test objecting."""
        plan = GATE_OFF.replace("| e2e-mobile | no | no |",
                                f"| e2e-mobile | {cell} | no |")
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           test_plan=plan)
        result = _tests_written(root)
        assert result.returncode == 0, result.stdout
        assert "is disabled in docs/test_plan.md" in result.stdout, (
            result.stdout)
        assert "which you meant" not in result.stdout, (
            f"`{cell}` IS an explicit negative; asking the author which they "
            f"meant is the nag this set exists to prevent: {result.stdout}")

    @pytest.mark.parametrize("cell", ["`no`", "'no'", '"no"', "`off`"])
    def test_a_backticked_negative_is_not_called_unclear(self, cell,
                                                         tmp_path):
        """`| e2e-mobile | `no` | yes |` is how this repository's own prose
        writes a literal value. It was read as unrecognised, so the author who
        wrote `no` was told to write `yes` or `no`. This module strips
        backticks from `Platform:` and accepts a quoted `appId` — it concedes
        decoration twice and declined it here."""
        plan = GATE_OFF.replace("| e2e-mobile | no | no |",
                                f"| e2e-mobile | {cell} | no |")
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           test_plan=plan)
        result = _tests_written(root)
        assert result.returncode == 0, result.stdout
        assert "which you meant" not in result.stdout, result.stdout

    def test_a_malformed_override_row_is_reported_not_swallowed(self,
                                                                tmp_path):
        """`| e2e-mobile | no |` has two columns, so `len(cols) >= 3` dropped
        it: the author wrote a negative, the gate ran anyway, the checkpoint
        blocked, and nothing said the row had been ignored. The row is still
        NOT honoured — widening what may disable a blocking gate licenses a
        false pass — but the silence is gone."""
        plan = GATE_OFF.replace("| e2e-mobile | no | no |",
                                "| e2e-mobile | no |")
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           test_plan=plan)
        result = _tests_written(root)
        assert "cannot read and has IGNORED" in result.stdout, result.stdout
        assert "at least three columns" in result.stdout, result.stdout
        assert "is disabled in docs/test_plan.md" not in result.stdout, (
            f"an unreadable row must not disable a blocking gate: "
            f"{result.stdout}")


class TestRound4Findings:
    """Each row is a defect a round-4 review measured on the committed PR."""

    @pytest.mark.parametrize("opener", [
        "- inputText: | # the message to type",
        "- inputText: > # note",
        "- inputText: |- # trimmed",
        "- inputText: |2 # indented",
        "- evalScript: | # compute",
        "- |",
        "- >",
    ])
    def test_a_comment_on_the_block_header_does_not_re_open_the_body(
            self, opener):
        """YAML's `c-b-block-header` permits a comment after the indicator, and
        the regex required the indicator to be the LAST thing on the line. So
        appending ` # note` defeated the blanking entirely and a flow whose
        `- inputText:` body contained `    - assertVisible: the send button`
        was credited as asserting — on a blocking gate, for text the app types.
        Byte-for-byte the input the module's own docstring calls out. A keyless
        sequence-item block scalar (`- |`) was not recognised at all."""
        text = ("appId: com.example.app\n---\n- launchApp\n"
                f"{opener}\n"
                "    Checklist for the message screen:\n"
                "    - assertVisible: the send button\n")
        assert mobile_e2e.is_flow(text)
        assert mobile_e2e.assertion_state(text) == "none", (
            f"{opener!r} let the block body be read as commands")

    def test_a_comment_line_does_not_blank_a_real_command(self):
        """`body_indent` is the indent of the DASH, and a column-0 YAML comment
        ending in `: |` was tested as an opener — so it blanked every command
        indented deeper. Measured: a `# TODO: |` above a nested
        `      - assertVisible: "Send message"` produced
        `FAIL: Maestro flow(s) with no assertion`, advising the author to add
        an assertion that was already there. A comment can never OPEN a block
        scalar."""
        text = ('appId: com.example.app\n---\n- launchApp\n- repeat:\n'
                '    times: 2\n    commands:\n# TODO: |\n'
                '      - assertVisible: "Send message"\n')
        assert mobile_e2e.assertion_state(text) == "asserts", (
            mobile_e2e._commands_only(text))

    def test_a_leading_document_marker_does_not_hide_the_flow(self):
        """`---` on line 1 is YAML's explicit document-start marker and legal
        in a flow. Windowing on the FIRST separator gave an EMPTY header, so
        `is_flow` was False and the file was dropped by `flows_under` and
        `flows_among` alike: `tests-written` printed "no test files were
        created or modified" while the author looked at the flow they had just
        written, and `_detect_mobile_framework` returned `''` so `e2e-mobile`
        skipped. Not even `Found Maestro flow(s):` fired."""
        text = ('---\nappId: com.example.app\n---\n- launchApp\n'
                '- assertVisible: "Send message"\n')
        assert mobile_e2e.is_flow(text), mobile_e2e._header(text)
        assert mobile_e2e.assertion_state(text) == "asserts"

    def test_the_header_and_the_command_window_agree(self):
        """`is_flow` reads the header and `assertion_state` reads what follows
        it. If the two disagree about where the header ends, a `tags:` list in
        the header counts as an assertion or the first command is read as
        header. Both forms of document must agree."""
        for text in (
            'appId: com.x\ntags:\n  - assertVisible\n---\n- launchApp\n',
            '---\nappId: com.x\ntags:\n  - assertVisible\n---\n- launchApp\n',
        ):
            assert mobile_e2e.is_flow(text), text
            assert mobile_e2e.assertion_state(text) == "none", (
                f"a header `tags:` entry was credited as a command: {text!r}")

    def test_an_unreadable_flow_does_not_choose_the_runner(self, tmp_path):
        """`flows_under` kept every state except `not-a-flow`, so `unreadable`
        counted as a flow: an ordinary Detox project carrying one stale
        dangling symlink was classified `maestro` and the runner became
        `maestro test e2e` instead of `npx detox test`, on 3.12 and 3.13
        alike. A file the kit could not read is not evidence of which
        framework a project uses."""
        root = tmp_path / "proj"
        (root / "e2e").mkdir(parents=True)
        (root / "e2e" / "chat.test.ts").write_text(
            "describe('chat', () => { it('works', () => {}) })\n",
            encoding="utf-8")
        (root / "e2e" / "old.yaml").symlink_to("deleted.yaml")

        assert mobile_e2e.flows_under(root) == []
        unreadable, _blind = mobile_e2e.unreadable_under(root)
        assert [f.name for f in unreadable] == ["old.yaml"]
        verify_gates = _load("verify_gates")
        assert verify_gates._detect_mobile_framework(root) == "detox"

    def test_a_symlinked_flow_directory_is_seen_by_both_halves(self,
                                                               tmp_path):
        """`os.walk` does not follow directory symlinks and `read_flow` does,
        so a project keeping its flows behind a symlinked `e2e/` — a normal
        monorepo pattern, and one `maestro test e2e` follows — had
        `flows_under == []` while `flows_among(["e2e/x.yaml"])` returned the
        file. Sharing `is_flow_path` never addressed it: the divergence is in
        the ENUMERATION, so "cannot diverge by construction" was false."""
        root = tmp_path / "proj"
        (root / "shared_flows").mkdir(parents=True)
        (root / "shared_flows" / "chat.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")
        (root / "e2e").symlink_to(root / "shared_flows")

        under = [str(f.relative_to(root)) for f in mobile_e2e.flows_under(root)]
        among = mobile_e2e.flows_among(["e2e/chat.yaml"], root)
        assert under == ["e2e/chat.yaml"], under
        assert among == ["e2e/chat.yaml"], among

    def test_a_directory_cycle_terminates(self, tmp_path):
        """`followlinks=True` needs a cycle guard. Deduplicating by realpath
        was the wrong guard — it treats an ALIAS as a cycle, which is what
        pruned the symlinked `e2e/` above. The guard tests ANCESTORS."""
        root = tmp_path / "proj"
        (root / "e2e").mkdir(parents=True)
        (root / "e2e" / "self").symlink_to(root / "e2e")
        (root / "e2e" / "chat.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")
        found = [str(f.relative_to(root)) for f in mobile_e2e.flows_under(root)]
        assert found == ["e2e/chat.yaml"], found

    def test_a_symlinked_directory_out_of_the_project_is_still_excluded(
            self, tmp_path):
        """Following links must not widen the subject past the repository."""
        (tmp_path / "out").mkdir()
        (tmp_path / "out" / "chat.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")
        root = tmp_path / "proj"
        root.mkdir()
        (root / "e2e").symlink_to(tmp_path / "out")
        assert mobile_e2e.flows_under(root) == []

    @pytest.mark.parametrize("directory", ["E2E", "maestro"])
    def test_a_differently_cased_or_undotted_flow_dir_is_found(
            self, directory, tmp_path):
        """macOS ships a case-insensitive filesystem, so a project writing
        `E2E/` runs fine under `maestro test e2e` and was invisible here —
        `flows_under == []` and `tests-written` printed "no test files were
        created or modified". `maestro/` without the dot is the name Maestro's
        own docs use. Both were false REDs."""
        root = tmp_path / "proj"
        (root / directory).mkdir(parents=True)
        (root / directory / "chat.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")
        found = [str(f.relative_to(root)) for f in mobile_e2e.flows_under(root)]
        assert found == [f"{directory}/chat.yaml"], found

    def test_an_asserting_flow_does_not_unseat_a_sibling_spec(self, tmp_path):
        """`strip_text_of` was keyed on "does any flow assert" and then applied
        to EVERY counted file, so the Maestro vocabulary was stripped out of
        TypeScript sources too — and `_SUB_KEY_RE` is line-initial-key shaped,
        which is exactly what a TS object literal looks like.

        The measured three-run experiment, same spec containing
        `  timeout: 30000,` and ACs mentioning "timeout":

            spec alone                  -> exit 0
            spec + launch-only flow     -> exit 0
            spec + ASSERTING flow       -> exit 1, "2 AC item(s) have no
                                           corresponding test coverage"

        The only variable was whether a DIFFERENT file asserted, and the
        printed cause named the wrong thing entirely. A control may never
        license blocking legitimate work.
        """
        spec = (
            "describe('chat', () => {\n"
            "  it('shows the send control within the timeout', async () => {\n"
            "    await expect(page.getByText('Send message')).toBeVisible({\n"
            "      timeout: 30000,\n"
            "    });\n"
            "  });\n"
            "  it('renders the message list', async () => {\n"
            "    await expect(page.getByTestId('message list')).toBeVisible();\n"
            "  });\n"
            "});\n"
        )
        acs = [
            "Given the chat screen, when it opens, then the Send message "
            "control appears within the timeout",
            "Given the chat screen, when it settles, then the message list "
            "renders",
        ]
        launch_only = "appId: com.x\n---\n- launchApp\n"
        asserting = ('appId: com.x\n---\n- launchApp\n'
                     '- assertVisible: "unrelated banner"\n')

        outcomes = {}
        for label, files in (
            ("spec alone", {"tests/e2e/chat.spec.ts": spec}),
            ("spec + launch-only flow",
             {"tests/e2e/chat.spec.ts": spec, "e2e/smoke.yaml": launch_only}),
            ("spec + asserting flow",
             {"tests/e2e/chat.spec.ts": spec, "e2e/smoke.yaml": asserting}),
        ):
            base = tmp_path / label.replace(" ", "_").replace("+", "and")
            base.mkdir(parents=True, exist_ok=True)
            root, _ = _project(base, files, acs=acs)
            result = _tests_written(root)
            outcomes[label] = (result.returncode, result.stdout)

        assert outcomes["spec alone"][0] == 0, outcomes["spec alone"][1]
        assert outcomes["spec + asserting flow"][0] == 0, (
            f"adding an assertion to a FLOW made a sibling spec stop covering "
            f"its ACs:\n{outcomes['spec + asserting flow'][1]}")
        assert outcomes["spec + launch-only flow"][0] == 0, (
            outcomes["spec + launch-only flow"][1])

    def test_the_pass_count_matches_the_list_beside_it(self, tmp_path):
        """Mutating `len(counted)` to `len(flows)` SURVIVED the whole suite.
        A branch with one unit test and two launch-only flows printed
        `PASS: 2 test file(s) with real assertions: tests/x.py` — a count that
        contradicts the list printed next to it.
        `test_it_never_passes_on_zero_counted_evidence` asserts
        `"PASS: 0 test file(s)" not in stdout`, but with the unlock guard
        intact that line is unreachable, so it cannot see the count."""
        root, _ = _project(
            tmp_path,
            {"tests/e2e/chat.spec.ts": (
                "describe('chat', () => {\n"
                "  it('shows the Send message control', async () => {\n"
                "    await expect(page.getByText('Send message'))"
                ".toBeVisible();\n"
                "  });\n"
                "  it('renders the message list', async () => {\n"
                "    await expect(page.getByTestId('message list'))"
                ".toBeVisible();\n"
                "  });\n"
                "});\n"),
             "e2e/a.yaml": "appId: com.x\n---\n- launchApp\n",
             "e2e/b.yaml": "appId: com.x\n---\n- tapOn: \"Send\"\n"})
        result = _tests_written(root)
        assert result.returncode == 0, result.stdout
        line = [ln for ln in result.stdout.splitlines()
                if ln.startswith("PASS: ")]
        assert len(line) == 1, result.stdout
        count = int(line[0].split()[1])
        listed = line[0].split(": ", 2)[2].split(", ")
        assert count == len(listed), (
            f"the count contradicts the list beside it: {line[0]!r}")
        assert count == 1, line[0]

    def test_an_override_for_a_nonexistent_gate_leaves_the_rule_in_force(
            self, tmp_path):
        """The README claimed the kit checks such a row against
        `GATE_REGISTRY`. It does not — `_e2e_gate_disabled` never reads that
        registry. The outcome is nonetheless correct, by a different
        mechanism: the lookup is keyed on the gate name the issue's
        `Platform:` maps to, so a row for a gate that does not exist is simply
        absent from it. The README now states the mechanism it has; this pins
        the behaviour so a future lookup widening cannot quietly honour such a
        row."""
        plan = GATE_OFF.replace("| e2e-mobile | no | no |",
                                "| e2e-desktop | no | no |\n"
                                "| e2e-native | no | no |")
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           test_plan=plan)
        result = _tests_written(root)
        assert result.returncode != 0, (
            f"a `Platform: mobile` issue was relaxed by an override naming a "
            f"gate this kit does not have:\n{result.stdout}")
        assert "is disabled in docs/test_plan.md" not in result.stdout, (
            result.stdout)


class TestRound5Findings:
    """Each row is a defect a round-5 review measured on the committed PR.
    Six of the seven were introduced BY round 5, every one of them by widening
    one half of a pair and not the other."""

    @pytest.mark.parametrize("directory", ["e2e", ".maestro", "maestro",
                                           "E2E", "apps/mobile/maestro"])
    def test_every_detected_flow_dir_is_a_runner_target(self, directory,
                                                        tmp_path):
        """`maestro` was added to `_FLOW_DIR_RE` only. `flow_roots` keys on
        `FLOW_DIRS`, so every directory round 5 newly accepted was DETECTED
        (the gate runs, and it is blocking) and then handed `maestro test e2e`
        — a directory that does not exist. Measured as a blocking FAIL, which
        is verbatim the regression `flow_roots`' own docstring claims to have
        closed."""
        root = tmp_path / "proj"
        target = root / directory
        target.mkdir(parents=True)
        (target / "chat.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")

        assert [str(f.relative_to(root))
                for f in mobile_e2e.flows_under(root)] == [
            f"{directory}/chat.yaml"]
        roots = mobile_e2e.flow_roots(root)
        assert roots == [directory], roots
        for named in roots:
            assert (root / named).is_dir(), (
                f"the runner would be pointed at {named}, which does not exist")

    @pytest.mark.parametrize("part", ["Build", "Node_Modules", "Dist",
                                      "Vendor", ".Expo", "NODE_MODULES"])
    def test_the_exclusion_vocabulary_folds_case_too(self, part, tmp_path):
        """`_FLOW_DIR_RE` became case-insensitive and `is_excluded` did not.
        The IGNORECASE was added BECAUSE macOS is case-insensitive — where
        `Build/` and `build/` are one directory — so an Xcode build output
        satisfied the blocking UI e2e rule, which is the exact case
        `EXCLUDED_PARTS` exists to close."""
        assert mobile_e2e.is_excluded(f"{part}/pkg/e2e/chat.yaml"), part
        assert not mobile_e2e.is_flow_path(f"{part}/pkg/e2e/chat.yaml"), part

        root = tmp_path / "proj"
        target = root / part / "pkg" / "e2e"
        target.mkdir(parents=True)
        (target / "chat.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")
        assert mobile_e2e.flows_under(root) == [], part

    @pytest.mark.parametrize("shape", ["directory", "file"])
    def test_a_symlink_into_an_excluded_subtree_is_not_a_flow(self, shape,
                                                              tmp_path):
        """`_within` checked containment only, and `node_modules/` is INSIDE
        the project — so with `followlinks=True` (new in round 5) a
        `e2e -> node_modules/pkg/e2e` directory link, and a
        `e2e/vendor.yaml -> ../node_modules/.../smoke.yaml` file link, both
        satisfied the blocking UI gate with a dependency's own flow.
        `_within`'s docstring asserted this was blocked; it was not."""
        root = tmp_path / "proj"
        inner = root / "node_modules" / "pkg" / "e2e"
        inner.mkdir(parents=True)
        (inner / "smoke.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")
        if shape == "directory":
            (root / "e2e").symlink_to(inner)
        else:
            (root / "e2e").mkdir()
            (root / "e2e" / "vendor.yaml").symlink_to(inner / "smoke.yaml")

        assert mobile_e2e.flows_under(root) == [], shape
        assert mobile_e2e.flow_roots(root) == [], shape

    def test_the_walk_is_bounded_and_says_when_it_stopped(self, tmp_path):
        """`followlinks=True` is unbounded without a cap. With each directory
        holding two symlinks to the next, the walk is O(2^depth): measured,
        depth 12 found 8191 aliases of ONE physical flow in 33 s, which would
        then be handed to `maestro test` as 8191 arguments. No silent caps."""
        root = tmp_path / "proj"
        (root / "e2e").mkdir(parents=True)
        current = root / "e2e"
        for index in range(12):
            nxt = current / f"d{index}"
            nxt.mkdir()
            (current / f"a{index}").symlink_to(nxt)
            (current / f"b{index}").symlink_to(nxt)
            current = nxt
        (current / "chat.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")

        # The real bound is 10 s; this injects 0.5 s so the test does not spend
        # ten seconds of wall clock proving a property that is about the SHAPE
        # of the bound, not its value.
        import time as _time  # noqa: PLC0415
        with patch.object(mobile_e2e, "_WALK_SECONDS_LIMIT", 0.5):
            started = _time.monotonic()
            found = mobile_e2e.flows_under(root)
            elapsed = _time.monotonic() - started
        assert len(found) <= 1, (
            f"one physical file must yield at most one path, not {len(found)}")
        assert elapsed < 5.0, elapsed

        # This shape hits the TIME bound, and says so. It is reported as its
        # own state, not folded into `blind`: folded there, the gate printed
        # "1 directory could not be entered … `<scan stopped after 5000
        # directories>/`" — a sentence about a directory, with a `/` appended
        # to a sentinel.
        assert "scan stopped" in mobile_e2e.scan_was_truncated(), (
            mobile_e2e.scan_was_truncated())
        _unreadable, blind = mobile_e2e.unreadable_under(root)
        assert not any("scan stopped" in entry for entry in blind), blind

    def test_an_ordinary_large_monorepo_is_NOT_cut_short(self, tmp_path):
        """The opposite direction, in the same commit. A directory COUNT was
        the wrong instrument: at 5 000 an ordinary monorepo — 26 areas x 220
        packages, no symlinks, no `node_modules` — stopped early,
        `flows_under` returned `[]` for a tree holding a real asserting flow,
        and the BLOCKING `e2e-mobile` gate reported `skip`, which is a pass."""
        root = tmp_path / "proj"
        for area in range(26):
            for package in range(40):
                (root / f"area_{area}" / f"pkg_{package}" / "src").mkdir(
                    parents=True)
        (root / "area_25" / "e2e").mkdir(parents=True)
        (root / "area_25" / "e2e" / "checkout.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Pay"\n', encoding="utf-8")

        # The record ACCUMULATES and is reset by the gate, not by each walk —
        # clearing per walk is what let the Detox walk erase the flow walk's
        # stop. A test that reads it directly declares its own boundary.
        mobile_e2e.reset_scan_state()
        found = [str(f.relative_to(root)) for f in mobile_e2e.flows_under(root)]
        assert found == ["area_25/e2e/checkout.yaml"], found
        assert mobile_e2e.scan_was_truncated() == "", (
            "an ordinary monorepo must scan to the end — a scan that stops "
            "early and finds nothing makes a blocking gate skip, which is a "
            "pass")

    def test_a_fifo_does_not_hang_the_scan(self, tmp_path):
        """`open()` on a writer-less FIFO blocks forever and never raises, so
        `except OSError` did not catch it: one `os.mkfifo`'d `e2e/pipe.yaml`
        made `flows_under` — and the blocking gate — never return, on 3.12.7
        and 3.13.6 alike. A directory cap bounds the COUNT of directories, not
        time, so no cap could have saved this."""
        import os as _os  # noqa: PLC0415
        root = tmp_path / "proj"
        (root / "e2e").mkdir(parents=True)
        _os.mkfifo(root / "e2e" / "pipe.yaml")
        (root / "e2e" / "chat.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")

        assert mobile_e2e.read_flow(root / "e2e" / "pipe.yaml")[0] == (
            "unreadable")
        found = [str(f.relative_to(root)) for f in mobile_e2e.flows_under(root)]
        assert found == ["e2e/chat.yaml"], found

    def test_two_aliases_of_one_flow_run_it_once(self, tmp_path):
        """Two flow-directory symlinks to one directory returned both names for
        a single file, so `maestro test .maestro e2e` ran it twice."""
        root = tmp_path / "proj"
        real = root / "shared"
        real.mkdir(parents=True)
        (real / "chat.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")
        (root / "e2e").symlink_to(real)
        (root / ".maestro").symlink_to(real)
        assert len(mobile_e2e.flows_under(root)) == 1
        assert len(mobile_e2e.flow_roots(root)) == 1

    @pytest.mark.parametrize("separator", ["---", "--- # the commands",
                                           "---\t# note", "---   "])
    def test_a_comment_on_the_document_separator_is_allowed(self, separator):
        """Round 5 conceded `c-b-block-header`'s trailing comment for
        `_BLOCK_SCALAR_RE` and declined the identical concession for
        `l-document-start` IN THE SAME COMMIT. With no separator matched,
        `_header` returned the whole document and the command window came out
        EMPTY: the gate reported "Maestro flow(s) with no assertion" for a flow
        whose assertions were right there."""
        text = (f'appId: com.example.app\n{separator}\n- launchApp\n'
                f'- assertVisible: "Send message"\n')
        assert mobile_e2e.is_flow(text), separator
        assert mobile_e2e.assertion_state(text) == "asserts", (
            separator, mobile_e2e._commands_only(text))

    @pytest.mark.parametrize("flow,state", [
        ('- repeat: # note: |\n    times: 2\n    commands:\n'
         '      - assertVisible: "Done"\n', "asserts"),
        ('- repeat: "a: |#x"\n- assertVisible: "Done"\n', "asserts"),
        ('- inputText: | # note\n    - assertVisible: typed\n', "none"),
    ])
    def test_a_comment_colon_does_not_open_a_block_scalar(self, flow, state):
        """The key group `\\S[^\\n]*?:` matched ANY colon, including one inside
        a trailing comment, so `- repeat: # note: |` was read as an opener and
        blanked the nested commands under it. That is the erase-a-real-
        assertion defect the comment allowance was paired with closing,
        re-opened by the allowance itself."""
        text = "appId: com.x\n---\n" + flow
        assert mobile_e2e.assertion_state(text) == state, (
            mobile_e2e._commands_only(text))

    @pytest.mark.parametrize("flow", [
        "- inputText:\n    assertVisible\n",
        '- inputText:\n    "assertVisible"\n',
        "- tapOn:\n    label: assertVisible\n",
    ])
    def test_a_bare_command_name_as_a_VALUE_is_not_an_assertion(self, flow):
        """Round 5 made the dash fully optional so an anchored item would be
        credited, and that admitted any line whose text is a bare command
        name — a plain multi-line scalar the app types, which
        `_command_lines` does not blank because a plain scalar is not a block
        scalar. The Critical's own class, through a different door."""
        text = "appId: com.x\n---\n" + flow
        assert mobile_e2e.assertion_state(text) == "none", (
            mobile_e2e._commands_only(text))

    @pytest.mark.parametrize("cell", ["`yes`", '"yes"', "`true`", "`1`",
                                      "*yes*"])
    def test_a_decorated_AFFIRMATIVE_keeps_the_gate_on(self, cell, tmp_path):
        """Round 5 stripped decoration in `verify_checkpoint` only, so
        `| e2e-mobile | `yes` | yes |` left the runner's `enabled` False (the
        gate SKIPS) while the checkpoint read it as an affirmative and RELAXED
        the e2e requirement — exit 0 on a UI issue with no e2e test. Stripping
        on one side is the asymmetry; the direction it fails in is a false
        pass, not a nag."""
        plan = GATE_OFF.replace("| e2e-mobile | no | no |",
                                f"| e2e-mobile | {cell} | yes |")
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           test_plan=plan)
        result = _tests_written(root)
        assert result.returncode != 0, (
            f"a decorated `yes` relaxed the requirement: {result.stdout}")
        assert "is disabled in docs/test_plan.md" not in result.stdout, (
            result.stdout)

    @pytest.mark.parametrize("row", ["| :--- | :--- |", "| Device | Status |",
                                     "| Pixel 7 | ok |"])
    def test_a_separator_or_prose_row_is_not_called_unreadable(self, row,
                                                               tmp_path):
        """The malformed-row report keyed on "two columns and not a separator"
        with a skip-list no alignment form matches, so a GFM separator and
        unrelated prose tables in the same section each produced "a row this
        kit cannot read and has IGNORED" — a false claim, and the sentence that
        follows it ("the gate's setting is unchanged") is about a gate that was
        never named."""
        plan = GATE_OFF + row + "\n"
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           test_plan=plan)
        result = _tests_written(root)
        assert "cannot read and has IGNORED" not in result.stdout, (
            result.stdout)

    def test_a_one_column_gate_row_is_reported(self, tmp_path):
        """`| e2e-mobile |` matched neither branch, so it was silent — the gap
        the report exists to close."""
        plan = GATE_OFF.replace("| e2e-mobile | no | no |", "| e2e-mobile |")
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           test_plan=plan)
        result = _tests_written(root)
        assert "cannot read and has IGNORED" in result.stdout, result.stdout

    def test_an_unreadable_root_is_reported_not_raised(self, tmp_path):
        """`Path.is_dir()` propagates `PermissionError` on 3.12 and 3.13, and
        round 5 left it as the only line that raises out of this blocking gate
        — inside a guard whose two branches both returned `""`, so it could not
        change the answer either. It crashed BEFORE the "could not look"
        reporting added in the same commit could run."""
        verify_gates = _load("verify_gates")
        root = tmp_path / "proj"
        root.mkdir()
        root.chmod(0o444)
        try:
            assert verify_gates._detect_mobile_framework(root) == ""
        finally:
            root.chmod(0o755)

    @pytest.mark.parametrize("directory", ["e2e", "E2E", "apps/mobile/e2e"])
    def test_detox_detection_folds_case_like_its_sibling(self, directory,
                                                         tmp_path):
        """`_detox_tests` matched `here.name != "e2e"` exactly, so the same
        monorepo was RUN for Maestro and SKIPped for Detox on the case axis —
        and a skipped blocking gate is a pass. The commit's own sentence about
        this asymmetry became untrue on the axis it added."""
        verify_gates = _load("verify_gates")
        root = tmp_path / "proj"
        target = root / directory
        target.mkdir(parents=True)
        (target / "chat.test.ts").write_text(
            "describe('x', () => { it('y', () => {}) })\n", encoding="utf-8")
        assert verify_gates._detect_mobile_framework(root) == "detox", (
            directory)


class TestRound6Findings:
    """Each row is a defect a round-6 review measured on the committed PR. All
    four Highs were introduced BY round 6, and all four by the same mistake as
    round 5: widening one half of a pair."""

    @pytest.mark.parametrize("cell", ["`e2e-mobile`", "**e2e-mobile**",
                                      "_e2e-mobile_", "'e2e-mobile'"])
    def test_a_decorated_gate_NAME_is_read(self, cell, tmp_path):
        """`_undecorate` was applied to columns 1 and 2 and not to column 0, so
        `| `e2e-mobile` | no | yes |` was stored under the key
        '`e2e-mobile`': the runner's `overrides.get("e2e-mobile")` was `{}` so
        the gate ran, the checkpoint left the requirement in force, and NOTHING
        warned. "Computed and empty" was byte-identical to "could not
        compute", on exactly the decoration conceded two columns over."""
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "docs").mkdir(parents=True)
        (project / "docs" / "test_plan.md").write_text(
            GATE_OFF.replace("| e2e-mobile | no | no |",
                             f"| {cell} | no | yes |"), encoding="utf-8")
        config = verify_gates.read_gate_config(project)
        overrides = config.get("gate_overrides") or {}
        assert "e2e-mobile" in overrides, (cell, list(overrides))
        assert overrides["e2e-mobile"]["enabled"] is False

    @pytest.mark.parametrize("part", ["Build", "Vendor", "Dist",
                                      "Node_Modules"])
    def test_the_detox_half_excludes_what_the_maestro_half_does(self, part,
                                                                tmp_path):
        """Round 6 folded `_detox_tests`'s NAME check and left its PRUNE
        unfolded, so the two halves disagreed in the opposite direction from
        the one it fixed: `Build/pkg/e2e/x.test.ts` returned
        `framework='detox'` while the Maestro half excluded it. A dependency's
        or a build output's spec flipped a blocking gate's runner and made it
        RUN `npx detox test` — and `_ensure_tool` would try
        `npm install -D detox`."""
        verify_gates = _load("verify_gates")
        root = tmp_path / "proj"
        target = root / part / "pkg" / "e2e"
        target.mkdir(parents=True)
        (target / "chat.test.ts").write_text(
            "describe('x', () => { it('y', () => {}) })\n", encoding="utf-8")
        assert verify_gates._detect_mobile_framework(root) == "", part

    def test_the_detox_half_has_containment_too(self, tmp_path):
        """`_detox_tests` called `_within` nowhere, so
        `e2e/x.test.ts -> /outside/theirs.test.ts` returned
        `framework='detox'` while the identical symlink for a `.yaml` was
        rejected. One predicate, both halves."""
        verify_gates = _load("verify_gates")
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "theirs.test.ts").write_text("describe('x', () => {})\n",
                                                encoding="utf-8")
        root = tmp_path / "proj"
        (root / "e2e").mkdir(parents=True)
        (root / "e2e" / "x.test.ts").symlink_to(outside / "theirs.test.ts")
        assert verify_gates._detect_mobile_framework(root) == ""

    def test_truncation_reaches_the_operator_when_a_flow_WAS_found(
            self, tmp_path):
        """The flag was surfaced only through `unreadable_under`, which
        `run_gate_e2e_mobile` calls only in its `not framework` branch — so a
        scan that stopped early and still found something ran a PARTIAL suite
        and reported `pass`. Measured on a 5 748-directory monorepo with one
        asserting flow in the first-enumerated area and one in the last:
        `flow_roots` returned the first alone and nothing said the other was
        never executed, with `os.scandir` order deciding which survived."""
        verify_gates = _load("verify_gates")
        root = tmp_path / "proj"
        (root / "e2e").mkdir(parents=True)
        (root / "e2e" / "chat.yaml").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")

        with patch.object(verify_gates, "_run", return_value=_mock_ok()), \
             patch.object(verify_gates, "_check_mobile_device",
                          return_value=("ios", "simulator")), \
             patch.object(verify_gates, "_ensure_tool", return_value=True), \
             patch.object(mobile_e2e, "scan_was_truncated",
                          return_value="scan stopped after 10s (9999 "
                                       "directories)"):
            result = verify_gates.run_gate_e2e_mobile(root)

        assert result.status == "warn", result
        assert "NOT RUN" in result.output, result.output
        assert "did not complete" in result.output, result.output

    @pytest.mark.parametrize("extra", [
        "\n### Timings\n\n| Gate | p95 |\n|---|---|\n| load | 1.2s |\n",
        "\n| Device | Status |\n|---|---|\n| Pixel 7 | ok |\n",
    ])
    def test_a_table_that_is_not_the_overrides_table_is_left_alone(
            self, extra, tmp_path):
        """`load`, `unit`, `api` and `integration` are ordinary English words,
        so narrowing the malformed report to `cols[0] in GATE_REGISTRY` still
        called a timings table "a row this kit cannot read and has IGNORED …
        The gate's setting is unchanged" — a false claim about a row that is
        not an override at all."""
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "docs").mkdir(parents=True)
        (project / "docs" / "test_plan.md").write_text(GATE_OFF + extra,
                                                       encoding="utf-8")
        config = verify_gates.read_gate_config(project)
        assert config.get("gate_override_malformed") == [], config

    @pytest.mark.parametrize("flow,state", [
        ('- &check\n  assertVisible: "Send"\n', "asserts"),
        ("- &sub\n  runFlow: sub.yaml\n", "delegates"),
        ('- &nav\n  tapOn: "Send"\n', "none"),
        ("- &check\n", "none"),
    ])
    def test_an_anchored_item_is_read(self, flow, state):
        """`- &check` with its command on the next line is valid YAML, and
        requiring the dash made the command invisible: `assertion_state` was
        `none` and the gate said "Maestro flow(s) with no assertion", advising
        the author to add one that is right there. Round 6 recorded that as an
        accepted loss; this repo's rule admits no licensable form of blocking
        legitimate work."""
        text = "appId: com.x\n---\n" + flow
        assert mobile_e2e.assertion_state(text) == state, (
            mobile_e2e._commands_only(text))

    def test_a_file_named_like_an_excluded_directory_is_still_a_flow(
            self, tmp_path):
        """`is_excluded(rel + "/x")` tested `parts[:-1]` of
        `[…dirs…, basename, "x"]`, so the resolved file's OWN NAME was checked
        as if it were a directory — a file literally named `vendor` holding a
        real flow was refused, while `is_flow_path("e2e/vendor.yaml")` says
        True. The two predicates disagreed about whether a basename counts."""
        root = tmp_path / "proj"
        (root / "e2e").mkdir(parents=True)
        (root / "vendor").write_text(
            'appId: com.x\n---\n- assertVisible: "Send"\n', encoding="utf-8")
        (root / "e2e" / "chat.yaml").symlink_to(root / "vendor")
        assert mobile_e2e._within(root, "e2e/chat.yaml") is True
        assert [str(f.relative_to(root))
                for f in mobile_e2e.flows_under(root)] == ["e2e/chat.yaml"]


class TestTheFinalRoundBarViolations:
    """The three findings the final review classified as crossing the bar:
    licensing a false pass, or blocking legitimate work."""

    def test_another_table_in_the_gates_section_is_not_an_override_table(
            self, tmp_path):
        """CRITICAL. The previous commit scoped the malformed REPORT to the
        overrides table and left the override PARSE unscoped — one branch
        below the one it fixed. A `### Gate timings` table carrying
        `| e2e-mobile | 190s | 240s |` set `enabled=False` for `e2e-mobile`
        AND `unit`, with no malformed report, on a project whose Gate
        Overrides table says `yes` for both: the blocking gate skipped and the
        checkpoint relaxed the e2e requirement, so a UI issue with no e2e test
        exited 0 against exit 1 for the byte-identical project without the
        table."""
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "docs").mkdir(parents=True)
        (project / "docs" / "test_plan.md").write_text(
            "# Test Plan\n\n## Verify Gates Configuration\n\n"
            "### Gate Overrides\n\n"
            "| Gate | Enabled | Blocking |\n|---|---|---|\n"
            "| unit | yes | yes |\n| e2e-mobile | yes | yes |\n\n"
            "### Gate timings\n\n"
            "| Gate | p95 | p99 |\n|---|---|---|\n"
            "| unit | 4s | 7s |\n| e2e-mobile | 190s | 240s |\n",
            encoding="utf-8")
        overrides = (verify_gates.read_gate_config(project)
                     .get("gate_overrides") or {})
        assert overrides["e2e-mobile"]["enabled"] is True, overrides
        assert overrides["unit"]["enabled"] is True, overrides

    def test_the_overrides_table_is_found_whatever_its_position(self,
                                                                tmp_path):
        """The opposite direction, in the SAME commit. Scoping to "the
        section's first table" was the first attempt and was wrong the other
        way: a gates section opening with a `### Devices` table had its real
        `### Gate Overrides` rows ignored entirely, so a gate the author
        DISABLED ran anyway and the checkpoint kept the e2e requirement —
        blocking work the author had exempted. The scope is keyed on the
        heading, which is the only rule that holds both ways."""
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "docs").mkdir(parents=True)
        (project / "docs" / "test_plan.md").write_text(
            "# Test Plan\n\n## Verify Gates Configuration\n\n"
            "### Devices\n\n| Device | OS |\n|---|---|\n| Pixel 7 | 14 |\n\n"
            "### Gate Overrides\n\n"
            "| Gate | Enabled | Blocking |\n|---|---|---|\n"
            "| e2e-mobile | no | yes |\n", encoding="utf-8")
        overrides = (verify_gates.read_gate_config(project)
                     .get("gate_overrides") or {})
        assert overrides.get("e2e-mobile", {}).get("enabled") is False, (
            overrides)

    def test_a_plan_with_no_overrides_heading_still_parses(self, tmp_path):
        """An older `test_plan.md` whose table carries no heading must keep
        working — scoping must not become a new refusal."""
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "docs").mkdir(parents=True)
        (project / "docs" / "test_plan.md").write_text(
            "# Test Plan\n\n## Verify Gates Configuration\n\n"
            "| Gate | Enabled | Blocking |\n|---|---|---|\n"
            "| e2e-mobile | no | yes |\n", encoding="utf-8")
        overrides = (verify_gates.read_gate_config(project)
                     .get("gate_overrides") or {})
        assert overrides.get("e2e-mobile", {}).get("enabled") is False, (
            overrides)

    @pytest.mark.parametrize("status", ["skip", "warn", "fail"])
    def test_a_gates_qualifier_reaches_the_operator(self, status, capsys):
        """Every qualifier this PR added was computed and then DROPPED: the
        kit's only consumer of `run_applicable_gates` printed `r.output` on
        `fail` alone, so "the scan did NOT complete", "N directories could not
        be entered", "flow-shaped file(s) that could not be read" and
        "NOT RUN: … only the flows found before it stopped" were all
        invisible. A truncated partial run and a genuinely testless project
        produced byte-identical operator output and both returned True."""
        verify_checkpoint = _load("verify_checkpoint")
        verify_gates = _load("verify_gates")
        result = verify_gates.GateResult(
            gate="e2e-mobile", status=status, blocking=True,
            output="No mobile test files found — the scan did NOT complete "
                   "(scan stopped after 10s), so this is not a statement that "
                   "the project has no mobile test",
            duration_s=1.0)
        # `_run_verify_gates` does a LOCAL `import verify_gates`, so the
        # module object in `sys.modules` is what it will pick up — patching an
        # attribute on `verify_checkpoint` would find nothing.
        with patch.object(verify_gates, "run_applicable_gates",
                          return_value=[result]):
            verify_checkpoint._run_verify_gates(".", blocking=False)
        printed = capsys.readouterr().out
        assert "did NOT complete" in printed, printed

    @pytest.mark.parametrize("layout", [
        "e2e/chat.test.ts",
        "e2e/tests/chat.test.ts",
        "apps/mobile/e2e/specs/chat.test.ts",
    ])
    def test_every_ordinary_detox_layout_is_detected(self, layout, tmp_path):
        """`here.name.lower() != "e2e"` matched only an IMMEDIATE parent, so
        `e2e/tests/` and `e2e/specs/` — which Detox's own jest `testMatch` of
        `e2e/**/*.test.js` covers — returned `framework=''`: the BLOCKING gate
        reported "No mobile test files found" and skipped, which is a pass,
        while the checkpoint still counted the spec so nothing noticed the
        suite never ran."""
        verify_gates = _load("verify_gates")
        root = tmp_path / "proj"
        target = root / layout
        target.parent.mkdir(parents=True)
        target.write_text("describe('x', () => { it('y', () => {}) })\n",
                          encoding="utf-8")
        assert verify_gates._detect_mobile_framework(root) == "detox", layout

    def test_a_symlinked_e2e_directory_is_detected_for_detox_too(self,
                                                                 tmp_path):
        """`followlinks=True` was added to the Maestro walk for exactly this
        shape and not to its sibling."""
        verify_gates = _load("verify_gates")
        root = tmp_path / "proj"
        (root / "shared").mkdir(parents=True)
        (root / "shared" / "chat.test.ts").write_text(
            "describe('x', () => { it('y', () => {}) })\n", encoding="utf-8")
        (root / "e2e").symlink_to(root / "shared")
        assert verify_gates._detect_mobile_framework(root) == "detox"


class TestTheReleaseBlockers:
    """Findings the 0.12.0 release-readiness review classified as crossing the
    bar. Three of the five are in this file's subject."""

    def test_the_kits_own_template_does_not_fail_a_scaffolded_project(
            self, tmp_path):
        """`templates/test_plan.md` ships `| integration | yes | yes |` (this
        release flipped it from `[yes/no]`, which `read_gate_config` read as
        DISABLED), and `run_gate_integration`'s no-subject branch tested for
        "no tests ran" — the `-q` RUN summary. `--collect-only` prints
        `no tests collected (N deselected)` and exits 5, so the branch could
        not fire, control fell to the real run, and the BLOCKING gate reported
        `fail` for a project that simply has no integration tests. Measured out
        of the box, the kit's template made a project WORSE than having no test
        plan at all."""
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "tests").mkdir(parents=True)
        (project / "pyproject.toml").write_text(
            '[project]\nname="app"\nversion="0.1"\n', encoding="utf-8")
        (project / "tests" / "test_unit.py").write_text(
            "def test_u():\n    assert True\n", encoding="utf-8")

        result = verify_gates.run_gate_integration(project)
        assert result.status == "skip", (
            f"a project with no integration tests must SKIP, not {result.status}: "
            f"{result.output!r}")
        assert "No integration tests found" in result.output

    def test_an_integration_suite_still_runs(self, tmp_path):
        """The opposite direction, in the same commit: exit 5 is pytest's
        no-tests-collected code, and a project that HAS the tests must not be
        read as having none."""
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "tests").mkdir(parents=True)
        (project / "pyproject.toml").write_text(
            '[project]\nname="app"\nversion="0.1"\n\n'
            '[tool.pytest.ini_options]\nmarkers=["integration"]\n',
            encoding="utf-8")
        (project / "tests" / "test_i.py").write_text(
            "import pytest\n\n\n@pytest.mark.integration\ndef test_i():\n"
            "    assert True\n", encoding="utf-8")
        assert verify_gates.run_gate_integration(project).status == "pass"

    @pytest.mark.parametrize("key", ["mobile_build_cmd", "mobile_detox_config",
                                     "mobile_test_framework"])
    def test_the_templates_placeholders_are_not_read_as_settings(self, key,
                                                                 tmp_path):
        """The extraction patterns take everything after the label, so the
        kit's own `- Mobile build command: [e.g., \\`npx detox build -c
        ios.sim.debug\\` — skip if omitted]` was read as a VALUE and then
        EXECUTED: `_run(['[e.g.,', '\\`npx', 'detox', ...])` exited 127 and
        `e2e-mobile` returned a blocking `fail` — a Detox build command, for a
        Maestro project, whose suite then never ran. Because the same template
        ships `| e2e-mobile | yes | no |`, the checkpoint PASSED while the
        suite never executed."""
        import shutil  # noqa: PLC0415
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "docs").mkdir(parents=True)
        shutil.copy(KIT_ROOT / "templates" / "test_plan.md",
                    project / "docs" / "test_plan.md")
        config = verify_gates.read_gate_config(project)
        value = config.get(key, "")
        assert "e.g." not in value and not value.startswith("["), (
            f"{key} was read as {value!r} — the template's placeholder")
        assert any(key in entry
                   for entry in config.get("unfilled_placeholders") or []), (
            f"{key} was dropped without saying so: "
            f"{config.get('unfilled_placeholders')}")

    def test_a_real_build_command_is_still_honoured(self, tmp_path):
        """The guard must not swallow a filled-in plan."""
        import shutil  # noqa: PLC0415
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "docs").mkdir(parents=True)
        plan = project / "docs" / "test_plan.md"
        shutil.copy(KIT_ROOT / "templates" / "test_plan.md", plan)
        plan.write_text(plan.read_text(encoding="utf-8").replace(
            "- Mobile build command: [e.g., `npx detox build -c "
            "ios.sim.debug` — skip if omitted]",
            "- Mobile build command: `npm run build:ios`"), encoding="utf-8")
        assert verify_gates.read_gate_config(project)["mobile_build_cmd"] == (
            "npm run build:ios")

    def test_the_detox_walk_shares_the_flow_walk_s_bound(self, tmp_path):
        """`_detox_tests` copied `followlinks=True`, the ancestor cycle guard
        and the folded exclusion vocabulary and copied NEITHER bound, so a
        blocking gate's bounded flow walk handed off to an unbounded sibling on
        the same tree: measured on the fan-out the bounds exist for,
        `flows_under` stopped at 10.0 s while this took 24.6 s at 10 levels,
        265.9 s at 12 and did not return at 14."""
        import time as _time  # noqa: PLC0415
        verify_gates = _load("verify_gates")
        root = tmp_path / "proj"
        (root / "e2e").mkdir(parents=True)
        current = root / "e2e"
        for index in range(12):
            nxt = current / f"d{index}"
            nxt.mkdir()
            (current / f"a{index}").symlink_to(nxt)
            (current / f"b{index}").symlink_to(nxt)
            current = nxt
        (current / "chat.test.ts").write_text(
            "describe('x', () => { it('y', () => {}) })\n", encoding="utf-8")

        with patch.object(mobile_e2e, "_WALK_SECONDS_LIMIT", 0.5):
            started = _time.monotonic()
            verify_gates._detox_tests(root)
            elapsed = _time.monotonic() - started
        assert elapsed < 5.0, (
            f"the Detox walk is not bounded: {elapsed:.1f}s")

    def test_a_disabled_gate_relaxes_even_when_a_flow_is_present(self,
                                                                tmp_path):
        """The relaxation `_e2e_gate_disabled` exists for sat BELOW the
        launch-only refusal, so a navigation-helper flow defeated it: measured
        with `| e2e-mobile | no | yes |`, a `UI: true` `Platform: mobile` issue
        carrying a real passing test AND an `e2e/open_chat.yaml` exited 1 with
        "Maestro flow(s) with no assertion", while the byte-identical branch
        with the flow DELETED exited 0. The refusal told the author to assert
        in a gate that will never run."""
        root, _ = _project(
            tmp_path,
            {"tests/test_toast.py": (
                "def test_send_message_control_appears():\n"
                "    assert 'Send message'\n\n"
                "def test_message_list_renders():\n"
                "    assert 'message list'\n"),
             "e2e/open_chat.yaml": "appId: com.x\n---\n- launchApp\n"},
            test_plan=GATE_OFF)
        result = _tests_written(root)
        assert result.returncode == 0, (
            f"a navigation-helper flow defeated the disabled-gate "
            f"relaxation:\n{result.stdout}")
        assert "is disabled in docs/test_plan.md" in result.stdout, (
            result.stdout)


class TestTheSecondReleaseReview:
    """The three findings the second release review measured. All three were
    introduced by the commit that closed the FIRST review's five."""

    @pytest.mark.parametrize("case,want", [
        ("none", "skip"),      # no integration tests at all
        ("present", "pass"),   # they exist and pass
        ("broken", "fail"),    # the integration module fails to IMPORT
        ("other-broken", "fail"),  # a NON-integration module errors
    ])
    def test_a_collection_error_is_not_read_as_no_subject(self, case, want,
                                                          tmp_path):
        """The no-subject predicate ORed `returncode == 5` with two UNGATED
        substring tests, and pytest prints `no tests collected (1 deselected),
        1 error` at rc **2** when the only integration-marked module fails to
        import — so a project whose integration suite is BROKEN was reported
        `skip` on a blocking gate, which is a pass. The commit that added those
        substrings said in its own message that exit 2 is "deliberately NOT
        read as 'no subject' … this branch must not reproduce it", and then
        reproduced it. Exit 5 is pytest's documented NO_TESTS_COLLECTED and
        cannot coexist with an error."""
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "tests").mkdir(parents=True)
        (project / "pyproject.toml").write_text(
            '[project]\nname="x"\nversion="0.1"\n\n'
            '[tool.pytest.ini_options]\nmarkers=["integration: marks"]\n',
            encoding="utf-8")
        (project / "tests" / "test_u.py").write_text(
            "def test_u():\n    assert True\n", encoding="utf-8")
        integration = ("import pytest\n\n\n@pytest.mark.integration\n"
                       "def test_i():\n    assert True\n")
        if case == "present":
            (project / "tests" / "test_i.py").write_text(integration,
                                                         encoding="utf-8")
        elif case == "broken":
            (project / "tests" / "test_i.py").write_text(
                "import pytest\nimport nonexistent_module_xyz\n\n\n"
                "@pytest.mark.integration\ndef test_i():\n    assert True\n",
                encoding="utf-8")
        elif case == "other-broken":
            (project / "tests" / "test_i.py").write_text(integration,
                                                         encoding="utf-8")
            (project / "tests" / "test_b.py").write_text(
                "import nonexistent_module_xyz\n", encoding="utf-8")

        result = verify_gates.run_gate_integration(project)
        assert result.status == want, (case, result.status, result.output[:200])

    def test_a_project_with_no_python_is_not_asked_about_pytest(self,
                                                                tmp_path):
        """`templates/test_plan.md`'s own unfilled `- Detected platform: web |
        mobile | API-only | web + mobile` is tokenised by `detect_platforms`
        into `{api, mobile, web}`, so `integration` is selected for every
        project that copies the template — including a JS/Expo one. On a host
        whose ambient `python3` lacks pytest that was `fail blocking=True ::
        No module named pytest`. A project with no Python marker cannot have
        `pytest -m integration` tests, so the question is not about it."""
        import json  # noqa: PLC0415
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "src").mkdir(parents=True)
        (project / "package.json").write_text(
            json.dumps({"name": "a", "dependencies": {"react": "18"}}),
            encoding="utf-8")
        (project / "src" / "app.ts").write_text("export const x = 1\n",
                                                encoding="utf-8")
        # The guard is keyed on pytest being unrunnable, not on the project's
        # layout — a layout heuristic skipped four projects whose integration
        # suite pytest collects fine. Here pytest genuinely cannot run.
        with patch.object(verify_gates, "_run", return_value=type("R", (), {
                "returncode": 1, "stdout": "",
                "stderr": "/usr/bin/python3: No module named pytest"})()):
            result = verify_gates.run_gate_integration(project)
        assert result.status == "skip", result
        assert "could not be run" in result.output, result.output
        assert result.interpreter, (
            "a skip with no provenance leaves a reader unable to tell "
            "'nothing ran' from 'this interpreter collected nothing'")

    @pytest.mark.parametrize("key", [
        "server_start_cmd", "server_health_url", "mobile_build_cmd",
        "mobile_detox_config", "mobile_test_framework",
    ])
    def test_every_extracted_setting_rejects_a_placeholder(self, key,
                                                           tmp_path):
        """The guard was applied to the three `mobile_*` fields by hand and
        left `server_start_cmd` and `server_health_url` out — the two that
        reach `gate_server.sh`, which runs `eval "$START_CMD"`. Measured on the
        verbatim template: both were truthy, so `run_gate_api` and
        `run_gate_e2e_web` took the `_run_with_server` branch and handed
        `[e.g., \\`npm run dev\\` or \\`uvicorn main:app\\`]` to that eval, where
        COMMAND SUBSTITUTION executed the backticked contents, the test command
        never ran, and the gate returned a blocking `fail`. Strictly worse than
        the `_run(argv)` case the guard was written for, in the same file."""
        import shutil  # noqa: PLC0415
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "docs").mkdir(parents=True)
        shutil.copy(KIT_ROOT / "templates" / "test_plan.md",
                    project / "docs" / "test_plan.md")
        config = verify_gates.read_gate_config(project)
        assert not config.get(key) or "e.g." not in config[key], (
            f"{key} was read as {config.get(key)!r}")
        assert any(entry.startswith(f"{key}=")
                   for entry in config.get("unfilled_placeholders") or []), (
            f"{key} was dropped without saying so: "
            f"{config.get('unfilled_placeholders')}")

    def test_the_shipped_template_never_reaches_the_server_eval(self,
                                                                tmp_path):
        """The consequence, asserted at the branch that would take it."""
        import json  # noqa: PLC0415
        import shutil  # noqa: PLC0415
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "docs").mkdir(parents=True)
        (project / "tests" / "e2e").mkdir(parents=True)
        shutil.copy(KIT_ROOT / "templates" / "test_plan.md",
                    project / "docs" / "test_plan.md")
        (project / "package.json").write_text(
            json.dumps({"name": "a",
                        "devDependencies": {"@playwright/test": "1"}}),
            encoding="utf-8")
        (project / "tests" / "e2e" / "a.spec.ts").write_text(
            "test('x', async () => {})\n", encoding="utf-8")
        config = verify_gates.read_gate_config(project)
        assert not (config.get("server_start_cmd")
                    and config.get("server_health_url")), (
            "the shipped template still takes the _run_with_server branch")

    def test_a_filled_server_command_is_still_honoured(self, tmp_path):
        """The guard must not swallow a filled-in plan."""
        import shutil  # noqa: PLC0415
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "docs").mkdir(parents=True)
        plan = project / "docs" / "test_plan.md"
        shutil.copy(KIT_ROOT / "templates" / "test_plan.md", plan)
        plan.write_text(plan.read_text(encoding="utf-8")
                        .replace("- Server start command: [e.g., `npm run dev`"
                                 " or `uvicorn main:app`]",
                                 "- Server start command: `npm run dev`")
                        .replace("- Server health URL: [e.g., "
                                 "`http://localhost:3000/health`]",
                                 "- Server health URL: "
                                 "`http://localhost:3000/health`"),
                        encoding="utf-8")
        config = verify_gates.read_gate_config(project)
        assert config["server_start_cmd"] == "npm run dev"
        assert config["server_health_url"] == "http://localhost:3000/health"

    def test_one_bound_is_consumed_by_both_walks(self, tmp_path):
        """`bounded_walk` was a SECOND implementation: `_walk_flows` kept its
        own copy while `_detox_tests` consumed the exported one, so "both
        halves use it" was false and the two could drift exactly as the halves
        this module exists to unify once did. `bounded_walk` also stopped
        without touching `_SCAN_TRUNCATED`, so a `_detox_tests` truncation was
        invisible to `scan_was_truncated()` — and an empty Detox list makes
        `_detect_mobile_framework` return `''`, which makes the BLOCKING gate
        `skip`, which is a pass."""
        import ast as _ast  # noqa: PLC0415
        source = (KIT_ROOT / "scripts" / "mobile_e2e.py").read_text(
            encoding="utf-8")
        walk = next(node for node in _ast.walk(_ast.parse(source))
                    if isinstance(node, _ast.FunctionDef)
                    and node.name == "_walk_flows")
        body = _ast.dump(walk)
        assert "bounded_walk" in body, (
            "_walk_flows carries its own copy of the bound again")
        assert "_WALK_DIR_LIMIT" not in body and "_WALK_SECONDS_LIMIT" not in body

        verify_gates = _load("verify_gates")
        root = tmp_path / "proj"
        (root / "e2e").mkdir(parents=True)
        current = root / "e2e"
        for index in range(6):
            nxt = current / f"d{index}"
            nxt.mkdir()
            (current / f"a{index}").symlink_to(nxt)
            (current / f"b{index}").symlink_to(nxt)
            current = nxt
        (current / "chat.test.ts").write_text("describe('x', () => {})\n",
                                              encoding="utf-8")
        with patch.object(mobile_e2e, "_WALK_DIR_LIMIT", 3):
            verify_gates._detox_tests(root)
        assert "scan stopped" in mobile_e2e.scan_was_truncated(), (
            "a Detox-walk truncation is invisible to scan_was_truncated(), so "
            "the gate's 'scan did NOT complete' qualifier never fires")

    @pytest.mark.parametrize("layout,want", [
        ({"setup.py": "from setuptools import setup\nsetup()\n",
          "test/test_api.py": "PASS"}, "pass"),
        ({"requirements.txt": "requests\n",
          "integration/test_api.py": "PASS"}, "pass"),
        ({"setup.cfg": "[metadata]\nname=x\n",
          "src/pkg/tests/test_api.py": "PASS"}, "pass"),
        ({"setup.py": "from setuptools import setup\nsetup()\n",
          "test/test_i.py": "FAIL"}, "fail"),
    ])
    def test_a_layout_heuristic_does_not_decide_whether_tests_exist(
            self, layout, want, tmp_path):
        """The no-Python guard used `pyproject.toml` / `tests/` / `test_*.py`
        as a proxy for has-tests. Those are BUILD-SYSTEM markers. Measured,
        four projects whose integration suite pytest finds and collects
        (`rc 0, 1 test collected`) were declared "No Python project detected"
        and the BLOCKING gate returned `skip`, which is a pass — including a
        project whose integration suite FAILS. pytest answers correctly for
        all four; the guess did not. The guard now keys on pytest being
        unrunnable, which is the symptom it was written for."""
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        project.mkdir()
        (project / "pytest.ini").write_text(
            "[pytest]\nmarkers =\n    integration: marks\n", encoding="utf-8")
        body = {"PASS": "import pytest\n\n\n@pytest.mark.integration\n"
                        "def test_i():\n    assert True\n",
                "FAIL": "import pytest\n\n\n@pytest.mark.integration\n"
                        "def test_i():\n    assert False\n"}
        for rel, kind in layout.items():
            target = project / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body.get(kind, kind), encoding="utf-8")
        result = verify_gates.run_gate_integration(project)
        assert result.status == want, (layout, result.status,
                                       result.output[:160])

    def test_pytest_being_unrunnable_is_not_a_verdict_about_the_project(
            self, tmp_path):
        """The direction the guard exists for: a JS/Expo project reaches this
        gate because the template's own unfilled `Detected platform:` line is
        tokenised into `{api, mobile, web}`, and on a host without a global
        pytest the collect came back `No module named pytest` — rc 1, matching
        no branch — so the gate FAILed."""
        import json  # noqa: PLC0415
        verify_gates = _load("verify_gates")
        project = tmp_path / "proj"
        (project / "src").mkdir(parents=True)
        (project / "package.json").write_text(
            json.dumps({"name": "a", "dependencies": {"react": "18"}}),
            encoding="utf-8")
        (project / "src" / "app.ts").write_text("export const x = 1\n",
                                                encoding="utf-8")
        with patch.object(verify_gates, "_run", return_value=type("R", (), {
                "returncode": 1, "stdout": "",
                "stderr": "/usr/bin/python3: No module named pytest"})()):
            result = verify_gates.run_gate_integration(project)
        assert result.status == "skip", result
        assert "could not be run" in result.output, result.output
        assert result.interpreter, "the skip must carry its provenance"

    def test_a_second_walk_does_not_erase_the_first_s_truncation(self,
                                                                 tmp_path):
        """`bounded_walk` cleared `_SCAN_TRUNCATED` on entry, and
        `_detect_mobile_framework` runs `flows_under` then `_detox_tests` on
        the same tree — so the second walk erased the first's record before the
        gate read it. Measured with `read_flow` slowed and the bound lowered:
        walk A recorded a stop and walk B reset it to `""`, so on the detox
        path a truncated FLOW scan raised no `warn` at all."""
        import time as _time  # noqa: PLC0415
        verify_gates = _load("verify_gates")
        root = tmp_path / "proj"
        for index in range(40):
            target = root / f"pkg{index}" / "e2e"
            target.mkdir(parents=True)
            (target / "f.yaml").write_text(
                'appId: com.x\n---\n- assertVisible: "Send"\n',
                encoding="utf-8")
        (root / "e2e").mkdir()
        (root / "e2e" / "chat.test.ts").write_text(
            "describe('x', () => {})\n", encoding="utf-8")

        real_read = mobile_e2e.read_flow
        mobile_e2e.reset_scan_state()
        with patch.object(mobile_e2e, "read_flow",
                          side_effect=lambda q: (_time.sleep(0.02),
                                                 real_read(q))[1]), \
             patch.object(mobile_e2e, "_WALK_SECONDS_LIMIT", 0.1):
            mobile_e2e.flows_under(root)
            first = mobile_e2e.scan_was_truncated()
            verify_gates._detox_tests(root)
            second = mobile_e2e.scan_was_truncated()
        assert first, "the flow walk did not stop early — re-tune the fixture"
        assert second == first, (
            f"the Detox walk erased the flow walk's record: {first!r} -> "
            f"{second!r}")
