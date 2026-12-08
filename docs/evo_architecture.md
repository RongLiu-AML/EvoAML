# EvoAML Technical Architecture and Prototype Boundary

## Status

EvoAML is a research demonstration prototype. The checked-in modules implement
deterministic algorithms only where explicitly stated below; the synthetic
demo uses a fixed local random seed to provide repeatable smoke-test output.
No component is a validated AML model, regulatory-grade control, standard
FinCEN SAR implementation, or filing integration.

## Current system flow

```text
synthetic records or validated CSV/JSON input
        |
        v
MultiSourceIngestor + shared fail-closed validation
        |
        v
HeterogeneousGraphBuilder (NetworkX directed graph)
        |
        +--> GraphTracker (relative centrality/PageRank thresholds,
        |                  amount signals, and explainable AML heuristics)
        |
        +--> TemporalAnalyzer (observed timestamp/amount histories,
        |                      sliding windows and z-scores)
        |
        v
fuse_risk_score (transparent deterministic heuristic weighting)
        |
        v
BSASARGenerator (demonstration text or Python dictionary)
        |
        v
Streamlit display, CLI JSON, or example stdout
```

The graph and temporal paths are invoked sequentially by the dashboard, CLI
analysis command, and workflow example. `fuse_risk_score` combines available
graph and temporal heuristic components with explicit weights, falling back to
the graph score when temporal evidence is unavailable or insufficient. This is
deterministic rule-based fusion, not a learned model. The resulting value is an
investigation-priority heuristic, not a calibrated probability or filing
threshold.

## Module contracts

### Data pipeline

- `src/evoaml/data_pipeline/graph_builder.py` converts validated transaction
  dictionaries into a NetworkX `DiGraph`. Repeated sender/receiver pairs are
  aggregated by amount and count, and observed sector metadata is retained on
  graph nodes.
- `src/evoaml/data_pipeline/ingestor.py` reads CSV from a path or file-like
  object and JSON from a path. It normalizes the supported `sender`/`from` and
  `receiver`/`to` aliases, then applies the shared transaction validator. The
  prototype does not implement database connections despite the broader class
  name.
- `src/evoaml/data_pipeline/anonymizer.py` masks limited email patterns and hashes
  account identifiers only when a salt is explicitly supplied by argument or
  environment configuration.

The shared minimum boundary rejects empty identifiers and datasets, non-finite
or negative amounts, and malformed ISO-8601 timestamps. It does not define
duplicate, currency, timezone-normalization, schema-version, or provenance
semantics.

### Graph analysis

`src/evoaml/core_engine/graph_tracker.py` ranks graph nodes using distribution-
relative quantiles for NetworkX degree centrality and weighted PageRank, plus a
caller-selected high-amount threshold. It also emits explicit evidence for
three rule-based patterns: cross-sector pass-through, directed round-tripping
cycles of length two through four, and repeated near-threshold structuring.
Cycle traversal is bounded and reports whether the evidence search was
truncated. Results include observed `sector`/`sectors`, trigger factors, and
structured computational evidence. The module does not contain a GNN,
embeddings, a trained anomaly detector, or a validated typology classifier.
Returned risk scores are deterministic rule sums, not probabilities.

### Temporal analysis

`src/evoaml/core_engine/temporal_pattern.py` calculates sliding-window means, standard
deviations, and z-scores over numeric sequences. It applies heuristic labels
based on recent means and anomaly counts. It does not implement attention,
sequence learning, model fitting, or validated behavioral typologies.

### Demonstration report adapter

`src/evoaml/compliance_adapter/bsa_sar_generator.py` formats a short narrative or
returns a Python dictionary. The name is historical: its output is not a
standard FinCEN SAR form, is not XML, has not been validated for e-filing, and
must not be submitted without an authorized human investigation and separate
filing process.

The adapter must be treated as presentation-only. It does not decide that
activity is suspicious, make a legal or compliance conclusion, or determine
whether a SAR should be filed.

## Execution surfaces

- `python -m streamlit run app.py` starts the demonstration dashboard after dependencies
  are installed.
- `python3 examples/workflow_demo.py` runs the synthetic terminal example.
- `python3 examples/benchmark_demo.py` runs the labeled deterministic synthetic
  comparison benchmark.
- The `evoaml` distribution installs the research package from `src/evoaml`.
- The installed `evoaml analyze` command accepts validated CSV or JSON input and
  writes an investigation-support JSON report. `evoaml benchmark` invokes the
  same synthetic benchmark implementation as the benchmark example and emits
  Precision@K, Recall@K, F1, per-typology recall, the random-recall baseline,
  and explicit synthetic-only/human-review safety fields.
- The CLI is a prototype execution surface, not a stable service API or
  compatibility guarantee. There is no container or supported deployment
  topology.

Both repository demonstration adapters import the installed `evoaml` package;
they do not mutate the module search path. They remain development
demonstrations, not deployment interfaces. Installation and clean-environment
acceptance are defined by the
[packaging, installation, and execution contract](m1-packaging-contract.md).

The dashboard catches unexpected analysis failures and displays only one fixed,
non-sensitive public message. Exception text is discarded at this presentation
boundary so input paths, entity identifiers, raw records, and parser details are
not echoed to the user. The exception stops the current run rather than
continuing with fallback analysis. The prototype still has no operational audit
logging or secure error-monitoring channel.

## Data and security boundary

Only synthetic or explicitly authorized, de-identified data is in scope. The
prototype provides no access control, encryption, secret store, retention or
deletion enforcement, immutable audit trail, tenant isolation, monitoring, or
incident-response integration. Direct identifiers, credentials, SAR material,
and production customer data are out of scope.

Generated narratives may include supplied identifiers. The anonymizer now
requires an explicit non-empty salt, but this prototype does not manage salt
generation, storage, access, or rotation. These limitations must be resolved
and independently reviewed before any expansion of the data scope.

## Missing capabilities

The current repository does not provide:

- comprehensive schema and semantic validation beyond the M0-B minimum;
- operational privacy, penetration, load, or security testing;
- GNN or attention-model training, evaluation, or inference;
- calibrated scoring, model validation, validated model explainability or
  explanation-effectiveness evaluation, or drift monitoring; the existing
  structured evidence records deterministic rule triggers only;
- case workflow, investigator disposition, or human approval records;
- standard SAR fields, XML generation, e-filing, or regulator integration; or
- production packaging, deployment, observability, or operational controls.

## M0-B test and safety baseline

M0-B hardens the existing heuristic prototype without introducing or claiming
a new analytical model. Its implemented baseline is:

1. Seed every synthetic generator and freeze a repeatable smoke fixture.
2. Add unit tests for ingestion, graph aggregation and scoring, temporal edge
   cases, anonymization, and demonstration report behavior.
3. Add an end-to-end smoke test that produces stable, non-regulatory output.
4. Reject empty entities, empty datasets, non-finite or negative amounts, and
   malformed timestamps at the shared input boundary.
5. Require explicit secure salt configuration for identifier hashing and avoid
   exposing sensitive values in expected errors.
6. Separate runtime and test dependencies and run the suite on Python 3.11 and
   3.12 in CI.
7. Preserve the human-review and non-compliance boundaries in user-visible
   output.

Passing M0-B demonstrates only that the documented prototype behaves
consistently at its current boundary. It does not validate AML effectiveness,
fairness, legal compliance, or suitability for operational deployment.

## M2 heuristic pipeline behavior

The graph and temporal demonstration paths consume the same validated input
transactions. Temporal features are deterministic aggregates of observed
amounts and timestamps; missing or short histories produce `Insufficient Data`
and are never replaced with generated values. Graph detection applies the
selected amount threshold and sensitivity mode and carries source sector
metadata into investigation summaries.

The displayed fused score is a documented weighted combination of graph and
temporal heuristic components. It is an investigation-priority score, not a
calibrated probability, evidence of suspicious activity, or a filing threshold.
All output remains subject to authorized human review.

## M3 explainable heuristics and synthetic benchmark

Graph ranking uses distribution-relative degree-centrality and PageRank
thresholds rather than fixed cutoffs. Three domain heuristics add explicit
evidence dictionaries: multi-sector pass-through with balanced inbound/outbound
amounts, directed cycles of length two through four under a fixed traversal
budget, and repeated near-threshold outflows inside a bounded time window.

The labeled synthetic benchmark injects these patterns plus recent transaction
acceleration into deterministic normal background traffic. Its Precision@K,
Recall@K, F1, and per-typology recall support repeatable algorithm comparisons
and regression tests. Synthetic performance is not evidence of detection
quality on real financial data, regulatory effectiveness, production fitness,
or a filing decision. Human review remains mandatory.

## M2 research boundary

Issue #5's proposed GNN remains an isolated research target. Its graph schema,
synthetic-only evidence boundary, leakage-safe scenario split, frozen NetworkX
comparison, feasibility thresholds, and human-review output restrictions are
defined in the [M2 GNN feasibility contract](m2-gnn-feasibility-contract.md).
Until that protocol is implemented and independently evaluated, the existing
NetworkX heuristic remains the only graph-analysis implementation and no GNN
effectiveness claim is permitted.

The archived spike's tensor byte hashes are specific to NumPy's `x86-64-v4`
SIMD path. Cross-ISA CI still fails closed on dependency evidence, manifests,
graph hashes, tensor-hash structure and seed coverage, safety fields, and
semantic metric/ranking differences beyond `abs_tol=1e-10` and
`rel_tol=1e-12`. On an `x86-64-v4` runner, the original byte-for-byte replay is
an additional required check. This portability rule does not change the sealed
artifacts, algorithm gates, or archived `NOT_DEMONSTRATED` conclusion.
