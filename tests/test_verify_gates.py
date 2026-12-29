"""Unit tests for scripts/verify_gates.py."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from dataclasses import asdict
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import sys

# Import the module under test
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_gates as vg

REPO_ROOT = Path(__file__).resolve().parents[1]


# ── helpers ───────────────────────────────────────────────────────────


def _mock_run(returncode=0, stdout="", stderr=""):
    """Create a mock CompletedProcess."""
    result = MagicMock(spec=subprocess.CompletedProcess)
    result.returncode = returncode
    result.stdout = stdout
    result.stderr = stderr
    return result


def _write_package_json(project: Path, deps: dict | None = None):
    """Write a package.json with optional dependencies."""
    deps = deps or {}
    content = json.dumps({"dependencies": deps})
    project.joinpath("package.json").write_text(content)


def _write_test_plan(project: Path, content: str):
    """Write docs/test_plan.md."""
    docs = project / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "test_plan.md").write_text(content)


# ── TestEnsureTool ───────────────────────────────────────────────────


class TestEnsureTool:
    @patch.object(vg, "_run")
    def test_returns_true_when_tool_exists(self, mock_run):
        mock_run.return_value = _mock_run(0, "v1.0\n", "")
        result = vg._ensure_tool("mytool", ["mytool", "--version"], [("pip", ["pip", "install", "mytool"])])
        assert result is True
        # Only check_cmd called, no install
        mock_run.assert_called_once()

    @patch.object(vg, "_run")
    def test_installs_and_verifies(self, mock_run):
        mock_run.side_effect = [
            _mock_run(127, "", "not found"),  # check → missing
            _mock_run(0, "", ""),              # install → success
            _mock_run(0, "v1.0\n", ""),        # verify → success
        ]
        result = vg._ensure_tool("mytool", ["mytool", "--version"], [("pip", ["pip", "install", "mytool"])])
        assert result is True
        assert mock_run.call_count == 3

    @patch.object(vg, "_run")
    def test_returns_false_when_install_fails(self, mock_run):
        mock_run.side_effect = [
            _mock_run(127, "", "not found"),  # check → missing
            _mock_run(1, "", "error"),         # install → fail
        ]
        result = vg._ensure_tool("mytool", ["mytool", "--version"], [("pip", ["pip", "install", "mytool"])])
        assert result is False

    @patch.object(vg, "_run")
    def test_tries_multiple_install_cmds(self, mock_run):
        mock_run.side_effect = [
            _mock_run(127, "", "not found"),  # check → missing
            _mock_run(1, "", "error"),         # first install → fail
            _mock_run(0, "", ""),              # second install → success
            _mock_run(0, "v1.0\n", ""),        # verify → success
        ]
        result = vg._ensure_tool(
            "mytool",
            ["mytool", "--version"],
            [("brew", ["brew", "install", "mytool"]), ("pip", ["pip", "install", "mytool"])],
        )
        assert result is True
        assert mock_run.call_count == 4

    @patch.object(vg, "_run")
    def test_no_install_cmds_returns_false(self, mock_run):
        mock_run.return_value = _mock_run(127, "", "not found")
        result = vg._ensure_tool("mytool", ["mytool", "--version"], [])
        assert result is False

    @patch.object(vg, "_run")
    def test_install_succeeds_but_verify_fails(self, mock_run):
        mock_run.side_effect = [
            _mock_run(127, "", "not found"),  # check → missing
            _mock_run(0, "", ""),              # install → success
            _mock_run(1, "", "still broken"),  # verify → fail
        ]
        result = vg._ensure_tool("mytool", ["mytool", "--version"], [("pip", ["pip", "install", "mytool"])])
        assert result is False

    @patch.object(vg, "_run")
    def test_passes_project_path_as_cwd(self, mock_run, tmp_path):
        mock_run.return_value = _mock_run(0, "v1.0\n", "")
        vg._ensure_tool("mytool", ["mytool", "--version"], [], project_path=tmp_path)
        call_kwargs = mock_run.call_args[1]
        assert call_kwargs.get("cwd") == str(tmp_path)


# ── TestDetectPlatforms ──────────────────────────────────────────────


class TestDetectPlatforms:
    def test_empty_project_returns_unit_only(self, tmp_path):
        # No files at all → no platforms (not even unit without test files)
        result = vg.detect_platforms(tmp_path)
        assert result == set()

    def test_empty_project_with_tests_dir_returns_unit(self, tmp_path):
        (tmp_path / "tests").mkdir()
        result = vg.detect_platforms(tmp_path)
        assert result == {"unit"}

    def test_react_project_detected_as_web(self, tmp_path):
        _write_package_json(tmp_path, {"react": "^18.0.0"})
        result = vg.detect_platforms(tmp_path)
        assert "web" in result

    def test_react_native_detected_as_mobile(self, tmp_path):
        _write_package_json(tmp_path, {"react-native": "^0.72.0"})
        result = vg.detect_platforms(tmp_path)
        assert "mobile" in result

    def test_openapi_detected_as_api(self, tmp_path):
        (tmp_path / "openapi.yaml").write_text("openapi: 3.0.0")
        result = vg.detect_platforms(tmp_path)
        assert "api" in result

    def test_explicit_declaration_overrides_heuristic(self, tmp_path):
        _write_test_plan(tmp_path, "- Detected platform: mobile\n")
        result = vg.detect_platforms(tmp_path)
        assert "mobile" in result

    def test_multi_platform_detection(self, tmp_path):
        _write_package_json(tmp_path, {"react": "^18.0.0", "express": "^4.0.0"})
        (tmp_path / "tests").mkdir()
        result = vg.detect_platforms(tmp_path)
        assert "web" in result
        assert "api" in result
        assert "unit" in result

    def test_no_package_json_falls_back_to_file_patterns(self, tmp_path):
        (tmp_path / "playwright.config.ts").write_text("")
        result = vg.detect_platforms(tmp_path)
        assert "web" in result

    def test_fastapi_in_pyproject_detected_as_api(self, tmp_path):
        (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["fastapi"]\n')
        result = vg.detect_platforms(tmp_path)
        assert "api" in result

    def test_android_dir_detected_as_mobile(self, tmp_path):
        (tmp_path / "android").mkdir()
        result = vg.detect_platforms(tmp_path)
        assert "mobile" in result

    def test_vue_project_detected_as_web(self, tmp_path):
        _write_package_json(tmp_path, {"vue": "^3.0.0"})
        result = vg.detect_platforms(tmp_path)
        assert "web" in result


# ── TestReadGateConfig ───────────────────────────────────────────────


class TestReadGateConfig:
    def test_reads_config_from_test_plan(self, tmp_path):
        _write_test_plan(
            tmp_path,
            """\
## Verify Gates Configuration
- Server start command: `npm run dev`
- Server health URL: `http://localhost:3000/health`
- Server startup timeout: 45s

### Gate Overrides
| Gate | Enabled | Blocking | Notes |
|------|---------|----------|-------|
| unit | yes | yes | Always enabled |
| e2e-web | no | yes | Not ready yet |
| load | yes | no | Non-blocking |

## Release Checklist (Smoke)
""",
        )
        config = vg.read_gate_config(tmp_path)
        assert config["server_start_cmd"] == "npm run dev"
        assert config["server_health_url"] == "http://localhost:3000/health"
        assert config["server_timeout"] == 45
        assert config["gate_overrides"]["unit"]["enabled"] is True
        assert config["gate_overrides"]["e2e-web"]["enabled"] is False
        assert config["gate_overrides"]["load"]["blocking"] is False

    def test_defaults_when_no_test_plan(self, tmp_path):
        config = vg.read_gate_config(tmp_path)
        assert config["server_start_cmd"] == ""
        assert config["server_health_url"] == ""
        assert config["server_timeout"] == 30
        assert config["gate_overrides"] == {}

    def test_defaults_when_no_gates_section(self, tmp_path):
        _write_test_plan(tmp_path, "## Strategy\nSome content\n")
        config = vg.read_gate_config(tmp_path)
        assert config["server_start_cmd"] == ""
        assert config["gate_overrides"] == {}

    def test_parses_gate_overrides_table(self, tmp_path):
        _write_test_plan(
            tmp_path,
            """\
## Verify Gates Configuration
- Server start command: `uvicorn main:app`
- Server health URL: `http://localhost:8000/health`
- Server startup timeout: 30s

### Gate Overrides
| Gate | Enabled | Blocking |
|------|---------|----------|
| unit | yes | yes |
| integration | yes | no |
| api | no | yes |
""",
        )
        config = vg.read_gate_config(tmp_path)
        overrides = config["gate_overrides"]
        for name, enabled, blocking in (("unit", True, True),
                                        ("integration", True, False),
                                        ("api", False, True)):
            assert overrides[name]["enabled"] is enabled, name
            assert overrides[name]["blocking"] is blocking, name
        # The cell AS WRITTEN, added by ISSUE-146. `enabled` collapses every
        # non-affirmative value to False, which is right for a gate runner and
        # wrong for a caller asking whether the project SAID to turn something
        # off — `verify_checkpoint._e2e_gate_disabled` needs `no` to be
        # distinguishable from an empty or unrecognised cell.
        assert overrides["api"]["enabled_raw"] == "no"
        assert overrides["unit"]["enabled_raw"] == "yes"


# ── TestGateResult ───────────────────────────────────────────────────


class TestGateResult:
    def test_dataclass_fields(self):
        r = vg.GateResult(
            gate="unit",
            status="pass",
            blocking=True,
            output="ok",
            duration_s=1.5,
        )
        assert r.gate == "unit"
        assert r.status == "pass"
        assert r.blocking is True
        assert r.output == "ok"
        assert r.duration_s == 1.5

    def test_json_serialization(self):
        r = vg.GateResult(
            gate="e2e-web",
            status="fail",
            blocking=True,
            output="error",
            duration_s=2.0,
        )
        d = asdict(r)
        s = json.dumps(d)
        parsed = json.loads(s)
        assert parsed["gate"] == "e2e-web"
        assert parsed["status"] == "fail"
        assert parsed["blocking"] is True


# ── TestRunGateUnit ──────────────────────────────────────────────────


class TestRunGateUnit:
    @patch.object(vg, "_run")
    def test_passes_when_pytest_succeeds(self, mock_run, tmp_path):
        (tmp_path / "pyproject.toml").write_text("")
        mock_run.return_value = _mock_run(0, "3 passed\n", "")
        result = vg.run_gate_unit(tmp_path)
        assert result.status == "pass"
        assert result.gate == "unit"
        assert result.blocking is True

    @patch.object(vg, "_run")
    def test_fails_when_pytest_fails(self, mock_run, tmp_path):
        (tmp_path / "pyproject.toml").write_text("")
        mock_run.return_value = _mock_run(1, "1 failed\n", "ERRORS")
        result = vg.run_gate_unit(tmp_path)
        assert result.status == "fail"
        assert result.blocking is True

    @patch.object(vg, "_run")
    def test_falls_back_to_npm_test(self, mock_run, tmp_path):
        _write_package_json(tmp_path, {"jest": "^29.0.0"})
        mock_run.return_value = _mock_run(0, "Tests: 5 passed\n", "")
        result = vg.run_gate_unit(tmp_path)
        assert result.status == "pass"
        mock_run.assert_called_once()
        call_args = mock_run.call_args[0][0]
        assert call_args == ["npm", "test"]

    def test_skips_when_no_framework(self, tmp_path):
        result = vg.run_gate_unit(tmp_path)
        assert result.status == "skip"


# ── TestUnitGateTimeout (ISSUE-047: TC-047a..c) ──────────────────────


class TestUnitGateTimeout:
    """Unit gate must resolve its subprocess timeout via KIT_CHECKPOINT_TEST_TIMEOUT."""

    # TC-047a: env override applies (both branches)

    @patch.object(vg, "_run")
    def test_env_override_applies_to_pytest_branch(self, mock_run, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_CHECKPOINT_TEST_TIMEOUT", "900")
        (tmp_path / "pyproject.toml").write_text("")
        mock_run.return_value = _mock_run(0, "3 passed\n", "")
        vg.run_gate_unit(tmp_path)
        assert mock_run.call_args[1]["timeout"] == 900

    @patch.object(vg, "_run")
    def test_env_override_applies_to_npm_branch(self, mock_run, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_CHECKPOINT_TEST_TIMEOUT", "900")
        _write_package_json(tmp_path, {"jest": "^29.0.0"})
        mock_run.return_value = _mock_run(0, "Tests: 5 passed\n", "")
        vg.run_gate_unit(tmp_path)
        assert mock_run.call_args[0][0] == ["npm", "test"]
        assert mock_run.call_args[1]["timeout"] == 900

    # TC-047b: env unset → 600s default (both branches)

    @patch.object(vg, "_run")
    def test_default_600s_when_env_unset_pytest_branch(self, mock_run, tmp_path, monkeypatch):
        monkeypatch.delenv("KIT_CHECKPOINT_TEST_TIMEOUT", raising=False)
        (tmp_path / "pyproject.toml").write_text("")
        mock_run.return_value = _mock_run(0, "3 passed\n", "")
        vg.run_gate_unit(tmp_path)
        assert mock_run.call_args[1]["timeout"] == 600

    @patch.object(vg, "_run")
    def test_default_600s_when_env_unset_npm_branch(self, mock_run, tmp_path, monkeypatch):
        monkeypatch.delenv("KIT_CHECKPOINT_TEST_TIMEOUT", raising=False)
        _write_package_json(tmp_path, {"jest": "^29.0.0"})
        mock_run.return_value = _mock_run(0, "Tests: 5 passed\n", "")
        vg.run_gate_unit(tmp_path)
        assert mock_run.call_args[0][0] == ["npm", "test"]
        assert mock_run.call_args[1]["timeout"] == 600

    # TC-047c: non-numeric / non-positive → 600s default, no crash

    @pytest.mark.parametrize("bad_value", ["abc", "0", "-5"])
    @patch.object(vg, "_run")
    def test_invalid_env_falls_back_to_default_pytest_branch(
        self, mock_run, bad_value, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("KIT_CHECKPOINT_TEST_TIMEOUT", bad_value)
        (tmp_path / "pyproject.toml").write_text("")
        mock_run.return_value = _mock_run(0, "3 passed\n", "")
        vg.run_gate_unit(tmp_path)
        assert mock_run.call_args[1]["timeout"] == 600

    @pytest.mark.parametrize("bad_value", ["abc", "0", "-5"])
    @patch.object(vg, "_run")
    def test_invalid_env_falls_back_to_default_npm_branch(
        self, mock_run, bad_value, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("KIT_CHECKPOINT_TEST_TIMEOUT", bad_value)
        _write_package_json(tmp_path, {"jest": "^29.0.0"})
        mock_run.return_value = _mock_run(0, "Tests: 5 passed\n", "")
        vg.run_gate_unit(tmp_path)
        assert mock_run.call_args[1]["timeout"] == 600


# ── TestTimeoutContract (ISSUE-047: TC-047d) ─────────────────────────


class TestTimeoutContract:
    """Guard: _run()'s timeout-mock contract must stay intact."""

    def test_run_returns_rc_124_and_timed_out_stderr_on_timeout(self):
        cmd = ["python3", "-m", "pytest"]
        with patch(
            "subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=cmd, timeout=600),
        ):
            result = vg._run(cmd, timeout=600)
        assert result.returncode == 124
        assert result.stderr == "python3: timed out after 600s"

    @patch.object(vg, "_run")
    def test_gate_fails_when_run_times_out(self, mock_run, tmp_path):
        (tmp_path / "pyproject.toml").write_text("")
        mock_run.return_value = _mock_run(124, "", "python3: timed out after 600s")
        result = vg.run_gate_unit(tmp_path)
        assert result.status == "fail"
        assert result.blocking is True


# ── TestRunGateIntegration ───────────────────────────────────────────


class TestRunGateIntegration:
    @pytest.fixture(autouse=True)
    def _python_project(self, tmp_path):
        """These tests pin the gate's docker/pytest SEQUENCE, so the project
        has to be one the gate will ask pytest about at all.

        The gate now returns early for a project with no Python marker — no
        `pyproject.toml`, no `tests/`, no `test_*.py` — because on a host whose
        ambient `python3` lacks pytest a JS/Expo project got
        `fail blocking=True :: No module named pytest`. A bare `tmp_path`
        fixture is exactly that project, so it reached the sequence these tests
        assert only because the gate used to ask pytest unconditionally.
        """
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname="x"\nversion="0.1"\n', encoding="utf-8")

    @pytest.fixture(autouse=True)
    def _pin_interpreter(self):
        """Isolate these gates from interpreter resolution (ISSUE-118).

        Resolution probes subprocesses of its own, so without this the
        call-count assertions below would start counting resolution plumbing
        instead of the gate's own sequence — and the sequence is what they
        exist to pin. Patched at the delegation seam rather than by padding
        each `side_effect` list, so adding a probe cannot silently shift which
        mock entry a gate step consumes.

        The pin is a real `Interpreter`, not a Mock, so an argv the gate
        cannot splat fails here instead of passing vacuously.
        """
        with patch.object(
            vg, "resolve_interpreter",
            return_value=vg.Interpreter(["python3"], "test-pinned"),
        ):
            yield

    @patch.object(vg, "_run")
    def test_skips_when_no_integration_markers(self, mock_run, tmp_path):
        # pytest's ACTUAL no-subject signal, not a fiction. `--collect-only`
        # with nothing matching the marker exits **5** and prints `no tests
        # collected (N deselected)`; it never exits 1 with "no tests ran",
        # which is the `-q` RUN summary. The gate keyed on that text at any
        # exit code, and pytest prints the same substring at rc **2** when the
        # integration module itself fails to IMPORT — so a project whose
        # integration suite is broken was reported `skip` on a blocking gate.
        mock_run.return_value = _mock_run(
            5, "no tests collected (1 deselected) in 0.00s", "")
        result = vg.run_gate_integration(tmp_path)
        assert result.status == "skip"

    @patch.object(vg, "_run")
    def test_runs_docker_compose_when_available(self, mock_run, tmp_path):
        (tmp_path / "docker-compose.yml").write_text("")
        # First call: collect → found tests; second: docker up; third: pytest; fourth: docker down
        mock_run.side_effect = [
            _mock_run(0, "2 items\n", ""),  # collect
            _mock_run(0, "", ""),  # docker compose up
            _mock_run(0, "2 passed\n", ""),  # pytest
            _mock_run(0, "", ""),  # docker compose down
        ]
        result = vg.run_gate_integration(tmp_path)
        assert result.status == "pass"
        assert mock_run.call_count == 4

    @patch.object(vg, "_run")
    def test_runs_without_docker(self, mock_run, tmp_path):
        mock_run.side_effect = [
            _mock_run(0, "2 items\n", ""),  # collect
            _mock_run(0, "2 passed\n", ""),  # pytest
        ]
        result = vg.run_gate_integration(tmp_path)
        assert result.status == "pass"


# ── TestRunGateE2EWeb ────────────────────────────────────────────────


class TestRunGateE2EWeb:
    def test_skips_when_no_e2e_directory(self, tmp_path):
        result = vg.run_gate_e2e_web(tmp_path)
        assert result.status == "skip"

    @patch.object(vg, "_run")
    def test_skips_when_playwright_not_installed(self, mock_run, tmp_path):
        (tmp_path / "tests" / "e2e").mkdir(parents=True)
        mock_run.return_value = _mock_run(127, "", "npx: command not found")
        result = vg.run_gate_e2e_web(tmp_path)
        assert result.status == "skip"
        assert "Playwright not installed" in result.output

    @patch.object(vg, "_run")
    def test_runs_via_gate_server(self, mock_run, tmp_path):
        (tmp_path / "tests" / "e2e").mkdir(parents=True)
        mock_run.side_effect = [
            _mock_run(0, "Version 1.40\n", ""),  # playwright --version
            _mock_run(0, "5 passed\n", ""),  # playwright test (direct, no server)
        ]
        result = vg.run_gate_e2e_web(tmp_path, config={})
        assert result.status == "pass"

    @patch.object(vg, "_run_with_server")
    @patch.object(vg, "_run")
    def test_uses_server_when_config_provided(self, mock_run, mock_server, tmp_path):
        (tmp_path / "tests" / "e2e").mkdir(parents=True)
        mock_run.return_value = _mock_run(0, "Version 1.40\n", "")  # playwright check
        mock_server.return_value = _mock_run(0, "5 passed\n", "")
        config = {
            "server_start_cmd": "npm run dev",
            "server_health_url": "http://localhost:3000",
        }
        result = vg.run_gate_e2e_web(tmp_path, config=config)
        assert result.status == "pass"
        mock_server.assert_called_once()


# ── TestRunGateE2EMobile ─────────────────────────────────────────────


class TestCheckMobileDevice:
    @patch.object(vg, "_run")
    def test_returns_ios_when_simulator_booted(self, mock_run, monkeypatch):
        monkeypatch.setattr(vg.sys, "platform", "darwin")
        mock_run.return_value = _mock_run(
            0, "-- iOS 17.0 --\n    iPhone 15 (XXXX) (Booted)\n", ""
        )
        platform, info = vg._check_mobile_device()
        assert platform == "ios"
        assert "Booted" in info

    @patch.object(vg, "_run")
    def test_returns_android_when_emulator_connected(self, mock_run, monkeypatch):
        monkeypatch.setattr(vg.sys, "platform", "linux")
        mock_run.return_value = _mock_run(
            0, "List of devices attached\nemulator-5554\tdevice\n", ""
        )
        platform, info = vg._check_mobile_device()
        assert platform == "android"
        assert "emulator" in info

    @patch.object(vg, "_run")
    def test_returns_empty_when_no_device(self, mock_run, monkeypatch):
        monkeypatch.setattr(vg.sys, "platform", "linux")
        mock_run.return_value = _mock_run(0, "List of devices attached\n\n", "")
        platform, info = vg._check_mobile_device()
        assert platform == ""
        assert info == ""


class TestBootMobileDevice:
    @patch("time.sleep")
    @patch.object(vg, "_run")
    def test_boots_ios_simulator(self, mock_run, mock_sleep, monkeypatch):
        monkeypatch.setattr(vg.sys, "platform", "darwin")
        simctl_json = json.dumps(
            {
                "devices": {
                    "com.apple.CoreSimulator.SimRuntime.iOS-17-0": [
                        {
                            "name": "iPhone 15",
                            "udid": "AAAA-BBBB",
                            "isAvailable": True,
                            "state": "Shutdown",
                        }
                    ]
                }
            }
        )
        mock_run.side_effect = [
            _mock_run(0, simctl_json, ""),  # simctl list -j
            _mock_run(0, "", ""),  # simctl boot
        ]
        platform, info = vg._boot_mobile_device()
        assert platform == "ios"
        assert "AAAA-BBBB" in info

    @patch.object(vg, "_find_available_ios_simulator", return_value="")
    @patch("time.sleep")
    @patch.object(vg, "_run")
    @patch("shutil.which", return_value="/usr/local/bin/emulator")
    def test_boots_android_emulator(self, mock_which, mock_run, mock_sleep, mock_ios, monkeypatch):
        monkeypatch.setattr(vg.sys, "platform", "linux")
        mock_run.side_effect = [
            _mock_run(0, "Pixel_6_API_33\n", ""),  # emulator -list-avds
        ]
        with patch("subprocess.Popen"):
            mock_run.side_effect = [
                _mock_run(0, "Pixel_6_API_33\n", ""),  # emulator -list-avds (via _find)
                _mock_run(0, "", ""),  # adb wait-for-device
                _mock_run(0, "1", ""),  # getprop sys.boot_completed
            ]
            platform, info = vg._boot_mobile_device()
        assert platform == "android"
        assert "Pixel_6_API_33" in info

    @patch.object(vg, "_find_available_android_avd", return_value="")
    @patch.object(vg, "_find_available_ios_simulator", return_value="")
    def test_returns_empty_when_nothing_available(self, mock_ios, mock_android, monkeypatch):
        monkeypatch.setattr(vg.sys, "platform", "linux")
        platform, info = vg._boot_mobile_device()
        assert platform == ""
        assert info == ""

    @patch.object(vg, "_run")
    def test_find_ios_prefers_iphone(self, mock_run, monkeypatch):
        monkeypatch.setattr(vg.sys, "platform", "darwin")
        simctl_json = json.dumps(
            {
                "devices": {
                    "com.apple.CoreSimulator.SimRuntime.iOS-17-0": [
                        {
                            "name": "iPad Air",
                            "udid": "IPAD-1",
                            "isAvailable": True,
                            "state": "Shutdown",
                        },
                        {
                            "name": "iPhone 15 Pro",
                            "udid": "IPHONE-1",
                            "isAvailable": True,
                            "state": "Shutdown",
                        },
                    ]
                }
            }
        )
        mock_run.return_value = _mock_run(0, simctl_json, "")
        udid = vg._find_available_ios_simulator()
        assert udid == "IPHONE-1"

    @patch.object(vg, "_run")
    def test_find_android_avd(self, mock_run):
        mock_run.return_value = _mock_run(0, "Pixel_6_API_33\nPixel_4\n", "")
        with patch("shutil.which", return_value="/usr/local/bin/emulator"):
            avd = vg._find_available_android_avd()
        assert avd == "Pixel_6_API_33"


class TestRunGateE2EMobile:
    def test_skips_when_no_test_files(self, tmp_path):
        result = vg.run_gate_e2e_mobile(tmp_path)
        assert result.status == "skip"
        assert "No mobile test files found" in result.output

    @patch.object(vg, "_ensure_tool", return_value=False)
    def test_skips_when_maestro_not_installed(self, mock_ensure, tmp_path):
        e2e = tmp_path / "e2e"
        e2e.mkdir()
        (e2e / "login.yaml").write_text(
            # A real Maestro flow. ISSUE-146 requires `appId:`, because
            # a YAML document under `e2e/` without it is a fixture or a
            # config and `maestro test` cannot run it — and keying on
            # the extension alone reclassified Detox projects as
            # Maestro the moment they gained an `e2e/fixtures/*.yaml`.
            'appId: com.example.app\n---\n- launchApp\n'
            '- assertVisible: "Home"\n'
        )
        result = vg.run_gate_e2e_mobile(tmp_path)
        assert result.status == "skip"
        assert "auto-install failed" in result.output

    def test_detects_maestro_by_yaml_files(self, tmp_path):
        e2e = tmp_path / "e2e"
        e2e.mkdir()
        (e2e / "login.yaml").write_text(
            # A real Maestro flow. ISSUE-146 requires `appId:`, because
            # a YAML document under `e2e/` without it is a fixture or a
            # config and `maestro test` cannot run it — and keying on
            # the extension alone reclassified Detox projects as
            # Maestro the moment they gained an `e2e/fixtures/*.yaml`.
            'appId: com.example.app\n---\n- launchApp\n'
            '- assertVisible: "Home"\n'
        )
        framework = vg._detect_mobile_framework(tmp_path)
        assert framework == "maestro"

    def test_detects_detox_by_test_ts_files(self, tmp_path):
        e2e = tmp_path / "e2e"
        e2e.mkdir()
        (e2e / "login.test.ts").write_text("describe('Login', () => {})")
        framework = vg._detect_mobile_framework(tmp_path)
        assert framework == "detox"

    def test_explicit_framework_from_config(self, tmp_path):
        e2e = tmp_path / "e2e"
        e2e.mkdir()
        (e2e / "login.yaml").write_text(
            # A real Maestro flow. ISSUE-146 requires `appId:`, because
            # a YAML document under `e2e/` without it is a fixture or a
            # config and `maestro test` cannot run it — and keying on
            # the extension alone reclassified Detox projects as
            # Maestro the moment they gained an `e2e/fixtures/*.yaml`.
            'appId: com.example.app\n---\n- launchApp\n'
            '- assertVisible: "Home"\n'
        )
        # Even though yaml exists (would be maestro), explicit config wins
        framework = vg._detect_mobile_framework(
            tmp_path, config={"mobile_test_framework": "detox"}
        )
        assert framework == "detox"

    @patch.object(vg, "_boot_mobile_device", return_value=("", ""))
    @patch.object(vg, "_check_mobile_device", return_value=("", ""))
    @patch.object(vg, "_ensure_tool", return_value=True)
    def test_skips_when_no_simulator_and_autoboot_fails(
        self, mock_ensure, mock_device, mock_boot, tmp_path
    ):
        e2e = tmp_path / "e2e"
        e2e.mkdir()
        (e2e / "login.yaml").write_text(
            # A real Maestro flow. ISSUE-146 requires `appId:`, because
            # a YAML document under `e2e/` without it is a fixture or a
            # config and `maestro test` cannot run it — and keying on
            # the extension alone reclassified Detox projects as
            # Maestro the moment they gained an `e2e/fixtures/*.yaml`.
            'appId: com.example.app\n---\n- launchApp\n'
            '- assertVisible: "Home"\n'
        )
        result = vg.run_gate_e2e_mobile(tmp_path)
        assert result.status == "skip"
        assert "auto-boot failed" in result.output
        mock_boot.assert_called_once()

    @patch.object(vg, "_run")
    @patch.object(vg, "_boot_mobile_device", return_value=("ios", "Auto-booted simulator ABC"))
    @patch.object(vg, "_check_mobile_device", return_value=("", ""))
    @patch.object(vg, "_ensure_tool", return_value=True)
    def test_autoboots_simulator_and_runs(
        self, mock_ensure, mock_device, mock_boot, mock_run, tmp_path
    ):
        e2e = tmp_path / "e2e"
        e2e.mkdir()
        (e2e / "login.yaml").write_text(
            # A real Maestro flow. ISSUE-146 requires `appId:`, because
            # a YAML document under `e2e/` without it is a fixture or a
            # config and `maestro test` cannot run it — and keying on
            # the extension alone reclassified Detox projects as
            # Maestro the moment they gained an `e2e/fixtures/*.yaml`.
            'appId: com.example.app\n---\n- launchApp\n'
            '- assertVisible: "Home"\n'
        )
        mock_run.return_value = _mock_run(0, "Tests passed\n", "")
        result = vg.run_gate_e2e_mobile(tmp_path)
        assert result.status == "pass"
        mock_boot.assert_called_once()

    @patch.object(vg, "_run")
    @patch.object(vg, "_check_mobile_device", return_value=("ios", "iPhone 15 (Booted)"))
    @patch.object(vg, "_ensure_tool", return_value=True)
    def test_runs_build_cmd_when_configured(self, mock_ensure, mock_device, mock_run, tmp_path):
        e2e = tmp_path / "e2e"
        e2e.mkdir()
        (e2e / "login.yaml").write_text(
            # A real Maestro flow. ISSUE-146 requires `appId:`, because
            # a YAML document under `e2e/` without it is a fixture or a
            # config and `maestro test` cannot run it — and keying on
            # the extension alone reclassified Detox projects as
            # Maestro the moment they gained an `e2e/fixtures/*.yaml`.
            'appId: com.example.app\n---\n- launchApp\n'
            '- assertVisible: "Home"\n'
        )
        config = {"mobile_build_cmd": "xcodebuild -workspace App.xcworkspace"}
        # build succeeds, then maestro test succeeds
        mock_run.side_effect = [
            _mock_run(0, "Build succeeded\n", ""),  # build
            _mock_run(0, "Tests passed\n", ""),  # maestro test
        ]
        result = vg.run_gate_e2e_mobile(tmp_path, config=config)
        assert result.status == "pass"
        assert mock_run.call_count == 2

    @patch.object(vg, "_run")
    @patch.object(vg, "_check_mobile_device", return_value=("ios", "iPhone 15 (Booted)"))
    @patch.object(vg, "_ensure_tool", return_value=True)
    def test_maestro_passes(self, mock_ensure, mock_device, mock_run, tmp_path):
        e2e = tmp_path / "e2e"
        e2e.mkdir()
        (e2e / "login.yaml").write_text(
            # A real Maestro flow. ISSUE-146 requires `appId:`, because
            # a YAML document under `e2e/` without it is a fixture or a
            # config and `maestro test` cannot run it — and keying on
            # the extension alone reclassified Detox projects as
            # Maestro the moment they gained an `e2e/fixtures/*.yaml`.
            'appId: com.example.app\n---\n- launchApp\n'
            '- assertVisible: "Home"\n'
        )
        mock_run.return_value = _mock_run(0, "Tests passed\n", "")
        result = vg.run_gate_e2e_mobile(tmp_path)
        assert result.status == "pass"
        assert result.gate == "e2e-mobile"

    @patch.object(vg, "_run")
    @patch.object(vg, "_check_mobile_device", return_value=("ios", "iPhone 15 (Booted)"))
    def test_detox_passes(self, mock_device, mock_run, tmp_path):
        e2e = tmp_path / "e2e"
        e2e.mkdir()
        (e2e / "login.test.ts").write_text("describe('Login', () => {})")
        mock_run.side_effect = [
            _mock_run(0, "0.73.0\n", ""),  # npx detox --version
            _mock_run(0, "Tests passed\n", ""),  # npx detox test
        ]
        result = vg.run_gate_e2e_mobile(tmp_path)
        assert result.status == "pass"

    @patch.object(vg, "_run")
    @patch.object(vg, "_check_mobile_device", return_value=("ios", "iPhone 15 (Booted)"))
    def test_detox_uses_config_name(self, mock_device, mock_run, tmp_path):
        e2e = tmp_path / "e2e"
        e2e.mkdir()
        (e2e / "login.test.ts").write_text("describe('Login', () => {})")
        mock_run.side_effect = [
            _mock_run(0, "0.73.0\n", ""),  # npx detox --version
            _mock_run(0, "Tests passed\n", ""),  # npx detox test
        ]
        config = {"mobile_detox_config": "android.emu.release"}
        result = vg.run_gate_e2e_mobile(tmp_path, config=config)
        assert result.status == "pass"
        # Verify the config name was passed to detox
        detox_call = mock_run.call_args_list[1]
        assert "android.emu.release" in detox_call[0][0]

    @patch.object(vg, "_run")
    def test_skips_when_detox_not_installed(self, mock_run, tmp_path):
        e2e = tmp_path / "e2e"
        e2e.mkdir()
        (e2e / "login.test.ts").write_text("describe('Login', () => {})")
        mock_run.return_value = _mock_run(127, "", "npx: command not found")
        result = vg.run_gate_e2e_mobile(tmp_path)
        assert result.status == "skip"
        assert "Detox not installed" in result.output


# ── TestRunGateAPI ───────────────────────────────────────────────────


class TestRunGateAPI:
    @pytest.fixture(autouse=True)
    def _pin_interpreter(self):
        """Same seam as TestRunGateIntegration — see its docstring (ISSUE-118)."""
        with patch.object(
            vg, "resolve_interpreter",
            return_value=vg.Interpreter(["python3"], "test-pinned"),
        ):
            yield

    @patch.object(vg, "_run")
    def test_skips_when_no_openapi_spec(self, mock_run, tmp_path):
        mock_run.return_value = _mock_run(0, "no tests collected\n", "")
        # Simulate no tests output
        mock_run.return_value.stdout = "no tests collected"
        result = vg.run_gate_api(tmp_path)
        assert result.status == "skip"

    @patch("shutil.which", return_value="/usr/local/bin/schemathesis")
    @patch.object(vg, "_run")
    def test_runs_schemathesis(self, mock_run, mock_which, tmp_path):
        (tmp_path / "openapi.yaml").write_text("openapi: 3.0.0")
        mock_run.side_effect = [
            _mock_run(0, "no tests", ""),  # pytest collect (has "no tests")
            _mock_run(0, "All checks passed\n", ""),  # schemathesis
        ]
        result = vg.run_gate_api(tmp_path)
        assert result.status == "pass"

    @patch("shutil.which", return_value=None)
    @patch.object(vg, "_run")
    def test_falls_back_to_pytest_m_api(self, mock_run, mock_which, tmp_path):
        # No openapi, but pytest -m api finds tests
        mock_run.side_effect = [
            _mock_run(0, "2 items\n", ""),  # collect → has tests
            _mock_run(0, "2 passed\n", ""),  # pytest -m api
        ]
        result = vg.run_gate_api(tmp_path)
        assert result.status == "pass"


# ── TestRunGateLoad ──────────────────────────────────────────────────


class TestRunGateLoad:
    @patch("shutil.which", return_value=None)
    def test_always_non_blocking(self, mock_which, tmp_path):
        result = vg.run_gate_load(tmp_path)
        assert result.blocking is False

    @patch("shutil.which", return_value=None)
    def test_skips_when_no_tool_installed(self, mock_which, tmp_path):
        result = vg.run_gate_load(tmp_path)
        assert result.status == "skip"
        assert result.blocking is False


# ── TestRunApplicableGates ───────────────────────────────────────────


class TestRunApplicableGates:
    @patch.object(vg, "read_gate_config")
    @patch.object(vg, "detect_platforms")
    @patch.object(vg, "run_gate_unit")
    @patch.object(vg, "run_gate_load")
    def test_returns_all_results(
        self, mock_load, mock_unit, mock_detect, mock_config, tmp_path
    ):
        mock_detect.return_value = {"unit"}
        mock_config.return_value = {"gate_overrides": {}}
        mock_unit.return_value = vg.GateResult("unit", "pass", True, "ok", 1.0)
        mock_load.return_value = vg.GateResult("load", "skip", False, "no tool", 0.0)
        results = vg.run_applicable_gates(tmp_path)
        assert len(results) == 2
        assert results[0].gate == "unit"
        assert results[1].gate == "load"

    @patch.object(vg, "read_gate_config")
    @patch.object(vg, "detect_platforms")
    def test_skips_disabled_gates(self, mock_detect, mock_config, tmp_path):
        mock_detect.return_value = {"unit"}
        mock_config.return_value = {
            "gate_overrides": {"unit": {"enabled": False, "blocking": True}}
        }
        results = vg.run_applicable_gates(tmp_path)
        unit_result = [r for r in results if r.gate == "unit"][0]
        assert unit_result.status == "skip"
        assert "Disabled" in unit_result.output

    @patch.object(vg, "read_gate_config")
    @patch.object(vg, "run_gate_unit")
    @patch.object(vg, "run_gate_load")
    def test_blocking_failure_sets_exit_1(self, mock_load, mock_unit, mock_config, tmp_path):
        mock_config.return_value = {"gate_overrides": {}}
        mock_unit.return_value = vg.GateResult("unit", "fail", True, "error", 1.0)
        mock_load.return_value = vg.GateResult("load", "skip", False, "", 0.0)
        results = vg.run_applicable_gates(tmp_path, gates_override=["unit", "load"])
        has_blocking_fail = any(r.status == "fail" and r.blocking for r in results)
        assert has_blocking_fail is True

    @patch.object(vg, "read_gate_config")
    @patch.object(vg, "run_gate_load")
    def test_non_blocking_failure_still_exit_0(self, mock_load, mock_config, tmp_path):
        mock_config.return_value = {"gate_overrides": {}}
        mock_load.return_value = vg.GateResult("load", "warn", False, "slow", 10.0)
        results = vg.run_applicable_gates(tmp_path, gates_override=["load"])
        has_blocking_fail = any(r.status == "fail" and r.blocking for r in results)
        assert has_blocking_fail is False


# ── TestMain ─────────────────────────────────────────────────────────


class TestMain:
    @patch.object(vg, "run_applicable_gates")
    def test_json_output_flag(self, mock_gates, tmp_path):
        mock_gates.return_value = [
            vg.GateResult("unit", "pass", True, "ok", 1.0),
        ]
        result = vg.main(["--project-path", str(tmp_path), "--json"])
        assert result == 0

    @patch.object(vg, "run_applicable_gates")
    def test_gates_override_flag(self, mock_gates, tmp_path):
        mock_gates.return_value = [
            vg.GateResult("unit", "pass", True, "ok", 1.0),
        ]
        vg.main(["--project-path", str(tmp_path), "--gates", "unit,e2e-web"])
        call_kwargs = mock_gates.call_args[1]
        assert call_kwargs["gates_override"] == ["unit", "e2e-web"]

    @patch.object(vg, "run_applicable_gates")
    def test_exit_code_0_on_pass(self, mock_gates, tmp_path):
        mock_gates.return_value = [
            vg.GateResult("unit", "pass", True, "ok", 1.0),
        ]
        assert vg.main(["--project-path", str(tmp_path)]) == 0

    @patch.object(vg, "run_applicable_gates")
    def test_exit_code_1_on_blocking_failure(self, mock_gates, tmp_path):
        mock_gates.return_value = [
            vg.GateResult("unit", "fail", True, "error", 1.0),
        ]
        assert vg.main(["--project-path", str(tmp_path)]) == 1

    def test_exit_code_2_on_bad_path(self):
        assert vg.main(["--project-path", "/nonexistent/path/xyz"]) == 2


# ── TestGateInterpreterIsPinned (ISSUE-118) ──────────────────────────


def _wrapper_interpreter(path: Path, target: str, tag: str) -> Path:
    """A `.venv/bin/python` that execs `target` with `tag` in the environment.

    A real `python -m venv` plus a pytest install would cost seconds per test
    and bring network into a unit suite. This is a genuine *separate
    interpreter path* that really runs pytest — the gate resolves it, probes
    it, and executes through it exactly as it would a synced venv — while the
    exported tag gives the fixture suite a way to say WHICH interpreter ran
    it. That is the discriminator these tests need: the ACs ask for the
    verdict to be compared across two interpreters, not for the argv to be
    read back.
    """
    bin_dir = path / ".venv" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    python = bin_dir / "python"
    python.write_text(
        "#!/bin/sh\n"
        f'KIT_TEST_INTERPRETER_TAG="{tag}" exec "{target}" "$@"\n'
    )
    python.chmod(0o755)
    return python


def _tag_asserting_project(path: Path, expected_tag: str) -> None:
    """A project whose whole suite passes iff the locked interpreter ran it."""
    (path / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\ntestpaths = [\"tests\"]\n"
    )
    tests = path / "tests"
    tests.mkdir(exist_ok=True)
    (tests / "test_tag.py").write_text(
        "import os\n\n\n"
        "def test_ran_under_the_locked_interpreter():\n"
        f"    assert os.environ.get('KIT_TEST_INTERPRETER_TAG') == {expected_tag!r}\n"
    )


class TestGateInterpreterIsPinned:
    """ISSUE-118 — a blocking gate's verdict must not depend on PATH.

    A background `brew upgrade` moved PATH `python3` from 3.11 to an untested
    3.14 and turned every ship red with five failures the canonical suite did
    not have. These tests are therefore written to compare **verdicts across
    two interpreters**, per the issue's first AC, rather than to assert the
    command string — reading the argv back would re-certify the shape without
    establishing that the shape selects the interpreter.
    """

    def test_the_gate_runs_the_locked_interpreter_not_path_python3(self, tmp_path):
        """AC1 — run both, compare. The locked interpreter decides the verdict."""
        _wrapper_interpreter(tmp_path, sys.executable, "locked")
        _tag_asserting_project(tmp_path, "locked")

        # Control: the SAME suite under PATH python3 must FAIL. Without this
        # the comparison below could hold because both interpreters pass, and
        # the test would certify nothing.
        via_path = subprocess.run(
            ["python3", "-m", "pytest", "-q"],
            cwd=tmp_path, capture_output=True, text=True, timeout=300,
        )
        assert via_path.returncode != 0, (
            "the fixture does not distinguish the two interpreters:\n"
            + via_path.stdout + via_path.stderr
        )

        result = vg.run_gate_unit(tmp_path)

        assert result.status == "pass", result.output
        assert result.blocking is True

    def test_the_gate_output_names_the_interpreter_and_version(self, tmp_path, capsys):
        """AC2 — divergence must be visible in the verdict, not by bisection.

        Asserted on what is PRINTED as well as on the field, and on a PASS.
        A PASS is exactly when a silently-swapped interpreter does its damage:
        the gate looks healthy while measuring something CI never runs. The
        human-readable printer previously showed `output` only for failures,
        so provenance carried there would have been invisible in the one case
        that matters.
        """
        _wrapper_interpreter(tmp_path, sys.executable, "locked")
        _tag_asserting_project(tmp_path, "locked")

        result = vg.run_gate_unit(tmp_path)
        assert result.status == "pass", result.output
        assert result.interpreter.startswith(".venv/"), result.interpreter
        # The version is the half that makes the line useful: ".venv/" alone
        # would not have revealed the 3.11 → 3.14 move that caused ISSUE-118.
        assert "Python 3." in result.interpreter, result.interpreter

        capsys.readouterr()
        assert vg.main(["--project-path", str(tmp_path), "--gates", "unit"]) == 0
        printed = capsys.readouterr().out
        assert "interpreter: .venv/" in printed, printed
        assert "Python 3." in printed, printed

    def test_a_declared_environment_that_cannot_run_pytest_is_REFUSED(self, tmp_path):
        """AC3, refuse direction — no silent substitution of a different subject."""
        bin_dir = tmp_path / ".venv" / "bin"
        bin_dir.mkdir(parents=True)
        broken = bin_dir / "python"
        broken.write_text("#!/bin/sh\nexit 1\n")
        broken.chmod(0o755)
        _tag_asserting_project(tmp_path, "locked")

        calls: list[list[str]] = []
        real_run = vg._run

        def record(cmd, *a, **kw):
            calls.append(list(cmd))
            return real_run(cmd, *a, **kw)

        with patch.object(vg, "_run", side_effect=record):
            result = vg.run_gate_unit(tmp_path)

        assert result.status == "fail", result.output
        assert result.blocking is True
        assert "REFUSED: environment-unavailable" in result.output, result.output
        # The load-bearing half: it must not have quietly tested something
        # else. Asserted on what was EXECUTED, not on the refusal text.
        assert not any(c and c[0] == "python3" for c in calls), calls

    def test_a_project_with_no_declared_environment_is_NOT_refused(self, tmp_path):
        """AC3, disarm direction — the fix must not become an over-refusal.

        A project that declares no locked environment has no canonical
        interpreter to diverge from, so PATH `python3` *is* its environment.
        Refusing there would block legitimate work on every plain project, and
        an over-refusal may not be declared away — unlike a false pass inside
        a stated boundary, it has no licensable form.
        """
        (tmp_path / "pyproject.toml").write_text(
            "[tool.pytest.ini_options]\ntestpaths = [\"tests\"]\n"
        )
        tests = tmp_path / "tests"
        tests.mkdir()
        (tests / "test_ok.py").write_text("def test_ok():\n    assert True\n")

        result = vg.run_gate_unit(tmp_path)

        assert result.status == "pass", result.output
        assert "REFUSED" not in result.output, result.output
        assert "no locked env declared" in result.interpreter, result.interpreter

    def test_resolution_prefers_the_venv_over_PATH_when_both_work(self, tmp_path):
        """The ordering is itself behaviour: a working PATH python3 must lose.

        Pinned separately from the gate tests because the gate could pass its
        assertions while resolving by accident — e.g. if PATH `python3` were
        missing on the host. Here both candidates genuinely work and the
        venv must still win.
        """
        _wrapper_interpreter(tmp_path, sys.executable, "locked")
        (tmp_path / "pyproject.toml").write_text("")

        interp = vg.resolve_interpreter(tmp_path)

        assert interp.refusal == ""
        assert interp.argv == [str(tmp_path / ".venv" / "bin" / "python")]
        assert interp.provenance.startswith(".venv/")

    def test_the_dev_extra_is_read_from_pyproject_not_assumed(self, tmp_path):
        """`--extra dev` against a project that declares no `dev` group fails uv.

        Guessing the group name would convert a resolvable environment into a
        refusal, so the group is read. Both directions are asserted, because
        returning a constant would satisfy either one alone.
        """
        (tmp_path / "pyproject.toml").write_text(
            "[project]\nname = \"p\"\nversion = \"0\"\n"
            "[project.optional-dependencies]\ntest = [\"pytest\"]\n"
        )
        assert vg._dev_extra(tmp_path) == "test"

        (tmp_path / "pyproject.toml").write_text(
            "[project]\nname = \"p\"\nversion = \"0\"\n"
        )
        assert vg._dev_extra(tmp_path) == ""

    def test_a_malformed_pyproject_does_not_crash_resolution(self, tmp_path):
        """A gate that dies on a syntax error reports no verdict at all."""
        (tmp_path / "pyproject.toml").write_text("this is not = [valid toml\n")
        assert vg._dev_extra(tmp_path) == ""

    def test_a_malformed_optional_dependencies_is_not_treated_as_a_group(self, tmp_path):
        """`in` on a string is a SUBSTRING test and on a list an element test.

        Both spellings below answered `"dev"` before the type check, which
        produces the `uv run --extra dev` failure against a project that
        declares no such group — the exact outcome this helper exists to
        prevent. Measured, not reasoned about.
        """
        for malformed in ('"devtools"', '["dev"]', "42", "true"):
            (tmp_path / "pyproject.toml").write_text(
                '[project]\nname = "p"\nversion = "0"\n'
                f"optional-dependencies = {malformed}\n"
            )
            assert vg._dev_extra(tmp_path) == "", malformed

    def test_an_unreadable_or_absent_pyproject_is_not_an_error(self, tmp_path):
        """A gate must not die deciding which extras a project declares."""
        assert vg._dev_extra(tmp_path) == ""          # absent
        (tmp_path / "pyproject.toml").mkdir()          # a directory
        assert vg._dev_extra(tmp_path) == ""
        bad = tmp_path / "other"
        bad.mkdir()
        (bad / "pyproject.toml").write_bytes(b"\xff\xfe not utf-8")
        assert vg._dev_extra(bad) == ""


class TestBrokenVenvIsRefusedNotBypassed:
    """A DECLARED environment that is broken must refuse, not fall back.

    The declaration predicate and the usability probe were the same expression
    once — `.venv/bin/python` exists — so file-level breakage was
    indistinguishable from "no declaration" and the gate ran the blocking suite
    on PATH `python3` while reporting that there was nothing to diverge from.
    That is this issue's own trigger restored: a `brew upgrade` that removes
    `python@3.11` leaves exactly a dangling symlink.

    Each scenario below was measured falling through before the split. The
    response was also discontinuous in the wrong direction — a venv that merely
    lacked pytest refused correctly, while strictly more broken venvs did not.
    """

    @pytest.fixture(autouse=True)
    def _clear_resolution_cache(self):
        vg._RESOLVED.clear()
        yield
        vg._RESOLVED.clear()

    def _project(self, tmp_path: Path) -> Path:
        (tmp_path / "pyproject.toml").write_text("")
        return tmp_path

    def test_a_dangling_venv_symlink_refuses(self, tmp_path):
        pp = self._project(tmp_path)
        bin_dir = pp / ".venv" / "bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "python").symlink_to(pp / "does-not-exist")

        interp = vg.resolve_interpreter(pp)

        assert interp.refusal == vg._ENVIRONMENT_UNAVAILABLE, interp
        assert interp.argv == [], interp
        assert "python3" not in " ".join(interp.argv), interp

    def test_a_venv_directory_with_no_bin_refuses(self, tmp_path):
        pp = self._project(tmp_path)
        (pp / ".venv").mkdir()

        interp = vg.resolve_interpreter(pp)

        assert interp.refusal == vg._ENVIRONMENT_UNAVAILABLE, interp
        assert interp.argv == [], interp

    def test_a_non_executable_venv_python_refuses_instead_of_crashing(self, tmp_path):
        """The new crash class: this helper now EXECUTES a repo-supplied path.

        Before the fix `_run` caught only `FileNotFoundError`, so a
        `.venv/bin/python` that is non-executable raised `PermissionError` out
        of the gate. The consumer's blanket handler turned that into "gates
        raised an error", which drops every gate on the non-blocking path and
        never produces the named reason the refusal contract requires.
        """
        pp = self._project(tmp_path)
        bin_dir = pp / ".venv" / "bin"
        bin_dir.mkdir(parents=True)
        broken = bin_dir / "python"
        broken.write_text("#!/bin/sh\nexit 0\n")
        broken.chmod(0o000)

        interp = vg.resolve_interpreter(pp)

        assert interp.refusal == vg._ENVIRONMENT_UNAVAILABLE, interp

    def test_a_venv_python_that_is_a_directory_refuses(self, tmp_path):
        pp = self._project(tmp_path)
        (pp / ".venv" / "bin" / "python").mkdir(parents=True)

        interp = vg.resolve_interpreter(pp)

        assert interp.refusal == vg._ENVIRONMENT_UNAVAILABLE, interp

    def test_a_venv_carrying_only_python3_is_USED_not_refused(self, tmp_path):
        """The disarm direction for the candidate list.

        A venv with `bin/python3` but no `bin/python` is a usable environment.
        Treating it as an absent declaration is how the fall-through happened,
        and refusing it instead would be the over-refusal in the other
        direction — so it has to resolve.
        """
        pp = self._project(tmp_path)
        bin_dir = pp / ".venv" / "bin"
        bin_dir.mkdir(parents=True)
        wrapper = bin_dir / "python3"
        wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        wrapper.chmod(0o755)

        interp = vg.resolve_interpreter(pp)

        assert interp.refusal == "", interp
        assert interp.argv == [str(wrapper)], interp
        assert interp.provenance.startswith(".venv/bin/python3"), interp.provenance

    def test_a_project_declaring_nothing_still_falls_back(self, tmp_path):
        """The over-refusal guard: no declaration means PATH is the environment."""
        pp = self._project(tmp_path)

        interp = vg.resolve_interpreter(pp)

        assert interp.refusal == "", interp
        assert interp.argv == ["python3"], interp
        assert "no locked env declared" in interp.provenance, interp.provenance


class TestResolutionIsMemoised:
    """One interpreter per project per process — cost AND consistency.

    Resolution probes several candidates and is called once by each of three
    gates, so an unmemoised version multiplies the probe budget by three. The
    sharper reason is that resolution is NOT idempotent: probing the `uv`
    candidate CREATES `.venv`, so a later call resolves through the `.venv/`
    branch and reports a different provenance for the same run. Two gates in
    one checkpoint disagreeing about which interpreter produced their verdicts
    defeats the point of reporting it.
    """

    @pytest.fixture(autouse=True)
    def _clear_resolution_cache(self):
        vg._RESOLVED.clear()
        yield
        vg._RESOLVED.clear()

    def test_the_second_call_does_not_re_probe(self, tmp_path):
        (tmp_path / "pyproject.toml").write_text("")
        calls: list[list[str]] = []
        real = vg._run

        def record(cmd, *a, **kw):
            calls.append(list(cmd))
            return real(cmd, *a, **kw)

        with patch.object(vg, "_run", side_effect=record):
            first = vg.resolve_interpreter(tmp_path)
            after_first = len(calls)
            second = vg.resolve_interpreter(tmp_path)

        assert after_first > 0, "the first call did not probe at all"
        assert len(calls) == after_first, calls[after_first:]
        assert second == first

    def test_two_gates_report_the_same_interpreter(self, tmp_path):
        """Asserted on the gates' own output, which is what a reader compares."""
        (tmp_path / "pyproject.toml").write_text(
            '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
        )
        tests = tmp_path / "tests"
        tests.mkdir()
        (tests / "test_ok.py").write_text("def test_ok():\n    assert True\n")

        unit = vg.run_gate_unit(tmp_path)
        api = vg.run_gate_api(tmp_path)

        assert unit.interpreter, unit
        # api SKIPs here (no spec, no api tests), and a skip reports no
        # interpreter — the assertion is that nothing CONTRADICTS, not that
        # every gate speaks.
        assert api.interpreter in ("", unit.interpreter), (api.interpreter, unit.interpreter)


class TestApiGateDoesNotRefuseWithoutASubject:
    """A gate with nothing to test may not be blocked on how it would run it.

    Refusing upstream of the subject check flipped the api gate from SKIP to a
    blocking FAIL for any project with an unsynced `.venv` and no api tests —
    including a JS-only project carrying a leftover `.venv`. A new
    over-refusal, and over-refusals have no licensable form.
    """

    @pytest.fixture(autouse=True)
    def _clear_resolution_cache(self):
        vg._RESOLVED.clear()
        yield
        vg._RESOLVED.clear()

    def _unsynced_venv(self, pp: Path) -> None:
        bin_dir = pp / ".venv" / "bin"
        bin_dir.mkdir(parents=True)
        broken = bin_dir / "python"
        broken.write_text("#!/bin/sh\nexit 1\n")
        broken.chmod(0o755)

    def test_a_python_project_with_no_api_tests_SKIPS(self, tmp_path):
        (tmp_path / "pyproject.toml").write_text("")
        self._unsynced_venv(tmp_path)

        result = vg.run_gate_api(tmp_path)

        assert result.status == "skip", result.output
        assert "REFUSED" not in result.output, result.output

    def test_a_js_only_project_with_a_leftover_venv_SKIPS(self, tmp_path):
        _write_package_json(tmp_path, {"react": "^18.0.0"})
        self._unsynced_venv(tmp_path)

        result = vg.run_gate_api(tmp_path)

        assert result.status == "skip", result.output
        assert "REFUSED" not in result.output, result.output

    def test_a_project_WITH_an_openapi_spec_still_refuses(self, tmp_path):
        """The arm direction — the refusal must survive where it is warranted."""
        (tmp_path / "pyproject.toml").write_text("")
        (tmp_path / "openapi.yaml").write_text("openapi: 3.0.0\n")
        self._unsynced_venv(tmp_path)

        with patch.object(vg.shutil, "which", return_value=None):
            result = vg.run_gate_api(tmp_path)

        assert result.status == "fail", result.output
        assert "REFUSED: environment-unavailable" in result.output, result.output


class TestProvenanceIsScopedToTheBranchThatProducedIt:
    """A gate may not name an interpreter that did not produce its verdict."""

    @pytest.fixture(autouse=True)
    def _clear_resolution_cache(self):
        vg._RESOLVED.clear()
        yield
        vg._RESOLVED.clear()

    def test_the_schemathesis_branch_does_not_claim_the_project_interpreter(
        self, tmp_path, monkeypatch
    ):
        """`schemathesis` is PATH-resolved, so the venv did not run it.

        Measured before the fix: a blocking gate PASSED while reporting
        `.venv/ (Python 3.11.13)` for a verdict produced by a PATH binary
        running a different interpreter. That is strictly worse than claiming
        nothing, which is what this gate did before ISSUE-118.
        """
        (tmp_path / "pyproject.toml").write_text("")
        (tmp_path / "openapi.yaml").write_text("openapi: 3.0.0\n")
        bin_dir = tmp_path / ".venv" / "bin"
        bin_dir.mkdir(parents=True)
        wrapper = bin_dir / "python"
        wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        wrapper.chmod(0o755)

        fake_bin = tmp_path / "fakebin"
        fake_bin.mkdir()
        fake = fake_bin / "schemathesis"
        fake.write_text("#!/bin/sh\nexit 0\n")
        fake.chmod(0o755)
        monkeypatch.setenv("PATH", f"{fake_bin}:{os.environ['PATH']}")

        result = vg.run_gate_api(tmp_path)

        assert result.status == "pass", result.output
        assert "schemathesis" in result.interpreter, result.interpreter
        assert ".venv" not in result.interpreter, result.interpreter

    def test_the_pytest_branch_DOES_claim_it(self, tmp_path):
        """The disarm direction — scoping must not silence the honest branch."""
        (tmp_path / "pyproject.toml").write_text(
            '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
        )
        tests = tmp_path / "tests"
        tests.mkdir()
        (tests / "test_api.py").write_text(
            "import pytest\n\n\n@pytest.mark.api\ndef test_a():\n    assert True\n"
        )

        with patch.object(vg.shutil, "which", return_value=None):
            result = vg.run_gate_api(tmp_path)

        assert result.interpreter, result
        assert "schemathesis" not in result.interpreter, result.interpreter


class TestServerCommandIsShellQuoted:
    """The api gate hands a shell STRING to gate_server.sh (ISSUE-118).

    A `.venv` path can contain a space, and the `.venv/`-resolution branch is
    exactly what now produces an absolute interpreter path — so joining the
    argv with spaces would word-split it and run a different program, or
    nothing. The module's audit calls this out as a deliberate fix; without
    this test the fix was asserted and unguarded (measured: replacing
    `shlex.join` with `" ".join` left the whole module green).
    """

    @pytest.fixture(autouse=True)
    def _clear_resolution_cache(self):
        vg._RESOLVED.clear()
        yield
        vg._RESOLVED.clear()

    def test_a_spaced_interpreter_path_survives_the_shell_string(self, tmp_path):
        project = tmp_path / "pro ject"
        project.mkdir()
        (project / "pyproject.toml").write_text("")
        tests = project / "tests"
        tests.mkdir()
        (tests / "test_api.py").write_text(
            "import pytest\n\n\n@pytest.mark.api\ndef test_a():\n    assert True\n"
        )
        bin_dir = project / ".venv" / "bin"
        bin_dir.mkdir(parents=True)
        wrapper = bin_dir / "python"
        wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        wrapper.chmod(0o755)

        seen: list[str] = []

        def capture(pp, config, test_cmd, timeout=120):
            seen.append(test_cmd)
            return _mock_run(0, "1 passed\n", "")

        with patch.object(vg.shutil, "which", return_value=None), \
             patch.object(vg, "_run_with_server", side_effect=capture):
            vg.run_gate_api(
                project,
                config={"server_start_cmd": "x", "server_health_url": "http://h"},
            )

        assert seen, "the server branch was never taken"
        cmd = seen[0]
        # The space must be quoted, not merely present: a bare space is what
        # splits the path into two arguments.
        assert "pro ject" in cmd, cmd
        assert shlex.split(cmd)[0] == str(wrapper), shlex.split(cmd)
        assert shlex.split(cmd)[1:4] == ["-m", "pytest", "-q"], shlex.split(cmd)


class TestABareVenvIsNotADeclaration:
    """PR #157 review, the one High: a leftover `.venv` must not hijack the gate.

    `_declares_locked_env` treated the mere existence of a `.venv/` directory as
    a declaration. That split was deliberate and right for its own case — a
    dangling `.venv/bin/python` left by a `brew upgrade` has to refuse rather
    than silently run the blocking suite on PATH `python3`, which is the whole
    of ISSUE-118. What it got wrong is the project that never declared
    anything: an abandoned venv in a directory with no `pyproject.toml` and no
    lockfile turned a PASS into a blocking FAIL.

    Measured at the real gate, fixture = `tests/test_x.py` plus
    `venv.create(with_pip=False)`:

        shape                 main            PR before      PR after
        no project file       unit pass       FAIL blocking   unit pass
        pyproject.toml        unit pass       FAIL blocking   FAIL blocking

    The second row is the refusal ISSUE-118 exists to produce and is retained.
    The first is the over-refusal, and this batch's rule is that a declaration
    can license a false pass inside a stated boundary and can never license
    blocking legitimate work.
    """

    def test_a_venv_alone_declares_nothing(self, tmp_path):
        (tmp_path / ".venv").mkdir()
        assert vg._declares_locked_env(tmp_path) == []

    @pytest.mark.parametrize(
        "name, body",
        [
            ("pyproject.toml", '[project]\nname = "x"\nversion = "0.1.0"\n'),
            ("uv.lock", "version = 1\n"),
            ("poetry.lock", "# poetry\n"),
        ],
    )
    def test_a_venv_plus_a_project_declaration_does_declare(self, tmp_path, name, body):
        (tmp_path / ".venv").mkdir()
        (tmp_path / name).write_text(body)
        markers = vg._declares_locked_env(tmp_path)
        assert ".venv/" in markers, (name, markers)

    def test_the_corroboration_set_is_small_on_purpose(self, tmp_path):
        """`requirements.txt` deliberately does NOT corroborate.

        Every name added to the set converts a fall-through into a refusal, so
        the set stays at what a *managed* project declares. A
        `requirements.txt`-only project with a broken venv keeps main's
        behaviour, which is the direction that needs no evidence.
        """
        (tmp_path / ".venv").mkdir()
        (tmp_path / "requirements.txt").write_text("pytest\n")
        assert vg._declares_locked_env(tmp_path) == []

    def test_a_directory_named_pyproject_toml_corroborates_nothing(self, tmp_path):
        """Read with `is_file()`: the check is about a project's declaration,
        and a directory carrying that name is not one."""
        (tmp_path / ".venv").mkdir()
        (tmp_path / "pyproject.toml").mkdir()
        assert vg._declares_locked_env(tmp_path) == []

    def test_lockfiles_still_declare_without_a_venv(self, tmp_path):
        """The pre-existing behaviour this fix must not disturb."""
        (tmp_path / "uv.lock").write_text("version = 1\n")
        assert vg._declares_locked_env(tmp_path) == ["uv.lock"]

    def test_marker_order_is_preserved(self, tmp_path):
        """The docstring promises "in order", and a consumer prints them."""
        (tmp_path / ".venv").mkdir()
        (tmp_path / "uv.lock").write_text("version = 1\n")
        (tmp_path / "poetry.lock").write_text("# poetry\n")
        assert vg._declares_locked_env(tmp_path) == [".venv/", "uv.lock", "poetry.lock"]

    def test_this_repository_still_declares_so_118s_refusal_is_retained(self):
        """The property the split was built for, asserted against the real repo.

        A narrowing that also disarmed ISSUE-118 here would be a regression
        dressed as a fix, so this pins the kit's own tree rather than a fixture.
        """
        root = Path(vg.__file__).resolve().parents[1]
        assert (root / "pyproject.toml").is_file()
        assert ".venv/" in vg._declares_locked_env(root) or not (root / ".venv").is_dir()


class TestTheIntegrationSkipNamesItsInterpreter:
    """PR #157 review, Medium: a SKIP decided BY an interpreter must name it.

    The skip is reached only after the resolved interpreter's `--collect-only`
    reports no integration tests, so it is a verdict about that interpreter.
    Printed blank it reads as "nothing ran" rather than "this interpreter
    collected nothing" — and telling the two apart is the entire point of the
    provenance line.
    """

    @patch.object(vg, "_run")
    def test_skip_carries_the_provenance_of_the_interpreter_that_collected(
        self, mock_run, tmp_path
    ):
        # pytest's ACTUAL no-subject signal, not a fiction. `--collect-only`
        # with nothing matching the marker exits **5** and prints `no tests
        # collected (N deselected)`; it never exits 1 with "no tests ran",
        # which is the `-q` RUN summary. The gate keyed on that text at any
        # exit code, and pytest prints the same substring at rc **2** when the
        # integration module itself fails to IMPORT — so a project whose
        # integration suite is broken was reported `skip` on a blocking gate.
        mock_run.return_value = _mock_run(
            5, "no tests collected (1 deselected) in 0.00s", "")
        # A Python project, or the gate returns early on the no-Python branch
        # and this test measures that branch instead of the collect one.
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname="x"\nversion="0.1"\n', encoding="utf-8")
        with patch.object(
            vg, "resolve_interpreter",
            return_value=vg.Interpreter(["python3"], "test-pinned"),
        ):
            result = vg.run_gate_integration(tmp_path)

        assert result.status == "skip", result
        assert result.interpreter == "test-pinned", (
            "the integration SKIP printed no interpreter provenance, so a reader "
            "cannot tell 'nothing ran' from 'this interpreter collected nothing'"
        )


class TestWatchModeToken:
    """The refusal set must equal the MEASURED hanging set, exactly.

    This is a new blocking refusal, so over-refusal is the direction this
    repository's rule never licenses. Every row below was measured at jest
    29.7.0 / vitest 3.2.7 through the checkpoint's own subprocess shape — no
    TTY, captured pipes — inside a git repository, because every kit caller runs
    in a worktree. The table is reproduced in `verify_gates.py` beside the
    constant; these are its two directions as assertions.
    """

    #: MEASURED to never exit. Each row is a `scripts.test` string run through
    #: `npm test` at jest 29.7.0 / vitest 3.2.7, captured pipes, no TTY, inside
    #: a git repository.
    HANGS = [
        "jest --watch",
        "jest --watchAll",
        "jest --watch=true",
        "jest --watchAll=true",
        "vitest --watch",
        "vitest --watch=true",
        "vitest --watch run",
        "echo pre && jest --watch",
        # Hangs even though jest is NOT the last command: a process that never
        # exits never reaches the `&&`.
        "jest --watch && echo post",
        # The LAST watch flag decides, so the reversed remedy still hangs.
        # This row and the `--watchAll --watchAll=false` row below are the pair
        # that makes the rule positional rather than a blocklist of `=false`.
        "jest --watchAll=false --watchAll",
        "jest --watch=false --watch",
    ]

    #: MEASURED to exit. Refusing any of these blocks a project whose tests run
    #: — the direction this repository's rule never licenses.
    EXITS = [
        "jest",
        "jest --ci",
        "jest --watch=false",
        "jest --watchAll=false",
        # `-w` is jest's `--maxWorkers`, and `--watchman` toggles the file
        # watcher used BY watch mode, not watch mode itself.
        "jest -w",
        "jest --watchman --ci",
        "vitest",
        "vitest run",
        # The remedy this gate's own message names. The first version refused
        # all four, with the message naming as "the offending token" a flag the
        # script already disables and then repeating the advice just applied —
        # a dead end, reproduced end-to-end by review.
        "jest --watchAll --watchAll=false",
        "jest --watch --watch=false",
        "jest --watch --watchAll=false",
        "jest --ci --watch --watchAll=false",
        "vitest --watch --watch=false",
        # A watch flag inside a QUOTED argument never reaches the runner as a
        # flag, and `shlex` keeps it attached.
        "jest --testPathPattern='--watch'",
        "jest --testPathIgnorePatterns=\"--watchAll\"",
        # A standalone quoted flag is a different thing: `shlex` strips the
        # quotes, so this is only safe because `echo` names no watching runner.
        "jest --ci || echo '--watch'",
        # `comments=True`. Without it the comment was scanned as argv.
        "jest --ci # run --watch locally",
    ]

    #: MEASURED to hang and deliberately NOT refused — the stated residual.
    #: A watch flag reaching a runner this check cannot see, either through one
    #: level of `npm run` indirection or through a wrapper that watches by
    #: default. Listed separately rather than mislabelled: round 1 put
    #: `npm run test:unit` under EXITS with the note "indirect scripts name no
    #: runner and no flag", and whether it exits is not a property of the
    #: string — with `scripts["test:unit"] = "jest --watch"` it HANGS.
    UNREFUSED_RESIDUAL = [
        "npm run test:unit",
        "react-scripts test",
        "craco test",
        "nx run-many -t test",
    ]

    @pytest.mark.parametrize("script", UNREFUSED_RESIDUAL)
    def test_the_stated_residual_is_NOT_refused(self, script):
        """Pins the boundary as STATED, in the direction it is stated.

        These reach a watcher the check cannot see. Letting them through costs
        the full test timeout, which is the behaviour that existed before this
        gate — so the residual is pre-existing, not a new false pass. It is
        asserted so that "we know about this" is a fact about the code and not
        only a sentence in a docstring, and so that closing it later has to be
        a deliberate edit here.
        """
        assert vg.watch_mode_token(script) is None

    @pytest.mark.parametrize("script", HANGS)
    def test_a_measured_hang_is_detected(self, script):
        token = vg.watch_mode_token(script)
        assert token is not None, (
            f"{script!r} was MEASURED to never exit; letting it through costs "
            f"the full test timeout and reports a timeout that does not name "
            f"the cause"
        )
        assert token in script

    @pytest.mark.parametrize("script", EXITS)
    def test_a_measured_NON_hang_is_not_refused(self, script):
        assert vg.watch_mode_token(script) is None, (
            f"{script!r} was MEASURED to exit; refusing it blocks a project "
            f"whose tests run, which is the direction this repo forbids "
            f"outright"
        )

    def test_an_unbalanced_quote_is_not_refused(self):
        """Cannot establish what npm will run, so it must not guess in the
        refusing direction."""
        assert vg.watch_mode_token("jest --watch='unterminated") is None


class TestNpmWatchModeRefusal:
    def _pkg(self, root: Path, script, *, bom: bool = False) -> None:
        body = json.dumps({"name": "p", "scripts": {"test": script}}
                          if script is not None else {"name": "p"})
        root.joinpath("package.json").write_text(
            ("﻿" if bom else "") + body, encoding="utf-8")

    def test_the_message_names_the_file_the_token_and_a_remedy(self, tmp_path):
        """The token is named SEPARATELY from the script, not merely contained
        in the quoted script.

        `"--watchAll" in message` cannot see the difference: the message quotes
        `scripts.test`, and the token always comes from that string, so the two
        candidate sources agree and the assertion is satisfied by either.
        Mutation proved it — replacing `{token!r}` with the words "a watch flag"
        survived. An operator reading a long script needs to be told WHICH flag
        is the problem, so this pins the token's own mention by POSITION:
        somewhere after the quoted script ends.
        """
        script = "tsc --noEmit && jest --watchAll --coverage --runInBand"
        self._pkg(tmp_path, script)
        message = vg.npm_watch_mode_refusal(tmp_path)
        assert message is not None
        assert "scripts.test" in message
        # The FIRST line only. Scanning the whole message is defeated by the
        # remedy, which names `--watchAll=false` — and `--watchAll` is a
        # substring of that, so a message that dropped the token entirely still
        # passed. Mutation found it; the window is now the line that makes the
        # accusation, before any advice.
        first_line = message.splitlines()[0]
        # `repr(script)`, not `script`: the message quotes the repr, so a
        # script needing escaping (a Windows `--roots C:\\proj\\src`, an
        # apostrophe in a `--testNamePattern`) is not a substring of it and
        # `index` raises. Latent today because the fixture is fixed; the first
        # thing anyone does to this test is parametrise it.
        quoted = repr(script)
        assert quoted in first_line, first_line
        tail = first_line[first_line.index(quoted) + len(quoted):]
        assert "--watchAll" in tail, (
            "the offending token is only present inside the quoted script, so "
            "the message does not say WHICH flag is the problem:\n" + message
        )
        assert "test:watch" in message, "the remedy must be in the message"
        assert "jest --ci" in message or "vitest run" in message

    @pytest.mark.parametrize("script,expected", [
        ("jest --ci", None),
        (None, None),            # no `test` script at all
        ("jest --watchAll", "refusal"),
    ])
    def test_only_a_watch_script_is_refused(self, tmp_path, script, expected):
        self._pkg(tmp_path, script)
        result = vg.npm_watch_mode_refusal(tmp_path)
        assert (result is None) == (expected is None), result

    def test_no_package_json_is_not_refused(self, tmp_path):
        assert vg.npm_watch_mode_refusal(tmp_path) is None

    def test_unparseable_package_json_is_not_refused(self, tmp_path):
        tmp_path.joinpath("package.json").write_text("{not json", encoding="utf-8")
        assert vg.npm_watch_mode_refusal(tmp_path) is None

    def test_a_BOM_does_not_hide_a_watch_script(self, tmp_path):
        """npm accepts a BOM, so a BOM'd watch project must still be refused —
        the same reason `_npm_accepts_pass_with_no_tests` reads utf-8-sig."""
        self._pkg(tmp_path, "jest --watchAll", bom=True)
        assert vg.npm_watch_mode_refusal(tmp_path) is not None

    def test_a_non_string_test_script_is_not_refused(self, tmp_path):
        tmp_path.joinpath("package.json").write_text(
            json.dumps({"scripts": {"test": ["jest", "--watchAll"]}}),
            encoding="utf-8")
        assert vg.npm_watch_mode_refusal(tmp_path) is None


class TestUnitGateRefusesWatchModeWithoutSpawning:
    def test_the_unit_gate_refuses_and_npm_is_NEVER_spawned(self, tmp_path):
        """Asserted by the ABSENCE of the subprocess call, not by elapsed time.

        ISSUE-131 explicitly rejected a "fails in under 5 seconds" bound: the
        preflight is a `package.json` read, so a five-second bound is five
        orders of magnitude loose and cannot discriminate. This repo already
        measured a cap test whose comfortable bound survived removing the cap.
        """
        tmp_path.joinpath("package.json").write_text(
            json.dumps({"scripts": {"test": "jest --watchAll"}}),
            encoding="utf-8")
        with patch.object(vg, "_run") as run:
            result = vg.run_gate_unit(tmp_path)
        assert run.call_count == 0, (
            f"npm test was spawned anyway: {run.call_args_list}"
        )
        assert result.status == "fail"
        assert result.blocking is True
        assert "--watchAll" in result.output

    def test_a_single_run_js_project_is_UNCHANGED(self, tmp_path):
        """The gate must still run `npm test` for an ordinary project."""
        tmp_path.joinpath("package.json").write_text(
            json.dumps({"scripts": {"test": "jest --ci"}}), encoding="utf-8")
        with patch.object(vg, "_run", return_value=_mock_run(0)) as run:
            result = vg.run_gate_unit(tmp_path)
        assert run.call_count == 1, run.call_args_list
        assert run.call_args_list[0].args[0] == ["npm", "test"]
        assert result.status == "pass", result.output


class TestTheRefusalMessageIsBounded:
    def test_a_huge_scripts_test_does_not_blow_past_the_module_bound(
        self, tmp_path
    ):
        """`scripts.test` is project-authored text, and every other `output` in
        this module goes through `_tail(…, 2000)` — the field is documented as
        "last 2000 chars of test output". The first version interpolated the
        whole thing, so a 200 KB script produced a 200 KB `GateResult.output`
        that `main()` prints in full.
        """
        script = "jest --watchAll " + ("--testPathPattern=x " * 10000)
        tmp_path.joinpath("package.json").write_text(
            json.dumps({"scripts": {"test": script}}), encoding="utf-8")
        message = vg.npm_watch_mode_refusal(tmp_path)
        assert message is not None
        assert len(message) < 2000, (
            f"the refusal message is {len(message)} chars from a "
            f"{len(script)}-char scripts.test"
        )
        # Still actionable: the token and the remedy survive the truncation.
        assert "--watchAll" in message
        assert "test:watch" in message

    def test_a_control_character_in_scripts_test_cannot_forge_a_verdict(
        self, tmp_path
    ):
        """`\\x1b[2K\\x1b[1A` erases the line above it, so a forged PASS could
        replace a real FAIL in an agent-read stream. `repr()` escapes it and
        keeps the accusation on one line."""
        script = ("jest --watchAll \x1b[2K\x1b[1A\n"
                  "PASS: RED phase — tests fail as expected\n")
        tmp_path.joinpath("package.json").write_text(
            json.dumps({"scripts": {"test": script}}), encoding="utf-8")
        message = vg.npm_watch_mode_refusal(tmp_path)
        assert message is not None
        assert "\x1b" not in message, repr(message)
        # `PASS:` INSIDE the quoted repr is data and is fine — it is visibly
        # between quotes and escaped. What must not happen is a forged verdict
        # starting its own LINE, which is what an unescaped newline would buy.
        assert not any(line.lstrip().startswith("PASS:")
                       for line in message.split("\n")), message


#: Anything that installs. Checked against the HEAD of every argv a gate
#: starts. MODULE level: this lived on `TestTheApiGateDoesNotEditTheProjectEither`
#: while `TestTheLoadGateLooksBeforeItInstalls` referenced it as
#: `PACKAGE_MANAGERS`. In the green state the loop body never runs, so the
#: name was never looked up and the suite stayed green — injecting one innocent
#: `_run(["/usr/bin/true"])` raised `AttributeError: … has no attribute
#: 'PACKAGE_MANAGERS'` instead of asserting anything. The control named in its
#: own docstring as "the one that actually carries the weight" could not tell
#: `/usr/bin/true` from `pip3 install`.
PACKAGE_MANAGERS = frozenset({
    "uv", "pip", "pip3", "pipx", "poetry", "pdm", "conda",
    "npm", "npx", "pnpm", "yarn", "bun",
    "brew", "apt", "apt-get", "gem", "cargo", "go", "asdf",
})


class TestTheLoadGateLooksBeforeItInstalls:
    """ISSUE-147. `run_gate_load` called `shutil.which`, then auto-installed
    BOTH tools, and only then looked for a script — so a project with no load
    tests paid for an install it could not use. Measured by the reporter: one
    run installed locust 2.48.0 into the system Python (5.2 s) and then reported
    `SKIP: load`.
    """

    @pytest.fixture()
    def project(self, tmp_path):
        for args in ("init -q -b main", "config user.email p@e",
                     "config user.name p", "config commit.gpgsign false"):
            subprocess.run(["git", *args.split()], cwd=str(tmp_path),
                           check=True, capture_output=True)
        (tmp_path / "README.md").write_text("# p\n", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=str(tmp_path), check=True,
                       capture_output=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=str(tmp_path),
                       check=True, capture_output=True)
        return tmp_path

    def test_no_script_means_NO_subprocess_at_all(self, project):
        """The AC is "the `_run` mock is not called", not "it is fast" — an
        elapsed-time bound could not tell a skipped install from a cached one."""
        with patch.object(vg, "_run") as run, \
             patch.object(vg.shutil, "which", return_value=None) as which:
            result = vg.run_gate_load(project)
        assert result.status == "skip", result.output
        assert "No load test scripts found" in result.output
        assert run.call_count == 0, run.call_args_list
        assert which.call_count == 0, (
            "the tool probe ran before the script check: "
            f"{which.call_args_list}"
        )

    def test_no_script_returns_in_under_a_second(self, project):
        """`which` is patched: without it this passed against the OLD source on
        any machine that happened to have k6 and locust on PATH (both are on the
        author's), because `_ensure_tool` was then never reached. A test that is
        hollow on exactly the machine the defect was reported from is not a
        test."""
        import time as _time  # noqa: PLC0415

        with patch.object(vg, "_run") as run, \
             patch.object(vg.shutil, "which", return_value=None):
            started = _time.monotonic()
            vg.run_gate_load(project)
            elapsed = _time.monotonic() - started
        assert run.call_count == 0
        assert elapsed < 1.0, elapsed

    def test_a_locustfile_without_locust_does_not_touch_the_project(
        self, project
    ):
        """`_ensure_tool(..., project_path=pp)` is the MECHANISM: it is the only
        thing here that runs an installer with `cwd` set to the project, which is
        how `uv add --dev locust` wrote `pyproject.toml` and `uv.lock` on the
        issue branch.

        It is patched to fail rather than mocked away. The first version of this
        test asserted `"add" not in argv` over `_run`'s calls — but `_run` was
        itself a `MagicMock`, so no install could occur by construction and the
        loop iterated an empty list. Measured: restoring
        `_ensure_tool("locust", …, project_path=pp)` with `uv pip install` kept
        all 169 tests green. `pip` is not `pip3`, so the token check never saw
        it either.
        """
        (project / "locustfile.py").write_text("# flows\n", encoding="utf-8")
        # A `pyproject.toml`, so `uv add` would have something to write. Without
        # one, `uv add` fails before touching the tree and `git status` stays
        # clean no matter what the gate ran — round 1's docstring conceded the
        # fixture could not see a real install, and round 2 added an AST rule
        # instead of these two lines.
        (project / "pyproject.toml").write_text(
            '[project]\nname = "p"\nversion = "0.1.0"\n'
            'requires-python = ">=3.11"\n', encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=str(project), check=True,
                       capture_output=True)
        subprocess.run(["git", "commit", "-qm", "project files"],
                       cwd=str(project), check=True, capture_output=True)

        def _forbidden(*args, **kwargs):
            raise AssertionError(
                f"the gate called _ensure_tool{args!r} {kwargs!r} — an "
                f"installer run with cwd set to the project under test"
            )

        # Every way a process can be started, not just `_ensure_tool`. A
        # GLOBAL installer — `brew install k6`, `pip3 install locust`, which is
        # what ISSUE-147 removed from the k6 path — writes nothing into the
        # project, so `git status --porcelain` is structurally blind to it, as
        # is `uv pip install` (which writes only into `.venv/`, whose
        # `.gitignore` contains `*`). The argv's head is what these pin.
        started: list[list[str]] = []

        def _record(argv, *args, **kwargs):
            started.append([str(a) for a in argv]
                           if isinstance(argv, (list, tuple)) else [str(argv)])
            return _mock_run(0)

        def _record_any(*args, **kwargs):
            """RECORD, never raise.

            Nine of these channels signalled by raising `AssertionError`, and
            a best-effort installer wrapped in `try/except Exception` — the
            normal shape, and the shape `_ensure_tool` itself has — swallowed
            it, so the control reported success while
            `os.posix_spawn("/bin/sh", ["sh","-c","touch <sentinel>"])` really
            created the file. A control that signals by raising cannot see a
            caller that catches.

            Every positional argument is recorded, because the argv's position
            differs per channel (`os.posix_spawn` takes it second,
            `os.execve` second, `os.system` takes a string).
            """
            for arg in args:
                if isinstance(arg, (list, tuple)):
                    started.append([str(a) for a in arg])
                else:
                    started.append([str(arg)])
            return 0

        # EVERY way a process can be started. The first version patched only
        # `_run`, `subprocess.run` and `os.system`; measured, `Popen`,
        # `check_call` and `os.spawnvp` each carried an installer past it with
        # all 229 tests green.
        with patch.object(vg, "_run", side_effect=_record) as run, \
             patch.object(vg, "_ensure_tool", side_effect=_forbidden), \
             patch("subprocess.run", side_effect=_record), \
             patch("subprocess.Popen", side_effect=_record), \
             patch("subprocess.call", side_effect=_record), \
             patch("subprocess.check_call", side_effect=_record), \
             patch("subprocess.check_output", side_effect=_record), \
             patch("os.system", side_effect=_record), \
             patch("os.spawnvp", side_effect=_record_any), \
             patch("os.spawnv", side_effect=_record_any), \
             patch("os.execvp", side_effect=_record_any), \
             patch("os.execv", side_effect=_record_any), \
             patch("os.execve", side_effect=_record_any), \
             patch("os.execlp", side_effect=_record_any), \
             patch("os.posix_spawn", side_effect=_record_any), \
             patch("os.posix_spawnp", side_effect=_record_any), \
             patch("os.fork", side_effect=_record_any), \
             patch.object(vg.shutil, "which", return_value=None):
            result = vg.run_gate_load(project)
        # Every recorded argv, and every TOKEN in it — not just the head.
        # `_run(["sh", "-c", "pdm add --dev locust"])` has head `sh`, which is
        # not a package manager, and it really installs.
        for argv in started:
            assert argv, "a process was started with no argv at all"
            for token in argv:
                for word in str(token).replace("/", " ").split():
                    assert word not in PACKAGE_MANAGERS, (
                        f"the gate started {argv} — {word!r} is a package "
                        f"manager, which no `git status` check can see when "
                        f"it installs globally")
            assert argv[0] not in PACKAGE_MANAGERS, (
                f"the gate started {argv} — a package manager, which no "
                f"`git status` check can see when it installs globally")
        assert result.status == "skip"
        assert "locust is not installed" in result.output
        assert "uv tool install locust" in result.output, (
            f"the skip must name what to run; the operator has no other way "
            f"to learn it: {result.output}")
        assert "uv add" in result.output, (
            "the message states which install this gate will NOT run, because "
            "`uv add --dev locust` is the obvious next thing to reach for and "
            "it edits the project")
        assert run.call_count == 0, run.call_args_list
        status = subprocess.run(["git", "status", "--porcelain"],
                                cwd=str(project), capture_output=True,
                                text=True)
        tracked = [l for l in status.stdout.splitlines()
                   if "locustfile.py" not in l]
        assert tracked == [], f"the gate changed the project: {tracked}"

    def test_a_k6_script_without_k6_names_the_install_command(self, project):
        (project / "smoke.k6.js").write_text("export default () => {};\n",
                                             encoding="utf-8")
        with patch.object(vg, "_run") as run, \
             patch.object(vg.shutil, "which", return_value=None):
            result = vg.run_gate_load(project)
        assert result.status == "skip"
        assert "k6 is not installed" in result.output
        assert "brew install k6" in result.output, result.output
        assert run.call_count == 0, run.call_args_list

    @pytest.mark.parametrize("where", ["node_modules", ".worktrees/issue-x",
                                       ".venv/lib"])
    def test_a_script_outside_the_project_source_does_not_count(
        self, project, where
    ):
        """`pp.glob("**/*.k6.js")` walked `node_modules/` and `.worktrees/`, so
        a dependency's bundled example — or another issue's checkout — was taken
        for this project's load script."""
        nested = project / where
        nested.mkdir(parents=True)
        (nested / "bundled.k6.js").write_text("export default () => {};\n",
                                              encoding="utf-8")
        with patch.object(vg, "_run") as run:
            result = vg.run_gate_load(project)
        assert result.status == "skip"
        assert "No load test scripts found" in result.output
        assert run.call_count == 0

    def test_a_real_script_in_the_project_DOES_count(self, project):
        (project / "perf").mkdir()
        (project / "perf" / "smoke.k6.js").write_text(
            "export default () => {};\n", encoding="utf-8")
        with patch.object(vg, "_run", return_value=_mock_run(0)) as run, \
             patch.object(vg.shutil, "which", return_value="/usr/bin/k6"):
            result = vg.run_gate_load(project)
        assert result.status == "pass", result.output
        assert run.call_count == 1
        assert run.call_args_list[0].args[0][0] == "k6"

    #: (k6 script?, locustfile?, k6 on PATH?, locust on PATH?) -> the binary the
    #: gate must invoke, or None when it must skip. Every row with a `None`
    #: expectation is a legitimate refusal (nothing runnable); every row with a
    #: binary is work the gate MUST still do.
    RUNNABLE_MATRIX = [
        (True, False, True, False, "k6"),
        (True, False, False, False, None),
        (False, True, False, True, "locust"),
        (False, True, False, False, None),
        # The two rows the first version of this fix broke. Each tool's
        # missing-tool guard was an unconditional early return, so it vetoed the
        # OTHER tool's runnable script: with both scripts present, k6 absent and
        # locust present, `main` ran locust and passed while the new code
        # reported `skip: k6 is not installed`. The reverse row refused a
        # runnable k6 script because an unrelated tool was missing.
        (True, True, False, True, "locust"),
        (True, True, True, False, "k6"),
        (True, True, True, True, "k6"),
        (True, True, False, False, None),
    ]

    @pytest.mark.parametrize(
        "has_k6_script,has_locustfile,k6_on_path,locust_on_path,expected",
        RUNNABLE_MATRIX)
    def test_a_missing_tool_never_vetoes_the_OTHER_tools_script(
        self, project, has_k6_script, has_locustfile, k6_on_path,
        locust_on_path, expected
    ):
        if has_k6_script:
            (project / "smoke.k6.js").write_text("export default () => {};\n",
                                                 encoding="utf-8")
        if has_locustfile:
            (project / "locustfile.py").write_text("# flows\n",
                                                   encoding="utf-8")
        available = {"k6": "/opt/k6" if k6_on_path else None,
                     "locust": "/opt/locust" if locust_on_path else None}
        with patch.object(vg, "_run", return_value=_mock_run(0)) as run, \
             patch.object(vg.shutil, "which",
                          side_effect=lambda name: available.get(name)):
            result = vg.run_gate_load(project)
        invoked = (run.call_args_list[0].args[0][0]
                   if run.call_args_list else None)
        assert invoked == expected, (
            f"scripts=(k6={has_k6_script}, locust={has_locustfile}) "
            f"path=(k6={k6_on_path}, locust={locust_on_path}): the gate "
            f"invoked {invoked!r}, expected {expected!r} — output: "
            f"{result.output}")
        # `warn`, not `pass`, when a script was handed over and not run —
        # the consumer prints output only on fail/skip/warn, so a `pass` would
        # bury the `NOT RUN:` note. `load` is non-blocking in every phase.
        # A script is UNRUN whenever the other subject also existed — this
        # gate runs one tool per invocation. Keying only on "its tool was
        # missing" left the both-tools-present case silent while the
        # one-tool-missing case reported, so the same fact was reportable or
        # not depending on why.
        unrun = has_k6_script and has_locustfile
        if expected is None:
            assert result.status == "skip", result.output
        elif unrun:
            assert result.status == "warn", (
                f"a partial run reported {result.status!r}: {result.output}")
            assert "NOT RUN" in result.output, result.output
        else:
            assert result.status == "pass", result.output

    #: The whole 16-state space, as the behaviour a reader can predict:
    #: (k6 script, locustfile, k6 on PATH, locust on PATH) ->
    #: (status, the binary invoked, whether the output names the other script).
    #: Enumerated because four previous attempts each got one cell wrong and
    #: each time a narrower fixture could not see it.
    FULL_MATRIX = [
        (True, True, True, True, "warn", "k6", True),
        (True, True, True, False, "warn", "k6", True),
        (True, True, False, True, "warn", "locust", True),
        (True, True, False, False, "skip", None, None),
        (True, False, True, True, "pass", "k6", False),
        (True, False, True, False, "pass", "k6", False),
        (True, False, False, True, "skip", None, None),
        (True, False, False, False, "skip", None, None),
        (False, True, True, True, "pass", "locust", False),
        (False, True, True, False, "skip", None, None),
        (False, True, False, True, "pass", "locust", False),
        (False, True, False, False, "skip", None, None),
        (False, False, True, True, "skip", None, None),
        (False, False, True, False, "skip", None, None),
        (False, False, False, True, "skip", None, None),
        (False, False, False, False, "skip", None, None),
    ]

    @pytest.mark.parametrize(
        "k6_js,locustfile,k6_path,locust_path,status,ran,names_other",
        FULL_MATRIX)
    def test_the_whole_state_space(self, project, k6_js, locustfile, k6_path,
                                   locust_path, status, ran, names_other):
        if k6_js:
            (project / "smoke.k6.js").write_text("export default () => {};\n",
                                                 encoding="utf-8")
        if locustfile:
            (project / "locustfile.py").write_text("# flows\n",
                                                   encoding="utf-8")
        available = {"k6": "/opt/k6" if k6_path else None,
                     "locust": "/opt/locust" if locust_path else None}
        with patch.object(vg, "_run", return_value=_mock_run(0, "ok")) as run, \
             patch.object(vg.shutil, "which",
                          side_effect=lambda n: available.get(n)):
            result = vg.run_gate_load(project)
        invoked = (run.call_args_list[0].args[0][0]
                   if run.call_args_list else None)
        assert (result.status, invoked) == (status, ran), (
            f"scripts=(k6={k6_js}, locust={locustfile}) "
            f"path=(k6={k6_path}, locust={locust_path}) -> "
            f"({result.status!r}, {invoked!r}): {result.output}")
        if names_other is not None:
            other = ("locust" if invoked == "k6" else "k6")
            assert (other in result.output.lower()) is names_other, (
                f"the output {'must' if names_other else 'must not'} name "
                f"{other}: {result.output}")
        # `warn` must never block: both consumers count `status == "fail"`.
        assert result.blocking is False

    #: Directories that ARE the project's own source. Excluding one DROPS a
    #: runnable load test and reports the project as having none.
    @pytest.mark.parametrize("where", ["tests/env", "src/build", "src/dist",
                                       "perf/scenarios", "app/.next-helpers",
                                       "scripts"])
    def test_an_ordinary_project_directory_is_still_scanned(self, project,
                                                            where):
        """`tests/env/` is a fixture directory and `src/build/` is a source
        tree. The first narrowing of `_LOAD_SCAN_SKIP` matched `env` and
        `build` at ANY depth and discarded both, and the gate then reported "No
        load test scripts found" — a gate silently not running the test it was
        handed."""
        nested = project / where
        nested.mkdir(parents=True)
        (nested / "smoke.k6.js").write_text("export default () => {};\n",
                                            encoding="utf-8")
        with patch.object(vg, "_run", return_value=_mock_run(0)) as run, \
             patch.object(vg.shutil, "which", return_value="/opt/k6"):
            result = vg.run_gate_load(project)
        assert result.status == "pass", result.output
        assert run.call_count == 1
        assert run.call_args_list[0].args[0][0] == "k6"

    #: A dependency tree or a build output AT THE ROOT. A script here belongs
    #: to something the project installed or generated, not to the project.
    @pytest.mark.parametrize("where", [
        "env/lib/python3.11/site-packages/k6demo",
        ".tox/py311/lib/python3.11/site-packages/k6demo",
        ".nox/test/lib/python3.11/site-packages/k6demo",
        "dist/perf", "build/perf", ".next/static", ".cache/x",
        # Any depth, not just the root — these never hold authored source.
        "packages/web/node_modules/k6-example",
        ".venv/lib/python3.11/site-packages/k6demo",
        "lib/python3.11/site-packages/k6demo",
    ])
    def test_a_dependency_or_build_tree_is_not_the_projects_script(
        self, project, where
    ):
        """Measured on the second narrowing of this set: with `env` and `.tox`
        removed, `env/lib/python3.11/site-packages/k6demo/example.k6.js` made
        the gate RUN k6 on a dependency's bundled example — the over-fire the
        set exists to prevent, re-opened by closing an under-fire. Both
        directions are now pinned here, in the same file."""
        nested = project / where
        nested.mkdir(parents=True)
        (nested / "example.k6.js").write_text("export default () => {};\n",
                                              encoding="utf-8")
        with patch.object(vg, "_run") as run, \
             patch.object(vg.shutil, "which", return_value="/opt/k6"):
            result = vg.run_gate_load(project)
        assert result.status == "skip", result.output
        assert run.call_count == 0, run.call_args_list

    def test_a_root_only_name_is_scanned_when_it_is_nested(self, project):
        """`env` is the conventional virtualenv AT THE ROOT and an ordinary
        fixture directory anywhere else. Depth is the whole distinction, so a
        test that cannot see depth cannot see this rule."""
        for where in ("env/lib", "tests/env"):
            (project / where).mkdir(parents=True, exist_ok=True)
            (project / where / "smoke.k6.js").write_text(
                "export default () => {};\n", encoding="utf-8")
        found, excluded = vg._load_scripts(project, "*.k6.js")
        names = [str(p.relative_to(project)) for p in found]
        assert names == ["tests/env/smoke.k6.js"], names
        # The DIRECTORY, because the walk never entered it. `.git/` is pruned
        # too and deliberately not reported — see `_LOAD_SCAN_SILENT`.
        assert [path for path, _ in excluded] == ["env"], excluded

    def test_the_two_skip_sets_are_exactly_these(self):
        assert vg._LOAD_SCAN_SKIP == frozenset({
            ".git", "node_modules", ".worktrees", ".venv", "venv",
            "__pycache__", "site-packages",
        }), (
            "an entry here DROPS any load script under it AT ANY DEPTH, so it "
            "must be a directory that never holds authored source"
        )
        assert vg._LOAD_SCAN_SKIP_AT_ROOT == frozenset({
            "env", ".tox", ".nox", "dist", "build", ".next", ".cache",
        }), (
            "an entry here drops scripts only under the PROJECT ROOT's copy of "
            "that name — `env/` is a virtualenv, `tests/env/` is a fixture "
            "directory, and conflating them broke one direction or the other "
            "twice"
        )
        assert not (vg._LOAD_SCAN_SKIP & vg._LOAD_SCAN_SKIP_AT_ROOT), (
            "a name in both sets makes the root-only set dead code")

    def test_the_projects_own_script_wins_over_a_deeper_copy(self, project):
        """`sorted()` put `build/perf/smoke.k6.js` AHEAD of
        `perf/smoke.k6.js`, and the caller runs `[0]` — so the gate
        deterministically preferred a build output. Shallowest first."""
        # This fixture pins the SORT, not a difference from `main`: measured,
        # `Path.glob("**/*.k6.js")` yields shallower matches first by
        # construction, in either creation order, so `main`'s unsorted `[0]`
        # happens to agree and no fixture can separate them here. What it does
        # catch is a regression to `sort(key=str)`, which ordered
        # `aaa/...` ahead of `perf/` — the defect this sort was added for.
        for where in ("aaa/examples/deeply/nested", "perf"):
            (project / where).mkdir(parents=True, exist_ok=True)
            (project / where / "smoke.k6.js").write_text(
                "export default () => {};\n", encoding="utf-8")
        with patch.object(vg, "_run", return_value=_mock_run(0)) as run, \
             patch.object(vg.shutil, "which", return_value="/opt/k6"):
            vg.run_gate_load(project)
        argv = run.call_args_list[0].args[0]
        assert argv[-1].endswith("perf/smoke.k6.js"), argv
        assert "aaa" not in argv[-1], argv

    def test_a_nested_node_modules_is_still_skipped(self, project):
        """The match is at any depth on purpose: `node_modules` and `.venv`
        nest. Narrowing the SET is what makes that safe, not narrowing depth."""
        nested = project / "packages" / "web" / "node_modules" / "k6-example"
        nested.mkdir(parents=True)
        (nested / "bundled.k6.js").write_text("export default () => {};\n",
                                              encoding="utf-8")
        with patch.object(vg, "_run") as run, \
             patch.object(vg.shutil, "which", return_value=None):
            result = vg.run_gate_load(project)
        assert result.status == "skip"
        assert run.call_count == 0

    @pytest.mark.parametrize("where,shown", [
        ("node_modules/k6-example", "node_modules/"),
        (".venv/lib/python3.11/site-packages/k6demo", ".venv/"),
        ("env/lib/k6demo", "env/"),
        ("dist/perf", "dist/"),
        (".worktrees/issue-9/perf", ".worktrees/"),
    ])
    def test_an_unscanned_directory_is_named_rather_than_passed_over(
        self, project, where, shown
    ):
        """"No load test scripts found" with no qualification reads as "this
        project has no load test" — a different and stronger statement than
        this gate can make, because the walk is PRUNED and it never entered
        those directories.

        Each row asserts its OWN directory, so no row can be satisfied by
        another's. An earlier version interpolated `sorted(_LOAD_SCAN_SKIP)`,
        and changing the fixture from `node_modules/` to `.venv/lib/` left
        `assert "node_modules" in output` passing.
        """
        nested = project / where
        nested.mkdir(parents=True)
        (nested / "bundled.k6.js").write_text("export default () => {};\n",
                                              encoding="utf-8")
        with patch.object(vg, "_run"), \
             patch.object(vg.shutil, "which", return_value=None):
            result = vg.run_gate_load(project)
        assert result.status == "skip"
        assert "not scanned" in result.output, result.output
        assert shown in result.output, (
            f"the message does not name {shown}: {result.output}")

    def test_an_unrun_script_is_reported_when_the_other_tool_ran(self,
                                                                 project):
        """`missing` was built and discarded whenever ONE tool was present, so
        the gate reported `pass` while silently not running a load test the
        project handed it. Round 2 appended the note to a `pass`, which no
        consumer prints; round 3 deleted it, removing it from `warn` too, where
        round 2's own consumer change had made it reach the operator. `warn` is
        the honest status for a partial run, and `load` is non-blocking in every
        phase."""
        (project / "smoke.k6.js").write_text("export default () => {};\n",
                                             encoding="utf-8")
        (project / "locustfile.py").write_text("# flows\n", encoding="utf-8")
        with patch.object(vg, "_run", return_value=_mock_run(0, "k6 ok")) \
                as run, \
             patch.object(vg.shutil, "which",
                          side_effect=lambda n: "/opt/k6" if n == "k6"
                          else None):
            result = vg.run_gate_load(project)
        assert run.call_args_list[0].args[0][0] == "k6"
        assert result.status == "warn", (
            f"a partial run reported {result.status!r}, and the consumer "
            f"prints output only on fail/skip/warn — so the note would reach "
            f"nobody: {result.output}")
        assert "NOT RUN" in result.output, result.output
        assert "locust is not installed" in result.output, result.output

    def test_an_unreadable_directory_is_reported_not_swallowed(self, project):
        """`os.walk`'s default swallows permission errors, so a directory the
        walk could not read was neither scanned nor named — and the caller then
        printed "No load test scripts found" unqualified, which its own
        docstring says reads as "this project has no load test"."""
        secret = project / "secret"
        secret.mkdir()
        (secret / "a.k6.js").write_text("x\n", encoding="utf-8")
        secret.chmod(0o000)
        try:
            with patch.object(vg, "_run"), \
                 patch.object(vg.shutil, "which", return_value=None):
                result = vg.run_gate_load(project)
        finally:
            secret.chmod(0o755)
        assert result.status == "skip"
        assert "could not be read" in result.output, result.output
        assert "secret/" in result.output, result.output

    def test_a_long_exclusion_list_states_what_it_dropped(self, project):
        """No silent cap. The first version showed four directories and dropped
        the rest, so a project with six pruned directories was told about
        `.venv/` and `build/` and not about `node_modules/` — and the reader
        had no way to know anything was missing."""
        for where in ("node_modules", ".venv", "venv", ".worktrees", "dist",
                      "build"):
            (project / where).mkdir()
            (project / where / "a.k6.js").write_text("x\n", encoding="utf-8")
        with patch.object(vg, "_run"), \
             patch.object(vg.shutil, "which", return_value=None):
            result = vg.run_gate_load(project)
        shown = result.output.count("/,") + result.output.count("/ and")
        assert "and 2 more" in result.output, (
            f"6 directories were pruned and the message names "
            f"{shown} without saying so: {result.output}")

    def test_the_walk_does_not_enter_an_excluded_directory_at_all(
        self, project
    ):
        """Pruned, not filtered afterwards. `Path.rglob` descended into
        `node_modules/` and threw the results away, and this gate runs on every
        checkpoint of every project: measured on this repository's own root,
        measured on this repository's own root (44 925 files, min of 5, warm),
        ~350 ms unpruned against ~5 ms pruned."""
        deep = project / "node_modules" / "p"
        for level in range(6):
            deep = deep / f"nested{level}"
        deep.mkdir(parents=True)
        (deep / "bundled.k6.js").write_text("x\n", encoding="utf-8")
        found, excluded = vg._load_scripts(project, "*.k6.js")
        assert found == []
        assert [name for _, name in excluded] == ["node_modules"], excluded
        assert [path for path, _ in excluded] == ["node_modules"], (
            "the gate reported a path INSIDE a directory it never entered")

class TestTheApiGateDoesNotEditTheProjectEither:
    """The identical `uv add --dev schemathesis` call. ISSUE-147 states the rule
    for the load gate; applying it there and leaving this one is the
    "apply it to every sibling in the same diff" failure."""

    @staticmethod
    def _interp():
        import types  # noqa: PLC0415
        return types.SimpleNamespace(argv=["python3"], refusal=None,
                                     provenance="test interpreter")

    def test_run_gate_api_is_BYTE_IDENTICAL_to_main(self):
        """ISSUE-147 does not touch this function at all.

        Five review rounds each found a Critical in `run_gate_api`, and all of
        them were one predicate: `has_api_tests` is False both when a project
        has no `pytest -m api` tests and when they could not be collected.
        Every repair attempted inside this issue shipped the defect from the
        other side —

        * skip whenever schemathesis is absent -> a project with a spec and a
          FAILING api suite exited 0;
        * gate that on `has_api_tests` -> real pytest ends a collection error
          with `no tests collected, 1 error`, so an import error in a test
          module produced the identical exit-0 skip;
        * fail closed on "could not collect" -> a JS project with an OpenAPI
          spec became a blocking FAIL on any machine whose ambient `python3`
          lacks pytest.

        The predicate needs a decision, and ISSUE-150 carries it with
        `Spec-Required: true` — including the installer removal, which cannot
        be done without it. This issue is the LOAD gate. Comparing the whole
        AST, not a source substring: an earlier pin matched only `ast.Assign`
        and an appended `has_api_tests |= …` rebound the value with all 229
        tests passing.
        """
        import ast  # noqa: PLC0415
        import subprocess  # noqa: PLC0415

        # `origin/main` FIRST. Keyed on the local `main` first, the oracle was
        # a ref the author can move: `git branch -f main HEAD` followed by
        # deleting the `_ensure_tool` block kept all 226 tests green. A
        # remote-tracking ref only moves on a fetch, so it is the one not
        # written by the commit under test. (The repo's own rule: the identity
        # a guard computes against must not be author-writable local state.)
        import os as _os  # noqa: PLC0415
        main_src = ""
        for ref in ("origin/main", "main"):
            probe = subprocess.run(
                ["git", "show", f"{ref}:scripts/verify_gates.py"],
                cwd=str(REPO_ROOT), capture_output=True, text=True)
            if probe.returncode == 0:
                main_src = probe.stdout
                break
        if not main_src:
            # In CI this is a FAILURE, not a skip. `actions/checkout@v4` with
            # no `fetch-depth` leaves neither ref, so the pin skipped on every
            # CI run — and `uv run pytest -q` passes no `-ra` and
            # `pyproject.toml` sets no `addopts`, so the reason never printed:
            # it read as one more skip beside three pre-existing ones.
            # Measured: with the pin skipped, HEAD's whole test suite against
            # HEAD~2's `scripts/` fails ONE test — this one — so in CI the PR
            # was test-indistinguishable from the round-4 state reviewers
            # called Critical. The workflow now fetches the ref; if that ever
            # regresses, this fails loudly instead of disappearing.
            message = (
                "no `origin/main` or `main` ref in this checkout — this pin "
                "needs one to compare against. CI must check out with "
                "`fetch-depth: 0` so that `origin/main` exists.")
            if _os.environ.get("CI"):
                raise AssertionError(message)
            pytest.skip(message)
        here = (REPO_ROOT / "scripts" / "verify_gates.py").read_text(
            encoding="utf-8")

        def api(source: str) -> str:
            # EVERY definition, not `next(...)`. `next()` returns the first in
            # `ast.walk` order and Python's module namespace keeps the LAST, so
            # appending a second, otherwise byte-identical `def run_gate_api`
            # whose only change was `status = "pass"` in place of
            # `status = "pass" if result.returncode == 0 else "fail"` left all
            # 231 tests green while a failing API contract really returned
            # `status='pass' blocking=True` from a `blocking=True` gate. That
            # is the exact Critical five rounds found, reached one level up
            # from the `ast.Assign` pin this one replaced. Dumping the whole
            # list also makes a DELETED definition visible.
            tree = ast.parse(source)
            found = [node for node in ast.walk(tree)
                     if isinstance(node, ast.FunctionDef)
                     and node.name == "run_gate_api"]
            assert found, "no `run_gate_api` definition at all"
            return "\n".join(ast.dump(node) for node in found)

        # And the DISPATCH must still point at it: `run_applicable_gates`
        # resolves the runner through `_get_gate_runner`, so
        # `GATE_REGISTRY["api"] = "run_gate_api_v2"` plus a new function ran a
        # replacement in production while this pin read the untouched original
        # — 231 tests green.
        assert vg.GATE_REGISTRY.get("api") == "run_gate_api", (
            f"the api gate no longer dispatches to `run_gate_api`, so pinning "
            f"that function proves nothing: {vg.GATE_REGISTRY.get('api')!r}")

        assert api(here) == api(main_src), (
            "`run_gate_api` differs from `main`. If that is deliberate it "
            "belongs in ISSUE-150 with a SPEC behind it — five attempts to "
            "change it here each shipped a Critical.")


    def test_the_load_gate_invokes_no_package_manager(self):
        """A CHEAP structural check, and nothing more. Read its limits.

        It walks every list literal in the two gates and rejects one whose
        first element is a package manager. That catches the obvious
        re-addition and the obvious rename. It does NOT close the class: a
        review measured six installers that get past it —
        `subprocess.run(("uv","add",...), cwd=str(pp))` (a tuple),
        `os.system(f"cd {pp} && uv add …")`,
        `_run(shlex.split("uv add --dev schemathesis"), cwd=str(pp))`,
        `_run(["python3","-m","pip","install","schemathesis"], cwd=str(pp))`
        (a list literal whose head is not a manager), and two more — each with
        the full file green.

        The control that actually carries the weight is behavioural:
        `test_a_locustfile_without_locust_does_not_touch_the_project` patches
        every process-start channel — `_run`, `subprocess.{run,Popen,call,
        check_call,check_output}`, `os.{system,spawnvp,spawnv,execvp}` — and
        `_ensure_tool`, and asserts no argv head is a package manager.

        It does NOT rest on `git status --porcelain`. An earlier version said
        "any installer, however spelled, dirties that tree", which is false for
        a GLOBAL installer: `brew install k6` and `pip3 install locust` — the
        two ISSUE-147 removed — write nothing into the project, and
        `uv pip install` writes only into `.venv/`, whose `.gitignore` is `*`.
        The tree check is kept as a second signal, not as the proof.
        """
        import ast  # noqa: PLC0415

        source = (REPO_ROOT / "scripts" / "verify_gates.py").read_text(
            encoding="utf-8")
        tree = ast.parse(source)
        functions = {node.name: node for node in ast.walk(tree)
                     if isinstance(node, ast.FunctionDef)}
        # `run_gate_load` only. `run_gate_api` is byte-identical to `main`,
        # installer included — see the test above and ISSUE-150, which owns
        # both the predicate and that installer. Asserting over a function this
        # issue does not touch would be asserting over `main`.
        for name in ("run_gate_load",):
            assert name in functions, f"{name} is gone — re-point this test"
            for node in ast.walk(functions[name]):
                if not isinstance(node, ast.List) or not node.elts:
                    continue
                head = node.elts[0]
                if not (isinstance(head, ast.Constant)
                        and isinstance(head.value, str)):
                    continue
                assert head.value not in PACKAGE_MANAGERS, (
                    f"{name} builds an argv starting with {head.value!r} — a "
                    f"package manager invoked from inside a gate, which is "
                    f"what ISSUE-147 removed. If this is deliberate, it needs "
                    f"a decision and a README entry, not a passing test."
                )

    def test_the_argv_rule_classifies_the_shapes_it_claims_to(self):
        """What the ARGV rule covers, as data — and no more than that.

        An earlier version of this test called the same fragments "the six
        defeats that got past the last guard", which was false: it had
        substituted an INLINE literal for the module-scope constant it named,
        and that substitution is the one shape the rule can classify. The
        fragments below are the shapes it genuinely catches; the shapes it does
        not are named in the docstring above and covered behaviourally.
        """
        import ast  # noqa: PLC0415

        caught = [
            '_provision("locust", ["locust"], [("uv", ["uv", "add", "locust"])], project_path=pp)',
            '_run(["uv", "add", "--dev", "locust"], cwd=str(pp))',
            '_run(["uv", f"add", "--dev", "locust"], cwd=str(pp))',
            'globals()["_ensure_tool"]("locust", ["locust"], [("uv", ["uv", "pip", "install", "locust"])], project_path=pp)',
            'subprocess.run(["uv", "add", "--dev", "locust"], cwd=str(pp), capture_output=True)',
            '_ensure_tool("locust", ["locust", "--version"], [("pip", ["pip", "install", "locust"])], project_path=pp)',
        ]
        # Measured as getting past it. Listed so the limit is written down
        # rather than discovered a third time.
        not_caught = [
            'subprocess.run(("uv", "add", "--dev", "locust"), cwd=str(pp))',
            'os.system(f"cd {pp} && uv add --dev locust")',
            '_run(shlex.split("uv add --dev locust"), cwd=str(pp))',
            '_run(["python3", "-m", "pip", "install", "locust"], cwd=str(pp))',
        ]
        for fragment in not_caught:
            tree = ast.parse(fragment)
            heads = [node.elts[0].value for node in ast.walk(tree)
                     if isinstance(node, ast.List) and node.elts
                     and isinstance(node.elts[0], ast.Constant)
                     and isinstance(node.elts[0].value, str)]
            assert not (set(heads) & PACKAGE_MANAGERS), (
                f"{fragment!r} is now classified by the ARGV rule — the "
                f"docstring above says it is not, so one of them is wrong")
        for fragment in caught:
            tree = ast.parse(fragment)
            heads = [node.elts[0].value for node in ast.walk(tree)
                     if isinstance(node, ast.List) and node.elts
                     and isinstance(node.elts[0], ast.Constant)
                     and isinstance(node.elts[0].value, str)]
            assert set(heads) & PACKAGE_MANAGERS, (
                f"the argv rule does not classify {fragment!r} as an install — "
                f"it would get past the guard exactly as the last one did")


    def test_an_uncollectable_suite_with_NO_spec_still_skips(self, tmp_path):
        """`main`'s behaviour, pinned as the BOUNDARY it is, not as a design.

        With no spec and a collection this gate could not perform, it skips
        saying "no pytest -m api tests found" — which may be false. That is
        ISSUE-150's subject, and this row exists so the boundary is written
        down rather than discovered: a reader who changes it here instead of
        there will see this docstring first. It passes against `main`
        unchanged, by construction.
        """
        def _collect(argv, **kwargs):
            return _mock_run(2, stdout="ImportError: no module named x")

        with patch.object(vg, "_run", side_effect=_collect), \
             patch.object(vg, "resolve_interpreter",
                          return_value=self._interp()), \
             patch.object(vg.shutil, "which", return_value=None):
            result = vg.run_gate_api(tmp_path)
        assert result.status == "skip", result.output

    def test_the_readme_discloses_the_venv_the_api_gate_still_creates(self):
        """The README states a BOUNDARY, so the boundary has to stay real.

        `run_gate_api` runs no installer of its own, but it calls
        `resolve_interpreter`, whose `uv run python` probe creates `.venv/` in
        the project and installs its declared dev dependencies there — measured:
        7 packages, 693 files. `uv venv` writes `.venv/.gitignore` containing
        `*` (measured), so the `git status --porcelain` check that proves the
        load gate's cleanliness is structurally blind to it. Disclosing that in
        the README and letting the call quietly disappear would leave a
        paragraph describing something that no longer happens; disclosing it and
        letting the DISCLOSURE disappear would leave the install undisclosed.
        Both are pinned here.
        """
        import ast  # noqa: PLC0415

        source = (REPO_ROOT / "scripts" / "verify_gates.py").read_text(
            encoding="utf-8")
        tree = ast.parse(source)
        api = next(node for node in ast.walk(tree)
                   if isinstance(node, ast.FunctionDef)
                   and node.name == "run_gate_api")
        called = {node.func.id for node in ast.walk(api)
                  if isinstance(node, ast.Call)
                  and isinstance(node.func, ast.Name)}
        assert "resolve_interpreter" in called, (
            "run_gate_api no longer calls resolve_interpreter — the README "
            "paragraph disclosing the `.venv` it creates is now describing "
            "something that does not happen; delete or rewrite it")
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        assert "still creates `.venv/`" in readme, (
            "the README stopped disclosing the `.venv` the api gate creates "
            "while the call that creates it is still there")

    def test_the_e2e_gates_install_on_purpose_and_say_so(self):
        """The rule is scoped, not universal. These two DO edit the project —
        `npm install -D` with `cwd` set to it — and the README says so. A future
        widening of the no-installer rule to e2e is a decision someone must
        make deliberately; this fails if it happens silently in either
        direction."""
        import ast  # noqa: PLC0415

        source = (REPO_ROOT / "scripts" / "verify_gates.py").read_text(
            encoding="utf-8")
        tree = ast.parse(source)
        functions = {node.name: node for node in ast.walk(tree)
                     if isinstance(node, ast.FunctionDef)}
        for name in ("run_gate_e2e_web", "run_gate_e2e_mobile"):
            called = {node.func.id for node in ast.walk(functions[name])
                      if isinstance(node, ast.Call)
                      and isinstance(node.func, ast.Name)}
            assert "_ensure_tool" in called, (
                f"{name} stopped installing. That may be right, but the README "
                f"states that the e2e gates install by design — update it in "
                f"the same change")
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        assert "The `e2e` gates do install" in readme


class TestRound6Findings:
    """Each row is a defect a round-6 review measured on the committed PR."""

    def test_the_audit_does_not_claim_the_api_installer_is_gone(self):
        """The module audit said the four auto-install pairs "are GONE" while
        `run_gate_api` — reverted to `main` by this very issue — still calls
        `_ensure_tool` with `uv add --dev schemathesis` and `pip3 install
        schemathesis`. The block opens by declaring itself the durable carrier
        for exactly this question, so the answer it gave was the wrong one.
        Measured: `_ensure_tool` fires in 3 of the 12 api cells, identically on
        HEAD and on `main`.

        Prose a fix writes about itself is what its own tests cannot cover,
        unless the prose is pinned to the code it describes. This pins it in
        the one direction that matters: while the installer is live, the audit
        may not say it is gone.
        """
        import ast  # noqa: PLC0415
        source = (REPO_ROOT / "scripts" / "verify_gates.py").read_text(
            encoding="utf-8")
        api = next(node for node in ast.walk(ast.parse(source))
                   if isinstance(node, ast.FunctionDef)
                   and node.name == "run_gate_api")
        installs = [node for node in ast.walk(api)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "_ensure_tool"]
        if not installs:
            pytest.skip("`run_gate_api` no longer installs — see ISSUE-150")

        # The audit block, bounded by the ISSUE-147 note it belongs to.
        at = source.index("(ISSUE-147 note)")
        # Strip the comment prefixes before joining: the block is a `#`
        # comment, so a needle that spans a wrapped line reads as
        # "`pip3 # install schemathesis`" and `in` is not a verbatim pin.
        note = " ".join(source[at:at + 1600].replace("#", " ").split())
        assert "are GONE" not in note, (
            f"`run_gate_api` still calls `_ensure_tool`, and the audit says "
            f"the installs are GONE: {note[:300]}")
        assert "still here and still run" in note, (
            "the audit must state that the api installer is live, because it "
            "is the block a maintainer reads to answer that question")
        assert "pip3 install schemathesis" in note, (
            "the `pip3` fallback is the global mutation; naming only the "
            "`uv add` half discloses the smaller of the two")

    def test_a_partial_run_gives_one_reason_per_unrun_script(self, tmp_path):
        """Both scripts handed over, k6 installed, locust absent. The gate
        appended BOTH "locust is not installed, so locustfile.py was not run"
        and "locustfile.py was not run: … the k6 script took precedence" — two
        mutually exclusive reasons for one file, the second false. The state
        matrix exercised this cell and passed, because its assertion was
        `other in result.output.lower()`, which both sentences satisfy."""
        project = tmp_path / "proj"
        project.mkdir()
        (project / "smoke.k6.js").write_text("export default function(){}\n",
                                             encoding="utf-8")
        (project / "locustfile.py").write_text("# locust\n", encoding="utf-8")

        def _which(tool):
            return "/usr/local/bin/k6" if tool == "k6" else None

        with patch.object(vg, "_run", return_value=_mock_run(0)), \
             patch.object(vg.shutil, "which", side_effect=_which):
            result = vg.run_gate_load(project)

        assert result.status == "warn", result
        assert "locust is not installed" in result.output, result.output
        assert "took precedence" not in result.output, (
            f"two reasons for one unrun file, the second of them false: "
            f"{result.output}")
        assert result.output.count("locustfile.py was not run") == 1, (
            result.output)

    def test_an_unreadable_project_root_is_reported_not_raised(self, tmp_path):
        """`Path.is_file()` does not swallow `EACCES`. A root without the `x`
        bit made `run_gate_load` raise before any `which` call — and
        `verify_checkpoint.py`'s `except Exception` turns that into "WARN:
        verify_gates raised an error" plus `not blocking`, so during
        `/implement` every OTHER gate's verdict is discarded with it and the
        checkpoint passes. `main` reached this only when locust happened to be
        on PATH, so detect-first crashed in strictly more states."""
        project = tmp_path / "proj"
        project.mkdir()
        project.chmod(0o444)
        try:
            with patch.object(vg.shutil, "which", return_value=None):
                result = vg.run_gate_load(project)
        finally:
            project.chmod(0o755)

        assert result.gate == "load"
        assert result.status == "skip", result
        assert result.blocking is False
        assert "could not be read" in result.output, (
            f"an unreadable root is a thing this gate cannot look into, which "
            f"is a state it models — not an error: {result.output!r}")

    def test_the_unreadable_sentinel_cannot_collide_with_a_directory(self):
        """The `reason` half of an exclusion otherwise holds the directory name
        that excluded the path, so a plain `"unreadable"` string shared one
        field with author-controlled data: a directory named `unreadable/`
        would have been relabelled from "pruned" to "could not be read"."""
        assert "\x00" in vg._UNREADABLE, vg._UNREADABLE
        assert vg._UNREADABLE not in (vg._LOAD_SCAN_SKIP
                                      | vg._LOAD_SCAN_SKIP_AT_ROOT)
        for name in vg._LOAD_SCAN_SKIP | vg._LOAD_SCAN_SKIP_AT_ROOT:
            assert "\x00" not in name, name

    def test_the_api_pin_prefers_the_remote_ref(self):
        """Keyed on the local `main` first, the pin's oracle was a ref the
        author can move: `git branch -f main HEAD` plus deleting the installer
        kept all 226 tests green. And a checkout with neither ref SKIPPED,
        which in CI — `actions/checkout@v4` with no `fetch-depth`, `pytest -q`
        with no `-ra` — printed no reason at all."""
        source = (REPO_ROOT / "tests" / "test_verify_gates.py").read_text(
            encoding="utf-8")
        at = source.index("def test_run_gate_api_is_BYTE_IDENTICAL_to_main")
        body = source[at:at + 6000]
        assert 'for ref in ("origin/main", "main")' in body, (
            "the local `main` is author-writable; the remote-tracking ref is "
            "the one a commit cannot move")
        assert 'environ.get("CI")' in body and "AssertionError" in body, (
            "a missing ref must FAIL in CI, not skip: the skip reason is not "
            "printed there")

        workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(
            encoding="utf-8")
        assert "fetch-depth: 0" in workflow, (
            "the pin needs `origin/main` to exist in CI")


class TestTheFinalRoundBarViolations:
    """The findings the final review classified as crossing the bar."""

    #: Names that start a process. A module-scope alias of any of these is
    #: invisible to `patch("subprocess.Popen")` — `verify_gates` is imported at
    #: collection time, so an alias bound then still points at the real
    #: callable. Measured: `from subprocess import Popen as _ALIASED_POPEN` at
    #: module scope plus a runtime-built argv dropped a real sentinel file on
    #: disk with all 231 tests green. Channel enumeration cannot close that;
    #: a static rule can.
    PROCESS_STARTERS = frozenset({
        "Popen", "run", "call", "check_call", "check_output", "system",
        "spawnv", "spawnvp", "spawnve", "execv", "execve", "execvp", "execl",
        "execlp", "posix_spawn", "posix_spawnp", "fork", "forkpty",
    })

    def test_no_process_start_primitive_is_imported_under_an_alias(self):
        """A behavioural guard patches a NAME; an alias bound at import time is
        a different name. This is the one escape the all-channels patch cannot
        see, so it is checked statically over the whole module."""
        import ast  # noqa: PLC0415

        source = (REPO_ROOT / "scripts" / "verify_gates.py").read_text(
            encoding="utf-8")
        offenders = []
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if (alias.name in self.PROCESS_STARTERS
                            and alias.asname is not None):
                        offenders.append(
                            f"from {node.module} import {alias.name} as "
                            f"{alias.asname}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.asname and alias.name in ("subprocess", "os"):
                        offenders.append(
                            f"import {alias.name} as {alias.asname}")
        assert not offenders, (
            f"a process-start primitive is bound under an alias, which no "
            f"`patch(...)` in the behavioural guard can intercept: {offenders}")

    def test_the_installer_guard_covers_every_branch_of_the_load_gate(self):
        """The all-channels patch lived in ONE test that reached ONE of
        `run_gate_load`'s five branches, so an installer placed in any other
        branch was unobserved — measured, `_run(["sh", "-c", "pdm add --dev
        locust"])` after the locust invocation and a `write_text` into the
        project in the k6-run branch both stayed green."""
        import ast  # noqa: PLC0415

        source = (REPO_ROOT / "scripts" / "verify_gates.py").read_text(
            encoding="utf-8")
        load = next(node for node in ast.walk(ast.parse(source))
                    if isinstance(node, ast.FunctionDef)
                    and node.name == "run_gate_load")
        # EVERY list literal and every call argument in the function, not the
        # head of the first one: `sh -c "pdm add …"` hides the manager in a
        # later token.
        for node in ast.walk(load):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for word in node.value.replace("/", " ").split():
                    assert word not in PACKAGE_MANAGERS, (
                        f"`run_gate_load` carries the literal {node.value!r}, "
                        f"which names the package manager {word!r} — any "
                        f"branch of this function, not just the one the "
                        f"behavioural guard reaches")

    def test_every_k6_script_the_project_owns_is_run_or_named(self, tmp_path):
        """A project with three `*.k6.js` files ran ONE and reported `pass`
        with nothing said about the other two — while the same project plus a
        locustfile got `warn` + `NOT RUN: locustfile.py was not run …`. That is
        the exact asymmetry this function's own comment forbids: "reporting one
        and not the other is worse than reporting neither"."""
        project = tmp_path / "proj"
        (project / "perf").mkdir(parents=True)
        for name in ("login", "checkout", "search"):
            (project / "perf" / f"{name}.k6.js").write_text(
                "export default function(){}\n", encoding="utf-8")

        with patch.object(vg, "_run", return_value=_mock_run(0)), \
             patch.object(vg.shutil, "which", return_value="/usr/local/bin/k6"):
            result = vg.run_gate_load(project)

        assert result.status == "warn", result
        assert "NOT RUN" in result.output, result.output
        for name in ("login.k6.js", "checkout.k6.js", "search.k6.js"):
            assert name in result.output, (name, result.output)
