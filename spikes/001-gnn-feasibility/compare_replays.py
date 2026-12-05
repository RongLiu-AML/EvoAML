#!/usr/bin/env python3
import argparse
import json
from pathlib import Path


STABLE_FILES = ("preregistration.json", "public-split-manifest.json", "metrics.json", "rankings.json", "deterministic-hashes.json")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("first")
    parser.add_argument("second")
    args = parser.parse_args()
    for name in STABLE_FILES:
        if (Path(args.first) / name).read_bytes() != (Path(args.second) / name).read_bytes():
            if name == "preregistration.json":
                first = json.loads((Path(args.first) / name).read_text())
                second = json.loads((Path(args.second) / name).read_text())
                changed = sorted(
                    key for key in set(first) | set(second)
                    if first.get(key) != second.get(key)
                )
                raise SystemExit(f"stable artifact differs: {name}; changed fields={changed}")
            raise SystemExit(f"stable artifact differs: {name}")
    if (Path(args.first) / "run-provenance.json").read_bytes() == (Path(args.second) / "run-provenance.json").read_bytes():
        raise SystemExit("volatile provenance unexpectedly identical")
    print("stable artifacts are byte-identical; volatile provenance is separate")


if __name__ == "__main__":
    main()
