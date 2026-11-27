# GlosaGuard

**Synthetic portfolio project.** A multi-tenant SaaS that analyzes the risk of *glosa* (claim denials by health insurers) in Brazilian hospital billing, before the claim is sent.

All data in this project is synthetic. It is not connected to any real hospital, insurer or patient.

## What it does
- Imports billing guides in the **TISS/ANS** XML standard and spreadsheets
- Runs a **rules engine** that flags items likely to be denied, per insurer
- Dashboard with risk by insurer, rule and period, plus PDF and Excel reports
- AI-assisted analysis of guides (Anthropic API, optional)
- Multi-tenant authentication (JWT), e-mail confirmation and password reset

## Stack
| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2.0 (async), Pydantic |
| Database | PostgreSQL (Supabase) |
| Async jobs | Celery + Redis |
| Reports | ReportLab (PDF), Excel export |
| Frontend | React + Vite |
| Deploy | Railway (API) · Vercel (frontend) · Docker |

## Repository layout
```
backend/    FastAPI API, rules engine, TISS parser, reports, tests
frontend/   React (Vite) single-page app
```

## Running locally
```bash
# Backend
cd backend
cp .env.example .env          # fill in your own values
docker compose up -d          # PostgreSQL + Redis
pip install -r requirements.txt
python start.py

# Frontend
cd frontend
npm install
VITE_API_URL=http://localhost:8000 npm run dev
```

No credentials are included in this repository. Use `.env.example` as a template and never commit `.env` files.

## Author
John Serafim · Data Engineer · [LinkedIn](https://www.linkedin.com/in/johnserafim)
