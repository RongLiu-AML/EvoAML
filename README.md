# EvoAML: Evolutionary Anti-Money Laundering Research Prototype

[English](README.md) | [中文](README_zh.md)

**Created and maintained by [Rong (Zoe) Liu](https://github.com/RongLiu-AML)**

EvoAML is an open-source research prototype for anti-money laundering analysis.
It helps analysts explore transaction networks, examine changes in payment
activity over time, and understand why an entity was flagged for further
review.

[Original repository](https://github.com/RongLiu-AML/EvoAML) ·
[LinkedIn](https://www.linkedin.com/in/rong-zoe-liu/)

## Status and scope

EvoAML is an early research and demonstration prototype for exploring graph and
temporal signals in transaction data. It is not a production monitoring system,
a validated model, a regulatory-grade control, or a filing system. Its outputs
support investigation prioritization only. They do not establish suspicious
activity, make a legal or compliance determination, or decide whether a
Suspicious Activity Report (SAR) should be filed.

An authorized compliance professional must review the source data, supporting
evidence, model limitations, and applicable law before taking any action.

## Current implementation

The checked-in prototype currently provides:

1. **Transaction graph construction** using a NetworkX directed graph.
2. **Explainable graph heuristics** using scale-relative centrality/PageRank
   thresholds plus cross-sector pass-through, bounded round-tripping cycles,
   and near-threshold structuring evidence.
3. **Temporal heuristics** using sliding-window summary statistics over
   validated, time-aggregated transaction amounts.
4. **Demonstration text output** that summarizes graph and temporal results.
5. **A Streamlit demonstration UI** and a command-line workflow example built
   from synthetic or user-supplied CSV data.

The repository does not currently implement a graph neural network, dynamic
self-attention, trained or validated risk model, calibrated score fusion,
standard FinCEN SAR form, XML filing export, direct e-filing, case management,
or automated filing decision.

## Quick start

Use an isolated Python environment. `pyproject.toml` is the dependency source
of truth for prototype evaluation; it is not a reproducible production lock.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install .
evoaml analyze transactions.csv --min-amount 10000 --mode standard --output report.json
evoaml benchmark --seed 20261205
python3 examples/benchmark_demo.py
python3 -m streamlit run app.py
```

Run the synthetic workflow example with:

```bash
python3 examples/workflow_demo.py
```

To use the user-supplied IBM Transactions for AML dataset for research
evaluation only:

```bash
# Download the IBM dataset yourself and keep it outside this repository.
python3 -m pip install .
evoaml analyze ./path/to/ibm-transactions.csv --schema ibm_aml --output report.json
```

EvoAML does not distribute this public synthetic dataset. Results are heuristic
research outputs, not compliance determinations or evidence of real-world or
production effectiveness, and always require authorized human review.

The CLI benchmark and the following example both run the labeled synthetic AML
comparison benchmark:

```bash
python3 examples/benchmark_demo.py
```

The benchmark command and example inject known synthetic typologies into deterministic background
traffic and reports Precision@K, Recall@K, F1, and per-typology recall. It is
only an algorithm-regression baseline; high synthetic metrics do not establish
real-world, regulatory, or production effectiveness.

The example uses a fixed seed so the same checked-in workflow produces stable
synthetic values and output. See `examples/` for the current workflow source.

## Input contract

The dashboard accepts transaction data in CSV format with these required
columns:

- `sender` (string): source entity identifier;
- `receiver` (string): destination entity identifier; and
- `amount` (number): transaction amount.

Optional columns are:

- `sector` (string): industry-sector label; and
- `timestamp` (string): transaction timestamp.

```csv
sender,receiver,amount,sector,timestamp
Entity_001,Entity_002,50000,Energy,2024-01-15
Entity_003,Entity_001,25000,Finance,2024-01-16
```

The shared prototype input boundary rejects empty datasets and identifiers,
non-finite or negative amounts, and malformed ISO-8601 timestamps. It does not
yet define duplicate handling, currencies, timezone normalization, schema
versions, or provenance semantics.

## Data-safety boundary

- Use synthetic or explicitly authorized, de-identified data only.
- Do not upload production customer data, direct identifiers, credentials, SAR
  material, or other sensitive records to this prototype.
- The repository does not provide access control, encryption, retention,
  deletion, audit logging, tenant isolation, or secure secret management.
- `DataAnonymizer` is experimental and refuses to hash identifiers unless the
  caller supplies a salt explicitly or through `EVOAML_SALT`. Salt storage,
  rotation, and access control remain the caller's responsibility.
- Generated narratives and console output may expose supplied values. The
  dashboard replaces unexpected exception text with a fixed public message so
  input paths, entity identifiers, raw records, and parser details are not
  echoed through its error display. This does not add audit logging or make the
  prototype suitable for sensitive or production data.

## Known gaps and next maintenance slice

M0-A documents the prototype boundary. M0-B establishes a test and safety
baseline without claiming analytical or regulatory validation. It includes:

- deterministic synthetic examples;
- unit and end-to-end smoke tests for the existing heuristic pipeline;
- fail-closed validation for empty entities, empty datasets, invalid amounts,
  and malformed timestamps;
- explicit secure-salt handling for anonymization;
- separated runtime and development dependencies; and
- Python 3.11 and 3.12 continuous-integration checks.

Install development/test dependencies and run the suite with:

```bash
python3 -m pip install ".[dev]"
python3 -m pytest -q
```

After installation, the standard CLI accepts validated CSV or JSON input and
runs a deterministic synthetic benchmark:

```bash
evoaml analyze transactions.csv --min-amount 10000 --mode standard --output report.json
evoaml benchmark --seed 20261205
```

CLI reports and dashboard downloads are investigation-support summaries. They
require human review and are not compliance determinations or filing decisions.

GNNs, attention models, regulatory filing integration, and production hardening
are future work and require separate contracts, evidence, and independent
review.

## Documentation

- [Technical architecture and boundaries](docs/evo_architecture.md)
- [M1 packaging, installation, and execution contract](docs/m1-packaging-contract.md)
- [M2 GNN synthetic feasibility contract](docs/m2-gnn-feasibility-contract.md)
- [Development phases and actual status](docs/planning/development_phases.md)
- [BSA/AMLA research mapping](docs/bsa_amla_2020_mapping.md)

The regulatory mapping is contextual research material. It is not evidence of
legal compliance, control effectiveness, or filing compatibility.
