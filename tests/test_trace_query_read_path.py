"""ISSUE-097 — `trace_query.py` reads workspace files, and until this issue
it read them with none of the defences their writer has.

What a workspace writer could do before: hang `summary` with a FIFO at a
trace path, crash it with a directory, a byte that is not UTF-8, a `ts` that
is not a string, or a list where a name belongs — and events written from a
worktree were missing from a summary run on main, with nothing saying so.

Every hang direction runs in a child process with a timeout: the defect is
a stall, and a stall in-process would take the suite with it.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import kit_telemetry as kt  # noqa: E402
import trace_query as tq  # noqa: E402

CLI = SCRIPTS_DIR / "trace_query.py"
TIMEOUT_RC = 124
PROBE_TIMEOUT = float(os.environ.get("KIT_TELEMETRY_PROBE_TIMEOUT", "") or 20)

GOOD = {"ts": "2026-01-01T00:00:00+00:00", "event_type": "gate_ran",
        "skill_or_script": "s", "payload": {}}


@pytest.fixture(autouse=True)
def _hermetic_env(monkeypatch):
    for name in (tq.MAX_BYTES_ENV, kt.PROJECT_DIR_ENV, kt.RUN_ID_ENV,
                 "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)


def _lines(*records) -> str:
    return "".join(json.dumps(r) + "\n" for r in records)


def _runs(root: Path) -> Path:
    runs = root / ".claude" / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    return runs


def _summary(cwd: Path, *args: str, env: dict | None = None):
    """`summary --json` in a child process: (rc, parsed stdout or None, stderr).
    A run that does not return is rc 124, apart from every other outcome."""
    full = {k: v for k, v in os.environ.items()
            if k not in (tq.MAX_BYTES_ENV, "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    full.update(env or {})
    try:
        done = subprocess.run(
            [sys.executable, str(CLI), "summary", "--json", *args],
            capture_output=True, text=True, cwd=str(cwd), env=full,
            timeout=PROBE_TIMEOUT)
    except subprocess.TimeoutExpired:
        return TIMEOUT_RC, None, ""
    parsed = json.loads(done.stdout) if done.stdout.strip() else None
    return done.returncode, parsed, done.stderr


def _count(parsed: dict | None, event_type: str = "gate_ran") -> int:
    return sum(s["script_events"].get(event_type, 0) for s in (parsed or {}).values())


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.email=kit@example.invalid", "-c",
                    "user.name=kit", *args], cwd=str(cwd), check=True,
                   capture_output=True, text=True, timeout=60)


def _repo_with_worktree(tmp_path: Path, wt_at: Path | None = None):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "f.txt").write_text("x", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "init", "--no-verify")
    wt = wt_at or repo / ".worktrees" / "feat"
    _git(repo, "worktree", "add", "-q", "-b", "feat", str(wt))
    return repo.resolve(), wt.resolve()


# ── nothing placed at a trace path can make the command wait ──────────


class TestAPlantedNodeIsSkippedNotWaitedOn:
    def test_a_fifo_among_the_default_runs(self, tmp_path):
        runs = _runs(tmp_path)
        (runs / "good.jsonl").write_text(_lines(GOOD, GOOD))
        os.mkfifo(runs / "planted.jsonl")
        rc, parsed, err = _summary(tmp_path)
        assert rc != TIMEOUT_RC, f"HANG: summary did not return in {PROBE_TIMEOUT}s"
        assert rc == 0, err
        assert _count(parsed) == 2
        assert err.count("trace_query: ") == 1, err
        assert "planted.jsonl is not a regular file" in err, err

    def test_a_fifo_given_as_a_path(self, tmp_path):
        os.mkfifo(tmp_path / "pipe.jsonl")
        (tmp_path / "good.jsonl").write_text(_lines(GOOD))
        rc, parsed, err = _summary(tmp_path, "pipe.jsonl", "good.jsonl")
        assert rc != TIMEOUT_RC, f"HANG: summary did not return in {PROBE_TIMEOUT}s"
        assert rc == 0 and _count(parsed) == 1, err
        assert "not read: pipe.jsonl is a pipe with nothing to read" in err, err

    def test_a_fifo_at_the_hook_trace(self, tmp_path):
        _runs(tmp_path).joinpath("good.jsonl").write_text(_lines(GOOD))
        (tmp_path / ".claude" / "run").mkdir()
        os.mkfifo(tmp_path / ".claude" / "run" / "events.jsonl")
        rc, parsed, err = _summary(tmp_path)
        assert rc != TIMEOUT_RC
        assert rc == 0 and _count(parsed) == 1, err
        assert "events.jsonl is not a regular file" in err, err

    def test_a_fifo_where_git_records_a_worktree(self, tmp_path):
        repo, _wt = _repo_with_worktree(tmp_path)
        _runs(repo).joinpath("good.jsonl").write_text(_lines(GOOD))
        record = repo / ".git" / "worktrees" / "planted"
        record.mkdir()
        os.mkfifo(record / "gitdir")
        rc, parsed, err = _summary(repo)
        assert rc != TIMEOUT_RC, "HANG: the worktree record was read by name"
        assert rc == 0 and _count(parsed) == 1, err

    @pytest.mark.parametrize("kind", ["directory", "socket"])
    def test_other_nodes(self, kind, tmp_path):
        runs = _runs(tmp_path)
        (runs / "good.jsonl").write_text(_lines(GOOD))
        node = runs / "planted.jsonl"
        if kind == "directory":
            node.mkdir()
        else:
            held = socket.socket(socket.AF_UNIX)
            here = os.getcwd()
            os.chdir(runs)  # a socket path is short; the tmp path is not
            try:
                held.bind("planted.jsonl")
            finally:
                os.chdir(here)
        rc, parsed, err = _summary(tmp_path)
        assert rc == 0 and _count(parsed) == 1, err
        assert "Traceback" not in err
        assert "not read: " in err and "planted.jsonl" in err, err


# ── the emitter's rules, on the files the emitter writes ──────────────


class TestTheWritersRulesOnTheDefaultPath:
    def test_a_file_the_emitter_wrote_is_read(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv(kt.RUN_ID_ENV, "run-1")
        assert kt.emit_event("gate_ran", {}, script_name="s", project_path=tmp_path)
        rc, parsed, err = _summary(tmp_path)
        assert (rc, _count(parsed), err) == (0, 1, "")

    def test_a_symlinked_run_file_is_not_followed(self, tmp_path):
        runs = _runs(tmp_path)
        (runs / "good.jsonl").write_text(_lines(GOOD))
        elsewhere = tmp_path / "elsewhere.jsonl"
        elsewhere.write_text(_lines(GOOD, GOOD, GOOD))
        (runs / "linked.jsonl").symlink_to(elsewhere)
        rc, parsed, err = _summary(tmp_path)
        assert rc == 0 and _count(parsed) == 1, err
        assert "linked.jsonl could not be opened" in err, err

    def test_a_multiply_linked_run_file_is_not_read(self, tmp_path):
        runs = _runs(tmp_path)
        (runs / "good.jsonl").write_text(_lines(GOOD))
        elsewhere = tmp_path / "elsewhere.jsonl"
        elsewhere.write_text(_lines(GOOD, GOOD, GOOD))
        os.link(elsewhere, runs / "linked.jsonl")
        rc, parsed, err = _summary(tmp_path)
        assert rc == 0 and _count(parsed) == 1, err
        assert "linked.jsonl has 2 links" in err, err

    def test_a_name_that_is_not_a_run_id_is_not_read(self, tmp_path):
        runs = _runs(tmp_path)
        (runs / "good.jsonl").write_text(_lines(GOOD))
        (runs / "not a run id.jsonl").write_text(_lines(GOOD, GOOD))
        (runs / ("x" * 65 + ".jsonl")).write_text(_lines(GOOD, GOOD))
        rc, parsed, err = _summary(tmp_path)
        assert rc == 0 and _count(parsed) == 1, err
        assert err.count("is not named for a run id") == 2, err

    def test_a_runs_directory_linked_outside_is_not_read(self, tmp_path):
        project = tmp_path / "project"
        (project / ".claude").mkdir(parents=True)
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "good.jsonl").write_text(_lines(GOOD))
        (project / ".claude" / "runs").symlink_to(outside, target_is_directory=True)
        (project / ".claude" / "run").mkdir()
        (project / ".claude" / "run" / "events.jsonl").write_text(
            _lines({"ts": "2026-01-01T00:00:00", "event": "UserPromptSubmit",
                    "session_id": "s1"}))
        rc, parsed, err = _summary(project)
        assert rc == 0 and _count(parsed) == 0 and parsed["s1"]["turns"] == 1, err
        assert "runs resolves outside" in err, err

    def test_a_hook_trace_directory_linked_outside_is_read_as_before(self, tmp_path):
        """The hook (`agent_state.py`) appends through whatever `.claude/run`
        is. Its trace is held to its writer's rules, and that writer has no
        containment rule: a project that links `.claude/run` elsewhere had
        a summary on main and has one now. (An earlier round of PR #238
        refused it; that was a regression, and is withdrawn.)"""
        project = tmp_path / "project"
        _runs(project).joinpath("good.jsonl").write_text(_lines(GOOD))
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "events.jsonl").write_text(_lines(GOOD, GOOD, GOOD))
        (project / ".claude" / "run").symlink_to(outside, target_is_directory=True)
        rc, parsed, err = _summary(project)
        assert rc == 0 and _count(parsed) == 4, err
        assert err == ""

    def test_a_hook_trace_that_is_a_link_is_read_as_before(self, tmp_path):
        project = tmp_path / "project"
        (project / ".claude" / "run").mkdir(parents=True)
        real = tmp_path / "real.jsonl"
        real.write_text(_lines(GOOD, GOOD))
        (project / ".claude" / "run" / "events.jsonl").symlink_to(real)
        rc, parsed, err = _summary(project)
        assert rc == 0 and _count(parsed) == 2 and err == "", err

    def test_one_file_under_two_default_names_is_read_once(self, tmp_path):
        runs = _runs(tmp_path)
        (runs / "good.jsonl").write_text(_lines(GOOD))
        events, notes = tq.read_traces([runs / "good.jsonl", runs / "good.jsonl"],
                                       default=True)
        assert (len(events), notes) == (1, [])
        events, _notes = tq.read_traces([runs / "good.jsonl", runs / "good.jsonl"])
        assert len(events) == 2, "paths the caller gave are read as given"

    def test_paths_given_by_the_caller_are_read_where_they_are(self, tmp_path):
        """The caller's choice is not the workspace's: a link, a second
        link and any name are all read when named on the command line."""
        real = tmp_path / "real.jsonl"
        real.write_text(_lines(GOOD))
        (tmp_path / "a link.jsonl").symlink_to(real)
        os.link(real, tmp_path / "second.jsonl")
        rc, parsed, err = _summary(tmp_path, "a link.jsonl", "second.jsonl")
        assert (rc, _count(parsed), err) == (0, 2, "")

    def test_absent_default_files_are_not_worth_a_line(self, tmp_path):
        rc, parsed, err = _summary(tmp_path)
        assert (rc, parsed, err) == (1, None, "no events found\n")

    def test_an_absent_path_given_by_the_caller_is_named(self, tmp_path):
        rc, _parsed, err = _summary(tmp_path, "nope.jsonl")
        assert rc == 1
        assert "trace_query: not read: nope.jsonl could not be opened" in err, err

    def test_a_note_is_one_line_whatever_the_name(self, tmp_path):
        odd = tmp_path / "a\ntrace_query: forged.jsonl"
        odd.mkdir()
        _events, notes = tq.read_traces([odd])
        assert len(notes) == 1 and "\n" not in notes[0], notes


# ── a record cannot crash the summary ─────────────────────────────────


BAD_TS = [12345, None, ["2026-01-01T00:00:00"], {"a": 1}, "", "yesterday",
          "2026-13-01T00:00:00", "2026-01-01", "2026-01-01 00:00:00",
          "2026-01-01T00:00:00" + "0" * 5000, "2026-01-01T00:00:00+0000junk",
          "٢٠٢٦-٠١-٠١T٠٠:٠٠:٠٠", True, 1e400,
          # Read by `fromisoformat`, and still not what either stream writes:
          # the pattern is the rule, not whatever the parser tolerates.
          "2026-01-01T00:00:00.1234567", "2026-01-01T00:00:00+00:00:30"]


class TestTimestamps:
    @pytest.mark.parametrize("value", BAD_TS, ids=[repr(v)[:30] for v in BAD_TS])
    def test_a_malformed_timestamp_is_none_not_an_exception(self, value):
        assert tq._parse_ts(value) is None

    @pytest.mark.parametrize("text,utc", [
        ("2026-01-01T09:00:00+0900", "2026-01-01T00:00:00+00:00"),
        ("2026-01-01T09:00:00+09:00", "2026-01-01T00:00:00+00:00"),
        ("2026-01-01T00:00:00", "2026-01-01T00:00:00+00:00"),
        ("2026-01-01T00:00:00Z", "2026-01-01T00:00:00+00:00"),
        ("2026-01-01T00:00:00.123456+00:00", "2026-01-01T00:00:00.123456+00:00"),
        ("2026-01-01T00:00:00.5-0130", "2026-01-01T01:30:00.500000+00:00"),
    ])
    def test_both_streams_timestamps_are_read(self, text, utc):
        from datetime import timezone
        assert tq._parse_ts(text).astimezone(timezone.utc).isoformat() == utc

    def test_the_emitters_own_stamp_is_read(self):
        from datetime import datetime, timezone
        assert tq._parse_ts(datetime.now(timezone.utc).isoformat()) is not None

    def test_the_stamp_is_ignored_with_a_reason_and_every_record_counted(self, tmp_path):
        """The stamp is what is malformed, so the stamp is what is left
        out. Dropping the record (the first version of this fix) let a bad
        `ts` hide an event from every count, the unattributed one included
        (PR #238 review)."""
        trace = tmp_path / "t.jsonl"
        bad = [dict(GOOD, ts=v, run_id_fallback="KIT_RUN_ID unset")
               for v in BAD_TS if v == v and v != 1e400]
        late = dict(GOOD, ts="2026-01-01T00:00:30+00:00")
        trace.write_text(_lines(GOOD, *bad, late, {"event_type": "gate_ran"}))
        rc, parsed, err = _summary(tmp_path, "t.jsonl")
        assert rc == 0 and "Traceback" not in err, err
        assert _count(parsed) == len(bad) + 3
        (session,) = parsed.values()
        assert session["unattributed_events"] == len(bad)
        assert session["duration_seconds"] == 30
        assert err == (f"trace_query: {len(bad)} record(s) in t.jsonl carry a ts "
                       "that is not a timestamp (first at line 2); counted, and "
                       "left out of the wall-clock\n"), err

    def test_a_stamp_with_and_without_an_offset_compare(self):
        """`aware < naive` raises TypeError; before ISSUE-097 one session
        mixing the hook trace's stamp with a bare one crashed the summary."""
        out = tq.summarize([
            {"ts": "2026-01-01T00:00:00", "session_id": "s", "event": "UserPromptSubmit"},
            {"ts": "2026-01-01T00:01:00+00:00", "session_id": "s", "event": "PreToolUse"},
        ])
        assert out["s"]["duration_seconds"] == 60


class TestARecordCannotCrashTheSummary:
    @pytest.mark.parametrize("record", [
        {"session_id": ["a", "b"], "event": "UserPromptSubmit"},
        {"session_id": {"a": 1}, "event": "UserPromptSubmit"},
        {"event": "SubagentStart", "agent_type": ["x"]},
        {"event_type": ["x"]},
        {"event_type": {"x": 1}, "run_id_fallback": "y"},
        {"event": "PostToolUse", "checkpoint": "not a mapping"},
        {"event": "PostToolUse", "checkpoint": ["x"]},
        {"event": "PostToolUse", "checkpoint": {"phase": ["x"]}, "checkpoint_ok": False},
        {"event": ["x"]},
        {"ts": 5},
    ], ids=lambda r: json.dumps(r)[:50])
    def test_summarize_and_print(self, record, capsys):
        out = tq.summarize([record, dict(GOOD)])
        tq.print_summary(out)
        json.dumps(out)
        assert sum(s["script_events"].get("gate_ran", 0) for s in out.values()) == 1

    def test_labels_are_bounded(self):
        out = tq.summarize([{"session_id": "s" * 5000, "event_type": "e" * 5000}])
        (sid, s), = out.items()
        assert len(sid) == 200 and [len(k) for k in s["script_events"]] == [200]

    def test_ordinary_keys_are_unchanged(self):
        out = tq.summarize([{"session_id": "abc", "event": "SubagentStart",
                             "agent_type": "developer"},
                            {"event_type": "gate_ran"}])
        assert out["abc"]["subagent_spawns"] == {"developer": 1}
        assert out["(no-session)"]["script_events"] == {"gate_ran": 1}

    def test_a_line_nested_past_the_parser_is_a_torn_line(self, tmp_path):
        trace = tmp_path / "t.jsonl"
        trace.write_text("[" * 200000 + "\n" + _lines(GOOD))
        rc, parsed, err = _summary(tmp_path, "t.jsonl")
        assert (rc, _count(parsed), err) == (0, 1, "")

    def test_bytes_that_are_not_utf8_do_not_stop_the_read(self, tmp_path):
        trace = tmp_path / "t.jsonl"
        trace.write_bytes(b"\xff\xfe\x00 not text\n" + _lines(GOOD).encode()
                          + b'{"event_type": "\xff"}\n')
        rc, parsed, err = _summary(tmp_path, "t.jsonl")
        assert rc == 0 and "Traceback" not in err, err
        assert _count(parsed) == 1
        assert sum(sum(s["script_events"].values()) for s in parsed.values()) == 2

    def test_an_unreadable_file_is_named(self, tmp_path):
        if os.geteuid() == 0:
            pytest.skip("root reads anything")
        trace = tmp_path / "t.jsonl"
        trace.write_text(_lines(GOOD))
        trace.chmod(0)
        try:
            rc, _parsed, err = _summary(tmp_path, "t.jsonl")
        finally:
            trace.chmod(0o644)
        assert rc == 1 and "Traceback" not in err
        assert "not read: t.jsonl could not be opened (Permission denied)" in err, err


# ── the bound ─────────────────────────────────────────────────────────


class TestTheReadIsBounded:
    def test_a_long_file_is_read_to_the_cap_and_says_so(self, tmp_path):
        trace = tmp_path / "t.jsonl"
        one = _lines(GOOD)
        trace.write_text(one * 50)
        cap = len(one) * 10 + 7  # cuts the eleventh line
        rc, parsed, err = _summary(tmp_path, "t.jsonl",
                                   env={tq.MAX_BYTES_ENV: str(cap)})
        assert rc == 0 and _count(parsed) == 10, err
        assert err == (f"trace_query: cut short: t.jsonl is longer than {cap} "
                       f"bytes; only the first {len(one) * 10} were read (set "
                       f"{tq.MAX_BYTES_ENV} to read more)\n"), err

    def test_a_file_of_exactly_the_cap_is_whole(self, tmp_path):
        trace = tmp_path / "t.jsonl"
        trace.write_text(_lines(GOOD) * 3)
        rc, parsed, err = _summary(
            tmp_path, "t.jsonl",
            env={tq.MAX_BYTES_ENV: str(trace.stat().st_size)})
        assert (rc, _count(parsed), err) == (0, 3, "")

    def test_one_endless_line_is_not_read_past_the_cap(self, tmp_path):
        trace = tmp_path / "t.jsonl"
        trace.write_text("x" * 100000)
        data, note = tq._read_regular(trace, 1000)
        assert data == b"" and "only the first 0 were read" in note

    def test_no_more_than_the_cap_is_asked_of_the_file(self, tmp_path, monkeypatch):
        """The cap bounds the READ, not just what is kept of it."""
        trace = tmp_path / "t.jsonl"
        trace.write_bytes(b"x" * (8 << 20))
        asked = []
        real_read = os.read

        def counting_read(fd, n):
            chunk = real_read(fd, n)
            asked.append(len(chunk))
            return chunk

        monkeypatch.setattr(tq.os, "read", counting_read)
        tq._read_regular(trace, 1000)
        assert sum(asked) == 1001, asked

    @pytest.mark.parametrize("raw", ["", "0", "-5", "abc", "1e9", "9" * 40, " 12 x"])
    def test_a_value_that_is_not_a_count_means_the_default(self, raw, monkeypatch):
        monkeypatch.setenv(tq.MAX_BYTES_ENV, raw)
        assert tq._max_bytes() == tq.DEFAULT_MAX_BYTES

    def test_a_count_is_taken(self, monkeypatch):
        monkeypatch.setenv(tq.MAX_BYTES_ENV, " 4096 ")
        assert tq._max_bytes() == 4096

    def test_the_knob_is_documented_where_a_user_looks(self):
        root = SCRIPTS_DIR.parent
        assert tq.MAX_BYTES_ENV in tq.__doc__
        assert tq.MAX_BYTES_ENV in (root / "README.md").read_text(encoding="utf-8")


# ── events written from a worktree ────────────────────────────────────


class TestEventsFromEveryCheckout:
    def _emit(self, where: Path, run_id: str) -> None:
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("GIT_") and k != kt.PROJECT_DIR_ENV}
        env[kt.RUN_ID_ENV] = run_id
        done = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "kit_telemetry.py"), "--script",
             "s", "--event", "gate_ran"], cwd=str(where), env=env,
            capture_output=True, text=True, timeout=60)
        assert (done.returncode, done.stdout) == (0, ""), done.stdout + done.stderr

    def test_a_summary_on_main_includes_what_a_worktree_wrote(self, tmp_path):
        repo, wt = _repo_with_worktree(tmp_path)
        self._emit(wt, "from-worktree")
        self._emit(repo, "from-main")
        assert (wt / ".claude" / "runs" / "from-worktree.jsonl").is_file()
        rc, parsed, err = _summary(repo)
        assert (rc, _count(parsed), err) == (0, 2, "")

    def test_a_summary_in_a_worktree_includes_main_and_its_siblings(self, tmp_path):
        repo, wt = _repo_with_worktree(tmp_path)
        other = repo / ".worktrees" / "other"
        _git(repo, "worktree", "add", "-q", "-b", "other", str(other))
        for where, run in ((wt, "a"), (repo, "b"), (other, "c")):
            self._emit(where, run)
        rc, parsed, err = _summary(wt)
        assert (rc, _count(parsed), err) == (0, 3, "")

    def test_no_file_is_counted_twice(self, tmp_path):
        repo, wt = _repo_with_worktree(tmp_path)
        self._emit(repo, "only")
        roots, notes = tq.checkout_roots(repo)
        assert (roots, notes) == ([repo, wt], [])
        rc, parsed, _err = _summary(repo)
        assert _count(parsed) == 1

    def test_a_worktree_outside_the_project_is_named_not_read(self, tmp_path):
        repo, wt = _repo_with_worktree(tmp_path, wt_at=tmp_path / "elsewhere")
        self._emit(repo, "from-main")
        _runs(wt).joinpath("planted.jsonl").write_text(_lines(GOOD, GOOD))
        rc, parsed, err = _summary(repo)
        assert rc == 0 and _count(parsed) == 1, err
        assert err == (f"trace_query: not read: checkout {wt} is outside the "
                       f"project root {repo}\n"), err

    def test_a_worktree_record_pointing_outside_is_named_not_read(self, tmp_path):
        """The record is a file in `.git`, which a workspace writer can
        also write: it cannot send the reader out of the project."""
        repo, _wt = _repo_with_worktree(tmp_path)
        outside = tmp_path / "outside"
        _runs(outside).joinpath("planted.jsonl").write_text(_lines(GOOD, GOOD))
        record = repo / ".git" / "worktrees" / "planted"
        record.mkdir()
        (record / "gitdir").write_text(f"{outside / '.git'}\n")
        self._emit(repo, "from-main")
        rc, parsed, err = _summary(repo)
        assert rc == 0 and _count(parsed) == 1, err
        assert f"not read: checkout {outside} is outside the project root" in err, err

    def test_a_worktree_recorded_by_a_relative_path_is_read(self, tmp_path):
        """PR #238 review: git's `worktree.useRelativePaths` records the
        path relative to the record's directory, not to where we stand."""
        repo, wt = _repo_with_worktree(tmp_path)
        self._emit(wt, "from-worktree")
        self._emit(repo, "from-main")
        record = repo / ".git" / "worktrees" / "feat" / "gitdir"
        assert Path(record.read_text().strip()).is_absolute(), "fixture"
        record.write_text("../../../.worktrees/feat/.git\n")
        assert tq.checkout_roots(repo) == ([repo, wt], [])
        rc, parsed, err = _summary(repo)
        assert (rc, _count(parsed), err) == (0, 2, "")

    @pytest.mark.parametrize("text", ["/tmp/a\x00b/.git\n", "\x00\n", "a\x00/.git"])
    def test_a_worktree_record_with_a_nul_byte_is_not_a_path(self, text, tmp_path):
        repo, _wt = _repo_with_worktree(tmp_path)
        self._emit(repo, "from-main")
        record = repo / ".git" / "worktrees" / "planted"
        record.mkdir()
        (record / "gitdir").write_bytes(text.encode())
        rc, parsed, err = _summary(repo)
        assert rc == 0 and "Traceback" not in err, err
        assert _count(parsed) == 1

    def test_a_path_with_a_nul_byte_given_by_the_caller_is_named(self):
        events, notes = tq.read_traces([Path("a\x00b.jsonl")])
        assert events == [] and len(notes) == 1 and "not a usable path" in notes[0]

    def test_one_checkout_under_two_spellings_is_one_root(self, tmp_path):
        """PR #238 review. On a case-insensitive filesystem a second record
        naming the same worktree in another case resolved to a second
        path, and its events were counted twice."""
        repo, wt = _repo_with_worktree(tmp_path)
        self._emit(wt, "from-worktree")
        shouted = repo / ".WORKTREES" / "FEAT"
        if not shouted.is_dir():
            pytest.skip("this filesystem tells the two spellings apart")
        record = repo / ".git" / "worktrees" / "dup"
        record.mkdir()
        (record / "gitdir").write_text(f"{shouted / '.git'}\n")
        roots, _notes = tq.checkout_roots(repo)
        assert len(roots) == 2, roots
        for cwd in (repo, shouted):
            rc, parsed, err = _summary(cwd)
            assert (rc, _count(parsed), err) == (0, 1, ""), cwd

    def test_a_root_reached_by_a_link_inside_the_project_is_one_root(self, tmp_path):
        """The same rule where every filesystem can show it."""
        repo, wt = _repo_with_worktree(tmp_path)
        self._emit(wt, "from-worktree")
        (repo / "alias").symlink_to(wt, target_is_directory=True)
        record = repo / ".git" / "worktrees" / "dup"
        record.mkdir()
        (record / "gitdir").write_text(f"{repo / 'alias' / '.git'}\n")
        assert tq.checkout_roots(repo) == ([repo, wt], [])
        rc, parsed, err = _summary(repo)
        assert (rc, _count(parsed), err) == (0, 1, "")

    @pytest.mark.parametrize("kind", ["fifo", "directory", "unreadable"])
    def test_a_worktree_whose_record_cannot_be_read_is_named(self, kind, tmp_path):
        """PR #238 review: the note from reading the record was discarded,
        so the worktree's events were missing and stderr was empty."""
        if kind == "unreadable" and os.geteuid() == 0:
            pytest.skip("root reads anything")
        repo, wt = _repo_with_worktree(tmp_path)
        self._emit(wt, "from-worktree")
        self._emit(repo, "from-main")
        record = repo / ".git" / "worktrees" / "feat" / "gitdir"
        record.unlink()
        if kind == "fifo":
            os.mkfifo(record)
        elif kind == "directory":
            record.mkdir()
        else:
            record.write_text(str(wt / ".git") + "\n")
            record.chmod(0)
        try:
            rc, parsed, err = _summary(repo)
        finally:
            if kind == "unreadable":
                record.chmod(0o644)
        assert rc != TIMEOUT_RC
        assert rc == 0 and _count(parsed) == 1, err
        assert err.count("trace_query: ") == 1, err
        assert "not read: worktree record" in err and "gitdir" in err, err

    def test_a_record_that_cannot_be_resolved_is_named(self, tmp_path):
        repo, _wt = _repo_with_worktree(tmp_path)
        record = repo / ".git" / "worktrees" / "planted"
        record.mkdir()
        (record / "gitdir").write_bytes(b"/tmp/a\x00b/.git\n")
        _roots, notes = tq.checkout_roots(repo)
        assert len(notes) == 1 and "cannot be resolved" in notes[0], notes
        assert "\x00" not in notes[0]

    def test_a_removed_working_directory_is_an_answer_not_a_traceback(self, tmp_path):
        """PR #238 review: main globbed a relative path there and said
        `no events found`."""
        gone = tmp_path / "gone"
        gone.mkdir()
        probe = ("import os, runpy, sys\n"
                 "os.chdir(sys.argv[1]); os.rmdir(sys.argv[1])\n"
                 "sys.argv = [sys.argv[2], 'summary']\n"
                 "runpy.run_path(sys.argv[0], run_name='__main__')\n")
        done = subprocess.run([sys.executable, "-c", probe, str(gone), str(CLI)],
                              capture_output=True, text=True, timeout=PROBE_TIMEOUT)
        assert done.returncode == 1 and "Traceback" not in done.stderr, done.stderr
        assert done.stderr == ("trace_query: not read: the working directory no "
                               "longer exists\nno events found\n")

    def test_worktrees_of_a_checkout_whose_git_is_a_file_are_found(self, tmp_path):
        """`--separate-git-dir` (and a submodule) leave a `.git` FILE in the
        main checkout; the worktree records live where it points."""
        repo = tmp_path / "repo"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main", "--separate-git-dir",
             str(tmp_path / "store.git"))
        (repo / "f.txt").write_text("x", encoding="utf-8")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "init", "--no-verify")
        wt = repo / ".worktrees" / "feat"
        _git(repo, "worktree", "add", "-q", "-b", "feat", str(wt))
        assert (repo / ".git").is_file(), "fixture"
        _runs(wt).joinpath("from-worktree.jsonl").write_text(_lines(GOOD))
        _runs(repo).joinpath("from-main.jsonl").write_text(_lines(GOOD))
        roots, notes = tq.checkout_roots(repo.resolve())
        assert notes == [] and wt.resolve() in roots, (roots, notes)

    def test_a_runs_directory_that_cannot_be_listed_is_named(self, tmp_path):
        """PR #238 review: `glob` swallowed the error, so this read exactly
        like a project with no telemetry."""
        if os.geteuid() == 0:
            pytest.skip("root lists anything")
        repo, _wt = _repo_with_worktree(tmp_path)
        self._emit(repo, "from-main")
        runs = _runs(repo)
        runs.chmod(0)
        try:
            rc, _parsed, err = _summary(repo)
        finally:
            runs.chmod(0o755)
        assert rc == 1 and "could not be listed" in err and "runs" in err, err

    def test_a_runs_path_that_is_a_file_is_named(self, tmp_path):
        repo, _wt = _repo_with_worktree(tmp_path)
        (repo / ".claude").mkdir(exist_ok=True)
        (repo / ".claude" / "runs").write_text("x")
        _paths, notes = tq.default_sources(repo.resolve())
        assert len(notes) == 1 and "could not be listed" in notes[0], notes

    def test_a_checkout_with_no_runs_directory_says_nothing(self, tmp_path):
        repo, _wt = _repo_with_worktree(tmp_path)
        _paths, notes = tq.default_sources(repo.resolve())
        assert notes == []

    def test_a_directory_under_an_unrelated_repository_reads_itself_only(self, tmp_path):
        """PR #238 review: a project in a home directory that is a dotfiles
        repository got that repository's telemetry in its summary. Main
        read the working directory, and so does this."""
        repo, wt = _repo_with_worktree(tmp_path)
        self._emit(repo, "theirs")
        self._emit(wt, "theirs-too")
        project = repo / "scratch" / "proj"
        project.mkdir(parents=True)
        _runs(project).joinpath("mine.jsonl").write_text(_lines(GOOD))
        rc, parsed, err = _summary(project)
        assert rc == 0 and _count(parsed) == 1 and err == "", err
        roots, notes = tq.checkout_roots(project.resolve())
        assert (roots, notes) == ([project.resolve()], [])

    @pytest.mark.parametrize("kind", ["dangling link", "fifo", "garbage file",
                                      "empty directory"])
    def test_a_git_entry_that_names_no_repository_does_not_reach_the_one_above(
            self, kind, tmp_path):
        """PR #238 review: any `.git` entry made the directory a checkout
        root, and the walk then went up past it to the enclosing repository."""
        repo, wt = _repo_with_worktree(tmp_path)
        self._emit(repo, "theirs")
        self._emit(wt, "theirs-too")
        project = repo / "scratch" / "proj"
        project.mkdir(parents=True)
        _runs(project).joinpath("mine.jsonl").write_text(_lines(GOOD))
        entry = project / ".git"
        if kind == "dangling link":
            entry.symlink_to(tmp_path / "nowhere")
        elif kind == "fifo":
            os.mkfifo(entry)
        elif kind == "garbage file":
            entry.write_text("not a gitdir line\n")
        else:
            entry.mkdir()
        rc, parsed, err = _summary(project)
        assert rc != TIMEOUT_RC
        assert rc == 0 and _count(parsed) == 1 and err == "", err

    @pytest.mark.parametrize("content", [b"", b"\n\n", b"x" * 5000])
    def test_a_record_that_is_empty_or_overlong_is_named(self, content, tmp_path):
        repo, wt = _repo_with_worktree(tmp_path)
        (repo / ".git" / "worktrees" / "feat" / "gitdir").write_bytes(content)
        roots, notes = tq.checkout_roots(repo.resolve())
        assert wt.resolve() not in roots
        assert len(notes) == 1 and "not read: worktree record" in notes[0], notes

    def test_a_repository_with_no_worktrees_says_nothing(self, tmp_path):
        repo = tmp_path / "repo"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        assert not (repo / ".git" / "worktrees").exists(), "fixture"
        assert tq.checkout_roots(repo.resolve()) == ([repo.resolve()], [])

    def test_a_worktrees_directory_that_cannot_be_listed_is_named(self, tmp_path):
        if os.geteuid() == 0:
            pytest.skip("root lists anything")
        repo, wt = _repo_with_worktree(tmp_path)
        records = repo / ".git" / "worktrees"
        records.chmod(0)
        try:
            roots, notes = tq.checkout_roots(repo.resolve())
        finally:
            records.chmod(0o755)
        assert wt.resolve() not in roots
        assert len(notes) == 1 and "could not be listed" in notes[0], notes

    def test_a_worktree_that_is_gone_is_nothing_to_read(self, tmp_path):
        repo, wt = _repo_with_worktree(tmp_path)
        self._emit(repo, "from-main")
        import shutil
        shutil.rmtree(wt)
        assert tq.checkout_roots(repo) == ([repo], [])
        rc, parsed, err = _summary(repo)
        assert (rc, _count(parsed), err) == (0, 1, "")

    def test_outside_a_repository_only_the_directory_is_read(self, tmp_path):
        _runs(tmp_path).joinpath("good.jsonl").write_text(_lines(GOOD))
        assert tq.checkout_roots(tmp_path) == ([tmp_path.resolve()], [])
        rc, parsed, err = _summary(tmp_path)
        assert (rc, _count(parsed), err) == (0, 1, "")


class TestANamedPathMayBeAPipe:
    """PR #238 review: `summary /dev/stdin < events.jsonl` printed a summary
    on main. The regular-file rule is for paths this tool chose."""

    def _run(self, args, stdin, env=None):
        return subprocess.run([sys.executable, str(CLI), "summary", "--json", *args],
                              input=stdin, capture_output=True, text=True,
                              timeout=PROBE_TIMEOUT,
                              env={**os.environ, **(env or {})})

    def test_stdin_is_read_to_its_end(self):
        done = self._run(["/dev/stdin"], _lines(GOOD, GOOD, GOOD))
        assert done.returncode == 0 and done.stderr == "", done.stderr
        assert _count(json.loads(done.stdout)) == 3

    def test_a_pipe_with_a_writer_is_waited_for(self):
        """The writer sleeps before it writes: a read that did not wait
        would see nothing."""
        writer = subprocess.Popen(
            [sys.executable, "-c",
             "import sys, time; time.sleep(0.5); sys.stdout.write(sys.argv[1])",
             _lines(GOOD, GOOD)], stdout=subprocess.PIPE)
        done = subprocess.run([sys.executable, str(CLI), "summary", "--json", "/dev/stdin"],
                              stdin=writer.stdout, capture_output=True, text=True,
                              timeout=PROBE_TIMEOUT)
        writer.stdout.close()
        writer.wait(timeout=PROBE_TIMEOUT)
        assert done.returncode == 0 and _count(json.loads(done.stdout)) == 2, done.stderr

    def test_a_named_fifo_is_given_time_to_gain_its_writer(self, tmp_path):
        """PR #238 review: `mkfifo p; summary p & cat events > p`. The
        reader is started first and the writer opens only after it."""
        fifo = tmp_path / "events"
        os.mkfifo(fifo)
        reader = subprocess.Popen(
            [sys.executable, str(CLI), "summary", "--json", str(fifo)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            # Blocks until the reader has the pipe open, so the writer can
            # never be the one that arrives first.
            with open(fifo, "w") as handle:
                handle.write(_lines(GOOD, GOOD))
            out, err = reader.communicate(timeout=PROBE_TIMEOUT)
        finally:
            reader.kill()
        assert reader.returncode == 0 and _count(json.loads(out)) == 2, err

    def test_the_wait_for_a_writer_is_bounded(self, tmp_path):
        assert 0 < tq.PIPE_WAIT_SECONDS <= 5
        fifo = self._fifo(tmp_path)
        began = time.monotonic()
        done = self._run([str(fifo)], None)
        waited = time.monotonic() - began
        assert done.returncode == 1
        assert "is a pipe with nothing to read" in done.stderr
        # A lower bound only: a reader that did not wait returns at once,
        # and no machine is too fast for this.
        assert waited >= tq.PIPE_WAIT_SECONDS * 0.9, waited

    def test_a_pipe_is_held_to_the_byte_cap(self):
        done = self._run(["/dev/stdin"], _lines(*[GOOD] * 50),
                         env={tq.MAX_BYTES_ENV: str(len(_lines(GOOD)) * 5)})
        assert done.returncode == 0 and _count(json.loads(done.stdout)) == 5
        assert "cut short: /dev/stdin is longer than" in done.stderr

    def test_a_named_directory_is_still_not_a_trace(self, tmp_path):
        done = self._run([str(tmp_path)], None)
        assert done.returncode == 1 and "is not a regular file" in done.stderr

    def test_a_default_path_that_is_a_fifo_is_still_not_waited_on(self, tmp_path):
        """The other direction, same change: the rule a named path lost is
        the rule a chosen path keeps."""
        data, note = tq._read_regular(self._fifo(tmp_path), 100, plain=True)
        assert (data, note) == (None, "is not a regular file")
        data, note = tq._read_regular(self._fifo(tmp_path, "b"), 100)
        assert (data, note) == (None, "is not a regular file")

    @staticmethod
    def _fifo(tmp_path, name="a"):
        path = tmp_path / name
        os.mkfifo(path)
        return path


class TestAGroupingKeyIsNeverRendered:
    @pytest.mark.parametrize("opener,closer", [("[", "]"), ('{"a":', "}")])
    def test_a_deeply_nested_key_is_a_label_not_a_crash(self, opener, closer, tmp_path):
        """PR #238 review: where the parser accepts the nesting (Python
        3.14 does; 3.11 refuses the line, which is also an answer), `repr`
        of the value overflowed the stack and `summary` ended in a
        traceback. Either way the good record after it is counted."""
        depth = 100000
        inner = "1" if opener == "[" else "1"
        value = opener * depth + inner + closer * depth
        trace = tmp_path / "t.jsonl"
        trace.write_text('{"session_id": %s, "event_type": %s, "agent_type": %s, '
                         '"ts": "2026-01-01T00:00:00Z"}\n' % (value, value, value)
                         + _lines(GOOD))
        done = subprocess.run([sys.executable, str(CLI), "summary", "--json", str(trace)],
                              capture_output=True, text=True, timeout=PROBE_TIMEOUT)
        assert done.returncode == 0 and "Traceback" not in done.stderr, done.stderr[-300:]
        assert _count(json.loads(done.stdout)) >= 1

    @pytest.mark.parametrize("flag", ["--json", None])
    def test_a_lone_surrogate_in_a_key_is_printed_not_raised(self, flag, tmp_path):
        """PR #238 review: `"\\ud800"` parses, and stdout's UTF-8 encoder
        refused it."""
        trace = tmp_path / "t.jsonl"
        trace.write_text('{"session_id": "a\\ud800b", "event_type": "x\\udfffy", '
                         '"agent_type": "\\ud800", "ts": "2026-01-01T00:00:00Z"}\n')
        argv = [sys.executable, str(CLI), "summary", *([flag] if flag else []), str(trace)]
        done = subprocess.run(argv, capture_output=True, timeout=PROBE_TIMEOUT,
                              env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        assert done.returncode == 0 and b"Traceback" not in done.stderr, done.stderr[-300:]
        done.stdout.decode("utf-8")

    def test_a_container_is_labelled_by_its_type(self):
        assert tq._label([1, 2], "d") == "<list>"
        assert tq._label({"a": 1}, "d") == "<dict>"
        assert tq._label(7, "d") == "7" and tq._label(True, "d") == "True"
        assert tq._label(None, "d") == "d" and tq._label("x" * 300, "d") == "x" * 200
