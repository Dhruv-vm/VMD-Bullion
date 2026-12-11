from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest

from app.services.providers.base import (
    GstStatus,
    MetalType,
    NormalizedObservation,
    ProviderHealthInfo,
    ProviderHealthStatus,
    PurityClass,
    RateTypeClass,
    UnitBasis,
    ValidationState,
)
from app.services.providers.comparison import RateComparisonEngine
from app.services.providers.discrepancy import (
    DiscrepancyIncident,
    DiscrepancySeverity,
    DiscrepancyStatus,
    ProviderDiscrepancyEngine,
)
from app.services.providers.grt.adapter import GRTAdapter
from app.services.providers.health import ProviderHealthTracker, health_tracker
from app.services.providers.normalizer import (
    calculate_price_per_gram,
    map_grt_product_to_axes,
    map_kjpl_product_to_axes,
    normalize_purity,
    normalize_unit_to_grams,
)
from app.services.providers.registry import ProviderRegistry


def test_grt_metadata_and_availability_correctness():
    """Verify GRT metadata has no unsupported claims and remains UNAVAILABLE."""
    adapter = GRTAdapter()
    assert adapter.provider_id == "grt"
    assert adapter.display_name == "GRT Jewellers"
    assert adapter.website_url == "https://www.grtjewels.com"  # Canonical domain
    assert adapter.is_available is False

    health = adapter.get_health()
    assert health.status == ProviderHealthStatus.UNAVAILABLE
    assert health.is_active is False
    assert health.availability_pct == 0.0

    # Verify registry representation
    registry = ProviderRegistry.get_instance()
    summaries = registry.get_provider_summaries()
    grt_summary = next(s for s in summaries if s.provider_id == "grt")
    assert grt_summary.is_available is False
    assert grt_summary.is_active is False
    assert grt_summary.supported_cities == ["CHENNAI"]  # Strictly single-city scope verified


def test_normalization_purity_with_spaces_and_karatages():
    """Verify normalize_purity correctly parses '24 KT', '22 KT', '18 KT', '14 KT', '9 KT'."""
    # Free-text with spaces
    p24, f24 = normalize_purity("24 KT")
    assert p24 == PurityClass.P24K_9990
    assert f24 == Decimal("0.9990")

    p22, f22 = normalize_purity("22 KT")
    assert p22 == PurityClass.P22K_9160
    assert f22 == Decimal("0.9160")

    p18, f18 = normalize_purity("18 KT")
    assert p18 == PurityClass.P18K_7500
    assert f18 == Decimal("0.7500")

    p14, f14 = normalize_purity("14 KT")
    assert p14 == PurityClass.P14K_5850
    assert f14 == Decimal("0.5850")

    p9, f9 = normalize_purity("9 KT")
    assert p9 == PurityClass.P9K_3750
    assert f9 == Decimal("0.3750")

    # None and empty inputs return UNKNOWN without raising
    p_none, f_none = normalize_purity(None)
    assert p_none == PurityClass.UNKNOWN
    assert f_none == Decimal("0.0000")

    p_empty, f_empty = normalize_purity("")
    assert p_empty == PurityClass.UNKNOWN
    assert f_empty == Decimal("0.0000")

    p_inv, f_inv = normalize_purity("INVALID_METAL")
    assert p_inv == PurityClass.UNKNOWN
    assert f_inv == Decimal("0.0000")


def test_explicit_grt_product_mapping_and_derived_tracking():
    """Verify map_grt_product_to_axes handles all 7 commodities with derived quote tracking."""
    # 24 KT: Retail cash rate
    m, pclass, pnum, u, rtype, gst, city, is_der, der_basis = map_grt_product_to_axes("GOLD", "24 KT")
    assert m == MetalType.GOLD
    assert pclass == PurityClass.P24K_9990
    assert pnum == Decimal("0.9990")
    assert rtype == RateTypeClass.RETAIL_CASH
    assert gst == GstStatus.EXCLUSIVE
    assert city == "CHENNAI"
    assert is_der is False
    assert der_basis is None

    # 22 KT: Association benchmark
    m, pclass, pnum, u, rtype, gst, city, is_der, der_basis = map_grt_product_to_axes("GOLD", "22 KT")
    assert m == MetalType.GOLD
    assert pclass == PurityClass.P22K_9160
    assert pnum == Decimal("0.9160")
    assert rtype == RateTypeClass.ASSOCIATION_BENCHMARK
    assert is_der is False

    # 18 KT: Mathematically derived
    m, pclass, pnum, u, rtype, gst, city, is_der, der_basis = map_grt_product_to_axes("GOLD", "18 KT")
    assert m == MetalType.GOLD
    assert pclass == PurityClass.P18K_7500
    assert is_der is True
    assert "18/24" in der_basis

    # 14 KT: Mathematically derived
    m, pclass, pnum, u, rtype, gst, city, is_der, der_basis = map_grt_product_to_axes("GOLD", "14 KT")
    assert m == MetalType.GOLD
    assert pclass == PurityClass.P14K_5850
    assert is_der is True
    assert "14/24" in der_basis

    # 9 KT: Mathematically derived
    m, pclass, pnum, u, rtype, gst, city, is_der, der_basis = map_grt_product_to_axes("GOLD", "9 KT")
    assert m == MetalType.GOLD
    assert pclass == PurityClass.P9K_3750
    assert is_der is True
    assert "9/24" in der_basis

    # Platinum with null purity: PurityClass must be UNKNOWN (never assume 950 without spec)
    m, pclass, pnum, u, rtype, gst, city, is_der, der_basis = map_grt_product_to_axes("PLATINUM", None)
    assert m == MetalType.PLATINUM
    assert pclass == PurityClass.UNKNOWN
    assert pnum == Decimal("0.0000")
    assert is_der is False

    # Silver with null purity: PurityClass must be UNKNOWN (never assume 999 without spec)
    m, pclass, pnum, u, rtype, gst, city, is_der, der_basis = map_grt_product_to_axes("SILVER", None)
    assert m == MetalType.SILVER
    assert pclass == PurityClass.UNKNOWN
    assert pnum == Decimal("0.0000")
    assert is_der is False


def test_kjpl_unmapped_product_never_silently_assumes_purity():
    """Verify unmapped product ID returns UNKNOWN purity and unknown rate type."""
    m, pclass, pnum, u, rtype, gst, city = map_kjpl_product_to_axes("UNKNOWN_PRODUCT_999", "RETAIL", "CHENNAI")
    assert pclass == PurityClass.UNKNOWN
    assert pnum == Decimal("0.0000")
    assert rtype == RateTypeClass.UNKNOWN
    assert gst == GstStatus.UNKNOWN


def test_freshness_missing_source_timestamp_never_reports_live():
    """Verify that feeds without publication timestamps never report LIVE solely because fetch succeeded."""
    tracker = ProviderHealthTracker()
    tracker.register_provider(
        provider_id="test_feed",
        display_name="Test Feed No Timestamps",
        is_active=True,
        is_available=True,
        initial_status=ProviderHealthStatus.FRESH,
        has_source_timestamp=False,
    )

    # Record success with publication_time=None (as with GRT)
    tracker.record_success(provider_id="test_feed", publication_time=None, latency_ms=120.0)

    h = tracker.get_health("test_feed")
    assert h is not None
    assert h.has_source_timestamp is False
    assert h.is_timestamp_inferred is True
    assert h.last_source_publication is None  # Collection time NEVER represented as publication time
    assert h.last_successful_collection is not None
    # Must be FRESH, NOT LIVE!
    assert h.status == ProviderHealthStatus.FRESH
    assert h.status != ProviderHealthStatus.LIVE


def test_freshness_verified_publication_timestamp_reports_live():
    """Verify that feeds with fresh source publication timestamps report LIVE."""
    tracker = ProviderHealthTracker()
    tracker.register_provider(
        provider_id="live_feed",
        display_name="Live Feed With Timestamps",
        is_active=True,
        is_available=True,
        initial_status=ProviderHealthStatus.FRESH,
        has_source_timestamp=True,
    )

    now = datetime.now(timezone.utc)
    tracker.record_success(provider_id="live_feed", publication_time=now, latency_ms=45.0)

    h = tracker.get_health("live_feed")
    assert h is not None
    assert h.has_source_timestamp is True
    assert h.is_timestamp_inferred is False
    assert h.last_source_publication == now
    assert h.status == ProviderHealthStatus.LIVE


def test_freshness_delayed_and_stale_boundaries():
    """Verify that provider health transitions to DELAYED (>16h) and STALE (>36h)."""
    tracker = ProviderHealthTracker()
    tracker.register_provider(
        provider_id="bench_feed",
        display_name="Benchmark Feed",
        is_active=True,
        is_available=True,
        has_source_timestamp=True,
    )

    now = datetime.now(timezone.utc)

    # 1. 10 hours ago -> FRESH
    tracker.record_success(provider_id="bench_feed", publication_time=now - timedelta(hours=10))
    assert tracker.get_health("bench_feed").status == ProviderHealthStatus.FRESH

    # 2. 20 hours ago -> DELAYED
    tracker.record_success(provider_id="bench_feed", publication_time=now - timedelta(hours=20))
    assert tracker.get_health("bench_feed").status == ProviderHealthStatus.DELAYED

    # 3. 40 hours ago -> STALE
    tracker.record_success(provider_id="bench_feed", publication_time=now - timedelta(hours=40))
    assert tracker.get_health("bench_feed").status == ProviderHealthStatus.STALE


def test_comparability_seven_axis_distinguishes_retail_and_benchmark():
    """Verify that Retail Cash and Association Benchmark generate distinct comparability hashes."""
    hash_retail = NormalizedObservation.compute_comparability_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P22K_9160,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
    )

    hash_benchmark = NormalizedObservation.compute_comparability_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P22K_9160,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.ASSOCIATION_BENCHMARK,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
    )

    assert hash_retail != hash_benchmark, "Retail cash and Association benchmark must have distinct hashes"


def test_comparability_seven_axis_distinguishes_gst_inclusive_and_exclusive():
    """Verify that GST Exclusive and GST Inclusive generate distinct comparability hashes."""
    hash_excl = NormalizedObservation.compute_comparability_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
    )

    hash_incl = NormalizedObservation.compute_comparability_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P24K_9990,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.INCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
    )

    assert hash_excl != hash_incl, "GST Exclusive and GST Inclusive must never collide in comparability hash"


def test_derived_quotation_flagging_in_comparison_engine():
    """Verify that RateComparisonEngine properly sets is_derived on comparison items."""
    now = datetime.now(timezone.utc)
    chash = NormalizedObservation.compute_comparability_hash(
        metal=MetalType.GOLD,
        purity_class=PurityClass.P18K_7500,
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
    )

    obs1 = NormalizedObservation(
        provider_id="kjpl",
        provider_name="KJPL Bullion",
        external_product_id="18K_KJPL",
        canonical_product_id="GOLD_18K_1G",
        city_code="CHENNAI",
        metal=MetalType.GOLD,
        purity_class=PurityClass.P18K_7500,
        purity_numeric=Decimal("0.7500"),
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
        price_per_gram=Decimal("9590.00"),
        original_price=Decimal("9590.00"),
        original_unit="1g",
        comparability_hash=chash,
        is_derived=False,
    )

    obs2 = NormalizedObservation(
        provider_id="grt",
        provider_name="GRT Jewellers",
        external_product_id="18K_GRT",
        canonical_product_id="GOLD_18K_1G",
        city_code="CHENNAI",
        metal=MetalType.GOLD,
        purity_class=PurityClass.P18K_7500,
        purity_numeric=Decimal("0.7500"),
        unit_basis=UnitBasis.G1,
        rate_type_class=RateTypeClass.RETAIL_CASH,
        gst_status=GstStatus.EXCLUSIVE,
        currency="INR",
        city_scope="CHENNAI",
        price_per_gram=Decimal("9596.00"),
        original_price=Decimal("9596.00"),
        original_unit="1g",
        comparability_hash=chash,
        is_derived=True,
        derivation_basis="round(24 KT * 18/24)",
    )

    resp = RateComparisonEngine.compare_observations(
        observations=[obs1, obs2],
        active_providers=["kjpl", "grt"],
        available_providers=["kjpl"],
        unavailable_providers=["grt"],
    )

    assert resp.total_comparable_groups == 1
    comp = resp.direct_comparisons[0]
    assert comp.is_derived is True
    grt_quote = next(q for q in comp.quotes if q.provider_id == "grt")
    assert grt_quote.is_derived is True
    assert grt_quote.derivation_basis == "round(24 KT * 18/24)"

    kjpl_quote = next(q for q in comp.quotes if q.provider_id == "kjpl")
    assert kjpl_quote.is_derived is False
