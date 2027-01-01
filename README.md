# claude-kit

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://python.org)

Turn a PRD into shipped code you can trust without re-reading it. claude-kit is a **verification & delegation control plane** for Claude Code — it delegates work to the strongest runtime capability available, then makes the result trustworthy: deterministic gates, separate-context auditors, and provenance contracts around every artifact.

## Why claude-kit?

**Positioning: verification & delegation control plane.** The kit's bet is that AI productivity is bottlenecked not by the model but by trust. As frontier models get stronger, "can the model do it" stops being the question — "can you merge what it did without re-reading all of it" remains. Teaching the model *how* to work depreciates with every model release; verifying *what* it produced does not. So the kit delegates work to the strongest runtime capability available and concentrates on what survives model progress:

- **Runtime delegation**: when Claude Code ships a capability that does the job better (`/deep-research`, `/code-review`, `/security-review`), the kit probes for it and delegates instead of re-implementing it in prompts. Today: `/review`, `/brainstorm`, `/bizanalysis`. Flagged next: test execution (SPEC-019).
- **Verification layer**: results pass deterministic gates (checkpoint scripts, schema validators) — and where an LLM step could silently distort output, a refute-first auditor running in a **separate context** from the generator verifies it before anything is saved.
- **Durable artifacts as contracts**: `issues.md`, SPECs, and `sprint_state.md` are the interface between sessions, people, and models — append-only registries, schema-validated, lock-guarded for concurrent writes.
- **Structured pipeline**: every issue goes through spec (when required) → implement → review → ship, enforced structurally by the sprint state machine — not by instructions the model could skip.
- **Decision capture**: non-trivial issues require a SPEC (`/spec` → `docs/specs/SPEC-NNN.md`) — Problem / Options ≥2 / measurable Trade-offs / Decision / Rollback — validated by script before it counts.
- **Automatic feedback loops**: review findings create follow-up issues, test failures trigger root-cause analysis, preventable patterns become native-memory lessons recalled in later sessions.
- **Zero configuration**: install the plugin and all agents/skills/hooks/gates are ready.

In short: claude-kit doesn't try to make Claude Code smarter — it makes Claude Code's output **trustworthy and auditable at merge time**.

## Architecture — the delegation idiom

The kit's core pattern (SPEC-018/019), applied to every capability the runtime can own:

```
probe → delegate → synthesize → audit → degrade
```

1. **Probe** — `scripts/has_skill.py` checks whether the runtime exposes the capability (`/deep-research`, `/code-review`, `/security-review`). Runtime built-ins leave no filesystem trace, so "unknown" means attempt-and-degrade — never silently skip.
2. **Delegate** — the runtime skill does the work it does best; the kit stops re-implementing it in prompts.
3. **Synthesize** — a deterministic script (`synthesize_from_deep_research.py`, `synthesize_review_notes.py`) maps the runtime's output into the kit's fixed artifact contracts: findings never dropped, severities copied verbatim, uncovered sections rendered as a literal "no data" line instead of filled in.
4. **Audit** — where an LLM step could silently distort results, a refute-first auditor in a separate context (`research-auditor`, `synthesizer-auditor`) verifies the output against upstream — verbatim quotes, no scope changes, no silent drops — and a non-ok verdict **blocks the save**. Where the merge step is fully deterministic (`synthesize_review_notes.py`), unit tests own that guarantee instead.
5. **Degrade** — when the runtime capability is absent, a kit-internal fallback (source capture + claim validation, the degraded reviewer dimensions) keeps the artifact contract intact, and the run is telemetry-tagged as degraded.

Coverage today: `/review`, `/brainstorm`, `/bizanalysis`. Flagged next: test execution (SPEC-019). The criterion for everything else — what stays prompt, what becomes a contract, what becomes a deterministic check — is the three-bucket classification in `docs/evolution_audit.md` (SPEC-055).

## Overview

claude-kit takes a PRD (Product Requirements Document) as input and orchestrates AI agents to support the entire development lifecycle — from requirements analysis to code review and deployment.

**Core Principles:**
- **Platform-first**: never re-implement what a Claude Code runtime capability does better — probe and delegate (see the delegation idiom above)
- **GitHub-first**: Issues and PRs are the single source of truth
- **1 Issue = 1 PR**: Each issue maps to exactly one pull request
- **`issues.md` as SSOT**: Progress and completion are tracked by Status in this file
- **Skill orchestration**: Skills feed back into each other — review findings auto-create issues, shipped code triggers test gap detection, standalone skills register in the sprint ecosystem

## Core Use Cases

### 1. Build a product from scratch
```
/prd → /kickoff → /uiux → /sprint
# (optional pre-PRD: /brainstorm → /bizanalysis → /prd)
```
Start with an idea, validate it, write a PRD, generate planning docs, design the UI, and let the team-lead auto-implement everything.

### 2. Implement a single feature
```
/implement ISSUE-001 → /review ISSUE-001 → /ship ISSUE-001
```
Pick an issue from `issues.md`, implement it with TDD, review with security audit, and merge.

### 3. Run a full sprint
```
/sprint
```
Team-lead picks up all ready issues, implements them in parallel, reviews each PR, ships merged code, and auto-creates follow-up issues from review findings.

### 4. Fix a bug
```
/diagnose "TypeError in auth.py line 42" → /review ISSUE-NNN → /ship ISSUE-NNN
```
Trace the root cause, apply a minimal fix with regression test, review, and ship. When `issues.md` exists, `/diagnose` registers the work there as `ISSUE-NNN`, the id `/review` and `/ship` both take; without `issues.md` it registers nothing.

### 5. Improve test coverage
```
/testgen src/auth/
```
Scan for missing or hollow tests, generate unit/integration/E2E tests, and create a PR.

### 6. Analyze an existing codebase
```
/scan
```
Reverse-engineer docs from code: architecture, requirements, test plan, and improvement issues — then feed into `/sprint` or `/implement`.

### 7. Add a feature to an existing product
```
/issue "Add Stripe payment processing with subscription tiers, billing page, and invoice history"
```
Auto-detects that this spans multiple screens/modules, estimates issue count, updates planning and design docs incrementally (append-only), and creates a batch of implementation issues with dependencies.

### 8. Maintain and evolve
```
/refactor src/legacy_module.py    # Improve code structure
/migrate "Django 5.0"             # Upgrade dependencies
/devops "github-actions"          # Set up CI/CD
```

## Workflow

**New project:**
```
/prd → /kickoff → /uiux → /sprint
# (optional pre-PRD: /brainstorm → /bizanalysis → /prd)
```

**Existing codebase (no PRD):**
```
/scan → /sprint
```

**Single issue:**
```
/implement ISSUE-001 → /review ISSUE-001 → /ship ISSUE-001
```

**Add a feature to existing product:**
```
/issue "feature description" → /sprint (or /implement per issue)
```

> **Optional pre-PRD**: `/brainstorm` (Socratic exploration) and `/bizanalysis` (market + SWOT) are stand-alone primitives, not part of the default flow. If your idea is clear, start from `/prd`. These exist for the case where you genuinely don't know what to build yet.
> `/uiux`, `/mobile-uiux`, and `/desktop-uiux` are optional for UI projects. Backend/CLI projects go directly from `/kickoff` to `/sprint`.
> `/sprint` auto-orchestrates multiple issues. For a single issue, use `/implement` directly.
> `/scan` is for existing codebases without a PRD. It reverse-engineers planning docs from code.

### Skill Orchestration

Skills automatically feed into each other within `/sprint`:

```
implement → developer reports Discovered Findings
         → team-lead invokes planner to create follow-up issues

review   → review_notes.md with severity-classified findings
         → team-lead triages Critical/High findings → auto-creates issues

ship     → post-ship test gap scan
         → team-lead auto-triggers /testgen for uncovered files

test failure → team-lead runs /diagnose for root cause analysis
            → diagnosed fix applied before retry

review lessons (native memory) → recurring high-impact patterns recalled next session
                  → team-lead creates preventive issues via planner
```

Standalone skills (`/testgen`, `/diagnose`, `/refactor`) register their work in `issues.md` when it exists, so team-lead can track all work in `sprint_state.md`.

### Decision Tree — Which skill should I use?

```
START
 │
 ├─ No PRD yet?
 │   └─ YES → /prd
 │   └─ (optional pre-PRD: direction unclear → /brainstorm → /bizanalysis → /prd)
 │
 ├─ PRD exists but no planning docs?
 │   └─ YES → /kickoff PRD.md
 │
 ├─ Planning docs ready, project has UI?
 │   ├─ Web → /uiux
 │   ├─ Mobile → /mobile-uiux
 │   ├─ Desktop → /desktop-uiux
 │   └─ Have Figma design → /figma2proto [--mobile|--desktop] <URLs>
 │
 ├─ Want to add a feature or issues to an existing product?
 │   ├─ Small (single task) → /issue "description" (creates 1 issue)
 │   └─ Medium (multi-screen/module) → /issue "feature description" (auto-detects batch mode, creates multiple issues)
 │
 ├─ Multiple issues to implement?
 │   ├─ YES → /sprint (team-lead auto-orchestrates)
 │   └─ Single issue → /implement ISSUE-001
 │
 ├─ PR is ready for review?
 │   └─ YES → /review ISSUE-001 → /ship ISSUE-001
 │
 ├─ Bug occurred?
 │   └─ YES → /diagnose "error description"
 │
 ├─ Dependency/runtime upgrade?
 │   └─ YES → /migrate "target"
 │
 ├─ Code structure needs improvement?
 │   └─ YES → /refactor path/to/module
 │
 ├─ Tests are insufficient?
 │   └─ YES → /testgen [path] (full scan or specific path)
 │
 ├─ CI/CD, Docker, deployment setup?
 │   └─ YES → /devops "target"
 │
 └─ Existing codebase, no PRD?
     └─ YES → /scan → /sprint or /implement
```

| Skill | Description | Outputs |
|-------|-------------|---------|
| `/brainstorm [idea]` | Interactive brainstorming via Socratic dialogue | `docs/brainstorm_notes.md` |
| `/bizanalysis [idea]` | Business viability analysis with market research | `docs/business_analysis.md` |
| `/prd [path]` | Create or update a PRD via interactive conversation | `PRD.md` (or specified path) |
| `/kickoff PRD.md` | Analyze PRD and generate planning docs | `docs/requirements.md`, `docs/ux_spec.md`, `docs/architecture.md`, `issues.md`, `docs/test_plan.md`, `STATUS.md` |
| `/issue [description]` | Create issues (single or batch) from natural language + auto-update planning and design docs | `issues.md`, `STATUS.md`, related `docs/*.md` |
| `/uiux [PRD.md]` | Design philosophy + design system + HTML/CSS prototype | `docs/design_philosophy.md`, `docs/design_system.md`, `docs/wireframes.md`, `docs/interactions.md`, `prototype/` |
| `/mobile-uiux [PRD.md]` | Mobile design system + React Native (Expo) prototype | `docs/design_philosophy.md`, `docs/design_system_mobile.md`, `docs/wireframes_mobile.md`, `docs/interactions_mobile.md`, `prototype-mobile/` |
| `/desktop-uiux [PRD.md]` | Desktop design system + Electron prototype | `docs/design_philosophy.md`, `docs/design_system_desktop.md`, `docs/wireframes_desktop.md`, `docs/interactions_desktop.md`, `prototype-desktop/` |
| `/figma2proto [--mobile\|--desktop] <URLs>` | Fetch Figma design via API and generate complete design deliverable (prototype + docs) | `prototype/`, `docs/design_system.md`, `docs/design_philosophy.md`, `docs/wireframes.md`, `docs/interactions.md`, `docs/copy_guide.md` |
| `/sprint` | Auto-orchestrate multiple issues via team-lead | `docs/sprint_state.md`, `STATUS.md` |
| `/implement ISSUE-001` | Implement a single issue + create GH Issue/PR | Code, tests, PR (`Closes #N`) |
| `/review ISSUE-001` | Senior review + security audit + UI review + design audit + a11y audit on PR | `docs/review_notes.md`, `docs/ui_review_notes.md`, `docs/design_audit.md`, `docs/a11y_audit.md` |
| `/ship` | Merge PR + update docs/changelog + test gap advisory | `CHANGELOG.md`, `STATUS.md` updated |
| `/diagnose [error]` | Analyze a bug and propose a targeted fix | Diagnosis + fix |
| `/migrate [target]` | Plan and execute a migration | Migration plan + updated code/config |
| `/refactor [path]` | Improve code structure without changing behavior | Refactored code |
| `/testgen [path]` | Scan for missing/hollow tests and generate unit/integration/E2E tests | Generated tests, PR |
| `/scan` | Reverse-engineer docs from existing codebase | `docs/prd_digest.md`, `docs/requirements.md`, `docs/architecture.md`, `docs/test_plan.md`, `issues.md`, `STATUS.md` |
| `/devops [target]` | Set up CI/CD, Dockerfiles, deployment configs | Infrastructure files |
| `/careful` | Activate destructive command warnings for current session | Safety guardrail |
| `/freeze` | Block file edits outside a specified directory boundary | Safety guardrail |
| `/guard` | Activate both careful + freeze modes | Safety guardrail |

## Requirements

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) — CLI, desktop app, or IDE extension
- macOS / Linux
- Python 3.11+
- Git
- [GitHub CLI](https://cli.github.com/) (`gh`) — authenticated

## Installation

claude-dev-kit ships as a Claude Code **plugin marketplace** (`.claude-plugin/marketplace.json`).

### 1. Install the plugin

Inside a Claude Code session:

```bash
# Add the marketplace (the repo itself), then install the plugin
/plugin marketplace add pillip/claude-dev-kit
/plugin install claude-dev-kit@claude-dev-kit
```

Or from a shell (same effect, scriptable):

```bash
claude plugin marketplace add pillip/claude-dev-kit
claude plugin install claude-dev-kit@claude-dev-kit          # --scope user|project|local
```

**Namespacing:** plugin skills are namespaced by plugin name — e.g. `/claude-dev-kit:implement`, `/claude-dev-kit:review`. This is mandatory for plugins (it prevents cross-plugin collisions).

**Script resolution:** kit helper scripts (checkpoints, worktree wrappers) resolve through `${CLAUDE_PLUGIN_ROOT}`, which Claude Code substitutes into skill text at load time — no files are copied into your project, and the absolute prefix keeps working from inside worktrees.

### 2. Install user tools (optional)

Installs the status line script to `~/.claude/kit/bin/`. Run once per machine (needs a clone of this repo):

```bash
bash scripts/install_user.sh
```

> **Migrating from the retired submodule installer?** The symlink-based project installer was removed after the plugin path reached parity (ISSUE-027). Remove the old symlinks from your project's `.claude/agents/`, `.claude/skills/`, and `.claude/hooks/`, drop the `.claude-kit` submodule if you no longer need it, and install the plugin as above. Skill names gain the `/claude-dev-kit:` prefix.

### 3. Verify gh authentication

```bash
gh auth status
```

If not authenticated, run `gh auth login`.

## Team-scale usage

The kit assumes **the repo IS the team boundary**. Two adoption patterns cover the common shapes — and there is deliberately no separate "team layer."

### Pattern (a) — Monorepo

The common pattern. One repo holds all team work; the kit is installed once as a plugin.

- **Engineering team**: services live under `services/<name>/` subdirectories. Each service worktree is created from the repo root via `scripts/worktree.sh`. Shared state (`issues.md`, `STATUS.md`, `sprint_state.md`) sits at the root.

```
~/work/my-team/                       # team boundary == repo boundary
├── .claude/
├── issues.md, STATUS.md
├── docs/                             # shared knowledge
├── services/auth/                    # one git checkout
├── services/gateway/                 # ...
│   └── ...
```

### Pattern (b) — Virtual monorepo wrapper (polyrepo teams)

When services genuinely cannot be in one repo (independent release cadence, vendor isolation, etc.), wrap them. A top-level **wrapper directory** is itself a git repo holding shared kit state (`issues.md`, `STATUS.md`, `docs/`) at its root — the kit itself is installed once as a plugin, not vendored into the repo; each independent service repo lives as an immediate subdirectory and is gitignored from the wrapper.

```
~/work/my-team/                       # wrapper = git repo
├── .git/
├── .gitignore                        # auth-service/, gateway-service/, ...
├── .claude/                          # project settings/hooks at wrapper root
├── issues.md, STATUS.md, sprint_state.md
├── docs/
├── auth-service/                     # independent git repo (gitignored)
├── gateway-service/                  # independent git repo (gitignored)
└── payments-service/                 # independent git repo (gitignored)
```

Per-service work routes to the right subdirectory; kit state stays at the wrapper root. Code-level support for this layout (Target-Service field, `worktree.sh --service` flag, wrapper-root detection in `flock_edit.sh`) is tracked as ISSUE-008 — gated on telemetry signal that polyrepo friction is real before we ship the helpers.

### Why no separate "team layer"

A separate layer would add concepts (a new manifest type, a new install scope) without adding capability:
- **Polyrepo collaboration** uses the wrapper pattern above. The wrapper directory IS the team boundary.

Adding a "team layer" would raise the onboarding cost (more concepts to learn, more install steps) for zero new capability over what the existing monorepo + wrapper model already provides. **This decision is intentional, not a transitional state.** Documented here so contributors don't re-propose it.

## Usage

### Brainstorm — Explore ideas interactively

```
/brainstorm [idea description]
```

Starts a Socratic dialogue to help you explore a vague idea, define the problem space, and converge on a concrete direction. The Existing Landscape section is research-gated per the delegation idiom: delegated to runtime `/deep-research` when available (degraded path: local source snapshots + verbatim-quote validation), rendered by a deterministic synthesizer, and audited refute-first before saving — no landscape claims from training-data memory. Output: `docs/brainstorm_notes.md`.

### Business Analysis — Validate business viability

```
/bizanalysis [idea description]
```

Conducts a structured business analysis: market research, competitive landscape, SWOT analysis, and Go/Pivot/No-Go recommendation. Market, competitive, pricing, and risk dimensions follow the delegation idiom — runtime `/deep-research` when available, degraded capture+validate path otherwise; every quantitative claim carries a `Source:` line backed by a verbatim quote, and a separate-context auditor blocks the save on dropped or distorted claims. Sections without evidence render a literal "no data" line instead of a paraphrase. Reads `docs/brainstorm_notes.md` if it exists for context. Output: `docs/business_analysis.md`.

### PRD — Co-write a PRD interactively

```
/prd [output-path]
```

Starts an interactive conversation to help you create or update a PRD. If the file already exists, the agent reads it, summarizes the current state, and asks what you want to change — then produces an updated version with a diff summary. If the file doesn't exist, it guides you from scratch by asking about missing sections (goals, target users, requirements, etc.). Output follows the `docs/example_prd.md` format. Default output: `PRD.md`.

### Kickoff — Generate project plan

```
/kickoff PRD.md
```

Reads the PRD and runs a team of subagents to generate planning documents:
- `requirement-analyst` → `docs/requirements.md`
- `ux-designer` → `docs/ux_spec.md`
- `architect` → `docs/architecture.md`
- `data-modeler` → `docs/data_model.md`
- `planner` → `issues.md`
- `qa-designer` → `docs/test_plan.md`

### UI/UX — Design and prototype

```
/uiux [PRD.md]
```

Requires `/kickoff` outputs. Conducts a Design Interview to establish the project's unique design direction, then performs reference research to generate a differentiated design system. Builds on `docs/ux_spec.md` and `docs/requirements.md` to produce:

1. **Design Philosophy** (`docs/design_philosophy.md`) — Named aesthetic direction with visual philosophy
2. **Design System** (`docs/design_system.md`) — Colors, typography (Google Fonts), spacing, components as CSS custom properties
3. **Wireframes** (`docs/wireframes.md`) — Screen layouts with responsive breakpoints
4. **Interaction Spec** (`docs/interactions.md`) — User flows, state machines, animations
5. **HTML/CSS Prototype** (`prototype/`) — Self-contained, opens via `file://` in any browser

The skill applies [Anthropic's frontend-design guidelines](https://claude.com/blog/improving-frontend-design-through-skills) to avoid generic "AI slop" aesthetics — no Inter fonts, no purple gradients, no cookie-cutter layouts. Every design choice is intentional and driven by the product's identity.

### Mobile UI/UX — Design and prototype for mobile

```
/mobile-uiux [PRD.md]
```

Requires `/kickoff` outputs. Like `/uiux` but for React Native (Expo) mobile apps. Conducts a Design Interview to establish the project's unique design direction, then performs reference research to generate a differentiated mobile design system. If `docs/design_philosophy.md` already exists (from `/uiux`), reuses it with user confirmation; otherwise generates it from scratch. Produces design philosophy, mobile-specific design system, wireframes with thumb zone considerations, and a runnable Expo prototype.

### Desktop UI/UX — Design and prototype for desktop

```
/desktop-uiux [PRD.md]
```

Requires `/kickoff` outputs. Like `/uiux` but for Electron desktop apps. Conducts a Design Interview with an additional "Desktop Identity" question (native OS integration vs distinct branded identity). If `docs/design_philosophy.md` already exists (from `/uiux` or `/mobile-uiux`), reuses it with user confirmation; otherwise generates it from scratch. Produces desktop-specific design system with keyboard shortcuts, window chrome specs, and multi-window configurations, plus an Electron prototype with main/preload/renderer separation.

### Figma to Prototype — Design from existing Figma

```
/figma2proto https://www.figma.com/design/ABC123/MyProject?node-id=42-1234
/figma2proto --mobile https://...?node-id=42-5678 https://...?node-id=42-9012
/figma2proto --desktop https://...?node-id=42-3456
```

Fetches design data from Figma via API and generates the **same complete deliverable** as `/uiux` — prototype, design system, design philosophy, wireframes, interactions, and copy guide. The Figma design is treated as the source of truth: the design philosophy is reverse-engineered from the design (not invented), and interactions/copy that Figma can't express are filled in by asking the user. Supports web (default), mobile (`--mobile` → React Native prototype), and desktop (`--desktop`). Requires `FIGMA_TOKEN` environment variable.

### Issue — Create issues and update planning/design docs

```
/issue "description"
```

Creates issues from a natural language description and auto-updates related planning and design docs. Operates in two modes:

- **Single-issue mode**: For small tasks (one module, one screen). Creates 1 issue, updates affected docs.
- **Batch mode**: For medium-sized features spanning multiple modules/screens. Auto-detects scope, estimates issue count (3–8), and creates multiple issues with dependencies via the planner agent in append mode.

When design docs exist (`design_philosophy.md`, `wireframes.md`, etc.), the skill also detects and incrementally updates them — appending new screens to wireframes, new flows to interactions, new components to the design system, and new copy entries. Design philosophy is read-only; if a conflict is detected, the skill warns and suggests running `/uiux`.

### Test Generation — Fill test gaps

```
/testgen [path]
```

Scans source files for missing or hollow tests (empty functions, no assertions). Detects unit, integration, and E2E gaps by cross-referencing `docs/test_plan.md` critical flows. Generates tests with real assertions and creates a PR. When `issues.md` exists, registers the work as an issue in the sprint ecosystem.

### Sprint — Auto-orchestrate multiple issues

```
/sprint
```

Runs a phase-based sprint loop: each iteration reads `sprint_state.md`, picks the highest-priority phase (ship first, review second, implement last), and dispatches the team-lead agent for that single phase. This structural enforcement guarantees every issue completes the full implement → review → ship pipeline — no phase gets skipped. Includes automated feedback loops: review findings create follow-up issues, test failures trigger /diagnose, and shipped code gets test gap detection.

### Spec — Capture a design decision

```
/spec [ISSUE-NNN]
```

Writes a tech spec to `docs/specs/SPEC-NNN.md` capturing the decision behind a non-trivial feature before code is written: Problem, at least 2 Options with measurable trade-offs, Decision, and Rollback. When linked to an issue, updates the issue's `Spec:` field in `issues.md`; with no argument, creates an ad-hoc SPEC at the next free number. Sprint mode runs it automatically via the `/implement` Phase 0 spec gate for issues flagged `Spec-Required: true`.

### Implement — Build an issue

```
/implement ISSUE-001
```

1. Reads issue spec from `issues.md`
2. Creates GH Issue if missing
3. Creates branch → implements → tests → commits → pushes
4. Creates PR with `Closes #<issue_number>` in body
5. Updates `issues.md` metadata

### Review — Code review

```
/review ISSUE-001
```

Runs the delegation idiom end to end: the correctness pass is delegated to runtime `/code-review` and the security pass to `/security-review` when available (degraded path: the kit's reviewer agent per dimension), then kit-distinctive checks layer on top — minimality/over-engineering, Figma fidelity gates, UI review, design audit, and accessibility audit. A deterministic synthesizer merges everything into `docs/review_notes/<ISSUE>.md` with **Code Review** and **Security Findings** sections, severities preserved verbatim, findings never dropped — it is the SSOT consumed by `/ship` and `/sprint`, never edited by hand. Applies only minimal fixes; larger changes are proposed as follow-up issues.

### Ship — Deploy

```
/ship ISSUE-001
```

Verifies tests pass, updates documentation, merges the PR, and reports test coverage gaps in shipped code with suggestions to run `/testgen`.

### Diagnose — Analyze and fix bugs

```
/diagnose [error description or file path]
```

Traces an error from stack trace or reproduction steps back to the root cause, proposes a minimal fix, and runs tests to confirm no regressions.

### Migrate — Upgrade dependencies or runtime

```
/migrate [target, e.g. "Django 5.0" or "Python 3.12"]
```

Scans the codebase for impact, generates a step-by-step migration plan with rollback instructions, and applies changes incrementally with test verification.

### Refactor — Improve code structure

```
/refactor [file or module path]
```

Identifies code smells, proposes prioritized refactorings, and applies them one at a time while running tests after each step. Never changes observable behavior.

### Scan — Reverse-engineer docs from existing codebase

```
/scan
```

Analyzes an existing codebase (no PRD required) and generates planning documents. The dedicated `codebase-scanner` builds the scan context, then the shared /kickoff domain agents run in **evidence mode** (selected by the literal `Mode: evidence` line in their prompts — never inferred from context):
- `codebase-scanner` — 4-pass analysis (identity, architecture, requirements, quality)
- `requirement-analyst` → `docs/requirements.md` (CONFIRMED/INFERRED requirements)
- `architect` → `docs/architecture.md` (as-is architecture)
- `data-modeler` → `docs/data_model.md` (conditional, only if DB detected)
- `qa-designer` → `docs/test_plan.md` (coverage gaps, risk matrix)
- `planner` → `issues.md` (improvement issues from observations)

Output is compatible with `/sprint` and `/implement` — scan a codebase, then start working on improvement issues immediately.

### DevOps — Set up infrastructure

```
/devops [target, e.g. "github-actions", "docker", "compose"]
```

Creates or updates Dockerfiles, docker-compose configs, GitHub Actions workflows, and deployment scripts.

### Safety Guardrails

```
/careful    # Warn before destructive commands (rm -rf, git reset --hard, etc.)
/freeze     # Block edits outside a specified directory
/guard      # Both careful + freeze combined
```

Session-scoped safety modes for working in sensitive environments or scoping edits to a specific module.

## Agents

**Core engineering agents.** Agents **inherit the session model** (no `model:` pins — ISSUE-030): whatever model your session runs, subagents run it too, so the kit never caps agent quality below the model you chose. Per-agent cost/depth is tuned with **effort tiers** instead — `high`/`xhigh` for judgment and creation, `low`/`medium` for structured extraction (`xhigh` auto-falls-back on models that cap at `high`).

> **Deterministic deployments:** to pin agent behavior for production use, set the model once at the session/project level (`model` in `.claude/settings.json`, or `claude --model <alias>`) — one control point instead of the old per-agent pins. All inherit-agents follow it.

| Agent | Effort | Role | Tools |
|-------|-------|------|-------|
| `requirement-analyst` | medium | Extract requirements from PRD; evidence mode (/scan) reverse-engineers them from code and tests | Read, Glob, Grep, Write, Edit |
| `ux-designer` | high | Create UX spec (v0: spec only) | Read, Glob, Grep, Write, Edit |
| `uiux-developer` | xhigh | Design philosophy + design system + HTML/CSS prototype | Read, Glob, Grep, Write, Edit, Bash, WebSearch |
| `mobile-uiux-developer` | xhigh | Mobile design system + React Native (Expo) prototype | Read, Glob, Grep, Write, Edit, Bash, WebSearch |
| `desktop-uiux-developer` | xhigh | Desktop design system + Electron/Tauri prototype | Read, Glob, Grep, Write, Edit, Bash, WebSearch |
| `figma-converter` | medium | Convert Figma exports to clean prototype HTML with design tokens | Read, Glob, Grep, Write, Edit, Bash |
| `architect` | xhigh | Design software architecture; evidence mode (/scan) documents the as-is architecture | Read, Glob, Grep, Write, Edit |
| `data-modeler` | xhigh | Design schemas, indexes, migrations, query patterns; evidence mode (/scan) extracts the as-is schema | Read, Glob, Grep, Write, Edit |
| `planner` | xhigh | Break work into issues + convert review findings to issues; evidence mode (/scan) derives improvement issues from scan observations | Read, Glob, Grep, Write, Edit |
| `issue-writer` | medium | Natural language → issue creation + planning/design docs update | Read, Glob, Grep, Write, Edit, Bash |
| `qa-designer` | high | Design test strategy and cases; evidence mode (/scan) audits existing coverage and gaps | Read, Glob, Grep, Write, Edit |
| `team-lead` | xhigh | Sprint phase executor — receives one phase (implement/review/ship), executes it, returns | Read, Glob, Grep, Write, Edit, Bash, Task, Skill |
| `developer` | xhigh | Implement code + GH Issue/PR + report discovered findings | Read, Glob, Grep, Write, Edit, Bash |
| `test-generator` | high | Generate missing unit/integration/E2E tests | Read, Glob, Grep, Write, Edit, Bash |
| `reviewer` | xhigh | Senior code review + security audit | Read, Glob, Grep, Edit, Bash, Write |
| `ui-reviewer` | high | UI review — state coverage, copy, tokens, a11y | Read, Glob, Grep, Edit, Bash, Write |
| `design-auditor` | high | Design system audit — token consistency, component completeness | Read, Glob, Grep |
| `a11y-auditor` | medium | WCAG 2.1 AA accessibility audit | Read, Glob, Grep, Write, Edit, Bash |
| `research-auditor` | medium | Separate-context refute-first audit of degraded-path research claims against captured source snapshots | Read, Grep |
| `synthesizer-auditor` | medium | Separate-context refute-first audit that /deep-research claims survive into rendered kit output unaltered | Read, Grep |
| `codebase-scanner` | low | Analyze existing codebase in 4 passes (identity, architecture, requirements, quality) | Read, Glob, Grep |
| `design-scanner` | medium | Extract the design system a codebase already ships — tokens, scales, Signature Move — with file:line provenance | Read, Glob, Grep |

## Roadmap

The roadmap serves the verification & delegation story (SPEC-055). Telemetry → eval → cumulative learning memory are the **measurement arm** of the control plane — how the kit proves its gates work and learns new ones. Alongside them: expanding the delegation idiom to the next flagged capability (test execution, SPEC-019) and promoting prose checkpoints into deterministic gates (`docs/evolution_audit.md` roadmap). Each issue ships as its own SPEC + PR; no dates committed.

- **ISSUE-001 — Run telemetry**: every agent invocation, tool call, and phase emits a JSONL trace event so lead time, retry rate, and finding density can be measured without touching agent prompts.
- **ISSUE-002 — Workflow eval gate**: LLM-as-judge scoring of `review_notes.md` against the PR diff. Non-blocking advisory at first; data feeds future thresholds.
- **ISSUE-033 — Native-memory learning loop** (supersedes ISSUE-003): `/review` records preventable patterns as **review lessons in Claude Code native memory** (one fact per entry + `MEMORY.md` index), auto-recalled into later sessions. Separate-context subagents receive relevant lessons injected by the calling skill (subagents get no auto-recall). Replaces the never-used `docs/review_lessons.md` registry.
- **ISSUE-008 — Virtual monorepo wrapper code support**: per-service routing helpers + wrapper-root detection. Gated on telemetry signal (ISSUE-001) that polyrepo teams actually hit friction.

Recently shipped (Cluster C + D this session): `/spec` skill + Spec-Required metadata (ISSUE-006), `/implement` Phase 0 spec gate (ISSUE-007), Pilot Gate hardening — neutral observation + separate-context critic + specificity + auto-cycle (ISSUE-010), Kill WebFetch reference fabrication (ISSUE-011), Reference Anchor tuning to 2–3 cues + literal_quote (ISSUE-012), `design-auditor` / `ui-reviewer` scope split (ISSUE-013). See `docs/specs/` for each SPEC.

## Project Structure

```
claude-dev-kit/
├── agents/                  # Core engineering agents
├── skills/                  # Core engineering / design / safety skills (23)
│   ├── brainstorm/SKILL.md
│   ├── bizanalysis/SKILL.md
│   ├── prd/SKILL.md
│   ├── kickoff/SKILL.md
│   ├── issue/SKILL.md
│   ├── uiux/SKILL.md
│   ├── figma2proto/SKILL.md    # Convert Figma exports to prototype
│   ├── mobile-uiux/SKILL.md
│   ├── desktop-uiux/SKILL.md
│   ├── scan/SKILL.md        # Reverse-engineer docs from existing codebase
│   ├── sprint/SKILL.md
│   ├── implement/SKILL.md
│   ├── review/SKILL.md
│   ├── ship/SKILL.md
│   ├── diagnose/SKILL.md
│   ├── migrate/SKILL.md
│   ├── refactor/SKILL.md
│   ├── testgen/SKILL.md
│   ├── devops/SKILL.md
│   ├── careful/SKILL.md     # Safety guardrail: destructive command warnings
│   ├── freeze/SKILL.md      # Safety guardrail: edit boundary enforcement
│   └── guard/SKILL.md       # Safety guardrail: careful + freeze combined
├── templates/               # Core document templates (26)
├── project/                 # Files installed into target project
│   └── .claude/
│       ├── hooks/agent_state.py
│       └── settings.snippet.json
├── scripts/                 # Utility scripts
│   ├── install_user.sh      # Status line install (user scope; project install is /plugin)
│   ├── gen_skills.py        # Template → SKILL.md generator
│   ├── preambles.py         # Tiered preamble injection
│   ├── validate_issues.py   # issues.md validator (errors vs warnings: SPEC-138)
│   ├── registry_regression.py # Refuses a merge that moves an issues.md record backwards
│   ├── verify_checkpoint.py # Skill phase checkpoint verification
│   ├── verify_gates.py      # Platform gate engine (e2e-web, e2e-mobile, api, load, …)
│   ├── gate_server.sh       # Server lifecycle wrapper for e2e/api gates
│   ├── checkpoint.sh        # Wrapper: resolve repo root + run verify_checkpoint.py
│   ├── worktree.sh          # git worktree lifecycle (create/path/remove/root)
│   ├── wt_setup.sh          # Wrapper: worktree create + freeze marker in one step
│   ├── wt_cleanup.sh        # Wrapper: safe cd-to-root + worktree remove
│   ├── registry_edit.sh     # Wrapper: flock_edit on main-rooted registry files
│   └── flock_edit.sh        # file-lock wrapper for shared files
├── user/                    # User-level tools
│   └── kit/bin/cc-statusline.py
├── tests/                   # Tests
├── docs/                    # Kit documentation
│   └── PRD_agent_system_v0.md
└── README.md
```

## Platform Gates

`/implement` and `/ship` automatically run platform-specific test gates via
`scripts/verify_gates.py`. Gates are detected from the project layout —
no manual wiring required if you use the default conventions.

| Gate          | Detected when…                                                                                  | Default blocking |
|---------------|-------------------------------------------------------------------------------------------------|------------------|
| `unit`        | `tests/` directory or `test_*.py` / `*.test.ts` / `*.spec.ts` files exist                       | yes              |
| `integration` | an **api** platform is detected (see the `api` row) — NOT `tests/integration/`, which `detect_platforms` never reads | yes              |
| `e2e-web`     | `playwright.config.*` exists or `package.json` lists React/Vue/Svelte/Next/Angular/Nuxt         | yes              |
| `e2e-mobile`  | `app.json` / `android/` / `ios/` exists or `package.json` lists `react-native`                  | yes              |
| `api`         | `openapi.{yaml,json}` exists or `pyproject.toml` lists FastAPI/Flask/Django (or Express in JS)  | yes              |
| `load`        | Always scheduled; runs only if a root `locustfile.py` or a `*.k6.js` anywhere in the project's own source exists | **no** (warn)    |

**Mobile e2e: Maestro flows (ISSUE-146 / SPEC-146).** `e2e-mobile` picks its
runner from the flows in the project, and `implement/tests-written` accepts the
same files — both go through `scripts/mobile_e2e.py`, which is the single
definition of "a Maestro flow":

- A flow is a `*.yaml` / `*.yml` under an `e2e/`, `.maestro/` or `maestro/`
  directory **anywhere in the project**, matched case-insensitively (`E2E/`
  counts — macOS is case-insensitive, and the exclusion list folds case for the
  same reason, so an Xcode `Build/` does not) — including a monorepo's `apps/mobile/e2e/` —
  whose **header declares `appId:`** as Maestro requires (the document before
  the first `---`; `appId : x` and `"appId": x` count, a comment does not), and
  **not** under `node_modules/`, `vendor/`, `.venv/`, `dist/` or another
  non-project directory, and **not** a symlink pointing outside the
  repository. The content check is what keeps `.maestro/config.yaml`,
  `e2e/fixtures/*.yaml`, `e2e/docker-compose.yaml` and a CI workflow out; the
  exclusion is what stops a dependency's own flow from satisfying the
  checkpoint. `_detect_mobile_framework` previously globbed `e2e/*.yaml` at the
  top level only, so `.maestro/chat.yaml` and `e2e/flows/chat.yaml` were not
  detected at all, and `maestro test` was pointed at the literal `e2e/` — both
  now come from the oracle.
- For a `Platform: mobile`, `UI: true` issue, a flow satisfies `tests-written`
  — but only if it carries an assertion command (`assertVisible`, `assertNotVisible`, `assertTrue`, `assertNoDefectsInScreenshot`, `assertWithAI`, `extendedWaitUntil`, `scrollUntilVisible`). A launch-only flow
  fails like a test function with no `expect`. This is a command-NAME check,
  not semantic validation: a flow asserting something always true passes,
  as a literal behind a name (`const t = true; expect(t).toBe(true)`) does in
  TypeScript (SPEC-149).
- A JS/TS test file is refused when it consists of nothing but imports,
  `require` bindings, comments, `describe` wrappers and empty tests
  (`test('x', () => {})`, or a body of only comments), with at least one
  test. That covers an empty test under `import { test, expect }`, after
  `// TODO expect` or titled "should render", which the word search passed.
  Any other statement, such as a test that does something, a hook, a helper
  call, a `const`, a `test.each` or an import of anything but a known test
  library (a local module or workspace package can register tests or supply
  fixtures), keeps the word search's verdict,
  as before. Only the implement gates apply this, to the branch's own files
  and only when its delta has a merge base; `review/test-quality`, which
  reads every test file in the worktree, does not (ISSUE-177).
  Tests: `tests/test_js_assertion_in_code.py`.
- The same refusal covers a test whose body holds only expectations over
  literals: `expect(true).toBe(true)`, `expect(1 + 1).toBe(2)`,
  `expect([]).toEqual([])`, `assert.equal(1, 1)`. A literal is a keyword
  constant, a number, a string, an array of those, or arithmetic,
  comparison or logic between them, and the matcher must be one of jest's,
  vitest's or chai's built-in comparisons. One identifier, call, regex or
  unknown matcher anywhere in the statement and the file keeps its verdict, so a literal behind a name
  (`const t = true; expect(t).toBe(true)`) is not refused. Beside a real
  test file in the same delta, a literal-only file is not counted and does
  not fail the gate, and RED leaves it out of the scope it hands the
  runner. Measured on 6673
  JS/TS test files: 29 refused, all copies of 3 placeholder files, none in
  a project's own source (ISSUE-149, `docs/specs/SPEC-149.md`).
  Tests: `tests/test_js_literal_expectations.py`.
- A JS/TS test that runs code and asserts nothing
  (`test('x', () => { render(1) })`) passes this check when the file has any
  assertion word. RED reads the run, not each test: it refuses such a test
  only when every test in the branch's scope passes before the
  implementation (the code it calls exists as a stub that returns). A
  missing import, a stub that throws, or any other failing test in scope
  makes the run fail, and RED certifies it; after the implementation it
  passes asserting nothing (ISSUE-183, `docs/specs/SPEC-183.md`). Tests:
  `tests/test_js_no_assert_boundary.py`, whose RED cases run on real vitest
  only when `KIT_VITEST_NODE_MODULES` is set.
- A flow that only `runFlow:`s into a subflow counts: its assertions live in
  a file that may already be on the base branch, which this checkpoint cannot
  see. An assertion nested under `repeat:`, `retry:` or `when:` counts too — any
  `- assertVisible:` command item does, at any indentation.
- A non-asserting flow is a FAILURE only when a flow is the evidence being
  relied on. A branch that also carries a real Playwright spec, a Detox test or
  a Python test is not blocked because it happened to touch `e2e/`; the
  uncounted flow is named in the output instead.
- On any other `Platform`, a flow does **not** satisfy the rule, and the
  refusal names the `Platform` it read. For `Platform: desktop` there is no
  e2e gate at all (`GATE_REGISTRY` has `e2e-web` and `e2e-mobile`), so the e2e
  requirement is a WARN there for the same reason as a disabled gate.
- When `docs/test_plan.md`'s Gate Overrides disable the issue's platform e2e
  gate, the e2e requirement becomes a **WARN** naming that override — demanding
  a file no gate will execute is blocking work nothing can verify. The WARN
  states that the screen is unverified. The rule is **follow the runner**:
  whatever `read_gate_config` reads as disabled is what will not run, so the
  checkpoint relaxes for exactly those values — `no`, `false`, `off`, and also
  anything that is not an explicit `yes`/`true`/`1`, because that is how the
  gate runner itself reads them. An unrecognised cell (an unfilled `[yes/no]`,
  or `on`, which reads as *yes* to a human and *no* to the parser) relaxes the
  rule **and says which you meant**, so it is visible rather than silent. The override is read from the
  **worktree's** `docs/test_plan.md`, which is the copy the gate itself is run
  against. Every uncertain case (unparseable `test_plan.md`,
  `verify_gates` unavailable) keeps the requirement in force. An override
  naming a gate this kit does not have is never consulted at all: the lookup
  is by the gate name the issue's `Platform:` maps to, so a
  `| e2e-desktop | no | no |` row is simply absent from that lookup and the
  requirement stands. (This paragraph used to say the kit checks such a row
  against `GATE_REGISTRY`. It does not, and does not need to — the outcome was
  right and the stated mechanism was not.)

Gate behavior by phase:

- **`/implement` → non-blocking**: failing gates surface as warnings during
  implementation, flagging integration risks early without stopping the
  TDD loop.
- **`/ship` → blocking**: failing a real gate must stop ship. `load` stays
  non-blocking even here, since perf work is typically out-of-band.

The `unit` gate's test commands (pytest / npm test) use the same timeout
as test-phase checkpoints: 600 seconds by default, overridable via the
`KIT_CHECKPOINT_TEST_TIMEOUT` env var (seconds). See
`docs/troubleshooting.md` ("Checkpoint times out") for details.

Which command the `unit` gate runs: pytest when there is a `pyproject.toml`,
a root `test_*.py` or a Python-signalling `tests/` directory, otherwise
`npm test` when there is a `package.json`. A `tests/` directory signals
Python unless `package.json` declares a real `scripts.test` (not `npm
init`'s "no test specified" placeholder) and the root has no `setup.cfg`,
`pytest.ini`, `.pytest.ini`, `pytest.toml`, `.pytest.toml`, `tox.ini`,
`Pipfile`, `conftest.py`, `requirements*.txt` or `requirements/`. A
`setup.py` is not on that list: it cannot name test modules, which pytest
reads only from its config files (ISSUE-172). In that case it
signals Python only if it holds a Python test module, `test_*.py` or
`*_test.py`, outside `node_modules`, `site-packages`, dot-folders and Python
environments (folders with `pyvenv.cfg` or
`conda-meta/`) (ISSUE-169). So
a JS project's `tests/integration/x.test.ts`, or a `conftest.py` or
fixture script there, runs under `npm test`, not under a pytest that
collects nothing.

`/ship`'s post-merge smoke and `/implement`'s `test` phase pick pytest with
the same helper, `python_test_signal`, and also count `setup.py`, as they
always have. `/implement` keeps its JS signal, any `scripts.test`, and its last resort
of any root `*.py` when no runner is found (ISSUE-171). It enforces the coverage floor
where it did before: a `pyproject.toml` or `setup.py`, or a root `*.py` with
no JS test script. A Python run ISSUE-171 added runs plain pytest. Beside a
JS suite and with no pytest config, a pytest that collects nothing there
is a note. In
the smoke, when
`setup.py` is the only Python signal, a `package.json` is present and there
is no pytest config (`pytest.ini`, `.pytest.ini`, `pytest.toml`,
`conftest.py`, a `tox.ini` `[pytest]` or `setup.cfg` `[tool:pytest]`), a
pytest that collects no tests is a note, not a "Consider reverting". The JS
suite still runs and decides (ISSUE-170). Tests:
`tests/test_js_tests_dir.py`, `tests/test_shared_runner_signals.py`.

`/implement`'s `test` phase and `/ship`'s post-merge smoke hand `npm test`
the jest and vitest flag `--passWithNoTests`, except where
`scripts.test`'s last command, the one npm appends it to, rejects or
ignores it. Those are `node` in `--test`, `-e`/`--eval` or `-p`/`--print`
mode (measured: exit 9, `node: bad option`), read only among node's own
options before a script path, and mocha. The runner is found by following
the last command's launchers (`npx -p mocha@10 mocha`, `c8 -r lcov`,
`time`, `nice -n 5`, `timeout 60`, `xvfb-run`, `env`, `cross-env`,
`dotenv`, `npm exec`, `pnpm dlx`, `yarn`), each with its own options that
take a value, so `npx -p mocha jest` runs jest. A command led by anything
else (`lerna run`, `yarn workspace mocha test`) names no runner and gets
the flag, as before. A version suffix (`mocha@10`) and a path
(`node_modules/mocha/bin/_mocha`) still name the runner. Node's options
are read past the separate value of the options `node --help` lists as
taking one (`--env-file .env --test`); after any other option the next
bare word is node's script. A script the parser cannot read, such as one
with command substitution (`node --test $(find test …)`), is decided from
its last command with the substitutions replaced by a placeholder word,
and one that ends in a separator or a subshell is withheld the flag
(ISSUE-173). Quotes are read while a substitution is matched, so
`node --test $(ls | grep -v "(")` is one closed substitution, and a `$(`
inside single quotes is text; the launchers' tables hold npm's and pnpm's
common value options (`npx --registry <url> mocha`,
`pnpm --reporter silent exec mocha`) (ISSUE-176). A script ending in `;`, `&` or a newline is withheld the flag
too, since npm would run the flag as a command of its own. Every other
shape gets the flag, as before. It is one run, decided from the script
alone (ISSUE-136). Tests: `tests/test_pass_with_no_tests_green.py`.

`/implement`'s RED phase hands its scope to npm as `npm test -- ./<paths>`.
npm appends that to the END of `scripts.test`, so in a compound script only
the last command receives it. When the FIRST command runs jest, vitest or
mocha and the last does not (`jest | tap-spec`, `jest && echo done`), the
RED phase runs that runner command directly with the scope. Every ancestor's
`node_modules/.bin` goes on `PATH`, as npm does. It then reads the runner's
own exit status, not the pipeline's. That direct run skips `pretest` and
`posttest`, so a project that defines either stays on npm, as does one whose
npm config sets `node-options` or `script-shell`, whose PATH has no `sh`,
or that runs on Windows (npm's shell there is cmd.exe). So does a runner
after a prefix such as `cd pkg &&` or `tsc &&`, or one whose words the kit
cannot re-join exactly: any quote or backslash in the script, a word the
shell would expand (`$JOBS`, a glob, a brace), a redirection, or `2>&1`. A script ending inside a subshell is declined
as inconclusive, with the reason stated, instead of ending in a shell syntax
error that 0.13.3 read as RED. A trailing `;`, `&` or newline does not
change which command is run directly (`jest | tap-spec` and a newline still
run jest). Otherwise such a script stays on npm, which keeps 0.13.3's
verdict, and the output says the scope reached no command. Every other script runs through npm exactly as before. When the
script is compound, the output names the command that received the scope
(ISSUE-137, `docs/specs/SPEC-137.md`). Tests:
`tests/test_compound_test_script.py`.

On the npm route the RED phase certifies a non-zero exit as RED, except
when the runner's own output says no test ran: jest's `● Validation
Error`, `Tests: 0 total` or `No tests found`, and vitest's `Test Files  no
tests` or `No test files found`. Colour codes are stripped first. Any
failure anywhere in the output keeps the old verdict: a jest or vitest
failed-test count, vitest's `Test Files  N failed`, mocha's `N failing`,
TAP's `# fail N` or node:test's `ℹ fail N`. So does a jest `Test Suites: N
failed` count, unless every failed suite is a file that defines no test
(`Your test suite must contain at least one test`). A test file that fails
to load because it imports a module not written yet therefore stays RED.
Output with none of these lines keeps the old verdict too (another runner,
a monorepo prefix, a custom reporter). So a broken jest config is no
longer certified as RED (ISSUE-179, `docs/specs/SPEC-179.md`).
Tests: `tests/test_red_no_test_ran.py`.

A run whose jest or vitest summary counts tests and no failed one —
passed, or all skipped or todo — is refused too, when jest (`Jest: Coverage
for …`) or vitest (`ERROR: Coverage for …`, `ERROR: Uncovered …`) also
says a coverage threshold was missed: that, not a failing test, exited
non-zero (ISSUE-186 added vitest and the skipped/todo summary; nyc and c8
print vitest's wording too, so a passing vitest beside an unread failure
under nyc is refused). A vitest
`Errors  N error` line keeps the old verdict, since the error may come
from the missing implementation. TAP's `not ok` (not `# TODO`/`# SKIP`) and ava's `N test failed` count as
failures. When npm names more failed workspace packages (`npm error
workspace …`, npm 8/9 `npm ERR!   in workspace: …`) than the output
explains — one per run that ran no test, missed a coverage threshold or had
no `test` script — neither refusal applies, so a package that fails in a
format the kit does not read keeps the run RED. pnpm, yarn, turbo and
`npm --silent` print no such lines and are not read (ISSUE-180, ISSUE-181,
`docs/specs/SPEC-180.md`). Tests: `tests/test_red_all_pass.py`,
`tests/test_red_vitest_coverage.py`.

On the same route the RED phase reads which test files failed (SPEC-135,
ISSUE-135 and ISSUE-119). jest prints `FAIL <path>` and vitest `FAIL <path>
> <test>` for each failed file. When the count lines (`Test Suites: N
failed`, `Test Files  N failed`) show that every failed file was named and
none of them is one of the branch's own test files, RED is refused: the
failures are elsewhere. That is what a script such as `"test": "jest #"`
produces, where npm appends the scope after the `#` and the whole suite
runs. Files are compared by name without the last extension, so a
package-relative or compiled path still matches. The refusal applies only
when `scripts.test` is one jest or vitest command that ran every file (no
`--bail`), every scoped file has a `.test.`/`.spec.` name, every named file
can be opened, and none of them is, or names in its source, a file the
branch changed. When a scoped file is
named, the PASS quotes it. When the files cannot be read — mocha, TAP,
node:test and ava name none; a custom reporter or a monorepo prefix hides
jest's and vitest's — the verdict is the exit code's, as before, and the
PASS now says so: it does not show that the branch's own tests are the
ones that failed. mocha's own statements that it ran nothing (`Error: No
test files found`, and `✖ ERROR: … Could not load reporter`) are refused as
a run in which no test ran when `scripts.test` is one mocha command; a test file or a `--require`d setup file that
fails to load stays RED. When nothing in `package.json` identifies the runner,
the flag is sent as `--passWithNoTests=true`, because mocha up to 10.8.2
reads a bare unknown flag as taking the scope for its value. Tests:
`tests/test_red_which_tests_ran.py` (set `KIT_MOCHA_NODE_MODULES` beside
the jest and vitest variables to run the real-mocha rows).

A vitest config that does not load ran no test. `implement/red` refuses it
as such in one case: the config imports a package that the nearest
`package.json` declares with a registry range, the branch changed no
JavaScript, TypeScript or JSON file besides its scoped tests, no package in
the worktree
carries that name, and no `node_modules` between the config and the
worktree root holds it — a dependency that is not installed (`npm ci`).
An undeclared package, a `workspace:`/`file:` dependency, a package the
branch is adding, an unwritten file (`Could not resolve './src/plugin.js'`)
and `vite build` failing on its own config all keep the previous verdict,
as does any `scripts.test` that is not one vitest command. Decision:
`docs/specs/SPEC-187.md`. Tests: `tests/test_red_vitest_config_load.py`.

The branch's changed files are read from git with `core.quotePath=false`,
so a test file with a non-ASCII name (`tests/test_한글.py`) is found; before,
git printed it C-quoted and RED answered "no test files found". A name
holding a control character, a double quote or a backslash is still
C-quoted by git and is not found, and the kit escapes the few that git
leaves alone (C1 controls, line separators, and format characters other
than the joiners and the soft hyphen). This needs a UTF-8 locale: under
another one (`LANG=en_US.ISO-8859-1` on Linux) a UTF-8 name decodes to
control characters, is escaped, and is not found — as before this change. Only
regular files count as changed test files: a directory, or a symlink that
leads to one or to nothing, does not (ISSUE-121;
`tests/test_existing_scope_paths.py`).

`implement/red` and `implement/tests-written` both read the branch's own
test files against the default branch, or against `origin/<base>` when the
clone has no local copy of it (a fresh clone of a `develop`-default repo).
Before, tests-written reported a committed test there as never written.
When neither form resolves, tests-written says that only uncommitted and
untracked files were seen (ISSUE-182). Tests:
`tests/test_tests_written_remote_base.py`.

`implement/tests-written` also compares each acceptance criterion with the
tests' text. A Korean AC that 0.13.4 could not compare (no word of five or
more characters) is matched by its stems and only ever WARNs. A match that
rests on common stems alone (`확인`, `표시`, `결과`, `보인다` …), which
appear in some comment of nearly every test file, is reported in that WARN
("share no word with the tests"), unless two of them are two words of one
`it`/`test`/`def test_` title, or the AC has nothing but common stems
(ISSUE-184). A Latin word with a Korean particle (`Gemini가`) is also
matched without the particle (`gemini`), as a whole word of a test title or
test name read from code: not a comment, a quoted string, a `.skip`/`.todo`
test or a Python file with a skip marker (ISSUE-185). Neither change can
turn a PASS into a FAIL. Tests: `tests/test_ac_keywords_korean.py`.

**Gates and installing.** The rule is that a gate observes a project and does
not change it to get a tool. Where the kit holds to that, and where it does not,
stated rather than implied:

- **`/implement`'s `test` phase installs JS dependencies** when the issue
  worktree has `package.json` and no `node_modules/`, and installs them from
  the lockfile without writing it (ISSUE-157): `npm ci` with a
  `package-lock.json` or `npm-shrinkwrap.json`, `npm install
  --no-package-lock` with neither, `pnpm install --frozen-lockfile`, and for
  `yarn.lock` `yarn install --frozen-lockfile` (1.x) or `--immutable` (2+) —
  the major is the one `yarn --version` reports for the yarn that will run
  (not `packageManager`, which says what corepack would run), and when it
  does not answer nothing is installed. No `--legacy-peer-deps` is
  passed; a project that needs it sets `legacy-peer-deps=true` in its own
  `.npmrc`. One consequence: a lockfile that an earlier `npm install
  --legacy-peer-deps` wrote lacks the peers `npm ci` expects, so `npm ci`
  refuses it — the install WARNs with that cause and both remedies, and the
  phase continues as before. A peer conflict (`ERESOLVE`) gets the `.npmrc`
  remedy too. The phase also compares `git status --untracked-files=all` and
  file contents before and after the install and WARNs naming the
  non-ignored paths the install changed, created or removed (the first 20,
  then a count); it restores nothing. Each git call of that comparison, and
  the `yarn --version` probe, may take `KIT_DEPS_CHECK_TIMEOUT` seconds
  (default 120); a timeout is reported as one. The `yarn --version` probe and the
  install both run with `COREPACK_ENABLE_AUTO_PIN=0` and
  `COREPACK_ENABLE_DOWNLOAD_PROMPT=0`, and the probe runs between the two
  snapshots, so a write it makes is still reported. Pinned by
  `tests/test_deps_install.py`. The Python branch (`uv sync`, then
  `pip install -e .`) is unchanged. A failed install, JS or Python, changes
  no exit code (SPEC-162): a FAIL that follows it gets one line saying the
  install may be the cause, and a pass that follows it gets a WARN that the
  tests ran on dependencies this run did not install. A failed JS install is
  remembered in the checkout's git dir (`kit-js-install-failed`), so a
  later run keeps the attribution while the installed packages are the
  ones the failure left and the JS tests have not passed since — it does not reinstall, which would delete a repaired
  `node_modules/`; a
  `pip install -e .` fallback counts as a success only when PATH `pip` is
  the test interpreter's (ISSUE-165).
- **The same phase reports packages that resolve through the main
  checkout** (SPEC-160). A worktree lives under `<main>/.worktrees/`, and
  Node's resolver walks every parent's `node_modules/`, so a package the
  worktree lacks is found in the main checkout's — or in any other
  ancestor's, such as a stray `.worktrees/node_modules` or `~/node_modules` —
  and a test can pass on a dependency a clean clone of the branch does not
  have. For a JS project the phase compares the worktree's top-level package
  names with those of every ancestor `node_modules/` — a worktree entry counts
  only if it has a `package.json`, since an empty or half-extracted one is a
  miss Node walks past — and WARNs naming every package the worktree has only
  through a parent directory (the first 20, then a count). The message says
  where they are missing, not why: the branch's `package.json` and an
  unfinished install produce the same list. A worktree with no
  `node_modules/` at all gets its own WARN. It reports what CAN escape, not
  what did, so a package the branch does not use is listed too, and it changes
  no exit code. Silent when no ancestor has a `node_modules/` or none adds a
  package; when a directory cannot be listed it prints a NOTE saying the
  check did not run. Pinned by `tests/test_node_escape_report.py`.
- The **`load`** gate runs **no package-manager install**. `uv add --dev …`
  would write `pyproject.toml` and `uv.lock` on your issue branch, and that is
  not a gate's to do (ISSUE-147). It **skips**, naming `brew install k6` or
  `uv tool install locust` for you to run. It runs one tool per invocation, k6
  first, so a project that ships both a `*.k6.js` and a `locustfile.py` gets a
  **warn** naming the one that did not run — `load` is non-blocking in every
  phase, so the warn costs nothing but the sentence.
- The **`api`** gate runs **no package-manager install** either (ISSUE-150,
  `docs/specs/SPEC-150.md`). It decides from the exit code of
  `pytest --collect-only -q --verbosity=-1 -m api`. The `--verbosity=-1` comes
  after your addopts, so pytest always prints its summary line, which the
  gate reads with colour codes stripped (ISSUE-175):
  - exit 0: the api tests run, and so does schemathesis when there is an
    OpenAPI spec and `schemathesis` is on PATH. Either one failing is a
    blocking FAIL. With a server config, both run under one server start.
    With a spec and no schemathesis, a pass is a **warn**,
    because the spec itself was not tested. An exit 0 whose summary reports
    an error, or says `no tests collected` (a hook rewriting the exit code),
    is treated as exit 2 or exit 5.
  - exit 2, 3 or 4: pytest could not collect the suite (an import or syntax
    error, a broken conftest or ini). That is a blocking FAIL quoting the
    collector, not a skip, because the broken module may hold the api tests.
    This applies even when the broken module has none; the unit gate fails
    on the same suite. Exit 1 with an error summary, which
    `--continue-on-collection-errors` produces, is the same FAIL. A project
    with no Python sign at all (an express or Go service with a stray `.py`) gets a
    **warn** instead, or the schemathesis verdict when it has a spec.
  - exit 5: no api tests. With a spec and `schemathesis` on PATH,
    schemathesis runs. With a spec and no schemathesis, the gate reports a
    **warn** naming `uv tool install schemathesis` (the gate looks it up on PATH). With no spec, it skips.
  - pytest cannot run at all (no interpreter, or `No module named pytest`):
    the same, except that the skip says api tests were not looked for. A
    JS project with a spec is never blocked because the machine's `python3`
    lacks pytest, and its schemathesis pass stays a pass. A Python project's
    schemathesis pass is a **warn**, because its api tests were not looked for.
  - A collect timeout is a **warn**, even if schemathesis passes. An exit 2
    from `uv run`/`poetry run` with no output from pytest at all is also a warn,
    because the wrapper failed, not the tests. A declared but unusable project
    interpreter is still a blocking FAIL when there is a spec (ISSUE-118).

  Each exit code comes from a real-pytest oracle in
  `tests/test_api_gate_subject.py`.
- **`load` looks before it probes.** With no `*.k6.js` and no root
  `locustfile.py` it returns without calling `shutil.which` at all. The walk is
  pruned, not filtered: `.git/`, `node_modules/`, `.worktrees/`, `.venv/`,
  `venv/`, `site-packages/` and `__pycache__/` are never entered at any depth,
  and a root `env/`, `.tox/`, `.nox/`, `dist/`, `build/`, `.next/`, `.cache/`
  is never entered either. The skip is REPORTED when no script was found
  anywhere else — except for `.git/` and `__pycache__/`, which are in every
  repository and would bury the directory that might matter. A directory the
  walk could not read is reported separately, because this gate genuinely does
  not know what is in it. An earlier version used `Path.rglob`, which descends
  into all of them and discards the results. Measured on this repository's own
  root, the pruned walk is one to two orders of magnitude faster, and the gate
  runs on every checkpoint of every project. No figure is quoted: three sets
  have been written here and none reproduced, each measured on a root the
  sentence did not name. What is pinned instead is the bound — a test fails if
  a no-script project takes more than 1 second to scan. The win is the
  pruning, not the walker: `rglob` descends into `node_modules/`, `.venv/` and
  `.git/` and throws the results away.
  **`api` does not look first** — see the next point.
- **The `api` gate still creates `.venv/`, before it knows it has anything to
  do.** Not through an installer of its own: it calls `resolve_interpreter`
  and runs `pytest --collect-only -m api` *before* the no-subject check, and
  the `uv run python` probe creates the virtualenv and installs the project's
  declared dev dependencies into it. Measured on a `pyproject.toml` + `uv.lock`
  project with no spec and no api tests: `.venv/` created, 7 packages, 693
  files, and the gate then reported `skip`. It is invisible to `git status`
  because `uv venv` writes `.venv/.gitignore` containing `*` — so the
  `git status --porcelain` check that proves the load gate's cleanliness
  **cannot** see this one. `run_gate_unit` and `run_gate_integration` reach the
  same probe (three gate call sites in total, plus the checkpoint's own).
  Known and unfixed: `resolve_interpreter` is shared, and changing it is not
  ISSUE-147's scope.
- **The `e2e` gates do install**, by design and unchanged, and **none of it is
  opt-in**: `npm install -D @playwright/test`, `npx playwright install
  --with-deps` (which on Linux also runs a privileged system-package install),
  `brew install maestro`, and `npm install -D detox`. The two `npm install -D`
  calls run with `cwd` set to your project, so they write `package.json` and
  its lockfile. `KIT_ALLOW_BROWSER_INSTALL` does **not** gate these — it is
  read only by `scripts/verify_visual_diff.py` and
  `scripts/verify_computed_styles.py` (verified by grep), and an earlier
  version of this paragraph claimed otherwise.

Server-based gates (e2e-web, api) use
`scripts/gate_server.sh` to start the app, poll a health endpoint, run
the test command, and clean up the process group on exit.

### Sprint state — the `## Meta` fields

`docs/sprint_state.md` is the live sprint's record. Two of its `## Meta` fields
are read by `scripts/sprint_queue.py` rather than by humans alone. The second
bullet below is not one of them: it documents `next-action`'s `excluded`
response key, which is produced by the roster rows rather than by a `## Meta`
field, and is listed here because that is where a reader looks for it:

- `Roster-Watermark: ISSUE-NNN` — the roster boundary, pinned at sprint start so
  it cannot drift upward as the roster grows. Work registered mid-sprint lands
  above it and is reported (`unrostered`, and `stranded` on a `DONE`) but never
  dispatched. See the `KIT_SPRINT_DISPATCH_ABOVE_WATERMARK` entry below.
- `next-action` also emits **`excluded`** (ISSUE-127) whenever rostered issues
  never ran — `{issue, cause, detail}` each, where `cause` is `manual`
  (a person must do it), `unresolved-dependency` (the `detail` names the
  blocker), or `unrecognised-phase` (the row's `Phase` cell matches no known
  phase, so it was invisible to dispatch and to escalation alike). This is the
  roster-side twin of `stranded`: before it existed, two `Manual: true` issues
  could strand seven automated ones through a dependency chain and the run
  still reported `DONE / "All issues are shipped, waiting, or dropped"`
  (measured: 9 of 35 rostered issues never offered to a single iteration).
  Emitted on **every** action — `PIPELINE`, `SHIP`, `REVIEW`, `FINALIZE`,
  `STUCK` and `DONE` — so skipped work surfaces at the first iteration that
  skips something rather than at close, and omitted entirely when there is
  nothing to report, so a sprint that skipped nothing is byte-identical to
  before. A cell that merely annotates a finished phase
  (`shipped (merged in PR #42)`, `**shipped**`) is read as finished and is
  deliberately NOT reported.
- `Scope: <one line>` — what this sprint is FOR (ISSUE-128). **Report-only: a
  sprint with no `Scope:` is never refused, and that bound is measured** — four
  of the twelve archived sprints carry no scope and all four completed 100% of
  their rosters, so refusing an absent one would block work that succeeds. The
  field is ONE physical line however long (the live record is 554 characters);
  there is deliberately no continuation convention, because an unstated answer
  is what lets a long scope half-parse. A duplicate or empty `Scope:` is
  reported as unusable rather than resolved, the same rule the watermark uses.

Where each surfaces:

| command | `Roster-Watermark` | `Scope` |
|---|---|---|
| `next-action` | `[roster-watermark: …]` in `reason` | `scope` key, and a `[scope: …]` note, **only when declared or unusable** |
| `validate` | `roster_boundary` key, unconditional | `scope` key, unconditional, with `state` one of `declared` / `absent` / `unusable` / `not-running` / `status-unknown` |

The split is deliberate: `validate` is a diagnostic, where a key that speaks
only when it has something to say is absent exactly where it is needed;
`next-action` is a dispatch decision whose payload is pinned by equality, where
an unconditional annotation is noise. Adding one to `next-action` broke six of
those pins during ISSUE-128 and the pins were right.

### Behaviour-control environment variables

A few environment variables tune gate behaviour without editing code. All are
optional — the defaults are safe for local and CI runs:

- `KIT_CHECKPOINT_TEST_TIMEOUT` — seconds allowed for test-phase checkpoints
  (`/implement` RED/test, `/ship` smoke) and the `verify_gates.py` unit gate.
  Default `600`; invalid or non-positive values fall back to the default.
- `KIT_GATE_PROBE_TIMEOUT` — default `60`; seconds allowed for **one**
  interpreter probe while `scripts/verify_gates.py` resolves which Python runs a
  blocking gate (ISSUE-118). The cost is additive — resolution tries several
  candidates and a probe may have to build an environment — so a slow project
  can exhaust a fixed budget and be reported as `environment-unavailable` rather
  than as the slow project it is. Invalid, non-numeric or non-positive values
  fall back to the default.
- `KIT_SPRINT_QUEUE_GH_TIMEOUT` — default `10`; seconds for the sprint queue's
  `gh pr view` merge-state probe (`scripts/sprint_queue.py`). On timeout the
  probe degrades to a phase-only decision so an offline or hung `gh` never
  blocks the frequently-run queue.
- `KIT_SPRINT_DISPATCH_ABOVE_WATERMARK` — set to `1` (also `true`/`yes`/`on`) to
  let the sprint queue autonomously dispatch Board issues *above* the roster
  boundary pinned in `docs/sprint_state.md`'s `## Meta` as `Roster-Watermark`
  (`scripts/sprint_queue.py`). Unset (the default) or any other value — `0` and
  `false` included — keeps out-of-scope work **flagged but never targeted**:
  above-boundary issues appear in `unrostered` (and in `stranded` when the run
  reports `DONE`) but never in the dispatched targets. Either way the boundary in
  force is named in `reason` as a `[roster-watermark: …]` note, and whenever the
  gate actually withheld or released work a `[dispatch: …]` note names this knob
  — so a deliberately widened sprint is distinguishable from a runaway one. Note
  the boundary is only enforced when the `Roster-Watermark` field is present (a
  malformed field still counts as present and still closes the gate) — a
  sprint_state with no such field keeps the pre-ISSUE-069 behaviour of
  dispatching above the re-derived `max(rostered IDs)`.
  That fail-open belongs to the *dispatch* gate alone, and it is not a steady
  state inside a `/sprint` run: step 4f's `scripts/sprint_queue.py validate`
  refuses a sprint_state that declares `Status: running` while its boundary is
  absent or malformed — `valid: false`, a `roster_boundary` object naming the
  cause, and the distinct exit class `3`, which `/sprint` treats as a hard stop
  even though exit `3` does print JSON. Step 4f passes `--dispatching`, so a
  `Status` value the check cannot read is refused the same way inside the loop;
  a hand-run `validate` without that flag only warns. Since ISSUE-189 the loop
  also writes `## Meta` itself (`sprint_queue.py set-meta`) and puts its saved
  copy back after each phase executor returns (`meta-save` / `meta-restore`),
  so the refusal is the backstop, not the first line. Restoring an accepted
  `Roster-Watermark` line in `## Meta` is what clears it — this knob does not.
- `KIT_WORKTREE_FETCH_TIMEOUT` — default `60`; wall-clock seconds allowed for
  each remote consultation `scripts/worktree.sh create` makes when the branch
  exists only on the remote (`git ls-remote`, then a single-branch `git fetch`).
  Invalid or non-positive values fall back to the default. Only that one path
  consults the remote — a local ref or a genuinely new branch stays offline.
  Exceeding the bound is reported as its own `reason=remote-fetch-timeout`
  refusal, distinct from `reason=remote-unreachable`, because an offline remote
  stalls rather than failing fast. Requires `timeout` (or `gtimeout`); where
  neither exists the consultation runs unbounded and says so on stderr.
- `KIT_REVIEW_GH_TIMEOUT` — default `30`; wall-clock seconds allowed for the
  single `gh pr view` consultation `scripts/review_context.py collect` makes to
  read the PR's head oid (ISSUE-096). Invalid or non-positive values fall back
  to the default. Every other command on that path is a local git read that
  terminates immediately and is deliberately unbounded. Exceeding the bound is
  reported as its own `reason=gh-timeout` refusal — distinct from
  `reason=gh-failed` and from an empty diff — because a stalled network call
  would otherwise hang the blocking review gate instead of failing it.
- `KIT_ALLOW_BROWSER_INSTALL` — set to `1` to let the visual-diff and
  computed-styles gates auto-install Playwright + Chromium (heavy network +
  subprocess provisioning) when the browser is missing. Unset (the default) or
  any other value keeps the gate side-effect-free: it skips with a "browser
  unavailable" note instead of mutating the environment.
- `KIT_GATE_RESULTS_FILE` — path to a runtime test-execution results JSON
  (the SPEC-058 delegation handoff artifact, validated as untrusted input by
  `scripts/synthesize_gate_results.py`; must live under the gitignored
  `.claude/run/` directory). Unset (the default, until the runtime
  capability ships): gate runs take the `verify_gates.py` path unchanged.
  Setting it alone never delegates: ingest additionally requires the
  per-run provenance binding — a `<artifact>.sig` sidecar holding the
  HMAC of the artifact bytes under an in-process key (never exposed via
  env), artifact freshness (written after the checkpoint process
  started), and one-shot consumption (ingest renames the artifact to
  `<artifact>.consumed`, so byte-identical replays refuse). Any binding
  failure degrades to running the real gates, with one loud stdout line
  and telemetry reason `binding-rejected`. When the binding verifies,
  the checkpoint prints a `GATES DELEGATED` marker — delegated runs are
  never silent.
- `KIT_RUN_ID` — run id for the kit's best-effort telemetry appends to
  `.claude/runs/<run-id>.jsonl` (see `docs/telemetry_schema.md`). **Nothing
  in the kit sets it**; supply it yourself when you want a run's events
  grouped under one file. Unset (the default): the shared emitter
  (`scripts/kit_telemetry.py`) still writes the event — under the
  `unattributed` fallback run id, with a `run_id_fallback` field in the
  event body — and prints **nothing**, because a line on 100% of runs is
  noise rather than signal (ISSUE-071). Set to a value outside
  `[A-Za-z0-9_-]{1,64}`: the same fallback **plus** one `[kit-telemetry]`
  stdout line naming this knob, because that one is a misconfiguration you
  can fix. **One exception, added by ISSUE-096:** on the `/review` delegation
  path the event `scripts/review_context.py delegate` writes is not telemetry
  but a *receipt* — `record-subject` reads it back to prove the review notes
  describe a diff some reviewer actually echoed. There, an unset or invalid
  id is a named refusal (`reason=verification-unconfigured`) rather than a
  fallback, because a receipt written under a shared `unattributed` id could
  not be attributed to this run. `skills/review/SKILL.md` step 3.1 supplies
  `KIT_RUN_ID=review-<ISSUE>` for exactly those commands. Read the events
  back — both this stream and the ISSUE-001 hook
  trace, on the default path — with
  `python3 scripts/trace_query.py summary`, whose `unattributed events`
  count is the aggregate the per-emit line used to report.
  `.claude/runs/` is run-scoped scratch: add it to your project's
  `.gitignore` so event files are never committed.
- `KIT_TRACE_QUERY_MAX_BYTES` — the most bytes
  `python3 scripts/trace_query.py summary` reads from one trace file
  (default 67108864, 64 MiB). A longer file is read up to the cap and
  stderr says how much was read. With no paths given, `summary` reads the
  current directory and, when that is the root of a checkout, the main
  checkout and every linked worktree inside it, so events written from a
  worktree are in a summary run on main.
  Run from a worktree created outside the project, it reads that worktree
  only. A path you name may be a pipe (`summary /dev/stdin`).
  Anything it does not read (a FIFO or directory at a trace path, a
  worktree outside the project) is reported on stderr in a `trace_query:`
  line, as is a `ts` that is not a timestamp: that record is counted and
  left out of the wall-clock.
- `CLAUDE_PROJECT_DIR` — set by the Claude Code runtime, never by the kit.
  The shared telemetry emitter reads it (ISSUE-070) as the **fallback**
  containment root: an emit may only write inside the main git work-tree
  root of the process's current directory, and when that directory is not
  in a git work tree this knob supplies the root instead (with the current
  directory as the last resort). When the current directory has been
  removed, this knob is the only root: unset, the emit is skipped and says
  so. A `--project-path` that resolves outside
  that root is refused with one `[kit-telemetry]` line and nothing is
  written. A linked worktree **created inside its repo** — the only shape
  `scripts/worktree.sh create` produces — resolves to the MAIN repo root,
  so `<repo>/.worktrees/<branch>` and the repo root admit each other. A
  worktree placed outside its repo, or backed by a bare repo, resolves to
  **itself** instead: the emitter refuses to widen its own write boundary
  on the strength of a `.git` file, which is ordinary writable workspace
  content (review fix, PR #141). Under a plugin install the root is the
  user's project — never the kit's install directory.

### Configuring gates via `docs/test_plan.md`

**Which copy is read (SPEC-158).** `/implement`'s `tests-written` and `test`
checkpoints read the issue **worktree's** `docs/test_plan.md`, the copy the
branch carries, so an edit takes effect once it is committed on the branch the
worktree is cut from. `test-plan` prints `WARN` instead of `PASS` when the copy
on disk is not the one a worktree will read. It compares against the issue's
recorded `Branch:` (or, before that branch exists, the base a new branch is cut
from), and with no `Branch:` recorded, against every matching `issue/<ID>…`
branch and the base. An origin-only branch is compared against the cached
`origin/…` ref, and the output says so. Later phases print which copy they read
when the two differ. When they differ, or the worktree has none, gates block
if EITHER copy's Risk Matrix lists a High or Critical flow: a branch cannot
lower the risk the main checkout records by editing its own plan — commit a
downgrade on the base branch first. Gate Overrides come from the worktree's
copy only. Tests: `tests/test_test_plan_one_copy.py`.

**Rating words (ISSUE-168).** The gate decision reads a risk rating only as
one of the English words Critical, High, Medium or Low, in any case or
emphasis. A translated rating such as `높음`, or `Med`, is still counted as a
risk-assessed flow, but that rating cannot make the gates blocking. So `test-plan`
prints one `WARN` that names each Risk Matrix rating cell it cannot read
(a header that is wholly `Risk Area`, `Risk Notes` or the like, and a first
column that lists risk names, are not rating columns),
and `test` prints it next to its blocking decision, naming each copy it read.
Neither changes the exit code. `qa-designer` is told to write those words
whatever language the plan is in. Tests: `tests/test_risk_matrix_rows.py`
(`TestIssue168`).

`qa-designer` generates a `## Verify Gates Configuration` section in
`docs/test_plan.md`. Users can edit it to override defaults without
touching Python:

```markdown
## Verify Gates Configuration

Server start command: `npm run dev`
Server health URL: `http://localhost:3000`
Server startup timeout: 30
Mobile test framework: `maestro`
Mobile build command: `npm run build:ios`
Mobile Detox config: `ios.sim.debug`

### Gate Overrides
| Gate        | Enabled | Blocking |
|-------------|---------|----------|
| unit        | yes     | yes      |
| integration | yes     | yes      |
| e2e-web     | yes     | yes      |
| e2e-mobile  | yes     | yes      |
| api         | yes     | yes      |
| load        | yes     | no       |
```

Key names are parsed literally by `scripts/verify_gates.py` — do not
rename them. If the section is absent, defaults are used.

## Status Line

After installation, the Claude Code status line displays:

```
claude-opus-4-8 | agents:ux-designer,developer | tool:Write | tok:45230/200000 | $0.123
```

Shows the current model, active agents, last tool used, token usage, and cumulative cost.

## Testing

```bash
pytest tests/ -q
```

Tests cover merge logic, agent state hooks, worktree lifecycle, file locking, integration checks (frontmatter, templates, cross-references), scan pipeline validation, skill generation, preamble injection, safety guardrails, and more.

## Updating

```bash
claude plugin marketplace update claude-dev-kit   # refresh the catalog
claude plugin update claude-dev-kit               # then update; restart the session to apply
```

Or in-session: `/plugin` → claude-dev-kit → update. Releases are tagged
`claude-dev-kit--v<version>`; see [CHANGELOG.md](CHANGELOG.md) for behavior
changes between versions.

## Uninstalling

```bash
claude plugin uninstall claude-dev-kit
claude plugin marketplace remove claude-dev-kit
```

Or in-session via `/plugin`. Plugin files live in Claude Code's cache (`~/.claude/plugins/`), so uninstalling leaves nothing behind in your project — any `.claude-kit/` runtime state in a project can be deleted freely.

## Concurrency

Multiple skill sessions (e.g., two `/implement` runs on different issues) can
execute in parallel thanks to **git worktrees**. Each session gets its own
working directory under `.worktrees/`, so branches never collide.

```bash
# Worktree lifecycle (used internally by skills)
bash scripts/worktree.sh create issue/ISSUE-001-login   # → .worktrees/issue-ISSUE-001-login/
bash scripts/worktree.sh path   issue/ISSUE-001-login   # print path
bash scripts/worktree.sh remove issue/ISSUE-001-login   # cleanup
bash scripts/worktree.sh root                            # main repo root
```

### Run-time files in a worktree — `.worktreeinclude`

`git worktree add` gives a worktree **tracked content only**, so gitignored
run-time files (`.env`, `.env.local`) are absent from it. Checkpoints already
install `node_modules` there, which left env files as the remaining gap: API
routes, scripts and tests that read them run unconfigured.

Put a `.worktreeinclude` at the repo root, `.gitignore` syntax, and
`worktree.sh create` copies each matching file into the new worktree:

```
# .worktreeinclude
.env.local
config/secrets.json
```

A file is copied only when it **matches a pattern AND is gitignored** — that AND
is what keeps tracked files from ever being duplicated. This follows Claude Code's own
`.worktreeinclude` convention rather than inventing a kit-specific one; the kit
applies it to the worktrees **it** creates, which Claude Code's own
implementation does not cover.

**A copy is refused, by name, when the destination says no.** A worktree is a
checkout of a *branch*, and the branch may disagree with your working copy, so
these cases are declined rather than forced:

| what the destination says | what happens |
|---|---|
| it has a **symlink** at the path itself | refused — copying would write *through* it, outside the repo |
| it has a **symlink** in the path above the file | refused, for the same reason |
| it already has the path | not copied — the branch tracks it |
| its branch does not gitignore the path | not copied — the copy would be committable |

Checked in that order. When a path has a symlink both at it and above it the
message names the one at it; the table was previously written the other way
round and claimed the order "names the real cause", which was true for only one
of the two.

A declared file is also skipped when git reports a bare directory entry for it
(which it does at a nested repository), and when `test -f` sees no regular file
at it here — a dangling symlink, a symlink to a device or a pipe. And when
either ignore oracle returns a fatal for a path — most often because the
destination branch tracks a **submodule** there — **only that path** is refused,
by name; the rest of the declared set is copied normally.

Each of those prints a `WARNING` naming the file and the reason, and none of them
fails worktree creation.

**Three cases are silent**, because in each the copier never sees the file:

- `.worktreeinclude` matches it but `.gitignore` does **not** — the AND doing its
  job; it was never admitted, so there is nothing to report about it not
  arriving. This is the one you are most likely to hit;
- it is inside a **submodule**;
- it is inside a **nested repository** and the pattern names the file rather than
  the directory.

The last two are `git ls-files` declining to look inside another repository's
tree, which the copier cannot tell apart from "no such file". If a declared file
is missing and stderr says nothing about it, check in that order: is it actually
gitignored, and is it inside another git repository?

Four bounds worth knowing:

- **Existing worktrees are not retrofitted.** `create` returns early when the
  directory exists, so adding an entry later does not reach worktrees already
  made — remove and recreate, or copy by hand.
- **Your `.gitignore` must be committed** for the branch to inherit it. An
  uncommitted `.gitignore` is a state in which the destination genuinely cannot
  know the path is ignored, so the copy is declined with the third warning
  above.
- **`**/` patterns inside wholly ignored directories** follow plain
  `.gitignore` semantics here, not Claude Code's special-casing of that shape.
- **A declared symlink arrives as a content snapshot, not as a link.** If
  `.env` points at a shared file outside the repo, the worktree gets a copy of
  the bytes. That is deliberate: keeping the link would make an edit inside the
  worktree write through to the shared file — the same hazard the destination
  symlink refusals exist to prevent, pointed the other way.

A copy that fails warns on stderr and does not fail worktree creation. Per-file
log lines are capped at 20, followed by a total that states how many were not
listed, because at `node_modules/` scale one line per file floods the caller.
stdout stays the worktree path alone, because callers do
`WT="$(bash scripts/wt_setup.sh …)"`.

Copying is linear in the number of declared files: the whole copier runs a
constant three `git` subprocesses — one listing and two batched intersections —
so 100,000 ignored paths are resolved in under a second. Declaring a directory
with tens of thousands of files is still expensive, because the remaining cost
is **per file**: ~8 ms each on an M-series laptop, so 20,000 files take a few
minutes. The absolute figure is machine- and load-dependent; the split is not.
Measured by removing each piece in turn rather than attributed by guess, about
**30%** is the two per-candidate shell subshells and about **78%** is
`mkdir -p` plus `cp` (the shares overlap because each measurement removes one
piece from the same baseline).

Shared files (`issues.md`, `STATUS.md`) live in the main repo root and are
protected by an exclusive file lock during read-modify-write:

```bash
ROOT="$(bash scripts/worktree.sh root)"
bash scripts/flock_edit.sh "$ROOT/issues.md" -- bash -c 'echo "update" >> "$ROOT/issues.md"'
```

`flock_edit.sh` uses `flock(1)` when available, falling back to `mkdir`-based
locking on macOS.

## Current Scope

- **Platform**: macOS / Linux
- **Default stack** (when PRD doesn't specify):
  - Backend: Django + Postgres
  - Web frontend: React + TypeScript
  - Mobile: React Native (Expo)
- **Custom stack**: Define your preferred tech stack during `/prd` and the architect agent will follow it
- **Models**: all agents inherit the session model (no per-agent pins — ISSUE-030); per-agent depth is tuned with effort tiers (`low`/`medium`/`high`/`xhigh`, with `xhigh` auto-falling back on models that cap at `high`)

## License

MIT
