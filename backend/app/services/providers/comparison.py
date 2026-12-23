from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from app.services.providers.base import (
    NormalizedObservation,
    RateTypeClass,
    ValidationState,
)
from app.services.providers.schemas import (
    DirectProviderComparison,
    GeographicSpread,
    MultiProviderComparisonResponse,
    ProviderRateItem,
)


# Benchmarks are published twice a day; everything else follows the intraday thresholds
_CADENCE_BY_RATE_TYPE = {
    RateTypeClass.ASSOCIATION_BENCHMARK: "MJDTA_BENCHMARK",
    RateTypeClass.LBMA_FIX: "LBMA_FIX",
}


class RateComparisonEngine:
    """
    Independent bullion quotation comparability and arbitrage evaluation engine.
    Strictly enforces 7-axis equivalence for direct comparisons and 6-axis equivalence
    for geographic spread analysis.
    """

    @classmethod
    def compare_observations(
        cls,
        observations: List[NormalizedObservation],
        active_providers: List[str],
        available_providers: List[str],
        unavailable_providers: List[str],
    ) -> MultiProviderComparisonResponse:
        now_str = datetime.now(timezone.utc).isoformat()
        warnings: List[str] = []

        # 1. Group by 7-axis comparability_hash
        direct_groups: Dict[str, List[NormalizedObservation]] = defaultdict(list)
        # 2. Group by 6-axis product_intrinsic_hash for geographic spreads
        geo_groups: Dict[str, List[NormalizedObservation]] = defaultdict(list)

        for obs in observations:
            if obs.validation_status not in (ValidationState.VALID, ValidationState.SUSPECT):
                warnings.append(
                    f"Excluded quarantined observation {obs.provider_id}:{obs.canonical_product_id} from comparison"
                )
                continue

            direct_groups[obs.comparability_hash].append(obs)
            intrinsic_hash = NormalizedObservation.compute_product_intrinsic_hash(
                metal=obs.metal,
                purity_class=obs.purity_class,
                unit_basis=obs.unit_basis,
                rate_type_class=obs.rate_type_class,
                gst_status=obs.gst_status,
                currency=obs.currency,
            )
            geo_groups[intrinsic_hash].append(obs)

        # Build Direct Provider Comparisons
        direct_comparisons: List[DirectProviderComparison] = []
        for chash, items in direct_groups.items():
            if not items:
                continue

            # Serialize rate items
            rate_items = [cls._serialize_rate_item(item) for item in items]

            prices = [item.price_per_gram for item in items]
            min_price = min(prices)
            max_price = max(prices)
            spread_inr = max_price - min_price
            spread_pct = (spread_inr / min_price * Decimal("100")) if min_price > Decimal("0") else Decimal("0")

            lowest_provider = next(item.provider_name for item in items if item.price_per_gram == min_price)
            highest_provider = next(item.provider_name for item in items if item.price_per_gram == max_price)

            first = items[0]
            direct_comparisons.append(
                DirectProviderComparison(
                    comparability_hash=chash,
                    metal=first.metal,
                    purity_class=first.purity_class,
                    rate_type_class=first.rate_type_class,
                    gst_status=first.gst_status,
                    currency=first.currency,
                    city_scope=first.city_scope,
                    unit_basis=first.unit_basis.value,
                    provider_count=len(set(item.provider_id for item in items)),
                    lowest_rate=float(min_price),
                    highest_rate=float(max_price),
                    provider_spread_inr=float(spread_inr),
                    provider_spread_pct=round(float(spread_pct), 4),
                    lowest_rate_provider=lowest_provider,
                    highest_rate_provider=highest_provider,
                    quotes=rate_items,
                    compared_at=now_str,
                    is_derived=any(item.is_derived for item in items),
                )
            )

        # Build Geographic Spreads (Cross-City Price Differentials)
        geo_spreads: List[GeographicSpread] = []
        for ihash, items in geo_groups.items():
            # Group by provider so we compare cities within the same or across providers
            by_provider: Dict[str, Dict[str, NormalizedObservation]] = defaultdict(dict)
            for item in items:
                by_provider[item.provider_id][item.city_code.upper()] = item

            for pid, city_map in by_provider.items():
                if "CHENNAI" in city_map:
                    base_item = city_map["CHENNAI"]
                    base_price = base_item.price_per_gram

                    for city_code, target_item in city_map.items():
                        if city_code == "CHENNAI":
                            continue
                        target_price = target_item.price_per_gram
                        diff = target_price - base_price
                        diff_pct = (diff / base_price * Decimal("100")) if base_price > 0 else Decimal("0")

                        if diff > Decimal("0"):
                            direction = "PREMIUM"
                        elif diff < Decimal("0"):
                            direction = "DISCOUNT"
                        else:
                            direction = "PARITY"

                        geo_spreads.append(
                            GeographicSpread(
                                product_intrinsic_hash=ihash,
                                metal=base_item.metal,
                                purity_class=base_item.purity_class,
                                rate_type_class=base_item.rate_type_class,
                                gst_status=base_item.gst_status,
                                currency=base_item.currency,
                                unit_basis=base_item.unit_basis.value,
                                provider_id=base_item.provider_id,
                                provider_name=base_item.provider_name,
                                base_city="CHENNAI",
                                target_city=city_code,
                                base_price_per_gram=float(base_price),
                                target_price_per_gram=float(target_price),
                                spread_inr_per_gram=float(diff),
                                spread_pct=round(float(diff_pct), 4),
                                direction=direction,
                                compared_at=now_str,
                            )
                        )

        # Sort comparisons for deterministic output
        direct_comparisons.sort(key=lambda x: (x.metal.value, x.purity_class.value, x.city_scope))
        geo_spreads.sort(key=lambda x: (x.base_city, x.target_city))

        return MultiProviderComparisonResponse(
            total_comparable_groups=len(direct_comparisons),
            direct_comparisons=direct_comparisons,
            geographic_spreads=geo_spreads,
            active_providers_count=len(active_providers),
            available_providers=available_providers,
            unavailable_providers=unavailable_providers,
            discrepancy_warnings=warnings,
            timestamp=now_str,
        )

    @staticmethod
    def _serialize_rate_item(item: NormalizedObservation) -> ProviderRateItem:
        from app.services.data_service import get_freshness_details, get_market_trading_status

        pub_str = item.source_published_at.isoformat() if item.source_published_at else None
        # Same reference time and cadence rules as the main dashboard, so both views agree on a quote's age
        freshness = get_freshness_details(
            item.source_published_at or item.observed_at,
            rate_type=_CADENCE_BY_RATE_TYPE.get(item.rate_type_class, "RETAIL"),
            market_status_override=get_market_trading_status()["indian_physical_market"],
        )
        # Without a publication time we only know when we last looked, which is not proof of a live price
        if not item.has_source_timestamp and freshness["status"] == "LIVE":
            freshness["status"] = "FRESH"
        return ProviderRateItem(
            provider_id=item.provider_id,
            provider_name=item.provider_name,
            canonical_product_id=item.canonical_product_id,
            external_product_id=item.external_product_id,
            city_code=item.city_code,
            metal=item.metal,
            purity_class=item.purity_class,
            purity_numeric=float(item.purity_numeric),
            rate_type_class=item.rate_type_class,
            gst_status=item.gst_status,
            currency=item.currency,
            unit_basis=item.unit_basis.value,
            price_per_gram=float(item.price_per_gram),
            buy_price_per_gram=float(item.buy_price_per_gram) if item.buy_price_per_gram else None,
            original_price=float(item.original_price),
            original_unit=item.original_unit,
            source_published_at=pub_str,
            observed_at=item.observed_at.isoformat(),
            freshness_status=freshness["status"],
            age_display=freshness["age_display"],
            validation_status=item.validation_status.value,
            comparability_hash=item.comparability_hash,
            is_derived=item.is_derived,
            derivation_basis=item.derivation_basis,
            has_source_timestamp=item.has_source_timestamp,
            is_timestamp_inferred=item.is_timestamp_inferred,
        )
