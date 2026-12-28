import { useEffect, useMemo, useRef, useState } from 'react';
import { CandlestickSeries, createChart, type IChartApi, type Time } from 'lightweight-charts';
import { tradeService } from '../services/api';
import { useToast } from '../hooks/useToast';
import type { OhlcCandle, TradeRecord } from '../schemas/api';

interface TradeReplayChartProps {
    trade: TradeRecord;
    onOhlcSaved: () => void;
}

export default function TradeReplayChart({ trade, onOhlcSaved }: TradeReplayChartProps) {
    const containerRef = useRef<HTMLDivElement | null>(null);
    const toast = useToast();
    const [showJsonForm, setShowJsonForm] = useState(false);
    const [rawJson, setRawJson] = useState('');
    const candles: OhlcCandle[] = useMemo(() => trade.ohlc_data || [], [trade.ohlc_data]);

    useEffect(() => {
        const container = containerRef.current;
        if (!container || candles.length === 0) return undefined;

        const chart: IChartApi = createChart(container, {
            width: container.clientWidth || 560,
            height: 260,
            layout: {
                background: { color: '#0f111a' },
                textColor: '#94a3b8',
            },
            grid: {
                vertLines: { color: 'rgba(148, 163, 184, 0.1)' },
                horzLines: { color: 'rgba(148, 163, 184, 0.1)' },
            },
            rightPriceScale: { borderColor: 'rgba(148, 163, 184, 0.2)' },
            timeScale: { borderColor: 'rgba(148, 163, 184, 0.2)' },
        });

        const series = chart.addSeries(CandlestickSeries, {
            upColor: '#10b981',
            downColor: '#f43f5e',
            borderUpColor: '#10b981',
            borderDownColor: '#f43f5e',
            wickUpColor: '#10b981',
            wickDownColor: '#f43f5e',
        });

        const formatted = candles.map((c) => ({
            time: c.time as Time,
            open: c.open,
            high: c.high,
            low: c.low,
            close: c.close,
        }));
        series.setData(formatted);

        series.createPriceLine({ price: Number(trade.entry_price), color: '#818cf8', lineWidth: 2, title: 'ENTRY' });
        series.createPriceLine({ price: Number(trade.exit_price), color: '#06b6d4', lineWidth: 2, title: 'EXIT' });
        series.createPriceLine({ price: Number(trade.stop_loss), color: '#f43f5e', lineWidth: 1, title: 'SL' });
        series.createPriceLine({ price: Number(trade.take_profit), color: '#10b981', lineWidth: 1, title: 'TP' });
        chart.timeScale().fitContent();

        const handleResize = () => {
            if (containerRef.current) {
                chart.applyOptions({ width: containerRef.current.clientWidth || 560 });
            }
        };
        window.addEventListener('resize', handleResize);

        return () => {
            window.removeEventListener('resize', handleResize);
            chart.remove();
        };
    }, [candles, trade.entry_price, trade.exit_price, trade.stop_loss, trade.take_profit]);

    const handleAttachOhlc = async () => {
        try {
            const parsed = JSON.parse(rawJson);
            if (!Array.isArray(parsed)) {
                toast.error('OHLC payload must be a JSON array.');
                return;
            }
            await tradeService.attachOhlc(trade.id, parsed);
            toast.success('Attached candlestick OHLC data for replay.');
            setShowJsonForm(false);
            setRawJson('');
            onOhlcSaved();
        } catch {
            toast.error('Invalid OHLC JSON array. Expected [{time, open, high, low, close}].');
        }
    };

    return (
        <div className="platform-card">
            <div className="platform-card-header">
                <h3 className="platform-card-title">Chart Context & Replay</h3>
                <button type="button" className="btn btn-glass" onClick={() => setShowJsonForm((p) => !p)}>
                    {showJsonForm ? 'Hide OHLC Input' : 'Attach OHLC JSON'}
                </button>
            </div>

            {candles.length === 0 ? (
                <div className="platform-empty">
                    No OHLC candles attached yet. Attach historical candles JSON to render interactive Entry / SL / TP / Exit replay in Lightweight Charts.
                </div>
            ) : (
                <div ref={containerRef} style={{ width: '100%', height: '260px' }} />
            )}

            {showJsonForm && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                    <textarea
                        rows={4}
                        className="input-field"
                        placeholder='[{"time": 1735689600, "open": 1.084, "high": 1.086, "low": 1.083, "close": 1.085}]'
                        value={rawJson}
                        onChange={(e) => setRawJson(e.target.value)}
                    />
                    <button type="button" className="btn btn-primary" onClick={handleAttachOhlc}>
                        Save OHLC Series
                    </button>
                </div>
            )}
        </div>
    );
}
