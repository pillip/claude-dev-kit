# AC keyword-match replay (ISSUE-195)

Asks whether ANY keyword rule could make `implement/tests-written` tell an
AC's own tests from someone else's. Each behavioural AC of every done issue
(whose PR squash commit is on `HEAD`) is matched against the test files that
commit changed, and against the test files of one other done issue chosen at
random (`--seed`).

```bash
python3 benchmarks/ac_match_replay/replay.py                 # one test function per unit
python3 benchmarks/ac_match_replay/replay.py --unit file
python3 benchmarks/ac_match_replay/replay.py --common-cut 0.5  # drop words in >50% of test files
```

Measured 2027-01-02 on `main` — 495 behavioural ACs of 117 done issues:

| rule | unit | common-cut | own issue | other issue |
|---|---|---|---|---|
| any keyword (the rule before ISSUE-195) | all files | — | 100% | 89% |
| ≥2 keywords | function | — | 94% | 57% |
| ≥3 keywords | function | — | 83% | 31% |
| ≥2 keywords | function | 0.5 | 82% | 27% |
| ≥3 keywords | function | 0.5 | 58% | 9% |
| ≥2 keywords | function | 0.3 | 59% | 9% |

No row keeps the right tests covered while rejecting the wrong ones, so the
owner chose markers: each test names the AC it covers (`<ISSUE-ID> AC-<n>`)
and the checkpoint reads the names. The keyword rule is kept unchanged as the
fallback for a branch with no markers, under a WARN.
