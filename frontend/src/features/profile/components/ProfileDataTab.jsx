import React, { useState } from 'react';
import { Download } from 'lucide-react';
import { userService } from '../../../services/api';
import { useToast } from '../../../context/ToastContext';

export default function ProfileDataTab() {
    const [exporting, setExporting] = useState(false);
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

    return (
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
    );
}
