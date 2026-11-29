# Reliability report

Run `python hydra.py doctor --full` for the SDK, oracle, reduction, replay and CI policy controls. Run `python docs/operations_smoke.py` against the live workbench for concurrent isolation, cancellation and SSE catch-up.

The stale-state test combines actual SDK outputs from two different valid snapshots. The Python and Node values differ, and the comparator must return INCOMPARABLE. The contract tests model transport exceptions at the subprocess interface and unstable repeat signatures at the observation interface. The injected control flips an output only after both real evaluations succeeded.

The CI regression check covers the case where a saved disagreement now produces agreement without a reviewed expectation. That run exits 2 because it did not establish the recorded failure or a policy assertion. No universal false-positive or throughput claim follows from this test suite.

## Observed results

The final full suite passed 10 tests in 56.417 seconds. The operations smoke passed. A separate browser run reproduced a real launch failure by starting the workbench in an isolated process with Node absent from PATH. The observed ledger classification was INFRA_ERROR, with no fabricated flag outputs.

## Investigation follow-up

The added controls cover skipped valid cases when cancellation arrives between generation and evaluation, an interrupted reduction retaining its completed attempt, malformed replay fixture types, mismatched recorded snapshot digest, a missing worker at the CLI boundary, and the independent candidate regression. The interrupted reducer control exercises cooperative cancellation. It does not establish durability after an abrupt process kill.

The final `python hydra.py doctor --full` run passed 22 tests in 114.599 seconds. The rerun also passed concurrent campaign isolation, durable cancellation, SSE catch-up, and the isolated browser check with a real missing Node executable. The 30-case coverage run returned generator_exhausted, with 29 candidates, 17 duplicates, 0 invalid, 0 skipped, 12 evaluated, and 0 evaluation errors.

The full diagnostic passed 28 tests in 162.592 seconds. The latest browser upgrade rehearsal verified the historical diagnostic, the 12/30 exhausted precedence report, and four authentic snapshot variants replayed without another fetch. The snapshot proof excludes the current local key. [Frozen snapshot proof](screenshots/upgrade/frozen-snapshot-proof.json)

The isolated Linux measurement verified 6 of 6 expected classification controls, evaluated 12 of 12 distinct precedence inputs, and reduced the controlled example from 2,141 to 1,389 canonical JSON bytes. Three edits were retained and three were rejected. Its portable fixture reproduced the original failure signature in a fresh process. [Measured sample](TECHNICAL_EVALUATION.md)

The final full workbench walkthrough also passed the campaign, investigation, reduction, clipboard and download path. A fresh Linux process replayed the current browser export and returned INJECTED_FAULT with reproduced true. Campaign isolation, cancellation and SSE catch-up passed again. [Current downloadable browser witness](screenshots/current/browser-export.json)

## Final regression check

The final Linux image passed 30 tests in 13.250 seconds using `python hydra.py doctor --full`. The two added tests verify deterministic, distinct generated shapes and exercise a real historical witness. They reject a wrong runtime error, inconsistent snapshot, missing repeat, invalid reviewed outcome and changed identity. Edge repeated the upgrade and normal case investigations. Two overlapping API campaigns also verified isolation, cancellation and SSE catch-up against the running workbench.

The strict 30-evaluation CLI check exited 1 with `generator_exhausted` and `finite_scenario_space_exhausted`. It generated 29 candidates, had 17 duplicates, 12 valid/evaluated cases and no rejections or evaluator errors. A request and floor of 12 exited 0. A second generated historical campaign returned identical case and reduction records. [Unit suite](historical-discovery/reliability-final.txt) · [Coverage gate](historical-discovery/final-suite-linux.txt) · [Operations](historical-discovery/operations.txt)
