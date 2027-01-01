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
import sys
import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement

_PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def _dev_extras_report(pyproject: Path) -> str:
    """What is wrong with this environment's `dev` extra, or ``""``.

    Read from ``pyproject.toml`` at run time, so the list cannot drift from
    what the project declares. A requirement whose environment marker does
    not apply here is not expected. Anything that stops the check from
    answering — the file, the table, one entry — is reported as that, never
    as "nothing is missing".
    """
    try:
        declared = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return f"could not read {pyproject} to check the dev extras: {exc}"
    try:
        requirements = declared["project"]["optional-dependencies"]["dev"]
    except (KeyError, TypeError):
        return (f"{pyproject} declares no [project.optional-dependencies].dev, "
                "so the dev extras could not be checked")
    if not isinstance(requirements, list):
        return f"{pyproject}'s dev extra is not a list, so it could not be checked"
    missing, unread = [], []
    for entry in requirements:
        try:
            requirement = Requirement(entry)
            if requirement.marker is not None and not requirement.marker.evaluate():
                continue
            installed = importlib.metadata.version(requirement.name)
            if not requirement.specifier.contains(installed, prereleases=True):
                missing.append(f"{requirement.name}{requirement.specifier} "
                               f"(found {installed})")
        except importlib.metadata.PackageNotFoundError:
            missing.append(requirement.name)
        except Exception:  # noqa: BLE001 — a report must not fail the run
            unread.append(repr(entry))
    said = []
    if missing:
        said.append(
            f"{', '.join(missing)} from pyproject.toml's `dev` extra "
            f"{'is' if len(missing) == 1 else 'are'} not installed in "
            f"{sys.executable}'s environment. Run `uv sync --all-extras` and "
            "`uv run pytest` (or `pip install -e '.[dev]'` for this "
            "interpreter). A failure or a skip above may come from that, not "
            "from the code.")
    if unread:
        said.append("could not read the dev-extra entr"
                    f"{'y' if len(unread) == 1 else 'ies'} {', '.join(unread)}")
    return " ".join(said)


def pytest_terminal_summary(terminalreporter):
    """Say when the dev extras are not installed (ISSUE-140).

    A fresh worktree's `.venv` is built by the first `uv run`, which installs
    no extras. Without pytest-cov the suite still runs, and the RED-gate
    probes that need it fail. This names the package at the end of the run,
    where `-q` still shows it. It does not stop the run: the gates that run
    this suite read only its exit code and stdout, and most of the suite
    needs none of the extras.

    It checks the interpreter running this pytest. The RED-gate probes run a
    child pytest the gate resolves for their own worktree, which may be a
    different one; those probes carry their own detector
    (`_fail_if_the_child_lacks_pytest_cov`).
    """
    try:
        report = _dev_extras_report(_PYPROJECT)
    except Exception as exc:  # noqa: BLE001 — a report must not fail the run
        report = f"could not check the dev extras: {exc!r}"
    if report:
        terminalreporter.section("environment not provisioned", sep="!")
        terminalreporter.line(report)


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
