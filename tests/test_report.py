from evoaml.compliance_adapter.bsa_sar_generator import BSASARGenerator


def test_no_anomalies_has_a_safe_result():
    assert BSASARGenerator().generate_sar_narrative([], {}, 0) == "No anomalies detected."


def test_summary_requires_human_review_and_makes_no_filing_recommendation():
    anomalies = [{"entity_id": "Entity_A", "risk_score": 0.6, "typology": "Heuristic"}]
    report = BSASARGenerator().generate_sar_narrative(anomalies, {}, 0.5)
    assert "authorized human review required" in report
    assert "do not establish suspicious activity" in report
    assert "Recommended for filing" not in report
    assert "SUSPICIOUS ACTIVITY REPORT" not in report

    exported = BSASARGenerator().export_json_report(anomalies, {}, 0.5)
    assert exported["report_type"] == "investigation_support_summary"
    assert exported["human_review_required"] is True
