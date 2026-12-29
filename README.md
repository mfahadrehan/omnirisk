# OmniRisk

**A multi-modal AI underwriting assistant for auto finance.** OmniRisk reads car photos and financial documents, estimates default risk and vehicle value, and recommends APPROVE, REVIEW or REJECT. By default, a human checks every decision before it is final.

Capstone project. Recommendations are a demonstration and are not fit for real lending decisions (see [Limitations](#limitations)).

## What it does

- **Damage detection:** YOLO11n trained on CarDD finds six damage types, with a heuristic severity level.
- **Document extraction:** Tesseract OCR and pdfplumber read salary slips, bank statements and income letters.
- **Default risk:** a calibrated Random Forest with SHAP explanations.
- **Market valuation:** comparable listings adjusted for year and mileage, minus illustrative repair costs.
- **Decision:** transparent rules produce the score and recommendation. A reasoner (template stub or Gemini) only writes the explanation and can ask for review; it cannot change the score.
- **Human review:** login with roles, and a reviewer approves or overrides each recommendation.

## Architecture

```mermaid
flowchart LR
  UI[React dashboard] --> API[Express + TypeScript API]
  API --> DB[(PostgreSQL)]
  API --> DMG[Damage :8001]
  API --> DOC[Documents :8002]
  DMG --> VAL[Valuation :8005]
  VAL --> RISK[Default risk :8003]
  DOC --> DEC[Decision :8004]
  RISK --> DEC
```

The diagram shows the order of the pipeline; the API makes each call and passes results between stages.

**Stack:** React, Vite, TypeScript, Express, Prisma, PostgreSQL, Python, FastAPI, scikit-learn, Ultralytics YOLO, Tesseract.

## Results

| Component | Measure | Result |
|---|---|---|
| Damage detector (374 test images) | mAP50 / mAP50-95 | 0.706 / 0.555 |
| Damage detector (threshold 0.35) | Precision / recall | 0.630 / 0.608 |
| Default risk (34,974 test rows) | ROC-AUC | 0.622 |
| Document extraction (15 synthetic files) | Fields correct | 101 / 105 |
| Market valuation (274 scored listings) | Median absolute error | 7.0% |

Details are in [`docs/results/`](docs/results/).

## Limitations

- The default-risk model is weak. It was trained on another market's approved loans, and its accuracy (78.29%) is no better than always predicting "no default".
- Damage recall is limited, especially for cracks.
- Document extraction was tested on synthetic documents only.
- Valuation uses one cached snapshot of asking prices; 84 of 358 listings had no comparables.
- Repair costs are unverified placeholder estimates.
- Built as a local demo; the ML services have no authentication.

## Getting started (Windows PowerShell)

**Requirements:** Node.js 20+, Python 3.10+, PostgreSQL, Tesseract OCR.

```powershell
Copy-Item .env.example backend\.env
Copy-Item ml-services\.env.example ml-services\.env

cd backend; npm install; npx prisma migrate dev; cd ..
cd ml-services; python -m venv .venv; .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python src\market\seed_repair_costs.py --update
cd ..\frontend; npm install; cd ..
```

Before the first run, set `JWT_SECRET` (at least 32 characters) in `backend/.env`; the server will not start without it. You can generate one with `node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"`. To create an admin, also set `ADMIN_EMAIL`, `ADMIN_NAME` and `ADMIN_PASSWORD` (10 to 72 bytes), then run `backend/scripts/seed-admin.ts`.

```powershell
.\scripts\start-all.ps1     # five ML services and the backend
cd frontend; npm run dev    # http://localhost:5173
```

The decision service uses the stub reasoner by default. For Gemini, set `REASONER=gemini`, `GEMINI_API_KEY` and `GEMINI_MODEL` in `ml-services/.env`, and run `pip install google-genai`.

**Not included in the repo:** trained model files and the market listings data. A fresh clone needs these before damage detection, default risk and valuation will work.

Tests: run `python -m pytest` from `ml-services`.

## Documentation

- [API contract](docs/api-contract.md)
- [Results](docs/results/)

## Data and licences

Damage model trained on [CarDD](https://cardd-ustc.github.io/) (non-commercial research and education use). Ultralytics YOLO is AGPL-3.0.

## Author

**Fahad Rehan** · [GitHub](https://github.com/mfahadrehan) · [Portfolio](https://fahadrehan.vercel.app)
