# Technical evaluation

## Method

The sampled references are the SDK-spec matching-segment scenario and the Node regression test in upstream PR #279. One representative Gherkin export ran through the official runner and Python harness against self-hosted Flagsmith. HYDRA's sampled execution uses official Python 6.7.0, Node 9.5.0, and the Node 8.1.0/8.1.1 aliases, with fresh processes for Node evaluations.

| Capability | Upstream reference | HYDRA sample |
| --- | --- | --- |
| Static behavioral assertions | SDK-spec supplies provisioning steps and reviewed portable expected behavior. Shared engine test vectors provide cross-implementation inputs. | The matching-segment proposal reused 11 implemented steps and passed one official runner scenario. |
| Generated combinations | The two inspected local identity scenarios assert matching and fallback segment behavior. | Twelve precedence configurations vary enabled state, value, and segment order. The historical lane varies three other dimensions across eight inputs. |
| Historical upgrade | PR #279 added a single dedicated regression case on the corrected Node library. | Separately pinned affected and corrected releases replay a curated fixture and eight generated inputs. Two generated inputs qualify under the reviewed historical predicate. |
| Invariants and reduction | Existing upstream fixture and runner documentation are the reference. | HYDRA checks ordering with distinct priorities, records rejected edits, and replays retained changes in a fresh process. |
| Review and policy | Expectations are authored in upstream specs. | HYDRA exports a candidate only for the supported mapping and requires explicit rehearsal before a human can approve it. |

## Reproducing the sample

```text
python -m docs.technical_evaluation audit/my-technical-run
python hydra.py upgrade-node fixtures/node-upgrade-273.json
python hydra.py discover-node --seed 7 --output historical-campaign.json
python docs/verify_ci.py audit/my-ci-run
```

The sample is bounded. Its elapsed time includes SDK subprocess launches and does not establish production throughput or a performance comparison with upstream. Resource usage was not benchmarked. The mismatch and stale-state controls measure this selected corpus only.

## Observed sample

VERIFIED on Docker Desktop Linux / WSL2 with Python SDK 6.7.0 and Node SDK 9.5.0. The bounded sample ran for 71.47 seconds including evaluator subprocesses.

- All 12 distinct seed-7 precedence cases passed. HYDRA generated 29 candidates, counted 17 duplicates, and observed one combination in the four-pattern semantic catalog. That combination has string equality, nesting depth 2, two matching segments and priorities 0 and 1.
- The controlled reduction shrank the scenario from 2,141 to 1,389 canonical JSON bytes. It retained an unrelated flag removal, a trait removal and removal of the lower-priority segment. Each retained step preserved the signature. The exported result reproduced in a fresh CLI process.
- All six registered controls matched their expected classifications. The corpus included two genuine different-snapshot evaluations, a stale-mode marker, a missing target, an injected difference, a matched case and the separately pinned historical correction. The sample establishes neither global false-positive rates nor a speed advantage over SDK-spec.
- The initial Windows rehearsal did not satisfy the acceptance assertion for an unrelated-flag removal. The isolated Linux run verified that edit and produced the retained/rejected history below.

[Measured result](technical-evidence/evaluation.json) · [Replayed hierarchical reduction](technical-evidence/hierarchical-reduction.json)

The historical sample used 32 initial Node processes for eight inputs and two repeats per release. The five deletion attempts and final replay used 24 more. In the selected witness the reducer retained the same named old-release error and corrected typed output while removing a segment, two rules, one trait, one unrelated flag, and two zero-weight options. Four of eight old-release evaluations errored. Two matched the reviewed scope. A second campaign produced the same complete report. These counts describe the selected synthetic corpus. The official harness and HYDRA sampled different operations, so the timings describe each setup independently. [Generated sample](historical-discovery/campaign.json) · [Official runner](historical-discovery/sdk-spec-run.txt)
