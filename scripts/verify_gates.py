#!/usr/bin/env python3
"""Verify Gates — run applicable test gates for a project.

Detects project platforms and runs the appropriate test gates (unit, integration,
e2e-web, e2e-mobile, api, load). Each gate reports pass/fail/skip/warn status.

Exit codes:
  0 — all blocking gates passed (or skipped)
  1 — at least one blocking gate failed
  2 — usage error

Env knobs (also in README's behaviour-control section):
  KIT_CHECKPOINT_TEST_TIMEOUT — seconds for a test-phase subprocess run.
      Default 600; invalid or non-positive falls back to the default.
  KIT_GATE_PROBE_TIMEOUT — seconds for ONE interpreter probe during
      resolution (ISSUE-118). Default 60; invalid, non-numeric or
      non-positive falls back to the default. Additive across candidates,
      so a too-small value reports a slow-but-sound project as
      `environment-unavailable`; it is named in the refusal it produces.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath


# `mobile_e2e` is the single definition of "a Maestro flow" (ISSUE-146). Both
# this file and its sibling import it rather than re-typing the pattern; the
# path insert makes that work when a test loads this module by path, where
# `scripts/` is not already on `sys.path`. `gen_skills.py` does the same.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mobile_e2e  # noqa: E402


# ── data types ───────────────────────────────────────────────────────


@dataclass
class GateResult:
    """Result of a single gate execution."""

    gate: str  # "unit" | "integration" | "e2e-web" | "e2e-mobile" | "api" | "load"
    status: str  # "pass" | "fail" | "skip" | "warn"
    blocking: bool  # True → failure = overall failure
    output: str  # last 2000 chars of test output
    duration_s: float  # execution time in seconds
    # Which interpreter produced this verdict, for gates that resolve one
    # (ISSUE-118). A separate field rather than a line inside `output`
    # because `output` is truncated to its last few lines when printed, and
    # provenance that only survives on some verdicts is not provenance.
    interpreter: str = ""


# ── subprocess helpers (same pattern as verify_checkpoint.py) ────────


def _run(cmd: list[str], timeout: int = 120, **kwargs) -> subprocess.CompletedProcess:
    """Run a command and return the result (no exception on failure)."""
    try:
        t = timeout if timeout > 0 else None
        return subprocess.run(cmd, capture_output=True, text=True, timeout=t, **kwargs)
    except subprocess.TimeoutExpired:
        prog = cmd[0] if cmd else "<unknown>"
        mock = subprocess.CompletedProcess(cmd, 124)
        mock.stdout = ""
        mock.stderr = f"{prog}: timed out after {timeout}s"
        return mock
    except OSError as exc:
        # OSError, not just FileNotFoundError: since ISSUE-118 this helper
        # executes an interpreter path supplied by the repository, so a
        # `.venv/bin/python` that is non-executable or is a directory raises
        # PermissionError. Uncaught, that crashed the blocking gate — and the
        # consumer's blanket handler turned it into "verify_gates raised an
        # error", which drops every gate on the non-blocking path and never
        # produces the named `environment-unavailable` reason the refusal
        # contract requires.
        prog = cmd[0] if cmd else "<unknown>"
        mock = subprocess.CompletedProcess(cmd, 127)
        mock.stdout = ""
        mock.stderr = f"{prog}: {exc.strerror or exc}"
        return mock


# ── canonical interpreter resolution (ISSUE-118) ─────────────────────
#
# The blocking gates used to shell bare `python3`, resolved from PATH. That
# made a blocking verdict depend on ambient state outside the repository: a
# background `brew upgrade` moved PATH `python3` from 3.11 to an untested
# 3.14 and turned every subsequent ship red, with five failures the canonical
# suite did not have. A gate whose verdict depends on unpinned ambient state
# is not measuring the repository.
#
# The rule, and the reason it is not a new over-refusal:
#
#   * A project that **declares** a locked environment (`.venv/`, `uv.lock`,
#     `poetry.lock`) has a canonical interpreter. The gate must use it. If it
#     is declared but cannot be made to run pytest, the gate REFUSES with
#     `environment-unavailable` — it must not quietly test a different subject.
#   * A project that declares **none** has no canonical interpreter to diverge
#     from, so PATH `python3` *is* its environment. Using it there is not a
#     substitution, and refusing would block legitimate work on every plain
#     project. Over-refusals may not be declared away.
#
# Either way the resolved interpreter and its version are reported — in
# `GateResult.interpreter`, which `verify_checkpoint._run_verify_gates` prints
# on EVERY status. That consumer matters: nothing in the kit invokes this file
# as a CLI, so provenance that only prints in `main()` reaches nobody, and a
# PASS is exactly when a silently-swapped runtime does its damage.
#
# WHY THERE IS NO REPOSITORY-LEVEL VERSION PIN, measured. A first pass of this
# fix added `.python-version`, on the ground that `.venv/` is not a repository
# declaration: three checkouts of the same commit were measured at 3.11.13,
# 3.11.13 and 3.13.6, because `uv` builds a venv from the newest interpreter
# satisfying `requires-python` whenever the venv happens to be created. The
# observation is real; the fix was worse than the problem and is **withdrawn**.
#
# Measured on a minimal locked project, uv 0.8.11, replaying this repo's CI
# steps exactly: CI's sync step passes `--python ${{ matrix.python-version }}`,
# but its TEST step runs `uv run pytest` with no `--python`. With the pin file
# present, the 3.12 matrix job built a 3.12.3 venv, then `uv run` DESTROYED it
# and rebuilt at 3.11.13 — so CI reported green for "3.12" having tested 3.11,
# and a second invocation in the same directory produced a third answer. The
# pin relocated this issue's own defect — a verdict depending on which
# interpreter happens to be in `.venv` — from the dev host into CI.
#
# What replaces it is the provenance line above: the resolved version is in
# every verdict, so a drifted venv is visible where it matters instead of being
# forbidden by a file that breaks the matrix. The creation-time drift itself is
# carried as its own issue rather than declared solved here.
#
# AUDIT of every other shelled runner in this module, recorded here rather
# than in a PR body because a PR body is not a durable carrier:
#
#   * `unit`, `integration`, `api` — FIXED. All three resolved pytest through
#     bare `python3`; all three now go through `resolve_interpreter`. `api`
#     also builds a shell STRING for gate_server.sh, which is quoted with
#     `shlex.join` rather than space-joined: a venv path can contain a space,
#     and splitting there would run a different program.
#   * (ISSUE-147 note, updated by ISSUE-150) All four auto-install pairs this
#     block recorded are GONE. The two in `load` (`uv add --dev locust` /
#     `pip3 install locust`) were removed by ISSUE-147: that gate detects first
#     and names the install command instead of running one. The two in `api`
#     (`uv add --dev schemathesis` / `pip3 install schemathesis`) were removed
#     by ISSUE-150, together with the collect predicate they could not be
#     separated from (SPEC-150). With no spec tool on PATH, the api gate now
#     reports `warn` and names the install command.
#     `test_the_api_gate_invokes_no_package_manager` pins the code half of this
#     claim. The remaining installers are enumerated in README.md's "Gates and
#     installing".
#   * `unit`'s npm branch, `e2e-web` (`npx playwright`), `e2e-mobile`
#     (`detox` / `maestro` / `xcrun` / `adb` / `emulator`), and the
#     `docker compose` calls — NOT APPLICABLE. No Python interpreter is
#     selected, so there is no canonical one to diverge from. The JS
#     toolchain has its own version-resolution question; it is not this one.
#   * `load` (`locust`, resolved from PATH) — RECORDED, NOT FIXED. `locust`
#     is a Python tool, so the same drift exists in principle. The gate is
#     `blocking=False` on every path, so a divergent locust cannot turn a
#     ship red or block legitimate work, which is the property this issue is
#     about. Fixing it would mean resolving locust inside the project
#     environment; that is a real improvement and a different issue.
#   * `api`'s `schemathesis run` — RECORDED, NOT FIXED, and this entry was
#     MISSING from the first pass of this audit. `schemathesis` is Python
#     tooling resolved from PATH inside a `blocking=True` gate, so it carries
#     the same drift as `locust` without the mitigation that the gate is
#     non-blocking. What IS fixed is the provenance: that branch no longer
#     reports the project's interpreter, because it did not use it. Resolving
#     schemathesis inside the project environment belongs with `locust`.
#   * The auto-install pairs in `api` and `load` — REMOVED (ISSUE-147 for
#     `load`, ISSUE-150 for `api`); see the note above.
#
#   The first pass of this audit enumerated the npm/playwright/mobile/docker
#   runners as NOT APPLICABLE and `load` as recorded, and stopped there —
#   missing two Python entries inside a blocking gate. An audit is a claim
#   about a SET, so it needs to be derived by enumerating the module's call
#   sites rather than by recalling the ones the author had just edited.

_ENVIRONMENT_UNAVAILABLE = "environment-unavailable"


@dataclass
class Interpreter:
    """A resolved pytest invocation plus where it came from.

    `argv` is the prefix to put in front of `-m pytest …`. `refusal` is set
    only when a declared environment could not be constructed; `argv` is then
    empty and the caller must refuse rather than run anything.
    """

    argv: list[str]
    provenance: str  # human-readable, printed in gate output
    refusal: str = ""


def _declares_locked_env(pp: Path) -> list[str]:
    """Which locked-environment markers the project declares, in order.

    A project DECLARES a venv by having the directory, not by having a
    resolvable interpreter inside it. Those were the same predicate once, and
    the collapse was the defect: file-level breakage became indistinguishable
    from "no declaration", so a dangling `.venv/bin/python` symlink — exactly
    what a `brew upgrade` that removes `python@3.11` leaves behind, i.e. the
    originating trigger of this issue — made the gate report that there was
    nothing to diverge from and run the blocking suite on PATH `python3`.

    Measured before the split, all with no lockfile present: a dangling
    symlink, a `.venv/` with no `bin/`, a Windows-layout `Scripts/` venv, and a
    venv carrying only `bin/python3`, ALL fell through to PATH, while the
    strictly less broken case of a venv that merely lacks pytest correctly
    refused. The response was discontinuous in the wrong direction.

    Review fix (PR #157): a bare `.venv/` is NOT a declaration on its own. It
    has to be corroborated by something the PROJECT says about itself —
    `pyproject.toml`, `uv.lock` or `poetry.lock`. Without that corroboration an
    abandoned `.venv` in a directory that is not a managed Python project
    hijacked the gate. Measured at the real gate, fixture = `tests/test_x.py`
    plus `venv.create(with_pip=False)`:

        shape            main        before      after
        no project file  unit pass   FAIL block  unit pass
        pyproject.toml   unit pass   FAIL block  FAIL block

    The second row is the refusal ISSUE-118 exists to produce and is retained;
    the first was an over-refusal, and this batch's rule is that a declaration
    can license a false pass inside a stated boundary and can never license
    blocking legitimate work.

    The corroboration set is deliberately SMALL — a `requirements.txt`-only
    project with a broken `.venv` still falls through to PATH exactly as on
    main — because every name added here converts a fall-through into a
    refusal, which is the direction that needs evidence rather than intuition.

    The property the split was built for survives: this repository carries both
    `pyproject.toml` and `uv.lock`, so the dangling-symlink case that triggered
    ISSUE-118 still refuses here rather than silently running on PATH.
    """
    markers = []
    lockfiles = [n for n in ("uv.lock", "poetry.lock") if (pp / n).exists()]
    # A project declaration, not an interpreter: presence is what counts, and
    # it is read with `is_file()` so a DIRECTORY named `pyproject.toml` cannot
    # corroborate anything.
    corroborated = bool(lockfiles) or (pp / "pyproject.toml").is_file()
    if (pp / ".venv").is_dir() and corroborated:
        markers.append(".venv/")
    markers.extend(lockfiles)
    return markers


def _venv_candidates(pp: Path) -> list[Path]:
    """Interpreter paths to try inside a declared `.venv/`, in order.

    `bin/python3` and the Windows `Scripts/` layout are included because a
    venv carrying only one of them is a usable environment, and treating it as
    an absent declaration is how the fall-through above happened.
    """
    venv = pp / ".venv"
    return [
        venv / "bin" / "python",
        venv / "bin" / "python3",
        venv / "Scripts" / "python.exe",
    ]


_DEFAULT_PROBE_TIMEOUT = 60
_PROBE_TIMEOUT_ENV = "KIT_GATE_PROBE_TIMEOUT"


def _probe_timeout() -> int:
    """Timeout for ONE interpreter probe, in seconds.

    Env-configurable rather than hard-coded, and named in the refusal it
    produces. The cost is additive — resolution tries several candidates and
    each probe may build an environment — so a fixed budget both slows a
    blocking gate and, worse, converts a legitimately slow project into
    `environment-unavailable`. Reads KIT_GATE_PROBE_TIMEOUT; unset, non-numeric
    or non-positive values fall back to the default.
    """
    try:
        value = int(os.environ.get(_PROBE_TIMEOUT_ENV, ""))
    except ValueError:
        return _DEFAULT_PROBE_TIMEOUT
    return value if value > 0 else _DEFAULT_PROBE_TIMEOUT


_MAX_PROVENANCE = 200


def _clean_provenance(raw: str) -> str:
    """One bounded, control-character-free line from a subprocess's output.

    Provenance is printed raw by the consumer, and its source is
    `stdout + stderr` of a child process — `uv` interleaves warnings there, so
    an unbounded blob reaches the printer with embedded newlines and, if a
    project can influence the child's output at all, terminal escapes. The
    delegated path's payload validator already strips the same class from the
    same printer, so leaving this one unfiltered would be a hole on the branch
    that collects its own evidence rather than being handed it.
    """
    first = raw.strip().split("\n", 1)[0]
    safe = "".join(ch for ch in first if ch == "\t" or " " <= ch < "\x7f")
    safe = safe.strip()
    if len(safe) > _MAX_PROVENANCE:
        safe = safe[:_MAX_PROVENANCE] + "…"
    return safe


def _pytest_works(argv: list[str], pp: Path) -> str:
    """Return the probed `python -V` output when `argv` can run pytest, else "".

    Probed rather than assumed: a `.venv` that exists but was never synced
    with the dev extras has no pytest, and running the suite through it would
    report a failure the repository does not have — the same false-verdict
    shape this whole block exists to remove.
    """
    timeout = _probe_timeout()
    probe = _run([*argv, "-m", "pytest", "--version"], timeout=timeout, cwd=str(pp))
    if probe.returncode != 0:
        return ""
    version = _run([*argv, "-V"], timeout=timeout, cwd=str(pp))
    return _clean_provenance(version.stdout + version.stderr) or "unknown version"


def _dev_extra(pp: Path) -> str:
    """The project's dev-ish optional-dependency group, or "" if none.

    Read from `pyproject.toml` rather than assumed to be `dev`: passing
    `--extra dev` to a project that does not declare it makes uv fail, which
    would turn a resolvable environment into a refusal.
    """
    pyproject = pp / "pyproject.toml"
    try:
        text = pyproject.read_text(encoding="utf-8")
    except OSError:
        # Unreadable, a directory, or absent — all "no declared group", and
        # none of them is an error worth failing a gate over.
        return ""
    except UnicodeDecodeError:
        return ""
    # Imported in its own try: naming `tomllib.TOMLDecodeError` in an `except`
    # that also guards the import is a latent NameError — the handler would be
    # evaluated with the name unbound. `tomllib` is stdlib from 3.11 and this
    # project declares `requires-python = ">=3.11"`, but this module is run by
    # whichever interpreter invoked the checkpoint, which is the very thing
    # ISSUE-118 exists because nobody controls.
    try:
        import tomllib
    except ImportError:
        return ""
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError):
        return ""
    if not isinstance(data, dict):
        return ""
    project = data.get("project")
    if not isinstance(project, dict):
        return ""
    extras = project.get("optional-dependencies")
    # Must be a MAPPING. `in` on a string is a substring test and on a list an
    # element test, so a malformed `optional-dependencies = "devtools"` or
    # `= ["dev"]` both answered "dev" — producing the `uv run --extra dev`
    # failure this helper exists to prevent, measured.
    if not isinstance(extras, dict):
        return ""
    for name in ("dev", "test", "tests", "testing"):
        if name in extras:
            return name
    return ""


_RESOLVED: dict[str, Interpreter] = {}


def resolve_interpreter(project_path: Path) -> Interpreter:
    """Resolve the interpreter the blocking gates must use for this project.

    Memoised per resolved project path, for two measured reasons. (1) Cost:
    `unit`, `integration` and `api` each resolve, and each resolution may probe
    several candidates, so the probe budget multiplied by three. (2) Worse,
    resolution is not idempotent — probing the `uv` candidate CREATES `.venv`,
    so a second call resolves through the `.venv/` branch instead and reports a
    different provenance string for the same run. Two gates in one checkpoint
    disagreeing about which interpreter produced their verdicts is the opposite
    of what this function is for.
    """
    pp = project_path
    key = str(pp.resolve()) if pp.exists() else str(pp)
    cached = _RESOLVED.get(key)
    if cached is not None:
        return cached
    resolved = _resolve_interpreter_uncached(pp)
    _RESOLVED[key] = resolved
    return resolved


def _resolve_interpreter_uncached(pp: Path) -> Interpreter:
    declared = _declares_locked_env(pp)

    for candidate in _venv_candidates(pp):
        if not candidate.exists():
            continue
        version = _pytest_works([str(candidate)], pp)
        if version:
            label = candidate.relative_to(pp)
            return Interpreter([str(candidate)], f"{label} ({version})")

    if (pp / "uv.lock").exists() and shutil.which("uv"):
        extra = _dev_extra(pp)
        base = ["uv", "run", *(("--extra", extra) if extra else ()), "python"]
        version = _pytest_works(base, pp)
        if version:
            label = f"uv.lock + --extra {extra}" if extra else "uv.lock"
            return Interpreter(base, f"{label} ({version})")

    if (pp / "poetry.lock").exists() and shutil.which("poetry"):
        base = ["poetry", "run", "python"]
        version = _pytest_works(base, pp)
        if version:
            return Interpreter(base, f"poetry.lock ({version})")

    if declared:
        return Interpreter(
            [],
            "declared " + ", ".join(declared) + " — none could run pytest",
            refusal=_ENVIRONMENT_UNAVAILABLE,
        )

    version = _pytest_works(["python3"], pp) or "pytest not importable"
    return Interpreter(["python3"], f"PATH python3, no locked env declared ({version})")


def _interpreter_refusal_output(interp: Interpreter) -> str:
    """The blocking-gate output for an unconstructable declared environment.

    Names the reason rather than reporting a test failure, because no test
    ran: the gate could not establish its subject. "Could not compute" and
    "the suite failed" are different verdicts and must not print the same way.
    """
    return (
        f"REFUSED: {interp.refusal}\n"
        f"{interp.provenance}\n"
        "The project declares a locked environment, so the gate will not fall back to\n"
        "whatever `python3` PATH happens to resolve — that is how an untested\n"
        "interpreter silently became the subject of a blocking verdict (ISSUE-118).\n"
        "Fix the environment (e.g. `uv sync --extra dev`) and re-run.\n"
        f"If the environment is sound but slow to build, raise {_PROBE_TIMEOUT_ENV} "
        f"(seconds, default {_DEFAULT_PROBE_TIMEOUT}) — a probe timeout reaches\n"
        "this same refusal."
    )


#: MEASUREMENT. Every row is a `scripts.test` string run through `npm test` at
#: jest 29.7.0 / vitest 3.2.7 under the checkpoint's own subprocess shape —
#: captured pipes, no TTY — inside a git repository, which is the condition
#: every kit caller runs in because it runs in a worktree.
#:
#: The rows themselves live in `tests/test_verify_gates.py` as the executable
#: lists `TestWatchModeToken.HANGS`, `.EXITS` and `.UNREFUSED_RESIDUAL`, and
#: they are NOT restated here: the first version wrote them out as prose
#: alongside the lists with nothing keeping the two in sync, which is the
#: duplicated-record defect this repository keeps finding in its own commits.
#:
#: Four results decided the SHAPE of the check, and three of them refuted an
#: assumption ISSUE-131 was filed on:
#:
#: * `CI=1` does NOT rescue a watch flag, for either runner. The usual advice to
#:   "just set CI" is not a remedy, so the refusal cannot be conditioned on it.
#: * **Bare `vitest` does not hang.** ISSUE-131 listed it among the shapes to
#:   refuse; vitest 3 runs once when stdin is not a TTY. Refusing it would have
#:   blocked every ordinary vitest project.
#: * `jest -w` is `--maxWorkers`, not a watch alias, and `--watchman` toggles
#:   the file watcher used BY watch mode rather than watch mode itself.
#: * A watch flag inside a QUOTED argument does not reach the runner as a flag,
#:   so this tokenises rather than scanning text.
#: A watch flag, in every spelling jest and vitest accept.
_WATCH_FLAG_RE = re.compile(r"^--watch(All)?(=(true|false))?$")

#: Tokens that end one command and begin another. The token LIST is split on
#: these, which is NOT the string-regex split that review broke four times in
#: ISSUE-122: `shlex` has already consumed the quoting, so
#: `jest --grep 'a;b'` yields no `;` token at all.
_COMMAND_SEPARATORS = frozenset({"&&", "||", "|", ";", "&"})

#: The runners measured to watch. A segment that names none of them is not a
#: segment whose watch flag reaches a watcher — see `watch_mode_token`.
_WATCHING_RUNNERS = frozenset({"jest", "vitest"})


def watch_mode_token(test_script: str) -> str | None:
    """The watch-mode flag that will actually take effect, or None.

    THE definition — `verify_checkpoint.py` imports this rather than re-typing
    it, for the same reason the interpreter resolver is imported: a duplicated
    oracle drifts, and this one decides a BLOCKING refusal.

    Three rules, each measured at jest 29.7.0 / vitest 3.2.7 under the
    checkpoint's own subprocess shape:

    **The LAST watch flag in a command decides.** The first version refused on
    ANY watch token, which refused the very remedy this module's own message
    tells the operator to apply: measured, `jest --watchAll --watchAll=false`
    exits 0 in 1.1s and was refused, with the message naming `--watchAll` as
    "the offending token" and then repeating the advice just applied. A dead
    end. Reversed, `jest --watchAll=false --watchAll` HANGS and is refused, so
    the rule is positional rather than a blocklist of the `=false` spellings.
    The defect was visible in round 1's own measurement — the row was there and
    was excluded from the detector's validation as "a remedy, not a
    counterexample", which is what hid it.

    **Only a segment that NAMES a watching runner counts.** Measured,
    `jest --ci || echo '--watch'` exits 0 in 0.8s: that `--watch` is an argument
    to `echo`. Refusing it blocks a project whose tests run, which this
    repository's rule never licenses. `echo pre && jest --watch` still HANGS
    and is still refused, so this is not "only the first command" — every
    segment is examined and the first one naming a runner decides.

    **`comments=True`.** `jest --ci # run --watch locally` exits 0; without it
    `shlex` scanned the comment as argv and refused.

    Returns None when the string cannot be tokenised: an unbalanced quote means
    this function cannot establish what npm will run, and guessing in the
    refusing direction blocks.

    STATED RESIDUAL — a watch flag reaching a runner this cannot see is NOT
    refused, in two shapes:

    * indirection: `npm run test:unit` where `scripts["test:unit"]` is
      `jest --watch`. Measured: HANGS, allowed.
    * a wrapper: `react-scripts test`, `craco test`, `nx run-many -t test`.
      These watch by DEFAULT and name no runner here.

    Both are the direction this gate already had before it existed — the run
    consumes `_test_timeout()` and reports a timeout — so the residual is the
    pre-existing behaviour, not a new false pass, and it is strictly narrower
    than the over-refusal it replaced. It is the same "the gate cannot see
    which runner actually runs" family ISSUE-135 carries.
    """
    try:
        tokens = shlex.split(test_script, comments=True)
    except ValueError:
        return None

    segments: list[list[str]] = [[]]
    for token in tokens:
        if token in _COMMAND_SEPARATORS:
            segments.append([])
        else:
            segments[-1].append(token)

    for segment in segments:
        if not any(PurePosixPath(token).name in _WATCHING_RUNNERS
                   for token in segment):
            continue
        last = None
        for token in segment:
            if _WATCH_FLAG_RE.match(token):
                last = token
        if last is not None and not last.endswith("=false"):
            return last
    return None


def npm_watch_mode_refusal(project: Path) -> str | None:
    """A refusal message when `npm test` would watch instead of exiting.

    None means "nothing to refuse", which covers no `package.json`, a
    `package.json` that cannot be parsed, and no `test` script — every caller
    already treats those as "not a JS project to test here", and changing that
    is not this check's subject.

    The message names the file, the offending token, and a remedy that was
    MEASURED rather than assumed: appending `--watchAll=false` after the watch
    flag does make jest exit 0, which is why "disable the watch flag" is stated
    as a real option beside moving the watcher to another script name. The kit
    does not append it for you — injecting runner-specific flags is what
    ISSUE-122 spent five rounds establishing the gate must not guess at.
    """
    package_json = project / "package.json"
    try:
        # utf-8-sig: npm accepts a BOM and this repo reads one elsewhere for
        # exactly that reason.
        # `errors="replace"` and `ValueError`, both copied from the sibling
        # this function was modelled on (`_npm_accepts_pass_with_no_tests`).
        # The first version copied the encoding and DROPPED both: a cp949
        # `package.json` with a non-ASCII `author` raised `UnicodeDecodeError`,
        # which is a `ValueError` and NOT a `JSONDecodeError`, so it escaped —
        # a traceback at the three `verify_checkpoint` call sites, and at
        # `run_gate_unit` the consumer's blanket handler turned it into
        # "verify_gates raised an error" and DROPPED EVERY GATE while the
        # non-blocking path still returned True. That is the exact class
        # ISSUE-118 exists to prevent, recorded at the top of this module.
        data = json.loads(package_json.read_text(encoding="utf-8-sig",
                                                 errors="replace"))
        script = data.get("scripts", {}).get("test", "")
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(script, str):
        return None

    token = watch_mode_token(script)
    if token is None:
        return None
    return (
        f"`npm test` is a WATCH command and would never exit: "
        f"package.json scripts.test is {_tail(repr(script), 400)}, which "
        f"carries {token!r}.\n"
        f"  Measured at jest 29.7.0 and vitest 3.2.7 with no TTY: this shape "
        f"does not exit, and CI=1 does not change that.\n"
        f"  Remedy: make `npm test` a single-run command — `jest --ci`, "
        f"`vitest run`, or append `--watchAll=false` AFTER the watch flag "
        f"(measured: the last watch flag wins, so "
        f"`jest --watchAll --watchAll=false` exits 0) — and keep the watcher "
        f"under another script name such as `test:watch`."
    )


_DEFAULT_TEST_TIMEOUT = 600  # seconds — default for test-phase subprocess runs


def _test_timeout() -> int:
    """Resolve the test-phase timeout at call time.

    Reads KIT_CHECKPOINT_TEST_TIMEOUT (seconds). A valid positive integer
    overrides the default; unset, non-numeric, or non-positive values fall
    back to _DEFAULT_TEST_TIMEOUT.
    """
    # keep in sync with verify_checkpoint.py::_test_timeout
    raw = os.environ.get("KIT_CHECKPOINT_TEST_TIMEOUT", "")
    try:
        value = int(raw)
    except ValueError:
        return _DEFAULT_TEST_TIMEOUT
    return value if value > 0 else _DEFAULT_TEST_TIMEOUT


def _tail(text: str, max_chars: int = 2000) -> str:
    """Return the last max_chars characters of text."""
    return text[-max_chars:] if len(text) > max_chars else text


def _ensure_tool(
    tool_name: str,
    check_cmd: list[str],
    install_cmds: list[tuple[str, list[str]]],
    project_path: Path | None = None,
) -> bool:
    """도구가 없으면 자동 설치 시도. 성공 시 True, 실패 시 False."""
    # Already installed?
    cwd = str(project_path) if project_path else None
    result = _run(check_cmd, timeout=15, **({} if cwd is None else {"cwd": cwd}))
    if result.returncode == 0:
        return True

    if not install_cmds:
        return False

    # Try each install command in order
    for _label, cmd in install_cmds:
        kw: dict = {"timeout": 300}
        if cwd is not None:
            kw["cwd"] = cwd
        inst = _run(cmd, **kw)
        if inst.returncode == 0:
            # Verify installation
            verify = _run(check_cmd, timeout=15, **({} if cwd is None else {"cwd": cwd}))
            if verify.returncode == 0:
                return True

    return False


# ── platform detection ───────────────────────────────────────────────


def _read_file_safe(path: Path) -> str:
    """Read file contents or return empty string."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except (OSError, UnicodeDecodeError):
        return ""


def detect_platforms(project_path: Path) -> set[str]:
    """Detect which platforms a project targets.

    Returns a set of platform strings: "unit", "web", "mobile", "api".
    "unit" is always included if any test files exist.
    """
    platforms: set[str] = set()
    pp = project_path

    # 1. Check docs/test_plan.md for explicit declaration
    test_plan = pp / "docs" / "test_plan.md"
    if test_plan.exists():
        content = _read_file_safe(test_plan)
        match = re.search(r"Detected platform:\s*(.+)", content)
        if match:
            declared = match.group(1).strip().lower()
            for token in re.split(r"[,\s|+]+", declared):
                token = token.strip()
                if token in ("web", "mobile", "api", "api-only"):
                    platforms.add("api" if token == "api-only" else token)

    # 2. File-pattern heuristics (supplement, don't replace explicit)
    pkg_json = pp / "package.json"
    pkg_content = _read_file_safe(pkg_json) if pkg_json.exists() else ""

    # Web detection
    web_frameworks = ["react", "vue", "svelte", "next", "angular", "nuxt"]
    if any(f'"{fw}"' in pkg_content for fw in web_frameworks):
        platforms.add("web")
    if list(pp.glob("playwright.config.*")):
        platforms.add("web")

    # Mobile detection
    if (pp / "app.json").exists():
        platforms.add("mobile")
    if "react-native" in pkg_content:
        platforms.add("mobile")
    if (pp / "android").is_dir() or (pp / "ios").is_dir():
        platforms.add("mobile")

    # API detection
    if (pp / "openapi.yaml").exists() or (pp / "openapi.json").exists():
        platforms.add("api")
    pyproject = pp / "pyproject.toml"
    pyproject_content = _read_file_safe(pyproject) if pyproject.exists() else ""
    api_frameworks_py = ["fastapi", "flask", "django"]
    if any(fw in pyproject_content.lower() for fw in api_frameworks_py):
        platforms.add("api")
    api_frameworks_js = ["express", "fastify", "koa", "hapi"]
    if any(f'"{fw}"' in pkg_content for fw in api_frameworks_js):
        platforms.add("api")

    # Unit: always included if test files exist
    has_tests_dir = (pp / "tests").is_dir()
    has_test_files = bool(list(pp.glob("test_*.py")) or list(pp.glob("**/test_*.py")))
    has_js_tests = bool(
        list(pp.glob("**/*.test.ts"))
        or list(pp.glob("**/*.test.js"))
        or list(pp.glob("**/*.spec.ts"))
        or list(pp.glob("**/*.spec.js"))
    )
    if has_tests_dir or has_test_files or has_js_tests:
        platforms.add("unit")

    return platforms


# ── gate config reading ──────────────────────────────────────────────


DEFAULT_GATE_CONFIG = {
    "server_start_cmd": "",
    "server_health_url": "",
    "server_timeout": 30,
    "gate_overrides": {},
    "mobile_test_framework": "",
    "mobile_build_cmd": "",
    "mobile_detox_config": "ios.sim.debug",
}

DEFAULT_BLOCKING = {
    "unit": True,
    "integration": True,
    "e2e-web": True,
    "e2e-mobile": True,
    "api": True,
    "load": False,
}


#: A value that is still the TEMPLATE's placeholder, not a setting. The
#: extraction patterns take everything after the label, so
#: `templates/test_plan.md`'s own
#: `- Mobile build command: [e.g., \`npx detox build -c ios.sim.debug\` — skip
#: if omitted]` was read as a VALUE and then EXECUTED: measured out of the box,
#: `_run(['[e.g.,', '`npx', 'detox', ...])` exited 127 and the e2e-mobile gate
#: returned a blocking `fail` — with a Detox build command, for a Maestro
#: project, whose suite then never ran. `mobile_detox_config` became `'[e.g.,'`
#: and `mobile_test_framework` became `'[maestro/detox'` the same way.
#:
#: Reported, not silently dropped: an unfilled plan is something its author
#: should hear about, and this gate already treats silence as a defect class.
_PLACEHOLDER_RE = re.compile(r"^\s*[\[<]|\be\.g\.", re.IGNORECASE)


def _unfilled(value: str) -> bool:
    """Whether a config value is still the template's placeholder."""
    return bool(value) and bool(_PLACEHOLDER_RE.search(value))


def _undecorate(cell: str) -> str:
    """A Gate Overrides cell with markdown emphasis stripped, lower-cased.

    `` `no` `` is how this repository's own prose writes a literal value, and
    both readers must agree about what it means. See the call site.
    """
    return cell.strip().strip("`'\"*_").strip().lower()


def read_gate_config(project_path: Path) -> dict:
    """Read gate configuration from docs/test_plan.md.

    Looks for a '## Verify Gates Configuration' section and parses:
    - Server start command
    - Server health URL
    - Server startup timeout
    - Gate Overrides table
    """
    test_plan = project_path / "docs" / "test_plan.md"
    if not test_plan.exists():
        return dict(DEFAULT_GATE_CONFIG)

    content = _read_file_safe(test_plan)
    if "## Verify Gates Configuration" not in content:
        return dict(DEFAULT_GATE_CONFIG)

    # Extract section
    section_match = re.search(
        r"## Verify Gates Configuration\n(.*?)(?=\n## |\Z)", content, re.DOTALL
    )
    if not section_match:
        return dict(DEFAULT_GATE_CONFIG)
    section = section_match.group(1)

    #: Values that are still the template's placeholders. Collected so the
    #: consumer can say the plan is unfilled instead of acting on `[e.g., …]`.
    unfilled: list[str] = []
    config = dict(DEFAULT_GATE_CONFIG)

    def _set(key: str, value: str) -> None:
        """Store `value` under `key`, or record it as an unfilled placeholder.

        EVERY extracted string value goes through this. The first version of
        the guard was applied to the three `mobile_*` fields by hand and left
        `server_start_cmd` and `server_health_url` out — the two that reach
        `scripts/gate_server.sh`, which runs `eval "$START_CMD"`. Measured on
        the verbatim shipped template: both were truthy, so `run_gate_api` and
        `run_gate_e2e_web` took the `_run_with_server` branch and handed
        `[e.g., `npm run dev` or `uvicorn main:app`]` to that eval, where
        COMMAND SUBSTITUTION executed the backticked contents, the test command
        never ran, and the gate returned `fail` with `blocking=True`. Strictly
        worse than the `_run(argv)` case the guard was written for, in the same
        file, ten lines above the fix.

        A future field is covered by using this rather than by remembering to.
        """
        value = (value or "").strip()
        if _unfilled(value):
            unfilled.append(f"{key}={value!r}")
            return
        if value:
            config[key] = value

    # Parse fields
    cmd_match = re.search(r"Server start command:\s*(?:`([^`]+)`|(\S.+))", section)
    if cmd_match:
        _set("server_start_cmd", cmd_match.group(1) or cmd_match.group(2) or "")

    url_match = re.search(r"Server health URL:\s*(?:`([^`]+)`|(\S.+))", section)
    if url_match:
        _set("server_health_url", url_match.group(1) or url_match.group(2) or "")

    timeout_match = re.search(r"Server startup timeout:\s*(\d+)", section)
    if timeout_match:
        config["server_timeout"] = int(timeout_match.group(1))

    # Parse mobile fields
    mobile_fw_match = re.search(r"Mobile test framework:\s*(?:`([^`]+)`|(\S+))", section)
    if mobile_fw_match:
        _set("mobile_test_framework",
             (mobile_fw_match.group(1) or mobile_fw_match.group(2) or "").lower())

    mobile_build_match = re.search(r"Mobile build command:\s*(?:`([^`]+)`|(\S.+))", section)
    if mobile_build_match:
        _set("mobile_build_cmd",
             mobile_build_match.group(1) or mobile_build_match.group(2) or "")

    detox_cfg_match = re.search(r"Mobile Detox config:\s*(?:`([^`]+)`|(\S+))", section)
    if detox_cfg_match:
        _set("mobile_detox_config",
             detox_cfg_match.group(1) or detox_cfg_match.group(2) or "")

    config["unfilled_placeholders"] = unfilled

    # Parse Gate Overrides table
    overrides: dict[str, dict] = {}
    #: Rows that LOOK like an override and are not parsed as one. `| e2e-mobile
    #: | no |` has two columns, so `len(cols) >= 3` drops it: the author wrote a
    #: negative, the gate ran anyway and the checkpoint blocked, with nothing
    #: anywhere saying the row had been ignored. The row is still NOT honoured —
    #: widening what may disable a blocking gate is the direction that licenses
    #: a false pass — but "computed and empty" must not look like "could not
    #: compute", so it is reported.
    malformed: list[str] = []
    # The rows, WITH their position. The table is the contiguous `|`-run that
    # follows a `Gate Overrides` HEADING — not "the section's first table",
    # which was the first attempt at this and was wrong in the other
    # direction: a project whose gates section opens with a `### Devices`
    # table had its real `### Gate Overrides` rows ignored entirely, so a gate
    # the author DISABLED ran anyway and the checkpoint kept the e2e
    # requirement — blocking work the author had exempted. Keying on the
    # heading is the only rule that scopes both ways.
    #
    # If no such heading exists, every table in the section is eligible, which
    # is the pre-heading behaviour and keeps an older `test_plan.md` working.
    table_lines: list[tuple[str, bool]] = []
    has_heading = re.search(r"^#{2,6}\s+Gate Overrides\b", section,
                            re.MULTILINE | re.IGNORECASE) is not None
    in_first_table = not has_heading
    seen_table = False
    under_heading = not has_heading
    for raw in section.split("\n"):
        if re.match(r"^#{2,6}\s+", raw):
            under_heading = bool(re.match(
                r"^#{2,6}\s+Gate Overrides\b", raw, re.IGNORECASE))
            seen_table = False
            in_first_table = False
            continue
        match = re.match(r"^\|(.+)\|$", raw)
        if match is None:
            if in_first_table:
                in_first_table = False
            continue
        if not seen_table:
            seen_table = True
            in_first_table = under_heading
        table_lines.append((match.group(1), in_first_table))
    for line, in_table in table_lines:
        cols = [c.strip() for c in line.split("|")]
        # Only a row whose first cell NAMES A GATE this kit has. The first
        # version keyed on "two columns and not a separator", with a skip-list
        # of `("gate","---","----","")` that no alignment form matches — so
        # `| :--- | :--- |`, `| Device | Status |` and `| Pixel 7 | ok |` all
        # produced "a row this kit cannot read and has IGNORED", a false claim
        # about a GFM separator and about unrelated prose tables that happen to
        # live in the same section. A 1-column row (`| e2e-mobile |`) was
        # meanwhile silent in both branches, which is the gap the report exists
        # to close.
        # `_undecorate` on column 0 TOO. Applying it to columns 1 and 2 only —
        # with the rationale that "`` `no` `` is how this repository's own prose
        # writes a literal value, and both readers must agree" — and declining
        # it for the gate NAME meant `| `e2e-mobile` | no | yes |` was stored
        # under the key '`e2e-mobile`', so `overrides.get("e2e-mobile")` was
        # `{}`: the runner ran the gate, the checkpoint left the requirement in
        # force, and NOTHING warned. Measured end-to-end: the plain row WARNs
        # and relaxes, the backticked and bolded rows exit 1 with no mention
        # that a row was ignored. "Computed and empty" was byte-identical to
        # "could not compute", on exactly the decoration conceded two columns
        # over.
        #
        # `1 <= len(cols)` and `len(cols) < 3` were both tautologies here —
        # `re.findall(r"^\|(.+)\|$")` guarantees at least one column, and the
        # upper bound is already `<= 2`.
        name_cell = _undecorate(cols[0]) if cols else ""
        # Only inside the Gate Overrides TABLE, not anywhere in the section.
        # `load`, `unit`, `api` and `integration` are ordinary English words, so
        # a timings table in the same section (`| Gate | p95 |` / `| load |
        # 1.2s |`) was reported as "a row this kit cannot read and has IGNORED
        # … The gate's setting is unchanged" — a false claim about a row that
        # is not an override at all. The table is the contiguous run of `|`
        # lines that begins at the header; a blank line ends it.
        if (in_table and len(cols) <= 2 and name_cell in GATE_REGISTRY):
            malformed.append(f"| {' | '.join(cols)} |")
        # `in_table` on THIS branch too. The previous commit added the flag to
        # scope the malformed REPORT to the overrides table and left the
        # override PARSE unscoped — one branch below the one it fixed, the same
        # widen-one-half-of-a-pair mistake it was written to correct. Measured
        # end-to-end: a `### Gate timings` table carrying
        # `| e2e-mobile | 190s | 240s |` set `enabled=False` for `e2e-mobile`
        # AND for `unit`, with no malformed report, on a project whose Gate
        # Overrides table says `yes` for both. The blocking gate then skipped
        # ("Disabled by gate_overrides in test_plan.md") and the checkpoint
        # relaxed the e2e requirement, so a UI issue with no e2e test at all
        # exited 0 — against exit 1 for the byte-identical project without the
        # timings table. Any 3+-column row whose first cell names a gate did
        # it: p95 budgets, per-gate timeouts, owners.
        if (in_table and len(cols) >= 3
                and name_cell not in ("gate", "---", "----", "")):
            # Skip separator rows
            if cols[0].startswith("-"):
                continue
            gate_name = name_cell
            # Decoration stripped HERE, in the runner, so both readers agree.
            # `verify_checkpoint._e2e_gate_disabled` added `.strip("`'\"")` on
            # its side only, which created the asymmetry that licenses a false
            # pass: measured, `| e2e-mobile | `yes` | yes |` left the runner's
            # `enabled` False (gate SKIPS) while the checkpoint read it as an
            # affirmative and RELAXED the e2e requirement — exit 0 on a UI issue
            # with no e2e test. Same for `"yes"`, `` `true` `` and `` `1` ``.
            # The rationale round 5 gave for stripping on the checkpoint side
            # ("a module that concedes decoration twice cannot decline it here")
            # applies identically to the affirmative, and declining it there is
            # the direction that licenses a false pass rather than a nag.
            enabled_raw = _undecorate(cols[1]) if len(cols) > 1 else "yes"
            blocking_raw = _undecorate(cols[2]) if len(cols) > 2 else "yes"
            overrides[gate_name] = {
                "enabled": enabled_raw in ("yes", "true", "1"),
                "blocking": blocking_raw in ("yes", "true", "1"),
                # The cell as written. `enabled` collapses every
                # non-affirmative value to False, which is right for a gate
                # runner deciding whether to run, and wrong for a caller
                # deciding whether the project SAID to turn something off —
                # `verify_checkpoint._e2e_gate_disabled` needs the difference
                # between `no` and an empty or unrecognised cell (ISSUE-146).
                "enabled_raw": enabled_raw,
            }
    config["gate_overrides"] = overrides
    config["gate_override_malformed"] = malformed

    return config


# ── gate server helper ───────────────────────────────────────────────


def _gate_server_path() -> Path:
    """Path to gate_server.sh."""
    return Path(__file__).resolve().parent / "gate_server.sh"


def _run_with_server(
    project_path: Path,
    config: dict,
    test_cmd: str,
    timeout: int = 120,
) -> subprocess.CompletedProcess:
    """Run a test command with server lifecycle managed by gate_server.sh."""
    server_sh = _gate_server_path()
    if not server_sh.exists():
        mock = subprocess.CompletedProcess([], 127)
        mock.stdout = ""
        mock.stderr = "gate_server.sh not found"
        return mock

    cmd = [
        "bash",
        str(server_sh),
        "--start-cmd",
        config.get("server_start_cmd", ""),
        "--health-url",
        config.get("server_health_url", ""),
        "--test-cmd",
        test_cmd,
        "--timeout",
        str(config.get("server_timeout", 30)),
        "--cwd",
        str(project_path),
    ]
    return _run(cmd, timeout=timeout)


# ── individual gate runners ──────────────────────────────────────────


def _declares_js_test_script(pp: Path) -> bool:
    """Whether `package.json` declares `scripts.test` — the JS signal
    `verify_checkpoint._detect_test_runners` uses."""
    try:
        data = json.loads((pp / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    scripts = data.get("scripts") if isinstance(data, dict) else None
    if not isinstance(scripts, dict) or "test" not in scripts:
        return False
    # Review round 4: `npm init`'s placeholder, or an empty script, is not a
    # test runner — a Python project with a stub package.json keeps pytest.
    cmd = scripts["test"]
    return isinstance(cmd, str) and bool(cmd.strip()) \
        and "no test specified" not in cmd


def tests_dir_signals_python(pp: Path) -> bool:
    """ISSUE-169: whether `pp/tests/` is a Python signal.

    Without a declared JS test runner, any `tests/` directory is (0.13.1's
    rule, unchanged), and so does a project with Python packaging or pytest
    configuration at its root. Otherwise only a `tests/` that holds a Python
    TEST MODULE (`test_*.py` / `*_test.py`, outside `node_modules` and
    Python environments) is: JS repos routinely have `tests/`
    (`tests/integration/x.test.ts`, a fixture-generating `gen_data.py`, a
    stray `conftest.py`), and pytest then collected nothing and failed a JS
    suite that passes. A mixed project's Python tests under `tests/` still
    count, whatever packaging metadata it has or lacks. Both the unit gate
    and the ship smoke reach this through `python_test_signal`.
    """
    tests = pp / "tests"
    if not tests.is_dir():
        return False
    if not _declares_js_test_script(pp):
        return True
    # Review round 2: any Python packaging or pytest configuration at the
    # root keeps 0.13.1's rule — such a project may name its modules
    # through `python_files` (`check_*.py`), and the JS-only projects this
    # issue measured have none of these files.
    # ISSUE-172: `setup.py` is not in that list. It cannot carry
    # `python_files` (pytest reads its config only from the ini files,
    # `pyproject.toml`, `setup.cfg`, `tox.ini` or `conftest.py`), so beside
    # a JS runner it lent a JS-only `tests/` a Python reading that pytest
    # itself could not collect from.
    if any((pp / name).exists() for name in _PYTHON_PROJECT_FILES) \
            or any(pp.glob("requirements*.txt")) \
            or (pp / "requirements").is_dir():
        return True
    return _holds_python_test_module(tests)


_PYTHON_PROJECT_FILES = ("setup.cfg", "pytest.ini", ".pytest.ini",
                         "pytest.toml", ".pytest.toml", "tox.ini", "Pipfile",
                         "conftest.py")
_NOT_PROJECT_DIRS = frozenset({"node_modules", "__pycache__", "site-packages"})


def _holds_python_test_module(top: Path) -> bool:
    """Whether `top` holds a `test_*.py` / `*_test.py` outside
    `node_modules`, `site-packages`, dot-folders and Python environments — a folder with
    `pyvenv.cfg` (virtualenv) or `conda-meta/` (conda), whatever its name
    (review round 2: `tests/env/` can be a real test package).

    Pruned before descending (review round 3): a JS-only `tests/` never
    matches, so the walk must not pay for a nested `node_modules`.
    """
    for dirpath, dirnames, filenames in os.walk(top):
        d = Path(dirpath)
        dirnames[:] = [n for n in dirnames
                       if n not in _NOT_PROJECT_DIRS and not n.startswith(".")
                       and not (d / n / "pyvenv.cfg").exists()
                       and not (d / n / "conda-meta").is_dir()]
        if any(f.endswith(".py")
               and (f.startswith("test_") or f.endswith("_test.py"))
               for f in filenames):
            return True
    return False


def python_test_signal(pp: Path) -> bool:
    """ISSUE-170: whether to run pytest — the decision the unit gate and the
    ship smoke share: `pyproject.toml`, a root `test_*.py`, or a `tests/`
    that `tests_dir_signals_python` reads as Python.

    `setup.py` is deliberately absent, as it always was from the gate: a
    `setup.py` beside a JS suite (`npm test`) is not a Python test suite,
    and counting it made pytest collect nothing and fail a good tree
    (PR #209 review: every attempt to count it here regressed a layout
    0.13.2's gate ran under `npm test`). The smoke adds `setup.py` only
    when there is no `package.json`, where 0.13.2 ran pytest for it.
    """
    return ((pp / "pyproject.toml").exists() or any(pp.glob("test_*.py"))
            or tests_dir_signals_python(pp))


def run_gate_unit(project_path: Path, **_kwargs) -> GateResult:
    """Run unit tests (pytest or npm test)."""
    start = time.monotonic()
    pp = project_path

    # Decide: pytest or npm test (ISSUE-170: `python_test_signal`, shared
    # with the ship smoke).
    pkg_json = pp / "package.json"
    if python_test_signal(pp):
        interp = resolve_interpreter(pp)
        if interp.refusal:
            return GateResult(
                gate="unit",
                status="fail",
                blocking=True,
                output=_interpreter_refusal_output(interp),
                duration_s=time.monotonic() - start,
                interpreter=interp.provenance,
            )
        result = _run(
            [*interp.argv, "-m", "pytest", "-q", "--tb=short"],
            timeout=_test_timeout(),
            cwd=str(pp),
        )
        provenance = interp.provenance
    elif pkg_json.exists():
        # Before spawning, not after timing out: a watch command consumes the
        # full `_test_timeout()` and then reports a timeout that does not name
        # the cause.
        watch_refusal = npm_watch_mode_refusal(pp)
        if watch_refusal is not None:
            return GateResult(
                gate="unit",
                status="fail",
                blocking=True,
                output=watch_refusal,
                duration_s=time.monotonic() - start,
            )
        result = _run(["npm", "test"], timeout=_test_timeout(), cwd=str(pp))
        provenance = ""
    else:
        return GateResult(
            gate="unit",
            status="skip",
            blocking=True,
            output="No test framework detected",
            duration_s=time.monotonic() - start,
        )

    output = _tail(result.stdout + "\n" + result.stderr)
    status = "pass" if result.returncode == 0 else "fail"
    return GateResult(
        gate="unit",
        status=status,
        blocking=True,
        output=output,
        duration_s=time.monotonic() - start,
        interpreter=provenance,
    )


def run_gate_integration(project_path: Path, **_kwargs) -> GateResult:
    """Run integration tests (pytest -m integration, optionally with docker-compose)."""
    start = time.monotonic()
    pp = project_path

    interp = resolve_interpreter(pp)
    if interp.refusal:
        return GateResult(
            gate="integration",
            status="fail",
            blocking=True,
            output=_interpreter_refusal_output(interp),
            duration_s=time.monotonic() - start,
            interpreter=interp.provenance,
        )

    # Check if there are integration-marked tests
    collect = _run(
        [*interp.argv, "-m", "pytest", "--collect-only", "-q", "-m", "integration"],
        timeout=30,
        cwd=str(pp),
    )
    # `returncode == 5` ONLY. Exit 5 is pytest's documented
    # NO_TESTS_COLLECTED and it cannot coexist with an error: a collection
    # failure is 2 (INTERRUPTED), 3 or 4. The previous version ORed in two
    # UNGATED substring tests, and pytest prints `no tests collected
    # (1 deselected), 1 error` at rc 2 when the only integration-marked module
    # fails to import — so a project whose integration suite is BROKEN was
    # reported `skip` on a blocking gate, which is a pass.
    #
    # Measured, four cases: no integration tests rc 5; tests present rc 0;
    # the integration module errors rc 2 with the substring present; a
    # NON-integration module errors rc 2 without it. Only the first is "no
    # subject". The commit that added those substrings said in its own message
    # that exit 2 is "deliberately NOT read as 'no subject' … that conflation
    # is the defect ISSUE-150 carries for the api gate, and this branch must
    # not reproduce it" — and then reproduced it.
    # pytest itself could not RUN. This is the symptom the previous version
    # tried to pre-empt with a layout heuristic — `pyproject.toml` or `tests/`
    # or `test_*.py` — and a layout heuristic is a BUILD-SYSTEM test, not a
    # has-tests test. Measured, four projects whose integration suite pytest
    # finds and collects (`rc 0, 1 test collected`) were declared "No Python
    # project detected" and the BLOCKING gate returned `skip`, which is a pass:
    # `setup.py` + `test/` (no s), `requirements.txt` + `integration/`,
    # `setup.cfg` + `src/pkg/tests/`, and — the sharp one — a `setup.py`
    # project whose integration suite FAILS. pytest answers correctly for all
    # four; the guess did not.
    #
    # So ask the oracle and key on its actual failure. `_run` maps an OSError
    # to 127 and a timeout to 124, and a missing pytest comes back as rc 1 with
    # `No module named pytest` — none of which is a verdict about the project.
    _collect_output = (collect.stdout + collect.stderr).lower()
    if (collect.returncode == 127
            or "no module named pytest" in _collect_output
            or "command not found" in _collect_output):
        return GateResult(
            gate="integration",
            status="skip",
            blocking=True,
            output=("pytest could not be run in this project, so this gate "
                    "cannot say whether it has `pytest -m integration` tests: "
                    + (collect.stderr or collect.stdout).strip().splitlines()[-1]
                    if (collect.stderr or collect.stdout).strip() else
                    "pytest could not be run in this project"),
            duration_s=time.monotonic() - start,
            interpreter=interp.provenance,
        )
    if collect.returncode == 5:
        return GateResult(
            gate="integration",
            status="skip",
            blocking=True,
            output="No integration tests found",
            duration_s=time.monotonic() - start,
            # Review fix (PR #157): this SKIP is DECIDED by the resolved
            # interpreter's `--collect-only`, so it is a verdict about that
            # interpreter and has to say which one. Printed blank it reads as
            # "nothing ran", when what happened is "this interpreter collected
            # nothing" — a different claim, and the one a reader bisecting a
            # drifted venv needs.
            interpreter=interp.provenance,
        )

    has_compose = (pp / "docker-compose.yml").exists() or (pp / "docker-compose.yaml").exists()

    if has_compose:
        # Start services
        _run(["docker", "compose", "up", "-d"], timeout=60, cwd=str(pp))
        result = _run(
            [*interp.argv, "-m", "pytest", "-q", "--tb=short", "-m", "integration"],
            timeout=120,
            cwd=str(pp),
        )
        _run(["docker", "compose", "down"], timeout=30, cwd=str(pp))
    else:
        result = _run(
            [*interp.argv, "-m", "pytest", "-q", "--tb=short", "-m", "integration"],
            timeout=120,
            cwd=str(pp),
        )

    output = _tail(result.stdout + "\n" + result.stderr)
    status = "pass" if result.returncode == 0 else "fail"
    return GateResult(
        gate="integration",
        status=status,
        blocking=True,
        output=output,
        duration_s=time.monotonic() - start,
        interpreter=interp.provenance,
    )


def run_gate_e2e_web(project_path: Path, config: dict | None = None, **_kwargs) -> GateResult:
    """Run web E2E tests via Playwright."""
    start = time.monotonic()
    pp = project_path
    config = config or {}

    # Check for e2e directory
    e2e_dir = pp / "tests" / "e2e"
    if not e2e_dir.is_dir():
        return GateResult(
            gate="e2e-web",
            status="skip",
            blocking=True,
            output="No tests/e2e/ directory found",
            duration_s=time.monotonic() - start,
        )

    # Check Playwright is installed — auto-install if missing
    if not _ensure_tool(
        "Playwright",
        ["npx", "playwright", "--version"],
        [
            ("npm", ["npm", "install", "-D", "@playwright/test"]),
            ("browsers", ["npx", "playwright", "install", "--with-deps"]),
        ],
        project_path=pp,
    ):
        return GateResult(
            gate="e2e-web",
            status="skip",
            blocking=True,
            output="Playwright not installed and auto-install failed",
            duration_s=time.monotonic() - start,
        )

    # Run with server if config provides start cmd
    if config.get("server_start_cmd") and config.get("server_health_url"):
        result = _run_with_server(pp, config, "npx playwright test", timeout=180)
    else:
        result = _run(["npx", "playwright", "test"], timeout=180, cwd=str(pp))

    output = _tail(result.stdout + "\n" + result.stderr)
    status = "pass" if result.returncode == 0 else "fail"
    return GateResult(
        gate="e2e-web",
        status=status,
        blocking=True,
        output=output,
        duration_s=time.monotonic() - start,
    )


def _check_mobile_device() -> tuple[str, str]:
    """Check for running simulator/emulator.

    Returns (platform, device_info) or ("", "") if none found.
    platform: "ios" | "android" | ""
    """
    # Check iOS simulator (macOS only)
    if sys.platform == "darwin":
        result = _run(["xcrun", "simctl", "list", "devices", "booted"], timeout=10)
        if result.returncode == 0:
            for line in result.stdout.splitlines():
                line = line.strip()
                if line and "Booted" in line:
                    return ("ios", line)

    # Check Android emulator
    result = _run(["adb", "devices"], timeout=10)
    if result.returncode == 0:
        for line in result.stdout.splitlines():
            line = line.strip()
            if line and not line.startswith("List") and "device" in line:
                return ("android", line)

    return ("", "")


def _find_available_ios_simulator() -> str:
    """Find an available (Shutdown) iOS simulator UDID.

    Prefers iPhone simulators with the highest runtime version.
    Returns UDID string or "" if none found.
    """
    if sys.platform != "darwin":
        return ""
    result = _run(["xcrun", "simctl", "list", "devices", "available", "-j"], timeout=10)
    if result.returncode != 0:
        return ""
    try:
        data = json.loads(result.stdout)
    except (json.JSONDecodeError, ValueError):
        return ""

    # Collect all available, shutdown devices — prefer iPhones
    candidates: list[tuple[str, str, str]] = []  # (runtime, name, udid)
    for runtime, devices in data.get("devices", {}).items():
        for dev in devices:
            if dev.get("isAvailable") and dev.get("state") == "Shutdown":
                candidates.append((runtime, dev.get("name", ""), dev.get("udid", "")))

    if not candidates:
        return ""

    # Sort: prefer iPhone, then highest runtime (lexicographic works for version strings)
    iphones = [c for c in candidates if "iPhone" in c[1]]
    pool = iphones if iphones else candidates
    pool.sort(key=lambda c: c[0], reverse=True)
    return pool[0][2]


def _find_available_android_avd() -> str:
    """Find an available Android AVD name.

    Returns AVD name or "" if none found.
    """
    if not shutil.which("emulator"):
        return ""
    result = _run(["emulator", "-list-avds"], timeout=10)
    if result.returncode != 0:
        return ""
    avds = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    return avds[0] if avds else ""


def _boot_mobile_device() -> tuple[str, str]:
    """Attempt to boot a simulator/emulator automatically.

    Tries iOS first (macOS), then Android.
    Returns (platform, device_info) or ("", "") if boot failed.
    """
    # Try iOS simulator
    udid = _find_available_ios_simulator()
    if udid:
        boot = _run(["xcrun", "simctl", "boot", udid], timeout=30)
        if boot.returncode == 0:
            # Wait briefly for simulator to become ready
            time.sleep(3)
            return ("ios", f"Auto-booted simulator {udid}")

    # Try Android emulator
    avd = _find_available_android_avd()
    if avd:
        # Launch emulator in background (-no-window for CI, -no-audio to avoid issues)
        try:
            subprocess.Popen(
                ["emulator", "-avd", avd, "-no-audio", "-no-window"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except FileNotFoundError:
            return ("", "")
        # Wait for device to come online
        wait = _run(["adb", "wait-for-device"], timeout=60)
        if wait.returncode == 0:
            # Extra wait for boot animation to finish
            _run(
                ["adb", "shell", "getprop", "sys.boot_completed"],
                timeout=60,
            )
            time.sleep(5)
            return ("android", f"Auto-booted AVD {avd}")

    return ("", "")


def _detect_mobile_framework(
    project_path: Path, config: dict | None = None
) -> str:
    """Detect mobile test framework: 'maestro', 'detox', or ''.

    Priority:
    1. Explicit config from test_plan.md (mobile_test_framework)
    2. A Maestro FLOW anywhere under `e2e/` or `.maestro/` → maestro.
       "A flow" is `scripts/mobile_e2e.py`'s answer, not a file extension: it
       declares `appId:` and does not sit under `node_modules/` or another
       non-project directory. Keying on the extension alone reclassified a
       Detox project as Maestro the moment it gained an `e2e/fixtures/*.yaml`,
       and treated `.maestro/config.yaml` — Maestro's own workspace config,
       which contains no flow — as one.
    3. e2e/*.test.ts or e2e/*.test.js → detox
    4. '' if nothing found
    """
    config = config or {}
    explicit = config.get("mobile_test_framework", "")
    if explicit in ("maestro", "detox"):
        return explicit

    # The flow definition is IMPORTED, never re-typed (ISSUE-146 / SPEC-146).
    # `verify_checkpoint.py` classified a mobile e2e test one way and this
    # function another, and the disagreement meant a BLOCKING checkpoint
    # rejected the Maestro flow this gate would have run. A duplicated oracle
    # drifts; this repo has the same note on `_pytest_prefix` and
    # `_npm_watch_mode_refusal`.
    #
    # WIDENING, deliberately (SPEC-146 Migration step 2): this globbed
    # `e2e/*.yaml` and `e2e/*.yml` at the top level only. Measured, it returned
    # `''` for `.maestro/chat.yaml` and for `e2e/flows/chat.yaml` — both
    # ordinary places to keep a flow, and `.maestro/` is Maestro's own default.
    # The shared oracle recognises both, so this gate now detects them too.
    # READABLE flows only. `flows_under` used to keep every state except
    # `not-a-flow`, so `unreadable` counted: an ordinary Detox project with one
    # stale dangling symlink (`e2e/old.yaml -> deleted.yaml`) was classified
    # `maestro` and the runner became `maestro test e2e` instead of
    # `npx detox test` — measured on 3.12 and 3.13 alike, and a `chmod 000`
    # fixture did the same. A file this function could not read is not evidence
    # of which framework the project uses.
    if mobile_e2e.flows_under(project_path):
        return "maestro"

    # No `e2e_dir.is_dir()` check. Round 5 left `if not e2e_dir.is_dir():
    # return ""` immediately above `return ""` — a guard that cannot change the
    # answer, which this repo forbids — and it was the ONLY line that raised
    # out of this blocking gate: `Path.is_dir()` propagates `PermissionError`
    # on 3.12 and 3.13 alike, so an unreadable project root crashed
    # `run_gate_e2e_mobile` with a traceback BEFORE the "could not look"
    # reporting that was added in the same commit could run.
    if _detox_tests(project_path):
        return "detox"
    return ""


#: Detox detection, widened to match Maestro's. The Maestro half was widened to
#: any depth and this one was left at `project_path / "e2e"`, so the SAME
#: monorepo was RUN for Maestro (`apps/mobile/e2e/x.yaml`) and SKIPped for
#: Detox (`apps/mobile/e2e/chat.test.ts`) — and a skipped blocking gate is a
#: pass. The README's new paragraph says detection is "anywhere in the
#: project"; for one of the two frameworks that was not true.
_DETOX_SUFFIXES = (".test.ts", ".test.js", ".test.tsx", ".test.jsx")


def _detox_tests(project_path: Path) -> list[Path]:
    """Detox specs anywhere under an `e2e/` directory in the project.

    Walks through `mobile_e2e.bounded_walk`, which carries the dir-count and
    wall-clock bounds, the ancestor cycle guard and the folded exclusion
    vocabulary. This function used to copy three of those four and omit both
    bounds, so a blocking gate's bounded flow walk handed off to an unbounded
    sibling on the same tree: measured on the fan-out the bounds exist for,
    `flows_under` stopped at 10.0 s while this one took 24.6 s at 10 levels,
    265.9 s at 12 and did not return at 14.
    """
    out: list[Path] = []
    for here, _dirnames, filenames in mobile_e2e.bounded_walk(project_path):
        relative_parts = [part.lower()
                          for part in here.relative_to(project_path).parts]
        if "e2e" not in relative_parts:
            continue
        for name in filenames:
            if not name.endswith(_DETOX_SUFFIXES):
                continue
            # CONTAINMENT, one predicate for both halves.
            relative = str((here / name).relative_to(project_path))
            if not mobile_e2e._within(project_path, relative):
                continue
            out.append(here / name)
    return sorted(out)

def run_gate_e2e_mobile(
    project_path: Path, config: dict | None = None, **_kwargs
) -> GateResult:
    """Run mobile E2E tests via Maestro or Detox."""
    start = time.monotonic()
    pp = project_path
    config = config or {}

    # 1. Detect framework
    # Forget any previous invocation's walks before the first one here, so
    # `scan_was_truncated()` answers about THIS gate run. The reset used to
    # live inside `bounded_walk`, which meant the second walk erased the
    # first's record.
    mobile_e2e.reset_scan_state()

    # An unfilled `docs/test_plan.md` is REPORTED, not only recorded:
    # computing a list and discarding it is the defect this module has been
    # bitten by twice. Defined before the first return that carries it.
    unfilled = config.get("unfilled_placeholders") or []
    unfilled_note = ""
    if unfilled:
        unfilled_note = (
            f" — note: docs/test_plan.md still carries the template's "
            f"placeholder for {', '.join(sorted(unfilled)[:3])}"
            + (f" and {len(unfilled) - 3} more" if len(unfilled) > 3 else "")
            + ", so those settings were IGNORED rather than acted on")

    framework = _detect_mobile_framework(pp, config)
    if not framework:
        # "None found" and "could not look" are different answers, and this
        # gate is BLOCKING — a skip here is a pass. Measured: `chmod 000` on an
        # `e2e/flows/` holding an asserting flow produced `flows_under == []`
        # and this message, which reads as "this project has no mobile test".
        # A flow-shaped file that could not be READ is reported for the same
        # reason `read_flow` has an `unreadable` state at all.
        unreadable, blind = mobile_e2e.unreadable_under(pp)
        qualifier = ""
        truncated = mobile_e2e.scan_was_truncated()
        if truncated:
            # "No mobile test files found" is a claim this gate cannot make
            # about a tree it did not finish reading, and a `skip` on a
            # BLOCKING gate is a pass.
            qualifier += (f" — the scan did NOT complete ({truncated}), so "
                          f"this is not a statement that the project has no "
                          f"mobile test")
        if blind:
            qualifier += (
                f" — {len(blind)} director{'y' if len(blind) == 1 else 'ies'} "
                f"could not be entered, so this gate cannot say whether a flow "
                f"is in {'it' if len(blind) == 1 else 'them'}: "
                + ", ".join(f"{d}/" for d in blind[:4])
                + (f" and {len(blind) - 4} more" if len(blind) > 4 else ""))
        if unreadable:
            qualifier += (
                " — flow-shaped file(s) that could not be read: "
                + ", ".join(str(f.relative_to(pp)) for f in unreadable[:4])
                + (f" and {len(unreadable) - 4} more"
                   if len(unreadable) > 4 else ""))
        return GateResult(
            gate="e2e-mobile",
            status="skip",
            blocking=True,
            output=("No mobile test files found (a Maestro flow declaring "
                    "`appId:` under e2e/, .maestro/ or maestro/, or e2e/*.test.ts for "
                    "Detox)" + qualifier + unfilled_note),
            duration_s=time.monotonic() - start,
        )

    # 2. Check CLI availability — auto-install if missing
    if framework == "maestro":
        maestro_install: list[tuple[str, list[str]]] = []
        if sys.platform == "darwin":
            maestro_install.append(("brew", ["brew", "install", "maestro"]))
        if not _ensure_tool("Maestro", ["maestro", "--version"], maestro_install):
            return GateResult(
                gate="e2e-mobile",
                status="skip",
                blocking=True,
                output="Maestro CLI not installed and auto-install failed",
                duration_s=time.monotonic() - start,
            )
    elif framework == "detox":
        if not _ensure_tool(
            "Detox",
            ["npx", "detox", "--version"],
            [("npm", ["npm", "install", "-D", "detox"])],
            project_path=pp,
        ):
            return GateResult(
                gate="e2e-mobile",
                status="skip",
                blocking=True,
                output="Detox not installed and auto-install failed",
                duration_s=time.monotonic() - start,
            )

    # 3. Check for running simulator/emulator — auto-boot if none found
    platform, device_info = _check_mobile_device()
    if not platform:
        platform, device_info = _boot_mobile_device()
        if not platform:
            return GateResult(
                gate="e2e-mobile",
                status="skip",
                blocking=True,
                output="No booted simulator/emulator found and auto-boot failed. "
                "Install a simulator (Xcode) or emulator (Android SDK) first.",
                duration_s=time.monotonic() - start,
            )

    # 4. Run build command if configured
    build_cmd = config.get("mobile_build_cmd", "")
    if build_cmd:
        build_result = _run(build_cmd.split(), timeout=300, cwd=str(pp))
        if build_result.returncode != 0:
            output = _tail(build_result.stdout + "\n" + build_result.stderr)
            return GateResult(
                gate="e2e-mobile",
                status="fail",
                blocking=True,
                output=f"Build failed: {output}",
                duration_s=time.monotonic() - start,
            )

    # 5. Run tests
    roots: list[str] = []
    if framework == "maestro":
        # The directories the flows are actually in, from the same oracle the
        # detection used. This was the literal `e2e/`, so widening detection to
        # `.maestro/` turned a `.maestro/`-only project from SKIP into a
        # blocking FAIL: the runner was pointed at a directory that does not
        # exist, in a layout this kit's own failure message recommends.
        roots = mobile_e2e.flow_roots(pp) or ["e2e"]
        result = _run(["maestro", "test", *roots], timeout=300, cwd=str(pp))
    else:
        detox_config = config.get("mobile_detox_config", "ios.sim.debug")
        result = _run(
            ["npx", "detox", "test", "-c", detox_config, "--cleanup"],
            timeout=300,
            cwd=str(pp),
        )

    output = _tail(result.stdout + "\n" + result.stderr)
    status = "pass" if result.returncode == 0 else "fail"
    # The SAME truncation check on the path where a flow WAS found. It used to
    # reach the operator only through `unreadable_under`, which this function
    # calls only in the `not framework` branch — so a scan that stopped early
    # and still found something ran a PARTIAL suite and reported `pass`.
    # Measured on a 5 748-directory monorepo with one asserting flow in the
    # first-enumerated area and one in the last: `flow_roots` returned the
    # first alone, `maestro test` was pointed at it, and nothing said the other
    # was never executed — and which one survived was decided by `os.scandir`
    # order, so the blocking gate's subject was nondeterministic.
    #
    # `warn`, not `fail`: the flows that WERE found really did run, and failing
    # a project for being large is the direction this repo never licenses. The
    # operator is told the subject was incomplete.
    if unfilled_note:
        output = output + "\n" + unfilled_note.lstrip(" —").strip()
    truncated = mobile_e2e.scan_was_truncated()
    if truncated and status == "pass":
        status = "warn"
        output = (output + f"\n\nNOT RUN: the flow scan did not complete "
                           f"({truncated}), so these results cover only the "
                           f"flows found before it stopped: "
                           f"{', '.join(roots) if framework == 'maestro' else 'e2e'}")
    return GateResult(
        gate="e2e-mobile",
        status=status,
        blocking=True,
        output=output,
        duration_s=time.monotonic() - start,
    )


def _api_python_signal(pp: Path) -> bool:
    """Whether an uncollectable suite may be this project's api suite: a
    POSITIVE Python sign — the unit gate's signal, pytest or packaging
    config, `setup.py`, or requirements files. Without one (an express, Go
    or Rust service with a stray `.py`), a collection error blocked nothing
    on 0.13.3 and schemathesis decided a spec, so it does not block here
    (PR #214 review rounds 4-6)."""
    # Not `python_test_signal`: through `tests_dir_signals_python` it counts
    # a bare `tests/` with no JS test script, which is Cargo's own layout
    # (`tests/*.rs`) — only a `tests/` HOLDING a Python test module counts.
    # A declared locked environment (`.venv/`, `uv.lock`, `poetry.lock`) is
    # the sign `resolve_interpreter` itself trusts (PR #214 review round 8).
    tests = pp / "tests"
    return ((pp / "pyproject.toml").exists() or any(pp.glob("test_*.py"))
            or (tests.is_dir() and _holds_python_test_module(tests))
            or bool(_declares_locked_env(pp)) or (pp / "setup.py").exists()
            or any((pp / name).exists() for name in _PYTHON_PROJECT_FILES)
            or any(pp.glob("requirements*.txt")) or (pp / "requirements").is_dir())


#: The api gate's collect argv after `-m pytest`. `--verbosity=-1` comes
#: AFTER the project's addopts, so it overrides any `-q`/`-qq`/`-v` there:
#: measured with pytest 9.0.3, every addopts verbosity then ends with the
#: same summary line, which `-q` alone dropped at verbosity -2 (ISSUE-175).
#: Colour (`--color=yes`, `PY_COLORS`, `FORCE_COLOR`) is not pinned off but
#: stripped when read (`_plain_lines`): pytest-pretty colours its lines even
#: under `--color=no` (measured, PR #215 review rounds 1 and 4).
API_COLLECT_ARGS = ("--collect-only", "-q", "--verbosity=-1", "-m", "api")

#: pytest's collect-only summary — `1 test collected in 0.01s`,
#: `1/2 tests collected (1 deselected), 1 error in 0.05s`, `no tests
#: collected in 0.00s`, pytest 5's bare `1 error in 0.04s` (measured), and
#: pytest < 5.3's `in 0.04 seconds` (PR #215 review round 5) —
#: `match`ed at the START of a line, which a node ID
#: (`tests/a.py::t[...]`) never matches.
_PYTEST_SUMMARY = re.compile(
    r"=*\s*(\d+(?:/\d+)? tests? collected|no tests collected|\d+ errors?)\b(.*?)"
    r" in \d+(?:\.\d+)? ?s(?:econds)?\b")


def _pytest_summary(stdout: str) -> re.Match | None:
    """pytest's own collection summary: the LAST line of that shape. Not
    simply the last line — a plugin may print after it (measured: a
    `pytest_unconfigure` print), and every other line may be a node ID or a
    test's print (PR #214 review rounds 9-10, ISSUE-175)."""
    found = None
    for line in _plain_lines(stdout):
        m = _PYTEST_SUMMARY.match(line)
        if m:
            found = m
    return found


def _plain_lines(stdout: str) -> list[str]:
    """stdout's non-blank lines, stripped, without ANSI colour codes — a
    reporter plugin (pytest-pretty) colours its own lines whatever
    `--color` says."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", stdout)
    return [line.strip() for line in text.splitlines() if line.strip()]


def _pytest_reported_errors(stdout: str, exit_zero: bool = False) -> bool:
    """Whether pytest reported a collection error.

    On exit 0 only the stock summary line counts: a test printing
    `ERROR …` under `-s` must not fail a clean collection (PR #214 review
    round 10). On a non-zero exit pytest's other error reports count too,
    as on main — the short summary's `ERROR <path>` and a bare final
    `N error(s)` line, which is how pytest-pretty ends its block (measured, PR #215 review round 4)."""
    m = _pytest_summary(stdout)
    if m and re.search(r"\b\d+ errors?\b", m.group(0)):
        return True
    if exit_zero:
        return False
    lines = _plain_lines(stdout)
    return (any(re.match(r"ERROR \S", line) for line in lines)
            or bool(lines and re.fullmatch(r"\d+ errors?", lines[-1])))


def _pytest_spoke(stdout: str) -> bool:
    """Whether pytest itself produced this output: its summary line, an
    error report, or one of its `!!! … !!!` banners — `pytest.exit()` in
    `pytest_sessionstart` prints `!!! _pytest.outcomes.Exit: … !!!` and a
    `KeyboardInterrupt` there `!!! KeyboardInterrupt !!!`, with no summary
    (measured, PR #215 review rounds 2 and 4). `uv run`'s own failures
    print nothing on stdout."""
    return (bool(_pytest_summary(stdout)) or _pytest_reported_errors(stdout)
            or any(re.fullmatch(r"!{3,} .+ !{3,}", line) for line in _plain_lines(stdout)))


def _classify_api_collect(interp: Interpreter,
                          collect: subprocess.CompletedProcess) -> tuple[str, str]:
    """ISSUE-150 / SPEC-150: what `pytest --collect-only -q -m api` established.

    Decided from the exit code alone, against the real-pytest oracle pinned in
    `tests/test_api_gate_subject.py`:

    - `present`: exit 0 — at least one `-m api` test collected — unless
      pytest's summary line reports an error or no tests.
    - `absent`: exit 5 — the suite collected and the marker matched nothing.
    - `broken`: exit 2, 3 or 4 — pytest could not collect the suite (an import
      or syntax error in a test module, a broken conftest or ini), so it
      cannot be claimed that no api tests exist.
    - `unavailable`: the interpreter could not run pytest at all — a refused
      environment, no interpreter (127), or exit 1 with `No module named
      pytest`, the only exit-1 cause of a collect-only run.
    - `unknown`: anything else, a timeout (124) included.

    The text never moves a state toward `present`: an earlier attempt read
    `no tests collected` first and turned exit 2 into "absent" (ISSUE-147).
    Only pytest's own summary line (`_pytest_summary`) is read, and only to
    move exit 0 out of `present` or to confirm a wrapper's exit 2 is pytest's.
    """
    rc = collect.returncode
    if interp.refusal:
        return "unavailable", "the project's declared interpreter is unusable"
    if rc == 0 and _pytest_reported_errors(collect.stdout, exit_zero=True):
        # A hook forcing exit 0 does not hide a reported collection error.
        return "broken", f"pytest reported a collection error (exit {rc})"
    summary = _pytest_summary(collect.stdout)
    if rc == 0 and summary and summary.group(1) == "no tests collected":
        # A plugin or conftest mapping exit 5 to 0 (`pytest-custom_exit_code`)
        # (PR #214 review round 7).
        return "absent", ""
    if rc == 0:
        # With no summary line too: a reporter plugin may replace it
        # (measured: pytest-pretty splits it over ANSI-coloured lines and
        # ignores `--color=no`), and pytest 5 ends a clean collect with
        # `no tests ran`. Calling that unconfirmed warned on healthy suites
        # (PR #215 review round 3).
        return "present", ""
    if rc == 5:
        return "absent", ""
    wrapper = bool(interp.argv) and Path(interp.argv[0]).name in ("uv", "poetry")
    if rc == 2 and wrapper and not _pytest_spoke(collect.stdout):
        # `uv run` exits 2 on its own failures too (measured: a bad flag, a
        # broken pyproject.toml), with nothing on stdout. pytest's exit 2 —
        # an import error or a `KeyboardInterrupt` while collecting — prints
        # its summary line at the pinned verbosity, and a `pytest.exit()`
        # before collection prints its Exit banner (measured, ISSUE-175), so
        # only an exit 2 with neither is the wrapper's own (PR #214 review).
        return "unknown", (
            f"{interp.argv[0]} exited 2 without any output from pytest")
    if rc in (2, 3, 4) or (rc == 1 and _pytest_reported_errors(collect.stdout)):
        # Exit 1 with pytest's `N error(s)` summary: `--continue-on-collection-
        # errors` in addopts finishes collecting and reports TESTS_FAILED
        # (PR #214 review round 4).
        return "broken", f"pytest could not collect this project's tests (exit {rc})"
    if rc == 127 or (rc == 1 and "No module named pytest" in collect.stderr):
        return "unavailable", (
            f"pytest could not be run by {' '.join(interp.argv or ['python3'])}")
    if rc == 124:
        return "unknown", "the api test collection timed out"
    return "unknown", f"the api test collection ended with exit {rc}"


#: The marker `_server_test_cmd` ends its output with, one exit per command.
_SERVER_EXITS = "kit-api-gate-exits"
_SERVER_RUN = "kit-api-gate-run"


def _server_test_cmd(commands: list[tuple[str, str]], nonce: str) -> str:
    """One shell string running every command in turn under one server,
    each command's output after a `_SERVER_RUN` line and every exit code on
    a final `_SERVER_EXITS` line; it exits non-zero when any command did.
    Each command runs in a subshell, so one that exits the shell cannot skip
    the next command or the exits line."""
    parts, codes = [], []
    for i, (label, cmd) in enumerate(commands):
        parts.append(f"printf '\\n{_SERVER_RUN} {nonce} {i}\\n'; ( {cmd} ) 2>&1; "
                     f"kit_api_rc{i}=$?")
        codes.append(f"$kit_api_rc{i}")
    checks = " && ".join(f'[ "{c}" -eq 0 ]' for c in codes)
    return ("; ".join(parts)
            + f"; printf '\\n{_SERVER_EXITS} {nonce} %s\\n' \"{' '.join(codes)}\"; {checks}")


def _split_server_runs(r: subprocess.CompletedProcess, labels: list[str],
                       nonce: str) -> list[tuple[str, subprocess.CompletedProcess]]:
    """Split one `_server_test_cmd` run back into one result per command.
    Without the final exits line the whole run is one failed run, named for
    what stopped it: `gate_server.sh` reporting its server (it never came
    up: 124, 125, or the script is missing), or else the commands
    themselves, e.g. a hung test running out the gate's timeout, which
    loses their output (PR #215 review)."""
    lines = r.stdout.splitlines()
    last = next((i for i in range(len(lines) - 1, -1, -1)
                 if re.fullmatch(rf"{_SERVER_EXITS} {nonce}( \d+)+", lines[i].strip())), None)
    if last is None:
        server = any(m in r.stderr for m in (
            "Health check timed out", "Server process exited", "gate_server.sh not found"))
        return [("server (gate_server.sh)" if server else
                 f"{' + '.join(labels)} under one server", r)]
    codes = lines[last].split()[2:]
    if len(codes) != len(labels) or (r.returncode == 0) != all(c == "0" for c in codes):
        # The exits line must agree with the run's own exit, so no printed
        # line can turn a failed run into a pass. The per-run nonce only
        # guards against ACCIDENTAL marker lines: it is on gate_server.sh's
        # command line, so a test that reads `ps` can still forge which
        # command failed (PR #215 review rounds 3 and 6).
        return [(f"{' + '.join(labels)} under one server", r)]
    starts = [next((i for i in range(last) if lines[i].strip() == f"{_SERVER_RUN} {nonce} {n}"), None)
              for n in range(len(labels))]
    if None in starts:
        return [(f"{' + '.join(labels)} under one server", r)]
    runs = []
    for n, label in enumerate(labels):
        stop = starts[n + 1] if n + 1 < len(labels) else last
        out = "\n".join(lines[starts[n] + 1:stop])
        runs.append((label, subprocess.CompletedProcess(
            r.args, int(codes[n]), out, r.stderr if n == 0 else "")))
    return runs


def run_gate_api(project_path: Path, config: dict | None = None, **_kwargs) -> GateResult:
    """Run API contract tests (`pytest -m api`, and schemathesis on a spec).

    The gate never installs anything into the project (ISSUE-150). What it
    reports for each collect state is SPEC-150's decision table.
    """
    start = time.monotonic()
    pp = project_path
    config = config or {}

    has_openapi = (pp / "openapi.yaml").exists() or (pp / "openapi.json").exists()

    # Resolution happens here, but a REFUSAL is deferred until this gate knows
    # it has a subject at all. Refusing upstream of that check turned the api
    # gate from SKIP into a blocking FAIL for any project with an unsynced
    # `.venv` and no api tests — including a JS-only project carrying a
    # leftover `.venv`. A gate with nothing to test cannot be blocked on how it
    # would have run the tests it does not have.
    interp = resolve_interpreter(pp)

    collect = _run(
        [*(interp.argv or ["python3"]), "-m", "pytest", *API_COLLECT_ARGS],
        timeout=30,
        cwd=str(pp),
    )
    state, why = _classify_api_collect(interp, collect)

    def result(status: str, output: str, interpreter: str = "") -> GateResult:
        return GateResult(gate="api", status=status, blocking=True,
                          output=output, duration_s=time.monotonic() - start,
                          interpreter=interpreter)

    if interp.refusal:
        if not has_openapi:
            return result("skip", (
                "No OpenAPI spec; pytest -m api tests were not looked for: "
                "the project's declared interpreter is unusable"))
        # A spec is a subject, so a declared-but-unusable environment is a
        # real blocker rather than an answer to a question nobody asked.
        return result("fail", _interpreter_refusal_output(interp),
                      interp.provenance)

    schemathesis = shutil.which("schemathesis") if has_openapi else None
    if state == "broken" and not _api_python_signal(pp):
        # A JS project (the api gate applies to express/fastify/…) whose unit
        # gate runs npm: a stray `.py` pytest cannot import blocked nothing on
        # 0.13.3, so it does not block here (PR #214 review round 4). It is not
        # an api suite, so a spec still goes to schemathesis, as on 0.13.3
        # (round 5).
        if has_openapi:
            # schemathesis decides, or the spec-without-tool warn names the
            # remedy (round 9).
            state = "absent"
    if state == "broken" and not _api_python_signal(pp):
        return result("warn", (
            f"{_tail(collect.stdout + chr(10) + collect.stderr, 1600)}\n"
            f"{why}, but the project shows no Python test signal, so it is "
            f"not taken as an api suite."), interp.provenance)
    if state == "broken":
        # Not a skip: a suite pytest cannot collect may hold the api tests.
        # The reason goes LAST and outside the truncation: `_tail` keeps the
        # end, and `main()` prints a FAIL's last five lines (PR #214 review).
        return result("fail", (
            f"{_tail(collect.stdout + chr(10) + collect.stderr, 1600)}\n"
            f"{why}, so whether `pytest -m api` tests exist — and whether "
            f"they pass — is not established."), interp.provenance)

    if state != "present" and not schemathesis:
        if not has_openapi:
            if state == "absent":
                return result("skip", "No OpenAPI spec and no pytest -m api tests collected")
            if state == "unavailable":
                return result("skip", (
                    f"No OpenAPI spec; pytest -m api tests were not looked "
                    f"for: {why}"))
            return result("warn", f"{why}; whether api tests exist is not established")
        found = ("no pytest -m api tests were collected" if state == "absent"
                 else f"{why}, so pytest -m api tests were not looked for")
        return result("warn", (
            f"An OpenAPI spec exists, but nothing here tested it: schemathesis "
            f"is not on PATH and {found}. Put schemathesis on PATH (e.g. "
            f"`uv tool install schemathesis`; the gate looks it up on PATH, so "
            f"`uv add --dev` does not clear this) or add `pytest -m api` tests."))

    runs: list[tuple[str, subprocess.CompletedProcess]] = []
    provenances: list[str] = []
    with_server = bool(config.get("server_start_cmd") and config.get("server_health_url"))
    run_pytest = state == "present"
    if run_pytest:
        # This branch really does run through the resolved interpreter, so it
        # is the one that may claim it.
        provenances.append(interp.provenance)
    if schemathesis:
        # `schemathesis` is resolved from PATH, so the project's interpreter
        # did NOT produce this verdict and must not be reported as if it had.
        provenances.append(f"PATH schemathesis ({schemathesis})")
    spec_file = "openapi.yaml" if (pp / "openapi.yaml").exists() else "openapi.json"
    pytest_argv = [*interp.argv, "-m", "pytest", "-q", "--tb=short", "-m", "api"]
    if with_server:
        # ONE server lifecycle runs every command: starting `gate_server.sh`
        # twice let a timed-out first run leave its server holding the port
        # for the second (PR #214 review round 3), and running schemathesis
        # alone left a collected `pytest -m api` suite unrun (ISSUE-175).
        # gate_server.sh takes a shell STRING, so the resolved argv is quoted
        # rather than joined with spaces.
        commands = []
        if run_pytest:
            commands.append(("pytest -m api", shlex.join(pytest_argv)))
        if schemathesis:
            commands.append(("schemathesis", (
                f"schemathesis run {shlex.quote(spec_file)} "
                f"--base-url {shlex.quote(config['server_health_url'])}")))
        nonce = secrets.token_hex(8)
        runs = _split_server_runs(_run_with_server(
            pp, config, _server_test_cmd(commands, nonce),
            # Each command's former budget, plus the server's worst-case boot
            # wait, which 0.13.3's 180s did not count at all: gate_server.sh
            # counts one second per poll, but a poll can also spend 2s in
            # `curl --max-time 2`, after a 0.5s start sleep (PR #215 review).
            timeout=sum(120 if label == "pytest -m api" else 180
                        for label, _ in commands)
            + 3 * int(config.get("server_timeout", 30)) + 1), [l for l, _ in commands], nonce)
    else:
        if run_pytest:
            runs.append(("pytest -m api", _run(pytest_argv, timeout=120, cwd=str(pp))))
        if schemathesis:
            runs.append(("schemathesis", _run(
                ["schemathesis", "run", str(pp / spec_file)],
                timeout=120,
                cwd=str(pp),
            )))

    # Each run is truncated on its own and the verdict line closes the
    # output: one long passing log must not push another run's failure, or
    # the reason, out of `_tail` (PR #214 review round 2).
    budget = 1800 // len(runs)
    parts = [f"--- {label} (exit {r.returncode}) ---\n"
             f"{_tail(r.stdout + chr(10) + r.stderr, budget)}"
             for label, r in runs]
    failed = [label for label, r in runs if r.returncode != 0]
    status = "fail" if failed else "pass"
    if failed:
        parts.append(f"api gate FAIL: {', '.join(failed)} failed")
    elif has_openapi and not schemathesis:
        # api tests passed, but nothing checked the spec — on 0.13.3 the
        # installer put schemathesis in place first (PR #214 review round 3).
        status = "warn"
        parts.append("pytest -m api passed, but the OpenAPI spec was not "
                     "tested: schemathesis is not on PATH. Put it on PATH (e.g. "
                     "`uv tool install schemathesis`).")
    elif state == "unavailable" and _api_python_signal(pp):
        # A Python project whose pytest cannot run: schemathesis passing the
        # spec says nothing about its `pytest -m api` suite. A JS project
        # (no Python sign) keeps schemathesis's verdict, as on 0.13.3
        # (ISSUE-175).
        status = "warn"
        parts.append(f"{why}, so this Python project's pytest -m api tests "
                     f"were not looked for; schemathesis alone passed.")
    elif state == "unknown":
        # schemathesis passing says nothing about a pytest suite whose
        # collection could not be established (PR #214 review).
        status = "warn"
        parts.append(f"{why}; whether api tests exist is not established, "
                     f"so schemathesis alone passed.")
    return result(status, "\n".join(parts), "; ".join(provenances))


#: Directories that never hold the project's own source, matched at ANY depth.
#: `pp.glob("**/*.k6.js")` walked `node_modules/` and `.worktrees/`, so a
#: dependency's bundled k6 example — or another issue's checkout — was taken for
#: this project's load script. These names nest (`packages/a/node_modules/…`,
#: `.tox/py311/lib/python3.11/site-packages/…`) and none of them is ever a place
#: a developer writes one.
_LOAD_SCAN_SKIP = frozenset({
    ".git", "node_modules", ".worktrees", ".venv", "venv", "__pycache__",
    "site-packages",
})

#: Directories that are only NOT project source when they sit at the project
#: ROOT. `env/` at the root is the conventional virtualenv — measured,
#: `env/lib/python3.11/site-packages/k6demo/example.k6.js` made the gate run k6
#: on a dependency's example — while `tests/env/` is an ordinary fixture
#: directory. One narrowing of this module dropped these names entirely and
#: re-opened the over-fire the set exists for; the one before it matched them at
#: any depth and dropped `tests/env/smoke.k6.js`, a runnable test. Depth is what
#: separates the two cases, so depth is what this encodes.
_LOAD_SCAN_SKIP_AT_ROOT = frozenset({
    "env", ".tox", ".nox", "dist", "build", ".next", ".cache",
})

#: Pruned, but never worth telling the operator about. `.git/` is in every
#: repository and `__pycache__/` is in every Python one, so listing them in the
#: "not scanned" note buries the directory that might actually matter under
#: noise the reader has to skip every time.
_LOAD_SCAN_SILENT = frozenset({".git", "__pycache__"})

#: The `reason` half of an exclusion otherwise holds the DIRECTORY NAME that
#: excluded the path, so a plain `"unreadable"` sentinel shared one field with
#: author-controlled data: a directory actually named `unreadable/` would have
#: been relabelled from "pruned" to "could not be read", and the test asserting
#: the two skip sets are disjoint could not see it. A NUL cannot appear in a
#: path component on any supported platform, so this collides with nothing.
_UNREADABLE = "\x00unreadable"

def _load_scripts(project_path: Path,
                  pattern: str) -> tuple[list[Path], list[tuple[str, str]]]:
    """`(project-owned matches, [(path, the directory that excluded it)])`.

    The exclusions are returned, not discarded, because the caller's skip
    message claimed "No load test scripts found" when the walk had in fact
    found one and dropped it. An exclusion the operator cannot see is
    indistinguishable from a project that has no load test.

    The walk is PRUNED, not filtered afterwards. `Path.rglob` descends into
    `node_modules/`, `.venv/` and `.git/` and throws the results away, and this
    gate is scheduled on every checkpoint of every project. Measured on this
    repository's own root, the pruned walk is one to two orders of magnitude
    faster than the unpruned one, and this gate is scheduled on every
    checkpoint of every project.

    No figure is quoted here. Three sets have now been written into this
    docstring and none reproduced: 812/146/958 ms, then ~350/~5 ms, each
    measured on a root the sentence did not name (this repository's own root
    and a worktree of it differ by ~18× in file count, and the gate walks the
    worktree). A number copied into prose that the reader cannot regenerate is
    the defect this repo already recorded — and re-deriving the "nothing
    prunable" ratio gave 1.87×, not the 2.9× the previous draft asserted, so
    the crossover estimate built on it was wrong too.

    What is PINNED, rather than asserted in prose, is one bound:
    `test_no_script_returns_in_under_a_second` fails if scanning a project with
    no load script takes more than 1 second. It runs against a small fixture
    project, not against this repository's own root, so no claim is made about
    that root here. The direction — pruning beats filtering — is structural:
    `rglob` descends into `node_modules/`, `.venv/` and `.git/` and discards
    the results.
    Earlier versions of this docstring quoted 812 ms + 146 ms = 958 ms, which
    described a two-walk shape that no longer exists and did not reproduce.
    """
    out: list[Path] = []
    excluded: list[tuple[str, str]] = []
    root = str(project_path)

    def _unreadable(error: OSError) -> None:
        # `os.walk`'s default swallows these, so a directory the walk could not
        # read was neither scanned nor named — and the caller then printed "No
        # load test scripts found" unqualified, which its own docstring says
        # reads as "this project has no load test". Adding a report over a
        # previously silent path converts silence into an affirmative claim, so
        # the claim has to account for what it could not see.
        try:
            relative = Path(error.filename).relative_to(project_path)
        except (TypeError, ValueError):  # pragma: no cover - odd filename
            relative = Path(str(error.filename))
        excluded.append((str(relative), _UNREADABLE))

    for current, dirnames, filenames in os.walk(root, onerror=_unreadable):
        here = Path(current)
        relative_dir = here.relative_to(project_path)
        depth = len(relative_dir.parts)
        # Prune in place. At depth 0 both sets apply; deeper, only the
        # any-depth set — `env/` is a virtualenv at the root and a fixture
        # directory anywhere else.
        keep = []
        for name in dirnames:
            if name in _LOAD_SCAN_SKIP or (
                    depth == 0 and name in _LOAD_SCAN_SKIP_AT_ROOT):
                if name not in _LOAD_SCAN_SILENT:
                    excluded.append((str(relative_dir / name), name))
            else:
                keep.append(name)
        dirnames[:] = keep
        for name in filenames:
            if PurePosixPath(name).match(pattern):
                out.append(here / name)
    # Shallowest first, then alphabetical. The caller runs `out[0]`, and plain
    # `sorted()` put `build/perf/smoke.k6.js` and `.tox/…/smoke.k6.js` AHEAD of
    # `perf/smoke.k6.js`, so the gate deterministically preferred a build output
    # or an installed copy over the project's own script. `main`'s unsorted
    # `glob(...)[0]` was arbitrary; sorting made it arbitrary in one direction.
    out.sort(key=lambda p: (len(p.relative_to(project_path).parts), str(p)))
    return out, excluded


def run_gate_load(project_path: Path, config: dict | None = None, **_kwargs) -> GateResult:
    """Run load/performance smoke test (always non-blocking)."""
    start = time.monotonic()
    pp = project_path
    config = config or {}

    # DETECT FIRST. This function used to call `shutil.which`, then auto-install
    # both tools, and only then look for a script — so a project with no load
    # tests paid for an install it could not use. Measured: one run on such a
    # project installed locust 2.48.0 into the system Python (5.2 s) and then
    # reported `SKIP: load`. On macOS the same run first attempts
    # `brew install k6`, and `_ensure_tool(..., project_path=pp)` runs
    # `uv add --dev locust` with `cwd` set to the project, so a GATE edited the
    # issue branch's `pyproject.toml` and `uv.lock`.
    #
    # `run_applicable_gates` schedules `load` unconditionally ("Always try load
    # gate"), which is fine — it is this function's job to be cheap when there
    # is nothing to run.
    # `locustfile.py` is read at the ROOT only, which is where locust's own
    # convention puts it and what `main` did. An earlier version of this fix
    # also walked for it and then never read the result — a computed value that
    # provably cannot be read, which this repository forbids, and which made the
    # gate locate `perf/locustfile.py` and silently discard it while reporting
    # that none was found.
    k6_scripts, k6_excluded = _load_scripts(pp, "*.k6.js")
    locustfile = pp / "locustfile.py"
    try:
        has_locustfile = locustfile.is_file()
    except OSError as exc:
        # `Path.is_file()` does NOT swallow `EACCES`: a project root without
        # the `x` bit (0o444) makes the underlying `stat` raise, measured
        # identically on 3.11.13, 3.12.3 and 3.13.6. `main` reached this only
        # when locust happened to be on PATH (`has_locust and (...).exists()`
        # short-circuited); detect-first evaluates it unconditionally, so this
        # version crashed in strictly MORE states than the one it replaced.
        #
        # The crash is not contained: `verify_checkpoint.py`'s `except
        # Exception` prints "WARN: verify_gates raised an error" and returns
        # `not blocking`, so during `/implement` every OTHER gate's verdict is
        # discarded with it and the checkpoint passes. An unreadable root is a
        # thing this gate cannot look into — which is the `could not be read`
        # state it already models, not an error.
        has_locustfile = False
        k6_excluded = k6_excluded + [(".", _UNREADABLE)]
    if not k6_scripts and not has_locustfile:
        excluded_note = ""
        if k6_excluded:
            # Name the DIRECTORIES that were not entered. The walk is pruned,
            # so this gate genuinely does not know whether a script is in
            # there — saying "a candidate was found and dropped" would be a
            # claim it cannot support. What it must not do is report "no load
            # test scripts found" as if it had looked everywhere: that reads as
            # "this project has no load test", which is a different statement.
            #
            # An earlier version interpolated the whole policy set, so it said
            # "were found only under [six directories]" when one matched and
            # never named anything specific — and the assertion checking it was
            # satisfied by that constant rather than by the exclusion.
            # No SILENT cap. The first version showed four and dropped the
            # rest, so a project with six pruned directories was told about
            # `.venv/` and `build/` and not about `node_modules/` — and the
            # reader had no way to know anything was missing. If the list is
            # long, the count is stated.
            skipped = sorted({f"{path}/" for path, reason in k6_excluded
                              if reason != _UNREADABLE})
            unreadable = sorted({f"{path}/" for path, reason in k6_excluded
                                 if reason == _UNREADABLE})
            parts = []
            if skipped:
                shown = ", ".join(skipped[:4])
                if len(skipped) > 4:
                    shown += f" and {len(skipped) - 4} more"
                parts.append(f"not scanned, because they are not this "
                             f"project's own source: {shown}")
            if unreadable:
                # Same `and N more` as its sibling. The first version capped at
                # four with nothing said, immediately below a branch that does
                # say so — the silent cap this module had already removed once.
                shown = ", ".join(unreadable[:4])
                if len(unreadable) > 4:
                    shown += f" and {len(unreadable) - 4} more"
                parts.append(f"could not be read, so this gate cannot say "
                             f"whether a script is in them: {shown}")
            excluded_note = " — " + "; ".join(parts) if parts else ""
        return GateResult(
            gate="load",
            status="skip",
            blocking=False,
            output=("No load test scripts found (*.k6.js or locustfile.py)"
                    + excluded_note),
            duration_s=time.monotonic() - start,
        )

    # Only now, and only the tool whose script exists.
    has_k6 = bool(shutil.which("k6")) if k6_scripts else False
    has_locust = bool(shutil.which("locust")) if has_locustfile else False

    # What can actually be RUN, before refusing anything. The first version of
    # this fix returned early on `k6_scripts and not has_k6`, so each tool's
    # missing-tool guard vetoed the OTHER tool's runnable script: measured on a
    # project holding both a `*.k6.js` and a `locustfile.py`, k6 absent and
    # locust present, the old code ran locust and passed while the guard
    # reported `skip: k6 is not installed`. The reverse combination refused a
    # perfectly runnable k6 script because an unrelated tool was missing. The
    # `if/elif` this replaced had that fallback; restoring the refusal to
    # "nothing is runnable" restores it.
    # `missing` is built inside the refusal that reads it. An earlier version
    # built it unconditionally and appended it to a PASSING gate's output as
    # `NOT RUN:` — which `verify_checkpoint`'s consumer never prints for a
    # `pass`, and `verify_gates.main()` prints only for a `fail`. A remediation
    # that reaches nobody is the same defect as no remediation, one level up,
    # and it is the defect ISSUE-147 exists to fix.
    missing: list[str] = []
    if k6_scripts and not has_k6:
        # No installer here edits the project. `brew install k6` is a global
        # mutation of the developer's machine performed by a non-blocking gate,
        # which is not this gate's to make; the command is named instead.
        missing.append(
            f"k6 is not installed, so {k6_scripts[0].name} was not run. "
            f"Install it yourself: `brew install k6` (macOS) or see "
            f"https://k6.io/docs/get-started/installation/")
    if has_locustfile and not has_locust:
        # NOT `uv add --dev locust`: that writes `pyproject.toml` and
        # `uv.lock` in the project under test, so a gate would leave a commit's
        # worth of change on the issue branch.
        missing.append(
            "locust is not installed, so locustfile.py was not run. Install "
            "it yourself: `uv tool install locust` or `pipx install locust` — "
            "this gate will not run `uv add`, which would edit the project's "
            "pyproject.toml and uv.lock.")

    if not (has_k6 or has_locust):
        return GateResult(
            gate="load",
            status="skip",
            blocking=False,
            output=" ".join(missing),
            duration_s=time.monotonic() - start,
        )

    if has_k6:
        # One tool per invocation, k6 first. When the project also handed over
        # a locustfile, say that it did not run — the one-tool-missing case
        # already reports its unrun script, and leaving THIS case silent made
        # the same fact reportable or not depending on why, which is the
        # inconsistency a reader cannot predict. `main` was silent for both;
        # reporting one and not the other is worse than reporting neither.
        # ONLY when locust is installed. With locust absent, the
        # `has_locustfile and not has_locust` guard above has already appended
        # "locust is not installed, so locustfile.py was not run", and
        # appending this as well produced TWO sentences for one file, the
        # second of them false: nothing took precedence, locust was simply
        # missing. Measured on a project with both scripts, k6 installed and
        # locust absent — a cell the state matrix exercises and passed, because
        # its assertion was `other in result.output.lower()`, which both
        # sentences satisfy. This is the same defect the `else` branch below
        # records; the fix had been applied to that direction only.
        if has_locustfile and has_locust:
            missing.append(
                "locustfile.py was not run: this gate runs one tool per "
                "invocation and the k6 script took precedence.")
        # The SIBLING k6 scripts, for the same reason. One tool per invocation
        # also means one SCRIPT per invocation, and a project with
        # `perf/login.k6.js`, `perf/checkout.k6.js` and `perf/search.k6.js`
        # ran `checkout` and reported `pass` with nothing said about the other
        # two — while the same project plus a locustfile got `warn` and a
        # NOT RUN sentence about the locustfile. That is the asymmetry the
        # comment above forbids: "reporting one and not the other is worse than
        # reporting neither". `main` behaved the same way, so this extends the
        # PR's new rule to its nearest sibling rather than fixing a regression.
        if len(k6_scripts) > 1:
            others = [script.name for script in k6_scripts[1:]]
            shown = ", ".join(others[:4])
            if len(others) > 4:
                shown += f" and {len(others) - 4} more"
            missing.append(
                f"{k6_scripts[0].name} ran; {len(others)} further k6 "
                f"script(s) did not: {shown} — this gate runs one script per "
                f"invocation.")
        result = _run(
            ["k6", "run", "--duration", "10s", "--vus", "5",
             str(k6_scripts[0])],
            timeout=30,
            cwd=str(pp),
        )
    else:
        # No mirror of the sentence above, deliberately. Reaching here means
        # locust runs, which means k6 is ABSENT, which means the
        # `k6_scripts and not has_k6` guard has already said why the k6 script
        # did not run. A "locust's script took precedence" sentence could only
        # be correct if k6 were installed and still lost, and k6-first
        # precedence makes that unreachable: the previous version guarded it
        # with `if k6_scripts and has_k6:` inside this `else:` of `if has_k6:`,
        # so `has_k6` was False by construction. An `AssertionError` planted as
        # its first statement survived 502 gate/checkpoint/delegation tests. A
        # guard that cannot fire is forbidden here, so it is gone. If the
        # preference order is ever inverted, the sentence belongs in whichever
        # branch wins, under the same `has_<other>` condition as its sibling.
        result = _run(
            ["locust", "--headless", "-u", "5", "-r", "5", "-t", "10s", "-f", "locustfile.py"],
            timeout=30,
            cwd=str(pp),
        )

    output = _tail(result.stdout + "\n" + result.stderr)
    status = "pass" if result.returncode == 0 else "warn"
    if missing:
        # A script the project handed this gate was NOT run. `missing` is
        # non-empty here only when one tool is present and the other is not, and
        # the two previous attempts both lost the information: round 2 appended
        # it to a `pass`, which neither consumer prints, and round 3 deleted it
        # on the grounds that it reached nobody — removing it on `warn`, where
        # round 2's own consumer change had made it reach the operator.
        #
        # `warn` is the honest status for a partial run, and `load` is
        # non-blocking in every phase, so it costs nothing but the sentence. The
        # consumer prints output on `warn`.
        status = "warn"
        output = output + "\n\nNOT RUN: " + " ".join(missing)
    return GateResult(
        gate="load",
        status=status,
        blocking=False,
        output=output,
        duration_s=time.monotonic() - start,
    )


# ── gate registry ────────────────────────────────────────────────────


GATE_REGISTRY: dict[str, str] = {
    "unit": "run_gate_unit",
    "integration": "run_gate_integration",
    "e2e-web": "run_gate_e2e_web",
    "e2e-mobile": "run_gate_e2e_mobile",
    "api": "run_gate_api",
    "load": "run_gate_load",
}


def _get_gate_runner(gate_name: str):
    """Look up gate runner function by name (allows mocking)."""
    import verify_gates as _self
    return getattr(_self, GATE_REGISTRY[gate_name])

# Maps platforms to their applicable gates
PLATFORM_GATES: dict[str, list[str]] = {
    "unit": ["unit"],
    "web": ["e2e-web"],
    "mobile": ["e2e-mobile"],
    "api": ["integration", "api"],
}


# ── orchestrator ─────────────────────────────────────────────────────


def run_applicable_gates(
    project_path: Path, gates_override: list[str] | None = None
) -> list[GateResult]:
    """Run all applicable gates for a project.

    1. Detect platforms to determine which gates apply
    2. Read gate config for overrides
    3. Run each gate sequentially
    4. Return list of GateResults
    """
    pp = Path(project_path)
    config = read_gate_config(pp)
    overrides = config.get("gate_overrides", {})

    if gates_override is not None:
        # Explicit gate list from CLI
        gate_names = [g.strip() for g in gates_override if g.strip() in GATE_REGISTRY]
    else:
        # Auto-detect
        platforms = detect_platforms(pp)
        gate_names_set: set[str] = set()
        for platform in platforms:
            for gate in PLATFORM_GATES.get(platform, []):
                gate_names_set.add(gate)
        # Always try load gate
        gate_names_set.add("load")
        # Deterministic order
        gate_order = ["unit", "integration", "e2e-web", "e2e-mobile", "api", "load"]
        gate_names = [g for g in gate_order if g in gate_names_set]

    results: list[GateResult] = []
    for gate_name in gate_names:
        # Check override: skip if explicitly disabled
        override = overrides.get(gate_name, {})
        if override.get("enabled") is False:
            results.append(
                GateResult(
                    gate=gate_name,
                    status="skip",
                    blocking=DEFAULT_BLOCKING.get(gate_name, True),
                    output="Disabled by gate_overrides in test_plan.md",
                    duration_s=0.0,
                )
            )
            continue

        runner = _get_gate_runner(gate_name)
        result = runner(project_path=pp, config=config)

        # Apply blocking override if specified
        if "blocking" in override:
            result = GateResult(
                gate=result.gate,
                status=result.status,
                blocking=override["blocking"],
                output=result.output,
                duration_s=result.duration_s,
            )

        results.append(result)

    return results


# ── CLI ──────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Run verify gates for a project",
        prog="verify_gates",
    )
    parser.add_argument(
        "--project-path",
        required=True,
        help="Path to project root (worktree or repo)",
    )
    parser.add_argument(
        "--gates",
        default=None,
        help="Comma-separated list of specific gates to run (e.g. unit,e2e-web)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output results as JSON",
    )

    args = parser.parse_args(argv)
    project_path = Path(args.project_path).resolve()

    if not project_path.is_dir():
        print(f"Error: {project_path} is not a directory", file=sys.stderr)
        return 2

    gates_override = None
    if args.gates:
        gates_override = [g.strip() for g in args.gates.split(",")]

    results = run_applicable_gates(project_path, gates_override=gates_override)

    if args.json_output:
        print(json.dumps([asdict(r) for r in results], indent=2))
    else:
        for r in results:
            icon = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP", "warn": "WARN"}[r.status]
            blocking_tag = " [blocking]" if r.blocking else ""
            print(f"  {icon}: {r.gate}{blocking_tag} ({r.duration_s:.1f}s)")
            # Printed on EVERY status, not just failures (ISSUE-118). A PASS
            # is exactly when a silently-swapped interpreter does its damage:
            # the gate looks healthy while measuring something CI never runs.
            if r.interpreter:
                print(f"        interpreter: {r.interpreter}")
            if r.status in ("fail", "warn"):
                # Show the last few lines for failures and warns: a warn's
                # reason and remedy are its whole content (PR #214 review)
                lines = r.output.strip().splitlines()
                for line in lines[-5:]:
                    print(f"        {line}")

    # Exit code: 1 if any blocking gate failed
    has_blocking_failure = any(r.status == "fail" and r.blocking for r in results)
    return 1 if has_blocking_failure else 0


if __name__ == "__main__":
    sys.exit(main())
