import { useMutation, useQuery } from '@tanstack/react-query';
import { tradeService } from '../../../services/api';
import { invalidateTradingQueries, queryKeys } from '../../../lib/queryClient';
import { serializeTradePayload, type TradeFormPayloadInput } from '../../../lib/tradePayload';
import { useAuth } from '../../../hooks/useAuth';

export function useTradesQuery(params: Record<string, unknown> = {}) {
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
        mutationFn: async ({ id, tradeData }: { id?: number | null; tradeData: TradeFormPayloadInput }) => {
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
        mutationFn: (id: number) => tradeService.deleteTrade(id),
        onSuccess: async () => {
            await invalidateTradingQueries();
        },
    });
}

export function useBulkDeleteTradesMutation() {
    return useMutation({
        mutationFn: async (ids: number[]) => tradeService.bulkDeleteTrades(ids),
        onSuccess: async () => {
            await invalidateTradingQueries();
        },
    });
}
