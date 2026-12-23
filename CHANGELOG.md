# CHANGELOG

All notable changes to the **GoldSense AI** platform are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased] - PR C: one-page live rates

### Added
- **The website on Cloudflare** (Cloudflare Worker `vmd-bullion`), without the Python backend. A timer keeps one copy of the rates, news and estimate after each collection, so visits never reach the database. The estimate gives the same results as `next_rate_model.py` on the same data.
- **Days without a rate**: the page says whether it is Sunday, still early, or a day with no new rate such as a holiday, and says when the markets are closed instead of calling old prices live.
- **Offline screen**: when a device has no internet, no rate is shown at all, both when the site is opened and when the connection is lost while the page is open. The rates come back by themselves.
- **Days without a rate**: the page says "Due to a holiday, this is yesterday's rate" or "The market is closed on Sundays, so this is Saturday's rate". It is only called a holiday when the rate was looked for that morning; a failed check says so instead.
- **Price sanity check**: a live price more than 12% (silver 20%) from the last saved one is not shown.
- `security.txt`, request limits on wrong addresses too, and Dependabot pull requests for package updates.
- **README and brand artwork** in `docs/branding/`.
- **"Page not found" and error pages** in the brand, which check the visitor's internet and say whether that is the trouble.
- Security: Next.js 16.5.3 (16.3.5 had known holes, one critical), a content security policy, HTTPS only, request limits counted by Cloudflare, and only GET and HEAD on pages.

### Changed
- The estimate is now in plain words: the guess, why, how close it was on past days, and how far to trust it.
- **Share picture and button**: a shared link shows a card with the 22K rate at that moment, drawn on the server from the current rate, and "Share today's rate" in the footer opens the phone's share menu or copies the text. The old WhatsApp buttons are gone.
- Prices are never filled in with a guess: the older XGBoost route now answers with an error if a price is missing, and the GST percent is worked out from the published rates.
- **One private API for the website** (`/api/site`, `/api/site/live`): the page is built on the server with everything in it, and the browser talks only to the website. Replies carry no supplier names, source links or internal ids. One shared copy serves all visitors, so more visitors don't mean more backend or database reads.
- **Protection against copying**: the API needs a signed 12-hour pass that the page hands out, and a request from the site's own page; requests are limited per visitor and per address. AI bots and scraping tools are refused by name, robots.txt tells them so, and a hidden link blocks whatever ignores it. This raises the effort; it cannot make a public page impossible to copy.
- **Visit counting** with Cloudflare Web Analytics, which sets no cookies. Off until `CF_ANALYTICS_TOKEN` is set.
- **Footer** with the giant logo, whose bar drops in when it comes into view.
- **Phone**: the gold bar hangs from the top of the screen and holds today's rate, a menu along the bottom, a home-screen app icon, and the five cities' bar prices in one row while they are the same.
- **Animated logo** as the opening (once per visit) and as the loader while the server is still fetching.
- `/api/bullion/live-rates`: the moving prices from memory, without a database read.
- **New brand and page design**: the VMD Bullion logo, maroon and turmeric gold, and a "How much gold?" calculator on a gold bar that echoes the logo. The last seven rates as a line, and each live price placed between its low and high of the day.
- A "Yesterday" column in the weight table, so the change can be checked by eye.
- **Today's 22K rate, first on the page**: worked out for 1, 8 (one sovereign) and 10 grams, with silver for 1 gram and 1 kg, before and with 3% GST, and the change since the day before. Before the day's rate is out it says so instead of calling an old rate today's.
- `/api/bullion/daily-rates`: MJDTA's last 22K gold and silver rate of each day. `previous_price` on the latest rates is the last *different* price, so it showed silver 5 rupees down on a day it had not moved.
- **Day by day** beside the estimate: the last seven days' rate, change, the estimate made from what was known 30 minutes before, and that day's news count. `/api/predictions/next-rate` returns these as `days`, and `world_change_pct`.
- **One-page live rates website**: buying, selling and today's high and low in one board, with the MJDTA rate, London fixes and world clocks beside it. A price flashes green or red when it changes.
- **Live prices for every row** while the backend runs: world market, contract and 1 kg bar prices are now kept in memory from the live file it already read every 5 seconds for the city prices, and sent to open pages as `live_rates` events. Nothing extra is requested from KJPL or written to the database.
- GRT Jewellers' rates beside the board, shown once some are stored.
- **GRT Jewellers rates** (`scripts/collect_grt_rates.py`): seven rates read from one page request per run, stored under GRT's own product ids. Off unless `GRT_ENABLED=true`. GRT's website terms (e) prohibit automated collection without permission; on 2026-12-22 the project owner said he had asked GRT. Keep its written reply on file.
- **Next 22K rate estimate** (experimental, `/api/predictions/next-rate`): one-input ridge regression on the gap between the MJDTA rate and the world gold price, refitted on each request, shown with its walk-forward record. Separate from `EXPERIMENT_PROTOCOL_V1` and its ledger.
- `age_display` on `/api/bullion/provider-rates` and `/api/bullion/provider-comparison` quotes.

- **News panel**: headlines from the last 24 hours that could move gold, split into up and down. `/api/news/live-signal` now also returns `last_collected_at`.
- **News test in the next-rate estimate**: the same model with and without news on the same rates. The estimate uses news only after 30 or more tests in which the average gain is more than twice its standard error.
- The news collector is on again (it was switched off by hand after 2026-11-12). The Cloudflare timer starts it at 9:15 am, 2:45 pm and 8:45 pm IST.

### Changed
- News direction now comes from what a headline states, not what it asks, and "lift yields", "high yields" and "rate fears" count as pushing gold down. This changes 64 of 3,937 archived headlines.
- The website no longer passes `/api/*` and `/health` through to the backend, which had left the portfolio, alerts and database status readable by anyone who could open the site.
- GRT's rates no longer build up a history: only the current and previous price of each are stored. (The history table is append-only, so unneeded rows could never be deleted.)
- The timer collects rates at 9:45, 10:15 and 10:45 am, then every half hour from 3:15 to 6:45 pm IST, because the rate can change in the afternoon, whatever the earlier runs did. On 2026-12-23 MJDTA published at 10:09, after the 9:45 run, and the 10:15 backup skipped because that run had succeeded.
- The estimate uses the live world price when the server is reading KJPL's feed.
- A news source that stops answering is skipped for 10 minutes instead of being retried for all 11 topics, which made some runs take 10 minutes.

- A price trend was tested as a second input to the estimate and left out: nine versions all missed by 3 to 7 rupees more.

### Removed
- All ten tabs and the dark terminal theme. Overview, India bullion, rate sources and global markets repeated the board. News had collected once, and the vault and alerts were empty. The MJDTA shadow forecast, history, data monitor and settings screens went too. Their APIs, stored data and scheduled jobs are unchanged.

### Fixed
- After one failed load, the estimate waited 5 minutes and the news 10 before trying again. Every panel now tries again after 5 seconds, so a page opened while the server is starting fills in by itself.
- A development warning caused by browser extensions such as Grammarly adding attributes to `<body>`.
- KJPL's gold and silver contracts stopped being collected on 2026-11-28, when KJPL renamed them to GOLDFEB and SILVERMAR. Any contract month is now accepted, and the one expiring soonest is kept.
- Live updates never reached the browser: the website's proxy compressed the event stream and held it back. Pages only had the 5-second refresh.
- The event stream rebuilt the whole dashboard from the database every 5 seconds for each open page. It now does so only when saved rates change.
- MJDTA silver, the 1 kg gold bar, 1 kg silver, KJPL spot, USD/INR and contract prices were labelled as gold with unknown purity in the provider API.
- Every provider quote was reported as `FRESH` whatever its age. Freshness now uses the same rules as the main dashboard.
- Re-reading stored rates no longer counts as a new collection in provider health.
- Sources with no publication time are never shown as live.
- Retired product ids are left out of provider quotes.

---

## [2.3.0-develop] - 2026-10-29

### Added
- **Freshness-First GitHub Actions News Collector**:
  - Upgraded `scripts/collect_news_csv.py` and `backend/app/services/sentiment/news_client.py` with dual-target persistence architecture:
    - `data/news/live_news.csv`: strictly unexpired, fresh articles within active recency window (< 72h max retention, default 24h collection lookback). Automatically prunes stale articles on every run, rejects future-dated ($> 15\text{m}$) and unparseable timestamps, and deduplicates syndicated wire stories into semantic clusters with `syndicated_copies_count`.
    - `data/news/news_articles.csv`: permanent, append-only historical research archive preserving every unique collected article (2,860+ records) for zero-lookahead backtesting and training.
  - Added GDELT rate-limit circuit breaker (`_gdelt_throttled_until` cooldown) with instant fallback to Google News RSS feeds.
  - Added `GET /api/news/archive` endpoint for paginated access to the historical research archive while `GET /api/news/latest` serves the live fresh dataset.
- **Collector Freshness Unit Test Suite**:
  - `backend/tests/test_news_collector_freshness.py`: 8 comprehensive tests validating stale vs. fresh timestamp rejection, future timestamp rejection, invalid timestamp handling, timezone UTC normalization, syndicated headline clustering, live dataset isolation from research archive, low fresh corpus guard (`INSUFFICIENT_FRESH_RELEVANT_NEWS`), and workflow schedule ordering.
  - Expanded test suite to **88 passing tests (100% pass rate)**.

### Fixed
- **Workflow Schedule Ordering & GitHub Actions Schema**:
  - Fixed schedule ordering in `.github/workflows/pipeline-update.yml` from `38 14 * * *` (14:38 UTC = 08:08 PM IST) to `38 15 * * *` (15:38 UTC = 09:08 PM IST), ensuring the daily pipeline update runs strictly after the 15:00 UTC (08:30 PM IST) news collection batch has completed and committed.
  - Removed unsupported `timezone: 'Asia/Kolkata'` field under `schedule.cron` in `.github/workflows/market-collector.yml` (GitHub Actions cron is evaluated strictly in UTC).
  - Hardened `.github/workflows/news-collector.yml` and `.github/workflows/market-collector.yml` with bounded git push retries (`MAX_RETRIES=4` with `git pull --rebase origin develop`).

---

## [2.2.0-develop] - 2026-10-29

### Added
- **Freshness-First Live News Signal & Commodity Impact Engine**:
  - `backend/app/services/sentiment/gold_impact.py`: Evaluates domain-specific bullion directional impact (`BULLISH`, `BEARISH`, `MIXED`, `UNCERTAIN`), attributing macroeconomic events across Fed monetary policy, US Dollar FX, safe-haven geopolitics, physical retail demand, central bank reserves, and momentum.
  - Formulates exponential recency decay $w = e^{-\Delta t / 12}$ (half-life of 12 hours) and semantic token stem clustering (`extract_cluster_key`) to deduplicate syndicated wire reprints (e.g. Reuters/PTI duplicates).
  - Grounded explanatory evidence rationale for every scored story.
- **Real-Time Live Signal Aggregator & Endpoints**:
  - `backend/app/services/sentiment/live_signal.py`: Aggregates fresh articles strictly within a configurable recency window (default: 24h, support for 48h/72h).
  - Compares news directional consensus against live intraday market movements (`market_vs_news_alignment`: `AGREES_BULLISH`, `AGREES_BEARISH`, `DIVERGES`, `NEUTRAL`).
  - Transparent safety guard returning `INSUFFICIENT_FRESH_RELEVANT_NEWS` if fewer than 2 distinct fresh story clusters exist.
  - Endpoint `GET /api/news/live-signal?window_hours=24` returning structured consensus metrics, macro driver distributions, and representative articles.
  - Endpoint `GET /api/news/latest?window_hours=24&limit=30` enriched with bullion impact badges, macro drivers, confidence, and evidence rationale.
- **Decoupled Architecture in ML Predictor & Frontend**:
  - Updated `backend/app/services/prediction/predictor.py` to expose the fresh news intelligence signal cleanly decoupled alongside the market macro snapshot, preventing noisy sentiment embeddings from corrupting the low-sample quantitative price regression.
  - Upgraded Next.js 16 frontend terminal (`frontend/app/page.tsx`):
    - Added recency window toggle (`24h (Live)`, `48h`, `72h`).
    - Added Live Macro Consensus banner displaying net bullion direction, confidence, market alignment, and macro driver counts.
    - Upgraded News Feed with bullion directional impact badges (`BULLISH FOR GOLD`, `BEARISH FOR GOLD`, `MIXED`), driver tags, confidence ratings, and evidence rationale.
    - Added Live News Intelligence card to AI Predictions tab.
- **Walk-Forward Fresh News Evaluation**:
  - `backend/ml/training/fresh_news_walk_forward.py`: Zero-lookahead 21-fold backtest comparing Naive Persistence vs. Market-Only vs. Fresh News-Only vs. Market + Fresh News.
  - Confirmed bullion directional impact rules improve news-only directional accuracy from 33.3% to 38.1%, while market features dominate short-horizon pricing (61.9% directional accuracy, ₹74.29 RMSE).
- **Test Suite Expansion**:
  - Added `backend/tests/test_gold_impact_and_live_signal.py` testing directional commodity logic, syndicated clustering, recency window enforcement, API endpoints, and insufficient fresh news guards.
  - Expanded backend test suite to **80 passing tests (100% pass rate)**.

---

## [2.1.0-develop] - 2026-10-29

### Added
- **News Predictive Signal Research Deliverable**:
  - Comprehensive empirical audit in `docs/ml/NEWS_PREDICTIVE_SIGNAL_RESEARCH.md` investigating 2,815 articles across 21 out-of-sample walk-forward folds.
  - Comparative benchmarks: Naive Persistence (MAE: ₹61.90/g), Market-Only (MAE: ₹63.96/g, Directional Acc: 52.4%), News-Only (MAE: ₹69.26/g, Directional Acc: 33.3%), and Market + News (MAE: ₹65.59/g, Directional Acc: 47.6%).
  - Detailed domain analysis identifying the FinBERT commodity polarity mismatch (e.g. strong dollar evaluated as positive financial language but bearish for bullion).
  - Machine-readable evaluation export in `backend/ml/data/processed/news_signal_experiment.json`.
- **Daily Automated Pipeline & Evaluation Workflow**:
  - Dedicated GitHub Actions workflow `.github/workflows/pipeline-update.yml` running daily at `38 14 * * *` UTC (8:08 PM IST) after morning and evening market publication windows.
  - Executes `update_pipeline.py`, cleans events, builds market features, scores news via FinBERT, rebuilds training matrix, and benchmarks walk-forward baseline metrics.
  - Bounded retry push strategy with rebase to prevent non-fast-forward failures against concurrent collector commits.
- **Pipeline Output Integrity Validator**:
  - Automated integrity check `scripts/validate_pipeline_outputs.py` asserting non-empty datasets, monotonic timestamps, expected feature columns, and zero-lookahead invariants across all 5 generated artifacts.
  - Unit test suite `backend/tests/test_pipeline_validation.py` expanding test coverage to **69 passing tests (100% pass rate)**.

### Fixed
- **Market Data Collector Concurrency**:
  - Added `git pull --rebase origin develop` and explicit `git push origin develop` to `.github/workflows/market-collector.yml`, eliminating push rejection when running in parallel with news ingestion.
- **Dynamic Sample-Count Test Assertion**:
  - Replaced hardcoded sample count in `tests/test_api_endpoints.py` with dynamic range assertion, allowing seamless accumulation of genuine daily events.

---

## [2.0.0-develop] - 2026-10-27

### Added
- **Personal Bullion Portfolio Tracker**:
  - SQLAlchemy model `PortfolioHolding` with metal type, gross weight, fine weight, purity, acquisition cost, and tenant `user_id`.
  - Comprehensive `PortfolioService` with gram/kilogram conversion, 999.9/995/916/750 purity math, and real-time market mark-to-market valuation.
  - REST endpoints at `/api/portfolio` supporting full CRUD (Add, Edit, List, Delete) and historical valuation trajectory (`/history`).
  - Safe handling of unknown or inherited acquisition costs without distorting unrealized PnL.
  - Interactive portfolio dashboard in frontend terminal with Edit modal, asset breakdown cards, and historical trajectory table.
- **Server-Side Authorization & Tenancy**:
  - `app.core.auth.get_current_user` enforcing Bearer token and X-API-Key verification when `AUTH_ENABLED=true`.
  - Prevents caller-supplied user ID bypass and protects multi-tenant isolation.
- **Automated Pipeline & Walk-Forward Evaluation**:
  - End-to-end pipeline runner `update_pipeline.py` executing cleaning, market feature building, news sync, dataset rebuild, and evaluation in sequence.
  - Walk-forward baseline evaluation script `walk_forward_evaluation.py` establishing persistence benchmarks (MAE: ₹68.28/g, RMSE: ₹89.05/g).
  - Trading session status monitor (`get_market_trading_status()`) identifying open, after-hours, and weekend-closed states.
- **Frontend Dashboard Terminal**:
  - Enhanced to institutional 8-tab terminal (Overview, Markets, My Bullion, Predictions, News Feed, Research & History, Alerts, Settings).
  - Next.js 16 (Turbopack) build verified with zero errors.
- **Test Suite Expansion**:
  - Expanded backend test suite from 59 to **66 passing pytest tests (100% pass rate)**.
- **Unified Market Data Service**:
  - `DataService` in `backend/app/services/data_service.py` with CSV fallback, metric conversions (Troy oz to grams, USD/INR conversion), and domestic premium calculations.
  - Debounced manual rate refresh API (`/api/v1/market/refresh`) with a 60-second cooldown window and honest data freshness badges (`FRESH`, `DELAYED`, `STALE`).
- **Financial News Intelligence & Sync Pipeline**:
  - Sync utility `backend/ml/training/sync_news_analysis.py` processing all 2,735 raw news articles with FinBERT sentiment scoring.
  - REST endpoint `/api/v1/news` with sentiment filtering, gold-relevance badges, and source links.
  - News intelligence tab in frontend terminal displaying real-time financial desk feeds.
- **Alert & Threshold Monitoring**:
  - `AlertRule` model and `AlertService` for tracking target price crosses and domestic premium threshold breaches.
  - REST endpoints at `/api/v1/alerts`.
- **Comprehensive Documentation Suite**:
  - Complete documentation tree in `docs/` covering Product, Architecture, Data, News, ML, Portfolio, Development, and Operations.
  - Exhaustive `README.md`, `AGENTS.md`, `CHANGELOG.md`, and `CONTRIBUTING.md`.

### Changed
- **Database Connection Layer**:
  - Updated `backend/app/db/session.py` to gracefully fall back to SQLite (`data/goldsense.db`) when external PostgreSQL instances are offline.
- **Machine Learning Alignment & Target Repair**:
  - Fixed target column in `train_model.py` to `next_event_gold`.
  - Aligned feature schema to viable daily returns (`return_1d`, `gold_global_inr_per_gram`, `silver_global_inr_per_kg`, `sentiment_score_mean`), dropping unpopulated intraday 15m/1h returns caused by 4.5h collector gaps.
  - Retained 32 fully populated observation rows out of 34 total events.
  - Updated prediction API to provide transparent `EXPERIMENTAL_DATA_COLLECTION` status when dataset size is under 50 events.
- **Frontend Dashboard Terminal**:
  - Complete rewrite of `frontend/app/page.tsx` into an institutional-grade 5-tab financial terminal with responsive Next.js 16 App Router architecture.

### Fixed
- Fixed PostgreSQL connection refusal crash during local test execution by adding SQLite fallback.
- Fixed `KeyError: 'target_gold'` in `train_model.py`.
- Fixed 10 mismatched feature column names in `train_model.py`.
- Fixed 100% row drop in ML pipeline by pruning uncollected 15m/1h returns.
- Fixed hardcoded `assert len(df) == 10` in `test_dataset_alignment.py`, replacing with dynamic invariant `assert len(df) == len(kjpl_df) - 1`.
- Fixed analyzed news cache stall where only 84 of 2,735 articles were processed.

---

## [1.1.0] - 2026-10-20
- Automated GitHub Actions scrapers for KJPL rates, Yahoo Finance market rates, and financial news RSS.
- Initial FinBERT sentiment analysis implementation.
- Basic Next.js dashboard prototype.

---

## [1.0.0] - 2026-10-10
- Initial prototype and exploratory scripts for gold rate tracking.
