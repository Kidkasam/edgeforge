from collections import defaultdict
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Optional


def _r2(val: Decimal) -> float:
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=dt_timezone.utc)
    return dt.astimezone(dt_timezone.utc)


def _score_to_grade(score: float) -> str:
    if score >= 93:
        return "A"
    if score >= 88:
        return "A-"
    if score >= 82:
        return "B+"
    if score >= 75:
        return "B"
    if score >= 65:
        return "C"
    if score >= 50:
        return "D"
    return "F"


def run_habit_audit(
    trades_iterable: Iterable,
    economic_events: Iterable = (),
    *,
    max_daily_trades: int = 5,
    revenge_window_minutes: int = 30,
    size_up_ratio: Decimal = Decimal("1.50"),
    min_mfe_reversal_pips: Decimal = Decimal("10.0"),
) -> dict:
    """
    Deterministic, rule-based behavioral audit over logged Trade instances.

    Detects 8 quantifiable execution patterns directly from trade timestamps,
    sizing, durations, MFE, playbook adherence, and HIGH-impact EconomicEvent windows.
    """
    trades = sorted(
        list(trades_iterable),
        key=lambda t: (
            str(getattr(t, "trade_date", "") or ""),
            _ensure_utc(getattr(t, "executed_at", None)) or datetime.min.replace(tzinfo=dt_timezone.utc),
            getattr(t, "id", 0) or 0,
        ),
    )

    events = [
        e for e in economic_events
        if (getattr(e, "impact", "") or "").upper() == "HIGH" and getattr(e, "event_time", None)
    ]

    habit_defs = {
        "revenge_trading": {
            "label": "Revenge trading",
            "threshold_note": f"Entry within {revenge_window_minutes}m of prior loss on same account & day.",
            "ids": set(),
        },
        "overtrading": {
            "label": "Overtrading",
            "threshold_note": f"Trades taken past daily threshold ({max_daily_trades}/day on same account).",
            "ids": set(),
        },
        "doubling_down": {
            "label": "Doubling down",
            "threshold_note": f"Lot size >= {size_up_ratio}x prior losing trade on same account & day.",
            "ids": set(),
        },
        "holding_losers": {
            "label": "Holding losers too long",
            "threshold_note": "Losing trade held > 1.5x average winning hold duration.",
            "ids": set(),
        },
        "winners_turned_losers": {
            "label": "Winners turned losers",
            "threshold_note": f"Reached >= {min_mfe_reversal_pips} pips MFE but closed negative.",
            "ids": set(),
        },
        "news_window": {
            "label": "High-impact news window",
            "threshold_note": "Executed within an EconomicEvent buffer window.",
            "ids": set(),
        },
        "missing_stop_loss": {
            "label": "Missing stop loss",
            "threshold_note": "Trade logged without a protective stop_loss (> 0).",
            "ids": set(),
        },
        "low_adherence": {
            "label": "Low playbook adherence",
            "threshold_note": "Checklist adherence_score strictly below 50%.",
            "ids": set(),
        },
    }

    trade_by_id = {t.id: t for t in trades}
    day_counter: dict[tuple, int] = defaultdict(int)
    prev_loss_by_acct_day: dict[tuple, object] = {}

    win_durations = [
        int(t.hold_duration_minutes)
        for t in trades
        if (t.profit_loss or 0) > 0 and getattr(t, "hold_duration_minutes", None) is not None and t.hold_duration_minutes > 0
    ]
    avg_win_duration = (sum(win_durations) / len(win_durations)) if win_durations else None

    for t in trades:
        acct_key = (getattr(t, "account_id", None), str(getattr(t, "trade_date", "") or ""))
        day_counter[acct_key] += 1
        if day_counter[acct_key] > max_daily_trades:
            habit_defs["overtrading"]["ids"].add(t.id)

        exec_dt = _ensure_utc(getattr(t, "executed_at", None))
        prev_loss = prev_loss_by_acct_day.get(acct_key)
        if prev_loss is not None:
            prev_ref_dt = _ensure_utc(getattr(prev_loss, "closed_at", None) or getattr(prev_loss, "executed_at", None))
            if exec_dt and prev_ref_dt:
                delta_min = (exec_dt - prev_ref_dt).total_seconds() / 60.0
                if 0 <= delta_min <= revenge_window_minutes:
                    habit_defs["revenge_trading"]["ids"].add(t.id)

            prev_lots = Decimal(str(getattr(prev_loss, "lot_size", 0) or 0))
            curr_lots = Decimal(str(getattr(t, "lot_size", 0) or 0))
            if prev_lots > 0 and curr_lots >= prev_lots * size_up_ratio:
                habit_defs["doubling_down"]["ids"].add(t.id)

        pnl = Decimal(str(getattr(t, "profit_loss", 0) or 0))
        if pnl < 0:
            prev_loss_by_acct_day[acct_key] = t
            hold_min = getattr(t, "hold_duration_minutes", None)
            if avg_win_duration and hold_min is not None and hold_min > avg_win_duration * 1.5:
                habit_defs["holding_losers"]["ids"].add(t.id)
            mfe_val = getattr(t, "mfe_pips", None)
            if mfe_val is not None and Decimal(str(mfe_val)) >= min_mfe_reversal_pips:
                habit_defs["winners_turned_losers"]["ids"].add(t.id)

        sl = getattr(t, "stop_loss", None)
        if sl is None or Decimal(str(sl)) <= 0:
            habit_defs["missing_stop_loss"]["ids"].add(t.id)

        adh = getattr(t, "adherence_score", None)
        if adh is not None and Decimal(str(adh)) < Decimal("50"):
            habit_defs["low_adherence"]["ids"].add(t.id)

        if exec_dt and events:
            pair_upper = (getattr(t, "market_pair", "") or "").upper()
            for ev in events:
                ev_dt = _ensure_utc(ev.event_time)
                buf = int(getattr(ev, "buffer_minutes", 5) or 5)
                if ev_dt and abs((exec_dt - ev_dt)) <= timedelta(minutes=buf):
                    ccy = (getattr(ev, "currency", "") or "").upper()
                    if not ccy or ccy == "ALL" or ccy in pair_upper:
                        habit_defs["news_window"]["ids"].add(t.id)
                        break

    unique_flagged: set[int] = set()
    habits_output = []
    for key, info in habit_defs.items():
        ids = sorted(info["ids"])
        unique_flagged.update(ids)
        net_pnl = sum((Decimal(str(trade_by_id[tid].profit_loss or 0)) for tid in ids), Decimal("0.00"))
        loss_cost = sum(
            (abs(Decimal(str(trade_by_id[tid].profit_loss or 0))) for tid in ids if Decimal(str(trade_by_id[tid].profit_loss or 0)) < 0),
            Decimal("0.00"),
        )
        habits_output.append({
            "key": key,
            "label": info["label"],
            "detected_count": len(ids),
            "affected_trade_ids": ids,
            "net_pnl": _r2(net_pnl),
            "loss_cost": _r2(loss_cost),
            "threshold_note": info["threshold_note"],
        })

    estimated_leak_cost = sum(
        (abs(Decimal(str(trade_by_id[tid].profit_loss or 0))) for tid in unique_flagged if Decimal(str(trade_by_id[tid].profit_loss or 0)) < 0),
        Decimal("0.00"),
    )

    total = len(trades)
    if total == 0:
        discipline_score = 100.0
    else:
        total_flags = sum(h["detected_count"] for h in habits_output)
        penalty = min(100.0, (len(unique_flagged) / total) * 60.0 + min(40.0, (total_flags / total) * 20.0))
        discipline_score = round(max(0.0, 100.0 - penalty), 1)

    return {
        "total_trades_audited": total,
        "total_flagged_trades": len(unique_flagged),
        "estimated_leak_cost": _r2(estimated_leak_cost),
        "discipline_score": discipline_score,
        "review_grade": _score_to_grade(discipline_score),
        "habits": habits_output,
    }
