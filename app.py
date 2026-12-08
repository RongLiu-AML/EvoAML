import streamlit as st
import pandas as pd
import json

from evoaml.core_engine.graph_tracker import GraphTracker
from evoaml.core_engine.risk_fusion import fuse_risk_score
from evoaml.core_engine.temporal_pattern import TemporalAnalyzer
from evoaml.compliance_adapter.bsa_sar_generator import BSASARGenerator
from evoaml.data_pipeline.ingestor import MultiSourceIngestor
from evoaml.ui_errors import public_analysis_error

st.set_page_config(page_title="EvoAML Dashboard", layout="wide")

st.title("EvoAML Dashboard")
st.markdown("### Research prototype for investigation prioritization")

# Sidebar
st.sidebar.header("Configuration")
detection_mode = st.sidebar.selectbox("Detection Mode", ["Standard", "Enhanced"])
min_amount = st.sidebar.slider("Minimum Transaction Amount ($)", 1000, 50000, 10000)

st.sidebar.markdown("---")
st.sidebar.subheader("Data Input")

# Option 1: Demo data
use_demo = st.sidebar.checkbox("Use Demo Data", value=True)

# Option 2: Upload CSV
uploaded_file = st.sidebar.file_uploader("Or upload transaction CSV", type=['csv'])

DEMO_SEED = 20261205


def generate_demo_data(n=50, seed=DEMO_SEED):
    """Generate synthetic transaction data for demo purposes."""
    import random
    sectors = ['Energy', 'Logistics', 'Manufacturing', 'Finance', 'Retail']
    entities = [f"Entity_{i:03d}" for i in range(1, 21)]
    
    rng = random.Random(seed)
    transactions = []
    for i in range(n):
        sender = rng.choice(entities)
        receiver = rng.choice([e for e in entities if e != sender])
        transactions.append({
            'sender': sender,
            'receiver': receiver,
            'amount': rng.randint(1000, 100000),
            'sector': rng.choice(sectors),
            'timestamp': f"2024-01-{rng.randint(1, 28):02d}"
        })
    return transactions

def load_csv_data(file):
    """Load uploaded CSV data through the shared validated ingestor."""
    return MultiSourceIngestor().ingest_csv_logs(file)

if st.button("Run Full Analysis", type="primary"):
    try:
        # Step 1: Load data
        with st.spinner("Loading transaction data..."):
            if use_demo:
                transactions = generate_demo_data(50)
                data_source = "Demo Data"
            elif uploaded_file is not None:
                transactions = load_csv_data(uploaded_file)
                data_source = uploaded_file.name
            else:
                st.error("Please select demo data or upload a CSV file.")
                st.stop()
        
        # Step 2: Build graph once and retain it in the analysis engine
        with st.spinner("Building transaction graph..."):
            tracker = GraphTracker()
            tracker.ingest_transaction_graph(transactions)
            stats = tracker.get_statistics()
        
        # Step 3: Graph analysis
        with st.spinner("Running graph-based anomaly detection..."):
            anomalies = tracker.detect_anomalous_subgraphs(
                min_amount=min_amount,
                mode=detection_mode.lower(),
            )
        
        # Step 4: Temporal analysis
        with st.spinner("Running temporal behavior analysis..."):
            analyzer = TemporalAnalyzer(window_size=10)
            temporal_results = []
            for anomaly in anomalies[:3]:
                result = analyzer.analyze_transactions(transactions, anomaly['entity_id'])
                temporal_results.append(result)
        
        # Step 5: Generate SAR
        with st.spinner("Generating SAR report..."):
            generator = BSASARGenerator()
            primary_temporal = temporal_results[0] if temporal_results else {}
            graph_score = anomalies[0]["risk_score"] if anomalies else 0.0
            risk_score, fusion = fuse_risk_score(graph_score, primary_temporal)
            report = generator.generate_sar_narrative(
                anomalies[:3], 
                primary_temporal,
                risk_score
            )
            report_json = generator.export_json_report(
                anomalies[:3], primary_temporal, risk_score
            )
            report_json["score_components"] = fusion
    
        # Display results
        st.success(f"Analysis Complete! (Data source: {data_source})")
        
        col1, col2 = st.columns(2)
        with col1:
            st.metric("Total Nodes", stats['nodes'])
            st.metric("Total Edges", stats['edges'])
        with col2:
            st.metric("High Risk Entities", len(anomalies))
            st.metric("Detection Mode", detection_mode)
        
        st.subheader("Top Entities for Human Review")
        st.dataframe(anomalies[:5] if anomalies else [], use_container_width=True)
        
        st.subheader("Investigation Support Summary")
        st.text_area("Prototype Summary", report, height=300)
        st.caption(f"Score components: {fusion}")
        st.download_button(
            "Download JSON investigation summary",
            data=json.dumps(report_json, indent=2, sort_keys=True),
            file_name="evoaml-investigation-summary.json",
            mime="application/json",
        )

        if anomalies:
            selected_id = st.selectbox(
                "Selected entity evidence",
                [item["entity_id"] for item in anomalies[:5]],
            )
            selected = next(item for item in anomalies if item["entity_id"] == selected_id)

            st.markdown("#### Trigger factors and evidence")
            st.caption(
                f"Sectors observed: {', '.join(selected.get('sectors', [])) or 'General'}"
            )
            evidence_rows = []
            for signal, details in selected.get("evidence", {}).items():
                if not isinstance(details, dict):
                    details = {"value": details}
                evidence_rows.append({
                    "entity_id": selected_id,
                    "signal": signal,
                    "actual_value": details.get("actual_value", details),
                    "threshold": details.get("threshold"),
                    "comparison": details.get("comparison", "supporting evidence"),
                    "triggered": details.get("triggered", signal in {
                        "cross_sector_pass_through", "round_tripping", "structuring"
                    }),
                })
            st.dataframe(evidence_rows, use_container_width=True)
            st.markdown("#### Full evidence detail")
            st.json({
                "factors": selected.get("factors", []),
                "sectors": selected.get("sectors", []),
                "evidence": selected.get("evidence", {}),
            })

            st.markdown("#### Observed amount trend")
            observed = pd.DataFrame([
                tx for tx in transactions
                if selected_id in (tx["sender"], tx["receiver"]) and tx.get("timestamp")
            ])
            if observed.empty:
                st.info("Insufficient Data: no timestamped transactions for this entity.")
            else:
                observed["timestamp"] = pd.to_datetime(observed["timestamp"], utc=True)
                trend = observed.groupby(observed["timestamp"].dt.date)["amount"].sum()
                st.line_chart(trend)

            st.markdown("#### 1-hop transaction flow")
            neighbors = pd.DataFrame([
                tx for tx in transactions
                if selected_id in (tx["sender"], tx["receiver"])
            ])
            if neighbors.empty:
                st.info("No 1-hop transactions available.")
            else:
                flow = (
                    neighbors.groupby(["sender", "receiver", "sector"], dropna=False)
                    .agg(total_amount=("amount", "sum"), tx_count=("amount", "size"))
                    .reset_index()
                )
                st.dataframe(
                    flow[["sender", "receiver", "total_amount", "tx_count", "sector"]],
                    use_container_width=True,
                )
        
        st.caption("Research prototype | Not a filing or compliance determination")
        
    except Exception as error:
        st.error(public_analysis_error(error))

else:
    st.info("Click 'Run Full Analysis' to start the detection pipeline.")
    
    st.markdown("---")
    st.subheader("Input Data Format")
    st.markdown("""
    If uploading your own CSV, it must contain at least these columns:
    
    | Column | Type | Description |
    |--------|------|-------------|
    | sender | string | Source entity ID |
    | receiver | string | Destination entity ID |
    | amount | number | Transaction amount |
    | sector | string | (Optional) Industry sector |
    | timestamp | string | (Optional) Transaction date |
    
    **Example:**
    ```csv
    sender,receiver,amount,sector,timestamp
    Entity_001,Entity_002,50000,Energy,2024-01-15
    Entity_003,Entity_001,25000,Finance,2024-01-16
    ```
    """)
