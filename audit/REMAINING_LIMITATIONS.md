# Remaining limitations

> **Update, 29 Nov 2026 (supersedes the items below where they differ):** hosted GitHub Actions runs are verified (green on every push), the public repository and four demo pull requests are live, Flagsmith Cloud and 400 real identities are verified, and the demo video is published at https://youtu.be/HFjLzaLvWjw. The current evidence is in the README section [What's verified, and what isn't](../README.md#whats-verified-and-what-isnt).

- P1. Expand the standard campaign to additional identity-override and tied-priority combinations. The current historical lane exercises eight issue-inspired inputs.
- P1. Make reduction asynchronous and durable at each step. Current web reduction is synchronous, while campaign cancellation is cooperative between evaluations.
- P1. Extend the mapper beyond the matching-segment scenario verified in the official Python harness. Current steps cannot express the historical multivariate identity override and release-specific exception.
- P2. SDK execution errors and transport errors are surfaced; in-process Python has no hard timeout. Abrupt worker death, backoff under rate limits, and full restart recovery need additional runtime tests.
- P2. Browser evidence covers the main investigation flow. Independent keyboard-only study, and accessibility review remain open.
- Hosted Actions and a public submission repository remain unverified. The [recorded investigation](../demo/HYDRA-track3.mp4) is available locally.

## Upgrade and spec scope

- The web upgrade report supports the provisioned checkout cases and two bundled historical fixtures on three installed Node releases. The CLI accepts those portable exports. Broader version management and Python version comparison remain open.
- The semantic catalog tracks selected local identity flag patterns and actual evaluations. The general campaign generates standard flags. The separate historical lane generates multivariate identity overrides.
- The sandbox retains a single private in-memory snapshot. Replaying it does not re-fetch. It is unavailable after replacement or restart and never enters portable exports.
- The hierarchical reducer supports bounded safe deletes under the observed predicate. It does not search all edits, prove global minimality, or resume after a process interruption.
- Authored SDK-spec fixtures require human review before default CI treats the candidate as an assertion. The explicit proposal rehearsal does not grant reviewed status.
