# Judging evidence

| Published criterion | Demonstration | Evidence |
| --- | --- | --- |
| Use of Flagsmith | Provision the local sandbox, create a feature and segment override, and compare both real SDKs against one captured environment document. | `python sandbox_smoke.py` exercised the local Flagsmith API and the official SDKs. |
| Impact | Save the minimized JSON bundle and replay it without a running Flagsmith server. Gate stable reviewed contract failures separately from infrastructure errors. | `python hydra.py replay fixtures/segment-match.json --ci` and the CLI exit-code tests. |
| Creativity | Generate cases around the documented Node regression, then reduce a verified matching-identity witness and replay both releases. | [Historical rediscovery and reduction](../audit/SDK_VERSION_COMPARISON.md) |
| Demo video | Walk from the source flag to the proof record and downloaded replay. | [Timed script and recording instructions](../DEMO.md). Recording remains open. |

## Reviewer tasks

1. Open the bench and identify the two SDKs and the source of its environment document.
2. Run the reviewed fixture. Find the verdict and exit status.
3. Start one controlled case with seed 17. Locate the affected field and the identical snapshot digests.
4. Replay the case, reload the record, and locate the persisted replay status.
5. Minimize and open one retained and one rejected step. Export the resulting JSON and replay it in a fresh process.

The automated Edge smoke covers these paths and captures the bench and reduction at desktop and compact widths. Keyboard-only usability and independent reviewer feedback remain unmeasured.
