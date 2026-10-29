"""Rule-based field extraction on top of reader.py (regex + position-aware cells).

Fields: applicantName, employer, monthlyIncome, monthlyDebtPayments, averageBalance,
documentDate, employmentStatus (+ debtToIncomeRatio). Not found, or evidence too weak
=> value None, confidence None (contract convention) and a warning code.

HONESTY NOTES
- Every BASE confidence below is a design constant, not a measured probability.
  field confidence = BASE[rule] x (lowest OCR confidence among the cells it came from).
- Below MIN_FIELD_CONF a field is returned as null rather than guessed.
- Rules were written against our synthetic layouts A-D plus the structure of one real
  company slip. They are NOT validated on real Pakistani documents.

CLI:  python -m src.documents.fields samples/documents/clean/salary_slip_05.pdf
"""
from __future__ import annotations

import calendar
import re
import statistics
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Optional

from .reader import Line, ReadResult, read_document

MIN_FIELD_CONF = 0.50
NAME_MISSING_CAP = 0.50     # overall confidence cap when no applicant name was found
COMPONENT_MISMATCH_CAP = 0.40
MULTIPLE_CANDIDATES_FACTOR = 0.85

BASE = {
    "name_label": 0.90, "name_letter": 0.85,
    "income_gross": 0.90, "income_present": 0.80, "income_total_payments": 0.55,
    "income_net": 0.45, "income_letter": 0.85, "income_bank_credit": 0.70,
    "debt_label": 0.85, "debt_bank": 0.75,
    "avg_label": 0.90, "avg_derived": 0.70,
    "date_label": 0.90, "date_bare": 0.80, "date_derived": 0.60,
    "employer_title": 0.80, "employer_letter": 0.85, "employer_bank": 0.60,
    "status_label": 0.85, "status_text": 0.80, "status_doc": 0.70, "status_bank": 0.60,
}

# ----------------------------------------------------------------------------------
# data classes
# ----------------------------------------------------------------------------------
@dataclass
class Field:
    value: Any = None
    confidence: Optional[float] = None
    page: Optional[int] = None
    evidence: Optional[str] = None   # what the rule matched; for debugging and the viva

    @property
    def found(self) -> bool:
        return self.value is not None


NULL = Field()


@dataclass
class ExtractionResult:
    document_type: str
    fields: dict[str, Field]
    debt_to_income: Optional[float]
    confidence: float
    warnings: list[str]
    pages: int
    ocr_used: bool


# ----------------------------------------------------------------------------------
# parsing helpers
# ----------------------------------------------------------------------------------
_AMOUNT = re.compile(r"^(?:PKR|Rs\.?)?\s*(\d[\d,.]*)\s*(?:/-)?$", re.I)
_DATE_LIKE = re.compile(r"^\d{1,2}[./-]\d{1,2}[./-]\d{2,4}$")


def parse_amount(text: str) -> Optional[int]:
    """'PKR 59,100' / '145,000.00' / '59.100' (OCR dot for comma) / '320,000/-' -> int rupees."""
    m = _AMOUNT.match(text.strip())
    if not m or _DATE_LIKE.match(m.group(1)):
        return None
    s = m.group(1)
    if re.search(r"[.,]\d{2}$", s):          # drop decimals such as .00
        s = s[:-3]
    digits = re.sub(r"[.,]", "", s)
    return int(digits) if digits else None


_MONTHS = {name[:3].lower(): i for i, name in enumerate(calendar.month_name) if name}


def _mk(y: int, mo: int, d: int) -> Optional[date]:
    try:
        return date(y, mo, d) if 2000 <= y <= 2100 else None
    except ValueError:
        return None


def parse_date(text: str) -> Optional[date]:
    t = text.strip()
    if m := re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t):
        return _mk(int(m[1]), int(m[2]), int(m[3]))
    if m := re.search(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b", t):      # day first
        return _mk(int(m[3]), int(m[2]), int(m[1]))
    if m := re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})\b", t):
        mo = _MONTHS.get(m[2][:3].lower())
        return _mk(int(m[3]), mo, int(m[1])) if mo else None
    if m := re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})\b", t):
        mo = _MONTHS.get(m[1][:3].lower())
        return _mk(int(m[3]), mo, int(m[2])) if mo else None
    return None


def parse_period_end(text: str) -> Optional[date]:
    """'For the month of July, 2026' / 'M/O July, 2026' -> last day of that month."""
    m = re.search(r"(?:month\s+of|m/o|pay\s+period\s*:?)\s*([A-Za-z]{3,9})\.?,?\s*(\d{4})", text, re.I)
    if not m:
        return None
    mo = _MONTHS.get(m[1][:3].lower())
    if not mo or not (2000 <= int(m[2]) <= 2100):
        return None
    return date(int(m[2]), mo, calendar.monthrange(int(m[2]), mo)[1])


# ----------------------------------------------------------------------------------
# context shared by the rules
# ----------------------------------------------------------------------------------
class Ctx:
    def __init__(self, read: ReadResult, type_hint: Optional[str]):
        self.read = read
        self.lines: list[Line] = [ln for p in read.pages for ln in p.lines]
        self.text = "\n".join(ln.text for ln in self.lines)
        self.flat = " ".join(ln.text for ln in self.lines)
        self.warnings: list[str] = list(read.warnings)
        self.doc_type = self._classify(type_hint)

    def _classify(self, hint: Optional[str]) -> str:
        t = self.flat.lower()
        score = {
            "SALARY_SLIP": sum(k in t for k in ("salary slip", "payslip", "pay slip", "net pay", "gross salary", "total deductions")),
            "BANK_STATEMENT": sum(k in t for k in ("account statement", "statement of account", "opening balance", "closing balance", "debit")),
            "INCOME_LETTER": sum(k in t for k in ("to whom it may concern", "this is to certify", "we have reviewed", "certificate")),
        }
        best = max(score, key=score.get)
        detected = best if score[best] >= 2 else "UNKNOWN"
        if hint and hint != "UNKNOWN":
            if detected not in ("UNKNOWN", hint):
                self.warnings.append("document_type_mismatch")
            return hint
        return detected

    def warn(self, code: str) -> None:
        if code not in self.warnings:
            self.warnings.append(code)


def _field(value: Any, base: float, cell_conf: float, line: Line, evidence: str,
           name: str, ctx: Ctx, factor: float = 1.0) -> Field:
    conf = round(min(1.0, base * cell_conf * factor), 2)
    if conf < MIN_FIELD_CONF:
        ctx.warn(f"{name}_low_confidence")
        return NULL
    return Field(value, conf, line.page, evidence[:120])


def labeled(lines: list[Line], label_re: re.Pattern, amount: bool = False):
    """Yield (value, conf, line, label_cell_index) for 'Label: value' pairs.
    The value is the text after the label inside the same cell, or the next cell(s)."""
    for ln in lines:
        cells = ln.cells
        for i, c in enumerate(cells):
            m = label_re.match(c.text)
            if not m:
                continue
            rest = c.text[m.end():].strip(" :.-\u2013")
            if amount:
                if rest and parse_amount(rest) is not None:
                    yield parse_amount(rest), c.conf, ln, i
                    continue
                for j in range(i + 1, min(i + 3, len(cells))):
                    v = parse_amount(cells[j].text)
                    if v is not None:
                        yield v, min(c.conf, cells[j].conf), ln, i
                        break
            else:
                if rest:
                    yield rest, c.conf, ln, i
                elif i + 1 < len(cells):
                    yield cells[i + 1].text, min(c.conf, cells[i + 1].conf), ln, i


def R(p: str) -> re.Pattern:
    return re.compile(p, re.I)


# ----------------------------------------------------------------------------------
# bank statement table helpers
# ----------------------------------------------------------------------------------
def bank_rows(ctx: Ctx):
    """Transaction rows: (date, description, debit, credit, min_conf, line)."""
    header = None
    for ln in ctx.lines:
        names = {c.text.strip().lower(): c.x1 for c in ln.cells}
        if {"debit", "credit", "balance"} <= set(names):
            header = names
            break
    rows = []
    for ln in ctx.lines:
        cells = ln.cells
        if len(cells) < 3 or parse_date(cells[0].text) is None or parse_amount(cells[0].text) is not None:
            continue
        amts = [(c, parse_amount(c.text)) for c in cells[2:]]
        amts = [(c, v) for c, v in amts if v is not None]
        if not amts:
            continue
        debit = credit = None
        if header:
            for c, v in amts:
                role = min(("debit", "credit", "balance"), key=lambda k: abs(header[k] - c.x1))
                if role == "debit":
                    debit = v
                elif role == "credit":
                    credit = v
        elif len(amts) >= 2:                      # fallback: second-last amount before the balance
            credit = amts[-2][1]
        conf = min([cells[0].conf, cells[1].conf] + [c.conf for c, _ in amts])
        rows.append((parse_date(cells[0].text), cells[1].text, debit, credit, conf, ln))
    return rows


# ----------------------------------------------------------------------------------
# field rules
# ----------------------------------------------------------------------------------
NAME_LABEL = R(r"(?:employee\s+name|name\s+of\s+(?:the\s+)?employee|account\s+title|"
               r"name\s+of\s+account\s+holder|account\s+holder(?:\s+name)?|customer\s+name|applicant\s+name)\s*[:.\-]?")
NAME_LETTER = re.compile(r"(?:certify\s+that|owned\s+by)\s+(?:Mr|Mrs|Ms|Miss|Mst|Dr)\.?\s+"
                         r"([A-Z][A-Za-z'\-]+(?:\s+[A-Z][A-Za-z'\-]+){1,4})")


def _valid_name(v: str) -> bool:
    toks = v.split()
    return (2 <= len(toks) <= 6 and all(re.fullmatch(r"[A-Za-z][A-Za-z.'\-]*", t) for t in toks)
            and not re.search(r"\b(name|designation|code|bank|section|brand|location|status|limited|ltd)\b", v, re.I))


def f_name(ctx: Ctx) -> Field:
    for v, conf, ln, _ in labeled(ctx.lines, NAME_LABEL):
        if _valid_name(v):
            return _field(v.strip(), BASE["name_label"], conf, ln, ln.text, "applicant_name", ctx)
    if m := NAME_LETTER.search(ctx.flat):
        confs = [ln.conf for ln in ctx.lines if m.group(1).split()[0] in ln.text]
        return _field(m.group(1), BASE["name_letter"], min(confs or [0.0]), ctx.lines[0], m.group(0), "applicant_name", ctx)
    ctx.warn("applicant_name_not_found")
    return NULL


INCOME_TIERS = [
    ("income_gross", R(r"(?:gross\s+(?:salary|earnings|pay|income|monthly\s+salary)|total\s+earnings|total\s+gross)\b")),
    ("income_present", R(r"(?:present|monthly|contractual|fixed)\s+salary\b|salary\s+per\s+month")),
    ("income_total_payments", R(r"total\s+payments?\b")),
    ("income_net", R(r"(?:net\s+pay(?:able(?:\s+amount)?)?|take\s+home)\b")),
]
LETTER_INCOME = re.compile(r"(?:salary|income)\b[^.\d]{0,40}?(?:PKR|Rs\.?)\s*(\d[\d,]*)", re.I)


def components_match(ctx: Ctx, line: Line, idx: int, total: int) -> Optional[bool]:
    """Walk up from the gross line while rows look like 'label | amount'; compare the sum."""
    pos = ctx.lines.index(line)
    parts = []
    for ln in reversed(ctx.lines[:pos]):
        c = ln.cells
        v = parse_amount(c[1].text) if len(c) >= 2 and parse_amount(c[0].text) is None else None
        if v is None:
            break
        parts.append(v)
    if len(parts) < 2:
        return None
    return abs(sum(parts) - total) <= 1


def f_income(ctx: Ctx) -> Field:
    if ctx.doc_type == "BANK_STATEMENT":
        rows = [r for r in bank_rows(ctx) if r[3] and re.search(r"\b(?:salary|payroll)\b", r[1], re.I)]
        if rows:
            vals = [r[3] for r in rows]
            if len(set(vals)) > 1:
                ctx.warn("salary_credits_vary")
            conf = min(r[4] for r in rows)
            return _field(int(statistics.median(vals)), BASE["income_bank_credit"], conf, rows[0][5],
                          f"{len(rows)} salary credit(s): {rows[0][1]}", "monthly_income", ctx)
    for tier, rx in INCOME_TIERS:
        cands = list(labeled(ctx.lines, rx, amount=True))
        if not cands:
            continue
        factor = 1.0
        if len({c[0] for c in cands}) > 1:
            ctx.warn("multiple_income_candidates")
            factor = MULTIPLE_CANDIDATES_FACTOR
        v, conf, ln, idx = cands[0]
        if tier == "income_gross":
            ok = components_match(ctx, ln, idx, v)
            if ok is False:
                ctx.warn("income_components_mismatch")
                factor = min(factor, COMPONENT_MISMATCH_CAP / (BASE[tier] * max(conf, 0.01)))
        if tier in ("income_total_payments", "income_net"):
            ctx.warn("monthly_income_taken_from_net_or_earned")
        return _field(v, BASE[tier], conf, ln, ln.text, "monthly_income", ctx, factor)
    if m := LETTER_INCOME.search(ctx.flat):
        v = parse_amount(m.group(1))
        confs = [ln.conf for ln in ctx.lines if "PKR" in ln.text or m.group(1) in ln.text]
        return _field(v, BASE["income_letter"], min(confs or [0.0]), ctx.lines[0], m.group(0), "monthly_income", ctx)
    ctx.warn("monthly_income_not_found")
    return NULL


DEBT_LABEL = R(r"\b(?:loan|instal+ment|emi)\b")


def f_debt(ctx: Ctx) -> Field:
    if ctx.doc_type == "BANK_STATEMENT":
        rows = [r for r in bank_rows(ctx) if r[2] and re.search(r"instal+ment|\bemi\b|\bloan\b|finance|leas", r[1], re.I)]
        if rows:
            vals = [r[2] for r in rows]
            return _field(int(statistics.median(vals)), BASE["debt_bank"], min(r[4] for r in rows), rows[0][5],
                          f"{len(rows)} debit(s): {rows[0][1]}", "monthly_debt_payments", ctx)
    else:
        found = []
        for ln in ctx.lines:
            for i, c in enumerate(ln.cells):
                if DEBT_LABEL.search(c.text) and i + 1 < len(ln.cells):
                    v = parse_amount(ln.cells[i + 1].text)
                    if v:
                        found.append((v, min(c.conf, ln.cells[i + 1].conf), ln))
        if found:
            if len(found) > 1:
                ctx.warn("multiple_debt_lines_summed")
            return _field(sum(f[0] for f in found), BASE["debt_label"], min(f[1] for f in found),
                          found[0][2], found[0][2].text, "monthly_debt_payments", ctx)
    ctx.warn("monthly_debt_payments_not_found")
    return NULL


AVG_LABEL = R(r"average\s+(?:monthly\s+|daily\s+)?balance\s*[:.\-]?")
MONTH_ROW = re.compile(r"^(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}$", re.I)


def f_average_balance(ctx: Ctx) -> Field:
    if ctx.doc_type not in ("BANK_STATEMENT", "UNKNOWN"):
        return NULL
    for v, conf, ln, _ in labeled(ctx.lines, AVG_LABEL, amount=True):
        return _field(v, BASE["avg_label"], conf, ln, ln.text, "average_balance", ctx)
    vals = []
    for ln in ctx.lines:
        if len(ln.cells) >= 2 and MONTH_ROW.match(ln.cells[0].text.strip()):
            v = parse_amount(ln.cells[1].text)
            if v is not None:
                vals.append((v, min(ln.cells[0].conf, ln.cells[1].conf), ln))
    if len(vals) >= 2:
        ctx.warn("average_balance_derived_from_month_end_balances")
        return _field(round(statistics.fmean(v[0] for v in vals)), BASE["avg_derived"], min(v[1] for v in vals),
                      vals[0][2], f"mean of {len(vals)} month-end balances", "average_balance", ctx)
    if ctx.doc_type == "BANK_STATEMENT":
        ctx.warn("average_balance_not_found")
    return NULL


DATE_LABELS = [
    ("date_label", R(r"(?:date\s+of\s+issue|issue\s+date|pay\s+date|statement\s+date|date\s+of\s+statement)\s*[:.\-]?")),
    ("date_bare", R(r"date\s*:")),
]


def f_date(ctx: Ctx) -> Field:
    for key, rx in DATE_LABELS:
        for v, conf, ln, _ in labeled(ctx.lines, rx):
            d = parse_date(v)
            if d:
                return _field(d.isoformat(), BASE[key], conf, ln, ln.text, "document_date", ctx)
    for ln in ctx.lines:
        d = parse_period_end(ln.text)
        if d:
            ctx.warn("date_derived_from_period")
            return _field(d.isoformat(), BASE["date_derived"], ln.conf, ln, ln.text, "document_date", ctx)
    ctx.warn("document_date_not_found")
    return NULL


COMPANY = re.compile(r"\b(?:pvt|ltd|limited|co|company|corp|corporation|inc|traders|industries|enterprises|group|llc)\b", re.I)
EMPLOYER_LETTER = [
    re.compile(r"(?:employee\s+of|employed\s+(?:with|by)|working\s+(?:with|at|for))\s+(.+?)(?:,|\s+working\s|\s+since\s|\.\s)", re.I),
    re.compile(r"books\s+of\s+account\s+of\s+(.+?),", re.I),
    re.compile(r"proprietor(?:ship)?\s+of\s+(.+?)(?:,|\.\s)", re.I),
]


def f_employer(ctx: Ctx) -> Field:
    for rx in EMPLOYER_LETTER:
        if m := rx.search(ctx.flat):
            v = m.group(1).strip()
            confs = [ln.conf for ln in ctx.lines if v.split()[0] in ln.text]
            return _field(v, BASE["employer_letter"], min(confs or [0.0]), ctx.lines[0], m.group(0), "employer", ctx)
    if ctx.doc_type == "BANK_STATEMENT":
        for r in bank_rows(ctx):
            if re.search(r"\b(?:salary|payroll)\b", r[1], re.I):
                v = re.sub(r"^\W*(?:salary|payroll)(?:\s+(?:cr|credit))?\W*", "", r[1], flags=re.I).strip()
                if v:
                    return _field(v, BASE["employer_bank"], r[4], r[5], r[1], "employer", ctx)
    else:
        for ln in ctx.lines[:6]:
            for c in ln.cells:
                if (COMPANY.search(c.text) and not re.search(r"bank|confidential|salary|statement|payslip", c.text, re.I)
                        and 3 <= len(c.text) <= 80):
                    return _field(c.text.strip(), BASE["employer_title"], c.conf, ln, ln.text, "employer", ctx)
    ctx.warn("employer_not_found")
    return NULL


STATUS_LABEL = R(r"(?:employee|employment)\s+(?:status|type)\s*[:.\-]?")


def f_status(ctx: Ctx) -> Field:
    t = ctx.flat.lower()
    if re.search(r"self[- ]employed|sole\s+proprietor|proprietorship|business\s+income", t):
        return Field("SELF_EMPLOYED", round(BASE["status_text"], 2), 1, "self-employment wording in text")
    for v, conf, ln, _ in labeled(ctx.lines, STATUS_LABEL):
        if re.search(r"permanent|contract|probation|regular", v, re.I):
            return _field("SALARIED", BASE["status_label"], conf, ln, ln.text, "employment_status", ctx)
    if re.search(r"permanent\s+employee|employee\s+of|employed\s+(?:with|by)", t):
        return Field("SALARIED", round(BASE["status_text"], 2), 1, "employment wording in text")
    if ctx.doc_type == "SALARY_SLIP":
        return Field("SALARIED", round(BASE["status_doc"], 2), 1, "document is a salary slip")
    if ctx.doc_type == "BANK_STATEMENT" and any(
            r[3] and re.search(r"\b(?:salary|payroll)\b", r[1], re.I) for r in bank_rows(ctx)):
        return Field("SALARIED", round(BASE["status_bank"], 2), 1, "regular salary credits in statement")
    return NULL


# ----------------------------------------------------------------------------------
def extract_fields(read: ReadResult, type_hint: Optional[str] = None) -> ExtractionResult:
    ctx = Ctx(read, type_hint)
    fields = {
        "applicantName": f_name(ctx),
        "employer": f_employer(ctx),
        "monthlyIncome": f_income(ctx),
        "monthlyDebtPayments": f_debt(ctx),
        "averageBalance": f_average_balance(ctx),
        "documentDate": f_date(ctx),
        "employmentStatus": f_status(ctx),
    }
    income, debt = fields["monthlyIncome"], fields["monthlyDebtPayments"]
    dti = round(debt.value / income.value, 4) if income.found and debt.found and income.value else None
    if not income.found:
        overall = 0.0
    else:
        overall = income.confidence
        name = fields["applicantName"]
        overall = min(overall, name.confidence if name.found else NAME_MISSING_CAP)
    return ExtractionResult(ctx.doc_type, fields, dti, round(overall, 2), ctx.warnings,
                            len(read.pages), read.ocr_used)


def _main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("path", type=Path)
    ap.add_argument("--type", dest="hint")
    args = ap.parse_args()
    res = extract_fields(read_document(args.path.read_bytes()), args.hint)
    print(f"type={res.document_type} pages={res.pages} ocr_used={res.ocr_used} confidence={res.confidence}")
    for k, f in res.fields.items():
        print(f"  {k:<20} {str(f.value):<36} conf={f.confidence} p={f.page}  [{f.evidence}]")
    print("  debtToIncomeRatio   ", res.debt_to_income)
    print("warnings:", res.warnings)


if __name__ == "__main__":
    _main()
