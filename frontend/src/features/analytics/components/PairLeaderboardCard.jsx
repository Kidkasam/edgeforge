import React from 'react';
import { motion } from 'framer-motion';

const MotionDiv = motion.div;

export default function PairLeaderboardCard({ pairPerformance = [] }) {
    return (
        <MotionDiv
            className="glass-card dash-grid-card"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35 }}
        >
            <div className="dash-box-header">
                <div>
                    <h3 className="dash-box-title">Top Performing Instruments</h3>
                    <p className="dash-box-subtitle">Highest edge currency pairs & indices</p>
                </div>
            </div>

            <div className="dash-pair-list">
                {pairPerformance.length > 0 ? (
                    pairPerformance.map((p, i) => {
                        const isPos = Number(p.pnl) >= 0;
                        return (
                            <div key={p.pair} className="dash-pair-item">
                                <div className="dash-pair-left">
                                    <span className="dash-pair-rank font-tabular" style={{ color: 'var(--text-muted)', fontWeight: '800', fontSize: '0.78rem' }}>
                                        #{i + 1}
                                    </span>
                                    <div>
                                        <span className="dash-pair-name font-bold">{p.pair}</span>
                                        <span className="dash-pair-sub font-tabular">{p.wins}W / {p.losses}L · {p.trades} trades</span>
                                    </div>
                                </div>
                                <div className={`dash-pair-pnl font-tabular ${isPos ? 'text-pos' : 'text-neg'}`}>
                                    {isPos ? '+' : ''}${Number(p.pnl).toLocaleString('en-US', { minimumFractionDigits: 2 })}
                                </div>
                            </div>
                        );
                    })
                ) : (
                    <div className="dash-empty-notice">No instrument data recorded yet.</div>
                )}
            </div>
        </MotionDiv>
    );
}
