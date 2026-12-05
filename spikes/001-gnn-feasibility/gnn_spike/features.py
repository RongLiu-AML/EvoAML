from datetime import datetime
import math

import numpy as np


OBSERVATION_KEYS = {
    "scenario_id", "generator_version", "seed", "scenario_family",
    "window_start", "window_end", "currency", "nodes", "edges",
}
NODE_KEYS = {"entity_id", "sector", "entity_type"}
EDGE_KEYS = {
    "transaction_id", "sender_id", "receiver_id", "amount", "currency",
    "timestamp", "channel",
}


def _require_exact_keys(value, allowed, level):
    if not isinstance(value, dict) or set(value) != allowed:
        unexpected = sorted(set(value) - allowed) if isinstance(value, dict) else []
        missing = sorted(allowed - set(value)) if isinstance(value, dict) else sorted(allowed)
        raise ValueError(f"{level} schema mismatch; unexpected={unexpected}, missing={missing}")


def _parse_utc(value, field):
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a UTC timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset().total_seconds() != 0:
        raise ValueError(f"{field} must be a UTC timestamp")
    return parsed


def validate_observation(observation, config):
    _require_exact_keys(observation, OBSERVATION_KEYS, "observation")
    nodes, edges = observation.get("nodes"), observation.get("edges")
    if not nodes or not edges:
        raise ValueError("scenario graph must contain nodes and edges")
    start = _parse_utc(observation.get("window_start"), "window_start")
    end = _parse_utc(observation.get("window_end"), "window_end")
    if start >= end:
        raise ValueError("observation window is invalid")
    node_ids = []
    for node in nodes:
        _require_exact_keys(node, NODE_KEYS, "node")
        entity_id = node.get("entity_id")
        if not isinstance(entity_id, str) or not entity_id:
            raise ValueError("entity_id must be non-empty")
        if node.get("entity_type") != "ENTITY":
            raise ValueError("entity_type must be ENTITY")
        if node.get("sector") not in config["sectors"] + ["UNKNOWN"]:
            raise ValueError("sector is outside the frozen vocabulary")
        node_ids.append(entity_id)
    if len(node_ids) != len(set(node_ids)):
        raise ValueError("duplicate entity identity")
    node_set = set(node_ids)
    transaction_ids = []
    for edge in edges:
        _require_exact_keys(edge, EDGE_KEYS, "edge")
        transaction_ids.append(edge.get("transaction_id"))
        sender, receiver = edge.get("sender_id"), edge.get("receiver_id")
        if sender not in node_set or receiver not in node_set:
            raise ValueError("transaction references an unresolved entity")
        if sender == receiver:
            raise ValueError("self-transactions are prohibited")
        amount = edge.get("amount")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount < 0:
            raise ValueError("transaction amount is invalid")
        timestamp = _parse_utc(edge.get("timestamp"), "timestamp")
        if not start <= timestamp <= end:
            raise ValueError("transaction timestamp is outside the observation window")
        if edge.get("currency") != config["currency"]:
            raise ValueError("currency differs from the frozen scenario currency")
        if edge.get("channel") not in config["channels"]:
            raise ValueError("channel is outside the frozen vocabulary")
    if any(not isinstance(tx_id, str) or not tx_id for tx_id in transaction_ids):
        raise ValueError("transaction_id must be non-empty")
    if len(transaction_ids) != len(set(transaction_ids)):
        raise ValueError("duplicate transaction identity")
    return sorted(node_ids)


def raw_features(observation, generator_config, sector_vocabulary):
    node_ids = validate_observation(observation, generator_config)
    index = {node_id: position for position, node_id in enumerate(node_ids)}
    numeric = np.zeros((len(node_ids), 6), dtype=np.float64)
    adjacency = np.eye(len(node_ids), dtype=np.float64)
    for edge in observation["edges"]:
        sender, receiver = index[edge["sender_id"]], index[edge["receiver_id"]]
        amount = edge["amount"]
        numeric[sender, 0] += amount
        numeric[receiver, 1] += amount
        numeric[sender, 2] += 1
        numeric[receiver, 3] += 1
        numeric[sender, 4] += 1
        numeric[receiver, 5] += 1
        adjacency[sender, receiver] += 1
        adjacency[receiver, sender] += 1
    numeric[:, :2] = np.log1p(numeric[:, :2])
    sectors_by_id = {node["entity_id"]: node["sector"] for node in observation["nodes"]}
    one_hot = np.zeros((len(node_ids), len(sector_vocabulary)), dtype=np.float64)
    unknown = sector_vocabulary.index("UNKNOWN")
    for position, node_id in enumerate(node_ids):
        sector = sectors_by_id[node_id]
        one_hot[position, sector_vocabulary.index(sector) if sector in sector_vocabulary else unknown] = 1
    degrees = adjacency.sum(axis=1)
    normalized_adjacency = adjacency / np.sqrt(np.outer(degrees, degrees))
    return node_ids, numeric, one_hot, normalized_adjacency


def fit_normalizer(raw_matrices):
    combined = np.vstack(raw_matrices)
    mean = combined.mean(axis=0)
    std = combined.std(axis=0)
    std[std == 0] = 1.0
    return mean, std


def transform_features(numeric, one_hot, mean, std):
    # The primary comparison uses only transaction-derived numeric features
    # admitted to both the GNN and frozen baseline. Sector is retained solely
    # as observation metadata for stratified diagnostics.
    return (numeric - mean) / std
