# HYDRA demo

> **Update, 29 Nov 2026 (supersedes the items below where they differ):** hosted GitHub Actions runs are verified (green on every push), the public repository and four demo pull requests are live, Flagsmith Cloud and 400 real identities are verified, and the demo video is published at https://youtu.be/nt4ThpBEu40. The current evidence is in the README section [What's verified, and what isn't](README.md#whats-verified-and-what-isnt).

[Recorded local demonstration](demo/HYDRA-track3.mp4). The recording uses the running workbench, downloaded fixtures, fresh CLI results, captions and synthesized English narration.

## In the recording

| Time | What to look for |
| --- | --- |
| 0:00 | Compare a single frozen configuration on two official Node releases. The historical SDK raises a BigInt serialization error and the corrected SDK returns an enabled variant. |
| 0:14 | Capture the self-hosted checkout flag. The reviewer trait changes its value in both SDKs. |
| 0:29 | Follow four live inputs into a portable campaign. |
| 0:45 | Compare the matching checkout case on Node 8.1.1 and 9.5.0. Both return `review`. Replaying the download in the CLI yields the same report. |
| 0:57 | Cancel one of two overlapping campaigns. The second finishes all six cases. |
| 1:09 | Inspect a deliberately stale input. The snapshot digests differ and HYDRA withholds a comparison. |
| 1:23 | Four generated inputs trigger the historical BigInt error. Two match the reviewed identity override and qualify as reproductions. |
| 1:39 | Inspect the reduction and export the 1,389-byte witness. |
| 1:56–2:10 | Read the CLI results. The historical contract returns exit 1 on 8.1.0 and exit 0 on 8.1.1. |

The control scenes use [the recorded observations](audit/release-verification/demo-controls.json). With the workbench running, `python docs/demo_controls.py` repeats both probes and prints fresh run IDs, snapshot digests and events. Cancellation counts can vary with timing.

## Repeat the checks locally

```text
python hydra.py upgrade-node fixtures/node-upgrade-273.json
python -m unittest -v test_hydra.Reliability.test_real_different_snapshots_withhold_attribution
python hydra.py check-node-history hydra-node-generated-273.json --slot 8.1.0
python hydra.py check-node-history hydra-node-generated-273.json --slot 8.1.1
python hydra.py export-spec fixtures/controls/reduced-segment.json --regression-output demo-contract.json
python hydra.py replay demo-contract.json --ci --check-proposal
```

Open [the local upgrade gate](http://127.0.0.1:8765/#upgrade), generate historical variants and download the minimized witness. Pass its path to the two version checks above. The Gherkin proposal command uses a separate controlled fixture.

The published rules require a short demo video. The organizer recommends 2–3 minutes. [Official rules](https://www.wemakedevs.org/hackathons/flagsmith/rules) · [Organizer's judging guide](https://www.wemakedevs.org/blogs/how-to-win-toggle-wars)
