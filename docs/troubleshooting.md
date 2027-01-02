# Troubleshooting — claude-dev-kit

Common issues and solutions when using the claude-dev-kit pipeline.

## Checkpoint Failures

### Problem: verify_checkpoint.py fails with "command not found"
- **Symptom**: Exit code 127, error message mentions `gh: command not found`
- **Cause**: GitHub CLI (`gh`) is not installed or not in PATH
- **Solution**: Install `gh` via `brew install gh` (macOS) or see https://cli.github.com/. Then run `gh auth login`.

### Problem: Checkpoint times out
- **Symptom**: Exit code 124, error message mentions "timed out"
- **Cause**: Network issues or GitHub API rate limiting; or, for test-phase checkpoints (implement `red`/`test`, ship `smoke`), a test suite that runs longer than the test timeout (default 600 seconds). The same timeout applies to the platform `unit` gate run by `scripts/verify_gates.py` (e.g. during ship's blocking gates)
- **Solution**: For network commands, check your internet connection; if rate-limited, wait a few minutes and retry (the script retries automatically up to 2 times). For slow test suites, raise the timeout via the `KIT_CHECKPOINT_TEST_TIMEOUT` env var (seconds), e.g. `KIT_CHECKPOINT_TEST_TIMEOUT=1200`. Invalid or non-positive values fall back to the default. Note: a RED-phase run that times out is reported as inconclusive and FAILS — a timeout is not accepted as proof of a failing suite.

### Problem: Checkpoint fails with "issues.md not found"
- **Symptom**: FAIL message mentioning issues.md path
- **Cause**: Running verify_checkpoint.py from a worktree where issues.md doesn't exist
- **Solution**: The script should auto-detect the repo root. Ensure `scripts/worktree.sh` exists or that you're in a valid git repository.

### Problem: Visual-diff / computed-styles gate reports "browser unavailable"
- **Symptom**: The visual-diff or computed-styles gate is skipped with a "browser unavailable" note on stderr
- **Cause**: Playwright/Chromium is not installed, and by default the gate will not install it — a review/CI gate must not mutate its environment or hit the network as a silent side effect
- **Solution**: Set `KIT_ALLOW_BROWSER_INSTALL=1` to auto-install Playwright + Chromium before the gate runs. If you leave it unset the skip is intentional, not a failure.

### Problem: Sprint queue PR merge-state probe is slow or hangs
- **Symptom**: The sprint queue stalls while checking a PR's merge state against an offline or hung `gh`
- **Cause**: The `gh pr view` merge-state probe in `scripts/sprint_queue.py` is timeout-bounded so a stuck `gh` never blocks the frequently-run queue
- **Solution**: `KIT_SPRINT_QUEUE_GH_TIMEOUT` defaults to `10` seconds; on timeout the probe degrades to a phase-only decision. Override the bound by exporting `KIT_SPRINT_QUEUE_GH_TIMEOUT=<seconds>`.

### Problem: Sprint queue emits `SHIP` instead of `FINALIZE` with a "refusing PR ref" warning
- **Symptom**: a reviewed issue whose PR is already merged is still queued as `SHIP` (not `FINALIZE`), and stderr carries `Warning: refusing PR ref '...' read from the issues.md 'PR:' field`
- **Cause**: the `PR:` value in `issues.md` is not one of the three accepted forms, so the ISSUE-073 whitelist refuses to hand `gh` a ref whose **shape** it cannot confirm. What the whitelist attests is narrow and worth stating exactly: the value is not option-shaped and is `github.com`-hosted — **not** that the ref denotes this issue's PR. Common triggers, in order of likelihood:
  - a **compound** value such as `#122 https://github.com/<owner>/<repo>/pull/122` (two of which exist in this repo's own Board)
  - a `/files`- or `/commits`-suffixed PR URL pasted from the browser address bar, or a `www.github.com` host — `gh` itself resolves both, so these refuse a ref that would otherwise have worked. The whitelist is deliberately narrower than `gh`; widening it for an unattested shape is the fail-open direction.
- **Solution**: normalize the `PR:` field to a single accepted form — `123`, `#123`, or the full `https://github.com/<owner>/<repo>/pull/123` URL. The refusal is fail-safe, not a blocker: the ship path still runs and the real `gh pr merge` surfaces the true state. Normalizing also removes a reader divergence — `scripts/verify_checkpoint.py` reads the same field with a trailing-digits `re.search`, so it accepts compound values that `sprint_queue.py` refuses.

### Problem: a worktree is missing `.env` / other gitignored run-time files
- **Symptom**: code in a worktree under `.worktrees/<branch>/` fails or runs unconfigured because `.env`, `.env.local` or another gitignored run-time file is missing, while the same code works in the main checkout
- **Cause**: `git worktree add` materialises **tracked content only**. Checkpoints install `node_modules` into the worktree, but nothing copied the gitignored files the project needs at run time
- **Fix**: create a `.worktreeinclude` at the repo root using `.gitignore` syntax and list those files (`.env.local`, `config/secrets.json`, …). `worktree.sh create` copies each file that **matches a pattern AND is gitignored**; the AND is deliberate, so tracked files are never duplicated. Log lines go to stderr as `worktree.sh: copied <path>`
- **Refused with a WARNING, by design**: a declared file is declined rather than forced when the destination disagrees with your working copy — the worktree already has the path (the branch tracks it), the worktree has a **symlink** at the path *or anywhere above it* (copying would write through it, outside the repo), or the branch does not gitignore the path (the copy would be committable). It is also declined when `test -f` sees no regular file at it here, and when git reports a bare directory entry (which it does at a nested repository), since this copies files. Each of those names the file and the reason on stderr, and none of them fails worktree creation
- **Three cases are silent**, because the copier never sees the file: (a) `.worktreeinclude` matches it but `.gitignore` does not — the AND doing its job, and the likeliest one; (b) it is inside a **submodule**; (c) it is inside a **nested repository** and the pattern names the file rather than the directory. The last two are `git ls-files` declining to look inside another repository. Check in that order: is it actually gitignored, and is it inside another git repository?
- **If a path is named as "refuses to say whether it gitignores that path"**: `git check-ignore` returned a fatal for that one path — most often because the destination branch tracks a **submodule** there. Only that path is affected; the rest of the declared set is copied normally
- **If NOTHING was copied and no file is named**: the declared set could not be listed at all — `.worktreeinclude` unreadable or missing, or `$TMPDIR` missing or read-only. The message says which
- **A declared symlink arrives as a content snapshot**, not as a link: if `.env` points at a shared file outside the repo, the worktree gets a copy of the bytes, so an edit inside the worktree does not write through to the shared file
- **If nothing is copied and the third warning appears**: your `.gitignore` is probably uncommitted, so the branch does not carry it and the destination cannot know the path is ignored. Commit `.gitignore`
- **Note**: an existing worktree is **not** retrofitted — `create` returns early when the directory exists, so adding an entry afterwards does not reach worktrees already made. Remove and recreate it, or copy the file by hand. A copy that fails warns and does not fail creation

### Problem: `worktree.sh create` / `wt_setup.sh` refuses with a `reason=` on stderr
- **Symptom**: non-zero exit, nothing on stdout (so `WT="$(bash scripts/wt_setup.sh <branch>)"` fails), and a stderr line of the form `worktree.sh: ERROR: refusing to create worktree for '<branch>': reason=<code> — …`
- **Cause**: the branch exists only on the remote (its local ref was deleted — `worktree.sh remove` deletes it unconditionally on every review-phase cleanup) but the remote tip cannot be established. Rather than re-root the branch onto your current HEAD and lose the reviewed commits, `create` refuses. The codes:
  - `reason=remote-unreachable` — `origin` is configured but could not be read (offline, moved, unauthenticated).
  - `reason=no-remote-configured` — a stale `refs/remotes/origin/<branch>` exists but no remote named `origin` is configured.
  - `reason=no-such-remote-ref` — `origin` no longer has the branch; the local remote-tracking ref is stale.
  - `reason=remote-fetch-timeout` — the consultation exceeded the wall-clock bound.
  - `reason=remote-fetch-failed` — `origin` advertised the branch but fetching it failed.
- **Solution**: restore access to the remote and re-run, or raise `KIT_WORKTREE_FETCH_TIMEOUT=<seconds>` (default `60`) for a merely slow remote. If the remote branch is genuinely gone and you want a fresh branch from your current base, prune the stale ref first: `git remote prune origin` (or `git update-ref -d refs/remotes/origin/<branch>`). Nothing is created by a refusal — no local branch, no worktree directory — so retrying is safe.

### Problem: `worktree.sh create` warns about a divergence
- **Symptom**: `worktree.sh: WARNING: divergence for '<branch>': local <sha> vs origin/<branch> <sha> — …; resolving to the LOCAL ref`
- **Cause**: both `refs/heads/<branch>` and `refs/remotes/origin/<branch>` exist at different shas. The local ref always wins — forcing the remote over it would discard unpushed local commits.
- **Solution**: the worktree is usable as-is; reconcile deliberately with `git merge`, `git rebase`, or `git reset --hard origin/<branch>` once you know which side you want. Note the origin sha in the warning is the **cached** remote-tracking ref — no fetch runs on this path — so run `git fetch origin <branch>` before trusting the comparison.

## Sprint Queue Visibility

### Problem: Sprint queue exits 2 refusing to dispatch off an "under-read roster"
- **Symptom**: `scripts/sprint_queue.py next-action` prints **nothing** on stdout and exits `2`; stderr opens with `Error: N Issue Progress roster row(s) were not parsed — refusing to dispatch off an under-read roster` and then names the offender on a `First unparsed row:` line. `/sprint` stops the loop, since it treats a non-zero exit with no JSON output — and a `validate` exit `3` (roster boundary refused, which *does* print JSON) — as a hard stop
- **Cause**: the queue reads **exactly** the contiguous pipe rows of the `## Issue Progress` table — per GFM the table ends at the first line that is not a table row (blank, whitespace-only, prose, or a heading of **any** level), and a row must carry exactly 5 cells (`Issue | Status | Attempts | Last Error | Phase`). Dropped rows are refused rather than ignored because a dropped row is not merely absent: the issue still reads `Status: backlog` in `issues.md`, so the queue would re-materialize it as fresh backlog work and re-run an already-reviewed issue from scratch (the synthesized row also resets Attempts to 0, so the ≥3-attempt escalation never fires). Two triggers:
  - a stray blank, **whitespace-only** (invisible in an editor), or prose line inside the table — every row beneath it is dropped
  - a row whose cell count is not 5 — most often an unescaped `|` in the `Last Error` cell, since that text is executor output
- **Solution**: apply the fix the error already names — delete the stray line, escape `|` as `\|` inside cells, or move non-roster rows under their own heading. A `### …` subsection table (e.g. `### Review outcomes`) and a fenced code-block example are both excluded by design, so neither is ever the cause. `validate` keeps its JSON verdict and exit code unchanged, but prints the same cause as `Warning: N Issue Progress roster row(s) were not parsed (stray line inside the table, or a non-5-column row); first: …` on stderr — so a target that reports `stuck` right after a successful phase is explained there

### Problem: Sprint reports DONE while `issues.md` still has backlog issues
- **Symptom**: `scripts/sprint_queue.py next-action` prints `"action": "DONE"` together with a `"stranded": ["ISSUE-NNN", ...]` list and a warning appended to `reason`
- **Cause**: those issues are registered in `issues.md` with `Status: backlog` but have no row in the `docs/sprint_state.md` Issue Progress table, and the queue could not dispatch them — either an unresolved `Depends-On`, or the above-boundary dispatch gate holding them back (see "flagged in `unrostered` but never dispatched" below). The `stranded` list names the issues, not the cause, and a blocker can itself be an issue the queue does not list (see below). The action stays `DONE` and the exit code stays `1`, exactly as for a clean sprint, so the `stranded` key and the `reason` warning are the only signal
- **Solution**: read the bracketed `[roster-watermark: …]` / `[dispatch: …]` notes in `reason` to tell the two causes apart, then resolve the blocking dependency, or add rows for the issue **and its blocker** to the Issue Progress table (column order `Issue | Status | Attempts | Last Error | Phase`, with `backlog` in the Phase cell) and re-run `/sprint`

- **Symptom**: `next-action` prints an `"excluded"` list — on ANY action, not just `"action": "DONE"` — and, on a `DONE`, a `reason` saying N rostered issue(s) "never ran"
- **Cause**: those issues ARE in the `docs/sprint_state.md` Issue Progress table — unlike `stranded`, which is about issues with no row at all — and the queue could not dispatch any of them. The `cause` field says which of three: `manual` (`Manual: true` in `issues.md`, so no iteration can ever pick it up — a person has to), `unresolved-dependency` (the `detail` names the blocking issues, up to five), or `unrecognised-phase`. Only the cell's LEADING WORD is read, with decoration stripped, so `shipped (merged in PR #42)`, `**shipped**` and `✅ shipped` all count as shipped and are never reported. `unrecognised-phase` covers two distinct cases and the `detail` says which: (a) the leading word IS a real phase but the cell carries an annotation, and dispatch matches the cell exactly — so the annotation alone made the row invisible to both dispatch and escalation (this is the common case, and this repo's own archived sprint states contain it); or (b) the leading word is not a phase at all. The exit code is no help: `DONE` and `STUCK` exit 1 whether or not the key is present, and every other action exits 0 whether or not it is — so the key and, on a `DONE`, the `reason` are the only signal
- **Fix**: for `manual`, do the work or re-file it; for `unresolved-dependency`, resolve or drop the named blocker — note that a `Manual: true` issue at the head of a chain silently strands everything behind it, so fix the head first; for `unrecognised-phase`, read the `detail` first: if the leading word is already a real phase, the vocabulary is fine and the annotation is what hid the row; if it is not, the cell needs a real phase name. **Read the annotation before deleting it** — `backlog (blocked — do NOT auto-dispatch)` and `reviewed — ROLLED BACK, do not ship` are warnings, not bookkeeping, and stripping them dispatches work that was explicitly held back. The engine cannot tell the two apart, so it states the condition and prescribes nothing. (`shipped — ROLLED BACK` cannot produce this cause at all — a `shipped` head is read as finished — but it is the same trap on the dependency note.) A row with an unrecognised phase is invisible to the `in_flight → STUCK → attempts ≥ 3` escalation as well as to dispatch, so it will never surface any other way
- **Note**: the key appears on **every** action, not only `DONE` — if an iteration skips a rostered row, that row is named from that iteration onward. An earlier revision of this entry said the key was `DONE`-only and told you to "run `next-action` once more" at close; that was wrong twice over, because re-running cannot change the sprint state and so returns the identical response

### Problem: A newly filed issue is never picked up by the sprint queue
- **Symptom**: an `issues.md` issue with `Status: backlog` is neither dispatched nor listed in `next-action`'s `unrostered` field
- **Cause**: an issue with no Issue Progress row is auto-considered only when its number is **above** the sprint's roster boundary, `Manual` is not `true`, and `Status` is exactly `backlog` — an annotated value such as `backlog (blocked on vendor)` is deliberately not admitted, so the queue fails closed rather than dispatching something a human gated. The boundary is pinned once at sprint start as `- Roster-Watermark: ISSUE-NNN` in the `## Meta` block of `docs/sprint_state.md`, so it no longer drifts upward as the roster grows and an issue reported once keeps being reported. If that field is absent, malformed, duplicated, or outside `## Meta`, the queue falls back to re-deriving the boundary as the highest `ISSUE-NNN` in the table — and under that fallback rostering a higher-ID issue first does drop its lower-ID siblings below it
- **Solution**: check `reason` for the `[roster-watermark: …]` note. `pinned at ISSUE-NNN` means the boundary is in force (the `X of Y` count is the counter-evidence: `0 of 12` means the pin is suppressing everything); `rejected (…)` or `absent from ## Meta` means fix the `## Meta` field rather than re-ordering the roster. Otherwise add a row for the issue to the Issue Progress table — a rostered issue is always considered, whatever its number — and keep `Status:` to the bare `backlog` keyword, putting qualifiers elsewhere in the issue body

### Problem: A dependent issue never starts although its dependency's PR is merged
- **Symptom**: the dependency shows `Status: doing` with a `PR:` that is merged on GitHub, and `sprint_queue` keeps its dependents blocked; the Board shows it open
- **Cause**: since ISSUE-105 `done` is written by `/ship` after the merge; a PR merged any other way (the GitHub UI, a standalone `/implement` merged by hand) leaves the record at `doing`
- **Solution**: `python3 scripts/registry_reconcile.py issues.md` lists each issue whose recorded PR is merged with the change it would make (`doing -> done, Board ticked`, or `Board ticked` for a `done` issue whose box was missed) and reports a PR closed unmerged or one `gh` cannot read; apply with `bash scripts/registry_edit.sh issues.md -- python3 scripts/registry_reconcile.py --apply issues.md`, then commit `issues.md` on main. Run it from the main checkout (the lock is on main's file). A spec-only PR (`issue/<ID>-spec`) is left `doing` on purpose. Exit 1 means at least one `REPORT:` line — a PR closed unmerged, one `gh` cannot read, a `PR:` field naming none or several, a PR merged from another branch, or a `done` record `ship/registry` would still reject — each left for you; a report never writes

### Problem: A discovered issue is flagged in `unrostered` but never dispatched
- **Symptom**: `next-action` lists the issue in `unrostered` (and in `stranded` on a `DONE`) but never in `targets`; `reason` carries `[dispatch: N above-boundary issue(s) flagged but NOT dispatched — set KIT_SPRINT_DISPATCH_ABOVE_WATERMARK=1 to dispatch them: …]`
- **Cause**: working as designed. Board issues **above** the pinned `Roster-Watermark` boundary are surfaced but deliberately not driven through implement → review → merge, so a sprint scoped on older debt cannot auto-pull in everything filed since. The gate keys on the field being **present**, so a malformed `Roster-Watermark` closes it too; with **no** field at all the gate is open and above-boundary work is dispatched as it was before this behaviour existed — though inside a `/sprint` run that open gate survives at most one iteration, because step 4f's `validate` refuses a `Status: running` sprint_state with no accepted field (`valid: false`, exit `3`). The residual window is real but bounded: a sprint whose state file is *already* field-less when step 4b runs can still dispatch once before 4f halts the loop
- **Solution**: roster the issue explicitly (add its Issue Progress row) to work it in this sprint, leave it for the next sprint, or export `KIT_SPRINT_DISPATCH_ABOVE_WATERMARK=1` (also `true`/`yes`/`on`) to widen dispatch for the whole run — when set, `reason` names the knob, so the widening stays visible in the sprint log

## GitHub Authentication

### Problem: `gh auth status` fails
- **Symptom**: Skills stop at pre-condition check with auth error
- **Cause**: Not logged into GitHub CLI
- **Solution**: Run `gh auth login` and follow the prompts. Use HTTPS protocol for simplest setup.

### Problem: `gh issue create` or `gh pr create` fails with 403
- **Symptom**: Permission denied when creating issues or PRs
- **Cause**: Token lacks required scopes
- **Solution**: Run `gh auth refresh -s repo` to add the `repo` scope.

## Worktree Issues

### Problem: Worktree creation fails with "already exists"
- **Symptom**: `scripts/worktree.sh create` fails
- **Cause**: A previous run left a stale worktree
- **Solution**: List worktrees with `git worktree list`, then remove the stale one with `cd "$(bash scripts/worktree.sh root)" && bash scripts/worktree.sh remove <branch>`.

### Problem: Shell stuck in deleted worktree directory
- **Symptom**: Commands fail with "No such file or directory" after worktree removal
- **Cause**: The `cd` and `remove` commands were run in separate shell invocations
- **Solution**: Always combine as: `cd "$(bash scripts/worktree.sh root)" && bash scripts/worktree.sh remove <branch>`. Navigate to the repo root first.

### Problem: Worktree not found for issue
- **Symptom**: FAIL message "no worktree found matching 'issue-NNN'"
- **Cause**: Worktree was never created, or the branch slug doesn't match the expected pattern
- **Solution**: Create the worktree with the correct slug: `bash scripts/worktree.sh create <type>/<issue-slug>`.

## validate_issues.py Warnings

### Problem: "circular dependency detected"
- **Symptom**: validate_issues.py reports a cycle in Depends-On references
- **Cause**: Two or more issues form a dependency loop (A→B→A)
- **Solution**: Edit `issues.md` to break the cycle. Usually one dependency is incidental and can be removed.

### Problem: "dependency chain depth is N (warning: > 3)"
- **Symptom**: One warning for the file, naming the deepest issue and how many issues are deeper than 3
- **Cause**: Issues are over-decomposed or have unnecessary sequential constraints — or the PRD requires its stages to run in order
- **Solution**: Review the dependency chain. If some Depends-On links are not essential, remove them to allow parallel work. If the order is the spec, leave the chain: it is a warning, and `/kickoff` and `/issue` do not retry the planner for it.

### Problem: "Status is 'done' but its Board box is unticked" (with `--board-parity`)
- **Symptom**: a warning per issue whose Status and Board box disagree — a finished issue (`done`, `drop`) unticked, or an unfinished one ticked (ISSUE-197)
- **Cause**: the record was finished in one place only, usually a PR merged outside `/ship`
- **Solution**: for a merged PR, run `scripts/registry_reconcile.py` (above), which ticks the box after checking the merge with `gh`; otherwise fix the box or the Status by hand. It is a warning: the exit code does not change

### Problem: "Depends-On references ISSUE-XXX which does not exist"
- **Symptom**: Dangling reference in Depends-On field
- **Cause**: Referenced issue was removed or renumbered
- **Solution**: Update the Depends-On field to reference the correct issue ID, or set to "none" if no dependency exists.
