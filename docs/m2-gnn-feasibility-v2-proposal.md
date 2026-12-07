# M2 GNN Feasibility V2: Diagnostic Findings and Replacement Protocol

Status: proposed successor protocol. This document does not modify, reopen, or
reinterpret the frozen `m2b-stage1-v1` protocol. It was prepared after the
validation-only result at commit `42bb6bf`; therefore neither the old validation
graphs nor the old withheld bundle may be used as confirmatory evidence for V2.

## Decision

Do not run the V1 confirmatory bundle and do not tune V1 in place. V1 is useful
evidence that the execution and sealing machinery works, but its public
validation result does not justify spending a one-use held-out evaluation:

- mean PR-AUC difference: `-0.1123145036`, 95% CI
  `[-0.1915967628, -0.0327749158]`;
- mean Recall@k difference: `-0.1916666667`, 95% CI
  `[-0.30625, -0.0770833333]`.

V2 must be developed as a new experiment, use a new generator version and new
scenario seeds, and receive a new independent preregistration approval.

## Observations and hypotheses to test

The V1 result establishes only that the frozen candidate underperforms the
frozen baseline on the public validation scenarios. The following observations
are confirmed from the implementation or public artifacts; their contribution
to the performance gap is a set of hypotheses that V2 controls and ablations
must test. They are not established root causes and are not evidence that GNNs
in general are inferior to NetworkX.

1. **Direction is discarded by the candidate.** `raw_features` adds every edge
   in both directions to one adjacency matrix. Consequently, fan-in and fan-out
   have the same message-passing topology, despite being distinct target
   families.
2. **Four effective numeric features are presented as six.** In every public
   train and validation graph, `out_degree == out_transaction_count` and
   `in_degree == in_transaction_count`. There are no parallel-edge-specific
   statistics in the candidate input.
3. **Message-passing dilution is a hypothesis.** Each 24-node graph has 64
   random background edges and only three injected motif edges. A node aggregates from 5.95 nodes
   on average, including itself, and the mean normalized self contribution is
   only 0.1729. The direction-ablation and layer-depth diagnostics in V2 must
   determine whether repeated aggregation contributes to the performance gap.
4. **The architecture omits potentially relevant evidence.** It receives no edge
   direction, timestamp, channel, individual amount, parallel-transaction, or
   edge-order representation. A two-layer GCN over aggregated node totals
   does not explicitly represent a directed cycle, directed pass-through chain,
   or ordered flow. V2 must test whether adding those representations helps.
5. **The generator may favor the frozen heuristic.** Motif membership increases
   degree and amount by construction. On the 20 public train/validation graphs,
   positives average 3.32 outgoing and 3.61 incoming edges versus 2.69 and 2.64
   for negatives. `GraphTracker` explicitly rewards degree centrality and
   PageRank. V2's generator audit must test whether these marginals create
   excessive label proxies.
6. **The development set is small and seed sensitivity is observed.** Twelve
   training graphs contain 288 nodes and only 45 positive nodes. Validation has
   eight graphs. Seed-level PR-AUC varies widely, showing that initialization
   variation is material after early stopping; whether more scenarios resolve
   it remains to be tested.
7. **V1 tests only one candidate.** With no feature-only learned control,
   directed model, or graph-structure ablation, the result cannot distinguish
   optimization failure from insufficient features or insufficient graph
   expressivity.

These findings are diagnostic and use public train/validation data only. They
must not be reported as confirmatory performance.

## V2 research question

On independently generated synthetic scenarios, can one frozen, directed,
edge-aware message-passing model rank injected motif entities better than the
unchanged legacy `GraphTracker`, while also outperforming a feature-only
learned control that receives the same non-graph attributes?

The first comparison answers the product feasibility question. The second
tests whether graph message passing, rather than model capacity alone, provides
the improvement.

## Generator V2

Before model development, implement and test `m2-synthetic-v2` with:

- 48 to 96 entities and a declared density band per scenario;
- at least 100 training, 40 validation, and 160 untouched test scenarios,
  equally allocated across cycle, fan-in, fan-out, and cross-sector
  pass-through families;
- an additional background-only diagnostic set excluded from the primary
  paired metrics;
- directed multiedges with overlapping background and motif distributions for
  amount, count, channel, and time;
- motif injection that approximately preserves marginal node degree and amount
  ranks, so no single marginal statistic is a sufficient proxy;
- temporally coherent motif flows and temporally plausible background flows;
- randomized node IDs and motif positions; and
- automated checks for duplicate graphs, split overlap, accidental label
  proxies, family balance, prevalence bands, and metric definability.

Before any candidate is trained, publish a machine-readable generator audit.
It uses these twelve scalar node features: incoming and outgoing
distinct-neighbor degree, incoming and outgoing transaction count, incoming and outgoing total
amount, incoming and outgoing maximum amount, incoming and outgoing mean
amount, incoming and outgoing active-time span. Empty incident sets map to
zero. Amount features use `log1p`; spans are seconds divided by the observation
window length. All computations and missing-value rules are frozen in the
generator-audit implementation hash.

For each scalar feature, two rules rank nodes by ascending and descending raw
feature value. Ties use ascending UTF-8 `entity_id`. Select the direction with
the greater scenario-mean PR-AUC on training scenarios; exact direction ties
select ascending. Freeze that direction, then calculate PR-AUC separately in
each validation scenario. The audit records the unweighted scenario mean
overall and within each motif family. It fails if any feature has overall mean
PR-AUC greater than `0.80` or a family mean greater than `0.85`.

Support overlap is also machine-defined. For each of the twelve scalar features
and each motif family, pool validation node values separately for positive and
negative entities. Construct 20 equal-width bins from the pooled minimum and
maximum, with the maximum included in the final bin. If minimum equals maximum,
the overlap is `1.0`. Otherwise normalize each class histogram to sum to one
and compute the overlap coefficient as `sum(min(p_bin, n_bin))`. For channel,
compute per-node incoming and outgoing channel-frequency vectors and use the
same coefficient over the frozen channel categories. The audit fails if any
scalar-feature/family coefficient or either channel/family coefficient is less
than `0.20`.

The audit additionally reports the unchanged legacy baseline by scenario and
family, but baseline performance is not a generator-admission gate. Any audit
failure is fail-closed: no model selection may proceed, the generator version
must increment, and the commitment retirement procedure below applies.

## Candidate and controls

### Primary candidate

Use one directed edge-aware MPNN with frozen configuration after development:

- separate incoming and outgoing aggregators;
- two message-passing layers, with a three-layer choice allowed only during the
  public development phase;
- edge attributes for `log1p(amount)`, transaction count, relative time within
  the observation window, inter-transaction span, and channel;
- residual connections and normalization to limit oversmoothing;
- a node-score head trained with class-weighted binary cross-entropy;
- train-only normalization and vocabularies; and
- five fixed training seeds on CPU.

The exact width, layer count, optimizer, learning rate, regularization,
early-stopping rule, parameter count, and dependency versions must be selected
on the new training/validation sets and then frozen in machine-readable JSON.

### Required controls

1. The unchanged legacy `GraphTracker` wrapper at base commit
   `e8b243982d0a30b71e147513ca1820988203f7a9`.
2. A feature-only MLP using the candidate's node and incident-edge summaries
   but no adjacency or neighbor messages. It uses the same five fixed training
   seeds as the MPNN; those exact seed integers are frozen in protocol JSON.
3. A direction-ablated version of the primary candidate, reported as a
   diagnostic and never substituted for it after preregistration.

All candidates consume the same raw observation fields. The legacy baseline is
not retrofitted with learned features; that is the actual product baseline the
experiment is intended to beat.

## Development and freeze procedure

1. Create new train/validation/test commitments before candidate development.
   Only train and validation seeds and truth are available to implementers.
2. Run unit, leakage, schema, graph-integrity, determinism, resource, and
   negative-control tests.
3. Use train/validation only for generator qualification, architecture choice,
   and hyperparameter selection. Record every evaluated configuration in an
   append-only development ledger.
4. Require two byte-identical clean validation replays for the selected
   configuration.
5. Freeze implementation, protocol JSON, dependency lock, artifacts, and the
   new withheld-manifest commitment in a new preregistration commit.
6. Obtain independent approval of that exact commit.
7. Consume the new held-out bundle once. Any exposure, partial run, or
   infrastructure failure retires the bundle and requires new untouched test
   scenarios.

The V1 approval tag, commitment, and held-out bundle are not transferable.
Every generator change, including one caused by a failed generator audit,
immediately marks the current test-manifest commitment `RETIRED_UNUSED` in a
checked-in append-only retirement record. Its hidden seeds, generated graphs,
and truth may never be evaluated under a later version. The custodian must
generate entirely new test scenarios from new seeds, publish a new commitment,
and attest that no canonical graph hash is shared with any retired bundle.
Development resumes only after the new generator version, public train and
validation manifests, audit implementation, retirement record, and replacement
test commitment have been independently reviewed. A commitment cannot be
edited or silently replaced in place.

## Metrics and gates

The scenario is the independent unit. PR-AUC is entity average precision.
`Recall@k` uses `k` equal to the number of true positive entities in that
scenario. Every ranking orders by descending score and then ascending UTF-8
`entity_id`; this tie rule applies to the MPNN, MLP, legacy baseline, and all
audit rules. A primary scenario with no positive or no negative entity fails
closed.

For both MPNN and MLP, train exactly one model for each of the same five frozen
training seeds. For each scenario and metric, average the five scores within
candidate before comparison. The legacy baseline has one deterministic score
per scenario. Form three paired per-scenario differences: MPNN minus legacy,
MPNN minus MLP, and MLP minus legacy. Do not treat training seeds or nodes as
independent observations.

For each comparison and metric, compute the unweighted mean of its paired
scenario differences. Compute a two-sided 95% percentile interval with 10,000
family-stratified scenario-block bootstrap replicates using NumPy PCG64 seed
`20261205`: within every motif family, sample that family's scenarios with
replacement at its original count, concatenate the four sampled strata, and
take the unweighted mean across sampled scenarios. The same replicate index
and sampled scenario blocks are used for all three candidates and both primary
metrics. Report percentiles 2.5 and 97.5. No seed-level or node-level
resampling, cluster substitution, or post-result change to this procedure is
permitted.

Primary gates, all mandatory:

- mean PR-AUC improvement over legacy baseline at least `0.05`;
- PR-AUC difference 95% CI lower bound strictly greater than `0`;
- mean Recall@k difference versus legacy baseline at least `0`;
- Recall@k difference 95% CI lower bound at least `-0.02`;
- mean MPNN-minus-MLP PR-AUC difference strictly greater than `0`, with its
  paired 95% CI lower bound strictly greater than `0`; and
- no motif family has mean PR-AUC difference versus the legacy baseline below
  `-0.02`.

Secondary, non-gating metrics are ROC-AUC, Precision@k, NDCG@k, exact motif
recovery, false positives on background-only graphs, runtime, peak memory, and
parameter count. Report every scenario and family, including failures; do not
replace the global decision with a favorable subgroup.

## Interpretation

Passing V2 demonstrates only synthetic feasibility of the frozen candidate on
the frozen generator. It does not validate real AML effectiveness, calibrated
risk, regulatory compliance, fairness, production deployment, or automated
SAR decisions. Failing any primary, reproducibility, leakage, security, or
resource gate yields `NOT_DEMONSTRATED` without post-hoc threshold changes.
