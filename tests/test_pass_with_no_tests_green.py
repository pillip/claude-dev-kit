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
])
def test_which_last_commands_get_the_flag(tmp_path, script, sent):
    root = _project(tmp_path, script)
    assert vc._green_sends_pass_with_no_tests(root)[0] is sent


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
