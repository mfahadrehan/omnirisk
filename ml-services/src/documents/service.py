"""Document extraction service logic (no HTTP): read -> extract -> combine documents -> contract JSON.

Several documents in one request are combined field by field: the candidate with the
highest confidence wins. A newer but blurrier document therefore cannot override a clean
older one. Conflicts are reported as warnings, never silently resolved.
"""
from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass
from typing import Optional

from .fields import NAME_MISSING_CAP, ExtractionResult, Field, extract_fields
from .reader import read_document

log = logging.getLogger("documents")

MODEL_VERSION = "doc-extract-rules-1.0.0"
# Placeholder, same value as the backend's CONFIDENCE_THRESHOLD. Not a measured value.
REVIEW_THRESHOLD = float(os.environ.get("DOC_REVIEW_THRESHOLD", "0.6"))

FIELD_ORDER = ["applicantName", "employer", "monthlyIncome", "monthlyDebtPayments",
               "averageBalance", "documentDate", "employmentStatus"]

# per-document "missing" warnings that no longer apply once another document supplied the field
MISSING_CODES = {
    "applicantName": ("applicant_name_not_found", "applicant_name_low_confidence"),
    "employer": ("employer_not_found", "employer_low_confidence"),
    "monthlyIncome": ("monthly_income_not_found", "monthly_income_low_confidence"),
    "monthlyDebtPayments": ("monthly_debt_payments_not_found", "monthly_debt_payments_low_confidence"),
    "averageBalance": ("average_balance_not_found", "average_balance_low_confidence"),
    "documentDate": ("document_date_not_found", "document_date_low_confidence"),
}


@dataclass
class DocInput:
    asset_id: str
    hint: str
    data: bytes


def _name_tokens(name: str) -> set[str]:
    return set(re.sub(r"[^a-z ]", " ", name.lower()).split())


def _same_name(a: str, b: str) -> bool:
    ta, tb = _name_tokens(a), _name_tokens(b)
    return bool(ta and tb) and (ta <= tb or tb <= ta)   # tolerates an extra middle name


def _null_field() -> dict:
    return {"value": None, "confidence": None, "source": None}


def build_response(request_id: str, application_id: Optional[str],
                   results: list[tuple[DocInput, ExtractionResult]]) -> dict:
    warnings: list[str] = []
    for _, r in results:
        warnings += [w for w in r.warnings if w not in warnings]

    extracted: dict[str, dict] = {}
    chosen: dict[str, Field] = {}
    for name in FIELD_ORDER:
        cands = [(d.asset_id, r.fields[name]) for d, r in results if r.fields[name].found]
        if not cands:
            extracted[name] = _null_field()
            continue
        asset_id, best = max(cands, key=lambda c: c[1].confidence)   # first wins on ties
        chosen[name] = best
        extracted[name] = {"value": best.value, "confidence": best.confidence,
                           "source": {"assetId": asset_id, "page": best.page}}
        values = [c[1].value for c in cands]
        if name == "applicantName" and not all(_same_name(best.value, v) for v in values):
            warnings.append("applicant_name_differs_across_documents")
        elif name in ("monthlyIncome", "monthlyDebtPayments") and len(set(values)) > 1:
            warnings.append(f"{'monthly_income' if name == 'monthlyIncome' else 'monthly_debt_payments'}"
                            "_differs_across_documents")
        for code in MISSING_CODES.get(name, ()):
            if code in warnings:
                warnings.remove(code)

    income, debt = chosen.get("monthlyIncome"), chosen.get("monthlyDebtPayments")
    dti = round(debt.value / income.value, 4) if income and debt and income.value else None

    if not income:
        overall = 0.0
    else:
        name_f = chosen.get("applicantName")
        overall = min(income.confidence, name_f.confidence if name_f else NAME_MISSING_CAP)
        if "applicant_name_differs_across_documents" in warnings:
            overall = min(overall, NAME_MISSING_CAP)
    overall = round(overall, 2)

    return {
        "requestId": request_id,
        "applicationId": application_id,
        "service": "documents",
        "modelVersion": MODEL_VERSION,
        "documents": [
            {"assetId": d.asset_id, "documentType": r.document_type, "pageCount": r.pages,
             "ocrUsed": r.ocr_used, "confidence": r.confidence}
            for d, r in results
        ],
        "extracted": extracted,
        "debtToIncomeRatio": dti,
        "confidence": overall,
        "needsReview": overall < REVIEW_THRESHOLD,
        "warnings": warnings,
    }


def process(request_id: str, application_id: Optional[str], docs: list[DocInput]) -> dict:
    results = []
    for d in docs:
        started = time.perf_counter()
        res = extract_fields(read_document(d.data), d.hint)
        log.info("requestId=%s assetId=%s type=%s pages=%d ocr=%s confidence=%.2f %.2fs",
                 request_id, d.asset_id, res.document_type, res.pages, res.ocr_used,
                 res.confidence, time.perf_counter() - started)
        results.append((d, res))
    return build_response(request_id, application_id, results)
