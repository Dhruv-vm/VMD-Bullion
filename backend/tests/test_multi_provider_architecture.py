from __future__ import annotations

from datetime import datetime, timezone, timedelta
from decimal import Decimal
import pytest
from starlette.testclient import TestClient

from app.main import app
from app.services.providers.base import (
    GstStatus,
    MetalType,
    NormalizedObservation,
    ParsedObservation,
    ProviderAdapter,
    ProviderHealthInfo,
    ProviderHealthStatus,
    PurityClass,
    RateTypeClass,
    RawPayload,
    UnitBasis,
    ValidationResult,
    ValidationState,
)
from app.services.providers.comparison import RateComparisonEngine
from app.services.providers.grt.adapter import GRTAdapter
from app.services.providers.health import ProviderHealthTracker
from app.services.providers.kjpl.adapter import KJPLAdapter
from app.services.providers.normalizer import (
    calculate_price_per_gram,
    map_kjpl_product_to_axes,
    normalize_purity,
    normalize_unit_to_grams,
)
from app.services.providers.registry import ProviderRegistry, registry


@pytest.fixture
def client():
    return TestClient(app)


# =============================================================================
# 1. PROVIDER ABSTRACTION & INTERFACE TESTS
# =============================================================================

def test_kjpl_adapter_conformance():
    adapter = KJPLAdapter()
    assert adapter.provider_id == "kjpl"
    assert adapter.display_name == "KJPL Bullion"
    assert adapter.is_available is True
    assert isinstance(adapter, ProviderAdapter)

    payload = adapter.fetch_raw()
    assert isinstance(payload, RawPayload)
    assert payload.provider_id == "kjpl"
    assert payload.http_status == 200

    health = adapter.get_health()
    assert isinstance(health, ProviderHealthInfo)
    assert health.provider_id == "kjpl"
    assert health.status in (ProviderHealthStatus.LIVE, ProviderHealthStatus.FRESH)


def test_grt_adapter_conformance_and_non_fabrication():
    adapter = GRTAdapter()
    assert adapter.provider_id == "grt"
    assert adapter.display_name == "GRT Jewellers"
    assert adapter.is_available is False
    assert isinstance(adapter, ProviderAdapter)

    # Strictly returns empty list to prevent fabricated rates
    obs = adapter.get_latest_observations()
    assert obs == []

    health = adapter.get_health()
    assert health.provider_id == "grt"
    assert health.status == ProviderHealthStatus.UNAVAILABLE
    assert health.availability_pct == 0.0
    assert "Official GRT market feed integration pending" in (health.error_message or "")


# =============================================================================
# 2. NORMALIZATION & 7-AXIS COMPARABILITY TESTS
# =============================================================================

def test_seven_axis_comparability_hash_determinism():
    h1 = NormalizedObservation.compute_comparability_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
    )
    h2 = NormalizedObservation.compute_comparability_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
    )
    assert h1 == h2
    assert len(h1) == 64  # SHA-256


def test_seven_axis_differentiation():
    h_24k = NormalizedObservation.compute_comparability_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
    )
    h_22k = NormalizedObservation.compute_comparability_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P22K_9160,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
    )
    h_gst_inc = NormalizedObservation.compute_comparability_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.INCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
    )
    h_mumbai = NormalizedObservation.compute_comparability_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="MUMBAI",
    )
    assert h_24k != h_22k
    assert h_24k != h_gst_inc
    assert h_24k != h_mumbai


def test_six_axis_product_intrinsic_hash():
    h_chennai = NormalizedObservation.compute_product_intrinsic_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
    )
    h_mumbai = NormalizedObservation.compute_product_intrinsic_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
    )
    # Intrinsic product hash is city-agnostic to support cross-city spread analysis
    assert h_chennai == h_mumbai


def test_purity_normalization():
    pclass, fineness = normalize_purity("22K")
    assert pclass == PurityClass.P22K_9160
    assert fineness == Decimal("0.9160")

    pclass, fineness = normalize_purity(0.999)
    assert pclass == PurityClass.P24K_9990
    assert fineness == Decimal("0.9990")

    pclass, fineness = normalize_purity("18K")
    assert pclass == PurityClass.P18K_7500
    assert fineness == Decimal("0.7500")


def test_unit_and_price_per_gram_conversions():
    # 100 grams quoted at 1,300,000 INR
    p1 = calculate_price_per_gram(Decimal("1300000"), "100g")
    assert p1 == Decimal("13000.00")

    # 1 kg wholesale bar quoted at 12,990,000 INR
    p2 = calculate_price_per_gram(Decimal("12990000"), "1kg")
    assert p2 == Decimal("12990.00")

    # 1 gram retail quote
    p3 = calculate_price_per_gram(Decimal("12992.00"), "1g")
    assert p3 == Decimal("12992.00")


# =============================================================================
# 3. RATE COMPARISON & GEOGRAPHIC SPREAD TESTS
# =============================================================================

def test_rate_comparison_engine_strict_7_axis_isolation():
    # Two observations with strictly matching 7 axes
    obs1 = NormalizedObservation(
        provider_id="kjpl",
        provider_name="KJPL Bullion",
        external_product_id="48",
        canonical_product_id="GOLD_100G_999",
        city_code="CHENNAI",
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        purity_numeric=Decimal("0.9990"),
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
        price_per_gram=Decimal("12992.00"),
        original_price=Decimal("12992.00"),
        original_unit="1g",
        comparability_hash=NormalizedObservation.compute_comparability_hash(
            MetalType.GOLD, PurityClass.P24K_9990, UnitBasis.G1, RateTypeClass.RETAIL_CASH, GstStatus.EXCLUSIVE, "INR", "CHENNAI"
        ),
    )

    obs2 = NormalizedObservation(
        provider_id="partner_x",
        provider_name="Partner X Bullion",
        external_product_id="PX-999-CHE",
        canonical_product_id="GOLD_100G_999",
        city_code="CHENNAI",
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        purity_numeric=Decimal("0.9990"),
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
        price_per_gram=Decimal("12995.00"),
        original_price=Decimal("12995.00"),
        original_unit="1g",
        comparability_hash=NormalizedObservation.compute_comparability_hash(
            MetalType.GOLD, PurityClass.P24K_9990, UnitBasis.G1, RateTypeClass.RETAIL_CASH, GstStatus.EXCLUSIVE, "INR", "CHENNAI"
        ),
    )

    # Third observation with mismatched purity (22K benchmark)
    obs_mismatch = NormalizedObservation(
        provider_id="kjpl",
        provider_name="KJPL Bullion",
        external_product_id="1",
        canonical_product_id="MJDTA_GOLD_22K",
        city_code="CHENNAI",
        metal=MetalType.GOLD,
        purity_class=PurityClass.P22K_9160,
        purity_numeric=Decimal("0.9160"),
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.ASSOCIATION_BENCHMARK,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
        price_per_gram=Decimal("11720.00"),
        original_price=Decimal("11720.00"),
        original_unit="1g",
        comparability_hash=NormalizedObservation.compute_comparability_hash(
            MetalType.GOLD, PurityClass.P22K_9160, UnitBasis.G1, RateTypeClass.ASSOCIATION_BENCHMARK, GstStatus.EXCLUSIVE, "INR", "CHENNAI"
        ),
    )

    res = RateComparisonEngine.compare_observations(
        observations=[obs1, obs2, obs_mismatch],
        active_providers=["kjpl", "partner_x"],
        available_providers=["kjpl", "partner_x"],
        unavailable_providers=["grt"],
    )

    # Exactly 2 comparison groups: one for 24K 999 Chennai Retail, one for 22K MJDTA Benchmark
    assert res.total_comparable_groups == 2
    comp_24k = next(c for c in res.direct_comparisons if c.purity_class == PurityClass.P24K_9990)
    assert comp_24k.provider_count == 2
    assert comp_24k.lowest_rate == 12992.00
    assert comp_24k.highest_rate == 12995.00
    assert comp_24k.provider_spread_inr == 3.00
    assert comp_24k.lowest_rate_provider == "KJPL Bullion"
    assert comp_24k.highest_rate_provider == "Partner X Bullion"


def test_geographic_spread_calculation():
    obs_chennai = NormalizedObservation(
        provider_id="kjpl",
        provider_name="KJPL Bullion",
        external_product_id="48",
        canonical_product_id="GOLD_100G_999",
        city_code="CHENNAI",
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        purity_numeric=Decimal("0.9990"),
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
        price_per_gram=Decimal("12992.00"),
        original_price=Decimal("12992.00"),
        original_unit="1g",
        comparability_hash="hash-che",
    )

    obs_mumbai = NormalizedObservation(
        provider_id="kjpl",
        provider_name="KJPL Bullion",
        external_product_id="50",
        canonical_product_id="GOLD_100G_999",
        city_code="MUMBAI",
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        purity_numeric=Decimal("0.9990"),
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="MUMBAI",
        price_per_gram=Decimal("13010.00"),
        original_price=Decimal("13010.00"),
        original_unit="1g",
        comparability_hash="hash-bom",
    )

    res = RateComparisonEngine.compare_observations(
        observations=[obs_chennai, obs_mumbai],
        active_providers=["kjpl"],
        available_providers=["kjpl"],
        unavailable_providers=["grt"],
    )

    assert len(res.geographic_spreads) == 1
    geo = res.geographic_spreads[0]
    assert geo.base_city == "CHENNAI"
    assert geo.target_city == "MUMBAI"
    assert geo.spread_inr_per_gram == 18.00
    assert geo.direction == "PREMIUM"


# =============================================================================
# 4. HEALTH TRACKER & TELEMETRY TESTS
# =============================================================================

def test_provider_health_tracker_state_transitions():
    tracker = ProviderHealthTracker()
    tracker.register_provider("test_prov", "Test Provider", is_active=True, is_available=True)

    # Initial state
    h0 = tracker.get_health("test_prov")
    assert h0 is not None
    assert h0.consecutive_failures == 0

    # Successful collection with publication time 10 minutes ago -> FRESH
    pub_time = datetime.now(timezone.utc) - timedelta(minutes=10)
    tracker.record_success("test_prov", publication_time=pub_time, latency_ms=45.2, records_collected=5)
    h1 = tracker.get_health("test_prov")
    assert h1.status == ProviderHealthStatus.FRESH
    assert h1.response_latency_ms == 45.2
    assert h1.consecutive_failures == 0

    # Consecutive failures up to 5 trigger UNAVAILABLE
    for i in range(5):
        tracker.record_failure("test_prov", error_msg=f"Network timeout {i}", latency_ms=500.0)

    h_failed = tracker.get_health("test_prov")
    assert h_failed.consecutive_failures == 5
    assert h_failed.status == ProviderHealthStatus.UNAVAILABLE


# =============================================================================
# 5. API ENDPOINT TESTS (ISOLATED TEST DATABASE)
# =============================================================================

def test_api_get_providers(client):
    res = client.get("/api/providers")
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, list)
    assert len(data) >= 2

    pids = [p["provider_id"] for p in data]
    assert "kjpl" in pids
    assert "grt" in pids

    grt = next(p for p in data if p["provider_id"] == "grt")
    assert grt["is_available"] is False
    assert grt["status"] == "UNAVAILABLE"


def test_api_get_providers_health(client):
    res = client.get("/api/providers/health")
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, dict)
    assert "kjpl" in data
    assert "grt" in data


def test_api_get_bullion_provider_rates(client):
    res = client.get("/api/bullion/provider-rates")
    assert res.status_code == 200
    rates = res.json()
    assert isinstance(rates, list)
    if rates:
        first = rates[0]
        assert "price_per_gram" in first
        assert "purity_class" in first
        assert "comparability_hash" in first
        assert "currency" in first
        assert first["currency"] in ("INR", "USD")


def test_api_get_bullion_provider_comparison(client):
    res = client.get("/api/bullion/provider-comparison")
    assert res.status_code == 200
    data = res.json()
    assert "total_comparable_groups" in data
    assert "direct_comparisons" in data
    assert "geographic_spreads" in data
    assert "available_providers" in data
    assert "unavailable_providers" in data
    assert "grt" in data["unavailable_providers"]


def test_api_get_bullion_provider_history(client):
    res = client.get("/api/bullion/provider-history?limit=10&offset=0")
    assert res.status_code == 200
    data = res.json()
    assert "items" in data
    assert "total_count" in data
    assert "limit" in data
    assert data["limit"] == 10
    assert data["offset"] == 0
