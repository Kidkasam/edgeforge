import React, { useMemo, useState } from 'react';
import { AlertTriangle, CheckCircle2, SlidersHorizontal } from 'lucide-react';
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
    const dailyPct = Math.min(100, Math.max(0, Number(metrics.daily_loss_percent || 0)));
    const maxDrawdownLimit = Number(metrics.max_drawdown_limit || 5000);
    const maxDdPct = Math.min(100, Math.max(0, Number(metrics.max_drawdown_percent || 0)));
    const profitTarget = Number(metrics.profit_target || 5000);
    const targetPct = Math.min(100, Math.max(0, Number(metrics.profit_target_progress || 0)));
    const maxDrawdown = Number(metrics.max_drawdown || 0);
    const hasExtraRules =
        Number(metrics.consistency_target_pct || 0) > 0 ||
        Number(metrics.min_trading_days || 0) > 0 ||
        metrics.max_lot_size != null;

    const statusClass = isBreached ? 'text-neg' : isWarning ? 'text-amber' : 'text-pos';

    return (
        <>
            <section className={`dash-panel prop-guard ${isBreached ? 'is-breached' : isWarning ? 'is-warning' : ''}`}>
                <div className="prop-guard-header">
                    <div>
                        <div className="prop-guard-title-row">
                            <h2 className="dash-box-title">Risk Limits</h2>
                            <span className="prop-guard-scope">
                                · {accountName || metrics.account_name || 'All Accounts'}
                            </span>
                        </div>
                        <p className="dash-box-subtitle">
                            {metrics.timezone || 'America/New_York'}, {String(metrics.rollover_hour ?? 17).padStart(2, '0')}:00 rollover ·{' '}
                            {metrics.drawdown_mode === 'STATIC' ? 'Static' : 'Trailing'} drawdown
                        </p>
                    </div>

                    <div className="prop-guard-actions">
                        <span className={`prop-guard-status ${statusClass}`}>
                            {isBreached ? (
                                <>
                                    <AlertTriangle size={13} />
                                    <span>{metrics.is_daily_limit_breached ? 'Daily Limit Breached' : 'Max Drawdown Breached'}</span>
                                </>
                            ) : isWarning ? (
                                <>
                                    <AlertTriangle size={13} />
                                    <span>Drawdown Caution</span>
                                </>
                            ) : (
                                <>
                                    <CheckCircle2 size={13} />
                                    <span>100% Rule Compliant</span>
                                </>
                            )}
                        </span>
                        {activeAccountObj && (
                            <button
                                type="button"
                                onClick={() => setIsRuleModalOpen(true)}
                                className="btn btn-glass prop-guard-rules-btn"
                                title="Configure account drawdown and profit target limits"
                            >
                                <SlidersHorizontal size={12} />
                                <span>Rules</span>
                            </button>
                        )}
                    </div>
                </div>

                <div className="prop-guard-meters">
                    <div className="prop-meter-block">
                        <div className="prop-meter-top">
                            <span className="prop-meter-label">Daily loss buffer</span>
                            <span className={`prop-meter-delta font-tabular ${todayPnl >= 0 ? 'text-pos' : isWarning ? 'text-neg' : 'text-amber'}`}>
                                {todayPnl >= 0 ? `+$${todayPnl.toFixed(2)}` : `-$${Number(metrics.daily_loss_used || 0).toFixed(2)}`} today
                            </span>
                        </div>
                        <div className="prop-meter-values">
                            <span className="prop-meter-big font-tabular">
                                ${Number(metrics.daily_loss_remaining || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                            </span>
                            <span className="prop-meter-cap font-tabular">/ ${dailyLimit.toLocaleString()} limit</span>
                        </div>
                        <div className="prop-bar-track">
                            <div
                                className={`prop-bar-fill ${dailyPct > 70 ? 'fill-neg' : dailyPct > 30 ? 'fill-amber' : 'fill-pos'}`}
                                style={{ width: `${dailyPct}%` }}
                            />
                        </div>
                        <span className="prop-meter-foot">
                            {dailyPct}% used · {metrics.today_trades_count || 0} trades today
                        </span>
                    </div>

                    <div className="prop-meter-block">
                        <div className="prop-meter-top">
                            <span className="prop-meter-label">Max drawdown buffer</span>
                            <span className={`prop-meter-delta font-tabular ${maxDdPct > 60 ? 'text-neg' : 'text-pos'}`}>
                                {maxDrawdown > 0 ? `-$${maxDrawdown.toFixed(2)}` : '$0.00'} peak DD
                            </span>
                        </div>
                        <div className="prop-meter-values">
                            <span className="prop-meter-big font-tabular">
                                ${Number(metrics.max_drawdown_remaining || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                            </span>
                            <span className="prop-meter-cap font-tabular">/ ${maxDrawdownLimit.toLocaleString()} limit</span>
                        </div>
                        <div className="prop-bar-track">
                            <div
                                className={`prop-bar-fill ${maxDdPct > 70 ? 'fill-neg' : 'fill-primary'}`}
                                style={{ width: `${maxDdPct}%` }}
                            />
                        </div>
                        <span className="prop-meter-foot font-tabular">
                            {metrics.drawdown_mode === 'STATIC' ? 'Static balance floor' : `Peak equity $${Number(metrics.peak_equity || 0).toFixed(2)}`}
                        </span>
                    </div>

                    <div className="prop-meter-block">
                        <div className="prop-meter-top">
                            <span className="prop-meter-label">Profit target</span>
                            <span className="prop-meter-delta font-tabular">{targetPct}% complete</span>
                        </div>
                        <div className="prop-meter-values">
                            <span className={`prop-meter-big font-tabular ${currentEquity >= 0 ? 'text-pos' : 'text-neg'}`}>
                                {currentEquity >= 0 ? '+$' : '-$'}{Math.abs(currentEquity).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                            </span>
                            <span className="prop-meter-cap font-tabular">/ ${profitTarget.toLocaleString()} target</span>
                        </div>
                        <div className="prop-bar-track">
                            <div className="prop-bar-fill fill-primary" style={{ width: `${targetPct}%` }} />
                        </div>
                        <span className="prop-meter-foot font-tabular">
                            {targetPct >= 100
                                ? 'Target reached'
                                : `$${Number(metrics.profit_target_remaining || 0).toFixed(2)} remaining`}
                        </span>
                    </div>
                </div>

                {hasExtraRules && (
                    <div className="prop-guard-extra font-tabular">
                        {Number(metrics.consistency_target_pct || 0) > 0 && (
                            <span className={metrics.is_consistency_breached ? 'text-amber' : ''}>
                                Consistency {Number(metrics.best_day_pct_of_profit || 0).toFixed(1)}% / {Number(metrics.consistency_target_pct || 0).toFixed(0)}%
                            </span>
                        )}
                        {Number(metrics.min_trading_days || 0) > 0 && (
                            <span className={metrics.min_trading_days_met ? 'text-pos' : ''}>
                                Days {metrics.trading_days_count || 0} / {metrics.min_trading_days}
                            </span>
                        )}
                        {metrics.max_lot_size != null && (
                            <span className={metrics.is_lot_limit_breached ? 'text-neg' : ''}>
                                Max lot {Number(metrics.max_lot_used || 0).toFixed(2)} / {Number(metrics.max_lot_size).toFixed(2)}
                            </span>
                        )}
                    </div>
                )}
            </section>

            <AccountRuleModal
                isOpen={isRuleModalOpen}
                onClose={() => setIsRuleModalOpen(false)}
                account={activeAccountObj}
            />
        </>
    );
}
