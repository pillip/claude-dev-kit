"""ISSUE-137 / SPEC-137: the RED leg delivers its scope to the runner when
`scripts.test` is compound.

Before: `npm test -- <scope>` appends the scope to the END of the script, so
`jest | tap-spec` handed it to the formatter, jest ran its default suite, and
npm returned the pipeline's exit 0 — a genuinely failing branch test was
REFUSED. Now a runner that is not the last command is run directly, a shape
no runner can receive the scope in is declined with a stated reason, and a
single command keeps its exact argv.

Measured at real npm: the runners are shell scripts in `node_modules/.bin`
that dump their own "$@" and exit as told; git is mocked, the runner is not.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402

needs_npm = pytest.mark.skipif(
    not (shutil.which("npm") and shutil.which("node")),
    reason="needs real npm and node")

TEST = "tests/feature.test.ts"


def _project(tmp_path: Path, script: str, bins: dict[str, str]) -> Path:
    wt = tmp_path / "wt" / "issue" / "issue-001-slug"
    (wt / "tests").mkdir(parents=True)
    (wt / TEST).write_text('it("x", () => { expect([1].length).toBe(2); });\n')
    (wt / "package.json").write_text(json.dumps(
        {"name": "p", "version": "1.0.0", "scripts": {"test": script}}))
    for name, body in bins.items():
        b = wt / "node_modules" / ".bin" / name
        b.parent.mkdir(parents=True, exist_ok=True)
        b.write_text("#!/bin/sh\n" f'echo "{name}:$*" >> "{wt}/argv.log"\n' + body)
        b.chmod(0o755)
    return wt


def _argv(wt: Path) -> list[str]:
    log = wt / "argv.log"
    return log.read_text().splitlines() if log.exists() else []


def _red(wt: Path, capsys) -> tuple[bool, str, list]:
    """verify_implement_red with git mocked and the runner REAL."""
    real_run = vc._run
    runs: list = []

    def run(cmd, **kw):
        if cmd[:2] == ["git", "worktree"]:
            return subprocess.CompletedProcess(cmd, 0, f"worktree {wt}\n", "")
        if cmd[:2] == ["git", "diff"]:
            return subprocess.CompletedProcess(cmd, 0, f"{TEST}\n", "")
        if cmd[:1] == ["git"]:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        runs.append((list(cmd), kw))
        return real_run(cmd, **kw)

    with patch.object(vc, "_run", side_effect=run), \
         patch.object(vc, "_default_branch", lambda: "main"):
        ok = vc.verify_implement_red("ISSUE-001")
    return ok, capsys.readouterr().out, runs


@pytest.fixture(autouse=True)
def _hermetic_npm_config(tmp_path_factory, monkeypatch):
    """The route asks `npm config get node-options`, which reads the user and
    global `.npmrc` too; a developer's own config must not decide these
    tests (PR #213 review round 6)."""
    # Two files: npm refuses one file loaded as both ("double-loading
    # config"), and exits 1 before running the script.
    d = tmp_path_factory.mktemp("npmrc")
    for level in ("user", "global"):
        (d / level).write_text("")
        monkeypatch.setenv(f"npm_config_{level}config", str(d / level))
    monkeypatch.delenv("npm_config_node_options", raising=False)
    monkeypatch.delenv("NPM_CONFIG_NODE_OPTIONS", raising=False)


FAILS = "exit 1\n"
PASSES = "exit 0\n"
FORMATTER = "cat >/dev/null; exit 0\n"


@needs_npm
@pytest.mark.parametrize("script", [
    "jest | tap-spec", "jest --ci | tap-spec", "jest && tap-spec",
    "jest ; tap-spec", "CI=1 jest | tap-spec", "npx jest | tap-spec"])
def test_a_runner_before_a_formatter_receives_the_scope_and_decides(
        tmp_path, capsys, script):
    """AC 1-2: the genuinely failing branch test certifies RED, and the
    runner's own argv carries the scope."""
    wt = _project(tmp_path, script, {"jest": FAILS, "tap-spec": FORMATTER})
    ok, out, _ = _red(wt, capsys)
    assert ok is True, out
    jest_runs = [a for a in _argv(wt) if a.startswith("jest:")]
    assert jest_runs and jest_runs[-1].endswith(f"./{TEST}")
    assert not any(a.startswith("tap-spec:") for a in _argv(wt))
    assert "run directly" in out


@needs_npm
def test_a_passing_runner_before_a_formatter_still_refuses_RED(tmp_path,
                                                               capsys):
    wt = _project(tmp_path, "jest | tap-spec",
                  {"jest": PASSES, "tap-spec": FORMATTER})
    ok, out, _ = _red(wt, capsys)
    assert ok is False and "tests passed but should fail" in out


@needs_npm
def test_mocha_before_a_formatter_gets_no_flag(tmp_path, capsys):
    wt = _project(tmp_path, "mocha | tap-spec",
                  {"mocha": FAILS, "tap-spec": FORMATTER})
    ok, _, _ = _red(wt, capsys)
    assert ok is True
    assert _argv(wt) == [f"mocha:./{TEST}"]


@needs_npm
@pytest.mark.parametrize("script", ["tsc && jest", "tsc ; jest"])
def test_a_runner_that_is_last_stays_on_npm_and_says_so(tmp_path, capsys,
                                                        script):
    """AC 3, and the disarm direction for a compound row that already works."""
    wt = _project(tmp_path, script, {"jest": FAILS, "tsc": PASSES})
    ok, out, runs = _red(wt, capsys)
    assert ok is True
    assert runs[-1][0][:2] == ["npm", "test"]
    assert "the scope goes to its last command, 'jest', which runs jest" in out
    assert _argv(wt)[-1].endswith(f"./{TEST}")


@needs_npm
def test_an_unrecognised_last_command_is_named_not_claimed(tmp_path, capsys):
    """AC 3: `./a.sh && ./b.sh` — the gate says which command received the
    scope and does not claim it is the runner."""
    wt = _project(tmp_path, "pre-step && run-suite",
                  {"pre-step": PASSES, "run-suite": FAILS})
    ok, out, runs = _red(wt, capsys)
    assert runs[-1][0][:2] == ["npm", "test"]
    assert ("the scope goes to its last command, 'run-suite', which the kit "
            "cannot identify as the test runner") in out


@needs_npm
@pytest.mark.parametrize("script,why", [
    ("(jest)", "subshell"), ("(cd . && jest)", "subshell"),
    ("tsc ; (jest)", "subshell")])
def test_shapes_no_runner_can_be_scoped_in_are_declined_plainly(
        tmp_path, capsys, script, why):
    """AC 4: no raw shell error — a stated, inconclusive refusal, and no
    runner is spawned."""
    wt = _project(tmp_path, script, {"jest": FAILS, "tap-spec": FORMATTER})
    ok, out, runs = _red(wt, capsys)
    assert ok is False
    assert why in out and "inconclusive" in out and "ISSUE-137" in out
    assert not runs and _argv(wt) == []


@needs_npm
@pytest.mark.parametrize("script", [
    "jest", "jest --ci", "jest > out.txt", "jest 2>&1", "FOO=1 jest",
    'jest --testPathPattern="a|b"', "echo $(date) | jest"])
def test_a_single_command_keeps_its_exact_argv(tmp_path, capsys, script):
    """AC 5: the disarm direction — byte-identical to before, no new note."""
    wt = _project(tmp_path, script, {"jest": FAILS})
    ok, out, runs = _red(wt, capsys)
    cmd, kw = runs[-1]
    assert cmd == ["npm", "test", "--", "--passWithNoTests", f"./{TEST}"]
    assert "env" not in kw
    assert "compound" not in out


@pytest.mark.parametrize("script,route", [
    ("jest", "npm"), ("jest | tap-spec", "direct"), ("tsc && jest", "npm"),
    ("jest && mocha", "npm"), ("jest | vitest", "npm"),
    ("jest | mocha | tap", "npm"), ("jest | other | tap", "direct"),
    ("jest && vitest | tap", "npm"), ("(jest)", "cannot"), ("jest ;", "npm"),
    # PR #213 review
    ("(cd web && npm ci) ; jest", "npm"), ("cd pkg && jest | tap-spec", "npm"),
    ("tsc && jest | tap-spec", "npm"), ("(jest) | tap-spec", "npm"),
    ("jest --maxWorkers=$JOBS | tap-spec", "npm"),
    ("mocha test/*.spec.js | tap-spec", "npm"), ("jest ~/x | tap-spec", "npm"),
    ("jest --ci | tap-spec", "direct"),
    # PR #213 review round 2: each falls back to npm, never to a refusal
    ("jest > out.txt | tap-spec", "npm"), ("jest 2>err.log && echo done", "npm"),
    ('jest -t "<Button> renders" | tap-spec', "npm"),
    ("jest {a,b}.test.js | tap", "npm"), ('jest -t "x 2>&1 y" | tap-spec', "npm"),
    # ISSUE-174: a trailing separator no longer hides a first-command runner
    ("jest | tap-spec\n", "direct"), ("jest | tap-spec ;", "direct"),
    ("jest | tap-spec\n\n", "direct"), ("mocha ;", "npm"),
    ("tsc && jest ;", "npm"), ("jest $X | tap-spec ;", "npm"),
    ("jest\n\n", "npm"), ("jest ; ;", "npm"), ("jest | tap ; ;", "direct"),
    # PR #213 review round 3: words that do not re-join verbatim keep npm
    ('NODE_OPTIONS="--a --b" jest | tap-spec', "npm"),
    ("jest --json>out.json | tap-spec", "npm"), ('jest -t "&&" | tap-spec', "npm"),
    ("jest -t '|' | tap-spec", "npm"), ("jest a\\ b | tap-spec", "npm"),
    ("NODE_OPTIONS=--a jest --ci=true | tap-spec", "direct"),
    ("jest 2>&1 | tap-spec", "npm"), ("jest &> out | tap-spec", "npm"),
    # PR #213 review round 5: a first runner before a trailing subshell runs
    # directly; with a fallback reason, the trailing subshell still declines
    ("jest && (echo done)", "direct"), ("jest | (tap-spec)", "direct"),
    ("jest $X && (echo done)", "cannot"),
    ("(cd pkg && (jest))", "cannot"), ("(jest);", "npm"),
    ("jest &&(tap)", "direct"),
    ("jest\n", "npm"), ("a && b", "npm"), ("echo $(x) | jest", "npm"),
    ('jest "unterminated', "npm"), ("", "npm"),
])
def test_the_route_table(tmp_path, script, route):
    """Pure: npm's config is pinned to unset, so the table needs no npm."""
    (tmp_path / "package.json").write_text(json.dumps(
        {"scripts": {"test": script}}))
    with patch.object(vc, "_npm_node_options", return_value=""), \
         patch.object(vc, "_npm_script_shell", return_value=""):
        assert vc._red_npm_route(tmp_path)[0] == route


def test_an_unreadable_package_json_keeps_npm(tmp_path):
    (tmp_path / "package.json").write_text("{")
    assert vc._red_npm_route(tmp_path) == ("npm", None, "")


def test_two_earlier_runners_keep_npm(tmp_path):
    """Exactly one earlier runner moves the route; two is ambiguous."""
    (tmp_path / "package.json").write_text(json.dumps(
        {"scripts": {"test": "jest | vitest run | tap-spec"}}))
    assert vc._red_npm_route(tmp_path)[0] == "npm"


@needs_npm
def test_a_runner_installed_in_an_ancestor_folder_is_found(tmp_path, capsys):
    """PR #213 review: npm puts every ancestor's node_modules/.bin on PATH;
    the kit's worktrees sit under the main checkout, which holds the deps."""
    wt = _project(tmp_path, "jest | tap-spec", {})
    for name, body in (("jest", FAILS), ("tap-spec", FORMATTER)):
        b = tmp_path / "node_modules" / ".bin" / name
        b.parent.mkdir(parents=True, exist_ok=True)
        b.write_text("#!/bin/sh\n" f'echo "{name}:$*" >> "{wt}/argv.log"\n' + body)
        b.chmod(0o755)
    ok, out, _ = _red(wt, capsys)
    assert ok is True, out
    assert _argv(wt) == [f"jest:--passWithNoTests ./{TEST}"]


@needs_npm
def test_an_earlier_subshell_before_a_last_runner_still_runs_on_npm(
        tmp_path, capsys):
    wt = _project(tmp_path, "(cd . && true) ; jest", {"jest": FAILS})
    ok, out, runs = _red(wt, capsys)
    assert ok is True, out
    assert runs[-1][0][:2] == ["npm", "test"]


@pytest.mark.parametrize("hook", ["pretest", "posttest"])
def test_a_lifecycle_hook_keeps_npm(tmp_path, hook):
    """PR #213 review round 2: a direct run would skip the hook, and a suite
    failing for want of it would read as RED."""
    (tmp_path / "package.json").write_text(json.dumps(
        {"scripts": {"test": "jest | tap-spec", hook: "node gen.js"}}))
    route, _, note = vc._red_npm_route(tmp_path)
    assert route == "npm" and f"scripts.{hook}" in note


@needs_npm
def test_a_redirected_first_runner_keeps_todays_verdict(tmp_path, capsys):
    """PR #213 review round 2: 0.13.3 certified this through npm; it must
    not become a refusal."""
    wt = _project(tmp_path, "jest 2>err.log && echo done", {"jest": FAILS})
    ok, out, runs = _red(wt, capsys)
    assert ok is True, out
    assert runs[-1][0][:2] == ["npm", "test"]


@needs_npm
def test_the_direct_shell_is_not_taken_from_node_modules(tmp_path, capsys):
    wt = _project(tmp_path, "jest | tap-spec",
                  {"jest": FAILS, "tap-spec": FORMATTER, "sh": "exit 0\n"})
    ok, out, runs = _red(wt, capsys)
    assert ok is True, out
    assert runs[-1][0][0] != "sh" and Path(runs[-1][0][0]).name == "sh"
    assert not any(a.startswith("sh:") for a in _argv(wt))


@needs_npm
@pytest.mark.parametrize("script,runner,verdict", [
    ("jest ;", "jest", False), ("jest &", "jest", False),
    ("jest\n", "jest", False), ("mocha ;", "mocha", True),
    ("mocha\n", "mocha", True), ("mocha &", "mocha", True)])
def test_a_trailing_separator_keeps_the_verdict_0_13_3_gave(
        tmp_path, capsys, script, runner, verdict):
    """Measured against 0.13.3's own module (PR #213 review rounds 3-4): jest
    gets the flag first and npm runs it as a command, exit 127, a FAIL;
    mocha gets none, its whole suite runs and fails, and `; ./a.test.ts`
    exits 126, a PASS. Both stay on npm, and the note says where the scope
    went."""
    wt = _project(tmp_path, script, {runner: FAILS})
    ok, out, runs = _red(wt, capsys)
    assert ok is verdict, out
    assert runs[-1][0][:2] == ["npm", "test"]
    assert "no command receives it" in out


@needs_npm
def test_npm_node_options_keep_npm(tmp_path):
    """PR #213 review round 5: npm passes `.npmrc` node-options to the script
    as NODE_OPTIONS; a direct run would not, and an ESM jest that crashes
    without it would read as RED."""
    (tmp_path / "package.json").write_text(json.dumps(
        {"name": "p", "version": "1.0.0",
         "scripts": {"test": "jest | tap-spec"}}))
    (tmp_path / ".npmrc").write_text("node-options=--experimental-vm-modules\n")
    route, _, note = vc._red_npm_route(tmp_path)
    assert route == "npm" and "node-options" in note


def test_npm_that_cannot_be_asked_keeps_npm(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps(
        {"scripts": {"test": "jest | tap-spec"}}))
    with patch.object(vc, "_npm_node_options", return_value=None):
        route, _, note = vc._red_npm_route(tmp_path)
    assert route == "npm" and "could not read" in note


@pytest.mark.parametrize("stdout,want", [
    ("null\n", ""), ("undefined\n", ""), ("\n", ""),
    ("--experimental-vm-modules\n", "--experimental-vm-modules")])
def test_the_node_options_reading(tmp_path, stdout, want):
    done = subprocess.CompletedProcess([], 0, stdout, "")
    with patch.object(vc.subprocess, "run", return_value=done):
        assert vc._npm_node_options(tmp_path) == want
    with patch.object(vc.subprocess, "run",
                      return_value=subprocess.CompletedProcess([], 1, "", "")):
        assert vc._npm_node_options(tmp_path) is None
    with patch.object(vc.subprocess, "run", side_effect=OSError("no npm")):
        assert vc._npm_node_options(tmp_path) is None


@needs_npm
@pytest.mark.parametrize("script,runner", [
    ("jest | tap-spec\n", "jest"), ("jest | tap-spec ;", "jest"),
    ("jest && tap-spec &", "jest"), ("mocha | tap-spec ;", "mocha")])
def test_a_runner_before_a_formatter_and_a_trailing_separator_receives_the_scope(
        tmp_path, capsys, script, runner):
    """ISSUE-174 AC 1: the trailing separator returned npm's route before
    the first-command runner was decided, so npm ran the scope as a command
    of its own (127 for jest, 126 for mocha) and the pipeline masked the
    runner's status. The empty last command is dropped and the runner runs
    directly, measured at real npm."""
    wt = _project(tmp_path, script, {runner: FAILS, "tap-spec": FORMATTER})
    ok, out, runs = _red(wt, capsys)
    assert ok is True, out
    assert Path(runs[-1][0][0]).name == "sh", runs[-1][0]
    got = [a for a in _argv(wt) if a.startswith(f"{runner}:")]
    assert got and got[-1].endswith(f"./{TEST}"), _argv(wt)
    assert "no command receives it" in out and "run directly" in out


def test_npms_script_shell_keeps_npm(tmp_path):
    """ISSUE-174 AC 3: npm runs the script in its `script-shell`; a direct
    run in `sh` is only known to match npm's default."""
    (tmp_path / "package.json").write_text(json.dumps(
        {"name": "p", "version": "1.0.0", "scripts": {"test": "jest | tap-spec"}}))
    with patch.object(vc, "_npm_script_shell", return_value="/bin/bash"), \
         patch.object(vc, "_npm_node_options", return_value=""):
        route, _, note = vc._red_npm_route(tmp_path)
    assert route == "npm" and "script-shell" in note and "/bin/bash" in note


@needs_npm
def test_the_script_shell_is_read_through_npm(tmp_path):
    (tmp_path / ".npmrc").write_text("script-shell=/bin/bash\n")
    assert vc._npm_script_shell(tmp_path) == "/bin/bash"
    (tmp_path / ".npmrc").write_text("")
    assert vc._npm_script_shell(tmp_path) == ""


@pytest.mark.parametrize("patches,want", [
    ({"which": None}, "would need an `sh` on PATH, and there is none"),
    ({"script_shell": None}, "could not read")], ids=["no sh", "npm unreadable"])
def test_no_sh_or_an_unreadable_npm_keeps_npm_and_says_why(tmp_path, patches, want):
    """ISSUE-174 AC 3: with no `sh` the direct route said the runner "could
    not be executed"; it now keeps npm's route and names the reason."""
    (tmp_path / "package.json").write_text(json.dumps(
        {"scripts": {"test": "jest | tap-spec"}}))
    which = (lambda name: None) if "which" in patches else vc.shutil.which
    with patch.object(vc.shutil, "which", side_effect=which), \
         patch.object(vc, "_npm_script_shell",
                      return_value=patches.get("script_shell", "")), \
         patch.object(vc, "_npm_node_options", return_value=""):
        route, _, note = vc._red_npm_route(tmp_path)
    assert route == "npm" and want in note, note


@pytest.mark.parametrize("script", ["tsc && jest ;", "jest ;", "jest $X | tap ;"])
def test_a_trailing_separator_not_run_directly_says_no_command_receives_it(
        tmp_path, script):
    """Not "the scope goes to its last command": npm runs it as a command of
    its own after the script."""
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"test": script}}))
    with patch.object(vc, "_npm_node_options", return_value=""), \
         patch.object(vc, "_npm_script_shell", return_value=""):
        route, _, note = vc._red_npm_route(tmp_path)
    assert route == "npm" and "no command receives it" in note, note


@pytest.mark.parametrize("platform", ["win32", "cygwin", "msys"])
@pytest.mark.parametrize("script", ["jest | tap-spec", "jest | tap-spec ;"])
def test_windows_keeps_npm_whatever_sh_is_on_path(tmp_path, platform, script):
    """PR #217 review: npm runs scripts in cmd.exe on Windows with
    `script-shell` unset, so a Git Bash `sh` on PATH is not npm's shell —
    from an MSYS2 or Cygwin Python too. With a trailing separator, the
    reason is still printed."""
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"test": script}}))
    with patch.object(vc.sys, "platform", platform), \
         patch.object(vc.shutil, "which", return_value="C:/Git/usr/bin/sh.exe"), \
         patch.object(vc, "_npm_script_shell", return_value=""), \
         patch.object(vc, "_npm_node_options", return_value=""):
        route, _, note = vc._red_npm_route(tmp_path)
    assert route == "npm" and "cmd.exe" in note, note


@pytest.mark.parametrize("script", ["jest | tap-spec ;", "jest | tap-spec\n"])
def test_a_trailing_separator_still_names_why_the_runner_is_not_run_directly(
        tmp_path, script):
    """PR #217 review round 2: the trailing note replaced the reason."""
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"test": script}}))
    with patch.object(vc, "_npm_script_shell", return_value="/bin/bash"), \
         patch.object(vc, "_npm_node_options", return_value=""):
        route, _, note = vc._red_npm_route(tmp_path)
    assert route == "npm", note
    assert "no command receives it" in note and "script-shell" in note, note
