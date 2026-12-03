"""fix_prospective_eval_trigger_22k

Update fn_validate_prospective_evaluation_insert() on PostgreSQL (and corresponding
SQLite hindsight/evaluation triggers) to accept canonical MJDTA_GOLD_22K (purity 0.9160)
alongside legacy MJDTA_GOLD_24K (purity 0.9990).

Revision ID: f4a9b2c1d3e5
Revises: c1f8a3d5e7b2
Create Date: 2026-12-03 16:18:00.000000
"""
from typing import Sequence, Union

from alembic import op


revision: str = "f4a9b2c1d3e5"
down_revision: Union[str, Sequence[str], None] = "c1f8a3d5e7b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _pg_validate_eval_fn(*, allow_22k: bool) -> str:
    product_cond = (
        "tgt.product_id NOT IN ('MJDTA_GOLD_22K', 'MJDTA_GOLD_24K')"
        if allow_22k
        else "tgt.product_id <> 'MJDTA_GOLD_24K'"
    )
    purity_cond = (
        "tgt.prod_purity NOT IN (0.9160, 0.9990)"
        if allow_22k
        else "tgt.prod_purity <> 0.9990"
    )
    sub_product_cond = (
        "product_id IN ('MJDTA_GOLD_22K', 'MJDTA_GOLD_24K')"
        if allow_22k
        else "product_id = 'MJDTA_GOLD_24K'"
    )
    return f"""
    CREATE OR REPLACE FUNCTION public.fn_validate_prospective_evaluation_insert()
    RETURNS trigger
    LANGUAGE plpgsql
    AS $function$
    DECLARE
        fc RECORD;
        tgt RECORD;
        origin_pub timestamptz;
        post_pub_count integer;
        expected_price numeric(14,2);
        expected_lr double precision;
        expected_dir text;
    BEGIN
        SELECT * INTO fc FROM forecast_runs WHERE forecast_id = NEW.forecast_id;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'DB Evaluation Violation: forecast_id % does not exist', NEW.forecast_id;
        END IF;

        IF NEW.generation_mode = 'PROSPECTIVE' OR fc.generation_mode = 'PROSPECTIVE' THEN
            IF fc.generation_mode <> 'PROSPECTIVE' OR NEW.generation_mode <> 'PROSPECTIVE' THEN
                RAISE EXCEPTION 'DB Evaluation Violation: mode mismatch (forecast=%, evaluation=%)', fc.generation_mode, NEW.generation_mode;
            END IF;
            IF NEW.arm <> fc.arm OR NEW.horizon_publications <> fc.horizon_publications OR NEW.origin_observed_at <> fc.origin_observed_at THEN
                RAISE EXCEPTION 'DB Evaluation Violation: evaluation provenance (arm/horizon/origin) does not match forecast %', NEW.forecast_id;
            END IF;
            IF NEW.model_version IS NOT NULL AND NEW.model_version <> fc.model_version THEN
                RAISE EXCEPTION 'DB Evaluation Violation: model_version mismatch (% <> %)', NEW.model_version, fc.model_version;
            END IF;
            IF NEW.protocol_version IS NOT NULL AND NEW.protocol_version <> fc.protocol_version THEN
                RAISE EXCEPTION 'DB Evaluation Violation: protocol_version mismatch (% <> %)', NEW.protocol_version, fc.protocol_version;
            END IF;
            IF NEW.target_observation_id IS NULL THEN
                RAISE EXCEPTION 'DB Evaluation Violation: target_observation_id is required for PROSPECTIVE evaluation';
            END IF;

            SELECT o.*, p.purity AS prod_purity, p.unit AS prod_unit, p.rate_type AS prod_rate_type
            INTO tgt
            FROM bullion_rate_observations o
            JOIN bullion_products p ON p.product_id = o.product_id
            WHERE o.id = NEW.target_observation_id;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'DB Evaluation Violation: target_observation_id % not found', NEW.target_observation_id;
            END IF;

            IF {product_cond}
               OR tgt.city_code <> 'CHENNAI'
               OR tgt.source_product_id <> 'MJDTA_GOLD'
               OR tgt.validation_status <> 'VALID'
               OR tgt.unit <> '1g'
               OR tgt.rate_type <> 'MJDTA_BENCHMARK'
               OR tgt.source_published_at IS NULL
               OR tgt.observation_kind <> 'ORIGINAL'
               OR {purity_cond}
               OR tgt.prod_unit <> '1g'
               OR tgt.prod_rate_type <> 'MJDTA_BENCHMARK' THEN
                RAISE EXCEPTION 'DB Evaluation Violation: target_observation_id % is not an authoritative MJDTA observation', NEW.target_observation_id;
            END IF;

            IF tgt.observed_at <= fc.origin_observed_at THEN
                RAISE EXCEPTION 'DB Evaluation Violation: target observation (%) must be strictly after origin (%)', tgt.observed_at, fc.origin_observed_at;
            END IF;
            IF tgt.observed_at <= fc.generated_at THEN
                RAISE EXCEPTION 'DB Evaluation Violation: target observation (%) predates forecast generation (%)', tgt.observed_at, fc.generated_at;
            END IF;
            IF NEW.matured_observed_at <> tgt.observed_at THEN
                RAISE EXCEPTION 'DB Evaluation Violation: fabricated matured_observed_at (% <> %)', NEW.matured_observed_at, tgt.observed_at;
            END IF;
            IF NEW.evaluated_at < tgt.observed_at OR NEW.evaluated_at < fc.generated_at THEN
                RAISE EXCEPTION 'DB Evaluation Violation: evaluated_at (%) precedes target maturity or forecast generation', NEW.evaluated_at;
            END IF;

            IF fc.origin_observation_id IS NOT NULL THEN
                SELECT source_published_at INTO origin_pub FROM bullion_rate_observations WHERE id = fc.origin_observation_id;
            END IF;
            origin_pub := COALESCE(origin_pub, fc.origin_source_published_at, fc.origin_observed_at);

            SELECT COUNT(DISTINCT source_published_at) INTO post_pub_count
            FROM bullion_rate_observations
            WHERE {sub_product_cond}
              AND city_code = 'CHENNAI'
              AND source_product_id = 'MJDTA_GOLD'
              AND validation_status = 'VALID'
              AND unit = '1g'
              AND rate_type = 'MJDTA_BENCHMARK'
              AND source_published_at IS NOT NULL
              AND observation_kind = 'ORIGINAL'
              AND observed_at > fc.origin_observed_at
              AND source_published_at > origin_pub
              AND source_published_at <= tgt.source_published_at;
            IF post_pub_count <> fc.horizon_publications THEN
                RAISE EXCEPTION 'DB Evaluation Violation: target publication rank % does not satisfy horizon %', post_pub_count, fc.horizon_publications;
            END IF;

            expected_price := COALESCE(tgt.normalized_price_per_gram, tgt.price);
            IF ABS(NEW.actual_price_inr_per_g - expected_price) > 0.01 THEN
                RAISE EXCEPTION 'DB Evaluation Violation: actual_price (% <> %) does not match target observation', NEW.actual_price_inr_per_g, expected_price;
            END IF;

            expected_lr := LN((expected_price / fc.origin_price_inr_per_g)::double precision);
            IF ABS(NEW.actual_log_return - expected_lr) > 0.0001 THEN
                RAISE EXCEPTION 'DB Evaluation Violation: actual_log_return (% <> %) does not match target return', NEW.actual_log_return, expected_lr;
            END IF;

            IF ABS(expected_lr) <= 0.0005 THEN
                expected_dir := 'FLAT';
            ELSIF expected_lr > 0 THEN
                expected_dir := 'UP';
            ELSE
                expected_dir := 'DOWN';
            END IF;
            IF NEW.actual_direction <> expected_dir THEN
                RAISE EXCEPTION 'DB Evaluation Violation: actual_direction (% <> %)', NEW.actual_direction, expected_dir;
            END IF;
        END IF;
        RETURN NEW;
    END;
    $function$;
    """


def _sqlite_triggers(*, allow_22k: bool) -> tuple[str, str]:
    prod_expr = (
        "o.product_id IN ('MJDTA_GOLD_22K', 'MJDTA_GOLD_24K')"
        if allow_22k
        else "o.product_id = 'MJDTA_GOLD_24K'"
    )
    pur_expr = (
        "p.purity IN (0.9160, 0.9990)"
        if allow_22k
        else "p.purity = 0.9990"
    )
    sub_prod_expr = (
        "product_id IN ('MJDTA_GOLD_22K', 'MJDTA_GOLD_24K')"
        if allow_22k
        else "product_id = 'MJDTA_GOLD_24K'"
    )

    hindsight = f"""
    CREATE TRIGGER trg_forecast_runs_no_hindsight_sqlite
    BEFORE INSERT ON forecast_runs
    FOR EACH ROW WHEN NEW.generation_mode = 'PROSPECTIVE' AND (
        NEW.target_observation_id IS NOT NULL
        OR NEW.target_observed_at IS NOT NULL
        OR julianday(NEW.generated_at) < julianday(NEW.origin_observed_at)
        OR (
            SELECT COUNT(DISTINCT o.source_published_at)
            FROM bullion_rate_observations o
            JOIN bullion_products p ON p.product_id = o.product_id
            WHERE {prod_expr}
              AND o.city_code = 'CHENNAI'
              AND o.source_product_id = 'MJDTA_GOLD'
              AND o.validation_status = 'VALID'
              AND o.unit = '1g'
              AND o.rate_type = 'MJDTA_BENCHMARK'
              AND o.source_published_at IS NOT NULL
              AND o.observation_kind = 'ORIGINAL'
              AND COALESCE(o.normalized_price_per_gram, o.price) > 0
              AND {pur_expr}
              AND p.unit = '1g'
              AND p.rate_type = 'MJDTA_BENCHMARK'
              AND julianday(o.observed_at) > julianday(NEW.origin_observed_at)
              AND julianday(o.source_published_at) > julianday(
                  COALESCE(
                      (SELECT source_published_at FROM bullion_rate_observations WHERE id = NEW.origin_observation_id),
                      NEW.origin_source_published_at,
                      NEW.origin_observed_at
                  )
              )
        ) >= NEW.horizon_publications
    )
    BEGIN
        SELECT RAISE(ABORT, 'DB Hindsight Violation: invalid prospective forecast');
    END;
    """

    eval_trg = f"""
    CREATE TRIGGER trg_forecast_evaluations_validate_insert_sqlite
    BEFORE INSERT ON forecast_evaluations
    FOR EACH ROW WHEN NEW.generation_mode = 'PROSPECTIVE' OR (
        SELECT generation_mode FROM forecast_runs WHERE forecast_id = NEW.forecast_id
    ) = 'PROSPECTIVE'
    BEGIN
        SELECT CASE
            WHEN NOT EXISTS (SELECT 1 FROM forecast_runs WHERE forecast_id = NEW.forecast_id)
                THEN RAISE(ABORT, 'DB Evaluation Violation: missing forecast_id')
            WHEN NEW.generation_mode <> 'PROSPECTIVE'
                 OR (SELECT generation_mode FROM forecast_runs WHERE forecast_id = NEW.forecast_id) <> 'PROSPECTIVE'
                THEN RAISE(ABORT, 'DB Evaluation Violation: mode mismatch')
            WHEN NEW.arm <> (SELECT arm FROM forecast_runs WHERE forecast_id = NEW.forecast_id)
                 OR NEW.horizon_publications <> (SELECT horizon_publications FROM forecast_runs WHERE forecast_id = NEW.forecast_id)
                 OR ABS(julianday(NEW.origin_observed_at) - julianday((SELECT origin_observed_at FROM forecast_runs WHERE forecast_id = NEW.forecast_id))) > 1e-6
                THEN RAISE(ABORT, 'DB Evaluation Violation: provenance mismatch')
            WHEN (NEW.model_version IS NOT NULL AND NEW.model_version <> (SELECT model_version FROM forecast_runs WHERE forecast_id = NEW.forecast_id))
                 OR (NEW.protocol_version IS NOT NULL AND NEW.protocol_version <> (SELECT protocol_version FROM forecast_runs WHERE forecast_id = NEW.forecast_id))
                THEN RAISE(ABORT, 'DB Evaluation Violation: model/protocol version mismatch')
            WHEN NEW.target_observation_id IS NULL
                 OR NOT EXISTS (
                     SELECT 1 FROM bullion_rate_observations o
                     JOIN bullion_products p ON p.product_id = o.product_id
                     WHERE o.id = NEW.target_observation_id
                       AND {prod_expr}
                       AND o.city_code = 'CHENNAI'
                       AND o.source_product_id = 'MJDTA_GOLD'
                       AND o.validation_status = 'VALID'
                       AND o.unit = '1g'
                       AND o.rate_type = 'MJDTA_BENCHMARK'
                       AND o.source_published_at IS NOT NULL
                       AND o.observation_kind = 'ORIGINAL'
                       AND {pur_expr}
                       AND p.unit = '1g'
                       AND p.rate_type = 'MJDTA_BENCHMARK'
                 )
                THEN RAISE(ABORT, 'DB Evaluation Violation: invalid target_observation_id')
            WHEN julianday((SELECT observed_at FROM bullion_rate_observations WHERE id = NEW.target_observation_id)) <= julianday((SELECT origin_observed_at FROM forecast_runs WHERE forecast_id = NEW.forecast_id))
                 OR julianday((SELECT observed_at FROM bullion_rate_observations WHERE id = NEW.target_observation_id)) <= julianday((SELECT generated_at FROM forecast_runs WHERE forecast_id = NEW.forecast_id))
                THEN RAISE(ABORT, 'DB Evaluation Violation: target does not postdate origin and generation')
            WHEN ABS(julianday(NEW.matured_observed_at) - julianday((SELECT observed_at FROM bullion_rate_observations WHERE id = NEW.target_observation_id))) > 1e-6
                THEN RAISE(ABORT, 'DB Evaluation Violation: matured_observed_at mismatch')
            WHEN julianday(NEW.evaluated_at) < julianday((SELECT observed_at FROM bullion_rate_observations WHERE id = NEW.target_observation_id)) - 1e-6
                THEN RAISE(ABORT, 'DB Evaluation Violation: evaluated_at precedes target maturity')
            WHEN (
                SELECT COUNT(DISTINCT source_published_at)
                FROM bullion_rate_observations
                WHERE {sub_prod_expr}
                  AND city_code = 'CHENNAI'
                  AND source_product_id = 'MJDTA_GOLD'
                  AND validation_status = 'VALID'
                  AND unit = '1g'
                  AND rate_type = 'MJDTA_BENCHMARK'
                  AND source_published_at IS NOT NULL
                  AND observation_kind = 'ORIGINAL'
                  AND julianday(observed_at) > julianday((SELECT origin_observed_at FROM forecast_runs WHERE forecast_id = NEW.forecast_id))
                  AND julianday(source_published_at) > julianday(
                      COALESCE(
                          (SELECT source_published_at FROM bullion_rate_observations WHERE id = (SELECT origin_observation_id FROM forecast_runs WHERE forecast_id = NEW.forecast_id)),
                          (SELECT origin_source_published_at FROM forecast_runs WHERE forecast_id = NEW.forecast_id),
                          (SELECT origin_observed_at FROM forecast_runs WHERE forecast_id = NEW.forecast_id)
                      )
                  )
                  AND julianday(source_published_at) <= julianday((SELECT source_published_at FROM bullion_rate_observations WHERE id = NEW.target_observation_id))
            ) <> (SELECT horizon_publications FROM forecast_runs WHERE forecast_id = NEW.forecast_id)
                THEN RAISE(ABORT, 'DB Evaluation Violation: horizon publication count mismatch')
            WHEN ABS(NEW.actual_price_inr_per_g - COALESCE((SELECT normalized_price_per_gram FROM bullion_rate_observations WHERE id = NEW.target_observation_id), (SELECT price FROM bullion_rate_observations WHERE id = NEW.target_observation_id))) > 0.01
                THEN RAISE(ABORT, 'DB Evaluation Violation: actual_price mismatch')
            WHEN ABS(NEW.actual_log_return - ln((1.0 * COALESCE((SELECT normalized_price_per_gram FROM bullion_rate_observations WHERE id = NEW.target_observation_id), (SELECT price FROM bullion_rate_observations WHERE id = NEW.target_observation_id))) / (1.0 * (SELECT origin_price_inr_per_g FROM forecast_runs WHERE forecast_id = NEW.forecast_id)))) > 0.0001
                THEN RAISE(ABORT, 'DB Evaluation Violation: actual_log_return mismatch')
        END;
    END;
    """
    return hindsight, eval_trg


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    if dialect == "postgresql":
        op.execute(_pg_validate_eval_fn(allow_22k=True))
        op.execute("DROP FUNCTION IF EXISTS fn_guard_forecast_evaluation_v2();")
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_forecast_runs_no_hindsight_sqlite;")
        op.execute("DROP TRIGGER IF EXISTS trg_forecast_evaluations_validate_insert_sqlite;")
        hindsight, eval_trg = _sqlite_triggers(allow_22k=True)
        op.execute(hindsight)
        op.execute(eval_trg)


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    if dialect == "postgresql":
        op.execute(_pg_validate_eval_fn(allow_22k=False))
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_forecast_runs_no_hindsight_sqlite;")
        op.execute("DROP TRIGGER IF EXISTS trg_forecast_evaluations_validate_insert_sqlite;")
        hindsight, eval_trg = _sqlite_triggers(allow_22k=False)
        op.execute(hindsight)
        op.execute(eval_trg)
