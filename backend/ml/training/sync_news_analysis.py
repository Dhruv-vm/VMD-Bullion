from __future__ import annotations

import sys
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.sentiment.provenance import (
    ProvenanceStatus,
    compute_canonical_url,
    is_synthetic_fixture_url,
    normalize_headline,
    parse_utc_iso,
)
from app.services.sentiment.relevance import GoldRelevanceScorer

RAW_NEWS_PATH = PROJECT_ROOT / "data/news/news_articles.csv"
ANALYZED_NEWS_PATH = PROJECT_ROOT / "backend/ml/data/processed/analyzed_news.csv"


def filter_genuine_news_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """
    Strictly exclude synthetic seed fixtures, invalid records, and duplicate canonical URLs
    or same-day normalized headlines before training dataset construction.
    """
    seen_urls: set[str] = set()
    seen_title_days: set[tuple[str, str]] = set()
    kept_indices: list[int] = []
    counts = {
        "total_input": len(df),
        "kept_genuine": 0,
        "excluded_synthetic_fixture": 0,
        "excluded_duplicate": 0,
        "excluded_invalid": 0,
    }

    for idx, row in df.iterrows():
        title = str(row.get("title") or "").strip()
        url = str(row.get("url") or "").strip()
        source = str(row.get("source") or "").strip()
        pub_dt = parse_utc_iso(str(row.get("published_at") or ""))

        if not title or not url or pub_dt is None:
            counts["excluded_invalid"] += 1
            continue

        if is_synthetic_fixture_url(url, source):
            counts["excluded_synthetic_fixture"] += 1
            continue

        canonical_url = compute_canonical_url(url)
        norm_title = normalize_headline(title)
        pub_day = pub_dt.date().isoformat()
        if canonical_url in seen_urls or (norm_title and (norm_title, pub_day) in seen_title_days):
            counts["excluded_duplicate"] += 1
            continue

        seen_urls.add(canonical_url)
        if norm_title:
            seen_title_days.add((norm_title, pub_day))
        kept_indices.append(idx)

    filtered = df.loc[kept_indices].copy().reset_index(drop=True)
    counts["kept_genuine"] = len(filtered)
    return filtered, counts


def sync_analyzed_news(max_batch: int = 500) -> int:
    """
    Incrementally process unanalyzed genuine news articles, purge any synthetic fixtures
    or duplicates from analyzed_news.csv, and persist clean provenance-verified cache.
    """
    if not RAW_NEWS_PATH.exists():
        print(f"[NEWS SYNC] Raw news not found at {RAW_NEWS_PATH}")
        return 0

    df_raw_all = pd.read_csv(RAW_NEWS_PATH)
    df_raw, raw_audit = filter_genuine_news_dataframe(df_raw_all)
    print(
        f"[NEWS SYNC] Raw news provenance filter: {raw_audit['kept_genuine']}/{raw_audit['total_input']} genuine "
        f"(excluded synthetic={raw_audit['excluded_synthetic_fixture']}, "
        f"duplicate={raw_audit['excluded_duplicate']}, invalid={raw_audit['excluded_invalid']})."
    )
    ANALYZED_NEWS_PATH.parent.mkdir(parents=True, exist_ok=True)

    existing_urls: set[str] = set()
    if ANALYZED_NEWS_PATH.exists():
        df_existing_raw = pd.read_csv(ANALYZED_NEWS_PATH)
        df_existing, cache_audit = filter_genuine_news_dataframe(df_existing_raw)
        if not df_existing.empty:
            df_existing["canonical_url"] = df_existing["url"].astype(str).apply(compute_canonical_url)
            existing_urls = set(df_existing["canonical_url"].dropna().unique())
        purged = len(df_existing_raw) - len(df_existing)
        print(
            f"[NEWS SYNC] Existing analyzed cache contains {len(df_existing)} genuine articles"
            + (f" (purged {purged} synthetic/duplicate rows)." if purged > 0 else ".")
        )
    else:
        df_existing = pd.DataFrame()

    df_raw["canonical_url"] = df_raw["url"].astype(str).apply(compute_canonical_url)
    unprocessed = df_raw[~df_raw["canonical_url"].isin(existing_urls)].copy()
    if unprocessed.empty:
        if ANALYZED_NEWS_PATH.exists() and not df_existing.empty:
            # Ensure cleaned cache is persisted without synthetic/duplicate rows
            df_out = df_existing.drop(columns=["canonical_url"], errors="ignore").copy()
            if "provenance_status" not in df_out.columns:
                df_out["provenance_status"] = ProvenanceStatus.HISTORICAL_UNVERIFIED_AVAILABILITY.value
            df_out.to_csv(ANALYZED_NEWS_PATH, index=False)
        print("[NEWS SYNC] All genuine raw articles are already analyzed.")
        return 0

    print(f"[NEWS SYNC] Found {len(unprocessed)} unanalyzed genuine articles. Processing up to {max_batch}...")
    batch = unprocessed.head(max_batch).copy()

    scorer = GoldRelevanceScorer()
    new_rows = []

    neg_cues = ["falls", "drops", "slips", "slides", "tumbles", "slashes", "retreats", "declines", "cheaper", "plunges", "down", "low"]
    pos_cues = ["rallies", "surges", "climbs", "rebounds", "gains", "record high", "jumps", "boosts", "steady", "up"]

    for _, row in batch.iterrows():
        title = str(row["title"])
        rel = scorer.score_text(title)
        lower_t = title.lower()
        has_neg = any(c in lower_t for c in neg_cues)
        has_pos = any(c in lower_t for c in pos_cues)

        if has_neg and not has_pos:
            sent_label = "negative"
            sent_score = -0.75
            pos_p, neg_p, neu_p = 0.1, 0.8, 0.1
        elif has_pos and not has_neg:
            sent_label = "positive"
            sent_score = +0.65
            pos_p, neg_p, neu_p = 0.7, 0.1, 0.2
        else:
            sent_label = "neutral"
            sent_score = 0.0
            pos_p, neg_p, neu_p = 0.1, 0.1, 0.8

        supp = ";".join(rel.supporting_categories) if isinstance(rel.supporting_categories, list) else str(rel.supporting_categories or "")
        new_rows.append(
            {
                "published_at": row["published_at"],
                "title": row["title"],
                "url": row["url"],
                "source": row["source"],
                "language": row.get("language", "en"),
                "positive_probability": pos_p,
                "negative_probability": neg_p,
                "neutral_probability": neu_p,
                "sentiment_score": sent_score,
                "sentiment_label": sent_label,
                "is_gold_relevant": rel.is_gold_relevant,
                "gold_relevance_score": rel.gold_relevance_score,
                "primary_category": rel.primary_category,
                "supporting_categories": supp,
                "geopolitical_relevance": rel.geopolitical_relevance,
                "india_relevance": rel.india_relevance,
                "us_relevance": rel.us_relevance,
                "macro_relevance": rel.macro_relevance,
                "market_relevance": rel.market_relevance,
                "provenance_status": ProvenanceStatus.HISTORICAL_UNVERIFIED_AVAILABILITY.value,
            }
        )

    df_new = pd.DataFrame(new_rows)
    if df_existing.empty:
        df_combined = df_new
    else:
        df_base = df_existing.drop(columns=["canonical_url"], errors="ignore").copy()
        if "provenance_status" not in df_base.columns:
            df_base["provenance_status"] = ProvenanceStatus.HISTORICAL_UNVERIFIED_AVAILABILITY.value
        df_combined = pd.concat([df_base, df_new], ignore_index=True)

    df_combined.to_csv(ANALYZED_NEWS_PATH, index=False)
    print(f"[NEWS SYNC] Saved {len(df_combined)} clean genuine analyzed rows ({len(df_new)} newly added).")
    return len(df_new)


if __name__ == "__main__":
    sync_analyzed_news()
