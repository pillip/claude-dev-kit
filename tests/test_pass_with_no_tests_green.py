"""ISSUE-136: the GREEN leg and the post-merge smoke hand `npm test` the
`--passWithNoTests` flag only on a retry after a bare run that found no
tests (jest/vitest exit 1), and never to a `scripts.test` that runs mocha
last.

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
import shlex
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


@needs_npm
@pytest.mark.parametrize("script", ['node -e "process.exit(0)"', "node --test"])
def test_a_strict_argv_runner_that_passes_passes_GREEN(tmp_path, script):
    root = _project(tmp_path, script)
    if script == "node --test":
        (root / "a.test.js").write_text(
            'require("node:test")("a", () => {});\n')
    assert _green(root) is True


@needs_npm
def test_a_strict_argv_runner_that_fails_still_fails(tmp_path):
    root = _project(tmp_path, 'node -e "process.exit(3)"')
    assert _green(root) is False


@needs_npm
@pytest.mark.parametrize("rc,ok", [(0, True), (1, False)])
def test_mocha_is_never_handed_the_flag(tmp_path, rc, ok):
    # mocha prints "No test files found" too: the retry guard must not be
    # what keeps the flag away from it.
    root = _project(tmp_path, "mocha",
                    {"mocha": ('echo "No test files found, exiting with code '
                               f'1"; exit {rc}\n')})
    assert _green(root) is ok
    assert _argv(root) and not any("--passWithNoTests" in a for a in _argv(root))


@needs_npm
def test_jest_with_no_matching_tests_passes_through_the_retry(tmp_path):
    root = _project(tmp_path, "jest", {"jest": JEST_NO_TESTS})
    assert _green(root) is True
    assert _argv(root) == ["", "--passWithNoTests"]


@needs_npm
@pytest.mark.parametrize("rc,ok", [(0, True), (1, False)])
def test_jest_verdicts_are_unchanged(tmp_path, rc, ok):
    root = _project(tmp_path, "jest", {"jest": f"exit {rc}\n"})
    assert _green(root) is ok


FLAKY_ONCE = ('if [ -e "$0.ran" ]; then exit 0; fi; touch "$0.ran"\n'
              'echo "Tests: 1 failed"; exit 1\n')


@needs_npm
def test_a_real_failure_is_not_re_run_into_a_pass(tmp_path):
    """PR #212 review: a flaky test that fails once and would pass a second
    run is the bare run's verdict, not the retry's."""
    root = _project(tmp_path, "jest", {"jest": FLAKY_ONCE})
    assert _green(root) is False
    assert _argv(root) == [""]


@needs_npm
def test_a_failing_strict_argv_runner_reports_its_own_failure(tmp_path,
                                                              capsys):
    root = _project(tmp_path, 'node -e "console.log(\'boom\'); process.exit(1)"')
    assert _green(root) is False
    out = capsys.readouterr().out
    assert "exit 1" in out and "bad option" not in out


@pytest.mark.parametrize("why", ["timeout", "absent"])
def test_a_synthesised_result_is_not_retried(tmp_path, why):
    root = _project(tmp_path, "jest")
    synth = MagicMock(returncode=1,
                      stdout="No tests found, exiting with code 1\n", stderr="")
    calls = []

    def run(cmd, **_):
        calls.append(cmd)
        return synth

    with patch.object(vc, "_run", side_effect=run), \
         patch.object(vc, "_synthesised_reason", return_value=why):
        assert vc._npm_test_for_a_verdict(root, str(root), 5) is synth
    assert len(calls) == 1


@needs_npm
def test_an_indirect_script_declaring_mocha_still_gets_the_retry(tmp_path):
    """The RED leg's tie-break withholds here; on this leg withholding is
    the blocking direction, so a jest workspace with no tests behind an
    indirect script still passes."""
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


# --- each call site, with the runner mocked: no flag on a passing run -----

def _record(rc_bare=0):
    cmds = []

    def run(cmd, **_):
        cmds.append(list(cmd))
        if cmd == ["git", "branch", "--show-current"]:
            return MagicMock(returncode=0, stdout="main\n", stderr="")
        rc = rc_bare if cmd[:2] == ["npm", "test"] and len(cmd) == 2 else 0
        out = "No tests found" if rc else ""
        return MagicMock(returncode=rc, stdout=out, stderr="")
    return cmds, run


@pytest.mark.parametrize("site", ["green", "smoke"])
def test_neither_call_site_sends_the_flag_on_a_passing_run(tmp_path, site):
    root = _project(tmp_path, "jest")
    cmds, run = _record()
    with patch.object(vc, "_run", side_effect=run), \
         patch.object(vc, "_repo_root", return_value=root), \
         patch.object(vc, "_default_branch", return_value="main"), \
         patch.object(vc, "_run_verify_gates", return_value=True):
        if site == "green":
            assert vc._run_js_tests_in_worktree(str(root)) is True
        else:
            assert vc.verify_ship_smoke("ISSUE-001") is True
    npm = [c for c in cmds if c[:2] == ["npm", "test"]]
    assert npm == [["npm", "test"]]


@needs_npm
def test_a_failed_retry_reports_the_bare_run(tmp_path, capsys):
    """PR #212 review: when the retry fails too, the verdict and the output
    are the bare run's, not the flag error's."""
    root = _project(tmp_path, "run-it", {"run-it": (
        'case "$*" in *--passWithNoTests*) echo "bad option"; exit 9;; esac\n'
        'echo "No tests found, exiting with code 1"; exit 1\n')})
    assert _green(root) is False
    out = capsys.readouterr().out
    assert "exit 1" in out and "No tests found" in out and "bad option" not in out


@needs_npm
@pytest.mark.parametrize("printed", [
    "the CLI said: No tests found\n",
    "No tests found, exiting with code 1\nTests:       1 failed, 3 passed\n",
], ids=["text-inside-a-test", "with-a-failure-summary"])
def test_a_real_failure_that_prints_the_words_is_not_retried(tmp_path, printed):
    """PR #212 review round 2: only jest's/vitest's own terminal line, with
    no failure summary, means nothing ran."""
    body = (f"printf '%s' {shlex.quote(printed)}\n"
            'if [ -e "$0.ran" ]; then exit 0; fi; touch "$0.ran"; exit 1\n')
    root = _project(tmp_path, "jest", {"jest": body})
    assert _green(root) is False
    assert _argv(root) == [""]


@needs_npm
def test_vitest_no_test_files_is_retried(tmp_path):
    root = _project(tmp_path, "vitest", {"vitest": (
        'case "$*" in *--passWithNoTests*) exit 0;; esac\n'
        'echo "No test files found, exiting with code 1"; exit 1\n')})
    assert _green(root) is True
