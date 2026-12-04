# Production Deployment Guide

Foresight separates its Next.js frontend (**Vercel**), FastAPI + ML backend (**Render or Railway**), and database/auth/storage (**Supabase**) so the deployed application runs completely independently of any developer machine.

---

## 1. Supabase Project Setup

1. Create a project at [supabase.com](https://supabase.com).
2. In **Project Settings -> API**, note:
   - **Project URL** (`SUPABASE_URL` / `NEXT_PUBLIC_SUPABASE_URL`)
   - **anon public key** (`NEXT_PUBLIC_SUPABASE_ANON_KEY`)
   - **service_role secret key** (`SUPABASE_SERVICE_ROLE_KEY` — backend only, **never** add to Vercel)
   - Optional **JWT Secret** (`SUPABASE_JWT_SECRET` — only needed if your project signs user JWTs with HS256; projects using ES256/RS256 verify automatically via JWKS from `SUPABASE_URL`).

---

## 2. Database Migrations & Storage Bucket

Open the **Supabase SQL Editor** and execute all six migrations in exact order:

1. `supabase/migrations/20261201100000_users_and_businesses.sql` — `public.users`, `public.businesses`, `handle_new_user()` trigger, and RLS policies.
2. `supabase/migrations/20261202000000_storage_and_uploaded_files.sql` — Private `financial-uploads` bucket (20 MB cap, CSV/XLS/XLSX/PDF), Storage RLS policies (`storage.foldername(name)[1] = auth.uid()::text`), and `public.uploaded_files`.
3. `supabase/migrations/20261203000000_processing_jobs_and_financial_ledger.sql` — `public.processing_jobs`, `public.financial_transactions`, `public.monthly_financial_summaries`, and RLS.
4. `supabase/migrations/20261204000000_forecasts.sql` — `public.forecasts` and RLS.
5. `supabase/migrations/20261205000000_risks_recommendations_and_scenarios.sql` — `public.risk_alerts`, `public.recommendations`, `public.scenario_runs`, and RLS.
6. `supabase/migrations/20261206000000_conformal_forecast_metrics.sql` — adds `test_metrics` and `conformal_diagnostics` jsonb columns to `public.forecasts`.

Verify in **Database -> Tables** that **Row Level Security** is enabled on all tables, and in **Storage -> Buckets** that `financial-uploads` is **Private** (`public = false`).

---

## 3. Google OAuth Configuration

1. In [Google Cloud Console](https://console.cloud.google.com/), create an **OAuth 2.0 Web Client**.
2. Add the Supabase callback as an **Authorized redirect URI**:
   - `https://<your-project-ref>.supabase.co/auth/v1/callback`
3. In **Supabase -> Authentication -> Providers -> Google**, enable Google and paste your Client ID and Client Secret.
4. In **Supabase -> Authentication -> URL Configuration**:
   - Set **Site URL** to your production frontend origin (e.g. `https://foresight.yourdomain.com` or `https://your-app.vercel.app`).
   - Add `https://your-app.vercel.app/auth/callback` (and any custom domain `/auth/callback`) to **Redirect URLs**.

---

## 4. Gemini API Configuration

1. Generate an API key in [Google AI Studio](https://aistudio.google.com/).
2. Add `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-2.5-flash` **only** to the backend service environment (Render/Railway).
3. Never set `GEMINI_API_KEY` as a `NEXT_PUBLIC_` variable or inside `apps/web`.
4. If `GEMINI_API_KEY` is omitted, Foresight still runs all financial calculations, forecasts, risk alerts, and recommendations using its grounded deterministic fallback.

---

## 5. Backend Deployment on Render or Railway

1. Create a new **Web Service** connected to this repository.
2. Configure Docker build:
   - **Dockerfile path**: `services/api/Dockerfile`
   - **Docker build context**: `services/api`
   - The container installs `tesseract-ocr` (for scanned PDF OCR fallback) and `libgomp1` (for XGBoost) and binds to `0.0.0.0:${PORT:-8000}`.
3. Set the platform **Health Check Path** to `/health`.
4. Configure backend environment variables:
   - `APP_ENV=production`
   - `LOG_LEVEL=INFO`
   - `CORS_ORIGINS=https://your-app.vercel.app` (comma-separated exact origins if you also have a custom domain, e.g. `https://your-app.vercel.app,https://foresight.yourdomain.com`. Never use `*`.)
   - `SUPABASE_URL=https://<your-project-ref>.supabase.co`
   - `SUPABASE_SERVICE_ROLE_KEY=<your-service-role-key>`
   - `SUPABASE_JWT_SECRET=<optional-if-hs256>`
   - `GEMINI_API_KEY=<your-gemini-api-key>`
   - `GEMINI_MODEL=gemini-2.5-flash`
   - `MAX_UPLOAD_BYTES=20971520`
5. Deploy and verify `GET https://<your-api-domain>/health` returns `{"status":"ok","service":"foresight-api",...}`.

---

## 6. Frontend Deployment on Vercel

1. Import the repository in Vercel and set **Root Directory** to `apps/web` (Framework Preset: **Next.js**).
2. Configure public environment variables only:
   - `NEXT_PUBLIC_SUPABASE_URL=https://<your-project-ref>.supabase.co`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY=<your-anon-key>`
   - `NEXT_PUBLIC_API_URL=https://<your-api-domain>` (no trailing slash)
3. Deploy.

---

## 7. Custom Domain & Production CORS Setup

1. Attach your custom domain in Vercel (`https://foresight.yourdomain.com`) and optionally a subdomain for the API (`https://api.foresight.yourdomain.com`).
2. Update `CORS_ORIGINS` on Render/Railway to match the exact frontend HTTPS origin(s) and redeploy the API.
3. Update Supabase **Site URL** and **Redirect URLs** to include `https://foresight.yourdomain.com/auth/callback`.

---

## 8. End-to-End Verification Checklist (Deployed Production)

1. Open `https://<frontend-domain>` and confirm the landing page renders cleanly without sample business figures.
2. Open `https://<api-domain>/health` and confirm HTTP 200 `{"status":"ok",...}`.
3. Click **Get started** -> sign in with Google -> land on `/workspace` and refresh the browser (session persists).
4. Create a business profile (name, industry, location, currency, size, reporting frequency).
5. Navigate to **Upload data** and upload an `.xlsx`, `.csv`, or `.pdf` file -> verify preview rows, data-quality report, and column mapping -> click **Confirm data** -> click **Process into financial ledger**.
6. Open **Overview** and confirm inflows, outflows, net cash flow, category breakdowns, and monthly ledger match the uploaded records.
7. Open **Forecast** -> click **Run 30 / 60 / 90-day forecast** -> verify chronological backtest comparison table, uncertainty bounds, and SHAP explanations (when eligible).
8. Open **Risks & advice** -> click **Analyze risks & advice** -> verify risk alerts include `rule_logic` + evidence and recommendations cite real business figures.
9. Open **Simulator** -> adjust revenue/expense/payment-delay assumptions -> click **Recalculate scenario** and save -> refresh browser and verify saved scenario persists.
10. Sign in with a second Google account and confirm complete workspace isolation (no access to the first account's businesses, files, forecasts, or alerts).
