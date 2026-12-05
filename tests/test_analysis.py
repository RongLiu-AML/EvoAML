import math

import pytest

from evoaml.core_engine.graph_tracker import GraphTracker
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
