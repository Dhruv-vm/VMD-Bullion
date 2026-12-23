"""KJPL's contract symbols roll every few months, and today's high and low come from our own checks."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.bullion import Base
from app.models.bullion import BullionRateObservation
from app.services.bullion_service import IST, add_todays_range
from app.services.kjpl.city_parser import parse_kjpl_live_feed

DEC_22 = datetime(2026, 12, 22, 22, 0, tzinfo=IST)


def _contracts(*lines: str, now: datetime = DEC_22) -> dict[str, float]:
    payload = parse_kjpl_live_feed("\n".join(lines), reference_time=now)
    return {r.product_id: r.price for r in payload.city_rates}


@pytest.mark.parametrize("gold,silver", [("GOLDFEB", "SILVERMAR"), ("GOLDDEC", "SILVERDEC"), ("GOLD", "SILVER")])
def test_contracts_are_kept_whatever_month_they_are_named_for(gold, silver):
    found = _contracts(f"2|{gold}|124221|124252|124946|123344", f"2|{silver}|147070|147117|148792|145156")
    assert found == {"KJPL_GOLDDEC_INR_10G": 124252.0, "KJPL_SILVERDEC_INR_1KG": 147117.0}


def test_the_contract_expiring_soonest_wins():
    found = _contracts("2|GOLDAUG|129000|129100|129900|128000", "2|GOLDFEB|124221|124252|124946|123344")
    assert found == {"KJPL_GOLDDEC_INR_10G": 124252.0}


def test_other_symbols_are_still_reported_as_unknown():
    payload = parse_kjpl_live_feed("2|SILVER-F|1|2|3|1\n2|GOLDPETAL|1|2|3|1", reference_time=DEC_22)
    assert payload.city_rates == []
    assert {r["source_id"] for r in payload.unknown_records} == {"SILVER-F", "GOLDPETAL"}


def test_todays_range_ignores_yesterday_other_sources_and_rejected_prices():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    midnight = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)

    def seen(price, minutes, provider="kjpl", status="VALID"):
        return BullionRateObservation(
            city_code="CHENNAI", product_id="GOLD_100G_999", price=price, provider_id=provider,
            validation_status=status, observed_at=midnight + timedelta(minutes=minutes),
        )

    rates = [{"city_code": "CHENNAI", "product_id": "GOLD_100G_999"}, {"city_code": "MUMBAI", "product_id": "GOLD_100G_999"}]
    with Session(engine) as db:
        db.add_all([
            seen(12822.20, 1), seen(12739.10, 2), seen(12780.95, 3),
            seen(13500, -5), seen(9000, 4, provider="grt"), seen(1, 5, status="QUARANTINED"),
        ])
        db.commit()
        add_todays_range(rates, db)
    assert (rates[0]["day_high"], rates[0]["day_low"], rates[0]["day_checks"]) == (12822.20, 12739.10, 3)
    assert "day_high" not in rates[1]


def test_the_live_stream_must_not_be_compressed():
    import asyncio

    from app.api.routes.bullion import stream_bullion_updates

    response = asyncio.run(stream_bullion_updates(None))
    assert "no-transform" in response.headers["cache-control"]


LIVE_FILE = "\n".join([
    "3\t47\t-\t-\t12784.80\t-\t-\t-\t-\t-\t22-12-2026",
    "3\t48\t-\t-\t12767.80\t-\t-\t-\t-\t-\t22-12-2026",
    "2\tGOLDFEB\tGOLD\t123970\t124028\t124946\t123344\t123970\t\t\t-",
    "1\tSPOT-GOLD\tGOLD($)\t3589.41\t3589.79\t3629.99\t3567.62\t3589.41\t\t\t-",
    '4\t4\t-\t1\t0\t\t"12/22/2026 11:58:44 AM"\t-\t-\t-\t-',
])


def _poll(text=LIVE_FILE):
    import asyncio

    from app.services.kjpl.live_rate_service import CityLiveCollector

    asyncio.run(CityLiveCollector(fetch_txt_fn=lambda: text, fetch_rpanel_fn=lambda: None).poll_once())


def test_one_read_of_the_live_file_fills_every_row_and_newer_wins():
    from app.services.kjpl.live_rate_service import apply_live_updates

    _poll()
    now = datetime.now(timezone.utc)

    def saved(product, price, at, city="ALL_INDIA", **extra):
        return {"city_code": city, "product_id": product, "latest_price": price, "last_collected_at": at.isoformat(), **extra}

    old = now - timedelta(hours=2)
    rates = [
        saved("KJPL_GOLDDEC_INR_10G", 125370.0, old),
        saved("KJPL_SPOT_GOLD_USD", 3595.39, old),
        saved("GOLD_1KG_9999", 12797.95, old, day_high=12839.2, day_low=12790.0),
        saved("KJPL_SPOT_GOLD_USD", 3600.0, now + timedelta(minutes=1)),
        saved("MJDTA_GOLD_22K", 11540.0, old, city="CHENNAI"),
    ]
    apply_live_updates(rates)
    contract, spot, bar, newer_save, mjdta = rates
    assert (contract["latest_price"], contract["buy_price"], contract["per_gram_price"]) == (124028.0, 123970.0, 12402.8)
    assert (spot["latest_price"], spot["day_high"], spot["day_low"]) == (3589.79, 3629.99, 3567.62)
    assert (bar["latest_price"], bar["day_high"], bar["day_low"]) == (12784.80, 12839.2, 12784.80)
    assert newer_save["latest_price"] == 3600.0
    assert mjdta["latest_price"] == 11540.0


@pytest.mark.anyio
async def test_live_prices_are_streamed_without_a_full_snapshot(monkeypatch):
    import json

    from app.api.routes import bullion as routes
    from app.services.kjpl.city_parser import parse_kjpl_live_feed as parse
    from app.services.kjpl.live_rate_service import live_quote_cache

    class Request:
        ticks = 0

        async def is_disconnected(self):
            self.ticks += 1
            return self.ticks > 3

    async def tick(_seconds):
        if live_quote_cache.get_version() == start:
            live_quote_cache.update(parse(LIVE_FILE).city_rates, published_at=None, observed_at=datetime.now(timezone.utc))

    start = live_quote_cache.get_version()
    monkeypatch.setattr(routes.asyncio, "sleep", tick)
    events = [e async for e in routes._bullion_sse_generator(Request())]
    names = [e.split("\n", 1)[0] for e in events]
    assert names.count("event: snapshot") == 1
    assert names.count("event: live_rates") == 1
    sent = json.loads(next(e for e in events if e.startswith("event: live_rates")).split("data: ", 1)[1])
    assert {r["product_id"]: r["latest_price"] for r in sent}["KJPL_SPOT_GOLD_USD"] == 3589.79
