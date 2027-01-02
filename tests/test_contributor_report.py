import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from contributor_report import _log_path, _slugify, write_report


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Redirect all paths to temp directory."""
    import contributor_report
    import kit_config

    logs_dir = tmp_path / "contributor-logs"
    config_dir = tmp_path / "config"

    monkeypatch.setattr(contributor_report, "LOGS_DIR", logs_dir)
    monkeypatch.setattr(kit_config, "CONFIG_DIR", config_dir)
    monkeypatch.setattr(kit_config, "CONFIG_FILE", config_dir / "config.json")

    # Enable contributor mode by default for tests
    config_dir.mkdir(parents=True)
    (config_dir / "config.json").write_text('{"contributor_mode": true}')

    yield {"logs": logs_dir, "config": config_dir}


class TestSlugify:
    def test_basic(self):
        assert _slugify("Hello World") == "hello-world"

    def test_special_chars(self):
        assert _slugify("test! @#$% step") == "test-step"

    def test_max_length(self):
        long = "a" * 100
        assert len(_slugify(long)) <= 60


class TestWriteReport:
    def test_writes_report_to_log_dir(self, isolated_env):
        ok, msg = write_report("implement", "code review", 7, "Instructions unclear")
        assert ok
        assert "written" in msg.lower() or "Report" in msg

        # Verify file exists
        logs = isolated_env["logs"]
        files = list(logs.iterdir())
        assert len(files) == 1
        content = files[0].read_text()
        assert "code review" in content
        assert "Rating: 7" in content

    def test_skips_duplicate_report(self, isolated_env):
        write_report("implement", "code review", 7, "First note")
        ok, msg = write_report("implement", "code review", 7, "  first   NOTE ")
        assert not ok
        assert "Duplicate report" in msg

    def test_same_step_and_rating_with_different_notes_is_written(self, isolated_env):
        # ISSUE-191: an unrelated old report with the same step and rating
        # used to swallow the new finding.
        write_report("implement", "code review", 7, "UI e2e requirement")
        ok, msg = write_report("implement", "code review", 7, "process AC is blocked")
        assert ok, msg
        content = next(isolated_env["logs"].iterdir()).read_text()
        assert "- Notes: UI e2e requirement\n" in content
        assert "- Notes: process AC is blocked\n" in content

    def test_duplicate_found_in_a_file_written_before_the_change(self, isolated_env):
        path = _log_path("implement", "code review")
        path.parent.mkdir(parents=True)
        path.write_text(
            "# Contributor Report: /implement\n"
            "\n## code review\n- Step: code review | Rating: 7\n"
            "- Notes: old finding\n- Skill: /implement\n"
            "- Date: 2026-08-13 05:47 UTC\n- Session: 20260813-1\n",
            encoding="utf-8")
        ok, msg = write_report("implement", "code review", 7, "old finding")
        assert not ok
        assert "Duplicate report" in msg
        ok, _ = write_report("implement", "code review", 7, "a new finding")
        assert ok

    def test_notes_that_are_a_prefix_of_an_old_report_are_not_a_duplicate(self, isolated_env):
        write_report("implement", "code review", 7, "process AC blocked and more")
        ok, _ = write_report("implement", "code review", 7, "process AC blocked")
        assert ok

    def test_allows_different_rating_same_step(self, isolated_env):
        write_report("implement", "code review", 7, "First note")
        ok, _ = write_report("implement", "code review", 8, "Better now")
        assert ok

    def test_max_three_reports_per_session(self, isolated_env):
        write_report("implement", "step1", 5, "note1")
        write_report("implement", "step2", 6, "note2")
        write_report("implement", "step3", 7, "note3")
        ok, msg = write_report("implement", "step4", 8, "note4")
        assert not ok
        assert "limit" in msg.lower() or "Skipping" in msg

    def test_skips_when_contributor_mode_off(self, isolated_env):
        config = isolated_env["config"]
        (config / "config.json").write_text('{"contributor_mode": false}')

        ok, msg = write_report("implement", "step1", 5, "note")
        assert not ok
        assert "off" in msg.lower() or "Skipping" in msg

    def test_rating_validation(self, isolated_env):
        ok, msg = write_report("implement", "step1", 11, "note")
        assert not ok
        assert "0-10" in msg

        ok, msg = write_report("implement", "step1", -1, "note")
        assert not ok
        assert "0-10" in msg

    def test_notes_containing_the_skill_line_are_compared_whole(self, isolated_env):
        multi = "X\n- Skill: /uiux is hit too"
        assert write_report("implement", "code review", 7, multi)[0]
        assert write_report("implement", "code review", 7, "X")[0]
        ok, msg = write_report("implement", "code review", 7, multi)
        assert not ok and "Duplicate report" in msg
