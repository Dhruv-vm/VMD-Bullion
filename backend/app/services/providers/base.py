from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field


class MetalType(str, Enum):
    GOLD = "GOLD"
    SILVER = "SILVER"
    PLATINUM = "PLATINUM"
    PALLADIUM = "PALLADIUM"
    FX = "FX"


class PurityClass(str, Enum):
    P24K_9999 = "24K_9999"
    P24K_9990 = "24K_9990"
    P24K_9950 = "24K_9950"
    P22K_9160 = "22K_9160"
    P18K_7500 = "18K_7500"
    P14K_5850 = "14K_5850"
    P9K_3750 = "9K_3750"
    PLATINUM_9500 = "PLATINUM_9500"
    SILVER_9990 = "SILVER_9990"
    UNKNOWN = "UNKNOWN"


class UnitBasis(str, Enum):
    G1 = "1g"
    G10 = "10g"
    G100 = "100g"
    KG1 = "1kg"
    OZ_TROY = "1oz_troy"
    USD = "USD"


class RateTypeClass(str, Enum):
    RETAIL_CASH = "RETAIL_CASH"
    WHOLESALE_BAR = "WHOLESALE_BAR"
    ASSOCIATION_BENCHMARK = "ASSOCIATION_BENCHMARK"
    EXCHANGE_SPOT = "EXCHANGE_SPOT"
    EXCHANGE_FUTURE = "EXCHANGE_FUTURE"
    LBMA_FIX = "LBMA_FIX"
    UNKNOWN = "UNKNOWN"


class GstStatus(str, Enum):
    EXCLUSIVE = "EXCLUSIVE"
    INCLUSIVE = "INCLUSIVE"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    UNKNOWN = "UNKNOWN"


class ProviderHealthStatus(str, Enum):
    LIVE = "LIVE"
    FRESH = "FRESH"
    DELAYED = "DELAYED"
    STALE = "STALE"
    RECOVERING = "RECOVERING"
    UNAVAILABLE = "UNAVAILABLE"


class ValidationState(str, Enum):
    VALID = "VALID"
    SUSPECT = "SUSPECT"
    QUARANTINED = "QUARANTINED"
    INVALIDATED = "INVALIDATED"


class RawPayload(BaseModel):
    provider_id: str
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    content: str
    content_type: str = "text/html"
    http_status: int = 200
    headers: Dict[str, str] = Field(default_factory=dict)
    endpoint_url: str = ""


class ParsedObservation(BaseModel):
    provider_id: str
    source_product_id: str
    raw_product_name: str
    metal: MetalType
    purity_raw: str
    quoted_price: Decimal
    quoted_buy_price: Optional[Decimal] = None
    quoted_currency: str = "INR"
    quoted_unit: str = "1g"
    raw_published_time: Optional[str] = None
    source_timestamp_precision: str = "FULL"  # FULL, CLOCK_ONLY, DATE_ONLY
    raw_metadata: Dict[str, Any] = Field(default_factory=dict)
    city_code: str = "CHENNAI"


class ValidationResult(BaseModel):
    is_valid: bool
    status: ValidationState = ValidationState.VALID
    quarantine_reason: Optional[str] = None


class NormalizedObservation(BaseModel):
    provider_id: str
    provider_name: str
    external_product_id: str
    canonical_product_id: str
    city_code: str
    metal: MetalType
    purity_class: PurityClass
    purity_numeric: Decimal = Field(..., description="Millesimal fineness, e.g. 0.9160 or 0.9990")
    unit_basis: UnitBasis = UnitBasis.G1
    rate_type_class: RateTypeClass
    gst_status: GstStatus
    currency: str = "INR"
    city_scope: str
    price_per_gram: Decimal
    buy_price_per_gram: Optional[Decimal] = None
    original_price: Decimal
    original_unit: str
    source_published_at: Optional[datetime] = None
    observed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    validation_status: ValidationState = ValidationState.VALID
    quarantine_reason: Optional[str] = None
    raw_source_reference: Optional[str] = None
    comparability_hash: str = Field(..., description="Deterministic SHA-256 of the 7 comparability axes")
    is_derived: bool = Field(default=False, description="True if mathematically calculated from another base rate")
    derivation_basis: Optional[str] = Field(default=None, description="Explanation of derivation formula, e.g. '24 KT * 18/24'")
    has_source_timestamp: bool = Field(default=True, description="False if provider feed lacks an explicit publication timestamp")
    is_timestamp_inferred: bool = Field(default=False, description="True if publication timestamp was inferred from collection time")

    @classmethod
    def compute_comparability_hash(
        cls,
        metal: str | MetalType,
        purity_class: str | PurityClass,
        unit_basis: str | UnitBasis,
        rate_type_class: str | RateTypeClass,
        gst_status: str | GstStatus,
        currency: str,
        city_scope: str,
    ) -> str:
        metal_str = metal.value if isinstance(metal, MetalType) else str(metal).upper()
        purity_str = purity_class.value if isinstance(purity_class, PurityClass) else str(purity_class).upper()
        unit_str = unit_basis.value if isinstance(unit_basis, UnitBasis) else str(unit_basis)
        rate_str = rate_type_class.value if isinstance(rate_type_class, RateTypeClass) else str(rate_type_class).upper()
        gst_str = gst_status.value if isinstance(gst_status, GstStatus) else str(gst_status).upper()
        curr_str = currency.upper().strip()
        city_str = city_scope.upper().strip()

        raw_key = f"{metal_str}|{purity_str}|{unit_str}|{rate_str}|{gst_str}|{curr_str}|{city_str}"
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    @classmethod
    def compute_product_intrinsic_hash(
        cls,
        metal: str | MetalType,
        purity_class: str | PurityClass,
        unit_basis: str | UnitBasis,
        rate_type_class: str | RateTypeClass,
        gst_status: str | GstStatus,
        currency: str,
    ) -> str:
        """6-axis intrinsic product key allowing cross-city geographic spread comparison."""
        metal_str = metal.value if isinstance(metal, MetalType) else str(metal).upper()
        purity_str = purity_class.value if isinstance(purity_class, PurityClass) else str(purity_class).upper()
        unit_str = unit_basis.value if isinstance(unit_basis, UnitBasis) else str(unit_basis)
        rate_str = rate_type_class.value if isinstance(rate_type_class, RateTypeClass) else str(rate_type_class).upper()
        gst_str = gst_status.value if isinstance(gst_status, GstStatus) else str(gst_status).upper()
        curr_str = currency.upper().strip()

        raw_key = f"{metal_str}|{purity_str}|{unit_str}|{rate_str}|{gst_str}|{curr_str}"
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


class ProviderHealthInfo(BaseModel):
    provider_id: str
    display_name: str
    is_active: bool
    status: ProviderHealthStatus
    last_successful_collection: Optional[datetime] = None
    last_failed_collection: Optional[datetime] = None
    last_source_publication: Optional[datetime] = None
    has_source_timestamp: bool = True
    is_timestamp_inferred: bool = False
    response_latency_ms: Optional[float] = None
    consecutive_failures: int = 0
    parsing_failures_count: int = 0
    invalid_observations_count: int = 0
    availability_pct: float = 100.0
    error_message: Optional[str] = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProviderAdapter(ABC):
    """
    Common provider lifecycle interface for precious metal and bullion data sources.
    Every provider must implement fetch_raw, parse, validate, normalize, and health reporting.
    """

    provider_id: str
    display_name: str
    provider_type: str = "RETAILER"  # RETAILER, ASSOCIATION, EXCHANGE, WHOLESALER
    website_url: str = ""
    is_available: bool = True
    # False: only the latest rate is stored, not every change
    keeps_history: bool = True

    @abstractmethod
    def fetch_raw(self) -> RawPayload:
        """Fetch raw payload from provider endpoint or cached source."""
        ...

    @abstractmethod
    def parse(self, raw: RawPayload) -> List[ParsedObservation]:
        """Extract structured domain observations from raw content."""
        ...

    @abstractmethod
    def validate(self, parsed: List[ParsedObservation]) -> List[Tuple[ParsedObservation, ValidationResult]]:
        """Perform mathematical, sanity, and numeric bounds validation."""
        ...

    @abstractmethod
    def normalize(self, valid: List[Tuple[ParsedObservation, ValidationResult]]) -> List[NormalizedObservation]:
        """Convert into canonical units, purities, and standard 7-axis comparability structure."""
        ...

    @abstractmethod
    def get_health(self) -> ProviderHealthInfo:
        """Report current health, latency, freshness, and failure metrics."""
        ...

    @abstractmethod
    def get_latest_observations(self) -> List[NormalizedObservation]:
        """Return the current set of validated normalized observations."""
        ...
