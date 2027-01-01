"""ISSUE-149 (SPEC-149): a JS/TS test file whose expectations are all over
literals asserts nothing about any subject.

The boundary, stated: an expectation is "over literals" when every operand
is a keyword constant, a number, a string or a template without `${}`, an
array of those, or arithmetic between them. One identifier, call, regex or
object with keys anywhere in the statement and it is not on the whitelist;
the file then keeps the word search's verdict, as every file did before.
A literal behind a name (`const t = true; expect(t)…`) is therefore NOT
refused. That is the accepted trade-off, measured in the SPEC.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402

TAUTOLOGICAL = {
    "the issue's own example":
        "describe('chat', () => {\n  it('works', () => { expect(true).toBe(true); });\n});\n",
    "numbers": "test('a', () => { expect(1).toBe(1) })\n",
    "a failing literal is as empty as a passing one":
        "test('a', () => { expect(1).toBe(2) })\n",
    "empty array and arithmetic":
        "it('a', () => { expect([]).toEqual([]); expect(1 + 1).toBe(2); });\n",
    "array of literals": "it('a', () => { expect([1, 'b', null]).toEqual([1, 'b', null]); });\n",
    "strings and a plain template": "it('a', () => { expect('x').toBe(\"x\"); expect(`y`).toBe(`y`); });\n",
    "negation": "it('a', async () => { await expect('a').not.toBe('b'); });\n",
    "a matcher with no argument": "it('a', () => { expect(true).toBeTruthy(); expect(null).toBeNull() });\n",
    "chai property chain":
        "import { expect } from 'chai';\nit('a', function () { expect(true).to.be.true; });\n",
    "chai called chain": "const { expect } = require('chai');\nit('x', () => { expect(1).to.equal(1); });\n",
    "node assert":
        "const assert = require('node:assert');\n"
        "test('a', () => { assert.equal(1, 1); assert(true); assert.ok(true, 'fine'); });\n",
    "assert.strictEqual over arithmetic":
        "import assert from 'node:assert';\nit('a', () => { assert.strictEqual(1 + 1, 2); });\n",
    "comments do not count": "// expect(add(1, 2)).toBe(3)\nit('a', () => { /* real soon */ expect(2).toBe(2); });\n",
    "vitest import": "import { expect, test } from 'vitest';\n\ntest('placeholder test', () => {\n  expect(2).toBe(2);\n});\n",
    # PR #235 review: the same tautology in its other common forms
    "a concise arrow body": "describe('chat', () => { it('works', () => expect(true).toBe(true)); });\n",
    "an async concise arrow, with a timeout": "test('a', async () => expect(1).toBe(1), 5000)\n",
    "a returned expectation": "it('a', () => { return expect(true).toBe(true); });\n",
    "a comparison of literals as the actual": "it('a', () => { expect(1 === 1).toBe(true); expect(2 > 1).toBe(true) });\n",
    "a negated literal": "it('a', () => { expect(!false).toBe(true); expect(!!1).toBeTruthy(); });\n",
    "decimals and exponents": "it('a', () => { expect(1.5).toBeCloseTo(1.5); expect(-2e3).toBe(-2000); expect(.5).toBe(0.5) });\n",
    "assert.strict": "const assert = require('assert');\nit('a', () => { assert.strict.equal(1, 1); });\n",
    "undefined, NaN, bigint, hex": "it('a', () => { expect(undefined).toBe(undefined); expect(NaN).toBeNaN(); expect(10n).toBe(0xa); });\n",
}

REAL = {
    "a value the file computed": "it('a', () => { const x = f(); expect(x).toBe(1); });\n",
    "a call as the actual": "it('a', () => { expect(add(1, 2)).toBe(3); });\n",
    "an identifier as the expected": "it('a', () => { expect(1).toBe(ONE); });\n",
    "an imported subject":
        "import { add } from './add';\ndescribe('add', () => { it('adds', () => { expect(add(1, 2)).toBe(3); }); });\n",
    "a property of a literal": "it('a', () => { expect([1].length).toBe(1); });\n",
    "a method on a literal": "it('a', () => { expect('ab'.toUpperCase()).toBe('AB'); });\n",
    "a regex matcher argument": "it('a', () => { expect('abc').toMatch(/a/); });\n",
    "an interpolated template": "it('a', () => { expect(`${x}`).toBe('1'); });\n",
    "a thrower": "it('a', () => { expect(() => f()).toThrow(); });\n",
    "an object with keys": "it('a', () => { expect({a: 1}).toEqual({a: 1}); });\n",
    "a side effect before the literal": "it('a', () => { render(); expect(true).toBe(true); });\n",
    "one real test beside a literal one":
        "it('a', () => { expect(true).toBe(true); });\nit('b', () => { expect(g()).toBe(2); });\n",
    "a playwright fixture":
        "import { test, expect } from '@playwright/test';\n"
        "test('x', async ({ page }) => { await expect(page).toHaveTitle(/App/); });\n",
    "an identifier that starts like a keyword": "it('a', () => { expect(trueValue).toBe(true); });\n",
    "a literal argument to a helper": "it('a', () => { expectToast('saved'); expect(1).toBe(1); });\n",
    # PR #235 review: a matcher this does not know may be the subject, or
    # may read the world; a number is not a run of word characters.
    "a custom matcher on literals":
        "it('a', () => { expect(100).toBeWithinRange(90, 110); expect(101).not.toBeWithinRange(0, 100); })\n",
    "a chai plugin that reads the filesystem":
        "const { expect } = require('chai');\nit('a', () => { expect('dist/index.js').to.be.a.file(); });\n",
    "a chai-assert plugin method":
        "const { assert } = require('chai');\nit('a', () => { assert.isFile('dist/index.js'); });\n",
    "a property of a number": "it('a', () => { expect(1.5.constructor.name).toBe('Number'); })\n",
    "a prototype extension on a number": "it('a', () => { expect(5..isEven).toBe(false); })\n",
    "a promise matcher": "it('a', () => { return expect(1).resolves.toBe(1); });\n",
    "a snapshot": "it('a', () => { expect('x').toMatchSnapshot(); });\n",
    "a concise arrow with a call": "it('a', () => expect(f()).toBe(1));\n",
    "a concise arrow with a custom matcher": "it('a', () => expect(1).toBeOdd());\n",
    "a chai property called as a plugin": "it('a', () => { expect('x').to.be.ok.and.valid; });\n",
    # The accepted boundary: a literal behind a name is not seen.
    "a literal behind a name": "it('a', () => { const t = true; expect(t).toBe(true); });\n",
    "typed expectation": "it('a', () => { expect<number>(1).toBe(1); });\n",
    "an import of a local module": "import './setup';\nit('a', () => { expect(1).toBe(1); });\n",
    "a hook": "beforeEach(() => { reset(); });\nit('a', () => { expect(1).toBe(1); });\n",
}


def _verdict(tmp_path: Path, content: str, refuse: bool = True) -> bool:
    (tmp_path / "a.test.ts").write_text(content)
    return vc._has_real_tests("a.test.ts", str(tmp_path), refuse_empty_js=refuse)


@pytest.mark.parametrize("label", sorted(TAUTOLOGICAL))
def test_expectations_over_literals_assert_nothing(tmp_path, label):
    assert _verdict(tmp_path, TAUTOLOGICAL[label]) is False
    assert vc._js_nothing_asserted(TAUTOLOGICAL[label]) == "literals"


@pytest.mark.parametrize("label", sorted(TAUTOLOGICAL))
def test_without_the_own_delta_flag_the_verdict_is_the_word_searchs(tmp_path, label):
    """`review/test-quality` reads the whole worktree and never refuses a
    placeholder main already holds (ISSUE-177's rule, kept)."""
    assert _verdict(tmp_path, TAUTOLOGICAL[label], refuse=False) is True


@pytest.mark.parametrize("label", sorted(REAL))
def test_anything_else_keeps_its_verdict(tmp_path, label):
    assert vc._js_nothing_asserted(REAL[label]) is None
    assert _verdict(tmp_path, REAL[label]) is True


def test_an_empty_file_of_tests_is_still_reported_as_empty():
    assert vc._js_nothing_asserted("it('todo', () => {});\n") == "empty"
    assert vc._js_nothing_asserted("") is None


@pytest.mark.parametrize("content", [
    "it('todo', () => {});\nit('a', () => { expect(0).toBe(0); });\n",
    "it('a', () => { expect(0).toBe(0); });\nit('todo', () => {});\n",
    "it('t1', () => {}); it('t2', () => {}); it('a', () => expect(0).toBe(0))\n",
    "describe('d', () => { it('a', () => { expect(0).toBe(0) }); it('todo', () => { /* soon */ }) })\n",
])
def test_an_empty_test_beside_a_literal_one_is_a_literal_only_file(tmp_path, content):
    """Refused alone, excused beside a real test. Reading it as "empty"
    (PR #235 review round 4) blocked a branch that touched such a file and
    added a real test, which 0.13.8 passed (round 6)."""
    assert vc._js_nothing_asserted(content) == "literals"
    assert _verdict(tmp_path, content) is False
    (tmp_path / "todo.test.ts").write_text(content)
    assert vc._excuse_literal_only(["todo.test.ts"], ["todo.test.ts", "real.test.ts"],
                                   str(tmp_path)) == ([], ["todo.test.ts"])


def test_a_long_literal_file_is_read_in_linear_time(tmp_path):
    import time
    body = "it('a', () => { " + "expect(1 + 1).toBe(2); " * 4000 + "});\n"
    start = time.perf_counter()
    assert vc._js_nothing_asserted(body) == "literals"
    assert vc._js_nothing_asserted(body.replace("});", "expect(1 + 1).toBe(x) });")) is None
    assert time.perf_counter() - start < 5


@pytest.mark.parametrize("shape", [
    "it('a', () => {{ expect([{ws}x]).toBe(1) }})",
    "it('a', () => {{ expect([1{ws}x]).toBe(1) }})",
    "it('a', () => {{ expect(1).toBe({ws}x) }})",
    "it('a', () => {{ expect(1).toBe(1{ws}x) }})",
    "it('a', () => {{ expect(1).toEqual([{ws}x]) }})",
    "it('a', () => {{ expect({ws}x).toBe(1) }})",
    "it('a', () => {{ expect(1{ws}x).toBe(1) }})",
    "it('a', () => {{ expect(1){ws}x }})",
    "it('a', () => {{ expect(1).{ws}x }})",
    "it('a', () => {{ assert({ws}x) }})",
    "it('a', () => expect(1).toBe(1){ws}x)",
    "it('a', () => expect(1).toBe(1), 5{ws}x)",
    "it('a', () =>{ws}x)",
    "it('a', () => {{ expect(!{ws}!{ws}x).toBe(1) }})",
    "it('a', () => {{ return{ws}x }})",
])
def test_a_run_of_whitespace_is_read_in_linear_time(shape):
    """PR #235 review round 4: `expect([` + 4000 spaces + `x])` took 39 s.
    In a child process with a timeout, so a regression fails this test
    instead of hanging the suite: `re` cannot be interrupted from inside."""
    probe = (
        "import sys, time; sys.path.insert(0, sys.argv[1])\n"
        "import verify_checkpoint as vc\n"
        "for ws in (' ' * 200000, '\\n' * 200000, ' \\t' * 100000):\n"
        "    start = time.perf_counter()\n"
        "    assert vc._js_nothing_asserted(sys.argv[2].format(ws=ws)) is None\n"
        "    assert time.perf_counter() - start < 2\n")
    scripts = str(Path(__file__).resolve().parents[1] / "scripts")
    try:
        result = subprocess.run([sys.executable, "-c", probe, scripts, shape],
                                capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        pytest.fail(f"not linear: {shape}")
    assert result.returncode == 0, result.stderr[-400:]


# ── the gates, real git ───────────────────────────────────────────────────

def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=repo, check=True, capture_output=True, text=True).stdout


def _branch(tmp_path: Path, files: dict) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "package.json").write_text('{"name": "p", "scripts": {"test": "vitest run"}}\n')
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    wt = tmp_path / "wt" / "issue-001-x"
    _git(repo, "worktree", "add", "-q", "-b", "issue/ISSUE-001-x", str(wt), "HEAD")
    for rel, source in files.items():
        (wt / rel).parent.mkdir(parents=True, exist_ok=True)
        (wt / rel).write_text(source)
    _git(wt, "add", "-A")
    _git(wt, "commit", "-q", "-m", "tests")
    return repo


def test_tests_written_refuses_a_file_that_compares_two_literals(tmp_path, capsys, monkeypatch):
    """AC 2, with the issue's own file."""
    repo = _branch(tmp_path, {"e2e/chat.test.ts": TAUTOLOGICAL["the issue's own example"]})
    monkeypatch.chdir(repo)
    assert vc.verify_implement_tests_written("ISSUE-001") is False
    out = capsys.readouterr().out
    assert "FAIL: test files exist but contain no real assertions: e2e/chat.test.ts" in out
    assert "In e2e/chat.test.ts every expectation compares literals" in out


def test_tests_written_passes_a_file_asserting_on_a_computed_value(tmp_path, capsys, monkeypatch):
    """AC 3."""
    repo = _branch(tmp_path, {"e2e/chat.test.ts": REAL["a value the file computed"]})
    monkeypatch.chdir(repo)
    assert vc.verify_implement_tests_written("ISSUE-001") is True, capsys.readouterr().out
    assert "compares literals" not in capsys.readouterr().out


def test_the_note_names_only_the_literal_files(tmp_path, capsys, monkeypatch):
    repo = _branch(tmp_path, {
        "a.test.ts": TAUTOLOGICAL["numbers"], "b.test.ts": "it('todo', () => {});\n"})
    monkeypatch.chdir(repo)
    assert vc.verify_implement_tests_written("ISSUE-001") is False
    out = capsys.readouterr().out
    assert "no real assertions: a.test.ts, b.test.ts" in out
    assert "In a.test.ts every expectation compares literals" in out


SMOKE = "test('toolchain', () => { expect(1 + 1).toBe(2) })\n"


def test_a_literal_smoke_test_beside_a_real_test_does_not_block(tmp_path, capsys, monkeypatch):
    """PR #235 review round 2: a branch that touches an existing smoke test
    and adds real tests failed on the smoke test."""
    repo = _branch(tmp_path, {"tests/smoke.test.ts": SMOKE,
                              "tests/feature.test.ts": REAL["a call as the actual"]})
    monkeypatch.chdir(repo)
    assert vc.verify_implement_tests_written("ISSUE-001") is True
    out = capsys.readouterr().out
    assert ("NOTE: tests/smoke.test.ts compares only literals and was not "
            "counted as a test.") in out
    assert "PASS: 1 test file(s) with real assertions: tests/feature.test.ts" in out


@pytest.mark.parametrize("other", ["it('todo', () => {});\n", "test('b', () => { expect(2).toBe(2) })\n"])
def test_a_literal_file_beside_only_hollow_files_is_refused(tmp_path, capsys, monkeypatch, other):
    repo = _branch(tmp_path, {"tests/smoke.test.ts": SMOKE, "tests/other.test.ts": other})
    monkeypatch.chdir(repo)
    assert vc.verify_implement_tests_written("ISSUE-001") is False
    out = capsys.readouterr().out
    assert "no real assertions: tests/other.test.ts, tests/smoke.test.ts" in out
    assert "was not counted" not in out


def test_an_empty_test_file_is_never_excused(tmp_path, capsys, monkeypatch):
    """ISSUE-177's rule, unchanged: the excuse is for literal-only files."""
    repo = _branch(tmp_path, {"tests/empty.test.ts": "it('todo', () => {});\n",
                              "tests/feature.test.ts": REAL["a call as the actual"]})
    monkeypatch.chdir(repo)
    assert vc.verify_implement_tests_written("ISSUE-001") is False
    assert "no real assertions: tests/empty.test.ts" in capsys.readouterr().out


def test_red_does_not_run_an_excused_file(tmp_path, capsys, monkeypatch):
    """A failing literal must not be what certifies RED: the excused file
    leaves the scope npm is handed."""
    repo = _branch(tmp_path, {"tests/smoke.test.ts": "test('t', () => { expect(1).toBe(2) })\n",
                              "tests/feature.test.ts": REAL["a call as the actual"]})
    monkeypatch.chdir(repo)
    handed = []
    real = vc._run

    def run(cmd, **kw):
        if cmd[0] in ("npm", "npx"):
            handed.append(list(cmd))
            return subprocess.CompletedProcess(cmd, 1, "", "")
        return real(cmd, **kw)

    monkeypatch.setattr(vc, "_run", run)
    vc.verify_implement_red("ISSUE-001")
    out = capsys.readouterr().out
    assert "NOTE: tests/smoke.test.ts compares only literals" in out
    assert handed, out
    words = " ".join(word for cmd in handed for word in cmd)
    assert "feature.test.ts" in words and "smoke.test.ts" not in words, handed


EXCUSED_RED = {
    # delta, changed source, what jest names as failed, certified?
    "the excused file alone fails":
        ({"tests/smoke.test.ts": "test('t', () => { expect(1).toBe(2) })\n"},
         ["tests/smoke.test.ts"], False),
    "its name matches a real test in another directory":
        ({"e2e/feature.test.ts": "test('t', () => { expect(1).toBe(2) })\n"},
         ["e2e/feature.test.ts"], False),
    "its text names a changed source file":
        ({"tests/smoke.test.ts": "describe('chat', () => { test('t', () => { expect(1).toBe(2) }) })\n",
          "src/chat.ts": "export const chat = 1\n"},
         ["tests/smoke.test.ts"], False),
    "the real test fails beside it":
        ({"tests/smoke.test.ts": "test('t', () => { expect(1).toBe(2) })\n"},
         ["tests/feature.test.ts", "tests/smoke.test.ts"], True),
    "only the real test fails":
        ({"tests/smoke.test.ts": "test('t', () => { expect(1).toBe(1) })\n"},
         ["tests/feature.test.ts"], True),
}


@pytest.mark.parametrize("case", sorted(EXCUSED_RED))
def test_an_excused_failing_literal_cannot_certify_red(case, tmp_path, capsys, monkeypatch):
    """PR #235 review rounds 3 and 4: the project's script (`jest tests`,
    `jest`) still ran the excused file, and its failure counted as the
    branch's own — by path, by file name, or by a word in its text."""
    files, failed, certified = EXCUSED_RED[case]
    repo = _branch(tmp_path, {**files, "tests/feature.test.ts": REAL["a call as the actual"]})
    wt = tmp_path / "wt" / "issue-001-x"
    (wt / "package.json").write_text('{"name": "p", "scripts": {"test": "jest"}}\n')
    monkeypatch.chdir(repo)
    everything = sorted(f for f in [*files, "tests/feature.test.ts"] if ".test." in f)
    jest = "".join(f"{'FAIL' if f in failed else 'PASS'} {f}\n" for f in everything)
    jest += (f"\nTest Suites: {len(failed)} failed, "
             + (f"{len(everything) - len(failed)} passed, " if len(everything) > len(failed) else "")
             + f"{len(everything)} total\nTests:       {len(failed)} failed, {len(everything)} total\n")
    real = vc._run

    def run(cmd, **kw):
        if cmd[0] in ("npm", "npx"):
            return subprocess.CompletedProcess(cmd, 1, "", jest)
        return real(cmd, **kw)

    monkeypatch.setattr(vc, "_run", run)
    verdict = vc.verify_implement_red("ISSUE-001")
    out = capsys.readouterr().out
    assert verdict is certified, out
    if not certified:
        assert ("every test file its output names as failed compares only "
                "literals and was not counted as a test") in out, out
        assert f"Named as failed: '{failed[0]}'." in out, out


def test_the_refusal_needs_the_exact_excused_path():
    """A failed file that is not exactly an excused path keeps the old
    reading: this filter may only remove a PASS it can attribute."""
    out = ("FAIL packages/a/tests/smoke.test.ts\n\nTest Suites: 1 failed, 1 total\n"
           "Tests:       1 failed, 1 total\n")
    scope = ("tests/feature.test.ts",)
    assert vc._npm_red_refusal(out, scope, excused=["tests/smoke.test.ts"]) == \
        vc._npm_red_refusal(out, scope)
    assert vc._npm_red_refusal(out.replace("packages/a/", "./"), scope,
                               excused=["tests/smoke.test.ts"])[0] == "failed-excused"


def test_excuse_literal_only_counts_other_evidence(tmp_path, capsys):
    (tmp_path / "a.test.ts").write_text(SMOKE)
    assert vc._excuse_literal_only(["a.test.ts"], ["a.test.ts"], str(tmp_path)) == (
        ["a.test.ts"], [])
    assert vc._excuse_literal_only(["a.test.ts"], ["a.test.ts"], str(tmp_path),
                                   other_evidence=True) == ([], ["a.test.ts"])


def test_excuse_literal_only_directly(tmp_path, capsys):
    (tmp_path / "a.test.ts").write_text(SMOKE)
    (tmp_path / "b.test.ts").write_text("it('todo', () => {});\n")
    every = ["a.test.ts", "b.test.ts", "c.test.ts"]
    assert vc._excuse_literal_only(["a.test.ts", "b.test.ts"], every, str(tmp_path)) == (
        ["b.test.ts"], ["a.test.ts"])
    assert vc._excuse_literal_only(["a.test.ts", "b.test.ts"], every[:2], str(tmp_path)) == (
        ["a.test.ts", "b.test.ts"], [])
    assert vc._excuse_literal_only(["b.test.ts"], every, str(tmp_path)) == (["b.test.ts"], [])
    assert vc._excuse_literal_only([], every, str(tmp_path)) == ([], [])


def test_red_refuses_it_before_running_anything(tmp_path, capsys, monkeypatch):
    repo = _branch(tmp_path, {"a.test.ts": TAUTOLOGICAL["a failing literal is as empty as a passing one"]})
    monkeypatch.chdir(repo)
    ran = []
    real = vc._run

    def run(cmd, **kw):
        ran.append(cmd[0])
        return real(cmd, **kw)

    monkeypatch.setattr(vc, "_run", run)
    assert vc.verify_implement_red("ISSUE-001") is False
    out = capsys.readouterr().out
    assert "FAIL: test files have no real assertions: a.test.ts" in out
    assert "every expectation compares literals" in out
    assert "npm" not in ran and "npx" not in ran


def test_the_note_gives_no_advice(capsys, tmp_path):
    """The note states a fact and stops: advice on what to write instead is
    replayed literally by the agent that reads it."""
    (tmp_path / "a.test.ts").write_text(TAUTOLOGICAL["numbers"])
    vc._print_literal_only_note(["a.test.ts", "missing.test.ts", "x.py"], str(tmp_path))
    out = capsys.readouterr().out
    assert out == ("  In a.test.ts every expectation compares literals "
                   "(`expect(true).toBe(true)`), which holds or fails whatever the "
                   "code under test does.\n")
    vc._print_literal_only_note(["x.py"], str(tmp_path))
    assert capsys.readouterr().out == ""
