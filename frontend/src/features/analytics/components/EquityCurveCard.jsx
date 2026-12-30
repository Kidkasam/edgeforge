import React from 'react';
import {
    AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine,
} from 'recharts';

const CustomChartTooltip = ({ active, payload, label }) => {
    if (!active || !payload || !payload.length) return null;
    const data = payload[0]?.payload;
    if (!data) return null;
    const eq = Number(data.equity || 0);
    const pnl = Number(data.pnl || 0);

    return (
        <div className="dash-clean-tooltip">
            <div className="dash-tooltip-header">
                <span className="font-tabular">{data.label || data.month || data.date || label}</span>
                {data.outcome && <span className="dash-tooltip-meta">· {data.outcome}</span>}
            </div>
            <div className="dash-tooltip-rows">
                <div className="dash-tooltip-row">
                    <span>Equity</span>
                    <span className={`font-tabular ${eq >= 0 ? 'text-pos' : 'text-neg'}`}>
                        {eq >= 0 ? '+$' : '-$'}{Math.abs(eq).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </span>
                </div>
                {data.pnl != null && (
                    <div className="dash-tooltip-row">
                        <span>Trade P&amp;L</span>
                        <span className={`font-tabular ${pnl >= 0 ? 'text-pos' : 'text-neg'}`}>
                            {pnl >= 0 ? '+$' : '-$'}{Math.abs(pnl).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                        </span>
                    </div>
                )}
                {data.pair && (
                    <div className="dash-tooltip-row">
                        <span>Instrument</span>
                        <span className="font-tabular">{data.pair} · {data.buy_sell}</span>
                    </div>
                )}
            </div>
        </div>
    );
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
        <section className="dash-panel dash-chart-box">
            <div className="dash-box-header">
                <div>
                    <h2 className="dash-box-title">Equity Curve</h2>
                    <p className="dash-box-subtitle">Cumulative net P&amp;L across selected accounts</p>
                </div>

                <div className="dash-chart-controls">
                    <div className="dash-tab-group" role="tablist" aria-label="Equity curve grouping">
                        <button
                            type="button"
                            role="tab"
                            aria-selected={activeChartTab === 'cumulative'}
                            className={`dash-tab-btn ${activeChartTab === 'cumulative' ? 'active' : ''}`}
                            onClick={() => onChangeTab('cumulative')}
                        >
                            Monthly
                        </button>
                        <button
                            type="button"
                            role="tab"
                            aria-selected={activeChartTab === 'trades'}
                            className={`dash-tab-btn ${activeChartTab === 'trades' ? 'active' : ''}`}
                            onClick={() => onChangeTab('trades')}
                        >
                            Per-Trade
                        </button>
                    </div>

                    <div className="dash-timeframe-group" role="tablist" aria-label="Timeframe">
                        {['ALL', 'YTD', '90D', '30D'].map((tf) => (
                            <button
                                key={tf}
                                type="button"
                                role="tab"
                                aria-selected={chartTimeframe === tf}
                                className={`dash-tf-pill ${chartTimeframe === tf ? 'active' : ''}`}
                                onClick={() => onChangeTimeframe(tf)}
                            >
                                {tf}
                            </button>
                        ))}
                    </div>
                </div>
            </div>

            <div className="dash-equity-canvas">
                <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                    <AreaChart data={chartData} margin={{ top: 10, right: 8, bottom: 0, left: 0 }}>
                        <CartesianGrid strokeDasharray="2 2" stroke="var(--border-color)" vertical={false} />
                        <ReferenceLine y={0} stroke="var(--border-bright)" />
                        <XAxis
                            dataKey={activeChartTab === 'cumulative' ? 'month' : 'index'}
                            stroke="var(--text-dim)"
                            tick={{ fontSize: 11, fill: 'var(--text-muted)' }}
                            axisLine={false}
                            tickLine={false}
                            tickFormatter={(v) => (activeChartTab === 'cumulative' ? v : `#${v}`)}
                        />
                        <YAxis
                            stroke="var(--text-dim)"
                            tick={{ fontSize: 11, fill: 'var(--text-muted)' }}
                            axisLine={false}
                            tickLine={false}
                            tickFormatter={(v) => `$${v}`}
                            width={64}
                        />
                        <Tooltip content={<CustomChartTooltip />} />
                        <Area
                            type="monotone"
                            dataKey="equity"
                            stroke="#2563eb"
                            strokeWidth={2}
                            fill="#2563eb"
                            fillOpacity={0.08}
                            dot={false}
                            activeDot={{ r: 4, fill: '#2563eb', stroke: 'var(--surface-50)', strokeWidth: 2 }}
                        />
                    </AreaChart>
                </ResponsiveContainer>
            </div>
        </section>
    );
}
