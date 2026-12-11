from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from app.services.providers.base import (
    NormalizedObservation,
    ParsedObservation,
    ProviderAdapter,
    ProviderHealthInfo,
    ProviderHealthStatus,
    RawPayload,
    ValidationResult,
)
from app.services.providers.health import health_tracker


class GRTAdapter(ProviderAdapter):
    """
    GRT Jewellers provider implementation (Planned / Pending Authorization).

    Integration Audit Findings (ADR-002, Milestone P0.6-P0.8, and Technical Investigation):
    - Website: https://www.grtjewels.com/ (canonical e-commerce domain; grtjewellers.com 301-redirects here).
    - Platform: Next.js App Router with React Server Components (RSC) behind Cloudflare WAF/CDN.
    - Delivery Mechanism: Server-rendered into initial HTML and RSC flight payload (settingsData.gold_rate).
      No public client-side REST or GraphQL rate endpoint exists.
    - Legal Terms: Automated data extraction, scraping, and robotic access are explicitly prohibited
      under GRT Terms and Conditions Section (e).
    - Published Commodities (Web Board): 7 commodities:
      1. Gold 24 KT / 1g (Retail cash rate)
      2. Gold 22 KT / 1g (Primary benchmark, matching Chennai MJDTA 22K daily benchmark)
      3. Gold 18 KT / 1g (Derived: round(24KT * 18/24))
      4. Gold 14 KT / 1g (Derived: round(24KT * 14/24))
      5. Gold 9 KT / 1g (Derived: round(24KT * 9/24))
      6. Platinum / 1g (Unspecified purity, retail indicative)
      7. Silver / 1g (Unspecified purity, retail indicative)
    - Supported Scope: Single-city Chennai regional retail benchmark (no multi-city quotes published on web).
    - Source Timestamps: Absent from web payload. Only HTTP Date response header is available.
    - Status: UNAVAILABLE. Zero automated scraping or fabricated prices permitted.
      Activation requires signed commercial enterprise data agreement and authorized API credentials.
    """

    provider_id: str = "grt"
    display_name: str = "GRT Jewellers"
    provider_type: str = "RETAILER"
    website_url: str = "https://www.grtjewels.com"
    is_available: bool = False

    def __init__(self) -> None:
        health_tracker.register_provider(
            provider_id=self.provider_id,
            display_name=self.display_name,
            is_active=False,
            is_available=False,
            initial_status=ProviderHealthStatus.UNAVAILABLE,
            error_message="Official GRT market feed integration pending data agreement and API credentials",
            has_source_timestamp=False,
        )

    def fetch_raw(self) -> RawPayload:
        """
        Returns structured unavailable payload documenting onboarding prerequisites.
        """
        return RawPayload(
            provider_id=self.provider_id,
            fetched_at=datetime.now(timezone.utc),
            content="",
            content_type="application/json",
            http_status=503,
            endpoint_url=self.website_url,
        )

    def parse(self, raw: RawPayload) -> List[ParsedObservation]:
        return []

    def validate(self, parsed: List[ParsedObservation]) -> List[Tuple[ParsedObservation, ValidationResult]]:
        return []

    def normalize(self, valid: List[Tuple[ParsedObservation, ValidationResult]]) -> List[NormalizedObservation]:
        return []

    def get_latest_observations(self) -> List[NormalizedObservation]:
        """
        Returns empty list. Non-operational provider strictly prohibits fabricated prices.
        """
        return []

    def get_health(self) -> ProviderHealthInfo:
        info = health_tracker.get_health(self.provider_id)
        if not info:
            info = ProviderHealthInfo(
                provider_id=self.provider_id,
                display_name=self.display_name,
                is_active=False,
                status=ProviderHealthStatus.UNAVAILABLE,
                availability_pct=0.0,
                error_message="Official GRT market feed integration pending data agreement and API credentials",
            )
        return info
