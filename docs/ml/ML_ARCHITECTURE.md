# Machine Learning Architecture

## 1. Objective & Formulation
The prediction engine forecasts the price level and direction of the next genuine unique KJPL Chennai MJDTA benchmark event ($T_{t+1}$, canonical `MJDTA_GOLD_22K`, 0.9160 purity, INR/1g Excl. GST) given strictly point-in-time market state, domestic premium, and provenance-verified news sentiment observed at or before event $T_t$.

$$\hat{y}_{t+1} = f(X_t; \Theta)$$

Where:
- $X_t$: Feature vector computed exclusively from market (`market_observed_at <= event_time`) and genuine news (`published_at <= event_time`) available at prediction cutoff $T_t$.
- $y_{t+1}$: Actual gold rate at the next valid, deduplicated trading event $T_{t+1}$ (`next_event_gold`).
- $f$: Supervised learning regressor/classifier (XGBoost / Ridge baseline), strictly gated behind `MIN_ROWS = 50` genuine unique events.

---

## 2. Reconstructed ML Data Pipeline (P0.12)

```mermaid
flowchart TD
    KJPL["data/kjpl/kjpl_rates.csv (49 raw)"] --> Clean["clean_kjpl_events.py (Comparability + Deduplication + Exclusion Log)"]
    Clean --> Events["kjpl_events.csv (47 unique) + kjpl_excluded_events.csv (2 excluded)"]
    Market["data/market/market_rates.csv (277 rows)"] --> MktFeat["market_features.py -> market_features.csv"]
    News["data/news/news_articles.csv (4,084 raw)"] --> NewsFilter["sync_news_analysis.py (Exclude 23 synthetic + 1 duplicate)"]
    NewsFilter --> NewsClean["analyzed_news.csv (4,060 genuine)"]

    Events --> Align["build_training_dataset.py (Backward merge_asof <= cutoff, explicit NaN)"]
    MktFeat --> Align
    NewsClean --> Align
    Align --> Dataset["gold_training_dataset.csv (46 supervised rows) + training_readiness_report.json"]

    Dataset --> Gatekeeper{"Minimum Sample Gate (N >= 50 complete rows)"}
    Gatekeeper -- "43/50 Market Core (34/50 Market+News)" --> ExpMode["EXPERIMENTAL_DATA_COLLECTION Status (No Production Model Trained)"]
    Gatekeeper -- "N >= 50" --> Train["train_model.py (Chronological 80/20 Split)"]

    Train --> Eval["walk_forward_evaluation.py (Chronological Expanding-Window Validation)"]
    Eval --> PredAPI["Prediction API /api/predictions/latest & /research-shadow"]
```

---

## 3. Data Isolation & Anti-Leakage Controls
1. **Instrument Comparability:** Only Chennai MJDTA benchmark quotes (`source_product_id='MJDTA_GOLD'`, `MJDTA_GOLD_22K` with legacy `MJDTA_GOLD_24K` continuity, `1g`, `VALID`) enter the target stream. Multi-city retail bars (`GOLD_100G_999`), wholesale bars (`GOLD_1KG_9999`), GST-included rows, silver, and LBMA quotes are excluded so one poll never generates multiple training rows.
2. **Polling & Carryover Exclusion:** Repeated polling on the same publication (`DUPLICATE_POLL_SAME_PUBLICATION`), cross-day identical clock+price repeats (`STALE_REPEAT_CARRYOVER`), Sunday clock-only records (`UNCERTAIN_SOURCE_DATE`), and future-dated source timestamps (`INVALID_FUTURE_SOURCE_TIMESTAMP`) are logged to `kjpl_excluded_events.csv`.
3. **Provenance-Verified News:** `sync_news_analysis.py` strips synthetic seed fixture URLs (`23` rows) and duplicate headlines/URLs (`1` row) prior to feature construction. Zero-article windows remain explicit `NaN` rather than silent `0.0`.
4. **Chronological Validation Only:** Expanding-window walk-forward evaluation (`walk_forward_evaluation.py`) and dataset validation tests enforce strict temporal ordering with zero random shuffling.
