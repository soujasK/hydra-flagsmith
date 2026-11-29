# Decisions and upstream context

The Flagsmith SDK repositories were inspected at Node revision `841adeb880d75829ab0e034a69a4041bdfa6da16` and Python revision `b2e541d089303cb4cd3493a74665fa4964ac9472`. The offline document shape was adapted from the Python SDK test environment. The Node offline segment builder requires each rule to provide a conditions array and each segment to provide feature states. Both SDKs successfully evaluated the adapted document without an evaluator shim.

[SDK behavioral spec](https://github.com/Flagsmith/sdk-spec/tree/942568f18f0b0178c61975c6d6e3b73ec7bf9864) includes a versioned Gherkin corpus, runnable steps, an isolated self-hosted environment, and cross-SDK compatibility tests. [Engine test data](https://github.com/Flagsmith/engine-test-data/tree/da82e780a5a662ded227fd1f6f63307166b4cebe) provides shared evaluation fixtures. HYDRA's additional workflow generates parameter combinations, checks comparison assumptions, shrinks stable evidence, and replays a portable case. No exhaustive gap claim is made.

| Generator | Related SDK spec behavior | HYDRA exploration |
| --- | --- | --- |
| Trait boundary | Matching or falling back from a segment override | Same rule evaluated with missing, string, boolean and integer traits |
| Segment logic | Local identity flags with a matching segment | Nested ALL and ANY over two trait conditions |
| Flag state | Local environment flags | Enabled state, null and strings combined with segment targeting |

The [Track 3 overview](https://www.wemakedevs.org/hackathons/flagsmith), [rules](https://www.wemakedevs.org/hackathons/flagsmith/rules), and [judging guide](https://www.wemakedevs.org/blogs/how-to-win-toggle-wars) are the submission references. The workbench is an independent companion to Flagsmith. The strongest live claim depends on the local capture smoke test.

One fresh Node process per evaluation bounds process lifetime and avoids cache carryover. The tradeoff is process startup overhead. The HTTP application uses local Python and SQLite with server-sent events. Its three navigable views share one persisted record, and browsers and CLI call the same core functions.
