"""ISSUE-189 — `## Meta` is written by `sprint_queue.py`, not by the agent.

`set-meta` changes `Status` / `Iteration` in place; `meta-save` and
`meta-restore` bracket a phase executor's rewrite of sprint_state.md so that
whatever it did to the block is undone. Every case drives the real CLI.
"""

import json
import os
import re
from pathlib import Path

import pytest

import scripts.sprint_queue as sq

REPO_ROOT = Path(__file__).resolve().parent.parent

META = [
    "## Meta",
    "- Started: 2026-10-11",
    "- Iteration: 1 / 20",
    "- Parallel: 3",
    "- Status: running",
    "- Roster-Watermark: ISSUE-011",
    "- Scope: boundary work",
]
REST = [
    "",
    "## Issue Progress",
    "| Issue | Status | Attempts | Last Error | Phase |",
    "|-------|--------|----------|------------|-------|",
    "| ISSUE-010 | active | 1 | — | shipped |",
    "| ISSUE-011 | active | 1 | — | shipped |",
    "",
    "## Discovered Issues",
    "- [iteration 1] Status: running smoothly",
    "",
]
BOARD = "\n".join(
    ["# Issues", "", "## Board"]
    + [f"- [ ] ISSUE-{n:03d}: t _(track: platform, P1, 1d; depends on none)_"
       for n in (10, 11, 40, 55)]
    + ["", "## Issue Detail", ""]
    + [f"### ISSUE-{n:03d}: t\n\n- Status: {'done' if n < 12 else 'backlog'}\n"
       f"- Priority: P1\n- Depends-On: none\n" for n in (10, 11, 40, 55)]
) + "\n"


def doc(meta=None, rest=None, eol="\n"):
    return eol.join(["# Sprint State", ""] + (META if meta is None else meta)
                    + (REST if rest is None else rest)) + eol


class Sprint:
    def __init__(self, tmp_path, text=None):
        self.path = tmp_path / "docs" / "sprint_state.md"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.snap = tmp_path / ".claude" / "run" / "sprint_meta.md"
        self.issues = tmp_path / "issues.md"
        self.issues.write_text(BOARD, encoding="utf-8")
        self.write(doc() if text is None else text)

    def write(self, text):
        self.path.write_bytes(text.encode("utf-8"))

    def read(self):
        return self.path.read_bytes().decode("utf-8")

    def run(self, capsys, command, *argv):
        args = [command, "--sprint-state", str(self.path)]
        if command.startswith("meta-"):
            args += ["--snapshot", str(self.snap)]
        code = sq.main(args + list(argv))
        captured = capsys.readouterr()
        self.err = captured.err
        return code, json.loads(captured.out) if captured.out.strip() else None

    def validate(self, capsys):
        code = sq.main(["validate", "--dispatching", "--sprint-state", str(self.path),
                        "--issues", str(self.issues), "--action", "SHIP",
                        "--targets", "ISSUE-010"])
        return code, json.loads(capsys.readouterr().out)


# ── set-meta ─────────────────────────────────────────────────────────


class TestSetMeta:
    @pytest.mark.parametrize("eol", ["\n", "\r\n"])
    def test_only_the_status_value_changes(self, tmp_path, capsys, eol):
        sprint = Sprint(tmp_path, doc(eol=eol))
        before = sprint.read()
        code, out = sprint.run(capsys, "set-meta", "--status", "paused")
        assert (code, out) == (0, {"written": True, "changed": ["Status"],
                                   "status": "terminal", "error": None})
        assert sprint.read() == before.replace(
            f"- Status: running{eol}- Roster", f"- Status: paused{eol}- Roster")
        # The prose line that merely looks like a status is outside `## Meta`.
        assert "- [iteration 1] Status: running smoothly" in sprint.read()

    def test_a_status_line_in_another_section_is_neither_counted_nor_edited(
        self, tmp_path, capsys
    ):
        rest = REST + ["## Notes", "- Status: running", "- Iteration: 9 / 9", ""]
        sprint = Sprint(tmp_path, doc(rest=rest))
        code, out = sprint.run(capsys, "set-meta", "--status", "paused",
                               "--iteration", "2 / 20")
        assert code == 0 and out["written"] is True
        assert sprint.read() == doc(rest=rest).replace(
            "- Iteration: 1 / 20", "- Iteration: 2 / 20").replace(
            "- Status: running\n- Roster", "- Status: paused\n- Roster")

    @pytest.mark.parametrize("line,kind", [
        ("- Status: running", "running"), ("- Status: paused", "terminal"),
        ("- Status: in progress", "unknown"), (None, "unknown")])
    def test_setting_the_iteration_reports_the_status_it_did_not_touch(
        self, tmp_path, capsys, line, kind
    ):
        """Step 4c2 reads this to stop on a person's `paused`."""
        meta = [m for m in META if m != "- Status: running"] + ([line] if line else [])
        sprint = Sprint(tmp_path, doc(meta))
        code, out = sprint.run(capsys, "set-meta", "--iteration", "2 / 20")
        assert code == 0 and out["changed"] == ["Iteration"] and out["status"] == kind
        head = sprint.read().split("## Issue")[0]
        assert (line + "\n" in head) if line else ("Status:" not in head)

    def test_a_running_line_in_the_notes_does_not_outvote_a_pause_in_meta(
        self, tmp_path, capsys
    ):
        """The boundary check arms document-wide; the decision to keep
        dispatching must not."""
        meta = [m.replace("- Status: running", "- Status: paused") for m in META]
        text = doc(meta, REST + ["## Notes", "- Status: running", ""])
        assert sq.sprint_status(text)[0] == "running"
        assert sq.sprint_status(text, meta_only=True) == ("terminal", None)
        sprint = Sprint(tmp_path, text)
        _code, out = sprint.run(capsys, "set-meta", "--iteration", "2 / 20")
        assert out["status"] == "terminal"
        _code, out = sprint.run(capsys, "set-meta", "--status", "paused")
        assert out["status"] == "terminal"

    def test_status_is_unknown_when_meta_has_none_whatever_the_notes_say(
        self, tmp_path, capsys
    ):
        meta = [m for m in META if not m.startswith("- Status")]
        sprint = Sprint(tmp_path, doc(meta, REST + ["## Notes", "- Status: running", ""]))
        _code, out = sprint.run(capsys, "set-meta", "--iteration", "2 / 20")
        assert out["status"] == "unknown"

    def test_an_added_line_lands_inside_the_block_that_is_saved(self, tmp_path, capsys):
        """Not at the end of the section, which here is under `### Notes`."""
        meta = [m for m in META if not m.startswith("- Status")] + ["", "### Notes", "- a note"]
        sprint = Sprint(tmp_path, doc(meta))
        assert sprint.run(capsys, "set-meta", "--status", "running")[0] == 0
        lines = sprint.read().splitlines()
        assert lines.index("- Status: running") < lines.index("### Notes")
        assert lines[lines.index("- Status: running") - 1] == "- Scope: boundary work"
        sprint.run(capsys, "meta-save")
        assert "- Status: running\n" in sprint.snap.read_text(encoding="utf-8")
        sprint.write(sprint.read().replace("- Status: running", "- Status: in progress"))
        assert sprint.run(capsys, "meta-restore")[1]["restored"] is True
        assert "- Status: running\n" in sprint.read()

    @pytest.mark.parametrize("below", [
        ["```", "- Status: running", "```"],
        ["### Notes", "- Status: running"],
        ["Example follows.", "- Status: running"],
    ], ids=["fenced", "under a sub-heading", "under prose"])
    def test_the_reported_status_is_the_field_lines_own(self, tmp_path, capsys, below):
        meta = [m.replace("- Status: running", "- Status: paused") for m in META]
        sprint = Sprint(tmp_path, doc(meta + below))
        _code, out = sprint.run(capsys, "set-meta", "--iteration", "3 / 20")
        assert out["status"] == "terminal"

    @pytest.mark.parametrize("below", [
        ["### Notes", "- Status: blocked on review of 011"],
        ["", "Some prose.", "- Status: blocked on review of 011"],
    ], ids=["under a sub-heading", "under prose"])
    def test_a_status_line_below_the_field_lines_is_not_rewritten(self, tmp_path, capsys, below):
        """It is outside what `meta-save` covers. Adding a second one would
        leave two, so the command says where the line is instead."""
        meta = [m for m in META if not m.startswith("- Status")] + below
        sprint = Sprint(tmp_path, doc(meta))
        before = sprint.read()
        code, out = sprint.run(capsys, "set-meta", "--status", "running")
        assert code == sq.META_REFUSED_EXIT and out["written"] is False
        assert "'- Status: blocked on review of 011'" in out["error"]
        assert "MOVE it up to directly under `## Meta`" in out["error"]
        assert sprint.read() == before
        # The field the command was not asked about is unaffected.
        assert sprint.run(capsys, "set-meta", "--iteration", "2 / 20")[0] == 0

    @pytest.mark.parametrize("below", [
        ["### Notes", "- Status: blocked on review of 011"],
        ["```", "- Status: blocked on review of 011", "```"],
    ], ids=["under a sub-heading", "fenced"])
    def test_a_note_below_does_not_stop_the_field_being_set(self, tmp_path, capsys, below):
        sprint = Sprint(tmp_path, doc(META + below))
        code, out = sprint.run(capsys, "set-meta", "--status", "paused")
        assert (code, out["status"]) == (0, "terminal")
        assert sprint.read() == doc(
            [m.replace("- Status: running", "- Status: paused") for m in META] + below)

    def test_a_fenced_example_is_not_the_missing_field(self, tmp_path, capsys):
        meta = [m for m in META if not m.startswith("- Status")]
        below = ["```", "- Status: an example", "```"]
        sprint = Sprint(tmp_path, doc(meta + below))
        code, out = sprint.run(capsys, "set-meta", "--status", "running")
        assert (code, out["status"]) == (0, "running")
        assert sprint.read() == doc(meta + ["- Status: running"] + below)

    @pytest.mark.parametrize("order", ["above", "below"])
    def test_a_pause_beside_a_leftover_running_line_stops_the_loop(
        self, tmp_path, capsys, order
    ):
        """`meta-restore` already read this block as a pause; the stop
        decision read it as running, and the next phase was dispatched."""
        pair = ("- Status: paused\n- Status: running\n" if order == "above"
                else "- Status: running\n- Status: paused\n")
        sprint = Sprint(tmp_path, doc().replace("- Status: running\n", pair, 1))
        _code, out = sprint.run(capsys, "set-meta", "--iteration", "2 / 20")
        assert out["status"] == "terminal"
        code, out = sprint.run(capsys, "meta-save")
        assert code == sq.META_REFUSED_EXIT and not sprint.snap.exists()

    @pytest.mark.parametrize("line", ["- [Status]: running", "1. Status: running",
                                      "Status: running", "> - **Status**: running"])
    def test_a_status_line_the_boundary_check_reads_is_one_set_meta_edits(
        self, tmp_path, capsys, line
    ):
        """Not "stranded" with advice to move it where it already is."""
        sprint = Sprint(tmp_path, doc([line if m.startswith("- Status") else m for m in META]))
        code, out = sprint.run(capsys, "set-meta", "--iteration", "2 / 20")
        assert (code, out["status"]) == (0, "running")
        code, out = sprint.run(capsys, "set-meta", "--status", "paused")
        assert (code, out["status"]) == (0, "terminal")
        assert sprint.read().count("tatus") == doc().count("tatus")

    @pytest.mark.skipif(os.name == "nt", reason="POSIX modes and symlinks")
    def test_a_write_keeps_the_files_mode_and_follows_a_symlink(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        real = tmp_path / "shared_state.md"
        real.write_text(sprint.read(), encoding="utf-8")
        os.chmod(real, 0o644)
        sprint.path.unlink()
        sprint.path.symlink_to(real)
        assert sprint.run(capsys, "set-meta", "--status", "paused")[0] == 0
        assert sprint.path.is_symlink()
        assert "- Status: paused\n" in real.read_text(encoding="utf-8")
        assert real.stat().st_mode & 0o777 == 0o644
        assert [p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []

    def test_status_and_iteration_together(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        before = sprint.read()
        code, out = sprint.run(capsys, "set-meta", "--status", "completed",
                               "--iteration", "7 / 20")
        assert code == 0 and out["changed"] == ["Status", "Iteration"]
        assert sprint.read() == before.replace(
            "- Iteration: 1 / 20", "- Iteration: 7 / 20").replace(
            "- Status: running\n- Roster", "- Status: completed\n- Roster")

    def test_a_decorated_line_keeps_its_decoration(self, tmp_path, capsys):
        meta = [line.replace("- Status: running", "- **Status**:   `running` (iter 3)")
                for line in META]
        sprint = Sprint(tmp_path, doc(meta))
        sprint.run(capsys, "set-meta", "--status", "paused")
        assert "- **Status**: paused\n" in sprint.read()
        assert sq.sprint_status(sprint.read()) == (sq.SPRINT_TERMINAL, None)

    def test_the_template_placeholders_are_replaced(self, tmp_path, capsys):
        template = (REPO_ROOT / "templates" / "sprint_state.md").read_text(encoding="utf-8")
        sprint = Sprint(tmp_path, template)
        code, _out = sprint.run(capsys, "set-meta", "--status", "running",
                                "--iteration", "0 / 20")
        assert code == 0
        assert "- Iteration: 0 / 20\n" in sprint.read()
        assert "- Status: running\n" in sprint.read()
        assert "running | paused | completed" not in sprint.read()

    def test_no_change_means_no_write(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        stamp = sprint.path.stat().st_mtime_ns
        ino = sprint.path.stat().st_ino
        code, out = sprint.run(capsys, "set-meta", "--status", "running",
                               "--iteration", "1 / 20")
        assert (code, out) == (0, {"written": False, "changed": [],
                                   "status": "running", "error": None})
        assert (sprint.path.stat().st_mtime_ns, sprint.path.stat().st_ino) == (stamp, ino)

    @pytest.mark.parametrize("missing,flag,value,line", [
        ("- Status: running", "--status", "paused", "- Status: paused"),
        ("- Iteration: 1 / 20", "--iteration", "2 / 20", "- Iteration: 2 / 20"),
    ])
    def test_a_missing_line_is_added_inside_meta(self, tmp_path, capsys, missing,
                                                 flag, value, line):
        sprint = Sprint(tmp_path, doc([m for m in META if m != missing]))
        code, _out = sprint.run(capsys, "set-meta", flag, value)
        assert code == 0
        text = sprint.read()
        assert text.count(line + "\n") == 1
        lines = text.splitlines()
        start, end = sq._meta_section_bounds(lines)
        assert line in lines[start:end]
        assert lines[lines.index(line) + 1] == "", "added after the last field"
        assert sq.meta_structure_problem(text) is None

    @pytest.mark.parametrize("value", ["in progress", "Running", "active", "",
                                       "paused -> running"])
    def test_a_status_outside_the_vocabulary_is_refused(self, tmp_path, capsys, value):
        sprint = Sprint(tmp_path)
        before = sprint.read()
        # argparse's own refusal: `main` turns it into exit 2 with no JSON.
        assert sprint.run(capsys, "set-meta", "--status", value) == (2, None)
        assert "invalid choice" in sprint.err
        assert sprint.read() == before

    def test_the_vocabulary_is_what_the_reader_recognises(self):
        """Every word the writer accepts is one the reader classifies."""
        assert set(sq.META_STATUS_VALUES) == {"running"} | sq._SPRINT_TERMINAL_VALUES
        for word in sq.META_STATUS_VALUES:
            kind, _why = sq.sprint_status(f"## Meta\n- Status: {word}\n")
            assert kind == (sq.SPRINT_RUNNING if word == "running" else sq.SPRINT_TERMINAL)

    @pytest.mark.parametrize("value", ["3", "3/20", "3 / 20 ", "x / 20", "3 / 20\n- Status: running",
                                       "1234567 / 20"])
    def test_a_malformed_iteration_is_refused(self, tmp_path, capsys, value):
        sprint = Sprint(tmp_path)
        before = sprint.read()
        code, out = sprint.run(capsys, "set-meta", "--iteration", value)
        assert code == sq.META_REFUSED_EXIT and out["written"] is False
        assert "--iteration must look like" in out["error"]
        assert sprint.read() == before

    def test_nothing_to_set_is_refused(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        code, out = sprint.run(capsys, "set-meta")
        assert code == sq.META_REFUSED_EXIT and "nothing to set" in out["error"]

    @pytest.mark.parametrize("label,text,cause", [
        ("none", doc(["## Sprint Meta"] + META[1:]), "no `## Meta` heading"),
        ("two", doc() + "\n## Meta\n- Status: paused\n", "2 `## Meta` heading lines"),
        ("separator", doc(META + ["- Note: a\u2028b"]), "line separator (U+2028)"),
    ])
    def test_an_unlocatable_meta_is_refused_and_not_written(self, tmp_path, capsys,
                                                            label, text, cause):
        sprint = Sprint(tmp_path, text)
        code, out = sprint.run(capsys, "set-meta", "--status", "paused")
        assert code == sq.META_REFUSED_EXIT and out["written"] is False
        assert cause in out["error"] and out["error"] in sprint.err
        assert sprint.read() == text

    def test_two_status_lines_are_refused_with_a_followable_remedy(self, tmp_path, capsys):
        text = doc(META + ["- Status: paused"])
        sprint = Sprint(tmp_path, text)
        code, out = sprint.run(capsys, "set-meta", "--status", "running")
        assert code == sq.META_REFUSED_EXIT
        assert "2 Status lines found in ## Meta" in out["error"]
        assert "DELETE the extra Status line(s)" in out["error"]
        assert sprint.read() == text
        # Replayed.
        sprint.write(doc())
        assert sprint.run(capsys, "set-meta", "--status", "paused")[0] == 0

    def test_a_fenced_example_inside_meta_is_not_edited(self, tmp_path, capsys):
        """`indeterminate` covers a fenced `## ` line; a fenced field line is
        legal, and must not be taken for the field."""
        meta = META + ["```", "- Status: example", "```"]
        sprint = Sprint(tmp_path, doc(meta))
        code, _out = sprint.run(capsys, "set-meta", "--status", "paused")
        assert code == 0
        assert "- Status: example\n" in sprint.read()
        assert "- Status: paused\n- Roster" in sprint.read()

    def test_missing_file(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        sprint.path.unlink()
        assert sprint.run(capsys, "set-meta", "--status", "paused") == (2, None)

    def test_the_write_is_a_rename_and_leaves_no_temporary_file(self, tmp_path, capsys,
                                                                monkeypatch):
        sprint = Sprint(tmp_path)
        before = sprint.read()
        real = os.replace
        seen = []

        def failing(src, dst):
            seen.append((Path(src).read_text(encoding="utf-8"), str(dst)))
            raise OSError("disk full")

        monkeypatch.setattr(sq.os, "replace", failing)
        code, out = sprint.run(capsys, "set-meta", "--status", "paused")
        monkeypatch.setattr(sq.os, "replace", real)
        # A failed write is the documented refusal, not a traceback.
        assert code == sq.META_REFUSED_EXIT
        assert "OSError while reading or writing: disk full" in out["error"]
        # The new content was complete in the temporary file before the
        # rename, the target was never opened for writing, and the
        # temporary file is gone.
        assert seen and "- Status: paused\n" in seen[0][0]
        assert seen[0][1] == str(sprint.path)
        assert sprint.read() == before
        assert [p.name for p in sprint.path.parent.iterdir()] == ["sprint_state.md"]


# ── meta-save / meta-restore ─────────────────────────────────────────


def _drop(field):
    return lambda text: re.sub(rf"- {field}:[^\n]*\n", "", text, count=1)


DAMAGE = {
    "dropped watermark": _drop("Roster-Watermark"),
    "dropped status": _drop("Status"),
    "reworded status": lambda t: t.replace("- Status: running\n", "- Status: in progress\n", 1),
    "iteration edited": lambda t: t.replace("- Iteration: 1 / 20", "- Iteration: 9 / 20"),
    "second block appended": lambda t: t + "\n## Meta\n- Status: paused\n- Roster-Watermark: ISSUE-040\n",
    "second block first": lambda t: t.replace(
        "## Meta\n", "## Meta\n- Status: paused\n\n## Meta\n", 1),
    "heading renamed": lambda t: t.replace("## Meta\n", "## Sprint Meta\n", 1),
    "heading re-levelled": lambda t: t.replace("## Meta\n", "### Meta\n", 1),
    "heading mis-cased": lambda t: t.replace("## Meta\n", "## meta\n", 1),
    "heading unspaced": lambda t: t.replace("## Meta\n", "##Meta\n", 1),
    "lines reordered": lambda t: t.replace(
        "- Status: running\n- Roster-Watermark: ISSUE-011\n",
        "- Roster-Watermark: ISSUE-011\n- Status: running\n"),
    "line added": lambda t: t.replace("- Status: running\n", "- Status: running\n- Mood: good\n", 1),
    "watermark changed": lambda t: t.replace("ISSUE-011\n- Scope", "ISSUE-055\n- Scope"),
    "renamed, with a fenced look-alike elsewhere": lambda t: t.replace(
        "## Meta\n", "## Sprint Meta\n", 1) + "\n```\n### Meta\n- Status: running\n```\n",
    "fenced example added above": lambda t: t.replace(
        "## Meta\n", "```markdown\n## Meta\n- Status: completed\n```\n\n## Meta\n", 1),
}
#: Damage that leaves the live block itself intact: nothing to restore.
UNDAMAGED = {"fenced example added above"}
#: The decoy block's `paused` is a terminal Status, and is kept.
ENDS_PAUSED = {"second block first"}


class TestMetaRestore:
    @pytest.mark.parametrize("label", sorted(DAMAGE))
    def test_the_saved_block_comes_back_and_nothing_else_moves(self, tmp_path, capsys,
                                                               label):
        sprint = Sprint(tmp_path)
        pristine = sprint.read()
        assert sprint.run(capsys, "meta-save") == (
            0, {"saved": True, "lines": len(META), "error": None})
        damaged = DAMAGE[label](pristine)
        assert damaged != pristine, "the damage did nothing — fixture is stale"
        sprint.write(damaged)

        code, out = sprint.run(capsys, "meta-restore")
        assert code == 0 and out["error"] is None
        if label in UNDAMAGED:
            assert out == {"restored": False, "changes": [], "error": None}
            assert sprint.read() == damaged
        else:
            assert out["restored"] is True and out["changes"], label
            kept = "\n```\n### Meta\n- Status: running\n```\n" if "look-alike" in label else ""
            expected = pristine + kept
            if label in ENDS_PAUSED:
                expected = expected.replace("- Status: running\n- Roster",
                                            "- Status: paused\n- Roster")
            assert sprint.read() == expected, label
        assert sq.meta_structure_problem(sprint.read()) is None
        code, verdict = sprint.validate(capsys)
        if label in ENDS_PAUSED:
            assert (code, verdict["roster_boundary"]["state"]) == (0, "not-running")
        else:
            assert (code, verdict["roster_boundary"]["state"]) == (0, "accepted"), label
            assert verdict["roster_boundary"]["pinned"] == "ISSUE-011"

    def test_the_executors_own_progress_survives(self, tmp_path, capsys):
        """The executor's legitimate rewrite of the other sections is kept
        byte for byte while its `## Meta` is replaced."""
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        rest = [line.replace("| ISSUE-011 | active | 1 | — | shipped |",
                             "| ISSUE-011 | active | 2 | boom | implemented |")
                for line in REST] + ["## Escalations", "- ISSUE-011: look", ""]
        sprint.write(doc(["## Meta", "- Status: finishing up"], rest))
        code, out = sprint.run(capsys, "meta-restore")
        assert code == 0 and out["restored"] is True
        assert sprint.read() == doc(META, rest)

    def test_changes_name_what_was_put_back_and_removed(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        sprint.write(DAMAGE["second block appended"](
            DAMAGE["reworded status"](_drop("Roster-Watermark")(sprint.read()))))
        _code, out = sprint.run(capsys, "meta-restore")
        assert out["changes"] == [
            "put back: '- Status: running'",
            "put back: '- Roster-Watermark: ISSUE-011'",
            "removed: '- Status: in progress'",
            "removed 1 extra ## Meta block(s)",
            "removed with it: '- Status: paused'",
            "removed with it: '- Roster-Watermark: ISSUE-040'",
        ]

    def test_changes_are_bounded(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        junk = [f"- Junk {NAMES[n]}: " + "x" * 5000 for n in range(40)]
        sprint.write(doc(META + junk))
        _code, out = sprint.run(capsys, "meta-restore")
        assert out["changes"][-1] == "removed: and 35 more line(s)"
        assert len(json.dumps(out)) < 1000
        assert sprint.read() == doc()

    def test_an_unchanged_block_is_not_written(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        stamp = (sprint.path.stat().st_mtime_ns, sprint.path.stat().st_ino)
        assert sprint.run(capsys, "meta-restore") == (
            0, {"restored": False, "changes": [], "error": None})
        assert (sprint.path.stat().st_mtime_ns, sprint.path.stat().st_ino) == stamp

    def test_the_blank_lines_after_the_block_are_kept_as_they_were(self, tmp_path, capsys):
        two_blank = doc(rest=[""] + REST)
        sprint = Sprint(tmp_path, two_blank)
        sprint.run(capsys, "meta-save")
        sprint.write(two_blank.replace("- Roster-Watermark: ISSUE-011\n", ""))
        sprint.run(capsys, "meta-restore")
        assert sprint.read() == two_blank

    def test_crlf_documents_keep_their_line_endings(self, tmp_path, capsys):
        sprint = Sprint(tmp_path, doc(eol="\r\n"))
        pristine = sprint.read()
        sprint.run(capsys, "meta-save")
        sprint.write(pristine.replace("- Roster-Watermark: ISSUE-011\r\n", ""))
        assert sprint.run(capsys, "meta-restore")[1]["restored"] is True
        assert sprint.read() == pristine

    def test_no_heading_at_all_inserts_the_block_and_says_so(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        sprint.write("# Sprint State\n" + "\n".join(REST) + "\n")
        code, out = sprint.run(capsys, "meta-restore")
        assert code == 0 and out["restored"] is True
        assert out["changes"] == [
            "inserted the ## Meta block — none was found, so if an old block "
            "remains under another heading, delete it"]
        assert sprint.read() == doc()

    def test_two_lookalike_headings_are_not_guessed_between(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        text = (sprint.read().replace("## Meta\n", "## Sprint Meta\n")
                + "\n### Meta\n- Status: running\n")
        sprint.write(text)
        _code, out = sprint.run(capsys, "meta-restore")
        assert out["changes"][0].startswith("inserted the ## Meta block")
        # Both look-alike sections are still there: nothing was deleted on a guess.
        assert "## Sprint Meta\n" in sprint.read()
        assert "### Meta\n- Status: running\n" in sprint.read()
        assert len(sq._meta_heading_lines(sprint.read().splitlines())) == 1

    @pytest.mark.parametrize("heading", ["### PR Meta", "## Review Meta", "# Meta"])
    def test_an_unrelated_heading_that_ends_in_meta_is_left_alone(
        self, tmp_path, capsys, heading
    ):
        """It is the sprint's Meta only if a saved field line is under it."""
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        notes = f"## Evidence\n{heading}\n- reviewer: someone\n- verdict: pass\n"
        sprint.write("# Sprint State\n" + "\n".join(REST) + "\n" + notes)
        _code, out = sprint.run(capsys, "meta-restore")
        assert out["changes"][0].startswith("inserted the ## Meta block")
        assert sprint.read() == doc() + notes

    @pytest.mark.parametrize("label,damage", [
        ("next heading re-levelled", lambda t: t.replace("## Issue Progress", "### Issue Progress")),
        ("next heading unspaced", lambda t: t.replace("## Issue Progress", "##Issue Progress")),
        ("next heading deleted", lambda t: t.replace("## Issue Progress\n", "")),
        ("every later heading re-levelled",
         lambda t: t.replace("\n## ", "\n### ").replace("\n### Meta\n", "\n## Meta\n")),
        ("open fence under meta", lambda t: t.replace("\n## Issue Progress", "\n```\n## Issue Progress")),
        ("open fence inside meta", lambda t: t.replace("- Status: running\n", "- Status: running\n```\n")),
    ])
    def test_nothing_outside_the_block_is_ever_removed(self, tmp_path, capsys, label,
                                                       damage):
        """Only the heading and the lines directly under it are replaced.
        The first version replaced up to the next `## ` line, and these
        rewrites made the roster part of that."""
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        damaged = damage(sprint.read().replace("- Iteration: 1 / 20", "- Iteration: 5 / 20"))
        sprint.write(damaged)
        code, out = sprint.run(capsys, "meta-restore")
        assert code == 0 and out["restored"] is True, label
        after = sprint.read()
        assert "- Iteration: 1 / 20\n" in after and "- Iteration: 5 / 20" not in after
        # Every line of the damaged file outside the managed block survives, in order.
        lines = damaged.splitlines()
        heading = lines.index("## Meta")
        outside = lines[:heading] + lines[sq._meta_block_end(lines, heading):]
        remaining = iter(after.splitlines())
        assert all(line in remaining for line in outside), label
        for row in ("| ISSUE-010 | active | 1 | — | shipped |",
                    "| ISSUE-011 | active | 1 | — | shipped |"):
            assert row in after, label

    def test_what_a_restore_cannot_repair_is_left_for_validate(self, tmp_path, capsys):
        """A fence pushed into the middle of the block strands the fields
        below it. They are not deleted on a guess; `validate` refuses."""
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        sprint.write(sprint.read().replace(
            "- Status: running\n", "- Status: running\n```\n## Example\n```\n", 1))
        code, out = sprint.run(capsys, "meta-restore")
        assert code == 0 and out["restored"] is True
        assert sprint.read().count("- Roster-Watermark: ISSUE-011\n") == 2
        code, verdict = sprint.validate(capsys)
        assert code == sq.ROSTER_BOUNDARY_EXIT and verdict["valid"] is False

    @pytest.mark.parametrize("word", ["paused", "completed", "**done**",
                                      "paused (until Monday)", "completed — all shipped"])
    def test_a_terminal_status_written_during_the_iteration_is_kept(
        self, tmp_path, capsys, word
    ):
        """A person pausing the sprint. Everything else is still restored."""
        sprint = Sprint(tmp_path)
        pristine = sprint.read()
        sprint.run(capsys, "meta-save")
        sprint.write(_drop("Roster-Watermark")(pristine).replace(
            "- Status: running\n", f"- Status: {word}\n", 1))
        code, out = sprint.run(capsys, "meta-restore")
        assert code == 0 and out["restored"] is True
        kept = f"kept: {sq._truncate_value('- Status: ' + word)!r} " + KEPT
        assert out["changes"] == [kept, "put back: '- Roster-Watermark: ISSUE-011'"]
        paused = pristine.replace(
            "- Status: running\n- Roster", f"- Status: {word}\n- Roster")
        assert sprint.read() == paused
        # Alone, it is reported and nothing is written.
        sprint.write(pristine)
        sprint.run(capsys, "meta-save")
        sprint.write(paused)
        stamp = sprint.path.stat().st_mtime_ns
        code, out = sprint.run(capsys, "meta-restore")
        assert (code, out["restored"], out["changes"]) == (0, False, [kept])
        assert sprint.path.stat().st_mtime_ns == stamp
        # And the loop's stop decision sees it.
        _code, out = sprint.run(capsys, "set-meta", "--iteration", "1 / 20")
        assert out["status"] != "running"

    @pytest.mark.parametrize("value", ["in progress", "paused -> running",
                                       "completed (except ISSUE-011 still running)",
                                       "dispatching"])
    def test_a_status_that_does_not_stop_the_sprint_is_undone(
        self, tmp_path, capsys, value
    ):
        sprint = Sprint(tmp_path)
        pristine = sprint.read()
        sprint.run(capsys, "meta-save")
        sprint.write(pristine.replace("- Status: running\n", f"- Status: {value}\n", 1))
        sprint.run(capsys, "meta-restore")
        assert sprint.read() == pristine

    def test_a_saved_terminal_status_is_not_replaced_by_another(self, tmp_path, capsys):
        paused = [m.replace("running", "paused") for m in META]
        sprint = Sprint(tmp_path, doc(paused))
        pristine = sprint.read()
        # `meta-save` does not save a stopped sprint; an older kit's block may.
        sprint.snap.parent.mkdir(parents=True, exist_ok=True)
        sprint.snap.write_text("\n".join(paused) + "\n", encoding="utf-8")
        sprint.write(pristine.replace("- Status: paused\n", "- Status: completed\n", 1))
        sprint.run(capsys, "meta-restore")
        assert sprint.read() == pristine

    def test_save_then_set_then_restore_is_the_documented_order(self, tmp_path, capsys):
        """The loop sets the iteration BEFORE it saves, so the restore does
        not roll the iteration back."""
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "set-meta", "--status", "running", "--iteration", "4 / 20")
        sprint.run(capsys, "meta-save")
        sprint.write(_drop("Roster-Watermark")(sprint.read()))
        sprint.run(capsys, "meta-restore")
        assert "- Iteration: 4 / 20\n" in sprint.read()
        assert "- Roster-Watermark: ISSUE-011\n" in sprint.read()


MORE = "more than a `## Meta` heading and the `Name: value` lines under it"
#: Distinct letters-only field names (a field name carries no digit).
NAMES = [a + b for a in "abcdefghij" for b in "abcdefghij"]
KEPT = "(a Status that stops the sprint is not undone)"
BAD_SNAPSHOTS = {
    "another heading": ("## Meta\n- Status: running\n## Issue Progress\n", MORE),
    "a sub-heading": ("## Meta\n- Status: running\n### Notes\n", MORE),
    "a code fence": ("## Meta\n```\n- Status: running\n```\n", MORE),
    "a tilde fence": ("## Meta\n~~~\n- a\n~~~\n", MORE),
    "a blank line inside": ("## Meta\n- Status: running\n\n- Roster-Watermark: ISSUE-040\n",
                            "it contains a blank line"),
    "prose after a blank line": ("## Meta\n- Status: running\n\nSome notes.\n", "blank line"),
    "a separator": ("## Meta\n- Status: running\u2028## x\n", "line separator"),
    "not meta": ("## Issue Progress\n- Status: running\n", "first line is not `## Meta`"),
    "preamble": ("\n## Meta\n- Status: running\n", "first line is not `## Meta`"),
    "empty": ("", "first line is not `## Meta`"),
    "too many lines": ("## Meta\n" + "- a: b\n" * 64, "more than 64 lines"),
    "too large": ("## Meta\n- a: " + "x" * 17000 + "\n", "larger than 16384 bytes"),
}


class TestTheSavedBlockIsUntrustedInput:
    @pytest.mark.parametrize("label", sorted(BAD_SNAPSHOTS))
    def test_a_saved_block_that_is_not_one_plain_meta_section_is_refused(
        self, tmp_path, capsys, label
    ):
        content, cause = BAD_SNAPSHOTS[label]
        sprint = Sprint(tmp_path, _drop("Roster-Watermark")(doc()))
        before = sprint.read()
        sprint.snap.parent.mkdir(parents=True)
        sprint.snap.write_text(content, encoding="utf-8")
        code, out = sprint.run(capsys, "meta-restore")
        assert code == sq.META_REFUSED_EXIT and out["restored"] is False
        assert cause in out["error"] and "sprint_state was not changed" in out["error"]
        assert sprint.read() == before

    @pytest.mark.parametrize("kind", ["missing", "directory", "symlink", "not utf-8"])
    def test_an_unreadable_saved_block_is_refused(self, tmp_path, capsys, kind):
        sprint = Sprint(tmp_path)
        before = sprint.read()
        sprint.snap.parent.mkdir(parents=True)
        if kind == "directory":
            sprint.snap.mkdir()
        elif kind == "symlink":
            real = tmp_path / "real.md"
            real.write_text("\n".join(META) + "\n", encoding="utf-8")
            sprint.snap.symlink_to(real)
        elif kind == "not utf-8":
            sprint.snap.write_bytes(b"## Meta\n- a: \xff\xfe\n")
        code, out = sprint.run(capsys, "meta-restore")
        assert code == sq.META_REFUSED_EXIT
        assert "cannot be used" in out["error"]
        assert out["error"].endswith(sq._NOT_RESTORED_ADVICE)
        assert "Do NOT run meta-save now" in sq._NOT_RESTORED_ADVICE
        assert sprint.read() == before

    def test_the_refusal_is_cleared_by_what_it_says(self, tmp_path, capsys):
        """Replayed: `meta-save`, then the restore works."""
        sprint = Sprint(tmp_path)
        assert sprint.run(capsys, "meta-restore")[0] == sq.META_REFUSED_EXIT
        assert sprint.run(capsys, "meta-save")[0] == 0
        assert sprint.run(capsys, "meta-restore")[0] == 0

    @pytest.mark.parametrize("label,text,cause", [
        ("none", doc(["## Sprint Meta"] + META[1:]), "no `## Meta` heading"),
        ("two", doc() + "\n## Meta\n- Status: paused\n", "2 `## Meta` heading lines"),
        ("separator", doc(META + ["- Note: a\u2028b"]), "line separator (U+2028)"),
        ("fenced heading inside", doc(META + ["```", "## Example", "```"]),
         "inside a code fence sits within"),
    ])
    def test_save_refuses_a_meta_it_cannot_locate(self, tmp_path, capsys, label, text,
                                                  cause):
        sprint = Sprint(tmp_path, text)
        code, out = sprint.run(capsys, "meta-save")
        assert code == sq.META_REFUSED_EXIT and out["saved"] is False
        assert cause in out["error"]
        assert not sprint.snap.exists()

    @pytest.mark.parametrize("extra", [
        ["```", "- x: y", "```"], ["", "### Notes", "- a note"], ["### Notes", "- a note"],
        ["", "Free prose after a blank line."], ["", "| a | table |"],
        ["", "- a plain bullet that is not a field"]])
    def test_what_follows_the_field_lines_in_meta_does_not_block_the_save(
        self, tmp_path, capsys, extra
    ):
        """The managed block is the heading and the lines directly under
        it. Notes, a sub-heading or a fenced example further down in the
        section are legal there, are not saved, and are not touched."""
        text = doc(META + extra)
        sprint = Sprint(tmp_path, text)
        assert sprint.run(capsys, "meta-save")[0] == 0
        assert sprint.snap.read_text(encoding="utf-8") == "\n".join(META) + "\n"
        sprint.write(text.replace("- Roster-Watermark: ISSUE-011\n", ""))
        assert sprint.run(capsys, "meta-restore")[1]["restored"] is True
        assert sprint.read() == text

    @pytest.mark.parametrize("label,damage", [
        ("under the heading", lambda t: t.replace("## Meta\n", "## Meta\n\n", 1)),
        ("mid-block", lambda t: t.replace("- Parallel: 3\n", "- Parallel: 3\n\n", 1)),
        ("between every field", lambda t: t.replace("\n- ", "\n\n- ", 6)),
    ])
    def test_a_blank_line_inside_the_block_is_layout_not_damage(
        self, tmp_path, capsys, label, damage
    ):
        """Stopping the block at the first blank line stranded the fields
        below it, and the restore wrote a second copy above them."""
        sprint = Sprint(tmp_path)
        pristine = sprint.read()
        sprint.run(capsys, "meta-save")
        spaced = damage(pristine)
        assert spaced != pristine
        sprint.write(spaced)
        code, out = sprint.run(capsys, "meta-restore")
        assert (code, out) == (0, {"restored": False, "changes": [], "error": None})
        assert sprint.read() == spaced
        assert sprint.validate(capsys)[1]["roster_boundary"]["state"] == "accepted"
        # With real damage as well: one copy of every field afterwards.
        sprint.run(capsys, "meta-save")
        sprint.write(sprint.read().replace("- Roster-Watermark: ISSUE-011\n", "", 1))
        code, out = sprint.run(capsys, "meta-restore")
        assert code == 0 and out["restored"] is True
        assert sprint.read() == pristine, label
        assert sprint.run(capsys, "set-meta", "--iteration", "2 / 20")[0] == 0

    def test_field_bullets_after_a_blank_line_are_part_of_the_block(self, tmp_path, capsys):
        text = doc(META + ["", "- Late: field"])
        sprint = Sprint(tmp_path, text)
        sprint.run(capsys, "meta-save")
        assert sprint.snap.read_text(encoding="utf-8") == "\n".join(
            META + ["- Late: field"]) + "\n"
        sprint.write(text.replace("- Late: field\n", "- Late: changed\n"))
        assert sprint.run(capsys, "meta-restore")[1]["restored"] is True
        assert sprint.read() == doc(META + ["- Late: field"])

    def test_a_restore_consumes_the_saved_block(self, tmp_path, capsys):
        """One save, one restore. A saved block still on disk then means a
        phase was dispatched and never restored — and only then does a
        resume have something to put back."""
        sprint = Sprint(tmp_path, _drop("Roster-Watermark")(doc()))
        sprint.run(capsys, "meta-save")
        assert sprint.run(capsys, "meta-restore")[0] == 0
        assert not sprint.snap.exists()
        # The loop stopped at exit 3; a person makes the fix it asked for.
        fixed = sprint.read().replace("- Scope:", "- Roster-Watermark: ISSUE-011\n- Scope:")
        sprint.write(fixed)
        assert sprint.validate(capsys)[1]["roster_boundary"]["state"] == "accepted"
        # Resume runs the restore first: there is nothing to restore from.
        code, out = sprint.run(capsys, "meta-restore")
        assert code == sq.META_REFUSED_EXIT and out["restored"] is False
        assert sprint.read() == fixed

    def test_an_interrupted_phase_is_undone_on_resume(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        pristine = sprint.read()
        sprint.run(capsys, "meta-save")
        sprint.write(pristine.replace("ISSUE-011\n- Scope", "ISSUE-055\n- Scope"))
        # ... the session dies here; on resume:
        code, out = sprint.run(capsys, "meta-restore")
        assert code == 0 and out["restored"] is True
        assert sprint.read() == pristine
        assert not sprint.snap.exists()

    @pytest.mark.parametrize("label,below", [
        ("a table with its heading dropped", ["| Issue | Phase |", "|---|---|", "| ISSUE-001 | shipped |"]),
        ("prose", ["The sprint is going well: really."[:23]]),
        ("an issue bullet", ["- ISSUE-004: 3 consecutive failures"]),
        ("an iteration bullet", ["", "- [iteration 1] ISSUE-050: found"]),
        ("an issue bullet after a blank line", ["", "- ISSUE-004: 3 consecutive failures"]),
    ])
    def test_only_name_value_lines_belong_to_the_block(self, tmp_path, capsys, label, below):
        """Lines under the fields that are not fields are never saved, and
        never removed by a restore."""
        text = doc(META + below)
        sprint = Sprint(tmp_path, text)
        assert sprint.run(capsys, "meta-save")[0] == 0
        assert sprint.snap.read_text(encoding="utf-8") == "\n".join(META) + "\n"
        sprint.write(text.replace("- Roster-Watermark: ISSUE-011\n", "", 1))
        code, out = sprint.run(capsys, "meta-restore")
        assert code == 0 and out["restored"] is True
        for line in below:
            assert line + "\n" in sprint.read(), label
        assert "- Roster-Watermark: ISSUE-011\n" in sprint.read()

    def test_an_extra_block_takes_only_its_field_lines_and_says_which(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        tail = ["## Meta", "- Status: running", "- Owner: someone", "",
                "- ISSUE-004: 3 consecutive failures", "- [iteration 2] ISSUE-060: found", ""]
        sprint.write(sprint.read() + "\n".join(tail))
        code, out = sprint.run(capsys, "meta-restore")
        assert code == 0 and out["restored"] is True
        assert out["changes"] == ["removed 1 extra ## Meta block(s)",
                                  "removed with it: '- Owner: someone'"]
        assert "- ISSUE-004: 3 consecutive failures\n" in sprint.read()
        assert "- [iteration 2] ISSUE-060: found\n" in sprint.read()
        assert sprint.read().count("## Meta") == 1

    def test_a_block_is_saved_only_for_a_running_sprint(self, tmp_path, capsys):
        """A block saved for a stopped sprint stayed on disk, and the next
        resume restored it over whatever a person had edited meanwhile."""
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        assert sprint.snap.exists()
        for value in ("paused", "paused (until Monday)", "in progress"):
            sprint.write(doc([m.replace("- Status: running", f"- Status: {value}") for m in META]))
            code, out = sprint.run(capsys, "meta-save")
            assert code == sq.META_REFUSED_EXIT and out["saved"] is False
            assert "not running" in out["error"] and "do not dispatch" in out["error"]
            assert not sprint.snap.exists()
        # So: a person pauses, edits Meta, resumes — nothing to undo it with.
        edited = sprint.read().replace("- Parallel: 3", "- Parallel: 5")
        sprint.write(edited)
        assert sprint.run(capsys, "meta-restore")[0] == sq.META_REFUSED_EXIT
        assert sprint.read() == edited

    def test_a_pause_added_beside_the_old_status_line_is_kept(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        pristine = sprint.read()
        sprint.run(capsys, "meta-save")
        sprint.write(pristine.replace("- Status: running\n", "- Status: paused\n- Status: running\n", 1))
        code, out = sprint.run(capsys, "meta-restore")
        assert code == 0 and out["restored"] is True
        assert out["changes"][0] == "kept: '- Status: paused' " + KEPT
        assert sprint.read() == pristine.replace("- Status: running\n", "- Status: paused\n", 1)
        assert sprint.run(capsys, "set-meta", "--iteration", "2 / 20")[1]["status"] == "terminal"

    def test_a_saved_block_with_no_field_line_is_refused(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        before = sprint.read()
        sprint.snap.parent.mkdir(parents=True, exist_ok=True)
        sprint.snap.write_text("## Meta\n", encoding="utf-8")
        code, out = sprint.run(capsys, "meta-restore")
        assert code == sq.META_REFUSED_EXIT
        assert "it has no `Name: value` line under the heading" in out["error"]
        assert sprint.read() == before

    def test_a_pause_added_below_the_old_status_line_is_kept(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        pristine = sprint.read()
        sprint.run(capsys, "meta-save")
        sprint.write(pristine.replace("- Status: running\n", "- Status: running\n- Status: paused\n", 1))
        _code, out = sprint.run(capsys, "meta-restore")
        assert out["changes"][0] == "kept: '- Status: paused' " + KEPT
        assert sprint.read() == pristine.replace("- Status: running\n", "- Status: paused\n", 1)

    def test_the_lines_lost_with_an_extra_block_are_bounded(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        extra = ["## Meta"] + [f"- Extra {NAMES[n]}: v" for n in range(8)] + [""]
        sprint.write(sprint.read() + "\n".join(extra))
        _code, out = sprint.run(capsys, "meta-restore")
        assert out["changes"] == (
            ["removed 1 extra ## Meta block(s)"]
            + [f"removed with it: '- Extra {NAMES[n]}: v'" for n in range(5)]
            + ["removed with it: and 3 more line(s)"])

    @pytest.mark.parametrize("line", [
        "- Max iterations (cap): 20", "- Budget 2027, Q1: small", "- [Status note]: none",
        "1. Owner: someone", "Status: running", "**Iteration**: 1 / 20",
    ])
    def test_a_field_below_an_unusual_field_line_is_still_restored(
        self, tmp_path, capsys, line
    ):
        """The block stopped at `- Max iterations (cap): 20`, so a changed
        watermark below it was neither saved nor put back — and the restore
        reported a clean block."""
        meta = [m for m in META if not (m.startswith("- Status") and "Status: running" == line)]
        meta = [m for m in meta if not (m.startswith("- Iteration") and "Iteration" in line)]
        at = meta.index("- Roster-Watermark: ISSUE-011")
        meta = meta[:at] + [line] + meta[at:]
        sprint = Sprint(tmp_path, doc(meta))
        pristine = sprint.read()
        assert sprint.run(capsys, "meta-save")[0] == 0
        assert sprint.snap.read_text(encoding="utf-8") == "\n".join(meta) + "\n"
        sprint.write(pristine.replace("ISSUE-011\n- Scope", "ISSUE-040\n- Scope"))
        code, out = sprint.run(capsys, "meta-restore")
        assert code == 0 and out["restored"] is True
        assert sprint.read() == pristine

    def test_a_sentence_under_the_fields_is_not_a_field(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        notes = ["", "Note: ISSUE-011 needs a human look before ship", "Summary: done"]
        noted = doc(META + notes)
        sprint.write(noted)
        assert sprint.run(capsys, "meta-restore")[1] == {
            "restored": False, "changes": [], "error": None}
        assert sprint.read() == noted

    @pytest.mark.skipif(os.name == "nt", reason="symlinks")
    def test_a_symlink_where_the_block_is_saved_is_replaced_not_followed(
        self, tmp_path, capsys
    ):
        sprint = Sprint(tmp_path)
        victim = tmp_path / "victim.md"
        victim.write_text("keep me\n", encoding="utf-8")
        sprint.snap.parent.mkdir(parents=True, exist_ok=True)
        sprint.snap.symlink_to(victim)
        assert sprint.run(capsys, "meta-save")[0] == 0
        assert victim.read_text(encoding="utf-8") == "keep me\n"
        assert sprint.snap.is_file() and not sprint.snap.is_symlink()
        sprint.write(_drop("Roster-Watermark")(sprint.read()))
        assert sprint.run(capsys, "meta-restore")[1]["restored"] is True

    def test_following_a_refused_restore_does_not_certify_the_damage(self, tmp_path, capsys):
        """The refusal used to say "Run meta-save". After the executor has
        run, that saves the damaged block and the next restore says clean."""
        sprint = Sprint(tmp_path)
        code, out = sprint.run(capsys, "meta-restore")
        assert code == sq.META_REFUSED_EXIT
        assert "Run meta-save" not in out["error"]
        assert out["error"].endswith(sq._NOT_RESTORED_ADVICE)

    def test_a_refused_save_does_not_leave_an_older_block_to_be_restored(
        self, tmp_path, capsys
    ):
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        assert sprint.snap.exists()
        sprint.write(sprint.read() + "\n## Meta\n- Status: paused\n")
        before = sprint.read()
        assert sprint.run(capsys, "meta-save")[0] == sq.META_REFUSED_EXIT
        assert not sprint.snap.exists()
        assert sprint.run(capsys, "meta-restore")[0] == sq.META_REFUSED_EXIT
        assert sprint.read() == before

    @pytest.mark.parametrize("command", ["set-meta", "meta-save", "meta-restore"])
    def test_an_undecodable_sprint_state_is_a_refusal_not_a_traceback(
        self, tmp_path, capsys, command
    ):
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        raw = sprint.path.read_bytes() + b"\xff\xfe\n"
        sprint.path.write_bytes(raw)
        argv = ["--status", "paused"] if command == "set-meta" else []
        code, out = sprint.run(capsys, command, *argv)
        assert code == sq.META_REFUSED_EXIT
        assert "UnicodeDecodeError while reading or writing" in out["error"]
        assert out["error"] in sprint.err
        assert sprint.path.read_bytes() == raw

    def test_an_unwritable_snapshot_path_is_a_refusal_not_a_traceback(
        self, tmp_path, capsys
    ):
        sprint = Sprint(tmp_path)
        sprint.snap.mkdir(parents=True)
        code, out = sprint.run(capsys, "meta-save")
        assert code == sq.META_REFUSED_EXIT and "while reading or writing" in out["error"]

    @pytest.mark.parametrize("extra,cause", [
        (["- Note: " + "x" * 17000], "larger than 16384 bytes"),
        ([f"- F {NAMES[n]}: v" for n in range(70)], "more than 64 lines"),
    ])
    def test_save_refuses_an_oversized_block(self, tmp_path, capsys, extra, cause):
        sprint = Sprint(tmp_path, doc(META + extra))
        code, out = sprint.run(capsys, "meta-save")
        assert code == sq.META_REFUSED_EXIT and cause in out["error"]
        assert not sprint.snap.exists()

    def test_a_saved_block_always_passes_the_restores_checks(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        saved = sprint.snap.read_text(encoding="utf-8")
        assert saved == "\n".join(META) + "\n"
        assert sq._saved_block_problem(saved) is None

    def test_missing_sprint_state(self, tmp_path, capsys):
        sprint = Sprint(tmp_path)
        sprint.run(capsys, "meta-save")
        sprint.path.unlink()
        assert sprint.run(capsys, "meta-restore") == (2, None)
        assert sprint.run(capsys, "meta-save") == (2, None)


# ── the skill runs them ──────────────────────────────────────────────


SKILL_TMPL = REPO_ROOT / "skills" / "sprint" / "SKILL.md.tmpl"
SKILL_MD = REPO_ROOT / "skills" / "sprint" / "SKILL.md"
TEAM_LEAD = REPO_ROOT / "agents" / "team-lead.md"


def _commands(path):
    """Every `sprint_queue.py <subcommand>` invocation in the file, in order."""
    return re.findall(r"python3 scripts/sprint_queue\.py ([a-z-]+)([^\n`]*)",
                      path.read_text(encoding="utf-8"))


class TestTheSprintSkillRunsTheCommands:
    @pytest.mark.parametrize("path", [SKILL_TMPL, SKILL_MD], ids=["tmpl", "generated"])
    def test_the_loop_saves_before_dispatch_and_restores_before_validate(self, path):
        names = [name for name, _args in _commands(path)]
        loop = names[names.index("next-action"):]
        order = [n for n in loop if n in ("set-meta", "meta-save", "meta-restore", "validate")]
        assert order[:4] == ["set-meta", "meta-save", "meta-restore", "validate"], order
        text = path.read_text(encoding="utf-8")
        loop = text.index("sprint_queue.py next-action")
        save = text.index("sprint_queue.py meta-save", loop)
        dispatch = text.index("**d) Invoke team-lead agent", loop)
        restore = text.index("sprint_queue.py meta-restore", loop)
        validate = text.index("sprint_queue.py validate", loop)
        assert loop < save < dispatch < restore < validate

    @pytest.mark.parametrize("path", [SKILL_TMPL, SKILL_MD], ids=["tmpl", "generated"])
    def test_save_and_restore_name_the_same_snapshot(self, path):
        args = [(name, rest) for name, rest in _commands(path) if name.startswith("meta-")]
        assert {name for name, _rest in args} == {"meta-save", "meta-restore"}
        snapshots = {re.search(r"--snapshot (\S+)", rest).group(1) for _name, rest in args}
        assert snapshots == {".claude/run/sprint_meta.md"}

    @pytest.mark.parametrize("path", [SKILL_TMPL, SKILL_MD], ids=["tmpl", "generated"])
    def test_the_loop_never_writes_running_inside_an_iteration(self, path):
        """`--status running` in the loop body would overwrite a person's
        `paused` every iteration. It is written at start and on resume."""
        names = _commands(path)
        first_next_action = [name for name, _rest in names].index("next-action")
        before = [rest for name, rest in names[:first_next_action] if name == "set-meta"]
        after = [rest for name, rest in names[first_next_action:] if name == "set-meta"]
        assert len(before) == 2 and all("--status running" in rest for rest in before)
        assert after and "--status" not in after[0] and "--iteration" in after[0]

    @pytest.mark.parametrize("path", [SKILL_TMPL, SKILL_MD], ids=["tmpl", "generated"])
    def test_only_a_running_status_goes_on_to_dispatch(self, path):
        text = path.read_text(encoding="utf-8")
        step = text[text.index("**c2) Set the iteration"):text.index("**d) Invoke team-lead")]
        assert "Only `running` goes on." in step
        assert "--status running" not in step
        assert "do\n        **not** write `running`, and do **not** run the next command" in step
        assert step.index("set-meta --sprint-state") < step.index("Only `running` goes on.") \
            < step.index("meta-save --sprint-state")
        gate = text[text.index("5) **Pipeline completion gate**"):text.index("6) Report sprint results")]
        assert "Then do not return" in gate

    def test_the_team_lead_is_told_a_stop_word_stops_the_sprint(self):
        text = TEAM_LEAD.read_text(encoding="utf-8")
        assert "**stops the sprint** at the next iteration, so never write one" in text

    @pytest.mark.parametrize("path", [SKILL_TMPL, SKILL_MD], ids=["tmpl", "generated"])
    def test_an_existing_sprint_is_never_deleted_without_asking(self, path):
        text = path.read_text(encoding="utf-8")
        step = text[text.index("2) Check for existing sprint state:"):text.index("**Pin the roster boundary**")]
        assert "exists, ask user: resume or start fresh? Ask **whatever its\n     `Status` says**" in step
        assert "Status=running" not in step
        # A fresh start discards an older sprint's saved block and saves none.
        assert "rm -f .claude/run/sprint_meta.md" in step
        assert step.count("meta-save") == 0

    @pytest.mark.parametrize("path", [SKILL_TMPL, SKILL_MD], ids=["tmpl", "generated"])
    def test_the_end_status_is_written_after_the_completion_gate(self, path):
        """Written before it, step 5's return to the loop met a status that
        4c2 stops on, and the drain never ran."""
        text = path.read_text(encoding="utf-8")
        loop_end = text[text.index("**When the loop ends**"):text.index("5) **Pipeline completion gate**")]
        assert "set-meta" not in loop_end
        gate = text[text.index("5) **Pipeline completion gate**"):text.index("6) Report sprint results")]
        assert gate.index("return to step 4") < gate.index("only when not returning to step 4") \
            < gate.index("--status completed")

    @pytest.mark.parametrize("path", [SKILL_TMPL, SKILL_MD], ids=["tmpl", "generated"])
    def test_every_documented_invocation_parses(self, path, tmp_path, capsys):
        """The commands as written in the skill are run, with placeholders
        filled — a flag the engine does not have fails here."""
        sprint = Sprint(tmp_path)
        fills = {"{N}": "3", "{MAX_ITERATIONS}": "20", "docs/sprint_state.md": str(sprint.path),
                 ".claude/run/sprint_meta.md": str(sprint.snap)}
        ran = []
        for name, rest in _commands(path):
            if name not in ("set-meta", "meta-save", "meta-restore"):
                continue
            for key, value in fills.items():
                rest = rest.replace(key, value)
            import shlex

            code = sq.main([name] + shlex.split(rest))
            capsys.readouterr()
            # The resume step restores before anything was saved in this
            # run; the skill says a non-zero exit there means "no saved
            # block — go on".
            first_restore = name == "meta-restore" and "meta-save" not in ran
            assert code == (sq.META_REFUSED_EXIT if first_restore else 0), (name, rest)
            ran.append(name)
        assert ran.count("set-meta") >= 2 and "meta-save" in ran and "meta-restore" in ran
        assert "- Iteration: 3 / 20\n" in sprint.read()

    def test_the_team_lead_is_not_licensed_to_edit_meta(self):
        text = TEAM_LEAD.read_text(encoding="utf-8")
        assert "**Do not edit `## Meta`.**" in text
        for path in (TEAM_LEAD, SKILL_TMPL, SKILL_MD):
            body = path.read_text(encoding="utf-8")
            assert "edit only `Iteration` and `Status`" not in body
            assert "editing only\n      `Iteration` and `Status`" not in body
