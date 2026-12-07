"""Transparent deterministic fusion for heuristic prioritization scores."""


def fuse_risk_score(graph_score, temporal_result):
    """Return a heuristic score and the exact components used to produce it.

    The result is an investigation-priority heuristic, not a calibrated
    probability or a filing threshold.
    """
    graph = min(max(float(graph_score), 0.0), 1.0)
    temporal = min(max(float(temporal_result.get("temporal_confidence", 0.0)), 0.0), 1.0)
    temporal_available = temporal_result.get("mutation_type") != "Insufficient Data"
    weights = {"graph": 0.7, "temporal": 0.3} if temporal_available else {"graph": 1.0, "temporal": 0.0}
    score = round(graph * weights["graph"] + temporal * weights["temporal"], 3)
    return score, {
        "graph_score": graph,
        "temporal_confidence": temporal,
        "weights": weights,
        "label": "heuristic investigation-priority score; not a calibrated probability or filing threshold",
    }
