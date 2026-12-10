import React, { useEffect, useState } from 'react';
import { User, Mail, Globe, DollarSign, Clock, Percent, Save, CheckCircle2, AlertTriangle, Send } from 'lucide-react';
import { useUpdateProfileMutation, useResendVerificationMutation } from '../hooks/useProfile';
import { useToast } from '../../../context/ToastContext';

const TIMEZONES = [
    'UTC',
    'America/New_York',
    'America/Chicago',
    'Europe/London',
    'Europe/Berlin',
    'Asia/Dubai',
    'Asia/Tokyo',
    'Asia/Singapore',
    'Australia/Sydney',
];

export default function ProfileIdentityTab({ profile }) {
    const updateMutation = useUpdateProfileMutation();
    const resendMutation = useResendVerificationMutation();
    const toast = useToast();

    const [form, setForm] = useState({
        display_name: '',
        email: '',
        timezone: 'UTC',
        preferred_currency: 'USD',
        default_session: 'NY',
        default_risk_pct: '1.00',
        bio: '',
    });

    useEffect(() => {
        if (profile) {
            setForm({
                display_name: profile.display_name || '',
                email: profile.email || '',
                timezone: profile.timezone || 'UTC',
                preferred_currency: profile.preferred_currency || 'USD',
                default_session: profile.default_session || 'NY',
                default_risk_pct: String(profile.default_risk_pct ?? '1.00'),
                bio: profile.bio || '',
            });
        }
    }, [profile]);

    const handleSubmit = async (e) => {
        e.preventDefault();
        try {
            await updateMutation.mutateAsync({
                ...form,
                default_risk_pct: parseFloat(form.default_risk_pct) || 1.0,
            });
            toast.success('Identity and trading preferences saved.');
        } catch (err) {
            const msg = err.response?.data?.email?.[0]
                || err.response?.data?.default_risk_pct?.[0]
                || err.response?.data?.error
                || 'Failed to update profile.';
            toast.error(msg);
        }
    };

    const handleResendVerification = async () => {
        try {
            const res = await resendMutation.mutateAsync();
            toast.success(res?.message || 'Verification email sent.');
        } catch (err) {
            toast.error(err.response?.data?.detail || 'Could not send verification email.');
        }
    };

    return (
        <div className="glass-card profile-panel-card">
            <div className="profile-panel-header">
                <div>
                    <h3 className="profile-panel-title">Identity & Trading Preferences</h3>
                    <p className="profile-panel-sub">Configure your trader identity, recovery email, and default execution parameters.</p>
                </div>
            </div>

            {!profile?.email_verified && (
                <div className="profile-verify-alert">
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem' }}>
                        <AlertTriangle size={16} style={{ color: 'var(--warning)', flexShrink: 0 }} />
                        <span>
                            <strong>Email not verified:</strong> Verify <strong>{profile?.email}</strong> to secure account recovery.
                        </span>
                    </div>
                    <button
                        type="button"
                        onClick={handleResendVerification}
                        disabled={resendMutation.isPending}
                        className="btn btn-secondary"
                        style={{ padding: '0.35rem 0.75rem', fontSize: '0.76rem' }}
                    >
                        <Send size={13} /> {resendMutation.isPending ? 'Sending...' : 'Send Verification'}
                    </button>
                </div>
            )}

            <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
                <div className="profile-form-grid">
                    <div>
                        <label className="profile-label">
                            <User size={13} /> Username
                        </label>
                        <input
                            className="input-field"
                            value={profile?.username || ''}
                            disabled
                            style={{ opacity: 0.6, cursor: 'not-allowed', marginBottom: 0 }}
                        />
                    </div>
                    <div>
                        <label className="profile-label">
                            <User size={13} /> Display Name
                        </label>
                        <input
                            className="input-field"
                            placeholder="e.g. Alex Mercer"
                            value={form.display_name}
                            onChange={(e) => setForm((p) => ({ ...p, display_name: e.target.value }))}
                            style={{ marginBottom: 0 }}
                        />
                    </div>
                </div>

                <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
                        <label className="profile-label" style={{ marginBottom: 0 }}>
                            <Mail size={13} /> Email Address
                        </label>
                        {profile?.email_verified && (
                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem', fontSize: '0.72rem', fontWeight: '700', color: 'var(--success)' }}>
                                <CheckCircle2 size={13} /> Verified
                            </span>
                        )}
                    </div>
                    <input
                        className="input-field"
                        type="email"
                        value={form.email}
                        onChange={(e) => setForm((p) => ({ ...p, email: e.target.value }))}
                        required
                        style={{ marginBottom: 0 }}
                    />
                </div>

                <div className="profile-form-grid">
                    <div>
                        <label className="profile-label">
                            <Globe size={13} /> Timezone
                        </label>
                        <select
                            className="input-field"
                            value={form.timezone}
                            onChange={(e) => setForm((p) => ({ ...p, timezone: e.target.value }))}
                            style={{ marginBottom: 0 }}
                        >
                            {TIMEZONES.map((tz) => (
                                <option key={tz} value={tz}>{tz}</option>
                            ))}
                        </select>
                    </div>
                    <div>
                        <label className="profile-label">
                            <DollarSign size={13} /> Base Currency
                        </label>
                        <select
                            className="input-field"
                            value={form.preferred_currency}
                            onChange={(e) => setForm((p) => ({ ...p, preferred_currency: e.target.value }))}
                            style={{ marginBottom: 0 }}
                        >
                            <option value="USD">USD ($)</option>
                            <option value="EUR">EUR (€)</option>
                            <option value="GBP">GBP (£)</option>
                            <option value="JPY">JPY (¥)</option>
                        </select>
                    </div>
                    <div>
                        <label className="profile-label">
                            <Clock size={13} /> Default Session
                        </label>
                        <select
                            className="input-field"
                            value={form.default_session}
                            onChange={(e) => setForm((p) => ({ ...p, default_session: e.target.value }))}
                            style={{ marginBottom: 0 }}
                        >
                            <option value="NY">New York (NY)</option>
                            <option value="LONDON">London</option>
                            <option value="ASIA">Asian</option>
                        </select>
                    </div>
                    <div>
                        <label className="profile-label">
                            <Percent size={13} /> Standard Risk Per Trade (%)
                        </label>
                        <input
                            className="input-field font-tabular"
                            type="number"
                            step="0.05"
                            min="0.05"
                            max="25"
                            value={form.default_risk_pct}
                            onChange={(e) => setForm((p) => ({ ...p, default_risk_pct: e.target.value }))}
                            style={{ marginBottom: 0 }}
                        />
                    </div>
                </div>

                <div>
                    <label className="profile-label">Trading Desk Mandate / Notes</label>
                    <textarea
                        className="input-field"
                        rows={3}
                        maxLength={500}
                        placeholder="Primary setups, max daily trades, prop firm evaluation rules..."
                        value={form.bio}
                        onChange={(e) => setForm((p) => ({ ...p, bio: e.target.value }))}
                        style={{ marginBottom: 0, resize: 'vertical' }}
                    />
                </div>

                <div className="profile-panel-action-row" style={{ display: 'flex', justifyContent: 'flex-end' }}>
                    <button
                        type="submit"
                        disabled={updateMutation.isPending}
                        className="btn btn-primary"
                        style={{ padding: '0.7rem 1.5rem' }}
                    >
                        <Save size={15} /> {updateMutation.isPending ? 'Saving...' : 'Save Preferences'}
                    </button>
                </div>
            </form>
        </div>
    );
}
