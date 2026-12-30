import React from 'react';

export default function OutcomeMatrixCard({ winRate, winLossCounts }) {
    return (
        <section className="dash-panel dash-equal-card">
            <div className="dash-box-header">
                <div>
                    <h2 className="dash-box-title">Outcome Distribution</h2>
                    <p className="dash-box-subtitle">Win, loss, and breakeven counts</p>
                </div>
            </div>

            <div className="dash-outcome-hero">
                <span className="dash-outcome-big font-tabular">{winRate.toFixed(1)}%</span>
                <span className="dash-outcome-sub font-tabular">
                    {winLossCounts.wins}W · {winLossCounts.losses}L · {winLossCounts.be}BE
                </span>
            </div>

            <div className="dash-meter-track" aria-label="Outcome distribution bar">
                <div className="dash-seg-win" style={{ width: `${winLossCounts.winPct}%` }} />
                <div className="dash-seg-loss" style={{ width: `${winLossCounts.lossPct}%` }} />
                <div className="dash-seg-be" style={{ width: `${winLossCounts.bePct}%` }} />
            </div>

            <div className="dash-flat-list">
                <div className="dash-flat-row">
                    <span className="text-pos">Winning trades</span>
                    <span className="font-tabular">{winLossCounts.wins} ({winLossCounts.winPct}%)</span>
                </div>
                <div className="dash-flat-row">
                    <span className="text-neg">Losing trades</span>
                    <span className="font-tabular">{winLossCounts.losses} ({winLossCounts.lossPct}%)</span>
                </div>
                <div className="dash-flat-row">
                    <span className="text-amber">Breakeven trades</span>
                    <span className="font-tabular">{winLossCounts.be} ({winLossCounts.bePct}%)</span>
                </div>
            </div>
        </section>
    );
}
