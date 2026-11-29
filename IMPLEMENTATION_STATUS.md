# HYDRA implementation status

The [final verification report](audit/FINAL_VERIFICATION.md) supersedes the earlier measurements below and covers the packaged test suite, live-to-portable campaign, Gherkin download and recorded demo.

Run commands from the project root. This report distinguishes observed results from open release gates.

| Check | Evidence |
| --- | --- |
| Flagsmith Experimentation (self-hosted) | Flagsmith 2.294.0 with `EXPERIMENTATION_ENABLED=true` and the Flagsmith-database warehouse. `python controlplane.py` provisioned the warehouse, two metrics and a 50/50 experiment, then started it. Two independent 200-campaign trials sent real exposures and conversions through the Python SDK. Flagsmith reported +44.8% and +48.4% lift on the primary metric and −21.1% and −21.5% on the guardrail, both with credible intervals that exclude zero. HYDRA's decision was `HOLD_GUARDRAIL_BREACHED` both times. |
| Control-plane flags | The workbench read `hydra_gate_policy` (remote config), `hydra_cohort_gate` (served only to the `experiment-owners` segment) and `hydra_generator_strategy` (experiment) through local evaluation. A policy edit made through the Flagsmith API reached the workbench within 7 seconds. Shipping on a throwaway control plane moved the rollout and the default to 100% and completed the experiment. Afterwards every identity received the shipped value. |
| Experiment safety gate | On the captured experiment with 400 identities, Node 8.1.1 → 9.5.0 returned `COHORT_STABLE_ATTRIBUTION_GAINED` (exit 0, no identity moved), 9.5.0 → 8.1.1 returned `ATTRIBUTION_LOST` (exit 1), and Python 6.7.0 matched Node 9.5.0 for every identity. The split had no sample ratio mismatch (p 0.13). Recreating the experiment override would reassign 44% of the cohort. `python -m unittest test_experiment` passes 11 tests. |
| Reusable GitHub Action | [action.yml](action.yml) gates any Flagsmith environment (self-hosted or cloud) from a server-side key held in a secret, or from a frozen fixture, and writes a Markdown job summary. Hosted GitHub Actions run 46240694654 passed: the `action` job returned `COHORT_STABLE_ATTRIBUTION_GAINED` (exit 0) for 8.1.1 → 9.5.0 and `ATTRIBUTION_LOST` (exit 1) for the downgrade. The `replay` job provisioned a fresh self-hosted Flagsmith, started the experiment and gated it live with the action (0 identities moved). |
| Self-hosted Flagsmith | `python sandbox_smoke.py` passed against Flagsmith 2.294.0 and PostgreSQL 15.5. Both SDKs used snapshot `b4643ae139b1002488c9a0d988e2c4f265c47369dc6578e83322a4e34b96b24f`. The default value was `standard` and the matching trait returned `review`. |
| Official SDKs | Python 6.7.0 with flag engine 11.1.2 and Node 9.5.0 evaluated canonical environment JSON. Both returned the segment override for the reviewed fixture. |
| Seeded generation | Seed 2718, 12 scenarios. Eight trait-boundary, two segment-logic, two flag-state. All 12 passed. No upstream finding was established in that sample. |
| Reliability controls | `python hydra.py doctor --full` passed 30 tests in the final Linux image. The suite covers stale mode and snapshots, invalid and paginated inputs, reduction, coverage accounting, repeatable release outcomes, and independent replay. [Test log](audit/historical-discovery/reliability-final.txt) |
| CI contract | `python hydra.py replay fixtures/segment-match.json --ci` exited 0 in both a fresh Python environment and a Linux workbench container. The control suite measured exit 1 for a deliberately wrong reviewed expectation and exit 2 for malformed and injected CI inputs. The GitHub workflow is checked in. A hosted GitHub run requires a remote repository. |
| Workbench | Edge exercised live campaigns, persisted replay, reduction, downloads, and Node upgrade selection. The upgrade flow was checked at 1440 × 900, 1366 × 768 and 390 × 844. [UI audit](audit/UI_AUDIT.md) |
| Concurrency | `python docs/operations_smoke.py` passed with two overlapping HTTP campaigns, one cancelled and one completed, and proved the SSE reconnect cursor returns only unseen events. |
| Docker workbench | `docker compose --profile workbench build workbench` built successfully. Compose reported a healthy workbench and both SDK packages. The Linux CLI returned 0 for the reviewed fixture. |
| Contract proposal | An exported matching-segment candidate passed as one scenario with 11 implemented steps in the official SDK-spec Python harness. Proposals require human review. [Runner and limits](audit/SPEC_COVERAGE.md) |
| Node upgrade and rediscovery | Two of eight generated seed-7 cases met the reviewed historical predicate. Fresh replay of the minimized witness exited 1 for 8.1.0 and 0 for 8.1.1. [Historical audit](audit/SDK_VERSION_COMPARISON.md) |

The general campaign exercises synthetic standard flags, typed scalar traits, nested equality rules and segment overrides. Capture preserves one document for both SDKs and keeps private data out of downloads. Limits include cancellation between evaluations, single-process SQLite ownership, offline evaluation, three installed Node releases and a narrow Gherkin mapping. Independent accessibility and usability review remain open.

The browser-exported [seed-17 control](fixtures/controls/reduced-segment.json) includes the original observation, reduced scenario and actual reduction history. The control is labeled as injected.

Evidence is split across the [decision log](docs/decision-log.md), [prior judging and demo notes](docs/lessons-from-previous-judging.md), [browser smoke](docs/ui_smoke.py), [operations smoke](docs/operations_smoke.py), and [reliability assertions](test_hydra.py).

The bench includes a separate self-hosted snapshot check that captures one environment document, evaluates default and matching trait inputs with both SDKs, and displays their results and the snapshot digest.
