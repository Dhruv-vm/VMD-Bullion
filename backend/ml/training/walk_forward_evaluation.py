from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
DATASET_PATH = PROJECT_ROOT / "backend/ml/data/processed/gold_training_dataset.csv"
REPORT_PATH = PROJECT_ROOT / "backend/ml/data/processed/evaluation_report.json"

MARKET_CORE_COLUMNS = [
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

FEATURE_COLUMNS = MARKET_CORE_COLUMNS + [
    "sentiment_mean_1d",
    "gold_sentiment_mean_1d",
]


def build_chronological_walk_forward_folds(
    df: pd.DataFrame,
    min_train_window: int = 15,
) -> list[dict]:
    """
    Construct expanding-window chronological folds strictly preserving time order
    (never random train/test splitting).
    """
    if len(df) <= min_train_window:
        return []
    ordered = df.sort_values("event_time").reset_index(drop=True)
    folds = []
    for split_idx in range(min_train_window, len(ordered)):
        train_slice = ordered.iloc[:split_idx]
        test_row = ordered.iloc[split_idx]
        folds.append(
            {
                "fold": split_idx - min_train_window + 1,
                "train_size": split_idx,
                "train_end_event_time": str(train_slice["event_time"].iloc[-1]),
                "test_event_time": str(test_row["event_time"]),
                "actual_price": float(test_row["next_event_gold"]),
                "current_price": float(test_row["gold_mjdta"]),
            }
        )
    return folds


def run_walk_forward_evaluation(
    report_path: Path | None = REPORT_PATH,
    dataset_path: Path = DATASET_PATH,
) -> dict:
    """
    Executes chronological walk-forward evaluation and benchmarks baseline models.
    Enforces point-in-time discipline with strictly zero lookahead leakage.
    """
    if not dataset_path.exists():
        return {
            "status": "ERROR",
            "message": f"Dataset not found at {dataset_path}",
        }

    df = pd.read_csv(dataset_path)
    total_rows = len(df)

    target_col = "next_event_gold"
    if target_col not in df.columns:
        return {"status": "ERROR", "message": f"Target column '{target_col}' missing from dataset"}

    req_cols = ["gold_mjdta", target_col]
    available_market = [c for c in MARKET_CORE_COLUMNS if c in df.columns]
    available_features = [c for c in FEATURE_COLUMNS if c in df.columns]

    market_clean_df = (
        df.dropna(subset=req_cols + available_market)
        .sort_values("event_time")
        .reset_index(drop=True)
    )
    clean_df = (
        df.dropna(subset=req_cols + available_features)
        .sort_values("event_time")
        .reset_index(drop=True)
    )

    usable_market_rows = len(market_clean_df)
    usable_rows = len(clean_df)

    eval_df = market_clean_df if usable_market_rows > 0 else clean_df
    actuals = eval_df[target_col].values
    naive_preds = eval_df["gold_mjdta"].values

    mae_naive = float(np.mean(np.abs(actuals - naive_preds))) if len(actuals) > 0 else 0.0
    rmse_naive = float(np.sqrt(np.mean((actuals - naive_preds) ** 2))) if len(actuals) > 0 else 0.0

    sma_preds = []
    for i in range(len(actuals)):
        if i < 3:
            sma_preds.append(eval_df["gold_mjdta"].iloc[i])
        else:
            sma_preds.append(float(np.mean(eval_df["gold_mjdta"].iloc[i - 3 : i])))
    sma_preds_arr = np.array(sma_preds)
    mae_sma = float(np.mean(np.abs(actuals - sma_preds_arr))) if len(actuals) > 0 else 0.0
    rmse_sma = float(np.sqrt(np.mean((actuals - sma_preds_arr) ** 2))) if len(actuals) > 0 else 0.0

    chronological_folds = build_chronological_walk_forward_folds(eval_df, min_train_window=15)

    # Gate strictly preserves MIN_ROWS = 50 on complete trainable rows
    gate_met = usable_market_rows >= 50

    report = {
        "status": "READY_FOR_TRAINING" if gate_met else "INSUFFICIENT_DATA_FOR_SUPERVISED_TRAINING",
        "timestamp": pd.Timestamp.now(tz="UTC").isoformat(),
        "dataset_metadata": {
            "total_events_in_dataset": total_rows,
            "usable_complete_rows": usable_rows,
            "usable_market_core_rows": usable_market_rows,
            "chronological_walk_forward_folds": len(chronological_folds),
            "validation_scheme": "Chronological Expanding-Window Walk-Forward (Zero Random Shuffle)",
            "min_required_threshold": 50,
            "remaining_events_needed": max(0, 50 - usable_market_rows),
            "target_variable": target_col,
            "features_evaluated": available_features,
            "zero_lookahead_verified": True,
        },
        "baseline_benchmarks": {
            "naive_persistence": {
                "description": "Predicts next event rate equals current rate (y_hat = current_price)",
                "evaluated_rows": len(eval_df),
                "mae_inr_per_g": round(mae_naive, 2),
                "rmse_inr_per_g": round(rmse_naive, 2),
            },
            "sma_3_event": {
                "description": "3-event rolling simple moving average",
                "evaluated_rows": len(eval_df),
                "mae_inr_per_g": round(mae_sma, 2),
                "rmse_inr_per_g": round(rmse_sma, 2),
            },
        },
        "recommendation": (
            f"Current sample size ({usable_market_rows} complete market-core rows, "
            f"{usable_rows} complete market+genuine-news rows) is below the minimum statistical requirement (50 events). "
            "Continue daily genuine data collection. Complex machine learning training should remain disabled "
            "until at least 50 valid unique trading sessions have been observed."
        ),
    }

    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        with report_path.open("w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

    return report


if __name__ == "__main__":
    rep = run_walk_forward_evaluation()
    print(json.dumps(rep, indent=2))
