import React from 'react';

export default function TradesSummaryStrip({ summary }) {
    return (
        <div className="trades-summary-strip">
            <div className="trades-summary-card">
                <span className="trades-summary-label">Total Logged Trades</span>
                <span className="trades-summary-value font-tabular">{summary.count}</span>
            </div>
            <div className="trades-summary-card">
                <span className="trades-summary-label">Page Net PnL</span>
                <span className={`trades-summary-value font-tabular ${summary.totalPnl >= 0 ? 'text-pos' : 'text-neg'}`}>
                    {summary.totalPnl >= 0 ? '+' : ''}${summary.totalPnl.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                </span>
            </div>
            <div className="trades-summary-card">
                <span className="trades-summary-label">Page Win Rate</span>
                <span className="trades-summary-value font-tabular">{summary.winRate}%</span>
            </div>
            <div className="trades-summary-card">
                <span className="trades-summary-label">Page Pips</span>
                <span className="trades-summary-value font-tabular">
                    {summary.totalPips > 0 ? `+${summary.totalPips}` : summary.totalPips}
                </span>
            </div>
        </div>
    );
}
