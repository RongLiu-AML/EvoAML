"""Adapters for user-supplied public AML research datasets."""

import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
import math
import os

import pandas as pd

from evoaml.data_pipeline.validation import validate_transactions


_ENDPOINT_COLUMNS = ("From Bank", "Account", "To Bank", "Account.1")
_FEATURE_COLUMNS = (*_ENDPOINT_COLUMNS, "Timestamp", "Payment Format")
_AMOUNT_COLUMNS = ("Amount Paid", "Amount Received")


def _validate_max_rows(max_rows):
    if max_rows is not None and (
        isinstance(max_rows, bool) or not isinstance(max_rows, int) or max_rows <= 0
    ):
        raise ValueError("max_rows must be a positive integer or None")


def _read_header(file_path):
    if isinstance(file_path, (str, os.PathLike)) and not os.path.exists(file_path):
        raise FileNotFoundError("IBM AML CSV file was not found")
    try:
        with open(file_path, encoding="utf-8-sig", newline="") as source:
            header = next(csv.reader(source, strict=True))
    except StopIteration as exc:
        raise ValueError("IBM AML CSV must include a header") from exc
    except (csv.Error, UnicodeError) as exc:
        raise ValueError("IBM AML CSV could not be parsed") from exc
    if not header:
        raise ValueError("IBM AML CSV must include a header")
    return header


def _require_columns(header, required):
    for column in required:
        if header.count(column) != 1:
            raise ValueError(f"IBM AML CSV requires one {column} column")


def _read_selected_rows(file_path, columns, max_rows):
    try:
        frame = pd.read_csv(
            file_path,
            usecols=list(columns),
            dtype=str,
            keep_default_na=False,
            nrows=max_rows,
        )
    except (OSError, UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise ValueError("IBM AML CSV could not be parsed") from exc
    if frame.empty:
        raise ValueError("IBM AML CSV must include at least one selected row")
    return frame.to_dict("records")


def _required_text(value, field, row_index):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} is required at row {row_index}")
    return value.strip()


def _encode_entity(bank, account, row_index):
    bank = _required_text(bank, "bank", row_index)
    account = _required_text(account, "account", row_index)
    return f"bank:{len(bank)}:{bank}|account:{len(account)}:{account}"


def _parse_amount(value, column, row_index):
    text = _required_text(value, column, row_index)
    try:
        amount = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"{column} must be a valid amount at row {row_index}") from exc
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"{column} must be a valid amount at row {row_index}")
    numeric = float(amount)
    if not math.isfinite(numeric):
        raise ValueError(f"{column} must be a valid amount at row {row_index}")
    return amount, numeric


def _normalize_timestamp(value, row_index):
    text = _required_text(value, "Timestamp", row_index)
    if "/" not in text:
        return text
    for format_string in ("%Y/%m/%d %H:%M", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.strptime(text, format_string).isoformat()
        except ValueError:
            pass
    raise ValueError(f"Timestamp must be valid at row {row_index}")


def adapt_ibm_aml_csv(file_path, max_rows=None):
    """Return validated EvoAML transactions from an IBM AML-layout CSV."""
    _validate_max_rows(max_rows)
    header = _read_header(file_path)
    _require_columns(header, _FEATURE_COLUMNS)
    available_amounts = [column for column in _AMOUNT_COLUMNS if column in header]
    if not available_amounts:
        raise ValueError("IBM AML CSV requires an amount column")
    _require_columns(header, available_amounts)

    columns = (*_FEATURE_COLUMNS, *available_amounts)
    records = _read_selected_rows(file_path, columns, max_rows)
    adapted = []
    preferred_amount = available_amounts[0]
    for index, record in enumerate(records):
        paid_or_received, amount = _parse_amount(
            record.get(preferred_amount), preferred_amount, index
        )
        if len(available_amounts) == 2:
            other, _ = _parse_amount(
                record.get(available_amounts[1]), available_amounts[1], index
            )
            if paid_or_received != other:
                raise ValueError(f"amount columns conflict at row {index}")
        adapted.append(
            {
                "sender": _encode_entity(
                    record.get("From Bank"), record.get("Account"), index
                ),
                "receiver": _encode_entity(
                    record.get("To Bank"), record.get("Account.1"), index
                ),
                "amount": amount,
                "sector": _required_text(
                    record.get("Payment Format"), "Payment Format", index
                ),
                "timestamp": _normalize_timestamp(record.get("Timestamp"), index),
            }
        )
    return validate_transactions(adapted)


def _parse_label(value, row_index):
    text = _required_text(value, "Is Laundering", row_index)
    try:
        label = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Is Laundering must be 0 or 1 at row {row_index}") from exc
    if not label.is_finite() or label not in (Decimal(0), Decimal(1)):
        raise ValueError(f"Is Laundering must be 0 or 1 at row {row_index}")
    return int(label)


def extract_ibm_aml_ground_truth(file_path, max_rows=None):
    """Return bank-qualified entities on positively labeled rows."""
    _validate_max_rows(max_rows)
    header = _read_header(file_path)
    columns = (*_ENDPOINT_COLUMNS, "Is Laundering")
    _require_columns(header, columns)
    records = _read_selected_rows(file_path, columns, max_rows)
    entities = set()
    for index, record in enumerate(records):
        sender = _encode_entity(record.get("From Bank"), record.get("Account"), index)
        receiver = _encode_entity(record.get("To Bank"), record.get("Account.1"), index)
        if _parse_label(record.get("Is Laundering"), index) == 1:
            entities.update((sender, receiver))
    return entities
