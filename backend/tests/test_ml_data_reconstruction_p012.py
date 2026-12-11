from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from app.services.sentiment.schemas import (
    AnalyzedArticle,
    NewsArticle,
    RelevanceScore,
    SentimentScore,
)
from ml.training.build_training_dataset import (
    build_training_readiness_report,
    reconstruct_training_dataset,
)
from ml.training.clean_kjpl_events import (
    add_event_targets,
    clean_events_with_audit,
)
from ml.training.market_features import build_features
from ml.training.sync_news_analysis import filter_genuine_news_dataframe
from ml.training.walk_forward_evaluation import (
    build_chronological_walk_forward_folds,
    run_walk_forward_evaluation,
)


def _make_analyzed_article(
    title: str,
    url: str,
    published_at: datetime,
    sentiment_score: float = 0.5,
    is_gold_relevant: bool = True,
) -> AnalyzedArticle:
    return AnalyzedArticle(
        article=NewsArticle(
            title=title,
            url=url,
            published_at=published_at,
            source="Reuters",
            language="en",
        ),
        sentiment=SentimentScore(
            positive_probability=0.7 if sentiment_score > 0 else 0.1,
            negative_probability=0.1 if sentiment_score > 0 else 0.7,
            neutral_probability=0.2,
            sentiment_score=sentiment_score,
            label="positive" if sentiment_score > 0 else "negative",
        ),
        relevance=RelevanceScore(
            gold_relevance_score=0.9 if is_gold_relevant else 0.1,
            is_gold_relevant=is_gold_relevant,
            primary_category="GOLD_DIRECT" if is_gold_relevant else "OTHER",
            supporting_categories=[],
            geopolitical_relevance=0.0,
            india_relevance=0.2,
            us_relevance=0.2,
            macro_relevance=0.3,
            market_relevance=0.5,
            matched_keywords=[],
        ),
    )


def test_duplicate_polling_and_sunday_carryover_exclusion():
    raw = pd.DataFrame(
        [
            # Valid Saturday event
            {
                "observed_at": "2026-09-19T20:06:43+05:30",
                "published_time": "Time : 09:29 am",
                "gold_mjdta": 14285.0,
                "silver_mjdta": 260.0,
                "source": "KJPL",
            },
            # Repeated poll later same Saturday -> DUPLICATE_POLL_SAME_PUBLICATION
            {
                "observed_at": "2026-09-19T21:15:00+05:30",
                "published_time": "Time : 09:29 am",
                "gold_mjdta": 14285.0,
                "silver_mjdta": 260.0,
                "source": "KJPL",
            },
            # Sunday carrying identical clock & price -> STALE_REPEAT_CARRYOVER
            {
                "observed_at": "2026-09-20T15:30:56+05:30",
                "published_time": "Time : 09:29 am",
                "gold_mjdta": 14285.0,
                "silver_mjdta": 260.0,
                "source": "KJPL",
            },
            # Sunday with clock-only published_time and different price -> UNCERTAIN_SOURCE_DATE
            {
                "observed_at": "2026-11-01T16:51:53+05:30",
                "published_time": "Time : 09:37 am",
                "gold_mjdta": 12730.0,
                "silver_mjdta": 200.0,
                "source": "KJPL",
            },
            # Valid Monday event
            {
                "observed_at": "2026-09-21T16:30:00+05:30",
                "published_time": "Time : 09:29 am",
                "gold_mjdta": 14270.0,
                "silver_mjdta": 260.0,
                "source": "KJPL",
            },
        ]
    )

    events, excluded, summary = clean_events_with_audit(raw)
    assert len(events) == 2
    assert len(excluded) == 3
    reasons = summary["exclusion_reason_counts"]
    assert reasons["DUPLICATE_POLL_SAME_PUBLICATION"] == 1
    assert reasons["STALE_REPEAT_CARRYOVER"] == 1
    assert reasons["UNCERTAIN_SOURCE_DATE"] == 1


def test_city_and_product_comparability_prevents_sample_inflation():
    # Single collection cycle produces MJDTA 22K, GST, Silver, 5 retail cities, and wholesale bar
    raw = pd.DataFrame(
        [
            {
                "observed_at": "2026-11-30T16:32:14+00:00",
                "source_published_at": "2026-11-30T04:13:46+00:00",
                "city_code": "CHENNAI",
                "product_id": "MJDTA_GOLD_22K",
                "source_product_id": "MJDTA_GOLD",
                "rate_type": "MJDTA_BENCHMARK",
                "unit": "1g",
                "validation_status": "VALID",
                "gold_mjdta": 11745.0,
                "source": "KJPL",
            },
            {
                "observed_at": "2026-11-30T16:32:14+00:00",
                "source_published_at": "2026-11-30T04:13:46+00:00",
                "city_code": "CHENNAI",
                "product_id": "MJDTA_GOLD_22K_GST",
                "source_product_id": "MJDTA_GOLD_GST",
                "rate_type": "MJDTA_BENCHMARK",
                "unit": "1g",
                "validation_status": "VALID",
                "gold_mjdta": 12097.35,
                "source": "KJPL",
            },
            {
                "observed_at": "2026-11-30T16:32:40+00:00",
                "source_published_at": "2026-11-30T16:32:32+00:00",
                "city_code": "CHENNAI",
                "product_id": "GOLD_100G_999",
                "source_product_id": "48",
                "rate_type": "RETAIL",
                "unit": "1g",
                "validation_status": "VALID",
                "gold_mjdta": 12821.20,
                "source": "KJPL",
            },
            {
                "observed_at": "2026-11-30T16:32:40+00:00",
                "source_published_at": "2026-11-30T16:32:32+00:00",
                "city_code": "MUMBAI",
                "product_id": "GOLD_100G_999",
                "source_product_id": "50",
                "rate_type": "RETAIL",
                "unit": "1g",
                "validation_status": "VALID",
                "gold_mjdta": 12821.20,
                "source": "KJPL",
            },
            {
                "observed_at": "2026-11-30T16:32:40+00:00",
                "source_published_at": "2026-11-30T16:32:32+00:00",
                "city_code": "ALL_INDIA",
                "product_id": "GOLD_1KG_9999",
                "source_product_id": "47",
                "rate_type": "WHOLESALE",
                "unit": "1g",
                "validation_status": "VALID",
                "gold_mjdta": 12838.20,
                "source": "KJPL",
            },
            # Legacy MJDTA_GOLD_24K continuity from earlier run must map consistently to 0.916 MJDTA benchmark
            {
                "observed_at": "2026-11-26T10:20:39+00:00",
                "source_published_at": "2026-11-26T04:26:14+00:00",
                "city_code": "CHENNAI",
                "product_id": "MJDTA_GOLD_24K",
                "source_product_id": "MJDTA_GOLD",
                "rate_type": "MJDTA_BENCHMARK",
                "unit": "1g",
                "validation_status": "VALID",
                "gold_mjdta": 11540.0,
                "source": "KJPL",
            },
            # Quarantined row must be excluded
            {
                "observed_at": "2026-11-28T10:20:39+00:00",
                "source_published_at": "2026-11-28T04:26:14+00:00",
                "city_code": "CHENNAI",
                "product_id": "MJDTA_GOLD_22K",
                "source_product_id": "MJDTA_GOLD",
                "rate_type": "MJDTA_BENCHMARK",
                "unit": "1g",
                "validation_status": "QUARANTINED",
                "gold_mjdta": 999999.0,
                "source": "KJPL",
            },
        ]
    )

    events, excluded, summary = clean_events_with_audit(raw)
    assert len(events) == 2
    assert list(events["gold_mjdta"]) == [11540.0, 11745.0]
    assert all(events["product_id"] == "MJDTA_GOLD_22K")
    assert all(events["city_code"] == "CHENNAI")
    assert all(events["purity"] == 0.9160)
    assert summary["exclusion_reason_counts"]["NON_COMPARABLE_PRODUCT_OR_CITY"] == 4
    assert summary["exclusion_reason_counts"]["INVALID_VALIDATION_STATUS"] == 1


def test_timestamp_ordering_and_future_source_timestamp_rejection():
    # Out-of-order inputs + a corrupted future timestamp (e.g. 2026-12-11 when observed Nov 12)
    raw = pd.DataFrame(
        [
            {
                "observed_at": "2026-11-05T12:00:00+05:30",
                "published_time": "Time : 09:46 am",
                "gold_mjdta": 13385.0,
                "silver_mjdta": 210.0,
                "source": "KJPL",
            },
            {
                "observed_at": "2026-11-03T12:00:00+05:30",
                "published_time": "Time : 09:34 am",
                "gold_mjdta": 12800.0,
                "silver_mjdta": 200.0,
                "source": "KJPL",
            },
            {
                "observed_at": "2026-11-12T08:14:21+00:00",
                "source_published_at": "2026-12-11T08:14:14+00:00",
                "city_code": "CHENNAI",
                "product_id": "MJDTA_GOLD_22K",
                "source_product_id": "MJDTA_GOLD",
                "rate_type": "MJDTA_BENCHMARK",
                "unit": "1g",
                "validation_status": "VALID",
                "gold_mjdta": 12815.0,
                "source": "KJPL",
            },
        ]
    )

    events, excluded, summary = clean_events_with_audit(raw)
    assert len(events) == 2
    assert events["event_time"].is_monotonic_increasing
    assert list(events["gold_mjdta"]) == [12800.0, 13385.0]
    assert summary["exclusion_reason_counts"]["INVALID_FUTURE_SOURCE_TIMESTAMP"] == 1


def test_no_future_market_or_news_leakage_and_missing_handling():
    raw_kjpl = pd.DataFrame(
        [
            {
                "observed_at": "2026-10-01T12:00:00+05:30",
                "published_time": "Time : 09:30 am",  # 04:00 UTC (NO market before, NO news before)
                "gold_mjdta": 13680.0,
                "silver_mjdta": 240.0,
                "source": "KJPL",
            },
            {
                "observed_at": "2026-10-02T12:00:00+05:30",
                "published_time": "Time : 09:30 am",  # 04:00 UTC
                "gold_mjdta": 13775.0,
                "silver_mjdta": 245.0,
                "source": "KJPL",
            },
            {
                "observed_at": "2026-10-03T12:00:00+05:30",
                "published_time": "Time : 09:35 am",  # 04:05 UTC (fresh unchanged pub -> FLAT target for row 2)
                "gold_mjdta": 13775.0,
                "silver_mjdta": 245.0,
                "source": "KJPL",
            },
        ]
    )
    events = add_event_targets(clean_events_with_audit(raw_kjpl)[0])

    # Market feed: starts at 2026-10-01 05:00Z (AFTER event 1, BEFORE event 2),
    # plus a future spike at 2026-10-02 04:01Z (1 min AFTER event 2 -> MUST NOT leak!)
    raw_market = pd.DataFrame(
        [
            {
                "observed_at": pd.Timestamp("2026-10-01T05:00:00Z"),
                "usdinr": 84.0,
                "xauusd": 2650.0,
                "xagusd": 31.0,
            },
            {
                "observed_at": pd.Timestamp("2026-10-02T03:00:00Z"),
                "usdinr": 84.5,
                "xauusd": 2680.0,
                "xagusd": 32.0,
            },
            {
                "observed_at": pd.Timestamp("2026-10-02T04:01:00Z"),
                "usdinr": 99.9,  # Future spike! Must not be picked up for event 2 (04:00Z)
                "xauusd": 9999.0,
                "xagusd": 99.0,
            },
        ]
    )
    mkt_feats = build_features(raw_market)

    # News: one genuine article before event 2, plus one FUTURE article 1 min AFTER event 2
    news = [
        _make_analyzed_article(
            title="Gold steadies before RBI decision",
            url="https://reuters.com/markets/gold-steady-12345",
            published_at=datetime(2026, 10, 2, 2, 0, tzinfo=timezone.utc),
            sentiment_score=0.6,
        ),
        _make_analyzed_article(
            title="Shock surge after 04:00 cutoff",
            url="https://reuters.com/markets/future-news-99999",
            published_at=datetime(2026, 10, 2, 4, 1, tzinfo=timezone.utc),
            sentiment_score=-0.9,
        ),
    ]

    train_df, full_df = reconstruct_training_dataset(events, mkt_feats, news)

    # 3 events -> 2 supervised rows (row 3 frontier excluded)
    assert len(full_df) == 3
    assert len(train_df) == 2

    # Row 0 (Oct 1 04:00Z): missing prior market & missing news must remain explicit NaN, never 0.0
    row0 = train_df.iloc[0]
    assert pd.isna(row0["usdinr"])
    assert pd.isna(row0["sentiment_mean_1d"])
    assert row0["news_count_1d"] == 0
    assert bool(row0["is_trainable_market"]) is False
    assert bool(row0["is_trainable_full"]) is False
    assert row0["target_direction"] == "UP"
    assert row0["next_event_gold"] == 13775.0
    assert row0["target_change"] == 95.0

    # Row 1 (Oct 2 04:00Z): must see 03:00Z market (84.5), NOT 04:01Z spike (99.9);
    # must see 02:00Z news (+0.6), NOT 04:01Z news (-0.9)
    row1 = train_df.iloc[1]
    assert row1["usdinr"] == pytest.approx(84.5)
    assert row1["xauusd"] == pytest.approx(2680.0)
    assert pd.Timestamp(row1["market_observed_at"]) <= pd.Timestamp(row1["event_time"])
    assert row1["news_count_1d"] == 1
    assert row1["sentiment_mean_1d"] == pytest.approx(0.6)
    assert row1["target_direction"] == "FLAT"
    assert row1["target_change"] == 0.0


def test_news_provenance_filter_strips_synthetic_fixtures_and_duplicates():
    news_df = pd.DataFrame(
        [
            {
                "published_at": "2026-09-20T08:00:00+00:00",
                "title": "Synthetic Gold Article",
                "url": "https://reuters.com/gold-rally-2026-09-20",
                "source": "Reuters",
            },
            {
                "published_at": "2026-10-05T08:00:00+00:00",
                "title": "Gold climbs on safe-haven buying",
                "url": "https://example.com/news/article-1001?utm_source=feed",
                "source": "Bloomberg",
            },
            {
                "published_at": "2026-10-05T09:00:00+00:00",
                "title": "Gold climbs on safe-haven buying",
                "url": "https://other.com/wire/article-1002",
                "source": "Mint",
            },
        ]
    )
    clean_df, counts = filter_genuine_news_dataframe(news_df)
    assert len(clean_df) == 1
    assert counts["excluded_synthetic_fixture"] == 1
    assert counts["excluded_duplicate"] == 1
    assert counts["kept_genuine"] == 1


def test_reproducible_dataset_and_chronological_walk_forward_splits():
    repo_root = Path(__file__).resolve().parents[2]
    ds_path = repo_root / "backend/ml/data/processed/gold_training_dataset.csv"
    df = pd.read_csv(ds_path)

    # Re-run chronological walk-forward split verification (no random shuffle)
    folds = build_chronological_walk_forward_folds(df, min_train_window=15)
    assert len(folds) == len(df) - 15
    for f in folds:
        assert pd.Timestamp(f["train_end_event_time"]) < pd.Timestamp(f["test_event_time"])

    # Determinism check: reconstruct twice on identical inputs
    from ml.training.build_training_dataset import (
        load_kjpl_events,
        load_market_features,
        load_or_analyze_news,
    )

    kjpl = load_kjpl_events()
    mkt = load_market_features()
    news = load_or_analyze_news()

    t1, _ = reconstruct_training_dataset(kjpl, mkt, news)
    t2, _ = reconstruct_training_dataset(kjpl, mkt, news)
    pd.testing.assert_frame_equal(t1, t2)

    # Verify minimum gate preserved in readiness and evaluation reports
    readiness = build_training_readiness_report(t1, kjpl)
    assert readiness["minimum_sample_gate"] == 50
    assert readiness["status"] == "INSUFFICIENT_DATA_FOR_SUPERVISED_TRAINING"
    eval_rep = run_walk_forward_evaluation(report_path=None)
    assert eval_rep["dataset_metadata"]["min_required_threshold"] == 50
    assert eval_rep["status"] == "INSUFFICIENT_DATA_FOR_SUPERVISED_TRAINING"


def test_isolated_db_observation_reconstruction_and_comparability(tmp_path: Path):
    """Verify DB loader isolates Chennai MJDTA benchmark away from 5-city retail & repeated polls."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db.base import Base
    from app.models.bullion import BullionRateObservation
    import app.services.kjpl.persistence as P
    from ml.training.clean_kjpl_events import load_kjpl_observations_from_db

    db_url = f"sqlite:///{tmp_path / 'isolated_p012.db'}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with Session() as db:
        P.seed_bullion_metadata(db, ensure_schema=False)
        t_pub1 = datetime(2026, 11, 28, 4, 1, tzinfo=timezone.utc)
        t_obs1 = datetime(2026, 11, 28, 13, 38, tzinfo=timezone.utc)
        t_pub2 = datetime(2026, 11, 30, 4, 13, tzinfo=timezone.utc)
        t_obs2 = datetime(2026, 11, 30, 16, 32, tzinfo=timezone.utc)

        # Day 1: MJDTA 22K + repeated poll + Mumbai 999 retail + GST benchmark
        db.add_all(
            [
                BullionRateObservation(
                    city_code="CHENNAI",
                    product_id="MJDTA_GOLD_22K",
                    price=11720.0,
                    currency="INR",
                    rate_type="MJDTA_BENCHMARK",
                    unit="1g",
                    provider_id="kjpl",
                    source_name="KJPL",
                    source_product_id="MJDTA_GOLD",
                    normalized_price_per_gram=11720.0,
                    source_published_at=t_pub1,
                    observed_at=t_obs1,
                    validation_status="VALID",
                    is_changed=True,
                ),
                # Repeated poll / revision 2 hours later on same publication
                BullionRateObservation(
                    city_code="CHENNAI",
                    product_id="MJDTA_GOLD_22K",
                    price=11720.0,
                    currency="INR",
                    rate_type="MJDTA_BENCHMARK",
                    unit="1g",
                    provider_id="kjpl",
                    source_name="KJPL",
                    source_product_id="MJDTA_GOLD",
                    normalized_price_per_gram=11720.0,
                    source_published_at=t_pub1,
                    observed_at=datetime(2026, 11, 28, 15, 38, tzinfo=timezone.utc),
                    revision_number=2,
                    validation_status="VALID",
                    is_changed=False,
                ),
                # City retail quote (must NOT become an MJDTA training row)
                BullionRateObservation(
                    city_code="MUMBAI",
                    product_id="GOLD_100G_999",
                    price=12992.0,
                    currency="INR",
                    rate_type="RETAIL",
                    unit="1g",
                    provider_id="kjpl",
                    source_name="KJPL",
                    source_product_id="50",
                    normalized_price_per_gram=12992.0,
                    source_published_at=t_obs1,
                    observed_at=t_obs1,
                    validation_status="VALID",
                    is_changed=True,
                ),
                # Day 2: Valid MJDTA 22K publication
                BullionRateObservation(
                    city_code="CHENNAI",
                    product_id="MJDTA_GOLD_22K",
                    price=11745.0,
                    currency="INR",
                    rate_type="MJDTA_BENCHMARK",
                    unit="1g",
                    provider_id="kjpl",
                    source_name="KJPL",
                    source_product_id="MJDTA_GOLD",
                    normalized_price_per_gram=11745.0,
                    source_published_at=t_pub2,
                    observed_at=t_obs2,
                    validation_status="VALID",
                    is_changed=True,
                ),
            ]
        )
        db.commit()

        raw_db_df = load_kjpl_observations_from_db(db)
        assert len(raw_db_df) == 4
        events, excluded, summary = clean_events_with_audit(raw_db_df)
        assert len(events) == 2
        assert len(excluded) == 2
        assert summary["exclusion_reason_counts"]["DUPLICATE_POLL_SAME_PUBLICATION"] == 1
        assert summary["exclusion_reason_counts"]["NON_COMPARABLE_PRODUCT_OR_CITY"] == 1

        # Verify spot loader & end-to-end DB-only reconstruction
        for obs_t, usd, xau, xag in [
            (datetime(2026, 11, 27, 4, 0, tzinfo=timezone.utc), 92.5, 3640.0, 43.0),
            (datetime(2026, 11, 28, 4, 0, tzinfo=timezone.utc), 92.8, 3650.0, 43.5),
            (datetime(2026, 11, 30, 4, 0, tzinfo=timezone.utc), 92.6, 3635.0, 43.2),
        ]:
            for pid, spid, pr in [
                ("KJPL_SPOT_USDINR", "SPOT-INR", usd),
                ("KJPL_SPOT_GOLD_USD", "SPOT-GOLD", xau),
                ("KJPL_SPOT_SILVER_USD", "SPOT-SILVER", xag),
            ]:
                db.add(
                    BullionRateObservation(
                        city_code="ALL_INDIA",
                        product_id=pid,
                        price=pr,
                        currency="USD" if "USD" in pid and pid != "KJPL_SPOT_USDINR" else "INR",
                        rate_type="KJPL_LIVE",
                        unit="oz" if pid != "KJPL_SPOT_USDINR" else "USD",
                        provider_id="kjpl",
                        source_name="KJPL",
                        source_product_id=spid,
                        normalized_price_per_gram=pr,
                        source_published_at=obs_t,
                        observed_at=obs_t,
                        validation_status="VALID",
                        is_changed=True,
                    )
                )
        db.commit()

        from ml.training.build_training_dataset import reconstruct_from_db_and_archive
        from ml.training.market_features import load_spot_observations_from_db

        spot_df = load_spot_observations_from_db(db)
        assert len(spot_df) == 3

        t_df, f_df, ex_df, rep = reconstruct_from_db_and_archive(
            db, include_historical_csv=False, analyzed_news=[]
        )
        assert len(f_df) == 2
        assert len(t_df) == 1
        assert rep["neon_unique_mjdta_events"] == 2
        assert rep["neon_spot_observations"] == 3
        assert pd.Timestamp(t_df.iloc[0]["market_observed_at"]) <= pd.Timestamp(t_df.iloc[0]["event_time"])

    engine.dispose()
