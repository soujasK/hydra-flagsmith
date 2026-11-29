# CI verification

| Capability | Status | Verification |
| --- | --- | --- |
| Actual reviewed fixture replay | VERIFIED locally | Run the exact workflow command with the pinned SDKs. |
| Incorrect and corrected expectation | VERIFIED locally | The rehearsal changes the authorized synthetic expected enabled value to false and then replays the independently derived expectation. This is a deliberate wrong-assertion control. |
| Invalid fixture and missing Node worker | VERIFIED locally | Fresh processes check exit 2 for an invalid document and a PATH with no worker executable. |
| Coverage failure with agreeing evaluations | VERIFIED locally | Seed 7, 30 requested and 12 distinct evaluated. A floor of 30 fails and an explicit floor of 12 passes. |
| Generated SDK-spec candidate | VERIFIED for one scenario | The matching-segment proposal passed through the official runner with all 11 steps implemented, against self-hosted Flagsmith. |
| Generated historical fixture | VERIFIED locally | Fresh Linux CLI checks returned 1 for the affected 8.1.0 slot and 0 for corrected 8.1.1. The workflow requires those exact exits. |
| Hosted GitHub Actions | UNVERIFIED | No repository remote is configured. Local commands exercise the same replay and coverage implementations. |

The workflow captures stdout and stderr and uses the always-uploaded reports directory. An injected fixture is quarantined from CI and returns exit 2. A separate generated fixture can pass only after normal SDK evaluation satisfies the documented expectation.

Run `python docs/verify_ci.py audit/local-ci-run` from the repository. [Actual rehearsal reports](ci-rehearsal/)

## New verification evidence

- The authenticated local capture used offline SDKs Python 6.7.0 and Node 9.5.0. Both returned standard for the default and review for the matching trait against the same captured digest. [Safe live proof](live-sandbox-proof.json)
- A clean Docker build from an isolated source copy installed both SDKs with no build cache. A new Linux container replayed the reviewed fixture with exit 0. No repository remote or independent clone was available.
- Linux workflow-equivalent commands produced coverage 12/12, a passing reviewed replay, and a passing generated regression replay. YAML and emitted Gherkin parsed successfully.
- The strict diagnostic is expected to exit 2 in CI. The deliberate wrong assertion exited 1 and the corrected assertion exited 0. An invalid fixture and a worker unavailable through PATH each exited 2. [Rehearsal outputs](ci-rehearsal/)

The [browser-downloaded evidence](screenshots/investigation/browser-export.json) independently replayed the same hashed input and diagnostic signature. Accepted attempts retained that signature, and the active local sandbox key was absent from the downloaded bytes. A new fixture from those exact bytes passed the fresh CLI contract replay. [Browser-to-CI artifacts](browser-ci/)

## Upgrade workflow

The new workflow step runs the same locked SDK comparison as the CLI. Saved reports include each SDK version, the shared digest, repeat results, the typed candidate output, and the reviewed expectation. Generated contract checks now use an explicit proposal rehearsal flag. Plain CI refuses an unreviewed generated artifact.

```text
python hydra.py upgrade-node fixtures/node-upgrade-273.json
python hydra.py replay generated-regression.json --ci --check-proposal
```

[Local Linux historical comparison](upgrade-evidence/affected-to-fixed.json) · [Corrected-to-current comparison](upgrade-evidence/fixed-to-current.json)

The final Linux rehearsal checked reviewed replay and the corrected proposal with exit 0, a deliberately wrong expectation and unfulfilled coverage with exit 1, and invalid input, unavailable worker and raw diagnostic with exit 2. Its JSONL and input artifacts are in [ci-upgrade-linux](ci-upgrade-linux/). The final YAML and Gherkin parse successfully. GitHub-hosted execution remains UNVERIFIED. The initial Windows rehearsal timed out and was not used as passing evidence.

## Isolated installation rehearsal

An allowlisted source copy in a new directory built the workbench with `docker compose --profile workbench build --no-cache workbench`. Docker installed npm aliases and Python dependencies from the declared project files. A new Compose namespace created new PostgreSQL and workbench volumes. Temporary loopback port mappings kept it separate from the primary sandbox. The rehearsal used the declared Python 3.12 and Node 22 image families and Flagsmith 2.294.0.

Two provisioning invocations resolved code from a directory without Node dependencies and returned `SDK_ERROR`. Running the same provisioner with the freshly built image's installed code and mounted only the disposable key directory for the workbench yielded default `standard` and matching `review` on both official SDKs. The clean workbench also replayed the generated witness as `DOCUMENTED_FIX`. This checkout has no initial commit or remote for an independent Git clone or hosted Actions run.

[Fresh Compose evidence](historical-discovery/fresh-compose.txt) · [New-process replay and exit codes](historical-discovery/linux-clean.txt) · [Syntax checks](historical-discovery/format-check.txt)
