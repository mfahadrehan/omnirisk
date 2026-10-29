"""Polite scraper for ONE source: PakWheels used-car search pages (Day 6, step 1).

Rules this script follows:
  * reads robots.txt before every request and skips anything it disallows;
  * waits at least MIN_DELAY seconds (plus jitter) between requests, more if
    robots.txt asks for a longer Crawl-delay;
  * identifies itself honestly (no browser disguise, no anti-bot bypass);
  * stops at the first 403/429/503 or captcha page instead of retrying;
  * collects a small sample only (MAX_PAGES), for a university project.

Check the site's terms of use yourself before running it (see --check).

Modes:
  python -m src.market.scrape_listings --check             robots.txt verdict only
  python -m src.market.scrape_listings --inspect           fetch page 1, save HTML, show what parsed
  python -m src.market.scrape_listings --run               full polite run -> data/processed/market_sample.csv
  python -m src.market.scrape_listings --from-html FILE    parse a page you saved from your browser
  python -m src.market.scrape_listings --validate CSV      check any sample CSV (scraped or hand-made)
"""
from __future__ import annotations

import argparse
import csv
import os
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib import robotparser
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]          # ml-services/
OUT_CSV = ROOT / "data" / "processed" / "market_sample.csv"
RAW_DIR = ROOT / "data" / "raw" / "market"

BASE = "https://www.pakwheels.com"
SEARCH_PATH = "/used-cars/search/-/"
CONTACT = os.environ.get("SCRAPER_CONTACT", "set-SCRAPER_CONTACT-env-var")
USER_AGENT = f"OmniRiskStudentProject/0.1 (university project; contact: {CONTACT})"

MIN_DELAY = 6.0          # seconds between requests (jitter is added on top)
MAX_PAGES = 15           # hard cap; page size is not assumed
TIMEOUT = 20
COLUMNS = ["make", "model", "variant", "year", "mileage_km", "price_pkr",
           "city", "listing_id", "source", "scraped_at", "url"]
MULTIWORD_MAKES = {"land-rover", "mercedes-benz", "rolls-royce", "alfa-romeo",
                   "aston-martin"}


class Blocked(RuntimeError):
    """Raised when the site refuses us; we stop instead of retrying."""


# ---------------------------------------------------------------- parsing
def parse_price_pkr(text: str) -> int | None:
    """'PKR 63.5 lacs' -> 6_350_000; 'PKR 1.2 crore' -> 12_000_000; 'PKR 850,000' -> 850000."""
    m = re.search(r"([\d][\d,]*\.?\d*)\s*(lacs?|lakhs?|crores?|crore)?", text, re.I)
    if not m:
        return None
    try:
        value = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    unit = (m.group(2) or "").lower()
    if unit.startswith(("lac", "lakh")):
        value *= 100_000
    elif unit.startswith("crore"):
        value *= 10_000_000
    return int(round(value))


def parse_mileage_km(text: str) -> int | None:
    m = re.search(r"([\d][\d,]*)\s*km", text, re.I)
    return int(m.group(1).replace(",", "")) if m else None


_SLUG = re.compile(r"/used-cars/(?P<name>[a-z0-9-]+?)-(?P<year>(?:19|20)\d{2})"
                   r"-for-sale-in-(?P<city>[a-z0-9-]+?)-(?P<id>\d+)/?$")


def parse_slug(href: str) -> dict | None:
    """Listing URLs look like /used-cars/toyota-corolla-2020-for-sale-in-lahore-11542999"""
    m = _SLUG.search(href.split("?")[0])
    if not m:
        return None
    name = m["name"]
    make = None
    for mk in MULTIWORD_MAKES:
        if name.startswith(mk + "-"):
            make, rest = mk, name[len(mk) + 1:]
            break
    if make is None:
        make, _, rest = name.partition("-")
    model, _, variant = rest.partition("-")
    return {"make": make.replace("-", " ").title(), "model": model.replace("-", " ").title(),
            "variant": variant.replace("-", " ").title(), "year": int(m["year"]),
            "city": m["city"].replace("-", " ").title(), "listing_id": m["id"]}


CARD_SELECTORS = ["li.classified-listing", "div.classified-listing", "[data-listing-id]"]


def parse_page(html: str, source_url: str = BASE + SEARCH_PATH) -> list[dict]:
    """Extract listing rows from one search-results page.

    SIMPLIFIED / UNVERIFIED: card selectors are best guesses. Identity fields come
    from the listing URL slug (robust); price and mileage come from the card text.
    If --inspect shows 0 cards, adjust CARD_SELECTORS against the saved HTML.
    """
    soup = BeautifulSoup(html, "html.parser")
    cards = []
    for sel in CARD_SELECTORS:
        cards = soup.select(sel)
        if cards:
            break
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows, seen = [], set()
    for card in cards:
        link = next((a for a in card.find_all("a", href=True)
                     if parse_slug(a["href"])), None)
        if link is None:
            continue
        info = parse_slug(link["href"])
        text = card.get_text(" ", strip=True)
        pm = re.search(r"PKR\s*([\d][\d,]*\.?\d*\s*(?:lacs?|lakhs?|crores?)?)", text, re.I)
        price = parse_price_pkr(pm.group(1)) if pm else None
        if info["listing_id"] in seen or price is None:
            continue
        seen.add(info["listing_id"])
        rows.append({**info, "mileage_km": parse_mileage_km(text), "price_pkr": price,
                     "source": "pakwheels", "scraped_at": now,
                     "url": urljoin(BASE, link["href"].split("?")[0])})
    return rows


def sane(row: dict) -> bool:
    return (1990 <= row["year"] <= datetime.now().year + 1
            and 100_000 <= row["price_pkr"] <= 500_000_000
            and (row["mileage_km"] is None or 0 <= row["mileage_km"] <= 1_000_000))


# ---------------------------------------------------------------- politeness
def load_robots(session: requests.Session) -> robotparser.RobotFileParser:
    r = session.get(BASE + "/robots.txt", timeout=TIMEOUT)
    if r.status_code != 200:
        raise Blocked(f"robots.txt returned HTTP {r.status_code}; not scraping without it")
    rp = robotparser.RobotFileParser()
    rp.parse(r.text.splitlines())
    return rp


def polite_get(session, rp, url: str, delay: float) -> str:
    if not rp.can_fetch(USER_AGENT, url):
        raise Blocked(f"robots.txt disallows {url}")
    r = session.get(url, timeout=TIMEOUT)
    if r.status_code in (403, 429, 503):
        raise Blocked(f"HTTP {r.status_code} on {url}: the site is refusing us, stopping")
    r.raise_for_status()
    if re.search(r"captcha|are you a robot|access denied", r.text[:5000], re.I):
        raise Blocked("captcha / challenge page detected, stopping")
    time.sleep(delay + random.uniform(0, 2))
    return r.text


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en"})
    return s


def effective_delay(rp) -> float:
    cd = rp.crawl_delay(USER_AGENT)
    return max(MIN_DELAY, float(cd)) if cd else MIN_DELAY


# ---------------------------------------------------------------- csv helpers
def write_csv(rows: list[dict], path: Path = OUT_CSV) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") if r.get(c) is not None else "" for c in COLUMNS})


def validate_csv(path: Path) -> list[str]:
    """Works for scraped AND hand-made files. Returns a list of problems (empty = ok)."""
    problems = []
    with path.open(newline="", encoding="utf-8") as f:
        rd = csv.DictReader(f)
        missing = {"make", "model", "year", "price_pkr", "source"} - set(rd.fieldnames or [])
        if missing:
            return [f"missing columns: {sorted(missing)}"]
        for i, r in enumerate(rd, start=2):
            try:
                y, p = int(r["year"]), int(float(r["price_pkr"]))
                if not (1990 <= y <= datetime.now().year + 1):
                    problems.append(f"line {i}: year {y} out of range")
                if not (100_000 <= p <= 500_000_000):
                    problems.append(f"line {i}: price {p} out of range")
                if r.get("mileage_km") not in (None, ""):
                    km = int(float(r["mileage_km"]))
                    if not (0 <= km <= 1_000_000):
                        problems.append(f"line {i}: mileage {km} out of range")
            except ValueError:
                problems.append(f"line {i}: non-numeric year/price/mileage")
            if not (r.get("make") and r.get("model")):
                problems.append(f"line {i}: make/model empty")
    return problems


def summarize(path: Path) -> None:
    from collections import Counter
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    print(f"{len(rows)} rows; sources: {dict(Counter(r['source'] for r in rows))}")
    for (mk, md), n in Counter((r["make"], r["model"]) for r in rows).most_common(15):
        print(f"  {mk} {md}: {n}")


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="only report what robots.txt says")
    g.add_argument("--inspect", action="store_true", help="fetch page 1, save HTML, show parse result")
    g.add_argument("--run", action="store_true", help="full polite run")
    g.add_argument("--from-html", metavar="FILE", help="parse a saved page, no network")
    g.add_argument("--validate", metavar="CSV", help="validate and summarise a sample CSV")
    ap.add_argument("--pages", type=int, default=MAX_PAGES)
    a = ap.parse_args()

    if a.validate:
        probs = validate_csv(Path(a.validate))
        print("OK" if not probs else "\n".join(probs))
        if not probs:
            summarize(Path(a.validate))
        return 1 if probs else 0

    if a.from_html:
        rows = [r for r in parse_page(Path(a.from_html).read_text(encoding="utf-8")) if sane(r)]
        write_csv(rows)
        print(f"parsed {len(rows)} rows -> {OUT_CSV}")
        return 0

    s = make_session()
    try:
        rp = load_robots(s)
        url1 = BASE + SEARCH_PATH
        allowed = rp.can_fetch(USER_AGENT, url1)
        print(f"robots.txt: search path allowed for our agent = {allowed}; "
              f"crawl-delay = {rp.crawl_delay(USER_AGENT)}; using delay {effective_delay(rp)}s")
        if a.check:
            print("Now read the site's terms of use yourself. Robots.txt is not the terms.")
            return 0 if allowed else 1
        if a.inspect:
            html = polite_get(s, rp, url1, effective_delay(rp))
            RAW_DIR.mkdir(parents=True, exist_ok=True)
            (RAW_DIR / "page1.html").write_text(html, encoding="utf-8")
            rows = parse_page(html)
            print(f"saved {RAW_DIR / 'page1.html'}; parsed {len(rows)} rows")
            for r in rows[:5]:
                print(r)
            return 0
        # full run
        rows, ids = [], set()
        for page in range(1, a.pages + 1):
            html = polite_get(s, rp, f"{url1}?page={page}", effective_delay(rp))
            got = [r for r in parse_page(html) if sane(r) and r["listing_id"] not in ids]
            if not got:
                print(f"page {page}: nothing new, stopping")
                break
            ids.update(r["listing_id"] for r in got)
            rows += got
            print(f"page {page}: +{len(got)} (total {len(rows)})")
            write_csv(rows)                      # save as we go
    except Blocked as e:
        print(f"STOPPED: {e}\nUse the hand-made CSV fallback (see the template).")
        return 2
    print(f"done: {len(rows)} rows -> {OUT_CSV}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
