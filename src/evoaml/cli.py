"""Command-line interface for the EvoAML research prototype."""

import argparse
import json
from pathlib import Path
import random
import sys

from evoaml.compliance_adapter.bsa_sar_generator import BSASARGenerator
from evoaml.core_engine.graph_tracker import GraphTracker
from evoaml.core_engine.risk_fusion import fuse_risk_score
from evoaml.core_engine.temporal_pattern import TemporalAnalyzer
from evoaml.data_pipeline.ingestor import MultiSourceIngestor


class SafeArgumentParser(argparse.ArgumentParser):
    """Reject invalid arguments without echoing their raw values."""

    def error(self, message):
        raise ValueError("invalid command-line arguments")


def _load_transactions(path):
    suffix = Path(path).suffix.lower()
    ingestor = MultiSourceIngestor()
    if suffix == ".csv":
        return ingestor.ingest_csv_logs(path)
    if suffix == ".json":
        return ingestor.ingest_json_logs(path)
    raise ValueError("input must use .csv or .json")


def _analyze(transactions, min_amount, mode):
    tracker = GraphTracker()
    tracker.ingest_transaction_graph(transactions)
    anomalies = tracker.detect_anomalous_subgraphs(min_amount=min_amount, mode=mode)
    analyzer = TemporalAnalyzer(window_size=10)
    temporal = analyzer.analyze_transactions(transactions, anomalies[0]["entity_id"]) if anomalies else {}
    fused, fusion = fuse_risk_score(anomalies[0]["risk_score"] if anomalies else 0.0, temporal)
    report = BSASARGenerator().export_json_report(anomalies, temporal, fused)
    report["score_components"] = fusion
    report["graph_statistics"] = tracker.get_statistics()
    return report


def _benchmark_transactions(seed, count=100):
    rng = random.Random(seed)
    entities = [f"Entity_{index:03d}" for index in range(1, 21)]
    transactions = []
    for index in range(count):
        sender = rng.choice(entities)
        receiver = rng.choice([entity for entity in entities if entity != sender])
        transactions.append({
            "sender": sender,
            "receiver": receiver,
            "amount": rng.randint(1000, 100000),
            "sector": rng.choice(["Energy", "Finance", "Logistics", "Retail"]),
            "timestamp": f"2024-01-{index % 28 + 1:02d}",
        })
    return transactions


def build_parser():
    parser = SafeArgumentParser(prog="evoaml")
    subparsers = parser.add_subparsers(
        dest="command", required=True, parser_class=SafeArgumentParser
    )

    analyze = subparsers.add_parser("analyze", help="analyze validated CSV or JSON transactions")
    analyze.add_argument("input")
    analyze.add_argument("--min-amount", type=float, default=10000)
    analyze.add_argument("--mode", choices=("standard", "enhanced"), default="standard")
    analyze.add_argument("--output", required=True)

    benchmark = subparsers.add_parser("benchmark", help="run the deterministic synthetic benchmark")
    benchmark.add_argument("--seed", type=int, default=20261205)
    return parser


def main(argv=None):
    try:
        args = build_parser().parse_args(argv)
        if args.command == "analyze":
            report = _analyze(_load_transactions(args.input), args.min_amount, args.mode)
            Path(args.output).write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
            print(json.dumps({"output": str(Path(args.output)), "status": "complete"}, sort_keys=True))
        else:
            report = _analyze(_benchmark_transactions(args.seed), 10000, "standard")
            result = {
                "benchmark": "deterministic-synthetic-v1",
                "seed": args.seed,
                "entities_for_human_review": len(report["anomalies"]),
                "risk_score": report["risk_score"],
                "human_review_required": True,
                "disclaimer": report["disclaimer"],
            }
            print(json.dumps(result, sort_keys=True))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        print("error: input could not be processed safely", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
