import subprocess
import sys
from pathlib import Path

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
