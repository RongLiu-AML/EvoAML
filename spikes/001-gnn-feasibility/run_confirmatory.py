#!/usr/bin/env python3
"""Minimal one-shot Stage 2 confirmatory runner with no configuration overrides."""
import base64
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import math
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


def _gh_json(path):
    return json.loads(subprocess.check_output(["gh", "api", path], text=True))


def verify_consumption(approved_sha, expected_tag_sha):
    repository = _required("GITHUB_REPOSITORY")
    consumed = _gh_json(f"repos/{repository}/git/ref/tags/m2b-stage2-v1-consumed")
    approval = _gh_json(f"repos/{repository}/git/ref/tags/m2b-stage2-v1-approved")
    if consumed["object"] != {"type": "tag", "sha": expected_tag_sha}:
        raise RuntimeError("consumed ref differs from the gate result")
    if approval["object"] != consumed["object"]:
        raise RuntimeError("approval ref drifted after consumption")
    tag = _gh_json(f"repos/{repository}/git/tags/{expected_tag_sha}")
    if tag["object"] != {"type": "commit", "sha": approved_sha}:
        raise RuntimeError("consumed tag does not target the executed seal")
    return expected_tag_sha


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


def _validate_schema(value, schema, path="root"):
    if isinstance(schema, dict):
        if not isinstance(value, dict) or set(value) != set(schema):
            raise RuntimeError(f"output field whitelist mismatch at {path}")
        for key, child in schema.items():
            _validate_schema(value[key], child, f"{path}.{key}")
    elif isinstance(schema, list):
        if not isinstance(value, list):
            raise RuntimeError(f"expected list at {path}")
        for index, item in enumerate(value):
            _validate_schema(item, schema[0], f"{path}[{index}]")
    elif schema == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise RuntimeError(f"undefined or non-finite output at {path}")
    elif not isinstance(value, schema):
        raise RuntimeError(f"invalid output type at {path}")


METRICS_SCHEMA = {
    "artifact_version": str, "scope": str,
    "paired_bootstrap": {
        "pr_auc": {"mean": "number", "ci_low": "number", "ci_high": "number"},
        "recall_at_k": {"mean": "number", "ci_low": "number", "ci_high": "number"},
    },
    "gates": {
        "mean_pr_auc_improvement": bool, "pr_auc_ci_lower": bool,
        "mean_recall_at_k_improvement": bool, "recall_at_k_ci_lower": bool,
        "all_motif_families_defined": bool,
    },
    "verdict": str,
}
RANKINGS_SCHEMA = {
    "artifact_version": str,
    "candidates": [{"candidate_id": str, "mean_pr_auc": "number", "mean_recall_at_k": "number", "rank": "number"}],
    "tie_break": str,
}
AUDIT_SCHEMA = {
    "approved_seal_sha": str, "bundle_commitment_sha256": str,
    "consumption_ref": str, "consumption_tag_sha": str,
    "consumed_target_sha": str, "protocol_sha256": str,
    "result_hashes": {"metrics.json": str, "rankings.json": str},
}
PROVENANCE_SCHEMA = {
    "experiment_timestamp": str, "wall_clock_seconds": "number", "platform": str,
    "processor": str, "python_version": str,
    "dependency_versions": {"networkx": str, "numpy": str, "pandas": str, "scipy": str},
    "resource_ceilings": {"cpu_threads": "number", "wall_clock_seconds": "number", "peak_memory_mib": "number"},
    "result_hashes": {"metrics.json": str, "rankings.json": str, "audit.json": str},
}


def write_results(output, metrics, protocol, approved_sha, commitment, started, consumption_tag_sha):
    output.mkdir(parents=False, exist_ok=False)
    public_metrics = {key: metrics[key] for key in ("artifact_version", "scope", "paired_bootstrap", "gates", "verdict")}
    public_rankings = candidate_rankings(metrics, protocol)
    _validate_schema(public_metrics, METRICS_SCHEMA, "metrics.json")
    _validate_schema(public_rankings, RANKINGS_SCHEMA, "rankings.json")
    write_canonical(output / "metrics.json", public_metrics)
    write_canonical(output / "rankings.json", public_rankings)
    audit = {
        "approved_seal_sha": approved_sha,
        "bundle_commitment_sha256": commitment,
        "consumption_ref": "refs/tags/m2b-stage2-v1-consumed",
        "consumption_tag_sha": consumption_tag_sha,
        "consumed_target_sha": approved_sha,
        "protocol_sha256": hashlib.sha256((ROOT / "protocol.json").read_bytes()).hexdigest(),
        "result_hashes": {name: sha256_file(output / name) for name in ("metrics.json", "rankings.json")},
    }
    _validate_schema(audit, AUDIT_SCHEMA, "audit.json")
    write_canonical(output / "audit.json", audit)
    provenance = {
        "experiment_timestamp": datetime.now(timezone.utc).isoformat(),
        "wall_clock_seconds": round(time.monotonic() - started, 6),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "python_version": platform.python_version(),
        "dependency_versions": {name: importlib.metadata.version(name) for name in ("networkx", "numpy", "pandas", "scipy")},
        "resource_ceilings": protocol["resources"],
        "result_hashes": {name: sha256_file(output / name) for name in ("metrics.json", "rankings.json", "audit.json")},
    }
    _validate_schema(provenance, PROVENANCE_SCHEMA, "run-provenance.json")
    write_canonical(output / "run-provenance.json", provenance)
    if {path.name for path in output.iterdir()} != OUTPUT_FILES:
        raise RuntimeError("confirmatory output does not match the four-file contract")


def execute(encoded_bundle, approved_sha, output, consumption_tag_sha="fixture"):
    started = time.monotonic()
    protocol = _load(ROOT / "protocol.json")
    public = _load(ROOT / "public-split-manifest.json")
    verify_preregistration(approved_sha, protocol, public)
    fitted = fit_frozen_models(protocol, public)
    bundle = decode_bundle(encoded_bundle, public["withheld_full_test_manifest_sha256"], public)
    manifest = {**public, "test": bundle["test"]}
    metrics, _, _ = run_confirmatory(protocol, manifest, fitted, started=started)
    write_results(output, metrics, protocol, approved_sha, public["withheld_full_test_manifest_sha256"], started, consumption_tag_sha)


def main():
    if os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch" or os.environ.get("GITHUB_RUN_ATTEMPT") != "1":
        raise RuntimeError("confirmatory runner requires the first protected manual dispatch")
    approved_sha = _required("M2B_APPROVED_SEAL_SHA")
    consumption_tag_sha = verify_consumption(approved_sha, _required("M2B_CONSUMPTION_TAG_SHA"))
    execute(
        _required("M2B_STAGE1_V1_HELDOUT_MANIFEST_B64"),
        approved_sha,
        Path(os.environ.get("GITHUB_WORKSPACE", ROOT)) / "m2b-confirmatory-result",
        consumption_tag_sha,
    )


if __name__ == "__main__":
    main()
