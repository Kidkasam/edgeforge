import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Upload, Eye, RotateCcw, CheckCircle2 } from 'lucide-react';
import { accountService, importService } from '../services/api';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { invalidateTradingQueries } from '../lib/queryClient';
import type { CsvImportResultData } from '../schemas/api';
import '../features/platform/Platform.css';

const FORMAT_OPTIONS = [
    { value: 'MT4_MT5', label: 'MetaTrader 4 / 5 (CSV / HTML)' },
    { value: 'CTRADER', label: 'cTrader Export (CSV)' },
    { value: 'TRADINGVIEW', label: 'TradingView Paper/Live (CSV)' },
    { value: 'GENERIC', label: 'Generic CSV / Custom Map' },
];

export default function ImportPage() {
    const { isAuthenticated } = useAuth();
    const toast = useToast();

    const { data: accounts = [] } = useQuery({
        queryKey: ['accounts', 'list'],
        queryFn: accountService.getAccounts,
        enabled: isAuthenticated,
    });
    const { data: batches = [], refetch: refetchBatches } = useQuery({
        queryKey: ['imports', 'batches'],
        queryFn: importService.getBatches,
        enabled: isAuthenticated,
    });

    const [sourceFormat, setSourceFormat] = useState('MT4_MT5');
    const [accountId, setAccountId] = useState<string>('');
    const [file, setFile] = useState<File | null>(null);
    const [pasteContent, setPasteContent] = useState('');
    const [customPairCol, setCustomPairCol] = useState('');
    const [customSideCol, setCustomSideCol] = useState('');
    const [customPnlCol, setCustomPnlCol] = useState('');
    const [result, setResult] = useState<CsvImportResultData | null>(null);
    const [isBusy, setIsBusy] = useState(false);

    const buildPayload = (dryRun: boolean): FormData | Record<string, unknown> => {
        const mapping: Record<string, string> = {};
        if (customPairCol.trim()) mapping.pair = customPairCol.trim();
        if (customSideCol.trim()) mapping.side = customSideCol.trim();
        if (customPnlCol.trim()) mapping.pnl = customPnlCol.trim();

        if (file) {
            const fd = new FormData();
            fd.append('file', file);
            fd.append('source_format', sourceFormat);
            fd.append('dry_run', dryRun ? 'true' : 'false');
            if (accountId) fd.append('account_id', accountId);
            if (Object.keys(mapping).length > 0) fd.append('column_mapping', JSON.stringify(mapping));
            return fd;
        }
        return {
            content: pasteContent,
            filename: 'manual_paste.csv',
            source_format: sourceFormat,
            account_id: accountId ? Number(accountId) : null,
            dry_run: dryRun,
            column_mapping: mapping,
        };
    };

    const runImport = async (dryRun: boolean) => {
        if (!file && !pasteContent.trim()) {
            toast.error('Select a statement file or paste CSV rows first.');
            return;
        }
        try {
            setIsBusy(true);
            const res = await importService.importCsv(buildPayload(dryRun));
            setResult(res);
            if (dryRun) {
                toast.info(`Preview ready: ${res.imported_count} new, ${res.duplicate_count} duplicate(s), ${res.error_count} error(s).`);
            } else {
                toast.success(`Imported ${res.imported_count} trade(s).`);
                await invalidateTradingQueries();
                await refetchBatches();
            }
        } catch {
            toast.error('Import failed. Check statement format and column names.');
        } finally {
            setIsBusy(false);
        }
    };

    const handleRollback = async (batchId: number) => {
        try {
            const res = await importService.rollbackBatch(batchId);
            toast.success(`Rolled back batch #${batchId} (${res.deleted_count} trades removed).`);
            await invalidateTradingQueries();
            await refetchBatches();
        } catch {
            toast.error('Could not roll back import batch.');
        }
    };

    return (
        <div className="platform-page">
            <div className="platform-header">
                <div>
                    <h1 className="platform-title">Broker Statement Importer</h1>
                    <p className="platform-subtitle">
                        Bulk-import closed fills from MetaTrader 4/5, cTrader, TradingView, or custom CSV with dry-run preview and batch rollback
                    </p>
                </div>
            </div>

            <div className="platform-card">
                <div className="platform-form-grid">
                    <div>
                        <label className="platform-field-label" htmlFor="imp-format">Broker Preset</label>
                        <select id="imp-format" className="input-field" value={sourceFormat} onChange={(e) => setSourceFormat(e.target.value)}>
                            {FORMAT_OPTIONS.map((opt) => (
                                <option key={opt.value} value={opt.value}>{opt.label}</option>
                            ))}
                        </select>
                    </div>
                    <div>
                        <label className="platform-field-label" htmlFor="imp-account">Target Trading Account</label>
                        <select id="imp-account" className="input-field" value={accountId} onChange={(e) => setAccountId(e.target.value)}>
                            <option value="">Default Account</option>
                            {accounts.map((a) => (
                                <option key={a.id} value={String(a.id)}>{a.name} ({a.account_type})</option>
                            ))}
                        </select>
                    </div>
                </div>

                <div className="platform-grid-3">
                    <div>
                        <label className="platform-field-label" htmlFor="map-pair">Override Pair Column</label>
                        <input id="map-pair" className="input-field" placeholder="Optional e.g. Symbol" value={customPairCol} onChange={(e) => setCustomPairCol(e.target.value)} />
                    </div>
                    <div>
                        <label className="platform-field-label" htmlFor="map-side">Override Side Column</label>
                        <input id="map-side" className="input-field" placeholder="Optional e.g. Direction" value={customSideCol} onChange={(e) => setCustomSideCol(e.target.value)} />
                    </div>
                    <div>
                        <label className="platform-field-label" htmlFor="map-pnl">Override PnL Column</label>
                        <input id="map-pnl" className="input-field" placeholder="Optional e.g. Net Profit" value={customPnlCol} onChange={(e) => setCustomPnlCol(e.target.value)} />
                    </div>
                </div>

                <div>
                    <label className="platform-field-label" htmlFor="imp-file">Statement File (CSV, TSV, HTML up to 10MB)</label>
                    <input
                        id="imp-file"
                        type="file"
                        accept=".csv,.tsv,.txt,.html,.htm"
                        className="input-field"
                        onChange={(e) => setFile(e.target.files?.[0] || null)}
                    />
                </div>

                <div>
                    <label className="platform-field-label" htmlFor="imp-paste">Or Paste CSV Rows Directly</label>
                    <textarea
                        id="imp-paste"
                        rows={5}
                        className="input-field"
                        placeholder="ticket,symbol,type,open_price,close_price,sl,tp,volume,open_time,profit"
                        value={pasteContent}
                        onChange={(e) => setPasteContent(e.target.value)}
                    />
                </div>

                <div className="platform-header-actions">
                    <button type="button" className="btn btn-secondary" disabled={isBusy} onClick={() => runImport(true)}>
                        <Eye size={14} /> Preview (Dry-Run)
                    </button>
                    <button type="button" className="btn btn-primary" disabled={isBusy} onClick={() => runImport(false)}>
                        <Upload size={14} /> Commit Import
                    </button>
                </div>
            </div>

            {result && (
                <div className="platform-card">
                    <div className="platform-card-header">
                        <h2 className="platform-card-title">
                            {result.dry_run ? 'Dry-Run Preview' : 'Import Result'}
                        </h2>
                        <span className="platform-tag platform-tag-ok">
                            <CheckCircle2 size={12} /> {result.imported_count} ready/imported | {result.duplicate_count} dup | {result.error_count} err
                        </span>
                    </div>

                    {result.preview.length > 0 && (
                        <div className="platform-table-wrap">
                            <table className="platform-table">
                                <thead>
                                    <tr>
                                        <th>Row</th>
                                        <th>Pair</th>
                                        <th>Side</th>
                                        <th>Date</th>
                                        <th className="num">Entry</th>
                                        <th className="num">Exit</th>
                                        <th className="num">Lots</th>
                                        <th className="num">PnL</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {result.preview.map((row) => (
                                        <tr key={row.row}>
                                            <td>{row.row}</td>
                                            <td>{row.market_pair}</td>
                                            <td>{row.buy_sell}</td>
                                            <td>{row.trade_date}</td>
                                            <td className="num">{row.entry_price}</td>
                                            <td className="num">{row.exit_price}</td>
                                            <td className="num">{row.lot_size.toFixed(2)}</td>
                                            <td className={`num ${row.profit_loss >= 0 ? 'text-pos' : 'text-neg'}`}>
                                                {row.profit_loss >= 0 ? '+' : ''}${row.profit_loss.toFixed(2)}
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}

                    {result.errors.length > 0 && (
                        <div className="platform-table-wrap">
                            <table className="platform-table">
                                <thead>
                                    <tr><th>Row</th><th>Issue</th></tr>
                                </thead>
                                <tbody>
                                    {result.errors.map((err, i) => (
                                        <tr key={`${err.row}-${i}`}>
                                            <td className="num">{err.row}</td>
                                            <td className="text-neg">{err.error}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </div>
            )}

            <div className="platform-card">
                <h2 className="platform-card-title">Import History & Batch Rollback</h2>
                {batches.length === 0 ? (
                    <div className="platform-empty">No statement imports recorded yet.</div>
                ) : (
                    <div className="platform-table-wrap">
                        <table className="platform-table">
                            <thead>
                                <tr>
                                    <th>ID</th>
                                    <th>Source</th>
                                    <th>File</th>
                                    <th>Status</th>
                                    <th className="num">Imported</th>
                                    <th className="num">Duplicates</th>
                                    <th className="num">Errors</th>
                                    <th className="num">Action</th>
                                </tr>
                            </thead>
                            <tbody>
                                {batches.map((b) => (
                                    <tr key={b.id}>
                                        <td>#{b.id}</td>
                                        <td>{b.source_format}</td>
                                        <td>{b.filename || '—'}</td>
                                        <td>
                                            <span className={`platform-tag ${b.status === 'ROLLED_BACK' ? 'platform-tag-warn' : 'platform-tag-ok'}`}>
                                                {b.status}
                                            </span>
                                        </td>
                                        <td className="num">{b.imported_count}</td>
                                        <td className="num">{b.duplicate_count}</td>
                                        <td className="num">{b.error_count}</td>
                                        <td className="num">
                                            {b.status === 'COMPLETED' && (
                                                <button type="button" className="btn btn-glass" onClick={() => handleRollback(b.id)}>
                                                    <RotateCcw size={13} /> Rollback
                                                </button>
                                            )}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </div>
        </div>
    );
}
