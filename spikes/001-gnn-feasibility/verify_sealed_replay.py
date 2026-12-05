#!/usr/bin/env python3
import importlib.metadata
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
SEALED = ROOT / "artifacts" / "validation"


def main():
    preregistration = json.loads((SEALED / "preregistration.json").read_text(encoding="utf-8"))
    expected = preregistration["dependency_evidence"]
    actual = {
        "python": platform.python_version(),
        "numpy": importlib.metadata.version("numpy"),
        "networkx": importlib.metadata.version("networkx"),
        "pandas": importlib.metadata.version("pandas"),
        "python-dateutil": importlib.metadata.version("python-dateutil"),
        "scipy": importlib.metadata.version("scipy"),
        "tzdata": importlib.metadata.version("tzdata"),
    }
    if actual != expected:
        raise SystemExit(f"sealed replay environment mismatch: expected={expected}, actual={actual}")
    with tempfile.TemporaryDirectory(prefix="m2b-sealed-replay-") as temporary:
        replay = Path(temporary) / "replay"
        subprocess.run([sys.executable, str(ROOT / "run_validation.py"), "--output", str(replay)], check=True)
        subprocess.run([sys.executable, str(ROOT / "compare_replays.py"), str(SEALED), str(replay)], check=True)
    print("sealed Stage 1 artifacts reproduced byte-for-byte")


if __name__ == "__main__":
    main()
