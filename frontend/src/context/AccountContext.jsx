import React, { createContext, useContext, useState, useCallback, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { tradeService } from '../services/api';
import { queryKeys, queryClient } from '../lib/queryClient';
import { useAuth } from './AuthContext';

const AccountContext = createContext();

export const ACCOUNT_TYPES = [
    { key: 'ALL', label: 'All Accounts', code: 'ALL', color: '#818cf8', icon: 'layers' },
    { key: 'PROP_FIRM', label: 'Prop Firm', code: 'PROP_FIRM', color: '#a855f7', icon: 'shield', badge: 'Prop Evaluation / Funded' },
    { key: 'DEMO', label: 'Demo Test', code: 'DEMO', color: '#06b6d4', icon: 'flask', badge: 'Forward-Test / Paper' },
    { key: 'CHALLENGE', label: 'Friend Challenge', code: 'CHALLENGE', color: '#f59e0b', icon: 'swords', badge: 'Competitions & Challenges' },
    { key: 'LIVE', label: 'Live Personal', code: 'LIVE', color: '#10b981', icon: 'trending', badge: 'Personal Capital' },
];

export const getAccountConfig = (type) => {
    return ACCOUNT_TYPES.find((a) => a.key === type) || {
        key: type || 'PROP_FIRM',
        label: type || 'Prop Firm',
        code: type || 'PROP_FIRM',
        color: '#a855f7',
        icon: 'shield',
        badge: 'Account',
    };
};

export const AccountProvider = ({ children }) => {
    const { isAuthenticated } = useAuth();

    const [selectedAccountType, setSelectedAccountTypeState] = useState(() => {
        return localStorage.getItem('edgeforge_selected_account_type') || 'ALL';
    });

    const [selectedAccountName, setSelectedAccountNameState] = useState(() => {
        return localStorage.getItem('edgeforge_selected_account_name') || 'ALL';
    });

    const setSelectedAccountType = useCallback((type) => {
        setSelectedAccountTypeState(type);
        localStorage.setItem('edgeforge_selected_account_type', type);
    }, []);

    const setSelectedAccountName = useCallback((name) => {
        setSelectedAccountNameState(name);
        localStorage.setItem('edgeforge_selected_account_name', name);
    }, []);

    const { data, isFetching, refetch } = useQuery({
        queryKey: queryKeys.accountsSummary(),
        queryFn: tradeService.getAccountsSummary,
        enabled: isAuthenticated,
    });

    const accountsSummary = useMemo(() => {
        if (!data) return [];
        return Array.isArray(data) ? data : (data.individual || []);
    }, [data]);

    const combinedSummary = data?.combined || null;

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

export const useAccount = () => {
    const context = useContext(AccountContext);
    if (!context) {
        throw new Error('useAccount must be used within an AccountProvider');
    }
    return context;
};
