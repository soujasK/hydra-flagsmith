# Verification and internal scorecard

These are internal assessments of demonstrated scope. They are separate from the [published judging criteria](https://www.wemakedevs.org/blogs/how-to-win-toggle-wars).

| Area | /10 | Basis |
| --- | ---: | --- |
| Flagsmith integration | 8 | Live sandbox capture and both SDKs; synthetic campaign scope. |
| Python SDK | 8 | Real official SDK, reviewed segment outcome; in-process timeout gap. |
| Node SDK | 8 | Real official SDK and bounded fresh process; missing executable exercised in an isolated browser process. |
| Generation | 7 | Deterministic standard-flag and competing segment cases. Identity overrides remain open. |
| Differential comparison | 8 | Typed results, digest gate and real mismatched-state control; limited capability coverage. |
| Metamorphic checks | 7 | Three executable predicates within their supported families with preconditions; limited negative controls. |
| Reduction | 7 | Replays each edit, records accepted/rejected results and values; synchronous web action. |
| Deterministic replay | 8 | Fresh-process browser export round trip and stable fingerprints. |
| CI | 7 | Local policy exits tested; hosted run unavailable. |
| Contract generation | 5 | One mapped template; human adjudication and upstream runner still open. |
| Resilience | 7 | Concurrent isolation, cancellation and SSE catch-up; interruption gaps. |
| Visual design | 7 | Compact, data-first bench and separate investigations; limited independent feedback. |
| Usability | 7 | Main path automated; further accessibility and recovery work. |
| Documentation/setup | 8 | Steps and Docker profile exercised; no independent fresh clone. |
| Demo | 7 | Reproducible live-to-local proof and fault control; recording pending. |

**Track 3 assessment.** Flagsmith provides the live environment and both evaluation engines. The export and fail-closed policy are the strongest impact evidence. The creative contribution is the investigation and reduction loop on generated combinations. A judge could still ask for broader scenario families, an upstream-executed proposal, and the required video. [Track 3 requirements](https://www.wemakedevs.org/hackathons/flagsmith) · [Submission rules](https://www.wemakedevs.org/hackathons/flagsmith/rules)

## Observed checks

- `python hydra.py doctor --full` passed **10 tests in 56.417 seconds**.
- An actual browser round trip against the rebuilt Docker workbench passed the live check, reviewed fixture, six matching cases, controlled difference, persisted replay, reduction, JSON download and fresh CLI replay.
- `python docs/operations_smoke.py` verified overlapping campaign isolation, cancellation and SSE catch-up.
- `python audit/browser_failure.py` started an isolated workbench with Node absent from PATH and verified visible INFRA_ERROR, the Errors filter and keyboard focus on the first navigation link.
- The reviewed Linux container replay exited 0. Test controls exercised exit 1 for the mismatched expectation and 2 for inconclusive or invalid input.
- `git diff --check` passed. The sandbox key is ignored. No hosted Actions run or upstream harness execution was observed.
