import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import PropRiskGuard from '../components/PropRiskGuard';
import { AccountContext, AuthContext } from '../context/contexts';
import { ACCOUNT_TYPES, getAccountConfig } from '../constants/accounts';
import { accountService } from '../services/api';
import type { RiskStatusData } from '../schemas/api';

function buildRiskFixture(overrides: Partial<RiskStatusData> = {}): RiskStatusData {
    return {
        account_name: 'FTMO Challenge',
        account_type: 'PROP_FIRM',
        currency: 'USD',
        drawdown_mode: 'TRAILING',
        timezone: 'America/New_York',
        rollover_hour: 17,
        reference_date: '2026-12-16',
        starting_balance: 100000,
        daily_loss_limit: 2500,
        max_drawdown_limit: 5000,
        profit_target: 5000,
        today_pnl: 420.5,
        today_trades_count: 2,
        daily_loss_used: 0,
        daily_loss_remaining: 2500,
        daily_loss_percent: 0,
        max_drawdown: 0,
        max_drawdown_remaining: 5000,
        max_drawdown_percent: 0,
        peak_equity: 1200,
        current_equity: 1200,
        profit_target_progress: 24,
        profit_target_remaining: 3800,
        is_daily_limit_breached: false,
        is_max_drawdown_breached: false,
        is_warning: false,
        compliance_status: 'COMPLIANT',
        ...overrides,
    };
}

function renderWithProviders(riskOverride: RiskStatusData) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });

    const authValue = {
        token: 'test-token',
        username: 'prop_trader',
        isAuthenticated: true,
        isInitializing: false,
        login: vi.fn(),
        setAuthSession: vi.fn(),
        logout: vi.fn(),
    };

    const accountValue = {
        selectedAccountType: 'PROP_FIRM',
        setSelectedAccountType: vi.fn(),
        selectedAccountName: 'FTMO Challenge',
        setSelectedAccountName: vi.fn(),
        accountParams: { account_type: 'PROP_FIRM', account_name: 'FTMO Challenge' },
        accountsSummary: [],
        combinedSummary: null,
        refreshAccountsSummary: vi.fn(),
        isLoadingSummary: false,
        getAccountConfig,
        ACCOUNT_TYPES,
    };

    return render(
        <QueryClientProvider client={queryClient}>
            <AuthContext.Provider value={authValue}>
                <AccountContext.Provider value={accountValue}>
                    <PropRiskGuard accountName="FTMO Challenge" riskOverride={riskOverride} />
                </AccountContext.Provider>
            </AuthContext.Provider>
        </QueryClientProvider>,
    );
}

describe('PropRiskGuard Compliance and Rule Engine', () => {
    beforeEach(() => {
        vi.restoreAllMocks();
        vi.spyOn(accountService, 'getAccounts').mockResolvedValue([
            {
                id: 1,
                name: 'FTMO Challenge',
                account_type: 'PROP_FIRM',
                firm_or_broker: 'FTMO',
                currency: 'USD',
                starting_balance: 100000,
                daily_loss_limit: 2500,
                max_drawdown_limit: 5000,
                drawdown_mode: 'TRAILING',
                profit_target: 5000,
                rollover_hour: 17,
                is_active: true,
                created_at: '2026-01-01T00:00:00Z',
                updated_at: '2026-01-01T00:00:00Z',
            },
        ]);
    });

    it('renders compliant status, trader timezone rollover, and tabular metrics', async () => {
        renderWithProviders(buildRiskFixture());

        expect(screen.getByText('100% Rule Compliant')).toBeInTheDocument();
        expect(screen.getByText(/America\/New_York, 17:00 rollover/i)).toBeInTheDocument();
        expect(screen.getByText('$2,500.00')).toHaveClass('font-tabular');

        const rulesBtn = await screen.findByRole('button', { name: /Rules/i });
        fireEvent.click(rulesBtn);
        const modal = await screen.findByRole('dialog');
        expect(modal).toHaveAttribute('aria-modal', 'true');

        fireEvent.keyDown(document, { key: 'Escape' });
        expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });

    it('displays caution and daily breach states based on risk metrics', () => {
        const { rerender } = renderWithProviders(
            buildRiskFixture({
                today_pnl: -1800,
                daily_loss_used: 1800,
                daily_loss_remaining: 700,
                daily_loss_percent: 72,
                is_warning: true,
                compliance_status: 'CAUTION',
            }),
        );
        expect(screen.getByText('Drawdown Caution')).toBeInTheDocument();

        const queryClient = new QueryClient();
        const breachedRisk = buildRiskFixture({
            today_pnl: -2600,
            daily_loss_used: 2600,
            daily_loss_remaining: 0,
            daily_loss_percent: 100,
            is_daily_limit_breached: true,
            is_warning: true,
            compliance_status: 'BREACHED',
        });

        rerender(
            <QueryClientProvider client={queryClient}>
                <AuthContext.Provider
                    value={{
                        token: 'test-token',
                        username: 'prop_trader',
                        isAuthenticated: true,
                        isInitializing: false,
                        login: vi.fn(),
                        setAuthSession: vi.fn(),
                        logout: vi.fn(),
                    }}
                >
                    <AccountContext.Provider
                        value={{
                            selectedAccountType: 'PROP_FIRM',
                            setSelectedAccountType: vi.fn(),
                            selectedAccountName: 'FTMO Challenge',
                            setSelectedAccountName: vi.fn(),
                            accountParams: { account_type: 'PROP_FIRM', account_name: 'FTMO Challenge' },
                            accountsSummary: [],
                            combinedSummary: null,
                            refreshAccountsSummary: vi.fn(),
                            isLoadingSummary: false,
                            getAccountConfig,
                            ACCOUNT_TYPES,
                        }}
                    >
                        <PropRiskGuard accountName="FTMO Challenge" riskOverride={breachedRisk} />
                    </AccountContext.Provider>
                </AuthContext.Provider>
            </QueryClientProvider>,
        );
        expect(screen.getByText('Daily Limit Breached')).toBeInTheDocument();
    });
});
