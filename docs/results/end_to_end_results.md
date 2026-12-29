# End-to-end pipeline runs

Each section is real output printed by `backend/scripts/e2e.ts` on the development laptop, through the backend and all five Python services. These runs show that the pipeline works. They are **not** an accuracy evaluation: one invented application per case, the same car, loan and salary slip every time, only the photo (or a stopped service) changes. The decision text comes from the stub reasoner (no Gemini key), not from a language model. Timings are single runs on one laptop (CPU only), not averages.

## all-services-down (accidental run with the light-damage inputs, 2026-11-11T14:13:59.778Z)

- Case: photo with 1 minor detection (scan confidence 0.8958)
- Inputs: loan PKR 3,000,000, Honda Civic 2018, 70,000 km; photo `002138.jpg`; document `salary_slip_05.pdf` (SALARY_SLIP, synthetic)
- Full response: `docs/results/e2e/light-damage_2026-11-11T14-13-59-778Z.json`

Health before the run: damage 8001 DOWN; documents 8002 DOWN; default-risk 8003 DOWN; decision 8004 DOWN; market 8005 DOWN

HTTP timings (ms): create 951, upload 127, assess 417, read back 15. Backend pipeline total: 365 ms.

| Stage | Status | Attempts | ms | Error / note |
|---|---|---:|---:|---|
| damage | failed | 2 | 338 | connection_error: ECONNREFUSED (fetch failed) |
| decision | failed | 2 | 8 | connection_error: ECONNREFUSED (fetch failed) |
| documents | failed | 2 | 107 | connection_error: ECONNREFUSED (fetch failed) |
| valuation | failed | 2 | 8 | connection_error: ECONNREFUSED (fetch failed) |
| defaultRisk | failed | 2 | 8 | connection_error: ECONNREFUSED (fetch failed) |

| Result | Value |
|---|---|
| Application status | PENDING_REVIEW |
| Recommendation | none |
| Risk score | none |
| Confidence | none |
| Needs human review | true |
| Review reasons | stage_failed:damage, stage_failed:documents, stage_failed:valuation, stage_failed:defaultRisk, stage_failed:decision, human_final_check_policy |
| Reasoner | n/a |
| Damage | n/a item(s), overall n/a |
| Valuation | market null, repair deduction null (illustrative costs), adjusted null, confidence n/a |
| Documents | confidence n/a, monthly income null |
| Default probability | n/a (loanToValue computed null) |

## light-damage (2026-11-11T20:28:34.045Z)

- Case: photo with 1 minor detection (scan confidence 0.8958)
- Inputs: loan PKR 3,000,000, Honda Civic 2018, 70,000 km; photo `002138.jpg`; document `salary_slip_05.pdf` (SALARY_SLIP, synthetic)
- Full response: `docs/results/e2e/light-damage_2026-11-11T20-28-34-045Z.json`

Health before the run: damage 8001 UP damage-yolo11n-1.0.0; documents 8002 UP doc-extract-rules-1.0.0; default-risk 8003 UP default-rf-1.0.0; decision 8004 UP decision-rules-1.0.0; market 8005 UP market-1.0.0

HTTP timings (ms): create 1369, upload 59, assess 2409, read back 16. Backend pipeline total: 2351 ms.

| Stage | Status | Attempts | ms | Error / note |
|---|---|---:|---:|---|
| damage | ok | 1 | 594 |  |
| decision | ok | 1 | 25 |  |
| documents | ok | 1 | 287 |  |
| valuation | ok | 1 | 925 |  |
| defaultRisk | ok | 1 | 805 |  |

| Result | Value |
|---|---|
| Application status | PENDING_REVIEW |
| Recommendation | APPROVE |
| Risk score | 21 |
| Confidence | 0.69 |
| Needs human review | true |
| Review reasons | human_final_check_policy |
| Reasoner | stub |
| Damage | 1 item(s), overall minor |
| Valuation | market PKR 5,179,000, repair deduction PKR 5,000 (illustrative costs), adjusted PKR 5,174,000, confidence 0.69 |
| Documents | confidence 0.8, monthly income 112400 |
| Default probability | 0.1029 (loanToValue computed 0.5798) |

## heavy-damage (2026-11-11T20:29:06.886Z)

- Case: photo with 8 severe-class detections (scan confidence 0.6684)
- Inputs: loan PKR 3,000,000, Honda Civic 2018, 70,000 km; photo `001536.jpg`; document `salary_slip_05.pdf` (SALARY_SLIP, synthetic)
- Full response: `docs/results/e2e/heavy-damage_2026-11-11T20-29-06-886Z.json`

Health before the run: damage 8001 UP damage-yolo11n-1.0.0; documents 8002 UP doc-extract-rules-1.0.0; default-risk 8003 UP default-rf-1.0.0; decision 8004 UP decision-rules-1.0.0; market 8005 UP market-1.0.0

HTTP timings (ms): create 109, upload 30, assess 871, read back 7. Backend pipeline total: 841 ms.

| Stage | Status | Attempts | ms | Error / note |
|---|---|---:|---:|---|
| damage | ok | 1 | 439 |  |
| decision | ok | 1 | 12 |  |
| documents | ok | 1 | 236 |  |
| valuation | ok | 1 | 129 |  |
| defaultRisk | ok | 1 | 260 |  |

| Result | Value |
|---|---|
| Application status | PENDING_REVIEW |
| Recommendation | REVIEW |
| Risk score | 39 |
| Confidence | 0.67 |
| Needs human review | true |
| Review reasons | decision_service_flagged_review, recommendation_review, human_final_check_policy |
| Reasoner | stub |
| Damage | 8 item(s), overall severe |
| Valuation | market PKR 5,179,000, repair deduction PKR 222,000 (illustrative costs), adjusted PKR 4,957,000, confidence 0.69 |
| Documents | confidence 0.8, monthly income 112400 |
| Default probability | 0.1009 (loanToValue computed 0.6052) |

## service-down (2026-11-11T20:47:15.389Z)

- Case: light-damage photo, with one service stopped on purpose before the run
- Inputs: loan PKR 3,000,000, Honda Civic 2018, 70,000 km; photo `002138.jpg`; document `salary_slip_05.pdf` (SALARY_SLIP, synthetic)
- Full response: `docs/results/e2e/service-down_2026-11-11T20-47-15-389Z.json`

Health before the run: damage 8001 UP damage-yolo11n-1.0.0; documents 8002 UP doc-extract-rules-1.0.0; default-risk 8003 UP default-rf-1.0.0; decision 8004 UP decision-rules-1.0.0; market 8005 DOWN

HTTP timings (ms): create 229, upload 53, assess 565, read back 6. Backend pipeline total: 516 ms.

| Stage | Status | Attempts | ms | Error / note |
|---|---|---:|---:|---|
| damage | ok | 1 | 248 |  |
| decision | ok | 1 | 10 |  |
| documents | ok | 1 | 151 |  |
| valuation | failed | 2 | 9 | connection_error: ECONNREFUSED (fetch failed) |
| defaultRisk | ok | 1 | 249 |  |

| Result | Value |
|---|---|
| Application status | PENDING_REVIEW |
| Recommendation | REVIEW |
| Risk score | 38 |
| Confidence | 0.7 |
| Needs human review | true |
| Review reasons | decision_service_flagged_review, stage_failed:valuation, recommendation_review, human_final_check_policy |
| Reasoner | stub |
| Damage | 1 item(s), overall minor |
| Valuation | market null, repair deduction null (illustrative costs), adjusted null, confidence n/a |
| Documents | confidence 0.8, monthly income 112400 |
| Default probability | 0.1339 (loanToValue computed null) |


## light-damage (2026-11-16T05:48:07.636Z)

- Case: photo with 1 minor detection (scan confidence 0.8958)
- Inputs: loan PKR 3,000,000, Honda Civic 2018, 70,000 km; photo `002138.jpg`; document `salary_slip_05.pdf` (SALARY_SLIP, synthetic)
- Full response: `docs/results/e2e/light-damage_2026-11-16T05-48-07-636Z.json`

Health before the run: damage 8001 UP damage-yolo11n-1.0.0; documents 8002 UP doc-extract-rules-1.0.0; default-risk 8003 UP default-rf-1.0.0; decision 8004 UP decision-rules-1.0.0; market 8005 UP market-1.0.0

HTTP timings (ms): create 46, upload 102, assess 1868, read back 16. Backend pipeline total: 1779 ms.

| Stage | Status | Attempts | ms | Error / note |
|---|---|---:|---:|---|
| damage | ok | 1 | 455 |  |
| decision | ok | 1 | 22 |  |
| documents | ok | 1 | 204 |  |
| valuation | ok | 1 | 843 |  |
| defaultRisk | ok | 1 | 455 |  |

| Result | Value |
|---|---|
| Application status | PENDING_REVIEW |
| Recommendation | APPROVE |
| Risk score | 21 |
| Confidence | 0.69 |
| Needs human review | true |
| Review reasons | human_final_check_policy |
| Reasoner | stub |
| Damage | 1 item(s), overall minor |
| Valuation | market PKR 5,179,000, repair deduction PKR 5,000 (illustrative costs), adjusted PKR 5,174,000, confidence 0.69 |
| Documents | confidence 0.8, monthly income 112400 |
| Default probability | 0.1029 (loanToValue computed 0.5798) |

## light-damage (2026-11-16T10:02:10.908Z)

- Case: photo with 1 minor detection (scan confidence 0.8958)
- Inputs: loan PKR 3,000,000, Honda Civic 2018, 70,000 km; photo `002138.jpg`; document `salary_slip_05.pdf` (SALARY_SLIP, synthetic)
- Full response: `docs/results/e2e/light-damage_2026-11-16T10-02-10-908Z.json`

Health before the run: damage 8001 UP damage-yolo11n-1.0.0; documents 8002 UP doc-extract-rules-1.0.0; default-risk 8003 UP default-rf-1.0.0; decision 8004 UP decision-rules-1.0.0; market 8005 UP market-1.0.0

HTTP timings (ms): create 8, upload 26, assess 1004, read back 17. Backend pipeline total: 969 ms.

| Stage | Status | Attempts | ms | Error / note |
|---|---|---:|---:|---|
| damage | ok | 1 | 323 |  |
| decision | ok | 1 | 29 |  |
| documents | ok | 1 | 140 |  |
| valuation | ok | 1 | 136 |  |
| defaultRisk | ok | 1 | 480 |  |

| Result | Value |
|---|---|
| Application status | PENDING_REVIEW |
| Recommendation | APPROVE |
| Risk score | 21 |
| Confidence | 0.69 |
| Needs human review | true |
| Review reasons | human_final_check_policy |
| Reasoner | stub |
| Damage | 1 item(s), overall minor |
| Valuation | market PKR 5,179,000, repair deduction PKR 5,000 (illustrative costs), adjusted PKR 5,174,000, confidence 0.69 |
| Documents | confidence 0.8, monthly income 112400 |
| Default probability | 0.1029 (loanToValue computed 0.5798) |
