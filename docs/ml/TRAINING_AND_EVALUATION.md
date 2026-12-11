# Model Training & Validation Methodology

## 1. Time-Series Cross Validation
Precious metals prices exhibit non-stationary auto-correlation. Traditional $K$-fold cross-validation or random train/test splitting is strictly forbidden as it leaks future events into past training partitions.

GoldSense AI employs **Chronological Expanding-Window Walk-Forward Validation**:
- Split 1: Train on events $[1 \dots T_1]$, Test on $T_1+1$
- Split 2: Train on events $[1 \dots T_2]$, Test on $T_2+1$
- Split $k$: Train on $[1 \dots T_k]$, Test on $T_{k+1}$

All splits satisfy `max(train.event_time) < min(test.event_time)`.

---

## 2. Evaluation Metrics

1. **Mean Absolute Error (MAE)**:
   $$\text{MAE} = \frac{1}{N} \sum_{i=1}^N |y_i - \hat{y}_i|$$
2. **Root Mean Squared Error (RMSE)**:
   $$\text{RMSE} = \sqrt{\frac{1}{N} \sum_{i=1}^N (y_i - \hat{y}_i)^2}$$
3. **Directional Accuracy (DA)**:
   Proportion of events where predicted movement sign (`UP` / `DOWN` / `FLAT`) matches the next-event movement.

---

## 3. Automated Walk-Forward Baseline Benchmarks (P0.12 Reconstructed Dataset)
`backend/ml/training/walk_forward_evaluation.py` benchmarks baseline persistence ($\hat{y}_{t+1} = y_t$) and 3-event rolling SMA on the reconstructed zero-lookahead dataset (`backend/ml/data/processed/evaluation_report.json`):
- **Evaluated Market-Core Complete Rows:** `43` (from `46` supervised pairs across `47` unique KJPL events).
- **Evaluated Market + Genuine News Rows:** `34`.
- **Chronological Walk-Forward Folds (min train window = 15):** `28`.
- **Baseline Benchmarks (`43` market-core complete rows):**
  - **Naive Persistence ($\hat{y}_{t+1} = y_t$):** MAE = **₹92.09/g**, RMSE = **₹124.22/g**.
  - **3-Event Rolling SMA:** MAE = **₹164.77/g**, RMSE = **₹210.98/g**.
- **Sample Gate Status:** `INSUFFICIENT_DATA_FOR_SUPERVISED_TRAINING` (`43 / 50` market-core complete rows; `7` more valid aligned events required before experimental supervised XGBoost training in `train_model.py`).

---

## 4. End-to-End Pipeline Update Runner
Run the full deterministic pipeline verification (data reconstruction + validation):
```bash
PYTHONPATH=backend backend/.venv/bin/python backend/ml/training/update_pipeline.py
PYTHONPATH=backend backend/.venv/bin/python scripts/validate_pipeline_outputs.py
```
This cleans and deduplicates KJPL events (`kjpl_events.csv` + `kjpl_excluded_events.csv`), computes market features (`market_features.csv`), filters synthetic/duplicate news (`analyzed_news.csv`), rebuilds `gold_training_dataset.csv` and `training_readiness_report.json`, and updates `evaluation_report.json`.
