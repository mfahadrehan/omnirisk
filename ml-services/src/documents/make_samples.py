"""Generate FAKE financial documents plus ground truth for the document service.

Run from ml-services with the venv active:
    python -m src.documents.make_samples

Everything here is invented: names, employers, account numbers and amounts. Each
page carries a "SYNTHETIC SAMPLE" footer. Output goes to samples/documents/:

    clean/           12 documents (text PDFs, PNG images, image-only "scanned" PDFs)
    degraded/        3 degraded copies (blurry, rotated, low contrast)
    ground_truth.json  the expected fields for every file (used by the evaluation)

The script is deterministic (fixed seeds), so re-running gives the same files.
Simplification: the scans are produced by rasterising our own PDFs, so they are
cleaner than real phone photos or flatbed scans. Treat the degraded files as a
stress test of the mechanism, not as a measure of real-world accuracy.
"""
from __future__ import annotations

import argparse
import calendar
import io
import json
import random
from datetime import date
from pathlib import Path

import numpy as np
import pdfplumber  # used for text checks and for rasterising (pypdfium2 inside)
from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

PAGE_W, PAGE_H = A4
M = 45  # page margin in points
DPI = 200

# Degradation strengths: design constants, tuned by eye, not measured values.
BLUR_RADIUS = 2.5
ROTATE_DEGREES = 6.0
CONTRAST_BLACK, CONTRAST_WHITE = 165, 225  # text and paper grey levels (0-255)
NOISE_SIGMA = 6.0
JPEG_QUALITY = 80

FOOTER = "SYNTHETIC SAMPLE - FAKE DATA FOR SOFTWARE TESTING ONLY"

# --- the documents (all fake) -------------------------------------------------
DOCS = [
    # Salary slips
    dict(file="salary_slip_01.pdf", kind="SALARY_SLIP", layout="A", fmt="text_pdf",
         name="Zeeshan Kamran Mirza", employer="Acme Textiles (Pvt) Ltd",
         designation="Production Supervisor", emp_id="AT-0412", gross=145000, loan=0,
         date=date(2026, 9, 28), period="September 2026"),
    dict(file="salary_slip_02.pdf", kind="SALARY_SLIP", layout="B", fmt="text_pdf",
         name="Hina Farrukh Sheikh", employer="Demo Motors Pakistan Pvt Ltd",
         designation="Accounts Officer", emp_id="DM-2207", gross=210000, loan=32000,
         date=date(2026, 8, 31), period="August 2026"),
    dict(file="salary_slip_03.png", kind="SALARY_SLIP", layout="A", fmt="image",
         name="Rashid Mehmood Qazi", employer="Sample Logistics Co.",
         designation="Dispatch Manager", emp_id="SL-0155", gross=98500, loan=0,
         date=date(2026, 9, 30), period="September 2026"),
    dict(file="salary_slip_04_scan.pdf", kind="SALARY_SLIP", layout="B", fmt="scanned_pdf",
         name="Sana Tariq Bhatti", employer="Northwind Pharma (Pvt) Ltd",
         designation="Quality Analyst", emp_id="NP-3318", gross=176000, loan=0,
         date=date(2026, 9, 27), period="September 2026"),
    # Salary slips modelled on the structure of real company slips (fake data)
    dict(file="salary_slip_05.pdf", kind="SALARY_SLIP", layout="C", fmt="text_pdf",
         name="Usman Adeel Khokhar", father="Adeel Mushtaq Khokhar",
         employer="Harbor Gate Industries (Pvt.) Ltd.", designation="ASSOCIATE ENGINEER",
         dept="PROJECTS & PLANNING", emp_id="30100417", joined=date(2023, 5, 8),
         gross=112400, unpaid=0.5, loan=0, period="July, 2026", period_only=True,
         date=date(2026, 7, 31)),
    dict(file="salary_slip_06.pdf", kind="SALARY_SLIP", layout="D", fmt="text_pdf",
         name="Mariam Zafar Hashmi", employer="Crescent Valley Foods (Pvt) Ltd",
         designation="Marketing Executive", emp_id="CV-0921", gross=134000, loan=0,
         period="September 2026", period_only=True, date=date(2026, 9, 30)),
    # Bank statements (3 months each)
    dict(file="bank_statement_01.pdf", kind="BANK_STATEMENT", layout="A", fmt="text_pdf",
         name="Imran Latif Chaudhry", employer="Acme Textiles (Pvt) Ltd", salary=152000,
         loan=0, opening=240000, acct="0000-0010001", seed=1,
         months=[(2026, 7), (2026, 8), (2026, 9)], date=date(2026, 10, 1)),
    dict(file="bank_statement_02.pdf", kind="BANK_STATEMENT", layout="B", fmt="text_pdf",
         name="Ayesha Naveed Gill", employer="Demo Motors Pakistan Pvt Ltd", salary=235000,
         loan=41000, opening=310000, acct="0000-0020002", seed=2,
         months=[(2026, 7), (2026, 8), (2026, 9)], date=date(2026, 10, 2)),
    dict(file="bank_statement_03.png", kind="BANK_STATEMENT", layout="A", fmt="image",
         name="Tariq Aziz Rana", employer="Sample Logistics Co.", salary=118000,
         loan=0, opening=200000, acct="0000-0030003", seed=3,
         months=[(2026, 7), (2026, 8), (2026, 9)], date=date(2026, 10, 1)),
    dict(file="bank_statement_04_scan.pdf", kind="BANK_STATEMENT", layout="B", fmt="scanned_pdf",
         name="Nadia Shahid Malik", employer="Northwind Pharma (Pvt) Ltd", salary=189500,
         loan=0, opening=260000, acct="0000-0040004", seed=4,
         months=[(2026, 7), (2026, 8), (2026, 9)], date=date(2026, 10, 3)),
    # Income letters
    dict(file="income_letter_01.pdf", kind="INCOME_LETTER", layout="A", fmt="text_pdf",
         name="Kamran Yousuf Dar", employer="Demo Motors Pakistan Pvt Ltd",
         designation="Senior Engineer", joined=date(2021, 3, 15), gross=265000,
         self_employed=False, issuer="Demo Motors Pakistan Pvt Ltd",
         date=date(2026, 10, 12)),
    dict(file="income_letter_02.png", kind="INCOME_LETTER", layout="B", fmt="image",
         name="Faisal Anwar Butt", employer="Butt Auto Parts Traders",
         designation="Proprietor", joined=None, gross=320000,
         self_employed=True, issuer="Raza & Co. Chartered Accountants (sample)",
         date=date(2026, 10, 14)),
]

# (source file, kind of degradation, output name)
DEGRADED = [
    ("salary_slip_03.png", "blurry", "salary_slip_03_blurry.jpg"),
    ("bank_statement_03.png", "rotated", "bank_statement_03_rotated.jpg"),
    ("income_letter_02.png", "low_contrast", "income_letter_02_lowcontrast.jpg"),
]


# --- helpers ------------------------------------------------------------------
def fonts(layout: str) -> tuple[str, str]:
    return ("Helvetica", "Helvetica-Bold") if layout != "B" else ("Times-Roman", "Times-Bold")


def amount(n: int, layout: str) -> str:
    return f"PKR {n:,}" if layout == "A" else f"{n:,}.00"


def fmt_date(d: date, kind: str, layout: str) -> str:
    if kind == "INCOME_LETTER":
        return d.strftime("%d %B %Y")
    return d.strftime("%d %b %Y") if layout == "A" else d.strftime("%d/%m/%Y")


def footer(c: canvas.Canvas) -> None:
    c.setFont("Helvetica", 7)
    c.setFillGray(0.45)
    c.drawCentredString(PAGE_W / 2, 22, FOOTER)
    c.setFillGray(0)


def build_transactions(d: dict):
    """Fake but internally consistent transactions; returns (rows, month_end_balances)."""
    rng = random.Random(d["seed"])
    events = []
    for (y, m) in d["months"]:
        if d["loan"]:
            events.append((date(y, m, 2), "AUTO FINANCE INSTALMENT", d["loan"], 0))
        events.append((date(y, m, 5), "UTILITY BILL PAYMENT", rng.randrange(6000, 14000, 10), 0))
        events.append((date(y, m, 9), "POS PURCHASE GROCERY", rng.randrange(8000, 22000, 10), 0))
        events.append((date(y, m, 12), "ATM CASH WITHDRAWAL", rng.choice([20000, 30000, 40000]), 0))
        events.append((date(y, m, 15), "ONLINE FUND TRANSFER OUT", rng.randrange(10000, 40000, 1000), 0))
        events.append((date(y, m, 20), "MOBILE TOP-UP", rng.randrange(500, 3000, 100), 0))
        events.append((date(y, m, 28), f"SALARY CR {d['employer'].upper()}", 0, d["salary"]))
    events.sort(key=lambda e: e[0])
    balance, rows, month_end = d["opening"], [], {}
    for dt, desc, debit, credit in events:
        balance += credit - debit
        assert balance >= 0, "synthetic balance went negative; raise 'opening'"
        rows.append((dt, desc, debit, credit, balance))
        month_end[(dt.year, dt.month)] = balance
    return rows, [month_end[k] for k in d["months"]]


def average_balance(d: dict) -> int:
    """Ground-truth rule: mean of the month-end closing balances, rounded to rupees."""
    _, month_ends = build_transactions(d)
    return round(sum(month_ends) / len(month_ends))


# --- page layouts -------------------------------------------------------------
def draw_salary_slip(c: canvas.Canvas, d: dict) -> None:
    lay = d["layout"]
    if lay == "C":
        return draw_slip_boxed(c, d)
    if lay == "D":
        return draw_slip_grid(c, d)
    f, fb = fonts(lay)
    y = PAGE_H - 60
    c.setFont(fb, 18)
    c.drawString(M, y, d["employer"])
    y -= 16
    c.setFont(f, 9)
    c.drawString(M, y, "Head Office: Plot 12, Sample Industrial Area, Karachi")
    y -= 10
    c.line(M, y, PAGE_W - M, y)
    y -= 34
    c.setFont(fb, 14)
    c.drawString(M, y, "SALARY SLIP" if lay == "A" else "PAYSLIP")
    y -= 18
    c.setFont(f, 10)
    c.drawString(M, y, f"For the month of {d['period']}" if lay == "A" else f"Pay Period: {d['period']}")
    y -= 28
    labels = (["Employee Name", "Employee ID", "Designation", "Date of Issue"] if lay == "A"
              else ["Name of Employee", "Emp. Code", "Position", "Pay Date"])
    values = [d["name"], d["emp_id"], d["designation"], fmt_date(d["date"], d["kind"], lay)]
    for lab, val in zip(labels, values):
        c.setFont(fb, 10)
        c.drawString(M, y, lab + ":")
        c.setFont(f, 10)
        c.drawString(M + 130, y, val)
        y -= 16
    y -= 14
    gross = d["gross"]
    basic = round(gross * 0.6)
    house = round(gross * 0.3)
    util = gross - basic - house
    tax = round(gross * 0.05 / 100) * 100
    loan = d["loan"]
    total_ded = tax + loan
    net = gross - total_ded
    earn_labels = (["Basic Salary", "House Rent Allowance", "Utilities Allowance", "Gross Salary"]
                   if lay == "A" else ["Basic Pay", "Housing", "Utilities", "Gross Earnings"])
    ded_labels = ["Income Tax"] + (["Loan Instalment"] if loan else []) + ["Total Deductions"]
    net_label = "Net Pay" if lay == "A" else "Net Payable"

    c.setFont(fb, 11)
    c.drawString(M, y, "Earnings")
    c.drawRightString(PAGE_W - M, y, "Amount")
    y -= 6
    c.line(M, y, PAGE_W - M, y)
    y -= 16
    for lab, val in zip(earn_labels, [basic, house, util, gross]):
        c.setFont(fb if lab == earn_labels[-1] else f, 10)
        c.drawString(M, y, lab)
        c.drawRightString(PAGE_W - M, y, amount(val, lay))
        y -= 16
    y -= 12
    c.setFont(fb, 11)
    c.drawString(M, y, "Deductions")
    y -= 6
    c.line(M, y, PAGE_W - M, y)
    y -= 16
    ded_values = [tax] + ([loan] if loan else []) + [total_ded]
    for lab, val in zip(ded_labels, ded_values):
        c.setFont(fb if lab == "Total Deductions" else f, 10)
        c.drawString(M, y, lab)
        c.drawRightString(PAGE_W - M, y, amount(val, lay))
        y -= 16
    y -= 10
    c.line(M, y + 8, PAGE_W - M, y + 8)
    c.setFont(fb, 12)
    c.drawString(M, y - 6, net_label)
    c.drawRightString(PAGE_W - M, y - 6, amount(net, lay))
    c.setFont(f, 8)
    c.drawString(M, y - 40, "This is a computer generated slip and does not require a signature.")


def words(n: int) -> str:
    """English number words for 0 < n < 1,000,000 (used for the 'Rs. In word' line)."""
    ones = ("One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen "
            "Fifteen Sixteen Seventeen Eighteen Nineteen").split()
    tens = "Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()

    def below_1000(x: int) -> str:
        out = []
        if x >= 100:
            out.append(ones[x // 100 - 1] + " Hundred")
            x %= 100
        if x >= 20:
            out.append(tens[x // 10 - 2] + (" " + ones[x % 10 - 1] if x % 10 else ""))
        elif x:
            out.append(ones[x - 1])
        return " ".join(out)

    parts = []
    if n >= 1000:
        parts.append(below_1000(n // 1000) + " Thousand")
    if n % 1000:
        parts.append(below_1000(n % 1000))
    return " ".join(parts)


def draw_slip_boxed(c: canvas.Canvas, d: dict) -> None:
    """Layout C: two-column boxed slip. Left/right cells share a text line, so a naive
    line-by-line reader merges them (e.g. employee name + father name)."""
    f, fb = fonts("C")
    top = PAGE_H - 50
    c.setFillGray(0.85)
    c.rect(M, top - 50, 70, 50, fill=1, stroke=0)
    c.setFillGray(0)
    c.setFont(fb, 10)
    c.drawString(M + 7, top - 30, "HARBORGATE")
    c.setFont(fb, 16)
    c.drawString(M + 95, top - 20, d["employer"])
    c.setFont(fb, 13)
    c.drawString(M + 95, top - 45, f"SALARY SLIP FOR THE M/O {d['period']}")
    c.setFont(fb, 8)
    c.drawRightString(PAGE_W - M, top - 20, "Confidential")

    x0, x1 = M, PAGE_W - M
    mid = M + 252
    gy = top - 70
    rows = [
        ("Bank Name:", "SAMPLE BANK LIMITED", "Bank Account No:", "0000-00000000-00"),
        ("Employee Code:", d["emp_id"], "Date of Joining", d["joined"].strftime("%d.%m.%Y")),
        ("Employee Name:", d["name"], "Father Name", d["father"]),
        ("Designation:", d["designation"], "Brand:", "Site-12 Head Office"),
        ("Department / Shop", d["dept"], "Section:", ""),
        ("Location:", "SITE 12-A KARACHI", "Employee Status:", "Permanent"),
        ("EOBI No:", "0000A000000", "Employee CNIC No:", "0000000000000"),
    ]
    rh = 16
    c.rect(x0, gy - rh * len(rows), x1 - x0, rh * len(rows))
    c.line(mid, gy, mid, gy - rh * len(rows))
    for i, (l1, v1, l2, v2) in enumerate(rows):
        ty = gy - rh * i - 11
        if i:
            c.line(x0, gy - rh * i, x1, gy - rh * i)
        c.setFont(fb, 8.5)
        c.drawString(x0 + 3, ty, l1)
        c.drawString(x0 + 125, ty, v1)
        c.drawString(mid + 3, ty, l2)
        c.drawString(mid + 125, ty, v2)

    # attendance box (distractor numbers)
    ay = gy - rh * len(rows) - 30
    c.setFont(fb, 9)
    c.drawCentredString(x0 + 115, ay + 8, "ATTENDANCE")
    unpaid = d["unpaid"]
    att = [("Calendar Days:", "31.00"), ("Working Days:", f"{31 - unpaid:.2f}"),
           ("Overtime Hours:", "0.00"), ("Unpaid Days:", f"{unpaid:.2f}")]
    c.rect(x0, ay - 15 * len(att), 230, 15 * len(att))
    for i, (lab, val) in enumerate(att):
        c.setFont(fb, 8.5)
        c.drawString(x0 + 3, ay - 15 * i - 11, lab)
        c.drawRightString(x0 + 150, ay - 15 * i - 11, val)

    # salary boxes: same text lines left and right
    by = ay - 15 * len(att) - 25
    bh = 150
    lw = 230
    rx = M + 262
    c.rect(x0, by - bh, lw, bh)
    c.rect(rx, by - bh, x1 - rx, bh)
    present = d["gross"]
    earned = round(present * (31 - unpaid) / 31)
    pf = round(present * 0.08)
    eobi, insurance, tax = 370, 433, round(present * 0.0045)
    total_ded = pf + eobi + insurance + tax
    net = earned - total_ded
    left = [("Present Salary", present), ("Earned Salary", earned)]
    right = [("Provid Fund Employee(Sf)", pf), ("EOBI Employee (Sf)", eobi),
             ("Self Insurance", insurance), ("Income Tax", tax)]
    c.setFont(fb, 9)
    for i, (lab, val) in enumerate(left):
        c.drawString(x0 + 3, by - 15 * i - 13, lab)
        c.drawRightString(x0 + lw - 25, by - 15 * i - 13, f"{val:,.2f}")
    for i, (lab, val) in enumerate(right):
        c.drawString(rx + 3, by - 15 * i - 13, lab)
        c.drawRightString(x1 - 12, by - 15 * i - 13, f"{val:,.2f}")
    c.setFont(fb, 11)
    c.drawString(x0 + 3, by - bh + 8, "Total Payments")
    c.drawRightString(x0 + lw - 25, by - bh + 8, f"{earned:,.2f}")
    c.drawString(rx + 3, by - bh + 8, "Total Deductions")
    c.drawRightString(x1 - 12, by - bh + 8, f"{total_ded:,.2f}")

    # PF block (large distractor numbers) and net payable
    py = by - bh - 30
    emp = pf * 21
    prof = round(present * 0.25)
    c.setFont(fb, 9)
    c.drawCentredString(x0 + 115, py + 6, "PF AMOUNT")
    c.rect(x0, py - 32, 230, 32)
    c.line(x0, py - 14, x0 + 230, py - 14)
    for i, lab in enumerate(["Employee", "Employer", "Profit", "Total"]):
        c.drawCentredString(x0 + 29 + 57 * i, py - 10, lab)
    for i, val in enumerate([emp, emp, prof, 2 * emp + prof]):
        c.drawCentredString(x0 + 29 + 57 * i, py - 27, f"{val:,}")
    c.setFont(fb, 9)
    c.drawCentredString(rx + (x1 - rx) / 2, py + 6, "NET")
    c.rect(rx, py - 32, x1 - rx, 18)
    c.drawString(rx + 3, py - 27, "Net Payable Amount")
    c.drawRightString(x1 - 12, py - 27, f"{net:,.2f}")
    c.setFont(f, 7)
    c.drawCentredString(PAGE_W / 2, py - 60, "This is system generated slip, needs no signature or stamp.")


def draw_slip_grid(c: canvas.Canvas, d: dict) -> None:
    """Layout D: grid template with a period-only date and an 'Rs. In word' line."""
    f, fb = fonts("D")
    x0, x1 = M, PAGE_W - M
    mid = PAGE_W / 2
    top = PAGE_H - 50
    c.setFont(fb, 11)
    c.drawCentredString(mid, top, d["employer"])
    c.drawCentredString(mid, top - 14, f"SALARY SLIP FOR THE MONTH OF {d['period']}")
    c.setLineWidth(1.6)
    box_top = top - 28
    hdr_rows = [
        ("Employee Name  :", d["name"], "Payment Mode :", "Bank Transfer"),
        ("Designation        :", d["designation"], "Bank Name   :", "SAMPLE BANK LIMITED"),
        ("Location            :", "Karachi", "A/c No / Cheque No :", "0000-00000000"),
        ("Employee Code :", d["emp_id"], "", ""),
        ("Worked Days     :", "30", "LWP Days   :", "0"),
    ]
    rh = 26
    hdr_bottom = box_top - rh * len(hdr_rows)
    for i, (l1, v1, l2, v2) in enumerate(hdr_rows):
        ty = box_top - rh * i - 17
        c.setFont(fb, 9)
        c.drawString(x0 + 4, ty, l1)
        c.setFont(f, 9)
        c.drawString(x0 + 112, ty, v1)
        c.setFont(fb, 9)
        c.drawString(mid + 4, ty, l2)
        c.setFont(f, 9)
        c.drawString(mid + 112, ty, v2)
    g = d["gross"]
    basic, conv, city, hra, lta, trav = (round(g * r) for r in (0.5, 0.05, 0.05, 0.2, 0.05, 0.05))
    medical = g - (basic + conv + city + hra + lta + trav)
    earn = [("Basic Salary", basic), ("Conveyance Allowance", conv),
            ("City Compensatory Allowance", city), ("House Rent Allowance", hra),
            ("Leave Travel Allowance", lta), ("Travel Expenses Reimbursement", trav),
            ("Medical Expenses Reimbursement", medical)]
    pf, ptax = round(basic * 0.12), 200
    total_ded = pf + ptax
    net = g - total_ded
    y = hdr_bottom
    c.setFont(fb, 9)
    c.drawCentredString(x0 + 100, y - 14, "EARNINGS")
    c.drawRightString(mid - 4, y - 14, "Amount (Rs)")
    c.drawCentredString(mid + 110, y - 14, "DEDUCTIONS")
    c.drawRightString(x1 - 4, y - 14, "Amount (Rs)")
    y -= 24
    c.setLineWidth(0.6)
    c.line(x0, y, x1, y)
    y -= 14
    for i, (lab, val) in enumerate(earn):
        c.setFont(f, 9)
        c.drawString(x0 + 4, y - 15 * i, lab)
        c.drawRightString(mid - 4, y - 15 * i, f"{val:,.2f}")
    for i, (lab, val) in enumerate([("Provident Fund", pf), ("Profession Tax", ptax)]):
        c.drawString(mid + 4, y - 15 * i, lab)
        c.drawRightString(x1 - 4, y - 15 * i, f"{val:,.2f}")
    y -= 15 * len(earn) + 12
    c.line(x0, y + 8, x1, y + 8)
    c.setFont(fb, 9)
    c.drawString(x0 + 4, y - 6, "Total Earnings")
    c.drawRightString(mid - 4, y - 6, f"{g:,.2f}")
    c.drawString(mid + 4, y - 6, "Total Deductions")
    c.drawRightString(x1 - 4, y - 6, f"{total_ded:,.2f}")
    y -= 16
    c.line(x0, y, x1, y)
    c.drawString(x0 + 4, y - 14, "NET PAY")
    c.drawString(x0 + 150, y - 14, "Rs.")
    c.drawRightString(mid - 4, y - 14, f"{net:,.2f}")
    y -= 26
    div_bottom = y  # the centre divider stops at the NET PAY row, as in the template
    c.line(x0, y, x1, y)
    c.setFont("Helvetica-Oblique", 9)
    c.drawString(x0 + 4, y - 14, f"Rs. In word. {words(net)} Only")
    y -= 46
    c.line(x0, y, x1, y)
    c.drawString(x0 + 4, y - 14, "Computer generated salary slip. Signature & Stamp not Required.")
    y -= 24
    c.setLineWidth(1.6)
    c.rect(x0, y, x1 - x0, box_top - y)
    c.line(mid, box_top, mid, div_bottom)
    c.setLineWidth(1)


def draw_bank_statement(c: canvas.Canvas, d: dict) -> None:
    lay = d["layout"]
    f, fb = fonts(lay)
    rows, month_ends = build_transactions(d)
    y = PAGE_H - 55
    c.setFont(fb, 17)
    c.drawString(M, y, "Demo Bank Limited")
    y -= 14
    c.setFont(f, 9)
    c.drawString(M, y, "Customer Service: 111-000-000 (sample)")
    y -= 10
    c.line(M, y, PAGE_W - M, y)
    y -= 28
    c.setFont(fb, 13)
    c.drawString(M, y, "ACCOUNT STATEMENT" if lay == "A" else "STATEMENT OF ACCOUNT")
    y -= 20
    first = date(*d["months"][0], 1)
    last_y, last_m = d["months"][-1]
    last = date(last_y, last_m, calendar.monthrange(last_y, last_m)[1])
    info = [
        ("Account Title" if lay == "A" else "Name of Account Holder", d["name"]),
        ("Account No" if lay == "A" else "A/C Number", d["acct"]),
        ("Statement Period", f"{fmt_date(first, d['kind'], lay)} to {fmt_date(last, d['kind'], lay)}"),
        ("Statement Date" if lay == "A" else "Date of Statement", fmt_date(d["date"], d["kind"], lay)),
        ("Currency", "PKR"),
    ]
    for lab, val in info:
        c.setFont(fb, 9)
        c.drawString(M, y, lab + ":")
        c.setFont(f, 9)
        c.drawString(M + 130, y, val)
        y -= 13
    y -= 10
    # transaction table
    xs = dict(date=M, desc=M + 70, debit=PAGE_W - M - 150, credit=PAGE_W - M - 75, bal=PAGE_W - M)
    c.setFont(fb, 8)
    c.drawString(xs["date"], y, "Date")
    c.drawString(xs["desc"], y, "Description")
    c.drawRightString(xs["debit"], y, "Debit")
    c.drawRightString(xs["credit"], y, "Credit")
    c.drawRightString(xs["bal"], y, "Balance")
    y -= 5
    c.line(M, y, PAGE_W - M, y)
    y -= 12
    c.setFont(f, 8)
    c.drawString(xs["desc"], y, "OPENING BALANCE")
    c.drawRightString(xs["bal"], y, f"{d['opening']:,}")
    y -= 12
    for dt, desc, debit, credit, bal in rows:
        c.drawString(xs["date"], y, fmt_date(dt, d["kind"], lay))
        c.drawString(xs["desc"], y, desc)
        if debit:
            c.drawRightString(xs["debit"], y, f"{debit:,}")
        if credit:
            c.drawRightString(xs["credit"], y, f"{credit:,}")
        c.drawRightString(xs["bal"], y, f"{bal:,}")
        y -= 12
    y -= 4
    c.line(M, y, PAGE_W - M, y)
    y -= 20
    total_debit = sum(r[2] for r in rows)
    total_credit = sum(r[3] for r in rows)
    if lay == "A":
        lines = [("Total Debits", f"PKR {total_debit:,}"), ("Total Credits", f"PKR {total_credit:,}"),
                 ("Closing Balance", f"PKR {rows[-1][4]:,}"),
                 ("Average Monthly Balance", f"PKR {round(sum(month_ends) / len(month_ends)):,}")]
        for lab, val in lines:
            c.setFont(fb, 10)
            c.drawString(M, y, lab)
            c.drawRightString(M + 260, y, val)
            y -= 15
    else:  # no explicit average: the reader must derive it from month-end balances
        c.setFont(fb, 10)
        c.drawString(M, y, "Month-end Balances")
        y -= 15
        c.setFont(f, 10)
        for (yy, mm), bal in zip(d["months"], month_ends):
            c.drawString(M, y, date(yy, mm, 1).strftime("%B %Y"))
            c.drawRightString(M + 260, y, f"{bal:,.2f}")
            y -= 14
        y -= 6
        c.setFont(fb, 10)
        c.drawString(M, y, "Total Credits")
        c.drawRightString(M + 260, y, f"{total_credit:,.2f}")


def draw_income_letter(c: canvas.Canvas, d: dict) -> None:
    lay = d["layout"]
    f, fb = fonts(lay)
    y = PAGE_H - 70
    c.setFont(fb, 18)
    c.drawString(M, y, d["issuer"])
    y -= 14
    c.setFont(f, 9)
    c.drawString(M, y, "Plot 12, Sample Industrial Area, Karachi")
    y -= 10
    c.line(M, y, PAGE_W - M, y)
    y -= 36
    c.setFont(f, 11)
    c.drawString(M, y, f"Date: {fmt_date(d['date'], d['kind'], lay)}")
    y -= 32
    c.drawString(M, y, "To Whom It May Concern")
    y -= 24
    c.setFont(fb, 11)
    c.drawString(M, y, "Subject: Salary Certificate" if not d["self_employed"] else "Subject: Income Certificate")
    y -= 28
    if not d["self_employed"]:
        body = (f"This is to certify that Mr. {d['name']} is a permanent employee of {d['employer']}, "
                f"working as {d['designation']} since {fmt_date(d['joined'], d['kind'], lay)}. "
                f"His gross monthly salary is PKR {d['gross']:,}/-. This certificate is issued on his "
                f"request for submission to a financial institution, without any liability on the company.")
        sign = ("Yours faithfully,", "Manager Human Resources")
    else:
        body = (f"We have reviewed the books of account of {d['employer']}, a sole proprietorship owned "
                f"by Mr. {d['name']}. Based on the records of the last twelve months, his average monthly "
                f"business income is PKR {d['gross']:,}/-. This certificate is issued at his request "
                f"and is not an audit opinion.")
        sign = ("Yours sincerely,", "Partner")
    c.setFont(f, 11)
    for line in simpleSplit(body, f, 11, PAGE_W - 2 * M):
        c.drawString(M, y, line)
        y -= 16
    y -= 28
    c.drawString(M, y, sign[0])
    y -= 36
    c.drawString(M, y, sign[1])


def render_pdf(d: dict) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    {"SALARY_SLIP": draw_salary_slip, "BANK_STATEMENT": draw_bank_statement,
     "INCOME_LETTER": draw_income_letter}[d["kind"]](c, d)
    footer(c)
    c.showPage()
    c.save()
    return buf.getvalue()


# --- ground truth -------------------------------------------------------------
def ground_truth_fields(d: dict) -> dict:
    kind = d["kind"]
    if kind == "SALARY_SLIP":
        income, debt, avg = d["gross"], d["loan"] or None, None
    elif kind == "BANK_STATEMENT":
        income, debt, avg = d["salary"], d["loan"] or None, average_balance(d)
    else:
        income, debt, avg = d["gross"], None, None
    return {
        "applicantName": d["name"],
        "employer": d["employer"],
        "monthlyIncome": income,
        "monthlyDebtPayments": debt,
        "averageBalance": avg,
        "documentDate": d["date"].isoformat(),
        "employmentStatus": "SELF_EMPLOYED" if d.get("self_employed") else "SALARIED",
    }


DEFINITIONS = {
    "monthlyIncome": "salary slip: gross monthly salary (layout C: 'Present Salary', the full-month "
                     "entitlement, not Earned Salary or Net; layout D: 'Total Earnings'); bank statement: "
                     "the monthly salary credit; income letter: gross (or average business) monthly income",
    "monthlyDebtPayments": "monthly loan instalment shown on the document; null if none is shown",
    "averageBalance": "bank statements only: mean of the month-end closing balances; null elsewhere",
    "documentDate": "slip: date of issue/pay date; statement: statement date; letter: letter date (ISO 8601). "
                    "Entries with dateDerivedFromPeriod=true (slip layouts C and D) print only a pay period, "
                    "so the truth is the last day of that month and the extractor must say it is derived",
    "employer": "slip/letter: employer or business name; statement: employer named on the salary credit",
    "notes": "all data is invented; employer names are compared case-insensitively in the evaluation",
}


# --- degradations (Pillow + numpy only) ---------------------------------------
def add_noise(img: Image.Image, sigma: float, seed: int = 0) -> Image.Image:
    rng = np.random.default_rng(seed)
    arr = np.asarray(img, dtype=np.float32) + rng.normal(0, sigma, img.size[::-1])
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def degrade(img: Image.Image, kind: str) -> Image.Image:
    img = img.convert("L")
    if kind == "blurry":
        return add_noise(img.filter(ImageFilter.GaussianBlur(BLUR_RADIUS)), 3.0)
    if kind == "rotated":
        return add_noise(img.rotate(-ROTATE_DEGREES, expand=True, fillcolor=255,
                                    resample=Image.BICUBIC), 3.0)
    if kind == "low_contrast":
        arr = np.asarray(img, dtype=np.float32) / 255.0
        arr = CONTRAST_BLACK + arr * (CONTRAST_WHITE - CONTRAST_BLACK)
        return add_noise(Image.fromarray(arr.astype(np.uint8)), NOISE_SIGMA, seed=7)
    raise ValueError(kind)


def rasterise(pdf_bytes: bytes) -> Image.Image:
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        return pdf.pages[0].to_image(resolution=DPI).original.convert("L")


# --- sanity check: does the text PDF really contain the ground truth? ---------
def check_text_pdf(path: Path, d: dict, gt: dict) -> list[str]:
    with pdfplumber.open(path) as pdf:
        text = " ".join((p.extract_text() or "") for p in pdf.pages)
    shown_date = d["period"] if d.get("period_only") else fmt_date(d["date"], d["kind"], d["layout"])
    expected = [gt["applicantName"], d["employer"], shown_date]
    if d["kind"] == "BANK_STATEMENT":
        _, month_ends = build_transactions(d)
        expected += [f"{d['salary']:,}", f"{month_ends[0]:,}"]
        if d["layout"] == "A":
            expected.append(f"{gt['averageBalance']:,}")
    else:
        expected.append(f"{d['gross']:,}")
    return [e for e in expected if e.lower() not in text.lower()]


def main(out: Path) -> None:
    clean, degraded = out / "clean", out / "degraded"
    clean.mkdir(parents=True, exist_ok=True)
    degraded.mkdir(parents=True, exist_ok=True)
    gt_docs, images, problems = [], {}, []

    for d in DOCS:
        pdf = render_pdf(d)
        path = clean / d["file"]
        fields = ground_truth_fields(d)
        if d["fmt"] == "text_pdf":
            path.write_bytes(pdf)
            problems += [f"{d['file']}: missing text '{m}'" for m in check_text_pdf(path, d, fields)]
        else:
            img = rasterise(pdf)
            if d["fmt"] == "image":
                img.save(path)
                images[d["file"]] = img
            else:
                img.save(path, "PDF", resolution=DPI)
        gt_docs.append({"file": f"clean/{d['file']}", "documentType": d["kind"],
                        "format": d["fmt"], "degradation": None, "sourceFile": None,
                        "dateDerivedFromPeriod": bool(d.get("period_only")),
                        "fields": fields})

    for source, kind, name in DEGRADED:
        degrade(images[source], kind).save(degraded / name, quality=JPEG_QUALITY)
        src_entry = next(e for e in gt_docs if e["file"] == f"clean/{source}")
        gt_docs.append({"file": f"degraded/{name}", "documentType": src_entry["documentType"],
                        "format": "image", "degradation": kind, "sourceFile": src_entry["file"],
                        "dateDerivedFromPeriod": src_entry["dateDerivedFromPeriod"],
                        "fields": src_entry["fields"]})

    (out / "ground_truth.json").write_text(
        json.dumps({"definitions": DEFINITIONS, "documents": gt_docs}, indent=2), encoding="utf-8")

    print(f"{'file':<44}{'type':<16}{'format':<13}{'KB':>6}")
    for e in gt_docs:
        kb = (out / e["file"]).stat().st_size / 1024
        print(f"{e['file']:<44}{e['documentType']:<16}{e['format']:<13}{kb:>6.0f}")
    print(f"\nwrote {len(gt_docs)} files + ground_truth.json to {out}")
    if problems:
        print("\nCHECK FAILED (ground truth not found in text PDF):")
        for p in problems:
            print("  -", p)
        raise SystemExit(1)
    print("check passed: ground-truth strings found in all text PDFs")


if __name__ == "__main__":
    default_out = Path(__file__).resolve().parents[2] / "samples" / "documents"
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=default_out)
    main(ap.parse_args().out)
