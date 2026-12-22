from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.services.providers.base import (
    GstStatus,
    MetalType,
    NormalizedObservation,
    ProviderHealthInfo,
    ProviderHealthStatus,
    PurityClass,
    RateTypeClass,
    UnitBasis,
    ValidationState,
)


class ProviderSummary(BaseModel):
    provider_id: str
    display_name: str
    provider_type: str
    website_url: str
    is_active: bool
    is_available: bool
    status: ProviderHealthStatus
    supported_products_count: int
    supported_cities: List[str]
    last_source_publication: Optional[datetime] = None
    last_successful_collection: Optional[datetime] = None
    health: ProviderHealthInfo


class ProviderRateItem(BaseModel):
    provider_id: str
    provider_name: str
    canonical_product_id: str
    external_product_id: str
    city_code: str
    metal: MetalType
    purity_class: PurityClass
    purity_numeric: float
    rate_type_class: RateTypeClass
    gst_status: GstStatus
    currency: str
    unit_basis: str
    price_per_gram: float
    buy_price_per_gram: Optional[float] = None
    original_price: float
    original_unit: str
    source_published_at: Optional[str] = None
    observed_at: str
    freshness_status: str
    age_display: Optional[str] = None
    validation_status: str
    comparability_hash: str
    is_derived: bool = False
    derivation_basis: Optional[str] = None
    has_source_timestamp: bool = True
    is_timestamp_inferred: bool = False


class DirectProviderComparison(BaseModel):
    """
    Direct side-by-side comparison between providers for identical assets (7-axis match).
    Never compares 22K to 24K or retail cash to wholesale bars.
    """
    comparability_hash: str
    metal: MetalType
    purity_class: PurityClass
    rate_type_class: RateTypeClass
    gst_status: GstStatus
    currency: str
    city_scope: str
    unit_basis: str

    provider_count: int
    lowest_rate: float
    highest_rate: float
    provider_spread_inr: float
    provider_spread_pct: float
    lowest_rate_provider: str
    highest_rate_provider: str

    quotes: List[ProviderRateItem]
    compared_at: str
    is_derived: bool = False


class GeographicSpread(BaseModel):
    """
    Inter-city price differential across 6 identical intrinsic product axes.
    Explicitly flags municipal transport, logistics, and local association differentials.
    """
    product_intrinsic_hash: str
    metal: MetalType
    purity_class: PurityClass
    rate_type_class: RateTypeClass
    gst_status: GstStatus
    currency: str
    unit_basis: str
    provider_id: str
    provider_name: str

    base_city: str
    target_city: str
    base_price_per_gram: float
    target_price_per_gram: float
    spread_inr_per_gram: float
    spread_pct: float
    direction: str  # PREMIUM, DISCOUNT, PARITY
    compared_at: str


class MultiProviderComparisonResponse(BaseModel):
    total_comparable_groups: int
    direct_comparisons: List[DirectProviderComparison]
    geographic_spreads: List[GeographicSpread]
    active_providers_count: int
    available_providers: List[str]
    unavailable_providers: List[str]
    discrepancy_warnings: List[str] = Field(default_factory=list)
    timestamp: str


class ProviderHistoryItem(BaseModel):
    id: int
    provider_id: str
    provider_name: str
    canonical_product_id: str
    city_code: str
    metal: str
    purity: float
    purity_class: Optional[str] = None
    rate_type: str
    rate_type_class: Optional[str] = None
    price_per_gram: float
    buy_price_per_gram: Optional[float] = None
    currency: str
    unit: str
    source_published_at: Optional[str] = None
    observed_at: str
    validation_status: str
    quarantine_reason: Optional[str] = None
    comparability_hash: Optional[str] = None


class ProviderHistoryResponse(BaseModel):
    items: List[ProviderHistoryItem]
    total_count: int
    limit: int
    offset: int
    filtered_provider: Optional[str] = None
    filtered_city: Optional[str] = None
    filtered_product: Optional[str] = None
