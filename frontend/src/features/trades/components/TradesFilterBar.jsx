import React from 'react';
import { Search, X, RotateCcw } from 'lucide-react';

export default function TradesFilterBar({
    searchInput,
    onSearchChange,
    onClearSearch,
    filters,
    onFilterChange,
    onUpdateFilters,
    onReset,
    hasActiveFilters,
}) {
    const presets = [
        { label: 'All Executions', active: !filters.outcome && !filters.buy_sell, action: () => onUpdateFilters({ outcome: '', buy_sell: '' }) },
        { label: 'Winners Only', active: filters.outcome === 'WIN', action: () => onUpdateFilters({ outcome: 'WIN' }) },
        { label: 'Losses Only', active: filters.outcome === 'LOSS', action: () => onUpdateFilters({ outcome: 'LOSS' }) },
        { label: 'Longs (BUY)', active: filters.buy_sell === 'BUY', action: () => onUpdateFilters({ buy_sell: 'BUY' }) },
        { label: 'Shorts (SELL)', active: filters.buy_sell === 'SELL', action: () => onUpdateFilters({ buy_sell: 'SELL' }) },
    ];

    return (
        <>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '0.72rem', fontWeight: '800', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                    Quick View:
                </span>
                {presets.map((preset, i) => (
                    <button
                        key={i}
                        type="button"
                        onClick={preset.action}
                        style={{
                            padding: '0.28rem 0.75rem',
                            borderRadius: 'var(--radius-sm)',
                            fontSize: '0.74rem',
                            fontWeight: '700',
                            background: preset.active ? 'var(--primary-glow-subtle)' : 'var(--surface-50)',
                            color: preset.active ? 'var(--primary-light)' : 'var(--text-secondary)',
                            border: `1px solid ${preset.active ? 'var(--border-glow)' : 'var(--border-color)'}`,
                            cursor: 'pointer',
                            transition: 'all 0.2s ease',
                        }}
                    >
                        {preset.label}
                    </button>
                ))}
            </div>

            <div className="glass-card trades-filter-card">
                <div className="trades-search-wrap">
                    <Search size={16} className="trades-search-icon" />
                    <input
                        type="text"
                        name="search"
                        placeholder="Search pair, notes, or account..."
                        className="input-field trades-search-input"
                        value={searchInput}
                        onChange={(e) => onSearchChange(e.target.value)}
                    />
                    {searchInput && (
                        <button
                            onClick={onClearSearch}
                            className="trades-clear-btn"
                            aria-label="Clear search"
                        >
                            <X size={14} />
                        </button>
                    )}
                </div>

                <div className="trades-filter-group">
                    <select
                        name="buy_sell"
                        className="input-field trades-select"
                        value={filters.buy_sell}
                        onChange={onFilterChange}
                    >
                        <option value="">Direction: All</option>
                        <option value="BUY">BUY Only</option>
                        <option value="SELL">SELL Only</option>
                    </select>

                    <select
                        name="trading_session"
                        className="input-field trades-select"
                        value={filters.trading_session}
                        onChange={onFilterChange}
                    >
                        <option value="">Session: All</option>
                        <option value="ASIA">Asian</option>
                        <option value="LONDON">London</option>
                        <option value="NY">New York</option>
                    </select>

                    <select
                        name="outcome"
                        className="input-field trades-select"
                        value={filters.outcome}
                        onChange={onFilterChange}
                    >
                        <option value="">Outcome: All</option>
                        <option value="WIN">WIN</option>
                        <option value="LOSS">LOSS</option>
                        <option value="BE">BE (Breakeven)</option>
                    </select>

                    <input
                        type="date"
                        name="date_from"
                        className="input-field trades-select"
                        value={filters.date_from}
                        onChange={onFilterChange}
                        title="From Date"
                        aria-label="From Date"
                    />

                    <input
                        type="date"
                        name="date_to"
                        className="input-field trades-select"
                        value={filters.date_to}
                        onChange={onFilterChange}
                        title="To Date"
                        aria-label="To Date"
                    />

                    {hasActiveFilters && (
                        <button onClick={onReset} className="btn btn-secondary trades-reset-btn" title="Reset Filters">
                            <RotateCcw size={14} /> Reset
                        </button>
                    )}
                </div>
            </div>
        </>
    );
}
