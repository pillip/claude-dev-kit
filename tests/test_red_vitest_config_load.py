"""ISSUE-187 / SPEC-187: a vitest config that cannot load because a DECLARED
dependency is not installed ran no test, and is not RED. The same output
from a package the branch is adding, or from an unwritten file, stays RED.

`BLOCK` is the output of vitest 4.1.10 for a config importing a package
that is not installed (measured 2027-01-01, npm 11.5.2, node v22.18.0).
`test_real_*` run the real runner when `KIT_VITEST_NODE_MODULES` names a
`node_modules` holding vitest, and skip otherwise.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402

RULE = "\u23af" * 7 + " Startup Error " + "\u23af" * 8
OWN = "tests/feature.test.js"


def block(config: Path | str, name: str = "left-out") -> str:
    return (f"failed to load config from {config}\n\n{RULE}\n"
            f"Error [ERR_MODULE_NOT_FOUND]: Cannot find package '{name}' imported "
            "from /x/node_modules/.vite-temp/vitest.config.js.timestamp-1.mjs\n"
            "    at Object.getPackageJSONURL (node:internal/modules/package_json_reader:255:9)\n")


def project(tmp_path: Path, pkg: dict | None = None, files: dict | None = None) -> Path:
    wt = tmp_path / "wt"
    wt.mkdir()
    (wt / "package.json").write_text(json.dumps(
        {"name": "p", "devDependencies": {"left-out": "^1.0.0"}} if pkg is None else pkg))
    for rel, source in (files or {}).items():
        path = wt / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
    return wt


def refusal(wt: Path, output: str, **kw):
    kw.setdefault("config_load", True)
    return vc._npm_red_refusal(output, (), wt, **kw)


# ── the rule, clause by clause (SPEC-187 Decision 1-7) ────────────────────

def test_a_declared_package_that_is_not_installed_is_a_run_with_no_test(tmp_path):
    wt = project(tmp_path)
    config = wt / "vitest.config.js"
    assert refusal(wt, "\n> p test\n> vitest run\n\n" + block(config)) == (
        "no-run", f"failed to load config from {config} \u2014 Cannot find package 'left-out'")


@pytest.mark.parametrize("table", ["dependencies", "devDependencies",
                                   "peerDependencies", "optionalDependencies"])
def test_each_dependency_table_declares(tmp_path, table):
    wt = project(tmp_path, {"name": "p", table: {"@acme/left-out": "~2.1"}})
    found = refusal(wt, block(wt / "vitest.config.ts", "@acme/left-out"))
    assert found is not None and found[0] == "no-run"


def test_it_is_read_only_for_one_vitest_command(tmp_path):
    """Clause 6: beside another command, that one may have failed the
    branch's test without a line the kit reads."""
    wt = project(tmp_path)
    assert refusal(wt, block(wt / "vitest.config.js"), config_load=False) is None
    assert vc._npm_red_refusal(block(wt / "vitest.config.js"), (), wt) is None


def test_an_undeclared_package_keeps_the_verdict(tmp_path):
    """It may be a package the branch is about to add."""
    wt = project(tmp_path, {"name": "p", "devDependencies": {"other": "^1"}})
    assert refusal(wt, block(wt / "vitest.config.js")) is None


@pytest.mark.parametrize("spec", ["workspace:*", "workspace:^", "file:../plugin",
                                  "link:./packages/plugin", "portal:./p",
                                  "./packages/plugin", "../plugin", "/abs/plugin",
                                  "~/plugin"])
def test_a_local_protocol_or_path_keeps_the_verdict(tmp_path, spec):
    wt = project(tmp_path, {"name": "p", "devDependencies": {"left-out": spec}})
    assert refusal(wt, block(wt / "vitest.config.js")) is None


@pytest.mark.parametrize("spec", ["^1.0.0", "~2.1", "1.2.3", "*", ">=1 <3", "latest",
                                  ".5", "npm:other@^1", "github:acme/left-out"])
def test_a_range_tag_or_remote_source_is_a_declaration(tmp_path, spec):
    wt = project(tmp_path, {"name": "p", "devDependencies": {"left-out": spec}})
    assert refusal(wt, block(wt / "vitest.config.js")) is not None


@pytest.mark.parametrize("value", [None, 1, {"version": "1"}, ""])
def test_a_declaration_that_is_not_a_range_keeps_the_verdict(tmp_path, value):
    wt = project(tmp_path, {"name": "p", "devDependencies": {"left-out": value}})
    assert refusal(wt, block(wt / "vitest.config.js")) is None


def test_a_workspace_package_of_that_name_keeps_the_verdict(tmp_path):
    """The branch is adding `packages/plugin` as `left-out`; it is declared
    by version and not linked yet (ISSUE-187 AC-3)."""
    wt = project(tmp_path, files={
        "packages/plugin/package.json": json.dumps({"name": "left-out"})})
    assert refusal(wt, block(wt / "vitest.config.js")) is None


@pytest.mark.parametrize("changed,kept", [
    (["package.json"], True),                    # the branch declared it
    (["vitest.config.js"], True),                # the branch added the import
    (["vite/plugins.mts"], True),                # something the config may load
    (["packages/left-out/index.js"], True),
    (["tsconfig.json", "tests/feature.test.js"], True),
    (["packages/left-out/package.json"], True),  # deleted: the path is all there is
    (["tests/feature.test.js"], False),          # only its scoped test
    (["tests/feature.test.js", "docs/specs/SPEC-1.md", "README.md"], False),
    ([], False),
])
def test_a_branch_that_changed_more_than_its_tests_keeps_the_verdict(tmp_path, changed, kept):
    """PR #231 review rounds 1-2: the branch may be adding the package it
    imports — declared now or earlier, written or not. Only when the config,
    the manifest and what they load are the base branch's is the failure
    the environment's."""
    wt = project(tmp_path)
    found = vc._npm_red_refusal(block(wt / "vitest.config.js"), [OWN], wt,
                                delta=changed, config_load=True)
    assert (found is None) is kept


def test_a_test_file_outside_the_scope_counts_as_a_change(tmp_path):
    wt = project(tmp_path)
    assert vc._npm_red_refusal(block(wt / "vitest.config.js"), (), wt,
                               delta=[OWN], config_load=True) is None


@pytest.mark.parametrize("text", ['{"name": "left-out",', "[]"])
def test_a_package_json_the_walk_cannot_read_keeps_the_verdict(tmp_path, text):
    """PR #231 round 2: a package half written may be the one imported."""
    wt = project(tmp_path, files={"packages/left-out/package.json": text})
    assert refusal(wt, block(wt / "vitest.config.js")) is None


def test_a_directory_the_walk_cannot_enter_keeps_the_verdict(tmp_path):
    wt = project(tmp_path, files={"packages/locked/x.txt": ""})
    locked = wt / "packages" / "locked"
    locked.chmod(0)
    try:
        if os.access(locked, os.R_OK):
            pytest.skip("this user reads a mode-0 directory")
        assert refusal(wt, block(wt / "vitest.config.js")) is None
    finally:
        locked.chmod(0o755)


@pytest.mark.parametrize("workspaces,kept", [
    ([".config/*"], True), ({"packages": ["packages/*", "tools/.internal/*"]}, True),
    ([1], True),
    (["packages/*", "./apps/*", "../shared"], False), ({"packages": ["packages/*"]}, False),
    ("not a list", False),
])
def test_workspaces_inside_a_dot_directory_keep_the_verdict(tmp_path, workspaces, kept):
    """PR #231 round 2: the walk does not enter dot-directories, so it
    cannot say no package there carries the name."""
    wt = project(tmp_path, {"name": "p", "workspaces": workspaces,
                            "devDependencies": {"left-out": "^1"}})
    assert (refusal(wt, block(wt / "vitest.config.js")) is None) is kept


def test_dot_directories_are_not_walked(tmp_path, monkeypatch):
    """PR #231 review: `.venv` and `.next` spent the limit and the check
    gave up without a word."""
    wt = project(tmp_path, files={
        **{f".venv/lib/d{i}/x.txt": "" for i in range(8)},
        ".cache/pkg/package.json": json.dumps({"name": "left-out"})})
    monkeypatch.setattr(vc, "_LOCAL_PACKAGE_WALK_LIMIT", 3)
    assert refusal(wt, block(wt / "vitest.config.js")) is not None


def test_a_package_json_under_node_modules_is_not_a_local_package(tmp_path):
    wt = project(tmp_path, files={
        "node_modules/other/node_modules/x/package.json": json.dumps({"name": "left-out"}),
        "packages/a/node_modules/y/package.json": json.dumps({"name": "left-out"})})
    assert refusal(wt, block(wt / "vitest.config.js")) is not None


def test_a_walk_that_is_too_large_keeps_the_verdict(tmp_path, monkeypatch):
    wt = project(tmp_path, files={f"d{i}/x.txt": "" for i in range(6)})
    monkeypatch.setattr(vc, "_LOCAL_PACKAGE_WALK_LIMIT", 3)
    assert refusal(wt, block(wt / "vitest.config.js")) is None


@pytest.mark.parametrize("installed_at", ["node_modules/left-out",
                                          "packages/app/node_modules/left-out"])
def test_a_package_that_is_present_keeps_the_verdict(tmp_path, installed_at):
    """Clause 5: node could not load it for another reason."""
    wt = project(tmp_path, files={
        "packages/app/package.json": json.dumps(
            {"name": "app", "devDependencies": {"left-out": "^1"}}),
        f"{installed_at}/package.json": json.dumps({"name": "left-out"})})
    assert refusal(wt, block(wt / "packages/app/vitest.config.js")) is None


def test_the_nearest_package_json_is_the_one_that_declares(tmp_path):
    """A package in a monorepo: the root declares it, the package does not."""
    wt = project(tmp_path, files={
        "packages/app/package.json": json.dumps({"name": "app"})})
    assert refusal(wt, block(wt / "packages/app/vitest.config.js")) is None
    (wt / "packages/app/package.json").write_text(json.dumps(
        {"name": "app", "dependencies": {"left-out": "1.2.3"}}))
    assert refusal(wt, block(wt / "packages/app/vitest.config.js")) is not None


def test_an_unreadable_nearest_package_json_is_not_skipped_for_the_roots(tmp_path):
    wt = project(tmp_path, files={"packages/app/package.json": "{not json"})
    assert refusal(wt, block(wt / "packages/app/vitest.config.js")) is None


def test_a_declaration_above_the_worktree_is_not_consulted(tmp_path):
    """The walk stops at the worktree root: a `package.json` above it
    belongs to another checkout."""
    wt = project(tmp_path)
    (wt / "package.json").unlink()
    (tmp_path / "package.json").write_text(json.dumps(
        {"name": "outer", "devDependencies": {"left-out": "^1"}}))
    assert refusal(wt, block(wt / "vitest.config.js")) is None


def test_a_config_outside_the_worktree_keeps_the_verdict(tmp_path):
    wt = project(tmp_path)
    (tmp_path / "package.json").write_text(json.dumps(
        {"name": "outer", "devDependencies": {"left-out": "^1"}}))
    assert refusal(wt, block(tmp_path / "vitest.config.js")) is None
    assert refusal(wt, block("vitest.config.js")) is None


@pytest.mark.parametrize("text", ["{not json", "[]", '{"devDependencies": []}'])
def test_an_unreadable_package_json_keeps_the_verdict(tmp_path, text):
    wt = project(tmp_path)
    (wt / "package.json").write_text(text)
    assert refusal(wt, block(wt / "vitest.config.js")) is None


# ── what is NOT this block ────────────────────────────────────────────────

def other_outputs(config) -> dict[str, str]:
    return {
        # `vite build` loading its own config: no Startup Error rule.
        "vite build": (f"failed to load config from {config}\n"
                       "error during build:\nError [ERR_MODULE_NOT_FOUND]: Cannot find "
                       "package 'left-out' imported from /x/vite.config.js\n"),
        # Measured 4.1.10: the config imports a file not written yet.
        "unwritten file": (f"failed to load config from {config}\n\n{RULE}\n"
                           "Error: Build failed with 1 error:\n\n[UNRESOLVED_IMPORT] "
                           "Could not resolve './src/plugin.js' in vitest.config.js\n"),
        "missing module path": (f"failed to load config from {config}\n\n{RULE}\n"
                                "Error [ERR_MODULE_NOT_FOUND]: Cannot find module "
                                "'/w/src/plugin.js' imported from /w/vitest.config.js\n"),
        # The package line belongs to something printed later, not the rule.
        "line not adjacent": (f"failed to load config from {config}\n\n{RULE}\n"
                              "Error: boom\n    at x\nError: Cannot find package "
                              "'left-out' imported from /w/a.js\n"),
        "no config line": (f"{RULE}\nError [ERR_MODULE_NOT_FOUND]: Cannot find package "
                           "'left-out' imported from /w/a.js\n"),
    }


@pytest.mark.parametrize("case", ["vite build", "unwritten file", "missing module path",
                                  "line not adjacent", "no config line"])
def test_other_config_failures_keep_the_verdict(tmp_path, case):
    wt = project(tmp_path)
    assert refusal(wt, other_outputs(wt / "vitest.config.js")[case]) is None


def test_one_block_that_does_not_qualify_keeps_the_verdict_for_all(tmp_path):
    """Clause 2: one package's cause must not decide another's."""
    wt = project(tmp_path, files={
        "packages/a/package.json": json.dumps(
            {"name": "a", "devDependencies": {"left-out": "^1"}}),
        "packages/b/package.json": json.dumps({"name": "b"})})
    good = block(wt / "packages/a/vitest.config.js")
    undeclared = block(wt / "packages/b/vitest.config.js")
    unwritten = other_outputs(wt / "packages/b/vitest.config.js")["unwritten file"]
    assert refusal(wt, good) is not None
    assert refusal(wt, good + undeclared) is None
    assert refusal(wt, good + unwritten) is None


@pytest.mark.parametrize("evidence", [
    " Test Files  1 failed (1)\n      Tests  1 failed (1)\n",
    "  1 failing\n",
    "Tests:       1 failed, 1 total\n",
])
def test_failure_evidence_keeps_the_verdict(tmp_path, evidence):
    wt = project(tmp_path)
    assert refusal(wt, block(wt / "vitest.config.js") + evidence) is None


def test_changed_files_of_the_other_comparison_do_not_stand_in_for_the_delta(tmp_path):
    """PR #231 round 4: `changed` feeds the failed-elsewhere comparison and
    holds existing files only; clause 7 reads `delta`."""
    wt = project(tmp_path)
    text = block(wt / "vitest.config.js")
    assert vc._npm_red_refusal(text, [OWN], wt, changed=["package.json"],
                               delta=[OWN], config_load=True) is not None
    assert vc._npm_red_refusal(text, [OWN], wt, changed=[OWN],
                               delta=[OWN, "package.json"], config_load=True) is None


# ── the whole delta, at real git ──────────────────────────────────────────

def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=repo, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for name in ("vitest.setup.js", "packages/left-out/package.json", "README.md",
                 "packages/\ud50c\ub7ec\uadf8\uc778/package.json"):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text("{}\n" * 12)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "checkout", "-q", "-b", "issue/x")
    return repo


def test_the_whole_delta_names_deleted_and_renamed_away_files(repo):
    """PR #231 round 4: `git diff --name-only` lists a rename by its new
    name, and the gate's other delta drops files that no longer exist."""
    _git(repo, "mv", "vitest.setup.js", "vitest.setup.js.bak")
    _git(repo, "rm", "-q", "packages/left-out/package.json")
    _git(repo, "commit", "-q", "-m", "move")
    (repo / "tests").mkdir()
    (repo / "tests" / "a.test.js").write_text("x\n")          # untracked
    (repo / "README.md").write_text("changed\n")              # unstaged
    # Round 5: a non-ASCII path arrives as itself, not C-quoted.
    (repo / "packages/\ud50c\ub7ec\uadf8\uc778/package.json").write_text('{"name": "x"}\n')
    (repo / "tests" / "\u00e9 \"q\".test.js").write_text("x\n")
    assert vc._whole_delta(str(repo), "main") == {
        "packages/\ud50c\ub7ec\uadf8\uc778/package.json", "tests/\u00e9 \"q\".test.js",
        "vitest.setup.js", "vitest.setup.js.bak", "packages/left-out/package.json",
        "tests/a.test.js", "README.md"}
    # The delta the rest of the gate uses sees neither old path.
    assert "vitest.setup.js" not in vc._existing(
        str(repo), vc._changed_files_vs_base(str(repo), "main"))


def test_the_whole_delta_is_unknown_without_a_fork_point(repo):
    assert vc._whole_delta(str(repo), "no-such-branch") is None


@pytest.mark.parametrize("failing", [0, 1, 2, 3])
def test_the_whole_delta_is_unknown_when_a_git_reading_fails(repo, failing):
    """PR #231 round 4: a reading that failed is not a reading of nothing."""
    real_run, seen = vc._run, []

    def run(cmd, **kw):
        if cmd[:2] in (["git", "diff"], ["git", "ls-files"]):
            seen.append(cmd)
            if len(seen) - 1 == failing:
                return subprocess.CompletedProcess(cmd, 128, "", "fatal: bad object")
        return real_run(cmd, **kw)

    with patch.object(vc, "_run", side_effect=run):
        assert vc._whole_delta(str(repo), "main") is None
    assert vc._whole_delta(str(repo), "main") == set()


def test_a_coloured_block_is_read(tmp_path):
    wt = project(tmp_path)
    text = block(wt / "vitest.config.js")
    coloured = text.replace("failed to load", "\x1b[31mfailed to load").replace(
        RULE, f"\x1b[31m{RULE}\x1b[39m").replace("Error [", "\x1b[31mError [")
    assert refusal(wt, coloured) is not None


def test_each_block_explains_one_failed_workspace(tmp_path):
    """SPEC-179's count: two failed packages, one block — the other
    package's failure is unexplained, so the verdict is kept."""
    wt = project(tmp_path)
    one = block(wt / "vitest.config.js")
    lifecycle = ("npm error Lifecycle script `test` failed with error:\n"
                 "npm error workspace {name}@1.0.0\n")
    assert refusal(wt, one + lifecycle.format(name="a")) is not None
    assert refusal(wt, one + lifecycle.format(name="a") + lifecycle.format(name="b")) is None


def test_a_jest_suite_that_failed_to_load_beside_the_block_stays_red(tmp_path):
    """PR #231 round 3: package a's config did not load, package b's jest
    suite failed on the module the branch has not written."""
    wt = project(tmp_path)
    lifecycle = "npm error workspace {}@1.0.0\n"
    output = (block(wt / "vitest.config.js") + lifecycle.format("a")
              + "FAIL tests/b.test.js\n  \u25cf Test suite failed to run\n"
                "Test Suites: 1 failed, 1 total\nTests:       0 total\n" + lifecycle.format("b"))
    assert refusal(wt, output) is None
    assert refusal(wt, output, config_load=False) is None


def test_a_probe_that_raises_keeps_the_verdict(tmp_path, monkeypatch):
    """PR #231 round 3: before Python 3.14 `Path.exists()` re-raises a
    PermissionError (a root-owned `node_modules`)."""
    wt = project(tmp_path)

    def exists(self, **_):
        raise PermissionError(13, "Permission denied", str(self))

    text = block(wt / "vitest.config.js")
    monkeypatch.setattr(Path, "exists", exists)
    assert refusal(wt, text) is None


def test_without_a_worktree_nothing_is_read():
    assert vc._npm_red_refusal(block("/w/vitest.config.js"), config_load=True) is None
    assert vc._npm_no_test_ran(block("/w/vitest.config.js")) is None


# ── the gate, at real npm and real vitest ─────────────────────────────────

_NM = os.environ.get("KIT_VITEST_NODE_MODULES", "")
needs_vitest = pytest.mark.skipif(
    not (shutil.which("npm") and _NM and Path(_NM, ".bin", "vitest").exists()),
    reason="set KIT_VITEST_NODE_MODULES to a node_modules holding vitest")
V_FAIL = "import { test, expect } from 'vitest'\ntest('x', () => { expect([1].length).toBe(2) })\n"


@pytest.fixture(autouse=True)
def _hermetic_npm(tmp_path_factory, monkeypatch):
    d = tmp_path_factory.mktemp("npmrc")
    (d / "user").write_text("")
    (d / "global").write_text("")
    monkeypatch.setenv("NPM_CONFIG_USERCONFIG", str(d / "user"))
    monkeypatch.setenv("NPM_CONFIG_GLOBALCONFIG", str(d / "global"))
    monkeypatch.delenv("NODE_OPTIONS", raising=False)
    monkeypatch.setenv("FORCE_COLOR", "0")


def _real(tmp_path: Path, pkg: dict, files: dict) -> Path:
    wt = tmp_path / "wt" / "issue" / "issue-001-slug"
    wt.mkdir(parents=True)
    for rel, source in {OWN: V_FAIL, **files}.items():
        path = wt / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
    (wt / "package.json").write_text(json.dumps(
        {"name": "p", "version": "1.0.0", "type": "module", **pkg}))
    os.symlink(_NM, wt / "node_modules")
    return wt


def _red(wt: Path, capsys, delta=(OWN,), fork="f0f0f0\n".strip()) -> tuple[bool, str]:
    real_run = vc._run

    def run(cmd, **kw):
        if cmd[:2] == ["git", "worktree"]:
            return subprocess.CompletedProcess(cmd, 0, f"worktree {wt}\n", "")
        if cmd[:2] == ["git", "merge-base"]:
            return subprocess.CompletedProcess(cmd, 0 if fork else 1, fork, "")
        if cmd[:2] == ["git", "diff"]:
            committed = not cmd[-1].startswith("--")   # the leg that names a ref
            listed = delta if committed else ()
            end = "\0" if "-z" in cmd else "\n"
            return subprocess.CompletedProcess(cmd, 0, "".join(p + end for p in listed), "")
        if cmd[:1] == ["git"]:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return real_run(cmd, **kw)

    with patch.object(vc, "_run", side_effect=run), \
         patch.object(vc, "_default_branch", lambda: "main"):
        ok = vc.verify_implement_red("ISSUE-001")
    return ok, capsys.readouterr().out


IMPORTS_PACKAGE = "import x from 'left-out'\nexport default {}\n"


@needs_vitest
@pytest.mark.parametrize("script", ["vitest run", "vitest run && true"])
def test_real_declared_and_not_installed_is_refused(tmp_path, capsys, script):
    """ISSUE-187 AC-1."""
    wt = _real(tmp_path, {"scripts": {"test": script},
                          "devDependencies": {"left-out": "^1.0.0"}},
               {"vitest.config.js": IMPORTS_PACKAGE})
    ok, out = _red(wt, capsys)
    assert ok is False, out
    assert "says no test ran" in out
    assert "Cannot find package 'left-out'" in out
    # Round 5: the advice names the cause and the remedy, not "a
    # configuration error".
    assert "is not installed in this worktree" in out and "`npm ci`" in out
    assert "a configuration error" not in out


@needs_vitest
def test_real_unwritten_file_is_red(tmp_path, capsys):
    """ISSUE-187 AC-2."""
    wt = _real(tmp_path, {"scripts": {"test": "vitest run"}},
               {"vitest.config.js": "import x from './src/plugin.js'\nexport default {}\n"})
    ok, out = _red(wt, capsys)
    assert ok is True, out


@needs_vitest
def test_real_workspace_package_the_branch_is_adding_is_red(tmp_path, capsys):
    """ISSUE-187 AC-3: declared, and a package of that name is in the tree."""
    wt = _real(tmp_path, {"scripts": {"test": "vitest run"}, "workspaces": ["packages/*"],
                          "devDependencies": {"left-out": "^1.0.0"}},
               {"vitest.config.js": IMPORTS_PACKAGE,
                "packages/plugin/package.json": json.dumps(
                    {"name": "left-out", "version": "1.0.0"})})
    ok, out = _red(wt, capsys)
    assert ok is True, out


@needs_vitest
def test_real_declaration_added_by_the_branch_is_red(tmp_path, capsys):
    wt = _real(tmp_path, {"scripts": {"test": "vitest run"},
                          "devDependencies": {"left-out": "^1.0.0"}},
               {"vitest.config.js": IMPORTS_PACKAGE})
    ok, out = _red(wt, capsys, delta=(OWN, "package.json"))
    assert ok is True, out


@needs_vitest
def test_real_package_the_branch_deleted_is_red(tmp_path, capsys):
    """PR #231 round 3: the delta names a file that no longer exists."""
    wt = _real(tmp_path, {"scripts": {"test": "vitest run"},
                          "devDependencies": {"left-out": "^1.0.0"}},
               {"vitest.config.js": IMPORTS_PACKAGE})
    ok, out = _red(wt, capsys, delta=(OWN, "packages/left-out/package.json"))
    assert not (wt / "packages").exists()
    assert ok is True, out


@needs_vitest
def test_real_unverified_delta_refuses_nothing_new(tmp_path, capsys):
    """PR #231 round 4: with no merge base the delta is a two-dot diff the
    gate itself calls unverified; clause 7 cannot rest on it."""
    wt = _real(tmp_path, {"scripts": {"test": "vitest run"},
                          "devDependencies": {"left-out": "^1.0.0"}},
               {"vitest.config.js": IMPORTS_PACKAGE})
    ok, out = _red(wt, capsys, fork="")
    assert ok is True, out
    assert "says no test ran" not in out


@needs_vitest
def test_real_undeclared_package_is_red_as_before(tmp_path, capsys):
    wt = _real(tmp_path, {"scripts": {"test": "vitest run"}},
               {"vitest.config.js": IMPORTS_PACKAGE})
    ok, out = _red(wt, capsys)
    assert ok is True, out


@needs_vitest
def test_real_vite_build_config_failure_keeps_the_verdict(tmp_path, capsys):
    """ISSUE-187 AC-4: `vite build` fails to load its own config, which
    imports the declared, absent package; vitest never runs."""
    wt = _real(tmp_path, {"scripts": {"test": "vite build && vitest run"},
                          "devDependencies": {"left-out": "^1.0.0"}},
               {"vite.config.js": IMPORTS_PACKAGE})
    if not Path(_NM, ".bin", "vite").exists():
        pytest.skip("this node_modules holds no vite binary")
    ok, out = _red(wt, capsys)
    assert ok is True, out
    assert "says no test ran" not in out


@needs_vitest
def test_real_beside_another_command_it_is_not_read(tmp_path, capsys):
    wt = _real(tmp_path, {"scripts": {"test": "./run.sh"},
                          "devDependencies": {"left-out": "^1.0.0"}},
               {"vitest.config.js": IMPORTS_PACKAGE,
                "run.sh": "#!/bin/sh\nnode_modules/.bin/vitest run \"$@\"\nexit 1\n"})
    (wt / "run.sh").chmod(0o755)
    ok, out = _red(wt, capsys)
    assert ok is True, out
