"""MJDTA's last rate of each day, newest first. The website compares today's rate with the day before."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.bullion import BullionRateObservation

IST = timezone(timedelta(hours=5, minutes=30))
PRODUCTS = ("MJDTA_GOLD_22K", "MJDTA_SILVER")


def get_daily_rates(db: Session, days: int = 8, now: datetime | None = None) -> dict[str, list[dict[str, Any]]]:
    """
    Days follow MJDTA's publication time in India, not when the rate was collected. `latest_price`'s own `previous_price`
    is the last different price, which can be days old, so it cannot be used for "since yesterday".
    """
    # MJDTA does not publish on Sundays and holidays, so look back further than the number of days wanted
    since = (now or datetime.now(timezone.utc)) - timedelta(days=days * 3)
    rows = db.execute(
        select(
            BullionRateObservation.product_id,
            BullionRateObservation.price,
            BullionRateObservation.source_published_at,
        )
        .where(
            BullionRateObservation.product_id.in_(PRODUCTS),
            BullionRateObservation.validation_status == "VALID",
            BullionRateObservation.source_published_at >= since,
        )
        .order_by(BullionRateObservation.source_published_at, BullionRateObservation.observed_at)
    ).all()
    by_product: dict[str, dict[str, float]] = {p: {} for p in PRODUCTS}
    for product_id, price, published in rows:
        utc = published.replace(tzinfo=timezone.utc) if published.tzinfo is None else published
        by_product[product_id][utc.astimezone(IST).date().isoformat()] = float(price)
    return {
        product: [{"date": day, "rate": rate} for day, rate in sorted(rates.items(), reverse=True)[:days]]
        for product, rates in by_product.items()
    }
