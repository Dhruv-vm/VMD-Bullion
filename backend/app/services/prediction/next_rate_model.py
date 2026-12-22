"""
Experimental estimate of the next MJDTA 22K rate.

The idea: Chennai's rate follows the world gold price in rupees, but is only published once or twice a day. When the
world price moves in between, the gap between the two drifts from its usual size, and the next rate tends to close it.

One input (how far the gap is from its recent average) and one ridge regression, refitted on every request from the
archived CSVs plus the database. The history is far too short for anything larger: XGBoost with the settings in
ml/training/train_model.py did worse than guessing "no change" on the most recent dates (tested 2026-12-22).

This is separate from EXPERIMENT_PROTOCOL_V1 and never writes to its forecast ledger.
"""
from __future__ import annotations

import bisect
import csv
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.bullion import BullionRateObservation
from app.services.prediction.mjdta_series import load_and_audit_mjdta_series, load_mjdta_observations_from_db
from app.services.sentiment.provenance import parse_utc_iso

REPO_ROOT = Path(__file__).resolve().parents[4]
KJPL_ARCHIVE = REPO_ROOT / "data/kjpl/kjpl_rates.csv"
MARKET_ARCHIVE = REPO_ROOT / "data/market/market_rates.csv"

TROY_OUNCE_GRAMS = 31.1034768
MIN_ROWS = 50
FIRST_TEST_ROW = 25
RECENT_TESTS = 14
GAP_WINDOW = 5
RIDGE_ALPHA = 5.0
MAX_DAYS_BETWEEN_RATES = timedelta(days=4)
MAX_SPOT_AGE = timedelta(hours=48)
# In a backtest, stop reading world prices this long before the next rate came out
CUTOFF_BEFORE_NEXT_RATE = timedelta(minutes=30)

Series = list[tuple[datetime, float]]


@dataclass(frozen=True)
class TrainingRow:
    published_at: datetime
    rate: float
    next_rate: float
    gap_drift: float

    @property
    def target(self) -> float:
        return math.log(self.next_rate / self.rate)


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def load_rates(db: Session, archive: Path = KJPL_ARCHIVE) -> Series:
    """Every published MJDTA 22K rate, oldest first: the CSV archive, then the database from where the archive ends."""
    rates: Series = []
    if archive.exists():
        observations, _ = load_and_audit_mjdta_series(archive)
        rates = [
            (o.inferred_published_at_utc, o.gold_mjdta_inr_per_g)
            for o in observations
            if o.is_eligible_publication and o.inferred_published_at_utc
        ]
    observations, _ = load_mjdta_observations_from_db(db)
    # The archive records publication to the minute and the database to the second, so allow for that overlap
    archive_end = rates[-1][0] + timedelta(minutes=1) if rates else None
    rates += [
        (o.source_published_at_utc, o.gold_mjdta_inr_per_g)
        for o in observations
        if o.is_eligible_publication
        and o.source_published_at_utc
        and (archive_end is None or o.source_published_at_utc > archive_end)
    ]
    return sorted(rates)


def load_world_price(db: Session, archive: Path = MARKET_ARCHIVE) -> Series:
    """World gold price in rupees per gram, oldest first."""
    prices: Series = []
    if archive.exists():
        with archive.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                seen = parse_utc_iso(row.get("observed_at"))
                try:
                    value = float(row["xauusd"]) * float(row["usdinr"]) / TROY_OUNCE_GRAMS
                except (KeyError, TypeError, ValueError):
                    continue
                if seen and value > 0:
                    prices.append((_utc(seen), value))
    archive_end = max((t for t, _ in prices), default=None)

    rows = db.execute(
        select(
            BullionRateObservation.product_id, BullionRateObservation.price, BullionRateObservation.observed_at
        )
        .where(
            BullionRateObservation.product_id.in_(["KJPL_SPOT_GOLD_USD", "KJPL_SPOT_USDINR"]),
            BullionRateObservation.validation_status == "VALID",
        )
        # The dollar rate sorts after gold for the same snapshot, so read it first
        .order_by(BullionRateObservation.observed_at, BullionRateObservation.product_id.desc())
    ).all()
    usdinr: float | None = None
    for product_id, price, observed_at in rows:
        if product_id == "KJPL_SPOT_USDINR":
            usdinr = float(price)
        elif usdinr is not None:
            seen = _utc(observed_at)
            if archive_end is None or seen > archive_end:
                prices.append((seen, float(price) * usdinr / TROY_OUNCE_GRAMS))
    return sorted(prices)


def _price_at(prices: Series, times: list[datetime], moment: datetime) -> float | None:
    """The last world price known at that moment, or None if it was already too old."""
    i = bisect.bisect_right(times, moment) - 1
    if i < 0 or moment - times[i] > MAX_SPOT_AGE:
        return None
    return prices[i][1]


def build_rows(rates: Series, prices: Series, now: datetime) -> tuple[list[TrainingRow], float | None]:
    """Training rows, plus today's gap drift for the rate that has not been published yet."""
    times = [t for t, _ in prices]
    gaps: list[float] = []
    rows: list[TrainingRow] = []
    for i, (published_at, rate) in enumerate(rates):
        upcoming = rates[i + 1] if i + 1 < len(rates) else None
        moment = upcoming[0] - CUTOFF_BEFORE_NEXT_RATE if upcoming else now
        price = _price_at(prices, times, moment)
        if price is None:
            continue
        gap = math.log(rate / price)
        drift = gap - sum(gaps[-GAP_WINDOW:]) / GAP_WINDOW if len(gaps) >= GAP_WINDOW else None
        gaps.append(gap)
        if upcoming is None:
            return rows, drift
        if drift is not None and upcoming[0] - published_at <= MAX_DAYS_BETWEEN_RATES:
            rows.append(TrainingRow(published_at, rate, upcoming[1], drift))
    return rows, None


def fit_predict(train: list[TrainingRow], drift: float) -> float:
    """Ridge regression on the one standardised input. Returns the predicted log change."""
    x = np.array([r.gap_drift for r in train])
    y = np.array([r.target for r in train])
    scale = x.std() or 1.0
    z = (x - x.mean()) / scale
    slope = float(z @ (y - y.mean()) / (z @ z + RIDGE_ALPHA))
    return float(y.mean()) + slope * (drift - float(x.mean())) / float(scale)


def _score(tests: list[tuple[TrainingRow, float]]) -> dict[str, Any] | None:
    if not tests:
        return None
    model = [abs(r.rate * math.exp(p) - r.next_rate) for r, p in tests]
    same = [abs(r.rate - r.next_rate) for r, _ in tests]
    moved = [(r, p) for r, p in tests if r.next_rate != r.rate]
    return {
        "tests": len(tests),
        "average_error": round(float(np.mean(model)), 1),
        "average_error_if_unchanged": round(float(np.mean(same)), 1),
        "direction_right": sum((p > 0) == (r.target > 0) for r, p in moved),
        "direction_tests": len(moved),
    }


def estimate_next_rate(db: Session, now: datetime | None = None) -> dict[str, Any]:
    now = _utc(now or datetime.now(timezone.utc))
    rates = load_rates(db)
    prices = load_world_price(db)
    rows, drift = build_rows(rates, prices, now)

    result: dict[str, Any] = {
        "status": "COLLECTING",
        "product_id": "MJDTA_GOLD_22K",
        "training_rows": len(rows),
        "required_rows": MIN_ROWS,
        "current_rate": rates[-1][1] if rates else None,
        "current_rate_published_at": rates[-1][0].isoformat() if rates else None,
        "world_price_at": prices[-1][0].isoformat() if prices else None,
        "estimate": None,
        "likely_low": None,
        "likely_high": None,
        "all_tests": None,
        "recent_tests": None,
    }
    if len(rows) < MIN_ROWS:
        return result

    # Each past rate is predicted only from the rows before it
    tests = [(rows[i], fit_predict(rows[:i], rows[i].gap_drift)) for i in range(FIRST_TEST_ROW, len(rows))]
    result["all_tests"] = _score(tests)
    result["recent_tests"] = _score(tests[-RECENT_TESTS:])
    if drift is None:
        result["status"] = "WORLD_PRICE_TOO_OLD"
        return result

    estimate = rates[-1][1] * math.exp(fit_predict(rows, drift))
    # Eight in ten past misses were smaller than this
    margin = float(np.quantile([abs(r.rate * math.exp(p) - r.next_rate) for r, p in tests], 0.8))
    result.update(
        status="EXPERIMENTAL",
        estimate=round(estimate),
        likely_low=round(estimate - margin),
        likely_high=round(estimate + margin),
    )
    return result
