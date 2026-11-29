# Differentiation

Flagsmith [engine-test-data](https://github.com/Flagsmith/engine-test-data) supplies shared engine cases. [sdk-spec](https://github.com/Flagsmith/sdk-spec) already provides behavioral scenarios, runtime harnesses and a compatibility workflow. They are the reference points for deciding what can become an upstream test.

HYDRA runs bounded generated combinations using official SDKs on one immutable environment document. Its contribution is a local evidence workflow: reject mismatched state, repeat a difference, reduce while preserving the result, then export a self-contained replay. A developer can use a reviewed expectation as a CI assertion. Generated coverage is heuristic and the reduction control demonstrates the workflow, with no claim of an upstream discovery.

See [the decision log](../docs/decision-log.md) for inspected revisions and the generator mapping.

## Generated case and contract

The seed-17 fault is generated and reduced in HYDRA. Removing the irrelevant noise trait preserves its signature. Removing the matching trait or segment does not. The exporter reproduces the diagnostic first and then creates a separate uninjected fixture. The proposed assertion follows the matching-segment behavior in the pinned SDK spec, independent of the injected output. The candidate passes local CI replay and remains unverified in the upstream runner. [Pinned behavioral specification](https://github.com/Flagsmith/sdk-spec/blob/942568f18f0b0178c61975c6d6e3b73ec7bf9864/features/local__get_identity_flags.feature)

Generic contract inference and upstream bug attribution remain outside the verified scope. For unsupported shapes, the exporter gives a human review reason and keeps the portable fixture available.
