from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, AsyncIterator
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func
from sqlalchemy.orm import Session

import app.db.session as db_session
from app.db.session import get_db
from app.models.bullion import BullionLatestRate
from app.services.daily_rates import get_daily_rates
from app.services.bullion_service import (
    get_all_cities,
    get_latest_city_rates,
    get_city_comparison,
    get_bullion_summary,
    get_bullion_history,
    get_provider_history,
    get_bullion_dashboard,
    normalize_city_code,
)
from app.services.providers.registry import registry
from app.services.providers.comparison import RateComparisonEngine
from app.services.providers.schemas import (
    ProviderRateItem,
    MultiProviderComparisonResponse,
    ProviderHistoryResponse,
)

router = APIRouter(prefix="/api/bullion", tags=["Bullion Intelligence"])


@router.get("/dashboard")
def get_consolidated_dashboard(
    city: str = Query("CHENNAI", description="City code for initial historical observation trace"),
    history_limit: int = Query(30, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Consolidated dashboard payload returning summary, cities, latest rates,
    city comparison matrix, data monitor status, and city history in 1 request.
    """
    norm_city = normalize_city_code(city)
    return get_bullion_dashboard(city_code=norm_city, history_limit=history_limit, db=db)


@router.get("/latest")
def get_bullion_latest(db: Session = Depends(get_db)) -> dict[str, Any]:
    return get_bullion_summary(db=db)


@router.get("/cities")
def get_bullion_cities(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return get_all_cities(db=db)


@router.get("/city-rates")
def get_bullion_city_rates(
    city: str | None = Query(None, description="Optional city code filter (e.g. chennai, bengaluru, mumbai)"),
    metal: str | None = Query(None, description="Optional metal filter (GOLD, SILVER, FX)"),
    provider: str | None = Query(None, description="Optional provider filter (e.g. kjpl, grt)"),
    include_deprecated: bool = Query(False, description="Whether to include deprecated legacy product rates (e.g. MJDTA_GOLD_24K)"),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return get_latest_city_rates(
        city_code=city,
        metal=metal,
        provider_id=provider,
        include_deprecated=include_deprecated,
        db=db,
    )


@router.get("/city-rates/{city}")
def get_single_city_rates(
    city: str,
    metal: str | None = Query(None, description="Optional metal filter (GOLD or SILVER)"),
    provider: str | None = Query(None, description="Optional provider filter (e.g. kjpl, grt)"),
    include_deprecated: bool = Query(False, description="Whether to include deprecated legacy product rates (e.g. MJDTA_GOLD_24K)"),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    norm_city = normalize_city_code(city)
    rates = get_latest_city_rates(
        city_code=norm_city,
        metal=metal,
        provider_id=provider,
        include_deprecated=include_deprecated,
        db=db,
    )
    if not rates:
        raise HTTPException(status_code=404, detail=f"No bullion rates found for city '{city}'")
    return rates


@router.get("/comparison")
def get_bullion_city_comparison(db: Session = Depends(get_db)) -> dict[str, Any]:
    return get_city_comparison(db=db)


@router.get("/live-rates")
def get_bullion_live_rates() -> list[dict[str, Any]]:
    """The moving prices held in memory, without touching the database. The website overlays them on the dashboard."""
    from app.services.kjpl.live_rate_service import get_live_updates

    return get_live_updates()


@router.get("/daily-rates")
def get_bullion_daily_rates(
    days: int = Query(default=8, ge=2, le=60),
    db: Session = Depends(get_db),
) -> dict[str, list[dict[str, Any]]]:
    """MJDTA's last 22K gold and silver rate of each day, newest first."""
    return get_daily_rates(db, days)


@router.get("/history")
def get_bullion_observations_history(
    city: str | None = Query(None, description="City code (e.g. CHENNAI, BENGALURU)"),
    product_id: str | None = Query(None, description="Product ID (e.g. GOLD_100G_999, MJDTA_GOLD_22K, MJDTA_GOLD_24K)"),
    limit: int = Query(100, ge=1, le=1000, description="Max records to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    include_quarantined: bool = Query(False, description="Include quarantined rows for auditing"),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return get_bullion_history(
        city_code=city,
        product_id=product_id,
        limit=limit,
        offset=offset,
        include_quarantined=include_quarantined,
        db=db,
    )


@router.get("/provider-rates", response_model=list[ProviderRateItem])
def get_bullion_provider_rates(
    provider: str | None = Query(None, description="Provider filter (e.g. kjpl, grt)"),
    city: str | None = Query(None, description="City code (e.g. chennai, mumbai)"),
    metal: str | None = Query(None, description="Metal filter (GOLD, SILVER, FX)"),
) -> list[ProviderRateItem]:
    """
    Normalized precious metal rates across multiple bullion providers.
    Standardized onto a 1-gram physical basis with full 7-axis comparability keys.
    """
    observations = registry.get_all_normalized_rates(provider_id=provider, city=city, metal=metal)
    return [RateComparisonEngine._serialize_rate_item(obs) for obs in observations]


@router.get("/provider-comparison", response_model=MultiProviderComparisonResponse)
def get_bullion_provider_comparison(
    city: str | None = Query(None, description="City code filter (e.g. chennai, mumbai)"),
    metal: str | None = Query(None, description="Metal filter (GOLD, SILVER)"),
) -> MultiProviderComparisonResponse:
    """
    Seven-axis direct provider quote comparisons and six-axis inter-city geographic spread analytics.
    Strictly prohibits comparing non-equivalent purity, rate types, or tax treatments.
    """
    return registry.get_multi_provider_comparison(city=city, metal=metal)


@router.get("/provider-history", response_model=ProviderHistoryResponse)
def get_bullion_provider_history(
    provider: str | None = Query(None, description="Provider filter (e.g. kjpl)"),
    city: str | None = Query(None, description="City code (e.g. CHENNAI)"),
    product_id: str | None = Query(None, description="Product ID (e.g. GOLD_100G_999, MJDTA_GOLD_22K)"),
    limit: int = Query(50, ge=1, le=1000, description="Max records to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    include_quarantined: bool = Query(False, description="Include quarantined rows for auditing"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Paginated historical rate observations across bullion providers with 7-axis provenance.
    """
    return get_provider_history(
        provider_id=provider,
        city_code=city,
        product_id=product_id,
        limit=limit,
        offset=offset,
        include_quarantined=include_quarantined,
        db=db,
    )


async def _bullion_sse_generator(request: Request) -> AsyncIterator[str]:
    """
    Stream genuine database, multi-provider health, discrepancy incidents,
    and in-memory city cache state changes over SSE without synthetic ticks.
    Emits:
    - 'snapshot': full consolidated dashboard payload, on connecting and when saved rates change
    - 'live_rates': the latest in-memory KJPL prices, after each read of KJPL's live file (no database use)
    - 'provider_rates': current normalized rates across active providers
    - 'provider_health': provider telemetry and state transitions
    - 'provider_discrepancy': cross-provider spread anomalies and incident resolutions
    - 'heartbeat': periodic connection keep-alive
    """
    from app.services.kjpl.live_rate_service import get_live_updates, get_live_version
    from app.services.providers.health import health_tracker
    from app.services.providers.discrepancy import discrepancy_engine
    from app.services.providers.registry import registry
    from app.services.providers.comparison import RateComparisonEngine

    last_watermark: str | None = None
    last_live_version: tuple[int, int] | None = None
    last_health_version: int = -1
    last_discrepancy_version: int = -1
    last_heartbeat = datetime.now(timezone.utc)
    last_db_check = 0.0
    db_wm = "none|none"

    while not await request.is_disconnected():
        try:
            live_version = get_live_version()
            now_loop = asyncio.get_running_loop().time()

            # Check persistent database watermark periodically without spamming the DB on every tick
            check_db = last_watermark is None or (now_loop - last_db_check) >= 15.0
            if check_db:
                with db_session.SessionLocal() as db:
                    max_collected = db.execute(select(func.max(BullionLatestRate.last_collected_at))).scalar_one_or_none()
                    max_verified = db.execute(select(func.max(BullionLatestRate.last_verified_at))).scalar_one_or_none()
                    db_wm = f"{max_collected.isoformat() if max_collected else 'none'}|{max_verified.isoformat() if max_verified else 'none'}"
                last_db_check = now_loop

            if db_wm != last_watermark:
                with db_session.SessionLocal() as db:
                    payload = get_bullion_dashboard(db=db)
                last_watermark = db_wm
                last_live_version = live_version
                # 1. Backward-compatible dashboard snapshot
                yield f"event: snapshot\ndata: {json.dumps(payload)}\n\n"

                # 2. Multi-provider normalized rates event
                try:
                    norm_obs = registry.get_all_normalized_rates()
                    serialized_rates = [RateComparisonEngine._serialize_rate_item(o).model_dump() for o in norm_obs]
                    yield f"event: provider_rates\ndata: {json.dumps(serialized_rates)}\n\n"
                except Exception as p_exc:
                    pass

            if live_version != last_live_version:
                last_live_version = live_version
                yield f"event: live_rates\ndata: {json.dumps(get_live_updates())}\n\n"

            # 3. Provider Health Telemetry fan-out
            current_health_ver = health_tracker.get_version()
            if current_health_ver != last_health_version:
                all_health = registry.get_all_health()
                health_payload = {pid: info.model_dump(mode="json") for pid, info in all_health.items()}
                last_health_version = current_health_ver
                yield f"event: provider_health\ndata: {json.dumps(health_payload)}\n\n"

            # 4. Provider Discrepancy & Anomaly fan-out (reads the database, so only when it was just checked)
            if check_db:
                try:
                    norm_obs = registry.get_all_normalized_rates()
                    p_health_map = {pid: info.status for pid, info in health_tracker.get_all_health().items()}
                    discrepancy_engine.evaluate_observations(norm_obs, p_health_map)
                    current_disc_ver = discrepancy_engine.get_version()

                    if current_disc_ver != last_discrepancy_version or last_discrepancy_version == -1:
                        disc_summary = discrepancy_engine.get_summary().model_dump(mode="json")
                        last_discrepancy_version = current_disc_ver
                        yield f"event: provider_discrepancy\ndata: {json.dumps(disc_summary)}\n\n"
                except Exception as d_exc:
                    pass

        except Exception as exc:
            yield f"event: status\ndata: {json.dumps({'status': 'DEGRADED', 'error': str(exc)})}\n\n"

        now = datetime.now(timezone.utc)
        if (now - last_heartbeat).total_seconds() >= 15:
            last_heartbeat = now
            yield f"event: heartbeat\ndata: {json.dumps({'ts': now.isoformat()})}\n\n"

        await asyncio.sleep(1.0)


@router.get("/stream")
async def stream_bullion_updates(request: Request):
    """Real-time SSE stream emitting genuine KJPL snapshot changes from PostgreSQL."""
    return StreamingResponse(
        _bullion_sse_generator(request),
        media_type="text/event-stream",
        headers={
            # no-transform stops the website's proxy compressing the stream, which would hold every update back
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
