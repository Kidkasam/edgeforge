import { z } from 'zod';
import type { components } from '../types/openapi';

export type ApiTrade = components['schemas']['Trade'];
export type ApiTradingAccount = components['schemas']['TradingAccount'];
export type ApiStrategy = components['schemas']['Strategy'];

const numberOrNumericString = z.union([z.number(), z.string()]).transform((val) => {
    const parsed = typeof val === 'number' ? val : Number(val);
    if (!Number.isFinite(parsed)) {
        throw new Error(`Expected finite numeric value, got "${String(val)}"`);
    }
    return parsed;
});

export const StreakSchema = z.object({
    type: z.string(),
    count: z.number().int().nonnegative(),
});

export const OverviewSchema = z.object({
    total_pnl: z.number(),
    total_pips: z.number(),
    win_rate: z.number(),
    win_loss_record: z.string(),
    wins: z.number().int().nonnegative(),
    losses: z.number().int().nonnegative(),
    be: z.number().int().nonnegative(),
    avg_win: z.number(),
    avg_loss: z.number(),
    avg_rr: z.number(),
    profit_factor: z.number(),
    total_trades: z.number().int().nonnegative(),
    best_trade: z.number(),
    worst_trade: z.number(),
    avg_hold_minutes: z.number().optional().default(0),
    streak: StreakSchema,
});
export type OverviewStats = z.infer<typeof OverviewSchema>;

export const SessionBreakdownItemSchema = z.object({
    session: z.string(),
    trades: z.number().int().nonnegative(),
    total_pnl: z.number(),
    win_rate: z.number(),
});

export const MonthlyPnlItemSchema = z.object({
    month: z.string(),
    total_pnl: z.number(),
});

export const PairLeaderboardItemSchema = z.object({
    pair: z.string(),
    pnl: z.number(),
    trades: z.number().int().nonnegative(),
    wins: z.number().int().nonnegative(),
    losses: z.number().int().nonnegative(),
});

export const StatisticsSchema = z.object({
    session_breakdown: z.array(SessionBreakdownItemSchema),
    monthly_pnl: z.array(MonthlyPnlItemSchema),
    pair_leaderboard: z.array(PairLeaderboardItemSchema),
});
export type StatisticsData = z.infer<typeof StatisticsSchema>;

export const EquityMonthlyPointSchema = z.object({
    month: z.string(),
    label: z.string(),
    pnl: z.number(),
    equity: z.number(),
});

export const EquityPerTradePointSchema = z.object({
    index: z.number().int().positive(),
    label: z.string(),
    date: z.string(),
    pair: z.string(),
    buy_sell: z.string(),
    session: z.string(),
    outcome: z.string(),
    pnl: z.number(),
    equity: z.number(),
});

export const EquityCurveSchema = z.object({
    timeframe: z.string(),
    monthly: z.array(EquityMonthlyPointSchema),
    per_trade: z.array(EquityPerTradePointSchema),
});
export type EquityCurveData = z.infer<typeof EquityCurveSchema>;

export const RiskStatusSchema = z.object({
    account_name: z.string(),
    account_type: z.string(),
    currency: z.string(),
    drawdown_mode: z.string(),
    timezone: z.string(),
    rollover_hour: z.number().int(),
    reference_date: z.string(),
    starting_balance: z.number(),
    daily_loss_limit: z.number(),
    max_drawdown_limit: z.number(),
    profit_target: z.number(),
    today_pnl: z.number(),
    today_trades_count: z.number().int().nonnegative(),
    daily_loss_used: z.number(),
    daily_loss_remaining: z.number(),
    daily_loss_percent: z.number(),
    max_drawdown: z.number(),
    max_drawdown_remaining: z.number(),
    max_drawdown_percent: z.number(),
    peak_equity: z.number(),
    current_equity: z.number(),
    profit_target_progress: z.number(),
    profit_target_remaining: z.number(),
    is_daily_limit_breached: z.boolean(),
    is_max_drawdown_breached: z.boolean(),
    is_warning: z.boolean(),
    compliance_status: z.enum(['COMPLIANT', 'CAUTION', 'BREACHED']),
    consistency_target_pct: z.number().optional(),
    best_day_pnl: z.number().optional(),
    best_day_pct_of_profit: z.number().optional(),
    is_consistency_breached: z.boolean().optional(),
    min_trading_days: z.number().int().optional(),
    trading_days_count: z.number().int().optional(),
    min_trading_days_met: z.boolean().optional(),
    max_lot_size: z.number().nullable().optional(),
    max_lot_used: z.number().optional(),
    is_lot_limit_breached: z.boolean().optional(),
});
export type RiskStatusData = z.infer<typeof RiskStatusSchema>;

export const TradeExecutionSchema = z.object({
    id: z.number().int(),
    trade: z.number().int().optional(),
    leg_type: z.enum(['ENTRY', 'EXIT']),
    price: numberOrNumericString,
    lot_size: numberOrNumericString,
    commission: numberOrNumericString.optional(),
    executed_at: z.string(),
    note: z.string().optional(),
});
export type TradeExecutionData = z.infer<typeof TradeExecutionSchema>;

export const TradeImageSchema = z.object({
    id: z.number().int(),
    trade: z.number().int().optional(),
    category: z.enum(['HTF_BIAS', 'ENTRY', 'EXIT', 'REVIEW']),
    image: z.string(),
    caption: z.string().optional(),
    created_at: z.string(),
});
export type TradeImageData = z.infer<typeof TradeImageSchema>;

export const TradeCommentSchema = z.object({
    id: z.number().int(),
    trade: z.number().int().optional(),
    author: z.number().int().nullable().optional(),
    author_label: z.string().optional(),
    body: z.string(),
    created_at: z.string(),
});
export type TradeCommentData = z.infer<typeof TradeCommentSchema>;

export const OhlcCandleSchema = z.object({
    time: z.union([z.number(), z.string()]),
    open: z.number(),
    high: z.number(),
    low: z.number(),
    close: z.number(),
});
export type OhlcCandle = z.infer<typeof OhlcCandleSchema>;

export const TradeRecordSchema = z.object({
    id: z.number().int(),
    user: z.number().int().optional(),
    account_id: z.number().int().nullable().optional(),
    account_type: z.string().optional(),
    account_name: z.string().optional(),
    market_pair: z.string(),
    buy_sell: z.enum(['BUY', 'SELL']),
    entry_price: numberOrNumericString,
    exit_price: numberOrNumericString,
    stop_loss: numberOrNumericString,
    take_profit: numberOrNumericString,
    lot_size: numberOrNumericString,
    contract_size: numberOrNumericString.nullable().optional(),
    quote_to_account_rate: numberOrNumericString.nullable().optional(),
    manual_pnl_override: numberOrNumericString.nullable().optional(),
    allow_trailed_sl: z.boolean().optional(),
    trading_session: z.string().optional(),
    trade_date: z.string(),
    executed_at: z.string().optional(),
    closed_at: z.string().nullable().optional(),
    mae_price: numberOrNumericString.nullable().optional(),
    mfe_price: numberOrNumericString.nullable().optional(),
    mae_pips: numberOrNumericString.nullable().optional(),
    mfe_pips: numberOrNumericString.nullable().optional(),
    realized_r: numberOrNumericString.nullable().optional(),
    hold_duration_minutes: z.number().int().nullable().optional(),
    reflection: z.string().optional(),
    strategies: z.array(z.number().int()).optional(),
    mistakes: z.array(z.number().int()).optional(),
    rule_checks: z.record(z.string(), z.boolean()).optional(),
    adherence_score: numberOrNumericString.nullable().optional(),
    ohlc_data: z.array(OhlcCandleSchema).optional(),
    import_batch: z.number().int().nullable().optional(),
    external_ticket: z.string().optional(),
    is_sample: z.boolean().optional(),
    commission: numberOrNumericString.optional(),
    swap_fees: numberOrNumericString.optional(),
    pips: numberOrNumericString,
    profit_loss: numberOrNumericString,
    risk_reward: numberOrNumericString,
    risk_amount: numberOrNumericString,
    is_winner: z.boolean(),
    outcome: z.string(),
    screenshot: z.string().nullable().optional(),
    executions: z.array(TradeExecutionSchema).optional(),
    images: z.array(TradeImageSchema).optional(),
    comments: z.array(TradeCommentSchema).optional(),
    created_at: z.string().optional(),
    updated_at: z.string().optional(),
});
export type TradeRecord = z.infer<typeof TradeRecordSchema>;

export const TradeListResponseSchema = z.object({
    count: z.number().int().nonnegative(),
    showing_text: z.string().optional(),
    next: z.string().nullable().optional(),
    previous: z.string().nullable().optional(),
    results: z.array(TradeRecordSchema),
});
export type TradeListResponse = z.infer<typeof TradeListResponseSchema>;

export const SubAccountSummarySchema = z.object({
    id: z.number().int().nullable(),
    name: z.string(),
    account_type: z.string(),
    daily_loss_limit: z.number(),
    max_drawdown_limit: z.number(),
    profit_target: z.number(),
    starting_balance: z.number(),
    drawdown_mode: z.string(),
    trades_count: z.number().int(),
    wins: z.number().int(),
    losses: z.number().int(),
    be: z.number().int(),
    total_pnl: z.number(),
    total_pips: z.number(),
    win_rate: z.number(),
    profit_factor: z.number(),
    avg_win: z.number(),
    avg_loss: z.number(),
    avg_rr: z.number(),
    best_trade: z.number(),
    worst_trade: z.number(),
});

export const AccountBucketSchema = z.object({
    account_type: z.string(),
    label: z.string(),
    trades_count: z.number().int(),
    wins: z.number().int(),
    losses: z.number().int(),
    be: z.number().int(),
    total_pnl: z.number(),
    total_pips: z.number(),
    win_rate: z.number(),
    profit_factor: z.number(),
    avg_win: z.number(),
    avg_loss: z.number(),
    avg_rr: z.number(),
    best_trade: z.number(),
    worst_trade: z.number(),
    account_names: z.array(z.string()).optional(),
    sub_accounts: z.array(SubAccountSummarySchema).optional(),
});

export const AccountsSummarySchema = z.object({
    individual: z.array(AccountBucketSchema),
    combined: AccountBucketSchema,
    summary: z.array(AccountBucketSchema).optional(),
});
export type AccountsSummaryData = z.infer<typeof AccountsSummarySchema>;

export const DashboardBootstrapSchema = z.object({
    overview: OverviewSchema,
    statistics: StatisticsSchema,
    equity_curve: EquityCurveSchema,
    accounts_summary: AccountsSummarySchema,
    risk_status: RiskStatusSchema,
    recent_trades: z.array(TradeRecordSchema),
});
export type DashboardBootstrapData = z.infer<typeof DashboardBootstrapSchema>;

export const CalendarDaySchema = z.object({
    pnl: z.number(),
    pips: z.number(),
    wins: z.number().int(),
    losses: z.number().int(),
    be: z.number().int(),
    trades_count: z.number().int(),
});

export const CalendarSummarySchema = z.object({
    year: z.number().int(),
    month: z.number().int(),
    grid_start: z.string(),
    grid_end: z.string(),
    days: z.record(z.string(), CalendarDaySchema),
    trades: z.array(TradeRecordSchema),
});
export type CalendarSummaryData = z.infer<typeof CalendarSummarySchema>;

export const AuthSessionSchema = z.object({
    message: z.string().optional(),
    access: z.string().min(1),
    username: z.string(),
});

export const RefreshSessionSchema = z.object({
    access: z.string().min(1),
    username: z.string(),
});

export const TradingAccountSchema = z.object({
    id: z.number().int(),
    name: z.string(),
    account_type: z.enum(['PROP_FIRM', 'DEMO', 'CHALLENGE', 'LIVE']),
    firm_or_broker: z.string().optional(),
    currency: z.string(),
    starting_balance: numberOrNumericString,
    daily_loss_limit: numberOrNumericString,
    max_drawdown_limit: numberOrNumericString,
    drawdown_mode: z.enum(['TRAILING', 'STATIC']),
    profit_target: numberOrNumericString,
    rollover_hour: z.number().int().min(0).max(23).optional(),
    consistency_target_pct: numberOrNumericString.optional(),
    min_trading_days: z.number().int().min(0).optional(),
    max_lot_size: numberOrNumericString.nullable().optional(),
    is_active: z.boolean(),
    created_at: z.string(),
    updated_at: z.string(),
});

export const UserProfileSchema = z.object({
    id: z.number().int(),
    username: z.string(),
    email: z.string(),
    date_joined: z.string(),
    last_login: z.string().nullable().optional(),
    email_verified: z.boolean(),
    display_name: z.string(),
    timezone: z.string(),
    preferred_currency: z.enum(['USD', 'EUR', 'GBP', 'JPY']),
    default_session: z.enum(['ASIA', 'LONDON', 'NY']),
    default_risk_pct: numberOrNumericString,
    bio: z.string(),
    alert_webhook_url: z.string().optional(),
    updated_at: z.string(),
    stats: z.object({
        total_trades: z.number().int(),
        total_accounts: z.number().int(),
        total_strategies: z.number().int(),
        lifetime_pnl: z.number(),
        win_rate: z.number(),
    }),
});
export type UserProfileData = z.infer<typeof UserProfileSchema>;

const KNOWN_FIAT = ['USD', 'EUR', 'GBP', 'JPY', 'AUD', 'NZD', 'CAD', 'CHF'];
const INDEX_OR_CRYPTO = ['US30', 'NAS100', 'GER30', 'GER40', 'SPX', 'UK100', 'NDX', 'DAX', 'US100', 'US500', 'BTC', 'ETH', 'SOL', 'XRP', 'XAU', 'GOLD', 'XAG', 'SILVER'];

export function pairRequiresQuoteConversion(marketPair: string, accountCurrency = 'USD'): boolean {
    const clean = (marketPair || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
    const acct = (accountCurrency || 'USD').toUpperCase().trim();
    if (!clean) return false;
    if (INDEX_OR_CRYPTO.some((kw) => clean.includes(kw))) return false;
    if (clean.length === 6 && KNOWN_FIAT.includes(clean.slice(0, 3)) && KNOWN_FIAT.includes(clean.slice(3))) {
        const base = clean.slice(0, 3);
        const quote = clean.slice(3);
        return quote !== acct && base !== acct;
    }
    return false;
}

export const TradeFormInputSchema = z
    .object({
        market_pair: z.string().trim().min(2, 'Market pair is required.'),
        buy_sell: z.enum(['BUY', 'SELL']),
        entry_price: z.coerce.number().positive('Entry price must be greater than zero.'),
        exit_price: z.coerce.number().positive('Exit price must be greater than zero.'),
        stop_loss: z.coerce.number().positive('Stop loss must be greater than zero.'),
        take_profit: z.coerce.number().positive('Take profit must be greater than zero.'),
        lot_size: z.coerce.number().min(0.01, 'Lot size must be at least 0.01.'),
        allow_trailed_sl: z.boolean().optional().default(false),
        contract_size: z.union([z.literal(''), z.null(), z.coerce.number().positive('Contract size must be positive.')]).optional(),
        quote_to_account_rate: z.union([z.literal(''), z.null(), z.coerce.number().positive('Conversion rate must be positive.')]).optional(),
        manual_pnl_override: z.union([z.literal(''), z.null(), z.coerce.number()]).optional(),
        trade_date: z.string().min(1, 'Execution date is required.'),
        account_type: z.string().optional(),
        account_name: z.string().optional(),
    })
    .superRefine((val, ctx) => {
        if (val.buy_sell === 'BUY') {
            if (!val.allow_trailed_sl && val.stop_loss >= val.entry_price) {
                ctx.addIssue({
                    code: z.ZodIssueCode.custom,
                    path: ['stop_loss'],
                    message: 'Stop loss must be below entry price for a BUY trade (or enable Trailed SL).',
                });
            }
            if (val.take_profit <= val.entry_price) {
                ctx.addIssue({
                    code: z.ZodIssueCode.custom,
                    path: ['take_profit'],
                    message: 'Take profit must be above entry price for a BUY trade.',
                });
            }
        } else {
            if (!val.allow_trailed_sl && val.stop_loss <= val.entry_price) {
                ctx.addIssue({
                    code: z.ZodIssueCode.custom,
                    path: ['stop_loss'],
                    message: 'Stop loss must be above entry price for a SELL trade (or enable Trailed SL).',
                });
            }
            if (val.take_profit >= val.entry_price) {
                ctx.addIssue({
                    code: z.ZodIssueCode.custom,
                    path: ['take_profit'],
                    message: 'Take profit must be below entry price for a SELL trade.',
                });
            }
        }

        const hasRate = val.quote_to_account_rate !== '' && val.quote_to_account_rate !== undefined && val.quote_to_account_rate !== null;
        const hasOverride = val.manual_pnl_override !== '' && val.manual_pnl_override !== undefined && val.manual_pnl_override !== null;
        if (pairRequiresQuoteConversion(val.market_pair) && !hasRate && !hasOverride) {
            ctx.addIssue({
                code: z.ZodIssueCode.custom,
                path: ['quote_to_account_rate'],
                message: `Cross pair ${val.market_pair} requires a Quote-to-USD rate or Verified Broker PnL override.`,
            });
        }
    });

export interface MistakeTagData {
    id: number;
    name: string;
    category: string;
    description: string;
    severity: 'LOW' | 'MEDIUM' | 'HIGH';
    created_at: string;
}

export interface StrategyPlaybookData {
    id: number;
    name: string;
    description: string;
    category: string;
    market_conditions?: string;
    rules?: string[];
    reference_image?: string | null;
    created_at?: string;
}

export interface ExecutionInsightsData {
    total_trades: number;
    expectancy: number;
    avg_realized_r: number;
    avg_mae_pips: number;
    avg_mfe_pips: number;
    avg_hold_minutes: number;
    avg_adherence_score: number;
    edge_score: {
        overall: number;
        axes: Array<{ metric: string; score: number }>;
    };
    mistake_cost: {
        total_cost: number;
        trades_with_mistakes: number;
        breakdown: Array<{
            id: number;
            name: string;
            category: string;
            severity: string;
            trades_count: number;
            net_pnl: number;
            loss_cost: number;
        }>;
    };
    hourly_breakdown: Array<{ hour: number; label: string; trades: number; win_rate: number; pnl: number }>;
    weekday_breakdown: Array<{ weekday: number; label: string; trades: number; win_rate: number; pnl: number }>;
    duration_breakdown: Array<{ bucket: string; trades: number; win_rate: number; pnl: number }>;
    mfe_mae_points: Array<{ id: number; pair: string; mae_pips: number; mfe_pips: number; pnl: number; realized_r: number; outcome: string }>;
    playbook_breakdown: Array<{
        id: number;
        name: string;
        category: string;
        trades: number;
        win_rate: number;
        total_pnl: number;
        avg_adherence: number;
        equity_curve: Array<{ date: string; equity: number }>;
    }>;
    news_violations: Array<{
        trade_id: number;
        pair: string;
        trade_time: string;
        event_title: string;
        event_currency: string;
        event_time: string;
        minutes_from_event: number;
    }>;
}

export interface WhatIfResultData {
    actual_pnl: number;
    simulated_pnl: number;
    delta_pnl: number;
    actual_win_rate: number;
    simulated_win_rate: number;
    actual_profit_factor: number;
    simulated_profit_factor: number;
    actual_max_drawdown: number;
    simulated_max_drawdown: number;
    trades_kept: number;
    trades_filtered: number;
    curve: Array<{ index: number; date: string; pair: string; actual_equity: number; simulated_equity: number }>;
}

export interface DailyJournalEntryData {
    id: number;
    entry_date: string;
    pre_market_bias: string;
    key_levels: string;
    macro_notes: string;
    end_of_day_review: string;
    mood: string;
    sleep_hours: number | null;
    discipline_score: number | null;
    created_at: string;
    updated_at: string;
}

export interface EconomicEventData {
    id: number;
    title: string;
    currency: string;
    impact: 'HIGH' | 'MEDIUM' | 'LOW';
    event_time: string;
    forecast: string;
    previous: string;
    actual: string;
    buffer_minutes: number;
    is_global: boolean;
}

export interface AlertNotificationData {
    id: number;
    severity: 'INFO' | 'CAUTION' | 'CRITICAL';
    title: string;
    message: string;
    is_read: boolean;
    created_at: string;
}

export interface ShareLinkData {
    id: number;
    account: number | null;
    title: string;
    token: string;
    hide_dollar_amounts: boolean;
    show_r_multiples: boolean;
    show_trade_notes: boolean;
    expires_at: string | null;
    is_active: boolean;
    created_at: string;
}

export interface PublicSharePayload {
    title: string;
    trader_alias: string;
    account_label: string;
    hide_dollar_amounts: boolean;
    show_r_multiples: boolean;
    total_trades: number;
    wins: number;
    losses: number;
    win_rate: number;
    profit_factor: number;
    total_r: number | null;
    total_pnl?: number;
    curve: Array<{ index: number; date: string; pair: string; cumulative_r: number; cumulative_pnl?: number }>;
    trades: Array<{
        id: number;
        date: string;
        pair: string;
        buy_sell: string;
        session: string;
        outcome: string;
        realized_r?: number;
        profit_loss?: number;
        reflection?: string;
    }>;
}

export interface BrokerSyncKeyData {
    id: number;
    account: number;
    account_name: string;
    label: string;
    key_prefix: string;
    is_active: boolean;
    last_used_at: string | null;
    created_at: string;
    raw_key?: string;
}

export interface ImportBatchData {
    id: number;
    account: number | null;
    source_format: string;
    filename: string;
    status: string;
    imported_count: number;
    duplicate_count: number;
    error_count: number;
    errors: Array<{ row: number; error: string }>;
    created_at: string;
}

export interface CsvImportResultData {
    batch_id: number | null;
    source_format: string;
    dry_run: boolean;
    total_rows: number;
    imported_count: number;
    duplicate_count: number;
    error_count: number;
    preview: Array<{
        row: number;
        external_ticket: string;
        market_pair: string;
        buy_sell: string;
        trade_date: string;
        entry_price: number;
        exit_price: number;
        lot_size: number;
        profit_loss: number;
        outcome: string;
    }>;
    errors: Array<{ row: number; error: string }>;
}
