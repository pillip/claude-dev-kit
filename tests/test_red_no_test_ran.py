"""ISSUE-179 / SPEC-179: the RED leg's npm route refuses a jest/vitest run
whose output says no test ran — a broken config exits 1 like a failing test.

The outputs below are lines captured from real runs (jest 30.5.2, vitest
4.1.10, npm 11, `FORCE_COLOR=0` and `=1`) — see SPEC-179's table. The gate
tests run REAL `npm test` (a single-command `scripts.test` takes the npm
route) against a `node_modules/.bin` runner that replays them;
`test_real_jest_*` run the real jest when `KIT_JEST_NODE_MODULES` names a
`node_modules` holding it, and skip otherwise.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402

needs_npm = pytest.mark.skipif(
    not (shutil.which("npm") and shutil.which("node")),
    reason="needs real npm and node")

E = "\x1b"
JEST_VALIDATION = (
    f"{E}[33m{E}[1m{E}[1m\u25cf{E}[22m{E}[1m Validation Warning{E}[22m:{E}[39m\n"
    "  Unknown option \"bogusOption\" with value 1 was found.\n"
    f"{E}[31m{E}[31m{E}[1m{E}[1m\u25cf {E}[22m{E}[1mValidation Error{E}[22m:{E}[39m{E}[31m{E}[39m\n"
    "  Test environment nonexistent-env-xyz cannot be found.\n")
JEST_VALIDATION_PLAIN = vc._SGR_RE.sub("", JEST_VALIDATION)
JEST_LOAD_FAIL = (
    f"  {E}[1m\u25cf {E}[22mTest suite failed to run\n\n"
    f"{E}[1mTest Suites: {E}[22m{E}[1m{E}[31m1 failed{E}[39m{E}[22m, 1 total\n"
    f"{E}[1mTests:       {E}[22m0 total\n")
JEST_FAIL = (
    f"{E}[1mTest Suites: {E}[22m{E}[1m{E}[31m1 failed{E}[39m{E}[22m, 1 total\n"
    f"{E}[1mTests:       {E}[22m{E}[1m{E}[31m1 failed{E}[39m{E}[22m, 1 total\n")
JEST_FAIL_PLAIN = vc._SGR_RE.sub("", JEST_FAIL)
JEST_NO_TESTS = "No tests found, exiting with code 1\nRun with `--passWithNoTests` to exit with code 0\n"
VITEST_FAIL = " Test Files  1 failed (1)\n      Tests  1 failed (1)\n"
VITEST_NO_TESTS = " Test Files  no tests\n      Tests  no tests\n"
VITEST_LOAD_FAIL = " Test Files  1 failed (1)\n      Tests  no tests\n"
VITEST_NO_FILES = "No test files found, exiting with code 1\n"
JEST_EMPTY_SUITE = ("  \u25cf Test suite failed to run\n\n    Your test suite must contain at least one test.\n\n"
                    "Test Suites: 1 failed, 1 total\nTests:       0 total\n")
VITEST_EMPTY_SUITE = ("Error: No test found in suite e.test.js\n"
                      " Test Files  1 failed (1)\n      Tests  no tests\n")


@pytest.mark.parametrize("output,marker", [
    (JEST_VALIDATION, "\u25cf Validation Error"),
    (JEST_VALIDATION_PLAIN, "\u25cf Validation Error"),
    ("Tests:       0 total\n", "Tests:       0 total"),
    (JEST_NO_TESTS, "No tests found, exiting with code"),
    (VITEST_NO_TESTS, "Test Files  no tests"),
    (VITEST_NO_FILES, "No test files found, exiting with code"),
    # A file that loaded and defines no test (PR #221 review round 2).
    (JEST_EMPTY_SUITE, "Your test suite must contain at least one test"),
    (f"{E}[1m" + JEST_EMPTY_SUITE, "Your test suite must contain at least one test"),
    ("  \u25cf Test suite failed to run\n    Your test suite must contain at least one test.\n"
     "  \u25cf Test suite failed to run\n    Your test suite must contain at least one test.\n"
     "Test Suites: 2 failed, 2 total\nTests:       0 total\n",
     "Your test suite must contain at least one test"),
    # A count of 0 failed is not a failure.
    (VITEST_NO_TESTS + "Test Files  0 failed (0)\n", "Test Files  no tests"),
    (JEST_NO_TESTS + "Tests  0 failed (0)\n", "No tests found, exiting with code"),
])
def test_a_no_run_output_is_named(output, marker):
    assert vc._npm_no_test_ran(output) == marker


@pytest.mark.parametrize("output", [
    JEST_FAIL, JEST_FAIL_PLAIN, VITEST_FAIL,
    # A workspace run: one package ran nothing, another failed for real.
    JEST_LOAD_FAIL + JEST_FAIL, VITEST_NO_TESTS + VITEST_FAIL,
    "Tests:       1 failed, 2 passed, 3 total\n", "Tests:       12 failed, 12 total\n",
    # A prefixed failure line alongside an unprefixed marker: not refused.
    JEST_LOAD_FAIL + "pkg-b:test: Tests:       1 failed, 1 total\n",
    # A test file that failed to LOAD — it imports a module not written
    # yet — is a genuine TDD RED (PR #221 review).
    JEST_LOAD_FAIL, vc._SGR_RE.sub("", JEST_LOAD_FAIL), VITEST_LOAD_FAIL,
    VITEST_NO_TESTS + VITEST_LOAD_FAIL, JEST_EMPTY_SUITE + JEST_FAIL, VITEST_EMPTY_SUITE + VITEST_FAIL,
    # An empty file beside one that fails to load: the load failure is RED
    # (PR #221 review round 3). vitest's empty-suite line is not read.
    "  \u25cf Test suite failed to run\n    Cannot find module '../src/add'\n"
    "  \u25cf Test suite failed to run\n    Your test suite must contain at least one test.\n"
    "Test Suites: 2 failed, 2 total\nTests:       0 total\n",
    VITEST_EMPTY_SUITE,
    # PR #221 review round 4: workspace mixes.
    JEST_EMPTY_SUITE + "  \u25cf Test suite failed to run\n    Cannot find module 'x'\n"
    "Test Suites: 1 failed, 1 total\nTests:       0 total\n",
    JEST_EMPTY_SUITE + VITEST_LOAD_FAIL,
    JEST_NO_TESTS + "\n  1 failing\n", "Tests:       0 total\n# fail 1\n",
    JEST_NO_TESTS + "\u2139 tests 1\n\u2139 fail 1\n",
    # Past 20 suites jest repeats the empty file in its closing summary.
    "  \u25cf Test suite failed to run\n    Cannot find module 'x'\n"
    "  \u25cf Test suite failed to run\n    Your test suite must contain at least one test.\n"
    "Summary of all failing tests\n"
    "  \u25cf Test suite failed to run\n    Your test suite must contain at least one test.\n"
    "Test Suites: 2 failed, 20 passed, 22 total\nTests:       40 passed, 40 total\n",
    "  \u25cf Test suite failed to run\n    Your test suite must contain at least one test.\n", "Tests:       0 total\n" + JEST_LOAD_FAIL,
    # Output the markers do not cover keeps 0.13.4's verdict.
    "", "1 failing\n", "pkg:test: Tests:       0 total\n",
    "  expect(received).toBe(expected) // Tests: 0 total inside a message\n",
])
def test_a_run_that_reports_a_failure_or_no_marker_is_not_refused(output):
    assert vc._npm_no_test_ran(output) is None


TEST = "tests/feature.test.js"


def _project(tmp_path: Path, *, stdout: str = "", stderr: str = "",
             code: int = 1, node_modules: str | None = None,
             pkg_extra: dict | None = None) -> Path:
    wt = tmp_path / "wt" / "issue" / "issue-001-slug"
    (wt / "tests").mkdir(parents=True)
    (wt / TEST).write_text("test('x', () => { expect([1].length).toBe(2) })\n")
    pkg = {"name": "p", "version": "1.0.0", "scripts": {"test": "jest"}}
    pkg.update(pkg_extra or {})
    (wt / "package.json").write_text(json.dumps(pkg))
    if node_modules:
        os.symlink(node_modules, wt / "node_modules")
        return wt
    b = wt / "node_modules" / ".bin" / "jest"
    b.parent.mkdir(parents=True)
    (wt / "out.txt").write_text(stdout)
    (wt / "err.txt").write_text(stderr)
    b.write_text(f'#!/bin/sh\ncat "{wt}/out.txt"\ncat "{wt}/err.txt" >&2\nexit {code}\n')
    b.chmod(0o755)
    return wt


def _red(wt: Path, capsys) -> tuple[bool, str]:
    real_run = vc._run

    def run(cmd, **kw):
        if cmd[:2] == ["git", "worktree"]:
            return subprocess.CompletedProcess(cmd, 0, f"worktree {wt}\n", "")
        if cmd[:2] == ["git", "diff"]:
            return subprocess.CompletedProcess(cmd, 0, f"{TEST}\n", "")
        if cmd[:1] == ["git"]:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return real_run(cmd, **kw)

    with patch.object(vc, "_run", side_effect=run), \
         patch.object(vc, "_default_branch", lambda: "main"):
        ok = vc.verify_implement_red("ISSUE-001")
    return ok, capsys.readouterr().out


@pytest.fixture(autouse=True)
def _hermetic_npm(tmp_path_factory, monkeypatch):
    d = tmp_path_factory.mktemp("npmrc")
    (d / "user").write_text("")
    (d / "global").write_text("")
    monkeypatch.setenv("NPM_CONFIG_USERCONFIG", str(d / "user"))
    monkeypatch.setenv("NPM_CONFIG_GLOBALCONFIG", str(d / "global"))
    monkeypatch.delenv("NODE_OPTIONS", raising=False)


@needs_npm
@pytest.mark.parametrize("stdout,stderr", [
    ("", JEST_VALIDATION), ("", JEST_VALIDATION_PLAIN), ("", JEST_NO_TESTS),
    (VITEST_NO_TESTS, ""), (VITEST_NO_FILES, ""), ("", JEST_EMPTY_SUITE),
])
def test_red_refuses_a_run_that_says_no_test_ran(tmp_path, capsys, stdout, stderr):
    ok, out = _red(_project(tmp_path, stdout=stdout, stderr=stderr), capsys)
    assert ok is False, out
    assert "but its output says no test ran" in out
    assert "PASS: RED" not in out


@needs_npm
@pytest.mark.parametrize("stdout,stderr", [
    ("", JEST_FAIL), ("", JEST_FAIL_PLAIN), (VITEST_FAIL, ""),
    ("", JEST_LOAD_FAIL + JEST_FAIL), ("", JEST_LOAD_FAIL), (VITEST_LOAD_FAIL, ""),
    # A runner the decision cannot read: 0.13.4's verdict.
    ("", ""), ("1 failing\n", ""),
])
def test_red_certifies_a_failing_run_as_before(tmp_path, capsys, stdout, stderr):
    ok, out = _red(_project(tmp_path, stdout=stdout, stderr=stderr), capsys)
    assert ok is True, out
    assert "PASS: RED phase" in out


_JEST_NM = os.environ.get("KIT_JEST_NODE_MODULES", "")
needs_jest = pytest.mark.skipif(
    not (shutil.which("npm") and _JEST_NM and Path(_JEST_NM, ".bin", "jest").exists()),
    reason="set KIT_JEST_NODE_MODULES to a node_modules holding jest")


@needs_npm
@needs_jest
@pytest.mark.parametrize("color", ["0", "1"])
def test_real_jest_invalid_config_is_refused(tmp_path, capsys, monkeypatch, color):
    monkeypatch.setenv("FORCE_COLOR", color)
    wt = _project(tmp_path, node_modules=_JEST_NM,
                  pkg_extra={"jest": {"testEnvironment": "nonexistent-env-xyz"}})
    ok, out = _red(wt, capsys)
    assert ok is False, out
    assert "but its output says no test ran" in out


@needs_npm
@needs_jest
@pytest.mark.parametrize("color", ["0", "1"])
def test_real_jest_failing_test_is_certified(tmp_path, capsys, monkeypatch, color):
    monkeypatch.setenv("FORCE_COLOR", color)
    ok, out = _red(_project(tmp_path, node_modules=_JEST_NM), capsys)
    assert ok is True, out


_VITEST_NM = os.environ.get("KIT_VITEST_NODE_MODULES", "")
needs_vitest = pytest.mark.skipif(
    not (shutil.which("npm") and _VITEST_NM and Path(_VITEST_NM, ".bin", "vitest").exists()),
    reason="set KIT_VITEST_NODE_MODULES to a node_modules holding vitest")


def _vitest_project(tmp_path: Path, config: str | None) -> Path:
    wt = _project(tmp_path, node_modules=_VITEST_NM,
                  pkg_extra={"scripts": {"test": "vitest run"}})
    (wt / TEST).write_text(
        "import { test, expect } from 'vitest'\ntest('x', () => { expect([1].length).toBe(2) })\n")
    if config:
        (wt / "vitest.config.mjs").write_text(config)
    return wt


@needs_npm
@needs_vitest
@pytest.mark.parametrize("color", ["0", "1"])
def test_real_vitest(tmp_path, capsys, monkeypatch, color):
    monkeypatch.setenv("FORCE_COLOR", color)
    ok, out = _red(_vitest_project(tmp_path / "a", None), capsys)
    assert ok is True, out
    bad = "export default { test: { environment: 'nonexistent-env-xyz' } }\n"
    ok, out = _red(_vitest_project(tmp_path / "b", bad), capsys)
    assert ok is False and "but its output says no test ran" in out, out


@needs_npm
@needs_jest
def test_real_jest_missing_module_is_red(tmp_path, capsys):
    """PR #221 review: TDD's first RED imports what is not written yet."""
    wt = _project(tmp_path, node_modules=_JEST_NM)
    (wt / TEST).write_text("const { add } = require('../src/add')\n"
                           "test('x', () => { expect(add(1, 1)).toBe(2) })\n")
    ok, out = _red(wt, capsys)
    assert ok is True, out


@needs_npm
@needs_vitest
def test_real_vitest_missing_module_is_red(tmp_path, capsys):
    wt = _vitest_project(tmp_path, None)
    (wt / TEST).write_text("import { test, expect } from 'vitest'\nimport { add } from '../src/add'\n"
                           "test('x', () => { expect(add(1, 1)).toBe(2) })\n")
    ok, out = _red(wt, capsys)
    assert ok is True, out


@needs_npm
@needs_jest
def test_real_jest_file_without_a_test_is_refused(tmp_path, capsys):
    wt = _project(tmp_path, node_modules=_JEST_NM)
    # Passes the static hollow check, defines no test when it runs.
    (wt / TEST).write_text("describe('s', () => { if (false) test('x', () => expect([1].length).toBe(2)) })\n")
    ok, out = _red(wt, capsys)
    assert ok is False and "but its output says no test ran" in out, out
    assert "defines no test" in out


@needs_npm
@needs_vitest
def test_real_vitest_file_without_a_test_is_refused_as_passing(tmp_path, capsys):
    wt = _vitest_project(tmp_path, None)
    (wt / TEST).write_text("import { describe, test, expect } from 'vitest'\n"
                           "describe('s', () => { if (false) test('x', () => expect([1].length).toBe(2)) })\n")
    ok, out = _red(wt, capsys)
    # The gate sends `--passWithNoTests`, so vitest exits 0 here and the
    # refusal is "tests passed" (0.13.4's), not the SPEC-179 filter.
    assert ok is False and "tests passed but should fail" in out, out
