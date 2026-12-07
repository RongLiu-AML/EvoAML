"""Presentation-only investigation summary adapter."""


class BSASARGenerator:
    def __init__(self):
        self.template_version = "EvoAML_investigation_summary_v1"

    def generate_sar_narrative(self, graph_anomalies, temporal_shifts, fused_risk_score):
        """
        Format heuristic results as a human-readable investigation summary.
        """
        if not graph_anomalies:
            return "No anomalies detected."

        primary_anomaly = graph_anomalies[0]
        mutation = temporal_shifts.get("mutation_type", "Unknown")
        risk = fused_risk_score

        narrative = "INVESTIGATION SUPPORT SUMMARY\n"
        narrative += "Prototype output; authorized human review required.\n"
        narrative += f"Subject: {primary_anomaly.get('entity_id', 'N/A')}\n"
        narrative += f"Sector: {primary_anomaly.get('sector', 'Financial Services')}\n\n"
        
        narrative += "HEURISTIC SUMMARY:\n"
        narrative += f"The EvoAML prototype ranked graph activity with a demonstration score of {risk}.\n"
        
        narrative += "GRAPH HEURISTICS:\n"
        narrative += f"Typology: {primary_anomaly.get('typology', 'Complex Structuring')}\n"
        narrative += f"Risk Score: {primary_anomaly.get('risk_score', 0.0)}\n\n"
        
        narrative += "TEMPORAL HEURISTICS:\n"
        narrative += f"Behavioral Evolution: {mutation}\n"
        narrative += f"Confidence: {temporal_shifts.get('temporal_confidence', 0.0)}\n\n"
        
        narrative += "REVIEW BOUNDARY:\nThese signals support investigation prioritization only. "
        narrative += "They do not establish suspicious activity or determine whether a SAR should be filed. "
        narrative += "An authorized professional must review source evidence and applicable requirements."
        
        return narrative

    def export_json_report(self, graph_anomalies, temporal_shifts, fused_risk_score):
        """Export a prototype investigation summary; this is not an e-filing format."""
        return {
            "report_type": "investigation_support_summary",
            "generator": "EvoAML",
            "human_review_required": True,
            "disclaimer": (
                "Research prototype for investigation prioritization only; "
                "not a compliance determination, calibrated probability, or filing decision."
            ),
            "risk_score": fused_risk_score,
            "anomalies": graph_anomalies,
            "temporal_analysis": temporal_shifts
        }
