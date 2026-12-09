import React from 'react';
import {
    AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine,
} from 'recharts';
import { motion } from 'framer-motion';

const MotionDiv = motion.div;

const CustomChartTooltip = ({ active, payload, label }) => {
    if (active && payload && payload.length) {
        const data = payload[0]?.payload;
        if (!data) return null;

        return (
            <div className="dash-clean-tooltip">
                <div className="dash-tooltip-header">
                    <span className="dash-tooltip-dot" />
                    <span className="font-tabular font-bold">{data.label || data.month || data.date || label}</span>
                    {data.outcome && (
                        <span className={`dash-tooltip-pill ${data.outcome.toLowerCase()}`}>
                            {data.outcome}
                        </span>
                    )}
                </div>
                <div className="dash-tooltip-rows">
                    <div className="dash-tooltip-row">
                        <span>Equity:</span>
                        <span className="font-tabular font-bold" style={{ color: Number(data.equity) >= 0 ? '#10b981' : '#f43f5e' }}>
                            {Number(data.equity) >= 0 ? '+' : ''}${Number(data.equity || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                        </span>
                    </div>
                    {data.pnl != null && (
                        <div className="dash-tooltip-row">
                            <span>Trade P&L:</span>
                            <span className="font-tabular font-bold" style={{ color: Number(data.pnl) >= 0 ? '#34d399' : '#fb7185' }}>
                                {Number(data.pnl) >= 0 ? '+' : ''}${Number(data.pnl || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                            </span>
                        </div>
                    )}
                    {data.pair && (
                        <div className="dash-tooltip-row">
                            <span>Pair / Side:</span>
                            <span className="font-tabular text-cyan">{data.pair} ({data.buy_sell})</span>
                        </div>
                    )}
                </div>
            </div>
        );
    }
    return null;
};

export default function EquityCurveCard({
    activeChartTab,
    onChangeTab,
    chartTimeframe,
    onChangeTimeframe,
    monthlySeries,
    perTradeSeries,
}) {
    const chartData = activeChartTab === 'cumulative'
        ? (monthlySeries.length > 0 ? monthlySeries : [{ month: 'No Data', equity: 0 }])
        : (perTradeSeries.length > 0 ? perTradeSeries : [{ label: 'No Trades', equity: 0 }]);

    return (
        <MotionDiv
            className="glass-card dash-chart-box"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35 }}
        >
            <div className="dash-box-header">
                <div>
                    <h3 className="dash-box-title">Account Equity Curve</h3>
                    <p className="dash-box-subtitle">Capital growth and trajectory progression</p>
                </div>

                <div className="dash-chart-controls">
                    <div className="dash-tab-group">
                        <button
                            className={`dash-tab-btn ${activeChartTab === 'cumulative' ? 'active' : ''}`}
                            onClick={() => onChangeTab('cumulative')}
                        >
                            Monthly
                        </button>
                        <button
                            className={`dash-tab-btn ${activeChartTab === 'trades' ? 'active' : ''}`}
                            onClick={() => onChangeTab('trades')}
                        >
                            Per-Trade
                        </button>
                    </div>

                    <div className="dash-timeframe-group">
                        {['ALL', 'YTD', '90D', '30D'].map((tf) => (
                            <button
                                key={tf}
                                className={`dash-tf-pill ${chartTimeframe === tf ? 'active' : ''}`}
                                onClick={() => onChangeTimeframe(tf)}
                            >
                                {tf}
                            </button>
                        ))}
                    </div>
                </div>
            </div>

            <div style={{ height: '310px', width: '100%', minWidth: 0, marginTop: '0.75rem' }}>
                <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                    <AreaChart data={chartData} margin={{ top: 10, right: 10, bottom: 0, left: 0 }}>
                        <defs>
                            <linearGradient id="sovereignIndigoGrad" x1="0" y1="0" x2="0" y2="1">
                                <stop offset="0%" stopColor="#6366f1" stopOpacity={0.35} />
                                <stop offset="100%" stopColor="#6366f1" stopOpacity={0.0} />
                            </linearGradient>
                        </defs>
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
                        <ReferenceLine y={0} stroke="rgba(255,255,255,0.15)" strokeDasharray="3 3" />
                        <XAxis
                            dataKey={activeChartTab === 'cumulative' ? 'month' : 'index'}
                            stroke="#475569"
                            tick={{ fontSize: 11, fill: '#94a3b8' }}
                            axisLine={false}
                            tickLine={false}
                            tickFormatter={(v) => (activeChartTab === 'cumulative' ? v : `T#${v}`)}
                        />
                        <YAxis
                            stroke="#475569"
                            tick={{ fontSize: 11, fill: '#94a3b8' }}
                            axisLine={false}
                            tickLine={false}
                            tickFormatter={(v) => `$${v}`}
                        />
                        <Tooltip content={<CustomChartTooltip />} />
                        <Area
                            type="monotone"
                            dataKey="equity"
                            stroke="#6366f1"
                            strokeWidth={2.5}
                            fill="url(#sovereignIndigoGrad)"
                            dot={false}
                            activeDot={{ r: 6, fill: '#818cf8', stroke: '#ffffff', strokeWidth: 2 }}
                        />
                    </AreaChart>
                </ResponsiveContainer>
            </div>
        </MotionDiv>
    );
}
