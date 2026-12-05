import contextlib
import io
import time

import networkx
import numpy as np

from evoaml.core_engine.graph_tracker import GraphTracker

from .features import fit_normalizer, raw_features, transform_features, validate_observation
from .generator import canonical_graph_hash, generate_scenario
from .metrics import average_precision, paired_block_bootstrap, recall_at_positive_count
from .model import MinimalGCN


DISCLAIMER = "synthetic feasibility only — authorized human review required"


def _evidence_report(checked_count, errors=None):
    errors = list(errors or [])
    return {"passed": checked_count > 0 and not errors, "checked_count": checked_count, "errors": errors}


def graph_validation_report(observations, config):
    errors = []
    node_count = edge_count = 0
    for index, observation in enumerate(observations):
        try:
            validate_observation(observation, config)
            node_count += len(observation["nodes"])
            edge_count += len(observation["edges"])
        except Exception as exc:
            errors.append(f"graph[{index}]: {type(exc).__name__}: {exc}")
    report = _evidence_report(len(observations), errors)
    report.update({"node_count": node_count, "edge_count": edge_count})
    return report


def uniqueness_report(graph_hashes, expected_count):
    errors = [] if len(graph_hashes) == expected_count else ["canonical graph duplicate or split overlap detected"]
    report = _evidence_report(expected_count, errors)
    report["unique_graph_count"] = len(graph_hashes)
    return report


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
    """Fit and select models using only the public train/validation splits."""
    validate_split_manifest(manifest)
    generated = {"train": [], "validation": []}
    graph_hashes = {}
    for split in generated:
        for entry in manifest[split]:
            observation, truth = generate_scenario(entry, protocol["generator"])
            graph_hash = canonical_graph_hash(observation)
            if graph_hash in graph_hashes:
                raise ValueError("duplicate canonical graph across splits")
            graph_hashes[graph_hash] = entry["scenario_id"]
            generated[split].append((entry, observation, truth))

    vocabulary = protocol["features"]["sector_vocabulary"]
    raw = {"train": [], "validation": []}
    training_numeric = []
    for split, scenarios in generated.items():
        for entry, observation, truth in scenarios:
            node_ids, numeric, one_hot, adjacency = raw_features(
                observation, protocol["generator"], vocabulary
            )
            labels = np.asarray(
                [truth["entity_labels"][node_id] for node_id in node_ids],
                dtype=np.float64,
            )
            raw[split].append(
                (entry, observation, node_ids, numeric, one_hot, adjacency, labels)
            )
            if split == "train":
                training_numeric.append(numeric)
    mean, std = fit_normalizer(training_numeric)
    samples = {"train": [], "validation": []}
    for split in raw:
        for entry, observation, node_ids, numeric, one_hot, adjacency, labels in raw[split]:
            samples[split].append({
                "entry": entry,
                "observation": observation,
                "entity_ids": node_ids,
                "features": transform_features(numeric, one_hot, mean, std),
                "adjacency": adjacency,
                "labels": labels,
            })

    frozen = []
    training_losses = []
    model_config = protocol["model"]
    for seed in model_config["training_seeds"]:
        model = MinimalGCN(samples["train"][0]["features"].shape[1], model_config, seed)
        best_score, best_state, stale = -1.0, model.state(), 0
        for _epoch in range(model_config["maximum_epochs"]):
            training_losses.append(model.train_epoch(samples["train"]))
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
        frozen.append((seed, model))
    return {
        "models": frozen,
        "mean": mean,
        "std": std,
        "validation_samples": samples["validation"],
        "graph_hashes": graph_hashes,
        "selection_split": "validation",
        "training_losses": training_losses,
        "safety_evidence": {
            "graph_input_validation_verified": graph_validation_report(
                [observation for split in generated.values() for _entry, observation, _truth in split], protocol["generator"]
            ),
            "split_and_graph_uniqueness_verified": uniqueness_report(
                graph_hashes, len(manifest["train"]) + len(manifest["validation"])
            ),
        },
    }


def _strict_safety_evidence(required, evidence):
    """Accept only exact, structured, successful runtime reports."""
    normalized = {}
    for name in required:
        report = evidence.get(name)
        valid = (
            isinstance(report, dict) and report.get("passed") is True
            and isinstance(report.get("checked_count"), int) and report["checked_count"] > 0
            and report.get("errors") == []
        )
        normalized[name] = report if valid else {
            "passed": False, "checked_count": 0,
            "errors": ["missing or invalid evidence report"],
        }
    return normalized, set(evidence) == set(required) and all(report["passed"] for report in normalized.values())


def _confirmatory_verdict(gates):
    return "DEMONSTRATED" if gates and all(gates.values()) else "NOT_DEMONSTRATED"


def run_experiment(protocol, manifest, evaluation_split="validation", fitted=None, started=None, controls=None):
    started = started if started is not None else time.monotonic()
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
            node_ids, numeric, one_hot, adjacency = raw_features(observation, protocol["generator"], vocabulary)
            labels = np.asarray([truth["entity_labels"][node_id] for node_id in node_ids], dtype=np.float64)
            evaluation_samples.append({
                "entry": entry,
                "observation": observation,
                "entity_ids": node_ids,
                "features": transform_features(
                    numeric, one_hot, fitted["mean"], fitted["std"]
                ),
                "adjacency": adjacency,
                "labels": labels,
            })

    baseline = {}
    for sample in evaluation_samples:
        baseline[sample["entry"]["scenario_id"]] = _baseline_scores(
            sample["observation"], protocol["baseline"]["minimum_score"], protocol["baseline"]["parameters"]["min_amount"]
        )

    per_scenario = {sample["entry"]["scenario_id"]: {"seeds": []} for sample in evaluation_samples}
    rankings = []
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
            order = sorted(range(len(scores)), key=lambda index: (-float(scores[index]), sample["entity_ids"][index]))
            rankings.append({
                "scenario_id": scenario_id,
                "training_seed": seed,
                "ranked_entities": [
                    {"entity_id": sample["entity_ids"][index], "score": float(scores[index]), "rank": rank + 1}
                    for rank, index in enumerate(order)
                ],
            })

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
    resource_controls_passed = True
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
        gates = protocol["feasibility_gates"]
        pr_gate = metrics["paired_bootstrap"]["pr_auc"]
        recall_gate = metrics["paired_bootstrap"]["recall_at_k"]
        passed = (
            pr_gate["mean"] >= gates["mean_pr_auc_improvement_minimum"]
            and pr_gate["ci_low"] > gates["pr_auc_ci_lower_strictly_greater_than"]
            and recall_gate["mean"] >= gates["mean_recall_at_k_improvement_minimum"]
            and recall_gate["ci_low"] >= gates["recall_at_k_ci_lower_minimum"]
            and set(families.values()) == set(protocol["generator"]["motif_families"])
        )
        required_safety = set(gates["safety_control_checks"])
        safety_checks = {name: False for name in required_safety}
        safety_checks.update((controls or {}).get("safety", {}))
        safety_checks.update(fitted.get("safety_evidence", {}))
        heldout_graph_report = graph_validation_report(
            [sample["observation"] for sample in evaluation_samples], protocol["generator"]
        )
        public_graph_report = safety_checks["graph_input_validation_verified"]
        safety_checks["graph_input_validation_verified"] = _evidence_report(
            public_graph_report["checked_count"] + heldout_graph_report["checked_count"],
            public_graph_report["errors"] + heldout_graph_report["errors"],
        )
        safety_checks["graph_input_validation_verified"].update({
            "node_count": public_graph_report["node_count"] + heldout_graph_report["node_count"],
            "edge_count": public_graph_report["edge_count"] + heldout_graph_report["edge_count"],
        })
        safety_checks["split_and_graph_uniqueness_verified"] = uniqueness_report(
            graph_hashes, len(manifest["train"]) + len(manifest["validation"]) + len(evaluation_samples)
        )
        all_primary_values = [
            value[key]
            for scenario in per_scenario.values()
            for value in scenario["seeds"]
            for key in ("pr_auc", "recall_at_k", "baseline_pr_auc", "baseline_recall_at_k")
        ]
        aggregate_values = [
            summary[key]
            for summary in (scenario["summary"] for scenario in per_scenario.values())
            for key in ("mean_pr_auc", "mean_recall_at_k", "baseline_pr_auc", "baseline_recall_at_k", "paired_pr_auc_difference", "paired_recall_at_k_difference")
        ]
        bootstrap_values = [
            metrics["paired_bootstrap"][metric][key]
            for metric in ("pr_auc", "recall_at_k")
            for key in ("mean", "ci_low", "ci_high")
        ]
        model_values = [value for _seed, model in fitted["models"] for state in model.state() for value in state.ravel()]
        safety_checks.update({
            "primary_metrics_defined": _evidence_report(len(all_primary_values) + len(aggregate_values) + len(bootstrap_values), [] if (
                len(per_scenario) == len(evaluation_samples)
                and all(len(scenario["seeds"]) == len(fitted["models"]) for scenario in per_scenario.values())
                and bool(all_primary_values) and bool(aggregate_values) and bool(bootstrap_values)
                and all(value is not None for value in all_primary_values + aggregate_values + bootstrap_values)
            ) else ["primary or aggregate metric schema is incomplete or undefined"]),
            "finite_training_and_outputs_verified": _evidence_report(
                len(model_values) + len(fitted.get("training_losses", [])) + len(all_primary_values) + len(aggregate_values) + len(bootstrap_values), [] if (
                all(np.isfinite(value) for value in model_values)
                and all(np.isfinite(value) for value in fitted.get("training_losses", []))
                and all(np.isfinite(value) for value in all_primary_values + aggregate_values + bootstrap_values)
                and all(np.isfinite(item["score"]) for ranking in rankings for item in ranking["ranked_entities"])
            ) else ["non-finite model parameter, loss, metric, aggregate, or score"]),
            "resource_ceiling_verified": _evidence_report(2, [] if resource_controls_passed else ["resource ceiling failed"]),
            "human_review_disclaimer_present": _evidence_report(1, [] if metrics["disclaimer"] == DISCLAIMER else ["metrics disclaimer mismatch"]),
        })
        safety_checks, safety_passed = _strict_safety_evidence(required_safety, safety_checks)
        metrics["safety_checks"] = safety_checks
        metrics["gates"] = {
            "mean_pr_auc_improvement": pr_gate["mean"] >= gates["mean_pr_auc_improvement_minimum"],
            "pr_auc_ci_lower": pr_gate["ci_low"] > gates["pr_auc_ci_lower_strictly_greater_than"],
            "mean_recall_at_k_improvement": recall_gate["mean"] >= gates["mean_recall_at_k_improvement_minimum"],
            "recall_at_k_ci_lower": recall_gate["ci_low"] >= gates["recall_at_k_ci_lower_minimum"],
            "all_motif_families_defined": set(families.values()) == set(protocol["generator"]["motif_families"]),
            "reproducibility_controls": gates["require_reproducibility_controls"] and bool((controls or {}).get("reproducibility")),
            "leakage_controls": gates["require_leakage_controls"] and bool((controls or {}).get("leakage")),
            "resource_controls": gates["require_resource_controls"] and resource_controls_passed,
            "safety_controls": gates["require_safety_controls"] and safety_passed,
        }
        passed = passed and all(metrics["gates"].values())
        metrics["verdict"] = _confirmatory_verdict(metrics["gates"])
    return _round(metrics), _round({"artifact_version": f"m2b-{evaluation_split}-rankings-v1", "disclaimer": DISCLAIMER, "rankings": rankings}), tensor_hashes, graph_hashes


def run_validation(protocol, manifest):
    return run_experiment(protocol, manifest, "validation")


def run_confirmatory(protocol, manifest, fitted=None, started=None, controls=None):
    return run_experiment(protocol, manifest, "test", fitted=fitted, started=started, controls=controls)
