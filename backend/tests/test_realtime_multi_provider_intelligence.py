from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import pytest
from starlette.testclient import TestClient

from app.main import app
from app.api.routes.bullion import _bullion_sse_generator
from app.services.alert_service import AlertService
from app.services.providers.base import (
    GstStatus,
    MetalType,
    NormalizedObservation,
    ProviderHealthStatus,
    PurityClass,
    RateTypeClass,
    UnitBasis,
    ValidationState,
)
from app.services.providers.discrepancy import (
    DiscrepancyIncident,
    DiscrepancySeverity,
    DiscrepancyStatus,
    ProviderDiscrepancyEngine,
    discrepancy_engine,
)
from app.services.providers.health import ProviderHealthTracker, health_tracker


@pytest.fixture
def client():
    return TestClient(app)


# =============================================================================
# 1. DISCREPANCY ENGINE & INCIDENT LIFECYCLE TESTS
# =============================================================================

def test_discrepancy_incident_lifecycle():
    engine = ProviderDiscrepancyEngine(inr_threshold=20.0, pct_threshold=0.2)

    comp_hash = NormalizedObservation.compute_comparability_hash(
        MetalType.GOLD, PurityClass.P24K_9990, UnitBasis.G1, RateTypeClass.RETAIL_CASH, GstStatus.EXCLUSIVE, "INR", "CHENNAI"
    )

    obs_kjpl = NormalizedObservation(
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
        price_per_gram=Decimal("12950.00"),
        original_price=Decimal("12950.00"),
        original_unit="1g",
        comparability_hash=comp_hash,
    )

    obs_partner = NormalizedObservation(
        provider_id="partner_bullion",
        provider_name="Partner Bullion",
        external_product_id="P-48",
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
        price_per_gram=Decimal("12990.00"),  # ₹40/g spread (breaches ₹20 threshold)
        original_price=Decimal("12990.00"),
        original_unit="1g",
        comparability_hash=comp_hash,
    )

    health_map = {
        "kjpl": ProviderHealthStatus.FRESH,
        "partner_bullion": ProviderHealthStatus.FRESH,
    }

    # Step 1: Detect breach -> Incident ACTIVE
    active_incidents, exclusions = engine.evaluate_observations([obs_kjpl, obs_partner], health_map)
    assert len(active_incidents) == 1
    inc = active_incidents[0]
    assert inc.status == DiscrepancyStatus.ACTIVE
    assert inc.spread_inr_per_gram == 40.0
    assert inc.lowest_provider == "KJPL Bullion"
    assert inc.highest_provider == "Partner Bullion"
    assert inc.severity == DiscrepancySeverity.INFO

    # Step 2: Quotes converge to parity -> Incident RESOLVED
    obs_converged = NormalizedObservation(
        provider_id="partner_bullion",
        provider_name="Partner Bullion",
        external_product_id="P-48",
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
        price_per_gram=Decimal("12952.00"),  # ₹2/g spread (well below ₹20 threshold)
        original_price=Decimal("12952.00"),
        original_unit="1g",
        comparability_hash=comp_hash,
    )

    active_incidents_2, _ = engine.evaluate_observations([obs_kjpl, obs_converged], health_map)
    assert len(active_incidents_2) == 0

    summary = engine.get_summary()
    assert summary.total_active_incidents == 0
    assert summary.total_resolved_incidents == 1
    resolved_inc = summary.recent_resolved_incidents[0]
    assert resolved_inc.status == DiscrepancyStatus.RESOLVED
    assert resolved_inc.resolved_at is not None
    assert "converged within tolerance" in (resolved_inc.resolution_reason or "")


def test_discrepancy_policy_exclusions():
    engine = ProviderDiscrepancyEngine(inr_threshold=10.0, pct_threshold=0.1)

    comp_hash = "test-hash-exclusions"

    # Observation 1: Valid KJPL rate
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
        price_per_gram=Decimal("12950.00"),
        original_price=Decimal("12950.00"),
        original_unit="1g",
        comparability_hash=comp_hash,
    )

    # Observation 2: Quarantined rate (must be excluded)
    obs_quarantined = NormalizedObservation(
        provider_id="vendor_bad",
        provider_name="Bad Vendor",
        external_product_id="99",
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
        price_per_gram=Decimal("13500.00"),
        original_price=Decimal("13500.00"),
        original_unit="1g",
        validation_status=ValidationState.QUARANTINED,
        comparability_hash=comp_hash,
    )

    # Observation 3: Stale feed quote (must be excluded from active discrepancy)
    obs_stale = NormalizedObservation(
        provider_id="vendor_stale",
        provider_name="Stale Vendor",
        external_product_id="99",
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
        price_per_gram=Decimal("13500.00"),
        original_price=Decimal("13500.00"),
        original_unit="1g",
        comparability_hash=comp_hash,
    )

    health_map = {
        "kjpl": ProviderHealthStatus.FRESH,
        "vendor_bad": ProviderHealthStatus.FRESH,
        "vendor_stale": ProviderHealthStatus.STALE,  # Policy exclusion
        "grt": ProviderHealthStatus.UNAVAILABLE,     # Policy exclusion
    }

    active, exclusions = engine.evaluate_observations([obs1, obs_quarantined, obs_stale], health_map)
    # Zero active incidents because invalid and stale observations are excluded
    assert len(active) == 0
    assert any("QUARANTINED" in note for note in exclusions)
    assert any("Feed STALE" in note for note in exclusions)


# =============================================================================
# 2. PROVIDER RELIABILITY & RECOVERY TESTS
# =============================================================================

def test_provider_health_recovery_state_transitions():
    tracker = ProviderHealthTracker()
    tracker.register_provider("recover_vendor", "Recovery Vendor", is_active=True, is_available=True)

    # 1. 5 consecutive failures trip circuit breaker to UNAVAILABLE
    for i in range(5):
        tracker.record_failure("recover_vendor", error_msg=f"Network drop {i}")

    h = tracker.get_health("recover_vendor")
    assert h.status == ProviderHealthStatus.UNAVAILABLE
    assert h.consecutive_failures == 5

    # 2. First successful collection recovers state to RECOVERING
    tracker.record_success("recover_vendor", publication_time=datetime.now(timezone.utc), latency_ms=40.0)
    h_rec = tracker.get_health("recover_vendor")
    assert h_rec.status == ProviderHealthStatus.RECOVERING
    assert h_rec.consecutive_failures == 0

    # 3. Second successful collection returns state to operational (LIVE or FRESH)
    tracker.record_success("recover_vendor", publication_time=datetime.now(timezone.utc), latency_ms=35.0)
    h_fresh = tracker.get_health("recover_vendor")
    assert h_fresh.status in (ProviderHealthStatus.LIVE, ProviderHealthStatus.FRESH)

    transitions = tracker.get_recent_transitions()
    statuses = [t["current_status"] for t in transitions if t["provider_id"] == "recover_vendor"]
    assert "UNAVAILABLE" in statuses
    assert "RECOVERING" in statuses
    assert ("FRESH" in statuses or "LIVE" in statuses)


# =============================================================================
# 3. ALERT SERVICE INTEGRATION & COOLDOWN DEDUPLICATION TESTS
# =============================================================================

def test_alert_service_provider_discrepancy_and_cooldown():
    AlertService.reset_cooldown_tracker()

    # Create test rule for provider spread exceeding ₹30/g
    rule_data = {
        "alert_type": "PROVIDER_SPREAD_ABOVE",
        "threshold": 30.0,
        "target_metric": "GOLD",
        "notes": "P0.7 Automated Arbitrage Test Rule",
    }
    rule = AlertService.create_alert(rule_data, user_id="p07_test_user")

    # Seed an active discrepancy in discrepancy_engine
    comp_hash = "cooldown-test-hash"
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
        price_per_gram=Decimal("12900.00"),
        original_price=Decimal("12900.00"),
        original_unit="1g",
        comparability_hash=comp_hash,
    )
    obs2 = NormalizedObservation(
        provider_id="vendor_arb",
        provider_name="Arbitrage Vendor",
        external_product_id="ARB-1",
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
        price_per_gram=Decimal("12960.00"),  # ₹60/g spread
        original_price=Decimal("12960.00"),
        original_unit="1g",
        comparability_hash=comp_hash,
    )

    discrepancy_engine.evaluate_observations(
        [obs1, obs2],
        {"kjpl": ProviderHealthStatus.FRESH, "vendor_arb": ProviderHealthStatus.FRESH},
    )

    # First evaluation: alert must trigger
    alerts_1 = AlertService.evaluate_alerts(user_id="p07_test_user")
    matching_alerts = [a for a in alerts_1 if a["rule_id"] == rule["id"]]
    assert len(matching_alerts) == 1
    assert "exceeded ₹30.00/g" in matching_alerts[0]["message"]
    assert matching_alerts[0]["severity"] == "WARNING"

    # Immediate second evaluation: must be SUPPRESSED by cooldown deduplication
    alerts_2 = AlertService.evaluate_alerts(user_id="p07_test_user")
    matching_alerts_2 = [a for a in alerts_2 if a["rule_id"] == rule["id"]]
    assert len(matching_alerts_2) == 0

    # Reset cooldown: must trigger again
    AlertService.reset_cooldown_tracker()
    alerts_3 = AlertService.evaluate_alerts(user_id="p07_test_user")
    matching_alerts_3 = [a for a in alerts_3 if a["rule_id"] == rule["id"]]
    assert len(matching_alerts_3) == 1

    # Clean up alert rule
    AlertService.delete_alert(rule["id"], user_id="p07_test_user")


def test_alert_service_provider_failure_and_stale_feed():
    AlertService.reset_cooldown_tracker()

    rule_fail = AlertService.create_alert({
        "alert_type": "PROVIDER_FAILURE",
        "threshold": 3,
        "target_metric": "ANY",
    }, user_id="p07_fail_user")

    rule_stale = AlertService.create_alert({
        "alert_type": "PROVIDER_STALE_FEED",
        "threshold": 1,
        "target_metric": "ANY",
    }, user_id="p07_fail_user")

    # Register temporary active vendor in health tracker and simulate failure
    health_tracker.register_provider("temp_fail_prov", "Temporary Fail Vendor", is_active=True, is_available=True)
    for _ in range(5):
        health_tracker.record_failure("temp_fail_prov", error_msg="Simulated outage")

    alerts = AlertService.evaluate_alerts(user_id="p07_fail_user")
    fail_alerts = [a for a in alerts if a["rule_id"] == rule_fail["id"]]
    assert len(fail_alerts) == 1
    assert fail_alerts[0]["severity"] == "CRITICAL"
    assert "Temporary Fail Vendor" in fail_alerts[0]["message"]

    # GRT is planned and not active; ensure it is NOT falsely alerted as a failure
    grt_alerts = [a for a in alerts if a.get("provider_id") == "grt"]
    assert len(grt_alerts) == 0

    AlertService.delete_alert(rule_fail["id"], user_id="p07_fail_user")
    AlertService.delete_alert(rule_stale["id"], user_id="p07_fail_user")


# =============================================================================
# 4. SSE MULTI-PROVIDER FAN-OUT GENERATOR TESTS
# =============================================================================

@pytest.mark.anyio
async def test_sse_multiprovider_generator_events():
    class MockRequest:
        def __init__(self):
            self._discon = False
            self.checks = 0

        async def is_disconnected(self):
            self.checks += 1
            if self.checks > 2:
                return True
            return False

    mock_req = MockRequest()
    generator = _bullion_sse_generator(mock_req)

    events_received = []
    try:
        async for chunk in generator:
            events_received.append(chunk)
            if len(events_received) >= 4:
                break
    except Exception:
        pass

    all_chunks = "".join(events_received)
    # Check that required event types were fanned out
    assert "event: snapshot" in all_chunks
    assert "event: provider_rates" in all_chunks
    assert "event: provider_health" in all_chunks
    assert "event: provider_discrepancy" in all_chunks


# =============================================================================
# 5. API RESPONSE VALIDATION TESTS
# =============================================================================

def test_api_get_provider_discrepancies(client):
    res = client.get("/api/providers/discrepancies")
    assert res.status_code == 200
    data = res.json()
    assert "total_active_incidents" in data
    assert "total_resolved_incidents" in data
    assert "active_incidents" in data
    assert "recent_resolved_incidents" in data
    assert "policy_exclusions" in data


def test_api_get_provider_reliability(client):
    res = client.get("/api/providers/reliability")
    assert res.status_code == 200
    data = res.json()
    assert "providers" in data
    assert "recent_health_transitions" in data
    assert "circuit_breaker_threshold" in data
    assert data["circuit_breaker_threshold"] == 5
