"""Run the damage detector on one local photo and time it on this machine's CPU.

    python -m src.damage.predict_cli path\to\photo.jpg
    python -m src.damage.predict_cli path\to\photo.jpg --runs 10

Prints the contract-style JSON for the photo, then the measured seconds per photo (one warm-up run is not counted).
Nothing here is an estimate: the timings are measured on the machine you run it on.
"""
import argparse
import json
import statistics
import time
from pathlib import Path

from . import quality, severity
from .detector import load_detector
from .engine import SCORE_THRESHOLD, DamageEngine


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("photo")
    parser.add_argument("--runs", type=int, default=5, help="timed runs (default 5)")
    args = parser.parse_args()

    data = Path(args.photo).read_bytes()
    t0 = time.perf_counter()
    detector = load_detector()
    detector.warmup()
    print(f"Model loaded and warmed up in {time.perf_counter() - t0:.1f} s")
    engine = DamageEngine(detector, severity.load_thresholds(), quality.load_thresholds(), SCORE_THRESHOLD)

    result = engine.analyse("cli", data)
    times = []
    for _ in range(args.runs):
        t = time.perf_counter()
        engine.analyse("cli", data)
        times.append(time.perf_counter() - t)
    print(json.dumps(engine.respond("cli-1", "cli-app", [result]), indent=2))
    print(f"\nSeconds per photo on this CPU over {args.runs} runs (decode + quality checks + detection): "
          f"median {statistics.median(times):.2f}, min {min(times):.2f}, max {max(times):.2f}")


if __name__ == "__main__":
    main()
