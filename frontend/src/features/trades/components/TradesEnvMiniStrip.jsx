import React from 'react';
import { useAccount } from '../../../hooks/useAccount';
import { getAccountConfig } from '../../../constants/accounts';

export default function TradesEnvMiniStrip() {
    const {
        selectedAccountType,
        selectedAccountName,
        accountsSummary,
        setSelectedAccountType,
        setSelectedAccountName,
    } = useAccount();

    if (!accountsSummary.some((a) => a.trades_count > 0)) return null;

    const activeItem = accountsSummary.find((a) => a.account_type === selectedAccountType);
    const hasSubAccounts = selectedAccountType !== 'ALL' && activeItem?.sub_accounts?.length > 0;

    return (
        <div
            style={{
                display: 'flex',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: '0.65rem',
                marginBottom: '1rem',
                padding: '0.65rem 1rem',
                background: 'var(--surface-50)',
                border: '1px solid var(--border-color)',
                borderRadius: 'var(--radius-sm)',
            }}
        >
            <span style={{ fontSize: '0.72rem', fontWeight: '800', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                {hasSubAccounts ? `${activeItem?.label} Firms:` : 'Environment Stats:'}
            </span>

            {hasSubAccounts && (() => {
                const cfg = getAccountConfig(activeItem.account_type);
                const isTogetherSelected = selectedAccountName === 'ALL';
                const isPos = Number(activeItem.total_pnl) >= 0;
                return (
                    <button
                        type="button"
                        onClick={() => setSelectedAccountName('ALL')}
                        style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '0.45rem',
                            padding: '0.25rem 0.65rem',
                            borderRadius: '6px',
                            fontSize: '0.74rem',
                            fontWeight: '700',
                            background: isTogetherSelected ? `${cfg.color}22` : 'var(--surface-100)',
                            border: `1px solid ${isTogetherSelected ? cfg.color : 'var(--border-color)'}`,
                            color: 'var(--text-primary)',
                            cursor: 'pointer',
                        }}
                    >
                        <span style={{ color: cfg.color }}>All {activeItem.label} (Together):</span>
                        <span className={`font-tabular ${isPos ? 'text-pos' : 'text-neg'}`}>
                            {isPos ? '+' : ''}${Number(activeItem.total_pnl || 0).toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}
                        </span>
                        <span style={{ opacity: 0.6, fontSize: '0.68rem' }}>({activeItem.win_rate}%)</span>
                    </button>
                );
            })()}

            {hasSubAccounts && activeItem.sub_accounts.map((sub) => {
                const isSubSelected = selectedAccountName === sub.name;
                const isPos = Number(sub.total_pnl) >= 0;
                const cfg = getAccountConfig(selectedAccountType);
                return (
                    <button
                        key={sub.name}
                        type="button"
                        onClick={() => setSelectedAccountName(isSubSelected ? 'ALL' : sub.name)}
                        style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '0.45rem',
                            padding: '0.25rem 0.65rem',
                            borderRadius: '6px',
                            fontSize: '0.74rem',
                            fontWeight: '700',
                            background: isSubSelected ? `${cfg.color}33` : 'var(--surface-200)',
                            border: `1px solid ${isSubSelected ? cfg.color : 'var(--border-color)'}`,
                            color: 'var(--text-primary)',
                            cursor: 'pointer',
                        }}
                    >
                        <span>{sub.name}:</span>
                        <span className={`font-tabular ${isPos ? 'text-pos' : 'text-neg'}`}>
                            {isPos ? '+' : ''}${Number(sub.total_pnl || 0).toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}
                        </span>
                        <span style={{ opacity: 0.6, fontSize: '0.68rem' }}>({sub.win_rate}%)</span>
                    </button>
                );
            })}

            {!hasSubAccounts && accountsSummary.map((acc) => {
                if (acc.trades_count === 0) return null;
                const isPos = Number(acc.total_pnl) >= 0;
                const cfg = getAccountConfig(acc.account_type);
                const isSelected = selectedAccountType === acc.account_type && selectedAccountName === 'ALL';
                return (
                    <button
                        key={acc.account_type}
                        type="button"
                        onClick={() => {
                            setSelectedAccountType(isSelected ? 'ALL' : acc.account_type);
                            setSelectedAccountName('ALL');
                        }}
                        style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '0.45rem',
                            padding: '0.25rem 0.65rem',
                            borderRadius: '6px',
                            fontSize: '0.74rem',
                            fontWeight: '700',
                            background: isSelected ? `${cfg.color}22` : 'var(--surface-100)',
                            border: `1px solid ${isSelected ? cfg.color : 'var(--border-color)'}`,
                            color: 'var(--text-primary)',
                            cursor: 'pointer',
                        }}
                    >
                        <span style={{ color: cfg.color }}>{acc.label}:</span>
                        <span className={`font-tabular ${isPos ? 'text-pos' : 'text-neg'}`}>
                            {isPos ? '+' : ''}${Number(acc.total_pnl || 0).toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}
                        </span>
                        <span style={{ opacity: 0.6, fontSize: '0.68rem' }}>({acc.win_rate}%)</span>
                    </button>
                );
            })}
        </div>
    );
}
