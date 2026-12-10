import React, { useEffect, useState } from 'react';
import { Shield, X, Save } from 'lucide-react';
import { useUpdateAccountRules } from '../hooks/useAccounts';
import { useToast } from '../../../context/ToastContext';

export default function AccountRuleModal({ isOpen, onClose, account }) {
    const updateRules = useUpdateAccountRules();
    const toast = useToast();
    const [form, setForm] = useState({
        starting_balance: '100000',
        daily_loss_limit: '2500',
        max_drawdown_limit: '5000',
        drawdown_mode: 'TRAILING',
        profit_target: '5000',
        currency: 'USD',
    });

    useEffect(() => {
        if (account) {
            setForm({
                starting_balance: String(account.starting_balance ?? '100000'),
                daily_loss_limit: String(account.daily_loss_limit ?? '2500'),
                max_drawdown_limit: String(account.max_drawdown_limit ?? '5000'),
                drawdown_mode: account.drawdown_mode || 'TRAILING',
                profit_target: String(account.profit_target ?? '5000'),
                currency: account.currency || 'USD',
            });
        }
    }, [account, isOpen]);

    if (!isOpen || !account) return null;

    const handleSubmit = async (e) => {
        e.preventDefault();
        try {
            await updateRules.mutateAsync({
                id: account.id,
                payload: {
                    starting_balance: parseFloat(form.starting_balance) || 0,
                    daily_loss_limit: parseFloat(form.daily_loss_limit) || 0,
                    max_drawdown_limit: parseFloat(form.max_drawdown_limit) || 0,
                    drawdown_mode: form.drawdown_mode,
                    profit_target: parseFloat(form.profit_target) || 0,
                    currency: form.currency || 'USD',
                },
            });
            toast.success(`Risk limits saved for ${account.name}.`);
            onClose();
        } catch (err) {
            console.error('Failed to update account rules:', err);
            toast.error('Could not update account risk parameters.');
        }
    };

    return (
        <div className="trade-modal-backdrop" onClick={onClose}>
            <div className="trade-modal-window" style={{ maxWidth: '520px' }} onClick={(e) => e.stopPropagation()}>
                <div className="trade-modal-header">
                    <div>
                        <div className="trade-modal-badge">
                            <Shield size={13} />
                            <span>Prop Firm Rule Engine</span>
                        </div>
                        <h2 className="trade-modal-title">Configure {account.name}</h2>
                    </div>
                    <button onClick={onClose} className="theme-toggle" style={{ border: 'none' }} title="Close">
                        <X size={19} />
                    </button>
                </div>

                <form onSubmit={handleSubmit} className="trade-modal-form">
                    <div className="trade-form-section">
                        <div className="trade-grid-2">
                            <div>
                                <label className="trade-label">Starting Balance ($)</label>
                                <input
                                    className="input-field font-tabular"
                                    type="number"
                                    step="0.01"
                                    value={form.starting_balance}
                                    onChange={(e) => setForm((p) => ({ ...p, starting_balance: e.target.value }))}
                                    required
                                />
                            </div>
                            <div>
                                <label className="trade-label">Profit Target ($)</label>
                                <input
                                    className="input-field font-tabular"
                                    type="number"
                                    step="0.01"
                                    value={form.profit_target}
                                    onChange={(e) => setForm((p) => ({ ...p, profit_target: e.target.value }))}
                                    required
                                />
                            </div>
                            <div>
                                <label className="trade-label">Max Daily Loss Limit ($)</label>
                                <input
                                    className="input-field font-tabular"
                                    type="number"
                                    step="0.01"
                                    value={form.daily_loss_limit}
                                    onChange={(e) => setForm((p) => ({ ...p, daily_loss_limit: e.target.value }))}
                                    required
                                />
                            </div>
                            <div>
                                <label className="trade-label">Max Overall Drawdown ($)</label>
                                <input
                                    className="input-field font-tabular"
                                    type="number"
                                    step="0.01"
                                    value={form.max_drawdown_limit}
                                    onChange={(e) => setForm((p) => ({ ...p, max_drawdown_limit: e.target.value }))}
                                    required
                                />
                            </div>
                        </div>

                        <div style={{ marginTop: '0.85rem' }}>
                            <label className="trade-label">Drawdown Calculation Mode</label>
                            <select
                                className="input-field"
                                value={form.drawdown_mode}
                                onChange={(e) => setForm((p) => ({ ...p, drawdown_mode: e.target.value }))}
                            >
                                <option value="TRAILING">Trailing (from Peak Equity)</option>
                                <option value="STATIC">Static (from Starting Balance)</option>
                            </select>
                        </div>
                    </div>

                    <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.75rem', marginTop: '0.5rem' }}>
                        <button type="button" onClick={onClose} className="btn btn-glass">
                            Cancel
                        </button>
                        <button type="submit" disabled={updateRules.isPending} className="btn btn-primary">
                            <Save size={15} /> {updateRules.isPending ? 'Saving...' : 'Save Rule Limits'}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}
