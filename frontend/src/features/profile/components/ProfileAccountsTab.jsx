import React, { useState } from 'react';
import { Shield, Plus, SlidersHorizontal } from 'lucide-react';
import { useAccountsList, useCreateAccount } from '../../accounts/hooks/useAccounts';
import AccountRuleModal from '../../accounts/components/AccountRuleModal';
import { AccountBadge } from '../../trades/components/Badges';
import { useToast } from '../../../context/ToastContext';

export default function ProfileAccountsTab() {
    const { data: accounts = [], isLoading } = useAccountsList();
    const createAccount = useCreateAccount();
    const toast = useToast();

    const [editingAccount, setEditingAccount] = useState(null);
    const [showNewForm, setShowNewForm] = useState(false);
    const [newAcct, setNewAcct] = useState({
        name: '',
        account_type: 'PROP_FIRM',
        starting_balance: '100000',
        daily_loss_limit: '2500',
        max_drawdown_limit: '5000',
        profit_target: '5000',
        drawdown_mode: 'TRAILING',
    });

    const handleCreate = async (e) => {
        e.preventDefault();
        if (!newAcct.name.trim()) {
            toast.error('Account name is required.');
            return;
        }
        try {
            await createAccount.mutateAsync({
                name: newAcct.name.trim(),
                account_type: newAcct.account_type,
                starting_balance: parseFloat(newAcct.starting_balance) || 100000,
                daily_loss_limit: parseFloat(newAcct.daily_loss_limit) || 2500,
                max_drawdown_limit: parseFloat(newAcct.max_drawdown_limit) || 5000,
                profit_target: parseFloat(newAcct.profit_target) || 5000,
                drawdown_mode: newAcct.drawdown_mode,
            });
            toast.success(`Account "${newAcct.name.trim()}" created.`);
            setShowNewForm(false);
            setNewAcct({
                name: '',
                account_type: 'PROP_FIRM',
                starting_balance: '100000',
                daily_loss_limit: '2500',
                max_drawdown_limit: '5000',
                profit_target: '5000',
                drawdown_mode: 'TRAILING',
            });
        } catch (err) {
            toast.error(err.response?.data?.non_field_errors?.[0] || 'Could not create trading account.');
        }
    };

    return (
        <div className="glass-card profile-panel-card">
            <div className="profile-panel-header">
                <div>
                    <h3 className="profile-panel-title">Trading Accounts & Risk Rules</h3>
                    <p className="profile-panel-sub">Manage prop evaluations, live capital, and per-account drawdown parameters.</p>
                </div>
                <button
                    type="button"
                    onClick={() => setShowNewForm((s) => !s)}
                    className="btn btn-primary"
                    style={{ padding: '0.5rem 0.95rem', fontSize: '0.8rem' }}
                >
                    <Plus size={15} /> {showNewForm ? 'Close' : 'New Account'}
                </button>
            </div>

            {showNewForm && (
                <form
                    onSubmit={handleCreate}
                    style={{
                        padding: '1.15rem',
                        background: 'var(--surface-100)',
                        border: '1px solid var(--border-bright)',
                        borderRadius: 'var(--radius-md)',
                        marginBottom: '1.25rem',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '0.85rem',
                    }}
                >
                    <div className="profile-form-grid">
                        <div>
                            <label className="profile-label">Account Name *</label>
                            <input
                                className="input-field"
                                placeholder="e.g. FTMO 100K Phase 1"
                                value={newAcct.name}
                                onChange={(e) => setNewAcct((p) => ({ ...p, name: e.target.value }))}
                                required
                                style={{ marginBottom: 0 }}
                            />
                        </div>
                        <div>
                            <label className="profile-label">Environment Type</label>
                            <select
                                className="input-field"
                                value={newAcct.account_type}
                                onChange={(e) => setNewAcct((p) => ({ ...p, account_type: e.target.value }))}
                                style={{ marginBottom: 0 }}
                            >
                                <option value="PROP_FIRM">Prop Firm</option>
                                <option value="DEMO">Demo Account</option>
                                <option value="CHALLENGE">Friend Challenge</option>
                                <option value="LIVE">Live Personal</option>
                            </select>
                        </div>
                        <div>
                            <label className="profile-label">Starting Balance ($)</label>
                            <input
                                className="input-field font-tabular"
                                type="number"
                                step="0.01"
                                value={newAcct.starting_balance}
                                onChange={(e) => setNewAcct((p) => ({ ...p, starting_balance: e.target.value }))}
                                style={{ marginBottom: 0 }}
                            />
                        </div>
                        <div>
                            <label className="profile-label">Daily Loss Limit ($)</label>
                            <input
                                className="input-field font-tabular"
                                type="number"
                                step="0.01"
                                value={newAcct.daily_loss_limit}
                                onChange={(e) => setNewAcct((p) => ({ ...p, daily_loss_limit: e.target.value }))}
                                style={{ marginBottom: 0 }}
                            />
                        </div>
                        <div>
                            <label className="profile-label">Max Drawdown ($)</label>
                            <input
                                className="input-field font-tabular"
                                type="number"
                                step="0.01"
                                value={newAcct.max_drawdown_limit}
                                onChange={(e) => setNewAcct((p) => ({ ...p, max_drawdown_limit: e.target.value }))}
                                style={{ marginBottom: 0 }}
                            />
                        </div>
                        <div>
                            <label className="profile-label">Profit Target ($)</label>
                            <input
                                className="input-field font-tabular"
                                type="number"
                                step="0.01"
                                value={newAcct.profit_target}
                                onChange={(e) => setNewAcct((p) => ({ ...p, profit_target: e.target.value }))}
                                style={{ marginBottom: 0 }}
                            />
                        </div>
                    </div>

                    <div className="mobile-actions-below" style={{ justifyContent: 'flex-end' }}>
                        <button type="button" onClick={() => setShowNewForm(false)} className="btn btn-glass" style={{ padding: '0.45rem 0.9rem', fontSize: '0.8rem' }}>
                            Cancel
                        </button>
                        <button type="submit" disabled={createAccount.isPending} className="btn btn-primary" style={{ padding: '0.45rem 1rem', fontSize: '0.8rem' }}>
                            {createAccount.isPending ? 'Creating...' : 'Create Account'}
                        </button>
                    </div>
                </form>
            )}

            {isLoading ? (
                <div style={{ color: 'var(--text-muted)', fontSize: '0.85rem' }}>Loading trading accounts...</div>
            ) : accounts.length === 0 ? (
                <div style={{ padding: '1.5rem', background: 'var(--surface-100)', border: '1px dashed var(--border-color)', borderRadius: 'var(--radius-md)', textAlign: 'center', color: 'var(--text-muted)', fontSize: '0.85rem' }}>
                    No trading accounts configured yet. Log a trade or click New Account above.
                </div>
            ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                    {accounts.map((acct) => (
                        <div key={acct.id} className="profile-account-row">
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
                                <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
                                    <span style={{ fontWeight: '800', fontSize: '0.95rem', color: 'var(--text-primary)' }}>{acct.name}</span>
                                    <AccountBadge type={acct.account_type} name={acct.account_type.replace('_', ' ')} />
                                    <span style={{ fontSize: '0.68rem', fontWeight: '700', color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                                        {acct.drawdown_mode} DD
                                    </span>
                                </div>
                                <div className="font-tabular" style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem', fontSize: '0.76rem', color: 'var(--text-secondary)' }}>
                                    <span>Balance: <strong>${Number(acct.starting_balance).toLocaleString()}</strong></span>
                                    <span>Daily Limit: <strong>${Number(acct.daily_loss_limit).toLocaleString()}</strong></span>
                                    <span>Max DD: <strong>${Number(acct.max_drawdown_limit).toLocaleString()}</strong></span>
                                    <span>Target: <strong>${Number(acct.profit_target).toLocaleString()}</strong></span>
                                </div>
                            </div>

                            <button
                                type="button"
                                onClick={() => setEditingAccount(acct)}
                                className="btn btn-secondary"
                                style={{ padding: '0.45rem 0.85rem', fontSize: '0.78rem', whiteSpace: 'nowrap' }}
                            >
                                <SlidersHorizontal size={13} /> Configure Rules
                            </button>
                        </div>
                    ))}
                </div>
            )}

            <AccountRuleModal
                isOpen={Boolean(editingAccount)}
                onClose={() => setEditingAccount(null)}
                account={editingAccount}
            />
        </div>
    );
}
