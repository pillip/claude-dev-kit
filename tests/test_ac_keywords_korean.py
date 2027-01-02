"""ISSUE-178: the AC-to-test check reads Korean ACs, and says which ACs it
could not check instead of counting them as covered.

Before: keywords were the AC's words of 5+ characters. `로그인 버튼을 누르면
홈 화면으로 이동한다` has none, so the AC was skipped silently and counted as
covered; `잘못된 비밀번호면 …` yielded only `비밀번호면`, which a test naming
`비밀번호` does not contain, so it failed.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import verify_checkpoint as vc  # noqa: E402


def _check(tmp_path, acs, test_text, capsys):
    block = "### ISSUE-900: x\n#### Acceptance Criteria (DoD)\n" + "".join(
        f"- [ ] {a}\n" for a in acs)
    (tmp_path / "a.test.ts").write_text(test_text)
    with patch.object(vc, "_find_issue_block", return_value=block):
        failed = vc._check_ac_test_coverage("ISSUE-900", str(tmp_path), ["a.test.ts"])
    out = capsys.readouterr().out
    # These tests are about the KEYWORD match, the fallback for a branch with
    # no AC markers; the fallback's own WARN (ISSUE-195) is pinned in
    # tests/test_ac_markers.py. Dropped here by its exact prefix, one line.
    head = "WARN: no test names an AC of ISSUE-900 — the verdict below is by keyword match"
    assert out.count(head) == 1, out
    out = "\n".join(line for line in out.split("\n") if not line.startswith(head))
    return failed, out


@pytest.mark.parametrize("ac,test_word", [
    ("로그인 버튼을 누르면 홈 화면으로 이동한다", "로그인"),
    ("잘못된 비밀번호면 오류 메시지가 보인다", "비밀번호"),
    ("설정 화면에서 알림을 끈다", "알림"),
    ("목록이 비어 있으면 안내 문구를 보여준다", "목록"),
])
def test_a_korean_ac_is_covered_by_a_test_naming_its_stem(tmp_path, capsys, ac, test_word):
    failed, out = _check(tmp_path, [ac], f"test('{test_word}', () => {{}})\n", capsys)
    assert failed is False and "WARN" not in out, out


def test_a_korean_ac_main_could_fail_still_fails(tmp_path, capsys):
    """`비밀번호면` was a 5-character keyword before ISSUE-178, so main could
    FAIL this AC: it still can."""
    failed, out = _check(tmp_path, ["잘못된 비밀번호면 오류 메시지가 보인다"],
                         "test('renders', () => {})\n", capsys)
    assert failed is True and "비밀번호" in out


def test_a_korean_ac_main_skipped_is_advisory_when_unmatched(tmp_path, capsys):
    """PR #220 review round 4: main passed this AC (no 5-character word); a
    FAIL on English tests would block what main let through."""
    failed, out = _check(tmp_path, ["로그인 버튼을 누르면 홈 화면으로 이동한다"],
                         "it('navigates to home after login', () => {})\n", capsys)
    assert failed is False
    assert "WARN: 1 AC item(s) share no word with the tests" in out
    assert "  - 로그인 버튼을 누르면 홈 화면으로 이동한다" in out


def test_an_ac_with_no_word_to_match_is_named_and_not_covered(tmp_path, capsys):
    failed, out = _check(tmp_path, ["홈 앱 등", "Given 200 OK"],
                         "test('x', () => {})\n", capsys)
    assert failed is False
    assert "WARN: 2 AC item(s) could not be checked" in out
    assert "this check does not vouch for them" in out
    assert "Its verdict ignores them" in out
    assert "  - 홈 앱 등" in out and "  - Given 200 OK" in out


def test_unchecked_and_uncovered_are_both_reported(tmp_path, capsys):
    failed, out = _check(tmp_path, ["홈 앱 등", "dashboard renders totals"],
                         "test('x', () => {})\n", capsys)
    assert failed is True
    assert "WARN: 1 AC item(s) could not be checked" in out
    assert "FAIL: 1 AC item(s) have no corresponding test coverage" in out


@pytest.mark.parametrize("word,stem", [
    ("비밀번호면", "비밀번호"), ("화면으로", "화면"), ("설정에서", "설정"),
    ("이동한다", "이동"), ("버튼을", "버튼"), ("로그인", "로그인"),
    ("홈", None), ("앱은", "앱은"), ("가다", "가다"), ("에서는", None), ("에서", None),
    # PR #220 review
    ("결과", "결과"), ("추가", "추가"), ("동의", "동의"), ("속도", "속도"),
    ("표시됩니다", "표시"), ("저장해야", "저장"), ("결과를", "결과"),
    # PR #220 review round 2
    ("전송됨", "전송"), ("로그인한", "로그인"), ("완료된", "완료"), ("삭제할", "삭제"),
    ("있으면", None), ("없는", None), ("경우", None), ("위해", None), ("사용", None),
    # PR #220 review round 3
    ("않습니다", None), ("없습니다", None), ("못하면", None), ("그러나", None),
    ("그래서", None), ("되면", None), ("하도록", None), ("후에", None), ("것을", None),
    ("수가", None), ("값이", None), ("바뀌어야", "바뀌"),
    ("수정", "수정"), ("등록", "등록"), ("전송", "전송"), ("안내", "안내"),
    ("위치", "위치"), ("저장됐다", "저장"), ("이동했다", "이동"), ("보인다", "보인"), ("저장되도록", "저장"),
    ("저장되지", "저장"),
    # PR #220 review round 7
    ("것으로", None), ("것이다", None), ("후에는", None), ("수있다", None), ("값으로", None),
    ("되었는지", None), ("하는지", None), ("되었다", None), ("했는지", None),
    ("갱신되었는지", "갱신"), ("표시하기", "표시"), ("중지", "중지"), ("데이터", "데이터"),
    ("것같은", None), ("수없습니다", None), ("알리는지", "알리"), ("저장되면", "저장"),
])
def test_a_hangul_word_keeps_at_least_two_syllables(word, stem):
    assert vc._ac_keywords(word) == ([stem] if stem else [])


#: The pre-ISSUE-178 stop words, verbatim — not the module's constant, so a
#: change to that list is a change this test sees (PR #220 review).
STOP_WORDS_BEFORE = {"given", "which", "should", "their", "there", "these",
                     "those", "about", "after", "before", "between"}


@pytest.mark.parametrize("word,keywords", [
    ("UI가", []), ("OS에서", []), ("API요청을", ["요청"]),
    ("Dashboard화면", ["dashboard", "화면"]),
])
def test_a_mixed_word_splits_into_its_latin_and_hangul_parts(word, keywords):
    assert vc._ac_keywords(word) == keywords


def test_a_latin_fragment_is_not_matched_inside_another_word(tmp_path, capsys):
    """PR #220 review: `UI가` yielded `ui`, which `build` contains."""
    failed, out = _check(tmp_path, ["UI가 보인다"], "test('build output', () => {})\n", capsys)
    assert "share no word with the tests" in out, out


def test_every_non_hangul_ac_in_the_registry_keeps_its_keywords():
    """English verdicts are unchanged: over every AC line of this repository's
    own issues.md, a line with no Hangul yields the keywords the old rule
    did."""
    text = (ROOT / "issues.md").read_text(encoding="utf-8")
    lines = re.findall(r"(?:^[-*]\s+\[.\]\s+|^\s+\d+\.\s+)(.+)", text, re.MULTILINE)
    lines = [ac for ac in lines if not re.search(r"[\uac00-\ud7a3]", ac)]
    assert len(lines) > 500
    for ac in lines:
        old = [w.lower() for w in re.findall(r"\b\w{5,}\b", ac)
               if w.lower() not in STOP_WORDS_BEFORE]
        assert vc._ac_keywords(ac) == old, ac


def test_an_ac_in_nfd_matches_a_test_in_nfc(tmp_path, capsys):
    """PR #220 review: an AC pasted from macOS is NFD."""
    import unicodedata
    ac = unicodedata.normalize("NFD", "잘못된 비밀번호면 오류 메시지가 보인다")
    assert vc._ac_keywords(ac)[:2] == ["잘못", "비밀번호"]
    failed, _ = _check(tmp_path, [ac], "test('비밀번호', () => {})\n", capsys)
    assert failed is False


def test_a_test_in_nfd_matches_an_ac_in_nfc(tmp_path, capsys):
    import unicodedata
    failed, _ = _check(tmp_path, ["잘못된 비밀번호면 오류"],
                       unicodedata.normalize("NFD", "test('비밀번호', () => {})\n"), capsys)
    assert failed is False


def test_a_grammar_word_does_not_cover_an_ac(tmp_path, capsys):
    """PR #220 review: `없는` in an unrelated comment covered `에러가 없는 경우 저장된다`."""
    failed, out = _check(tmp_path, ["에러가 없는 경우 저장된다"],
                         "// 값이 없는 경우\ntest('x', () => {})\n", capsys)
    assert "share no word with the tests" in out, out


def test_when_no_ac_is_checkable_the_pass_is_said_to_cover_none(tmp_path, capsys):
    failed, out = _check(tmp_path, ["홈 앱 등", "Given 200 OK"], "test('x', () => {})\n", capsys)
    assert failed is False
    assert "WARN: none of the 2 AC item(s) could be checked" in out
    assert "says NOTHING about AC coverage" in out


def test_some_checkable_acs_do_not_print_the_none_line(tmp_path, capsys):
    _, out = _check(tmp_path, ["홈 앱 등", "로그인 화면"], "test('로그인', () => {})\n", capsys)
    assert "none of the" not in out and "WARN: 1 AC item(s) could not be checked" in out


def test_a_dependent_noun_ac_does_not_fail_on_its_particle(tmp_path, capsys):
    """PR #220 review round 3: `값이 바뀌어야 함` kept `값이` and `바뀌어야`, so a
    test naming `값` and `바뀌` failed an AC main never checked."""
    failed, out = _check(tmp_path, ["값이 바뀌어야 함"], "test('값이 바뀌면', () => {})\n", capsys)
    assert failed is False, out


def test_a_negation_ending_does_not_cover_an_ac(tmp_path, capsys):
    failed, out = _check(tmp_path, ["결제 버튼이 보이지 않습니다"],
                         "// 캐시는 저장되지 않습니다\ntest('x', () => {})\n", capsys)
    assert "share no word with the tests" in out, out


def test_a_stop_word_alone_did_not_make_an_ac_blockable(tmp_path, capsys):
    """`Given` is a 5-character stop word: main had no keyword for this AC."""
    failed, out = _check(tmp_path, ["Given 로그인 화면"], "it('renders', () => {})\n", capsys)
    assert failed is False and "share no word with the tests" in out


def test_an_ac_main_could_fail_keeps_mains_keywords_first(tmp_path, capsys):
    """PR #220 review round 5: nine Hangul stems pushed `verify_session` past
    the 7-keyword cap, so an AC main passed FAILed."""
    ac = "사용자가 로그인 버튼을 누르면 홈 화면으로 이동하고 세션 쿠키가 저장된다 (verify_session)"
    failed, out = _check(tmp_path, [ac], "def test_verify_session():\n    assert x\n", capsys)
    assert failed is False, out


def test_an_ac_main_could_fail_is_not_covered_by_a_short_stem(tmp_path, capsys):
    """PR #220 review round 5: `오류` in a comment covered an AC main FAILed."""
    failed, out = _check(tmp_path, ["잘못된 비밀번호면 오류 메시지가 보인다"],
                         "// 오류 처리\ntest('메시지', () => {})\n", capsys)
    assert failed is True, out


def test_an_ac_main_could_fail_is_covered_by_its_keywords_stem(tmp_path, capsys):
    failed, out = _check(tmp_path, ["잘못된 비밀번호면 오류 메시지가 보인다"],
                         "test('비밀번호 검증', () => {})\n", capsys)
    assert failed is False, out


@pytest.mark.parametrize("ac", ["HTTP에서는 OK", "있어야합니다"])
def test_an_ac_main_could_fail_is_not_waved_through_when_no_stem_is_left(tmp_path, capsys, ac):
    """PR #220 review round 6: no new keyword, but main had one and could FAIL."""
    failed, out = _check(tmp_path, [ac], "it('renders', () => {})\n", capsys)
    assert failed is True, out


@pytest.mark.parametrize("ac", ["API요청을 보낸다", "Dashboard화면 표시"])
def test_a_mixed_word_does_not_lend_its_hangul_fragment(tmp_path, capsys, ac):
    """PR #220 review round 6: `요청` / `화면` covered an AC main FAILed."""
    failed, out = _check(tmp_path, [ac], "// 요청 헤더 화면\nit('x', () => {})\n", capsys)
    assert failed is True, out


def test_an_nfd_ac_main_could_fail_still_fails(tmp_path, capsys):
    """PR #220 review round 7: NFD `로그인 버튼` had 5+ character words for
    main, which FAILed it; NFC first made it advisory."""
    import unicodedata
    ac = unicodedata.normalize("NFD", "로그인 버튼")
    failed, out = _check(tmp_path, [ac], "it('renders', () => {})\n", capsys)
    assert failed is True, out
    failed, out = _check(tmp_path, [ac], "it('로그인', () => {})\n", capsys)
    assert failed is False, out


# ── ISSUE-184: a common stem alone does not match an advisory AC ─────


@pytest.mark.parametrize("test_text", [
    "// 결과를 확인한다\ntest('renders', () => {})\n",
    "test('x', () => { /* 표시 확인 */ })\n",
])
def test_a_common_stem_alone_does_not_match_an_advisory_ac(tmp_path, capsys, test_text):
    failed, out = _check(tmp_path, ["로그인 버튼을 누르면 확인 창을 표시한다"], test_text, capsys)
    assert failed is False
    assert "WARN: 1 AC item(s) share no word with the tests" in out, out


def test_a_common_stem_beside_a_specific_one_matches(tmp_path, capsys):
    failed, out = _check(tmp_path, ["로그인 버튼을 누르면 확인 창을 표시한다"],
                         "// 로그인 확인\ntest('x', () => {})\n", capsys)
    assert failed is False and "WARN" not in out, out


def test_an_ac_of_only_common_stems_matches_any_of_them(tmp_path, capsys):
    """Otherwise such an AC would WARN however well it is tested."""
    failed, out = _check(tmp_path, ["결과를 확인한다"], "test('결과 확인', () => {})\n", capsys)
    assert failed is False and "WARN" not in out, out


def test_a_common_stem_still_counts_for_an_ac_main_could_fail(tmp_path, capsys):
    """The rule decides a WARN only: an AC with 5+-character words is decided
    by main's keywords and their stems, as in 0.13.6 — `표시되어야` gives
    `표시`, and a test naming `표시` covers it."""
    failed, out = _check(tmp_path, ["배너가 표시되어야 한다"], "// 표시\ntest('x', () => {})\n", capsys)
    assert failed is False, out


# ── ISSUE-185: a Latin word with a Korean particle ───────────────────

GEMINI = "Given Gemini가 빈 응답을 줄 때, when 답을 받으면, then 다시 요청한다"


@pytest.mark.parametrize("title", [
    "retries when Gemini returns an empty reply",
    "Gemini에 다시 요청한다",
])
def test_a_latin_word_with_a_particle_is_covered_without_the_particle(tmp_path, capsys, title):
    failed, out = _check(tmp_path, [GEMINI], f"test('{title}', () => {{}})\n", capsys)
    assert failed is False, out


def test_a_latin_word_with_a_particle_still_fails_when_nothing_matches(tmp_path, capsys):
    failed, out = _check(tmp_path, [GEMINI], "test('renders the header', () => {})\n", capsys)
    assert failed is True, out


@pytest.mark.parametrize("ac,test_text", [
    # PR #220 review round 6: the Hangul part of a mixed word stays out.
    ("Given api요청을 보내면, then 결과를 저장한다", "test('요청 결과 저장', () => {})\n"),
    # A number is not a word: `10000원` stays literal (PR #224 review).
    ("Given 잔액이 10000원 미만이면, then 결제를 거절한다",
     "jest.setTimeout(10000)\ntest('times out after 10000 ms', () => {})\n"),
    # A Latin part under 5 characters stays literal.
    ("Given jest를 실행하면, then 결과를 저장한다", "test('runs jest and saves', () => {})\n"),
    # The Latin part is matched in test titles and names only: `false` and
    # `render` are in the body of nearly every JS test (PR #224 review round 2).
    ("Given 응답이 false로 오면, then 재시도한다",
     "test('renders', async () => { expect(render()).toBe(false) })\n"),
    ("Given render가 실패하면, then 재시도한다",
     "test('shows the header', () => { render(<App />) })\n"),
    (GEMINI, "// gemini client\ntest('renders the header', () => {})\n"),
])
def test_a_mixed_word_still_fails_as_in_0_13_6(tmp_path, capsys, ac, test_text):
    failed, out = _check(tmp_path, [ac], test_text, capsys)
    assert failed is True, out


@pytest.mark.parametrize("test_text", [
    # Round 7: what looks like a comment opener inside a string, an
    # apostrophe in a double-quoted title, a skip marker elsewhere in a
    # comment.
    "const g = 'src/*.ts'\ntest('retries gemini', () => {})\n/** doc */\n",
    "test('issue #12 gemini retries', () => {})\n",
    "test(\"doesn't drop gemini\", () => {})\n",
    # An arrow body (round 8).
    "describe('a', () => test('retries gemini', () => {}))\n",
    "# @pytest.mark.skip\ndef test_retries_gemini(): pass\n",
])
def test_a_title_survives_what_only_looks_like_a_comment(tmp_path, capsys, test_text):
    failed, out = _check(tmp_path, [GEMINI], test_text, capsys)
    assert failed is False, out


def test_a_letter_and_digit_part_is_kept(tmp_path, capsys):
    """`OAuth2로` gives `oauth2`: a digit beside a letter is still a word."""
    failed, out = _check(tmp_path, ["Given OAuth2로 로그인하면, then 토큰을 받는다"],
                         "test('logs in with oauth2', () => {})\n", capsys)
    assert failed is False, out


@pytest.mark.parametrize("test_text", [
    "def test_retries_when_gemini_is_empty():\n    pass\n",
    "describe('Gemini', () => { it('retries', () => {}) })\n",
])
def test_a_latin_part_matches_a_test_name_or_a_describe_title(tmp_path, capsys, test_text):
    failed, out = _check(tmp_path, [GEMINI], test_text, capsys)
    assert failed is False, out


# ── PR #224 review round 3 ───────────────────────────────────────────

@pytest.mark.parametrize("test_text", [
    "it.skip('retries gemini', () => {})\n",
    "test.todo('retries gemini')\n",
    "describe.skip('gemini', () => { it('x', () => {}) })\n",
    "test('renders', () => { expect(/x/.test('gemini')).toBe(true) })\n",
    # A commented-out test, and a skipped Python test (round 5).
    "// test('retries gemini', () => {})\ntest('renders', () => {})\n",
    "  # def test_retries_gemini(): pass\ndef test_renders(): pass\n",
    "@pytest.mark.skip(reason='later')\ndef test_retries_gemini():\n    pass\n",
    "@pytest.mark.xfail\n@pytest.mark.slow\nasync def test_retries_gemini():\n    pass\n",
    # Round 6: a multi-line decorator, a skipped class, a block comment, a
    # trailing comment, a quoted call.
    "@pytest.mark.skip(\n    reason='x')\ndef test_retries_gemini(): pass\n",
    "@pytest.mark.skip\nclass TestG:\n    def test_retries_gemini(self): pass\n",
    "/*\ntest('retries gemini', () => {})\n*/\ntest('x', () => {})\n",
    "foo() // test('retries gemini')\ntest('x', () => {})\n",
    "const s = \"test('retries gemini')\";\ntest('x', () => {})\n",
])
def test_a_test_that_never_runs_or_a_method_call_gives_no_title(tmp_path, capsys, test_text):
    failed, out = _check(tmp_path, [GEMINI], test_text, capsys)
    assert failed is True, out


@pytest.mark.parametrize("ac,title", [
    ("확인 창을 표시한다", "확인 창 표시"),
    ("결과를 빨리 출력한다", "결과 출력"),
    ("오류 시 다시 실행한다", "오류 시 실행"),
])
def test_two_common_stems_beside_an_unmatched_word_count(tmp_path, capsys, ac, title):
    failed, out = _check(tmp_path, [ac], f"test('{title}', () => {{}})\n", capsys)
    assert failed is False and "share no word" not in out, out


def test_the_common_set_holds_what_the_stemmer_makes_of_its_words():
    assert {"보인", "보여준", "보여야", "보여줘야", "보이", "정상적", "보이게"} <= vc._HANGUL_COMMON_STEMS
    assert vc._HANGUL_COMMON_STEMS == frozenset(
        k for w in vc._HANGUL_COMMON_WORDS for k in vc._ac_keywords(w))


def test_an_inflected_common_verb_alone_still_warns(tmp_path, capsys):
    failed, out = _check(tmp_path, ["로그인 버튼이 보인다"],
                         "// 화면에 보인다\ntest('x', () => {})\n", capsys)
    assert failed is False and "share no word" in out, out


@pytest.mark.parametrize("ac,test_text,warns", [
    # One common stem in a title is still one stem.
    ("로그인 버튼을 누르면 확인 창을 표시한다", "test('확인', () => {})\n", True),
    # `테스트` is common: in every test file's comments.
    ("결제 모듈이 테스트를 통과한다", "// 테스트\ntest('x', () => {})\n", True),
    # A grouping title names no behaviour (PR #224 review round 4).
    ("로그인 결과를 확인한다", "describe('결과 확인', () => {})\n", True),
    # A commented-out title does not count its two common stems.
    ("로그인 버튼을 누르면 확인 창을 표시한다", "// test('확인 표시', () => {})\ntest('x', () => {})\n", True),
    # One word holding two common stems is one word; a Playwright group
    # title names no behaviour (round 6).
    ("결제 성공 시 성공적 저장", "test('성공적', () => {})\n", True),
    ("로그인 결과를 확인한다", "test.describe('결과 확인', () => {})\n", True),
    # One stem written twice is one stem (round 7).
    ("로그인 버튼을 누르면 확인 창을 표시한다", "test('확인 후 확인됨', () => {})\n", True),
    # Two common stems as two words of one Python test name count.
    ("확인 창을 표시한다", "def test_확인_창_표시():\n    pass\n", False),
    # Polite and past forms of 보이다 are common too.
    ("로그인 화면이 보입니다", "// 잘 보입니다\ntest('x', () => {})\n", True),
    ("로그인 버튼이 보였다", "// 보였다\ntest('x', () => {})\n", True),
    # An AC of nothing but common stems is matched by any of them, even in
    # a comment.
    ("결과를 확인한다", "// 확인\ntest('x', () => {})\n", False),
])
def test_the_common_stem_rule_rows(tmp_path, capsys, ac, test_text, warns):
    failed, out = _check(tmp_path, [ac], test_text, capsys)
    assert failed is False and ("share no word" in out) is warns, out
