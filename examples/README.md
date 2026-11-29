# Example services

Two example services pin a Flagsmith SDK. The [Flagsmith SDK upgrade workflow](../.github/workflows/flagsmith-sdk-upgrade.yml) runs the HYDRA action in zero-config mode on every pull request that changes either file: it reads the release on the base branch and in the pull request, gates that exact upgrade against the running experiment in [fixtures/experiment-cohort.json](../fixtures/experiment-cohort.json), and comments the verdict on the pull request.

| Service | Manifest | Pinned SDK |
| --- | --- | --- |
| checkout-service | [package.json](checkout-service/package.json) | Node `flagsmith-nodejs` |
| pricing-service | [requirements.txt](pricing-service/requirements.txt) | Python `flagsmith` |
