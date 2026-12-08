# M2-B Stage 1: synthetic GNN feasibility preregistration

Stage 2 is available only through the protected
`.github/workflows/m2b-confirmatory.yml` workflow after independent approval.
Its unprivileged gate atomically consumes the approval before the protected job
receives the held-out secret. The runner accepts no configuration overrides and
publishes exactly four aggregate JSON files.

## Question

Can the frozen synthetic-only GNN experiment and preregistration mechanism be
executed deterministically and safely enough to justify one held-out
confirmatory run against the frozen NetworkX baseline?

## Evidence

Two clean validation replays produce byte-identical stable artifacts. The test
suite exercises schema leakage, split overlap, malformed graphs, undefined
metrics, and resource ceilings. The held-out commitment is public while its
seeds, graphs, and truth remain custodian-held.

## What worked

The generator, common-feature GNN, baseline wrapper, paired scenario bootstrap,
artifact hashing, and volatile provenance separation execute deterministically.
This protocol deliberately freezes clustering as `none` and secondary metrics
as an empty list; Stage 2 may not add either after held-out release.

## What failed or surprised us

Validation performance is below the frozen baseline. The initial draft also
revealed that Git commit self-reference is unsuitable for deterministic
artifacts, top-level schema leakage needed explicit rejection, and sector-only
GNN features made the primary comparison unfair. These are now closed by a
frozen implementation identity, exact schema allowlists, and common numeric
features for the primary candidate.

## Verdict: PARTIAL

Execution and preregistration mechanics are validated, but model effectiveness
is not demonstrated. Only the independently approved, single confirmatory run
may produce the protocol's final `DEMONSTRATED` or `NOT_DEMONSTRATED` verdict.

This directory is research-only. It contains a minimal NumPy graph convolution
prototype and a deterministic train/validation qualification path. It does not
contain, generate, read, or infer held-out confirmatory graphs, seeds, or truth.

The output is **synthetic feasibility only — authorized human review
required**. Scores are ranking values, not AML findings, risk probabilities, or
SAR decisions. Nothing here is connected to the EvoAML dashboard or report
adapter.

Stage 1 commands, after `python -m pip install ".[dev]"`:

```bash
python spikes/001-gnn-feasibility/run_validation.py --output /tmp/m2-run-a
python spikes/001-gnn-feasibility/run_validation.py --output /tmp/m2-run-b
python spikes/001-gnn-feasibility/compare_replays.py /tmp/m2-run-a /tmp/m2-run-b
python spikes/001-gnn-feasibility/verify_sealed_replay.py
python -m pytest -q spikes/001-gnn-feasibility/tests
```

The sealed replay uses `replay-requirements.txt` with exact versions and wheel
hashes. It includes SciPy because NetworkX PageRank dispatches to SciPy; an
environment without SciPy silently exercises the baseline's exception fallback
and is not an admissible replay environment.

The public manifest contains only the independent custodian's opaque SHA-256
commitment. Held-out seeds, graphs, and truth remain inaccessible until this
specific preregistration commit receives independent approval.
