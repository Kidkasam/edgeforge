import React from 'react';

export default function KpiGrid({ overview, winLossCounts, streakInfo }) {
    const totalPnl = Number(overview?.total_pnl || 0);
    const isProfitable = totalPnl >= 0;
    const profitFactor = Number(overview?.profit_factor || 0);
    const winRate = Number(overview?.win_rate || 0);
    const totalTrades = Number(overview?.total_trades || 0);
    const bestTrade = Number(overview?.best_trade || 0);
    const worstTrade = Number(overview?.worst_trade || 0);
    const avgWin = Number(overview?.avg_win || 0);
    const avgLoss = Number(overview?.avg_loss || 0);
    const avgRr = Number(overview?.avg_rr || 0);
    const totalPips = Number(overview?.total_pips || 0);

    return (
        <section className="dash-kpi-strip" aria-label="Account summary metrics">
            <div className="dash-kpi-cell">
                <div className="dash-kpi-head">
                    <span className="dash-kpi-title">Net P&amp;L</span>
                    <span className={`dash-kpi-status ${isProfitable ? 'text-pos' : 'text-neg'}`}>
                        {isProfitable ? 'Profitable' : 'In drawdown'}
                    </span>
                </div>
                <div className={`dash-kpi-number font-tabular ${isProfitable ? 'text-pos' : 'text-neg'}`}>
                    {isProfitable ? '+$' : '-$'}
                    {Math.abs(totalPnl).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                </div>
                <div className="dash-kpi-footer font-tabular">
                    Best +${bestTrade.toLocaleString('en-US', { maximumFractionDigits: 0 })} · Worst{' '}
                    {worstTrade < 0 ? '-$' : '$'}{Math.abs(worstTrade).toLocaleString('en-US', { maximumFractionDigits: 0 })}
                </div>
            </div>

            <div className="dash-kpi-cell">
                <div className="dash-kpi-head">
                    <span className="dash-kpi-title">Win Rate</span>
                    <span className="dash-kpi-status">{totalTrades} trades</span>
                </div>
                <div className="dash-kpi-number font-tabular">
                    {winRate.toFixed(1)}%
                </div>
                <div className="dash-kpi-footer font-tabular">
                    {winLossCounts.wins}W · {winLossCounts.losses}L · {winLossCounts.be}BE
                    {streakInfo.count > 0 && (
                        <span className={streakInfo.type === 'win' ? 'text-pos' : 'text-neg'}>
                            {' '}· {streakInfo.count}{streakInfo.type === 'win' ? 'W' : 'L'} streak
                        </span>
                    )}
                </div>
            </div>

            <div className="dash-kpi-cell">
                <div className="dash-kpi-head">
                    <span className="dash-kpi-title">Profit Factor</span>
                </div>
                <div className="dash-kpi-number font-tabular">
                    {profitFactor.toFixed(2)}x
                </div>
                <div className="dash-kpi-footer font-tabular">
                    Avg Win +${avgWin.toFixed(0)} · Avg Loss {avgLoss < 0 ? '-$' : '$'}{Math.abs(avgLoss).toFixed(0)}
                </div>
            </div>

            <div className="dash-kpi-cell">
                <div className="dash-kpi-head">
                    <span className="dash-kpi-title">Average R-Multiple</span>
                </div>
                <div className="dash-kpi-number font-tabular">
                    {avgRr.toFixed(2)}R
                </div>
                <div className="dash-kpi-footer font-tabular">
                    Net Pips{' '}
                    <span className={totalPips >= 0 ? 'text-pos' : 'text-neg'}>
                        {totalPips > 0 ? `+${totalPips}` : totalPips}
                    </span>
                </div>
            </div>
        </section>
    );
}
