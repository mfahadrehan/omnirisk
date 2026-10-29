"""Repair-cost lookup (Day 6, step 3-4). Source of truth: PostgreSQL table "RepairCost".

Read-only. If the database cannot be reached, falls back to repair_costs_seed.csv
(same numbers, same columns) and the caller adds the warning `repair_costs_from_csv_fallback`.
A missing row or an empty costPkr is returned as None: no cost is ever invented.
"""
from __future__ import annotations

import csv
import os
from pathlib import Path

CSV_PATH = Path(__file__).with_name("repair_costs_seed.csv")
ENV_PATH = Path(__file__).resolve().parents[3] / "backend" / ".env"   # omnirisk/backend/.env


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url and ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            if line.startswith("DATABASE_URL="):
                url = line.split("=", 1)[1].strip().strip('"').strip("'")
                break
    if not url:
        raise RuntimeError("DATABASE_URL not found")
    return url.split("?")[0]            # psycopg rejects Prisma's ?schema=public


def _from_db() -> dict:
    import psycopg                       # imported here so tests need no database
    out = {}
    with psycopg.connect(_database_url(), connect_timeout=3) as conn, conn.cursor() as cur:
        cur.execute('SELECT label, severity, "costPkr", source, "isIllustrative" FROM "RepairCost"')
        for label, sev, cost, src, ill in cur.fetchall():
            out[(label, sev)] = (None if cost is None else int(cost), src, bool(ill))
    return out


def _from_csv() -> dict:
    out = {}
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cost = r["costPkr"].strip()
            out[(r["label"], r["severity"])] = (int(cost) if cost else None, r["source"],
                                                r["isIllustrative"].strip().lower() == "true")
    return out


def load_repair_costs() -> tuple[dict, str]:
    """Returns ({(label, severity): (costPkr|None, source, isIllustrative)}, origin) with origin 'db' or 'csv'."""
    try:
        table = _from_db()
        if table:
            return table, "db"
    except Exception:
        pass
    return _from_csv(), "csv"


def price_damage(damage: list[dict], table: dict) -> tuple[list[dict], list[dict]]:
    """Price by label + severity (part is ignored: the damage service emits part=null)."""
    breakdown, unmapped = [], []
    for d in damage:
        cost, _src, ill = table.get((d["label"], d["severity"]), (None, None, True))
        item = {"label": d["label"], "part": d.get("part"), "severity": d["severity"]}
        if cost is None:
            unmapped.append(item)
        else:
            breakdown.append({**item, "cost": cost, "isIllustrative": ill})
    return breakdown, unmapped
