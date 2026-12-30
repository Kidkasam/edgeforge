import React from 'react';

export default function PairLeaderboardCard({ pairPerformance = [] }) {
    return (
        <section className="dash-panel dash-equal-card">
            <div className="dash-box-header">
                <div>
                    <h2 className="dash-box-title">Instrument Breakdown</h2>
                    <p className="dash-box-subtitle">Ranked by net realized P&amp;L</p>
                </div>
            </div>

            <div className="dash-flat-list">
                {pairPerformance.length > 0 ? (
                    pairPerformance.map((p, i) => {
                        const pnl = Number(p.pnl || 0);
                        const isPos = pnl >= 0;
                        return (
                            <div key={p.pair} className="dash-flat-row">
                                <div className="dash-row-left">
                                    <span className="dash-rank font-tabular">{i + 1}</span>
                                    <div>
                                        <span className="dash-row-primary">{p.pair}</span>
                                        <span className="dash-row-sub font-tabular">
                                            {p.wins}W / {p.losses}L · {p.trades} trades
                                        </span>
                                    </div>
                                </div>
                                <span className={`font-tabular dash-row-val ${isPos ? 'text-pos' : 'text-neg'}`}>
                                    {isPos ? '+$' : '-$'}{Math.abs(pnl).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                                </span>
                            </div>
                        );
                    })
                ) : (
                    <div className="dash-empty-notice">No instrument data recorded yet.</div>
                )}
            </div>
        </section>
    );
}
