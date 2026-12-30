import React from 'react';
import { Link } from 'react-router-dom';
import { ChevronRight, Plus } from 'lucide-react';
import { SessionBadge } from '../../trades/components/Badges';

export default function RecentExecutionsCard({ recentTrades = [], onOpenAddTrade }) {
    const rows = recentTrades.filter(Boolean).slice(0, 6);

    return (
        <section className="dash-panel dash-journal-card">
            <div className="dash-box-header dash-journal-header">
                <div>
                    <h2 className="dash-box-title">Recent Trades</h2>
                    <p className="dash-box-subtitle">Latest logged executions across selected accounts</p>
                </div>
                <Link to="/trades" className="btn btn-glass dash-action-btn">
                    View journal <ChevronRight size={14} />
                </Link>
            </div>

            {rows.length > 0 ? (
                <div className="dash-table-wrap">
                    <table className="dash-recent-table">
                        <thead>
                            <tr>
                                <th>Date</th>
                                <th>Pair</th>
                                <th>Side</th>
                                <th>Session</th>
                                <th className="th-numeric">Pips</th>
                                <th className="th-numeric">R:R</th>
                                <th className="th-numeric">P&amp;L</th>
                                <th>Outcome</th>
                            </tr>
                        </thead>
                        <tbody>
                            {rows.map((trade, tIdx) => {
                                const pnl = Number(trade.profit_loss || 0);
                                const pnlPos = pnl >= 0;
                                const isWin = trade.outcome === 'WIN' || pnl > 0;
                                const isLoss = trade.outcome === 'LOSS' || pnl < 0;
                                const isBuy = trade.buy_sell === 'BUY';

                                return (
                                    <tr key={trade.id || tIdx}>
                                        <td className="font-tabular dash-muted-cell">
                                            {trade.trade_date
                                                ? new Date(trade.trade_date).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
                                                : '—'}
                                        </td>
                                        <td className="dash-pair-cell">{trade.market_pair}</td>
                                        <td className={isBuy ? 'text-pos' : 'text-neg'}>{trade.buy_sell}</td>
                                        <td>
                                            {trade.trading_session ? <SessionBadge session={trade.trading_session} /> : '—'}
                                        </td>
                                        <td className="td-numeric">
                                            {trade.pips != null ? (Number(trade.pips) > 0 ? `+${trade.pips}` : trade.pips) : '—'}
                                        </td>
                                        <td className="td-numeric">
                                            {trade.risk_reward ? `${trade.risk_reward}R` : '—'}
                                        </td>
                                        <td className={`td-numeric ${pnlPos ? 'text-pos' : 'text-neg'}`}>
                                            {pnlPos ? '+$' : '-$'}{Math.abs(pnl).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                                        </td>
                                        <td className={isWin ? 'text-pos' : isLoss ? 'text-neg' : 'text-amber'}>
                                            {trade.outcome || (pnlPos ? 'WIN' : 'LOSS')}
                                        </td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    </table>
                </div>
            ) : (
                <div className="dash-empty-onboarding">
                    <h3 className="dash-empty-title">No trades recorded yet</h3>
                    <p className="dash-empty-text">
                        Log your first trade to calculate your equity curve, win rate, and prop risk limits.
                    </p>
                    <div className="mobile-actions-below dash-empty-actions">
                        <button
                            type="button"
                            onClick={() => onOpenAddTrade?.()}
                            className="btn btn-primary"
                        >
                            <Plus size={14} /> Log first trade
                        </button>
                        <Link to="/calendar" className="btn btn-glass">
                            Open calendar
                        </Link>
                    </div>
                </div>
            )}
        </section>
    );
}
