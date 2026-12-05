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


def secondary_metrics(labels, scores, entity_ids, observation):
    labels = np.asarray(labels, dtype=np.int64)
    positives = int(labels.sum())
    negatives = len(labels) - positives
    if positives == 0 or negatives == 0:
        raise ValueError("secondary metrics require positive and negative entities")
    ordered_labels, order = _ordered(labels, scores, entity_ids)
    k = positives
    precision_at_k = float(ordered_labels[:k].sum() / k)
    discounts = 1.0 / np.log2(np.arange(2, k + 2))
    dcg = float((ordered_labels[:k] * discounts).sum())
    idcg = float(discounts.sum())
    positive_scores = np.asarray(scores)[labels == 1]
    negative_scores = np.asarray(scores)[labels == 0]
    comparisons = (positive_scores[:, None] > negative_scores[None, :]).sum()
    ties = (positive_scores[:, None] == negative_scores[None, :]).sum()
    roc_auc = float((comparisons + 0.5 * ties) / (positives * negatives))

    top_ids = {entity_ids[index] for index in order[:k]}
    neighbors = {entity_id: set() for entity_id in top_ids}
    for edge in observation["edges"]:
        sender, receiver = edge["sender_id"], edge["receiver_id"]
        if sender in top_ids and receiver in top_ids:
            neighbors[sender].add(receiver)
            neighbors[receiver].add(sender)
    components = []
    remaining = set(top_ids)
    while remaining:
        stack = [min(remaining)]
        component = set()
        while stack:
            entity_id = stack.pop()
            if entity_id in component:
                continue
            component.add(entity_id)
            remaining.discard(entity_id)
            stack.extend(sorted(neighbors[entity_id] - component, reverse=True))
        components.append(tuple(sorted(component)))
    selected = min(components, key=lambda component: (-len(component), component))
    truth = {entity_ids[index] for index, label in enumerate(labels) if label == 1}
    return {
        "roc_auc": roc_auc,
        "precision_at_k": precision_at_k,
        "ndcg_at_k": dcg / idcg,
        "recovered_motif_entity_overlap": len(set(selected) & truth) / len(truth),
        "exact_motif_recovery": float(set(selected) == truth),
    }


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
