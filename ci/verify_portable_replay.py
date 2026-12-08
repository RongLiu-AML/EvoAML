#!/usr/bin/env python3
"""Compare a sealed replay without requiring identical cross-ISA tensor bytes."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re


ABSOLUTE_TOLERANCE = 1e-10
RELATIVE_TOLERANCE = 1e-12
TENSOR_HASH_PATTERN = re.compile(r"[0-9a-f]{64}")
SEMANTIC_FILES = ("metrics.json", "rankings.json")
EXACT_FILES = ("public-split-manifest.json",)


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _compare_semantic(expected, actual, location="root"):
    if isinstance(expected, bool) or isinstance(actual, bool):
        if expected is not actual:
            raise ValueError(f"semantic value differs at {location}")
        return
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if type(expected) is not type(actual):
            raise ValueError(f"numeric type differs at {location}")
        if not math.isfinite(float(actual)) or not math.isclose(
            float(expected),
            float(actual),
            rel_tol=RELATIVE_TOLERANCE,
            abs_tol=ABSOLUTE_TOLERANCE,
        ):
            raise ValueError(f"numeric value differs at {location}")
        return
    if type(expected) is not type(actual):
        raise ValueError(f"type differs at {location}")
    if isinstance(expected, dict):
        if expected.keys() != actual.keys():
            raise ValueError(f"keys differ at {location}")
        for key in expected:
            _compare_semantic(expected[key], actual[key], f"{location}.{key}")
        return
    if isinstance(expected, list):
        if len(expected) != len(actual):
            raise ValueError(f"length differs at {location}")
        for index, (expected_item, actual_item) in enumerate(zip(expected, actual)):
            _compare_semantic(expected_item, actual_item, f"{location}[{index}]")
        return
    if expected != actual:
        raise ValueError(f"value differs at {location}")


def _verify_hash_manifest(directory):
    manifest = _load(directory / "deterministic-hashes.json")
    for name, expected_hash in manifest.items():
        if _sha256(directory / name) != expected_hash:
            raise ValueError(f"deterministic hash mismatch for {name}")
    return manifest


def _validate_tensor_hash_structure(expected, actual):
    expected_seeds = [item["seed"] for item in expected]
    actual_seeds = [item.get("seed") for item in actual]
    if actual_seeds != expected_seeds:
        raise ValueError("tensor semantic-hash seed sequence differs")
    for item in actual:
        if set(item) != {"seed", "semantic_hash"}:
            raise ValueError("tensor semantic-hash structure differs")
        if not TENSOR_HASH_PATTERN.fullmatch(str(item["semantic_hash"])):
            raise ValueError("tensor semantic hash is not canonical SHA-256")


def verify_portable_replay(sealed, replay):
    sealed = Path(sealed)
    replay = Path(replay)
    sealed_manifest = _verify_hash_manifest(sealed)
    replay_manifest = _verify_hash_manifest(replay)

    for name in EXACT_FILES:
        if (sealed / name).read_bytes() != (replay / name).read_bytes():
            raise ValueError(f"exact artifact differs: {name}")

    for name in SEMANTIC_FILES:
        _compare_semantic(_load(sealed / name), _load(replay / name), name)

    sealed_preregistration = _load(sealed / "preregistration.json")
    replay_preregistration = _load(replay / "preregistration.json")
    tensor_field = "validation_tensor_semantic_hashes"
    _validate_tensor_hash_structure(
        sealed_preregistration[tensor_field], replay_preregistration[tensor_field]
    )
    sealed_preregistration.pop(tensor_field)
    replay_preregistration.pop(tensor_field)
    if sealed_preregistration != replay_preregistration:
        raise ValueError("preregistration differs outside tensor semantic hashes")

    variable_hashes = {"preregistration.json", *SEMANTIC_FILES}
    stable_expected = {
        name: value for name, value in sealed_manifest.items() if name not in variable_hashes
    }
    stable_actual = {
        name: value for name, value in replay_manifest.items() if name not in variable_hashes
    }
    if stable_expected != stable_actual:
        raise ValueError("deterministic hashes differ for exact artifacts")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sealed", type=Path)
    parser.add_argument("replay", type=Path)
    args = parser.parse_args()
    verify_portable_replay(args.sealed, args.replay)
    print(
        "portable sealed replay passed: exact structure and safety fields; "
        f"numeric abs_tol={ABSOLUTE_TOLERANCE}, rel_tol={RELATIVE_TOLERANCE}"
    )


if __name__ == "__main__":
    main()
