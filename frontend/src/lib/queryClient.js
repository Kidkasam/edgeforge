import { QueryClient } from '@tanstack/react-query';

const TRANSIENT_HTTP_STATUSES = new Set([502, 503, 504]);

export function shouldRetryQuery(failureCount, error) {
    if (failureCount >= 1) {
        return false;
    }
    const status = error?.response?.status;
    if (!status) {
        return true;
    }
    return TRANSIENT_HTTP_STATUSES.has(status);
}

export const queryClient = new QueryClient({
    defaultOptions: {
        queries: {
            staleTime: 30 * 1000,
            gcTime: 5 * 60 * 1000,
            retry: shouldRetryQuery,
            refetchOnWindowFocus: false,
        },
    },
});

export const queryKeys = {
    trades: (params = {}) => ['trades', params],
    overview: (params = {}) => ['analytics', 'overview', params],
    statistics: (params = {}) => ['analytics', 'statistics', params],
    equityCurve: (params = {}) => ['analytics', 'equityCurve', params],
    calendar: (params = {}) => ['analytics', 'calendar', params],
    riskStatus: (params = {}) => ['analytics', 'riskStatus', params],
    accountsSummary: () => ['accounts', 'summary'],
    accounts: () => ['accounts', 'list'],
    strategies: () => ['strategies'],
    profile: () => ['user', 'profile'],
};

export const invalidateTradingQueries = async (client = queryClient) => {
    await Promise.all([
        client.invalidateQueries({ queryKey: ['trades'] }),
        client.invalidateQueries({ queryKey: ['analytics'] }),
        client.invalidateQueries({ queryKey: ['accounts'] }),
    ]);
};
