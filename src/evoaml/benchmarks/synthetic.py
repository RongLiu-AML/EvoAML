"""Labeled synthetic AML-like scenarios for deterministic regression tests."""

from datetime import datetime, timedelta
import random


TYPOLOGY_CROSS_SECTOR = "Cross-Sector Pass-Through"
TYPOLOGY_CYCLE = "Round-Tripping Cycle"
TYPOLOGY_STRUCTURING = "Structuring Near Threshold"
TYPOLOGY_ACCELERATION = "Recent Transaction Acceleration"


def generate_synthetic_aml_benchmark(
    seed=20261205,
    background_entities=60,
    background_transactions=120,
    pattern_counts=None,
):
    """Return deterministic transactions and entity-to-typology ground truth."""
    counts = {"cross_sector": 2, "cycle": 2, "structuring": 2, "acceleration": 2}
    if pattern_counts:
        counts.update(pattern_counts)
    rng = random.Random(seed)
    base = datetime(2024, 1, 1)
    entities = [f"normal-{index:03d}" for index in range(background_entities)]
    transactions = []
    truth = {}

    # Acyclic low-value background limits accidental cycles and threshold hits.
    for index in range(background_transactions):
        sender_index = rng.randrange(max(background_entities - 1, 1))
        receiver_index = rng.randrange(sender_index + 1, background_entities)
        transactions.append({
            "sender": entities[sender_index],
            "receiver": entities[receiver_index],
            "amount": rng.randint(100, 7000),
            "sector": "General",
            "timestamp": (base + timedelta(days=index % 45)).isoformat(),
        })

    for index in range(counts["cross_sector"]):
        target = f"aml-cross-{index}"
        incoming, outgoing = 20000 + index * 100, 19500 + index * 100
        transactions.extend([
            {"sender": f"cross-source-{index}", "receiver": target, "amount": incoming,
             "sector": "Energy", "timestamp": (base + timedelta(days=50)).isoformat()},
            {"sender": target, "receiver": f"cross-sink-{index}", "amount": outgoing,
             "sector": "Logistics", "timestamp": (base + timedelta(days=51)).isoformat()},
        ])
        truth[target] = TYPOLOGY_CROSS_SECTOR

    for index in range(counts["cycle"]):
        nodes = [f"aml-cycle-{index}-{suffix}" for suffix in "abc"]
        for offset, (sender, receiver) in enumerate(zip(nodes, nodes[1:] + nodes[:1])):
            transactions.append({
                "sender": sender, "receiver": receiver, "amount": 15000,
                "sector": "Finance", "timestamp": (base + timedelta(days=55 + offset)).isoformat(),
            })
        for node in nodes:
            truth[node] = TYPOLOGY_CYCLE

    for index in range(counts["structuring"]):
        target = f"aml-structuring-{index}"
        for offset, amount in enumerate((9100, 9300, 9700, 9800)):
            transactions.append({
                "sender": target, "receiver": f"structuring-peer-{index}-{offset}",
                "amount": amount, "sector": "Retail",
                "timestamp": (base + timedelta(days=60 + offset)).isoformat(),
            })
        truth[target] = TYPOLOGY_STRUCTURING

    for index in range(counts["acceleration"]):
        target = f"aml-acceleration-{index}"
        for offset in range(30):
            transactions.append({
                "sender": target, "receiver": f"acceleration-peer-{index}-{offset}",
                "amount": 100 if offset < 20 else 3000,
                "sector": "Manufacturing",
                "timestamp": (base + timedelta(days=70 + offset)).isoformat(),
            })
        truth[target] = TYPOLOGY_ACCELERATION

    return transactions, truth
