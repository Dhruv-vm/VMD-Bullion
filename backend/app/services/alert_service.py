from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from sqlalchemy import select, delete

from app.db.session import SessionLocal
from app.models.alert import AlertRule
from app.services.data_service import get_market_overview, init_database


class AlertService:
    @staticmethod
    def list_alerts(user_id: str = "default_user") -> list[dict[str, Any]]:
        init_database()
        with SessionLocal() as session:
            stmt = select(AlertRule).where(AlertRule.user_id == user_id).order_by(AlertRule.created_at.desc())
            rules = session.scalars(stmt).all()
            return [
                {
                    "id": r.id,
                    "alert_type": r.alert_type,
                    "target_metric": r.target_metric,
                    "threshold": float(r.threshold),
                    "is_active": r.is_active,
                    "last_triggered_at": r.last_triggered_at.isoformat() if r.last_triggered_at else None,
                    "notes": r.notes,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rules
            ]

    @staticmethod
    def create_alert(data: dict[str, Any], user_id: str = "default_user") -> dict[str, Any]:
        init_database()
        alert_type = str(data.get("alert_type", "PRICE_ABOVE")).upper()
        threshold = float(data["threshold"])
        metric = str(data.get("target_metric", "KJPL_GOLD")).upper()
        notes = data.get("notes")

        rule = AlertRule(
            user_id=user_id,
            alert_type=alert_type,
            target_metric=metric,
            threshold=threshold,
            is_active=True,
            notes=notes,
        )

        with SessionLocal() as session:
            session.add(rule)
            session.commit()
            session.refresh(rule)
            rule_id = rule.id

        return {
            "id": rule_id,
            "alert_type": alert_type,
            "target_metric": metric,
            "threshold": threshold,
            "is_active": True,
            "notes": notes,
        }

    @staticmethod
    def delete_alert(alert_id: int, user_id: str = "default_user") -> bool:
        init_database()
        with SessionLocal() as session:
            stmt = delete(AlertRule).where(AlertRule.id == alert_id, AlertRule.user_id == user_id)
            res = session.execute(stmt)
            session.commit()
            return res.rowcount > 0

    _cooldown_tracker: dict[tuple[int, str], datetime] = {}
    DEFAULT_COOLDOWN_SECONDS: int = 300

    @classmethod
    def reset_cooldown_tracker(cls) -> None:
        """Reset cooldown cache for testing."""
        cls._cooldown_tracker.clear()

    @staticmethod
    def evaluate_alerts(user_id: str = "default_user") -> list[dict[str, Any]]:
        rules = AlertService.list_alerts(user_id=user_id)
        notifications = []
        now = datetime.now(timezone.utc)

        # 1. Evaluate market overview alerts (Price, Premium, Daily Volatility)
        overview = get_market_overview()
        if overview.get("status") == "SUCCESS":
            kjpl_gold = overview["kjpl"]["gold_mjdta"]
            us_gold = (overview.get("market") or {}).get("xauusd")
            premium_pct = (overview.get("derived") or {}).get("domestic_premium_pct")
            daily_change = abs(overview["kjpl"].get("change_24h_pct") or 0.0)

            for r in rules:
                if not r["is_active"]:
                    continue

                triggered = False
                message = ""
                current_val: float | None = None
                entity_key = r["target_metric"]

                if r["alert_type"] == "PRICE_ABOVE":
                    current_val = kjpl_gold if r["target_metric"] == "KJPL_GOLD" else us_gold
                    if current_val is not None and current_val >= r["threshold"]:
                        triggered = True
                        message = f"{r['target_metric']} crossed above ₹{r['threshold']:,.0f} (Current: ₹{current_val:,.0f})"
                elif r["alert_type"] == "PRICE_BELOW":
                    current_val = kjpl_gold if r["target_metric"] == "KJPL_GOLD" else us_gold
                    if current_val is not None and current_val <= r["threshold"]:
                        triggered = True
                        message = f"{r['target_metric']} crossed below ₹{r['threshold']:,.0f} (Current: ₹{current_val:,.0f})"
                elif r["alert_type"] == "PREMIUM_ABOVE":
                    current_val = premium_pct
                    if current_val is not None and current_val >= r["threshold"]:
                        triggered = True
                        message = f"Domestic premium crossed above {r['threshold']}% (Current: {current_val}%)"
                elif r["alert_type"] == "DAILY_CHANGE_PCT":
                    current_val = daily_change
                    if current_val >= r["threshold"]:
                        triggered = True
                        message = f"24h price volatility exceeded {r['threshold']}% (Current: {current_val}%)"

                if triggered:
                    ckey = (r["id"], entity_key)
                    last_fired = AlertService._cooldown_tracker.get(ckey)
                    if not last_fired or (now - last_fired).total_seconds() >= AlertService.DEFAULT_COOLDOWN_SECONDS:
                        AlertService._cooldown_tracker[ckey] = now
                        notifications.append({
                            "rule_id": r["id"],
                            "alert_type": r["alert_type"],
                            "severity": "WARNING",
                            "message": message,
                            "current_value": current_val,
                            "threshold": r["threshold"],
                            "timestamp": now.isoformat(),
                        })

        # 2. Evaluate Multi-Provider Discrepancy & Reliability Alerts
        try:
            from app.services.providers.discrepancy import discrepancy_engine
            from app.services.providers.health import health_tracker
            from app.services.providers.base import ProviderHealthStatus

            summary = discrepancy_engine.get_summary()
            all_health = health_tracker.get_all_health()

            for r in rules:
                if not r["is_active"]:
                    continue

                atype = r["alert_type"]

                # Check Cross-Provider Spread Alerts
                if atype in ("PROVIDER_SPREAD_ABOVE", "PROVIDER_SPREAD_PCT_ABOVE"):
                    for inc in summary.active_incidents:
                        is_target_metal = (
                            r["target_metric"] in ("ALL", "ANY", "")
                            or r["target_metric"].upper() == inc.metal.value
                            or r["target_metric"].upper() == inc.city_scope.upper()
                        )
                        if not is_target_metal:
                            continue

                        breached = False
                        cur_val = 0.0
                        if atype == "PROVIDER_SPREAD_ABOVE" and inc.spread_inr_per_gram >= r["threshold"]:
                            breached = True
                            cur_val = inc.spread_inr_per_gram
                            msg = f"Multi-provider spread on {inc.metal.value} ({inc.city_scope}) exceeded ₹{r['threshold']:.2f}/g: ₹{cur_val:.2f}/g ({inc.lowest_provider} vs {inc.highest_provider})"
                        elif atype == "PROVIDER_SPREAD_PCT_ABOVE" and inc.spread_pct >= r["threshold"]:
                            breached = True
                            cur_val = inc.spread_pct
                            msg = f"Multi-provider spread on {inc.metal.value} ({inc.city_scope}) exceeded {r['threshold']:.2f}%: {cur_val:.2f}% ({inc.lowest_provider} vs {inc.highest_provider})"

                        if breached:
                            ckey = (r["id"], inc.comparability_hash)
                            last_fired = AlertService._cooldown_tracker.get(ckey)
                            if not last_fired or (now - last_fired).total_seconds() >= AlertService.DEFAULT_COOLDOWN_SECONDS:
                                AlertService._cooldown_tracker[ckey] = now
                                severity = "CRITICAL" if inc.spread_inr_per_gram >= 100.0 or inc.spread_pct >= 1.0 else "WARNING"
                                notifications.append({
                                    "rule_id": r["id"],
                                    "alert_type": atype,
                                    "severity": severity,
                                    "message": msg,
                                    "current_value": cur_val,
                                    "threshold": r["threshold"],
                                    "comparability_hash": inc.comparability_hash,
                                    "timestamp": now.isoformat(),
                                })

                # Check Provider Reliability / Failure Alerts
                elif atype == "PROVIDER_FAILURE":
                    for pid, phealth in all_health.items():
                        if not phealth.is_active and phealth.provider_id.lower() == "grt":
                            # Planned non-active provider does not trigger failure alert
                            continue

                        if phealth.status == ProviderHealthStatus.UNAVAILABLE or phealth.consecutive_failures >= r["threshold"]:
                            ckey = (r["id"], pid)
                            last_fired = AlertService._cooldown_tracker.get(ckey)
                            if not last_fired or (now - last_fired).total_seconds() >= AlertService.DEFAULT_COOLDOWN_SECONDS:
                                AlertService._cooldown_tracker[ckey] = now
                                notifications.append({
                                    "rule_id": r["id"],
                                    "alert_type": "PROVIDER_FAILURE",
                                    "severity": "CRITICAL",
                                    "message": f"Critical provider failure on {phealth.display_name}: Status is {phealth.status.value} ({phealth.consecutive_failures} consecutive failures)",
                                    "current_value": phealth.consecutive_failures,
                                    "threshold": r["threshold"],
                                    "provider_id": pid,
                                    "timestamp": now.isoformat(),
                                })

                # Check Stale Feed Alerts
                elif atype == "PROVIDER_STALE_FEED":
                    for pid, phealth in all_health.items():
                        if not phealth.is_active:
                            continue
                        if phealth.status in (ProviderHealthStatus.STALE, ProviderHealthStatus.DELAYED):
                            ckey = (r["id"], pid)
                            last_fired = AlertService._cooldown_tracker.get(ckey)
                            if not last_fired or (now - last_fired).total_seconds() >= AlertService.DEFAULT_COOLDOWN_SECONDS:
                                AlertService._cooldown_tracker[ckey] = now
                                notifications.append({
                                    "rule_id": r["id"],
                                    "alert_type": "PROVIDER_STALE_FEED",
                                    "severity": "WARNING",
                                    "message": f"Feed freshness delay on {phealth.display_name}: Market feed is currently {phealth.status.value}",
                                    "current_value": phealth.status.value,
                                    "threshold": r["threshold"],
                                    "provider_id": pid,
                                    "timestamp": now.isoformat(),
                                })
        except Exception as e:
            # Prevent failure in multi-provider alert evaluation from breaking market alerts
            pass

        return notifications
