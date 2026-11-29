# UI audit

The reduction notebook uses locally bundled Instrument Serif for investigation titles and Instrument Sans for controls. Each plotted height comes from the recorded canonical byte count. The browser selected a saved step by URL, moved to the next with the keyboard, inspected its removed JSON, reopened it after reload, and reran the investigation. The downloaded fresh witness matched the checked-in regression fixture. The notebook and its copied step link were also checked at 320, 390, and 1440 px. [Desktop notebook](screenshots/current/notebook-setup-1440.png) · [Phone notebook](screenshots/current/notebook-setup-390.png)

| Finding | Severity | Change |
| --- | --- | --- |
| Intro and expanded sandbox compete with campaign controls | P1 | Compact heading and form. Keep self-hosted proof and history accessible in disclosures beside the ledger. |
| Fault injection presented as a routine control | P1 | Move it into Diagnostics and explain what is changed. |
| Ledger lacks meaningful triage filters | P2 | Group differences, errors and inconclusive results by actual verdict. |
| Evidence requires guessing CLI syntax | P1 | Add a copyable replay command and a CI explanation at the record. |
| Reduction steps lack concrete changed data | P1 | Keep the removed value or segment configuration, path, and preserved-signature result in both UI and export. |

The [screenshots](screenshots/) come from the live application. The automated browser script is [docs/ui_smoke.py](../docs/ui_smoke.py). Data comes from the two SDKs and persisted campaigns. The displayed diagnostic difference is deliberately injected.

## Captures from Edge

- [Earlier workbench](screenshots/prior-bench-1440.png) and [current agreement ledger](screenshots/agreement-1440.png)
- [Empty desktop](screenshots/empty-1440.png) and [empty mobile with keyboard focus](screenshots/empty-390.png)
- [Live sandbox evaluation](screenshots/connected-1440.png) and [campaign in progress](screenshots/running-1440.png)
- [Controlled finding](screenshots/bench-1440.png), [case record](screenshots/case-1440.png) and [infrastructure failure](screenshots/error-1440.png)
- [Evidence export](screenshots/export-1440.png), [1366 × 768 reduction](screenshots/reduction-1366.png) and [390 × 844 reduction](screenshots/reduction-390.png)

Visual review confirmed the run controls and result rows fit in the 1440 × 900 viewport. The browser checked document width at compact sizes. The retained/rejected states have text labels, and a keyboard tab showed a visible focus outline. The 390px reduction disclosure can still require scrolling when expanded.

## Investigation follow-up

- **VERIFIED** in Edge at 1440 × 900, 1366 × 768, and 390 × 844. Typed case rows, explicit shared snapshot, and the textual difference indicator remain legible in the inspected case captures. The long digest wraps at mobile width, and the test asserts no document overflow.
- **VERIFIED**. Candidate details show concrete before/after values and preservation status. The spec inspector reads real proposal output from the backend. The browser flow checks copying the replay command and downloading the fixture.
- **PARTIAL**. Keyboard focus was spot-checked in the isolated smoke. Full assistive-technology testing and an independent usability study remain **UNVERIFIED**.

[Desktop case](screenshots/investigation/case-1440.png) · [Laptop case](screenshots/investigation/case-1366.png) · [Mobile case](screenshots/investigation/case-390.png) · [Reduction with concrete diff](screenshots/investigation/reduction-diff-1440.png) · [SDK-spec proposal](screenshots/investigation/spec-candidate-1440.png)

The text contrast spot-checks measured 11.88:1 for case body text, 7.25:1 for the highlighted divergence, and 7.16:1 for the primary action. These measurements apply to those color pairs. The first refreshed smoke run hit an ambiguous selector that matched historical entries. The selector now targets the active ledger status and the browser journey completed.

## Upgrade and captured workflow walkthrough

VERIFIED in Edge. The pinned report and actual JSON download were tested at 1440 × 900, 1366 × 768, and 390 × 844. The mobile table now fits both versions in one view, and downloading keeps the completed status visible. Semantic coverage shows observed and unexplored pattern rows. The local sandbox control shows the fresh capture separately from frozen replay.

The first browser run started against the previous container. A later run under concurrent verification load hit an actual campaign deadline and exposed a stale ledger after the SSE connection stalled. The workbench now refreshes active campaigns with a bounded poll alongside SSE, and the rerun showed the 12/30 terminal count. This is a structured walkthrough by the implementer, with no independent human study.

[Desktop upgrade](screenshots/upgrade/upgrade-1440.png) · [Laptop](screenshots/upgrade/upgrade-1366.png) · [Mobile](screenshots/upgrade/upgrade-390.png) · [Semantic catalog](screenshots/upgrade/semantic-1440.png) · [Authentic variant replay](screenshots/upgrade/authentic-variants-1440.png)

## Final walkthrough

The upgrade setup keeps fixture and SDK selectors next to the comparison action. Edge checked the curated historical pair, the generated witness and a keyboard-triggered 8.1.1-to-9.5.0 comparison. An unsupported fixture request returned an actionable selection error. The mobile rediscovery table groups input dimensions in one column so both releases and review scope remain visible at 390 px. Counts remain visible after downloading. The full evidence download contains the generated inputs, reviewed expectation, typed outputs and reduction reports. The separate witness file matches the checked-in replay input.

An initial smoke assertion could match the preceding run's status after returning to the bench. The walkthrough now waits for the new run ID before checking exhaustion and semantic coverage. The working flow then verifies inferred matches, override category and the captured snapshot replay. The normal investigation walkthrough replays its browser download independently. [Desktop rediscovery](screenshots/upgrade/rediscovery-1440.png) · [Laptop rediscovery](screenshots/upgrade/rediscovery-1366.png) · [Mobile rediscovery](screenshots/upgrade/rediscovery-390.png) · [Historical reduction](screenshots/upgrade/historical-reduction-1440.png) · [Upgrade smoke](historical-discovery/browser-final.txt) · [Case workflow](historical-discovery/browser-workflow.txt)

## Workbench redesign

The upgrade view opens the archived comparison for the bundled identity-override fixture. The screen labels saved and fresh observations separately. Edge checked that a fresh replay matched the archive, both attempts were available, two agreeing releases produced a shared output, and changing a selection removed the previous result. A delayed saved response could not overwrite a changed selection.

The campaign ledger shows the active run before its separate new-campaign form. Phone rows include the typed value and enabled state for each SDK. The browser checked 12/30 exhausted coverage, empty filtered results, focus on the seed from the New campaign button, an actual unavailable worker, and fresh replay of downloaded evidence. Setup layouts fit 320, 390 and 1440 px without horizontal page scrolling. [Opening investigation](screenshots/current/upgrade-setup-1440.png) · [Phone ledger](screenshots/current/ledger-phone.png)
