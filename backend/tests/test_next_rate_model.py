"""The experimental next-rate estimate must not look ahead, and must say so when it cannot estimate."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.services.prediction import next_rate_model as model

START = datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc)
NOW_AFTER_LAST = timedelta(hours=12)


def _market(days: int, seed: int = 1):
    """A daily rate that follows the world price seen the evening before."""
    rng = np.random.default_rng(seed)
    world = 11000 * np.exp(np.cumsum(rng.normal(0, 0.01, days + 1)))
    rates = [(START + timedelta(days=i), float(world[i] * 1.07)) for i in range(days)]
    prices = [(START + timedelta(days=i, hours=-12), float(world[i])) for i in range(days + 1)]
    return rates, prices


@pytest.fixture
def patched(monkeypatch):
    def apply(rates, prices, stories=()):
        monkeypatch.setattr(model, "load_rates", lambda db: rates)
        monkeypatch.setattr(model, "load_world_price", lambda db: prices)
        monkeypatch.setattr(model, "load_stories", lambda db: stories)
    return apply


def test_no_estimate_below_the_minimum_history(patched):
    rates, prices = _market(40)
    patched(rates, prices)
    result = model.estimate_next_rate(None, now=rates[-1][0] + NOW_AFTER_LAST)
    assert result["status"] == "COLLECTING"
    assert result["estimate"] is None


def test_it_beats_no_change_when_the_link_is_real(patched):
    rates, prices = _market(80)
    patched(rates, prices)
    result = model.estimate_next_rate(None, now=rates[-1][0] + NOW_AFTER_LAST)
    assert result["status"] == "EXPERIMENTAL"
    assert result["all_tests"]["average_error"] < result["all_tests"]["average_error_if_unchanged"]
    assert result["likely_low"] < result["estimate"] < result["likely_high"]


def test_later_data_never_changes_an_earlier_row():
    rates, prices = _market(80)
    early, _ = model.build_rows(rates[:60], prices[:61], rates[59][0])
    full, _ = model.build_rows(rates, prices, rates[-1][0])
    assert full[: len(early)] == early


def test_a_price_after_the_cutoff_is_not_used():
    rates, prices = _market(20)
    cutoff = rates[10][0] - model.CUTOFF_BEFORE_NEXT_RATE
    late = sorted(prices + [(cutoff + timedelta(minutes=1), 99999.0)])
    before, _ = model.build_rows(rates[:11], prices, rates[10][0])
    after, _ = model.build_rows(rates[:11], late, rates[10][0])
    assert before == after


def test_an_old_world_price_gives_no_estimate(patched):
    rates, prices = _market(80)
    patched(rates, prices)
    result = model.estimate_next_rate(None, now=rates[-1][0] + timedelta(days=5))
    assert result["status"] == "WORLD_PRICE_TOO_OLD"
    assert result["estimate"] is None


def test_long_breaks_between_rates_are_left_out():
    rates, prices = _market(20)
    shifted = rates[:10] + [(t + timedelta(days=10), r) for t, r in rates[10:]]
    moved = prices[:11] + [(t + timedelta(days=10), p) for t, p in prices[10:]]
    rows, _ = model.build_rows(shifted, sorted(moved), shifted[-1][0])
    assert all(r.published_at != rates[9][0] for r in rows)
    assert all(math.isfinite(r.gap_drift) for r in rows)


def _stories(rates, impact_for):
    """Four stories, seen three hours before each rate."""
    return [
        model.Story(t - timedelta(hours=3), impact_for(i)) for i, (t, _) in enumerate(rates) for _ in range(4)
    ]


def test_news_is_used_only_once_it_clearly_helps(patched):
    rng = np.random.default_rng(3)
    moves = rng.choice([-0.01, 0.01], 79)
    rates = [(START, 11000.0)]
    for i, move in enumerate(moves):
        rates.append((START + timedelta(days=i + 1), rates[-1][1] * math.exp(move)))
    prices = [(t - timedelta(hours=12), 10000.0) for t, _ in rates] + [(rates[-1][0], 10000.0)]
    now = rates[-1][0] + timedelta(hours=1)

    telling = _stories(rates[1:], lambda i: "BULLISH" if moves[i] > 0 else "BEARISH")
    patched(rates, sorted(prices), telling + [model.Story(now, "BULLISH")])
    result = model.estimate_next_rate(None, now=now)
    assert result["news_test"]["helps"] and result["uses_news"]
    assert result["news_test"]["average_error_with_news"] < result["news_test"]["average_error_without_news"]

    noise = _stories(rates[1:], lambda i: str(rng.choice(["BULLISH", "BEARISH"])))
    patched(rates, sorted(prices), noise + [model.Story(now, "BULLISH")])
    result = model.estimate_next_rate(None, now=now)
    assert result["news_test"]["tests"] >= model.MIN_NEWS_TESTS
    assert not result["news_test"]["helps"] and not result["uses_news"]


def test_news_seen_after_the_cutoff_is_ignored_and_a_day_without_news_is_not_neutral():
    noon = START
    early, late = model.Story(noon - timedelta(hours=1), "BEARISH"), model.Story(noon + timedelta(minutes=1), "BULLISH")
    assert model.news_balance([early, late], noon) == -1.0
    assert model.news_balance([late], noon) is None
    assert model.news_balance([model.Story(noon, "UNKNOWN")], noon) == 0.0


def test_day_by_day_shows_the_estimate_made_before_each_rate(patched):
    rates, prices = _market(80)
    last = rates[-1][0]
    patched(rates, prices, [model.Story(last, "BEARISH"), model.Story(last, "BULLISH"), model.Story(last, "BEARISH")])
    days = model.estimate_next_rate(None, now=last + NOW_AFTER_LAST)["days"]
    assert len(days) == model.DAYS_SHOWN
    assert days[0]["date"] == last.astimezone(model.IST).date().isoformat()
    assert days[0]["rate"] == rates[-1][1]
    assert days[0]["change"] == pytest.approx(rates[-1][1] - rates[-2][1])
    assert (days[0]["news_up"], days[0]["news_down"]) == (1, 2)
    assert (days[1]["news_up"], days[1]["news_down"]) == (None, None)

    # The newest estimate is the one that was shown before that rate came out
    patched(rates[:-1], [p for p in prices if p[0] <= last - model.CUTOFF_BEFORE_NEXT_RATE])
    before = model.estimate_next_rate(None, now=last - model.CUTOFF_BEFORE_NEXT_RATE)
    assert days[0]["estimate"] == before["estimate"]


def test_world_change_needs_a_price_from_about_when_the_rate_came_out():
    rates = [(START, 100.0)]
    now = START + timedelta(hours=6)
    assert model._world_change_pct(rates, [(START - timedelta(hours=1), 200.0), (now, 202.0)]) == 1.0
    assert model._world_change_pct(rates, [(START - timedelta(hours=9), 200.0), (now, 202.0)]) is None
