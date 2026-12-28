import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
    ChevronLeft, ChevronRight, Columns2, FastForward, History,
    Maximize2, Minus, Pause, Play, Plus, RotateCcw, Search, Trash2, Upload,
} from 'lucide-react';
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import BacktestChart, {
    type BacktestChartType,
    type BacktestIndicatorsConfig,
} from '../features/backtest/BacktestChart';
import '../features/backtest/Backtest.css';
import { backtestService } from '../services/api';
import { useToast } from '../hooks/useToast';
import type {
    BacktestDataset,
    BacktestOrder,
    BacktestSession,
    BacktestState,
    BacktestSymbolResult,
} from '../schemas/backtest';

const TIMEFRAMES = [
    { value: '1min', label: '1m' },
    { value: '5min', label: '5m' },
    { value: '15min', label: '15m' },
    { value: '30min', label: '30m' },
    { value: '1h', label: '1H' },
    { value: '4h', label: '4H' },
    { value: '1day', label: '1D' },
];

const HTF_OPTIONS = [
    { value: '1h', label: '1H' },
    { value: '4h', label: '4H' },
    { value: '1day', label: '1D' },
];

const QUICK_SYMBOLS = ['EUR/USD', 'GBP/USD', 'USD/JPY', 'XAU/USD', 'GBP/JPY', 'BTCUSDT', 'ETHUSDT', 'SPY', 'QQQ'];

function fmtMoney(val: number): string {
    const sign = val < 0 ? '-' : '';
    return `${sign}$${Math.abs(val).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function fmtPx(val: number | null | undefined, symbol: string): string {
    if (val === null || val === undefined) return '—';
    const digits = symbol.toUpperCase().includes('JPY') || symbol.toUpperCase().includes('XAU') ? 3 : symbol.toUpperCase().includes('BTC') || symbol.toUpperCase().includes('ETH') ? 2 : 5;
    return Number(val).toFixed(digits);
}

function fmtTime(ts: number): string {
    return new Date(ts * 1000).toISOString().replace('T', ' ').slice(0, 16);
}

function extractApiError(err: unknown, fallback: string): string {
    if (err && typeof err === 'object' && 'response' in err) {
        const resp = (err as { response?: { data?: { error?: string } } }).response;
        if (resp?.data?.error) return resp.data.error;
    }
    return fallback;
}

export default function BacktestPage() {
    const toast = useToast();
    const [sessions, setSessions] = useState<BacktestSession[]>([]);
    const [datasets, setDatasets] = useState<BacktestDataset[]>([]);
    const [activeState, setActiveState] = useState<BacktestState | null>(null);
    const [displayTf, setDisplayTf] = useState<string>('15min');
    const [layoutMode, setLayoutMode] = useState<'single' | 'dual'>('single');
    const [htfTf, setHtfTf] = useState<string>('4h');
    const [chartType, setChartType] = useState<BacktestChartType>('candles');
    const [indicators, setIndicators] = useState<BacktestIndicatorsConfig>({
        ema20: false,
        ema50: false,
        ema200: false,
        volume: true,
    });
    const [drawingMode, setDrawingMode] = useState<'none' | 'hline'>('none');
    const [horizontalLines, setHorizontalLines] = useState<number[]>([]);
    const [resetSignal, setResetSignal] = useState<number>(0);
    const [showSetup, setShowSetup] = useState<boolean>(false);
    const [ledgerTab, setLedgerTab] = useState<'open' | 'pending' | 'closed' | 'curve'>('open');
    const [isBusy, setIsBusy] = useState<boolean>(false);
    const [isLoading, setIsLoading] = useState<boolean>(true);
    const [isPlaying, setIsPlaying] = useState<boolean>(false);
    const [playSpeedMs, setPlaySpeedMs] = useState<number>(700);
    const playBusyRef = useRef<boolean>(false);

    // Setup form state
    const [symbolQuery, setSymbolQuery] = useState<string>('EUR/USD');
    const [symbolResults, setSymbolResults] = useState<BacktestSymbolResult[]>([]);
    const [tdConfigured, setTdConfigured] = useState<boolean>(true);
    const [baseTf, setBaseTf] = useState<string>('15min');
    const [outputSize, setOutputSize] = useState<number>(1500);
    const [startDate, setStartDate] = useState<string>('');
    const [endDate, setEndDate] = useState<string>('');
    const [startingBalance, setStartingBalance] = useState<string>('100000');
    const [spreadPips, setSpreadPips] = useState<string>('0.5');
    const [commissionPerLot, setCommissionPerLot] = useState<string>('5');
    const [sessionName, setSessionName] = useState<string>('');
    const [selectedDatasetId, setSelectedDatasetId] = useState<string>('');
    const [csvFile, setCsvFile] = useState<File | null>(null);
    const [csvSymbol, setCsvSymbol] = useState<string>('NAS100');

    // Order ticket state
    const [side, setSide] = useState<'BUY' | 'SELL'>('BUY');
    const [orderType, setOrderType] = useState<'MARKET' | 'LIMIT' | 'STOP'>('MARKET');
    const [sizeMode, setSizeMode] = useState<'RISK' | 'LOTS'>('RISK');
    const [riskPct, setRiskPct] = useState<string>('1.0');
    const [lotSize, setLotSize] = useState<string>('1.0');
    const [entryPrice, setEntryPrice] = useState<string>('');
    const [stopLoss, setStopLoss] = useState<string>('');
    const [takeProfit, setTakeProfit] = useState<string>('');

    const loadSessionsAndDatasets = useCallback(async () => {
        try {
            const [sessList, dsList, symInfo] = await Promise.all([
                backtestService.getSessions(),
                backtestService.getDatasets(),
                backtestService.searchSymbols(''),
            ]);
            setSessions(sessList);
            setDatasets(dsList);
            setSymbolResults(symInfo.results);
            setTdConfigured(symInfo.twelve_data_configured);
            return sessList;
        } catch (err) {
            toast.error(extractApiError(err, 'Failed to load backtest sessions.'));
            return [];
        } finally {
            setIsLoading(false);
        }
    }, [toast]);

    const activeHtfParam = layoutMode === 'dual' ? htfTf : undefined;
    const activeHtfRef = useRef<string | undefined>(activeHtfParam);
    const didInitRef = useRef<boolean>(false);

    useEffect(() => {
        activeHtfRef.current = activeHtfParam;
    }, [activeHtfParam]);

    const openSession = useCallback(async (id: number, tf?: string, nextHtf?: string) => {
        setIsBusy(true);
        setIsPlaying(false);
        try {
            const state = await backtestService.getState(id, tf, nextHtf ?? activeHtfRef.current);
            setActiveState(state);
            setDisplayTf(state.display_timeframe);
            setHorizontalLines([]);
        } catch (err) {
            toast.error(extractApiError(err, 'Failed to load session state.'));
        } finally {
            setIsBusy(false);
        }
    }, [toast]);

    useEffect(() => {
        if (didInitRef.current) return;
        didInitRef.current = true;
        void (async () => {
            const sessList = await loadSessionsAndDatasets();
            if (sessList.length > 0) {
                await openSession(sessList[0].id);
            } else {
                setShowSetup(true);
            }
        })();
    }, [loadSessionsAndDatasets, openSession]);

    const handleStepForward = useCallback(async (steps = 1) => {
        if (!activeState || !activeState.can_advance || playBusyRef.current) return;
        playBusyRef.current = true;
        try {
            const next = await backtestService.advance(activeState.session.id, {
                steps,
                display_tf: displayTf,
                ...(activeHtfParam ? { htf_tf: activeHtfParam } : {}),
            });
            setActiveState(next);
            if (!next.can_advance) setIsPlaying(false);
        } catch (err) {
            setIsPlaying(false);
            toast.error(extractApiError(err, 'Failed to advance replay.'));
        } finally {
            playBusyRef.current = false;
        }
    }, [activeHtfParam, activeState, displayTf, toast]);

    useEffect(() => {
        if (!isPlaying || !activeState?.can_advance) return undefined;
        const timer = window.setInterval(() => {
            void handleStepForward(1);
        }, playSpeedMs);
        return () => window.clearInterval(timer);
    }, [isPlaying, activeState?.can_advance, playSpeedMs, handleStepForward]);

    const handleRewind = async (steps: number) => {
        if (!activeState || !activeState.can_rewind) return;
        setIsPlaying(false);
        setIsBusy(true);
        try {
            const prev = await backtestService.rewind(activeState.session.id, {
                steps,
                display_tf: displayTf,
                ...(activeHtfParam ? { htf_tf: activeHtfParam } : {}),
            });
            setActiveState(prev);
        } catch (err) {
            toast.error(extractApiError(err, 'Failed to rewind replay.'));
        } finally {
            setIsBusy(false);
        }
    };

    const handleLoadMore = async () => {
        if (!activeState || activeState.session.dataset_provider === 'CSV') return;
        setIsPlaying(false);
        setIsBusy(true);
        try {
            const next = await backtestService.loadMore(activeState.session.id, {
                count: 1000,
                display_tf: displayTf,
                ...(activeHtfParam ? { htf_tf: activeHtfParam } : {}),
            });
            setActiveState(next);
            const added = next.added_candles ?? 0;
            if (added > 0) {
                toast.success(`Loaded ${added} earlier bars (total ${next.total_candles}).`);
            } else {
                toast.info('No earlier bars returned by provider.');
            }
        } catch (err) {
            toast.error(extractApiError(err, 'Failed to load earlier bars.'));
        } finally {
            setIsBusy(false);
        }
    };

    const handleSwitchDisplayTf = async (tf: string) => {
        setDisplayTf(tf);
        if (!activeState) return;
        try {
            const state = await backtestService.getState(activeState.session.id, tf, activeHtfParam);
            setActiveState(state);
        } catch (err) {
            toast.error(extractApiError(err, 'Failed to aggregate timeframe.'));
        }
    };

    const handleToggleLayout = async (nextMode: 'single' | 'dual', nextHtf?: string) => {
        const chosenHtf = nextHtf || htfTf;
        setLayoutMode(nextMode);
        if (nextHtf) setHtfTf(nextHtf);
        if (!activeState || nextMode !== 'dual') return;
        setIsBusy(true);
        try {
            const state = await backtestService.getState(activeState.session.id, displayTf, chosenHtf);
            setActiveState(state);
        } catch (err) {
            toast.error(extractApiError(err, 'Failed to load higher-timeframe chart.'));
        } finally {
            setIsBusy(false);
        }
    };

    const handleAddHorizontalLine = useCallback((price: number) => {
        setHorizontalLines((prev) => (prev.includes(price) ? prev : [...prev, price]));
        setDrawingMode('none');
        toast.info(`Added S/R level at ${price}`);
    }, [toast]);

    const handleSearchSymbols = async () => {
        try {
            const res = await backtestService.searchSymbols(symbolQuery);
            setSymbolResults(res.results);
            setTdConfigured(res.twelve_data_configured);
        } catch {
            toast.error('Symbol lookup failed.');
        }
    };

    const handleCreateSession = async () => {
        setIsBusy(true);
        try {
            const payload: Record<string, unknown> = {
                name: sessionName.trim() || `${symbolQuery.toUpperCase()} ${baseTf} Replay`,
                starting_balance: Number(startingBalance) || 100000,
                spread_pips: Number(spreadPips) || 0,
                commission_per_lot: Number(commissionPerLot) || 0,
            };
            if (selectedDatasetId) {
                payload.dataset_id = Number(selectedDatasetId);
            } else {
                payload.symbol = symbolQuery.trim();
                payload.timeframe = baseTf;
                payload.outputsize = outputSize;
                if (startDate) payload.start_date = startDate;
                if (endDate) payload.end_date = endDate;
            }
            if (activeHtfParam) payload.htf_tf = activeHtfParam;
            const created = await backtestService.createSession(payload);
            setActiveState(created);
            setDisplayTf(created.display_timeframe);
            setHorizontalLines([]);
            setShowSetup(false);
            await loadSessionsAndDatasets();
            toast.success(`Replay session ready for ${created.session.symbol}.`);
        } catch (err) {
            toast.error(extractApiError(err, 'Could not start backtest session.'));
        } finally {
            setIsBusy(false);
        }
    };

    const handleUploadCsv = async () => {
        if (!csvFile) {
            toast.error('Select an OHLC CSV file first.');
            return;
        }
        setIsBusy(true);
        try {
            const fd = new FormData();
            fd.append('file', csvFile);
            fd.append('symbol', csvSymbol.trim() || 'CUSTOM');
            fd.append('timeframe', baseTf);
            const ds = await backtestService.uploadCsvDataset(fd);
            setDatasets((prev) => [ds, ...prev]);
            setSelectedDatasetId(String(ds.id));
            setCsvFile(null);
            toast.success(`Uploaded ${ds.candles_count} candles for ${ds.symbol}.`);
        } catch (err) {
            toast.error(extractApiError(err, 'CSV upload failed.'));
        } finally {
            setIsBusy(false);
        }
    };

    const handleDeleteSession = async (id: number) => {
        setIsPlaying(false);
        try {
            await backtestService.deleteSession(id);
            const remaining = sessions.filter((s) => s.id !== id);
            setSessions(remaining);
            if (activeState?.session.id === id) {
                if (remaining.length > 0) {
                    await openSession(remaining[0].id);
                } else {
                    setActiveState(null);
                    setShowSetup(true);
                }
            }
            toast.success('Deleted backtest session.');
        } catch (err) {
            toast.error(extractApiError(err, 'Failed to delete session.'));
        }
    };

    const handlePlaceOrder = async () => {
        if (!activeState) return;
        setIsBusy(true);
        try {
            const payload: Record<string, unknown> = {
                side,
                order_type: orderType,
                display_tf: displayTf,
                ...(activeHtfParam ? { htf_tf: activeHtfParam } : {}),
            };
            if (sizeMode === 'RISK') {
                payload.risk_pct = Number(riskPct) || 1;
            } else {
                payload.lot_size = Number(lotSize) || 0.1;
            }
            if (orderType !== 'MARKET') payload.entry_price = Number(entryPrice);
            if (stopLoss.trim()) payload.stop_loss = Number(stopLoss);
            if (takeProfit.trim()) payload.take_profit = Number(takeProfit);

            const next = await backtestService.placeOrder(activeState.session.id, payload);
            setActiveState(next);
            setLedgerTab(orderType === 'MARKET' ? 'open' : 'pending');
            toast.success(`${side} ${orderType} order placed.`);
        } catch (err) {
            toast.error(extractApiError(err, 'Order rejected.'));
        } finally {
            setIsBusy(false);
        }
    };

    const handleOrderAction = async (order: BacktestOrder, action: 'be' | 'half' | 'close' | 'cancel') => {
        if (!activeState) return;
        setIsBusy(true);
        try {
            let next: BacktestState;
            if (action === 'be') {
                next = await backtestService.modifyOrder(activeState.session.id, order.id, {
                    breakeven: true,
                    display_tf: displayTf,
                    ...(activeHtfParam ? { htf_tf: activeHtfParam } : {}),
                });
            } else if (action === 'half') {
                const halfLots = Math.max(0.01, Number((Number(order.lot_size) / 2).toFixed(2)));
                next = await backtestService.closeOrder(activeState.session.id, order.id, {
                    close_lots: halfLots,
                    display_tf: displayTf,
                    ...(activeHtfParam ? { htf_tf: activeHtfParam } : {}),
                });
            } else if (action === 'close') {
                next = await backtestService.closeOrder(activeState.session.id, order.id, {
                    display_tf: displayTf,
                    ...(activeHtfParam ? { htf_tf: activeHtfParam } : {}),
                });
            } else {
                next = await backtestService.cancelOrder(activeState.session.id, order.id, displayTf, activeHtfParam);
            }
            setActiveState(next);
        } catch (err) {
            toast.error(extractApiError(err, 'Order action failed.'));
        } finally {
            setIsBusy(false);
        }
    };

    const rrPreview = useMemo(() => {
        const refEntry = orderType === 'MARKET' ? activeState?.current_candle?.close : Number(entryPrice);
        const sl = Number(stopLoss);
        const tp = Number(takeProfit);
        if (!refEntry || !sl || !tp) return null;
        const risk = Math.abs(refEntry - sl);
        const reward = Math.abs(tp - refEntry);
        if (risk <= 0) return null;
        return (reward / risk).toFixed(2);
    }, [activeState?.current_candle?.close, entryPrice, orderType, stopLoss, takeProfit]);

    if (isLoading) {
        return (
            <div className="bt-page">
                <div className="bt-card bt-empty">Loading FX Replay workspace...</div>
            </div>
        );
    }

    const analytics = activeState?.analytics;
    const activeSym = activeState?.session.symbol || symbolQuery;

    return (
        <div className="bt-page">
            <div className="bt-header">
                <div>
                    <h1 className="bt-title">FX Replay Backtesting</h1>
                    <p className="bt-subtitle">
                        Isolated bar-by-bar simulator powered by Twelve Data, Binance public klines, and uploaded OHLC CSVs.
                    </p>
                </div>
                <div className="bt-header-actions">
                    <button type="button" className="btn btn-primary" onClick={() => setShowSetup((p) => !p)}>
                        <Plus size={15} /> {showSetup ? 'Hide Setup' : 'New Replay Session'}
                    </button>
                </div>
            </div>

            {sessions.length > 0 && (
                <div className="bt-sessions-row" role="tablist" aria-label="Saved replay sessions">
                    {sessions.map((s) => (
                        <div
                            key={s.id}
                            className={`bt-session-tab ${activeState?.session.id === s.id ? 'active' : ''}`}
                        >
                            <button
                                type="button"
                                style={{ background: 'none', border: 'none', color: 'inherit', font: 'inherit', cursor: 'pointer' }}
                                onClick={() => void openSession(s.id)}
                            >
                                {s.symbol} · {s.base_timeframe} ({s.trades_count}T)
                            </button>
                            <button
                                type="button"
                                aria-label={`Delete session ${s.name}`}
                                style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', display: 'inline-flex' }}
                                onClick={() => void handleDeleteSession(s.id)}
                            >
                                <Trash2 size={13} />
                            </button>
                        </div>
                    ))}
                </div>
            )}

            {showSetup && (
                <div className="bt-card" data-testid="backtest-setup-panel">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                        <h2 style={{ fontSize: '1.05rem', fontWeight: 800 }}>Start New Replay Session</h2>
                        <span style={{ fontSize: '0.75rem', color: tdConfigured ? 'var(--success)' : 'var(--warning)', fontWeight: 700 }}>
                            {tdConfigured ? 'Twelve Data API active · Binance free · CSV ready' : 'TWELVE_DATA_API_KEY missing · Binance & CSV active'}
                        </span>
                    </div>

                    <div className="bt-symbol-list">
                        {QUICK_SYMBOLS.map((sym) => (
                            <button
                                key={sym}
                                type="button"
                                className={`bt-symbol-chip ${symbolQuery === sym && !selectedDatasetId ? 'active' : ''}`}
                                onClick={() => {
                                    setSelectedDatasetId('');
                                    setSymbolQuery(sym);
                                }}
                            >
                                {sym}
                            </button>
                        ))}
                    </div>

                    <div className="bt-setup-grid">
                        <div className="bt-field">
                            <label htmlFor="bt-symbol-input">Symbol (Any FX / Gold / Stock / Crypto)</label>
                            <div style={{ display: 'flex', gap: '0.4rem' }}>
                                <input
                                    id="bt-symbol-input"
                                    value={symbolQuery}
                                    onChange={(e) => {
                                        setSelectedDatasetId('');
                                        setSymbolQuery(e.target.value);
                                    }}
                                    placeholder="e.g. EUR/USD, XAU/USD, BTCUSDT"
                                />
                                <button type="button" className="btn btn-glass" onClick={() => void handleSearchSymbols()} aria-label="Search symbols">
                                    <Search size={14} />
                                </button>
                            </div>
                        </div>

                        <div className="bt-field">
                            <label htmlFor="bt-tf-select">Base Timeframe</label>
                            <select id="bt-tf-select" value={baseTf} onChange={(e) => setBaseTf(e.target.value)}>
                                {TIMEFRAMES.map((t) => (
                                    <option key={t.value} value={t.value}>{t.label}</option>
                                ))}
                            </select>
                        </div>

                        <div className="bt-field">
                            <label htmlFor="bt-bars-select">History Bars (Cached in DB)</label>
                            <select id="bt-bars-select" value={outputSize} onChange={(e) => setOutputSize(Number(e.target.value))}>
                                <option value={500}>500 bars</option>
                                <option value={1000}>1,000 bars</option>
                                <option value={1500}>1,500 bars</option>
                                <option value={2500}>2,500 bars</option>
                                <option value={5000}>5,000 bars</option>
                            </select>
                        </div>

                        <div className="bt-field">
                            <label htmlFor="bt-start-date">Start Date (Optional)</label>
                            <input id="bt-start-date" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
                        </div>

                        <div className="bt-field">
                            <label htmlFor="bt-end-date">End Date (Optional)</label>
                            <input id="bt-end-date" type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
                        </div>

                        <div className="bt-field">
                            <label htmlFor="bt-balance-input">Starting Balance ($)</label>
                            <input id="bt-balance-input" type="number" value={startingBalance} onChange={(e) => setStartingBalance(e.target.value)} />
                        </div>

                        <div className="bt-field">
                            <label htmlFor="bt-spread-input">Spread (pips)</label>
                            <input id="bt-spread-input" type="number" step="0.1" value={spreadPips} onChange={(e) => setSpreadPips(e.target.value)} />
                        </div>

                        <div className="bt-field">
                            <label htmlFor="bt-comm-input">Commission / Lot ($)</label>
                            <input id="bt-comm-input" type="number" step="0.5" value={commissionPerLot} onChange={(e) => setCommissionPerLot(e.target.value)} />
                        </div>

                        <div className="bt-field">
                            <label htmlFor="bt-cached-select">Or Reuse Cached / CSV Dataset</label>
                            <select id="bt-cached-select" value={selectedDatasetId} onChange={(e) => setSelectedDatasetId(e.target.value)}>
                                <option value="">Fetch fresh / auto-cache by symbol</option>
                                {datasets.map((d) => (
                                    <option key={d.id} value={d.id}>
                                        {d.symbol} · {d.timeframe} · {d.candles_count} bars ({d.provider})
                                    </option>
                                ))}
                            </select>
                        </div>

                        <div className="bt-field">
                            <label htmlFor="bt-name-input">Session Label</label>
                            <input id="bt-name-input" value={sessionName} onChange={(e) => setSessionName(e.target.value)} placeholder="Optional session name" />
                        </div>
                    </div>

                    {symbolResults.length > 0 && (
                        <div style={{ marginTop: '0.6rem', fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                            Matches: {symbolResults.slice(0, 8).map((r) => (
                                <button
                                    key={`${r.provider}-${r.symbol}`}
                                    type="button"
                                    className="bt-mini-btn"
                                    style={{ marginLeft: '0.35rem', marginTop: '0.25rem' }}
                                    onClick={() => {
                                        setSelectedDatasetId('');
                                        setSymbolQuery(r.symbol);
                                    }}
                                >
                                    {r.symbol}
                                </button>
                            ))}
                        </div>
                    )}

                    <div style={{ marginTop: '0.95rem', display: 'flex', justifyContent: 'space-between', gap: '0.8rem', flexWrap: 'wrap', alignItems: 'center' }}>
                        <div style={{ display: 'flex', gap: '0.45rem', alignItems: 'center', flexWrap: 'wrap' }}>
                            <input
                                aria-label="CSV symbol name"
                                value={csvSymbol}
                                onChange={(e) => setCsvSymbol(e.target.value)}
                                style={{ width: 96, padding: '0.4rem 0.5rem', background: 'var(--surface-100)', border: '1px solid var(--border-bright)', borderRadius: 'var(--radius-sm)', color: 'var(--text-primary)', fontSize: '0.8rem' }}
                                placeholder="Symbol"
                            />
                            <input
                                aria-label="Upload OHLC CSV file"
                                type="file"
                                accept=".csv,.tsv,.txt"
                                onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
                                style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}
                            />
                            <button type="button" className="btn btn-glass" disabled={isBusy || !csvFile} onClick={() => void handleUploadCsv()}>
                                <Upload size={14} /> Upload CSV
                            </button>
                        </div>

                        <button type="button" className="btn btn-primary" disabled={isBusy} onClick={() => void handleCreateSession()}>
                            {isBusy ? 'Loading Candles...' : 'Launch Replay Session'}
                        </button>
                    </div>
                </div>
            )}

            {!activeState ? (
                <div className="bt-card bt-empty">
                    Choose a pair above (e.g. <b>EUR/USD</b>, <b>XAU/USD</b>, <b>BTCUSDT</b>) or upload an OHLC CSV to launch your first isolated FX Replay session.
                </div>
            ) : (
                <>
                    {/* KPI Strip */}
                    {analytics && (
                        <div className="bt-kpi-strip">
                            <div className="bt-kpi">
                                <div className="bt-kpi-label">Balance</div>
                                <div className="bt-kpi-val">{fmtMoney(analytics.current_balance)}</div>
                            </div>
                            <div className="bt-kpi">
                                <div className="bt-kpi-label">Equity</div>
                                <div className="bt-kpi-val">{fmtMoney(analytics.equity)}</div>
                            </div>
                            <div className="bt-kpi">
                                <div className="bt-kpi-label">Floating PnL</div>
                                <div className={`bt-kpi-val ${analytics.floating_pnl > 0 ? 'pos' : analytics.floating_pnl < 0 ? 'neg' : ''}`}>
                                    {fmtMoney(analytics.floating_pnl)}
                                </div>
                            </div>
                            <div className="bt-kpi">
                                <div className="bt-kpi-label">Net PnL</div>
                                <div className={`bt-kpi-val ${analytics.net_pnl > 0 ? 'pos' : analytics.net_pnl < 0 ? 'neg' : ''}`}>
                                    {fmtMoney(analytics.net_pnl)}
                                </div>
                            </div>
                            <div className="bt-kpi">
                                <div className="bt-kpi-label">Win Rate</div>
                                <div className="bt-kpi-val">{analytics.win_rate.toFixed(1)}%</div>
                            </div>
                            <div className="bt-kpi">
                                <div className="bt-kpi-label">Profit Factor</div>
                                <div className="bt-kpi-val">{analytics.profit_factor.toFixed(2)}</div>
                            </div>
                            <div className="bt-kpi">
                                <div className="bt-kpi-label">Avg R</div>
                                <div className="bt-kpi-val">{analytics.avg_r.toFixed(2)}R</div>
                            </div>
                            <div className="bt-kpi">
                                <div className="bt-kpi-label">Max Drawdown</div>
                                <div className="bt-kpi-val neg">{fmtMoney(-analytics.max_drawdown)}</div>
                            </div>
                        </div>
                    )}

                    {/* Replay Controls Toolbar */}
                    <div className="bt-toolbar">
                        <div className="bt-toolbar-group">
                            {TIMEFRAMES.map((tf) => (
                                <button
                                    key={tf.value}
                                    type="button"
                                    className={`bt-tf-btn ${displayTf === tf.value ? 'active' : ''}`}
                                    onClick={() => void handleSwitchDisplayTf(tf.value)}
                                >
                                    {tf.label}
                                </button>
                            ))}
                        </div>

                        <div className="bt-toolbar-group">
                            <button type="button" className="bt-mini-btn" disabled={!activeState.can_rewind || isBusy} onClick={() => void handleRewind(5)} title="Rewind 5 bars">
                                <RotateCcw size={13} /> -5
                            </button>
                            <button type="button" className="bt-mini-btn" disabled={!activeState.can_rewind || isBusy} onClick={() => void handleRewind(1)} title="Rewind 1 bar">
                                <ChevronLeft size={14} />
                            </button>
                            <button
                                type="button"
                                className="btn btn-primary"
                                style={{ padding: '0.35rem 0.75rem', fontSize: '0.8rem' }}
                                disabled={!activeState.can_advance}
                                onClick={() => setIsPlaying((p) => !p)}
                            >
                                {isPlaying ? <><Pause size={14} /> Pause</> : <><Play size={14} /> Play</>}
                            </button>
                            <button type="button" className="bt-mini-btn" disabled={!activeState.can_advance || isBusy} onClick={() => void handleStepForward(1)} title="Step +1 bar">
                                <ChevronRight size={14} /> +1
                            </button>
                            <button type="button" className="bt-mini-btn" disabled={!activeState.can_advance || isBusy} onClick={() => void handleStepForward(5)} title="Step +5 bars">
                                <FastForward size={13} /> +5
                            </button>
                            <select
                                aria-label="Replay speed"
                                value={playSpeedMs}
                                onChange={(e) => setPlaySpeedMs(Number(e.target.value))}
                                style={{ padding: '0.26rem 0.45rem', fontSize: '0.75rem', background: 'var(--surface-100)', border: '1px solid var(--border-bright)', borderRadius: 'var(--radius-sm)', color: 'var(--text-primary)' }}
                            >
                                <option value={1200}>1x</option>
                                <option value={650}>2x</option>
                                <option value={320}>4x</option>
                                <option value={160}>8x</option>
                            </select>
                        </div>

                        <div className="bt-toolbar-group">
                            <button
                                type="button"
                                className="bt-mini-btn"
                                disabled={isBusy || activeState.session.dataset_provider === 'CSV'}
                                onClick={() => void handleLoadMore()}
                                title={
                                    activeState.session.dataset_provider === 'CSV'
                                        ? 'Upload a larger CSV file to add earlier history'
                                        : 'Fetch and prepend 1,000 earlier bars without shifting the replay cursor'
                                }
                            >
                                <History size={13} /> Load +1000
                            </button>
                            <span className="bt-progress">
                                Bar {activeState.cursor_index + 1} / {activeState.total_candles}
                            </span>
                        </div>
                    </div>

                    {/* Chart Style, Indicators, Drawings & Layout Strip */}
                    <div className="bt-chart-controls" role="toolbar" aria-label="Chart tools">
                        <div className="bt-ctrl-group">
                            <span className="bt-ctrl-label">Style</span>
                            {(['candles', 'bars', 'line'] as BacktestChartType[]).map((mode) => (
                                <button
                                    key={mode}
                                    type="button"
                                    className={`bt-tf-btn ${chartType === mode ? 'active' : ''}`}
                                    onClick={() => setChartType(mode)}
                                >
                                    {mode === 'candles' ? 'Candles' : mode === 'bars' ? 'Bars' : 'Line'}
                                </button>
                            ))}
                        </div>

                        <div className="bt-ctrl-group">
                            <span className="bt-ctrl-label">Indicators</span>
                            {([
                                { key: 'ema20', label: 'EMA 20' },
                                { key: 'ema50', label: 'EMA 50' },
                                { key: 'ema200', label: 'EMA 200' },
                                { key: 'volume', label: 'Vol' },
                            ] as const).map((item) => (
                                <button
                                    key={item.key}
                                    type="button"
                                    className={`bt-tf-btn ${indicators[item.key] ? 'active' : ''}`}
                                    aria-pressed={indicators[item.key]}
                                    onClick={() => setIndicators((prev) => ({ ...prev, [item.key]: !prev[item.key] }))}
                                >
                                    {item.label}
                                </button>
                            ))}
                        </div>

                        <div className="bt-ctrl-group">
                            <span className="bt-ctrl-label">Draw</span>
                            <button
                                type="button"
                                className={`bt-tf-btn ${drawingMode === 'hline' ? 'active' : ''}`}
                                aria-pressed={drawingMode === 'hline'}
                                onClick={() => setDrawingMode((prev) => (prev === 'hline' ? 'none' : 'hline'))}
                            >
                                <Minus size={12} /> H-Line
                            </button>
                            {horizontalLines.length > 0 && (
                                <button
                                    type="button"
                                    className="bt-mini-btn"
                                    onClick={() => setHorizontalLines([])}
                                >
                                    Clear ({horizontalLines.length})
                                </button>
                            )}
                            <button
                                type="button"
                                className="bt-mini-btn"
                                onClick={() => setResetSignal((prev) => prev + 1)}
                                title="Fit all revealed bars into view"
                            >
                                <Maximize2 size={12} /> Reset View
                            </button>
                        </div>

                        <div className="bt-ctrl-group">
                            <span className="bt-ctrl-label">Layout</span>
                            <button
                                type="button"
                                className={`bt-tf-btn ${layoutMode === 'single' ? 'active' : ''}`}
                                onClick={() => void handleToggleLayout('single')}
                            >
                                Single
                            </button>
                            <button
                                type="button"
                                className={`bt-tf-btn ${layoutMode === 'dual' ? 'active' : ''}`}
                                onClick={() => void handleToggleLayout('dual')}
                            >
                                <Columns2 size={12} /> Dual HTF
                            </button>
                            {layoutMode === 'dual' && (
                                <select
                                    aria-label="Higher timeframe"
                                    className="bt-ctrl-select"
                                    value={htfTf}
                                    onChange={(e) => void handleToggleLayout('dual', e.target.value)}
                                >
                                    {HTF_OPTIONS.map((opt) => (
                                        <option key={opt.value} value={opt.value}>{opt.label}</option>
                                    ))}
                                </select>
                            )}
                        </div>
                    </div>

                    {drawingMode === 'hline' && (
                        <div className="bt-draw-hint">Click on either chart canvas to place a horizontal support / resistance line.</div>
                    )}

                    {/* Main Replay Split Grid */}
                    <div className="bt-workspace">
                        <div className="bt-chart-col">
                            <div className={`bt-charts-grid ${layoutMode === 'dual' ? 'dual' : ''}`}>
                                <div className="bt-chart-box">
                                    <div className="bt-chart-head">
                                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
                                            <b>{activeSym} · {displayTf} · {activeState.session.dataset_provider}</b>
                                            {indicators.ema20 && <span className="bt-legend-ema20">EMA20</span>}
                                            {indicators.ema50 && <span className="bt-legend-ema50">EMA50</span>}
                                            {indicators.ema200 && <span className="bt-legend-ema200">EMA200</span>}
                                        </div>
                                        {activeState.current_candle && (
                                            <span className="bt-progress">
                                                {fmtTime(activeState.current_candle.time)} UTC · C {fmtPx(activeState.current_candle.close, activeSym)}
                                            </span>
                                        )}
                                    </div>
                                    <BacktestChart
                                        candles={activeState.candles}
                                        openOrders={activeState.open_orders}
                                        pendingOrders={activeState.pending_orders}
                                        trades={activeState.trades}
                                        chartType={chartType}
                                        indicators={indicators}
                                        drawingMode={drawingMode}
                                        horizontalLines={horizontalLines}
                                        onAddHorizontalLine={handleAddHorizontalLine}
                                        resetSignal={resetSignal}
                                        compact={layoutMode === 'dual'}
                                        testId="backtest-chart-canvas"
                                    />
                                </div>

                                {layoutMode === 'dual' && (
                                    <div className="bt-chart-box" data-testid="backtest-htf-panel">
                                        <div className="bt-chart-head">
                                            <b>{activeSym} · {activeState.htf_timeframe || htfTf} (HTF · Revealed Only)</b>
                                            <span className="bt-progress">
                                                {(activeState.htf_candles?.length ?? 0)} bars
                                            </span>
                                        </div>
                                        <BacktestChart
                                            candles={activeState.htf_candles ?? []}
                                            openOrders={activeState.open_orders}
                                            pendingOrders={activeState.pending_orders}
                                            trades={activeState.trades}
                                            chartType={chartType}
                                            indicators={indicators}
                                            drawingMode={drawingMode}
                                            horizontalLines={horizontalLines}
                                            onAddHorizontalLine={handleAddHorizontalLine}
                                            resetSignal={resetSignal}
                                            compact
                                            testId="backtest-htf-chart-canvas"
                                        />
                                    </div>
                                )}
                            </div>

                            <div className="bt-card">
                                <div className="bt-tabs">
                                    <button type="button" className={`bt-tf-btn ${ledgerTab === 'open' ? 'active' : ''}`} onClick={() => setLedgerTab('open')}>
                                        Open ({activeState.open_orders.length})
                                    </button>
                                    <button type="button" className={`bt-tf-btn ${ledgerTab === 'pending' ? 'active' : ''}`} onClick={() => setLedgerTab('pending')}>
                                        Pending ({activeState.pending_orders.length})
                                    </button>
                                    <button type="button" className={`bt-tf-btn ${ledgerTab === 'closed' ? 'active' : ''}`} onClick={() => setLedgerTab('closed')}>
                                        Closed Trades ({activeState.trades.length})
                                    </button>
                                    <button type="button" className={`bt-tf-btn ${ledgerTab === 'curve' ? 'active' : ''}`} onClick={() => setLedgerTab('curve')}>
                                        Equity Curve
                                    </button>
                                </div>

                                {ledgerTab === 'open' && (
                                    activeState.open_orders.length === 0 ? (
                                        <div className="bt-empty">No open simulated positions.</div>
                                    ) : (
                                        <div className="bt-table-wrap">
                                            <table className="bt-table">
                                                <thead>
                                                    <tr>
                                                        <th>Side</th>
                                                        <th className="num">Lots</th>
                                                        <th className="num">Entry</th>
                                                        <th className="num">SL</th>
                                                        <th className="num">TP</th>
                                                        <th className="num">Actions</th>
                                                    </tr>
                                                </thead>
                                                <tbody>
                                                    {activeState.open_orders.map((o) => (
                                                        <tr key={o.id}>
                                                            <td style={{ color: o.side === 'BUY' ? 'var(--success)' : 'var(--danger)', fontWeight: 700 }}>{o.side}</td>
                                                            <td className="num">{Number(o.lot_size).toFixed(2)}</td>
                                                            <td className="num">{fmtPx(o.entry_price, activeSym)}</td>
                                                            <td className="num">{fmtPx(o.stop_loss, activeSym)}</td>
                                                            <td className="num">{fmtPx(o.take_profit, activeSym)}</td>
                                                            <td>
                                                                <div className="bt-row-actions">
                                                                    <button type="button" className="bt-mini-btn" onClick={() => void handleOrderAction(o, 'be')}>BE</button>
                                                                    <button type="button" className="bt-mini-btn" onClick={() => void handleOrderAction(o, 'half')}>Close 50%</button>
                                                                    <button type="button" className="bt-mini-btn" onClick={() => void handleOrderAction(o, 'close')}>Close</button>
                                                                </div>
                                                            </td>
                                                        </tr>
                                                    ))}
                                                </tbody>
                                            </table>
                                        </div>
                                    )
                                )}

                                {ledgerTab === 'pending' && (
                                    activeState.pending_orders.length === 0 ? (
                                        <div className="bt-empty">No pending limit or stop orders.</div>
                                    ) : (
                                        <div className="bt-table-wrap">
                                            <table className="bt-table">
                                                <thead>
                                                    <tr>
                                                        <th>Order</th>
                                                        <th className="num">Lots</th>
                                                        <th className="num">Trigger</th>
                                                        <th className="num">SL</th>
                                                        <th className="num">TP</th>
                                                        <th className="num">Action</th>
                                                    </tr>
                                                </thead>
                                                <tbody>
                                                    {activeState.pending_orders.map((p) => (
                                                        <tr key={p.id}>
                                                            <td>{p.side} {p.order_type}</td>
                                                            <td className="num">{Number(p.lot_size).toFixed(2)}</td>
                                                            <td className="num">{fmtPx(p.entry_price, activeSym)}</td>
                                                            <td className="num">{fmtPx(p.stop_loss, activeSym)}</td>
                                                            <td className="num">{fmtPx(p.take_profit, activeSym)}</td>
                                                            <td className="num">
                                                                <button type="button" className="bt-mini-btn" onClick={() => void handleOrderAction(p, 'cancel')}>Cancel</button>
                                                            </td>
                                                        </tr>
                                                    ))}
                                                </tbody>
                                            </table>
                                        </div>
                                    )
                                )}

                                {ledgerTab === 'closed' && (
                                    activeState.trades.length === 0 ? (
                                        <div className="bt-empty">No closed trades yet in this session.</div>
                                    ) : (
                                        <div className="bt-table-wrap">
                                            <table className="bt-table">
                                                <thead>
                                                    <tr>
                                                        <th>Side</th>
                                                        <th>Reason</th>
                                                        <th className="num">Lots</th>
                                                        <th className="num">Entry</th>
                                                        <th className="num">Exit</th>
                                                        <th className="num">Pips</th>
                                                        <th className="num">R</th>
                                                        <th className="num">Net PnL</th>
                                                    </tr>
                                                </thead>
                                                <tbody>
                                                    {activeState.trades.map((t) => (
                                                        <tr key={t.id}>
                                                            <td style={{ color: t.side === 'BUY' ? 'var(--success)' : 'var(--danger)', fontWeight: 700 }}>{t.side}</td>
                                                            <td>{t.close_reason}</td>
                                                            <td className="num">{Number(t.lot_size).toFixed(2)}</td>
                                                            <td className="num">{fmtPx(t.entry_price, activeSym)}</td>
                                                            <td className="num">{fmtPx(t.exit_price, activeSym)}</td>
                                                            <td className="num">{Number(t.pips).toFixed(1)}</td>
                                                            <td className="num">{t.realized_r !== null ? `${Number(t.realized_r).toFixed(2)}R` : '—'}</td>
                                                            <td className="num" style={{ color: t.profit_loss >= 0 ? 'var(--success)' : 'var(--danger)', fontWeight: 700 }}>
                                                                {fmtMoney(Number(t.profit_loss))}
                                                            </td>
                                                        </tr>
                                                    ))}
                                                </tbody>
                                            </table>
                                        </div>
                                    )
                                )}

                                {ledgerTab === 'curve' && analytics && (
                                    <div style={{ width: '100%', height: 220, marginTop: '0.75rem' }}>
                                        <ResponsiveContainer width="100%" height="100%">
                                            <AreaChart data={analytics.equity_curve}>
                                                <XAxis dataKey="index" hide />
                                                <YAxis domain={['auto', 'auto']} width={72} tick={{ fill: '#94a3b8', fontSize: 11 }} />
                                                <Tooltip />
                                                <Area type="monotone" dataKey="equity" stroke="#6366f1" fill="rgba(99, 102, 241, 0.18)" strokeWidth={2} />
                                            </AreaChart>
                                        </ResponsiveContainer>
                                    </div>
                                )}
                            </div>
                        </div>

                        {/* Right Simulated Order Ticket */}
                        <aside className="bt-ticket" aria-label="Order ticket">
                            <h3 style={{ fontSize: '0.95rem', fontWeight: 800 }}>Simulated Order Ticket</h3>
                            <div className="bt-side-toggle">
                                <button type="button" className={`bt-side-btn buy ${side === 'BUY' ? 'active' : ''}`} onClick={() => setSide('BUY')}>
                                    BUY
                                </button>
                                <button type="button" className={`bt-side-btn sell ${side === 'SELL' ? 'active' : ''}`} onClick={() => setSide('SELL')}>
                                    SELL
                                </button>
                            </div>

                            <div className="bt-field">
                                <label htmlFor="bt-order-type">Order Type</label>
                                <select id="bt-order-type" value={orderType} onChange={(e) => setOrderType(e.target.value as 'MARKET' | 'LIMIT' | 'STOP')}>
                                    <option value="MARKET">Market</option>
                                    <option value="LIMIT">Limit</option>
                                    <option value="STOP">Stop</option>
                                </select>
                            </div>

                            {orderType !== 'MARKET' && (
                                <div className="bt-field">
                                    <label htmlFor="bt-entry-price">Entry Trigger Price</label>
                                    <input id="bt-entry-price" type="number" step="any" value={entryPrice} onChange={(e) => setEntryPrice(e.target.value)} placeholder={String(activeState.current_candle?.close ?? '')} />
                                </div>
                            )}

                            <div className="bt-grid-2">
                                <div className="bt-field">
                                    <label htmlFor="bt-size-mode">Sizing</label>
                                    <select id="bt-size-mode" value={sizeMode} onChange={(e) => setSizeMode(e.target.value as 'RISK' | 'LOTS')}>
                                        <option value="RISK">Risk %</option>
                                        <option value="LOTS">Fixed Lots</option>
                                    </select>
                                </div>
                                <div className="bt-field">
                                    <label htmlFor="bt-size-val">{sizeMode === 'RISK' ? 'Risk (%)' : 'Lot Size'}</label>
                                    {sizeMode === 'RISK' ? (
                                        <input id="bt-size-val" type="number" step="0.1" value={riskPct} onChange={(e) => setRiskPct(e.target.value)} />
                                    ) : (
                                        <input id="bt-size-val" type="number" step="0.01" value={lotSize} onChange={(e) => setLotSize(e.target.value)} />
                                    )}
                                </div>
                            </div>

                            <div className="bt-grid-2">
                                <div className="bt-field">
                                    <label htmlFor="bt-sl">Stop Loss</label>
                                    <input id="bt-sl" type="number" step="any" value={stopLoss} onChange={(e) => setStopLoss(e.target.value)} placeholder="Optional" />
                                </div>
                                <div className="bt-field">
                                    <label htmlFor="bt-tp">Take Profit</label>
                                    <input id="bt-tp" type="number" step="any" value={takeProfit} onChange={(e) => setTakeProfit(e.target.value)} placeholder="Optional" />
                                </div>
                            </div>

                            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem', color: 'var(--text-secondary)', fontVariantNumeric: 'tabular-nums' }}>
                                <span>Planned R:R</span>
                                <b>{rrPreview ? `${rrPreview}R` : '—'}</b>
                            </div>

                            <button
                                type="button"
                                className="btn btn-primary"
                                style={{
                                    width: '100%',
                                    justifyContent: 'center',
                                    background: side === 'BUY' ? 'var(--success)' : 'var(--danger)',
                                    borderColor: 'transparent',
                                }}
                                disabled={isBusy}
                                onClick={() => void handlePlaceOrder()}
                            >
                                Place {side} {orderType}
                            </button>

                            <p style={{ fontSize: '0.72rem', color: 'var(--text-muted)', lineHeight: 1.45 }}>
                                Conservative fill rule: if both SL and TP occur inside the same candle, SL fills first. Isolated from live trades and Prop Risk Guard.
                            </p>
                        </aside>
                    </div>
                </>
            )}
        </div>
    );
}
