"""Ask the REAL default-risk service (port 8003) which applicant profiles it rates as riskiest,
to find real inputs for a REJECT demo. Nothing is invented: every number printed is the service's answer.

Usage (repo root, default-risk service running):
    .\\ml-services\\.venv\\Scripts\\python.exe scripts\\probe_reject.py

Writes docs/results/reject_probe.csv. The grid is a set of plausible profiles chosen by us, not data.
The "estimated score" column applies the documented decision rules (contract 0.7 / PROJECT_STATUS section 4)
to a heavy-damage case (severe, 8 items = +15 +4) and is only a guide: the real run decides.
"""
import csv
import itertools
import sys
from pathlib import Path

import requests

URL = "http://127.0.0.1:8003/v1/default-risk/predict"
OUT = Path(__file__).resolve().parent.parent / "docs" / "results" / "reject_probe.csv"

AGES = [21, 35, 50]
EMPLOYMENT = ["SALARIED", "SELF_EMPLOYED", "OTHER"]
CREDIT_SCORES = [0, 300, 710]          # 0 = no bureau history
ACTIVE_LOANS = [0, 3]
DELINQUENT = [0, 3]
HISTORY_MONTHS = [0, 48]
LTVS = [0.6, 0.9]


def ltv_points(ltv: float) -> int:
    return 5 if 0.8 <= ltv < 1.0 else 0   # documented band; 0.6-0.8 adds nothing


rows = []
combos = list(itertools.product(AGES, EMPLOYMENT, CREDIT_SCORES, ACTIVE_LOANS, DELINQUENT, HISTORY_MONTHS, LTVS))
print(f"asking the service about {len(combos)} profiles ...")
session = requests.Session()
for n, (age, emp, cs, loans, delq, hist, ltv) in enumerate(combos, 1):
    body = {
        "requestId": f"probe-{n}", "applicationId": "probe",
        "features": {"loanToValue": ltv, "applicantAge": age, "employmentType": emp, "creditScore": cs,
                     "activeLoanCount": loans, "delinquentAccountCount": delq, "creditHistoryMonths": hist},
    }
    try:
        r = session.post(URL, json=body, timeout=30)
        j = r.json()
    except Exception as e:
        sys.exit(f"request failed at profile {n}: {e}")
    if r.status_code != 200:
        sys.exit(f"HTTP {r.status_code} at profile {n}: {j}")
    p = j["defaultProbability"]
    warns = j.get("warnings", [])
    inside = not any(w.startswith("feature_out_of_range") for w in warns)
    est = round(p / 0.50 * 100 + 15 + 4 + ltv_points(ltv), 1)
    rows.append({"age": age, "employment": emp, "creditScore": cs, "activeLoans": loans, "delinquent": delq,
                 "historyMonths": hist, "loanToValue": ltv, "defaultProbability": p, "riskBand": j["riskBand"],
                 "confidence": j["confidence"], "inTrainingRange": inside, "warnings": ";".join(warns),
                 "estimatedScoreHeavyDamage": est})
    if n % 100 == 0:
        print(f"  {n}/{len(combos)}", flush=True)

OUT.parent.mkdir(parents=True, exist_ok=True)
with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)


def show(title, items):
    print(f"\n{title}")
    print("  prob    band    conf  estScore  age emp            score loans delq hist  ltv  warnings")
    for r in items[:8]:
        print(f"  {r['defaultProbability']:.4f}  {r['riskBand']:<6}  {r['confidence']:<4}  {r['estimatedScoreHeavyDamage']:<8}  "
              f"{r['age']:<3} {r['employment']:<13}  {r['creditScore']:<5} {r['activeLoans']:<5} {r['delinquent']:<4} {r['historyMonths']:<4} "
              f"{r['loanToValue']:<4} {r['warnings'] or '-'}")


eligible = sorted([r for r in rows if r["inTrainingRange"] and r["confidence"] >= 0.6], key=lambda r: -r["defaultProbability"])
overall = sorted(rows, key=lambda r: -r["defaultProbability"])
print(f"\nprobabilities seen: min {min(r['defaultProbability'] for r in rows):.4f}, max {overall[0]['defaultProbability']:.4f}")
print(f"profiles inside the training range with confidence >= 0.6: {len(eligible)} of {len(rows)}")
show("highest probabilities that stay inside the training ranges (can avoid a review gate):", eligible)
show("highest overall (may sit outside the training range):", overall)
print(f"\nfull table: {OUT}")
