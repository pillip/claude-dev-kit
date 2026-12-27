"""ISSUE-146 / SPEC-146 — Maestro flows count, and the two callers share one rule.

`implement/tests-written` is BLOCKING. Measured 2026-12-27 against a real git
worktree on an Expo-shaped project:

    e2e/chat.yaml with `- assertVisible: "Send"`
      -> FAIL: no test files were created or modified.
    e2e/chat.test.ts with only `expect(true).toBe(true)`
      -> PASS: 1 test file(s) with real assertions

The checkpoint's own failure message recommended `Mobile: e2e/*.yaml`, which its
selector (`_TEST_NAME_RE`, no yaml pattern) rejected. A blocking control that
refuses the right artefact and accepts a hollow one teaches the agent to write
the hollow one.

What is pinned here:

* the accept/reject matrix, run through the real CLI against a real worktree —
  not through a mocked helper, because the defect lived in which files reached
  the helper at all;
* that `verify_checkpoint` and `verify_gates` both reach `scripts/mobile_e2e.py`
  — asserted by spying on the module, since "a shared helper exists" is
  satisfied by a helper neither caller uses;
* every form the failure message names, fed back as a branch change;
* both directions of SPEC-146's Option B: the gate-off WARN does not block, and
  every uncertain case still does.
"""

from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

KIT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = KIT_ROOT / "scripts"
ENV = {k: v for k, v in os.environ.items() if k != "NODE_OPTIONS"}

sys.path.insert(0, str(SCRIPTS))


def _load(name: str):
    """The module `scripts/` provides, imported ONCE per session.

    The first version of this helper built a fresh module with
    `spec_from_file_location` and wrote it into `sys.modules[name]` on every
    call. That clobbered the `verify_gates` object other test files had already
    imported, so `patch.object(vg, "run_applicable_gates")` in
    `tests/test_verify_checkpoint.py` patched one module while
    `verify_checkpoint` imported another — and a real gate ran under the mock.
    Measured: `test_blocking_returns_false_on_gate_failure` failed with
    `GATE SKIP: load` in its captured output whenever this file was collected
    first. Order-dependent breakage of a sibling file is the flaky-test class
    this project forbids, so this is a CONSUMER of the import cache now, not a
    writer to it. `SCRIPTS` is already on `sys.path` above.
    """
    if name in sys.modules:
        return sys.modules[name]
    return importlib.import_module(name)


mobile_e2e = _load("mobile_e2e")

MAESTRO = 'appId: com.example.app\n---\n- launchApp\n- assertVisible: "Send"\n'
LAUNCH_ONLY = "appId: com.example.app\n---\n- launchApp\n- tapOn: \"Send\"\n"
SPEC_TS = ("import { test, expect } from '@playwright/test';\n"
           "test('chat', async ({ page }) => {\n"
           "  await page.goto('/chat');\n"
           "  await expect(page.getByText('Send')).toBeVisible();\n"
           "});\n")
DETOX_TS = ("describe('chat', () => {\n"
            "  it('shows send', async () => {\n"
            "    await expect(element(by.text('Send'))).toBeVisible();\n"
            "  });\n});\n")


def _project(tmp_path: Path, files: dict[str, str], *, ui: str = "true",
             platform: str = "mobile", test_plan: str | None = None) -> Path:
    """A repo with a real worktree whose path carries the issue id.

    `_find_worktree_path` resolves the branch's files through
    `git worktree list`, so a plain branch in the repo root is invisible to the
    checkpoint — a fixture that skipped this reported "no worktree found" and
    would have passed any assertion about failure.
    """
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
        # Both AC lines are anchored on "visible", which every fixture below
        # contains in some spelling (`assertVisible`, `toBeVisible`).
        # `_check_ac_test_coverage` keyword-matches AC text against test
        # CONTENT, so an AC naming `launchApp` is uncovered by a Detox test and
        # the parametrised row fails for a reason that has nothing to do with
        # what it is testing.
        "#### Acceptance Criteria (DoD)\n"
        "- [ ] Given the chat screen, when it opens, then Send is visible\n"
        "- [ ] Given the chat screen, when it settles, then Send stays visible\n",
        encoding="utf-8")
    (root / "package.json").write_text('{"name":"app","version":"1.0.0"}\n',
                                       encoding="utf-8")
    if test_plan is not None:
        (root / "docs").mkdir(exist_ok=True)
        (root / "docs" / "test_plan.md").write_text(test_plan,
                                                    encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=str(root), check=True,
                   capture_output=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=str(root), check=True,
                   capture_output=True)

    wt = root / ".worktrees" / "issue-ISSUE-001-chat"
    subprocess.run(["git", "worktree", "add", "-q", str(wt), "-b",
                    "issue/ISSUE-001-chat"], cwd=str(root), check=True,
                   capture_output=True)
    for rel, body in files.items():
        path = wt / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=str(wt), check=True,
                   capture_output=True)
    subprocess.run(["git", "commit", "-qm", "work"], cwd=str(wt), check=True,
                   capture_output=True)
    return root


def _tests_written(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "verify_checkpoint.py"),
         "--skill", "implement", "--phase", "tests-written",
         "--issue", "ISSUE-001"],
        cwd=str(root), capture_output=True, text=True, env=ENV)


#: `read_gate_config` requires THREE columns (`len(cols) >= 3`) — a two-column
#: table parses to no overrides at all, so a fixture with one would have proved
#: the opposite of what it claims while looking correct.
GATE_OFF = """# Test Plan

## Verify Gates Configuration

### Gate Overrides

| Gate | Enabled | Blocking |
|------|---------|----------|
| e2e-mobile | no | no |
"""


class TestWhatTestsWrittenAccepts:
    #: (label, branch files, platform, expected exit 0?)
    MATRIX = [
        ("a flow with an assertion", {"e2e/chat.yaml": MAESTRO}, "mobile",
         True),
        ("a flow under .maestro/", {".maestro/chat.yaml": MAESTRO}, "mobile",
         True),
        ("a nested flow", {"e2e/flows/chat.yml": MAESTRO}, "mobile", True),
        ("a launch-only flow", {"e2e/chat.yaml": LAUNCH_ONLY}, "mobile", False),
        ("a Detox test", {"e2e/chat.test.ts": DETOX_TS}, "mobile", True),
        # A flow is NOT a web issue's e2e test: the platform gate is at the call
        # site, so widening the oracle cannot widen the web rule.
        ("a flow on a web issue", {"e2e/chat.yaml": MAESTRO}, "web", False),
        ("a Playwright spec on a web issue",
         {"tests/e2e/chat.spec.ts": SPEC_TS}, "web", True),
    ]

    @pytest.mark.parametrize("label,files,platform,should_pass", MATRIX)
    def test_the_accept_matrix(self, tmp_path, label, files, platform,
                               should_pass):
        root = _project(tmp_path, files, platform=platform)
        result = _tests_written(root)
        passed = result.returncode == 0
        assert passed == should_pass, (
            f"{label} on Platform: {platform} -> "
            f"{'PASS' if passed else 'FAIL'}, expected "
            f"{'PASS' if should_pass else 'FAIL'}\n{result.stdout}"
            f"{result.stderr}")

    def test_a_passing_flow_is_listed_under_e2e(self, tmp_path):
        """AC: it passes AND lists the flow — a pass that does not name what
        satisfied it cannot be distinguished from a pass on something else."""
        root = _project(tmp_path, {"e2e/chat.yaml": MAESTRO})
        result = _tests_written(root)
        assert result.returncode == 0, result.stdout
        assert "e2e: e2e/chat.yaml" in result.stdout, result.stdout

    def test_a_launch_only_flow_is_named_as_having_no_assertion(self,
                                                                tmp_path):
        root = _project(tmp_path, {"e2e/chat.yaml": LAUNCH_ONLY})
        result = _tests_written(root)
        assert result.returncode != 0
        assert "no assertion" in result.stdout, result.stdout
        assert "e2e/chat.yaml" in result.stdout, (
            f"the refusal must name the file: {result.stdout}")
        for command in mobile_e2e.ASSERTION_COMMANDS:
            assert command in result.stdout, (
                f"the refusal must name {command}, or the author cannot act "
                f"on it: {result.stdout}")

    def test_a_web_issue_is_told_why_its_flow_did_not_count(self, tmp_path):
        """The refusal has to branch on WHY. "no e2e test files found" when the
        author is looking at a flow they just wrote asserts the opposite of the
        truth for that author."""
        root = _project(tmp_path, {"e2e/chat.yaml": MAESTRO}, platform="web")
        result = _tests_written(root)
        assert result.returncode != 0
        assert "Platform: web" in result.stdout, result.stdout
        assert "Platform: mobile" in result.stdout, (
            f"the refusal must name the field that would change the answer: "
            f"{result.stdout}")


class TestTheFailureMessageNamesOnlyAcceptedForms:
    """AC: every pattern the message names, fed back, satisfies the rule.

    The message this replaces named `e2e/*.yaml`, which the rule rejected. The
    fixtures below are derived from the message's own text so the two cannot
    drift apart silently.
    """

    @staticmethod
    def _message(tmp_path: Path) -> str:
        root = _project(tmp_path, {"src/chat.tsx": "export const C = () => 1;\n",
                                   "src/chat.test.ts": DETOX_TS})
        return _tests_written(root).stdout

    def test_the_message_names_the_mobile_forms(self, tmp_path):
        message = self._message(tmp_path)
        assert "no e2e test files found" in message, message
        for named in (".maestro/", "e2e/", "*.yaml", "*.yml", "*.test.ts",
                      "tests/e2e/*.spec.ts"):
            assert named in message, (
                f"the message does not name {named!r}: {message}")

    def test_the_message_does_not_name_a_form_the_rule_rejects(self,
                                                               tmp_path):
        """The old message's `Mobile: e2e/*.yaml or e2e/*.test.ts` was a single
        clause covering a mobile-only form; a web issue reading it was told to
        write a flow that would not count. The replacement labels the mobile
        line with the field it depends on."""
        message = self._message(tmp_path)
        mobile_line = next((line for line in message.splitlines()
                            if "Mobile" in line), "")
        assert "Platform: mobile" in mobile_line, (
            f"the mobile line must say which Platform it applies to: "
            f"{mobile_line!r}")

    @pytest.mark.parametrize("files,platform", [
        ({"e2e/chat.yaml": MAESTRO}, "mobile"),
        ({"e2e/sub/chat.yml": MAESTRO}, "mobile"),
        ({".maestro/chat.yaml": MAESTRO}, "mobile"),
        ({"e2e/chat.test.ts": DETOX_TS}, "mobile"),
        ({"tests/e2e/chat.spec.ts": SPEC_TS}, "web"),
    ])
    def test_each_named_form_actually_satisfies_the_rule(self, tmp_path, files,
                                                         platform):
        root = _project(tmp_path, files, platform=platform)
        result = _tests_written(root)
        assert result.returncode == 0, (
            f"{list(files)} on Platform: {platform} is named in the failure "
            f"message but does not satisfy the rule:\n{result.stdout}"
            f"{result.stderr}")


class TestBothCallersShareOneDefinition:
    """AC: both go through the same helper — asserted by both CALLING it.

    "A shared helper exists" is satisfied by a helper neither caller uses, which
    is the drift this issue is about one level up. These spy on the module.
    """

    def test_the_gate_classifies_through_the_oracle(self, tmp_path):
        verify_gates = _load("verify_gates")
        (tmp_path / "e2e").mkdir()
        (tmp_path / "e2e" / "chat.yaml").write_text(MAESTRO, encoding="utf-8")
        with patch.object(verify_gates.mobile_e2e, "flows_under",
                          wraps=mobile_e2e.flows_under) as spy:
            framework = verify_gates._detect_mobile_framework(tmp_path)
        assert spy.call_count >= 1, (
            "_detect_mobile_framework did not consult scripts/mobile_e2e.py — "
            "it is classifying flows with a rule of its own again")
        assert framework == "maestro"

    def test_the_checkpoint_classifies_through_the_oracle(self):
        verify_checkpoint = _load("verify_checkpoint")
        assert verify_checkpoint.mobile_e2e is not None
        source = (SCRIPTS / "verify_checkpoint.py").read_text(encoding="utf-8")
        assert "mobile_e2e.flows_among(" in source, (
            "the checkpoint selects flows with a rule of its own")
        assert "mobile_e2e.flow_has_assertion(" in source, (
            "the checkpoint judges assertions with a rule of its own")

    def test_neither_file_re_types_the_flow_pattern(self):
        """A second copy of the pattern is the defect, not a wrong copy."""
        for name in ("verify_checkpoint", "verify_gates"):
            source = (SCRIPTS / f"{name}.py").read_text(encoding="utf-8")
            body = source
            for banned in ('glob("*.yaml")', "glob('*.yaml')",
                           'glob("*.yml")', "rglob(\"*.yaml\")"):
                assert banned not in body, (
                    f"scripts/{name}.py globs flows itself ({banned}) instead "
                    f"of calling scripts/mobile_e2e.py")

    @pytest.mark.parametrize("path,expected", [
        ("e2e/chat.yaml", True),
        ("e2e/chat.yml", True),
        ("e2e/flows/chat.yaml", True),
        (".maestro/chat.yaml", True),
        (".maestro/nested/chat.yml", True),
        ("e2e/chat.test.ts", False),
        ("e2e/fixtures.json", False),
        ("src/e2e.yaml", False),
        ("docs/e2e-notes.yaml", False),
        ("tests/e2e/chat.spec.ts", False),
    ])
    def test_the_oracle_itself(self, path, expected):
        assert mobile_e2e.is_flow_path(path) is expected

    @pytest.mark.parametrize("body,expected", [
        ('- assertVisible: "Send"', True),
        ("- assertNotVisible: \"Spinner\"", True),
        ("- assertTrue: ${output.ok}", True),
        ("- extendedWaitUntil:\n    visible: \"Send\"\n    timeout: 5000", True),
        ("- launchApp", False),
        ("- tapOn: \"Send\"\n- inputText: \"hi\"\n- scroll", False),
        ("", False),
        # Not a command: a comment or a string mentioning one does not assert.
        ("# assertVisible is what we should add", False),
        # Not a command either: a longer identifier that merely STARTS with
        # one. Without `\\b` the pattern matched these, and no fixture could
        # see it.
        ("- assertVisibleSoon: \"Send\"", False),
        ("- assertTrueish: ${x}", False),
        ("- extendedWaitUntilReady:", False),
    ])
    def test_the_assertion_rule(self, body, expected):
        assert mobile_e2e.has_assertion(body) is expected

    def test_an_unreadable_flow_fails_closed(self, tmp_path):
        """The question is "has this flow been shown to assert", and an answer
        that cannot be obtained is not a yes."""
        assert mobile_e2e.flow_has_assertion(tmp_path / "missing.yaml") is False


class TestTheGateOffCase:
    """SPEC-146 Option B, both directions."""

    def test_a_disabled_gate_warns_instead_of_blocking(self, tmp_path):
        root = _project(tmp_path,
                        {"src/chat.test.ts": DETOX_TS},
                        test_plan=GATE_OFF)
        result = _tests_written(root)
        assert result.returncode == 0, (
            f"the checkpoint blocked on an e2e file for a gate the project "
            f"disabled — nothing would run it:\n{result.stdout}{result.stderr}")
        assert "WARN" in result.stdout, result.stdout
        assert "e2e-mobile" in result.stdout, (
            f"the WARN must name the override that relaxed the rule, or the "
            f"relaxation is invisible: {result.stdout}")
        assert "unverified" in result.stdout, (
            f"the WARN must say the screen is unverified — a relaxation that "
            f"reads like a pass is worse than a block: {result.stdout}")

    def test_an_enabled_gate_still_blocks(self, tmp_path):
        """The same fixture WITHOUT the override. Closing an over-fire opens an
        under-fire; this is the other direction, in the same commit."""
        root = _project(tmp_path, {"src/chat.test.ts": DETOX_TS})
        result = _tests_written(root)
        assert result.returncode != 0, (
            f"a UI issue with no e2e test passed with the gate ENABLED:\n"
            f"{result.stdout}")
        assert "no e2e test files found" in result.stdout

    def test_a_disabled_WEB_gate_does_not_relax_a_MOBILE_issue(self, tmp_path):
        """The override is keyed on the issue's own platform. A project that
        disabled `e2e-web` has said nothing about mobile."""
        root = _project(
            tmp_path, {"src/chat.test.ts": DETOX_TS},
            test_plan=GATE_OFF.replace("e2e-mobile", "e2e-web"))
        result = _tests_written(root)
        assert result.returncode != 0, (
            f"an `e2e-web | no` override relaxed a `Platform: mobile` issue:\n"
            f"{result.stdout}")

    def test_an_unparseable_test_plan_fails_closed(self, tmp_path):
        """Fail CLOSED: a relaxation reached by accident is the one outcome
        this must not produce."""
        root = _project(tmp_path, {"src/chat.test.ts": DETOX_TS},
                        test_plan="# Test Plan\n\nNo configuration section.\n")
        result = _tests_written(root)
        assert result.returncode != 0, result.stdout
        assert "no e2e test files found" in result.stdout

    def test_an_unknown_platform_fails_closed(self):
        verify_checkpoint = _load("verify_checkpoint")
        assert verify_checkpoint._e2e_gate_disabled("desktop") is None
        assert verify_checkpoint._e2e_gate_disabled("") is None

    def test_an_override_for_a_gate_the_kit_does_not_have_relaxes_nothing(
            self, tmp_path, monkeypatch):
        """`e2e-desktop` is not in `GATE_REGISTRY`. A row naming it describes a
        gate that never runs, so it cannot be evidence that this platform's e2e
        work is covered elsewhere — and without the platform guard the lookup
        would honour it. A guard whose removal changes nothing is dead code, so
        this is the fixture that makes it live."""
        verify_checkpoint = _load("verify_checkpoint")
        (tmp_path / "docs").mkdir()
        (tmp_path / "docs" / "test_plan.md").write_text(
            GATE_OFF.replace("e2e-mobile", "e2e-desktop"), encoding="utf-8")
        with patch.object(verify_checkpoint, "_repo_root",
                          return_value=tmp_path):
            assert verify_checkpoint._e2e_gate_disabled("desktop") is None

    def test_a_raising_gate_config_fails_closed_and_says_so(self, capsys):
        """The fixture with no `## Verify Gates Configuration` does not RAISE —
        `read_gate_config` returns defaults — so it never reached this handler
        and a mutant that failed OPEN survived."""
        verify_checkpoint = _load("verify_checkpoint")
        verify_gates = _load("verify_gates")
        with patch.object(verify_gates, "read_gate_config",
                          side_effect=RuntimeError("malformed table")):
            assert verify_checkpoint._e2e_gate_disabled("mobile") is None
        out = capsys.readouterr().out
        assert "could not read Gate Overrides" in out, out
        assert "stays in force" in out, out

    def test_an_explicitly_ENABLED_override_still_blocks(self, tmp_path):
        """`enabled: yes` is the opposite instruction. Every fixture carried
        `no`, so `is False` could be widened to `is not None` unseen."""
        root = _project(
            tmp_path, {"src/chat.test.ts": DETOX_TS},
            test_plan=GATE_OFF.replace("| e2e-mobile | no | no |",
                                       "| e2e-mobile | yes | yes |"))
        result = _tests_written(root)
        assert result.returncode != 0, (
            f"an `e2e-mobile | yes` row relaxed the rule:\n{result.stdout}")
        assert "no e2e test files found" in result.stdout

    def test_a_missing_verify_gates_fails_closed_and_says_so(self, capsys):
        verify_checkpoint = _load("verify_checkpoint")
        real = __builtins__["__import__"] if isinstance(__builtins__, dict) \
            else __builtins__.__import__

        def _no_verify_gates(name, *args, **kwargs):
            if name == "verify_gates":
                raise ImportError("not here")
            return real(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=_no_verify_gates):
            assert verify_checkpoint._e2e_gate_disabled("mobile") is None
        out = capsys.readouterr().out
        assert "verify_gates unavailable" in out, (
            f"turning the Gate Overrides lookup off silently is the silent "
            f"non-action this project treats as a defect: {out!r}")
        assert "stays in force" in out, out


class TestThePlatformField:
    def test_it_defaults_to_web_when_absent(self, tmp_path, monkeypatch):
        """The 147 issues predating the field carry none; a `mobile` default
        would relax every one of them."""
        verify_checkpoint = _load("verify_checkpoint")
        (tmp_path / "issues.md").write_text(
            "### ISSUE-001: x\n- UI: true\n- Priority: P1\n", encoding="utf-8")
        monkeypatch.chdir(tmp_path)
        # A Path, not a str: `_find_issue_block` does `root / "issues.md"`.
        with patch.object(verify_checkpoint, "_repo_root",
                          return_value=tmp_path):
            assert verify_checkpoint._issue_platform("ISSUE-001") == "web"

    @pytest.mark.parametrize("written,expected", [
        ("mobile", "mobile"), ("Mobile", "mobile"), ("  MOBILE  ", "mobile"),
        ("web", "web"), ("desktop", "desktop"),
    ])
    def test_it_is_case_folded_and_trimmed(self, tmp_path, monkeypatch,
                                           written, expected):
        verify_checkpoint = _load("verify_checkpoint")
        (tmp_path / "issues.md").write_text(
            f"### ISSUE-001: x\n- UI: true\n- Platform: {written}\n",
            encoding="utf-8")
        monkeypatch.chdir(tmp_path)
        with patch.object(verify_checkpoint, "_repo_root",
                          return_value=tmp_path):
            assert verify_checkpoint._issue_platform("ISSUE-001") == expected


class TestRedIsUnchanged:
    def test_a_flow_is_not_handed_to_implement_red(self, tmp_path):
        """`_branch_test_files` feeds `implement/red`, which RUNS what it
        returns. A yaml flow is not a runnable pytest/jest target, so flows are
        counted beside that helper rather than inside it."""
        verify_checkpoint = _load("verify_checkpoint")
        files = ["e2e/chat.yaml", ".maestro/chat.yml", "src/chat.test.ts"]
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "chat.test.ts").write_text(DETOX_TS,
                                                       encoding="utf-8")
        selected = verify_checkpoint._branch_test_files(files, str(tmp_path))
        assert selected == ["src/chat.test.ts"], (
            f"a Maestro flow reached the runnable-test set: {selected}")
