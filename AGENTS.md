# AGENTS.md — Agent & Developer Engineering Guidelines

This document establishes the binding engineering principles, operational invariants, and architectural standards for AI agents and human developers contributing to **VMD Bullion** (formerly GoldSense AI).

---

## 1. Prime Directives

1. **The Ultimate Aim: Institutional Bullion Intelligence**
   - VMD Bullion is an institutional, Bloomberg-inspired Indian physical bullion intelligence terminal.
   - Core coverage: physical cash gold and silver across the 5 primary Indian hubs (Chennai, Bengaluru, Mumbai, Coimbatore, Hyderabad), 1KG 99.99 Pure Gold Bar, and MJDTA benchmarks.
   - All rate extraction, city comparisons, and terminal displays must serve physical bullion clarity.

2. **Absolute Data Integrity & KJPL-Exclusive Upstream Policy**
   - **KJPL is the exclusive bullion and FX upstream data source** (MJDTA benchmarks, LBMA USD fixes, Type 1 `SPOT-GOLD`/`SPOT-SILVER`/`SPOT-INR`, Type 2 Indian contracts, and Type 3 5-city/1KG physical rates). Never introduce `yfinance`, Yahoo Finance, external XAUUSD/MCX APIs, or competitor scrapers.
   - Never fabricate data, synthesize artificial live or historical prices, or simulate artificial tick volatility. If a KJPL value is unavailable, mark it `SOURCE_UNAVAILABLE` (`None`).
   - Quarantine corrupt or unverified observations (`QUARANTINED` status) instead of overwriting history or mixing units/purities.
   - When upstream rates are unchanged or markets are closed, reflect `is_changed: false` faithfully.

3. **Zero Lookahead Bias & Point-in-Time Discipline**
   - All machine learning features generated at time $t$ for predicting price at $t + \Delta$ must use strictly information available on or before $t$.
   - Any news sentiment aggregation must enforce an explicit cutoff: $\text{article\_published\_at} \le t$. Articles published after market close or event timestamp must never leak into that day's feature vector.
   - Shifted targets (`next_event_gold`) must be computed by strictly shifting backwards in time relative to feature rows.

4. **No Commercial Selling Workflows**
   - VMD Bullion is a **personal bullion tracking and market intelligence platform**, not an e-commerce or retail jeweler management software.
   - **Forbidden features**: Point-of-Sale (POS), shopping carts, checkout, merchant payments, customer management (CRM), supplier accounts, sales invoicing, GST commercial billing, stock dispatch, or shipping tracking.
   - Allowed features: Personal bullion holdings management (gold & silver, weight in grams/kg, purity, acquisition cost, market valuation, unrealized gain/loss).

5. **Multi-User Isolation & Personal Privacy**
   - All portfolio holdings, custom alert rules, and user-specific preferences must carry an explicit `user_id`.
   - APIs must enforce tenancy/user isolation via authenticated sessions or the `X-User-ID` header.
   - Market rate data, news sentiment, and machine learning models are shared system assets; personal portfolio records are strictly private.

6. **Non-Destructive Operations & Git Hygiene**
   - All active development must take place on the `develop` branch.
   - **Never run `git push --force`** or rewrite remote branch history.
   - Do not overwrite valid historical rate records in `data/kjpl/` or `data/market/`. Data collection must be strictly additive and append-only.

---

## 2. Technical Standards & Domain Invariants

### Precious Metals Conversion Math
Always adhere to standardized metallurgical and financial constants:
- **Troy Ounce to Grams**: $1 \text{ troy oz} \equiv 31.1034768 \text{ grams}$ (Do NOT use avoirdupois $28.3495 \text{ g}$).
- **Global Benchmark to INR per Gram**:
  $$\text{Global Rate (INR/g)} = \frac{\text{XAU/USD} \times \text{USD/INR}}{31.1034768}$$
- **Fine Weight Calculation**:
  $$\text{Fine Weight (g)} = \text{Gross Weight (g)} \times \left(\frac{\text{Purity}}{1000}\right)$$
  - 24 Karat / 999.9 Fine: Purity factor = $0.9999$
  - 24 Karat / 995 Bullion: Purity factor = $0.995$
  - 22 Karat / 916 Jewelry: Purity factor = $0.916$
  - 18 Karat / 750 Jewelry: Purity factor = $0.750$
- **Domestic Spot Valuation**:
  $$\text{Current Valuation} = \text{Gross Weight (g)} \times \text{Spot Rate (INR/g)} \times \left(\frac{\text{Purity}}{999}\right)$$
- **Domestic Disparity / Premium**:
  $$\text{Domestic Premium (\%)} = \frac{\text{KJPL Rate} - \text{KJPL Spot (INR/g)}}{\text{KJPL Spot (INR/g)}} \times 100$$
  *Calculated strictly from KJPL Spot Gold (`SPOT-GOLD`) × KJPL FX (`SPOT-INR`) ÷ 31.1034768. Reflects India's customs duties, local premiums, and logistics without hardcoded duty guesses.*

---

## 3. Architecture & Code Conventions

### Backend (FastAPI + SQLAlchemy)
- Resilient persistence: Use Neon PostgreSQL (`sslmode=require`, `postgresql+psycopg://`, `Numeric` decimal precision) in production and fail closed if `DATABASE_URL` is missing, SQLite, or unreachable when `ENVIRONMENT=production`. Allow SQLite fallback (`data/goldsense.db`) strictly for local development/tests.
- Single-writer collector separation: Pipeline A runs scheduled MJDTA collection via GitHub Actions directly to Neon (`DB_USE_NULLPOOL=true`), and Pipeline B runs continuously on Oracle Cloud Always Free via `scripts/kjpl_live_worker.py` (`systemd`). Do not embed APScheduler inside FastAPI.
- Layered service architecture: Keep business logic inside `backend/app/services/` (`data_service.py`, `portfolio_service.py`, `alert_service.py`), keeping API route handlers lean.
- Schemas & Validation: Always use Pydantic models for request bodies and response schemas.
- Error handling: Return structured JSON with HTTP error codes (400 for bad input, 404 for missing items, 429 for rate limit/debounce).

### Frontend (Next.js 16 + Tailwind CSS)
- App router in `frontend/app/`.
- One page with no tabs: today's 22K rate and a weight calculator (`Hero.tsx`), price by weight and the last seven rates, live prices, the next-rate estimate, then news. The first two are written for people who don't know the trade.
- The browser only ever calls the website's own API (`app/api/site`). `lib/server/snapshot.ts` reads the database and `lib/server/live-feed.ts` the live prices, and both rename every product id; never send a database row, a supplier's name or a source link to the browser, and never add a rewrite to the backend. The website does not use the Python backend. `lib/server/estimate.ts` is a copy of `next_rate_model.py`: change both together. `lib/server/gate.ts` guards the page and API (pass, same site, limits, bots); `proxy.ts` uses it on a computer and `worker/index.ts` on Cloudflare. Try trick addresses such as `/%61pi/site` after changing either.
- Headlines are untrusted text: sort them with fixed rules, show them as text, and never feed them to an AI that can act.
- Brand colours and fonts are theme names in `app/globals.css` (`maroon`, `gold`, `ivory`, `font-display`). Never put gold text on white or ivory: it is too pale to read. Logo files are in `frontend/public/brand/`.
- Clear freshness badges (`FRESH`, `DELAYED`, `STALE`) with timestamp annotations.
- Interactive modals for data entry (Add Holding modal) with client-side validation for positive weights and prices.

---

## 4. Testing Requirements

- Before committing any code, run the complete test suite:
  ```bash
  cd backend && pytest tests/ -v
  ```
- Any new service, route, or formula must have accompanying unit and integration tests.
- Invariants to assert in tests:
  - Correct conversion math for gold and silver.
  - User isolation (User A cannot access or delete User B's portfolio holdings).
  - Fine weight computation correctly handles both grams and kilograms.
  - Zero-lookahead alignment maintains target-feature invariant `len(dataset) == len(events) - 1`.
