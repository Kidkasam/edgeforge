import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { exportTradesToCSV } from '../features/trades/utils/exportCsv';

describe('exportTradesToCSV security hardening', () => {
    let createdBlob: Blob | null = null;
    let clickedHref = '';
    let revokedUrl = '';
    const originalCreateObjectURL = URL.createObjectURL;
    const originalRevokeObjectURL = URL.revokeObjectURL;

    beforeEach(() => {
        createdBlob = null;
        clickedHref = '';
        revokedUrl = '';

        URL.createObjectURL = vi.fn((blob: Blob) => {
            createdBlob = blob;
            return 'blob:edgeforge-test-csv';
        });
        URL.revokeObjectURL = vi.fn((url: string) => {
            revokedUrl = url;
        });

        vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
            clickedHref = this.getAttribute('href') || '';
        });
    });

    afterEach(() => {
        URL.createObjectURL = originalCreateObjectURL;
        URL.revokeObjectURL = originalRevokeObjectURL;
        vi.restoreAllMocks();
    });

    it('returns false when trade list is empty', () => {
        expect(exportTradesToCSV([])).toBe(false);
        expect(URL.createObjectURL).not.toHaveBeenCalled();
    });

    it('neutralizes formula prefixes, RFC-4180 quotes cells, and downloads via revoked Blob URL', async () => {
        const result = exportTradesToCSV([
            {
                id: 1,
                trade_date: '2026-12-10T14:00:00Z',
                market_pair: '=CMD|calc!A0',
                buy_sell: 'BUY',
                lot_size: '1.00',
                entry_price: '1.1000',
                exit_price: '1.0950',
                stop_loss: '1.0940',
                take_profit: '1.1100',
                pips: '-50.00',
                profit_loss: '-500.00',
                outcome: 'LOSS',
                trading_session: '@SUM(1+1)',
                account_type: '+EV',
                account_name: 'Prop "Main", Desk',
                commission: 7,
                swap_fees: -2,
                reflection: '\tline "quoted"',
            },
        ]);

        expect(result).toBe(true);
        expect(clickedHref).toBe('blob:edgeforge-test-csv');
        expect(revokedUrl).toBe('blob:edgeforge-test-csv');
        expect(createdBlob).not.toBeNull();
        expect(createdBlob?.type).toContain('text/csv');

        const text = await createdBlob!.text();
        const lines = text.split('\r\n');
        expect(lines).toHaveLength(2);
        expect(lines[1]).toContain('"\'=CMD|calc!A0"');
        expect(lines[1]).toContain('"\'-50.00"');
        expect(lines[1]).toContain('"\'-500.00"');
        expect(lines[1]).toContain('"\'@SUM(1+1)"');
        expect(lines[1]).toContain('"\'+EV"');
        expect(lines[1]).toContain('"Prop ""Main"", Desk"');
        expect(lines[1]).toContain('"\'\tline ""quoted"""');
    });
});
