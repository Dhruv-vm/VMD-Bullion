from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

# Add backend directory to sys.path to enable app module imports
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.sentiment.aggregator import SentimentAggregator
from app.services.sentiment.analyzer import SentimentAnalyzer
from app.services.sentiment.news_client import NewsClient
from app.services.sentiment.provenance import parse_utc_iso
from app.services.sentiment.schemas import (
    AnalyzedArticle,
    NewsArticle,
    RelevanceScore,
    SentimentScore,
)
from ml.training.sync_news_analysis import filter_genuine_news_dataframe

KJPL_RAW_PATH = PROJECT_ROOT / "data/kjpl/kjpl_rates.csv"
KJPL_QUARANTINED_PATH = PROJECT_ROOT / "data/kjpl/quarantined_kjpl_rates.csv"
KJPL_PATH = PROJECT_ROOT / "backend/ml/data/processed/kjpl_events.csv"
KJPL_EXCLUDED_PATH = PROJECT_ROOT / "backend/ml/data/processed/kjpl_excluded_events.csv"
MARKET_PATH = PROJECT_ROOT / "backend/ml/data/processed/market_features.csv"
NEWS_RAW_PATH = PROJECT_ROOT / "data/news/news_articles.csv"
NEWS_ANALYZED_PATH = PROJECT_ROOT / "backend/ml/data/processed/analyzed_news.csv"
OUTPUT_PATH = PROJECT_ROOT / "backend/ml/data/processed/gold_training_dataset.csv"
READINESS_REPORT_PATH = PROJECT_ROOT / "backend/ml/data/processed/training_readiness_report.json"

CORE_MARKET_FEATURES = [
    "usdinr",
    "xauusd",
    "xagusd",
    "usdinr_return_1d",
    "xauusd_return_1d",
    "xagusd_return_1d",
    "gold_global_inr_per_gram",
    "silver_global_inr_per_gram",
    "gold_silver_ratio",
    "kjpl_gold_change_pct",
    "kjpl_silver_change_pct",
    "kjpl_global_premium_pct",
    "kjpl_global_ratio",
]

NEWS_REQUIRED_1D_FEATURES = [
    "sentiment_mean_1d",
    "gold_sentiment_mean_1d",
]


def load_kjpl_events(kjpl_path: Path = KJPL_PATH) -> pd.DataFrame:
    df = pd.read_csv(kjpl_path)

    df["event_time"] = pd.to_datetime(df["event_time"], utc=True, errors="coerce")
    if "available_at_utc" in df.columns:
        df["available_at_utc"] = pd.to_datetime(df["available_at_utc"], utc=True, errors="coerce")
    if "observed_at" in df.columns:
        df["observed_at"] = pd.to_datetime(df["observed_at"], utc=True, errors="coerce")

    numeric_columns = [
        "gold_mjdta",
        "silver_mjdta",
        "next_event_gold",
        "target_change",
        "target_change_pct",
    ]
    for column in numeric_columns:
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    df = df.sort_values("event_time").reset_index(drop=True)
    return df


def load_market_features(market_path: Path = MARKET_PATH) -> pd.DataFrame:
    df = pd.read_csv(market_path)
    df["observed_at"] = pd.to_datetime(df["observed_at"], utc=True, errors="coerce")
    df = df.dropna(subset=["observed_at"]).sort_values("observed_at").reset_index(drop=True)
    return df


def _dataframe_to_analyzed_articles(df_analyzed: pd.DataFrame) -> list[AnalyzedArticle]:
    """Convert a provenance-filtered news DataFrame to AnalyzedArticle domain objects."""
    df_clean, _ = filter_genuine_news_dataframe(df_analyzed)
    df_clean["published_at"] = pd.to_datetime(df_clean["published_at"], utc=True, errors="coerce")
    df_clean = df_clean.dropna(subset=["published_at"]).sort_values("published_at").reset_index(drop=True)

    articles: list[AnalyzedArticle] = []
    for _, row in df_clean.iterrows():
        article = NewsArticle(
            title=str(row["title"]),
            url=str(row["url"]),
            published_at=row["published_at"].to_pydatetime(),
            source=str(row["source"]),
            language=str(row["language"]) if pd.notna(row.get("language")) else None,
        )
        sentiment = SentimentScore(
            positive_probability=float(row["positive_probability"]),
            negative_probability=float(row["negative_probability"]),
            neutral_probability=float(row["neutral_probability"]),
            sentiment_score=float(row["sentiment_score"]),
            label=str(row["sentiment_label"]),
        )
        supporting_raw = str(row.get("supporting_categories", ""))
        supporting_list = (
            [c.strip() for c in supporting_raw.split(";") if c.strip()]
            if pd.notna(supporting_raw)
            else []
        )
        relevance = RelevanceScore(
            gold_relevance_score=float(row.get("gold_relevance_score", 0.0)),
            is_gold_relevant=bool(row.get("is_gold_relevant", False)),
            primary_category=str(row.get("primary_category", "OTHER")),
            supporting_categories=supporting_list,
            geopolitical_relevance=float(row.get("geopolitical_relevance", 0.0)),
            india_relevance=float(row.get("india_relevance", 0.0)),
            us_relevance=float(row.get("us_relevance", 0.0)),
            macro_relevance=float(row.get("macro_relevance", 0.0)),
            market_relevance=float(row.get("market_relevance", 0.0)),
            matched_keywords=[],
        )
        articles.append(
            AnalyzedArticle(article=article, sentiment=sentiment, relevance=relevance)
        )
    return articles


def load_or_analyze_news(
    news_analyzed_path: Path = NEWS_ANALYZED_PATH,
    news_raw_path: Path = NEWS_RAW_PATH,
) -> list[AnalyzedArticle]:
    """
    Load provenance-filtered analyzed news from CSV cache if available;
    otherwise load raw news articles, filter synthetic/duplicate rows, analyze, and cache.
    """
    if news_analyzed_path.exists():
        print(f"[SENTIMENT] Loading pre-analyzed news from {news_analyzed_path}...")
        df_analyzed = pd.read_csv(news_analyzed_path)
        articles = _dataframe_to_analyzed_articles(df_analyzed)
        print(f"[SENTIMENT] Loaded {len(articles)} genuine deduplicated analyzed articles.")
        return articles

    if not news_raw_path.exists():
        print(f"[SENTIMENT] No news data found at {news_raw_path}. Proceeding with empty news.")
        return []

    print(f"[SENTIMENT] Loading raw news from {news_raw_path}...")
    raw_articles = NewsClient.load_from_csv(news_raw_path)
    if not raw_articles:
        print("[SENTIMENT] No raw articles found in CSV.")
        return []

    raw_df = pd.DataFrame(
        [
            {
                "published_at": a.published_at.isoformat(),
                "title": a.title,
                "url": a.url,
                "source": a.source,
                "language": a.language or "",
            }
            for a in raw_articles
        ]
    )
    filtered_df, _ = filter_genuine_news_dataframe(raw_df)
    valid_urls = set(filtered_df["url"])
    genuine_raw = [a for a in raw_articles if a.url in valid_urls]

    print(f"[SENTIMENT] Analyzing {len(genuine_raw)} genuine articles with FinBERT...")
    analyzer = SentimentAnalyzer()
    analyzed_articles = analyzer.analyze_articles(genuine_raw)

    news_analyzed_path.parent.mkdir(parents=True, exist_ok=True)
    cache_rows = [
        {
            "published_at": a.published_at.isoformat(),
            "title": a.title,
            "url": a.url,
            "source": a.source,
            "language": a.article.language or "",
            "positive_probability": a.sentiment.positive_probability,
            "negative_probability": a.sentiment.negative_probability,
            "neutral_probability": a.sentiment.neutral_probability,
            "sentiment_score": a.sentiment_score,
            "sentiment_label": a.sentiment_label,
            "is_gold_relevant": a.is_gold_relevant,
            "gold_relevance_score": a.gold_relevance_score,
            "primary_category": a.primary_category,
            "supporting_categories": ";".join(a.supporting_categories),
            "geopolitical_relevance": a.geopolitical_relevance,
            "india_relevance": a.india_relevance,
            "us_relevance": a.us_relevance,
            "macro_relevance": a.macro_relevance,
            "market_relevance": a.market_relevance,
        }
        for a in analyzed_articles
    ]
    pd.DataFrame(cache_rows).to_csv(news_analyzed_path, index=False)
    print(f"[SENTIMENT] Saved analyzed news cache to {news_analyzed_path}")
    return analyzed_articles


def align_market_to_kjpl(
    kjpl: pd.DataFrame,
    market: pd.DataFrame,
) -> pd.DataFrame:
    """
    For every KJPL event, align ONLY market data observed at or before that event's
    cutoff timestamp (`market_observed_at <= event_time`). Never produces duplicate suffix columns.
    """
    # Exclude 15m/1h intraday returns that are structurally unavailable on ~4.6h market cadence,
    # unless explicitly present with valid coverage, and avoid day_of_week/is_weekend collision.
    market_columns = [
        "observed_at",
        "usdinr",
        "xauusd",
        "xagusd",
        "usdinr_return_4h",
        "xauusd_return_4h",
        "xagusd_return_4h",
        "usdinr_return_1d",
        "xauusd_return_1d",
        "xagusd_return_1d",
        "gold_global_inr_per_gram",
        "silver_global_inr_per_gram",
        "gold_silver_ratio",
        "observation_gap_minutes",
    ]
    available_columns = [col for col in market_columns if col in market.columns]
    market_subset = market[available_columns].copy()
    market_subset = market_subset.rename(columns={"observed_at": "market_observed_at"})

    kjpl_for_merge = kjpl.copy()
    kjpl_for_merge["event_time"] = pd.to_datetime(
        kjpl_for_merge["event_time"], utc=True
    ).dt.as_unit("ns")
    market_subset["market_observed_at"] = pd.to_datetime(
        market_subset["market_observed_at"], utc=True
    ).dt.as_unit("ns")

    aligned = pd.merge_asof(
        kjpl_for_merge.sort_values("event_time"),
        market_subset.sort_values("market_observed_at"),
        left_on="event_time",
        right_on="market_observed_at",
        direction="backward",
    )

    # Strict zero-lookahead guard
    has_mkt = aligned["market_observed_at"].notna()
    if has_mkt.any():
        if (aligned.loc[has_mkt, "market_observed_at"] > aligned.loc[has_mkt, "event_time"]).any():
            raise AssertionError("Lookahead leakage detected: market_observed_at > event_time")

    aligned["market_age_hours"] = (
        (aligned["event_time"] - aligned["market_observed_at"]).dt.total_seconds() / 3600.0
    ).round(2)
    aligned["market_stale"] = aligned["market_age_hours"].isna() | (aligned["market_age_hours"] > 24.0)

    return aligned


def add_kjpl_features(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()

    result["kjpl_gold_change"] = result["gold_mjdta"] - result["gold_mjdta"].shift(1)
    result["kjpl_gold_change_pct"] = result["gold_mjdta"].pct_change(fill_method=None) * 100

    result["kjpl_silver_change"] = result["silver_mjdta"] - result["silver_mjdta"].shift(1)
    result["kjpl_silver_change_pct"] = result["silver_mjdta"].pct_change(fill_method=None) * 100

    result["kjpl_global_premium_inr"] = result["gold_mjdta"] - result["gold_global_inr_per_gram"]
    result["kjpl_global_premium_pct"] = (
        (result["gold_mjdta"] - result["gold_global_inr_per_gram"])
        / result["gold_global_inr_per_gram"]
        * 100
    )
    result["kjpl_global_ratio"] = result["gold_mjdta"] / result["gold_global_inr_per_gram"]

    return result


def add_sentiment_features(
    df: pd.DataFrame,
    analyzed_articles: list[AnalyzedArticle],
) -> pd.DataFrame:
    """
    Aggregate genuine news sentiment features strictly with zero lookahead (`published_at <= event_time`).
    """
    result = df.copy()
    aggregator = SentimentAggregator()

    sentiment_features_df = aggregator.aggregate_for_events(
        events_df=result,
        analyzed_articles=analyzed_articles,
        time_col="event_time",
    )

    for col in sentiment_features_df.columns:
        result[col] = sentiment_features_df[col].values

    return result


def add_readiness_flags(df: pd.DataFrame) -> pd.DataFrame:
    """Explicitly annotate row-level completeness without silent zero imputation."""
    result = df.copy()
    present_core = [c for c in CORE_MARKET_FEATURES if c in result.columns]
    present_news = [c for c in NEWS_REQUIRED_1D_FEATURES if c in result.columns]

    result["has_complete_market_features"] = result[present_core].notna().all(axis=1)
    result["has_genuine_news_1d"] = (
        (result["news_count_1d"] > 0) & result[present_news].notna().all(axis=1)
        if "news_count_1d" in result.columns and present_news
        else False
    )
    result["is_trainable_market"] = (
        result["has_complete_market_features"] & result["next_event_gold"].notna()
    )
    result["is_trainable_full"] = (
        result["is_trainable_market"] & result["has_genuine_news_1d"]
    )
    return result


def remove_unusable_targets(df: pd.DataFrame) -> pd.DataFrame:
    """Exclude final frontier event(s) lacking a realized future target."""
    return df.dropna(
        subset=["next_event_gold", "target_change", "target_change_pct"]
    ).copy()


def reconstruct_training_dataset(
    kjpl_df: pd.DataFrame,
    market_df: pd.DataFrame,
    analyzed_news: list[AnalyzedArticle],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Pure deterministic reconstruction returning:
      (training_dataset_df, full_events_with_features_df)
    """
    if kjpl_df.empty:
        return pd.DataFrame(), pd.DataFrame()

    # Enforce monotonic chronological order & prediction-time availability invariant
    kjpl_sorted = kjpl_df.sort_values("event_time").reset_index(drop=True)
    if not kjpl_sorted["event_time"].is_monotonic_increasing:
        raise ValueError("KJPL events must be strictly chronological.")
    if "available_at_utc" in kjpl_sorted.columns:
        avail = pd.to_datetime(kjpl_sorted["available_at_utc"], utc=True, errors="coerce")
        ev = pd.to_datetime(kjpl_sorted["event_time"], utc=True, errors="coerce")
        valid_pairs = avail.notna() & ev.notna()
        if (ev[valid_pairs] > avail[valid_pairs] + pd.Timedelta(seconds=120)).any():
            raise AssertionError("KJPL event_time exceeds available_at_utc.")

    aligned = align_market_to_kjpl(kjpl_sorted, market_df)
    with_kjpl = add_kjpl_features(aligned)
    with_sentiment = add_sentiment_features(with_kjpl, analyzed_news)
    flagged = add_readiness_flags(with_sentiment)
    training_dataset = remove_unusable_targets(flagged)

    return training_dataset, flagged


def build_training_readiness_report(
    training_df: pd.DataFrame,
    full_events_df: pd.DataFrame,
    excluded_kjpl_df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Compute structured P0.12 data-readiness and exclusion audit metrics."""
    raw_kjpl_count = len(pd.read_csv(KJPL_RAW_PATH)) if KJPL_RAW_PATH.exists() else len(full_events_df)
    quarantined_kjpl_count = (
        len(pd.read_csv(KJPL_QUARANTINED_PATH)) if KJPL_QUARANTINED_PATH.exists() else 0
    )

    excl_reasons = (
        excluded_kjpl_df["exclusion_reason"].value_counts().to_dict()
        if excluded_kjpl_df is not None and not excluded_kjpl_df.empty and "exclusion_reason" in excluded_kjpl_df.columns
        else {}
    )
    duplicate_or_carryover_excluded = (
        excl_reasons.get("DUPLICATE_POLL_SAME_PUBLICATION", 0)
        + excl_reasons.get("STALE_REPEAT_CARRYOVER", 0)
    )
    kjpl_excluded_count = len(excluded_kjpl_df) if excluded_kjpl_df is not None else 0
    frontier_pending_count = max(0, len(full_events_df) - len(training_df))

    complete_market_rows = (
        int(training_df["is_trainable_market"].sum())
        if "is_trainable_market" in training_df.columns
        else 0
    )
    complete_full_rows = (
        int(training_df["is_trainable_full"].sum())
        if "is_trainable_full" in training_df.columns
        else 0
    )

    target_dist = (
        {str(k): int(v) for k, v in training_df["target_direction"].value_counts().items()}
        if not training_df.empty and "target_direction" in training_df.columns
        else {}
    )
    na_by_feature = {
        str(col): int(cnt)
        for col, cnt in training_df.isna().sum().items()
        if cnt > 0
    }

    min_sample_gate = 50
    trainable_rows = complete_market_rows

    return {
        "status": (
            "READY_FOR_EXPERIMENTAL_TRAINING"
            if trainable_rows >= min_sample_gate
            else "INSUFFICIENT_DATA_FOR_SUPERVISED_TRAINING"
        ),
        "minimum_sample_gate": min_sample_gate,
        "raw_observations_in_kjpl_csv": raw_kjpl_count,
        "previously_quarantined_poll_duplicates_in_csv": quarantined_kjpl_count,
        "unique_kjpl_events": len(full_events_df),
        "processed_supervised_rows": len(training_df),
        "complete_market_feature_rows": complete_market_rows,
        "complete_market_plus_news_rows": complete_full_rows,
        "duplicate_and_carryover_events_excluded": duplicate_or_carryover_excluded + quarantined_kjpl_count,
        "kjpl_observations_excluded_from_raw_csv": kjpl_excluded_count,
        "kjpl_exclusion_reasons": excl_reasons,
        "frontier_pending_target_rows_excluded": frontier_pending_count,
        "rows_excluded_missing_market_features": len(training_df) - complete_market_rows,
        "rows_excluded_missing_genuine_news": len(training_df) - int(training_df["has_genuine_news_1d"].sum()) if "has_genuine_news_1d" in training_df.columns else 0,
        "trainable_rows_market_core": complete_market_rows,
        "trainable_rows_with_genuine_news": complete_full_rows,
        "remaining_rows_needed_for_gate": max(0, min_sample_gate - trainable_rows),
        "target_distribution": target_dist,
        "date_coverage": {
            "earliest_unique_event": (
                full_events_df["event_time"].min().isoformat()
                if not full_events_df.empty
                else None
            ),
            "latest_unique_event": (
                full_events_df["event_time"].max().isoformat()
                if not full_events_df.empty
                else None
            ),
            "earliest_supervised_row": (
                training_df["event_time"].min().isoformat()
                if not training_df.empty
                else None
            ),
            "latest_supervised_row": (
                training_df["event_time"].max().isoformat()
                if not training_df.empty
                else None
            ),
        },
        "missing_values_by_feature": na_by_feature,
    }


def reconstruct_from_db_and_archive(
    db_session: Any,
    *,
    include_historical_csv: bool = True,
    analyzed_news: list[AnalyzedArticle] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """
    Reproducibly reconstruct the zero-lookahead training dataset directly from Neon/SQLite
    (read-only) reconciled with the audited historical archive (pre-2026-11-12).
    """
    from ml.training.clean_kjpl_events import (
        add_event_targets,
        clean_events_with_audit,
        load_kjpl_observations_from_db,
        load_raw_data as load_raw_kjpl_csv,
    )
    from ml.training.market_features import (
        build_features as build_market_features,
        load_market_data as load_raw_market_csv,
        load_spot_observations_from_db,
    )

    db_raw_kjpl = load_kjpl_observations_from_db(db_session)
    db_events, db_excluded, _ = clean_events_with_audit(db_raw_kjpl)

    if include_historical_csv and KJPL_RAW_PATH.exists():
        csv_raw_kjpl = load_raw_kjpl_csv(KJPL_RAW_PATH)
        csv_events, csv_excluded, _ = clean_events_with_audit(csv_raw_kjpl)
        if not db_events.empty:
            db_start_date = pd.to_datetime(db_events["event_time"], utc=True).min().tz_convert("Asia/Kolkata").date()
            csv_dates = pd.to_datetime(csv_events["event_time"], utc=True).dt.tz_convert("Asia/Kolkata").dt.date
            csv_events = csv_events[csv_dates < db_start_date].copy()
        events_combined = pd.concat([csv_events, db_events], ignore_index=True)
        excluded_combined = pd.concat([csv_excluded, db_excluded], ignore_index=True)
    else:
        events_combined = db_events
        excluded_combined = db_excluded

    if not events_combined.empty:
        events_combined["event_time"] = pd.to_datetime(events_combined["event_time"], utc=True)
        events_combined = events_combined.sort_values("event_time").reset_index(drop=True)
        events_combined["event_id"] = events_combined.index + 1

    events_with_targets = add_event_targets(events_combined)

    # Market features: Neon KJPL_SPOT_* + historical Yahoo archive (pre-Nov 12)
    db_spot = load_spot_observations_from_db(db_session)
    if include_historical_csv and (PROJECT_ROOT / "data/market/market_rates.csv").exists():
        csv_mkt = load_raw_market_csv()
        csv_mkt["source"] = "Yahoo Finance (Historical Decommissioned)"
        mkt_raw = pd.concat(
            [
                csv_mkt[["observed_at", "usdinr", "xauusd", "xagusd", "source"]],
                db_spot[["observed_at", "usdinr", "xauusd", "xagusd", "source"]],
            ],
            ignore_index=True,
        )
    else:
        mkt_raw = db_spot

    mkt_raw = (
        mkt_raw.sort_values("observed_at")
        .drop_duplicates(subset=["observed_at"], keep="last")
        .reset_index(drop=True)
    )
    mkt_feats = build_market_features(mkt_raw) if not mkt_raw.empty else mkt_raw

    news_list = analyzed_news if analyzed_news is not None else load_or_analyze_news()
    training_df, full_df = reconstruct_training_dataset(
        kjpl_df=events_with_targets,
        market_df=mkt_feats,
        analyzed_news=news_list,
    )
    readiness = build_training_readiness_report(
        training_df=training_df,
        full_events_df=full_df,
        excluded_kjpl_df=excluded_combined,
    )
    readiness["source_mode"] = "neon_db_plus_historical_archive" if include_historical_csv else "neon_db_only"
    readiness["neon_raw_observations"] = len(db_raw_kjpl)
    readiness["neon_unique_mjdta_events"] = len(db_events)
    readiness["neon_spot_observations"] = len(db_spot)
    return training_df, full_df, excluded_combined, readiness


def main() -> dict[str, Any]:
    print("[DATASET] Loading cleaned KJPL events...")
    kjpl = load_kjpl_events()
    print(f"[DATASET] Unique KJPL events: {len(kjpl)}")

    print("[DATASET] Loading market features...")
    market = load_market_features()
    print(f"[DATASET] Market observations: {len(market)}")

    print("[DATASET] Loading genuine deduplicated news sentiment...")
    analyzed_news = load_or_analyze_news()
    print(f"[DATASET] Genuine analyzed news articles: {len(analyzed_news)}")

    print("[DATASET] Reconstructing zero-lookahead training dataset...")
    training_dataset, full_events = reconstruct_training_dataset(
        kjpl_df=kjpl,
        market_df=market,
        analyzed_news=analyzed_news,
    )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    training_dataset.to_csv(OUTPUT_PATH, index=False)

    excluded_kjpl_df = (
        pd.read_csv(KJPL_EXCLUDED_PATH) if KJPL_EXCLUDED_PATH.exists() else pd.DataFrame()
    )
    readiness = build_training_readiness_report(
        training_df=training_dataset,
        full_events_df=full_events,
        excluded_kjpl_df=excluded_kjpl_df,
    )
    with READINESS_REPORT_PATH.open("w", encoding="utf-8") as rf:
        json.dump(readiness, rf, indent=2)

    print(f"\n[DATASET] Supervised rows: {len(training_dataset)}")
    print(f"[DATASET] Complete market-feature rows: {readiness['complete_market_feature_rows']}")
    print(f"[DATASET] Complete market+news rows: {readiness['complete_market_plus_news_rows']}")
    print(f"[DATASET] Saved dataset to: {OUTPUT_PATH}")
    print(f"[DATASET] Saved readiness report to: {READINESS_REPORT_PATH}")
    print("\n[DATASET] Target distribution:")
    print(training_dataset["target_direction"].value_counts())

    return readiness


if __name__ == "__main__":
    main()
