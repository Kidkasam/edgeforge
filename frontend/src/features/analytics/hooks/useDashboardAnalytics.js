import { useQuery } from '@tanstack/react-query';
import { analyticsService, tradeService } from '../../../services/api';
import { queryKeys } from '../../../lib/queryClient';
import { useAuth } from '../../../context/AuthContext';

export function useDashboardAnalytics(accountParams = {}, timeframe = 'ALL') {
    const { isAuthenticated } = useAuth();

    const overviewQuery = useQuery({
        queryKey: queryKeys.overview(accountParams),
        queryFn: () => analyticsService.getOverview(accountParams),
        enabled: isAuthenticated,
    });

    const statsQuery = useQuery({
        queryKey: queryKeys.statistics(accountParams),
        queryFn: () => analyticsService.getStatistics(accountParams),
        enabled: isAuthenticated,
    });

    const equityQuery = useQuery({
        queryKey: queryKeys.equityCurve({ ...accountParams, timeframe }),
        queryFn: () => analyticsService.getEquityCurve({ ...accountParams, timeframe }),
        enabled: isAuthenticated,
        placeholderData: (prev) => prev,
    });

    const recentTradesQuery = useQuery({
        queryKey: queryKeys.trades({ ...accountParams, ordering: '-trade_date,-created_at', page_size: 5 }),
        queryFn: () => tradeService.getTrades({ ordering: '-trade_date,-created_at', page_size: 5, ...accountParams }),
        enabled: isAuthenticated,
    });

    const refetchAll = async () => {
        await Promise.all([
            overviewQuery.refetch(),
            statsQuery.refetch(),
            equityQuery.refetch(),
            recentTradesQuery.refetch(),
        ]);
    };

    return {
        overview: overviewQuery.data || null,
        stats: statsQuery.data || null,
        equityData: equityQuery.data || null,
        recentTrades: recentTradesQuery.data?.results || (Array.isArray(recentTradesQuery.data) ? recentTradesQuery.data : []),
        isLoading: overviewQuery.isLoading || statsQuery.isLoading,
        isRefreshing: overviewQuery.isFetching || statsQuery.isFetching || equityQuery.isFetching,
        error: overviewQuery.error || statsQuery.error,
        refetchAll,
    };
}
