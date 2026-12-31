"""ISSUE-177: `_has_real_tests` looks for the JS/TS assertion vocabulary in
CODE — not in an import binding, a comment or a string literal.

Before: the search ran over the whole file text, so an empty
`test('x', async () => {})` under `import { test, expect } from
'@playwright/test'` passed `implement/tests-written`, and so did a file whose
only `expect` sat in `// TODO expect`.

Measured over this repository's own suite: the 134 JS/TS reads it makes
return the same verdict before and after.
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
    ("a.test.ts", "/* expect(x).toBe(1) */\ntest('x', () => {});\n"),
    ("a.test.ts", "test('should expect a toast', () => {});\n"),
    ("a.test.ts", 'test("toBe or not", () => {});\n'),
    ("a.test.ts", "test(`expect ${1}`, () => {});\n"),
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


def test_a_test_block_named_only_in_a_comment_is_not_a_test(tmp_path):
    assert _verdict(tmp_path, "a.test.ts",
                    "// it('x', () => { expect(1).toBe(1) })\n") is False


def test_an_unterminated_string_ends_at_its_line(tmp_path):
    """A stray quote (a regex literal such as `/don't/`) blanks the rest of
    its line only, not the rest of the file."""
    assert _verdict(tmp_path, "a.test.ts",
                    "it('a', () => { const r = /don't/;\n  expect('x').toMatch(r);\n});\n") is True


def test_an_unterminated_block_comment_ends_the_file(tmp_path):
    assert _verdict(tmp_path, "a.test.ts",
                    "it('a', () => {});\n/* expect(1).toBe(1)\n") is False


def test_python_files_are_unchanged(tmp_path):
    assert _verdict(tmp_path, "test_a.py",
                    "# assert\ndef test_a():\n    assert 1 == 2\n") is True
