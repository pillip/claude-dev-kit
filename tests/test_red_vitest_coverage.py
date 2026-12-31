"""ISSUE-186: the RED leg's npm route refuses a vitest run that missed a
coverage threshold, a jest or vitest run whose tests were all skipped or todo
beside a missed threshold, and a vitest run whose config did not load.

The vitest coverage lines are vitest 5.1.2's, measured 2026-12-31, and match
the format strings of vitest 4.1.10's coverage base provider
(`vitest/dist/chunks/coverage.*.js`). The config-load output is vitest
4.1.10's, measured. `test_real_*` run the real runners when
`KIT_JEST_NODE_MODULES` / `KIT_VITEST_NODE_MODULES` name them.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402
from test_red_all_pass import NPM_WS_FAIL  # noqa: E402
from test_red_no_test_ran import (  # noqa: E402,F401  (the fixture is autouse)
    TEST, _JEST_NM, _hermetic_npm, _project, _red, _vitest_project, needs_jest,
    needs_npm, needs_vitest,
)

VITEST_PASS = " Test Files  1 passed (1)\n      Tests  1 passed (1)\n"
VITEST_SKIP = " Test Files  1 skipped (1)\n      Tests  1 skipped (1)\n"
VITEST_COVERAGE = (
    "ERROR: Coverage for functions (50%) does not meet global threshold (100%)\n"
    "ERROR: Coverage for branches (0%) does not meet global threshold (100%)\n")
JEST_SKIP_COVERAGE = (
    'Jest: Coverage for branches (0%) does not meet "global" threshold (100%)\n'
    "Test Suites: 1 skipped, 0 of 1 total\n"
    "Tests:       1 skipped, 1 total\n")
VITEST_CONFIG_FAIL = (
    "\n> x@1.0.0 test\n> vitest run\n\n"
    "failed to load config from /w/vitest.config.js\n\n"
    "\u23af\u23af\u23af\u23af\u23af\u23af\u23af Startup Error \u23af\u23af\u23af\u23af\u23af\u23af\u23af\u23af\n"
    "Error [ERR_MODULE_NOT_FOUND]: Cannot find package 'nope-not-installed' "
    "imported from /w/node_modules/.vite-temp/vitest.config.js.timestamp-1.mjs\n")


@pytest.mark.parametrize("output,kind,line", [
    # A: vitest's own coverage lines, global, per-file, glob, negative.
    (VITEST_PASS + VITEST_COVERAGE, "all-pass", "Tests  1 passed (1)"),
    (VITEST_PASS + "ERROR: Coverage for lines (50%) does not meet global threshold "
     "(100%) for src/index.js\n", "all-pass", "Tests  1 passed (1)"),
    (VITEST_PASS + 'ERROR: Coverage for lines (50%) does not meet "src/**" threshold (100%)\n',
     "all-pass", "Tests  1 passed (1)"),
    (VITEST_PASS + "ERROR: Uncovered lines (5) exceed global threshold (2)\n",
     "all-pass", "Tests  1 passed (1)"),
    (VITEST_PASS + 'ERROR: Uncovered lines (5) exceed "src/**" threshold (2) for src/a.js\n',
     "all-pass", "Tests  1 passed (1)"),
    # Colored, as a terminal would print it.
    (VITEST_PASS.replace("1 passed", "\x1b[32m1 passed\x1b[39m")
     + "\x1b[31mERROR: Uncovered lines (5) exceed global threshold (2)\x1b[39m\n",
     "all-pass", "Tests  1 passed (1)"),
    # B: every test skipped or todo beside a missed threshold.
    (JEST_SKIP_COVERAGE, "all-skipped", "Tests:       1 skipped, 1 total"),
    ('Jest: Coverage for branches (0%) does not meet "global" threshold (100%)\n'
     "Tests:       2 todo, 2 total\n", "all-skipped", "Tests:       2 todo, 2 total"),
    (VITEST_SKIP + VITEST_COVERAGE, "all-skipped", "Tests  1 skipped (1)"),
    (" Test Files  1 skipped (1)\n      Tests  1 todo (1)\n" + VITEST_COVERAGE,
     "all-skipped", "Tests  1 todo (1)"),
    # A test passed beside a skipped one is still all-pass.
    ("      Tests  1 passed | 1 skipped (2)\n" + VITEST_COVERAGE,
     "all-pass", "Tests  1 passed | 1 skipped (2)"),
    # C: a vitest config that does not load.
    (VITEST_CONFIG_FAIL, "no-run", "failed to load config from"),
    # Workspaces: every failed package missed vitest's threshold, or did
    # not load its config — explained, so refused (ISSUE-181's count).
    (VITEST_PASS + VITEST_COVERAGE + NPM_WS_FAIL.format("a"), "all-pass", "Tests  1 passed (1)"),
    (VITEST_PASS + VITEST_COVERAGE + NPM_WS_FAIL.format("a")
     + VITEST_PASS + VITEST_COVERAGE + NPM_WS_FAIL.format("b"), "all-pass", "Tests  1 passed (1)"),
    (VITEST_CONFIG_FAIL + NPM_WS_FAIL.format("a"),
     "no-run", "failed to load config from"),
])
def test_a_run_with_no_failed_test_is_refused(output, kind, line):
    assert vc._npm_red_refusal(output) == (kind, line)


@pytest.mark.parametrize("base", [
    VITEST_PASS + VITEST_COVERAGE, JEST_SKIP_COVERAGE, VITEST_SKIP + VITEST_COVERAGE,
    VITEST_CONFIG_FAIL,
])
@pytest.mark.parametrize("evidence", [
    "      Tests  1 failed (1)\n", " Test Files  1 failed (1)\n",
    "Test Suites: 1 failed, 1 total\n",
    # vitest `--typecheck` (PR #226 review round 2).
    "   Type Errors  1 failed\n",
])
def test_failure_evidence_keeps_the_verdict(base, evidence):
    assert vc._npm_red_refusal(base + evidence) is None


@pytest.mark.parametrize("output", [
    # vitest's unhandled error may come from the missing implementation.
    VITEST_PASS + "     Errors  1 error\n" + VITEST_COVERAGE,
    VITEST_SKIP + "     Errors  1 error\n" + VITEST_COVERAGE,
    # A skipped or passed summary with no coverage message: not read.
    VITEST_SKIP, "Tests:       1 skipped, 1 total\n",
    # vite build's own config failure has no vitest `Startup Error` rule
    # after it (PR #226 review).
    "failed to load config from /w/vite.config.js\nerror during build:\nError: x\n",
    VITEST_PASS + "failed to load config from /w/vite.config.js\n\nError: x\n",
    # A config importing a file not written yet may be RED: vitest 4.1.10's
    # Startup Error, measured (PR #226 review round 3).
    VITEST_CONFIG_FAIL.replace(
        "Error [ERR_MODULE_NOT_FOUND]: Cannot find package 'nope-not-installed' imported",
        "Error: Build failed with 1 error:\n\n[UNRESOLVED_IMPORT] Could not resolve "
        "'./src/plugin.js' in vitest.config.js\n"),
    VITEST_CONFIG_FAIL + "Error: Cannot find module '/w/src/plugin.js' imported from x\n",
    # Other bundlers' wordings, an indented marker, and a cause that is not
    # a missing package (PR #226 review round 4).
    VITEST_CONFIG_FAIL + '\u2718 [ERROR] Could not resolve "./src/plugin"\n',
    VITEST_CONFIG_FAIL + "Error: Cannot find module 'C:\\w\\src\\p.js'\n",
    VITEST_CONFIG_FAIL + "Failed to load url ./src/plugin.ts. Does the file exist?\n",
    VITEST_CONFIG_FAIL.replace("failed to load", "  failed to load")
    + "Could not resolve './src/p.js'\n",
    VITEST_CONFIG_FAIL.replace(
        "Error [ERR_MODULE_NOT_FOUND]: Cannot find package 'nope-not-installed' imported",
        "SyntaxError: Unexpected token"),
    VITEST_CONFIG_FAIL + NPM_WS_FAIL.format("a")
    + "[UNRESOLVED_IMPORT] Could not resolve '../src/p.js'\n" + NPM_WS_FAIL.format("b"),
    # A coverage line that does not start the line is not vitest's.
    VITEST_PASS + "log: ERROR: Coverage for x (1%) does not meet global threshold (2%)\n",
    # A second workspace package failed in a format the kit does not read.
    VITEST_PASS + VITEST_COVERAGE + NPM_WS_FAIL.format("a") + "boom\n" + NPM_WS_FAIL.format("b"),
    VITEST_CONFIG_FAIL + NPM_WS_FAIL.format("a") + "boom\n" + NPM_WS_FAIL.format("b"),
    # One run's two missed metrics are one block, not two runs.
    VITEST_PASS + VITEST_COVERAGE + NPM_WS_FAIL.format("a") + NPM_WS_FAIL.format("c"),
])
def test_an_unexplained_or_failed_run_keeps_the_verdict(output):
    assert vc._npm_red_refusal(output) is None


def test_the_gate_names_vitest_for_a_vitest_coverage_miss(tmp_path, capsys):
    ok, out = _red(_project(tmp_path, stdout=VITEST_PASS, stderr=VITEST_COVERAGE), capsys)
    assert ok is False, out
    assert "says every test passed ('Tests  1 passed (1)')" in out
    assert ("  The output says a coverage threshold was missed ('ERROR: Coverage for "
            "functions (50%) does not meet global threshold (100%)')") in out
    assert "PASS: RED phase" not in out


def test_the_gate_does_not_say_skipped_tests_passed(tmp_path, capsys):
    ok, out = _red(_project(tmp_path, stdout=JEST_SKIP_COVERAGE), capsys)
    assert ok is False, out
    assert ("says no test failed — every test it counted was skipped or todo "
            "('Tests:       1 skipped, 1 total')") in out
    assert "passed" not in out.split("\n")[0]
    assert ("  The output says a coverage threshold was missed ('Jest: Coverage for "
            "branches (0%) does not meet \"global\" threshold (100%)')") in out


def test_the_gate_refuses_a_config_that_did_not_load(tmp_path, capsys):
    ok, out = _red(_project(tmp_path, stderr=VITEST_CONFIG_FAIL), capsys)
    assert ok is False, out
    assert "but its output says no test ran ('failed to load config from" in out


@needs_npm
@needs_vitest
def test_real_vitest_config_that_does_not_load_is_refused(tmp_path, capsys):
    wt = _vitest_project(tmp_path, "import x from 'nope-not-installed'\nexport default {}\n")
    ok, out = _red(wt, capsys)
    assert ok is False and "says no test ran ('failed to load config from" in out, out


@needs_npm
@needs_vitest
def test_real_vitest_config_importing_an_unwritten_file_is_red(tmp_path, capsys):
    wt = _vitest_project(tmp_path, "import p from './src/plugin.js'\nexport default { plugins: [p()] }\n")
    ok, out = _red(wt, capsys)
    assert ok is True, out


@needs_npm
@needs_jest
def test_real_jest_skipped_test_beside_a_missed_threshold_is_refused(tmp_path, capsys):
    wt = _project(tmp_path, node_modules=_JEST_NM, pkg_extra={"jest": {
        "collectCoverage": True, "coverageThreshold": {"global": {"branches": 100}}}})
    (wt / "src").mkdir()
    (wt / "src/f.js").write_text("module.exports = (a) => { if (a) { return 1 } return 2 }\n")
    (wt / TEST).write_text("const f = require('../src/f')\n"
                           "test.skip('a', () => { expect(f(true)).toBe(1) })\n")
    ok, out = _red(wt, capsys)
    assert ok is False and "every test it counted was skipped or todo" in out, out
