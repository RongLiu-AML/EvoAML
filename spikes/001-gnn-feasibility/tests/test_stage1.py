import subprocess
import sys
from pathlib import Path
import base64
import hashlib
import json
import os
import threading
import io
import urllib.error

import pytest


SPIKE = Path(__file__).resolve().parents[1]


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


def test_confirmatory_runner_fails_without_protected_environment():
    result = subprocess.run(
        [sys.executable, str(SPIKE / "run_confirmatory.py")],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "restricted to manual protected workflow dispatch" in result.stderr


def test_confirmatory_workflow_has_no_runtime_configuration_inputs():
    workflow = (SPIKE.parents[1] / ".github/workflows/m2b-confirmatory.yml").read_text()
    assert "workflow_dispatch:\n\n" in workflow
    assert "M2B_APPROVED_SEAL_SHA" in workflow
    assert "M2B_STAGE1_V1_HELDOUT_MANIFEST_B64" in workflow
    assert "--require-hashes" in workflow
    assert "m2b-stage2-v1-approved" in workflow
    assert 'test "$GITHUB_SHA" = "$approved_sha"' in workflow
    gate_job = workflow.split("  consume-gate:", 1)[1].split("  confirmatory:", 1)[0]
    confirmatory_job = workflow.split("  confirmatory:", 1)[1]
    assert "environment:" not in gate_job
    assert "M2B_STAGE1_V1_HELDOUT_MANIFEST_B64" not in gate_job
    assert "secrets." not in gate_job
    assert "actions/checkout" not in gate_job
    assert "needs: consume-gate" in confirmatory_job
    assert "environment: m2b-stage1-v1-confirmatory" in confirmatory_job
    assert "M2B_STAGE1_V1_HELDOUT_MANIFEST_B64" in confirmatory_job
    assert "m2b-confirmatory-result/rankings.json" in workflow


def test_confirmatory_runner_freezes_models_before_secret_access():
    source = (SPIKE / "run_confirmatory.py").read_text()
    assert source.index("fitted = fit_frozen_models(protocol, public)") < source.index(
        '_required_environment("M2B_STAGE1_V1_HELDOUT_MANIFEST_B64")'
    )


def test_confirmatory_fake_bundle_commitment_and_schema_fail_closed():
    sys.path.insert(0, str(SPIKE))
    from run_confirmatory import _decode_bundle

    payload = json.dumps({"protocol_version": "fake", "test": []}, sort_keys=True).encode()
    encoded = base64.b64encode(payload).decode()
    with pytest.raises(RuntimeError, match="does not match public commitment"):
        _decode_bundle(encoded, "0" * 64)

    malformed = json.dumps({"protocol_version": "fake", "test": [], "override": {}}, sort_keys=True).encode()
    with pytest.raises(RuntimeError, match="schema is not frozen"):
        _decode_bundle(base64.b64encode(malformed).decode(), hashlib.sha256(malformed).hexdigest())


def test_confirmatory_fake_bundle_identity_fails_closed():
    sys.path.insert(0, str(SPIKE))
    from run_confirmatory import _verify_bundle_identity

    public = json.loads((SPIKE / "public-split-manifest.json").read_text())
    fake = {
        "protocol_version": public["protocol_version"],
        "test": [
            {"scenario_id": item["scenario_id"], "scenario_family": item["scenario_family"], "seed": 900_000 + index}
            for index, item in enumerate(public["test_public"])
        ],
    }
    _verify_bundle_identity(fake, public)
    fake["test"][0]["scenario_id"] = "wrong-identity"
    with pytest.raises(RuntimeError, match="frozen public manifest"):
        _verify_bundle_identity(fake, public)


def test_confirmatory_approved_sha_and_missing_secret_fail_closed(monkeypatch):
    sys.path.insert(0, str(SPIKE))
    import run_confirmatory

    monkeypatch.setattr(run_confirmatory, "_head", lambda: "a" * 40)
    with pytest.raises(RuntimeError, match="independently approved seal"):
        run_confirmatory._verify_preregistration("b" * 40)
    monkeypatch.delenv("M2B_STAGE1_V1_HELDOUT_MANIFEST_B64", raising=False)
    with pytest.raises(RuntimeError, match="required protected environment value"):
        run_confirmatory._required_environment("M2B_STAGE1_V1_HELDOUT_MANIFEST_B64")


def test_atomic_consumption_ref_blocks_rerun_and_second_dispatch():
    workflow = (SPIKE.parents[1] / ".github/workflows/m2b-confirmatory.yml").read_text()
    gate = (SPIKE / "consume_gate.py").read_text()
    assert "GITHUB_RUN_ATTEMPT" in workflow
    assert "refs/tags/m2b-stage2-v1-consumed" in gate
    assert 'method="POST"' in gate
    assert "|| true" not in workflow


def test_atomic_unique_ref_concurrent_first_consumption_has_one_winner(tmp_path):
    """Race the production annotated-tag + unique-ref REST sequence."""
    sys.path.insert(0, str(SPIKE))
    from consume_gate import consume as consume_gate_fn
    barrier = threading.Barrier(2)
    lock = threading.Lock()
    consumed = False
    tag_objects = 0
    outcomes = []

    class Response(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *_args): self.close()

    def opener(request):
        nonlocal consumed, tag_objects
        payload = json.loads(request.data)
        if request.full_url.endswith("/tags"):
            with lock:
                tag_objects += 1
            assert set(payload) == {"tag", "message", "object", "type"}
            return Response(json.dumps({"sha": hashlib.sha256(request.data).hexdigest()}).encode())
        with lock:
            if consumed:
                raise urllib.error.HTTPError(request.full_url, 422, "ref exists", {}, None)
            consumed = True
        return Response(json.dumps({"ref": payload["ref"]}).encode())

    def compete():
        barrier.wait()
        try:
            consume_gate_fn("owner/repo", "fake", "a" * 40, "a" * 40, "b" * 64, "c" * 64, opener)
            outcomes.append("won")
        except urllib.error.HTTPError:
            outcomes.append("closed")

    contenders = [threading.Thread(target=compete) for _ in range(2)]
    for contender in contenders:
        contender.start()
    for contender in contenders:
        contender.join()
    assert sorted(outcomes) == ["closed", "won"]
    assert consumed and tag_objects == 2  # loser leaves only an unreachable orphan object


def test_confirmatory_fake_fixture_dry_run_writes_review_artifacts(tmp_path):
    sys.path.insert(0, str(SPIKE))
    from gnn_spike.experiment import run_confirmatory
    from run_confirmatory import _write_results

    protocol = json.loads((SPIKE / "protocol.json").read_text())
    public = json.loads((SPIKE / "public-split-manifest.json").read_text())
    fake_test = [
        {
            "scenario_id": item["scenario_id"],
            "scenario_family": item["scenario_family"],
            "seed": 900_000 + index,
        }
        for index, item in enumerate(public["test_public"])
    ]
    manifest = {
        "train": public["train"],
        "validation": public["validation"],
        "test_public": public["test_public"],
        "test": fake_test,
    }
    output = tmp_path / "fake-confirmatory-result"
    fake_commitment = hashlib.sha256(b"fake fixture; never custodian material").hexdigest()
    _write_results(
        output,
        "f" * 40,
        fake_commitment,
        protocol,
        run_confirmatory(protocol, manifest),
    )

    metrics = json.loads((output / "metrics.json").read_text())
    audit = json.loads((output / "audit.json").read_text())
    assert metrics["scope"] == "single_held_out_confirmatory_run"
    assert metrics["verdict"] in {"DEMONSTRATED", "NOT_DEMONSTRATED"}
    assert audit["bundle_commitment_sha256"] == fake_commitment
    assert set(audit["result_hashes"]) == {"metrics.json", "rankings.json"}
    rankings = json.loads((output / "rankings.json").read_text())
    assert [item["candidate_id"] for item in rankings["candidates"]] == [
        item["candidate_id"] for item in sorted(
            rankings["candidates"],
            key=lambda item: (-item["mean_pr_auc"], -item["mean_recall_at_k"], item["candidate_id"]),
        )
    ]
    provenance = json.loads((output / "run-provenance.json").read_text())
    assert provenance["result_hashes"]["metrics.json"] == hashlib.sha256(
        (output / "metrics.json").read_bytes()
    ).hexdigest()
    assert provenance["resource_ceilings"] == protocol["resources"]
    assert set(metrics["gates"]) == {
        "mean_pr_auc_improvement", "pr_auc_ci_lower",
        "mean_recall_at_k_improvement", "recall_at_k_ci_lower",
        "all_motif_families_defined",
        "reproducibility_controls", "leakage_controls",
        "resource_controls", "safety_controls",
    }
    assert {path.name for path in output.iterdir()} == {
        "metrics.json", "rankings.json", "audit.json", "run-provenance.json"
    }
    serialized = "".join(
        (output / name).read_text()
        for name in ("metrics.json", "rankings.json", "audit.json", "run-provenance.json")
    )
    for forbidden in ("scenario_id", "entity_id", "labels", "ranked_entities", "per_scenario", "graph_hashes", '"seed"'):
        assert forbidden not in serialized


def test_confirmatory_rerun_fails_before_secret_access(monkeypatch):
    environment = os.environ.copy()
    environment.update({"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_RUN_ATTEMPT": "2"})
    result = subprocess.run(
        [sys.executable, str(SPIKE / "run_confirmatory.py")],
        env=environment,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "rerun would reuse a consumed held-out bundle" in result.stderr


def test_confirmatory_main_fake_path_executes_runner_call(monkeypatch, tmp_path):
    sys.path.insert(0, str(SPIKE))
    import run_confirmatory as runner

    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("M2B_APPROVED_SEAL_SHA", "a" * 40)
    monkeypatch.setenv("M2B_STAGE1_V1_HELDOUT_MANIFEST_B64", "fake")
    monkeypatch.setattr(runner, "_verify_preregistration", lambda _sha: None)
    monkeypatch.setattr(runner, "_verify_consumption_record", lambda *_args: "b" * 40)
    public = json.loads((SPIKE / "public-split-manifest.json").read_text())
    fake_bundle = {"protocol_version": public["protocol_version"], "test": [
        {**item, "seed": 900_000 + index}
        for index, item in enumerate(public["test_public"])
    ]}
    monkeypatch.setattr(runner, "_decode_bundle", lambda *_args: fake_bundle)
    captured = {}
    monkeypatch.setattr(runner, "run_confirmatory", lambda protocol, manifest, fitted, started, controls: (protocol, manifest, fitted, started, controls))
    monkeypatch.setattr(runner, "_write_results", lambda *args: captured.setdefault("args", args))
    monkeypatch.setattr(runner, "sha256_file", lambda _path: "c" * 64)
    runner.main()
    assert captured["args"][4][4] == {"reproducibility": True, "leakage": True, "safety": True}
    assert captured["args"][-1] == "b" * 40
