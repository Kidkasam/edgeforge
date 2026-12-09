import { useQuery } from '@tanstack/react-query';
import { analyticsService } from '../../../services/api';
import { queryKeys } from '../../../lib/queryClient';
import { useAuth } from '../../../context/AuthContext';

export function useCalendarAnalytics({ year, month, accountParams = {} }) {
    const { isAuthenticated } = useAuth();
    return useQuery({
        queryKey: queryKeys.calendar({ ...accountParams, year, month }),
        queryFn: () => analyticsService.getCalendarSummary({ ...accountParams, year, month }),
        enabled: isAuthenticated && Boolean(year) && Boolean(month),
        placeholderData: (prev) => prev,
    });
}
