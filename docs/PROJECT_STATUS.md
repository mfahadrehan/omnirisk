# OmniRisk: Project Status and Handoff

**Last updated:** 2026-11-13, Day 10-11 done (backend orchestration, review API, React dashboard, real end-to-end runs; contract 0.7-draft). Backend work is committed (`c9669c2` Prisma migration, `d2d84a4` backend); the Day 11 files (frontend, later backend edits, scripts, screenshots, docs) are NOT committed yet: check `git status --short` | **API contract:** `0.7-draft` | **Next:** Day 12 end-to-end rehearsal and fixes

## 0. How to use this file (for a new chat)
1. Read this file, then `docs/api-contract.md` (the source of truth for JSON shapes; `DAY9_HANDOVER.md` was never saved to the repo, its content is folded into this file).
2. The original specs are `OmniRisk.docx` and `OmniRisk_Animated.pptx` in project knowledge. Where this file or the contract differs from them, section 6 says why.
3. Continue from section 9 ("Next steps"). Do not redo finished steps. Ask Fahad for the output of his latest commands only when needed. **One chat per day:** do not reopen Days 1-11 unless Fahad asks; numbers from an assistant's own sandbox are never results (only Fahad's laptop output counts).
4. Follow the working agreement in section 1.
5. Results and limitations of the finished models are in `docs/results/damage_test_results.md`, `docs/results/document_extraction_results.md`, `docs/results/market_valuation_results.md`, `docs/results/decision_service_results.md`, `docs/results/end_to_end_results.md` (with `docs/results/e2e/` and `docs/results/screenshots/`) and `ml-services/reports/`. A 3-slide progress deck exists (`OmniRisk_Progress.pptx`).

## Where we stopped (read this first)
- Days 1-11 are done (section 4). **Day 10-11 (backend orchestration, review API, React dashboard) works end to end on Fahad's laptop with the five real Python services**: upload files in the browser, one `/assess` call, a saved decision, and a human review queue where the reviewer approves or overrides. Do not redo it. The contract is `0.7-draft` (backend behaviour and database mapping only; no service request or response shape changed).
- **Fahad works ALONE (no partner).** He does the Python services, the backend and the dashboard. Ignore older wording about a partner or a hand-over.
- **Human final check (decided by Fahad on 2026-11-11):** every model decision, APPROVE and REJECT, must be checked by a human before it is final (`HUMAN_FINAL_CHECK`, default on). Every assessment is therefore PENDING_REVIEW after `/assess`; real problems (failed or skipped stage, low confidence, a REVIEW recommendation) are recorded as urgent reasons and the policy itself as the routine one. This closes the old open choice about a clean REJECT.
- **Not confirmed (check with commands, do not assume):** the Day 11 commit (frontend, scripts, screenshots, backend edits after `d2d84a4`); the screenshots `04-heavy-damage-decided-rejected.png` and `06-clean-approve-overridden-rejected.png` (the two "after review" pages) and `10-queue-waiting.png`, `11-queue-all.png` (saved by hand) in `docs/results/screenshots/`; re-upload to project knowledge (section 9); `docs/report_notes.md` committed; the supervisor told about the PakWheels terms; there is still no git remote.
- **Next: Day 12** end-to-end rehearsal and fixes, then **Day 13-14** report and viva (Azure only if time). **Cut order if behind:** Azure, extra document types, UI polish. Telematics/audio is out of scope (future work). Live scraping and live fetching are cut (PakWheels terms; section 6).
- **Still open:** (a) real, dated PKR repair quotes: the 18 placeholders stay labelled illustrative; (b) Gemini key and a real test of the Gemini reasoner (the stub is what ran in every result); (c) Gemini-based repair-cost estimator: undecided; (d) optional `damage_v2` experiment (see below); (e) the unexplained 0.89 against 0.8958 photo-confidence difference (section 8, item 25).
- Optional background experiment (not started): train `damage_v2` on Colab (`yolo11s.pt`, imgsz 800, `RUN_NAME="damage_v2"`, batch 8 if out of memory) and compare with v1 on VALIDATION only (v1: mAP50 0.698, mAP50-95 0.554). If adopted: keep v1 as `damage_best_v1.pt`, set `IMGSZ` in `src/damage/detector.py`, re-time with `predict_cli`, run `eval_damage.ipynb` once. The default-risk model has no real headroom (accuracy ceiling 78.3%).

## 1. Working agreement (how Fahad wants to work)
- Claude is the technical partner. **Fahad works alone since Day 10** (AI/ML services, backend and dashboard). There is no partner.
- University project (started as a 2-person team, now one developer), about one month, evaluated by a **report, a demo and a viva**.
- Prioritise a **working end-to-end demo** over extra features. **Telematics/audio is the first thing to cut.**
- Work **step by step and wait for Fahad to confirm each step** before the next.
- Give working code with short explanations he can defend in the viva. Say when something is simplified. Test code on synthetic data before handing it over when possible.
- **Never invent numbers.** Report only what the code printed. Be honest about model limitations.
- **Flag anything that differs from the spec or the API contract.**
- Keep API contracts consistent across chats. Any shape change bumps the contract version, gets a changelog line, and the file is re-uploaded to project knowledge.
- Environment: Windows, PowerShell, VS Code. Run ML commands from `C:\Users\mfaha\omnirisk\ml-services` with `.venv` active. Extract zips with **absolute** destination paths.
- Verify every replaced file with a `Select-String` check afterwards (an old file once stayed in place). Use absolute paths in commands: the prompt is often in `backend` or `scripts`, and relative paths then fail.
- Ask at most one question per reply. Give PowerShell commands **one at a time** (long pasted lines get cut off).
- **Where files live:** the laptop repo holds code, tests, notebooks, docs, small reports and `damage_best.pt` (git for everything except ignored big files). Google Drive (`MyDrive/omnirisk`) is only the Colab workspace: `cardd_det.zip`, a copy of `eval_utils.py`, `runs/`, `results/`. Never edit code on Drive. Copies move one way: code repo -> Drive when Colab imports it, results Drive -> repo.

## 2. The project
OmniRisk is a B2B SaaS "AI underwriter" for auto finance. Pipeline: CNN car-damage detection, OCR/NLP document extraction, default prediction (Random Forest/SVM), market price data, PKR repair-cost lookup, Gemini multi-agent reasoning that produces a risk score and recommendation, SHAP/LIME explainability, and a human-in-the-loop flag for low-confidence cases.

Stack: React frontend; Node.js/Express/TypeScript backend; PostgreSQL + Prisma; Python for ML and scraping; Gemini API; Azure if time allows.

## 3. Repo layout (`C:\Users\mfaha\omnirisk`)
```
backend/        Express 5 + TypeScript (strict), Prisma 6. src/: app, config, db, http, uploads, schemas, services, pipeline, serialize, routes/applications.
                scripts/: e2e.ts, clear-test-data.ts. uploads/ (git-ignored). prisma/ schema and migrations (latest 20261110085047_uploads_and_review)
frontend/       React 19 + Vite + TypeScript, plain CSS, react-router (dev server port 5173). src/: api, format, pages/{ApplyPage,ResultPage,QueuePage},
                components/{StateBox,ui,DamageView,ReviewPanel}
scripts/        start-all.ps1 (start + health-check all six), scan_photos.py, low_conf_check.py, collect_screenshots.ps1
docs/           api-contract.md, PROJECT_STATUS.md, progress.md, results/ (damage, document, market and decision results; end_to_end_results.md, e2e/,
                screenshots/, demo_photo_scan.csv)
ml-services/
  src/default_risk/   config, data, pipeline, prepare, baselines, finalize, predict, explain,
                      accuracy_report, portfolio_report, ceiling_test, api (FastAPI, port 8003)
  src/damage/         classes, verify_data, coco_to_yolo, eval_utils, severity, quality, images,
                      detector, engine, api (FastAPI, port 8001), predict_cli
                      + severity_thresholds.json, quality_thresholds.json (service config, committed)
  src/documents/      make_samples, preprocess, reader, fields, service, api (FastAPI, port 8002), eval_documents
  samples/documents/  clean/ (12), degraded/ (3), ground_truth.json: FAKE data, committed
  tests/              109 tests (92 earlier + 17 in test_decision.py)
  notebooks/          01_explore_loan_data, train_damage, eval_damage (the last two run on Colab)
  reports/            committed tables and figures (default risk; reports/damage/ for CarDD)
  data/raw/loan/      train.csv, test.csv, data_dictionary.csv (git-ignored)
  data/raw/cardd/     CarDD_COCO (git-ignored); data/yolo/cardd_det(.zip) converted dataset (git-ignored)
  models/             default_risk_v1.joblib, damage_best.pt (git-ignored; regenerate or copy)
  src/decision/       config, scoring, facts, honesty, schemas, reasoner, stub_reasoner, gemini_reasoner (untested), env,
                      api_models, service, api (FastAPI, port 8004), contract_check, sample_requests, run_scenarios
                      (the empty top-level folders decision/, damage/, default-risk/, documents/, market/ were deleted on 2026-11-03)
  data/decision_logs/ one JSON line per decision call (git-ignored via data/)
  src/market/         scrape_listings, valuation, repair, api (FastAPI, port 8005), seed_repair_costs,
                      repair_costs_seed.csv, market_sample_template.csv, valuation_params.json (service config, committed)
  data/processed/market_sample.csv   358 scraped listings (git-ignored; third-party data, keep it private)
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

### Day 8-9: decision service (port 8004)
- **Service** (`src/decision/api.py`; run `uvicorn src.decision.api:app --port 8004`): `GET /health` (status, service, modelVersion `decision-rules-1.0.0`, reasoner, llmModel); `POST /v1/decision/assess` (contract section 6); errors 422 `invalid_input`, 500 `internal_error`, 502 `upstream_error` in the contract shape. Request validation in `api_models.py` (ids required, `loanAmount` above 0, all four stage statuses, probabilities and confidences 0-1, no negative money; extra keys ignored). One JSON log line per call (inputs and outputs, Gemini key redacted) in `ml-services/data/decision_logs/decision_calls.jsonl` (env `DECISION_LOG_PATH`).
- **Score rules** (`scoring.py`, constants in `config.py`, all DESIGN CHOICES, not measured): base = `defaultProbability` / 0.50 x 100. Adjustments: damage severity (none 0, minor +3, moderate +8, severe +15, +1 per extra damage item, cap 4); loan-to-adjusted-value (below 0.6: -3; 0.6-0.8: 0; 0.8-1.0: +5; 1.0-1.2: +10; above 1.2: +15; partly repeats the default model's `loanToValue`, kept small); uncertainty points for a failed/skipped/missing stage (damage 5, documents 3, valuation 8) or a used stage below confidence 0.6 (2 each), capped at 12. APPROVE needs score 35 or below, REJECT needs 70 or above, **both only with no review gate**; else REVIEW. Review gates: failed/skipped/missing stage, null price, `documents.needsReview`, `valuation.needsReview`, any used stage below `CONFIDENCE_THRESHOLD` (0.6), default-risk unavailable, a default-model input outside its training range (`feature_out_of_range_*`). Missing default-risk stage: base uses the training default rate 0.2171, forced REVIEW, warning `default_risk_unavailable`. Service confidence = lowest used stage confidence minus 0.10 per unavailable stage, floor 0.
- **Reasoner** (`REASONER=stub|gemini` in `ml-services/.env`, default stub): a reasoner returns reasons (2-6), a narrative (at most 120 words) and a review flag; it cannot change the score or recommendation and cannot lower the review flag. **Stub:** fixed templates filled with real inputs and SHAP factors, labelled `reasoner: "stub"`, `llmModel: null`, warning `reasoner_is_stub`. **Gemini** (`gemini_reasoner.py`): pydantic JSON schema, fence stripping, one retry on invalid or non-compliant output, 25 s timeout per attempt (`GEMINI_TIMEOUT_S`), key only from `.env`; failure gives 502, never an invented score. **UNTESTED against the real API.** Model names seen in the Gemini docs on 2026-11-05: `gemini-3.8-flash`, `gemini-3.6-flash` stable; `gemini-3.5-flash`, `gemini-3.7-flash` deprecated; check what the key allows.
- **Honesty rules** (`facts.py`, `honesty.py`, enforced for both reasoners): required statements when true (stage failed/skipped, price unavailable, default risk unavailable, documents/valuation need review, low confidence, input outside training range, repair costs illustrative) in both reasons and narrative; no causal or overconfident wording; the default model's weakness stated; income and DTI only as evidence; narrative must not name a different score or recommendation. A keyword check, not proof of truthfulness. Stub violation = 500 (bug); Gemini violation = one retry then 502.
- **Results on Fahad's laptop:** `python -m pytest` **109 passed** (17 decision tests, including a 2,592-combination honesty sweep). Five invented scenarios with the stub, all contract-valid and matching their design expectations (`python -m src.decision.run_scenarios`, saved in `docs/results/decision_service_results.md`): clean approve 27 APPROVE; heavy damage 83 REJECT; weak documents + failed stage 31 REVIEW; null price 35 REVIEW; conflicting signals 52 REVIEW.
- **Found and fixed:** scenario 2 first auto-rejected on loan-to-value 1.125 although training data stopped at 0.95; an out-of-range default-model input is now a review gate with a required statement.
- **Contract 0.6-draft** (section 7). Committed as `2f0d0b5` on 2026-11-10 (a contract 0.6 file had never reached the repo before that; rebuilt from this file and checked against `python -m src.decision.scoring`).

### Day 10-11: backend orchestration, review API, dashboard
- **Database** (migration `20261110085047_uploads_and_review`, commit `c9669c2`): enum `DocumentType`; `Asset.documentType/storedName/originalName/mimeType/sizeBytes`; `Application.vehicleMileageKm`; `Assessment.pipelineMeta` (per-stage status, error, attempts, ms, requestId; `reviewReasons`; notes; `damageItemsFromAssetId`; `loanToValueComputed`), `reviewerDecision`, `reviewerNote`, `reviewedAt`. No login: every application belongs to one fixed demo user (`demo@omnirisk.local`).
- **Endpoints** (`backend/src/routes/applications.ts`): `POST /api/applications` (zod validation; `employmentType` required); `POST /api/applications/:id/files` (Multer memory storage; JPEG/PNG photos up to 10, PDF/PNG/JPEG documents up to 5 with `documentTypes`; type checked from the first bytes, random UUID names, nothing written unless every file passes; DRAFT only); `POST /api/applications/:id/assess`; `GET /api/applications` (`?status=`, newest first, max 100; carries `reviewReasons` and `urgent`); `GET /api/applications/:id`; `PATCH /api/applications/:id/review`.
- **Pipeline** (`pipeline.ts`, `services.ts`): damage and documents in parallel, then valuation, default risk, decision. Per call: fresh `requestId`, timeout 30 s (decision 60 s), **one retry only after a connection error or HTTP 5xx** (not after a timeout or a 4xx). Valuation gets the detections of ONE photo only (rule A: most detections, tie: higher image confidence, then first) to avoid double-counting; it is still called with no damage items if damage failed. `loanToValue = loanAmount / adjustedValue` is computed in the backend; above 2 the default-risk stage is skipped (the service rejects values outside 0-2). A failed or invalid decision stage saves no score and no recommendation. A skipped stage also forces review (an extension of contract 1.7).
- **Human final check:** `HUMAN_FINAL_CHECK` (default true) adds the reason `human_final_check_policy`, so `needsHumanReview` is always true and the status after `/assess` is PENDING_REVIEW; it becomes APPROVED or REJECTED only after a human review.
- **Review** (`PATCH .../review`, decision APPROVE or REJECT only): allowed only on PENDING_REVIEW and once; a note is optional only when the reviewer confirms the system's APPROVE/REJECT and otherwise required with at least 10 characters (frontend and backend). CONFIRMED, OVERRIDDEN or DECIDED is derived, not stored. `/assess` is blocked after a human review.
- **Dashboard** (`frontend/`): apply form (loan, car, applicant, photo thumbnails, up to 5 documents with a type selector defaulting to "Not sure", example-values button, three-step progress with retry from the failed step); result page (decision banner with a visible NEEDS REVIEW box, urgent reasons before the routine one, a note that stub text is template text, score breakdown, reasons, documents with per-field confidence, each photo with numbered detection boxes and its file name, valuation with a clear "price unavailable" box and an ILLUSTRATIVE badge, SHAP factors, pipeline table, all warnings, review panel); reviewer queue (tabs Waiting for review / All, urgent first). A backend that cannot be reached shows a "Service down" box; a failed stage shows its own red box and no result is invented. The "Repair costs priced from this photo" badge appears only if the valuation succeeded.
- **Tools** (all run on Fahad's laptop): `scripts/start-all.ps1` (starts the five services and the backend in their own windows, checks `/health`, `-Stop` closes them; needs `Unblock-File` once), `scripts/scan_photos.py` (real damage service over the 374 test photos, `docs/results/demo_photo_scan.csv`), `backend/scripts/e2e.ts` (one case per run through the backend, writes `docs/results/end_to_end_results.md` and `docs/results/e2e/`, refuses a `service-down` run when every service is up), `backend/scripts/clear-test-data.ts` (dry run by default, `--yes` deletes all applications and uploaded files), `scripts/collect_screenshots.ps1`, `scripts/low_conf_check.py` (what the detector sees below the 0.35 threshold).
- **Real end-to-end runs through the backend** (Fahad's laptop, single runs, Honda Civic 2018, loan PKR 3,000,000; the stub reasoner wrote the text; these show the pipeline works and are NOT an accuracy evaluation):

| Run | Result | Time (one run) |
|---|---|---|
| First `/assess` (photo 000875.jpg, before the human-check policy) | 5 stages ok; APPROVE, score 33, confidence 0.69 | backend 7,337 ms (damage 3,674 ms on the first call) |
| light-damage (002138.jpg + salary_slip_05.pdf) | 5 stages ok; APPROVE, score 21, confidence 0.69; reason: policy only | backend 2,351 ms |
| heavy-damage (001536.jpg, 8 items, severe) | 5 stages ok; REVIEW, score 39, confidence 0.67; repair deduction PKR 222,000 (illustrative) | backend 841 ms |
| service-down (market service stopped) | valuation failed after 2 attempts (`ECONNREFUSED`); REVIEW, score 38, confidence 0.70; `loanToValue` null, default probability 0.1339 | backend 516 ms |
| accidental run with all five services down | all five stages failed after 2 attempts; saved PENDING_REVIEW with no recommendation, score or confidence; HTTP 200 | 417 ms |

  Browser runs (screenshots in `docs/results/screenshots/`): light-damage APPROVE 21 confirmed by the reviewer; heavy-damage REVIEW 39 decided (rejected) by the reviewer; a clean APPROVE 33 (smashed-windshield photo, Demo Motors slip) overridden (rejected) by the reviewer; depal s05 2026 with no market comparables (price unavailable, REVIEW 59, confidence 0.00); market service stopped (own photo `images.jpg`, REVIEW 43, confidence 0.68); a bank statement with the document type left on "Not sure" (detected as BANK_STATEMENT, income PKR 152,000 found, APPROVE 25).
- **Found while testing:** (1) the damage detector kept only a `tire_flat` box on a photo with obvious bumper and fender damage; (2) a wrong document-type hint overrides the service's own classification (income not found); (3) overall severity is the maximum over boxes, so most photos read "severe"; (4) a misleading badge (fixed) and a wrong "service-down" record (removed) were caught by checking the screenshots; details in section 8. A test-application cleanup removed 8 test applications before the demo runs.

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

- **Decision service (Day 8-9):** endpoint stays the contract path `/v1/decision/assess`; `reasoner` is a new response key; score and recommendation come only from rules, Gemini (or the stub) only writes reasons, narrative and the review flag; REJECT is deliberately hard to reach (needs a clean, corroborated input set); thresholds and weights are design constants; loan-to-adjusted-value kept small because it partly repeats `loanToValue`; an out-of-range default-model input is a review gate; missing default-risk uses the training rate 0.2171 with forced REVIEW; stub text is always labelled.
- **Decisions of 2026-11-04 (DAY8_HANDOVER):** PakWheels robots.txt allowed the scrape but the Terms of Service restrict automated access: no more scraping, no live fetching, the snapshot stays private and is disclosed in the report and to the supervisor; repair costs stay as the 18 illustrative placeholders; the Corolla demo case is the "flagged for review" example; spot check of 3 parsed listings against live pages matched (small check, not proof of all 358 rows).

- **Human final check (Day 10, decided by Fahad 2026-11-11):** a human checks every model decision before it is final. Options weighed: no flag on a clean REJECT (original), flag every REJECT, flag every decision. Chosen: every decision, because a weak model (default-model test ROC-AUC 0.62) must not grant or deny a loan alone. Contract 0.7; switch `HUMAN_FINAL_CHECK=false` to get the old safety-net-only behaviour.
- **Duplicate damage (rule A):** only the detections of the one photo with the most detections are sent to the valuation. Damage visible only in other photos is not priced (upward bias in the valuation); the decision service still receives the damage service's own summary.
- **Orchestration choices:** skipped stage also forces review; valuation still runs with no damage items when damage fails; `loanToValue` above 2 skips default risk; a failed decision stage saves no score; no retry after a timeout.
- **Review semantics:** the reviewer decides APPROVE or REJECT only; note rules as in section 4; the dashboard shows the review panel on the result page (not in the queue) so the reviewer sees the evidence before deciding.
- **Login cut, local demo only:** one fixed demo user; `/uploads` has no authentication.
- **Document type default "Not sure"** in the form (the service classified correctly on the synthetic samples; a wrong hint overrides it).
- **No automated tests for the backend or the frontend in the repo** (ML services have 109 pytest tests). Backend behaviour was checked with `e2e.ts` and by hand in the browser; the assistant's sandbox render tests were not shipped.

## 7. API contract v0.7-draft in brief (`docs/api-contract.md`)
- JSON over HTTP; ports: damage 8001, documents 8002, default-risk 8003, decision 8004, market 8005. `GET /health` on each. Files passed as `fileUrl`.
- Every response has `requestId`, `applicationId`, `service`, `modelVersion`, `confidence` (0-1), `warnings`. Errors: 422 (`invalid_input`, `file_unreachable`) / 500 / 502 with `{requestId, error:{code,message}}`.
- Human review is decided by the backend: decision flag OR any failed (or skipped) stage OR any stage confidence below 0.6 (placeholder) OR recommendation REVIEW; **since 0.7 also the human-final-check policy (every assessment, default on)**.
- Money in PKR (backend rounds to Int). Ratios as 0-1 fractions. `riskScore` 0-100, higher = riskier.
- **v0.3-draft (documents only, other sections unchanged):** new fields `employer` and `documentDate` (ISO date string); `documentType` adds `SALARY_SLIP` and `INCOME_LETTER`; confidence = 0.0 if income null, else min(income, name) (capped 0.50 if no name); extra output `needsReview` (confidence below `DOC_REVIEW_THRESHOLD`; backend still decides the final flag); extra route `/v1/documents/extract/upload`; multi-document rule, warning codes, limits and error mapping written down; open question 11 (rules checked on synthetic documents only). Existing consumers only gain keys.
- **v0.4-draft (market only, other sections unchanged; new keys only):** `priceRange {low, high}`, `needsReview`, `repairBreakdown[].isIllustrative`; null-price rule when there are no comparables; implemented valuation and confidence rules, warning codes (`no_comparables`, `few_comparables`, `mileage_not_provided`, `damage_without_repair_cost`, `repair_costs_illustrative`, `repair_costs_from_csv_fallback`, `market_sample_hand_entered`) and error mapping written down. Consumers must handle a null `marketPrice`.
- **v0.5-draft (decision section 6 only; new optional keys; agreed 2026-11-03):** request gains `damage.warnings`, `extraction.warnings`, `extraction.needsReview`, `valuation.warnings`, `valuation.needsReview`, `valuation.repairCostsIllustrative`, `defaultRisk.warnings`; the valuation block may hold nulls; response `loanToAdjustedValue` may be `null`; draft warning codes and the rule that the decision text must say when the price is unavailable, a stage needs review, repair costs are illustrative or a stage failed (a null price never gives APPROVE). Section 7 mapping gained `valuationResult`, `defaultResult`, `decisionResult`.
- **v0.6-draft (decision section 6 response only; additive; 2026-11-05):** new keys `reasoner` (`stub` | `gemini`) and `scoreBreakdown` (base score, adjustments, review gates); `llmModel` is null for the stub; new warning codes `default_risk_unavailable`, `default_risk_out_of_range`, `reasoner_is_stub`; `needsHumanReview` = reasoner flag OR rule flag OR confidence below threshold; response example confidence fixed to 0.0; implemented rules written down.
- **v0.7-draft (backend behaviour and database mapping only; 2026-11-11):** section 1.7 gains the human-final-check policy and the written-down orchestration rules (skipped stage forces review, retry rule, one-photo damage rule, valuation with no damage items when damage fails, `loanToValue` above 2 skips default risk, a failed decision stage saves no score); section 7 mapping gains `pipelineMeta` and the reviewer columns, and the 0.7 schema additions are listed. No service request or response shape changed.
- **Implemented and running:** default-risk (8003), damage (8001), documents (8002), market (8005), decision (8004) and the backend (4000) with the React dashboard (5173). The damage `bbox` is `[x, y, width, height]` normalised, origin top-left.
- Examples in sections 5 and 6 now show `part: null` and `affectedParts: []` (fixed Day 4); valuation prices by `label` + `severity` and must accept `part: null`.

## 8. Open issues and risks
1. **Trainer's accuracy requirement (80+%, first said 90+%) is not met** and cannot be on this data (default model ceiling 78.3%; detection is not scored by accuracy). Fahad should confirm with the trainer which metric applies; show ROC-AUC, band default rates, mAP, precision and recall. What to say when asked for "accuracy": default-risk 78.30% (always quote with the 78.29% baseline); damage detector has no single accuracy (mAP50 70.6%, mAP50-95 55.5%, precision 63.0%, recall 60.8% on test); the only figure above 80% is the class accuracy once damage is located (477 of 504, 94.6%), which ignores misses and false alarms and must be described exactly that way.
2. **Domain shift and selection bias:** the default model is trained on a different market's approved loans. Results illustrate the mechanism only.
3. **Missing `employmentType` looks "safe"** in SHAP (small sample); proposal to make it a required form field. **Age carries about 12% of importance**: fairness decision to document.
4. **Schema:** all migrations are applied on Fahad's local database only (latest `20261110085047_uploads_and_review`, commit `c9669c2`). There is no other machine to migrate, because Fahad works alone.
5. **Damage model limits:** overall recall 0.608; crack is weak (mAP50-95 0.188); dent/scratch mediocre; no evaluation on blurry, dark or heavily angled photos (CarDD photos are mostly clear daytime shots); quality flags and severity are unscored heuristics.
6. **Market data limits:** one source, one scrape date (2026-10-29), asking prices not sale prices, user-entered mileage, possible duplicate sellers; PakWheels' terms of use must be read by Fahad (not confirmed); 23.5% of listings had no comparable in the leave-one-out test; the cached snapshot may go stale. The listings CSV is third-party data: do not commit it to a public repo.
7. **Real PKR repair costs are still needed.** The 18 `RepairCost` rows now hold the assistant's unverified placeholders (all `isIllustrative` true). Replace them with dated, named workshop quotes (set `isIllustrative` false only for those), or keep them labelled as illustrative in the report and demo. One figure applies to every car (no model, part or paint-colour detail); severity comes from box area, which says little for tires, glass and lamps; a repair-cost deduction is not the loss in value (diminished value is ignored).
8. **Integration is done on Fahad's laptop:** the backend orchestrates all five services (env vars in the README and `.env.example`). Model files stay git-ignored (`default_risk_v1.joblib`, `damage_best.pt`; regenerate with the commands in section 10 or copy).
9. **Repo hygiene:** check `git status --short` before each commit: no `.env`, `scripts/.pids`, `backend/uploads`, `node_modules` or `dist`. `scripts/.pids` is git-ignored.
11. **Document rules checked on synthetic data only.** Real Pakistani bank statements, other employers' slips, stamps and handwriting are untested. State this in the report; call the evaluation a test of the mechanism.
12. **Name nulling is fragile:** a correct name can fall below the 0.50 cutoff because of Tesseract's word confidence (version-dependent). Safe direction (goes to review) but it can hurt the demo; revisit with real numbers if time allows.
13. **Bank-statement-only applications sit near the review line** (income base confidence 0.70 x OCR confidence, e.g. 0.63 and 0.66 on two samples). Intended, but explain it.
14. **`employmentStatus`** is derived from document type or wording: weak evidence. **No loan line = debt null**, so "no debt" cannot be told from "not shown".
16. **Duplicate damage:** handled by rule A (one photo's detections go to the valuation). The limitation stays: damage seen only in other photos is not priced.
17. **Valuation weak spots:** mileage effect is nearly zero in the fit (gamma -0.0014 per 10,000 km), so prices are driven by make, model and year; `variant` (e.g. Corolla Altis vs GLi) is ignored; new 2025-2026 cars with very low mileage may carry a premium the median hides.
18. **Confidence 0.58 on the best-covered model** (Corolla, 11 comparables): the review flag fires because of the price spread. Do not tune constants just to pass the demo; if they are changed, say so in the report. The constant 0.05 "cached" penalty carries no information.
15. **Security (local demo only):** the service fetches any http(s) URL and, by default, local `file:///` paths; there is no authentication between backend and ML services (contract open question 7).
10. **Backups:** consider a private GitHub remote. Keep the original `CarDD_release.zip` until the project ends.

19. **Decision service limits:** thresholds and weights are design constants, not calibrated; five invented scenarios illustrate the rules and are not an evaluation; loan-to-adjusted-value partly repeats the default model's `loanToValue`; the honesty check is keyword-based; a clean REJECT carried no human flag until contract 0.7 (now every decision is checked, section 6); the Gemini path is untested against the real API.
20. **PakWheels terms:** the Terms of Service restrict automated access (robots.txt allowed it); no further scraping; snapshot private; disclose in the report and to the supervisor; a permitted live source is future work.
21. **No git remote and no backup yet** (as of 2026-11-13). Consider a private GitHub remote or a zip excluding `.venv` and `node_modules`; `data/` and `models/` files are separate.
22. **Detector misses on an out-of-distribution photo.** Fahad's own photo `images.jpg` (738x414, no EXIF rotation tag; white SUV with obvious front fender and bumper damage): the service kept only `tire_flat` (score 0.776). `scripts/low_conf_check.py` at imgsz 640 showed the next best detections at 0.146 (`lamp_broken`) and 0.106 (`dent`), so a lower threshold would not have found the damage. At imgsz 960 a `scratch` at 0.696 appeared, `tire_flat` fell to 0.607 and two dents sat just under 0.35 (0.325, 0.321): unstable. 960 is not a validated setting. One photo is an example, not a statistic; do not tune the 0.35 threshold or the image size on it. It supports the recall limit (0.608), the missed-damage-underestimates-cost limitation and the human-final-check policy. There is no bumper class (six classes, no parts).
23. **Overall severity is the maximum over boxes** and box-area terciles set each box's severity, so 255 of the 374 test photos read "severe" (103 moderate, 12 minor, 4 none; real damage-service output, `docs/results/demo_photo_scan.csv`). Damage alone can add at most 19 points (severe +15, extra items +4), so it cannot reach REJECT (70) for an applicant with a low default probability. Design property of the constants, not a bug.
24. **Document-type hint overrides the service's own classification** (warning `document_type_mismatch`); a bank statement typed as SALARY_SLIP gave no income and confidence 0. The form default is now "Not sure". Auto-detect gave the right type on `salary_slip_05.pdf`, a second slip and `bank_statement_01.pdf`; the mislabelled `bank_statement_02.pdf` was not retested with "Not sure".
25. **Unexplained difference:** the backend path (file URL) showed photo confidence 0.89 for `002138.jpg`, the scan through the upload route 0.8958. Same bytes; not investigated; mention only if asked.
26. **Review reasons contain a noisy line** such as `low_confidence:decision:0`: the decision's own confidence is the minimum of its inputs, minus 0.10 per unavailable stage, so it repeats the real cause listed above it.
27. **Bank-statement income is a net figure** (median salary credit) while a salary slip gives gross; the result page does not say which (small UI addition planned).
28. **Gemini is untested:** every decision text so far came from the stub reasoner and is labelled as template text.

## 9. Next steps
**Housekeeping (Fahad, verify with commands, do not assume):**
- Commit the Day 11 work: `git status --short`, then `git add -A` and a message such as `feat(frontend): React dashboard, review queue, scripts, screenshots, docs for Day 10-11`. Check that the staged list has no `.env`, `scripts/.pids`, `backend/uploads`, `node_modules` or `dist`; check that `frontend/node_modules` and `frontend/dist` are ignored.
- Screenshots: take the two "after review" pages (heavy-damage `c5382d79-a898-4c4c-a10b-c1e7626264fb`, clean-approve override `372252ae-8527-4c98-a61f-26e60fddccf2`) as full-page captures, then run `scripts\collect_screenshots.ps1` (it skips instead of copying a wrong-state file); save `10-queue-waiting.png` and `11-queue-all.png` by hand into `docs/results/screenshots/`.
- Re-upload to project knowledge: `docs/api-contract.md` (0.7-draft), `docs/PROJECT_STATUS.md`, `docs/results/decision_service_results.md`, `docs/results/end_to_end_results.md`; delete the older contract and status copies there.
- Commit `docs/report_notes.md` (the Day 9 decision-section notes plus the Day 10-11 limitations); tell the supervisor about the PakWheels terms; consider a private git remote or a backup zip.

**Day 12 (end-to-end rehearsal and fixes):** (1) fresh start: `.\scripts\start-all.ps1 -Stop`, close stray windows, `.\scripts\start-all.ps1`, expect six UP lines; (2) run the whole demo twice from the browser and time it; the demo script: apply, result page, queue, review (confirm, override, decided), one stopped service, one car with no comparables; (3) decide which pending cases stay in the queue for the viva (the test cases of 2026-11-13 are still there; `backend/scripts/clear-test-data.ts` clears all); (4) small fixes: label bank-statement income as net and slip income as gross, one line in the result page; (5) if a REJECT demo is wanted, find real inputs and report what the system returns (damage alone cannot reach REJECT, section 8 item 23); do not invent a scenario; (6) if a Gemini key arrives: `REASONER=gemini`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `pip install google-genai`, then rerun one case and label the results.

**Day 13-14:** report and viva preparation: cite CarDD (non-commercial research use) and note Ultralytics AGPL-3.0; state every limitation in section 8; describe the valuation as an asking-price baseline from one cached snapshot and repair costs as illustrative estimates; explain why the score comes from rules and not from the language model, why every decision gets a human check, and what 78.30% accuracy against the 78.29% always-no-default baseline means; list telematics/audio as future work. Azure only if time.

## 10. Command cheat sheet
```powershell
# ML (always from ml-services, venv active)
cd C:\Users\mfaha\omnirisk\ml-services
.\.venv\Scripts\Activate.ps1
python -m pytest                          # 109 tests (use python -m pytest; check the header says pytest-9.1.1)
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
uvicorn src.decision.api:app --port 8004          # restart after any code change
python -m src.decision.run_scenarios      # needs 8004 running; writes docs\results\decision_service_results.md
python -m src.decision.honesty            # stub honesty sweep (2,592 invented combinations)
python -m src.decision.scoring            # score breakdown for the contract example inputs
python -m src.decision.stub_reasoner      # stub text for the contract example inputs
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

Day 10-11 additions (use absolute paths; the prompt is often in `backend`):
```powershell
cd C:\Users\mfaha\omnirisk
.\scripts\start-all.ps1                 # starts the five services and the backend, checks /health (-Stop closes the windows it opened)
cd backend; npm run typecheck           # backend; frontend: cd ..\frontend; npm run typecheck; npm run dev (http://localhost:5173)
npx ts-node --transpile-only scripts/e2e.ts light-damage     # also heavy-damage, service-down (stop one service first; the script refuses if all are UP)
npx ts-node --transpile-only scripts/clear-test-data.ts      # dry run; add --yes to delete all applications and uploaded files
cd ..; .\ml-services\.venv\Scripts\python.exe scripts\scan_photos.py            # real damage service over the 374 test photos
.\ml-services\.venv\Scripts\python.exe scripts\low_conf_check.py <applicationId> # what the detector sees below 0.35 for one application
.\scripts\collect_screenshots.ps1       # copies the browser captures from Downloads into docs\results\screenshots
# stop one service on purpose (market, 8005), then check it the way the backend does (must print 000):
Get-NetTCPConnection -LocalPort 8005 -State Listen | ForEach-Object { Get-Process -Id $_.OwningProcess | Stop-Process -Force -PassThru | Select-Object Id, ProcessName }
curl.exe -s -o NUL -w "%{http_code}" http://localhost:8005/health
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
- Listings CSV: the market service looks in `samples/market/` first, then `data/processed/`; `data/` is git-ignored, so the file stays on Fahad's laptop (back it up privately).
- Uvicorn needs its own terminal window (it stays busy); run `curl.exe` and `pytest` in a second one with the venv activated.
- When Fahad says "done" after replacing a file, verify with a check command (`Select-String`, `git status --short`): the old contract once stayed in place by mistake.

- **Two venvs:** a new terminal can start with the repo-root `.venv` active (no `fastapi`, `numpy`). Run `.\.venv\Scripts\Activate.ps1` from `ml-services` and check the pytest header says 9.1.1 (the root one shows 9.2.0 and fails collection). `pytest` alone may be "not recognized": use `python -m pytest`.
- **uvicorn keeps its window busy** and prints every decision call (inputs and outputs) at INFO level; run `run_scenarios` and `pytest` in a second terminal; restart uvicorn after changing code.
- **Gemini key:** only in git-ignored `ml-services/.env`; never paste it in chat; the service redacts it from logs.
- `python` can resolve to the global Python even with the venv prompt: run `.\ml-services\.venv\Scripts\python.exe` for the scripts.
- Downloaded `.ps1` files are blocked ("not digitally signed"): `Unblock-File <path>` once.
- A relative path fails when the prompt is in `backend` or `scripts`: `Select-String`, `Remove-Item` and `Expand-Archive` calls went wrong several times; use absolute paths.
- Multi-line PowerShell pastes and here-strings often do not run: use single-line `Add-Content -Value "line1","line2"`.
- Running `start-all.ps1` between stopping a service and submitting restarts it: the first "service-down" run recorded the service as `ok` (the e2e script now refuses it, and the false record was removed). Check with `curl.exe ... http://localhost:8005/health` printing `000` right before the run.
- Chrome full-page capture (DevTools, Ctrl+Shift+P, "Capture full size screenshot") names the file `localhost_5173_applications_<id>.png` and adds ` (1)` for a second capture of the same page.
- Express 5 types `req.params.id` as `string | string[]`: wrap with `String()`. Prisma needs `Prisma.DbNull` to store a null in a Json column. `ts-node` needs `--transpile-only` for scripts outside `src`.
- nodemon restarts the backend on file changes; stop `npm run dev` before `npx prisma migrate dev`. Vite hot-reloads the frontend; press Ctrl+F5 after a larger change.
- A commit made from VS Code once had an empty message (`2562c7e`, amended to `c9669c2`): check `git log --oneline -4`.
- Each service runs in its own PowerShell window: closing a window stops that service.

## 12. Git history so far
Newest first: `d2d84a4` feat(backend): uploads, assess pipeline, review endpoints, human final check (contract 0.7), e2e results; `c9669c2` feat(db): uploads and review columns, DocumentType enum (migration uploads_and_review); `2f0d0b5` feat(ml): decision service (port 8004) with stub reasoner, contract 0.6-draft, scenario results; `56365d7` housekeeping before Day 8 (contract 0.5-draft, status file, README, `.env.example`); `530cb45` docs: progress entry for Day 6-7; `d29d6eb` feat(ml): market valuation and repair-cost service (port 8005), contract 0.3 and 0.4-draft; `bfaae93` feat(ml): document extraction service (port 8002), synthetic samples, evaluation; `c5bb9ca` feat(db): RepairCost table and seed, result columns, contract and docs updates; `cd97633` feat(ml): damage service (contract endpoint, upload route, photo-quality flags). Earlier: `dfbd24d` damage detector (data, training, evaluation, severity) and docs; `b82051e` notebook, line endings, env example; `de8a1f9` SHAP topFactors and contract v0.2; `84ecec0` ceiling test and reports; `47e4019` contract moved to docs; `f4ee952` ML env and layout; `43b85cc` backend skeleton; `ac994cb` initial structure. Not yet committed as of this update: all Day 8-9 files (`ml-services/src/decision/`, `tests/test_decision.py`, contract 0.6-draft, `docs/results/decision_service_results.md`, `DAY9_HANDOVER.md`). Check with `git status --short` and `git log --oneline -3`; no git remote existed on 2026-11-04.
