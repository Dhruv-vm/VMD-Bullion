from __future__ import annotations

import os
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import pytest
from sqlalchemy import create_engine, select, text, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker, Session
from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient

from app.models.bullion import (
    BullionCity,
    BullionProduct,
    BullionLatestRate,
    BullionRateObservation,
)
from app.services.providers.base import (
    NormalizedObservation,
    MetalType,
    PurityClass,
    UnitBasis,
    RateTypeClass,
    GstStatus,
)
from app.services.providers.persistence import persist_normalized_observations
from app.services.bullion_service import (
    get_latest_city_rates,
    get_provider_history,
)
from app.main import app

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _setup_isolated_db(tmp_path: Path, db_name: str = "test_p09.db"):
    db_file = tmp_path / db_name
    db_url = f"sqlite:///{db_file}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    SessionClass = sessionmaker(bind=engine)
    return engine, SessionClass, db_url


def _make_obs(
    provider_id: str,
    provider_name: str,
    price: Decimal,
    city_code: str = "CHENNAI",
    product_id: str = "GOLD_100G_999",
    metal: MetalType = MetalType.GOLD,
    purity_class: PurityClass = PurityClass.P24K_9990,
    fineness: Decimal = Decimal("0.9990"),
    rate_type_class: RateTypeClass = RateTypeClass.RETAIL_CASH,
    gst_status: GstStatus = GstStatus.EXCLUSIVE,
    t: datetime | None = None,
) -> NormalizedObservation:
    t = t or datetime(2026, 11, 29, 6, 0, tzinfo=timezone.utc)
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
        source_published_at=t,
        observed_at=t,
        comparability_hash=chash,
    )


def test_alembic_migration_and_rollback_safety(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """
    Test Step 5: Implement isolated migration and rollback tests.
    1. Upgrades to pre-P0.9 revision c1f8a3d5e7b2.
    2. Verifies bullion_latest_rates does NOT have provider_id.
    3. Upgrades to d2e4f6a8b1c0 (head).
    4. Verifies provider_id column and uq_bullion_provider_city_product exist.
    5. Downgrades to c1f8a3d5e7b2 and verifies clean rollback.
    6. Re-upgrades to head.
    """
    db_file = tmp_path / "migration_test.db"
    db_url = f"sqlite:///{db_file}"
    monkeypatch.setenv("MIGRATION_DATABASE_URL", db_url)

    cfg = AlembicConfig(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    engine = create_engine(db_url)

    # 1. Upgrade to pre-P0.9 state (c1f8a3d5e7b2)
    alembic_command.upgrade(cfg, "c1f8a3d5e7b2")

    insp = inspect(engine)
    cols_latest = {col["name"] for col in insp.get_columns("bullion_latest_rates")}
    cols_obs = {col["name"] for col in insp.get_columns("bullion_rate_observations")}

    assert "provider_id" not in cols_latest, "pre-P0.9 bullion_latest_rates should not have provider_id"
    assert "provider_id" not in cols_obs, "pre-P0.9 bullion_rate_observations should not have provider_id"

    # 2. Upgrade to head (d2e4f6a8b1c0)
    alembic_command.upgrade(cfg, "d2e4f6a8b1c0")

    insp = inspect(engine)
    cols_latest_upgraded = {col["name"] for col in insp.get_columns("bullion_latest_rates")}
    cols_obs_upgraded = {col["name"] for col in insp.get_columns("bullion_rate_observations")}

    assert "provider_id" in cols_latest_upgraded, "upgraded bullion_latest_rates must have provider_id"
    assert "provider_id" in cols_obs_upgraded, "upgraded bullion_rate_observations must have provider_id"

    uqs = {uq["name"] for uq in insp.get_unique_constraints("bullion_latest_rates")}
    assert "uq_bullion_provider_city_product" in uqs

    # 3. Rollback to c1f8a3d5e7b2
    alembic_command.downgrade(cfg, "c1f8a3d5e7b2")

    insp = inspect(engine)
    cols_latest_downgraded = {col["name"] for col in insp.get_columns("bullion_latest_rates")}
    cols_obs_downgraded = {col["name"] for col in insp.get_columns("bullion_rate_observations")}

    assert "provider_id" not in cols_latest_downgraded, "downgraded bullion_latest_rates must drop provider_id"
    assert "provider_id" not in cols_obs_downgraded, "downgraded bullion_rate_observations must drop provider_id"

    # 4. Re-upgrade to head
    alembic_command.upgrade(cfg, "head")
    engine.dispose()


def test_dual_provider_simultaneous_latest_rates(tmp_path: Path):
    """
    Test Step 6: Test simultaneous observations from two providers for equivalent instruments.
    Verifies that two independent providers publishing quotes for the exact same
    canonical product and city coexist in bullion_latest_rates without collision.
    """
    engine, SessionClass, _ = _setup_isolated_db(tmp_path, "dual_provider.db")
    from app.db.base import Base
    Base.metadata.create_all(bind=engine)

    with SessionClass() as session:
        # Seed test city and product
        session.add(BullionCity(city_code="CHENNAI", display_name="Chennai", state="TN", sort_order=1))
        session.add(BullionProduct(
            product_id="GOLD_100G_999",
            product_name="Gold 100g 999",
            metal="GOLD",
            purity=Decimal("0.9990"),
            weight=Decimal("1.0000"),
            unit="1g",
            rate_type="RETAIL",
            is_active=True,
        ))
        session.commit()

        obs_kjpl = _make_obs("kjpl", "KJPL Bullion", Decimal("14166.30"))
        obs_prov_b = _make_obs("prov_b", "Provider Beta", Decimal("14185.00"))

        res1 = persist_normalized_observations([obs_kjpl], session)
        assert res1["inserted_latest"] == 1
        assert res1["inserted_observations"] == 1

        res2 = persist_normalized_observations([obs_prov_b], session)
        assert res2["inserted_latest"] == 1
        assert res2["inserted_observations"] == 1

        # Verify BOTH providers have latest rate records for the exact same city and product
        rates = session.execute(
            select(BullionLatestRate)
            .where(
                BullionLatestRate.city_code == "CHENNAI",
                BullionLatestRate.product_id == "GOLD_100G_999",
            )
            .order_by(BullionLatestRate.provider_id)
        ).scalars().all()

        assert len(rates) == 2, "Both providers must exist in bullion_latest_rates simultaneously"
        assert rates[0].provider_id == "kjpl"
        assert rates[0].latest_price == Decimal("14166.30")
        assert rates[1].provider_id == "prov_b"
        assert rates[1].latest_price == Decimal("14185.00")

    engine.dispose()


def test_unique_constraint_enforcement_per_provider(tmp_path: Path):
    """
    Test that duplicate records for the SAME provider trigger unique constraint violation,
    confirming uq_bullion_provider_city_product works as expected.
    """
    engine, SessionClass, _ = _setup_isolated_db(tmp_path, "constraint_test.db")
    from app.db.base import Base
    Base.metadata.create_all(bind=engine)

    with SessionClass() as session:
        session.add(BullionCity(city_code="CHENNAI", display_name="Chennai", state="TN", sort_order=1))
        session.add(BullionProduct(
            product_id="GOLD_100G_999",
            product_name="Gold 100g 999",
            metal="GOLD",
            purity=Decimal("0.9990"),
            weight=Decimal("1.0000"),
            unit="1g",
            rate_type="RETAIL",
            is_active=True,
        ))
        session.commit()

        # Add first record for prov_b
        session.add(BullionLatestRate(
            provider_id="prov_b",
            city_code="CHENNAI",
            product_id="GOLD_100G_999",
            latest_price=Decimal("14185.00"),
            change_inr=Decimal("0.00"),
            change_pct=Decimal("0.0000"),
            currency="INR",
            unit="1g",
            rate_type="RETAIL",
            validation_status="VALID",
            freshness_status="FRESH",
            source_url="http://example.com",
        ))
        session.commit()

        # Attempting duplicate insert for the SAME provider_id must raise IntegrityError
        session.add(BullionLatestRate(
            provider_id="prov_b",
            city_code="CHENNAI",
            product_id="GOLD_100G_999",
            latest_price=Decimal("14190.00"),
            change_inr=Decimal("0.00"),
            change_pct=Decimal("0.0000"),
            currency="INR",
            unit="1g",
            rate_type="RETAIL",
            validation_status="VALID",
            freshness_status="FRESH",
            source_url="http://example.com",
        ))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

    engine.dispose()


def test_provider_filtered_latest_rates_and_history(tmp_path: Path):
    """
    Test Step 7: Verify latest-rate selection and historical queries.
    1. Tests filtering get_latest_city_rates by provider_id.
    2. Tests filtering get_provider_history by provider_id.
    """
    engine, SessionClass, _ = _setup_isolated_db(tmp_path, "filter_test.db")
    from app.db.base import Base
    Base.metadata.create_all(bind=engine)

    with SessionClass() as session:
        session.add(BullionCity(city_code="CHENNAI", display_name="Chennai", state="TN", sort_order=1))
        session.add(BullionProduct(
            product_id="GOLD_100G_999",
            product_name="Gold 100g 999",
            metal="GOLD",
            purity=Decimal("0.9990"),
            weight=Decimal("1.0000"),
            unit="1g",
            rate_type="RETAIL",
            is_active=True,
        ))
        session.commit()

        obs_kjpl = _make_obs("kjpl", "KJPL", Decimal("14166.30"))
        obs_prov_b = _make_obs("prov_b", "Provider Beta", Decimal("14185.00"))

        persist_normalized_observations([obs_kjpl, obs_prov_b], session)

        # 1. Filter get_latest_city_rates by provider_id="kjpl"
        kjpl_rates = get_latest_city_rates(city_code="CHENNAI", provider_id="kjpl", db=session)
        assert len(kjpl_rates) == 1
        assert kjpl_rates[0]["provider_id"] == "kjpl"
        assert kjpl_rates[0]["latest_price"] == 14166.30

        # 2. Filter get_latest_city_rates by provider_id="prov_b"
        prov_b_rates = get_latest_city_rates(city_code="CHENNAI", provider_id="prov_b", db=session)
        assert len(prov_b_rates) == 1
        assert prov_b_rates[0]["provider_id"] == "prov_b"
        assert prov_b_rates[0]["latest_price"] == 14185.00

        # 3. Unfiltered get_latest_city_rates returns both
        all_rates = get_latest_city_rates(city_code="CHENNAI", db=session)
        assert len(all_rates) == 2

        # 4. History isolation
        kjpl_hist = get_provider_history(provider_id="kjpl", city_code="CHENNAI", db=session)
        assert kjpl_hist["total_count"] == 1
        assert kjpl_hist["items"][0]["provider_id"] == "kjpl"

        prov_b_hist = get_provider_history(provider_id="prov_b", city_code="CHENNAI", db=session)
        assert prov_b_hist["total_count"] == 1
        assert prov_b_hist["items"][0]["provider_id"] == "prov_b"

    engine.dispose()


def test_kjpl_backward_compatibility_persistence(tmp_path: Path):
    """
    Test Step 4: Ensure KJPL existing records and queries continue to work.
    Verifies that the existing KJPL persistence pipeline works without regression,
    populates provider_id="kjpl", and maintains all expected latest snapshot state.
    """
    engine, SessionClass, _ = _setup_isolated_db(tmp_path, "kjpl_compat.db")
    from app.db.base import Base
    Base.metadata.create_all(bind=engine)

    import app.services.kjpl.persistence as P
    import app.services.kjpl.city_schemas as cs
    from app.services.kjpl.city_parser import _build_validated_item

    with SessionClass() as session:
        P.seed_bullion_metadata(session)

        t = datetime(2026, 11, 29, 4, 30, tzinfo=timezone.utc)
        item = _build_validated_item(
            city_code="CHENNAI",
            city_display_name="Chennai",
            product_id="MJDTA_GOLD_22K",
            product_name="MJDTA Gold 22K",
            metal="GOLD",
            purity=0.9160,
            weight=1.0,
            unit="1g",
            rate_type="MJDTA_BENCHMARK",
            price=11720.0,
            currency="INR",
            source_product_id="MJDTA_GOLD",
            raw_source_name="MJDTA GOLD (Without GST)",
        )
        payload = cs.ParsedKJPLPayload(
            observed_at=t,
            pipeline="MJDTA",
            source_updated_time="10:00 am",
            source_updated_at=t,
            market_status="OPEN",
            rate_display_enabled=True,
            city_rates=[item],
            quarantined_rates=[],
            raw_products_count=1,
            extraction_errors=[],
        )

        res = P.persist_parsed_payload(payload, session=session, source_key="KJPL_MJDTA", mirror_csv=False)
        assert res["records_inserted"] == 1

        # Verify BullionLatestRate has provider_id="kjpl"
        latest = session.execute(
            select(BullionLatestRate).where(
                BullionLatestRate.city_code == "CHENNAI",
                BullionLatestRate.product_id == "MJDTA_GOLD_22K",
            )
        ).scalar_one_or_none()

        assert latest is not None
        assert latest.provider_id == "kjpl"
        assert latest.latest_price == Decimal("11720.00")

        # Verify BullionRateObservation has provider_id="kjpl"
        obs = session.execute(
            select(BullionRateObservation).where(
                BullionRateObservation.city_code == "CHENNAI",
                BullionRateObservation.product_id == "MJDTA_GOLD_22K",
            )
        ).scalar_one_or_none()

        assert obs is not None
        assert obs.provider_id == "kjpl"
        assert obs.source_name == "KJPL"

    engine.dispose()


def test_api_provider_filtering():
    """
    Test Step 8: Review API responses and dashboard assumptions.
    Verifies that the /api/bullion/city-rates endpoint accepts provider query param.
    """
    client = TestClient(app)

    # 1. Query city-rates with provider=kjpl
    resp_kjpl = client.get("/api/bullion/city-rates?provider=kjpl")
    assert resp_kjpl.status_code == 200
    data_kjpl = resp_kjpl.json()
    assert isinstance(data_kjpl, list)
    for item in data_kjpl:
        assert item["provider_id"] == "kjpl"

    # 2. Query provider-history with provider=kjpl
    resp_hist = client.get("/api/bullion/provider-history?provider=kjpl&limit=10")
    assert resp_hist.status_code == 200
    data_hist = resp_hist.json()
    assert "items" in data_hist
    assert "total_count" in data_hist
