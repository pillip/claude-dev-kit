"""ISSUE-177: `_has_real_tests` needs a JS/TS assertion in CALL form —
`expect(`, `assert.equal(`, `x.should…` — not the bare word, which an import
binding, a comment or a test's name also carries.

Before: the search ran over the whole file text, so an empty
`test('x', async () => {})` under `import { test, expect } from
'@playwright/test'` passed `implement/tests-written`, and so did a file whose
only `expect` sat in `// TODO expect`.

Measured over this repository's own suite: the 134 JS/TS reads it makes
return the same verdict before and after.

Not closed: a call written inside a comment (`/* expect(x).toBe(1) */`)
still counts. Removing comments needs a JS lexer — regex literals, JSX text
and semicolon-free code each made a stripping scanner erase real
assertions (PR #219 review), which is worse than the hole.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402


def _verdict(tmp_path: Path, name: str, content: str) -> bool:
    (tmp_path / name).write_text(content)
    return vc._has_real_tests(name, str(tmp_path))


@pytest.mark.parametrize("name,content", [
    ("e2e/imp.test.ts",
     "import { test, expect } from '@playwright/test';\n"
     "test('x', async ({ page }) => {});\n"),
    ("e2e/multi.test.ts",
     "import {\n  test,\n  expect,\n} from '@playwright/test';\ntest('x', async () => {});\n"),
    ("a.test.ts", "import expect from 'expect';\ntest('x', () => {});\n"),
    ("a.test.ts", "import 'should';\nit('x', () => {});\n"),
    ("a.test.ts", "// TODO expect\ntest('x', () => {});\n"),
    ("a.test.ts", "test('should expect a toast', () => {});\n"),
    ("a.test.ts", 'test("toBe or not", () => {});\n'),
    ("a.test.ts", "test(`expect ${1}`, () => {});\n"),
    ("a.test.ts", "test('x', () => {}); // expect a toBe and toEqual here\n"),
    # PR #219 review round 2: setup calls and module paths are not assertions
    ("a.test.js", "const chai = require('chai'); chai.should();\nit('x', () => {});\n"),
    ("a.test.js", "require('chai').should();\nit('x', () => {});\n"),
    ("a.test.ts", "expect.extend(matchers);\nit('x', () => {});\n"),
    ("a.test.ts", "expect.addSnapshotSerializer(s);\nit('x', () => {});\n"),
    ("a.test.ts", "import expect from 'expect.js';\nit('x', () => {});\n"),
    ("a.test.ts", "import { ok } from './helpers/assert.js';\nit('x', () => {});\n"),
    ("a.test.ts", "// returns what you'd expect.\ntest('x', () => {})\n"),
    ("a.test.ts", "test('should (eventually) work', () => {})\n"),
    ("a.test.ts", "test('expect(x) works', () => {})\n"),
    ("a.test.ts", "// see expectType<string> docs\ntest('x', () => {})\n"),
    ("a.test.ts", "// works as expected\ntest('x', () => {})\n"),
    ("a.test.ts", "// TODO a.toBe(1)\ntest('x', () => {})\n"),
    ("a.test.js", "const { expect } = require('chai');\nit('x', () => {});\n"),
    ("a.test.js", "var assert = require(\"assert\");\nit('x', () => {});\n"),
])
def test_an_assertion_word_outside_the_code_is_not_an_assertion(
        tmp_path, name, content):
    (tmp_path / "e2e").mkdir(exist_ok=True)
    assert _verdict(tmp_path, name, content) is False


@pytest.mark.parametrize("content", [
    "import { test, expect } from '@playwright/test';\n"
    "test('x', async ({ page }) => {\n"
    "  await page.goto('http://localhost:3000'); await expect(page).toHaveTitle(/App/);\n"
    "});\n",
    "import assert from 'node:assert';\nimport test from 'node:test';\n"
    "test('x', () => { assert.equal(1, 2); });\n",
    "const { expect } = require('chai');\nit('x', () => { expect(1).to.equal(2); });\n",
    "require('should');\nit('x', () => { (1).should.equal(2); });\n",
    "describe.each`\n a | b\n`('t', () => { it('x', () => { expect(1).toBe(2) }) })\n",
    "it('it\\'s ok', () => { expect(\"a\\\"b\").toBe('x') })\n",
    "it('a', () => {\n  const s = 'x // y'; expect(s).toBe('z');\n});\n",
    "it('a', () => {\n  /* setup */ expect(1).toBe(2);\n});\n",
    "test('a', () => { expect(1).toBe(2) }) // trailing comment\n",
    "// a leading comment\nit('a', () => { expect(1).toBe(2) })\n",
    "it('a', () => { /* a *//* b */ expect(1).toBe(2) })\n",
    "it('a', () => { x/**/assert(y) })\n",
])
def test_an_assertion_in_the_code_still_counts(tmp_path, content):
    assert _verdict(tmp_path, "a.test.ts", content) is True


@pytest.mark.parametrize("name,content", [
    # PR #219 review: real tests a stripping scanner refused
    ("a.test.js", "let x\nit('a', function () { expect(1).toBe(1) })\nconst y = require('z')\n"),
    ("a.test.ts", "const re = /^\\/*api/\nit('b', () => { expect('/api').toMatch(re) })\n"),
    ("a.test.ts", "it('a', () => { const r = /\\/\\//; expect(r).toBeTruthy() })\n"),
    ("a.test.tsx", "it('a', () => { render(<p>Don't</p>); expect(screen).toBeTruthy() })\n"),
    ("a.test.ts", "const r = /`/\nit('a', () => { expect(r).toBeTruthy() })\n"),
    ("a.test.ts", "expectType<string>(f())\ntest('t', () => {})\n"),
    ("a.test.ts", "import test from 'node:test';\ntest('t', (t) => { t.assert.equal(1, 1) })\n"),
    ("a.test.js", "it('a', () => { should(x).be.ok() })\n"),
    # PR #219 review round 2
    ("a.test.ts", "test('t', () => { expectType<Promise<string>>(load()) })\n"),
    ("a.test.ts", "test('t', () => { expectType<Record<string, number>>(x) })\n"),
    ("a.test.ts", "test('t', () => { expectType<() => void>(fn) })\n"),
    ("a.test.ts", "it('x', () => { run(({expectObservable}) => { expectObservable(s).toBe('a|') }) })\n"),
    ("a.test.ts", "it('x', () => { return expectSaga(s).put(a).run() })\n"),
    ("a.test.ts", "it('x', () => { check(v).not.toBe(1) })\n"),
    ("a.test.ts", "it('x', async () => { await waitFor(p).resolves.toEqual(1) })\n"),
    ("a.test.ts", "Deno.test('x', () => { assertEquals(1, 2) })\n"),
    ("a.test.ts", "it('x', () => { expect.assertions(1); f() })\n"),
    ("a.test.js", "it('x', () => { x.should.equal(1) })\n"),
])
def test_a_real_assertion_in_any_shape_still_counts(tmp_path, name, content):
    assert _verdict(tmp_path, name, content) is True


def test_the_classifier_and_the_quality_check_read_the_same_text(tmp_path):
    """PR #219 review: a helper under tests/ that `_defines_test_functions`
    counts must not be refused by a check reading a different text."""
    (tmp_path / "tests").mkdir()
    body = "// call inside test(...) bodies\nexport const ok = (r) => expect(r.ok).toBe(true)\n"
    (tmp_path / "tests" / "helpers.ts").write_text(body)
    assert vc._has_real_tests("tests/helpers.ts", str(tmp_path)) is True


def test_python_files_are_unchanged(tmp_path):
    assert _verdict(tmp_path, "test_a.py",
                    "# assert\ndef test_a():\n    assert 1 == 2\n") is True
