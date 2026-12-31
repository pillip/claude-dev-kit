"""ISSUE-183 / SPEC-183: a JS/TS test that runs code and asserts nothing.

The kit does not read assertions per test (SPEC-183 Option C). These tests
pin what DOES stand between such a test and a PASS — the RED gate, run on
real vitest when KIT_VITEST_NODE_MODULES is set (CI does not set it) — and
the verdict the file-level check keeps.
"""
from __future__ import annotations

import sys

import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_js_assertion_in_code import _verdict  # noqa: E402
from test_red_no_test_ran import (  # noqa: E402,F401  (the fixture is autouse)
    TEST, _hermetic_npm, _red, _vitest_project, needs_npm, needs_vitest,
)

NO_ASSERT = ("import { test, expect } from 'vitest'\n"
             "import { render } from '../src/render.js'\n"
             "test('renders', () => { render(1) })\n")


@needs_npm
@needs_vitest
def test_red_refuses_a_no_assert_test_once_the_code_it_calls_exists(tmp_path, capsys):
    """A stub that does nothing: the test passes before the implementation,
    so RED says the tests passed and should fail."""
    wt = _vitest_project(tmp_path, None)
    (wt / "src").mkdir()
    (wt / "src" / "render.js").write_text("export function render() {}\n")
    (wt / TEST).write_text(NO_ASSERT)
    ok, out = _red(wt, capsys)
    assert ok is False and "tests passed but should fail" in out, out


@needs_npm
@needs_vitest
def test_red_certifies_a_no_assert_test_whose_module_is_missing(tmp_path, capsys):
    """The disclosed boundary: before the implementation the import fails,
    which is a genuine RED; after it, the test passes asserting nothing."""
    wt = _vitest_project(tmp_path, None)
    (wt / TEST).write_text(NO_ASSERT)
    ok, out = _red(wt, capsys)
    assert ok is True, out


@needs_npm
@needs_vitest
@pytest.mark.parametrize("stub,extra", [
    # A stub that throws fails the test before the implementation.
    ("export function render() { throw new Error('todo') }\n", ""),
    # Another test of the branch that fails makes the run exit 1.
    ("export function render() {}\n",
     "test('adds', () => { expect(1 + 1).toBe(3) })\n"),
])
def test_red_certifies_a_no_assert_test_beside_any_failure(tmp_path, capsys, stub, extra):
    """RED reads the run, not each test: a throwing stub, or any other
    failing test in scope, certifies the no-assert test with it."""
    wt = _vitest_project(tmp_path, None)
    (wt / "src").mkdir()
    (wt / "src" / "render.js").write_text(stub)
    (wt / TEST).write_text(NO_ASSERT + extra)
    ok, out = _red(wt, capsys)
    assert ok is True, out


def test_the_file_level_check_keeps_a_no_assert_test(tmp_path):
    """0.13.6's verdict, unchanged by SPEC-183: the word search passes it."""
    assert _verdict(tmp_path, "a.test.ts", NO_ASSERT) is True
