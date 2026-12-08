import json

import pytest

from evoaml.data_pipeline.anonymizer import DataAnonymizer
from evoaml.data_pipeline.graph_builder import HeterogeneousGraphBuilder
from evoaml.data_pipeline.ingestor import MultiSourceIngestor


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


@pytest.mark.parametrize(
    "invalid_record",
    ["SECRET-RAW-RECORD", 42, ["SECRET-RAW-RECORD"], None, True],
)
def test_json_ingestion_rejects_non_object_records_without_echoing_values(
    invalid_record, tmp_path
):
    source = tmp_path / "transactions.json"
    source.write_text(
        json.dumps([TRANSACTIONS[0], invalid_record, TRANSACTIONS[1]]),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="index 1 must be an object") as error:
        MultiSourceIngestor().ingest_json_logs(source)

    assert "SECRET-RAW-RECORD" not in str(error.value)


def test_csv_ingestion_supports_from_to_aliases(tmp_path):
    source = tmp_path / "transactions.csv"
    source.write_text(
        "from,to,amount,sector,timestamp\nA,B,10,Energy,2024-01-01\n",
        encoding="utf-8",
    )

    records = MultiSourceIngestor().ingest_csv_logs(source)

    assert records == [{
        "sender": "A",
        "receiver": "B",
        "amount": 10.0,
        "sector": "Energy",
        "timestamp": "2024-01-01",
    }]


def test_csv_empty_timestamp_matches_json_null(tmp_path):
    csv_source = tmp_path / "transactions.csv"
    csv_source.write_text(
        "sender,receiver,amount,sector,timestamp\nA,B,10,Energy,\n",
        encoding="utf-8",
    )
    json_source = tmp_path / "transactions.json"
    json_source.write_text(
        json.dumps([{
            "sender": "A",
            "receiver": "B",
            "amount": 10,
            "sector": "Energy",
            "timestamp": None,
        }]),
        encoding="utf-8",
    )

    csv_records = MultiSourceIngestor().ingest_csv_logs(csv_source)
    json_records = MultiSourceIngestor().ingest_json_logs(json_source)

    assert csv_records == json_records
    assert csv_records[0]["timestamp"] is None


@pytest.mark.parametrize("timestamp", ["NA", "N/A", "NaN", "null", "None"])
def test_csv_non_empty_na_markers_are_rejected_as_timestamps(timestamp, tmp_path):
    source = tmp_path / "transactions.csv"
    source.write_text(
        "sender,receiver,amount,sector,timestamp\n"
        f"A,B,10,Energy,{timestamp}\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="ISO-8601"):
        MultiSourceIngestor().ingest_csv_logs(source)


@pytest.mark.parametrize(
    ("row", "message"),
    [
        (",B,10,Energy,", "sender must be a non-empty string"),
        ("A,,10,Energy,", "receiver must be a non-empty string"),
        ("A,B,,Energy,", "amount must be a finite non-negative number"),
    ],
)
def test_csv_empty_timestamp_normalization_does_not_relax_required_fields(
    row, message, tmp_path
):
    source = tmp_path / "transactions.csv"
    source.write_text(
        f"sender,receiver,amount,sector,timestamp\n{row}\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match=message):
        MultiSourceIngestor().ingest_csv_logs(source)


def test_csv_ingestion_fails_closed_for_invalid_input(tmp_path):
    source = tmp_path / "transactions.csv"
    source.write_text("sender,receiver,amount\nA,B,not-a-number\n", encoding="utf-8")
    with pytest.raises(ValueError, match="finite non-negative"):
        MultiSourceIngestor().ingest_csv_logs(source)


def test_graph_builder_rejects_empty_data():
    with pytest.raises(ValueError, match="non-empty sequence"):
        HeterogeneousGraphBuilder().build_from_transactions([])


def test_anonymizer_requires_explicit_salt(monkeypatch):
    monkeypatch.delenv("EVOAML_SALT", raising=False)
    with pytest.raises(ValueError, match="explicit anonymization salt"):
        DataAnonymizer()


@pytest.mark.parametrize("salt", ["", "   ", 123, False])
def test_anonymizer_rejects_invalid_argument_salt(salt, monkeypatch):
    monkeypatch.setenv("EVOAML_SALT", "valid-environment-secret")
    with pytest.raises(ValueError, match="explicit anonymization salt"):
        DataAnonymizer(salt)


@pytest.mark.parametrize("salt", ["", "   "])
def test_anonymizer_rejects_invalid_environment_salt(salt, monkeypatch):
    monkeypatch.setenv("EVOAML_SALT", salt)
    with pytest.raises(ValueError, match="explicit anonymization salt"):
        DataAnonymizer()


def test_anonymizer_rejects_non_string_environment_salt(monkeypatch):
    monkeypatch.setattr("evoaml.data_pipeline.anonymizer.os.environ.get", lambda _key: 123)
    with pytest.raises(ValueError, match="explicit anonymization salt"):
        DataAnonymizer()


def test_anonymizer_accepts_environment_salt(monkeypatch):
    monkeypatch.setenv("EVOAML_SALT", "environment-specific-secret")
    assert DataAnonymizer().hash_account_id("account-1")


def test_anonymizer_is_stable_and_salt_specific():
    first = DataAnonymizer("deployment-specific-secret").hash_account_id("account-1")
    second = DataAnonymizer("deployment-specific-secret").hash_account_id("account-1")
    different = DataAnonymizer("another-deployment-secret").hash_account_id("account-1")
    assert first == second
    assert first != different
    assert "account-1" not in first
