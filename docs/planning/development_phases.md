# EvoAML Phased Development Plan

## Status interpretation

This file is a forward-looking research plan, not a record that all listed
capabilities are implemented. As of M0-A, the repository contains a runnable
heuristic demonstration: NetworkX centrality/PageRank rules, sliding-window
statistics, demonstration narrative text, and a Streamlit UI. It does not yet
contain the GNN, dynamic self-attention, standard FinCEN SAR/e-filing support,
production deployment controls, or validation evidence described as objectives
below.

The phase headings and deliverables describe intended work. A phase is complete
only after its contract, implementation, automated tests, limitations, and
independent review evidence agree. The earlier README completion markers are
superseded by the status in this section and the repository's test evidence.

Current maintenance sequence:

1. **M0-A — prototype boundary documentation:** define truthful capability,
   input, data-safety, human-review, and non-compliance boundaries.
2. **M0-B — test and safety baseline:** deterministic examples, minimum
   fail-closed input validation, secure salt configuration, unit/end-to-end
   tests, dependency separation, and Python 3.11/3.12 CI.
3. **M1-A — packaging contract:** define the supported Python matrix, `evoaml`
   distribution and import identity, `src/evoaml` layout, dependency ownership,
   standard demo commands, and clean-environment acceptance evidence.
4. **M1-B — packaging implementation:** implement M1-A without changing the
   prototype's analytical behavior or weakening M0 safety boundaries.
5. **M2-A — GNN feasibility contract:** freeze the research question, graph and
   label schemas, synthetic evidence boundary, scenario-level split, NetworkX
   baseline, metrics, minimum improvement gates, reproducibility, failure
   conditions, and human-review-only output.
6. **M2-B — synthetic feasibility implementation:** implement and independently
   evaluate M2-A without replacing the current prototype graph path or making
   real-world effectiveness claims.

M0-A and M0-B do not complete Phases 3–6. New analytical or regulatory claims
require separate design, implementation, validation, and review work.

This document outlines the detailed 6-phase strategic roadmap for developing the EvoAML RegTech Framework. Each phase is designed to incrementally bridge the gap between advanced AML typologies (graph & temporal modeling) and FinCEN (BSA/AMLA 2020) compliance standards.

## Phase 1: Foundation & Compliance Architecture (Initial scaffold complete)
**Objective:** Establish the repository structure, define the regulatory mapping, and scaffold the core modules.
*   **Tasks:**
    *   Initialize Git repository with branch protection and CI/CD stubs.
    *   Draft the `AMLA 2020 Compliance Mapping` document (`bsa_amla_2020_mapping.md`).
    *   Design the high-level system architecture (`evo_architecture.md`).
    *   Implement empty class interfaces for `GraphTracker`, `TemporalAnalyzer`, and `BSASARGenerator`.
*   **Deliverable:** A fully structured, RegTech-oriented repository skeleton ready for algorithm integration.

## Phase 2: Heterogeneous Data Ingestion & Preprocessing
**Objective:** Build the data pipelines capable of handling cross-industry transaction logs (e.g., supply chain, energy mobility).
*   **Tasks:**
    *   Develop `src/evoaml/data_pipeline/ingestor.py` to parse multi-source financial CSV/JSON logs.
    *   Create `src/evoaml/data_pipeline/graph_builder.py` to convert flat transactions into heterogeneous graph structures (Nodes: Entities, Accounts; Edges: Transactions, Supply-Chain Links).
    *   Implement data anonymization to align with data privacy regulations.
*   **Deliverable:** A robust data ingestion module that outputs standardized graph tensors.

## Phase 3: Graph-Driven Tracking Integration (GNN Module)
**Objective:** Implement the core algorithm from the author's primary research paper on cross-industry monitoring.
*   **Tasks:**
    *   Integrate Graph Neural Network (GNN) embeddings within `src/evoaml/core_engine/graph_tracker.py`.
    *   Implement subgraph anomaly detection algorithms to identify obfuscated money laundering rings (layering and integration).
    *   Write unit tests simulating complex supply-chain money laundering typologies.
*   **Deliverable:** A functional GNN detection engine capable of scoring risk based on graph topology.

## Phase 4: Temporal Behavior Evolution Analysis
**Objective:** Implement the core algorithm from the author's primary research paper on temporal dynamics.
*   **Tasks:**
    *   Integrate Dynamic Self-Attention mechanisms in `src/evoaml/core_engine/temporal_pattern.py`.
    *   Develop logic to track how a flagged entity's transaction velocity and volume mutate over time.
    *   Fuse the temporal scores with the graph risk scores to reduce false positives.
*   **Deliverable:** A temporal analysis module that detects evolving AML typologies.

## Phase 5: BSA/AMLA 2020 Compliance Engine & SAR Generation
**Objective:** Translate the complex AI metrics into actionable, FinCEN-compliant regulatory reports.
*   **Tasks:**
    *   Flesh out `src/evoaml/compliance_adapter/bsa_sar_generator.py` to map GNN and Temporal outputs to specific BSA reporting fields.
    *   Implement natural language generation (NLG) templates for the SAR Narrative section.
    *   Ensure outputs are structured in an auditable JSON/XML format compatible with government e-filing systems.
*   **Deliverable:** An automated reporting engine that makes AI outputs understandable for compliance officers and regulators.

## Phase 6: System Simulation, UI, and Deployment Readiness
**Objective:** Create end-to-end demonstrations proving the real-world viability of EvoAML for financial institutions.
*   **Tasks:**
    *   Develop interactive Jupyter Notebooks in `examples/` demonstrating the full lifecycle from data ingestion to SAR generation.
    *   Create a lightweight Streamlit dashboard (`app.py`) for compliance officers to visualize anomalous subgraphs and temporal trends.
    *   Finalize API documentation, write deployment guides (Docker setup), and release version 1.0.
*   **Deliverable:** A production-ready demonstration suite with a visualization dashboard.
