import { useMutation, useQuery } from '@tanstack/react-query';
import { tradeService } from '../../../services/api';
import { invalidateTradingQueries, queryKeys } from '../../../lib/queryClient';
import { serializeTradePayload } from '../../../lib/tradePayload';
import { useAuth } from '../../../context/AuthContext';

export function useTradesQuery(params = {}) {
    const { isAuthenticated } = useAuth();
    return useQuery({
        queryKey: queryKeys.trades(params),
        queryFn: () => tradeService.getTrades(params),
        enabled: isAuthenticated,
        placeholderData: (previousData) => previousData,
    });
}

export function useSaveTradeMutation() {
    return useMutation({
        mutationFn: async ({ id, tradeData }) => {
            const payload = serializeTradePayload(tradeData);
            if (id) {
                return tradeService.updateTrade(id, payload);
            }
            return tradeService.createTrade(payload);
        },
        onSuccess: async () => {
            await invalidateTradingQueries();
        },
    });
}

export function useDeleteTradeMutation() {
    return useMutation({
        mutationFn: (id) => tradeService.deleteTrade(id),
        onSuccess: async () => {
            await invalidateTradingQueries();
        },
    });
}

export function useBulkDeleteTradesMutation() {
    return useMutation({
        mutationFn: async (ids) => {
            try {
                return await tradeService.bulkDeleteTrades(ids);
            } catch (_) {
                return Promise.allSettled(ids.map((id) => tradeService.deleteTrade(id)));
            }
        },
        onSuccess: async () => {
            await invalidateTradingQueries();
        },
    });
}
