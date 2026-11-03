# OmniRisk: Project Status and Handoff

**Last updated:** 2026-11-03, housekeeping before Day 8 done (contract 0.5-draft, repo fixes); Day 6-7 done (market valuation and repair-cost service, port 8005; 92 tests pass on the laptop; commits `bfaae93` and `d29d6eb`; some housekeeping still to verify) | **API contract:** `0.5-draft` | **Next:** Day 8-9 Gemini decision service (8004)

## 0. How to use this file (for a new chat)
1. Read this file, then `docs/api-contract.md` (the source of truth for JSON shapes).
2. The original specs are `OmniRisk.docx` and `OmniRisk_Animated.pptx` in project knowledge. Where this file or the contract differs from them, section 6 says why.
3. Continue from section 9 ("Next steps"). Do not redo finished steps. Ask Fahad for the output of his latest commands only when needed. **One chat per day:** do not reopen Days 1-7 unless Fahad asks; numbers from an assistant's own sandbox are never results (only Fahad's laptop output counts).
4. Follow the working agreement in section 1.
5. Results and limitations of the finished models are in `docs/results/damage_test_results.md`, `docs/results/document_extraction_results.md`, `docs/results/market_valuation_results.md` and `ml-services/reports/`. A 3-slide progress deck exists (`OmniRisk_Progress.pptx`).

## Where we stopped (read this first)
- Days 1-7 are done and committed (section 4). **Day 6-7 (market valuation and repair cost, port 8005) is finished and was tested on Fahad's laptop**: `POST /v1/valuation/estimate` returned market price, repair deduction and adjusted value for a real request (section 4, "Day 6-7"). Do not redo it; do not change its contract.
- **Not yet confirmed (check with commands, do not assume):** the commit of `docs/progress.md` (message "docs: progress entry for Day 6-7"; the entry itself is saved); a push to any remote (the commit hashes must exist for the partner); re-upload of `docs/api-contract.md` (0.4-draft) and `docs/results/market_valuation_results.md` to project knowledge, and removal of the old 0.3-draft contract file there; the partner hand-over message (drafted, sending not confirmed); sending `data/processed/market_sample.csv` to the partner (it is git-ignored and the service cannot start without it).
- **Next: Day 8-9, Gemini decision service (port 8004).** Read contract section 6 first. Ask Fahad ONE question before coding: does he have a Gemini API key, and which model name works on it (check the current API docs; do not guess model names).
- **Timeline (settled):** the whole project is 14 days, Days 1-7 done. 8-9 Gemini decision service; 10-11 orchestration, `/api/assess` and dashboard (partner starts earlier, in parallel); 12 end-to-end rehearsal and fixes; 13-14 report, viva prep, Azure only if time. **Cut order if behind:** Azure, scraper (already cut down to a cached snapshot), extra document types, dashboard polish. Telematics/audio is out of scope: mention as future work.
- **Still open (none blocks Day 8):** (a) real, dated PKR repair quotes to replace the placeholder estimates; (b) a Gemini-based repair-cost estimator: Fahad has not decided (proposed as an optional add-on after the decision service, table stays default and fallback); (c) live market fetching with the cached snapshot as fallback: not built; needs the real PakWheels URL pattern for a make/model/year filter, checked against robots.txt; undecided; (d) the Corolla demo case gets `needsReview` true at confidence 0.58 and the cause of its wide price spread is unchecked (see section 8); (e) the partner must run `npx prisma migrate dev` after pulling; (f) optional `damage_v2` experiment below.
- Optional background experiment (not started): train `damage_v2` on Colab (`yolo11s.pt`, imgsz 800, `RUN_NAME="damage_v2"`, batch 8 if out of memory) and compare with v1 on VALIDATION only (v1: mAP50 0.698, mAP50-95 0.554, last-epoch wobble about 0.005). If adopted: keep v1 as `damage_best_v1.pt`, set `IMGSZ` in `src/damage/detector.py` to the training size, re-time with `predict_cli`, run `eval_damage.ipynb` once for v2 test numbers. The default-risk model has no real headroom (accuracy ceiling 78.3%).

## 1. Working agreement (how Fahad wants to work)
- Claude is the technical partner. **Fahad = AI/ML. His partner = platform** (backend, frontend, infrastructure).
- University project: 2-person team, about one month, evaluated by a **report, a demo and a viva**.
- Prioritise a **working end-to-end demo** over extra features. **Telematics/audio is the first thing to cut.**
- Work **step by step and wait for Fahad to confirm each step** before the next.
- Give working code with short explanations he can defend in the viva. Say when something is simplified. Test code on synthetic data before handing it over when possible.
- **Never invent numbers.** Report only what the code printed. Be honest about model limitations.
- **Flag anything that differs from the spec or the API contract.**
- Keep API contracts consistent across chats. Any shape change bumps the contract version, gets a changelog line, and the file is re-uploaded to project knowledge.
- Environment: Windows, PowerShell, VS Code. Run ML commands from `C:\Users\mfaha\omnirisk\ml-services` with `.venv` active. Extract zips with **absolute** destination paths.
- Ask at most one question per reply. Give PowerShell commands **one at a time** (long pasted lines get cut off).
- **Where files live:** the laptop repo holds code, tests, notebooks, docs, small reports and `damage_best.pt` (git for everything except ignored big files). Google Drive (`MyDrive/omnirisk`) is only the Colab workspace: `cardd_det.zip`, a copy of `eval_utils.py`, `runs/`, `results/`. Never edit code on Drive. Copies move one way: code repo -> Drive when Colab imports it, results Drive -> repo.

## 2. The project
OmniRisk is a B2B SaaS "AI underwriter" for auto finance. Pipeline: CNN car-damage detection, OCR/NLP document extraction, default prediction (Random Forest/SVM), market price data, PKR repair-cost lookup, Gemini multi-agent reasoning that produces a risk score and recommendation, SHAP/LIME explainability, and a human-in-the-loop flag for low-confidence cases.

Stack: React frontend; Node.js/Express/TypeScript backend; PostgreSQL + Prisma; Python for ML and scraping; Gemini API; Azure if time allows.

## 3. Repo layout (`C:\Users\mfaha\omnirisk`)
```
backend/        Express + TypeScript (strict), Prisma 6, /health only so far
frontend/       placeholder
docs/           api-contract.md, PROJECT_STATUS.md, progress.md, results/ (damage test results, plots, training logs)
ml-services/
  src/default_risk/   config, data, pipeline, prepare, baselines, finalize, predict, explain,
                      accuracy_report, portfolio_report, ceiling_test, api (FastAPI, port 8003)
  src/damage/         classes, verify_data, coco_to_yolo, eval_utils, severity, quality, images,
                      detector, engine, api (FastAPI, port 8001), predict_cli
                      + severity_thresholds.json, quality_thresholds.json (service config, committed)
  src/documents/      make_samples, preprocess, reader, fields, service, api (FastAPI, port 8002), eval_documents
  samples/documents/  clean/ (12), degraded/ (3), ground_truth.json: FAKE data, committed
  tests/              92 tests (65 earlier + 26 in test_documents.py + 1 in test_market.py)
  notebooks/          01_explore_loan_data, train_damage, eval_damage (the last two run on Colab)
  reports/            committed tables and figures (default risk; reports/damage/ for CarDD)
  data/raw/loan/      train.csv, test.csv, data_dictionary.csv (git-ignored)
  data/raw/cardd/     CarDD_COCO (git-ignored); data/yolo/cardd_det(.zip) converted dataset (git-ignored)
  models/             default_risk_v1.joblib, damage_best.pt (git-ignored; regenerate or copy)
  src/decision/   Day 8 service goes here (`__init__.py` only so far). The empty top-level folders `decision/`, `damage/`, `default-risk/`, `documents/`, `market/` are leftovers and are deleted
  src/market/         scrape_listings, valuation, repair, api (FastAPI, port 8005), seed_repair_costs,
                      repair_costs_seed.csv, market_sample_template.csv, valuation_params.json (service config, committed)
  data/processed/market_sample.csv   358 scraped listings (git-ignored; send to the partner separately)
  data/raw/market/page1.html         one saved search page (git-ignored)
```
Git-ignored: `.env`, `data/`, `models/`, `.venv`, `node_modules`, `*.pt`, `*.joblib`.

## 4. What is done
### Day 1: backend foundation
- Monorepo, Express + TypeScript (strict), `GET /health` (port 4000), native PostgreSQL 18, Prisma 6 (pinned) schema v1 and migration `20261007102011_init`: `User`, `Application`, `Asset`, `Assessment`.

### Day 2: default-risk model
- L&T Vehicle Loan Default (Kaggle), 233,154 rows, default rate 21.71%. Pipeline, stratified 70/15/15 split (seed 42), baselines, calibration, SHAP, `predict()`, extra reports, contract v0.2.

### Day 3: damage detector and services
- **Default-risk FastAPI wrapper** (port 8003): `GET /health`, `POST /v1/default-risk/predict`, contract error shapes.
- **CarDD verified** (`verify_data`): 4,000 images, no problems, no leakage, 6 classes (dent, scratch, crack, glass_shatter, lamp_broken, tire_flat). Splits: train 2,816 images / 6,211 boxes; val 810 / 1,744; test 374 / 785. All boxes have polygon masks.
- **Converted to YOLO detection format** (`coco_to_yolo`): boxes, original split, images re-encoded without EXIF and capped at 960 px (zip 808 MB). Self-check against COCO counts passed. No image had an EXIF rotation tag.
- **Trained on Colab T4** (`train_damage.ipynb`): YOLO11n, COCO-pretrained, 640 px, 50 epochs (0.576 h, no early stop), seed 42, Ultralytics 8.4.176, `cache=ram` (not bit-for-bit reproducible). Weights `damage_best.pt` (5.5 MB). `best.pt` and `last.pt` are equivalent in practice (last epochs within 0.002 of each other).
- **Evaluated once on the test split** (`eval_damage.ipynb`, `eval_utils`): threshold 0.35 chosen on validation (best overall F1), IoU 0.5 matching. See section 5.
- **Severity heuristic** (`severity.py`): areaRatio = box area / image area; minor below 0.03653, severe from 0.15532 (terciles of train box areas). Heuristic, cannot be scored.
- **Photo-quality flags** (`quality.py`): blurry (sharpness < 49.04), low_light (brightness < 64.18), reflection (> 15.64% near-white pixels), low_resolution (shortest side < 320 px, fixed rule). First three are percentiles (2%) of the CarDD train photos. Heuristics, cannot be scored.
- **Damage service** (`src/damage/api.py`, port 8001): `POST /v1/damage/detect` (contract, `fileUrl` http(s) or file:///), extra `POST /v1/damage/detect/upload` (raw photo body), `GET /health`. Model loaded and warmed up at startup (14.8 s measured on the laptop). Measured on Fahad's laptop CPU: median 0.15 s per photo (5 runs, one photo; decode + quality checks + detection).
- 65 automated tests pass. A 3-slide progress deck was made for the supervisor.

### Day 4 cleanup (before OCR), committed
- **Threshold decision:** the damage confidence threshold stays **0.35**. It was chosen on validation (1,744 boxes) and F1 is flat: 0.6121 at 0.30, 0.6145 at 0.35, 0.6142 at 0.40, 0.6138 at 0.45. At 0.35 the model predicts 1,543 boxes against 1,744 true ones (0.30 predicts 1,677). The test split was used once and must not be used for tuning. Per-class thresholds were rejected (no per-class validation data, small expected gain).
- **Contract:** examples in sections 5 and 6 fixed (`part: null`); open question 5 resolved; changelog lines added. Version stays `0.2-draft`.
- **Repair-cost matrix is a PostgreSQL table** `RepairCost` (`id`, `label`, `severity`, `costPkr Int?`, `source String?`, `isIllustrative Boolean` default true, `updatedAt`; unique on `label` + `severity`). Migration `20261027085557_repair_cost_and_result_columns` (Prisma 6) also added `Assessment.valuationResult`, `defaultResult`, `decisionResult` and `Application.applicantProfile` (all `Json?`). Applied on Fahad's local database only.
- **Seeded:** `ml-services/src/market/repair_costs_seed.csv` (6 labels x 3 severities = 18 rows, `costPkr` and `source` EMPTY, `isIllustrative` true), loaded by `ml-services/src/market/seed_repair_costs.py` (reads `DATABASE_URL` from the environment or `backend/.env`, inserts only missing rows, `--update` overwrites). Second run inserted 0 rows, so it is safe to re-run. No prices were invented.
- `psycopg[binary]` 3.3.6 added to `requirements.txt` and the lock file. The seed script has no pytest test; the loader that reads the table belongs to the market service and is not written yet.
- `damage_test_results.md` was checked against this file: numbers match. It adds Wilson intervals (crack recall about 0.21 to 0.42, tire_flat about 0.65 to 0.91). Evaluation ran on Ultralytics 8.4.177, training on 8.4.176; state this in the report.

### Days 4-5: document extraction service (port 8002)
- **OCR tool:** Tesseract 5.5.3 (UB-Mannheim Windows build) installed at `C:\Program Files\Tesseract-OCR` on Fahad's laptop, used through `pytesseract`. Found via env `TESSERACT_CMD`, then PATH, then that default path. EasyOCR was **not** implemented (not needed; all OCR goes through one function, `ocr_image` in `reader.py`).
- **Samples** (`python -m src.documents.make_samples`, deterministic, invented data, each page footer says SYNTHETIC SAMPLE): 12 clean documents (6 salary slips in layouts A-D as text PDF, PNG and image-only scanned PDF; 4 bank statements; 2 income letters, one self-employed) + 3 degraded copies (blurry slip, 6-degree rotated statement, low-contrast letter) + `ground_truth.json`. Layouts C and D imitate the **structure** of a real company slip (two-column boxes, Present Salary / Total Payments / Net Payable Amount, pay period but no issue date) with fake data. **The real slip PDF contains CNIC, bank account, EOBI and father's name: it must never be committed or uploaded to project knowledge.**
- **Reader** (`reader.py`, `preprocess.py`): text PDFs via pdfplumber (word confidence 1.0); scans and images via cleanup (grayscale, resize, contrast stretch, deskew by projection profile) then Tesseract (`--oem 1 --psm 6`, env `OCR_PSM`); words become lines and cells (cells split at wide gaps, and where a formatted amount is followed by a label, found because the real slip has abutting columns). Otsu thresholding is implemented but **off by default** (`OCR_BINARIZE=1` turns it on) because it did not help in the assistant's sandbox check; Fahad's own comparison is in section 7 of `document_extraction_results.md` (not yet seen by the assistant).
- **Fields** (`fields.py`): applicantName, employer, monthlyIncome, monthlyDebtPayments, averageBalance, documentDate, employmentStatus (+ debtToIncomeRatio). Per-field confidence = base per rule x lowest OCR word confidence in the cells used (design constants). Below 0.50 the field is returned null with a `<field>_low_confidence` warning. Slip income: gross or total earnings first, then Present Salary, then Total Payments; a net figure is never returned. **Arithmetic cross-check:** the earning lines above a gross figure must sum to it, otherwise income is nulled with `income_components_mismatch` (added after real OCR on the blurry slip read 98,500 as 96,500 at 0.67 confidence). Bank statement income = median salary credit (a net figure, base confidence 0.70).
- **Service** (`service.py`, `api.py`): `GET /health`; `POST /v1/documents/extract` (contract, `fileUrl` http(s) or file:///); extra `POST /v1/documents/extract/upload` (raw file body, optional query `documentType`, `requestId`, `applicationId`, `assetId`). Limits (design constants): 10 MB per file (`DOC_MAX_BYTES`), 1-5 documents, 6 pages, 10 s download timeout, file type by magic bytes (PDF, PNG, JPEG), review threshold `DOC_REVIEW_THRESHOLD` default 0.6, `DOC_ALLOW_FILE_URLS` default on. Several documents: per field the highest-confidence candidate wins; different names across documents cap confidence at 0.50 and add `applicant_name_differs_across_documents`. If any document fails, the whole request fails (422). Run: `uvicorn src.documents.api:app --port 8002`.
- **Evaluation on Fahad's laptop** (`python -m src.documents.eval_documents`, console output): **101 of 105 fields correct** on the 15 synthetic documents. The 4 misses are all **nulls, none wrong**: blurry slip (name, income, date) and rotated statement (name). Flagged for review: the blurry slip (confidence 0.0) and the rotated statement (0.50). The other 13 documents had every field correct. These documents are synthetic and the rules were written against the same layouts: this tests the mechanism, not real-world accuracy. A correct name can be nulled when Tesseract gives a low word confidence on a clean image (on `bank_statement_03.png` in the assistant's sandbox, on the rotated statement on Fahad's laptop): the 0.50 cutoff is fragile and version-dependent.
- **Blurry slip result on the laptop (HTTP):** `confidence 0.0`, `needsReview true`, warnings include `ocr_low_quality_page_1` and `income_components_mismatch`; it still returns the employer (0.75) and a weak "salaried" status (0.7).
- **Tests:** `tests/test_documents.py`, 26 tests (shape, values, review flag, errors, parsing, arithmetic check); full suite **91 passed** on the laptop.
- **Contract 0.3-draft** (see section 7).

### Day 6-7: market valuation and repair-cost service (port 8005)
- **Scraper** (`scrape_listings.py`, one source: PakWheels used-car search pages). Modes: `--check` (robots.txt verdict), `--inspect` (fetch page 1, save HTML, show parse), `--run`, `--from-html FILE`, `--validate CSV`. robots.txt is read before every request (`urllib.robotparser`); requests identify the project honestly (env `SCRAPER_CONTACT`); delay 6 s plus jitter (more if robots.txt gives a Crawl-delay); at most 15 pages; stops at the first 403/429/503 or captcha; plain `requests`, **no `undetected_chromedriver`** (the spec's "bypass anti-bot measures" conflicts with respecting robots.txt and terms; see section 6). On Fahad's laptop: robots.txt allowed the search path (no crawl-delay); `--inspect` parsed 26 rows from page 1; `--run` collected **358 listings over 15 pages** (20 to 25 per page); `--validate` printed OK, all 358 rows from pakwheels. Scraped 2026-10-29. Largest models: Corolla 44, Civic 26, Mehran 25, City 23, Cultus 21, Alto 20, Wagon 14, Yaris 10, Sportage 8, Vezel 7, Vitz 7. Fields: make, model, variant, year, mileage_km, price_pkr, city, listing_id, source, scraped_at, url. Identity fields come from the listing URL pattern; price and mileage from the card text. Model is the first word after the make ("Corolla Cross" becomes model Corolla, variant Cross); the valuation ignores `variant`. **Not confirmed:** that Fahad read PakWheels' terms of use, and a spot check of parsed rows against live pages. Fallback if blocked: `--from-html` on a page saved from the browser, or a hand-entered CSV from `market_sample_template.csv` (never invented prices).
- **Valuation** (`valuation.py`): fit `log(price) = intercept per make+model + beta*year + gamma*(km/10,000)` with shared slopes; comparables = same make+model within +/-1 model year (widened to +/-2 if fewer than 5); each comparable price is moved to the target year and mileage; `marketPrice` = median of the adjusted prices (rounded to 1,000 PKR); range = 25th to 75th percentile, never narrower than +/-10% of the median. "Corolla Altis" falls back to "Corolla". Slopes that make no economic sense (beta below 0, gamma above 0) would be clamped to 0 and recorded; none were. **Fitted on the laptop** (`python -m src.market.valuation fit`, saved in `valuation_params.json`): beta 0.0653 per year, gamma -0.0014 per 10,000 km (weak), 318 rows, 45 models.
- **Confidence (heuristic, a measure of data support, not of price accuracy):** `0.9 x min(comparables/10, 1) x (1 - min(IQR/median, 0.5))`, minus 0.05 for `cached` (always applied), minus 0.05 if mileage is missing, capped at 0.55 with fewer than 5 comparables, minus 0.15 if any damage is unmapped. `needsReview` = confidence below `CONFIDENCE_THRESHOLD` (default 0.6) or fewer than 5 comparables or unmapped damage. All constants are design choices, not measured.
- **Leave-one-out check** (`python -m src.market.valuation eval`, laptop output, written to `docs/results/market_valuation_results.md`): 358 listings, 274 scored, **84 had no comparables (23.5%)**. Median absolute error **7.0%**, mean **10.3%**; true price inside the returned range **64.2%**. By comparable count: 1-4 comparables 130 listings, 7.9% median error, 58.5% inside range; 5-9: 118, 6.5%, 70.3%; 10-19: 26, 6.8%, 65.4%. Errors are against ASKING prices, not sale prices. Coverage is the main limit: about 60% of listings were null or below 5 comparables in this test (leave-one-out is somewhat pessimistic, the live service has one more comparable). Demo with well-covered models (Corolla, Civic, Mehran, City, Cultus, Alto, Wagon). The price range is not a confidence interval.
- **Repair costs:** `RepairCost` table stays the source of truth (matches contract open question 5). `repair.py` reads it with psycopg (read-only, `DATABASE_URL` from the environment or `backend/.env`, `?schema=public` stripped) and falls back to `repair_costs_seed.csv` if the database is unreachable (warning `repair_costs_from_csv_fallback`). Pricing is by `label` + `severity` (`part` ignored); an empty or missing cost goes to `unmappedDamage`. **The 18 cost figures are the assistant's unverified placeholders** (a web search found no usable Pakistani source), source text "ESTIMATE unverified - replace with workshop quote", `isIllustrative` true on every row. PKR minor / moderate / severe: dent 10,000 / 28,000 / 65,000; scratch 5,000 / 15,000 / 35,000; crack 8,000 / 25,000 / 60,000; glass_shatter 12,000 / 25,000 / 55,000; lamp_broken 8,000 / 25,000 / 60,000; tire_flat 1,000 / 18,000 / 40,000. Loaded with `python src\market\seed_repair_costs.py --update` ("CSV rows: 18 | inserted/updated: 18 | rows in table: 18"). The label strings are the damage service's (`dent, scratch, crack, glass_shatter, lamp_broken, tire_flat`, snake_case).
- **Service** (`api.py`; run `uvicorn src.market.api:app --port 8005`): `GET /health` (status, modelVersion, number of listings); `POST /v1/valuation/estimate`; `modelVersion` `market-1.0.0`. Listings come from `samples/market/market_sample.csv` if present, else `data/processed/market_sample.csv` (env `MARKET_CSV` overrides); `source` is always `cached` and `listingsFetchedAt` is the newest `scraped_at`. Adjusted value = market price minus repair deduction, never below zero; with no comparables `marketPrice`, `priceRange`, `adjustedValue` are null, `confidence` 0, `needsReview` true, warning `no_comparables` (repair deduction is still computed). Invalid input gives 422 `invalid_input` in the contract error shape with `requestId` echoed; other severity values than minor/moderate/severe are rejected; unknown labels are accepted and go to `unmappedDamage`. The service prices every damage item it receives and does not merge duplicates.
- **Laptop test request** (Corolla 2018, 70,000 km; items typed by hand: moderate dent, minor lamp_broken): market price **4,436,000 PKR**, range 3,908,000 to 5,231,000, 11 comparables, repair deduction 36,000, adjusted value 4,400,000, confidence **0.58**, `needsReview` **true**, warnings `["repair_costs_illustrative"]` (no CSV-fallback warning, so costs were read from PostgreSQL). The wide spread behind the 0.58 has not been investigated (guess, unverified: variants mixed under one model name).
- **Test:** `tests/test_market.py`, one test on synthetic data with the database patched out (shape, arithmetic, zero floor, null price, 422 shape); full suite **92 passed** on the laptop.
- **Contract 0.4-draft** (section 7). Commits `bfaae93` (documents, Day 4-5) and `d29d6eb` (market, contract 0.3 and 0.4, requirements).
- **Requirements:** `requirements.txt` refreshed (typo `httpx2v` fixed to `httpx2>=2.13`; added `requests`, `beautifulsoup4`, `pytesseract`, `pdfplumber`, `reportlab`, `pillow`, `opencv-python`, `ultralytics`; `psycopg[binary]>=3.3`); lock file regenerated as plain text (10 lines added, none removed).

## 5. Key results (all from the code's own output)
### Default-risk model (`default-rf-1.0.0`), test split 34,974 rows
| Model | Features | Val AUC | Test AUC | Precision | Recall | F1 |
|---|---|---|---|---|---|---|
| Logistic Regression | deployable | 0.6049 | 0.6050 | 0.2547 | 0.7543 | 0.3809 |
| **Random Forest (deployed)** | deployable | 0.6224 | 0.6222 | 0.2618 | 0.7500 | 0.3881 |
| SVM RBF (25k-row subsample) | deployable | 0.6078 | 0.6070 | 0.2550 | 0.7582 | 0.3816 |
| Random Forest, reference only | wider set | 0.6360 | 0.6330 | 0.2749 | 0.7126 | 0.3968 |

- Final model: Random Forest, 300 trees, `min_samples_leaf=50`, `class_weight="balanced"`, sigmoid-calibrated on validation. Test ROC-AUC **0.6222**, 95% bootstrap interval [0.6155, 0.6291]. Brier 0.1646 vs 0.1700 for a constant prediction.
- Risk bands (cutoffs LOW below 0.1587, HIGH from 0.2707): default rates LOW **12.72%**, MEDIUM **21.72%**, HIGH **31.05%**.
- **Accuracy:** best achievable 78.30% vs **78.29%** for "always predict no default". Gradient-boosting ceiling test reached at most 78.32%. Never report accuracy without this baseline.
- Declining the HIGH band lowers the default rate among approved loans from 21.71% to 18.67% (declining 35.05% of defaulters and 21.58% of good borrowers).
- SHAP importance: loanToValue 31.6%, creditScore 19.5%, employmentType 13.0%, applicantAge 12.1%, creditHistoryMonths 9.2%, delinquentAccountCount 7.8%, activeLoanCount 6.8%.

### Damage detector (`damage-yolo11n-1.0.0`), test split 374 images / 785 boxes
| Class | Instances | mAP50 | mAP50-95 | Precision @0.35 | Recall @0.35 |
|---|---|---|---|---|---|
| dent | 236 | 0.583 | 0.330 | 0.580 | 0.597 |
| scratch | 307 | 0.573 | 0.318 | 0.575 | 0.547 |
| crack | 70 | 0.335 | 0.188 | 0.447 | 0.300 |
| glass_shatter | 71 | 0.985 | 0.927 | 0.931 | 0.944 |
| lamp_broken | 69 | 0.828 | 0.688 | 0.740 | 0.783 |
| tire_flat | 32 | 0.929 | 0.875 | 0.867 | 0.812 |
| **all** | 785 | **0.706** | **0.555** | **0.630** | **0.608** |

- Overall F1 at 0.35 is 0.619. Validation (training log): mAP50 0.698, mAP50-95 0.554, so no sign that choosing `best.pt` on validation inflated the test numbers.
- At IoU 0.5 most errors are misses and false alarms, not wrong-class labels (dent/scratch swapped only 6 and 15 times). Misses and false alarms are similar in size per class, consistent with loosely aligned boxes (hypothesis; the matrix cannot separate "nothing found" from "IoU below 0.5").
- Small test counts per class (tire_flat 32, crack 70): per-class numbers are noisy.
- "Class accuracy once damage is located": 477 of 504 matched predictions had the right class (94.6%). It ignores misses and false alarms; describe it exactly that way.

## 6. Decisions and deviations from the spec or earlier contract
- **10-week roadmap compressed:** first to about one month, now settled at a 14-day project (see the timeline at the top of this file). Telematics/audio is cut first.
- **One shared Python project** at `ml-services/` (single venv, `src/` package) instead of one folder per service.
- **Default-model features restricted to what the app can supply:** loanToValue, applicantAge, employmentType, creditScore (0/null = no bureau history), activeLoanCount, delinquentAccountCount, creditHistoryMonths. Raw amounts excluded (different price range and currency). No income or DTI in the training data, so OCR income/DTI reach the Gemini decision step as evidence only.
- **Class imbalance:** `class_weight="balanced"` (not SMOTE), then calibration on validation. Risk bands are relative (validation quartiles).
- **`confidence` of default-risk** is a data-support score (design penalties, not measured).
- **CarDD instead of the 80-image COCO Car Damage set** (spec names COCO). CarDD (Wang, Li and Wu, IEEE Transactions on Intelligent Transportation Systems, 2023) is non-commercial research/education only. Ultralytics is AGPL-3.0: mention in the report.
- **Damage model is box detection, not segmentation** (lighter, reliable on a free T4; contract needs only a box). Box area overestimates the damaged area; severity uses box area in training statistics and at inference for consistency.
- **Severity** = global terciles of train box areas (not per class). Mostly class-driven for glass_shatter, tire_flat (mostly severe) and crack (mostly minor); informative for dent and scratch.
- **`part` is always `null`** (CarDD has no part labels). The valuation service must price by `label` + `severity`.
- **Damage endpoint follows the contract** (`/v1/damage/detect`, JSON `fileUrl`, port 8001), not the original brief's `/predict/damage`; the upload route is an extra. No `needsReview` field (the backend decides); a photo with a quality flag gets image confidence capped at 0.55, below the backend's 0.6 threshold. The 0.55 cap, the 320 px rule, the 15 MB limit and the 10 s download timeout are design constants, not measured.
- **Damage confidence rule** (contract draft): mean score of kept detections; with none, 1 minus the best below-threshold score. With test recall 0.61, "no damage found" is weak evidence.
- **Repair-cost matrix:** PostgreSQL table `RepairCost` (decided Day 4; matches the spec). Costs stay empty until real quotes are entered; the CSV is only the seed source.
- **SVM trained on a 25k subsample**, labelled as such.
- **Documents (Days 4-5):** Tesseract chosen over EasyOCR; null below 0.50 instead of guessing; the contract convention (not found = value null AND confidence null) was followed rather than "null with low confidence", with the reason in `warnings`; top-level confidence now uses income and name (a missing debt line is normal); upload route is a raw body like damage (no `python-multipart`); several documents combine by highest confidence, not "latest wins"; one failing document fails the whole request; `LOAN_APPLICATION` is accepted but has no rules yet; salary slips and income letters were added to `documentType` (an addition beyond the spec's bank statements and loan applications, third on the cut list).
- **Market (Day 6-7):** one scraped snapshot (cached) instead of live scraping at request time (the spec says live; the cut order allows a cached sample); plain polite `requests` instead of `undetected_chromedriver` (bypassing anti-bot measures conflicts with respecting robots.txt); asking prices from one source and one date; year and mileage slopes shared across models (simplification, mileage effect is weak); endpoint is the contract path `/v1/valuation/estimate`, not `/valuation`; severity values are `minor/moderate/severe`, not small/medium/large; repair costs stay in the `RepairCost` table (CSV is seed and read-only fallback) instead of a CSV-only service; contract 0.4 added `priceRange`, `needsReview`, `isIllustrative`.
- **Training happens on Colab** (the laptop has no GPU); the laptop only runs inference (CPU). Laptop venv now also has `ultralytics` 8.4.176 and `torch` 2.14.1.

## 7. API contract v0.5-draft in brief (`docs/api-contract.md`)
- JSON over HTTP; ports: damage 8001, documents 8002, default-risk 8003, decision 8004, market 8005. `GET /health` on each. Files passed as `fileUrl`.
- Every response has `requestId`, `applicationId`, `service`, `modelVersion`, `confidence` (0-1), `warnings`. Errors: 422 (`invalid_input`, `file_unreachable`) / 500 / 502 with `{requestId, error:{code,message}}`.
- Human review is decided by the backend: decision flag OR any failed stage OR any stage confidence below 0.6 (placeholder) OR recommendation REVIEW.
- Money in PKR (backend rounds to Int). Ratios as 0-1 fractions. `riskScore` 0-100, higher = riskier.
- **v0.3-draft (documents only, other sections unchanged):** new fields `employer` and `documentDate` (ISO date string); `documentType` adds `SALARY_SLIP` and `INCOME_LETTER`; confidence = 0.0 if income null, else min(income, name) (capped 0.50 if no name); extra output `needsReview` (confidence below `DOC_REVIEW_THRESHOLD`; backend still decides the final flag); extra route `/v1/documents/extract/upload`; multi-document rule, warning codes, limits and error mapping written down; open question 11 (rules checked on synthetic documents only). Existing consumers only gain keys.
- **v0.4-draft (market only, other sections unchanged; new keys only):** `priceRange {low, high}`, `needsReview`, `repairBreakdown[].isIllustrative`; null-price rule when there are no comparables; implemented valuation and confidence rules, warning codes (`no_comparables`, `few_comparables`, `mileage_not_provided`, `damage_without_repair_cost`, `repair_costs_illustrative`, `repair_costs_from_csv_fallback`, `market_sample_hand_entered`) and error mapping written down. Consumers must handle a null `marketPrice`.
- **v0.5-draft (decision section 6 only; new optional keys; agreed 2026-11-03):** request gains `damage.warnings`, `extraction.warnings`, `extraction.needsReview`, `valuation.warnings`, `valuation.needsReview`, `valuation.repairCostsIllustrative`, `defaultRisk.warnings`; the valuation block may hold nulls; response `loanToAdjustedValue` may be `null`; draft warning codes and the rule that the decision text must say when the price is unavailable, a stage needs review, repair costs are illustrative or a stage failed (a null price never gives APPROVE). Section 7 mapping gained `valuationResult`, `defaultResult`, `decisionResult`.
- **Implemented and running:** default-risk (8003), damage (8001), documents (8002) and market (8005). The damage `bbox` is `[x, y, width, height]` normalised, origin top-left.
- Examples in sections 5 and 6 now show `part: null` and `affectedParts: []` (fixed Day 4); valuation prices by `label` + `severity` and must accept `part: null`.

## 8. Open issues and risks
1. **Trainer's accuracy requirement (80+%, first said 90+%) is not met** and cannot be on this data (default model ceiling 78.3%; detection is not scored by accuracy). Fahad should confirm with the trainer which metric applies; show ROC-AUC, band default rates, mAP, precision and recall. What to say when asked for "accuracy": default-risk 78.30% (always quote with the 78.29% baseline); damage detector has no single accuracy (mAP50 70.6%, mAP50-95 55.5%, precision 63.0%, recall 60.8% on test); the only figure above 80% is the class accuracy once damage is located (477 of 504, 94.6%), which ignores misses and false alarms and must be described exactly that way.
2. **Domain shift and selection bias:** the default model is trained on a different market's approved loans. Results illustrate the mechanism only.
3. **Missing `employmentType` looks "safe"** in SHAP (small sample); proposal to make it a required form field. **Age carries about 12% of importance**: fairness decision to document.
4. **Schema gaps:** migration `20261027085557_repair_cost_and_result_columns` was applied on Fahad's local database on Day 4 (`valuationResult`, `defaultResult`, `decisionResult`, `applicantProfile`, plus `RepairCost`). The partner must run it on their machine.
5. **Damage model limits:** overall recall 0.608; crack is weak (mAP50-95 0.188); dent/scratch mediocre; no evaluation on blurry, dark or heavily angled photos (CarDD photos are mostly clear daytime shots); quality flags and severity are unscored heuristics.
6. **Market data limits:** one source, one scrape date (2026-10-29), asking prices not sale prices, user-entered mileage, possible duplicate sellers; PakWheels' terms of use must be read by Fahad (not confirmed); 23.5% of listings had no comparable in the leave-one-out test; the cached snapshot may go stale. The listings CSV is third-party data: do not commit it to a public repo.
7. **Real PKR repair costs are still needed.** The 18 `RepairCost` rows now hold the assistant's unverified placeholders (all `isIllustrative` true). Replace them with dated, named workshop quotes (set `isIllustrative` false only for those), or keep them labelled as illustrative in the report and demo. One figure applies to every car (no model, part or paint-colour detail); severity comes from box area, which says little for tires, glass and lamps; a repair-cost deduction is not the loss in value (diminished value is ignored).
8. **Partner integration:** the backend still has no ML orchestration. The partner needs `ML_DAMAGE_URL`, `ML_DEFAULT_RISK_URL`, `ML_MARKET_URL` and the model files (`default_risk_v1.joblib` is git-ignored; regenerate with the commands in section 10 or copy it; add this to the README).
9. **Repo hygiene:** done and committed on Day 4 (requirements, lock file, damage service, `quality_thresholds.json`, docs). Only the partner hand-over in section 9 (housekeeping) remains.
11. **Document rules checked on synthetic data only.** Real Pakistani bank statements, other employers' slips, stamps and handwriting are untested. State this in the report; call the evaluation a test of the mechanism.
12. **Name nulling is fragile:** a correct name can fall below the 0.50 cutoff because of Tesseract's word confidence (version-dependent). Safe direction (goes to review) but it can hurt the demo; revisit with real numbers if time allows.
13. **Bank-statement-only applications sit near the review line** (income base confidence 0.70 x OCR confidence, e.g. 0.63 and 0.66 on two samples). Intended, but explain it.
14. **`employmentStatus`** is derived from document type or wording: weak evidence. **No loan line = debt null**, so "no debt" cannot be told from "not shown".
16. **Duplicate damage:** the market service prices every damage item it receives; the backend must not send the same physical damage from several photos twice, or the repair cost is overcounted.
17. **Valuation weak spots:** mileage effect is nearly zero in the fit (gamma -0.0014 per 10,000 km), so prices are driven by make, model and year; `variant` (e.g. Corolla Altis vs GLi) is ignored; new 2025-2026 cars with very low mileage may carry a premium the median hides.
18. **Confidence 0.58 on the best-covered model** (Corolla, 11 comparables): the review flag fires because of the price spread. Do not tune constants just to pass the demo; if they are changed, say so in the report. The constant 0.05 "cached" penalty carries no information.
15. **Security (local demo only):** the service fetches any http(s) URL and, by default, local `file:///` paths; there is no authentication between backend and ML services (contract open question 7).
10. **Backups:** consider a private GitHub remote. Keep the original `CarDD_release.zip` until the project ends.

## 9. Next steps
**Housekeeping done 2026-11-03 (in the fixes bundle; verify after copying):** `docs/PROJECT_STATUS.md` and contract 0.5-draft in the repo, `src/market/__init__.py`, `src/decision/__init__.py`, README, `.env.example`, `ml-services/.env.example`, full `progress.md`. Gemini key and model name go in the git-ignored `ml-services/.env` (not `backend/.env`); the decision code goes in `src/decision/`.

**Housekeeping still to verify (do not assume):** commit `docs/progress.md` (`git add docs/progress.md; git commit -m "docs: progress entry for Day 6-7"`); push to a remote if the partner pulls from one; re-upload `docs/api-contract.md` (0.4-draft) and `docs/results/market_valuation_results.md` to project knowledge and delete the old contract file there; send the partner the drafted hand-over (`ML_MARKET_URL=http://localhost:8005`, contract 0.4 only adds keys, price can be null, do not send duplicate damage, `npx prisma migrate dev` plus `python src\market\seed_repair_costs.py --update`, `pip install -r requirements.txt`) and `data/processed/market_sample.csv` separately; earlier items stay (ports 8001/8002/8003, `ML_DAMAGE_URL`, `ML_DEFAULT_RISK_URL`, Tesseract for the documents service, send `damage_best.pt` and `default_risk_v1.joblib` separately). Fahad should also read PakWheels' terms and spot-check 2 or 3 parsed listings.

**Day 8-9: Gemini decision service (port 8004)** (new chat). Read contract section 6 (0.5-draft). Combine damage, documents, default-risk and valuation (all four services exist) into risk score, recommendation and review flag; SHAP/LIME evidence; reliable JSON (strict schema validation, never invent a score when the model output is invalid). The valuation input can have a null price, `needsReview` true, illustrative repair costs: the decision text must say so. Same working pattern: `/health`, input validation, contract shape with confidence and warnings, one pytest test, results in `docs/results/`. A Gemini repair-cost estimator (optional add-on, strict JSON range, cached per car/part/severity, marked as an AI estimate and illustrative, table as fallback) fits here once the Gemini client exists; Fahad has not decided.

**Day 10-11:** backend orchestration, schema migration and `assess` endpoint (partner, starting earlier); React dashboard with human-review view (partner).

**Day 12:** end-to-end rehearsal and fixes (use well-covered cars for the valuation demo). **Day 13-14:** report and viva preparation (cite CarDD, note AGPL, state every limitation in section 8; describe valuation as an asking-price baseline from one cached snapshot and repair costs as estimates); Azure only if time.

## 10. Command cheat sheet
```powershell
# ML (always from ml-services, venv active)
cd C:\Users\mfaha\omnirisk\ml-services
.\.venv\Scripts\Activate.ps1
pytest                                    # 92 tests
python -m src.default_risk.prepare        # also baselines, finalize, explain, predict,
                                          # accuracy_report, portfolio_report, ceiling_test
uvicorn src.default_risk.api:app --port 8003
uvicorn src.damage.api:app --port 8001
uvicorn src.documents.api:app --port 8002
python -m src.documents.make_samples      # regenerates samples/documents (fake data, deterministic)
python -m src.documents.reader samples\documents\clean\salary_slip_05.pdf     # what the reader sees (lines and cells)
python -m src.documents.fields samples\documents\clean\salary_slip_05.pdf     # extracted fields with evidence
python -m src.documents.eval_documents    # writes docs\results\document_extraction_results.md
curl.exe -X POST "http://localhost:8002/v1/documents/extract/upload" --data-binary "@samples/documents/clean/salary_slip_05.pdf"
python src\market\seed_repair_costs.py          # loads RepairCost rows (idempotent; add --update to overwrite from the CSV, needed after editing costs)
uvicorn src.market.api:app --port 8005
python -m src.market.scrape_listings --check      # also --inspect, --run, --from-html FILE, --validate CSV
python -m src.market.valuation fit                # also: eval (writes docs\results\market_valuation_results.md), estimate --make Toyota --model Corolla --year 2018 --km 70000
curl.exe -X POST http://localhost:8005/v1/valuation/estimate -H "Content-Type: application/json" -d "@body.json"
python -m src.damage.predict_cli data\yolo\cardd_det\images\test\000875.jpg   # real output + seconds per photo
python -m src.damage.verify_data ; python -m src.damage.coco_to_yolo ; python -m src.damage.severity ; python -m src.damage.quality

# Backend
cd C:\Users\mfaha\omnirisk\backend
npm run dev                               # http://localhost:4000/health
npx prisma studio
npx prisma migrate dev
```

## 11. Gotchas seen so far
- PowerShell blocks npm scripts: `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`.
- New terminal = `cd ...\ml-services` and reactivate the venv, otherwise `pytest` is "not recognized" or `src` is not found. Run `python -m src...` and `pytest` only from `ml-services`.
- Do not paste several commands or long pipelines in one go; PowerShell cuts pasted lines. The PSReadLine "Oops, something went wrong" crash is harmless.
- `curl.exe` needs the full path after `@`; relative paths depend on the current folder.
- `Expand-Archive` refuses to overwrite existing files; use `-Force` only if you are sure.
- Starlette's `TestClient` needs `httpx2`, not `httpx`.
- pandas 3: text columns use a new string dtype; select text columns with `select_dtypes(exclude="number")`.
- pgAdmin Query Tool needs a database selected. Prisma is pinned to v6.
- Zips of the project are huge unless `.venv` and `node_modules` are excluded; commit first, then `git archive --format=zip --output ..\omnirisk-src.zip HEAD`. Upload `damage_best.pt` separately if needed.
- Colab: run all cells in order; `/content` is wiped on reset. Training notebook resume steps are in the notebook.
- Prisma commands (`format`, `validate`, `migrate dev`, `studio`) must run from `backend`. From the repo root `npx` downloads the newest Prisma, which has no `format` command. Ignore the "update available" banner (Prisma stays pinned to 6). Stop `npm run dev` before `migrate dev` (Windows file locks).
- Python's psycopg rejects Prisma's `?schema=public` in `DATABASE_URL`; the seed script strips it and never prints the URL. Prisma generates uuids client-side, so raw SQL inserts must supply the `id`.
- Git on Windows prints "LF will be replaced by CRLF" on `git add`; harmless.
- PowerShell: use `curl.exe` (plain `curl` is an alias for `Invoke-WebRequest`). A JSON body must go into a file, not be pasted as a command: `@'...json...'@ | Set-Content -Encoding ascii body.json`, then `curl.exe -d "@body.json"` (a BOM would break the JSON parse). The service must be running in another window before curl.
- Tesseract for Windows: use the UB-Mannheim installer (the old tesseract-ocr wiki page only links to it). The installer does not add PATH; the reader finds the default folder or `TESSERACT_CMD`.
- Tesseract output differs between versions (assistant sandbox 5.3.4, laptop 5.5.3): only Fahad's laptop numbers count as results.
- Editing `requirements.txt` in VS Code twice did not reach the disk (file time stayed old). Write small files from the terminal (`@'...'@ | Set-Content -Encoding ascii file`) and verify with `Select-String` / `Get-Content`. Regenerate the lock file with `python -m pip freeze | Set-Content -Encoding ascii requirements-lock.txt` (plain `>` writes UTF-16 in Windows PowerShell). `requirements.txt` had a typo (`httpx2v`).
- Pasting a VS Code-style path (`/c:/Users/...python.exe`) into PowerShell fails; run `pip` as `python -m pip`.
- `pip install beautifulsoup4` is already satisfied if `--inspect` ran; the scraper imports `requests` and `bs4`.
- Listings CSV: the market service looks in `samples/market/` first, then `data/processed/`; `data/` is git-ignored, so the file must be sent to the partner separately.
- Uvicorn needs its own terminal window (it stays busy); run `curl.exe` and `pytest` in a second one with the venv activated.
- When Fahad says "done" after replacing a file, verify with a check command (`Select-String`, `git status --short`): the old contract once stayed in place by mistake.

## 12. Git history so far
Newest first: `d29d6eb` feat(ml): market valuation and repair-cost service (port 8005), contract 0.3 and 0.4-draft; `bfaae93` feat(ml): document extraction service (port 8002), synthetic samples, evaluation; `c5bb9ca` feat(db): RepairCost table and seed, result columns, contract and docs updates; `cd97633` feat(ml): damage service (contract endpoint, upload route, photo-quality flags). Earlier: `dfbd24d` damage detector (data, training, evaluation, severity) and docs; `b82051e` notebook, line endings, env example; `de8a1f9` SHAP topFactors and contract v0.2; `84ecec0` ceiling test and reports; `47e4019` contract moved to docs; `f4ee952` ML env and layout; `43b85cc` backend skeleton; `ac994cb` initial structure. Uncommitted: the `docs/progress.md` Day 6-7 entry (commit not yet confirmed). Check with `git status --short` and `git log --oneline -3`.
