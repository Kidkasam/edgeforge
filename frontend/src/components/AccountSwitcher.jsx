import React, { useState } from 'react';
import { useAccount } from '../hooks/useAccount';
import { ACCOUNT_TYPES } from '../constants/accounts';
import { Info, X } from 'lucide-react';

export default function AccountSwitcher({ compact = false, className = '' }) {
    const {
        selectedAccountType,
        setSelectedAccountType,
        selectedAccountName,
        setSelectedAccountName,
        accountsSummary,
    } = useAccount();

    const [dismissedBanners, setDismissedBanners] = useState(() => {
        try {
            return JSON.parse(sessionStorage.getItem('dismissed_account_banners') || '{}');
        } catch {
            return {};
        }
    });

    const handleDismissBanner = (type) => {
        setDismissedBanners((prev) => {
            const next = { ...prev, [type]: true };
            try {
                sessionStorage.setItem('dismissed_account_banners', JSON.stringify(next));
            } catch {
                // Ignore sessionStorage restrictions in private browsing modes.
            }
            return next;
        });
    };

    const summaryMap = React.useMemo(() => {
        const map = {};
        let totalCount = 0;
        if (Array.isArray(accountsSummary)) {
            accountsSummary.forEach((item) => {
                if (item && item.account_type) {
                    map[item.account_type] = item;
                    totalCount += item.trades_count || 0;
                }
            });
        }
        map.ALL = { trades_count: totalCount };
        return map;
    }, [accountsSummary]);

    const currentSubAccounts = React.useMemo(() => {
        if (!Array.isArray(accountsSummary)) return [];
        if (selectedAccountType === 'ALL') {
            const allSubs = [];
            const seen = new Set();
            accountsSummary.forEach((item) => {
                if (!item) return;
                if (Array.isArray(item.sub_accounts) && item.sub_accounts.length > 0) {
                    item.sub_accounts.forEach((s) => {
                        const sName = typeof s === 'string' ? s : s?.name;
                        if (sName && !seen.has(sName)) {
                            seen.add(sName);
                            allSubs.push(typeof s === 'string' ? { name: s, trades_count: 0, total_pnl: 0 } : s);
                        }
                    });
                } else if (Array.isArray(item.account_names)) {
                    item.account_names.forEach((n) => {
                        const nName = typeof n === 'string' ? n : n?.name;
                        if (nName && !seen.has(nName)) {
                            seen.add(nName);
                            allSubs.push({ name: nName, trades_count: 0, total_pnl: 0 });
                        }
                    });
                }
            });
            return allSubs;
        }
        const item = summaryMap[selectedAccountType];
        if (Array.isArray(item?.sub_accounts) && item.sub_accounts.length > 0) {
            return item.sub_accounts.map((s) => (typeof s === 'string' ? { name: s, trades_count: 0, total_pnl: 0 } : s));
        }
        return (Array.isArray(item?.account_names) ? item.account_names : []).map((n) => ({
            name: typeof n === 'string' ? n : n?.name || 'Account',
            trades_count: 0,
            total_pnl: 0,
        }));
    }, [selectedAccountType, summaryMap, accountsSummary]);

    const activeConfig = ACCOUNT_TYPES.find((a) => a.key === selectedAccountType) || ACCOUNT_TYPES[0];

    return (
        <div className={`account-switcher-container ${compact ? 'compact' : ''} ${className}`}>
            <div className="account-switcher-header">
                <div className="account-tabs" role="tablist" aria-label="Account type filter">
                    {ACCOUNT_TYPES.map((type) => {
                        const isSelected = selectedAccountType === type.key;
                        const count = summaryMap[type.key]?.trades_count ?? 0;

                        return (
                            <button
                                key={type.key}
                                type="button"
                                role="tab"
                                aria-selected={isSelected}
                                onClick={() => {
                                    setSelectedAccountType(type.key);
                                    setSelectedAccountName('ALL');
                                }}
                                className={`account-tab-btn ${isSelected ? 'active' : ''}`}
                            >
                                <span>{type.label}</span>
                                {count > 0 && (
                                    <span className="account-tab-count font-tabular">{count}</span>
                                )}
                            </button>
                        );
                    })}
                </div>
            </div>

            {currentSubAccounts.length > 0 && (
                <div className="account-sub-pills-row">
                    <span className="sub-pills-label">Accounts:</span>
                    <button
                        type="button"
                        onClick={() => setSelectedAccountName('ALL')}
                        className={`sub-pill-btn ${selectedAccountName === 'ALL' ? 'active' : ''}`}
                    >
                        All {activeConfig.label}
                    </button>
                    {currentSubAccounts.map((sub, idx) => {
                        if (!sub) return null;
                        const subName = typeof sub === 'string' ? sub : (sub.name || `Account ${idx + 1}`);
                        const isSelected = selectedAccountName === subName;
                        const pnl = Number(sub?.total_pnl || 0);
                        const isPos = pnl >= 0;
                        const count = Number(sub?.trades_count || 0);
                        const wr = sub?.win_rate != null ? Number(sub.win_rate) : null;
                        return (
                            <button
                                key={subName || idx}
                                type="button"
                                onClick={() => setSelectedAccountName(subName)}
                                className={`sub-pill-btn ${isSelected ? 'active' : ''}`}
                            >
                                <span className="sub-pill-name">{subName}</span>
                                {count > 0 && (
                                    <span className={`sub-pill-stat font-tabular ${isPos ? 'text-pos' : 'text-neg'}`}>
                                        {isPos ? '+$' : '-$'}{Math.abs(Math.round(pnl))}
                                        {wr != null ? ` · ${wr}%` : ''}
                                    </span>
                                )}
                            </button>
                        );
                    })}
                </div>
            )}

            {!compact && selectedAccountType !== 'ALL' && !dismissedBanners[selectedAccountType] && (
                <div className="account-context-banner">
                    <Info size={14} className="account-banner-icon" />
                    <div className="account-banner-text">
                        {selectedAccountType === 'PROP_FIRM' && (
                            <span>
                                <strong>Prop Firm filter active:</strong> Metrics include evaluation and funded accounts only.
                            </span>
                        )}
                        {selectedAccountType === 'DEMO' && (
                            <span>
                                <strong>Demo filter active:</strong> Forward-test trades are isolated from live and prop metrics.
                            </span>
                        )}
                        {selectedAccountType === 'CHALLENGE' && (
                            <span>
                                <strong>Challenge filter active:</strong> Competition trades are excluded from core account metrics.
                            </span>
                        )}
                        {selectedAccountType === 'LIVE' && (
                            <span>
                                <strong>Live filter active:</strong> Showing personal live capital trades only.
                            </span>
                        )}
                    </div>
                    <button
                        type="button"
                        onClick={() => handleDismissBanner(selectedAccountType)}
                        className="account-banner-dismiss-btn"
                        title="Dismiss note"
                        aria-label="Dismiss note"
                    >
                        <X size={13} />
                    </button>
                </div>
            )}
        </div>
    );
}
