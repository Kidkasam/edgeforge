from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.utils import timezone


@dataclass(frozen=True)
class AccountRuleConfig:
    account_name: str
    account_type: str
    starting_balance: Decimal = Decimal("100000.00")
    daily_loss_limit: Decimal = Decimal("2500.00")
    max_drawdown_limit: Decimal = Decimal("5000.00")
    drawdown_mode: str = "TRAILING"  # TRAILING | STATIC
    profit_target: Decimal = Decimal("5000.00")
    currency: str = "USD"
    rollover_hour: int = 17
    consistency_target_pct: Decimal = Decimal("0.00")
    min_trading_days: int = 0
    max_lot_size: Optional[Decimal] = None


def _safe_zone(user_tz: Optional[str]) -> ZoneInfo:
    try:
        return ZoneInfo((user_tz or "America/New_York").strip())
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def resolve_trading_day(
    user_tz: Optional[str] = "America/New_York",
    rollover_hour: int = 17,
    reference_dt: Optional[datetime] = None,
) -> date:
    """
    Resolve the effective prop-firm trading date in the trader's timezone.

    When `rollover_hour` > 0 (e.g. 17 for 17:00 America/New_York session close),
    executions at or after `rollover_hour` roll forward into the next prop trading session.
    When `rollover_hour` == 0, standard trader-local midnight applies.
    """
    tz = _safe_zone(user_tz)
    dt = reference_dt or timezone.now()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=dt_timezone.utc)
    local_dt = dt.astimezone(tz)
    if rollover_hour and 0 < rollover_hour < 24 and local_dt.hour >= rollover_hour:
        return (local_dt + timedelta(days=1)).date()
    return local_dt.date()


def _resolve_trade_session_date(
    trade: dict,
    *,
    user_tz: Optional[str],
    rollover_hour: int,
) -> str:
    executed_at = trade.get("executed_at")
    if isinstance(executed_at, datetime):
        return resolve_trading_day(
            user_tz=user_tz,
            rollover_hour=rollover_hour,
            reference_dt=executed_at,
        ).isoformat()
    if isinstance(executed_at, str) and "T" in executed_at:
        parsed = datetime.fromisoformat(executed_at.replace("Z", "+00:00"))
        return resolve_trading_day(
            user_tz=user_tz,
            rollover_hour=rollover_hour,
            reference_dt=parsed,
        ).isoformat()

    t_date = trade.get("trade_date")
    return t_date.isoformat() if hasattr(t_date, "isoformat") else str(t_date or "").split("T")[0]


def _q2(val: Decimal) -> float:
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def evaluate_account_risk(
    trades_iterable: Iterable[dict],
    rules: AccountRuleConfig,
    reference_date: Optional[date] = None,
    user_tz: Optional[str] = None,
    rollover_hour: Optional[int] = None,
) -> dict:
    """
    Evaluate prop-firm risk compliance, daily loss buffer, drawdown, and target progress.

    Expects chronological dicts containing: `trade_date`, optional `executed_at`, `profit_loss`, `outcome`.
    """
    effective_tz = user_tz or "UTC"
    effective_rollover = rules.rollover_hour if rollover_hour is None else rollover_hour
    ref_date = reference_date or resolve_trading_day(
        user_tz=effective_tz,
        rollover_hour=effective_rollover,
    )
    ref_date_str = ref_date.isoformat()

    ordered = sorted(
        trades_iterable,
        key=lambda t: (
            str(t.get("trade_date") or ""),
            str(t.get("executed_at") or t.get("created_at") or ""),
            t.get("id") or 0,
        ),
    )

    today_pnl = Decimal("0.00")
    today_trades_count = 0
    running_equity = Decimal("0.00")
    peak_equity = Decimal("0.00")
    worst_trailing_dd = Decimal("0.00")
    worst_static_dd = Decimal("0.00")
    daily_pnl_map: dict[str, Decimal] = {}
    max_lot_used = Decimal("0.00")

    for t in ordered:
        pnl = Decimal(str(t.get("profit_loss") or "0"))
        lot_val = Decimal(str(t.get("lot_size") or "0"))
        if lot_val > max_lot_used:
            max_lot_used = lot_val
        running_equity += pnl

        if running_equity > peak_equity:
            peak_equity = running_equity

        trailing_dd = peak_equity - running_equity
        if trailing_dd > worst_trailing_dd:
            worst_trailing_dd = trailing_dd

        if running_equity < 0 and abs(running_equity) > worst_static_dd:
            worst_static_dd = abs(running_equity)

        session_day = (
            _resolve_trade_session_date(t, user_tz=user_tz, rollover_hour=effective_rollover)
            if user_tz
            else (
                t.get("trade_date").isoformat()
                if hasattr(t.get("trade_date"), "isoformat")
                else str(t.get("trade_date") or "").split("T")[0]
            )
        )
        if session_day:
            daily_pnl_map[session_day] = daily_pnl_map.get(session_day, Decimal("0.00")) + pnl
        if session_day == ref_date_str:
            today_pnl += pnl
            today_trades_count += 1

    trading_days_count = len(daily_pnl_map)
    best_day_pnl = max(daily_pnl_map.values(), default=Decimal("0.00"))
    best_day_pct = 0.0
    if running_equity > Decimal("0.00") and best_day_pnl > Decimal("0.00"):
        best_day_pct = float(((best_day_pnl / running_equity) * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    consistency_limit = Decimal(str(rules.consistency_target_pct or "0"))
    is_consistency_breached = (
        consistency_limit > Decimal("0.00")
        and running_equity > Decimal("0.00")
        and Decimal(str(best_day_pct)) > consistency_limit
    )
    min_days = int(rules.min_trading_days or 0)
    min_trading_days_met = trading_days_count >= min_days if min_days > 0 else True
    max_lot_limit = Decimal(str(rules.max_lot_size)) if rules.max_lot_size is not None else None
    is_lot_limit_breached = max_lot_limit is not None and max_lot_limit > 0 and max_lot_used > max_lot_limit

    daily_limit = max(Decimal(str(rules.daily_loss_limit)), Decimal("0.00"))
    max_dd_limit = max(Decimal(str(rules.max_drawdown_limit)), Decimal("0.00"))
    target_goal = max(Decimal(str(rules.profit_target)), Decimal("0.00"))
    starting_bal = Decimal(str(rules.starting_balance))

    daily_loss_used = abs(today_pnl) if today_pnl < 0 else Decimal("0.00")
    daily_loss_remaining = max(daily_limit - daily_loss_used, Decimal("0.00"))
    daily_loss_percent = min(round(float((daily_loss_used / daily_limit) * 100)), 100) if daily_limit > 0 else 0

    active_dd = worst_trailing_dd if rules.drawdown_mode == "TRAILING" else worst_static_dd
    max_dd_remaining = max(max_dd_limit - active_dd, Decimal("0.00"))
    max_dd_percent = min(round(float((active_dd / max_dd_limit) * 100)), 100) if max_dd_limit > 0 else 0

    target_progress_pct = (
        min(max(round(float((running_equity / target_goal) * 100)), 0), 100)
        if target_goal > 0
        else 0
    )
    target_remaining = max(target_goal - running_equity, Decimal("0.00"))

    is_daily_breached = daily_limit > 0 and daily_loss_used >= daily_limit
    is_max_dd_breached = max_dd_limit > 0 and active_dd >= max_dd_limit
    is_warning = (
        daily_loss_percent >= 60 or max_dd_percent >= 70 or is_consistency_breached or is_lot_limit_breached
    ) and not (is_daily_breached or is_max_dd_breached)

    if is_daily_breached or is_max_dd_breached:
        compliance_status = "BREACHED"
    elif is_warning:
        compliance_status = "CAUTION"
    else:
        compliance_status = "COMPLIANT"

    return {
        "account_name": rules.account_name,
        "account_type": rules.account_type,
        "currency": rules.currency,
        "drawdown_mode": rules.drawdown_mode,
        "timezone": effective_tz,
        "rollover_hour": effective_rollover,
        "reference_date": ref_date_str,
        "starting_balance": _q2(starting_bal),
        "daily_loss_limit": _q2(daily_limit),
        "max_drawdown_limit": _q2(max_dd_limit),
        "profit_target": _q2(target_goal),
        "today_pnl": _q2(today_pnl),
        "today_trades_count": today_trades_count,
        "daily_loss_used": _q2(daily_loss_used),
        "daily_loss_remaining": _q2(daily_loss_remaining),
        "daily_loss_percent": daily_loss_percent,
        "max_drawdown": _q2(active_dd),
        "max_drawdown_remaining": _q2(max_dd_remaining),
        "max_drawdown_percent": max_dd_percent,
        "peak_equity": _q2(peak_equity),
        "current_equity": _q2(running_equity),
        "profit_target_progress": target_progress_pct,
        "profit_target_remaining": _q2(target_remaining),
        "consistency_target_pct": _q2(consistency_limit),
        "best_day_pnl": _q2(best_day_pnl),
        "best_day_pct_of_profit": best_day_pct,
        "is_consistency_breached": is_consistency_breached,
        "min_trading_days": min_days,
        "trading_days_count": trading_days_count,
        "min_trading_days_met": min_trading_days_met,
        "max_lot_size": _q2(max_lot_limit) if max_lot_limit is not None else None,
        "max_lot_used": _q2(max_lot_used),
        "is_lot_limit_breached": is_lot_limit_breached,
        "is_daily_limit_breached": is_daily_breached,
        "is_max_drawdown_breached": is_max_dd_breached,
        "is_warning": is_warning,
        "compliance_status": compliance_status,
    }
