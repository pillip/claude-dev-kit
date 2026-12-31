"""ISSUE-150 / SPEC-150: what the api gate reports when it cannot establish
whether api tests exist, and that it installs nothing.

Every row runs REAL pytest. Both ISSUE-147 attempts supplied their own
collector output and were hollow against the oracle, so no collector output
below is a literal: the fixtures are projects, and the interpreter is this
test run's own (or the same one with `-S`, which cannot import pytest).
"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_gates as vg  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]

API_OK = "import pytest\n@pytest.mark.api\ndef test_a():\n    assert True\n"
API_FAIL = "import pytest\n@pytest.mark.api\ndef test_a():\n    assert False\n"
PLAIN = "def test_p():\n    assert True\n"
INI = "[pytest]\nmarkers =\n    api: api tests\n"

#: name -> (files, collect exit code measured with pytest 9.0.3)
ORACLE = {
    "no api tests": ({"pytest.ini": INI, "tests/test_p.py": PLAIN}, 5),
    "api tests present": ({"pytest.ini": INI, "tests/test_api.py": API_OK}, 0),
    "api tests failing": ({"pytest.ini": INI, "tests/test_api.py": API_FAIL}, 0),
    "api module import error": (
        {"pytest.ini": INI, "tests/test_api.py": "import nope_x\n" + API_OK}, 2),
    "api module syntax error": (
        {"pytest.ini": INI, "tests/test_api.py": "def (:\n"}, 2),
    "unregistered marker, strict": (
        {"pytest.ini": "[pytest]\naddopts = --strict-markers\n",
         "tests/test_api.py": API_OK}, 0),
    "unrelated import error": (
        {"pytest.ini": INI, "tests/test_api.py": API_OK,
         "tests/test_other.py": "import nope_x\n"}, 2),
    "conftest error": (
        {"pytest.ini": INI, "tests/conftest.py": "import nope_x\n",
         "tests/test_api.py": API_OK}, 4),
    "broken ini": ({"pytest.ini": "[pytest\nx", "tests/test_api.py": API_OK}, 4),
    "no tests at all": ({"pytest.ini": INI}, 5),
    "continue-on-collection-errors": (
        {"pytest.ini": INI + "addopts = --continue-on-collection-errors\n",
         "tests/test_api.py": "import nope_x\n" + API_OK}, 1),
    "continue-on-collection-errors, quiet": (
        {"pytest.ini": INI + "addopts = -q --continue-on-collection-errors\n",
         "tests/test_api.py": "import nope_x\n" + API_OK}, 1),
    "exit forced to 0, import error": (
        {"pytest.ini": INI, "tests/test_api.py": "import nope_x\n" + API_OK,
         "conftest.py": "def pytest_sessionfinish(session, exitstatus):\n"
                        "    session.exitstatus = 0\n"}, 0),
    "a node id reading like a summary": (
        {"pytest.ini": INI, "tests/test_api.py":
         "import pytest\n@pytest.mark.api\n"
         "@pytest.mark.parametrize('case', ['returns 2 errors', 'ok'])\n"
         "def test_a(case):\n    assert True\n"}, 0),
    "a node id reading like no tests": (
        {"pytest.ini": INI, "tests/test_api.py":
         "import pytest\n@pytest.mark.api\n"
         "@pytest.mark.parametrize('m', ['no tests collected'])\n"
         "def test_a(m):\n    assert True\n"}, 0),
    "a test printing ERROR under -s": (
        {"pytest.ini": INI + "addopts = -s\n",
         "tests/test_api.py": "print('ERROR connecting to cache')\n" + API_OK}, 0),
    "exit 5 mapped to 0": (
        {"pytest.ini": INI, "tests/test_p.py": PLAIN,
         "conftest.py": "def pytest_sessionfinish(session, exitstatus):\n"
                        "    if exitstatus == 5:\n        session.exitstatus = 0\n"}, 0),
    # ISSUE-175: `-q` in addopts dropped the summary at the old collect
    # verbosity, so these exit-0 rows read `present` and the forced-0 api run
    # passed. The gate's `--verbosity=-1` overrides addopts.
    "exit forced to 0, import error, quiet": (
        {"pytest.ini": INI + "addopts = -q\n",
         "tests/test_api.py": "import nope_x\n" + API_OK, "conftest.py": "def pytest_sessionfinish(session, exitstatus):\n"
                        "    session.exitstatus = 0\n"}, 0),
    "exit 5 mapped to 0, quiet": (
        {"pytest.ini": INI + "addopts = -q\n", "tests/test_p.py": PLAIN,
         "conftest.py": "def pytest_sessionfinish(session, exitstatus):\n"
                        "    session.exitstatus = 0\n"}, 0),
    "exit forced to 0, healthy, quieter": (
        {"pytest.ini": INI + "addopts = -qq\n", "tests/test_api.py": API_OK,
         "conftest.py": "def pytest_sessionfinish(session, exitstatus):\n"
                        "    session.exitstatus = 0\n"}, 0),
    "a KeyboardInterrupt while collecting": (
        {"pytest.ini": INI, "tests/test_api.py": "raise KeyboardInterrupt\n" + API_OK}, 2),
    "pytest.exit() at session start": (
        {"pytest.ini": INI, "tests/test_api.py": API_OK,
         "conftest.py": "import pytest\ndef pytest_sessionstart(session):\n"
                        "    pytest.exit('no db')\n"}, 2),
    "colour forced by addopts, exit forced to 0, import error": (
        {"pytest.ini": INI + "addopts = --color=yes\n",
         "tests/test_api.py": "import nope_x\n" + API_OK,
         "conftest.py": "def pytest_sessionfinish(session, exitstatus):\n"
                        "    session.exitstatus = 0\n"}, 0),
    "a plugin printing after the summary": (
        {"pytest.ini": INI, "tests/test_api.py": API_OK,
         "conftest.py": "def pytest_unconfigure(config):\n    print('TOTAL 100%')\n"}, 0),
}


def _project(tmp_path: Path, files: dict[str, str], spec: bool) -> Path:
    pp = tmp_path / "proj"
    pp.mkdir()
    for rel, body in files.items():
        f = pp / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(body)
    if spec:
        (pp / "openapi.yaml").write_text("openapi: 3.0.0\n")
    return pp


def _env(argv=None, schemathesis=None):
    interp = vg.Interpreter(list(argv or [sys.executable]), "test interpreter")
    which = (lambda name: schemathesis if name == "schemathesis" else None)
    return (patch.object(vg, "resolve_interpreter", return_value=interp),
            patch.object(vg.shutil, "which", side_effect=which),
            patch.object(vg, "_ensure_tool",
                         side_effect=AssertionError("the api gate installed")))


def _gate(pp: Path, argv=None, schemathesis=None) -> vg.GateResult:
    a, b, c = _env(argv, schemathesis)
    with a, b, c:
        return vg.run_gate_api(pp)


def _main_exit(pp: Path, argv=None) -> int:
    a, b, c = _env(argv)
    with a, b, c:
        return vg.main(["--project-path", str(pp), "--gates", "api"])


@pytest.mark.parametrize("name", list(ORACLE))
def test_the_collect_oracle(tmp_path, name):
    """The table SPEC-150 decides over, measured, not assumed."""
    files, rc = ORACLE[name]
    pp = _project(tmp_path, files, spec=False)
    r = subprocess.run(
        [sys.executable, "-m", "pytest", *vg.API_COLLECT_ARGS],
        cwd=pp, capture_output=True, text=True)
    assert r.returncode == rc, (r.returncode, r.stdout, r.stderr)
    # At the pinned verbosity every row that reaches collection, quiet
    # addopts included, prints pytest's summary line (ISSUE-175); exit 4 (a
    # broken conftest or ini) stops before it.
    # `pytest.exit()` before collection prints its Exit banner instead.
    assert vg._pytest_spoke(r.stdout) is (rc != 4), r.stdout


def test_an_interpreter_without_pytest_exits_1_naming_the_module(tmp_path):
    pp = _project(tmp_path, {}, spec=False)
    r = subprocess.run([sys.executable, "-S", "-m", "pytest", "--collect-only"],
                       cwd=pp, capture_output=True, text=True)
    assert r.returncode == 1 and "No module named pytest" in r.stderr


#: name -> (status with a spec and no schemathesis, status with no spec)
VERDICTS = {
    "no api tests": ("warn", "skip"),
    "api tests present": ("warn", "pass"),
    "api tests failing": ("fail", "fail"),
    "api module import error": ("fail", "fail"),
    "api module syntax error": ("fail", "fail"),
    "unregistered marker, strict": ("warn", "pass"),
    "unrelated import error": ("fail", "fail"),
    "conftest error": ("fail", "fail"),
    "broken ini": ("fail", "fail"),
    "no tests at all": ("warn", "skip"),
    "continue-on-collection-errors": ("fail", "fail"),
    "continue-on-collection-errors, quiet": ("fail", "fail"),
    "exit forced to 0, import error": ("fail", "fail"),
    "a node id reading like a summary": ("warn", "pass"),
    "a node id reading like no tests": ("warn", "pass"),
    "a test printing ERROR under -s": ("warn", "pass"),
    "exit 5 mapped to 0": ("warn", "skip"),
    "exit forced to 0, import error, quiet": ("fail", "fail"),
    "exit 5 mapped to 0, quiet": ("warn", "skip"),
    "exit forced to 0, healthy, quieter": ("warn", "pass"),
    "a KeyboardInterrupt while collecting": ("fail", "fail"),
    "a plugin printing after the summary": ("warn", "pass"),
    "colour forced by addopts, exit forced to 0, import error": ("fail", "fail"),
    "pytest.exit() at session start": ("fail", "fail"),
}


@pytest.mark.parametrize("spec", [True, False], ids=["spec", "no-spec"])
@pytest.mark.parametrize("name", list(VERDICTS))
def test_every_oracle_row_has_its_decided_verdict(tmp_path, name, spec):
    """AC 2 and AC 4. A failing or uncollectable suite is a blocking FAIL with
    or without a spec, and `main()` exits 1 on it."""
    pp = _project(tmp_path, ORACLE[name][0], spec)
    result = _gate(pp)
    want = VERDICTS[name][0 if spec else 1]
    assert result.status == want, result.output
    assert result.blocking is True
    assert _main_exit(pp) == (1 if want == "fail" else 0)


def test_an_uncollectable_suite_names_why_and_quotes_pytest(tmp_path):
    pp = _project(tmp_path, ORACLE["api module import error"][0], spec=False)
    result = _gate(pp)
    assert "could not collect this project's tests (exit 2)" in result.output
    assert "nope_x" in result.output


def test_the_skip_does_not_claim_more_than_was_established(tmp_path):
    """AC 4: the no-spec, no-api-tests skip says what was collected."""
    pp = _project(tmp_path, ORACLE["no api tests"][0], spec=False)
    assert _gate(pp).output == "No OpenAPI spec and no pytest -m api tests collected"


@pytest.mark.parametrize("argv", [[sys.executable, "-S"], ["/nonexistent/python3"]],
                         ids=["no-pytest", "no-python"])
def test_a_js_project_with_a_spec_is_not_blocked_by_a_missing_pytest(
        tmp_path, argv):
    """AC 3: the second ISSUE-147 Critical — a JS project with an OpenAPI spec
    on a machine whose python3 lacks pytest."""
    pp = _project(tmp_path, {"package.json": '{"name": "p"}'}, spec=True)
    result = _gate(pp, argv=argv)
    assert result.status == "warn", result.output
    assert "schemathesis is not on PATH" in result.output
    assert "uv tool install schemathesis" in result.output
    assert _main_exit(pp, argv) == 0


@pytest.mark.parametrize("argv", [[sys.executable, "-S"], ["/nonexistent/python3"]],
                         ids=["no-pytest", "no-python"])
def test_no_spec_and_no_pytest_skips_saying_nothing_was_looked_for(
        tmp_path, argv):
    pp = _project(tmp_path, {"package.json": '{"name": "p"}'}, spec=False)
    result = _gate(pp, argv=argv)
    assert result.status == "skip"
    assert "were not looked for" in result.output


def test_a_collect_timeout_is_a_warn_not_a_skip(tmp_path):
    pp = _project(tmp_path, ORACLE["api tests present"][0], spec=False)
    timed_out = subprocess.CompletedProcess([], 124, "", "python: timed out after 30s")
    with patch.object(vg, "_run", return_value=timed_out):
        result = _gate(pp)
    assert result.status == "warn" and "timed out" in result.output


@pytest.fixture
def fake_schemathesis(tmp_path):
    def make(rc: int) -> str:
        b = tmp_path / "bin" / "schemathesis"
        b.parent.mkdir(exist_ok=True)
        b.write_text(f"#!/bin/sh\necho schemathesis ran\nexit {rc}\n")
        b.chmod(0o755)
        return str(b)
    return make


def test_a_spec_with_no_api_tests_runs_schemathesis_when_present(
        tmp_path, fake_schemathesis):
    pp = _project(tmp_path, ORACLE["no api tests"][0], spec=True)
    tool = fake_schemathesis(0)
    with patch.object(vg, "_run", side_effect=_with_tool(tool)):
        result = _gate(pp, schemathesis=tool)
    assert result.status == "pass", result.output
    assert "schemathesis ran" in result.output
    assert result.interpreter == f"PATH schemathesis ({tool})"


_real_run = vg._run


def _with_tool(tool: str):
    """`_run`, with the PATH-resolved `schemathesis` argv head pointed at a
    fake one; every other command — pytest included — runs for real."""
    def run(cmd, **kw):
        if cmd[0] == "schemathesis":
            return _real_run([tool, *cmd[1:]], **kw)
        return _real_run(cmd, **kw)
    return run


@pytest.mark.parametrize("api_rc,tool_rc,want", [
    ("api tests failing", 0, "fail"), ("api tests present", 1, "fail"),
    ("api tests present", 0, "pass")])
def test_api_tests_and_schemathesis_both_decide(tmp_path, fake_schemathesis,
                                                 api_rc, tool_rc, want):
    """AC 2 with schemathesis on PATH: a failing api suite is not hidden behind
    a passing schemathesis run, which `main`'s either/or allowed."""
    pp = _project(tmp_path, ORACLE[api_rc][0], spec=True)
    tool = fake_schemathesis(tool_rc)

    with patch.object(vg, "_run", side_effect=_with_tool(tool)):
        result = _gate(pp, schemathesis=tool)
    assert result.status == want, result.output
    assert "test interpreter" in result.interpreter
    assert "schemathesis" in result.interpreter


def test_the_api_gate_invokes_no_package_manager():
    """The installer is gone (ISSUE-150): structurally, no `_ensure_tool`
    call and no package-manager argv head remains in `run_gate_api`."""
    tree = ast.parse((REPO_ROOT / "scripts" / "verify_gates.py").read_text(
        encoding="utf-8"))
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.FunctionDef) and n.name == "run_gate_api")
    calls = [n.func.id for n in ast.walk(fn)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert "_ensure_tool" not in calls
    heads = {n.elts[0].value for n in ast.walk(fn)
             if isinstance(n, ast.List) and n.elts
             and isinstance(n.elts[0], ast.Constant)}
    assert not heads & {"uv", "pip", "pip3", "npm", "brew", "pipx"}, heads


def test_an_exit_1_that_is_not_a_missing_pytest_is_not_called_one(tmp_path):
    """Only `No module named pytest` makes exit 1 "pytest could not be run";
    an interpreter that fails some other way has established nothing, and
    says so as a warn rather than a skip."""
    interp = tmp_path / "python"
    interp.write_text("#!/bin/sh\nexit 1\n")
    interp.chmod(0o755)
    pp = _project(tmp_path, ORACLE["api tests present"][0], spec=False)
    result = _gate(pp, argv=[str(interp)])
    assert result.status == "warn", result.output
    assert "ended with exit 1" in result.output


def test_schemathesis_on_path_is_not_consulted_without_a_spec(
        tmp_path, fake_schemathesis):
    pp = _project(tmp_path, ORACLE["no api tests"][0], spec=False)
    tool = fake_schemathesis(0)
    with patch.object(vg, "_run", side_effect=_with_tool(tool)):
        result = _gate(pp, schemathesis=tool)
    assert result.status == "skip", result.output
    assert "schemathesis ran" not in result.output


def test_a_collect_timeout_with_a_passing_schemathesis_is_still_a_warn(
        tmp_path, fake_schemathesis):
    """PR #214 review: with the state unknown, schemathesis alone must not
    turn the gate PASS — a failing api suite may be behind the timeout."""
    pp = _project(tmp_path, ORACLE["api tests failing"][0], spec=True)
    tool = fake_schemathesis(0)

    def run(cmd, **kw):
        if "--collect-only" in cmd:
            return subprocess.CompletedProcess(cmd, 124, "", "timed out after 30s")
        return _with_tool(tool)(cmd, **kw)

    with patch.object(vg, "_run", side_effect=run):
        result = _gate(pp, schemathesis=tool)
    assert result.status == "warn", result.output
    assert "schemathesis alone passed" in result.output


@pytest.mark.parametrize("wrapper", ["uv", "poetry"])
def test_a_wrapper_exit_2_without_pytest_output_is_not_blamed_on_the_tests(
        tmp_path, wrapper):
    """PR #214 review: `uv run` exits 2 on its own failures (measured: a bad
    flag, a broken pyproject.toml) with an empty stdout. A wrapper is faked
    here, since its failure is what is under test; pytest's exit 2 below is
    real."""
    fake = tmp_path / "bin" / wrapper
    fake.parent.mkdir()
    fake.write_text("#!/bin/sh\necho 'error: broken' >&2\nexit 2\n")
    fake.chmod(0o755)
    pp = _project(tmp_path, ORACLE["no api tests"][0], spec=False)
    result = _gate(pp, argv=[str(fake), "run", "python"])
    assert result.status == "warn", result.output
    assert "without any output from pytest" in result.output


@pytest.mark.parametrize("row", ["api module import error",
                                 "a KeyboardInterrupt while collecting",
                                 "pytest.exit() at session start"])
def test_a_wrapper_running_a_real_collection_error_still_fails(tmp_path, row):
    """The arm direction: through a wrapper, pytest's own exit 2 prints its
    summary line and stays a blocking FAIL — an error-free exit 2 too, which
    was a warn before ISSUE-175."""
    fake = tmp_path / "bin" / "uv"
    fake.parent.mkdir()
    fake.write_text(f'#!/bin/sh\nshift 2\nexec "{sys.executable}" "$@"\n')
    fake.chmod(0o755)
    pp = _project(tmp_path, ORACLE[row][0], spec=False)
    result = _gate(pp, argv=[str(fake), "run", "python"])
    assert result.status == "fail", result.output


def test_a_long_passing_log_cannot_push_out_a_failure_or_its_reason(
        tmp_path):
    """PR #214 review round 2: the runs were joined and `_tail`ed as one, so
    a schemathesis log over 2000 chars hid the failing pytest run; the
    reasons were prepended and cut first. `main()` prints a FAIL's last five
    lines, so the verdict line must be last."""
    pp = _project(tmp_path, ORACLE["api tests failing"][0], spec=True)
    tool = tmp_path / "bin" / "schemathesis"
    tool.parent.mkdir()
    tool.write_text("#!/bin/sh\nyes 'schemathesis ok' | head -n 400\nexit 0\n")
    tool.chmod(0o755)
    with patch.object(vg, "_run", side_effect=_with_tool(str(tool))):
        result = _gate(pp, schemathesis=str(tool))
    assert result.status == "fail"
    assert "--- pytest -m api (exit 1) ---" in result.output
    assert "assert False" in result.output
    assert result.output.splitlines()[-1] == "api gate FAIL: pytest -m api failed"
    assert len(result.output) <= 2100, len(result.output)


def test_a_long_collector_traceback_keeps_the_reason_last(tmp_path):
    body = "".join(f"import nope_{i}\n" for i in range(1)) + "x = 1\n" * 2000
    pp = _project(tmp_path, {"pytest.ini": INI,
                             "tests/test_api.py": body + "def (:\n"}, spec=False)
    result = _gate(pp)
    assert result.status == "fail"
    assert result.output.splitlines()[-1].startswith(
        "pytest could not collect this project's tests (exit 2)")
    assert len(result.output) <= 2100, len(result.output)


def test_passing_api_tests_do_not_stand_in_for_an_untested_spec(tmp_path):
    """PR #214 review round 3: on 0.13.3 the installer put schemathesis in
    place and the spec was checked; with no tool, a pass says so."""
    pp = _project(tmp_path, ORACLE["api tests present"][0], spec=True)
    result = _gate(pp)
    assert result.status == "warn", result.output
    assert result.output.splitlines()[-1].startswith(
        "pytest -m api passed, but the OpenAPI spec was not tested")


def _server_gate(pp, fake_server_run, schemathesis="/x/schemathesis"):
    calls = []

    def server(pp_, config, test_cmd, timeout=120):
        calls.append(test_cmd)
        return fake_server_run(test_cmd)

    a, b, c = _env(schemathesis=schemathesis)
    with a, b, c, patch.object(vg, "_run_with_server", side_effect=server):
        result = vg.run_gate_api(
            pp, config={"server_start_cmd": "x", "server_health_url": "http://h"})
    return result, calls


def _shell(pytest_rc=None, tool_rc=0):
    """Run the gate's server test command in bash, the way gate_server.sh's
    `eval` does, with pytest and schemathesis replaced by fixed exits."""
    def run(test_cmd):
        cmd = test_cmd
        if pytest_rc is not None:
            cmd = re.sub(r"\S*python\S* -m pytest [^)]*", f"sh -c 'echo api; exit {pytest_rc}'", cmd)
        cmd = re.sub(r"schemathesis run [^)]*", f"sh -c 'echo st; exit {tool_rc}'", cmd)
        return subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
    return run


@pytest.mark.parametrize("pytest_rc,tool_rc,want", [
    (0, 0, "pass"), (1, 0, "fail"), (0, 1, "fail")])
def test_a_server_config_runs_both_under_one_server_lifecycle(
        tmp_path, pytest_rc, tool_rc, want):
    """PR #214 review round 3 kept one `_run_with_server` call; ISSUE-175:
    that one lifecycle now runs the collected `pytest -m api` suite too, so
    a failing suite is not hidden behind a passing schemathesis."""
    pp = _project(tmp_path, ORACLE["api tests present"][0], spec=True)
    result, calls = _server_gate(pp, _shell(pytest_rc, tool_rc))
    assert len(calls) == 1, calls
    assert "-m pytest" in calls[0] and "schemathesis run" in calls[0]
    assert result.status == want, result.output
    assert f"--- pytest -m api (exit {pytest_rc}) ---" in result.output
    assert f"--- schemathesis (exit {tool_rc}) ---" in result.output


def test_a_server_that_never_came_up_is_one_failed_run(tmp_path):
    pp = _project(tmp_path, ORACLE["api tests present"][0], spec=True)
    result, _ = _server_gate(pp, lambda cmd: subprocess.CompletedProcess(
        [], 124, "", "Error: Health check timed out after 30s (url: http://h)"))
    assert result.status == "fail", result.output
    assert "server (gate_server.sh) (exit 124)" in result.output


def test_a_hung_test_is_not_blamed_on_the_server(tmp_path):
    """PR #215 review: the gate's own timeout loses the commands' output;
    the failed run is named for the commands, not the server."""
    pp = _project(tmp_path, ORACLE["api tests present"][0], spec=True)
    result, _ = _server_gate(pp, lambda cmd: subprocess.CompletedProcess(
        [], 124, "", "bash: timed out after 300s"))
    assert result.status == "fail", result.output
    assert "--- pytest -m api + schemathesis under one server (exit 124)" in result.output
    assert "server (gate_server.sh)" not in result.output


def test_a_server_config_without_a_spec_runs_pytest_alone(tmp_path):
    pp = _project(tmp_path, ORACLE["api tests present"][0], spec=False)
    result, calls = _server_gate(pp, _shell(1), schemathesis=None)
    assert len(calls) == 1 and "schemathesis" not in calls[0], calls
    assert result.status == "fail", result.output


def test_a_js_project_is_not_blocked_by_a_stray_python_file(tmp_path):
    """PR #214 review round 4: the api gate applies to express projects; a
    `scripts/test_fixtures.py` pytest cannot import blocked nothing on
    0.13.3, whose unit gate runs npm there."""
    pp = _project(tmp_path, {"package.json": '{"name": "p"}',
                             "scripts/test_fixtures.py": "import nope_x\n"},
                  spec=False)
    result = _gate(pp)
    assert result.status == "warn", result.output
    assert "no Python test signal" in result.output
    assert _main_exit(pp) == 0


def test_the_cli_prints_a_warns_reason(tmp_path, capsys):
    """PR #214 review round 4: text mode printed output only for a FAIL, so
    a warn's reason and remedy never reached the screen."""
    pp = _project(tmp_path, {"package.json": '{"name": "p"}'}, spec=True)
    _main_exit(pp, [sys.executable, "-S"])
    assert "uv tool install schemathesis" in capsys.readouterr().out


def test_a_stray_python_file_does_not_stop_schemathesis_testing_a_spec(
        tmp_path, fake_schemathesis):
    """PR #214 review round 5: on 0.13.3 schemathesis ran here, and a broken
    contract was a blocking FAIL."""
    pp = _project(tmp_path, {"package.json": '{"name": "p"}',
                             "scripts/test_gen.py": "import nope_x\n"},
                  spec=True)
    tool = fake_schemathesis(1)
    with patch.object(vg, "_run", side_effect=_with_tool(tool)):
        result = _gate(pp, schemathesis=tool)
    assert result.status == "fail", result.output
    assert "schemathesis ran" in result.output


@pytest.mark.parametrize("marker", ["requirements.txt", "requirements-dev.txt",
                                    "requirements/base.txt", "setup.py"])
def test_a_python_project_without_the_narrow_signal_still_fails(
        tmp_path, marker):
    """PR #214 review round 5: a Flask app with only requirements.txt and api
    tests under `app/tests/` is not demoted to a warn."""
    pp = _project(tmp_path, {"app/tests/test_api.py": "import nope_x\n" + API_OK,
                             marker: "flask\n"}, spec=False)
    assert _gate(pp).status == "fail"


def test_a_go_service_with_a_stray_python_file_lets_schemathesis_decide(
        tmp_path, fake_schemathesis):
    """PR #214 review round 6: no `package.json` is not a Python sign."""
    pp = _project(tmp_path, {"go.mod": "module x\n",
                             "tools/test_gen.py": "import nope_x\n"}, spec=True)
    tool = fake_schemathesis(0)
    with patch.object(vg, "_run", side_effect=_with_tool(tool)):
        result = _gate(pp, schemathesis=tool)
    assert result.status == "pass", result.output


def test_a_rust_service_with_a_tests_dir_lets_schemathesis_decide(
        tmp_path, fake_schemathesis):
    """PR #214 review round 8: Cargo's `tests/*.rs` is not a Python sign."""
    pp = _project(tmp_path, {"Cargo.toml": "[package]\n", "tests/it.rs": "",
                             "scripts/test_gen.py": "import nope_x\n"}, spec=True)
    tool = fake_schemathesis(0)
    with patch.object(vg, "_run", side_effect=_with_tool(tool)):
        result = _gate(pp, schemathesis=tool)
    assert result.status == "pass", result.output


@pytest.mark.parametrize("lock", ["uv.lock", "poetry.lock"])
def test_a_declared_locked_env_is_a_python_sign(tmp_path, lock):
    """PR #214 review round 8: the declaration `resolve_interpreter` trusts.
    A bare `.venv/` is not one (PR #157: an abandoned venv hijacked the
    gate), so it stays a warn, as it was a skip on 0.13.3."""
    pp = _project(tmp_path, {"app/tests/test_api.py": "import nope_x\n" + API_OK,
                             lock: ""}, spec=False)
    assert _gate(pp).status == "fail"


def test_a_stray_python_file_with_a_spec_and_no_tool_still_names_the_remedy(
        tmp_path):
    """PR #214 review round 9."""
    pp = _project(tmp_path, {"package.json": '{"name": "p"}',
                             "scripts/test_x.py": "import nope_x\n"}, spec=True)
    result = _gate(pp)
    assert result.status == "warn", result.output
    assert "uv tool install schemathesis" in result.output


@pytest.mark.parametrize("stdout,want", [
    ("tests/a.py::t[returns 2 errors]\n\n1 test collected in 0.01s\n", False),
    ("no tests collected, 1 error in 0.05s\n", True),
    ("==== 1 test collected, 2 errors in 0.1s ====\n", True),
    ("1/2 tests collected (1 deselected), 1 error in 0.05s\nTOTAL 100%\n", True),
    ("tests/a.py::t[1 error in 0.1s]\n1 test collected in 0.01s\n", False),
    ("x\nERROR tests/test_api.py\n", False),  # on exit 0 (see below)
    ("!!!! Interrupted: 1 error during collection !!!!\n1 error in 0.04s\n", True),
    ("1 error in 0.04 seconds\n", True),  # pytest < 5.3
    ("no tests ran in 0.01 seconds\n", False),
    # A test's own print of a summary-shaped line comes BEFORE pytest's.
    ("1 test collected in 0.01s\nno tests collected, 1 error in 0.05s\n", True),
    ("", False)])
def test_on_exit_0_only_pytests_summary_line_reports_an_error(stdout, want):
    assert vg._pytest_reported_errors(stdout, exit_zero=True) is want


def _collect_then_real(collect_stdout):
    def run(cmd, **kw):
        if "--collect-only" in cmd:
            return subprocess.CompletedProcess(cmd, 0, collect_stdout, "")
        return _real_run(cmd, **kw)
    return run


@pytest.mark.parametrize("stdout", [
    "",
    "tests/test_api.py::test_a\nno tests ran in 0.00s\n",  # pytest 5.4, measured
    "\x1b[1mResults (0.00s):\x1b[0m\n\x1b[32m  1 test collected\x1b[0m\n"])  # pytest-pretty
@pytest.mark.parametrize("row,want", [("api tests present", "pass"),
                                      ("api tests failing", "fail")])
def test_an_exit_0_without_a_stock_summary_is_still_present(
        tmp_path, stdout, row, want):
    """PR #215 review round 3: an `unconfirmed` state warned on healthy
    suites whose reporter is not pytest's stock one; the summary only moves
    exit 0 OUT of `present`."""
    pp = _project(tmp_path, ORACLE[row][0], spec=False)
    with patch.object(vg, "_run", side_effect=_collect_then_real(stdout)):
        result = _gate(pp)
    assert result.status == want, result.output


@pytest.mark.parametrize("rc", [124, 1])
def test_a_printed_exits_line_cannot_turn_a_failed_run_into_a_pass(tmp_path, rc):
    """PR #215 review round 3: without the run's nonce, a test's own print
    of the marker is not read as the commands' exit codes, so the run's own
    non-zero exit stands."""
    pp = _project(tmp_path, ORACLE["api tests present"][0], spec=True)
    printed = "kit-api-gate-run 0\nkit-api-gate-run 1\nkit-api-gate-exits 0 0\n"
    result, _ = _server_gate(pp, lambda cmd: subprocess.CompletedProcess(
        [], rc, printed, ""))
    assert result.status == "fail", result.output
    assert "under one server" in result.output


def test_an_exits_line_disagreeing_with_the_run_is_not_trusted():
    labels = ["pytest -m api", "schemathesis"]
    out = "kit-api-gate-run n 0\nok\nkit-api-gate-run n 1\nok\nkit-api-gate-exits n 0 0\n"
    runs = vg._split_server_runs(subprocess.CompletedProcess([], 124, out, ""), labels, "n")
    assert [label for label, _ in runs] == ["pytest -m api + schemathesis under one server"]
    runs = vg._split_server_runs(subprocess.CompletedProcess([], 0, out, ""), labels, "n")
    assert [(label, r.returncode) for label, r in runs] == [
        ("pytest -m api", 0), ("schemathesis", 0)]


@pytest.mark.parametrize("files,want", [
    ({"pyproject.toml": "[project]\nname = 'p'\n"}, "warn"),
    ({"package.json": '{"name": "p"}'}, "pass")], ids=["python", "js"])
def test_a_missing_pytest_with_a_passing_schemathesis(
        tmp_path, fake_schemathesis, files, want):
    """ISSUE-175: for a Python project schemathesis passing says nothing
    about its api suite; a JS project keeps schemathesis's verdict."""
    pp = _project(tmp_path, files, spec=True)
    tool = fake_schemathesis(0)
    with patch.object(vg, "_run", side_effect=_with_tool(tool)):
        result = _gate(pp, argv=[sys.executable, "-S"], schemathesis=tool)
    assert result.status == want, result.output


def test_a_bare_venv_is_still_not_a_python_sign(tmp_path):
    """ISSUE-175, decided: kept. A bare `.venv/` is not a declaration (PR
    #157: an abandoned venv in a JS checkout hijacked the gate), so a broken
    suite outside the root and `tests/` there stays a warn, as it was a skip
    on 0.13.3."""
    pp = _project(tmp_path, {"app/tests/test_api.py": "import nope_x\n" + API_OK,
                             ".venv/pyvenv.cfg": ""}, spec=False)
    assert _gate(pp).status == "warn"


@pytest.mark.parametrize("stdout", [
    "tests/a.py::t[1 test collected in 0.01s]\n",
    "tests/a.py::t[no tests collected in 0.01s]\nTOTAL 100%\n"])
def test_a_node_id_is_never_taken_for_the_summary(stdout):
    """A parametrize ID shaped like pytest's summary is not read as one, so
    it cannot move exit 0 to `absent` or `broken`."""
    assert vg._pytest_summary(stdout) is None


@pytest.mark.parametrize("var", ["PY_COLORS", "FORCE_COLOR"])
@pytest.mark.parametrize("row,want", [
    ("api tests present", "pass"), ("exit forced to 0, import error", "fail"),
    ("exit 5 mapped to 0", "skip")])
def test_a_colour_forcing_environment_does_not_hide_the_summary(
        tmp_path, monkeypatch, var, row, want):
    """PR #215 review: CI often forces colour, and ANSI codes around the
    summary hid an error in it, or `no tests collected`."""
    monkeypatch.setenv(var, "1")
    pp = _project(tmp_path, ORACLE[row][0], spec=False)
    assert _gate(pp).status == want


def test_a_marker_without_the_runs_nonce_is_not_read():
    """A timed-out run (124) whose test printed a `1 0` exits line must not
    be split as if pytest failed and schemathesis passed: the agreement
    check alone allows that misattribution, the nonce does not."""
    labels = ["pytest -m api", "schemathesis"]
    out = ("kit-api-gate-run other 0\nkit-api-gate-run other 1\n"
           "kit-api-gate-exits other 1 0\n")
    runs = vg._split_server_runs(subprocess.CompletedProcess([], 124, out, ""),
                                 labels, "n0nce")
    assert [label for label, _ in runs] == ["pytest -m api + schemathesis under one server"]


#: Collect-only stdout tails measured with pytest 9.0.3 (+ pytest-pretty
#: 1.x, which is not a dev dependency, so its output is quoted).
PRETTY_IMPORT_ERROR = ("E   ModuleNotFoundError: No module named 'nope_x'\n"
                       "!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection "
                       "!!!!!!!!!!!!!!!!!!!!\n\x1b[1mResults (0.04s):\x1b[0m\n"
                       "        no tests collected\n         1 error\n")
PRETTY_CONTINUE = ("E   ModuleNotFoundError: No module named 'nope_x'\n"
                   "Results (0.01s):\n        no tests collected\n"
                   "\x1b[31m         \x1b[0m\x1b[1;36m1\x1b[0m\x1b[31m error\x1b[0m\n")
SESSIONSTART_KI = ("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!! KeyboardInterrupt "
                   "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!\nconftest.py:2: KeyboardInterrupt\n")


@pytest.mark.parametrize("argv0", ["uv", "/x/python"])
@pytest.mark.parametrize("rc,stdout", [
    (2, PRETTY_IMPORT_ERROR), (1, PRETTY_CONTINUE), (2, SESSIONSTART_KI),
    (1, "ERROR tests/test_api.py\n")],
    ids=["pretty import error", "pretty continue-on-errors",
         "KeyboardInterrupt at sessionstart", "short-summary ERROR line"])
def test_pytests_other_reports_are_a_collection_error_through_any_launcher(
        argv0, rc, stdout):
    """PR #215 review round 4: through a wrapper or not, a non-zero exit
    with pytest's own error report or banner is `broken`, as on main."""
    interp = vg.Interpreter([argv0, "run", "python"] if argv0 == "uv" else [argv0], "t")
    state, _ = vg._classify_api_collect(
        interp, subprocess.CompletedProcess([], rc, stdout, ""))
    assert state == "broken"


def test_an_error_line_printed_on_exit_0_is_still_not_an_error():
    interp = vg.Interpreter(["/x/python"], "t")
    state, _ = vg._classify_api_collect(interp, subprocess.CompletedProcess(
        [], 0, "ERROR connecting\n!!! KeyboardInterrupt !!!\n1 error\n", ""))
    assert state == "present"


def test_the_server_runs_budget_counts_the_servers_boot_wait(tmp_path):
    pp = _project(tmp_path, ORACLE["api tests present"][0], spec=True)
    seen = []

    def server(pp_, config, test_cmd, timeout=120):
        seen.append(timeout)
        return subprocess.CompletedProcess([], 0, "", "")

    a, b, c = _env(schemathesis="/x/schemathesis")
    with a, b, c, patch.object(vg, "_run_with_server", side_effect=server):
        vg.run_gate_api(pp, config={"server_start_cmd": "x", "server_health_url": "http://h",
                                    "server_timeout": 90})
    assert seen == [120 + 180 + 3 * 90 + 1]
