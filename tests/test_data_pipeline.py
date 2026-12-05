import json

import pytest

from src.data_pipeline.anonymizer import DataAnonymizer
from src.data_pipeline.graph_builder import HeterogeneousGraphBuilder
from src.data_pipeline.ingestor import MultiSourceIngestor


TRANSACTIONS = [
    {"sender": "A", "receiver": "B", "amount": 10, "timestamp": "2024-01-01"},
    {"sender": "A", "receiver": "B", "amount": 15, "timestamp": "2024-01-02"},
]


def test_json_ingestion_and_graph_aggregation(tmp_path):
    source = tmp_path / "transactions.json"
    source.write_text(json.dumps(TRANSACTIONS), encoding="utf-8")

    records = MultiSourceIngestor().ingest_json_logs(source)
    graph = HeterogeneousGraphBuilder().build_from_transactions(records)

    assert graph["A"]["B"]["weight"] == 25
    assert graph["A"]["B"]["tx_count"] == 2


def test_graph_builder_rejects_empty_data():
    with pytest.raises(ValueError, match="non-empty sequence"):
        HeterogeneousGraphBuilder().build_from_transactions([])


def test_anonymizer_requires_explicit_salt(monkeypatch):
    monkeypatch.delenv("EVOAML_SALT", raising=False)
    with pytest.raises(ValueError, match="explicit anonymization salt"):
        DataAnonymizer()


def test_anonymizer_is_stable_and_salt_specific():
    first = DataAnonymizer("deployment-specific-secret").hash_account_id("account-1")
    second = DataAnonymizer("deployment-specific-secret").hash_account_id("account-1")
    different = DataAnonymizer("another-deployment-secret").hash_account_id("account-1")
    assert first == second
    assert first != different
    assert "account-1" not in first
