import React from 'react';
import { SessionBadge } from '../../trades/components/Badges';

export default function SessionEdgeCard({ sessionBreakdown = [] }) {
    return (
        <section className="dash-panel dash-equal-card">
            <div className="dash-box-header">
                <div>
                    <h2 className="dash-box-title">Session Performance</h2>
                    <p className="dash-box-subtitle">Net P&amp;L across trading sessions</p>
                </div>
            </div>

            <div className="dash-flat-list">
                {sessionBreakdown.map((s) => {
                    const pnl = Number(s.total_pnl || 0);
                    const isPos = pnl >= 0;
                    return (
                        <div key={s.session} className="dash-flat-row">
                            <div className="dash-row-left">
                                <SessionBadge session={s.session} />
                                <span className="dash-row-meta font-tabular">· {s.trades} trades</span>
                            </div>
                            <div className="dash-row-right font-tabular">
                                <span className={isPos ? 'text-pos' : 'text-neg'}>
                                    {isPos ? '+$' : '-$'}{Math.abs(pnl).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                                </span>
                                <span className="dash-row-sub">{s.win_rate}% win rate</span>
                            </div>
                        </div>
                    );
                })}

                {sessionBreakdown.length === 0 && (
                    <div className="dash-empty-notice">No session history recorded yet.</div>
                )}
            </div>
        </section>
    );
}
