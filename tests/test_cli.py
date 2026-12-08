import json

import pytest

from evoaml.cli import main


def test_analyze_cli_writes_safe_json_report(tmp_path, capsys):
    source = tmp_path / "transactions.csv"
    output = tmp_path / "report.json"
    rows = ["sender,receiver,amount,sector,timestamp"]
    for day in range(1, 13):
        rows.append(f"A,B,{1000 + day},Energy,2024-01-{day:02d}")
    source.write_text("\n".join(rows), encoding="utf-8")

    result = main([
        "analyze", str(source), "--min-amount", "1000",
        "--mode", "standard", "--output", str(output),
    ])
    payload = json.loads(output.read_text(encoding="utf-8"))

    assert result == 0
    assert payload["human_review_required"] is True
    assert "not a compliance determination" in payload["disclaimer"]
    assert payload["score_components"]["label"].startswith("heuristic")
    assert "complete" in capsys.readouterr().out


def test_benchmark_cli_is_deterministic(capsys):
    assert main(["benchmark", "--seed", "20261205"]) == 0
    first = capsys.readouterr().out
    assert main(["benchmark", "--seed", "20261205"]) == 0
    second = capsys.readouterr().out
    assert first == second
    payload = json.loads(first)
    assert payload["human_review_required"] is True
    assert payload["synthetic_only"] is True
    assert payload["precision_at_k"] > 0
    assert payload["recall_at_k"] > payload["random_recall_baseline"]
    assert payload["per_typology_recall"]


def test_cli_invalid_input_fails_closed_without_echoing_values(tmp_path, capsys):
    secret = "private-account-123"
    source = tmp_path / "invalid.csv"
    source.write_text(
        f"sender,receiver,amount\n{secret},B,not-a-number\n",
        encoding="utf-8",
    )

    output = tmp_path / "report.json"
    result = main(["analyze", str(source), "--output", str(output)])
    captured = capsys.readouterr()

    assert result == 2
    assert secret not in captured.err
    assert "could not be processed safely" in captured.err
    assert not output.exists()


def test_cli_non_object_json_record_fails_closed_without_echoing_values(
    tmp_path, capsys
):
    secret = "SECRET-RAW-RECORD"
    source = tmp_path / "invalid.json"
    source.write_text(
        json.dumps([
            {"sender": "A", "receiver": "B", "amount": 10},
            secret,
        ]),
        encoding="utf-8",
    )
    output = tmp_path / "report.json"

    result = main(["analyze", str(source), "--output", str(output)])
    captured = capsys.readouterr()

    assert result == 2
    assert captured.err == "error: input could not be processed safely\n"
    assert secret not in captured.out
    assert not output.exists()


def test_ibm_aml_schema_runs_end_to_end_without_labels(tmp_path, capsys):
    source = tmp_path / "ibm.csv"
    output = tmp_path / "report.json"
    source.write_text(
        "From Bank,Account,To Bank,Account.1,Amount Paid,Timestamp,"
        "Payment Format,Is Laundering\n"
        "1,A,2,B,1000,2022/09/01 00:21,ACH,SECRET-LABEL\n",
        encoding="utf-8",
    )

    result = main([
        "analyze", str(source), "--schema", "ibm_aml", "--output", str(output)
    ])

    assert result == 0
    payload = output.read_text(encoding="utf-8")
    assert "Is Laundering" not in payload
    assert "SECRET-LABEL" not in payload
    assert "complete" in capsys.readouterr().out


def test_ibm_aml_schema_fails_closed_without_partial_report(tmp_path, capsys):
    secret = "SECRET-ACCOUNT"
    source = tmp_path / "ibm.csv"
    output = tmp_path / "report.json"
    source.write_text(
        "From Bank,Account,To Bank,Account.1,Amount Paid,Timestamp,Payment Format\n"
        f"1,{secret},2,B,bad,2022-01-01,ACH\n",
        encoding="utf-8",
    )

    result = main([
        "analyze", str(source), "--schema", "ibm_aml", "--output", str(output)
    ])
    captured = capsys.readouterr()

    assert result == 2
    assert captured.err == "error: input could not be processed safely\n"
    assert secret not in captured.out + captured.err
    assert not output.exists()


def test_ibm_aml_schema_rejects_json_input(tmp_path, capsys):
    source = tmp_path / "ibm.json"
    output = tmp_path / "report.json"
    source.write_text("[]", encoding="utf-8")

    assert main([
        "analyze", str(source), "--schema", "ibm_aml", "--output", str(output)
    ]) == 2
    assert "could not be processed safely" in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize("invalid_args", [
    ["benchmark", "--seed", "private-seed-value"],
    ["benchmark", "--unknown-option", "private-option-value"],
])
def test_benchmark_cli_invalid_arguments_fail_closed(
    invalid_args, tmp_path, capsys, monkeypatch
):
    monkeypatch.chdir(tmp_path)

    result = main(invalid_args)
    captured = capsys.readouterr()

    assert result == 2
    assert "private" not in captured.err
    assert "could not be processed safely" in captured.err
    assert list(tmp_path.iterdir()) == []
