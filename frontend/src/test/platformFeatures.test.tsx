import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import ExecutionAnalyticsPage from '../pages/ExecutionAnalyticsPage';
import ImportPage from '../pages/ImportPage';
import PublicSharePage from '../pages/PublicSharePage';
import { AccountContext, AuthContext, ToastContext } from '../context/contexts';
import { ACCOUNT_TYPES, getAccountConfig } from '../constants/accounts';
import { accountService, importService, insightsService, shareService } from '../services/api';

function makeAuth() {
    return {
        token: 'tok',
        username: 'trader1',
        isAuthenticated: true,
        isInitializing: false,
        login: vi.fn(),
        setAuthSession: vi.fn(),
        logout: vi.fn(),
    };
}

function makeAccount() {
    return {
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
}

describe('TradeZella-tier Frontend Features', () => {
    beforeEach(() => {
        vi.restoreAllMocks();
        vi.spyOn(accountService, 'getAccounts').mockResolvedValue([]);
        vi.spyOn(importService, 'getBatches').mockResolvedValue([]);
    });

    it('renders ExecutionAnalyticsPage metrics and executes What-If simulation', async () => {
        vi.spyOn(insightsService, 'getExecutionInsights').mockResolvedValue({
            total_trades: 2,
            expectancy: 50,
            avg_realized_r: 0.75,
            avg_mae_pips: 6,
            avg_mfe_pips: 35,
            avg_hold_minutes: 60,
            avg_adherence_score: 75,
            edge_score: {
                overall: 68.5,
                axes: [
                    { metric: 'Win Rate', score: 50 },
                    { metric: 'Profit Factor', score: 66 },
                    { metric: 'Avg R', score: 45 },
                    { metric: 'Consistency', score: 80 },
                    { metric: 'Discipline', score: 75 },
                ],
            },
            mistake_cost: {
                total_cost: 300,
                trades_with_mistakes: 1,
                breakdown: [
                    { id: 9, name: 'FOMO Entry', category: 'Psychology', severity: 'HIGH', trades_count: 1, net_pnl: -300, loss_cost: 300 },
                ],
            },
            hourly_breakdown: [],
            weekday_breakdown: [],
            duration_breakdown: [],
            mfe_mae_points: [],
            playbook_breakdown: [],
            news_violations: [],
        });
        const simSpy = vi.spyOn(insightsService, 'simulateWhatIf').mockResolvedValue({
            actual_pnl: 100,
            simulated_pnl: 400,
            delta_pnl: 300,
            actual_win_rate: 50,
            simulated_win_rate: 100,
            actual_profit_factor: 1.33,
            simulated_profit_factor: 400,
            actual_max_drawdown: 300,
            simulated_max_drawdown: 0,
            trades_kept: 1,
            trades_filtered: 1,
            curve: [{ index: 1, date: '2026-12-01', pair: 'EURUSD', actual_equity: 400, simulated_equity: 400 }],
        });

        const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        render(
            <QueryClientProvider client={qc}>
                <AuthContext.Provider value={makeAuth()}>
                    <AccountContext.Provider value={makeAccount()}>
                        <ExecutionAnalyticsPage />
                    </AccountContext.Provider>
                </AuthContext.Provider>
            </QueryClientProvider>,
        );

        expect(await screen.findByText('68.5')).toBeInTheDocument();
        expect(screen.getAllByText('-$300.00').length).toBeGreaterThanOrEqual(2);

        fireEvent.click(screen.getByRole('button', { name: 'FOMO Entry' }));
        fireEvent.click(screen.getByRole('button', { name: /Run Simulation/i }));

        await waitFor(() => {
            expect(simSpy).toHaveBeenCalled();
            expect(screen.getByText('$400.00')).toBeInTheDocument();
        });
    });

    it('runs CSV dry-run preview in ImportPage', async () => {
        vi.spyOn(importService, 'importCsv').mockResolvedValue({
            batch_id: null,
            source_format: 'MT4_MT5',
            dry_run: true,
            total_rows: 1,
            imported_count: 1,
            duplicate_count: 0,
            error_count: 0,
            preview: [
                {
                    row: 1,
                    external_ticket: '1001',
                    market_pair: 'EURUSD',
                    buy_sell: 'BUY',
                    trade_date: '2026-12-01',
                    entry_price: 1.1,
                    exit_price: 1.105,
                    lot_size: 1.0,
                    profit_loss: 500,
                    outcome: 'WIN',
                },
            ],
            errors: [],
        });

        const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        render(
            <QueryClientProvider client={qc}>
                <ToastContext.Provider value={{ success: vi.fn(), error: vi.fn(), info: vi.fn() }}>
                    <AuthContext.Provider value={makeAuth()}>
                        <ImportPage />
                    </AuthContext.Provider>
                </ToastContext.Provider>
            </QueryClientProvider>,
        );

        fireEvent.change(screen.getByLabelText(/Or Paste CSV Rows Directly/i), {
            target: { value: 'symbol,type\nEURUSD,BUY' },
        });
        fireEvent.click(screen.getByRole('button', { name: /Preview/i }));

        expect(await screen.findByText('Dry-Run Preview')).toBeInTheDocument();
        expect(screen.getByText('EURUSD')).toBeInTheDocument();
    });

    it('redacts dollar amounts in PublicSharePage when hide_dollar_amounts is true', async () => {
        vi.spyOn(shareService, 'getPublicShare').mockResolvedValue({
            title: 'Anonymous R Record',
            trader_alias: 'trader1',
            account_label: 'Primary Account',
            hide_dollar_amounts: true,
            show_r_multiples: true,
            total_trades: 3,
            wins: 2,
            losses: 1,
            win_rate: 66.7,
            profit_factor: 2.5,
            total_r: 3.5,
            curve: [{ index: 1, date: '2026-12-01', pair: 'EURUSD', cumulative_r: 2.0 }],
            trades: [{ id: 1, date: '2026-12-01', pair: 'EURUSD', buy_sell: 'BUY', session: 'NY', outcome: 'WIN', realized_r: 2.0 }],
        });

        const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        render(
            <QueryClientProvider client={qc}>
                <MemoryRouter initialEntries={['/share/abc123']}>
                    <Routes>
                        <Route path="/share/:token" element={<PublicSharePage />} />
                    </Routes>
                </MemoryRouter>
            </QueryClientProvider>,
        );

        expect(await screen.findByText('Anonymous R Record')).toBeInTheDocument();
        expect(screen.getByText('+3.50R')).toBeInTheDocument();
        expect(screen.queryByText(/PnL \(\$\)/)).not.toBeInTheDocument();
    });
});
