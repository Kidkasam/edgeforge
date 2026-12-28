import { useQuery } from '@tanstack/react-query';
import { analyticsService } from '../../../services/api';
import { queryClient, queryKeys } from '../../../lib/queryClient';
import { useAuth } from '../../../hooks/useAuth';

export function useDashboardAnalytics(accountParams: Record<string, string | number> = {}, timeframe = 'ALL') {
    const { isAuthenticated } = useAuth();

    const bootstrapQuery = useQuery({
        queryKey: ['analytics', 'bootstrap', { ...accountParams, timeframe }],
        queryFn: async () => {
            const payload = await analyticsService.getDashboardBootstrap({ ...accountParams, timeframe });
            queryClient.setQueryData(queryKeys.accountsSummary(), payload.accounts_summary);
            queryClient.setQueryData(queryKeys.riskStatus(accountParams), payload.risk_status);
            return payload;
        },
        enabled: isAuthenticated,
        placeholderData: (prev) => prev,
    });

    const data = bootstrapQuery.data;

    return {
        overview: data?.overview ?? null,
        stats: data?.statistics ?? null,
        equityData: data?.equity_curve ?? null,
        riskStatus: data?.risk_status ?? null,
        recentTrades: data?.recent_trades ?? [],
        isLoading: bootstrapQuery.isLoading,
        isRefreshing: bootstrapQuery.isFetching,
        error: bootstrapQuery.error,
        refetchAll: async () => {
            await bootstrapQuery.refetch();
        },
    };
}
