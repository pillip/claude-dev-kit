"""ISSUE-177: a JS/TS test file that is nothing but imports, comments,
`describe` wrappers and EMPTY tests is hollow, whatever assertion words its
imports, comments or titles carry.

Before: the word search ran over the whole file text, so an empty
`test('x', async () => {})` under `import { test, expect } from
'@playwright/test'` passed `implement/tests-written`, and so did a file whose
only `expect` sat in `// TODO expect`.

Any other file keeps main's verdict: the refusal is a whitelist of
statements (PR #219 review round 16), and the rows below pin both sides.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402


def _verdict(tmp_path: Path, name: str, content: str) -> bool:
    (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / name).write_text(content)
    return vc._has_real_tests(name, str(tmp_path))


@pytest.mark.parametrize("name,content", [
    ("e2e/imp.test.ts",
     "import { test, expect } from '@playwright/test';\n"
     "test('x', async ({ page }) => {});\n"),
    ("e2e/multi.test.ts",
     "import {\n  test,\n  expect,\n} from '@playwright/test';\ntest('x', async () => {});\n"),
    ("a.test.ts", "// TODO expect\ntest('x', () => {});\n"),
    ("a.test.ts", "test('should expect a toast', () => {});\n"),
    ("a.test.ts", 'test("toBe or not", () => {});\n'),
    ("a.test.ts", "test(`expect ${1}`, () => {});\n"),
    # PR #219 review round 2: setup calls and module paths are not assertions
    ("a.test.ts", "test('should (eventually) work', () => {})\n"),
    ("a.test.ts", "test('expect(x) works', () => {})\n"),
    ("a.test.ts", "// see expectType<string> docs\ntest('x', () => {})\n"),
    ("a.test.ts", "// works as expected\ntest('x', () => {})\n"),
    ("a.test.ts", "'use strict';\nimport { test, expect } from 'vitest';\ntest('x', () => {})\n"),
    ("a.test.ts", "test('x', () => {})\n  // TODO expect\n"),
    # PR #219 review round 4
    ("a.test.ts", "test(\n  'should render the long title here',\n  () => {},\n)\n"),
    ("a.test.ts", "\ufeffimport { test, expect } from '@playwright/test';\ntest('x', async () => {});\n"),
    ("a.test.ts", "\ufeff// TODO expect\ntest('x', () => {});\n"),
    ("a.test.ts", "// TODO a.toBe(1)\ntest('x', () => {})\n"),
    ("a.test.js", "const { expect } = require('chai');\nit('x', () => {});\n"),
    ("a.test.js", "const {\n  expect,\n} = require('chai');\nit('x', () => {});\n"),
    ("a.test.ts", "function assertNever(x) { return x }\ntest('x', () => {})\n"),
    ("a.test.ts", "test('x', () => { const n = expectedCount() })\n"),
    # A helper outside the vocabulary, with nothing else naming one: main
    # refused this too.
    ("a.test.ts", "import { test } from 'vitest';\nimport { assertVisible } from './h';\ntest('x', () => { assertVisible(el) })\n"),
    ("a.test.ts", "import { test } from 'vitest';\ntest('x', () => { const s = shouldShow(1) })\n"),
    ("a.test.ts", "class P { assertOk(x) { return x } }\ntest('x', () => {})\n"),
    ("a.test.ts", "import { test } from 'vitest';\nimport { expectToast } from './h';\ntest('x', () => {})\n"),
    ("a.test.ts", "import { test } from 'vitest';\nimport { expectToast } from './h';\ntest('x', () => {})\nexport { expectToast }\n"),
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
    ("a.test.ts", "import test from 'node:test';\ntest('t', (t) => { t.assert.equal(1, 1) })\n"),
    ("a.test.js", "it('a', () => { should(x).be.ok() })\n"),
    # PR #219 review round 2
    ("a.test.ts", "test('t', () => { expectType<Promise<string>>(load()) })\n"),
    ("a.test.ts", "test('t', () => { expectType<Record<string, number>>(x) })\n"),
    ("a.test.ts", "test('t', () => { expectType<() => void>(fn) })\n"),
    ("a.test.ts", "it('x', () => { run(({expectObservable}) => { expectObservable(s).toBe('a|') }) })\n"),
    ("a.test.ts", "it('x', () => { check(v).not.toBe(1) })\n"),
    ("a.test.ts", "it('x', async () => { await waitFor(p).resolves.toEqual(1) })\n"),
    ("a.test.ts", "it('x', () => { expect.assertions(1); f() })\n"),
    ("a.test.js", "it('x', () => { x.should.equal(1) })\n"),
    # PR #219 review round 5
    ("a.test.ts", "it('a', () => {\n  const html = `<script src=\"\n//cdn.x/a.js\"></script>`; expect(html).toBeTruthy() })\n"),
    ("a.test.ts", "it('a', () => { const src = \"it('\"; expect(parse(src)).toBe('x') })\n"),
    # PR #219 review round 6
    ("a.test.mjs", "import { ok, equal } from 'node:assert/strict';\nimport test from 'node:test';\ntest('x', () => { ok(1); equal(1, 1) })\n"),
    ("a.test.js", "const { strictEqual } = require('assert');\nit('x', () => { strictEqual(1, 1) })\n"),
    ("a.test.ts", "it('a', () => {\n  /* old:\n  // x */ expect(1).toBe(1)\n})\n"),
    # PR #219 review round 7
    ("a.test.ts", "it('x', () => {\nimport(p).then(m => expect(m).toBeTruthy())\n})\nimport z from 'z'\n"),
    ("a.test.js", "test('a', fn)\nimport.meta.x\nx.should.be.true\nimport z from 'z'\n"),
    ("a.test.ts", "test('a', fn)\nimport x = N.y\nit(name, () => { expect(1) })\nimport z from 'z'\n"),
    # PR #219 review round 8
    ("a.test.js", "test('a', fn)\nimport x = N.y\nx.should.be.true\nimport z from 'z'\n"),
    ("a.test.ts", "it('a', () => {\n  const t = `\n// ${expect(1).toBe(1)}\n`\n})\n"),
    # PR #219 review round 9
    ("a.test.ts", "import { test, expect } from 'vitest';\ntest('x', () => { expectTypeOf(f).toEqualTypeOf<string>() })\n"),
    ("a.test.ts", "import { test, expect } from 'vitest';\ntest('x', () => { assertType<string>(x) })\n"),
    ("tests/hooks.ts", "import { expect, test } from '@playwright/test'\ntest.use({ locale: 'en' })\n"),
    ("tests/setup.ts", "import { expect, test } from '@playwright/test'\ntest.beforeEach(async () => {})\n"),
    ("tests/setup.ts", "import { expect } from 'vitest'\ndescribe('setup', () => { beforeEach(() => {}) })\n"),
    # PR #219 review round 10
    ("a.test.ts", "import { test, expect } from '@playwright/test';\nimport { expectToast } from './h';\ntest('x', async ({page}) => { await expectToast(page) })\n"),
    ("tests/s.ts", "import { test, expect } from '@playwright/test';\ntest.describe('s', () => { test.beforeEach(async () => {}) })\n"),
    ("tests/s.ts", "import { test, expect } from '@playwright/test';\ntest.describe.serial('s', () => { test.beforeEach(async () => {}) })\n"),
    # PR #219 review round 11
    ("tests/fixtures.ts", "// usage: test('logs in', async ({ page }) => {})\nimport { test as base, expect } from '@playwright/test'\nexport const test = base.extend({})\n"),
    ("tests/fixtures.ts", "/**\n * test('logs in', async () => {})\n */\nimport { test as base, expect } from '@playwright/test'\nexport const test = base.extend({})\n"),
    ("tests/setup.ts", "import { expect } from 'vitest'\nconst s = schema.test('name', 'msg', v => !!v)\ndescribe('x', () => { beforeEach(() => {}) })\n"),
    ("tests/fixtures.ts", "// fixtures shared by every test() in e2e\nimport { test as base, expect } from '@playwright/test'\nexport const test = base.extend({})\n"),
])
def test_a_real_assertion_in_any_shape_still_counts(tmp_path, name, content):
    assert _verdict(tmp_path, name, content) is True


@pytest.mark.parametrize("content", [
    "// should show the banner\nit('x', () => { cy.visit('/'); cy.contains('Welcome') })\n",
    "import { test, expect } from '@playwright/test';\n"
    "test('x', async ({ page }) => { await page.getByRole('button').click() })\n",
])
def test_a_test_that_does_something_keeps_mains_verdict(tmp_path, content):
    """PR #219 review round 12: only a file whose titled tests are ALL empty
    is judged on the subtracted text. An action that throws when it fails
    (`cy.contains`, a Playwright click) is not empty, so main's verdict —
    here the bare word — stands, as it did before ISSUE-177."""
    assert _verdict(tmp_path, "a.test.ts", content) is True


@pytest.mark.parametrize("content", [
    "test('x', () => {}); // expect a toBe and toEqual here\n",
    "/* expect(x).toBe(1) */\ntest('x', () => {});\n",
    "// returns what you'd expect.\ntest('x', () => {})\n",
    "import expect from 'expect';\ntest('x', () => {});\n",
    "import 'should';\nit('x', () => {});\n",
    "import expect from 'expect.js';\nit('x', () => {});\n",
    "var assert = require(\"assert\");\nit('x', () => {});\n",
])
def test_an_empty_test_is_hollow_whatever_words_surround_it(tmp_path, content):
    """PR #219 review round 12: these passed on main through a word outside
    any test, and earlier rounds kept them as a boundary. A file whose every
    titled test is empty is refused, whatever else it says."""
    assert _verdict(tmp_path, "a.test.ts", content) is False


@pytest.mark.parametrize("content", [
    "it('x', () => { cy.get('h1').should('have.text', 'Hi') })\n",
    "it('x', () => { should.exist(err); should.not.exist(x) })\n",
    "it('x', () => { res.body.should\n  .have.property('a') })\n",
    "it('x', () => { expectSaga(s).put(a).run(); expect(1).toBe(1) })\n",
])
def test_round_two_real_assertions_count(tmp_path, content):
    """PR #219 review round 2: shapes the call-form pattern refused."""
    assert _verdict(tmp_path, "a.test.ts", content) is True


@pytest.mark.parametrize("content", [
    "test('x', () => { const d = new Date().toISOString() })\n",
    "test('x', () => { const n = expected.length })\n",
    "function assertNever(x) {}\ntest('x', () => {})\n",
])
def test_round_two_non_assertions_do_not_count(tmp_path, content):
    assert _verdict(tmp_path, "a.test.ts", content) is False


def test_a_long_line_is_linear(tmp_path):
    """PR #219 review round 2: `"assert<" * 20000` took 16.7 s."""
    import time
    t0 = time.monotonic()
    _verdict(tmp_path, "a.test.ts", "it." * 40000 + "\n")
    # PR #219 review round 13: a slash banner was exponential.
    _verdict(tmp_path, "a.test.ts", "test('x', () => {\n  " + "/" * 80 + "\n  expect(1).toBe(1)\n})\n")
    _verdict(tmp_path, "a.test.ts", "test('x', () => {\n  " + "/" * 80 + "\n  a.should.be.ok\n})\n")
    _verdict(tmp_path, "a.test.ts", "expect\n" + "test('a', () => {})\n" * 20000)
    _verdict(tmp_path, "a.test.ts", "expect " + "test('a', () => {}); " * 20000)
    _verdict(tmp_path, "a.test.ts", "assert<" * 20000 + "\n" + "import a\n" * 20000
             + "test('" * 20000 + "\n")
    assert time.monotonic() - t0 < 2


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


@pytest.mark.parametrize("content", [
    # PR #219 review round 12
    "import { test, expect } from '@playwright/test';\nimport { checkA11y } from 'axe-playwright';\n"
    "test('x', async ({page}) => { await checkA11y(page) })\n",
    "import { test, expect } from '@playwright/test';\nimport * as h from './h';\n"
    "test('x', async ({page}) => { await h.expectToast(page) })\n",
    "import { expect } from 'vitest'\n/*\n  test('x', () => {})\n*/\nexport function setup() { beforeEach(() => {}) }\n",
    "import { expect } from 'vitest'\nconst s = \"it('a', b)\"\nexport const f = () => {}\n",
    "import { test, expect } from 'vitest';\ntest('a', () => {});\ntest('b', () => { run() });\n",
    # A test call the check cannot classify keeps main's verdict, even
    # beside an empty test (PR #219 review round 13).
    "import { expect } from 'vitest'\nconst s = schema.test('n', v => !!v)\ntest('a', () => {})\n",
    "import { expect } from 'vitest'\nconst s = \"it('a', b)\"\ntest('a', () => {})\n",
    "import { expect } from 'vitest'\nconst s = `test('a', b)`\ntest('a', () => {})\n",
    "test('x', () => {\n  // returns {}\n  expect(f()).toEqual({})\n})\n",
    "const g = 'src/*.ts'\ntest('a', () => { expect(1).toBe(1) })\n/* end */\ntest('b', () => {})\n",
    "import {expect} from 'vitest'\nfoo() // e.g. test('a', () => {})\n",
    "import {expect} from 'vitest'\n// e.g. run(); test('a', () => {})\n",
    "import {expect} from 'vitest'\n/*\n  test('x', () => {})\n*/\n",
    "describe('s', () => { expect(1).toBe(1) })\n",
    "import {expect} from 'vitest'\nconst s = \"see it('a', () => {})\"\n",
    "test.each([1])('a %i', (n) => { expect(n).toBe(1) })\ntest('b', () => {})\n",
    "const t='a'\ntest(t, () => { expect(1).toBe(1) })\ntest('b', () => {})\n",
    "test(`a\nb`, () => { expect(1).toBe(1) })\ntest('b', () => {})\n",
    "import { test, expect } from '@playwright/test'\ntest.beforeEach(async ({ page }) => { await page.goto('/') })\ntest('x', async () => {})\n",
    # A call to anything but the test API keeps main's verdict (round 15).
    "const chai = require('chai'); chai.should();\nit('x', () => {});\n",
    "expect.extend(matchers);\nit('x', () => {});\n",
    "expectType<string>(f())\ntest('t', () => {})\n",
    "const Foo = suite('Foo'); Foo('real', () => { assert.is(1,1) }); test('todo', () => {})\n",
    "// expect\nScenario('real', ({I}) => { I.see('x') }); it('todo', () => {})\n",
    "bench('real', () => { expect(1).toBe(1) }); test('t', () => {})\n",
    "import { expect } from 'vitest'\nsharedBehaviour(); it('todo', () => {})\n",
    "test\n  .each([1])('a %i', (n) => { expect(n).toBe(1) })\ntest('b', () => {})\n",
    "it\n  ('real', () => { a.should.be.ok })\nit('todo', () => {})\n",
    "import {expect} from 'vitest'\n// odd ` tick\nconst s = `\nit('a', () => {})\n`\n",
    "import { expect } from 'vitest'\nexport const src = \"a; it('b', () => {})\"\n",
    "import { expect } from 'vitest'\nconst r = /x; it('b', () => {})/\n",
    # PR #219 review round 15 (second pass)
    "import {expect} from 'x'\ntest('a', () => {})\nconst img = '" + "A" * 5000 + "'\n",
    "import { expect } from 'vitest'\nconst inc = 'src/*.ts'\nexpect.extend(m)\nsuite('real', () => { assert(1) })\nconst exc = '**/x'\ntest('b', () => {})\n",
    "import { expectType } from 'tsd'\nexpectType<string>(value)\ntest('t', () => {})\n",
    "import { expect } from 'vitest'\nsharedBehaviour?.()\nit('todo', () => {})\n",
    "import {expect} from 'vitest'\nconst s = `\n// ${suite('r', () => { assert(1) })}\n`\ntest('a', () => {})\n",
    "import { expect } from 'vitest'\nrequire('./shared')(Store)\nit('todo', () => {})\n",
    "require('should');\nmodule.exports = { 'real': function () { x.should.be.ok } };\nit('todo', () => {})\n",
    "import { expect } from 'vitest'\n// runs the shared behaviour function\nsharedBehaviour()\nit('todo', () => {})\n",
    "import { expect } from 'vitest'\ntest('a', () => {})\n/* unterminated\n",
    # Round 16: the reader's own edges.
    "import { expect } from 'vitest'\ntest('a', () => { require('x') })\n",
    "import { expect } from 'vitest'\ndescribe('s', () => {\n  it('a', () => {})\n",
    "describe('s', () => {})\n// test('x') expect\n",
    "import { expect } from 'vitest'\ntest('a', () => {})\n})\n",
    "import { expect } from 'vitest'\nit(`a ${setup()}`, () => {})\n",
    "import { expect } from 'vitest'\ntest('a', () => run() || {})\n",
    "let res\nres.should.be.ok\nconst app = require('./app')\nit('x', () => {})\n",
    "const { a = setup() } = require('a')\nit('x', () => {})\n// expect\n",
    # Round 19: a local module can register tests or supply fixtures.
    "import { ok } from './helpers/assert.js';\nit('x', () => {});\n",
    "import { expect } from 'vitest'\nimport './shared-behaviours'\nit('todo', () => {})\n",
    "const { expect } = require('chai')\ndescribe('Store', () => {\n  require('./behaves-like-list')\n  it('todo', () => {})\n})\n",
    "import { test, expect } from './fixtures'\ntest('dashboard loads for admin', async ({ adminPage }) => {})\n",
    "import { test, expect } from '@/fixtures'\ntest('a', async ({ adminPage }) => {})\n",
    "import { test, expect } from '~/fixtures'\ntest('a', async ({ adminPage }) => {})\n",
    "import { test, expect } from '#fixtures'\ntest('a', async ({ adminPage }) => {})\n",
    "import { test, expect } from '/abs/fixtures'\ntest('a', async ({ adminPage }) => {})\n",
    "import x\nx.should.be.true\nimport z from 'z'\nit('x', () => {})\n",
    "describe('s', () => {\n let u\n u.should.exist\n const a = require('a')\n it('x', () => {})\n})\n",
    # PR #219 review round 14
    "fit('a', () => { expect(1).toBe(1) })\nit('todo', () => {})\n",
    "specify('a', () => { expect(1).toBe(1) })\nit('todo', () => {})\n",
    "test.concurrent.only('a', async () => { expect(1).toBe(1) })\nit('todo', () => {})\n",
    "it.only.each([1])('a %i', (n) => { expect(n).toBe(1) })\nit('todo', () => {})\n",
    "beforeEach(() => { expect(globalThis.x).toBe(1) })\nit('a', () => {})\n",
    "afterEach(() => expect(console.error).not.toHaveBeenCalled())\nit('a', () => {})\n",
    "import { expect } from 'vitest'\nconst src = `\ntest('a', () => {})\n`\n",
])
def test_round_twelve_keeps_mains_verdict(tmp_path, content):
    assert _verdict(tmp_path, "tests/a.test.ts", content) is True


@pytest.mark.parametrize("content", [
    "import { test, expect } from 'vitest';\ntest('a', () => {});\ntest('b', async ({ page }) => {\n  // TODO\n});\n",
    "import { test, expect } from 'vitest';\ntest('a', function () {});\n",
    "import { test, expect } from 'vitest';\ntest('a', async function named() {}, 5000);\n",
    "// expectNothing is a local\ntest('x', () => {})\n",
    "import {expect} from 'vitest'\n/*\n// note\nfoo()\n*/\ntest('a', () => {})\n",
    "import { expect } from 'vitest'\ndescribe('s', () => {\n  it('a', () => {})\n})\n",
    "import { expect } from 'vitest'\ncontext('s', () => {\n  it.only('a', () => {})\n})\n",
    "import { expect } from 'vitest'\ntest.describe.parallel('s', () => {\n  test('a', async ({ page }) => {})\n})\n",
    # PR #219 review round 16: the file is read statement by statement, so a
    # commented-out test, a one-line describe, a multi-line call are read.
    "import { expect } from 'vitest'\n/**\n * test('a', () => { run() })\n */\ntest('b', () => {})\n",
    "import { expect } from 'vitest'\n// test('a', () => { run() })\ntest('b', () => {})\n",
    "import { expect } from 'vitest'\ndescribe('s', () => { it('a', () => {}); it('b', () => {}) })\n",
    "import {\n  test,\n  expect,\n} from 'vitest'\ntest(\n  'a long title',\n  async () => {\n    // TODO\n  },\n)\n",
    "import 'should'\nconst { expect } = require('chai')\nit(`a ${1}`, () => {})\n",
    "require('should')\ntest('t', () => {})\nfit('a', () => {})\nxit('b', () => {})\nspecify('c', () => {})\n",
    "import React, { useState } from 'react'\nimport * as h from 'h'\nimport type { T } from 't'\nimport d, * as ns from 'd'\nconst { expect } = require('chai')\ntest('a', () => {})\n",
])
def test_every_titled_test_empty_is_refused(tmp_path, content):
    assert _verdict(tmp_path, "tests/a.test.ts", content) is False


def test_review_gate_refuses_only_the_branchs_own_empty_js_test(tmp_path, monkeypatch):
    """PR #219 review round 18: `review/test-quality` reads every test file in
    the worktree, so a placeholder main passed must not fail an unrelated
    branch — the refusal applies to the files the branch changed."""
    placeholder = "import { expect } from 'vitest'\nit('todo', () => {})\n"
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "legacy.test.ts").write_text(placeholder)
    (tmp_path / "src" / "new.test.ts").write_text(placeholder)
    asked: list[str] = []
    monkeypatch.setattr(vc, "_find_worktree_path", lambda _i: str(tmp_path))
    monkeypatch.setattr(vc, "_default_branch", lambda: "main")

    def changed(wt, base):
        asked.append(base)
        return branch

    monkeypatch.setattr(vc, "_changed_files_vs_base", changed)
    monkeypatch.setattr(vc, "_merge_base", lambda wt, base: "abc123")
    branch = {"src/app.ts"}
    assert vc.verify_review_test_quality("ISSUE-1") is True
    branch = {"src/new.test.ts"}
    assert vc.verify_review_test_quality("ISSUE-1") is False
    assert asked == ["main", "main"]
    # Every other gate keeps the refusal on by default.
    assert vc._has_real_tests("src/legacy.test.ts", str(tmp_path)) is False


def test_review_gate_says_when_the_branchs_files_are_unknown(tmp_path, monkeypatch, capsys):
    """PR #219 review round 19: with no merge base the refusal is not applied,
    and the gate says so instead of a bare PASS."""
    (tmp_path / "new.test.ts").write_text("import { expect } from 'vitest'\nit('todo', () => {})\n")
    monkeypatch.setattr(vc, "_find_worktree_path", lambda _i: str(tmp_path))
    monkeypatch.setattr(vc, "_default_branch", lambda: "main")
    monkeypatch.setattr(vc, "_changed_files_vs_base", lambda wt, base: {"new.test.ts"})
    monkeypatch.setattr(vc, "_merge_base", lambda wt, base: None)
    assert vc.verify_review_test_quality("ISSUE-1") is True
    assert "UNVERIFIED: HEAD has no merge base with 'main'" in capsys.readouterr().out
