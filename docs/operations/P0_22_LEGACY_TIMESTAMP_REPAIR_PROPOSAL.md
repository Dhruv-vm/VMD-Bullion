# P0.22 Legacy Neon Timestamp Repair Proposal (IDs 7–28)

**Status:** PROPOSED ONLY — **Do NOT execute without explicit user approval.**  
**Scope:** Neon `bullion_rate_observations` rows `id BETWEEN 7 AND 28` (`22` rows).  
**Excluded from `d2e4f6a8b1c0`:** Intentionally kept separate from the multi-provider schema migration.

---

## 1. Root Cause & Provenance

On `2026-11-12` (`collector_runs` `#2` at `2026-11-12 08:14:14 UTC` and `#4` at `2026-11-12 08:48:44 UTC`), `KJPL_SNAPSHOT_COLLECTOR` fetched `http://www.kjpl.in/client/kjpl.txt`:

- Type 3 `raw_payload_reference` lines carry `12-11-2026` (`DD-MM-YYYY` = 12 Nov 2026).
- Type 4 status lines published `11/12/2026 01:44:14 PM` and `11/12/2026 02:18:44 PM` in US `MM/DD/YYYY` format.
- The pre-fix parser parsed `11/12/2026` as `DD/MM/YYYY` (`2026-12-11`), storing:
  - IDs `7–17`: `observed_at = 2026-11-12 08:14:21.079231+00:00`, `source_published_at = 2026-12-11 08:14:14+00:00`
  - IDs `18–28`: `observed_at = 2026-11-12 08:48:51.255227+00:00`, `source_published_at = 2026-12-11 08:48:44+00:00`

These `22` rows are **genuine historical observations** (`GOLD_1KG_9999`, `GOLD_100G_999` across 5 cities, `KJPL_GOLDDEC_INR_10G`, `KJPL_SILVERDEC_INR_1KG`, `KJPL_SPOT_GOLD_USD`, `KJPL_SPOT_SILVER_USD`, `KJPL_SPOT_USDINR`) with recoverable `source_published_at`.

---

## 2. Proposed Repair SQL (Explicitly Audited, Single Transaction)

```sql
BEGIN;

-- Batch 1: collector_runs #2 (11 rows, IDs 7..17)
UPDATE bullion_rate_observations
SET source_published_at = TIMESTAMPTZ '2026-11-12 08:14:14+00:00'
WHERE id BETWEEN 7 AND 17
  AND observed_at = TIMESTAMPTZ '2026-11-12 08:14:21.079231+00:00'
  AND source_published_at = TIMESTAMPTZ '2026-12-11 08:14:14+00:00';

-- Batch 2: collector_runs #4 (11 rows, IDs 18..28)
UPDATE bullion_rate_observations
SET source_published_at = TIMESTAMPTZ '2026-11-12 08:48:44+00:00'
WHERE id BETWEEN 18 AND 28
  AND observed_at = TIMESTAMPTZ '2026-11-12 08:48:51.255227+00:00'
  AND source_published_at = TIMESTAMPTZ '2026-12-11 08:48:44+00:00';

COMMIT;
```

*(Note: Verify whether the append-only immutability trigger on `bullion_rate_observations` blocks `UPDATE` on `source_published_at`; if `bullion_rate_observations` has no `UPDATE` block trigger, this updates exactly 22 rows. Otherwise keep rows unmodified and rely on ML exclusion.)*

---

## 3. Audit & Post-Repair Verification Queries

```sql
-- Must return 0 rows after repair:
SELECT id, product_id, city_code, observed_at, source_published_at
FROM bullion_rate_observations
WHERE source_published_at > observed_at;

-- Must return exactly 22 rows with observed_at on 2026-11-12 and source_published_at <= observed_at:
SELECT id, product_id, city_code, observed_at, source_published_at
FROM bullion_rate_observations
WHERE id BETWEEN 7 AND 28
ORDER BY id;
```
