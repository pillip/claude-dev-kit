"""ISSUE-169: a `tests/` directory in a project with a declared JS test
runner is not a Python signal unless it holds Python.

`run_gate_unit` and `verify_ship_smoke` used to read any `tests/` as Python,
so a JS-only project that followed tests-written's own advice
(`tests/integration/`) had pytest collect nothing and fail a passing Jest
suite — and the smoke then recommended reverting a good merge. Every other
layout runs what 0.13.1 ran; the table below pins both directions.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402
import verify_gates as vg  # noqa: E402

JS = {"scripts": {"test": "jest --ci"}}
NO_TEST_SCRIPT = {"scripts": {"start": "expo start"}}


def _layout(root: Path, files: dict[str, str | dict | None]) -> Path:
    for rel, body in files.items():
        p = root / rel
        if body is None:  # a directory
            p.mkdir(parents=True, exist_ok=True)
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(body) if isinstance(body, dict) else body)
    return root


# (id, files, unit gate runs pytest?, smoke runs pytest?)
LAYOUTS = [
    ("js+empty-tests", {"package.json": JS, "tests": None}, False, False),
    ("js+tests/integration/x.test.ts",
     {"package.json": JS, "tests/integration/x.test.ts": "test()"}, False, False),
    ("js+tests/test_a.py",
     {"package.json": JS, "tests/test_a.py": ""}, True, True),
    ("js+tests/sub/conftest.py",
     {"package.json": JS, "tests/sub/conftest.py": ""}, False, False),
    ("js+tests/fixtures/gen_data.py",
     {"package.json": JS, "tests/fixtures/gen_data.py": ""}, False, False),
    ("js+tests/node_modules/pkg/test_x.py",
     {"package.json": JS, "tests/node_modules/pkg/test_x.py": ""}, False, False),
    ("js+tests/py/api_test.py",
     {"package.json": JS, "tests/py/api_test.py": ""}, True, True),
    ("js+tests/env/test_config.py (a test package, not a venv)",
     {"package.json": JS, "tests/env/test_config.py": ""}, True, True),
    ("js+tests/.venv-with-pyvenv.cfg",
     {"package.json": JS, "tests/v/pyvenv.cfg": "",
      "tests/v/lib/test_x.py": ""}, False, False),
    ("js+tests/conda-env",
     {"package.json": JS, "tests/env/conda-meta/history": "",
      "tests/env/lib/python3.11/test/test_os.py": ""}, False, False),
    ("js+tests/e2e/node_modules/pkg/test_x.py",
     {"package.json": JS, "tests/e2e/node_modules/pkg/test_x.py": ""},
     False, False),
    ("setup.cfg+js+tests/check_api.py",
     {"setup.cfg": "[tool:pytest]\npython_files = check_*.py\n",
      "package.json": JS, "tests/check_api.py": ""}, True, True),
    (".pytest.ini+js+tests/check_api.py",
     {".pytest.ini": "", "package.json": JS, "tests/check_api.py": ""},
     True, True),
    ("conftest.py+js+empty-tests",
     {"conftest.py": "", "package.json": JS, "tests": None}, True, True),
    ("requirements/+js+empty-tests",
     {"requirements/base.txt": "", "package.json": JS, "tests": None},
     True, True),
    ("npm-init-placeholder+empty-tests",
     {"package.json": {"scripts": {"test":
      'echo "Error: no test specified" && exit 1'}}, "tests": None},
     True, True),
    ("npm-init-placeholder+tests/test_a.py",
     {"package.json": {"scripts": {"test":
      'echo "Error: no test specified" && exit 1'}}, "tests/test_a.py": ""},
     True, True),
    ("empty-test-script+empty-tests",
     {"package.json": {"scripts": {"test": " "}}, "tests": None}, True, True),
    ("js+tests/.cache/test_x.py",
     {"package.json": JS, "tests/.cache/test_x.py": ""}, False, False),
    ("pytest.ini+js+empty-tests",
     {"pytest.ini": "", "package.json": JS, "tests": None}, True, True),
    ("requirements.txt+js+empty-tests",
     {"requirements.txt": "", "package.json": JS, "tests": None}, True, True),
    ("js+root-test_x.py", {"package.json": JS, "test_x.py": ""}, True, True),
    ("pyproject+js+empty-tests",
     {"pyproject.toml": "", "package.json": JS, "tests": None}, True, True),
    ("setup.py+js", {"setup.py": "", "package.json": JS}, False, True),
    # ISSUE-172: setup.py cannot name test modules, so it does not make a
    # JS-only `tests/` Python beside a JS runner; the smoke still counts it.
    ("setup.py+js+tests/integration/x.test.ts",
     {"setup.py": "", "package.json": JS,
      "tests/integration/x.test.ts": ""}, False, True),
    ("setup.py+js+empty-tests",
     {"setup.py": "", "package.json": JS, "tests": None}, False, True),
    ("setup.py+setup.cfg[tool:pytest]+js+tests/check_api.py",
     {"setup.py": "", "setup.cfg": "[tool:pytest]\npython_files = check_*.py\n",
      "package.json": JS, "tests/check_api.py": ""}, True, True),
    ("pytest.toml+js+tests/check_api.py",
     {"pytest.toml": "[pytest]\npython_files = [\"check_*.py\"]\n",
      "package.json": JS, "tests/check_api.py": ""}, True, True),
    (".pytest.toml+js+tests/check_api.py",
     {".pytest.toml": "", "package.json": JS, "tests/check_api.py": ""},
     True, True),
    ("setup.py+js+tests/test_a.py",
     {"setup.py": "", "package.json": JS, "tests/test_a.py": ""}, True, True),
    ("package.json-without-test-script+empty-tests",
     {"package.json": NO_TEST_SCRIPT, "tests": None}, True, True),
    ("no-package.json+tests/test_a.py", {"tests/test_a.py": ""}, True, True),
    ("no-package.json+empty-tests", {"tests": None}, True, True),
    ("no-package.json+requirements.txt+empty-tests",
     {"requirements.txt": "", "tests": None}, True, True),
    ("js-only", {"package.json": JS}, False, False),
]
IDS = [x[0] for x in LAYOUTS]


def _unit_cmds(root: Path) -> list[list[str]]:
    cmds: list[list[str]] = []

    def run(cmd, **_):
        cmds.append(list(cmd))
        return MagicMock(returncode=0, stdout="ok\n", stderr="")

    interp = MagicMock(refusal="", argv=["python3"], provenance="")
    with patch.object(vg, "_run", side_effect=run), \
         patch.object(vg, "resolve_interpreter", return_value=interp):
        vg.run_gate_unit(root)
    return cmds


def _smoke(root: Path, *, npm_rc: int = 0) -> tuple[bool, list[list[str]]]:
    cmds: list[list[str]] = []

    def run(cmd, **_):
        cmds.append(list(cmd))
        if cmd == ["git", "branch", "--show-current"]:
            return MagicMock(returncode=0, stdout="main\n", stderr="")
        rc = npm_rc if cmd[:2] == ["npm", "test"] else 0
        return MagicMock(returncode=rc, stdout="", stderr="")

    with patch.object(vc, "_run", side_effect=run), \
         patch.object(vc, "_repo_root", return_value=root), \
         patch.object(vc, "_default_branch", return_value="main"), \
         patch.object(vc, "_pytest_prefix", return_value=(["python3"], "", "")), \
         patch.object(vc, "_run_verify_gates", return_value=True):
        ok = vc.verify_ship_smoke("ISSUE-001")
    return ok, cmds[1:]


def _ran_pytest(cmds) -> bool:
    return any("pytest" in c for c in cmds)


@pytest.mark.parametrize("_id,files,unit_py,_smoke_py", LAYOUTS, ids=IDS)
def test_the_unit_gate_chooses_its_runner(tmp_path, _id, files, unit_py,
                                          _smoke_py):
    cmds = _unit_cmds(_layout(tmp_path, files))
    assert _ran_pytest(cmds) is unit_py, cmds
    if not unit_py:
        assert cmds == ([["npm", "test"]] if "package.json" in files else [])


@pytest.mark.parametrize("_id,files,_unit_py,smoke_py", LAYOUTS, ids=IDS)
def test_the_ship_smoke_chooses_its_runners(tmp_path, _id, files, _unit_py,
                                            smoke_py, capsys):
    ok, cmds = _smoke(_layout(tmp_path, files))
    assert _ran_pytest(cmds) is smoke_py, cmds
    assert ok
    assert "Consider reverting" not in capsys.readouterr().out


def test_a_JS_only_smoke_reports_npms_verdict_not_a_revert(tmp_path, capsys):
    root = _layout(tmp_path, {"package.json": JS,
                              "tests/integration/x.test.ts": "test()"})
    ok, cmds = _smoke(root, npm_rc=1)
    out = capsys.readouterr().out
    assert not ok and not _ran_pytest(cmds)
    assert "FAIL: npm test failed on main" in out
    assert "Consider reverting" not in out


@pytest.mark.parametrize("pkg", ['[]', '"x"', '{"scripts": "test"}',
                                 '{"scripts": ["test"]}', 'not json'],
                         ids=["list", "string", "scripts-string",
                              "scripts-list", "invalid"])
def test_a_malformed_package_json_does_not_crash_and_both_sites_agree(
        tmp_path, pkg, capsys):
    """PR #208 review: the smoke used `_detect_test_runners`, which crashed
    on a non-dict package.json and read `"scripts": "test"` as JS while the
    gate did not. One helper now decides for both."""
    root = _layout(tmp_path, {"tests/test_a.py": ""})
    (root / "package.json").write_text(pkg)
    ok, cmds = _smoke(root)
    assert _ran_pytest(cmds) is True
    assert _ran_pytest(_unit_cmds(root)) is True


def test_a_non_UTF8_package_json_does_not_crash_the_smoke(tmp_path):
    root = _layout(tmp_path, {"tests/test_a.py": ""})
    (root / "package.json").write_bytes(b"\xff\xfe{")
    ok, cmds = _smoke(root)
    assert _ran_pytest(cmds) is True
    assert _ran_pytest(_unit_cmds(root)) is True


def test_the_two_sites_decide_from_one_signal(tmp_path):
    """ISSUE-170: the gate runs pytest exactly on `python_test_signal`; the
    smoke on that signal or a `setup.py` (which it has always counted)."""
    for i, (_id, files, unit_py, smoke_py) in enumerate(LAYOUTS):
        root = _layout(tmp_path / str(i), files)
        assert vg.python_test_signal(root) is unit_py, _id
        assert smoke_py is (unit_py or "setup.py" in files), _id


def test_the_unit_gate_end_to_end_runs_npm_on_a_JS_only_tests_dir(tmp_path):
    """The real CLI and real subprocesses: `npm` is a stub on PATH that
    records it ran; pytest must never be reached."""
    root = _layout(tmp_path / "p", {"package.json": JS,
                                    "tests/integration/x.test.ts": "test()"})
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "npm.log"
    npm = bin_dir / "npm"
    npm.write_text(f"#!/bin/sh\necho \"$@\" >> {log}\necho 'Tests: 1 passed'\n")
    npm.chmod(0o755)
    import os
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    r = subprocess.run(
        [sys.executable, str(Path(vg.__file__)), "--project", str(root),
         "--gates", "unit"],
        capture_output=True, text=True, env=env, timeout=120)
    assert log.read_text().split() == ["test"], r.stdout + r.stderr
    assert "no tests ran" not in r.stdout + r.stderr
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_pruned_folder_is_never_descended(tmp_path, monkeypatch):
    """Review round 3: `node_modules` and environments are pruned before the
    walk enters them, not filtered file by file afterwards."""
    import os
    root = _layout(tmp_path, {"package.json": JS,
                              "tests/e2e/node_modules/a/b.js": "",
                              "tests/v/pyvenv.cfg": "",
                              "tests/v/lib/x.py": "",
                              "tests/integration/x.test.ts": ""})
    seen = []
    real = os.walk

    def walk(top, *a, **k):
        for dirpath, dirnames, filenames in real(top, *a, **k):
            seen.append(Path(dirpath).relative_to(root).as_posix())
            yield dirpath, dirnames, filenames

    monkeypatch.setattr(vg.os, "walk", walk)
    assert vg.tests_dir_signals_python(root) is False
    assert not any("node_modules" in s or s.startswith("tests/v") for s in seen), seen


def test_the_smoke_falls_back_when_verify_gates_cannot_be_imported(
        tmp_path, monkeypatch, capsys):
    """PR #208 review round 5: no traceback — 0.13.1's rule, with a WARN."""
    root = _layout(tmp_path, {"package.json": JS, "tests": None})
    monkeypatch.setitem(sys.modules, "verify_gates", None)  # import -> ImportError
    ok, cmds = _smoke(root)
    assert ok and _ran_pytest(cmds)
    assert "verify_gates.py not importable" in capsys.readouterr().out


# ------------------------------------------------ ISSUE-171: implement/test

@pytest.mark.parametrize("_id,files,_unit_py,smoke_py", LAYOUTS, ids=IDS)
def test_implement_test_runs_pytest_where_the_smoke_does(tmp_path, _id, files,
                                                         _unit_py, smoke_py):
    """`_detect_test_runners` is the smoke's decision (the gate's plus
    `setup.py`), with its last resort — any root `*.py` — only when no
    runner is found at all."""
    root = _layout(tmp_path, files)
    has_python, has_js = vc._detect_test_runners(root)
    last_resort = not smoke_py and not has_js and any(root.glob("*.py"))
    assert has_python is (smoke_py or last_resort), _id
    assert has_js is vc._declares_any_test_script(root), _id


@pytest.mark.parametrize("script", [
    'echo "Error: no test specified" && exit 1', "", "  "])
def test_implement_test_still_runs_a_placeholder_test_script(tmp_path,
                                                             script):
    """PR #210 review round 3: GREEN ignoring the placeholder let RED and
    GREEN both pass a `.ts` delta that never ran. 0.13.2's rule stands."""
    root = _layout(tmp_path, {"package.json": {"scripts": {"test": script}}})
    assert vc._detect_test_runners(root)[1] is True


def test_implement_test_reads_a_JS_projects_python_tests(tmp_path):
    """Before ISSUE-171 a `tests/test_a.py` beside Jest was ignored here
    while the unit gate and the smoke ran it."""
    root = _layout(tmp_path, {"package.json": JS, "tests/test_a.py": ""})
    assert vc._detect_test_runners(root) == (True, True)


def test_implement_test_falls_back_when_verify_gates_cannot_be_imported(
        tmp_path, monkeypatch):
    root = _layout(tmp_path, {"package.json": JS, "setup.py": ""})
    monkeypatch.setitem(sys.modules, "verify_gates", None)
    assert vc._detect_test_runners(root) == (True, True)


# ------------------------------------------------ PR #210 review

@pytest.mark.parametrize("files,coverage", [
    ({"pyproject.toml": "", "tests/test_a.py": ""}, True),
    ({"setup.py": "", "package.json": JS}, True),
    ({"script.py": ""}, True),  # the root-*.py last resort, as before
    ({"app.py": "", "tests/test_app.py": ""}, True),
    ({"app.py": "", "test_app.py": ""}, True),
    ({"package.json": JS, "tests/test_tooling.py": ""}, False),
    ({"tests/test_a.py": ""}, False),
    ({"package.json": JS, "test_x.py": ""}, False),
], ids=["pyproject", "setup.py", "last-resort", "script+tests/",
        "script+root-test", "js+tests/test_tooling.py", "tests-only",
        "js+root-test"])
def test_the_coverage_floor_applies_only_where_it_did(tmp_path, files,
                                                      coverage):
    """PR #210 review: a tree whose only Python signal is test files ran
    plain pytest (or none) before ISSUE-171; `--cov=.` there would add a
    failure."""
    root = _layout(tmp_path, files)
    assert vc._python_coverage_applies(
        root, vc._detect_test_runners(root)[1]) is coverage


def _implement(root, pytest_rc=0):
    cmds = []

    def run(cmd, **_):
        cmds.append(list(cmd))
        return MagicMock(returncode=pytest_rc if "pytest" in cmd else 0,
                         stdout="", stderr="")

    with patch.object(vc, "_find_worktree_path", return_value=str(root)), \
         patch.object(vc, "_install_failures", return_value=set()), \
         patch.object(vc, "_report_parent_node_modules_escapes"), \
         patch.object(vc, "_pytest_prefix", return_value=(["python3"], "", "")), \
         patch.object(vc, "_run", side_effect=run), \
         patch.object(vc, "_run_js_tests_in_worktree", return_value=True), \
         patch.object(vc, "_plan_risk_decision", return_value=(False, [], [])), \
         patch.object(vc, "_run_verify_gates", return_value=True):
        return vc.verify_implement_test("ISSUE-001"), cmds


def test_implement_test_runs_plain_pytest_without_the_floor(tmp_path):
    root = _layout(tmp_path, {"package.json": JS, "tests/test_tooling.py": ""})
    ok, cmds = _implement(root)
    pytest_runs = [c for c in cmds if "pytest" in c]
    assert ok and pytest_runs and not any("--cov=." in c for c in pytest_runs)


def test_a_script_project_with_tests_keeps_the_floor(tmp_path):
    root = _layout(tmp_path, {"app.py": "", "tests/test_app.py": ""})
    ok, cmds = _implement(root)
    assert any("--cov=." in c for c in cmds if "pytest" in c)


def test_an_added_empty_pytest_beside_JS_is_a_note(tmp_path, capsys):
    """PR #210 review round 2: Jest + `requirements.txt` + a JS-only
    `tests/` ran `npm test` alone before ISSUE-171."""
    root = _layout(tmp_path, {"package.json": JS, "requirements.txt": "",
                              "tests/integration/x.test.ts": ""})
    ok, _ = _implement(root, pytest_rc=5)
    assert ok is True
    assert "collected no tests" in capsys.readouterr().out


def test_an_empty_pytest_without_JS_still_fails(tmp_path):
    root = _layout(tmp_path, {"requirements.txt": "", "tests": None})
    ok, _ = _implement(root, pytest_rc=5)
    assert ok is False


def test_a_real_python_failure_beside_JS_still_fails(tmp_path):
    root = _layout(tmp_path, {"package.json": JS, "tests/test_a.py": ""})
    ok, _ = _implement(root, pytest_rc=1)
    assert ok is False


@pytest.mark.parametrize("cfg", [
    {"pytest.ini": "[pytest]\ntestpaths = tset\n"},
    {"tox.ini": "[pytest]\n"}, {"conftest.py": ""}, {"pytest.toml": ""},
    {"setup.cfg": "[tool:pytest]\n"}])
def test_an_empty_pytest_beside_JS_with_pytest_config_still_fails(tmp_path,
                                                                  cfg):
    """PR #210 review round 3: as in the smoke, a pytest config makes an
    empty collection a possibly broken suite."""
    root = _layout(tmp_path, {"package.json": JS, "tests/test_a.py": "", **cfg})
    ok, _ = _implement(root, pytest_rc=5)
    assert ok is False


def test_a_pytest_that_cannot_start_shows_its_stderr(tmp_path, capsys):
    root = _layout(tmp_path, {"package.json": JS, "tests/test_a.py": ""})
    with patch.object(vc, "_run", return_value=MagicMock(
            returncode=1, stdout="", stderr="No module named pytest")), \
         patch.object(vc, "_find_worktree_path", return_value=str(root)), \
         patch.object(vc, "_install_failures", return_value=set()), \
         patch.object(vc, "_report_parent_node_modules_escapes"), \
         patch.object(vc, "_pytest_prefix", return_value=(["python3"], "", "")):
        assert vc.verify_implement_test("ISSUE-001") is False
    assert "No module named pytest" in capsys.readouterr().out
