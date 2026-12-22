from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db.base import Base  # noqa: E402
import app.models  # noqa: E402, F401
from app.models.bullion import BullionLatestRate, BullionRateObservation  # noqa: E402
from app.services.kjpl.city_parser import (  # noqa: E402
    detect_identical_city_rates,
    parse_kjpl_all_city_rates,
    parse_kjpl_live_feed,
)
from app.services.kjpl.city_schemas import ParsedCityRate  # noqa: E402
from app.services.kjpl.persistence import persist_parsed_payload, seed_bullion_metadata  # noqa: E402
from scripts.collect_kjpl_csv import _build_coverage_report  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")


def _run_alembic(db_url: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "ENVIRONMENT": "test",
        "AUTH_ENABLED": "false",
        "DATABASE_URL": db_url,
        "MIGRATION_DATABASE_URL": db_url,
    }
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
    )


def _make_isolated_session(tmp_path: Path):
    db_file = tmp_path / "isolated_pr_a.db"
    db_url = f"sqlite:///{db_file}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return db_url, engine, sessionmaker(bind=engine)


def _mjdta_html(
    *,
    silver_gst_row: str = "<tr><td>SILVER</td><td>180.25</td></tr>",
    updated_row: str = "<tr><td>UPDATED</td><td>11-12-2026 10:15:00 am</td></tr>",
    clock_span: str = '<span class="mjdma_data">Time : 10:15 am</span>',
) -> str:
    return f"""
    <html><body>
      {clock_span}
      <span class="gold-rate">12,025.00</span>
      <span class="silver-rate">175.00</span>
      <table class="chennairate_table">
        <tr><td>MJDTA RATE (WITH GST)</td></tr>
        {updated_row}
        <tr><td>GOLD</td><td>12,385.75</td></tr>
        {silver_gst_row}
      </table>
    </body></html>
    """


def test_migration_fresh_db_seed_and_matching_vs_conflicting_silver_gst(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'fresh.db'}"
    assert _run_alembic(db_url, "upgrade", "head").returncode == 0
    eng = create_engine(db_url)
    with eng.connect() as conn:
        row = conn.execute(text(
            "SELECT product_id, metal, CAST(purity AS FLOAT), unit, rate_type, source_product_id, is_active "
            "FROM bullion_products WHERE product_id = 'MJDTA_SILVER_GST'"
        )).fetchone()
        assert row is not None
        assert row[0] == "MJDTA_SILVER_GST"
        assert row[1] == "SILVER"
        assert abs(float(row[2]) - 0.999) < 1e-4
        assert row[3] == "1g"
        assert row[4] == "MJDTA_BENCHMARK"
        assert row[5] == "MJDTA_SILVER_GST"
        assert bool(row[6]) is True

    # Matching existing product accepted on upgrade
    assert _run_alembic(db_url, "downgrade", "f4a9b2c1d3e5").returncode == 0
    with eng.begin() as conn:
        conn.execute(text(
            "INSERT INTO bullion_products (product_id, product_name, metal, purity, weight, unit, rate_type, source_product_id, is_active) "
            "VALUES ('MJDTA_SILVER_GST', 'MJDTA Silver Benchmark (With 3% GST)', 'SILVER', 0.9990, 1.0, '1g', 'MJDTA_BENCHMARK', 'MJDTA_SILVER_GST', 1)"
        ))
    assert _run_alembic(db_url, "upgrade", "head").returncode == 0
    with eng.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM bullion_products WHERE product_id = 'MJDTA_SILVER_GST'")).scalar() == 1

    # Conflicting existing product rejected without overwriting
    db_conflict = f"sqlite:///{tmp_path / 'conflict.db'}"
    assert _run_alembic(db_conflict, "upgrade", "f4a9b2c1d3e5").returncode == 0
    eng_conflict = create_engine(db_conflict)
    with eng_conflict.begin() as conn:
        conn.execute(text(
            "INSERT INTO bullion_products (product_id, product_name, metal, purity, weight, unit, rate_type, source_product_id, is_active) "
            "VALUES ('MJDTA_SILVER_GST', 'Wrong Name', 'GOLD', 0.9160, 1.0, '1g', 'RETAIL', 'MJDTA_SILVER_GST', 1)"
        ))
    res = _run_alembic(db_conflict, "upgrade", "head")
    assert res.returncode != 0
    assert "Conflicting metadata" in (res.stdout + res.stderr)
    with eng_conflict.connect() as conn:
        row = conn.execute(text("SELECT metal FROM bullion_products WHERE product_id = 'MJDTA_SILVER_GST'")).fetchone()
        assert row is not None and row[0] == "GOLD"


@pytest.mark.parametrize("mode", ["zero", "obs_only", "latest_only", "both"])
def test_downgrade_observability_and_reference_protection(tmp_path: Path, mode: str) -> None:
    db_url = f"sqlite:///{tmp_path / f'dg_{mode}.db'}"
    assert _run_alembic(db_url, "upgrade", "head").returncode == 0
    eng = create_engine(db_url)

    with eng.begin() as conn:
        conn.execute(text(
            "INSERT INTO bullion_cities (city_code, display_name, state, is_active, sort_order) "
            "VALUES ('CHENNAI', 'Chennai', 'Tamil Nadu', 1, 1)"
        ))
        conn.execute(text(
            "INSERT INTO bullion_products (product_id, product_name, metal, purity, weight, unit, rate_type, source_product_id, is_active) "
            "VALUES ('UNRELATED_PROD', 'Unrelated', 'GOLD', 0.9990, 1.0, '1g', 'RETAIL', '999', 1)"
        ))
        if mode in ("obs_only", "both"):
            conn.execute(text(
                "INSERT INTO bullion_rate_observations "
                "(city_code, product_id, price, currency, rate_type, unit, observed_at, source_name, source_url, validation_status, freshness_status, is_changed, observation_kind, revision_number, provider_id) "
                "VALUES ('CHENNAI', 'MJDTA_SILVER_GST', 180.25, 'INR', 'MJDTA_BENCHMARK', '1g', '2026-12-11T05:00:00Z', 'KJPL', 'http://www.kjpl.in/', 'VALID', 'FRESH', 1, 'ORIGINAL', 1, 'kjpl')"
            ))
        if mode in ("latest_only", "both"):
            conn.execute(text(
                "INSERT INTO bullion_latest_rates "
                "(city_code, product_id, latest_price, change_inr, change_pct, currency, unit, rate_type, last_collected_at, last_verified_at, freshness_status, source_url, validation_status, provider_id) "
                "VALUES ('CHENNAI', 'MJDTA_SILVER_GST', 180.25, 0.0, 0.0, 'INR', '1g', 'MJDTA_BENCHMARK', '2026-12-11T05:00:00Z', '2026-12-11T05:00:00Z', 'FRESH', 'http://www.kjpl.in/', 'VALID', 'kjpl')"
            ))

    res = _run_alembic(db_url, "downgrade", "f4a9b2c1d3e5")
    assert res.returncode == 0
    combined = res.stdout + res.stderr

    with eng.connect() as conn:
        silver_cnt = conn.execute(text("SELECT COUNT(*) FROM bullion_products WHERE product_id = 'MJDTA_SILVER_GST'")).scalar()
        unrelated_cnt = conn.execute(text("SELECT COUNT(*) FROM bullion_products WHERE product_id = 'UNRELATED_PROD'")).scalar()
        assert unrelated_cnt == 1

    if mode == "zero":
        assert silver_cnt == 0
    else:
        assert silver_cnt == 1
        assert "Skipping deletion of bullion_products 'MJDTA_SILVER_GST'" in combined
        exp_obs = "1 observation(s)" if mode in ("obs_only", "both") else "0 observation(s)"
        exp_lat = "1 latest-rate row(s)" if mode in ("latest_only", "both") else "0 latest-rate row(s)"
        assert exp_obs in combined and exp_lat in combined

    assert _run_alembic(db_url, "downgrade", "f4a9b2c1d3e5").returncode == 0


def test_collector_persistence_with_seeded_silver_gst_and_missing_fk_failure(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'seeded.db'}"
    assert _run_alembic(db_url, "upgrade", "head").returncode == 0
    eng = create_engine(db_url, connect_args={"check_same_thread": False})
    payload = parse_kjpl_all_city_rates(_mjdta_html(), reference_time=datetime(2026, 12, 11, 10, 30, tzinfo=IST))
    with sessionmaker(bind=eng)() as session:
        seed_bullion_metadata(session, ensure_schema=False)
        res = persist_parsed_payload(payload, session=session, mirror_csv=False)
        assert res["status"] == "SUCCESS"
        assert session.query(BullionRateObservation).filter_by(product_id="MJDTA_SILVER_GST").count() == 1

    # Missing product metadata before d2e4f6a8b1c0 causes clean FK failure
    db_missing_url = f"sqlite:///{tmp_path / 'missing_fk.db'}"
    assert _run_alembic(db_missing_url, "upgrade", "f4a9b2c1d3e5").returncode == 0
    eng_missing = create_engine(db_missing_url, connect_args={"check_same_thread": False})

    @event.listens_for(eng_missing, "connect")
    def _fk_on(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    with sessionmaker(bind=eng_missing)() as session:
        with pytest.raises(Exception):
            session.execute(text(
                "INSERT INTO bullion_rate_observations "
                "(city_code, product_id, price, currency, rate_type, unit, observed_at, source_name, source_url, validation_status, freshness_status, is_changed, observation_kind, revision_number) "
                "VALUES ('CHENNAI', 'MJDTA_SILVER_GST', 180.25, 'INR', 'MJDTA_BENCHMARK', '1g', '2026-12-11T05:00:00Z', 'KJPL', 'http://www.kjpl.in/', 'VALID', 'FRESH', 1, 'ORIGINAL', 1)"
            ))


def test_mjdta_silver_gst_parser_and_quarantine_and_timestamps(tmp_path: Path) -> None:
    # Missing field
    p_missing = parse_kjpl_all_city_rates(_mjdta_html(silver_gst_row=""), reference_time=datetime(2026, 12, 11, 10, 30, tzinfo=IST))
    assert all(r.product_id != "MJDTA_SILVER_GST" for r in p_missing.city_rates)

    # Invalid value quarantined
    p_bad = parse_kjpl_all_city_rates(_mjdta_html(silver_gst_row="<tr><td>SILVER</td><td>45.00</td></tr>"), reference_time=datetime(2026, 12, 11, 10, 30, tzinfo=IST))
    assert len([r for r in p_bad.quarantined_rates if r.product_id == "MJDTA_SILVER_GST"]) == 1

    # Changed / unchanged / missing timestamp
    _, _, SessionLocal = _make_isolated_session(tmp_path)
    p1 = parse_kjpl_all_city_rates(_mjdta_html(), reference_time=datetime(2026, 12, 11, 10, 30, tzinfo=IST))
    p2_same = parse_kjpl_all_city_rates(_mjdta_html(), reference_time=datetime(2026, 12, 11, 10, 45, tzinfo=IST))
    p3_changed = parse_kjpl_all_city_rates(
        _mjdta_html(silver_gst_row="<tr><td>SILVER</td><td>185.00</td></tr>", updated_row="<tr><td>UPDATED</td><td>11-12-2026 11:00:00 am</td></tr>"),
        reference_time=datetime(2026, 12, 11, 11, 5, tzinfo=IST),
    )
    p4_no_ts = parse_kjpl_all_city_rates(_mjdta_html(updated_row="", clock_span=""), reference_time=datetime(2026, 12, 11, 11, 15, tzinfo=IST))
    assert p4_no_ts.source_updated_at is None

    with SessionLocal() as session:
        assert persist_parsed_payload(p1, session=session, mirror_csv=False)["records_inserted"] == 4
        r2 = persist_parsed_payload(p2_same, session=session, mirror_csv=False)
        assert r2["records_inserted"] == 0 and r2["records_unchanged"] == 4
        r3 = persist_parsed_payload(p3_changed, session=session, mirror_csv=False)
        assert r3["records_changed"] >= 1
        assert float(session.query(BullionLatestRate).filter_by(product_id="MJDTA_SILVER_GST").one().latest_price) == 185.00


def test_unknown_records_logged_and_five_city_provenance(tmp_path: Path) -> None:
    raw_txt = "\n".join([
        "1\tSPOT-GOLD\t-\t3650.00\t3659.07\t3670\t3640\t3650",
        "1\tSPOT-PLATINUM\t-\t1000.00\t1010.00\t1020\t990\t1000",
        "2\tGOLDPETAL\tGOLD\t131000\t131200\t131500\t130800\t131000",
        "3\t48\t-\t13100\t13155\t0\t0\t0",
        "3\t49\t-\t13100\t13155\t0\t0\t0",
        "3\t50\t-\t13100\t13155\t0\t0\t0",
        "3\t51\t-\t13100\t13155\t0\t0\t0",
        "3\t52\t-\t13100\t13155\t0\t0\t0",
        "3\t99\t-\t5000\t5100\t0\t0\t0",
        "4\t0\t0\t1\t0\t0\t12/11/2026 07:27:50 AM",
    ])
    rpanel = {"commoditydetails": [{"com_id": "105", "com_name": "MYSTERY"}]}
    payload = parse_kjpl_live_feed(raw_txt, rpanel_json=rpanel, reference_time=datetime(2026, 12, 11, 8, 0, tzinfo=IST))
    assert len(payload.unknown_records) == 4
    prov = detect_identical_city_rates(payload.city_rates)
    assert prov["identical_prices"] is True and prov["provenance_verified"] is True

    _, _, SessionLocal = _make_isolated_session(tmp_path)
    with SessionLocal() as session:
        res = persist_parsed_payload(payload, session=session, source_key="KJPL_LIVE", mirror_csv=False)
        assert res["records_inserted"] == 6 and res["unknown_records_count"] == 4
        cov = _build_coverage_report(
            payload,
            res,
            expected_products=("GOLD_100G_999", "KJPL_SPOT_GOLD_USD"),
            expected_cities=("CHENNAI", "BENGALURU", "MUMBAI", "COIMBATORE", "HYDERABAD"),
        )
        assert cov["five_city_provenance"]["provenance_verified"] is True

    # Accidental national-ID copy across 5 cities flagged as provenance_verified=False
    copied = [
        ParsedCityRate(
            city_code=c, city_display_name=c, product_id="GOLD_100G_999", product_name="GOLD",
            metal="GOLD", purity=0.999, weight=1.0, unit="1g", rate_type="RETAIL",
            price=13155.0, currency="INR", source_product_id="47",
        )
        for c in ("CHENNAI", "BENGALURU", "MUMBAI", "COIMBATORE", "HYDERABAD")
    ]
    assert detect_identical_city_rates(copied)["provenance_verified"] is False
