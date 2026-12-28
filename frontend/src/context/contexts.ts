import { createContext } from 'react';
import type { AccountTypeConfig } from '../constants/accounts';

export interface AuthContextValue {
    token: string | null;
    username: string | null;
    isAuthenticated: boolean;
    isInitializing: boolean;
    login: (usernameInput: string, password: string) => Promise<{ access: string; username: string }>;
    setAuthSession: (newToken: string | null, newUsername: string | null) => void;
    logout: () => Promise<void>;
}

export interface ThemeContextValue {
    theme: string;
    toggleTheme: () => void;
}

export interface ToastContextValue {
    success: (msg: string, duration?: number) => void;
    error: (msg: string, duration?: number) => void;
    info: (msg: string, duration?: number) => void;
}

export interface AccountContextValue {
    selectedAccountType: string;
    setSelectedAccountType: (type: string) => void;
    selectedAccountName: string;
    setSelectedAccountName: (name: string) => void;
    accountParams: Record<string, string>;
    accountsSummary: Array<Record<string, unknown>>;
    combinedSummary: Record<string, unknown> | null;
    refreshAccountsSummary: () => Promise<unknown>;
    isLoadingSummary: boolean;
    getAccountConfig: (type?: string) => AccountTypeConfig;
    ACCOUNT_TYPES: AccountTypeConfig[];
}

export const AuthContext = createContext<AuthContextValue | undefined>(undefined);
export const ThemeContext = createContext<ThemeContextValue>({ theme: 'dark', toggleTheme: () => {} });
export const ToastContext = createContext<ToastContextValue | undefined>(undefined);
export const AccountContext = createContext<AccountContextValue | undefined>(undefined);
