"""
Experimental estimate of the next MJDTA 22K rate.

The idea: Chennai's rate follows the world gold price in rupees, but is only published once or twice a day. When the
world price moves in between, the gap between the two drifts from its usual size, and the next rate tends to close it.

One input (how far the gap is from its recent average) and one ridge regression, refitted on every request from the
archived CSVs plus the database. The history is far too short for anything larger: XGBoost with the settings in
ml/training/train_model.py did worse than guessing "no change" on the most recent dates (tested 2026-12-22).

News is tested beside it as a second input: of the stories seen in the day before a rate, how many could push gold up
against down. The estimate uses news only once that clearly beats the same model without it (see `_news_test`). On
2026-12-23 it made no difference: 91.6 rupees average miss with news against 91.5 without, over 21 rates.

A price trend (the rate's own change over 1 to 7 rates, or the world price's over 1 to 7 days) was tried as a second input
on 2026-12-23 and left out: all nine versions missed by 3 to 7 rupees more.

A past rate counts for less when its world price was already hours old: half as much at 12 hours. Over 41 rates up to
2026-12-24 this missed by about 3 rupees less, which is still within luck (the standard error is 2), and it was behind on the
last 14. Both versions are compared every morning.

This is separate from EXPERIMENT_PROTOCOL_V1 and never writes to its forecast ledger.
"""
from __future__ import annotations

import bisect
import csv
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.bullion import BullionRateObservation
from app.models.research import NewsArticleRecord, NewsLabelRecord
from app.services.kjpl.live_rate_service import live_quote_cache
from app.services.prediction.mjdta_series import load_and_audit_mjdta_series, load_mjdta_observations_from_db
from app.services.sentiment.gold_impact import evaluate_gold_impact
from app.services.sentiment.provenance import parse_utc_iso

REPO_ROOT = Path(__file__).resolve().parents[4]
KJPL_ARCHIVE = REPO_ROOT / "data/kjpl/kjpl_rates.csv"
MARKET_ARCHIVE = REPO_ROOT / "data/market/market_rates.csv"
NEWS_ARCHIVE = REPO_ROOT / "data/news/news_archive_audited.csv"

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

NEWS_WINDOW = timedelta(hours=24)
# The archive kept only publication times, so assume its stories were readable two hours later
ARCHIVE_NEWS_DELAY = timedelta(hours=2)
FIRST_NEWS_TEST_ROW = 15
MIN_NEWS_TESTS = 30

IST = timezone(timedelta(hours=5, minutes=30))
DAYS_SHOWN = 7
# To say how far the world price has moved since a rate came out, a price from about that time is needed
MAX_AGE_AT_PUBLICATION = timedelta(hours=3)
# A past rate counts half as much when its world price was this old
HALF_TRUST_AGE = timedelta(hours=12)

Series = list[tuple[datetime, float]]


@dataclass(frozen=True)
class TrainingRow:
    published_at: datetime
    rate: float
    next_rate: float
    gap_drift: float
    cutoff: datetime
    price_age: timedelta = timedelta(0)

    @property
    def target(self) -> float:
        return math.log(self.next_rate / self.rate)

    @property
    def trust(self) -> float:
        return 1 / (1 + self.price_age / HALF_TRUST_AGE)


@dataclass(frozen=True)
class Story:
    seen_at: datetime
    impact: str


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

    # The live price the board shows, when this server is reading KJPL's feed
    live = {q["product_id"]: q for q in live_quote_cache.get_all()}
    gold, dollar = live.get("KJPL_SPOT_GOLD_USD"), live.get("KJPL_SPOT_USDINR")
    if gold and dollar:
        seen = _utc(datetime.fromisoformat(gold["last_collected_at"]))
        prices.append((seen, gold["latest_price"] * dollar["latest_price"] / TROY_OUNCE_GRAMS))
    return sorted(prices)


@lru_cache(maxsize=2)
def _archived_stories(archive: Path) -> tuple[Story, ...]:
    """One entry per story, however many papers ran it. Daily price round-ups are not news."""
    if not archive.exists():
        return ()
    found: dict[str, tuple[datetime, set[str]]] = {}
    with archive.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            published = parse_utc_iso(row.get("published_at"))
            if not published or row.get("provenance_status") in ("SYNTHETIC_FIXTURE", "DUPLICATE", "INVALID"):
                continue
            label = evaluate_gold_impact(title=row["title"], published_at=published)
            if label["is_price_report"]:
                continue
            first, impacts = found.get(row["story_cluster_id"], (published, set()))
            found[row["story_cluster_id"]] = (min(first, published), impacts | {label["gold_impact"]})
    return tuple(Story(_utc(first) + ARCHIVE_NEWS_DELAY, _overall(impacts)) for first, impacts in found.values())


def _overall(impacts: set[str]) -> str:
    if {"BULLISH", "BEARISH"} <= impacts:
        return "MIXED"
    return next((i for i in ("BULLISH", "BEARISH") if i in impacts), "UNKNOWN")


def load_stories(db: Session, archive: Path = NEWS_ARCHIVE) -> list[Story]:
    stories = list(_archived_stories(archive))
    try:
        rows = db.execute(
            select(
                NewsLabelRecord.story_cluster_id,
                NewsLabelRecord.gold_impact,
                NewsLabelRecord.is_price_report,
                func.min(NewsArticleRecord.first_seen_at),
            )
            .join(NewsArticleRecord, NewsArticleRecord.story_cluster_id == NewsLabelRecord.story_cluster_id)
            .where(NewsLabelRecord.model_name == "deterministic_rules_v2", NewsArticleRecord.first_seen_at.is_not(None))
            .group_by(
                NewsLabelRecord.story_cluster_id,
                NewsLabelRecord.gold_impact,
                NewsLabelRecord.is_price_report,
            )
        ).all()
    except SQLAlchemyError:
        db.rollback()
        return stories
    found: dict[str, tuple[datetime, set[str]]] = {}
    for cluster, impact, is_price_report, seen in rows:
        if not is_price_report:
            first, impacts = found.get(cluster, (_utc(seen), set()))
            found[cluster] = (min(first, _utc(seen)), impacts | {impact})
    return stories + [Story(first, _overall(impacts)) for first, impacts in found.values()]


def news_balance(stories: list[Story], moment: datetime) -> float | None:
    """From -1 (every story could push gold down) to 1 (all up), or None when no news was collected that day."""
    recent = [s.impact for s in stories if moment - NEWS_WINDOW <= s.seen_at <= moment]
    if not recent:
        return None
    up, down = recent.count("BULLISH"), recent.count("BEARISH")
    return (up - down) / (up + down) if up + down else 0.0


def _price_at(prices: Series, times: list[datetime], moment: datetime) -> tuple[float, timedelta] | None:
    """The last world price known at that moment and its age, or None if it was already too old."""
    i = bisect.bisect_right(times, moment) - 1
    if i < 0 or moment - times[i] > MAX_SPOT_AGE:
        return None
    return prices[i][1], moment - times[i]


def build_rows(rates: Series, prices: Series, now: datetime) -> tuple[list[TrainingRow], float | None]:
    """Training rows, plus today's gap drift for the rate that has not been published yet."""
    times = [t for t, _ in prices]
    gaps: list[float] = []
    rows: list[TrainingRow] = []
    for i, (published_at, rate) in enumerate(rates):
        upcoming = rates[i + 1] if i + 1 < len(rates) else None
        moment = upcoming[0] - CUTOFF_BEFORE_NEXT_RATE if upcoming else now
        found = _price_at(prices, times, moment)
        if found is None:
            continue
        price, age = found
        gap = math.log(rate / price)
        drift = gap - sum(gaps[-GAP_WINDOW:]) / GAP_WINDOW if len(gaps) >= GAP_WINDOW else None
        gaps.append(gap)
        if upcoming is None:
            return rows, drift
        if drift is not None and upcoming[0] - published_at <= MAX_DAYS_BETWEEN_RATES:
            rows.append(TrainingRow(published_at, rate, upcoming[1], drift, moment, age))
    return rows, None


def _ridge(inputs: np.ndarray, targets: np.ndarray, trust: np.ndarray, today: np.ndarray) -> float:
    """Ridge regression on standardised inputs, with less trusted rows counting for less. Returns the predicted log change."""
    share = trust * len(trust) / trust.sum()  # Adds up to the number of rows, so the ridge is as strong as without it
    middle = np.average(inputs, axis=0, weights=share)
    scale = np.sqrt(np.average((inputs - middle) ** 2, axis=0, weights=share))
    scale[scale == 0] = 1.0
    z = (inputs - middle) / scale
    base = float(np.average(targets, weights=share))
    weighted = z.T * share
    slopes = np.linalg.solve(weighted @ z + RIDGE_ALPHA * np.eye(z.shape[1]), weighted @ (targets - base))
    return float(base + ((today - middle) / scale) @ slopes)


def fit_predict(train: list[TrainingRow], drift: float) -> float:
    return _ridge(np.array([[r.gap_drift] for r in train]), np.array([r.target for r in train]), np.array([r.trust for r in train]), np.array([drift]))


def fit_predict_with_news(train: list[tuple[TrainingRow, float]], drift: float, balance: float) -> float:
    inputs = np.array([[r.gap_drift, b] for r, b in train])
    return _ridge(inputs, np.array([r.target for r, _ in train]), np.array([r.trust for r, _ in train]), np.array([drift, balance]))


def _miss(row: TrainingRow, predicted: float) -> float:
    return abs(row.rate * math.exp(predicted) - row.next_rate)


def _news_test(rows: list[TrainingRow], stories: list[Story]) -> tuple[dict[str, Any] | None, list[tuple[TrainingRow, float]]]:
    """
    The same model with and without news, on the same rates, each predicted only from earlier ones.
    News counts as helping after MIN_NEWS_TESTS rates, if its average gain is more than twice its standard error.
    """
    covered = [(r, b) for r in rows if (b := news_balance(stories, r.cutoff)) is not None]
    tests = range(FIRST_NEWS_TEST_ROW, len(covered))
    if len(tests) < 2:
        return None, covered
    with_news = np.array([_miss(covered[i][0], fit_predict_with_news(covered[:i], covered[i][0].gap_drift, covered[i][1])) for i in tests])
    without = np.array([_miss(covered[i][0], fit_predict([r for r, _ in covered[:i]], covered[i][0].gap_drift)) for i in tests])
    gain = without - with_news
    helps = len(tests) >= MIN_NEWS_TESTS and gain.mean() > 2 * gain.std(ddof=1) / math.sqrt(len(gain))
    return {
        "tests": len(tests),
        "required_tests": MIN_NEWS_TESTS,
        "average_error_with_news": round(float(with_news.mean()), 1),
        "average_error_without_news": round(float(without.mean()), 1),
        "helps": bool(helps),
    }, covered


def _day_by_day(rates: Series, tests: list[tuple[TrainingRow, float]], stories: list[Story]) -> list[dict[str, Any]]:
    """The last rate of each recent day, what was estimated before it came out, and that day's news. Newest first."""
    by_day = {t.astimezone(IST).date(): rate for t, rate in rates}
    estimates = {
        (r.cutoff + CUTOFF_BEFORE_NEXT_RATE).astimezone(IST).date(): round(r.rate * math.exp(p)) for r, p in tests
    }
    days = sorted(by_day)
    result = []
    for i in range(len(days) - 1, max(len(days) - 1 - DAYS_SHOWN, 0), -1):
        day = days[i]
        news = [s.impact for s in stories if s.seen_at.astimezone(IST).date() == day]
        result.append({
            "date": day.isoformat(),
            "rate": by_day[day],
            "change": by_day[day] - by_day[days[i - 1]],
            "estimate": estimates.get(day),
            "news_up": news.count("BULLISH") if news else None,
            "news_down": news.count("BEARISH") if news else None,
        })
    return result


def _world_change_pct(rates: Series, prices: Series) -> float | None:
    """How far the world price in rupees has moved since the latest rate came out."""
    times = [t for t, _ in prices]
    i = bisect.bisect_right(times, rates[-1][0]) - 1
    if i < 0 or rates[-1][0] - times[i] > MAX_AGE_AT_PUBLICATION:
        return None
    return round((prices[-1][1] / prices[i][1] - 1) * 100, 2)


def _score(tests: list[tuple[TrainingRow, float]]) -> dict[str, Any] | None:
    if not tests:
        return None
    model = [_miss(r, p) for r, p in tests]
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
        "news_test": None,
        "uses_news": False,
        "world_change_pct": None,
        "days": [],
    }
    if len(rows) < MIN_ROWS:
        return result

    # Each past rate is predicted only from the rows before it
    tests = [(rows[i], fit_predict(rows[:i], rows[i].gap_drift)) for i in range(FIRST_TEST_ROW, len(rows))]
    result["all_tests"] = _score(tests)
    result["recent_tests"] = _score(tests[-RECENT_TESTS:])
    stories = load_stories(db)
    result["news_test"], covered = _news_test(rows, stories)
    result["days"] = _day_by_day(rates, tests, stories)
    if drift is None:
        result["status"] = "WORLD_PRICE_TOO_OLD"
        return result

    balance = news_balance(stories, now)
    if result["news_test"] and result["news_test"]["helps"] and balance is not None:
        result["uses_news"] = True
        change = fit_predict_with_news(covered, drift, balance)
    else:
        change = fit_predict(rows, drift)
    estimate = rates[-1][1] * math.exp(change)
    # Eight in ten past misses were smaller than this
    margin = float(np.quantile([_miss(r, p) for r, p in tests], 0.8))
    result.update(
        status="EXPERIMENTAL",
        world_change_pct=_world_change_pct(rates, prices),
        estimate=round(estimate),
        likely_low=round(estimate - margin),
        likely_high=round(estimate + margin),
    )
    return result
