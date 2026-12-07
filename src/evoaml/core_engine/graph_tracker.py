import math
from numbers import Real

import networkx as nx
from evoaml.data_pipeline.graph_builder import HeterogeneousGraphBuilder

class GraphTracker:
    """
    Tracks money flows using graph analysis algorithms.
    Identifies suspicious patterns in transaction networks.
    """
    def __init__(self, model_path=None):
        self.model_path = model_path
        self.graph_builder = HeterogeneousGraphBuilder()
        self.graph = None
        
    def ingest_transaction_graph(self, transactions):
        """Load and process transaction graph."""
        self.graph = self.graph_builder.build_from_transactions(transactions)
        print(f"Loaded graph with {self.graph.number_of_nodes()} nodes and {self.graph.number_of_edges()} edges.")
        return self.graph
    
    def detect_anomalous_subgraphs(self, min_amount=5000, mode="standard"):
        """
        Detect anomalous subgraphs based on structural analysis.
        
        Returns:
            List of suspicious entities with risk scores
        """
        if mode not in {"standard", "enhanced"}:
            raise ValueError("mode must be 'standard' or 'enhanced'")
        if (
            isinstance(min_amount, bool)
            or not isinstance(min_amount, Real)
            or not math.isfinite(float(min_amount))
            or min_amount < 0
        ):
            raise ValueError("min_amount must be a finite non-negative number")
        if not self.graph:
            return []
            
        anomalies = []
        
        # 1. High Degree Nodes (potential hub for layering)
        degree_cent = nx.degree_centrality(self.graph)
        
        # 2. High Volume Edges
        high_value = self.graph_builder.get_high_value_edges(min_amount)
        high_value_nodes = {
            entity
            for edge in high_value
            for entity in (edge["from"], edge["to"])
        }
        
        # 3. PageRank for influence
        try:
            pagerank = nx.pagerank(self.graph, weight='weight')
        except nx.PowerIterationFailedConvergence:
            pagerank = {}

        centrality_threshold = 0.1 if mode == "standard" else 0.05
        influence_threshold = 0.01 if mode == "standard" else 0.005
        degree_threshold = 5 if mode == "standard" else 3
        anomaly_threshold = 0.3 if mode == "standard" else 0.2
        
        # Score each entity
        for node in self.graph.nodes():
            score = 0.0
            factors = []
            
            # Degree factor
            if degree_cent.get(node, 0) > centrality_threshold:
                score += 0.3
                factors.append("High Centrality")
                
            # Influence factor
            if pagerank.get(node, 0) > influence_threshold:
                score += 0.3
                factors.append("High Influence")
                
            # Check incoming/outgoing edge count (not volume)
            in_degree = self.graph.in_degree(node)
            out_degree = self.graph.out_degree(node)
            if in_degree > degree_threshold or out_degree > degree_threshold:
                score += 0.2
                factors.append("High Transaction Volume")

            if node in high_value_nodes:
                score += 0.25 if mode == "standard" else 0.35
                factors.append("High-Amount Edge")

            if mode == "enhanced" and factors:
                score += 0.1
                factors.append("Enhanced Sensitivity")
                
            if score > anomaly_threshold:
                sectors = sorted(self.graph.nodes[node].get("sectors", []))
                primary_sector = self.graph.nodes[node].get("sector", "General")
                anomalies.append({
                    "entity_id": node,
                    "risk_score": min(score, 0.99),
                    "factors": factors,
                    "typology": "Network Centrality Pattern",
                    "sector": primary_sector,
                    "sectors": sectors or [primary_sector],
                })
        
        return sorted(anomalies, key=lambda x: x['risk_score'], reverse=True)
    
    def get_statistics(self):
        """Return graph statistics."""
        if not self.graph:
            return {}
        return self.graph_builder.get_statistics()
