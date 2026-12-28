import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { authService } from '../services/api';
import { queryClient } from '../lib/queryClient';
import { clearAccessToken, getAccessToken, setAccessToken } from '../lib/tokenStore';
import { AuthContext, type AuthContextValue } from './contexts';

function resetScopedAccountStorage() {
    try {
        const keysToRemove: string[] = [];
        for (let i = 0; i < localStorage.length; i += 1) {
            const key = localStorage.key(i);
            if (key && key.startsWith('edgeforge_selected_account_')) {
                keysToRemove.push(key);
            }
        }
        keysToRemove.forEach((key) => localStorage.removeItem(key));
    } catch {
        // Ignore storage errors in restricted browser modes.
    }
    window.dispatchEvent(new CustomEvent('account:reset'));
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const [token, setTokenState] = useState<string | null>(() => getAccessToken());
    const [username, setUsername] = useState<string | null>(null);
    const [isInitializing, setIsInitializing] = useState<boolean>(true);

    useEffect(() => {
        let active = true;

        const hydrateSession = async () => {
            try {
                const refreshed = await authService.refresh();
                if (!active) return;
                if (refreshed?.access) {
                    setTokenState(refreshed.access);
                    setUsername(refreshed.username || null);
                } else {
                    clearAccessToken();
                    setTokenState(null);
                    setUsername(null);
                    resetScopedAccountStorage();
                }
            } finally {
                if (active) setIsInitializing(false);
            }
        };

        hydrateSession();

        const handleExpired = () => {
            clearAccessToken();
            setTokenState(null);
            setUsername(null);
            queryClient.clear();
            resetScopedAccountStorage();
        };

        window.addEventListener('auth:expired', handleExpired);
        return () => {
            active = false;
            window.removeEventListener('auth:expired', handleExpired);
        };
    }, []);

    const login = useCallback(async (usernameInput: string, password: string) => {
        const data = await authService.login(usernameInput, password);
        const resolvedUsername = data.username || usernameInput;
        setAccessToken(data.access);
        setTokenState(data.access);
        setUsername(resolvedUsername);
        queryClient.clear();
        resetScopedAccountStorage();
        return data;
    }, []);

    const setAuthSession = useCallback((newToken: string | null, newUsername: string | null) => {
        setAccessToken(newToken);
        setTokenState(newToken);
        setUsername(newUsername);
        queryClient.clear();
        resetScopedAccountStorage();
    }, []);

    const logout = useCallback(async () => {
        await authService.logout();
        clearAccessToken();
        setTokenState(null);
        setUsername(null);
        queryClient.clear();
        resetScopedAccountStorage();
    }, []);

    const value = useMemo<AuthContextValue>(
        () => ({
            token,
            username,
            isAuthenticated: Boolean(token),
            isInitializing,
            login,
            setAuthSession,
            logout,
        }),
        [token, username, isInitializing, login, setAuthSession, logout],
    );

    return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};
