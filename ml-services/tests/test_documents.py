"""Tests for the document extraction service (src/documents).

Sample documents are regenerated into a temp folder by make_samples (deterministic, fake
data), so the tests do not depend on committed files. Tests that need OCR are skipped when
Tesseract is not installed. OCR-dependent assertions are limited to one clear case each,
because exact OCR output can differ between Tesseract versions.
"""
from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("reportlab")
pytest.importorskip("pdfplumber")
from fastapi.testclient import TestClient  # noqa: E402

from src.documents import api, make_samples, reader  # noqa: E402
from src.documents.fields import extract_fields, parse_amount, parse_date  # noqa: E402
from src.documents.reader import Cell, Line, Page, ReadResult  # noqa: E402
from src.documents.service import REVIEW_THRESHOLD  # noqa: E402


def _ocr_available() -> bool:
    try:
        import pytesseract
        reader._configure_tesseract()
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


needs_ocr = pytest.mark.skipif(not _ocr_available(), reason="Tesseract not installed")

FIELDS = ["applicantName", "employer", "monthlyIncome", "monthlyDebtPayments",
          "averageBalance", "documentDate", "employmentStatus"]


@pytest.fixture(scope="session")
def samples(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("documents")
    make_samples.main(out)
    return out


@pytest.fixture()
def client():
    with TestClient(api.app, raise_server_exceptions=False) as c:
        yield c


def upload(client, path: Path, **params):
    return client.post("/v1/documents/extract/upload", params=params, content=path.read_bytes())


# --- health and contract shape ----------------------------------------------------------
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "documents", "modelVersion": api.MODEL_VERSION}


def test_text_pdf_returns_contract_shape_and_correct_values(client, samples):
    r = upload(client, samples / "clean" / "salary_slip_05.pdf", requestId="r1", applicationId="a1")
    assert r.status_code == 200
    body = r.json()
    assert body["requestId"] == "r1" and body["applicationId"] == "a1"
    assert body["service"] == "documents"
    assert set(body["extracted"]) == set(FIELDS)
    for f in FIELDS:
        assert set(body["extracted"][f]) == {"value", "confidence", "source"}
    assert body["extracted"]["monthlyIncome"]["value"] == 112400
    assert body["extracted"]["applicantName"]["value"] == "Usman Adeel Khokhar"
    assert body["extracted"]["documentDate"]["value"] == "2026-07-31"
    assert body["extracted"]["monthlyDebtPayments"] == {"value": None, "confidence": None, "source": None}
    assert "date_derived_from_period" in body["warnings"]
    assert body["documents"][0]["ocrUsed"] is False
    assert 0.0 <= body["confidence"] <= 1.0
    assert body["needsReview"] == (body["confidence"] < REVIEW_THRESHOLD)


def test_contract_route_with_file_url_and_debt_ratio(client, samples):
    url = (samples / "clean" / "salary_slip_02.pdf").as_uri()
    r = client.post("/v1/documents/extract", json={
        "requestId": "req-9", "applicationId": "app-9",
        "documents": [{"assetId": "doc-1", "fileUrl": url, "documentType": "SALARY_SLIP"}]})
    assert r.status_code == 200
    body = r.json()
    assert body["requestId"] == "req-9" and body["applicationId"] == "app-9"
    assert body["extracted"]["monthlyIncome"]["source"]["assetId"] == "doc-1"
    assert body["extracted"]["monthlyDebtPayments"]["value"] == 32000
    assert body["debtToIncomeRatio"] == pytest.approx(32000 / 210000, abs=1e-4)


# --- review flag ---------------------------------------------------------------------------
@needs_ocr
def test_blurry_document_is_flagged_for_review_and_not_guessed(client, samples):
    r = upload(client, samples / "degraded" / "salary_slip_03_blurry.jpg")
    assert r.status_code == 200
    body = r.json()
    assert body["needsReview"] is True
    assert body["confidence"] == 0.0
    assert body["extracted"]["monthlyIncome"]["value"] is None      # null, never a wrong number
    assert "ocr_low_quality_page_1" in body["warnings"]


@needs_ocr
def test_clean_png_is_read_by_ocr(client, samples):
    body = upload(client, samples / "clean" / "salary_slip_03.png").json()
    assert body["documents"][0]["ocrUsed"] is True
    assert body["extracted"]["monthlyIncome"]["value"] == 98500
    assert body["needsReview"] is False


def test_two_people_in_one_request_is_flagged(client, samples):
    docs = [{"assetId": "a", "fileUrl": (samples / "clean" / "salary_slip_01.pdf").as_uri()},
            {"assetId": "b", "fileUrl": (samples / "clean" / "bank_statement_01.pdf").as_uri()}]
    body = client.post("/v1/documents/extract",
                       json={"requestId": "r", "applicationId": "a", "documents": docs}).json()
    assert "applicant_name_differs_across_documents" in body["warnings"]
    assert body["confidence"] <= 0.5 and body["needsReview"] is True


# --- validation and errors -------------------------------------------------------------------
def _is_error(r, status, code):
    assert r.status_code == status
    err = r.json()
    assert set(err) == {"requestId", "error"}
    assert err["error"]["code"] == code and err["error"]["message"]


def test_empty_upload_rejected(client):
    _is_error(client.post("/v1/documents/extract/upload", content=b""), 422, "invalid_input")


def test_wrong_file_type_rejected(client):
    _is_error(client.post("/v1/documents/extract/upload", content=b"hello world"), 422, "invalid_input")


def test_corrupt_pdf_is_file_unreachable(client):
    _is_error(client.post("/v1/documents/extract/upload", content=b"%PDF-1.4 garbage"), 422, "file_unreachable")


def test_invalid_json_body_keeps_request_id(client):
    r = client.post("/v1/documents/extract",
                    json={"requestId": "r-keep", "applicationId": "a", "documents": []})
    _is_error(r, 422, "invalid_input")
    assert r.json()["requestId"] == "r-keep"


def test_missing_file_and_bad_scheme(client, tmp_path):
    missing = (tmp_path / "nope.pdf").as_uri()
    for url, code in ((missing, "file_unreachable"), ("ftp://x/y.pdf", "invalid_input")):
        r = client.post("/v1/documents/extract", json={
            "requestId": "r", "applicationId": "a", "documents": [{"assetId": "z", "fileUrl": url}]})
        _is_error(r, 422, code)


def test_oversized_file_rejected(client, samples, monkeypatch):
    monkeypatch.setattr(api, "MAX_BYTES", 1000)
    _is_error(upload(client, samples / "clean" / "bank_statement_01.pdf"), 422, "invalid_input")


# --- unit tests: parsing and the arithmetic cross-check ------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("PKR 59,100", 59100), ("145,000.00", 145000), ("59.100", 59100), ("320,000/-", 320000),
    ("08.05.2023", None), ("0000-00000000-00", None), ("Basic Salary", None),
])
def test_parse_amount(text, expected):
    assert parse_amount(text) == expected


@pytest.mark.parametrize("text,iso", [
    ("28/09/2026", "2026-09-28"), ("28 Sep 2026", "2026-09-28"), ("September 28, 2026", "2026-09-28"),
    ("2026-09-28", "2026-09-28"), ("WO Sep 2026", None), ("31/02/2026", None),
])
def test_parse_date(text, iso):
    d = parse_date(text)
    assert (d.isoformat() if d else None) == iso


def _slip(gross: str) -> ReadResult:
    rows = [["SALARY SLIP"], ["Employee Name:", "Test Person"], ["Earnings", "Amount"],
            ["Basic Salary", "PKR 59,100"], ["House Rent Allowance", "PKR 29,550"],
            ["Utilities Allowance", "PKR 9,850"], ["Gross Salary", gross], ["Total Deductions", "PKR 4,900"]]
    lines = [Line(1, i * 14.0, i * 14.0 + 10, [Cell(t, j * 100.0, j * 100.0 + 50, 1.0) for j, t in enumerate(r)])
             for i, r in enumerate(rows)]
    return ReadResult([Page(1, 595, 842, [], lines, False, {})], [])


def test_income_nulled_when_components_do_not_add_up():
    bad = extract_fields(_slip("PKR 96,500"))
    assert bad.fields["monthlyIncome"].value is None
    assert "income_components_mismatch" in bad.warnings
    assert bad.confidence == 0.0
    good = extract_fields(_slip("PKR 98,500"))
    assert good.fields["monthlyIncome"].value == 98500
    assert "income_components_mismatch" not in good.warnings
