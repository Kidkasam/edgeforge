from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional


@dataclass(frozen=True)
class InstrumentSpec:
    """Pricing, contract multiplier, and currency specification for a trading instrument."""

    pip_multiplier: Decimal
    contract_size: Decimal
    base_currency: str
    quote_currency: str
    is_jpy_quote: bool = False


_INDEX_KEYWORDS = ("US30", "NAS100", "GER30", "GER40", "SPX", "UK100", "NDX", "DAX", "US100", "US500")
_CRYPTO_KEYWORDS = ("BTC", "ETH", "SOL", "XRP")
_KNOWN_FIAT = ("USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF")


def _extract_currencies(pair: str) -> tuple[str, str]:
    clean = "".join(ch for ch in pair if ch.isalnum())
    if "XAU" in clean or "GOLD" in clean:
        return "XAU", "USD"
    if "XAG" in clean or "SILVER" in clean:
        return "XAG", "USD"
    if len(clean) == 6 and clean[:3] in _KNOWN_FIAT and clean[3:] in _KNOWN_FIAT:
        return clean[:3], clean[3:]
    for code in _KNOWN_FIAT:
        if clean.endswith(code) and len(clean) > len(code):
            return clean[: -len(code)], code
    return clean or "USD", "USD"


def get_instrument_spec(market_pair: str) -> InstrumentSpec:
    """Resolve instrument pip/contract specification and currency pair components."""
    pair = (market_pair or "").upper().strip()
    base, quote = _extract_currencies(pair)

    if "XAU" in pair or "GOLD" in pair:
        return InstrumentSpec(
            pip_multiplier=Decimal("10"),
            contract_size=Decimal("100"),
            base_currency="XAU",
            quote_currency="USD",
        )
    if "XAG" in pair or "SILVER" in pair:
        return InstrumentSpec(
            pip_multiplier=Decimal("100"),
            contract_size=Decimal("5000"),
            base_currency="XAG",
            quote_currency="USD",
        )
    if any(idx in pair for idx in _INDEX_KEYWORDS) or any(c in pair for c in _CRYPTO_KEYWORDS):
        return InstrumentSpec(
            pip_multiplier=Decimal("1"),
            contract_size=Decimal("1"),
            base_currency=base,
            quote_currency=quote,
        )
    if "JPY" in pair:
        return InstrumentSpec(
            pip_multiplier=Decimal("100"),
            contract_size=Decimal("100000"),
            base_currency=base,
            quote_currency="JPY",
            is_jpy_quote=True,
        )
    return InstrumentSpec(
        pip_multiplier=Decimal("10000"),
        contract_size=Decimal("100000"),
        base_currency=base,
        quote_currency=quote,
    )


@dataclass(frozen=True)
class TradeMetrics:
    pips: Decimal
    profit_loss: Decimal
    risk_reward: Decimal
    risk_amount: Decimal
    is_winner: bool
    outcome: str


def _to_dec(value) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def _round2_dec(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def requires_quote_conversion(market_pair: str, account_currency: str = "USD") -> bool:
    """Return True when quote->account FX rate cannot be derived solely from the pair price."""
    spec = get_instrument_spec(market_pair)
    acct = (account_currency or "USD").upper().strip()
    if spec.quote_currency == acct or spec.base_currency == acct:
        return False
    return True


def _resolve_conversion_rate(
    spec: InstrumentSpec,
    price: Decimal,
    account_currency: str,
    explicit_rate: Optional[Decimal],
) -> Decimal:
    acct = (account_currency or "USD").upper().strip()
    if explicit_rate is not None:
        if explicit_rate <= 0:
            raise ValueError("quote_to_account_rate must be greater than zero.")
        return explicit_rate

    if spec.quote_currency == acct:
        return Decimal("1")

    if spec.base_currency == acct:
        if price <= 0:
            raise ValueError("Trade price must be greater than zero for currency conversion.")
        return Decimal("1") / price

    raise ValueError(
        f"Cross pair {spec.base_currency}/{spec.quote_currency} requires quote_to_account_rate "
        f"or manual_pnl_override for {acct} account valuation."
    )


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
    account_currency: str = "USD",
    contract_size=None,
    quote_to_account_rate=None,
    manual_pnl_override=None,
) -> TradeMetrics:
    """Calculate Decimal pips, net PnL, planned risk:reward, dollar risk, and outcome."""
    spec = get_instrument_spec(market_pair)
    entry = _to_dec(entry_price)
    exit_p = _to_dec(exit_price)
    sl = _to_dec(stop_loss)
    tp = _to_dec(take_profit)
    lots = _to_dec(lot_size)
    comm = _to_dec(commission)
    swap = _to_dec(swap_fees)

    effective_contract_size = spec.contract_size
    if contract_size is not None and contract_size != "":
        parsed_contract = _to_dec(contract_size)
        if parsed_contract <= 0:
            raise ValueError("contract_size must be greater than zero.")
        effective_contract_size = parsed_contract

    explicit_rate: Optional[Decimal] = None
    if quote_to_account_rate is not None and quote_to_account_rate != "":
        explicit_rate = _to_dec(quote_to_account_rate)

    pips = abs(exit_p - entry) * spec.pip_multiplier
    price_diff = (exit_p - entry) if buy_sell == "BUY" else (entry - exit_p)

    if manual_pnl_override is not None and manual_pnl_override != "":
        net_pl = _round2_dec(_to_dec(manual_pnl_override))
        risk_rate = explicit_rate if (explicit_rate and explicit_rate > 0) else (
            Decimal("1") if spec.quote_currency == (account_currency or "USD").upper()
            else ((Decimal("1") / entry) if (spec.base_currency == (account_currency or "USD").upper() and entry > 0) else Decimal("1"))
        )
    else:
        pnl_rate = _resolve_conversion_rate(spec, exit_p, account_currency, explicit_rate)
        raw_quote_pl = price_diff * lots * effective_contract_size
        raw_pl = raw_quote_pl * pnl_rate
        net_pl = _round2_dec(raw_pl - comm - swap)
        risk_rate = _resolve_conversion_rate(spec, entry, account_currency, explicit_rate)

    if buy_sell == "BUY":
        risk_dist = abs(entry - sl)
        reward_dist = abs(tp - entry)
    else:
        risk_dist = abs(sl - entry)
        reward_dist = abs(entry - tp)

    risk_reward = _round2_dec(reward_dist / risk_dist) if risk_dist > 0 else Decimal("0.00")

    sl_distance = abs(entry - sl)
    raw_risk = sl_distance * lots * effective_contract_size * risk_rate

    if net_pl > Decimal("0.00"):
        outcome = "WIN"
        is_winner = True
    elif net_pl < Decimal("0.00"):
        outcome = "LOSS"
        is_winner = False
    else:
        outcome = "BE"
        is_winner = False

    return TradeMetrics(
        pips=_round2_dec(pips),
        profit_loss=net_pl,
        risk_reward=risk_reward,
        risk_amount=_round2_dec(raw_risk),
        is_winner=is_winner,
        outcome=outcome,
    )


@dataclass(frozen=True)
class ExcursionMetrics:
    realized_r: Optional[Decimal]
    mae_pips: Optional[Decimal]
    mfe_pips: Optional[Decimal]
    hold_duration_minutes: Optional[int]


def calculate_excursion_metrics(
    *,
    market_pair: str,
    buy_sell: str,
    entry_price,
    profit_loss,
    risk_amount,
    mae_price=None,
    mfe_price=None,
    executed_at=None,
    closed_at=None,
) -> ExcursionMetrics:
    """Compute realized R-multiple, MAE/MFE pip distances, and holding duration in minutes."""
    spec = get_instrument_spec(market_pair)
    entry = _to_dec(entry_price)
    pnl = _to_dec(profit_loss)
    risk = _to_dec(risk_amount)

    realized_r: Optional[Decimal] = None
    if risk > Decimal("0.00"):
        realized_r = _round2_dec(pnl / risk)

    mae_pips: Optional[Decimal] = None
    if mae_price is not None and mae_price != "":
        mae_val = _to_dec(mae_price)
        adverse_move = (entry - mae_val) if buy_sell == "BUY" else (mae_val - entry)
        mae_pips = _round2_dec(max(adverse_move, Decimal("0")) * spec.pip_multiplier)

    mfe_pips: Optional[Decimal] = None
    if mfe_price is not None and mfe_price != "":
        mfe_val = _to_dec(mfe_price)
        favorable_move = (mfe_val - entry) if buy_sell == "BUY" else (entry - mfe_val)
        mfe_pips = _round2_dec(max(favorable_move, Decimal("0")) * spec.pip_multiplier)

    hold_minutes: Optional[int] = None
    if executed_at is not None and closed_at is not None and closed_at >= executed_at:
        hold_minutes = int((closed_at - executed_at).total_seconds() // 60)

    return ExcursionMetrics(
        realized_r=realized_r,
        mae_pips=mae_pips,
        mfe_pips=mfe_pips,
        hold_duration_minutes=hold_minutes,
    )


def calculate_rule_adherence(rule_checks: Optional[dict]) -> Optional[Decimal]:
    """Return percentage (0..100) of checked playbook checklist items."""
    if not isinstance(rule_checks, dict) or not rule_checks:
        return None
    total = len(rule_checks)
    passed = sum(1 for v in rule_checks.values() if bool(v))
    return _round2_dec((Decimal(passed) / Decimal(total)) * Decimal("100"))
