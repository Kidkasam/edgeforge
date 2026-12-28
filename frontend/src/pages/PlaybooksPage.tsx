import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ResponsiveContainer, LineChart, Line, Tooltip, YAxis } from 'recharts';
import { Plus, Trash2 } from 'lucide-react';
import { insightsService, mistakeService, strategyService } from '../services/api';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import type { StrategyPlaybookData } from '../schemas/api';
import '../features/platform/Platform.css';

export default function PlaybooksPage() {
    const { isAuthenticated } = useAuth();
    const toast = useToast();

    const { data: rawStrategies, refetch: refetchStrategies } = useQuery({
        queryKey: ['strategies'],
        queryFn: strategyService.getStrategies,
        enabled: isAuthenticated,
    });
    const strategies: StrategyPlaybookData[] = Array.isArray(rawStrategies)
        ? rawStrategies
        : (rawStrategies?.results || []);

    const { data: mistakes = [], refetch: refetchMistakes } = useQuery({
        queryKey: ['mistakes'],
        queryFn: mistakeService.getMistakes,
        enabled: isAuthenticated,
    });

    const { data: insights } = useQuery({
        queryKey: ['analytics', 'execution-insights', {}],
        queryFn: () => insightsService.getExecutionInsights({}),
        enabled: isAuthenticated,
    });

    const [newPb, setNewPb] = useState({ name: '', category: '', market_conditions: '', description: '', rulesText: '' });
    const [newMistake, setNewMistake] = useState({ name: '', category: 'Psychology', severity: 'MEDIUM', description: '' });

    const handleCreatePlaybook = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!newPb.name.trim()) return;
        const rules = newPb.rulesText
            .split('\n')
            .map((line) => line.trim())
            .filter(Boolean);
        try {
            await strategyService.createStrategy({
                name: newPb.name.trim(),
                category: newPb.category.trim(),
                market_conditions: newPb.market_conditions.trim(),
                description: newPb.description.trim(),
                rules,
            });
            setNewPb({ name: '', category: '', market_conditions: '', description: '', rulesText: '' });
            toast.success('Playbook saved.');
            await refetchStrategies();
        } catch {
            toast.error('Failed to create playbook.');
        }
    };

    const handleDeletePlaybook = async (id: number) => {
        await strategyService.deleteStrategy(id);
        toast.info('Playbook removed.');
        await refetchStrategies();
    };

    const handleCreateMistake = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!newMistake.name.trim()) return;
        try {
            await mistakeService.createMistake(newMistake);
            setNewMistake({ name: '', category: 'Psychology', severity: 'MEDIUM', description: '' });
            toast.success('Mistake tag created.');
            await refetchMistakes();
        } catch {
            toast.error('Failed to create mistake tag (check duplicate name).');
        }
    };

    const handleDeleteMistake = async (id: number) => {
        await mistakeService.deleteMistake(id);
        toast.info('Mistake tag deleted.');
        await refetchMistakes();
    };

    const pbStatsMap = new Map((insights?.playbook_breakdown || []).map((p) => [p.id, p]));

    return (
        <div className="platform-page">
            <div className="platform-header">
                <div>
                    <h1 className="platform-title">Playbooks & Mistake Taxonomy</h1>
                    <p className="platform-subtitle">
                        Define structured setup checklists, rule-adherence scoring, per-strategy equity curves, and separate behavioral mistake tags
                    </p>
                </div>
            </div>

            <div className="platform-grid-2">
                <form className="platform-card" onSubmit={handleCreatePlaybook}>
                    <h2 className="platform-card-title">New Strategy Playbook</h2>
                    <div className="platform-form-grid">
                        <div>
                            <label className="platform-field-label" htmlFor="pb-name">Playbook Name *</label>
                            <input id="pb-name" className="input-field" value={newPb.name} onChange={(e) => setNewPb((p) => ({ ...p, name: e.target.value }))} required />
                        </div>
                        <div>
                            <label className="platform-field-label" htmlFor="pb-cat">Category</label>
                            <input id="pb-cat" className="input-field" placeholder="e.g. Breakout / Reversal" value={newPb.category} onChange={(e) => setNewPb((p) => ({ ...p, category: e.target.value }))} />
                        </div>
                    </div>
                    <div>
                        <label className="platform-field-label" htmlFor="pb-cond">Market Conditions</label>
                        <input id="pb-cond" className="input-field" placeholder="e.g. London/NY overlap trending structure" value={newPb.market_conditions} onChange={(e) => setNewPb((p) => ({ ...p, market_conditions: e.target.value }))} />
                    </div>
                    <div>
                        <label className="platform-field-label" htmlFor="pb-rules">Entry & Risk Checklist (one rule per line)</label>
                        <textarea id="pb-rules" rows={4} className="input-field" placeholder={'HTF bias aligned\nLiquidity swept\nRisk <= 1%'} value={newPb.rulesText} onChange={(e) => setNewPb((p) => ({ ...p, rulesText: e.target.value }))} />
                    </div>
                    <button type="submit" className="btn btn-primary">
                        <Plus size={14} /> Save Playbook
                    </button>
                </form>

                <form className="platform-card" onSubmit={handleCreateMistake}>
                    <h2 className="platform-card-title">New Mistake Tag</h2>
                    <div className="platform-form-grid">
                        <div>
                            <label className="platform-field-label" htmlFor="mk-name">Mistake Label *</label>
                            <input id="mk-name" className="input-field" placeholder="e.g. Moved Stop Loss" value={newMistake.name} onChange={(e) => setNewMistake((p) => ({ ...p, name: e.target.value }))} required />
                        </div>
                        <div>
                            <label className="platform-field-label" htmlFor="mk-sev">Severity</label>
                            <select id="mk-sev" className="input-field" value={newMistake.severity} onChange={(e) => setNewMistake((p) => ({ ...p, severity: e.target.value }))}>
                                <option value="LOW">Low</option>
                                <option value="MEDIUM">Medium</option>
                                <option value="HIGH">High</option>
                            </select>
                        </div>
                    </div>
                    <div>
                        <label className="platform-field-label" htmlFor="mk-cat">Category</label>
                        <input id="mk-cat" className="input-field" placeholder="Psychology / Risk / Execution" value={newMistake.category} onChange={(e) => setNewMistake((p) => ({ ...p, category: e.target.value }))} />
                    </div>
                    <div>
                        <label className="platform-field-label" htmlFor="mk-desc">Description</label>
                        <textarea id="mk-desc" rows={3} className="input-field" value={newMistake.description} onChange={(e) => setNewMistake((p) => ({ ...p, description: e.target.value }))} />
                    </div>
                    <button type="submit" className="btn btn-secondary">
                        <Plus size={14} /> Add Mistake Tag
                    </button>
                </form>
            </div>

            <div className="platform-card">
                <h2 className="platform-card-title">Active Strategy Playbooks</h2>
                {strategies.length === 0 ? (
                    <div className="platform-empty">No playbooks created yet.</div>
                ) : (
                    <div className="platform-grid-2">
                        {strategies.map((pb) => {
                            const stats = pbStatsMap.get(pb.id);
                            return (
                                <div key={pb.id} className="platform-stat-card">
                                    <div className="platform-card-header">
                                        <div>
                                            <h3 className="platform-card-title">{pb.name}</h3>
                                            <span className="platform-card-meta">{pb.category || 'General'}</span>
                                        </div>
                                        <button type="button" className="btn btn-glass" aria-label={`Delete ${pb.name}`} onClick={() => handleDeletePlaybook(pb.id)}>
                                            <Trash2 size={14} />
                                        </button>
                                    </div>
                                    {pb.market_conditions && <p className="platform-stat-sub">{pb.market_conditions}</p>}
                                    {stats && (
                                        <div className="platform-card-meta font-tabular">
                                            {stats.trades} trades | {stats.win_rate}% WR | Net {stats.total_pnl >= 0 ? '+' : ''}${stats.total_pnl.toFixed(2)} | Adherence {stats.avg_adherence}%
                                        </div>
                                    )}
                                    {(pb.rules || []).length > 0 && (
                                        <ul style={{ paddingLeft: '1.15rem', fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                                            {(pb.rules || []).map((rule, idx) => <li key={idx}>{rule}</li>)}
                                        </ul>
                                    )}
                                    {stats && stats.equity_curve.length > 1 && (
                                        <div style={{ width: '100%', height: '80px' }}>
                                            <ResponsiveContainer width="100%" height="100%">
                                                <LineChart data={stats.equity_curve}>
                                                    <YAxis hide />
                                                    <Tooltip />
                                                    <Line type="monotone" dataKey="equity" stroke={stats.total_pnl >= 0 ? '#10b981' : '#f43f5e'} strokeWidth={2} dot={false} />
                                                </LineChart>
                                            </ResponsiveContainer>
                                        </div>
                                    )}
                                </div>
                            );
                        })}
                    </div>
                )}
            </div>

            <div className="platform-card">
                <h2 className="platform-card-title">Configured Mistake Tags</h2>
                {mistakes.length === 0 ? (
                    <div className="platform-empty">No mistake tags created yet.</div>
                ) : (
                    <div className="platform-table-wrap">
                        <table className="platform-table">
                            <thead>
                                <tr>
                                    <th>Name</th>
                                    <th>Category</th>
                                    <th>Severity</th>
                                    <th>Description</th>
                                    <th className="num">Action</th>
                                </tr>
                            </thead>
                            <tbody>
                                {mistakes.map((m) => (
                                    <tr key={m.id}>
                                        <td>{m.name}</td>
                                        <td>{m.category || '—'}</td>
                                        <td>
                                            <span className={`platform-tag ${m.severity === 'HIGH' ? 'platform-tag-danger' : m.severity === 'MEDIUM' ? 'platform-tag-warn' : ''}`}>
                                                {m.severity}
                                            </span>
                                        </td>
                                        <td>{m.description || '—'}</td>
                                        <td className="num">
                                            <button type="button" className="btn btn-glass" aria-label={`Delete ${m.name}`} onClick={() => handleDeleteMistake(m.id)}>
                                                <Trash2 size={14} />
                                            </button>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </div>
        </div>
    );
}
