"""Step 5 (laptop): damage SEVERITY heuristic (minor / moderate / severe).

*** THIS IS A HEURISTIC, NOT A LEARNED OR VALIDATED MODEL. ***
CarDD has no severity labels, so severity cannot be trained or scored. The rule is:

    areaRatio = (box area) / (image area)            # 0-1, same definition as the API contract
    areaRatio <  t1            -> "minor"
    t1 <= areaRatio < t2       -> "moderate"
    areaRatio >= t2            -> "severe"

t1 and t2 are the 33.3rd and 66.7th percentiles (terciles) of the box area ratios of the TRAIN split, so each
severity level covers about one third of the labelled training boxes by construction. They are measured, not
guessed, but the three-way split itself is a design choice. It says "large compared with other damage in this
dataset", not "costly" or "dangerous".

Known limitations (state them in the report):
  * Box area overestimates the damaged area (boxes are looser than masks). Training statistics and inference both
    use box area, so the rule is at least consistent.
  * Camera distance matters: the same dent photographed close up gets a larger ratio than from far away.
  * A windscreen or a flat tyre is naturally a large box, so those classes will mostly come out "severe".
  * Nothing here can be scored against ground truth. Do not report an accuracy for severity.

Run (from ml-services, venv active), after src/damage/coco_to_yolo.py has produced the YOLO labels:
    python -m src.damage.severity
Outputs: src/damage/severity_thresholds.json (the service config, committed),
         reports/damage/severity_distribution.csv and severity_areas.png (for the report).
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from .classes import CLASS_NAMES

LABELS = ("minor", "moderate", "severe")
QUANTILES = (1 / 3, 2 / 3)
DEFAULT_CONFIG = Path(__file__).with_name("severity_thresholds.json")


def load_train_boxes(label_dir) -> tuple[np.ndarray, np.ndarray]:
    """All boxes of a YOLO label folder -> (class ids, area ratios). In YOLO format w and h are already
    fractions of the image, so w * h IS the area ratio."""
    classes, areas = [], []
    for txt in sorted(Path(label_dir).glob("*.txt")):
        for line in txt.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 5:
                classes.append(int(parts[0]))
                areas.append(float(parts[3]) * float(parts[4]))
    return np.array(classes, dtype=int), np.array(areas, dtype=float)


def compute_thresholds(area_ratios, quantiles=QUANTILES) -> tuple[float, float]:
    t1, t2 = (float(q) for q in np.quantile(np.asarray(area_ratios, dtype=float), quantiles))
    return t1, t2


def severity_from_area(area_ratio: float, thresholds: tuple[float, float]) -> str:
    t1, t2 = thresholds
    if area_ratio < t1:
        return LABELS[0]
    return LABELS[1] if area_ratio < t2 else LABELS[2]


def overall_severity(severities: list[str]) -> str:
    """Contract summary.overallSeverity: the highest severity among the detections, 'none' if there are none."""
    if not severities:
        return "none"
    return max(severities, key=LABELS.index)


def load_thresholds(path=DEFAULT_CONFIG) -> tuple[float, float]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Create it with: python -m src.damage.severity")
    data = json.loads(path.read_text(encoding="utf-8"))
    return float(data["minor_below"]), float(data["severe_from"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--labels", default="data/yolo/cardd_det/labels/train", help="YOLO label folder of the TRAIN split")
    parser.add_argument("--config-out", default=str(DEFAULT_CONFIG))
    parser.add_argument("--report-dir", default="reports/damage")
    args = parser.parse_args()

    classes, areas = load_train_boxes(args.labels)
    if len(areas) == 0:
        raise SystemExit(f"No labels found in {args.labels}")
    t1, t2 = compute_thresholds(areas)
    severities = np.array([severity_from_area(a, (t1, t2)) for a in areas])

    pct = {f"p{p}": round(float(np.percentile(areas, p)), 5) for p in (1, 5, 25, 50, 75, 95, 99)}
    config = {
        "NOTE": "HEURISTIC. No severity labels exist in CarDD, so this cannot be scored. See src/damage/severity.py.",
        "rule": "areaRatio = box area / image area; minor if < minor_below; severe if >= severe_from; else moderate",
        "method": "terciles (33.3rd and 66.7th percentile) of TRAIN box area ratios",
        "source": str(args.labels), "n_boxes": int(len(areas)),
        "minor_below": round(t1, 5), "severe_from": round(t2, 5),
        "area_ratio_percentiles": pct, "boxes_covering_whole_image": int((areas >= 0.999).sum()),
    }
    Path(args.config_out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.config_out).write_text(json.dumps(config, indent=2), encoding="utf-8")

    report_dir = Path(args.report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    with open(report_dir / "severity_distribution.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["class", "boxes", *LABELS, "median_areaRatio"])
        for c, name in enumerate(CLASS_NAMES):
            sel = classes == c
            counts = Counter(severities[sel])
            w.writerow([name, int(sel.sum()), *[counts.get(s, 0) for s in LABELS],
                        round(float(np.median(areas[sel])), 5) if sel.any() else ""])
        counts = Counter(severities)
        w.writerow(["all", len(areas), *[counts.get(s, 0) for s in LABELS], round(float(np.median(areas)), 5)])

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.hist(np.log10(np.clip(areas, 1e-5, 1)), bins=60, color="#7aa6c2")
    for t, label in ((t1, "minor | moderate"), (t2, "moderate | severe")):
        ax.axvline(np.log10(t), color="crimson", linestyle="--")
        ax.text(np.log10(t), ax.get_ylim()[1] * 0.92, f" {label}\n areaRatio {t:.4f}", color="crimson", fontsize=8)
    ax.set_xlabel("log10(box area / image area), train split")
    ax.set_ylabel("boxes")
    ax.set_title("Severity heuristic: terciles of the train box-area distribution")
    fig.tight_layout()
    fig.savefig(report_dir / "severity_areas.png", dpi=110)
    plt.close(fig)

    print(f"Train boxes: {len(areas)}   boxes covering the whole image: {config['boxes_covering_whole_image']}")
    print(f"Area ratio percentiles: {pct}")
    print(f"Thresholds: minor if areaRatio < {t1:.5f};  severe if areaRatio >= {t2:.5f};  otherwise moderate")
    print("\nSeverity per class (counts of train boxes):")
    print(f"{'class':14s}{'boxes':>7s}" + "".join(f"{s:>10s}" for s in LABELS))
    for c, name in enumerate(CLASS_NAMES):
        counts = Counter(severities[classes == c])
        print(f"{name:14s}{int((classes == c).sum()):7d}" + "".join(f"{counts.get(s, 0):10d}" for s in LABELS))
    print(f"\nSaved: {args.config_out}, {report_dir / 'severity_distribution.csv'}, {report_dir / 'severity_areas.png'}")
    print("REMINDER: severity is a heuristic and cannot be scored; do not report an accuracy for it.")


if __name__ == "__main__":
    main()
