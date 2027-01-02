#!/usr/bin/env python3
"""Validate issues.md for structural quality.

Checks each issue for (References included since ISSUE-133):
- Estimate ∈ {0.5d, 1d, 1.5d}
- AC ≥ 2 items
- PRD-Ref not empty
- Depends-On not empty ("none" is valid)
- No duplicate ISSUE numbers
- AC uses Given/When/Then format
- Depends-On references exist (no dangling references)
- No circular dependencies (DAG validation)
- Dependency chain depth ≤ 3 (warning if exceeded)
- A process AC (a gate command expected to pass) names its command in backticks (warning)
- A section-style `PRD-Ref` (`<file>.md#<anchor>`) resolves to exactly one
  heading — an ERROR, because the cited section is quoted to a developer as
  authoritative and a ref that cannot be quoted has nothing to offer in its
  place.
- With `--board-parity`: every issue is on the Board once (error), and a
  finished issue (`done`, `drop`) has its Board box ticked while an
  unfinished one does not (warning, ISSUE-197).

Which checks are errors and which are warnings is decided per check in
`docs/specs/SPEC-138.md`, with the count each one produced on this repository
and on 18 other rosters. `CHECK_CLASSES` below is that table.

Exit codes:

* **0** — no ERROR. Warnings may still have been printed; they are advisory.
* **1** — at least one ERROR.
* **2** — the script could not run (no argument, unreadable file).

`.github/workflows/ci.yml` runs this script with no `|| true`, so its exit code
gates the job; `tests/test_validate_issues.py` runs that step's own command.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

#: Every check, its class, and why (SPEC-138). A check changes class by moving
#: between `validate()` (warnings) and `validate_errors()` / `board_parity()`
#: (errors); `tests/test_validate_issues.py` pins that each name here is
#: produced by the function its class says.
CHECK_CLASSES = {
    "section-prd-ref": ("error", "/implement quotes the section as authoritative (ISSUE-132)"),
    "references": ("error", "the named design file is handed to a developer (ISSUE-133)"),
    "done-without-spec": (
        "error", "ISSUE-006's criterion; ISSUE-132 merged this way. 0 of 18 other rosters fire"),
    "duplicate-number": (
        "error", "every reader keeps one of the two sections. 0 of 19 rosters fire"),
    "board-parity": (
        "error, only with --board-parity",
        "6 of 9 other rosters with a Board would fail: the Board line shape is this kit's own"),
    "spec-not-yet-written": (
        "warning", "doing/waiting: the SPEC is written on the branch, after the status moves"),
    "estimate": ("warning", "an annotated value (`0.5d (re-scoped)`) still reads to a person"),
    "ac-count": ("warning", "authoring style; no consumer reads the count"),
    "ac-format": ("warning", "authoring style; this repository's own registry has some"),
    "prd-ref-empty": ("warning", "a roster without a PRD is legitimate"),
    "depends-on-empty": ("warning", "the queue reads an empty value as none"),
    "dangling-dependency": ("warning", "7 fire on one other roster; promotion would block it"),
    "cycle": ("warning", "0 of 19 fire; no harm observed to justify a new refusal"),
    "chain-depth": ("warning", "planning advice, not a defect in the record"),
    "board-status-drift": (
        "warning, only with --board-parity",
        "7 done issues of this registry were unticked when it landed (ISSUE-197); ISSUE-198 reconciles them"),
    "gate-command-ac": (
        "warning", "authoring advice: a process AC whose commands cannot be run, or that claims more than a pass (ISSUE-196)"),
}

VALID_ESTIMATES = {"0.5d", "1d", "1.5d"}
GWT_PATTERN = re.compile(r"given\s+.+,\s*when\s+.+,\s*then\s+", re.IGNORECASE)
SPEC_WARNED_STATUSES = {"doing", "waiting"}
#: ISSUE-190, ISSUE-196. An AC whose ACTION is running a gate command
#: (typecheck, lint, the test runner, build) and whose OUTCOME is that it
#: passes is a PROCESS AC: no test covers it, so `tests-written` does not
#: keyword-match it, and `implement/test` runs its commands instead. What
#: follows decides which ACs are process ACs (their INTENT); whether a
#: command may be RUN is `process_ac_plan`, a stricter, separate question.
#:
#: The command must BE the action (PR #243 review): a backticked command that
#: starts with the gate tool, or with a launcher (`npx`, `npm run`, `uv run`,
#: …) followed by it — `mycli lint`, a product's own command, is behaviour —
#: and that does not name a test file (`pytest tests/test_x.py -k …` is a
#: behavioural check). Unquoted, only `npm test`-style launcher phrases and
#: the words typecheck / 타입체크 / 린트 count; bare `lint`, `jest`, `ruff`
#: are too often the product's subject. And the `then` clause must say it
#: passes: a gate in the action whose outcome is "reports FAIL" is a test tool
#: describing its behaviour.
_GATE_TOOLS = frozenset({
    "typecheck", "type-check", "tsc", "mypy", "pyright", "lint", "eslint", "ruff",
    "flake8", "prettier", "pytest", "jest", "vitest", "test", "build"})
#: `test` and `build` only after a launcher: a bare `test` is the shell builtin.
_GATE_TOOLS_NEED_LAUNCHER = frozenset({"test", "build"})
_LAUNCHER_TOKENS = frozenset({"npx", "npm", "yarn", "pnpm", "bun", "run", "uv",
                              "python", "python3", "-m", "exec", "bunx"})
#: Launcher options that take a value (`npm --prefix app test`).
_LAUNCHER_VALUE_FLAGS = frozenset({"--prefix", "--cwd", "--dir", "--filter", "-C", "-F"})
#: A test-FILE argument makes the command a behavioural check of that file
#: (`pytest tests/test_x.py -k …`). Test-file shapes only: `vitest.config.ts`
#: and `tsconfig.test.json` are configuration (PR #243 review round 2).
_TEST_FILE_ARG_RE = re.compile(
    r"(?:^|[\\/])(?:test_[^\s/\\]*\.py|[^\s/\\]*_test\.(?:py|go|[cm]?[jt]sx?)"
    r"|[^\s/\\]*\.(?:test|spec)\.[cm]?[jt]sx?)$"
    r"|::|(?:^|/)tests?/", re.IGNORECASE)
_RUN_VERB_RE = re.compile(r"\b(?:run|runs|ran|running|executed?|executes)\b|실행|돌리",
                          re.IGNORECASE)
#: Unquoted launcher phrases count on their own; the bare words typecheck /
#: 타입체크 / 린트 only in an action that also says it is RUN ("when the user
#: triggers typecheck from the palette" is a product feature).
_BARE_LAUNCHER_RE = re.compile(
    r"(?<![A-Za-z0-9_-])(?:npm|yarn|pnpm|bun)\s+(?:run\s+)?"
    r"(?:test|lint|typecheck|type-check|build)(?::[\w:-]+)?(?![A-Za-z0-9_-])",
    re.IGNORECASE)
_BARE_GATE_WORD_RE = re.compile(
    r"(?<![A-Za-z0-9_-])(?:typecheck|type-check)(?![A-Za-z0-9_-])|타입\s?체크|린트",
    re.IGNORECASE)
#: "passed to the subprocess", "passes the AST to the rule" hand a value over,
#: and "passes are counted" is a noun: none is an outcome.
_PASSES_RE = re.compile(
    r"\bpass(?:es|ed)?\b(?!\s+(?:to|into|through|as|in|on|along|over|are|were)\b)"
    r"(?!\s+(?:the|a|an|its|their|each|every)\s+[^\s,.]+\s+(?:to|into)\b)"
    r"|\bsucceed(?:s|ed)?\b|\bexits?\s+(?:with\s+)?(?:code\s+|status\s+)?0\b"
    r"|통과|성공", re.IGNORECASE)
_WHEN_THEN_RE = re.compile(r"\bwhen\b(.*?)\bthen\b(.*)", re.IGNORECASE | re.DOTALL)


def _is_gate_command(cmd: str) -> bool:
    """One backticked command, split on `&&`, `||`, `;` and `|`."""
    return any(_is_one_gate_command(part)
               for part in re.split(r"&&|\|\||;|\|", cmd))


def _is_one_gate_command(cmd: str) -> bool:
    tokens = cmd.split()
    skip_value = False
    for i, tok in enumerate(tokens):
        if skip_value:
            skip_value = False
            continue
        # `test:unit`, `lint:fix`: the JS convention for a sub-script.
        word = tok.lower().split(":")[0]
        if word in _GATE_TOOLS:
            if word in _GATE_TOOLS_NEED_LAUNCHER and i == 0:
                return False
            return not any(_TEST_FILE_ARG_RE.search(a) for a in tokens[i + 1:])
        if tok in _LAUNCHER_VALUE_FLAGS:
            skip_value = True
            continue
        if tok.startswith("-") and i > 0:
            continue
        # A package name is a launcher argument only right after `npx`/`bunx`.
        # So `npx mycli lint` — a product's own command in the same shape as
        # the measured `npx @expo/agent-cli lint` — is matched too: the two
        # cannot be told apart from the text.
        if not (word in _LAUNCHER_TOKENS
                or (i > 0 and tokens[i - 1].lower() in ("npx", "bunx"))):
            return False
    return False


def process_ac_commands(ac: str) -> list[str] | None:
    """None when `ac` is not a process AC; otherwise EVERY backticked span of
    its action, in order — empty when it names the gate in words only ("when
    typecheck and lint are run"), which nothing can run. A span that is not a
    runnable gate command is returned too: `process_ac_plan` refuses it, and
    the AC cannot be satisfied as written (`make seed` and `npm test`).

    ONE oracle for `validate_issues` (the kickoff warning) and for
    `verify_checkpoint` (tests-written skips these ACs; implement/test runs
    them) — ISSUE-196.
    """
    if not _is_gate_command_ac(ac):
        return None
    m = _WHEN_THEN_RE.search(ac)
    return [c.strip() for c in re.findall(r"`([^`]+)`", m.group(1))]


#: The words a `then` clause may carry beside "passes" and still claim only
#: that the commands pass. Anything else is a claim the checkpoint does not
#: check (`then it passes and dist/index.html exists`). PR #249 review round
#: 2: ordinary pass phrasing ("all tests pass", "타입 오류 없이 통과한다")
#: must not read as an extra claim.
_PASS_FILLER = frozenset({
    "all", "both", "three", "four", "five", "they", "it", "them", "each", "every",
    "one", "and", "with", "without", "no", "zero", "errors", "error", "warnings",
    "warning", "failures", "failure", "issues", "problems", "the", "a", "its",
    "their", "commands", "command", "checks", "check", "gates", "gate",
    "successfully", "cleanly", "still", "existing", "now", "should", "must",
    "will", "test", "tests", "suite", "suites", "lint", "linter", "linting",
    "typecheck", "type", "types", "build", "builds", "compile", "compiles",
    "run", "runs", "green", "locally", "on", "in", "of",
    "모두", "전부", "둘", "다", "세", "가지", "오류", "없이", "경고", "모든", "테스트",
    "빌드", "타입", "에러", "린트", "타입체크", "검사", "체크", "전체", "정상", "정상적으로",
    "문제", "실패", "함", "한다", "된다", "하다", "되어야", "해야", "되고", "하고"})
_KO_PARTICLE_RE = re.compile(r"(?<=[\uac00-\ud7a3])(?:가|이|를|을|는|은|도|와|과|로|으로|에서)$")


def process_ac_extra_claim(ac: str) -> str:
    """The part of a process AC's `then` clause that is not "it passes",
    or "" (ISSUE-196). The checkpoint runs the commands; it checks nothing
    else the clause says."""
    m = _WHEN_THEN_RE.search(ac)
    if not m:
        return ""
    rest = _PASSES_RE.sub(" ", m.group(2))
    words = re.findall(r"[^\W_]+", rest.lower())
    extra = []
    for w in words:
        base = _KO_PARTICLE_RE.sub("", w)
        if (w in _PASS_FILLER or base in _PASS_FILLER or w.isdigit()
                or w in _GATE_TOOLS or w in _DIRECT_TOOLS):
            continue
        extra.append(w)
    return " ".join(extra)


#: ISSUE-196. What `implement/test` will RUN from a process AC. The command is
#: authored text, so the rule is an allowlist of shapes, and everything the
#: command references must be inside the worktree: the trust is the worktree's
#: own code — what the test suite already runs — and nothing else.
_PM = frozenset({"npm", "pnpm", "yarn", "bun"})
_GATE_SCRIPT_WORDS = frozenset({"test", "lint", "typecheck", "type-check", "build",
                                "check", "tsc"})
#: PR #249 review round 2: a blocklist of options cannot be completed
#: (`pytest -o cache_dir=/x --cache-clear` deleted outside the tree; `ruff
#: format` rewrote it). So each tool has an ALLOWLIST of options, and what an
#: option's value may be: None (a flag), "int", "word" (`[\w.:,-]+`, no path
#: separator), "expr" (a `-k`/`-m` selection), or "path" (checked, by the
#: runner, to resolve inside the worktree). Every positional is a path too.
_TOOL_OPTIONS: dict[str, dict[str, str | None]] = {
    "pytest": {"-q": None, "-qq": None, "-v": None, "-vv": None, "-x": None,
               "-s": None, "-ra": None, "-rA": None, "-rf": None,
               "--disable-warnings": None, "--no-header": None,
               "--strict-markers": None, "--strict-config": None,
               "-k": "expr", "-m": "expr", "--maxfail": "int", "--tb": "word",
               "--durations": "int", "-n": "word", "--cov": "path",
               "--cov-report": "report", "--cov-fail-under": "int"},
    "ruff": {"check": None, "format": None, "--check": None, "--diff": None,
             "-q": None, "--quiet": None, "--no-cache": None, "--statistics": None,
             "--output-format": "word", "--select": "word", "--ignore": "word"},
    "mypy": {"--strict": None, "--pretty": None, "--no-error-summary": None,
             "--show-error-codes": None, "--ignore-missing-imports": None,
             "--config-file": "path"},
    "flake8": {"--count": None, "--statistics": None, "--max-line-length": "int",
               "--select": "word", "--extend-ignore": "word"},
    "tsc": {"--noEmit": None, "--pretty": None, "--strict": None,
            "-p": "path", "--project": "path"},
    "eslint": {"--max-warnings": "int", "--quiet": None, "--ext": "word",
               "-c": "path", "--config": "path"},
    "prettier": {"--check": None, "-c": None},
    "jest": {"--ci": None, "--passWithNoTests": None, "--runInBand": None,
             "-i": None, "--silent": None, "--coverage": None, "--config": "path"},
    "vitest": {"run": None, "--run": None, "--passWithNoTests": None,
               "--coverage": None, "--silent": None, "--config": "path", "-c": "path"},
}
_DIRECT_TOOLS = frozenset(_TOOL_OPTIONS)
_JS_TOOLS = frozenset({"tsc", "eslint", "prettier", "jest", "vitest"})
_SHELL_CHARS_RE = re.compile(r"[$`<>|;(){}!\\*?~\[\]\n\r\"']|&(?!&)|(?<!&)&")
_URL_RE = re.compile(r"^[A-Za-z][\w+.-]*:(?://|(?=[^\W\d]))", re.ASCII)
_SCRIPT_RE = re.compile(r"[A-Za-z][\w.-]*(?::[\w.-]+)*")
#: `report`: a coverage report TYPE only — `html:..` names a directory, and
#: wrote outside the worktree (PR #249 review round 3). A path value or a
#: positional never starts with `@`: pytest and mypy read `@file` as more
#: arguments, opened from a path the containment check did not see (round 3).
#: No value starts with `-`: `--cov` takes its value OPTIONALLY, so in
#: `pytest --cov --basetemp src` the "value" was a real option, and it
#: deleted worktree files (PR #249 review round 4).
_VALUE_RE = {"int": re.compile(r"\d+"), "word": re.compile(r"(?!-)[\w.:,-]+"),
             "report": re.compile(r"term|term-missing|xml|html|json|lcov|annotate|markdown"),
             "expr": re.compile(r"(?!-)[\w.:, -]+"), "path": re.compile(r"(?![@-])[\w@.:/-]+")}


def _tool_args(tool: str, args: list[str]) -> tuple[list[str], str]:
    """The path values among `args` (to be contained by the caller), or
    `([], why)` when an argument is not on `tool`'s allowlist."""
    table = _TOOL_OPTIONS.get(tool)
    if table is None:
        # An npx package that is not a known tool (`@expo/agent-cli`): plain
        # words only — its gate subcommand, nothing that is an option.
        for a in args:
            if not re.fullmatch(r"[\w:-]+", a) or a.startswith("-"):
                return [], f"`{a}` — `{tool}` takes only plain words in a process AC"
        return [], ""
    paths: list[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("-"):
            name, eq, value = a.partition("=") if a.startswith("--") else (a, "", "")
            if name not in table:
                return [], f"`{a}` is not an option a process AC may pass to `{tool}`"
            kind = table[name]
            if kind is None:
                if eq:
                    return [], f"`{name}` takes no value"
            else:
                if not eq:
                    i += 1
                    if i >= len(args):
                        return [], f"`{name}` needs a value"
                    value = args[i]
                if not _VALUE_RE[kind].fullmatch(value) or (
                        kind == "path" and (value.startswith("/") or _URL_RE.match(value))):
                    return [], f"`{name} {value}` is not a {kind} a process AC may pass"
                if kind == "path":
                    paths.append(value)
        elif a in table:                     # a subcommand (`ruff check`, `vitest run`)
            pass
        else:
            if not _VALUE_RE["path"].fullmatch(a) or a.startswith("/") or _URL_RE.match(a):
                return [], f"`{a}` is not a path inside the worktree"
            paths.append(a)
        i += 1
    if tool == "ruff" and "format" in args and "--check" not in args:
        return [], "`ruff format` rewrites the tree; only `ruff format --check` may run"
    if tool == "ruff" and not ({"check", "format"} & set(args)):
        return [], "`ruff` needs `check` (or `format --check`)"
    if tool == "prettier" and not ({"--check", "-c"} & set(args)):
        return [], "`prettier` rewrites the tree unless given `--check`"
    return paths, ""


def process_ac_plan(command: str) -> tuple[list[tuple], str]:
    """`(steps, "")` for one backticked process-AC command, or `([], why)`.

    A step is `("cd", rel)`, `("script", argv)` — a package manager running
    one of the worktree's own gate scripts, no extra arguments — or
    `("tool", name, args, launcher, paths)`: a gate tool, run bare, through
    `npx`/`bunx`, `uv run`, or `python -m`, with no option before it and only
    the options `_TOOL_OPTIONS` allows it. `paths` — every positional and
    every path-valued option — are checked against the worktree by the
    caller, which knows where the worktree is.
    """
    import shlex
    if len(command) > 1000:
        return [], "it is longer than 1000 characters"
    if _SHELL_CHARS_RE.search(command.replace("&&", " ")):
        return [], "it carries a shell metacharacter; a process AC is one or more gate commands joined by `&&`"
    steps: list[tuple] = []
    for part in command.split("&&"):
        try:
            argv = shlex.split(part)
        except ValueError as exc:
            return [], f"it cannot be split into arguments ({exc})"
        if not argv:
            return [], "it has an empty part"
        head = argv[0]
        if head == "cd":
            if len(argv) != 2 or argv[1].startswith("/"):
                return [], "`cd` takes one directory inside the worktree"
            steps.append(("cd", argv[1]))
            continue
        if head in _PM:
            rest = argv[1:]
            script = None
            if rest in (["test"], ["t"]) or (head == "bun" and rest[:1] == ["test"] and len(rest) == 1):
                script = "test"
            elif len(rest) == 2 and rest[0] in ("run", "run-script"):
                script = rest[1]
            elif len(rest) == 1 and head in ("yarn", "pnpm"):
                script = rest[0]
            if (script is None or not _SCRIPT_RE.fullmatch(script)
                    or script.split(":")[0].lower() not in _GATE_SCRIPT_WORDS):
                return [], (f"`{part.strip()}` is not `{head} test` or `{head} run <gate script>` "
                            f"with nothing else (options belong in package.json; the "
                            f"checkpoint installs dependencies itself)")
            steps.append(("script", argv))
            continue
        launcher = ""
        if head in ("npx", "bunx"):
            launcher, argv = head, argv[1:]
        elif head == "uv" and argv[1:2] == ["run"]:
            launcher, argv = "uv run", argv[2:]
        elif head in ("python", "python3") and argv[1:2] == ["-m"]:
            launcher, argv = "python -m", argv[2:]
        if not argv or argv[0].startswith("-"):
            return [], (f"`{part.strip()}` puts an option before the tool; a process AC "
                        f"runs the tool with its own options only")
        tool, args = argv[0], argv[1:]
        if launcher in ("uv run", "python -m") and tool in _JS_TOOLS:
            return [], f"`{tool}` is a JS tool; `{launcher}` would run whichever one PATH has"
        if launcher in ("npx", "bunx"):
            if not re.fullmatch(r"(?:@[\w.-]+/)?[\w.-]+", tool):
                return [], f"`{tool}` is not a package name without a version"
            if not (tool in _DIRECT_TOOLS or any(
                    a.split(":")[0].lower() in _GATE_TOOLS for a in args[:1])):
                return [], f"`{part.strip()}` is not a gate command (typecheck, lint, test, build)"
        elif tool not in _DIRECT_TOOLS:
            return [], f"`{part.strip()}` is not a gate command (typecheck, lint, test, build)"
        if any(_TEST_FILE_ARG_RE.search(a) for a in args):
            return [], f"`{part.strip()}` names a test file — that is a behavioural test, not a gate"
        paths, why = _tool_args(tool, args)
        if why:
            return [], why
        steps.append(("tool", tool, args, launcher, paths))
    if not any(s[0] != "cd" for s in steps):
        return [], "it runs nothing"
    return steps, ""


def _is_gate_command_ac(ac: str) -> bool:
    m = _WHEN_THEN_RE.search(ac)
    if not m or not _PASSES_RE.search(m.group(2)):
        return False
    action = m.group(1)
    if any(_is_gate_command(c) for c in re.findall(r"`([^`]+)`", action)):
        return True
    unquoted = re.sub(r"`[^`]*`", " ", action)
    return bool(_BARE_LAUNCHER_RE.search(unquoted)
                or (_BARE_GATE_WORD_RE.search(unquoted) and _RUN_VERB_RE.search(unquoted)))


def parse_issues(text: str) -> list[dict]:
    """Parse issues.md into a list of issue dicts."""
    issues: list[dict] = []
    # Split on issue headers: ### ISSUE-NNN: ...
    parts = re.split(r"(?=^### ISSUE-\d+:)", text, flags=re.MULTILINE)

    # One split for both readings: the parts above break at "\n" (that is
    # what `^` matches after), so the fence flags are asked for the same
    # lines and looked up by line number — never paired by position, which
    # slips as soon as the two sides count headings differently.
    flags = _fence_flags(text.split("\n"))
    commented = _comment_flags(text.split("\n"))
    at = 0
    for part in parts:
        first, at = at, at + part.count("\n")
        header_match = re.match(r"^### (ISSUE-(\d+)):\s*(.+)", part)
        if not header_match:
            continue
        # A heading inside a fenced code block is an example, not an issue.
        # It is still parsed (as it always was), and marked, so the checks
        # that fail the run can leave it out (PR #232 review).
        # So is one inside a multi-line HTML comment (an old draft kept
        # out of the rendered page).
        fenced = flags[first] or commented[first]
        # The metadata block: the unfenced lines ahead of the first `####`.
        # A body that documents the format (`- Status: done` in a fenced
        # example) is not this issue's Status.
        meta_lines = []
        for offset, line in enumerate(part.split("\n")):
            if flags[first + offset]:
                continue
            if line.startswith("####"):
                break
            meta_lines.append(line)
        meta = "\n".join(meta_lines)

        issue_id = header_match.group(1)
        issue_num = header_match.group(2)
        title = header_match.group(3).strip()

        # Extract metadata fields
        estimate = _extract_field(part, "Estimate")
        prd_ref = _extract_field(part, "PRD-Ref")
        references = _extract_field(part, "References")
        depends_on = _extract_field(part, "Depends-On")
        status = _extract_field(part, "Status").lower()
        spec_required = _extract_field(part, "Spec-Required").lower()
        spec_path = _extract_field(part, "Spec")
        ui = _extract_field(part, "UI").lower()

        # Extract AC items
        ac_section = _extract_section(part, "Acceptance Criteria")
        ac_items = re.findall(r"^- \[[ x]\] (.+)$", ac_section, re.MULTILINE)

        issues.append(
            {
                "id": issue_id,
                "num": issue_num,
                "title": title,
                "estimate": estimate,
                "prd_ref": prd_ref,
                "references": references,
                "depends_on": depends_on,
                "ac_items": ac_items,
                "status": status,
                "spec_required": spec_required,
                "spec_path": spec_path,
                "ui": ui,
                "fenced": fenced,
                "status_meta": _extract_field(meta, "Status").lower(),
                "spec_required_meta": _extract_field(meta, "Spec-Required").lower(),
                "spec_path_meta": _extract_field(meta, "Spec"),
            }
        )

    return issues


def _fence_flags(lines: list[str]) -> list[bool]:
    """`registry_regression.fence_flags`. When a fence never closes, every
    line from its opener on counts as fenced, so the checks that fail the
    run skip what they cannot read instead of reading examples as issues
    (`unclosed_fence` is what reports it). All-unfenced when that module is
    missing or too old: the parse then behaves as it did before fences
    were considered."""
    try:
        return _registry_module().fence_flags(lines, unclosed_ok=True)
    except (OSError, ValueError, AttributeError, TypeError):
        return [False] * len(lines)


def unclosed_fence(text: str) -> str:
    """One warning line when a code fence in `text` never closes, else ''."""
    try:
        _registry_module().fence_flags(text.split("\n"))
    except ValueError as exc:       # UnclosedFence
        return (f"{exc}: every issue after that line is left out of the "
                f"duplicate-number check and the done-without-its-SPEC check")
    except (OSError, AttributeError):
        pass
    return ""


def _comment_flags(lines: list[str]) -> list[bool]:
    """Whether each line is inside a multi-line `<!-- … -->` comment (the
    opening line itself is not: what precedes the `<!--` on it is content).
    All False when a comment never closes — an unclosed `<!--` must not
    hide the rest of the file from the checks."""
    flags, inside = [], False
    for line in lines:
        flags.append(inside)
        if inside:
            inside = "-->" not in line
        else:
            inside = "<!--" in line and "-->" not in line.rsplit("<!--", 1)[1]
    return [False] * len(lines) if inside else flags


def _spec_written(value: str) -> list[str]:
    """The ways a `Spec:` value may name its ONE file: as written, and the
    path it leads with — `` `docs/specs/SPEC-7.md` ``,
    `docs/specs/SPEC-7.md (shared with ISSUE-125)`, the target of
    `[SPEC-7](docs/specs/SPEC-7.md)`, the first of `a.md, b.md`. Only the
    leading path: a `.md` file mentioned later (`none (see README.md)`) is
    a remark, not the SPEC."""
    text = value.strip()
    link = re.match(r"\[[^\]]*\]\(\s*<?([^)\s>]+)", text)
    # Decoration around the path is not the path: `**a.md**`, `_a.md_`,
    # `a.md#decision`, `a.md.`, `a.md; see also …`.
    lead = link or re.match(r"[`<*_]*([^\s`,;()\[\]<>#*]+)", text)
    path = lead.group(1).split("#")[0].rstrip("._:") if lead else ""
    return [value] + ([path] if path and path != value else [])


def _first_word(value: str) -> str:
    """The leading word of a field value, lowercased, without decoration:
    `done (PR #12)` is `done`, `true <!-- why -->` is `true`."""
    match = re.match(r"[^a-z]*([a-z]+)", value.lower())
    return match.group(1) if match else ""


def _extract_field(text: str, field_name: str) -> str:
    """Extract a metadata field value from issue text."""
    match = re.search(rf"^- {field_name}:[ \t]*(.*)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _extract_section(text: str, section_name: str) -> str:
    """Extract content under a #### section header."""
    pattern = rf"#### {re.escape(section_name)}.*?\n(.*?)(?=\n####|\Z)"
    match = re.search(pattern, text, re.DOTALL)
    return match.group(1) if match else ""


def _spec_path_satisfied(spec_path: str, issues_md_dir: Path | None) -> bool:
    """A spec_path is satisfied if it is non-empty, not 'none', and the file exists.

    When issues_md_dir is None (in-memory test paths), only the non-empty/non-none
    check applies — we trust the test to set realistic values.
    """
    if not spec_path or spec_path.strip().lower() == "none":
        return False
    if issues_md_dir is None:
        return True
    try:
        # A FILE: `docs/specs/ (TBD)` names a directory, not a SPEC.
        return (issues_md_dir / spec_path).resolve().is_file()
    except (OSError, ValueError):
        return False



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


_REFERENCE_PATHS = None


def _reference_paths_module():
    """The `reference_paths` module, loaded once by path.

    Same shape and same reason as `_prd_section_module` above: these scripts run
    standalone so `scripts/` is not a package, and a second copy of the
    containment rule would drift. ISSUE-132 shipped three copies of a grammar
    with a comment claiming they were "kept identical" and nothing enforcing it;
    `test_one_reference_rule` is this change's version of the test that closed
    that.
    """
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


def _reference_problems(value: str, issues_md_dir: Path) -> list[str]:
    """Why this issue's `References:` entries cannot be used, if any."""
    _, problems = _reference_paths_module().resolve_all(value, issues_md_dir)
    return problems


def _section_refs(prd_ref: str) -> list[str]:
    """The section-style refs in a `PRD-Ref` value, if any.

    The grammar must exclude what every existing `PRD-Ref` here actually holds
    — `FR-012`, `Story-3`, and `none (kit self-development; … PR #92)`
    rationales. Measured on this repository: 0 section-style (count them with `grep -c "^- PRD-Ref:" issues.md`), so
    this check reports on nothing that exists today. Re-measured when the
    grammar widened to the oracle's: still 0 newly caught.
    """
    try:
        return [part.strip() for part in prd_ref.split(",")
                if _is_section_ref(part)]
    except FileNotFoundError:
        # The oracle is absent. Reporting no section refs would silently turn
        # this check off; the caller surfaces it as an ERROR instead.
        raise


def _section_ref_problem(ref: str, issues_md_dir: Path) -> str | None:
    """None if `ref` resolves to exactly one heading, else why it does not.

    Delegates to `prd_section.py` rather than re-implementing the resolution,
    because two implementations of "which heading does this name" drift and this
    repository has a lesson about exactly that: a hand-rolled parser claiming to
    mirror an oracle must match its edge cases. Here the oracle IS the thing
    `/implement` will run, so the check and the quote cannot disagree.
    """
    script = Path(__file__).resolve().parent / "prd_section.py"
    result = subprocess.run(
        [sys.executable, str(script), ref],
        cwd=str(issues_md_dir), capture_output=True, text=True,
    )
    if result.returncode == 0:
        return None
    detail = (result.stderr or result.stdout).strip().splitlines()
    first = detail[0] if detail else f"exit {result.returncode}"
    return first.replace("prd_section.py: ", "PRD-Ref ", 1)


def _spec_message(issue: dict, status: str | None = None,
                  spec_path: str | None = None) -> str:
    """`status` and `spec_path` are the values the caller DECIDED on, when
    they are not the issue's plain keys: the error reads the metadata
    block, and printing another line's value names the wrong record state."""
    spec_path = issue.get("spec_path", "") if spec_path is None else spec_path
    status = issue.get("status", "") if status is None else status
    return (f"{issue.get('id', '?')}: Spec-Required=true and Status={status}, "
            f"but Spec: '{spec_path or '<empty>'}' is missing or unreadable")


_REGISTRY = None


def _registry_module():
    """`registry_regression`, loaded once by path: its `parse` already reads
    the Board section and the detail headings fence-aware (ISSUE-143), and
    a second parse here would be the re-typed oracle this repo forbids."""
    global _REGISTRY
    if _REGISTRY is None:
        script = Path(__file__).resolve().parent / "registry_regression.py"
        spec = importlib.util.spec_from_file_location("_registry_regression", script)
        if spec is None or spec.loader is None:  # pragma: no cover
            raise FileNotFoundError(f"cannot load {script}")
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except Exception as exc:
            # One class for "the module is not usable", whatever it raised
            # while loading (an import of its own that is missing, say):
            # every caller already answers OSError, and a traceback here
            # would be read as an error in issues.md.
            raise OSError(f"{script.name} could not be loaded ({exc!r})") from exc
        _REGISTRY = module
    return _REGISTRY


def board_parity(text: str) -> list[str]:
    """One ERROR per issue registered in only one of the two places: a
    `### ISSUE-N:` detail section with no `- [ ] ISSUE-N:` line under
    `## Board`, or the reverse (ISSUE-125). Every disagreement, not the
    first. The queue dispatches from the detail sections and people read
    the Board, so each direction hides the issue from someone.

    Run only with `--board-parity`: the Board line shape is this kit's own
    registry's, and other rosters keep theirs as a table, as plain bullets
    or not at all (SPEC-138)."""
    registry = _registry_module()
    why = registry.unreadable(text)
    if why:
        return [f"Board and Issue Detail cannot be compared: {why}"]
    details = registry.parse(text)[0]
    number = lambda iid: int(iid.split("-")[1])
    listed = [iid for iid, _ in registry.board_entries(text)]
    board = set(listed)
    problems = [f"{iid}: is on the Board {listed.count(iid)} times"
                for iid in sorted({i for i in listed if listed.count(i) > 1}, key=number)]
    problems += [f"{iid}: has a `### {iid}:` detail section and no Board line "
                f"(`- [ ] {iid}: …` under `## Board`)"
                for iid in sorted(set(details) - set(board), key=number)]
    problems += [f"{iid}: has a Board line and no `### {iid}:` detail section"
                 for iid in sorted(set(board) - set(details), key=number)]
    return problems


def board_status_drift(text: str) -> list[str]:
    """One WARNING per issue whose Status and Board box disagree (ISSUE-197):
    a finished issue (`done`, `drop` — `registry_regression.TERMINAL`) is
    ticked, and an unfinished one is not. People read the Board and
    `sprint_queue` reads Status, so a disagreement shows one of them the
    wrong state. Only with `--board-parity`, for the same reason as it: the
    Board line shape is this kit's own. An unreadable file gives nothing
    here; `board_parity` already reports why."""
    registry = _registry_module()
    if registry.unreadable(text):
        return []
    details = registry.parse(text)[0]
    number = lambda iid: int(iid.split("-")[1])
    # Every Board line of an issue, not the first: `/ship`'s `ship/registry`
    # requires ALL of them ticked, so a finished issue with any unticked line
    # drifts, and an unfinished one with any ticked line does (PR #251 review).
    ticks: dict[str, list[bool]] = {}
    for iid, ticked in registry.board_entries(text):
        ticks.setdefault(iid, []).append(ticked)
    out = []
    for iid, marks in ticks.items():
        if iid not in details:
            continue
        status = details[iid].get("Status", "")
        finished = registry._state(status) in registry.TERMINAL
        if finished and not all(marks):
            out.append((iid, f"{iid}: Status is '{status}' but its Board box is "
                             f"unticked (`- [ ]`) — a finished issue is ticked"))
        elif any(marks) and not finished:
            out.append((iid, f"{iid}: its Board box is ticked (`- [x]`) but Status is "
                             f"'{status or '(none)'}' — only a done or dropped issue is ticked"))
    return [m for _, m in sorted(out, key=lambda x: number(x[0]))]


def validate_errors(issues: list[dict], issues_md_dir: Path) -> list[str]:
    """Return ERROR messages — violations that make the exit code non-zero.

    The checks `CHECK_CLASSES` marks `error` (SPEC-138), apart from
    `board-parity`, which needs the file's text and a flag.
    """
    errors: list[str] = []
    seen_nums: dict[str, str] = {}
    for issue in issues:
        iid = issue.get("id", "?")
        # A fenced heading is an example. The two checks SPEC-138 promoted
        # leave it out; the `PRD-Ref` and `References:` checks below read
        # every part, as they did before fences were considered, so an
        # unclosed fence cannot switch off a check that used to run.
        real = not issue.get("fenced")

        # duplicate-number
        num = issue.get("num", "")
        if real and num and num in seen_nums:
            errors.append(f"{iid}: duplicate number (also used by {seen_nums[num]})")
        elif real and num:
            seen_nums[num] = iid

        # done-without-spec: ISSUE-006's criterion. `doing` and `waiting`
        # stay warnings in `validate()` — the SPEC is written after the
        # status moves.
        # From the metadata block when the issue was parsed from a file
        # (`*_meta`); a hand-built dict has only the plain keys.
        required = issue.get("spec_required_meta", issue.get("spec_required", ""))
        status = issue.get("status_meta", issue.get("status", ""))
        spec = issue.get("spec_path_meta", issue.get("spec_path", ""))
        if (real and _first_word(required) == "true" and _first_word(status) == "done"
                and not any(_spec_path_satisfied(written, issues_md_dir)
                            for written in _spec_written(spec))):
            errors.append(_spec_message(issue, status, spec))

        prd_ref = issue.get("prd_ref", "")
        for ref in _section_refs(prd_ref):
            problem = _section_ref_problem(ref, issues_md_dir)
            if problem is not None:
                errors.append(f"{iid}: {problem}")

        # References — ERROR, for the same reason the section-ref check is one:
        # `/implement` hands these files to the developer and `/review` hands
        # them to `ui-reviewer`, so an entry that names nothing is a reference
        # nobody reads while the issue claims the design was consulted. An entry
        # that resolves OUTSIDE the project is the containment case SPEC-133
        # exists for.
        references = issue.get("references", "")
        if references:
            for problem in _reference_problems(references, issues_md_dir):
                errors.append(f"{iid}: References {problem}")
    return errors


def validate(issues: list[dict], issues_md_dir: Path | None = None) -> list[str]:
    """Return a list of WARNING messages.

    Unchanged on purpose. ISSUE-132 added an error class, and putting it in this
    return value would have meant editing 17 existing call sites in
    `tests/test_validate_issues.py` and `tests/test_integration.py` — a diff
    large enough to hide what actually changed. Errors come from
    `validate_errors()` instead, and `main()` reports both.

    issues_md_dir: directory containing issues.md. Used to resolve Spec: paths
    when checking existence. Pass None to skip file-existence checks
    (unit tests).
    """
    warnings: list[str] = []

    for issue in issues:
        iid = issue["id"]

        # Estimate
        if issue["estimate"] not in VALID_ESTIMATES:
            warnings.append(
                f"{iid}: invalid estimate '{issue['estimate']}' "
                f"(must be one of {sorted(VALID_ESTIMATES)})"
            )

        # AC count
        if len(issue["ac_items"]) < 2:
            warnings.append(
                f"{iid}: only {len(issue['ac_items'])} AC item(s) (minimum 2)"
            )

        # AC format (Given/When/Then)
        for i, ac in enumerate(issue["ac_items"], 1):
            if not GWT_PATTERN.search(ac):
                warnings.append(f"{iid}: AC #{i} not in Given/When/Then format")
            commands = process_ac_commands(ac)
            if commands == []:
                warnings.append(
                    f"{iid}: AC #{i} expects a gate to pass but names no command — "
                    f"write the exact command in backticks (e.g. `npm test`) so "
                    f"/implement's test checkpoint can run it (ISSUE-196)")
            for command in commands or []:
                _steps, why = process_ac_plan(command)
                if why:
                    warnings.append(
                        f"{iid}: AC #{i} command `{command}` cannot be run by "
                        f"/implement's test checkpoint — {why} (ISSUE-196)")
            extra = process_ac_extra_claim(ac) if commands else ""
            if extra:
                warnings.append(
                    f"{iid}: AC #{i} says more than that its commands pass "
                    f"(\"{extra}\") — the checkpoint checks only that they pass; "
                    f"give the rest its own AC (ISSUE-196)")

        # PRD-Ref
        if not issue["prd_ref"]:
            warnings.append(f"{iid}: PRD-Ref is empty")

        # Depends-On
        if not issue["depends_on"]:
            warnings.append(f"{iid}: Depends-On is empty")

        # Spec-Required enforcement
        spec_required = issue.get("spec_required", "")
        status = issue.get("status", "")
        spec_path = issue.get("spec_path", "")
        # `done` is an ERROR and lives in `validate_errors` (SPEC-138).
        if _first_word(spec_required) == "true" and _first_word(status) in SPEC_WARNED_STATUSES:
            if not _spec_path_satisfied(spec_path, issues_md_dir):
                warnings.append(_spec_message(issue))

    # Cross-issue validations
    all_ids = {issue["id"] for issue in issues}
    dep_graph = _build_dependency_graph(issues)

    # Check for dangling references
    for issue in issues:
        deps = _parse_depends_on(issue["depends_on"])
        for dep in deps:
            if dep not in all_ids:
                warnings.append(f"{issue['id']}: Depends-On references {dep} which does not exist")

    # Check for cycles
    cycles = _detect_cycles(dep_graph)
    for cycle in cycles:
        warnings.append(f"circular dependency detected: {' → '.join(cycle)}")

    # Check for deep dependency chains. ONE warning for the file (ISSUE-192):
    # a PRD whose stages must run in order makes every later issue deeper than
    # 3, and a line per issue (35 on one measured roster) is noise, not advice.
    deep = [(_max_chain_depth(issue["id"], dep_graph, all_ids), issue["id"])
            for issue in issues]
    deep = [(d, i) for d, i in deep if d > 3]
    if deep:
        depth, deepest = max(deep, key=lambda x: x[0])
        warnings.append(
            f"{deepest}: dependency chain depth is {depth} (warning: > 3) — "
            f"{len(deep)} issue(s) deeper than 3, reported once for the file"
        )

    return warnings


def ui_without_references(issues: list[dict]) -> list[tuple[str, str]]:
    """`(id, title)` for every `UI: true` issue whose `References:` is unset.

    ISSUE-133 gave `References:` five consumers; ISSUE-145 gave it a producer
    that is an LLM instruction, and no test reaches whether an agent actually
    filled the field. This is the observation that closes that gap: it is
    deterministic, it runs in `/kickoff` Phase 4 and `/issue` step 8.5, and it is
    shown as INFORMATION.

    Deliberately not a gate. `none` is a correct answer whenever the PRD names
    no design file for a screen — which is most of them on a PRD without a
    design appendix — so failing on it would block legitimate work, and a
    control may never do that. What it must not do instead is stay silent: an
    empty listing is printed as such, so "no UI issue is missing references" is
    an affirmative statement rather than an absence of output.

    "Unset" is `reference_paths.entries()`'s own answer, not a second opinion:
    that module already concedes `none (no design files yet)` is unset, and a
    narrower predicate here would report an issue as missing references that
    its consumers read as deliberately empty.
    """
    module = _reference_paths_module()
    out: list[tuple[str, str]] = []
    for issue in issues:
        if issue.get("ui", "") != "true":
            continue
        if not module.entries(issue.get("references", "")):
            out.append((issue["id"], issue["title"]))
    return out


def ui_with_unresolvable_references(issues: list[dict],
                                    issues_md_dir: Path) -> list[str]:
    """`UI: true` issues whose `References:` is set but does not RESOLVE.

    The listing said "All N UI: true issue(s) carry a References: entry" for an
    issue whose entry the validator ERRORS on — so an agent told to "report what
    it prints" reported satisfaction about the one issue that was broken.
    Carrying an entry and carrying a usable one are different answers.
    """
    return [issue["id"] for issue in issues
            if issue.get("ui", "") == "true"
            and _reference_problems(issue.get("references", ""), issues_md_dir)]


def _parse_depends_on(depends_on: str) -> list[str]:
    """Parse Depends-On field into a list of issue IDs.

    Tolerates inline notes like `ISSUE-002 (eval reports feed pattern extraction)` —
    extracts the bare `ISSUE-NNN` token from each comma-separated entry.
    """
    if not depends_on or depends_on.strip().lower() == "none":
        return []
    ids: list[str] = []
    for piece in depends_on.split(","):
        match = re.search(r"\bISSUE-\d+\b", piece)
        if match:
            ids.append(match.group(0))
    return ids


def _build_dependency_graph(issues: list[dict]) -> dict[str, list[str]]:
    """Build adjacency list: issue -> list of issues it depends on."""
    graph: dict[str, list[str]] = {}
    for issue in issues:
        graph[issue["id"]] = _parse_depends_on(issue["depends_on"])
    return graph


def _detect_cycles(graph: dict[str, list[str]]) -> list[list[str]]:
    """Detect cycles in the dependency graph using DFS."""
    cycles: list[list[str]] = []
    visited: set[str] = set()
    rec_stack: set[str] = set()

    def _dfs(node: str, path: list[str]) -> None:
        visited.add(node)
        rec_stack.add(node)
        path.append(node)

        for neighbor in graph.get(node, []):
            if neighbor not in visited:
                _dfs(neighbor, path)
            elif neighbor in rec_stack:
                # Found cycle: extract the cycle from path
                cycle_start = path.index(neighbor)
                cycle = path[cycle_start:] + [neighbor]
                cycles.append(cycle)

        path.pop()
        rec_stack.discard(node)

    for node in graph:
        if node not in visited:
            _dfs(node, [])

    return cycles


def _max_chain_depth(
    issue_id: str, graph: dict[str, list[str]], all_ids: set[str]
) -> int:
    """Calculate the maximum dependency chain depth for an issue."""
    visited: set[str] = set()

    def _depth(node: str) -> int:
        if node in visited or node not in all_ids:
            return 0
        visited.add(node)
        deps = graph.get(node, [])
        if not deps:
            return 0
        return 1 + max(_depth(d) for d in deps)

    return _depth(issue_id)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Exit codes — this is a machine-consumed contract and four skills now branch
    on it, so each code means exactly one thing:

    * **0** — no ERROR. Warnings may still have been printed.
    * **1** — at least one ERROR: a check `CHECK_CLASSES` marks `error`
      fired (or `prd_section.py` is missing, so a section-style `PRD-Ref`
      cannot be checked at all). `--board-parity` adds the Board / Issue
      Detail comparison to them; without the flag it does not run.
    `--ui-without-references` switches to a LISTING: it prints the `UI: true`
    issues whose `References:` is unset and returns **0** whether or not it
    listed any. It is information for `/kickoff` Phase 4 and `/issue` step 8.5,
    not a gate — see :func:`ui_without_references`.

    * **2** — this script could not run: no argument, or the file named does
      not exist. Separated from 1 because the four skills were told that
      "exit 1 means an ERROR in issues.md", and a usage mistake reported under
      that code hands the agent a specific, wrong diagnosis.

    The docstring this replaces said "Returns 0 always (non-blocking)" — the
    contract from before ISSUE-132 — sitting directly above `return 1 if errors
    else 0`. The module docstring had been rewritten and this one had not, so
    the nearest statement of the contract to the code was the false one.
    """
    args = argv if argv is not None else sys.argv[1:]
    listing_only = "--ui-without-references" in args
    parity = "--board-parity" in args
    args = [a for a in args if a not in ("--ui-without-references", "--board-parity")]
    if not args or (listing_only and parity):
        # The two flags are alternatives: the listing always returns 0 and
        # the comparison is a gate.
        print("Usage: validate_issues.py [--ui-without-references | --board-parity] <issues.md>",
              file=sys.stderr)
        return 2
    if parity:
        try:
            missing = [name for name in ("parse", "unreadable", "board_entries")
                       if not hasattr(_registry_module(), name)]
            if missing:
                # An older copy beside a newer validator.
                raise OSError(f"it has no {', '.join(missing)}")
        except OSError as exc:
            # Exit 2, not 1: the comparison could not run, which says
            # nothing about issues.md.
            print(f"Error: --board-parity needs scripts/registry_regression.py ({exc})",
                  file=sys.stderr)
            return 2

    path = Path(args[0])
    if not path.exists():
        print(f"Error: {path} not found", file=sys.stderr)
        return 2

    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        # Exit 2, not 1. A raw traceback here exited 1 — the code four skills
        # read as "at least one ERROR in issues.md", which an agent acts on by
        # editing the issue text. The file could not be read at all, which is
        # the class exit 2 exists for.
        print(f"Error: cannot read {path} ({exc})", file=sys.stderr)
        return 2
    issues = parse_issues(text)

    if not issues and parity and board_parity(text):
        # No detail section at all, and a Board that lists issues.
        problems = board_parity(text)
        print(f"Found {len(problems)} error(s):")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    if not issues:
        # The listing has its own sentence here. Falling through to
        # "Warning: no issues found" left its three-answer contract with an
        # unhandled fourth answer, and a caller told to "report what it prints"
        # reported a warning about something else.
        if listing_only:
            print(f"No `### ISSUE-NNN:` blocks parsed from {path} — this "
                  f"listing has nothing to check. (An empty registry, or a "
                  f"heading level other than `###`.)")
            return 0
        print("Warning: no issues found in file")
        return 0

    if listing_only:
        missing = ui_without_references(issues)
        ui_total = sum(1 for issue in issues if issue.get("ui", "") == "true")
        broken = (ui_with_unresolvable_references(issues,
                                                  path.resolve().parent)
                  if ui_total else [])
        if missing:
            print(f"{len(missing)} of {ui_total} UI issue(s) have no "
                  f"References:")
            for iid, title in missing:
                print(f"  - {iid}: {title}")
            if broken:
                # The MIXED case. `broken` used to be computed only in the
                # `elif`, so with one issue unset and another carrying a path
                # that does not resolve, the listing named the unset one and
                # said nothing about the broken one — while a plain
                # `validate_issues.py` run reports that same entry as an
                # ERROR. An agent told to "report what it prints" then reported
                # satisfaction about the issue that will fail the gate.
                print(f"Additionally, {len(broken)} UI issue(s) carry a "
                      f"References: entry that does NOT resolve: "
                      f"{', '.join(broken)} — `validate_issues.py` reports "
                      f"that as an ERROR.")
        elif ui_total:
            if broken:
                print(f"All {ui_total} UI: true issue(s) carry a References: "
                      f"entry, but {len(broken)} do(es) not resolve: "
                      f"{', '.join(broken)} — `validate_issues.py` reports "
                      f"that as an ERROR, so this listing is not the whole "
                      f"story for them.")
            else:
                print(f"All {ui_total} UI: true issue(s) carry a References: "
                      f"entry.")
        else:
            # "Every UI issue carries references" over an EMPTY set reads as
            # confirmation. Measured on this repository's own registry: 147
            # issues, 0 of them `UI: true`, and the sentence above printed
            # anyway. A computed subject that is empty is a different answer
            # from a computed subject that is satisfied, and conflating them is
            # how a check reports a pass it never performed.
            print(f"No UI: true issues in these {len(issues)} — nothing for "
                  f"this listing to check. (`References:` applies only to "
                  f"`UI: true` issues.)")
        # 0 in all three cases. See ui_without_references: `none` is a correct
        # answer, so this listing informs and never blocks.
        return 0

    issues_md_dir = path.resolve().parent
    warnings = validate(issues, issues_md_dir=issues_md_dir)
    unclosed = unclosed_fence(text)
    if unclosed:
        warnings.insert(0, unclosed)
    try:
        errors = validate_errors(issues, issues_md_dir)
    except FileNotFoundError as exc:
        # The oracle that decides whether a section-style ref resolves is
        # absent, so this script cannot establish the one thing it errors on.
        # An ERROR, not a pass: reporting "no errors" here would turn the check
        # off silently. Before this, the same state produced an uncaught
        # traceback and exit 1 — the right code with no actionable message,
        # from a path whose graceful handler could not be reached.
        print(f"Found 1 error(s):\n  - section-style PRD-Refs cannot be "
              f"checked: {exc}")
        return 1

    if parity:
        errors += board_parity(text)
        warnings += board_status_drift(text)
    if errors:
        print(f"Found {len(errors)} error(s):")
        for e in errors:
            print(f"  - {e}")
    if warnings:
        print(f"Found {len(warnings)} violation(s):")
        for w in warnings:
            print(f"  - {w}")
    if not errors and not warnings:
        print(f"All {len(issues)} issue(s) passed validation.")

    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
