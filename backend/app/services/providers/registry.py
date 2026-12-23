from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.orm import Session
    from app.services.providers.ingestion import IngestionResult

from app.services.providers.base import (
    NormalizedObservation,
    ProviderAdapter,
    ProviderHealthInfo,
    ProviderHealthStatus,
    RawPayload,
)
from app.services.providers.comparison import RateComparisonEngine
from app.services.providers.grt.adapter import GRTAdapter
from app.services.providers.kjpl.adapter import KJPLAdapter
from app.services.providers.schemas import (
    MultiProviderComparisonResponse,
    ProviderRateItem,
    ProviderSummary,
)

logger = logging.getLogger(__name__)


class ProviderRegistry:
    """
    Central provider registry managing multi-vendor precious metal integrations.
    Provides uniform access to provider metadata, live rates, health telemetry, and comparisons.
    """

    _instance: Optional[ProviderRegistry] = None

    def __init__(self) -> None:
        self._providers: Dict[str, ProviderAdapter] = {}
        self._initialize_default_providers()

    @classmethod
    def get_instance(cls) -> ProviderRegistry:
        if cls._instance is None:
            cls._instance = ProviderRegistry()
        return cls._instance

    def _initialize_default_providers(self) -> None:
        # Register core providers
        self.register_adapter(KJPLAdapter())
        self.register_adapter(GRTAdapter())

    def register_adapter(self, adapter: ProviderAdapter) -> None:
        self._providers[adapter.provider_id.lower()] = adapter
        logger.info(f"Registered bullion provider: {adapter.display_name} ({adapter.provider_id})")

    def get_adapter(self, provider_id: str) -> Optional[ProviderAdapter]:
        return self._providers.get(provider_id.lower().strip())

    def list_adapters(self) -> List[ProviderAdapter]:
        return list(self._providers.values())

    def get_provider_summaries(self) -> List[ProviderSummary]:
        summaries = []
        for adapter in self._providers.values():
            health = adapter.get_health()

            # Determine cities and products
            if adapter.provider_id.lower() == "grt":
                cities = ["CHENNAI"]  # GRT publishes one rate with no city
                prod_count = 7 if adapter.is_available else 0
            elif adapter.is_available:
                cities = ["CHENNAI", "BENGALURU", "MUMBAI", "COIMBATORE", "HYDERABAD", "ALL_INDIA"]
                prod_count = 7
            else:
                cities = ["CHENNAI"]
                prod_count = 0

            summaries.append(
                ProviderSummary(
                    provider_id=adapter.provider_id,
                    display_name=adapter.display_name,
                    provider_type=adapter.provider_type,
                    website_url=adapter.website_url,
                    is_active=adapter.is_available,
                    is_available=adapter.is_available,
                    status=health.status,
                    supported_products_count=prod_count,
                    supported_cities=cities,
                    last_source_publication=health.last_source_publication,
                    last_successful_collection=health.last_successful_collection,
                    health=health,
                )
            )
        return summaries

    def get_all_normalized_rates(
        self,
        provider_id: Optional[str] = None,
        city: Optional[str] = None,
        metal: Optional[str] = None,
    ) -> List[NormalizedObservation]:
        all_obs: List[NormalizedObservation] = []

        target_adapters = (
            [self.get_adapter(provider_id)]
            if provider_id and self.get_adapter(provider_id)
            else list(self._providers.values())
        )

        for adapter in target_adapters:
            if not adapter or not adapter.is_available:
                continue
            obs_list = adapter.get_latest_observations()
            all_obs.extend(obs_list)

        # Apply filtering
        filtered = all_obs
        if city:
            c_norm = city.strip().upper()
            filtered = [o for o in filtered if o.city_code.upper() == c_norm or o.city_scope.upper() == c_norm]

        if metal:
            m_norm = metal.strip().upper()
            filtered = [o for o in filtered if o.metal.value == m_norm]

        return filtered

    def get_multi_provider_comparison(
        self,
        city: Optional[str] = None,
        metal: Optional[str] = None,
    ) -> MultiProviderComparisonResponse:
        observations = self.get_all_normalized_rates(city=city, metal=metal)

        active_pids = [a.provider_id for a in self._providers.values() if a.is_available]
        avail_pids = [a.provider_id for a in self._providers.values() if a.is_available]
        unavail_pids = [a.provider_id for a in self._providers.values() if not a.is_available]

        return RateComparisonEngine.compare_observations(
            observations=observations,
            active_providers=active_pids,
            available_providers=avail_pids,
            unavailable_providers=unavail_pids,
        )

    def get_all_health(self) -> Dict[str, ProviderHealthInfo]:
        return {pid: adapter.get_health() for pid, adapter in self._providers.items()}

    def ingest(
        self,
        provider_id: str,
        db: Session,
        raw: Optional[RawPayload] = None,
    ) -> IngestionResult:
        adapter = self.get_adapter(provider_id)
        if not adapter:
            raise ValueError(f"Provider '{provider_id}' is not registered")
        from app.services.providers.ingestion import ProviderIngestionService
        return ProviderIngestionService.ingest_provider(adapter, db, raw=raw)

    def ingest_all(self, db: Session) -> Dict[str, IngestionResult]:
        from app.services.providers.ingestion import ProviderIngestionService
        return ProviderIngestionService.ingest_all_active_providers(db)


# Module-level convenience singleton
registry = ProviderRegistry.get_instance()
