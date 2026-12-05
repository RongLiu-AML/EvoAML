# M2-B Stage 1: synthetic GNN feasibility preregistration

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
python -m pytest -q spikes/001-gnn-feasibility/tests
```

`preregistration.json` remains deliberately unsealed until the independent test
custodian supplies the opaque SHA-256 commitment for the withheld full test
manifest. A developer-generated placeholder is not an acceptable commitment.
