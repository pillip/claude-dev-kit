"""ISSUE-195: each test names the AC it covers; tests-written reads the names."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import verify_checkpoint as vc  # noqa: E402

ACS = [
    "Given a cart, when an item is added, then the total grows",
    "Given an empty cart, when checkout is pressed, then an error is shown",
    "Given the tree, when `npm test` runs, then it passes",
]


@pytest.fixture()
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(vc, "_repo_root", lambda: tmp_path)
    body = "".join(f"- [ ] {a}\n" for a in ACS)
    (tmp_path / "issues.md").write_text(
        "### ISSUE-007: Cart\n- Status: doing\n\n#### Acceptance Criteria (DoD)\n"
        + body + "\n#### Tests\n\n- [ ] a bullet that is not an AC\n")
    wt = tmp_path / "wt"
    (wt / "tests").mkdir(parents=True)

    def check(files: dict[str, str]):
        for rel, text in files.items():
            (wt / rel).parent.mkdir(parents=True, exist_ok=True)
            (wt / rel).write_text(text)
        return vc._check_ac_test_coverage("ISSUE-007", str(wt), sorted(files))
    return check


PY_BOTH = '''
def test_adding_grows_the_total():
    """ISSUE-007 AC-1"""
    assert 1 + 1 == 2


def test_checkout_on_empty_cart():
    # ISSUE-007 AC-2
    assert True
'''


class TestMarkerMode:
    def test_every_behavioural_ac_named_passes_and_names_the_test(self, repo, capsys):
        # ISSUE-195 AC-1
        assert repo({"tests/test_cart.py": PY_BOTH}) is False
        out = capsys.readouterr().out
        assert "  - AC-1: tests/test_cart.py::test_adding_grows_the_total" in out
        assert "  - AC-2: tests/test_cart.py::test_checkout_on_empty_cart" in out
        assert "AC-3" not in out  # a process AC needs no marker
        assert "keyword match" not in out

    def test_js_titles_carry_the_marker(self, repo, capsys):
        # ISSUE-195 AC-1
        js = ("describe('cart', () => {\n"
              "  it('ISSUE-007 AC-1 AC-2: totals and checkout', () => {\n"
              "    expect(total()).toBe(2);\n  });\n});\n")
        assert repo({"src/cart.test.ts": js}) is False
        assert "  - AC-2: src/cart.test.ts::ISSUE-007 AC-1 AC-2: totals and checkout" in (
            capsys.readouterr().out)

    def test_an_unnamed_ac_fails_naming_it(self, repo, capsys):
        # ISSUE-195 AC-2
        text = PY_BOTH.replace("    # ISSUE-007 AC-2\n", "")
        assert repo({"tests/test_cart.py": text}) is True
        out = capsys.readouterr().out
        assert "FAIL: 1 AC item(s) are named by no test that counts" in out
        assert "  - AC-2: Given an empty cart" in out

    @pytest.mark.parametrize("text,why", [
        (PY_BOTH.replace("    # ISSUE-007 AC-2\n    assert True", "    # ISSUE-007 AC-2\n    pass"),
         "tests/test_cart.py::test_checkout_on_empty_cart: the test asserts nothing"),
        (PY_BOTH.replace("def test_checkout", "@pytest.mark.skip(reason='x')\ndef test_checkout"),
         "tests/test_cart.py::test_checkout_on_empty_cart: the test is skipped"),
    ])
    def test_a_marker_that_does_not_count_fails_with_the_reason(self, repo, capsys, text, why):
        # ISSUE-195 AC-2
        assert repo({"tests/test_cart.py": text}) is True
        out = capsys.readouterr().out
        assert "  - AC-2: Given an empty cart" in out and why in out, out

    def test_a_skipped_js_test_does_not_count(self, repo, capsys):
        # ISSUE-195 AC-2
        js = ("it('ISSUE-007 AC-1', () => { expect(1).toBe(1); });\n"
              "it.skip('ISSUE-007 AC-2', () => { expect(1).toBe(1); });\n")
        assert repo({"src/cart.test.ts": js}) is True
        assert "the test is skipped" in capsys.readouterr().out

    def test_a_marker_in_the_next_helper_is_not_the_tests(self, repo, capsys):
        # ISSUE-195 AC-2
        text = PY_BOTH.replace("    # ISSUE-007 AC-2\n", "") + (
            "\n\ndef helper():\n    # ISSUE-007 AC-2\n    assert True\n")
        assert repo({"tests/test_cart.py": text}) is True
        out = capsys.readouterr().out
        assert "  - AC-2: Given an empty cart" in out

    def test_a_marker_naming_a_missing_ac_fails_naming_it_and_its_file(self, repo, capsys):
        # ISSUE-195 AC-3
        text = PY_BOTH + "\n\ndef test_more():\n    # ISSUE-007 AC-9\n    assert True\n"
        assert repo({"tests/test_cart.py": text}) is True
        out = capsys.readouterr().out
        assert "AC-9 in tests/test_cart.py::test_more" in out
        assert "(it has 3)" in out

    def test_another_issues_marker_is_not_this_issues(self, repo, capsys):
        # ISSUE-195 AC-2
        text = PY_BOTH.replace("ISSUE-007 AC-2", "ISSUE-0071 AC-2").replace(
            "ISSUE-007 AC-1", "ISSUE-070 AC-1")
        repo({"tests/test_cart.py": text})
        assert "no test names an AC of ISSUE-007" in capsys.readouterr().out


class TestFallback:
    def test_no_marker_falls_back_to_keywords_with_a_warning(self, repo, capsys):
        # ISSUE-195 AC-4
        text = "def test_total():\n    # the total grows after added item; checkout error shown\n    assert True\n"
        repo({"tests/test_cart.py": text})
        out = capsys.readouterr().out
        assert "WARN: no test names an AC of ISSUE-007" in out
        assert "by keyword match" in out
        assert "is named by a test (ISSUE-195)" not in out

    def test_the_fallback_verdict_is_unchanged(self, repo, monkeypatch):
        """Control: the keyword verdict with marker reading switched off."""
        # ISSUE-195 AC-4
        text = "def test_unrelated():\n    assert 1\n"
        with_warn = repo({"tests/test_cart.py": text})
        monkeypatch.setattr(vc, "_ac_markers", lambda *a: ({}, [], []))
        assert repo({"tests/test_cart.py": text}) == with_warn is True

    def test_a_marker_outside_any_test_is_reported_not_counted(self, repo, capsys):
        # ISSUE-195 AC-4
        text = '"""ISSUE-007 AC-1"""\n\ndef test_x():\n    assert True\n'
        repo({"tests/test_cart.py": text})
        out = capsys.readouterr().out
        assert "NOTE: marker(s) outside any test are not counted: AC-1 in tests/test_cart.py" in out
        assert "WARN: no test names an AC of ISSUE-007" in out


def test_the_replay_harness_is_committed_and_runs(tmp_path):
    # ISSUE-195 AC-5
    import subprocess
    root = Path(__file__).resolve().parents[1]
    harness = root / "benchmarks" / "ac_match_replay" / "replay.py"
    assert harness.is_file()
    r = subprocess.run([sys.executable, str(harness), "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and "own issue" in r.stdout


def test_the_implement_instructions_name_the_marker():
    root = Path(__file__).resolve().parents[1]
    for rel in ("skills/implement/SKILL.md.tmpl", "skills/implement/SKILL.md", "agents/developer.md"):
        text = (root / rel).read_text(encoding="utf-8")
        assert "`<ISSUE-ID> AC-<n>`" in text, rel


def _units(text, path):
    return {name: (skipped, asserts) for name, _t, skipped, asserts in vc._test_units(text, path)}


class TestReviewRound1:
    """PR #250 review: skipped tests, assertion-less tests and flows."""

    @pytest.mark.parametrize("deco", [
        "@pytest.mark.skipif(\n    sys.platform != 'nope',\n    reason='x',\n)\n",
        "@unittest.skipIf(True, 'x')\n",
        "@unittest.skipUnless(False, 'x')\n",
        "@pytest.mark.skip\n\n",
        "@skip('x')\n",
    ])
    def test_python_skip_decorators_are_read(self, deco):
        # ISSUE-195 AC-2
        text = f"import sys, unittest, pytest\n\n{deco}def test_x():\n    # ISSUE-9 AC-1\n    assert 1\n"
        assert _units(text, "t.py") == {"test_x": (True, True)}

    def test_a_skipped_class_skips_its_methods(self):
        # ISSUE-195 AC-2
        text = ("import pytest\n\n@pytest.mark.skip\nclass TestA:\n    def test_a(self):\n        assert 1\n\n"
                "class TestB:\n    pytestmark = pytest.mark.skip\n    def test_b(self):\n        assert 1\n\n"
                "class TestC:\n    def test_c(self):\n        pytest.skip('later')\n        assert 1\n\n"
                "class TestD:\n    async def test_d(self):\n        assert 1\n")
        assert _units(text, "t.py") == {"test_a": (True, True), "test_b": (True, True),
                                        "test_c": (True, True), "test_d": (False, True)}

    def test_a_python_assert_in_prose_or_comment_is_not_an_assertion(self):
        # ISSUE-195 AC-2
        text = ('def test_x():\n    """ISSUE-9 AC-1 — asserts the banner shows."""\n'
                '    # assert banner\n    render()\n\n'
                'def test_y():\n    with pytest.raises(ValueError):\n        f()\n\n'
                'def test_z(m):\n    m.assert_called_once()\n')
        assert _units(text, "t.py") == {"test_x": (False, False), "test_y": (False, True),
                                        "test_z": (False, True)}

    def test_a_python_test_spans_its_triple_quoted_string(self):
        # ISSUE-195 AC-2
        text = 'def test_x():\n    doc = """\nnot indented\n"""\n    assert doc\n'
        assert _units(text, "t.py") == {"test_x": (False, True)}

    def test_js_units_end_at_their_own_paren_and_inherit_a_skipped_describe(self):
        # ISSUE-195 AC-2
        text = ("test('no assert ISSUE-9 AC-1', () => { compute(); });\n"
                "function helper() { expect(1).toBe(1); }\n"
                "describe.skip('off', () => {\n  it('inner', () => { expect(1).toBe(1); });\n});\n"
                "xdescribe('off2', () => {\n  it('inner2', () => { expect(1).toBe(1); });\n});\n"
                "it.each([[1], [2]])('each %s', (n) => { expect(n).toBeTruthy(); });\n"
                "it('says expect( in a string', () => { log('expect(x)'); });\n")
        assert _units(text, "a.test.ts") == {
            "no assert ISSUE-9 AC-1": (False, False), "inner": (True, True),
            "inner2": (True, True), "each %s": (False, True),
            "says expect( in a string": (False, False)}

    def test_a_delegating_flow_counts_by_the_mobile_verdict(self, repo, capsys):
        # ISSUE-195 AC-1
        flow = "appId: x\n---\n# ISSUE-007 AC-1\n# ISSUE-007 AC-2\n- runFlow: sub.yaml\n"
        (Path(vc._repo_root()) / "wt" / "e2e").mkdir(parents=True, exist_ok=True)
        (Path(vc._repo_root()) / "wt" / "e2e" / "flow.yaml").write_text(flow)
        failed = vc._check_ac_test_coverage(
            "ISSUE-007", str(Path(vc._repo_root()) / "wt"), ["e2e/flow.yaml"],
            flow_asserts=lambda p: p == "e2e/flow.yaml")
        assert failed is False, capsys.readouterr().out

    def test_a_colon_after_the_id_is_a_marker(self, repo, capsys):
        # ISSUE-195 AC-1
        text = PY_BOTH.replace("ISSUE-007 AC-2", "ISSUE-007: AC-2")
        assert repo({"tests/test_cart.py": text}) is False

    def test_the_pass_says_a_marker_is_a_claim(self, repo, capsys):
        # ISSUE-195 AC-1
        repo({"tests/test_cart.py": PY_BOTH})
        assert "A marker is the author's claim" in capsys.readouterr().out


class TestReviewRound2:
    """PR #250 review round 2."""

    @pytest.mark.parametrize("regex", ["/`/", "/['\"(]/", "/https?:\\/\\//", "/[/)]/"])
    def test_a_regex_literal_does_not_swallow_the_next_test(self, regex):
        # ISSUE-195 AC-2
        text = (f"it('ISSUE-1 AC-1 real', () => {{ expect(s).toMatch({regex}); }});\n"
                "it.skip('ISSUE-1 AC-2 skipped', () => { expect(1).toBe(1); });\n")
        units = _units(text, "a.test.ts")
        assert units == {"ISSUE-1 AC-1 real": (False, True),
                         "ISSUE-1 AC-2 skipped": (True, True)}, units
        named, refused, _ = _markers_of(text, "a.test.ts")
        assert 2 not in named and refused == [("a.test.ts::ISSUE-1 AC-2 skipped", 2, "the test is skipped")]

    def test_division_is_not_a_regex(self):
        # ISSUE-195 AC-1
        text = "it('ISSUE-1 AC-1', () => { const x = a / b; expect(x / 2).toBe(1); });\n"
        assert _units(text, "a.test.ts") == {"ISSUE-1 AC-1": (False, True)}

    @pytest.mark.parametrize("body", [
        "    self.skipTest('x')\n    assert 1\n",
        "    pytest.importorskip('numpy')\n    assert 1\n",
        "    if cond:\n        pytest.skip('x')\n    assert 1\n",
    ])
    def test_a_skip_in_the_body_skips(self, body):
        # ISSUE-195 AC-2
        text = f"import pytest\n\ndef test_x(self=None):\n{body}"
        assert _units(text, "t.py") == {"test_x": (True, True)}

    def test_expected_failure_and_annotated_pytestmark_skip(self):
        # ISSUE-195 AC-2
        text = ("import unittest, pytest\npytestmark: list = [pytest.mark.skip]\n\n"
                "def test_a():\n    assert 1\n")
        assert _units(text, "t.py") == {"test_a": (True, True)}
        text = "import unittest\n\n@unittest.expectedFailure\ndef test_b():\n    assert 1\n"
        assert _units(text, "t.py") == {"test_b": (True, True)}

    @pytest.mark.parametrize("call", ["test.fails", "test.failing", "it.skipIf(c)", "it.runIf(c)"])
    def test_js_conditional_or_expected_failures_do_not_count(self, call):
        # ISSUE-195 AC-2
        text = f"{call}('ISSUE-1 AC-1', () => {{ expect(1).toBe(2); }});\n"
        assert list(_units(text, "a.test.ts").values()) == [(True, True)]

    def test_a_test_inside_a_module_level_if_is_found(self):
        # ISSUE-195 AC-1
        text = "import sys\nif True:\n    def test_in_if():\n        assert 1\ntry:\n    def test_in_try():\n        assert 1\nexcept Exception:\n    pass\n"
        assert _units(text, "t.py") == {"test_in_if": (False, True), "test_in_try": (False, True)}

    def test_an_unparseable_file_refuses_its_markers_saying_why(self, repo, capsys):
        # ISSUE-195 AC-2
        text = PY_BOTH + "\ndef broken(:\n"
        assert repo({"tests/test_cart.py": text}) is True
        assert "the file does not parse with this Python" in capsys.readouterr().out

    def test_the_python_reader_is_linear(self):
        # ISSUE-195 AC-1
        import time
        text = "import pytest\n" + "".join(
            f"def test_{i}():\n    foo()\n    bar()\n    assert {i}\n\n" for i in range(2000))
        start = time.perf_counter()
        assert len(vc._test_units(text, "t.py")) == 2000
        assert time.perf_counter() - start < 3.0


def _markers_of(text, path):
    import tempfile
    d = Path(tempfile.mkdtemp())
    (d / path).write_text(text)
    return vc._ac_markers("ISSUE-1", str(d), [path])


def test_the_sibling_backstop_contains_a_misread():
    """A backtick inside `${ }` is beyond the blanker; the backstop keeps the
    damage inside the one test (PR #250 review round 2)."""
    # ISSUE-195 AC-2
    text = ('it(\'ISSUE-1 AC-1\', () => { expect(`a${ "`" }b`).toBe(x); });\n'
            "it.skip('ISSUE-1 AC-2 skipped', () => { expect(1).toBe(1); });\n")
    named, refused, _ = _markers_of(text, "a.test.ts")
    assert 2 not in named, named


class TestReviewRound3:
    """PR #250 review round 3."""

    def test_a_jsx_closing_tag_is_not_a_regex(self):
        # ISSUE-195 AC-1
        text = ("it('a', () => {\n  const { getByText } = render(<p>hi</p>); expect(getByText('hi')).toBeTruthy();\n});\n"
                "it('b', () => {\n  const r = render(<Foo bar={x} />); expect(r).toBeTruthy();\n});\n")
        assert _units(text, "a.test.tsx") == {"a": (False, True), "b": (False, True)}

    def test_an_each_test_does_not_take_a_skipped_siblings_marker(self):
        # ISSUE-195 AC-2
        text = ("it.each([1, 2])('renders %s', (n) => {\n  render(<p>{n}</p>);\n"
                "  expect(screen.getByText(String(n))).toBeTruthy();\n});\n"
                "it.skip('later', () => {\n  // ISSUE-1 AC-2\n  expect(1).toBe(1);\n});\n")
        named, _refused, _ = _markers_of(text, "a.test.tsx")
        assert 2 not in named

    def test_an_unindented_test_in_a_skipped_describe_is_skipped(self):
        # ISSUE-195 AC-2
        text = "describe.skip('grp', () => {\nit('a', () => {\n  expect(1).toBe(1);\n});\n});\n"
        assert _units(text, "a.test.ts") == {"a": (True, True)}

    def test_raising_skiptest_skips(self):
        # ISSUE-195 AC-2
        text = ("import unittest, pytest\n\ndef test_a():\n    raise unittest.SkipTest('later')\n\n"
                "def test_b():\n    raise pytest.skip.Exception('x')\n")
        assert _units(text, "t.py") == {"test_a": (True, False), "test_b": (True, False)}

    def test_a_test_in_a_module_level_match_is_found(self):
        # ISSUE-195 AC-1
        text = "import sys\nmatch sys.platform:\n    case _:\n        def test_m():\n            assert 1\n"
        assert _units(text, "t.py") == {"test_m": (False, True)}


def test_a_regex_after_an_arrow_is_a_regex():
    # ISSUE-195 AC-2
    text = ("it('ISSUE-1 AC-1', () => { const f = (s) => /['\"(]/.test(s); expect(f('x')).toBe(false); });\n"
            "it.skip('ISSUE-1 AC-2', () => { expect(1).toBe(1); });\n")
    named, _r, _o = _markers_of(text, "a.test.ts")
    assert 1 in named and 2 not in named, named
