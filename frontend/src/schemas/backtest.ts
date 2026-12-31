export interface BacktestCandlePoint {
    time: number;
    open: number;
    high: number;
    low: number;
    close: number;
    volume: number;
}

export interface BacktestSymbolCategory {
    key: string;
    label: string;
}

export interface BacktestSymbolResult {
    symbol: string;
    instrument_name: string;
    instrument_type: string;
    category?: string;
    exchange?: string;
    provider: 'TWELVE_DATA' | 'BINANCE' | 'CSV' | 'EXNESS' | 'ARCHIVE';
}

export interface BacktestArchiveItem {
    canonical: string;
    symbol: string;
    source: string;
    base_timeframe: string;
    available_timeframes: string[];
    start_time: number | null;
    end_time: number | null;
    counts: Record<string, number>;
    size_mb: number;
    updated_at: string;
}

export interface BacktestDataset {
    id: number;
    provider: 'TWELVE_DATA' | 'BINANCE' | 'CSV' | 'ARCHIVE';
    symbol: string;
    timeframe: string;
    label: string;
    start_time: number | null;
    end_time: number | null;
    candles_count: number;
    created_at: string;
}

export interface BacktestSession {
    id: number;
    dataset: number;
    dataset_provider: string;
    name: string;
    symbol: string;
    base_timeframe: string;
    starting_balance: number;
    current_balance: number;
    commission_per_lot: number;
    spread_pips: number;
    quote_to_account_rate: number;
    contract_size_override: number | null;
    cursor_index: number;
    current_time?: number | null;
    dataset_start_time?: number | null;
    dataset_end_time?: number | null;
    candles_count: number;
    trades_count: number;
    created_at: string;
    updated_at: string;
}

export interface BacktestOrder {
    id: number;
    side: 'BUY' | 'SELL';
    order_type: 'MARKET' | 'LIMIT' | 'STOP';
    status: 'PENDING' | 'OPEN' | 'CLOSED' | 'CANCELLED';
    lot_size: number;
    initial_lot_size: number;
    entry_price: number;
    stop_loss: number | null;
    take_profit: number | null;
    exit_price: number | null;
    opened_at_time: number | null;
    closed_at_time: number | null;
    commission_paid: number;
    realized_pnl: number;
    close_reason: string;
    risk_amount: number;
    realized_r: number | null;
    notes: string;
    created_at: string;
}

export interface BacktestTrade {
    id: number;
    order: number | null;
    symbol: string;
    side: 'BUY' | 'SELL';
    lot_size: number;
    entry_price: number;
    exit_price: number;
    stop_loss: number | null;
    take_profit: number | null;
    opened_at_time: number;
    closed_at_time: number;
    pips: number;
    commission: number;
    profit_loss: number;
    realized_r: number | null;
    close_reason: string;
    outcome: 'WIN' | 'LOSS' | 'BE';
    created_at: string;
}

export interface BacktestAnalytics {
    starting_balance: number;
    current_balance: number;
    floating_pnl: number;
    equity: number;
    net_pnl: number;
    return_pct: number;
    total_trades: number;
    wins: number;
    losses: number;
    be: number;
    win_rate: number;
    profit_factor: number;
    avg_r: number;
    max_drawdown: number;
    max_drawdown_pct: number;
    equity_curve: Array<{ index: number; time: number; equity: number }>;
}

export interface BacktestState {
    session: BacktestSession;
    display_timeframe: string;
    chart_source?: string;
    available_timeframes?: string[];
    htf_timeframe?: string | null;
    htf_source?: string;
    htf_has_more_left?: boolean;
    cursor_index: number;
    current_time?: number | null;
    total_candles: number;
    can_advance: boolean;
    can_rewind: boolean;
    current_candle: BacktestCandlePoint | null;
    candles: BacktestCandlePoint[];
    htf_candles?: BacktestCandlePoint[];
    added_candles?: number;
    has_more_left?: boolean;
    loaded_timeframe?: string;
    open_orders: BacktestOrder[];
    pending_orders: BacktestOrder[];
    trades: BacktestTrade[];
    analytics: BacktestAnalytics;
    order?: BacktestOrder;
}

export interface BacktestArchiveLoadMoreResponse {
    loaded_timeframe: string;
    prepended_candles: BacktestCandlePoint[];
    added_candles: number;
    has_more_left: boolean;
}

export type BacktestLoadMoreResponse = BacktestState | BacktestArchiveLoadMoreResponse;
