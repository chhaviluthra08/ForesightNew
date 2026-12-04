# Foresight

**Know what's coming. Stay ahead of it.**

Foresight is an AI/ML-powered financial intelligence and cash-flow forecasting platform for small and medium-sized businesses. It ingests flexible Excel, CSV, and PDF financial records, validates and reconstructs historical cash flows, evaluates multiple time-series forecasting models via chronological backtesting, flags documented financial risks, generates evidence-backed recommendations (with optional server-side Gemini narrative explanations), and supports assumption-driven scenario simulations.

---

## Architecture

- **Frontend (`apps/web`)**: Next.js 16 (App Router, TypeScript), Tailwind CSS v4, Framer Motion, Recharts. Deployed on Vercel.
- **Backend (`services/api`)**: Python 3.12+, FastAPI, Pydantic, Pandas, NumPy, Statsmodels, Scikit-learn, XGBoost, SHAP, pdfplumber, Tesseract OCR fallback. Deployed via Docker on Render or Railway.
- **Auth, Database & Storage (`supabase/migrations`)**: Supabase Google OAuth, PostgreSQL with Row Level Security (`auth.uid()` + business ownership), and private `financial-uploads` Storage bucket accessed via signed URLs.
- **AI Narrative Layer**: Google Gemini API (`GEMINI_MODEL`, server-side only) strictly grounded in calculated JSON results, with automatic deterministic fallback if unconfigured.

```text
ForesightNew/
├── .env.example
├── DEPLOYMENT.md
├── README.md
├── apps/
│   └── web/                                      # Next.js frontend
│       ├── .env.example
│       └── src/
│           ├── app/
│           │   ├── (marketing)/                  # Landing page + /login
│           │   ├── auth/callback/                # Supabase OAuth code exchange
│           │   └── (workspace)/workspace/        # Multi-business workspace & [businessId] views
│           ├── components/                       # Design system, charts, upload studio, intelligence views
│           └── lib/                              # Auth, validation, API clients, Supabase SSR/browser
├── services/
│   └── api/                                      # FastAPI backend & ML engine
│       ├── .env.example
│       ├── Dockerfile
│       ├── requirements.txt
│       ├── app/
│       │   ├── api/v1/                           # REST endpoints (businesses, uploads, processing, forecasts, intelligence, scenarios)
│       │   ├── core/                             # Config, JSON logging, JWT verification, Supabase PostgREST/Storage client
│       │   ├── schemas/                          # Pydantic request/response contracts
│       │   ├── services/
│       │   │   ├── ingestion/                    # Excel/CSV/PDF parsers, column mapper, data-quality validator
│       │   │   ├── processing/                   # Categorizer, normalizer, cash-flow aggregator
│       │   │   ├── forecasting/                  # Eligibility, MA, Holt-Winters, SARIMAX, XGBoost+SHAP, backtester, scenario engine
│       │   │   ├── risk/                         # Documented deterministic risk rules
│       │   │   └── recommendations/              # Evidence-backed advice & Gemini explainer
│       │   └── ml_lab/                           # Synthetic SME scenario generator, public dataset docs & benchmark suite
│       └── tests/                                # Pytest unit & endpoint isolation suite
└── supabase/
    └── migrations/                               # Ordered SQL migrations + RLS + Storage policies
```

---

## Local Setup

Requirements: **Node.js 22+**, **Python 3.12+**, and a **Supabase** project.

### 1. Apply Supabase Migrations

Run the SQL files in `supabase/migrations/` in exact chronological order inside the Supabase SQL Editor:

1. `20261201100000_users_and_businesses.sql`
2. `20261202000000_storage_and_uploaded_files.sql`
3. `20261203000000_processing_jobs_and_financial_ledger.sql`
4. `20261204000000_forecasts.sql`
5. `20261205000000_risks_recommendations_and_scenarios.sql`
6. `20261206000000_conformal_forecast_metrics.sql`

Configure Google OAuth in Supabase (`Authentication -> Providers -> Google`) and add `http://localhost:3000/auth/callback` to the redirect URL allow-list.

### 2. Start the FastAPI Backend (`services/api`)

```bash
cp services/api/.env.example services/api/.env
cd services/api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and optionally `SUPABASE_JWT_SECRET` (for HS256 projects; asymmetric JWKS is verified automatically via `SUPABASE_URL`) and `GEMINI_API_KEY` in `services/api/.env`.

- Health check: `http://localhost:8000/health`
- Interactive OpenAPI docs: `http://localhost:8000/docs`

### 3. Start the Next.js Frontend (`apps/web`)

```bash
cp apps/web/.env.example apps/web/.env.local
cd apps/web
npm install
npm run dev
```

Set `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, and `NEXT_PUBLIC_API_URL=http://localhost:8000` in `apps/web/.env.local`. Never place `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, or `GEMINI_API_KEY` in `apps/web`.

---

## Documented REST API Endpoints

All `/api/v1/*` routes require `Authorization: Bearer <supabase_access_token>` and enforce business ownership (`user_id == token.sub`).

| Group | Method & Path | Purpose |
| :--- | :--- | :--- |
| Health | `GET /health` | Service status, version, environment |
| Businesses | `GET /api/v1/businesses` | List authenticated user's businesses |
| | `POST /api/v1/businesses` | Create a business profile |
| | `GET / PATCH / DELETE /api/v1/businesses/{business_id}` | Read, update, or delete an owned business |
| Uploads | `GET / POST /api/v1/businesses/{business_id}/uploads` | List uploads or upload `.xlsx`, `.xls`, `.csv`, `.pdf` to Storage & extract preview |
| | `GET /api/v1/businesses/{business_id}/uploads/{file_id}?signed_url=true` | Fetch upload inspection state and signed original download URL |
| | `PATCH /api/v1/businesses/{business_id}/uploads/{file_id}/mapping` | Update selected sheet and manual column mappings |
| | `POST /api/v1/businesses/{business_id}/uploads/{file_id}/confirm` | Confirm extracted preview for processing |
| | `DELETE /api/v1/businesses/{business_id}/uploads/{file_id}` | Remove file from Storage and Postgres (rebuilds summaries if processed) |
| Processing | `POST /api/v1/businesses/{business_id}/uploads/{file_id}/process` | Queue background normalization & cash-flow aggregation (`202 Accepted`) |
| | `GET /api/v1/businesses/{business_id}/jobs` & `/jobs/{job_id}` | Poll job status, attempt count, and result summary |
| | `GET /api/v1/businesses/{business_id}/financials` | Aggregated inflows, outflows, net cash flow, balance, categories, and gaps |
| Forecasting | `POST /api/v1/businesses/{business_id}/forecasts?horizon_days=90` | Run chronological backtesting, select best model, and store 30/60/90d projections |
| | `GET /api/v1/businesses/{business_id}/forecasts/latest` & `/forecasts` | Retrieve latest or historical forecast runs |
| Intelligence | `POST /api/v1/businesses/{business_id}/intelligence/analyze` | Evaluate risk rules, generate recommendations, and invoke Gemini explainer |
| | `GET /api/v1/businesses/{business_id}/intelligence` | Fetch saved risk alerts, recommendations, and narrative |
| Scenarios | `POST /api/v1/businesses/{business_id}/scenarios/simulate` | Recalculate projections from modified revenue, expense, and payment-delay assumptions |
| | `GET /api/v1/businesses/{business_id}/scenarios` | List saved scenario runs |

---

## ML Benchmarks & Verification Tests

### Run ML Evaluation Suite (Seeded Synthetic SME Scenarios)

```bash
cd services/api
.venv/bin/python -m app.ml_lab.run_experiments
```

Outputs reproducible out-of-sample expanding-window evaluation metrics (`MAE`, `RMSE`, `WAPE`, `Forecast Bias`) to `services/api/app/ml_lab/reports/benchmark_results.json` and `benchmark_report.md`. See `services/api/app/ml_lab/public_datasets.md` for documented external datasets and synthetic vs. real-world boundaries.

### Run Automated Tests

```bash
# Backend (26 unit & API isolation tests)
cd services/api && .venv/bin/pytest -v

# Frontend (unit tests, TypeScript check, ESLint, production build)
cd apps/web && npm run test && npx tsc --noEmit && npm run lint && npm run build
```

For production deployment instructions on Vercel, Render/Railway, and Supabase, see [DEPLOYMENT.md](DEPLOYMENT.md).
