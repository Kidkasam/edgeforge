import React, { useMemo, useState } from 'react';
import { Shield, AlertTriangle, CheckCircle2, SlidersHorizontal } from 'lucide-react';
import { useAccount } from '../hooks/useAccount';
import { usePropRisk } from '../features/prop-risk/hooks/usePropRisk';
import { useAccountsList } from '../features/accounts/hooks/useAccounts';
import AccountRuleModal from '../features/accounts/components/AccountRuleModal';

/** @param {{ accountName?: string; riskOverride?: import('../schemas/api').RiskStatusData | null }} props */
export default function PropRiskGuard({ accountName = '', riskOverride = null }) {
    const { accountParams, selectedAccountType, selectedAccountName } = useAccount();
    const { data: queriedRisk } = usePropRisk(accountParams, !riskOverride);
    const risk = riskOverride || queriedRisk;
    const { data: accounts = [] } = useAccountsList();
    const [isRuleModalOpen, setIsRuleModalOpen] = useState(false);

    const activeAccountObj = useMemo(() => {
        if (!Array.isArray(accounts) || accounts.length === 0) return null;
        if (selectedAccountName && selectedAccountName !== 'ALL') {
            return accounts.find(
                (a) =>
                    a.name?.toLowerCase() === selectedAccountName.toLowerCase() &&
                    (selectedAccountType === 'ALL' || a.account_type === selectedAccountType)
            ) || null;
        }
        if (accounts.length === 1) return accounts[0];
        return null;
    }, [accounts, selectedAccountType, selectedAccountName]);

    const metrics = risk || {
        today_pnl: 0,
        today_trades_count: 0,
        daily_loss_limit: 2500,
        daily_loss_used: 0,
        daily_loss_remaining: 2500,
        daily_loss_percent: 0,
        max_drawdown_limit: 5000,
        max_drawdown: 0,
        max_drawdown_remaining: 5000,
        max_drawdown_percent: 0,
        peak_equity: 0,
        current_equity: 0,
        profit_target: 5000,
        profit_target_progress: 0,
        profit_target_remaining: 5000,
        drawdown_mode: 'TRAILING',
        is_daily_limit_breached: false,
        is_max_drawdown_breached: false,
        is_warning: false,
        compliance_status: 'COMPLIANT',
    };

    const isBreached = metrics.is_daily_limit_breached || metrics.is_max_drawdown_breached;
    const isWarning = metrics.is_warning;
    const todayPnl = Number(metrics.today_pnl || 0);
    const currentEquity = Number(metrics.current_equity || 0);
    const dailyLimit = Number(metrics.daily_loss_limit || 2500);
    const maxDrawdownLimit = Number(metrics.max_drawdown_limit || 5000);
    const profitTarget = Number(metrics.profit_target || 5000);
    const maxDrawdown = Number(metrics.max_drawdown || 0);

    return (
        <>
            <div
                className="prop-risk-guard-card glass-card"
                style={{
                    background: 'linear-gradient(135deg, var(--surface-50) 0%, rgba(99, 102, 241, 0.04) 100%)',
                    border: isBreached
                        ? '1px solid rgba(244, 63, 94, 0.5)'
                        : isWarning
                            ? '1px solid rgba(245, 158, 11, 0.4)'
                            : '1px solid var(--border-bright)',
                    padding: '1.25rem 1.5rem',
                    borderRadius: 'var(--radius-xl)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '1rem',
                    position: 'relative',
                    overflow: 'hidden',
                }}
            >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                        <div
                            style={{
                                width: '36px',
                                height: '36px',
                                borderRadius: 'var(--radius-sm)',
                                background: isBreached ? 'rgba(244, 63, 94, 0.15)' : 'rgba(99, 102, 241, 0.15)',
                                border: `1px solid ${isBreached ? 'rgba(244, 63, 94, 0.3)' : 'rgba(99, 102, 241, 0.3)'}`,
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                color: isBreached ? 'var(--danger)' : 'var(--primary-light)',
                            }}
                        >
                            <Shield size={18} />
                        </div>
                        <div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                                <h3 style={{ fontSize: '1rem', fontWeight: '800', color: 'var(--text-primary)', margin: 0 }}>
                                    Prop Firm Risk & Drawdown Guard
                                </h3>
                                <span
                                    style={{
                                        fontSize: '0.66rem',
                                        fontWeight: '800',
                                        padding: '0.15rem 0.45rem',
                                        borderRadius: '4px',
                                        background: 'rgba(168, 85, 247, 0.15)',
                                        color: '#c084fc',
                                        border: '1px solid rgba(168, 85, 247, 0.25)',
                                        textTransform: 'uppercase',
                                    }}
                                >
                                    {accountName || metrics.account_name || 'Institutional Rule Engine'}
                                </span>
                            </div>
                            <p style={{ fontSize: '0.74rem', color: 'var(--text-muted)', margin: 0 }}>
                                Server-verified compliance for Daily Loss ({metrics.timezone || 'America/New_York'}, {String(metrics.rollover_hour ?? 17).padStart(2, '0')}:00 rollover), {metrics.drawdown_mode === 'STATIC' ? 'Static' : 'Trailing'} Drawdown & Target Progression
                            </p>
                        </div>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                        {activeAccountObj && (
                            <button
                                type="button"
                                onClick={() => setIsRuleModalOpen(true)}
                                className="btn btn-glass"
                                style={{ padding: '0.35rem 0.75rem', fontSize: '0.74rem', gap: '0.35rem' }}
                                title="Configure account drawdown & profit target limits"
                            >
                                <SlidersHorizontal size={12} />
                                <span>Rules</span>
                            </button>
                        )}
                        <span
                            style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '0.4rem',
                                padding: '0.25rem 0.65rem',
                                borderRadius: 'var(--radius-sm)',
                                fontSize: '0.72rem',
                                fontWeight: '800',
                                letterSpacing: '0.04em',
                                textTransform: 'uppercase',
                                background: isBreached
                                    ? 'rgba(244, 63, 94, 0.15)'
                                    : isWarning
                                        ? 'rgba(245, 158, 11, 0.15)'
                                        : 'rgba(16, 185, 129, 0.12)',
                                color: isBreached ? 'var(--danger)' : isWarning ? 'var(--warning)' : 'var(--success)',
                                border: `1px solid ${isBreached ? 'rgba(244, 63, 94, 0.3)' : isWarning ? 'rgba(245, 158, 11, 0.3)' : 'rgba(16, 185, 129, 0.25)'}`,
                            }}
                        >
                            {isBreached ? (
                                <>
                                    <AlertTriangle size={12} />
                                    <span>{metrics.is_daily_limit_breached ? 'Daily Limit Breached' : 'Max Drawdown Breached'}</span>
                                </>
                            ) : isWarning ? (
                                <>
                                    <AlertTriangle size={12} />
                                    <span>Drawdown Caution</span>
                                </>
                            ) : (
                                <>
                                    <CheckCircle2 size={12} />
                                    <span>100% Rule Compliant</span>
                                </>
                            )}
                        </span>
                    </div>
                </div>

                <div
                    style={{
                        display: 'grid',
                        gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
                        gap: '1rem',
                        marginTop: '0.25rem',
                    }}
                >
                    <div
                        style={{
                            padding: '0.9rem 1.1rem',
                            background: 'var(--surface-100)',
                            border: '1px solid var(--border-color)',
                            borderRadius: 'var(--radius-md)',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '0.45rem',
                        }}
                    >
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span style={{ fontSize: '0.7rem', fontWeight: '800', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                                Today's Loss Buffer
                            </span>
                            <span
                                style={{
                                    fontSize: '0.68rem',
                                    fontWeight: '700',
                                    color: todayPnl >= 0 ? 'var(--success)' : isWarning ? 'var(--danger)' : 'var(--warning)',
                                    fontFamily: "'JetBrains Mono', monospace",
                                }}
                            >
                                {todayPnl >= 0 ? `+${todayPnl.toFixed(2)}` : `-${Number(metrics.daily_loss_used || 0).toFixed(2)}`} Today
                            </span>
                        </div>

                        <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.4rem' }}>
                            <span style={{ fontSize: '1.25rem', fontWeight: '900', color: 'var(--text-primary)' }} className="font-tabular">
                                ${Number(metrics.daily_loss_remaining || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                            </span>
                            <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                                / ${dailyLimit.toLocaleString()} Max Limit
                            </span>
                        </div>

                        <div style={{ height: '6px', width: '100%', background: 'var(--surface-200)', borderRadius: '2px', overflow: 'hidden' }}>
                            <div
                                style={{
                                    height: '100%',
                                    width: `${metrics.daily_loss_percent || 0}%`,
                                    background: metrics.daily_loss_percent > 70 ? 'var(--danger)' : metrics.daily_loss_percent > 30 ? 'var(--warning)' : 'var(--success)',
                                    borderRadius: '2px',
                                    transition: 'width 0.4s ease',
                                }}
                            />
                        </div>
                        <span style={{ fontSize: '0.66rem', color: 'var(--text-secondary)' }}>
                            {metrics.daily_loss_percent || 0}% daily allowance consumed ({metrics.today_trades_count || 0} trades today)
                        </span>
                    </div>

                    <div
                        style={{
                            padding: '0.9rem 1.1rem',
                            background: 'var(--surface-100)',
                            border: '1px solid var(--border-color)',
                            borderRadius: 'var(--radius-md)',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '0.45rem',
                        }}
                    >
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span style={{ fontSize: '0.7rem', fontWeight: '800', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                                Max Overall Drawdown
                            </span>
                            <span
                                style={{
                                    fontSize: '0.68rem',
                                    fontWeight: '700',
                                    color: metrics.max_drawdown_percent > 60 ? 'var(--danger)' : 'var(--success)',
                                    fontFamily: "'JetBrains Mono', monospace",
                                }}
                            >
                                {maxDrawdown > 0 ? `-$${maxDrawdown.toFixed(2)}` : '$0.00'} Peak DD
                            </span>
                        </div>

                        <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.4rem' }}>
                            <span style={{ fontSize: '1.25rem', fontWeight: '900', color: 'var(--text-primary)' }} className="font-tabular">
                                ${Number(metrics.max_drawdown_remaining || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                            </span>
                            <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                                / ${maxDrawdownLimit.toLocaleString()} Buffer
                            </span>
                        </div>

                        <div style={{ height: '6px', width: '100%', background: 'var(--surface-200)', borderRadius: '2px', overflow: 'hidden' }}>
                            <div
                                style={{
                                    height: '100%',
                                    width: `${metrics.max_drawdown_percent || 0}%`,
                                    background: metrics.max_drawdown_percent > 70 ? 'var(--danger)' : 'var(--accent)',
                                    borderRadius: '2px',
                                    transition: 'width 0.4s ease',
                                }}
                            />
                        </div>
                        <span style={{ fontSize: '0.66rem', color: 'var(--text-secondary)' }}>
                            {metrics.drawdown_mode === 'STATIC' ? 'Static balance floor' : `Trailing from peak equity $${Number(metrics.peak_equity || 0).toFixed(2)}`}
                        </span>
                    </div>

                    <div
                        style={{
                            padding: '0.9rem 1.1rem',
                            background: 'var(--surface-100)',
                            border: '1px solid var(--border-color)',
                            borderRadius: 'var(--radius-md)',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '0.45rem',
                        }}
                    >
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span style={{ fontSize: '0.7rem', fontWeight: '800', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                                Evaluation Target
                            </span>
                            <span
                                style={{
                                    fontSize: '0.68rem',
                                    fontWeight: '700',
                                    color: 'var(--primary-light)',
                                    fontFamily: "'JetBrains Mono', monospace",
                                }}
                            >
                                {metrics.profit_target_progress || 0}% Accomplished
                            </span>
                        </div>

                        <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.4rem' }}>
                            <span style={{ fontSize: '1.25rem', fontWeight: '900', color: currentEquity >= 0 ? 'var(--success)' : 'var(--danger)' }} className="font-tabular">
                                {currentEquity >= 0 ? '+' : ''}${currentEquity.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                            </span>
                            <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                                / ${profitTarget.toLocaleString()} Target
                            </span>
                        </div>

                        <div style={{ height: '6px', width: '100%', background: 'var(--surface-200)', borderRadius: '2px', overflow: 'hidden' }}>
                            <div
                                style={{
                                    height: '100%',
                                    width: `${metrics.profit_target_progress || 0}%`,
                                    background: 'linear-gradient(90deg, var(--primary), var(--accent))',
                                    borderRadius: '2px',
                                    transition: 'width 0.4s ease',
                                }}
                            />
                        </div>
                        <span style={{ fontSize: '0.66rem', color: 'var(--text-secondary)' }}>
                            {(metrics.profit_target_progress || 0) >= 100
                                ? 'Target achieved! Ready for funding phase.'
                                : `$${Number(metrics.profit_target_remaining || 0).toFixed(2)} remaining to pass`}
                        </span>
                    </div>
                </div>

                {(Number(metrics.consistency_target_pct || 0) > 0 || Number(metrics.min_trading_days || 0) > 0 || metrics.max_lot_size != null) && (
                    <div
                        style={{
                            display: 'flex',
                            flexWrap: 'wrap',
                            gap: '0.75rem',
                            paddingTop: '0.6rem',
                            borderTop: '1px solid var(--border-color)',
                            fontSize: '0.74rem',
                            color: 'var(--text-secondary)',
                        }}
                    >
                        {Number(metrics.consistency_target_pct || 0) > 0 && (
                            <span className="font-tabular" style={{ color: metrics.is_consistency_breached ? 'var(--warning)' : 'var(--text-secondary)', fontWeight: 700 }}>
                                Consistency: best day {Number(metrics.best_day_pct_of_profit || 0).toFixed(1)}% / max {Number(metrics.consistency_target_pct || 0).toFixed(0)}%
                            </span>
                        )}
                        {Number(metrics.min_trading_days || 0) > 0 && (
                            <span className="font-tabular" style={{ color: metrics.min_trading_days_met ? 'var(--success)' : 'var(--text-secondary)', fontWeight: 700 }}>
                                Trading Days: {metrics.trading_days_count || 0} / {metrics.min_trading_days}
                            </span>
                        )}
                        {metrics.max_lot_size != null && (
                            <span className="font-tabular" style={{ color: metrics.is_lot_limit_breached ? 'var(--danger)' : 'var(--text-secondary)', fontWeight: 700 }}>
                                Max Lot: {Number(metrics.max_lot_used || 0).toFixed(2)} / {Number(metrics.max_lot_size).toFixed(2)}
                            </span>
                        )}
                    </div>
                )}
            </div>

            <AccountRuleModal
                isOpen={isRuleModalOpen}
                onClose={() => setIsRuleModalOpen(false)}
                account={activeAccountObj}
            />
        </>
    );
}
