#!/usr/bin/env python3
import argparse
import copy
import json
from pathlib import Path
import time

from gnn_spike.experiment import enforce_resource_limits, validate_split_manifest
from gnn_spike.features import raw_features
from gnn_spike.generator import generate_scenario
from gnn_spike.metrics import average_precision


ROOT = Path(__file__).resolve().parent


def expect_failure(callback, message):
    try:
        callback()
    except (ValueError, RuntimeError):
        print(message)
        return
    raise SystemExit(f"failure path did not close: {message}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=(
        "leakage", "leakage_top_truth", "leakage_top_labels",
        "leakage_top_test_seed", "leakage_edge", "split_overlap",
        "malformed_graph", "undefined_metric", "resource",
    ))
    case = parser.parse_args().case
    protocol = json.loads((ROOT / "protocol.json").read_text())
    manifest = json.loads((ROOT / "public-split-manifest.json").read_text())
    observation, _truth = generate_scenario(manifest["validation"][0], protocol["generator"])
    if case == "leakage":
        poisoned = copy.deepcopy(observation)
        poisoned["nodes"][0]["label"] = 1
        expect_failure(lambda: raw_features(poisoned, protocol["generator"], protocol["features"]["sector_vocabulary"]), "leakage rejected")
    elif case.startswith("leakage_top_"):
        poisoned = copy.deepcopy(observation)
        poisoned[case.removeprefix("leakage_top_")] = True
        expect_failure(lambda: raw_features(poisoned, protocol["generator"], protocol["features"]["sector_vocabulary"]), "top-level leakage rejected")
    elif case == "leakage_edge":
        poisoned = copy.deepcopy(observation)
        poisoned["edges"][0]["motif_member"] = True
        expect_failure(lambda: raw_features(poisoned, protocol["generator"], protocol["features"]["sector_vocabulary"]), "edge leakage rejected")
    elif case == "split_overlap":
        poisoned = copy.deepcopy(manifest)
        poisoned["validation"][0]["scenario_id"] = poisoned["train"][0]["scenario_id"]
        expect_failure(lambda: validate_split_manifest(poisoned), "split overlap rejected")
    elif case == "malformed_graph":
        poisoned = copy.deepcopy(observation)
        poisoned["edges"][0]["receiver_id"] = poisoned["edges"][0]["sender_id"]
        expect_failure(lambda: raw_features(poisoned, protocol["generator"], protocol["features"]["sector_vocabulary"]), "malformed graph rejected")
    elif case == "undefined_metric":
        expect_failure(lambda: average_precision([1, 1], [0.2, 0.1], ["a", "b"]), "undefined primary metric rejected")
    elif case == "resource":
        limits = {"wall_clock_seconds": 0, "peak_memory_mib": 1}
        expect_failure(lambda: enforce_resource_limits(time.monotonic() - 1, 2, limits), "resource ceiling rejected")


if __name__ == "__main__":
    main()
