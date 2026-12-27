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
        ("  appId: com.x\n", False),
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
        # A comment or a nested occurrence is not a top-level command.
        ("appId: x\n---\n# assertVisible is what we should add\n", "none"),
        ("appId: x\n---\n- repeat:\n    - assertVisible: x\n", "none"),
    ])
    def test_the_assertion_state(self, text, expected):
        assert mobile_e2e.assertion_state(text) == expected

    def test_strip_commands_removes_the_vocabulary_and_nothing_else(self):
        stripped = mobile_e2e.strip_commands(FLOW)
        assert "assertVisible" not in stripped
        assert "launchApp" not in stripped
        assert "Send message" in stripped, (
            "stripping must not eat the flow's own content — that content is "
            "the only real AC evidence a flow carries")

    @pytest.mark.parametrize("word", ["scroll", "swipe", "back", "repeat",
                                      "travel"])
    def test_a_plain_command_word_survives_stripping(self, word):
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

    def test_a_passing_flow_is_listed_under_e2e(self, tmp_path):
        root, _ = _project(tmp_path, {"e2e/chat.yaml": FLOW})
        result = _tests_written(root)
        assert result.returncode == 0, result.stdout
        assert "e2e: e2e/chat.yaml" in result.stdout, result.stdout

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
    ENABLED_CELLS = [
        ("explicit no", "no", 0),
        ("explicit false", "false", 0),
        ("explicit off", "off", 0),
        ("empty", "", 1),
        ("garbage", "maybe", 1),
        ("TBD", "TBD", 1),
        ("explicit yes", "yes", 1),
        ("explicit true", "true", 1),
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

    def test_an_unrecognised_cell_says_so(self, tmp_path):
        """Failing closed SILENTLY is how the stray row went unnoticed."""
        plan = GATE_OFF.replace("| e2e-mobile | no | no |",
                                "| e2e-mobile | maybe | no |")
        root, _ = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                           test_plan=plan)
        out = _tests_written(root).stdout
        assert "neither an explicit yes nor an explicit no" in out, out
        assert "Write `no` to disable it" in out, out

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
        assert "no e2e gate exists" in result.stdout, result.stdout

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
        assert "Set that field if it should" not in result.stdout, (
            f"the engine still advises relabelling the platform: "
            f"{result.stdout}")
        assert "Platform: desktop" in result.stdout, (
            f"the refusal must still say which platform it read: "
            f"{result.stdout}")

    def test_relabelling_the_platform_no_longer_rescues_that_branch(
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
