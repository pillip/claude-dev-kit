"""ISSUE-157 — the worktree dependency install installs FROM the lockfile and
never writes it, and reports any path the install itself changed.

Two kinds of test:
- argv pins, with `_run` mocked at the install seam (every call recorded);
- tree-change reports, on a real `git init` fixture, where only the install
  argv is faked and every git call runs for real.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_checkpoint as vc  # noqa: E402

_REAL_RUN = vc._run

_INSTALLERS = ("npm", "pnpm", "yarn")


def _cp(cmd, rc=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(cmd, rc, stdout, stderr)


def _record(calls, install_rc=0, install_stderr="", yarn_version="1.22.22"):
    """A `_run` replacement: records every argv; git answers 'clean tree'."""

    def fake(cmd, **kwargs):
        calls.append(list(cmd))
        if cmd[:2] == ["yarn", "--version"]:
            return _cp(cmd, 0 if yarn_version else 1, (yarn_version or "") + "\n")
        if cmd[0] == "git":
            return _cp(cmd, 0, "")
        if cmd[0] in _INSTALLERS:
            return _cp(cmd, install_rc, "", install_stderr)
        return _cp(cmd, 0)

    return fake


def _installs(calls):
    return [c for c in calls if c[0] in _INSTALLERS and c[:2] != ["yarn", "--version"]]


def _project(tmp_path: Path, *files: str, package_json: str = '{"name":"p"}') -> Path:
    (tmp_path / "package.json").write_text(package_json)
    for f in files:
        (tmp_path / f).write_text("lock\n")
    return tmp_path


def _call(wt: Path, fake):
    with patch.object(vc, "_run", side_effect=fake):
        return vc._ensure_deps_installed(wt, str(wt))


# ---------------------------------------------------------------- argv pins

class TestInstallArgv:
    def test_npm_lockfile_runs_npm_ci_only(self, tmp_path):
        calls: list = []
        _call(_project(tmp_path, "package-lock.json"), _record(calls))
        assert _installs(calls) == [["npm", "ci"]]
        assert not any("--legacy-peer-deps" in c for c in calls)

    def test_npm_shrinkwrap_runs_npm_ci(self, tmp_path):
        calls: list = []
        _call(_project(tmp_path, "npm-shrinkwrap.json"), _record(calls))
        assert _installs(calls) == [["npm", "ci"]]

    def test_no_lockfile_never_creates_one(self, tmp_path):
        calls: list = []
        _call(_project(tmp_path), _record(calls))
        assert _installs(calls) == [["npm", "install", "--no-package-lock"]]
        assert not any("--legacy-peer-deps" in c for c in calls)

    def test_pnpm_frozen_lockfile(self, tmp_path):
        calls: list = []
        _call(_project(tmp_path, "pnpm-lock.yaml"), _record(calls))
        assert _installs(calls) == [["pnpm", "install", "--frozen-lockfile"]]

    def test_yarn_classic_frozen_lockfile(self, tmp_path):
        calls: list = []
        _call(_project(tmp_path, "yarn.lock"), _record(calls, yarn_version="1.22.22"))
        assert _installs(calls) == [["yarn", "install", "--frozen-lockfile"]]

    def test_yarn_berry_immutable(self, tmp_path):
        calls: list = []
        _call(_project(tmp_path, "yarn.lock"), _record(calls, yarn_version="4.5.1"))
        assert _installs(calls) == [["yarn", "install", "--immutable"]]

    def test_the_yarn_that_runs_decides_not_package_manager(self, tmp_path):
        """corepack off: `packageManager` says 4.x but a global 1.x runs, and
        `--immutable` would leave yarn 1 free to rewrite yarn.lock."""
        calls: list = []
        wt = _project(tmp_path, "yarn.lock",
                      package_json='{"name":"p","packageManager":"yarn@4.5.1"}')
        _call(wt, _record(calls, yarn_version="1.22.22"))
        assert _installs(calls) == [["yarn", "install", "--frozen-lockfile"]]

    def test_unknown_yarn_major_installs_nothing(self, tmp_path, capsys):
        calls: list = []
        ok = _call(_project(tmp_path, "yarn.lock"), _record(calls, yarn_version=None))
        assert _installs(calls) == []
        assert ok is False
        assert "yarn major could not be determined" in capsys.readouterr().out

    def test_existing_node_modules_runs_no_install(self, tmp_path):
        calls: list = []
        wt = _project(tmp_path, "package-lock.json")
        (wt / "node_modules").mkdir()
        assert _call(wt, _record(calls)) is True
        assert _installs(calls) == []


# ------------------------------------------------------ out-of-sync advice

# The shape npm 10.9.9 printed in the ISSUE-157 field run.
_NPM_OUT_OF_SYNC = (
    "npm error code EUSAGE\n"
    "npm error `npm ci` can only install packages when your package.json and "
    "package-lock.json or npm-shrinkwrap.json are in sync. Please update your "
    "lock file with `npm install` before continuing.\n"
    "npm error Missing: @react-native/jest-preset@0.88.2 from lock file\n"
)
_PNPM_OUT_OF_SYNC = (
    ' ERR_PNPM_OUTDATED_LOCKFILE  Cannot install with "frozen-lockfile" '
    "because pnpm-lock.yaml is not up to date with <ROOT>/package.json\n"
)
_REMEDY = "out of sync"


class TestOutOfSyncAdvice:
    def test_npm_eusage_names_the_mismatch_and_the_remedy(self, tmp_path, capsys):
        calls: list = []
        ok = _call(_project(tmp_path, "package-lock.json"),
                   _record(calls, install_rc=1, install_stderr=_NPM_OUT_OF_SYNC))
        out = capsys.readouterr().out
        assert ok is False  # unchanged: WARN-and-continue, False as before
        assert "lockfile and package.json are out of sync" in out
        assert "commit the lockfile it writes" in out
        assert "legacy-peer-deps=true" in out  # the legacy-written-lock case

    def test_pnpm_outdated_lockfile_names_the_mismatch(self, tmp_path, capsys):
        calls: list = []
        _call(_project(tmp_path, "pnpm-lock.yaml"),
              _record(calls, install_rc=1, install_stderr=_PNPM_OUT_OF_SYNC))
        out = capsys.readouterr().out
        assert "lockfile and package.json are out of sync" in out
        assert "legacy-peer-deps" not in out  # npm-only advice

    @pytest.mark.parametrize("stderr", [
        "npm error code ENOTFOUND\nnpm error network request failed\n",
        "npm error code ETIMEDOUT\n",
        # EUSAGE is npm's code for every usage error, not only this one.
        "npm error code EUSAGE\nnpm error Unknown command: \"cii\"\n",
        "",
    ])
    def test_other_npm_failures_do_not_claim_a_lockfile_mismatch(
            self, tmp_path, capsys, stderr):
        calls: list = []
        ok = _call(_project(tmp_path, "package-lock.json"),
                   _record(calls, install_rc=1, install_stderr=stderr))
        out = capsys.readouterr().out
        assert ok is False
        assert "npm ci failed (exit 1)" in out
        assert _REMEDY not in out
        assert "commit the lockfile" not in out

    def test_eresolve_names_the_npmrc_remedy(self, tmp_path, capsys):
        calls: list = []
        _call(_project(tmp_path, "package-lock.json"),
              _record(calls, install_rc=1,
                      install_stderr="npm error code ERESOLVE\nnpm error ERESOLVE could not resolve\n"))
        out = capsys.readouterr().out
        assert "legacy-peer-deps=true" in out
        assert "out of sync" not in out


# ------------------------------------------- tree-change report, real git

def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@example.invalid")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / ".gitignore").write_text("ignored-by-project/\n")
    (tmp_path / "package.json").write_text('{"name":"p"}\n')
    (tmp_path / "package-lock.json").write_text('{"lockfileVersion":3}\n')
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def _install_doing(effect):
    """Real `_run` for everything but the installer, whose effect is `effect()`."""

    def fake(cmd, **kwargs):
        if cmd and cmd[0] in _INSTALLERS:
            effect()
            return _cp(cmd, 0)
        return _REAL_RUN(cmd, **kwargs)

    return fake


def _warn_lines(out: str) -> list[str]:
    return [line for line in out.splitlines() if "the dependency install changed" in line]


def _run_from(cwd_dir: Path, wt_arg, fake):
    """Call the helper with the PROCESS cwd at `cwd_dir` (cwd=None case)."""
    import os
    old = os.getcwd()
    os.chdir(cwd_dir)
    try:
        with patch.object(vc, "_run", side_effect=fake):
            return vc._ensure_deps_installed(Path(cwd_dir), wt_arg)
    finally:
        os.chdir(old)


class TestTreeChangeReport:
    def test_modified_lock_and_new_file_named_in_one_warn_and_left_alone(
            self, repo, capsys):
        def effect():
            (repo / "package-lock.json").write_text('{"rewritten":true}\n')
            (repo / "stray.txt").write_text("x\n")
            (repo / "ignored-by-project").mkdir()
            (repo / "ignored-by-project" / "f").write_text("x\n")

        _call(repo, _install_doing(effect))
        warns = _warn_lines(capsys.readouterr().out)
        assert len(warns) == 1
        assert "package-lock.json" in warns[0] and "stray.txt" in warns[0]
        assert "ignored-by-project" not in warns[0]
        # Restore nothing.
        assert (repo / "package-lock.json").read_text() == '{"rewritten":true}\n'
        assert (repo / "stray.txt").exists()

    def test_second_write_to_an_already_modified_lock_is_seen(self, repo, capsys):
        """` M` before and ` M` after: only the content hash can tell."""
        (repo / "package-lock.json").write_text('{"the issue edited this":1}\n')

        def effect():
            (repo / "package-lock.json").write_text('{"the install did this":2}\n')

        _call(repo, _install_doing(effect))
        warns = _warn_lines(capsys.readouterr().out)
        assert len(warns) == 1 and "package-lock.json" in warns[0]

    def test_install_that_touches_nothing_prints_no_warn(self, repo, capsys):
        (repo / "package-lock.json").write_text('{"pre-existing edit":1}\n')
        (repo / "untracked-before.txt").write_text("x\n")
        _call(repo, _install_doing(lambda: None))
        out = capsys.readouterr().out
        assert _warn_lines(out) == []
        assert "git status could not be read" not in out

    def test_tree_that_is_not_a_repository_says_it_was_not_checked(
            self, tmp_path, capsys):
        """No git answer is not a clean tree — and must not read as one."""
        wt = _project(tmp_path, "package-lock.json")
        with patch.object(vc, "_run", side_effect=_install_doing(lambda: None)), \
             patch.dict("os.environ", {"GIT_CEILING_DIRECTORIES": str(tmp_path.parent)}):
            vc._ensure_deps_installed(wt, str(wt))
        out = capsys.readouterr().out
        assert "was not checked" in out
        assert _warn_lines(out) == []

    def test_write_inside_an_already_untracked_directory_is_seen(self, repo, capsys):
        """`?? dir/` collapses a directory; a write inside it must still show."""
        (repo / "generated").mkdir()
        (repo / "generated" / "a.txt").write_text("before\n")

        def effect():
            (repo / "generated" / "b.txt").write_text("new\n")

        _call(repo, _install_doing(effect))
        warns = _warn_lines(capsys.readouterr().out)
        assert len(warns) == 1 and "generated/b.txt" in warns[0]

    def test_rewrite_of_an_existing_untracked_file_is_seen(self, repo, capsys):
        (repo / "local.cfg").write_text("v1\n")
        _call(repo, _install_doing(lambda: (repo / "local.cfg").write_text("v2\n")))
        warns = _warn_lines(capsys.readouterr().out)
        assert len(warns) == 1 and "local.cfg" in warns[0]

    def test_removed_untracked_file_is_seen(self, repo, capsys):
        (repo / "issue-added.cfg").write_text("x\n")
        _call(repo, _install_doing(lambda: (repo / "issue-added.cfg").unlink()))
        warns = _warn_lines(capsys.readouterr().out)
        assert len(warns) == 1 and "issue-added.cfg" in warns[0]

    def test_paths_are_hashed_from_the_repo_root_not_the_process_cwd(self, repo, capsys):
        """cwd=None from a subdirectory: porcelain paths are root-relative."""
        app = repo / "app"
        app.mkdir()
        (app / "package.json").write_text('{"name":"a"}\n')
        (app / "package-lock.json").write_text("v0\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "app")
        (app / "package-lock.json").write_text("issue edit\n")  # already ` M`

        def effect():
            (app / "package-lock.json").write_text("install rewrite\n")

        _run_from(app, None, _install_doing(effect))
        warns = _warn_lines(capsys.readouterr().out)
        assert len(warns) == 1 and "app/package-lock.json" in warns[0]

    def test_a_flood_of_paths_is_capped(self, repo, capsys):
        def effect():
            (repo / "flood").mkdir()
            for n in range(30):
                (repo / "flood" / f"f{n:02d}.js").write_text("x\n")

        _call(repo, _install_doing(effect))
        warns = _warn_lines(capsys.readouterr().out)
        assert len(warns) == 1
        assert warns[0].count("flood/") == vc._TOUCHED_SHOWN
        assert "and 10 more" in warns[0]


# ------------------------------------------------- review round 2

class TestSnapshotOrderingAndTimeout:
    def test_yarn_probe_runs_between_the_snapshots_with_auto_pin_off(self, tmp_path):
        seen: list = []

        def fake(cmd, **kwargs):
            seen.append((list(cmd), kwargs.get("env")))
            if cmd[:2] == ["yarn", "--version"]:
                return _cp(cmd, 0, "1.22.22\n")
            if cmd[:2] == ["git", "rev-parse"]:
                return _cp(cmd, 0, str(tmp_path) + "\n")
            return _cp(cmd, 0, "")

        _call(_project(tmp_path, "yarn.lock"), fake)
        argvs = [c for c, _ in seen]
        statuses = [i for i, c in enumerate(argvs) if c[:2] == ["git", "status"]]
        probe = argvs.index(["yarn", "--version"])
        assert len(statuses) == 2 and statuses[0] < probe < statuses[1]
        env = seen[probe][1]
        assert env["COREPACK_ENABLE_AUTO_PIN"] == "0"
        assert env["COREPACK_ENABLE_DOWNLOAD_PROMPT"] == "0"

    def test_probe_write_to_package_json_is_reported(self, repo, capsys):
        (repo / "yarn.lock").write_text("# yarn lockfile v1\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "yarn")

        def fake(cmd, **kwargs):
            if cmd[:2] == ["yarn", "--version"]:
                (repo / "package.json").write_text('{"name":"p","packageManager":"yarn@1.22.22"}\n')
                return _cp(cmd, 0, "1.22.22\n")
            if cmd and cmd[0] in _INSTALLERS:
                return _cp(cmd, 0)
            return _REAL_RUN(cmd, **kwargs)

        _call(repo, fake)
        warns = _warn_lines(capsys.readouterr().out)
        assert len(warns) == 1 and "package.json" in warns[0]

    def test_new_files_after_the_install_are_not_hashed(self, repo):
        hashed: list = []

        def fake(cmd, **kwargs):
            if cmd and cmd[0] in _INSTALLERS:
                (repo / "node_modules").mkdir()
                for n in range(5):
                    (repo / "node_modules" / f"m{n}.js").write_text("x\n")
                return _cp(cmd, 0)
            if cmd[:2] == ["git", "hash-object"]:
                hashed.append(kwargs.get("input", ""))
            return _REAL_RUN(cmd, **kwargs)

        (repo / "package-lock.json").write_text("issue edit\n")
        _call(repo, fake)
        assert all("node_modules/" not in batch for batch in hashed)
        assert any("package-lock.json" in batch for batch in hashed)

    def test_a_timed_out_snapshot_says_timed_out(self, tmp_path, capsys, monkeypatch):
        monkeypatch.setenv("KIT_DEPS_CHECK_TIMEOUT", "7")

        def fake(cmd, **kwargs):
            if cmd[:2] == ["git", "status"]:
                assert kwargs.get("timeout") == 7
                r = _cp(cmd, 124, "", "git: timed out after 7s")
                setattr(r, vc._SYNTHESISED_ATTR, vc._SYNTHESISED_TIMEOUT)
                return r
            if cmd[:2] == ["git", "rev-parse"]:
                return _cp(cmd, 0, str(tmp_path) + "\n")
            return _cp(cmd, 0, "")

        _call(_project(tmp_path, "package-lock.json"), fake)
        out = capsys.readouterr().out
        assert "git timed out after 7s" in out
        assert "could not be read" not in out

    @pytest.mark.parametrize("raw", ["", "0", "-5", "abc", "1e9", "123456", " 9 x"])
    def test_snapshot_timeout_rejects_malformed_values(self, monkeypatch, raw):
        monkeypatch.setenv("KIT_DEPS_CHECK_TIMEOUT", raw)
        assert vc._deps_check_timeout() == vc._DEFAULT_DEPS_CHECK_TIMEOUT


# ------------------------------------------------- review round 3

class TestRoundThree:
    def test_the_install_itself_runs_with_auto_pin_off(self, tmp_path):
        seen: list = []

        def fake(cmd, **kwargs):
            seen.append((list(cmd), kwargs.get("env")))
            if cmd[:2] == ["yarn", "--version"]:
                return _cp(cmd, 0, "4.5.1\n")
            return _cp(cmd, 0, "")

        _call(_project(tmp_path, "yarn.lock"), fake)
        env = \
            [e for c, e in seen if c == ["yarn", "install", "--immutable"]][0]
        assert env["COREPACK_ENABLE_AUTO_PIN"] == "0"
        assert env["COREPACK_ENABLE_DOWNLOAD_PROMPT"] == "0"

    def test_a_failed_first_snapshot_keeps_its_reason_and_skips_the_second(
            self, tmp_path, capsys, monkeypatch):
        monkeypatch.setenv("KIT_DEPS_CHECK_TIMEOUT", "7")
        statuses: list = []

        def fake(cmd, **kwargs):
            if cmd[:2] == ["git", "rev-parse"]:
                return _cp(cmd, 0, str(tmp_path) + "\n")
            if cmd[:2] == ["git", "status"]:
                statuses.append(cmd)
                if len(statuses) == 1:
                    r = _cp(cmd, 124, "", "timed out")
                    setattr(r, vc._SYNTHESISED_ATTR, vc._SYNTHESISED_TIMEOUT)
                    return r
                return _cp(cmd, 0, "")
            return _cp(cmd, 0, "")

        _call(_project(tmp_path, "package-lock.json"), fake)
        out = capsys.readouterr().out
        assert len(statuses) == 1
        assert "git timed out after 7s" in out


# ------------------------------------------------- review round 4

class TestRoundFour:
    def test_a_probe_write_is_reported_even_when_nothing_installs(self, repo, capsys):
        (repo / "yarn.lock").write_text("# yarn lockfile v1\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "yarn")

        def fake(cmd, **kwargs):
            if cmd[:2] == ["yarn", "--version"]:
                (repo / "package.json").write_text('{"name":"p","packageManager":"yarn@9"}\n')
                return _cp(cmd, 1, "", "boom")
            if cmd and cmd[0] in _INSTALLERS:
                raise AssertionError("nothing may install")
            return _REAL_RUN(cmd, **kwargs)

        assert _call(repo, fake) is False
        out = capsys.readouterr().out
        assert "yarn major could not be determined" in out
        warns = _warn_lines(out)
        assert len(warns) == 1 and "package.json" in warns[0]

    def test_a_timed_out_probe_says_so_and_uses_the_knob(self, tmp_path, capsys, monkeypatch):
        monkeypatch.setenv("KIT_DEPS_CHECK_TIMEOUT", "9")

        def fake(cmd, **kwargs):
            if cmd[:2] == ["yarn", "--version"]:
                assert kwargs.get("timeout") == 9
                r = _cp(cmd, 124, "", "timed out")
                setattr(r, vc._SYNTHESISED_ATTR, vc._SYNTHESISED_TIMEOUT)
                return r
            return _cp(cmd, 0, "")

        _call(_project(tmp_path, "yarn.lock"), fake)
        out = capsys.readouterr().out
        assert "`yarn --version` timed out after 9s" in out


def test_a_notice_line_before_the_yarn_version_is_skipped(tmp_path):
    calls: list = []
    _call(_project(tmp_path, "yarn.lock"),
          _record(calls, yarn_version="! Corepack is about to download yarn\n4.5.1"))
    assert _installs(calls) == [["yarn", "install", "--immutable"]]
