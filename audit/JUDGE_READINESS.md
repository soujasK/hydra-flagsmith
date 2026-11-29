# Judge readiness

> **Update, 29 Nov 2026 (supersedes the items below where they differ):** hosted GitHub Actions runs are verified (green on every push), the public repository and four demo pull requests are live, Flagsmith Cloud and 400 real identities are verified, and the demo video is published at https://youtu.be/nt4ThpBEu40. The current evidence is in the README section [What's verified, and what isn't](../README.md#whats-verified-and-what-isnt).

| Criterion | Status | Evidence and remediation | Remaining concern |
| --- | --- | --- | --- |
| Use of Flagsmith | VERIFIED locally | A live capture feeds four portable checkout cases. Open a case to compare two Node releases and replay the downloaded input with the same CLI evaluator. The browser and CLI reports matched in full. [Fresh run](release-verification/checkout-upgrade/clean-replay.log) | Portable checkout supports the provisioned rule shape. Historical rediscovery uses a separate generated fixture. |
| Impact | VERIFIED locally, PARTIAL for hosted reuse | The ledger records exact case coverage. A bounded diagnostic becomes a minimized fixture, portable replay, and an independently derived contract checked by the actual CI engine. Reports are uploaded even after failed workflow steps. | GitHub-hosted execution is UNVERIFIED. No remote is configured. |
| Creativity | VERIFIED within tested scope | Seeded combinations, mismatched-state rejection, failure-preserving reduction and a scoped exporter are all executable. Coverage prevents a green result on an undersized campaign. | Shared engine vectors and SDK harnesses already exist. The mapper supports a narrow matching-segment shape. |
| Demo quality | VERIFIED locally | [Recorded workbench investigation](../demo/HYDRA-track3.mp4) includes a real capture, portable campaign, reduced historical witness and actual CLI exit codes. | Publication and independent viewer feedback remain open. |

A maintainer can explore combinations, triage a discrepancy against a frozen environment, and share a smaller case with typed evidence and a reusable contract. The matching-segment proposal passed the official Python harness and awaits human review. Historical rediscovery concerns the published Node issue.

See [differentiation](DIFFERENTIATION.md), the [demo rehearsal](DEMO_REHEARSAL.md), the [official scorecard](https://www.wemakedevs.org/hackathons/flagsmith), and the [submission rules](https://www.wemakedevs.org/hackathons/flagsmith/rules).

## Upgrade story

The official schedule closes on November 29, 2026 at 8 PM IST. The demo follows an upgrade decision through a historical comparison, a real local capture, issue-inspired generation, reduction and two independent regression gate exits. [Official schedule](https://www.wemakedevs.org/hackathons/flagsmith) · [Current demo](../DEMO.md)

## Skeptical judge review

| Question | Answer and evidence | Remaining weakness and correction |
| --- | --- | --- |
| 1. Why build it alongside SDK-spec? | SDK-spec defines behavior. HYDRA adds comparison over frozen inputs and reduces a reproduced difference. [Spec validation](SPEC_COVERAGE.md) | Add more validated mappings as scope grows. |
| 2. What goes beyond static fixtures? | Eight generated configurations vary three axes, followed by five verified removals and fresh replay. [Campaign](historical-discovery/campaign.json) | Generalize the families when reviewed expectations are available. |
| 3. Is Flagsmith central? | Flagsmith provisions the segment and supplies the snapshot. The official SDKs evaluate it offline. [Fresh Compose run](historical-discovery/fresh-compose.txt) | Keep synthetic and live evidence labeled in every replay. |
| 4. Can it generate a reproducer? | Two seed-7 shapes met the published failure predicate. The generator starts from HYDRA's baseline and constructs a different flag and identity. [Generator](../discovery.py) | An issue-inspired sample shows rediscovery. Broader discovery needs independently reviewed families. |
| 5. Is the historical result real? | Pinned 8.1.0 fails consistently. 8.1.1 satisfies the reviewed variants contract twice per input. [Release comparison](SDK_VERSION_COMPARISON.md) | Other historical release paths need evidence. |
| 6. Does reduction keep the exact failure? | Each accepted deletion preserves the named old error and exact corrected typed output. Each comparison verifies both runtime snapshot hashes. [Reduction](historical-discovery/campaign.json) | Substitutions and resumability remain open. |
| 7. Is state comparable? | The normal comparator checks hashes and mode. A genuine different-snapshot negative control returns incomparable. [Reliability](RELIABILITY_REPORT.md) | Validate more timing and cache behaviors before supporting remote mode. |
| 8. Could both SDKs agree incorrectly? | Yes. The reviewed regression and metamorphic assertions supply independent checks. [CI policy](CI_VERIFICATION.md) | Extend reviewed contracts for more shapes. |
| 9. How does it handle uncertainty? | Missing workers, invalid snapshots and unsupported comparisons produce inconclusive or infrastructure outcomes. [Rehearsal](ci-upgrade-linux/) | Expand operator remediation for unexpected SDK errors. |
| 10. What prevents false attribution? | Frozen comparable input, repeat evidence, reviewed predicates and visibly labeled diagnostic injection. Different-identity BigInt errors stay outside reviewed scope. [Historical comparison](SDK_VERSION_COMPARISON.md) | Keep wider attribution subject to review. |
| 11. What about worker failure and stale state? | The suite covers timeouts, structured SDK failure and different-snapshot comparisons. [Reliability](RELIABILITY_REPORT.md) | An in-process Python hard timeout and abrupt restart during reduction need design work. |
| 12. What about concurrency? | Two campaigns ran concurrently. One cancelled while the other completed, and the stream resumed from its cursor. [Operations](../docs/operations_smoke.py) | Capacity and contention under prolonged load are unmeasured. |
| 13. Are counts honest? | Seed 7 generated 29 candidates. Seventeen repeated and only 12 distinct cases evaluated. A floor of 30 exits 1. [Coverage evidence](historical-discovery/final-suite-linux.txt) | Other families can encounter attempt and time limits, which the ledger labels. |
| 14. Can a stranger reproduce it? | The browser witness matches the checked-in replay fixture. A clean Linux process reproduced both exits. [README](../README.md) | An independent maintainer session remains unverified. |
| 15. Does CI execute? | The exact replay and coverage implementations ran locally. [CI verification](CI_VERIFICATION.md) | Configure an authorized public repository to verify the GitHub-hosted job. |
| 16. Is the generated specification valid? | One matching-segment proposal used 11 official steps and passed. [Runner evidence](historical-discovery/sdk-spec-run.txt) | A reviewed historical Gherkin translation requires steps the inspected harness lacks. |
| 17. Why reuse it? | A developer can replay the same fixture before adopting a supported Node release and require the reviewed expected outcome in CI. [Upgrade workflow](../README.md) | Only three installed Node releases are selectable. |
| 18. Is the frontend usable? | Real Edge captures and an automated walkthrough cover the ledger, evidence, reduction, upgrade and downloads. [UI audit](UI_AUDIT.md) | Independent users and a full assistive-technology audit remain open. |
| 19. Does the demo communicate value? | The recorded investigation starts with an upgrade decision and ends with real replay exit codes. [Demo](../demo/HYDRA-track3.mp4) | Independent viewer feedback remains open. |
| 20. What remains unverified? | Hosted Actions, external reuse, broader untested SDK compatibility and competition submission. [Limitations](REMAINING_LIMITATIONS.md) | Obtain authorization for the repository destination, hosted run and submission. |
