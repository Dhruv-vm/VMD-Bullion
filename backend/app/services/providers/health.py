from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Dict, Optional
from app.services.providers.base import ProviderHealthInfo, ProviderHealthStatus


class ProviderHealthTracker:
    """
    Thread-safe health and telemetry monitor for upstream bullion providers.
    Tracks latency, errors, publication freshness, and availability status.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._health_store: Dict[str, ProviderHealthInfo] = {}
        self._recent_transitions: list[dict[str, Any]] = []
        self._version: int = 0

    def get_version(self) -> int:
        with self._lock:
            return self._version

    def get_recent_transitions(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._recent_transitions[-30:])

    def register_provider(
        self,
        provider_id: str,
        display_name: str,
        is_active: bool = True,
        is_available: bool = True,
        initial_status: ProviderHealthStatus = ProviderHealthStatus.FRESH,
        error_message: Optional[str] = None,
        has_source_timestamp: bool = True,
    ) -> None:
        with self._lock:
            if provider_id not in self._health_store:
                self._health_store[provider_id] = ProviderHealthInfo(
                    provider_id=provider_id,
                    display_name=display_name,
                    is_active=is_active,
                    status=initial_status,
                    availability_pct=100.0 if is_available else 0.0,
                    error_message=error_message if error_message is not None else (None if is_available else "Provider onboarding pending official feed access"),
                    has_source_timestamp=has_source_timestamp,
                    is_timestamp_inferred=not has_source_timestamp,
                )
                self._version += 1

    def record_success(
        self,
        provider_id: str,
        publication_time: Optional[datetime] = None,
        latency_ms: Optional[float] = None,
        records_collected: int = 0,
        collected_at: Optional[datetime] = None,
    ) -> None:
        """
        collected_at: when the data was really collected. Pass it when re-reading stored rates,
        so that a database read never makes old data look newly collected.
        """
        now = datetime.now(timezone.utc)
        with self._lock:
            info = self._health_store.get(provider_id)
            if not info:
                return

            old_status = info.status
            info.last_successful_collection = collected_at or now
            if publication_time:
                info.last_source_publication = publication_time
                info.has_source_timestamp = True
                info.is_timestamp_inferred = False
            else:
                # Missing source publication timestamp: remain explicit; collection time is NEVER publication time
                info.has_source_timestamp = False
                info.is_timestamp_inferred = True

            if latency_ms is not None:
                info.response_latency_ms = round(latency_ms, 2)

            info.consecutive_failures = 0
            info.error_message = None

            # Handle recovery transition from UNAVAILABLE
            if old_status == ProviderHealthStatus.UNAVAILABLE:
                new_status = ProviderHealthStatus.RECOVERING
            elif old_status == ProviderHealthStatus.RECOVERING:
                new_status = self._evaluate_freshness(info, now)
            else:
                new_status = self._evaluate_freshness(info, now)

            info.status = new_status
            info.availability_pct = min(100.0, info.availability_pct + 1.0)
            info.updated_at = now

            if old_status != new_status:
                self._recent_transitions.append({
                    "provider_id": provider_id,
                    "previous_status": old_status.value,
                    "current_status": new_status.value,
                    "timestamp": now.isoformat(),
                    "reason": "Successful collection executed",
                })
                self._version += 1

    def record_failure(
        self,
        provider_id: str,
        error_msg: str,
        latency_ms: Optional[float] = None,
    ) -> None:
        now = datetime.now(timezone.utc)
        with self._lock:
            info = self._health_store.get(provider_id)
            if not info:
                return

            old_status = info.status
            info.last_failed_collection = now
            info.consecutive_failures += 1
            if latency_ms is not None:
                info.response_latency_ms = round(latency_ms, 2)
            info.error_message = error_msg
            info.availability_pct = max(0.0, info.availability_pct - 5.0)

            if info.consecutive_failures >= 5:
                info.status = ProviderHealthStatus.UNAVAILABLE

            new_status = info.status
            info.updated_at = now

            if old_status != new_status:
                self._recent_transitions.append({
                    "provider_id": provider_id,
                    "previous_status": old_status.value,
                    "current_status": new_status.value,
                    "timestamp": now.isoformat(),
                    "reason": f"Failure threshold reached: {error_msg}",
                })
                self._version += 1

    def record_parsing_failure(self, provider_id: str, error_msg: str) -> None:
        now = datetime.now(timezone.utc)
        with self._lock:
            info = self._health_store.get(provider_id)
            if info:
                info.parsing_failures_count += 1
                info.error_message = f"Parsing error: {error_msg}"
                info.updated_at = now

    def record_invalid_observation(self, provider_id: str, reason: str) -> None:
        now = datetime.now(timezone.utc)
        with self._lock:
            info = self._health_store.get(provider_id)
            if info:
                info.invalid_observations_count += 1
                info.updated_at = now

    def get_health(self, provider_id: str) -> Optional[ProviderHealthInfo]:
        with self._lock:
            info = self._health_store.get(provider_id)
            if not info:
                return None
            # Refresh freshness status on read (preserving UNAVAILABLE and transitional RECOVERING)
            if info.is_active and info.status not in (ProviderHealthStatus.UNAVAILABLE, ProviderHealthStatus.RECOVERING):
                info.status = self._evaluate_freshness(info)
            return info.model_copy()

    def get_all_health(self) -> Dict[str, ProviderHealthInfo]:
        with self._lock:
            res = {}
            for pid, info in self._health_store.items():
                if info.is_active and info.status not in (ProviderHealthStatus.UNAVAILABLE, ProviderHealthStatus.RECOVERING):
                    info.status = self._evaluate_freshness(info)
                res[pid] = info.model_copy()
            return res

    @staticmethod
    def _evaluate_freshness(info: ProviderHealthInfo, current_time: Optional[datetime] = None) -> ProviderHealthStatus:
        now = current_time or datetime.now(timezone.utc)

        # If no collection has occurred yet, retain existing/initial status
        if info.last_successful_collection is None and info.last_source_publication is None:
            return info.status

        # Requirement: "Collection time must never be represented as publication time."
        # Requirement: "Missing source timestamps must remain explicit."
        # Requirement: "Never report LIVE solely because a fetch just succeeded."
        if not info.has_source_timestamp or info.last_source_publication is None:
            # If source publication timestamp is missing, it can NEVER be reported as LIVE.
            # Operational freshness is evaluated against last_successful_collection (FRESH/DELAYED/STALE)
            if info.last_successful_collection is None:
                return ProviderHealthStatus.STALE

            ref_dt = info.last_successful_collection
            if ref_dt.tzinfo is None:
                ref_dt = ref_dt.replace(tzinfo=timezone.utc)
            age_hours = (now - ref_dt).total_seconds() / 3600.0

            if age_hours <= 16.0:
                return ProviderHealthStatus.FRESH
            elif age_hours <= 36.0:
                return ProviderHealthStatus.DELAYED
            else:
                return ProviderHealthStatus.STALE

        ref_dt = info.last_source_publication
        if ref_dt.tzinfo is None:
            ref_dt = ref_dt.replace(tzinfo=timezone.utc)
        age_hours = (now - ref_dt).total_seconds() / 3600.0

        if age_hours <= 0.05:  # ~3 minutes (live feed tick with verified publication timestamp)
            return ProviderHealthStatus.LIVE
        elif age_hours <= 16.0:
            return ProviderHealthStatus.FRESH
        elif age_hours <= 36.0:
            return ProviderHealthStatus.DELAYED
        else:
            return ProviderHealthStatus.STALE


# Global singleton instance
health_tracker = ProviderHealthTracker()
