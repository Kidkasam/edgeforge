import React, { useState } from 'react';
import {
    User, Shield, KeyRound, Database, LogOut,
    CheckCircle2, AlertTriangle, Calendar,
} from 'lucide-react';
import Loader from '../components/Loader';
import { useAuth } from '../context/AuthContext';
import { useProfileQuery } from '../features/profile/hooks/useProfile';
import ProfileIdentityTab from '../features/profile/components/ProfileIdentityTab';
import ProfileAccountsTab from '../features/profile/components/ProfileAccountsTab';
import ProfileSecurityTab from '../features/profile/components/ProfileSecurityTab';
import ProfileDataTab from '../features/profile/components/ProfileDataTab';
import '../features/profile/Profile.css';

const TABS = [
    { key: 'identity', label: 'Identity & Preferences', Icon: User },
    { key: 'accounts', label: 'Accounts & Prop Rules', Icon: Shield },
    { key: 'security', label: 'Security & Sessions', Icon: KeyRound },
    { key: 'data', label: 'Data & Export', Icon: Database },
];

export default function Profile() {
    const [activeTab, setActiveTab] = useState('identity');
    const { data: profile, isLoading } = useProfileQuery();
    const { logout } = useAuth();

    if (isLoading) {
        return <Loader text="Loading Trader Profile" fullScreen />;
    }

    const displayTitle = profile?.display_name || profile?.username || 'Trader';
    const initials = displayTitle.slice(0, 2).toUpperCase();
    const stats = profile?.stats || {};
    const lifetimePnl = Number(stats.lifetime_pnl || 0);

    return (
        <div className="profile-shell">
            {/* ─── Profile Summary & Telemetry Header ─── */}
            <div className="glass-card profile-header-card">
                <div className="profile-header-top">
                    <div className="profile-identity-block">
                        <div className="profile-avatar-box">{initials}</div>
                        <div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
                                <h2 className="profile-username">{displayTitle}</h2>
                                <span className={`profile-status-tag ${profile?.email_verified ? 'verified' : 'unverified'}`}>
                                    {profile?.email_verified ? <CheckCircle2 size={11} /> : <AlertTriangle size={11} />}
                                    {profile?.email_verified ? 'Verified' : 'Unverified Email'}
                                </span>
                            </div>
                            <div className="profile-meta-row font-tabular">
                                <span>@{profile?.username}</span>
                                <span>{profile?.email}</span>
                                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
                                    <Calendar size={12} />
                                    Joined {profile?.date_joined ? new Date(profile.date_joined).toLocaleDateString('en-US', { month: 'short', year: 'numeric' }) : '—'}
                                </span>
                            </div>
                        </div>
                    </div>

                    <button
                        type="button"
                        onClick={() => logout()}
                        className="btn btn-secondary profile-signout-btn"
                        style={{ color: 'var(--danger)', borderColor: 'rgba(244, 63, 94, 0.35)' }}
                    >
                        <LogOut size={15} /> Sign Out
                    </button>
                </div>

                <div className="profile-stats-strip font-tabular">
                    <div className="profile-stat-cell">
                        <span className="profile-stat-lbl">Total Executions</span>
                        <span className="profile-stat-val">{stats.total_trades || 0}</span>
                    </div>
                    <div className="profile-stat-cell">
                        <span className="profile-stat-lbl">Lifetime Net PnL</span>
                        <span className={`profile-stat-val ${lifetimePnl >= 0 ? 'text-pos' : 'text-neg'}`}>
                            {lifetimePnl >= 0 ? '+' : ''}${lifetimePnl.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                        </span>
                    </div>
                    <div className="profile-stat-cell">
                        <span className="profile-stat-lbl">Lifetime Win Rate</span>
                        <span className="profile-stat-val">{stats.win_rate || 0}%</span>
                    </div>
                    <div className="profile-stat-cell">
                        <span className="profile-stat-lbl">Trading Accounts</span>
                        <span className="profile-stat-val">{stats.total_accounts || 0}</span>
                    </div>
                    <div className="profile-stat-cell">
                        <span className="profile-stat-lbl">Strategies</span>
                        <span className="profile-stat-val">{stats.total_strategies || 0}</span>
                    </div>
                </div>
            </div>

            {/* ─── Settings Navigation Rail + Active Panel ─── */}
            <div className="profile-layout-grid">
                <div className="glass-card profile-nav-rail">
                    {TABS.map(({ key, label, Icon }) => (
                        <button
                            key={key}
                            type="button"
                            onClick={() => setActiveTab(key)}
                            className={`profile-tab-btn ${activeTab === key ? 'active' : ''}`}
                        >
                            <Icon size={16} />
                            <span>{label}</span>
                        </button>
                    ))}
                </div>

                <div>
                    {activeTab === 'identity' && <ProfileIdentityTab profile={profile} />}
                    {activeTab === 'accounts' && <ProfileAccountsTab />}
                    {activeTab === 'security' && <ProfileSecurityTab />}
                    {activeTab === 'data' && <ProfileDataTab />}
                </div>
            </div>
        </div>
    );
}
