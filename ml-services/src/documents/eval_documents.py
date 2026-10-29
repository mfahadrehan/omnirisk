"""Field-level evaluation of the document service on the synthetic samples.

    python -m src.documents.eval_documents

Runs every file in samples/documents/ground_truth.json through the same code path as the
HTTP service (service.process), compares each field with the ground truth and writes
docs/results/document_extraction_results.md. Every number in that file is produced here;
do not edit it by hand.

Outcome per field:
  correct        value equals the truth
  correct_null   truth is null and the service returned null
  wrong          a value was returned and it is not the truth   <- the dangerous case
  missed         truth exists but the service returned null     <- safe, goes to review
  false_positive truth is null but a value was returned          <- also dangerous
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import re
import statistics
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

from . import fields as fields_mod
from . import reader as reader_mod
from .fields import extract_fields
from .reader import read_document
from .service import REVIEW_THRESHOLD, DocInput, process

FIELDS = ["applicantName", "employer", "monthlyIncome", "monthlyDebtPayments",
          "averageBalance", "documentDate", "employmentStatus"]
MONEY = {"monthlyIncome", "monthlyDebtPayments", "averageBalance"}
TEXT = {"applicantName", "employer"}


def norm_text(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s.lower()).split())


def judge(field: str, expected, got) -> str:
    if expected is None:
        return "correct_null" if got is None else "false_positive"
    if got is None:
        return "missed"
    if field in TEXT:
        ok = norm_text(expected) == norm_text(str(got))
    elif field in MONEY:
        ok = abs(expected - got) <= 1          # 1 rupee tolerance for rounding
    else:
        ok = expected == got
    return "correct" if ok else "wrong"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


def pct(k: int, n: int) -> str:
    return f"{100 * k / n:.1f}%" if n else "n/a"


def evaluate(root: Path) -> list[dict]:
    gt = json.loads((root / "ground_truth.json").read_text(encoding="utf-8"))["documents"]
    rows = []
    for e in gt:
        data = (root / e["file"]).read_bytes()
        t0 = time.perf_counter()
        resp = process("eval", None, [DocInput(e["file"], "UNKNOWN", data)])
        seconds = time.perf_counter() - t0
        got = {k: resp["extracted"][k]["value"] for k in FIELDS}
        outcomes = {k: judge(k, e["fields"][k], got[k]) for k in FIELDS}
        rows.append({
            "file": e["file"], "group": "degraded" if e["degradation"] else "clean",
            "degradation": e["degradation"], "format": e["format"],
            "truthType": e["documentType"], "gotType": resp["documents"][0]["documentType"],
            "ocr": resp["documents"][0]["ocrUsed"], "confidence": resp["confidence"],
            "needsReview": resp["needsReview"], "seconds": seconds,
            "outcomes": outcomes, "expected": e["fields"], "got": got,
            "fieldConf": {k: resp["extracted"][k]["confidence"] for k in FIELDS},
            "warnings": resp["warnings"],
        })
    return rows


def count(rows: list[dict], what: str | None = None, field: str | None = None) -> tuple[int, int]:
    """(# correct incl. correct_null, # judged) for the given rows / field."""
    k = n = 0
    for r in rows:
        for f, o in r["outcomes"].items():
            if field and f != field:
                continue
            n += 1
            k += o in ("correct", "correct_null")
    return k, n


def tally(rows: list[dict]) -> dict[str, int]:
    t = defaultdict(int)
    for r in rows:
        for o in r["outcomes"].values():
            t[o] += 1
    return t


def threshold_comparison(root: Path) -> list[str]:
    gt = [e for e in json.loads((root / "ground_truth.json").read_text(encoding="utf-8"))["documents"]
          if e["format"] != "text_pdf"]
    out = ["| Setting | OCR documents | Fields correct | Wrong values | Mean OCR word confidence |",
           "|---|---:|---:|---:|---:|"]
    for binarize in (False, True):
        k = n = wrong = 0
        confs = []
        for e in gt:
            read = read_document((root / e["file"]).read_bytes(), binarize=binarize)
            res = extract_fields(read)
            confs += [p.quality["meanWordConf"] for p in read.pages if p.ocr_used]
            for f in FIELDS:
                o = judge(f, e["fields"][f], res.fields[f].value)
                n += 1
                k += o in ("correct", "correct_null")
                wrong += o in ("wrong", "false_positive")
        label = "grey image (default)" if not binarize else "Otsu threshold"
        out.append(f"| {label} | {len(gt)} | {k}/{n} | {wrong} | {statistics.fmean(confs):.3f} |")
    return out


def write_report(rows: list[dict], root: Path, out: Path) -> None:
    clean = [r for r in rows if r["group"] == "clean"]
    degraded = [r for r in rows if r["group"] == "degraded"]
    try:
        import pytesseract
        tess = str(pytesseract.get_tesseract_version())
    except Exception:
        tess = "unknown"
    L: list[str] = []
    L.append("# Document extraction results\n")
    L.append(f"Generated by `python -m src.documents.eval_documents` on {date.today().isoformat()} "
             f"(Python {platform.python_version()}, {platform.system()}, Tesseract {tess}). "
             "Do not edit by hand.\n")
    L.append("> **Read this first.** All documents are synthetic: generated by `make_samples.py` from our own "
             "layouts, with invented data. The extraction rules were written while looking at the same layouts, "
             "so these numbers measure whether the mechanism works on known formats. They say nothing about "
             "accuracy on real Pakistani bank statements or slips. The degraded set has only 3 files "
             "(one blur, one rotation, one low-contrast), all made by us.\n")
    L.append(f"Settings: `OCR_PSM`={reader_mod.os.environ.get('OCR_PSM', '6')}, thresholding off, "
             f"MIN_FIELD_CONF={fields_mod.MIN_FIELD_CONF}, review threshold={REVIEW_THRESHOLD} "
             "(all placeholders, not tuned on separate data).\n")

    L.append("## 1. Overall field accuracy, clean vs degraded\n")
    L.append("Accuracy counts a returned value that equals the truth, and a null where the truth is null. "
             "Wilson 95% interval on the field counts (fields within a document are not independent, so the "
             "interval is optimistic).\n")
    L.append("| Set | Documents | Fields | Correct | Accuracy | 95% interval | Wrong value | False positive | Missed (null) | Flagged for review |")
    L.append("|---|---:|---:|---:|---:|---|---:|---:|---:|---:|")
    for name, grp in (("clean", clean), ("degraded", degraded), ("all", rows)):
        k, n = count(grp)
        t = tally(grp)
        lo, hi = wilson(k, n)
        L.append(f"| {name} | {len(grp)} | {n} | {k} | {pct(k, n)} | {100*lo:.0f}% to {100*hi:.0f}% | "
                 f"{t['wrong']} | {t['false_positive']} | {t['missed']} | {sum(r['needsReview'] for r in grp)}/{len(grp)} |")
    L.append("")

    L.append("## 2. Accuracy per field (correct / judged)\n")
    L.append("| Field | Clean | Degraded |")
    L.append("|---|---:|---:|")
    for f in FIELDS:
        kc, nc = count(clean, field=f)
        kd, nd = count(degraded, field=f)
        L.append(f"| {f} | {kc}/{nc} ({pct(kc, nc)}) | {kd}/{nd} ({pct(kd, nd)}) |")
    L.append("")

    L.append("## 3. Per document\n")
    L.append("| File | Type | OCR | Confidence | Needs review | Correct | Wrong | Missed | Seconds |")
    L.append("|---|---|:-:|---:|:-:|---:|---:|---:|---:|")
    for r in rows:
        t = tally([r])
        k, n = count([r])
        L.append(f"| {r['file']} | {r['gotType']} | {'yes' if r['ocr'] else 'no'} | {r['confidence']:.2f} | "
                 f"{'**yes**' if r['needsReview'] else 'no'} | {k}/{n} | {t['wrong'] + t['false_positive']} | "
                 f"{t['missed']} | {r['seconds']:.2f} |")
    L.append("")
    mism = [r for r in rows if r["gotType"] != r["truthType"]]
    L.append(f"Document-type classification: {len(rows) - len(mism)}/{len(rows)} correct"
             + (": " + ", ".join(f"{r['file']} ({r['truthType']} -> {r['gotType']})" for r in mism) if mism else "") + ".\n")

    L.append("## 4. Is the review flag useful?\n")
    flagged = [r for r in rows if r["needsReview"]]
    passed = [r for r in rows if not r["needsReview"]]
    tp, tf = tally(passed), tally(flagged)
    L.append("| Group | Documents | Wrong or false-positive values | Missed (null) values |")
    L.append("|---|---:|---:|---:|")
    L.append(f"| Not flagged (would go straight through) | {len(passed)} | {tp['wrong'] + tp['false_positive']} | {tp['missed']} |")
    L.append(f"| Flagged for human review | {len(flagged)} | {tf['wrong'] + tf['false_positive']} | {tf['missed']} |")
    L.append("")
    L.append("The number that matters is the first row's wrong-value count: errors that would pass without a human.\n")

    problems = [(r, f) for r in rows for f in FIELDS if r["outcomes"][f] in ("wrong", "false_positive", "missed")]
    L.append("## 5. Every wrong, false-positive or missed field\n")
    if problems:
        L.append("| File | Field | Outcome | Truth | Returned | Field confidence |")
        L.append("|---|---|---|---|---|---:|")
        for r, f in problems:
            L.append(f"| {r['file']} | {f} | {r['outcomes'][f]} | {r['expected'][f]} | {r['got'][f]} | {r['fieldConf'][f]} |")
    else:
        L.append("None.")
    L.append("")

    L.append("## 6. Speed (this laptop, CPU only)\n")
    L.append("| Path | Documents | Median seconds | Max seconds |")
    L.append("|---|---:|---:|---:|")
    for label, grp in (("text PDF (no OCR)", [r for r in rows if not r["ocr"]]),
                       ("OCR (scan or image)", [r for r in rows if r["ocr"]])):
        if grp:
            s = [r["seconds"] for r in grp]
            L.append(f"| {label} | {len(grp)} | {statistics.median(s):.2f} | {max(s):.2f} |")
    L.append("\nThe first OCR call may include Tesseract start-up cost. Single run, not averaged.\n")

    L.append("## 7. Thresholding check (OCR documents only)\n")
    L.extend(threshold_comparison(root))
    L.append("\nThis was the open question from Step 2: does an Otsu threshold before OCR help? Decide from this table, not from the earlier sandbox spot check.\n")

    L.append("## 8. Limitations to state in the report\n")
    L.append("- Synthetic documents from our own layouts; real documents will be harder. Treat this as a test of the pipeline, not a benchmark.")
    L.append("- Degraded set is 3 files made by us (blur, 6-degree rotation, low contrast). It cannot support claims about real phone photos.")
    L.append("- Confidence values and thresholds are design constants (see `fields.py`), not calibrated probabilities.")
    L.append("- `employmentStatus` is derived from document type or wording and is a weak signal.")
    L.append("- A document with no loan line gives `monthlyDebtPayments = null`: the service cannot tell 'no debt' from 'not shown'.")
    L.append("- Only one real slip structure (not its data) informed layouts C and D.")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")


def main() -> None:
    repo = Path(__file__).resolve().parents[3]
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=Path, default=Path(__file__).resolve().parents[2] / "samples" / "documents")
    ap.add_argument("--out", type=Path, default=repo / "docs" / "results" / "document_extraction_results.md")
    args = ap.parse_args()
    rows = evaluate(args.samples)
    write_report(rows, args.samples, args.out)
    for r in rows:
        bad = [f for f, o in r["outcomes"].items() if o != "correct" and o != "correct_null"]
        print(f"{r['file']:<44} conf={r['confidence']:<5} review={str(r['needsReview']):<5} "
              f"{'OK' if not bad else 'not-correct: ' + ', '.join(f'{b}={r['outcomes'][b]}' for b in bad)}")
    k, n = count(rows)
    print(f"\n{k}/{n} fields correct overall. Report written to {args.out}")


if __name__ == "__main__":
    main()
