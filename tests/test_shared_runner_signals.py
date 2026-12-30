"""ISSUE-170: the unit gate and the post-merge smoke choose pytest from one
decision, `verify_gates.python_test_signal`; the smoke additionally counts
`setup.py`, as it always has.

Before: `setup.py` + Jest with no Python test made the gate run `npm test`
and pass, while the smoke ran pytest, got exit 5 and printed "Consider
reverting" on a good merge. Now an exit 5 there, when `setup.py` is the
only Python signal and there is no pytest config, is a note; the JS suite
still runs and decides. The gate itself is 0.13.2's rule, unchanged.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_js_tests_dir import JS, _layout, _ran_pytest  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402
import verify_gates as vg  # noqa: E402


def _smoke(root: Path, pytest_rc=0, npm_rc=0):
    cmds = []

    def run(cmd, **_):
        cmds.append(list(cmd))
        if cmd == ["git", "branch", "--show-current"]:
            return MagicMock(returncode=0, stdout="main\n", stderr="")
        rc = pytest_rc if "pytest" in cmd else (
            npm_rc if cmd[:2] == ["npm", "test"] else 0)
        return MagicMock(returncode=rc, stdout="", stderr="")

    with patch.object(vc, "_run", side_effect=run), \
         patch.object(vc, "_repo_root", return_value=root), \
         patch.object(vc, "_default_branch", return_value="main"), \
         patch.object(vc, "_pytest_prefix", return_value=(["python3"], "", "")), \
         patch.object(vc, "_run_verify_gates", return_value=True):
        ok = vc.verify_ship_smoke("ISSUE-001")
    return ok, cmds[1:]


def _ran_npm(cmds):
    return any(c[:2] == ["npm", "test"] for c in cmds)


@pytest.mark.parametrize("npm_rc", [0, 1], ids=["npm-passes", "npm-fails"])
def test_setup_py_beside_Jest_with_no_Python_test_gives_npms_verdict(
        tmp_path, npm_rc, capsys):
    root = _layout(tmp_path, {"setup.py": "", "package.json": JS})
    ok, cmds = _smoke(root, pytest_rc=5, npm_rc=npm_rc)
    out = capsys.readouterr().out
    assert _ran_npm(cmds) and ok is (npm_rc == 0)
    assert "Consider reverting" not in out
    assert "pytest collected no tests" in out


def test_setup_py_alone_with_an_empty_pytest_still_fails(tmp_path, capsys):
    ok, _ = _smoke(_layout(tmp_path, {"setup.py": ""}), pytest_rc=5)
    assert not ok and "Consider reverting" in capsys.readouterr().out


@pytest.mark.parametrize("files", [
    {"pyproject.toml": ""}, {"test_x.py": ""}, {"tests/test_a.py": ""},
    {"pytest.ini": "[pytest]\ntestpaths = tset\n"}, {".pytest.ini": ""},
    {"tox.ini": "[pytest]\ntestpaths = tset\n"}, {"conftest.py": ""},
    {"pytest.toml": ""}, {".pytest.toml": ""},
    {"setup.cfg": "[tool:pytest]\ntestpaths = tset\n"},
], ids=["pyproject", "root-test", "tests/test_a.py", "pytest.ini",
        ".pytest.ini", "tox.ini[pytest]", "conftest.py", "pytest.toml",
        ".pytest.toml", "setup.cfg[tool:pytest]"])
def test_an_empty_pytest_of_a_real_or_configured_suite_still_fails(
        tmp_path, files, capsys):
    """A bad `testpaths` collecting 0 tests is a broken suite, not a
    missing one — even beside Jest."""
    root = _layout(tmp_path, {"setup.py": "", "package.json": JS, **files})
    ok, _ = _smoke(root, pytest_rc=5)
    assert not ok and "Consider reverting" in capsys.readouterr().out


@pytest.mark.parametrize("files", [
    {"setup.cfg": "[metadata]\nname = x\n"},
    {"tox.ini": "[tox]\nenvlist = py311\n[testenv]\ncommands = x\n"},
], ids=["setup.cfg", "tox.ini"])
def test_a_packaging_only_config_is_not_pytest_config(tmp_path, files):
    """Review round 4: pytest reads `tox.ini` / `setup.cfg` only through its
    own section; a tox-only `tox.ini` is packaging."""
    root = _layout(tmp_path, {"setup.py": "", "package.json": JS, **files})
    ok, _ = _smoke(root, pytest_rc=5)
    assert ok


def test_a_real_Python_failure_beside_Jest_still_fails(tmp_path):
    root = _layout(tmp_path, {"setup.py": "", "package.json": JS})
    ok, _ = _smoke(root, pytest_rc=1)
    assert not ok


def test_the_unit_gate_does_not_count_setup_py_as_before(tmp_path):
    """PR #209 review: counting setup.py in the gate regressed layouts
    0.13.2 ran under `npm test`; it stays out of `python_test_signal`."""
    root = _layout(tmp_path, {"setup.py": "", "package.json": JS})
    assert vg.python_test_signal(root) is False


def test_a_root_test_module_beside_Jest_runs_pytest_at_both_sites(tmp_path):
    root = _layout(tmp_path, {"package.json": JS, "test_x.py": ""})
    assert vg.python_test_signal(root) is True
    _, cmds = _smoke(root)
    assert _ran_pytest(cmds)


# ------------------------------------------------ ISSUE-172

@pytest.mark.parametrize("tests", [
    {"tests/integration/x.test.ts": ""}, {"tests": None}],
    ids=["tests/integration/x.test.ts", "empty-tests"])
def test_setup_py_and_Jest_with_a_JS_only_tests_dir(tmp_path, tests, capsys):
    """The gate runs `npm test` alone, and the smoke's empty pytest is a
    note: `setup.py` cannot name test modules, so it no longer makes the
    JS-only `tests/` read as Python."""
    root = _layout(tmp_path, {"setup.py": "", "package.json": JS, **tests})
    assert vg.python_test_signal(root) is False
    ok, cmds = _smoke(root, pytest_rc=5, npm_rc=0)
    out = capsys.readouterr().out
    assert ok and _ran_npm(cmds) and "Consider reverting" not in out
