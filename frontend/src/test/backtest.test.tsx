import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import BacktestPage from '../pages/BacktestPage';
import { ToastContext } from '../context/contexts';
import { ThemeProvider } from '../context/ThemeContext';
import { backtestService } from '../services/api';
import type { BacktestState } from '../schemas/backtest';

vi.mock('../features/backtest/BacktestChart', () => ({
    default: ({
        candles,
        chartType,
        indicators,
        drawingMode,
        testId,
    }: {
        candles: unknown[];
        chartType?: string;
        indicators?: { ema20?: boolean; volume?: boolean };
        drawingMode?: string;
        testId?: string;
    }) => (
        <div
            data-testid={testId === 'backtest-htf-chart-canvas' ? 'mock-bt-htf-chart' : 'mock-bt-chart'}
            data-chart-type={chartType}
            data-ema20={String(Boolean(indicators?.ema20))}
            data-drawing={drawingMode}
        >
            Bars: {candles.length}
        </div>
    ),
}));

function makeState(cursor = 2, tradesCount = 0, totalCandles = 10, htfTf?: string): BacktestState {
    return {
        session: {
            id: 7,
            dataset: 3,
            dataset_provider: 'TWELVE_DATA',
            name: 'EUR/USD Replay',
            symbol: 'EUR/USD',
            base_timeframe: '15min',
            starting_balance: 100000,
            current_balance: 100000,
            commission_per_lot: 5,
            spread_pips: 0.5,
            quote_to_account_rate: 1,
            contract_size_override: null,
            cursor_index: cursor,
            candles_count: totalCandles,
            trades_count: tradesCount,
            created_at: '2026-12-01T00:00:00Z',
            updated_at: '2026-12-01T00:00:00Z',
        },
        display_timeframe: '15min',
        htf_timeframe: htfTf ?? null,
        cursor_index: cursor,
        total_candles: totalCandles,
        can_advance: cursor < totalCandles - 1,
        can_rewind: cursor > 0,
        current_candle: { time: 1733040000, open: 1.1, high: 1.102, low: 1.099, close: 1.101, volume: 100 },
        candles: Array.from({ length: cursor + 1 }).map((_, idx) => ({
            time: 1733040000 + idx * 900,
            open: 1.1,
            high: 1.102,
            low: 1.099,
            close: 1.101,
            volume: 100,
        })),
        htf_candles: htfTf
            ? [{ time: 1733040000, open: 1.1, high: 1.105, low: 1.098, close: 1.102, volume: 400 }]
            : [],
        open_orders: [],
        pending_orders: [],
        trades: [],
        analytics: {
            starting_balance: 100000,
            current_balance: 100000,
            floating_pnl: 0,
            equity: 100000,
            net_pnl: 0,
            return_pct: 0,
            total_trades: tradesCount,
            wins: 0,
            losses: 0,
            be: 0,
            win_rate: 0,
            profit_factor: 0,
            avg_r: 0,
            max_drawdown: 0,
            max_drawdown_pct: 0,
            equity_curve: [{ index: 0, time: 1733040000, equity: 100000 }],
        },
    };
}

describe('BacktestPage FX Replay Workspace', () => {
    beforeEach(() => {
        vi.restoreAllMocks();
    });

    it('loads an existing session, steps forward, and submits a market order', async () => {
        const initState = makeState(2);
        vi.spyOn(backtestService, 'getSessions').mockResolvedValue([initState.session]);
        vi.spyOn(backtestService, 'getDatasets').mockResolvedValue([]);
        vi.spyOn(backtestService, 'searchSymbols').mockResolvedValue({ results: [], twelve_data_configured: true });
        vi.spyOn(backtestService, 'getArchives').mockResolvedValue({ archives: [], timeframes: ['1min', '5min', '15min', '30min', '1h', '4h', '1day', '1week'] });
        vi.spyOn(backtestService, 'getState').mockResolvedValue(initState);
        const advSpy = vi.spyOn(backtestService, 'advance').mockResolvedValue(makeState(3));
        const orderSpy = vi.spyOn(backtestService, 'placeOrder').mockResolvedValue(makeState(3));

        render(
            <ThemeProvider>
                <ToastContext.Provider value={{ success: vi.fn(), error: vi.fn(), info: vi.fn() }}>
                    <BacktestPage />
                </ToastContext.Provider>
            </ThemeProvider>,
        );

        expect(await screen.findByText(/Bar 3 \/ 10/)).toBeInTheDocument();
        expect(screen.getByTestId('mock-bt-chart')).toHaveTextContent('Bars: 3');
        expect(screen.getByRole('button', { name: '1m' })).toBeEnabled();
        expect(screen.getByRole('button', { name: '5m' })).toBeEnabled();
        expect(screen.getByRole('button', { name: '1H' })).toBeEnabled();

        fireEvent.click(screen.getByRole('button', { name: /\+1$/i }));
        await waitFor(() => {
            expect(advSpy).toHaveBeenCalledWith(7, { steps: 1, display_tf: '15min' });
            expect(screen.getByText(/Bar 4 \/ 10/)).toBeInTheDocument();
        });

        fireEvent.change(screen.getByLabelText('Stop Loss'), { target: { value: '1.099' } });
        fireEvent.click(screen.getByRole('button', { name: 'Place BUY MARKET' }));
        await waitFor(() => {
            expect(orderSpy).toHaveBeenCalledWith(
                7,
                expect.objectContaining({ side: 'BUY', order_type: 'MARKET', stop_loss: 1.099 }),
            );
        });
    });

    it('supports Load +1000 earlier bars, chart style/indicator toggles, H-Line mode, and Dual HTF split', async () => {
        const initState = makeState(2);
        const getStateSpy = vi.spyOn(backtestService, 'getState')
            .mockResolvedValueOnce(initState)
            .mockResolvedValueOnce(makeState(2, 0, 10, '4h'));
        vi.spyOn(backtestService, 'getSessions').mockResolvedValue([initState.session]);
        vi.spyOn(backtestService, 'getDatasets').mockResolvedValue([]);
        vi.spyOn(backtestService, 'searchSymbols').mockResolvedValue({ results: [], twelve_data_configured: true });
        vi.spyOn(backtestService, 'getArchives').mockResolvedValue({ archives: [], timeframes: ['1min', '5min', '15min', '30min', '1h', '4h', '1day', '1week'] });
        const loadMoreSpy = vi.spyOn(backtestService, 'loadMore').mockResolvedValue({
            ...makeState(12, 0, 20),
            added_candles: 10,
        });

        render(
            <ThemeProvider>
                <ToastContext.Provider value={{ success: vi.fn(), error: vi.fn(), info: vi.fn() }}>
                    <BacktestPage />
                </ToastContext.Provider>
            </ThemeProvider>,
        );

        expect(await screen.findByText(/Bar 3 \/ 10/)).toBeInTheDocument();

        fireEvent.click(screen.getByRole('button', { name: 'Bars' }));
        fireEvent.click(screen.getByRole('button', { name: 'EMA 20' }));
        fireEvent.click(screen.getByRole('button', { name: /H-Line/i }));
        const chart = screen.getByTestId('mock-bt-chart');
        expect(chart).toHaveAttribute('data-chart-type', 'bars');
        expect(chart).toHaveAttribute('data-ema20', 'true');
        expect(chart).toHaveAttribute('data-drawing', 'hline');

        fireEvent.click(screen.getByRole('button', { name: /Dual HTF/i }));
        await waitFor(() => {
            expect(getStateSpy).toHaveBeenLastCalledWith(7, '15min', '4h', true);
            expect(screen.getByTestId('backtest-htf-panel')).toBeInTheDocument();
            expect(screen.getByTestId('mock-bt-htf-chart')).toHaveTextContent('Bars: 1');
        });

        fireEvent.click(screen.getByRole('button', { name: /Load \+1500/i }));
        await waitFor(() => {
            expect(loadMoreSpy).toHaveBeenCalledWith(7, { count: 1500, display_tf: '15min', target_tf: '15min', htf_tf: '4h' });
            expect(screen.getByText(/Bar 13 \/ 20/)).toBeInTheDocument();
        });
    });

    it('supports 1W timeframe, ARCHIVE prepended_candles merge, archive launch, and jump to date', async () => {
        const archiveState: BacktestState = {
            ...makeState(2, 0, 5000),
            session: {
                ...makeState(2, 0, 5000).session,
                id: 99,
                dataset_provider: 'ARCHIVE',
                name: 'EUR/USD 15min Archive',
            },
            has_more_left: true,
        };
        vi.spyOn(backtestService, 'getSessions').mockResolvedValue([archiveState.session]);
        vi.spyOn(backtestService, 'getDatasets').mockResolvedValue([]);
        vi.spyOn(backtestService, 'searchSymbols').mockResolvedValue({ results: [], twelve_data_configured: true });
        vi.spyOn(backtestService, 'getArchives').mockResolvedValue({
            archives: [{
                canonical: 'EURUSD',
                symbol: 'EUR/USD',
                source: 'DUKASCOPY',
                base_timeframe: '1min',
                available_timeframes: ['1min', '5min', '15min', '30min', '1h', '4h', '1day', '1week'],
                start_time: 1732953600,
                end_time: 1733126400,
                counts: { '1min': 2880, '1day': 2 },
                size_mb: 0.42,
                updated_at: '2026-12-30T00:00:00Z',
            }],
            timeframes: ['1min', '5min', '15min', '30min', '1h', '4h', '1day', '1week'],
        });
        vi.spyOn(backtestService, 'getState').mockResolvedValue(archiveState);
        const loadMoreSpy = vi.spyOn(backtestService, 'loadMore').mockResolvedValue({
            loaded_timeframe: '15min',
            prepended_candles: [
                { time: 1733038200, open: 1.098, high: 1.099, low: 1.097, close: 1.0985, volume: 10 },
                { time: 1733039100, open: 1.0985, high: 1.1, low: 1.098, close: 1.0995, volume: 12 },
            ],
            added_candles: 2,
            has_more_left: false,
        });
        const jumpSpy = vi.spyOn(backtestService, 'jump').mockResolvedValue({
            ...archiveState,
            current_candle: { time: 1733040000, open: 1.1, high: 1.102, low: 1.099, close: 1.101, volume: 100 },
        });
        const createSpy = vi.spyOn(backtestService, 'createSession').mockResolvedValue(archiveState);

        render(
            <ThemeProvider>
                <ToastContext.Provider value={{ success: vi.fn(), error: vi.fn(), info: vi.fn() }}>
                    <BacktestPage />
                </ToastContext.Provider>
            </ThemeProvider>,
        );

        expect(await screen.findByText(/5,000 15min bars/)).toBeInTheDocument();
        expect(screen.getByRole('button', { name: '1W' })).toBeEnabled();
        expect(screen.getByTestId('mock-bt-chart')).toHaveTextContent('Bars: 3');

        // Lightweight ARCHIVE loadMore merges prepended_candles sorted ascending with dedupe
        fireEvent.click(screen.getByRole('button', { name: /Load \+1500/i }));
        await waitFor(() => {
            expect(loadMoreSpy).toHaveBeenCalledWith(99, {
                count: 1500,
                display_tf: '15min',
                target_tf: '15min',
                before_time: 1733040000,
            });
            expect(screen.getByTestId('mock-bt-chart')).toHaveTextContent('Bars: 5');
            expect(screen.getByRole('button', { name: /Earliest/i })).toBeDisabled();
        });

        // Jump to date calls jump endpoint
        fireEvent.change(screen.getByLabelText('Jump to date'), { target: { value: '2026-12-01' } });
        fireEvent.click(screen.getByRole('button', { name: 'Go' }));
        await waitFor(() => {
            expect(jumpSpy).toHaveBeenCalledWith(99, { target_date: '2026-12-01', display_tf: '15min' });
        });

        // Open setup panel and launch from Local Historical Archive
        fireEvent.click(screen.getByRole('button', { name: /New Replay Session/i }));
        expect(await screen.findByTestId('backtest-archive-panel')).toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: 'Launch' }));
        await waitFor(() => {
            expect(createSpy).toHaveBeenCalledWith(
                expect.objectContaining({ archive_symbol: 'EUR/USD', timeframe: '15min' }),
            );
        });
    });
});
