import React from 'react';
import { RadialBarChart, RadialBar, ResponsiveContainer } from 'recharts';
import { motion } from 'framer-motion';

const MotionDiv = motion.div;

export default function OutcomeMatrixCard({ winRate, winLossCounts }) {
    const radialData = [{ name: 'Win Rate', value: winRate, fill: winRate >= 50 ? '#10b981' : '#f43f5e' }];

    return (
        <MotionDiv
            className="glass-card dash-side-box"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35 }}
        >
            <div className="dash-box-header">
                <div>
                    <h3 className="dash-box-title">Outcome Matrix</h3>
                    <p className="dash-box-subtitle">Win/loss probability & distribution</p>
                </div>
            </div>

            <div className="dash-radial-wrap">
                <ResponsiveContainer width="100%" height={170} minWidth={0}>
                    <RadialBarChart innerRadius="76%" outerRadius="100%" data={radialData} startAngle={90} endAngle={-270}>
                        <RadialBar background={{ fill: 'rgba(255,255,255,0.04)' }} dataKey="value" cornerRadius={12} />
                    </RadialBarChart>
                </ResponsiveContainer>
                <div className="dash-radial-center">
                    <span className="dash-radial-big font-tabular">{winRate.toFixed(1)}%</span>
                    <span className="dash-radial-sub font-tabular">{winLossCounts.wins}W - {winLossCounts.losses}L</span>
                </div>
            </div>

            <div className="dash-meter-wrap">
                <div className="dash-meter-track">
                    <div className="dash-seg-win" style={{ width: `${winLossCounts.winPct}%` }} title={`Wins: ${winLossCounts.winPct}%`} />
                    <div className="dash-seg-loss" style={{ width: `${winLossCounts.lossPct}%` }} title={`Losses: ${winLossCounts.lossPct}%`} />
                    <div className="dash-seg-be" style={{ width: `${winLossCounts.bePct}%` }} title={`BE: ${winLossCounts.bePct}%`} />
                </div>
            </div>

            <div className="dash-breakdown-row">
                <div className="dash-pill-stat">
                    <span className="dash-pill-stat-label"><span className="dash-dot dot-green" /> Wins</span>
                    <span className="font-tabular font-bold">{winLossCounts.wins} ({winLossCounts.winPct}%)</span>
                </div>
                <div className="dash-pill-stat">
                    <span className="dash-pill-stat-label"><span className="dash-dot dot-red" /> Losses</span>
                    <span className="font-tabular font-bold">{winLossCounts.losses} ({winLossCounts.lossPct}%)</span>
                </div>
                <div className="dash-pill-stat">
                    <span className="dash-pill-stat-label"><span className="dash-dot dot-amber" /> BE</span>
                    <span className="font-tabular font-bold">{winLossCounts.be} ({winLossCounts.bePct}%)</span>
                </div>
            </div>
        </MotionDiv>
    );
}
