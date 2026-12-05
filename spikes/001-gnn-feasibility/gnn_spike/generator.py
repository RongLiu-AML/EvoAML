from datetime import datetime, timedelta, timezone
import hashlib

import numpy as np


GENERATOR_VERSION = "m2-synthetic-v1"


def _transaction(tx_id, sender, receiver, amount, timestamp, channel):
    return {
        "transaction_id": tx_id,
        "sender_id": sender,
        "receiver_id": receiver,
        "amount": float(amount),
        "currency": "SYNTH_USD",
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
        "channel": channel,
    }


def generate_scenario(entry, config):
    """Generate public train/validation observations and separate synthetic truth."""
    rng = np.random.Generator(np.random.PCG64(entry["seed"]))
    count = config["node_count"]
    node_ids = [f"entity-{index:03d}" for index in range(count)]
    sectors = config["sectors"]
    nodes = [
        {"entity_id": node_id, "sector": sectors[index % len(sectors)], "entity_type": "ENTITY"}
        for index, node_id in enumerate(node_ids)
    ]
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = start + timedelta(days=config["observation_days"])
    edges = []
    seen_pairs = set()
    for index in range(config["background_edge_count"]):
        sender_index = int(rng.integers(0, count))
        receiver_index = int(rng.integers(0, count - 1))
        if receiver_index >= sender_index:
            receiver_index += 1
        sender, receiver = node_ids[sender_index], node_ids[receiver_index]
        seen_pairs.add((sender, receiver))
        edges.append(_transaction(
            f"background-{index:04d}", sender, receiver,
            rng.lognormal(mean=7.5, sigma=0.9),
            start + timedelta(seconds=int(rng.integers(0, config["observation_days"] * 86400))),
            config["channels"][int(rng.integers(0, len(config["channels"]) - 1))],
        ))

    motif_nodes = list(rng.choice(node_ids, size=4, replace=False))
    family = entry["scenario_family"]
    if family == "cycle":
        pairs = [(motif_nodes[0], motif_nodes[1]), (motif_nodes[1], motif_nodes[2]), (motif_nodes[2], motif_nodes[0])]
        positive_nodes = motif_nodes[:3]
    elif family == "fan_in":
        pairs = [(motif_nodes[index], motif_nodes[3]) for index in range(3)]
        positive_nodes = motif_nodes
    elif family == "fan_out":
        pairs = [(motif_nodes[0], motif_nodes[index]) for index in range(1, 4)]
        positive_nodes = motif_nodes
    elif family == "cross_sector_pass_through":
        pairs = list(zip(motif_nodes[:-1], motif_nodes[1:]))
        positive_nodes = motif_nodes
    else:
        raise ValueError("unrecognized scenario family")

    motif_edge_ids = []
    for index, (sender, receiver) in enumerate(pairs):
        tx_id = f"motif-{index:02d}"
        motif_edge_ids.append(tx_id)
        edges.append(_transaction(
            tx_id, sender, receiver, rng.lognormal(mean=8.0, sigma=0.7),
            start + timedelta(days=20 + index), config["channels"][index % (len(config["channels"]) - 1)],
        ))

    observation = {
        "scenario_id": entry["scenario_id"],
        "generator_version": GENERATOR_VERSION,
        "seed": entry["seed"],
        "scenario_family": family,
        "window_start": start.isoformat().replace("+00:00", "Z"),
        "window_end": end.isoformat().replace("+00:00", "Z"),
        "currency": "SYNTH_USD",
        "nodes": nodes,
        "edges": sorted(edges, key=lambda edge: edge["transaction_id"]),
    }
    truth = {
        "scenario_id": entry["scenario_id"],
        "entity_labels": {node_id: int(node_id in positive_nodes) for node_id in node_ids},
        "motif_edge_ids": sorted(motif_edge_ids),
    }
    return observation, truth


def canonical_graph_hash(observation):
    payload = repr(sorted(observation["nodes"], key=lambda item: item["entity_id"])) + repr(observation["edges"])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
