from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from evoaml.core_engine.graph_tracker import GraphTracker
from evoaml.ui_errors import ANALYSIS_ERROR_MESSAGE, public_analysis_error


@pytest.mark.parametrize(
    "sensitive_detail",
    [
        "/private/uploads/customer-transactions.csv",
        "entity_id=ACCOUNT-998877",
        "raw_record={'sender': 'ALICE', 'receiver': 'BOB', 'amount': 50000}",
        "CSV parser failed at secret-token-123",
    ],
)
def test_public_analysis_error_does_not_expose_sensitive_exception_details(
    sensitive_detail,
):
    message = public_analysis_error(ValueError(sensitive_detail))

    assert message == ANALYSIS_ERROR_MESSAGE
    assert sensitive_detail not in message


def test_public_analysis_error_is_fixed_across_exception_types():
    assert public_analysis_error(RuntimeError("internal implementation detail")) == (
        public_analysis_error(OSError("/sensitive/input/path.csv"))
    )


def test_dashboard_does_not_render_sensitive_analysis_exception(monkeypatch):
    sensitive_detail = (
        "/private/uploads/customer.csv entity_id=ACCOUNT-998877 "
        "raw_record={'sender': 'ALICE'}"
    )

    def fail_graph_ingestion(_tracker, _transactions):
        raise ValueError(sensitive_detail)

    monkeypatch.setattr(GraphTracker, "ingest_transaction_graph", fail_graph_ingestion)
    dashboard = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"))

    dashboard.run()
    dashboard.button[0].click().run()

    assert dashboard.exception == []
    assert [error.value for error in dashboard.error] == [ANALYSIS_ERROR_MESSAGE]
    assert sensitive_detail not in dashboard.error[0].value
