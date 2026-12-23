"""Today's rate is compared with the last rate of the day before, by MJDTA's publication time in India."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
import app.models  # noqa: F401
from app.models.bullion import BullionRateObservation
from app.services.daily_rates import get_daily_rates
from app.services.kjpl.persistence import seed_bullion_metadata

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        seed_bullion_metadata(session)
        yield session


def _add(db, price, published, product="MJDTA_GOLD_22K", status="VALID"):
    db.add(BullionRateObservation(
        city_code="CHENNAI", product_id=product, price=price, currency="INR", unit="1g", rate_type="MJDTA_BENCHMARK",
        source_published_at=published, observed_at=published, validation_status=status,
    ))
    db.commit()


def test_last_rate_of_each_indian_day_newest_first(db):
    _add(db, 11500, datetime(2026, 12, 21, 4, 5, tzinfo=timezone.utc))
    _add(db, 11520, datetime(2026, 12, 21, 11, 40, tzinfo=timezone.utc))
    # 11:30 pm UTC on the 21st is already the 22nd in India
    _add(db, 11540, datetime(2026, 12, 21, 23, 30, tzinfo=timezone.utc))
    _add(db, 11560, datetime(2026, 12, 23, 4, 39, tzinfo=timezone.utc))
    assert get_daily_rates(db, now=NOW)["MJDTA_GOLD_22K"] == [
        {"date": "2026-12-23", "rate": 11560.0},
        {"date": "2026-12-22", "rate": 11540.0},
        {"date": "2026-12-21", "rate": 11520.0},
    ]


def test_an_unchanged_silver_rate_is_kept_for_both_days(db):
    _add(db, 160, datetime(2026, 12, 22, 4, 2, tzinfo=timezone.utc), "MJDTA_SILVER")
    _add(db, 160, datetime(2026, 12, 23, 4, 39, tzinfo=timezone.utc), "MJDTA_SILVER")
    assert [d["rate"] for d in get_daily_rates(db, now=NOW)["MJDTA_SILVER"]] == [160.0, 160.0]


def test_quarantined_rates_are_left_out(db):
    _add(db, 99999, datetime(2026, 12, 23, 4, 39, tzinfo=timezone.utc), status="QUARANTINED")
    assert get_daily_rates(db, now=NOW)["MJDTA_GOLD_22K"] == []
