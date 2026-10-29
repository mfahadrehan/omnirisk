"""Read a financial document (PDF or image) into words, lines and cells with positions.

- Text PDFs: pdfplumber reads the embedded text layer (no OCR, word confidence 1.0).
- Scanned PDFs and images: cleanup (preprocess.py) then Tesseract (word confidences
  come from Tesseract, scaled 0-1).
- All coordinates are PDF points, origin top-left (OCR pixels are converted).

This module only reads. Finding fields is Step 3. Word confidence is a heuristic
signal, not a calibrated probability.

CLI:  python -m src.documents.reader samples/documents/clean/salary_slip_05.pdf
"""
from __future__ import annotations

import argparse
import io
import os
import re
import shutil
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
from PIL import Image

from .preprocess import clean_for_ocr

RENDER_DPI = 200           # PDF pages are rendered at this DPI for OCR; images are assumed to be 200 DPI
MAX_PAGES = int(os.environ.get("DOC_MAX_PAGES", "6"))
MIN_TEXT_WORDS = 20        # fewer embedded words than this => treat the page as a scan
CELL_GAP = 1.2             # a horizontal gap above CELL_GAP x line height starts a new cell
LOW_WORD_CONF = 0.60       # words below this count as "low confidence"
OCR_LOW_QUALITY = 0.70     # mean word confidence below this => ocr_low_quality_page_N (placeholder)
WINDOWS_TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


class UnreadableDocument(Exception):
    """File type unsupported, corrupt or encrypted (maps to 422 file_unreachable)."""


class OcrUnavailable(Exception):
    """Tesseract could not be found or failed (maps to 500 internal_error)."""


@dataclass
class Word:
    text: str
    x0: float
    top: float
    x1: float
    bottom: float
    conf: float            # 0-1; 1.0 for embedded text
    page: int
    source: str            # "text" or "ocr"


@dataclass
class Cell:
    text: str
    x0: float
    x1: float
    conf: float            # minimum word confidence in the cell


@dataclass
class Line:
    page: int
    top: float
    bottom: float
    cells: list[Cell]

    @property
    def text(self) -> str:
        return " ".join(c.text for c in self.cells)

    @property
    def conf(self) -> float:
        return min((c.conf for c in self.cells), default=0.0)


@dataclass
class Page:
    number: int            # 1-based
    width: float
    height: float
    words: list[Word]
    lines: list[Line]
    ocr_used: bool
    quality: dict = field(default_factory=dict)


@dataclass
class ReadResult:
    pages: list[Page]
    warnings: list[str]

    @property
    def ocr_used(self) -> bool:
        return any(p.ocr_used for p in self.pages)


# --- lines and cells ------------------------------------------------------------
_MONEY = re.compile(r"^\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2})?$|^\d+[.,]\d{2}$")


def _splits_cell(prev: "Word", cur: "Word", line_h: float) -> bool:
    gap = cur.x0 - prev.x1
    if gap > CELL_GAP * line_h:
        return True
    # tables with abutting columns: a formatted amount followed by a label starts a new cell
    return gap > 0.3 * line_h and bool(_MONEY.match(prev.text)) and cur.text[:1].isalpha()


def build_lines(words: list[Word], page_no: int) -> list[Line]:
    """Group words that share a text row, then split each row into cells at wide gaps."""
    groups: list[dict] = []
    for w in sorted(words, key=lambda w: (w.top + w.bottom) / 2):
        cy = (w.top + w.bottom) / 2
        if groups and abs(cy - groups[-1]["cy"]) <= 0.6 * groups[-1]["h"]:
            g = groups[-1]
            g["words"].append(w)
            g["cy"] += (cy - g["cy"]) / len(g["words"])
            g["h"] = statistics.median(x.bottom - x.top for x in g["words"])
        else:
            groups.append({"words": [w], "cy": cy, "h": max(w.bottom - w.top, 1.0)})
    lines = []
    for g in groups:
        ws = sorted(g["words"], key=lambda w: w.x0)
        cells: list[list[Word]] = [[ws[0]]]
        for prev, cur in zip(ws, ws[1:]):
            if _splits_cell(prev, cur, g["h"]):
                cells.append([cur])
            else:
                cells[-1].append(cur)
        lines.append(Line(
            page=page_no,
            top=min(w.top for w in ws),
            bottom=max(w.bottom for w in ws),
            cells=[Cell(" ".join(w.text for w in c), c[0].x0, c[-1].x1, min(w.conf for w in c))
                   for c in cells],
        ))
    return lines


# --- OCR --------------------------------------------------------------------------
_tesseract_ready = False


def _configure_tesseract():
    global _tesseract_ready
    import pytesseract
    if _tesseract_ready:
        return pytesseract
    cmd = os.environ.get("TESSERACT_CMD") or shutil.which("tesseract")
    if not cmd and os.path.exists(WINDOWS_TESSERACT):
        cmd = WINDOWS_TESSERACT
    if not cmd:
        raise OcrUnavailable("Tesseract not found: install it or set TESSERACT_CMD")
    pytesseract.pytesseract.tesseract_cmd = cmd
    _tesseract_ready = True
    return pytesseract


def ocr_image(img: Image.Image) -> list[tuple[str, float, int, int, int, int]]:
    """Run Tesseract; returns (text, conf 0-1, left, top, width, height) in image pixels."""
    pytesseract = _configure_tesseract()
    psm = os.environ.get("OCR_PSM", "6")
    try:
        data = pytesseract.image_to_data(
            img, lang="eng", config=f"--oem 1 --psm {psm}",
            output_type=pytesseract.Output.DICT, timeout=60)
    except Exception as exc:  # TesseractError, timeout, missing binary
        raise OcrUnavailable(f"Tesseract failed: {exc}") from exc
    out = []
    for i, text in enumerate(data["text"]):
        text = text.strip()
        conf = float(data["conf"][i])
        if text and conf >= 0:
            out.append((text, conf / 100.0, int(data["left"][i]), int(data["top"][i]),
                        int(data["width"][i]), int(data["height"][i])))
    return out


def _ocr_page(img: Image.Image, number: int, binarize: bool) -> Page:
    started = time.perf_counter()
    cleaned = clean_for_ocr(img, binarize=binarize)
    raw = ocr_image(cleaned.image)
    f = 72.0 / (RENDER_DPI * cleaned.scale)  # cleaned pixels -> PDF points
    words = [Word(t, l * f, tp * f, (l + w) * f, (tp + h) * f, c, number, "ocr")
             for t, c, l, tp, w, h in raw]
    confs = [w.conf for w in words]
    quality = {
        "nWords": len(words),
        "meanWordConf": round(statistics.fmean(confs), 3) if confs else 0.0,
        "lowConfWordRatio": round(sum(c < LOW_WORD_CONF for c in confs) / len(confs), 3) if confs else 1.0,
        "deskewAngle": cleaned.deskew_angle,
        "sharpness": round(cleaned.sharpness, 1),
        "contrast": round(cleaned.contrast, 1),
        "ocrSeconds": round(time.perf_counter() - started, 2),
    }
    w_pt, h_pt = cleaned.image.width * f, cleaned.image.height * f
    return Page(number, w_pt, h_pt, words, build_lines(words, number), True, quality)


# --- public API -------------------------------------------------------------------
def detect_kind(data: bytes) -> str:
    """'pdf' or 'image' from the file's magic bytes (the declared content type is not trusted)."""
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:8] == b"\x89PNG\r\n\x1a\n" or data[:3] == b"\xff\xd8\xff":
        return "image"
    raise UnreadableDocument("unsupported file type (expected PDF, PNG or JPEG)")


def read_document(data: bytes, binarize: bool | None = None) -> ReadResult:
    if binarize is None:
        binarize = os.environ.get("OCR_BINARIZE", "0") == "1"  # off: did not help on our samples
    pages: list[Page] = []
    warnings: list[str] = []
    if detect_kind(data) == "image":
        try:
            img = Image.open(io.BytesIO(data))
            img.load()
        except Exception as exc:
            raise UnreadableDocument(f"image could not be decoded: {exc}") from exc
        pages.append(_ocr_page(img, 1, binarize))
    else:
        try:
            pdf = pdfplumber.open(io.BytesIO(data))
        except Exception as exc:
            raise UnreadableDocument(f"PDF could not be opened: {exc}") from exc
        with pdf:
            if len(pdf.pages) > MAX_PAGES:
                warnings.append(f"page_limit_exceeded_first_{MAX_PAGES}_read")
            for i, pg in enumerate(pdf.pages[:MAX_PAGES], start=1):
                words = [Word(w["text"], w["x0"], w["top"], w["x1"], w["bottom"], 1.0, i, "text")
                         for w in pg.extract_words()]
                if len(words) >= MIN_TEXT_WORDS:
                    pages.append(Page(i, float(pg.width), float(pg.height), words,
                                      build_lines(words, i), False, {"nWords": len(words)}))
                else:
                    img = pg.to_image(resolution=RENDER_DPI).original
                    pages.append(_ocr_page(img, i, binarize))
    for p in pages:
        if p.ocr_used:
            if p.quality["nWords"] == 0:
                warnings.append(f"no_text_found_page_{p.number}")
            elif p.quality["meanWordConf"] < OCR_LOW_QUALITY:
                warnings.append(f"ocr_low_quality_page_{p.number}")
    return ReadResult(pages, warnings)


# --- CLI ------------------------------------------------------------------------------
def _main() -> None:
    ap = argparse.ArgumentParser(description="Print what the reader sees in a document")
    ap.add_argument("path", type=Path)
    ap.add_argument("--binarize", action="store_true", help="threshold (Otsu) before OCR; default is the grey image")
    ap.add_argument("--psm", help="Tesseract page segmentation mode (default 6)")
    args = ap.parse_args()
    if args.psm:
        os.environ["OCR_PSM"] = args.psm
    res = read_document(args.path.read_bytes(), binarize=args.binarize)
    for p in res.pages:
        print(f"--- page {p.number}  ocr_used={p.ocr_used}  {p.quality}")
        for i, ln in enumerate(p.lines):
            print(f"L{i:02d} c{ln.conf:.2f}  " + " | ".join(c.text for c in ln.cells))
    print("warnings:", res.warnings)


if __name__ == "__main__":
    _main()
