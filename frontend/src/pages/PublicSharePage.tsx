import { useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip } from 'recharts';
import { Shield } from 'lucide-react';
import Loader from '../components/Loader';
import { shareService } from '../services/api';
import '../features/platform/Platform.css';

export default function PublicSharePage() {
    const { token = '' } = useParams();
    const { data, isLoading, error } = useQuery({
        queryKey: ['public-share', token],
        queryFn: () => shareService.getPublicShare(token),
        enabled: Boolean(token),
        retry: false,
    });

    if (isLoading) return <Loader text="Loading Verified Track Record" fullScreen />;
    if (error || !data) {
        return (
            <div className="platform-page">
                <div className="platform-card">
                    <h1 className="platform-title">Share Link Unavailable</h1>
                    <p className="platform-subtitle">This read-only track record link is invalid, expired, or has been revoked.</p>
                </div>
            </div>
        );
    }

    return (
        <div className="platform-page">
            <div className="platform-header">
                <div>
                    <span className="platform-tag platform-tag-ok">
                        <Shield size={12} /> Read-Only Verified Snapshot
                    </span>
                    <h1 className="platform-title">{data.title}</h1>
                    <p className="platform-subtitle">
                        Trader: {data.trader_alias} | Scope: {data.account_label}
                    </p>
                </div>
            </div>

            <div className="platform-grid-4">
                <div className="platform-stat-card">
                    <span className="platform-stat-label">Trades</span>
                    <span className="platform-stat-val font-tabular">{data.total_trades}</span>
                    <span className="platform-stat-sub font-tabular">{data.wins}W / {data.losses}L</span>
                </div>
                <div className="platform-stat-card">
                    <span className="platform-stat-label">Win Rate</span>
                    <span className="platform-stat-val font-tabular">{data.win_rate.toFixed(1)}%</span>
                </div>
                <div className="platform-stat-card">
                    <span className="platform-stat-label">Profit Factor</span>
                    <span className="platform-stat-val font-tabular">{data.profit_factor.toFixed(2)}x</span>
                </div>
                <div className="platform-stat-card">
                    <span className="platform-stat-label">{data.hide_dollar_amounts ? 'Total R-Multiple' : 'Net PnL'}</span>
                    <span className="platform-stat-val font-tabular">
                        {data.hide_dollar_amounts
                            ? `${(data.total_r ?? 0) >= 0 ? '+' : ''}${(data.total_r ?? 0).toFixed(2)}R`
                            : `${(data.total_pnl ?? 0) >= 0 ? '+' : ''}$${(data.total_pnl ?? 0).toFixed(2)}`}
                    </span>
                </div>
            </div>

            <div className="platform-card">
                <h2 className="platform-card-title">
                    Equity Curve ({data.hide_dollar_amounts ? 'Cumulative R' : 'Cumulative USD'})
                </h2>
                <div className="platform-chart-box">
                    <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={data.curve}>
                            <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.16)" />
                            <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                            <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} />
                            <Tooltip />
                            <Line
                                type="monotone"
                                dataKey={data.hide_dollar_amounts ? 'cumulative_r' : 'cumulative_pnl'}
                                stroke="#6366f1"
                                strokeWidth={2.2}
                                dot={false}
                            />
                        </LineChart>
                    </ResponsiveContainer>
                </div>
            </div>

            <div className="platform-card">
                <h2 className="platform-card-title">Recent Executions</h2>
                <div className="platform-table-wrap">
                    <table className="platform-table">
                        <thead>
                            <tr>
                                <th>Date</th>
                                <th>Pair</th>
                                <th>Side</th>
                                <th>Session</th>
                                <th>Outcome</th>
                                {data.show_r_multiples && <th className="num">Realized R</th>}
                                {!data.hide_dollar_amounts && <th className="num">PnL ($)</th>}
                            </tr>
                        </thead>
                        <tbody>
                            {data.trades.map((t) => (
                                <tr key={t.id}>
                                    <td>{t.date}</td>
                                    <td>{t.pair}</td>
                                    <td>{t.buy_sell}</td>
                                    <td>{t.session || '—'}</td>
                                    <td>{t.outcome}</td>
                                    {data.show_r_multiples && (
                                        <td className={`num ${(t.realized_r ?? 0) >= 0 ? 'text-pos' : 'text-neg'}`}>
                                            {(t.realized_r ?? 0) >= 0 ? '+' : ''}{(t.realized_r ?? 0).toFixed(2)}R
                                        </td>
                                    )}
                                    {!data.hide_dollar_amounts && (
                                        <td className={`num ${(t.profit_loss ?? 0) >= 0 ? 'text-pos' : 'text-neg'}`}>
                                            {(t.profit_loss ?? 0) >= 0 ? '+' : ''}${(t.profit_loss ?? 0).toFixed(2)}
                                        </td>
                                    )}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    );
}
