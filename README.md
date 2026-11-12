# OmniRisk

Multi-modal AI underwriter for auto finance: damage detection, document extraction,
default prediction, market valuation and risk reasoning (Gemini, or a stub reasoner while
no API key is set). University project (report, demo and viva), built by one developer.
Telematics/audio is out of scope (future work).

**Every decision is checked by a human before it is final** (policy `HUMAN_FINAL_CHECK`, on by
default, contract 0.7). The system recommends; a reviewer approves or overrides.

## Structure
| Folder | Purpose |
|---|---|
| `backend/` | Express + TypeScript API, Prisma + PostgreSQL, orchestration of the ML services |
| `frontend/` | React dashboard (apply, result, reviewer queue) |
| `ml-services/` | Python (FastAPI) services under `src/`: damage, documents, default_risk, market, decision |
| `scripts/` | `start-all.ps1` (start and health-check everything), `scan_photos.py` (pick demo photos) |
| `docs/` | API contract, project status, progress log, results |

## Services and ports
| Service | Port | Module / command |
|---|---|---|
| backend | 4000 | `npm run dev` (from `backend`) |
| damage | 8001 | `src.damage.api:app` |
| documents | 8002 | `src.documents.api:app` |
| default-risk | 8003 | `src.default_risk.api:app` |
| decision | 8004 | `src.decision.api:app` (stub reasoner unless `REASONER=gemini`) |
| market | 8005 | `src.market.api:app` |

Start everything (each service in its own window, then a `/health` check of all six):

```powershell
.\scripts\start-all.ps1          # start and check health; already-running services are skipped
.\scripts\start-all.ps1 -Stop    # close the windows this script opened
```

If PowerShell blocks the script ("not digitally signed"), run `Unblock-File .\scripts\start-all.ps1` once.
To start one service by hand, from `ml-services` with the venv active:
`uvicorn src.<module>.api:app --port <port>`.

## Environment variables
Backend (`backend/.env`; every variable except `DATABASE_URL` has a default):

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | none | PostgreSQL connection string (Prisma) |
| `PORT` | 4000 | backend port |
| `UPLOAD_DIR` | `backend/uploads` | where uploaded photos and documents are stored |
| `PUBLIC_BASE_URL` | `http://localhost:<PORT>` | base URL the Python services use to download uploads |
| `ML_DAMAGE_URL` | `http://localhost:8001` | damage service |
| `ML_DOCUMENTS_URL` | `http://localhost:8002` | documents service |
| `ML_DEFAULT_RISK_URL` | `http://localhost:8003` | default-risk service |
| `ML_DECISION_URL` | `http://localhost:8004` | decision service |
| `ML_MARKET_URL` | `http://localhost:8005` | market service |
| `ML_TIMEOUT_MS` | 30000 | per-call timeout (placeholder value) |
| `ML_DECISION_TIMEOUT_MS` | 60000 | decision-call timeout (placeholder value) |
| `CONFIDENCE_THRESHOLD` | 0.6 | a stage below this confidence forces human review (placeholder value) |
| `HUMAN_FINAL_CHECK` | true | `false` = only the safety-net rules; a clean APPROVE/REJECT is then final |

ML services (`ml-services/.env`, git-ignored; see `ml-services/.env.example`):

| Variable | Service | Meaning |
|---|---|---|
| `REASONER` | decision | `stub` (no key needed) or `gemini` |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | decision | needed only when `REASONER=gemini` (also `pip install google-genai`) |
| `DECISION_LOG_PATH`, `GEMINI_TIMEOUT_S` | decision | optional |
| `DATABASE_URL` | market | repair-cost table; read from the environment or `backend/.env` |
| `MARKET_CSV` | market | overrides the listings file location |
| `TESSERACT_CMD` | documents | path to `tesseract.exe` if it is not on PATH |
| `OCR_PSM`, `OCR_BINARIZE` | documents | OCR page mode (default 6) and thresholding (default off) |
| `DOC_MAX_BYTES`, `DOC_REVIEW_THRESHOLD`, `DOC_ALLOW_FILE_URLS` | documents | file size limit, review threshold (0.6), allow `file:///` URLs |

## Backend API (port 4000)
| Method and path | Purpose |
|---|---|
| `POST /api/applications` | create a DRAFT application (loan, vehicle, applicant profile) |
| `POST /api/applications/:id/files` | multipart upload: `photos` (JPEG/PNG, up to 10), `documents` (PDF/PNG/JPEG, up to 5), `documentTypes` |
| `POST /api/applications/:id/assess` | run the pipeline and save the result |
| `GET /api/applications` | list; `?status=PENDING_REVIEW` is the reviewer queue |
| `GET /api/applications/:id` | application, files and the full saved assessment |
| `PATCH /api/applications/:id/review` | human decision `APPROVE` or `REJECT` (+ note) |

There is no login: every application belongs to one fixed demo user, and `/uploads` has no
authentication. This is a local demo setup only.

## Prerequisites
- Node.js 20+ and npm
- Python 3.10+ (laptop CPU is enough; training ran on Colab)
- PostgreSQL 18 (native install) with a database matching `DATABASE_URL`
- Tesseract OCR (UB-Mannheim Windows build) for the documents service

## Quick start (Windows PowerShell)
1. `Copy-Item .env.example backend\.env`, then `Copy-Item ml-services\.env.example ml-services\.env` (Gemini values are optional while `REASONER=stub`).
2. Backend: `cd backend; npm install; npx prisma migrate dev` (stop `npm run dev` before migrating).
3. ML: `cd ml-services; python -m venv .venv; .\.venv\Scripts\Activate.ps1; python -m pip install -r requirements.txt`.
4. Repair costs: `python src\market\seed_repair_costs.py --update` (the 18 values are illustrative placeholders).
5. From the repo root: `.\scripts\start-all.ps1`. Expect six UP lines.
6. Tests: `pytest` from `ml-services`.

## End-to-end check
With everything running, from `backend`:

```powershell
npx ts-node --transpile-only scripts/e2e.ts light-damage
npx ts-node --transpile-only scripts/e2e.ts heavy-damage
npx ts-node --transpile-only scripts/e2e.ts service-down   # stop one service first
```

Each run sends a real photo and a synthetic salary slip through the backend and all five services,
prints the stage timings and the decision, and records it in `docs/results/end_to_end_results.md`
and `docs/results/e2e/`. These runs show that the pipeline works; they are not an accuracy evaluation.

## Files that are not in git
`ml-services/models/default_risk_v1.joblib`, `ml-services/models/damage_best.pt`,
`ml-services/data/processed/market_sample.csv` (third-party listings: keep out of public repos),
`backend/uploads/`, `.env` files. Datasets (`ml-services/data/`) are only needed to retrain.
The default-risk model is regenerated with the `src.default_risk` modules
(see `docs/PROJECT_STATUS.md`, command cheat sheet).

## Documents
- API contract (source of truth for JSON shapes): [docs/api-contract.md](docs/api-contract.md)
- Status and decisions: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md)
- Daily log: [docs/progress.md](docs/progress.md); results: `docs/results/`

## Author
Fahad (AI/ML services, backend and dashboard).
