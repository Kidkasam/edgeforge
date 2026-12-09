import { useQuery } from '@tanstack/react-query';
import { analyticsService } from '../../../services/api';
import { queryKeys } from '../../../lib/queryClient';
import { useAuth } from '../../../context/AuthContext';

export function usePropRisk(accountParams = {}) {
    const { isAuthenticated } = useAuth();
    return useQuery({
        queryKey: queryKeys.riskStatus(accountParams),
        queryFn: () => analyticsService.getRiskStatus(accountParams),
        enabled: isAuthenticated,
    });
}
