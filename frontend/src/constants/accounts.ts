export interface AccountTypeConfig {
    key: string;
    label: string;
    code: string;
    color: string;
    icon: string;
    badge?: string;
}

export const ACCOUNT_TYPES: AccountTypeConfig[] = [
    { key: 'ALL', label: 'All Accounts', code: 'ALL', color: 'var(--primary-light)', icon: 'layers' },
    { key: 'PROP_FIRM', label: 'Prop Firm', code: 'PROP_FIRM', color: 'var(--text-primary)', icon: 'shield', badge: 'Evaluation / Funded' },
    { key: 'DEMO', label: 'Demo', code: 'DEMO', color: 'var(--text-secondary)', icon: 'flask', badge: 'Paper / Forward Test' },
    { key: 'CHALLENGE', label: 'Challenge', code: 'CHALLENGE', color: 'var(--warning)', icon: 'swords', badge: 'Competition' },
    { key: 'LIVE', label: 'Live', code: 'LIVE', color: 'var(--success)', icon: 'trending', badge: 'Personal Capital' },
];

export const getAccountConfig = (type?: string): AccountTypeConfig => {
    return (
        ACCOUNT_TYPES.find((a) => a.key === type) || {
            key: type || 'PROP_FIRM',
            label: type || 'Prop Firm',
            code: type || 'PROP_FIRM',
            color: 'var(--text-primary)',
            icon: 'shield',
            badge: 'Account',
        }
    );
};
