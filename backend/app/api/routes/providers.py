from __future__ import annotations

from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException

from app.services.providers.registry import registry
from app.services.providers.schemas import ProviderSummary, ProviderHealthInfo
from app.services.providers.discrepancy import discrepancy_engine, DiscrepancySummaryResponse
from app.services.providers.health import health_tracker

router = APIRouter(prefix="/api/providers", tags=["Bullion Providers"])


@router.get("", response_model=List[ProviderSummary])
def get_all_providers() -> List[ProviderSummary]:
    """
    List all configured precious metal and bullion data providers with their
    operational status, supported cities, products count, and health summaries.
    """
    return registry.get_provider_summaries()


@router.get("/health", response_model=Dict[str, ProviderHealthInfo])
def get_providers_health() -> Dict[str, ProviderHealthInfo]:
    """
    Real-time telemetry and health monitoring across all registered bullion providers.
    Includes response latencies, consecutive failures, and source publication freshness.
    """
    return registry.get_all_health()


@router.get("/discrepancies", response_model=DiscrepancySummaryResponse)
def get_provider_discrepancies() -> DiscrepancySummaryResponse:
    """
    Active and historical cross-provider quotation discrepancies evaluated under strict 7-axis equivalence.
    Excludes invalid, quarantined, or stale observations according to explicit policy.
    """
    # Run evaluation against latest observations
    obs = registry.get_all_normalized_rates()
    all_health = {pid: info.status for pid, info in health_tracker.get_all_health().items()}
    discrepancy_engine.evaluate_observations(obs, all_health)
    return discrepancy_engine.get_summary()


@router.get("/reliability", response_model=Dict[str, Any])
def get_provider_reliability() -> Dict[str, Any]:
    """
    In-depth provider reliability report including response latencies,
    consecutive failures, recovery transitions, and state transition history.
    """
    all_health = registry.get_all_health()
    transitions = health_tracker.get_recent_transitions()
    return {
        "providers": {pid: info.model_dump() for pid, info in all_health.items()},
        "recent_health_transitions": transitions,
        "circuit_breaker_threshold": 5,
        "active_providers_count": len([p for p in all_health.values() if p.is_active]),
    }


@router.get("/{provider_id}", response_model=ProviderSummary)
def get_provider_details(provider_id: str) -> ProviderSummary:
    """
    Get detailed configuration, capabilities, and telemetry for a specific bullion provider.
    """
    summaries = [s for s in registry.get_provider_summaries() if s.provider_id == provider_id.lower().strip()]
    if not summaries:
        raise HTTPException(status_code=404, detail=f"Bullion provider '{provider_id}' not found")
    return summaries[0]
