import React, { useState, useCallback, useEffect, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { tradeService } from '../services/api';
import { queryKeys, queryClient } from '../lib/queryClient';
import { useAuth } from '../hooks/useAuth';
import { AccountContext } from './contexts';
import { ACCOUNT_TYPES, getAccountConfig } from '../constants/accounts';

function scopedKey(base, username) {
    return username ? `${base}:${username}` : base;
}

function readStoredSelection(base, username) {
    if (!username) return 'ALL';
    try {
        return localStorage.getItem(scopedKey(base, username)) || 'ALL';
    } catch {
        return 'ALL';
    }
}

function extractAvailableAccountNames(accountsSummary, filterType) {
    const names = new Set();
    if (!Array.isArray(accountsSummary)) return names;
    accountsSummary.forEach((bucket) => {
        if (!bucket) return;
        if (filterType && filterType !== 'ALL' && bucket.account_type !== filterType) {
            return;
        }
        if (Array.isArray(bucket.account_names)) {
            bucket.account_names.forEach((n) => {
                if (typeof n === 'string' && n.trim()) names.add(n.trim().toLowerCase());
            });
        }
        if (Array.isArray(bucket.sub_accounts)) {
            bucket.sub_accounts.forEach((sub) => {
                const subName = typeof sub === 'string' ? sub : sub?.name;
                if (typeof subName === 'string' && subName.trim()) names.add(subName.trim().toLowerCase());
            });
        }
    });
    return names;
}

export const AccountProvider = ({ children }) => {
    const { isAuthenticated, username } = useAuth();

    const [selectionState, setSelectionState] = useState(() => ({
        user: username || '',
        type: readStoredSelection('edgeforge_selected_account_type', username),
        name: readStoredSelection('edgeforge_selected_account_name', username),
    }));

    const activeUser = username || '';

    const rawAccountType = selectionState.user === activeUser
        ? selectionState.type
        : readStoredSelection('edgeforge_selected_account_type', activeUser);

    const rawAccountName = selectionState.user === activeUser
        ? selectionState.name
        : readStoredSelection('edgeforge_selected_account_name', activeUser);

    useEffect(() => {
        const handleReset = () => {
            setSelectionState({ user: activeUser, type: 'ALL', name: 'ALL' });
        };
        window.addEventListener('account:reset', handleReset);
        window.addEventListener('auth:expired', handleReset);
        return () => {
            window.removeEventListener('account:reset', handleReset);
            window.removeEventListener('auth:expired', handleReset);
        };
    }, [activeUser]);

    const setSelectedAccountType = useCallback((type) => {
        const nextType = type || 'ALL';
        setSelectionState((prev) => ({
            user: activeUser,
            type: nextType,
            name: prev.user === activeUser ? prev.name : 'ALL',
        }));
        if (activeUser) {
            try {
                localStorage.setItem(scopedKey('edgeforge_selected_account_type', activeUser), nextType);
            } catch {
                // Ignore storage write errors cleanly.
            }
        }
    }, [activeUser]);

    const setSelectedAccountName = useCallback((name) => {
        const nextName = name || 'ALL';
        setSelectionState((prev) => ({
            user: activeUser,
            type: prev.user === activeUser ? prev.type : readStoredSelection('edgeforge_selected_account_type', activeUser),
            name: nextName,
        }));
        if (activeUser) {
            try {
                localStorage.setItem(scopedKey('edgeforge_selected_account_name', activeUser), nextName);
            } catch {
                // Ignore storage write errors cleanly.
            }
        }
    }, [activeUser]);

    const { data, isFetching, refetch } = useQuery({
        queryKey: queryKeys.accountsSummary(),
        queryFn: async () => {
            const payload = await tradeService.getAccountsSummary();
            const buckets = Array.isArray(payload) ? payload : (payload?.individual || []);
            const currentStoredName = readStoredSelection('edgeforge_selected_account_name', activeUser);
            const currentStoredType = readStoredSelection('edgeforge_selected_account_type', activeUser);
            if (currentStoredName && currentStoredName !== 'ALL') {
                const validNames = extractAvailableAccountNames(buckets, currentStoredType);
                if (!validNames.has(currentStoredName.trim().toLowerCase())) {
                    try {
                        if (activeUser) {
                            localStorage.setItem(scopedKey('edgeforge_selected_account_name', activeUser), 'ALL');
                        }
                    } catch {
                        // Ignore storage errors cleanly.
                    }
                }
            }
            return payload;
        },
        enabled: isAuthenticated,
    });

    const accountsSummary = useMemo(() => {
        if (!data) return [];
        return Array.isArray(data) ? data : (data.individual || []);
    }, [data]);

    const combinedSummary = data?.combined || null;

    const selectedAccountType = useMemo(() => {
        const validType = ACCOUNT_TYPES.some((t) => t.key === rawAccountType);
        return validType ? rawAccountType : 'ALL';
    }, [rawAccountType]);

    const selectedAccountName = useMemo(() => {
        if (!rawAccountName || rawAccountName === 'ALL') return 'ALL';
        if (!data) return 'ALL';
        const available = extractAvailableAccountNames(accountsSummary, selectedAccountType);
        return available.has(rawAccountName.trim().toLowerCase()) ? rawAccountName : 'ALL';
    }, [rawAccountName, data, accountsSummary, selectedAccountType]);

    const accountParams = useMemo(() => {
        const params = {};
        if (selectedAccountType && selectedAccountType !== 'ALL') {
            params.account_type = selectedAccountType;
        }
        if (selectedAccountName && selectedAccountName !== 'ALL') {
            params.account_name = selectedAccountName;
        }
        return params;
    }, [selectedAccountType, selectedAccountName]);

    const refreshAccountsSummary = useCallback(async () => {
        await queryClient.invalidateQueries({ queryKey: ['accounts'] });
        return refetch();
    }, [refetch]);

    return (
        <AccountContext.Provider
            value={{
                selectedAccountType,
                setSelectedAccountType,
                selectedAccountName,
                setSelectedAccountName,
                accountParams,
                accountsSummary,
                combinedSummary,
                refreshAccountsSummary,
                isLoadingSummary: isFetching,
                getAccountConfig,
                ACCOUNT_TYPES,
            }}
        >
            {children}
        </AccountContext.Provider>
    );
};
