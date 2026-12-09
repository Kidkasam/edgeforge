from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional


@dataclass(frozen=True)
class InstrumentSpec:
    """Pricing and pip specification for a trading instrument."""
    pip_multiplier: Decimal
    pip_value_per_lot: Decimal
    contract_size: Optional[Decimal] = None
    is_jpy_quote: bool = False


_INDEX_KEYWORDS = ("US30", "NAS100", "GER30", "GER40", "SPX", "UK100", "NDX", "DAX", "US100", "US500")
_CRYPTO_KEYWORDS = ("BTC", "ETH", "SOL", "XRP")


def get_instrument_spec(market_pair: str) -> InstrumentSpec:
    """Resolve instrument pip/contract specification from market pair symbol."""
    pair = (market_pair or "").upper().strip()

    if "JPY" in pair:
        return InstrumentSpec(
            pip_multiplier=Decimal("100"),
            pip_value_per_lot=Decimal("1000"),
            contract_size=Decimal("100000"),
            is_jpy_quote=True,
        )
    if "XAU" in pair or "GOLD" in pair:
        return InstrumentSpec(
            pip_multiplier=Decimal("10"),
            pip_value_per_lot=Decimal("1000"),
            contract_size=Decimal("100"),
        )
    if "XAG" in pair or "SILVER" in pair:
        return InstrumentSpec(
            pip_multiplier=Decimal("100"),
            pip_value_per_lot=Decimal("5000"),
            contract_size=Decimal("5000"),
        )
    if any(idx in pair for idx in _INDEX_KEYWORDS) or any(c in pair for c in _CRYPTO_KEYWORDS):
        return InstrumentSpec(
            pip_multiplier=Decimal("1"),
            pip_value_per_lot=Decimal("1"),
        )
    return InstrumentSpec(
        pip_multiplier=Decimal("10000"),
        pip_value_per_lot=Decimal("10"),
    )


@dataclass(frozen=True)
class TradeMetrics:
    pips: float
    profit_loss: float
    risk_reward: float
    risk_amount: float
    is_winner: bool
    outcome: str


def _to_dec(value) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def _round2(val: Decimal) -> float:
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def calculate_trade_metrics(
    *,
    market_pair: str,
    buy_sell: str,
    entry_price,
    exit_price,
    stop_loss,
    take_profit,
    lot_size,
    commission=0,
    swap_fees=0,
) -> TradeMetrics:
    """Calculate pips, net PnL, planned risk:reward, dollar risk, and outcome."""
    spec = get_instrument_spec(market_pair)
    entry = _to_dec(entry_price)
    exit_p = _to_dec(exit_price)
    sl = _to_dec(stop_loss)
    tp = _to_dec(take_profit)
    lots = _to_dec(lot_size)
    comm = _to_dec(commission)
    swap = _to_dec(swap_fees)

    pips = abs(exit_p - entry) * spec.pip_multiplier
    price_diff = (exit_p - entry) if buy_sell == "BUY" else (entry - exit_p)
    pips_gained = price_diff * spec.pip_multiplier

    if spec.is_jpy_quote and spec.contract_size is not None:
        raw_pl = (price_diff * lots * spec.contract_size / exit_p) if exit_p != 0 else Decimal("0")
    elif spec.contract_size is not None:
        raw_pl = price_diff * lots * spec.contract_size
    else:
        raw_pl = pips_gained * spec.pip_value_per_lot * lots

    net_pl = _round2(raw_pl - comm - swap)

    if buy_sell == "BUY":
        risk_dist = abs(entry - sl)
        reward_dist = abs(tp - entry)
    else:
        risk_dist = abs(sl - entry)
        reward_dist = abs(entry - tp)

    risk_reward = _round2(reward_dist / risk_dist) if risk_dist > 0 else 0.0

    sl_distance = abs(entry - sl)
    sl_pips = sl_distance * spec.pip_multiplier
    if spec.is_jpy_quote and spec.contract_size is not None:
        raw_risk = (sl_distance * lots * spec.contract_size / entry) if entry != 0 else Decimal("0")
    elif spec.contract_size is not None:
        raw_risk = sl_distance * lots * spec.contract_size
    else:
        raw_risk = sl_pips * spec.pip_value_per_lot * lots

    if net_pl > 0:
        outcome = "WIN"
        is_winner = True
    elif net_pl < 0:
        outcome = "LOSS"
        is_winner = False
    else:
        outcome = "BE"
        is_winner = False

    return TradeMetrics(
        pips=_round2(pips),
        profit_loss=net_pl,
        risk_reward=risk_reward,
        risk_amount=_round2(raw_risk),
        is_winner=is_winner,
        outcome=outcome,
    )
