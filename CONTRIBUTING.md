# Contributing

Install Python and Node dependencies as described in the README. Run `python hydra.py doctor --full` before submitting changes.

Add a generator family by extending `FAMILIES` and creating a bounded transformation in `generate`. Preserve referenced feature and segment IDs, add a deterministic test, and record a known matching and nonmatching identity. Relate the transformation to a documented Flagsmith behavior in the decision log. Keep suspected differences separate from reviewed expectations.
