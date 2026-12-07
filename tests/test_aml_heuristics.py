import pytest

from evoaml.benchmarks import run_benchmark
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


def test_benchmark_detection_does_not_use_truth_to_select_temporal_entities(monkeypatch):
    from evoaml.benchmarks import evaluation

    observed_entities = []
    original = evaluation.TemporalAnalyzer.analyze_transactions

    def record_call(analyzer, transactions, entity_id, freq="D"):
        observed_entities.append(entity_id)
        return original(analyzer, transactions, entity_id, freq=freq)

    monkeypatch.setattr(
        evaluation.TemporalAnalyzer, "analyze_transactions", record_call
    )
    _, _, truth = evaluation.run_benchmark(seed=20261205)

    transactions, _ = evaluation.generate_synthetic_aml_benchmark(seed=20261205)
    tracker = GraphTracker()
    graph = tracker.ingest_transaction_graph(transactions)
    assert observed_entities == sorted(graph.nodes(), key=str)
    assert set(observed_entities) != {
        entity
        for entity, typology in truth.items()
        if typology == evaluation.TYPOLOGY_ACCELERATION
    }


@pytest.mark.parametrize("node_count", [20, 2000])
def test_relative_graph_thresholds_detect_hub_across_graph_scales(node_count):
    transactions = [
        {"sender": "hub", "receiver": f"node-{index}", "amount": 100}
        for index in range(node_count - 1)
    ]
    results = _detect(transactions, min_amount=50000)
    assert "hub" in results
    ordinary_detected = set(results) - {"hub"}
    assert len(ordinary_detected) / (node_count - 1) <= 0.05
    thresholds = results["hub"]["evidence"]["relative_thresholds"]
    assert thresholds["quantile"] == 0.9
    assert thresholds["comparison"] == "strictly_greater_than"


def test_cycle_search_reports_complete_and_truncated_runs():
    transactions = [
        {"sender": "A", "receiver": "B", "amount": 1000},
        {"sender": "B", "receiver": "C", "amount": 1000},
        {"sender": "C", "receiver": "A", "amount": 1000},
    ]
    tracker = GraphTracker()
    tracker.ingest_transaction_graph(transactions)

    complete = tracker.detect_anomalous_subgraphs(
        min_amount=50000, max_cycle_expansions=100
    )
    assert tracker.get_statistics()["cycle_search"] == {
        "expansions": 9,
        "budget": 100,
        "truncated": False,
        "complete": True,
    }
    assert complete[0]["evidence"]["cycle_search"]["complete"] is True

    tracker.detect_anomalous_subgraphs(
        min_amount=50000, max_cycle_expansions=1
    )
    assert tracker.get_statistics()["cycle_search"] == {
        "expansions": 1,
        "budget": 1,
        "truncated": True,
        "complete": False,
    }


@pytest.mark.parametrize("budget", [0, -1, True, 1.5])
def test_cycle_search_rejects_invalid_budget(budget):
    tracker = GraphTracker()
    tracker.ingest_transaction_graph([
        {"sender": "A", "receiver": "B", "amount": 1000},
    ])
    with pytest.raises(ValueError, match="positive integer"):
        tracker.detect_anomalous_subgraphs(max_cycle_expansions=budget)
