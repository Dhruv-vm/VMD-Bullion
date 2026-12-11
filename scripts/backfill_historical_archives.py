#!/usr/bin/env python3
"""
P0.16 — Safe Historical Archive -> BullionRateObservation Backfill Tool.

Default mode is strictly --dry-run (read-only).
Reads historical KJPL CSV archives (`data/kjpl/kjpl_rates.csv` and `data/kjpl/city_rates.csv`),
normalizes legacy MJDTA_GOLD_24K labels to canonical MJDTA_GOLD_22K (0.9160), validates prices
and timestamps (rejecting future source_published_at > observed_at), deduplicates against existing
DB observations, and reports exact insertion candidates without mutating `bullion_latest_rates`.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.services.kjpl.parser import (  # noqa: E402
    parse_full_kjpl_datetime,
    resolve_clock_only_kjpl_timestamp,
)
from app.services.kjpl.validator import validate_bullion_observation  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
DEFAULT_KJPL_CSV = PROJECT_ROOT / "data/kjpl/kjpl_rates.csv"
DEFAULT_CITY_CSV = PROJECT_ROOT / "data/kjpl/city_rates.csv"


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _resolve_archive_source_pub(
    published_time_raw: str | None,
    observed_at_utc: datetime,
) -> tuple[datetime | None, str | None, str | None]:
    """Resolve source_published_at strictly without inventing future timestamps."""
    text_val = (published_time_raw or "").strip()
    if not text_val:
        return None, None, None

    full_dt = parse_full_kjpl_datetime(text_val)
    if full_dt is not None:
        pub_utc = full_dt.astimezone(timezone.utc)
        if pub_utc > observed_at_utc:
            return None, None, "future_source_published_at_gt_observed_at"
        return pub_utc, "FULL", None

    obs_ist = observed_at_utc.astimezone(IST)
    clk = resolve_clock_only_kjpl_timestamp(text_val, obs_ist)
    if clk.timestamp_ist is not None:
        pub_utc = clk.timestamp_ist.astimezone(timezone.utc)
        if pub_utc > observed_at_utc:
            return None, None, "future_clock_only_gt_observed_at"
        return pub_utc, "CLOCK_ONLY", None

    return None, None, f"unresolved_clock:{clk.precision_status}"


def load_archive_candidates(
    kjpl_csv: Path = DEFAULT_KJPL_CSV,
    city_csv: Path = DEFAULT_CITY_CSV,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load and validate candidate historical observations from KJPL CSV archives."""
    candidates: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen_archive_sigs: set[tuple[str, str, str, float]] = set()

    if kjpl_csv.exists():
        with kjpl_csv.open("r", encoding="utf-8") as f:
            for idx, row in enumerate(csv.DictReader(f), start=1):
                obs_utc = _parse_iso_utc(row.get("observed_at"))
                if obs_utc is None:
                    rejected.append({"source_file": kjpl_csv.name, "row": idx, "reason": "invalid_observed_at"})
                    continue

                pub_raw = (row.get("published_time") or "").strip()
                pub_utc, precision, pub_err = _resolve_archive_source_pub(pub_raw, obs_utc)
                if pub_err:
                    rejected.append({"source_file": kjpl_csv.name, "row": idx, "reason": pub_err})
                    continue

                is_sunday_ist = obs_utc.astimezone(IST).weekday() == 6
                if is_sunday_ist and precision == "CLOCK_ONLY":
                    for pid_check, col_check in (("MJDTA_GOLD_22K", "gold_mjdta"), ("MJDTA_SILVER", "silver_mjdta")):
                        if (row.get(col_check) or "").strip():
                            rejected.append({
                                "source_file": kjpl_csv.name,
                                "row": idx,
                                "product_id": pid_check,
                                "city_code": "CHENNAI",
                                "observed_at": obs_utc.isoformat(),
                                "source_published_at": pub_utc.isoformat() if pub_utc else None,
                                "published_time_raw": pub_raw,
                                "price": float(row[col_check]),
                                "reason": "sunday_carryover_or_closed_market",
                            })
                    continue

                # Normalize legacy KJPL MJDTA gold benchmark -> canonical MJDTA_GOLD_22K (0.9160)
                for product_id, col, metal, purity, src_id, raw_name in (
                    ("MJDTA_GOLD_22K", "gold_mjdta", "GOLD", 0.9160, "MJDTA_GOLD", "MJDTA GOLD (Without GST) [Archive]"),
                    ("MJDTA_SILVER", "silver_mjdta", "SILVER", 0.9990, "2", "MJDTA SILVER (Without GST) [Archive]"),
                ):
                    raw_val = (row.get(col) or "").strip()
                    if not raw_val:
                        continue
                    try:
                        price = float(raw_val)
                    except ValueError:
                        rejected.append({"source_file": kjpl_csv.name, "row": idx, "product_id": product_id, "reason": "non_numeric_price"})
                        continue

                    outcome = validate_bullion_observation(
                        product_id=product_id,
                        metal=metal,
                        currency="INR",
                        unit="1g",
                        weight_value=1.0,
                        price=price,
                        source_product_id=src_id,
                        purity=purity,
                    )
                    if outcome.validation_status != "VALID":
                        rejected.append({
                            "source_file": kjpl_csv.name,
                            "row": idx,
                            "product_id": product_id,
                            "reason": f"validation_{outcome.validation_status}:{outcome.reason}",
                        })
                        continue

                    sig = ("CHENNAI", product_id, pub_utc.isoformat() if pub_utc else obs_utc.isoformat(), round(price, 2))
                    if sig in seen_archive_sigs:
                        rejected.append({"source_file": kjpl_csv.name, "row": idx, "product_id": product_id, "reason": "duplicate_in_archive"})
                        continue
                    seen_archive_sigs.add(sig)

                    candidates.append({
                        "city_code": "CHENNAI",
                        "product_id": product_id,
                        "source_product_id": src_id,
                        "raw_source_name": raw_name,
                        "metal": metal,
                        "purity": purity,
                        "unit": "1g",
                        "rate_type": "MJDTA_BENCHMARK",
                        "currency": "INR",
                        "price": round(price, 2),
                        "normalized_price_per_gram": outcome.normalized_price_per_gram,
                        "product_weight_grams": outcome.product_weight_grams,
                        "observed_at": obs_utc,
                        "source_published_at": pub_utc,
                        "source_timestamp_precision": precision,
                        "source_name": row.get("source") or "KJPL",
                        "source_file": kjpl_csv.name,
                    })

    if city_csv.exists():
        with city_csv.open("r", encoding="utf-8") as f:
            for idx, row in enumerate(csv.DictReader(f), start=1):
                obs_utc = _parse_iso_utc(row.get("observed_at"))
                if obs_utc is None:
                    rejected.append({"source_file": city_csv.name, "row": idx, "reason": "invalid_observed_at"})
                    continue
                raw_pid = (row.get("product_id") or "").strip()
                product_id = "MJDTA_GOLD_22K" if raw_pid == "MJDTA_GOLD_24K" else raw_pid
                purity = 0.9160 if product_id == "MJDTA_GOLD_22K" else float(row.get("purity") or 0.999)
                metal = (row.get("metal") or "GOLD").upper()
                unit = (row.get("unit") or "1g").strip()
                currency = (row.get("currency") or "INR").strip()
                city_code = (row.get("city_code") or "CHENNAI").strip()
                rate_type = (row.get("rate_type") or "MJDTA_BENCHMARK").strip()
                src_id = "MJDTA_GOLD" if product_id == "MJDTA_GOLD_22K" else ("2" if product_id == "MJDTA_SILVER" else None)

                try:
                    price = float(row.get("price") or 0)
                except ValueError:
                    rejected.append({"source_file": city_csv.name, "row": idx, "product_id": product_id, "reason": "non_numeric_price"})
                    continue

                pub_utc, precision, pub_err = _resolve_archive_source_pub(row.get("published_time"), obs_utc)
                if pub_err:
                    rejected.append({"source_file": city_csv.name, "row": idx, "product_id": product_id, "reason": pub_err})
                    continue

                if obs_utc.astimezone(IST).weekday() == 6 and precision == "CLOCK_ONLY":
                    rejected.append({
                        "source_file": city_csv.name,
                        "row": idx,
                        "product_id": product_id,
                        "city_code": city_code,
                        "observed_at": obs_utc.isoformat(),
                        "source_published_at": pub_utc.isoformat() if pub_utc else None,
                        "published_time_raw": (row.get("published_time") or "").strip(),
                        "price": price,
                        "reason": "sunday_carryover_or_closed_market",
                    })
                    continue

                outcome = validate_bullion_observation(
                    product_id=product_id,
                    metal=metal,
                    currency=currency,
                    unit=unit,
                    weight_value=float(row.get("weight") or 1.0),
                    price=price,
                    source_product_id=src_id,
                    purity=purity,
                )
                if outcome.validation_status != "VALID":
                    rejected.append({"source_file": city_csv.name, "row": idx, "product_id": product_id, "reason": f"validation_{outcome.validation_status}"})
                    continue

                sig = (city_code, product_id, pub_utc.isoformat() if pub_utc else obs_utc.isoformat(), round(price, 2))
                if sig in seen_archive_sigs:
                    rejected.append({"source_file": city_csv.name, "row": idx, "product_id": product_id, "reason": "duplicate_in_archive"})
                    continue
                seen_archive_sigs.add(sig)

                candidates.append({
                    "city_code": city_code,
                    "product_id": product_id,
                    "source_product_id": src_id,
                    "raw_source_name": row.get("product_name") or product_id,
                    "metal": metal,
                    "purity": purity,
                    "unit": unit,
                    "rate_type": rate_type,
                    "currency": currency,
                    "price": round(price, 2),
                    "normalized_price_per_gram": outcome.normalized_price_per_gram,
                    "product_weight_grams": outcome.product_weight_grams,
                    "observed_at": obs_utc,
                    "source_published_at": pub_utc,
                    "source_timestamp_precision": precision,
                    "source_name": row.get("source") or "KJPL",
                    "source_file": city_csv.name,
                })

    candidates.sort(key=lambda c: (c["observed_at"], c["product_id"]))
    return candidates, rejected


_MANIFEST_PRODUCT_SPECS: dict[str, dict[str, Any]] = {
    "MJDTA_GOLD_22K": {
        "metal": "GOLD",
        "purity": 0.9160,
        "unit": "1g",
        "rate_type": "MJDTA_BENCHMARK",
        "currency": "INR",
        "source_product_id": "MJDTA_GOLD",
        "raw_source_name": "MJDTA GOLD (Without GST) [Archive]",
    },
    "MJDTA_SILVER": {
        "metal": "SILVER",
        "purity": 0.9990,
        "unit": "1g",
        "rate_type": "MJDTA_BENCHMARK",
        "currency": "INR",
        "source_product_id": "2",
        "raw_source_name": "MJDTA SILVER (Without GST) [Archive]",
    },
}


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def compute_manifest_checksum(manifest_data: dict[str, Any]) -> str:
    """
    Compute canonical SHA-256 checksum over all manifest fields except `content_sha256`.
    Uses deterministic JSON serialization (`sort_keys=True`, `separators=(',', ':')`).
    To regenerate intentionally after an approved manifest change, call `build_manifest_payload(...)`
    or `python scripts/backfill_historical_archives.py --write-manifest <path>`.
    """
    payload = {k: v for k, v in manifest_data.items() if k != "content_sha256"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_manifest_payload(
    candidates: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    *,
    manifest_version: str = "P0.22",
) -> dict[str, Any]:
    """Build a checksummed manifest dictionary from validated archive candidates."""
    payload: dict[str, Any] = {
        "manifest_version": manifest_version,
        "total_candidates": len(candidates),
        "excluded_count": len(rejected),
        "items": [
            {
                "product_id": c["product_id"],
                "city_code": c["city_code"],
                "source_published_at": c["source_published_at"].isoformat() if c["source_published_at"] else None,
                "source_timestamp_precision": c["source_timestamp_precision"],
                "observed_at": c["observed_at"].isoformat(),
                "price": c["price"],
                "source_name": c["source_name"],
                "source_product_id": c["source_product_id"],
                "source_file": c["source_file"],
            }
            for c in candidates
        ],
    }
    payload["content_sha256"] = compute_manifest_checksum(payload)
    return payload


def validate_and_load_manifest(manifest_path: Path) -> list[dict[str, Any]]:
    """
    Strictly validate a reviewed JSON backfill manifest before any database operation.
    Verifies canonical `content_sha256` checksum, product/city/source metadata, timestamps,
    non-Sunday constraint, and duplicate signatures.
    """
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Manifest '{manifest_path}' must be a JSON object.")

    checksum = raw.get("content_sha256")
    if not isinstance(checksum, str) or not _SHA256_RE.fullmatch(checksum):
        raise ValueError(f"Manifest '{manifest_path}' missing or malformed 'content_sha256' (expected 64 lowercase hex chars).")
    expected_checksum = compute_manifest_checksum(raw)
    if checksum != expected_checksum:
        raise ValueError(
            f"Manifest '{manifest_path}' checksum mismatch: got {checksum}, expected {expected_checksum}."
        )

    items = raw.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError(f"Manifest '{manifest_path}' must contain a non-empty 'items' list.")

    validated: list[dict[str, Any]] = []
    seen_sigs: set[tuple[str, str, str, float]] = set()
    for idx, item in enumerate(items, start=1):
        pid = str(item.get("product_id") or "").strip()
        spec = _MANIFEST_PRODUCT_SPECS.get(pid)
        if not spec:
            raise ValueError(f"Manifest item {idx}: unsupported product_id '{pid}'.")

        city_code = str(item.get("city_code") or "").strip()
        if city_code != "CHENNAI":
            raise ValueError(f"Manifest item {idx}: unexpected city_code '{city_code}'.")

        obs_utc = _parse_iso_utc(item.get("observed_at"))
        pub_utc = _parse_iso_utc(item.get("source_published_at"))
        if obs_utc is None or pub_utc is None:
            raise ValueError(f"Manifest item {idx}: missing or invalid observed_at/source_published_at.")
        if pub_utc > obs_utc:
            raise ValueError(f"Manifest item {idx}: future source_published_at ({pub_utc}) > observed_at ({obs_utc}).")
        if obs_utc.astimezone(IST).weekday() == 6:
            raise ValueError(f"Manifest item {idx}: Sunday IST observation ({obs_utc.isoformat()}) excluded.")

        price = float(item.get("price") or 0)
        outcome = validate_bullion_observation(
            product_id=pid,
            metal=spec["metal"],
            currency=spec["currency"],
            unit=spec["unit"],
            weight_value=1.0,
            price=price,
            source_product_id=spec["source_product_id"],
            purity=spec["purity"],
        )
        if outcome.validation_status != "VALID":
            raise ValueError(f"Manifest item {idx}: validation failed ({outcome.validation_status}: {outcome.reason}).")

        src_name = str(item.get("source_name") or "").strip()
        src_prod_id = str(item.get("source_product_id") or "").strip()
        if src_name != "KJPL" or src_prod_id != spec["source_product_id"]:
            raise ValueError(f"Manifest item {idx}: source identity mismatch ({src_name}/{src_prod_id}).")

        sig = (city_code, pid, pub_utc.isoformat(), round(price, 2))
        if sig in seen_sigs:
            raise ValueError(f"Manifest item {idx}: duplicate signature {sig}.")
        seen_sigs.add(sig)

        validated.append({
            "city_code": city_code,
            "product_id": pid,
            "source_product_id": src_prod_id,
            "raw_source_name": spec["raw_source_name"],
            "metal": spec["metal"],
            "purity": spec["purity"],
            "unit": spec["unit"],
            "rate_type": spec["rate_type"],
            "currency": spec["currency"],
            "price": round(price, 2),
            "normalized_price_per_gram": outcome.normalized_price_per_gram,
            "product_weight_grams": outcome.product_weight_grams,
            "observed_at": obs_utc,
            "source_published_at": pub_utc,
            "source_timestamp_precision": str(item.get("source_timestamp_precision") or "CLOCK_ONLY"),
            "source_name": src_name,
            "source_file": str(item.get("source_file") or "kjpl_rates.csv"),
        })

    validated.sort(key=lambda c: (c["observed_at"], c["product_id"]))
    return validated


def run_backfill(
    database_url: str,
    *,
    execute: bool = False,
    allow_production_write: bool = False,
    kjpl_csv: Path = DEFAULT_KJPL_CSV,
    city_csv: Path = DEFAULT_CITY_CSV,
    manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Run dry-run deduplication or controlled backfill against a target database."""
    norm_url = database_url
    if norm_url.startswith("postgresql://"):
        norm_url = norm_url.replace("postgresql://", "postgresql+psycopg://", 1)

    if execute and not norm_url.startswith("sqlite") and not allow_production_write:
        raise RuntimeError("Refusing to write to non-SQLite database without --allow-production-write.")

    if manifest_path is not None:
        candidates = validate_and_load_manifest(manifest_path)
        rejected = []
    else:
        candidates, rejected = load_archive_candidates(kjpl_csv=kjpl_csv, city_csv=city_csv)
    eng = create_engine(norm_url)

    existing_keys: set[tuple[str, str, str]] = set()
    existing_pub_price_keys: set[tuple[str, str, str, float]] = set()
    has_provider_id = False

    with eng.connect() as conn:
        rows = conn.execute(text(
            "SELECT city_code, product_id, observed_at, source_published_at, price "
            "FROM bullion_rate_observations"
        )).fetchall()
        for city_code, pid, obs_at, pub_at, price in rows:
            obs_dt = obs_at if isinstance(obs_at, datetime) else _parse_iso_utc(str(obs_at))
            if obs_dt is not None:
                if obs_dt.tzinfo is None:
                    obs_dt = obs_dt.replace(tzinfo=timezone.utc)
                existing_keys.add((city_code, pid, obs_dt.astimezone(timezone.utc).isoformat()))
            if pub_at is not None:
                pub_dt = pub_at if isinstance(pub_at, datetime) else _parse_iso_utc(str(pub_at))
                if pub_dt is not None:
                    if pub_dt.tzinfo is None:
                        pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                    existing_pub_price_keys.add((city_code, pid, pub_dt.astimezone(timezone.utc).isoformat(), round(float(price), 2)))

        try:
            conn.execute(text("SELECT provider_id FROM bullion_rate_observations LIMIT 1"))
            has_provider_id = True
        except Exception:
            has_provider_id = False

    to_insert: list[dict[str, Any]] = []
    already_in_db = 0
    for c in candidates:
        obs_str = c["observed_at"].isoformat()
        pub_str = c["source_published_at"].isoformat() if c["source_published_at"] else None
        is_dup = (c["city_code"], c["product_id"], obs_str) in existing_keys
        if not is_dup and pub_str is not None:
            is_dup = (c["city_code"], c["product_id"], pub_str, c["price"]) in existing_pub_price_keys
        if is_dup:
            already_in_db += 1
        else:
            to_insert.append(c)

    inserted = 0
    if execute and to_insert:
        with Session(eng) as session:
            for c in to_insert:
                cols = [
                    "city_code", "product_id", "price", "currency", "unit", "rate_type",
                    "source_published_at", "observed_at", "source_name", "source_url",
                    "normalized_price_per_gram", "product_weight_grams", "source_product_id",
                    "raw_source_name", "validation_status", "freshness_status", "is_changed", "observation_kind",
                    "revision_number", "source_timestamp_precision",
                ]
                vals: dict[str, Any] = {
                    "city_code": c["city_code"],
                    "product_id": c["product_id"],
                    "price": float(c["price"]),
                    "currency": c["currency"],
                    "unit": c["unit"],
                    "rate_type": c["rate_type"],
                    "source_published_at": c["source_published_at"],
                    "observed_at": c["observed_at"],
                    "source_name": c["source_name"],
                    "source_url": "archive://" + c["source_file"],
                    "normalized_price_per_gram": float(c["normalized_price_per_gram"]) if c["normalized_price_per_gram"] is not None else None,
                    "product_weight_grams": float(c["product_weight_grams"]),
                    "source_product_id": c["source_product_id"],
                    "raw_source_name": c["raw_source_name"],
                    "validation_status": "VALID",
                    "freshness_status": "HISTORICAL",
                    "is_changed": True,
                    "observation_kind": "ORIGINAL",
                    "revision_number": 1,
                    "source_timestamp_precision": c["source_timestamp_precision"],
                }
                if has_provider_id:
                    cols.append("provider_id")
                    vals["provider_id"] = "kjpl"
                col_sql = ", ".join(cols)
                param_sql = ", ".join(f":{k}" for k in cols)
                session.execute(text(f"INSERT INTO bullion_rate_observations ({col_sql}) VALUES ({param_sql})"), vals)
                inserted += 1
            session.commit()

    by_product: dict[str, int] = {}
    for c in to_insert:
        by_product[c["product_id"]] = by_product.get(c["product_id"], 0) + 1

    return {
        "mode": "EXECUTE" if execute else "DRY_RUN",
        "has_provider_id_column": has_provider_id,
        "valid_candidates": len(candidates),
        "rejected_archive_rows": len(rejected),
        "already_in_db_duplicates": already_in_db,
        "ready_to_insert": len(to_insert),
        "inserted_count": inserted,
        "ready_by_product": by_product,
        "earliest_candidate": to_insert[0]["observed_at"].isoformat() if to_insert else None,
        "latest_candidate": to_insert[-1]["observed_at"].isoformat() if to_insert else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Safe KJPL Historical Archive Backfill")
    parser.add_argument("--execute", action="store_true", help="Perform inserts (default is read-only dry-run)")
    parser.add_argument("--allow-production-write", action="store_true", help="Required for non-SQLite writes")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL", ""), help="Target DB URL")
    parser.add_argument("--manifest", default="", help="Optional reviewed JSON manifest path")
    args = parser.parse_args()

    db_url = args.database_url
    if not db_url:
        from dotenv import load_dotenv
        load_dotenv(PROJECT_ROOT / ".env.local")
        db_url = os.environ.get("DATABASE_URL", "")
    if not db_url:
        print("ERROR: DATABASE_URL is required.", file=sys.stderr)
        return 1

    manifest_arg = Path(args.manifest) if args.manifest else None
    report = run_backfill(
        db_url,
        execute=args.execute,
        allow_production_write=args.allow_production_write,
        manifest_path=manifest_arg,
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
