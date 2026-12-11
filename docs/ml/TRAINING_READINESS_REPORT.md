# P0.12 ML Training Data Audit & Readiness Report

- **Milestone:** `P0.12 — ML Training Data Audit & Reconstruction`
- **Audit Scope:** Offline reproducible ML dataset (`data/kjpl/`, `data/market/`, `data/news/`, `backend/ml/`) plus read-only comparison against GitHub repository history and production Neon PostgreSQL.
- **Minimum Sample Gate (`MIN_ROWS`):** `50` complete trainable events (preserved unchanged; no model trained).

---

## 1. Summary Training Readiness Table (Reconstructed Offline Dataset)

| Metric | Result | Notes / Breakdown |
|---|---|---|
| **Raw observations** | `49` (`kjpl_rates.csv`) + `6` (`quarantined_kjpl_rates.csv`) = `55` MJDTA CSV rows | Also `11` valid + `125` quarantined rows in `city_rates` / `quarantined_city_rates`; **Neon DB (read-only):** `107` total rows (`5` MJDTA benchmark + `102` multi-city/product rows). |
| **Unique events** | `47` | Deduplicated Chennai MJDTA benchmark publications (`MJDTA_GOLD_22K` / legacy `MJDTA_GOLD_24K`). |
| **Processed rows** | `46` | `47 - 1` (final frontier event `2026-11-12` excluded because next-event target has not yet occurred). |
| **Complete feature rows** | `43` (Market Core, 13 features) / `34` (Market + Genuine News, 15 features) | `0` rows had non-null `15m`/`1h` market returns due to ~4.6h collector cadence (dead columns removed in P0.12). |
| **Duplicate events excluded** | `7` (`1` carryover + `6` previously quarantined polling repeats) | Plus `1` `UNCERTAIN_SOURCE_DATE` Sunday row (`2026-11-01`). |
| **Rows excluded** | `2` raw KJPL CSV rows + `1` frontier row + `3` missing market-feature rows (`9` more missing genuine news) | Logged explicitly in `backend/ml/data/processed/kjpl_excluded_events.csv` and `training_readiness_report.json`. |
| **Trainable rows** | `43` (Market Core) / `34` (Market + Genuine News) | Still below `MIN_ROWS = 50` (`7` more complete market rows needed; `16` more complete market+news rows needed). |
| **Target distribution** | `DOWN: 25`, `UP: 17`, `FLAT: 4` | False `FLAT` target from Sunday `2026-09-20` carryover removed. |
| **Date coverage** | `2026-09-19T03:59:00+00:00` to `2026-11-12T04:08:00+00:00` (supervised targets through `2026-11-11T04:07:00+00:00`) | Read-only Neon DB adds `4` post-CSV MJDTA events (`2026-11-26`, `2026-11-28`, `2026-11-30`, `2026-12-01`), unaligned to offline `market_rates.csv`. |

---

## 2. Readiness Verdict

**Verdict: NOT SUFFICIENT FOR EXPERIMENTAL MODEL TRAINING (`INSUFFICIENT_DATA_FOR_SUPERVISED_TRAINING`).**

1. **Below Minimum Sample Gate:** Only **`43`** market-core complete rows (and **`34`** market + genuine news complete rows) exist after removing the Sunday stale carryover, uncertain Sunday observation, and **23 synthetic seed news fixtures**. Both sit below the pre-registered `MIN_ROWS = 50` gate.
2. **Market Collector Discontinuity After `2026-11-12`:** Yahoo Finance collection (`data/market/market_rates.csv`) stopped on `2026-11-12T00:51:59Z`. While Neon has 4 newer MJDTA events (`Nov 26`, `Nov 28`, `Nov 30`, `Dec 01`) plus `KJPL_SPOT_*` quotes, KJPL Spot quotes in Pipeline B are collected slightly *after* Pipeline A MJDTA (`observed_at` ordering) and require a separate point-in-time market feed or prior-session spot lag alignment before extending the offline CSV dataset cleanly.
3. **Recommendation:** Keep `MIN_ROWS = 50` enforced, keep XGBoost training disabled, and proceed with establishing continuous aligned daily MJDTA + point-in-time FX/spot (`KJPL_SPOT_*` / `LBMA_*` with strict prior-cutoff alignment) + verified news archival persistence in Neon before crossing 50+ trainable sessions.
