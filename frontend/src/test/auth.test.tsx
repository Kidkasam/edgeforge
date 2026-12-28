import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import type { InternalAxiosRequestConfig } from 'axios';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '../context/AuthContext';
import { AccountProvider } from '../context/AccountContext';
import { useAccount } from '../hooks/useAccount';
import { useAuth } from '../hooks/useAuth';
import { clearAccessToken, getAccessToken, setAccessToken } from '../lib/tokenStore';
import api, { authService, tradeService } from '../services/api';

function AuthProbe() {
    const { isAuthenticated, isInitializing, username, login, logout } = useAuth();
    return (
        <div>
            <span data-testid="init-state">{isInitializing ? 'loading' : 'ready'}</span>
            <span data-testid="auth-state">{isAuthenticated ? 'auth' : 'anon'}</span>
            <span data-testid="username-state">{username || 'none'}</span>
            <button type="button" onClick={() => login('trader1', 'StrongPass123!')}>
                Trigger Login
            </button>
            <button type="button" onClick={() => logout()}>
                Trigger Logout
            </button>
        </div>
    );
}

describe('AuthContext and In-Memory Token Session', () => {
    const originalAdapter = api.defaults.adapter;

    beforeEach(() => {
        clearAccessToken();
        localStorage.clear();
        vi.restoreAllMocks();
    });

    afterEach(() => {
        api.defaults.adapter = originalAdapter;
        clearAccessToken();
    });

    it('keeps access tokens strictly in memory and never persists tokens in localStorage', async () => {
        vi.spyOn(authService, 'refresh').mockResolvedValueOnce(null);
        const loginSpy = vi.spyOn(authService, 'login').mockImplementationOnce(async () => {
            setAccessToken('jwt-in-memory-access');
            return { access: 'jwt-in-memory-access', username: 'trader1' };
        });

        render(
            <AuthProvider>
                <AuthProbe />
            </AuthProvider>,
        );

        await waitFor(() => {
            expect(screen.getByTestId('init-state')).toHaveTextContent('ready');
        });
        expect(screen.getByTestId('auth-state')).toHaveTextContent('anon');

        fireEvent.click(screen.getByRole('button', { name: 'Trigger Login' }));

        await waitFor(() => {
            expect(screen.getByTestId('auth-state')).toHaveTextContent('auth');
        });
        expect(loginSpy).toHaveBeenCalledWith('trader1', 'StrongPass123!');
        expect(screen.getByTestId('username-state')).toHaveTextContent('trader1');
        expect(getAccessToken()).toBe('jwt-in-memory-access');
        expect(localStorage.getItem('token')).toBeNull();
        expect(localStorage.getItem('username')).toBeNull();
    });

    it('hydrates an active session from HttpOnly cookie refresh endpoint on mount', async () => {
        vi.spyOn(authService, 'refresh').mockImplementationOnce(async () => {
            setAccessToken('refreshed-jwt-token');
            return { access: 'refreshed-jwt-token', username: 'cookie_trader' };
        });

        render(
            <AuthProvider>
                <AuthProbe />
            </AuthProvider>,
        );

        await waitFor(() => {
            expect(screen.getByTestId('auth-state')).toHaveTextContent('auth');
        });
        expect(screen.getByTestId('username-state')).toHaveTextContent('cookie_trader');
        expect(getAccessToken()).toBe('refreshed-jwt-token');
        expect(localStorage.getItem('token')).toBeNull();
    });

    it('silently refreshes once on 401 and does not log out on 403 Forbidden', async () => {
        setAccessToken('initial-stale-access');

        let protectedCalls = 0;
        const mockAdapter = vi.fn(async (config: InternalAxiosRequestConfig) => {
            const url = config.url || '';
            if (url.includes('auth/refresh/')) {
                return {
                    data: { access: 'fresh-rotated-access', username: 'trader1' },
                    status: 200,
                    statusText: 'OK',
                    headers: {},
                    config,
                };
            }
            if (url.includes('trades/')) {
                protectedCalls += 1;
                if (protectedCalls === 1) {
                    throw {
                        isAxiosError: true,
                        response: { status: 401, data: { detail: 'Token expired' }, headers: {}, config },
                        config,
                    };
                }
                return {
                    data: { ok: true },
                    status: 200,
                    statusText: 'OK',
                    headers: {},
                    config,
                };
            }
            if (url.includes('restricted/')) {
                throw {
                    isAxiosError: true,
                    response: { status: 403, data: { detail: 'Admin clearance required.' }, headers: {}, config },
                    config,
                };
            }
            return { data: {}, status: 200, statusText: 'OK', headers: {}, config };
        });

        api.defaults.adapter = mockAdapter;

        const expiredListener = vi.fn();
        const forbiddenListener = vi.fn();
        window.addEventListener('auth:expired', expiredListener);
        window.addEventListener('api:forbidden', forbiddenListener);

        try {
            const res = await api.get('trades/');
            expect(res.data).toEqual({ ok: true });
            expect(getAccessToken()).toBe('fresh-rotated-access');
            expect(expiredListener).not.toHaveBeenCalled();

            await expect(api.get('restricted/')).rejects.toBeDefined();
            expect(forbiddenListener).toHaveBeenCalledTimes(1);
            expect(expiredListener).not.toHaveBeenCalled();
            expect(getAccessToken()).toBe('fresh-rotated-access');
        } finally {
            window.removeEventListener('auth:expired', expiredListener);
            window.removeEventListener('api:forbidden', forbiddenListener);
        }
    });

    it('clears stale localStorage account filters on login and falls back to ALL when selected firm does not exist', async () => {
        localStorage.setItem('edgeforge_selected_account_type', 'LIVE');
        localStorage.setItem('edgeforge_selected_account_name', 'GhostAccountFromOtherUser');
        localStorage.setItem('edgeforge_selected_account_name:trader1', 'RemovedAccount');

        vi.spyOn(authService, 'refresh').mockImplementationOnce(async () => {
            setAccessToken('jwt-hydrated');
            return { access: 'jwt-hydrated', username: 'trader1' };
        });

        vi.spyOn(tradeService, 'getAccountsSummary').mockResolvedValue({
            individual: [
                {
                    account_type: 'PROP_FIRM',
                    label: 'Prop Firm',
                    trades_count: 2,
                    wins: 2,
                    losses: 0,
                    be: 0,
                    total_pnl: 500,
                    total_pips: 50,
                    win_rate: 100,
                    profit_factor: 500,
                    avg_win: 250,
                    avg_loss: 0,
                    avg_rr: 2,
                    best_trade: 300,
                    worst_trade: 200,
                    account_names: ['FTMO'],
                    sub_accounts: [],
                },
            ],
            combined: {
                account_type: 'ALL',
                label: 'All Accounts (Combined)',
                trades_count: 2,
                wins: 2,
                losses: 0,
                be: 0,
                total_pnl: 500,
                total_pips: 50,
                win_rate: 100,
                profit_factor: 500,
                avg_win: 250,
                avg_loss: 0,
                avg_rr: 2,
                best_trade: 300,
                worst_trade: 200,
            },
        });

        function AccountFilterProbe() {
            const { selectedAccountType, selectedAccountName, accountParams } = useAccount();
            return (
                <div>
                    <span data-testid="sel-type">{selectedAccountType}</span>
                    <span data-testid="sel-name">{selectedAccountName}</span>
                    <span data-testid="sel-params">{JSON.stringify(accountParams)}</span>
                </div>
            );
        }

        const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        render(
            <QueryClientProvider client={qc}>
                <AuthProvider>
                    <AccountProvider>
                        <AccountFilterProbe />
                    </AccountProvider>
                </AuthProvider>
            </QueryClientProvider>,
        );

        await waitFor(() => {
            expect(screen.getByTestId('sel-name')).toHaveTextContent('ALL');
        });
        expect(screen.getByTestId('sel-type')).toHaveTextContent('ALL');
        expect(screen.getByTestId('sel-params')).toHaveTextContent('{}');
    });
});
