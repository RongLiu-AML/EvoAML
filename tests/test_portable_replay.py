import hashlib
import json

import pytest

from ci.verify_portable_replay import verify_portable_replay


def _write_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True, separators=(",", ":")), encoding="utf-8")


def _create_artifacts(root, tensor_hash, metric=0.5):
    root.mkdir()
    values = {
        "public-split-manifest.json": {"scenarios": ["validation-1"]},
        "metrics.json": {"score": metric, "safe": True},
        "rankings.json": {"rankings": [{"entity_id": "entity-1", "score": metric}]},
        "preregistration.json": {
            "dependency_evidence": {"numpy": "frozen"},
            "validation_graph_hashes": {"graph-hash": "scenario"},
            "validation_tensor_semantic_hashes": [
                {"seed": 2207, "semantic_hash": tensor_hash}
            ],
        },
    }
    hashes = {}
    for name, value in values.items():
        _write_json(root / name, value)
        hashes[name] = hashlib.sha256((root / name).read_bytes()).hexdigest()
    _write_json(root / "deterministic-hashes.json", hashes)


def test_portable_replay_allows_tensor_bytes_to_differ_across_isa(tmp_path):
    sealed = tmp_path / "sealed"
    replay = tmp_path / "replay"
    _create_artifacts(sealed, "a" * 64)
    _create_artifacts(replay, "b" * 64, metric=0.5 + 1e-11)

    verify_portable_replay(sealed, replay)


def test_portable_replay_rejects_metric_change_outside_tolerance(tmp_path):
    sealed = tmp_path / "sealed"
    replay = tmp_path / "replay"
    _create_artifacts(sealed, "a" * 64)
    _create_artifacts(replay, "b" * 64, metric=0.500001)

    with pytest.raises(ValueError, match="numeric value differs"):
        verify_portable_replay(sealed, replay)


def test_portable_replay_rejects_missing_tensor_seed(tmp_path):
    sealed = tmp_path / "sealed"
    replay = tmp_path / "replay"
    _create_artifacts(sealed, "a" * 64)
    _create_artifacts(replay, "b" * 64)
    preregistration = json.loads((replay / "preregistration.json").read_text())
    preregistration["validation_tensor_semantic_hashes"][0]["seed"] = 3301
    _write_json(replay / "preregistration.json", preregistration)
    manifest = json.loads((replay / "deterministic-hashes.json").read_text())
    manifest["preregistration.json"] = hashlib.sha256(
        (replay / "preregistration.json").read_bytes()
    ).hexdigest()
    _write_json(replay / "deterministic-hashes.json", manifest)

    with pytest.raises(ValueError, match="seed sequence differs"):
        verify_portable_replay(sealed, replay)
