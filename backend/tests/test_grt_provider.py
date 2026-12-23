"""GRT rates: off by default, read once per run, and kept apart from the KJPL and MJDTA rates."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.db.session as db_session
from app.db.base import Base
from app.models.bullion import BullionLatestRate, BullionRateObservation
from app.services.kjpl.persistence import seed_bullion_metadata
from app.services.providers.base import RawPayload
from app.services.providers import ingestion as ingestion_module
from app.services.providers.comparison import RateComparisonEngine
from app.services.providers.grt import adapter as grt_module
from app.services.providers.grt.adapter import GRTAdapter, GRTRateError, extract_gold_rate, seed_grt_products
from app.services.providers.health import ProviderHealthTracker
from app.services.providers.ingestion import ProviderIngestionService

PAGE = (Path(__file__).parent / "fixtures" / "grt" / "gold_rate_page.html").read_text(encoding="utf-8")


def _payload(content: str = PAGE) -> RawPayload:
    return RawPayload(
        provider_id="grt", content=content, fetched_at=datetime.now(timezone.utc), endpoint_url="https://www.grtjewels.com/"
    )


@pytest.fixture
def grt(monkeypatch):
    monkeypatch.setenv("GRT_ENABLED", "true")
    # A private tracker, so that switching GRT on here does not leak into other tests
    tracker = ProviderHealthTracker()
    monkeypatch.setattr(grt_module, "health_tracker", tracker)
    monkeypatch.setattr(ingestion_module, "health_tracker", tracker)
    return GRTAdapter()


@pytest.fixture
def session(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'grt.db'}")
    Base.metadata.create_all(engine)
    maker = sessionmaker(bind=engine)
    monkeypatch.setattr(db_session, "SessionLocal", maker)
    with maker() as s:
        seed_bullion_metadata(s)
        seed_grt_products(s)
        yield s
    engine.dispose()


def test_off_by_default_and_makes_no_request(monkeypatch):
    monkeypatch.delenv("GRT_ENABLED", raising=False)
    monkeypatch.setattr(grt_module.requests, "get", lambda *a, **k: pytest.fail("GRT was contacted while off"))
    adapter = GRTAdapter()
    assert adapter.is_available is False
    assert adapter.fetch_raw().http_status == 503


def test_reads_all_seven_rates(grt):
    rates = {o.source_product_id: o.quoted_price for o in grt.parse(_payload())}
    assert rates == {
        "GRT_GOLD_24K": Decimal("12598"), "GRT_GOLD_22K": Decimal("11540"), "GRT_GOLD_18K": Decimal("9449"),
        "GRT_GOLD_14K": Decimal("7349"), "GRT_GOLD_9K": Decimal("4724"), "GRT_PLATINUM": Decimal("5403"),
        "GRT_SILVER": Decimal("160"),
    }


@pytest.mark.parametrize("page", ["<html></html>", PAGE.replace("22 KT", "21 KT"), PAGE.replace('\\"unit\\":\\"G\\"', '\\"unit\\":\\"KG\\"')])
def test_a_changed_page_is_an_error_not_a_wrong_rate(grt, page):
    with pytest.raises(GRTRateError):
        grt.parse(_payload(page))


def test_a_refusal_stops_the_run(grt, monkeypatch):
    calls = []

    def refuse(*args, **kwargs):
        calls.append(args)
        return SimpleNamespace(status_code=403, headers={}, text="")

    monkeypatch.setattr(grt_module.requests, "get", refuse)
    with pytest.raises(GRTRateError, match="refused"):
        grt.fetch_raw()
    assert len(calls) == 1


def test_an_impossible_price_is_set_aside(grt):
    page = PAGE.replace("11540", "115")
    results = {o.source_product_id: v.is_valid for o, v in grt.validate(grt.parse(_payload(page)))}
    assert results["GRT_GOLD_22K"] is False
    assert results["GRT_GOLD_24K"] is True


def test_rates_are_stored_under_grt_and_unchanged_rates_stay_fresh(grt, session):
    first = ProviderIngestionService.ingest_provider(grt, session, raw=_payload())
    assert (first.status, first.records_inserted_latest) == ("SUCCESS", 7)
    second = ProviderIngestionService.ingest_provider(grt, session, raw=_payload())
    assert (second.status, second.skipped_duplicates) == ("SUCCESS", 7)

    rows = session.execute(select(BullionLatestRate)).scalars().all()
    assert {r.provider_id for r in rows} == {"grt"}
    assert not {r.product_id for r in rows} & {"MJDTA_GOLD_22K", "GOLD_100G_999", "MJDTA_SILVER"}

    latest = {o.canonical_product_id: o for o in grt.get_latest_observations()}
    assert latest["GRT_GOLD_22K"].price_per_gram == Decimal("11540")
    assert latest["GRT_GOLD_22K"].has_source_timestamp is False
    # Just checked, but GRT states no publication time, so never "LIVE"
    assert RateComparisonEngine._serialize_rate_item(latest["GRT_GOLD_24K"]).freshness_status != "LIVE"
    checked = max(r.last_verified_at for r in rows).replace(tzinfo=timezone.utc)
    assert latest["GRT_GOLD_22K"].observed_at == checked


def test_only_the_current_and_previous_rate_are_kept(grt, session):
    for price in ("11540", "11600", "11580"):
        result = ProviderIngestionService.ingest_provider(grt, session, raw=_payload(PAGE.replace("11540", price)))
        assert result.status == "SUCCESS"
    row = session.execute(select(BullionLatestRate).where(BullionLatestRate.product_id == "GRT_GOLD_22K")).scalar_one()
    assert (row.previous_price, row.latest_price) == (Decimal("11600"), Decimal("11580"))
    assert session.execute(select(BullionRateObservation)).first() is None
