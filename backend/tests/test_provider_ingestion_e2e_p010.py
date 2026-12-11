from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Generator, List, Tuple
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.session import get_db
import app.models  # noqa: F401
from app.models.bullion import (
    BullionCity,
    BullionLatestRate,
    BullionProduct,
    BullionRateObservation,
)
from app.services.kjpl.city_parser import parse_kjpl_all_city_rates
from app.services.kjpl.live_rate_service import live_city_cache
from app.services.kjpl.persistence import persist_parsed_payload, seed_bullion_metadata
from app.services.providers.base import (
    GstStatus,
    MetalType,
    NormalizedObservation,
    ParsedObservation,
    ProviderAdapter,
    ProviderHealthStatus,
    PurityClass,
    RateTypeClass,
    RawPayload,
    UnitBasis,
    ValidationResult,
    ValidationState,
)
from app.services.providers.grt.adapter import GRTAdapter
from app.services.providers.health import ProviderHealthTracker, health_tracker
from app.services.providers.ingestion import (
    IngestionResult,
    ProviderIngestionService,
)
from app.services.providers.kjpl.adapter import KJPLAdapter
from app.services.providers.persistence import persist_normalized_observations
from app.services.providers.registry import ProviderRegistry, registry
from app.api.routes.bullion import _bullion_sse_generator
from app.main import app

FIXTURE_HTML_PATH = Path(__file__).resolve().parent / "fixtures" / "kjpl" / "kjpl_live_sample.html"


@pytest.fixture
def isolated_db(tmp_path: Path) -> Generator[Tuple[Session, sessionmaker], None, None]:
    """Isolated SQLite database fixture with metadata seeded."""
    db_file = tmp_path / "test_p010.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as session:
        seed_bullion_metadata(session, ensure_schema=False)
        session.commit()
        yield session, TestingSession
    engine.dispose()


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _make_sample_obs(
    provider_id: str = "kjpl",
    provider_name: str = "KJPL Bullion",
    price: Decimal = Decimal("14200.00"),
    city_code: str = "CHENNAI",
    product_id: str = "GOLD_100G_999",
    metal: MetalType = MetalType.GOLD,
    purity_class: PurityClass = PurityClass.P24K_9990,
    fineness: Decimal = Decimal("0.9990"),
    rate_type_class: RateTypeClass = RateTypeClass.RETAIL_CASH,
    gst_status: GstStatus = GstStatus.EXCLUSIVE,
    source_published_at: datetime | None = None,
    observed_at: datetime | None = None,
    validation_status: ValidationState = ValidationState.VALID,
    quarantine_reason: str | None = None,
) -> NormalizedObservation:
    t_pub = source_published_at or datetime(2026, 11, 29, 6, 0, tzinfo=timezone.utc)
    t_obs = observed_at or datetime(2026, 11, 29, 6, 1, tzinfo=timezone.utc)
    chash = NormalizedObservation.compute_comparability_hash(
        metal=metal,
        purity_class=purity_class,
        unit_basis=UnitBasis.G1,
        rate_type_class=rate_type_class,
        gst_status=gst_status,
        currency="INR",
        city_scope=city_code,
    )
    return NormalizedObservation(
        provider_id=provider_id,
        provider_name=provider_name,
        external_product_id="48",
        canonical_product_id=product_id,
        city_code=city_code,
        metal=metal,
        purity_class=purity_class,
        purity_numeric=fineness,
        unit_basis=UnitBasis.G1,
        rate_type_class=rate_type_class,
        gst_status=gst_status,
        currency="INR",
        city_scope=city_code,
        price_per_gram=price,
        original_price=price,
        original_unit="1g",
        source_published_at=t_pub,
        observed_at=t_obs,
        validation_status=validation_status,
        quarantine_reason=quarantine_reason,
        comparability_hash=chash,
    )


class MockRequest:
    def __init__(self, disconnect_after_iterations: int = 1):
        self._iterations = 0
        self._disconnect_after = disconnect_after_iterations

    async def is_disconnected(self) -> bool:
        self._iterations += 1
        return self._iterations > self._disconnect_after


# --------------------------------------------------------------------------
# Test 1: Full KJPL Adapter-to-Persistence Pipeline
# --------------------------------------------------------------------------
def test_01_kjpl_adapter_to_persistence_pipeline(isolated_db: Tuple[Session, sessionmaker]):
    session, _ = isolated_db
    html_content = FIXTURE_HTML_PATH.read_text(encoding="utf-8")
    raw = RawPayload(
        provider_id="kjpl",
        fetched_at=datetime(2026, 11, 29, 7, 0, tzinfo=timezone.utc),
        content=html_content,
        content_type="text/html",
        http_status=200,
        endpoint_url="http://www.kjpl.in",
    )
    adapter = KJPLAdapter()
    result = ProviderIngestionService.ingest_provider(adapter, session, raw=raw)

    assert result.status == "SUCCESS"
    assert result.records_extracted > 0
    assert result.records_validated > 0
    assert result.records_inserted_latest > 0
    assert result.records_persisted_obs > 0
    assert result.error_message is None

    # Verify rows in database
    latest_rows = session.execute(
        select(BullionLatestRate).where(BullionLatestRate.provider_id == "kjpl")
    ).scalars().all()
    assert len(latest_rows) > 0
    for row in latest_rows:
        assert row.provider_id == "kjpl"
        assert row.validation_status == "VALID"
        assert row.latest_price > 0

    obs_rows = session.execute(
        select(BullionRateObservation).where(BullionRateObservation.provider_id == "kjpl")
    ).scalars().all()
    assert len(obs_rows) > 0


# --------------------------------------------------------------------------
# Test 2: Provider Identity Isolation Enforcement
# --------------------------------------------------------------------------
def test_02_provider_identity_isolation_enforcement(isolated_db: Tuple[Session, sessionmaker]):
    session, _ = isolated_db

    # 1. Direct persistence call with mismatched provider raises ValueError
    obs = _make_sample_obs(provider_id="malicious_prov")
    with pytest.raises(ValueError, match="Provider identity violation"):
        persist_normalized_observations([obs], session, enforced_provider_id="kjpl")

    # 2. Rogue adapter returning mismatched provider in ingestion service
    class RogueAdapter(ProviderAdapter):
        provider_id = "rogue_adapter"
        display_name = "Rogue Adapter"
        provider_type = "RETAILER"
        website_url = "https://rogue.example.com"
        is_available = True

        def __init__(self):
            health_tracker.register_provider(
                self.provider_id,
                self.display_name,
                is_available=True,
            )

        def fetch_raw(self) -> RawPayload:
            return RawPayload(provider_id=self.provider_id, content="data")

        def parse(self, raw: RawPayload) -> List[ParsedObservation]:
            return [
                ParsedObservation(
                    provider_id=self.provider_id,
                    source_product_id="48",
                    raw_product_name="Gold",
                    metal=MetalType.GOLD,
                    purity_raw="999",
                    quoted_price=Decimal("14000.00"),
                    quoted_currency="INR",
                    quoted_unit="1g",
                    city_code="CHENNAI",
                )
            ]

        def validate(self, parsed: List[ParsedObservation]) -> List[Tuple[ParsedObservation, ValidationResult]]:
            return [(p, ValidationResult(is_valid=True, status=ValidationState.VALID)) for p in parsed]

        def normalize(self, valid: List[Tuple[ParsedObservation, ValidationResult]]) -> List[NormalizedObservation]:
            # Emits mismatched provider_id
            return [_make_sample_obs(provider_id="spoofed_kjpl")]

        def get_latest_observations(self) -> List[NormalizedObservation]:
            return []

        def get_health(self) -> ProviderHealthInfo:
            return ProviderHealthInfo(
                provider_id=self.provider_id,
                display_name=self.display_name,
                is_active=True,
                status=ProviderHealthStatus.FRESH,
            )

    rogue = RogueAdapter()
    result = ProviderIngestionService.ingest_provider(rogue, session)
    assert result.status == "FAILED"
    assert "Provider identity violation" in (result.error_message or "")

    # Telemetry should reflect the failure
    health = health_tracker.get_health("rogue_adapter")
    assert health is not None
    assert health.consecutive_failures > 0


# --------------------------------------------------------------------------
# Test 3: Dual-Provider Simultaneous Ingestion for Equivalent Instrument
# --------------------------------------------------------------------------
def test_03_simultaneous_dual_provider_ingestion_for_equivalent_instrument(isolated_db: Tuple[Session, sessionmaker]):
    session, _ = isolated_db

    obs_kjpl = _make_sample_obs(
        provider_id="kjpl",
        provider_name="KJPL Bullion",
        price=Decimal("12790.00"),
        city_code="CHENNAI",
        product_id="GOLD_100G_999",
    )
    obs_other = _make_sample_obs(
        provider_id="other_prov",
        provider_name="Other Bullion",
        price=Decimal("12850.00"),
        city_code="CHENNAI",
        product_id="GOLD_100G_999",
    )

    res_kjpl = persist_normalized_observations([obs_kjpl], session, enforced_provider_id="kjpl")
    res_other = persist_normalized_observations([obs_other], session, enforced_provider_id="other_prov")

    assert res_kjpl["inserted_latest"] == 1
    assert res_other["inserted_latest"] == 1

    # Verify both exist simultaneously for the same city and product
    rates = session.execute(
        select(BullionLatestRate).where(
            BullionLatestRate.city_code == "CHENNAI",
            BullionLatestRate.product_id == "GOLD_100G_999",
        )
    ).scalars().all()

    assert len(rates) == 2
    by_prov = {r.provider_id: r for r in rates}
    assert "kjpl" in by_prov
    assert "other_prov" in by_prov
    assert by_prov["kjpl"].latest_price == Decimal("12790.00")
    assert by_prov["other_prov"].latest_price == Decimal("12850.00")


# --------------------------------------------------------------------------
# Test 4: Duplicate Observation Deduplication
# --------------------------------------------------------------------------
def test_04_duplicate_observation_deduplication(isolated_db: Tuple[Session, sessionmaker]):
    session, _ = isolated_db
    t0_pub = datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc)
    t0_obs = datetime(2026, 11, 29, 8, 1, tzinfo=timezone.utc)
    t1_obs = datetime(2026, 11, 29, 8, 5, tzinfo=timezone.utc)

    obs1 = _make_sample_obs(
        provider_id="kjpl",
        price=Decimal("14200.00"),
        source_published_at=t0_pub,
        observed_at=t0_obs,
    )
    res1 = persist_normalized_observations([obs1], session, enforced_provider_id="kjpl")
    assert res1["inserted_latest"] == 1
    assert res1["inserted_observations"] == 1

    # Re-ingest exact same price and publication timestamp at later observed time
    obs2 = _make_sample_obs(
        provider_id="kjpl",
        price=Decimal("14200.00"),
        source_published_at=t0_pub,
        observed_at=t1_obs,
    )
    res2 = persist_normalized_observations([obs2], session, enforced_provider_id="kjpl")

    assert res2["skipped_duplicates"] == 1
    assert res2["inserted_observations"] == 0
    assert res2["inserted_latest"] == 0
    assert res2["updated_latest"] == 0

    # BullionLatestRate last_verified_at must advance, but observation ledger must NOT grow
    record = session.execute(
        select(BullionLatestRate).where(
            BullionLatestRate.provider_id == "kjpl",
            BullionLatestRate.city_code == "CHENNAI",
            BullionLatestRate.product_id == "GOLD_100G_999",
        )
    ).scalar_one()
    assert _to_utc(record.last_verified_at) == t1_obs

    total_obs = session.execute(
        select(BullionRateObservation).where(BullionRateObservation.provider_id == "kjpl")
    ).scalars().all()
    assert len(total_obs) == 1


# --------------------------------------------------------------------------
# Test 5: Out-of-Order Observation Protection (Monotonicity Guard)
# --------------------------------------------------------------------------
def test_05_out_of_order_observation_protection(isolated_db: Tuple[Session, sessionmaker]):
    session, _ = isolated_db
    t_newer = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)
    t_older = datetime(2026, 11, 29, 9, 0, tzinfo=timezone.utc)

    # Ingest newer observation first
    obs_newer = _make_sample_obs(
        provider_id="kjpl",
        price=Decimal("14500.00"),
        source_published_at=t_newer,
        observed_at=t_newer,
    )
    persist_normalized_observations([obs_newer], session, enforced_provider_id="kjpl")

    latest_before = session.execute(
        select(BullionLatestRate).where(BullionLatestRate.provider_id == "kjpl")
    ).scalar_one()
    assert latest_before.latest_price == Decimal("14500.00")

    # Ingest out-of-order older observation
    obs_older = _make_sample_obs(
        provider_id="kjpl",
        price=Decimal("14100.00"),
        source_published_at=t_older,
        observed_at=t_older,
    )
    res = persist_normalized_observations([obs_older], session, enforced_provider_id="kjpl")

    # BullionLatestRate should NOT regress to 14100.00
    session.expire_all()
    latest_after = session.execute(
        select(BullionLatestRate).where(BullionLatestRate.provider_id == "kjpl")
    ).scalar_one()
    assert latest_after.latest_price == Decimal("14500.00")
    assert _to_utc(latest_after.source_published_at) == t_newer

    # However, observation history should faithfully record the older observation
    all_obs = session.execute(
        select(BullionRateObservation).where(BullionRateObservation.provider_id == "kjpl")
    ).scalars().all()
    assert len(all_obs) == 2


# --------------------------------------------------------------------------
# Test 6: Historical Timestamp Preservation
# --------------------------------------------------------------------------
def test_06_historical_timestamp_preservation(isolated_db: Tuple[Session, sessionmaker]):
    session, _ = isolated_db
    source_pub = datetime(2026, 11, 28, 14, 30, 45, tzinfo=timezone.utc)
    obs = _make_sample_obs(
        provider_id="kjpl",
        source_published_at=source_pub,
    )
    persist_normalized_observations([obs], session, enforced_provider_id="kjpl")

    latest = session.execute(
        select(BullionLatestRate).where(BullionLatestRate.provider_id == "kjpl")
    ).scalar_one()
    assert _to_utc(latest.source_published_at) == source_pub

    obs_row = session.execute(
        select(BullionRateObservation).where(BullionRateObservation.provider_id == "kjpl")
    ).scalar_one()
    assert _to_utc(obs_row.source_published_at) == source_pub


# --------------------------------------------------------------------------
# Test 7: Transaction Rollback on Persistence Failure
# --------------------------------------------------------------------------
def test_07_transaction_rollback_on_persistence_failure(isolated_db: Tuple[Session, sessionmaker]):
    session, _ = isolated_db
    obs_valid = _make_sample_obs(provider_id="kjpl", price=Decimal("14200.00"))

    # Force an unhandled error inside persist by monkeypatching session.commit
    with patch.object(session, "commit", side_effect=RuntimeError("Simulated Database Crash")):
        with pytest.raises(RuntimeError, match="Simulated Database Crash"):
            persist_normalized_observations([obs_valid], session, enforced_provider_id="kjpl")

    # Verify session was rolled back and no records remain committed
    count_latest = session.execute(select(BullionLatestRate)).scalars().all()
    assert len(count_latest) == 0
    count_obs = session.execute(select(BullionRateObservation)).scalars().all()
    assert len(count_obs) == 0


# --------------------------------------------------------------------------
# Test 8: Provider Health Telemetry & Transitions
# --------------------------------------------------------------------------
def test_08_provider_health_transitions():
    tracker = ProviderHealthTracker()
    tracker.register_provider("health_test", "Health Test Provider", is_available=True)

    h0 = tracker.get_health("health_test")
    assert h0.status == ProviderHealthStatus.FRESH
    assert h0.consecutive_failures == 0

    # Record 5 consecutive failures
    for i in range(5):
        tracker.record_failure("health_test", f"Error {i}")

    h_failed = tracker.get_health("health_test")
    assert h_failed.status == ProviderHealthStatus.UNAVAILABLE
    assert h_failed.consecutive_failures == 5
    assert h_failed.availability_pct < 100.0

    # Successful collection triggers recovery
    tracker.record_success("health_test", publication_time=datetime.now(timezone.utc), latency_ms=120.5)
    h_recovered = tracker.get_health("health_test")
    assert h_recovered.consecutive_failures == 0
    assert h_recovered.response_latency_ms == 120.5


# --------------------------------------------------------------------------
# Test 9: REST Response Consistency with Provider Filtering
# --------------------------------------------------------------------------
def test_09_rest_endpoints_provider_filtering(isolated_db: Tuple[Session, sessionmaker]):
    session, TestingSession = isolated_db

    # Ingest rates for KJPL and a secondary provider
    obs_kjpl = _make_sample_obs(provider_id="kjpl", price=Decimal("14200.00"))
    obs_alt = _make_sample_obs(provider_id="alt_prov", price=Decimal("14300.00"))
    persist_normalized_observations([obs_kjpl], session, enforced_provider_id="kjpl")
    persist_normalized_observations([obs_alt], session, enforced_provider_id="alt_prov")

    def override_get_db():
        with TestingSession() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db

    client = TestClient(app)
    try:
        # 1. City rates with provider filter
        resp_kjpl = client.get("/api/bullion/city-rates?provider=kjpl")
        assert resp_kjpl.status_code == 200
        data_kjpl = resp_kjpl.json()
        assert len(data_kjpl) > 0
        assert all(item["provider_id"] == "kjpl" for item in data_kjpl)

        # 2. Provider history with provider filter
        resp_hist = client.get("/api/bullion/provider-history?provider=kjpl")
        assert resp_hist.status_code == 200
        hist_data = resp_hist.json()
        assert hist_data["filtered_provider"] == "kjpl"
        assert len(hist_data["items"]) > 0
        assert all(item["provider_id"] == "kjpl" for item in hist_data["items"])
    finally:
        app.dependency_overrides.clear()


# --------------------------------------------------------------------------
# Test 10: SSE Multi-Provider Event Generation
# --------------------------------------------------------------------------
@pytest.mark.anyio
async def test_10_sse_multiprovider_event_generation(isolated_db: Tuple[Session, sessionmaker]):
    session, TestingSession = isolated_db
    obs_kjpl = _make_sample_obs(provider_id="kjpl", price=Decimal("14200.00"))
    persist_normalized_observations([obs_kjpl], session, enforced_provider_id="kjpl")

    # Invalidate live city cache to trigger snapshot
    live_city_cache.clear()
    live_city_cache.update_rate(
        "CHENNAI",
        price=14200.0,
        source_product_id="48",
        observed_at=datetime.now(timezone.utc),
    )

    with patch("app.db.session.SessionLocal", side_effect=lambda: TestingSession()):
        req = MockRequest(disconnect_after_iterations=1)
        gen = _bullion_sse_generator(req)
        events = []
        try:
            async for frame in gen:
                events.append(frame)
                if len(events) >= 3:
                    break
        except StopAsyncIteration:
            pass

        all_text = "".join(events)
        assert "event: snapshot" in all_text
        assert "event: provider_rates" in all_text or "event: provider_health" in all_text


# --------------------------------------------------------------------------
# Test 11: Existing KJPL Collector Backward Compatibility
# --------------------------------------------------------------------------
def test_11_existing_kjpl_collector_backward_compatibility(isolated_db: Tuple[Session, sessionmaker]):
    session, _ = isolated_db
    html_content = FIXTURE_HTML_PATH.read_text(encoding="utf-8")
    parsed_payload = parse_kjpl_all_city_rates(html_content)

    res = persist_parsed_payload(parsed_payload, session=session, mirror_csv=False)
    assert res["status"].lower() in ("ok", "success")
    assert res["records_inserted"] > 0

    # Ensure provider_id was populated with kjpl
    rates = session.execute(select(BullionLatestRate)).scalars().all()
    assert len(rates) > 0
    for r in rates:
        assert r.provider_id == "kjpl"


# --------------------------------------------------------------------------
# Test 12: GRT Unavailable Skip Behavior
# --------------------------------------------------------------------------
def test_12_grt_unavailable_skip_behavior(isolated_db: Tuple[Session, sessionmaker]):
    session, _ = isolated_db
    grt = GRTAdapter()
    assert grt.is_available is False

    initial_health = health_tracker.get_health("grt")
    initial_failures = initial_health.consecutive_failures if initial_health else 0

    result = ProviderIngestionService.ingest_provider(grt, session)

    assert result.status == "UNAVAILABLE_SKIPPED"
    assert result.records_extracted == 0
    assert result.records_inserted_latest == 0
    assert result.error_message == "Provider is marked unavailable / unintegrated"

    after_health = health_tracker.get_health("grt")
    assert after_health.status == ProviderHealthStatus.UNAVAILABLE
    assert after_health.consecutive_failures == initial_failures  # no failure increment
