"""Read GRT's published rates once and store them. Needs GRT_ENABLED=true in .env.local."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("DB_USE_NULLPOOL", "true")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from sqlalchemy import select  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402  (also loads .env.local)
from app.models.bullion import BullionLatestRate  # noqa: E402
from app.services.kjpl.persistence import seed_bullion_metadata  # noqa: E402
from app.services.providers.grt.adapter import GRTAdapter, seed_grt_products  # noqa: E402
from app.services.providers.ingestion import ProviderIngestionService  # noqa: E402


def main() -> int:
    adapter = GRTAdapter()
    if not adapter.is_available:
        print("[GRT] Off. Set GRT_ENABLED=true in .env.local to turn it on.")
        return 0
    with SessionLocal() as db:
        seed_bullion_metadata(db)
        seed_grt_products(db)
        result = ProviderIngestionService.ingest_provider(adapter, db)
        if result.status != "SUCCESS":
            print(f"[GRT] {result.status}: {result.error_message or f'{result.records_quarantined} rate(s) looked wrong and were set aside'}")
            return 1
        rows = db.execute(select(BullionLatestRate).where(BullionLatestRate.provider_id == "grt")).scalars()
        rates = ", ".join(f"{r.product_id.removeprefix('GRT_')} {r.latest_price:,.0f}" for r in rows)
        print(f"[GRT] Saved. Rupees per gram: {rates}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
