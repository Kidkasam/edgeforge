import { useMutation, useQuery } from '@tanstack/react-query';
import { authService, userService } from '../../../services/api';
import { queryClient, queryKeys } from '../../../lib/queryClient';
import { useAuth } from '../../../context/AuthContext';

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
        mutationFn: (payload) => userService.updateProfile(payload),
        onSuccess: (updatedProfile) => {
            queryClient.setQueryData(queryKeys.profile(), updatedProfile);
        },
    });
}

export function useChangePasswordMutation() {
    const { setAuthSession } = useAuth();
    return useMutation({
        mutationFn: (payload) => authService.changePassword(payload),
        onSuccess: (res) => {
            if (res?.token) {
                setAuthSession(res.token, res.username);
            }
        },
    });
}

export function useResendVerificationMutation() {
    return useMutation({
        mutationFn: () => authService.resendVerification(),
    });
}

export function useDeleteAccountMutation() {
    return useMutation({
        mutationFn: (password) => userService.deleteAccount(password),
    });
}
