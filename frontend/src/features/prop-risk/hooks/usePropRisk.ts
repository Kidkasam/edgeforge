import { useQuery } from '@tanstack/react-query';
import { analyticsService } from '../../../services/api';
import { queryKeys } from '../../../lib/queryClient';
import { useAuth } from '../../../hooks/useAuth';

export function usePropRisk(accountParams: Record<string, string | number> = {}, enabledOverride = true) {
    const { isAuthenticated } = useAuth();
    return useQuery({
        queryKey: queryKeys.riskStatus(accountParams),
        queryFn: () => analyticsService.getRiskStatus(accountParams),
        enabled: isAuthenticated && enabledOverride,
    });
}
