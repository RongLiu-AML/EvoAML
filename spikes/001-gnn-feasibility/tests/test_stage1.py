import subprocess
import sys
from pathlib import Path
import base64
import hashlib
import json
import os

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
