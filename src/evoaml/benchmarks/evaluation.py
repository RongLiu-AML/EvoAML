"""Structured metrics for labeled synthetic AML benchmark results."""

from collections import Counter

from evoaml.core_engine.graph_tracker import GraphTracker
from evoaml.core_engine.temporal_pattern import TemporalAnalyzer
from .synthetic import TYPOLOGY_ACCELERATION, generate_synthetic_aml_benchmark


def evaluate_ranked_entities(ranked_results, ground_truth, k=None, population_size=None):
    """Compute deterministic ranking metrics and per-typology recall."""
    k = len(ground_truth) if k is None else k
    selected = ranked_results[:k]
    predicted = {item["entity_id"] for item in selected}
    true_entities = set(ground_truth)
    true_positives = len(predicted & true_entities)
    precision = true_positives / k if k else 0.0
    recall = true_positives / len(true_entities) if true_entities else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    totals = Counter(ground_truth.values())
    hits = Counter(ground_truth[entity] for entity in predicted & true_entities)
    population_size = population_size or len(predicted | true_entities)
    return {
        "k": k,
        "precision_at_k": round(precision, 6),
        "recall_at_k": round(recall, 6),
        "f1": round(f1, 6),
        "per_typology_recall": {
            typology: round(hits[typology] / total, 6)
            for typology, total in sorted(totals.items())
        },
        "random_recall_baseline": round(min(k / population_size, 1.0), 6) if population_size else 0.0,
        "synthetic_only": True,
        "disclaimer": "Synthetic benchmark for algorithm comparison only; not evidence of real-world, regulatory, or production effectiveness.",
    }


def rank_benchmark_transactions(transactions):
    """Rank transactions without access to benchmark labels."""
    tracker = GraphTracker()
    tracker.ingest_transaction_graph(transactions)
    ranked = tracker.detect_anomalous_subgraphs(min_amount=10000, mode="standard")
    by_entity = {item["entity_id"]: item for item in ranked}
    temporal = TemporalAnalyzer(window_size=10, zscore_threshold=2.0)
    for entity in tracker.graph.nodes():
        result = temporal.analyze_transactions(transactions, entity)
        if result.get("mutation_type") == "Velocity Acceleration" and result.get("actionable"):
            by_entity[entity] = {
                "entity_id": entity,
                "risk_score": 0.9,
                "typology": TYPOLOGY_ACCELERATION,
                "factors": [TYPOLOGY_ACCELERATION],
                "evidence": {"temporal": result},
            }
    domain_factors = {
        "Cross-Sector Pass-Through", "Round-Tripping Cycle",
        "Structuring Near Threshold", TYPOLOGY_ACCELERATION,
    }
    ranked = [
        item for item in by_entity.values()
        if domain_factors.intersection(item.get("factors", []))
    ]
    ranked.sort(key=lambda item: (-item["risk_score"], item["entity_id"]))
    return ranked, tracker.graph.number_of_nodes()


def run_benchmark(seed=20261205):
    """Generate, detect without labels, then evaluate the synthetic benchmark."""
    transactions, truth = generate_synthetic_aml_benchmark(seed=seed)
    ranked, population_size = rank_benchmark_transactions(transactions)
    report = evaluate_ranked_entities(
        ranked, truth, population_size=population_size
    )
    return report, ranked, truth
