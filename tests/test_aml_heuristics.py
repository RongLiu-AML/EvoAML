import pytest

from evoaml.benchmarks import rank_benchmark_transactions, run_benchmark
from evoaml.core_engine.graph_tracker import GraphTracker


def _detect(transactions, **kwargs):
    tracker = GraphTracker()
    tracker.ingest_transaction_graph(transactions)
    return {item["entity_id"]: item for item in tracker.detect_anomalous_subgraphs(**kwargs)}


def test_cross_sector_pass_through_positive_and_negative():
    transactions = [
        {"sender": "source", "receiver": "bridge", "amount": 10000, "sector": "Energy"},
        {"sender": "bridge", "receiver": "sink", "amount": 9500, "sector": "Logistics"},
        {"sender": "normal-in", "receiver": "normal", "amount": 10000, "sector": "Energy"},
        {"sender": "normal", "receiver": "normal-out", "amount": 2000, "sector": "Energy"},
    ]
    results = _detect(transactions, min_amount=50000)
    assert "Cross-Sector Pass-Through" in results["bridge"]["factors"]
    assert results["bridge"]["evidence"]["cross_sector_pass_through"]["pass_through_ratio"] == 0.95
    assert "normal" not in results or "Cross-Sector Pass-Through" not in results["normal"]["factors"]


def test_round_tripping_positive_and_acyclic_negative():
    transactions = [
        {"sender": "A", "receiver": "B", "amount": 1000},
        {"sender": "B", "receiver": "C", "amount": 1000},
        {"sender": "C", "receiver": "A", "amount": 1000},
        {"sender": "X", "receiver": "Y", "amount": 1000},
        {"sender": "Y", "receiver": "Z", "amount": 1000},
    ]
    results = _detect(transactions, min_amount=50000)
    assert "Round-Tripping Cycle" in results["A"]["factors"]
    assert results["A"]["evidence"]["round_tripping"]["length"] == 3
    assert "X" not in results or "Round-Tripping Cycle" not in results["X"]["factors"]


def test_structuring_positive_and_normal_amount_negative():
    transactions = [
        {"sender": "structured", "receiver": f"peer-{index}", "amount": amount,
         "timestamp": f"2024-01-0{index + 1}"}
        for index, amount in enumerate((8100, 9000, 9900))
    ] + [
        {"sender": "normal", "receiver": f"other-{index}", "amount": amount,
         "timestamp": f"2024-01-0{index + 1}"}
        for index, amount in enumerate((1000, 2000, 3000))
    ]
    results = _detect(transactions, min_amount=50000)
    assert "Structuring Near Threshold" in results["structured"]["factors"]
    assert results["structured"]["evidence"]["structuring"]["count"] == 3
    assert "normal" not in results or "Structuring Near Threshold" not in results["normal"]["factors"]


def test_synthetic_benchmark_is_deterministic_and_beats_random_baseline():
    first, _, truth_first = run_benchmark(seed=20261205)
    second, _, truth_second = run_benchmark(seed=20261205)
    assert first == second
    assert truth_first == truth_second
    assert first["recall_at_k"] > first["random_recall_baseline"]
    assert all(value > 0 for value in first["per_typology_recall"].values())


@pytest.mark.parametrize("node_count", [20, 2000])
def test_relative_graph_thresholds_detect_hub_across_graph_scales(node_count):
    transactions = [
        {"sender": "hub", "receiver": f"node-{index}", "amount": 100}
        for index in range(node_count - 1)
    ]
    results = _detect(transactions, min_amount=50000)
    assert "hub" in results
    assert len(results) <= max(1, node_count // 100)
    thresholds = results["hub"]["evidence"]["relative_thresholds"]
    assert thresholds["quantile"] == 0.9


def test_temporal_ranking_does_not_require_ground_truth_labels():
    transactions = [
        {
            "sender": "accelerating",
            "receiver": f"peer-{index}",
            "amount": 100 if index < 20 else 3000,
            "sector": "General",
            "timestamp": f"2024-01-{index + 1:02d}",
        }
        for index in range(30)
    ]
    ranked, _ = rank_benchmark_transactions(transactions)
    entity = next(item for item in ranked if item["entity_id"] == "accelerating")
    assert entity["typology"] == "Recent Transaction Acceleration"


def test_cycle_search_reports_when_budget_truncates_results():
    transactions = [
        {"sender": "A", "receiver": "B", "amount": 100},
        {"sender": "B", "receiver": "C", "amount": 100},
        {"sender": "C", "receiver": "A", "amount": 100},
    ]
    results = _detect(
        transactions, min_amount=50, mode="enhanced", max_cycle_expansions=1
    )
    search = results["A"]["evidence"]["cycle_search"]
    assert search["truncated"] is True
    assert search["complete"] is False
    assert search["expansions"] == search["maximum_expansions"] == 1


def test_cycle_search_exact_budget_can_complete_without_false_truncation():
    transactions = [
        {"sender": "A", "receiver": "B", "amount": 100},
        {"sender": "B", "receiver": "C", "amount": 100},
        {"sender": "C", "receiver": "A", "amount": 100},
    ]
    results = _detect(
        transactions, min_amount=50, mode="enhanced", max_cycle_expansions=9
    )
    search = results["A"]["evidence"]["cycle_search"]
    assert search["expansions"] == search["maximum_expansions"] == 9
    assert search["truncated"] is False
    assert search["complete"] is True


def test_smooth_growth_without_anomaly_is_not_acceleration_hit():
    transactions = [
        {
            "sender": "smooth-growth",
            "receiver": f"peer-{index}",
            "amount": index + 1,
            "sector": "General",
            "timestamp": f"2024-01-{index + 1:02d}",
        }
        for index in range(30)
    ]
    ranked, _ = rank_benchmark_transactions(transactions)
    assert all(item["entity_id"] != "smooth-growth" for item in ranked)
