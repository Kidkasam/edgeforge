function sanitizeCsvCell(value) {
    if (value === null || value === undefined) {
        return '""';
    }
    const raw = String(value);
    const neutralized = /^[=+\-@\t\r]/.test(raw) ? `'${raw}` : raw;
    return `"${neutralized.replace(/"/g, '""')}"`;
}

export function exportTradesToCSV(trades) {
    if (!trades || trades.length === 0) {
        return false;
    }

    const headers = [
        'ID', 'Date', 'Pair', 'Direction', 'Lot Size', 'Entry Price', 'Exit Price',
        'Stop Loss', 'Take Profit', 'Pips', 'Net PnL', 'Outcome', 'Session',
        'Account Type', 'Account Name', 'Commission', 'Swap Fees', 'Reflection',
    ];

    const rows = trades.map((t) => [
        t.id,
        t.trade_date ? (typeof t.trade_date === 'string' ? t.trade_date.split('T')[0] : t.trade_date) : '',
        t.market_pair || '',
        t.buy_sell || '',
        t.lot_size || '',
        t.entry_price || '',
        t.exit_price || '',
        t.stop_loss || '',
        t.take_profit || '',
        t.pips || '',
        t.profit_loss || '',
        t.outcome || '',
        t.trading_session || '',
        t.account_type || '',
        t.account_name || '',
        t.commission ?? 0,
        t.swap_fees ?? 0,
        t.reflection || '',
    ]);

    const csvContent = [
        headers.map(sanitizeCsvCell).join(','),
        ...rows.map((r) => r.map(sanitizeCsvCell).join(',')),
    ].join('\r\n');

    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.setAttribute('href', url);
    link.setAttribute('download', `EdgeForge_Trade_Ledger_${new Date().toISOString().split('T')[0]}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
    return true;
}
