import pytest

from evoaml.data_pipeline.adapters import (
    adapt_ibm_aml_csv,
    extract_ibm_aml_ground_truth,
)


HEADER = (
    "From Bank,Account,To Bank,Account.1,Amount Paid,Amount Received,"
    "Timestamp,Payment Format,Is Laundering"
)


def write_ibm_csv(tmp_path, rows, header=HEADER):
    source = tmp_path / "ibm.csv"
    source.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return source


def test_adapter_maps_columns_and_normalizes_ibm_timestamp(tmp_path):
    source = write_ibm_csv(
        tmp_path,
        ["1,23,12,3,100,100,2022/09/01 00:21,ACH,not-a-label"],
    )

    assert adapt_ibm_aml_csv(source) == [{
        "sender": "bank:1:1|account:2:23",
        "receiver": "bank:2:12|account:1:3",
        "amount": 100.0,
        "sector": "ACH",
        "timestamp": "2022-09-01T00:21:00",
    }]


def test_adapter_falls_back_to_amount_received(tmp_path):
    header = (
        "From Bank,Account,To Bank,Account.1,Amount Received,Timestamp,"
        "Payment Format"
    )
    source = write_ibm_csv(
        tmp_path, ["001,0002,003,0004,5.5,2022-09-01T00:21:00,Cheque"], header
    )

    result = adapt_ibm_aml_csv(source)

    assert result[0]["amount"] == 5.5
    assert result[0]["sender"] == "bank:3:001|account:4:0002"


@pytest.mark.parametrize(
    "header",
    [
        "From Bank,Account,To Bank,Account.1,Timestamp,Payment Format",
        (
            "From Bank,Account,To Bank,Amount Paid,Timestamp,"
            "Payment Format"
        ),
        (
            "From Bank,Account,Account,To Bank,Account.1,Amount Paid,"
            "Timestamp,Payment Format"
        ),
    ],
)
def test_adapter_rejects_missing_amount_endpoint_or_duplicate_required_column(
    header, tmp_path
):
    source = write_ibm_csv(
        tmp_path, ["1,A,2,B,10,2022-01-01,ACH"], header
    )

    with pytest.raises(ValueError):
        adapt_ibm_aml_csv(source)


@pytest.mark.parametrize("received", ["11", "", "bad", "-1"])
def test_adapter_ignores_non_selected_amount_received(received, tmp_path):
    source = write_ibm_csv(
        tmp_path,
        [f"1,A,2,B,10,{received},2022/09/01 00:21,ACH,0"],
    )

    assert adapt_ibm_aml_csv(source)[0]["amount"] == 10.0


@pytest.mark.parametrize("paid", ["", "bad", "-1", "NaN", "Infinity"])
def test_adapter_rejects_invalid_selected_amount_without_row_fallback(
    paid, tmp_path
):
    source = write_ibm_csv(
        tmp_path,
        [f"1,A,2,B,{paid},10,2022/09/01 00:21,ACH,0"],
    )

    with pytest.raises(ValueError):
        adapt_ibm_aml_csv(source)


@pytest.mark.parametrize(
    "timestamp,payment_format",
    [("", "ACH"), ("2022/13/01 00:21", "ACH"), ("secret-time", "ACH"), ("2022-01-01", "")],
)
def test_adapter_rejects_invalid_required_fields(timestamp, payment_format, tmp_path):
    source = write_ibm_csv(
        tmp_path,
        [f"1,A,2,B,10,10,{timestamp},{payment_format},0"],
    )

    with pytest.raises(ValueError) as exc_info:
        adapt_ibm_aml_csv(source)
    assert timestamp not in str(exc_info.value) or timestamp == ""


@pytest.mark.parametrize("max_rows", [True, 0, -1, 1.5, "1"])
def test_adapter_rejects_invalid_max_rows(max_rows, tmp_path):
    source = write_ibm_csv(
        tmp_path, ["1,A,2,B,10,10,2022-01-01,ACH,0"]
    )
    with pytest.raises(ValueError, match="max_rows"):
        adapt_ibm_aml_csv(source, max_rows=max_rows)


def test_adapter_max_rows_selects_prefix_and_requires_nonempty_data(tmp_path):
    source = write_ibm_csv(
        tmp_path,
        [
            "1,A,2,B,10,10,2022-01-01,ACH,0",
            "3,C,4,D,20,20,2022-01-02,WIRE,1",
        ],
    )
    assert len(adapt_ibm_aml_csv(source, max_rows=1)) == 1

    empty = write_ibm_csv(tmp_path, [])
    with pytest.raises(ValueError, match="at least one"):
        adapt_ibm_aml_csv(empty)


def test_ground_truth_is_separate_and_uses_same_entity_encoding(tmp_path):
    source = write_ibm_csv(
        tmp_path,
        [
            "1,A,2,B,10,10,2022-01-01,ACH,1",
            "3,C,4,D,20,20,2022-01-02,WIRE,0",
        ],
    )

    assert extract_ibm_aml_ground_truth(source) == {
        "bank:1:1|account:1:A",
        "bank:1:2|account:1:B",
    }
    assert extract_ibm_aml_ground_truth(source, max_rows=1) == {
        "bank:1:1|account:1:A",
        "bank:1:2|account:1:B",
    }


@pytest.mark.parametrize("label", ["", "2", "0.5", "NaN", "true"])
def test_ground_truth_rejects_invalid_labels(label, tmp_path):
    source = write_ibm_csv(
        tmp_path, [f"1,A,2,B,10,10,2022-01-01,ACH,{label}"]
    )
    with pytest.raises(ValueError):
        extract_ibm_aml_ground_truth(source)


def test_feature_adapter_does_not_read_label_column(tmp_path):
    secret = "SECRET-LABEL"
    source = write_ibm_csv(
        tmp_path, [f"1,A,2,B,10,10,2022-01-01,ACH,{secret}"]
    )
    assert adapt_ibm_aml_csv(source)[0]["amount"] == 10.0
