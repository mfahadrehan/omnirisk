"""Load repair_costs_seed.csv into the RepairCost table (PostgreSQL).

Default: insert missing rows only. Costs already in the database are never
overwritten, so re-running is safe.
--update: overwrite existing rows with the CSV values.

Run from ml-services:  python src\\market\\seed_repair_costs.py
"""
import argparse
import csv
import os
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg

HERE = Path(__file__).resolve().parent
CSV_PATH = HERE / "repair_costs_seed.csv"
BACKEND_ENV = HERE.parents[2] / "backend" / ".env"  # omnirisk/backend/.env

INSERT_SQL = (
    'INSERT INTO "RepairCost" '
    '("id","label","severity","costPkr","source","isIllustrative","updatedAt") '
    "VALUES (%s,%s,%s,%s,%s,%s,now()) "
)
ON_CONFLICT_SKIP = 'ON CONFLICT ("label","severity") DO NOTHING'
ON_CONFLICT_UPDATE = (
    'ON CONFLICT ("label","severity") DO UPDATE SET '
    '"costPkr"=EXCLUDED."costPkr","source"=EXCLUDED."source",'
    '"isIllustrative"=EXCLUDED."isIllustrative","updatedAt"=now()'
)


def get_database_url() -> str:
    """DATABASE_URL from the environment, else from backend/.env.

    Prisma URLs end in ?schema=public, which psycopg rejects, so the query
    string is removed. The URL (it contains the password) is never printed.
    """
    url = os.environ.get("DATABASE_URL")
    if not url and BACKEND_ENV.exists():
        for line in BACKEND_ENV.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("DATABASE_URL="):
                url = line.split("=", 1)[1].strip().strip('"').strip("'")
                break
    if not url:
        sys.exit("DATABASE_URL not found (set it, or add it to backend/.env)")
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path, "", ""))


def read_rows():
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            yield (
                str(uuid.uuid4()),  # Prisma generates uuids client-side, so we do too
                r["label"].strip(),
                r["severity"].strip(),
                int(r["costPkr"]) if r["costPkr"].strip() else None,
                r["source"].strip() or None,
                r["isIllustrative"].strip().lower() == "true",
            )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true",
                    help="overwrite existing rows with the CSV values")
    args = ap.parse_args()

    sql = INSERT_SQL + (ON_CONFLICT_UPDATE if args.update else ON_CONFLICT_SKIP)
    rows = list(read_rows())
    changed = 0
    with psycopg.connect(get_database_url()) as conn:
        with conn.cursor() as cur:
            for row in rows:
                cur.execute(sql, row)
                changed += cur.rowcount
            cur.execute('SELECT count(*) FROM "RepairCost"')
            total = cur.fetchone()[0]
    print(f"CSV rows: {len(rows)} | inserted/updated: {changed} | rows in table: {total}")


if __name__ == "__main__":
    main()
