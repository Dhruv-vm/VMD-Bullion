# Environment Variables Configuration

Copy `.env.example` (at repo root) to `.env` for local configuration.

| Variable | Default / Example | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | `postgresql://vmd_app_runtime:...@ep-host.neon.tech/neondb?sslmode=require` | Runtime Neon PostgreSQL URI using the restricted `vmd_app_runtime` role (auto-normalized to `postgresql+psycopg://` with `sslmode=require`). In `ENVIRONMENT=production`, startup **fails closed** if unset, SQLite, or unreachable. Local dev/tests fall back to SQLite `data/goldsense.db`. |
| `MIGRATION_DATABASE_URL` | `postgresql://vmd_migrator:...@ep-host.neon.tech/neondb?sslmode=require` | Dedicated DDL/migration owner URI (`vmd_migrator`) used exclusively by `alembic upgrade head` (`.github/workflows/db-migrate.yml`), kept strictly separate from runtime `DATABASE_URL`. |
| `READONLY_DATABASE_URL` | `postgresql://vmd_research_readonly:...@ep-host.neon.tech/neondb?sslmode=require` | Optional `SELECT`-only URI (`vmd_research_readonly`) for offline reporting and diagnostics. |
| `DB_USE_NULLPOOL` | `false` (`true` in GitHub Actions) | Use SQLAlchemy `NullPool` for short-lived CLI/Actions collector jobs instead of bounded API queue pool. |
| `ENVIRONMENT` | `development` | Deployment environment (`development`, `staging`, `production`). |
| `ALLOWED_ORIGINS` | `http://localhost:3000,https://vmd-bullion.vercel.app` | Comma-separated explicit CORS origins (wildcards with credentials prohibited). |
| `AUTH_ENABLED` | `false` | When `true`, requires `Authorization: Bearer <token>` or `X-API-Key` on portfolio & alerts APIs. |
| `ALLOW_TEST_USER_HEADER` | `false` | Must remain `false` in production; only tests/local debug may enable `X-User-ID` override when `AUTH_ENABLED=false`. |
| `VMD_API_KEY` / `GOLDSENSE_API_KEY` | `""` | API key / Bearer token secret when `AUTH_ENABLED=true`. |
| `ENABLE_CSV_MIRROR` | `true` (`false` in cloud collectors) | Controls optional local CSV mirroring during persistence. |
| `NEXT_PUBLIC_API_BASE_URL` | `https://api.<domain>` (Vercel) | Explicit backend API origin used by Next.js client requests & EventSource SSE. |
| `NEWS_LOOKBACK_HOURS` | `6` | Hours of backward window for RSS/GDELT news ingestion crons. |

## Website server (Next.js)

Read by the website's server only. None of these reach the browser. `NEXT_PUBLIC_API_BASE_URL` is no longer used: the browser calls the website. `BACKEND_API_URL` is no longer used either: the website works without the Python backend.

| Variable | Needed | What it does |
|---|---|---|
| `DATABASE_URL` | Yes | The Neon address. The website reads the database itself; the browser never does. On Cloudflare only the timer uses it. |
| `SITE_SECRET` | Yes, with more than one server | Long random text that signs visitors' passes. A new one is made at each start when unset. |
| `CLIENT_IP_HEADER` | Yes, behind a host or CDN | Header holding the visitor's address, such as `cf-connecting-ip`, for the request limits. |
| `SITE_URL` | No | The site's public address, such as `https://example.com`. Used for links to the share picture; without it, the address of the request is used. |
| `HIDE_FROM_SEARCH` | No | `yes` asks search engines not to list the site. Set in `frontend/wrangler.jsonc` while the site is being tried out; take it out at launch. |
| `LIVE_FEED_URL` | No | Another address for the live price file, for tests. |
| `CF_ANALYTICS_TOKEN` | No | Cloudflare Web Analytics token. Counts visits without cookies; off when unset. |
| `VMD_LAN_HOST` | No | Development only: this computer's Wi-Fi address, so a phone can open the site. |

## Hosting on Cloudflare

The website runs as the Worker `vmd-bullion` (`frontend/wrangler.jsonc`, `frontend/worker/index.ts`), built with vinext: `npm run build:cloudflare`. Cloudflare Pages can't run it, because the pages are built on the server.

- **Rates, history, news and the estimate**: a timer reads Neon 10 and 25 minutes after each collection and keeps one copy in Cloudflare KV (`RATES`). Visitors read that copy, so no visit reaches the database.
- **Live prices**: read from the supplier's live file when someone is looking, at most every 3 seconds for each running copy of the Worker.
- **Secrets**: `DATABASE_URL` and `SITE_SECRET`, set when publishing. Never put them in `wrangler.jsonc`.
- **Free plan**: 100,000 requests a day and 10 ms of computing for each. That is why the share picture is drawn by `lib/server/card.ts` and not `next/og`, and why an open page asks less often after 3 minutes. Past the daily limit the site stops until 5:30 am IST.
- **Days without a rate**: no list of holidays is kept. The page goes by whether a rate came: Sunday, still early, or none by 11:15 am (`whyNoRateToday` in `lib/rate-board.ts`).
