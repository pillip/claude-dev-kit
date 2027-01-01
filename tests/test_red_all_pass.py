"""ISSUE-180 / ISSUE-181 / SPEC-180: the RED leg's npm route refuses a run in
which every test passed, and reads a workspace run package by package.

The outputs below are lines captured from real runs on 2026-12-31 (jest
30.5.2, vitest 4.1.10, npm 11): a missed jest coverage threshold, a vitest
unhandled error, and an npm workspace (`"test": "npm test --workspaces"`).
`test_real_*` run the real runners when `KIT_JEST_NODE_MODULES` /
`KIT_VITEST_NODE_MODULES` name a `node_modules` holding them.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402
from test_red_no_test_ran import (  # noqa: E402,F401  (the fixture is autouse)
    JEST_FAIL, JEST_LOAD_FAIL, JEST_NO_TESTS, TEST, VITEST_NO_TESTS,
    _JEST_NM, _VITEST_NM, _hermetic_npm, _project, _red, needs_jest, needs_npm,
    needs_vitest,
)

E = "\x1b"
JEST_COVERAGE = (
    "----------|---------|----------|---------|---------|-------------------\n"
    "All files |      75 |       50 |     100 |     100 |                   \n"
    'Jest: Coverage for branches (50%) does not meet "global" threshold (100%)\n'
    "Test Suites: 1 passed, 1 total\n"
    "Tests:       1 passed, 1 total\n"
    "Snapshots:   0 total\n")
JEST_COVERAGE_COLOR = (
    f"{E}[1mTest Suites: {E}[22m{E}[1m{E}[32m1 passed{E}[39m{E}[22m, 1 total\n"
    f"{E}[1mTests:       {E}[22m{E}[1m{E}[32m1 passed{E}[39m{E}[22m, 1 total\n")
VITEST_ALL_PASS = " Test Files  1 passed (1)\n      Tests  1 passed (1)\n"
VITEST_UNHANDLED = VITEST_ALL_PASS + "     Errors  1 error\n"
ROOT = "> root@1.0.0 test\n> npm test --workspaces\n\n"


def _pkg(name: str, command: str, body: str, path: str = "") -> str:
    return f"> {name}@1.0.0 test{path}\n> {command}\n\n{body}\n"


NPM_WS_FAIL = ("npm error Lifecycle script `test` failed with error:\n"
               "npm error code 1\nnpm error workspace {}@1.0.0\n")
#: npm 8.19.4 / 9.9.4 `run-script.js`: `log.error(`  in workspace: ${pkg._id}`)`.
NPM8_WS_FAIL = ("npm ERR! Lifecycle script `test` failed with error:\n"
                "npm ERR! Error: command failed\nnpm ERR!   in workspace: {}@1.0.0\n")


@pytest.mark.parametrize("output,kind,line", [
    (JEST_COVERAGE, "all-pass", "Tests:       1 passed, 1 total"),
    (vc._SGR_RE.sub("", JEST_COVERAGE_COLOR) + JEST_COVERAGE.split("\n")[2] + "\n",
     "all-pass", "Tests:       1 passed, 1 total"),
    ("Jest: Uncovered count for lines (3) exceeds global threshold (2)\n"
     "Tests:       1 skipped, 2 passed, 3 total\n",
     "all-pass", "Tests:       1 skipped, 2 passed, 3 total"),
    ('Jest: Coverage data for ./src/x.js was not found.\nTests:       1 passed, 1 total\n',
     "all-pass", "Tests:       1 passed, 1 total"),
    # jest 29.7.0's wording, read from its source.
    ('Jest: "global" coverage threshold for branches (100%) not met: 50%\n'
     "Tests:       1 passed, 1 total\n", "all-pass", "Tests:       1 passed, 1 total"),
    # One failed workspace package is the one that ran nothing.
    (JEST_NO_TESTS + NPM_WS_FAIL.format("a"), "no-run", "No tests found, exiting with code"),
    (JEST_COVERAGE + NPM_WS_FAIL.format("a"), "all-pass", "Tests:       1 passed, 1 total"),
    # Every failed package ran nothing, or missed its coverage: still
    # refused (PR #223 review round 2). npm 8/9's wording too.
    (JEST_NO_TESTS + NPM_WS_FAIL.format("a") + JEST_NO_TESTS + NPM_WS_FAIL.format("b"),
     "no-run", "No tests found, exiting with code"),
    (JEST_NO_TESTS + NPM8_WS_FAIL.format("a") + VITEST_NO_TESTS + NPM8_WS_FAIL.format("b"),
     "no-run", "No tests found, exiting with code"),
    (JEST_COVERAGE + NPM_WS_FAIL.format("a") + JEST_COVERAGE + NPM_WS_FAIL.format("b"),
     "all-pass", "Tests:       1 passed, 1 total"),
    # `jest --passWithNoTests && tsc`: no test ran, and no workspace line
    # names a package, so it is refused as in 0.13.6 (round 4).
    ("No tests found, exiting with code 0\nerror TS2304: Cannot find name 'x'.\n",
     "no-run", "No tests found, exiting with code"),
    # A package whose only failed suite is an empty file is explained, as
    # SPEC-179 refuses it alone (PR #223 review round 3).
    ("  \u25cf Test suite failed to run\n\n    Your test suite must contain at least one test.\n\n"
     "Test Suites: 1 failed, 1 passed, 2 total\nTests:       1 passed, 1 total\n"
     + NPM_WS_FAIL.format("a") + JEST_NO_TESTS + NPM_WS_FAIL.format("b"),
     "no-run", "Your test suite must contain at least one test"),
    # A package with no `test` script fails without running a test (npm
    # 11.5.2 `run.js`), and a bare `Tests: 0 total` is a no-run (round 6).
    (JEST_NO_TESTS + NPM_WS_FAIL.format("a")
     + "npm error Lifecycle script `test` failed with error:\n"
       "npm error Missing script: \"test\"\nnpm error workspace c@1.0.0\n",
     "no-run", "No tests found, exiting with code"),
    ("Tests:       0 total\n" + NPM_WS_FAIL.format("a"), "no-run", "Tests:       0 total"),
    # A TAP `# TODO` line and a log line that starts with a count are not
    # failures (PR #223 review round 2).
    ("not ok 1 - pending # TODO\n" + vc._SGR_RE.sub("", "\u25cf Validation Error:\n"),
     "no-run", "\u25cf Validation Error"),
    # TAP directives are case-insensitive (PR #223 review round 5).
    ("not ok 1 - x # todo\n" + JEST_NO_TESTS, "no-run", "No tests found, exiting with code"),
    ("not ok 1 - x #Skip slow\n" + JEST_NO_TESTS, "no-run", "No tests found, exiting with code"),
    ("  2 failed to download\n" + JEST_NO_TESTS, "no-run", "No tests found, exiting with code"),
    # Two runners in ONE package script print no npm workspace line: a
    # playwright failure beside a jest no-run stays refused, as in 0.13.6.
    (JEST_NO_TESTS + "  1 failed\n    [chromium] \u203a a.spec.ts:3:1 \u203a x\n",
     "no-run", "No tests found, exiting with code"),
])
def test_a_run_with_no_failure_is_refused(output, kind, line):
    assert vc._npm_red_refusal(output) == (kind, line)


@pytest.mark.parametrize("output", [
    # An all-pass summary with no stated non-test cause: another runner the
    # kit does not read may have failed (PR #223 review).
    VITEST_ALL_PASS, "Tests:       1 passed, 1 total\n",
    # A failure anywhere keeps the verdict.
    JEST_FAIL, JEST_COVERAGE + "Tests:       1 failed, 1 total\n",
    # A test file that fails to load beside passing ones is TDD's RED.
    JEST_COVERAGE + "Test Suites: 1 failed, 2 passed, 3 total\n",
    JEST_LOAD_FAIL,
    # vitest's unhandled error may come from the missing implementation.
    VITEST_UNHANDLED, JEST_COVERAGE + "     Errors  1 error\n",
    # ava and TAP failures, in the same output as a no-run.
    JEST_NO_TESTS + "  1 test failed\n", JEST_NO_TESTS + "not ok 2 - b\n",
    JEST_COVERAGE + "not ok 1 - b\n",
    # An empty file's run prints `Test Suites: 1 failed` AND `Tests: 0
    # total`: one run, which does not explain a second package (round 4).
    vc._SGR_RE.sub("", "  \u25cf Test suite failed to run\n\n    Your test suite must contain at least one test.\n\n"
                   "Test Suites: 1 failed, 1 total\nTests:       0 total\n")
    + NPM_WS_FAIL.format("a") + "boom\n" + NPM_WS_FAIL.format("b"),
    # `--passWithNoTests` exited 0: that package did not fail, so another
    # package's unread failure is not explained by it (round 3).
    "No tests found, exiting with code 0\n" + "boom\n" + NPM_WS_FAIL.format("b"),
    "No test files found, exiting with code 0\n" + "boom\n" + NPM_WS_FAIL.format("b"),
    # ISSUE-181: a second workspace package failed, in a format not read.
    JEST_NO_TESTS + NPM_WS_FAIL.format("a") + "  FAIL  b\n" + NPM_WS_FAIL.format("b"),
    JEST_NO_TESTS + NPM_WS_FAIL.format("a")
    + "  1 failed\n    [chromium] \u203a a.spec.ts:3:1 \u203a x\n" + NPM_WS_FAIL.format("b"),
    JEST_COVERAGE + NPM8_WS_FAIL.format("a") + NPM8_WS_FAIL.format("b"),
    # One run's two missed metrics are one block, not two runs.
    'Jest: "global" coverage threshold for branches (100%) not met: 50%\n'
    'Jest: "global" coverage threshold for lines (100%) not met: 75%\n'
    "Tests:       1 passed, 1 total\n" + NPM_WS_FAIL.format("a") + NPM_WS_FAIL.format("c"),
    # Output with no reading at all.
    "", "some other runner\n",
])
def test_a_failed_or_unread_run_keeps_the_verdict(output):
    assert vc._npm_red_refusal(output) is None


def test_the_no_run_helper_reads_only_the_no_run_kind():
    assert vc._npm_no_test_ran(JEST_COVERAGE) is None
    assert vc._npm_no_test_ran(VITEST_NO_TESTS) == "Test Files  no tests"


def test_the_gate_names_an_all_pass_run(tmp_path, capsys):
    ok, out = _red(_project(tmp_path, stdout=JEST_COVERAGE), capsys)
    assert ok is False, out
    assert ("but its output says every test passed ('Tests:       1 passed, 1 total') "
            "and a coverage threshold was missed") in out
    assert "The output says a coverage threshold was missed ('Jest: Coverage for branches" in out
    assert "PASS: RED phase" not in out


def test_the_gate_still_certifies_a_failing_run(tmp_path, capsys):
    ok, out = _red(_project(tmp_path, stdout=JEST_FAIL), capsys)
    assert ok is True, out


@needs_npm
@needs_jest
@pytest.mark.parametrize("color", ["0", "1"])
def test_real_jest_missed_coverage_threshold_is_refused(tmp_path, capsys, monkeypatch, color):
    monkeypatch.setenv("FORCE_COLOR", color)
    wt = _project(tmp_path, node_modules=_JEST_NM, pkg_extra={"jest": {
        "collectCoverage": True, "coverageThreshold": {"global": {"branches": 100}}}})
    (wt / "src").mkdir()
    (wt / "src/f.js").write_text("module.exports = (a) => { if (a) { return 1 } return 2 }\n")
    (wt / TEST).write_text("const f = require('../src/f')\ntest('a', () => { expect(f(true)).toBe(1) })\n")
    ok, out = _red(wt, capsys)
    assert ok is False and "says every test passed" in out, out


@needs_npm
@needs_vitest
def test_real_vitest_unhandled_error_is_still_red(tmp_path, capsys):
    wt = _project(tmp_path, node_modules=_VITEST_NM,
                  pkg_extra={"type": "module", "scripts": {"test": "vitest run"}})
    (wt / TEST).write_text(
        "import { test, expect } from 'vitest'\n"
        "test('a', () => { setTimeout(() => { throw new Error('late') }, 0); expect([1].length).toBe(1) })\n")
    ok, out = _red(wt, capsys)
    assert ok is True, out


@needs_npm
@needs_jest
@pytest.mark.parametrize("a_jest", [{}, {"collectCoverage": True, "coverageThreshold": {"global": {"branches": 100}}}])
@pytest.mark.parametrize("b_script", [
    "node -e \"console.log('not ok 1 - b'); process.exit(1)\"",
    # A package that fails silently, or on stderr only (PR #223 review).
    "node -e \"process.exit(1)\"",
    "node -e \"console.error('boom'); process.exit(1)\"",
])
def test_real_npm_workspace_with_an_unread_failure_is_red(tmp_path, capsys, a_jest, b_script):
    """ISSUE-181, measured: package a's jest finds no test in the scope (or
    passes and misses a coverage threshold), package b fails in a format the
    kit does not read. 0.13.6 refused the first shape."""
    wt = _project(tmp_path, node_modules=_JEST_NM, pkg_extra={
        "name": "root", "private": True, "workspaces": ["packages/*"],
        "scripts": {"test": "npm test --workspaces"}})
    for name, script in (("a", "jest"), ("b", b_script)):
        (wt / "packages" / name).mkdir(parents=True)
        (wt / "packages" / name / "package.json").write_text(json.dumps(
            {"name": name, "version": "1.0.0", "scripts": {"test": script},
             **({"jest": a_jest} if name == "a" and a_jest else {})}))
    if a_jest:
        (wt / "packages/a/f.js").write_text("module.exports = (a) => { if (a) { return 1 } return 2 }\n")
        (wt / "packages/a/f.test.js").write_text(
            "const f = require('./f')\ntest('a', () => { expect(f(true)).toBe(1) })\n")
    os.symlink(_JEST_NM, wt / "packages" / "a" / "node_modules")
    ok, out = _red(wt, capsys)
    assert ok is True, out
    assert "says no test ran" not in out and "says every test passed" not in out
