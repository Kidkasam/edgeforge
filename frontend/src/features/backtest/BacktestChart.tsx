import { useEffect, useRef } from 'react';
import {
    BarSeries,
    CandlestickSeries,
    HistogramSeries,
    LineSeries,
    createChart,
    createSeriesMarkers,
    type IChartApi,
    type IPriceLine,
    type ISeriesApi,
    type ISeriesMarkersPluginApi,
    type SeriesMarker,
    type Time,
} from 'lightweight-charts';
import { useTheme } from '../../hooks/useTheme';
import type { BacktestCandlePoint, BacktestOrder, BacktestTrade } from '../../schemas/backtest';

export type BacktestChartType = 'candles' | 'bars' | 'line';

export interface BacktestIndicatorsConfig {
    ema20: boolean;
    ema50: boolean;
    ema200: boolean;
    volume: boolean;
}

interface BacktestChartProps {
    candles: BacktestCandlePoint[];
    openOrders?: BacktestOrder[];
    pendingOrders?: BacktestOrder[];
    trades?: BacktestTrade[];
    chartType?: BacktestChartType;
    indicators?: BacktestIndicatorsConfig;
    drawingMode?: 'none' | 'hline';
    horizontalLines?: number[];
    onAddHorizontalLine?: (price: number) => void;
    resetSignal?: number;
    compact?: boolean;
    testId?: string;
}

const DEFAULT_INDICATORS: BacktestIndicatorsConfig = {
    ema20: false,
    ema50: false,
    ema200: false,
    volume: false,
};

function computeEma(candles: BacktestCandlePoint[], period: number): Array<{ time: Time; value: number }> {
    if (candles.length < period) return [];
    const k = 2 / (period + 1);
    let seedSum = 0;
    for (let i = 0; i < period; i += 1) {
        seedSum += candles[i].close;
    }
    let ema = seedSum / period;
    const out: Array<{ time: Time; value: number }> = [
        { time: candles[period - 1].time as Time, value: ema },
    ];
    for (let i = period; i < candles.length; i += 1) {
        ema = candles[i].close * k + ema * (1 - k);
        out.push({ time: candles[i].time as Time, value: ema });
    }
    return out;
}

function snapTimeToCandle(candles: BacktestCandlePoint[], ts: number): number | null {
    if (!candles.length || ts < candles[0].time) return null;
    let lo = 0;
    let hi = candles.length - 1;
    let best = candles[0].time;
    while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (candles[mid].time <= ts) {
            best = candles[mid].time;
            lo = mid + 1;
        } else {
            hi = mid - 1;
        }
    }
    return best;
}

export default function BacktestChart({
    candles,
    openOrders = [],
    pendingOrders = [],
    trades = [],
    chartType = 'candles',
    indicators = DEFAULT_INDICATORS,
    drawingMode = 'none',
    horizontalLines = [],
    onAddHorizontalLine,
    resetSignal = 0,
    compact = false,
    testId = 'backtest-chart-canvas',
}: BacktestChartProps) {
    const containerRef = useRef<HTMLDivElement | null>(null);
    const chartRef = useRef<IChartApi | null>(null);
    const mainSeriesRef = useRef<ISeriesApi<'Candlestick' | 'Bar' | 'Line'> | null>(null);
    const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null);
    const ema20SeriesRef = useRef<ISeriesApi<'Line'> | null>(null);
    const ema50SeriesRef = useRef<ISeriesApi<'Line'> | null>(null);
    const ema200SeriesRef = useRef<ISeriesApi<'Line'> | null>(null);
    const markersPluginRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
    const priceLinesRef = useRef<IPriceLine[]>([]);
    const prevLengthRef = useRef<number>(0);
    const drawingModeRef = useRef<'none' | 'hline'>(drawingMode);
    const onAddLineRef = useRef<((price: number) => void) | undefined>(onAddHorizontalLine);
    const { theme } = useTheme();

    useEffect(() => {
        drawingModeRef.current = drawingMode;
    }, [drawingMode]);

    useEffect(() => {
        onAddLineRef.current = onAddHorizontalLine;
    }, [onAddHorizontalLine]);

    useEffect(() => {
        const container = containerRef.current;
        if (!container) return undefined;

        const isLight = theme === 'light';
        const fallbackHeight = compact ? 420 : 500;
        const chart = createChart(container, {
            width: container.clientWidth || 720,
            height: container.clientHeight || fallbackHeight,
            layout: {
                background: { color: isLight ? '#ffffff' : '#0f111a' },
                textColor: isLight ? '#475569' : '#94a3b8',
            },
            grid: {
                vertLines: { color: isLight ? 'rgba(15, 23, 42, 0.06)' : 'rgba(148, 163, 184, 0.08)' },
                horzLines: { color: isLight ? 'rgba(15, 23, 42, 0.06)' : 'rgba(148, 163, 184, 0.08)' },
            },
            crosshair: {
                vertLine: { color: 'rgba(99, 102, 241, 0.5)' },
                horzLine: { color: 'rgba(99, 102, 241, 0.5)' },
            },
            rightPriceScale: { borderColor: isLight ? 'rgba(15, 23, 42, 0.14)' : 'rgba(148, 163, 184, 0.2)' },
            timeScale: {
                borderColor: isLight ? 'rgba(15, 23, 42, 0.14)' : 'rgba(148, 163, 184, 0.2)',
                timeVisible: true,
                secondsVisible: false,
            },
        });

        let mainSeries: ISeriesApi<'Candlestick' | 'Bar' | 'Line'>;
        if (chartType === 'bars') {
            mainSeries = chart.addSeries(BarSeries, {
                upColor: '#10b981',
                downColor: '#f43f5e',
            });
        } else if (chartType === 'line') {
            mainSeries = chart.addSeries(LineSeries, {
                color: '#6366f1',
                lineWidth: 2,
            });
        } else {
            mainSeries = chart.addSeries(CandlestickSeries, {
                upColor: '#10b981',
                downColor: '#f43f5e',
                borderUpColor: '#10b981',
                borderDownColor: '#f43f5e',
                wickUpColor: '#10b981',
                wickDownColor: '#f43f5e',
            });
        }

        const volumeSeries = chart.addSeries(HistogramSeries, {
            priceFormat: { type: 'volume' },
            priceScaleId: '',
        });
        volumeSeries.priceScale().applyOptions({
            scaleMargins: { top: 0.78, bottom: 0 },
        });

        const ema20Series = chart.addSeries(LineSeries, {
            color: '#06b6d4',
            lineWidth: 1,
            priceLineVisible: false,
            lastValueVisible: false,
        });
        const ema50Series = chart.addSeries(LineSeries, {
            color: '#818cf8',
            lineWidth: 1,
            priceLineVisible: false,
            lastValueVisible: false,
        });
        const ema200Series = chart.addSeries(LineSeries, {
            color: '#f59e0b',
            lineWidth: 2,
            priceLineVisible: false,
            lastValueVisible: false,
        });

        const markersPlugin = createSeriesMarkers(mainSeries, []);

        chart.subscribeClick((param) => {
            if (drawingModeRef.current !== 'hline' || !param.point) return;
            const price = mainSeries.coordinateToPrice(param.point.y);
            if (price !== null && Number.isFinite(price)) {
                onAddLineRef.current?.(Number(price.toFixed(6)));
            }
        });

        chartRef.current = chart;
        mainSeriesRef.current = mainSeries;
        volumeSeriesRef.current = volumeSeries;
        ema20SeriesRef.current = ema20Series;
        ema50SeriesRef.current = ema50Series;
        ema200SeriesRef.current = ema200Series;
        markersPluginRef.current = markersPlugin;
        prevLengthRef.current = 0;

        const applySize = () => {
            if (containerRef.current && chartRef.current) {
                chartRef.current.applyOptions({
                    width: containerRef.current.clientWidth || 720,
                    height: containerRef.current.clientHeight || fallbackHeight,
                });
            }
        };

        let observer: ResizeObserver | null = null;
        if (typeof ResizeObserver !== 'undefined') {
            observer = new ResizeObserver(applySize);
            observer.observe(container);
        }
        window.addEventListener('resize', applySize);

        return () => {
            window.removeEventListener('resize', applySize);
            observer?.disconnect();
            priceLinesRef.current = [];
            markersPluginRef.current = null;
            chart.remove();
            chartRef.current = null;
            mainSeriesRef.current = null;
            volumeSeriesRef.current = null;
            ema20SeriesRef.current = null;
            ema50SeriesRef.current = null;
            ema200SeriesRef.current = null;
        };
    }, [theme, chartType, compact]);

    useEffect(() => {
        const series = mainSeriesRef.current;
        const chart = chartRef.current;
        if (!series || !chart) return;

        if (chartType === 'line') {
            (series as ISeriesApi<'Line'>).setData(
                candles.map((c) => ({ time: c.time as Time, value: c.close })),
            );
        } else {
            (series as ISeriesApi<'Candlestick' | 'Bar'>).setData(
                candles.map((c) => ({
                    time: c.time as Time,
                    open: c.open,
                    high: c.high,
                    low: c.low,
                    close: c.close,
                })),
            );
        }

        if (prevLengthRef.current === 0 || Math.abs(candles.length - prevLengthRef.current) > 25) {
            chart.timeScale().fitContent();
        }
        prevLengthRef.current = candles.length;
    }, [candles, theme, chartType]);

    useEffect(() => {
        volumeSeriesRef.current?.setData(
            indicators.volume
                ? candles.map((c) => ({
                    time: c.time as Time,
                    value: c.volume,
                    color: c.close >= c.open ? 'rgba(16, 185, 129, 0.28)' : 'rgba(244, 63, 94, 0.28)',
                }))
                : [],
        );
        ema20SeriesRef.current?.setData(indicators.ema20 ? computeEma(candles, 20) : []);
        ema50SeriesRef.current?.setData(indicators.ema50 ? computeEma(candles, 50) : []);
        ema200SeriesRef.current?.setData(indicators.ema200 ? computeEma(candles, 200) : []);
    }, [candles, indicators, theme, chartType]);

    useEffect(() => {
        const plugin = markersPluginRef.current;
        if (!plugin) return;

        const markers: SeriesMarker<Time>[] = [];
        for (const o of openOrders) {
            if (!o.opened_at_time) continue;
            const snapped = snapTimeToCandle(candles, o.opened_at_time);
            if (snapped === null) continue;
            markers.push({
                time: snapped as Time,
                position: o.side === 'BUY' ? 'belowBar' : 'aboveBar',
                color: o.side === 'BUY' ? '#10b981' : '#f43f5e',
                shape: o.side === 'BUY' ? 'arrowUp' : 'arrowDown',
                text: o.side === 'BUY' ? 'B' : 'S',
            });
        }
        for (const t of trades) {
            const entryTime = snapTimeToCandle(candles, t.opened_at_time);
            if (entryTime !== null) {
                markers.push({
                    time: entryTime as Time,
                    position: t.side === 'BUY' ? 'belowBar' : 'aboveBar',
                    color: t.side === 'BUY' ? '#10b981' : '#f43f5e',
                    shape: t.side === 'BUY' ? 'arrowUp' : 'arrowDown',
                    text: t.side === 'BUY' ? 'B' : 'S',
                });
            }
            const exitTime = snapTimeToCandle(candles, t.closed_at_time);
            if (exitTime !== null) {
                markers.push({
                    time: exitTime as Time,
                    position: t.side === 'BUY' ? 'aboveBar' : 'belowBar',
                    color: t.outcome === 'WIN' ? '#10b981' : t.outcome === 'LOSS' ? '#f43f5e' : '#94a3b8',
                    shape: 'circle',
                    text: 'EX',
                });
            }
        }

        markers.sort((a, b) => Number(a.time) - Number(b.time));
        plugin.setMarkers(markers);
    }, [openOrders, trades, candles, theme, chartType]);

    useEffect(() => {
        const series = mainSeriesRef.current;
        if (!series) return;

        for (const line of priceLinesRef.current) {
            try {
                series.removePriceLine(line);
            } catch {
                // Chart recreated
            }
        }
        priceLinesRef.current = [];

        const created: IPriceLine[] = [];
        for (const o of openOrders) {
            created.push(series.createPriceLine({
                price: Number(o.entry_price),
                color: '#6366f1',
                lineWidth: 2,
                lineStyle: 0,
                title: `${o.side} ${Number(o.lot_size)}`,
            }));
            if (o.stop_loss) {
                created.push(series.createPriceLine({
                    price: Number(o.stop_loss),
                    color: '#f43f5e',
                    lineWidth: 1,
                    lineStyle: 2,
                    title: 'SL',
                }));
            }
            if (o.take_profit) {
                created.push(series.createPriceLine({
                    price: Number(o.take_profit),
                    color: '#10b981',
                    lineWidth: 1,
                    lineStyle: 2,
                    title: 'TP',
                }));
            }
        }

        for (const p of pendingOrders) {
            created.push(series.createPriceLine({
                price: Number(p.entry_price),
                color: '#f59e0b',
                lineWidth: 1,
                lineStyle: 1,
                title: `${p.side} ${p.order_type}`,
            }));
        }

        for (const price of horizontalLines) {
            created.push(series.createPriceLine({
                price: Number(price),
                color: '#22d3ee',
                lineWidth: 1,
                lineStyle: 2,
                title: 'S/R',
            }));
        }

        priceLinesRef.current = created;
    }, [openOrders, pendingOrders, horizontalLines, candles, theme, chartType]);

    useEffect(() => {
        if (resetSignal > 0) {
            chartRef.current?.timeScale().fitContent();
        }
    }, [resetSignal]);

    return (
        <div
            ref={containerRef}
            className={`bt-chart-canvas ${compact ? 'bt-chart-canvas-dual' : ''} ${drawingMode === 'hline' ? 'is-drawing' : ''}`}
            data-testid={testId}
        />
    );
}
