#!/usr/bin/env python3
"""Run the deterministic synthetic AML benchmark."""

from evoaml.benchmarks import run_benchmark


def main():
    report, _, _ = run_benchmark(seed=20261205)
    print("Synthetic AML Benchmark (seed=20261205)")
    print("Metric                         Value")
    print("-----------------------------  --------")
    print(f"Precision@K                    {report['precision_at_k']:.3f}")
    print(f"Recall@K                       {report['recall_at_k']:.3f}")
    print(f"F1                             {report['f1']:.3f}")
    print(f"Random recall baseline         {report['random_recall_baseline']:.3f}")
    for typology, recall in report["per_typology_recall"].items():
        print(f"Recall: {typology:<21} {recall:.3f}")
    print(report["disclaimer"])
    return report


if __name__ == "__main__":
    main()
