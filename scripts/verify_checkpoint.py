#!/usr/bin/env python3
"""Verify skill phase checkpoints.

Validates that each phase of a skill pipeline produced its expected artifacts.

Exit codes:
  0 — checkpoint passed
  1 — checkpoint failed (agent should stop)
  2 — usage error
"""

from __future__ import annotations

import argparse
import json
import os
import importlib.util
import re
import shlex
import shutil
import subprocess
import sys
import unicodedata
import time
from collections.abc import Iterable
from pathlib import Path


# `mobile_e2e` is the single definition of "a Maestro flow" (ISSUE-146). Both
# this file and its sibling import it rather than re-typing the pattern; the
# path insert makes that work when a test loads this module by path, where
# `scripts/` is not already on `sys.path`. `gen_skills.py` does the same.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mobile_e2e  # noqa: E402

# ISSUE-065: the invoker's own process-start reference for the gate-handoff
# freshness check — captured at import, not computed per call, so a handoff
# artifact must postdate THIS checkpoint process to be ingested.
_GATE_PROCESS_START = time.time()


def _extract_field(text: str, field_name: str) -> str:
    """Extract a metadata field value from issue text (reused pattern from validate_issues.py)."""
    match = re.search(rf"^- {field_name}:[ \t]*(.*)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


# ISSUE-117: `_run` is the only writer of an exit code the child never chose.
# It SYNTHESISES 124 when the kit's own bound expired and 127 when the binary
# was never there — and both numbers are also codes a child may legitimately
# choose. Measured, npm 9.8.1/node v18.18.0 and npm 11.5.2/node v22.18.0 alike:
# npm forwards its test script's exit code VERBATIM, so a tap/mocha-convention
# runner reporting exactly 124 or 127 failures produces exactly these numbers.
# Reading the integer therefore cannot tell "the kit gave up" from "the runner
# counted"; reading this tag can, because only the kit writes it.
_SYNTHESISED_ATTR = "kit_synthesised"
_SYNTHESISED_TIMEOUT = "timeout"
_SYNTHESISED_BINARY_ABSENT = "binary-absent"


def _synthesised_reason(result: subprocess.CompletedProcess) -> str | None:
    """Why `_run` SYNTHESISED this result, or None if the child chose its code.

    Returns `_SYNTHESISED_TIMEOUT`, `_SYNTHESISED_BINARY_ABSENT`, or None.
    Tolerates any `CompletedProcess` — results that came back from a real child
    (and results built by tests) simply carry no tag.
    """
    return getattr(result, _SYNTHESISED_ATTR, None)


def _run(cmd: list[str], timeout: int = 30, **kwargs) -> subprocess.CompletedProcess:
    """Run a command and return the result (no exception on failure).

    The two synthesised outcomes are TAGGED (see `_synthesised_reason`) so a
    caller can tell a code the kit invented from the same number chosen by the
    child. Without the tag the only signal is the integer, and the integer is
    ambiguous (ISSUE-117).

    Args:
        cmd: Command and arguments to run.
        timeout: Maximum seconds to wait (default 30). 0 means no timeout.
    """
    # A byte the locale cannot decode becomes U+FFFD instead of an uncaught
    # UnicodeDecodeError out of the gate (a runner printing UTF-8 under a
    # euc-kr locale). Lossy only where the call used to die.
    kwargs.setdefault("errors", "replace")
    try:
        t = timeout if timeout > 0 else None
        return subprocess.run(cmd, capture_output=True, text=True, timeout=t, **kwargs)
    except subprocess.TimeoutExpired:
        prog = cmd[0] if cmd else "<unknown>"
        mock = subprocess.CompletedProcess(cmd, 124)
        mock.stdout = ""
        mock.stderr = f"{prog}: timed out after {timeout}s"
        setattr(mock, _SYNTHESISED_ATTR, _SYNTHESISED_TIMEOUT)
        return mock
    except FileNotFoundError:
        # Command binary not found (e.g. gh or git not installed)
        prog = cmd[0] if cmd else "<unknown>"
        mock = subprocess.CompletedProcess(cmd, 127)
        mock.stdout = ""
        mock.stderr = f"{prog}: command not found"
        setattr(mock, _SYNTHESISED_ATTR, _SYNTHESISED_BINARY_ABSENT)
        return mock


# The one chosen-127 case that still means "nothing ran": a POSIX shell telling
# us the command does not exist. npm runs its `test` script through `sh -c`, so
# when the script names an absent binary the shell chooses 127, npm forwards it,
# and from the kit's seam the code is child-chosen even though no test executed.
#
# Measured, by running `<shell> -c <absent-binary>` and, separately, npm with
# `script-shell=<shell>` (both agree; npm forwarded 127 in every row):
#   /bin/sh    sh: <bin>: command not found       <- rule (a)
#   /bin/bash  bash: <bin>: command not found     <- rule (a)
#   /bin/zsh   zsh:1: command not found: <bin>    <- rule (a)
#   /bin/dash  dash: 1: <bin>: not found          <- rule (b)
#   /bin/ksh   ksh: <bin>: not found              <- rule (b)
#
# Rule (b) is NOT optional, and the first version of this predicate — rule (a)
# alone — was wrong for exactly that reason: on Debian/Ubuntu `/bin/sh` IS
# dash, so on the platform most consumers and CI run, the predicate matched
# nothing and an npm project whose `test` script names an absent binary
# certified RED having executed no test at all. Measured on GitHub Actions
# ubuntu (PR #153, python 3.11 and 3.12), literal: `PASS: RED phase — the
# branch's own tests fail as expected (exit 127)`. A defence that is absent on
# the dominant platform is not a defence.
#
# Rule (b) is kept structural rather than widened to the bare substring
# "not found", which would match an ordinary `Module not found: Error: ...`
# on a runner's stderr. Measured negatives, none of which match:
#   "Module not found: Error: Can't resolve './x' in '/app/src'"
#   "Module not found" / "Error: Cannot find module 'foo'"
#   "Error: ENOENT: no such file or directory, open 'x.json'"
#   "error TS2307: Cannot find module './y'." / "Tests:  127 failed, 200 total"
# Residual over-refusal, measured and narrow: prose that happens to have the
# shell's `a: b: not found` shape, e.g. "Error: config.json: not found". Such a
# run was ALREADY refused before ISSUE-117 (which refused every 127), so this
# blocks nothing new.
_COMMAND_NOT_FOUND = "command not found"
_NOT_FOUND = "not found"
_SHELL_DIAGNOSTIC_FIELDS = 3  # `prog: [line:] cmd: not found`


def _shell_said_command_not_found(stderr: str) -> bool:
    """True when the child's stderr carries a shell's own "no such command".

    Matches a LINE that either (a) contains "command not found" — sh, bash and
    zsh — or (b) has the shell diagnostic's colon-delimited shape and ends in
    the field "not found" — dash and ksh, which omit the word "command".

    Read ONLY alongside exit 127 (see `verify_implement_red`); on its own it is
    not a refusal, because a runner that shells out to a missing helper and then
    reports its failures normally prints this too — measured, exit 1 with
    `./runner.sh: line 2: <bin>: command not found` on stderr — and that is a
    genuine RED.
    """
    for line in (stderr or "").splitlines():
        line = line.strip()
        if _COMMAND_NOT_FOUND in line:
            return True
        fields = line.split(": ")
        if len(fields) >= _SHELL_DIAGNOSTIC_FIELDS and fields[-1] == _NOT_FOUND:
            return True
    return False


# The refusal above QUOTES its evidence, and that evidence is the child's own
# stderr — untrusted input the gated party writes (review lesson 5). Echoed raw
# it let the child choose the size and the control bytes of the gate's output:
# measured on this branch, 2_000_057 B of stderr in -> 2_000_273 B of gate
# stdout out, and a payload of `\x1b[2A\x1b[2K` + a forged `PASS: RED phase`
# line reached stdout verbatim — two escape sequences that erase the real FAIL
# lines above them and redraw the opposite verdict. `repr` escapes every
# non-printable character and the newlines with it, so the quote can never
# occupy a line of its own; the cap bounds what a log consumer must store.
# Residual, stated: a consumer matching `PASS: RED phase` as a bare SUBSTRING
# (rather than anchored at a line start) is still fooled, because the forged
# text survives inside the quoted field. Truncation can also cut mid-escape,
# which is cosmetic — the result is still printable ASCII.
_ECHOED_STDERR_MAX = 200  # characters of the RENDERED quote, before the marker
_TRUNCATED = "…(truncated)"


def _quote_child_stderr(stderr: str) -> str:
    """Render untrusted child stderr for echoing: escaped, one line, bounded."""
    quoted = repr((stderr or "").strip())
    if len(quoted) > _ECHOED_STDERR_MAX:
        quoted = quoted[:_ECHOED_STDERR_MAX] + _TRUNCATED
    return quoted


def _stderr_cause(stderr: str, keep: int = 3) -> str:
    """The part of child stderr most likely to name why it stopped: from the
    last line that says `error:` on, else the last lines — at most ``keep``
    non-blank lines, each cut to 120 characters so one long line cannot push
    the others out of `_quote_child_stderr`'s bound."""
    lines = [ln.strip() for ln in (stderr or "").splitlines() if ln.strip()]
    said = [i for i, ln in enumerate(lines) if re.search(r"(?i)\berror:", ln)]
    chosen = lines[said[-1]:said[-1] + keep] if said else lines[-keep:]
    return "\n".join(ln[:120] for ln in chosen)


_DEFAULT_TEST_TIMEOUT = 600  # seconds — default for test-phase subprocess runs


def _test_timeout() -> int:
    """Resolve the test-phase timeout at call time.

    Reads KIT_CHECKPOINT_TEST_TIMEOUT (seconds). A valid positive integer
    overrides the default; unset, non-numeric, or non-positive values fall
    back to _DEFAULT_TEST_TIMEOUT.
    """
    # keep in sync with verify_gates.py::_test_timeout
    raw = os.environ.get("KIT_CHECKPOINT_TEST_TIMEOUT", "")
    try:
        value = int(raw)
    except ValueError:
        return _DEFAULT_TEST_TIMEOUT
    return value if value > 0 else _DEFAULT_TEST_TIMEOUT


def _run_with_retry(cmd: list[str], max_retries: int = 2, delay: float = 1.0, **kwargs) -> subprocess.CompletedProcess:
    """Run a command with retry logic for transient network failures.

    Retries on non-zero exit codes up to max_retries times with a delay between attempts.
    Useful for network-dependent commands like `gh`.
    """
    result = _run(cmd, **kwargs)
    attempt = 1
    while result.returncode != 0 and attempt < max_retries:
        time.sleep(delay)
        result = _run(cmd, **kwargs)
        attempt += 1
    return result


def _repo_root() -> Path:
    """Resolve the main repository root, even from inside a worktree.

    Uses `bash scripts/worktree.sh root` if available,
    falls back to git rev-parse with commondir detection.
    """
    # Try worktree.sh first (handles all edge cases)
    wt_script = Path("scripts/worktree.sh")
    if wt_script.exists():
        result = _run(["bash", str(wt_script), "root"])
        if result.returncode == 0 and result.stdout.strip():
            return Path(result.stdout.strip())

    # Fallback: git-based detection
    result = _run(["git", "rev-parse", "--git-dir"])
    if result.returncode != 0:
        return Path.cwd()

    git_dir = Path(result.stdout.strip())
    commondir = git_dir / "commondir"
    if commondir.exists():
        # Inside a worktree — follow commondir link to main repo
        cd = commondir.read_text().strip()
        if not Path(cd).is_absolute():
            cd = str(git_dir / cd)
        return Path(cd).resolve().parent

    result = _run(["git", "rev-parse", "--show-toplevel"])
    if result.returncode == 0:
        return Path(result.stdout.strip())

    return Path.cwd()


def _default_branch() -> str:
    """Detect the default branch name (main, master, etc.)."""
    result = _run(["git", "symbolic-ref", "refs/remotes/origin/HEAD"])
    if result.returncode == 0:
        # refs/remotes/origin/main → main
        return result.stdout.strip().rsplit("/", 1)[-1]

    # Fallback: try common names
    for name in ("main", "master"):
        check = _run(["git", "rev-parse", "--verify", f"refs/heads/{name}"])
        if check.returncode == 0:
            return name

    return "main"


def _find_issue_block(issue_id: str) -> str | None:
    """Read issues.md (from repo root) and return the text block for the given issue."""
    root = _repo_root()
    issues_md = root / "issues.md"
    if not issues_md.exists():
        print(f"FAIL: issues.md not found (looked at {issues_md})")
        return None

    text = issues_md.read_text(encoding="utf-8")
    # Match from ### ISSUE-NNN: to the next ### or end-of-string
    pattern = rf"(?:^### {re.escape(issue_id)}:[^\n]*)(?:\n(?!### ).*)*"
    match = re.search(pattern, text, re.MULTILINE)
    if not match:
        print(f"FAIL: {issue_id} not found in issues.md")
        return None

    return match.group(0)


# Shared worktree slug boundary pattern:
# slug must be followed by -, /, end-of-string, or end-of-line
_SLUG_BOUNDARY = r"(?:-|/|$)"


def _worktree_lookup(issue_id: str) -> tuple[str | None, str | None]:
    """`(path, None)` for the issue's worktree (path None when there is none),
    or `(None, reason)` when `git worktree list` failed. Prints nothing."""
    result = _run(["git", "worktree", "list", "--porcelain"])
    if result.returncode != 0:
        return None, result.stderr.strip() or f"exit {result.returncode}"

    slug = issue_id.lower()
    wt_pattern = re.compile(
        rf"{re.escape(slug)}{_SLUG_BOUNDARY}", re.IGNORECASE
    )

    # ISSUE-162 item 2: git lists worktrees by NAME, not creation order, so a
    # Spec-Required issue's `issue-ISSUE-NNN-spec` worktree came first
    # whenever the implementation slug sorted after "spec" (measured:
    # `-tighten-x` lost to `-spec` in both creation orders).
    # - The implementation worktree wins, for every phase; a -spec one is used
    #   when it is the only one. The one layout this gets wrong is reviewing
    #   the SPEC PR while the implementation worktree already exists, which
    #   /spec's own instruction (spec review "before `/implement` runs")
    #   places outside the documented flow. The issue's `Branch:` field cannot
    #   decide it: /implement fills that field only when empty, so a spec-phase
    #   value outlives the spec phase (PR #199 review rounds 1-3).
    # - A worktree git marks `prunable` (its directory is gone) is no
    #   candidate.
    matches: list[str] = []
    current = None
    for line in result.stdout.splitlines():
        if line.startswith("worktree "):
            path = line.split(" ", 1)[1]
            current = path if wt_pattern.search(path) else None
            if current is not None:
                matches.append(current)
        elif current is not None and line.startswith("prunable"):
            matches.remove(current)
            current = None
    if not matches:
        return None, None
    spec_name = re.compile(rf"{re.escape(slug)}-spec$", re.IGNORECASE)
    for wt_path in matches:
        if not spec_name.search(wt_path.rstrip("/").rsplit("/", 1)[-1]):
            return wt_path, None
    return matches[0], None


def _find_worktree_path(issue_id: str) -> str | None:
    """Find the worktree path for an issue using word-boundary matching."""
    path, error = _worktree_lookup(issue_id)
    if error is not None:
        print(f"FAIL: git worktree list failed: {error}")
        return None
    return path


def _this_repo_url() -> str | None:
    """`https://host/owner/name` of the repository `gh` works on, lowercased,
    or None when `gh` cannot say."""
    result = _run_with_retry(["gh", "repo", "view", "--json", "url"])
    if result.returncode != 0:
        return None
    try:
        url = json.loads(result.stdout).get("url")
    except (ValueError, TypeError, AttributeError):
        return None
    return registry_url(url) if isinstance(url, str) and url else None


def registry_url(url: str) -> str:
    """A repository URL as the foreign-URL check compares it: lowercased,
    no scheme, no `www.`, no trailing `/` or `.git`."""
    import registry_regression
    return registry_regression.repo_key(url)


def _extract_pr_number(issue_id: str, pr: str | None = None) -> str | None:
    """The PR number this gate checks, from `registry_regression.pr_refs` —
    the one reader `registry_reconcile` uses too (ISSUE-199).

    Always a number, asked of THIS repository: a field naming a pull URL in
    another repository FAILs, since the gate would otherwise check whatever
    PR carries that number here. A field that names several PRs does not
    say which one this run is shipping, so the caller says it with `--pr`
    (which must be one of them); without it the gate FAILs rather than
    guess (PR #254 review: guessing by position checked a spec PR, guessing
    by head could not tell which of two implementation PRs `/ship` merges)."""
    block = _find_issue_block(issue_id)
    if block is None:
        return None

    pr_field = _extract_field(block, "PR")
    if not pr_field:
        print(f"FAIL: {issue_id} has no PR field in issues.md")
        return None

    import registry_regression
    refs = registry_regression.pr_refs(pr_field)
    if not refs:
        print(f"FAIL: cannot parse PR number from: {pr_field}")
        return None
    if any(repo for _n, repo in refs):
        here = _this_repo_url()
        if here is None:
            print(f"FAIL: {issue_id}'s PR field names a pull URL and this repository "
                  f"cannot be read (`gh repo view --json url` failed), so the URL "
                  f"cannot be checked — fix `gh auth status`")
            return None
        foreign = [f"{repo}/pull/{n}" for n, repo in refs
                   if repo and registry_regression.repo_key(repo) != registry_regression.repo_key(here)]
        if foreign:
            print(f"FAIL: {issue_id}'s PR field names {', '.join(foreign)}, not this "
                  f"repository ({here})")
            return None
    numbers = [n for n, _repo in refs]
    if pr is not None:
        wanted = str(pr).lstrip("#")
        if wanted not in numbers:
            print(f"FAIL: --pr {pr} is not one of the PRs {issue_id}'s PR field "
                  f"records ({', '.join('#' + n for n in numbers)})")
            return None
        return wanted
    if len(numbers) == 1:
        return numbers[0]
    print(f"FAIL: {issue_id}'s PR field names {', '.join('#' + n for n in numbers)}; "
          f"pass --pr N to say which one this checkpoint is about")
    return None


_FIGMA_URL_PATTERN = re.compile(
    r"https?://[^\s\]\)>,]*figma\.com/(?:design|file)/[^\s\]\)>,]+"
)


def _find_figma_urls(issue_id: str) -> list[str]:
    """Extract Figma URLs from anywhere in the issue block.

    Scans the entire issue block (title, Goal, Scope, AC, Implementation Notes,
    and any other subsection). Previously restricted to Implementation Notes only,
    which caused the figma checkpoint to auto-pass when URLs were placed elsewhere —
    a silent false negative that let implementations drift to non-Figma sources.
    """
    block = _find_issue_block(issue_id)
    if not block:
        return []
    return _FIGMA_URL_PATTERN.findall(block)


# ── Implement skill verifiers ────────────────────────────────────────


def verify_implement_figma(issue_id: str, **_) -> bool:
    """If the issue has Figma URLs, verify design data was fetched.

    Auto-passes when no Figma URLs are found in Implementation Notes.
    Only requires figma-export/design_data.json — does NOT require
    prototype/screens/ (that's /figma2proto's job for greenfield projects).
    """
    urls = _find_figma_urls(issue_id)
    if not urls:
        print(f"PASS: {issue_id} has no Figma URLs — figma checkpoint skipped")
        return True

    # FIGMA_TOKEN is required when Figma URLs are present
    if not os.environ.get("FIGMA_TOKEN"):
        print(f"FAIL: {issue_id} has {len(urls)} Figma URL(s) but FIGMA_TOKEN is not set")
        print(f"  FIGMA_TOKEN is REQUIRED for issues with Figma URLs.")
        print(f"  Set it with: export FIGMA_TOKEN=figd_...")
        print(f"  Then run: python3 scripts/figma_fetch.py {' '.join(urls)}")
        return False

    root = _repo_root()

    # Check design_data.json was fetched
    data_file = root / "figma-export" / "design_data.json"
    if not data_file.exists():
        print(f"FAIL: {issue_id} has {len(urls)} Figma URL(s) but figma-export/design_data.json not found")
        print(f"  Step 2a was NOT executed. You MUST run figma_fetch.py before proceeding.")
        print(f"  Run: python3 scripts/figma_fetch.py {' '.join(urls)}")
        return False

    # Verify the JSON has a summary section with actual data
    try:
        data = json.loads(data_file.read_text(encoding="utf-8"))
        summary = data.get("summary", {})
        if not summary.get("colors") and not summary.get("text_styles"):
            print(f"FAIL: design_data.json exists but summary has no colors or text styles")
            print(f"  The Figma fetch may have returned empty data — check the URLs")
            return False
    except (json.JSONDecodeError, OSError) as e:
        print(f"FAIL: cannot read design_data.json: {e}")
        return False

    # Verify prototype files were generated (upsert) — platform-aware
    platform = data.get("platform", "web")
    platform_config = data.get("platform_config", {})
    proto_base = platform_config.get("prototype_dir", "prototype")
    proto_dir = root / proto_base

    # Determine screen dir and file pattern based on platform
    if platform == "mobile":
        screen_dir = proto_dir / "src" / "screens"
        screen_glob = "*.tsx"
    else:
        screen_dir = proto_dir / "screens"
        screen_glob = "*.html"

    if not screen_dir.is_dir() or not list(screen_dir.glob(screen_glob)):
        print(f"FAIL: design_data.json exists but no screen files in {screen_dir.relative_to(root)}/")
        print(f"  Expected {screen_glob} files from figma-converter agent (platform: {platform})")
        return False

    # Verify render PNGs exist (figma-converter needs them)
    renders_dir = root / "figma-export" / "renders"
    if renders_dir.is_dir():
        render_files = list(renders_dir.glob("*.png"))
        if not render_files:
            print("FAIL: figma-export/renders/ exists but contains no PNG files")
            print("  Frame renders are required for figma-converter. Re-run figma_fetch.py.")
            return False
    else:
        print("FAIL: figma-export/renders/ directory not found")
        print("  Frame renders are required for figma-converter. Re-run figma_fetch.py.")
        return False

    # Verify prototype HTML is not a placeholder
    for screen_file in screen_dir.glob(screen_glob):
        content = screen_file.read_text(encoding="utf-8", errors="replace")
        if len(content) < 1024 or "placeholder" in content.lower():
            print(f"FAIL: {screen_file.name} is a placeholder ({len(content)} bytes)")
            print(f"  figma-converter must generate complete HTML, not a stub.")
            print(f"  Re-run figma-converter with the step-by-step prompt from implement skill step 2a.")
            return False

    # Verify @media queries exist when multiple frames are present
    frame_count = summary.get("frame_count", 1)
    if frame_count > 1:
        for screen_file in screen_dir.glob(screen_glob):
            content = screen_file.read_text(encoding="utf-8", errors="replace")
            if "@media" not in content:
                print(f"FAIL: {screen_file.name} has no @media queries but {frame_count} Figma frames exist")
                print(f"  Prototype must include responsive @media blocks for each viewport.")
                return False

    # Verify assets were exported if any were detected
    asset_count = summary.get("asset_count", 0)
    assets_dir = root / "figma-export" / "assets"
    actual_assets = list(assets_dir.glob("*.*")) if assets_dir.is_dir() else []
    if asset_count > 0 and not actual_assets:
        print(f"FAIL: design_data.json reports {asset_count} asset(s) but figma-export/assets/ is empty")
        print(f"  Asset download may have failed — check network and FIGMA_TOKEN permissions")
        return False

    # Prototype screenshot QA: compare prototype HTML against render PNGs
    renders_list = list((root / "figma-export" / "renders").glob("*.png")) if (root / "figma-export" / "renders").is_dir() else []
    screen_files = list(screen_dir.glob(screen_glob))
    if renders_list and screen_files:
        visual_diff_script = Path(__file__).resolve().parent / "verify_visual_diff.py"
        if visual_diff_script.exists():
            proto_path = str(screen_files[0].resolve())
            result = _run(
                ["python3", str(visual_diff_script),
                 "--project-path", str(root),
                 "--prototype", proto_path,
                 "--threshold", "15"],
                timeout=120,
            )
            if result.stdout:
                for line in result.stdout.strip().splitlines():
                    print(f"  {line}")
            if result.returncode != 0:
                print(f"WARN: Prototype visual diff exceeds 15% — prototype may not match Figma renders")
                print(f"  This is a warning, not blocking. Developer should verify visually.")
                # Warning only — don't block, since cross-renderer diff can be high

    color_count = len(summary.get("colors", []))
    style_count = len(summary.get("text_styles", []))
    frame_count = summary.get("frame_count", 0)
    screen_count = len(list(screen_dir.glob(screen_glob)))
    print(f"PASS: {issue_id} — Figma prototype upserted (platform={platform}, {frame_count} frame(s), {screen_count} screen(s), {color_count} colors, {style_count} text styles, {len(actual_assets)} asset(s))")
    return True



_PRD_SECTION = None


def _prd_section_module():
    """The `prd_section` module, loaded once by path.

    Three things this replaces, all found by the second review:

    * TWO byte-identical copies of this loader, in this file and in
      `verify_checkpoint.py`. Eliminating two regex copies produced two loader
      copies, which is the duplication this change was written to stop.
    * A guard that could NOT FIRE. `_section_ref_problem` checked
      `script.is_file()` and returned a graceful "prd_section.py is missing",
      but `validate_errors` reaches `_is_section_ref` first, which called
      `exec_module` with no guard — so the real behaviour with the file absent
      was an uncaught `FileNotFoundError` traceback and exit 1, which
      `checkpoint.sh` reads as FAIL. Dead code and guards that cannot fire are
      forbidden here, and the graceful path was the dead one.
    * Re-execution on every call. The module was not cached, so each call
      re-ran it: measured 119 us/call against 0.13 us for a direct call. Not
      hot-path at this repository's scale (~20 ms over 138 issues), which is
      why it is recorded as cleanliness rather than performance.

    Raises `FileNotFoundError` with the path, for callers to turn into a
    verdict. There is deliberately NO explicit `is_file()` check in front
    of `exec_module`: mutation showed it to be redundant — the loader
    already raises `FileNotFoundError` naming the path, the caller already
    catches it, and the only thing the check changed was the message's
    wording. A branch whose removal no test can see is the dead-guard class
    this repository forbids, and ISSUE-132's first fix had the GRACEFUL
    path dead for exactly the same reason, one layer up.
    """
    global _PRD_SECTION
    if _PRD_SECTION is None:
        script = Path(__file__).resolve().parent / "prd_section.py"
        spec = importlib.util.spec_from_file_location("_prd_section", script)
        if spec is None or spec.loader is None:  # pragma: no cover
            raise FileNotFoundError(f"cannot load {script}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _PRD_SECTION = module
    return _PRD_SECTION


def _is_section_ref(part: str) -> bool:
    """Delegate to `prd_section.py` — see `is_section_ref` there.

    Loaded by path rather than imported by name because these scripts are run
    standalone (`python3 scripts/<name>.py`) and `scripts/` is not a package;
    the path is the same one this module already uses to RUN the oracle, so a
    layout where the import works and the run does not cannot arise.
    """
    return _prd_section_module().is_section_ref(part)


def verify_implement_prd_refs(issue_id: str, **_) -> bool:
    """Every section-style `PRD-Ref` on this issue resolves to one section.

    Auto-passes when the issue cites no section-style ref, which is every issue
    in this repository today (0 of its `PRD-Ref` fields section-style, measured) —
    the gate exists for the projects the kit is used ON.

    Blocking, unlike the advisory gates around it, because of what step 2b does
    with the result: it pastes the cited section into the developer's context
    and labels it AUTHORITATIVE. A ref that cannot be resolved has nothing to
    put there, and the failure mode without this gate is not an error — it is
    the developer working from a paraphrase of a derived document while the
    issue claims the PRD was consulted. That is the drift ISSUE-132 exists to
    stop, so letting it through advisory would defeat the feature.
    """
    block = _find_issue_block(issue_id)
    if block is None:
        # FAIL, not PASS. `_find_issue_block` returns None for "issues.md is
        # missing" and "this id is not in it" alike, and it has already printed
        # its own FAIL line — so returning True printed `FAIL:` and `PASS:`
        # together and exited 0. Every other consumer of this helper returns
        # False here. The stated boundary is "cites no section-style ref";
        # "could not compute the subject at all" is a different thing, and a
        # gate whose subject it could not read has not checked anything.
        print(f"FAIL: {issue_id} — cannot read a PRD-Ref, so the cited "
              f"sections cannot be proved quotable")
        return False

    match = re.search(r"^- PRD-Ref:\s*(.*)$", block, re.M)
    if match is None:
        # An issue with no PRD-Ref FIELD cites nothing, which is a real and
        # ordinary state (the field is only warned about elsewhere). Distinct
        # from the block being unreadable above.
        print(f"PASS: {issue_id} has no PRD-Ref field")
        return True
    prd_ref = match.group(1).strip()
    refs = [part.strip() for part in prd_ref.split(",")
            if _is_section_ref(part)]
    if not refs:
        print(f"PASS: {issue_id} cites no section-style PRD-Ref")
        return True

    script = Path(__file__).resolve().parent / "prd_section.py"
    failures = []
    for ref in refs:
        result = _run([sys.executable, str(script), ref],
                      cwd=str(_repo_root()), timeout=30)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip().splitlines()
            failures.append(f"{ref} — {detail[0] if detail else 'unresolved'}")
        else:
            print(f"  resolved: {ref}")

    if failures:
        print(f"FAIL: {issue_id} cites {len(failures)} PRD section(s) that "
              f"cannot be quoted:")
        for failure in failures:
            print(f"  - {failure}")
        print("  Fix the ref in issues.md, or the heading in the PRD. The "
              "section is pasted into the developer's context as "
              "authoritative, so an unresolvable ref cannot be waved through.")
        return False

    print(f"PASS: all {len(refs)} section-style PRD-Ref(s) resolve")
    return True


_REFERENCE_PATHS = None


def _reference_paths_module():
    """Imported from `reference_paths.py`, never re-typed — see
    `_prd_section_module` for the reason and for what re-typing cost last
    time."""
    global _REFERENCE_PATHS
    if _REFERENCE_PATHS is None:
        script = Path(__file__).resolve().parent / "reference_paths.py"
        spec = importlib.util.spec_from_file_location("_reference_paths",
                                                      script)
        if spec is None or spec.loader is None:  # pragma: no cover
            raise FileNotFoundError(f"cannot load {script}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _REFERENCE_PATHS = module
    return _REFERENCE_PATHS


def verify_implement_references(issue_id: str, **_) -> bool:
    """Every `References:` entry on this issue resolves to a contained file.

    Auto-passes when the issue cites none, which is every issue in this
    repository today — the gate exists for the projects the kit is used ON.

    Blocking, like `prd-refs` and for the same reason: `/implement` pastes these
    files into the developer's context as the design the implementation must
    match, and `/review` hands them to `ui-reviewer` to judge conformance
    against. An entry that cannot be resolved has nothing to put there, and the
    failure mode without this gate is not an error — it is a developer working
    from no reference while the issue says one was supplied.

    FAILS when the issue cannot be read. `_find_issue_block` returns None for
    "issues.md is missing" and "this id is not in it" alike and has already
    printed its own FAIL line; returning True there printed `FAIL:` and `PASS:`
    together and exited 0 in ISSUE-132's first version. "Cites no reference" and
    "could not compute the subject" are different things.
    """
    block = _find_issue_block(issue_id)
    if block is None:
        print(f"FAIL: {issue_id} — cannot read a References field, so the "
              f"cited design files cannot be proved readable")
        return False

    match = re.search(r"^- References:\s*(.*)$", block, re.M)
    if match is None:
        print(f"PASS: {issue_id} has no References field")
        return True

    module = _reference_paths_module()
    value = match.group(1).strip()
    if not module.entries(value):
        print(f"PASS: {issue_id} cites no design references")
        return True

    matches, problems = module.resolve_all(value, _repo_root())
    if problems:
        print(f"FAIL: {issue_id} cites {len(problems)} design reference(s) "
              f"that cannot be read:")
        for problem in problems:
            print(f"  - {_quote_child_stderr(problem)}")
        print("  Fix the path in issues.md, or add the file. The references "
              "are pasted into the developer's context as the design to match, "
              "so one that does not resolve cannot be waved through.")
        return False

    print(f"PASS: {len(matches)} design reference(s) resolve")
    for path in matches:
        print(f"  resolved: {path}")
    return True


_TEST_PLAN_REL = Path("docs") / "test_plan.md"

_RISK_MATRIX_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})\s.*\bRisk\s+Matrix\b",
                                     re.IGNORECASE)
_ANY_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})\s")
_SETEXT_RE = re.compile(r"^ {0,3}(=+|-+)\s*$")
_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_TABLE_SEPARATOR_RE = re.compile(r"^\|?(?:\s*:?-+:?\s*\|)+\s*:?-*:?\s*$")


def _unfenced_lines(content: str):
    """`(index, line)` for every line that renders as text: outside code
    fences and HTML comments.

    CommonMark fences close only on the SAME character, at least as long as
    they opened, and a backtick fence's info string has no backtick (so
    ```` ```x``` ```` is inline code, not a fence) — PR #198 review rounds 2-3.
    `index` counts source lines EXCEPT comment lines: a comment does not
    render, so it must not split the table around it (round 6), while a fence
    line still leaves a gap and ends a table.
    """
    hidden = 0
    lines = content.splitlines()
    for i, (line, kind) in enumerate(zip(lines, _line_kinds(lines))):
        if kind == "comment":
            hidden += 1
        elif kind == "text":
            yield i - hidden, line


def _line_kinds(lines):
    """`"text"`, `"fence"` (a fence line or a line inside one) or
    `"comment"` for each of `lines` — the one CommonMark fence and comment
    state machine, shared by `_unfenced_lines` and `_template_table_spans`
    (PR #204 review round 2: a second, looser copy flipped on ```` ```x``` ````,
    a shorter or info-string closer, and inverted the comment state)."""
    fence: str | None = None
    comment = False
    for line in lines:
        if comment:
            if "-->" in line:
                comment = False
            yield "comment"
            continue
        m = _FENCE_RE.match(line)
        if fence is None:
            if m and not (m.group(1)[0] == "`" and "`" in line[m.end():]):
                fence = m.group(1)
                yield "fence"
                continue
            stripped = line.strip()
            if stripped.startswith("<!--") and _indent(line) < 4:
                # `<!-->` and `<!--->` are complete (CommonMark 0.31).
                comment = not (stripped.startswith(("<!-->", "<!--->"))
                               or "-->" in stripped[4:])
                yield "comment"
                continue
            yield "text"
        else:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) \
                    and not line.strip()[len(m.group(1)):].strip():
                fence = None
            yield "fence"


def _indent(line: str) -> int:
    """Leading indentation in columns, a tab advancing to the next multiple
    of 4 as in CommonMark (review round 6: `\t| … |` is a code block)."""
    width = 0
    for ch in line:
        if ch == " ":
            width += 1
        elif ch == "\t":
            width += 4 - width % 4
        else:
            break
    return width


def _risk_matrix_tables(content: str) -> list[tuple[str, list[str]]] | None:
    """Every table in the `Risk Matrix` section; see `_risk_matrix_section`."""
    found = _risk_matrix_section(content)
    return None if found is None else found[1]


def _fallback_rows(content: str, section) -> list[str]:
    """0.12.0's count, for a section whose tables have no usable risk column
    (Korean or `Score` headers): inside the section when its heading is
    exactly `Risk Matrix`, over the whole document otherwise — exactly the
    plans 0.12.0 passed, so no plan starts failing and none passes that
    0.12.0 failed (review rounds 7-8, owner decision 2026-12-30)."""
    heading, _, start, level = section
    if not _is_exact_matrix_heading(heading):
        return _legacy_risk_rows(content)
    lines = list(_unfenced_lines(content.lstrip("\ufeff")))
    text = "\n".join(line for _, line in _section_lines(lines, start, level))
    return _legacy_risk_rows(text)


def _matrix_headings(lines) -> list[tuple[int, int, bool, str]]:
    """`(line number, level, is exactly "Risk Matrix", text)` of every ATX or
    setext heading whose text mentions the Risk Matrix, in document order."""
    headings = [(n, len(m.group(1)), _is_exact_matrix_heading(line),
                 line.strip())
                for n, (_, line) in enumerate(lines)
                if (m := _RISK_MATRIX_HEADING_RE.match(line))]
    # Setext: `Risk Matrix` over `===` (level 1) or `---` (level 2) — review
    # round 5: 0.12.0 passed such a plan, so not recognising it blocks work.
    for n in range(1, len(lines)):
        (i_text, text), (i_line, line) = lines[n - 1], lines[n]
        setext = _SETEXT_RE.match(line)
        if setext and i_line == i_text + 1 and _is_paragraph_line(text) \
                and re.search(r"\bRisk\s+Matrix\b", text, re.IGNORECASE):
            headings.append((n, 1 if setext.group(1)[0] == "=" else 2,
                             _plain(text).lower() == "risk matrix",
                             text.strip()))
    headings.sort()
    return headings


def _risk_matrix_section(content: str
                         ) -> tuple[str, list[tuple[str, list[str]]], int, int] | None:
    """`(heading text, tables, start, level)` of the `Risk Matrix` section,
    each table as `(header, data rows)`; `start`/`level` locate the section
    in `_unfenced_lines`.

    None when the document has no such heading. ISSUE-141/161: the parser this
    replaces matched a five-cell shape across LINE BREAKS anywhere in the file
    (so pipes in an unrelated table passed an empty matrix) and dropped every
    row containing `Flow` (so a filled matrix of "… Flow" rows failed).

    - The heading is any level whose text contains `Risk Matrix` (numbered or
      emphasised headings included). The section ends at the next heading of
      the same or a higher level; lines inside code fences are not headings
      and not rows.
    - A table is a run of consecutive `|` lines (indented rows, as
      `agents/qa-designer.md`'s example writes them, included). Every table in
      the section whose header has a `Risk` cell counts: a matrix split under
      `### Web` / `### Mobile` is one matrix (PR #198 review round 2), and a
      legend beside an empty matrix is not (round 3).
    - A table's first row is its header. A separator row is recognised by its
      shape and skipped; a table without one is accepted.
    - Any column count is accepted, provided one header cell is `Risk`. A data
      row counts if any cell has text. Several headings may mention the
      matrix; the first whose section holds a risk table is used.
    """
    lines = list(_unfenced_lines(content.lstrip("\ufeff")))  # round 4: BOM
    headings = _matrix_headings(lines)
    if not headings:
        return None
    # The heading that IS "Risk Matrix" decides, even when its section is
    # empty: a later "Appendix: Risk Matrix example" must not fill it (round
    # 4). Only when no heading is exactly that do headings that merely mention
    # it compete, and then the first holding a risk table wins (round 3).
    # (Owner decision, 2026-12-30: exact wins; a wrong pick fails CLOSED with
    # the heading named, rather than passing on an appendix example.)
    exact = [h for h in headings if h[2]]
    if exact:
        n, level, _, text = exact[0]
        return text, _risk_tables_in_section(lines, n + 1, level), n + 1, level
    for n, level, _, text in headings:
        found = _risk_tables_in_section(lines, n + 1, level)
        if found:
            return text, found, n + 1, level
    n, level, _, text = headings[0]
    return text, [], n + 1, level


# 0.12.0's count, kept ONLY for a plan with no recognisable `Risk Matrix`
# heading (owner decision, 2026-12-30): a plan 0.12.0 passed — one written in
# another language, say — must not start failing; it gets a WARN instead.
_LEGACY_RISK_ROW_RE = re.compile(r"^\|[^|]+\|[^|]+\|[^|]+\|[^|]+\|[^|]+\|",
                                 re.MULTILINE)


def _legacy_risk_rows(content: str) -> list[str]:
    """0.12.0's count, minus the rows of the template's own NON-risk tables
    (Test Cases, Load, Dependency Failure, Gate Overrides). ISSUE-163: those
    tables come pre-filled or are filled for other reasons, so an unfilled
    matrix passed on Gate Overrides' six rows. A table is dropped by its
    header (ISSUE-163) or as the first table directly under a template
    heading at that table's width with no risk-named cell (ISSUE-164); see `_template_table_spans`.
    Every other five-cell row counts, including one that 0.12.0's cross-line
    match swallowed. Pinned by `TestIssue163` and `TestIssue164`."""
    # Cut the excluded tables out and match each remaining piece on its own
    # (PR #200 review round 2): dropping whole-text matches lost a real row
    # that a match starting in an excluded table had swallowed. The property
    # kept is that every counted row starts OUTSIDE the template's tables.
    # A real five-cell row that 0.12.0's cross-line match swallowed is now
    # counted — 0.12.0's miss, not a new pass on nothing.
    pieces, pos = [], 0
    for a, b in _template_table_spans(content):
        pieces.append(content[pos:a])
        pos = b
    pieces.append(content[pos:])
    return [r for piece in pieces for r in _LEGACY_RISK_ROW_RE.findall(piece)
            if "Flow" not in r and "---" not in r and r.strip("| \n-")]


def _table_key(header: str) -> tuple[str, ...]:
    return tuple(_plain(c).lower() for c in _cells(header))


#: The tables `templates/test_plan.md` ships besides its Risk Matrix: the
#: heading each sits under, and its header (`_table_key` form). A CONSTANT,
#: not read from the template at run time (ISSUE-164): editing the template
#: must not silently change what this gate excludes, and a layout without
#: `templates/` must not silently turn the exclusion off. A test pins this
#: against the template, so a template change fails that test instead.
_TEMPLATE_NON_RISK_TABLES: dict[str, tuple[str, ...]] = {
    "test cases": ("id", "platform", "precondition", "action",
                   "expected result", "type"),
    "load & performance": ("endpoint", "expected rps", "latency p95", "tool"),
    "dependency failure scenarios": ("dependency", "failure mode",
                                     "expected behavior"),
    "gate overrides": ("gate", "enabled", "blocking", "notes"),
}

_THEMATIC_BREAK_RE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_ATX_TEXT_RE = re.compile(r"^ {0,3}#{1,6}[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")


def _template_table_spans(content: str) -> list[tuple[int, int]]:
    """Character ranges of the tables in `content` that are the template's
    non-risk tables — by header, or as the FIRST table directly under (blank
    lines only between) a template heading, when it has that template
    table's cell count, that count is under five, and it has no risk-named
    cell (`_TEMPLATE_NON_RISK_TABLES`; PR #203
    review: anything wider dropped real risk rows) — each ending at its first line that is not a
    separator or a row of the header's cell count. `_legacy_risk_rows` cuts
    them out before 0.12.0's pattern runs. Lines split on `\n` only, as the
    pattern's `^` does, so CRLF offsets stay aligned (PR #200 review round 1)."""
    excluded = set(_TEMPLATE_NON_RISK_TABLES.values())
    headings = set(_TEMPLATE_NON_RISK_TABLES)
    spans: list[tuple[int, int]] = []
    pos = 0
    start = None
    # The template heading whose first table may come next: set by an ATX or
    # setext heading, cleared by any other non-blank line that is not an HTML
    # comment — so prose, a fence line or another table all end it. A heading
    # inside a fence needs no tracking: only a table of the template table's
    # width is taken, and a fenced example of THAT is the template's own shape.
    under = ""
    prev = ""
    para = 0  # consecutive paragraph lines ending at `prev` (ISSUE-167)
    lines = content.split("\n") + [""]
    bares = [l.rstrip("\r").lstrip("\ufeff") for l in lines]
    kinds = list(_line_kinds(bares))
    # A comment that never closes hides nothing here: 0.12.0's pattern still
    # reads the lines AFTER its opener, so they are text (#204 review round
    # 3). The opener itself, and closed comments before it, stay comments
    # and so stay transparent (ISSUE-167).
    opened = None
    for i, (b, k) in enumerate(zip(bares, kinds)):
        if k != "comment":
            opened = None
            continue
        stripped = b.strip()
        if opened is None:
            opened = i
            if stripped.startswith(("<!-->", "<!--->")) or "-->" in stripped[4:]:
                opened = None
        elif "-->" in b:
            opened = None
    if opened is not None:
        kinds[opened + 1:] = ["text"] * (len(kinds) - opened - 1)
    for line, kind in zip(lines, kinds):
        end = pos + len(line) + 1
        comment = kind == "comment"
        # `raw_row`: a table line anywhere, comments included — the exact
        # template header (ISSUE-163) is excluded even inside a comment, since
        # 0.12.0's pattern counts commented rows too (#204 review round 3).
        # `is_row`: a rendered table line, the only kind a heading can take
        # or that ends a heading (round 2).
        raw_row = line.strip().startswith("|") and _indent(line) < 4
        is_row = raw_row and not comment
        # `rstrip("\r")`: with CRLF a closing `###` would sit before `\r` and
        # land in the text (#203 review round 2). `lstrip("\ufeff")`: a BOM
        # before a line-1 heading (ISSUE-166); offsets are unaffected.
        bare = line.rstrip("\r").lstrip("\ufeff")
        # An HTML comment (one line or several) between a heading and its
        # table does not separate them, and a heading inside a comment or a
        # fence is no heading (ISSUE-166). A comment opener in a fence is code.
        heading = _ATX_TEXT_RE.match(bare) if kind == "text" else None
        if heading:  # a CRLF `\r` is stripped by `_plain`
            under = _plain(heading.group(1)).lower()
        elif kind == "text" and _SETEXT_RE.match(bare) and para == 1:
            # setext: a ONE-line paragraph above is the heading text; a
            # longer paragraph's last line is not the heading (round 3). The
            # length is counted by line KIND, so a fence or comment closer, an
            # underline or a thematic break above starts no paragraph
            # (ISSUE-167).
            under = _plain(prev).lower()
        elif bare.strip() and not is_row and (
                not comment or bare.split("-->", 1)[-1].strip()
                and "-->" in bare):
            # Text after a comment's `-->` renders: it ends the heading (round 3).
            under = ""
        # A `===`/`--` line underlines only a paragraph directly above it;
        # after anything else it is paragraph text itself (#206 review), and
        # a `---`/`***` there is a thematic break.
        underline = para >= 1 and _SETEXT_RE.match(bare)
        para = (para + 1 if kind == "text" and not heading and not underline
                and _is_paragraph_line(bare)
                and not _THEMATIC_BREAK_RE.match(bare) else 0)
        prev = bare
        if start is not None:
            # The excluded table ends at the first line that is not a row of
            # ITS shape — a separator or a row with the header's cell count —
            # so a risk row pasted directly below it is not swallowed (round 2).
            stripped = line.strip()
            own = raw_row and (_TABLE_SEPARATOR_RE.match(stripped)
                              or len(_cells(stripped)) == width)
            if not own:
                spans.append((start, pos))
                start = None
        if start is None and raw_row:
            key = _table_key(line.strip())
            # By its header, or — for a table whose header was translated or
            # edited — by the template heading it sits under (ISSUE-164).
            # By heading only at the template table's own width, and only
            # when that width is under five: a table five or more wide can be
            # a matrix (a translated one, or one with an extra column), so it
            # keeps 0.12.0's count (#203 review rounds 2-3). Test Cases (six
            # wide) is therefore excluded by its exact header only.
            if key in excluded or (
                    under in headings
                    and len(key) == len(_TEMPLATE_NON_RISK_TABLES[under]) < 5
                    and not _risk_columns(line.strip())):
                start, width = pos, len(key)
        if is_row:
            under = ""
        pos = end
    return spans


_NOT_PARAGRAPH_RE = re.compile(r"^ {0,3}(?:[-*+]\s|\d+[.)]\s|#{1,6}\s|>|\||<)")


def _is_paragraph_line(line: str) -> bool:
    """Whether `line` can be setext heading text: non-blank, indented < 4, and
    not a list item, ATX heading, blockquote, table row or HTML line — under
    those a `---` is a thematic break (review round 5)."""
    return bool(line.strip()) and _indent(line) < 4 \
        and not _NOT_PARAGRAPH_RE.match(line)


def _plain(text: str) -> str:
    """Cell or heading text without emphasis, code marks or numbering."""
    text = re.sub(r"[*_`~]", "", text).strip()
    return re.sub(r"^(?:\d+(?:\.\d+)*\.?)\s+", "", text).strip()


def _is_exact_matrix_heading(line: str) -> bool:
    body = re.sub(r"^ {0,3}#{1,6}\s+", "", line).rstrip("# ").strip()
    return _plain(body).lower() == "risk matrix"


def _risk_columns(header: str) -> list[int]:
    """Indexes of the header cells naming risk as a word (`Risk`, `Risk Level`,
    `**Risk**`, `Risk Area`) — all of them, since which one holds the rating
    cannot be told from the header alone (review rounds 4-5)."""
    return [i for i, cell in enumerate(_cells(header))
            if re.search(r"\brisk\b", _plain(cell), re.IGNORECASE)]


def _section_lines(lines, start: int, level: int) -> list[tuple[int, str]]:
    """The `_unfenced_lines` entries of the section starting at `start`, up to
    the next ATX or setext heading of level <= `level` (level 0: no end)."""
    out: list[tuple[int, str]] = []
    last_text = None  # previous line, if it could be a setext heading's text
    for idx, line in lines[start:]:
        heading = _ANY_HEADING_RE.match(line)
        if heading and len(heading.group(1)) <= level:
            break
        setext = _SETEXT_RE.match(line)
        if setext and last_text is not None and last_text[0] == idx - 1:
            # round 4: `Other` over `-----` ends the section like `## Other`
            if (1 if setext.group(1)[0] == "=" else 2) <= level:
                break
        last_text = (idx, line) if _is_paragraph_line(line) else None
        out.append((idx, line))
    return out


def _risk_tables_in_section(lines, start: int, level: int
                            ) -> list[tuple[str, list[str]]]:
    tables: list[list[str]] = []
    prev = None
    for idx, line in _section_lines(lines, start, level):
        stripped = line.strip()
        if stripped.startswith("|") and _indent(line) < 4:  # round 4: 4+ is code
            if prev is not None and idx == prev + 1 and tables:
                tables[-1].append(stripped)
            else:
                tables.append([stripped])
            prev = idx
        else:
            prev = None
    found = []
    for table in tables:
        # Only a table with a `Risk` column is a risk matrix: a legend, notes
        # or Gate Overrides table in the same section supplies no flows
        # (PR #198 review round 3 — an empty matrix borrowed a legend's rows).
        # Round 8: the risk column must not be the FIRST column — a
        # `| Risk | Meaning |` legend names risk first and rates nothing.
        if not any(c > 0 for c in _risk_columns(table[0])):
            continue
        body = [r for r in table[1:] if not _TABLE_SEPARATOR_RE.match(r)]
        found.append((table[0], [r for r in body if any(_cells(r))]))
    return found


def _risk_matrix_rows(content: str) -> list[str] | None:
    """The Risk Matrix's data rows; None when there is no Risk Matrix heading."""
    tables = _risk_matrix_tables(content)
    return None if tables is None else [r for _, rows in tables for r in rows]


def _cells(row: str, *, code_spans: bool = True) -> list[str]:
    """A table row's cells. Splits on pipes that are neither escaped (`\\|`)
    nor inside a backtick code span (PR #198 review round 2). A backtick run
    that never closes is literal, as in CommonMark."""
    cells, cur, tick = [], [], 0
    text = row.strip()
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            cur.append(text[i:i + 2])
            i += 2
            continue
        if ch == "`" and code_spans:
            run = len(text[i:]) - len(text[i:].lstrip("`"))
            tick = 0 if tick == run else (run if tick == 0 else tick)
            cur.append("`" * run)
            i += run
            continue
        if ch == "|" and not tick:
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    if tick:
        return _cells(row, code_spans=False)
    cells.append("".join(cur).strip())
    if text.startswith("|"):
        cells = cells[1:]
    if text.endswith("|") and not text.endswith("\\|") and cells:
        cells = cells[:-1]
    return cells


# No lookbehind: `Semi-High` blocking is the cheap error. The lookahead keeps
# `Highway` and `High-ish` from blocking (pinned).
_HIGH_RISK_RE = re.compile(r"(?:High|Critical)(?![\w-])", re.IGNORECASE)


def _read_bytes_or_none(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


def _git_bytes(root: Path, *args: str) -> subprocess.CompletedProcess:
    """`git -C root …` with BYTES output.

    `_run` decodes with the locale's encoding, and the plan on disk is read
    as bytes; comparing a locale-decoded `git show` against it reports a
    difference for any non-ASCII plan under a non-UTF-8 locale.
    """
    cmd = ["git", "-C", str(root), *args]
    try:
        return subprocess.run(cmd, capture_output=True, timeout=30)
    except (subprocess.TimeoutExpired, OSError) as exc:
        return subprocess.CompletedProcess(cmd, 1, b"", str(exc).encode())


def _ref_plan_state(root: Path, ref: str) -> str | None:
    """`None` when `<ref>:docs/test_plan.md` is the blob the main checkout's
    file would be committed as; otherwise `"absent"`, `"different"`, or
    `"unreadable: <reason>"`.

    Blob ids, not bytes: `git hash-object --path` applies the same
    `core.autocrlf` / `.gitattributes` eol and clean filters a commit would,
    so a clean committed plan checked out with CRLF compares equal.
    """
    rel = _TEST_PLAN_REL.as_posix()
    blob = _git_bytes(root, "rev-parse", "--verify", "--quiet",
                      f"{ref}:{rel}")
    if blob.returncode != 0:
        return "absent"
    ours = _git_bytes(root, "hash-object", f"--path={rel}", "--", rel)
    if ours.returncode != 0:
        reason = ours.stderr.decode("utf-8", errors="replace").strip()
        return f"unreadable: {reason}"
    return None if ours.stdout.strip() == blob.stdout.strip() else "different"


def _issue_branches(root: Path, issue_id: str) -> list[tuple[str, str]]:
    """`(name, ref)` of every `issue/<ISSUE-ID>…` branch, local preferred.

    `worktree.sh create` takes a local branch when one exists
    (`source=local-ref`) and the origin tip otherwise (`source=remote-tip`), so
    a name present in both resolves to the local ref.
    """
    result = _run(["git", "-C", str(root), "for-each-ref",
                   "--format=%(refname)", "refs/heads/issue/",
                   "refs/remotes/origin/issue/"])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git for-each-ref failed")
    pattern = re.compile(rf"^issue/{re.escape(issue_id)}{_SLUG_BOUNDARY}",
                         re.IGNORECASE)
    local: dict[str, str] = {}
    remote: dict[str, str] = {}
    for ref in result.stdout.split():
        for prefix, into in (("refs/heads/", local),
                             ("refs/remotes/origin/", remote)):
            if ref.startswith(prefix):
                name = ref[len(prefix):]
                if pattern.match(name):
                    into[name] = ref
    merged = {**remote, **local}
    return sorted(merged.items())


def _resolve_branch(root: Path, name: str) -> str | None:
    """The ref `worktree.sh create` would source branch `name` from, if any."""
    for ref in (f"refs/heads/{name}", f"refs/remotes/origin/{name}"):
        if _git_bytes(root, "show-ref", "--verify", "--quiet",
                      ref).returncode == 0:
            return ref
    return None


def _issue_branch_field(root: Path, issue_id: str) -> str:
    """The issue block's `Branch:` value, read quietly (`""` when unset).

    Not `_find_issue_block`: that prints `FAIL:` lines, and this is a WARN-only
    comparison inside a checkpoint that does not otherwise need `issues.md`.
    """
    try:
        text = (root / "issues.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    match = re.search(rf"^### {re.escape(issue_id)}:[^\n]*(?:\n(?!### ).*)*",
                      text, re.MULTILINE)
    if not match:
        return ""
    return _extract_field(match.group(0), "Branch").strip("` ")


def _new_branch_base(root: Path) -> str:
    """The base `worktree.sh create` cuts a NEW branch from.

    Mirrors `git symbolic-ref --short HEAD 2>/dev/null || echo main` there, so
    a detached HEAD compares against `main`, as the new branch will be cut.
    """
    head = _run(["git", "-C", str(root), "symbolic-ref", "--short", "HEAD"])
    name = head.stdout.strip() if head.returncode == 0 else ""
    return name or "main"


def _test_plan_copy_divergences(issue_id: str, root: Path,
                                on_disk: bytes) -> tuple[list[str], list[str]]:
    """SPEC-158 §2: `(divergences, notes)` for the copies a worktree may read.

    `divergences` is empty when every candidate is byte-identical to
    `on_disk`. A comparison that cannot be made is a divergence, never
    agreement. `notes` qualify a comparison without being a divergence.
    """
    wt, lookup_error = _worktree_lookup(issue_id)
    if lookup_error is not None:
        # Not `_find_worktree_path`: it prints `FAIL:`, and this checkpoint
        # would then print PASS under it. An unknown worktree is a comparison
        # that could not be made.
        return [f"could not list worktrees to compare against "
                f"({lookup_error})"], []
    if wt and Path(wt).resolve() != root.resolve():
        theirs = _read_bytes_or_none(Path(wt) / _TEST_PLAN_REL)
        if theirs is None:
            return [f"the issue worktree {wt} has no docs/test_plan.md"], []
        if theirs != on_disk:
            return [f"the issue worktree {wt} has a different "
                    f"docs/test_plan.md"], []
        return [], []

    out: list[str] = []
    notes: list[str] = []

    def check_branch(name: str, ref: str) -> None:
        if ref.startswith("refs/remotes/"):
            notes.append(f"`{name}` exists only on origin: compared against "
                         f"the cached `origin/{name}` ref, without fetching; "
                         f"worktree.sh will create the worktree from the "
                         f"live remote tip.")
        state = _ref_plan_state(root, ref)
        if state == "absent":
            out.append(f"branch `{name}` (existing, so a worktree for it is "
                       f"created from it) has no docs/test_plan.md")
        elif state == "different":
            out.append(f"branch `{name}` (existing, so a worktree for it is "
                       f"created from it) has a different docs/test_plan.md")
        elif state:
            out.append(f"could not read docs/test_plan.md from branch "
                       f"`{name}` ({state})")

    def check_base(conditional: bool) -> None:
        base = _new_branch_base(root)
        state = _ref_plan_state(root, base)
        lead = (f"if /implement creates a NEW branch for this issue, it is "
                f"cut from `{base}`'s committed tip — and "
                if conditional else "")
        if state == "absent":
            out.append(f"{lead}docs/test_plan.md is not committed on "
                       f"`{base}`, so a new issue worktree (cut from "
                       f"`{base}`'s committed tip) will not contain it")
        elif state == "different":
            out.append(f"{lead}docs/test_plan.md on disk differs from the "
                       f"version committed on `{base}` (uncommitted changes, "
                       f"or a checkout that is not `{base}`), so a new issue "
                       f"worktree will get the committed version")
        elif state:
            out.append(f"{lead}could not compare docs/test_plan.md with "
                       f"`{base}` ({state})")

    field = _issue_branch_field(root, issue_id)
    if field:
        # The registry names the branch /implement will use: that one, or the
        # base when it does not exist yet. Other matching branches are not
        # what the worktree will be created from.
        ref = _resolve_branch(root, field)
        if ref:
            check_branch(field, ref)
        else:
            check_base(conditional=False)
        return out, notes

    try:
        branches = _issue_branches(root, issue_id)
    except RuntimeError as exc:
        return [f"could not list issue branches to compare against "
                f"({exc})"], []
    # With no `Branch:` recorded, /implement may reuse any matching branch or
    # cut a new one from the base — so every candidate is compared, the base
    # included. A stale matching branch must not vouch for a new one.
    for name, ref in branches:
        check_branch(name, ref)
    check_base(conditional=bool(branches))
    return out, notes


def _plan_risk_decision(wt: Path) -> tuple[bool, list[Path], list[str]]:
    """SPEC-158 §1: whether gates block for worktree `wt`, the plan file(s)
    whose Risk Matrix said so, and the lines to print.

    One copy (or two identical ones): that copy decides, and `[]`/`[]` keep
    0.12.0's output. When the worktree's copy and the main checkout's differ,
    or the worktree has none, gates block if EITHER lists a High/Critical
    flow. The gates read the worktree's copy, but a branch must not be able
    to lower the risk the main checkout records by editing its own plan:
    that would let the implementing agent switch its own blocking gates to
    non-blocking (review round 3). A downgrade lands on the base branch first.
    """
    root = _repo_root()
    try:
        same = wt.resolve() == root.resolve()
    except OSError:
        same = False
    ours = _read_bytes_or_none(wt / _TEST_PLAN_REL)
    theirs = None if same else _read_bytes_or_none(root / _TEST_PLAN_REL)
    if same or theirs is None or ours == theirs:
        return _test_plan_has_high_risk(wt), [], []
    high_in = [d / _TEST_PLAN_REL for d in (wt, root)
               if _test_plan_has_high_risk(d)]
    ours_where = ("the worktree has none" if ours is None
                  else "the worktree's copy differs")
    return bool(high_in), high_in, [
        f"WARN: docs/test_plan.md: the gate configuration is read from the "
        f"issue worktree ({wt / _TEST_PLAN_REL}), and {ours_where} from the "
        f"main checkout's copy ({root / _TEST_PLAN_REL}).",
        "  Gates block if EITHER copy's Risk Matrix lists a High or Critical "
        "flow, so a branch cannot lower the risk the main checkout records; "
        "Gate Overrides come from the worktree only. To change either, commit "
        "the plan on the base branch and bring it into this branch.",
    ]


def verify_implement_test_plan(issue_id: str, **_) -> bool:
    """Verify docs/test_plan.md exists and has a non-empty Risk Matrix.

    test_plan.md is required so the developer knows which flows are high-risk
    and what test types (unit/integration/e2e) each flow needs.
    """
    root = _repo_root()
    test_plan = root / "docs" / "test_plan.md"
    if not test_plan.exists():
        print("FAIL: docs/test_plan.md not found")
        print("  Run /kickoff first to generate a test plan, or create one manually.")
        return False

    on_disk = test_plan.read_bytes()
    content = on_disk.decode("utf-8")

    # Check Risk Matrix has at least one data row (not just the header)
    # A filled row would be: | Login | High | High | Critical | unit + e2e |
    section = _risk_matrix_section(content)
    if section is None:
        data_rows = _legacy_risk_rows(content)
        if not data_rows:
            print("FAIL: docs/test_plan.md has no Risk Matrix section")
            print("  Add a `## Risk Matrix` heading with a table of flows and "
                  "their risk, as templates/test_plan.md has it.")
            return False
        print(f"WARN: docs/test_plan.md has no `Risk Matrix` heading, so its "
              f"Risk Matrix was not located; counted {len(data_rows)} row(s) "
              f"with 0.12.0's rule, which counts five-cell rows of ANY table")
        print("  Add a `## Risk Matrix` heading over the risk table (with a "
              "`Risk` column) so the check reads that table only.")
    else:
        heading, tables, _, _ = section
        data_rows = [r for _, rows in tables for r in rows]
        if not tables:
            fallback = _fallback_rows(content, section)
            if fallback:
                print(f"WARN: no table under `{heading}` has a `Risk` column; "
                      f"counted {len(fallback)} row(s) with 0.12.0's rule "
                      f"instead")
                print("  Name the risk column `Risk` so the check can read "
                      "it, and the gate decision can see a High or Critical "
                      "flow in it.")
                data_rows = fallback
    if not data_rows:
        # One sentence true of both causes (no table with a Risk column, or
        # one with no data row), naming the section that was read.
        print(f"FAIL: docs/test_plan.md exists but Risk Matrix is empty: no "
              f"table under `{heading}` with a `Risk` column has a data row")
        print("  Fill in the Risk Matrix so developers know which flows need deep testing.")
        return False

    for line in _risk_vocabulary_warning(
            [("docs/test_plan.md", _unrecognised_risk_cells(root))]):
        print(line)

    divergences, notes = _test_plan_copy_divergences(issue_id, root, on_disk)
    if divergences:
        # SPEC-158 §2. WARN, not FAIL: the documented flow (kickoff, then
        # /implement, nothing committed) reaches here every time, and refusing
        # it would block legitimate work. Not PASS either: the checkpoint named
        # after this file would otherwise vouch for a copy the later phases do
        # not read.
        print(f"WARN: docs/test_plan.md has {len(data_rows)} risk-assessed "
              f"flow(s) in the main checkout, but that is not the copy "
              f"/implement's tests-written and test phases will read:")
        for line in divergences:
            print(f"  - {line}")
        print("  The `test` phase's gate decision reads BOTH copies: a High or "
              "Critical flow in either one makes the gates blocking.")
        print("  Remedy: commit docs/test_plan.md where the worktree is "
              "sourced from (the branch named above), then re-run this "
              "checkpoint.")
        for line in notes:
            print(f"  note: {line}")
        return True

    print(f"PASS: test_plan.md exists with {len(data_rows)} risk-assessed flow(s)")
    for line in notes:
        print(f"  note: {line}")
    return True


def verify_implement_issue(issue_id: str, **_) -> bool:
    """GH-Issue field exists in issues.md and `gh issue view` succeeds."""
    block = _find_issue_block(issue_id)
    if block is None:
        return False

    gh_issue = _extract_field(block, "GH-Issue")
    if not gh_issue:
        print(f"FAIL: {issue_id} has no GH-Issue field in issues.md")
        return False

    # Extract issue number from URL or plain number
    num_match = re.search(r"(\d+)\s*$", gh_issue)
    if not num_match:
        print(f"FAIL: cannot parse issue number from GH-Issue: {gh_issue}")
        return False

    result = _run_with_retry(["gh", "issue", "view", num_match.group(1)])
    if result.returncode != 0:
        print(f"FAIL: gh issue view {num_match.group(1)} failed: {result.stderr.strip()}")
        return False

    print(f"PASS: {issue_id} — GH-Issue exists and is viewable")
    return True


def verify_implement_worktree(issue_id: str, **_) -> bool:
    """Worktree directory exists for the issue branch."""
    result = _run(["git", "worktree", "list", "--porcelain"])
    if result.returncode != 0:
        print(f"FAIL: git worktree list failed: {result.stderr.strip()}")
        return False

    slug = issue_id.lower()
    wt_pattern = re.compile(
        rf"{re.escape(slug)}{_SLUG_BOUNDARY}", re.IGNORECASE
    )
    if not wt_pattern.search(result.stdout):
        print(f"FAIL: no worktree found matching '{slug}'")
        return False

    print(f"PASS: worktree exists for {issue_id}")
    return True


def _merge_base(wt_path: str, base: str) -> str | None:
    """Return the fork point (``git merge-base HEAD <base>``), or None.

    None signals an unresolvable base (unborn/detached HEAD, no common
    ancestor, or a mocked environment) so callers can fall back to diffing
    against <base> directly rather than crashing.
    """
    result = _run(["git", "merge-base", "HEAD", base], cwd=wt_path)
    if result.returncode == 0 and result.stdout.strip():
        return result.stdout.strip()
    return None


def _unquoted_paths_env() -> dict[str, str]:
    """The environment that makes git print a non-ASCII path as itself
    (`core.quotePath=false`) instead of C-quoted octal (ISSUE-121). Under
    git's default a branch whose only test is `tests/test_한글.py` arrived as
    `"tests/test_\355…"`, was not found on disk, and RED answered "no test
    files found".

    Through the environment, not `-c` or `-z`, on purpose:
    - git STILL C-quotes a path holding a byte below 0x20, 0x7f, a double
      quote or a backslash with `quotePath=false`. That quoting is what
      keeps a newline or an ESC in a file name out of the gates' own
      output, and `-z` would hand those bytes over raw. (The non-ASCII
      characters git does not quote are escaped by `_printable_path`.)
    - the commands stay the ones every caller and test double matches on.
    A git older than 2.31 ignores these variables and behaves as before."""
    env = dict(os.environ)
    try:
        count = int(env.get("GIT_CONFIG_COUNT", "0") or 0)
    except ValueError:
        count = 0
    env[f"GIT_CONFIG_KEY_{count}"] = "core.quotePath"
    env[f"GIT_CONFIG_VALUE_{count}"] = "false"
    env["GIT_CONFIG_COUNT"] = str(count + 1)
    return env


#: What a path may not carry into a gate's output as itself: controls (C0
#: and C1 — U+009B is a one-character CSI), line and paragraph separators,
#: lone surrogates (an undecodable byte) and format characters — the
#: bidirectional controls reorder the text printed after them, and the tag
#: block, U+200B, U+2060 and U+FEFF are invisible, so a name can carry
#: text nobody sees or print exactly like a sibling file. git octal-quoted
#: every one of these before ISSUE-121.
#: Unassigned and private-use code points are left alone, so the answer
#: does not depend on how new the interpreter's Unicode tables are.
_UNPRINTABLE_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp", "Cs"})
#: The format characters that are ordinary spelling: the zero-width
#: non-joiner and joiner (Persian, Indic scripts, emoji sequences) and the
#: soft hyphen.
_SPELLING_FORMAT = frozenset("\u200c\u200d\u00ad")


def _printable_path(path: str) -> str:
    """`path`, or its JSON-escaped form when it holds a character of
    `_UNPRINTABLE_CATEGORIES` that is not in `_SPELLING_FORMAT`. git quotes only bytes below 0x20, 0x7f, `"`
    and `\\`; the rest of that class arrives raw with `quotePath=false`.
    The escaped form names nothing on disk and prints as ASCII, which is
    what git's own octal quoting gave such a name before ISSUE-121."""
    if any(ch not in _SPELLING_FORMAT
           and unicodedata.category(ch) in _UNPRINTABLE_CATEGORIES for ch in path):
        return json.dumps(path)
    return path


def _changed_files_vs_base(wt_path: str, base: str) -> set[str]:
    """Files the branch itself changed, diffed against its merge-base with <base>.

    Diffing against the fork point (``git merge-base HEAD <base>``) instead of
    <base> directly means a worktree built on a STALE <base> does not surface
    files that <base> added or deleted after the fork point — only the branch's
    own delta is reported (ISSUE-048). Falls back to diffing <base> directly
    when the fork point cannot be determined, preserving the previous behavior
    rather than crashing.

    Returns committed + staged + unstaged + untracked paths as a set.
    """
    diff_base = _merge_base(wt_path, base) or base
    # Raw path bytes now arrive, so the decoding is stated: the FILESYSTEM
    # encoding and its error handler, i.e. `os.fsdecode`. A name decoded
    # this way encodes back to the same bytes when it is looked up on
    # disk, whatever the locale; a byte outside the encoding becomes a
    # lone surrogate (escaped below) instead of a UnicodeDecodeError.
    read = {"cwd": wt_path, "env": _unquoted_paths_env(),
            "encoding": sys.getfilesystemencoding(),
            "errors": sys.getfilesystemencodeerrors()}

    # Committed changes vs the branch's fork point (its own delta only)
    diff_committed = _run(["git", "diff", "--name-only", diff_base], **read)
    # Staged but not yet committed
    diff_staged = _run(["git", "diff", "--name-only", "--cached"], **read)
    # Unstaged modifications
    diff_unstaged = _run(["git", "diff", "--name-only"], **read)
    # Untracked files
    untracked = _run(["git", "ls-files", "--others", "--exclude-standard"], **read)

    all_files: set[str] = set()
    for r in (diff_committed, diff_staged, diff_unstaged, untracked):
        if r.returncode == 0 and r.stdout.strip():
            # On "\n" only: `splitlines()` also breaks on U+2028, U+2029 and
            # U+0085, which git now prints raw, and would cut one name into
            # two paths — the second possibly a real file the branch never
            # touched (PR #233 review).
            all_files.update(_printable_path(line)
                             for line in r.stdout.strip("\n").split("\n") if line)
    return all_files


def _whole_delta(wt_path: str, base: str) -> set[str] | None:
    """EVERY path the branch touched against its fork point — a deleted
    file and both sides of a rename included — or None when that is not
    known: no merge base, or any of the four git readings failed.

    For a check that refuses only because the branch changed NOTHING of a
    kind (SPEC-187 clause 7). `_changed_files_vs_base` cannot carry it: it
    drops a failed reading silently, falls back to a two-dot diff, and
    lists a rename by its new name only."""
    fork = _merge_base(wt_path, base)
    if fork is None:
        return None
    paths: set[str] = set()
    # `-z`: without it git C-quotes a non-ASCII path (`"packages/\355…"`)
    # and no extension pattern matches the result (PR #231 review round 5).
    for cmd in (["git", "diff", "--name-only", "--no-renames", "-z", fork],
                ["git", "diff", "--name-only", "--no-renames", "-z", "--cached"],
                ["git", "diff", "--name-only", "--no-renames", "-z"],
                ["git", "ls-files", "--others", "--exclude-standard", "-z"]):
        result = _run(cmd, cwd=wt_path)
        if result.returncode != 0:
            return None
        paths.update(path for path in result.stdout.split("\0") if path)
    return paths


def _is_regular_file(wt_path: str, rel: str) -> bool:
    """A regular file. The symlink policy, stated: a link is followed, and
    what it leads to must be a regular file — a directory and a dangling
    link are not test content. A link to a file OUTSIDE the worktree stays
    in: pytest collects it, so the hollow-test check has to read it, and
    dropping it would shrink the scope silently (PR #233 review round 2)."""
    try:
        return (Path(wt_path) / rel).is_file()
    except (OSError, ValueError, RuntimeError):
        # Before 3.14 a PermissionError propagates out of `is_file()`.
        return False


def _existing(wt_path: str, files) -> set[str]:
    """Restrict a changed-file set to paths that exist in the worktree tree.

    Belt-and-suspenders against stale-base / rename-as-delete phantoms
    (ISSUE-048): a path that <base> added after the fork point (absent from
    HEAD's tree) or a path renamed away must not be classified (e.g. mis-flagged
    as a hollow test just because it can't be read).

    "Exists" means a REGULAR FILE (ISSUE-121): a
    directory named `tests/test_x.py`, and a symlink to one, used to be
    returned and were kept out of the scope only by `_has_real_tests`
    failing to read them. All three consumers (`implement/red`,
    `implement/tests-written`, the hollow-test check) classify file
    content, so none of them has a use for anything else.
    """
    return {f for f in files if f and _is_regular_file(wt_path, f)}


def verify_implement_code(issue_id: str, **_) -> bool:
    """Worktree has non-docs file changes (committed or uncommitted)."""
    wt_path = _find_worktree_path(issue_id)
    if not wt_path:
        print(f"FAIL: no worktree found for {issue_id}")
        return False

    base = _default_branch()
    all_files = _changed_files_vs_base(wt_path, base)

    changed = [f for f in all_files if f and not f.startswith("docs/")]
    if not changed:
        print("FAIL: no non-docs file changes found in worktree")
        return False

    print(f"PASS: {len(changed)} non-docs file(s) changed")
    return True


# One pattern for "this file declares a test block", shared by the classifier
# and by `_has_real_tests`. They drifted once: the classifier accepted a
# member call like `it.skip(`/`it.each(` and the quality check did not, so such
# a file was classified and then refused for having "no real assertions" —
# exactly the misleading refusal ISSUE-094 exists to remove.
_JS_TEST_BLOCK_RE = re.compile(r"\b(?:it|test|describe)\s*(?:\.\w+)?\s*[(`]")

_TEST_NAME_RE = re.compile(
    r"(?:^|/)(?:test_[^/]+\.py|[^/]+_test\.py|[^/]+\.(?:spec|test)\.(?:ts|tsx|js|jsx))$"
)
_TEST_DIR_RE = re.compile(r"(?:^|/)(?:tests?|__tests__)/")
_TEST_SOURCE_SUFFIXES = (".py", ".ts", ".tsx", ".js", ".jsx")


def _defines_test_functions(filepath: str, wt_path: str) -> bool:
    """Whether the file DEFINES at least one test, regardless of assertions.

    The classification question, kept separate from the quality question that
    ``_has_real_tests`` answers. A file under ``tests/`` that defines no test
    is a support module — ``conftest.py``, ``__init__.py``, a fixture factory,
    a helpers module — not a hollow test.

    ISSUE-094: the two questions used to be one. Every ``.py`` under ``tests/``
    was classified as a test file, so ``_has_real_tests`` was asked about
    ``tests/conftest.py``, answered False (it defines no ``def test_*``), and
    the blocking ``implement/tests-written`` and ``implement/red`` gates went
    red on any branch that touched it. Measured on a fresh ordinary project,
    single variable being whether conftest.py was in the delta:

        delta = [tests/conftest.py, tests/test_envguard.py]  -> red gate FAIL
        delta = [tests/test_envguard.py]                     -> red gate PASS

    The branch in both rows carries the same genuinely failing test, so the
    first row blocks legitimate work — and this repo's own review lessons tell
    implementers to put hermetic env guards in ``conftest.py``, i.e. the kit
    instructed the edit that reddened its own gate.

    Why this is not a fail-open. ``_TEST_DIR_RE`` exists to catch a test file
    with a NON-conventional name, so that a hollow test cannot hide in
    ``tests/mytests.py``. That still works: such a file defines ``def
    test_*``, so it is still classified, and ``_has_real_tests`` still demands
    an assertion of it. What is excluded is only the file that defines no test
    at all — and a branch whose entire test delta is support modules still
    refuses, now with the accurate "no test files found" rather than the
    misleading "no real assertions".
    """
    full_path = Path(wt_path) / filepath
    try:
        # `utf-8-sig`, not `utf-8`: a BOM is not `\s`, so with a plain read a
        # `def test_` on LINE 1 of a BOM'd file did not match the `^` anchor —
        # the file was dropped from the set and the gate refused a branch whose
        # test really failed. Measured at the real consumer against a main
        # control: main PASS / branch "FAIL: no test files were created or
        # modified". An added refusal is the one direction this change may not
        # take, so the BOM is stripped at the read.
        content = full_path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        # Unreadable: fall back to CLASSIFYING it, so an unreadable file is
        # judged by _has_real_tests (which refuses) instead of being dropped
        # from the set. Failing toward the refusal is correct here — the
        # alternative silently shrinks the scope.
        return True

    if filepath.endswith(".py"):
        # `[ \t]*` rather than `\s*`: `\s` matches a newline, so under
        # MULTILINE every line anchor could scan to EOF. Measured on a 324 KB
        # whitespace-only file: 3.5 s with `\s*`, and 4x per doubling.
        return bool(
            re.search(r"^[ \t]*(?:async[ \t]+def|def)[ \t]+test_\w*[ \t]*\(",
                      content, re.MULTILINE)
        )
    if filepath.endswith((".ts", ".tsx", ".js", ".jsx")):
        return bool(re.search(_JS_TEST_BLOCK_RE, content))
    return True


def _branch_test_files(all_files: Iterable[str], wt_path: str) -> list[str]:
    """The branch's own test files, by name or by defining a test.

    One implementation for both consumers. `implement/tests-written` and
    `implement/red` carried byte-identical copies of this classification, and
    this repo's standing lesson is that the fix belongs in the shared helper
    rather than in one of the copies — otherwise the two drift and only one
    gate gets fixed.
    """
    named = [f for f in all_files if _TEST_NAME_RE.search(f)]
    in_test_dir = [
        f for f in all_files
        if _TEST_DIR_RE.search(f)
        and f.endswith(_TEST_SOURCE_SUFFIXES)
        and _defines_test_functions(f, wt_path)
    ]
    return sorted(set(named + in_test_dir))


#: The JS/TS assertion vocabulary, unchanged from before ISSUE-177.
_JS_ASSERTION_WORD_RE = re.compile(
    r"\b(?:expect|assert|should|toEqual|toBe|toThrow|toHaveBeenCalled"
    r"|toContain|toMatch|rejects|resolves"
    r"|expectType|expectNotType|expectAssignable|expectNotAssignable"
    r"|expectError|expectDeprecated|expectNotDeprecated)\b")

#: ISSUE-177: the statements a refusable JS/TS test file may consist of,
#: and nothing else. The word search passes an empty `test()` whose only
#: assertion word is in `import { test, expect }`, a `// TODO expect` or a
#: title ("should render"). Fifteen review rounds of guessing which parts of
#: free-form JS to discount each refused a real test (PR #219), so the
#: refusal is a whitelist: the file, read statement by statement past
#: whitespace and comments, must be only imports, `require` bindings,
#: `describe` wrappers and EMPTY tests, or the verdict is the word search's.
#: Every quantifier is bounded or followed by a fixed token, and a statement
#: that is not on the list ends the read, so it is linear.
_JS_T = (r"""(?:'(?:[^'\\\n]|\\.){0,500}'|"(?:[^"\\\n]|\\.){0,500}"|"""
         r"""`(?:[^`\\$]|\\.|\$(?!\{)|\$\{[\w$. ]{0,100}\}){0,500}`)""")
_JS_FN = (r"(?:async\s*)?(?:\([^()]{0,300}\)|[\w$]{1,100})\s*=>"
          r"|(?:async\s+)?function\s*[\w$]{0,100}\s*\([^()]{0,300}\)")
#: A KNOWN test library only. Any other module (a local path, a workspace
#: package, an alias) can register shared tests when loaded, or supply the
#: fixtures that do an empty-bodied test's work, so importing one ends the
#: read and the word search's verdict stands (PR #219 review rounds 19-20).
_JS_SRC = (r"""(['"])(?:vitest|@jest/globals|@playwright/test|mocha|chai|should"""
           r"""|expect(?:\.js)?|(?:node:)?assert(?:/strict)?|node:test)\1""")
#: One binding: a name, a `{ … }` list (which cannot hold a statement), or
#: `* as name` — never free text, which ran across lines and swallowed the
#: code between them (PR #219 review round 16).
_JS_NAME = r"[\w$]{1,100}"
_JS_BRACES = r"\{[^{}'\"`();=]{0,500}\}"
_JS_BINDING = (r"(?:type\s+)?(?:" + _JS_NAME + r"|" + _JS_BRACES + r"|\*\s*as\s+" + _JS_NAME
               + r")(?:\s*,\s*(?:" + _JS_BRACES + r"|\*\s*as\s+" + _JS_NAME + r"))?")
_JS_STATEMENT_RES = (
    ("import", re.compile(r"import\s*" + _JS_BINDING + r"\s*from\s*" + _JS_SRC + r"\s*;?")),
    ("import", re.compile(r"import\s*" + _JS_SRC + r"\s*;?")),
    ("import", re.compile(r"(?:(?:const|let|var)\s+(?:" + _JS_NAME + r"|" + _JS_BRACES + r")\s*=\s*)?"
                          r"require\s*\(\s*" + _JS_SRC + r"\s*\)\s*;?")),
    ("import", re.compile(r"""(['"])use strict\1\s*;?""")),
    ("test", re.compile(r"(?:[fx]?it|test|specify)(?:\s*\.\s*(?:only|skip|concurrent)){0,2}"
                        r"\s*\(\s*" + _JS_T + r"\s*,\s*(?:" + _JS_FN + r")\s*\{")),
    ("describe", re.compile(r"(?:[fx]?describe|context|suite|test\s*\.\s*describe)"
                            r"(?:\s*\.\s*(?:only|skip|parallel|serial)){0,2}"
                            r"\s*\(\s*" + _JS_T + r"\s*,\s*(?:" + _JS_FN + r")\s*\{")),
)
_JS_CLOSE_RE = re.compile(r"\}\s*(?:,\s*(?:\d{1,9}\s*,?\s*)?)?\)\s*;?")
#: ISSUE-149 (SPEC-149): an expectation whose every operand is a LITERAL
#: says nothing about any subject — `expect(true).toBe(true)`,
#: `expect(1 + 1).toBe(2)`, `expect([]).toEqual([])`, `assert.equal(1, 1)`.
#: A grammar, not a list of known tautologies: a literal is a keyword
#: constant, a number, a string or template without `${}`, or an array of
#: those, joined by arithmetic, comparison or logic. One identifier anywhere
#: (`expect(x)`, `toBe(y)`, a call, a regex, a property of a literal) and
#: the statement is not on the whitelist, so the read ends and the word
#: search's verdict stands.
#: The MATCHER is a closed list too (PR #235 review): a matcher this does
#: not know may be the subject (`expect(100).toBeWithinRange(90, 110)`) or
#: may read the world (`expect('dist/a.js').to.be.a.file()`).
_JS_NUM = (r"(?:0[xX][\da-fA-F_]{1,40}|0[oO][0-7_]{1,40}|0[bB][01_]{1,80}"
           r"|(?:\d[\d_]{0,40}(?:\.[\d_]{0,40})?|\.\d[\d_]{0,40})(?:[eE][-+]?\d{1,5})?)n?")
_JS_LIT_ATOM = (r"(?:!\s*){0,3}(?:(?:true|false|null|undefined|NaN|Infinity|-?" + _JS_NUM
                + r")(?![\w$])|" + _JS_T.replace(r"|\$\{[\w$. ]{0,100}\}", "") + r")")
_JS_LIT_SUM = (_JS_LIT_ATOM + r"(?:\s*(?:[!=]==?|[<>]=?|&&|\|\||\?\?|[-+*/%])\s*"
               + _JS_LIT_ATOM + r"){0,8}")
#: No two unbounded `\s*` may sit side by side once an optional group is
#: empty: `\[\s*(…)?\s*,?\s*\]` backtracked cubically on a run of spaces
#: (PR #235 review round 4). Trailing whitespace lives INSIDE the group.
_JS_LIT = (r"(?:" + _JS_LIT_SUM + r"|\[\s*(?:" + _JS_LIT_SUM + r"(?:\s*,\s*" + _JS_LIT_SUM
           + r"){0,20}\s*(?:,\s*)?)?\]|\{\s*\})")
_JS_LIT_ARGS = r"\(\s*(?:" + _JS_LIT + r"(?:\s*,\s*" + _JS_LIT + r"){0,3}\s*)?\)"
#: chai's language chains and flags, and jest's `not`: words that carry no
#: comparison of their own.
_JS_CHAIN_WORD = (r"(?:not|to|be|been|is|that|which|and|has|have|with|at|of|same|but"
                  r"|does|still|also|deep|nested|own|ordered|any|all)")
#: Built-in comparisons of jest/vitest and chai, called with literals.
_JS_COMPARISON = (
    r"(?:toBe|toEqual|toStrictEqual|toBeTruthy|toBeFalsy|toBeNull|toBeUndefined"
    r"|toBeDefined|toBeNaN|toBeGreaterThan|toBeGreaterThanOrEqual|toBeLessThan"
    r"|toBeLessThanOrEqual|toBeCloseTo|toContain|toContainEqual|toHaveLength|toMatch"
    r"|equal|equals|eq|eql|eqls|above|below|least|most|gt|gte|lt|lte|within"
    r"|lengthOf|length|include|includes|contain|contains|string|a|an|oneOf|members)")
#: chai's property assertions (no call).
_JS_COMPARISON_PROPERTY = r"(?:true|false|null|undefined|NaN|ok|exist|empty)"
_JS_ASSERT_METHOD = (
    r"(?:ok|equal|notEqual|strictEqual|notStrictEqual|deepEqual|deepStrictEqual"
    r"|notDeepEqual|notDeepStrictEqual|isTrue|isFalse|isOk|isNotOk|isNull|isNotNull"
    r"|isUndefined|isDefined|isNaN|isNotNaN|isAbove|isBelow|isAtLeast|isAtMost"
    r"|lengthOf|include|notInclude|exists|notExists|typeOf)")
_JS_LITERAL_EXPECTATION = (
    r"(?:await\s+)?(?:"
    r"expect\s*\(\s*" + _JS_LIT + r"\s*\)(?:\s*\.\s*" + _JS_CHAIN_WORD + r"(?![\w$])){0,6}\s*\.\s*(?:"
    + _JS_COMPARISON + r"\s*" + _JS_LIT_ARGS + r"|" + _JS_COMPARISON_PROPERTY + r")"
    r"|assert(?:\s*\.\s*strict(?![\w$]))?(?:\s*\.\s*" + _JS_ASSERT_METHOD + r")?\s*" + _JS_LIT_ARGS
    + r")")
_JS_LITERAL_EXPECTATION_RE = re.compile(r"(?:return\s+)?" + _JS_LITERAL_EXPECTATION + r"\s*;?")
#: A test whose whole function is one literal expectation, with no braces:
#: `it('works', () => expect(true).toBe(true))`.
_JS_LITERAL_ARROW_TEST_RE = re.compile(
    r"(?:[fx]?it|test|specify)(?:\s*\.\s*(?:only|skip|concurrent)){0,2}"
    r"\s*\(\s*" + _JS_T + r"\s*,\s*(?:async\s*)?(?:\([^()]{0,300}\)|[\w$]{1,100})\s*=>\s*"
    + _JS_LITERAL_EXPECTATION + r"\s*(?:,\s*(?:\d{1,9}\s*(?:,\s*)?)?)?\)\s*;?")
_JS_BLANK_RE = re.compile(r"\s+")


def _js_only_empty_tests(content: str) -> bool:
    """True when the file is nothing but imports, `require` bindings,
    comments, `describe` wrappers and tests that assert nothing about any
    subject — at least one. Such a test is EMPTY, or holds only
    expectations over literals (`_JS_LITERAL_EXPECTATION_RE`, ISSUE-149)."""
    return _js_nothing_asserted(content) is not None


def _js_nothing_asserted(content: str) -> str | None:
    """Why the file asserts nothing about any subject: "empty" (every test
    body is empty), "literals" (at least one holds an expectation, and
    every expectation is over literals), or None when it is not such a
    file. An empty test beside a literal one is "literals": on 0.13.8 that
    file passed outright, so it is excused beside a real test like any
    other literal-only file, not refused as an empty one (SPEC-149)."""
    text = content.lstrip("\ufeff")
    pos, tests, literals = 0, 0, 0
    stack: list[str] = []  # "test" (an open, still empty body) or "describe"
    while True:
        while True:  # whitespace and comments
            m = _JS_BLANK_RE.match(text, pos)
            if m:
                pos = m.end()
            if text.startswith("//", pos):
                nl = text.find("\n", pos)
                pos = len(text) if nl == -1 else nl + 1
            elif text.startswith("/*", pos):
                end = text.find("*/", pos + 2)
                if end == -1:
                    return None
                pos = end + 2
            elif not m:
                break
        if pos >= len(text):
            if tests > 0 and not stack:
                return "literals" if literals else "empty"
            return None
        m = _JS_CLOSE_RE.match(text, pos)
        if stack and m:
            tests += stack.pop() == "test"
            pos = m.end()
            continue
        m = _JS_LITERAL_ARROW_TEST_RE.match(text, pos)
        if m and not (stack and stack[-1] == "test"):
            pos, tests, literals = m.end(), tests + 1, literals + 1
            continue
        if stack and stack[-1] == "test":
            m = _JS_LITERAL_EXPECTATION_RE.match(text, pos)
            if m:
                pos, literals = m.end(), literals + 1
                continue
            return None  # the test's body holds something else
        for kind, rx in _JS_STATEMENT_RES:
            m = rx.match(text, pos)
            if m:
                break
        else:
            return None
        if kind != "import":
            stack.append(kind)
        pos = m.end()


def _literal_only_js_tests(files, wt_path: str) -> list[str]:
    """Of `files`, the JS/TS ones whose expectations are all over literals."""
    found = []
    for name in files:
        if not name.endswith((".ts", ".tsx", ".js", ".jsx")):
            continue
        try:
            content = (Path(wt_path) / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if _js_nothing_asserted(content) == "literals":
            found.append(name)
    return found


def _excuse_literal_only(shallow: list[str], all_test_files: list[str],
                         wt_path: str, other_evidence: bool = False
                         ) -> tuple[list[str], list[str]]:
    """`(still shallow, excused)`. A literal-only file is excused when the
    delta also holds a test file that is real: a branch that reformats an
    existing toolchain smoke test (`expect(1 + 1).toBe(2)`) beside its own
    real tests is doing correct work (PR #235 review round 2). Alone, or
    beside only other hollow files, it is refused. An EMPTY test file is
    never excused — that is ISSUE-177's rule, unchanged.
    `other_evidence`: the delta holds real test evidence that is not in
    `all_test_files` (an asserting Maestro flow at `tests-written`)."""
    literal = _literal_only_js_tests(shallow, wt_path)
    if literal and (other_evidence or len(all_test_files) > len(shallow)):
        print(f"  NOTE: {', '.join(literal)} compares only literals and was not "
              f"counted as a test.")
        return [f for f in shallow if f not in literal], literal
    return shallow, []


def _print_literal_only_note(shallow, wt_path: str) -> None:
    """States the fact and stops (SPEC-149): no advice on what to write
    instead, which an agent would replay literally."""
    literal = _literal_only_js_tests(shallow, wt_path)
    if literal:
        print(f"  In {', '.join(literal)} every expectation compares literals "
              f"(`expect(true).toBe(true)`), which holds or fails whatever the "
              f"code under test does.")


def _has_real_tests(filepath: str, wt_path: str, refuse_empty_js: bool = False) -> bool:
    """Check that a test file contains at least one real test with assertions.

    ``refuse_empty_js=True`` also refuses a JS/TS file of only empty tests
    (ISSUE-177). Only the gates that read the branch's OWN computed delta
    pass it — never `review/test-quality`, which reads the whole worktree,
    and not when the delta has no merge base (PR #219 review rounds 18-20)."""
    full_path = Path(wt_path) / filepath
    if not full_path.exists():
        return False

    try:
        content = full_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False

    # Python test files
    if filepath.endswith(".py"):
        test_defs = re.findall(r"def (test_\w+)\s*\(", content)
        if not test_defs:
            return False
        has_assert = bool(re.search(
            r"\b(?:assert\b|assertEqual|assertTrue|assertFalse|assertRaises"
            r"|assertIn|assertIs|mock|patch|raises|pytest\.raises)\b",
            content,
        ))
        return has_assert

    # JS/TS test files
    if filepath.endswith((".ts", ".tsx", ".js", ".jsx")):
        has_test_block = bool(re.search(_JS_TEST_BLOCK_RE, content))
        main_verdict = has_test_block and bool(_JS_ASSERTION_WORD_RE.search(content))
        return main_verdict and not (refuse_empty_js and _js_only_empty_tests(content))

    return True  # Unknown language, pass through


#: Korean particles and verb endings dropped from a Hangul AC word, longest
#: first, so `비밀번호면` is matched as `비밀번호` (ISSUE-178).
_HANGUL_SUFFIXES = tuple(sorted((
    "에서는", "으로는", "에게서", "에서", "에게", "으로", "이면", "하면", "처럼",
    "까지", "부터", "보다", "마다", "이나", "한다", "된다", "하다", "됩니다",
    "합니다", "습니다", "입니다", "되어야", "해야", "되어", "해서", "하고",
    "되고", "하는", "되는", "된다면", "한다면", "하여", "하게", "되게", "하지",
    "되지", "해도", "니다", "어야", "아야", "여야", "하도록", "되도록", "도록",
    "되면", "지만", "으며", "려고", "어서", "아서",
    "했다", "됐다", "했", "됐", "인다", "에는", "이다", "이고", "이며",
    "되었는지", "하였는지", "었는지", "았는지", "였는지", "했는지", "됐는지",
    "하는지", "되는지", "는지", "되었다", "하였다", "었다", "았다", "였다",
    "하기", "되기",
    "된", "한", "할", "될", "됨", "함", "해", "은", "는",
    "이", "가", "을", "를", "에", "로", "와", "과", "의", "도", "만", "면", "다",
), key=len, reverse=True))
#: Hangul stems that carry no feature: an AC matched on one of them is
#: matched on grammar (PR #220 review round 2).
_HANGUL_STOP_STEMS = frozenset({
    "있으", "없으", "있는", "없는", "있다", "없다", "있을", "없을", "경우",
    "위해", "때문", "사용", "그리고", "또는", "모든", "각각", "해당", "다음",
    "이후", "이전", "통해", "대한", "같은", "같이", "이상", "이하", "미만",
    "초과", "그리", "또한", "그러나", "그래서", "하지만", "따라서", "되면",
    "하도록", "되었", "하였"})
#: Words so common in test text (comments, messages, titles) that matching
#: one says nothing about which behaviour a test covers. Not dropped from an
#: AC's keywords: an advisory AC whose match rests on one of them alone is
#: reported as sharing no word with the tests (ISSUE-184). Written as
#: inflected forms; `_HANGUL_COMMON_STEMS`, below `_ac_keywords`, is what
#: the stemmer makes of them (`보인다` -> `보인`, PR #224 review round 3).
#: A form not listed here (`표시해요`) is a specific keyword, as every
#: keyword was in 0.13.6.
_HANGUL_COMMON_WORDS = (
    "확인", "표시", "처리", "실행", "동작", "수행", "결과", "출력", "정상",
    "성공", "실패", "오류", "에러", "테스트", "데이터", "기능", "반환", "호출",
    "검증", "보인다", "보이는", "보이지", "보여준다", "보여주면", "보여야",
    "보여줘야", "보여진다", "보입니다", "보였다", "보여요", "보여집니다",
    "보이게", "보여지는", "보여줌", "정상적으로", "성공적으로", "실행시키면")
#: Stems that begin with a negation or existence auxiliary (`않습니`,
#: `못하`, `없습니`) are grammar too (PR #220 review round 3).
_HANGUL_STOP_PREFIXES = ("않", "못하", "없", "있")
#: One-syllable dependent nouns: `후에`, `것을`, `수가`, `값이` is that noun
#: plus a particle, and too short to search for once the particle is off.
_HANGUL_DEPENDENT_NOUNS = frozenset("것수때후전중등값곳뒤앞안밖위데줄적")
_AC_STOP_WORDS = frozenset({"given", "which", "should", "their", "there",
                            "these", "those", "about", "after", "before",
                            "between"})


def _ac_old_keywords(ac: str) -> list[str]:
    """The pre-ISSUE-178 keywords of `ac`: its words of 5+ characters. An
    AC with any could FAIL before, and only such an AC may still block."""
    # Counted on the AC as written, as main did: NFD `로그인` is 6
    # characters there and was a keyword (PR #220 review round 7). Returned
    # in NFC, to match the NFC test text.
    return [unicodedata.normalize("NFC", w).lower() for w in re.findall(r"\b\w{5,}\b", ac)
            if w.lower() not in _AC_STOP_WORDS]


def _ac_keywords(ac: str) -> list[str]:
    """The words of one AC line the coverage check searches the tests for.

    A word with no Hangul is kept when it has 5 or more characters, as
    before. A Hangul word — Korean words are mostly shorter than that, and
    a 4-letter one carries a particle — is kept as its stem: its longest
    trailing particle or ending that leaves 2 or more syllables is dropped,
    and a 1-syllable word is not kept (ISSUE-178)."""
    keywords = []
    # NFC, so jamo pasted in NFD (macOS) are syllables (PR #220 review).
    for word in re.findall(r"\w+", unicodedata.normalize("NFC", ac)):
        # `UI가`, `API요청을`: the Latin part takes the 5-character rule and
        # the Hangul part the stem rule, so `ui` is never a keyword that
        # `build` contains (PR #220 review).
        for part in re.findall(r"[\uac00-\ud7a3]+|[^\uac00-\ud7a3]+", word):
            if re.match(r"[\uac00-\ud7a3]", part):
                # A suffix is dropped only when 2 syllables remain, so
                # `결과` and `추가` stay whole (PR #220 review).
                # `값이`, `후에`: a dependent noun AND a particle. `수정`,
                # `등록`, `전송` start with one of those syllables and are
                # nouns (PR #220 review round 4).
                # `것으로`, `후에는`, `수있다`: the noun plus a particle or
                # an auxiliary, however long (PR #220 review round 7).
                rest = part[1:]
                if (part[0] in _HANGUL_DEPENDENT_NOUNS and rest
                        and (rest in _HANGUL_SUFFIXES or rest in _HANGUL_STOP_STEMS
                             or rest.startswith(_HANGUL_STOP_PREFIXES))):
                    continue
                suffix = next((x for x in _HANGUL_SUFFIXES
                               if part.endswith(x) and len(part) - len(x) >= 2), "")
                stem = part[:len(part) - len(suffix)]
                # A bare particle (`OS에서`'s `에서`) is in every Korean text.
                if (len(stem) >= 2 and stem not in _HANGUL_SUFFIXES
                        and stem not in _HANGUL_STOP_STEMS
                        and not stem.startswith(_HANGUL_STOP_PREFIXES)):
                    keywords.append(stem)
            elif len(part) >= 5 and part.lower() not in _AC_STOP_WORDS:
                keywords.append(part.lower())
    return keywords


#: See `_HANGUL_COMMON_WORDS`.
_HANGUL_COMMON_STEMS = frozenset(k for w in _HANGUL_COMMON_WORDS for k in _ac_keywords(w))


#: ISSUE-195. A test says which AC it covers with `<ISSUE-ID> AC-<n>` inside
#: it — its title, docstring, or a comment in its body. `n` counts the issue's
#: `#### Acceptance Criteria` items from 1, as `validate_issues` numbers them.
_ASSERTS_RE = re.compile(
    r"\bassert\w*\b|\bexpect\s*[.(]|pytest\.raises\b|\.should\b|\bself\.fail\(")
#: Code-only assertion shapes for JS, searched with strings and comments
#: blanked out (PR #250 review: prose in a title said "asserts").
_JS_ASSERT_CODE_RE = re.compile(r"\bexpect\s*[.(]|\bassert\w*\s*[.(]|\.should\b")
_PY_SKIP_DECO_RE = re.compile(
    r"(?:\bmark\.(?:skip|skipif|xfail)|\bunittest\.skip\w*|^skip(?:If|Unless)?|^expectedFailure)$")


def _py_test_units(text: str) -> list[tuple[str, str, bool, bool]] | None:
    """`(name, text, skipped, asserts)` per Python test, read with `ast`; None
    when the file does not parse. A test spans its decorators through its
    last line. It is skipped by a skip/skipif/xfail decorator on it or on an
    enclosing class, a `pytestmark` skip at module or class level, or a
    `pytest.skip(...)` statement in its body. It asserts when its CODE has an
    `assert`, a `pytest.raises`/`warns`, or an `assert*`/`expect` call —
    never a word in a docstring or a comment (PR #250 review)."""
    import ast
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    lines = text.splitlines(keepends=True)

    def dotted(node) -> str:
        """`pytest.mark.skip` for the callee of a decorator or call; cheap —
        `ast.get_source_segment` re-splits the file on every call, which
        made a 12k-line file take 12 s (PR #250 review round 2)."""
        if isinstance(node, ast.Call):
            node = node.func
        parts = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        if isinstance(node, ast.Name):
            parts.append(node.id)
        return ".".join(reversed(parts))

    def skip_deco(decos) -> bool:
        return any(_PY_SKIP_DECO_RE.search(dotted(d))
                   or dotted(d).endswith("expectedFailure") for d in decos)

    def pytestmark_skip(body) -> bool:
        for n in body:
            targets = (n.targets if isinstance(n, ast.Assign)
                       else [n.target] if isinstance(n, ast.AnnAssign) and n.value else [])
            if any(isinstance(tg, ast.Name) and tg.id == "pytestmark" for tg in targets):
                if any(_PY_SKIP_DECO_RE.search(dotted(c)) for c in ast.walk(n.value)
                       if isinstance(c, (ast.Call, ast.Attribute))):
                    return True
        return False

    def asserts(fn) -> bool:
        for n in ast.walk(fn):
            if isinstance(n, ast.Assert):
                return True
            if isinstance(n, ast.Call):
                f = n.func
                name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
                if (name.startswith("assert") or name in ("expect", "fail")
                        or (name in ("raises", "warns") and isinstance(f, ast.Attribute))):
                    return True
        return False

    def body_skips(fn) -> bool:
        """A skip anywhere in the body, conditional or not: fail closed."""
        for n in ast.walk(fn):
            if isinstance(n, ast.Raise) and n.exc is not None and re.search(
                    r"(?:^|\.)(?:SkipTest|skip\.Exception)$", dotted(n.exc)):
                return True
            if isinstance(n, ast.Call) and dotted(n) in (
                    "pytest.skip", "skip", "self.skipTest", "pytest.importorskip",
                    "pytest.xfail", "unittest.skip"):
                return True
        return False

    units: list[tuple[str, str, bool, bool]] = []

    def visit(body, skipped: bool) -> None:
        for n in body:
            if isinstance(n, (ast.If, ast.Try, ast.With)) or type(n).__name__ == "TryStar":
                for field in ("body", "orelse", "finalbody"):
                    visit(getattr(n, field, []) or [], skipped)
                for h in getattr(n, "handlers", []) or []:
                    visit(h.body, skipped)
            elif isinstance(n, ast.Match):
                for case in n.cases:
                    visit(case.body, skipped)
            elif isinstance(n, ast.ClassDef):
                visit(n.body, skipped or skip_deco(n.decorator_list) or pytestmark_skip(n.body))
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test"):
                start = min([d.lineno for d in n.decorator_list] + [n.lineno])
                src = "".join(lines[start - 1:n.end_lineno])
                units.append((n.name, src,
                              skipped or skip_deco(n.decorator_list) or body_skips(n),
                              asserts(n)))

    visit(tree.body, pytestmark_skip(tree.body))
    return units


def _js_blank(text: str) -> str:
    """`text` with the insides of strings, template literals and comments
    replaced by spaces, same length — so brackets and code can be found."""
    out = list(text)
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j == -1 else j
            out[i:j] = " " * (j - i)
            i = j
        elif c == "/" and text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j == -1 else j + 2
            out[i:j] = [ch if ch == "\n" else " " for ch in text[i:j]]
            i = j
        elif c == "/" and _js_regex_can_start(text, i):
            j = i + 1
            in_class = False
            while j < n and text[j] != "\n":
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == "[":
                    in_class = True
                elif text[j] == "]":
                    in_class = False
                elif text[j] == "/" and not in_class:
                    break
                j += 1
            for k in range(i + 1, min(j, n)):
                out[k] = " "
            i = j + 1
        elif c in "'\"`":
            j = i + 1
            while j < n and text[j] != c:
                if text[j] == "\\":
                    j += 1
                elif c != "`" and text[j] == "\n":
                    break
                j += 1
            for k in range(i + 1, min(j, n)):
                if out[k] != "\n":
                    out[k] = " "
            i = j + 1
        else:
            i += 1
    return "".join(out)


def _js_regex_can_start(text: str, i: int) -> bool:
    """A `/` starts a regex literal where an expression may start: after an
    operator or opening bracket, or `return`/`typeof` (PR #250 review
    round 2: a regex holding a quote, paren or backtick broke the span of the test around it)."""
    # JSX: `</p>` and `<Foo />` are tags, not regexes (PR #250 review round 3).
    if text[i + 1:i + 2] == ">" or text[i - 1:i] == "<":
        return False
    k = i - 1
    while k >= 0 and text[k] in " \t":
        k -= 1
    if k < 0 or text[k] in "(,=:[!&|?{};+-*%~^\n" or text[k - 1:k + 1] == "=>":
        return True
    word = re.search(r"[\w$]+$", text[max(0, k - 20):k + 1])
    return bool(word) and word.group(0) in {
        "return", "typeof", "case", "in", "of", "void", "yield", "await", "delete", "instanceof"}


def _js_close(blank: str, open_at: int) -> int:
    """Index of the `)` matching the `(` at `open_at` in blanked text, or the
    end of the text."""
    depth = 0
    for k in range(open_at, len(blank)):
        ch = blank[k]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                return k
    return len(blank) - 1


_JS_CALL_RE = re.compile(r"(?m)^[ \t]*(?P<x>x?)(?P<kind>it|test|describe)(?P<chain>(?:\.\w+)*)\s*\(")


def _js_test_units(text: str) -> list[tuple[str, str, bool, bool]]:
    """`(title, text, skipped, asserts)` per JS/TS test. A test spans its call
    to the matching `)`; `.each(table)(…)` is followed to its real call. It
    is skipped by `.skip`/`.todo`/`.fixme`, an `x` prefix, or an enclosing
    `describe` that is (PR #250 review)."""
    blank = _js_blank(text)
    calls = []
    matches = list(_JS_CALL_RE.finditer(blank))
    for idx, m in enumerate(matches):
        open_at = m.end() - 1
        close = _js_close(blank, open_at)
        if re.search(r"\.(?:each|skipIf|runIf)$", m.group("chain")):
            nxt = re.match(r"\s*\(", blank[close + 1:])
            if not nxt:
                continue
            open_at = close + 1 + nxt.end() - 1
            close = _js_close(blank, open_at)
        # Backstop, for a TEST only (a describe legitimately holds tests at
        # any indentation): it never reaches past the next call at its own
        # indentation or less, so a misread stays inside one test.
        if m.group("kind") != "describe":
            indent = len(m.group(0)) - len(m.group(0).lstrip(" \t"))
            for later in matches[idx + 1:]:
                if later.start() > close:
                    break
                if len(later.group(0)) - len(later.group(0).lstrip(" \t")) <= indent:
                    close = later.start() - 1
                    break
        skipped = bool(m.group("x") or _JS_SKIP_CHAIN_RE.search(m.group("chain")))
        title = re.match(r"\s*(['\"`])((?:(?!\1)[^\n])*)", text[open_at + 1:])
        calls.append((m.group("kind"), m.start(), close, skipped,
                      title.group(2) if title else f"line {text.count(chr(10), 0, m.start()) + 1}"))
    units = []
    for kind, start, end, skipped, title in calls:
        if kind == "describe":
            continue
        inherited = any(k == "describe" and sk and s <= start and end <= e
                        for k, s, e, sk, _t in calls)
        units.append((title, text[start:end + 1], skipped or inherited,
                      bool(_JS_ASSERT_CODE_RE.search(blank[start:end + 1]))))
    return units


#: `.skipIf`/`.runIf` skip on a condition and `.fails`/`.failing` pass only
#: when the assertion fails: none is evidence, so all fail closed.
_JS_SKIP_CHAIN_RE = re.compile(r"\.(?:skip|todo|fixme|skipIf|runIf|fails|failing)\b")


def _test_units(text: str, path: str, flow_asserts=None) -> list[tuple[str, str, bool, bool]]:
    """`(name, text, skipped, asserts)` per test in one file. A file that is
    not Python or JS/TS (a Maestro flow) is one unit named by its path; it
    asserts as `flow_asserts(path)` says when given — the mobile path's own
    verdict, which counts a flow that delegates (PR #250 review)."""
    suffix = Path(path).suffix
    if suffix == ".py":
        units = _py_test_units(text)
        if units is not None:
            return units
        # Unparseable: one unit that counts for nothing, so each marker in
        # it is REFUSED with the reason rather than called "outside".
        return [(path, text, False, None)]
    if suffix in (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts"):
        return _js_test_units(text)
    asserts = flow_asserts(path) if flow_asserts is not None else bool(_ASSERTS_RE.search(text))
    return [(path, text, False, asserts)]


def _ac_markers(issue_id: str, wt_path: str, test_files: list[str], flow_asserts=None):
    """Read every `<issue_id> AC-<n>` marker in the branch's test files.

    Returns `(named, refused, outside)`: `named` maps an AC number to the
    `file::test` entries of the tests that name it and count; `refused` lists
    `(where, n, why)` for a marker in a test that does not count (skipped, or
    no assertion); `outside` lists `(file, n)` for a marker outside any test.
    """
    marker_re = re.compile(
        # `AC-` must follow the id directly, so `ISSUE-0071` is not `ISSUE-007`.
        r"(?<![\w-])" + re.escape(issue_id) + r"((?:[ \t]*[:,/&]?[ \t]*AC-\d+\b)+)")

    def numbers(text: str) -> list[int]:
        return [int(n) for m in marker_re.finditer(text)
                for n in re.findall(r"AC-(\d+)", m.group(1))]

    named: dict[int, list[str]] = {}
    refused: list[tuple[str, int, str]] = []
    outside: list[tuple[str, int]] = []
    for tf in test_files:
        full = Path(wt_path) / tf
        try:
            text = full.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        text = unicodedata.normalize("NFC", text)
        all_numbers = numbers(text)
        if not all_numbers:
            continue
        in_units: list[int] = []
        for name, unit, skipped, asserts in _test_units(text, tf, flow_asserts):
            where = tf if name == tf else f"{tf}::{name}"
            for n in numbers(unit):
                in_units.append(n)
                if asserts is None:
                    refused.append((where, n, "the file does not parse with this Python"))
                elif skipped:
                    refused.append((where, n, "the test is skipped"))
                elif not asserts:
                    refused.append((where, n, "the test asserts nothing"))
                else:
                    named.setdefault(n, []).append(where)
        for n in in_units:
            if n in all_numbers:   # a nested unit (a test in a test) counts once
                all_numbers.remove(n)
        outside.extend((tf, n) for n in all_numbers)
    return named, refused, outside


def _check_ac_markers(issue_id: str, acs: list[str], named, refused, outside) -> bool:
    """Marker mode of `_check_ac_test_coverage` (ISSUE-195). True = FAIL."""
    import validate_issues
    behavioural = [i for i, ac in enumerate(acs, 1)
                   if validate_issues.process_ac_commands(ac) is None]
    failed = False
    stale = sorted({n for n in named if not 1 <= n <= len(acs)}
                   | {n for _w, n, _y in refused if not 1 <= n <= len(acs)})
    if stale:
        where = sorted({w for n in stale for w in named.get(n, [])}
                       | {w for w, n, _y in refused if n in stale})
        print(f"FAIL: marker(s) name AC number(s) {issue_id} does not have "
              f"(it has {len(acs)}): " + ", ".join(f"AC-{n}" for n in stale)
              + f" in {', '.join(where)}")
        failed = True
    missing = [i for i in behavioural if i not in named]
    if missing:
        print(f"FAIL: {len(missing)} AC item(s) are named by no test that counts "
              f"(a marker `{issue_id} AC-<n>` inside a test that asserts):")
        for i in missing:
            why = [f"{w}: {y}" for w, n, y in refused if n == i]
            print(f"  - AC-{i}: {acs[i - 1].strip()[:80]}"
                  + (f" ({'; '.join(why)})" if why else ""))
        failed = True
    if outside:
        print("NOTE: marker(s) outside any test are not counted: "
              + ", ".join(f"AC-{n} in {f}" for f, n in outside))
    process_named = [i for i in named if 1 <= i <= len(acs) and i not in behavioural]
    if process_named:
        print("NOTE: " + ", ".join(f"AC-{i}" for i in sorted(process_named))
              + " is a process AC — implement/test runs its command; the marker is not needed.")
    if not failed:
        print(f"PASS: every behavioural AC of {issue_id} is named by a test (ISSUE-195):")
        for i in behavioural:
            print(f"  - AC-{i}: {', '.join(named[i])}")
        print("  A marker is the author's claim that the test checks that AC — "
              "review that each named test does.")
    return failed


def _check_ac_test_coverage(issue_id: str, wt_path: str,
                            test_files: list[str],
                            strip_text_of=None, flow_asserts=None) -> bool:
    """Check if AC items have corresponding tests. Returns True if coverage is insufficient.

    Matching strategy: `_ac_keywords` extracts each AC line's keywords (a
    non-Hangul word of 5+ characters, a Hangul word's stem), then the test
    content and test function names are searched for them. An AC with no
    keyword is not compared at all: it is named in a WARN, and this check
    neither passes nor fails on it (ISSUE-178).
    """
    block = _find_issue_block(issue_id)
    if not block:
        return False

    # ISSUE-195: markers, when the branch has any for this issue, decide alone.
    import validate_issues
    acs = re.findall(r"^- \[[ x]\] (.+)$",
                     validate_issues._extract_section(block, "Acceptance Criteria"),
                     re.MULTILINE)
    named, refused, outside = _ac_markers(issue_id, wt_path, test_files, flow_asserts)
    if acs and (named or refused):
        return _check_ac_markers(issue_id, acs, named, refused, outside)
    if outside:
        print("NOTE: marker(s) outside any test are not counted: "
              + ", ".join(f"AC-{n} in {f}" for f, n in outside))
    if acs:
        print(f"WARN: no test names an AC of {issue_id} — the verdict below is by "
              f"keyword match, which an unrelated test can satisfy. Put "
              f"`{issue_id} AC-<n>` inside the test of each AC (ISSUE-195).")

    # Extract AC lines: lines starting with "- [ ]" or "- [x]" or numbered items under AC
    ac_lines = re.findall(r"(?:^[-*]\s+\[.\]\s+|^\s+\d+\.\s+)(.+)", block, re.MULTILINE)
    if not ac_lines:
        return False

    # Read all test content
    test_content = ""
    for tf in test_files:
        full = Path(wt_path) / tf
        if full.exists():
            try:
                piece = full.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if strip_text_of is not None:
                # See the call site: a Maestro command name must not satisfy an
                # AC keyword by itself. The PATH is passed so the caller can
                # strip per file — applying a Maestro vocabulary to a
                # TypeScript or Python source blocked legitimate coverage.
                piece = strip_text_of(piece, tf)
            test_content += piece + "\n"

    test_content_lower = unicodedata.normalize("NFC", test_content).lower()

    # Also extract test function names for matching
    test_func_names = " ".join(
        re.findall(r"(?:def |function |it\(|test\()[\s'\"]*([\w_]+)", test_content_lower)
    )

    # The words of test titles and test function names. A Latin part split off
    # a mixed word (`Gemini가` -> `gemini`) is matched only against these,
    # whole: in the file body `false`, `render` or `expect` is in nearly every
    # JS test (PR #224 review round 2).
    # Titles are read from code, not comments (`/* … */`, `// …`, `# …`),
    # and only from a test call that starts a statement — not one quoted in
    # a string (`"test('…')"`) nor a method of another object (`/x/.test(`)
    # — and not a `.skip`/`.todo`/`.fixme` one, which never runs. A file
    # with a Python skip or xfail marker gives no `def test*` names (PR #224
    # review rounds 3-6). A test nested in `describe.skip(...)` is still
    # read: telling that needs a parser, and an English AC word has matched
    # such a test, or a comment, since 0.13.4.
    # A comment opens at a line start or after whitespace, and `#` before a
    # space: `'src/*.ts'` and `'issue #12'` are not comments (round 7).
    title_source = re.sub(r"(?m)(?:^|(?<=[ \t]))/\*.*?\*/", " ", test_content_lower,
                          flags=re.S)
    title_source = re.sub(r"(?m)(?:^|[ \t])(?://|#(?=[ \t]|$))[^\n]*", "", title_source)
    py_names = ([] if re.search(r"@(?:pytest\.mark\.(?:skip|skipif|xfail)|unittest\.skip)",
                                title_source)
                else re.findall(r"\bdef (test\w*)", title_source))

    def _titles(names: str, chain_stop: str) -> list[str]:
        return re.findall(
            r"""(?m)(?:^|[;{}(),>])[ \t]*(?:""" + names + r""")(?:\.(?!"""
            + chain_stop + r""")\w+)*\(\s*(['"`])((?:(?!\1)[^\n])*)""", title_source)

    titles = [t for _, t in _titles("it|test|describe", r"skip\b|todo\b|fixme\b")] + py_names
    title_words = set(re.findall(r"[^\W_\uac00-\ud7a3]+", " ".join(titles)))
    # The titles of tests only, for the common-stem rule below: a grouping
    # title (`describe('결과 확인')`, `test.describe(…)`) names no behaviour
    # (round 4).
    test_titles = ([t for _, t in _titles("it|test", r"skip\b|todo\b|fixme\b|describe\b|step\b")]
                   + py_names)

    uncovered = []
    unchecked = []
    unmatched = []
    process = []
    for ac in ac_lines:
        # ISSUE-196: a process AC is satisfied by implement/test RUNNING its
        # command, never by its words appearing in a test.
        if validate_issues.process_ac_commands(ac) is not None:
            process.append(ac.strip()[:80])
            continue
        keywords = _ac_keywords(ac)
        old = _ac_old_keywords(ac)
        if not keywords and not old:
            # Not "covered": nothing was compared. Said so, because a skip
            # that prints nothing reads as coverage (ISSUE-178).
            unchecked.append(ac.strip()[:80])
            continue

        if old:
            # An AC main could FAIL is decided by main's keywords, plus the
            # stems of those words (`비밀번호면` -> `비밀번호`) — never by the
            # short stems of its other words, which would cover it by chance
            # (`오류` in a comment), nor with main's keywords pushed past the
            # 7-keyword cap (PR #220 review round 5).
            # Only a word that is all Hangul gives its stem: `api요청을`'s
            # `요청` is a fragment main never searched (PR #220 review round 6).
            keywords = old[:7] + [k for w in old[:7]
                                  if re.fullmatch(r"[\uac00-\ud7a3]+", w)
                                  for k in _ac_keywords(w) if k != w]
            # A word that mixes the two (`Gemini가`) gives its non-Hangul part
            # under `_ac_keywords`' 5-character rule (`gemini`), never its
            # Hangul part, and only a part with a letter in it (`10000원`'s
            # `10000` is in every `jest.setTimeout(10000)`). It is matched
            # whole against test titles and test names only (ISSUE-185, PR
            # #224 review). Only keywords are added, so no PASS becomes a FAIL.
            title_keywords = {k for w in old[:7]
                              if re.search(r"[\uac00-\ud7a3]", w)
                              and not re.fullmatch(r"[\uac00-\ud7a3]+", w)
                              for k in _ac_keywords(w)
                              if not re.search(r"[\uac00-\ud7a3]", k)
                              and re.search(r"[^\W\d_]", k)}
        else:
            title_keywords = set()

        # Check if any keyword appears in test content or test function names
        found = {kw for kw in keywords
                 if kw in test_content_lower or kw in test_func_names}
        found |= title_keywords & title_words
        # An advisory (stem-matched) AC is not matched by its common stems
        # alone (`확인`, `표시`): they are in some comment of nearly every
        # test file. Two of them in ONE test title count (`확인 창 표시` for
        # `확인 창을 표시한다`), and so does any match when the AC has
        # nothing but common stems (ISSUE-184, PR #224 review round 3). This
        # only decides a WARN.
        if (not old and not (found - _HANGUL_COMMON_STEMS)
                and set(keywords) - _HANGUL_COMMON_STEMS
                # Two distinct stems on two WORDS of one title: `성공적` holds
                # `성공` and `성공적`, one word (round 6); `확인 후 확인됨` is
                # one stem (round 7).
                and not any(len({min((k for k in found if w.startswith(k)), key=len)
                                 for w in re.findall(r"[^\W_]+", t)
                                 if any(w.startswith(k) for k in found)}) >= 2
                            for t in test_titles)):
            found = set()

        if not found:
            if old:
                uncovered.append(ac.strip()[:80])
            else:
                # Advisory only. Before ISSUE-178 this AC had no keyword and
                # passed; a FAIL now would block a Korean AC whose tests are
                # in English — work main let through (PR #220 review).
                unmatched.append(ac.strip()[:80])

    if process:
        print(f"NOTE: {len(process)} process AC item(s) are not matched against "
              f"the tests — implement/test runs their commands (ISSUE-196):")
        for ac in process[:5]:
            print(f"  - {ac}")

    if unmatched:
        print(f"WARN: {len(unmatched)} AC item(s) share no word with the tests:")
        for ac in unmatched[:5]:
            print(f"  - {ac}")
        print("  Advisory: this AC was matched by its Korean stems, which the "
              "check does not block on. Confirm a test covers it.")

    if unchecked and len(unchecked) == len(ac_lines) - len(process):
        # Not a FAIL: before ISSUE-178 these ACs were skipped and the gate
        # passed, and blocking them now would block work main lets through.
        # The PASS that follows has to be read as silent on ACs, so say so.
        print(f"WARN: none of the {len(ac_lines) - len(process)} AC item(s) could be checked "
              f"against the tests — the PASS below says NOTHING about AC "
              f"coverage.")
    if unchecked:
        print(f"WARN: {len(unchecked)} AC item(s) could not be checked against "
              f"the tests — no word to match, so this check does not vouch "
              f"for them:")
        for ac in unchecked[:5]:
            print(f"  - {ac}")
        print("  Its verdict ignores them. Confirm by hand that a test "
              "covers each one.")

    if uncovered:
        print(f"FAIL: {len(uncovered)} AC item(s) have no corresponding test coverage:")
        for ac in uncovered[:5]:
            print(f"  - {ac}")
        print("  Each AC must map to at least one test case.")
        return True

    return False


# ── the canonical interpreter, for this file's blocking gates (ISSUE-126) ──
#
# ISSUE-118 stopped `verify_gates.py` shelling bare `python3`; this file was
# out of its scope and kept doing so at twelve call sites, four of them on
# BLOCKING paths — `implement/red`, `implement/test` (via the coverage helper)
# and `ship/smoke`. A blocking verdict therefore still depended on ambient
# PATH: measured on one host, `tests/test_spec_gate.py` is 5 failed / 77 passed
# under `/opt/homebrew/bin/python3` (3.14.7) and 83 passed under the canonical
# 3.11.13, and `docs/sprint_state.md` records that exact signature as a
# post-merge smoke failure an orchestrator had to override.
#
# The resolver is IMPORTED from `verify_gates`, never re-typed: it is memoised
# there (resolution is not idempotent — probing the `uv` candidate creates
# `.venv`) and this repo's standing lesson is that a duplicated oracle drifts.


def _issue_platform(issue_id: str) -> str:
    """The issue's `Platform:` field, lowercased, defaulting to ``web``.

    This file read no `Platform` field at all before ISSUE-146 — verified by
    grep. The default is `web`, i.e. the stricter pre-ISSUE-146 rule, because
    the 147 issues that predate the field carry none: a `mobile` default would
    silently relax every one of them.
    """
    block = _find_issue_block(issue_id)
    if block is None:
        return "web"
    raw = (_extract_field(block, "Platform") or "web").strip().lower()
    # The FIRST token, stripped of backticks. `templates/issues.md` documents
    # this field as "`web` (default) | `mobile` (React Native/Expo) |
    # `desktop` (Electron/Tauri)", and an author who copies that writes
    # `- Platform: mobile (React Native/Expo)`. Strict equality rejected it —
    # measured, that value and `` `mobile` `` and `Mobile (Expo)` all fell
    # through to the web rule and failed an asserting flow, which is the exact
    # defect this issue exists to fix surviving for the most template-shaped
    # value.
    token = raw.replace("`", "").split("(")[0].split(",")[0].split()
    return token[0] if token else "web"


#: The cells a human wrote as a NEGATIVE. This set no longer decides whether
#: the rule relaxes — `read_gate_config`'s own answer does, because whatever it
#: reads as disabled is what will not run. What this set decides is whether the
#: relaxation is SILENT: `read_gate_config` computes
#: `enabled = raw in ("yes","true","1")`, so an empty cell, `maybe`, `TBD`, an
#: unfilled `[yes/no]` or `on` all turn the gate off, and an author who wrote
#: one of those probably did not mean to. Those get a sentence naming the cell
#: and asking which they meant; an explicit `no` does not need one.
#:
#: An earlier version of this comment said "an override turns a gate OFF only
#: by saying so", which was the rule BEFORE the checkpoint was made to follow
#: the runner — keying on a second, wider yes-vocabulary put the two into
#: disagreement, and `| e2e-mobile | on | no |` made the gate skip while the
#: checkpoint blocked, with no WARN at all.
_EXPLICIT_OFF = frozenset({"no", "false", "0", "off", "disabled"})

#: Platforms with no e2e gate at all. `GATE_REGISTRY` has `e2e-web` and
#: `e2e-mobile`; `PLATFORM_GATES` has no `desktop` key.
_NO_E2E_GATE = frozenset({"desktop"})

#: Returned instead of a gate name when no gate exists for the platform. The
#: first version returned the SENTENCE "no e2e gate exists for Platform:
#: desktop" into the slot the caller interpolates as a gate name, producing
#: "`no e2e gate exists for Platform: desktop` is disabled in
#: docs/test_plan.md's Gate Overrides" for a project with no such file — which
#: is the exact false assertion `_EXPLICIT_OFF` was written to remove, and
#: "re-enable `no e2e gate exists …`" is unactionable.
_NO_GATE = "<no-e2e-gate>"


def _e2e_gate_disabled(platform: str, project_path: str | Path) -> str | None:
    """The Gate Overrides row that disables this platform's e2e gate, or None.

    SPEC-146 Option B. `docs/test_plan.md` can say `e2e-mobile | no`, and the
    checkpoint then demanded an e2e file that no gate would ever execute — a
    control blocking legitimate work, which this project's rules forbid
    outright.

    Fails CLOSED in every uncertain case: an absent `verify_gates`, an
    unparseable `docs/test_plan.md`, or an unrecognised platform all return
    None, which leaves the rule at its stricter pre-ISSUE-146 behaviour. A
    relaxation reached by accident is the one outcome this must not produce,
    because the relaxation is what lets a UI issue ship with no e2e artefact.
    """
    if platform in _NO_E2E_GATE:
        # There is no `e2e-desktop` gate. `GATE_REGISTRY` has `e2e-web` and
        # `e2e-mobile` only, and `PLATFORM_GATES` has no `desktop` key — so a
        # desktop UI issue was blocked on an artefact ZERO gates execute, and
        # the refusal's own advice was to change `Platform` to `mobile`.
        # Replayed literally, that advice worked: the issue then passed with a
        # Maestro flow for an Electron app. An engine whose remediation is
        # "mislabel your platform" is worse than no advice.
        #
        # Same answer as a disabled gate, for the same reason: demanding a file
        # nothing will run is blocking work nothing can verify.
        return _NO_GATE
    if platform not in ("web", "mobile"):
        return None
    gate = f"e2e-{platform}"
    try:
        import verify_gates
    except ImportError:
        print(f"WARN: verify_gates unavailable — could not read Gate "
              f"Overrides, so the e2e requirement for {gate} stays in force")
        return None
    try:
        # The WORKTREE's `docs/test_plan.md`, not the repo root's. The gate
        # itself is run against the worktree (`_run_verify_gates(str(wt))`), so
        # reading the root's copy here answered about a different file:
        # measured, a branch that re-enabled the gate in its own worktree still
        # got the WARN saying "nothing would run one", and a branch that
        # disabled it could not take effect until merged.
        config = verify_gates.read_gate_config(Path(project_path))
    except Exception as exc:  # noqa: BLE001 - any parse failure fails closed
        print(f"WARN: could not read Gate Overrides ({exc}) — the e2e "
              f"requirement for {gate} stays in force")
        return None
    # A row that looks like an override and was not parsed as one. It is NOT
    # honoured — see `read_gate_config` — but the author who wrote it is told,
    # because the alternative is a blocking refusal with no mention that their
    # row was ignored.
    for row in (config.get("gate_override_malformed") or []):
        print(f"WARN: docs/test_plan.md's Gate Overrides has a row this kit "
              f"cannot read and has IGNORED: `{row}`. A row needs at least "
              f"three columns — `| gate | enabled | blocking |`. The gate's "
              f"setting is unchanged, so the e2e requirement still applies.")

    override = (config.get("gate_overrides") or {}).get(gate) or {}
    if override.get("enabled") is not False:
        return None
    # FOLLOW THE RUNNER. `read_gate_config` is the parse `run_applicable_gates`
    # itself uses, so whatever it calls disabled is what will not run — and
    # demanding an artefact nothing will execute is the block SPEC-146 Option B
    # exists to remove. Keying on a second, WIDER yes-vocabulary put the
    # checkpoint and the runner into disagreement: measured, `| e2e-mobile | on
    # | no |` made `read_gate_config` report the gate disabled (it skips with
    # "Disabled by gate_overrides") while this function returned None and the
    # checkpoint BLOCKED, with no WARN at all because `on` was on the
    # recognised-yes list.
    #
    # An unrecognised cell still gets its own sentence, because `[yes/no]`
    # left unfilled reads as "off" to the runner and the author should know.
    # Backticks stripped, like `_issue_platform` already does for `Platform:`
    # and `_APP_ID_RE` does for a quoted `appId`. `| e2e-mobile | `no` | yes |`
    # is how this repository's own prose writes a literal value, and it was
    # read as unrecognised: the author wrote `no`, the gate correctly skipped,
    # and the checkpoint then told them "Write `yes` or `no` to say which you
    # meant". A module that concedes decoration twice cannot decline it here
    # and then blame the author for being unclear.
    raw = str(override.get("enabled_raw", "")).strip().strip("`'\"").lower()
    if raw not in _EXPLICIT_OFF:
        print(f"WARN: docs/test_plan.md's Gate Overrides row for {gate} has "
              f"Enabled={raw!r}, which `read_gate_config` reads as DISABLED "
              f"because it is not an explicit yes. The gate will not run, so "
              f"the e2e requirement is relaxed. Write `yes` or `no` to say "
              f"which you meant.")
    return gate


def _integration_gate_disabled(project_path: str | Path) -> bool:
    """True only when the worktree's Gate Overrides disables `integration`.

    ISSUE-193. The `tests-written` advice to add an `integration/` directory
    is pointless for a project that turned that gate off. Read with the
    runner's own parse (`read_gate_config`), from the WORKTREE's plan, like
    `_e2e_gate_disabled`. Any failure returns False, which keeps the advice:
    it is a WARN, so the old behaviour is the safe one.
    """
    try:
        import verify_gates
        config = verify_gates.read_gate_config(Path(project_path))
    except Exception:  # noqa: BLE001 - fall back to the existing advice
        return False
    override = (config.get("gate_overrides") or {}).get("integration") or {}
    return override.get("enabled") is False


def _npm_watch_mode_refusal(project: str | Path) -> str | None:
    """Imported from `verify_gates`, never re-typed.

    Same reason as `_pytest_prefix`: a duplicated oracle drifts, and this one
    decides a BLOCKING refusal over a measured set that must not widen by
    accident. Returns None when `verify_gates` is unavailable, which keeps a
    checkout missing the sibling working exactly as it does today rather than
    refusing everything — the fallback direction that cannot block.
    """
    try:
        import verify_gates
    except ImportError:
        # Say so. `_pytest_prefix` returns provenance that names the fallback
        # and `_run_verify_gates` prints `WARN: verify_gates.py not available`;
        # this one turned a blocking safety check off with no trace, and the
        # test pinned the silence by asserting only the return value.
        print("WARN: verify_gates unavailable — the watch-mode preflight did "
              "not run, so a watch `scripts.test` will consume the full test "
              "timeout instead of being refused")
        return None
    if project is None:
        return None
    return verify_gates.npm_watch_mode_refusal(Path(project))


def _pytest_prefix(project: str | Path, *, gate: str) -> tuple[list[str], str, str]:
    """``(argv_prefix, provenance, refusal)`` for one blocking pytest run.

    `argv_prefix` goes in front of ``-m pytest …``. When `refusal` is
    non-empty the caller must REFUSE rather than run anything: a declared
    canonical environment that cannot be constructed means the gate could not
    establish its subject, and testing a different subject is the defect
    ISSUE-118 exists to prevent.

    Falls back to bare ``python3`` — with provenance saying so — when
    `verify_gates` cannot be imported. That keeps this file's gates working in
    a checkout where the sibling is missing, which is strictly better than a
    crash, and the provenance makes the fallback visible rather than silent.
    """
    try:
        import verify_gates
    except ImportError:
        return (["python3"], "PATH python3 (verify_gates unavailable)", "")
    interp = verify_gates.resolve_interpreter(Path(project))
    if not interp.refusal:
        return (list(interp.argv), interp.provenance, "")

    # The declared environment could not be constructed. REFUSING here was the
    # first version of this fix and the PR #169 review measured it as an ADDED
    # REFUSAL — three project shapes that `main` runs and this branch blocked,
    # at `implement/red`, which is NOT in `ADVISORY_PHASES` and so has no
    # override:
    #
    #   pyproject + `.venv` without pytest, no lockfile   main PASS -> branch FAIL
    #   pyproject + non-executable `.venv/bin/python`      main PASS -> branch FAIL
    #   pyproject + dangling `.venv/bin/python`            main PASS -> branch FAIL
    #
    # The first is an ordinary pip/requirements project whose `.venv` is simply
    # not what runs its tests. Blocking legitimate work is the one direction a
    # declaration may never license, and the justification the first version
    # gave — "the same choice `verify_gates`' unit gate makes" — understated
    # the cost, because that gate is blocking only when `test_plan.md` carries
    # a High/Critical risk flow.
    #
    # So the declared environment is preferred and its failure is DEGRADED, not
    # refused: fall back to PATH `python3` with the reason stated. That is
    # exactly ISSUE-118's own chosen mitigation — visibility rather than
    # prohibition, with the residual carried by ISSUE-123 — and it adds no new
    # false pass, because PATH `python3` is what every one of these shapes
    # already ran on.
    fallback = _run(["python3", "-c", "import pytest, sys; print(sys.version.split()[0])"],
                    timeout=60, cwd=str(project))
    if fallback.returncode == 0:
        version = (fallback.stdout or "").strip().splitlines()
        shown = version[-1] if version else "unknown"
        return (
            ["python3"],
            f"PATH python3 (Python {shown}) — DEGRADED: {interp.refusal}; "
            f"{interp.provenance}",
            "",
        )

    # Neither the declared environment nor PATH can run pytest, so there is no
    # interpreter to answer the question with. Refusing here blocks nothing
    # that could have run.
    return ([], interp.provenance, f"{gate}: {interp.refusal} (and PATH python3 cannot run pytest)")


def _print_interpreter(provenance: str) -> None:
    """Report which interpreter produced a verdict, on every status.

    These verifiers print their own PASS/FAIL lines rather than building a
    `GateResult`, so ISSUE-118's provenance field does not reach them — a
    reader seeing `FAIL: post-merge smoke` otherwise gets no hint that the
    answer depends on PATH order between two unrelated Python installs.
    """
    if provenance:
        print(f"  interpreter: {provenance}")


_PYTEST_SUMMARY_RE = re.compile(r"^(?:FAILED|ERROR)\s+(\S+)", re.MULTILINE)
_PYTEST_SUMMARY_HEADER = "short test summary info"
# pytest's terminal counts line: `1 failed, 1 passed in 0.01s`, `1 error in
# 0.06s`, `2 errors in 0.03s`. Measured forms, pytest 8.3.4 and 9.0.3.
_PYTEST_FAILURE_COUNT_RE = re.compile(r"\b\d+\s+(?:failed|error|errors)\b")


def _blamed_test_files(output: str) -> list[str]:
    r"""Every test file the runner's summary blamed, in order, deduplicated.

    Oracle: pytest's "short test summary info" section (requested explicitly with
    ``-rfE`` so the format does not depend on the project's ``addopts``), whose
    lines are ``FAILED <nodeid> - <msg>`` for failures and ``ERROR <path>`` for
    collection errors. Both forms were measured against pytest 8.3.4 and 9.0.3,
    not assumed. Scope is deliberately NOT applied here: the caller needs "did
    the runner blame anything at all" as well as "did it blame the branch", and
    both questions are answered off this one parse rather than a second oracle.

    **This parse is a refusal FILTER, not evidence.** SPEC-103 declines the
    attribution property outright: the oracle is a human-readable stream that
    the subject under test, and the project configuration that runs it, may
    extend after the oracle has finished speaking, so no parse position is a
    fixed point. Measured forgery writers include ``conftest``'s
    ``pytest_unconfigure``, an ``atexit`` handler and ``os.write(1)`` from one,
    all of which land AFTER pytest's own summary. Whatever this returns may
    only ever REMOVE a PASS — see ``docs/specs/SPEC-103.md``.

    ISSUE-120 note: this parses an UNKNOWN token, because it has no scope to
    whitelist against — the caller needs "did the runner blame anything at
    all". So it cuts the payload at the measured delimiters instead of grabbing
    `\S+`, which truncated a spaced path and made the refusal print
    `pytest blamed: tests/my`. Keeping the old grab here would have left two
    parsers of one oracle, drifted — which is what the PR #165 review found.
    """
    blamed: list[str] = []
    for payload in _PYTEST_SUMMARY_PAYLOAD_RE.findall(output):
        path = payload.split("::", 1)[0].split(" - ", 1)[0].rstrip()
        if path and path not in blamed:
            blamed.append(path)
    return blamed


# The summary line with its payload left WHOLE — no `\S+` token grab. Paired
# with `_SUMMARY_DELIMITERS` below, this is an occurrence-whitelist over paths
# the gate already knows, which is what ISSUE-120 needs and what review lesson
# 8 prescribes: match KNOWN values as whole tokens rather than parsing an
# unknown whitespace-delimited one.
_PYTEST_SUMMARY_PAYLOAD_RE = re.compile(r"^(?:FAILED|ERROR)\s+(.*)$", re.MULTILINE)

# What may follow a path in pytest's summary, measured at 8.3.4 and 9.0.3:
#   'FAILED tests/my dir/test_spaced.py::test_fails - assert 1 == 2'
#   'ERROR tests/plain/test_err.py'
# so the path is either the whole payload, or is followed by the nodeid
# separator, or by the message separator. A BARE space is deliberately NOT a
# delimiter: pytest never emits one there, and admitting it would let a scoped
# path that is a space-separated prefix of a longer blamed path match it.
_SUMMARY_DELIMITERS = ("::", " - ")


#: SGR colour codes (`ESC[1m`, `ESC[22m`): jest wraps every summary token in
#: them when colour is forced, which the RED leg's own FORCE_COLOR may do.
_SGR_RE = re.compile(r"\x1b\[[0-9;]*m")
#: Lines jest (30.5.2) and vitest (4.1.10) print when they ran no test
#: (SPEC-179). Line-anchored, after SGR codes are stripped. A suite that
#: failed to LOAD is not one of them: a test importing a module not yet
#: written is a genuine RED, as a collection error is on the pytest leg
#: (PR #221 review) — jest's `Tests: 0 total` beside `Test Suites: 1
#: failed`, and vitest's `Tests  no tests` beside `Test Files  1 failed`,
#: are excused by the failed-suite count below.
#: mocha's own two statements that it ran no test (measured, 10.8.2 and
#: 12.0.3; ISSUE-135): `Error: No test files found` (optionally `: "<spec>"`)
#: when no spec matched, and `✖ ERROR: … Could not load reporter` when the
#: configured reporter does not load. No other `✖ ERROR:` start-up line is
#: read: a `--require`d setup file that fails on code the branch has not
#: written yet prints one too (`Cannot find module`, `does not provide an
#: export named`, a ts-node `TSError`), and that is RED (PR #229 review; the
#: ambiguity ISSUE-187 carries for vitest). A test file that fails to LOAD
#: prints ` Exception during run:` instead and stays RED, as on jest and
#: vitest.
#: Both are read only when `scripts.test` is ONE mocha command: beside
#: another command (`mocha 'unit/**'; playwright test`) the other one may
#: have failed the branch's test without a line the kit reads. And mocha
#: prints the first with no stack: the same words followed by an `    at`
#: line are an uncaught error from the code under test (PR #229 round 2).
_MOCHA_NO_RUN = (r"Error: No test files found(?::[^\n]*)?$(?!\n[ \t]+at )"
                 r"|\u2716 ERROR:[^\n]*Could not load reporter")
_MOCHA_NO_RUN_LINE_RE = re.compile(
    r"^[ \t]*(?:" + _MOCHA_NO_RUN + r")[^\n]*$", re.MULTILINE)
#: A file jest and vitest both run as an ENTRY by default, so a failure in
#: it is printed under its own name.
_RUNNER_ENTRY_RE = re.compile(r"\.(?:test|spec)\.[cm]?[jt]sx?$")
#: Summaries of a run that did not run every file (`--bail`): jest's `N of
#: M total`, and a vitest `Test Files` line whose counts do not add up to
#: the total in brackets (measured, jest 30.5.2 and vitest 4.1.10).
_JEST_PARTIAL_RUN_RE = re.compile(
    r"\bTest Suites:[^\n]*\b[0-9]+ of [0-9]+ total\b")
_VITEST_FILES_LINE_RE = re.compile(
    r"\bTest Files[ \t]+([^\n(]*)\(([0-9]+)\)")
_NO_TEST_RAN_RE = re.compile(
    r"^[ \t]*(?:Tests:[ \t]+0 total"
    r"|\u25cf[ \t]+Validation Error"
    r"|No tests found, exiting with code"
    r"|Test Files[ \t]+no tests"
    r"|No test files found, exiting with code"
    r"|" + _MOCHA_NO_RUN + r")",
    re.MULTILINE)
#: Evidence that a test or a vitest test FILE failed, from any runner a
#: workspace may mix in: jest/vitest `Tests … N failed`, vitest `Test Files
#: N failed`, mocha `N failing`, TAP / node:test `# fail N` (PR #221 review
#: round 4). Each prints the count first. Not line-anchored for the
#: summaries: one anywhere, a monorepo-prefixed line included, keeps
#: 0.13.4's verdict — the direction that refuses less.
_A_TEST_FAILED_RE = re.compile(
    # vitest `--typecheck`'s `Type Errors  N failed` (4.1.10 source): a test
    # naming a type not written yet is RED (PR #226 review round 2).
    r"\b(?:Tests:?|Test Files|Type Errors)[ \t]+[1-9][0-9]* failed\b"
    r"|^[ \t]*[1-9][0-9]* failing\b|^#[ \t]*fail[ \t]+[1-9]"
    # node:test's default `spec` reporter (PR #221 review round 5)
    r"|^[ \t]*\u2139[ \t]+fail[ \t]+[1-9]"
    # ava `1 test failed`, TAP `not ok 1` but not a `# TODO`/`# SKIP` one,
    # which TAP does not count (SPEC-180, PR #223 review round 2)
    r"|^[ \t]*[1-9][0-9]* tests? failed\b"
    r"|^not ok [0-9]+(?![^\n]*#[ \t]*(?i:todo|skip)\b)", re.MULTILINE)
#: vitest's unhandled errors. Not a failure count: a broken config prints it
#: beside `Tests  no tests` (measured), so it must not excuse a no-run. It
#: only stops an all-pass refusal, since the error may come from the
#: missing implementation (SPEC-180).
_VITEST_ERRORS_RE = re.compile(r"^[ \t]*Errors[ \t]+[1-9][0-9]* errors?\b", re.MULTILINE)
#: A jest test file that loaded and DEFINES no test prints this once and
#: counts as a failed suite. When every failed suite in every summary is
#: such a file, and nothing failed, no test ran (PR #221 review rounds 2-4);
#: a failed suite beyond them — a file importing a module not written yet —
#: is RED, and with no suite count to compare the verdict is 0.13.4's.
#: vitest's `No test found in suite` repeats per describe block, so it
#: cannot be counted against files and is not read.
_EMPTY_SUITE_RE = re.compile(
    r"^[ \t]*Your test suite must contain at least one test", re.MULTILINE)
_JEST_FAILED_SUITES_RE = re.compile(r"\bTest Suites:[ \t]+([1-9][0-9]*) failed\b")
#: One line per run that FAILED without a failing test, for the workspace
#: count in `_npm_red_refusal`: a jest run with a summary prints one `Test
#: Suites: N failed` line (counted there, which covers its `Tests: 0 total`
#: and its empty files), one without prints `No tests found` or a
#: Validation Error. `… exiting with code 0` is a `--passWithNoTests` run
#: that succeeded, so it explains no failed package (PR #223 review rounds
#: 3 and 4).
_FAILED_NO_RUN_RE = re.compile(
    # A `Tests: 0 total` that is not the second line of a `Test Suites:`
    # summary (that one is counted by its suites line) (round 6).
    r"(?<!total\n)^[ \t]*Tests:[ \t]+0 total"
    # npm 11.5.2 `run.js` (and 8/9 `run-script.js`) prints a package with
    # no such script as a failed workspace: it ran no test (round 6).
    r"|^npm (?:error|ERR!)[ \t]+Missing script:"
    r"|^[ \t]*(?:\u25cf[ \t]+Validation Error"
    r"|No tests found, exiting with code [1-9]"
    # vitest 4.1.10 prints it on a run that failed to load its environment
    # (exit 1, `--passWithNoTests` or not); a `--passWithNoTests` run with no
    # test prints `Test Files  1 passed` or `… exiting with code 0`
    # (measured, PR #223 review round 5).
    r"|Test Files[ \t]+no tests"
    r"|No test files found, exiting with code [1-9]"
    r"|" + _MOCHA_NO_RUN + r")", re.MULTILINE)


#: A jest (`Tests:       1 passed, 1 total`) or vitest (`Tests  1 passed
#: (1)`) summary that counts a test and no failed one (SPEC-180): passed,
#: or — every test skipped or todo — `Tests:       1 skipped, 1 total`,
#: `Tests  1 skipped (1)` (ISSUE-186).
_ALL_PASSED_RE = re.compile(
    r"^[ \t]*Tests:?[ \t]+(?![^\n]*\bfailed\b)[^\n]*?"
    r"\b[1-9][0-9]* (?:passed|skipped|todo)\b[^\n]*",
    re.MULTILINE)
_A_TEST_PASSED_RE = re.compile(r"\b[1-9][0-9]* passed\b")
#: jest's own statement that a coverage threshold failed the run, as
#: `@jest/reporters` prints it: 30.5.2 `Coverage for K (N%) does not meet
#: "G" threshold (T%)`, 29.7.0 `"G" coverage threshold for K (T%) not met:
#: N%`, and in both `Uncovered count for K (N) exceeds G threshold (T)` and
#: `Coverage data for G was not found.` (read from the 29.7.0 and 30.5.2
#: sources). An all-pass summary is refused only beside one of these —
#: positive evidence of a non-test exit cause, since an all-pass summary
#: alone may sit beside another runner's failure the kit does not read
#: (PR #223 review). jest prints a run's messages together, so a block of
#: consecutive lines is one run.
_JEST_COVERAGE_LINE = (
    r"Jest: (?:Coverage for [^\n]* does not meet \"[^\"\n]*\" threshold"
    r"|\"[^\"\n]*\" coverage threshold for [^\n]* not met"
    r"|Uncovered count for [^\n]* exceeds [^\n]* threshold"
    r"|Coverage data for [^\n]* was not found)[^\n]*")
_JEST_COVERAGE_MISSED_RE = re.compile(
    r"^" + _JEST_COVERAGE_LINE + r"(?:\n" + _JEST_COVERAGE_LINE + r")*", re.MULTILINE)
#: vitest's statement of the same, as its coverage base provider prints it
#: (read from the 4.1.10 source, `vitest/dist/chunks/coverage.*.js`; 5.1.2
#: measured): `ERROR: Coverage for K (N%) does not meet global threshold
#: (T%)`, a glob's name quoted in place of `global`, and for a negative
#: threshold `ERROR: Uncovered K (N) exceed global threshold (T)`, each
#: with ` for <file>` under `perFile` (ISSUE-186). One run's lines are
#: consecutive, as jest's are. istanbul's own check (nyc, c8) prints the
#: same wording, so the line does not prove vitest printed it: a passing
#: vitest beside a failing runner the kit does not read under nyc is
#: refused (accepted, SPEC-180's 2026-12-31 amendment).
_VITEST_COVERAGE_LINE = (
    r"ERROR: (?:Coverage for [^\n]* does not meet|Uncovered [^\n]* exceed)"
    r" (?:global|\"[^\"\n]*\") threshold \([^\n]*")
_VITEST_COVERAGE_MISSED_RE = re.compile(
    r"^" + _VITEST_COVERAGE_LINE + r"(?:\n" + _VITEST_COVERAGE_LINE + r")*", re.MULTILINE)


def _coverage_message(text: str) -> str:
    """The first coverage-threshold line an all-pass refusal read, quoted
    rather than attributed: `Jest: …` names its runner, `ERROR: …` may be
    vitest's or istanbul's (PR #226 review)."""
    found = [m for r in (_JEST_COVERAGE_MISSED_RE, _VITEST_COVERAGE_MISSED_RE)
             if (m := r.search(text))]
    return min(found, key=lambda m: m.start()).group(0).split("\n")[0].strip()
#: npm names each workspace package whose script failed: npm 10/11 `npm
#: error workspace a@1.0.0` (measured), npm 8/9 `npm ERR!   in workspace:
#: a@1.0.0` (read from the 8.19.4 and 9.9.4 sources). When more packages
#: failed than printed a no-run marker or a missed coverage threshold, one
#: failed in a format the kit may not read, so no refusal applies
#: (ISSUE-181, PR #223 review round 2).
_NPM_FAILED_WORKSPACE_RE = re.compile(
    r"^npm (?:error|ERR!)[ \t]+(?:in workspace:|workspace)[ \t]+(\S+)", re.MULTILINE)


#: The test files jest and vitest name as failed (SPEC-135; measured, jest
#: 30.5.2 and vitest 4.1.10, colour on and off). jest: `FAIL tests/a.test.js`
#: on a line of its own, optionally after a project's display name (kept
#: in what is captured) and before a `(1.2 s)` duration. vitest: ` FAIL  tests/a.test.js > name`, or
#: `… [ tests/a.test.js ]` for a file that failed to load, optionally after
#: a `|project|` label. Neither runner prints a line for a file that PASSED
#: in a multi-file run, so only the failed set can be read.
_JEST_FAILED_FILE_RE = re.compile(
    # The rest of the line, display name and spaces in the path included
    # (PR #229 review: `FAIL tests/my feature.test.js`). ` > ` and ` [ `
    # mark vitest's line, which the next pattern reads.
    r"^[ \t]*FAIL[ \t]+((?:(?! > | \[ )[^\n])+?\.[A-Za-z0-9]+)"
    r"(?:[ \t]+\([^)\n]*\))?[ \t]*$", re.MULTILINE)
_VITEST_FAILED_FILE_RE = re.compile(
    r"^[ \t]*FAIL[ \t]+(?:\|[^|\n]*\|[ \t]+)?(\S+\.[A-Za-z0-9]+)[ \t]+(?:>|\[)",
    re.MULTILINE)
_VITEST_FAILED_FILES_RE = re.compile(r"\bTest Files[ \t]+([1-9][0-9]*) failed\b")
#: Failure evidence that names no file: mocha, TAP, node:test, ava, and
#: vitest's type errors. Beside one of these the failed set is not complete.
_UNNAMED_FAILURE_RE = re.compile(
    r"\bType Errors[ \t]+[1-9][0-9]* failed\b"
    r"|^[ \t]*[1-9][0-9]* failing\b|^#[ \t]*fail[ \t]+[1-9]"
    r"|^[ \t]*\u2139[ \t]+fail[ \t]+[1-9]"
    r"|^[ \t]*[1-9][0-9]* tests? failed\b"
    r"|^not ok [0-9]+(?![^\n]*#[ \t]*(?i:todo|skip)\b)", re.MULTILINE)


def _stem(path: str) -> str:
    """A path's file name without its last extension, so `tests/a.test.ts`
    and a compiled `dist/tests/a.test.js` are the same test file."""
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[0] if "." in name else name


def _npm_failed_files(output: str) -> list[str] | None:
    """Every test file the run's output names as failed, or None when that
    set cannot be read COMPLETELY (SPEC-135).

    Complete means: jest's `Test Suites: N failed` and vitest's `Test Files
    N failed` counts add up to the number of distinct files named, no
    failure evidence of a kind that names no file is present (mocha, TAP,
    node:test, ava, vitest type errors or unhandled errors), every summary
    is of a run that ran all its files (no `--bail`), and npm named no more
    failed workspace packages than there are failing summaries.
    Anything else — a custom reporter, a monorepo prefix, the same relative
    path failing in two packages — is None, and the caller keeps its
    verdict."""
    text = _SGR_RE.sub("", output)
    suites = [int(n) for n in _JEST_FAILED_SUITES_RE.findall(text)]
    files = [int(n) for n in _VITEST_FAILED_FILES_RE.findall(text)]
    expected = sum(suites) + sum(files)
    if not expected:
        return None
    if _UNNAMED_FAILURE_RE.search(text) or _VITEST_ERRORS_RE.search(text):
        return None
    # A run stopped early never reached the branch's own test.
    if _JEST_PARTIAL_RUN_RE.search(text):
        return None
    for counts, total in _VITEST_FILES_LINE_RE.findall(text):
        # A skipped FILE may be one `--bail` cancelled in flight.
        if "skipped" in counts or sum(
                int(n) for n in re.findall(r"[0-9]+", counts)) != int(total):
            return None
    if len(set(_NPM_FAILED_WORKSPACE_RE.findall(text))) > len(suites) + len(files):
        return None
    named = sorted(set(_JEST_FAILED_FILE_RE.findall(text))
                   | set(_VITEST_FAILED_FILE_RE.findall(text)))
    return named if len(named) == expected else None


def _in_scope(failed: list[str], scope) -> list[str]:
    """The failed files that are one of the scoped files, compared by file
    name without extension: the runner may print a path relative to a
    package directory, or the compiled file (SPEC-135). A failed entry may
    carry a jest display name before the path, so a scoped name that ENDS
    the entry after a space or `/` counts too."""
    wanted = {_stem(path) for path in scope} - {""}
    return [path for path in failed
            if any(re.search(r"(?:^|[ \t/\\])" + re.escape(name) + r"$",
                             path.rsplit(".", 1)[0])
                   for name in wanted)]


#: The most of a failed file `_refers_to_scope` reads.
_FAILED_SOURCE_READ_LIMIT = 1_000_000


def _refers_to_scope(wt: Path, failed: list[str], scope) -> bool | None:
    """Whether a failed file's own source names a scoped file — a suite that
    imports the shared spec file the branch changed fails under ITS name
    (PR #229 review). None when a failed file cannot be read whole from
    inside `wt` (a package-relative path, a display name, a path leading
    out of the worktree, a file past the read limit): it could not be
    checked."""
    # A dotfile has no stem (`.gitignore`), and an empty name is "in" every
    # source. A name counts as a whole word of a path, so `s` (from
    # `src/s.js`) is not found in `describe` (PR #229 review round 3).
    names = [re.compile(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])")
             for name in {_stem(path) for path in scope} if name]
    try:
        root = wt.resolve()
    except OSError:
        return None
    for path in failed:
        try:
            target = (root / path).resolve()
            if not target.is_relative_to(root):
                return None      # the output named a file outside the worktree
            with open(target, encoding="utf-8", errors="replace") as handle:
                source = handle.read(_FAILED_SOURCE_READ_LIMIT + 1)
        except (OSError, ValueError):
            return None
        if len(source) > _FAILED_SOURCE_READ_LIMIT:
            return None          # too large to have been checked whole
        if any(name.search(source) for name in names):
            return True
    return False


#: vitest's three lines for a config that imports a package node cannot
#: find (measured, 4.1.10; SPEC-187): the config path, the `Startup Error`
#: rule, and node's error naming the PACKAGE. Only blank lines between. An
#: unwritten file prints `Could not resolve` or `Cannot find module`, and
#: `vite build` prints no rule.
_STARTUP_ERROR_RULE = r"[ \t]*\u23af+ Startup Error \u23af+[ \t]*"
_STARTUP_ERROR_RE = re.compile(r"^" + _STARTUP_ERROR_RULE + r"$", re.MULTILINE)
_VITEST_CONFIG_PACKAGE_RE = re.compile(
    r"^[ \t]*failed to load config from ([^\n]+?)[ \t]*\n(?:[ \t]*\n)*"
    + _STARTUP_ERROR_RULE + r"\n(?:[ \t]*\n)*"
    r"[ \t]*Error(?: \[ERR_MODULE_NOT_FOUND\])?: Cannot find package '([^'\n]+)'",
    re.MULTILINE)
_DEPENDENCY_TABLES = ("dependencies", "devDependencies", "peerDependencies",
                      "optionalDependencies")
#: A declared value that points at the tree, not at a registry.
#: `~2.1` is a range; `~/plugin` is a path.
_LOCAL_DEPENDENCY_RE = re.compile(r"(?:workspace|file|link|portal):|\.{0,2}/|~/")
#: Directories `_is_local_package` visits before giving up.
_LOCAL_PACKAGE_WALK_LIMIT = 20000


def _package_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig", errors="replace"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _is_local_package(root: Path, name: str) -> bool | None:
    """Whether a `package.json` under `root` (outside `node_modules` and
    dot-directories) is named `name`. None when that cannot be told: the
    walk passed its limit, a directory or a `package.json` could not be
    read (a package half written), or the root's `workspaces` reach into a
    dot-directory the walk does not enter."""
    root_data = _package_json(root / "package.json") or {}
    spaces = root_data.get("workspaces")
    if isinstance(spaces, dict):
        spaces = spaces.get("packages")
    for pattern in spaces if isinstance(spaces, list) else []:
        if not isinstance(pattern, str) or any(
                part.startswith(".") and part not in (".", "..")
                for part in pattern.replace("\\", "/").split("/")):
            return None
    failed: list[OSError] = []
    seen = 0
    for directory, subdirs, files in os.walk(root, onerror=failed.append):
        seen += 1
        if failed or seen > _LOCAL_PACKAGE_WALK_LIMIT:
            return None
        # Dot-directories are caches and environments (`.venv`, `.next`,
        # `.turbo`), not workspace packages; unpruned they spent the limit
        # and the check gave up silently (PR #231 review).
        subdirs[:] = [d for d in subdirs
                      if d != "node_modules" and not d.startswith(".")]
        if "package.json" in files:
            data = _package_json(Path(directory, "package.json"))
            if data is None:
                return None
            if data.get("name") == name:
                return True
    return None if failed else False


_CONFIG_NOT_LOADED = "failed to load config from"
_JS_PROJECT_FILE_RE = re.compile(r"\.(?:[cm]?[jt]sx?|json)$")


def _vitest_config_not_installed(text: str, wt: Path, changed=(), scope=()
                                 ) -> list[str] | None:
    """One line per vitest config that did not load because a package its
    `package.json` DECLARES is not installed, or None unless every `Startup
    Error` in `text` is such a block (SPEC-187).

    Declared with a registry range, named by no package in the worktree,
    and absent from every `node_modules` between the config and the
    worktree root — and the branch changed no JavaScript, TypeScript or
    JSON file other than its scoped tests (`changed`, `scope`). With the
    config, the manifest and everything they load as the base branch has
    them, the failure is the environment's. A branch that touched any of
    them may be adding the package, and keeps the verdict."""
    blocks = _VITEST_CONFIG_PACKAGE_RE.findall(text)
    if not blocks or len(blocks) != len(_STARTUP_ERROR_RE.findall(text)):
        return None
    try:
        root = wt.resolve()
    except OSError:
        return None
    tests = {os.path.normpath(path) for path in scope}
    if any(_JS_PROJECT_FILE_RE.search(path) and os.path.normpath(path) not in tests
           for path in changed):
        return None
    lines = []
    for config, name in blocks:
        try:
            directory = Path(config).resolve().parent
        except (OSError, ValueError):
            return None
        if not Path(config).is_absolute() or not directory.is_relative_to(root):
            return None
        declared = None
        for parent in (directory, *directory.parents):
            try:
                # Before 3.14 `exists()` re-raises a PermissionError.
                present = (parent / "node_modules" / name / "package.json").exists()
                manifest = (parent / "package.json").exists()
            except OSError:
                return None
            if present:
                return None          # present: node failed for another reason
            if declared is None and manifest:
                data = _package_json(parent / "package.json")
                if data is None:
                    return None
                declared = [table[name] for key in _DEPENDENCY_TABLES
                            if isinstance(table := data.get(key), dict) and name in table]
                if not declared:
                    return None      # not declared: the branch may be adding it
            if parent == root:
                break
        if not declared or not all(
                isinstance(spec, str) and spec.strip()
                and not _LOCAL_DEPENDENCY_RE.match(spec.strip()) for spec in declared):
            return None
        if _is_local_package(root, name) is not False:
            return None
        lines.append(f"{_CONFIG_NOT_LOADED} {config} \u2014 "
                     f"Cannot find package '{name}'")
    return lines


def _npm_red_refusal(output: str, scope=(), wt: Path | None = None,
                     changed=(), mocha: bool = True, config_load: bool = False,
                     delta=(), excused=()) -> tuple[str, str] | None:
    """Why a non-zero npm run is not RED, or None: (`no-run` | `all-pass` |
    `all-skipped` | `failed-elsewhere` | `failed-excused`, the line or the
    files that said so). `excused` are the branch's literal-only files that
    were not counted as tests (SPEC-149): a failed file that is exactly one
    of those paths is left out before the rest is compared, and when every
    failed file is one, that is the answer.

    A refusal FILTER (SPEC-103, SPEC-179, SPEC-180, SPEC-135): it can only
    remove a PASS. Failure evidence keeps 0.13.6's verdict unless the output
    names every failed test file and none is in `scope`; two failed npm
    workspace packages keep it, as does any output these patterns do not
    read. `scope` is passed only when the run is one jest or vitest command
    (another runner's failure would not be named), and it decides only when
    every scoped file is one the runner runs as an entry — a scoped helper
    or `cases/index.js` is loaded by a suite under the SUITE's name. The
    failed files are compared with `changed` too (every file the branch
    changed: a `.test.mjs` is not in the scope and is still the branch's);
    with `wt`, a failed file whose source names one of them, or that cannot
    be opened, keeps the verdict. `mocha=False` (the run is not one mocha
    command) leaves mocha's no-run lines unread. `config_load=True` (the
    run is one vitest command and `delta` is the branch's whole delta,
    deletions and renames included) reads a config that did not load
    because a declared dependency is not installed (SPEC-187)."""
    text = _SGR_RE.sub("", output)
    if not mocha:
        text = _MOCHA_NO_RUN_LINE_RE.sub("", text)
    # Before the failed-TEST check: a suite that failed to load elsewhere
    # prints `Test Suites: 1 failed` beside `Tests: 1 passed` (PR #229).
    own = [*scope, *changed]
    failed = None
    if scope and all(_RUNNER_ENTRY_RE.search(path) for path in scope):
        failed = _npm_failed_files(text)
    if failed and excused:
        theirs = {os.path.normpath(path) for path in excused}
        rest = [f for f in failed if os.path.normpath(f) not in theirs]
        if not rest:
            return "failed-excused", ", ".join(failed)
        failed = rest
    if failed and not _in_scope(failed, own) and (
            wt is None or _refers_to_scope(wt, failed, own) is False):
        return "failed-elsewhere", ", ".join(failed)
    if _A_TEST_FAILED_RE.search(text):
        return None
    refusal = _npm_refusal_kind(text)
    # SPEC-187: read only for one vitest command, and only with a worktree
    # to consult.
    configs = (_vitest_config_not_installed(text, wt, delta, scope)
               if config_load and wt is not None else None) or []
    # A jest suite that failed to load is RED (`_npm_refusal_kind` answers
    # None for it); a config block elsewhere in the output must not turn
    # that into a no-run (PR #231 review round 3).
    if _JEST_FAILED_SUITES_RE.search(text):
        configs = []
    if refusal is None and configs:
        refusal = ("no-run", configs[0])
    failed_packages = len(set(_NPM_FAILED_WORKSPACE_RE.findall(text)))
    if refusal is not None and failed_packages >= 1:
        # One per failed run a marker explains. A run that prints two
        # markers (two Validation Error blocks; an empty file beside a
        # missed coverage threshold) counts twice and can explain another
        # package's failure: the run is then refused, as 0.13.6 refused
        # every mixed workspace (SPEC-180 Trade-offs).
        explained = (len(_FAILED_NO_RUN_RE.findall(text))
                     + len(_JEST_FAILED_SUITES_RE.findall(text))
                     + len(_JEST_COVERAGE_MISSED_RE.findall(text))
                     + len(_VITEST_COVERAGE_MISSED_RE.findall(text))
                     + len(configs))
        if failed_packages > explained:
            return None
    return refusal


def _npm_refusal_kind(text: str) -> tuple[str, str] | None:
    """`_npm_red_refusal` before the workspace count: the no-run or all-pass
    reading of SGR-free output that carries no failure evidence."""
    # Past 20 suites jest repeats each failure in a closing "Summary of all
    # failing tests"; count the empty-suite lines before it (round 5).
    cut = text.find("Summary of all failing tests")
    empty = _EMPTY_SUITE_RE.findall(text if cut == -1 else text[:cut])
    suites = [int(n) for n in _JEST_FAILED_SUITES_RE.findall(text)]
    if empty and suites and sum(suites) <= len(empty):
        return "no-run", empty[0].strip()
    if suites:
        return None
    m = _NO_TEST_RAN_RE.search(text)
    if m:
        return "no-run", m.group(0).strip()
    cause = _JEST_COVERAGE_MISSED_RE.search(text) or _VITEST_COVERAGE_MISSED_RE.search(text)
    m = _ALL_PASSED_RE.search(text)
    if cause and m and not _VITEST_ERRORS_RE.search(text):
        # `all-pass`: a test passed; `all-skipped`: every counted test was
        # skipped or todo (ISSUE-186).
        line = m.group(0).strip()
        return ("all-pass" if _A_TEST_PASSED_RE.search(line) else "all-skipped"), line
    return None


def _npm_no_test_ran(output: str) -> str | None:
    """The line by which jest or vitest said it ran no test, or None
    (SPEC-179): `_npm_red_refusal` restricted to the no-run kind."""
    refusal = _npm_red_refusal(output)
    return refusal[1] if refusal is not None and refusal[0] == "no-run" else None


def _failed_test_files(output: str, scope) -> list[str]:
    r"""Which of ``scope``'s paths the test runner's summary blamed, in order.

    Attribution is by changed test FILE and is deliberately conservative: a path
    is reported only when the summary names it AND it is a member of the scoped
    set. A nodeid relative to a different rootdir, or a JS runner with another
    output format, therefore yields an empty list.

    ISSUE-120: the match is now made against the scoped paths THEMSELVES rather
    than against a token parsed out of the line. `_PYTEST_SUMMARY_RE`'s `(\\S+)`
    truncates a nodeid at the first space, so a scoped
    ``tests/my dir/test_spaced.py`` was parsed as ``tests/my``, never matched
    back, and the gate refused every such branch with "blamed no test file in
    the branch's own delta". Measured at the real consumer on both main and the
    ISSUE-114 branch, so it was pre-existing and general to whitespace in ANY
    scoped path. It fails CLOSED, but it blocks legitimate work — a branch whose
    genuinely failing test lives at such a path could never certify RED — and a
    declaration may never license that direction.

    The true property, stated precisely because the first wording overclaimed:
    **every path returned is a member of ``scope``**, so attribution can never
    name a file the branch does not own — `/etc/passwd`, `../../escape.py` and
    any unscoped path yield nothing, measured. That is strictly narrower than
    "whatever token the line started with".

    What it does NOT claim, after the PR #165 review measured it: that the
    result can only ever REMOVE a pass. A child that forges a summary line for
    a path that IS in scope obtains a PASS — reproduced through
    ``conftest.pytest_unconfigure`` on a branch whose own tests all passed.
    That is inside SPEC-103's already-declined attribution property and is not
    introduced here: the review's control row shows ``main`` accepting the
    byte-identical forge whenever the path has no space, so what this change
    removed was a bug-induced, path-shape-dependent accident, not a defence.

    Longest-first so that when one scoped path is a proper prefix of another,
    the more specific one wins rather than depending on iteration order.
    """
    want = sorted(set(scope), key=len, reverse=True)
    found: list[str] = []
    for payload in _PYTEST_SUMMARY_PAYLOAD_RE.findall(output):
        for path in want:
            if payload == path or any(
                payload.startswith(path + d) for d in _SUMMARY_DELIMITERS
            ):
                if path not in found:
                    found.append(path)
                break
    return found


def _summary_section_suppressed(output: str) -> bool:
    """True when pytest reported failures but printed no summary section at all.

    The distinction this draws is "could not COMPUTE attribution" versus
    "computed attribution, and it is empty" — a gate whose subject is computed
    must tell those apart.

    ``-rfE`` on the command line overrides a project's ``-r`` setting but NOT
    its ``--no-summary``, and ``--no-summary`` removes the summary section AND
    the traceback section, so no per-file oracle exists anywhere in the stream.
    Measured, pytest 8.3.4 and 9.0.3, a genuinely failing test: stdout is a
    single ``F`` progress char plus ``1 failed in 0.01s``, exit 1.

    Header absence alone is NOT enough, and that is the measurement that
    decides this shape: pytest also omits the header whenever there is nothing
    to report, which is exactly the ``--cov-fail-under`` route (exit 1 with
    ``1 passed`` and zero test failures) that must keep being REFUSED. So the
    counts line is consulted too.
    """
    if _PYTEST_SUMMARY_HEADER in output:
        return False
    return bool(_PYTEST_FAILURE_COUNT_RE.search(output))


def _delta_base_unresolvable(wt_path: str, base: str) -> bool:
    """True when the branch's own test-file delta cannot be computed at all.

    Both legs must hold: ``git merge-base HEAD <base>`` finds no fork point AND
    ``<base>`` itself does not resolve in the worktree. That is the state in
    which ``_changed_files_vs_base`` has nothing to diff against, so whatever it
    returns means UNKNOWN rather than empty.
    """
    return _merge_base(wt_path, base) is None and _run(
        ["git", "rev-parse", "--verify", "--quiet", base], cwd=wt_path
    ).returncode != 0


def _resolve_delta_base(wt_path: str, base: str) -> str | None:
    """The base the branch's delta can be computed against: ``base``, else
    ``origin/<base>`` when only the remote-tracking form resolves, else None.

    The measured shape is a fresh clone of a repo whose default branch is
    neither `main` nor `master`: `origin/HEAD` names `develop` and nothing
    ever checks `develop` out locally (see `verify_implement_red`). Shared by
    the two gates that read the branch's own test files, `implement/red` and
    `implement/tests-written` (ISSUE-182); `_default_branch` itself is not
    widened, since its other callers did not ask for the remote form."""
    if not _delta_base_unresolvable(wt_path, base):
        return base
    remote_base = f"origin/{base}"
    if not _delta_base_unresolvable(wt_path, remote_base):
        return remote_base
    return None


def _print_unverified_two_dot_scope(base: str) -> None:
    """The caveat for a delta that has a base but no fork point (SPEC-114)."""
    print(
        f"UNVERIFIED scope: HEAD has no merge base with '{base}', so the "
        f"branch's delta is a two-dot diff that may name files '{base}' "
        f"changed after the fork point — every scope reported below is "
        f"UNVERIFIED, not computed (docs/specs/SPEC-114.md)."
    )


def verify_implement_red(issue_id: str, **_) -> bool:
    """TDD Red phase: tests exist with real assertions but FAIL (no implementation yet).

    This verifier has inverted logic — pytest returning non-zero is the expected outcome.
    If tests pass, it means they were written after implementation (not TDD).

    Because the logic is inverted, every way of producing a non-zero exit that is
    NOT "the branch's own new tests failed" is a *fake* RED pass. Four such
    routes are closed here (see the hazard note at the test-run step below):
    a JS repo mis-run through pytest, a run that evaluated nothing, a non-zero
    exit no branch test is to blame for, and — the ISSUE-103 route — an
    unrelated pre-existing failure elsewhere in the suite.

    **What a green verdict licenses, and nothing more** (``docs/specs/SPEC-103.md``):

        a test-runner invocation whose arguments were the branch's own changed
        test files exited non-zero, the exit code was not one of the measured
        no-run codes, and the kit did not itself synthesise that code.

    The last clause is ISSUE-117's: `_run` invents 124 on its own timeout and
    127 on a missing binary, and those are the only two exit codes in the
    stream that no child chose. Reading the number alone conflated them with a
    runner that reports exactly 124 or 127 failures — npm forwards exit codes
    verbatim — so the gate reads the synthesis tag instead.

    It does NOT license "a test the branch added failed", and it does NOT
    license "only the branch's tests ran". Attribution by parsing the runner's
    stdout is DECLINED as unreliable — measured, five independent writers forge
    it and three of them are ordinary project configuration — so it survives
    only as an additional refusal filter, which is monotone: it can remove a
    PASS, never add one beyond the declared property. The gate REQUESTS a scope
    and cannot ENFORCE one, which is why every rendered line says "requested".
    """
    wt_path = _find_worktree_path(issue_id)
    if not wt_path:
        print(f"FAIL: no worktree found for {issue_id}")
        return False

    wt = Path(wt_path)

    base = _default_branch()

    # A gate whose subject is COMPUTED must distinguish "computed and empty"
    # from "could not compute". An unresolvable diff base means the branch's
    # delta is UNKNOWN, not empty, and telling the implementer to write tests
    # would send them after the wrong problem.
    #
    # Decided BEFORE the delta is read, and therefore upstream of every later
    # step: `_changed_files_vs_base` includes UNTRACKED paths, so while this
    # check sat inside the "delta is empty" branch a single stray
    # `tests/test_stray.py` made the set non-empty, skipped the check, and let
    # an unknown base be treated as a known delta — measured as certifying RED
    # on the stray file alone. Restricting the delta to tracked paths is NOT the
    # fix: during a genuine RED the new test file is routinely still untracked.
    resolved = _resolve_delta_base(wt_path, base)
    if resolved != base:
        # Before declaring it uncomputable, try the remote-tracking form. A
        # fresh clone of a repo whose default branch is neither `main` nor
        # `master` is the measured shape: `origin/HEAD` names `develop`,
        # nothing ever checks `develop` out locally, so BOTH legs above fail
        # and the repo could never pass RED again. Measured on a real clone
        # (bare origin with `HEAD -> refs/heads/develop`):
        #   merge-base HEAD develop            -> exit 128
        #   rev-parse --verify --quiet develop -> exit 1
        #   rev-parse --verify --quiet origin/develop -> exit 0
        #   merge-base HEAD origin/develop            -> exit 0
        # `_default_branch` itself is not widened (review lesson 8): the
        # rescue is `_resolve_delta_base`, shared only with tests-written
        # (ISSUE-182). Decided here, at the hoisted position, so the rescued
        # base is the one the delta below is computed against.
        remote_base = f"origin/{base}"
        if resolved is None:
            print(
                f"FAIL: RED phase — cannot compute the branch's test-file delta: "
                f"neither '{base}' nor '{remote_base}' has a merge-base with HEAD "
                f"or resolves in the worktree — inconclusive, and NOT the same as "
                f"'no tests were written'"
            )
            return False
        base = resolved

    # ISSUE-114 route (d): where there is no fork point, `_changed_files_vs_base`
    # falls back to a TWO-DOT `git diff <base>`, which names files <base> changed
    # AFTER the fork point as if the branch owned them. Measured in a
    # `git clone --depth 1` + `git fetch --depth 1` checkout — the
    # `actions/checkout` default — against a `main` that touched a file older
    # than the fork point:
    #   shallow, two-dot (what the gate does)   test_branch_new, test_shared
    #   full clone, merge-base-anchored (TRUE)  test_branch_new
    # Both candidate narrowings were DECLINED on their disarm run: a
    # single-legged `_delta_base_unresolvable` and a three-dot diff each turn
    # this construction's measured PASS on legitimate work into a REFUSE, and at
    # depth 1 the fork point is not recoverable locally, so neither refusal is
    # actionable. A declaration can license a false pass inside a stated
    # boundary and can never license blocking legitimate work, so the route is
    # carried and only the CLAIM is corrected: the gate stops presenting a scope
    # it could not compute as a computed one.
    #
    # ONE derivation point, deliberately: probed against the base the delta is
    # really computed against — i.e. AFTER the `origin/` rescue above, since a
    # caveat derived before it would fire on every `develop`-default clone and
    # be wrong — and printed once, upstream of every verdict that rests on the
    # delta, including `FAIL: no test files found`. A per-site inventory of this
    # class short by one is how it recurred at three successive layers
    # (SPEC-102 Finding 3). Costs one extra `git merge-base` per red-gate run,
    # accepted over threading the fact out of `_changed_files_vs_base`, which
    # has other callers (review lesson 8). The same fact gates the empty-JS-test
    # refusal below (ISSUE-177): an UNVERIFIED delta refuses nothing new.
    own_delta = _merge_base(wt_path, base) is not None
    if not own_delta:
        _print_unverified_two_dot_scope(base)

    # Now verify test files exist and have real assertions. Scope to the
    # branch's own delta (merge-base diff) and keep only files that exist in the
    # worktree, so a stale base can't inject a phantom test path (ISSUE-048).
    all_files = _existing(wt_path, _changed_files_vs_base(wt_path, base))

    # Shared classifier (ISSUE-094): a file under tests/ counts only if it
    # DEFINES a test, so editing conftest.py no longer reddens this gate.
    all_test_files = _branch_test_files(all_files, wt_path)

    if not all_test_files:
        # Computed, and genuinely empty — the uncomputable case was refused above.
        print("FAIL: no test files found — write tests before RED phase")
        return False

    # Check tests have real assertions
    shallow = [f for f in all_test_files
               if not _has_real_tests(f, wt_path, refuse_empty_js=own_delta)]
    excused: list[str] = []
    if own_delta:
        # An excused file leaves the SCOPE too, so a failing literal
        # (`expect(1).toBe(2)`) is not what the scoped run reports. Where
        # the project's script runs it anyway, `excused=` below tells its
        # failure apart, and only when the run names its failed files (one
        # jest or vitest command) by the path the branch changed; elsewhere
        # the exit code decides, as it did before.
        shallow, excused = _excuse_literal_only(shallow, all_test_files, wt_path)
        all_test_files = [f for f in all_test_files if f not in excused]
    if shallow:
        print(f"FAIL: test files have no real assertions: {', '.join(shallow)}")
        if own_delta:
            _print_literal_only_note(shallow, wt_path)
        return False

    # Now run tests — they SHOULD FAIL (exit code != 0) — but the run is SCOPED
    # to `all_test_files`, the branch's own delta computed above. Hazard note,
    # one route per paragraph; all four make a non-zero exit mean something
    # other than "the branch's new tests failed":
    #
    #  - Whole-suite run (ISSUE-103): running every test in the worktree let ANY
    #    unrelated pre-existing failure certify RED, even when the branch's new
    #    tests passed or asserted nothing. A standing suite failure that
    #    implementers are told to expect would have satisfied this gate for every
    #    issue. Scoping the argv to the branch's own test files closes it.
    #  - JS mis-run: explicit runner detection so a JS/TS repo with a `tests/`
    #    dir isn't mis-run through pytest (which collects 0 tests → exit 5).
    #  - Evaluated nothing: pytest exit 5 (nothing collected) and exit 4 (usage
    #    error), both measured as reachable through the SCOPED path. Exit 5 is
    #    reached when the project's own `addopts` DESELECT the branch's test:
    #    with `addopts = "-m 'not slow'"` and a `@pytest.mark.slow` test, the
    #    scoped run reports `1 deselected` and exits 5, where the whole-suite
    #    run's other cases hid it. Exit 4: a `.py` path pytest refuses. Scoping
    #    makes these common where the whole-suite run made them near-impossible,
    #    so they are refused as inconclusive rather than counted as RED.
    #  - Nobody to blame: a non-zero exit with NO failure attributed to the
    #    branch's own test files. Measured routes, all of which the scoped run
    #    certified as RED before this check: a `--cov-fail-under` threshold in
    #    the project's `addopts` (exit 1 alongside `1 passed`), `addopts` that
    #    inject an extra test path so an unrelated file fails inside the scoped
    #    run (the whole-suite defect, re-entering through the project's config),
    #    and pytest not being installed at all (exit 1 having run nothing).
    #    Both empty cases are refused; they are told apart in the message, not
    #    in the verdict. A third case — the summary section SUPPRESSED, so
    #    attribution could not be computed at all — is NOT refused: see
    #    `_summary_section_suppressed`.
    #
    # Residuals, by design and measured rather than assumed:
    #  - The unit of attribution is the changed test FILE, and SPEC-103
    #    declines the attribution property outright: this is a refusal filter,
    #    not evidence, so a PASS asserts only the declared property in this
    #    function's docstring.
    #  - Requiring attribution is scoped to pytest, the runner whose output is
    #    parsed (review lesson 8). `npm test` has no attribution parser — no
    #    single output format to parse — so for JS a non-zero exit is still
    #    taken as RED and the rendered line says attribution was unavailable.
    #    npm's `no_run_codes` stays empty, and that is FORCED for exit 1:
    #    measured, npm exits 1 for BOTH `Missing script: "test"` (nothing ran)
    #    and a genuine test failure, so refusing exit 1 would refuse every JS
    #    RED. The bound this note USED to state — "exactly nothing ran AND npm
    #    chose exit 1, not every no-run route" — is FALSE and was corrected
    #    rather than left as a disclosed residual that is really a claim.
    #    Measured on npm 11.5.2 / node v22.18.0, and re-measured by ISSUE-117 on
    #    npm 9.8.1 / node v18.18.0 with identical results: npm forwards its test
    #    script's own exit code VERBATIM (probed 0, 1, 2, 4, 5, 9, 42, 124, 127
    #    — every one passed through unchanged), and a runner that REJECTS the
    #    injected jest-specific `--passWithNoTests` runs nothing and exits 9. So
    #    npm's true residual is "any non-zero exit certifies RED unless the kit
    #    synthesised the code or the shell said the command does not exist",
    #    which includes no-run routes outside exit 1. Carried, not closed here.
    #    Both versions are named because the figure this corrects — "npm
    #    collapses script exit codes to 1" — was version-specific and wrong.
    #  - ISSUE-117 closed the over-refusal that same measurement exposed: the
    #    124 and 127 refusals below used to read the bare integer, so a runner
    #    reporting exactly 124 or 127 FAILURES was refused for counting. They
    #    now read `_synthesised_reason`, which only the kit writes. What stays
    #    refused on a CHOSEN 127 is the conjunction with the shell's own
    #    "command not found" on stderr — npm's `test` script naming an absent
    #    binary. That conjunction is a strict SUBSET of the old code-only
    #    refusal, so the change can only remove blocks, never add one.
    #  - The evidence refusal's OVER-refusal, measured not assumed: a runner
    #    that exits exactly 127 AND prints a shell-shaped "command not found" /
    #    "a: b: not found" on stderr is refused. It was already refused before
    #    ISSUE-117, so this blocks nothing new. Rule (b) is what makes the
    #    defence exist on Linux at all — `/bin/sh` IS dash on Debian/Ubuntu;
    #    the predicate's own note above carries that measurement.
    #  - The FALSE PASSES, corrected by the ISSUE-117 review. This bullet used
    #    to name one — "a shell whose wording matches neither rule" — and add
    #    that all five measured shells are covered. That disclosure was wrong in
    #    both halves, and a wrong disclosure is a defect, not a residual.
    #    Measured: for SHELLS the set is empty on everything measurable here
    #    (csh/tcsh word it outside both rules but exit 1, not 127, so they never
    #    reach this branch). The reachable false passes are not shell wordings.
    #    All three below were measured at the real consumer with real npm 9.8.1
    #    / node v18.18.0 against base 76ff78b as a control, and each is a route
    #    base REFUSED (it refused every 127) and this change no longer refuses:
    #      (1) the child SUPPRESSES the evidence — `<absent-binary> 2>/dev/null`
    #          as the project's `test` script. 4/4 shells (sh, bash, zsh, dash)
    #          refused without the redirect, 4/4 certified RED with it. The
    #          evidence is the CHILD's stream and the child is the gated party.
    #      (2) `2>&1`: the diagnostic survives but lands on stdout, which the
    #          npm branch never reads.
    #      (3) the writer is NOT the shell — a `#!/usr/bin/env <interp>` shim
    #          whose interpreter is absent. The shell resolves the command,
    #          `execve` fails, and the exec layer writes `env: <interp>: No such
    #          file or directory`. Exit is still 127 and nothing ran. This is
    #          the ordinary nvm/volta/asdf shape; no adversary is required.
    #    DECLARED, not closed — and PINNED, so the declaration stays a measured
    #    claim rather than a belief: `TestThe127FalsePassBoundary` drives all
    #    three through `checkpoint.sh`. The direction is fail-OPEN, inside
    #    SPEC-103's declared boundary. The governing asymmetry is that an
    #    over-refusal blocks legitimate work and a false pass inside a STATED
    #    boundary does not.
    #  - The narrowings NOT taken, recorded so they are not rediscovered as new.
    #    (a) refuse a chosen 127 whose stdout AND stderr are both empty: closes
    #    (1), but blocks a legitimate runner whose reporter writes only to a
    #    file. (b) read the predicate over stdout as well: closes (2), by
    #    widening an untrusted-input parser onto a second stream. (c) arm rule
    #    (b) on a last field of "no such file or directory": closes (3), but its
    #    ARM rows for GNU and busybox `env` could NOT be measured on the macOS
    #    host this was reviewed on, and writing down an unmeasured row is the
    #    exact defect ISSUE-117 exists to correct. Each ADDS refusals, so each
    #    needs its own disarm-direction run before it may land.
    #  - A CHOSEN 124 is deliberately NOT narrowed by any evidence. The reason
    #    first written here — "nothing in the stream separates them" — was
    #    measured FALSE and is corrected. The streams DO differ in the common
    #    shapes: `timeout(1)` killing `sleep 5` leaves stdout empty, a runner
    #    printing "  124 failing" does not. What is true is that the difference
    #    does not SEPARATE the classes — measured, a chatty script killed by
    #    `timeout(1)` has non-empty stdout and a silent runner that chose 124
    #    has empty stdout, so both shapes occur on both sides — and that any
    #    stdout-based narrowing would ADD refusals. A chosen 124 certifies RED,
    #    pinned for BOTH runners at the unit seam and at the real consumer.
    #  - CARRIED here so the deferral has a durable carrier rather than a PR
    #    body (review lesson 15): `_run`'s four OTHER consumers still read the
    #    integer as a verdict. `_run_python_tests_with_coverage` prints "FAIL:
    #    pytest failed (exit 124)" when the kit's own bound expired, and the
    #    post-merge smoke gate recommends `git revert -m 1` for the same cause.
    #    Fail-CLOSED, so no false pass — but it blocks with a false REASON,
    #    which is the expensive direction under this issue's own asymmetry.
    #  - The price of requiring attribution for pytest: if a runner reports
    #    nodeids under a prefix that does not match the paths passed in, a
    #    genuine RED is refused as inconclusive. Measured on pytest 8.3.4 and
    #    9.0.3 — with this call shape (cwd = worktree root, relative scope
    #    paths) nodeids are relative to the INVOCATION dir, not to `rootdir`, so
    #    hoisting `rootdir` above the worktree still attributes correctly. The
    #    refusal names both the scope and whatever the runner blamed, so the
    #    case is diagnosable from this output alone.
    #  - The scope is REQUESTED, not ENFORCED. ISSUE-114 settled the four
    #    routes SPEC-103 Open Question 1 enumerated, rather than leaving them
    #    to be rediscovered one at a time. That is FOUR ROUTES, not "every
    #    route": route (e) below was found by this issue's own review and is
    #    carried, so read this list as an inventory with a known edge rather
    #    than a closed set — an inventory short by one is how this class
    #    recurred at three successive layers (SPEC-102 Finding 3), and the
    #    same failure applies to the inventory itself.
    #    (a) the project's `addopts` inject an extra test PATH and (b) they
    #    carry a coverage threshold — both ALREADY CLOSED, measured at the real
    #    consumer, by the two arms of the attribution filter below; the closure
    #    is MONOTONE, so if the branch's own test also fails the gate passes
    #    with an executed set still wider than the requested one, which is
    #    inside SPEC-103's declared boundary. (c) a dash-leading filename
    #    consumed as a flag — FIXED on BOTH argvs, both by the SAME transform:
    #    every scoped path is `./`-prefixed. Measured per leg: on pytest a `--`
    #    separator was REJECTED because it ADDS a refusal there, and on npm a
    #    second `--` was shipped and WITHDRAWN because it deletes the scope on
    #    vitest; the prefix adds no refusal on either and closes the armed row
    #    on pytest, vitest 3.2.7, jest 29.7.0 and mocha 10.8.2. The npm leg
    #    keeps a separate route the prefix does not touch: the jest-specific
    #    `--passWithNoTests` the gate injects destroys the scope on mocha by
    #    itself. NARROWED by ISSUE-122, which withholds it from a positively
    #    identified mocha project, and still OPEN beyond that — the review of
    #    that change measured that no injection policy closes it, because this
    #    leg cannot tell "no test ran" from "a test ran and failed" for ANY
    #    runner. DECIDED by docs/specs/SPEC-135.md: an unidentified runner
    #    gets the flag as `--passWithNoTests=true`, which mocha 10.8.2 does
    #    not read as taking the scope for its value, and mocha's own no-run
    #    lines are refused. (d) a shallow clone's two-dot
    #    diff — DECLINED, because both candidate fixes were measured to refuse
    #    legitimate work, and disclosed instead by the UNVERIFIED-scope line
    #    above. Full reasoning in docs/specs/SPEC-114.md, whose route (c)
    #    Decision carries a dated amendment recording the pytest leg's change
    #    of fix.
    #    (e) the project's own `test` SCRIPT discards the scope — DECIDED
    #    (ISSUE-119, docs/specs/SPEC-135.md). npm appends the forwarded argv
    #    to the END of the script STRING before handing it to a shell, and
    #    the gated party owns that string. Re-measured on npm 11.5.2 / node
    #    v22.18.0 / jest 30.5.2: `"jest; true"`, `"jest && true"` and `"jest |
    #    cat"` reach the runner through ISSUE-137's direct route; `"jest #"`
    #    does not, and the whole suite runs. That route is NOT closed:
    #    refusing a trailing `#` would refuse a genuine RED the gate passes
    #    today (measured), so it is declined. What is refused instead is the
    #    run in which jest or vitest names every failed file and none is in
    #    scope (`_npm_red_refusal`, `failed-elsewhere`). A runner that names
    #    no file (mocha, TAP) keeps the exit-code verdict, and the PASS line
    #    then says the verdict does not show whose tests failed.
    #  - The residual a separator would NOT close, measured: pytest's
    #    `consider_preparse` scans the raw args list with no `--` awareness, so
    #    a scoped path shaped `-p no:<essential-plugin>/…` still raises a
    #    UsageError at exit 4, which is refused as a no-run code. Fail-closed,
    #    inside the declared boundary, and deliberately not closed — closing it
    #    means validating path shapes, which ADDS a refusal.
    has_python, has_js = _detect_test_runners(wt)

    timeout = _test_timeout()

    # Runner choice follows the branch's OWN delta, not the project's signals
    # alone. `has_js` is true for any repo whose `package.json` declares
    # `scripts.test` — ordinary in a Python repo with a JS frontend — so keying
    # on it alone left a `.py`-only delta with no route to a RED pass at all,
    # while the GREEN gate (`verify_implement_test`) runs both runners. The JS
    # branch is taken only when the branch itself changed JS test files, which
    # keeps the mis-run protection it exists for: a real JS repo's `.ts` files
    # still go to npm and are never fed to pytest.
    run_env: dict[str, str] | None = None
    names_files = False
    mocha_alone = False
    sole = None
    js_scoped = [f for f in all_test_files if f.endswith((".ts", ".tsx", ".js", ".jsx"))]
    if has_js and js_scoped:
        runner = "npm test"
        scoped = js_scoped
        # ISSUE-114 route (c) on the JS leg: every scoped path is `./`-prefixed,
        # the SAME transform the pytest leg below takes, so a flag-shaped
        # filename cannot be consumed as an option. The single `--` belongs to
        # npm — it is what forwards anything at all to the test script — and
        # there is no second one.
        #
        # Measured at three real runners, fixture of three passing test files
        # with the dash file at the PROJECT ROOT so the argument itself is
        # flag-shaped (a probe that puts it under `tests/` arms nothing and was
        # itself a hollow measurement on the way here):
        #
        #   runner          ARMED bare          ARMED `./`      DISARM `./`
        #   vitest 3.2.7    exit 1, 0 ran       exit 0, 1 ran   identical
        #                   (CLI aborts:        — honoured      to bare
        #                   "Expected a single
        #                   value for option
        #                   -t")
        #   jest 29.7.0     exit 0, 3 ran       exit 0, 1 ran   identical
        #                   (scope DELETED)     — honoured
        #   mocha 10.8.2    "No test files      1 passing       identical
        #                   found", 0 ran       — honoured
        #
        # Every disarm row is byte-identical in effect to what shipped before,
        # so this adds no refusal, and every armed row goes from a false RED to
        # a correctly scoped run. On this leg `no_run_codes = ()` and
        # `attributes_failures = False`, so nothing downstream catches either a
        # widened set (jest) or an empty one (vitest, mocha) — each armed row
        # above certifies the TDD RED phase off a run that never tested the
        # branch's own file.
        #
        # THREE repairs existed, not the two an earlier pass recorded, and the
        # record of the other two is kept because the reason each was wrong is
        # the useful part:
        #
        #   (a) make a second `--` conditional on a dash-leading path. Rejected:
        #       measured, the second separator DELETES the scope on vitest
        #       3.2.7/1.6.1, so the conditional form reintroduces deletion in
        #       precisely the case route (c) is about. Note it is NOT globally
        #       wrong — on jest 29.7.0 the second separator honours the scope
        #       (1 of 3) — so the generalisation from vitest to "JS runners" in
        #       the first write-up of this rejection was itself the error this
        #       whole route keeps teaching.
        #   (b) drop the second `--` and DISCLOSE route (c)'s JS half as open.
        #       Shipped briefly and withdrawn: the disclosure stated the
        #       residual's direction BACKWARDS, as a fail-closed over-refusal,
        #       when all three runners above fail OPEN. A disclosure that is
        #       wrong in the fail-open direction licenses nothing.
        #   (c) `./`-prefix the scope — what ships. It was available the whole
        #       time, because it is what the pytest leg in this same change
        #       already does.
        #
        # NARROWED by ISSUE-122, not closed — and the difference matters. The
        # gate used to inject `--passWithNoTests` unconditionally, and on mocha
        # 10.8.2 that flag alone destroys the scope, so a mocha project's RED
        # leg could be certified off a run that executed nothing, dash-leading
        # or not and unrelated to route (c). The flag is now sent per runner
        # (see `_npm_accepts_pass_with_no_tests`), which closes it for a mocha
        # project this gate can IDENTIFY.
        #
        # What that left open, measured during that change's review: a mocha
        # project that names mocha nowhere in `package.json` — behind a wrapper
        # script — still receives the flag, and then the scope is replaced by
        # the project's default spec. Both directions were reproduced there: a
        # RED certified off an unrelated standing failure, and a genuinely
        # failing scoped test refused. Closed for that shape by SPEC-135 (the
        # flag carries its own value, below). That this leg cannot establish
        # WHICH tests ran is decided there too: it reads the failed files jest
        # and vitest name, and says so when it cannot.
        watch_refusal = _npm_watch_mode_refusal(wt)
        if watch_refusal is not None:
            print(f"FAIL: {watch_refusal}")
            print("  The RED phase cannot establish that the branch's own "
                  "tests fail if `npm test` never finishes running them.")
            return False

        route, runner_words, route_note = _red_npm_route(wt)
        if route == "cannot":
            print(f"FAIL: RED phase — {route_note} — inconclusive, cannot "
                  f"verify genuine RED (ISSUE-137)")
            print(f"  Scope requested: {', '.join(scoped)}")
            print("  Make scripts.test a single runner command, or put the "
                  "runner last, so the scope reaches it.")
            return False
        if route_note:
            print(f"  {route_note}")
        direct = route == "direct" and runner_words is not None
        if direct:
            binary = _command_binary(runner_words)[0]
            accepts_flag = binary in _PASS_WITH_NO_TESTS_OK
            flag_reason = (f"the runner command runs {binary}, which "
                           f"{'recognises' if accepts_flag else 'does not recognise'}"
                           f" the flag")
        else:
            accepts_flag, flag_reason = _npm_accepts_pass_with_no_tests(wt)
        # SPEC-135: when nothing identified the runner the flag carries its
        # own value. mocha up to 10.8.2 reads a bare unknown option as taking
        # the NEXT word as its value, which deleted the scope and ran the
        # default spec instead (measured, both directions wrong); `=true`
        # leaves the scope alone there and still reads as the flag on jest
        # 30.5.2 and vitest 4.1.10. An identified jest or vitest gets the
        # bare flag, byte for byte as before.
        flag = ("--passWithNoTests=true"
                if not direct and flag_reason.startswith(_RUNNER_NOT_IDENTIFIED)
                else "--passWithNoTests")
        flag_args = [flag] if accepts_flag else []
        print(
            f"  --passWithNoTests: {'sent' if accepts_flag else 'withheld'}"
            f"{' as ' + flag if accepts_flag and flag != '--passWithNoTests' else ''}"
            f" — {flag_reason}"
        )
        if direct:
            runner = binary
            cmd = ["sh", "-c", shlex.join(runner_words) + ' "$@"', "sh",
                   *flag_args, *(f"./{path}" for path in scoped)]
            # npm puts `node_modules/.bin` of the folder and EVERY ancestor
            # on PATH, nearest first (@npmcli/run-script set-path) — a
            # worktree under `.worktrees/` resolves the main checkout's.
            bins = [str(d / "node_modules" / ".bin")
                    for d in (Path(wt_path).resolve(),
                              *Path(wt_path).resolve().parents)]
            run_env = {**os.environ, "PATH": os.pathsep.join(
                [*bins, os.environ.get("PATH", "")])}
            # The shell itself is resolved BEFORE node_modules/.bin is put in
            # front, so a package's `.bin/sh` cannot stand in for it.
            cmd[0] = shutil.which("sh") or "/bin/sh"
        else:
            cmd = ["npm", "test", "--", *flag_args, *(f"./{path}" for path in scoped)]
        no_run_codes: tuple[int, ...] = ()
        attributes_failures = False
        # SPEC-135: the failed files jest and vitest name decide only when
        # the run IS one jest or vitest command. Beside another runner
        # (`run-p test:unit test:e2e`, a wrapper) a failure the kit cannot
        # read may be the branch's own (PR #229 review).
        sole = binary if direct else _sole_test_binary(wt)
        names_files = sole in ("jest", "vitest")
        # mocha's no-run lines are read on the same condition.
        mocha_alone = sole == "mocha"
    else:
        runner = "pytest"
        scoped = [f for f in all_test_files if f.endswith(".py")]
        # `--color=no` is REQUESTED explicitly, not hoped for. pytest forces SGR
        # markup from `addopts = "--color=yes"` and from `FORCE_COLOR` /
        # `PY_COLORS` in the inherited environment — which a number of CI
        # runners and developer shells set by default — and the `^`-anchored
        # summary parse then matches nothing, refusing every genuine RED.
        # Measured, pytest 8.3.4 and 9.0.3, with a genuinely failing test:
        #   control                             exit=1 blamed=[branch]
        #   FORCE_COLOR=1 / PY_COLORS=1         exit=1 blamed=[]
        #   addopts="--color=yes"               exit=1 blamed=[]
        #   each of the three + `--color=no`    exit=1 blamed=[branch]
        # Route (c), pytest leg: every scoped path is `./`-PREFIXED so a
        # flag-shaped filename cannot be consumed as an option. A directory
        # named `-p no:cacheprovider` is otherwise parsed as a plugin flag and
        # the whole suite runs — that is the SILENT shape, and the dangerous
        # one. Re-measured on the canonical 3.11.13 / pytest 9.0.3: directories
        # named `--help` and `--co` do NOT exit 0 as an earlier draft of this
        # note claimed; both exit 4 (`error: unrecognized arguments`), which
        # this branch already refuses as a no-run code, so they were always
        # fail-closed. Prefixed, all three exit 1 and attribute correctly. The
        # prefix makes the argument unambiguously a path without changing what
        # pytest reports.
        #
        # `--` is NOT the fix here, and it fails on BOTH axes. Whether pytest
        # honours it for a dash-leading path depends on the interpreter AND on
        # the pytest version — neither alone. Collected node-id SETS, the
        # flag-shaped-directory rows, six (interpreter, pytest) pairs:
        #   3.11.13/8.3.4 yes   3.12.7/8.3.4 yes
        #   3.11.13/9.0.3  NO   3.12.3/9.0.3  NO
        #   3.13.6/9.0.3  yes   3.14.7/9.0.3 yes
        # `./` yields the scoped set in all six. A direct `argparse.parse_args`
        # probe honours `--` everywhere, so the divergence is in pytest's own
        # `_parse_optional` override; 9.0.3 is where it regressed for <=3.12.
        # This project declares `requires-python = ">=3.11"` and CI tests 3.11
        # and 3.12, so on the pair this project actually runs — 9.0.3 on 3.11
        # or 3.12 — `--` is INERT and closes nothing.
        #
        # And where it is honoured it ADDS A REFUSAL, which this pass may not
        # do. Real consumer, a project whose `addopts` contribute a POSITIONAL
        # test path (route (a)'s own shape, an ordinary idiom) plus a branch
        # whose test genuinely fails, i.e. legitimate work the gate passes
        # today: on pytest 8.3.4 — both 3.11.13 and 3.12.7 — the prepended
        # positional plus the separator cannot match argparse's positional
        # pattern, pytest exits 4 (`error: unrecognized arguments: --`) and the
        # gate refuses it as a no-run code. `./` is PASS on all six pairs, i.e.
        # it adds no refusal anywhere. That is the asymmetry the whole batch
        # ships under: a false pass inside a stated boundary is licensable,
        # blocking legitimate work never is.
        #
        # The npm leg takes the SAME `./` prefix (see the block above), and
        # for the same reason. An earlier pass of this file claimed here that
        # "the npm leg's `--` DOES ship … a different mechanism"; it does not
        # ship, and the two legs are not different mechanisms — both are a
        # flag-shaped positional, and one transform closes both.
        #
        # Attribution is unaffected: pytest reports `FAILED tests/x.py::t` for
        # both `tests/x.py` and `./tests/x.py`, measured, so the `FAILED <file>`
        # parse and the `scoped` membership test still agree.
        # ISSUE-126. REFUSAL DECISION for this site: refuse. This gate exists
        # to establish that the branch's own tests fail, and a declared
        # canonical environment it cannot construct means it has no subject to
        # establish — running a different interpreter would answer a different
        # question. Same choice `verify_gates`' unit gate makes.
        red_argv, red_interp, red_refusal = _pytest_prefix(wt_path, gate="implement/red")
        if red_refusal:
            print(f"FAIL: RED phase — {red_refusal}")
            _print_interpreter(red_interp)
            return False
        cmd = [
            *red_argv, "-m", "pytest", "-q", "--tb=short", "-rfE", "--color=no",
            *(f"./{path}" for path in scoped),
        ]
        no_run_codes = (4, 5)
        attributes_failures = True

    if not scoped:
        detected = ", ".join(
            name for name, present in (("pytest", has_python), ("npm test", has_js))
            if present
        ) or "none"
        print(
            f"FAIL: RED phase — the branch changed {len(all_test_files)} test file(s) "
            f"but none that {runner} can execute: {', '.join(all_test_files)}"
        )
        print(f"  Runners detected in this project: {detected}.")
        print("  Inconclusive: RED cannot be judged without a runnable branch test.")
        return False

    result = (_run(cmd, cwd=wt_path, timeout=timeout, env=run_env)
              if run_env is not None else _run(cmd, cwd=wt_path, timeout=timeout))

    # ISSUE-117: branch on WHO chose the code, not on the number. The two
    # synthesised outcomes are could-not-compute and name their own reason; a
    # code the child chose is the runner's verdict, with exactly one exception
    # (the shell's evidence, below).
    synthesised = _synthesised_reason(result)
    if synthesised == _SYNTHESISED_TIMEOUT:
        print(
            f"FAIL: RED phase — test run timed out after {timeout}s — the kit's own "
            f"bound stopped {runner}, which chose no exit code (synthesised exit "
            f"{result.returncode}) — inconclusive, cannot verify genuine RED"
        )
        print(f"  Scope requested: {', '.join(scoped)}")
        return False
    if synthesised == _SYNTHESISED_BINARY_ABSENT:
        print(
            f"FAIL: RED phase — {runner} could not be executed: '{cmd[0]}' is not on "
            f"PATH, so no child ran and no child chose an exit code (synthesised exit "
            f"{result.returncode}) — inconclusive, cannot verify genuine RED"
        )
        print(f"  Scope requested: {', '.join(scoped)}")
        return False
    if synthesised is not None:
        # Fail-CLOSED catch-all. The two arms above are a whitelist of two tag
        # values, and before this the default for an unrecognised tag was the
        # default for `None` — "the child chose this code", i.e. certify. The
        # tag's whole premise is that only the kit writes it, so a tag the kit
        # wrote and this function does not recognise is by construction a run
        # the kit could not complete. Unreachable on today's `_run` (two
        # writers, both named above), therefore it adds exactly zero refusals;
        # it exists so the next `except` arm added to `_run` cannot turn a
        # no-run into a silent green.
        print(
            f"FAIL: RED phase — the kit could not run {runner} ({synthesised}; "
            f"synthesised exit {result.returncode}) — inconclusive, cannot "
            f"verify genuine RED"
        )
        print(f"  Scope requested: {', '.join(scoped)}")
        return False
    if result.returncode == 127 and _shell_said_command_not_found(result.stderr):
        # The child chose 127, but the shell underneath it says the command
        # never existed: npm's `test` script naming a binary that is not
        # installed. Narrowed to this CONJUNCTION rather than the bare code,
        # because npm forwards exit codes verbatim and a runner reporting
        # exactly 127 failures is legitimate work the gate may not block.
        # The conjunction is a strict SUBSET of the code-only refusal it
        # replaces, so it can only remove refusals, never add one.
        print(
            f"FAIL: RED phase — {runner} could not be executed (exit 127, and the "
            f"shell reported the command does not exist) — inconclusive, cannot "
            f"verify genuine RED"
        )
        print(f"  Scope requested: {', '.join(scoped)}")
        print(f"  The shell said: {_quote_child_stderr(result.stderr)}")
        return False
    if result.returncode in no_run_codes:
        print(
            f"FAIL: RED phase — {runner} evaluated none of the branch's own tests "
            f"(exit {result.returncode}: nothing collected / usage error) — "
            f"inconclusive, cannot verify genuine RED"
        )
        print(f"  Scope requested: {', '.join(scoped)}")
        # ISSUE-140: a usage error names its cause on stderr (an option no
        # installed plugin registers, for one), and without this line the
        # refusal read the same for "the scope matched nothing" and "the
        # environment cannot run this command".
        said = _stderr_cause(result.stderr)
        if said:
            print(f"  The runner said: {_quote_child_stderr(said)}")
        return False
    if result.returncode == 0:
        print("FAIL: RED phase — tests passed but should fail before implementation.")
        print(f"  The branch's own tests all passed: {', '.join(scoped)}")
        print("  TDD requires: write failing tests first, then implement to make them pass.")
        print("  An unrelated failure elsewhere in the suite no longer certifies RED (ISSUE-103).")
        return False

    output = result.stdout or ""
    failed = _failed_test_files(output, scoped)
    if failed:
        # Report what the summary SAID, not what happened. The old line read
        # "— failing: <path>", which asserts an attribution as established;
        # SPEC-103 declines that property, so the claim is deleted and the fact
        # is kept.
        print(
            f"PASS: RED phase — the branch's own tests fail as expected "
            f"(exit {result.returncode})"
        )
        print(f"  {runner}'s summary blamed: {', '.join(failed)}")
        print(
            "  Attribution is file-level and HEURISTIC, not established — see "
            "docs/specs/SPEC-103.md for what this verdict does and does not prove."
        )
        return True

    # Nothing in the branch's own delta was blamed. The exit code alone is not
    # evidence a branch test failed, so refuse — but say WHICH empty case this
    # is, because the two send the implementer to different places.
    if attributes_failures:
        blamed = _blamed_test_files(output)
        if blamed:
            print(
                f"FAIL: RED phase — {runner} exited {result.returncode} but blamed no "
                f"test file in the branch's own delta — inconclusive, cannot verify "
                f"genuine RED"
            )
            print(f"  Scope requested: {', '.join(scoped)}")
            print(
                f"  {runner} blamed: {', '.join(blamed)} — outside the branch's delta, "
                f"so this exit does not show the branch's own tests failing (an "
                f"extra test path in the project's addopts reaches this)."
            )
        elif _summary_section_suppressed(output):
            # COULD NOT COMPUTE, not computed-and-empty. The run reported
            # failures and printed no summary section to attribute them from,
            # so fall back to the declared weaker property rather than refuse a
            # genuine RED. Measured: `addopts = "--no-summary"` refused every
            # genuine RED before this branch existed, and `-rfE` on the command
            # line does not override it.
            print(
                f"PASS: RED phase — the branch's own tests fail as expected "
                f"(exit {result.returncode})"
            )
            print(f"  Scope requested: {', '.join(scoped)}")
            print(
                f"  Per-file attribution could not be computed: {runner} reported "
                f"failing tests but printed no '{_PYTEST_SUMMARY_HEADER}' section "
                f"(measured route: `--no-summary` in the project's addopts). This "
                f"verdict rests on the exit code alone — see docs/specs/SPEC-103.md."
            )
            return True
        else:
            # Computed, and empty. Measured routes: a `--cov-fail-under`
            # threshold (exit 1 alongside `1 passed`) and pytest not installed
            # (exit 1 with empty output). No cause is named, because the gate
            # cannot distinguish them from this stream — the two it used to
            # name were both printed on the forced-colour route, where neither
            # was the cause.
            print(
                f"FAIL: RED phase — {runner} exited {result.returncode} but reported no "
                f"test failure at all — inconclusive, cannot verify genuine RED"
            )
            print(f"  Scope requested: {', '.join(scoped)}")
            print(
                f"  Nothing failed, so this exit came from something other than the "
                f"branch's tests. Re-run `{' '.join(cmd)}` in the worktree to see "
                f"what produced it."
            )
        return False

    # Runners with no per-file parser keep the legacy "non-zero is RED"
    # contract — see the hazard note's residual on this — except when the
    # runner itself said it ran no test (SPEC-179): a broken jest config
    # exits 1 like a failing test.
    output = (result.stdout or "") + "\n" + (result.stderr or "")
    whole = _whole_delta(wt_path, base) if sole == "vitest" else None
    refusal = _npm_red_refusal(output, scoped if names_files else (),
                               Path(wt_path), changed=all_files,
                               mocha=mocha_alone,
                               # SPEC-187 needs the WHOLE delta, and
                               # refuses nothing when it is not known.
                               config_load=whole is not None,
                               delta=whole or (), excused=excused)
    if refusal is not None and refusal[0] == "failed-excused":
        print(
            f"FAIL: RED phase — {runner} exited {result.returncode} but every "
            f"test file its output names as failed compares only literals and "
            f"was not counted as a test — the branch's own tests did not fail "
            f"in this run"
        )
        print(f"  Scope requested: {', '.join(scoped)}")
        print(f"  Named as failed: {_quote_child_stderr(refusal[1])}.")
        return False
    if refusal is not None and refusal[0] == "failed-elsewhere":
        print(
            f"FAIL: RED phase — {runner} exited {result.returncode} but the test "
            f"files its output names as failed are outside the branch's own "
            f"delta — inconclusive, cannot verify genuine RED"
        )
        print(f"  Scope requested: {', '.join(scoped)}")
        print(f"  Named as failed: {_quote_child_stderr(refusal[1])}. The output "
              "counts no other failed file, so the branch's own tests did not "
              "fail in this run (if the run was wider than the scope, "
              "scripts.test did not pass the scope on to the runner).")
        return False
    if refusal is not None and refusal[0] in ("all-pass", "all-skipped"):
        said = ("every test passed" if refusal[0] == "all-pass"
                else "no test failed — every test it counted was skipped or todo")
        print(
            f"FAIL: RED phase — {runner} exited {result.returncode} but its output "
            f"says {said} ({refusal[1]!r}) and a coverage threshold was "
            f"missed — the branch's tests do not fail, so this is not RED"
        )
        print(f"  Scope requested: {', '.join(scoped)}")
        print(f"  The output says a coverage threshold was missed "
              f"({_coverage_message(_SGR_RE.sub('', output))!r}): that, not a "
              "failing test, is what exited non-zero. Write a test that fails "
              "without the implementation.")
        return False
    no_run = refusal[1] if refusal is not None else None
    if no_run is not None:
        print(
            f"FAIL: RED phase — {runner} exited {result.returncode} but its output "
            f"says no test ran ({no_run!r}) — inconclusive, cannot verify genuine RED"
        )
        print(f"  Scope requested: {', '.join(scoped)}")
        if no_run.startswith("Your test suite must contain"):
            print("  A scoped test file loaded but defines no test: add the failing "
                  "test it is meant to hold.")
        elif no_run.startswith(_CONFIG_NOT_LOADED):
            # SPEC-187. Not the generic line: "a configuration error" sends
            # the reader to edit a config that is the base branch's.
            print("  vitest could not load its config: the package named above is "
                  "declared in package.json and is not installed in this worktree, "
                  "and the branch changed neither the config nor package.json. "
                  "Install the worktree's dependencies from its lockfile (`npm ci`) "
                  "and run the gate again.")
        else:
            print(f"  Re-run `{' '.join(cmd)}` in the worktree: the runner stopped "
                  f"before loading any test file (a configuration error, or no file "
                  f"matched the scope). A test file that fails to load — a module not "
                  f"written yet — is RED and is not refused here.")
        return False
    failed = _npm_failed_files(output)
    own = _in_scope(failed, scoped) if failed else []
    if failed and not own:
        # Read completely and none is the branch's own, yet not refused: the
        # run is not one jest or vitest command, or a named file refers to a
        # scoped one, or could not be opened to check.
        print(
            f"PASS: RED phase — {runner} failed (exit {result.returncode}) on the "
            f"run the scope was passed to — scope requested: {', '.join(scoped)} "
            f"(per-file attribution unavailable from {runner}'s output)"
        )
        print(f"  The output names as failed: "
              f"{_quote_child_stderr(', '.join(failed))} — none of them a scoped "
              "file by name. Certified on the exit code, not refused: a scoped "
              "file may be loaded by one of those, or another runner in "
              "scripts.test may have failed without naming a file "
              "(docs/specs/SPEC-135.md).")
        return True
    if own:
        print(
            f"PASS: RED phase — the branch's own tests fail as expected "
            f"(exit {result.returncode}) — scope requested: {', '.join(scoped)}"
        )
        print(f"  {runner}'s output names as failed: "
              f"{_quote_child_stderr(', '.join(own))}")
        return True
    # SPEC-135: which files failed could not be read (mocha and TAP name
    # none; a custom reporter or a monorepo prefix hides jest's and
    # vitest's). The direction chosen is to certify, and the line says so:
    # refusing would block every project whose reporter the kit cannot
    # read, and a refusal filter may not add that (SPEC-103).
    print(
        f"PASS: RED phase — {runner} failed (exit {result.returncode}) on the "
        f"run the scope was passed to — scope requested: {', '.join(scoped)} "
        f"(per-file attribution unavailable from {runner}'s output)"
    )
    print("  Which test files failed could not be read from this output, so the "
          "verdict rests on the exit code: it does not show that the branch's "
          "own tests are the ones that failed, or that the scope reached the "
          "runner. Certified, not refused, because refusing would block every "
          "project whose reporter the kit cannot read (docs/specs/SPEC-135.md).")
    return True


def verify_implement_tests_written(issue_id: str, **_) -> bool:
    """Verify that test files were actually created or modified for this issue."""
    wt_path = _find_worktree_path(issue_id)
    if not wt_path:
        print(f"FAIL: no worktree found for {issue_id}")
        return False

    plan_high, _, plan_note = _plan_risk_decision(Path(wt_path))
    for line in plan_note:
        print(line)

    base = _default_branch()
    # ISSUE-182: in a clone where the default branch is only `origin/<base>`,
    # `git diff <base>` failed and committed test files were reported as
    # never written. The same rescue as `implement/red`; with neither form
    # resolvable the verdict is unchanged, and the scope is said to be partial.
    resolved = _resolve_delta_base(wt_path, base)
    if resolved is None:
        print(
            f"UNVERIFIED scope: neither '{base}' nor 'origin/{base}' resolves in "
            f"the worktree, so only uncommitted and untracked files are seen — "
            f"committed test files are not, and every scope reported below is "
            f"UNVERIFIED, not computed."
        )
        own_delta = False
    else:
        base = resolved
        own_delta = _merge_base(wt_path, base) is not None
        if not own_delta:
            _print_unverified_two_dot_scope(base)

    # Scope to the branch's own delta (merge-base diff) and keep only files that
    # actually exist in the worktree, so a stale base can't inject a phantom test
    # path that then fails the hollow-test check (ISSUE-048).
    all_files = _existing(wt_path, _changed_files_vs_base(wt_path, base))

    # Match test files: test_*.py, *_test.py, *.spec.ts, *.test.ts, etc.
    # Shared classifier (ISSUE-094) — the same one `implement/red` uses. These
    # two sites carried byte-identical copies, which is how one gate could have
    # been fixed and the other left red on the same branch.
    all_test_files = _branch_test_files(all_files, wt_path)

    # Maestro flows are counted SEPARATELY, not folded into
    # `_branch_test_files`. That helper also feeds `implement/red`, which RUNS
    # what it returns; a yaml flow is not a runnable pytest/jest target, and
    # adding it there would hand `red` a file it cannot execute. Flows are
    # platform-gated at this call site rather than inside the oracle, so a web
    # issue cannot satisfy its e2e rule with a flow (SPEC-146).
    platform = _issue_platform(issue_id)
    # Flows are found regardless of platform and FILTERED after, so the refusal
    # below can tell "you wrote no test" from "you wrote a flow that does not
    # count here". A message asserting the first to an author looking at the
    # flow they just wrote is the opposite of the truth for that author.
    #
    # `flows_among` content-checks: a file is a flow only if it declares
    # `appId:` as Maestro requires. Keying on the path alone accepted
    # `.maestro/config.yaml`, `e2e/fixtures/users.yaml`,
    # `e2e/docker-compose.yaml` and a CI workflow containing the token
    # `assertVisible`, and excluding `node_modules/` in one half of the oracle
    # and not the other let a DEPENDENCY's flow satisfy this blocking rule.
    all_flows = mobile_e2e.flows_among(all_files, Path(wt_path))
    flows = all_flows if platform == "mobile" else []

    # Three states, because each needs a different sentence. A flow that only
    # `runFlow:`s into a subflow has delegated its assertion to a file that may
    # already be on the base branch, so this checkpoint would never see it —
    # refusing those was measured as a false block.
    flow_state = {f: mobile_e2e.read_flow(Path(wt_path) / f)[0] for f in flows}
    asserting = [f for f, s in flow_state.items()
                 if s in ("asserts", "delegates")]
    launch_only = [f for f, s in flow_state.items() if s == "none"]
    unreadable = [f for f, s in flow_state.items() if s == "unreadable"]

    # The unlock uses the SAME set as the credit. Guarding on `flows`
    # (every state) while everything downstream counted `asserting` let a
    # branch whose only change was a launch-only flow reach the end and print
    # `PASS: 0 test file(s) with real assertions:` — a blocking gate passing on
    # zero evidence, two lines below its own "was not counted" note. Measured on
    # a `UI: false`, `Platform: mobile` issue, which is what ISSUE-146 itself is.
    if not all_test_files and not asserting:
        if launch_only:
            print(f"FAIL: Maestro flow(s) with no assertion: "
                  f"{', '.join(launch_only)}")
            print("  Maestro nests commands under `repeat:`, `retry:` and "
                  "`when:`; an assertion inside one of those counts. What does "
                  "not count is a flow built only from navigation commands.")
            print(f"  Add one of: {', '.join(mobile_e2e.ASSERTION_COMMANDS)}, "
                  f"or delegate with "
                  f"{' / '.join(mobile_e2e.DELEGATION_COMMANDS)}.")
        if unreadable:
            print(f"FAIL: Maestro flow(s) could not be read: "
                  f"{', '.join(unreadable)}")
            print("  Check the file's permissions and encoding. This gate "
                  "cannot tell whether an unreadable flow asserts anything, "
                  "and will not assume it does.")
        if launch_only or unreadable:
            # BOTH causes, then return. The first version returned after the
            # launch-only branch, so a branch carrying one of each named only
            # the launch-only file and the author paid two round trips. The
            # sibling site below already printed both.
            return False
        print("FAIL: no test files were created or modified.")
        print("  Every new behavior must have at least one test.")
        print("  Expected: test_*.py, *_test.py, *.spec.ts, or files in tests/ directory")
        if all_flows:
            # States the fact, and stops. "Set that field if it should" was
            # remediation advice an engine should not give: replayed literally
            # on a `Platform: desktop` issue it made an Electron app pass with
            # a Maestro flow. Whether this issue is mobile is the author's to
            # know, and mislabelling it is not a fix.
            print(f"  Found Maestro flow(s): {', '.join(all_flows)}. A flow "
                  f"counts as an e2e test only for `Platform: mobile`, and "
                  f"this issue is `Platform: {platform}`.")
        return False

    # Verify test files contain real assertions (not hollow tests)
    shallow_files = [f for f in all_test_files
                     if not _has_real_tests(f, wt_path, refuse_empty_js=own_delta)]
    if own_delta:
        shallow_files, excused = _excuse_literal_only(
            shallow_files, all_test_files, wt_path, other_evidence=bool(asserting))
        all_test_files = [f for f in all_test_files if f not in excused]
    if shallow_files:
        print(f"FAIL: test files exist but contain no real assertions: {', '.join(shallow_files)}")
        print("  Each test file must contain at least one test function with assertions.")
        print("  Python: def test_*() with assert/assertEqual/raises/mock")
        print("  JS/TS: it()/test() with expect/toBe/toEqual/toThrow")
        if own_delta:
            _print_literal_only_note(shallow_files, wt_path)
        return False

    # Check test type coverage based on issue characteristics
    e2e_pattern = re.compile(r"(?:^|/)(?:e2e|tests/e2e)/")
    integration_pattern = re.compile(r"(?:^|/)(?:integration|tests/integration)/")
    e2e_files = sorted(set(
        [f for f in all_test_files if e2e_pattern.search(f)] + asserting))

    # A non-asserting flow is only a FAILURE when a flow is the evidence being
    # relied on. The first version refused unconditionally over every flow in
    # the delta, before `_is_ui_issue` and before `_has_real_tests` — so a
    # branch adding a real Playwright spec plus an `e2e/helpers/open_app.yaml`
    # failed, and so did a `UI: false` Python-only issue that happened to touch
    # `e2e/nav.yaml`. Four such combinations were measured passing on `main`
    # and failing here. Blocking legitimate work has no licensable form.
    # ...and NOT when the gate that would run the flow is disabled. The
    # relaxation `_e2e_gate_disabled` exists for sat BELOW this refusal, so a
    # navigation-helper flow defeated it: measured with
    # `| e2e-mobile | no | yes |` in the worktree's plan, a `UI: true`
    # `Platform: mobile` issue carrying a real passing `tests/test_toast.py`
    # AND an `e2e/open_chat.yaml` exited 1 with "Maestro flow(s) with no
    # assertion", while the byte-identical branch with the flow DELETED exited
    # 0. The refusal told the author to add an assertion to a gate that will
    # never run — the block SPEC-146 Option B exists to remove, reachable only
    # when the branch happens to carry a flow.
    _relax = _e2e_gate_disabled(platform, wt_path)
    if (launch_only or unreadable) and not e2e_files and not _relax \
            and _is_ui_issue(issue_id):
        if unreadable:
            # Its own sentence. A `chmod 000` flow that DID contain
            # `- assertVisible: "Send"` was reported as "asserts nothing. Add
            # one of: assertVisible, …" — advice to add what was already there,
            # with no mention that the file could not be read.
            print(f"FAIL: Maestro flow(s) could not be read: "
                  f"{', '.join(unreadable)}")
            print("  Check the file's permissions and encoding. This gate "
                  "cannot tell whether an unreadable flow asserts anything, "
                  "and will not assume it does.")
        if launch_only:
            print(f"FAIL: Maestro flow(s) with no assertion: "
                  f"{', '.join(launch_only)}")
            print("  A flow built only from navigation commands (launchApp, "
                  "tapOn, inputText, scroll) asserts nothing.")
            print(f"  Add one of: {', '.join(mobile_e2e.ASSERTION_COMMANDS)}, "
                  f"or delegate with "
                  f"{' / '.join(mobile_e2e.DELEGATION_COMMANDS)}.")
        return False
    integration_files = [f for f in all_test_files if integration_pattern.search(f)]

    # UI issues should have e2e tests
    if _is_ui_issue(issue_id) and not e2e_files:
        # Every form named below is a form the rule ACCEPTS. The message this
        # replaces recommended `Mobile: e2e/*.yaml`, which the rule rejected —
        # measured: a branch adding `e2e/chat.yaml` with `assertVisible` got
        # `FAIL: no test files were created or modified`, while an
        # `e2e/chat.test.ts` containing only `expect(true).toBe(true)` passed.
        # A blocking control that refuses the right artefact and accepts a
        # hollow one teaches the agent to write the hollow one.
        disabled_gate = _e2e_gate_disabled(platform, wt_path)
        if disabled_gate == _NO_GATE:
            print(f"WARN: {issue_id} is a UI issue with no e2e test, and this "
                  f"kit has no e2e gate NAMED for `Platform: {platform}` — "
                  f"`GATE_REGISTRY` carries `e2e-web` and `e2e-mobile` only.")
            # NOT "so nothing would run one". Gate selection is by PROJECT
            # DETECTION (`run_applicable_gates` -> `detect_platforms`), not by
            # the issue's `Platform:` field: measured on an Electron project
            # (`devDependencies.electron` + `dependencies.react`),
            # `detect_platforms` returns `{'web'}` and `e2e-web` IS selected.
            # The requirement is dropped here, so the premise it is dropped on
            # must be one the code cannot contradict.
            print(f"  A gate may still run based on what the PROJECT detects "
                  f"as (an Electron app that ships a web bundle selects "
                  f"`e2e-web`); what this kit does not have is a gate keyed to "
                  f"`Platform: {platform}`.")
            print("  The e2e requirement is NOT enforced for this issue. The "
                  "screen is unverified: review it by hand.")
        elif disabled_gate:
            # SPEC-146 Option B. The project has said this gate does not run,
            # so demanding a file for it blocks work nothing can verify. Stated
            # rather than silently skipped, and NOT a pass the reviewer can
            # miss: the override is named so the next reader sees why the rule
            # relaxed instead of finding it absent.
            print(f"WARN: {issue_id} is a UI issue with no e2e test, and "
                  f"`{disabled_gate}` is disabled in docs/test_plan.md's Gate "
                  f"Overrides — so nothing would run one.")
            print(f"  The e2e requirement is NOT enforced for this issue. The "
                  f"screen is unverified: review it by hand, or re-enable "
                  f"`{disabled_gate}`.")
        else:
            print(f"FAIL: {issue_id} is a UI issue but no e2e test files found")
            print("  UI issues must include at least one e2e test.")
            print("  Web: tests/e2e/*.spec.ts")
            print("  Mobile (Platform: mobile): a Maestro flow under e2e/ or "
                  ".maestro/ (*.yaml, *.yml) with an assertion command, or "
                  "e2e/*.test.ts")
            if platform != "mobile" and all_flows:
                # States the fact and stops. The deleted half of this sentence
                # was "set `Platform: mobile` if it should", and replaying it
                # literally made an Electron app pass with a Maestro flow. The
                # first fix removed the site in the no-test-files branch and
                # left this one — while its own comment declared the advice
                # something an engine should not give.
                print(f"  The Maestro flow(s) in this branch "
                      f"({', '.join(all_flows)}) count as an e2e test only "
                      f"for `Platform: mobile`, and this issue is "
                      f"`Platform: {platform}`.")
            return False

    # Issues touching high-risk flows should have integration tests
    if plan_high and not integration_files and _integration_gate_disabled(wt_path):
        print("NOTE: High-risk flows in test_plan.md and no integration tests "
              "— `integration` is disabled in docs/test_plan.md's Gate "
              "Overrides, so none are asked for")
    elif plan_high and not integration_files:
        print(f"WARN: High-risk flows in test_plan.md but no integration tests found")
        # ISSUE-159: the advice names what this check COUNTS — a test file
        # under an `integration/` directory (`integration_pattern`). It used
        # to name a pytest marker, which this check never reads, in every
        # project including JS-only ones.
        print("  Consider adding a test file under an `integration/` directory "
              "(e.g. tests/integration/) — that path is what this check counts")
        # Warning only — not all issues touch high-risk flows

    # AC coverage check — now blocking
    # Flows are included: a mobile issue whose only change is a flow would
    # otherwise have empty test content here, and every AC would read as
    # uncovered — a blocking fail for the artefact this issue exists to accept.
    # Their COMMAND NAMES are stripped first: `assertVisible` contains
    # `visible`, the commonest word in a UI acceptance criterion, and measured,
    # ACs reading "then the retry banner is visible" were scored as covered by a
    # flow asserting something else entirely. The command vocabulary must not be
    # its own evidence.
    # PER FILE, and only for the flows. `strip_text_of` used to be keyed on
    # "does any flow assert" and then applied to every counted file, so the
    # Maestro vocabulary was stripped out of TypeScript and Python sources too.
    # `_SUB_KEY_RE` is line-initial-key shaped, which is exactly what a TS
    # object literal looks like: measured on one `tests/e2e/chat.spec.ts`
    # containing `  timeout: 30000,` and ACs mentioning "timeout" — spec alone
    # exit 0, spec plus a LAUNCH-ONLY flow exit 0, spec plus an ASSERTING flow
    # **exit 1** with "2 AC item(s) have no corresponding test coverage". The
    # only variable was whether a different file asserted, and the printed
    # cause named the wrong thing entirely. A control may never license
    # blocking legitimate work.
    flow_set = set(asserting)
    ac_fail = _check_ac_test_coverage(
        issue_id, wt_path, sorted(set(all_test_files + asserting)),
        strip_text_of=lambda text, _path=None: (
            mobile_e2e.strip_commands(text) if _path in flow_set else text),
        # A counted flow asserts by the mobile verdict (it may delegate to a
        # sub-flow); a YAML file it did not count does not (ISSUE-195).
        flow_asserts=lambda _path: _path in flow_set)
    if ac_fail:
        return False

    counted = sorted(set(all_test_files + asserting))
    if launch_only:
        # Not a failure here — other evidence carried the issue — but silence
        # would read as "this flow counted".
        print(f"  NOTE: {', '.join(launch_only)} asserted nothing and was not "
              f"counted as an e2e test.")
    if unreadable:
        print(f"  NOTE: {', '.join(unreadable)} could not be read and was not "
              f"counted as an e2e test.")
    print(f"PASS: {len(counted)} test file(s) with real assertions: "
          f"{', '.join(counted)}")
    if e2e_files:
        print(f"  e2e: {', '.join(e2e_files)}")
    if integration_files:
        print(f"  integration: {', '.join(integration_files)}")
    return True


_MIN_COVERAGE = 60  # Minimum line coverage percentage


def _run_python_tests_with_coverage(cwd: str | None, argv: list[str] | None = None) -> bool:
    """Run pytest with coverage and enforce minimum threshold.

    ISSUE-126: `argv` is the interpreter prefix the CALLER resolved, so one
    checkpoint invocation cannot report two different interpreters for the same
    run. It defaults to a fresh resolution for any direct caller, and to bare
    `python3` only if that resolution itself is unavailable.
    """
    timeout = _test_timeout()
    cov_argv = list(argv) if argv else _pytest_prefix(cwd or ".", gate="implement/test")[0]
    if not cov_argv:
        cov_argv = ["python3"]
    result = _run(
        [
            *cov_argv, "-m", "pytest", "-q", "--tb=short",
            "--cov=.", "--cov-report=term-missing",
            f"--cov-fail-under={_MIN_COVERAGE}",
        ],
        cwd=cwd,
        timeout=timeout,
    )

    if result.returncode != 0:
        stderr_lower = (result.stderr or "").lower()
        # pytest-cov not installed — fall back to plain pytest
        if "no module named" in stderr_lower or "unrecognized arguments: --cov" in stderr_lower:
            print(f"WARN: pytest-cov not available, running without coverage enforcement")
            result = _run([*cov_argv, "-m", "pytest", "-q", "--tb=short"], cwd=cwd, timeout=timeout)
            if result.returncode != 0:
                print(f"FAIL: pytest failed (exit {result.returncode})")
                if result.stdout:
                    print(result.stdout[-500:])
                return False
            return True

        print(f"FAIL: pytest failed (exit {result.returncode})")
        if result.stdout:
            print(result.stdout[-500:])
        return False

    return True


def _run_js_tests_in_worktree(cwd: str | None) -> bool:
    """Run JS/TS test suite if package.json has a test script."""
    wt = Path(cwd) if cwd else Path.cwd()
    pkg_json = wt / "package.json"
    if not pkg_json.exists():
        return True

    try:
        pkg = json.loads(pkg_json.read_text(encoding="utf-8"))
        if "test" not in pkg.get("scripts", {}):
            return True  # No test script defined
    except (OSError, json.JSONDecodeError):
        return True

    # `wt`, not `cwd`: `verify_implement_test` sets `cwd = wt_path if wt_path
    # else None`, so on an issue with no registered worktree the first version
    # reached `Path(None)` and raised `TypeError` — a traceback instead of a
    # verdict, for EVERY JS project on this leg, including one whose
    # `scripts.test` is the measured-safe `jest --ci`. `wt` is the Path this
    # function already resolved three lines above.
    watch_refusal = _npm_watch_mode_refusal(wt)
    if watch_refusal is not None:
        print(f"FAIL: {watch_refusal}")
        return False

    result = _npm_test_for_a_verdict(wt, cwd, _test_timeout())
    if result.returncode != 0:
        print(f"FAIL: npm test failed (exit {result.returncode})")
        if result.stdout:
            print(result.stdout[-500:])
        return False
    return True



# ISSUE-122: `--passWithNoTests` is JEST'S flag, and handing it to a runner that
# does not recognise it is not harmless — it is the difference between a correct
# refusal and a false RED, in whichever direction that runner happens to break.
#
# Measured at real runners (node v22.18.0, npm 11.5.2). For a RED gate, exit 0
# means "tests passed" so the phase correctly FAILS, and a non-zero exit means
# "tests failed" so the phase PASSES; a run where NO test executed but the runner
# exits non-zero is therefore a FALSE RED — the gate certifies a failing test
# that never ran.
#
#   runner       scope                    without the flag        with the flag
#   -----------  -----------------------  ----------------------  ----------------
#   jest 29.7.0  real file, no testMatch  exit 1 -> FALSE RED     exit 0 -> refuse
#   vitest 3.2.7 real file, no include    exit 1 -> FALSE RED     exit 0 -> refuse
#   mocha 10.8.2 .js file it CAN run      exit 0 -> refuse        scope destroyed
#   mocha 10.8.2 .tsx with no loader      exit 1 -> FALSE RED     scope destroyed
#   mocha 10.8.2 path that does not exist exit 1 -> FALSE RED     scope destroyed
#
# ─── Reworked after the independent review of PR #176, which reproduced a
# REGRESSION in the first version and refuted one of its stated premises.
#
# (1) THE DEFAULT FOR AN UNIDENTIFIED RUNNER IS TO SEND. The first version
#     withheld, and withholding is the FALSE RED direction for jest. The
#     identification reads `package.json`, so it misses every jest project whose
#     runner sits behind a WRAPPER — `react-scripts test`, `craco test`,
#     `vue-cli-service test:unit`, `nx run-many -t test`, `turbo run test`,
#     `npm run test --workspaces` — none of which name jest in `scripts.test` or
#     in their own dependency list, while jest does the work. Reproduced
#     end-to-end: a wrapper project with a real jest 29.7.0 was REFUSED on `main`
#     and CERTIFIED RED with zero tests executed on the first version of this
#     change. That is a net regression over the defect it set out to fix, and it
#     falsified this issue's own AC-3.
#
#     So "always inject" and "never inject" are BOTH wrong, and the measured
#     reason is sharper than the first version understood: both defaults license
#     a false pass, because the flag is not the discriminator the gate needs.
#     What the gate actually needs to know is WHETHER ANY TEST RAN; the flag only
#     coerces the exit code of the no-run case for the runners that happen to
#     have it. Sending by default is strictly better than `main` nowhere and
#     better than withholding in the common case: it reproduces `main`'s
#     behaviour everywhere except where mocha is POSITIVELY identified, which is
#     the only population this issue set out to fix.
#
# (2) THE "DECLARES BOTH -> BAD" RULE IS NOW IMPLEMENTED, NOT JUST DOCUMENTED.
#     The first version's docstring stated it while the code short-circuited on
#     `scripts.test` and never reached the dependency list, so
#     `{"scripts": {"test": "jest"}, "devDependencies": {"jest": …, "mocha": …}}`
#     resolved to SEND. Bad runners are now checked in BOTH sources before any
#     good one is considered.
#
# (3) "mocha never needs the flag" IS FALSE and is withdrawn. The first version
#     argued mocha runs whatever explicit paths it is handed rather than
#     filtering them through a `testMatch`, so the no-match case cannot arise.
#     Measured otherwise, as the table above now records: handed a `.tsx` file it
#     has no loader for, or a path that does not exist, mocha exits non-zero with
#     ZERO tests run — a false RED on this leg, since `no_run_codes = ()`. The
#     flag does not fix that (it destroys the scope instead, and in a project with
#     a `./test/` directory the DEFAULT suite then runs, so the gate can certify
#     RED off an unrelated standing failure). Withholding from mocha is therefore
#     an improvement, not a cure, and the residual is tracked separately rather
#     than claimed closed here: the npm leg cannot distinguish "no test ran" from
#     "a test ran and failed" for ANY runner. (Narrowed by ISSUE-179 for jest
#     and vitest: a run whose output says no test ran and reports no failed
#     test is refused — `_npm_red_refusal`, SPEC-179/180. Mocha and other runners
#     remain as stated.)
#
# ─── Second rework, after the re-review of PR #176, which found the first
# rework's dependency matching to be a REGRESSION of its own.
#
# (4) `scripts.test` IS THE COMMAND LINE; THE DEPENDENCY LIST IS ONLY A FALLBACK.
#     The first rework checked every BAD source before any good one, and matched
#     dependency names as SUBSTRINGS. Together those meant one declared package
#     whose name merely contains "mocha" forced WITHHOLD even when `scripts.test`
#     was literally `jest` — and withholding is the false-RED direction for jest,
#     the exact regression the first rework existed to undo. The population is
#     not marginal: `@types/mocha` alone is ~7.7M weekly downloads, and
#     `mocha-junit-reporter`, `eslint-plugin-mocha`, `@wdio/mocha-framework` and
#     `cypress-mochawesome-reporter` are all ordinary things for a Cypress or
#     WebdriverIO project that unit-tests with jest to declare. Reproduced
#     end-to-end at real jest 29.7.0: `{"test": "jest"}` plus `@types/mocha`
#     certified RED off zero executed tests, where `main` refused.
#
#     So the order is now: `scripts.test` first and decisively, because it is the
#     command npm actually runs; the dependency list only when the script names
#     no runner at all. A positive jest signal in the script can no longer be
#     outweighed by anything in the dependency list.
#
# (5) ONLY THE LAST COMMAND OF A CHAINED SCRIPT MATTERS. Measured: npm appends
#     the forwarded argv to the END of the `scripts.test` string before handing
#     it to a shell, so in `./a.sh && ./b.sh` only `b.sh` receives it. The first
#     rework scanned the whole string, so `mocha test/legacy.js && jest` — a
#     routine mid-migration shape — withheld on mocha's account while JEST was
#     the command that got the scope, and the gate certified RED off zero tests.
#     The scan is now limited to the last command.
#
# (6) A DEPENDENCY IS MATCHED BY ITS EXACT NAME. Every project that runs mocha
#     declares `mocha` itself; reporters, plugins and type stubs accompany it
#     rather than replace it. Exact matching is what makes the fallback safe
#     without needing a judgement about which package names "imply" a runner.
#     The good list stays generous there (`jest-expo`, `ts-jest`), because it
#     only ever moves toward the default.
#
# (7) THE GOOD LIST IS NOW LOAD-BEARING. Under the first rework every good
#     branch returned the same verdict as the default, so `_PASS_WITH_NO_TESTS_OK
#     = ()` survived mutation — the list could not affect any outcome. It now
#     decides the script branch outright and breaks the tie in the fallback.
#
# Still open, and NOT closed by this change: a mocha project that names mocha
# NOWHERE in `package.json` — behind a wrapper script, the mirror of the jest
# case in (1) — still receives the flag, which destroys its scope. Measured to
# break in BOTH directions there: it can certify RED off the project's default
# spec, and it can refuse a genuinely failing scoped test. Carried by ISSUE-135,
# whose subject is the leg's inability to establish WHICH tests ran.
_PASS_WITH_NO_TESTS_OK = ("jest", "vitest")
#: ``_mocha`` is mocha's own alternate binary and is a separate token, not a
#: suffix of ``mocha`` — the boundary below treats ``_`` as a name character, so
#: it has to be named. An earlier comment here claimed ``\bmocha\b`` matched
#: ``_mocha``; measured, it does not.
_PASS_WITH_NO_TESTS_BAD = ("mocha", "_mocha")

def _runner_named_last(script: str) -> str | None:
    r"""Which runner ``scripts.test`` names LAST, or None if it names none.

    "Names" means as a whole token. ``\b`` is the wrong boundary: it treats
    ``-``, ``_``, ``.`` and digits as separators, and those all appear INSIDE
    package and file names. Measured over fifteen real ``scripts.test``
    strings, ``\bmocha\b`` was wrong on five — it fired on ``mocha-tests``,
    ``./mocha-legacy.sh``, ``./mocha-helpers/run.sh`` and
    ``--reporters=mocha-junit-reporter``, none of which runs mocha, and missed
    ``_mocha``, which does. A name character on either side means this is a
    different name. (The ``r`` prefix on this docstring is load-bearing:
    without it those ``\b``\ s compile to literal backspaces and the sentence
    explaining the fix renders as an invisible control character. Found by
    review; the three sibling docstrings in this module with the same problem
    were fixed in the same commit.)

    A trailing ``/`` is a name character too, and that asymmetry is deliberate.
    An INVOCATION by path is the LAST component of it — ``.bin/mocha`` — while a
    runner named in the middle of a path is a directory: ``test/jest/**``,
    ``./mocha/setup.js``. So ``/`` is admitted on the left and excluded on the
    right. Measured over ten real `scripts.test` strings, excluding it on the
    right alone took the wrong answers from three to one.

    Found by the fifth review, which reproduced the one direction that matters:
    ``mocha --ignore 'test/jest/**'`` with mocha declared in BOTH sources read
    as jest, sent the flag, destroyed mocha's scope, and the gate then REFUSED a
    branch whose scoped test genuinely failed — blocking legitimate work, which
    this repo's rule never licenses. The record had stated the open mocha
    population as "names mocha nowhere in package.json", and this names it in
    both places.

    What remains, stated rather than implied: a runner named inside a QUOTED
    argument of another runner's command — ``mocha --grep "jest"`` — still reads
    as the quoted name. Separating that needs each runner's own option grammar.
    It is the same invocation-vs-argument limit as before, now narrowed to
    quoted arguments, and the direction is the blocking one; carried by
    ISSUE-135. The reverse, ``node ./node_modules/mocha/bin/mocha.js``, now
    matches nothing and falls to the dependency list, which names mocha in any
    project that runs it.

    **This does not parse the shell, and that is the fix.** npm appends the
    forwarded argv to the END of the `scripts.test` string before handing it to
    a shell — measured at npm 11.5.2 / node v22.18.0 with a script that dumps
    its own ``"$@"`` — so the command that receives the scope is the last one,
    and the runner that receives it is therefore the one named last. Searching
    for that is a different problem from splitting the script into commands, and
    only the search is needed.

    Four successive attempts to split it were each broken by review:

    * ``&&|\|\||;`` missed ``&``, ``|`` and a newline, so ``mocha & jest``
      named mocha while jest got the scope;
    * widening it to include those split the ``&`` inside ``2>&1`` and ``>&2``
      and the newline of a ``\``-continuation, which this module's own measured
      table records as NOT separators;
    * both split a separator inside a QUOTED argument —
      ``jest --testPathIgnorePatterns="/node_modules/|/dist/"`` reduced to
      ``/dist/"``, which names no runner, so a jest project fell through to the
      dependency list, found a legacy mocha and WITHHELD. That is the false-RED
      direction and the same "dependency list overruled the command line"
      Critical the rework before it existed to close; reproduced end to end at
      real jest 29.7.0, certifying the RED phase off zero executed tests;
    * and a real tokeniser fixed the quoting but still missed a bare newline,
      because ``shlex`` treats it as whitespace.

    The position rule makes all of that unnecessary, and the reason is
    structural rather than lucky: a command that comes EARLIER in the string
    cannot contain a name that is LATER in the string, so which command a name
    belongs to never changes which name is last. Mutation confirmed it — with
    this rule, removing any single operator from a split set changed no verdict
    at all, which is how the splitting machinery was found to be dead and
    deleted rather than left as configuration that cannot fire.

    It also decides the two-runners-in-one-command case by position rather than
    by preference: an earlier rework pinned ``npx --package=mocha jest`` as
    WITHHOLD, calling it "the safe direction", where in fact npx executes the
    ``jest`` binary and SEND is correct.

    One claim made here was itself wrong and is withdrawn. This docstring said
    ``concurrently "jest" "mocha"`` "hands the argv to mocha", presented as a
    measurement. Measured at real concurrently@9 by the fifth review, the
    forwarded scope becomes a THIRD concurrent command and NEITHER runner
    receives it (`[2] ./src/scope.test.js exited with code 127`). The flag
    verdict for that shape is therefore not determined by this function at all;
    the scope is misdelivered before any flag matters, which is ISSUE-137's
    subject. The row stays in the table as a positional pin, not as a claim
    about what concurrently does.
    """
    best: tuple[int, str] | None = None
    for runner in (*_PASS_WITH_NO_TESTS_OK, *_PASS_WITH_NO_TESTS_BAD):
        pattern = rf"(?<![A-Za-z0-9_.-]){re.escape(runner)}(?![A-Za-z0-9_.\-/])"
        for match in re.finditer(pattern, script):
            if best is None or match.start() > best[0]:
                best = (match.start(), runner)
    return best[1] if best else None


#: How `_npm_accepts_pass_with_no_tests` begins its reason when nothing named
#: a runner; the RED leg sends the flag as `=true` for exactly that case.
_RUNNER_NOT_IDENTIFIED = "runner not identified"


def _npm_accepts_pass_with_no_tests(wt: Path) -> tuple[bool, str]:
    """Does this project's JS runner recognise ``--passWithNoTests``?

    Returns ``(accepts, reason)``; the reason is echoed into the gate's output so
    a reader can see WHY the flag was or was not sent rather than inferring it.

    ``scripts.test`` decides on its own when it names a runner, because it is the
    command npm runs — and only its LAST command, because that is where npm
    appends the forwarded argv. The dependency list is consulted only when the
    script names nothing, which is the indirect case (``npm run test:unit``,
    ``node ./run-tests.js``); there a declared ``mocha`` withholds, including
    when a good runner is declared too, because an indirect script cannot say
    which one gets the scope.

    .. warning::

       **That tie-break is specific to the RED leg and does not transfer.** It
       rests on the RED leg reading a non-zero exit as PASS, which makes
       withholding the non-blocking direction *there*. On the GREEN leg and the
       ship smoke the readings are inverted, and withholding is the BLOCKING
       direction — measured at jest 29.7.0 with no matching tests, the shape the
       flag exists for: bare ``npm test`` exits 1 and refuses, with the flag it
       exits 0. A caller on another leg must re-derive the tie-break for its own
       reading of the exit code rather than inherit this one. Those two legs
       do, through `_green_sends_pass_with_no_tests` (ISSUE-136).

    When nothing names a runner the flag IS sent. That default is the first
    review's finding: identification reads ``package.json``, so it misses jest
    behind ``react-scripts``/``nx``/``turbo``/workspaces, and withholding there
    is the false-RED direction for jest.
    """
    pkg = wt / "package.json"
    try:
        # ``utf-8-sig`` because npm accepts a BOM and this repo has already
        # shipped one bug from reading such a file as plain utf-8.
        data = json.loads(pkg.read_text(encoding="utf-8-sig", errors="replace"))
    except (OSError, ValueError):
        return True, "package.json unreadable — flag sent (the default)"
    if not isinstance(data, dict):
        return True, "package.json is not an object — flag sent (the default)"

    scripts = data.get("scripts")
    script = scripts.get("test", "") if isinstance(scripts, dict) else ""
    low = (script if isinstance(script, str) else "").lower()

    named = _runner_named_last(low)
    if named in _PASS_WITH_NO_TESTS_BAD:
        return False, (
            f"scripts.test runs {named} last, which does not recognise the flag"
        )
    if named is not None:
        return True, f"scripts.test runs {named} last"

    declared: set[str] = set()
    for key in ("devDependencies", "dependencies", "peerDependencies"):
        section = data.get(key)
        if isinstance(section, dict):
            declared.update(str(name).lower() for name in section)

    # The name goes into the gate's printed reason, so it is rendered with the
    # defence this module already built for that channel. Without it a
    # `devDependencies` KEY — project-authored text — reached agent-read output
    # raw: a key of `jest\x1b[2K\x1b[1A\nPASS: RED phase …` produced a 290-char
    # line carrying a real ESC and a real newline, and the line-erasing escapes
    # work regardless of the `.lower()` that happens to lowercase a forged
    # verdict. Found by the fifth review; `_quote_child_stderr` exists because
    # the adjacent echo was measured to admit exactly this.
    good_dep_raw = next(
        (name for name in sorted(declared)
         if any(good in name for good in _PASS_WITH_NO_TESTS_OK)), None)
    good_dep = (_quote_child_stderr(good_dep_raw)
                if good_dep_raw is not None else None)
    for bad in _PASS_WITH_NO_TESTS_BAD:
        if bad in declared:
            # `bad` is from this module's own tuple, not from the project, so
            # it needs no rendering; `good_dep` above does.
            # Both declared behind an indirect script: genuinely ambiguous,
            # and ON THIS LEG the two errors are not symmetric. Withholding can
            # only turn a would-be exit 0 into exit 1 — toward certifying, never
            # toward refusing — because this leg reads non-zero as PASS.
            # Sending to mocha replaces the scope with the project's default
            # spec, which can REFUSE a genuinely failing scoped test. The
            # governing rule never licenses blocking legitimate work, so the
            # ambiguous case takes the non-blocking direction.
            #
            # The qualifier is load-bearing: on the GREEN leg and the ship
            # smoke, which read a non-zero exit as FAILURE, withholding is the
            # blocking direction instead. See the warning in this function's
            # docstring before reusing this verdict anywhere else.
            if good_dep is not None:
                return False, (
                    f"scripts.test names no runner and both {bad} and "
                    f"{good_dep} are declared — withheld, because sending to "
                    f"{bad} can refuse work that is correct"
                )
            return False, (
                f"scripts.test names no runner and {bad} is a declared "
                f"dependency, which does not recognise the flag"
            )
    if good_dep is not None:
        return True, f"scripts.test names no runner; {good_dep} is a declared dependency"

    return True, (
        f"{_RUNNER_NOT_IDENTIFIED} from scripts.test or dependencies — flag sent, "
        "because the common unidentified case is jest behind a wrapper "
        "(react-scripts/nx/turbo/workspaces) and withholding false-REDs it"
    )


#: `node` options that make a forwarded `--passWithNoTests` an option to node
#: itself, which rejects it (exit 9, "bad option"), rather than an argument
#: to a script node runs.
_NODE_STRICT_OPTIONS = frozenset({"--test", "-e", "--eval", "-p", "--print"})
#: `node` options that take the next word as their value.
#: node's options that take their value as the NEXT word (`node --help`,
#: v22-v24). An option not listed is read as taking none, so the word after
#: it is node's script and the flag is sent — 0.13.3's behaviour, never a
#: withhold it did not make (ISSUE-173; PR #218 review: a lenient read that
#: took any bare word as a value withheld from `node --inspect run-tests`).
_NODE_VALUE_OPTIONS = frozenset({
    "-r", "--require", "--import", "--loader", "--experimental-loader",
    "-C", "--conditions", "--env-file", "--env-file-if-exists",
    "--input-type", "--test-reporter", "--test-reporter-destination",
    "--test-concurrency", "--test-name-pattern", "--test-skip-pattern",
    "--test-shard", "--test-timeout", "--test-isolation",
    "--test-coverage-include", "--test-coverage-exclude",
    "--test-global-setup", "--watch-path", "--watch-kill-signal",
    "--disable-warning", "--inspect-port", "--debug-port", "--title",
    "--redirect-warnings", "--report-dir", "--report-directory",
    "--report-filename", "--report-signal", "--cpu-prof-dir",
    "--cpu-prof-name", "--heap-prof-dir", "--heap-prof-name",
    "--diagnostic-dir", "--icu-data-dir", "--openssl-config",
    "--unhandled-rejections", "--trace-event-categories",
    "--trace-event-file-pattern", "--tls-keylog", "--tls-cipher-list",
    "--localstorage-file", "--experimental-config-file", "--secure-heap",
    "--heapsnapshot-signal", "--use-largepages", "--stack-trace-limit",
    "--dns-result-order", "--test-coverage-lines", "--test-coverage-branches",
    "--test-coverage-functions", "--disable-proto", "--max-http-header-size",
    "--snapshot-blob", "--experimental-sea-config", "--secure-heap-min",
    "--network-family-autoselection-attempt-timeout", "--allow-fs-read",
    "--allow-fs-write", "--experimental-test-isolation",
    "--experimental-default-type", "--heapsnapshot-near-heap-limit",
    "--cpu-prof-interval", "--heap-prof-interval", "--v8-pool-size",
    "--inspect-publish-uid", "--build-snapshot-config",
    "--trace-require-module", "--run"})
#: Launchers that run the command after them with the same argv tail.
_PASS_THROUGH_LAUNCHERS = frozenset({"npx", "exec", "env", "cross-env",
                                     "dotenv", "c8", "nyc"})


def _split_test_script(script: str) -> tuple[list[list[str]], list[str]] | None:
    """`scripts.test` split into simple commands and the operators between
    them, or None when it cannot be read that way.

    `shlex` with shell punctuation splits on unquoted `&&`, `||`, `;`, `|`,
    `&` and parentheses, so a `|` inside quotes stays an argument. A `#` is
    an ordinary character, and a redirection such as `2>&1` or `>&2` is
    removed first so its `&` is not read as a separator. A newline separates
    commands as `;` does. Command substitution is not read. A trailing
    separator leaves the last command empty (ISSUE-136, ISSUE-137).
    """
    text = script.replace("\\\n", " ").replace("\n", " ; ")
    if "`" in text or "$(" in text:
        return None
    text = re.sub(r"\d*[<>]&\d*-?", " ", text)
    text = re.sub(r"&>>?", " >", text)
    lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()")
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        words = list(lex)
    except ValueError:
        return None
    commands: list[list[str]] = [[]]
    ops: list[str] = []
    for word in words:
        if word and set(word) <= set(";&|()"):
            commands.append([])
            ops.append(word)
        else:
            commands[-1].append(word)
    return commands, ops


def _command_binary(words: list[str]) -> tuple[str, list[str]] | None:
    """The binary (basename, lowercased) of one simple command and its words
    from the binary on, skipping leading `VAR=value` words and pass-through
    launchers (`npx`, `env`, `cross-env`, `dotenv`, `c8`, `nyc`) with their
    dash-options; None when nothing is left."""
    rest = list(words)
    launcher = False
    while rest:
        head = rest[0]
        if re.match(r"[A-Za-z_][A-Za-z0-9_]*=", head):
            rest = rest[1:]
        elif head.rsplit("/", 1)[-1] in _PASS_THROUGH_LAUNCHERS:
            launcher = True
            # `dotenv -e .env -- cmd`: its options take values, and `--`
            # marks where the command starts.
            if head.rsplit("/", 1)[-1] == "dotenv" and "--" in rest:
                rest = rest[rest.index("--") + 1:]
            else:
                rest = rest[1:]
        elif launcher and head == "--":
            rest = rest[1:]
        elif launcher and head.startswith("-"):
            rest = rest[1:]
        else:
            break
    if not rest:
        return None
    return rest[0].rsplit("/", 1)[-1].lower(), rest


def _last_command_binary(script: str) -> tuple[str, list[str]] | None:
    """The binary of `scripts.test`'s LAST simple command — the one npm
    appends forwarded argv to — and that command's words from the binary on,
    or None when the script cannot be read that way. A trailing separator
    returns `("", [])`, because no command receives what npm appends: it
    runs as a command of its own (PR #212 review round 5)."""
    split = _split_test_script(script)
    if split is None:
        return None
    commands, _ops = split
    if not commands[-1] and len(commands) > 1:
        return "", []
    return _command_binary(commands[-1])


#: The runners the RED leg recognises inside a compound `scripts.test`.
_RED_JS_RUNNERS = ("jest", "vitest", "mocha", "_mocha")


def _npm_node_options(wt: Path) -> str | None:
    """npm's effective `node-options` config for `wt`: "" when unset, None
    when npm could not be asked. Read through npm itself, so a project, user
    and global `.npmrc` are all counted the way `npm test` counts them."""
    return _npm_config_get(wt, "node-options")


def _npm_script_shell(wt: Path) -> str | None:
    """npm's effective `script-shell` config for `wt` — the shell `npm test`
    runs `scripts.test` in (`cmd.exe` by default on Windows): "" when unset,
    None when npm could not be asked (ISSUE-174)."""
    return _npm_config_get(wt, "script-shell")


def _npm_config_get(wt: Path, key: str) -> str | None:
    try:
        r = subprocess.run(["npm", "config", "get", key], cwd=wt,
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    value = r.stdout.strip()
    return "" if value in ("", "null", "undefined") else value


def _sole_test_binary(wt: Path) -> str | None:
    """The binary `scripts.test` runs when it is ONE simple command (a
    trailing `#` comment is part of that command's words), else None."""
    try:
        script = json.loads((wt / "package.json").read_text(
            encoding="utf-8-sig", errors="replace"))["scripts"]["test"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    split = _split_test_script(script) if isinstance(script, str) else None
    if split is None or len(split[0]) != 1:
        return None
    binary = _command_binary(split[0][0])
    return binary[0] if binary else None


def _red_npm_route(wt: Path) -> tuple[str, list[str] | None, str]:
    """ISSUE-137 / SPEC-137: how the RED leg delivers its scope.

    Returns `(route, command, note)`:
    - `("npm", None, note)`: `npm test -- <scope>`, exactly as before. This
      covers a single command, a script that cannot be read, and a compound
      one whose LAST command names a runner or names none the kit knows. For
      a compound script the note says which command receives the scope.
    - `("direct", words, note)`: the FIRST command is the only one naming a
      known runner and the last does not (`jest | tap-spec`, `jest && echo
      done`), its words re-join faithfully and no pretest/posttest exists.
      npm would hand the scope to the last command and return its status, so
      the runner command is run directly instead.
    - `("cannot", None, note)`: a script ending inside a subshell, where npm
      turns the scope into a shell syntax error (measured exit 2) and no test
      runs at all. A trailing `;`, `&` or newline stays on npm with a note.
    """
    try:
        data = json.loads((wt / "package.json").read_text(
            encoding="utf-8-sig", errors="replace"))
        script = data["scripts"]["test"]
    except (OSError, ValueError, KeyError, TypeError):
        return "npm", None, ""
    split = _split_test_script(script) if isinstance(script, str) else None
    if split is None:
        return "npm", None, ""
    commands, ops = split
    if len(commands) == 1:
        return "npm", None, ""
    # A script ENDING in a subshell: npm appends the scope after the `)`, a
    # shell syntax error, and no test runs. A first-command runner can still
    # be run directly (`jest && (echo done)`), so that is decided first; a
    # subshell earlier, before a last command, is left alone (PR #213 review
    # rounds 1 and 5).
    # `endswith`: shlex groups adjacent punctuation, so `(cd pkg && (jest))`
    # ends in the single operator `))` (PR #213 review round 6).
    ends_in_subshell = bool(ops) and ops[-1].endswith(")") and not commands[-1]
    if not commands[-1] and not ends_in_subshell:
        # npm turns the scope into a command of its own here (`; ./a.test.js`,
        # or `; --passWithNoTests …`). The verdict that produces is 0.13.3's
        # — exit 127 when the flag goes first, 126 when it is withheld and the
        # runner already ran its whole suite — so an npm route only says so;
        # refusing it outright refused `mocha ;`, which 0.13.3 certified (PR
        # #213 review round 4). The empty last command is dropped and the
        # direct route is still decided over the rest, as for a trailing
        # subshell: `jest | tap-spec\n` lost its scope (ISSUE-174).
        trailing = (
            "scripts.test ends in `;`, `&` or a newline, so npm runs the scope "
            "as a command of its own after the script, and no command receives it")
        # EVERY trailing empty command (`jest\n\n`, `jest ; ;`): dropping one
        # left a single runner looking compound (PR #217 review).
        while len(commands) > 1 and not commands[-1]:
            commands, ops = commands[:-1], ops[:-1]
        route = _red_compound_route(data, script.rstrip(), commands, ops, False,
                                    wt, trailing)
        if route[0] != "direct":
            return "npm", None, route[2] if route[2].startswith(trailing) else trailing
        return "direct", route[1], (
            f"{trailing}; its first command, "
            f"{_quote_child_stderr(shlex.join(route[1]))}, is the test runner, "
            f"so it is run directly (no pretest/posttest)")
    return _red_compound_route(data, script, commands, ops, ends_in_subshell, wt)


def _red_compound_route(data: dict, script: str, commands: list[list[str]],
                        ops: list[str], ends_in_subshell: bool, wt: Path,
                        trailing: str = "") -> tuple[str, list[str] | None, str]:
    """`_red_npm_route` for a compound script whose last command is real or
    a closing subshell; `script` is the text the direct route must re-join.
    `trailing`: the script's trailing-separator note, which a reason not to
    run the runner directly is appended to (PR #217 review round 2)."""
    subshell = ("cannot", None, (
        "scripts.test ends in a subshell, which receives no forwarded argv "
        "(measured: exit 2, a shell syntax error)"))
    last_text = (_quote_child_stderr(shlex.join(commands[-1])) if commands[-1]
                 else "a closing `)`, which is a shell syntax error")
    binaries = [_command_binary(c) for c in commands]
    last = binaries[-1]
    if last is not None and last[0] in _RED_JS_RUNNERS:
        return "npm", None, (
            f"scripts.test is compound; the scope goes to its last command, "
            f"{last_text}, which runs {last[0]}")
    found = [i for i, b in enumerate(binaries[:-1])
             if b is not None and b[0] in _RED_JS_RUNNERS]
    # Run directly only the FIRST command: anything before the runner (`cd
    # pkg &&`, `tsc &&`, a subshell) sets its context, and a word the shell
    # would expand (`$VAR`, `~`, a glob) cannot be re-quoted faithfully from
    # parsed words. Those keep npm's route (PR #213 review).
    if found == [0]:
        words = commands[0]
        shown = _quote_child_stderr(shlex.join(words))
        # Every reason not to run it directly falls back to npm's route —
        # today's behaviour — never to a new refusal (SPEC-137; PR #213
        # review round 2). The words are re-joined from a parse, so anything
        # that parse does not reproduce exactly stays on npm: a `<`/`>`
        # word (a redirection, or a quoted `"<Button>"` the parse cannot
        # tell from one), a word the shell expands (`$`, `~`, a glob, a
        # brace), and any text `_split_test_script` rewrote before splitting
        # (`2>&1`, `&>`, a newline — rewritten even inside quotes). A
        # pretest/posttest hook would be skipped by a direct run and could
        # fail the suite for an unrelated reason that then reads as RED.
        scripts = data.get("scripts") if isinstance(data, dict) else None
        hooks = [h for h in ("pretest", "posttest")
                 if isinstance(scripts, dict) and h in scripts]
        # Run directly only when re-joining the parsed words reproduces the
        # script's text: no quote or backslash anywhere in it (a quoted `&&`
        # or `NAME="a b"` parses into words that re-join as something else),
        # and every runner word one `shlex.quote` leaves untouched — which
        # also excludes `$`, `~`, globs, braces and any `<`/`>`, glued
        # (`--json>out.json`) or not (PR #213 review round 3).
        why = None
        if re.search(r"[\'\"\\]", script):
            why = "sits in a script with quoting the kit cannot re-join verbatim"
        elif any(shlex.quote(w) != w for w in words):
            why = ("holds a word the shell would expand or redirect, which the "
                   "kit cannot re-join verbatim")
        elif re.search(r"[<>]&|&>|\n", script):
            why = "sits in text the kit rewrites to parse it"
        elif hooks:
            why = f"would skip scripts.{hooks[0]}, which npm runs"
        elif not shutil.which("sh"):
            why = "would need an `sh` on PATH, and there is none"
        elif sys.platform in ("win32", "cygwin", "msys"):
            # Unset, `script-shell` reads `null` on Windows too, and npm then
            # runs the script in cmd.exe — not the `sh` a Git Bash puts on
            # PATH. An MSYS2 or Cygwin Python drives the same Windows npm
            # (PR #217 review rounds 1-2).
            why = "would run in `sh`, where npm runs scripts in cmd.exe on Windows"
        elif (script_shell := _npm_script_shell(wt)) != "":
            # npm runs the script in its `script-shell` (`cmd.exe` on
            # Windows); a direct run in `sh` is only known to match npm's
            # default shell (ISSUE-174).
            why = (f"would run in `sh`, not npm's `script-shell` "
                   f"({_quote_child_stderr(script_shell)})" if script_shell else
                   "would run without npm's config, which the kit could not read")
        elif (node_options := _npm_node_options(wt)) != "":
            # npm hands its `node-options` config (`.npmrc`, user or global)
            # to the script as NODE_OPTIONS; a direct run would not, and a
            # runner that then crashes before running a test reads as RED
            # (PR #213 review round 5). None: npm could not be asked.
            why = ("would lose npm's `node-options` config"
                   if node_options else "would run without npm's config, "
                   "which the kit could not read")
        if why:
            if ends_in_subshell:
                return subshell
            if trailing:
                return "npm", None, (
                    f"{trailing}; its runner command, {shown}, is not run "
                    f"directly, because it {why}")
            return "npm", None, (
                f"scripts.test is compound and its runner command, {shown}, "
                f"is not its last, but it {why}, so it is not run directly; "
                f"the scope goes to {last_text}")
        return "direct", words, (
            f"scripts.test is compound and its runner command, {shown}, "
            f"is not its last: npm would hand the scope to {last_text} "
            f"and return that command's status. The runner command is run "
            f"directly (no pretest/posttest)")
    if ends_in_subshell:
        return subshell
    if found:
        return "npm", None, (
            f"scripts.test is compound and its runner is not its first "
            f"command, so it is not run directly; the scope goes to its last "
            f"command, {last_text}")
    return "npm", None, (
        f"scripts.test is compound; the scope goes to its last command, "
        f"{last_text}, which the kit cannot identify as the test runner")


def _node_options_reject_the_flag(words: list[str]) -> bool:
    """Whether `node <words[1:]>` is in a mode that rejects a trailing
    unknown option: `--test`, `-e`/`--eval`, `-p`/`--print`, in any
    spelling (`--eval=…`, a cluster such as `-pe`). Only the words BEFORE
    node's script argument are node's own; the rest belong to the script
    (PR #212 review round 4)."""
    i = 1
    while i < len(words):
        word = words[i]
        if word == "--" or not word.startswith("-"):
            return False
        name = word.split("=", 1)[0]
        if name in _NODE_STRICT_OPTIONS:
            return True
        if re.fullmatch(r"-[A-Za-z]+", word) and set(word[1:]) & {"e", "p"}:
            return True
        i += 2 if name in _NODE_VALUE_OPTIONS and "=" not in word else 1
    return False


#: Launchers the GREEN decision follows to the command they run: each one's
#: options that take a separate value, the subcommand it may take before
#: the command (`npm exec`; any other word is read as the command, and
#: `npm test` names no runner), and how many bare words it takes before it
#: (`timeout 60 mocha`). A command led by anything else names no runner,
#: so the flag is sent — 0.13.3's behaviour, and the safe side of a gap
#: here (PR #218 review round 4: scanning every word for a runner name took
#: `yarn workspace mocha test` and `pnpm -F mocha test` for mocha).
#: npm configuration options that take a value in the next word, accepted
#: by `npx` and `npm exec` alike (ISSUE-176: `npx --registry <url> mocha`
#: read the URL as the command). Written out, not generated from each
#: tool's `--help`: that would spawn the tool on every decision and vary
#: with the installed version. A gap only ever SENDS the flag.
_NPM_VALUE_OPTIONS = ("--prefix", "--registry", "--loglevel",
                      "--node-options", "--script-shell")

_GREEN_LAUNCHERS: dict[str, tuple[frozenset, frozenset | None, int]] = {
    "npx": (frozenset({"-p", "--package", "-c", "--call", "--cache",
                       "--userconfig", "-w", "--workspace", *_NPM_VALUE_OPTIONS}),
            None, 0),
    "exec": (frozenset({"-a"}), None, 0),
    "env": (frozenset({"-u", "--unset", "-C", "--chdir"}), None, 0),
    "cross-env": (frozenset(), None, 0),
    "dotenv": (frozenset({"-e", "-c", "-v", "-p"}), None, 0),
    "c8": (frozenset({"-c", "--config", "--exclude-after-remap-ignore",
                      "-r", "--reporter", "-o", "--reports-dir", "--report-dir",
                      "-n", "--include", "-x", "--exclude", "--temp-directory",
                      "--src", "--extension", "-e", "--lines", "--branches",
                      "--functions", "--statements"}), None, 0),
    "nyc": (frozenset({"-r", "--reporter", "--report-dir", "-n", "--include",
                       "-x", "--exclude", "-i", "--require", "-e", "--extension",
                       "--temp-dir", "-t", "--cwd", "--lines", "--branches",
                       "--functions", "--statements", "--nycrc-path",
                       "--cache-dir", "--instrumenter", "--source-map",
                       "--require-extension"}), None, 0),
    "time": (frozenset({"-o", "--output", "-f", "--format"}), None, 0),
    "nice": (frozenset({"-n", "--adjustment"}), None, 0),
    "timeout": (frozenset({"-s", "--signal", "-k", "--kill-after"}), None, 1),
    "xvfb-run": (frozenset({"-n", "--server-num", "-s", "--server-args", "-f",
                            "--auth-file", "-e", "--error-file", "-p",
                            "--xauth-protocol", "-w", "--wait"}), None, 0),
    "npm": (frozenset({"-w", "--workspace", "-p", "--package", "-c", "--call",
                       "--cache", "--userconfig", *_NPM_VALUE_OPTIONS}),
            frozenset({"exec", "x"}), 0),
    "pnpm": (frozenset({"-F", "--filter", "-C", "--dir", "--package",
                        "--reporter", "--workspace-concurrency", "--loglevel",
                        "--registry"}),
             frozenset({"exec", "dlx"}), 0),
    "yarn": (frozenset({"--cwd"}), frozenset({"exec", "run", "dlx"}), 0),
}


def _green_runner_name(word: str) -> str:
    """`./node_modules/.bin/mocha`, `mocha@10` -> `mocha`."""
    return re.sub(r"@[^@]*$", "", word.rsplit("/", 1)[-1].lower())


def _green_withholding_runner(words: list[str]) -> str | None:
    """Why `words` (one command) must not be handed `--passWithNoTests`:
    the runner it runs, followed through `_GREEN_LAUNCHERS` and `NAME=value`
    words, is mocha, or node in a mode that rejects the flag. None when it
    runs another runner, or no runner this can name."""
    i = 0
    while i < len(words):
        word = words[i]
        if re.match(r"[A-Za-z_][A-Za-z0-9_]*=", word):
            i += 1
            continue
        name = _green_runner_name(word)
        if name in _PASS_WITH_NO_TESTS_BAD:
            return f"runs {name}"
        if name == "node":
            if _node_options_reject_the_flag(words[i:]):
                return "runs node in a mode that rejects it"
            return None
        if name not in _GREEN_LAUNCHERS:
            return None
        values, subcommands, positional = _GREEN_LAUNCHERS[name]
        i += 1
        while i < len(words):
            w = words[i]
            if w.startswith("-"):
                i += 2 if w in values else 1
            elif subcommands and w in subcommands:
                subcommands = None
                i += 1
            elif positional:
                positional -= 1
                i += 1
            else:
                break
    return None


def _paren_count_end(text: str, start: int) -> int | None:
    """The close of the `$(` whose body starts at `start`, by counting
    parentheses alone — how every substitution was matched before
    ISSUE-176. None when it is not closed."""
    depth, j = 1, start
    while j < len(text) and depth:
        depth += {"(": 1, ")": -1}.get(text[j], 0)
        j += 1
    return None if depth else j


def _substitution_end(text: str, start: int, nesting: int = 0) -> int | None:
    """The index just past the `)` that closes the `$(` whose body starts at
    `start`; None when it is not closed. Quotes are read (ISSUE-176): a
    parenthesis inside `'…'` or `"…"`, or after a backslash, is text —
    `$(ls | grep -v "(")` is one closed substitution. None too for a quote
    with no partner (`$'\\''`, which this does not read) and past 30 levels
    of `"$(`; the caller then counts parentheses, as before."""
    if nesting > 30:
        return None
    depth, j = 1, start
    while j < len(text) and depth:
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "'":
            close = text.find("'", j + 1)
            if close < 0:
                return None
            j = close + 1
            continue
        if ch == '"':
            j += 1
            while j < len(text) and text[j] != '"':
                if text[j] == "\\":
                    j += 2
                elif text.startswith("$(", j):
                    # A substitution inside the quotes has quotes of its
                    # own: `$(echo "$(echo ")")")`.
                    inner = _substitution_end(text, j + 2, nesting + 1)
                    if inner is None:
                        return None
                    j = inner
                else:
                    j += 1
            if j >= len(text):
                return None
            j += 1
            continue
        depth += {"(": 1, ")": -1}.get(ch, 0)
        j += 1
    return None if depth else j


def _drop_substitutions(text: str) -> str | None:
    """`text` with each `$(…)` — nested, or arithmetic `$((…))` — and each
    backtick span replaced by a placeholder word; None when a `$(` is not
    closed (PR #218 review round 5: a flat pattern left `$((1+2))`'s
    parentheses behind, read as a subshell).

    A `$(` inside single quotes is text, not a substitution (ISSUE-176:
    `--test-name-pattern '$('`); inside double quotes it still is one. A
    backslash before a quote, a backtick or a backslash keeps that
    character from opening or closing anything (`it\\'s`, `"a \\" b"`).
    A backtick span is dropped in the same pass, so a quote inside one is
    never paired with a quote outside it. A quote with no partner is text,
    and the scan goes on: it never hides the substitutions after it."""
    out, i, double = [], 0, False
    while i < len(text):
        ch = text[i]
        if ch == "\\" and text[i + 1:i + 2] in ('"', "'", "`", "\\"):
            out.append(text[i:i + 2])
            i += 2
        elif text.startswith("$'", i) and not double:
            # bash's `$'…'`: a backslash escapes inside it, so `$'it\\'s'`
            # is one span (PR #234 review round 3).
            j = i + 2
            while j < len(text) and text[j] != "'":
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, len(text)) if j < len(text) else i + 1
            out.append(text[i:j])
            i = j
        elif ch == "'" and not double and "'" in text[i + 1:]:
            close = text.index("'", i + 1)
            out.append(text[i:close + 1])
            i = close + 1
        elif ch == "`" and "`" in text[i + 1:]:
            out.append(" __subst__ ")
            i = text.index("`", i + 1) + 1
        elif text.startswith("$(", i):
            # Where the quote-reading match gives no answer, the plain count
            # decides, so no script is read worse than it was (PR #234
            # review round 2).
            end = _substitution_end(text, i + 2) or _paren_count_end(text, i + 2)
            if end is None:
                return None
            out.append(" __subst__ ")
            i = end
        else:
            double ^= ch == '"'
            out.append(ch)
            i += 1
    return "".join(out)


def _unreadable_last_command_words(script: str) -> list[str] | None:
    """A best-effort last command of a script `_split_test_script` cannot
    read — command substitution, mainly (`node --test $(find test …)`):
    each substitution a placeholder word, the words after the last
    separator. None when the script ENDS in a separator or a subshell, so
    npm's appended argv would not reach a command (PR #218 review round 4).
    Used only to WITHHOLD the flag (ISSUE-173)."""
    # Line continuations join, and `2>&1` / `&>log` are redirections, not
    # separators, exactly as `_split_test_script` reads them (PR #218 review).
    # A placeholder, not a space, so `node -r $(x) --test` keeps `-r`'s value.
    text = _drop_substitutions(script.replace("\\\n", " "))
    if text is None:
        return []
    text = re.sub(r"\d*[<>]&\d*-?|&>>?", " ", text).replace("\n", " ; ")
    # Quotes are honoured, so `--test-name-pattern "a|b"` is one word
    # (PR #218 review round 2); a text shlex cannot read splits raw.
    lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()")
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        tokens = list(lex)
    except ValueError:
        tokens = text.split()
    last: list[str] = []
    ended = False
    for token in tokens:
        if set(token) <= set(";&|()"):
            ended = True
        else:
            last, ended = ([token] if ended else last + [token]), False
    return None if ended and last else last


def _green_sends_pass_with_no_tests(wt: Path) -> tuple[bool, str]:
    """ISSUE-136: whether the GREEN leg and the post-merge smoke hand `npm
    test` `--passWithNoTests` — one run, never a retry.

    Withheld only where the LAST command (the one npm appends the flag to)
    runs a runner that rejects it or ignores it: `node` in `--test`, `-e`,
    `--eval`, `-p` or `--print` mode (measured: exit 9, `node: bad option`),
    or mocha — the first runner the command names, behind any launcher, and
    in a script the parser cannot read too (ISSUE-173). Everywhere else it is sent, exactly as before: jest and vitest
    need it to pass a run with no matching tests, and a wrapper or an
    unreadable script is most often jest behind it. Decided from the script
    alone, so output decoration (colour, a monorepo prefix, an older jest's
    wording) cannot change the verdict (PR #212 review round 3).

    The RED leg's detector, `_npm_accepts_pass_with_no_tests`, is not used:
    its tie-break withholds for an indirect script that declares mocha, the
    blocking direction on these legs.
    """
    try:
        data = json.loads((wt / "package.json").read_text(
            encoding="utf-8-sig", errors="replace"))
        script = data["scripts"]["test"]
    except (OSError, ValueError, KeyError, TypeError):
        return True, "scripts.test unreadable — flag sent (the default)"
    parsed = _last_command_binary(script) if isinstance(script, str) else None
    if parsed is None:
        last = _unreadable_last_command_words(script) if isinstance(script, str) else []
        if last is None:
            return False, ("scripts.test could not be fully read, and it ends in "
                           "a separator or a subshell, so a forwarded flag "
                           "would not reach a command")
        if why := _green_withholding_runner(last):
            return False, (f"scripts.test could not be fully read, and its last "
                           f"command {why}")
        return True, "scripts.test not read — flag sent (the default)"
    binary, _words = parsed
    if not binary:
        return False, ("scripts.test ends in a separator, so a forwarded "
                       "flag would run as a command of its own")
    # The WHOLE last command, launchers included: `npx -p mocha jest` needs
    # the `-p` to see that mocha is its value (PR #218 review round 2).
    if why := _green_withholding_runner(_split_test_script(script)[0][-1]):
        return False, f"scripts.test's last command {why}"
    return True, f"scripts.test runs {_quote_child_stderr(binary)} last"


def _npm_test_for_a_verdict(wt: Path, cwd: str | None, timeout: int):
    """`npm test` on a leg that reads non-zero as FAILURE (ISSUE-136)."""
    send, _reason = _green_sends_pass_with_no_tests(wt)
    return _run(["npm", "test", *(["--", "--passWithNoTests"] if send else [])],
                cwd=cwd, timeout=timeout)


def _declares_any_test_script(wt: Path) -> bool:
    """`package.json` has a `scripts.test` key, whatever it holds."""
    try:
        data = json.loads((wt / "package.json").read_text(encoding="utf-8"))
        return isinstance(data, dict) and isinstance(data.get("scripts"), dict) \
            and "test" in data["scripts"]
    except (OSError, ValueError):
        return False


def _python_coverage_applies(wt: Path, has_js: bool) -> bool:
    """PR #210 review: whether implement/test enforces the coverage floor —
    exactly where it did before ISSUE-171: a Python project (`pyproject.toml`,
    `setup.py`) or, with no JS test script, any root `*.py`. A Python run
    that ISSUE-171 ADDED (test files beside a JS suite, a `tests/` with no
    root `*.py`) runs plain pytest, so the floor adds no failure."""
    return ((wt / "pyproject.toml").exists() or (wt / "setup.py").exists()
            or (not has_js and any(wt.glob("*.py"))))


def _has_pytest_config(root: Path) -> bool:
    """A pytest configuration at the root: one whose `testpaths` or
    `python_files` can make an empty collection a broken suite, not an
    absent one (ISSUE-170)."""
    return any((root / n).exists() for n in (
        "pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml",
        "conftest.py")) or (
        "[pytest]" in _read_text_or_empty(root / "tox.ini")) or (
        "[tool:pytest]" in _read_text_or_empty(root / "setup.cfg"))


def _detect_test_runners(wt: Path) -> tuple[bool, bool]:
    """Decide which test runners apply, from explicit project signals.

    Returns (has_python, has_js).

    ISSUE-171: built on the decision the unit gate and the ship smoke share,
    so the implement phase runs the suites the later phases run.
    - JS: `package.json` declares a ``scripts.test`` entry, whatever it
      holds. A placeholder still runs, and fails, as before: ignoring it let
      RED certify a `.ts` delta off the placeholder's exit 1 while GREEN never
      ran npm at all (PR #210 review round 3).
    - Python: `verify_gates.python_test_signal` (``pyproject.toml``, a root
      ``test_*.py``, or a ``tests/`` that holds Python or sits beside Python
      packaging), plus ``setup.py``, which this site and the smoke have
      always counted. A bare ``tests/`` of fixtures or JS tests is NOT a
      Python signal: it forced pytest to run and fail with "no tests ran"
      even though the JS suite was green.
    - Last resort, only when neither is found: any root ``*.py``, for
      script-style Python projects without packaging metadata.
    """
    has_js = _declares_any_test_script(wt)
    try:
        from verify_gates import python_test_signal
    except ImportError:  # the pre-ISSUE-171 rule, never a crash
        has_python = (wt / "pyproject.toml").exists() or (wt / "setup.py").exists()
    else:
        has_python = python_test_signal(wt) or (wt / "setup.py").exists()
    if not has_python and not has_js:
        has_python = any(wt.glob("*.py"))

    return has_python, has_js


# 0.12.0's whole-file rule: a High/Critical 4th cell in any row of 5+ cells.
_LEGACY_HIGH_RISK_RE = re.compile(r"^\|[^|]+\|[^|]+\|[^|]+\|\s*(?:High|Critical)\s*\|",
                                  re.MULTILINE | re.IGNORECASE)


def _test_plan_has_high_risk(root: Path) -> bool:
    """Whether `root`'s test_plan.md lists a High or Critical flow.

    True if EITHER rule fires:
    - the Risk column of the Risk Matrix tables `implement/test-plan` counts,
      found by header and matched on the whole cell (PR #198 review: once the
      count accepted any column count, a three-column matrix's Critical row
      passed it and was invisible to the 0.12.0 rule);
    - 0.12.0's rule, kept so that no plan blocks LESS than it did (review
      round 3: an unrecognised heading, a setext heading or a fence quirk
      must not turn a Critical flow's gates into warnings).
    Over-blocking costs a re-run when a gate fails; under-blocking ships it.
    """
    test_plan = root / "docs" / "test_plan.md"
    if not test_plan.exists():
        return False
    content = test_plan.read_text(encoding="utf-8").lstrip("\ufeff")
    if _LEGACY_HIGH_RISK_RE.search(content):
        return True
    # Round 8: every section whose heading mentions the Risk Matrix, not only
    # the one the count picked — an exact-titled example must not hide the
    # real matrix's Critical row. Not the whole document (review round 7: every
    # risk-headed table in the document blocked a Low-only plan on a
    # `| Risk | Mitigation |` row saying "High traffic"). A section-parse
    # quirk can at worst fall back to 0.12.0's rule above, never below it.
    # Every risk-named column is read (`| Risk Area | Risk |`), and a
    # High/Critical word anywhere in such a cell blocks (`🔴 Critical`).
    return any(_HIGH_RISK_RE.search(cell)
               for row in _decision_risk_cells(content) for _, _, cell in row)


def _decision_risk_cells(content: str) -> list[list[tuple[int, str, str]]]:
    """`(column, header, cell)`, header and cell `_plain`ed, for the risk-named cells of each
    row the gate decision reads: every table of every section whose heading
    mentions the Risk Matrix.

    One list per row; a row shorter than its header contributes only the
    cells it has.
    """
    lines = list(_unfenced_lines(content.lstrip("\ufeff")))
    every_section = [t for n, level, _, _ in _matrix_headings(lines)
                     for t in _risk_tables_in_section(lines, n + 1, level)]
    out = []
    for header, rows in every_section:
        heads = _cells(header)
        cols = _risk_columns(header)
        for row in rows:
            cells = _cells(row)
            out.append([(c, _plain(heads[c]), _plain(cells[c]))
                        for c in cols if c < len(cells)])
    return out


# ISSUE-168: a rating word the plan can use. A lookbehind as well as the
# lookahead, so `Below`, `Lower` and `Highest` are NOT ratings — unlike
# `_HIGH_RISK_RE`, whose blocking is deliberately loose.
_RISK_WORD_RE = re.compile(r"(?<![\w-])(?:Critical|High|Medium|Low)(?![\w-])",
                           re.IGNORECASE)

# A risk-named header that names what the risk IS rather than rating it:
# the WHOLE header is `Risk <noun>` or `<noun> of Risk` (`Risk Area`,
# `Risk Notes`, `Category of Risk`). Its cells are not ratings to warn
# about. Any other risk-named header (`Risk`, `Residual Risk`,
# `Risk (see notes)`, `Risk Level (by type)`) is read as a rating column —
# the noun must qualify Risk, not merely appear (PR #207 review round 2):
# an unknown header errs toward a WARN, not toward silence.
_DESCRIPTIVE_NOUNS = (r"(?:areas?|categor(?:y|ies)|types?|descriptions?|desc|"
                      r"notes?|mitigations?|owners?|factors?|sources?|ids?|"
                      r"names?|summary|details?|comments?|reasons?)")
_DESCRIPTIVE_RISK_HEADER_RE = re.compile(
    rf"risk\s+{_DESCRIPTIVE_NOUNS}|{_DESCRIPTIVE_NOUNS}\s+of\s+risk",
    re.IGNORECASE)


def _unrecognised_risk_cells(root: Path) -> list[str]:
    """ISSUE-168: the distinct values, in document order, of the rating cells
    the gate decision reads that hold no rating it can read.

    Per CELL (PR #207 review): every risk-named column is a rating column
    unless its header is descriptive (`_DESCRIPTIVE_RISK_HEADER_RE`) or it
    is the FIRST column of a table that has another risk column — round 8's
    rule: a first-column `Risk` names risks (`Payment double charge`), it
    does not rate them (review round 2). Each cell of a rating column
    must hold Critical, High, Medium or Low, or a word that blocks. A readable word in another column of the row does not excuse it
    (`| Low latency path | 높음 |`, `| Inherent: Low | Residual: 높음 |`).
    An empty cell is `(empty)`.
    """
    try:
        content = (root / _TEST_PLAN_REL).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    seen: list[str] = []
    for row in _decision_risk_cells(content):
        for col, head, cell in row:
            if col == 0 or _DESCRIPTIVE_RISK_HEADER_RE.fullmatch(head) \
                    or _RISK_WORD_RE.search(cell) or _HIGH_RISK_RE.search(cell):
                continue
            value = cell or "(empty)"
            if value not in seen:
                seen.append(value)
    return seen


def _risk_vocabulary_warning(found: list[tuple[str, list[str]]]) -> list[str]:
    """The ISSUE-168 WARN for `(label, values)` pairs; `[]` when none has a
    value, so a plan rated only in the four words prints what 0.13.0 did."""
    found = [(label, values) for label, values in found if values]
    if not found:
        return []
    out = ["WARN: these Risk Matrix rating cells contain none of "
           "Critical, High, Medium or Low — the only words the gate decision "
           "reads, in any case or emphasis — so they cannot make the gates "
           "blocking:"]
    out += [f"  - {label}: " + ", ".join(f"`{v}`" for v in values)
            for label, values in found]
    out.append("  Write each rating as one of those four words, whatever "
               "language the rest of the plan is in.")
    return out


def _run_verify_gates(project_path: str, blocking: bool = False) -> bool:
    """Run verify_gates.py and report results.

    If blocking=True, gate failures cause checkpoint failure.
    If blocking=False, gate failures are warnings only.
    """
    try:
        import verify_gates
    except ImportError:
        print("WARN: verify_gates.py not available — gate checks skipped")
        return not blocking  # If blocking=True and module missing, FAIL

    pp = Path(project_path)

    # ISSUE-058 (SPEC-058): consult the dormant delegation layer first. Only a
    # valid runtime handoff artifact (KIT_GATE_RESULTS_FILE) yields synthesized
    # results; on ANY other outcome — probe miss, dormant, invalid artifact,
    # binding refusal, or a crash inside the delegation layer — fall back to
    # verify_gates unchanged (the dormant degraded path is byte-identical to
    # the legacy behavior). ISSUE-065: the call carries the binding materials
    # (per-run ephemeral key + this process's start time) — binding, not env
    # presence, is the enforced delegation precondition.
    results = None
    try:
        import synthesize_gate_results as _gate_delegation

        decision, delegated, _reason = _gate_delegation.decide_gate_path(
            pp,
            binding_key=_gate_delegation.generate_binding_key(),
            process_start=_GATE_PROCESS_START,
        )
        if decision == "delegated" and delegated is not None:
            results = delegated
            # A delegated run must never be byte-indistinguishable from a
            # real gate run — only the DEGRADED path is pinned byte-identical
            # (security review, PR #100 finding 2).
            print(
                f"  GATES DELEGATED: {len(delegated)} synthesized gate result(s) "
                f"ingested from {_gate_delegation.GATE_RESULTS_ENV} — tests were "
                "NOT executed by this checkpoint process"
            )
    except Exception:
        results = None

    if results is None:
        try:
            results = verify_gates.run_applicable_gates(pp)
        except Exception as exc:
            print(f"WARN: verify_gates raised an error: {exc}")
            return not blocking  # If blocking=True and gates crash, FAIL

    if not results:
        return True

    has_blocking_failure = False
    for r in results:
        icon = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP", "warn": "WARN"}[r.status]
        blocking_tag = " [blocking]" if r.blocking else ""
        print(f"  GATE {icon}: {r.gate}{blocking_tag} ({r.duration_s:.1f}s)")
        # ISSUE-118: which interpreter produced this verdict, on EVERY status.
        # This is the consumer the kit actually has — `verify_gates.py` is
        # never invoked as a CLI by any skill or hook, it is imported here — so
        # provenance that only prints in `verify_gates.main()` reaches nobody,
        # and a gate whose runtime silently changed looks healthy right up to
        # the point someone bisects it. A PASS is exactly when that happens.
        #
        # `getattr` rather than `r.interpreter`: this loop also renders results
        # synthesized from a delegated handoff, and a synthesizer built against
        # an older GateResult must not crash the consumer. A delegated result
        # carries "" here by construction — the payload validator refuses an
        # `interpreter` key — so a delegated run prints no provenance line,
        # which is the truth: this process resolved no interpreter.
        provenance = getattr(r, "interpreter", "")
        if provenance:
            print(f"        interpreter: {provenance}")
        if r.status == "fail" and r.blocking:
            has_blocking_failure = True
        # Print the output on every status that CARRIES one, not just `fail`.
        # ISSUE-147 made the load and api gates skip with the install command
        # in the message — `brew install k6`, `uv tool install locust`,
        # (the api gate still installs; ISSUE-150) — and this loop printed
        # `GATE SKIP: load (0.0s)` while the GateResult held 367 characters of
        # remediation the operator never saw. A `pass` still prints nothing,
        # because its output is the tool's own stdout and a passing gate has
        # nothing to act on.
        #
        # ISSUE-146 needs the same widening for the same reason: every
        # qualifier the e2e-mobile gate learned to emit — "the scan did NOT
        # complete", "N directories could not be entered", "flow-shaped file(s)
        # that could not be read", "NOT RUN: … only the flows found before it
        # stopped" — was computed and then dropped. Measured there: a partial
        # run and a genuinely testless project produced byte-identical operator
        # output and both returned True, and a skipped BLOCKING gate is a pass,
        # so the sentence explaining the skip is the only thing between the
        # operator and a silent one. Both branches reached this predicate
        # independently; this is the union of their reasons.
        if r.status in ("fail", "skip", "warn"):
            lines = r.output.strip().splitlines()
            for line in lines[-6:]:
                print(f"        {line}")

    if has_blocking_failure:
        if blocking:
            print("FAIL: one or more blocking gates failed")
            return False
        else:
            print("WARN: gate failures detected (non-blocking during implement phase)")

    return True


#: stderr markers of an install refused because the lockfile and the manifest
#: disagree. A bare `EUSAGE` is npm's code for ANY usage error, so it is not
#: enough on its own: the out-of-sync sentence would then be asserted for a
#: failure it does not describe. npm's pair is the 10.9.9 text measured in the
#: ISSUE-157 field run; pnpm's was measured with 10.14.0. Yarn's are the
#: documented messages and were NOT measured.
_LOCK_OUT_OF_SYNC_MARKERS = {
    "npm": ("in sync", "from lock file"),
    "pnpm": ("ERR_PNPM_OUTDATED_LOCKFILE",),
    "yarn": ("Your lockfile needs to be updated", "YN0028"),
}


def _corepack_env() -> dict[str, str]:
    """The environment for every package-manager call the kit makes.

    corepack writes `packageManager` into package.json (auto-pin) the first
    time a shimmed yarn or pnpm runs in a project without one, and can block
    on a download prompt. Both the probe and the install run with both off.
    """
    return {**os.environ, "COREPACK_ENABLE_AUTO_PIN": "0",
            "COREPACK_ENABLE_DOWNLOAD_PROMPT": "0"}


#: Why the last `_yarn_major` returned None, for the WARN that says so.
_YARN_PROBE_FAILURE = ""


def _yarn_major(wt: Path, cwd: str | None) -> int | None:
    """The major of the `yarn` that the install will actually run, or None.

    Always asked, never read from `packageManager`: that field says what
    corepack WOULD run, but with corepack off a global yarn 1.x runs instead,
    and handing it the 2+ flag `--immutable` leaves it free to rewrite
    yarn.lock. With corepack on, the shim answers with the pinned version.
    """
    global _YARN_PROBE_FAILURE
    _YARN_PROBE_FAILURE = ""
    result = _run(["yarn", "--version"], cwd=cwd, timeout=_deps_check_timeout(),
                  env=_corepack_env())
    # A shim may print a notice before the version; take the first line that
    # IS a version, not the first line.
    m = re.search(r"^\s*(\d{1,3})\.\d{1,4}", result.stdout or "", re.MULTILINE)
    if result.returncode == 0 and m:
        return int(m.group(1))
    if _synthesised_reason(result) == _SYNTHESISED_TIMEOUT:
        _YARN_PROBE_FAILURE = (f"`yarn --version` timed out after "
                               f"{_deps_check_timeout()}s (KIT_DEPS_CHECK_TIMEOUT)")
    else:
        _YARN_PROBE_FAILURE = (f"`yarn --version` did not report a version "
                               f"(exit {result.returncode})")
    return None


def _js_install_cmd(wt: Path, cwd: str | None) -> list[str] | None:
    """The install argv that refuses to write the project's lockfile.

    None when no such form can be chosen (a yarn whose major is unknown): not
    installing is recoverable, and a lockfile rewritten on the issue branch is
    the defect this exists to prevent (ISSUE-157).
    """
    if (wt / "pnpm-lock.yaml").exists():
        return ["pnpm", "install", "--frozen-lockfile"]
    if (wt / "yarn.lock").exists():
        major = _yarn_major(wt, cwd)
        if major is None:
            return None
        if major >= 2:
            return ["yarn", "install", "--immutable"]
        return ["yarn", "install", "--frozen-lockfile"]
    if (wt / "package-lock.json").exists() or (wt / "npm-shrinkwrap.json").exists():
        return ["npm", "ci"]
    return ["npm", "install", "--no-package-lock"]


def _tree_snapshot(cwd: str | None,
                   hash_only: set[str] | None = None) -> dict[str, str] | None:
    """Every non-ignored path `git status` lists, mapped to its status AND content.

    The status line alone cannot see a second write to a path that was already
    modified (` M` before and after), so a file's blob hash is part of the
    value. `--untracked-files=all` lists each file inside an untracked
    directory, so a write into one is a key of its own rather than a collapsed
    `dir/` entry whose value never changes. Paths are relative to the
    repository root, so they are hashed from there, in ONE `git hash-object
    --stdin-paths` call. With `hash_only`, only those paths are hashed: a
    path that is new after the install is already a new key, so hashing it
    adds nothing, and a project that does not ignore `node_modules/` would
    otherwise hash every file `npm ci` wrote. None when git could not answer —
    distinct from `{}`, a clean tree; `_SNAPSHOT_FAILURE` then says why.
    """
    global _SNAPSHOT_FAILURE
    _SNAPSHOT_FAILURE = ""
    top = _run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, timeout=30)
    if top.returncode != 0:
        _SNAPSHOT_FAILURE = _snapshot_failure(top)
        return None
    root = top.stdout.strip()
    result = _run(["git", "status", "--porcelain=v1", "-z",
                   "--untracked-files=all"], cwd=root,
                  timeout=_deps_check_timeout())
    if result.returncode != 0:
        _SNAPSHOT_FAILURE = _snapshot_failure(result)
        return None
    entries = (result.stdout or "").split("\0")
    status_of: dict[str, str] = {}
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        status, path = entry[:2], entry[3:]
        if "R" in status or "C" in status:
            i += 1  # porcelain -z: the rename source follows as its own field
        status_of[path] = status
    files = [p for p in status_of if (hash_only is None or p in hash_only)
             and (Path(root) / p).is_file()]
    digests: dict[str, str] = {}
    if files:
        h = _run(["git", "hash-object", "--stdin-paths"], cwd=root,
                 timeout=_deps_check_timeout(), input="\n".join(files) + "\n")
        lines = (h.stdout or "").split()
        if h.returncode != 0 or len(lines) != len(files):
            _SNAPSHOT_FAILURE = _snapshot_failure(h)
            return None
        digests = dict(zip(files, lines))
    return {p: f"{st}:{digests.get(p, '')}" for p, st in status_of.items()}


#: Why the last `_tree_snapshot` returned None, for the NOTE that says so.
_SNAPSHOT_FAILURE = ""

#: Seconds each check around the install may take by default: every git call
#: of the tree snapshot (a project that does not ignore `node_modules/` lists
#: every installed file) and the `yarn --version` probe (a corepack shim may
#: download the pinned yarn first).
_DEFAULT_DEPS_CHECK_TIMEOUT = 120


def _deps_check_timeout() -> int:
    """KIT_DEPS_CHECK_TIMEOUT (seconds, 1-99999), else the default."""
    raw = os.environ.get("KIT_DEPS_CHECK_TIMEOUT", "").strip()
    if re.fullmatch(r"[1-9][0-9]{0,4}", raw):
        return int(raw)
    return _DEFAULT_DEPS_CHECK_TIMEOUT


def _snapshot_failure(result: subprocess.CompletedProcess) -> str:
    if _synthesised_reason(result) == _SYNTHESISED_TIMEOUT:
        return (f"git timed out after {_deps_check_timeout()}s "
                f"(KIT_DEPS_CHECK_TIMEOUT)")
    return "git status could not be read"


#: How many changed paths the WARN names before summarising the rest — a
#: project that does not ignore `node_modules/` would otherwise print
#: thousands of them.
_TOUCHED_SHOWN = 20


def _report_tree_change(before: dict[str, str] | None, cwd: str | None) -> None:
    """WARN naming every non-ignored path changed since `before`."""
    # A failed first snapshot leaves nothing to compare with, so the second is
    # not taken: it would only cost time and overwrite the reason.
    after = None if before is None else _tree_snapshot(cwd, hash_only=set(before))
    if before is None or after is None:
        print(f"  NOTE: {_SNAPSHOT_FAILURE or 'git status could not be read'}, "
              f"so whether the install changed tracked files was not checked")
        return
    touched = sorted(p for p in set(before) | set(after)
                     if before.get(p) != after.get(p))
    if touched:
        shown = ", ".join(touched[:_TOUCHED_SHOWN])
        more = len(touched) - _TOUCHED_SHOWN
        if more > 0:
            shown += f" and {more} more"
        print(f"  WARN: the dependency install changed, created or removed "
              f"{shown} — the install did this, not your change; nothing was "
              f"restored")


def _install_js_deps(wt: Path, cwd: str | None) -> bool:
    """Install from the lockfile, never writing it; report what the install touched.

    The first version ran `npm install --legacy-peer-deps`, which rewrote
    `package-lock.json` on the issue branch and dropped every auto-installed
    peer from it; the next `npm ci` refused that lockfile (ISSUE-157).
    """
    # Taken FIRST: choosing the command can itself run `yarn --version`, and
    # anything that writes must fall between the two snapshots — on EVERY
    # path out of here, including the one that installs nothing.
    before = _tree_snapshot(cwd)
    install_cmd = _js_install_cmd(wt, cwd)
    if install_cmd is None:
        print(f"  WARN: yarn.lock found but the yarn major could not be "
              f"determined ({_YARN_PROBE_FAILURE}), so no install ran — "
              f"`--frozen-lockfile` (1.x) and `--immutable` (2+) are not "
              f"interchangeable, and a guess could rewrite yarn.lock")
        _report_tree_change(before, cwd)
        return False

    print(f"  Installing JS dependencies in worktree ({' '.join(install_cmd)})...")
    result = _run(install_cmd, cwd=cwd, timeout=120, env=_corepack_env())
    _report_tree_change(before, cwd)

    if result.returncode == 0:
        return True
    manager = install_cmd[0]
    print(f"  WARN: {' '.join(install_cmd)} failed (exit {result.returncode})")
    err = (result.stderr or "") + (result.stdout or "")
    markers = _LOCK_OUT_OF_SYNC_MARKERS.get(manager, ())
    if (manager != "npm" or "EUSAGE" in err) and any(m in err for m in markers):
        print(f"  The lockfile and package.json are out of sync, so {manager} "
              f"refused to install from the lockfile. Remedy: run the "
              f"project's own `{manager} install` where package.json was "
              f"changed, and commit the lockfile it writes.")
        if manager == "npm":
            print("  If the lockfile was written by `npm install "
                  "--legacy-peer-deps`, it lacks the peers `npm ci` expects: "
                  "set `legacy-peer-deps=true` in the project's .npmrc, or "
                  "reinstall without the flag and commit the result.")
    elif manager == "npm" and "ERESOLVE" in err:
        print("  npm could not resolve the project's peer dependencies. The "
              "kit no longer passes `--legacy-peer-deps`; a project that "
              "relies on it sets `legacy-peer-deps=true` in its own .npmrc.")
    return False


def _ensure_deps_installed(wt: Path, cwd: str | None) -> bool:
    """Install dependencies in worktree if not already present.

    Returns True if deps are ready, False if installation failed.
    """
    return not _install_failures(wt, cwd)


_JS_INSTALL_FAILED_MARKER = "kit-js-install-failed"


def _js_install_failed_marker(wt: Path) -> Path | None:
    """Where a failed JS install is remembered: this checkout's git dir
    (`git rev-parse --git-path`), so the marker is in no working tree and no
    `git status`. None when `wt` is not the TOP of a git checkout: a project
    in a subdirectory would share its repo's one marker with every other
    project there (PR #205 review)."""
    r = _run(["git", "rev-parse", "--show-toplevel", "--git-path",
              _JS_INSTALL_FAILED_MARKER], cwd=str(wt))
    out = (r.stdout or "").strip().splitlines()
    if r.returncode != 0 or len(out) != 2:
        return None
    try:
        if Path(out[0]).resolve() != wt.resolve():
            return None
    except OSError:
        return None
    path = Path(out[1])
    return path if path.is_absolute() else wt / path


def _installed_signature(nm: Path) -> str:
    """The installed top-level packages of `nm`, one per line (a package
    counts only with its `package.json`, as `_node_package_names` has it)."""
    try:
        return "\n".join(sorted(_node_package_names(nm, installed_only=True)))
    except OSError:
        return ""


def _marker_signature(marker: Path) -> str | None:
    try:
        return marker.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _set_marker(marker: Path | None, failed: bool, signature: str = "") -> None:
    if marker is None:
        return
    try:
        if failed:
            marker.write_text(signature, encoding="utf-8")
        else:
            marker.unlink(missing_ok=True)
    except OSError:
        pass  # remembering is best-effort; the verdict never depends on it


def _pip_is_the_test_interpreters(cwd: str | None) -> bool:
    """Whether PATH `pip` belongs to the interpreter the tests will run on:
    the same `pip --version` line (it names pip's site-packages) from both.
    False when either cannot answer — the attribution's "may be" then
    stands, which is the safe side for a line that changes no verdict."""
    argv, _, refusal = _pytest_prefix(cwd or ".", gate="implement/test")
    if refusal or not argv:
        return False
    theirs = _run(["pip", "--version"], cwd=cwd, timeout=60)
    tests = _run([*argv, "-m", "pip", "--version"], cwd=cwd, timeout=60)
    return (theirs.returncode == 0 and tests.returncode == 0
            and theirs.stdout.strip() == tests.stdout.strip() != "")


def _install_failures(wt: Path, cwd: str | None) -> set[str]:
    """Install dependencies in worktree if not already present, and return
    the ecosystems whose install was attempted and failed: a subset of
    {"js", "python"} (SPEC-162 attributes a runner's FAIL only to its own).

    A Python install where neither `uv` nor `pip` is on PATH was never
    attempted, so it is not a failure here; its WARN is unchanged.
    """
    failed: set[str] = set()

    # JS/TS: install node_modules if package.json exists but node_modules
    # doesn't — from the lockfile, never writing it (ISSUE-157). A failed
    # install is REMEMBERED (ISSUE-165): it can leave a partial node_modules/,
    # and the next run, skipping on it, hid the failure. That run does not
    # reinstall — `npm ci` deletes node_modules/ first, and the developer may
    # have repaired it (PR #205 review) — it only keeps the attribution, until
    # the set of installed packages differs from the one the failure left
    # (dot-entries such as `.vite` or `.cache`, which test tools write, are
    # not packages), or a run's JS tests pass. The marker lives in the git
    # dir, outside the tree.
    nm = wt / "node_modules"
    if (wt / "package.json").exists():
        marker = _js_install_failed_marker(wt)
        if not nm.is_dir():
            if _install_js_deps(wt, cwd):
                _set_marker(marker, False)
            else:
                failed.add("js")
                _set_marker(marker, True, _installed_signature(nm))
        elif marker is not None and marker.exists():
            if _installed_signature(nm) != _marker_signature(marker):
                _set_marker(marker, False)  # repaired after the failure
            else:
                print("  WARN: the last JS dependency install in this worktree "
                      "failed, and node_modules/ has not changed since, so it "
                      "may be incomplete (ISSUE-165)")
                failed.add("js")

    # Python: install if pyproject.toml exists
    if (wt / "pyproject.toml").exists():
        uv = _run(["uv", "sync"], cwd=cwd, timeout=60)
        if uv.returncode != 0:
            pip = _run(["pip", "install", "-e", "."], cwd=cwd, timeout=60)
            if pip.returncode == 0 and not _pip_is_the_test_interpreters(cwd):
                # ISSUE-165: the fallback may have installed somewhere the
                # tests do not run. pip SUCCEEDED, so this is its own state,
                # worded as unconfirmed, never as failed (#205 review round 3).
                uv_said = ("uv is not on PATH"
                           if _synthesised_reason(uv) == _SYNTHESISED_BINARY_ABSENT
                           else "uv sync failed")
                print(f"  WARN: {uv_said}, and `pip install -e .` could not be "
                      f"confirmed to have installed into the environment the "
                      f"tests run in")
                failed.add(_PYTHON_UNCONFIRMED)
            elif pip.returncode != 0:
                print(f"  WARN: dependency install failed (uv sync and pip install both failed)")
                absent = all(_synthesised_reason(r) == _SYNTHESISED_BINARY_ABSENT
                             for r in (uv, pip))
                if not absent:
                    failed.add("python")

    return failed


#: How many packages the escape report names before summarising the rest.
_ESCAPES_SHOWN = 20


def _node_package_names(node_modules: Path, *, installed_only: bool = False) -> set[str]:
    """Top-level package names in `node_modules`, `@scope/name` for scoped ones.

    Dot-entries (`.bin`, `.package-lock.json`, `.pnpm`) are not packages.
    With `installed_only`, an entry counts only if it has a `package.json`:
    an empty or half-extracted directory, or a broken link, is a miss for
    Node's resolver, which then walks up. Raises OSError when a directory
    cannot be listed.
    """
    def keep(path: str) -> bool:
        return not installed_only or os.path.isfile(os.path.join(path, "package.json"))

    names: set[str] = set()
    with os.scandir(node_modules) as entries:
        for entry in entries:
            if entry.name.startswith("."):
                continue
            if entry.name.startswith("@") and entry.is_dir():
                with os.scandir(entry.path) as scoped:
                    names.update(f"{entry.name}/{child.name}" for child in scoped
                                 if not child.name.startswith(".") and keep(child.path))
            elif entry.is_dir() and keep(entry.path):
                names.add(entry.name)
            elif installed_only is False and entry.is_symlink():
                names.add(entry.name)  # a dangling link still names a package
    return names


def _report_parent_node_modules_escapes(wt: Path) -> None:
    """SPEC-160: name the packages `wt` can resolve only through a PARENT
    directory's `node_modules/`.

    Node's resolver walks every ancestor's `node_modules/`. A worktree under
    `<main>/.worktrees/` therefore finds what it lacks in the main checkout's,
    and in any other ancestor's, such as a stray `.worktrees/node_modules` or
    `~/node_modules` (review round 3). A test can then pass on a dependency a
    clean clone of the branch does not have (ISSUE-160). Every ancestor is
    compared, nearest first, which is the order Node uses. This reports what
    CAN escape, not what did, and changes no result. It is silent only when
    the answer is known and empty: no ancestor has a `node_modules/`, or none
    adds a package. A listing that failed says so.
    """
    try:
        wt_r = wt.resolve()
    except OSError as exc:
        print(f"  NOTE: could not resolve the worktree path ({exc}); the "
              f"parent node_modules check did not run")
        return
    parents = [d / "node_modules" for d in wt_r.parents
               if (d / "node_modules").is_dir()]
    if not parents:
        return
    where = ", ".join(str(p) for p in parents)
    ours_nm = wt_r / "node_modules"
    if not ours_nm.is_dir():
        print(f"WARN: this worktree has no node_modules/, so every package "
              f"resolves from a parent directory: {where} (SPEC-160)")
        print("  Tests that pass here run on those directories' dependencies, "
              "not on this branch's; check the dependency install above.")
        return
    try:
        ours = _node_package_names(ours_nm, installed_only=True)
        theirs: set[str] = set()
        for nm in parents:
            theirs |= _node_package_names(nm)
    except OSError as exc:
        print(f"  NOTE: could not list node_modules ({exc}), so packages this "
              f"worktree resolves only through a parent directory were not "
              f"checked")
        return
    only = sorted(theirs - ours)
    if not only:
        return
    shown = ", ".join(only[:_ESCAPES_SHOWN])
    if len(only) > _ESCAPES_SHOWN:
        shown += f" and {len(only) - _ESCAPES_SHOWN} more"
    print(f"WARN: {len(only)} package(s) can resolve only through a parent "
          f"directory's node_modules: {shown}")
    print(f"  They are not installed in {ours_nm}, so Node finds them in "
          f"{where}. The cause can be this branch's package.json or an "
          f"install that did not finish; either way a test that passes only "
          f"because of one is not evidence about this branch (SPEC-160).")


#: In `_install_failures`' result: the Python install SUCCEEDED (the pip
#: fallback) but could not be confirmed to reach the test interpreter.
_PYTHON_UNCONFIRMED = "python-unconfirmed"


def _install_names(failed: set[str]) -> str:
    return " and ".join({"js": "JS", "python": "Python"}[e] for e in sorted(failed))


def _attribute_to_failed_install(runner: str, failed: set[str]) -> None:
    """SPEC-162: after a `runner` FAIL, say when THAT runner's install failed.

    Printed only then, so a run whose install succeeded, was skipped, or
    failed for the other ecosystem prints exactly what it printed before.
    "may be" is the whole claim — no remedy is given, because the FAIL can
    be the code's (or a coverage floor's) even then (PR #202 review)."""
    if runner in failed:
        print(f"  The {_install_names({runner})} dependency install above "
              f"failed, so this failure may be the install's rather than the "
              f"code's (SPEC-162).")
    elif runner == "python" and _PYTHON_UNCONFIRMED in failed:
        print("  The Python dependency install above could not be confirmed "
              "to reach the test interpreter, so this failure may be the "
              "install's rather than the code's (SPEC-162).")


def _js_bin(name: str, cwd: Path, root: Path) -> Path | None:
    """The worktree's own installed bin for `name`: `node_modules/.bin/<bin>`
    in `cwd` or a parent up to the worktree root. A scoped package maps to
    its bin through its package.json. None when the worktree has none."""
    import json as _json
    d = cwd
    while True:
        nm = d / "node_modules"
        bin_name = name
        if name.startswith("@"):
            try:
                meta = _json.loads((nm / name / "package.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = None
            b = meta.get("bin") if isinstance(meta, dict) else None
            short = name.split("/", 1)[1]
            if isinstance(b, str):
                bin_name = short
            elif isinstance(b, dict) and b:
                bin_name = short if short in b else (next(iter(b)) if len(b) == 1 else "")
            else:
                bin_name = ""
        if bin_name:
            cand = nm / ".bin" / bin_name
            try:
                real = cand.resolve()
            except OSError:
                real = None
            if cand.is_file() and real is not None and (real == root or root in real.parents):
                return cand
        if d == root or root not in d.parents:
            return None
        d = d.parent


def _inside(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def _process_ac_argvs(command: str, wt: Path) -> tuple[list[tuple[list[str], Path]], str]:
    """`([(argv, cwd), ...], "")` for one backticked command, or `([], why)`.

    The SHAPE is `validate_issues.process_ac_plan` — the same check the
    kickoff warning makes, so what kickoff lets through is what runs. This
    adds what needs the worktree: `cd` and every path the plan names must
    resolve inside it (symlinks followed), and a JS tool is the worktree's
    own `node_modules/.bin` entry, run directly, so no package is ever
    fetched and no global install is used.
    """
    import validate_issues
    steps, why = validate_issues.process_ac_plan(command)
    if why:
        return [], why
    root = wt.resolve()
    cwd = root
    runs: list[tuple[list[str], Path]] = []
    for step in steps:
        if step[0] == "cd":
            target = (cwd / step[1]).resolve()
            if not _inside(target, root) or not target.is_dir():
                return [], f"`cd {step[1]}` does not name a directory inside the worktree"
            cwd = target
            continue
        if step[0] == "script":
            runs.append((list(step[1]), cwd))
            continue
        _kind, tool, args, launcher, paths = step
        for value in paths:
            if not _inside((cwd / value).resolve(), root):
                return [], f"`{value}` names a path outside the worktree"
        if launcher in ("npx", "bunx") or (not launcher and tool in validate_issues._JS_TOOLS):
            # Only the worktree's own install: a global one, or one npx
            # would fetch, is not what the branch declares (PR #249 review).
            local = _js_bin(tool, cwd, root)
            if local is None:
                return [], (f"`{tool}` is not installed in the worktree's node_modules — "
                            f"it is not fetched, nor taken from PATH")
            runs.append(([str(local), *args, *(["--no-fix"] if tool == "ruff" and "check" in args
                                                and "--no-fix" not in args else [])], cwd))
        elif tool == "ruff" and "check" in args and "--no-fix" not in args:
            # A worktree config with `fix = true` rewrote the tree and passed
            # (PR #249 review round 3); `ruff format` is refused for the same.
            prefix = ["uv", "run"] if launcher == "uv run" else (
                [sys.executable, "-m"] if launcher == "python -m" else [])
            runs.append(([*prefix, tool, *args, "--no-fix"], cwd))
        elif launcher == "uv run":
            runs.append((["uv", "run", tool, *args], cwd))
        elif launcher == "python -m":
            runs.append(([sys.executable, "-m", tool, *args], cwd))
        else:
            runs.append(([tool, *args], cwd))
    return runs, ""


def _run_process_acs(issue_id: str, wt: Path) -> bool:
    """Run every process AC's commands in the worktree (ISSUE-196).

    True when the issue has none, or when every command of every one exits 0.
    A process AC naming no backticked command, or naming one this refuses to
    run, FAILS: the AC cannot be satisfied, and every AC must be. A `then`
    clause that claims more than a pass is named in a WARN: that part is not
    checked here.

    The kit runs every command as an argv, without a shell. `npm test` and
    `npm run <script>` run a script of the worktree's own package.json, which
    its package manager runs through a shell — the same trust as the suite.
    """
    import validate_issues
    block = _find_issue_block(issue_id)
    if not block:
        return True
    ac_lines = re.findall(r"(?:^[-*]\s+\[.\]\s+|^\s+\d+\.\s+)(.+)", block, re.MULTILINE)
    ok = True
    for ac in ac_lines:
        commands = validate_issues.process_ac_commands(ac)
        if commands is None:
            continue
        label = ac.strip()[:80]
        extra = validate_issues.process_ac_extra_claim(ac) if commands else ""
        if extra:
            print(f"WARN: process AC says more than that its commands pass "
                  f"(\"{extra}\"); this checkpoint does not check that part: {label}")
        if not commands:
            print(f"FAIL: process AC names no command to run: {label}")
            print("  Write the exact command in backticks in its `when` clause "
                  "(e.g. `npm test`), so this checkpoint can run it.")
            ok = False
            continue
        for command in commands:
            runs, why = _process_ac_argvs(command, wt)
            if why:
                print(f"FAIL: process AC command `{command}` was not run — {why}: {label}")
                ok = False
                break
            for argv, cwd in runs:
                try:
                    result = _run(argv, cwd=str(cwd), timeout=_test_timeout())
                except (OSError, subprocess.SubprocessError) as exc:
                    print(f"FAIL: process AC command `{command}` could not run ({exc}): {label}")
                    ok = False
                    break
                if result.returncode != 0:
                    print(f"FAIL: process AC command `{command}` exited "
                          f"{result.returncode}: {label}")
                    tail = ((result.stdout or "") + (result.stderr or ""))[-800:]
                    if tail.strip():
                        print(tail)
                    ok = False
                    break
            else:
                print(f"PASS: process AC command `{command}` passed")
                continue
            break
    return ok


def verify_implement_test(issue_id: str, **_) -> bool:
    """Tests pass AND meet minimum coverage threshold."""
    wt_path = _find_worktree_path(issue_id)
    cwd = wt_path if wt_path else None
    wt = Path(cwd) if cwd else Path.cwd()

    # Ensure dependencies are installed before running tests. The result
    # changes no exit code (SPEC-162, Option B): it only says, on the verdict
    # itself, that a failed install may be what the verdict is about.
    failed_installs = _install_failures(wt, cwd)

    has_python, has_js = _detect_test_runners(wt)
    if has_js:
        _report_parent_node_modules_escapes(wt)

    ok = True
    # ISSUE-126: resolved LAZILY, and only when a Python run will actually
    # happen. Resolving unconditionally would refuse a JS-only project over a
    # Python environment it never needed — an ADDED refusal, which is the one
    # direction this change may not take. Empty provenance means no Python ran,
    # and `_print_interpreter` prints nothing for it.
    test_argv: list[str] = []
    test_interp = ""
    if has_python or not has_js:
        test_argv, test_interp, test_refusal = _pytest_prefix(
            cwd or ".", gate="implement/test")
        # REFUSAL DECISION for this site: refuse. A coverage or suite verdict
        # from an interpreter the project never declared answers a different
        # question than the one the gate asked.
        if test_refusal:
            print(f"FAIL: {test_refusal}")
            _print_interpreter(test_interp)
            _attribute_to_failed_install("python", failed_installs)
            return False

    if has_python and _python_coverage_applies(wt, has_js):
        ok = _run_python_tests_with_coverage(cwd, test_argv)
        if not ok:
            _attribute_to_failed_install("python", failed_installs)
    elif has_python:
        result = _run([*test_argv, "-m", "pytest", "-q", "--tb=short"],
                      cwd=cwd, timeout=_test_timeout())
        if result.returncode == 5 and has_js and not _has_pytest_config(wt):
            # PR #210 review: before ISSUE-171 this tree ran `npm test` alone;
            # a pytest that collects nothing is not a Python suite failing.
            # With a pytest config it may be one (a mistyped `testpaths`), as
            # in the smoke.
            print("  note: pytest collected no tests; the JS suite below "
                  "decides")
        elif result.returncode != 0:
            print(f"FAIL: pytest failed (exit {result.returncode})")
            if result.stdout:
                print(result.stdout[-500:])
            if result.stderr:
                print(result.stderr[-500:])
            _attribute_to_failed_install("python", failed_installs)
            ok = False

    if has_js and ok:
        ok = _run_js_tests_in_worktree(cwd)
        if ok:  # the JS tests resolved what they need: forget a past failure
            _set_marker(_js_install_failed_marker(wt), False)
        # A watch-mode refusal is the test script's, whatever the install did.
        if not ok and _npm_watch_mode_refusal(wt) is None:
            _attribute_to_failed_install("js", failed_installs)

    if not has_python and not has_js:
        # Fallback: try pytest anyway
        result = _run([*test_argv, "-m", "pytest", "-q", "--tb=short"], cwd=cwd, timeout=_test_timeout())
        if result.returncode != 0:
            print(f"FAIL: pytest failed (exit {result.returncode})")
            if result.stdout:
                print(result.stdout[-500:])
            _attribute_to_failed_install("python", failed_installs)
            return False

    if ok:
        _print_interpreter(test_interp)
        print("PASS: tests passed")
        # Only the installs of runners that RAN: a failed install whose
        # tests never ran says nothing about this pass (#202 review round 2).
        ran = ({"python"} if has_python or not has_js else set()) | (
            {"js"} if has_js else set())
        relevant = failed_installs & ran
        if relevant:
            print(f"WARN: the tests passed although the "
                  f"{_install_names(relevant)} dependency install above "
                  f"failed, so they ran on dependencies already present in "
                  f"this environment, not on ones this run installed "
                  f"(SPEC-162)")
        if "python" in ran and _PYTHON_UNCONFIRMED in failed_installs:
            print("WARN: the tests passed, but the Python dependency install "
                  "above could not be confirmed to reach the test interpreter "
                  "(SPEC-162)")

    if ok:
        ok = _run_process_acs(issue_id, wt)

    # Run verify_gates — blocking if test_plan.md has High/Critical risk flows
    if ok:
        has_high_risk, high_in, plan_note = _plan_risk_decision(wt)
        for line in plan_note:
            print(line)
        if has_high_risk:
            # Named only when the copies differ: with one copy the 0.12.0
            # wording is unambiguous and stays byte-identical.
            where = (" and ".join(str(p) for p in high_in) if plan_note
                     else "test_plan.md")
            print(f"  High-risk flows detected in {where} — gates are BLOCKING")
        # ISSUE-168: the copies the decision read — both when they differ.
        read = [wt] if not plan_note else [wt, _repo_root()]
        for line in _risk_vocabulary_warning(
                [(str(d / _TEST_PLAN_REL) if plan_note else "docs/test_plan.md",
                  _unrecognised_risk_cells(d)) for d in read]):
            print(line)
        if has_high_risk:
            ok = ok and _run_verify_gates(str(wt), blocking=True)
        else:
            _run_verify_gates(str(wt), blocking=False)

    return ok


def verify_implement_push(issue_id: str, **_) -> bool:
    """Remote branch exists (fetches latest refs first)."""
    wt_path = _find_worktree_path(issue_id)
    cwd = wt_path if wt_path else None

    # Fetch to ensure local remote-tracking refs are up to date
    _run(["git", "fetch", "--prune"], cwd=cwd)

    result = _run(["git", "branch", "-r"], cwd=cwd)
    if result.returncode != 0:
        print("FAIL: git branch -r failed")
        return False

    slug = issue_id.lower()
    branch_pattern = re.compile(
        rf"{re.escape(slug)}{_SLUG_BOUNDARY}", re.IGNORECASE
    )
    if not any(branch_pattern.search(line) for line in result.stdout.splitlines()):
        print(f"FAIL: no remote branch found matching '{slug}'")
        return False

    print(f"PASS: remote branch exists for {issue_id}")
    return True


def verify_implement_pr(issue_id: str, pr: str | None = None, **_) -> bool:
    """PR exists and body contains a GitHub closing keyword (`Closes/Fixes/Resolves #N`)."""
    pr_num = _extract_pr_number(issue_id, pr=pr)
    if pr_num is None:
        return False

    result = _run_with_retry(["gh", "pr", "view", pr_num, "--json", "body", "-q", ".body"])
    if result.returncode != 0:
        print(f"FAIL: gh pr view {pr_num} failed: {result.stderr.strip()}")
        return False

    # GitHub recognizes: close(s/d), fix(es/ed), resolve(s/d) + #N
    if not re.search(r"(?:Close[sd]?|Fix(?:e[sd])?|Resolve[sd]?)\s+#\d+", result.stdout, re.IGNORECASE):
        print(f"FAIL: PR #{pr_num} body does not contain a closing keyword (Closes/Fixes/Resolves #N)")
        return False

    # A WARN inside a phase that is itself advisory. The first version of this
    # comment said "ADVISORY within a BLOCKING phase", which is false —
    # `("implement", "pr")` is in `ADVISORY_PHASES` and the skill labels it
    # "ADVISORY (report & continue)". That mattered because SPEC-133's third
    # Open Question — "is the `pr`-phase check advisory for a reason that
    # survives review?" — was answered on that false premise. The reason that
    # does survive: a missing `## References` heading is a documentation gap,
    # and the closing-keyword check above is the only thing in this verifier
    # worth a non-zero exit. Saying nothing would be the silent non-action the
    # rule forbids, so it warns and the verdict is unchanged either way.
    # No `block is None` guard: `_extract_pr_number` above already called
    # `_find_issue_block` and returned False for every None case, so the branch
    # could not fire — dead code, which this repo forbids. If it ever had
    # fired it would have printed `FAIL:` and `PASS:` in one verdict, the exact
    # pattern `verify_implement_references`'s docstring condemns.
    block = _find_issue_block(issue_id) or ""
    references = re.search(r"^- References:\s*(.*)$", block, re.M)
    if references and _reference_paths_module().entries(
            references.group(1).strip()):
        # The HEADING, anchored to a line start — `"## References" in body`
        # is satisfied by a quoted mention in prose.
        if not re.search(r"^#{2,6}\s+References\s*$", result.stdout, re.M):
            print(f"WARN: PR #{pr_num} body has no `## References` heading, "
                  f"but {issue_id} cites design references — a reviewer "
                  f"cannot tell which files the work was judged against")
        else:
            print(f"  PR #{pr_num} body carries its `## References` heading")

    print(f"PASS: PR #{pr_num} exists with closing keyword reference")
    return True


def verify_implement_registry(issue_id: str, **_) -> bool:
    """Status is `doing` and a PR field exists in issues.md.

    /implement opens a PR but does NOT merge it, so ``doing`` (PR open) is the
    terminal state for this phase. ``done`` means merged and is written by
    /ship after the merge (ISSUE-105): `sprint_queue.py` reads it as a
    finished dependency, so a ``done`` here would let a dependent issue start
    on code that is not on main. Before ISSUE-105 this accepted ``done`` too,
    because /implement step 12 wrote it.
    """
    block = _find_issue_block(issue_id)
    if block is None:
        return False

    status = _extract_field(block, "Status")
    pr_field = _extract_field(block, "PR")

    if status == "done":
        print(f"FAIL: {issue_id} Status is 'done' while its PR is open — leave it "
              f"at 'doing'; /ship sets 'done' after the merge")
        return False
    if status != "doing":
        print(f"FAIL: {issue_id} Status is '{status}', expected 'doing'")
        return False
    if not pr_field:
        print(f"FAIL: {issue_id} has no PR field")
        return False

    print(f"PASS: {issue_id} registry updated (Status={status}, PR present)")
    return True


def verify_ship_registry(issue_id: str, pr: str | None = None, **_) -> bool:
    """After the merge: Status is `done`, a PR is recorded, and every Board
    line of the issue is ticked (ISSUE-105).

    One exception, decided HERE from the merged PR's head branch and not by
    the agent (PR #248 review round 2): a spec-only PR (`issue/ISSUE-NNN-spec`,
    the first of a Spec-Required issue's two PRs outside a sprint) merges no
    implementation, so the issue must still be `doing`. An exception applied
    in prose would skip the only check that could see it misapplied; here a
    misapplied one FAILs in both directions.
    """
    block = _find_issue_block(issue_id)
    if block is None:
        return False
    status = _extract_field(block, "Status")
    if not _extract_field(block, "PR"):
        print(f"FAIL: {issue_id} has no PR field")
        return False
    import registry_regression
    pr_num = _extract_pr_number(issue_id, pr=pr)
    if pr_num is None:
        # It printed why: no PR it can name, a foreign URL, or several PRs
        # and no `--pr` — never guess which one merged (PR #254 review).
        return False
    head = None
    if pr_num is not None:
        result = _run_with_retry(["gh", "pr", "view", pr_num, "--json", "headRefName"])
        if result.returncode == 0:
            try:
                data = json.loads(result.stdout)
            except (ValueError, TypeError):
                data = None
            if isinstance(data, dict) and isinstance(data.get("headRefName"), str):
                head = data["headRefName"]
    spec_only = head is not None and registry_regression.is_spec_head(head, issue_id)
    unmerged: list[str] = []
    if spec_only:
        # The named PR is spec-only; whether the ISSUE is finished depends on
        # the other PRs the field records (PR #254 review round 3: judged
        # alone, a merged implementation PR was reported "not merged").
        others = [n for n, _r in registry_regression.pr_refs(_extract_field(block, "PR"))
                  if n != pr_num]
        states = []
        for number in others:
            answer = _run_with_retry(["gh", "pr", "view", number, "--json", "state,headRefName"])
            try:
                data = json.loads(answer.stdout) if answer.returncode == 0 else None
            except (ValueError, TypeError):
                data = None
            if (not isinstance(data, dict) or not isinstance(data.get("state"), str)
                    or not isinstance(data.get("headRefName"), str)):
                print(f"FAIL: PR #{number}, also recorded for {issue_id}, cannot be read, "
                      f"so whether its implementation is merged is unknown")
                return False
            other_head = data["headRefName"]
            if registry_regression.is_spec_head(other_head, issue_id):
                continue
            # The rule `registry_reconcile` applies: a PR counts toward this
            # issue only from its own branch (PR #254 review round 4).
            branch = _extract_field(block, "Branch").strip().strip("`")
            if other_head != branch and not other_head.startswith(f"issue/{issue_id}-"):
                print(f"FAIL: PR #{number}, also recorded for {issue_id}, is from "
                      f"{other_head!r}, not this issue's branch — fix the PR field")
                return False
            states.append((number, data["state"]))
        unmerged = [n for n, state in states if state != "MERGED"]
        if states and not unmerged:
            spec_only = False          # implementation merged too: the done rule applies
    if spec_only:
        if status != "doing":
            why = (f"implementation PR {', '.join('#' + n for n in unmerged)} is not merged"
                   if unmerged else "no implementation PR is recorded")
            print(f"FAIL: PR #{pr_num} is {issue_id}'s spec-only PR ({head}) and {why}, "
                  f"so Status must stay 'doing', not '{status}'")
            return False
        print(f"PASS: PR #{pr_num} is the spec-only PR ({head}); {issue_id} stays "
              f"'doing' until its implementation PR ships")
        return True
    if status != "done":
        print(f"FAIL: {issue_id} Status is '{status}', expected 'done' after the merge")
        if head is None:
            print("  NOTE: the PR's head branch could not be read, so whether this "
                  "was a spec-only PR was not checked.")
        return False
    text = (_repo_root() / "issues.md").read_text(encoding="utf-8")
    # The Board as `registry_regression` reads it: fence-aware and scoped to
    # THE `## Board` section, so a checklist quoted in an issue body does not
    # count (PR #248 review).
    import registry_regression
    try:
        board = [checked for iid, checked in registry_regression.board_entries(text)
                 if iid == issue_id]
    except ValueError as exc:
        print(f"FAIL: cannot read the Board in issues.md ({exc})")
        return False
    if board and not all(board):
        print(f"FAIL: {issue_id}'s Board line is not ticked — write `- [x] {issue_id}:`")
        return False
    print(f"PASS: {issue_id} registry finalized (Status=done, PR present"
          f"{', Board ticked' if board else ', no Board line'})")
    if head is None:
        print("  NOTE: the PR's head branch could not be read, so whether this was "
              "a spec-only PR (which must stay 'doing') was not checked.")
    return True


# ── Review skill verifiers ───────────────────────────────────────────


def _review_notes_path(wt: Path, basename: str, issue_id: str) -> Path | None:
    """Resolve a review-notes file, preferring the per-issue path.

    Parallel pipelines all appended to a single shared ``docs/<basename>.md``,
    which produced repeated merge conflicts even when the source diffs were
    disjoint. The per-issue path ``docs/<basename>/<ISSUE-ID>.md`` keeps each
    branch's notes in its own file. The legacy single-file location is still
    accepted as a fallback so existing repos and in-flight branches keep
    working.

    Returns the resolved Path, or None if neither location exists.
    """
    per_issue = wt / "docs" / basename / f"{issue_id}.md"
    if per_issue.exists():
        return per_issue
    legacy = wt / "docs" / f"{basename}.md"
    if legacy.exists():
        return legacy
    return None


def verify_review_checkout(issue_id: str, **_) -> bool:
    """Worktree exists for the PR branch."""
    return verify_implement_worktree(issue_id)


def _review_subject_bound(wt: Path, issue_id: str, content: str) -> bool:
    """ISSUE-096: the ``## Review Subject`` block, required only if delegated.

    The requirement is CONDITIONAL on a ``review_delegated_to_*`` receipt for
    this issue **that could satisfy it** — one carrying all three of
    ``rc.SUBJECT_FIELDS`` — so neither a fully degraded review nor a legacy
    receipt is asked for counter-evidence it cannot produce. Until ISSUE-107
    the trigger fired on any receipt with a matching ``issue_id``, whatever its
    payload; the event type was already filtered by ``rc._read_receipts``, and
    an earlier revision of this docstring wrongly said it was not.

    Residual, disclosed rather than implied: satisfiable by SHAPE is not
    satisfiable by VALUE. Three well-formed but STALE field values arm this
    trigger and are then refused by ``record-subject`` — the same wedge through
    a different door, reachable when the head advances between step 3.1 and
    step 5.3. Both halves reuse ``review_context`` rather than re-spelling
    it: the heading detector there is fence-aware (a review note that quotes
    the heading is an illustration, never a record) and the receipt reader
    validates workspace-persisted state on read.
    """
    try:
        import review_context as rc
    except ImportError as exc:
        # Loud, not a skip (the `verify_gates` sibling degrades; this may not):
        # a gate that cannot load its own matcher has checked nothing.
        print(f"FAIL: cannot import review_context to check the {issue_id} "
              f"review-subject binding: {exc}")
        return False

    # The run id step 3.1 documents; an explicitly set one wins.
    if not os.environ.get(rc.RUN_ID_ENV, "").strip():
        os.environ[rc.RUN_ID_ENV] = f"review-{issue_id}"
    try:
        receipts = rc._read_receipts(wt)
    except rc.SubjectRefused as exc:
        if exc.reason in ("verification-unconfigured", "verification-missing"):
            return True  # no receipt can exist / none was written
        print(f"FAIL: the delegation receipt for {issue_id} exists but could not "
              f"be read (reason={exc.reason}): {exc.detail}")
        return False

    # ISSUE-107: the trigger is the SATISFIABLE set, consulted through the one
    # predicate `record-subject` itself uses. It used to be "any receipt whose
    # `issue_id` matches", so a legacy pre-ISSUE-096 receipt carrying none of
    # the three subject fields made this gate demand `record-subject` while
    # `record-subject` refused it at exit 2. Review step 5 forbids hand-editing
    # the notes, so the phase was wedged with no way forward.
    #
    # Corrected after the PR #167 review: an earlier revision of this comment
    # also said the trigger "did not even check `event_type`". It did — via
    # `_read_receipts`, which drops anything outside `DELEGATION_EVENTS` before
    # this code sees it. The missing field check was the whole defect.
    if not rc.satisfiable_delegations(receipts, issue_id):
        # A de-refusal that left no trace would turn the wedge into an
        # invisible weakening, so an unsatisfiable receipt is DISCLOSED. This
        # is the stated boundary the narrowing ships inside.
        legacy = rc.unsatisfiable_delegations(receipts, issue_id)
        if legacy:
            kinds = sorted({str(e.get("event_type")) for e in legacy})
            print(
                f"WARN: {len(legacy)} delegation receipt(s) for {issue_id} "
                f"({', '.join(kinds)}) carry none of "
                f"{', '.join(rc.SUBJECT_FIELDS)}, so `record-subject` cannot be "
                f"satisfied and the {rc.SUBJECT_HEADING!r} block is NOT required "
                f"here. The review is unverified rather than verified-clean "
                f"(ISSUE-107); re-run the delegation through step 3.1's emit "
                f"path to obtain a receipt that can carry counter-evidence. "
                f"Note the sibling case this does NOT cover: a receipt whose "
                f"three fields are well-formed but STALE arms the requirement "
                f"and is then refused by `record-subject`, which is the same "
                f"wedge through a different door — re-run `delegate` after any "
                f"commit that moves the head."
            )
        return True
    spans = rc._subject_blocks(content)
    if len(spans) != 1:
        print(f"FAIL: this run delegated a review of {issue_id} but its notes "
              f"carry {len(spans)} {rc.SUBJECT_HEADING!r} block(s), not 1 — run "
              f"`KIT_RUN_ID=review-{issue_id} python3 scripts/review_context.py "
              f"record-subject --pr <n> --issue {issue_id}` (review step 5.3) so "
              "'reviewed nothing' cannot render as 'reviewed and found nothing'")
        return False
    return True


def verify_review_review(issue_id: str, **_) -> bool:
    """review_notes.md has Code Review, Security Findings and Over-Engineering
    headers — plus the ISSUE-096 ``## Review Subject`` counter-evidence block
    when this run recorded a delegation receipt.

    Blind spot, disclosed rather than left to be discovered: the TRIGGER is the
    receipt, so if the runs directory cannot be read at all (no ``KIT_RUN_ID``,
    no ``<wt>/.claude/runs``) the requirement cannot fire and a delegated
    review that skipped the binding passes here. A receipt that exists and
    cannot be read is a loud FAIL, never a silent pass.
    """
    wt_path = _find_worktree_path(issue_id)
    if not wt_path:
        print(f"FAIL: no worktree found for {issue_id}")
        return False

    notes = _review_notes_path(Path(wt_path), "review_notes", issue_id)
    if notes is None:
        print(
            f"FAIL: docs/review_notes/{issue_id}.md "
            "(or legacy docs/review_notes.md) not found in worktree"
        )
        return False

    content = notes.read_text(encoding="utf-8")
    # Check for markdown headers (# or ##, etc.) containing the section name
    missing = []
    if not re.search(r"^#{1,6}\s+.*Code Review", content, re.MULTILINE):
        missing.append("Code Review")
    if not re.search(r"^#{1,6}\s+.*Security Findings", content, re.MULTILINE):
        missing.append("Security Findings")
    if not re.search(r"^#{1,6}\s+.*Over-Engineering", content, re.MULTILINE):
        missing.append("Over-Engineering")

    if missing:
        print(f"FAIL: review_notes.md missing header sections: {', '.join(missing)}")
        return False

    if not _review_subject_bound(Path(wt_path), issue_id, content):
        return False

    print("PASS: review_notes.md has required sections")
    return True


_UI_KEYWORDS = re.compile(
    r"\b(?:UI|screen|component|prototype|frontend|widget|layout)\b", re.IGNORECASE
)


def _is_ui_issue(issue_id: str) -> bool:
    """Determine if an issue involves UI/frontend work.

    Priority:
      1. Explicit ``UI: true`` / ``UI: false`` field (set by planner at kickoff)
      2. Keyword fallback — Track field and title scanning (backward-compat)
    """
    block = _find_issue_block(issue_id)
    if block is None:
        return False

    # 1) Explicit UI field — authoritative when present
    ui_field = _extract_field(block, "UI")
    if ui_field:
        return ui_field.lower() == "true"

    # 2) Fallback: keyword matching on Track and title
    track = _extract_field(block, "Track")
    if track and _UI_KEYWORDS.search(track):
        return True

    # Check title line (### ISSUE-NNN: <title>)
    title_match = re.match(r"^### [^:]+:\s*(.+)", block)
    if title_match and _UI_KEYWORDS.search(title_match.group(1)):
        return True

    return False


def verify_review_ui_review(issue_id: str, **_) -> bool:
    """ui_review_notes.md exists with State Coverage and Copy Compliance sections.

    Automatically passes for non-UI issues (no ui_review_notes.md expected).
    """
    if not _is_ui_issue(issue_id):
        print(f"PASS: {issue_id} is not a UI issue — ui-review checkpoint skipped")
        return True

    wt_path = _find_worktree_path(issue_id)
    if not wt_path:
        print(f"FAIL: no worktree found for {issue_id}")
        return False

    notes = _review_notes_path(Path(wt_path), "ui_review_notes", issue_id)
    if notes is None:
        print(
            f"FAIL: docs/ui_review_notes/{issue_id}.md "
            "(or legacy docs/ui_review_notes.md) not found in worktree"
        )
        return False

    content = notes.read_text(encoding="utf-8")
    missing = []
    if not re.search(r"^#{1,6}\s+.*State Coverage", content, re.MULTILINE):
        missing.append("State Coverage")
    if not re.search(r"^#{1,6}\s+.*Copy Compliance", content, re.MULTILINE):
        missing.append("Copy Compliance")

    # ISSUE-133 AC-4: when the issue cites design references, the notes must
    # carry a Reference conformance subsection. It was prose in two files with
    # nothing establishing it, so the subsection could be omitted entirely with
    # every gate green — and the one test behind it survived being inverted to
    # instruct the reviewer to TAKE a screenshot while keeping the
    # "no screenshot" phrase in a parenthetical.
    block = _find_issue_block(issue_id)
    if block is not None:
        references = re.search(r"^- References:\s*(.*)$", block, re.M)
        if references and _reference_paths_module().entries(
                references.group(1).strip()):
            if not re.search(r"^#{1,6}\s+.*Reference conformance", content,
                             re.MULTILINE | re.IGNORECASE):
                missing.append("Reference conformance")

    if missing:
        print(f"FAIL: ui_review_notes.md missing header sections: {', '.join(missing)}")
        return False

    print("PASS: ui_review_notes.md has required sections")
    return True


def verify_review_test_quality(issue_id: str, **_) -> bool:
    """Verify test quality: no hollow tests and coverage threshold met."""
    wt_path = _find_worktree_path(issue_id)
    if not wt_path:
        print(f"FAIL: no worktree found for {issue_id}")
        return False

    wt = Path(wt_path)

    # Find all test files in worktree
    test_files: list[str] = []
    tests_dir = wt / "tests"
    if tests_dir.is_dir():
        for f in tests_dir.rglob("*.py"):
            rel = str(f.relative_to(wt))
            if f.name.startswith("test_") or f.name.endswith("_test.py"):
                test_files.append(rel)

    # Also check for JS/TS test files
    for f in wt.rglob("*.test.*"):
        if "node_modules" not in str(f):
            test_files.append(str(f.relative_to(wt)))
    for f in wt.rglob("*.spec.*"):
        if "node_modules" not in str(f):
            test_files.append(str(f.relative_to(wt)))

    test_files = sorted(set(test_files))

    if not test_files:
        # No test files at all — this is a warning but not necessarily a failure
        # (some repos may not have tests yet)
        print("WARN: no test files found in worktree")
        print("PASS: test-quality check (no test files to validate)")
        return True

    # Check for hollow tests. This gate reads the whole worktree, so it does
    # not apply the empty-JS-test refusal (ISSUE-177): a placeholder main
    # passed must not fail an unrelated branch. The implement gates apply it
    # to the branch's own files.
    hollow = [f for f in test_files if not _has_real_tests(f, wt_path)]
    if hollow:
        print(f"FAIL: hollow test files found (no real assertions):")
        for f in hollow[:5]:
            print(f"  - {f}")
        return False

    print(f"PASS: {len(test_files)} test file(s) have real assertions")
    return True


def verify_review_visual_diff(issue_id: str, **_) -> bool:
    """Visual diff: compare Figma renders or prototype against implementation.

    FAILS when Figma data exists but Playwright can't be installed or
    no implementation HTML is found (required checks cannot be skipped).
    Only auto-passes when there is genuinely no Figma data to compare against.
    """
    wt_path = _find_worktree_path(issue_id)
    if not wt_path:
        print(f"FAIL: no worktree found for {issue_id}")
        return False

    result = _run(
        ["python3", str(Path(__file__).resolve().parent / "verify_visual_diff.py"),
         "--project-path", wt_path, "--threshold", "1"],
        timeout=120,
    )

    if result.returncode == 0:
        if result.stdout:
            for line in result.stdout.strip().splitlines():
                print(f"  {line}")
        return True

    if result.stdout:
        for line in result.stdout.strip().splitlines():
            print(f"  {line}")
    return False


def verify_review_computed_styles(issue_id: str, **_) -> bool:
    """Verify ACTUAL rendered computed styles match Figma tokens.

    Renders the implementation in Chromium, extracts computed CSS values
    from every visible element, and compares against Figma design_data.json.
    Catches CSS cascade/specificity/inheritance issues that static analysis misses.
    """
    wt_path = _find_worktree_path(issue_id)
    if not wt_path:
        print(f"FAIL: no worktree found for {issue_id}")
        return False

    wt = Path(wt_path)
    design_data = wt / "figma-export" / "design_data.json"
    if not design_data.exists():
        root = _repo_root()
        design_data = root / "figma-export" / "design_data.json"

    if not design_data.exists():
        figma_urls = _find_figma_urls(issue_id)
        if figma_urls:
            print(f"FAIL: {issue_id} has Figma URLs but design_data.json not found")
            return False
        print(f"PASS: {issue_id} has no Figma data — computed style check skipped")
        return True

    result = _run(
        ["python3", str(Path(__file__).resolve().parent / "verify_computed_styles.py"),
         "--project-path", wt_path],
        timeout=60,
    )

    if result.returncode == 0:
        if result.stdout:
            for line in result.stdout.strip().splitlines():
                print(f"  {line}")
        return True

    if result.stdout:
        for line in result.stdout.strip().splitlines():
            print(f"  {line}")
    print(f"FAIL: {issue_id} — rendered styles deviate from Figma tokens")
    return False


def verify_review_layout(issue_id: str, **_) -> bool:
    """Verify implementation layout matches Figma spatial arrangement.

    Checks container direction (row/column), sibling ordering, and
    spatial relationships. Auto-passes when no Figma data exists.
    """
    wt_path = _find_worktree_path(issue_id)
    if not wt_path:
        print(f"FAIL: no worktree found for {issue_id}")
        return False

    wt = Path(wt_path)
    design_data = wt / "figma-export" / "design_data.json"
    if not design_data.exists():
        root = _repo_root()
        design_data = root / "figma-export" / "design_data.json"

    if not design_data.exists():
        figma_urls = _find_figma_urls(issue_id)
        if figma_urls:
            print(f"FAIL: {issue_id} has Figma URLs but design_data.json not found")
            return False
        print(f"PASS: {issue_id} has no Figma data — layout check skipped")
        return True

    result = _run(
        ["python3", str(Path(__file__).resolve().parent / "verify_layout.py"),
         "--project-path", wt_path],
        timeout=30,
    )

    if result.returncode == 0:
        if result.stdout:
            for line in result.stdout.strip().splitlines():
                print(f"  {line}")
        return True

    if result.stdout:
        for line in result.stdout.strip().splitlines():
            print(f"  {line}")
    print(f"FAIL: {issue_id} — layout doesn't match Figma spatial arrangement")
    return False


def verify_review_structural_match(issue_id: str, **_) -> bool:
    """Verify Figma element structure is present in implementation.

    Checks that all visible Figma elements (buttons, inputs, icons, text)
    exist in the implementation with correct content.
    Auto-passes when no design_data.json exists.
    """
    wt_path = _find_worktree_path(issue_id)
    if not wt_path:
        print(f"FAIL: no worktree found for {issue_id}")
        return False

    wt = Path(wt_path)
    design_data = wt / "figma-export" / "design_data.json"
    if not design_data.exists():
        root = _repo_root()
        design_data = root / "figma-export" / "design_data.json"

    if not design_data.exists():
        figma_urls = _find_figma_urls(issue_id)
        if figma_urls:
            print(f"FAIL: {issue_id} has Figma URLs but design_data.json not found")
            return False
        print(f"PASS: {issue_id} has no Figma data — structural match skipped")
        return True

    result = _run(
        ["python3", str(Path(__file__).resolve().parent / "verify_structural_match.py"),
         "--project-path", wt_path],
        timeout=30,
    )

    if result.returncode == 0:
        if result.stdout:
            for line in result.stdout.strip().splitlines():
                print(f"  {line}")
        return True

    if result.stdout:
        for line in result.stdout.strip().splitlines():
            print(f"  {line}")
    print(f"FAIL: {issue_id} — implementation is missing Figma elements")
    return False


def verify_review_figma_compliance(issue_id: str, **_) -> bool:
    """Verify implementation matches Figma design tokens.

    Auto-passes when no figma-export/design_data.json exists (non-Figma issues).
    Fails if hardcoded colors, fonts, or spacings deviate from Figma tokens.
    """
    wt_path = _find_worktree_path(issue_id)
    if not wt_path:
        print(f"FAIL: no worktree found for {issue_id}")
        return False

    wt = Path(wt_path)
    design_data = wt / "figma-export" / "design_data.json"

    # Also check main repo root for design data
    if not design_data.exists():
        root = _repo_root()
        design_data = root / "figma-export" / "design_data.json"

    if not design_data.exists():
        # Check if the issue has Figma URLs — if so, design_data.json SHOULD exist
        figma_urls = _find_figma_urls(issue_id)
        if figma_urls:
            print(f"FAIL: {issue_id} has Figma URLs but figma-export/design_data.json not found")
            print(f"  Run figma_fetch.py first: python3 scripts/figma_fetch.py {' '.join(figma_urls)}")
            return False
        print(f"PASS: {issue_id} has no Figma data — compliance check skipped")
        return True

    # Run the compliance script
    result = _run(
        ["python3", str(Path(__file__).resolve().parent / "verify_figma_compliance.py"),
         "--project-path", wt_path],
        timeout=30,
    )

    if result.returncode == 0:
        print(f"PASS: {issue_id} — implementation matches Figma design tokens")
        return True

    # Print compliance output for the agent to see
    if result.stdout:
        for line in result.stdout.strip().splitlines():
            print(f"  {line}")

    print(f"FAIL: {issue_id} — implementation deviates from Figma design")
    print(f"  Fix the violations above, then re-run this checkpoint.")
    return False


def verify_review_debt(issue_id: str, **_) -> bool:
    """Harvest KIT-DEBT markers — NON-BLOCKING advisory.

    Always returns True (a debt ledger is informational, not a gate). Surfaces
    markers missing an upgrade `trigger=` as silent-rot warnings the reviewer
    should record in review notes. Scans the worktree if one exists, else the
    main repo root.
    """
    wt_path = _find_worktree_path(issue_id)
    scan_path = wt_path or str(_repo_root())

    result = _run(
        ["python3", str(Path(__file__).resolve().parent / "debt_harvest.py"),
         "--path", scan_path],
        timeout=30,
    )
    if result.stdout:
        for line in result.stdout.strip().splitlines():
            print(f"  {line}")
    if result.returncode != 0:
        # Only a usage error (bad path) — non-blocking by design.
        print("WARN: debt_harvest.py could not run — skipping debt ledger (non-blocking)")
    print("PASS: debt ledger harvested (advisory — no-trigger markers are silent-rot risks)")
    return True


def verify_review_test(issue_id: str, **_) -> bool:
    """pytest exits 0 (inside worktree)."""
    return verify_implement_test(issue_id)


def verify_review_push(issue_id: str, **_) -> bool:
    """Review commits pushed to remote."""
    return verify_implement_push(issue_id)


# ── Ship skill verifiers ─────────────────────────────────────────────


def verify_ship_checks(issue_id: str, pr: str | None = None, **_) -> bool:
    """`gh pr checks` passes with at least one check present.

    Waits up to 60 seconds for CI checks to appear (race condition:
    CI may not have started yet when this runs immediately after PR creation).
    """
    pr_num = _extract_pr_number(issue_id, pr=pr)
    if pr_num is None:
        return False

    # Wait up to 60s for all checks to go green (CI may not have started yet
    # right after PR creation). Break early once `gh pr checks` exits 0.
    max_wait = 60
    waited = 0
    result = _run_with_retry(["gh", "pr", "checks", pr_num])
    while waited < max_wait:
        result = _run_with_retry(["gh", "pr", "checks", pr_num])
        if result.returncode == 0:
            break
        if waited == 0:
            print(f"  Waiting for CI checks on PR #{pr_num}...", flush=True)
        time.sleep(5)
        waited += 5

    # Parse the check rows regardless of exit code: `gh pr checks` still writes
    # one row per check to stdout when checks are failing/pending. An empty
    # stdout means there are NO checks registered at all.
    lines = [line for line in (result.stdout or "").splitlines() if line.strip()]

    if not lines:
        # No checks registered on the PR. Legitimate for deploy-only repos
        # (workflows all `on: workflow_dispatch`, so no PR-triggered CI). Treat
        # as a non-blocking SKIP rather than a false failure — but warn loudly
        # so a repo that *should* have CI but silently lost it doesn't pass
        # unnoticed. (Failing checks DO produce rows, so they still FAIL below.)
        print(
            f"SKIP: PR #{pr_num} has no CI checks registered after {max_wait}s "
            "(deploy-only repo or no PR-triggered CI). Treating as PASS — "
            "verify CI coverage manually if this repo is expected to run checks."
        )
        return True

    if result.returncode != 0:
        print(f"FAIL: gh pr checks failed for PR #{pr_num}")
        if result.stdout:
            print(result.stdout[-300:])
        return False

    print("PASS: PR checks are green")
    return True



def verify_ship_merge(issue_id: str, pr: str | None = None, **_) -> bool:
    """PR is in merged state, and is the issue's own.

    A PR number proves nothing about whose PR it is: the Board `PR:` field
    is written by hand or by a model, and any merged PR of the repository
    satisfied this gate for any issue that carried its number (ISSUE-077).
    The PR's branch arrives in the same `gh` call. It must name the issue
    (`issue/ISSUE-007-…`) or be the Board's `Branch:` — the rule and the
    measurement behind it are `sprint_queue.pr_is_issues_own`. A row with no
    `Branch:` whose PR is from a branch that does not name it (a `fix/…`
    branch shipped by hand) has nothing to be compared with: the gate
    answers as it did before, and says the PR was not checked.
    """
    from sprint_queue import pr_is_another_issues, pr_is_issues_own

    pr_num = _extract_pr_number(issue_id, pr=pr)
    if pr_num is None:
        return False

    result = _run_with_retry(
        ["gh", "pr", "view", pr_num, "--json", "state,headRefName"])
    if result.returncode != 0:
        print("FAIL: gh pr view failed")
        return False

    try:
        data = json.loads(result.stdout)
    except (ValueError, TypeError):
        data = None
    if not isinstance(data, dict):
        print("FAIL: gh pr view did not return a JSON object")
        return False

    state = str(data.get("state") or "")
    if state != "MERGED":
        print(f"FAIL: PR #{pr_num} state is '{state}', expected 'MERGED'")
        return False

    branch = _extract_field(_find_issue_block(issue_id) or "", "Branch").strip()
    head = data.get("headRefName")
    if pr_is_issues_own(head, issue_id, branch):
        print(f"PASS: PR #{pr_num} is merged (from {head})")
        return True
    if not branch and pr_is_another_issues(head, issue_id):
        print(f"FAIL: PR #{pr_num} is merged, but from branch {repr(head)[:120]}, "
              f"which names another issue — not {issue_id}'s PR")
        return False
    if not branch:
        print(f"PASS: PR #{pr_num} is merged")
        print(f"  NOTE: its branch {repr(head)[:120]} does not name {issue_id}, "
              "and the issue records no `Branch:` in issues.md, so this PR was "
              "not checked against the issue.")
        return True
    print(f"FAIL: PR #{pr_num} is merged, but from branch {repr(head)[:120]}; "
          f"{issue_id}'s `Branch:` is {repr(branch)[:120]} — not this issue's PR")
    print("  The issue's `PR:` and `Branch:` fields in issues.md disagree.")
    return False


def _read_text_or_empty(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def verify_ship_smoke(issue_id: str, **_) -> bool:
    """Post-merge smoke test: run tests on the default branch to verify no regression."""
    # Verify we're on the default branch
    result = _run(["git", "branch", "--show-current"])
    if result.returncode != 0:
        print("FAIL: cannot determine current branch")
        return False

    current = result.stdout.strip()
    default = _default_branch()
    if current != default:
        print(f"FAIL: expected to be on '{default}' but on '{current}'")
        print(f"  Run: git checkout {default} && git pull")
        return False

    # Run tests on the default branch
    root = _repo_root()
    # ISSUE-170: the unit gate's own decision (`python_test_signal`), not a
    # copy, plus `setup.py`, which this site has always counted (the gate
    # does not). When `setup.py` is the ONLY Python signal and a JS suite is
    # present, a pytest that collects nothing (exit 5) means there is no
    # Python suite — the JS suite still runs below and decides; any other
    # pytest outcome is the verdict it was in 0.13.2.
    has_js = (root / "package.json").exists()
    try:
        from verify_gates import python_test_signal
    except ImportError:  # as the sibling sites: fall back, never crash
        print("WARN: verify_gates.py not importable — runners chosen with "
              "0.13.1's rule")

        def python_test_signal(p: Path) -> bool:
            return (p / "pyproject.toml").exists() or (p / "tests").is_dir()
    python_signal = python_test_signal(root)
    has_python = python_signal or (root / "setup.py").exists()
    # A pytest config makes an empty run a BROKEN suite (a typo'd
    # `testpaths`), so it is not "no Python suite" (PR #209 review).
    # `tox.ini` and `setup.cfg` only when they carry pytest's own section,
    # as pytest itself reads them (a tox-only `tox.ini` is packaging).
    pytest_config = _has_pytest_config(root)
    setup_py_only_beside_js = has_js and not python_signal and not pytest_config

    ok = True
    timeout = _test_timeout()
    # Initialised explicitly rather than relying on the laziness of a
    # conditional expression further down: the same shape cost an
    # UnboundLocalError in `verify_implement_test` an hour ago, and "it happens
    # not to be evaluated" is not a property a reader should have to derive.
    smoke_interp = ""

    if has_python:
        # ISSUE-126. REFUSAL DECISION for this site, stated because the cost
        # differs from the implement gates: refuse, but the refusal does NOT
        # block legitimate work the way an implement-phase one would — the
        # merge has already landed, so nothing is being held up. What it
        # prevents is a post-merge "smoke passed on main" claim produced by an
        # interpreter the project never declared, which is the exact shape
        # `docs/sprint_state.md` records an orchestrator having to override.
        smoke_argv, smoke_interp, smoke_refusal = _pytest_prefix(
            root, gate="ship/smoke")
        if smoke_refusal:
            print(f"FAIL: {smoke_refusal}")
            _print_interpreter(smoke_interp)
            print("  The merge has already landed; this refusal holds up no "
                  "work. Fix the environment and re-run the smoke phase.")
            return False
        result = _run([*smoke_argv, "-m", "pytest", "-q", "--tb=short"], cwd=str(root), timeout=timeout)
        if result.returncode == 5 and setup_py_only_beside_js:
            print("  note: pytest collected no tests (setup.py is the only "
                  "Python signal); the JS suite below decides the smoke")
        elif result.returncode != 0:
            print(f"FAIL: post-merge smoke test failed on {default}")
            _print_interpreter(smoke_interp)
            if result.stdout:
                print(result.stdout[-500:])
            print("  Consider reverting: git revert -m 1 <merge_commit>")
            ok = False

    if has_js:
        watch_refusal = _npm_watch_mode_refusal(root)
        if watch_refusal is not None:
            print(f"FAIL: {watch_refusal}")
            ok = False
        else:
            result = _npm_test_for_a_verdict(root, str(root), timeout)
            if result.returncode != 0:
                print(f"FAIL: npm test failed on {default}")
                if result.stdout:
                    print(result.stdout[-500:])
                ok = False

    # Run verify_gates as blocking (gate failures block ship)
    if ok:
        ok = ok and _run_verify_gates(str(root), blocking=True)

    if ok:
        _print_interpreter(smoke_interp)
        print(f"PASS: post-merge smoke test passed on {default}")
    return ok


def verify_ship_cleanup(issue_id: str, **_) -> bool:
    """Worktree has been removed."""
    result = _run(["git", "worktree", "list", "--porcelain"])
    if result.returncode != 0:
        print("FAIL: git worktree list failed")
        return False

    slug = issue_id.lower()
    wt_pattern = re.compile(
        rf"{re.escape(slug)}{_SLUG_BOUNDARY}", re.IGNORECASE
    )
    for line in result.stdout.splitlines():
        if line.startswith("worktree ") and wt_pattern.search(line):
            print(f"FAIL: worktree for {issue_id} still exists")
            return False

    print(f"PASS: worktree cleaned up for {issue_id}")
    return True


# ── Generic verifiers (reused by debug/refactor/devops/migrate) ──────


def verify_generic_worktree(issue_id: str, **_) -> bool:
    """Worktree exists for the given slug."""
    return verify_implement_worktree(issue_id)


def verify_generic_test(issue_id: str, **_) -> bool:
    """pytest exits 0 (inside worktree)."""
    return verify_implement_test(issue_id)


def verify_generic_push(issue_id: str, **_) -> bool:
    """Remote branch exists for the given slug."""
    return verify_implement_push(issue_id)


def verify_generic_validate(issue_id: str, **_) -> bool:
    """Worktree has file changes (committed or uncommitted)."""
    wt_path = _find_worktree_path(issue_id)
    if not wt_path:
        print(f"FAIL: no worktree found for {issue_id}")
        return False

    # Check for any changed files
    diff_staged = _run(["git", "diff", "--name-only", "--cached"], cwd=wt_path)
    diff_unstaged = _run(["git", "diff", "--name-only"], cwd=wt_path)
    untracked = _run(
        ["git", "ls-files", "--others", "--exclude-standard"], cwd=wt_path
    )

    all_files: set[str] = set()
    for r in (diff_staged, diff_unstaged, untracked):
        if r.returncode == 0 and r.stdout.strip():
            all_files.update(r.stdout.strip().splitlines())

    if not all_files:
        print("FAIL: no file changes found in worktree")
        return False

    print(f"PASS: {len(all_files)} file(s) changed in worktree")
    return True


# ── Orchestration-doc helpers (ISSUE-057) ───────────────────────────
#
# Presence-level verification for kickoff / scan / uiux-family phases.
# These mirror what the skills' prose CHECKPOINT blocks assert (artifact
# existence + required-section presence) — depth checks (section quality,
# cross-document consistency) stay model-side by design (SPEC-057).


def _require_doc_terms(root: Path, rel: str, terms: tuple[str, ...]) -> bool:
    """File exists under root and contains each required term (case-insensitive).

    Prints a FAIL line naming the missing file or the missing term(s).
    Term matching is deliberately substring-based, not heading-anchored:
    subagent output formats are not pinned, and the prose checkpoints these
    mirror only assert that the sections are "contained".
    """
    path = root / rel
    if not path.exists():
        print(f"FAIL: {rel} not found")
        return False
    content = path.read_text(encoding="utf-8", errors="replace").lower()
    missing = [t for t in terms if t.lower() not in content]
    if missing:
        print(f"FAIL: {rel} missing required section(s): {', '.join(missing)}")
        return False
    return True


# ── kickoff verifiers (ISSUE-057) ────────────────────────────────────


_PRD_DIGEST_SECTIONS = (
    "Goals", "Target User", "Must-have Features", "Key NFRs", "Scope Boundaries",
)


def verify_orch_prd_digest(issue_id: str, **_) -> bool:
    """kickoff/scan Phase 1.5: prd_digest.md exists with all required sections."""
    if not _require_doc_terms(_repo_root(), "docs/prd_digest.md", _PRD_DIGEST_SECTIONS):
        return False
    print("PASS: docs/prd_digest.md exists with all required sections")
    return True


def verify_kickoff_requirements(issue_id: str, **_) -> bool:
    """kickoff Step 1: requirements.md with Goals, User Stories, NFRs."""
    if not _require_doc_terms(
        _repo_root(), "docs/requirements.md", ("Goals", "User Stories", "NFR")
    ):
        return False
    print("PASS: docs/requirements.md exists with Goals, User Stories, NFRs")
    return True


def verify_kickoff_ux_architecture(issue_id: str, **_) -> bool:
    """kickoff Steps 2&3: ux_spec.md (flows + screens) and architecture.md (stack + modules)."""
    root = _repo_root()
    ok = _require_doc_terms(root, "docs/ux_spec.md", ("Flow", "Screen"))
    ok = _require_doc_terms(root, "docs/architecture.md", ("Tech Stack", "Module")) and ok
    if ok:
        print("PASS: docs/ux_spec.md and docs/architecture.md exist with required sections")
    return ok


def verify_kickoff_data_model(issue_id: str, **_) -> bool:
    """kickoff Step 4: data_model.md exists with a Schema section."""
    if not _require_doc_terms(_repo_root(), "docs/data_model.md", ("Schema",)):
        return False
    print("PASS: docs/data_model.md exists with a Schema section")
    return True


def _issues_md_ok(root: Path, *, require_evidence: bool) -> bool:
    """issues.md has >=1 ``### ISSUE-`` block with the expected fields."""
    path = root / "issues.md"
    if not path.exists():
        print("FAIL: issues.md not found")
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    if not re.search(r"^### ISSUE-\d+", text, re.MULTILINE):
        print("FAIL: issues.md contains no `### ISSUE-` blocks")
        return False
    if require_evidence:
        if not re.search(r"Evidence:", text):
            print("FAIL: issues.md has ISSUE blocks but no Evidence: field (scan contract)")
            return False
        return True
    if not re.search(r"^- Priority:", text, re.MULTILINE):
        print("FAIL: issues.md ISSUE blocks missing metadata fields (no `- Priority:` found)")
        return False
    if not re.search(r"\bAC\b|Acceptance Criteria", text):
        print("FAIL: issues.md ISSUE blocks missing AC (no `AC` / `Acceptance Criteria` found)")
        return False
    return True


def verify_kickoff_planning(issue_id: str, **_) -> bool:
    """kickoff Steps 5&6: issues.md (>=1 issue with AC + metadata) and test_plan.md."""
    root = _repo_root()
    ok = _issues_md_ok(root, require_evidence=False)
    ok = _require_doc_terms(
        root, "docs/test_plan.md", ("Strategy", "Critical Flows")
    ) and ok
    if ok:
        print("PASS: issues.md and docs/test_plan.md exist with required content")
    return ok


# ── scan verifiers (ISSUE-057) ───────────────────────────────────────


def verify_scan_requirements(issue_id: str, **_) -> bool:
    """scan Step 1: requirements.md with Goals, Functional Requirements, NFRs."""
    if not _require_doc_terms(
        _repo_root(), "docs/requirements.md", ("Goals", "Functional Requirements", "NFR")
    ):
        return False
    print("PASS: docs/requirements.md exists with Goals, Functional Requirements, NFRs")
    return True


def verify_scan_architecture(issue_id: str, **_) -> bool:
    """scan Steps 2&3: architecture.md with Tech Stack and Modules sections."""
    if not _require_doc_terms(
        _repo_root(), "docs/architecture.md", ("Tech Stack", "Module")
    ):
        return False
    print("PASS: docs/architecture.md exists with Tech Stack and Modules")
    return True


# Database-usage indicators for scan's conditional data-model phase.
# Deliberately a cheap, deterministic heuristic: dependency manifests and
# migration/schema artifacts. A DB used through an undetected driver yields
# SKIP instead of FAIL — the skip line names the heuristic so the gap is
# visible in logs (SPEC-057 trade-off).
_DB_INDICATOR_DIRS = ("migrations", "alembic", "prisma")
_DB_INDICATOR_FILES = ("alembic.ini", "schema.prisma", "prisma/schema.prisma")
_DB_MANIFESTS = ("pyproject.toml", "requirements.txt", "package.json")
_DB_DEPENDENCY_PATTERN = re.compile(
    r"sqlalchemy|alembic|psycopg|sqlmodel|peewee|tortoise|asyncpg|aiosqlite"
    r"|pymongo|django|prisma|typeorm|sequelize|mongoose|knex|drizzle"
    r"|better-sqlite3|mysql2?\b",
    re.IGNORECASE,
)


def _scan_detects_db(root: Path) -> bool:
    """Detect database usage from manifests and migration/schema artifacts."""
    for d in _DB_INDICATOR_DIRS:
        if (root / d).is_dir():
            return True
    for f in _DB_INDICATOR_FILES:
        if (root / f).exists():
            return True
    for m in _DB_MANIFESTS:
        path = root / m
        if path.exists():
            try:
                if _DB_DEPENDENCY_PATTERN.search(path.read_text(encoding="utf-8", errors="replace")):
                    return True
            except OSError:
                continue
    return False


def verify_scan_data_model(issue_id: str, **_) -> bool:
    """scan Step 4 (conditional): data_model.md required only when DB detected.

    - data_model.md present  → verify it has a Schema section.
    - absent + DB indicators → FAIL naming the missing doc.
    - absent + no indicators → SKIP (exit 0), matching the skill's conditional
      contract ("if no database detected, skip this agent silently").
    """
    root = _repo_root()
    dm = root / "docs" / "data_model.md"
    if dm.exists():
        if not _require_doc_terms(root, "docs/data_model.md", ("Schema",)):
            return False
        print("PASS: docs/data_model.md exists with a Schema section")
        return True
    if _scan_detects_db(root):
        print("FAIL: database usage detected (manifest/migration indicators) but docs/data_model.md not found")
        print("  Run the data-modeler agent in evidence mode to generate it.")
        return False
    print("SKIP: no database usage detected (manifest/migration heuristic) — data-model checkpoint skipped")
    return True


def verify_scan_test_plan(issue_id: str, **_) -> bool:
    """scan Step 5: test_plan.md with Current State Assessment and Risk Matrix."""
    if not _require_doc_terms(
        _repo_root(), "docs/test_plan.md", ("Current State Assessment", "Risk Matrix")
    ):
        return False
    print("PASS: docs/test_plan.md exists with Current State Assessment and Risk Matrix")
    return True


def verify_scan_issues(issue_id: str, **_) -> bool:
    """scan Step 6: issues.md with >=1 ISSUE entry carrying an Evidence field."""
    if not _issues_md_ok(_repo_root(), require_evidence=True):
        return False
    print("PASS: issues.md exists with ISSUE entries carrying Evidence fields")
    return True


# ── uiux / mobile-uiux / desktop-uiux verifiers ──────────────────────


def verify_uiux_context(issue_id: str, **_) -> bool:
    """Verify Phase 1 context: ux_spec.md exists."""
    root = _repo_root()
    ux_spec = root / "docs" / "ux_spec.md"
    if not ux_spec.exists():
        print(f"FAIL: docs/ux_spec.md not found — run /kickoff first")
        return False
    print("OK: ux_spec.md exists")
    return True


def verify_uiux_philosophy(issue_id: str, **_) -> bool:
    """Verify Phase 2: design_philosophy.md mirrors the fragment checkpoint.

    Presence-level mirror of the shared {{DESIGN_PHILOSOPHY_CHECKPOINT}}
    fragment (ISSUE-057): (a) a Signature Move section, (b) a Reference
    Anchors section OR an explicit "Reference Anchors skipped" line, and
    (c) a ``literal_quote:`` field when Reference Anchors is present.
    Depth (numeric specificity, 2–3 cue count, image citations) stays
    model-side; the ISSUE-056 sweeps were wired into the skill prose in
    ISSUE-060 (the web skill's Phase 5.5 calls verify_design_sweeps.py
    directly — not a checkpoint phase, because the signature-move sweep
    needs a per-run --class value this invocation cannot carry).
    """
    root = _repo_root()
    phil = root / "docs" / "design_philosophy.md"
    if not phil.exists():
        print("FAIL: docs/design_philosophy.md not found")
        return False
    content = phil.read_text(encoding="utf-8", errors="replace")
    if not re.search(r"signature move", content, re.IGNORECASE):
        print("FAIL: design_philosophy.md missing Signature Move")
        return False
    if re.search(r"reference anchors?\s+skipped", content, re.IGNORECASE):
        print("OK: design_philosophy.md has Signature Move; Reference Anchors explicitly skipped")
        return True
    if not re.search(r"reference anchors", content, re.IGNORECASE):
        print(
            "FAIL: design_philosophy.md missing Reference Anchors section "
            "(or an explicit 'Reference Anchors skipped' line)"
        )
        return False
    if "literal_quote:" not in content:
        print("FAIL: design_philosophy.md Reference Anchors present but literal_quote: field missing")
        return False
    print("OK: design_philosophy.md has Signature Move, Reference Anchors, literal_quote")
    return True


def _verify_design_system_docs(system_doc: str, other_docs: tuple[str, ...], label: str) -> bool:
    """System-phase artifact check with the extend-mode alternate.

    The uiux-family extend mode (SPEC-054, "write alongside") may legitimately
    produce ``<system_doc base>.extracted.md`` instead of the canonical system
    doc — either satisfies the artifact requirement.
    """
    root = _repo_root()
    ok = True
    extracted = system_doc.replace(".md", ".extracted.md")
    if not (root / "docs" / system_doc).exists() and not (root / "docs" / extracted).exists():
        print(f"FAIL: docs/{system_doc} not found (extend-mode alternate docs/{extracted} also absent)")
        ok = False
    for name in other_docs:
        if not (root / "docs" / name).exists():
            print(f"FAIL: docs/{name} not found")
            ok = False
    if ok:
        print(f"OK: all {label} design docs exist")
    return ok


def verify_uiux_system(issue_id: str, **_) -> bool:
    """Verify Phase 4 (web): all design docs exist."""
    return _verify_design_system_docs(
        "design_system.md",
        ("wireframes.md", "interactions.md", "copy_guide.md"),
        "web",
    )


def verify_mobile_uiux_system(issue_id: str, **_) -> bool:
    """Verify Phase 4 (mobile): all mobile design docs exist."""
    return _verify_design_system_docs(
        "design_system_mobile.md",
        ("wireframes_mobile.md", "interactions_mobile.md", "copy_guide.md"),
        "mobile",
    )


def verify_desktop_uiux_system(issue_id: str, **_) -> bool:
    """Verify Phase 4 (desktop): all desktop design docs exist."""
    return _verify_design_system_docs(
        "design_system_desktop.md",
        ("wireframes_desktop.md", "interactions_desktop.md", "copy_guide.md"),
        "desktop",
    )


# ── Registry ─────────────────────────────────────────────────────────

VERIFIERS = {
    ("implement", "prd-refs"): verify_implement_prd_refs,
    ("implement", "references"): verify_implement_references,
    ("implement", "test-plan"): verify_implement_test_plan,
    ("implement", "figma"): verify_implement_figma,
    ("implement", "issue"): verify_implement_issue,
    ("implement", "worktree"): verify_implement_worktree,
    ("implement", "code"): verify_implement_code,
    ("implement", "tests-written"): verify_implement_tests_written,
    ("implement", "red"): verify_implement_red,
    ("implement", "test"): verify_implement_test,
    ("implement", "push"): verify_implement_push,
    ("implement", "pr"): verify_implement_pr,
    ("implement", "registry"): verify_implement_registry,
    ("review", "checkout"): verify_review_checkout,
    ("review", "review"): verify_review_review,
    ("review", "ui-review"): verify_review_ui_review,
    ("review", "figma-compliance"): verify_review_figma_compliance,
    ("review", "computed-styles"): verify_review_computed_styles,
    ("review", "visual-diff"): verify_review_visual_diff,
    ("review", "structural-match"): verify_review_structural_match,
    ("review", "layout"): verify_review_layout,
    ("review", "test-quality"): verify_review_test_quality,
    ("review", "debt"): verify_review_debt,
    ("review", "test"): verify_review_test,
    ("review", "push"): verify_review_push,
    ("ship", "checks"): verify_ship_checks,
    ("ship", "merge"): verify_ship_merge,
    ("ship", "smoke"): verify_ship_smoke,
    ("ship", "cleanup"): verify_ship_cleanup,
    ("ship", "registry"): verify_ship_registry,
    ("diagnose", "worktree"): verify_generic_worktree,
    ("diagnose", "test"): verify_generic_test,
    ("diagnose", "push"): verify_generic_push,
    ("refactor", "worktree"): verify_generic_worktree,
    ("refactor", "test"): verify_generic_test,
    ("refactor", "push"): verify_generic_push,
    ("devops", "worktree"): verify_generic_worktree,
    ("devops", "validate"): verify_generic_validate,
    ("devops", "push"): verify_generic_push,
    ("migrate", "worktree"): verify_generic_worktree,
    ("migrate", "test"): verify_generic_test,
    ("migrate", "push"): verify_generic_push,
    ("testgen", "worktree"): verify_generic_worktree,
    ("testgen", "test"): verify_generic_test,
    ("testgen", "push"): verify_generic_push,
    ("kickoff", "prd-digest"): verify_orch_prd_digest,
    ("kickoff", "requirements"): verify_kickoff_requirements,
    ("kickoff", "ux-architecture"): verify_kickoff_ux_architecture,
    ("kickoff", "data-model"): verify_kickoff_data_model,
    ("kickoff", "planning"): verify_kickoff_planning,
    ("scan", "prd-digest"): verify_orch_prd_digest,
    ("scan", "requirements"): verify_scan_requirements,
    ("scan", "architecture"): verify_scan_architecture,
    ("scan", "data-model"): verify_scan_data_model,
    ("scan", "test-plan"): verify_scan_test_plan,
    ("scan", "issues"): verify_scan_issues,
    ("uiux", "context"): verify_uiux_context,
    ("uiux", "philosophy"): verify_uiux_philosophy,
    ("uiux", "system"): verify_uiux_system,
    ("mobile-uiux", "context"): verify_uiux_context,
    ("mobile-uiux", "philosophy"): verify_uiux_philosophy,
    ("mobile-uiux", "system"): verify_mobile_uiux_system,
    ("desktop-uiux", "context"): verify_uiux_context,
    ("desktop-uiux", "philosophy"): verify_uiux_philosophy,
    ("desktop-uiux", "system"): verify_desktop_uiux_system,
}


# ── Advisory tier (ISSUE-031) ────────────────────────────────────────
#
# Existence-style checkpoints verify steps modern models perform reliably
# (an issue field is populated, a worktree exists, code changed, a status was
# set). Hard-STOPping on them forbids autonomous recovery: one false negative
# halts the pipeline instead of letting the model fix and continue. These
# phases now REPORT failures (ADVISORY line) and exit 0.
#
# Behavior gates — things a model cannot self-certify (tests actually ran,
# TDD red observed, hollow-test detection, the Figma computed-style suite) —
# stay blocking. The debt phase already follows the advisory pattern
# internally (always exits 0). This set is enumerated by a contract test in
# tests/test_verify_checkpoint_contract.py — changing a phase's tier without
# updating the test is a build failure, so no gate can be demoted silently.
ADVISORY_PHASES = {
    ("implement", "issue"),
    ("implement", "worktree"),
    ("implement", "code"),
    ("implement", "push"),
    ("implement", "pr"),
    ("implement", "registry"),
    ("review", "checkout"),
    ("review", "push"),
    ("diagnose", "worktree"),
    ("diagnose", "push"),
    ("refactor", "worktree"),
    ("refactor", "push"),
    ("devops", "worktree"),
    ("devops", "push"),
    ("migrate", "worktree"),
    ("migrate", "push"),
    ("testgen", "worktree"),
    ("testgen", "push"),
}

# Skills whose phases run without an issue context (ISSUE-057): their
# verifiers ignore issue_id entirely. Every other skill is issue-scoped and
# must keep the pre-ISSUE-057 contract that omitting --issue is a loud
# usage error — otherwise the "-" sentinel reaches issue-scoped verifiers
# and flips blocking gates to confusing fail-open behavior (e.g.
# implement/figma auto-passes, generic test runs in the wrong directory).
ISSUELESS_SKILLS = {"kickoff", "scan", "uiux", "mobile-uiux", "desktop-uiux"}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Verify skill phase checkpoint")
    parser.add_argument("--skill", required=True, choices=["implement", "review", "ship", "diagnose", "refactor", "devops", "migrate", "testgen", "kickoff", "scan", "uiux", "mobile-uiux", "desktop-uiux"])
    parser.add_argument("--phase", required=True)
    parser.add_argument(
        "--issue",
        default="-",
        help="Issue ID (e.g. ISSUE-001). Optional for orchestration/design "
        "skills (kickoff/scan/uiux family) whose phases have no issue context.",
    )
    parser.add_argument(
        "--pr",
        default=None,
        help="The PR this run is shipping (ISSUE-199). Required when the "
        "issue's `PR:` field names more than one PR; must be one of them.",
    )

    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2

    if args.issue == "-" and args.skill not in ISSUELESS_SKILLS:
        print(
            f"ERROR: --issue is required for skill '{args.skill}' "
            "(only kickoff/scan/uiux-family phases run without an issue)",
            file=sys.stderr,
        )
        return 2

    key = (args.skill, args.phase)
    if key not in VERIFIERS:
        print(f"ERROR: unknown phase '{args.phase}' for skill '{args.skill}'", file=sys.stderr)
        print(f"Valid phases: {[p for s, p in VERIFIERS if s == args.skill]}", file=sys.stderr)
        return 2

    ok = VERIFIERS[key](args.issue, **({"pr": args.pr} if args.pr else {}))
    if not ok and key in ADVISORY_PHASES:
        print(
            f"ADVISORY: checkpoint {args.skill}/{args.phase} FAILED (see above) — "
            "not blocking: report the gap, self-correct, then continue (ISSUE-031)."
        )
        return 0
    return 0 if ok else 1


def _tolerant_output() -> None:
    """A verdict must be printable whatever stdout's encoding is. Changed
    files now arrive with their real non-ASCII names (ISSUE-121), and a
    gate that names one on a latin-1 stdout died with UnicodeEncodeError
    instead of answering."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass


if __name__ == "__main__":
    _tolerant_output()
    raise SystemExit(main())
