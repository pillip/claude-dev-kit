"""Suite-wide fixtures.

Hermetic-env guard (review hardening, PR #100 / ISSUE-058): the gate
helper ``verify_checkpoint._run_verify_gates`` consults the delegation
layer, which reads ``KIT_GATE_RESULTS_FILE`` / ``KIT_RUN_ID`` from the
ambient environment. Any test that reaches it — directly or transitively —
would otherwise exercise an env-dependent branch it does not control
(e.g. a developer dogfooding the activation flow with
``KIT_GATE_RESULTS_FILE`` exported). Scoped suite-wide, not per-file,
because the consult sits inside a shared helper.
"""

import importlib.metadata
import re
import tomllib
from pathlib import Path

import pytest

_PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def _missing_dev_extras(pyproject: Path) -> list[str]:
    """Names in ``[project.optional-dependencies].dev`` that are not installed.

    Read from ``pyproject.toml`` at run time, so the list cannot drift from
    what the project declares. Raises ``OSError`` / ``TOMLDecodeError`` when the
    file cannot be read: "nothing is missing" and "could not tell" are
    different answers.
    """
    declared = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    requirements = (declared.get("project", {})
                    .get("optional-dependencies", {}).get("dev", []))
    missing = []
    for requirement in requirements:
        name = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", requirement)
        if name is None:
            continue
        try:
            importlib.metadata.distribution(name.group(0))
        except importlib.metadata.PackageNotFoundError:
            missing.append(name.group(0))
    return missing


def pytest_configure(config):
    """Stop before collection when the dev extras are not installed (ISSUE-140).

    A fresh worktree's `.venv` is built by the first `uv run`, which installs
    no extras. Without pytest-cov the suite still starts, and three RED-gate
    probes fail with messages about coverage thresholds — a missing package
    reported as a code defect. This says which package, and exits 4 (usage
    error) with no test run, so "this environment cannot run the suite" is not
    reported as "these tests fail".
    """
    try:
        missing = _missing_dev_extras(_PYPROJECT)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise pytest.UsageError(
            f"could not read {_PYPROJECT} to check the dev extras: {exc}"
        ) from exc
    if missing:
        raise pytest.UsageError(
            "this environment is not provisioned for the suite: "
            f"{', '.join(missing)} from pyproject.toml's `dev` extra "
            f"{'is' if len(missing) == 1 else 'are'} not installed. "
            "Run `uv sync --all-extras` (or `pip install -e '.[dev]'`) here "
            "and re-run. No test was run."
        )


@pytest.fixture(autouse=True)
def _hermetic_gate_delegation_env(monkeypatch):
    monkeypatch.delenv("KIT_GATE_RESULTS_FILE", raising=False)
    monkeypatch.delenv("KIT_RUN_ID", raising=False)


@pytest.fixture(autouse=True)
def _hermetic_sprint_dispatch_env(monkeypatch):
    """Clear ``KIT_SPRINT_DISPATCH_ABOVE_WATERMARK`` suite-wide (ISSUE-069).

    The knob widens ``sprint_queue.py``'s autonomous dispatch scope to Board
    issues above the pinned roster boundary, so a value leaking in from a
    developer's shell — or from an earlier test that set it — flips a
    fail-closed default. Scoped suite-wide, not per-file, for the same reason
    as the gate-delegation guard above: the consult sits inside a SHARED helper
    (``cmd_next_action``, reached by every sprint-queue test file, not only the
    one whose fixtures currently emit a ``Roster-Watermark`` field), so the
    reachability argument for a narrower scope holds only for today's fixtures.
    """
    monkeypatch.delenv("KIT_SPRINT_DISPATCH_ABOVE_WATERMARK", raising=False)
