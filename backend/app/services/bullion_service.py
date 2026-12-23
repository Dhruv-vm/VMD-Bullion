from __future__ import annotations

import csv
import logging
import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo
from sqlalchemy import select, desc, func, or_
from sqlalchemy.orm import Session

from app.db.session import SessionLocal, ENVIRONMENT, IS_POSTGRES, check_database_health
from app.models.bullion import (
    BullionCity,
    BullionProduct,
    BullionRateObservation,
    BullionLatestRate,
    CollectorRun,
    DataSourceStatus,
)
from app.services.data_service import (
    get_latest_market_from_csv,
    get_freshness_details,
    get_market_trading_status,
    TROY_OUNCE_GRAMS,
)
from app.services.kjpl.live_rate_service import apply_live_updates, live_city_cache, is_non_persistent_city_feed

IST = ZoneInfo("Asia/Kolkata")
logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
CITY_RATES_CSV = Path(os.environ.get("VMD_CITY_RATES_CSV", str(PROJECT_ROOT / "data/kjpl/city_rates.csv")))

MANDATORY_CITIES = [
    {"city_code": "CHENNAI", "display_name": "Chennai", "state": "Tamil Nadu", "sort_order": 1, "is_default": True},
    {"city_code": "BENGALURU", "display_name": "Bengaluru", "state": "Karnataka", "sort_order": 2, "is_default": False},
    {"city_code": "MUMBAI", "display_name": "Mumbai", "state": "Maharashtra", "sort_order": 3, "is_default": False},
    {"city_code": "COIMBATORE", "display_name": "Coimbatore", "state": "Tamil Nadu", "sort_order": 4, "is_default": False},
    {"city_code": "HYDERABAD", "display_name": "Hyderabad", "state": "Telangana", "sort_order": 5, "is_default": False},
    {"city_code": "ALL_INDIA", "display_name": "National", "state": "All India", "sort_order": 6, "is_default": False},
]


def normalize_city_code(city_input: str) -> str:
    c = city_input.strip().upper()
    if c in ("BANGALORE", "BLR"):
        return "BENGALURU"
    if c in ("MAA", "MADRAS"):
        return "CHENNAI"
    if c in ("BOM", "BOMBAY"):
        return "MUMBAI"
    if c in ("CJB",):
        return "COIMBATORE"
    if c in ("HYD",):
        return "HYDERABAD"
    if c in ("ALL", "NATIONAL", "ALL_INDIA", "ALL-INDIA"):
        return "ALL_INDIA"
    return c


def _format_pub_time_ist(pub_dt: datetime | None) -> str:
    if not pub_dt:
        return "Unverified"
    dt_ist = pub_dt.replace(tzinfo=timezone.utc).astimezone(IST) if pub_dt.tzinfo is None else pub_dt.astimezone(IST)
    return dt_ist.strftime("%d %b %I:%M %p IST")


def _serialize_latest_rate(
    rate_obj: BullionLatestRate,
    prod_obj: BullionProduct,
    city_obj: BullionCity,
    *,
    market_status_str: str | None = None,
    source_unavailable: bool = False,
) -> dict[str, Any]:
    latest_price = float(rate_obj.latest_price)
    if rate_obj.normalized_price_per_gram is not None:
        per_gram = float(rate_obj.normalized_price_per_gram)
    elif rate_obj.currency == "INR" and float(rate_obj.product_weight_grams or 1.0) > 0:
        per_gram = round(latest_price / float(rate_obj.product_weight_grams or 1.0), 2)
    else:
        per_gram = None

    fresh_ref = rate_obj.source_published_at or rate_obj.last_collected_at
    freshness = get_freshness_details(
        fresh_ref,
        rate_type=rate_obj.rate_type,
        market_status_override=market_status_str,
        source_unavailable=source_unavailable,
    )

    return {
        "provider_id": getattr(rate_obj, "provider_id", "kjpl") or "kjpl",
        "city_code": city_obj.city_code,
        "city_display_name": city_obj.display_name,
        "product_id": prod_obj.product_id,
        "product_name": prod_obj.product_name,
        "metal": prod_obj.metal,
        "purity": float(prod_obj.purity),
        "weight": float(prod_obj.weight),
        "product_weight_grams": float(rate_obj.product_weight_grams or 1.0),
        "unit": rate_obj.unit,
        "rate_type": rate_obj.rate_type,
        "latest_price": latest_price,
        "is_active": prod_obj.is_active,
        "is_legacy_alias": prod_obj.product_id in ("MJDTA_GOLD_24K", "MJDTA_GOLD_24K_GST"),
        "deprecation_notice": (
            "Legacy product identifier. MJDTA quotes 22CT (916) jewellery gold. "
            "Use canonical MJDTA_GOLD_22K for observed quote, or DERIVED_MJDTA_GOLD_24K for derived 24K retail parity."
            if prod_obj.product_id in ("MJDTA_GOLD_24K", "MJDTA_GOLD_24K_GST")
            else None
        ),
        "buy_price": float(rate_obj.buy_price) if rate_obj.buy_price is not None else None,
        "previous_price": float(rate_obj.previous_price) if rate_obj.previous_price is not None else None,
        "change_inr": float(rate_obj.change_inr),
        "change_pct": float(rate_obj.change_pct),
        "per_gram_price": per_gram,
        "currency": rate_obj.currency,
        "source_product_id": rate_obj.source_product_id or prod_obj.source_product_id,
        "validation_status": rate_obj.validation_status,
        "source_published_at": rate_obj.source_published_at.isoformat() if rate_obj.source_published_at else None,
        "source_updated_time": _format_pub_time_ist(rate_obj.source_published_at),
        "observed_at": (
            rate_obj.last_collected_at.isoformat()
            if rate_obj.last_collected_at
            else (rate_obj.source_published_at.isoformat() if rate_obj.source_published_at else None)
        ),
        "last_collected_at": rate_obj.last_collected_at.isoformat() if rate_obj.last_collected_at else None,
        "last_verified_at": rate_obj.last_verified_at.isoformat() if rate_obj.last_verified_at else None,
        "freshness": freshness["status"],
        "age_hours": freshness["age_hours"],
        "age_seconds": freshness["age_seconds"],
        "age_display": freshness["age_display"],
        "source_url": rate_obj.source_url,
    }


def get_all_cities(db: Session | None = None) -> list[dict[str, Any]]:
    own = False
    if db is None:
        db = SessionLocal()
        own = True
    try:
        results = db.execute(select(BullionCity).order_by(BullionCity.sort_order)).scalars().all()
        if results:
            return [
                {
                    "city_code": c.city_code,
                    "display_name": c.display_name,
                    "state": c.state,
                    "is_active": c.is_active,
                    "sort_order": c.sort_order,
                    "is_default": (c.city_code == "CHENNAI"),
                }
                for c in results
            ]
    except Exception:
        if ENVIRONMENT == "production":
            raise
    finally:
        if own:
            db.close()

    return MANDATORY_CITIES


def _read_latest_rates_from_csv() -> list[dict[str, Any]]:
    """Local dev CSV fallback only. Strictly disabled when ENVIRONMENT=production."""
    if ENVIRONMENT == "production" or not CITY_RATES_CSV.exists():
        return []

    latest_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    with CITY_RATES_CSV.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            latest_by_key[(row["city_code"], row["product_id"])] = row

    items: list[dict[str, Any]] = []
    for (city, prod), row in latest_by_key.items():
        price = float(row["price"])
        weight = float(row.get("weight", 1.0))
        unit = row.get("unit", "1g")
        wg = 100.0 if unit == "100g" and weight == 100.0 else (1000.0 if unit == "1kg" and weight == 1.0 else weight)
        per_gram = round(price / wg, 2) if wg > 0 else price
        obs_dt = datetime.fromisoformat(row["observed_at"])
        rate_type = row.get("rate_type", "RETAIL")
        freshness = get_freshness_details(obs_dt, rate_type=rate_type)

        items.append({
            "provider_id": "kjpl",
            "city_code": city,
            "city_display_name": row.get("city_display_name", city),
            "product_id": prod,
            "product_name": row.get("product_name", prod),
            "metal": row.get("metal", "GOLD"),
            "purity": float(row.get("purity", 0.999)),
            "weight": weight,
            "product_weight_grams": wg,
            "unit": unit,
            "rate_type": rate_type,
            "latest_price": price,
            "buy_price": None,
            "previous_price": price,
            "change_inr": 0.0,
            "change_pct": 0.0,
            "per_gram_price": per_gram,
            "currency": row.get("currency", "INR"),
            "validation_status": "VALID",
            "source_published_at": None,
            "source_updated_time": row.get("published_time", "N/A"),
            "observed_at": obs_dt.isoformat(),
            "last_verified_at": obs_dt.isoformat(),
            "freshness": freshness["status"],
            "age_hours": freshness["age_hours"],
            "age_seconds": freshness["age_seconds"],
            "age_display": freshness["age_display"],
            "source_url": "http://www.kjpl.in/",
        })
    return items


def get_latest_city_rates(
    city_code: str | None = None,
    metal: str | None = None,
    include_deprecated: bool = False,
    provider_id: str | None = None,
    db: Session | None = None,
) -> list[dict[str, Any]]:
    own = False
    if db is None:
        db = SessionLocal()
        own = True

    trading_status = get_market_trading_status()
    indian_mkt_status = trading_status.get("indian_physical_market")

    result_items: list[dict[str, Any]] = []

    try:
        stmt = (
            select(BullionLatestRate, BullionProduct, BullionCity)
            .join(BullionProduct, BullionLatestRate.product_id == BullionProduct.product_id)
            .join(BullionCity, BullionLatestRate.city_code == BullionCity.city_code)
            .where(BullionLatestRate.validation_status.in_(["VALID", "SUSPECT"]))
            .order_by(BullionCity.sort_order, BullionProduct.metal, BullionProduct.product_name)
        )
        if not include_deprecated:
            stmt = stmt.where(BullionProduct.is_active.is_(True))
        if city_code:
            stmt = stmt.where(BullionLatestRate.city_code == normalize_city_code(city_code))
        if metal:
            stmt = stmt.where(BullionProduct.metal == metal.upper())
        if provider_id:
            stmt = stmt.where(func.lower(BullionLatestRate.provider_id) == provider_id.lower().strip())

        rows = db.execute(stmt).all()
        if rows:
            # Check source health flags
            sources = {
                s.source_name: s.current_status
                for s in db.execute(select(DataSourceStatus)).scalars().all()
            }
            result_items = [
                _serialize_latest_rate(
                    rate_obj,
                    prod_obj,
                    city_obj,
                    market_status_str=indian_mkt_status if indian_mkt_status == "SUNDAY_CLOSED" else None,
                    source_unavailable=(
                        sources.get("KJPL_MJDTA" if rate_obj.rate_type == "MJDTA_BENCHMARK" else "KJPL_LIVE") == "DOWN"
                    ),
                )
                for rate_obj, prod_obj, city_obj in rows
            ]
    except Exception as exc:
        db.rollback()
        logger.warning("Error querying BullionLatestRate with provider_id: %s. Attempting legacy schema query.", exc)
        try:
            from sqlalchemy import text as sa_text
            from types import SimpleNamespace
            where_clauses = ["r.validation_status IN ('VALID', 'SUSPECT')"]
            params: dict[str, Any] = {}
            if not include_deprecated:
                where_clauses.append("p.is_active = TRUE")
            if city_code:
                where_clauses.append("r.city_code = :city")
                params["city"] = normalize_city_code(city_code)
            if metal:
                where_clauses.append("p.metal = :metal")
                params["metal"] = metal.upper()
            where_sql = " AND ".join(where_clauses)
            legacy_sql = sa_text(f"""
                SELECT r.id, r.city_code, r.product_id, r.latest_price, r.buy_price, r.previous_price,
                       r.change_inr, r.change_pct, r.normalized_price_per_gram, r.product_weight_grams,
                       r.currency, r.unit, r.rate_type, r.source_product_id, r.validation_status,
                       r.source_published_at, r.last_collected_at, r.last_verified_at, r.freshness_status, r.source_url,
                       p.product_name, p.metal, p.purity, p.weight, p.is_active, p.source_product_id as p_source_product_id,
                       c.display_name, c.sort_order
                FROM bullion_latest_rates r
                JOIN bullion_products p ON r.product_id = p.product_id
                JOIN bullion_cities c ON r.city_code = c.city_code
                WHERE {where_sql}
                ORDER BY c.sort_order, p.metal, p.product_name
            """)
            raw_rows = db.execute(legacy_sql, params).mappings().all()
            if raw_rows:
                sources = {
                    s.source_name: s.current_status
                    for s in db.execute(select(DataSourceStatus)).scalars().all()
                }
                result_items = []
                for r in raw_rows:
                    rate_obj = SimpleNamespace(
                        id=r["id"],
                        city_code=r["city_code"],
                        product_id=r["product_id"],
                        latest_price=r["latest_price"],
                        buy_price=r["buy_price"],
                        previous_price=r["previous_price"],
                        change_inr=r["change_inr"],
                        change_pct=r["change_pct"],
                        normalized_price_per_gram=r["normalized_price_per_gram"],
                        product_weight_grams=r["product_weight_grams"],
                        currency=r["currency"],
                        unit=r["unit"],
                        rate_type=r["rate_type"],
                        source_product_id=r["source_product_id"],
                        validation_status=r["validation_status"],
                        source_published_at=r["source_published_at"],
                        last_collected_at=r["last_collected_at"],
                        last_verified_at=r["last_verified_at"],
                        freshness_status=r["freshness_status"],
                        source_url=r["source_url"],
                        provider_id="kjpl",
                    )
                    prod_obj = SimpleNamespace(
                        product_id=r["product_id"],
                        product_name=r["product_name"],
                        metal=r["metal"],
                        purity=r["purity"],
                        weight=r["weight"],
                        is_active=r["is_active"],
                        source_product_id=r["p_source_product_id"],
                    )
                    city_obj = SimpleNamespace(
                        city_code=r["city_code"],
                        display_name=r["display_name"],
                        sort_order=r["sort_order"],
                    )
                    result_items.append(
                        _serialize_latest_rate(
                            rate_obj,
                            prod_obj,
                            city_obj,
                            market_status_str=indian_mkt_status if indian_mkt_status == "SUNDAY_CLOSED" else None,
                            source_unavailable=(
                                sources.get("KJPL_MJDTA" if rate_obj.rate_type == "MJDTA_BENCHMARK" else "KJPL_LIVE") == "DOWN"
                            ),
                        )
                    )
        except Exception as f_exc:
            logger.error("Legacy schema fallback also failed: %s", f_exc)
            if ENVIRONMENT == "production":
                raise

    finally:
        if own:
            db.close()

    # Local dev CSV fallback if database has no rates (prior to overlaying in-memory city cache)
    if not result_items and ENVIRONMENT != "production":
        csv_rates = _read_latest_rates_from_csv()
        if city_code:
            norm = normalize_city_code(city_code)
            csv_rates = [r for r in csv_rates if r["city_code"] == norm]
        if metal:
            csv_rates = [r for r in csv_rates if r["metal"] == metal.upper()]
        if provider_id:
            csv_rates = [r for r in csv_rates if r.get("provider_id", "kjpl") == provider_id.lower().strip()]
        result_items = csv_rates

    # Overlay / merge in-memory cached rates for the five non-persistent city feeds (IDs 48-52)
    cached_cities = live_city_cache.get_all_rates()
    if cached_cities:
        cached_by_city = {c["city_code"]: c for c in cached_cities}
        seen_cities: set[str] = set()
        merged_items: list[dict[str, Any]] = []
        for item in result_items:
            c_code = item["city_code"]
            p_id = item["product_id"]
            sp_id = str(item.get("source_product_id") or "")
            if is_non_persistent_city_feed(sp_id, c_code, p_id) and c_code in cached_by_city:
                merged_items.append(cached_by_city[c_code])
                seen_cities.add(c_code)
            else:
                merged_items.append(item)

        # Append any cached city not present in DB results
        for c_code, cached_item in cached_by_city.items():
            if c_code not in seen_cities:
                match_city = (not city_code or normalize_city_code(city_code) == c_code)
                match_metal = (not metal or metal.upper() == cached_item.get("metal", "GOLD"))
                if match_city and match_metal:
                    merged_items.append(cached_item)

        result_items = merged_items

    return result_items


def get_city_comparison(all_rates: list[dict[str, Any]] | None = None, db: Session | None = None) -> dict[str, Any]:
    """
    Produce verified 5-city comparative matrix for comparable 999 gold city products (`GOLD_100G_999`).
    Compares on normalized INR/gram basis and preserves exact source timestamps and freshness per city.
    """
    if all_rates is None:
        all_rates = get_latest_city_rates(db=db)

    target_cities = ["CHENNAI", "BENGALURU", "MUMBAI", "COIMBATORE", "HYDERABAD"]
    city_map: dict[str, dict[str, Any]] = {}
    source_id_by_city = {
        "CHENNAI": "48",
        "BENGALURU": "49",
        "MUMBAI": "50",
        "COIMBATORE": "51",
        "HYDERABAD": "52",
    }
    for r in all_rates:
        if (
            r["product_id"] == "GOLD_100G_999"
            and r["city_code"] in target_cities
            and r.get("validation_status") != "QUARANTINED"
            and r.get("per_gram_price")
            and 5000.0 <= float(r["per_gram_price"]) <= 50000.0
        ):
            city_map[r["city_code"]] = r

    chennai_entry = city_map.get("CHENNAI")
    chennai_per_gram = float(chennai_entry["per_gram_price"]) if (chennai_entry and chennai_entry.get("per_gram_price")) else 0.0

    comparison_items: list[dict[str, Any]] = []
    for code in target_cities:
        entry = city_map.get(code)
        if entry and entry.get("per_gram_price"):
            per_gram = float(entry["per_gram_price"])
            diff_inr = round(per_gram - chennai_per_gram, 2) if chennai_per_gram > 0 else 0.0
            diff_pct = round((diff_inr / chennai_per_gram) * 100, 3) if chennai_per_gram > 0 else 0.0
            diff_bps = round((diff_inr / chennai_per_gram) * 10000, 1) if chennai_per_gram > 0 else 0.0
            comparison_items.append({
                "city_code": code,
                "city_display_name": entry["city_display_name"],
                "product_id": entry["product_id"],
                "source_product_id": entry.get("source_product_id") or source_id_by_city[code],
                "purity": entry["purity"],
                "unit": entry["unit"],
                "total_price_100g": round(per_gram * 100.0, 2),
                "per_gram_price": per_gram,
                "spread_vs_chennai_inr": diff_inr,
                "spread_vs_chennai_pct": diff_pct,
                "spread_vs_chennai_bps": diff_bps,
                "is_baseline": (code == "CHENNAI"),
                "validation_status": entry.get("validation_status", "VALID"),
                "source_published_at": entry.get("source_published_at"),
                "source_updated_time": entry["source_updated_time"],
                "observed_at": entry["observed_at"],
                "last_verified_at": entry["last_verified_at"],
                "freshness": entry["freshness"],
            })
        else:
            display_name = next((c["display_name"] for c in MANDATORY_CITIES if c["city_code"] == code), code)
            comparison_items.append({
                "city_code": code,
                "city_display_name": display_name,
                "product_id": "GOLD_100G_999",
                "source_product_id": source_id_by_city[code],
                "purity": 0.999,
                "unit": "1g",
                "total_price_100g": None,
                "per_gram_price": None,
                "spread_vs_chennai_inr": None,
                "spread_vs_chennai_pct": None,
                "spread_vs_chennai_bps": None,
                "is_baseline": (code == "CHENNAI"),
                "validation_status": "SOURCE_UNAVAILABLE",
                "source_published_at": None,
                "source_updated_time": "Unavailable",
                "observed_at": None,
                "last_verified_at": None,
                "freshness": "SOURCE_UNAVAILABLE",
            })

    return {
        "benchmark_city": "CHENNAI",
        "benchmark_per_gram": chennai_per_gram,
        "product_id": "GOLD_100G_999",
        "product_name": "KJPL Gold 100 GMS 999 City Benchmark (IDs 48-52, Quoted INR/1g; 100g Display Equiv)",
        "cities": comparison_items,
        "calculated_at": datetime.now(timezone.utc).isoformat(),
    }


def get_bullion_summary(all_rates: list[dict[str, Any]] | None = None, db: Session | None = None) -> dict[str, Any]:
    """
    Top-level VMD Bullion summary strictly from KJPL verified rates.
    Uses KJPL Type 1/2 benchmarks only; never substitutes external Yahoo/MCX APIs or outdated hardcoded duty %s.
    P0.1 Remediation: Canonical MJDTA 22K (0.9160) + mathematically derived 24K retail equivalent.
    """
    if all_rates is None:
        all_rates = get_latest_city_rates(db=db)

    chennai_mjdta_22k = next(
        (r for r in all_rates if r["city_code"] == "CHENNAI" and r["product_id"] == "MJDTA_GOLD_22K"),
        None,
    ) or next(
        (r for r in all_rates if r["city_code"] == "CHENNAI" and r["product_id"] == "MJDTA_GOLD_24K"),
        None,
    )

    chennai_mjdta_22k_gst = next(
        (r for r in all_rates if r["city_code"] == "CHENNAI" and r["product_id"] == "MJDTA_GOLD_22K_GST"),
        None,
    ) or next(
        (r for r in all_rates if r["city_code"] == "CHENNAI" and r["product_id"] == "MJDTA_GOLD_24K_GST"),
        None,
    )

    silver_bench = next((r for r in all_rates if r["product_id"] == "MJDTA_SILVER"), None)
    silver_bench_gst = next((r for r in all_rates if r["product_id"] == "MJDTA_SILVER_GST"), None)
    wholesale_1kg = next((r for r in all_rates if r["product_id"] == "GOLD_1KG_9999"), None)

    spot_gold = next((r for r in all_rates if r["product_id"] == "KJPL_SPOT_GOLD_USD"), None)
    spot_silver = next((r for r in all_rates if r["product_id"] == "KJPL_SPOT_SILVER_USD"), None)
    spot_inr = next((r for r in all_rates if r["product_id"] == "KJPL_SPOT_USDINR"), None)
    mcx_gold_contract = next((r for r in all_rates if r["product_id"] == "KJPL_GOLDDEC_INR_10G"), None)
    mcx_silver_contract = next((r for r in all_rates if r["product_id"] == "KJPL_SILVERDEC_INR_1KG"), None)
    lbma_gold_am = next((r for r in all_rates if r["product_id"] == "LBMA_GOLD_AM_USD"), None)
    lbma_gold_pm = next((r for r in all_rates if r["product_id"] == "LBMA_GOLD_PM_USD"), None)
    lbma_silver = next((r for r in all_rates if r["product_id"] == "LBMA_SILVER_USD"), None)

    # Derived 24K retail equivalent from canonical 22K (IS 1417:2019 fineness 0.9160)
    derived_gold_24k = None
    if chennai_mjdta_22k and chennai_mjdta_22k.get("latest_price"):
        p22k = Decimal(str(chennai_mjdta_22k["latest_price"]))
        p24k_derived = round(float(p22k / Decimal("0.9160")), 2)
        chg_inr = chennai_mjdta_22k.get("change_inr")
        p24k_chg = round(float(Decimal(str(chg_inr)) / Decimal("0.9160")), 2) if chg_inr is not None else 0.0
        derived_gold_24k = {
            "product_id": "DERIVED_MJDTA_GOLD_24K",
            "product_name": "Derived 24K Retail Equivalent (from 22K @ 0.9160)",
            "city_code": "CHENNAI",
            "city_display_name": "Chennai",
            "metal": "GOLD",
            "purity": 0.9990,
            "unit": "1g",
            "latest_price": p24k_derived,
            "per_gram_price": p24k_derived,
            "change_inr": p24k_chg,
            "change_pct": chennai_mjdta_22k.get("change_pct", 0.0),
            "source_published_at": chennai_mjdta_22k.get("source_published_at"),
            "source_updated_time": chennai_mjdta_22k.get("source_updated_time"),
            "freshness": chennai_mjdta_22k.get("freshness", "UNKNOWN"),
            "is_derived": True,
            "derivation_formula": "MJDTA_GOLD_22K / Decimal('0.9160')",
            "derivation_standard": "BIS IS 1417:2019 (916 Fineness)",
            "warning": "Synthetically derived retail benchmark; not an observed retail quote.",
        }

    # Backward-compatible legacy alias for benchmark_gold_24k
    legacy_benchmark_gold_24k = dict(derived_gold_24k) if derived_gold_24k else None
    if legacy_benchmark_gold_24k:
        legacy_benchmark_gold_24k["legacy_alias"] = True
        legacy_benchmark_gold_24k["deprecation_notice"] = (
            "MJDTA quotes 22CT (916) jewellery gold. Use benchmark_gold_22k for observed quote or derived_gold_24k for 24K retail parity."
        )

    target_cities = ["CHENNAI", "BENGALURU", "MUMBAI", "COIMBATORE", "HYDERABAD"]
    city_tape = []
    for c in target_cities:
        entry = next(
            (
                r for r in all_rates
                if r["city_code"] == c
                and r["product_id"] == "GOLD_100G_999"
                and r.get("validation_status") != "QUARANTINED"
                and r.get("per_gram_price")
                and 5000.0 <= float(r["per_gram_price"]) <= 50000.0
            ),
            None,
        )
        if entry and entry.get("per_gram_price"):
            pg = float(entry["per_gram_price"])
            city_tape.append({
                "city_code": entry["city_code"],
                "city_name": entry["city_display_name"],
                "source_product_id": entry.get("source_product_id"),
                "unit": entry.get("unit", "1g"),
                "price_100g": round(pg * 100.0, 2),
                "per_gram": pg,
                "change_inr": entry["change_inr"],
                "change_pct": entry["change_pct"],
                "validation_status": entry.get("validation_status", "VALID"),
                "source_published_at": entry.get("source_published_at"),
                "source_updated_time": entry["source_updated_time"],
                "freshness": entry["freshness"],
            })

    parity_info = None
    if spot_gold and spot_inr:
        xau = float(spot_gold["latest_price"])
        usdinr = float(spot_inr["latest_price"])
        xag = float(spot_silver["latest_price"]) if spot_silver else None
        raw_spot_inr_g = round((xau * usdinr) / TROY_OUNCE_GRAMS, 2)
        raw_spot_with_gst = round(raw_spot_inr_g * 1.03, 2)

        # Derived 24K Retail vs Spot (Like-for-like pure gold comparison)
        derived_24k_p = derived_gold_24k["latest_price"] if derived_gold_24k else None
        retail_vs_spot_inr = round(derived_24k_p - raw_spot_inr_g, 2) if (derived_24k_p and raw_spot_inr_g > 0) else None
        retail_vs_spot_pct = round((retail_vs_spot_inr / raw_spot_inr_g) * 100, 2) if (retail_vs_spot_inr is not None and raw_spot_inr_g > 0) else None

        # Wholesale 1KG 99.99 Bar vs Spot (Institutional bar comparison)
        wholesale_p = float(wholesale_1kg["latest_price"]) if (wholesale_1kg and wholesale_1kg.get("latest_price")) else None
        wholesale_vs_spot_inr = round(wholesale_p - raw_spot_inr_g, 2) if (wholesale_p and raw_spot_inr_g > 0) else None
        wholesale_vs_spot_pct = round((wholesale_vs_spot_inr / raw_spot_inr_g) * 100, 2) if (wholesale_vs_spot_inr is not None and raw_spot_inr_g > 0) else None

        # Observed 22K Retail Quote
        obs_22k_p = chennai_mjdta_22k["per_gram_price"] if chennai_mjdta_22k else None

        parity_info = {
            "source": "KJPL Live Feed (SPOT-GOLD / SPOT-SILVER / SPOT-INR)",
            "xauusd": xau,
            "xagusd": xag,
            "usdinr": usdinr,
            "raw_spot_inr_per_gram": raw_spot_inr_g,
            "raw_spot_with_gst_per_gram": raw_spot_with_gst,
            "domestic_vs_spot_spread_inr": retail_vs_spot_inr,
            "domestic_vs_spot_spread_pct": retail_vs_spot_pct,
            "derived_retail_parity_spread_inr": retail_vs_spot_inr,
            "derived_retail_parity_spread_pct": retail_vs_spot_pct,
            "wholesale_vs_spot_spread_inr": wholesale_vs_spot_inr,
            "wholesale_vs_spot_spread_pct": wholesale_vs_spot_pct,
            "observed_mjdta_22k_rate": obs_22k_p,
            "market_freshness": spot_gold["freshness"],
            "note": "Derived retail parity and wholesale spreads compare equivalent 24K fineness against international spot conversion.",
        }

    primary_benchmark = chennai_mjdta_22k or legacy_benchmark_gold_24k

    # Determine explicit system status across the 5 canonical states:
    # 'Connected', 'Warming up', 'Reconnecting', 'Stale', 'Unavailable'
    system_status = "Unavailable"
    if primary_benchmark:
        p_fresh = (primary_benchmark.get("freshness") or "UNKNOWN").upper()
        if p_fresh in ("LIVE", "FRESH"):
            system_status = "Connected"
        elif p_fresh == "WARMING_UP":
            system_status = "Warming up"
        elif p_fresh == "RECONNECTING" or primary_benchmark.get("source_unavailable"):
            system_status = "Reconnecting"
        elif p_fresh in ("STALE", "DELAYED", "MARKET_CLOSED"):
            system_status = "Stale"
        elif p_fresh in ("SOURCE_UNAVAILABLE", "UNAVAILABLE"):
            system_status = "Unavailable"
        else:
            system_status = "Stale"
    else:
        from app.services.kjpl.live_rate_service import live_city_cache
        if not live_city_cache.is_warm():
            system_status = "Warming up"
        else:
            system_status = "Unavailable"

    last_obs_iso = None
    last_obs_ist = None
    last_obs_age = None
    if primary_benchmark:
        last_obs_iso = primary_benchmark.get("source_published_at") or primary_benchmark.get("observed_at")
        last_obs_ist = primary_benchmark.get("source_updated_time")
        last_obs_age = primary_benchmark.get("age_display")

    return {
        "terminal_title": "VMD Bullion Intelligence Terminal",
        "default_city": "CHENNAI",
        "data_source": "KJPL Exclusive",
        "trading_status": get_market_trading_status(),
        "system_status": system_status,
        "last_successful_observation": {
            "source": "KJPL (MJDTA Benchmark)",
            "product_id": primary_benchmark.get("product_id") if primary_benchmark else None,
            "published_at": primary_benchmark.get("source_published_at") if primary_benchmark else None,
            "observed_at": primary_benchmark.get("observed_at") if primary_benchmark else None,
            "last_collected_at": primary_benchmark.get("last_collected_at") if primary_benchmark else None,
            "updated_time_ist": last_obs_ist or "Unavailable",
            "age_display": last_obs_age or "N/A",
            "freshness": primary_benchmark.get("freshness") if primary_benchmark else "UNAVAILABLE",
            "system_status": system_status,
        },
        "last_successful_update_ist": last_obs_ist or "Unavailable",
        "benchmark_gold_22k": chennai_mjdta_22k,
        "benchmark_gold_22k_gst": chennai_mjdta_22k_gst,
        "derived_gold_24k": derived_gold_24k,
        "benchmark_gold_24k": legacy_benchmark_gold_24k,
        "benchmark_gold_24k_gst": chennai_mjdta_22k_gst,
        "benchmark_silver": silver_bench,
        "benchmark_silver_gst": silver_bench_gst,
        "wholesale_gold_1kg": wholesale_1kg,
        "kjpl_live_terminal": {
            "spot_gold_usd": spot_gold,
            "spot_silver_usd": spot_silver,
            "spot_usdinr": spot_inr,
            "gold_contract_10g": mcx_gold_contract,
            "silver_contract_1kg": mcx_silver_contract,
            "lbma_gold_am_usd": lbma_gold_am,
            "lbma_gold_pm_usd": lbma_gold_pm,
            "lbma_silver_usd": lbma_silver,
        },
        "city_tape": city_tape,
        "parity": parity_info,
        "server_time_utc": datetime.now(timezone.utc).isoformat(),
        "server_time_ist": datetime.now(IST).strftime("%Y-%m-%d %I:%M:%S %p IST"),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "timestamp_ist": datetime.now(IST).strftime("%Y-%m-%d %I:%M:%S %p IST"),
    }


def get_bullion_history(
    city_code: str | None = None,
    product_id: str | None = None,
    limit: int = 100,
    offset: int = 0,
    include_quarantined: bool = False,
    db: Session | None = None,
) -> list[dict[str, Any]]:
    """Retrieve historical observations strictly excluding QUARANTINED/INVALIDATED rows by default."""
    own = False
    if db is None:
        db = SessionLocal()
        own = True

    try:
        stmt = select(BullionRateObservation).order_by(desc(BullionRateObservation.observed_at))
        if not include_quarantined:
            stmt = stmt.where(BullionRateObservation.validation_status.in_(["VALID", "SUSPECT"]))
        if city_code:
            stmt = stmt.where(BullionRateObservation.city_code == normalize_city_code(city_code))
        if product_id:
            if product_id in ("MJDTA_GOLD_22K", "MJDTA_GOLD_24K"):
                stmt = stmt.where(BullionRateObservation.product_id.in_(["MJDTA_GOLD_22K", "MJDTA_GOLD_24K"]))
            elif product_id in ("MJDTA_GOLD_22K_GST", "MJDTA_GOLD_24K_GST"):
                stmt = stmt.where(BullionRateObservation.product_id.in_(["MJDTA_GOLD_22K_GST", "MJDTA_GOLD_24K_GST"]))
            else:
                stmt = stmt.where(BullionRateObservation.product_id == product_id)

        stmt = stmt.offset(offset).limit(min(limit, 1000))
        results = db.execute(stmt).scalars().all()
    except Exception as exc:
        db.rollback()
        logger.warning("Error querying BullionRateObservation with provider_id: %s. Attempting legacy query.", exc)
        try:
            from sqlalchemy import text as sa_text
            from types import SimpleNamespace
            where_clauses = []
            params: dict[str, Any] = {"limit": min(limit, 1000), "offset": offset}
            if not include_quarantined:
                where_clauses.append("validation_status IN ('VALID', 'SUSPECT')")
            if city_code:
                where_clauses.append("city_code = :city")
                params["city"] = normalize_city_code(city_code)
            if product_id:
                if product_id in ("MJDTA_GOLD_22K", "MJDTA_GOLD_24K"):
                    where_clauses.append("product_id IN ('MJDTA_GOLD_22K', 'MJDTA_GOLD_24K')")
                elif product_id in ("MJDTA_GOLD_22K_GST", "MJDTA_GOLD_24K_GST"):
                    where_clauses.append("product_id IN ('MJDTA_GOLD_22K_GST', 'MJDTA_GOLD_24K_GST')")
                else:
                    where_clauses.append("product_id = :prod")
                    params["prod"] = product_id
            where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
            legacy_sql = sa_text(f"""
                SELECT id, city_code, product_id, price, buy_price, currency, rate_type, unit,
                       source_name, source_product_id, raw_source_name, product_weight_grams,
                       original_price, original_unit, normalized_price_per_gram, source_url,
                       source_published_at, observed_at, validation_status, is_changed, freshness_status
                FROM bullion_rate_observations
                {where_sql}
                ORDER BY observed_at DESC
                LIMIT :limit OFFSET :offset
            """)
            raw_rows = db.execute(legacy_sql, params).mappings().all()
            results = [SimpleNamespace(**r, provider_id=None) for r in raw_rows]
        except Exception as f_exc:
            logger.error("Legacy observation fallback query also failed: %s", f_exc)
            results = []

    try:
        if results:
            out = []
            for obs in results:
                is_legacy = obs.product_id in ("MJDTA_GOLD_24K", "MJDTA_GOLD_24K_GST")
                canonical_pid = (
                    "MJDTA_GOLD_22K" if obs.product_id in ("MJDTA_GOLD_24K", "MJDTA_GOLD_22K")
                    else "MJDTA_GOLD_22K_GST" if obs.product_id in ("MJDTA_GOLD_24K_GST", "MJDTA_GOLD_22K_GST")
                    else obs.product_id
                )
                purity_val = (
                    0.9160 if canonical_pid in ("MJDTA_GOLD_22K", "MJDTA_GOLD_22K_GST")
                    else 0.9999 if obs.product_id == "GOLD_1KG_9999"
                    else 0.9990
                )
                prov_note = (
                    "Historical observation captured under legacy identifier MJDTA_GOLD_24K prior to P0.1 remediation."
                    if is_legacy else None
                )

                out.append({
                    "id": obs.id,
                    "city_code": obs.city_code,
                    "product_id": canonical_pid,
                    "stored_product_id": obs.product_id,
                    "canonical_product_id": canonical_pid,
                    "is_legacy_alias": is_legacy,
                    "purity": purity_val,
                    "provenance_note": prov_note,
                    "price": float(obs.price),
                    "normalized_price_per_gram": float(obs.normalized_price_per_gram) if obs.normalized_price_per_gram is not None else None,
                    "currency": obs.currency,
                    "rate_type": obs.rate_type,
                    "unit": obs.unit,
                    "validation_status": obs.validation_status,
                    "source_url": obs.source_url,
                    "source_published_at": obs.source_published_at.isoformat() if obs.source_published_at else None,
                    "observed_at": obs.observed_at.isoformat(),
                    "is_changed": obs.is_changed,
                    "freshness_status": obs.freshness_status,
                })
            return out
    except Exception:
        if ENVIRONMENT == "production":
            raise
    finally:
        if own:
            db.close()

    if ENVIRONMENT == "production" or not CITY_RATES_CSV.exists():
        return []

    records = []
    with CITY_RATES_CSV.open("r", encoding="utf-8") as f:
        reader = list(csv.DictReader(f))
        if city_code:
            norm = normalize_city_code(city_code)
            reader = [r for r in reader if r["city_code"] == norm]
        if product_id:
            reader = [r for r in reader if r["product_id"] == product_id]

        sliced = reader[-(offset + limit):len(reader) - offset] if offset < len(reader) else []
        sliced.reverse()
        for idx, r in enumerate(sliced):
            records.append({
                "id": idx + 1,
                "city_code": r["city_code"],
                "product_id": r["product_id"],
                "price": float(r["price"]),
                "normalized_price_per_gram": float(r["price"]),
                "currency": r.get("currency", "INR"),
                "rate_type": r.get("rate_type", "RETAIL"),
                "unit": r.get("unit", "1g"),
                "validation_status": "VALID",
                "source_url": "http://www.kjpl.in/",
                "source_published_at": None,
                "observed_at": r["observed_at"],
                "is_changed": True,
                "freshness_status": "FRESH",
            })
    return records


def get_data_monitor_status(all_rates: list[dict[str, Any]] | None = None, db: Session | None = None) -> dict[str, Any]:
    """Single-session health, quarantine metrics, and pipeline freshness monitor."""
    is_prod = ENVIRONMENT == "production"
    db_health = check_database_health()
    db_ok = bool(db_health.get("connected"))
    db_mode = "Neon PostgreSQL (Production)" if db_health.get("is_postgres") else "SQLite (Local Development)"

    collectors = []
    quarantined_count = 0
    valid_count = 0
    source_statuses: list[dict[str, Any]] = []

    if db_ok:
        own = False
        if db is None:
            db = SessionLocal()
            own = True
        try:
            runs = db.execute(select(CollectorRun).order_by(desc(CollectorRun.executed_at)).limit(15)).scalars().all()
            collectors = [
                {
                    "collector_name": r.collector_name,
                    "run_id": r.run_id,
                    "status": r.status,
                    "records_extracted": r.records_extracted,
                    "records_inserted": r.records_inserted,
                    "records_changed": r.records_changed,
                    "records_quarantined": r.records_quarantined,
                    "duration_seconds": r.duration_seconds,
                    "executed_at": r.executed_at.isoformat(),
                    "error_message": r.error_message,
                }
                for r in runs
            ]
            sources = db.execute(select(DataSourceStatus)).scalars().all()
            source_statuses = [
                {
                    "source_name": s.source_name,
                    "current_status": s.current_status,
                    "last_successful_run": s.last_successful_run.isoformat() if s.last_successful_run else None,
                    "last_failed_run": s.last_failed_run.isoformat() if s.last_failed_run else None,
                    "error_message": s.error_message,
                }
                for s in sources
            ]
            quarantined_count = len(db.execute(
                select(BullionRateObservation.id).where(BullionRateObservation.validation_status == "QUARANTINED")
            ).all())
            valid_count = len(db.execute(
                select(BullionRateObservation.id).where(BullionRateObservation.validation_status.in_(["VALID", "SUSPECT"]))
            ).all())
        except Exception as exc:
            db_ok = False
            db_health["error"] = str(exc)
        finally:
            if own:
                db.close()

    if all_rates is None:
        all_rates = get_latest_city_rates(db=db) if db_ok else []

    city_freshness: dict[str, Any] = {}
    for c in ["CHENNAI", "BENGALURU", "MUMBAI", "COIMBATORE", "HYDERABAD"]:
        entry = next((r for r in all_rates if r["city_code"] == c and r["product_id"] == "GOLD_100G_999"), None)
        if entry:
            city_freshness[c] = {
                "freshness": entry["freshness"],
                "age_hours": entry["age_hours"],
                "age_display": entry["age_display"],
                "source_published_at": entry.get("source_published_at"),
                "source_updated_time": entry["source_updated_time"],
                "last_collected_at": entry.get("last_collected_at"),
                "last_verified_at": entry.get("last_verified_at"),
            }
        else:
            city_freshness[c] = {
                "freshness": "SOURCE_UNAVAILABLE",
                "age_hours": None,
                "age_display": "No live city data",
                "source_published_at": None,
                "source_updated_time": "Unavailable",
                "last_collected_at": None,
                "last_verified_at": None,
            }

    return {
        "status": "OPERATIONAL" if db_ok else "DEGRADED",
        "service": "VMD Bullion Intelligence Data Monitor",
        "environment": "production" if is_prod else "development",
        "database": {
            "connected": db_ok,
            "engine": db_health.get("dialect"),
            "description": db_mode,
            "is_production_ready": bool(db_health.get("is_postgres")),
            "error": db_health.get("error"),
        },
        "data_quality": {
            "valid_observations_count": valid_count,
            "quarantined_observations_count": quarantined_count,
        },
        "source_statuses": source_statuses,
        "city_freshness": city_freshness,
        "recent_runs": collectors,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


def get_collector_runs_history(limit: int = 50, db: Session | None = None) -> list[dict[str, Any]]:
    own = False
    if db is None:
        db = SessionLocal()
        own = True
    try:
        runs = db.execute(
            select(CollectorRun).order_by(desc(CollectorRun.executed_at)).limit(min(limit, 200))
        ).scalars().all()
        return [
            {
                "id": r.id,
                "collector_name": r.collector_name,
                "run_id": r.run_id,
                "status": r.status,
                "records_extracted": r.records_extracted,
                "records_inserted": r.records_inserted,
                "records_changed": r.records_changed,
                "records_quarantined": r.records_quarantined,
                "duration_seconds": r.duration_seconds,
                "executed_at": r.executed_at.isoformat(),
                "error_message": r.error_message,
            }
            for r in runs
        ]
    except Exception:
        if ENVIRONMENT == "production":
            raise
        return []
    finally:
        if own:
            db.close()


def add_todays_range(rates: list[dict[str, Any]], db: Session, provider_id: str = "kjpl") -> None:
    """
    Add the highest and lowest price of today's (IST) own checks to each rate, in place.
    KJPL's own high and low are not stored, so these cover only the moments a rate was collected.
    """
    day_start = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    try:
        rows = db.execute(
            select(
                BullionRateObservation.city_code,
                BullionRateObservation.product_id,
                func.max(BullionRateObservation.price),
                func.min(BullionRateObservation.price),
                func.count(),
            )
            .where(
                BullionRateObservation.provider_id == provider_id,
                BullionRateObservation.validation_status == "VALID",
                BullionRateObservation.observed_at >= day_start,
            )
            .group_by(BullionRateObservation.city_code, BullionRateObservation.product_id)
        ).all()
    except Exception as exc:
        db.rollback()
        logger.warning("Today's high and low could not be read: %s", exc)
        return
    ranges = {(city, product): (high, low, checks) for city, product, high, low, checks in rows}
    for rate in rates:
        found = ranges.get((rate["city_code"], rate["product_id"]))
        if found:
            rate["day_high"], rate["day_low"], rate["day_checks"] = float(found[0]), float(found[1]), int(found[2])


def get_bullion_dashboard(
    city_code: str = "CHENNAI",
    history_limit: int = 30,
    db: Session | None = None,
) -> dict[str, Any]:
    """
    Consolidated dashboard payload reducing 6+ parallel frontend requests into 1 DB session.
    """
    own = False
    if db is None:
        db = SessionLocal()
        own = True
    try:
        cities = get_all_cities(db=db)
        # These screens are KJPL's; other sources have their own tab
        all_rates = get_latest_city_rates(provider_id="kjpl", db=db)
        add_todays_range(all_rates, db)
        apply_live_updates(all_rates)
        summary = get_bullion_summary(all_rates=all_rates, db=db)
        comparison = get_city_comparison(all_rates=all_rates, db=db)
        monitor = get_data_monitor_status(all_rates=all_rates, db=db)
        history = get_bullion_history(city_code=city_code, limit=history_limit, db=db)
        return {
            "summary": summary,
            "cities": cities,
            "city_rates": all_rates,
            "comparison": comparison,
            "monitor": monitor,
            "history": history,
            "system_status": summary.get("system_status", "Unavailable"),
            "last_successful_observation": summary.get("last_successful_observation"),
        }
    finally:
        if own:
            db.close()


def get_provider_history(
    provider_id: str | None = None,
    city_code: str | None = None,
    product_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    include_quarantined: bool = False,
    db: Session | None = None,
) -> dict[str, Any]:
    """
    Retrieve historical rate observations across bullion providers with pagination and metadata.
    """
    own = False
    if db is None:
        db = SessionLocal()
        own = True

    try:
        from app.services.providers.normalizer import map_stored_product_to_axes
        from app.services.providers.base import NormalizedObservation

        stmt = select(BullionRateObservation).order_by(desc(BullionRateObservation.observed_at))
        count_stmt = select(func.count(BullionRateObservation.id))

        if not include_quarantined:
            stmt = stmt.where(BullionRateObservation.validation_status.in_(["VALID", "SUSPECT"]))
            count_stmt = count_stmt.where(BullionRateObservation.validation_status.in_(["VALID", "SUSPECT"]))

        if provider_id:
            pid_lower = provider_id.strip().lower()
            stmt = stmt.where(
                or_(
                    func.lower(BullionRateObservation.provider_id) == pid_lower,
                    func.lower(BullionRateObservation.source_name) == pid_lower,
                )
            )
            count_stmt = count_stmt.where(
                or_(
                    func.lower(BullionRateObservation.provider_id) == pid_lower,
                    func.lower(BullionRateObservation.source_name) == pid_lower,
                )
            )

        if city_code:
            norm_city = normalize_city_code(city_code)
            stmt = stmt.where(BullionRateObservation.city_code == norm_city)
            count_stmt = count_stmt.where(BullionRateObservation.city_code == norm_city)

        if product_id:
            stmt = stmt.where(BullionRateObservation.product_id == product_id.strip())
            count_stmt = count_stmt.where(BullionRateObservation.product_id == product_id.strip())

        try:
            total_count = db.execute(count_stmt).scalar() or 0
            paginated_stmt = stmt.offset(offset).limit(min(limit, 1000))
            results = db.execute(paginated_stmt).scalars().all()
        except Exception as q_exc:
            db.rollback()
            logger.warning(f"Error querying provider history with provider_id column: {q_exc}. Falling back to legacy query.")
            from sqlalchemy import text
            from types import SimpleNamespace

            where_clauses = []
            params: dict[str, Any] = {"limit": min(limit, 1000), "offset": offset}
            if not include_quarantined:
                where_clauses.append("validation_status IN ('VALID', 'SUSPECT')")
            if provider_id:
                where_clauses.append("LOWER(source_name) = :pid")
                params["pid"] = provider_id.strip().lower()
            if city_code:
                where_clauses.append("city_code = :city")
                params["city"] = normalize_city_code(city_code)
            if product_id:
                where_clauses.append("product_id = :prod")
                params["prod"] = product_id.strip()

            where_str = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
            legacy_count_sql = text(f"SELECT COUNT(id) FROM bullion_rate_observations {where_str}")
            legacy_rows_sql = text(f"""
                SELECT id, city_code, product_id, price, buy_price, currency, rate_type, unit,
                       source_name, source_product_id, raw_source_name, product_weight_grams,
                       original_price, original_unit, normalized_price_per_gram, source_url,
                       source_published_at, observed_at, validation_status, quarantine_reason
                FROM bullion_rate_observations
                {where_str}
                ORDER BY observed_at DESC
                LIMIT :limit OFFSET :offset
            """)
            try:
                total_count = db.execute(legacy_count_sql, params).scalar() or 0
                raw_rows = db.execute(legacy_rows_sql, params).mappings().all()
                results = [SimpleNamespace(**r, provider_id=None) for r in raw_rows]
            except Exception as f_exc:
                logger.error(f"Fallback query also failed: {f_exc}")
                total_count = 0
                results = []

        items = []
        for obs in results:
            prov_id = (getattr(obs, "provider_id", None) or obs.source_name or "kjpl").lower()
            prov_name = "KJPL Bullion" if prov_id == "kjpl" else obs.source_name

            canonical_pid = (
                "MJDTA_GOLD_22K" if obs.product_id in ("MJDTA_GOLD_24K", "MJDTA_GOLD_22K")
                else "MJDTA_GOLD_22K_GST" if obs.product_id in ("MJDTA_GOLD_24K_GST", "MJDTA_GOLD_22K_GST")
                else obs.product_id
            )

            metal, purity_class, fineness, unit_basis, rate_type_class, gst_status, city_scope = (
                map_stored_product_to_axes(canonical_pid, obs.rate_type, obs.city_code)
            )

            comp_hash = NormalizedObservation.compute_comparability_hash(
                metal=metal,
                purity_class=purity_class,
                unit_basis=unit_basis,
                rate_type_class=rate_type_class,
                gst_status=gst_status,
                currency=obs.currency,
                city_scope=city_scope,
            )

            price_val = float(obs.normalized_price_per_gram) if obs.normalized_price_per_gram is not None else float(obs.price)

            items.append({
                "id": obs.id,
                "provider_id": prov_id,
                "provider_name": prov_name,
                "canonical_product_id": canonical_pid,
                "city_code": obs.city_code,
                "metal": metal.value,
                "purity": float(fineness),
                "purity_class": purity_class.value,
                "rate_type": obs.rate_type,
                "rate_type_class": rate_type_class.value,
                "price_per_gram": price_val,
                "buy_price_per_gram": float(obs.buy_price) if obs.buy_price is not None else None,
                "currency": obs.currency,
                "unit": obs.unit,
                "source_published_at": obs.source_published_at.isoformat() if obs.source_published_at else None,
                "observed_at": obs.observed_at.isoformat() if obs.observed_at else datetime.now(timezone.utc).isoformat(),
                "validation_status": obs.validation_status,
                "quarantine_reason": obs.quarantine_reason,
                "comparability_hash": comp_hash,
            })

        return {
            "items": items,
            "total_count": total_count,
            "limit": limit,
            "offset": offset,
            "filtered_provider": provider_id,
            "filtered_city": city_code,
            "filtered_product": product_id,
        }
    finally:
        if own:
            db.close()
