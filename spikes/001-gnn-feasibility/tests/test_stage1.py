import subprocess
import sys
from pathlib import Path
import base64
import hashlib
import json
import os
import stat
import threading
import textwrap

import numpy as np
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
    assert 'test "$REF_PROTECTED" = true' in workflow
    assert 'refs/heads/main' in workflow
    assert 'test "$message" = "$expected_message"' in workflow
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
    assert "GITHUB_RUN_ATTEMPT" in workflow
    assert "refs/tags/m2b-stage2-v1-consumed" in workflow
    assert workflow.count("--method POST") == 1  # unique ref only; no tag-object POST
    assert '-f sha="$approval_tag_sha"' in workflow
    assert "|| true" not in workflow


def test_atomic_unique_ref_concurrent_first_consumption_has_one_winner():
    """Model GitHub's unique-ref create: one ref, one winner, zero new objects."""
    barrier = threading.Barrier(2)
    lock = threading.Lock()
    refs = {}
    outcomes = []

    def compete():
        barrier.wait()
        with lock:
            if "consumed" in refs:
                outcomes.append("closed")
            else:
                refs["consumed"] = "existing-approved-tag-object"
                outcomes.append("won")

    contenders = [threading.Thread(target=compete) for _ in range(2)]
    for contender in contenders:
        contender.start()
    for contender in contenders:
        contender.join()
    assert sorted(outcomes) == ["closed", "won"]
    assert refs == {"consumed": "existing-approved-tag-object"}


def _workflow_consume_script():
    workflow = (SPIKE.parents[1] / ".github/workflows/m2b-confirmatory.yml").read_text()
    block = workflow.split("        run: |\n", 1)[1].split("\n\n  confirmatory:", 1)[0]
    return textwrap.dedent(block)


def _fake_gh(tmp_path, mode="success"):
    protocol = (SPIKE / "protocol.json").read_bytes()
    manifest = (SPIKE / "public-split-manifest.json").read_bytes()
    commitment = json.loads(manifest)["withheld_full_test_manifest_sha256"]
    protocol_hash = hashlib.sha256(protocol).hexdigest()
    approved_sha, tag_sha = "a" * 40, "b" * 40
    message = "\n".join([
        f"approved_seal_sha={approved_sha}",
        f"protocol_sha256={protocol_hash}",
        f"bundle_commitment_sha256={commitment}",
    ])
    if mode == "tampered_metadata":
        message += "\nunexpected_field=not-approved"
    fixture = tmp_path / "fixture.json"
    fixture.write_text(json.dumps({
        "approved_sha": approved_sha,
        "tag_sha": tag_sha,
        "message": message,
        "protocol": base64.b64encode(protocol).decode(),
        "manifest": base64.b64encode(manifest).decode(),
        "mode": mode,
        "state": str(tmp_path / "consumed"),
    }))
    executable = tmp_path / "gh"
    executable.write_text("""#!/usr/bin/env python3
import json, os, sys
fixture = json.load(open(os.environ["FAKE_GH_FIXTURE"]))
args = sys.argv[1:]
path = next((arg for arg in args if arg.startswith("repos/")), "")
if "--method" in args:
    mode = fixture["mode"]
    if mode != "success":
        print(mode, file=sys.stderr)
        raise SystemExit(1)
    try:
        fd = os.open(fixture["state"], os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, fixture["tag_sha"].encode()); os.close(fd)
    except FileExistsError:
        print("HTTP 422 reference already exists", file=sys.stderr)
        raise SystemExit(1)
elif "ref/tags/m2b-stage2-v1-approved" in path:
    print(fixture["tag_sha"] if "--jq" in args else json.dumps({"object": {"sha": fixture["tag_sha"]}}))
elif "/git/tags/" in path:
    print(json.dumps({"object": {"type": "commit", "sha": fixture["approved_sha"]}, "message": fixture["message"]}))
elif "protocol.json" in path:
    content = fixture["protocol"]
    if fixture["mode"] == "tampered_protocol": content = content[:-4] + "AAAA"
    print(content)
elif "public-split-manifest.json" in path:
    content = fixture["manifest"]
    if fixture["mode"] == "tampered_manifest": content = content[:-4] + "AAAA"
    print(content)
else:
    raise SystemExit("unexpected gh invocation: " + repr(args))
""")
    executable.chmod(executable.stat().st_mode | stat.S_IXUSR)
    environment = os.environ.copy()
    environment.update({
        "PATH": f"{tmp_path}:{environment['PATH']}",
        "FAKE_GH_FIXTURE": str(fixture),
        "GITHUB_REPOSITORY": "owner/repo",
        "GITHUB_SHA": approved_sha,
        "GITHUB_RUN_ATTEMPT": "1",
        "WORKFLOW_REF": "owner/repo/.github/workflows/m2b-confirmatory.yml@refs/heads/main",
        "REF_PROTECTED": "true",
    })
    return environment, fixture


def test_workflow_production_create_ref_has_one_concurrent_winner(tmp_path):
    environment, _fixture = _fake_gh(tmp_path)
    contenders = [subprocess.Popen(["bash", "-c", _workflow_consume_script()], env=environment) for _ in range(2)]
    assert sorted(contender.wait() for contender in contenders) == [0, 1]
    assert (tmp_path / "consumed").read_text() == "b" * 40


@pytest.mark.parametrize("mode", ["HTTP 422", "HTTP 401", "HTTP 403", "HTTP 500", "network timeout"])
def test_workflow_create_ref_api_failures_are_closed_without_consumption(tmp_path, mode):
    environment, _fixture = _fake_gh(tmp_path, mode)
    result = subprocess.run(["bash", "-c", _workflow_consume_script()], env=environment)
    assert result.returncode != 0
    assert not (tmp_path / "consumed").exists()


@pytest.mark.parametrize("mode", ["tampered_metadata", "tampered_protocol", "tampered_manifest"])
def test_workflow_recomputed_identity_rejects_tampered_approved_files(tmp_path, mode):
    environment, fixture = _fake_gh(tmp_path, mode)
    result = subprocess.run(["bash", "-c", _workflow_consume_script()], env=environment)
    assert result.returncode != 0
    assert not (tmp_path / "consumed").exists()


def test_consumption_record_rejects_tampered_metadata(monkeypatch):
    sys.path.insert(0, str(SPIKE))
    import run_confirmatory as runner

    protocol = json.loads((SPIKE / "protocol.json").read_text())
    public = json.loads((SPIKE / "public-split-manifest.json").read_text())
    approved_sha = "a" * 40
    tag_sha = "b" * 40
    correct_message = "\n".join([
        f"approved_seal_sha={approved_sha}",
        f"protocol_sha256={hashlib.sha256((SPIKE / 'protocol.json').read_bytes()).hexdigest()}",
        f"bundle_commitment_sha256={public['withheld_full_test_manifest_sha256']}",
    ])
    responses = {
        "ref/tags/m2b-stage2-v1-consumed": {"object": {"type": "tag", "sha": tag_sha}},
        "ref/tags/m2b-stage2-v1-approved": {"object": {"type": "tag", "sha": tag_sha}},
        f"git/tags/{tag_sha}": {
            "object": {"type": "commit", "sha": approved_sha},
            "message": correct_message.replace("protocol_sha256=", "protocol_sha256=0"),
        },
    }
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setattr(
        runner, "_gh_json",
        lambda path: next(value for key, value in responses.items() if key in path),
    )
    with pytest.raises(RuntimeError, match="identity does not match"):
        runner._verify_consumption_record(
            approved_sha, protocol, public["withheld_full_test_manifest_sha256"]
        )


def test_tensor_semantic_hash_is_exact_and_detects_one_ulp_change():
    sys.path.insert(0, str(SPIKE))
    from gnn_spike.model import MinimalGCN

    config = {"hidden_width": 2, "learning_rate": 0.01}
    model = MinimalGCN(2, config, seed=7)
    before = model.semantic_hash()
    model.w1[0, 0] = np.nextafter(model.w1[0, 0], np.inf)
    assert model.semantic_hash() != before


@pytest.mark.parametrize("condition", [
    "graph_input_validation_verified",
    "split_and_graph_uniqueness_verified",
    "primary_metrics_defined",
    "finite_training_and_outputs_verified",
    "resource_ceiling_verified",
    "human_review_disclaimer_present",
    "no_operational_aml_action",
])
@pytest.mark.parametrize("failure", ["missing", "false", "non_boolean"])
def test_each_runtime_safety_condition_fails_closed(condition, failure):
    sys.path.insert(0, str(SPIKE))
    from gnn_spike.experiment import _confirmatory_verdict, _strict_safety_evidence

    required = set(json.loads((SPIKE / "protocol.json").read_text())["feasibility_gates"]["safety_control_checks"])
    evidence = {name: {"passed": True, "checked_count": 1, "errors": []} for name in required}
    if failure == "missing":
        evidence.pop(condition)
    elif failure == "false":
        evidence[condition] = {"passed": False, "checked_count": 1, "errors": ["injected failure"]}
    else:
        evidence[condition] = {"passed": "true", "checked_count": 1, "errors": []}
    normalized, passed = _strict_safety_evidence(required, evidence)
    assert passed is False
    assert normalized[condition]["passed"] is False
    assert _confirmatory_verdict({"safety_controls": passed}) == "NOT_DEMONSTRATED"


def test_operational_aml_reference_is_rejected(monkeypatch, tmp_path):
    sys.path.insert(0, str(SPIKE))
    import run_confirmatory as runner

    unsafe = tmp_path / "unsafe.py"
    unsafe.write_text("BSASARGenerator()")
    original_glob = Path.glob
    monkeypatch.setattr(Path, "glob", lambda self, pattern: [unsafe] if self == runner.ROOT / "gnn_spike" else original_glob(self, pattern))
    with pytest.raises(RuntimeError, match="operational AML action"):
        runner._verify_no_operational_actions()


def test_graph_evidence_report_records_real_validation_failure():
    sys.path.insert(0, str(SPIKE))
    from gnn_spike.experiment import graph_validation_report
    from gnn_spike.generator import generate_scenario

    protocol = json.loads((SPIKE / "protocol.json").read_text())
    public = json.loads((SPIKE / "public-split-manifest.json").read_text())
    observation, _truth = generate_scenario(public["train"][0], protocol["generator"])
    good = graph_validation_report([observation], protocol["generator"])
    assert good["passed"] is True and good["node_count"] > 0 and good["edge_count"] > 0
    observation["edges"][0]["receiver_id"] = observation["edges"][0]["sender_id"]
    failed = graph_validation_report([observation], protocol["generator"])
    assert failed["passed"] is False
    assert failed["checked_count"] == 1
    assert "self-transactions" in failed["errors"][0]


def test_uniqueness_evidence_report_records_duplicate():
    sys.path.insert(0, str(SPIKE))
    from gnn_spike.experiment import uniqueness_report

    failed = uniqueness_report({"same-hash": "scenario-a"}, expected_count=2)
    assert failed["passed"] is False
    assert failed["unique_graph_count"] == 1
    assert failed["errors"]


def test_training_loss_is_measured_and_nonfinite_state_fails():
    sys.path.insert(0, str(SPIKE))
    from gnn_spike.model import MinimalGCN

    model = MinimalGCN(2, {"hidden_width": 2, "learning_rate": 0.01}, seed=1)
    sample = {"features": np.ones((2, 2)), "adjacency": np.eye(2), "labels": np.array([0.0, 1.0])}
    assert np.isfinite(model.train_epoch([sample]))
    model.w1[0, 0] = np.nan
    with pytest.raises(ValueError, match="non-finite"):
        model.train_epoch([sample])


def test_published_disclaimer_mismatch_fails_closed(monkeypatch, tmp_path):
    sys.path.insert(0, str(SPIKE))
    import run_confirmatory as runner
    from gnn_spike.experiment import run_confirmatory

    protocol = json.loads((SPIKE / "protocol.json").read_text())
    public = json.loads((SPIKE / "public-split-manifest.json").read_text())
    manifest = {**public, "test": [{**item, "seed": 950_000 + i} for i, item in enumerate(public["test_public"])]}
    results = run_confirmatory(protocol, manifest)
    original = runner.write_canonical
    def corrupt(path, value):
        if path.name == "audit.json":
            value = {**value, "disclaimer": "removed"}
        original(path, value)
    monkeypatch.setattr(runner, "write_canonical", corrupt)
    with pytest.raises(RuntimeError, match="published disclaimer mismatch"):
        runner._write_results(tmp_path / "result", "a" * 40, "b" * 64, protocol, results)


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
    assert metrics["gates"]["reproducibility_controls"] is False
    assert metrics["gates"]["leakage_controls"] is False
    assert metrics["gates"]["safety_controls"] is False
    assert metrics["verdict"] == "NOT_DEMONSTRATED"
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
    assert set(metrics["safety_checks"]) == set(protocol["feasibility_gates"]["safety_control_checks"])
    assert metrics["gates"]["safety_controls"] is False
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
    sealed_hashes = json.loads(
        (SPIKE / "artifacts/validation/preregistration.json").read_text()
    )["validation_tensor_semantic_hashes"]
    class FakeModel:
        def __init__(self, value): self.value = value
        def semantic_hash(self): return self.value
    monkeypatch.setattr(runner, "fit_frozen_models", lambda *_args: {
        "models": [(item["seed"], FakeModel(item["semantic_hash"])) for item in sealed_hashes]
    })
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
    controls = captured["args"][4][4]
    assert controls["reproducibility"] is True
    assert controls["leakage"] is True
    assert all(report["passed"] for report in controls["safety"].values())
    assert captured["args"][-1] == "b" * 40
