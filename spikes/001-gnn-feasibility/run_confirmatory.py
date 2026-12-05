#!/usr/bin/env python3
"""Minimal one-shot Stage 2 confirmatory runner with no configuration overrides."""
import base64
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
os.environ["OPENBLAS_CORETYPE"] = "Haswell"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
from pathlib import Path
import platform
import subprocess
import time

from gnn_spike.canonical import canonical_bytes, sha256_file, write_canonical
from gnn_spike.experiment import DISCLAIMER, fit_frozen_models, run_confirmatory


ROOT = Path(__file__).resolve().parent
OUTPUT_FILES = {"metrics.json", "rankings.json", "audit.json", "run-provenance.json"}


def _required(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"required protected value is missing: {name}")
    return value


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _head():
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def verify_preregistration(approved_sha, protocol, public):
    if _head() != approved_sha:
        raise RuntimeError("checked-out commit is not the approved seal")
    sealed = ROOT / "artifacts/validation"
    for name, expected in _load(sealed / "deterministic-hashes.json").items():
        if sha256_file(sealed / name) != expected:
            raise RuntimeError(f"sealed artifact changed: {name}")
    prereg = _load(sealed / "preregistration.json")
    frozen = {
        "generator_configuration_sha256": hashlib.sha256(canonical_bytes(protocol["generator"])).hexdigest(),
        "public_split_manifest_sha256": hashlib.sha256(canonical_bytes(public)).hexdigest(),
        "feature_configuration_sha256": hashlib.sha256(canonical_bytes(protocol["features"])).hexdigest(),
        "baseline_configuration_sha256": hashlib.sha256(canonical_bytes(protocol["baseline"])).hexdigest(),
        "model_configuration_sha256": hashlib.sha256(canonical_bytes(protocol["model"])).hexdigest(),
        "resource_configuration_sha256": hashlib.sha256(canonical_bytes(protocol["resources"])).hexdigest(),
    }
    for key, value in frozen.items():
        if prereg.get(key) != value:
            raise RuntimeError(f"preregistered hash changed: {key}")


def decode_bundle(encoded, commitment, public):
    try:
        payload = base64.b64decode(encoded, validate=True)
        bundle = json.loads(payload)
    except Exception as exc:
        raise RuntimeError("held-out bundle is malformed") from exc
    if hashlib.sha256(payload).hexdigest() != commitment:
        raise RuntimeError("held-out bundle commitment mismatch")
    if set(bundle) != {"protocol_version", "test"}:
        raise RuntimeError("held-out bundle schema mismatch")
    expected = [(item["scenario_id"], item["scenario_family"]) for item in public["test_public"]]
    actual = [(item.get("scenario_id"), item.get("scenario_family")) for item in bundle["test"]]
    if bundle["protocol_version"] != public["protocol_version"] or actual != expected:
        raise RuntimeError("held-out bundle identity mismatch")
    if any(set(item) != {"scenario_id", "scenario_family", "seed"} for item in bundle["test"]):
        raise RuntimeError("held-out bundle item schema mismatch")
    return bundle


def candidate_rankings(metrics, protocol):
    summaries = [item["summary"] for item in metrics["per_scenario"].values()]
    candidates = [
        {"candidate_id": "gnn", "mean_pr_auc": sum(x["mean_pr_auc"] for x in summaries) / len(summaries), "mean_recall_at_k": sum(x["mean_recall_at_k"] for x in summaries) / len(summaries)},
        {"candidate_id": "networkx_baseline", "mean_pr_auc": sum(x["baseline_pr_auc"] for x in summaries) / len(summaries), "mean_recall_at_k": sum(x["baseline_recall_at_k"] for x in summaries) / len(summaries)},
    ]
    candidates.sort(key=lambda x: (-x["mean_pr_auc"], -x["mean_recall_at_k"], x["candidate_id"]))
    return {
        "artifact_version": "m2b-confirmatory-rankings-v1",
        "candidates": [{**item, "rank": index + 1} for index, item in enumerate(candidates)],
        "tie_break": protocol["confirmatory_output"]["ranking_order"],
    }


def write_results(output, metrics, protocol, approved_sha, commitment, started):
    output.mkdir(parents=False, exist_ok=False)
    public_metrics = {key: metrics[key] for key in ("artifact_version", "scope", "paired_bootstrap", "gates", "verdict")}
    write_canonical(output / "metrics.json", public_metrics)
    write_canonical(output / "rankings.json", candidate_rankings(metrics, protocol))
    write_canonical(output / "audit.json", {
        "approved_seal_sha": approved_sha,
        "bundle_commitment_sha256": commitment,
        "consumption_ref": "refs/tags/m2b-stage2-v1-consumed",
        "protocol_sha256": hashlib.sha256((ROOT / "protocol.json").read_bytes()).hexdigest(),
        "result_hashes": {name: sha256_file(output / name) for name in ("metrics.json", "rankings.json")},
    })
    write_canonical(output / "run-provenance.json", {
        "experiment_timestamp": datetime.now(timezone.utc).isoformat(),
        "wall_clock_seconds": round(time.monotonic() - started, 6),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "python_version": platform.python_version(),
        "dependency_versions": {name: importlib.metadata.version(name) for name in ("networkx", "numpy", "pandas", "scipy")},
        "resource_ceilings": protocol["resources"],
        "result_hashes": {name: sha256_file(output / name) for name in ("metrics.json", "rankings.json", "audit.json")},
    })
    if {path.name for path in output.iterdir()} != OUTPUT_FILES:
        raise RuntimeError("confirmatory output does not match the four-file contract")
    forbidden = {"entity_id", "scenario_id", "training_seed", "labels", "predictions", "loss"}
    for path in output.iterdir():
        keys = set()
        stack = [_load(path)]
        while stack:
            value = stack.pop()
            if isinstance(value, dict):
                keys.update(value)
                stack.extend(value.values())
            elif isinstance(value, list):
                stack.extend(value)
        if keys & forbidden:
            raise RuntimeError(f"held-out detail leaked into {path.name}")


def execute(encoded_bundle, approved_sha, output):
    started = time.monotonic()
    protocol = _load(ROOT / "protocol.json")
    public = _load(ROOT / "public-split-manifest.json")
    verify_preregistration(approved_sha, protocol, public)
    fitted = fit_frozen_models(protocol, public)
    bundle = decode_bundle(encoded_bundle, public["withheld_full_test_manifest_sha256"], public)
    manifest = {**public, "test": bundle["test"]}
    metrics, _, _ = run_confirmatory(protocol, manifest, fitted, started=started)
    write_results(output, metrics, protocol, approved_sha, public["withheld_full_test_manifest_sha256"], started)


def main():
    if os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch" or os.environ.get("GITHUB_RUN_ATTEMPT") != "1":
        raise RuntimeError("confirmatory runner requires the first protected manual dispatch")
    execute(
        _required("M2B_STAGE1_V1_HELDOUT_MANIFEST_B64"),
        _required("M2B_APPROVED_SEAL_SHA"),
        Path(os.environ.get("GITHUB_WORKSPACE", ROOT)) / "m2b-confirmatory-result",
    )


if __name__ == "__main__":
    main()
