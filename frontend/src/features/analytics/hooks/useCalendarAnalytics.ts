import { useQuery } from '@tanstack/react-query';
import { analyticsService } from '../../../services/api';
import { queryKeys } from '../../../lib/queryClient';
import { useAuth } from '../../../hooks/useAuth';

interface CalendarParams {
    year: number;
    month: number;
    accountParams?: Record<string, string | number>;
}

export function useCalendarAnalytics({ year, month, accountParams = {} }: CalendarParams) {
    const { isAuthenticated } = useAuth();
    return useQuery({
        queryKey: queryKeys.calendar({ ...accountParams, year, month }),
        queryFn: () => analyticsService.getCalendarSummary({ ...accountParams, year, month }),
        enabled: isAuthenticated && Boolean(year) && Boolean(month),
        placeholderData: (prev) => prev,
    });
}
