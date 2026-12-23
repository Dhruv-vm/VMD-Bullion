from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.bullion import (
    BullionCity,
    BullionProduct,
    BullionLatestRate,
    BullionRateObservation,
)
from app.services.providers.base import (
    NormalizedObservation,
    PurityClass,
    RateTypeClass,
    ValidationState,
)


def _to_dec(val: float | Decimal | None, places: str = "0.01") -> Decimal | None:
    if val is None:
        return None
    return Decimal(str(val)).quantize(Decimal(places), rounding=ROUND_HALF_UP)


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def resolve_canonical_product_id(
    obs: NormalizedObservation,
    session: Session,
) -> str | None:
    """
    Resolve a NormalizedObservation to a canonical bullion_products.product_id.
    Matches first by explicit canonical_product_id if present in DB,
    then by 7-axis attributes (metal, purity, rate_type, unit).
    """
    if getattr(obs, "canonical_product_id", None):
        prod = session.execute(
            select(BullionProduct).where(BullionProduct.product_id == obs.canonical_product_id)
        ).scalar_one_or_none()
        if prod:
            return prod.product_id

    # Common canonical product mappings
    if obs.metal == "GOLD":
        if obs.rate_type_class == RateTypeClass.MJDTA_BENCHMARK:
            if obs.purity_class == PurityClass.P22K_9160:
                return "MJDTA_GOLD_22K"
        elif obs.rate_type_class in (RateTypeClass.RETAIL, RateTypeClass.RETAIL_CASH):
            if obs.purity_class in (PurityClass.P24K_9990, PurityClass.P24K_9999):
                return "GOLD_100G_999"
    elif obs.metal == "SILVER":
        if obs.rate_type_class == RateTypeClass.MJDTA_BENCHMARK:
            return "MJDTA_SILVER"
        elif obs.rate_type_class in (RateTypeClass.RETAIL, RateTypeClass.RETAIL_CASH):
            return "SILVER_1KG_999"

    # Fallback to source_product_id if it exists in bullion_products
    ext_id = getattr(obs, "external_product_id", None) or getattr(obs, "source_product_id", None)
    if ext_id:
        prod = session.execute(
            select(BullionProduct).where(BullionProduct.product_id == ext_id)
        ).scalar_one_or_none()
        if prod:
            return prod.product_id

    return None


def persist_normalized_observations(
    observations: list[NormalizedObservation],
    db: Session,
    enforced_provider_id: str | None = None,
    keep_history: bool = True,
) -> dict[str, int]:
    """
    Persist normalized provider observations into bullion_latest_rates and bullion_rate_observations.
    Guarantees provider isolation: two independent providers publishing quotes for the exact same
    canonical product and city will each maintain their own BullionLatestRate row keyed by provider_id.

    Safeguards:
    1. Provider Identity Guard: If enforced_provider_id is passed, rejects mismatched observations.
    2. Validation Partitioning: Quarantined/invalid records NEVER overwrite latest valid snapshots.
    3. Monotonicity: Out-of-order observations with older timestamps cannot regress latest rates.
    4. Deduplication: Exact repeat polls refresh last_verified_at without bloating the observation ledger.
    5. Atomic Transactions: Entire batch commits or rolls back atomically.

    With keep_history=False only the latest rate (and the price before it) is stored. The history table is
    append-only, so rows a provider does not need must never be written: they cannot be deleted later.
    """
    now_utc = datetime.now(timezone.utc)
    inserted_latest = 0
    updated_latest = 0
    inserted_observations = 0
    skipped_duplicates = 0
    quarantined_count = 0

    # Cache active cities
    active_cities = {
        c.city_code: c for c in db.execute(select(BullionCity)).scalars().all()
    }

    try:
        for obs in observations:
            prov_id = (obs.provider_id or "unknown").strip().lower()
            if enforced_provider_id and prov_id != enforced_provider_id.strip().lower():
                raise ValueError(
                    f"Provider identity violation: observation provider_id '{prov_id}' "
                    f"does not match enforced provider '{enforced_provider_id}'"
                )

            city_code = (obs.city_code or "CHENNAI").strip().upper()
            if city_code not in active_cities:
                continue

            product_id = resolve_canonical_product_id(obs, db)
            if not product_id:
                continue

            new_price_dec = _to_dec(getattr(obs, "original_price", None) or obs.price_per_gram)
            if new_price_dec is None:
                continue

            buy_price_dec = _to_dec(getattr(obs, "buy_price_per_gram", None))
            norm_per_gram_dec = _to_dec(obs.price_per_gram)
            orig_unit = getattr(obs, "original_unit", "1g") or "1g"
            weight_g_dec = _to_dec(getattr(obs, "weight", None), "0.0001") or Decimal("1.0000")
            source_pub_utc = obs.source_published_at.astimezone(timezone.utc) if obs.source_published_at else None
            obs_time_utc = obs.observed_at.astimezone(timezone.utc) if obs.observed_at else now_utc
            ext_pid = getattr(obs, "external_product_id", None) or getattr(obs, "source_product_id", None)

            is_valid_obs = (obs.validation_status == ValidationState.VALID)
            if not is_valid_obs:
                quarantined_count += 1

            # 1. Upsert BullionLatestRate scoped by (provider_id, city_code, product_id)
            stmt = select(BullionLatestRate).where(
                BullionLatestRate.provider_id == prov_id,
                BullionLatestRate.city_code == city_code,
                BullionLatestRate.product_id == product_id,
            )
            latest_record = db.execute(stmt).scalar_one_or_none()

            is_duplicate_obs = False
            is_out_of_order = False

            # Quarantined observations NEVER create or update BullionLatestRate
            if is_valid_obs:
                if latest_record is None:
                    latest_record = BullionLatestRate(
                        provider_id=prov_id,
                        city_code=city_code,
                        product_id=product_id,
                        latest_price=new_price_dec,
                        buy_price=buy_price_dec,
                        previous_price=new_price_dec,
                        change_inr=Decimal("0.00"),
                        change_pct=Decimal("0.0000"),
                        normalized_price_per_gram=norm_per_gram_dec,
                        product_weight_grams=weight_g_dec,
                        currency=obs.currency,
                        unit=orig_unit,
                        rate_type=obs.rate_type_class.value,
                        source_product_id=ext_pid,
                        validation_status="VALID",
                        source_published_at=source_pub_utc,
                        last_collected_at=obs_time_utc,
                        last_verified_at=obs_time_utc,
                        freshness_status="FRESH",
                        source_url=obs.raw_source_reference or f"https://{prov_id}.internal/",
                    )
                    db.add(latest_record)
                    inserted_latest += 1
                else:
                    rec_pub = _to_utc(latest_record.source_published_at)
                    rec_coll = _to_utc(latest_record.last_collected_at)

                    # Check monotonicity (out-of-order check)
                    if (
                        source_pub_utc is not None
                        and rec_pub is not None
                        and source_pub_utc < rec_pub
                    ):
                        is_out_of_order = True
                    elif (
                        source_pub_utc is None
                        and rec_pub is not None
                    ):
                        is_out_of_order = True
                    elif (
                        source_pub_utc is None
                        and rec_pub is None
                        and rec_coll is not None
                        and obs_time_utc < rec_coll
                    ):
                        is_out_of_order = True

                    if not is_out_of_order:
                        prev_dec = Decimal(str(latest_record.latest_price))
                        price_diff = abs(prev_dec - new_price_dec)

                        # Check exact duplicate: same price and same publication time
                        if price_diff <= Decimal("0.001") and rec_pub == source_pub_utc:
                            latest_record.last_verified_at = obs_time_utc
                            is_duplicate_obs = True
                            skipped_duplicates += 1
                        elif price_diff > Decimal("0.001"):
                            # Price changed
                            delta_dec = (new_price_dec - prev_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                            pct_dec = (
                                ((delta_dec / prev_dec) * Decimal("100")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                                if prev_dec > Decimal("0")
                                else Decimal("0.0000")
                            )
                            latest_record.previous_price = prev_dec
                            latest_record.latest_price = new_price_dec
                            latest_record.buy_price = buy_price_dec
                            latest_record.change_inr = delta_dec
                            latest_record.change_pct = pct_dec
                            latest_record.normalized_price_per_gram = norm_per_gram_dec
                            latest_record.product_weight_grams = weight_g_dec
                            latest_record.unit = orig_unit
                            latest_record.source_published_at = source_pub_utc or latest_record.source_published_at
                            latest_record.last_collected_at = obs_time_utc
                            latest_record.last_verified_at = obs_time_utc
                            latest_record.freshness_status = "FRESH"
                            updated_latest += 1
                        else:
                            # Publication time advanced but price unchanged
                            latest_record.source_published_at = source_pub_utc or latest_record.source_published_at
                            latest_record.last_collected_at = obs_time_utc
                            latest_record.last_verified_at = obs_time_utc
                            latest_record.freshness_status = "FRESH"
                            updated_latest += 1

            # 2. Append BullionRateObservation unless exact duplicate
            if keep_history and not is_duplicate_obs:
                observation_record = BullionRateObservation(
                    provider_id=prov_id,
                    city_code=city_code,
                    product_id=product_id,
                    price=new_price_dec,
                    buy_price=buy_price_dec,
                    currency=obs.currency,
                    rate_type=obs.rate_type_class.value,
                    unit=orig_unit,
                    source_name=obs.provider_name or prov_id.upper(),
                    source_product_id=ext_pid,
                    raw_source_name=getattr(obs, "raw_product_name", None),
                    product_weight_grams=weight_g_dec,
                    original_price=new_price_dec,
                    original_unit=orig_unit,
                    normalized_price_per_gram=norm_per_gram_dec,
                    source_url=obs.raw_source_reference or f"https://{prov_id}.internal/",
                    source_published_at=source_pub_utc,
                    is_timestamp_inferred=obs.is_timestamp_inferred,
                    observed_at=obs_time_utc,
                    observation_kind="ORIGINAL",
                    revision_number=1,
                    is_changed=True,
                    freshness_status="FRESH" if is_valid_obs else "QUARANTINED",
                    validation_status="VALID" if is_valid_obs else "QUARANTINED",
                    quarantine_reason=obs.quarantine_reason if not is_valid_obs else None,
                )
                db.add(observation_record)
                inserted_observations += 1

        db.commit()
        return {
            "inserted_latest": inserted_latest,
            "updated_latest": updated_latest,
            "inserted_observations": inserted_observations,
            "skipped_duplicates": skipped_duplicates,
            "quarantined_records": quarantined_count,
        }
    except Exception:
        db.rollback()
        raise
