# SPEC-150: What the api gate reports when it cannot establish whether api tests exist

> Linked Issue: ISSUE-150
> Status: `accepted`
> Date: 2026-12-31
> Author: kit maintainer

## Problem

`run_gate_api` (scripts/verify_gates.py) folds every outcome of
`pytest --collect-only -q -m api` into one boolean: `has_api_tests` is True
only for exit 0. A project with no OpenAPI spec and an api test module that
fails to import collects with exit 2, `no tests collected, 1 error`, so the
gate reports `SKIP: api` and `main()` exits 0. A broken api contract suite is
invisible to `/ship`. The function also runs `uv add --dev schemathesis` (or
`pip3 install schemathesis`) on the PROJECT whenever a spec exists and the
tool is absent: a verdict-producing gate edits the subject it is checking.
Two repairs inside ISSUE-147 each shipped a Critical, because removing the
installer and fixing the predicate are one decision.

## Context

The exit-code oracle was measured 2026-12-31 with real pytest 9.0.3 on
Python 3.11. Each row is a temporary project with a `pytest.ini` that
registers the `api` marker. It is pinned by
`tests/test_api_gate_subject.py::test_the_collect_oracle`:

| Project | `--collect-only -q -m api` | without `-m api` |
|---|---|---|
| no api tests (one plain test) | 5 `no tests collected (1 deselected)` | 0 |
| api tests present | 0 `1 test collected` | 0 |
| api tests present but failing | 0 `1 test collected` | 0 |
| api module import error | 2 `no tests collected, 1 error` | 2 |
| api module syntax error | 2 `no tests collected, 1 error` | 2 |
| unregistered marker, `--strict-markers` | 0 `1 test collected` | 0 |
| unrelated module import error | 2 `1 test collected, 1 error` | 2 |
| conftest import error | 4 (empty stdout) | 4 |
| broken ini | 4 (empty stdout) | 4 |
| no tests at all | 5 `no tests collected` | 5 |
| `addopts = --continue-on-collection-errors`, api module import error | 1 `… 1 error` | 1 |
| the same with `-q` in addopts (verbosity −2) | 1, no summary; `ERROR tests/test_api.py` | 1 |
| a conftest mapping exit 5 to 0 | 0 `no tests collected (1 deselected)` | 0 |
| interpreter without pytest | 1, stderr `No module named pytest` | 1 |

The kit's own `_run` turns a timeout into exit 124 and an interpreter it
cannot execute (no Python at all) into exit 127.

The verdict surface: `GateResult.status` already supports
`pass | fail | skip | warn`. `main()` exits 1 only on a blocking `fail`
(`has_blocking_failure`). `warn` is printed but does not block. ISSUE-118's
`resolve_interpreter` refusal, a declared environment that cannot be used, is
already a blocking `fail` once the gate has a subject. That rule is not
reopened here.

## Options

### Option A: Classify the collect exit code; fail on a collection error, warn when nothing can test

- **Approach**: Map the collect run to four states.
  - `present`: exit 0. Run `pytest -m api` and report its pass or fail
    (blocking). When a spec exists and `schemathesis` is on PATH, also run
    schemathesis; either failing fails the gate. With a server config, both
    run under one server start (ISSUE-175; this PR first let schemathesis
    decide alone, as on 0.13.3). With a spec and no schemathesis, a
    passing api suite is a `warn` saying the spec was not tested.
  - `absent`: exit 5. With a spec, schemathesis runs if it is on PATH.
    Otherwise the gate reports `warn`: a spec exists and nothing here
    tested it. With no spec, it skips: "No OpenAPI spec and no pytest -m api
    tests collected".
  - `broken`: exit 2, 3 or 4. Report a blocking `fail` that quotes the
    collector output, because pytest could not collect the suite and the
    gate cannot claim the api tests are absent.
  - `unavailable`: exit 127, or exit 1 with `No module named pytest`. With
    a spec, schemathesis runs if it is on PATH; otherwise the gate warns.
    With no spec, it skips and says pytest could not be run, so api tests
    were not looked for.

  A timeout (124) or any other exit is `warn`: not established, not blocking.
  A passing schemathesis does not lift an `unknown` state to `pass`. Exit 2
  from a wrapper argv (`uv run … python`, `poetry run python`) counts as
  `broken` only when stdout carries pytest's `N error(s)` summary, because
  `uv run` also exits 2 on its own failures (measured: a bad flag, a broken
  `pyproject.toml`, with stdout empty). Otherwise it is `unknown` (PR #214
  review). Exit 1 with pytest's `N error(s)` summary is also `broken`,
  because `--continue-on-collection-errors` in addopts makes a collection
  error exit 1. A `broken` state in a project with no positive Python sign
  (the unit gate's signal, any pytest or packaging config, `setup.py`, or
  requirements files), such as an express, Go or Rust service with a stray
  `.py`, is a `warn`, not a FAIL. With a spec and schemathesis on PATH,
  schemathesis still decides there, as on 0.13.3 (rounds 5-6). The api gate also applies to express/fastify
  projects, whose unit gate runs npm, and there a stray `.py` blocked
  nothing on 0.13.3. The warn's remedy names `uv tool install
  schemathesis`, because the gate looks schemathesis up on PATH and
  `uv add --dev` would not clear the warn. The CLI prints a warn's last
  lines, as it does for a FAIL (round 4). "Pytest reported an error" means
  its final summary line carries `N error(s)`, or, at verbosity −2 where
  that line is dropped, a line starts with `ERROR <path>`. A node ID such as
  `[returns 2 errors]` is never read (round 9). On exit 0, only the final
  summary line is read, both for an error and for `no tests collected`, so
  a test printing `ERROR …` under `-s` or a node ID `[no tests collected]`
  changes nothing (round 10). Exit 0 whose stdout says `no tests collected` is
  `absent`: the text can only move exit 0 out of `present`, never into it
  (round 7). Unless pytest reported an error, which makes it `broken`
  whatever the exit code. A `tests/` folder is a Python sign only when it
  holds a Python test module (Cargo's `tests/*.rs` is not). A declared
  locked environment (`uv.lock`, `poetry.lock`, a corroborated `.venv/`)
  is a sign, but a bare `.venv/` is not, as in ISSUE-118 (round 8). The installer is deleted.
- **Pros**: every row of the oracle has one stated verdict. The two
  Criticals are closed by construction: a broken suite cannot skip, and a
  machine without pytest cannot produce a blocking FAIL. No text probe
  decides a state; the stderr check only separates exit 1's single
  non-pytest cause.
- **Cons**: an import error in a module that holds no api tests (row
  "unrelated module import error") now fails the api gate too. The unit gate
  fails on the same suite anyway, so `/ship` was blocked already. A project
  with a spec and no tool, which was a blocking FAIL on `main` once the
  installer failed, becomes a `warn`.
- **Trade-off**: −1 project mutation (`uv add`/`pip3 install`), +1 blocking
  FAIL class (collection error with no spec, 2 rows of the oracle), −1 blocking
  FAIL class (spec without a tool → `warn`), 1 collect run as today.

### Option B: Collect twice — without `-m api`, then with it

- **Approach**: Run `--collect-only` on the whole suite first to separate
  "the suite is broken" from "the marker matches nothing", then classify the
  `-m api` run.
- **Pros**: the question asked is closer to the one the issue states.
- **Cons**: the oracle shows the two runs return the SAME exit code in every
  error row (2/2, 4/4). The extra run adds no information and doubles the
  collection time on every `/ship`.
- **Trade-off**: +1 collect run (up to +30 s per gate run), +0 rows decided
  differently from Option A in the measured oracle.

### Option C: Parse the summary line's error count

- **Approach**: Read `N errors` / `no tests collected` from the last line of
  stdout and decide from the text.
- **Pros**: separates "1 test collected, 1 error" (an api test was found
  next to a broken module) from "no tests collected, 1 error".
- **Cons**: the conftest and ini rows print nothing to stdout, and the
  summary wording has changed between pytest majors. The second ISSUE-147
  attempt shipped a Critical from exactly this probe ordering.
- **Trade-off**: +1 text dependency on pytest's summary wording, 2 of 11
  oracle rows with empty stdout left undecidable.

## Decision

**Chosen: Option A.** Its trade-off line removes the project mutation and
both Criticals with no extra collect run. The added blocking class covers
only suites pytest itself cannot collect, which the unit gate already
blocks. Option B was rejected on the measured oracle, because its second run
never changes a code. Option C was rejected because two oracle rows have no
text to parse.

## Trade-offs Accepted

- A spec with no api tests and no `schemathesis` on PATH is a `warn`, not a
  blocking FAIL. The gate states that nothing tested the contract and how to
  fix it. Installing a tool into the project to make the verdict possible
  was the alternative, and it is what is being removed.
- A collection error anywhere in the suite fails the api gate, even when the
  broken module holds no api tests.
- A collect run that times out is a `warn`, not established either way.

## Migration

1. Delete the `_ensure_tool("schemathesis", …)` block from `run_gate_api`.
2. Replace `has_api_tests` with the four-state classification above.
3. Replace `test_run_gate_api_is_BYTE_IDENTICAL_to_main` (ISSUE-147's revert
   pin), and the structural test that checks it, with
   `tests/test_api_gate_subject.py`. Every row there runs real pytest; none
   supplies collector output.

No user action is needed. A project that relied on the gate installing
schemathesis gets a `warn` naming the install command.

## Rollback

`git revert` of the PR. The function returns to the form ISSUE-147 left,
installer included. The signal is a project whose api gate now fails on a
collection error that the owner judges unrelated. Rollback is one commit,
under 10 minutes.

## Open Questions

Decided by ISSUE-175 (each row in `tests/test_api_gate_subject.py`):

- The collect runs with `--verbosity=-1` after the project's addopts, so
  pytest's stock reporter always prints its summary line. It is read with
  ANSI codes stripped, because colour forced by addopts or
  `PY_COLORS`/`FORCE_COLOR` wraps the summary, and pytest-pretty colours its
  lines even under `--color=no`. On a non-zero exit, pytest's other reports
  also count as its own, as on main: `ERROR <path>` lines, pretty's final
  `N error` line, and its `!!! … !!!` banners (`pytest.exit()` or
  `KeyboardInterrupt` in `pytest_sessionstart`). Before, `addopts = -q` together with a hook that forces
  exit 0 read as `present`, and the forced-0 api run passed. The summary
  only moves exit 0 out of `present`. An exit 0 without it is still
  `present`, because a reporter plugin can replace it (pytest-pretty, which
  ignores `--color=no`) and pytest 5 prints `no tests ran`. So a hook
  forcing exit 0 under such a reporter still passes, as on 0.13.3.
- `unavailable` with a spec and a passing schemathesis is a `warn` for a
  project with a Python sign, and stays a PASS for one without (JS).
- With a server config, one `gate_server.sh` lifecycle runs both the
  collected `pytest -m api` suite and schemathesis, each with its own exit
  code. If the server never comes up, that is one failed run.
- Through `uv`/`poetry`, an exit 2 is pytest's when pytest printed its
  summary line (an import error, a `KeyboardInterrupt` while collecting) or
  its `_pytest.outcomes.Exit` banner (`pytest.exit()` in
  `pytest_sessionstart`, before any summary). It is then a FAIL, as with a
  direct interpreter. An exit 2 with neither (uv's own failures print
  nothing on stdout) is the wrapper's, and that one stays a `warn`.
- With a server config, the commands share one timeout: their former
  budgets plus the server's worst-case boot wait (3 × `server_timeout` + 1s,
  since each health poll can also spend 2s in `curl`). The markers' per-run
  nonce guards against accidental marker lines, not a test that reads `ps`;
  the agreement with the run's exit is what keeps a failure from passing. A test that hangs runs it out, and
  every command's output is lost, schemathesis's included (no per-command
  `timeout`: macOS ships none). The result is a FAIL, where 0.13.3 never
  ran that test. That run is named for the commands, not the
  server; only `gate_server.sh`'s own messages name the server.
- Kept: a bare `.venv/` is not a Python sign (PR #157), so a broken suite
  outside the root and `tests/` in such a project stays a `warn`.

- Should a spec with no tool be a blocking FAIL once the kit ships its own
  schemathesis runner? Owner: kit maintainer, by the next release that adds
  one.
- `run_gate_load` has the same shape of installer (out of scope here).
  Owner: kit maintainer, file when this lands.
