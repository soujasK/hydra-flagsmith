# HYDRA

**Is it safe to upgrade the Flagsmith SDK while an experiment is running, and did the experiment actually win?**

HYDRA is a developer tool for self-hosted, open-source Flagsmith. It answers both questions with the official SDKs and with Flagsmith's own Experimentation engine:

1. **Experiment safety gate.** It captures a running Flagsmith Experiment from your instance, evaluates the same cohort of identities in every SDK release you care about, and fails CI if an upgrade would move identities between variations or stop reporting the variant keys that exposure events need.
2. **Release gate for flag outputs.** It checks that Python and Node return identical flags for the same frozen environment, compares Node releases, and reduces any disagreement to a fixture you can replay in CI.
3. **HYDRA runs on Flagsmith itself.** Its gate policy, feature rollout and scenario generator are Flagsmith flags in a separate self-hosted project. A real Flagsmith Experiment decides which generator HYDRA uses, and Flagsmith's Bayesian results decide whether to ship it.

[![HYDRA regression](https://github.com/soujasK/hydra-flagsmith/actions/workflows/hydra-regression.yml/badge.svg)](https://github.com/soujasK/hydra-flagsmith/actions/workflows/hydra-regression.yml)

[▶ Watch the demo on YouTube](https://youtu.be/HFjLzaLvWjw) · [▶ Track 1: the experiment, 1:54](https://youtu.be/4NLjNCVRJjs) · [Use it in your CI](#add-the-experiment-safety-gate-to-your-ci) · [See it comment on real pull requests](https://github.com/soujasK/hydra-flagsmith/pulls) · [66-release matrix](audit/sdk-experiment-matrix.md) · [What's verified](#whats-verified-and-what-isnt)

## What HYDRA found in 66 official Flagsmith SDK releases

HYDRA froze one running Flagsmith Experiment (self-hosted Flagsmith 2.294.0, 50/50 multivariate rollout) and evaluated the same 400 identities in **every Node SDK release from 5.0.0 to 9.5.0 and every Python SDK release from 3.0.0 to 6.7.0**, each installed fresh from npm or PyPI. Python 6.7.0 is the reference. Full results: [audit/sdk-experiment-matrix.md](audit/sdk-experiment-matrix.md).

| SDK releases | What happens to a running experiment |
| --- | --- |
| Node **7.0.2 – 8.0.1**, Python **3.10.0, 3.10.1, 4.0.1** | ❌ **The experiment is invisible.** Every identity is served the control value. 185 of 400 users would switch variation on upgrade or rollback. |
| Python **4.0.0**, **5.0.0** | 💥 **The SDK raises** (`KeyError`, `TypeError`) on the environment document and cannot evaluate any identity. |
| Node 5.0.0 – 9.2.0 (other releases), Python 3.4.0 – 5.4.0 (other releases) | ⚠️ Correct assignment, but **no variant key**, so exposure events cannot be attributed to a variation. |
| Node **9.3.0+**, Python **5.5.0+** | ✅ Identical assignment and variant keys for every identity. |

These are **regression windows, not just old versions**: Node 5.x and 6.x assign the experiment correctly, 7.0.2 – 8.0.1 break it, and 8.0.2 fixes it. Python 3.4 – 3.9 assign it correctly, 3.10.0 – 4.0.1 break it, and 4.0.0 and 5.0.0 crash.
| Python 3.0.0 – 3.3.0 | Not evaluated: no offline evaluation mode, or the release does not run on Python 3.12. |

So "just bump the SDK" during an experiment can silently corrupt it, in both directions. The action below catches this on the pull request.

```sh
python hydra.py cohort-matrix fixtures/experiment-cohort.json   # reproduce the whole matrix
python hydra.py cohort-gate fixtures/experiment-cohort.json --baseline node@8.1.1 --candidate node@8.0.1 --summary
```

## What's verified, and what isn't

Everything below ran against the real thing, not mocks: self-hosted Flagsmith 2.294.0, the official SDK packages from npm and PyPI, and real GitHub pull requests.

| Real-world condition | Result | Evidence |
| --- | --- | --- |
| 66 official SDK releases, installed fresh | Each release evaluated against the same live experiment. Findings reproduced on Windows and on Linux (workbench container). | [matrix](audit/sdk-experiment-matrix.md) |
| Upgrades, rollbacks and no-ops in real pull requests | Bot verdicts on 4 open PRs, updated in place on later pushes | [PRs](https://github.com/soujasK/hydra-flagsmith/pulls) |
| **Flagsmith Cloud**, a real running experiment | Captured through the Edge API. HYDRA's offline evaluation matches the value **Flagsmith Cloud's own servers served** for **200/200** identities, in both Python 6.7.0 and Node 9.5.0. A rollback to Node 8.0.1 moves 203 of 400 users, and the advisor names node@9.3.0. | [Cloud run](audit/flagsmith-cloud-verification.json), `python docs/cloud_verification.py` |
| **400 real users who were in the experiment**, with their traits | Python 6.7.0 and Node 9.5.0 assign **every one of them exactly the group Flagsmith actually served (400/400)**. Upgrading 8.1.1 → 9.5.0 moves 0. Rolling back to Node 8.0.1, or moving to Python 4.0.1, moves **193 of 400 real users**. | [real-user run](audit/real-identities-gate.json) |
| **Lost webhook** (Flagsmith told not to call HYDRA) | Edit still measured by periodic re-capture: 39 of 400 users moved, flagged "no webhook received" | [realism run](audit/edit-guard-realism.json) |
| **Edit made while HYDRA was offline** | Measured at restart against the last persisted state: the same 39 users | same |
| **Burst of 7 concurrent edits** from parallel threads | No errors; HYDRA's final state equals Flagsmith's live document on two checks 25 s apart | same |
| **Forged webhook** | Rejected (HMAC signature, 401) | same |
| Live SDK-upgrade gate in CI | GitHub Actions provisions a fresh Flagsmith, starts the experiment and gates it on every push | [workflow](.github/workflows/hydra-regression.yml) |

Re-run the realism scenarios with `python docs/edit_guard_realism.py` (it restores the experiment afterwards).

**Known limits.**
- **Real identities need an export.** `python hydra.py cohort-gate FIXTURE --identities users.json` gates your real identities with their traits. Without it, the gate uses 400 synthetic IDs, which is representative for percentage splits.
- **Bursts can blur credit between edits.** When edits overlap within a second, the users moved can be credited to the concurrent edit of another flag. No change is lost or double-counted, and the final state always converges.
- **The edit guard measures assignment with the Python SDK.** The cross-SDK comparison is the job of the upgrade gate.
- **Matrix results are for this experiment's shape:** a multivariate segment override on a percentage-split segment. Run `cohort-matrix` on your own captured experiment.

## Add the experiment safety gate to your CI

HYDRA is packaged as a GitHub Action. It is verified on **self-hosted, open-source Flagsmith 2.294.0 and on Flagsmith Cloud**, works with **any official Node or Python SDK release**, and comments its verdict on the pull request.

**Zero-config mode.** Add one secret (your server-side key, `ser.…`, as `FLAGSMITH_SERVER_KEY`) and this one file. Nothing else to configure:

```yaml
# .github/workflows/flagsmith-sdk-upgrade.yml
name: Flagsmith SDK upgrade gate
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - uses: soujasK/hydra-flagsmith@main
        with:
          flagsmith-server-key: ${{ secrets.FLAGSMITH_SERVER_KEY }}
          # flagsmith-api-url: https://flags.example.com/api/v1/   # only for self-hosted; Flagsmith Cloud is the default
```

On every pull request HYDRA finds every `package.json` and `requirements*.txt` the pull request changed (any directory, monorepos included), reads the Flagsmith SDK release before and after, finds every running experiment in your environment, gates each change against each experiment, and comments the verdict. Pull requests that don't touch the Flagsmith SDK pass in seconds without a comment. Optional inputs (`feature`, `sdk-manifest`, `baseline`/`candidate`, `cohort-identities`, …) are listed below.

This repository runs exactly that on its [example services](examples/). Open pull requests show the comments: [Node 8.1.1 → 9.5.0 ✅](https://github.com/soujasK/hydra-flagsmith/pull/1), [Python 5.5.0 → 6.7.0 ✅](https://github.com/soujasK/hydra-flagsmith/pull/2), [rollback to Node 8.0.1 ❌](https://github.com/soujasK/hydra-flagsmith/pull/3), [Node 8.1.1 → 9.2.0 ❌](https://github.com/soujasK/hydra-flagsmith/pull/4).

**It tells you what to do, not just no.** When a change is unsafe, the gate checks newer releases of the same SDK against the same experiment and names the nearest one that passes, for example *✅ Nearest safe release: `node@9.3.0`*. Turn it off with `suggest-safe-release: false`.

**Explicit mode.** Name the releases yourself:

```yaml
# .github/workflows/flagsmith-experiment-gate.yml
name: Flagsmith experiment safety gate
on: pull_request
jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - uses: soujasK/hydra-flagsmith@main
        with:
          flagsmith-api-url: https://flags.example.com/api/v1/   # your self-hosted Flagsmith (or https://edge.api.flagsmith.com/api/v1/)
          flagsmith-server-key: ${{ secrets.FLAGSMITH_SERVER_KEY }}  # server-side key (ser.…) of the environment
          feature: checkout_layout                               # feature with the running experiment
          baseline: node@8.1.1                                   # SDK you run today (any official release)
          candidate: node@9.5.0                                  # the upgrade
```

What happens:

1. The action fetches the environment document once with the server-side key. It never writes the key into the fixture.
2. It evaluates the same cohort of identities (400 by default) in the Python SDK and in the baseline and candidate Node SDKs, offline, from identical bytes.
3. The job **fails** if any identity would change variation, or if the candidate stops reporting the variant keys that exposure events need. It **passes** when assignment is identical.
4. The job summary shows the verdict, the per-SDK assignment, a sample-ratio-mismatch check and how many users common experiment edits would move:

> ### HYDRA experiment safety gate: ❌ Upgrade would corrupt the running experiment
> **ATTRIBUTION_LOST** (exit 1): candidate no longer reports variant keys for exposures.
>
> | Role | SDK | Values served | Variant keys reported |
> | --- | --- | --- | --- |
> | Baseline | node 9.5.0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
> | Candidate | node 8.1.1 | "boundary-biased" 185 · "uniform" 215 | none 400 |

No network access in CI? Freeze the experiment once with `FLAGSMITH_SERVER_KEY=ser.… python hydra.py cohort-capture my-experiment.json --api-url … --feature …`, commit the fixture and pass `fixture: my-experiment.json` instead of the three live inputs.

| Input | Default | Meaning |
| --- | --- | --- |
| `fixture` | | Frozen cohort fixture. Use this or the live inputs. |
| `flagsmith-server-key` | | **Required** for live mode: server-side key from a secret. |
| `flagsmith-api-url` | Flagsmith Cloud | Set for self-hosted Flagsmith. |
| `feature` | auto | Limit the gate to one experiment. By default every running experiment is checked. |
| `sdk-manifest` | auto | Limit detection to one manifest. By default every changed `package.json` / `requirements*.txt` is checked. |
| `baseline`, `candidate` | auto | Explicit releases (`node@X.Y.Z`, `python@X.Y.Z`), installed on demand. Skips detection. |
| `cohort-identities` | `400` | Identities evaluated in every SDK (10–5000). |
| `max-moved-identities` | `0` | Identities allowed to change variation. |
| `fail-on-unsafe` | `true` | Set to `false` to report without failing. |
| `comment-on-pr` | `true` | Post the report as one pull-request comment, updated on every push. |
| `suggest-safe-release` | `true` | When unsafe, name the nearest newer release that passes against the same experiment. |

Outputs are `classification`, `exit-code`, `moved-identities`, `baseline`, `candidate`, `report` (the JSON report path) and `fixture`. A candidate that raises on your environment fails the gate as `CANDIDATE_CRASHES`. This repository's own CI runs the action against a frozen experiment and against a live self-hosted experiment that it provisions from scratch: see the `action` job and the live gate step in [the workflow](.github/workflows/hydra-regression.yml).

## How HYDRA uses Flagsmith

Everything below runs against **self-hosted Flagsmith 2.294.0** (open source, Docker Compose, PostgreSQL) and is provisioned as code through the Flagsmith Admin API.

| Flagsmith capability | How HYDRA uses it | Where |
| --- | --- | --- |
| **Experimentation (open source)** | `EXPERIMENTATION_ENABLED=true` with the Flagsmith-database warehouse. HYDRA creates the warehouse connection, two metrics, the experiment and its 50/50 rollout, starts it, refreshes exposures and results, and ships the decision. | [compose.yaml](compose.yaml), [controlplane.py](controlplane.py) |
| **Experiment metrics with a guardrail** | Primary `override_branch_reached` (expected *increase*) and guardrail `default_branch_reached` (expected *not decrease*). HYDRA reads Flagsmith's lift, credible interval and chance to win, and refuses to recommend shipping when the guardrail is breached. | `decide()` in [controlplane.py](controlplane.py) |
| **`get_experiment_flag` and `track_event`** | Every campaign is one Flagsmith identity. The Python SDK chooses the campaign's generator and records the exposure. HYDRA evaluates the generated cases in both official SDKs and sends real conversion events. No conversion rate is simulated. | `run_campaign_trial()`, workbench campaigns |
| **Multivariate flag with variant keys** | `hydra_generator_strategy` serves `uniform` (control) or `boundary-biased` (variant key `boundary_biased`). | HYDRA control plane |
| **Ship the winner with the same flag** | After a human types the confirmation, HYDRA moves the experiment rollout to the chosen value, updates the environment default and completes the experiment through the Admin API. | Workbench **Experiments** page, `python hydra.py experiment ship --approve` |
| **Environment webhooks (signed)** | The edit guard registers an environment webhook with a secret. On every flag change, self-hosted Flagsmith calls HYDRA, HYDRA verifies the `X-Flagsmith-Signature` HMAC, re-captures the environment and measures how many experiment identities changed variation because of that edit. Flagsmith's SSRF protection stays on: only `workbench.hydra.test` is allowlisted through `SSRF_ALLOWED_HOSTS`. | Workbench **Edit guard**, [compose.yaml](compose.yaml) |
| **Official SDK releases (Node and Python)** | Any `node@X.Y.Z` or `python@X.Y.Z` is installed on demand and evaluated against the same frozen experiment. 66 releases swept. | `cohort-matrix`, the GitHub Action |
| **Remote config (JSON)** | `hydra_gate_policy` holds the safety gate's cohort size, baseline and candidate releases, and thresholds. Edit it in the Flagsmith dashboard and the workbench applies it within 5 seconds. | `ControlPlane.policy()` |
| **Segments and segment overrides** | `hydra_cohort_gate` is off by default and released to the `experiment-owners` segment (trait `role`). The checkout demo uses a `reviewers` segment override. | Control plane, [sandbox_smoke.py](sandbox_smoke.py) |
| **Local evaluation with a server-side key** | The workbench reads its flags in local-evaluation mode, refreshing every 5 seconds. A `default_flag_handler` keeps HYDRA working on built-in defaults if Flagsmith is unreachable. | `ControlPlane.client()` |
| **Percentage-split bucketing** | The experiment rollout is a `PERCENTAGE_SPLIT` segment. HYDRA checks that every SDK buckets each identity the same way, tests the observed split for a sample ratio mismatch, and measures how many identities an edit to a live experiment would move. | [cohort.py](cohort.py) |
| **Environment document** | Frozen once with the server-side key, then evaluated offline by Python 6.7.0 and Node 9.5.0, 8.1.1 and 8.1.0, so every comparison uses identical bytes. | `capture()`, `cohort-capture` |
| **Identities, traits and tags** | Synthetic reviewer identities with traits, one identity per experiment campaign, and the `hydra-control-plane` tag on HYDRA's own flags. | Provisioning scripts |

## What it found on real SDKs

These numbers come from the live self-hosted instance and the pinned official SDKs. They are reproducible with the commands below.

**Experiment on HYDRA's own generator** (440 campaigns so far, each one a Flagsmith identity; statistics from the Flagsmith results API):

| Metric | Uniform (control) | Boundary-biased | Lift | 95% credible interval | Chance to win |
| --- | --- | --- | --- | --- | --- |
| Override branch reached (primary) | 66.5% of 227 | 94.4% of 213 | **+41.9%** | +27.9% to +55.8% | 100% |
| Default branch reached (guardrail) | 97.8% of 227 | 74.2% of 213 | **−24.2%** | −30.4% to −17.9% | 0% |

**Decision: hold.** The variation wins its primary metric decisively, and Flagsmith's own page suggests rolling it out, but it breaks the guardrail, so HYDRA keeps `uniform`. Shipping the primary-metric winner would cut default-branch coverage by about a quarter. Earlier checkpoints (200 campaigns, two independent runs: +45% to +48% and −21%) reached the same decision. [Track 1 walkthrough video](https://youtu.be/4NLjNCVRJjs)

**Experiment safety gate** on the running experiment (400 identities):

| Upgrade | Result | Why |
| --- | --- | --- |
| Node 8.1.1 → 9.5.0 | `COHORT_STABLE_ATTRIBUTION_GAINED`, exit 0 | No identity moves. 9.5.0 adds the variant keys that exposure events need. |
| Node 9.5.0 → 8.1.1 | `ATTRIBUTION_LOST`, exit 1 | Same values, but 8.1.x reports no variant key, so exposures can no longer be attributed. |
| Python 6.7.0 vs Node 9.5.0 | `COHORT_STABLE`, exit 0 | Identical assignment and variant keys for all 400 identities. |

What-if analysis on the same experiment: moving 10 points of traffic to the variation reassigns about 13% of the cohort, halving the rollout reassigns about 21%, and **recreating the experiment override reassigns about 44%**, because bucketing depends on the feature-state id.

**Node SDK regression rediscovery:** HYDRA reproduces the documented Node 8.1.0 BigInt serialization failure on multivariate identity overrides ([issue #273](https://github.com/Flagsmith/flagsmith-nodejs-client/issues/273)), shows that 8.1.1 fixes it, and minimizes the witness from 2,413 to 1,389 bytes.

## Run the self-hosted demo

Start Docker with Compose v2 and use Python 3.12 to run this command from the project directory. Docker installs the SDK dependencies inside the workbench image.

```sh
python start_demo.py
```

On first launch HYDRA generates local credentials and starts Flagsmith with Experimentation enabled. It then provisions two projects: the **checkout** environment under test, and the **HYDRA control plane** with its flags, segment, metrics and running experiment. Finally it verifies both official SDKs. Allow time for image downloads and database migrations.

### Experiments in five minutes

1. Open the **Experiments** page at `http://127.0.0.1:8765/#experiments` after local setup. The **Flagsmith control plane** table shows HYDRA's own flags as Flagsmith serves them to the workbench identity.
2. Sign in to the local Flagsmith dashboard at `http://localhost:8000` with the email shown on the page. The password is in the ignored file `.hydra-local/control-plane.json`. Open **HYDRA control plane → Workbench**, edit `hydra_gate_policy` (for example `"cohort_identities": 600`) and watch the workbench apply it.
3. Under **Experiment · generator strategy**, choose **Run trial campaigns** (120–200). Each campaign is a Flagsmith identity. Then choose **Refresh results in Flagsmith**. The table shows Flagsmith's lift, credible interval and chance to win for both metrics, with HYDRA's recommendation. The same experiment is visible on the Flagsmith **Experiments** page.
4. Under **Experiment safety gate**, choose **Check the live experiment cohort**, then **Download cohort fixture for CI**.
5. Optionally open **Ship a variation with the same flag**, type the confirmation and approve. Campaigns then read the shipped value from the same flag.

The same flow from a terminal:

```sh
python hydra.py flags                                   # HYDRA's control-plane flags, as Flagsmith serves them
python hydra.py experiment trial --campaigns 200        # campaigns as experiment traffic
python hydra.py experiment refresh                      # ask Flagsmith to recompute results
python hydra.py experiment status                       # Flagsmith results and HYDRA's decision (exit 1 = hold)
python hydra.py cohort-capture my-experiment.json       # freeze the running experiment
python hydra.py cohort-gate my-experiment.json --policy-from-flagsmith --summary
python hydra.py fuzz --seed 7 --cases 4 --strategy flagsmith   # let the experiment choose the generator
```

`python hydra.py experiment ship --variant control --approve` ships a decision. It changes Flagsmith, so it requires `--approve`.

### Experiment gate exit codes

| Exit | Meaning |
| --- | --- |
| 0 | Every identity keeps its value and variant key (attribution may be gained) |
| 1 | The upgrade moves identities between variations, or loses or lacks variant keys |
| 2 | Invalid fixture, no running experiment for the feature, or an SDK could not evaluate |

CI runs the gate on the checked-in [fixtures/experiment-cohort.json](fixtures/experiment-cohort.json) and expects the downgrade to fail. It then provisions a fresh self-hosted instance, runs a trial and gates the live experiment. See [the workflow](.github/workflows/hydra-regression.yml).

### Checkout upgrade decision

1. Open the workbench at `http://127.0.0.1:8765/`, expand **Self-hosted Flagsmith**, and select **Evaluate captured trait variants**. The reviewer gets `review`. The identity with no plan gets `standard`.
2. Choose **Run portable checkout campaign**. When the ledger reads **4 / 4 evaluated**, open case **2**, then **Compare Node releases**. Choose **Compare selected releases**. With 8.1.1 and 9.5.0, both return `review` twice and the gate exits 0.
3. Choose **Download comparison JSON** to share the two observations, repeat attempts, and snapshot digests. **Return to the captured checkout case → Export evidence** downloads the input another developer can replay.

To see the failure path using the same installation, run this from the project directory:

```sh
docker compose exec -T workbench python hydra.py upgrade-node fixtures/node-generated-273.json --summary
```

The expected result is `DOCUMENTED_FIX (exit 0)`. Node 8.1.0 raises `BIGINT_SERIALIZATION`; Node 8.1.1 returns an enabled variant. Here exit 0 means the **comparison verified the fix**. To gate the affected release itself, run `docker compose exec -T workbench python hydra.py check-node-history fixtures/node-generated-273.json --slot 8.1.0` and expect exit 1.

Use `docker compose --profile workbench stop` to stop the demo and preserve its data. If the default ports are in use, set `HYDRA_FLAGSMITH_PORT` and `HYDRA_PORT` to available ports in your shell before starting. Keep the local credentials and volumes together between runs.

```text
 HYDRA control plane (Flagsmith project)       Checkout project under test (Flagsmith)
 flags · segment · experiment · metrics         flag · reviewer segment · identities
        |  local evaluation + events                    |  environment document
        v                                               v
   HYDRA workbench / CLI  ---- frozen environment JSON ---+
        |                        /                \
        |                 Python SDK            Node SDKs (8.1.0 · 8.1.1 · 9.5.0)
        |                        \                /
        |             comparison · cohort gate · invariants
        v                               |
 Flagsmith results API       SQLite ledger → reduction → CI fixture
```

## Offline quickstart

Requires Python 3.12 and Node 22. Run these commands from the project directory.

```text
python -m pip install -r requirements.txt
npm ci
python hydra.py doctor --full
python hydra.py replay fixtures/segment-match.json --ci
python hydra.py serve
```

Open [the workbench](http://127.0.0.1:8765). Start a one-case campaign with seed 17. To exercise the failure path, open **Diagnostics** and check **Inject a controlled fault**, open the resulting case, replay it, minimize it, and download the evidence from the reduction record.

**INJECTED FAULT — NOT AN UPSTREAM FLAGSMITH BUG.** HYDRA flips Node's enabled result after both official SDKs agree. The exported evidence retains this provenance. Use `python hydra.py replay PATH` to reproduce the control and `--ci` to check a regression contract.

## Local Flagsmith sandbox

1. Copy `.env.example` to `.env`. Use local-only secrets. Use a URL-safe database password because Compose interpolates it into the database URL.
2. Run `docker compose up -d` and open [Flagsmith](http://localhost:8000). Register a local administrator, create an organization and sandbox project, and open its Development environment.
3. Create a standard feature named `checkout`, a segment matching trait `foo` exactly equal to `bar`, and a segment override for `checkout`. Add a test identity and a trait or identity override through the dashboard if you want to inspect identity state.
4. In Environment Settings create a server-side environment key. Set it as `FLAGSMITH_SERVER_KEY` in your shell, then run:

```text
python hydra.py capture http://127.0.0.1:8000/api/v1/ checkout synthetic-reviewer
```

For an automated end-to-end smoke test on a disposable instance, run `python sandbox_smoke.py`. To connect the workbench to the new sandbox, run `python sandbox_smoke.py --connect-workbench`, then open the workbench and select **Evaluate the live sandbox snapshot**. The generated key is stored in the ignored `.hydra-local` directory and is read only by the backend. It creates an isolated sandbox account through the local API, seeds a feature, segment, override and identity trait, then evaluates the captured document in both official SDKs. Run `docker compose --profile workbench up -d --build` to launch the workbench in Compose instead of serving it with Python on the host.

Capture is read-only, bounded, and restricted to loopback. It prints an offline verdict, versions and digest. The workbench can display the live check outputs and digest. The captured document stays out of the browser evidence export. Use fixture campaigns for generation and reduction.

## Replay policy

### From the local Flagsmith dashboard to a portable CI check

Provision the checkout demo with `python sandbox_smoke.py --connect-workbench` on the local sandbox. Open **Self-hosted Flagsmith**, select **Evaluate captured trait variants**, then **Run portable checkout campaign**. Open the matching case in the ledger and choose **Export evidence**. Run `python hydra.py replay DOWNLOADED_FILE --ci` in another process. The expected default and reviewer values come from the provisioned checkout contract.

The ledger retains four synthetic reproductions after verifying both SDKs on each frozen live input and its portable equivalent. Each export carries the original snapshot digest and the portable snapshot digest. The workbench keeps the raw environment private. The bridge supports the provisioner's standard checkout flag with a single equality segment and refuses unsupported configuration shapes.

To repeat the browser's Node comparison from a checkout export, save **Export evidence** as `checkout.json` alongside this README. The Docker command mounts that file read-only and prints each release's typed output:

```sh
docker compose run --rm --no-deps -T -v ./checkout.json:/input/checkout.json:ro workbench python hydra.py upgrade-node /input/checkout.json --baseline 8.1.1 --candidate current --summary
```

Omit `--summary` for machine-readable JSON. HYDRA derives the expected result again from the provisioned checkout rule and checks both releases twice on the portable document.

For the automated browser journey, install `playwright==1.65.2` in the same Python environment and run `python docs/sandbox_campaign_smoke.py OUTPUT_DIRECTORY`. Windows defaults to Microsoft Edge. For Chromium set `HYDRA_BROWSER_CHANNEL=chromium` and run `python -m playwright install chromium`. The Compose workbench image includes the reliability tests, which run with `docker compose exec workbench python hydra.py doctor --full`.

| Exit | Meaning |
| --- | --- |
| 0 | Assertions passed, or a labeled control was reproduced in interactive replay |
| 1 | A stable reviewed expectation or applicable metamorphic relation failed |
| 2 | The check could not establish a conformance result, including an unadjudicated SDK disagreement |

### From controlled discovery to CI

In the workbench, generate one case with seed 17, enable the diagnostic, and open the case. Replay it and select **Minimize**. The reduction record shows the before and candidate values alongside the actual signature and SDK outcomes. Download the evidence. **Inspect SDK-spec candidate** displays the supported Gherkin or the reason manual review is needed.

The checked-in control can demonstrate the same flow without a browser campaign. Run these commands in order from the project directory. Choose a new filename if `generated-regression.json` already exists.

```text
python hydra.py replay fixtures/controls/reduced-segment.json
python hydra.py export-spec fixtures/controls/reduced-segment.json --regression-output generated-regression.json
python hydra.py replay generated-regression.json --ci --check-proposal
```

The first command reproduces the labeled diagnostic. The second verifies that reproduction, runs the same generated scenario with injection disabled, and emits a separate fixture. Its expectation comes from the pinned SDK-spec matching-segment behavior. A representative proposal passed in the official Python harness against self-hosted Flagsmith. Each proposal still requires human review. Multiple segments, unsupported conditions, and scenarios without an independently grounded expectation require manual review. The diagnostic itself exits 2 in CI. The explicit `--check-proposal` switch rehearses the candidate without granting reviewed status. See the [runner evidence and exact setup](audit/SPEC_COVERAGE.md).

Run `python docs/verify_ci.py audit/local-ci-run` to rehearse the passing, wrong-expectation, corrected, invalid, missing-worker, and insufficient-coverage paths. Use a new output directory for each run.

See [implementation status](IMPLEMENTATION_STATUS.md) and [decision log](docs/decision-log.md) for measured results and open gates.

To evaluate competing segment priorities and verify that their document order is irrelevant, select **segment-precedence** or run `python hydra.py fuzz --seed 2718 --cases 2 --family segment-precedence`. The original core family selection preserves existing seeds.

## Campaign coverage gates

The API includes a `coverage` object on every run. It records the requested number, generated candidates, distinct valid cases, duplicates, rejected candidates, evaluation attempts, distinct evaluated cases, skipped valid cases, evaluation errors, the attempt limit, and the termination reason. An evaluated case has outputs from both SDKs. An infrastructure failure, timeout, or unusable comparison can produce a case record without increasing coverage.

New runs finish as `completed`, `partially_completed`, `generator_exhausted`, `cancelled`, or `failed`. `completed` means the requested evaluation count was met. A run can observe disagreements while meeting its coverage target. Historical runs retain their stored API state, with the corrected coverage outcome and unavailable candidate counts reported separately.

`python hydra.py fuzz` writes one JSON line per case and an aggregate coverage summary as its last line. By default the minimum equals `--cases`. Set a lower floor explicitly with `--min-evaluated` if sample coverage is acceptable. Exit 1 means the coverage floor was missed or a supported metamorphic assertion failed. Exit 2 means infrastructure or inconclusive execution. Hosted CI uses this same command to require all 12 precedence scenarios and runs reviewed contract replay separately.

The current precedence family contains 12 distinct configurations. The seed controls sample order. Repeated candidates and the incidental noise trait cannot inflate coverage. Other families or family mixes may hit the attempt limit (12 draws per requested case) before HYDRA can establish whether the entire scenario space is exhausted.


## Node SDK upgrade gate

Open the [Node upgrade gate](http://127.0.0.1:8765/#upgrade) to see the saved identity-override investigation. Select an attempt to inspect the recorded SDK outputs, or choose **Compare selected releases** to repeat the comparison locally. **Inspect comparison evidence** opens the worker results and reviewed expectation. The installed releases are 8.1.0, 8.1.1 and 9.5.0. The CLI also accepts portable local fixtures.

![The same frozen input produced a BigInt serialization error on Node SDK 8.1.0 and an enabled variant on 8.1.1](audit/screenshots/upgrade/upgrade-1440.png)

After generating historical variants, select a column in **Input size by replay step** to inspect its configuration path, byte count, and both SDK outcomes. The seed-7 witness shrinks from 2,413 to 1,389 canonical bytes and retains the reviewed behavior at every accepted step.

The [reduction notebook](http://127.0.0.1:8765/#notebook) opens this saved investigation directly. Select a column to see the exact JSON value removed and the two recorded SDK outcomes. Arrow keys move between edits. **Copy step link** reopens the selected edit on the same local workbench. **Rerun investigation** runs the SDKs again and makes the fresh witness and evidence available to download.

```text
python hydra.py upgrade-node fixtures/node-upgrade-273.json
python hydra.py upgrade-node fixtures/node-upgrade-273.json --baseline 8.1.1 --candidate current
```

The first check reproduces the public multivariate identity-override regression in the pinned Node 8.1.0 SDK and checks the 8.1.1 fix. Both releases use the same immutable offline input and run twice in isolated processes. The old releases are for local compatibility testing. Install both isolated aliases with the existing `npm ci` step.

Select **Generate historical variants** to vary priority representation, identity matching and allocation weights. HYDRA replays every generated input, reduces a witness only while the reviewed predicate holds, and lets you download it. Run the equivalent generator and CI checks with:

```text
python hydra.py discover-node --seed 7 --output historical-campaign.json
python hydra.py check-node-history fixtures/node-generated-273.json --slot 8.1.0
python hydra.py check-node-history fixtures/node-generated-273.json --slot 8.1.1
```

Choose a fresh output filename. The minimized fixture is also available as `reduction.fixture` in the campaign JSON. Both checks run the two historical releases independently. Expected exits are 1 for the affected slot and 0 for the corrected slot. Exit 2 indicates the historical attribution could not be established. This is an issue-inspired search over eight combinations. See the [historical evidence](audit/SDK_VERSION_COMPARISON.md).

**Evaluate captured trait variants** captures a disposable local Flagsmith environment and runs four identity trait shapes against the frozen bytes. **Replay frozen trait variants** runs those inputs again without re-fetching. The server retains one private snapshot in memory. Restart or capture replacement makes it unavailable. The browser receives only the digest and evaluated outcomes. Portable exports use synthetic fixtures.

**Troubleshooting.** If the live check fails, verify the Flagsmith container health and the local key provisioned by `python sandbox_smoke.py --connect-workbench`. If the upgrade gate reports a missing runtime, use Node 22 and run `npm ci` (or rebuild the Compose workbench). See [DEMO.md](DEMO.md) and the [SDK comparison audit](audit/SDK_VERSION_COMPARISON.md).
