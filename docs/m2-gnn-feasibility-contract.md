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
prevalence ranges, motif families, feature distributions, and all development
random seeds before confirmatory evaluation. Test-generation secrets and truth
remain withheld under the preregistration gate below. Any post-result generator
change creates a new protocol version and invalidates the prior confirmatory
result.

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

The full split manifest records every `scenario_id`, generator seed, scenario
family, graph size, label prevalence, and split. Training and validation entries
are checked into the research fixture directory. Before confirmatory approval,
test entries are represented only by a public manifest containing scenario IDs,
declared strata, expected scenario counts, and a cryptographic commitment to the
withheld full entries. It contains no test generator seeds, entity/edge truth,
or recoverable truth-derived values. Scenario families and declared
graph-size/prevalence bands must be represented in every split; exact seeds
remain disjoint.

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

## Preregistration and confirmatory execution gate

M2-B has two auditable stages. An implementation commit may not combine
protocol approval with confirmatory results.

### Stage 1 — preregistration artifact

Before test generator seeds, graphs, or truth are readable by the implementer or
the evaluation process, M2-B must commit and request independent approval for a
machine-readable preregistration artifact. It records SHA-256 hashes of:

- the synthetic generator implementation and generator configuration;
- the public split manifest and commitment to the withheld full test manifest;
- the complete feature schema and deterministic preprocessing implementation;
- the frozen NetworkX wrapper and score/tie transformation;
- the candidate architecture and every hyperparameter, training seed,
  initialization rule, maximum epoch, and early-stopping rule;
- metric, clustering, aggregation, bootstrap, and artifact-serialization
  implementations and configurations; and
- dependency lock/evidence plus the CPU, wall-clock, and memory ceilings.

The preregistration commit also contains all training/validation results used to
select the frozen configuration. An independent reviewer must approve that
specific commit and its hash manifest. Approval identity, review timestamp, and
approved commit SHA are recorded outside the deterministic research artifact.

The full test manifest, test generator seeds, generated test graphs, and test
truth are held by an independent test custodian or CI secret-backed release
step. They must not be stored in the developer checkout, branch, cache, CI
artifact, or logs before approval. The custodian verifies the public commitment
and releases the bundle only to the confirmatory runner after approval.

### Stage 2 — single confirmatory run

After approval, the confirmatory runner verifies every preregistration hash,
materializes the committed test bundle, performs exactly one evaluation, and
publishes all passing and failing gates. The runner must not expose test truth
to model-selection code, accept configuration overrides, or write truth into
logs. Independent review verifies the released bundle against its commitment.

Any inspected, failed, interrupted, or invalid confirmatory run consumes that
test bundle. A new run requires a new protocol version, a new independently
approved preregistration commit, and untouched test scenarios with a new
commitment. Infrastructure failure may not be retried against the same truth,
even when no metric artifact was published.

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

Metrics are computed for every `(scenario, training_seed)` pair for the GNN and
once per scenario for the deterministic baseline. Ties use stable `entity_id`
ordering after score ordering. Undefined scenario-level metrics remain
undefined and are reported with counts; they are never replaced with zero or
silently dropped.

For each metric, first average the GNN values across the five prespecified
training seeds within each scenario. Then subtract that scenario's baseline
value to obtain one paired difference per scenario. The confirmatory point
estimate is the arithmetic mean of those scenario differences. Training seeds
are repeated measurements, not independent samples; `seed × scenario` rows must
never be pooled as independent observations.

Both PR-AUC and recall-at-`k` use the same paired scenario unit and the same
stratified scenario-block bootstrap. The bootstrap samples complete scenarios
with replacement within each frozen `scenario_family`, retains all five seed
results for every sampled scenario, and combines strata using their original
test-scenario counts. It uses exactly `10,000` replicates, NumPy `PCG64` seed
`20261205`, and the two-sided percentile interval at the `2.5` and `97.5`
percentiles. The algorithm, ordering, counts, seed, and interval method are part
of the approved preregistration hash; no alternative interval may be selected
after test release.

The resulting interval is conditional on the five frozen training seeds. It
does not treat them as a random sample of all possible training runs and does
not support a broader model-instability claim. Per-seed values and their
within-scenario range remain visible as diagnostics.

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

The implementation separates deterministic research results from volatile run
provenance.

The byte-stable, normalized research artifact set is:

- `preregistration.json` and `public-split-manifest.json`;
- the released full split-manifest hash, without embedding withheld secrets;
- `metrics.json`, containing ordered per-scenario/per-seed values, scenario
  summaries, paired differences, bootstrap configuration/intervals, all gates,
  and undefined reasons;
- `rankings.json`, containing stable ordered entity/cluster results and the
  required synthetic/human-review disclaimer; and
- `deterministic-hashes.json`, containing SHA-256 values for the normalized
  configuration, manifests, fixtures, tensor semantic hash, metrics, and
  rankings.

These JSON files use canonical key ordering, fixed numeric serialization, UTF-8,
and no timestamps, durations, absolute paths, hostnames, process IDs, or random
temporary names. Before preregistration approval, two clean qualification runs
from the same candidate commit, dependency environment, and CPU contract use a
frozen validation replay bundle and must produce byte-identical copies of every
file in this set. The confirmatory path must reuse the qualified serializer and
execution code unchanged, but it runs exactly once on the released test bundle.

`run-provenance.json` separately records volatile execution evidence, including
experiment timestamp, wall-clock duration, operating-system/CPU identity,
hostname or runner identity, and process/tool diagnostics. It is retained for
audit but is excluded from `deterministic-hashes.json` and byte-identity
comparison. It must reference the deterministic hash-manifest SHA-256 so the
run remains bound to the stable results.

Across these two artifact classes, the implementation must record:

- repository commit, Python version, dependency versions, model configuration,
  generator version, and split-manifest hash in deterministic artifacts, plus
  operating-system/CPU identity and experiment timestamp in volatile
  provenance;
- Python, NumPy, and model-framework seeds for generation, initialization,
  sampling, and training;
- deterministic CPU execution settings and any operation that cannot guarantee
  determinism; and
- SHA-256 hashes for configuration, split manifest, input fixtures, and result
  artifact.

The canonical feasibility run is CPU-only. The preregistration must set the
reviewed wall-clock and memory ceiling before confirmatory execution. Exceeding
either ceiling fails the run rather than silently reducing data, seeds, epochs,
or model size. Framework model files need not be byte-stable, but the ordered
names, shapes, dtypes, and canonical tensor bytes must produce the identical
semantic hash recorded in `deterministic-hashes.json`.

## Fail-closed conditions

The experiment must stop without performance claims when any of these occurs:

- invalid, missing, non-finite, out-of-window, or unresolved graph fields;
- empty graphs, self-transactions, or duplicate transaction/scenario identity;
- a split overlap, duplicate canonical graph across splits, or unrecognized
  split-manifest change;
- a prohibited feature, truth field, post-window value, or test-derived
  preprocessing statistic reaches model input;
- any primary confirmatory scenario has no positive entity or no negative
  entity;
- a required aggregate metric, motif-family stratum, seed, hash, or provenance
  record is missing or undefined;
- nondeterministic metric output beyond exact serialized equality;
- NaN/Inf loss or scores, training divergence, early process termination, or
  resource-ceiling breach;
- test seeds, graphs, or truth are readable before independent approval of the
  preregistration commit, any preregistration hash does not match, or test labels
  are read by model-selection code; or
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
4. two preapproval qualification runs on the frozen validation replay bundle
   meet the artifact-identity rule, while the held-out confirmatory bundle is
   evaluated exactly once after approval;
5. the preregistration commit was approved before the custodian released test
   material, and the result commit is distinct from that approved commit;
6. all metric gates are reported whether they pass or fail;
7. no production, real-world, regulatory-effectiveness, or validated-risk claim
   appears in code, documentation, logs, or artifacts; and
8. `git diff --check`, package build/install, and architecture checks pass.

A passing engineering review confirms protocol conformance, not AML efficacy.
Only a prespecified confirmatory result meeting every minimum gate may be called
“synthetic feasibility demonstrated.” Any broader claim requires a separately
admitted dataset and a new approved protocol.
