"""ISSUE-170: the unit gate and the post-merge smoke choose runners from one
decision (`python_test_signal`, `js_test_signal`), and a pytest that
collects nothing beside a declared JS suite is not a failure.

Before: `setup.py` + Jest with no Python test made the gate run `npm test`
and pass, while the smoke ran pytest, got exit 5 and printed "Consider
reverting" on a good merge; a package.json with no test script made the
smoke run `npm test` into "Missing script".
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_js_tests_dir import JS, NO_TEST_SCRIPT, _layout, _ran_pytest  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402
import verify_gates as vg  # noqa: E402


def _rc(pytest_rc: int, npm_rc: int):
    def rc(cmd):
        if "pytest" in cmd:
            return pytest_rc
        if cmd[:2] == ["npm", "test"]:
            return npm_rc
        return 0
    return rc


def _unit(root: Path, pytest_rc=0, npm_rc=0):
    cmds = []
    rc = _rc(pytest_rc, npm_rc)

    def run(cmd, **_):
        cmds.append(list(cmd))
        return MagicMock(returncode=rc(cmd), stdout="", stderr="")

    interp = MagicMock(refusal="", argv=["python3"], provenance="")
    with patch.object(vg, "_run", side_effect=run), \
         patch.object(vg, "resolve_interpreter", return_value=interp):
        res = vg.run_gate_unit(root)
    return res, cmds


def _smoke(root: Path, pytest_rc=0, npm_rc=0):
    cmds = []
    rc = _rc(pytest_rc, npm_rc)

    def run(cmd, **_):
        cmds.append(list(cmd))
        if cmd == ["git", "branch", "--show-current"]:
            return MagicMock(returncode=0, stdout="main\n", stderr="")
        return MagicMock(returncode=rc(cmd), stdout="", stderr="")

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
    res, cmds = _unit(root, pytest_rc=5, npm_rc=npm_rc)
    assert _ran_pytest(cmds) and _ran_npm(cmds)
    assert res.status == ("pass" if npm_rc == 0 else "fail")
    ok, cmds = _smoke(root, pytest_rc=5, npm_rc=npm_rc)
    out = capsys.readouterr().out
    assert ok is (npm_rc == 0)
    assert "Consider reverting" not in out
    assert "pytest collected no tests" in out


def test_no_tests_collected_without_a_JS_suite_still_fails(tmp_path, capsys):
    root = _layout(tmp_path, {"setup.py": ""})
    res, cmds = _unit(root, pytest_rc=5)
    assert res.status == "fail" and not _ran_npm(cmds)
    ok, _ = _smoke(root, pytest_rc=5)
    assert not ok
    assert "Consider reverting" in capsys.readouterr().out


def test_a_real_Python_failure_beside_Jest_is_not_handed_to_npm(tmp_path):
    root = _layout(tmp_path, {"setup.py": "", "package.json": JS,
                              "tests/test_a.py": ""})
    res, cmds = _unit(root, pytest_rc=1)
    assert res.status == "fail" and not _ran_npm(cmds)
    ok, _ = _smoke(root, pytest_rc=1)
    assert not ok


def test_a_package_json_without_a_test_script_is_not_run_by_the_smoke(
        tmp_path):
    root = _layout(tmp_path, {"package.json": NO_TEST_SCRIPT,
                              "tests/test_a.py": ""})
    ok, cmds = _smoke(root, npm_rc=1)
    assert ok and _ran_pytest(cmds) and not _ran_npm(cmds)


def test_a_root_test_module_beside_Jest_runs_pytest_at_both_sites(tmp_path):
    root = _layout(tmp_path, {"package.json": JS, "test_x.py": ""})
    _, unit_cmds = _unit(root)
    _, smoke_cmds = _smoke(root)
    assert _ran_pytest(unit_cmds) and _ran_pytest(smoke_cmds)
