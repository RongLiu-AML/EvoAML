import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest


SPIKE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SPIKE))

import run_confirmatory
from gnn_spike.experiment import fit_frozen_models


@pytest.mark.parametrize("case", [
    "leakage", "leakage_top_truth", "leakage_top_labels",
    "leakage_top_test_seed", "leakage_edge", "split_overlap",
    "malformed_graph", "undefined_metric", "resource",
])
def test_fail_closed_probes(case):
    subprocess.run([sys.executable, str(SPIKE / "failure_probe.py"), case], check=True)


def test_validation_replays_are_byte_stable(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    subprocess.run([sys.executable, str(SPIKE / "run_validation.py"), "--output", str(first)], check=True)
    subprocess.run([sys.executable, str(SPIKE / "run_validation.py"), "--output", str(second)], check=True)
    subprocess.run([sys.executable, str(SPIKE / "compare_replays.py"), str(first), str(second)], check=True)


def _fake_bundle(public):
    bundle = {
        "protocol_version": public["protocol_version"],
        "test": [
            {"scenario_id": item["scenario_id"], "scenario_family": item["scenario_family"], "seed": 900000 + index}
            for index, item in enumerate(public["test_public"])
        ],
    }
    payload = json.dumps(bundle, sort_keys=True, separators=(",", ":")).encode()
    return bundle, payload


def test_model_selection_never_reads_test(monkeypatch):
    protocol = json.loads((SPIKE / "protocol.json").read_text())
    public = json.loads((SPIKE / "public-split-manifest.json").read_text())
    public["test"] = [{"scenario_id": "must-not-be-read", "scenario_family": "cycle", "seed": 1}]
    import gnn_spike.experiment as experiment
    original = experiment.generate_scenario

    def guarded(entry, config):
        assert entry["scenario_id"] != "must-not-be-read"
        return original(entry, config)

    monkeypatch.setattr(experiment, "generate_scenario", guarded)
    assert len(fit_frozen_models(protocol, public)["models"]) == len(protocol["model"]["training_seeds"])


def test_fake_bundle_runs_main_confirmatory_path(tmp_path, monkeypatch):
    protocol = json.loads((SPIKE / "protocol.json").read_text())
    public = json.loads((SPIKE / "public-split-manifest.json").read_text())
    _bundle, payload = _fake_bundle(public)
    public["withheld_full_test_manifest_sha256"] = hashlib.sha256(payload).hexdigest()
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    (fixture / "protocol.json").write_text(json.dumps(protocol))
    (fixture / "public-split-manifest.json").write_text(json.dumps(public))
    monkeypatch.setattr(run_confirmatory, "ROOT", fixture)
    monkeypatch.setattr(run_confirmatory, "verify_preregistration", lambda *_: None)
    output = tmp_path / "result"
    run_confirmatory.execute(base64.b64encode(payload).decode(), "fixture-seal", output)
    assert {path.name for path in output.iterdir()} == run_confirmatory.OUTPUT_FILES
    assert json.loads((output / "metrics.json").read_text())["verdict"] in {"DEMONSTRATED", "NOT_DEMONSTRATED"}


@pytest.mark.parametrize("mutation", ["commitment", "schema", "identity"])
def test_bundle_failures_are_closed(mutation):
    public = json.loads((SPIKE / "public-split-manifest.json").read_text())
    bundle, payload = _fake_bundle(public)
    commitment = hashlib.sha256(payload).hexdigest()
    if mutation == "commitment":
        commitment = "0" * 64
    elif mutation == "schema":
        bundle["unexpected"] = True
        payload = json.dumps(bundle, sort_keys=True, separators=(",", ":")).encode()
        commitment = hashlib.sha256(payload).hexdigest()
    else:
        bundle["test"][0]["scenario_id"] = "wrong"
        payload = json.dumps(bundle, sort_keys=True, separators=(",", ":")).encode()
        commitment = hashlib.sha256(payload).hexdigest()
    with pytest.raises(RuntimeError):
        run_confirmatory.decode_bundle(base64.b64encode(payload).decode(), commitment, public)


def test_workflow_separates_gate_from_secret_job():
    workflow = (SPIKE.parents[1] / ".github/workflows/m2b-confirmatory.yml").read_text()
    gate, confirmatory = workflow.split("  confirmatory:", 1)
    assert "environment:" not in gate and "secrets." not in gate and "actions/checkout" not in gate
    assert "needs: consume-gate" in confirmatory and "environment:" in confirmatory
    assert "refs/tags/m2b-stage2-v1-consumed" in gate
    assert "-f sha=\"$tag_sha\"" in gate
    assert "approved_sha: ${{ steps.consume.outputs.approved_sha }}" in gate
    assert "ref: ${{ needs.consume-gate.outputs.approved_sha }}" in confirmatory
    run_step = confirmatory.split("- name: Run confirmatory evaluation", 1)[1].split("- uses:", 1)[0]
    assert "GH_TOKEN: ${{ github.token }}" in run_step
    assert "secrets.M2B_APPROVED_SEAL_SHA" not in workflow


def test_runner_verifies_consumed_object_and_executed_sha(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    responses = {
        "repos/owner/repo/git/ref/tags/m2b-stage2-v1-consumed": {"object": {"type": "tag", "sha": "tag-sha"}},
        "repos/owner/repo/git/ref/tags/m2b-stage2-v1-approved": {"object": {"type": "tag", "sha": "tag-sha"}},
        "repos/owner/repo/git/tags/tag-sha": {"object": {"type": "commit", "sha": "seal-sha"}},
    }
    monkeypatch.setattr(run_confirmatory, "_gh_json", responses.__getitem__)
    assert run_confirmatory.verify_consumption("seal-sha", "tag-sha") == "tag-sha"
    responses["repos/owner/repo/git/ref/tags/m2b-stage2-v1-consumed"]["object"]["sha"] = "drift"
    with pytest.raises(RuntimeError):
        run_confirmatory.verify_consumption("seal-sha", "tag-sha")


def test_output_whitelist_rejects_unknown_fields_and_non_finite_values():
    valid = {
        "artifact_version": "v1", "scope": "confirmatory",
        "paired_bootstrap": {
            "pr_auc": {"mean": 0.1, "ci_low": 0.0, "ci_high": 0.2},
            "recall_at_k": {"mean": 0.1, "ci_low": 0.0, "ci_high": 0.2},
        },
        "gates": {
            "mean_pr_auc_improvement": True, "pr_auc_ci_lower": True,
            "mean_recall_at_k_improvement": True, "recall_at_k_ci_lower": True,
            "all_motif_families_defined": True,
        },
        "verdict": "DEMONSTRATED",
    }
    run_confirmatory._validate_schema(valid, run_confirmatory.METRICS_SCHEMA)
    leaked = {**valid, "scenario_family": "cycle"}
    with pytest.raises(RuntimeError):
        run_confirmatory._validate_schema(leaked, run_confirmatory.METRICS_SCHEMA)
    invalid = json.loads(json.dumps(valid))
    invalid["paired_bootstrap"]["pr_auc"]["ci_high"] = float("nan")
    with pytest.raises(RuntimeError):
        run_confirmatory._validate_schema(invalid, run_confirmatory.METRICS_SCHEMA)


def test_atomic_consumption_has_one_winner(tmp_path):
    ledger = tmp_path / "ledger.git"
    subprocess.run(["git", "init", "--bare", str(ledger)], check=True, capture_output=True)
    seed = tmp_path / "seed"
    seed.mkdir()
    subprocess.run(["git", "init"], cwd=seed, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "fixture@example.invalid"], cwd=seed, check=True)
    subprocess.run(["git", "config", "user.name", "fixture"], cwd=seed, check=True)
    (seed / "x").write_text("x")
    subprocess.run(["git", "add", "x"], cwd=seed, check=True)
    subprocess.run(["git", "commit", "-m", "fixture"], cwd=seed, check=True, capture_output=True)
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=seed, text=True).strip()
    subprocess.run(["git", "push", str(ledger), f"{sha}:refs/tags/m2b-stage2-v1-approved"], cwd=seed, check=True, capture_output=True)

    def consume():
        return subprocess.run(
            ["git", f"--git-dir={ledger}", "update-ref", "refs/tags/m2b-stage2-v1-consumed", sha, ""],
            capture_output=True,
        ).returncode

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: consume(), range(2)))
    assert results.count(0) == 1
