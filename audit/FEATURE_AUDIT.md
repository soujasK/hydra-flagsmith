# Feature audit

Baseline inventory spans the Docker services, official SDK adapters, seeded generator, comparison and reduction engine, SQLite workbench, replay and CI, and browser smoke harness. The first pass identified a P0 replay policy gap (a recorded failure could turn into a successful unasserted CI run) and P1 investigation gaps (tools below the fold and reduction evidence missing concrete edits).
| Capability | Status | Implementation and verification | Remaining gap or remediation |
| --- | --- | --- | --- |
| A. Self-hosted integration | VERIFIED | compose.yaml, sandbox_smoke.py, workbench.py. Docker services healthy. Browser checks the default and reviewer trait against one captured snapshot. | Campaign generation still uses a separate synthetic baseline. Sandbox connection is verified on demand. |
| B. Python adapter | VERIFIED | hydra.py:pair initializes the official SDK per evaluation. The segment-match contract asserts the typed captured value. | Python execution is in-process. |
| C. Node adapter | VERIFIED | worker.mjs calls the official SDK from a fresh bounded subprocess. The same reviewed fixture checks the result. | Worker-launch failure was reproduced in an isolated server. Tests also separate a structured SDK exception from a worker crash and timeout. |
| D. Identical scenario | VERIFIED | hydra.py:pair/classify. Real unequal values from different documents are classified incomparable. | Scope is the supported standard-flag model. |
| E. Generator | PARTIAL | hydra.py:generate/validate and test_seed_and_isolation. Same seed produces identical cases. | P1. Identity overrides remain incomplete. Segment precedence now generates two competing valid overrides and varies their order. |
| F. Metamorphic checks | PARTIAL | hydra.py:transformations/observe. Positive controls exercise irrelevant traits, unrelated flags and distinct-priority segment ordering. | P2. No dedicated induced failure for both invariant paths. |
| G. Classification | PARTIAL | hydra.py:classify/evaluate/replay. Stable disagreement, unstable results, incompatible inputs and errors are separated. | P2. Expected differences lack a machine-readable catalog. |
| H. Reduction | PARTIAL | hydra.py:minimize records candidate reevaluations, accepted/rejected edits and concrete changed values. | P1. The web action runs synchronously and has no resumable history after process interruption. |
| I. Replay and provenance | VERIFIED | hydra.py:bundle and docs/ui_smoke.py. Fresh replay asserts the exported fingerprint; new bundles retain structured removed data. | Old bundles may lack structured per-step changes. |
| J. CI policy | VERIFIED | hydra.py:replay and workflow YAML share the core engine. Exit paths and a replay that loses its originally observed failure are covered. | Hosted Actions unverified. This checkout has no remote. |
| K. Contract export | VERIFIED in supported scope | hydra.py:spec_proposal maps the matching-segment shape. One emitted proposal passed in the official runner. | Unsupported shapes return REVIEW_REQUIRED. Historical multivariate replay uses portable JSON. |
| L. Web/backend integration | VERIFIED | workbench.py, web/app.js, SQLite and docs/ui_smoke.py / docs/operations_smoke.py. | Durability under abrupt host kill during reduction remains unverified. |

## Investigation and CI follow-up

- VERIFIED. Case replay uses the same replay function as CLI. It rejects malformed fixture structure and recorded snapshot identity mismatches before evaluating. SDK error paths return exit 2.
- VERIFIED locally. The generated seed-17 matching-segment case maps to existing SDK-spec steps. The exporter replays the diagnostic, removes injection for the new fixture, derives its expectation from the pinned spec, and reevaluates both official SDKs.
- VERIFIED. The workbench shows row-level typed divergence and per-candidate before/after values. It exposes a replay fixture and contract candidate through real read-only endpoints.
- VERIFIED. Coverage now counts skipped valid cases separately from evaluation errors. The original 30-case reproduction still exhausts at 12 and fails a minimum of 30.
- PARTIAL. Generic scenario mapping and restart-resumable reductions remain open. Hosted GitHub Actions, a public repository, and a submitted video remain open.

## Competitive follow-up

- VERIFIED. Frozen offline local snapshot variants and private replay are separate from synthetic campaigns. Portable export of authentic snapshots remains unavailable.
- VERIFIED. The pinned 8.1.0 and 8.1.1 Node comparison reproduces a documented multivariate identity-override failure and correction. The fixture is synthetic, adapted from the upstream regression test.
- VERIFIED within scope. Campaign semantic coverage derives from evaluated cases and a bounded catalog. It labels unexplored patterns and unsupported dimensions. Exhaustion remains distinct from successful coverage fulfillment.
- VERIFIED. Reviewed expectations drive gates. Unreviewed generated proposals require an explicit rehearsal switch. No automatic upstream submission occurs.
- VERIFIED. The upgrade gate selects a bundled fixture and two installed releases. For the generated lane it shows all eight inputs, scope-qualified reproductions, actual structural removal counts, reduction evidence, and a replayable witness. [Historical evidence](SDK_VERSION_COMPARISON.md)
