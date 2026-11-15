# OmniRisk: report notes (Day 12)

Source material for the report, not the report itself. Every number comes from `docs/results/`, `docs/PROJECT_STATUS.md` or the Day 12 handover, and all were produced on the developer's laptop. Nothing here is estimated. Where something is a design choice rather than a measurement, it says so.

Status of this file: step 1 of the Day 12 plan. The short viva answers from `docs/demo_script.md` are in section 6; the full viva list comes in step 7.

---

## 1. What was built, in one paragraph

OmniRisk is a B2B "AI underwriter" for auto finance in Pakistan, built by one developer in 14 days. A browser form takes a loan application, vehicle photos and income documents. One `/assess` call runs five Python services (damage detection, document extraction, market valuation with PKR repair costs, default-risk prediction, decision) and saves the result. The score and the recommendation come only from deterministic rules. The explanatory text comes from a reasoner that is currently a labelled stub (no Gemini key has been used yet). Every decision, APPROVE and REJECT, is checked by a human before it becomes final.

Stack: React 19 + Vite; Node/Express 5/TypeScript; Prisma 6 + PostgreSQL; FastAPI services on CPU; YOLO11n trained on Colab.

---

## 2. Deviations from the original spec

| # | Original spec (`OmniRisk.docx` / `.pptx`) | What was built | Reason | Effect on claims |
|---|---|---|---|---|
| 1 | 10-week execution plan, 2-person team | 14-day plan (first compressed to about one month, then settled at 14 days); one developer working alone since Day 10 | Time available for the project; the reason the partner is no longer on the team is not recorded in the project files (add it if the report needs it) | Scope reduced (rows 3, 4, 5, 9 follow from this) |
| 2 | COCO Car Damage dataset | CarDD (4,000 images, 6 classes, official split) | The spec's COCO car-damage set has 80 images; CarDD has 4,000 images with an official train/val/test split (the project files record the swap, not a written reason beyond this) | CarDD is non-commercial research/education only; boxes only, no part labels, so `part` is always null |
| 3 | Live scraping with `requests` + `undetected_chromedriver` "to bypass anti-bot measures" | Polite `requests` scraper (reads robots.txt, honest user agent, 6 s delay, stops on 403/429/captcha); service uses one cached snapshot of 358 listings (scraped 2026-10-29) | Bypassing anti-bot measures conflicts with respecting robots.txt and the site's terms; later PakWheels' Terms of Service were found to restrict automated access, so no further scraping | Prices are asking prices from one source and one date, not live |
| 4 | Audio and telematics diagnostics (1D CNN, accelerometer) | Not built | First item on the cut list from the start | Listed as future work; no claim made about engine or suspension health |
| 5 | Azure deployment, Azure Cognitive Services, MLOps/CI/CD | Not deployed; everything runs locally on a laptop CPU | Last item on the cut list; time | No cloud, no CI/CD claims |
| 6 | Gemini multi-agent reasoning that produces the risk score | One reasoner interface with two implementations: a labelled template stub (used so far) and a Gemini implementation that is untested against the real API. Score and recommendation come from rules; the reasoner only writes reasons, narrative and a review flag, and cannot lower the review flag | A language model should not free-hand a number; defensible and testable scoring; no API key yet | Every decision text so far is template text, labelled `reasoner: "stub"`. Not multi-agent |
| 7 | Fully automated loan recommendation | Human final check on every decision (`HUMAN_FINAL_CHECK`, default on, contract 0.7) | Default model test ROC-AUC is 0.62: a weak model must not grant or deny a loan alone | Output is a recommendation plus evidence for a reviewer, not an automatic decision |
| 8 | One damage detection result per application | Rule A: only the detections of the one photo with the most detections (tie: higher confidence, then first) go to the valuation | Avoids pricing the same physical damage several times | Damage seen only in other photos is not priced (upward bias in the valuation) |
| 9 | User accounts / enterprise features (implied by "B2B SaaS") | No login; one fixed demo user; `/uploads` has no authentication; no auth between backend and ML services | Cut for time; local demo only | Not a production security model |
| 10 | Document types: bank statements and loan applications | Added salary slips and income letters; `LOAN_APPLICATION` accepted but has no rules | Reason not recorded in the project files; the natural one is that income is evidenced by slips and letters, but confirm before writing it | Extra scope, third on the cut list |
| 11 | Damage model as CNN (segmentation implied by "damage mapping") | YOLO11n box detection, no segmentation | Lighter, reliable on a free T4, contract needs only a box | Box area overestimates the damaged area; severity uses box area consistently in training statistics and at inference |
| 12 | Default model may use income and debt-to-income | Seven features only: loanToValue, applicantAge, employmentType, creditScore, activeLoanCount, delinquentAccountCount, creditHistoryMonths | The training data (L&T Vehicle Loan Default) has no income or DTI; raw amounts do not transfer between markets | Income and DTI from documents reach the decision step as evidence only |
| 13 | SHAP/LIME | SHAP only (on the default model); no LIME | Time | Explainability for the default model, not for the detector |
| 14 | Repair-cost lookup in PKR | PostgreSQL table `RepairCost` with 18 rows (6 labels x 3 severities); all figures are unverified placeholders marked illustrative | No usable Pakistani source found; no workshop quotes obtained | Repair deductions are illustrative everywhere they appear |
| 15 | Live valuation | Median of comparables, adjusted to target year and mileage with shared slopes; 25th to 75th percentile range | Simple, defensible, trainable on 358 rows | Mileage effect is almost zero in the fit; `variant` ignored |

Notes on wording for the report:
- Call rule A, no login, no auth between services and the labelled stub "simplifications", not features.
- Do not describe the system as "multi-agent" or "powered by Gemini" unless a real Gemini run is done and labelled as a single run.

---

## 3. Data sources and licences

| Item | Source | Licence / terms | What to say |
|---|---|---|---|
| Damage images | CarDD: Wang, Li and Wu, IEEE Transactions on Intelligent Transportation Systems, 2023 | Non-commercial research and education use only | Cite it; state that the detector's weights inherit this restriction; the project is academic |
| Detector framework | Ultralytics YOLO11 (training 8.4.176, evaluation 8.4.177) | AGPL-3.0 | State it; note the version difference between training and evaluation |
| Default-risk data | L&T Vehicle Loan Default (Kaggle), 233,154 rows, default rate 21.71% | Kaggle dataset terms (check the exact licence text before submission) | A different market, and only loans that were approved and disbursed |
| Market listings | PakWheels used-car search pages, 358 listings, scraped 2026-10-29 | robots.txt allowed the search path; the Terms of Service restrict automated access (as recorded in the 2026-11-04 decision; the developer has not yet read the terms himself) | Disclose in the report and to the supervisor (not yet told); no further scraping; snapshot kept private and not committed to a public repo; a permitted live source is future work |
| Documents | 15 synthetic samples generated by `make_samples.py` (invented data, each page marked SYNTHETIC SAMPLE) | Own work | Layouts C and D imitate only the structure of one real company slip; the real slip contains personal identifiers and is never committed or uploaded |
| Repair costs | Developer's unverified placeholders | n/a | Labelled illustrative in the data, API, UI and report |
| OCR | Tesseract 5.5.3 (UB-Mannheim build) | Apache-2.0 | Output differs between Tesseract versions |

---

## 4. Limitations (real findings only)

### 4.1 Default-risk model
- Test ROC-AUC 0.6222 (95% bootstrap interval 0.6155 to 0.6291), test split 34,974 rows. It ranks risk usefully but is modest. It is not an approve/reject gate.
- Accuracy is 78.30% against 78.29% for "always predict no default". A gradient-boosting ceiling test reached at most 78.32%. Always quote accuracy next to this baseline.
- The trainer's 80+% accuracy requirement (first said 90+%) cannot be met on this data. Which metric applies has to be confirmed with the trainer (step 3).
- Probabilities are calibrated to the training population (mean prediction 0.2161 against actual 0.2171 on the test split). Risk bands are relative (validation quartiles): default rates LOW 12.72%, MEDIUM 21.72%, HIGH 31.05%.
- Different market and selection bias: the data is from another country's vehicle loans and contains only approved, disbursed loans. Performance on Pakistani auto finance is unknown.
- Fairness: `applicantAge` carries about 12.1% of total SHAP importance. Whether age should influence decisions at all is an open fairness question; the result page shows the applicant inputs. A missing `employmentType` looked "safe" in SHAP on a small sample (mean SHAP -0.0160 against +0.0195 for self-employed), so the form requires it. SHAP describes what the model learned, not what causes default.
- The `confidence` of this service is a data-support score built from design penalties, not a measured value.

### 4.2 Damage detector
- Test split 374 images / 785 boxes: mAP50 0.706, mAP50-95 0.555, precision 0.630, recall 0.608 at threshold 0.35 (chosen on validation). Roughly four in ten annotated boxes are not matched, so missed damage underestimates repair cost.
- Crack is weakest (mAP50 0.335; recall 0.300, interval about 0.21 to 0.42). Dent and scratch are mediocre. Per-class counts are small (tire_flat 32 boxes, crack 70), so per-class numbers are noisy.
- No evaluation on blurry, dark, heavily angled or reflective photos; CarDD photos are mostly clear daytime shots.
- Real example: on `images.jpg` (own photo, obvious fender and bumper damage) only a `tire_flat` box was kept (0.776). With the floor lowered to 0.05 the next best scores were 0.146 and 0.106, so a lower threshold would not help. There is no bumper class and no part labels. One photo is an example, not a statistic; the threshold and image size must not be tuned on it.
- Overall severity is the maximum over boxes and each box's severity is a tercile of train box areas, so 255 of the 374 test photos read "severe" (103 moderate, 12 minor, 4 none; `docs/results/demo_photo_scan.csv`). Damage alone adds at most 19 points to the score and cannot reach REJECT. This is a property of the design constants, not a bug.
- Quality flags (blurry, low light, reflection, low resolution) and severity are unscored heuristics.
- "Class accuracy once damage is located" is 477 of 504 (94.6%). It ignores misses and false alarms; if quoted, describe it exactly that way.
- Single training run, single seed; `cache=ram` means it is not guaranteed bit-for-bit reproducible.
- Unexplained and parked: photo confidence 0.89 through the backend (file URL) against 0.8958 through the upload route for `002138.jpg`, same bytes. Mention only if asked.

### 4.3 Document extraction
- 101 of 105 fields correct on 15 SYNTHETIC documents (12 clean: 84/84; 3 degraded: 17/21). The 4 misses are nulls, none wrong. Document type was classified correctly 15/15.
- The rules were written while looking at the same layouts, so this tests the mechanism, not real-world accuracy. Real Pakistani bank statements, other employers' slips, stamps and handwriting are untested. The degraded set is three files made by the developer.
- A correct name can be nulled when Tesseract gives a low word confidence on a clean image: the 0.50 cutoff is fragile and version-dependent (safe direction, goes to review).
- Bank-statement income is a net figure (median salary credit); a salary slip gives gross. Bank-statement-only applications sit near the review line (confidences 0.63 and 0.64 on the clean OCR samples).
- `employmentStatus` is weak evidence. No loan line gives debt null, so "no debt" cannot be told from "not shown".
- A wrong document-type hint overrides the service's own classification (a bank statement typed as a salary slip gave no income and confidence 0). The form default is now "Not sure"; the mislabelled `bank_statement_02.pdf` was not retested with it.
- OCR path took a median of 2.34 s per document on the laptop CPU (text PDFs 0.08 s); single run.

### 4.4 Market valuation and repair costs
- One source, one scrape date, asking prices (not sale prices), user-entered mileage, possible duplicate sellers.
- Spot check (2026-11-15, manual, by browser, 3 random listings of the 358, compared with the live pages): make, model, year, city and mileage matched on all 3. Price matched on 2 (Vezel PKR 7,200,000; Corolla PKR 3,460,000). The third (Alsvin) showed PKR 3,650,000 on the page against 3,790,000 in the snapshot, 140,000 lower (about 3.7%); the most likely cause is a price cut after the 2026-10-29 scrape, but a parsing error cannot be ruled out from one listing. This is a small check, not proof for all 358 rows.
- Leave-one-out on 358 listings: 274 scored, 84 (23.5%) had no comparables. Median absolute error 7.0%, mean 10.3%; the true price was inside the returned range 64.2% of the time. The range is not a confidence interval. Errors are against asking prices.
- Coverage is the main limit. Demo with well-covered models (Corolla, Civic, Mehran, City, Cultus, Alto, Wagon).
- Fitted year effect 0.0653 per year; mileage effect almost zero (-0.0014 per 10,000 km), so prices are driven by make, model and year. `variant` is ignored. Newer 2025-2026 cars with low mileage may carry a premium the median hides.
- The best-covered model (Corolla, 11 comparables) still gets confidence 0.58 and needsReview true because of the price spread (cause not investigated). Constants were not tuned to pass the demo.
- Repair costs: 18 unverified placeholders, one figure per label and severity for every car, severity from box area (says little for tires, glass, lamps). A repair deduction is not the loss in value.
- When the damage stage fails, the valuation runs with no damage items, so adjusted value and loan-to-value assume an undamaged car (optimistic). The page says so.
- The listings file is third-party data; it is not committed and should be backed up privately.

### 4.5 Decision service and orchestration
- All score weights and thresholds are design constants, not calibrated. APPROVE needs score 35 or below, REJECT 70 or above, both only with no review gate.
- The five invented scenarios (and the 2,592-combination honesty sweep) illustrate the rules; they are not an evaluation. 109 ML tests pass.
- Loan-to-adjusted-value partly repeats the default model's `loanToValue` (kept small on purpose).
- The honesty check is keyword-based, not proof of truthfulness.
- Gemini path untested; every text so far is stub template text.
- A loan far above the car's value (loan-to-value above 2) skips the default-risk stage and goes to a human instead of an automatic REJECT (real run: PKR 30,000,000 loan, loan-to-value 5.8434, REVIEW, score 68, confidence 0.59).
- A failed stage is never invented over: it is saved with its reason and the case is escalated. A failed decision stage saves no score.
- No automated tests for the backend or frontend in the repo (behaviour checked with `e2e.ts` and by hand in the browser). Render tests built in the assistant's sandbox were not shipped.
- Security: local demo only; services fetch any http(s) URL and `file:///` paths by default; no authentication between services.

### 4.6 End-to-end runs (what they do and do not show)
Single runs on the developer's laptop, stub reasoner. They show that the pipeline works, that failures are handled and escalated, and that the review paths work. They are NOT an accuracy evaluation.

| Run | Result |
|---|---|
| light damage (`002138.jpg` + `salary_slip_05.pdf`) | APPROVE, score 21, confidence 0.69; backend 2,351 ms |
| heavy damage (`001536.jpg`, 8 items) | REVIEW, score 39, confidence 0.67; repair deduction PKR 222,000 (illustrative) |
| market service stopped | valuation failed after 2 attempts; REVIEW, score 38, confidence 0.70 |
| no market comparables | REVIEW, score 59, confidence 0.00 |
| REJECT case (loan PKR 4,650,000; age 34; credit score 300; 3 loans; 3 delinquent; no history) | REJECT, score 100 (raw 103.98, capped), default probability 45.5%; found by probing 432 profiles (probabilities 0.0889 to 0.4826) |
| loan PKR 30,000,000 | default risk skipped; REVIEW, score 68, confidence 0.59 |
| damage service down | REVIEW, score 23, confidence 0.59 (whether it was stopped on purpose is not confirmed) |

Review paths exercised in the browser: confirmed APPROVE, confirmed REJECT, overridden APPROVE, decided REVIEW.

---

## 5. Future work

- Telematics / audio: smartphone engine sound (1D CNN) and accelerometer diagnostics, cut from this build.
- A permitted live market source (an official API or data agreement) instead of one scraped snapshot; separate models by variant; sale prices rather than asking prices.
- Real repair costs: dated, named workshop quotes by make, part and severity; model diminished value.
- Real documents: collect real (consented, anonymised) Pakistani bank statements and slips; retest the rules; handwritten and stamped documents.
- A default model trained on Pakistani, ideally including rejected applicants and income features; fairness audit including whether age should be an input.
- A part-aware or segmentation damage model, a bumper class, per-class thresholds, and tests on blurry, dark and angled photos. Optional `damage_v2` experiment (YOLO11s, imgsz 800) compared on validation only.
- Gemini: one real run first, then two or three specialist agents (documents, collateral, credit) validated against the same JSON schema, with the rules still setting the score.
- Platform: login and roles, authentication between services, backend and frontend automated tests, Azure deployment, CI/CD and monitoring (the MLOps part of the spec).
- LIME or equivalent explanations for the detector and the full decision.

---

## 6. Short viva answers already in `docs/demo_script.md`

These are the nine answers at the end of the demo script, restated here so the report and the demo say the same thing. Step 7 will extend them to the full question list.

- **Accuracy?** Default model: test ROC-AUC 0.6222 (95% interval 0.6155 to 0.6291); accuracy 78.30% against 78.29% for "always predict no default", so it ranks risk but does not beat the baseline on accuracy. Damage detector: mAP50 0.706, mAP50-95 0.555, precision 0.630, recall 0.608 on the CarDD test split; there is no single accuracy.
- **Why a human check on everything?** The model is weak and trained on another market's approved loans. The system recommends and a person decides (contract 0.7, `HUMAN_FINAL_CHECK`).
- **Is Gemini used?** Not yet tested. The text on the pages is stub template text and is labelled so. The score and recommendation always come from fixed rules, not from a language model.
- **Where does the detector fail?** It misses damage (recall 0.608). On the developer's own photo it kept only a flat-tyre box next to obvious fender damage. The reviewer sees the boxes next to the photo.
- **Are the repair costs real?** No: 18 illustrative placeholders, labelled so on every page.
- **Are the prices real?** Asking prices from one cached marketplace snapshot (2026-10-29), not sale prices; no live scraping.
- **Were the documents real?** Extraction was tested on synthetic documents only; the report states it as a test of the mechanism.
- **Why is severity so often "severe"?** Overall severity is the maximum over boxes; 255 of 374 test photos read severe (`docs/results/demo_photo_scan.csv`).
- **Fairness?** Age carries about 12% of the default model's SHAP importance; the page shows the applicant inputs so a reviewer can see what the model used.

Demo scenes and their expected results (scene 1 to 6) are in `docs/demo_script.md`; the same runs are listed in section 4.6.

---

## 7. Not yet in this file

- The one-page results summary (step 2) and the trainer message (step 3).
- The full viva list of 25 questions plus 8 hard ones (step 7).
- Items to confirm before submission: read PakWheels' terms yourself and tell the supervisor (both still open per the status file); the spot check is now done (section 4.4), so update the status file's open list; exact Kaggle licence text for the loan dataset; why the partner left, if the report mentions it; whether the damage-service-down run was deliberate.
