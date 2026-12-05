# M2 GNN Cross-Industry Tracking Feasibility Contract

Status: proposed research contract for
[Issue #5](https://github.com/RongLiu-AML/EvoAML/issues/5). M2-A defines the
experiment; it does not authorize implementation claims, operational use, or
use of real consumer data.

## Decision boundary

Issue #5 asks for GNN-based cross-industry tracking and ranked suspicious
subgraphs. The first implementation slice, M2-B, is limited to a synthetic,
offline feasibility experiment. It must answer whether a small graph model can
rank deliberately injected synthetic motifs more effectively than the current
NetworkX heuristic under a leakage-safe, reproducible protocol.

M2-B must not replace `GraphTracker`, alter dashboard or report behavior, add an
AML decision endpoint, or describe an experimental score as validated risk.
“Mock embedding layers” do not constitute evidence of feasibility: any model
included in the comparison must be trainable, evaluated out of sample, and
clearly namespaced as research code.

## Research question and hypotheses

Primary research question:

> On held-out synthetic graph scenarios generated independently from training
> scenarios, does a fixed GNN configuration improve entity-level detection of
> injected motifs over the existing NetworkX heuristic without using label,
> future, scenario-identity, or split information as features?

The unit of evaluation is a complete generated graph scenario, not an
individual edge or node sampled from a shared graph.

- **Null hypothesis:** the GNN's entity-ranking performance does not improve on
  the frozen heuristic baseline by the prespecified minimum.
- **Feasibility hypothesis:** the GNN meets every primary performance,
  reproducibility, leakage, and safety gate in this contract.

Failure to reject the null, an undefined metric, or a failed safety gate yields
`NOT_DEMONSTRATED`; it must not be reframed as partial production evidence.

## Canonical graph and field contract

### Graph unit

One scenario is one directed heterogeneous transaction graph over a declared
observation window. A scenario contains entity nodes and transaction edges.
M2-B may model all entity nodes with a single trainable node type, but it must
preserve sector metadata for stratified evaluation.

Each scenario has metadata that is never a model feature:

- `scenario_id`: stable opaque string, unique across all splits;
- `generator_version`: exact synthetic-generator version;
- `seed`: integer used to generate that scenario;
- `window_start` and `window_end`: timezone-aware UTC timestamps; and
- `scenario_family`: evaluation stratum, excluded from model inputs.

### Entity-node fields

- `entity_id` (required string): non-empty within a scenario and unique after
  type-sensitive normalization;
- `sector` (required categorical string): one value from the generator's frozen
  vocabulary, with an explicit `UNKNOWN` value; and
- `entity_type` (required categorical string): frozen to `ENTITY` in M2-B but
  retained to prevent silent future type conflation.

No name, account number, direct identifier, scenario ID, generator seed, split
name, injected-motif flag, or downstream label may enter node features.

### Transaction-edge fields

- `transaction_id` (required string): non-empty and unique within a scenario;
- `sender_id` and `receiver_id` (required strings): must resolve to distinct
  declared entity nodes;
- `amount` (required finite number): non-negative and associated with one
  declared scenario-wide currency;
- `currency` (required categorical string): one frozen synthetic currency in
  M2-B; no exchange-rate conversion is inferred;
- `timestamp` (required timestamp): timezone-aware UTC and within the scenario
  observation window; and
- `channel` (required categorical string): drawn from a frozen generator
  vocabulary with explicit `UNKNOWN` handling.

Parallel transactions are preserved as distinct observations for feature
construction. If the selected GNN library requires a simple graph, aggregation
must be a frozen deterministic preprocessing step that preserves at least
transaction count, total amount, mean amount, maximum amount, and first/last
timestamp. Self-transactions are rejected in M2-B.

### Temporal boundary

Every feature for an evaluated scenario is computed only from edges whose
timestamps are inside its observation window. No post-window transaction,
future outcome, later investigation, or full-dataset statistic may enter
features. M2-B does not claim dynamic-GNN or temporal-forecasting capability;
timestamps may only produce prespecified within-window edge features.

## Labels and synthetic generator

M2-B labels are synthetic ground truth, not legal or real-world AML labels.
The generator creates background behavior and injects prespecified graph motifs
such as cycles, fan-in/fan-out layering, and cross-sector pass-through chains.
The frozen suite includes both within-sector and cross-sector cases; the primary
Issue #5 comparison must report the cross-sector stratum separately.

- Entity target: `1` only when the entity is a member of an injected motif;
  otherwise `0`.
- Edge target: retained for audit evidence but not a required training target.
- Subgraph target: exact injected motif membership, used only for cluster
  evaluation after entity scoring.

Generation occurs before feature extraction. Label fields and injection audit
records are held in a separate truth object and must never be accepted by the
feature builder. Background distributions must overlap with motif distributions
so that amount, degree, sector, or timestamp alone is not a perfect label proxy.
Every confirmatory scenario must contain at least one positive and one negative
entity so its primary metrics are defined. Background-only scenarios may be
retained as a separately identified false-positive diagnostic set and do not
enter the primary paired comparison.

The generator contract must freeze scenario counts, graph-size ranges, class
prevalence ranges, motif families, feature distributions, and all random seeds
before confirmatory evaluation. Any post-result generator change creates a new
protocol version and invalidates the prior confirmatory result.

## Dataset admission and allowed evidence

M2-B is synthetic-only unless a later documentation slice admits a specific
public or real dataset. Admission requires, before retrieval or use:

- stable source and version identity with cryptographic hashes;
- license and redistribution permission;
- documented collection population, observation period, and unit of analysis;
- privacy, consent, sensitive-field, and retention review;
- defensible entity, edge, time, and label semantics;
- documented missingness, selection bias, representation, and known leakage
  risks; and
- approval of a dataset-specific split and evaluation contract.

Absent all of that evidence, public or real data must not enter the repository,
CI, model training, or performance claims. Synthetic feasibility results must
be labeled “synthetic feasibility only” and cannot support production-effect,
regulatory-effectiveness, or real-world detection claims.

## Split contract and leakage prevention

The generator assigns complete scenarios to train, validation, or test before
model fitting. Nodes, edges, or time slices from one scenario must never appear
in more than one split.

- Training split: model fitting and train-only preprocessing statistics.
- Validation split: model selection, early stopping, and threshold-free design
  comparison.
- Test split: one confirmatory evaluation after configuration freeze.

The frozen split manifest records every `scenario_id`, generator seed, scenario
family, graph size, label prevalence, and split. It is hashed and checked into
the research fixture directory. Scenario families and graph-size/prevalence
bands must be represented in every split; exact seeds remain disjoint.

The following leakage controls are mandatory:

1. Fit normalization, categorical vocabularies, imputers, and model parameters
   on training scenarios only.
2. Map validation/test categories absent from training to `UNKNOWN`; do not
   refit the vocabulary.
3. Exclude IDs, seeds, split names, generator bookkeeping, motif membership,
   labels, and post-window values from features.
4. Keep duplicate or derived scenarios in the same split; reject any duplicate
   canonical scenario hash across splits.
5. Run a prohibited-feature test that fails if truth-object keys are accepted
   by feature construction.
6. Freeze model selection before reading test labels. A rerun after a failed or
   inspected test result requires a new protocol version and new untouched test
   scenarios.

## Frozen baseline and model comparison

### NetworkX baseline

The baseline is the existing `GraphTracker` behavior at the M2-A base commit,
using its degree-centrality, weighted-PageRank, and degree-count rule sum. M2-B
must wrap this behavior without tuning it on test labels. The wrapper emits one
score for every entity, including entities the existing method would omit;
omitted entities receive the documented minimum score.

The base commit, baseline parameters, tie order, and score transformation must
be recorded in the experiment configuration. Fixing a baseline defect requires
a separate reviewed change and a new experiment protocol.

### Candidate GNN

M2-B may evaluate one prespecified, minimal message-passing architecture (for
example GraphSAGE or graph attention), selected in the implementation plan
before test evaluation. Its input features, layer count, hidden width,
activation, dropout, loss, optimizer, learning rate, class weighting, maximum
epochs, early-stopping rule, and parameter count must be frozen in a
machine-readable configuration.

Only training labels may update model parameters. Validation data may select an
epoch under the frozen early-stopping rule but may not be used for gradient
updates. Test data is evaluation-only.

The candidate and baseline consume the same admitted observation content and
are evaluated on the identical held-out scenarios. Extra features available
only to one method require a separately reported ablation and cannot establish
the primary comparison.

## Metrics and minimum feasibility gates

Metrics are computed per test scenario and summarized across scenarios. Ties
use stable `entity_id` ordering after score ordering. Undefined scenario-level
metrics remain undefined and are reported with counts; they are never replaced
with zero or silently dropped.

### Primary metrics

- Entity-level average precision (PR-AUC).
- Recall at `k`, where `k` equals the true positive-entity count for that
  scenario and is at least one.

### Secondary and diagnostic metrics

- ROC-AUC, with its class-imbalance limitation stated;
- precision at the same `k`;
- normalized discounted cumulative gain at `k`;
- recovered-motif entity overlap and exact-motif recovery rate after the frozen
  clustering rule;
- results by motif family, sector, graph-size band, and prevalence band; and
- runtime, peak memory, and trainable parameter count.

No single thresholded accuracy value is sufficient evidence.

### Minimum improvement threshold

Feasibility is demonstrated only if all of these gates pass on the untouched
test scenarios across at least five prespecified model-training seeds:

1. Mean paired PR-AUC improvement over the frozen NetworkX baseline is at least
   `0.05` absolute.
2. A scenario-block bootstrap 95% confidence interval for paired PR-AUC
   improvement has a lower bound greater than `0.00`.
3. Mean recall-at-`k` is not lower than the baseline, and its paired difference
   confidence interval has a lower bound no worse than `-0.02`.
4. Every prespecified motif family has at least one positive test scenario and
   a defined result; no family may be removed after results are observed.
5. All reproducibility, leakage, resource, and safety gates pass.

These thresholds are research go/no-go criteria, not estimates of practical or
regulatory significance. Failure yields `NOT_DEMONSTRATED`; it does not justify
threshold relaxation on the same test set.

## Output contract and human-review boundary

Research output is a versioned artifact containing:

- scenario and experiment identity;
- model and feature-contract version;
- ranked `entity_id`, opaque model score, stable rank, and evidence references;
- optional candidate clusters derived by a frozen clustering rule;
- metric values, undefined reasons, limitations, and split-manifest hash; and
- the exact statement `synthetic feasibility only — authorized human review
  required`.

Scores are ordering values, not calibrated probabilities of money laundering,
legal violations, or SAR filing need. Outputs must not say an entity committed
money laundering, is suspicious as a legal conclusion, or should be reported.
They must not trigger blocking, account action, investigation disposition, SAR
generation, or filing automatically. Authorized reviewers retain ownership of
all investigation and reporting decisions.

M2-B must not connect this research output to `BSASARGenerator`, the dashboard,
or any operational interface.

## Reproducibility and resource contract

The implementation must record:

- repository commit, Python version, operating-system/CPU identity, dependency
  versions, model configuration, generator version, split-manifest hash, and
  experiment timestamp;
- Python, NumPy, and model-framework seeds for generation, initialization,
  sampling, and training;
- deterministic CPU execution settings and any operation that cannot guarantee
  determinism; and
- SHA-256 hashes for configuration, split manifest, input fixtures, and result
  artifact.

The canonical feasibility run is CPU-only. The implementation plan must set a
reviewed wall-clock and memory ceiling before confirmatory execution. Exceeding
either ceiling fails the run rather than silently reducing data, seeds, epochs,
or model size. Two clean runs from the same commit and environment must produce
byte-identical manifests and metrics artifacts; if framework serialization is
not byte-stable, model files may differ only when a documented semantic hash of
all named tensors is identical.

## Fail-closed conditions

The experiment must stop without performance claims when any of these occurs:

- invalid, missing, non-finite, out-of-window, or unresolved graph fields;
- empty graphs, self-transactions, or duplicate transaction/scenario identity;
- a split overlap, duplicate canonical graph across splits, or unrecognized
  split-manifest change;
- a prohibited feature, truth field, post-window value, or test-derived
  preprocessing statistic reaches model input;
- no positives or no negatives in the aggregate held-out test set;
- a required aggregate metric, motif-family stratum, seed, hash, or provenance
  record is missing or undefined;
- nondeterministic metric output beyond exact serialized equality;
- NaN/Inf loss or scores, training divergence, early process termination, or
  resource-ceiling breach;
- test labels are read before the model/configuration freeze; or
- any code path connects model output to AML/SAR action or removes the required
  synthetic/human-review disclaimer.

Expected feasibility failure is a valid research outcome. The system must not
fall back to training-and-test evaluation on the same graph, a smaller
unregistered test set, or the heuristic output while labeling it as GNN output.

## M2-B acceptance evidence

M2-B is accepted as a feasibility implementation only when independent review
confirms:

1. the generator, graph schema, truth separation, split manifest, baseline
   wrapper, candidate configuration, metrics, and result schema are tested;
2. unit tests include deliberate leakage, split-overlap, malformed-graph,
   nondeterminism, and undefined-metric failures;
3. the complete M0/M1 suite remains green on Python 3.11 and 3.12;
4. the frozen synthetic experiment runs twice in clean environments and meets
   the artifact-identity rule;
5. all metric gates are reported whether they pass or fail;
6. no production, real-world, regulatory-effectiveness, or validated-risk claim
   appears in code, documentation, logs, or artifacts; and
7. `git diff --check`, package build/install, and architecture checks pass.

A passing engineering review confirms protocol conformance, not AML efficacy.
Only a prespecified confirmatory result meeting every minimum gate may be called
“synthetic feasibility demonstrated.” Any broader claim requires a separately
admitted dataset and a new approved protocol.
