"""add_provider_id_and_multi_provider_persistence_keys

P0.9 Milestone: Multi-Provider Persistence & Integration Readiness
- Adds `provider_id` column to `bullion_latest_rates` (default='kjpl', server_default='kjpl', nullable=False).
- Drops single-provider unique constraint `uq_bullion_city_product` on `bullion_latest_rates`.
- Creates multi-provider unique constraint `uq_bullion_provider_city_product` on `(provider_id, city_code, product_id)`.
- Adds index `ix_bullion_latest_rates_provider_id` and cross-provider composite index `ix_bullion_latest_rates_city_product`.
- Adds `provider_id` column to `bullion_rate_observations` (default='kjpl', server_default='kjpl', nullable=False).
- Adds index `ix_bullion_rate_observations_provider_id` and composite time-series index `idx_bullion_obs_prov_city_prod_time`.
- Provides fully reversible downgrade for both SQLite and PostgreSQL dialects.

Revision ID: d2e4f6a8b1c0
Revises: f4a9b2c1d3e5
Create Date: 2026-11-29 10:30:00.000000
"""
from typing import Sequence, Union
import logging

from alembic import op
import sqlalchemy as sa

logger = logging.getLogger("alembic.migration")


revision: str = "d2e4f6a8b1c0"
down_revision: Union[str, Sequence[str], None] = "f4a9b2c1d3e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    # 1. Update bullion_latest_rates
    with op.batch_alter_table("bullion_latest_rates") as batch_op:
        batch_op.add_column(
            sa.Column("provider_id", sa.String(length=50), nullable=False, server_default="kjpl")
        )
        batch_op.drop_constraint("uq_bullion_city_product", type_="unique")
        batch_op.create_unique_constraint(
            "uq_bullion_provider_city_product",
            ["provider_id", "city_code", "product_id"]
        )
        batch_op.create_index(
            "ix_bullion_latest_rates_provider_id",
            ["provider_id"],
            unique=False
        )
        batch_op.create_index(
            "ix_bullion_latest_rates_city_product",
            ["city_code", "product_id"],
            unique=False
        )

    # 2. Update bullion_rate_observations
    saved_triggers: list[str] = []
    if dialect == "sqlite":
        cur = bind.execute(sa.text("SELECT name, sql FROM sqlite_master WHERE type='trigger';"))
        for trg_name, trg_sql in cur.fetchall():
            if trg_sql and "bullion_rate_observations" in trg_sql:
                saved_triggers.append(trg_sql)
                op.execute(f"DROP TRIGGER IF EXISTS {trg_name};")

    with op.batch_alter_table("bullion_rate_observations") as batch_op:
        batch_op.add_column(
            sa.Column("provider_id", sa.String(length=50), nullable=False, server_default="kjpl")
        )
        batch_op.create_index(
            "ix_bullion_rate_observations_provider_id",
            ["provider_id"],
            unique=False
        )
        batch_op.create_index(
            "idx_bullion_obs_prov_city_prod_time",
            ["provider_id", "city_code", "product_id", "observed_at"],
            unique=False
        )

    if dialect == "sqlite":
        for trg_sql in saved_triggers:
            op.execute(trg_sql)

    # 3. Idempotently seed MJDTA_SILVER_GST in bullion_products under migration privileges
    expected_silver_gst = {
        "product_id": "MJDTA_SILVER_GST",
        "product_name": "MJDTA Silver Benchmark (With 3% GST)",
        "metal": "SILVER",
        "purity": 0.9990,
        "weight": 1.0000,
        "unit": "1g",
        "rate_type": "MJDTA_BENCHMARK",
        "source_product_id": "MJDTA_SILVER_GST",
        "is_active": True,
    }
    existing = bind.execute(
        sa.text(
            "SELECT product_name, metal, purity, weight, unit, rate_type, source_product_id, is_active "
            "FROM bullion_products WHERE product_id = :pid"
        ),
        {"pid": "MJDTA_SILVER_GST"},
    ).fetchone()
    if existing is None:
        bind.execute(
            sa.text(
                "INSERT INTO bullion_products "
                "(product_id, product_name, metal, purity, weight, unit, rate_type, source_product_id, is_active) "
                "VALUES (:product_id, :product_name, :metal, :purity, :weight, :unit, :rate_type, :source_product_id, :is_active)"
            ),
            expected_silver_gst,
        )
    else:
        ex_name, ex_metal, ex_purity, ex_weight, ex_unit, ex_rate_type, ex_src_id, ex_active = existing
        conflicts: list[str] = []
        if ex_name != expected_silver_gst["product_name"]:
            conflicts.append(f"product_name={ex_name!r} != {expected_silver_gst['product_name']!r}")
        if str(ex_metal).upper() != expected_silver_gst["metal"]:
            conflicts.append(f"metal={ex_metal!r} != {expected_silver_gst['metal']!r}")
        if abs(float(ex_purity) - expected_silver_gst["purity"]) > 1e-4:
            conflicts.append(f"purity={ex_purity!r} != {expected_silver_gst['purity']!r}")
        if abs(float(ex_weight) - expected_silver_gst["weight"]) > 1e-4:
            conflicts.append(f"weight={ex_weight!r} != {expected_silver_gst['weight']!r}")
        if ex_unit != expected_silver_gst["unit"]:
            conflicts.append(f"unit={ex_unit!r} != {expected_silver_gst['unit']!r}")
        if ex_rate_type != expected_silver_gst["rate_type"]:
            conflicts.append(f"rate_type={ex_rate_type!r} != {expected_silver_gst['rate_type']!r}")
        if ex_src_id != expected_silver_gst["source_product_id"]:
            conflicts.append(f"source_product_id={ex_src_id!r} != {expected_silver_gst['source_product_id']!r}")
        if bool(ex_active) is not expected_silver_gst["is_active"]:
            conflicts.append(f"is_active={bool(ex_active)!r} != {expected_silver_gst['is_active']!r}")
        if conflicts:
            raise RuntimeError(
                "Conflicting metadata for existing bullion_products row 'MJDTA_SILVER_GST': "
                + "; ".join(conflicts)
            )


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    # 1. Revert bullion_rate_observations
    saved_triggers: list[str] = []
    if dialect == "sqlite":
        cur = bind.execute(sa.text("SELECT name, sql FROM sqlite_master WHERE type='trigger';"))
        for trg_name, trg_sql in cur.fetchall():
            if trg_sql and "bullion_rate_observations" in trg_sql:
                saved_triggers.append(trg_sql)
                op.execute(f"DROP TRIGGER IF EXISTS {trg_name};")

    with op.batch_alter_table("bullion_rate_observations") as batch_op:
        batch_op.drop_index("idx_bullion_obs_prov_city_prod_time")
        batch_op.drop_index("ix_bullion_rate_observations_provider_id")
        batch_op.drop_column("provider_id")

    if dialect == "sqlite":
        for trg_sql in saved_triggers:
            op.execute(trg_sql)

    # 2. Revert bullion_latest_rates
    with op.batch_alter_table("bullion_latest_rates") as batch_op:
        batch_op.drop_index("ix_bullion_latest_rates_city_product")
        batch_op.drop_index("ix_bullion_latest_rates_provider_id")
        batch_op.drop_constraint("uq_bullion_provider_city_product", type_="unique")
        batch_op.create_unique_constraint(
            "uq_bullion_city_product",
            ["city_code", "product_id"]
        )
        batch_op.drop_column("provider_id")

    # 3. Remove MJDTA_SILVER_GST seed only if unreferenced by any observation or latest rate
    obs_refs = bind.execute(
        sa.text("SELECT COUNT(*) FROM bullion_rate_observations WHERE product_id = :pid"),
        {"pid": "MJDTA_SILVER_GST"},
    ).scalar() or 0
    latest_refs = bind.execute(
        sa.text("SELECT COUNT(*) FROM bullion_latest_rates WHERE product_id = :pid"),
        {"pid": "MJDTA_SILVER_GST"},
    ).scalar() or 0
    if obs_refs == 0 and latest_refs == 0:
        bind.execute(
            sa.text("DELETE FROM bullion_products WHERE product_id = :pid"),
            {"pid": "MJDTA_SILVER_GST"},
        )
    else:
        msg = (
            f"Skipping deletion of bullion_products 'MJDTA_SILVER_GST' during downgrade: "
            f"referenced by {obs_refs} observation(s) and {latest_refs} latest-rate row(s)."
        )
        logger.warning(msg)
        print(f"[MIGRATION d2e4f6a8b1c0] {msg}")
