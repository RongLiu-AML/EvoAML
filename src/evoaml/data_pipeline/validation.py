"""Validation for the minimum transaction contract supported by the prototype."""

from datetime import date, datetime
import math
from numbers import Real


def _validate_entity(value, field_name):
    if value is None or not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _validate_amount(value):
    if isinstance(value, bool):
        raise ValueError("amount must be a finite non-negative number")
    if not isinstance(value, Real):
        try:
            value = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("amount must be a finite non-negative number") from exc
    amount = float(value)
    if not math.isfinite(amount) or amount < 0:
        raise ValueError("amount must be a finite non-negative number")
    return amount


def _validate_timestamp(value):
    if value is None or value == "":
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if not isinstance(value, str):
        raise ValueError("timestamp must be a valid ISO-8601 value")
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be a valid ISO-8601 value") from exc
    return value


def validate_transactions(transactions):
    """Return normalized copies of valid transaction records.

    Errors intentionally identify only the field and record position, not the
    supplied value, so expected validation failures do not echo identifiers.
    """
    if not isinstance(transactions, (list, tuple)) or not transactions:
        raise ValueError("transactions must be a non-empty sequence")

    normalized = []
    for index, record in enumerate(transactions):
        if not isinstance(record, dict):
            raise ValueError(f"transaction {index} must be an object")
        sender = record.get("sender", record.get("from"))
        receiver = record.get("receiver", record.get("to"))
        try:
            clean_record = dict(record)
            clean_record["sender"] = _validate_entity(sender, "sender")
            clean_record["receiver"] = _validate_entity(receiver, "receiver")
            clean_record["amount"] = _validate_amount(record.get("amount"))
            clean_record["timestamp"] = _validate_timestamp(record.get("timestamp"))
            clean_record.setdefault("sector", "General")
        except ValueError as exc:
            raise ValueError(f"transaction {index}: {exc}") from exc
        normalized.append(clean_record)
    return normalized
