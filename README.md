# HYDRA

Will an SDK upgrade change what your checkout flag returns? HYDRA captures a configuration from self-hosted Flagsmith, checks it with the official Python and Node SDKs, and lets you compare two Node releases on a portable copy. A second investigation reproduces a documented Node regression and reduces it to a fixture you can keep in CI.

[Watch the recorded upgrade investigation](demo/HYDRA-track3.mp4) or [open the running local workbench](http://127.0.0.1:8765/).

The [final verification matrix and scorecard](audit/FINAL_VERIFICATION.md) links to actual campaign, browser, SDK-spec and CI results.

## Run the self-hosted demo

Start Docker with Compose v2 and use Python 3.12 to run this command from the project directory. Docker installs the SDK dependencies inside the workbench image.

```sh
python start_demo.py
```

On first launch HYDRA generates local credentials, starts Flagsmith, provisions the checkout flag and reviewer segment, and verifies both official SDKs. Allow time for image downloads and database migrations. Successful startup prints the default value `standard`, the matching value `review`, and the workbench URL. Running the command again verifies the saved environment.

### Make your first upgrade decision

1. Open [the workbench](http://127.0.0.1:8765/), expand **Self-hosted Flagsmith**, and select **Evaluate captured trait variants**. The reviewer gets `review`. The identity with no plan gets `standard`.
2. Choose **Run portable checkout campaign**. When the ledger reads **4 / 4 evaluated**, open case **2**, then **Compare Node releases**. Choose **Compare selected releases**. With 8.1.1 and 9.5.0, both return `review` twice and the gate exits 0.
3. Choose **Download comparison JSON** to share the two observations, repeat attempts, and snapshot digests. **Return to the captured checkout case → Export evidence** downloads the input another developer can replay.

To see the failure path using the same installation, run this from the project directory:

```sh
docker compose exec -T workbench python hydra.py upgrade-node fixtures/node-generated-273.json --summary
```

The expected result is `DOCUMENTED_FIX (exit 0)`. Node 8.1.0 raises `BIGINT_SERIALIZATION`; Node 8.1.1 returns an enabled variant. Here exit 0 means the **comparison verified the fix**. To gate the affected release itself, run `docker compose exec -T workbench python hydra.py check-node-history fixtures/node-generated-273.json --slot 8.1.0` and expect exit 1.

Use `docker compose --profile workbench stop` to stop the demo and preserve its data. If the default ports are in use, set `HYDRA_FLAGSMITH_PORT` and `HYDRA_PORT` to available ports in your shell before starting. Keep the local credentials and volumes together between runs.

```text
Synthetic fixture or local Flagsmith capture
                  |
          Frozen environment JSON
             /             \
     Python SDK          Node SDK
             \             /
        Comparison and invariants
                  |
    SQLite ledger → reduction → replay fixture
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
