import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
    ResponsiveContainer,
    RadarChart,
    PolarGrid,
    PolarAngleAxis,
    Radar,
    BarChart,
    Bar,
    XAxis,
    YAxis,
    CartesianGrid,
    Tooltip,
    ScatterChart,
    Scatter,
    LineChart,
    Line,
    Legend,
    Cell,
} from 'recharts';
import { AlertTriangle, RefreshCw, SlidersHorizontal } from 'lucide-react';
import AccountSwitcher from '../components/AccountSwitcher';
import { PageSkeleton } from '../components/Skeleton';
import { useAccount } from '../hooks/useAccount';
import { useAuth } from '../hooks/useAuth';
import { insightsService } from '../services/api';
import type { WhatIfResultData } from '../schemas/api';
import '../features/platform/Platform.css';

const WEEKDAYS = [
    { id: 0, label: 'Mon' },
    { id: 1, label: 'Tue' },
    { id: 2, label: 'Wed' },
    { id: 3, label: 'Thu' },
    { id: 4, label: 'Fri' },
];

export default function ExecutionAnalyticsPage() {
    const { isAuthenticated } = useAuth();
    const { accountParams } = useAccount();

    const { data, isLoading, isFetching, refetch, error } = useQuery({
        queryKey: ['analytics', 'execution-insights', accountParams],
        queryFn: () => insightsService.getExecutionInsights(accountParams),
        enabled: isAuthenticated,
    });

    const [excludedMistakes, setExcludedMistakes] = useState<number[]>([]);
    const [excludedSessions, setExcludedSessions] = useState<string[]>([]);
    const [excludedWeekdays, setExcludedWeekdays] = useState<number[]>([]);
    const [fixedRiskPct, setFixedRiskPct] = useState<string>('');
    const [simResult, setSimResult] = useState<WhatIfResultData | null>(null);
    const [isSimulating, setIsSimulating] = useState(false);

    const toggleNum = (list: number[], id: number, setter: (v: number[]) => void) => {
        setter(list.includes(id) ? list.filter((item) => item !== id) : [...list, id]);
    };

    const toggleStr = (list: string[], val: string, setter: (v: string[]) => void) => {
        setter(list.includes(val) ? list.filter((item) => item !== val) : [...list, val]);
    };

    const runSimulation = async () => {
        try {
            setIsSimulating(true);
            const result = await insightsService.simulateWhatIf({
                ...accountParams,
                exclude_mistake_ids: excludedMistakes,
                exclude_sessions: excludedSessions,
                exclude_weekdays: excludedWeekdays,
                fixed_risk_pct: fixedRiskPct ? Number(fixedRiskPct) : null,
            });
            setSimResult(result);
        } finally {
            setIsSimulating(false);
        }
    };

    const radarData = useMemo(() => data?.edge_score.axes || [], [data]);

    if (isLoading) return <PageSkeleton label="Loading analytics..." />;
    if (error || !data) {
        return (
            <div className="platform-page">
                <div className="platform-card">
                    <h2 className="platform-card-title">Execution Analytics Unavailable</h2>
                    <p className="platform-subtitle">Unable to compute execution analytics right now.</p>
                    <button type="button" className="btn btn-primary" onClick={() => refetch()}>
                        <RefreshCw size={14} /> Retry
                    </button>
                </div>
            </div>
        );
    }

    return (
        <div className="platform-page">
            <div className="platform-header">
                <div>
                    <h1 className="platform-title">Execution Analytics</h1>
                    <p className="platform-subtitle">
                        Expectancy, realized R-multiple, MAE/MFE excursions, mistake cost, timing heatmaps, and what-if simulation
                    </p>
                </div>
                <div className="platform-header-actions">
                    <button type="button" className="btn btn-glass" onClick={() => refetch()}>
                        <RefreshCw size={14} className={isFetching ? 'spin-icon' : ''} /> Refresh
                    </button>
                </div>
            </div>

            <AccountSwitcher />

            <div className="platform-grid-4">
                <div className="platform-stat-card">
                    <span className="platform-stat-label">Discipline Index</span>
                    <span className="platform-stat-val font-tabular">{data.edge_score.overall.toFixed(1)}</span>
                    <span className="platform-stat-sub font-tabular">
                        {radarData.map((axis) => `${axis.metric} ${axis.score}`).join(' · ')}
                    </span>
                </div>
                <div className="platform-stat-card">
                    <span className="platform-stat-label">Expectancy / Trade</span>
                    <span className={`platform-stat-val font-tabular ${data.expectancy >= 0 ? 'text-pos' : 'text-neg'}`}>
                        {data.expectancy >= 0 ? '+' : ''}${data.expectancy.toFixed(2)}
                    </span>
                    <span className="platform-stat-sub font-tabular">Avg Realized R: {data.avg_realized_r.toFixed(2)}R</span>
                </div>
                <div className="platform-stat-card">
                    <span className="platform-stat-label">Cost of Mistakes</span>
                    <span className={`platform-stat-val font-tabular ${data.mistake_cost.total_cost > 0 ? 'text-neg' : 'text-pos'}`}>
                        -${data.mistake_cost.total_cost.toFixed(2)}
                    </span>
                    <span className="platform-stat-sub font-tabular">
                        {data.mistake_cost.trades_with_mistakes} flagged execution(s)
                    </span>
                </div>
                <div className="platform-stat-card">
                    <span className="platform-stat-label">Excursion & Hold</span>
                    <span className="platform-stat-val font-tabular">{data.avg_mfe_pips.toFixed(1)}p</span>
                    <span className="platform-stat-sub font-tabular">
                        MAE {data.avg_mae_pips.toFixed(1)}p | Hold {data.avg_hold_minutes.toFixed(0)}m
                    </span>
                </div>
            </div>

            <div className="platform-grid-2">
                <div className="platform-card">
                    <div className="platform-card-header">
                        <h2 className="platform-card-title">Performance Radar</h2>
                        <span className="platform-card-meta">Rule adherence avg: {data.avg_adherence_score.toFixed(1)}%</span>
                    </div>
                    <div className="platform-chart-box">
                        <ResponsiveContainer width="100%" height="100%">
                            <RadarChart data={radarData}>
                                <PolarGrid stroke="rgba(148,163,184,0.2)" />
                                <PolarAngleAxis dataKey="metric" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                                <Radar name="Score" dataKey="score" stroke="#2563eb" fill="#2563eb" fillOpacity={0.18} />
                                <Tooltip />
                            </RadarChart>
                        </ResponsiveContainer>
                    </div>
                </div>

                <div className="platform-card">
                    <div className="platform-card-header">
                        <h2 className="platform-card-title">MFE vs MAE Scatter (Pips)</h2>
                        <span className="platform-card-meta">{data.mfe_mae_points.length} trade(s) tracked</span>
                    </div>
                    {data.mfe_mae_points.length === 0 ? (
                        <div className="platform-empty">Log MAE and MFE prices on trades to inspect stop placement and exit efficiency.</div>
                    ) : (
                        <div className="platform-chart-box">
                            <ResponsiveContainer width="100%" height="100%">
                                <ScatterChart>
                                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.16)" />
                                    <XAxis type="number" dataKey="mae_pips" name="MAE" unit="p" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                                    <YAxis type="number" dataKey="mfe_pips" name="MFE" unit="p" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                                    <Tooltip cursor={{ strokeDasharray: '3 3' }} />
                                    <Scatter name="Trades" data={data.mfe_mae_points}>
                                        {data.mfe_mae_points.map((pt) => (
                                            <Cell key={pt.id} fill={pt.pnl >= 0 ? '#10b981' : '#f43f5e'} />
                                        ))}
                                    </Scatter>
                                </ScatterChart>
                            </ResponsiveContainer>
                        </div>
                    )}
                </div>
            </div>

            <div className="platform-grid-3">
                <div className="platform-card">
                    <h2 className="platform-card-title">PnL by Hour of Day</h2>
                    {data.hourly_breakdown.length === 0 ? (
                        <div className="platform-empty">No execution timestamps recorded yet.</div>
                    ) : (
                        <div className="platform-chart-box">
                            <ResponsiveContainer width="100%" height="100%">
                                <BarChart data={data.hourly_breakdown}>
                                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.15)" />
                                    <XAxis dataKey="label" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                                    <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} />
                                    <Tooltip />
                                    <Bar dataKey="pnl">
                                        {data.hourly_breakdown.map((b) => (
                                            <Cell key={b.hour} fill={b.pnl >= 0 ? '#10b981' : '#f43f5e'} />
                                        ))}
                                    </Bar>
                                </BarChart>
                            </ResponsiveContainer>
                        </div>
                    )}
                </div>

                <div className="platform-card">
                    <h2 className="platform-card-title">PnL by Day of Week</h2>
                    <div className="platform-chart-box">
                        <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={data.weekday_breakdown}>
                                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.15)" />
                                <XAxis dataKey="label" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                                <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} />
                                <Tooltip />
                                <Bar dataKey="pnl">
                                    {data.weekday_breakdown.map((b) => (
                                        <Cell key={b.weekday} fill={b.pnl >= 0 ? '#10b981' : '#ef4444'} />
                                    ))}
                                </Bar>
                            </BarChart>
                        </ResponsiveContainer>
                    </div>
                </div>

                <div className="platform-card">
                    <h2 className="platform-card-title">PnL by Hold Duration</h2>
                    {data.duration_breakdown.length === 0 ? (
                        <div className="platform-empty">Record close timestamps on trades to analyze hold time edge.</div>
                    ) : (
                        <div className="platform-chart-box">
                            <ResponsiveContainer width="100%" height="100%">
                                <BarChart data={data.duration_breakdown}>
                                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.15)" />
                                    <XAxis dataKey="bucket" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                                    <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} />
                                    <Tooltip />
                                    <Bar dataKey="pnl">
                                        {data.duration_breakdown.map((b) => (
                                            <Cell key={b.bucket} fill={b.pnl >= 0 ? '#2563eb' : '#ef4444'} />
                                        ))}
                                    </Bar>
                                </BarChart>
                            </ResponsiveContainer>
                        </div>
                    )}
                </div>
            </div>

            <div className="platform-card">
                <div className="platform-card-header">
                    <div>
                        <h2 className="platform-card-title">What-If Equity Simulator</h2>
                        <p className="platform-card-meta">Exclude mistakes, sessions, weekdays, or normalize sizing to a fixed risk %</p>
                    </div>
                    <button type="button" className="btn btn-primary" onClick={runSimulation} disabled={isSimulating}>
                        <SlidersHorizontal size={14} /> {isSimulating ? 'Simulating...' : 'Run Simulation'}
                    </button>
                </div>

                <div className="platform-grid-3">
                    <div>
                        <span className="platform-field-label">Exclude Mistake Tags</span>
                        <div className="platform-chip-group">
                            {data.mistake_cost.breakdown.length === 0 && (
                                <span className="platform-card-meta">No tagged mistakes yet.</span>
                            )}
                            {data.mistake_cost.breakdown.map((m) => (
                                <button
                                    key={m.id}
                                    type="button"
                                    onClick={() => toggleNum(excludedMistakes, m.id, setExcludedMistakes)}
                                    className={`platform-chip-btn ${excludedMistakes.includes(m.id) ? 'active' : ''}`}
                                >
                                    {m.name}
                                </button>
                            ))}
                        </div>
                    </div>

                    <div>
                        <span className="platform-field-label">Exclude Sessions / Weekdays</span>
                        <div className="platform-chip-group">
                            {['ASIA', 'LONDON', 'NY'].map((s) => (
                                <button
                                    key={s}
                                    type="button"
                                    onClick={() => toggleStr(excludedSessions, s, setExcludedSessions)}
                                    className={`platform-chip-btn ${excludedSessions.includes(s) ? 'active' : ''}`}
                                >
                                    {s}
                                </button>
                            ))}
                            {WEEKDAYS.map((w) => (
                                <button
                                    key={w.id}
                                    type="button"
                                    onClick={() => toggleNum(excludedWeekdays, w.id, setExcludedWeekdays)}
                                    className={`platform-chip-btn ${excludedWeekdays.includes(w.id) ? 'active' : ''}`}
                                >
                                    {w.label}
                                </button>
                            ))}
                        </div>
                    </div>

                    <div>
                        <label className="platform-field-label" htmlFor="sim-fixed-risk">Fixed Risk Cap (% per trade, optional)</label>
                        <input
                            id="sim-fixed-risk"
                            type="number"
                            step="0.1"
                            min="0.1"
                            max="10"
                            placeholder="e.g. 1.0"
                            className="input-field font-tabular"
                            value={fixedRiskPct}
                            onChange={(e) => setFixedRiskPct(e.target.value)}
                        />
                    </div>
                </div>

                {simResult && (
                    <>
                        <div className="platform-grid-4">
                            <div className="platform-stat-card">
                                <span className="platform-stat-label">Actual vs Simulated PnL</span>
                                <span className="platform-stat-val font-tabular">
                                    ${simResult.simulated_pnl.toFixed(2)}
                                </span>
                                <span className={`platform-stat-sub font-tabular ${simResult.delta_pnl >= 0 ? 'text-pos' : 'text-neg'}`}>
                                    Delta: {simResult.delta_pnl >= 0 ? '+' : ''}${simResult.delta_pnl.toFixed(2)}
                                </span>
                            </div>
                            <div className="platform-stat-card">
                                <span className="platform-stat-label">Win Rate Shift</span>
                                <span className="platform-stat-val font-tabular">{simResult.simulated_win_rate.toFixed(1)}%</span>
                                <span className="platform-stat-sub font-tabular">Actual: {simResult.actual_win_rate.toFixed(1)}%</span>
                            </div>
                            <div className="platform-stat-card">
                                <span className="platform-stat-label">Max Drawdown</span>
                                <span className="platform-stat-val font-tabular">${simResult.simulated_max_drawdown.toFixed(2)}</span>
                                <span className="platform-stat-sub font-tabular">Actual: ${simResult.actual_max_drawdown.toFixed(2)}</span>
                            </div>
                            <div className="platform-stat-card">
                                <span className="platform-stat-label">Trades Retained</span>
                                <span className="platform-stat-val font-tabular">{simResult.trades_kept}</span>
                                <span className="platform-stat-sub font-tabular">{simResult.trades_filtered} filtered out</span>
                            </div>
                        </div>

                        <div className="platform-chart-box">
                            <ResponsiveContainer width="100%" height="100%">
                                <LineChart data={simResult.curve}>
                                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.16)" />
                                    <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                                    <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} />
                                    <Tooltip />
                                    <Legend />
                                    <Line type="monotone" dataKey="actual_equity" name="Actual Equity" stroke="#94a3b8" strokeWidth={2} dot={false} />
                                    <Line type="monotone" dataKey="simulated_equity" name="Simulated Equity" stroke="#10b981" strokeWidth={2.2} dot={false} />
                                </LineChart>
                            </ResponsiveContainer>
                        </div>
                    </>
                )}
            </div>

            <div className="platform-grid-2">
                <div className="platform-card">
                    <h2 className="platform-card-title">Cost of Mistakes Breakdown</h2>
                    {data.mistake_cost.breakdown.length === 0 ? (
                        <div className="platform-empty">No mistake-tagged trades recorded yet.</div>
                    ) : (
                        <div className="platform-table-wrap">
                            <table className="platform-table">
                                <thead>
                                    <tr>
                                        <th>Mistake</th>
                                        <th>Severity</th>
                                        <th className="num">Trades</th>
                                        <th className="num">Loss Cost</th>
                                        <th className="num">Net PnL</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {data.mistake_cost.breakdown.map((m) => (
                                        <tr key={m.id}>
                                            <td>{m.name}</td>
                                            <td>
                                                <span className={`platform-tag ${m.severity === 'HIGH' ? 'platform-tag-danger' : m.severity === 'MEDIUM' ? 'platform-tag-warn' : ''}`}>
                                                    {m.severity}
                                                </span>
                                            </td>
                                            <td className="num">{m.trades_count}</td>
                                            <td className="num text-neg">-${m.loss_cost.toFixed(2)}</td>
                                            <td className={`num ${m.net_pnl >= 0 ? 'text-pos' : 'text-neg'}`}>
                                                {m.net_pnl >= 0 ? '+' : ''}${m.net_pnl.toFixed(2)}
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </div>

                <div className="platform-card">
                    <div className="platform-card-header">
                        <h2 className="platform-card-title">High-Impact News Window Alerts</h2>
                        <AlertTriangle size={16} color="var(--warning)" />
                    </div>
                    {data.news_violations.length === 0 ? (
                        <div className="platform-empty">No executions recorded inside restricted high-impact news windows.</div>
                    ) : (
                        <div className="platform-table-wrap">
                            <table className="platform-table">
                                <thead>
                                    <tr>
                                        <th>Pair</th>
                                        <th>Event</th>
                                        <th className="num">Offset</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {data.news_violations.map((v, i) => (
                                        <tr key={`${v.trade_id}-${i}`}>
                                            <td>{v.pair}</td>
                                            <td>{v.event_currency}: {v.event_title}</td>
                                            <td className="num text-neg">{v.minutes_from_event}m</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
}
