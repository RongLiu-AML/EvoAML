#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import importlib.metadata
import json
import os
os.environ["OPENBLAS_CORETYPE"] = "Haswell"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
from pathlib import Path
import platform
import scipy
import numpy as np
import socket
import subprocess
import time

from gnn_spike.canonical import canonical_bytes, sha256_bytes, sha256_file, write_canonical
from gnn_spike.experiment import run_validation


ROOT = Path(__file__).resolve().parent
STABLE_FILES = ("preregistration.json", "public-split-manifest.json", "metrics.json", "rankings.json", "deterministic-hashes.json")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def implementation_hashes():
    paths = sorted((ROOT / "gnn_spike").glob("*.py")) + [
        ROOT / "run_validation.py", ROOT / "compare_replays.py",
        ROOT / "run_confirmatory.py",
        ROOT / "consume_gate.py",
        ROOT / "tests/test_stage1.py",
        ROOT / "replay-requirements.txt",
        ROOT.parents[1] / ".github/workflows/m2b-confirmatory.yml",
    ]
    repository = ROOT.parents[1]
    return {str(path.relative_to(repository)): sha256_file(path) for path in paths}


def current_commit():
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def numerical_backend_evidence():
    def dependencies(config):
        result = {}
        for key in ("blas", "lapack"):
            value = config["Build Dependencies"][key]
            result[key] = {
                "name": value["name"],
                "version": value["version"],
                "openblas_configuration": value.get("openblas configuration"),
            }
        return result
    return {
        "machine": platform.machine(),
        "numpy": dependencies(np.show_config(mode="dicts")),
        "scipy": dependencies(scipy.show_config(mode="dicts")),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    protocol = load_json(ROOT / "protocol.json")
    manifest = load_json(ROOT / "public-split-manifest.json")
    metrics, rankings, tensor_hashes, graph_hashes = run_validation(protocol, manifest)

    write_canonical(output / "public-split-manifest.json", manifest)
    preregistration = {
        "protocol_version": protocol["protocol_version"],
        "status": protocol["status"],
        "implementation_commit": protocol.get("implementation_commit", current_commit()),
        "generator_implementation_sha256": sha256_file(ROOT / "gnn_spike/generator.py"),
        "generator_configuration_sha256": sha256_bytes(canonical_bytes(protocol["generator"])),
        "public_split_manifest_sha256": sha256_bytes(canonical_bytes(manifest)),
        "withheld_full_test_manifest_sha256": manifest["withheld_full_test_manifest_sha256"],
        "feature_configuration_sha256": sha256_bytes(canonical_bytes(protocol["features"])),
        "baseline_configuration_sha256": sha256_bytes(canonical_bytes(protocol["baseline"])),
        "model_configuration_sha256": sha256_bytes(canonical_bytes(protocol["model"])),
        "metrics_bootstrap_configuration_sha256": sha256_bytes(canonical_bytes({"metrics": protocol["metrics"], "bootstrap": protocol["bootstrap"], "feasibility_gates": protocol["feasibility_gates"], "rankings_output": protocol["rankings_output"]})),
        "resource_configuration_sha256": sha256_bytes(canonical_bytes(protocol["resources"])),
        "implementation_hashes": implementation_hashes(),
        "dependency_evidence": {
            "python": platform.python_version(),
            "numpy": importlib.metadata.version("numpy"),
            "networkx": importlib.metadata.version("networkx"),
            "pandas": importlib.metadata.version("pandas"),
            "python-dateutil": importlib.metadata.version("python-dateutil"),
            "scipy": importlib.metadata.version("scipy"),
            "tzdata": importlib.metadata.version("tzdata"),
            "numerical_backend": numerical_backend_evidence(),
        },
        "validation_graph_hashes": dict(sorted(graph_hashes.items())),
        "validation_tensor_semantic_hashes": tensor_hashes,
        "verdict": protocol["verdict"],
    }
    write_canonical(output / "preregistration.json", preregistration)
    write_canonical(output / "metrics.json", metrics)
    write_canonical(output / "rankings.json", rankings)
    stable_hashes = {
        name: sha256_file(output / name)
        for name in STABLE_FILES
        if name != "deterministic-hashes.json"
    }
    write_canonical(output / "deterministic-hashes.json", stable_hashes)
    hash_manifest_sha = sha256_file(output / "deterministic-hashes.json")
    provenance = {
        "experiment_timestamp": datetime.now(timezone.utc).isoformat(),
        "wall_clock_seconds": round(time.monotonic() - started, 6),
        "hostname": socket.gethostname(),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "deterministic_hash_manifest_sha256": hash_manifest_sha,
    }
    write_canonical(output / "run-provenance.json", provenance)
    print(json.dumps({"output": str(output), "deterministic_hash_manifest_sha256": hash_manifest_sha}, sort_keys=True))


if __name__ == "__main__":
    main()
