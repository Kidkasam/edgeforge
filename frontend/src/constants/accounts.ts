export interface AccountTypeConfig {
    key: string;
    label: string;
    code: string;
    color: string;
    icon: string;
    badge?: string;
}

export const ACCOUNT_TYPES: AccountTypeConfig[] = [
    { key: 'ALL', label: 'All Accounts', code: 'ALL', color: '#818cf8', icon: 'layers' },
    { key: 'PROP_FIRM', label: 'Prop Firm', code: 'PROP_FIRM', color: '#a855f7', icon: 'shield', badge: 'Prop Evaluation / Funded' },
    { key: 'DEMO', label: 'Demo Test', code: 'DEMO', color: '#06b6d4', icon: 'flask', badge: 'Forward-Test / Paper' },
    { key: 'CHALLENGE', label: 'Friend Challenge', code: 'CHALLENGE', color: '#f59e0b', icon: 'swords', badge: 'Competitions & Challenges' },
    { key: 'LIVE', label: 'Live Personal', code: 'LIVE', color: '#10b981', icon: 'trending', badge: 'Personal Capital' },
];

export const getAccountConfig = (type?: string): AccountTypeConfig => {
    return (
        ACCOUNT_TYPES.find((a) => a.key === type) || {
            key: type || 'PROP_FIRM',
            label: type || 'Prop Firm',
            code: type || 'PROP_FIRM',
            color: '#a855f7',
            icon: 'shield',
            badge: 'Account',
        }
    );
};
