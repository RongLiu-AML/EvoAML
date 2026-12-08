import math
from datetime import datetime, timedelta
from numbers import Real

import networkx as nx
import numpy as np
from evoaml.data_pipeline.graph_builder import HeterogeneousGraphBuilder
from evoaml.data_pipeline.validation import validate_transactions

class GraphTracker:
    """
    Tracks money flows using graph analysis algorithms.
    Identifies suspicious patterns in transaction networks.
    """
    def __init__(self, model_path=None):
        self.model_path = model_path
        self.graph_builder = HeterogeneousGraphBuilder()
        self.graph = None
        self.transactions = []
        
    def ingest_transaction_graph(self, transactions):
        """Load and process transaction graph."""
        self.transactions = validate_transactions(transactions)
        self.graph = self.graph_builder.build_from_transactions(self.transactions)
        return self.graph
    
    def detect_anomalous_subgraphs(
        self,
        min_amount=5000,
        mode="standard",
        structuring_range=(8000, 9999),
        structuring_window_days=7,
        structuring_min_count=3,
        max_cycle_expansions=10000,
    ):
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
        if isinstance(max_cycle_expansions, bool) or not isinstance(max_cycle_expansions, int) or max_cycle_expansions <= 0:
            raise ValueError("max_cycle_expansions must be a positive integer")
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

        quantile = 0.9 if mode == "standard" else 0.75
        centrality_threshold = float(np.quantile(list(degree_cent.values()), quantile))
        influence_threshold = float(np.quantile(list(pagerank.values()), quantile)) if pagerank else math.inf
        anomaly_threshold = 0.25 if mode == "standard" else 0.15
        pass_through_threshold = 0.85 if mode == "standard" else 0.75
        cycle_evidence, cycle_search = self._bounded_cycle_evidence(
            max_expansions=max_cycle_expansions
        )
        structuring_evidence = self._structuring_evidence(
            amount_range=structuring_range,
            window_days=structuring_window_days,
            min_count=structuring_min_count,
        )
        
        # Score each entity
        for node in self.graph.nodes():
            score = 0.0
            factors = []
            centrality = float(degree_cent.get(node, 0.0))
            influence = float(pagerank.get(node, 0.0))
            in_degree = self.graph.in_degree(node)
            out_degree = self.graph.out_degree(node)
            maximum_incident_amount = max(
                (
                    float(data.get("weight", 0.0))
                    for source, target, data in self.graph.edges(data=True)
                    if node in (source, target)
                ),
                default=0.0,
            )
            centrality_comparison = ">" if mode == "standard" else ">="
            influence_comparison = ">" if mode == "standard" else ">="
            centrality_triggered = (
                centrality > centrality_threshold
                if mode == "standard"
                else centrality >= centrality_threshold
            )
            influence_triggered = (
                influence > influence_threshold
                if mode == "standard"
                else influence >= influence_threshold
            )
            evidence = {
                "High Centrality": {
                    "actual_value": centrality,
                    "threshold": centrality_threshold,
                    "comparison": centrality_comparison,
                    "triggered": centrality_triggered,
                },
                "High Influence": {
                    "actual_value": influence,
                    "threshold": influence_threshold if math.isfinite(influence_threshold) else None,
                    "comparison": influence_comparison,
                    "triggered": influence_triggered,
                },
                "High Transaction Volume": {
                    "actual_value": {
                        "in_degree": in_degree,
                        "out_degree": out_degree,
                    },
                    "threshold": None,
                    "comparison": "informational only; relative centrality drives scoring",
                    "triggered": False,
                },
                "High-Amount Edge": {
                    "actual_value": maximum_incident_amount,
                    "threshold": float(min_amount),
                    "comparison": ">",
                    "triggered": node in high_value_nodes,
                },
                "relative_thresholds": {
                    "quantile": quantile,
                    "degree_centrality": centrality_threshold,
                    "pagerank": influence_threshold if math.isfinite(influence_threshold) else None,
                },
                "cycle_search": cycle_search,
            }

            if centrality_triggered:
                score += 0.3
                factors.append("High Centrality")

            if influence_triggered:
                score += 0.15
                factors.append("High Influence")

            if evidence["High-Amount Edge"]["triggered"]:
                score += 0.3 if mode == "standard" else 0.35
                factors.append("High-Amount Edge")

            sectors = sorted(self.graph.nodes[node].get("sectors", []))
            incoming = sum(data.get("weight", 0) for _, _, data in self.graph.in_edges(node, data=True))
            outgoing = sum(data.get("weight", 0) for _, _, data in self.graph.out_edges(node, data=True))
            pass_ratio = min(incoming, outgoing) / max(incoming, outgoing) if incoming and outgoing else 0.0
            if len(sectors) >= 2 and pass_ratio >= pass_through_threshold:
                score += 0.35
                factors.append("Cross-Sector Pass-Through")
                evidence["cross_sector_pass_through"] = {
                    "sectors": sectors,
                    "incoming_amount": incoming,
                    "outgoing_amount": outgoing,
                    "pass_through_ratio": round(pass_ratio, 6),
                    "minimum_ratio": pass_through_threshold,
                }

            if node in cycle_evidence:
                score += 0.4
                factors.append("Round-Tripping Cycle")
                evidence["round_tripping"] = cycle_evidence[node]

            if node in structuring_evidence:
                score += 0.4
                factors.append("Structuring Near Threshold")
                evidence["structuring"] = structuring_evidence[node]

            if mode == "enhanced" and factors:
                score += 0.05
                factors.append("Enhanced Sensitivity")
                evidence["Enhanced Sensitivity"] = {
                    "actual_value": len(factors) - 1,
                    "threshold": 1,
                    "comparison": "triggered_signal_count >= threshold",
                    "triggered": True,
                }
                
            if score > anomaly_threshold:
                primary_sector = self.graph.nodes[node].get("sector", "General")
                aml_typologies = [factor for factor in factors if factor in {
                    "Cross-Sector Pass-Through", "Round-Tripping Cycle", "Structuring Near Threshold"
                }]
                anomalies.append({
                    "entity_id": node,
                    "risk_score": min(score, 0.99),
                    "factors": factors,
                    "typology": ", ".join(aml_typologies) or "Relative Network Outlier",
                    "sector": primary_sector,
                    "sectors": sectors or [primary_sector],
                    "evidence": evidence,
                })
        
        return sorted(anomalies, key=lambda x: x['risk_score'], reverse=True)

    def _bounded_cycle_evidence(self, max_expansions=10000):
        """Find directed cycles of length 2-4 with a hard traversal budget."""
        found = {}
        expansions = 0
        truncated = False
        starts = sorted(self.graph.nodes(), key=str)
        for start_index, start in enumerate(starts):
            stack = [(start, [start])]
            while stack:
                current, path = stack.pop()
                neighbors = sorted(self.graph.successors(current), key=str)
                for neighbor_index, neighbor in enumerate(neighbors):
                    expansions += 1
                    if neighbor == start and 2 <= len(path) <= 4:
                        cycle = path + [start]
                        for entity in path:
                            found.setdefault(entity, {"cycle": cycle, "length": len(path)})
                    elif neighbor not in path and len(path) < 4:
                        stack.append((neighbor, path + [neighbor]))
                    if expansions == max_expansions:
                        remaining_neighbor = neighbor_index < len(neighbors) - 1
                        remaining_stack = bool(stack)
                        remaining_start = any(
                            self.graph.out_degree(candidate) > 0
                            for candidate in starts[start_index + 1:]
                        )
                        truncated = remaining_neighbor or remaining_stack or remaining_start
                        break
                if expansions == max_expansions:
                    break
            if expansions == max_expansions:
                break
        return found, {
            "expansions": expansions,
            "maximum_expansions": max_expansions,
            "truncated": truncated,
            "complete": not truncated,
            "cycle_length_range": [2, 4],
        }

    def _structuring_evidence(self, amount_range, window_days, min_count):
        """Return deterministic evidence for repeated near-threshold outflows."""
        low, high = amount_range
        candidates = {}
        for transaction in self.transactions:
            timestamp = transaction.get("timestamp")
            amount = transaction["amount"]
            if timestamp and low <= amount <= high:
                parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                candidates.setdefault(transaction["sender"], []).append((parsed, amount))

        evidence = {}
        for entity, entries in candidates.items():
            entries.sort(key=lambda item: item[0])
            left = 0
            best = []
            for right, (timestamp, _) in enumerate(entries):
                while timestamp - entries[left][0] > timedelta(days=window_days):
                    left += 1
                window = entries[left:right + 1]
                if len(window) > len(best):
                    best = window
            if len(best) >= min_count:
                evidence[entity] = {
                    "count": len(best),
                    "amount_range": [float(low), float(high)],
                    "window_days": window_days,
                    "total_amount": sum(amount for _, amount in best),
                    "first_timestamp": best[0][0].isoformat(),
                    "last_timestamp": best[-1][0].isoformat(),
                }
        return evidence
    
    def get_statistics(self):
        """Return graph statistics."""
        if not self.graph:
            return {}
        return self.graph_builder.get_statistics()
