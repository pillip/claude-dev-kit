"""ISSUE-136: the GREEN leg and the post-merge smoke withhold
`--passWithNoTests` where `scripts.test`'s LAST command rejects it (`node`
with `--test` / `-e` / `--eval` / `-p` / `--print`) or is mocha, and send it
everywhere else, as before. One run, decided from the script alone.

Before: both legs always ran `npm test -- --passWithNoTests`, so a passing
`node --test` / `node -e` project failed (`node: bad option`, exit 9) and the
smoke recommended reverting it.

Measured at real npm: the runners below are tiny shell scripts in
`node_modules/.bin` (npm puts that on PATH) that record their own "$@" and
model the measured exit codes — jest 29.7.0 with no matching tests exits 1
bare and 0 with the flag.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402

needs_npm = pytest.mark.skipif(
    not (shutil.which("npm") and shutil.which("node")),
    reason="needs real npm and node")


def _project(tmp_path: Path, script: str, bins: dict[str, str] | None = None):
    (tmp_path / "package.json").write_text(
        json.dumps({"name": "p", "version": "1.0.0",
                    "scripts": {"test": script}}))
    for name, body in (bins or {}).items():
        b = tmp_path / "node_modules" / ".bin" / name
        b.parent.mkdir(parents=True, exist_ok=True)
        b.write_text("#!/bin/sh\n" f'echo "$@" >> "{tmp_path}/argv.log"\n' + body)
        b.chmod(0o755)
    return tmp_path


def _argv(root: Path) -> list[str]:
    log = root / "argv.log"
    return log.read_text().splitlines() if log.exists() else []


JEST_NO_TESTS = ('case "$*" in *--passWithNoTests*) exit 0;; esac\n'
                 'echo "No tests found, exiting with code 1"; exit 1\n')


def _green(root):
    return vc._run_js_tests_in_worktree(str(root))


# --- real npm -------------------------------------------------------------

@needs_npm
@pytest.mark.parametrize("script", ['node -e "process.exit(0)"', "node --test"])
def test_a_strict_argv_runner_that_passes_passes_GREEN(tmp_path, script):
    root = _project(tmp_path, script)
    if script == "node --test":
        (root / "a.test.js").write_text(
            'require("node:test")("a", () => {});\n')
    assert _green(root) is True


@needs_npm
def test_a_failing_strict_argv_runner_reports_its_own_failure(tmp_path,
                                                              capsys):
    root = _project(tmp_path, 'node -e "console.log(\'boom\'); process.exit(3)"')
    assert _green(root) is False
    out = capsys.readouterr().out
    assert "exit 3" in out and "bad option" not in out


@needs_npm
@pytest.mark.parametrize("rc,ok", [(0, True), (1, False)])
def test_mocha_is_never_handed_the_flag(tmp_path, rc, ok):
    root = _project(tmp_path, "mocha", {"mocha": f"exit {rc}\n"})
    assert _green(root) is ok
    assert _argv(root) == [""]


@needs_npm
@pytest.mark.parametrize("script", [
    "jest", "jest --ci", "jest --testPathIgnorePatterns mocha",
    "tsc && jest", "CI=1 jest", "npx jest"])
def test_jest_with_no_matching_tests_still_passes(tmp_path, script):
    """The flag is sent, as before, whatever the output looks like."""
    bins = {"jest": JEST_NO_TESTS, "tsc": "exit 0\n"}
    root = _project(tmp_path, script, bins)
    assert _green(root) is True
    assert _argv(root)[-1].endswith("--passWithNoTests")


@needs_npm
@pytest.mark.parametrize("rc,ok", [(0, True), (1, False)])
def test_jest_verdicts_are_unchanged(tmp_path, rc, ok):
    root = _project(tmp_path, "jest", {"jest": f"exit {rc}\n"})
    assert _green(root) is ok


@needs_npm
def test_a_wrapper_still_gets_the_flag(tmp_path):
    """An indirect script declaring mocha: the RED leg withholds; here
    withholding is the blocking direction, so the flag is sent."""
    root = _project(tmp_path, "run-tests", {"run-tests": JEST_NO_TESTS})
    data = json.loads((root / "package.json").read_text())
    data["devDependencies"] = {"mocha": "^10", "jest": "^29"}
    (root / "package.json").write_text(json.dumps(data))
    assert _green(root) is True


@needs_npm
def test_the_smoke_passes_a_strict_argv_runner(tmp_path, capsys):
    root = _project(tmp_path, 'node -e "process.exit(0)"')
    real_run = vc._run

    def run(cmd, **kw):
        if cmd == ["git", "branch", "--show-current"]:
            return MagicMock(returncode=0, stdout="main\n", stderr="")
        if cmd[:1] == ["git"]:
            return MagicMock(returncode=0, stdout="", stderr="")
        return real_run(cmd, **kw)

    with patch.object(vc, "_run", side_effect=run), \
         patch.object(vc, "_repo_root", return_value=root), \
         patch.object(vc, "_default_branch", return_value="main"), \
         patch.object(vc, "_run_verify_gates", return_value=True):
        assert vc.verify_ship_smoke("ISSUE-001") is True
    assert "Consider reverting" not in capsys.readouterr().out


# --- the decision, table-driven ------------------------------------------

@pytest.mark.parametrize("script,sent", [
    ("node --test", False), ('node -e "x"', False), ("node --eval x", False),
    ("node -p 1", False), ("node --print 1", False),
    ("tsc && node --test", False), ("FOO=1 node --test", False),
    ("mocha", False), ("_mocha", False), ("./node_modules/.bin/mocha", False),
    ("npx mocha", False), ("jest && mocha", False),
    ("node ./run-tests.js", True), ("node --test | tap-spec", True),
    ("jest", True), ("vitest run", True), ("react-scripts test", True),
    ("jest --testPathIgnorePatterns mocha", True), ("mocha && jest", True),
    ('jest --testPathPattern="a|b"', True), ("echo $(node --test)", True),
    ("", True),
    # PR #212 review round 4
    ("node --test 2>&1", False), ("mocha >&2", False), ("node --test &>log", False),
    ("c8 node --test", False), ("nyc mocha", False), ("nyc --reporter=lcov mocha", False),
    ("cross-env CI=1 mocha", False), ("env FOO=1 node --test", False),
    ("npx --yes mocha", False), ("dotenv -e .env -- node --test", False),
    ('node -pe "1"', False), ("node --eval=1", False), ("node --print=1", False),
    ("node -r ts-node/register --test", False), ("node --require=x --test", False),
    ("node ./run-jest.js --test", True), ("node scripts/test.js -p 1", True),
    ("node -- --test", True),
    ("jest --testNamePattern=a#b && node --test", False),
    ("mocha --grep a#b", False),
    ("jest ;", False), ("jest\n", False),
    # ISSUE-173: separate-value options, substitution, more launchers
    ("node --env-file .env --test", False), ("node --test-reporter spec --test", False),
    ("node --test-concurrency 1 --test", False), ("node --input-type module -e 1", False),
    ("c8 -r lcov node --test", False), ("nyc --reporter lcov mocha", False),
    ("npx -p mocha@10 mocha", False), ('node --test $(find test -name "*.test.js")', False),
    ("node --test `ls test`", False), ("time mocha", False), ("nice -n 5 mocha", False),
    ("xvfb-run -a mocha", False), ("npm exec mocha", False), ("pnpm exec mocha", False),
    ("pnpm dlx mocha", False), ("yarn mocha", False),
    ("time jest", True), ("yarn jest", True), ("npm exec jest", True),
    ("xvfb-run -a jest", True), ("jest $(cat args)", True),
    ("node --inspect scripts/run-jest", True), ("node --env-file .env app.js --test", True),
    # how far the lenient read of node's options goes
    ("node --env-file=.env run --test", True), ("node run --test", True),
    ("node --inspect scripts/t.js --test", True), ("node --x a b --test", True),
    ("node --env-file .env -pe 1", False),
    # an unreadable script: only its last command, with substitutions dropped
    ("node --test $(find . -name '*.js' | sort)", False),
    ("tsc && node --test `ls`", False), ("node --test `ls` && jest", True),
    ("node --test $(ls) | tap-spec", True),
    # PR #218 review
    ('node --test $(find test -name "*.js") 2>&1', False),
    ("node --test $(ls) &>log", False),
    ("node --test $(ls) \\\n  --test-reporter spec", False),
    ("node --import ./register.mjs --test-reporter spec --test", False),
    ("npx mocha@10 test/", False), ("pnpm dlx mocha@10.2.0", False),
    ("npx jest@29", True), ("npx @scope/runner", True),
    ("node --inspect scripts/run-tests --test", True),
    ("node --expose-gc node_modules/.bin/jest -e", True),
    # PR #218 review round 2
    ("yarn --cwd packages/node mocha", False),
    ("pnpm --filter=./packages/node exec mocha", False),
    ("CFG=a/mocha jest $(ls)", True), ("npx -p mocha jest", True),
    ("npx -p mocha@10 -p jest jest", True), ("npx --yes jest tests/mocha", True),
    ("node --dns-result-order ipv4first --test", False),
    ("node --test-coverage-lines 80 --test", False),
    ('node --test --test-name-pattern "a|b" $(ls)', False),
    ("node --test $(ls) ;", False), ('jest "a|b" $(ls) | tap-spec', True),
    ("./node_modules/.bin/mocha $(ls)", False), ("npx -p mocha -- jest", True),
    ("c8 ./node_modules/.bin/mocha", False), ("npx --yes jest --selectProjects mocha", True),
    ("node --test $(ls)\njest", True),
    ('node --test --test-name-pattern "a ; b" $(ls)', False),
    # PR #218 review round 3
    ("nyc node_modules/mocha/bin/_mocha", False), ("npx node_modules/mocha/bin/mocha", False),
    ("NODE_ENV=test node_modules/mocha/bin/mocha", False), ("env /usr/bin/node --test", False),
    ("npx --yes node_modules/mocha/bin/mocha", False),
    ("lerna run test --scope mocha", True), ("time -p mocha", False),
    # PR #218 review round 4
    ("jest $(ls) ;", False), ("jest $(ls)\n", False), ("jest `ls` &", False),
    ("(node --test $(ls))", False), ("node -r $(x) --test", False),
    ("node --test-reporter $(echo spec) --test", False),
    ("node --experimental-test-isolation none --test", False),
    ("node --heapsnapshot-near-heap-limit 3 --test", False),
    ("yarn workspace mocha test", True), ("pnpm -F mocha test", True),
    ("nx test mocha", True), ("timeout 60 mocha", False), ("timeout 60 jest", True),
    ("npx --yes mocha test/", False), ("yarn run mocha", False),
    ("npm exec -- mocha", False), ("npm -w pkg exec mocha", False),
    ("pnpm --filter mocha exec jest", True), ("npm test mocha", True),
    ("env -u HOME node --test", False), ("nice -n 5 jest", True),
    ("npx -c mocha jest", True), ("pnpm -F mocha exec jest", True),
    ("yarn run run mocha", True),
    # PR #218 review round 5
    ("jest $((1+2))", True), ("jest --maxWorkers=$((N))", True),
    ("jest $(echo $(ls))", True), ('jest $(find . -name "*.(js)")', True),
    ("node --test $(echo $(ls))", False), ("jest $(unclosed", True),
    ("node --test $(unclosed", True), ("node --test `ls; true`", False),
    ("c8 -c .c8rc.json mocha", False), ("c8 --config .c8rc mocha", False),
    ("nyc --cache-dir x mocha", False),
    # ISSUE-176: quotes inside and around a substitution
    ('node --test $(ls | grep -v "(")', False), ("node --test $(ls | grep -v '(')", False),
    ("node --test $(ls | grep -v \\()", False), ('mocha $(echo ")")', False),
    ('node --test $(echo "a \\" ( b")', False),
    ("node --test --test-name-pattern '$('", False),
    ("mocha --grep '$(' test", False), ("mocha -g 'a $( b'", False),
    ('jest $(ls | grep -v "(")', True), ("jest -t '$('", True),
    ('jest -t "it\'s $(x)"', True), ('node --test "it\'s $(ls)"', False),
    # A quote with no partner: the plain parenthesis count decides, as before.
    ("node --test $(echo 'unclosed)", False), ('node --test $(echo "unclosed)', False),
    (r"node --test $(echo $'\'') x", False), (r"jest $(echo $'\'') x", True),
    ("node --test $(echo 'a(b)", True), ("mocha $(echo \"x) && jest", True),
    ('node --test "$(ls)"', False), ("jest '$(' && node --test", False),
    # an apostrophe inside double quotes does not open a single-quoted span
    ('node --test "a\'b" $(ls | grep -v "(") "c\'d"', False),
    # PR #234 review: backslashes, nesting and backticks
    (r'''node --test "a \" b" --test-name-pattern '$(' '''.strip(), False),
    (r"jest -t it\'s $(ls)", True), (r"node --test it\'s $(ls)", False),
    ('jest $(echo "$(echo ")")")', True),
    ('node --test $(grep -l "$(echo "f(")" -r test)', False),
    ("mocha `echo '` $(ls) `echo '`", False), ("jest `echo '` $(ls) `echo '`", True),
    ("mocha -g '`x`'", False), ("node --test `ls | grep -v \"(\"`", False),
    (r"node --test \`not a span", False), ("node --test $(ls) `unpaired", False),
    ("jest `unpaired && node --test", False),
    # PR #234 review round 3: bash's $'…', and a quote with no partner
    (r"node --test $'a\'b' $(ls | grep x)", False), (r"mocha -g $'it\'s' $(ls | grep x)", False),
    (r"jest -t $'it\'s' $(ls | grep x)", True), (r"node --test $'plain' $(ls | grep x)", False),
    ("node --test it's $(ls | grep x)", False), ("jest it's $(ls | grep x)", True),
    (r"node --test $'unclosed $(ls | grep x)", False),
    (r"mocha -g $'a(b' '$('", False),
    (r"node --test $'a\'b' '$('", False), (r"mocha -g $'it\'s' -f '$('", False),
    # ISSUE-176: launcher value options
    ("npx --registry https://r.example mocha", False),
    ("npx --prefix ../tools mocha", False), ("npx --loglevel silent mocha", False),
    ("npm exec --registry https://r.example -- mocha", False),
    ("npm --loglevel error exec mocha", False),
    ("pnpm --reporter silent exec mocha", False),
    ("pnpm --workspace-concurrency 1 exec mocha", False),
    ("npx --registry https://r.example jest", True),
    ("npx --registry=https://r.example mocha", False),
    ("pnpm --reporter silent exec jest", True),
    ("pnpm --workspace-concurrency 1 exec jest", True),
    ("npx --prefix mocha jest", True), ("npx --loglevel silent node --test", False),
])
def test_which_last_commands_get_the_flag(tmp_path, script, sent):
    root = _project(tmp_path, script)
    assert vc._green_sends_pass_with_no_tests(root)[0] is sent


def test_deep_nesting_is_answered_not_raised(tmp_path):
    """PR #234 review round 2: one call per `"$(` level raised
    RecursionError at about a thousand."""
    for levels in (25, 40, 3000):
        script = "mocha " + '$("' * levels
        assert vc._drop_substitutions(script) is None
        assert vc._green_sends_pass_with_no_tests(_project(tmp_path, script))[0] is True
    closed = "node --test " + '$(echo "' * 25 + "x" + '")' * 25
    assert vc._drop_substitutions(closed) == "node --test  __subst__ "
    assert vc._green_sends_pass_with_no_tests(_project(tmp_path, closed))[0] is False


def test_an_unreadable_package_json_sends_the_flag(tmp_path):
    (tmp_path / "package.json").write_text("{")
    assert vc._green_sends_pass_with_no_tests(tmp_path)[0] is True


# --- each call site, with the runner mocked ------------------------------

@pytest.mark.parametrize("site", ["green", "smoke"])
@pytest.mark.parametrize("script,argv", [
    ("node --test", ["npm", "test"]),
    ("jest", ["npm", "test", "--", "--passWithNoTests"])])
def test_each_call_site_builds_the_decided_argv(tmp_path, site, script, argv):
    root = _project(tmp_path, script)
    cmds = []

    def run(cmd, **_):
        cmds.append(list(cmd))
        if cmd == ["git", "branch", "--show-current"]:
            return MagicMock(returncode=0, stdout="main\n", stderr="")
        return MagicMock(returncode=0, stdout="", stderr="")

    with patch.object(vc, "_run", side_effect=run), \
         patch.object(vc, "_repo_root", return_value=root), \
         patch.object(vc, "_default_branch", return_value="main"), \
         patch.object(vc, "_run_verify_gates", return_value=True):
        if site == "green":
            assert vc._run_js_tests_in_worktree(str(root)) is True
        else:
            assert vc.verify_ship_smoke("ISSUE-001") is True
    assert [c for c in cmds if c[:2] == ["npm", "test"]] == [argv]


@pytest.mark.parametrize("script,parsed", [
    ("mocha --grep a#b", ("mocha", ["mocha", "--grep", "a#b"])),
    ("node --test 2>&1", ("node", ["node", "--test"])),
    ("mocha --require @babel/register",
     ("mocha", ["mocha", "--require", "@babel/register"])),
    ('tsc && FOO=1 npx jest --testPathPattern="a|b"',
     ("jest", ["jest", "--testPathPattern=a|b"])),
    ("node --test\n", ("", [])),
    ("jest ;", ("", [])),
    ("jest &", ("", [])),
    ("echo $(date) && node --test", None),  # substitution is not read
    ("echo `date` && node --test", None),
    ('jest "unterminated', None),
])
def test_the_last_command_is_read_word_by_word(script, parsed):
    assert vc._last_command_binary(script) == parsed



# --- ISSUE-173 at real npm -------------------------------------------------

#: Launchers not on every machine, faked to drop their own arguments and run
#: the rest, as the real ones do.
LAUNCHERS = {"xvfb-run": 'shift; exec "$@"\n', "c8": 'shift 2; exec "$@"\n',
             "nyc": 'shift 2; exec "$@"\n', "yarn": 'exec "$@"\n',
             "pnpm": 'shift; exec "$@"\n', "npx": 'shift 2; exec "$@"\n'}
NODE_TEST = 'require("node:test")("a", () => {});\n'


@needs_npm
@pytest.mark.parametrize("script", [
    "node --env-file .env --test", "node --test-reporter spec --test",
    "node --test-concurrency 1 --test", "node --input-type module -e 1",
    'node --test $(find test -name "*.test.js")', "c8 -r lcov node --test",
    # ISSUE-176: a quoted parenthesis inside the substitution
    'node --test $(ls test/*.test.js | grep -v "(")',
    "node --test $(ls test/*.test.js | grep -v '(')"])
def test_node_behind_these_shapes_passes_GREEN(tmp_path, script):
    """AC 1: each sent the flag, so node exited 9 (`bad option`)."""
    root = _project(tmp_path, script, {"c8": LAUNCHERS["c8"]})
    (root / ".env").write_text("A=1\n")
    (root / "test").mkdir()
    (root / "test" / "a.test.js").write_text(NODE_TEST)
    (root / "a.test.js").write_text(NODE_TEST)
    assert _green(root) is True


@needs_npm
@pytest.mark.parametrize("script", [
    "nyc --reporter lcov mocha", "npx -p mocha@10 mocha", "time mocha",
    "nice -n 5 mocha", "xvfb-run -a mocha", "yarn mocha", "pnpm exec mocha",
    "pnpm dlx mocha"])
def test_mocha_behind_these_launchers_is_not_handed_the_flag(tmp_path, script):
    """AC 1, mocha: a passing suite passes, and mocha's argv has no flag."""
    root = _project(tmp_path, script, {"mocha": "exit 0\n", **LAUNCHERS})
    assert _green(root) is True
    assert not any("--passWithNoTests" in line for line in _argv(root)), _argv(root)


@needs_npm
@pytest.mark.parametrize("script", [
    "time jest", "nice -n 5 jest", "xvfb-run -a jest", "c8 -r lcov jest",
    "nyc --reporter lcov jest", "yarn jest", "pnpm exec jest"])
def test_jest_with_no_matching_tests_behind_these_launchers_still_passes(
        tmp_path, script):
    """AC 2: the flag is still sent to jest behind each launcher."""
    root = _project(tmp_path, script, {"jest": JEST_NO_TESTS, **LAUNCHERS})
    assert _green(root) is True
    assert _argv(root)[-1].endswith("--passWithNoTests"), _argv(root)


#: ISSUE-176: the launcher's own value option, then (pnpm) its subcommand.
VALUE_OPTION_LAUNCHERS = {
    "npx --registry https://r.example {runner}": {"npx": 'shift 2; exec "$@"\n'},
    "pnpm --reporter silent exec {runner}": {"pnpm": 'shift 3; exec "$@"\n'},
}


@needs_npm
@pytest.mark.parametrize("script", sorted(VALUE_OPTION_LAUNCHERS))
def test_mocha_behind_a_launcher_value_option_is_not_handed_the_flag(tmp_path, script):
    """ISSUE-176 AC 2: the option's value was read as the command, so the
    flag went to mocha."""
    root = _project(tmp_path, script.format(runner="mocha"),
                    {"mocha": "exit 0\n", **VALUE_OPTION_LAUNCHERS[script]})
    assert _green(root) is True
    assert _argv(root) and not any("--passWithNoTests" in line for line in _argv(root)), \
        _argv(root)


@needs_npm
@pytest.mark.parametrize("script", sorted(VALUE_OPTION_LAUNCHERS))
def test_jest_behind_a_launcher_value_option_still_gets_the_flag(tmp_path, script):
    root = _project(tmp_path, script.format(runner="jest"),
                    {"jest": JEST_NO_TESTS, **VALUE_OPTION_LAUNCHERS[script]})
    assert _green(root) is True
    assert _argv(root)[-1].endswith("--passWithNoTests"), _argv(root)
