import { useMutation, useQuery } from '@tanstack/react-query';
import { accountService } from '../../../services/api';
import { invalidateTradingQueries, queryKeys } from '../../../lib/queryClient';
import { useAuth } from '../../../context/AuthContext';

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
        mutationFn: (payload) => accountService.createAccount(payload),
        onSuccess: async () => {
            await invalidateTradingQueries();
        },
    });
}

export function useUpdateAccountRules() {
    return useMutation({
        mutationFn: ({ id, payload }) => accountService.updateAccount(id, payload),
        onSuccess: async () => {
            await invalidateTradingQueries();
        },
    });
}
