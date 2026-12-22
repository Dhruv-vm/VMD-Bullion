"""PR C: provider quotes must carry the right metal, purity and age."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.services.kjpl.persistence import DEFAULT_PRODUCTS
from app.services.providers.base import (
    GstStatus,
    MetalType,
    NormalizedObservation,
    ProviderHealthStatus,
    PurityClass,
    RateTypeClass,
    UnitBasis,
)
from app.services.providers.comparison import RateComparisonEngine
from app.services.providers.health import ProviderHealthTracker
from app.services.providers.normalizer import map_kjpl_product_to_axes

ACTIVE_PRODUCTS = [p for p in DEFAULT_PRODUCTS if p["is_active"]]


@pytest.mark.parametrize("product", ACTIVE_PRODUCTS, ids=lambda p: p["product_id"])
def test_every_active_kjpl_product_maps_to_its_own_metal_and_purity(product):
    metal, purity_class, purity, _, rate_type, _, _ = map_kjpl_product_to_axes(
        product["product_id"], product["rate_type"], "CHENNAI"
    )
    assert metal.value == product["metal"]
    assert purity == product["purity"]
    assert rate_type != RateTypeClass.UNKNOWN
    if metal != MetalType.FX:
        assert purity_class != PurityClass.UNKNOWN


def test_kjpl_source_ids_match_their_canonical_products():
    for source_id, product_id in (("2", "MJDTA_SILVER"), ("47", "GOLD_1KG_9999"), ("SPOT-INR", "KJPL_SPOT_USDINR")):
        assert map_kjpl_product_to_axes(source_id, "", "CHENNAI") == map_kjpl_product_to_axes(product_id, "", "CHENNAI")


def test_unknown_silver_is_never_labelled_gold():
    metal, purity_class, *_ = map_kjpl_product_to_axes("SILVER_NEW_PRODUCT", "RETAIL", "CHENNAI")
    assert metal == MetalType.SILVER
    assert purity_class == PurityClass.UNKNOWN


def _quote(age: timedelta, rate_type: RateTypeClass) -> NormalizedObservation:
    published = datetime.now(timezone.utc) - age
    return NormalizedObservation(
        provider_id="kjpl", provider_name="KJPL Bullion", external_product_id="1",
        canonical_product_id="MJDTA_GOLD_22K", city_code="CHENNAI", metal=MetalType.GOLD,
        purity_class=PurityClass.P22K_9160, purity_numeric=Decimal("0.9160"), unit_basis=UnitBasis.G1,
        rate_type_class=rate_type, gst_status=GstStatus.EXCLUSIVE, city_scope="CHENNAI",
        price_per_gram=Decimal("11720"), original_price=Decimal("11720"), original_unit="1g",
        source_published_at=published, observed_at=datetime.now(timezone.utc), comparability_hash="x",
    )


@pytest.mark.parametrize(
    ("age", "rate_type", "expected"),
    [
        (timedelta(hours=10), RateTypeClass.ASSOCIATION_BENCHMARK, "FRESH"),
        (timedelta(hours=20), RateTypeClass.ASSOCIATION_BENCHMARK, "DELAYED"),
        (timedelta(days=5), RateTypeClass.ASSOCIATION_BENCHMARK, "STALE"),
        (timedelta(hours=10), RateTypeClass.RETAIL_CASH, "DELAYED"),
    ],
)
def test_quote_freshness_comes_from_its_age(monkeypatch, age, rate_type, expected):
    monkeypatch.setattr(
        "app.services.data_service.get_market_trading_status", lambda: {"indian_physical_market": "OPEN"}
    )
    item = RateComparisonEngine._serialize_rate_item(_quote(age, rate_type))
    assert item.freshness_status == expected
    assert item.age_display


def test_rereading_old_rates_does_not_make_a_provider_fresh():
    tracker = ProviderHealthTracker()
    tracker.register_provider("p", "P")
    tracker.record_success("p", publication_time=None, collected_at=datetime.now(timezone.utc) - timedelta(days=3))
    assert tracker.get_health("p").status == ProviderHealthStatus.STALE
