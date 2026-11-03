# OmniRisk

Multi-modal AI underwriter for auto finance: damage detection, document extraction,
default prediction, market valuation and Gemini-based risk reasoning.
University project (report, demo and viva). Telematics/audio is out of scope (future work).

## Structure
| Folder | Purpose |
|---|---|
| `backend/` | Express + TypeScript API, Prisma + PostgreSQL |
| `frontend/` | React dealership dashboard |
| `ml-services/` | Python (FastAPI) services under `src/`: damage, documents, default_risk, market, decision |
| `docs/` | API contract, project status, progress log, results |

## Services and ports
| Service | Port | Start (from `ml-services`, venv active) |
|---|---|---|
| backend | 4000 | `npm run dev` (from `backend`) |
| damage | 8001 | `uvicorn src.damage.api:app --port 8001` |
| documents | 8002 | `uvicorn src.documents.api:app --port 8002` |
| default-risk | 8003 | `uvicorn src.default_risk.api:app --port 8003` |
| decision (Gemini) | 8004 | in progress |
| market | 8005 | `uvicorn src.market.api:app --port 8005` |

## Prerequisites
- Node.js 20+ and npm
- Python 3.10+ (laptop CPU is enough; training ran on Colab)
- PostgreSQL 18 (native install) with a database matching `DATABASE_URL`
- Tesseract OCR (UB-Mannheim Windows build) for the documents service

## Quick start (Windows PowerShell)
1. `Copy-Item .env.example backend\.env`, then `Copy-Item ml-services\.env.example ml-services\.env` and fill in the Gemini values.
2. Backend: `cd backend; npm install; npx prisma migrate dev; npm run dev` (check `http://localhost:4000/health`).
3. ML: `cd ml-services; python -m venv .venv; .\.venv\Scripts\Activate.ps1; python -m pip install -r requirements.txt`.
4. Repair costs: `python src\market\seed_repair_costs.py --update`.
5. Start each service in its own terminal (table above); every service has `GET /health`.
6. Tests: `pytest` from `ml-services`.

## Files that are not in git (get them from Fahad)
`ml-services/models/default_risk_v1.joblib`, `ml-services/models/damage_best.pt`,
`ml-services/data/processed/market_sample.csv` (third-party listings: keep out of public repos).
Datasets (`ml-services/data/`) are only needed to retrain.

## Documents
- API contract (source of truth for JSON shapes): [docs/api-contract.md](docs/api-contract.md)
- Status and decisions: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md)
- Daily log: [docs/progress.md](docs/progress.md); results: `docs/results/`

## Team
- AI/ML: Fahad
- Platform (backend/frontend/infra): _partner name_
