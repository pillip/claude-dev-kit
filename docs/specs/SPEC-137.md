# SPEC-137: Deliver the RED leg's scope to the runner when `scripts.test` is compound

> Linked Issue: ISSUE-137
> Status: `accepted`
> Date: 2026-12-31
> Author: Claude (kit self-development)

## Problem

The RED leg hands its scope to npm as `npm test -- ./<paths>`. npm appends
that argv to the END of the `scripts.test` string and gives the result to
`sh -c`. When the script is `jest | tap-spec`, the formatter receives the
scope, jest runs its default suite, and npm returns the PIPELINE's exit 0.
On the RED leg, exit 0 means "tests passed", so a branch whose new test
genuinely fails is refused. `mocha | tap-spec`, `jest | tee log` and
`jest && echo done` are ordinary shapes.

## Context

Measured at npm 11.5.2 / node v22.18.0. `a.sh` exits 1 and `b.sh` exits 0,
both dump their own `"$@"`, and npm runs `npm test -- ./t.test.js`:

| `scripts.test` | receives the scope | npm returns |
|---|---|---|
| `./a.sh` | `a.sh` | 1, a's |
| `./a.sh && ./b.sh` | nobody (b never runs) | 1, a's |
| `./b.sh && ./a.sh` | `a.sh` | 1, a's |
| `./a.sh \|\| ./b.sh` | `b.sh` | 0, b's |
| `./a.sh ; ./b.sh` | `b.sh` | 0, b's |
| `./a.sh \| ./b.sh` | `b.sh` | 0, b's |
| `./a.sh` newline `./b.sh` | `b.sh` | 0, b's |
| `(./a.sh)` | nobody | 2, shell syntax error |
| `(cd . && ./a.sh)` | nobody | 2, shell syntax error |
| `./a.sh > out.txt` | `a.sh` | 1, a's |
| `./a.sh 2>&1` | `a.sh` | 1, a's |
| `./a.sh ;` | nobody (the path runs as a command) | 127 |
| `./a.sh &` | nobody (the path runs as a command) | 127 |
| `./a.sh \` line continuation `--x` | `a.sh` | 1, a's |
| `FOO=1 ./a.sh` | `a.sh` | 1, a's |
| `npm-run-all`, `concurrently`, workspace fan-out | **unmeasured** | **unmeasured** |

With a fake `jest` (exits 1, dumps `"$@"`) in `node_modules/.bin` and a
`pretest` script:

| `scripts.test` | via `npm test -- ./a.test.ts` | direct `sh -c '<jest stage> "$@"' sh ./a.test.ts` |
|---|---|---|
| `jest \| tap-spec` | rc 0, jest got nothing, tap-spec got the scope | rc 1, jest got `./a.test.ts` |
| `jest && echo done` | rc 1, jest got nothing | rc 1, jest got `./a.test.ts` |
| `jest --ci \| tee out.log` | rc 0, jest got `--ci`, `tee` wrote a file named after the scope | rc 1, jest got `--ci ./a.test.ts` |

`pretest` ran in every npm row and in no direct row.

Bounding constraints:
- ISSUE-122 has had two committed shell parses broken by review. ISSUE-136
  added `_last_command_binary` (shlex with shell punctuation, launchers,
  redirections) and its next review still found gaps (ISSUE-173). Any parse
  here must fail toward today's behaviour, not toward a new refusal.
- The repo's rule never licenses blocking legitimate work. The single-command
  path must stay byte-identical (ISSUE-137 AC 5).
- `_detect_test_runners` and every other leg treat `scripts.test` as the
  source of truth.

## Options

### Option A: Refuse to scope any compound `scripts.test`
- **Approach**: Classify the script. If it has any control operator, the RED
  leg FAILs as inconclusive and names the remedy, which is to make
  `scripts.test` a single runner command.
- **Pros**:
  - No parse result is ever acted on beyond "compound or not".
  - The gate never reports a scoped run it did not perform.
- **Cons**:
  - It refuses `tsc && jest` and `pre ; jest`, which deliver the scope
    correctly today (last row is the runner). That is an ADDED refusal of
    working projects.
- **Trade-off**: +1 new refusal class for every compound script, including the measured-correct `&&`/`;` rows; 0 parse-dependent verdicts.

### Option B: Run the runner stage directly when the runner is not last; otherwise keep npm
- **Approach**: Split the script into commands with the ISSUE-136 tokenizer.
  If the last command names a known runner (jest, vitest, mocha), or the
  script is a single command, keep `npm test -- <scope>` byte-identical. If the
  FIRST command is the only one naming a known runner and the last does not
  (`jest | tap-spec`, `jest && echo done`), and it holds no word the shell would
  expand or redirect (every word is one `shlex.quote` leaves untouched), the
  script holds no quote or backslash, no text the parser rewrites (`2>&1`,
  `&>`, a newline) and the project defines no
  `pretest`/`posttest`, run that command directly with
  `sh -c '<command> "$@"' sh <flag> <scope>`, with `node_modules/.bin` on
  `PATH`, and read its own exit status. If no command names a runner, keep
  npm and print which command receives the scope. A runner after a context-setting
  prefix (`cd pkg && jest | x`, `tsc && jest | x`) stays on npm too. A script
  that ends inside a subshell is reported as "cannot scope this scripts.test"
  instead of a shell syntax error. A trailing `;`, `&` or newline is dropped
  before the first-command runner is decided (ISSUE-174), so `jest | tap-spec`
  followed by a newline is run directly. Otherwise it stays on npm with a
  note: its verdict there is 0.13.3's (exit 127 for jest, which is sent the
  flag; exit 126 after mocha's full run, which is not), and refusing it
  refused `mocha ;`, which 0.13.3 certified (PR #213 review round 4). The
  direct route also needs an `sh` on PATH, npm's `script-shell` config
  unset, and a platform other than Windows, since npm runs the script in
  that shell, which is cmd.exe on Windows even when it reads `null`. With
  any of these unmet it stays on npm and says why (ISSUE-174).
- **Pros**:
  - The serious row, a pipeline masking a real failure, becomes a correct RED.
  - Every row that works today keeps its exact argv.
  - A parse failure (`None`) falls back to today's path.
- **Cons**:
  - The direct run skips `pretest`/`posttest` and npm's `npm_*` environment.
  - A runner behind an unknown wrapper is still not found.
- **Trade-off**: +0 added refusals of a measured-working row, +1 code path (direct `sh -c`), −1 `pretest` run on that path only.

### Option C: Invoke the runner directly for every JS project
- **Approach**: Identify the runner from `package.json` and always run it as
  `npx <runner> <scope>`, ignoring `scripts.test`.
- **Pros**:
  - The status is always the runner's.
- **Cons**:
  - It discards the project's flags, config path and wrappers
    (`react-scripts test`, `nx`), which ISSUE-122 measured as the common
    unidentified case.
  - It changes the argv of every single-command project, which breaks AC 5.
- **Trade-off**: argv changes for 100% of npm projects, against 0 for Option B; −1 source of truth (`scripts.test`).

## Decision

**Chosen: Option B**

The trade-off line "+0 added refusals of a measured-working row" decides it.
Option A refuses `tsc && jest`, which delivers its scope correctly today.
Option C changes every project's argv. Option B moves only the rows that are
wrong today, and its fallback for anything it cannot read is today's path.

## Trade-offs Accepted

- On the direct path, `pretest`/`posttest` and npm's `npm_*` environment do
  not run. The gate prints that it ran the command directly.
- `./a.sh && ./b.sh`, where `a.sh` is the runner but is not recognised, stays
  on npm. The gate prints which command received the scope and does not claim
  that command is the runner.
- `tsc && jest` with a failing `tsc` still returns tsc's status and is read as
  RED. Fixing that needs knowing which command failed, which is ISSUE-135's
  subject (which tests ran).
- `npm-run-all`, `concurrently` and workspace fan-out are unmeasured and stay
  on npm.
- A runner behind a context-setting prefix (`cd pkg && jest | tap-spec`), or
  one whose words the shell would expand (`jest --maxWorkers=$JOBS | x`),
  stays on npm and keeps today's misdelivery. The gate says so. Running the
  prefix as well would mean rebuilding shell text from parsed words, which
  loses expansion (PR #213 review).
- The direct run's PATH carries `node_modules/.bin` for the worktree and every
  ancestor, nearest first, as npm's does.
- Every reason not to run a runner directly falls back to npm's route, never
  to a new refusal: a redirected runner (`jest 2>err.log && echo done`) and a
  project with `pretest`/`posttest` keep 0.13.3's behaviour. The direct shell
  is resolved before `node_modules/.bin` is put in front (PR #213 review
  round 2). The direct command is re-joined from parsed words, so it runs only
  when that re-join reproduces the script's text: a quoted assignment
  (`NODE_OPTIONS="a b"`), a quoted operator (`-t "&&"`) or a glued
  redirection (`--json>out.json`) keeps npm (round 3). A first-command runner before a
  trailing subshell (`jest && (echo done)`) is run directly rather than
  declined, and npm's own `node-options` config (read with `npm config get
  node-options`, so project, user and global `.npmrc` all count) sends the
  route back to npm, because a direct run would not pass it as NODE_OPTIONS
  (round 5). Other npm-provided environment (`npm_package_*`,
  `npm_lifecycle_event`, `INIT_CWD`) is not reproduced; a script reading it
  through `$` already stays on npm.
- The GREEN leg and the smoke run unscoped, so delivery does not apply to
  them. Pipeline status masking there (`jest | tee` returning 0 while jest
  fails) is not addressed here.

## Migration

1. Factor the ISSUE-136 tokenizer into `_split_test_script` (commands, or
   `None`), and keep `_last_command_binary` on top of it with identical
   results (its tests pin it).
2. Add `_red_npm_route(wt)`, which returns `npm`, `direct <command>` or
   `cannot <reason>`, with the notes to print.
3. In `verify_implement_red`'s npm branch, build the direct `sh -c` argv for
   `direct`, FAIL as inconclusive for `cannot`, and leave `npm` untouched.
4. Pin each route with tests at real npm, using fake runners that dump `"$@"`.

No data or schema migration.

## Rollback

`git revert` of the implementing commit. Signal: a RED verdict that differs
from a manual scoped run for a compound script, or a refused single-command
project. Rollback takes one commit; no state is written.

## Open Questions

1. Should the GREEN leg and the smoke detect a status-masking pipeline
   (`|`, `;`, `||` with the runner first) and say so? Owner: kit maintainer;
   by the next field report of a green `jest | tee` failure.
2. `npm-run-all`, `concurrently` and workspaces need a real measurement before
   any of them leaves the npm path. Owner: kit maintainer; by ISSUE-173's
   review.
