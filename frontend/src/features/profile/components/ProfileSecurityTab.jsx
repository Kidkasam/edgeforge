import React, { useState } from 'react';
import { Lock, KeyRound, Eye, EyeOff, LogOut } from 'lucide-react';
import PasswordStrengthBar from '../../../components/PasswordStrengthBar';
import { useChangePasswordMutation } from '../hooks/useProfile';
import { useAuth } from '../../../context/AuthContext';
import { useToast } from '../../../context/ToastContext';

export default function ProfileSecurityTab() {
    const changePasswordMutation = useChangePasswordMutation();
    const { logout } = useAuth();
    const toast = useToast();

    const [currentPassword, setCurrentPassword] = useState('');
    const [newPassword, setNewPassword] = useState('');
    const [confirmPassword, setConfirmPassword] = useState('');
    const [showPasswords, setShowPasswords] = useState(false);

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (newPassword.length < 8) {
            toast.error('New password must be at least 8 characters long.');
            return;
        }
        if (newPassword !== confirmPassword) {
            toast.error('New password and confirmation do not match.');
            return;
        }

        try {
            await changePasswordMutation.mutateAsync({
                current_password: currentPassword,
                new_password: newPassword,
            });
            setCurrentPassword('');
            setNewPassword('');
            setConfirmPassword('');
            toast.success('Password updated and other active sessions signed out.');
        } catch (err) {
            toast.error(err.response?.data?.error || 'Unable to change password.');
        }
    };

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            <div className="glass-card profile-panel-card">
                <div className="profile-panel-header">
                    <div>
                        <h3 className="profile-panel-title">Change Password</h3>
                        <p className="profile-panel-sub">Updating your password rotates your API token and revokes other active sessions.</p>
                    </div>
                    <button
                        type="button"
                        onClick={() => setShowPasswords((s) => !s)}
                        className="btn btn-glass"
                        style={{ padding: '0.4rem 0.75rem', fontSize: '0.76rem' }}
                    >
                        {showPasswords ? <EyeOff size={14} /> : <Eye size={14} />}
                        {showPasswords ? 'Hide' : 'Show'}
                    </button>
                </div>

                <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                    <div>
                        <label className="profile-label"><Lock size={13} /> Current Password</label>
                        <input
                            className="input-field"
                            type={showPasswords ? 'text' : 'password'}
                            value={currentPassword}
                            onChange={(e) => setCurrentPassword(e.target.value)}
                            required
                            style={{ marginBottom: 0 }}
                        />
                    </div>

                    <div className="profile-form-grid">
                        <div>
                            <label className="profile-label"><Lock size={13} /> New Password</label>
                            <input
                                className="input-field"
                                type={showPasswords ? 'text' : 'password'}
                                value={newPassword}
                                onChange={(e) => setNewPassword(e.target.value)}
                                required
                                style={{ marginBottom: 0 }}
                            />
                        </div>
                        <div>
                            <label className="profile-label"><Lock size={13} /> Confirm New Password</label>
                            <input
                                className="input-field"
                                type={showPasswords ? 'text' : 'password'}
                                value={confirmPassword}
                                onChange={(e) => setConfirmPassword(e.target.value)}
                                required
                                style={{ marginBottom: 0 }}
                            />
                        </div>
                    </div>

                    <PasswordStrengthBar password={newPassword} />

                    <div className="profile-panel-action-row" style={{ display: 'flex', justifyContent: 'flex-end' }}>
                        <button
                            type="submit"
                            disabled={changePasswordMutation.isPending}
                            className="btn btn-primary"
                            style={{ padding: '0.7rem 1.4rem' }}
                        >
                            <KeyRound size={15} /> {changePasswordMutation.isPending ? 'Updating...' : 'Update Password'}
                        </button>
                    </div>
                </form>
            </div>

            <div className="glass-card profile-panel-card">
                <div className="mobile-actions-below" style={{ justifyContent: 'space-between', gap: '1rem' }}>
                    <div>
                        <h3 className="profile-panel-title">Active Session Control</h3>
                        <p className="profile-panel-sub">Sign out and revoke your active authentication token on the server.</p>
                    </div>
                    <button
                        type="button"
                        onClick={() => logout()}
                        className="btn btn-secondary"
                        style={{ color: 'var(--danger)', borderColor: 'rgba(244, 63, 94, 0.35)' }}
                    >
                        <LogOut size={15} /> Sign Out Everywhere
                    </button>
                </div>
            </div>
        </div>
    );
}
