import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "project" / ".claude" / "hooks" / "autotest.py"


def run_hook(payload: dict) -> dict | None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
    )
    stdout = result.stdout.strip()
    if stdout:
        return json.loads(stdout)
    return None


class TestPythonTestDiscovery:
    def test_runs_test_file_directly(self):
        """When editing a test file itself, it should run that file."""
        with tempfile.TemporaryDirectory() as td:
            test_file = Path(td) / "test_example.py"
            test_file.write_text("def test_pass(): assert True\n")

            payload = {
                "tool_name": "Write",
                "tool_input": {"file_path": str(test_file)},
            }
            out = run_hook(payload)
            # Test should pass, so no block
            assert out is None

    def test_finds_corresponding_test(self):
        """When editing src/module.py, should find tests/test_module.py."""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src_dir = td / "src"
            src_dir.mkdir()
            tests_dir = td / "tests"
            tests_dir.mkdir()

            src_file = src_dir / "calculator.py"
            src_file.write_text("def add(a, b): return a + b\n")

            test_file = tests_dir / "test_calculator.py"
            test_file.write_text("def test_add(): assert 1 + 1 == 2\n")

            payload = {
                "tool_name": "Edit",
                "tool_input": {"file_path": str(src_file)},
            }
            out = run_hook(payload)
            assert out is None

    def test_blocks_on_failing_test(self):
        """When the corresponding test fails, should block."""
        with tempfile.TemporaryDirectory() as td:
            test_file = Path(td) / "test_broken.py"
            test_file.write_text("def test_fail(): assert False\n")

            payload = {
                "tool_name": "Write",
                "tool_input": {"file_path": str(test_file)},
            }
            out = run_hook(payload)
            assert out is not None
            assert out["decision"] == "block"
            assert "Test failed" in out["reason"]

    def test_skips_when_no_test_found(self):
        """When no corresponding test exists, should not block."""
        with tempfile.TemporaryDirectory() as td:
            src_file = Path(td) / "orphan_module.py"
            src_file.write_text("x = 1\n")

            payload = {
                "tool_name": "Write",
                "tool_input": {"file_path": str(src_file)},
            }
            out = run_hook(payload)
            assert out is None


class TestSkipFiles:
    def test_skips_json(self):
        payload = {
            "tool_name": "Write",
            "tool_input": {"file_path": "/tmp/config.json"},
        }
        out = run_hook(payload)
        assert out is None

    def test_skips_markdown(self):
        payload = {
            "tool_name": "Write",
            "tool_input": {"file_path": "/tmp/README.md"},
        }
        out = run_hook(payload)
        assert out is None

    def test_skips_toml(self):
        payload = {
            "tool_name": "Write",
            "tool_input": {"file_path": "/tmp/pyproject.toml"},
        }
        out = run_hook(payload)
        assert out is None

    def test_skips_css(self):
        payload = {
            "tool_name": "Write",
            "tool_input": {"file_path": "/tmp/styles.css"},
        }
        out = run_hook(payload)
        assert out is None


class TestJSTestDiscovery:
    def test_runs_test_file_directly(self):
        """When editing a .test.ts file, it should try to run it (skip if no runner)."""
        with tempfile.TemporaryDirectory() as td:
            test_file = Path(td) / "app.test.js"
            test_file.write_text("test('pass', () => expect(true).toBe(true));\n")

            payload = {
                "tool_name": "Write",
                "tool_input": {"file_path": str(test_file)},
            }
            # Without jest/vitest installed, should skip gracefully
            out = run_hook(payload)
            # Either None (no runner) or a result - should not crash
            assert out is None or "decision" in out

    def test_finds_test_file_for_source(self):
        """When editing app.ts, should look for app.test.ts."""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = td / "app.ts"
            src.write_text("export const x = 1;\n")
            test = td / "app.test.ts"
            test.write_text("test('x', () => {});\n")

            payload = {
                "tool_name": "Edit",
                "tool_input": {"file_path": str(src)},
            }
            # Without jest/vitest installed, should skip gracefully
            out = run_hook(payload)
            assert out is None or "decision" in out


class TestRelatedPythonTestDiscovery:
    """Tests for find_related_python_tests() — multi-file test discovery."""

    def test_finds_test_that_imports_module(self):
        """Should find test files that reference the edited module."""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src_dir = td / "src"
            src_dir.mkdir()
            tests_dir = td / "tests"
            tests_dir.mkdir()
            (td / "pyproject.toml").write_text("[tool.pytest]\n")

            # Source file
            src_file = src_dir / "user.py"
            src_file.write_text("class User: pass\n")

            # Test that references 'user'
            (tests_dir / "test_user_service.py").write_text(
                "from src.user import User\ndef test_user(): assert True\n"
            )
            # Unrelated test
            (tests_dir / "test_other.py").write_text(
                "def test_other(): assert True\n"
            )

            # Import the module to test
            sys.path.insert(0, str(SCRIPT.parent))
            import importlib
            import autotest
            importlib.reload(autotest)

            results = autotest.find_related_python_tests(str(src_file))
            assert len(results) == 1
            assert "test_user_service.py" in results[0]

    def test_returns_empty_when_no_tests_dir(self):
        """Should return empty list when no tests/ directory exists."""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src_file = td / "standalone.py"
            src_file.write_text("x = 1\n")

            sys.path.insert(0, str(SCRIPT.parent))
            import importlib
            import autotest
            importlib.reload(autotest)

            results = autotest.find_related_python_tests(str(src_file))
            assert results == []


class TestRelatedJSTestDiscovery:
    """Tests for find_related_js_tests() — multi-file JS test discovery."""

    def test_finds_test_that_references_module(self):
        """Should find .test.ts files that reference the edited module name."""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "package.json").write_text('{"name": "test"}\n')

            src_file = td / "utils.ts"
            src_file.write_text("export const helper = () => {};\n")

            test_file = td / "utils.test.ts"
            test_file.write_text(
                "import { helper } from './utils';\n"
                "test('helper', () => expect(helper()).toBe(undefined));\n"
            )

            sys.path.insert(0, str(SCRIPT.parent))
            import importlib
            import autotest
            importlib.reload(autotest)

            results = autotest.find_related_js_tests(str(src_file))
            assert len(results) == 1
            assert "utils.test.ts" in results[0]


class TestMultiFileTestExecution:
    """Tests for the enhanced main() that runs multiple related tests."""

    def test_runs_multiple_related_tests(self):
        """When editing a source file with multiple related tests, all should run."""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            tests_dir = td / "tests"
            tests_dir.mkdir()
            (td / "pyproject.toml").write_text("[tool.pytest]\n")

            # Source module
            src_file = td / "calculator.py"
            src_file.write_text("def add(a, b): return a + b\n")

            # Direct corresponding test (no imports, standalone)
            (tests_dir / "test_calculator.py").write_text(
                "def test_add(): assert 1 + 1 == 2\n"
            )
            # Another test that references 'calculator' in its content
            (tests_dir / "test_math_utils.py").write_text(
                "# tests calculator module\n"
                "def test_calculator_add_via_utils(): assert 2 + 3 == 5\n"
            )

            payload = {
                "tool_name": "Write",
                "tool_input": {"file_path": str(src_file)},
            }
            out = run_hook(payload)
            # Both tests should pass, so no block
            assert out is None

    def test_blocks_if_any_related_test_fails(self):
        """If any related test fails, should block."""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            tests_dir = td / "tests"
            tests_dir.mkdir()
            (td / "pyproject.toml").write_text("[tool.pytest]\n")

            src_file = td / "calculator.py"
            src_file.write_text("def add(a, b): return a + b\n")

            # Passing direct test
            (tests_dir / "test_calculator.py").write_text(
                "def test_add(): assert 1 + 1 == 2\n"
            )
            # Failing related test (references 'calculator' in content)
            (tests_dir / "test_calculator_edge.py").write_text(
                "# tests calculator edge cases\n"
                "def test_calculator_fail(): assert False\n"
            )

            payload = {
                "tool_name": "Write",
                "tool_input": {"file_path": str(src_file)},
            }
            out = run_hook(payload)
            assert out is not None
            assert out["decision"] == "block"


class TestE2EFrameworkDetection:
    """Tests for detect_e2e_framework() — E2E framework detection."""

    def test_detects_playwright_spec(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import importlib
        import autotest
        importlib.reload(autotest)

        assert autotest.detect_e2e_framework("tests/e2e/login.spec.ts") == "playwright"

    def test_detects_cypress(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import importlib
        import autotest
        importlib.reload(autotest)

        assert autotest.detect_e2e_framework("cypress/e2e/login.cy.ts") == "cypress"

    def test_detects_maestro_yaml(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import importlib
        import autotest
        importlib.reload(autotest)

        assert autotest.detect_e2e_framework("e2e/login-flow.yaml") == "maestro"

    def test_detects_detox(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import importlib
        import autotest
        importlib.reload(autotest)

        assert autotest.detect_e2e_framework("e2e/login.test.ts") == "detox"

    def test_returns_none_for_regular_file(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import importlib
        import autotest
        importlib.reload(autotest)

        assert autotest.detect_e2e_framework("src/utils.py") is None


class TestE2ETestDiscovery:
    """Tests for find_e2e_tests() — E2E test file discovery."""

    def test_finds_playwright_tests(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "package.json").write_text('{"name": "test"}\n')
            e2e_dir = td / "tests" / "e2e"
            e2e_dir.mkdir(parents=True)
            (e2e_dir / "login.spec.ts").write_text("test('login', () => {});\n")

            src_file = td / "src" / "auth.ts"
            src_file.parent.mkdir()
            src_file.write_text("export const login = () => {};\n")

            sys.path.insert(0, str(SCRIPT.parent))
            import importlib
            import autotest
            importlib.reload(autotest)

            results = autotest.find_e2e_tests(str(src_file))
            assert len(results) >= 1
            assert any("login.spec.ts" in r[0] for r in results)
            assert any(r[1] == "playwright" for r in results)

    def test_returns_empty_when_no_e2e_dir(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "package.json").write_text('{"name": "test"}\n')
            src_file = td / "src" / "utils.ts"
            src_file.parent.mkdir()
            src_file.write_text("export const x = 1;\n")

            sys.path.insert(0, str(SCRIPT.parent))
            import importlib
            import autotest
            importlib.reload(autotest)

            results = autotest.find_e2e_tests(str(src_file))
            assert results == []


class TestNonTargetTools:
    def test_ignores_bash(self):
        payload = {
            "tool_name": "Bash",
            "tool_input": {"command": "echo hello"},
        }
        out = run_hook(payload)
        assert out is None


class TestFindJsRunner:
    def _load(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import importlib
        import autotest
        importlib.reload(autotest)
        return autotest

    def test_prefers_local_vitest_bin(self):
        autotest = self._load()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            bin_dir = root / "node_modules" / ".bin"
            bin_dir.mkdir(parents=True)
            (bin_dir / "vitest").write_text("#!/bin/sh\n")
            (root / "package.json").write_text('{"devDependencies": {"vitest": "^1"}}')
            test_file = root / "src" / "a.test.ts"
            test_file.parent.mkdir()
            test_file.write_text("test('x', () => {})\n")

            runner = autotest.find_js_runner(str(test_file))
            assert runner is not None
            assert runner[0].endswith(os.path.join("node_modules", ".bin", "vitest"))
            assert runner[1] == "run"

    def test_no_jest_fallback_for_vitest_project(self):
        # vitest declared but no local bin and no global vitest/jest:
        # must NOT fall back to `npx jest` (would mis-run TS/ESM tests).
        autotest = self._load()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "package.json").write_text('{"devDependencies": {"vitest": "^1"}}')
            test_file = root / "a.test.ts"
            test_file.write_text("test('x', () => {})\n")

            import shutil as _sh
            from unittest.mock import patch

            def fake_which(name):
                return "/usr/bin/npx" if name == "npx" else None

            with patch.object(_sh, "which", side_effect=fake_which):
                runner = autotest.find_js_runner(str(test_file))
            # Should choose npx vitest, never npx jest.
            assert runner == ["/usr/bin/npx", "vitest", "run"]


class TestNewFailingTestIsNotABlock:
    """ISSUE-194: a failing test that HEAD does not have is the RED step's
    expected result, reported as information. A committed one still blocks."""

    @staticmethod
    def _git(cwd, *args):
        subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                       env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"})

    def _repo(self, td: Path) -> Path:
        for args in (("init", "-q"), ("config", "user.email", "p@e"),
                     ("config", "user.name", "p"), ("config", "commit.gpgsign", "false")):
            self._git(td, *args)
        (td / "tests").mkdir()
        (td / "tests" / "test_keep.py").write_text("def test_keep(): assert True\n")
        self._git(td, "add", "-A")
        self._git(td, "commit", "-qm", "init")
        return td

    def test_an_untracked_failing_test_is_reported_without_blocking(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._repo(Path(td))
            new = root / "tests" / "test_new_feature.py"
            new.write_text("def test_new(): assert False\n")
            out = run_hook({"tool_name": "Write", "tool_input": {"file_path": str(new)}})
            assert out is not None
            assert "decision" not in out, out
            ctx = out["hookSpecificOutput"]["additionalContext"]
            assert out["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
            assert ctx.startswith(f"New test failing (not in HEAD): {new}.")

    def test_an_added_but_uncommitted_failing_test_is_reported_without_blocking(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._repo(Path(td))
            new = root / "tests" / "test_new_feature.py"
            new.write_text("def test_new(): assert False\n")
            self._git(root, "add", "-A")
            out = run_hook({"tool_name": "Edit", "tool_input": {"file_path": str(new)}})
            assert "decision" not in out, out

    def test_a_committed_failing_test_still_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._repo(Path(td))
            old = root / "tests" / "test_keep.py"
            old.write_text("def test_keep(): assert False\n")
            out = run_hook({"tool_name": "Edit", "tool_input": {"file_path": str(old)}})
            assert out["decision"] == "block"
            assert out["reason"].startswith("Test failed:")

    def test_outside_a_git_repo_a_failing_test_still_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "tests").mkdir()
            new = td / "tests" / "test_new_feature.py"
            new.write_text("def test_new(): assert False\n")
            out = run_hook({"tool_name": "Write", "tool_input": {"file_path": str(new)}})
            assert out["decision"] == "block"

    def test_a_repo_with_no_commit_still_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._git(root, "init", "-q")
            (root / "tests").mkdir()
            new = root / "tests" / "test_new_feature.py"
            new.write_text("def test_new(): assert False\n")
            out = run_hook({"tool_name": "Write", "tool_input": {"file_path": str(new)}})
            assert out["decision"] == "block"

    def test_a_new_failing_test_does_not_hide_a_committed_one_the_edit_broke(self):
        """Review of PR #247: the primary (new) test ran first, was downgraded,
        and the loop returned — so the committed test the edit broke was never
        reported."""
        with tempfile.TemporaryDirectory() as td:
            root = self._repo(Path(td))
            (root / "calculator.py").write_text("def add(a, b): return a + b\n")
            (root / "tests" / "test_calculator_edge.py").write_text(
                "# tests calculator edge cases\n"
                "def test_calculator_edge(): assert 1 + 1 == 2\n")
            self._git(root, "add", "-A")
            self._git(root, "commit", "-qm", "edge")
            # The edit breaks the committed test; a new RED test also fails.
            (root / "tests" / "test_calculator_edge.py").write_text(
                "# tests calculator edge cases\n"
                "def test_calculator_edge(): assert False\n")
            (root / "tests" / "test_calculator.py").write_text(
                "def test_add(): assert False\n")
            out = run_hook({"tool_name": "Edit",
                            "tool_input": {"file_path": str(root / "calculator.py")}})
            assert out["decision"] == "block", out
            assert "test_calculator_edge.py" in out["reason"]

    def test_a_renamed_committed_test_still_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._repo(Path(td))
            self._git(root, "mv", "tests/test_keep.py", "tests/test_kept.py")
            moved = root / "tests" / "test_kept.py"
            moved.write_text("def test_keep(): assert False\n")
            out = run_hook({"tool_name": "Edit", "tool_input": {"file_path": str(moved)}})
            assert out["decision"] == "block", out

    def test_a_renamed_committed_test_in_a_non_ascii_directory_still_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._repo(Path(td))
            (root / "tests" / "한글").mkdir()
            (root / "tests" / "한글" / "test_k.py").write_text("def test_k(): assert True\n")
            self._git(root, "add", "-A")
            self._git(root, "commit", "-qm", "k")
            self._git(root, "mv", "tests/한글/test_k.py", "tests/한글/test_k2.py")
            moved = root / "tests" / "한글" / "test_k2.py"
            moved.write_text("def test_k(): assert False\n")
            out = run_hook({"tool_name": "Edit", "tool_input": {"file_path": str(moved)}})
            assert out["decision"] == "block", out
