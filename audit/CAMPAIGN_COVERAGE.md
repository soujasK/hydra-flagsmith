# Campaign coverage accounting

## Root cause

Segment precedence varies two enabled states, three override values, and two document orders. That yields 12 distinct inputs after excluding the irrelevant noise trait. The old generator sampled up to 360 candidates for a 30-case request, deduplicated correctly, and returned 12 cases. The workbench treated normal iterator termination as completion. The CLI printed 12 individual results and exited 0 without an aggregate check.

## Implementation

- `hydra.py` now separates raw candidates from distinct validated cases. The shared campaign runner counts duplicates, rejected candidates, attempts, usable evaluations and evaluation errors. It reports explicit terminal states and machine-readable reasons. The known precedence space is derived from the same constant lists that drive generation.
- `workbench.py` migrates existing SQLite databases and commits coverage alongside each persisted result. Startup marks interrupted active runs failed and retains their last committed counts. Historical records retain their stored top-level state for API compatibility. Their coverage object distinguishes a short run and leaves unavailable generator counters null.
- `web/app.js` shows requested versus evaluated coverage and the termination explanation in both the ledger and history.
- The fuzz CLI defaults to requiring the full request. `--min-evaluated` is an explicit lower floor. The GitHub Actions job runs a 12-case coverage gate before reviewed contract replay.

## Exact reproduction

Same seed and scope before and after:

```text
python hydra.py fuzz --seed 7 --cases 30 --family segment-precedence
BEFORE exit=0 reports=12 summary=False
```

```text
python hydra.py fuzz --seed 7 --cases 30 --family segment-precedence --min-evaluated 30
AFTER exit=1
{"coverage": {"requested": 30, "generated": 29, "distinct_valid": 12, "duplicates": 17, "rejected": 0, "attempted": 12, "evaluated": 12, "evaluation_errors": 0, "attempt_limit": 360, "state": "generator_exhausted", "reason": "finite_scenario_space_exhausted"}, "minimum_evaluated": 30, "coverage_gate_passed": false}
```

A 12-case floor can pass with the same 12 evaluations. It leaves the 30-case request visibly unfulfilled. Other families and mixes do not have a proven finite cardinality. They may reach the attempt limit and report a partial result. A workbench deadline is cooperative between candidates and evaluations, and crash recovery retains the last committed checkpoint.

## Verification commands

- `python -m unittest -v test_campaign_coverage`
- `python hydra.py doctor --full`
- `python docs/coverage_smoke.py`
- `python docs/operations_smoke.py`
- `python audit/browser_failure.py`
- `python hydra.py fuzz --seed 7 --cases 12 --family segment-precedence --min-evaluated 12`

[Browser reproduction](screenshots/coverage-exhausted-1440.png)

The final full suite passed 17 tests in 102.236 seconds. The Chromium replay verified the exact API counts, all 12 passing case records, and the history explanation. The local Linux CI step completed 12/12 and exited 0. Repeating the 30-case CLI request with a floor of 12 produced the identical 29/17/12 accounting and exited 0, preserving the generator_exhausted state.

[Execution ledger capture](screenshots/coverage-ledger-1440.png)
