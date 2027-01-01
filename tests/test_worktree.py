"""Tests for scripts/worktree.sh — git worktree lifecycle manager."""

import collections
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
import pytest

_HERE = os.path.dirname(__file__)
SCRIPT = os.path.join(_HERE, "..", "scripts", "worktree.sh")
SETUP_SCRIPT = os.path.join(_HERE, "..", "scripts", "wt_setup.sh")
README = os.path.join(_HERE, "..", "README.md")

#: ``timeout``/``gtimeout`` is GNU coreutils and is absent on a stock macOS.
#: ``worktree.sh`` degrades to an unbounded remote consultation there, so the
#: wall-clock test is skipped rather than asserted on such a runner.
_TIMEOUT_BIN = shutil.which("timeout") or shutil.which("gtimeout")


def _env() -> dict:
    """Hermetic subprocess env for the worktree scripts.

    Both knobs are cleared at the subprocess boundary — the one seam through
    which they can reach the script under test — rather than via an autouse
    ``conftest.py`` fixture, so no other test file can reintroduce them:

    * ``CLAUDE_PLUGIN_ROOT`` — ``wt_setup.sh`` resolves its sibling scripts
      through it, so a developer who exports it (dogfooding an installed
      plugin) would otherwise exercise a *different* ``worktree.sh`` than the
      one under test.
    * ``KIT_WORKTREE_FETCH_TIMEOUT`` — a small value exported in a shell would
      turn a healthy remote resolution into a timeout refusal. Tests that need
      it pass it explicitly through ``**envvars``.
    """
    env = dict(os.environ)
    env.pop("CLAUDE_PLUGIN_ROOT", None)
    env.pop("KIT_WORKTREE_FETCH_TIMEOUT", None)
    return env


def _run(
    args: list[str], cwd: str, timeout: float | None = None, **envvars: str
) -> subprocess.CompletedProcess:
    """Run ``worktree.sh``.

    ``timeout`` is an explicit parameter and not part of ``**envvars`` on
    purpose: passed through the kwargs it would silently become an environment
    variable named ``timeout``, the subprocess would be unbounded, and a test
    written to catch a HANG would hang instead of failing.
    """
    env = _env()
    env.update(envvars)
    return subprocess.run(
        ["bash", SCRIPT, *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
        timeout=timeout,
    )


def _run_setup(branch: str, cwd: str, **envvars: str) -> subprocess.CompletedProcess:
    """Drive the REAL consumer shape: ``WT="$(bash scripts/wt_setup.sh <branch>)"``."""
    env = _env()
    env.update(envvars)
    return subprocess.run(
        ["bash", SETUP_SCRIPT, branch],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
    )


def _git(repo: str, *args: str) -> str:
    """Run git in ``repo`` and return stripped stdout; raises on failure."""
    return subprocess.run(
        ["git", "-C", repo, *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _git_rc(repo: str, *args: str) -> int:
    return subprocess.run(
        ["git", "-C", repo, *args], capture_output=True, text=True
    ).returncode


def _has_local_branch(repo: str, branch: str) -> bool:
    return _git_rc(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}") == 0


def _names(stderr: str, token: str) -> bool:
    """True when ``token`` appears in ``stderr`` as a WHOLE token.

    A plain ``in`` check is satisfied by a longer token sharing the prefix: the
    AC-5 harness-validation mutant that renamed ``source=remote-tip`` to
    ``source=remote-tipMUTATED`` SURVIVED the first matrix run for exactly that
    reason. Boundary-matching closes it, which is why the matrix is validated
    with a known-killing mutant before any ``SURVIVED`` verdict is trusted.
    """
    return re.search(re.escape(token) + r"(?![\w-])", stderr) is not None


def _worktree_source() -> str:
    """``scripts/worktree.sh`` as text, for the structural and helper probes."""
    with open(SCRIPT, encoding="utf-8") as handle:
        return handle.read()


def _wti_helper() -> str:
    """The destination-symlink helper, extracted for direct probing."""
    src = _worktree_source()
    body = src[src.index("_wti_dest_symlink() {"):]
    return body[:body.index("\n}\n") + 3]


@pytest.fixture()
def git_repo(tmp_path):
    """Create a minimal git repo with an initial commit."""
    repo = str(tmp_path / "repo")
    os.makedirs(repo)
    subprocess.run(["git", "init", repo], check=True, capture_output=True)
    # Configure a local identity so the fixture works on CI runners with no
    # global git identity (matches the pattern in test_hook_runner.py).
    subprocess.run(
        ["git", "-C", repo, "config", "user.email", "test@test.com"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", repo, "config", "user.name", "Test"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", repo, "commit", "--allow-empty", "-m", "init"],
        check=True,
        capture_output=True,
    )
    return repo


#: What ``remote_repo`` hands a test. ``repo`` is the working clone the script
#: is invoked in; ``origin`` is the bare repo it was cloned from.
RemoteRepo = collections.namedtuple(
    "RemoteRepo", "repo origin branch remote_sha main_sha"
)

REMOTE_ONLY_BRANCH = "issue/ISSUE-999-x"


@pytest.fixture()
def remote_repo(tmp_path):
    """A bare ``origin`` plus a clone, with one branch that exists ONLY on the remote.

    Reproduces the exact state ``cmd_remove``'s unconditional ``git branch -D``
    leaves behind after a review-phase cleanup: ``refs/remotes/origin/<branch>``
    is present and carries the reviewed commits, ``refs/heads/<branch>`` is gone.
    That is the precondition for ISSUE-083's silent re-root.

    Entirely local (``git init --bare`` + ``git clone`` of a filesystem path) —
    nothing here touches the network and the live repo is never used as a
    fixture. Mirrors ``git_repo``'s local-identity config for CI runners with
    no global git identity.
    """
    origin = str(tmp_path / "origin.git")
    # Deliberately NOT tmp_path/"repo" — `git_repo` owns that name, and one test
    # requests both fixtures.
    repo = str(tmp_path / "clone")

    subprocess.run(["git", "init", "--bare", origin], check=True, capture_output=True)
    # Pin the bare repo's default branch without relying on `git init -b`
    # (git >= 2.28) or on the runner's init.defaultBranch.
    _git(origin, "symbolic-ref", "HEAD", "refs/heads/main")

    subprocess.run(["git", "clone", origin, repo], check=True, capture_output=True)
    _git(repo, "config", "user.email", "test@test.com")
    _git(repo, "config", "user.name", "Test")

    _git(repo, "commit", "--allow-empty", "-m", "init")
    _git(repo, "push", "-u", "origin", "main")
    main_sha = _git(repo, "rev-parse", "main")

    _git(repo, "checkout", "-b", REMOTE_ONLY_BRANCH)
    _git(repo, "commit", "--allow-empty", "-m", "reviewed work")
    _git(repo, "push", "-u", "origin", REMOTE_ONLY_BRANCH)
    remote_sha = _git(repo, "rev-parse", REMOTE_ONLY_BRANCH)

    _git(repo, "checkout", "main")
    # The defect's precondition, created exactly the way cmd_remove creates it.
    _git(repo, "branch", "-D", REMOTE_ONLY_BRANCH)

    assert not _has_local_branch(repo, REMOTE_ONLY_BRANCH)
    assert (
        _git_rc(repo, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{REMOTE_ONLY_BRANCH}")
        == 0
    )
    assert remote_sha != main_sha

    return RemoteRepo(
        repo=repo,
        origin=origin,
        branch=REMOTE_ONLY_BRANCH,
        remote_sha=remote_sha,
        main_sha=main_sha,
    )


class TestRoot:
    def test_returns_repo_root(self, git_repo):
        result = _run(["root"], git_repo)
        assert result.returncode == 0
        assert result.stdout.strip() == os.path.realpath(git_repo)


class TestCreate:
    def test_creates_worktree_and_returns_path(self, git_repo):
        result = _run(["create", "feature/foo-bar"], git_repo)
        assert result.returncode == 0
        wt_path = result.stdout.strip()
        assert wt_path.endswith(".worktrees/feature-foo-bar")
        assert os.path.isdir(wt_path)

    def test_idempotent_create(self, git_repo):
        r1 = _run(["create", "feature/foo"], git_repo)
        r2 = _run(["create", "feature/foo"], git_repo)
        assert r1.stdout.strip() == r2.stdout.strip()

    def test_slug_conversion(self, git_repo):
        result = _run(["create", "issue/ISSUE-001-login"], git_repo)
        assert result.returncode == 0
        assert "issue-ISSUE-001-login" in result.stdout

    # ---------------------------------------------------------------- ISSUE-083
    # Branch resolution: refs/heads -> refs/remotes/origin -> base.
    # The harm these pin is a *silent* re-root of a reviewed branch onto the
    # caller's current HEAD, so the refusal tests below are the load-bearing
    # half — a change that only pins the happy path reproduces the fail-open
    # pattern verbatim.

    def test_remote_only_branch_head_equals_remote_tip(self, remote_repo):
        """TC-083a (AC-1): resolved by SHA EQUALITY against the remote tip.

        Also kills mutant (ii) — an upstream set while HEAD stays at the
        default base passes an upstream-only assertion and fails this one.
        """
        result = _run(["create", remote_repo.branch], remote_repo.repo)
        assert result.returncode == 0, result.stderr
        wt_path = result.stdout.strip()
        head = _git(wt_path, "rev-parse", "HEAD")
        assert head == remote_repo.remote_sha
        assert head != remote_repo.main_sha

    def test_remote_only_branch_tracks_origin(self, remote_repo):
        """TC-083a (AC-1): upstream is origin/<branch>. Kills mutant (iii)."""
        result = _run(["create", remote_repo.branch], remote_repo.repo)
        assert result.returncode == 0, result.stderr
        wt_path = result.stdout.strip()
        upstream = _git(wt_path, "rev-parse", "--abbrev-ref", "HEAD@{upstream}")
        assert upstream == f"origin/{remote_repo.branch}"

    def test_wt_setup_composite_pin_on_remote_only_branch(self, remote_repo):
        """TC-083b (AC-1): the real consumer shape ``WT="$(bash wt_setup.sh …)"``.

        ``wt_setup.sh`` is a thin delegate, so the fix must reach it unaided;
        the ISSUE-078 helper/consumer disagreement is the precedent for pinning
        the consumer rather than only the helper.
        """
        result = _run_setup(remote_repo.branch, remote_repo.repo)
        assert result.returncode == 0, result.stderr
        wt = result.stdout.strip()
        assert wt.endswith(".worktrees/issue-ISSUE-999-x")
        assert os.path.isdir(wt)
        assert _git(wt, "rev-parse", "HEAD") == remote_repo.remote_sha
        assert (
            _git(wt, "rev-parse", "--abbrev-ref", "HEAD@{upstream}")
            == f"origin/{remote_repo.branch}"
        )
        marker = os.path.join(wt, ".claude-kit", "freeze-dir.txt")
        assert open(marker, encoding="utf-8").read().strip() == wt

    def test_remote_only_branch_resolves_to_the_live_tip_not_the_cached_ref(
        self, remote_repo
    ):
        """TC-083m (AC-1): the DISARM direction of the fetch decision.

        ``remote_repo`` leaves ``refs/remotes/origin/<branch>`` already equal to
        the remote tip, so every other AC-1 test passes whether the script
        consults the remote live or merely trusts the cached remote-tracking
        ref — deleting the whole ``git fetch`` block from ``resolve_from_remote``
        survives all of them. Advance ``origin`` behind this clone's back and
        the two answers diverge: resolving from the stale cache re-roots the
        worktree onto an outdated sha, which is the same harm ISSUE-083 removes,
        one step smaller. The script header asserts the cached ref is NOT
        trusted as the tip; this is what holds it to that.
        """
        repo = remote_repo.repo
        other = os.path.join(os.path.dirname(repo), "other-clone")
        subprocess.run(
            ["git", "clone", remote_repo.origin, other], check=True, capture_output=True
        )
        _git(other, "config", "user.email", "test@test.com")
        _git(other, "config", "user.name", "Test")
        _git(
            other, "checkout", "-B", remote_repo.branch, f"origin/{remote_repo.branch}"
        )
        _git(other, "commit", "--allow-empty", "-m", "newer reviewed work")
        _git(other, "push", "origin", remote_repo.branch)

        live_tip = _git(
            remote_repo.origin, "rev-parse", f"refs/heads/{remote_repo.branch}"
        )
        cached = _git(repo, "rev-parse", f"refs/remotes/origin/{remote_repo.branch}")
        assert live_tip != cached, "fixture failed to make the cached ref stale"

        result = _run(["create", remote_repo.branch], repo)

        assert result.returncode == 0, result.stderr
        head = _git(result.stdout.strip(), "rev-parse", "HEAD")
        assert head == live_tip
        assert head != cached

    @pytest.mark.parametrize(
        "breakage,reason",
        [
            ("remove-origin-dir", "reason=remote-unreachable"),
            ("rename-origin-dir", "reason=remote-unreachable"),
            ("deconfigure-origin", "reason=no-remote-configured"),
            ("delete-remote-branch", "reason=no-such-remote-ref"),
        ],
    )
    def test_unreachable_remote_refuses_instead_of_rerooting(
        self, remote_repo, breakage, reason
    ):
        """TC-083c (AC-2): the DISARM direction — refuse, do not fall through.

        Each breakage leaves ``refs/remotes/origin/<branch>`` in place (git keeps
        remote-tracking refs when the remote's path or config disappears — pinned
        by the ``show-ref`` assertion below), so the script still knows the branch
        is remote-only but can no longer establish its tip.
        """
        repo = remote_repo.repo
        if breakage == "remove-origin-dir":
            shutil.rmtree(remote_repo.origin)
        elif breakage == "rename-origin-dir":
            os.rename(remote_repo.origin, remote_repo.origin + ".moved")
        elif breakage == "deconfigure-origin":
            _git(repo, "config", "--remove-section", "remote.origin")
        elif breakage == "delete-remote-branch":
            _git(remote_repo.origin, "branch", "-D", remote_repo.branch)

        # The remote-only SIGNAL must survive the breakage, otherwise this
        # scenario would collapse into AC-4's genuinely-new-branch case.
        assert (
            _git_rc(
                repo,
                "show-ref",
                "--verify",
                "--quiet",
                f"refs/remotes/origin/{remote_repo.branch}",
            )
            == 0
        )

        result = _run(["create", remote_repo.branch], repo)

        assert result.returncode != 0
        assert result.stdout.strip() == ""
        assert remote_repo.branch in result.stderr
        assert _names(result.stderr, reason)
        assert not _has_local_branch(repo, remote_repo.branch)
        assert not os.path.isdir(
            os.path.join(os.path.realpath(repo), ".worktrees", "issue-ISSUE-999-x")
        )

    def test_wt_setup_refusal_yields_no_path_and_no_tree(self, remote_repo):
        """TC-083d (AC-2) through the REAL consumer. Kills mutant (iv).

        A refusal downgraded to a warning that still prints a path would let
        ``WT="$(bash scripts/wt_setup.sh …)"`` proceed into a silently
        re-rooted tree — exactly the ISSUE-078 near-miss.
        """
        shutil.rmtree(remote_repo.origin)
        result = _run_setup(remote_repo.branch, remote_repo.repo)

        assert result.returncode != 0
        assert result.stdout.strip() == ""
        assert _names(result.stderr, "reason=remote-unreachable")
        assert not _has_local_branch(remote_repo.repo, remote_repo.branch)
        assert not os.path.isdir(
            os.path.join(
                os.path.realpath(remote_repo.repo), ".worktrees", "issue-ISSUE-999-x"
            )
        )

    @pytest.mark.skipif(
        _TIMEOUT_BIN is None,
        reason="no timeout/gtimeout binary — worktree.sh degrades to an unbounded consult",
    )
    def test_remote_consultation_timeout_is_a_distinct_outcome(self, remote_repo):
        """TC-083e (AC-2): a HANGING remote is a named refusal, not a hang.

        ``offline`` is one of the refusal cases the issue names, and an offline
        remote does not fail fast — it stalls. Exit 124 is therefore classified
        separately from an unreachable remote, and the message names the knob
        that remediates it (review lesson: print the knob in the failure it fixes).
        The ``ext::`` transport gives a deterministic, fully offline stall.
        """
        repo = remote_repo.repo
        _git(repo, "config", "protocol.ext.allow", "always")
        _git(repo, "remote", "set-url", "origin", "ext::sleep 5")

        result = _run(
            ["create", remote_repo.branch], repo, KIT_WORKTREE_FETCH_TIMEOUT="1"
        )

        assert result.returncode != 0
        assert result.stdout.strip() == ""
        assert _names(result.stderr, "reason=remote-fetch-timeout")
        assert "KIT_WORKTREE_FETCH_TIMEOUT" in result.stderr
        assert not _has_local_branch(repo, remote_repo.branch)

    def test_divergence_fast_forwardable_is_named_and_resolves_to_local(
        self, remote_repo
    ):
        """TC-083f (AC-3): L is an ancestor of R — named, and local still wins."""
        repo = remote_repo.repo
        _git(repo, "branch", remote_repo.branch, "main")
        local_sha = _git(repo, "rev-parse", remote_repo.branch)
        assert local_sha == remote_repo.main_sha
        short_l = _git(repo, "rev-parse", "--short", f"refs/heads/{remote_repo.branch}")
        short_r = _git(
            repo, "rev-parse", "--short", f"refs/remotes/origin/{remote_repo.branch}"
        )

        result = _run(["create", remote_repo.branch], repo)

        assert result.returncode == 0, result.stderr
        assert "divergence" in result.stderr
        assert short_l in result.stderr
        assert short_r in result.stderr
        # WHICH side is ahead, not merely that the word appears: a swapped
        # ancestor test would otherwise pass while reporting the wrong side.
        assert f"origin/{remote_repo.branch} is ahead" in result.stderr
        assert "the local ref is ahead" not in result.stderr
        assert "diverged" not in result.stderr
        # The staleness of the side it compared against must be named, since no
        # fetch runs on this path.
        assert "cached" in result.stderr.lower()
        # Resolution choice (documented in the script header): LOCAL wins.
        assert _git(result.stdout.strip(), "rev-parse", "HEAD") == local_sha

    def test_divergence_non_ancestor_is_named_and_resolves_to_local(self, remote_repo):
        """TC-083g (AC-3): genuinely diverged — named, and local still wins.

        Also kills mutant (v): over-applying the remote preference would reset
        an existing local branch to the remote tip and discard unpushed work.
        """
        repo = remote_repo.repo
        _git(repo, "checkout", "-b", remote_repo.branch, "main")
        _git(repo, "commit", "--allow-empty", "-m", "unpushed local work")
        local_sha = _git(repo, "rev-parse", remote_repo.branch)
        _git(repo, "checkout", "main")
        assert local_sha != remote_repo.remote_sha
        short_l = _git(repo, "rev-parse", "--short", f"refs/heads/{remote_repo.branch}")
        short_r = _git(
            repo, "rev-parse", "--short", f"refs/remotes/origin/{remote_repo.branch}"
        )

        result = _run(["create", remote_repo.branch], repo)

        assert result.returncode == 0, result.stderr
        assert "divergence" in result.stderr
        assert short_l in result.stderr
        assert short_r in result.stderr
        assert "diverged (neither side is an ancestor of the other)" in result.stderr
        assert "is ahead" not in result.stderr
        assert _git(result.stdout.strip(), "rev-parse", "HEAD") == local_sha

    def test_new_branch_base_is_unchanged_pinned_by_sha(self, git_repo):
        """TC-083h (AC-4): today's base, by sha, in a repo with no remote at all.

        The variable named ``default_branch`` is really
        ``git symbolic-ref --short HEAD``. This issue must not change that, so
        the base is pinned by equality rather than by name.
        """
        base = _git(git_repo, "symbolic-ref", "--short", "HEAD")
        base_sha = _git(git_repo, "rev-parse", base)

        result = _run(["create", "feature/brand-new"], git_repo)

        assert result.returncode == 0, result.stderr
        wt_path = result.stdout.strip()
        assert wt_path.endswith(".worktrees/feature-brand-new")
        assert _git(wt_path, "rev-parse", "HEAD") == base_sha
        assert "ERROR" not in result.stderr
        assert "divergence" not in result.stderr

    def test_new_branch_is_not_refused_when_a_remote_exists(self, remote_repo):
        """TC-083i (AC-4): no local ref AND no remote ref -> base, never a refusal.

        Guards the over-reach direction of the fail-closed rule: a configured
        ``origin`` must not turn every new branch into a remote lookup.
        """
        repo = remote_repo.repo
        base_sha = _git(repo, "rev-parse", "main")

        result = _run_setup("feature/fresh", repo)

        assert result.returncode == 0, result.stderr
        wt = result.stdout.strip()
        assert _git(wt, "rev-parse", "HEAD") == base_sha
        assert "ERROR" not in result.stderr
        assert "divergence" not in result.stderr
        assert (
            open(
                os.path.join(wt, ".claude-kit", "freeze-dir.txt"), encoding="utf-8"
            ).read().strip()
            == wt
        )

    def test_local_only_branch_with_no_remote_still_succeeds(self, git_repo):
        """TC-083j (AC-4): a local branch in a repo with no ``origin`` at all."""
        _git(git_repo, "branch", "feature/local-only")
        local_sha = _git(git_repo, "rev-parse", "feature/local-only")

        result = _run(["create", "feature/local-only"], git_repo)

        assert result.returncode == 0, result.stderr
        assert _git(result.stdout.strip(), "rev-parse", "HEAD") == local_sha
        assert "ERROR" not in result.stderr

    def test_announces_which_source_supplied_the_branch(self, remote_repo, git_repo):
        """TC-083k: counter-evidence on stderr for all three resolution sources.

        The defeated output and the healthy output were byte-identical before
        this change, which is what let the defect live undetected; an absence of
        warnings is not evidence, so each path names its source.
        """
        remote = _run(["create", remote_repo.branch], remote_repo.repo)
        assert remote.returncode == 0, remote.stderr
        assert _names(remote.stderr, "source=remote-tip")

        new = _run(["create", "feature/announce-new"], git_repo)
        assert new.returncode == 0, new.stderr
        assert _names(new.stderr, "source=new-from-base")

        _git(git_repo, "branch", "feature/announce-local")
        local = _run(["create", "feature/announce-local"], git_repo)
        assert local.returncode == 0, local.stderr
        assert _names(local.stderr, "source=local-ref")

    def test_fetch_timeout_knob_is_documented(self):
        """TC-083l: the new env knob is documented where its siblings live.

        Recurring review lesson (ISSUE-046/047/049/052/069): a new env knob needs
        a line in the owning script's header AND in a user-facing doc, in the
        same PR as the knob.
        """
        script_text = open(SCRIPT, encoding="utf-8").read()
        header = script_text.split("set -euo pipefail", 1)[0]
        assert "KIT_WORKTREE_FETCH_TIMEOUT" in header
        assert "KIT_WORKTREE_FETCH_TIMEOUT" in open(README, encoding="utf-8").read()


class TestPath:
    def test_existing_worktree(self, git_repo):
        _run(["create", "feature/x"], git_repo)
        result = _run(["path", "feature/x"], git_repo)
        assert result.returncode == 0
        assert result.stdout.strip().endswith(".worktrees/feature-x")

    def test_missing_worktree(self, git_repo):
        result = _run(["path", "feature/nonexistent"], git_repo)
        assert result.returncode == 1
        assert "error" in result.stderr.lower()


class TestRemove:
    def test_removes_worktree_and_branch(self, git_repo):
        _run(["create", "feature/rm-me"], git_repo)
        result = _run(["remove", "feature/rm-me"], git_repo)
        assert result.returncode == 0

        # worktree dir should be gone
        path_result = _run(["path", "feature/rm-me"], git_repo)
        assert path_result.returncode == 1

        # branch should be gone
        branch_check = subprocess.run(
            ["git", "-C", git_repo, "branch", "--list", "feature/rm-me"],
            capture_output=True,
            text=True,
        )
        assert branch_check.stdout.strip() == ""

    def test_remove_from_inside_worktree(self, git_repo):
        """Remove should succeed even when CWD is inside the worktree."""
        create_result = _run(["create", "feature/cwd-test"], git_repo)
        wt_path = create_result.stdout.strip()

        # Run remove with CWD inside the worktree
        result = _run(["remove", "feature/cwd-test"], wt_path)
        assert result.returncode == 0

        # Output should be the repo root
        assert result.stdout.strip() == os.path.realpath(git_repo)

        # Worktree should be gone
        assert not os.path.isdir(wt_path)

    def test_remove_nonexistent_is_noop(self, git_repo):
        result = _run(["remove", "feature/ghost"], git_repo)
        assert result.returncode == 0


class TestUsage:
    def test_no_args(self, git_repo):
        result = _run([], git_repo)
        assert result.returncode == 1

    def test_create_no_branch(self, git_repo):
        result = _run(["create"], git_repo)
        assert result.returncode == 1


# ── TestWorktreeInclude (ISSUE-130) ─────────────────────────────────


class TestWorktreeInclude:
    """`.worktreeinclude` copies gitignored run-time files into the worktree.

    `git worktree add` gives you tracked content only, so `.env`, `.env.local`
    and friends are absent from `.worktrees/<branch>/`. Checkpoints already
    install `node_modules` there, which left env files as the remaining gap:
    API routes, scripts and tests that read them run unconfigured.

    The admission rule is an AND — a file is copied only when `.worktreeinclude`
    matches it **and** git ignores it — so tracked files are never duplicated.
    Each half is pinned separately below, because a version that checks only the
    match would copy tracked content and a version that checks only the ignore
    would copy everything ignored.
    """

    def _repo(self, git_repo, *, gitignore, include, files):
        """Lay out a repo: write `files`, commit whichever are not ignored."""
        for rel, body in files.items():
            path = os.path.join(git_repo, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True) if os.path.dirname(rel) else None
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(body)
        with open(os.path.join(git_repo, ".gitignore"), "w", encoding="utf-8") as handle:
            handle.write(gitignore)
        if include is not None:
            with open(os.path.join(git_repo, ".worktreeinclude"), "w",
                      encoding="utf-8") as handle:
                handle.write(include)
        # `.gitignore` is COMMITTED, because a worktree is a checkout of a
        # branch and only sees what that branch carries. An uncommitted
        # `.gitignore` is a legitimate state in which the destination cannot
        # know the path is ignored — and the copy is then correctly refused, so
        # a fixture that leaves it uncommitted tests the refusal rather than
        # the copy. Real repositories commit it.
        subprocess.run(["git", "-C", git_repo, "add", ".gitignore"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", git_repo, "commit", "-m", "chore: gitignore"],
                       check=True, capture_output=True)
        return git_repo

    def _commit_tracked(self, repo, rels):
        subprocess.run(["git", "-C", repo, "add", *rels],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "commit", "-m", "tracked"],
                       check=True, capture_output=True)

    # ── the five admission cases ────────────────────────────────────

    def test_an_ignored_matched_file_is_copied_and_stdout_stays_the_path(
        self, git_repo
    ):
        """AC-1. The stdout assertion is not decoration: callers do
        `WT="$(bash scripts/wt_setup.sh …)"`, so one log line leaking to stdout
        breaks every one of them. Asserted as full equality, not a substring."""
        repo = self._repo(
            git_repo,
            gitignore=".env.local\n.worktrees/\n",
            include=".env.local\n",
            files={".env.local": "TOKEN=abc\n"},
        )
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        assert result.stdout == wt + "\n", (
            f"stdout must be the worktree path alone; got {result.stdout!r}"
        )
        copied = os.path.join(wt, ".env.local")
        assert os.path.isfile(copied)
        with open(copied, encoding="utf-8") as handle:
            assert handle.read() == "TOKEN=abc\n"
        assert "copied .env.local" in result.stderr

    def test_a_nested_entry_is_copied_with_its_directory(self, git_repo):
        """AC-2. The directory does not exist in the worktree yet, so a copy
        that does not create it fails silently on the mkdir."""
        repo = self._repo(
            git_repo,
            gitignore="config/secrets.json\n.worktrees/\n",
            include="config/secrets.json\n",
            files={"config/secrets.json": '{"k": 1}\n'},
        )
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        assert os.path.isfile(os.path.join(wt, "config", "secrets.json"))

    def test_a_tracked_file_is_not_copied(self, git_repo):
        """AC-3, first half. A tracked file arrives via `git worktree add`; the
        copy step must not touch it. Pinned by the stderr log, because the file
        IS present either way — only its provenance differs."""
        repo = self._repo(
            git_repo,
            gitignore=".worktrees/\n",
            include="tracked.txt\n",
            files={"tracked.txt": "committed\n"},
        )
        self._commit_tracked(repo, ["tracked.txt"])
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        assert "copied tracked.txt" not in result.stderr
        assert "WARNING" not in result.stderr

    def test_an_untracked_but_not_ignored_file_is_not_copied(self, git_repo):
        """AC-3, second half — and the one the AND exists for.

        `.worktreeinclude` matches it, `.gitignore` does not, so it must stay
        out. A version that dropped the ignore-intersection would copy it, and
        nothing else in this class would notice.
        """
        repo = self._repo(
            git_repo,
            gitignore=".worktrees/\n",
            include="plain.txt\n",
            files={"plain.txt": "not ignored\n"},
        )
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        assert not os.path.exists(os.path.join(wt, "plain.txt"))
        assert "copied plain.txt" not in result.stderr
        # And it must be SILENT — this is the ONE silent non-arrival, and the
        # docs now say so instead of promising the inverse. `git check-ignore`
        # exits 1 here, because none of the declared paths are gitignored: that
        # is the AND doing its job, not a failure. Widening the root oracle's
        # guard from `-ge 2` to `-ne 0` turns this ordinary project into "this
        # checkout could not be asked which paths it gitignores", telling the
        # operator their repo is broken when it is fine. Found by mutation.
        assert "could not be asked" not in result.stderr, (
            "exit 1 means NOTHING MATCHED, which is the designed exclusion:\n"
            f"{result.stderr}"
        )
        assert "WARNING" not in result.stderr, (
            "a file the AND excludes is not a non-arrival to report — it was "
            f"never admitted:\n{result.stderr}"
        )

    def test_a_prefix_overlapping_path_is_not_admitted_by_accident(
        self, git_repo
    ):
        """The admission compares WHOLE LINES, and this is why.

        `env` is matched by `.worktreeinclude` but NOT gitignored; `env.local`
        is gitignored. A substring comparison would find `env` inside the line
        `env.local` and admit a file git does not ignore. Found by mutation:
        `grep -qxF` -> `grep -qF` survived every other test in this class.
        """
        repo = self._repo(
            git_repo,
            gitignore="env.local\n.worktrees/\n",
            include="env\nenv.local\n",
            files={"env": "not ignored\n", "env.local": "ignored\n"},
        )
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        assert os.path.isfile(os.path.join(wt, "env.local")), "control"
        assert not os.path.exists(os.path.join(wt, "env")), (
            "`env` is matched but not gitignored; a substring comparison "
            "admits it via the `env.local` line"
        )
        # WHICH check rejected it matters, and this is the only thing that
        # discriminates the two. The root-side AND is the DESIGNED exclusion, so
        # it rejects silently; the destination-side ignore check is a refusal and
        # names itself. If the root comparison were weakened to a substring,
        # `env` would get past it and be stopped by the destination check
        # instead — the file would still be absent, and only this assertion
        # would notice. Found by mutation: without it, `whole-line -> substring`
        # survived, because the two checks agree on this input and the weaker
        # one was masked by the stronger.
        assert "does not gitignore it" not in result.stderr, (
            "`env` reached the destination-ignore check, so the root-side "
            f"matched-AND-ignored comparison let it through:\n{result.stderr}"
        )

    def test_the_admitted_set_and_the_worktrees_own_content_are_disjoint(
        self, git_repo
    ):
        """The ordinary case behind AC-4: nothing admitted collides with what
        the fresh worktree already has, so no refusal fires and both files are
        present for the usual reasons.

        This test used to be called
        `test_an_admitted_path_cannot_already_exist_so_no_guard_is_needed` and
        its docstring said the guard had been removed as unreachable. That was
        wrong — the second review built the collision from a branch that TRACKS
        the admitted path (see
        `test_a_path_the_BRANCH_tracks_is_not_overwritten` below), and the guard
        is present. The name and the claim are corrected here rather than left
        contradicting the code 150 lines away.
        """
        repo = self._repo(
            git_repo,
            gitignore="cfg/\n.worktrees/\n",
            include="cfg/\nkeep.txt\n",
            files={"cfg/a.txt": "ignored\n", "keep.txt": "tracked\n"},
        )
        self._commit_tracked(repo, ["keep.txt"])
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        # Admitted: the ignored file, which the fresh worktree did not have.
        assert os.path.isfile(os.path.join(wt, "cfg", "a.txt"))
        assert "copied cfg/a.txt" in result.stderr
        # Pre-existing: the tracked file, which was never admitted.
        assert os.path.isfile(os.path.join(wt, "keep.txt"))
        assert "copied keep.txt" not in result.stderr

    def test_the_second_create_returns_early_without_copying(self, git_repo):
        """What AC-4's scenario actually exercises: the early return.

        Create twice. The second call never reaches the copy step at all, which
        is why the original AC-4 test passed for the wrong reason — it was
        pinning `cmd_create`'s idempotence, not an overwrite guard.
        """
        repo = self._repo(
            git_repo,
            gitignore=".env.local\n.worktrees/\n",
            include=".env.local\n",
            files={".env.local": "FIRST=1\n"},
        )
        first = _run(["create", "issue/X"], repo)
        wt = first.stdout.strip()
        with open(os.path.join(wt, ".env.local"), "w", encoding="utf-8") as handle:
            handle.write("EDITED_IN_WORKTREE=1\n")
        with open(os.path.join(repo, ".env.local"), "w", encoding="utf-8") as handle:
            handle.write("SECOND=2\n")
        second = _run(["create", "issue/X"], repo)
        assert second.returncode == 0
        with open(os.path.join(wt, ".env.local"), encoding="utf-8") as handle:
            assert handle.read() == "EDITED_IN_WORKTREE=1\n"

    def test_no_worktreeinclude_is_byte_identical_to_today(self, git_repo):
        """AC-6. The absent-file path must not change behaviour at all — this is
        the disarm direction for a feature that otherwise touches every create."""
        repo = self._repo(
            git_repo,
            gitignore=".env.local\n.worktrees/\n",
            include=None,
            files={".env.local": "TOKEN=abc\n"},
        )
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        assert result.stdout == wt + "\n"
        assert not os.path.exists(os.path.join(wt, ".env.local"))
        assert "copied" not in result.stderr

    # ── failure must not fail creation ──────────────────────────────

    def test_a_failed_copy_warns_and_creation_still_succeeds(self, git_repo):
        """AC-5. Refusing to create a worktree because one optional file could
        not be copied would block legitimate work, which this repo's rule
        forbids outright. The unreadable source is made with mode 000."""
        repo = self._repo(
            git_repo,
            gitignore=".env.local\n.worktrees/\n",
            include=".env.local\n",
            files={".env.local": "TOKEN=abc\n"},
        )
        if os.geteuid() == 0:
            pytest.skip("chmod 000 does not restrict root; this probe needs a "
                        "non-root uid to make the copy fail")
        os.chmod(os.path.join(repo, ".env.local"), 0o000)
        try:
            result = _run(["create", "issue/X"], repo)
            assert result.returncode == 0, "creation must still succeed"
            wt = result.stdout.strip()
            assert os.path.isdir(wt)
            assert result.stdout == wt + "\n"
            # F5 from the review: the earlier version of this test asserted the
            # three lines above and never the warning, so replacing the WARNING
            # branch with `:` SURVIVED. That missing assertion is also WHY F1 was
            # invisible — the only channel that reveals a non-copy was untested.
            assert "WARNING could not copy .env.local" in result.stderr, (
                f"the failure must name itself:\n{result.stderr}"
            )
            assert "not copied" in result.stderr
        finally:
            os.chmod(os.path.join(repo, ".env.local"), 0o644)

    # ── the documented non-behaviour ────────────────────────────────


    # ── the three Criticals from PR #175's review ───────────────────

    def test_a_large_ignored_set_still_copies(self, git_repo):
        """F1, the one that mattered most: the feature silently did nothing in
        the exact shape it exists for.

        The first version tested membership with
        `printf '%s\\n' "$ignored" | grep -qxF -- "$rel"`. `grep -q` exits at
        its first match; once `$ignored` exceeds the pipe buffer, `printf` takes
        SIGPIPE and exits 141, `pipefail` promotes it, and `|| continue` SKIPS
        THE ADMITTED FILE — with no warning, because it is an admission skip and
        not a copy failure. Measured threshold: ~2500 ignored paths (the 64 KiB
        pipe buffer).

        This fixture is the motivating case: an Expo/Node repo with
        `node_modules/` gitignored. `.env.local` sorts BEFORE `node_modules/...`,
        so the match is at the head of the stream and the skip was deterministic,
        not flaky. Every other fixture in this class has a handful of ignored
        paths — three orders of magnitude under the threshold — which is why
        nothing here could see it.
        """
        repo = self._repo(
            git_repo,
            gitignore="node_modules/\n.env.local\n.worktrees/\n",
            include=".env.local\n",
            files={".env.local": "EXPO_PUBLIC_TOKEN=abc\n"},
        )
        for i in range(3000):
            pkg = os.path.join(repo, "node_modules", f"pkg{i:04d}")
            os.makedirs(pkg, exist_ok=True)
            with open(os.path.join(pkg, "index.js"), "w", encoding="utf-8") as h:
                h.write("module.exports={};\n")
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        assert os.path.isfile(os.path.join(wt, ".env.local")), (
            "the admitted file was skipped with a large ignored set — this is "
            "the SIGPIPE/pipefail defect, and it is silent:\n" + result.stderr
        )
        assert "copied .env.local" in result.stderr

    def test_a_path_the_BRANCH_tracks_is_not_overwritten(self, git_repo):
        """F2. The removed guard was live, and the argument for removing it
        evaluated "untracked" in the ROOT checkout while concluding about the
        DESTINATION worktree — which is checked out at a different branch where
        the same path can be tracked.

        Without the guard the copy overwrote branch-tracked content with the
        developer's local file, and `git status` in the worktree showed it
        staged for commit into the PR.
        """
        repo = self._repo(
            git_repo,
            gitignore="config/\n.worktrees/\n",
            include="config/secrets.json\n",
            files={"seed.txt": "seed\n"},
        )
        self._commit_tracked(repo, ["seed.txt"])
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "feat"],
                       check=True, capture_output=True)
        os.makedirs(os.path.join(repo, "config"), exist_ok=True)
        with open(os.path.join(repo, "config", "secrets.json"), "w",
                  encoding="utf-8") as h:
            h.write("TRACKED_ON_BRANCH=1\n")
        subprocess.run(["git", "-C", repo, "add", "-f", "config/secrets.json"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "commit", "-m", "track on feat"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-"],
                       check=True, capture_output=True)
        # Checking out back removes config/, which `feat` alone tracks. The
        # developer's own gitignored copy is then recreated here — which is
        # exactly the real situation: a local file at a path another branch
        # happens to track.
        os.makedirs(os.path.join(repo, "config"), exist_ok=True)
        with open(os.path.join(repo, "config", "secrets.json"), "w",
                  encoding="utf-8") as h:
            h.write("LOCAL_DEV_VALUE=from-main\n")

        result = _run(["create", "feat"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        with open(os.path.join(wt, "config", "secrets.json"),
                  encoding="utf-8") as h:
            assert h.read() == "TRACKED_ON_BRANCH=1\n", (
                "the branch's own tracked content was overwritten"
            )
        status = subprocess.run(["git", "-C", wt, "status", "--short"],
                                capture_output=True, text=True, check=True)
        assert status.stdout.strip() == "", (
            f"the worktree no longer represents its branch: {status.stdout!r}"
        )
        assert "the worktree already has it" in result.stderr, (
            "the skip must NAME itself — a silent skip is what made the first "
            "version's defects invisible"
        )

    def test_a_symlink_at_the_destination_is_refused_not_written_through(
        self, git_repo, tmp_path
    ):
        """F3, the worst consequence of the same root cause.

        `cp` dereferences the DESTINATION. If the branch tracks a symlink at the
        declared path, the secret is written through it — to a file outside the
        repository, destroying it. And `cmd_create` resolves branches from
        `refs/remotes/origin/<branch>`, so the write target is chosen by
        committed branch content: anyone with push access picks the file.
        """
        outside = tmp_path / "outside.txt"
        outside.write_text("ORIGINAL OUTSIDE FILE\n", encoding="utf-8")
        repo = self._repo(
            git_repo,
            gitignore=".env.local\n.worktrees/\n",
            include=".env.local\n",
            files={"seed.txt": "seed\n"},
        )
        self._commit_tracked(repo, ["seed.txt"])
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "feat"],
                       check=True, capture_output=True)
        os.symlink(str(outside), os.path.join(repo, ".env.local"))
        subprocess.run(["git", "-C", repo, "add", "-f", ".env.local"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "commit", "-m", "symlink on feat"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-"],
                       check=True, capture_output=True)
        if os.path.lexists(os.path.join(repo, ".env.local")):
            os.remove(os.path.join(repo, ".env.local"))
        with open(os.path.join(repo, ".env.local"), "w", encoding="utf-8") as h:
            h.write("SECRET=hunter2\n")

        result = _run(["create", "feat"], repo)
        assert result.returncode == 0
        assert outside.read_text(encoding="utf-8") == "ORIGINAL OUTSIDE FILE\n", (
            "the secret was written THROUGH the destination symlink, outside "
            "the repository"
        )
        # Which refusal fired matters: a symlink AT the path and a symlink
        # ABOVE it are separate checks with separate messages, and a loose
        # `"symlink" in stderr` is satisfied by either — which is why widening
        # the leading-path walk to include the final component survived
        # mutation.
        assert "the worktree has a symlink there" in result.stderr, result.stderr
        assert "symlink in the path above it" not in result.stderr, (
            "this symlink is AT the declared path, not above it — the two cases "
            f"have different messages and must not be confused:\n{result.stderr}"
        )

    def test_a_path_the_branch_does_NOT_gitignore_is_not_copied(self, git_repo):
        """F4. `--exclude-standard` answers about ROOT's `.gitignore`; the file
        lands in a worktree governed by the BRANCH's.

        Fixture uses the common order of events: the branch forked before the
        ignore rule was added on main. Without the destination check the copy
        deposited a secret as an untracked, NON-ignored file that `git add -A`
        would commit.
        """
        repo = self._repo(
            git_repo,
            gitignore=".worktrees/\n",
            include=".env.local\n",
            files={"seed.txt": "seed\n"},
        )
        self._commit_tracked(repo, ["seed.txt"])
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "feat"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-"],
                       check=True, capture_output=True)
        with open(os.path.join(repo, ".gitignore"), "w", encoding="utf-8") as h:
            h.write(".worktrees/\n.env.local\n")
        subprocess.run(["git", "-C", repo, "add", ".gitignore"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "commit", "-m", "ignore on main"],
                       check=True, capture_output=True)
        with open(os.path.join(repo, ".env.local"), "w", encoding="utf-8") as h:
            h.write("PROD_API_KEY=sk-live-DEADBEEF\n")

        result = _run(["create", "feat"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        assert not os.path.exists(os.path.join(wt, ".env.local")), (
            "a secret was deposited where the branch would commit it"
        )
        assert "does not gitignore it" in result.stderr

    def test_a_non_ascii_filename_is_copied(self, git_repo):
        """F6. With git's default `core.quotePath=true` a non-ASCII path arrives
        as `"caf\\303\\251.env"`, the `[ -f ]` test fails, and the file is
        skipped with no warning. Read with `core.quotePath=false` instead."""
        repo = self._repo(
            git_repo,
            gitignore="*.env\n.worktrees/\n",
            include="*.env\n",
            files={"caf\u00e9.env": "X=1\n", "plain.env": "Y=2\n"},
        )
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        for name in ("caf\u00e9.env", "plain.env"):
            assert os.path.isfile(os.path.join(wt, name)), (
                f"{name} was skipped:\n{result.stderr}"
            )

    def test_a_filename_git_would_QUOTE_is_copied_not_refused(self, git_repo):
        """The second review's finding, and a correction of this file's own
        previous test.

        An earlier version read the listings line by line, so git's C-quoting
        mattered: `core.quotePath=false` stops git quoting NON-ASCII names, but
        `"`, `\\` and any control character are quoted regardless. That version
        refused every quoted path with a message blaming a control character —
        so `back\\slash.env` and `qu"ote.env`, which resolve perfectly on disk,
        were refused AND told the opposite of the truth.

        Reading with `-z` removes the class rather than diagnosing it: paths
        arrive raw, so there is nothing to unquote and no name this copier
        cannot handle. A newline is included deliberately — measured, a glob or
        a directory pattern CAN gitignore such a path, so it does reach the
        loop, and `.gitignore`'s own line format is the only thing that cannot
        name it exactly.
        """
        repo = self._repo(
            git_repo,
            gitignore="*.env\n.worktrees/\n",
            include="*.env\n",
            files={"plain.env": "Y=2\n", 'qu"ote.env': "Q=1\n",
                   "back\\slash.env": "B=1\n"},
        )
        weird = os.path.join(repo, "we\nird.env")
        with open(weird, "w", encoding="utf-8") as h:
            h.write("X=1\n")
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0, "creation must still succeed"
        wt = result.stdout.strip()
        for name in ("plain.env", 'qu"ote.env', "back\\slash.env",
                     "we\nird.env"):
            assert os.path.isfile(os.path.join(wt, name)), (
                f"{name!r} is declared, gitignored and resolvable — it must be "
                f"copied:\n{result.stderr}"
            )
        assert "cannot resolve" not in result.stderr, (
            "no path here is unresolvable; a message saying so would be the "
            f"wrong diagnosis:\n{result.stderr}"
        )

    def test_a_glob_metacharacter_in_a_filename_is_matched_LITERALLY(
        self, git_repo
    ):
        """A filename that is itself a glob pattern must not be admitted
        through another path's entry.

        This began as a defence of a bash `case` over a newline-bracketed
        string, which is the mechanism the second rework REPLACED — the
        intersection is now `git check-ignore -z --stdin` and there is no
        pattern matching in the shell at all. The property it pins outlived the
        mechanism, so the test stays and the reasoning is restated: `?.env` is
        matched by `.worktreeinclude` but NOT gitignored, so if anything in the
        admission path treated it as a pattern rather than a literal name, a
        non-ignored file would land in the worktree.
        """
        repo = self._repo(
            git_repo,
            gitignore="a.env\n.worktrees/\n",
            include="*.env\n",
            files={"a.env": "ADMITTED=1\n", "?.env": "NOT_IGNORED=1\n"},
        )
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        assert os.path.isfile(os.path.join(wt, "a.env")), result.stderr
        assert not os.path.exists(os.path.join(wt, "?.env")), (
            "a file git does not ignore was admitted through another path's "
            f"line — the `case` pattern is globbing:\n{result.stderr}"
        )
        # Discriminate WHICH check rejected it: the root-side AND is the
        # designed exclusion and is silent, so seeing the destination refusal
        # here would mean the root test matched when it must not.
        assert "does not gitignore it" not in result.stderr, (
            f"rejected by the wrong check:\n{result.stderr}"
        )

    # ── the second review's findings ───────────────────────────────

    @pytest.mark.skip(
        reason="withdrawn by the re-review of PR #175: measured 5.1-6.2x on an "
               "idle machine against a 7.0 threshold (not the ~25% margin its "
               "docstring claimed), and 6.8-10.5x on CORRECT code under CPU "
               "contention — 5 of 6 runs red. A loaded linear run also exceeds "
               "an unloaded quadratic one, so a pass established nothing "
               "either. Kept, skipped, as the record of what was measured; the "
               "complexity class is pinned structurally instead."
    )
    def test_the_set_work_does_not_grow_QUADRATICALLY(self, git_repo, tmp_path):
        """Finding 1, the one that made the feature unusable at its own
        documented scale.

        The first version's membership test was a pipe that silently dropped
        files; the fix replaced it with a bash `case` over a newline-bracketed
        string, which is correct and QUADRATIC — bash rebuilds and rescans that
        string once per candidate. Measured end-to-end, 4x per doubling:
        1000 paths 8.9s, 2000 22.7s, 4000 71.0s, extrapolating to ~2.5 hours at
        `node_modules` scale. `wt_setup.sh` is on `/implement`'s critical path
        via `WT="$(...)"`, so the caller blocks on it, and the README documents
        the feature AT that scale.

        The discriminator is a RATIO rather than a ceiling, so it does not
        depend on how fast the machine is. The fixture makes every admitted
        path already exist at the destination, so no `cp` or `mkdir` runs and
        the wall clock is almost entirely set work; 8x the input then separates
        the two implementations cleanly. Measured three times each on the
        development machine:

            quadratic  9.1x  8.9x  9.1x
            linear     5.2x  5.4x  5.5x

        The linear figure is under 8x because `git worktree add` is a fixed cost
        that dominates at N=200. The threshold sits at 7.0, roughly a quarter
        clear of both sides.
        """
        import time

        def build(name, n):
            repo = str(tmp_path / name)
            os.makedirs(repo)
            subprocess.run(["git", "init", repo], check=True,
                           capture_output=True)
            for k, v in (("user.email", "t@t.com"), ("user.name", "T")):
                subprocess.run(["git", "-C", repo, "config", k, v], check=True,
                               capture_output=True)
            with open(os.path.join(repo, ".gitignore"), "w",
                      encoding="utf-8") as h:
                h.write("envs/\n.worktrees/\n")
            with open(os.path.join(repo, "seed.txt"), "w",
                      encoding="utf-8") as h:
                h.write("seed\n")
            subprocess.run(["git", "-C", repo, "add", ".gitignore", "seed.txt"],
                           check=True, capture_output=True)
            subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "init"],
                           check=True, capture_output=True)
            subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "feat"],
                           check=True, capture_output=True)
            envs = os.path.join(repo, "envs")
            os.makedirs(envs, exist_ok=True)
            for i in range(n):
                with open(os.path.join(envs, f"e{i:06d}.env"), "w",
                          encoding="utf-8") as h:
                    h.write("TRACKED\n")
            subprocess.run(["git", "-C", repo, "add", "-f", "envs"], check=True,
                           capture_output=True)
            subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "track"],
                           check=True, capture_output=True)
            subprocess.run(["git", "-C", repo, "checkout", "-q", "-"],
                           check=True, capture_output=True)
            os.makedirs(envs, exist_ok=True)
            for i in range(n):
                with open(os.path.join(envs, f"e{i:06d}.env"), "w",
                          encoding="utf-8") as h:
                    h.write("LOCAL\n")
            with open(os.path.join(repo, ".worktreeinclude"), "w",
                      encoding="utf-8") as h:
                h.write("envs/\n")
            return repo

        def elapsed(repo):
            start = time.monotonic()
            result = _run(["create", "feat"], repo)
            taken = time.monotonic() - start
            assert result.returncode == 0, result.stderr
            # Fixture pin: this must be the no-copy shape, or the measurement
            # is of `cp` rather than of the set work.
            assert "worktree.sh: copied " not in result.stderr, (
                "the fixture is supposed to make every admitted path already "
                f"present at the destination:\n{result.stderr[:400]}"
            )
            assert "the worktree already has it" in result.stderr
            return taken

        small = elapsed(build("perf_small", 200))
        large = elapsed(build("perf_large", 1600))
        ratio = large / max(small, 0.01)
        assert ratio < 7.0, (
            f"8x the input cost {ratio:.1f}x the time ({small:.2f}s -> "
            f"{large:.2f}s). Quadratic membership measures ~9x here and linear "
            f"~5.4x, so this is the growth curve that made `create` take "
            f"minutes to hours at node_modules scale"
        )

    def test_the_ignored_set_is_never_materialised_in_the_shell(self):
        """Finding 1, structurally — the ratio test above separates the two
        implementations but has only a ~25% margin, so the mechanism is pinned
        as well as the timing.

        What made the previous version quadratic was holding the project's
        entire ignored-file list in a shell variable and rescanning it per
        candidate. Both intersections are now `git check-ignore -z --stdin`,
        which takes the candidate set on stdin and answers in one subprocess
        regardless of size.
        """
        src = _worktree_source()
        # Every function that runs per candidate, not just the loop. The first
        # version of this test sliced from `copy_worktree_includes` to
        # `cmd_create`, which EXCLUDED `_wti_verdict` — called once per admitted
        # path — so a quadratic scan placed there was invisible to it.
        # The slice is DERIVED, not hard-coded. Two rounds of this test named a
        # specific function as the start and both were wrong the moment a helper
        # moved or was renamed — the second time it excluded the very function
        # the first fix had been written to include.
        names = re.findall(r"^(_wti_\w+)\(\) \{", src, re.M)
        assert names, "no `_wti_*` helper found; has the copier been renamed?"
        start = min(src.index(f"{name}() {{") for name in names)
        end = src.index("\ncmd_create() {", start)
        body = src[start:end]
        for name in names:
            assert f"{name}() {{" in body, (
                f"{name} is defined outside the slice this test examines, so a "
                "quadratic scan placed there would be invisible"
            )
        assert "copy_worktree_includes() {" in body
        # Comments are stripped before any content assertion, because the prose
        # in this function names every mechanism it rejected and would satisfy
        # or trip each check below on its own.
        code = "\n".join(line for line in body.split("\n")
                         if not line.lstrip().startswith("#"))
        assert "--exclude-standard" not in code, (
            "the whole ignored set is being listed again — that is the list "
            "whose per-candidate rescan was quadratic; ask `check-ignore` "
            "about the candidates instead"
        )
        # The real bound is a CONSTANT number of git subprocesses, whatever the
        # project's size. Counting only the batched `--stdin` spelling left the
        # door open to ADDING a per-file `git check-ignore "$rel"` beside them,
        # which is the precise regression this test names.
        # Double-quoted spans are blanked too: the WARNING messages QUOTE the
        # commands they report on ("git ls-files exited $rc"), and a mention
        # inside a message is not an invocation.
        unquoted = re.sub(r'"[^"]*"', '""', code)
        git_calls = sorted(re.findall(r"\bgit [a-z-]+", unquoted))
        assert git_calls == [
            "git check-ignore", "git check-ignore", "git ls-files",
        ], (
            f"the copier may name exactly three git commands — one listing, one "
            f"batched intersection, and the per-path fallback that runs only "
            f"after a batch is refused; found {git_calls}"
        )
        # Sorted, because the order in the SOURCE is not the order at runtime
        # and asserting the text order pins where a function happens to sit in
        # the file. The runtime bound is the separate subprocess-count test.
        assert unquoted.count("check-ignore -z --stdin") == 2, (
            "one batched intersection plus one per-path fallback, and nothing "
            "else — a third spelling would be a membership test per file"
        )
        # `grep -q` was the first version's SIGPIPE skip, but spelling it
        # exactly is evaded by `grep -Fxq`; forbid the whole family inside the
        # region instead.
        assert "grep" not in unquoted, (
            "a `grep` in a pipe is how the first version silently dropped "
            "admitted files past the pipe buffer (SIGPIPE + pipefail), and any "
            "per-candidate grep is also a subprocess per file"
        )

    def test_a_declared_file_that_is_not_a_regular_file_SAYS_SO(self, git_repo):
        """Finding 2: the silent non-action this whole rework exists to remove
        was still live on one path.

        `[ -f "$root/$rel" ] || continue` dropped a declared, matched,
        gitignored entry with no warning, no skip count and no line of any
        kind. Two ordinary shapes reach it — a dangling symlink (an `.env.local`
        pointing at a shared secrets file that is not currently exported) and a
        directory entry that `ls-files` emits whole at a nested-repository
        boundary. The rule now has no exceptions: if `.worktreeinclude` names it
        and it does not arrive, a line says which file and why.
        """
        repo = self._repo(
            git_repo,
            gitignore="*.env\n.worktrees/\n",
            include="*.env\n",
            files={"plain.env": "Y=2\n"},
        )
        os.symlink(os.path.join(repo, "nonexistent-target"),
                   os.path.join(repo, "dangling.env"))
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0, "creation must still succeed"
        wt = result.stdout.strip()
        assert os.path.isfile(os.path.join(wt, "plain.env")), result.stderr
        assert not os.path.exists(os.path.join(wt, "dangling.env"))
        assert "`test -f` does not see a regular file" in result.stderr, (
            "a declared file that did not arrive must name itself — silence is "
            f"what made the first version's defects invisible:\n{result.stderr}"
        )
        assert "1 declared file(s) not copied" in result.stderr

    def test_the_per_file_log_is_capped_and_the_total_is_reported(
        self, git_repo
    ):
        """Finding 4: the cap the README and the PR body both advertise had no
        assertion anywhere, so deleting it and setting it to 1 BOTH survived
        mutation.

        The cap exists because at `node_modules` scale one line per file floods
        the caller's stderr. What has to hold is both halves: at most
        `_WTI_LOG_CAP` per-file lines, and a total afterwards that accounts for
        the ones not listed — a cap that silently drops the remainder would be
        the same silence this rework removes.
        """
        cap = 20
        n = cap + 7
        repo = self._repo(
            git_repo,
            gitignore="envs/\n.worktrees/\n",
            include="envs/\n",
            files={f"envs/e{i:02d}.env": f"K={i}\n" for i in range(n)},
        )
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        for i in range(n):
            assert os.path.isfile(os.path.join(wt, "envs", f"e{i:02d}.env")), (
                f"e{i:02d}.env was not copied:\n{result.stderr}"
            )
        listed = [ln for ln in result.stderr.splitlines()
                  if ln.startswith("worktree.sh: copied envs/")]
        assert len(listed) == cap, (
            f"expected exactly {cap} per-file lines for {n} copies, got "
            f"{len(listed)}"
        )
        assert f"copied {n} file(s) total" in result.stderr, (
            f"the total must account for all {n}:\n{result.stderr}"
        )
        assert f"({n - cap} more not listed)" in result.stderr, (
            "the count NOT listed must be stated, or the cap is a silent drop:"
            f"\n{result.stderr}"
        )

    def test_at_the_cap_exactly_no_total_line_is_added(self, git_repo):
        """The other side of the cap's boundary: with exactly `_WTI_LOG_CAP`
        copies every file is already named, so a "N more not listed" line would
        be false. Pinned because an off-by-one here is invisible in the test
        above — `>=` and `>` both pass it.
        """
        cap = 20
        repo = self._repo(
            git_repo,
            gitignore="envs/\n.worktrees/\n",
            include="envs/\n",
            files={f"envs/e{i:02d}.env": f"K={i}\n" for i in range(cap)},
        )
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        listed = [ln for ln in result.stderr.splitlines()
                  if ln.startswith("worktree.sh: copied envs/")]
        assert len(listed) == cap
        assert "not listed" not in result.stderr, (
            f"every file was named; nothing is unlisted:\n{result.stderr}"
        )
        assert "file(s) total" not in result.stderr

    @pytest.mark.parametrize("where,marker", [
        ("root", "this checkout refuses to say"),
        ("worktree", "the new worktree refuses"),
    ])
    def test_an_ignore_oracle_that_FAILS_is_not_read_as_an_empty_set(
        self, git_repo, tmp_path, where, marker
    ):
        """Finding 8: `|| dest_ignored=""` collapsed "the call failed" into
        "nothing is ignored", and the consequence of the latter is to refuse
        every declared file with a sentence the code never verified — "the
        worktree's branch does not gitignore it".

        The reviewer could not reach the fatal from real `ls-files` output and
        labelled it latent. It is closed by distinguishing the exit codes rather
        than by arguing about reachability: `check-ignore` exits 1 when nothing
        matched, which is not an error, and >=2 on a fatal, which is. The branch
        is driven through a `git` shim on PATH — the one way to produce a fatal
        without depending on an input nobody could construct.

        Parametrised over WHICH of the two oracles fails, because the first
        version of this test failed both: the root guard then returns before the
        destination guard is reached, so deleting the destination guard
        SURVIVED. The shim keys on its own working directory so each call site
        can be failed alone.
        """
        repo = self._repo(
            git_repo,
            gitignore=".env.local\n.worktrees/\n",
            include=".env.local\n",
            files={".env.local": "SECRET=1\n"},
        )
        real_git = shutil.which("git")
        assert real_git, "git must be on PATH for this probe"
        # The root oracle runs in the repo; the destination oracle runs inside
        # `.worktrees/`. Nothing else in `worktree.sh` calls `check-ignore`.
        test = ('case "$PWD" in *"/.worktrees/"*) :;; *) exec REAL "$@";; esac'
                if where == "worktree" else
                'case "$PWD" in *"/.worktrees/"*) exec REAL "$@";; esac')
        shim_dir = tmp_path / f"shim_{where}"
        shim_dir.mkdir()
        shim = shim_dir / "git"
        shim.write_text(
            "#!/usr/bin/env bash\n"
            'for a in "$@"; do\n'
            '  if [ "$a" = "check-ignore" ]; then\n'
            f"    {test.replace('REAL', real_git)}\n"
            "    echo 'fatal: simulated check-ignore failure' >&2\n"
            "    exit 128\n"
            "  fi\n"
            "done\n"
            f'exec {real_git} "$@"\n',
            encoding="utf-8",
        )
        shim.chmod(0o755)
        result = _run(["create", "issue/X"], repo,
                      PATH=f"{shim_dir}:{os.environ.get('PATH', '')}")
        assert result.returncode == 0, "creation must still succeed"
        assert marker in result.stderr, (
            f"the {where} oracle refused, and the refusal must name the PATH. "
            "The whole-set abort this used to produce is gone: a batch failure "
            "now falls back to asking about each path individually, so one "
            "awkward path can no longer cost the entire set — which is the "
            f"defect four separate reviews reported:\n{result.stderr}"
        )
        assert ".env.local" in result.stderr, (
            f"and it must name the file, not just the condition:\n"
            f"{result.stderr}"
        )
        assert "does not gitignore it" not in result.stderr, (
            "this sentence is a claim about the branch's `.gitignore`, and the "
            f"code never got an answer to make it:\n{result.stderr}"
        )
        assert "no declared file was copied" not in result.stderr, (
            "a per-path refusal must not be reported as a whole-set failure — "
            f"that message blames the tree for one path:\n{result.stderr}"
        )
        wt = result.stdout.strip()
        assert not os.path.exists(os.path.join(wt, ".env.local")), (
            "and it must still fail closed — an unknown ignore status is not a "
            "licence to deposit a secret"
        )

    # ── the re-review's findings ───────────────────────────────────

    @pytest.mark.parametrize("label,breakage", [
        ("TMPDIR does not exist", "tmpdir-missing"),
        ("TMPDIR is read-only", "tmpdir-readonly"),
        ("the include file is unreadable", "include-unreadable"),
    ])
    def test_the_FIRST_oracle_failing_is_not_read_as_an_empty_set(
        self, git_repo, tmp_path, label, breakage
    ):
        """Finding 2: the guard was on the second and third oracles, never the
        first.

        `git ls-files --exclude-from` was captured with `|| rc=$?` and the
        handler then returned on `rc -ne 0` **silently**, identically to "the
        project declares nothing". The re-review reached it three ways, all
        producing `rc=0` with `.env.local` absent and the only stderr line being
        the ordinary branch banner. That falsifies this function's own stated
        property — "if `.worktreeinclude` names it and it does not arrive, a
        line says which file and why" — and the README's "**Every** non-arrival
        prints a WARNING".

        `mktemp` failing is the same class and is covered by the same
        parametrisation: it is a non-arrival of everything.
        """
        if os.geteuid() == 0 and breakage == "tmpdir-readonly":
            pytest.skip("a read-only directory does not restrict root")
        repo = self._repo(
            git_repo,
            gitignore=".env.local\n.worktrees/\n",
            include=".env.local\n",
            files={".env.local": "SECRET=1\n"},
        )
        envvars = {}
        if breakage == "tmpdir-missing":
            envvars["TMPDIR"] = str(tmp_path / "no-such-dir")
        elif breakage == "tmpdir-readonly":
            ro = tmp_path / "ro"
            ro.mkdir()
            ro.chmod(0o500)
            envvars["TMPDIR"] = str(ro)
        else:
            os.chmod(os.path.join(repo, ".worktreeinclude"), 0o000)
            if os.geteuid() == 0:
                pytest.skip("chmod 000 does not restrict root")
        try:
            result = _run(["create", "issue/X"], repo, **envvars)
        finally:
            if breakage == "include-unreadable":
                os.chmod(os.path.join(repo, ".worktreeinclude"), 0o644)
            elif breakage == "tmpdir-readonly":
                (tmp_path / "ro").chmod(0o700)

        assert result.returncode == 0, "creation must still succeed"
        wt = result.stdout.strip()
        assert not os.path.exists(os.path.join(wt, ".env.local")), (
            "and it must fail closed"
        )
        assert "WARNING no declared file was copied" in result.stderr, (
            f"{label}: a non-arrival of EVERYTHING must say so — this is the "
            f"silence the whole rework exists to remove:\n{result.stderr}"
        )

    @pytest.mark.parametrize("rel,expected", [
        # above the file
        ("link/x.env", "above"),
        # A glob character in a COMPONENT. Without `set -f` the `set -- $rel`
        # split also globs, and the expansion happens against the cwd — which
        # for the real function is the repo root, where repo-relative paths
        # resolve. The bracket form is deliberate: `glob*` and `a?` both MATCH
        # THEMSELVES and sort first, so globbing still finds the symlink and the
        # mutant survives. `[a]z` matches only `az`, so with the guard removed
        # the symlink named `[a]z` is replaced by the plain directory `az` and
        # the verdict flips to "no symlink". Two earlier attempts at this row
        # were satisfied either way.
        ("[a]z/x.env", "above"),
        ("link//x.env", "above"),
        ("./link/x.env", "above"),
        ("plain/../link/x.env", "above"),
        ("deep/link/x.env", "above"),
        # AT the file — the fourth review's Critical lives in these three rows.
        # `link/` was the blind spot: `[ -L "$wt/link/" ]` is false because the
        # trailing slash dereferences, and splitting `link/` on `/` yields ONE
        # component, so a walk that stops one short never ran. git emits
        # exactly that form for a nested repository, and `check-ignore` still
        # fatals on it.
        ("link", "at"),
        ("link/", "at"),
        ("deep/link/", "at"),
        # `${2%/}` stripped exactly ONE slash, so these reported "no symlink"
        # for a path that has one. Found by re-running the mutant the previous
        # round had excused as EQUIVALENT — it was not: widening the walk
        # changed the verdict on exactly these inputs.
        ("link//", "at"),
        ("deep/link//", "at"),
        ("link///", "at"),
        # clean
        ("plain/sub/x.env", ""),
        ("plain/sub/", ""),
        ("x.env", ""),
        ("", ""),
    ])
    def test_the_destination_symlink_probe_reports_WHICH_case(
        self, tmp_path, rel, expected
    ):
        """Every symlink the destination has on the path, at the file or above
        it, reported as which — because the two have different messages and both
        have to be caught BEFORE the batched `check-ignore` call, which fatals
        on a path beyond a symlink and loses the whole stream.

        Driven against the helper directly, because the end-to-end test next
        door can only build one shape per run and the interesting inputs are the
        malformed ones: a trailing slash, a doubled slash, a leading `./`, a
        `..` that traverses back through the link, and a single-component path.
        """
        (tmp_path / "real").mkdir()
        (tmp_path / "plain" / "sub").mkdir(parents=True)
        (tmp_path / "deep").mkdir()
        (tmp_path / "az").mkdir()
        os.symlink(tmp_path / "real", tmp_path / "link")
        os.symlink(tmp_path / "real", tmp_path / "deep" / "link")
        os.symlink(tmp_path / "real", tmp_path / "[a]z")
        # `cwd=tmp_path` is load-bearing, not tidiness. Pathname expansion in
        # `set -- $rel` happens against the CURRENT directory, and the real
        # function runs with the repo root as cwd while `$rel` is a
        # repo-relative path — so a glob component expands against exactly the
        # names that are there. A probe run from somewhere else cannot see it,
        # which is why the `set -f` guard survived mutation on the first try.
        probe = subprocess.run(
            ["bash", "-c",
             f'{_wti_helper()}\n_wti_dest_symlink "$1" "$2" || true',
             "_", str(tmp_path), rel],
            capture_output=True, text=True, env=_env(), cwd=str(tmp_path),
        )
        assert probe.returncode == 0, probe.stderr
        assert probe.stdout.strip() == expected, (
            f"{rel!r}: expected {expected or 'no symlink'!r}, got "
            f"{probe.stdout.strip()!r}\n{probe.stderr}"
        )

    def test_the_destination_symlink_probe_restores_the_callers_shell_state(
        self, tmp_path
    ):
        """`IFS` is function-local via `local`, but `set -f` is GLOBAL, so
        switching it off unconditionally would clobber a caller that wanted it.

        Nothing in this kit enables `noglob` today — measured — which is exactly
        why an unconditional `set +f` would sit here unnoticed until something
        did. The positional parameters are also checked: the helper uses
        `set --` to split the path, and that must not reach the caller.
        """
        (tmp_path / "plain" / "sub").mkdir(parents=True)
        script = (
            f"{_wti_helper()}\n"
            'set -f\n'
            'set -- alpha beta gamma\n'
            '_wti_dest_symlink "$1" plain/sub/x.env || true\n'
            'case "$-" in *f*) echo "noglob=on" ;; *) echo "noglob=OFF" ;; esac\n'
            'echo "argv=$*"\n'
        )
        probe = subprocess.run(
            ["bash", "-c", script, "_", str(tmp_path)],
            capture_output=True, text=True, env=_env(),
        )
        assert probe.returncode == 0, probe.stderr
        assert "noglob=on" in probe.stdout, (
            "the caller had `set -f` and the helper turned it off:\n"
            f"{probe.stdout}"
        )
        assert "argv=alpha beta gamma" in probe.stdout, (
            f"the caller's positional parameters were mangled:\n{probe.stdout}"
        )

    def test_a_symlink_ABOVE_the_path_refuses_only_THAT_path(
        self, git_repo, tmp_path
    ):
        """Finding 3: one monorepo-shaped path was refusing the entire set and
        naming no file.

        `git check-ignore` applies `PATHSPEC_SYMLINK_LEADING_PATH` and dies with
        `fatal: pathspec '…' is beyond a symbolic link`. With the candidates
        batched over `--stdin`, that fatal aborts the WHOLE stream, so the
        handler's whole-set failure branch fired: `.env.local` — the feature's
        own headline case — did not arrive, no file was named, and the message
        blamed the worktree's ability to answer rather than the one path.

        The shape is ordinary: a branch that tracks `config` as a symlink into a
        shared directory. The leading components are now checked per path, so
        the offending one is refused BY NAME and its neighbours still arrive.
        """
        outside = tmp_path / "shared"
        outside.mkdir()
        (outside / "secrets.json").write_text("SHARED\n", encoding="utf-8")
        repo = self._repo(
            git_repo,
            gitignore=".env.local\nconfig/\n.worktrees/\n",
            include=".env.local\nconfig/secrets.json\n",
            files={"seed.txt": "seed\n"},
        )
        self._commit_tracked(repo, ["seed.txt"])
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "feat"],
                       check=True, capture_output=True)
        os.symlink(str(outside), os.path.join(repo, "config"))
        subprocess.run(["git", "-C", repo, "add", "-f", "config"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "commit", "-m", "symlinked config"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-"],
                       check=True, capture_output=True)
        # `config` is tracked only on `feat`, so checking out `-` removes it
        # here; the local (gitignored) directory is what root carries.
        if os.path.lexists(os.path.join(repo, "config")):
            os.remove(os.path.join(repo, "config"))
        os.makedirs(os.path.join(repo, "config"), exist_ok=True)
        with open(os.path.join(repo, "config", "secrets.json"), "w",
                  encoding="utf-8") as h:
            h.write("LOCAL\n")
        with open(os.path.join(repo, ".env.local"), "w", encoding="utf-8") as h:
            h.write("SECRET=1\n")

        result = _run(["create", "feat"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        assert os.path.isfile(os.path.join(wt, ".env.local")), (
            "the ordinary declared file must still arrive — one path git will "
            f"not answer about must not refuse the whole set:\n{result.stderr}"
        )
        assert "symlink in the path above it" in result.stderr, (
            f"the offending path must be refused BY NAME:\n{result.stderr}"
        )
        assert "config/secrets.json" in result.stderr
        assert "could not be asked" not in result.stderr, (
            "a per-path refusal must not be reported as a whole-set oracle "
            f"failure:\n{result.stderr}"
        )
        assert outside.joinpath("secrets.json").read_text(
            encoding="utf-8") == "SHARED\n", (
            "and nothing may be written through the leading symlink"
        )

    def test_the_destination_answering_only_SOME_paths_is_handled(
        self, git_repo
    ):
        """Finding 4: every fixture in this class had the destination ignoring
        either ALL of the admitted set or NONE of it, so the lockstep comparison
        that the whole rework rests on was untested — deleting it entirely left
        all tests green.

        The ordinary shape: the branch forked before one of the two declared
        files was added to `.gitignore`, so root admits both and the branch
        ignores only one. Each must get its own answer, and the wrong pairing
        both deposits a committable file and refuses the legitimate one.
        """
        repo = self._repo(
            git_repo,
            gitignore=".worktrees/\nz.env\n",
            include="*.env\n",
            files={"seed.txt": "seed\n"},
        )
        self._commit_tracked(repo, ["seed.txt"])
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "feat"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-"],
                       check=True, capture_output=True)
        with open(os.path.join(repo, ".gitignore"), "w", encoding="utf-8") as h:
            h.write(".worktrees/\nz.env\na.env\n")
        subprocess.run(["git", "-C", repo, "add", ".gitignore"], check=True,
                       capture_output=True)
        subprocess.run(["git", "-C", repo, "commit", "-m", "ignore a.env too"],
                       check=True, capture_output=True)
        for name in ("a.env", "z.env"):
            with open(os.path.join(repo, name), "w", encoding="utf-8") as h:
                h.write(f"K={name}\n")

        result = _run(["create", "feat"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        # `a.env` is ignored HERE but not on the branch -> refused.
        assert not os.path.exists(os.path.join(wt, "a.env")), (
            "a.env is not gitignored on the branch, so copying it would leave a "
            f"committable file:\n{result.stderr}"
        )
        # `z.env` is ignored on both -> copied.
        assert os.path.isfile(os.path.join(wt, "z.env")), (
            f"z.env is gitignored on the branch and must arrive:\n{result.stderr}"
        )
        assert "not copying a.env" in result.stderr, result.stderr
        assert "copied z.env" in result.stderr, result.stderr
        # The real sentence, verified against the script rather than invented:
        # `"did not line up"` appears nowhere in `scripts/`, so the earlier
        # spelling asserted nothing and a desync warning on every run left this
        # test passing.
        assert "never reached in that order" not in result.stderr, result.stderr

    @pytest.mark.parametrize("mode", ["reorder", "extraneous", "dropped"])
    def test_a_DESYNC_between_the_two_streams_is_reported(
        self, git_repo, tmp_path, mode
    ):
        """Finding 5: the desync reporter was itself untested, and it only
        caught HALF the problem.

        The comment promised that a desync "is reported rather than left
        silent", and nothing exercised it.

        Measuring what the check can actually see also corrected the claim. A
        leftover answer catches an answer that arrives out of order or names a
        path the loop never asked about. It CANNOT catch an answer that never
        arrived — because `pending` empty already implies every answer was
        matched in order, and because a missing answer is indistinguishable from
        "the branch does not ignore this path", which is the correct reading of
        silence from `check-ignore`. The third case below pins that bound and
        its direction instead of claiming coverage.

        Driven through a `git` shim that corrupts `check-ignore`'s output in the
        worktree only — the one way to produce a desync without a real bug.
        """
        repo = self._repo(
            git_repo,
            gitignore="*.env\n.worktrees/\n",
            include="*.env\n",
            files={"a.env": "A=1\n", "b.env": "B=2\n", "c.env": "C=3\n"},
        )
        real_git = shutil.which("git")
        assert real_git, "git must be on PATH for this probe"
        shim_dir = tmp_path / f"shim_{mode}"
        shim_dir.mkdir()
        # The corruption is a python helper, not a shell pipeline. The first
        # version reversed the records with `tail -r`, which is BSD-only: on the
        # Linux CI runners the pipeline produced nothing, every path was refused
        # as "the branch does not gitignore it", and the test failed claiming
        # the desync went unreported. The fixture was broken, not the code — so
        # the record-level surgery happens where NUL records are a first-class
        # thing instead of a `tr` round trip.
        corrupt = shim_dir / "corrupt.py"
        corrupt.write_text(
            "import sys\n"
            "data = sys.stdin.buffer.read()\n"
            "recs = [r for r in data.split(b'\\0') if r]\n"
            "mode = sys.argv[1]\n"
            "if mode == 'reorder':\n"
            "    recs.reverse()\n"
            "elif mode == 'extraneous':\n"
            "    recs.append(b'zzz.env')\n"
            "elif mode == 'dropped':\n"
            "    recs = recs[1:]\n"
            "else:\n"
            "    raise SystemExit(f'unknown mode {mode!r}')\n"
            "out = sys.stdout.buffer\n"
            "for r in recs:\n"
            "    out.write(r + b'\\0')\n"
            "out.flush()\n",
            encoding="utf-8",
        )
        shim = shim_dir / "git"
        shim.write_text(
            "#!/usr/bin/env bash\n"
            'for a in "$@"; do\n'
            '  if [ "$a" = "check-ignore" ]; then\n'
            '    case "$PWD" in\n'
            f'      *"/.worktrees/"*)\n'
            f'        exec {real_git} "$@" | '
            f'{sys.executable} {corrupt} {mode} ;;\n'
            f'      *) exec {real_git} "$@" ;;\n'
            "    esac\n"
            "  fi\n"
            "done\n"
            f'exec {real_git} "$@"\n',
            encoding="utf-8",
        )
        shim.chmod(0o755)
        result = _run(["create", "issue/X"], repo,
                      PATH=f"{shim_dir}:{os.environ.get('PATH', '')}")
        assert result.returncode == 0, "creation must still succeed"
        wt = result.stdout.strip()
        if mode == "dropped":
            # The bound, pinned rather than argued. An answer the oracle never
            # gave is INDISTINGUISHABLE from "the branch does not ignore this
            # path", which is the correct reading of silence from
            # `check-ignore`. So no desync is claimed — and the direction is
            # closed: the path whose answer vanished is refused, with a sentence
            # that states exactly what the oracle reported, and its neighbours
            # are unaffected.
            assert "never reached in that order" not in result.stderr, (
                "a dropped answer must not be reported as a desync, because it "
                f"cannot be told apart from a legitimate one:\n{result.stderr}"
            )
            assert not os.path.exists(os.path.join(wt, "a.env")), (
                f"and it must fail closed:\n{result.stderr}"
            )
            assert "not copying a.env" in result.stderr
            for name in ("b.env", "c.env"):
                assert os.path.isfile(os.path.join(wt, name)), (
                    f"{name} must be unaffected:\n{result.stderr}"
                )
            return
        assert "never reached in that order" in result.stderr, (
            f"a {mode} desync must be REPORTED, not inferred away:\n"
            f"{result.stderr}"
        )

    def test_a_declared_DIRECTORY_is_skipped_not_copied(self, git_repo):
        """Finding 7's other half: the `[ -f ]` test was pinned only by a
        dangling symlink, so widening it to `[ -e ]` — which accepts a directory
        — survived mutation.

        `ls-files` emits a bare directory entry at a nested-repository boundary,
        and `cp` without `-r` would fail on it with a raw error rather than a
        named skip.
        """
        repo = self._repo(
            git_repo,
            gitignore="vendor/\n.worktrees/\n",
            include="vendor/\n",
            files={"vendor/top.env": "T=1\n"},
        )
        nested = os.path.join(repo, "vendor", "sub")
        os.makedirs(nested, exist_ok=True)
        subprocess.run(["git", "init", "-q", nested], check=True,
                       capture_output=True)
        with open(os.path.join(nested, "inner.env"), "w", encoding="utf-8") as h:
            h.write("I=1\n")
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        assert os.path.isfile(os.path.join(wt, "vendor", "top.env")), (
            f"the ordinary file beside it must still arrive:\n{result.stderr}"
        )
        assert "vendor/sub" in result.stderr, (
            "the directory entry `ls-files` emits whole must name itself rather "
            f"than being dropped or passed to `cp`:\n{result.stderr}"
        )
        # Refused in the PRE-PASS now, by the directory-entry rule, because the
        # trailing-slash form is also what defeated both symlink tests — see
        # `test_a_DIRECTORY_entry_beyond_a_symlink_refuses_only_ITSELF`. It
        # reached `[ -f ]` before, which was a correct refusal arriving too late
        # to stop `check-ignore` fatalling on the same path. The `[ -f ]` guard
        # therefore no longer sees a directory at all, and its own boundary is
        # pinned by the FIFO test instead.
        assert "it is a directory entry" in result.stderr, result.stderr
        # The pre-pass keeps its own `skipped` counter, and dropping the
        # increment survived mutation — the summary is the only place it shows.
        assert "1 declared file(s) not copied" in result.stderr, (
            f"the refusal must be counted in the summary:\n{result.stderr}"
        )

    def test_a_declared_SYMLINK_arrives_as_a_content_snapshot(self, git_repo,
                                                              tmp_path):
        """Finding 8, pinned as a stated property rather than changed.

        `.env -> ~/shared/.env` is an ordinary shape, and `cp` (not `cp -P`)
        gives the worktree a COPY of the target's bytes rather than the link.
        That is deliberate: preserving the link would make an edit inside the
        worktree write through to the shared file, which is the hazard the
        destination-symlink refusal exists to prevent, pointed the other way.

        Untested until now, so `cp` -> `cp -P` survived mutation. Documented in
        the README as a bound.
        """
        shared = tmp_path / "shared.env"
        shared.write_text("SHARED=1\n", encoding="utf-8")
        repo = self._repo(
            git_repo,
            gitignore="*.env\n.worktrees/\n",
            include="*.env\n",
            files={},
        )
        os.symlink(str(shared), os.path.join(repo, "link.env"))
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        landed = os.path.join(wt, "link.env")
        assert os.path.isfile(landed), result.stderr
        assert not os.path.islink(landed), (
            "the worktree must hold a snapshot, not a link that an edit would "
            "write through to the shared file"
        )
        with open(landed, encoding="utf-8") as handle:
            assert handle.read() == "SHARED=1\n"
        with open(landed, "a", encoding="utf-8") as handle:
            handle.write("LOCAL=2\n")
        assert shared.read_text(encoding="utf-8") == "SHARED=1\n", (
            "and an edit in the worktree must not reach the shared file"
        )

    # ── the fourth review ──────────────────────────────────────────

    def test_a_DIRECTORY_entry_beyond_a_symlink_refuses_only_ITSELF(
        self, git_repo, tmp_path
    ):
        """The fourth review's Critical, end to end.

        `git ls-files -o -i` emits a bare directory entry WITH a trailing slash
        at a nested-repository boundary. Under that form both symlink controls
        were blind — `[ -L "$wt/vendor/" ]` is false because the slash
        dereferences, and splitting `vendor/` on `/` yields one component so a
        walk that stops one short never ran — while `git check-ignore` still
        fatals on it. Batched over `--stdin`, that fatal aborted the whole
        stream, so the round-3 Critical was live again: `.env.local` did not
        arrive, NO file was named, and the message blamed the worktree's ability
        to answer.

        Measured before the fix, this exact fixture:

            WARNING no declared file was copied — the new worktree could not be
            asked which paths its branch gitignores (git check-ignore exited 128)
            rc=0, .env.local absent
        """
        shared = tmp_path / "shared"
        shared.mkdir()
        (shared / "f.txt").write_text("S=1\n", encoding="utf-8")
        repo = self._repo(
            git_repo,
            gitignore="vendor/\n.env.local\n.worktrees/\n",
            include=".env.local\nvendor/\n",
            files={"seed.txt": "seed\n"},
        )
        self._commit_tracked(repo, ["seed.txt"])
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "feat"],
                       check=True, capture_output=True)
        os.symlink(str(shared), os.path.join(repo, "vendor"))
        subprocess.run(["git", "-C", repo, "add", "-f", "vendor"], check=True,
                       capture_output=True)
        subprocess.run(["git", "-C", repo, "commit", "-m", "symlink vendor"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-"], check=True,
                       capture_output=True)
        if os.path.lexists(os.path.join(repo, "vendor")):
            os.remove(os.path.join(repo, "vendor"))
        nested = os.path.join(repo, "vendor")
        os.makedirs(nested, exist_ok=True)
        subprocess.run(["git", "init", "-q", nested], check=True,
                       capture_output=True)
        with open(os.path.join(nested, "inner.txt"), "w", encoding="utf-8") as h:
            h.write("x\n")
        with open(os.path.join(repo, ".env.local"), "w", encoding="utf-8") as h:
            h.write("SECRET=1\n")

        # Fixture pin: git really does emit the trailing-slash form here.
        listed = subprocess.run(
            ["git", "-C", repo, "ls-files", "-z", "-o", "-i",
             "--exclude-from=.worktreeinclude"],
            capture_output=True, text=True, check=True).stdout
        assert "vendor/\x00" in listed, (
            f"the fixture must produce a bare directory entry, got {listed!r}"
        )

        result = _run(["create", "feat"], repo)
        assert result.returncode == 0
        wt = result.stdout.strip()
        assert os.path.isfile(os.path.join(wt, ".env.local")), (
            "the headline case must arrive — one path git will not answer about "
            f"must not refuse the whole set:\n{result.stderr}"
        )
        assert "not copying vendor/" in result.stderr, (
            f"the directory entry must name itself:\n{result.stderr}"
        )
        assert "could not be asked" not in result.stderr, (
            "a per-path refusal must not be reported as a whole-set oracle "
            f"failure:\n{result.stderr}"
        )
        assert shared.joinpath("f.txt").read_text(encoding="utf-8") == "S=1\n"

    def test_a_signal_mid_copy_is_HONOURED_not_swallowed(
        self, git_repo, tmp_path
    ):
        """The fourth review's second High, and the more dangerous of the two.

        A trap handler without an `exit` RESUMES the interrupted command, so
        `trap 'rm -rf "$tmp"' EXIT HUP INT TERM` swallowed the signal: bash ran
        the cleanup and then carried on through a function whose working files
        had just been deleted underneath it, where every emptiness guard reads
        the deletion as "the project declares nothing". Measured on this exact
        shape — SIGTERM mid-run gave rc 0, the worktree path on stdout, and NOT
        ONE declared file copied, silently.

        The previous version of this test asserted only that no temp directory
        was left behind, which was true in that state too, so it passed WHILE
        the defect was happening in the same run. Replacing the trap body with
        `:` also passed. What has to hold is that the signal is honoured at all.
        """
        private = tmp_path / "tmp"
        private.mkdir()
        repo = self._repo(
            git_repo,
            gitignore="envs/\n.worktrees/\n",
            include="envs/\n",
            files={"envs/e0001.env": "K=1\n"},
        )
        real_git = shutil.which("git")
        assert real_git, "git must be on PATH for this probe"
        shim_dir = tmp_path / "shim_signal"
        shim_dir.mkdir()
        shim = shim_dir / "git"
        # The shim says when it is paused, and the signal is sent only then
        # (ISSUE-139). The temp directory appearing is NOT that moment: it
        # exists from `mktemp -d` onwards, and the `trap … EXIT` that removes
        # it is the statement AFTER. A SIGTERM landing between the two kills
        # bash with no trap installed, the directory stays, and the last
        # assertion below failed — under full-suite load only, because the
        # window is that narrow. Measured: a `sleep 1` between the two
        # statements made the old test fail every time with the same `wti.*`
        # left over. The pause is in the copy, well after the trap.
        reached = tmp_path / "shim_reached"
        shim.write_text(
            "#!/usr/bin/env bash\n"
            'for a in "$@"; do\n'
            '  if [ "$a" = "check-ignore" ]; then\n'
            '    case "$PWD" in\n'
            f'      *"/.worktrees/"*) : > {shlex.quote(str(reached))}; sleep 10 ;;\n'
            "    esac\n"
            "  fi\n"
            "done\n"
            f'exec {real_git} "$@"\n',
            encoding="utf-8",
        )
        shim.chmod(0o755)

        env = _env()
        env["TMPDIR"] = str(private)
        env["PATH"] = f"{shim_dir}:{os.environ.get('PATH', '')}"
        proc = subprocess.Popen(
            ["bash", SCRIPT, "create", "issue/X"],
            cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=env,
        )
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if reached.exists() or proc.poll() is not None:
                    break
                time.sleep(0.02)
            observed = [q for q in os.listdir(private) if q.startswith("wti.")]
            assert reached.exists() and observed, (
                "the copy never reached its pause with a temp directory in "
                "place, so this run cannot say anything about the signal "
                f"(paused: {reached.exists()}, temp directories: {observed})"
            )
            proc.terminate()
            out, _err = proc.communicate(timeout=60)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=30)

        # DIED FROM the signal, not merely "exited non-zero". Python reports a
        # process killed by a signal as a NEGATIVE returncode, and that is the
        # only deterministic discriminator here: when the trap swallows SIGTERM
        # the function resumes with its temp directory deleted underneath it, and
        # what happens next depends on WHERE the signal landed — `set -e` may
        # abort on the next missing file (non-zero), or the run may complete
        # (zero). Measured: with the swallowing trap applied, `returncode != 0`
        # passed in isolation and failed inside the class, i.e. it was a racy
        # pin on a real defect. "Killed by SIGTERM" is true in exactly one of
        # the two states regardless of timing.
        assert proc.returncode == -signal.SIGTERM, (
            f"SIGTERM was not honoured (returncode {proc.returncode}): a trap "
            "handler without an `exit` RESUMES the interrupted command, so the "
            "function carried on with its working files deleted underneath it "
            "instead of dying"
        )
        assert out.strip() == "", (
            "a swallowed signal can also leave a worktree path on stdout, which "
            f"every caller doing `WT=$(...)` accepts as a completed setup: {out!r}"
        )
        remaining = [q for q in os.listdir(private) if q.startswith("wti.")]
        assert remaining == [], (
            f"the temp directory was left behind: {remaining} (observed "
            f"mid-run as {observed})"
        )

    def test_a_SUCCESSFUL_create_leaves_no_temp_directory(self, git_repo,
                                                          tmp_path):
        """Finding 6: deleting the ordinary `rm -rf "$tmp"` at the end of the
        function survived mutation — every successful create leaked a directory
        and nothing noticed. The signal test next door cannot see it, because
        its run never reaches that line.
        """
        private = tmp_path / "tmp"
        private.mkdir()
        repo = self._repo(
            git_repo,
            gitignore="*.env\n.worktrees/\n",
            include="*.env\n",
            files={"a.env": "A=1\n"},
        )
        result = _run(["create", "issue/X"], repo, TMPDIR=str(private))
        assert result.returncode == 0, result.stderr
        assert os.path.isfile(os.path.join(result.stdout.strip(), "a.env"))
        leaked = [q for q in os.listdir(private) if q.startswith("wti.")]
        assert leaked == [], f"a successful create leaked {leaked}"

    @pytest.mark.parametrize("code,expect_warning", [
        (1, False),
        # Exit 2 is the boundary itself, and no shim ever produced it — so
        # `-ge 2` could have been `-ge 3` with nothing noticing. Real git only
        # uses 0/1/128 today, which is why this is a boundary pin rather than a
        # reachable defect, but the guard is written as `>= 2` and that is the
        # number it has to hold at.
        (2, True),
        (128, True),
    ])
    def test_the_oracles_distinguish_NO_MATCH_from_a_failure(
        self, git_repo, tmp_path, code, expect_warning
    ):
        """Finding 6: the `>= 2` boundary was never exercised at 1.

        `check-ignore` exits 1 when nothing matched, which is NOT an error — on
        this path it means the destination ignores none of the candidates, and
        every one is correctly refused as committable. Exit 128 is a real
        failure and must be reported instead. The previous shims only ever
        exited 128, so `-ge 2` could have been `-ne 0` with no test noticing,
        and `-ne 0` turns a legitimate "nothing matched" into "the worktree
        could not be asked".
        """
        repo = self._repo(
            git_repo,
            gitignore=".env.local\n.worktrees/\n",
            include=".env.local\n",
            files={".env.local": "SECRET=1\n"},
        )
        real_git = shutil.which("git")
        assert real_git, "git must be on PATH for this probe"
        shim_dir = tmp_path / f"shim_{code}"
        shim_dir.mkdir()
        shim = shim_dir / "git"
        shim.write_text(
            "#!/usr/bin/env bash\n"
            'for a in "$@"; do\n'
            '  if [ "$a" = "check-ignore" ]; then\n'
            '    case "$PWD" in\n'
            f'      *"/.worktrees/"*) exit {code} ;;\n'
            "    esac\n"
            "  fi\n"
            "done\n"
            f'exec {real_git} "$@"\n',
            encoding="utf-8",
        )
        shim.chmod(0o755)
        result = _run(["create", "issue/X"], repo,
                      PATH=f"{shim_dir}:{os.environ.get('PATH', '')}")
        assert result.returncode == 0, "creation must still succeed"
        wt = result.stdout.strip()
        assert not os.path.exists(os.path.join(wt, ".env.local")), (
            f"both directions must fail closed:\n{result.stderr}"
        )
        if expect_warning:
            assert "refuses to say" in result.stderr, (
                f"exit {code} is a real failure, and the path it happened on "
                f"must be named rather than the whole set abandoned:\n"
                f"{result.stderr}"
            )
            assert ".env.local" in result.stderr, result.stderr
        else:
            assert "could not be asked" not in result.stderr, (
                "exit 1 means NOTHING MATCHED, which is not a failure — "
                "reporting it as one tells the operator their worktree is "
                f"broken when it is fine:\n{result.stderr}"
            )
            assert "does not gitignore it" in result.stderr, (
                "it must be reported as what it is: the branch ignores none of "
                f"the declared paths:\n{result.stderr}"
            )

    def test_the_number_of_git_SUBPROCESSES_does_not_grow_with_the_input(
        self, git_repo, tmp_path
    ):
        """Finding 4: the structural source-text pin was the only defence left
        after the timing test was withdrawn, and it is evadable — a helper
        defined above the slice, two spaces in `git  check-ignore`, the command
        held in a variable, all slip past a regex over the text.

        So the bound is measured at RUNTIME instead: a `git` shim on PATH logs
        every invocation, and the count must not change when the declared set
        grows by 40x. That is immune to spelling, and it is the property the
        complexity claim actually rests on.

        It does NOT catch a quadratic rescan written in pure shell with no `git`
        at all — stated rather than implied, because the timing test that would
        have caught that was withdrawn for failing correct code under load.
        """
        real_git = shutil.which("git")
        assert real_git, "git must be on PATH for this probe"
        shim_dir = tmp_path / "shim_count"
        shim_dir.mkdir()
        log = tmp_path / "git-calls.log"
        shim = shim_dir / "git"
        shim.write_text(
            "#!/usr/bin/env bash\n"
            f'printf "%s\\n" "$1" >> {log}\n'
            f'exec {real_git} "$@"\n',
            encoding="utf-8",
        )
        shim.chmod(0o755)

        def count(name, n):
            log.write_text("", encoding="utf-8")
            repo = self._repo(
                git_repo if n == 10 else str(tmp_path / name),
                gitignore="envs/\n.worktrees/\n",
                include="envs/\n",
                files={f"envs/e{i:04d}.env": f"K={i}\n" for i in range(n)},
            )
            result = _run(["create", "issue/X"], repo,
                          PATH=f"{shim_dir}:{os.environ.get('PATH', '')}")
            assert result.returncode == 0, result.stderr
            calls = [ln for ln in log.read_text(encoding="utf-8").split("\n")
                     if ln.strip()]
            return collections.Counter(calls)

        os.makedirs(tmp_path / "big", exist_ok=True)
        subprocess.run(["git", "init", str(tmp_path / "big")], check=True,
                       capture_output=True)
        for key, value in (("user.email", "t@t.com"), ("user.name", "T")):
            subprocess.run(["git", "-C", str(tmp_path / "big"), "config", key,
                            value], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(tmp_path / "big"), "commit",
                        "--allow-empty", "-m", "init"], check=True,
                       capture_output=True)

        small = count("small", 10)
        large = count("big", 400)
        assert small == large, (
            "the number of git subprocesses changed when the declared set grew "
            f"40x, so the cost is not constant in it:\n  10 files: {dict(small)}"
            f"\n 400 files: {dict(large)}"
        )
        assert small["check-ignore"] == 2, (
            f"expected exactly two batched check-ignore calls, got {dict(small)}"
        )

    def test_create_from_a_SUBDIRECTORY_still_copies(self, git_repo):
        """The premise the whole fatal-path analysis rests on, pinned.

        Three of the forms that make `git check-ignore` fatal are `..`,
        `../x` and an absolute path, and none is screened by the pre-pass. They
        are unreachable only because `ls-files` reports paths relative to the
        repo ROOT and the copier always runs it there (`$root` is
        `git rev-parse --show-toplevel`). Measured: the same `ls-files` run from
        a subdirectory emits `deep/a.env` — a path that resolves to nothing from
        the root — so if `$root` ever became the caller's cwd, every declared
        path under a subdirectory would silently miss and anything above it
        could fatal.

        Running from a subdirectory is also the ordinary case: nobody `cd`s to
        the repo root before invoking a kit skill.
        """
        repo = self._repo(
            git_repo,
            gitignore="*.env\n.worktrees/\n",
            include="*.env\n",
            files={"top.env": "T=1\n", "sub/deep/nested.env": "N=1\n"},
        )
        subdir = os.path.join(repo, "sub", "deep")
        result = _run(["create", "issue/X"], subdir)
        assert result.returncode == 0, result.stderr
        wt = result.stdout.strip()
        assert os.path.isabs(wt), f"stdout must stay an absolute path: {wt!r}"
        for rel in ("top.env", os.path.join("sub", "deep", "nested.env")):
            assert os.path.isfile(os.path.join(wt, rel)), (
                f"{rel} was not copied when create ran from a subdirectory — "
                f"the listing is no longer root-relative:\n{result.stderr}"
            )
        assert "could not be asked" not in result.stderr, result.stderr

    # ── the fifth review ───────────────────────────────────────────

    @pytest.mark.parametrize("label,ignore,declare,name,should_arrive", [
        # `:(glob)x` is pathspec magic `check-ignore` does not support, so it
        # exits 128 — and batched over `--stdin` that aborted the WHOLE stream,
        # which is the whole-set abort of the two previous rounds through a
        # hazard neither symlink control covers.
        ("magic that fatals", "*.keep", "*.keep", ":(glob)x.keep", True),
        ("negation magic", "*.keep", "*.keep", ":!x.keep", True),
        ("caret magic", "*.keep", "*.keep", ":^x.keep", True),
        # A bare leading `:` is consumed as an EMPTY magic signature, so git
        # answered about the path MINUS the colon. `:secrets.env` is untracked
        # and NOT ignored while `secrets.env` is, so the oracle called it
        # ignored, the AND was defeated, and a committable file was copied.
        ("colon defeats the AND", "secrets.env", "*secrets.env",
         ":secrets.env", False),
        # The same confusion in the other direction: this one IS gitignored
        # under its real name, and was dropped with no line of any kind.
        ("colon drops a real file", ":prod.env", ":prod.env", ":prod.env", True),
    ])
    def test_a_PATHSPEC_metacharacter_in_a_filename(
        self, git_repo, label, ignore, declare, name, should_arrive
    ):
        """The fifth review's Critical: `check-ignore --stdin` parses every
        record as a PATHSPEC, not as a pathname.

        Fixed with a `./` prefix on the way in — `--literal-pathspecs` is
        rejected by this command outright, measured — which is the same
        transform SPEC-114 route (c) applies to the RED gate's scope, for the
        same reason: a path handed to git as an argument is a pathspec until you
        make it look like a path.

        Each row asserts against git's OWN view of the file, which is the only
        thing that can arbitrate: `should_arrive` is True exactly when
        `.gitignore` really covers the name as written.
        """
        repo = self._repo(
            git_repo,
            gitignore=f"{ignore}\n.worktrees/\n",
            include=f"{declare}\n",
            files={name: "K=1\n", "ordinary.txt": "o\n"},
        )
        # Fixture pin: git's own verdict on this exact name, so the expectation
        # is not the author's belief about pathspec parsing.
        ignored = subprocess.run(
            ["git", "-C", repo, "check-ignore", "-q", "--", f"./{name}"],
            capture_output=True).returncode == 0
        assert ignored is should_arrive, (
            f"{label}: the fixture does not model what it claims — git says "
            f"ignored={ignored} for {name!r}, test expects {should_arrive}"
        )

        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0, result.stderr
        wt = result.stdout.strip()
        assert "could not be asked" not in result.stderr, (
            f"{label}: one hostile filename aborted the whole set:\n"
            f"{result.stderr}"
        )
        arrived = os.path.isfile(os.path.join(wt, name))
        assert arrived is should_arrive, (
            f"{label}: {name!r} arrived={arrived}, but git says it is "
            f"{'gitignored' if should_arrive else 'NOT gitignored'}:\n"
            f"{result.stderr}"
        )
        # And the worktree must still represent its branch either way.
        status = subprocess.run(["git", "-C", wt, "status", "--porcelain"],
                                capture_output=True, text=True, check=True)
        assert status.stdout.strip() == "", (
            f"{label}: the copy left the worktree dirty: {status.stdout!r}"
        )

    def test_a_declared_symlink_to_a_FIFO_does_not_hang_the_copy(self, git_repo):
        """Finding 3, and the reason `[ -f ]` is not `[ -e ]`.

        Widening that guard survived the whole class, because the only
        non-regular file any fixture built was a dangling symlink — for which
        `! -e` is true as well — and the directory case now leaves in the
        pre-pass, so nothing reached the guard's actual boundary.

        The reviewer demonstrated the consequence on a bare FIFO. Re-measured,
        **git does not list one**: `ls-files -o -i` skips a FIFO entirely, so
        that exact shape cannot reach `cp`. It does list a SYMLINK, and a
        symlink to a FIFO is the reachable form — measured, all three of the
        things that matter:

            ls-files emits   piped.env
            [ -f ] false   [ -e ] true   [ -L ] true
            timeout 3 cp piped.env out  ->  rc 124   (it blocks)

        And nothing on this path has a timeout. It is `/implement`'s critical
        path via `WT="$(bash scripts/wt_setup.sh …)"`, so the weakened guard
        hangs worktree creation forever rather than merely misreporting.
        """
        repo = self._repo(
            git_repo,
            gitignore="*.env\n.worktrees/\n",
            include="*.env\n",
            files={"ordinary.env": "O=1\n"},
        )
        os.mkfifo(os.path.join(repo, "real_pipe"))
        os.symlink(os.path.join(repo, "real_pipe"),
                   os.path.join(repo, "pipe.env"))
        # Fixture pins: git must actually list it, and it must be the shape
        # that distinguishes the two guards. A bare FIFO satisfies the second
        # but not the first, which is why this test is a symlink.
        listed = subprocess.run(
            ["git", "-C", repo, "ls-files", "-o", "-i", "--exclude-standard"],
            capture_output=True, text=True, check=True).stdout.split()
        assert "pipe.env" in listed, f"git did not list it: {listed}"
        assert not os.path.isfile(os.path.join(repo, "pipe.env"))
        assert os.path.exists(os.path.join(repo, "pipe.env"))

        result = _run(["create", "issue/X"], repo, timeout=60)
        assert result.returncode == 0, result.stderr
        wt = result.stdout.strip()
        assert os.path.isfile(os.path.join(wt, "ordinary.env")), result.stderr
        assert not os.path.exists(os.path.join(wt, "pipe.env"))
        assert "pipe.env" in result.stderr, (
            f"the FIFO must name itself rather than being dropped:\n"
            f"{result.stderr}"
        )
        assert "`test -f` does not see a regular file" in result.stderr

    def test_a_declared_path_the_branch_has_as_a_DIRECTORY_is_not_overwritten(
        self, git_repo
    ):
        """Finding 4: the destination overwrite guard was pinned only by a
        regular file, so narrowing `[ -e ]` to `[ -f ]` survived.

        The branch tracking a DIRECTORY where the root has a file is an ordinary
        shape — a project that moved `config.env` to `config.env/` on a branch.
        The correct verdict is "the worktree already has it (the branch tracks
        this path)"; with the narrowed guard it degrades to a `cp` failure
        reported as "could not copy", which names the wrong cause.
        """
        repo = self._repo(
            git_repo,
            gitignore="config.env\n.worktrees/\n",
            include="config.env\n",
            files={"seed.txt": "seed\n"},
        )
        self._commit_tracked(repo, ["seed.txt"])
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "feat"],
                       check=True, capture_output=True)
        os.makedirs(os.path.join(repo, "config.env"), exist_ok=True)
        with open(os.path.join(repo, "config.env", "a.txt"), "w",
                  encoding="utf-8") as h:
            h.write("ON_BRANCH\n")
        subprocess.run(["git", "-C", repo, "add", "-f", "config.env"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "commit", "-m", "dir on feat"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-"],
                       check=True, capture_output=True)
        import shutil as _shutil
        _shutil.rmtree(os.path.join(repo, "config.env"), ignore_errors=True)
        with open(os.path.join(repo, "config.env"), "w", encoding="utf-8") as h:
            h.write("LOCAL_FILE\n")

        result = _run(["create", "feat"], repo)
        assert result.returncode == 0, result.stderr
        wt = result.stdout.strip()
        assert os.path.isdir(os.path.join(wt, "config.env")), (
            "the branch's own directory must survive"
        )
        assert "the worktree already has it" in result.stderr, (
            "the refusal must name the real cause (the branch tracks this "
            f"path), not a copy failure:\n{result.stderr}"
        )
        assert "could not copy" not in result.stderr, result.stderr
        status = subprocess.run(["git", "-C", wt, "status", "--porcelain"],
                                capture_output=True, text=True, check=True)
        assert status.stdout.strip() == "", status.stdout

    @pytest.mark.parametrize("kind", ["directory", "dangling-symlink"])
    def test_an_UNUSABLE_worktreeinclude_is_not_an_absent_one(
        self, git_repo, kind
    ):
        """Finding 8: the entry point was the one remaining silent return.

        `[ -f "$include" ] || return 0` treated "the project is not using this
        feature" and "the project meant to declare something and the file is
        unusable" as the same state. Absent stays silent — there is nothing to
        report — but a directory or a dangling symlink at that name does not.
        """
        repo = self._repo(
            git_repo,
            gitignore="*.env\n.worktrees/\n",
            include="*.env\n",
            files={"a.env": "A=1\n"},
        )
        include = os.path.join(repo, ".worktreeinclude")
        os.remove(include)
        if kind == "directory":
            os.makedirs(include)
        else:
            os.symlink(os.path.join(repo, "no-such-file"), include)

        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0, "creation must still succeed"
        wt = result.stdout.strip()
        assert not os.path.exists(os.path.join(wt, "a.env"))
        assert "not a readable regular file" in result.stderr, (
            f"an unusable include file must say so:\n{result.stderr}"
        )

    def test_NO_worktreeinclude_at_all_stays_silent(self, git_repo):
        """The other side of finding 8's boundary: a project that does not use
        the feature must produce no line about it, or every kit worktree in
        every repo gains a warning. Pinned because the obvious fix for the
        unusable case is a guard that also fires here.
        """
        repo = self._repo(
            git_repo,
            gitignore="*.env\n.worktrees/\n",
            include="*.env\n",
            files={"a.env": "A=1\n"},
        )
        os.remove(os.path.join(repo, ".worktreeinclude"))
        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0
        assert "worktreeinclude" not in result.stderr, (
            f"a project not using the feature must hear nothing:\n"
            f"{result.stderr}"
        )
        assert "WARNING" not in result.stderr, result.stderr

    def test_the_whole_hostile_FILENAME_space_arrives(self, git_repo):
        """One net over every filename shape five rounds of review turned up,
        because each of those rounds fixed one shape and the next found another.

        Four separate defects lived in this space: non-ASCII silently skipped
        (round 1), a quoted-path refusal that blocked resolvable `"` and `\\`
        names while blaming a control character (round 2), a newline refused by
        name (round 4, since reverted — it works now), and pathspec magic that
        either fatalled the whole batch or made the oracle answer about a
        different path (round 5).

        Asserting them one per test invited exactly the pattern that happened:
        a fixture per shape, each fix narrow, the space never swept. This sweeps
        it, and the per-shape tests stay for their diagnostics.
        """
        names = [
            ".env", "..env", "-dash.env", ":colon.env", ":(glob).env",
            ":!bang.env", ":^caret.env", "spa ce.env", "caf\u00e9.env",
            "back\\slash.env", 'qu"ote.env', "sq'uote.env", "$dollar.env",
            "*star.env", "[brack].env", "new\nline.env", "tab\there.env",
        ]
        repo = self._repo(
            git_repo,
            gitignore="*.env\n.worktrees/\n",
            include="*.env\n",
            files={name: "X=1\n" for name in names},
        )
        os.makedirs(os.path.join(repo, "sub dir"), exist_ok=True)
        nested = os.path.join("sub dir", "nested.env")
        with open(os.path.join(repo, nested), "w", encoding="utf-8") as handle:
            handle.write("Y=1\n")

        # Fixture pin: git must actually LIST every one of them, or the test is
        # asserting about files the copier never sees. A bare FIFO, for example,
        # is never listed — see the symlink-to-FIFO test.
        listed = subprocess.run(
            ["git", "-C", repo, "ls-files", "-z", "-o", "-i",
             "--exclude-standard"],
            capture_output=True, check=True).stdout.decode()
        emitted = {entry for entry in listed.split("\0") if entry}
        for name in [*names, nested]:
            assert name in emitted, f"git did not list {name!r}"

        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0, result.stderr
        wt = result.stdout.strip()
        missing = [name for name in [*names, nested]
                   if not os.path.isfile(os.path.join(wt, name))]
        assert not missing, (
            f"{len(missing)} declared file(s) did not arrive: {missing}\n"
            f"{result.stderr}"
        )
        assert "WARNING" not in result.stderr, (
            f"every one of these is declared, gitignored and resolvable, so "
            f"none of them is a non-arrival to report:\n{result.stderr}"
        )
        status = subprocess.run(["git", "-C", wt, "status", "--porcelain"],
                                capture_output=True, text=True, check=True)
        assert status.stdout.strip() == "", (
            f"the copy left the worktree dirty: {status.stdout!r}"
        )

    def test_a_SUBMODULE_on_the_destination_branch_refuses_only_ITS_paths(
        self, git_repo, tmp_path
    ):
        """The sixth review's Critical, and the FOURTH report of the same one.

        `git check-ignore` exits 128 with `fatal: Pathspec './sub/app.env' is in
        submodule 'sub'` for any path under a gitlink in the consulted tree's
        index. Nothing screened it: the `*/` directory-entry rule does not match,
        a checked-out submodule is a plain directory so no symlink is found, and
        the `./` prefix does not neutralise it. Batched over `--stdin`, that
        fatal killed the whole stream — so `.env.local` did not arrive, NO file
        was named, and the message blamed the worktree's ability to answer when
        the oracle answered fine for every path but one.

        Reachable whenever the DESTINATION branch tracks a submodule where the
        root checkout has a plain directory holding a declared, gitignored file —
        i.e. creating a worktree for a branch that vendors a dependency.

        The fix is not a fifth screen. Three rounds screened one form each and a
        fourth form appeared anyway, so the batch is no longer required to
        succeed: on a fatal, each path is asked individually, the ones git
        refuses are refused BY NAME, and the rest are answered normally.
        """
        subrepo = tmp_path / "subrepo"
        subrepo.mkdir()
        _git(str(subrepo), "init", "-q", ".")
        _git(str(subrepo), "config", "user.email", "t@t.com")
        _git(str(subrepo), "config", "user.name", "T")
        (subrepo / "lib.txt").write_text("lib\n", encoding="utf-8")
        _git(str(subrepo), "add", "lib.txt")
        _git(str(subrepo), "commit", "-q", "-m", "sub")

        repo = self._repo(
            git_repo,
            gitignore="*.env\n.env.local\n.worktrees/\n",
            include="*.env\n.env.local\n",
            files={"seed.txt": "seed\n"},
        )
        self._commit_tracked(repo, ["seed.txt"])
        _git(repo, "checkout", "-q", "-b", "feat")
        add = subprocess.run(
            ["git", "-c", "protocol.file.allow=always", "-C", repo,
             "submodule", "add", "-q", str(subrepo), "sub"],
            capture_output=True, text=True, env=_env())
        if add.returncode != 0:
            pytest.skip("this git refuses a local-path submodule:\n"
                        + (add.stderr or add.stdout)[-200:])
        _git(repo, "commit", "-q", "-m", "vendor as submodule")
        _git(repo, "checkout", "-q", "-")
        shutil.rmtree(os.path.join(repo, "sub"), ignore_errors=True)
        for stray in (".gitmodules",):
            path = os.path.join(repo, stray)
            if os.path.exists(path):
                os.remove(path)

        os.makedirs(os.path.join(repo, "sub"), exist_ok=True)
        with open(os.path.join(repo, "sub", "app.env"), "w",
                  encoding="utf-8") as handle:
            handle.write("APP=1\n")
        with open(os.path.join(repo, ".env.local"), "w",
                  encoding="utf-8") as handle:
            handle.write("SECRET=1\n")

        # Fixture pin: both paths really are in the declared set, or the test
        # is not modelling the collision.
        listed = subprocess.run(
            ["git", "-C", repo, "ls-files", "-z", "-o", "-i",
             "--exclude-from=.worktreeinclude"],
            capture_output=True, check=True).stdout.decode()
        emitted = {entry for entry in listed.split("\0") if entry}
        assert {".env.local", os.path.join("sub", "app.env")} <= emitted, emitted

        result = _run(["create", "feat"], repo)
        assert result.returncode == 0, result.stderr
        wt = result.stdout.strip()
        assert os.path.isfile(os.path.join(wt, ".env.local")), (
            "the ordinary declared file must arrive — one path git refuses to "
            f"answer about must not cost the whole set:\n{result.stderr}"
        )
        assert "sub/app.env" in result.stderr, (
            f"the refused path must name itself:\n{result.stderr}"
        )
        assert "no declared file was copied" not in result.stderr, (
            "and it must not be reported as a whole-set failure:\n"
            f"{result.stderr}"
        )
        # The summary has to COUNT it. The destination-refusal loop runs after
        # the pre-pass folds its own counter in, so incrementing the wrong one
        # there silently drops these from the total — which is exactly what the
        # first version of this fix did, and only a count assertion sees it.
        assert "1 declared file(s) not copied" in result.stderr, (
            f"the refused path must be counted in the summary:\n"
            f"{result.stderr}"
        )

    def test_a_declared_path_whose_DIRECTORY_ends_in_a_newline(self, git_repo):
        """`$(dirname …)` strips every trailing newline from its output.

        For a declared, gitignored, perfectly resolvable path whose DIRECTORY
        component ends in a newline, `mkdir` therefore created the WRONG name
        and `cp` then failed — blocking legitimate work and leaving a spurious
        empty directory in the worktree, a destination mutation nobody asked
        for. It also falsified this function's claim that there is "no name this
        function cannot handle, including one with a newline in it": the
        existing newline test puts the newline in the FILE name at the repo
        root, where `dirname` returns `.` and the bug cannot appear.

        Parameter expansion has no such loss, and removes a subprocess per
        copied file as well.
        """
        repo = self._repo(
            git_repo,
            gitignore="*.env\n.worktrees/\n",
            include="*.env\n",
            files={"plain.env": "P=1\n"},
        )
        weird_dir = os.path.join(repo, "dir\n")
        os.makedirs(weird_dir, exist_ok=True)
        with open(os.path.join(weird_dir, "a.env"), "w",
                  encoding="utf-8") as handle:
            handle.write("A=1\n")

        result = _run(["create", "issue/X"], repo)
        assert result.returncode == 0, result.stderr
        wt = result.stdout.strip()
        assert os.path.isfile(os.path.join(wt, "dir\n", "a.env")), (
            "the path resolves and is gitignored, so it must arrive:\n"
            f"{result.stderr}"
        )
        assert not os.path.exists(os.path.join(wt, "dir")), (
            "and no directory under the WRONG name may be created — a failed "
            "copy must not mutate the destination"
        )
        assert "could not copy" not in result.stderr, result.stderr

    def test_an_entry_added_later_does_NOT_reach_an_existing_worktree(
        self, git_repo
    ):
        """ISSUE-130 Scope, stated as OUT and pinned so it stays deliberate.

        `cmd_create` returns early when the directory exists, so adding an
        entry to `.worktreeinclude` afterwards does not retrofit worktrees
        already created. Documented rather than fixed, because changing that
        early return is a different change with a different risk profile — and
        pinned here so the next reader learns it from a test instead of from a
        support question.
        """
        repo = self._repo(
            git_repo,
            gitignore=".env.local\n.worktrees/\n",
            include="",
            files={".env.local": "TOKEN=abc\n"},
        )
        first = _run(["create", "issue/X"], repo)
        wt = first.stdout.strip()
        assert not os.path.exists(os.path.join(wt, ".env.local"))
        with open(os.path.join(repo, ".worktreeinclude"), "w",
                  encoding="utf-8") as handle:
            handle.write(".env.local\n")
        second = _run(["create", "issue/X"], repo)
        assert second.returncode == 0
        assert not os.path.exists(os.path.join(wt, ".env.local")), (
            "if this now passes the early return changed — update ISSUE-130's "
            "Scope before celebrating"
        )
