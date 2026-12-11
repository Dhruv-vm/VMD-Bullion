from __future__ import annotations

import threading
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

from app.services.providers.base import (
    MetalType,
    NormalizedObservation,
    ProviderHealthStatus,
    PurityClass,
    RateTypeClass,
    ValidationState,
)


class DiscrepancySeverity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class DiscrepancyStatus(str, Enum):
    ACTIVE = "ACTIVE"
    RESOLVED = "RESOLVED"


class DiscrepancyIncident(BaseModel):
    incident_id: str = Field(default_factory=lambda: f"INC-{uuid.uuid4().hex[:8].upper()}")
    comparability_hash: str
    metal: MetalType
    purity_class: PurityClass
    city_scope: str
    unit_basis: str
    rate_type_class: RateTypeClass

    lowest_rate: float
    highest_rate: float
    spread_inr_per_gram: float
    spread_pct: float
    lowest_provider: str
    highest_provider: str

    severity: DiscrepancySeverity = DiscrepancySeverity.INFO
    status: DiscrepancyStatus = DiscrepancyStatus.ACTIVE

    first_detected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_observed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    resolved_at: Optional[datetime] = None
    resolution_reason: Optional[str] = None
    is_derived: bool = False


class DiscrepancySummaryResponse(BaseModel):
    total_active_incidents: int
    total_resolved_incidents: int
    active_incidents: List[DiscrepancyIncident]
    recent_resolved_incidents: List[DiscrepancyIncident]
    policy_exclusions: List[str]
    timestamp: str


class ProviderDiscrepancyEngine:
    """
    Real-time multi-provider quotation discrepancy and spread anomaly detection engine.
    Strictly adheres to 7-axis equivalence. Enforces explicit policy exclusions:
    - Quarantined / Invalidated observations are rejected.
    - Stale or delayed observations (>4h retail, >16h benchmark) do not trigger active alerts.
    - Unavailable providers are completely excluded.
    Tracks incident lifecycles: appearance, persistence, and resolution.
    """

    def __init__(self, inr_threshold: float = 25.0, pct_threshold: float = 0.25) -> None:
        self.inr_threshold = Decimal(str(inr_threshold))
        self.pct_threshold = Decimal(str(pct_threshold))
        self._lock = threading.Lock()
        self._active_incidents: Dict[str, DiscrepancyIncident] = {}  # key: comparability_hash
        self._resolved_history: List[DiscrepancyIncident] = []
        self._version: int = 0

    def evaluate_observations(
        self,
        observations: List[NormalizedObservation],
        provider_health_map: Dict[str, ProviderHealthStatus],
    ) -> Tuple[List[DiscrepancyIncident], List[str]]:
        """
        Evaluate normalized observations, detect new or continuing discrepancies,
        and resolve incidents whose spread drops below thresholds or whose quotes converge.
        Returns: (active_incidents, policy_exclusion_notes)
        """
        now = datetime.now(timezone.utc)
        exclusion_notes: List[str] = []

        # 1. Filter observations according to explicit policy
        eligible_obs: List[NormalizedObservation] = []
        for obs in observations:
            # Policy 1: Exclude non-valid observations
            if obs.validation_status not in (ValidationState.VALID, ValidationState.SUSPECT):
                exclusion_notes.append(
                    f"Excluded {obs.provider_id}:{obs.canonical_product_id} (Status: {obs.validation_status.value})"
                )
                continue

            # Policy 2: Exclude unavailable providers
            prov_health = provider_health_map.get(obs.provider_id, ProviderHealthStatus.UNAVAILABLE)
            if prov_health == ProviderHealthStatus.UNAVAILABLE:
                exclusion_notes.append(
                    f"Excluded {obs.provider_id}:{obs.canonical_product_id} (Provider UNAVAILABLE)"
                )
                continue

            # Policy 3: Exclude stale or delayed feeds from triggering active discrepancy alerts
            if prov_health in (ProviderHealthStatus.STALE, ProviderHealthStatus.DELAYED):
                exclusion_notes.append(
                    f"Excluded {obs.provider_id}:{obs.canonical_product_id} from discrepancy alert (Feed {prov_health.value})"
                )
                continue

            eligible_obs.append(obs)

        # 2. Group by 7-axis comparability_hash
        groups: Dict[str, List[NormalizedObservation]] = defaultdict(list)
        for obs in eligible_obs:
            groups[obs.comparability_hash].append(obs)

        with self._lock:
            current_active_hashes = set()

            for chash, quotes in groups.items():
                # We need at least 2 distinct providers to calculate discrepancy
                unique_providers = set(q.provider_id for q in quotes)
                if len(unique_providers) < 2:
                    continue

                prices = [q.price_per_gram for q in quotes]
                min_price = min(prices)
                max_price = max(prices)
                spread_inr = max_price - min_price
                spread_pct = (spread_inr / min_price * Decimal("100")) if min_price > 0 else Decimal("0")

                lowest_prov = next(q.provider_name for q in quotes if q.price_per_gram == min_price)
                highest_prov = next(q.provider_name for q in quotes if q.price_per_gram == max_price)

                # Check if spread breaches either threshold
                is_breach = spread_inr >= self.inr_threshold or spread_pct >= self.pct_threshold

                if is_breach:
                    current_active_hashes.add(chash)
                    first = quotes[0]

                    # Determine severity
                    if spread_pct >= Decimal("1.0") or spread_inr >= Decimal("100.0"):
                        severity = DiscrepancySeverity.CRITICAL
                    elif spread_pct >= Decimal("0.5") or spread_inr >= Decimal("50.0"):
                        severity = DiscrepancySeverity.WARNING
                    else:
                        severity = DiscrepancySeverity.INFO

                    if chash in self._active_incidents:
                        # Existing active incident - update telemetry
                        inc = self._active_incidents[chash]
                        inc.lowest_rate = float(min_price)
                        inc.highest_rate = float(max_price)
                        inc.spread_inr_per_gram = float(spread_inr)
                        inc.spread_pct = round(float(spread_pct), 4)
                        inc.lowest_provider = lowest_prov
                        inc.highest_provider = highest_prov
                        inc.severity = severity
                        inc.last_observed_at = now
                    else:
                        # New incident detected!
                        inc = DiscrepancyIncident(
                            comparability_hash=chash,
                            metal=first.metal,
                            purity_class=first.purity_class,
                            city_scope=first.city_scope,
                            unit_basis=first.unit_basis.value,
                            rate_type_class=first.rate_type_class,
                            lowest_rate=float(min_price),
                            highest_rate=float(max_price),
                            spread_inr_per_gram=float(spread_inr),
                            spread_pct=round(float(spread_pct), 4),
                            lowest_provider=lowest_prov,
                            highest_provider=highest_prov,
                            severity=severity,
                            status=DiscrepancyStatus.ACTIVE,
                            first_detected_at=now,
                            last_observed_at=now,
                            is_derived=any(q.is_derived for q in quotes),
                        )
                        self._active_incidents[chash] = inc
                        self._version += 1

            # 3. Check for resolved incidents (hashes that were active but are no longer breaching)
            resolved_hashes = [h for h in self._active_incidents if h not in current_active_hashes]
            for h in resolved_hashes:
                inc = self._active_incidents.pop(h)
                inc.status = DiscrepancyStatus.RESOLVED
                inc.resolved_at = now
                inc.resolution_reason = "Spread converged within tolerance thresholds or provider quotes synchronized"
                self._resolved_history.append(inc)
                self._version += 1
                if len(self._resolved_history) > 100:
                    self._resolved_history.pop(0)

            active_list = list(self._active_incidents.values())
            return active_list, exclusion_notes

    def get_summary(self) -> DiscrepancySummaryResponse:
        with self._lock:
            active_list = [inc.model_copy() for inc in self._active_incidents.values()]
            resolved_list = [inc.model_copy() for inc in reversed(self._resolved_history[-20:])]
            return DiscrepancySummaryResponse(
                total_active_incidents=len(active_list),
                total_resolved_incidents=len(self._resolved_history),
                active_incidents=active_list,
                recent_resolved_incidents=resolved_list,
                policy_exclusions=[
                    "Quarantined/Invalid observations excluded from discrepancy calculations.",
                    "Stale feeds (>16h benchmark, >4h retail) excluded from triggering active alerts.",
                    "Unavailable providers strictly excluded from comparison.",
                ],
                timestamp=datetime.now(timezone.utc).isoformat(),
            )

    def get_version(self) -> int:
        with self._lock:
            return self._version


# Global singleton instance
discrepancy_engine = ProviderDiscrepancyEngine(inr_threshold=25.0, pct_threshold=0.25)
