import contextlib
import io
import time

import networkx
import numpy as np

from evoaml.core_engine.graph_tracker import GraphTracker

from .features import fit_normalizer, raw_features, transform_features
from .generator import canonical_graph_hash, generate_scenario
from .metrics import average_precision, paired_block_bootstrap, recall_at_positive_count
from .model import MinimalGCN


DISCLAIMER = "synthetic feasibility only — authorized human review required"


def validate_split_manifest(manifest):
    entries = manifest["train"] + manifest["validation"] + manifest["test_public"]
    scenario_ids = [entry["scenario_id"] for entry in entries]
    if len(scenario_ids) != len(set(scenario_ids)):
        raise ValueError("scenario identity overlaps across splits")
    if any("seed" in entry for entry in manifest["test_public"]):
        raise ValueError("held-out test seeds must not be present in Stage 1")


def enforce_resource_limits(started, peak_memory_mib, limits):
    if time.monotonic() - started > limits["wall_clock_seconds"]:
        raise RuntimeError("wall-clock resource ceiling exceeded")
    if peak_memory_mib > limits["peak_memory_mib"]:
        raise RuntimeError("memory resource ceiling exceeded")


def _baseline_scores(observation, minimum, min_amount):
    transactions = [
        {
            "sender": edge["sender_id"],
            "receiver": edge["receiver_id"],
            "amount": edge["amount"],
            "timestamp": edge["timestamp"],
            "sector": next(node["sector"] for node in observation["nodes"] if node["entity_id"] == edge["sender_id"]),
        }
        for edge in observation["edges"]
    ]
    tracker = GraphTracker()
    with contextlib.redirect_stdout(io.StringIO()):
        tracker.ingest_transaction_graph(transactions)
    anomalies = tracker.detect_anomalous_subgraphs(min_amount=min_amount)
    emitted = {item["entity_id"]: item["risk_score"] for item in anomalies}
    return {node["entity_id"]: float(emitted.get(node["entity_id"], minimum)) for node in observation["nodes"]}


def _round(value):
    if isinstance(value, float):
        return round(value, 10)
    if isinstance(value, dict):
        return {key: _round(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_round(item) for item in value]
    return value


def fit_frozen_models(protocol, manifest):
    """Select final model states using train/validation data only."""
    validate_split_manifest(manifest)
    generated = {}
    graph_hashes = {}
    for split in ("train", "validation"):
        generated[split] = []
        for entry in manifest[split]:
            observation, truth = generate_scenario(entry, protocol["generator"])
            graph_hash = canonical_graph_hash(observation)
            if graph_hash in graph_hashes:
                raise ValueError("duplicate canonical graph across splits")
            graph_hashes[graph_hash] = entry["scenario_id"]
            generated[split].append((entry, observation, truth))

    vocabulary = protocol["features"]["sector_vocabulary"]
    raw = {}
    training_numeric = []
    for split, scenarios in generated.items():
        raw[split] = []
        for entry, observation, truth in scenarios:
            node_ids, numeric, one_hot, adjacency = raw_features(observation, protocol["generator"], vocabulary)
            labels = np.asarray([truth["entity_labels"][node_id] for node_id in node_ids], dtype=np.float64)
            raw[split].append((entry, observation, node_ids, numeric, one_hot, adjacency, labels))
            if split == "train":
                training_numeric.append(numeric)
    mean, std = fit_normalizer(training_numeric)

    samples = {}
    for split in raw:
        samples[split] = []
        for entry, observation, node_ids, numeric, one_hot, adjacency, labels in raw[split]:
            samples[split].append({
                "entry": entry,
                "observation": observation,
                "entity_ids": node_ids,
                "features": transform_features(numeric, one_hot, mean, std),
                "adjacency": adjacency,
                "labels": labels,
            })

    models = []
    model_config = protocol["model"]
    for seed in model_config["training_seeds"]:
        model = MinimalGCN(samples["train"][0]["features"].shape[1], model_config, seed)
        best_score, best_state, stale = -1.0, model.state(), 0
        for _epoch in range(model_config["maximum_epochs"]):
            model.train_epoch(samples["train"])
            validation_score = np.mean([
                average_precision(sample["labels"], model.predict(sample), sample["entity_ids"])
                for sample in samples["validation"]
            ])
            if validation_score > best_score + model_config["early_stopping"]["minimum_delta"]:
                best_score, best_state, stale = validation_score, model.state(), 0
            else:
                stale += 1
                if stale >= model_config["early_stopping"]["patience"]:
                    break
        model.restore(best_state)
        models.append((seed, model))
    return {
        "models": models,
        "mean": mean,
        "std": std,
        "validation_samples": samples["validation"],
        "graph_hashes": graph_hashes,
    }


def run_experiment(protocol, manifest, evaluation_split="validation", fitted=None, started=None):
    """Evaluate frozen models; test truth is never available during selection."""
    started = started or time.monotonic()
    validate_split_manifest(manifest)
    if evaluation_split not in {"validation", "test"}:
        raise ValueError("evaluation split must be validation or test")
    fitted = fitted or fit_frozen_models(protocol, manifest)
    graph_hashes = dict(fitted["graph_hashes"])
    if evaluation_split == "validation":
        evaluation_samples = fitted["validation_samples"]
    else:
        evaluation_samples = []
        vocabulary = protocol["features"]["sector_vocabulary"]
        for entry in manifest["test"]:
            observation, truth = generate_scenario(entry, protocol["generator"])
            graph_hash = canonical_graph_hash(observation)
            if graph_hash in graph_hashes:
                raise ValueError("duplicate canonical graph across splits")
            graph_hashes[graph_hash] = entry["scenario_id"]
            node_ids, numeric, one_hot, adjacency = raw_features(
                observation, protocol["generator"], vocabulary
            )
            labels = np.asarray(
                [truth["entity_labels"][node_id] for node_id in node_ids], dtype=np.float64
            )
            evaluation_samples.append({
                "entry": entry,
                "observation": observation,
                "entity_ids": node_ids,
                "features": transform_features(numeric, one_hot, fitted["mean"], fitted["std"]),
                "adjacency": adjacency,
                "labels": labels,
            })

    baseline = {}
    for sample in evaluation_samples:
        baseline[sample["entry"]["scenario_id"]] = _baseline_scores(
            sample["observation"], protocol["baseline"]["minimum_score"],
            protocol["baseline"]["parameters"]["min_amount"],
        )
    per_scenario = {
        sample["entry"]["scenario_id"]: {"seeds": []} for sample in evaluation_samples
    }
    tensor_hashes = []
    for seed, model in fitted["models"]:
        tensor_hashes.append({"seed": seed, "semantic_hash": model.semantic_hash()})
        for sample in evaluation_samples:
            scenario_id = sample["entry"]["scenario_id"]
            scores = model.predict(sample)
            baseline_vector = np.asarray([baseline[scenario_id][entity_id] for entity_id in sample["entity_ids"]])
            values = {
                "seed": seed,
                "pr_auc": average_precision(sample["labels"], scores, sample["entity_ids"]),
                "recall_at_k": recall_at_positive_count(sample["labels"], scores, sample["entity_ids"]),
                "baseline_pr_auc": average_precision(sample["labels"], baseline_vector, sample["entity_ids"]),
                "baseline_recall_at_k": recall_at_positive_count(sample["labels"], baseline_vector, sample["entity_ids"]),
            }
            per_scenario[scenario_id]["seeds"].append(values)

    families = {}
    pr_differences, recall_differences = {}, {}
    for sample in evaluation_samples:
        scenario_id = sample["entry"]["scenario_id"]
        families[scenario_id] = sample["entry"]["scenario_family"]
        seed_values = per_scenario[scenario_id]["seeds"]
        summary = {
            "mean_pr_auc": float(np.mean([value["pr_auc"] for value in seed_values])),
            "mean_recall_at_k": float(np.mean([value["recall_at_k"] for value in seed_values])),
            "baseline_pr_auc": seed_values[0]["baseline_pr_auc"],
            "baseline_recall_at_k": seed_values[0]["baseline_recall_at_k"],
        }
        summary["paired_pr_auc_difference"] = summary["mean_pr_auc"] - summary["baseline_pr_auc"]
        summary["paired_recall_at_k_difference"] = summary["mean_recall_at_k"] - summary["baseline_recall_at_k"]
        per_scenario[scenario_id]["summary"] = summary
        pr_differences[scenario_id] = summary["paired_pr_auc_difference"]
        recall_differences[scenario_id] = summary["paired_recall_at_k_difference"]

    peak_memory_mib = 0.0
    try:
        import resource
        peak_memory_mib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    except ImportError:
        pass
    enforce_resource_limits(started, peak_memory_mib, protocol["resources"])
    metrics = {
        "artifact_version": f"m2b-{evaluation_split}-replay-v1",
        "scope": "train_validation_only" if evaluation_split == "validation" else "single_held_out_confirmatory_run",
        "disclaimer": DISCLAIMER,
        "per_scenario": per_scenario,
        "paired_bootstrap": {
            "pr_auc": paired_block_bootstrap(pr_differences, families, protocol["bootstrap"]),
            "recall_at_k": paired_block_bootstrap(recall_differences, families, protocol["bootstrap"]),
        },
        "verdict": "NOT_DEMONSTRATED_VALIDATION_ONLY",
    }
    if evaluation_split == "test":
        required = protocol["feasibility_gates"]
        pr = metrics["paired_bootstrap"]["pr_auc"]
        recall = metrics["paired_bootstrap"]["recall_at_k"]
        gates = {
            "mean_pr_auc_improvement": pr["mean"] >= required["mean_pr_auc_improvement_minimum"],
            "pr_auc_ci_lower": pr["ci_low"] > required["pr_auc_ci_lower_strictly_greater_than"],
            "mean_recall_at_k_improvement": recall["mean"] >= required["mean_recall_at_k_improvement_minimum"],
            "recall_at_k_ci_lower": recall["ci_low"] >= required["recall_at_k_ci_lower_minimum"],
            "all_motif_families_defined": set(families.values()) == set(protocol["generator"]["motif_families"]),
        }
        if not all(np.isfinite(value) for value in (pr["mean"], pr["ci_low"], recall["mean"], recall["ci_low"])):
            raise RuntimeError("primary confirmatory metric is undefined or non-finite")
        metrics["gates"] = gates
        metrics["verdict"] = "DEMONSTRATED" if all(gates.values()) else "NOT_DEMONSTRATED"
    return _round(metrics), tensor_hashes, graph_hashes


def run_validation(protocol, manifest):
    metrics, tensor_hashes, graph_hashes = run_experiment(protocol, manifest)
    return metrics, {"artifact_version": "m2b-validation-rankings-v1", "disclaimer": DISCLAIMER, "rankings": []}, tensor_hashes, graph_hashes


def run_confirmatory(protocol, manifest, fitted, started=None):
    return run_experiment(protocol, manifest, "test", fitted=fitted, started=started)
