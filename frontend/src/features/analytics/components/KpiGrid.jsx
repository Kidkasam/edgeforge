import React, { useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';

const MotionDiv = motion.div;

const useAnimatedNumber = (target, duration = 1000, decimals = 2) => {
    const [value, setValue] = useState(0);
    const frameRef = useRef(null);
    const startRef = useRef(null);

    useEffect(() => {
        if (target == null || isNaN(target)) return;
        const numTarget = Number(target);
        startRef.current = performance.now();

        const animate = (now) => {
            const elapsed = now - startRef.current;
            const progress = Math.min(elapsed / duration, 1);
            const eased = 1 - Math.pow(1 - progress, 4);
            setValue(parseFloat((numTarget * eased).toFixed(decimals)));
            if (progress < 1) {
                frameRef.current = requestAnimationFrame(animate);
            }
        };
        frameRef.current = requestAnimationFrame(animate);
        return () => cancelAnimationFrame(frameRef.current);
    }, [target, duration, decimals]);

    return value;
};

const AnimatedValue = ({ value, prefix = '', suffix = '', decimals = 2, duration = 1000, className, style }) => {
    const animated = useAnimatedNumber(value, duration, decimals);
    return (
        <span className={className} style={style}>
            {prefix}{animated.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}{suffix}
        </span>
    );
};

const stagger = {
    hidden: {},
    visible: { transition: { staggerChildren: 0.05 } },
};

const fadeUp = {
    hidden: { opacity: 0, y: 12, scale: 0.99 },
    visible: {
        opacity: 1,
        y: 0,
        scale: 1,
        transition: { duration: 0.35, ease: [0.16, 1, 0.3, 1] },
    },
};

export default function KpiGrid({ overview, winLossCounts, streakInfo }) {
    const totalPnl = Number(overview?.total_pnl || 0);
    const isProfitable = totalPnl >= 0;
    const profitFactor = Number(overview?.profit_factor || 0);
    const winRate = Number(overview?.win_rate || 0);

    return (
        <MotionDiv className="dash-kpi-grid" variants={stagger} initial="hidden" animate="visible">
            <MotionDiv className={`dash-kpi-card ${isProfitable ? 'kpi-card-pos' : 'kpi-card-neg'}`} variants={fadeUp}>
                <div className="dash-kpi-card-top">
                    <span className="dash-kpi-title">Net Cumulative Profit</span>
                    <span className={`dash-kpi-pill ${isProfitable ? 'pill-pos' : 'pill-neg'}`}>
                        {isProfitable ? 'Alpha Phase' : 'Drawdown'}
                    </span>
                </div>
                <div className={`dash-kpi-number font-tabular ${isProfitable ? 'text-pos' : 'text-neg'}`}>
                    <AnimatedValue value={totalPnl} prefix={isProfitable ? '+$' : '$'} decimals={2} />
                </div>
                <div className="dash-kpi-footer font-tabular">
                    <span>Best: <strong className="text-pos">+${Number(overview?.best_trade || 0).toLocaleString()}</strong></span>
                    <span>· Worst: <strong className="text-neg">${Number(overview?.worst_trade || 0).toLocaleString()}</strong></span>
                </div>
            </MotionDiv>

            <MotionDiv className="dash-kpi-card" variants={fadeUp}>
                <div className="dash-kpi-card-top">
                    <span className="dash-kpi-title">Win Rate Probability</span>
                    <span className={`dash-kpi-pill ${winRate >= 50 ? 'pill-pos' : 'pill-neg'}`}>
                        {winRate >= 60 ? 'A+ Edge' : winRate >= 50 ? 'Positive' : 'Calibrating'}
                    </span>
                </div>
                <div className="dash-kpi-number font-tabular text-indigo">
                    <AnimatedValue value={winRate} suffix="%" decimals={1} />
                </div>
                <div className="dash-kpi-footer font-tabular">
                    <span>Record: <strong>{winLossCounts.wins}W / {winLossCounts.losses}L</strong></span>
                    {streakInfo.count > 0 && (
                        <span style={{ color: streakInfo.type === 'win' ? 'var(--success)' : 'var(--danger)', fontWeight: 'bold' }}>
                            · {streakInfo.type === 'win' ? `🔥 ${streakInfo.count}W Streak` : `⚠️ ${streakInfo.count}L Streak`}
                        </span>
                    )}
                </div>
            </MotionDiv>

            <MotionDiv className="dash-kpi-card" variants={fadeUp}>
                <div className="dash-kpi-card-top">
                    <span className="dash-kpi-title">Profit Factor</span>
                    <span className="dash-kpi-pill pill-amber">Payoff Ratio</span>
                </div>
                <div className="dash-kpi-number font-tabular text-amber">
                    {profitFactor.toFixed(2)}x
                </div>
                <div className="dash-kpi-footer font-tabular">
                    <span>Avg Win: <strong className="text-pos">+${Number(overview?.avg_win || 0).toFixed(0)}</strong></span>
                    <span>· Avg Loss: <strong className="text-neg">${Number(overview?.avg_loss || 0).toFixed(0)}</strong></span>
                </div>
            </MotionDiv>

            <MotionDiv className="dash-kpi-card" variants={fadeUp}>
                <div className="dash-kpi-card-top">
                    <span className="dash-kpi-title">Execution Edge & Pips</span>
                    <span className="dash-kpi-pill pill-cyan">{overview?.total_trades || 0} Trades</span>
                </div>
                <div className="dash-kpi-number font-tabular text-cyan">
                    {Number(overview?.avg_rr || 0).toFixed(2)}R
                </div>
                <div className="dash-kpi-footer font-tabular">
                    <span>Net Pips: <strong className={Number(overview?.total_pips) >= 0 ? 'text-pos' : 'text-neg'}>
                        {Number(overview?.total_pips) > 0 ? `+${overview?.total_pips}` : overview?.total_pips || 0}
                    </strong></span>
                    <span>· {overview?.total_trades || 0} logged</span>
                </div>
            </MotionDiv>
        </MotionDiv>
    );
}
