import React, { useState } from 'react';
import { Download, Trash2, AlertTriangle } from 'lucide-react';
import { userService } from '../../../services/api';
import { useDeleteAccountMutation } from '../hooks/useProfile';
import { useAuth } from '../../../context/AuthContext';
import { useToast } from '../../../context/ToastContext';

export default function ProfileDataTab() {
    const [exporting, setExporting] = useState(false);
    const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
    const [confirmPassword, setConfirmPassword] = useState('');
    const deleteMutation = useDeleteAccountMutation();
    const { logout } = useAuth();
    const toast = useToast();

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
        } catch (err) {
            toast.error('Failed to export account data.');
        } finally {
            setExporting(false);
        }
    };

    const handleDeleteAccount = async (e) => {
        e.preventDefault();
        if (!confirmPassword) {
            toast.error('Enter your password to confirm account deletion.');
            return;
        }
        try {
            await deleteMutation.mutateAsync(confirmPassword);
            toast.info('Account permanently deleted.');
            await logout();
        } catch (err) {
            toast.error(err.response?.data?.error || 'Incorrect password or deletion failed.');
        }
    };

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            <div className="glass-card profile-panel-card">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '1rem' }}>
                    <div>
                        <h3 className="profile-panel-title">Data Portability</h3>
                        <p className="profile-panel-sub">Download a complete JSON archive of your profile, trading accounts, strategies, and trade history.</p>
                    </div>
                    <button
                        type="button"
                        onClick={handleExportJson}
                        disabled={exporting}
                        className="btn btn-secondary"
                    >
                        <Download size={15} /> {exporting ? 'Preparing Archive...' : 'Export JSON Archive'}
                    </button>
                </div>
            </div>

            <div className="glass-card profile-panel-card" style={{ borderColor: 'rgba(244, 63, 94, 0.3)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '1rem' }}>
                    <div>
                        <h3 className="profile-panel-title" style={{ color: 'var(--danger)', display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                            <AlertTriangle size={16} /> Danger Zone
                        </h3>
                        <p className="profile-panel-sub">Permanently delete your account, trading accounts, and entire trade ledger. This action cannot be undone.</p>
                    </div>
                    {!showDeleteConfirm && (
                        <button
                            type="button"
                            onClick={() => setShowDeleteConfirm(true)}
                            className="btn"
                            style={{ background: 'var(--danger-bg)', color: 'var(--danger)', border: '1px solid rgba(244, 63, 94, 0.35)' }}
                        >
                            <Trash2 size={15} /> Delete Account
                        </button>
                    )}
                </div>

                {showDeleteConfirm && (
                    <form
                        onSubmit={handleDeleteAccount}
                        style={{
                            marginTop: '1.25rem',
                            paddingTop: '1.25rem',
                            borderTop: '1px solid rgba(244, 63, 94, 0.25)',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '0.85rem',
                        }}
                    >
                        <label className="profile-label" style={{ color: 'var(--danger)' }}>
                            Confirm your current password to permanently erase this account:
                        </label>
                        <input
                            className="input-field"
                            type="password"
                            placeholder="Enter current password"
                            value={confirmPassword}
                            onChange={(e) => setConfirmPassword(e.target.value)}
                            required
                            style={{ marginBottom: 0 }}
                        />
                        <div style={{ display: 'flex', gap: '0.65rem', justifyContent: 'flex-end' }}>
                            <button
                                type="button"
                                onClick={() => { setShowDeleteConfirm(false); setConfirmPassword(''); }}
                                className="btn btn-glass"
                            >
                                Cancel
                            </button>
                            <button
                                type="submit"
                                disabled={deleteMutation.isPending}
                                className="btn"
                                style={{ background: 'var(--danger)', color: '#fff' }}
                            >
                                <Trash2 size={15} /> {deleteMutation.isPending ? 'Deleting...' : 'Permanently Delete'}
                            </button>
                        </div>
                    </form>
                )}
            </div>
        </div>
    );
}
