from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.services.providers.base import (
    NormalizedObservation,
    ProviderAdapter,
    RawPayload,
    ValidationState,
)
from app.services.providers.discrepancy import discrepancy_engine
from app.services.providers.health import health_tracker
from app.services.providers.persistence import persist_normalized_observations

logger = logging.getLogger(__name__)


class IngestionResult(BaseModel):
    provider_id: str
    status: str  # "SUCCESS", "PARTIAL", "FAILED", "UNAVAILABLE_SKIPPED"
    records_extracted: int = 0
    records_validated: int = 0
    records_inserted_latest: int = 0
    records_updated_latest: int = 0
    records_persisted_obs: int = 0
    records_quarantined: int = 0
    skipped_duplicates: int = 0
    latency_ms: float = 0.0
    error_message: Optional[str] = None
    executed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProviderIngestionService:
    """
    End-to-end ingestion orchestrator for multi-provider precious metal feeds.
    Connects adapter extraction, normalization, validation, persistence,
    health tracking, and real-time discrepancy analysis.
    """

    @staticmethod
    def ingest_provider(
        adapter: ProviderAdapter,
        db: Session,
        raw: Optional[RawPayload] = None,
    ) -> IngestionResult:
        """
        Execute full lifecycle ingestion for a single provider.
        """
        provider_id = adapter.provider_id.lower().strip()

        # Guard: Check availability
        if not adapter.is_available:
            logger.info(f"Skipping ingestion for provider '{provider_id}' (marked UNAVAILABLE / unintegrated)")
            return IngestionResult(
                provider_id=provider_id,
                status="UNAVAILABLE_SKIPPED",
                error_message="Provider is marked unavailable / unintegrated",
            )

        start_time = time.perf_counter()

        try:
            # 1. Fetch raw payload if not supplied
            raw_payload = raw if raw is not None else adapter.fetch_raw()

            # 2. Parse raw payload
            parsed_observations = adapter.parse(raw_payload)
            records_extracted = len(parsed_observations)

            # 3. Validate parsed observations
            validated_tuples = adapter.validate(parsed_observations)
            records_validated = len([v for _, v in validated_tuples if v.is_valid])

            # 4. Normalize onto standard 7-axis structure
            normalized_observations = adapter.normalize(validated_tuples)

            # 5. Provider Identity Guard
            for obs in normalized_observations:
                if obs.provider_id.lower().strip() != provider_id:
                    raise ValueError(
                        f"Provider identity violation: observation provider_id '{obs.provider_id}' "
                        f"does not match adapter provider_id '{provider_id}'"
                    )

            # 6. Atomic Persistence with safeguards
            persistence_stats = persist_normalized_observations(
                observations=normalized_observations,
                db=db,
                enforced_provider_id=provider_id,
                keep_history=adapter.keeps_history,
            )

            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

            # 7. Evaluate health telemetry
            valid_obs = [o for o in normalized_observations if o.validation_status == ValidationState.VALID]
            pub_times = [o.source_published_at for o in valid_obs if o.source_published_at is not None]
            latest_pub_time = max(pub_times) if pub_times else None

            health_tracker.record_success(
                provider_id=provider_id,
                publication_time=latest_pub_time,
                latency_ms=latency_ms,
                records_collected=len(valid_obs),
            )

            # 8. Cross-provider discrepancy evaluation
            if valid_obs:
                health_map = {pid: info.status for pid, info in health_tracker.get_all_health().items()}
                discrepancy_engine.evaluate_observations(
                    observations=valid_obs,
                    provider_health_map=health_map,
                )

            # Determine overall outcome status
            quarantined_count = persistence_stats.get("quarantined_records", 0)
            valid_inserted_or_updated = (
                persistence_stats.get("inserted_latest", 0) + persistence_stats.get("updated_latest", 0)
            )

            if records_extracted > 0 and valid_inserted_or_updated == 0 and quarantined_count > 0:
                status = "FAILED"
            elif quarantined_count > 0:
                status = "PARTIAL"
            else:
                status = "SUCCESS"

            return IngestionResult(
                provider_id=provider_id,
                status=status,
                records_extracted=records_extracted,
                records_validated=records_validated,
                records_inserted_latest=persistence_stats.get("inserted_latest", 0),
                records_updated_latest=persistence_stats.get("updated_latest", 0),
                records_persisted_obs=persistence_stats.get("inserted_observations", 0),
                records_quarantined=quarantined_count,
                skipped_duplicates=persistence_stats.get("skipped_duplicates", 0),
                latency_ms=latency_ms,
            )

        except Exception as e:
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
            logger.exception(f"Ingestion failed for provider '{provider_id}': {e}")
            health_tracker.record_failure(
                provider_id=provider_id,
                error_msg=str(e),
                latency_ms=latency_ms,
            )
            return IngestionResult(
                provider_id=provider_id,
                status="FAILED",
                error_message=str(e),
                latency_ms=latency_ms,
            )

    @classmethod
    def ingest_all_active_providers(
        cls,
        db: Session,
    ) -> Dict[str, IngestionResult]:
        """
        Orchestrate ingestion for all active and integrated providers in the registry.
        """
        from app.services.providers.registry import registry
        results: Dict[str, IngestionResult] = {}
        for adapter in registry.list_adapters():
            results[adapter.provider_id] = cls.ingest_provider(adapter, db)
        return results
