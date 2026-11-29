# SDK version comparison

## VERIFIED historical functional regression

The published Node issue #273 reports a BigInt serialization exception during local identity evaluation for a multivariate identity override in 8.1.0. It also reports different behavior in 7.0.3, outside this test. PR #279 adds a regression test requiring an enabled flag and a value among the three configured variants. Release 8.1.1 lists that fix. The checked-in fixture adapts that public test data, reduces it to the target flag and override, and replaces the environment credential fields with synthetic values.

- [Report #273](https://github.com/Flagsmith/flagsmith-nodejs-client/issues/273)
- [Upstream fix and regression test](https://github.com/Flagsmith/flagsmith-nodejs-client/pull/279)
- [Node 8.1.1 release](https://github.com/Flagsmith/flagsmith-nodejs-client/releases/tag/v8.1.1)
- [Fixture attribution](../docs/flagsmith-node-fixture-license.txt)

Both versions receive the same frozen document bytes, feature, identity and typed traits. Distinct npm aliases are pinned in the lockfile. Each evaluation starts a fresh Node process. Two attempts per release distinguish repeatable outcomes from unstable results. The affected runtime returned the specific BIGINT_SERIALIZATION error. The corrected runtime returned enabled true and variant_1 as the value. The reviewed contract permits variants 1–3 as specified by the upstream test. The earlier release supplies historical evidence rather than the authoritative expected value.

```text
npm ci
python hydra.py upgrade-node fixtures/node-upgrade-273.json
python hydra.py upgrade-node fixtures/node-upgrade-273.json --baseline 8.1.1 --candidate current
```

A reviewed, repeatable violation exits 1. Unexpected SDK errors, unsupported inputs, version changes without supported attribution and unstable observations exit 2. The narrow documented correction and unchanged output with a passing expectation exit 0. The UI selects between the curated and generated fixtures and the three installed Node releases. Python upgrade comparisons remain open.

## Other upstream leads

Issue #4664 tracks pagination and SDKs losing identity overrides on large environments. HYDRA rejects pagination markers instead of treating an incomplete document as proof. Issue #44 is a condition-value coercion specification spike. Neither is claimed as independently reproduced and fixed here.

[Pagination proposal](https://github.com/Flagsmith/flagsmith/issues/4664) · [Coercion spike](https://github.com/Flagsmith/engine-test-data/issues/44)

## Observed Linux results

| Comparison | Result | Candidate |
| --- | --- | --- |
| 8.1.0 → 8.1.1 | DOCUMENTED_FIX, exit 0 | enabled true, value variant_1 |
| 8.1.1 → installed 9.5.0 | UNCHANGED, exit 0 | enabled true, value variant_1 |

Both commands reported snapshot 3e62aba5fb1c8857a0b41f546ad0014683a719e130c8f147c05ff1f32b9585b8. The repeat records and typed values are in the [historical result](upgrade-evidence/affected-to-fixed.json) and [current result](upgrade-evidence/fixed-to-current.json).

## Generated historical rediscovery

Seed 7 produced eight distinct synthetic inputs from HYDRA's baseline. The generator builds a new multivariate flag, identity, segment context and weighted options without reading the upstream fixture. The scope is deliberately informed by the published issue. It varies numeric versus UUID priority, match versus miss, and allocations `100/0/0` versus `25/75`. Each SDK release ran twice per case in fresh Node processes.

| Priority representation | Cases | 8.1.0 BigInt errors | Eligible reviewed reproductions |
| --- | ---: | ---: | ---: |
| Numeric | 4 | 0 | 0 |
| UUID, matching identity | 2 | 2 | 2 |
| UUID, different identity | 2 | 2 | 0 |

The two different-identity errors remain outside the reviewed predicate. Both matching-identity cases repeated the exact named error on 8.1.0 and returned an enabled, positively weighted variant on 8.1.1. The reducer held the target, identity, expected behavior and full corrected typed output constant. Both releases had to report the same frozen snapshot at each step.

| Input structure | Selected | Minimized |
| --- | ---: | ---: |
| Flags | 2 | 1 |
| Segments | 1 | 0 |
| Rules | 2 | 0 |
| Traits | 1 | 0 |
| Identity overrides | 1 | 1 |
| Override variants | 3 | 1 |
| Canonical scenario bytes | 2,413 | 1,389 |

Five targeted removals preserved the signature. The final fresh replay observed 8.1.0's exact error and 8.1.1's enabled `cohort-1`. The reducer searches supported deletes only. [Generated campaign and all repeat records](historical-discovery/campaign.json) · [Portable fixture](../fixtures/node-generated-273.json)
