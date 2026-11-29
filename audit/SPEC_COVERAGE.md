# Spec-aware campaign evidence

## VERIFIED within the bounded catalog

The pinned SDK-spec reference is the local identity flag feature at revision 942568f18f0b0178c61975c6d6e3b73ec7bf9864. The reviewed comparison covers its matching and fallback segment scenarios. Other SDK-spec features and upstream engine vectors were contextual references. A single string equality input maps to the known pattern. A typed boundary, a multi-condition rule and competing distinct priorities are generated combinations for this catalog.

HYDRA aggregates only case records with actual usable SDK outputs. The observed-combination table records trait types and missing values, operators, maximum nesting depth, configured segments, override type, priority values, multivariate flag presence, and offline mode. Two matching segments are inferred only in the known generated family with exact string equality. Other match counts are left unspecified. Pattern rows with no evaluations are marked unexplored for that specific run.

Identity overrides, multivariate generation, remote evaluation and non-equality operators are outside the general campaign generator. The separate historical lane generates multivariate identity-override inputs for Node's documented regression. The catalog describes observed scenario dimensions and applicability across the inspected patterns.

[Reference scenarios](https://github.com/Flagsmith/sdk-spec/blob/942568f18f0b0178c61975c6d6e3b73ec7bf9864/features/local__get_identity_flags.feature) · [Shared engine fixtures](https://github.com/Flagsmith/engine-test-data)

## Representative proposal in the official harness

The matching-segment proposal executed through the pinned upstream runner, its official Python harness and the Python SDK's published steps. Flagsmith 2.294.0 served the provisioned configuration on loopback. The runner reported 11/11 implemented steps and one passing scenario. The portable diagnostic fixture supplied the input shape. The pinned SDK-spec matching-segment scenario supplied the expected output.

Reproduce with Bash from the HYDRA directory after starting the disposable local Flagsmith service and installing the README dependencies in an activated environment. Use fresh output paths.

```bash
SPEC="$(mktemp -d)"
SDK="$(mktemp -d)"
FEATURES="$(mktemp -d)"
git clone https://github.com/Flagsmith/sdk-spec.git "$SPEC"
git -C "$SPEC" checkout 942568f18f0b0178c61975c6d6e3b73ec7bf9864
git clone https://github.com/Flagsmith/flagsmith-python-client.git "$SDK"
git -C "$SDK" checkout b2e541d089303cb4cd3493a74665fa4964ac9472
python -m pip install pytest==8.4.2 pytest-bdd==8.1.0
python hydra.py export-spec fixtures/controls/reduced-segment.json > "$FEATURES/proposal.json"
python -c 'import json, pathlib, sys; path=pathlib.Path(sys.argv[1]); (path/"matching-segment.feature").write_text(json.loads((path/"proposal.json").read_text())["gherkin"], encoding="utf-8")' "$FEATURES"
export SDK_COMMAND="\"$(command -v python)\" \"$SPEC/harness/python/harness.py\" \"$SDK/sdk-spec/steps.py\""
export SPEC_FEATURES_DIR="$FEATURES" TAGS=local-evaluation
export FLAGSMITH_URL=http://127.0.0.1:8000 FLAGSMITH_SDK_URL=http://127.0.0.1:8000
(cd "$SPEC/runner" && python -m pytest -q)
```

The inspected harness can provision segments and assert a flag's enabled state and value. Its step set cannot provision the historical multivariate identity override or express the expected release-specific serialization error. Use the independent JSON replay for that witness. The upstream Node library already has a dedicated regression test for the documented behavior. The generated Gherkin remains a candidate for review. [Executed feature](ci-upgrade-linux/matching-segment.feature) · [Official runner output](historical-discovery/sdk-spec-run.txt) · [Upstream Node regression](https://github.com/Flagsmith/flagsmith-nodejs-client/pull/279)
