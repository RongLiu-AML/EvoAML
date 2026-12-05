import numpy as np


def _ordered(labels, scores, entity_ids):
    order = sorted(range(len(labels)), key=lambda index: (-float(scores[index]), entity_ids[index]))
    return np.asarray(labels)[order], order


def average_precision(labels, scores, entity_ids):
    labels = np.asarray(labels, dtype=np.int64)
    positives = int(labels.sum())
    if positives == 0 or positives == len(labels):
        raise ValueError("primary metric requires positive and negative entities")
    ordered_labels, _ = _ordered(labels, scores, entity_ids)
    cumulative = np.cumsum(ordered_labels)
    precision = cumulative / np.arange(1, len(labels) + 1)
    return float((precision * ordered_labels).sum() / positives)


def recall_at_positive_count(labels, scores, entity_ids):
    labels = np.asarray(labels, dtype=np.int64)
    positives = int(labels.sum())
    if positives == 0 or positives == len(labels):
        raise ValueError("primary metric requires positive and negative entities")
    ordered_labels, _ = _ordered(labels, scores, entity_ids)
    return float(ordered_labels[:positives].sum() / positives)


def paired_block_bootstrap(differences, families, config):
    if set(differences) != set(families):
        raise ValueError("paired bootstrap units are incomplete")
    strata = {}
    for scenario_id, family in families.items():
        strata.setdefault(family, []).append(scenario_id)
    rng = np.random.Generator(np.random.PCG64(config["seed"]))
    estimates = np.empty(config["replicates"], dtype=np.float64)
    for replicate in range(config["replicates"]):
        sampled = []
        for family in sorted(strata):
            ids = sorted(strata[family])
            sampled.extend(differences[ids[int(index)]] for index in rng.integers(0, len(ids), len(ids)))
        estimates[replicate] = np.mean(sampled)
    low, high = np.percentile(estimates, config["interval_percentiles"])
    return {"mean": float(np.mean(list(differences.values()))), "ci_low": float(low), "ci_high": float(high)}
