"""ISSUE-159: `/ship`'s argument and default-branch contract, as text.

Items 1 and 3 of ISSUE-159 are skill-contract defects: the README showed
`/ship` with no argument while every MANDATORY checkpoint passes
`--issue $ARGUMENTS`, and step 6 named `main` literally while the smoke
checkpoint resolves the default branch. These pins read the generated
`skills/ship/SKILL.md` — the file the agent follows — not the template.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHIP = (ROOT / "skills" / "ship" / "SKILL.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


def _frontmatter(text: str) -> str:
    return text.split("---", 2)[1]


def test_ship_declares_the_issue_argument():
    lines = [l for l in _frontmatter(SHIP).splitlines()
             if l.startswith("argument-hint:")]
    assert lines == ["argument-hint: '[ISSUE-number]'"], lines


def test_ship_stops_on_an_empty_argument_before_its_first_checkpoint():
    """Position, not presence: the stop must precede the first checkpoint,
    which is the one an empty `$ARGUMENTS` fails."""
    stop = SHIP.find("If it is\n   empty, STOP and ask the user for the issue id")
    first_checkpoint = SHIP.find("--phase checks --issue $ARGUMENTS")
    assert stop != -1, "step 0's empty-argument STOP is gone"
    assert first_checkpoint != -1
    assert stop < first_checkpoint


def test_every_ship_checkpoint_receives_the_issue_argument():
    phases = re.findall(r"--skill ship --phase (\w+) --issue \$ARGUMENTS", SHIP)
    assert phases == ["checks", "merge", "cleanup", "smoke", "registry"], phases


def test_readme_never_shows_ship_without_an_issue_id():
    bare = [l for l in README.splitlines() if re.search(r"(?:^|→ )/ship\s*$", l)]
    assert bare == [], bare


def test_ship_step_6_does_not_name_main_as_the_branch():
    assert not re.search(r"git checkout main\b", SHIP), (
        "step 6 checks out `main` literally; `_default_branch()` may resolve "
        "`master` or whatever origin/HEAD names")
    assert "git checkout <default-branch> && git pull" in SHIP
