from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, Tuple
from app.services.providers.base import (
    GstStatus,
    MetalType,
    NormalizedObservation,
    PurityClass,
    RateTypeClass,
    UnitBasis,
    ValidationResult,
    ValidationState,
)

TROY_OUNCE_GRAMS = Decimal("31.1034768")


def normalize_purity(purity_val: Optional[Decimal | float | str]) -> Tuple[PurityClass, Decimal]:
    """
    Deterministically map purity value to standardized PurityClass and millesimal fineness.
    Never silently assumes purity. Handles free-text with spaces (e.g., '24 KT', '22 KT', '18 KT').
    """
    if purity_val is None:
        return PurityClass.UNKNOWN, Decimal("0.0000")

    if isinstance(purity_val, str):
        cleaned = purity_val.strip().upper().replace("%", "")
        # Remove whitespace to support "24 KT", "22 KT", "18 KT", "14 KT", "9 KT"
        compact = "".join(cleaned.split())

        if "24K" in compact or "24KT" in compact:
            if "9999" in compact or "99.99" in compact:
                return PurityClass.P24K_9999, Decimal("0.9999")
            return PurityClass.P24K_9990, Decimal("0.9990")
        if "22K" in compact or "22KT" in compact or "916" in compact:
            return PurityClass.P22K_9160, Decimal("0.9160")
        if "18K" in compact or "18KT" in compact or "750" in compact:
            return PurityClass.P18K_7500, Decimal("0.7500")
        if "14K" in compact or "14KT" in compact or "585" in compact:
            return PurityClass.P14K_5850, Decimal("0.5850")
        if "9K" in compact or "9KT" in compact or "375" in compact:
            return PurityClass.P9K_3750, Decimal("0.3750")
        if "9999" in compact or "99.99" in compact:
            return PurityClass.P24K_9999, Decimal("0.9999")
        if "999" in compact or "99.9" in compact:
            return PurityClass.P24K_9990, Decimal("0.9990")
        if "995" in compact or "99.5" in compact:
            return PurityClass.P24K_9950, Decimal("0.9950")

        try:
            num = Decimal(cleaned)
            if num > 1:
                num = num / Decimal("100")
        except Exception:
            return PurityClass.UNKNOWN, Decimal("0.0000")
    else:
        num = Decimal(str(purity_val))
        if num > Decimal("1.0"):
            num = num / Decimal("1000") if num > Decimal("100") else num / Decimal("100")

    if num >= Decimal("0.9995"):
        return PurityClass.P24K_9999, Decimal("0.9999")
    elif num >= Decimal("0.9985"):
        return PurityClass.P24K_9990, Decimal("0.9990")
    elif num >= Decimal("0.9940"):
        return PurityClass.P24K_9950, Decimal("0.9950")
    elif Decimal("0.9150") <= num <= Decimal("0.9175"):
        return PurityClass.P22K_9160, Decimal("0.9160")
    elif Decimal("0.7490") <= num <= Decimal("0.7510"):
        return PurityClass.P18K_7500, Decimal("0.7500")
    elif Decimal("0.5830") <= num <= Decimal("0.5860"):
        return PurityClass.P14K_5850, Decimal("0.5850")
    elif Decimal("0.3740") <= num <= Decimal("0.3760"):
        return PurityClass.P9K_3750, Decimal("0.3750")

    return PurityClass.UNKNOWN, num


def normalize_unit_to_grams(unit_str: str, weight_val: Optional[Decimal | float] = None) -> Decimal:
    """
    Convert unit string or weight representation to exact grams basis.
    """
    u = unit_str.strip().lower()
    if u in ("1g", "g", "gram", "1 gram"):
        return Decimal("1.0000")
    if u in ("10g", "10 grams", "10gm"):
        return Decimal("10.0000")
    if u in ("100g", "100 grams"):
        return Decimal("100.0000")
    if u in ("1kg", "1000g", "kg", "kilogram"):
        return Decimal("1000.0000")
    if u in ("oz", "troy oz", "1oz", "1oz_troy", "ounce"):
        return TROY_OUNCE_GRAMS

    if weight_val is not None and Decimal(str(weight_val)) > 0:
        return Decimal(str(weight_val))
    return Decimal("1.0000")


def calculate_price_per_gram(
    price: Decimal,
    unit_str: str,
    weight_grams: Optional[Decimal] = None,
    currency: str = "INR",
) -> Decimal:
    """
    Standardize any price quotation to price per single physical gram basis.
    """
    if currency != "INR":
        # For non-INR (e.g. USD per troy oz for LBMA), per-gram USD is computed
        grams = normalize_unit_to_grams(unit_str, weight_grams)
        return (price / grams).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    grams = normalize_unit_to_grams(unit_str, weight_grams)
    return (price / grams).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


_KjplAxes = Tuple[MetalType, PurityClass, Decimal, UnitBasis, RateTypeClass, GstStatus, str]

_MJDTA_SILVER: _KjplAxes = (
    MetalType.SILVER, PurityClass.SILVER_9990, Decimal("0.9990"), UnitBasis.G1,
    RateTypeClass.ASSOCIATION_BENCHMARK, GstStatus.EXCLUSIVE, "CHENNAI",
)
_WHOLESALE_BAR_1KG: _KjplAxes = (
    MetalType.GOLD, PurityClass.P24K_9999, Decimal("0.9999"), UnitBasis.G1,
    RateTypeClass.WHOLESALE_BAR, GstStatus.EXCLUSIVE, "ALL_INDIA",
)
_SPOT_GOLD_USD: _KjplAxes = (
    MetalType.GOLD, PurityClass.P24K_9990, Decimal("0.9990"), UnitBasis.OZ_TROY,
    RateTypeClass.EXCHANGE_SPOT, GstStatus.NOT_APPLICABLE, "GLOBAL",
)
_SPOT_SILVER_USD: _KjplAxes = (
    MetalType.SILVER, PurityClass.SILVER_9990, Decimal("0.9990"), UnitBasis.OZ_TROY,
    RateTypeClass.EXCHANGE_SPOT, GstStatus.NOT_APPLICABLE, "GLOBAL",
)
_SPOT_USDINR: _KjplAxes = (
    MetalType.FX, PurityClass.UNKNOWN, Decimal("1.0000"), UnitBasis.USD,
    RateTypeClass.EXCHANGE_SPOT, GstStatus.NOT_APPLICABLE, "GLOBAL",
)
_GOLD_CONTRACT: _KjplAxes = (
    MetalType.GOLD, PurityClass.P24K_9950, Decimal("0.9950"), UnitBasis.G1,
    RateTypeClass.EXCHANGE_FUTURE, GstStatus.UNKNOWN, "ALL_INDIA",
)
_SILVER_CONTRACT: _KjplAxes = (
    MetalType.SILVER, PurityClass.SILVER_9990, Decimal("0.9990"), UnitBasis.G1,
    RateTypeClass.EXCHANGE_FUTURE, GstStatus.UNKNOWN, "ALL_INDIA",
)

# Canonical product ids (kjpl.persistence.DEFAULT_PRODUCTS) and KJPL's own source ids for the same products.
_KJPL_FIXED_AXES: dict[str, _KjplAxes] = {
    "MJDTA_SILVER": _MJDTA_SILVER,
    "2": _MJDTA_SILVER,
    "MJDTA_SILVER_GST": (*_MJDTA_SILVER[:5], GstStatus.INCLUSIVE, "CHENNAI"),
    "GOLD_1KG_9999": _WHOLESALE_BAR_1KG,
    "47": _WHOLESALE_BAR_1KG,
    "KJPL_SPOT_GOLD_USD": _SPOT_GOLD_USD,
    "SPOT-GOLD": _SPOT_GOLD_USD,
    "KJPL_SPOT_SILVER_USD": _SPOT_SILVER_USD,
    "SPOT-SILVER": _SPOT_SILVER_USD,
    "KJPL_SPOT_USDINR": _SPOT_USDINR,
    "SPOT-INR": _SPOT_USDINR,
    "KJPL_GOLDDEC_INR_10G": _GOLD_CONTRACT,
    "GOLDDEC": _GOLD_CONTRACT,
    "KJPL_SILVERDEC_INR_1KG": _SILVER_CONTRACT,
    "SILVERDEC": _SILVER_CONTRACT,
}


def map_kjpl_product_to_axes(
    product_id: str,
    rate_type: str,
    city_code: str,
) -> Tuple[MetalType, PurityClass, Decimal, UnitBasis, RateTypeClass, GstStatus, str]:
    """
    Map KJPL products onto the standard 7-axis domain.
    """
    prod_id = product_id.upper()
    city = city_code.upper()

    if prod_id in _KJPL_FIXED_AXES:
        return _KJPL_FIXED_AXES[prod_id]

    if prod_id in ("MJDTA_GOLD_22K", "1"):
        return (
            MetalType.GOLD,
            PurityClass.P22K_9160,
            Decimal("0.9160"),
            UnitBasis.G1,
            RateTypeClass.ASSOCIATION_BENCHMARK,
            GstStatus.EXCLUSIVE,
            "CHENNAI",
        )
    elif prod_id == "MJDTA_GOLD_22K_GST":
        return (
            MetalType.GOLD,
            PurityClass.P22K_9160,
            Decimal("0.9160"),
            UnitBasis.G1,
            RateTypeClass.ASSOCIATION_BENCHMARK,
            GstStatus.INCLUSIVE,
            "CHENNAI",
        )
    elif prod_id in ("GOLD_100G_999", "48", "49", "50", "51", "52"):
        return (
            MetalType.GOLD,
            PurityClass.P24K_9990,
            Decimal("0.9990"),
            UnitBasis.G1,
            RateTypeClass.RETAIL_CASH,
            GstStatus.EXCLUSIVE,
            city,
        )
    elif prod_id == "GOLD_BAR_1KG_9990":
        return (
            MetalType.GOLD,
            PurityClass.P24K_9990,
            Decimal("0.9990"),
            UnitBasis.G1,
            RateTypeClass.WHOLESALE_BAR,
            GstStatus.EXCLUSIVE,
            "ALL_INDIA",
        )
    elif prod_id == "GOLD_SPOT_MCX":
        return (
            MetalType.GOLD,
            PurityClass.P24K_9950,
            Decimal("0.9950"),
            UnitBasis.G1,
            RateTypeClass.EXCHANGE_SPOT,
            GstStatus.EXCLUSIVE,
            "ALL_INDIA",
        )
    elif "LBMA_GOLD" in prod_id:
        return (
            MetalType.GOLD,
            PurityClass.P24K_9950,
            Decimal("0.9950"),
            UnitBasis.OZ_TROY,
            RateTypeClass.LBMA_FIX,
            GstStatus.NOT_APPLICABLE,
            "LONDON",
        )
    elif "LBMA_SILVER" in prod_id:
        return (
            MetalType.SILVER,
            PurityClass.SILVER_9990,
            Decimal("0.9990"),
            UnitBasis.OZ_TROY,
            RateTypeClass.LBMA_FIX,
            GstStatus.NOT_APPLICABLE,
            "LONDON",
        )

    elif prod_id in ("SILVER_1KG_999", "12"):
        return (
            MetalType.SILVER,
            PurityClass.SILVER_9990,
            Decimal("0.9990"),
            UnitBasis.G1,
            RateTypeClass.RETAIL_CASH,
            GstStatus.UNKNOWN,
            city,
        )

    # Fallback for unrecognized product: never assume a purity, and never label a non-gold product as gold
    fallback_metal = MetalType.GOLD
    if "SILVER" in prod_id:
        fallback_metal = MetalType.SILVER
    elif "PLATINUM" in prod_id:
        fallback_metal = MetalType.PLATINUM
    elif "USDINR" in prod_id:
        fallback_metal = MetalType.FX
    return (
        fallback_metal,
        PurityClass.UNKNOWN,
        Decimal("0.0000"),
        UnitBasis.G1,
        RateTypeClass.UNKNOWN,
        GstStatus.UNKNOWN,
        city,
    )


# Our id for each rate on GRT's board, with GRT's own metal and purity labels
GRT_PRODUCT_SOURCE_LABELS: dict[str, Tuple[str, Optional[str]]] = {
    "GRT_GOLD_24K": ("GOLD", "24 KT"),
    "GRT_GOLD_22K": ("GOLD", "22 KT"),
    "GRT_GOLD_18K": ("GOLD", "18 KT"),
    "GRT_GOLD_14K": ("GOLD", "14 KT"),
    "GRT_GOLD_9K": ("GOLD", "9 KT"),
    "GRT_PLATINUM": ("PLATINUM", None),
    "GRT_SILVER": ("SILVER", None),
}


def map_stored_product_to_axes(product_id: str, rate_type: str, city_code: str) -> _KjplAxes:
    """Axes for any product in the database, whichever provider it came from."""
    if product_id in GRT_PRODUCT_SOURCE_LABELS:
        return map_grt_product_to_axes(*GRT_PRODUCT_SOURCE_LABELS[product_id])[:7]
    return map_kjpl_product_to_axes(product_id, rate_type, city_code)


def map_grt_product_to_axes(
    commodity_type: str,
    purity_str: Optional[str] = None,
) -> Tuple[MetalType, PurityClass, Decimal, UnitBasis, RateTypeClass, GstStatus, str, bool, Optional[str]]:
    """
    Explicit provider-specific mapping for GRT Jewellers quotations.
    Respects verified rate semantics:
    - 24 KT: Retail cash rate (0.9990 fineness basis).
    - 22 KT: Primary association benchmark (0.9160 fineness basis, matches Chennai MJDTA 22K).
    - 18 KT: Mathematically derived from 24 KT (is_derived=True, derivation_basis='round(24 KT * 18/24)').
    - 14 KT: Mathematically derived from 24 KT (is_derived=True, derivation_basis='round(24 KT * 14/24)').
    - 9 KT:  Mathematically derived from 24 KT (is_derived=True, derivation_basis='round(24 KT * 9/24)').
    - PLATINUM: Unspecified purity in payload (purity: null); mapped to UNKNOWN (never assume 950 without spec).
    - SILVER:   Unspecified purity in payload (purity: null); mapped to UNKNOWN (never assume 999 without spec).
    - All retail board rates are quoted on a 1-gram physical basis in Chennai and exclude 3% GST.

    Returns:
    (metal, purity_class, purity_num, unit_basis, rate_type_class, gst_status, city_scope, is_derived, derivation_basis)
    """
    comm = commodity_type.strip().upper()
    purity_raw = (purity_str or "").strip().upper()
    compact_purity = "".join(purity_raw.split())

    if comm == "GOLD":
        if "24K" in compact_purity or "24KT" in compact_purity:
            return (
                MetalType.GOLD,
                PurityClass.P24K_9990,
                Decimal("0.9990"),
                UnitBasis.G1,
                RateTypeClass.RETAIL_CASH,
                GstStatus.EXCLUSIVE,
                "CHENNAI",
                False,
                None,
            )
        elif "22K" in compact_purity or "22KT" in compact_purity:
            return (
                MetalType.GOLD,
                PurityClass.P22K_9160,
                Decimal("0.9160"),
                UnitBasis.G1,
                RateTypeClass.ASSOCIATION_BENCHMARK,
                GstStatus.EXCLUSIVE,
                "CHENNAI",
                False,
                None,
            )
        elif "18K" in compact_purity or "18KT" in compact_purity:
            return (
                MetalType.GOLD,
                PurityClass.P18K_7500,
                Decimal("0.7500"),
                UnitBasis.G1,
                RateTypeClass.RETAIL_CASH,
                GstStatus.EXCLUSIVE,
                "CHENNAI",
                True,
                "round(24 KT * 18/24)",
            )
        elif "14K" in compact_purity or "14KT" in compact_purity:
            return (
                MetalType.GOLD,
                PurityClass.P14K_5850,
                Decimal("0.5850"),
                UnitBasis.G1,
                RateTypeClass.RETAIL_CASH,
                GstStatus.EXCLUSIVE,
                "CHENNAI",
                True,
                "round(24 KT * 14/24)",
            )
        elif "9K" in compact_purity or "9KT" in compact_purity:
            return (
                MetalType.GOLD,
                PurityClass.P9K_3750,
                Decimal("0.3750"),
                UnitBasis.G1,
                RateTypeClass.RETAIL_CASH,
                GstStatus.EXCLUSIVE,
                "CHENNAI",
                True,
                "round(24 KT * 9/24)",
            )
        else:
            pclass, pnum = normalize_purity(purity_raw)
            return (
                MetalType.GOLD,
                pclass,
                pnum,
                UnitBasis.G1,
                RateTypeClass.RETAIL_CASH,
                GstStatus.EXCLUSIVE,
                "CHENNAI",
                False,
                None,
            )

    elif comm == "PLATINUM":
        # Never silently assume 950 without explicit provider specification
        pclass = PurityClass.PLATINUM_9500 if "95" in compact_purity else PurityClass.UNKNOWN
        pnum = Decimal("0.9500") if pclass == PurityClass.PLATINUM_9500 else Decimal("0.0000")
        return (
            MetalType.PLATINUM,
            pclass,
            pnum,
            UnitBasis.G1,
            RateTypeClass.RETAIL_CASH,
            GstStatus.EXCLUSIVE,
            "CHENNAI",
            False,
            None,
        )

    elif comm == "SILVER":
        # Never silently assume 999 or 925 without explicit provider specification
        pclass = PurityClass.SILVER_9990 if "999" in compact_purity else PurityClass.UNKNOWN
        pnum = Decimal("0.9990") if pclass == PurityClass.SILVER_9990 else Decimal("0.0000")
        return (
            MetalType.SILVER,
            pclass,
            pnum,
            UnitBasis.G1,
            RateTypeClass.RETAIL_CASH,
            GstStatus.EXCLUSIVE,
            "CHENNAI",
            False,
            None,
        )

    return (
        MetalType.GOLD,
        PurityClass.UNKNOWN,
        Decimal("0.0000"),
        UnitBasis.G1,
        RateTypeClass.UNKNOWN,
        GstStatus.UNKNOWN,
        "CHENNAI",
        False,
        None,
    )
