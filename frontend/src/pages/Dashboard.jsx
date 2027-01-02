import React, { useMemo, useState } from 'react';
import { AlertTriangle, Plus, RefreshCw } from 'lucide-react';
import { DashboardSkeleton } from '../components/Skeleton';
import AccountSwitcher from '../components/AccountSwitcher';
import PropRiskGuard from '../components/PropRiskGuard';
import { useAccount } from '../hooks/useAccount';
import { useDashboardAnalytics } from '../features/analytics/hooks/useDashboardAnalytics';
import KpiGrid from '../features/analytics/components/KpiGrid';
import EquityCurveCard from '../features/analytics/components/EquityCurveCard';
import OutcomeMatrixCard from '../features/analytics/components/OutcomeMatrixCard';
import SessionEdgeCard from '../features/analytics/components/SessionEdgeCard';
import PairLeaderboardCard from '../features/analytics/components/PairLeaderboardCard';
import RecentExecutionsCard from '../features/analytics/components/RecentExecutionsCard';
import '../features/analytics/Dashboard.css';

export default function Dashboard({ onOpenAddTrade }) {
    const [activeChartTab, setActiveChartTab] = useState('cumulative');
    const [chartTimeframe, setChartTimeframe] = useState('ALL');
    const { selectedAccountType, selectedAccountName, accountParams } = useAccount();

    const {
        overview,
        stats,
        equityData,
        riskStatus,
        recentTrades,
        isLoading,
        isRefreshing,
        error,
        refetchAll,
    } = useDashboardAnalytics(accountParams, chartTimeframe);

    const winLossCounts = useMemo(() => {
        const wins = Number(overview?.wins || 0);
        const losses = Number(overview?.losses || 0);
        const be = Number(overview?.be || 0);
        const total = wins + losses + be;
        return {
            wins,
            losses,
            be,
            total: total || 1,
            winPct: total ? Math.round((wins / total) * 100) : 0,
            lossPct: total ? Math.round((losses / total) * 100) : 0,
            bePct: total ? Math.round((be / total) * 100) : 0,
        };
    }, [overview]);

    const streakInfo = overview?.streak || { type: 'none', count: 0 };

    if (isLoading) return <DashboardSkeleton />;

    if (error && !overview && !stats) {
        const status = error?.response?.status;
        const isForbidden = status === 403;
        const isServerError = typeof status === 'number' && status >= 500 && status <= 599;
        const isNetworkError = !error?.response;
        const requestId = error?.response?.headers?.['x-request-id']
            || error?.response?.headers?.['X-Request-ID']
            || error?.response?.data?.request_id
            || '';

        let errorTitle = 'Unable to load analytics';
        let errorText = 'Please try again in a moment.';
        if (isForbidden) {
            errorTitle = 'Access restricted';
            errorText = error?.response?.data?.detail || 'You do not have permission to view analytics for this account.';
        } else if (isServerError) {
            errorTitle = 'Server error loading analytics';
            errorText = error?.response?.data?.error || 'The API returned an unexpected server error. Please retry shortly.';
        } else if (isNetworkError) {
            errorTitle = 'Unable to reach the API server';
            errorText = 'The server did not respond. Check your network or try again once the API is awake.';
        }

        return (
            <div className="dash-container dash-error-wrap">
                <div className="dash-error-card">
                    <AlertTriangle size={22} className="dash-error-icon" />
                    <h1 className="dash-error-title">{errorTitle}</h1>
                    <p className="dash-error-text">{errorText}</p>
                    {isServerError && requestId ? (
                        <p className="dash-error-ref">Reference ID: {requestId}</p>
                    ) : null}
                    <button
                        type="button"
                        onClick={() => refetchAll()}
                        className="btn btn-primary dash-error-btn"
                    >
                        <RefreshCw size={14} /> Retry
                    </button>
                </div>
            </div>
        );
    }

    const activeAccountLabel = selectedAccountName !== 'ALL'
        ? selectedAccountName
        : selectedAccountType !== 'ALL'
            ? selectedAccountType
            : 'All Accounts';

    return (
        <div className="dash-container">
            <div className="dash-top-bar">
                <div>
                    <h1 className="dash-page-title">Performance Overview</h1>
                    <p className="dash-page-desc">Account overview, risk limits, and recent trades.</p>
                </div>

                <div className="dash-top-actions">
                    <button
                        type="button"
                        onClick={() => refetchAll()}
                        className="btn btn-glass dash-action-btn"
                        title="Refresh analytics"
                    >
                        <RefreshCw size={14} className={isRefreshing ? 'spin-icon' : ''} />
                        <span>Refresh</span>
                    </button>
                    <button
                        type="button"
                        onClick={() => onOpenAddTrade?.()}
                        className="btn btn-primary dash-action-btn"
                    >
                        <Plus size={14} strokeWidth={2.25} />
                        <span>Log Trade</span>
                    </button>
                </div>
            </div>

            <AccountSwitcher compact />

            <KpiGrid overview={overview} winLossCounts={winLossCounts} streakInfo={streakInfo} />

            <div className="dash-primary-row">
                <EquityCurveCard
                    activeChartTab={activeChartTab}
                    onChangeTab={setActiveChartTab}
                    chartTimeframe={chartTimeframe}
                    onChangeTimeframe={setChartTimeframe}
                    monthlySeries={equityData?.monthly || []}
                    perTradeSeries={equityData?.per_trade || []}
                />
                <PropRiskGuard accountName={activeAccountLabel} riskOverride={riskStatus} />
            </div>

            <div className="dash-triple-grid">
                <OutcomeMatrixCard
                    winRate={Number(overview?.win_rate || 0)}
                    winLossCounts={winLossCounts}
                />
                <SessionEdgeCard sessionBreakdown={stats?.session_breakdown || []} />
                <PairLeaderboardCard pairPerformance={stats?.pair_leaderboard || []} />
            </div>

            <RecentExecutionsCard recentTrades={recentTrades} onOpenAddTrade={onOpenAddTrade} />
        </div>
    );
}
