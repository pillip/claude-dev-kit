"""ISSUE-135 / ISSUE-119 / SPEC-135: the npm RED leg reads WHICH test files
failed when the runner names them, and says so when it cannot.

The output strings are lines captured from real runs (jest 30.5.2, vitest
4.1.10, mocha 10.8.2 and 12.0.3, npm 11.5.2, node v22.18.0) — see SPEC-135's
tables. `test_real_*` run the real runner when `KIT_JEST_NODE_MODULES`,
`KIT_VITEST_NODE_MODULES` or `KIT_MOCHA_NODE_MODULES` names a `node_modules`
holding it, and skip otherwise.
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

E = "\x1b"
OWN = "tests/feature.test.js"
SCOPE = [OWN]

JEST_ELSEWHERE = (
    "FAIL tests/standing.test.js\n  \u25cf s\n\n"
    "Test Suites: 1 failed, 1 passed, 2 total\n"
    "Tests:       1 failed, 1 passed, 2 total\nRan all test suites.\n")
JEST_ELSEWHERE_COLOUR = (
    f"{E}[0m{E}[7m{E}[1m{E}[31m FAIL {E}[39m{E}[22m{E}[27m{E}[0m "
    f"{E}[2mtests/{E}[22m{E}[1mstanding.test.js{E}[22m\n"
    f"{E}[1mTest Suites: {E}[22m{E}[1m{E}[31m1 failed{E}[39m{E}[22m, 1 passed, 2 total\n"
    f"{E}[1mTests:       {E}[22m{E}[1m{E}[31m1 failed{E}[39m{E}[22m, 1 passed, 2 total\n")
JEST_OWN = ("FAIL tests/feature.test.js\n"
            "Test Suites: 1 failed, 1 total\nTests:       1 failed, 1 total\n")
JEST_BOTH = ("FAIL tests/standing.test.js\nFAIL tests/feature.test.js (5.2 s)\n"
             "Test Suites: 2 failed, 2 total\nTests:       2 failed, 2 total\n")
VITEST_ELSEWHERE = (
    " \u276f tests/standing.test.js (1 test | 1 failed) 8ms\n"
    " FAIL  tests/standing.test.js > s\n"
    " \u276f tests/standing.test.js:2:25\n"
    " Test Files  1 failed | 1 passed (2)\n      Tests  1 failed | 1 passed (2)\n")
VITEST_OWN = (" FAIL  tests/feature.test.js > x\n"
              " Test Files  1 failed (1)\n      Tests  1 failed (1)\n")
VITEST_OWN_LOAD = (" FAIL  tests/feature.test.js [ tests/feature.test.js ]\n"
                   " Test Files  1 failed (1)\n      Tests  no tests\n")


@pytest.mark.parametrize("output,named", [
    (JEST_ELSEWHERE, "tests/standing.test.js"),
    (JEST_ELSEWHERE_COLOUR, "tests/standing.test.js"),
    (VITEST_ELSEWHERE, "tests/standing.test.js"),
    # Two failed files, both named, neither in scope.
    ("FAIL tests/a.test.js\nFAIL tests/b.test.js\n"
     "Test Suites: 2 failed, 1 passed, 3 total\nTests:       2 failed, 1 passed, 3 total\n",
     "tests/a.test.js, tests/b.test.js"),
    # Past 20 suites jest repeats each failed file in a closing summary.
    ("FAIL tests/a.test.js\nSummary of all failing tests\nFAIL tests/a.test.js\n"
     "Test Suites: 1 failed, 21 passed, 22 total\nTests:       1 failed, 40 passed, 41 total\n",
     "tests/a.test.js"),
    # A project's display name before the path is kept in what is quoted.
    ("FAIL  client  tests/standing.test.js\n"
     "Test Suites: 1 failed, 1 total\nTests:       1 failed, 1 total\n",
     "client  tests/standing.test.js"),
    # The failure elsewhere is a suite that failed to LOAD: no test failed,
    # a suite did (PR #229 review).
    ("FAIL tests/standing.test.js\n  \u25cf Test suite failed to run\n"
     "Test Suites: 1 failed, 1 passed, 2 total\nTests:       1 passed, 1 total\n",
     "tests/standing.test.js"),
    (" FAIL  tests/standing.test.js [ tests/standing.test.js ]\n"
     " Test Files  1 failed | 1 passed (2)\n      Tests  1 passed (1)\n",
     "tests/standing.test.js"),
    (" FAIL  |unit| tests/standing.test.js > s\n"
     " Test Files  1 failed (1)\n      Tests  1 failed (1)\n", "tests/standing.test.js"),
])
def test_failures_all_named_outside_the_scope_are_refused(output, named):
    assert vc._npm_red_refusal(output, SCOPE) == ("failed-elsewhere", named)


@pytest.mark.parametrize("output", [
    JEST_OWN, JEST_BOTH, VITEST_OWN, VITEST_OWN_LOAD,
    # The runner printed a path relative to its package, or the compiled
    # file: the same test file, by name without extension.
    "FAIL dist/tests/feature.test.cjs\n"
    "Test Suites: 1 failed, 1 total\nTests:       1 failed, 1 total\n",
    # A display name before a scoped file, and a path with a space in it
    # (PR #229 review: the tail alone was captured and read as elsewhere).
    "FAIL  client  tests/feature.test.js\n"
    "Test Suites: 1 failed, 1 total\nTests:       1 failed, 1 total\n",
    "FAIL  client  feature.test.js\n"
    "Test Suites: 1 failed, 1 total\nTests:       1 failed, 1 total\n",
    # More failed suites counted than named: the set is not complete.
    "FAIL tests/standing.test.js\n"
    "Test Suites: 2 failed, 2 total\nTests:       2 failed, 2 total\n",
    # No file line at all (a summary-only reporter).
    "Test Suites: 1 failed, 1 total\nTests:       1 failed, 1 total\n",
    # A monorepo prefix hides the file line from a line-anchored read.
    "pkg:test: FAIL tests/standing.test.js\n"
    "pkg:test: Test Suites: 1 failed, 1 total\npkg:test: Tests:       1 failed, 1 total\n",
    # The same relative path failed in two workspace packages.
    "FAIL tests/standing.test.js\nTest Suites: 1 failed, 1 total\nTests:       1 failed, 1 total\n"
    "FAIL tests/standing.test.js\nTest Suites: 1 failed, 1 total\nTests:       1 failed, 1 total\n",
    # Failure evidence that names no file sits beside it.
    JEST_ELSEWHERE + "\n  1 failing\n",
    JEST_ELSEWHERE + "not ok 1 - x\n",
    JEST_ELSEWHERE + "# fail 1\n",
    JEST_ELSEWHERE + "\u2139 fail 1\n",
    JEST_ELSEWHERE + "1 test failed\n",
    VITEST_ELSEWHERE + " Type Errors  1 failed\n",
    VITEST_ELSEWHERE + "     Errors  1 error\n",
    # npm named two failed packages and one summary explains one of them.
    JEST_ELSEWHERE + "npm error workspace a@1.0.0\nnpm error workspace b@1.0.0\n",
    # mocha names no file.
    "  0 passing (3ms)\n  1 failing\n\n  1) x:\n      at Context.<anonymous> (test/standing.js:2:24)\n",
])
def test_an_incomplete_or_in_scope_failed_set_keeps_the_verdict(output):
    assert vc._npm_red_refusal(output, SCOPE) is None


def test_a_scoped_path_with_a_space_is_in_scope():
    output = ("FAIL tests/my feature.test.js\n"
              "Test Suites: 1 failed, 1 total\nTests:       1 failed, 1 total\n")
    assert vc._npm_failed_files(output) == ["tests/my feature.test.js"]
    assert vc._npm_red_refusal(output, ["tests/my feature.test.js"]) is None
    # And a different file that merely ends in the same words is elsewhere.
    assert vc._npm_red_refusal(output, ["tests/feature.test.js"]) is None
    assert vc._npm_red_refusal(output, ["tests/other.test.js"]) == (
        "failed-elsewhere", "tests/my feature.test.js")


@pytest.mark.parametrize("source,expected", [
    # The failed suite imports the shared spec file the branch changed.
    ("require('./cases/feature.test')\n", None),
    ("test('s', () => { expect([1].length).toBe(2) })\n", ("failed-elsewhere", "tests/standing.test.js")),
])
def test_a_failed_file_that_names_a_scoped_file_keeps_the_verdict(tmp_path, source, expected):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "standing.test.js").write_text(source)
    assert vc._npm_red_refusal(JEST_ELSEWHERE, SCOPE, tmp_path) == expected


def test_a_failed_file_that_cannot_be_opened_keeps_the_verdict(tmp_path):
    """A package-relative path: it could not be checked, so nothing is refused."""
    assert vc._npm_red_refusal(JEST_ELSEWHERE, SCOPE, tmp_path) is None


@pytest.mark.parametrize("output", [
    # Measured, jest 30.5.2 `--bail`: the run stopped before the other files.
    "FAIL tests/standing.test.js\nTest Suites: 1 failed, 1 of 4 total\n"
    "Tests:       1 failed, 1 total\n",
    "FAIL tests/standing.test.js\nTest Suites: 1 failed, 1 passed, 2 of 4 total\n"
    "Tests:       1 failed, 1 passed, 2 total\n",
    # Measured, vitest 4.1.10 `--bail 1`: 1 counted of 4 files.
    " FAIL  tests/standing.test.js > s\n Test Files  1 failed (4)\n"
    "      Tests  1 failed (1)\n",
])
def test_a_run_that_stopped_early_is_not_a_complete_set(output):
    """PR #229 round 2: the branch's own test never ran."""
    assert vc._npm_failed_files(output) is None
    assert vc._npm_red_refusal(output, SCOPE) is None


def test_a_vitest_summary_with_a_skipped_file_is_not_a_complete_set():
    """PR #229 round 3: a skipped file may be one `--bail` cancelled."""
    output = (" FAIL  tests/standing.test.js > s\n"
              " Test Files  1 failed | {} (4)\n      Tests  1 failed (1)\n")
    assert vc._npm_failed_files(output.format("3 skipped")) is None
    assert vc._npm_failed_files(output.format("3 passed")) == ["tests/standing.test.js"]


def _standing(tmp_path, source="test('standing', () => { expect(describe).toBe(2) })\n"):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "standing.test.js").write_text(source)
    return tmp_path


@pytest.mark.parametrize("changed", [[".gitignore"], [".eslintrc", "src/s.js"],
                                     ["src/x.y/.env"], ["be.js"]])
def test_a_changed_file_with_no_name_or_a_short_one_does_not_keep_the_verdict(tmp_path, changed):
    """PR #229 round 3: `.gitignore` has no stem, and an empty name is in
    every source; `s` and `be` are inside `describe`."""
    assert vc._npm_red_refusal(JEST_ELSEWHERE, SCOPE, _standing(tmp_path),
                               changed=changed) == (
        "failed-elsewhere", "tests/standing.test.js")
    assert vc._in_scope(["tests/standing.test.js", "tests/"], changed) == []


def test_a_short_name_as_a_whole_word_of_a_path_still_counts(tmp_path):
    wt = _standing(tmp_path, "require('../src/s')\n")
    assert vc._npm_red_refusal(JEST_ELSEWHERE, SCOPE, wt, changed=["src/s.js"]) is None


def test_a_named_file_outside_the_worktree_is_not_read(tmp_path):
    """PR #229 round 3: the path comes from the runner's output."""
    wt = tmp_path / "wt"
    wt.mkdir()
    (tmp_path / "outside.test.js").write_text("nothing about the scope\n")
    for named in ("../outside.test.js", str(tmp_path / "outside.test.js")):
        output = JEST_ELSEWHERE.replace("tests/standing.test.js", named)
        assert vc._refers_to_scope(wt, [named], SCOPE) is None
        assert vc._npm_red_refusal(output, SCOPE, wt) is None


def test_a_named_file_past_the_read_limit_keeps_the_verdict(tmp_path, monkeypatch):
    wt = _standing(tmp_path)
    monkeypatch.setattr(vc, "_FAILED_SOURCE_READ_LIMIT", 10)
    assert vc._refers_to_scope(wt, ["tests/standing.test.js"], SCOPE) is None


@pytest.mark.parametrize("scope", [
    ["tests/cases/index.js"],                  # loaded as `require('./cases')`
    ["tests/helpers/shared.js"],
    ["tests/feature.test.js", "tests/cases/index.js"],
])
def test_a_scoped_file_the_runner_does_not_run_as_an_entry_keeps_the_verdict(tmp_path, scope):
    """PR #229 round 2: a suite loads it by directory, glob or alias, and
    the runner names the suite."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "standing.test.js").write_text("require('./cases')\n")
    assert vc._npm_red_refusal(JEST_ELSEWHERE, scope, tmp_path) is None


@pytest.mark.parametrize("name", ["tests/feature.spec.mts", "a.test.cjs", "x/y.test.tsx"])
def test_default_entry_names_decide(name):
    assert vc._npm_red_refusal(JEST_ELSEWHERE, [name]) == (
        "failed-elsewhere", "tests/standing.test.js")


def test_a_failed_file_the_branch_changed_is_the_branchs_own(tmp_path):
    """PR #229 round 2: `tests/b.test.mjs` is not a file the kit scopes,
    and it is still the branch's failing test."""
    output = JEST_ELSEWHERE.replace("standing.test.js", "b.test.mjs")
    assert vc._npm_red_refusal(output, SCOPE) == ("failed-elsewhere", "tests/b.test.mjs")
    assert vc._npm_red_refusal(output, SCOPE, changed=["tests/b.test.mjs", "src/x.js"]) is None
    # A changed file the failed suite loads counts too.
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "standing.test.js").write_text("require('../src/widget')\n")
    assert vc._npm_red_refusal(JEST_ELSEWHERE, SCOPE, tmp_path,
                               changed=["src/widget.js"]) is None
    assert vc._npm_red_refusal(JEST_ELSEWHERE, SCOPE, tmp_path,
                               changed=["src/other.js"]) == (
        "failed-elsewhere", "tests/standing.test.js")


def test_mocha_lines_are_unread_when_the_run_is_not_one_mocha_command():
    """PR #229 round 2: `mocha 'unit/**'; playwright test` — the glob
    matched nothing and playwright failed the branch's test."""
    output = 'Error: No test files found: "test/unit"\n\n  1 failed\n'
    assert vc._npm_red_refusal(output) == ("no-run", 'Error: No test files found: "test/unit"')
    assert vc._npm_red_refusal(output, mocha=False) is None
    assert vc._npm_red_refusal(MOCHA_BAD_REPORTER, mocha=False) is None
    # jest's own statement is still read.
    assert vc._npm_red_refusal("No tests found, exiting with code 1\n" + output,
                               mocha=False) == ("no-run", "No tests found, exiting with code")


@pytest.mark.parametrize("output", [
    "Error: No test files found\n    at Object.<anonymous> (src/load.js:3:9)\n",
    "  Error: No test files found\n      at load (src/load.js:3:9)\n",
    "Error: No test files found here either\n",
])
def test_an_uncaught_error_with_mochas_words_is_not_mochas_statement(output):
    """PR #229 round 2: mocha prints its line with no stack."""
    assert vc._npm_no_test_ran(output) is None


def test_without_a_scope_the_failed_set_is_not_read():
    assert vc._npm_red_refusal(JEST_ELSEWHERE) is None


@pytest.mark.parametrize("output,expected", [
    (JEST_BOTH, ["tests/feature.test.js", "tests/standing.test.js"]),
    (VITEST_OWN_LOAD, ["tests/feature.test.js"]),
    ("  1 failing\n", None),
    ("", None),
])
def test_the_failed_set(output, expected):
    assert vc._npm_failed_files(output) == expected


MOCHA_NO_FILES = 'Error: No test files found: "test"\n'
MOCHA_NO_FILES_BARE = "Error: No test files found\n"
MOCHA_BAD_REPORTER = ('\n\u2716 ERROR: TypeError: Could not load reporter "nope":\n\n'
                      " Error: Cannot find module '/p/nope'\n")
MOCHA_BAD_REPORTER_COLOUR = (f'\n{E}[31m\u2716{E}[39m {E}[31mERROR:{E}[39m TypeError: '
                             'Could not load reporter "nope":\n')
MOCHA_SETUP_EXPORT = ("\n\u2716 ERROR: SyntaxError: The requested module '../src/x.js' does "
                      "not provide an export named 'y'\n")
MOCHA_MISSING_REQUIRE = "\n\u2716 ERROR: Error: Cannot find module 'ts-node/register'\nRequire stack:\n"
MOCHA_MISSING_PACKAGE = ("\n\u2716 ERROR: Error [ERR_MODULE_NOT_FOUND]: Cannot find package "
                         "'nope' imported from /p/node_modules/mocha/lib/x.js\n")
MOCHA_LOAD_FAIL = "\n Exception during run: SyntaxError: Missing initializer in const declaration\n"
MOCHA_MISSING_MODULE = ("\n Exception during run: Error: Cannot find module '../src/add'\n"
                        "Require stack:\n- /p/tests/feature.test.js\n")


@pytest.mark.parametrize("output,marker", [
    (MOCHA_NO_FILES, 'Error: No test files found: "test"'),
    (MOCHA_NO_FILES_BARE, "Error: No test files found"),
    (f"{E}[31m{MOCHA_NO_FILES.strip()}{E}[39m\n", 'Error: No test files found: "test"'),
    (MOCHA_BAD_REPORTER, "\u2716 ERROR: TypeError: Could not load reporter"),
    (MOCHA_BAD_REPORTER_COLOUR, "\u2716 ERROR: TypeError: Could not load reporter"),
])
def test_mocha_saying_it_ran_nothing_is_named(output, marker):
    assert vc._npm_no_test_ran(output) == marker


@pytest.mark.parametrize("output", [
    # Any other start-up error may come from a `--require`d setup file that
    # fails on code the branch has not written yet: not read.
    MOCHA_MISSING_REQUIRE, MOCHA_MISSING_PACKAGE, MOCHA_SETUP_EXPORT,
    "\n\u2716 ERROR: TSError: \u2a2f Unable to compile TypeScript:\n",
    # A test file that fails to load is RED, as on jest and vitest.
    MOCHA_LOAD_FAIL, MOCHA_MISSING_MODULE,
    # A failure beside the marker keeps the verdict.
    MOCHA_NO_FILES + "  1 failing\n",
    # vitest's own line is a different marker and is unchanged.
    "Error: No test files found somewhere in a message\n",
    "  at x (Error: No test files found)\n",
])
def test_mocha_output_that_may_be_red_is_not_refused(output):
    assert vc._npm_no_test_ran(output) in (None,)


def test_the_marker_counts_as_a_failed_run_in_a_workspace():
    text = MOCHA_NO_FILES + "npm error workspace a@1.0.0\n"
    assert vc._npm_no_test_ran(text) == 'Error: No test files found: "test"'
    two = text + "npm error workspace b@1.0.0\n"
    assert vc._npm_no_test_ran(two) is None


# ── the gate, at real npm ────────────────────────────────────────────────

needs_npm = pytest.mark.skipif(
    not (shutil.which("npm") and shutil.which("node")),
    reason="needs real npm and node")


def _nm(var: str, binary: str):
    path = os.environ.get(var, "")
    ok = bool(shutil.which("npm") and path and Path(path, ".bin", binary).exists())
    return path, pytest.mark.skipif(
        not ok, reason=f"set {var} to a node_modules holding {binary}")


_JEST_NM, needs_jest = _nm("KIT_JEST_NODE_MODULES", "jest")
_VITEST_NM, needs_vitest = _nm("KIT_VITEST_NODE_MODULES", "vitest")
_MOCHA_NM, needs_mocha = _nm("KIT_MOCHA_NODE_MODULES", "mocha")

J_FAIL = "test('x', () => { expect([1].length).toBe(2) })\n"
J_PASS = "test('x', () => { expect([1].length).toBe(1) })\n"
V_FAIL = "import { test, expect } from 'vitest'\ntest('x', () => { expect([1].length).toBe(2) })\n"
V_PASS = "import { test, expect } from 'vitest'\ntest('x', () => { expect([1].length).toBe(1) })\n"
M_FAIL = "const assert = require('assert')\nit('x', () => { assert.strictEqual(1, 2) })\n"
M_PASS = "const assert = require('assert')\nit('x', () => { assert.strictEqual(1, 1) })\n"
WRAPPER = '#!/bin/sh\nexec node_modules/.bin/mocha "$@"\n'


def _project(tmp_path: Path, pkg: dict, files: dict, node_modules: str = "",
             replay: tuple[str, str, int] | None = None) -> Path:
    """A worktree. `node_modules` links a real runner in; `replay` installs a
    `node_modules/.bin/jest` that prints (stdout, stderr) and exits."""
    wt = tmp_path / "wt" / "issue" / "issue-001-slug"
    wt.mkdir(parents=True)
    for rel, source in files.items():
        path = wt / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
        if rel.endswith(".sh"):
            path.chmod(0o755)
    (wt / "package.json").write_text(json.dumps({"name": "p", "version": "1.0.0", **pkg}))
    if node_modules:
        os.symlink(node_modules, wt / "node_modules")
    elif replay is not None:
        stdout, stderr, code = replay
        fake = wt / "node_modules" / ".bin" / "jest"
        fake.parent.mkdir(parents=True)
        (wt / "out.txt").write_text(stdout)
        (wt / "err.txt").write_text(stderr)
        fake.write_text(f'#!/bin/sh\ncat "{wt}/out.txt"\ncat "{wt}/err.txt" >&2\nexit {code}\n')
        fake.chmod(0o755)
    return wt


def _red(wt: Path, capsys, scope=(OWN,)) -> tuple[bool, str, list]:
    real_run = vc._run
    ran: list = []

    def run(cmd, **kw):
        if cmd[:2] == ["git", "worktree"]:
            return subprocess.CompletedProcess(cmd, 0, f"worktree {wt}\n", "")
        if cmd[:2] == ["git", "diff"]:
            return subprocess.CompletedProcess(cmd, 0, "\n".join(scope) + "\n", "")
        if cmd[:1] == ["git"]:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        ran.append(cmd)
        return real_run(cmd, **kw)

    with patch.object(vc, "_run", side_effect=run), \
         patch.object(vc, "_default_branch", lambda: "main"):
        ok = vc.verify_implement_red("ISSUE-001")
    return ok, capsys.readouterr().out, ran


@pytest.fixture(autouse=True)
def _hermetic_npm(tmp_path_factory, monkeypatch):
    d = tmp_path_factory.mktemp("npmrc")
    (d / "user").write_text("")
    (d / "global").write_text("")
    monkeypatch.setenv("NPM_CONFIG_USERCONFIG", str(d / "user"))
    monkeypatch.setenv("NPM_CONFIG_GLOBALCONFIG", str(d / "global"))
    monkeypatch.delenv("NODE_OPTIONS", raising=False)
    monkeypatch.setenv("FORCE_COLOR", "0")


JEST_PKG = {"scripts": {"test": "jest"}}
STANDING_J = "tests/standing.test.js"


@needs_npm
@pytest.mark.parametrize("stderr", [JEST_ELSEWHERE, JEST_ELSEWHERE_COLOUR])
def test_red_refuses_failures_named_outside_the_scope(tmp_path, capsys, stderr):
    wt = _project(tmp_path, JEST_PKG, {OWN: J_PASS, STANDING_J: J_FAIL},
                  replay=("", stderr, 1))
    ok, out, _ = _red(wt, capsys)
    assert ok is False, out
    assert "names as failed are outside the branch's own delta" in out
    assert "Named as failed: 'tests/standing.test.js'" in out
    assert "PASS: RED" not in out


@needs_npm
def test_red_names_the_scoped_file_the_output_says_failed(tmp_path, capsys):
    wt = _project(tmp_path, JEST_PKG, {OWN: J_FAIL}, replay=("", JEST_BOTH, 1))
    ok, out, _ = _red(wt, capsys)
    assert ok is True, out
    assert "PASS: RED phase — the branch's own tests fail as expected" in out
    assert "output names as failed: 'tests/feature.test.js'" in out
    assert "could not be read" not in out


@needs_npm
@pytest.mark.parametrize("stdout", ["  1 failing\n", "", "not ok 1 - x\n"])
def test_red_says_which_direction_it_chose_when_no_file_is_named(tmp_path, capsys, stdout):
    """SPEC-135: certified, and the output says on what and why. The first
    line no longer claims the branch's own tests failed (ISSUE-119)."""
    wt = _project(tmp_path, JEST_PKG, {OWN: J_FAIL}, replay=(stdout, "", 1))
    ok, out, _ = _red(wt, capsys)
    assert ok is True, out
    first = next(ln for ln in out.splitlines() if ln.startswith("PASS: RED phase"))
    assert "the branch's own tests fail" not in first
    assert "per-file attribution unavailable" in first
    assert "Which test files failed could not be read" in out
    assert "the verdict rests on the exit code" in out
    assert "Certified, not refused, because" in out
    assert "enforced" not in out.lower()


@needs_npm
def test_an_unidentified_runner_gets_the_flag_with_its_own_value(tmp_path, capsys):
    wt = _project(tmp_path, {"scripts": {"test": "./run.sh"}},
                  {OWN: M_FAIL, "run.sh": "#!/bin/sh\necho '  1 failing'\nexit 1\n"})
    ok, out, ran = _red(wt, capsys)
    assert ran[-1] == ["npm", "test", "--", "--passWithNoTests=true", f"./{OWN}"]
    assert "--passWithNoTests: sent as --passWithNoTests=true — runner not identified" in out


@needs_npm
def test_an_identified_jest_gets_the_bare_flag_as_before(tmp_path, capsys):
    wt = _project(tmp_path, JEST_PKG, {OWN: J_FAIL}, replay=("", JEST_OWN, 1))
    ok, out, ran = _red(wt, capsys)
    assert ran[-1] == ["npm", "test", "--", "--passWithNoTests", f"./{OWN}"]
    assert "--passWithNoTests: sent — scripts.test runs jest last" in out


@needs_npm
@pytest.mark.parametrize("script", ["run-p test:unit test:e2e", "./run.sh",
                                    "playwright test && jest"])
def test_beside_another_runner_the_named_files_do_not_decide(tmp_path, capsys, script):
    """PR #229 review: jest names a standing failure and the branch's own
    test fails under a runner the kit does not read. Certified, as before,
    and the PASS says what it read."""
    wt = _project(tmp_path, {"scripts": {"test": script}},
                  {OWN: J_FAIL, STANDING_J: J_FAIL,
                   "out.txt": JEST_ELSEWHERE + "  1 failed\n"})
    replay = f'#!/bin/sh\ncat "{wt}/out.txt" >&2\nexit 1\n'
    (wt / "run.sh").write_text(replay)
    (wt / "run.sh").chmod(0o755)
    bins = wt / "node_modules" / ".bin"
    bins.mkdir(parents=True)
    for name in ("run-p", "jest", "playwright"):
        (bins / name).write_text(replay)
        (bins / name).chmod(0o755)
    ok, out, _ = _red(wt, capsys)
    assert ok is True, out
    assert "names as failed are outside" not in out
    assert "The output names as failed: 'tests/standing.test.js'" in out
    assert "Certified on the exit code, not refused" in out
    assert "could not be read" not in out


@needs_npm
def test_mocha_no_run_beside_another_command_is_certified(tmp_path, capsys):
    out_text = 'Error: No test files found: "test/unit"\n\n  1 failed\n'
    wt = _project(tmp_path, {"scripts": {"test": "./run.sh"},
                             "devDependencies": {"mocha": "^10"}},
                  {OWN: J_FAIL, "out.txt": out_text})
    (wt / "run.sh").write_text(f'#!/bin/sh\ncat "{wt}/out.txt" >&2\nexit 1\n')
    (wt / "run.sh").chmod(0o755)
    ok, out, _ = _red(wt, capsys)
    assert ok is True, out
    assert "says no test ran" not in out


# ── real runners ─────────────────────────────────────────────────────────


@needs_jest
@pytest.mark.parametrize("script", ["jest", "jest #", "jest; true", "jest && true",
                                    "jest | cat"])
@pytest.mark.parametrize("own,expected", [(J_PASS, False), (J_FAIL, True)])
def test_real_jest_script_shapes(tmp_path, capsys, script, own, expected):
    """ISSUE-119's five shapes, with a standing unrelated failure. Scoped
    test passing: never RED. Scoped test failing: always RED — no shape is
    refused outright."""
    wt = _project(tmp_path, {"scripts": {"test": script}},
                  {STANDING_J: J_FAIL, OWN: own}, node_modules=_JEST_NM)
    ok, out, _ = _red(wt, capsys)
    assert ok is expected, out
    if script == "jest #":
        # The scope never reaches jest here (npm appends it after the `#`):
        # the whole suite ran, and the named failed files decide.
        assert ("Named as failed: 'tests/standing.test.js'" in out) is not expected
        assert ("output names as failed: 'tests/feature.test.js'" in out) is expected


@needs_vitest
@pytest.mark.parametrize("own,expected", [(V_PASS, False), (V_FAIL, True)])
def test_real_vitest_scope_lost_to_a_comment(tmp_path, capsys, own, expected):
    wt = _project(tmp_path, {"scripts": {"test": "vitest run #"}},
                  {STANDING_J: V_FAIL, OWN: own}, node_modules=_VITEST_NM)
    ok, out, _ = _red(wt, capsys)
    assert ok is expected, out


@needs_jest
def test_real_jest_scoped_file_that_fails_to_load_beside_a_standing_failure(tmp_path, capsys):
    wt = _project(tmp_path, {"scripts": {"test": "jest #"}},
                  {STANDING_J: J_FAIL,
                   OWN: "const { add } = require('../src/add')\n"
                        "test('x', () => { expect(add(1, 1)).toBe(2) })\n"},
                  node_modules=_JEST_NM)
    ok, out, _ = _red(wt, capsys)
    assert ok is True, out


@needs_mocha
@pytest.mark.parametrize("standing,own,expected", [
    (M_FAIL, M_PASS, False),   # a RED off an unrelated standing failure
    (M_PASS, M_FAIL, True),    # a genuinely failing scoped test
    (M_FAIL, M_FAIL, True),
])
def test_real_mocha_behind_a_wrapper_nothing_names(tmp_path, capsys, standing, own, expected):
    """ISSUE-135: package.json names mocha nowhere, so the flag is sent. On
    mocha 10.8.2 the bare flag took the scope as its value and the default
    spec ran: rows 1 and 2 both came out wrong."""
    wt = _project(tmp_path, {"scripts": {"test": "./run.sh"}},
                  {"run.sh": WRAPPER, "test/standing.js": standing, OWN: own},
                  node_modules=_MOCHA_NM)
    ok, out, _ = _red(wt, capsys)
    assert ok is expected, out


@needs_mocha
def test_real_mocha_that_cannot_start_is_refused(tmp_path, capsys):
    wt = _project(tmp_path, {"scripts": {"test": "mocha"},
                             "mocha": {"reporter": "nope-not-a-reporter"}},
                  {OWN: M_FAIL}, node_modules=_MOCHA_NM)
    ok, out, _ = _red(wt, capsys)
    assert ok is False, out
    assert "but its output says no test ran" in out


@needs_jest
def test_real_jest_standing_suite_that_fails_to_load_is_not_red(tmp_path, capsys):
    """PR #229 review: the failure elsewhere is a load failure, so jest
    counts a failed SUITE and no failed test."""
    wt = _project(tmp_path, {"scripts": {"test": "jest #"}},
                  {STANDING_J: "const { gone } = require('../src/gone')\n"
                               "test('s', () => { expect(gone()).toBe(1) })\n",
                   OWN: J_PASS}, node_modules=_JEST_NM)
    ok, out, _ = _red(wt, capsys)
    assert ok is False, out
    assert "Named as failed: 'tests/standing.test.js'" in out


@needs_jest
def test_real_jest_suite_that_imports_the_changed_shared_spec_is_red(tmp_path, capsys):
    """PR #229 review: the branch's failing case lives in a file another
    suite loads, and jest names the suite."""
    shared = "tests/cases/login.cases.js"
    wt = _project(tmp_path, {"scripts": {"test": "jest #"}},
                  {shared: "test('login', () => { expect([1].length).toBe(2) })\n",
                   "tests/suite.test.js": "require('./cases/login.cases')\n"},
                  node_modules=_JEST_NM)
    ok, out, _ = _red(wt, capsys, scope=(shared,))
    assert ok is True, out
    assert "The output names as failed: 'tests/suite.test.js'" in out


@needs_jest
def test_real_jest_bail_on_a_standing_failure_is_certified(tmp_path, capsys):
    """PR #229 round 2: `bail` stopped the run on a standing failure; which
    of the branch's tests would have failed is not known."""
    wt = _project(tmp_path, {"scripts": {"test": "jest -i --bail #"}},
                  {"tests/a_standing.test.js": J_FAIL, OWN: J_FAIL,
                   "tests/z.test.js": J_PASS}, node_modules=_JEST_NM)
    ok, out, _ = _red(wt, capsys)
    assert "names as failed are outside" not in out, out
    assert ok is True, out


@needs_jest
def test_real_jest_changed_mjs_test_is_the_branchs_own(tmp_path, capsys):
    mjs = "tests/b.test.mjs"
    wt = _project(tmp_path, {"scripts": {"test": "jest #"},
                             "jest": {"testMatch": ["**/*.test.js", "**/*.test.mjs"],
                                      "transform": {}}},
                  {OWN: J_PASS, mjs: "test('b', () => { expect([1].length).toBe(2) })\n"},
                  node_modules=_JEST_NM)
    ok, out, _ = _red(wt, capsys, scope=(OWN, mjs))
    assert ok is True, out
    assert "names as failed are outside" not in out


@needs_mocha
@pytest.mark.parametrize("source", [
    M_FAIL,
    # TDD's first RED: the module is not written yet.
    "const assert = require('assert')\nconst { add } = require('../src/add')\n"
    "it('x', () => { assert.strictEqual(add(1, 1), 2) })\n",
])
def test_real_mocha_red_is_certified(tmp_path, capsys, source):
    wt = _project(tmp_path, {"scripts": {"test": "mocha"}}, {OWN: source},
                  node_modules=_MOCHA_NM)
    ok, out, _ = _red(wt, capsys)
    assert ok is True, out
    assert "Which test files failed could not be read" in out
