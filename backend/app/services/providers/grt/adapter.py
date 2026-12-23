from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.bullion import BullionLatestRate, BullionProduct
from app.services.providers.base import (
    MetalType,
    NormalizedObservation,
    ParsedObservation,
    ProviderAdapter,
    ProviderHealthInfo,
    ProviderHealthStatus,
    RawPayload,
    ValidationResult,
    ValidationState,
)
from app.services.providers.health import health_tracker
from app.services.providers.normalizer import GRT_PRODUCT_SOURCE_LABELS, map_grt_product_to_axes

logger = logging.getLogger(__name__)

_PENDING_MESSAGE = "Official GRT market feed integration pending data agreement and API credentials"
_USER_AGENT = "VMDBullion/1.0 (gold rate reader)"

# GRT has its own product ids, so its retail rates never replace the MJDTA or KJPL rates used for valuation.
_PRODUCT_NAMES: Dict[str, str] = {
    "GRT_GOLD_24K": "GRT Gold 24K",
    "GRT_GOLD_22K": "GRT Gold 22K",
    "GRT_GOLD_18K": "GRT Gold 18K",
    "GRT_GOLD_14K": "GRT Gold 14K",
    "GRT_GOLD_9K": "GRT Gold 9K",
    "GRT_PLATINUM": "GRT Platinum",
    "GRT_SILVER": "GRT Silver",
}
_PRODUCT_BY_LABEL = {label: product_id for product_id, label in GRT_PRODUCT_SOURCE_LABELS.items()}

# Rupees per gram
_BOUNDS: Dict[str, Tuple[Decimal, Decimal]] = {
    "GRT_GOLD_24K": (Decimal("5000"), Decimal("50000")),
    "GRT_GOLD_22K": (Decimal("5000"), Decimal("50000")),
    "GRT_GOLD_18K": (Decimal("3500"), Decimal("40000")),
    "GRT_GOLD_14K": (Decimal("2500"), Decimal("30000")),
    "GRT_GOLD_9K": (Decimal("1500"), Decimal("20000")),
    "GRT_PLATINUM": (Decimal("1000"), Decimal("30000")),
    "GRT_SILVER": (Decimal("50"), Decimal("1500")),
}


class GRTRateError(RuntimeError):
    """GRT's rates could not be read. The stored rates stay as they were."""


def is_grt_enabled() -> bool:
    return os.environ.get("GRT_ENABLED", "false").strip().lower() in ("true", "1", "yes")


def extract_gold_rate(html: str) -> List[Dict[str, Any]]:
    """
    Read settingsData.gold_rate from GRT's page. It sits in a Next.js script as JSON inside a
    JavaScript string, so its quotes arrive escaped.
    """
    text = html.replace('\\"', '"')
    key = '"gold_rate":'
    start = text.find(key)
    if start < 0:
        raise GRTRateError("GRT's page no longer contains its rate list. The page layout has probably changed.")
    try:
        rates, _ = json.JSONDecoder().raw_decode(text[start + len(key):].lstrip())
    except ValueError as exc:
        raise GRTRateError("GRT's rate list could not be read. The page layout has probably changed.") from exc
    if not isinstance(rates, list) or not rates:
        raise GRTRateError("GRT's rate list is empty.")
    return rates


def seed_grt_products(session: Session) -> None:
    """Add GRT's products to the catalogue if they are missing."""
    existing = set(
        session.execute(
            select(BullionProduct.product_id).where(BullionProduct.product_id.in_(_PRODUCT_NAMES))
        ).scalars()
    )
    for product_id, name in _PRODUCT_NAMES.items():
        if product_id in existing:
            continue
        commodity, purity_label = GRT_PRODUCT_SOURCE_LABELS[product_id]
        metal, _, purity, _, rate_type, *_ = map_grt_product_to_axes(commodity, purity_label)
        session.add(BullionProduct(
            product_id=product_id,
            product_name=name,
            metal=metal.value,
            purity=purity,
            weight=Decimal("1.0000"),
            unit="1g",
            rate_type=rate_type.value,
            source_product_id=product_id,
            is_active=True,
        ))
    session.commit()


class GRTAdapter(ProviderAdapter):
    """
    GRT Jewellers' published retail rates, off unless GRT_ENABLED=true.

    GRT's website terms, section (e), prohibit automated collection without its permission. The project owner
    said on 2026-12-22 that he had asked GRT. Keep GRT's written reply with the project, and set
    GRT_ENABLED=false if the permission is withdrawn.

    How it reads: one request for the home page per run, with an honest User-Agent and no retries. If GRT
    refuses or challenges the request, the run fails and nothing tries to get around that.

    What GRT publishes (docs/architecture/GRT_RATE_SOURCE_INVESTIGATION_CLAUDE.md): seven rates in whole rupees
    per gram, before GST. No city and no publication time, so ages are measured from when we last checked.
    """

    provider_id: str = "grt"
    keeps_history: bool = False
    display_name: str = "GRT Jewellers"
    provider_type: str = "RETAILER"
    website_url: str = "https://www.grtjewels.com"
    is_available: bool = False

    def __init__(self) -> None:
        self.is_available = is_grt_enabled()
        health_tracker.register_provider(
            provider_id=self.provider_id,
            display_name=self.display_name,
            is_active=self.is_available,
            is_available=self.is_available,
            initial_status=ProviderHealthStatus.FRESH if self.is_available else ProviderHealthStatus.UNAVAILABLE,
            error_message=None if self.is_available else _PENDING_MESSAGE,
            has_source_timestamp=False,
        )

    def fetch_raw(self) -> RawPayload:
        url = f"{self.website_url}/"
        if not self.is_available:
            return RawPayload(
                provider_id=self.provider_id,
                content="",
                content_type="application/json",
                http_status=503,
                endpoint_url=self.website_url,
            )
        try:
            response = requests.get(
                url, headers={"User-Agent": _USER_AGENT, "Accept": "text/html"}, timeout=30
            )
        except requests.RequestException as exc:
            raise GRTRateError(f"GRT's website could not be reached: {exc.__class__.__name__}") from exc
        if response.status_code != 200 or response.headers.get("cf-mitigated"):
            raise GRTRateError(
                f"GRT's website refused the request (HTTP {response.status_code}). Ask GRT to allow it or for a data feed."
            )
        response.encoding = "utf-8"
        return RawPayload(
            provider_id=self.provider_id,
            content=response.text,
            content_type=response.headers.get("content-type", "text/html"),
            http_status=response.status_code,
            endpoint_url=url,
        )

    def parse(self, raw: RawPayload) -> List[ParsedObservation]:
        if not self.is_available or not raw.content:
            return []
        parsed: Dict[str, ParsedObservation] = {}
        for row in extract_gold_rate(raw.content):
            commodity = str(row.get("type") or "").strip().upper()
            purity = str(row["purity"]).strip().upper() if row.get("purity") else None
            product_id = _PRODUCT_BY_LABEL.get((commodity, purity))
            amount = row.get("amount")
            if product_id is None:
                logger.warning("GRT published a product this app does not know: %s %s", commodity, purity)
                continue
            if isinstance(amount, bool) or not isinstance(amount, (int, float)):
                continue
            if row.get("weight") != 1 or str(row.get("unit")).upper() != "G":
                raise GRTRateError(f"GRT changed the unit for {commodity} {purity or ''}. Rates are expected per gram.")
            parsed[product_id] = ParsedObservation(
                provider_id=self.provider_id,
                source_product_id=product_id,
                raw_product_name=f"{commodity} {purity or ''}".strip(),
                metal=MetalType(commodity),
                purity_raw=purity or "",
                quoted_price=Decimal(str(amount)),
                quoted_unit="1g",
                raw_metadata={"fetched_at": raw.fetched_at, "source_url": raw.endpoint_url},
                city_code="CHENNAI",
            )
        if "GRT_GOLD_22K" not in parsed:
            raise GRTRateError("GRT's 22K gold rate is missing from its rate list.")
        return list(parsed.values())

    def validate(self, parsed: List[ParsedObservation]) -> List[Tuple[ParsedObservation, ValidationResult]]:
        results = []
        for item in parsed:
            low, high = _BOUNDS[item.source_product_id]
            ok = low <= item.quoted_price <= high
            results.append((item, ValidationResult(
                is_valid=ok,
                status=ValidationState.VALID if ok else ValidationState.QUARANTINED,
                quarantine_reason=None if ok else f"₹{item.quoted_price}/g is outside [{low}, {high}]",
            )))
        return results

    def normalize(self, valid: List[Tuple[ParsedObservation, ValidationResult]]) -> List[NormalizedObservation]:
        return [
            self._build(
                product_id=item.source_product_id,
                price=item.quoted_price,
                observed_at=item.raw_metadata["fetched_at"],
                source_url=item.raw_metadata["source_url"],
                validation=result,
            )
            for item, result in valid
        ]

    def _build(
        self,
        product_id: str,
        price: Decimal,
        observed_at: datetime,
        source_url: str,
        validation: Optional[ValidationResult] = None,
    ) -> NormalizedObservation:
        commodity, purity_label = GRT_PRODUCT_SOURCE_LABELS[product_id]
        metal, purity_class, purity, unit, rate_type, gst, city, is_derived, basis = map_grt_product_to_axes(
            commodity, purity_label
        )
        return NormalizedObservation(
            provider_id=self.provider_id,
            provider_name=self.display_name,
            external_product_id=product_id,
            canonical_product_id=product_id,
            city_code="CHENNAI",
            metal=metal,
            purity_class=purity_class,
            purity_numeric=purity,
            unit_basis=unit,
            rate_type_class=rate_type,
            gst_status=gst,
            city_scope=city,
            price_per_gram=price,
            original_price=price,
            original_unit="1g",
            source_published_at=None,
            observed_at=observed_at,
            validation_status=validation.status if validation else ValidationState.VALID,
            quarantine_reason=validation.quarantine_reason if validation else None,
            raw_source_reference=source_url,
            comparability_hash=NormalizedObservation.compute_comparability_hash(
                metal, purity_class, unit, rate_type, gst, "INR", city
            ),
            is_derived=is_derived,
            derivation_basis=basis,
            has_source_timestamp=False,
            is_timestamp_inferred=False,
        )

    def get_latest_observations(self) -> List[NormalizedObservation]:
        """The last rates read from GRT, from the database. Never contacts GRT."""
        if not self.is_available:
            return []
        from app.db.session import SessionLocal

        db = SessionLocal()
        try:
            rows = db.execute(
                select(BullionLatestRate).where(
                    BullionLatestRate.provider_id == self.provider_id,
                    BullionLatestRate.validation_status == "VALID",
                    BullionLatestRate.product_id.in_(_PRODUCT_NAMES),
                )
            ).scalars().all()
            results = []
            for row in rows:
                # An unchanged price only moves last_verified_at, so that is when the rate was last seen
                checked_at = row.last_verified_at
                if checked_at.tzinfo is None:
                    checked_at = checked_at.replace(tzinfo=timezone.utc)
                results.append(self._build(row.product_id, Decimal(str(row.latest_price)), checked_at, row.source_url))
            if results:
                health_tracker.record_success(
                    provider_id=self.provider_id,
                    records_collected=len(results),
                    collected_at=max(o.observed_at for o in results),
                )
            return results
        except Exception as exc:
            health_tracker.record_failure(self.provider_id, str(exc))
            return []
        finally:
            db.close()

    def get_health(self) -> ProviderHealthInfo:
        info = health_tracker.get_health(self.provider_id)
        if not info:
            info = ProviderHealthInfo(
                provider_id=self.provider_id,
                display_name=self.display_name,
                is_active=self.is_available,
                status=ProviderHealthStatus.UNAVAILABLE,
                availability_pct=0.0,
                error_message=_PENDING_MESSAGE,
            )
        return info
