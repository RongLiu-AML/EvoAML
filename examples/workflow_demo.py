#!/usr/bin/env python3
"""
EvoAML End-to-End Workflow Demo

This script demonstrates the complete EvoAML pipeline:
1. Ingest transaction data
2. Build transaction graph
3. Run graph-based anomaly detection
4. Run temporal behavior analysis
5. Generate SAR report
"""

from evoaml.core_engine.graph_tracker import GraphTracker
from evoaml.core_engine.risk_fusion import fuse_risk_score
from evoaml.core_engine.temporal_pattern import TemporalAnalyzer
from evoaml.compliance_adapter.bsa_sar_generator import BSASARGenerator

DEMO_SEED = 20261205


def generate_synthetic_data(n_transactions=100, seed=DEMO_SEED):
    """Generate synthetic transaction data for demo."""
    import random
    import datetime
    
    sectors = ['Energy', 'Logistics', 'Manufacturing', 'Finance', 'Retail']
    entities = [f"Entity_{i:03d}" for i in range(1, 21)]
    
    rng = random.Random(seed)
    transactions = []
    base_date = datetime.datetime(2024, 1, 1)
    
    for i in range(n_transactions):
        sender = rng.choice(entities)
        receiver = rng.choice([e for e in entities if e != sender])
        
        transactions.append({
            'sender': sender,
            'receiver': receiver,
            'amount': rng.randint(1000, 100000),
            'sector': rng.choice(sectors),
            'timestamp': (base_date + datetime.timedelta(days=rng.randint(0, 180))).isoformat()
        })
    
    return transactions

def main():
    print("=" * 60)
    print("EvoAML Workflow Demo")
    print("=" * 60)
    
    # Step 1: Generate synthetic data
    print("\n[1/5] Generating synthetic transaction data...")
    transactions = generate_synthetic_data(100)
    print(f"      Generated {len(transactions)} transactions")
    
    # Step 2: Build Graph
    print("\n[2/5] Building transaction graph...")
    tracker = GraphTracker()
    graph = tracker.ingest_transaction_graph(transactions)
    stats = tracker.get_statistics()
    print(f"      Graph built: {stats['nodes']} nodes, {stats['edges']} edges")
    
    # Step 3: Graph-based Anomaly Detection
    print("\n[3/5] Running graph-based anomaly detection...")
    anomalies = tracker.detect_anomalous_subgraphs(min_amount=20000, mode="standard")
    print(f"      Detected {len(anomalies)} high-risk entities")
    
    # Step 4: Temporal Analysis
    print("\n[4/5] Running temporal behavior analysis...")
    analyzer = TemporalAnalyzer(window_size=10, zscore_threshold=2.0)
    
    temporal_results = []
    for anomaly in anomalies[:3]:  # Analyze top 3
        result = analyzer.analyze_transactions(transactions, anomaly['entity_id'])
        temporal_results.append(result)
        print(f"      - {result['entity_id']}: {result['mutation_type']} (confidence: {result['temporal_confidence']})")
    
    # Step 5: Generate SAR Report
    print("\n[5/5] Generating SAR report...")
    generator = BSASARGenerator()
    primary_temporal = temporal_results[0] if temporal_results else {}
    graph_score = anomalies[0]["risk_score"] if anomalies else 0.0
    fused_score, fusion = fuse_risk_score(graph_score, primary_temporal)
    print(f"      Heuristic fusion: {fusion}")
    report = generator.generate_sar_narrative(
        anomalies[:3], 
        primary_temporal,
        fused_score,
    )
    
    print("\n" + "=" * 60)
    print("GENERATED SAR REPORT")
    print("=" * 60)
    print(report)
    print("\n" + "=" * 60)
    print("Demo completed successfully!")
    
    return report

if __name__ == "__main__":
    main()
