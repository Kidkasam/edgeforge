from decimal import Decimal
from django.db import transaction

from ..models import Trade


@transaction.atomic
def recalculate_trade_from_executions(trade: Trade) -> Trade:
    """
    Compute weighted average entry/exit price, total volume, commission, and timestamps
    from a trade's partial-fill TradeExecution child legs.
    """
    legs = list(trade.executions.order_by('executed_at', 'id'))
    if not legs:
        return trade

    entry_legs = [leg for leg in legs if leg.leg_type == 'ENTRY']
    exit_legs = [leg for leg in legs if leg.leg_type == 'EXIT']

    total_comm = sum((leg.commission for leg in legs), Decimal('0.00'))
    trade.commission = total_comm

    if entry_legs:
        entry_lots = sum((leg.lot_size for leg in entry_legs), Decimal('0.00'))
        if entry_lots > 0:
            weighted_entry = sum((leg.price * leg.lot_size for leg in entry_legs), Decimal('0.00')) / entry_lots
            trade.entry_price = weighted_entry.quantize(Decimal('0.000001'))
            trade.lot_size = entry_lots.quantize(Decimal('0.01'))
            trade.executed_at = entry_legs[0].executed_at
            trade.trade_date = entry_legs[0].executed_at.date()

    if exit_legs:
        exit_lots = sum((leg.lot_size for leg in exit_legs), Decimal('0.00'))
        if exit_lots > 0:
            weighted_exit = sum((leg.price * leg.lot_size for leg in exit_legs), Decimal('0.00')) / exit_lots
            trade.exit_price = weighted_exit.quantize(Decimal('0.000001'))
            trade.closed_at = exit_legs[-1].executed_at

    trade.save()
    return trade
