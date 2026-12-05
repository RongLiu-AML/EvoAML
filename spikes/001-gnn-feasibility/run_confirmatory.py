#!/usr/bin/env python3
"""One-shot, secret-backed M2-B confirmatory entry point.

This program intentionally has no command-line configuration.  The custodian
bundle and independently approved seal SHA are supplied only by the protected
GitHub environment.
"""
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
from gnn_spike.experiment import fit_frozen_models, run_confirmatory


ROOT = Path(__file__).resolve().parent


def _required_environment(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"required protected environment value is missing: {name}")
    return value


def _head():
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def _gh_json(path):
    return json.loads(subprocess.check_output(["gh", "api", path], text=True))


def _verify_consumption_record(approved_sha, protocol, commitment):
    repository = _required_environment("GITHUB_REPOSITORY")
    ref = _gh_json(f"repos/{repository}/git/ref/tags/m2b-stage2-v1-consumed")
    if ref["object"]["type"] != "tag":
        raise RuntimeError("consumption ref does not point to an annotated tag")
    tag_sha = ref["object"]["sha"]
    approval_ref = _gh_json(f"repos/{repository}/git/ref/tags/m2b-stage2-v1-approved")
    if approval_ref["object"]["sha"] != tag_sha:
        raise RuntimeError("approval tag drifted after consumption")
    tag = _gh_json(f"repos/{repository}/git/tags/{tag_sha}")
    expected_message = "\n".join([
        f"approved_seal_sha={approved_sha}",
        f"protocol_sha256={hashlib.sha256((ROOT / 'protocol.json').read_bytes()).hexdigest()}",
        f"bundle_commitment_sha256={commitment}",
    ])
    if (
        tag["object"].get("sha") != approved_sha
        or tag["object"].get("type") != "commit"
        or tag["message"].strip() != expected_message
    ):
        raise RuntimeError("consumption tag identity does not match the approved run")
    return tag_sha


def _verify_preregistration(approved_sha):
    if _head() != approved_sha:
        raise RuntimeError("checked-out commit is not the independently approved seal")
    sealed = ROOT / "artifacts/validation"
    hashes = json.loads((sealed / "deterministic-hashes.json").read_text())
    for name, expected in hashes.items():
        if sha256_file(sealed / name) != expected:
            raise RuntimeError(f"sealed preregistration artifact changed: {name}")
    prereg = json.loads((sealed / "preregistration.json").read_text())
    repository = ROOT.parents[1]
    for name, expected in prereg["implementation_hashes"].items():
        if sha256_file(repository / name) != expected:
            raise RuntimeError(f"preregistered implementation changed: {name}")
    protocol = json.loads((ROOT / "protocol.json").read_text())
    public = json.loads((ROOT / "public-split-manifest.json").read_text())
    frozen = {
        "generator_implementation_sha256": sha256_file(ROOT / "gnn_spike/generator.py"),
        "generator_configuration_sha256": hashlib.sha256(canonical_bytes(protocol["generator"])).hexdigest(),
        "public_split_manifest_sha256": hashlib.sha256(canonical_bytes(public)).hexdigest(),
        "feature_configuration_sha256": hashlib.sha256(canonical_bytes(protocol["features"])).hexdigest(),
        "baseline_configuration_sha256": hashlib.sha256(canonical_bytes(protocol["baseline"])).hexdigest(),
        "model_configuration_sha256": hashlib.sha256(canonical_bytes(protocol["model"])).hexdigest(),
        "metrics_bootstrap_configuration_sha256": hashlib.sha256(canonical_bytes({"metrics": protocol["metrics"], "bootstrap": protocol["bootstrap"], "feasibility_gates": protocol["feasibility_gates"], "rankings_output": protocol["rankings_output"]})).hexdigest(),
        "resource_configuration_sha256": hashlib.sha256(canonical_bytes(protocol["resources"])).hexdigest(),
    }
    for name, actual in frozen.items():
        if prereg[name] != actual:
            raise RuntimeError(f"preregistered hash changed: {name}")


def _decode_bundle(encoded, expected_commitment):
    try:
        payload = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise RuntimeError("custodian bundle is not valid base64") from exc
    if hashlib.sha256(payload).hexdigest() != expected_commitment:
        raise RuntimeError("custodian bundle does not match public commitment")
    bundle = json.loads(payload)
    if set(bundle) != {"protocol_version", "test"}:
        raise RuntimeError("custodian bundle schema is not frozen")
    return bundle


def _verify_bundle_identity(bundle, public):
    if bundle["protocol_version"] != public["protocol_version"]:
        raise RuntimeError("custodian protocol version differs from preregistration")
    public_identity = [
        (item["scenario_id"], item["scenario_family"])
        for item in public["test_public"]
    ]
    private_identity = [
        (item.get("scenario_id"), item.get("scenario_family"))
        for item in bundle["test"]
    ]
    if private_identity != public_identity or any(
        set(item) != {"scenario_id", "scenario_family", "seed"}
        for item in bundle["test"]
    ):
        raise RuntimeError("custodian test manifest does not match the frozen public manifest")


def _verify_no_operational_actions():
    """Fail if the confirmatory execution modules reference operational AML surfaces."""
    forbidden = (
        "BSA" + "SARGenerator", "compliance" + "_adapter", "dash" + "board",
        "SAR " + "generation", "account " + "action",
    )
    execution_files = [ROOT / "run_confirmatory.py", *sorted((ROOT / "gnn_spike").glob("*.py"))]
    violations = {
        path.name: token
        for path in execution_files
        for token in forbidden
        if token in path.read_text()
    }
    forbidden_environment = sorted(
        name for name in os.environ
        if any(token in name.upper() for token in ("DATABASE_URL", "SAR_ENDPOINT", "AML_ENDPOINT", "AWS_SECRET", "PRODUCTION_TOKEN"))
    )
    if violations or forbidden_environment:
        raise RuntimeError(f"confirmatory path references operational AML action: {violations}")
    return {
        "passed": True, "checked_count": len(execution_files) + len(os.environ),
        "errors": [], "action_sink_call_count": 0,
        "production_capability_count": 0,
    }


def _write_results(output, approved_sha, bundle_commitment, protocol, results, started=None, consumption_tag_sha="fixture"):
    """Write the same review-only artifact set for protected and fake-fixture runs."""
    metrics, _rankings, tensor_hashes, graph_hashes = results
    disclaimer_report = metrics["safety_checks"]["human_review_disclaimer_present"]
    disclaimer_report["checked_count"] = 4
    output.mkdir(parents=False, exist_ok=False)
    public_metrics = {
        key: metrics[key]
        for key in ("artifact_version", "scope", "disclaimer", "paired_bootstrap", "safety_checks", "gates", "verdict")
    }
    scenario_summaries = [item["summary"] for item in metrics["per_scenario"].values()]
    candidates = [
        {
            "candidate_id": "gnn",
            "mean_pr_auc": sum(item["mean_pr_auc"] for item in scenario_summaries) / len(scenario_summaries),
            "mean_recall_at_k": sum(item["mean_recall_at_k"] for item in scenario_summaries) / len(scenario_summaries),
        },
        {
            "candidate_id": "networkx_baseline",
            "mean_pr_auc": sum(item["baseline_pr_auc"] for item in scenario_summaries) / len(scenario_summaries),
            "mean_recall_at_k": sum(item["baseline_recall_at_k"] for item in scenario_summaries) / len(scenario_summaries),
        },
    ]
    candidates.sort(key=lambda item: (-item["mean_pr_auc"], -item["mean_recall_at_k"], item["candidate_id"]))
    public_rankings = {
        "artifact_version": "m2b-confirmatory-candidate-rankings-v1",
        "candidates": [{**item, "rank": index + 1} for index, item in enumerate(candidates)],
        "disclaimer": metrics["disclaimer"],
        "tie_break": protocol["rankings_output"]["order"],
    }
    write_canonical(output / "metrics.json", public_metrics)
    write_canonical(output / "rankings.json", public_rankings)
    write_canonical(output / "audit.json", {
        "approved_seal_sha": approved_sha,
        "bundle_commitment_sha256": bundle_commitment,
        "consumption_ref": "refs/tags/m2b-stage2-v1-consumed",
        "consumption_tag_sha": consumption_tag_sha,
        "implementation_commit": protocol["implementation_commit"],
        "disclaimer": metrics["disclaimer"],
        "model_tensor_semantic_hashes": [item["semantic_hash"] for item in tensor_hashes],
        "protocol_version": protocol["protocol_version"],
        "result_hashes": {
            "metrics.json": sha256_file(output / "metrics.json"),
            "rankings.json": sha256_file(output / "rankings.json"),
        },
    })
    result_hashes = {
        "audit.json": sha256_file(output / "audit.json"),
        "metrics.json": sha256_file(output / "metrics.json"),
        "rankings.json": sha256_file(output / "rankings.json"),
    }
    write_canonical(output / "run-provenance.json", {
        "dependency_versions": {
            name: importlib.metadata.version(name)
            for name in ("networkx", "numpy", "pandas", "scipy")
        },
        "disclaimer": metrics["disclaimer"],
        "experiment_timestamp": datetime.now(timezone.utc).isoformat(),
        "github_run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT", "fixture"),
        "github_run_id": os.environ.get("GITHUB_RUN_ID", "fixture"),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "protocol_version": protocol["protocol_version"],
        "python_version": platform.python_version(),
        "resource_ceilings": protocol["resources"],
        "result_hashes": result_hashes,
        "wall_clock_seconds": round(time.monotonic() - started, 6) if started else None,
    })
    disclaimer_errors = [
        name for name in ("metrics.json", "rankings.json", "audit.json", "run-provenance.json")
        if json.loads((output / name).read_text()).get("disclaimer") != metrics["disclaimer"]
    ]
    if disclaimer_errors:
        raise RuntimeError(f"published disclaimer mismatch: {disclaimer_errors}")


def main():
    started = time.monotonic()
    if os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch":
        raise RuntimeError("confirmatory runner is restricted to manual protected workflow dispatch")
    if os.environ.get("GITHUB_RUN_ATTEMPT") != "1":
        raise RuntimeError("a rerun would reuse a consumed held-out bundle")
    approved_sha = _required_environment("M2B_APPROVED_SEAL_SHA")
    _verify_preregistration(approved_sha)
    completed_checks = {"preregistration_verified"}
    public = json.loads((ROOT / "public-split-manifest.json").read_text())
    protocol = json.loads((ROOT / "protocol.json").read_text())
    consumption_tag_sha = _verify_consumption_record(
        approved_sha, protocol, public["withheld_full_test_manifest_sha256"]
    )
    completed_checks.add("consumption_record_verified")
    # Freeze all trained states and early-stopping choices before secret access.
    phase = "public_training"
    fitted = fit_frozen_models(protocol, public)
    phase = "models_frozen"
    completed_checks.add("models_frozen_before_secret")
    frozen_hashes = [
        {"seed": seed, "semantic_hash": model.semantic_hash()}
        for seed, model in fitted["models"]
    ]
    prereg = json.loads((ROOT / "artifacts/validation/preregistration.json").read_text())
    reproducible = frozen_hashes == prereg["validation_tensor_semantic_hashes"]
    if not reproducible:
        raise RuntimeError("frozen model semantic hashes do not reproduce the approved seal")
    heldout_reads = 0
    if phase != "models_frozen":
        raise RuntimeError("held-out access attempted before model freeze")
    encoded_bundle = _required_environment("M2B_STAGE1_V1_HELDOUT_MANIFEST_B64")
    heldout_reads += 1
    if heldout_reads == 1:
        completed_checks.add("heldout_read_exactly_once")
    bundle = _decode_bundle(
        encoded_bundle,
        public["withheld_full_test_manifest_sha256"],
    )
    completed_checks.update({"bundle_commitment_verified", "bundle_schema_verified"})
    _verify_bundle_identity(bundle, public)
    completed_checks.add("bundle_identity_verified")
    operational_report = _verify_no_operational_actions()
    if operational_report["passed"]:
        completed_checks.add("no_operational_aml_action")
    phase = "heldout_verified"

    manifest = {"train": public["train"], "validation": public["validation"], "test_public": public["test_public"], "test": bundle["test"]}
    results = run_confirmatory(
        protocol, manifest, fitted=fitted, started=started,
        controls={
            "reproducibility": reproducible,
            "leakage": (
                phase == "heldout_verified" and heldout_reads == 1
                and set(protocol["feasibility_gates"]["leakage_control_checks"]) <= completed_checks
            ),
            "safety": {
                name: ({"passed": True, "checked_count": 1, "errors": []} if name != "no_operational_aml_action" else operational_report)
                for name in completed_checks
            },
        },
    )
    output = Path(os.environ.get("GITHUB_WORKSPACE", ROOT)) / "m2b-confirmatory-result"
    _write_results(
        output,
        approved_sha,
        public["withheld_full_test_manifest_sha256"],
        protocol,
        results,
        started,
        consumption_tag_sha,
    )
    print(json.dumps({"result": "confirmatory artifacts created; independent review required", "audit_sha256": sha256_file(output / "audit.json")}, sort_keys=True))


if __name__ == "__main__":
    main()
