import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import Dashboard from '../pages/Dashboard';
import { AccountContext, AuthContext } from '../context/contexts';
import { analyticsService } from '../services/api';
import { shouldRetryQuery } from '../lib/queryClient';
import { ACCOUNT_TYPES, getAccountConfig } from '../constants/accounts';

const mockAccountCtx = {
    selectedAccountType: 'ALL',
    setSelectedAccountType: vi.fn(),
    selectedAccountName: 'ALL',
    setSelectedAccountName: vi.fn(),
    accountParams: {},
    accountsSummary: [],
    combinedSummary: null,
    refreshAccountsSummary: vi.fn(),
    isLoadingSummary: false,
    getAccountConfig,
    ACCOUNT_TYPES,
};

const mockAuthCtx = {
    token: 'test-access-token',
    isAuthenticated: true,
    isInitializing: false,
    username: 'trader',
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    setAuthSession: vi.fn(),
};

describe('Dashboard error differentiation and smart React Query retries', () => {
    beforeEach(() => {
        vi.restoreAllMocks();
    });

    it('retries once only on transient network or 502/503/504 errors and never on 400/401/403/404/500', () => {
        expect(shouldRetryQuery(0, { response: { status: 400 } })).toBe(false);
        expect(shouldRetryQuery(0, { response: { status: 401 } })).toBe(false);
        expect(shouldRetryQuery(0, { response: { status: 403 } })).toBe(false);
        expect(shouldRetryQuery(0, { response: { status: 404 } })).toBe(false);
        expect(shouldRetryQuery(0, { response: { status: 500 } })).toBe(false);

        expect(shouldRetryQuery(0, { response: { status: 502 } })).toBe(true);
        expect(shouldRetryQuery(0, { response: { status: 503 } })).toBe(true);
        expect(shouldRetryQuery(0, { response: { status: 504 } })).toBe(true);
        expect(shouldRetryQuery(0, new Error('Network Error'))).toBe(true);

        expect(shouldRetryQuery(1, { response: { status: 503 } })).toBe(false);
        expect(shouldRetryQuery(1, new Error('Network Error'))).toBe(false);
    });

    it('shows server-error copy with X-Request-ID on HTTP 500 without retrying or blaming network', async () => {
        const spy = vi.spyOn(analyticsService, 'getDashboardBootstrap').mockRejectedValue({
            response: {
                status: 500,
                headers: { 'x-request-id': 'req-abc-123' },
                data: {},
            },
        });

        const qc = new QueryClient({
            defaultOptions: { queries: { retry: shouldRetryQuery } },
        });

        render(
            <QueryClientProvider client={qc}>
                <AuthContext.Provider value={mockAuthCtx}>
                    <AccountContext.Provider value={mockAccountCtx}>
                        <Dashboard onOpenAddTrade={vi.fn()} />
                    </AccountContext.Provider>
                </AuthContext.Provider>
            </QueryClientProvider>,
        );

        await waitFor(() => {
            expect(screen.getByText('Server error loading analytics')).toBeInTheDocument();
        });
        expect(screen.getByText('Reference ID: req-abc-123')).toBeInTheDocument();
        expect(screen.queryByText(/Check your connection/i)).not.toBeInTheDocument();
        expect(spy).toHaveBeenCalledTimes(1);
    });

    it('shows network-reachability copy when API response is absent', async () => {
        vi.spyOn(analyticsService, 'getDashboardBootstrap').mockRejectedValue(new Error('Network Error'));

        const qc = new QueryClient({
            defaultOptions: { queries: { retry: false } },
        });

        render(
            <QueryClientProvider client={qc}>
                <AuthContext.Provider value={mockAuthCtx}>
                    <AccountContext.Provider value={mockAccountCtx}>
                        <Dashboard onOpenAddTrade={vi.fn()} />
                    </AccountContext.Provider>
                </AuthContext.Provider>
            </QueryClientProvider>,
        );

        await waitFor(() => {
            expect(screen.getByText('Unable to reach the API server')).toBeInTheDocument();
        });
    });
});
