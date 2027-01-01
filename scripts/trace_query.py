#!/usr/bin/env python3
"""Minimal trace query for the kit's run telemetry (ISSUE-001, baseline scope).

Reads BOTH of the kit's local telemetry streams on its default path and
prints per-session baseline metrics — the numbers used to compare harness
changes (ISSUE-030..033) before/after:

    turns, tool calls, tool failures, subagent spawns (by type),
    checkpoint runs / failures (by phase), wall-clock duration,
    script events (by event_type) and how many of them are unattributed

The two streams:

1. ``.claude/run/events.jsonl`` — the ISSUE-001 shape-only HOOK trace
   written by ``project/.claude/hooks/agent_state.py``, keyed by
   ``session_id`` and ``event``.
2. ``.claude/runs/<run-id>.jsonl`` — the ISSUE-067 shared EMITTER stream
   written by ``scripts/kit_telemetry.py``, keyed by ``event_type``, with
   the run id in the file name. Added here by ISSUE-071: until then the
   emitter stream was write-only — nothing read it on any default path —
   so the instrument's only output was a file no code opened plus a stdout
   line on 100% of runs. Removing that line (ISSUE-071's scarcity fix)
   is only honest if the record it defers to is actually readable, which
   is this. The ``unattributed events`` count is the aggregate readout
   that replaces the per-emit line: it answers "how many events lost their
   ``KIT_RUN_ID`` attribution" once, for the whole stream.

Usage:
    python3 scripts/trace_query.py summary [events.jsonl ...]
    python3 scripts/trace_query.py summary --json [events.jsonl ...]

Token usage is not hook-visible; record it alongside the baseline from
`claude -p --output-format json` (headless) or /cost (interactive).

Reading (ISSUE-097). Both streams are workspace files: anything with write
access to the checkout can put anything there. So:

- A trace this tool chose itself is opened without blocking and must be a
  regular file. A FIFO, socket, device or directory there is skipped, not
  waited on. A path the caller NAMED is the caller's choice: a pipe or
  `/dev/stdin` is read to its end, under the same byte cap. A named pipe
  is given two seconds to gain a writer (`summary p & cat events > p`
  starts the reader first) and is then reported as holding nothing.
- With no paths given, the tool reads the current directory, the main
  checkout and every linked worktree git knows of (the emitter writes under
  whichever of them the caller stood in). A checkout outside the main
  checkout's tree is named and not read; run FROM such a worktree, the
  tool reads that worktree alone, because nothing there says it has a
  main checkout the emitter would have used. Under each, ``.claude/runs`` must
  resolve inside that checkout, a run file's name must be a run id the
  emitter would have written, and it must be a plain, singly linked file —
  the emitter's own rules, imported from ``kit_telemetry``.
- Paths given on the command line are the caller's choice and are read
  wherever they are; they still must be regular files.
- A ``ts`` that is not a timestamp is ignored, and stderr says how many
  records carried one. The record itself is still counted: leaving it out
  would let a bad stamp hide an event from every count.
- A file reached under two names (two spellings of one checkout on a
  case-insensitive filesystem) is read once.
- What is skipped is reported on stderr, one ``trace_query:`` line each.
  The summary on stdout is what was read; stderr says what was not. Two
  things are not worth a line: a default trace file that does not exist,
  and a worktree whose directory is gone (a record git has not pruned).
- Not closed: a directory swapped for a symlink between the containment
  check and the open. The emitter opens under directory handles
  (ISSUE-095); this reader checks by name.

Env knobs:
    KIT_TRACE_QUERY_MAX_BYTES — most bytes read from one trace file
        (default 67108864, 64 MiB). A longer file is read up to the cap,
        the line the cap cuts through is dropped, and stderr says so.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kit_telemetry  # noqa: E402 — sibling script, see the sys.path line above

DEFAULT_TRACE = Path(".claude/run/events.jsonl")

# The emitter's layout, imported rather than re-typed, so the path written
# and the path read are ONE value (ISSUE-071 AC-4; pinned by identity in
# tests/test_kit_telemetry.py::TestIssue071StreamHasANamedConsumer).
DEFAULT_RUNS_DIR = kit_telemetry.RUNS_SUBDIR


def default_trace_paths(root: str | Path = Path(".")) -> list[Path]:
    """Every trace this tool reads when given no explicit paths."""
    base = Path(root)
    return [base / DEFAULT_TRACE, *sorted((base / DEFAULT_RUNS_DIR).glob("*.jsonl"))]


MAX_BYTES_ENV = "KIT_TRACE_QUERY_MAX_BYTES"
DEFAULT_MAX_BYTES = 64 * 1024 * 1024

#: What a timestamp looks like, before anything tries to parse it: the hook
#: trace's ``2026-01-01T00:00:00`` with an optional offset, and the
#: emitter's ``datetime.isoformat()`` with microseconds. Bounded on purpose.
_TS_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:?\d{2})?",
    re.ASCII,
)


def _max_bytes() -> int:
    raw = os.environ.get(MAX_BYTES_ENV, "").strip()
    if re.fullmatch(r"[0-9]{1,15}", raw) and int(raw) > 0:
        return int(raw)
    return DEFAULT_MAX_BYTES


def _parse_ts(ts: object):
    """A timezone-aware datetime, or None for anything that is not one.

    Never raises: the value comes from a file. A timestamp with no offset
    is read as UTC, so one session's events compare with each other
    whichever stream they came from.
    """
    if not isinstance(ts, str) or not _TS_RE.fullmatch(ts):
        return None
    # `Z` and `+0900` are spelled out for Python 3.10 and older, whose
    # `fromisoformat` reads neither; 3.11 reads both as they are.
    text = ts[:-1] + "+00:00" if ts.endswith("Z") else ts
    if re.search(r"[+-]\d{4}$", text):
        text = text[:-2] + ":" + text[-2:]
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None  # shaped like a timestamp, not a date: month 13
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _read_regular(path: Path, cap: int, plain: bool = False,
                  seen: set | None = None, named: bool = False):
    """``(data, note)`` — the first ``cap`` bytes of a regular file.

    With ``seen``, a file already in it (by device and inode) returns
    ``(None, None)``: read before under another name, nothing to say.

    ``data`` is None when the file was not read, and ``note`` says why; a
    file cut at the cap returns its data AND a note. The open never waits:
    ``O_NONBLOCK`` returns at once on a FIFO with no writer, and the
    ``fstat`` that follows asks the descriptor, not the name. ``plain`` adds
    the emitter's rules for a file it wrote: not a symlink, one link.

    ``named`` is a path the caller gave on the command line. It may also be
    a pipe or a character device (``/dev/stdin``, ``<(…)``). The open still
    never waits; a pipe is given ``PIPE_WAIT_SECONDS`` for its first byte,
    and the READ then waits for a writer that is there. A pipe nobody
    writes to is reported as holding nothing.
    """
    flags = (os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
             | getattr(os, "O_NOCTTY", 0))
    if plain:
        flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        return None, f"could not be opened ({exc.strerror or exc.__class__.__name__})"
    except ValueError:
        return None, "could not be opened (not a usable path)"  # a NUL byte
    try:
        info = os.fstat(fd)
        stream = named and (stat.S_ISFIFO(info.st_mode) or stat.S_ISCHR(info.st_mode))
        if not (stat.S_ISREG(info.st_mode) or stream):
            return None, "is not a regular file"
        if stream:
            if stat.S_ISFIFO(info.st_mode):
                _await_writer(fd)
            os.set_blocking(fd, True)
        if plain and info.st_nlink != 1:
            return None, f"has {info.st_nlink} links"
        if seen is not None:
            identity = (info.st_dev, info.st_ino)
            if identity in seen:
                return None, None
            seen.add(identity)
        chunks, left = [], cap + 1
        while left > 0:
            chunk = os.read(fd, min(left, 1 << 20))
            if not chunk:
                break
            chunks.append(chunk)
            left -= len(chunk)
    except OSError as exc:
        return None, f"could not be read ({exc.strerror or exc.__class__.__name__})"
    finally:
        os.close(fd)
    data = b"".join(chunks)
    if stream and not data:
        return None, "is a pipe with nothing to read"
    if len(data) > cap:
        cut = data.rfind(b"\n", 0, cap)
        return data[:cut + 1], (
            f"is longer than {cap} bytes; only the first {cut + 1} were read "
            f"(set {MAX_BYTES_ENV} to read more)")
    return data, None


#: How long a pipe the caller named is given to gain a writer. `mkfifo p;
#: summary p & cat events > p` starts the reader first; waiting for ever is
#: what a planted FIFO would exploit.
PIPE_WAIT_SECONDS = 2.0


def _await_writer(fd: int) -> None:
    """Return when the pipe holds a byte, or the wait is over. What the
    blocking read after it then does is right either way: it waits for a
    writer that is there, and ends at once when there is none."""
    try:
        import fcntl
        import termios
    except ImportError:
        return
    deadline = time.monotonic() + PIPE_WAIT_SECONDS
    while time.monotonic() < deadline:
        try:
            waiting = fcntl.ioctl(fd, termios.FIONREAD, b"\0\0\0\0")
        except OSError:
            return
        if any(waiting):
            return
        time.sleep(0.02)


def checkout_roots(start: str | Path = Path(".")):
    """``(roots, notes)`` — every checkout whose traces a bare ``summary``
    reads: ``start``, and when ``start`` is a checkout's root, the main
    checkout and each linked worktree recorded under the main checkout's
    ``.git/worktrees``. No subprocess runs.

    A worktree outside the main checkout's tree is not read, and is named
    in ``notes``: the emitter would not have written there either.
    """
    try:
        base = Path(start).resolve()
    except OSError:
        # The working directory was removed under us (a cleaned-up
        # worktree). There is nowhere to read from, and that is an answer.
        return [], ["not read: the working directory no longer exists"]
    roots, notes = [base], []
    main = kit_telemetry._main_repo_root(base)
    if main is None:
        return roots, notes
    main = main.resolve()
    candidates = [main]
    records_dir = _git_dir(main) / "worktrees"
    try:
        names = sorted(entry.name for entry in os.scandir(records_dir))
    except (FileNotFoundError, NotADirectoryError):
        names = []  # no worktree was ever added, or `.git` is no repository
    except OSError as exc:
        names = []
        notes.append(f"not read: worktrees under {_safe(records_dir)} could not "
                     f"be listed ({exc.strerror or exc.__class__.__name__})")
    for record in (records_dir / name / "gitdir" for name in names):
        if not os.path.lexists(record):
            continue
        data, note = _read_regular(record, 4096)
        first = (data or b"").decode("utf-8", "replace").strip().splitlines()[:1]
        if data is None or not first:
            # A worktree git knows of and we cannot locate: its events are
            # missing from the summary, so it is said.
            notes.append(f"not read: worktree record {_safe(record)} "
                         f"{note or 'is empty'}")
            continue
        # git writes this path absolute, or relative to the record's own
        # directory (`worktree.useRelativePaths`) — never to ours.
        candidates.append((record.parent / first[0]).parent)
    # One directory, one root, however it is spelled: on a case-insensitive
    # filesystem `.worktrees/feat` and `.WORKTREES/FEAT` resolve to two
    # paths and are one place.
    own = _identity(base)
    seen = {own}
    known = False  # whether `main` counts `base` among its checkouts
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
            inside = resolved.is_relative_to(main)
        except (OSError, RuntimeError, ValueError):
            # A loop, or a NUL byte: not a path to anywhere.
            notes.append(f"not read: checkout {_safe(candidate)} cannot be resolved")
            continue
        if not inside:
            notes.append(f"not read: checkout {_safe(candidate)} is outside "
                         f"the project root {_safe(main)}")
            continue
        identity = _identity(resolved)
        known = known or (identity is not None and identity == own)
        if identity is None or identity in seen:
            # Already a root; or gone — a worktree removed without
            # `git worktree prune` leaves its record behind and holds
            # nothing to read, which is not worth a line on every run.
            continue
        seen.add(identity)
        roots.append(resolved)
    if not known:
        # `main` was reached by walking UP: this directory has no `.git`,
        # or one that names no repository (a dangling link, a FIFO, a file
        # of anything). The repository found is the one it merely sits
        # under (a project in a home directory that is a dotfiles
        # repository), so it reads itself, as it always did.
        return [base], []
    return roots, notes


def _git_dir(main: Path) -> Path:
    """Where the main checkout keeps its worktree records: ``.git``, or
    the directory a ``.git`` FILE points at (a submodule, or
    ``--separate-git-dir``)."""
    dot_git = main / ".git"
    if dot_git.is_dir():
        return dot_git
    data, _note = _read_regular(dot_git, 4096)
    for line in (data or b"").decode("utf-8", "replace").splitlines():
        if line.startswith("gitdir:"):
            try:
                return (main / line.split(":", 1)[1].strip()).resolve()
            except (OSError, RuntimeError, ValueError):
                break
    return dot_git


def _identity(directory: Path):
    """``(device, inode)`` of a directory, or None when it is not one."""
    try:
        info = os.stat(directory)
    except (OSError, ValueError):
        return None
    return (info.st_dev, info.st_ino) if stat.S_ISDIR(info.st_mode) else None


def _inside(path: Path, root: Path) -> bool:
    try:
        return path.resolve().is_relative_to(root)
    except (OSError, RuntimeError, ValueError):
        return False


def default_sources(start: str | Path = Path(".")):
    """``(paths, notes)`` for a bare ``summary``: the two streams of every
    checkout, with the emitter's containment and run-id rules applied."""
    roots, notes = checkout_roots(start)
    paths: list[Path] = []
    for root in roots:
        # The hook trace has another writer (`agent_state.py`), which
        # appends through whatever `.claude/run` is, links included. The
        # reader holds a file to its WRITER's rules, and that writer has
        # none: the trace is read where it is, as it always was.
        paths.append(root / DEFAULT_TRACE)
        runs = root / DEFAULT_RUNS_DIR
        if not _inside(runs, root):
            notes.append(f"not read: {_safe(runs)} resolves outside {_safe(root)}")
            continue
        try:
            names = sorted(entry.name for entry in os.scandir(runs))
        except FileNotFoundError:
            continue  # no run was ever recorded here
        except OSError as exc:
            # `glob` swallowed this, and a directory that cannot be listed
            # read exactly like a project with no telemetry.
            notes.append(f"not read: {_safe(runs)} could not be listed "
                         f"({exc.strerror or exc.__class__.__name__})")
            continue
        for path in (runs / name for name in names if name.endswith(".jsonl")):
            if kit_telemetry._RUN_ID_RE.fullmatch(path.name[:-len(".jsonl")]):
                paths.append(path)
            else:
                notes.append(f"not read: {_safe(path)} is not named for a run id")
    return paths, notes


def _emitter_wrote(path: Path) -> bool:
    """Whether a default path is a run file (``.claude/runs/<id>.jsonl``),
    as against the hook trace."""
    return path.parent.name == DEFAULT_RUNS_DIR.name


def read_traces(paths: list[Path], default: bool = False):
    """``(events, notes)``. ``default`` marks paths this tool chose itself:
    a missing one is not worth a line, and each must be a plain file."""
    events: list[dict] = []
    notes: list[str] = []
    cap = _max_bytes()
    seen: set | None = set() if default else None
    for path in paths:
        if default and not os.path.lexists(path):
            continue
        data, note = _read_regular(path, cap, seen=seen, named=not default,
                                   plain=default and _emitter_wrote(path))
        if note is not None:
            notes.append(f"{'not read' if data is None else 'cut short'}: "
                         f"{_safe(path)} {note}")
        if data is None:
            continue
        bad_ts: list[int] = []
        for number, line in enumerate(
                data.decode("utf-8", "replace").split("\n"), 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except (ValueError, RecursionError):
                continue  # tolerate a torn line; telemetry must never hard-fail
            # Review fix (PR #143): a line can be VALID JSON and still not be
            # an event — `123`, `"x"`, `null`, `[]` all parse. These files
            # are workspace state anyone with write access to the checkout
            # can plant (validate on read).
            if not isinstance(obj, dict):
                continue
            if "ts" in obj and _parse_ts(obj["ts"]) is None:
                bad_ts.append(number)
            events.append(obj)
        if bad_ts:
            notes.append(
                f"{len(bad_ts)} record(s) in {_safe(path)} carry a ts that is "
                f"not a timestamp (first at line {bad_ts[0]}); counted, and "
                "left out of the wall-clock")
    return events, notes


def _report(notes: list[str]) -> None:
    for note in notes:
        print(f"trace_query: {note}", file=sys.stderr)


def load_events(paths: list[Path]) -> list[dict]:
    """The events of the given traces; what was skipped goes to stderr."""
    events, notes = read_traces(paths)
    _report(notes)
    return events


def _label(value: object, default: str) -> str:
    """A grouping key read from a trace: always a bounded string, so a list
    where a name belongs cannot raise, and no key is unbounded."""
    if value is None:
        return default
    if isinstance(value, str):
        # A lone surrogate (`"\\ud800"` parses) cannot be written to a
        # UTF-8 stdout; it is replaced here, once, for every output.
        return value[:200].encode("utf-8", "replace").decode("utf-8")
    if isinstance(value, (bool, int, float)):
        return repr(value)[:200]
    # A list or an object: its type is the label. `repr` of a value nested
    # deeply enough to have parsed overflows the stack.
    return f"<{type(value).__name__}>"


def summarize(events: list[dict]) -> dict:
    """Group by session_id and compute baseline metrics."""
    sessions: dict[str, dict] = {}
    for ev in events:
        sid = _label(ev.get("session_id"), "(no-session)")
        s = sessions.setdefault(sid, {
            "turns": 0, "tool_calls": 0, "tool_failures": 0,
            "subagents": Counter(), "checkpoints": Counter(),
            "checkpoint_failures": Counter(), "first_ts": None, "last_ts": None,
            "script_events": Counter(), "unattributed": 0,
        })
        ts = _parse_ts(ev.get("ts"))
        if ts is not None:
            if s["first_ts"] is None or ts < s["first_ts"]:
                s["first_ts"] = ts
            if s["last_ts"] is None or ts > s["last_ts"]:
                s["last_ts"] = ts

        event = ev.get("event")
        if event == "UserPromptSubmit":
            s["turns"] += 1
        elif event == "PreToolUse":
            s["tool_calls"] += 1
        elif event == "PostToolUseFailure":
            s["tool_failures"] += 1
        elif event == "SubagentStart":
            s["subagents"][_label(ev.get("agent_type"), "unknown")] += 1

        # Emitter-stream shape (scripts/kit_telemetry.py): keyed by
        # `event_type`, not `event`, so the two schemas never collide.
        event_type = ev.get("event_type")
        if event_type is not None:
            s["script_events"][_label(event_type, "unknown")] += 1
            if ev.get("run_id_fallback"):
                s["unattributed"] += 1

        cp = ev.get("checkpoint")
        if isinstance(cp, dict) and event in ("PostToolUse", "PostToolUseFailure"):
            phase = _label(cp.get("phase"), "unknown")
            s["checkpoints"][phase] += 1
            if ev.get("checkpoint_ok") is False:
                s["checkpoint_failures"][phase] += 1

    out = {}
    for sid, s in sessions.items():
        duration = None
        if s["first_ts"] is not None and s["last_ts"] is not None:
            duration = int((s["last_ts"] - s["first_ts"]).total_seconds())
        out[sid] = {
            "turns": s["turns"],
            "tool_calls": s["tool_calls"],
            "tool_failures": s["tool_failures"],
            "subagent_spawns": dict(s["subagents"]),
            "checkpoint_runs": dict(s["checkpoints"]),
            "checkpoint_failures": dict(s["checkpoint_failures"]),
            "duration_seconds": duration,
            "script_events": dict(s["script_events"]),
            "unattributed_events": s["unattributed"],
        }
    return out


def _safe(value: object) -> str:
    """Render a value READ from a trace file as a single printable token.

    Review fix (PR #143). ``.claude/runs/*.jsonl`` and the hook trace are
    workspace files, i.e. untrusted input on read (review lesson 5), and
    every value below reaches stdout verbatim. ``kit_telemetry._quote``
    is this exact defence on the WRITE side, and its docstring says why:
    ``repr`` escapes newlines, so a crafted value "cannot forge a second
    line that reads like an all-clear". PR #141's review already had to
    extend that defence from one announcement site to all of them (review
    lesson 16); ISSUE-071 added a NEW output surface that re-opened the
    same hole on the other side of the same data. Measured before this
    fix: a planted ``event_type`` of ``"benign\\n  unattributed events: 0"``
    made ``summary`` print a fabricated clean block while the true
    unattributed count was 2 — forging precisely the aggregate this issue
    substituted for the per-emit stdout line.

    Ordinary values are returned untouched so the normal readout stays
    readable; only a value carrying a control character is escaped. Making
    every key a ``str`` also keeps ``sorted()`` below from raising on a
    stream that mixes key types.
    """
    text = str(value)
    return text if text.isprintable() else repr(text)


def _join(counter: dict) -> str:
    return ", ".join(f"{k}×{v}" for k, v in sorted(
        (_safe(key), count) for key, count in counter.items()
    )) or "—"


def print_summary(summary: dict) -> None:
    for sid, s in summary.items():
        print(f"session {_safe(sid)}")
        print(f"  turns:               {s['turns']}")
        print(f"  tool calls:          {s['tool_calls']}  (failures: {s['tool_failures']})")
        print(f"  subagent spawns:     {_join(s['subagent_spawns'])}")
        print(f"  checkpoint runs:     {_join(s['checkpoint_runs'])}")
        print(f"  checkpoint failures: {_join(s['checkpoint_failures'])}")
        dur = s["duration_seconds"]
        print(f"  wall-clock:          {dur}s" if dur is not None else "  wall-clock:          —")
        print(f"  script events:       {_join(s['script_events'])}")
        # The aggregate that replaced ISSUE-067's per-emit stdout line
        # (ISSUE-071). The remediation names the knob only when there is
        # something to remediate — printing "set KIT_RUN_ID" next to a zero
        # would re-introduce, inside the fix, the always-on noise the fix
        # removes (review lesson 2 reads "name the knob in the failure
        # message", not "in every message").
        unattributed = s["unattributed_events"]
        hint = f"  (set {kit_telemetry.RUN_ID_ENV} to attribute them)" if unattributed else ""
        print(f"  unattributed events: {unattributed}{hint}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Query kit run telemetry.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_sum = sub.add_parser("summary", help="Per-session baseline metrics.")
    p_sum.add_argument("traces", nargs="*", type=Path, default=None,
                       help=(f"trace paths (default: {DEFAULT_TRACE} plus "
                             f"{DEFAULT_RUNS_DIR}/*.jsonl)"))
    p_sum.add_argument("--json", action="store_true", help="Machine-readable output.")
    args = parser.parse_args()

    if args.traces:
        events, notes = read_traces(args.traces)
    else:
        paths, notes = default_sources()
        events, more = read_traces(paths, default=True)
        notes += more
    _report(notes)
    summary = summarize(events)
    if not summary:
        print("no events found", file=sys.stderr)
        sys.exit(1)
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print_summary(summary)


if __name__ == "__main__":
    main()
