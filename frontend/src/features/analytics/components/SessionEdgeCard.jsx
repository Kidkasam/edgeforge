import React from 'react';
import { motion } from 'framer-motion';
import { SessionBadge } from '../../trades/components/Badges';

const MotionDiv = motion.div;

export default function SessionEdgeCard({ sessionBreakdown = [] }) {
    return (
        <MotionDiv
            className="glass-card dash-grid-card"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35 }}
        >
            <div className="dash-box-header">
                <div>
                    <h3 className="dash-box-title">Trading Session Edge</h3>
                    <p className="dash-box-subtitle">Net profitability across global sessions</p>
                </div>
            </div>

            <div className="dash-session-list">
                {sessionBreakdown.map((s) => {
                    const isPos = Number(s.total_pnl) >= 0;
                    return (
                        <div key={s.session} className="dash-session-item">
                            <div className="dash-session-left">
                                <SessionBadge session={s.session} />
                                <span className="dash-session-count font-tabular">{s.trades} trades</span>
                            </div>
                            <div className="dash-session-right">
                                <span className={`dash-session-pnl font-tabular ${isPos ? 'text-pos' : 'text-neg'}`}>
                                    {isPos ? '+' : ''}${Number(s.total_pnl).toLocaleString('en-US', { minimumFractionDigits: 2 })}
                                </span>
                                <span className="dash-session-wr font-tabular">{s.win_rate}% WR</span>
                            </div>
                        </div>
                    );
                })}

                {sessionBreakdown.length === 0 && (
                    <div className="dash-empty-notice">No session history recorded yet.</div>
                )}
            </div>
        </MotionDiv>
    );
}
