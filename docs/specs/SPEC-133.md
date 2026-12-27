# SPEC-133: Contain author-written reference paths that sub-agents read

> Linked Issue: ISSUE-133
> Status: `draft`
> Date: 2026-12-27
> Author: pillip

## Problem

`/implement` and `/review` can only be pointed at kit-generated docs, prototypes,
or Figma URLs. A project whose design already exists as local files — reference
PNGs, a static HTML board — has no first-class way to make the developer and
`ui-reviewer` consult them, so the exact strings and token values in those files
reach neither. ISSUE-133 adds a `References:` field carrying repo-relative paths
or globs.

The decision that has to be made before any of it ships is the containment rule.
`References:` is **author-written text that becomes a path a sub-agent reads**, so
a wrong rule either lets an agent read outside the repository or refuses a
designer's legitimate file. ISSUE-133's own notes name it as the
security-relevant part, and this repository's recorded lesson is that *"a
containment boundary derived from writable in-tree metadata is ATTACKER-derived
— and 'the new root contains the old one' is not a containment check."*

## Context

**Measured 2026-12-27 on macOS/APFS (case-insensitive)** against a fixture
repository containing a symlink to a file outside it, a symlinked directory
pointing outside it, a symlink to an in-repo file, an untracked-but-present PNG,
and a hardlink to a file outside it. Twelve reference shapes, three candidate
rules. The platform is recorded because two verdicts depend on it:
`DESIGN/HOME.PNG` resolves here and would be refused on a case-sensitive
filesystem, and a path containing a NUL byte raises `ValueError` from `lstat`
rather than returning a verdict — so the implementation must catch `ValueError`
and REFUSE rather than propagate.

| reference | should be allowed | textual+`resolve` | +no symlink component | +git-tracked |
|---|---|---|---|---|
| `design/home.png` | yes | yes | yes | yes |
| `design/board.html` | yes | yes | yes | yes |
| `design/untracked.png` | yes | yes | yes | **no** |
| `design/alias.png` → in-repo file | yes | yes | **no** | **no** |
| `/etc/passwd` | no | no | no | no |
| `../outside/secret.txt` | no | no | no | no |
| `https://example.com/a.png` | no | no | no | no |
| `design/../../outside/secret.txt` | no | no | no | no |
| `design/link.txt` → outside | no | no | no | no |
| `design/elsewhere/secret.txt` → through a symlinked dir | no | no | no | no |
| `design/missing.png` | no | no | no | no |
| `design/passwd.txt` → hardlink to `/etc/passwd`, untracked | no | **yes** | no | no |
| **wrong** | | **1 / 12** | **2 / 12** | **3 / 12** |

Neither stricter candidate is strictly dominated, which is what the first
version of this SPEC got wrong. Both fail in the direction this repository
forbids outright — the no-symlink rule refuses a symlink to a file that *is* in
the repo, and the git-tracked rule additionally refuses a PNG a designer just
added — but the git-tracked rule ALSO catches the untracked hardlink that the
chosen rule allows. The choice is between one false pass inside a stated
boundary and two refusals of correct work.

**A second measurement changed what the rule is allowed to claim.** Running
`resolve()` + `is_relative_to(root)` + `exists()` with the textual rejects
removed entirely is also **0 wrong on 10 of those cases**. The textual checks for
`/`, `..` and `://` therefore contribute **nothing to containment** — they
produce a precise message ("absolute path" rather than "outside the repository")
and nothing more. Describing them as the security mechanism, or as
defence-in-depth, would be the dead-guard class this repo forbids.

One case distinguishes them at all: a repository that literally contains a file
at `https:/example.com/a.png`. `(root / "https://example.com/a.png").resolve()`
lands inside the root, so resolve-only ALLOWS it while the `://` check refuses
it. That is a difference in the SPELLING that reaches the agent, not in what it
can read — measured, the same file is reachable through `**/*.png` regardless —
so all three textual checks are DIAGNOSTICS satisfying ISSUE-133's AC-2, and
none of them is load-bearing for containment. The first version of this SPEC
called the `://` check load-bearing; under its own anti-dead-guard rule above,
that overstated it.

Bounding constraints:

- ISSUE-133 **depends on ISSUE-132** because both edit the same `/implement` step
  2b template block; in either order without the dependency one rewrites the
  other's block.
- The repo rule: a control may license a false pass only inside a STATED
  boundary, and may **never** license blocking legitimate work.
- ISSUE-133's own note: *"State in the review notes that the check is
  code-versus-reference. Claiming more than that is the over-claiming failure
  this repo keeps re-learning."*

## Options

### Option A: Textual rejects as the control, no resolution

- **Approach**: Reject an entry that starts with `/`, contains `..`, or contains
  `://`. Accept everything else and hand it to the sub-agent.
- **Pros**:
  - No filesystem access in the validator; trivially fast and deterministic.
- **Cons**:
  - **Does not contain anything.** A tracked symlink — `design/link.txt` pointing
    at `/etc/passwd`, or `design/elsewhere/` pointing at a directory outside the
    repo — passes every textual test, and the sub-agent then reads through it.
    Measured: 3 of the 12 shapes escape (both symlinks and the hardlink).
  - Cannot tell a non-resolving entry from a resolving one, so ISSUE-133's AC-1
    (a reference that does not resolve must fail and name the path) is unmet.
- **Trade-off**: +0 filesystem calls, but 3 of 12 measured shapes ESCAPE the repository and 1 acceptance criterion is unmet.

### Option B: `resolve()` + `is_relative_to(root)` + `exists()`, with the textual rejects kept as diagnostics

- **Approach**: Each entry is joined to the repository root and resolved, which
  follows every symlink in the path. The entry is accepted only if the resolved
  real path stays inside the resolved root and exists. The textual checks run
  FIRST, and the SPEC and the code both state that they exist to name the failure
  precisely, not to contain anything — measured, none of the three changes a
  containment verdict. Globs expand against the root and each match goes through the
  same rule, with `is_file()` rather than `exists()` per match; a glob matching
  zero files is an error.
- **Pros**:
  - **1 wrong across 12 measured shapes** — the only miss is the untracked
    hardlink, stated as a residual below. Both symlink escapes are caught.
  - Accepts an untracked file and an in-repo symlink, which the stricter rules
    refuse.
  - Resolution is the same operation for a path and for a glob match, so there is
    one rule rather than two.
- **Cons**:
  - A TOCTOU gap: the validator resolves, and the sub-agent reads later. A
    symlink swapped between the two reads a different file. Not closed here —
    stated as a boundary below.
  - `resolve()` touches the filesystem for every entry, so a glob matching many
    files costs one `stat` each.
- **Trade-off**: 1 of 12 measured shapes wrong (a false pass, stated), +1 `stat` per reference, +4 STATED residuals, 0 acceptance criteria unmet, 0 refusals of correct work.

### Option C: Option B plus a git-tracked requirement

- **Approach**: As Option B, and additionally require `git ls-files
  --error-unmatch` to succeed for the entry.
- **Pros**:
  - A reference is then reviewable in the diff, not just present on one machine.
- **Cons**:
  - **Refuses `design/untracked.png`** — a PNG the designer just dropped in,
    which is the ordinary first state of every reference file. Measured as an
    over-refusal.
  - Also refuses `design/alias.png`, a symlink to an in-repo file.
- **Pros (added after review, because the first version of this con was false)**:
  - It catches **one escape Option B does not**: a HARDLINK to a file outside the
    repository. Measured — `os.link("/etc/passwd", "design/passwd.txt")` has no
    symlink for `resolve()` to follow, stays under the root, and `exists()` is
    true, so Option B ALLOWS it and the sub-agent reads `/etc/passwd`. Option C
    refuses it while it is untracked. (Once committed, both allow it — but then
    `git diff` shows the divergence when the outside file changes.)
- **Trade-off**: 2 of 12 measured shapes wrong, both OVER-refusals, +1 subprocess
  per reference, **+1 escape class prevented** (untracked hardlink out).

## Decision

**Chosen: Option B**

Option B is 0-wrong across the 11 shapes it was measured on while A escapes on 2
and C over-refuses on 2. The first version of this SPEC also said C "prevents
nothing B does not"; review falsified that, so the choice is a real trade rather
than a free one:

* C prevents **one** escape class B allows — an untracked HARDLINK to a file
  outside the repository, measured reading `/etc/passwd` through Option B.
* C costs **two** over-refusals, both on ordinary states: a file the designer
  has not committed yet, and a symlink to a file that IS in the repo.

B is still chosen, because blocking legitimate work is the direction this
repository's rule never licenses while a false pass is licensed inside a STATED
boundary — and the hardlink is now stated below. The threat model matters too: an
author who hardlinks a secret into their own branch to mislead a reviewer of that
branch is doing something `git diff` will show the moment the content diverges,
whereas an over-refusal stops work that is simply correct.

The second measurement is as important as the first: all three textual rejects
are **diagnostics**, and none of them changes a containment verdict. The `://`
check does change one SPELLING (a repository containing a path literally spelled
like a URL), but the same file is reachable through an ordinary glob, so it
contains nothing either. The code comment and the failure message must say that,
because a reader who believes the `..` check is what stops traversal will
eventually "simplify" the resolution away — which is the only thing here that
does contain.

## Trade-offs Accepted

- **TOCTOU is open and stated.** The validator and the `references` checkpoint
  resolve the path; the sub-agent reads it afterwards. A symlink swapped in
  between is read as a different file. Closing it would mean the gate handing the
  agent a resolved, pinned path — which is a bigger change than this issue, and
  the threat model here is an author misleading a reviewer of their own branch,
  not a remote attacker.
- **A hardlink to a file outside the repository is accepted.** Measured: there is
  no symlink for `resolve()` to follow, the path stays under the root, and
  `exists()` is true. This is the one escape Option C would have prevented, and
  it is the price of C's two over-refusals. A tracked hardlink is visible in
  `git diff` once the outside content diverges; an untracked one is not.
- **A gitignored file is accepted.** The rule deliberately admits untracked files
  — that is why Option C was rejected — so `References: .env` resolves, exists,
  and is handed to the sub-agent that writes PR bodies and review notes, without
  appearing in any diff. Scoping this out is a decision, not an oversight: the
  alternative is Option C's over-refusals.
- **`exists()` is not `is_file()`, and the implementation must be.** Measured,
  `exists()` admits a DIRECTORY (`References: design`), the repository root
  itself (`References: .`) and `.git/config`. ISSUE-133's AC-1 says "at least one
  existing **file** inside the repo", so the implementation uses `is_file()`
  per path and per glob match, and excludes `.git/`. Recorded here because the
  first version of this SPEC wrote the rule as `exists()` throughout and the
  three shapes above were never in the table.
- **Containment is against the repository root**, which `_repo_root()` derives by
  running `bash scripts/worktree.sh root` — in-tree, writable metadata. An author
  who can rewrite that script can move the boundary. Accepted because such an
  author already controls every script the gate runs; recorded so the next issue
  that widens the trust surface cannot cite this one as precedent.
- **The review notes claim only code-versus-reference.** No screenshot of the
  implementation is taken, so "the implementation matches the reference" is never
  asserted — only deviations establishable from the code. The notes must say so
  in words.
- **Figma stays the source of truth where Figma data exists.** References are
  additional context, never a replacement, and a Figma URL's current handling is
  unchanged.

## Migration

No data migration — the field is optional and absent from every existing issue.
Ordered steps:

1. Add the optional `References:` field to `templates/issues.md`, default `none`.
   Absence must be byte-identical to today.
2. Implement the rule once, in one place, and have both the validator and the
   `references` checkpoint call it — the same single-oracle pattern ISSUE-132
   established for `is_section_ref`, with a test that fails if a second copy
   appears.
3. Add the blocking `--phase references` checkpoint and its call site in
   `skills/implement/SKILL.md.tmpl`, **after ISSUE-132 has landed**, so the step
   2b block is edited once.
4. `/implement`'s developer handoff: images passed as images, HTML/CSS as text so
   exact values are quotable.
5. `/review` step 3.11 and `ui-reviewer`'s "Reference conformance" subsection,
   one entry per reference, each stating that no screenshot was taken.
6. Advisory "References" heading check in the `pr` phase.
7. Tests, including the eleven measured shapes as a parametrised table in both
   directions, a glob matching zero files and a glob matching several.

## Rollback

`git revert`. `References:` becomes inert text the validator ignores, the
checkpoint disappears, and both skills return to Figma-or-nothing. Existing
issues are unaffected because the field was optional from the start, so rollback
is a single revert with no cleanup — minutes.

Signal that would trigger it: a reference that resolves for the validator and not
for the sub-agent, or the reverse. That would mean the single oracle is not
single, which is the defect ISSUE-132 spent a round fixing in the adjacent
feature.

## Open Questions

- [ ] Should a glob matching many files be capped, and at what number, before the
      handoff becomes unreadable? — owner: pillip, by: ISSUE-133 implementation
- [ ] Does `ui-reviewer` read an image reference as an image today, or does it
      need an explicit instruction? Measured only that the path resolves, not
      that the agent consumes it. — owner: pillip, by: ISSUE-133 implementation
- [ ] Is the `pr`-phase References check advisory for a reason that survives
      review, given every other check in this change is blocking? —
      owner: pillip, by: ISSUE-133 implementation
