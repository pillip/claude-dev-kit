# Contributing to claude-kit

Thanks for your interest in contributing!

## Getting Started

1. Fork the repo and clone it
2. Run the test suite to verify your setup:
   ```bash
   python3 -m pytest
   ```

## Branch Strategy

- `main` is the default branch
- Create feature branches: `feature/<description>`
- Hotfixes: `hotfix/<description>`

## Commit Conventions

- Format: `type(scope): subject`
- Types: `feat`, `fix`, `docs`, `chore`, `refactor`, `test`, `ci`
- Example: `feat(sprint): add pipeline drain validation`

## Pull Request Process

1. Create a feature branch from `main`
2. Make changes with tests
3. Run `python3 -m pytest` and ensure all tests pass
4. Run `python3 scripts/gen_skills.py --dry-run` to verify skill templates are up to date
5. Open a PR with a clear title and description
6. Wait for CI checks to pass

### The issues validator

CI runs `scripts/validate_issues.py --board-parity issues.md` and fails on
an error. Errors: a `done` issue marked `Spec-Required: true` without a
readable `Spec:` file, a duplicate issue number, an unresolvable
section-style `PRD-Ref` or `References:` entry, and (because of the flag) an
issue registered in only one of `## Board` and `## Issue Detail`. Everything
else it prints is a warning. The class of every check and the reason for it
are in `CHECK_CLASSES` in the script (`docs/specs/SPEC-138.md`). When filing
an issue, add both the Board line and the detail section.

### The registry check

CI compares `issues.md` on the merge target with what the pull request's
merge would produce (`scripts/registry_regression.py`, ISSUE-143). It fails,
naming the issue and both values, when an issue is gone, a `Status` left
`done` or `drop`, a Board box went from `[x]` to `[ ]`, or a `Spec`, `PR`,
`Branch` or `GH-Issue` that was set is empty. That is what a branch with an
older copy of the file does when it is squash-merged. Fix it by taking the
target's lines into the branch. To run it locally, build the merge result
first (git 2.38 or newer); comparing `origin/main` with a branch that is
merely behind it reports records the merge would not touch:

```bash
git fetch origin main
tree=$(git merge-tree --write-tree origin/main HEAD)
git show origin/main:issues.md > /tmp/issues.target.md
git show "$tree:issues.md" > /tmp/issues.merged.md
python3 scripts/registry_regression.py /tmp/issues.target.md /tmp/issues.merged.md
```

## Code Style

- Follow the project's existing conventions
- Keep PRs focused: one issue = one PR

## Kept-Surface Criterion (SPEC-055)

Every new or substantially changed skill/agent states which bucket its value lives in.
This is the successor to ISSUE-034's kept-agent criterion; the evidence base is the
classification in `docs/evolution_audit.md`.

| Bucket | Value lives in | As models improve |
|---|---|---|
| **A — capability scaffolding** | teaching the model HOW: step-by-step technique, thinking scaffolds, craft tutorials, prompts duplicating native capability | depreciates — shrink, delete, or delegate to a runtime capability |
| **B — contract** | WHAT must exist: artifact schemas, invariants, postconditions, machine-parsed outputs | holds — strip the HOW wrapped around it |
| **C — verification core** | trust infrastructure: refute-first separate-context auditors, deterministic gates/validators, provenance contracts, state machines, hook enforcement | appreciates — invest |

Rules of thumb:

- **A-bucket additions need justification**: explain why the content cannot be expressed
  as a contract (B) or a deterministic check (C). "Current models get this wrong" is a
  valid reason — but then mark it as depreciating (same spirit as KIT-DEBT: name the
  trigger that lets it be deleted when models catch up).
- **Prefer the delegation idiom** (`probe → delegate → synthesize → audit → degrade`,
  see the README architecture section) over re-implementing a capability the Claude Code
  runtime already ships.
- **A checkable predicate belongs in a script, not in prose.** If your skill text asks
  the model to grep or verify something deterministic, promote it to a validator.

## Adding a New Agent

1. Create `agents/<name>.md` with frontmatter (name, description, tools, model)
2. Update `README.md` agent table if needed
3. State the agent's kept-surface bucket (and A-bucket justification, if any) in the PR description

## Adding a New Skill

1. Create `skills/<name>/SKILL.md.tmpl` with frontmatter and `{{PREAMBLE}}` token
2. Run `python3 scripts/gen_skills.py` to generate `SKILL.md`
3. Never edit `SKILL.md` directly -- always edit the `.tmpl` file
4. State the skill's kept-surface bucket (and A-bucket justification, if any) in the PR description

## Marking Tech Debt (KIT-DEBT)

When you intentionally defer a simplification or take a shortcut, mark it inline so it
becomes a *tracked* obligation instead of silent rot. Every marker must carry a
**ceiling** (the constraint that makes the shortcut acceptable today) and an
**upgrade trigger** (the condition that forces a revisit):

```python
# KIT-DEBT(ceiling=<=100 items, trigger=list grows unbounded or p95 > 50ms): linear scan; fine at current scale
```
```js
// KIT-DEBT(ceiling=single region, trigger=multi-region rollout): hardcoded endpoint
```

- A marker **without** `trigger=` is flagged `no-trigger` ("later means never") — avoid it.
- Harvest the ledger any time with `python3 scripts/debt_harvest.py` (use `--json` for tooling).
- `/review` runs this as a non-blocking advisory phase and surfaces no-trigger markers in the review notes.

## Running Tests

Install the dev extras first. When one is missing, the run ends with an
`environment not provisioned` section that names it, and the tests that need
it fail or skip. A fresh worktree needs this too: its `.venv` is created by
the first `uv run`, which installs no extras (ISSUE-140).

```bash
uv sync --all-extras           # or: pip install -e '.[dev]'
```

Run the suite with the interpreter the extras went into: `uv run pytest`
after `uv sync`, or `python3 -m pytest` after `pip install` into that
`python3`.

```bash
uv run pytest                  # all tests, in the project's .venv
python3 -m pytest              # all tests
python3 -m pytest -x           # stop on first failure
python3 -m pytest --tb=short   # shorter tracebacks
```
