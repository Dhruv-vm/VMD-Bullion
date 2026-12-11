# Dataset Schema & Feature Engineering

## 1. Feature Columns in `gold_training_dataset.csv`

Following the P0.12 data-engineering reconstruction, `backend/ml/data/processed/gold_training_dataset.csv` removes merge collision suffixes (`_x`/`_y`), removes 100%-missing `15m`/`1h` market lookbacks incompatible with the ~4.6-hour Yahoo Finance collector cadence, and enforces zero-lookahead availability at `event_time`:

| Column / Group | Category | Availability / Missingness Semantics |
|---|---|---|
| `event_id`, `event_time`, `available_at_utc`, `observed_at` | Provenance | Unique chronological KJPL MJDTA event metadata (`timestamp_status` verified). |
| `product_id`, `purity`, `city_code` | Comparability | Standardized to `MJDTA_GOLD_22K` (`0.9160` fineness, `CHENNAI`, Excl. GST). |
| `gold_mjdta`, `silver_mjdta`, `kjpl_gold_change`, `kjpl_gold_change_pct`, `kjpl_silver_change`, `kjpl_silver_change_pct` | Target Series & Lags | `kjpl_gold_change_pct` is `NaN` on event #1 (1/46 missing). |
| `market_observed_at`, `market_age_hours`, `market_stale`, `usdinr`, `xauusd`, `xagusd` | Backward Spot Alignment | Matched strictly at `market_observed_at <= event_time`. Missing on row #1 (`2026-09-19 03:59Z` precedes first market observation `15:10Z`; 1/46 missing). |
| `usdinr_return_1d`, `xauusd_return_1d`, `xagusd_return_1d` | Market 1D Returns | Computed from `market_rates.csv` (`24h` lookback, `6h` tolerance). Missing in 3/46 rows (`2026-09-19` initial row + `2026-11-06`/`07` collector outage). |
| `gold_global_inr_per_gram`, `silver_global_inr_per_gram`, `gold_silver_ratio`, `kjpl_global_premium_inr`, `kjpl_global_premium_pct`, `kjpl_global_ratio` | Parity & Domestic Spread | Cross-currency conversion `(xauusd * usdinr) / 31.1034768` and domestic premium vs KJPL MJDTA. Missing on row #1 (1/46). |
| `sentiment_mean_1d`, `gold_sentiment_mean_1d`, `news_count_1d`, `positive_news_ratio`, `negative_news_ratio`, `neutral_news_ratio`, category sentiments | Genuine News Sentiment | Aggregated from 4,060 provenance-filtered genuine articles (`published_at <= event_time`). Rows prior to `2026-09-30` have `news_count_1d = 0` and `NaN` sentiment means (10/46 missing after removing 23 synthetic seed rows). |
| `has_complete_market_features`, `has_genuine_news_1d`, `is_trainable_market`, `is_trainable_full` | Readiness Flags | Explicit boolean row-eligibility indicators without silent `0.0` imputation. |

---

## 2. Target Variable & Counts
- **Target Column:** `next_event_gold` (alongside `target_change`, `target_change_pct`, `target_direction` in `{"UP", "DOWN", "FLAT"}`).
- **Horizon:** Next valid distinct KJPL Chennai MJDTA benchmark event ($T_{t+1}$).
- **Frontier Exclusion Invariant:** The final observed event (`2026-11-12 04:08:00+00:00`) has no realized future rate yet (`next_event_gold = NaN`) and is excluded from `gold_training_dataset.csv`:
  $$\text{len}(\text{training\_df}) = \text{len}(\text{unique\_kjpl\_events}) - 1 = 47 - 1 = 46\text{ rows}$$
- **Complete Trainable Subsets:**
  - Market-Core 13 features (`train_model.py` schema): **43 / 46 complete rows** (below the 50-row minimum gate).
  - Market + Genuine 24h News 15 features (`walk_forward_evaluation.py` schema): **34 / 46 complete rows** (10 September rows have 0 genuine articles after purging synthetic fixtures + 2 November rows lack 1D market returns).
