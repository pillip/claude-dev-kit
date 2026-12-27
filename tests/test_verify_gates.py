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
        assert overrides["unit"] == {"enabled": True, "blocking": True}
        assert overrides["integration"] == {"enabled": True, "blocking": False}
        assert overrides["api"] == {"enabled": False, "blocking": True}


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
        mock_run.return_value = _mock_run(1, "", "no tests ran")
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
        (e2e / "login.yaml").write_text("- tapOn: 'Login'")
        result = vg.run_gate_e2e_mobile(tmp_path)
        assert result.status == "skip"
        assert "auto-install failed" in result.output

    def test_detects_maestro_by_yaml_files(self, tmp_path):
        e2e = tmp_path / "e2e"
        e2e.mkdir()
        (e2e / "login.yaml").write_text("- tapOn: 'Login'")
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
        (e2e / "login.yaml").write_text("- tapOn: 'Login'")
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
        (e2e / "login.yaml").write_text("- tapOn: 'Login'")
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
        (e2e / "login.yaml").write_text("- tapOn: 'Login'")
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
        (e2e / "login.yaml").write_text("- tapOn: 'Login'")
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
        (e2e / "login.yaml").write_text("- tapOn: 'Login'")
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
        mock_run.return_value = _mock_run(1, "", "no tests ran")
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
        import time as _time  # noqa: PLC0415

        with patch.object(vg, "_run") as run:
            started = _time.monotonic()
            vg.run_gate_load(project)
            elapsed = _time.monotonic() - started
        assert run.call_count == 0
        assert elapsed < 1.0, elapsed

    def test_a_locustfile_without_locust_does_not_touch_the_project(
        self, project
    ):
        """`uv add --dev locust` ran with `cwd` set to the project, so a gate
        wrote `pyproject.toml` and `uv.lock` on the issue branch."""
        (project / "locustfile.py").write_text("# flows\n", encoding="utf-8")
        with patch.object(vg, "_run") as run, \
             patch.object(vg.shutil, "which", return_value=None):
            result = vg.run_gate_load(project)
        assert result.status == "skip"
        assert "locust is not installed" in result.output
        for call in run.call_args_list:
            argv = call.args[0] if call.args else []
            assert "add" not in argv, argv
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


class TestTheApiGateDoesNotEditTheProjectEither:
    """The identical `uv add --dev schemathesis` call. ISSUE-147 states the rule
    for the load gate; applying it there and leaving this one is the
    "apply it to every sibling in the same diff" failure."""

    def test_a_missing_schemathesis_skips_instead_of_installing(self, tmp_path):
        (tmp_path / "openapi.yaml").write_text("openapi: 3.0.0\n",
                                               encoding="utf-8")
        with patch.object(vg, "_run") as run, \
             patch.object(vg.shutil, "which", return_value=None):
            result = vg.run_gate_api(tmp_path)
        assert result.status == "skip", result.output
        assert "schemathesis is not installed" in result.output
        for call in run.call_args_list:
            argv = call.args[0] if call.args else []
            assert "add" not in argv, argv

    def test_neither_gate_contains_a_project_editing_installer(self):
        """Source-level, because the two call shapes are what drifted. A
        behavioural test cannot see an installer that is simply never reached in
        the fixture."""
        source = (REPO_ROOT / "scripts" / "verify_gates.py").read_text(
            encoding="utf-8")
        for name in ("run_gate_load", "run_gate_api"):
            body = source[source.index(f"def {name}("):]
            body = body[:body.index("\ndef ", 1)]
            code = "\n".join(line for line in body.splitlines()
                             if not line.strip().startswith("#"))
            for installer in ('["uv", "add"', '"brew", "install"',
                              '"pip3", "install"'):
                assert installer not in code, (
                    f"{name} reaches for {installer} — an installer that "
                    f"edits the project or the machine"
                )
