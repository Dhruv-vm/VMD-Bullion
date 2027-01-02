# CHANGELOG

All notable changes to the **GoldSense AI** platform are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [1.0.3]

- **A loading screen on slow internet.** On a phone or computer that has opened the site before, the logo and "Loading today's rates" show after 0.7 seconds, until the page is there.
- **No internet** says so at once, and a Wi-Fi without internet says so after 20 seconds. Both open the rates by themselves when the internet is back.
- **Our own error page.** When the site itself has a fault, or one connection asks for too many pages, people see a page with the logo that says so and tries again by itself. They saw a blank page or Cloudflare's before (`frontend/lib/server/trouble-page.ts`).
- "Page not found" is no longer kept when it could not be made.
- Logos and festival pictures are kept by the browser for a day.

## [1.0.2]

- **Rates are checked at midday too**, every 15 minutes from 11:15 am to 1:45 pm, and copied to the site two minutes later. On 2 January the association changed the rate at 11:51 am, and the site showed the old one until 1:32 pm, because nothing was checked between 11:00 and 2:00.
- **A ready page all day and night.** It was there only while rates were being collected, so around midday and at night each fresh server drew the page itself, which takes far more computing than the free plan allows. The timer now draws it at least every 10 minutes round the clock (`frontend/lib/timer.ts`), without waking the database. 496 of the 1,000 free writes a day are used.
- A ready page from before midnight is not used after it, because it says "today".

## [1.0.1]

- **Older phones and browsers get the full design.** Browsers from before 2022 (such as iPhones on iOS 14) showed the page as plain text. Styles, heights and code are now translated for them when the site is built, and `frontend/lib/old-browsers.ts` adds what they lack. Newer browsers look exactly the same: every element was compared on five screen sizes.
- A security fix for `js-yaml`, which is only used to check the code.

## [1.0.0] - PR C: one-page live rates

### Added
- **The rate stays in sight on a phone**: the gold bar shrinks as the page scrolls, down to a slim bar with the logo that stays at the top. A tap goes back up.
- **Festival banner in a better place**: on a phone after everything about the rate, on a computer lower, so that the prices start in the first screenful.
- **The jewellery bill is folded away on a phone** until it is asked for. A computer shows it open.
- **White panels on the gold bar pattern** on a computer, in place of plain white.
- **A new rate reaches the site sooner**: it is checked every 5 minutes from 9:20 to 11:00 am, and copied to the site two minutes after each check. It was every 10 minutes, and four. Afternoon checks now run every half hour from 2:00 to 7:00 pm; they started at 3:15.
- **The page is ready before it is asked for.** Drawing it took 110 to 220 ms of computing on every fresh server, where the free plan allows 10. The timer now draws it after each copy of the rates and keeps it, and a fresh server only reads it. A page that is some minutes old asks for the newest prices as soon as it opens.
- **A second early check** at 8:55 am, in case the one at 8:45 does not get through, as on 29 December.
- **Visitors are counted** with Cloudflare Web Analytics, which sets no cookies. See them under Web Analytics in the Cloudflare dashboard.
- **The news log** counts the new stories that were saved. It always said 0.
- **sitemap.xml**, with the time the rate last changed, named in robots.txt.
- **The estimate says what the news did to it**, in rupees.
- **The main text comes sooner**: the page goes out without the loader when the prices are ready.
- The "Live" sign no longer goes out on a busy day, when pages ask once a minute. Fixed versions of two packages (fflate, minimatch).
- **Less on the page**: no city names, world clocks, second news list or repeated links. The bill says so while the VA is not added yet.
- **No old rate after a phone has slept.** A page left open in a sleeping phone could go on showing an earlier day's rate as today's. Now it asks again at once on waking, covers a rate older than 15 minutes until the new one is there, opens afresh after 6 hours, and drops a request that hangs.
- **Versions, going back, and backups.** Each publish is a numbered version, starting with 1.0.0, tested before and opened after. A broken one is undone by itself, and any earlier one can be put back in under a minute. The database is copied every night, proved by restoring it into a test database, and locked. How to: `docs/RUNBOOK.md`.
- **Easier to read below the gold bar.** Each weight has a drawn coin or bar beside it. On phones and tablets the live prices are in three parts, World, India and Shops, instead of one long table; the green and red flash is the same. A gold scale leans to the side with more news. The jewellery bill looks like a shop's bill, with a big box to type the grams and VA in and one-tap buttons for the usual ones.
- **News in the estimate, with a small say.** It can move the guess by at most 0.2%, about 23 rupees. Over 47 past rates that missed by 78.9 rupees against 79.1 without it; more say made it worse. The page shows how much today's news moved the guess.
- **Gold / Silver switch**: silver pours into the bar, and the rate, weights, week chart, bill, footer, shared link and shared picture all follow. A shared silver link opens in silver. The world market is the same for both. Below it silver has its own weights up to 1 kg, silver in rupees per kg, the silver contract, London and GRT prices and its own news, and a comparison from the world price to Chennai in place of the estimate. A silver estimate was tried and left out: over 42 past rates it missed by ₹2.42 a gram, against ₹2.38 for "no change". Silver has its own colours, midnight blue and cool white with matching logos; they are set in one place, `[data-metal="silver"]` in `frontend/app/globals.css`. Festival designs keep their own colours.
- **Ready for a crowd**: a two-minute visit takes about 3 to 11 counted requests instead of about 30. Open pages ask less often the busier the site is (`lib/server/pace.ts`, or `LIVE_SECONDS` for a fixed wait on a paid plan), wait longer after each failure, and stop asking in a hidden tab. Icons no longer pass through the Worker.
- **Estimate**: half of it now comes from the Indian price of a 1 kg gold bar. Over 44 past rates the usual miss is 81 rupees, from 85. It is used only while it helps. No estimate is shown on Sundays.
- **Reloading** plays the logo opening again, on phones and computers. Near the top the page starts exactly at the top, further down it keeps the place, and silver stays silver. On a festival a reload opens with the logo, not the whole wish.
- **Rate chart** for 1 week, 1 month and 3 months, for gold and silver. The day being read shows its rate and the change since the start on top; a finger, the mouse or the arrow keys pick another. The week is seven rings with each day's rate and change under them, and the day being read stands in a gold bar. The longer views are market charts: every rate on one line, the highest and lowest marked, and the latest in a gold bar on the price scale. A stretch without saved rates is dotted. 6 months and 1 year appear by themselves once enough rates are saved.
- **Other gold news**: a list that opens on a click, with up to six stories that point neither way. City price lists, social posts and repeats of a story are left out. It has no part in the estimate.
- **Festival designs** for 24 Hindu festivals and national days: an opening greeting, a banner and the shared picture. Each shows only on its own dates in Indian time and ends by itself. Dates are in `frontend/lib/festivals.ts` and cover 2027, so 2028 must be added in December 2027 (the New Year picture has the year in it). The drawings are lit: gold that shines, glowing lamps and fireworks that go off, and a light behind each picture in the colour of the day.
- **Jewellery bill calculator** at the end of the page: rate x grams + VA % + GST 3%, with a button under the price table.
- A rate check at 8:45 am, and one every 10 minutes from 9:30 to 11:00 am, with the site refreshed 4 minutes after each. On 25 December the rate came out at 10:02 and reached the site at 10:25.
- **The website on Cloudflare** (Cloudflare Worker `vmd-bullion`), without the Python backend. A timer keeps one copy of the rates, news and estimate after each collection, so visits never reach the database. The estimate gives the same results as `next_rate_model.py` on the same data.
- **Days without a rate**: the page says whether it is Sunday, still early, or a day with no new rate such as a holiday, and says when the markets are closed instead of calling old prices live.
- **Offline screen**: when a device has no internet, no rate is shown at all, both when the site is opened and when the connection is lost while the page is open. The rates come back by themselves.
- **Price sanity check**: a live price more than 12% (silver 20%) from the last saved one is not shown.
- `security.txt`, request limits on wrong addresses too, and Dependabot pull requests for package updates.
- **README and brand artwork** in `docs/branding/`.
- **"Page not found" and error pages** in the brand, which check the visitor's internet and say whether that is the trouble.
- Security: Next.js 16.5.3 (16.3.5 had known holes, one critical), a content security policy, HTTPS only, request limits counted by Cloudflare, and only GET and HEAD on pages.

### Security
- The page kept for everyone is made without any visitor's request headers. Before, a `Content-Security-Policy` header sent by one visitor was copied into the page others got.
- Shared links always show their title and picture. If a phone happened to make the kept page, they were outside the head, where WhatsApp looks.
- Live prices are read up to 200 KB and for at most 4 seconds, so a broken or altered file can't use up the memory.
- Headlines are shown only with an http or https link. "Page not found" is made once, not for every wrong address.

### Changed
- Links with tracking words (`fbclid`, `utm_source`, `igsh`) get the ready page. Each one used to build the page again.
- Request limits go mainly by visitor, not by address: about 46 people on one college Wi-Fi could have locked each other out. The bot trap no longer blocks a whole Wi-Fi for one visitor.
- Requests for files that don't exist (`/.env`, `/wp-login.php`) get a short answer instead of a page.
- **Market closed** is worked out from the prices, not the supplier's clock, which keeps ticking on holidays. On 25 December the page said "Live market prices" while nothing had moved since 8:47 am.
- A silver change of less than a rupee is shown in full, not rounded.
- **Live prices** stamped up to 5 seconds ahead of our clock are kept, saved with our own time. Two sets were thrown away on 24 December for being under a second ahead. The official rate's check stays strict.
- **Estimate**: past days whose world price was hours old now count for less. On 41 past rates it missed by about 3 rupees less, which could still be luck.
- **Share link** changes with the day and the price, so chat apps don't show an old picture.
- Footer wording, and a faint gold-bar pattern on the dark sections.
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
- The timer collects rates at 9:45, 10:15 and 10:45 am, 3:15 and 6:15 pm IST, whatever the earlier runs did. On 2026-12-23 MJDTA published at 10:09, after the 9:45 run, and the 10:15 backup skipped because that run had succeeded.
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
