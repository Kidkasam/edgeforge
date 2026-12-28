import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import TradesFilterBar from '../features/trades/components/TradesFilterBar';
import AddTradeModal from '../components/AddTradeModal';
import { AccountContext, ToastContext } from '../context/contexts';
import { strategyService } from '../services/api';
import { ACCOUNT_TYPES, getAccountConfig } from '../constants/accounts';
import { TradeFormInputSchema } from '../schemas/api';

const mockAccountCtx = {
    selectedAccountType: 'PROP_FIRM',
    setSelectedAccountType: vi.fn(),
    selectedAccountName: 'ALL',
    setSelectedAccountName: vi.fn(),
    accountParams: { account_type: 'PROP_FIRM' },
    accountsSummary: [],
    combinedSummary: null,
    refreshAccountsSummary: vi.fn(),
    isLoadingSummary: false,
    getAccountConfig,
    ACCOUNT_TYPES,
};

const mockToastCtx = {
    success: vi.fn(),
    error: vi.fn(),
    info: vi.fn(),
};

describe('Trade Filtering and Execution Validation', () => {
    beforeEach(() => {
        vi.restoreAllMocks();
        mockToastCtx.error.mockReset();
        vi.spyOn(strategyService, 'getStrategies').mockResolvedValue([]);
    });

    it('invokes quick preset filters, search input, and reset action cleanly', async () => {
        const onSearchChange = vi.fn();
        const onClearSearch = vi.fn();
        const onFilterChange = vi.fn();
        const onUpdateFilters = vi.fn();
        const onReset = vi.fn();

        render(
            <TradesFilterBar
                searchInput="XAU"
                onSearchChange={onSearchChange}
                onClearSearch={onClearSearch}
                filters={{ buy_sell: '', trading_session: '', outcome: '', date_from: '', date_to: '' }}
                onFilterChange={onFilterChange}
                onUpdateFilters={onUpdateFilters}
                onReset={onReset}
                hasActiveFilters
            />,
        );

        fireEvent.click(screen.getByRole('button', { name: 'Winners Only' }));
        expect(onUpdateFilters).toHaveBeenCalledWith({ outcome: 'WIN' });

        fireEvent.click(screen.getByRole('button', { name: 'Longs (BUY)' }));
        expect(onUpdateFilters).toHaveBeenCalledWith({ buy_sell: 'BUY' });

        const searchEl = screen.getByPlaceholderText('Search pair, notes, or account...');
        fireEvent.change(searchEl, { target: { value: 'EURUSD' } });
        expect(onSearchChange).toHaveBeenCalledWith('EURUSD');

        fireEvent.click(screen.getByRole('button', { name: /Reset/i }));
        expect(onReset).toHaveBeenCalledTimes(1);
    });

    it('validates directional SL/TP boundaries and cross-pair FX rates with Zod before submit', () => {
        const invalidBuy = TradeFormInputSchema.safeParse({
            market_pair: 'EURUSD',
            buy_sell: 'BUY',
            entry_price: '1.1000',
            exit_price: '1.1050',
            stop_loss: '1.1020',
            take_profit: '1.1060',
            lot_size: '1.00',
            trade_date: '2026-12-01',
        });
        expect(invalidBuy.success).toBe(false);

        const trailedBuy = TradeFormInputSchema.safeParse({
            market_pair: 'EURUSD',
            buy_sell: 'BUY',
            entry_price: '1.1000',
            exit_price: '1.1050',
            stop_loss: '1.1020',
            take_profit: '1.1060',
            lot_size: '1.00',
            allow_trailed_sl: true,
            trade_date: '2026-12-01',
        });
        expect(trailedBuy.success).toBe(true);

        const missingCrossFx = TradeFormInputSchema.safeParse({
            market_pair: 'EURJPY',
            buy_sell: 'BUY',
            entry_price: '160.00',
            exit_price: '161.00',
            stop_loss: '159.50',
            take_profit: '161.50',
            lot_size: '1.00',
            trade_date: '2026-12-01',
        });
        expect(missingCrossFx.success).toBe(false);

        const validCrossFx = TradeFormInputSchema.safeParse({
            market_pair: 'EURJPY',
            buy_sell: 'BUY',
            entry_price: '160.00',
            exit_price: '161.00',
            stop_loss: '159.50',
            take_profit: '161.50',
            lot_size: '1.00',
            quote_to_account_rate: '0.0067',
            trade_date: '2026-12-01',
        });
        expect(validCrossFx.success).toBe(true);
    });

    it('blocks invalid BUY stop-loss in AddTradeModal and closes on Escape', async () => {
        const onSave = vi.fn();
        const onClose = vi.fn();

        render(
            <ToastContext.Provider value={mockToastCtx}>
                <AccountContext.Provider value={mockAccountCtx}>
                    <AddTradeModal
                        isOpen
                        onClose={onClose}
                        onSave={onSave}
                        editData={null}
                        isSaving={false}
                    />
                </AccountContext.Provider>
            </ToastContext.Provider>,
        );

        const dialog = await screen.findByRole('dialog');
        expect(dialog).toHaveAttribute('aria-modal', 'true');

        fireEvent.change(screen.getByPlaceholderText('e.g. BTCUSD, XAUUSD, EURUSD'), {
            target: { name: 'market_pair', value: 'EURUSD' },
        });
        const numericInputs = dialog.querySelectorAll('input[name="entry_price"], input[name="exit_price"], input[name="stop_loss"], input[name="take_profit"]');
        fireEvent.change(numericInputs[0], { target: { name: 'entry_price', value: '1.1000' } });
        fireEvent.change(numericInputs[1], { target: { name: 'exit_price', value: '1.1050' } });
        fireEvent.change(numericInputs[2], { target: { name: 'stop_loss', value: '1.1010' } });
        fireEvent.change(numericInputs[3], { target: { name: 'take_profit', value: '1.1080' } });

        fireEvent.click(screen.getByRole('button', { name: 'Save Trade' }));

        await waitFor(() => {
            expect(screen.getByRole('alert')).toHaveTextContent(/Stop loss must be below entry price/i);
        });
        expect(onSave).not.toHaveBeenCalled();

        fireEvent.keyDown(document, { key: 'Escape' });
        expect(onClose).toHaveBeenCalledTimes(1);
    });
});
