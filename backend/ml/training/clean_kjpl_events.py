from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
INPUT_PATH = PROJECT_ROOT / "data/kjpl/kjpl_rates.csv"
QUARANTINED_CSV_PATH = PROJECT_ROOT / "data/kjpl/quarantined_kjpl_rates.csv"
OUTPUT_PATH = PROJECT_ROOT / "backend/ml/data/processed/kjpl_events.csv"
EXCLUDED_OUTPUT_PATH = PROJECT_ROOT / "backend/ml/data/processed/kjpl_excluded_events.csv"

IST = "Asia/Kolkata"
FUTURE_CLOCK_TOLERANCE_SECONDS = 120
COMPARABLE_MJDTA_PRODUCTS = {"MJDTA_GOLD_22K", "MJDTA_GOLD_24K"}


def load_raw_data(input_path: Path = INPUT_PATH) -> pd.DataFrame:
    if not input_path.exists():
        raise FileNotFoundError(f"KJPL data not found: {input_path}")

    df = pd.read_csv(input_path)
    required_columns = {"observed_at", "published_time", "gold_mjdta", "silver_mjdta", "source"}
    missing = required_columns - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    return df


def load_kjpl_observations_from_db(db_session: Any) -> pd.DataFrame:
    """
    Read-only loader normalizing BullionRateObservation rows into raw KJPL observation
    records preserving city_code, product_id, rate_type, unit, validation_status, and
    source_published_at so instrument comparability and deduplication can be enforced uniformly.
    Schema-resilient across pre-P0.9 and post-P0.9 Neon schemas.
    """
    from sqlalchemy import text as sa_text

    rows = db_session.execute(
        sa_text("""
            SELECT id, city_code, product_id, source_product_id, rate_type, unit,
                   validation_status, observed_at, source_published_at,
                   normalized_price_per_gram, price, source_name, is_changed
            FROM bullion_rate_observations
            ORDER BY observed_at ASC, id ASC
        """)
    ).mappings().all()

    silver_by_pub: dict[str, float] = {}
    for r in rows:
        if (
            r["product_id"] == "MJDTA_SILVER"
            and r["city_code"] == "CHENNAI"
            and r["validation_status"] == "VALID"
            and r["source_published_at"] is not None
        ):
            pub_key = str(pd.to_datetime(r["source_published_at"], utc=True).isoformat())
            silver_by_pub[pub_key] = float(r["normalized_price_per_gram"] or r["price"] or 0)

    records = []
    for r in rows:
        raw_pub = r["source_published_at"]
        pub_dt = pd.to_datetime(raw_pub, utc=True) if raw_pub is not None else None
        raw_obs = r["observed_at"]
        obs_dt = pd.to_datetime(raw_obs, utc=True) if raw_obs is not None else None
        pub_key = str(pub_dt.isoformat()) if pub_dt is not None else ""
        records.append(
            {
                "observation_id": r["id"],
                "city_code": r["city_code"],
                "product_id": r["product_id"],
                "source_product_id": r["source_product_id"],
                "rate_type": r["rate_type"],
                "unit": r["unit"],
                "validation_status": r["validation_status"],
                "observed_at": obs_dt.isoformat() if obs_dt is not None else None,
                "source_published_at": pub_dt.isoformat() if pub_dt is not None else None,
                "published_time": (
                    pub_dt.tz_convert(IST).strftime("Time : %I:%M %p").lower()
                    if pub_dt is not None
                    else ""
                ),
                "gold_mjdta": float(r["normalized_price_per_gram"] or r["price"] or 0),
                "silver_mjdta": silver_by_pub.get(pub_key),
                "source": r["source_name"] or "KJPL",
                "is_changed": bool(r["is_changed"]),
            }
        )
    return pd.DataFrame(records)


def _record_exclusion(
    excluded: list[dict[str, Any]],
    row: dict[str, Any],
    reason: str,
    detail: str,
) -> None:
    excluded.append(
        {
            "observed_at": str(row.get("observed_at") or ""),
            "source_published_at": str(row.get("source_published_at") or ""),
            "published_time": str(row.get("published_time") or ""),
            "city_code": str(row.get("city_code") or "CHENNAI"),
            "product_id": str(row.get("product_id") or "MJDTA_GOLD_22K"),
            "gold_mjdta": row.get("gold_mjdta"),
            "silver_mjdta": row.get("silver_mjdta"),
            "source": str(row.get("source") or "KJPL"),
            "exclusion_reason": reason,
            "exclusion_detail": detail,
        }
    )


def clean_events_with_audit(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """
    Reconstruct unique genuine KJPL MJDTA benchmark events with zero-lookahead availability
    gating, multi-city/product comparability filtering, and explicit exclusion tracking.

    Returns:
        (events_df, excluded_df, audit_summary)
    """
    excluded: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []

    for raw_idx, raw_series in df.iterrows():
        row = raw_series.to_dict()

        def _clean_str(key: str) -> str:
            val = row.get(key)
            if val is None or pd.isna(val):
                return ""
            return str(val).strip()

        # 1. Instrument & City Comparability Isolation (prevent multi-city / multi-product leakage)
        city_code = _clean_str("city_code").upper()
        product_id = _clean_str("product_id").upper()
        rate_type = _clean_str("rate_type").upper()
        unit = _clean_str("unit").lower()
        val_status = _clean_str("validation_status").upper()
        src_prod_id = _clean_str("source_product_id").upper()

        if val_status and val_status != "VALID":
            _record_exclusion(
                excluded,
                row,
                "INVALID_VALIDATION_STATUS",
                f"validation_status={val_status}",
            )
            continue

        if city_code and city_code != "CHENNAI":
            _record_exclusion(
                excluded,
                row,
                "NON_COMPARABLE_PRODUCT_OR_CITY",
                f"city_code={city_code} excluded (expected CHENNAI MJDTA benchmark)",
            )
            continue

        if product_id and product_id not in COMPARABLE_MJDTA_PRODUCTS:
            _record_exclusion(
                excluded,
                row,
                "NON_COMPARABLE_PRODUCT_OR_CITY",
                f"product_id={product_id} excluded (expected MJDTA_GOLD_22K/24K)",
            )
            continue

        if rate_type and rate_type != "MJDTA_BENCHMARK":
            _record_exclusion(
                excluded,
                row,
                "NON_COMPARABLE_PRODUCT_OR_CITY",
                f"rate_type={rate_type} excluded (expected MJDTA_BENCHMARK)",
            )
            continue

        if unit and unit != "1g":
            _record_exclusion(
                excluded,
                row,
                "NON_COMPARABLE_PRODUCT_OR_CITY",
                f"unit={unit} excluded (expected 1g)",
            )
            continue

        if src_prod_id and src_prod_id != "MJDTA_GOLD":
            _record_exclusion(
                excluded,
                row,
                "NON_COMPARABLE_PRODUCT_OR_CITY",
                f"source_product_id={src_prod_id} excluded (expected MJDTA_GOLD)",
            )
            continue

        # 2. Parse collector observation timestamp (available_at_utc)
        obs_ts = pd.to_datetime(row.get("observed_at"), utc=True, errors="coerce")
        if pd.isna(obs_ts):
            _record_exclusion(
                excluded,
                row,
                "MISSING_OR_INVALID_OBSERVED_AT",
                "Unparseable observed_at timestamp",
            )
            continue
        obs_ist = obs_ts.tz_convert(IST)

        # 3. Parse numeric prices
        gold_val = pd.to_numeric(row.get("gold_mjdta"), errors="coerce")
        silver_val = pd.to_numeric(row.get("silver_mjdta"), errors="coerce")
        if pd.isna(gold_val) or float(gold_val) <= 0:
            _record_exclusion(
                excluded,
                row,
                "INVALID_GOLD_PRICE",
                f"Non-positive or unparseable gold_mjdta={row.get('gold_mjdta')}",
            )
            continue
        gold_float = float(gold_val)
        silver_float = float(silver_val) if pd.notna(silver_val) else None

        # 4. Determine event_time and reject impossible future source timestamps
        raw_src_pub = row.get("source_published_at")
        explicit_pub_ts = (
            pd.to_datetime(raw_src_pub, utc=True, errors="coerce")
            if raw_src_pub is not None and not pd.isna(raw_src_pub) and str(raw_src_pub).strip() != ""
            else pd.NaT
        )
        has_explicit_date = not pd.isna(explicit_pub_ts)

        pub_raw = _clean_str("published_time")
        pub_clock_text = pub_raw.replace("Time :", "").strip()

        if has_explicit_date:
            event_time_ist = explicit_pub_ts.tz_convert(IST)
            if not pub_clock_text:
                pub_clock_text = event_time_ist.strftime("%I:%M %p").lower()
            event_time_utc = explicit_pub_ts
        else:
            parsed_clock = pd.to_datetime(
                pub_clock_text, format="%I:%M %p", errors="coerce"
            )
            if pd.isna(parsed_clock):
                _record_exclusion(
                    excluded,
                    row,
                    "MISSING_OR_INVALID_PUBLISHED_TIME",
                    f"Unparseable published_time='{pub_raw}'",
                )
                continue
            event_date_str = obs_ist.date().isoformat()
            naive_dt = pd.to_datetime(
                f"{event_date_str} {pub_clock_text}",
                format="%Y-%m-%d %I:%M %p",
                errors="coerce",
            )
            if pd.isna(naive_dt):
                _record_exclusion(
                    excluded,
                    row,
                    "MISSING_OR_INVALID_PUBLISHED_TIME",
                    f"Could not localize '{event_date_str} {pub_clock_text}'",
                )
                continue
            event_time_ist = naive_dt.tz_localize(IST)
            event_time_utc = event_time_ist.tz_convert("UTC")

        # Reject future-dated source timestamps (e.g. 2026-12-11 bug)
        if (event_time_utc - obs_ts).total_seconds() > FUTURE_CLOCK_TOLERANCE_SECONDS:
            _record_exclusion(
                excluded,
                row,
                "INVALID_FUTURE_SOURCE_TIMESTAMP",
                f"source_published_at {event_time_utc.isoformat()} exceeds observed_at {obs_ts.isoformat()}",
            )
            continue

        # Effective prediction-time cutoff: cannot exceed observation availability
        available_at_utc = obs_ts

        candidates.append(
            {
                "_raw_idx": raw_idx,
                "raw_row": row,
                "event_time": event_time_ist,
                "event_time_utc": event_time_utc,
                "available_at_utc": available_at_utc,
                "observed_at": obs_ts,
                "observed_at_ist": obs_ist,
                "published_time": pub_raw or f"Time : {pub_clock_text}",
                "published_clock_text": pub_clock_text.lower(),
                "has_explicit_source_date": has_explicit_date,
                "product_id": "MJDTA_GOLD_22K",
                "stored_product_id": product_id or "MJDTA_GOLD_24K",
                "purity": 0.9160,
                "city_code": "CHENNAI",
                "gold_mjdta": gold_float,
                "silver_mjdta": silver_float,
                "source": str(row.get("source") or "KJPL").strip(),
            }
        )

    # Sort candidates chronologically by (event_time_utc, observed_at)
    candidates.sort(key=lambda c: (c["event_time_utc"], c["observed_at"], c["_raw_idx"]))

    unique_events: list[dict[str, Any]] = []
    seen_same_pub_keys: set[tuple[str, str]] = set()
    prev_sig: tuple[str, float] | None = None

    for c in candidates:
        ev_ist = c["event_time"]
        obs_ist = c["observed_at_ist"]
        clock_norm = c["published_clock_text"]
        gold_round = round(c["gold_mjdta"], 2)
        ev_date_str = ev_ist.date().isoformat()
        sig = (clock_norm, gold_round)
        same_day_pub_key = (ev_date_str, clock_norm)
        is_sunday_obs = obs_ist.weekday() == 6

        if same_day_pub_key in seen_same_pub_keys:
            _record_exclusion(
                excluded,
                c["raw_row"],
                "DUPLICATE_POLL_SAME_PUBLICATION",
                f"Repeated poll of identical publication clock '{clock_norm}' on {ev_date_str}",
            )
            continue

        if prev_sig is not None and sig == prev_sig:
            _record_exclusion(
                excluded,
                c["raw_row"],
                "STALE_REPEAT_CARRYOVER",
                f"Exact duplicate published_time='{clock_norm}' and gold_mjdta={gold_round:.2f} of prior event",
            )
            continue

        if not c["has_explicit_source_date"] and is_sunday_obs:
            _record_exclusion(
                excluded,
                c["raw_row"],
                "UNCERTAIN_SOURCE_DATE",
                "Sunday observation with clock-only published_time missing explicit source calendar date",
            )
            continue

        if c["has_explicit_source_date"] and is_sunday_obs and ev_ist.weekday() != 6:
            _record_exclusion(
                excluded,
                c["raw_row"],
                "STALE_REPEAT_CARRYOVER",
                "Sunday capture carrying prior weekday source_published_at",
            )
            continue

        seen_same_pub_keys.add(same_day_pub_key)
        prev_sig = sig
        ts_status = (
            "VALID_EXPLICIT_TIMESTAMP"
            if c["has_explicit_source_date"]
            else "INFERRED_SAME_IST_DAY_CLOCK_ONLY"
        )
        unique_events.append(
            {
                "event_time": ev_ist,
                "available_at_utc": c["available_at_utc"],
                "observed_at": c["observed_at"],
                "observed_at_ist": obs_ist,
                "published_time": c["published_time"],
                "product_id": c["product_id"],
                "stored_product_id": c["stored_product_id"],
                "purity": c["purity"],
                "city_code": c["city_code"],
                "gold_mjdta": c["gold_mjdta"],
                "silver_mjdta": c["silver_mjdta"],
                "day_of_week": ev_ist.day_name(),
                "day_of_week_num": ev_ist.weekday(),
                "is_weekend": ev_ist.weekday() >= 5,
                "source": c["source"],
                "timestamp_status": ts_status,
            }
        )

    columns = [
        "event_id",
        "event_time",
        "available_at_utc",
        "observed_at",
        "observed_at_ist",
        "published_time",
        "product_id",
        "stored_product_id",
        "purity",
        "city_code",
        "gold_mjdta",
        "silver_mjdta",
        "day_of_week",
        "day_of_week_num",
        "is_weekend",
        "source",
        "timestamp_status",
    ]
    if unique_events:
        events_df = pd.DataFrame(unique_events)
        events_df = events_df.sort_values("event_time").reset_index(drop=True)
        events_df["event_id"] = events_df.index + 1
        events_df = events_df[columns]
    else:
        events_df = pd.DataFrame(columns=columns)

    excl_cols = [
        "observed_at",
        "source_published_at",
        "published_time",
        "city_code",
        "product_id",
        "gold_mjdta",
        "silver_mjdta",
        "source",
        "exclusion_reason",
        "exclusion_detail",
    ]
    excluded_df = pd.DataFrame(excluded, columns=excl_cols) if excluded else pd.DataFrame(columns=excl_cols)

    reason_counts = dict(Counter(excluded_df["exclusion_reason"])) if not excluded_df.empty else {}
    summary = {
        "raw_input_rows": len(df),
        "unique_valid_events": len(events_df),
        "excluded_rows": len(excluded_df),
        "exclusion_reason_counts": reason_counts,
        "duplicate_or_carryover_excluded": (
            reason_counts.get("DUPLICATE_POLL_SAME_PUBLICATION", 0)
            + reason_counts.get("STALE_REPEAT_CARRYOVER", 0)
        ),
        "earliest_event_time": (
            events_df["event_time"].min().isoformat() if not events_df.empty else None
        ),
        "latest_event_time": (
            events_df["event_time"].max().isoformat() if not events_df.empty else None
        ),
    }

    return events_df, excluded_df, summary


def clean_events(df: pd.DataFrame) -> pd.DataFrame:
    events_df, _, _ = clean_events_with_audit(df)
    return events_df


def add_event_targets(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        out = df.copy()
        for col in [
            "next_event_time",
            "next_event_gold",
            "target_change",
            "target_change_pct",
            "target_direction",
        ]:
            out[col] = pd.Series(dtype="object")
        return out

    result = df.copy()
    result = result.sort_values("event_time").reset_index(drop=True)

    # Next actual distinct KJPL MJDTA event
    result["next_event_time"] = result["event_time"].shift(-1)
    result["next_event_gold"] = result["gold_mjdta"].shift(-1)

    result["target_change"] = result["next_event_gold"] - result["gold_mjdta"]
    result["target_change_pct"] = (result["target_change"] / result["gold_mjdta"]) * 100

    result["target_direction"] = "FLAT"
    result.loc[result["target_change"] > 0, "target_direction"] = "UP"
    result.loc[result["target_change"] < 0, "target_direction"] = "DOWN"

    # The final frontier event has no future event yet -> target is unknown (NA)
    last_event = result["next_event_time"].isna()
    result.loc[
        last_event,
        ["next_event_gold", "target_change", "target_change_pct"],
    ] = pd.NA
    result.loc[last_event, "target_direction"] = pd.NA

    return result


def main() -> dict[str, Any]:
    print("[KJPL] Loading raw observations...")
    raw = load_raw_data()
    print(f"[KJPL] Raw CSV observations: {len(raw)}")

    events, excluded_df, summary = clean_events_with_audit(raw)
    print(f"[KJPL] Unique genuine KJPL events: {len(events)} (excluded {len(excluded_df)} invalid/duplicate/carryover rows)")

    events = add_event_targets(events)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    events.to_csv(OUTPUT_PATH, index=False)
    excluded_df.to_csv(EXCLUDED_OUTPUT_PATH, index=False)

    print(f"[KJPL] Saved cleaned events to {OUTPUT_PATH}")
    print(f"[KJPL] Saved excluded observations audit to {EXCLUDED_OUTPUT_PATH}")
    print("\n[KJPL] Target distribution (including pending final event):")
    print(events["target_direction"].value_counts(dropna=False).to_string())

    return summary


if __name__ == "__main__":
    main()
