import React from 'react';
import {
    ArrowUpDown, TrendingUp, TrendingDown, Image as ImageIcon,
    FileText, Edit3, Trash2, CheckCircle2, Plus
} from 'lucide-react';
import Loader from '../../../components/Loader';
import { AccountBadge, SessionBadge } from './Badges';

export default function TradesTable({
    trades,
    loading,
    selectedTradeIds,
    isAllPageSelected,
    isSomePageSelected,
    onToggleAll,
    onToggleOne,
    onToggleOrdering,
    expandedNoteTradeId,
    onToggleNote,
    onViewScreenshot,
    onEdit,
    onDelete,
    hasActiveFilters,
    onResetFilters,
    onOpenNewTrade,
}) {
    return (
        <div className="trades-table-scroll">
            <table className="trades-table">
                <thead>
                    <tr>
                        <th style={{ width: '44px', textAlign: 'center', padding: '1rem 0.5rem' }}>
                            <input
                                type="checkbox"
                                className="trade-checkbox"
                                checked={isAllPageSelected}
                                ref={(el) => { if (el) el.indeterminate = isSomePageSelected; }}
                                onChange={onToggleAll}
                                title={isAllPageSelected ? 'Deselect all on page' : 'Select all on page'}
                            />
                        </th>
                        <th onClick={() => onToggleOrdering('trade_date')} className="sortable-th">
                            <span>Date</span> <ArrowUpDown size={13} />
                        </th>
                        <th>Account</th>
                        <th>Pair</th>
                        <th>Side</th>
                        <th>Session</th>
                        <th onClick={() => onToggleOrdering('profit_loss')} className="sortable-th">
                            <span>PNL ($)</span> <ArrowUpDown size={13} />
                        </th>
                        <th>Pips</th>
                        <th>Risk:Reward</th>
                        <th>Status</th>
                        <th>Screenshot</th>
                        <th style={{ textAlign: 'right' }}>Actions</th>
                    </tr>
                </thead>
                <tbody>
                    {trades.map((trade) => {
                        const isWin = trade.outcome === 'WIN';
                        const isLoss = trade.outcome === 'LOSS';
                        const isBuy = trade.buy_sell === 'BUY';
                        const isPos = Number(trade.profit_loss) >= 0;
                        const isSelected = selectedTradeIds.includes(trade.id);

                        return (
                            <React.Fragment key={trade.id}>
                                <tr className={`trades-tr ${isSelected ? 'row-selected' : ''}`}>
                                    <td className="trades-td" style={{ textAlign: 'center', width: '44px', padding: '1rem 0.5rem' }}>
                                        <input
                                            type="checkbox"
                                            className="trade-checkbox"
                                            checked={isSelected}
                                            onChange={() => onToggleOne(trade.id)}
                                            onClick={(e) => e.stopPropagation()}
                                        />
                                    </td>
                                    <td className="trades-td font-tabular">
                                        {trade.trade_date
                                            ? new Date(trade.trade_date).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' })
                                            : '—'}
                                    </td>
                                    <td className="trades-td">
                                        <AccountBadge type={trade.account_type} name={trade.account_name} />
                                    </td>
                                    <td className="trades-td">
                                        <span className="trades-pair-text">{trade.market_pair}</span>
                                    </td>
                                    <td className="trades-td">
                                        <span className={`trades-side-badge ${isBuy ? 'badge-buy' : 'badge-sell'}`}>
                                            {isBuy ? <TrendingUp size={12} /> : <TrendingDown size={12} />}
                                            {trade.buy_sell}
                                        </span>
                                    </td>
                                    <td className="trades-td">
                                        {trade.trading_session ? (
                                            <SessionBadge session={trade.trading_session} />
                                        ) : (
                                            <span style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>—</span>
                                        )}
                                    </td>
                                    <td className="trades-td font-tabular">
                                        <span className={`trades-pnl-text ${isPos ? 'text-pos' : 'text-neg'}`}>
                                            {isPos ? '+' : ''}${Number(trade.profit_loss || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                                        </span>
                                    </td>
                                    <td className="trades-td font-tabular">
                                        <span style={{ color: 'var(--text-secondary)', fontWeight: '600' }}>
                                            {trade.pips != null ? `${trade.pips > 0 ? `+${trade.pips}` : trade.pips}` : '—'}
                                        </span>
                                    </td>
                                    <td className="trades-td font-tabular">
                                        <span style={{ color: 'var(--text-secondary)', fontWeight: '600' }}>
                                            {trade.risk_reward ? `${trade.risk_reward}R` : '—'}
                                        </span>
                                    </td>
                                    <td className="trades-td">
                                        <span className={`trades-outcome-badge ${isWin ? 'outcome-win' : isLoss ? 'outcome-loss' : 'outcome-be'}`}>
                                            {trade.outcome || 'BE'}
                                        </span>
                                    </td>
                                    <td className="trades-td">
                                        {trade.screenshot ? (
                                            <button
                                                onClick={() => onViewScreenshot(trade.screenshot)}
                                                className="trades-view-img-btn"
                                                title="Inspect Screenshot"
                                            >
                                                <ImageIcon size={14} /> View
                                            </button>
                                        ) : (
                                            <span style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>None</span>
                                        )}
                                    </td>
                                    <td className="trades-td" style={{ textAlign: 'right' }}>
                                        <div style={{ display: 'inline-flex', gap: '0.35rem' }}>
                                            {trade.reflection && (
                                                <button
                                                    onClick={() => onToggleNote(expandedNoteTradeId === trade.id ? null : trade.id)}
                                                    className="trades-action-icon-btn"
                                                    title="Read Trader Reflection"
                                                    style={{ color: expandedNoteTradeId === trade.id ? 'var(--primary-light)' : 'var(--text-muted)' }}
                                                >
                                                    <FileText size={15} />
                                                </button>
                                            )}
                                            <button
                                                onClick={() => onEdit(trade)}
                                                className="trades-action-icon-btn edit-btn"
                                                title="Edit Trade"
                                            >
                                                <Edit3 size={15} />
                                            </button>
                                            <button
                                                onClick={() => onDelete(trade)}
                                                className="trades-action-icon-btn delete-btn"
                                                title="Delete Trade"
                                            >
                                                <Trash2 size={15} />
                                            </button>
                                        </div>
                                    </td>
                                </tr>

                                {expandedNoteTradeId === trade.id && trade.reflection && (
                                    <tr style={{ background: 'var(--surface-100)', borderBottom: '1px solid var(--border-color)' }}>
                                        <td colSpan="12" style={{ padding: '0.85rem 1.5rem' }}>
                                            <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem', fontSize: '0.82rem' }}>
                                                <FileText size={16} color="var(--primary-light)" style={{ marginTop: '0.15rem', flexShrink: 0 }} />
                                                <div>
                                                    <span style={{ fontWeight: '800', color: 'var(--primary-light)', textTransform: 'uppercase', fontSize: '0.68rem', letterSpacing: '0.04em' }}>
                                                        Trader Reflection & Strategy Notes:
                                                    </span>
                                                    <p style={{ color: 'var(--text-primary)', marginTop: '0.2rem', whiteSpace: 'pre-wrap', lineHeight: '1.5' }}>
                                                        {trade.reflection}
                                                    </p>
                                                </div>
                                            </div>
                                        </td>
                                    </tr>
                                )}
                            </React.Fragment>
                        );
                    })}

                    {trades.length === 0 && !loading && (
                        <tr>
                            <td colSpan="12" style={{ padding: '4rem 1rem', textAlign: 'center' }}>
                                <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.75rem' }}>
                                    <CheckCircle2 size={36} style={{ color: 'var(--text-muted)', opacity: 0.5 }} />
                                    <p style={{ color: 'var(--text-secondary)', fontWeight: '600', fontSize: '0.95rem' }}>
                                        No trade records found matching your filters.
                                    </p>
                                    {hasActiveFilters ? (
                                        <button onClick={onResetFilters} className="btn btn-secondary" style={{ marginTop: '0.5rem', padding: '0.5rem 1rem' }}>
                                            Clear All Filters
                                        </button>
                                    ) : (
                                        <button onClick={onOpenNewTrade} className="btn btn-primary" style={{ marginTop: '0.5rem', padding: '0.5rem 1.25rem' }}>
                                            <Plus size={15} /> Add First Trade
                                        </button>
                                    )}
                                </div>
                            </td>
                        </tr>
                    )}

                    {loading && (
                        <tr>
                            <td colSpan="12">
                                <Loader text="Fetching Ledger Nodes" />
                            </td>
                        </tr>
                    )}
                </tbody>
            </table>
        </div>
    );
}
