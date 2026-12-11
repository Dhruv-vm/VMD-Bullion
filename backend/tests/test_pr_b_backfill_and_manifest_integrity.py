from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session as OrmSession, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db.base import Base  # noqa: E402
import app.models  # noqa: E402, F401
from app.models.bullion import BullionRateObservation  # noqa: E402
from app.services.kjpl.persistence import seed_bullion_metadata  # noqa: E402
from ml.training.clean_kjpl_events import clean_events_with_audit  # noqa: E402
from scripts.backfill_historical_archives import (  # noqa: E402
    build_manifest_payload,
    compute_manifest_checksum,
    load_archive_candidates,
    run_backfill,
    validate_and_load_manifest,
)


def _make_isolated_session(tmp_path: Path):
    db_file = tmp_path / "isolated_pr_b.db"
    db_url = f"sqlite:///{db_file}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return db_url, engine, sessionmaker(bind=engine)


def test_manifest_sha256_integrity_and_tamper_detection(tmp_path: Path) -> None:
    manifest_file = PROJECT_ROOT / "data/reports/p0_22_backfill_manifest.json"
    items = validate_and_load_manifest(manifest_file)
    assert len(items) == 94

    base_data = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert base_data["content_sha256"] == "59ca673a5c39a0cba142d416a9864becf7816ae70c0e1b13ee1354c0f953f61a"

    # Deterministic serialization invariant to key order
    reordered = {k: base_data[k] for k in reversed(list(base_data.keys()))}
    assert compute_manifest_checksum(reordered) == base_data["content_sha256"]

    # Modified price
    d_price = copy.deepcopy(base_data)
    d_price["items"][0]["price"] = 99999.0
    p_price = tmp_path / "m_price.json"
    p_price.write_text(json.dumps(d_price), encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        validate_and_load_manifest(p_price)

    # Modified timestamp
    d_ts = copy.deepcopy(base_data)
    d_ts["items"][0]["observed_at"] = "2026-09-19T15:00:00+00:00"
    p_ts = tmp_path / "m_ts.json"
    p_ts.write_text(json.dumps(d_ts), encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        validate_and_load_manifest(p_ts)

    # Added / removed candidate
    d_rem = copy.deepcopy(base_data)
    d_rem["items"].pop()
    p_rem = tmp_path / "m_rem.json"
    p_rem.write_text(json.dumps(d_rem), encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        validate_and_load_manifest(p_rem)

    # Missing checksum
    d_miss = copy.deepcopy(base_data)
    d_miss.pop("content_sha256", None)
    p_miss = tmp_path / "m_miss.json"
    p_miss.write_text(json.dumps(d_miss), encoding="utf-8")
    with pytest.raises(ValueError, match="missing or malformed"):
        validate_and_load_manifest(p_miss)

    # Malformed checksum
    d_bad = copy.deepcopy(base_data)
    d_bad["content_sha256"] = "not-a-valid-sha256"
    p_bad = tmp_path / "m_bad.json"
    p_bad.write_text(json.dumps(d_bad), encoding="utf-8")
    with pytest.raises(ValueError, match="missing or malformed"):
        validate_and_load_manifest(p_bad)


def test_sunday_exclusion_manifest_driven_and_idempotent_backfill(tmp_path: Path) -> None:
    kjpl_csv = tmp_path / "kjpl_rates.csv"
    kjpl_csv.write_text(
        "observed_at,published_time,gold_mjdta,silver_mjdta,source\n"
        "2026-09-19T20:06:43+05:30,Time : 09:29 am,14285.0,260.0,KJPL\n"
        "2026-09-20T15:30:56+05:30,Time : 09:29 am,14285.0,260.0,KJPL\n"
        "2026-11-01T16:51:53+05:30,Time : 09:37 am,12730.0,200.0,KJPL\n",
        encoding="utf-8",
    )
    city_csv = tmp_path / "city_rates.csv"
    city_csv.write_text("", encoding="utf-8")

    candidates, rejected = load_archive_candidates(kjpl_csv=kjpl_csv, city_csv=city_csv)
    assert len(candidates) == 2
    assert len([r for r in rejected if r.get("reason") == "sunday_carryover_or_closed_market"]) == 4

    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(build_manifest_payload(candidates, rejected)), encoding="utf-8")

    # Modified/emptied CSV cannot alter manifest-driven execution
    kjpl_csv.write_text("observed_at,published_time,gold_mjdta,silver_mjdta,source\n", encoding="utf-8")
    db_url, _, SessionLocal = _make_isolated_session(tmp_path)
    with SessionLocal() as s:
        seed_bullion_metadata(s, ensure_schema=True)

    dry = run_backfill(db_url, execute=False, manifest_path=manifest_path)
    assert dry["mode"] == "DRY_RUN" and dry["ready_to_insert"] == 2 and dry["inserted_count"] == 0

    exec1 = run_backfill(db_url, execute=True, manifest_path=manifest_path)
    assert exec1["inserted_count"] == 2

    exec2 = run_backfill(db_url, execute=True, manifest_path=manifest_path)
    assert exec2["already_in_db_duplicates"] == 2 and exec2["inserted_count"] == 0


def test_backfill_requires_allow_production_write_and_rolls_back_on_error(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="allow-production-write"):
        run_backfill("postgresql://user:pass@localhost:5432/db", execute=True, allow_production_write=False)

    db_url, _, SessionLocal = _make_isolated_session(tmp_path)
    with SessionLocal() as s:
        seed_bullion_metadata(s, ensure_schema=True)

    kjpl_csv = tmp_path / "kjpl_rates.csv"
    kjpl_csv.write_text(
        "observed_at,published_time,gold_mjdta,silver_mjdta,source\n"
        "2026-09-19T20:06:43+05:30,Time : 09:29 am,14285.0,260.0,KJPL\n",
        encoding="utf-8",
    )
    city_csv = tmp_path / "city_rates.csv"
    city_csv.write_text("", encoding="utf-8")

    call_count = 0
    orig_execute = OrmSession.execute

    def flaky_execute(self, statement, params=None, *args, **kwargs):
        nonlocal call_count
        if "INSERT INTO bullion_rate_observations" in str(statement):
            call_count += 1
            if call_count == 2:
                raise RuntimeError("Simulated mid-batch DB failure")
        return orig_execute(self, statement, params, *args, **kwargs)

    with patch.object(OrmSession, "execute", flaky_execute):
        with pytest.raises(RuntimeError, match="Simulated mid-batch DB failure"):
            run_backfill(db_url, execute=True, kjpl_csv=kjpl_csv, city_csv=city_csv)

    with SessionLocal() as s:
        assert s.query(BullionRateObservation).count() == 0


def test_legacy_future_source_timestamp_excluded_in_ml_audit() -> None:
    df = pd.DataFrame([{
        "observed_at": "2026-11-12T08:14:21+00:00",
        "source_published_at": "2026-12-11T08:14:14+00:00",
        "published_time": "2026-12-11T08:14:14+00:00",
        "gold_mjdta": 12815.0,
        "silver_mjdta": 200.0,
        "source": "KJPL",
        "source_timestamp_precision": "FULL",
    }])
    cleaned, _, summary = clean_events_with_audit(df)
    assert len(cleaned) == 0
    assert summary["excluded_rows"] == 1
    assert summary["exclusion_reason_counts"].get("INVALID_FUTURE_SOURCE_TIMESTAMP", 0) == 1
