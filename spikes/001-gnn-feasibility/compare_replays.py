#!/usr/bin/env python3
import argparse
import difflib
from pathlib import Path


STABLE_FILES = ("preregistration.json", "public-split-manifest.json", "metrics.json", "rankings.json", "deterministic-hashes.json")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("first")
    parser.add_argument("second")
    args = parser.parse_args()
    for name in STABLE_FILES:
        if (Path(args.first) / name).read_bytes() != (Path(args.second) / name).read_bytes():
            first = (Path(args.first) / name).read_text().splitlines()
            second = (Path(args.second) / name).read_text().splitlines()
            print("\n".join(difflib.unified_diff(first, second, fromfile=f"sealed/{name}", tofile=f"replay/{name}")))
            raise SystemExit(f"stable artifact differs: {name}")
    if (Path(args.first) / "run-provenance.json").read_bytes() == (Path(args.second) / "run-provenance.json").read_bytes():
        raise SystemExit("volatile provenance unexpectedly identical")
    print("stable artifacts are byte-identical; volatile provenance is separate")


if __name__ == "__main__":
    main()
