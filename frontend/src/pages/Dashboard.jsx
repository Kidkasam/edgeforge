import React, { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
    ChevronRight, Calendar as CalendarIcon, AlertTriangle, Plus, RefreshCw,
} from 'lucide-react';
import { motion } from 'framer-motion';
import Loader from '../components/Loader';
import AccountSwitcher from '../components/AccountSwitcher';
import AccountsClassificationMatrix from '../components/AccountsClassificationMatrix';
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

const MotionDiv = motion.div;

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

    if (isLoading) return <Loader text="Forging Executive Analytics" fullScreen />;

    if (error && !overview && !stats) {
        const isForbidden = error?.response?.status === 403;
        return (
            <div className="dash-container dash-error-wrap">
                <div className="glass-card dash-error-card">
                    <div className="dash-error-icon">
                        <AlertTriangle size={26} />
                    </div>
                    <h3 className="dash-error-title">
                        {isForbidden ? 'Access Restricted' : 'Analytics Sync Unavailable'}
                    </h3>
                    <p className="dash-error-text">
                        {isForbidden
                            ? (error?.response?.data?.detail || 'You do not have permission to view analytics for this account scope.')
                            : 'Unable to synchronize performance analytics with the API server right now. Check your connection and retry.'}
                    </p>
                    <button
                        type="button"
                        onClick={() => refetchAll()}
                        className="btn btn-primary dash-error-btn"
                    >
                        <RefreshCw size={15} /> Reconnect Ledger Node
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
                    <h1 className="dash-page-title">Performance Terminal</h1>
                    <p className="dash-page-desc">Institutional risk metrics, execution telemetry & multi-account tracking</p>
                </div>

                <div className="dash-top-actions">
                    <button
                        onClick={() => refetchAll()}
                        className="theme-toggle btn-refresh-round"
                        title="Refresh Analytics"
                    >
                        <RefreshCw size={15} className={isRefreshing ? 'spin-icon' : ''} />
                    </button>
                    <Link to="/calendar" className="btn btn-glass btn-sm-action">
                        <CalendarIcon size={15} /> Prop Calendar
                    </Link>
                    <button
                        onClick={() => onOpenAddTrade?.()}
                        className="btn btn-primary btn-sm-action"
                    >
                        <Plus size={15} strokeWidth={2.5} /> Log Trade
                    </button>
                </div>
            </div>

            <AccountSwitcher />

            <KpiGrid overview={overview} winLossCounts={winLossCounts} streakInfo={streakInfo} />

            <PropRiskGuard accountName={activeAccountLabel} riskOverride={riskStatus} />

            <div className="dash-main-charts-row">
                <EquityCurveCard
                    activeChartTab={activeChartTab}
                    onChangeTab={setActiveChartTab}
                    chartTimeframe={chartTimeframe}
                    onChangeTimeframe={setChartTimeframe}
                    monthlySeries={equityData?.monthly || []}
                    perTradeSeries={equityData?.per_trade || []}
                />
                <OutcomeMatrixCard
                    winRate={Number(overview?.win_rate || 0)}
                    winLossCounts={winLossCounts}
                />
            </div>

            <MotionDiv
                className="glass-card dash-calendar-banner"
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.35 }}
            >
                <div className="dash-cal-banner-left">
                    <div className="dash-cal-banner-icon">
                        <CalendarIcon size={20} />
                    </div>
                    <div>
                        <h4 className="dash-cal-banner-title">Prop Firm Daily Performance Calendar</h4>
                        <p className="dash-cal-banner-desc">Inspect day-by-day P&L breakdown, weekly totals, session alpha, and execution charts</p>
                    </div>
                </div>
                <Link to="/calendar" className="btn btn-primary dash-cal-banner-btn">
                    Launch Prop Calendar <ChevronRight size={15} />
                </Link>
            </MotionDiv>

            <AccountsClassificationMatrix />

            <div className="dash-dual-grid">
                <SessionEdgeCard sessionBreakdown={stats?.session_breakdown || []} />
                <PairLeaderboardCard pairPerformance={stats?.pair_leaderboard || []} />
            </div>

            <RecentExecutionsCard recentTrades={recentTrades} onOpenAddTrade={onOpenAddTrade} />
        </div>
    );
}
