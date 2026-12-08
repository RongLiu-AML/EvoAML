import math

import pytest

from evoaml.core_engine.graph_tracker import GraphTracker
from evoaml.core_engine.risk_fusion import fuse_risk_score
from evoaml.core_engine.temporal_pattern import TemporalAnalyzer


def test_graph_tracker_builds_and_scores_a_valid_graph():
    transactions = [
        {"sender": "hub", "receiver": f"node-{index}", "amount": 100 + index}
        for index in range(7)
    ]
    tracker = GraphTracker()
    graph = tracker.ingest_transaction_graph(transactions)
    anomalies = tracker.detect_anomalous_subgraphs(min_amount=50)
    assert graph.number_of_edges() == 7
    assert any(item["entity_id"] == "hub" for item in anomalies)


def test_temporal_short_sequence_is_not_actionable():
    result = TemporalAnalyzer(window_size=5).analyze_behavior_evolution("A", [1, 2])
    assert result["evolution_detected"] is False
    assert result["mutation_type"] == "Insufficient Data"
    assert result["actionable"] is False


def test_temporal_empty_sequence_returns_a_safe_error():
    assert TemporalAnalyzer().analyze_behavior_evolution("A", []) == {
        "error": "No historical data provided"
    }


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_temporal_rejects_non_finite_history(value):
    with pytest.raises(ValueError, match="finite numbers"):
        TemporalAnalyzer().analyze_behavior_evolution("A", [1, value])


def test_amount_threshold_and_mode_change_detection_results():
    transactions = [
        {"sender": "A", "receiver": "B", "amount": 9000, "sector": "Energy"},
        {"sender": "C", "receiver": "D", "amount": 100, "sector": "Retail"},
    ]
    tracker = GraphTracker()
    tracker.ingest_transaction_graph(transactions)

    high_threshold = tracker.detect_anomalous_subgraphs(min_amount=10000, mode="standard")
    low_threshold = tracker.detect_anomalous_subgraphs(min_amount=5000, mode="standard")
    enhanced = tracker.detect_anomalous_subgraphs(min_amount=10000, mode="enhanced")

    assert high_threshold != low_threshold
    assert high_threshold != enhanced


def test_temporal_series_uses_observed_timestamp_amount_aggregation():
    transactions = [
        {"sender": "A", "receiver": "B", "amount": 10, "timestamp": "2024-01-02T12:00:00Z"},
        {"sender": "C", "receiver": "A", "amount": 5, "timestamp": "2024-01-01T12:00:00Z"},
        {"sender": "A", "receiver": "D", "amount": 7, "timestamp": "2024-01-02T18:00:00Z"},
    ]
    analyzer = TemporalAnalyzer(window_size=2)

    assert analyzer.build_entity_series(transactions, "A") == [5.0, 17.0]
    result = analyzer.analyze_transactions(transactions, "A")
    assert result["mean"] == 11.0


def test_temporal_missing_or_short_real_history_is_insufficient():
    analyzer = TemporalAnalyzer(window_size=3)
    transactions = [{"sender": "A", "receiver": "B", "amount": 10}]
    result = analyzer.analyze_transactions(transactions, "A")
    assert result["mutation_type"] == "Insufficient Data"
    assert result["actionable"] is False


def test_temporal_sparse_transactions_do_not_create_synthetic_history():
    analyzer = TemporalAnalyzer(window_size=3)
    transactions = [
        {"sender": "A", "receiver": "B", "amount": 10, "timestamp": "2024-01-01T12:00:00Z"},
        {"sender": "C", "receiver": "A", "amount": 20, "timestamp": "2024-02-01T12:00:00Z"},
    ]

    assert analyzer.build_entity_series(transactions, "A") == [10.0, 20.0]
    result = analyzer.analyze_transactions(transactions, "A")
    assert result["mutation_type"] == "Insufficient Data"
    assert result["actionable"] is False


def test_anomaly_includes_real_sector_metadata():
    tracker = GraphTracker()
    tracker.ingest_transaction_graph([
        {"sender": "A", "receiver": "B", "amount": 9000, "sector": "Energy"},
    ])
    anomalies = tracker.detect_anomalous_subgraphs(min_amount=5000)
    anomaly = next(item for item in anomalies if item["entity_id"] == "A")
    assert anomaly["sector"] == "Energy"
    assert anomaly["sectors"] == ["Energy"]


def test_anomaly_includes_structured_computational_evidence():
    tracker = GraphTracker()
    tracker.ingest_transaction_graph([
        {"sender": "A", "receiver": "B", "amount": 9000, "sector": "Energy"},
    ])
    anomaly = next(
        item
        for item in tracker.detect_anomalous_subgraphs(min_amount=5000)
        if item["entity_id"] == "A"
    )

    assert anomaly["evidence"]["High-Amount Edge"] == {
        "actual_value": 9000.0,
        "threshold": 5000.0,
        "comparison": ">",
        "triggered": True,
    }
    centrality = anomaly["evidence"]["High Centrality"]
    assert centrality["actual_value"] == 1.0
    assert centrality["threshold"] == 1.0
    assert centrality["triggered"] is False
    assert anomaly["evidence"]["relative_thresholds"]["quantile"] == 0.9


def test_risk_fusion_is_deterministic_and_transparent():
    temporal = {
        "evolution_detected": False,
        "mutation_type": "Stable",
        "temporal_confidence": 0.4,
        "actionable": False,
    }
    first = fuse_risk_score(0.8, temporal)
    second = fuse_risk_score(0.8, temporal)
    assert first == second
    assert first[0] == 0.68
    assert first[1]["weights"] == {"graph": 0.7, "temporal": 0.3}
    assert "not a calibrated probability" in first[1]["label"]


@pytest.mark.parametrize("temporal", [
    {},
    {"temporal_confidence": 0.9},
    {"error": "No historical data provided"},
    {
        "evolution_detected": False,
        "mutation_type": "Insufficient Data",
        "temporal_confidence": 0.0,
        "actionable": False,
    },
])
def test_risk_fusion_uses_graph_only_for_unavailable_temporal_results(temporal):
    score, components = fuse_risk_score(0.8, temporal)
    assert score == 0.8
    assert components["weights"] == {"graph": 1.0, "temporal": 0.0}


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_risk_fusion_rejects_non_finite_graph_score(value):
    with pytest.raises(ValueError, match="graph_score must be finite"):
        fuse_risk_score(value, {})


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_risk_fusion_rejects_non_finite_temporal_confidence(value):
    with pytest.raises(ValueError, match="temporal_confidence must be finite"):
        fuse_risk_score(0.8, {"temporal_confidence": value})


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_graph_tracker_rejects_non_finite_min_amount(value):
    tracker = GraphTracker()
    with pytest.raises(ValueError, match="finite non-negative"):
        tracker.detect_anomalous_subgraphs(min_amount=value)
