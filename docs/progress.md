# OmniRisk progress log

- Day 3, damage detector: YOLO11n fine-tuned on CarDD (6 classes, boxes), 50 epochs on a Colab T4. TEST split (374 images): mAP50 0.706, mAP50-95 0.555. At confidence 0.35 (chosen on validation): overall precision 0.630, recall 0.608. Strong on glass_shatter, tire_flat and lamp_broken; weak on crack (mAP50-95 0.188). Details and limitations: `docs/results/damage_test_results.md`.
Day 4 (cleanup): damage threshold kept at 0.35 (chosen on validation, F1 flat from 0.30 to 0.45); contract examples fixed (part null) and repair-cost matrix decided as a PostgreSQL table; migration repair_cost_and_result_columns applied (RepairCost table plus valuationResult, defaultResult, decisionResult, applicantProfile); 18 RepairCost rows seeded with empty costs (real quotes still needed); psycopg added to ml-services.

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
