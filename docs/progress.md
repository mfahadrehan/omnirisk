# OmniRisk progress log

## Day 1 - backend foundation

- Monorepo (`backend/`, `frontend/`, `ml-services/`, `docs/`), Express + TypeScript (strict), `GET /health` on port 4000.
- Native PostgreSQL 18, Prisma 6 (pinned), schema v1 and migration `20261007102011_init`: `User`, `Application`, `Asset`, `Assessment`.
- Draft API contract written (`docs/api-contract.md`).

## Day 2 - default-risk model

- Data: L&T Vehicle Loan Default (Kaggle), 233,154 rows, default rate 21.71%. Stratified 70/15/15 split (seed 42).
- Baselines: logistic regression, Random Forest, SVM (25k-row subsample). Deployed: Random Forest, 300 trees, balanced class weights, sigmoid-calibrated on validation (`default-rf-1.0.0`).
- Test split (34,974 rows): ROC-AUC 0.6222, 95% bootstrap interval [0.6155, 0.6291]. Modest discrimination, stated as such.
- Accuracy 78.30% against 78.29% for "always predict no default": always quote both.
- Risk bands (LOW below 0.1587, HIGH from 0.2707) had default rates 12.72%, 21.72%, 31.05%. SHAP top factors written to `reports/`.
- Contract v0.2 (7-feature input, confidence as data-support score).

## Day 3 - damage detector

- YOLO11n fine-tuned on CarDD (6 classes, boxes), 50 epochs on a Colab T4. TEST split (374 images): mAP50 0.706, mAP50-95 0.555. At confidence 0.35 (chosen on validation): overall precision 0.630, recall 0.608. Strong on glass_shatter, tire_flat and lamp_broken; weak on crack (mAP50-95 0.188). Details and limitations: `docs/results/damage_test_results.md`.

## Day 4 - cleanup

- damage threshold kept at 0.35 (chosen on validation, F1 flat from 0.30 to 0.45); contract examples fixed (part null) and repair-cost matrix decided as a PostgreSQL table; migration repair_cost_and_result_columns applied (RepairCost table plus valuationResult, defaultResult, decisionResult, applicantProfile); 18 RepairCost rows seeded with empty costs (real quotes still needed); psycopg added to ml-services.

## Day 4-5 - document extraction service (port 8002)

Done
- Tesseract 5.5.3 (UB-Mannheim build) through `pytesseract`; text PDFs through `pdfplumber`; scans cleaned (grayscale, resize, contrast, deskew) before OCR.
- Rule-based field extraction for salary slips, bank statements and income letters: name, employer, income, debt payments, average balance, document date, employment status. Below 0.50 confidence a field is returned as null with a warning, never guessed. Arithmetic check on salary slips (earning lines must sum to gross).
- Service: `GET /health`, `POST /v1/documents/extract`, extra `POST /v1/documents/extract/upload`. Limits: 10 MB per file, 1-5 documents, 6 pages.
- Evaluation on the laptop (`python -m src.documents.eval_documents`): 101 of 105 fields correct on 15 synthetic documents. The 4 misses are all nulls, none wrong (blurry slip and rotated statement). Details: `docs/results/document_extraction_results.md`.
- Contract 0.3-draft. Commit `bfaae93`.

Limits
- All documents are synthetic and the rules were written against the same layouts: this tests the mechanism, not real-world accuracy. Real bank statements, other employers' slips, stamps and handwriting are untested.
- Name nulling is fragile (Tesseract word confidence is version-dependent).

## Day 6-7 - market valuation and repair-cost service (port 8005)

Done
- Scraper for one source (PakWheels): robots.txt allowed the search path, delay 6 s plus jitter, 15 pages, 358 listings saved to data/processed/market_sample.csv (git-ignored). Validator: OK, 358 rows, all from pakwheels. Asking prices, one scrape date.
- Valuation: comparables (same make and model, +/-1 model year, widened to +/-2) adjusted to the target year and mileage with shared slopes; median plus 25th-75th percentile range. Fitted year effect 0.0653 per year, mileage effect -0.0014 per 10,000 km (weak), 318 rows, 45 models.
- Leave-one-out check (docs/results/market_valuation_results.md): 274 of 358 scored, 84 had no comparables. Median absolute error 7.0%, mean 10.3%, true price inside range 64.2%. Against asking prices only.
- Repair table: 18 rows (6 labels x 3 severities) loaded into RepairCost. Costs are my unverified placeholders, isIllustrative = true on all rows.
- Service: GET /health, POST /v1/valuation/estimate. Test request (Corolla 2018, 70,000 km, moderate dent + minor broken lamp): market price 4,436,000 PKR, range 3,908,000-5,231,000, 11 comparables, repair deduction 36,000, adjusted value 4,400,000, confidence 0.58, needsReview true. Costs came from the database (no CSV fallback warning).
- Contract 0.4-draft (new keys only): priceRange, needsReview, repairBreakdown[].isIllustrative; null price when no comparables.
- Full test suite: 92 passed. Commits bfaae93 (documents, Day 4-5) and d29d6eb (market, contract).

Cut: nothing from the cut list. No live scraping at request time (service uses the cached snapshot, source = cached).

Open
- Replace placeholder repair costs with dated, sourced workshop quotes.
- Confidence rule not tuned; 0.58 on the best-covered model. Cause of the wide spread not checked.
- Optional: live fetch with cached fallback; Gemini repair estimator after the decision service.
- Backend should not send the same physical damage twice (service prices every item).
- Add docs/results/market_valuation_results.md and the new api-contract.md to project knowledge.

Plan for Day 8-9: Gemini decision service on port 8004, in a new chat.

## Housekeeping before Day 8 (2026-11-03)

Done
- Checked both project zips against `PROJECT_STATUS.md`: structure, 92 collected tests, model files, results numbers all matched.
- Contract 0.5-draft (additive optional keys in the decision section: stage `warnings`, `needsReview`, `repairCostsIllustrative`, nullable `loanToAdjustedValue`).
- `PROJECT_STATUS.md` added to `docs/`; `src/market/__init__.py` added; `src/decision/` created; empty top-level service folders to be removed; README and `.env.example` brought up to date; Gemini key and model name go in the git-ignored `ml-services/.env`.
- This log gained the missing Day 1, Day 2 and Day 4-5 entries and now uses one line-ending style.

Plan for Day 8-9: Gemini decision service on port 8004, in a new chat.
