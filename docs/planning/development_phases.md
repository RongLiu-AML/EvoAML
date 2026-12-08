# EvoAML Phased Development Plan and Status

## Purpose and status rules

This document records both the current repository state and the remaining
research roadmap. It is not a claim that every phase objective is complete.
Status is assigned to individual capabilities using these three categories:

- **Implemented:** present on `main`, covered by the repository's current
  contracts and tests, and usable only within the documented prototype boundary.
- **Research archived:** retained as isolated, reproducible research evidence;
  it is not connected to the supported prototype workflow and does not establish
  real-world effectiveness.
- **Not implemented:** an objective only. It requires a separate contract,
  implementation, validation evidence, and independent review before the status
  may change.

An implemented prototype feature is not necessarily validated, compliant, or
production-ready. Phase completion requires its contract, implementation,
automated tests, limitations, and independent review evidence to agree.

## Current status at a glance

### Implemented

- Installable `evoaml` package under `src/evoaml`, with Python 3.11 and 3.12 CI.
- Fail-closed minimum transaction validation for empty data or identifiers,
  invalid amounts, and malformed timestamps.
- CSV and JSON ingestion with supported field aliases, NetworkX directed-graph
  construction, repeated-edge aggregation, and retained sector metadata.
- Explicit-salt identifier hashing and limited email masking. Salt lifecycle and
  operational privacy controls remain the caller's responsibility.
- Deterministic NetworkX graph heuristics using distribution-relative
  centrality/PageRank thresholds and caller-selected high-amount thresholds.
- Rule-trigger evidence for cross-sector pass-through, bounded round-tripping
  cycles, and near-threshold structuring; cycle search reports truncation.
- Sliding-window temporal statistics and deterministic graph/temporal risk
  fusion for investigation prioritization.
- A labeled deterministic synthetic benchmark reporting Precision@K, Recall@K,
  F1, per-typology recall, and a random-recall baseline.
- `evoaml analyze` for validated CSV/JSON input and `evoaml benchmark` for the
  synthetic benchmark, both producing explicit safety fields or boundaries.
- Streamlit demonstration UI showing trigger factors, sectors, and structured
  rule evidence, plus workflow and benchmark examples.
- Demonstration narrative/dictionary output from `BSASARGenerator`. Despite its
  historical name, this is an investigation summary, not a standard SAR.

### Research archived

- `spikes/001-gnn-feasibility/` contains the sealed, synthetic-only GNN
  feasibility experiment, preregistration machinery, deterministic replay
  evidence, and a frozen NetworkX comparison.
- Its recorded Stage 1 verdict is **PARTIAL**: execution and preregistration
  mechanics were demonstrated, but model effectiveness was not demonstrated.
- The spike is isolated from the package, CLI, dashboard, risk fusion, and
  report adapter. Its artifacts must not be edited to imply that a GNN is part
  of the implemented EvoAML pipeline.

### Not implemented

- A GNN, learned embeddings, trained anomaly detector, or validated typology
  classifier in the supported pipeline.
- Dynamic self-attention, sequence learning, trained temporal models, or
  calibrated score fusion.
- Real-world AML effectiveness validation, fairness validation, model
  validation, validated explainability, drift monitoring, or production
  thresholds.
- Comprehensive data semantics such as currencies, duplicate policy, timezone
  normalization, schema versioning, lineage, and provenance.
- Standard FinCEN SAR fields, validated narrative generation, XML export,
  e-filing, regulator integration, or automated filing decisions.
- Case management, investigator disposition/approval records, or operational
  audit workflow.
- Production access control, encryption, secret management, tenant isolation,
  retention/deletion enforcement, monitoring, incident response, deployment
  topology, or a supported container release.
- Production readiness or a version 1.0 release.

## Safety and compliance boundary

EvoAML is a research and demonstration prototype. Use only synthetic or
explicitly authorized, de-identified data. The implemented scores are
deterministic investigation-priority heuristics, not calibrated probabilities,
findings of suspicious activity, compliance determinations, or filing
thresholds. Synthetic benchmark results are for regression and algorithm
comparison only; they are not evidence of real-world, regulatory, or production
effectiveness.

Every output requires review by an authorized human who must examine the source
data, supporting evidence, limitations, and applicable law. EvoAML does not
decide whether a Suspicious Activity Report should be filed and does not submit
reports to any regulator.

## Phase roadmap

### Phase 1: Foundation, safety baseline, and packaging — Implemented

**Objective:** Establish a truthful, installable prototype with explicit
boundaries and repeatable quality checks.

Implemented scope includes the repository structure, architecture and research
mapping, `src/evoaml` package identity, CLI entry point, dependency ownership,
minimum fail-closed validation, deterministic examples, unit/end-to-end tests,
and Python 3.11/3.12 CI. These controls establish prototype consistency only;
they do not demonstrate legal compliance or control effectiveness.

### Phase 2: Transaction ingestion and graph construction — Partially implemented

**Implemented:** validated CSV/JSON ingestion, supported sender/receiver aliases,
NetworkX graph construction, repeated-edge aggregation, sector metadata, and
explicit-salt identifier hashing.

**Not implemented:** database connectors, heterogeneous graph tensors, complete
privacy controls, production data governance, comprehensive schema semantics,
and operational provenance.

**Next gate:** review the [Phase 2 data semantics contract](../phase2-data-semantics-contract.md)
and address its explicitly unresolved semantics in separate implementation
slices before expanding accepted data or adding connectors.

### Phase 3: Graph analysis and AML pattern research — Heuristics implemented; GNN research archived

**Implemented:** scale-relative NetworkX centrality/PageRank ranking, amount
signals, three explainable rule patterns, structured computational evidence,
and bounded-cycle truncation reporting.

**Research archived:** the sealed synthetic GNN feasibility spike. It is
reproducible research evidence with a PARTIAL Stage 1 verdict, not an integrated
or validated model.

**Not implemented:** production GNN inference, learned embeddings, model
training, validated graph anomaly detection, calibrated probabilities, or
real-world effectiveness evidence.

**Next gate:** any continuation must use a separately approved research contract
and may not replace the heuristic pipeline until effectiveness, safety, and
integration evidence pass independent review.

### Phase 4: Temporal analysis and score fusion — Heuristics implemented

**Implemented:** sliding-window means, standard deviations, z-scores, heuristic
labels, and transparent deterministic fusion with graph results. Missing or
insufficient histories remain explicitly insufficient and are not synthesized.

**Not implemented:** dynamic self-attention, sequence learning, fitted temporal
models, calibrated fusion, false-positive reduction claims, or drift monitoring.

**Next gate:** preregister temporal-model evaluation and calibration criteria
before introducing learned temporal behavior.

### Phase 5: Investigation summaries and regulatory integration — Demonstration output only

**Implemented:** human-readable narrative and dictionary summaries for
investigation support, exposed through examples, CLI JSON, and the dashboard.

**Not implemented:** a standard FinCEN SAR, complete BSA fields, validated NLG,
XML/e-filing compatibility, regulator integration, case decisions, or automated
filing. The `BSASARGenerator` name does not change this boundary.

**Next gate:** obtain legal/compliance requirements and define a reviewed filing
schema and human-approval workflow before any regulatory integration work.

### Phase 6: Demonstration UI, evaluation, and deployment — Prototype demonstration implemented

**Implemented:** Streamlit demonstration UI, `evoaml analyze`, `evoaml benchmark`,
workflow example, benchmark example, installable wheel, and deterministic CI
checks. The UI exposes graph/temporal factors and rule-trigger evidence for human
inspection.

**Not implemented:** production deployment, stable service API, authentication,
authorization, audit logging, observability, reliability/load evidence,
operational security controls, supported Docker deployment, or version 1.0.

**Next gate:** create a threat model, deployment contract, operational test plan,
and release criteria before describing the system as deployable or
production-ready.

## Status-change requirements

A capability moves to **Implemented** only when all of the following exist and
agree:

1. a reviewed scope and interface contract;
2. implementation on the supported package path;
3. deterministic automated tests and acceptance evidence;
4. documented failure modes, data and privacy boundaries, and safety language;
5. independent review confirming that implementation and documentation match.

Archived research stays **Research archived** until a separately reviewed
integration decision is made. Roadmap text, synthetic metrics, a green CI run,
or a research artifact alone cannot promote a capability or justify regulatory,
real-world effectiveness, or production-readiness claims.
