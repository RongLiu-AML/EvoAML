import math

import pytest

from evoaml.data_pipeline.validation import validate_transactions


def valid_transaction(**overrides):
    transaction = {
        "sender": "Entity_A",
        "receiver": "Entity_B",
        "amount": 25,
        "timestamp": "2024-01-01T12:00:00Z",
    }
    transaction.update(overrides)
    return transaction


def test_validation_normalizes_the_minimum_contract():
    result = validate_transactions([valid_transaction(sender=" Entity_A ")])
    assert result[0]["sender"] == "Entity_A"
    assert result[0]["amount"] == 25.0
    assert result[0]["sector"] == "General"


@pytest.mark.parametrize("transactions", [[], None, {}])
def test_validation_rejects_empty_or_non_sequence_data(transactions):
    with pytest.raises(ValueError, match="non-empty sequence"):
        validate_transactions(transactions)


@pytest.mark.parametrize("field", ["sender", "receiver"])
@pytest.mark.parametrize("value", [None, "", "   ", math.nan])
def test_validation_rejects_empty_entities_without_echoing_values(field, value):
    with pytest.raises(ValueError) as error:
        validate_transactions([valid_transaction(**{field: value})])
    assert "Entity_A" not in str(error.value)


@pytest.mark.parametrize(
    "amount", [-1, math.nan, math.inf, -math.inf, "bad", True, False]
)
def test_validation_rejects_invalid_amounts(amount):
    with pytest.raises(ValueError, match="finite non-negative"):
        validate_transactions([valid_transaction(amount=amount)])


@pytest.mark.parametrize("timestamp", ["not-a-date", "2024-99-99", 123])
def test_validation_rejects_invalid_timestamps(timestamp):
    with pytest.raises(ValueError, match="ISO-8601"):
        validate_transactions([valid_transaction(timestamp=timestamp)])
