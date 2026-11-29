# HYDRA final verification · 28 November 2026

The local checkout workflow now runs from self-hosted Flagsmith to a fresh CLI regression check. Four specific checkout inputs are reproduced with a portable fixture. Both SDK outputs have to match their live counterparts before the ledger commits all four cases. The private document stays in memory. The export identifies the original and portable snapshot digests separately. The general seeded campaign continues to use synthetic inputs.

## First run from the submission archive

An automated reviewer journey started an unpacked copy in a separate Docker Compose project with new Flagsmith and PostgreSQL volumes. Docker used the existing image cache. The host checkout had no installed Node dependencies. Starting it a second time reused the provisioned checkout. The browser recorded four evaluated inputs, opened the reviewer case, downloaded the evidence, and compared Node 8.1.1 with 9.5.0. Both returned the enabled value `review` twice. The full report downloaded from the browser equalled the report from running the README command against that exported case in a separate container. A missing case ID returned HTTP 404. [Recorded run](release-verification/checkout-upgrade/clean-replay.log)

The same unpacked copy reproduced the minimized historical witness on both releases. Its comparison reported a documented fix. The individual CI checks yielded exit 1 on 8.1.0 and exit 0 on 8.1.1. All 35 Linux tests passed, including controls for an edited checkout contract, an edited document, unstable outputs and a missing baseline worker. This was an automated local exercise. Independent developer reuse and GitHub-hosted Actions remain unverified. [Suite output](release-verification/checkout-upgrade/linux-suite.log)

## Feature matrix

| Feature | Implementation status | Verification performed | Actual result | Evidence | Remaining issue |
| --- | --- | --- | --- | --- | --- |
| Flagsmith retrieval, versions, traits and segment overrides | VERIFIED | Provisioned server, live capture, four frozen inputs | Python 6.7.0 and Node 9.5.0 returned standard and review on the expected inputs | [Case](release-verification/captured-case.png) | Local checkout sandbox only |
| Capture to durable campaign to export to CI | VERIFIED | Clicked capture, started portable campaign, opened matching case, replayed, downloaded, checked that exact file in another process | 4/4 case ledger, independent contract PASS | [Browser result](release-verification/final-live.log), [export](release-verification/captured-checkout.json) | Bounded equivalence over four inputs |
| Deterministic generators | VERIFIED | Seed controls, precedence enumeration, historical campaign repeat | Identical historical report across runs | [Controls](release-verification/controls.log) | Four general families and one targeted historical lane |
| Coverage and history | VERIFIED | Requested 30 precedence cases, required floors 30 and 12 | 29 candidates, 17 duplicates, 0 rejected, 12 evaluated. Exhausted. Strict floor exited 1 | [Counts](release-verification/exhaustion.log) | Other families can reach the attempt limit |
| Progress, concurrency, cancellation and recovery | VERIFIED | Overlapped campaigns, resumed SSE, cancelled through UI, terminated isolated process during another campaign | Cancellation persisted, incomplete run marked failed after restart | [Operations](release-verification/operations.log), [restart](release-verification/final-probes.log) | Small local load |
| Classification, typed outputs, comparability, metamorphic checks | VERIFIED | Exercised different snapshots, controlled difference, missing flag, ordering with distinct priorities, unrelated flag and trait, unstable repeats | Scope checks, disagreement and diagnostic provenance survived replay | [Suite](release-verification/final-suite.log) | Agreement alone establishes no oracle |
| Node upgrade selection and known regression | VERIFIED | Two fixtures × three baseline releases × three candidates, plus repeated generated rediscovery | 8.1.0 documented error, 8.1.1 reviewed output, 8.1.1 and 9.5.0 agree on both selected fixtures | [All 18 results](release-verification/upgrade-matrix.json) | Some release directions return inconclusive exit 2 |
| Historical and diagnostic reduction | VERIFIED | Observed five preserved historical edits and separate diagnostic accepted/rejected edits | Historical case went from 2,413 to 1,389 bytes, three override variants to one. Corrected output remained enabled cohort-1 | [Complete campaign](historical-discovery/campaign.json) | Bounded deletion search, synchronous web operation |
| Portable evidence and integrity | VERIFIED | Changed a recorded SDK output, replayed, then tested original artifacts independently | Edited record now exits 2. New bundles also hash the report. Existing untampered fixtures replay | [Before](release-verification/probes-rerun.log), [after](release-verification/final-probes.log) | Digests establish consistency, not authorship |
| Gherkin proposal and review | VERIFIED | Browser export, CLI export, representative matching checkout scenario in official Python harness | Matching feature passed; unsupported precedence case returned REVIEW_REQUIRED | [Harness](release-verification/final-harness.log), [controls](release-verification/controls.log) | Historical BigInt exception stays in portable JSON |
| CLI gates | VERIFIED | Fresh CLI processes for applicable, wrong, invalid, missing-worker, diagnostic and coverage cases | Expected 0, 1 and 2 exits | [CI rehearsal](release-verification/final-ci.log) | Supported contracts and pinned versions only |
| Hosted Actions | UNVERIFIED | Inspected workflow, ran component commands locally | Workflow installs SDKs and now provisions self-hosted Flagsmith and tests a browser download | [Workflow](../.github/workflows/hydra-regression.yml) | No authorized public destination or hosted run |
| Worker failure and timeouts | PARTIAL | Actual missing Node, timeout control, live variant batch | Four failed rows now produce zero evaluated and incomplete status | [Failure probe](release-verification/final-probes.log) | Python SDK evaluation is in-process without a hard timeout |
| Browser journeys and exports | VERIFIED | Edge ledger, case, reduction, upgrade, semantic table, clipboard, JSON and feature download, status filtering, history links | Core paths completed across desktop, laptop and phone-width layouts | [Walkthrough](UI_AUDIT.md), [ledger](release-verification/captured-ledger.png) | Independent human usability and screen-reader studies remain open |
| Installation | PARTIAL | Isolated no-cache Compose build with fresh volumes, existing runtime and test-image check | Both SDKs worked against newly provisioned Flagsmith. Packaged doctor now includes tests | [Installation](CI_VERIFICATION.md), [suite](release-verification/final-suite.log) | No external maintainer installation observed |
| Demo | VERIFIED | Captured real workbench footage, downloaded cases and fresh CLI outcomes; rendered narration and captions | Local playable MP4 | [Demo](../demo/HYDRA-track3.mp4) | External audience response and submission unverified |
| Public submission | MISSING | Inspected Git state and configured remotes | Development checkout has no remote | [Rules](https://www.wemakedevs.org/hackathons/flagsmith/rules) | Owner must authorize destination and submission |

## Defects found during the audit

1. A changed recorded Node output could still report reproduced. Regression replay now checks the stored observation signature and checks the full report digest when present.
2. Four missing-worker errors produced a top-level complete flag. Both the API and UI now use actual evaluated counts.
3. The runtime image omitted test modules. Its full doctor command ran zero tests and exited 5. The image now includes the tests and the command executes the suite.
4. The live lane ended before the durable ledger. The new campaign verifies portable equivalents against frozen live inputs and commits all four records atomically.

## Commands and results

An isolated Compose project with fresh volumes ran `python start_demo.py` twice. The first startup provisioned checkout and the next startup verified the saved environment. Each run returned `standard` and `review` in the expected cases. The live document digest differed between captures. Each individual comparison used one frozen document. The same isolated installation ran 33 tests and completed the browser export to fresh-process CI replay. [Startup and replay output](release-verification/clean-start.log)

The workbench now puts the two release outcomes beside their shared snapshot digest. Its reduction trace lets a reader select the original input or any of five removals and inspect the actual bytes and SDK outcomes. The browser check exercised keyboard selection, verified the downloaded witness, and counted 12 filled and 18 unfilled positions in the exhausted ledger. Screenshots cover 1440, 1366, and 390 pixels. [Release comparison](screenshots/upgrade/upgrade-1440.png) · [Mobile trace](screenshots/upgrade/historical-reduction-390.png) · [Browser checks](../docs/upgrade_smoke.py)

| Command | Observed result |
| --- | --- |
| `docker compose --profile workbench up -d --build workbench` | Workbench started against the existing healthy Flagsmith 2.294.0 and PostgreSQL 15.5 sandbox. |
| `docker compose exec workbench python hydra.py doctor --full` | Final image ran 33 tests, zero failures. Initial audit ran 30 from source and zero in the original packaged image. |
| `python docs/upgrade_smoke.py`, `python docs/coverage_smoke.py`, `python docs/operations_smoke.py` | Real version comparisons and downloads, exact 12/30 result, cancellation and SSE reconnect passed. |
| `python audit/browser_failure.py` | Temporary isolated workbench displayed its empty state, keyboard focus and actual INFRA_ERROR when Node was unavailable. |
| `python docs/ui_smoke.py OUTPUT` | Browser diagnostic discovery, persisted replay, accepted/rejected reduction and download-to-CLI replay. |
| `python docs/sandbox_campaign_smoke.py OUTPUT` | Captured checkout passed through ledger, matching case, export, fresh replay and CI. Browser and CLI Gherkin exports matched byte-for-byte. |
| `python docs/verify_ci.py OUTPUT --diagnostic BROWSER_EXPORT` | Ten expected local outcomes including deliberate contract failure, corrected pass and missing-worker error. |
| `python hydra.py discover-node --seed 7 --output REPORT` | Entire structured report matched the prior seed-7 historical run. |
| `python hydra.py check-node-history fixtures/node-generated-273.json --slot 8.1.0` and `--slot 8.1.1` | Fresh historical checks returned 1 and 0 respectively. |
| `python -m pytest -q --tb=no` in pinned SDK-spec runner, using the exported checkout feature | 11/11 steps implemented, one passing scenario. See [runner setup](SPEC_COVERAGE.md). |

The isolated restart probe terminated a workbench during an active request and inspected its database after restart. The record retained its last checkpoint. The first custom browser probe used a JavaScript polling helper blocked by the app's content security policy. It was rerun successfully using a normal status locator. These were implementer walkthroughs. Hosted Actions, long-duration load and independent participant testing remain unverified.

## Internal quality scorecard

| Area | /10 | Reason for deduction |
| --- | ---: | --- |
| Flagsmith integration | 9 | Live capture and real SDK evaluation work. Portable capture supports one provisioned shape. |
| Backend | 8 | Local SQLite persistence is demonstrated. Reduction work remains synchronous. |
| SDK evaluation correctness | 8.5 | Comparable-state checks and typed expectations work within a limited semantic corpus. |
| Campaign generation | 8 | Deterministic and distinct, with limited operators and combination counts. |
| Coverage accounting | 9 | Exact precedence accounting; some other spaces end at an attempt limit. |
| Upgrade compatibility | 8.5 | Three installed Node releases; no Python release comparison. |
| Reduction | 8 | Verified preservation; interrupted work cannot resume. |
| Replay | 9 | Fresh-process replay, metadata and integrity checks; exact SDK pins constrain portability. |
| Spec integration | 8 | One useful official-harness mapping. Other shapes need review. |
| CLI and CI | 8 | Verified local exit policies; hosted run outstanding. |
| Operational reliability | 8 | Restart, concurrency and errors exercised; long-duration contention unmeasured. |
| Frontend visual quality | 8 | Restrained, legible comparison tables. Dense mobile evidence still wraps. |
| Frontend usability | 8 | Working controls and keyboard spot checks. Sandbox discovery still requires a disclosure. |
| Originality | 8.5 | Generated issue-inspired inputs plus preserved reduction and version replay add value beyond static vectors. |
| Practical impact | 8 | Useful repeatable upgrade gate; external adoption unmeasured. |
| Documentation | 8 | Setup, failure states and examples supplied. Platform-specific browser setup adds friction. |
| Demo readiness | 8.5 | Real captioned footage and results; synthesized narration and no audience validation. |

## Competition verdict

Track 3 is a direct fit. Flagsmith supplies the configuration and the SDKs perform the evaluations. Impact is strongest for a developer repeating an upgrade check. Creativity lies in generating inputs, preserving an observed failure through reduction, and applying a separately reviewed expectation. Upstream SDK-spec already supplies behavioral scenarios and executable harnesses. Engine-test-data supplies shared engine cases. HYDRA builds on both. The video demonstrates a real investigation. [SDK-spec](https://github.com/Flagsmith/sdk-spec) · [Engine test data](https://github.com/Flagsmith/engine-test-data) · [Judging guide](https://www.wemakedevs.org/blogs/how-to-win-toggle-wars)

The backend, frontend workflows and local developer journey work in the tested scope. Both previous judging concerns have concrete controls: overlapping campaigns and stale state for operational realism, and qualified attribution for the historical error. External adoption, independent usability, and arbitrary configuration support remain unproved. No P0 defect remained in the tested paths. P1 is the public repository and submission by the owner, plus a hosted verification run for the CI claim. P2 is independent installation and usability validation. Generalized version selection and more generator families are P3 extensions.
