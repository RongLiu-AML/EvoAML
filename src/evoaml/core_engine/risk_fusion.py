"""Transparent deterministic fusion for heuristic prioritization scores."""

import math
from numbers import Real


_REQUIRED_TEMPORAL_FIELDS = {
    "evolution_detected",
    "mutation_type",
    "temporal_confidence",
    "actionable",
}


def _finite_number(value, field):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{field} must be finite")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{field} must be finite")
    return number


def fuse_risk_score(graph_score, temporal_result):
    """Return a heuristic score and the exact components used to produce it.

    The result is an investigation-priority heuristic, not a calibrated
    probability or a filing threshold.
    """
    graph = _finite_number(graph_score, "graph_score")
    graph = min(max(graph, 0.0), 1.0)

    temporal_available = (
        isinstance(temporal_result, dict)
        and _REQUIRED_TEMPORAL_FIELDS <= temporal_result.keys()
        and isinstance(temporal_result["mutation_type"], str)
        and bool(temporal_result["mutation_type"])
        and temporal_result["mutation_type"] != "Insufficient Data"
        and "error" not in temporal_result
        and isinstance(temporal_result["evolution_detected"], bool)
        and isinstance(temporal_result["actionable"], bool)
    )
    temporal = 0.0
    if isinstance(temporal_result, dict) and "temporal_confidence" in temporal_result:
        temporal = _finite_number(
            temporal_result["temporal_confidence"], "temporal_confidence"
        )
        temporal = min(max(temporal, 0.0), 1.0)
    weights = {"graph": 0.7, "temporal": 0.3} if temporal_available else {"graph": 1.0, "temporal": 0.0}
    score = round(graph * weights["graph"] + temporal * weights["temporal"], 3)
    return score, {
        "graph_score": graph,
        "temporal_confidence": temporal,
        "weights": weights,
        "label": "heuristic investigation-priority score; not a calibrated probability or filing threshold",
    }
