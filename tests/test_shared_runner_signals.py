"""ISSUE-170: the unit gate and the post-merge smoke choose runners from one
decision (`python_test_signal`), and a pytest that collects nothing when
`setup.py` is the only Python signal is "no Python suite", not a failure.

Before: `setup.py` + Jest with no Python test made the gate run `npm test`
and pass, while the smoke ran pytest, got exit 5 and printed "Consider
reverting" on a good merge.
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


def _unit(root: Path, pytest_rc=0, npm_rc=0, refusal="", pytest_err=""):
    cmds = []
    rc = _rc(pytest_rc, npm_rc)

    def run(cmd, **_):
        cmds.append(list(cmd))
        err = pytest_err if "pytest" in cmd else ""
        return MagicMock(returncode=rc(cmd), stdout="", stderr=err)

    interp = MagicMock(refusal=refusal, argv=["python3"], provenance="")
    with patch.object(vg, "_run", side_effect=run), \
         patch.object(vg, "resolve_interpreter", return_value=interp):
        res = vg.run_gate_unit(root)
    return res, cmds


def _smoke(root: Path, pytest_rc=0, npm_rc=0, refusal="", pytest_err=""):
    cmds = []
    rc = _rc(pytest_rc, npm_rc)

    def run(cmd, **_):
        cmds.append(list(cmd))
        if cmd == ["git", "branch", "--show-current"]:
            return MagicMock(returncode=0, stdout="main\n", stderr="")
        err = pytest_err if "pytest" in cmd else ""
        return MagicMock(returncode=rc(cmd), stdout="", stderr=err)

    with patch.object(vc, "_run", side_effect=run), \
         patch.object(vc, "_repo_root", return_value=root), \
         patch.object(vc, "_default_branch", return_value="main"), \
         patch.object(vc, "_pytest_prefix",
                      return_value=(["python3"], "", refusal)), \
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
    assert "pytest gave no verdict" in out


def test_setup_py_and_a_scriptless_package_json_hand_off_to_npm(tmp_path):
    """What 0.13.2's gate ran there (`npm test` for any package.json)."""
    root = _layout(tmp_path, {"setup.py": "", "package.json": NO_TEST_SCRIPT})
    res, cmds = _unit(root, pytest_rc=5, npm_rc=1)
    assert _ran_npm(cmds) and res.status == "fail"
    ok, cmds = _smoke(root, pytest_rc=5, npm_rc=1)
    assert not ok and ["npm", "test"] in cmds


def test_setup_py_alone_with_no_tests_skips_the_gate_as_before(tmp_path):
    """Review round 1: 0.13.2's gate skipped a `setup.py`-only project (it
    did not count setup.py); counting it must not turn that into a fail."""
    root = _layout(tmp_path, {"setup.py": ""})
    res, cmds = _unit(root, pytest_rc=5)
    assert res.status == "skip" and not _ran_npm(cmds)


def test_the_smoke_still_fails_an_empty_pytest_without_a_JS_suite(
        tmp_path, capsys):
    """0.13.2's smoke counted setup.py and failed on exit 5; unchanged."""
    ok, _ = _smoke(_layout(tmp_path, {"setup.py": ""}), pytest_rc=5)
    assert not ok
    assert "Consider reverting" in capsys.readouterr().out


@pytest.mark.parametrize("files", [
    {"pyproject.toml": "", "package.json": JS},
    {"pyproject.toml": "", "setup.py": "", "package.json": JS},
    {"setup.py": "", "package.json": JS, "tests/test_api.py": ""},
    {"setup.py": "", "package.json": JS, "test_x.py": ""},
], ids=["pyproject", "pyproject+setup.py", "setup.py+tests/test_api.py",
        "setup.py+root-test"])
def test_an_empty_pytest_of_a_real_Python_suite_is_not_handed_to_npm(
        tmp_path, files, capsys):
    """Review round 1: a bad `testpaths` that collects 0 tests must fail
    loudly, not pass on the JS suite."""
    root = _layout(tmp_path, files)
    res, cmds = _unit(root, pytest_rc=5)
    assert res.status == "fail" and not _ran_npm(cmds)
    ok, _ = _smoke(root, pytest_rc=5)
    assert not ok
    assert "Consider reverting" in capsys.readouterr().out


def test_the_handoff_is_visible_and_runs_npm_without_passWithNoTests(
        tmp_path):
    root = _layout(tmp_path, {"setup.py": "", "package.json": JS})
    res, _ = _unit(root, pytest_rc=5)
    assert res.output.startswith("pytest gave no verdict")
    _, cmds = _smoke(root, pytest_rc=5)
    assert ["npm", "test"] in cmds
    assert not any("--passWithNoTests" in c for c in cmds)


def test_a_real_Python_failure_beside_Jest_is_not_handed_to_npm(tmp_path):
    root = _layout(tmp_path, {"setup.py": "", "package.json": JS,
                              "tests/test_a.py": ""})
    res, cmds = _unit(root, pytest_rc=1)
    assert res.status == "fail" and not _ran_npm(cmds)
    ok, _ = _smoke(root, pytest_rc=1)
    assert not ok


def test_the_smoke_runs_npm_for_any_package_json_as_the_gate_does(tmp_path):
    """Review round 1: the two sites run `npm test` on the same rule."""
    root = _layout(tmp_path, {"package.json": NO_TEST_SCRIPT})
    _, unit_cmds = _unit(root)
    _, smoke_cmds = _smoke(root)
    assert _ran_npm(unit_cmds) and _ran_npm(smoke_cmds)


def test_a_root_test_module_beside_Jest_runs_pytest_at_both_sites(tmp_path):
    root = _layout(tmp_path, {"package.json": JS, "test_x.py": ""})
    _, unit_cmds = _unit(root)
    _, smoke_cmds = _smoke(root)
    assert _ran_pytest(unit_cmds) and _ran_pytest(smoke_cmds)


# ------------------------------------------------ review round 2

@pytest.mark.parametrize("how", ["refusal", "no-pytest-module", "rc127"])
def test_setup_py_beside_Jest_when_pytest_cannot_run_gives_npms_verdict(
        tmp_path, how, capsys):
    """0.13.2's gate never ran pytest for `setup.py` + package.json; an
    environment without pytest must not now fail a passing Jest suite."""
    root = _layout(tmp_path, {"setup.py": "", "package.json": JS})
    kw = {"refusal": "REFUSED: no interpreter"} if how == "refusal" else \
        {"pytest_rc": 1, "pytest_err": "No module named pytest"} \
        if how == "no-pytest-module" else {"pytest_rc": 127}
    res, cmds = _unit(root, **kw)
    assert res.status == "pass" and _ran_npm(cmds), res.output
    if how == "refusal":
        ok, cmds = _smoke(root, refusal="REFUSED: no interpreter")
    else:
        ok, cmds = _smoke(root, pytest_rc=kw["pytest_rc"],
                          pytest_err=kw.get("pytest_err", ""))
    out = capsys.readouterr().out
    assert ok and ["npm", "test"] in cmds, out
    assert "Consider reverting" not in out


@pytest.mark.parametrize("how", ["refusal", "rc127"])
def test_setup_py_alone_when_pytest_cannot_run_skips_the_gate(tmp_path, how):
    root = _layout(tmp_path, {"setup.py": ""})
    kw = {"refusal": "REFUSED"} if how == "refusal" else {"pytest_rc": 127}
    res, _ = _unit(root, **kw)
    assert res.status == "skip"


@pytest.mark.parametrize("files", [
    {"pytest.ini": "[pytest]\ntestpaths = tset\n"},
    {".pytest.ini": ""}, {"tox.ini": ""}, {"conftest.py": ""},
    {"setup.cfg": "[tool:pytest]\ntestpaths = tset\n"},
], ids=["pytest.ini", ".pytest.ini", "tox.ini", "conftest.py",
        "setup.cfg[tool:pytest]"])
def test_a_pytest_config_makes_an_empty_pytest_a_failure(tmp_path, files,
                                                          capsys):
    """Review round 2: a typo'd `testpaths` collects 0 tests — that is a
    broken Python suite, not a missing one."""
    root = _layout(tmp_path, {"setup.py": "", "package.json": JS, **files})
    res, cmds = _unit(root, pytest_rc=5)
    assert res.status == "fail" and not _ran_npm(cmds)
    ok, _ = _smoke(root, pytest_rc=5)
    assert not ok and "Consider reverting" in capsys.readouterr().out


def test_a_plain_setup_cfg_is_packaging_not_pytest_config(tmp_path):
    root = _layout(tmp_path, {"setup.py": "", "package.json": JS,
                              "setup.cfg": "[metadata]\nname = x\n"})
    res, cmds = _unit(root, pytest_rc=5)
    assert res.status == "pass" and _ran_npm(cmds)


def test_a_root_test_module_beside_Jest_fails_both_sites_alike(tmp_path,
                                                                capsys):
    """Review round 2: the smoke now runs pytest here. 0.13.2's smoke
    already ran the blocking unit gate, which ran pytest on this tree, so
    the smoke's verdict is unchanged; both sites now say so directly."""
    root = _layout(tmp_path, {"package.json": JS, "test_x.py": ""})
    res, _ = _unit(root, pytest_rc=5)
    ok, _ = _smoke(root, pytest_rc=5)
    assert res.status == "fail" and not ok
