from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable, Optional


@dataclass(frozen=True)
class AccountRuleConfig:
    account_name: str
    account_type: str
    starting_balance: float = 100000.0
    daily_loss_limit: float = 2500.0
    max_drawdown_limit: float = 5000.0
    drawdown_mode: str = "TRAILING"  # TRAILING | STATIC
    profit_target: float = 5000.0
    currency: str = "USD"


def evaluate_account_risk(
    trades_iterable: Iterable[dict],
    rules: AccountRuleConfig,
    reference_date: Optional[date] = None,
) -> dict:
    """
    Evaluate prop-firm risk compliance, daily loss buffer, drawdown, and target progress.

    Expects chronologically ordered (or sortable) dicts containing:
    `trade_date`, `profit_loss`, `outcome`.
    """
    ref_date = reference_date or date.today()
    ref_date_str = ref_date.isoformat()

    ordered = sorted(
        trades_iterable,
        key=lambda t: (
            str(t.get("trade_date") or ""),
            t.get("created_at") or "",
            t.get("id") or 0,
        ),
    )

    today_pnl = Decimal("0")
    today_trades_count = 0
    running_equity = Decimal("0")
    peak_equity = Decimal("0")
    worst_trailing_dd = Decimal("0")
    worst_static_dd = Decimal("0")

    for t in ordered:
        pnl = Decimal(str(t.get("profit_loss") or 0))
        running_equity += pnl

        if running_equity > peak_equity:
            peak_equity = running_equity

        trailing_dd = peak_equity - running_equity
        if trailing_dd > worst_trailing_dd:
            worst_trailing_dd = trailing_dd

        if running_equity < 0 and abs(running_equity) > worst_static_dd:
            worst_static_dd = abs(running_equity)

        t_date = t.get("trade_date")
        t_date_str = t_date.isoformat() if hasattr(t_date, "isoformat") else str(t_date or "").split("T")[0]
        if t_date_str == ref_date_str:
            today_pnl += pnl
            today_trades_count += 1

    daily_limit = max(float(rules.daily_loss_limit), 0.0)
    max_dd_limit = max(float(rules.max_drawdown_limit), 0.0)
    target_goal = max(float(rules.profit_target), 0.0)

    today_pnl_f = round(float(today_pnl), 2)
    daily_loss_used = round(abs(today_pnl_f), 2) if today_pnl_f < 0 else 0.0
    daily_loss_remaining = round(max(daily_limit - daily_loss_used, 0.0), 2)
    daily_loss_percent = min(round((daily_loss_used / daily_limit) * 100), 100) if daily_limit > 0 else 0

    active_dd = float(worst_trailing_dd if rules.drawdown_mode == "TRAILING" else worst_static_dd)
    active_dd = round(active_dd, 2)
    max_dd_remaining = round(max(max_dd_limit - active_dd, 0.0), 2)
    max_dd_percent = min(round((active_dd / max_dd_limit) * 100), 100) if max_dd_limit > 0 else 0

    current_equity_f = round(float(running_equity), 2)
    peak_equity_f = round(float(peak_equity), 2)
    target_progress_pct = (
        min(max(round((current_equity_f / target_goal) * 100), 0), 100)
        if target_goal > 0
        else 0
    )
    target_remaining = round(max(target_goal - current_equity_f, 0.0), 2)

    is_daily_breached = daily_limit > 0 and daily_loss_used >= daily_limit
    is_max_dd_breached = max_dd_limit > 0 and active_dd >= max_dd_limit
    is_warning = (daily_loss_percent >= 60 or max_dd_percent >= 70) and not (is_daily_breached or is_max_dd_breached)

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
        "starting_balance": round(float(rules.starting_balance), 2),
        "daily_loss_limit": round(daily_limit, 2),
        "max_drawdown_limit": round(max_dd_limit, 2),
        "profit_target": round(target_goal, 2),
        "today_pnl": today_pnl_f,
        "today_trades_count": today_trades_count,
        "daily_loss_used": daily_loss_used,
        "daily_loss_remaining": daily_loss_remaining,
        "daily_loss_percent": daily_loss_percent,
        "max_drawdown": active_dd,
        "max_drawdown_remaining": max_dd_remaining,
        "max_drawdown_percent": max_dd_percent,
        "peak_equity": peak_equity_f,
        "current_equity": current_equity_f,
        "profit_target_progress": target_progress_pct,
        "profit_target_remaining": target_remaining,
        "is_daily_limit_breached": is_daily_breached,
        "is_max_drawdown_breached": is_max_dd_breached,
        "is_warning": is_warning,
        "compliance_status": compliance_status,
    }
