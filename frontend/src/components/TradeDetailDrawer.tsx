import { useState } from 'react';
import { X, Plus, Trash2, Upload } from 'lucide-react';
import { useAccessibleDialog } from '../hooks/useAccessibleDialog';
import { tradeService } from '../services/api';
import { useToast } from '../hooks/useToast';
import { invalidateTradingQueries } from '../lib/queryClient';
import TradeReplayChart from './TradeReplayChart';
import type { TradeRecord } from '../schemas/api';
import '../features/platform/Platform.css';

interface TradeDetailDrawerProps {
    trade: TradeRecord | null;
    onClose: () => void;
    onUpdated: (updated: TradeRecord) => void;
}

export default function TradeDetailDrawer({ trade, onClose, onUpdated }: TradeDetailDrawerProps) {
    const dialogRef = useAccessibleDialog({ isOpen: Boolean(trade), onClose });
    const toast = useToast();
    const [tab, setTab] = useState<'overview' | 'executions' | 'images' | 'comments'>('overview');

    const [legForm, setLegForm] = useState({
        leg_type: 'ENTRY',
        price: '',
        lot_size: '0.50',
        commission: '0',
        executed_at: new Date().toISOString().slice(0, 16),
        note: '',
    });
    const [imgCategory, setImgCategory] = useState('ENTRY');
    const [imgCaption, setImgCaption] = useState('');
    const [imgFile, setImgFile] = useState<File | null>(null);
    const [commentBody, setCommentBody] = useState('');
    const [commentLabel, setCommentLabel] = useState('');

    if (!trade) return null;

    const handleAddExecution = async (e: React.FormEvent) => {
        e.preventDefault();
        try {
            const updated = await tradeService.addExecution(trade.id, {
                leg_type: legForm.leg_type,
                price: Number(legForm.price),
                lot_size: Number(legForm.lot_size),
                commission: Number(legForm.commission) || 0,
                executed_at: new Date(legForm.executed_at).toISOString(),
                note: legForm.note,
            });
            setLegForm((p) => ({ ...p, price: '', note: '' }));
            toast.success('Execution leg recorded and parent trade recalculated.');
            onUpdated(updated);
            await invalidateTradingQueries();
        } catch {
            toast.error('Failed to add execution leg.');
        }
    };

    const handleDeleteExecution = async (execId: number) => {
        const updated = await tradeService.deleteExecution(trade.id, execId);
        onUpdated(updated);
        await invalidateTradingQueries();
    };

    const handleUploadImage = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!imgFile) return;
        const fd = new FormData();
        fd.append('category', imgCategory);
        fd.append('caption', imgCaption);
        fd.append('image', imgFile);
        try {
            await tradeService.uploadTradeImage(trade.id, fd);
            setImgFile(null);
            setImgCaption('');
            toast.success('Screenshot added to gallery.');
            await invalidateTradingQueries();
            const refreshed = await tradeService.getTrades({ page_size: 100 });
            const found = refreshed.results.find((t) => t.id === trade.id);
            if (found) onUpdated(found);
        } catch {
            toast.error('Screenshot upload failed (PNG/JPEG/WEBP, max 5MB).');
        }
    };

    const handleAddComment = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!commentBody.trim()) return;
        await tradeService.addComment(trade.id, commentBody.trim(), commentLabel.trim());
        setCommentBody('');
        toast.success('Review note saved.');
        await invalidateTradingQueries();
        const refreshed = await tradeService.getTrades({ page_size: 100 });
        const found = refreshed.results.find((t) => t.id === trade.id);
        if (found) onUpdated(found);
    };

    return (
        <div className="platform-drawer-backdrop" onClick={onClose}>
            <div
                ref={dialogRef}
                role="dialog"
                aria-modal="true"
                aria-labelledby="trade-detail-drawer-title"
                tabIndex={-1}
                className="platform-drawer"
                onClick={(e) => e.stopPropagation()}
            >
                <div className="platform-drawer-header">
                    <div>
                        <h2 id="trade-detail-drawer-title" className="platform-card-title">
                            {trade.market_pair} ({trade.buy_sell}) — {trade.trade_date}
                        </h2>
                        <span className="platform-card-meta font-tabular">
                            Net PnL: {Number(trade.profit_loss) >= 0 ? '+' : ''}${Number(trade.profit_loss).toFixed(2)} | R: {trade.realized_r != null ? `${Number(trade.realized_r).toFixed(2)}R` : '—'}
                        </span>
                    </div>
                    <button type="button" className="theme-toggle" aria-label="Close trade inspector" onClick={onClose}>
                        <X size={18} />
                    </button>
                </div>

                <div className="platform-drawer-tabs" role="tablist">
                    {(['overview', 'executions', 'images', 'comments'] as const).map((key) => (
                        <button
                            key={key}
                            type="button"
                            role="tab"
                            aria-selected={tab === key}
                            className={`platform-drawer-tab ${tab === key ? 'active' : ''}`}
                            onClick={() => setTab(key)}
                        >
                            {key === 'overview' ? 'Overview & Replay' : key === 'executions' ? `Fills (${trade.executions?.length || 0})` : key === 'images' ? `Gallery (${trade.images?.length || 0})` : `Notes (${trade.comments?.length || 0})`}
                        </button>
                    ))}
                </div>

                <div className="platform-drawer-body">
                    {tab === 'overview' && (
                        <>
                            <div className="platform-grid-2">
                                <div className="platform-stat-card">
                                    <span className="platform-stat-label">MAE / MFE</span>
                                    <span className="platform-stat-val font-tabular">
                                        {trade.mae_pips != null ? `${Number(trade.mae_pips).toFixed(1)}p` : '—'} / {trade.mfe_pips != null ? `${Number(trade.mfe_pips).toFixed(1)}p` : '—'}
                                    </span>
                                    <span className="platform-stat-sub">Worst drawdown vs peak excursion</span>
                                </div>
                                <div className="platform-stat-card">
                                    <span className="platform-stat-label">Duration / Adherence</span>
                                    <span className="platform-stat-val font-tabular">
                                        {trade.hold_duration_minutes != null ? `${trade.hold_duration_minutes}m` : '—'}
                                    </span>
                                    <span className="platform-stat-sub font-tabular">
                                        Checklist score: {trade.adherence_score != null ? `${Number(trade.adherence_score).toFixed(0)}%` : 'Unscored'}
                                    </span>
                                </div>
                            </div>

                            <TradeReplayChart
                                trade={trade}
                                onOhlcSaved={async () => {
                                    await invalidateTradingQueries();
                                    const refreshed = await tradeService.getTrades({ page_size: 100 });
                                    const found = refreshed.results.find((t) => t.id === trade.id);
                                    if (found) onUpdated(found);
                                }}
                            />
                        </>
                    )}

                    {tab === 'executions' && (
                        <>
                            <form className="platform-card" onSubmit={handleAddExecution}>
                                <h3 className="platform-card-title">Add Scale-In / Partial Exit Leg</h3>
                                <div className="platform-form-grid">
                                    <div>
                                        <label className="platform-field-label">Leg Type</label>
                                        <select className="input-field" value={legForm.leg_type} onChange={(e) => setLegForm((p) => ({ ...p, leg_type: e.target.value }))}>
                                            <option value="ENTRY">Entry</option>
                                            <option value="EXIT">Exit</option>
                                        </select>
                                    </div>
                                    <div>
                                        <label className="platform-field-label">Price *</label>
                                        <input type="number" step="any" className="input-field font-tabular" value={legForm.price} onChange={(e) => setLegForm((p) => ({ ...p, price: e.target.value }))} required />
                                    </div>
                                    <div>
                                        <label className="platform-field-label">Lot Size *</label>
                                        <input type="number" step="0.01" min="0.01" className="input-field font-tabular" value={legForm.lot_size} onChange={(e) => setLegForm((p) => ({ ...p, lot_size: e.target.value }))} required />
                                    </div>
                                    <div>
                                        <label className="platform-field-label">Commission ($)</label>
                                        <input type="number" step="0.01" className="input-field font-tabular" value={legForm.commission} onChange={(e) => setLegForm((p) => ({ ...p, commission: e.target.value }))} />
                                    </div>
                                </div>
                                <input type="datetime-local" className="input-field font-tabular" value={legForm.executed_at} onChange={(e) => setLegForm((p) => ({ ...p, executed_at: e.target.value }))} />
                                <input className="input-field" placeholder="Optional note (e.g. Partial TP1)" value={legForm.note} onChange={(e) => setLegForm((p) => ({ ...p, note: e.target.value }))} />
                                <button type="submit" className="btn btn-primary">
                                    <Plus size={14} /> Add Fill Leg
                                </button>
                            </form>

                            <div className="platform-table-wrap">
                                <table className="platform-table">
                                    <thead>
                                        <tr><th>Type</th><th className="num">Price</th><th className="num">Lots</th><th className="num">Comm</th><th className="num">Action</th></tr>
                                    </thead>
                                    <tbody>
                                        {(trade.executions || []).map((leg) => (
                                            <tr key={leg.id}>
                                                <td>{leg.leg_type}</td>
                                                <td className="num">{Number(leg.price)}</td>
                                                <td className="num">{Number(leg.lot_size).toFixed(2)}</td>
                                                <td className="num">${Number(leg.commission || 0).toFixed(2)}</td>
                                                <td className="num">
                                                    <button type="button" className="btn btn-glass" onClick={() => handleDeleteExecution(leg.id)}>
                                                        <Trash2 size={13} />
                                                    </button>
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        </>
                    )}

                    {tab === 'images' && (
                        <>
                            <form className="platform-card" onSubmit={handleUploadImage}>
                                <h3 className="platform-card-title">Upload Categorized Chart Capture</h3>
                                <div className="platform-form-grid">
                                    <select className="input-field" value={imgCategory} onChange={(e) => setImgCategory(e.target.value)}>
                                        <option value="HTF_BIAS">HTF Bias</option>
                                        <option value="ENTRY">Entry Trigger</option>
                                        <option value="EXIT">Exit Result</option>
                                        <option value="REVIEW">Post-Trade Review</option>
                                    </select>
                                    <input className="input-field" placeholder="Caption" value={imgCaption} onChange={(e) => setImgCaption(e.target.value)} />
                                </div>
                                <input type="file" accept="image/png,image/jpeg,image/webp" className="input-field" onChange={(e) => setImgFile(e.target.files?.[0] || null)} required />
                                <button type="submit" className="btn btn-primary">
                                    <Upload size={14} /> Upload Capture
                                </button>
                            </form>

                            <div className="platform-grid-2">
                                {(trade.images || []).map((img) => (
                                    <div key={img.id} className="platform-card">
                                        <div className="platform-card-header">
                                            <span className="platform-tag">{img.category}</span>
                                            <button
                                                type="button"
                                                className="btn btn-glass"
                                                onClick={async () => {
                                                    await tradeService.deleteTradeImage(trade.id, img.id);
                                                    const refreshed = await tradeService.getTrades({ page_size: 100 });
                                                    const found = refreshed.results.find((t) => t.id === trade.id);
                                                    if (found) onUpdated(found);
                                                }}
                                            >
                                                <Trash2 size={13} />
                                            </button>
                                        </div>
                                        <img src={img.image} alt={img.caption || img.category} style={{ width: '100%', borderRadius: '4px' }} />
                                        {img.caption && <span className="platform-card-meta">{img.caption}</span>}
                                    </div>
                                ))}
                            </div>
                        </>
                    )}

                    {tab === 'comments' && (
                        <>
                            <form className="platform-card" onSubmit={handleAddComment}>
                                <h3 className="platform-card-title">Add Review / Mentor Note</h3>
                                <input className="input-field" placeholder="Author label (optional)" value={commentLabel} onChange={(e) => setCommentLabel(e.target.value)} />
                                <textarea rows={3} className="input-field" placeholder="Feedback on execution, patience, or risk management..." value={commentBody} onChange={(e) => setCommentBody(e.target.value)} required />
                                <button type="submit" className="btn btn-primary">
                                    <Plus size={14} /> Post Note
                                </button>
                            </form>

                            {(trade.comments || []).map((c) => (
                                <div key={c.id} className="platform-card">
                                    <div className="platform-card-header">
                                        <strong style={{ fontSize: '0.8rem' }}>{c.author_label || 'Trader'}</strong>
                                        <button
                                            type="button"
                                            className="btn btn-glass"
                                            onClick={async () => {
                                                await tradeService.deleteComment(trade.id, c.id);
                                                const refreshed = await tradeService.getTrades({ page_size: 100 });
                                                const found = refreshed.results.find((t) => t.id === trade.id);
                                                if (found) onUpdated(found);
                                            }}
                                        >
                                            <Trash2 size={13} />
                                        </button>
                                    </div>
                                    <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', whiteSpace: 'pre-wrap' }}>{c.body}</p>
                                </div>
                            ))}
                        </>
                    )}
                </div>
            </div>
        </div>
    );
}
