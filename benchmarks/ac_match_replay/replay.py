"""Replay keyword rules for `tests-written` AC coverage (ISSUE-195).

Each behavioural AC of every done issue whose PR squash commit is on main is
matched against the test files that commit changed (its OWN issue's tests)
and against the test files of one other, randomly chosen, done issue. A good
rule covers the first and not the second. Prints one row per rule.

    python3 benchmarks/ac_match_replay/replay.py [--repo .] [--unit file|function]
                                                 [--common-cut 1.0] [--seed 7]
"""
from __future__ import annotations

import argparse
import math
import random
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

TEST_FILE_RE = re.compile(
    r"(^|/)tests?/.*\.(py|ts|js)$|test_[^/]*\.py$|\.(test|spec)\.[jt]sx?$")
UNIT_SPLIT = re.compile(r"\n(?=[ \t]*(?:async\s+)?def test|[ \t]*(?:it|test)(?:\.\w+)?\()")
RULES = {
    "any keyword, all files (current)": None,
    ">=2 keywords": lambda k: min(2, k),
    ">=3 keywords": lambda k: min(3, k),
    ">=ceil(k/3)": lambda k: max(1, math.ceil(k / 3)),
    ">=ceil(k/2)": lambda k: max(1, math.ceil(k / 2)),
    ">=k-1": lambda k: max(1, k - 1),
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(
        "Share of done issues' ACs each keyword rule covers with their own "
        "issue's tests versus another issue's tests."))
    ap.add_argument("--repo", default=".")
    ap.add_argument("--unit", choices=("file", "function"), default="function")
    ap.add_argument("--common-cut", type=float, default=1.0,
                    help="drop keywords found in more than this share of all test files")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args(argv)
    repo = Path(args.repo).resolve()
    sys.path.insert(0, str(repo / "scripts"))
    import validate_issues as vi
    import verify_checkpoint as vc

    def git(*a: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *a], capture_output=True,
                              text=True, errors="replace").stdout

    by_pr: dict[str, str] = {}
    for line in git("log", "--format=%H %s", "HEAD").splitlines():
        h, _, s = line.partition(" ")
        m = re.search(r"\(#(\d+)\)\s*$", s)
        if m:
            by_pr.setdefault(m.group(1), h)

    contents: dict[str, list[str]] = {}
    acs: list[tuple[str, list[str]]] = []
    text = (repo / "issues.md").read_text(encoding="utf-8")
    for m in re.finditer(r"(?ms)^### (ISSUE-\d+):.*?(?=^### ISSUE-|\Z)", text):
        iid, block = m.group(1), m.group(0)
        if vc._extract_field(block, "Status") != "done":
            continue
        pr = re.search(r"(\d+)\s*$", vc._extract_field(block, "PR") or "")
        if not pr or pr.group(1) not in by_pr:
            continue
        ac_items = re.findall(r"^- \[[ x]\] (.+)$",
                              vi._extract_section(block, "Acceptance Criteria"), re.MULTILINE)
        h = by_pr[pr.group(1)]
        files = [f for f in git("show", "--name-only", "--format=", h).splitlines()
                 if TEST_FILE_RE.search(f)]
        texts = [unicodedata.normalize("NFC", git("show", f"{h}:{f}")).lower() for f in files]
        texts = [t for t in texts if t]
        if not texts:
            continue
        contents[iid] = texts
        for ac in ac_items:
            if vi.process_ac_commands(ac) is not None:
                continue
            kws = list(dict.fromkeys(vc._ac_old_keywords(ac)[:7]))
            if kws:
                acs.append((iid, kws))

    everything = [t for ts in contents.values() for t in ts]
    share = {}
    for _, kws in acs:
        for k in kws:
            if k not in share:
                share[k] = sum(k in t for t in everything) / len(everything)
    acs = [(i, [k for k in kws if share[k] <= args.common_cut]) for i, kws in acs]

    def units(texts: list[str]) -> list[str]:
        return texts if args.unit == "file" else [u for t in texts for u in UNIT_SPLIT.split(t)]

    def covered(kws: list[str], texts: list[str], need) -> bool:
        if not kws:
            return False
        if need is None:
            return any(k in t for t in texts for k in kws)
        return any(sum(k in u for k in kws) >= need(len(kws)) for u in units(texts))

    rng = random.Random(args.seed)
    ids = sorted(contents)
    other = {n: rng.choice([i for i in ids if i != iid]) for n, (iid, _) in enumerate(acs)}
    if not acs:
        print("no done issue with a PR commit on HEAD and test files")
        return 1
    print(f"{len(acs)} behavioural ACs of {len(contents)} done issues; unit={args.unit}, "
          f"common-cut={args.common_cut}")
    print(f"{'rule':34} {'own issue':>10} {'other issue':>12}")
    for name, need in RULES.items():
        own = sum(covered(kws, contents[iid], need) for iid, kws in acs)
        wrong = sum(covered(kws, contents[other[n]], need) for n, (_, kws) in enumerate(acs))
        print(f"{name:34} {own / len(acs):>10.0%} {wrong / len(acs):>12.0%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
