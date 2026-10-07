# OmniRisk

Multi-modal AI underwriter for auto finance: damage detection, document extraction,
default prediction, market valuation and Gemini-based risk reasoning.

## Structure
| Folder | Purpose |
|---|---|
| `backend/` | Express + TypeScript API, Prisma + PostgreSQL |
| `frontend/` | React dealership dashboard |
| `ml-services/` | Python AI services (damage, documents, default-risk, market, decision) |
| `docs/` | API contract and project documentation |

## Prerequisites
- Node.js 20+ and npm
- Python 3.10+
- Docker Desktop (for PostgreSQL)

## Quick start
1. `Copy-Item .env.example backend\.env`
2. Start the database: _(Step 3)_
3. Backend: `cd backend; npm install; npm run dev`
4. ML services: _(added as built)_
5. Frontend: _(added as built)_

## API contract
See [docs/api-contract.md](docs/api-contract.md).

## Team
- AI/ML: Fahad
- Platform (backend/frontend/infra): _partner name_