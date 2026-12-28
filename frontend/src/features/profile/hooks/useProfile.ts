import { useMutation, useQuery } from '@tanstack/react-query';
import { authService, userService } from '../../../services/api';
import { queryClient, queryKeys } from '../../../lib/queryClient';
import { useAuth } from '../../../hooks/useAuth';

export function useProfileQuery() {
    const { isAuthenticated } = useAuth();
    return useQuery({
        queryKey: queryKeys.profile(),
        queryFn: userService.getProfile,
        enabled: isAuthenticated,
    });
}

export function useUpdateProfileMutation() {
    return useMutation({
        mutationFn: (payload: Record<string, unknown>) => userService.updateProfile(payload),
        onSuccess: (updatedProfile) => {
            queryClient.setQueryData(queryKeys.profile(), updatedProfile);
        },
    });
}

export function useChangePasswordMutation() {
    const { setAuthSession } = useAuth();
    return useMutation({
        mutationFn: (payload: { current_password: string; new_password: string }) =>
            authService.changePassword(payload),
        onSuccess: (res) => {
            if (res?.access) {
                setAuthSession(res.access, res.username);
            }
        },
    });
}

export function useResendVerificationMutation() {
    return useMutation({
        mutationFn: () => authService.resendVerification(),
    });
}
