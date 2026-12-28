import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Download, Key, Share2, Trash2, Plus, Database, CreditCard, Bell } from 'lucide-react';
import {
    accountService,
    onboardingService,
    shareService,
    syncKeyService,
    userService,
} from '../../../services/api';
import { useToast } from '../../../hooks/useToast';
import { invalidateTradingQueries } from '../../../lib/queryClient';
import '../../../features/platform/Platform.css';

export default function ProfileDataTab() {
    const [exporting, setExporting] = useState(false);
    const toast = useToast();

    const { data: accounts = [] } = useQuery({
        queryKey: ['accounts', 'list'],
        queryFn: accountService.getAccounts,
    });
    const { data: shareLinks = [], refetch: refetchShares } = useQuery({
        queryKey: ['share-links'],
        queryFn: shareService.getLinks,
    });
    const { data: syncKeys = [], refetch: refetchKeys } = useQuery({
        queryKey: ['sync-keys'],
        queryFn: syncKeyService.getKeys,
    });
    const { data: billingStatus, refetch: refetchBilling } = useQuery({
        queryKey: ['billing-status'],
        queryFn: onboardingService.getBillingStatus,
    });

    const [shareTitle, setShareTitle] = useState('Verified Track Record');
    const [hideDollars, setHideDollars] = useState(true);
    const [showNotes, setShowNotes] = useState(false);

    const [keyLabel, setKeyLabel] = useState('MT5 EA Sync');
    const [keyAccountId, setKeyAccountId] = useState('');
    const [revealedKey, setRevealedKey] = useState('');

    const [webhookUrl, setWebhookUrl] = useState('');

    const handleExportJson = async () => {
        try {
            setExporting(true);
            const payload = await userService.exportData();
            const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const link = document.createElement('a');
            link.href = url;
            link.download = `edgeforge_backup_${new Date().toISOString().split('T')[0]}.json`;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
            URL.revokeObjectURL(url);
            toast.success('Full account archive exported.');
        } catch {
            toast.error('Failed to export account data.');
        } finally {
            setExporting(false);
        }
    };

    const handleCreateShare = async (e) => {
        e.preventDefault();
        try {
            await shareService.createLink({
                title: shareTitle.trim() || 'Verified Track Record',
                hide_dollar_amounts: hideDollars,
                show_r_multiples: true,
                show_trade_notes: showNotes,
            });
            toast.success('Read-only share link created.');
            await refetchShares();
        } catch {
            toast.error('Could not create share link.');
        }
    };

    const handleCreateKey = async (e) => {
        e.preventDefault();
        const acctId = Number(keyAccountId || accounts[0]?.id);
        if (!acctId) {
            toast.error('Create a trading account first.');
            return;
        }
        try {
            const created = await syncKeyService.createKey({ account: acctId, label: keyLabel.trim() || 'Broker Sync' });
            setRevealedKey(created.raw_key || '');
            toast.success('Sync key generated. Copy it now—it will not be shown again.');
            await refetchKeys();
        } catch {
            toast.error('Failed to generate sync key.');
        }
    };

    const handleSaveWebhook = async (e) => {
        e.preventDefault();
        try {
            await userService.updateProfile({ alert_webhook_url: webhookUrl.trim() });
            toast.success('Alert webhook URL saved.');
        } catch {
            toast.error('Webhook URL must use HTTPS.');
        }
    };

    const handleSeedSample = async () => {
        try {
            const res = await onboardingService.seedSample();
            toast.success(res.message);
            await invalidateTradingQueries();
            await refetchBilling();
        } catch {
            toast.error('Could not seed sample workspace.');
        }
    };

    const handleClearSample = async () => {
        try {
            const res = await onboardingService.clearSample();
            toast.info(res.message);
            await invalidateTradingQueries();
            await refetchBilling();
        } catch {
            toast.error('Could not clear sample trades.');
        }
    };

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            <div className="glass-card profile-panel-card">
                <div className="mobile-actions-below" style={{ justifyContent: 'space-between', gap: '1rem' }}>
                    <div>
                        <h3 className="profile-panel-title">Data Portability</h3>
                        <p className="profile-panel-sub">Download a complete JSON archive of your profile, trading accounts, strategies, and trade history.</p>
                    </div>
                    <button type="button" onClick={handleExportJson} disabled={exporting} className="btn btn-secondary">
                        <Download size={15} /> {exporting ? 'Preparing Archive...' : 'Export JSON Archive'}
                    </button>
                </div>
            </div>

            <div className="glass-card profile-panel-card">
                <h3 className="profile-panel-title"><Share2 size={15} /> Verified Read-Only Share Links</h3>
                <p className="profile-panel-sub">Share performance stats with mentors or investors while optionally redacting dollar amounts.</p>
                <form onSubmit={handleCreateShare} style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', marginTop: '0.85rem' }}>
                    <input className="input-field" value={shareTitle} onChange={(e) => setShareTitle(e.target.value)} placeholder="Report Title" />
                    <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                        <label><input type="checkbox" checked={hideDollars} onChange={(e) => setHideDollars(e.target.checked)} /> Hide dollar amounts (show R-multiples)</label>
                        <label><input type="checkbox" checked={showNotes} onChange={(e) => setShowNotes(e.target.checked)} /> Show trade notes</label>
                    </div>
                    <button type="submit" className="btn btn-primary" style={{ alignSelf: 'flex-start' }}>
                        <Plus size={14} /> Create Share Link
                    </button>
                </form>

                {shareLinks.length > 0 && (
                    <div className="platform-table-wrap" style={{ marginTop: '0.9rem' }}>
                        <table className="platform-table">
                            <thead><tr><th>Title</th><th>URL</th><th>Privacy</th><th className="num">Action</th></tr></thead>
                            <tbody>
                                {shareLinks.map((link) => (
                                    <tr key={link.id}>
                                        <td>{link.title}</td>
                                        <td><a href={`/share/${link.token}`} target="_blank" rel="noreferrer">/share/{link.token.slice(0, 10)}...</a></td>
                                        <td>{link.hide_dollar_amounts ? 'R-Only' : 'Full USD'}</td>
                                        <td className="num">
                                            <button type="button" className="btn btn-glass" onClick={async () => { await shareService.deleteLink(link.id); await refetchShares(); }}>
                                                <Trash2 size={13} />
                                            </button>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </div>

            <div className="glass-card profile-panel-card">
                <h3 className="profile-panel-title"><Key size={15} /> Broker Webhook Sync Keys</h3>
                <p className="profile-panel-sub">Push closed trades idempotently to <code>POST /api/v1/integrations/webhook/</code> with header <code>X-EdgeForge-Sync-Key</code>.</p>
                <form onSubmit={handleCreateKey} style={{ display: 'flex', flexWrap: 'wrap', gap: '0.65rem', marginTop: '0.85rem' }}>
                    <input className="input-field" style={{ flex: 2 }} value={keyLabel} onChange={(e) => setKeyLabel(e.target.value)} placeholder="Key Label" />
                    <select className="input-field" style={{ flex: 1 }} value={keyAccountId} onChange={(e) => setKeyAccountId(e.target.value)}>
                        {accounts.map((a) => <option key={a.id} value={String(a.id)}>{a.name}</option>)}
                    </select>
                    <button type="submit" className="btn btn-secondary"><Plus size={14} /> Generate Key</button>
                </form>
                {revealedKey && (
                    <div style={{ marginTop: '0.75rem', padding: '0.75rem', background: 'var(--surface-100)', border: '1px solid var(--border-bright)', borderRadius: '4px', fontFamily: 'monospace', fontSize: '0.78rem', wordBreak: 'break-all' }}>
                        Copy once: <strong>{revealedKey}</strong>
                    </div>
                )}
                {syncKeys.length > 0 && (
                    <div className="platform-table-wrap" style={{ marginTop: '0.9rem' }}>
                        <table className="platform-table">
                            <thead><tr><th>Label</th><th>Account</th><th>Prefix</th><th className="num">Action</th></tr></thead>
                            <tbody>
                                {syncKeys.map((k) => (
                                    <tr key={k.id}>
                                        <td>{k.label}</td>
                                        <td>{k.account_name}</td>
                                        <td className="font-tabular">{k.key_prefix}...</td>
                                        <td className="num">
                                            <button type="button" className="btn btn-glass" onClick={async () => { await syncKeyService.deleteKey(k.id); await refetchKeys(); }}>
                                                <Trash2 size={13} />
                                            </button>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </div>

            <div className="glass-card profile-panel-card">
                <h3 className="profile-panel-title"><Bell size={15} /> Outbound Risk Alert Webhook</h3>
                <p className="profile-panel-sub">Optional HTTPS endpoint (Discord/Slack/custom) notified when drawdown hits caution, breach, or target.</p>
                <form onSubmit={handleSaveWebhook} style={{ display: 'flex', gap: '0.65rem', marginTop: '0.75rem', flexWrap: 'wrap' }}>
                    <input className="input-field" style={{ flex: 1 }} type="url" placeholder="https://hooks.example.com/..." value={webhookUrl} onChange={(e) => setWebhookUrl(e.target.value)} />
                    <button type="submit" className="btn btn-secondary">Save Webhook</button>
                </form>
            </div>

            <div className="glass-card profile-panel-card">
                <div className="mobile-actions-below" style={{ justifyContent: 'space-between', gap: '1rem' }}>
                    <div>
                        <h3 className="profile-panel-title"><Database size={15} /> Onboarding Sample Workspace</h3>
                        <p className="profile-panel-sub">Load clearly labeled demo trades, playbooks, mistakes, and journal notes—or remove only sample rows at any time.</p>
                    </div>
                    <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                        <button type="button" onClick={handleSeedSample} className="btn btn-secondary">Seed Sample Data</button>
                        {billingStatus?.has_sample_trades && (
                            <button type="button" onClick={handleClearSample} className="btn btn-glass">Remove Sample Data</button>
                        )}
                    </div>
                </div>
            </div>

            <div className="glass-card profile-panel-card">
                <h3 className="profile-panel-title"><CreditCard size={15} /> Subscription & Entitlements</h3>
                <p className="profile-panel-sub font-tabular">
                    Plan: <strong>{billingStatus?.subscription?.plan || 'FREE'}</strong> | Status: <strong>{billingStatus?.subscription?.status || 'active'}</strong> | Billing Gate: {billingStatus?.billing_enabled ? 'Enabled' : 'Disabled (Full Access)'}
                </p>
            </div>
        </div>
    );
}
