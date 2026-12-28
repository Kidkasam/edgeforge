import { useMutation, useQuery } from '@tanstack/react-query';
import { accountService } from '../../../services/api';
import { invalidateTradingQueries, queryKeys } from '../../../lib/queryClient';
import { useAuth } from '../../../hooks/useAuth';

export function useAccountsList() {
    const { isAuthenticated } = useAuth();
    return useQuery({
        queryKey: queryKeys.accounts(),
        queryFn: accountService.getAccounts,
        enabled: isAuthenticated,
    });
}

export function useCreateAccount() {
    return useMutation({
        mutationFn: (payload: Record<string, unknown>) => accountService.createAccount(payload),
        onSuccess: async () => {
            await invalidateTradingQueries();
        },
    });
}

export function useUpdateAccountRules() {
    return useMutation({
        mutationFn: ({ id, payload }: { id: number; payload: Record<string, unknown> }) =>
            accountService.updateAccount(id, payload),
        onSuccess: async () => {
            await invalidateTradingQueries();
        },
    });
}
