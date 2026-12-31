import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios';
import { clearAccessToken, getAccessToken, setAccessToken } from '../lib/tokenStore';
import {
    AccountsSummarySchema,
    AuthSessionSchema,
    CalendarSummarySchema,
    DashboardBootstrapSchema,
    EquityCurveSchema,
    OverviewSchema,
    RefreshSessionSchema,
    RiskStatusSchema,
    StatisticsSchema,
    TradeListResponseSchema,
    TradeRecordSchema,
    TradingAccountSchema,
    UserProfileSchema,
    type AlertNotificationData,
    type AccountsSummaryData,
    type BrokerSyncKeyData,
    type CalendarSummaryData,
    type CsvImportResultData,
    type DailyJournalEntryData,
    type DashboardBootstrapData,
    type EconomicEventData,
    type EquityCurveData,
    type ExecutionInsightsData,
    type ImportBatchData,
    type MistakeTagData,
    type OhlcCandle,
    type OverviewStats,
    type PublicSharePayload,
    type RiskStatusData,
    type ShareLinkData,
    type StatisticsData,
    type StrategyPlaybookData,
    type TradeListResponse,
    type TradeRecord,
    type UserProfileData,
    type WhatIfResultData,
} from '../schemas/api';
import { z } from 'zod';
import type {
    BacktestArchiveItem,
    BacktestDataset,
    BacktestLoadMoreResponse,
    BacktestSession,
    BacktestState,
    BacktestSymbolCategory,
    BacktestSymbolResult,
} from '../schemas/backtest';

export function resolveApiBaseUrl(): string {
    const raw = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1/';
    return `${raw.replace(/\/+$/, '')}/`;
}

const api = axios.create({
    baseURL: resolveApiBaseUrl(),
    timeout: 45000,
    withCredentials: true,
});

interface RetryableConfig extends InternalAxiosRequestConfig {
    _retry?: boolean;
}

let inFlightRefresh: Promise<string | null> | null = null;

export async function refreshAccessTokenSingleFlight(): Promise<{ access: string; username: string } | null> {
    if (!inFlightRefresh) {
        inFlightRefresh = api
            .post('auth/refresh/', {})
            .then((resp) => {
                const parsed = RefreshSessionSchema.parse(resp.data);
                setAccessToken(parsed.access);
                return JSON.stringify(parsed);
            })
            .catch(() => {
                clearAccessToken();
                return null;
            })
            .finally(() => {
                inFlightRefresh = null;
            });
    }
    const raw = await inFlightRefresh;
    if (!raw) return null;
    return JSON.parse(raw) as { access: string; username: string };
}

const AUTH_NO_REFRESH_PATHS = ['auth/login/', 'auth/register/', 'auth/refresh/', 'auth/logout/'];

api.interceptors.request.use(
    (config) => {
        const token = getAccessToken();
        if (token) {
            config.headers.Authorization = `Bearer ${token}`;
        }
        return config;
    },
    (error) => Promise.reject(error),
);

api.interceptors.response.use(
    (response) => response,
    async (error: AxiosError<{ detail?: string; error?: string }>) => {
        const status = error.response?.status;
        const originalRequest = error.config as RetryableConfig | undefined;
        const url = originalRequest?.url || '';
        const isAuthEndpoint = AUTH_NO_REFRESH_PATHS.some((path) => url.includes(path));

        if (status === 401 && originalRequest && !originalRequest._retry && !isAuthEndpoint) {
            originalRequest._retry = true;
            const refreshed = await refreshAccessTokenSingleFlight();
            if (refreshed?.access) {
                originalRequest.headers.Authorization = `Bearer ${refreshed.access}`;
                return api(originalRequest);
            }
            clearAccessToken();
            window.dispatchEvent(new CustomEvent('auth:expired'));
        }

        if (status === 403) {
            const detail =
                error.response?.data?.detail ||
                error.response?.data?.error ||
                'Permission denied for this action.';
            window.dispatchEvent(new CustomEvent('api:forbidden', { detail: { message: detail } }));
        }

        return Promise.reject(error);
    },
);

export const authService = {
    login: async (username: string, password: string) => {
        const response = await api.post('auth/login/', { username, password });
        const parsed = AuthSessionSchema.parse(response.data);
        setAccessToken(parsed.access);
        return parsed;
    },
    refresh: async () => {
        return refreshAccessTokenSingleFlight();
    },
    logout: async () => {
        try {
            await api.post('auth/logout/', {});
        } finally {
            clearAccessToken();
        }
    },
    register: async (userData: { username: string; email: string; password: string }) => {
        const response = await api.post('auth/register/', userData);
        const parsed = AuthSessionSchema.parse(response.data);
        setAccessToken(parsed.access);
        return parsed;
    },
    verifyEmail: async (token: string) => {
        const response = await api.post(`auth/verify-email/${encodeURIComponent(token)}/`, {});
        return response.data as { message: string };
    },
    resendVerification: async () => {
        const response = await api.post('auth/resend-verification/', {});
        return response.data as { message: string };
    },
    forgotPassword: async (email: string) => {
        const response = await api.post('auth/forgot-password/', { email });
        return response.data as { message: string };
    },
    verifyResetCode: async (payload: { token?: string; email?: string; code?: string }) => {
        const response = await api.post('auth/verify-reset-code/', payload);
        return response.data as { valid: boolean; username: string; email: string };
    },
    resetPassword: async (payload: { new_password: string; token?: string; email?: string; code?: string }) => {
        const response = await api.post('auth/reset-password/', payload);
        return response.data as { message: string };
    },
    changePassword: async (payload: { current_password: string; new_password: string }) => {
        const response = await api.post('auth/change-password/', payload);
        const parsed = AuthSessionSchema.parse(response.data);
        setAccessToken(parsed.access);
        return parsed;
    },
};

export const tradeService = {
    getOverview: async (params?: Record<string, unknown>): Promise<OverviewStats> => {
        const response = await api.get('overview/', { params });
        return OverviewSchema.parse(response.data);
    },
    getStatistics: async (params?: Record<string, unknown>): Promise<StatisticsData> => {
        const response = await api.get('statistics/', { params });
        return StatisticsSchema.parse(response.data);
    },
    getAccountsSummary: async (): Promise<AccountsSummaryData> => {
        const response = await api.get('accounts-summary/');
        return AccountsSummarySchema.parse(response.data);
    },
    getTrades: async (params?: Record<string, unknown>): Promise<TradeListResponse> => {
        const response = await api.get('trades/', { params });
        return TradeListResponseSchema.parse(response.data);
    },
    createTrade: async (tradeData: FormData | Record<string, unknown>): Promise<TradeRecord> => {
        const response = await api.post('trades/', tradeData);
        return TradeRecordSchema.parse(response.data);
    },
    updateTrade: async (id: number, tradeData: FormData | Record<string, unknown>): Promise<TradeRecord> => {
        const response = await api.patch(`trades/${id}/`, tradeData);
        return TradeRecordSchema.parse(response.data);
    },
    deleteTrade: async (id: number) => {
        const response = await api.delete(`trades/${id}/`);
        return response.data;
    },
    bulkDeleteTrades: async (ids: number[]) => {
        const response = await api.post('trades/bulk-delete/', { ids });
        return response.data as { deleted_count: number; message: string };
    },
    addExecution: async (tradeId: number, payload: Record<string, unknown>): Promise<TradeRecord> => {
        const response = await api.post(`trades/${tradeId}/executions/`, payload);
        return TradeRecordSchema.parse(response.data);
    },
    deleteExecution: async (tradeId: number, execId: number): Promise<TradeRecord> => {
        const response = await api.delete(`trades/${tradeId}/executions/${execId}/`);
        return TradeRecordSchema.parse(response.data);
    },
    uploadTradeImage: async (tradeId: number, formData: FormData) => {
        const response = await api.post(`trades/${tradeId}/images/`, formData);
        return response.data;
    },
    deleteTradeImage: async (tradeId: number, imageId: number) => {
        await api.delete(`trades/${tradeId}/images/${imageId}/`);
    },
    addComment: async (tradeId: number, body: string, authorLabel?: string) => {
        const response = await api.post(`trades/${tradeId}/comments/`, { body, author_label: authorLabel || '' });
        return response.data;
    },
    deleteComment: async (tradeId: number, commentId: number) => {
        await api.delete(`trades/${tradeId}/comments/${commentId}/`);
    },
    attachOhlc: async (tradeId: number, candles: OhlcCandle[]) => {
        const response = await api.post(`trades/${tradeId}/ohlc/`, { candles });
        return response.data as { candles_count: number };
    },
};

export const analyticsService = {
    getDashboardBootstrap: async (params?: Record<string, unknown>): Promise<DashboardBootstrapData> => {
        const response = await api.get('dashboard/bootstrap/', { params });
        return DashboardBootstrapSchema.parse(response.data);
    },
    getOverview: async (params?: Record<string, unknown>): Promise<OverviewStats> => {
        const response = await api.get('overview/', { params });
        return OverviewSchema.parse(response.data);
    },
    getStatistics: async (params?: Record<string, unknown>): Promise<StatisticsData> => {
        const response = await api.get('statistics/', { params });
        return StatisticsSchema.parse(response.data);
    },
    getEquityCurve: async (params?: Record<string, unknown>): Promise<EquityCurveData> => {
        const response = await api.get('analytics/equity-curve/', { params });
        return EquityCurveSchema.parse(response.data);
    },
    getCalendarSummary: async (params?: Record<string, unknown>): Promise<CalendarSummaryData> => {
        const response = await api.get('analytics/calendar/', { params });
        return CalendarSummarySchema.parse(response.data);
    },
    getRiskStatus: async (params?: Record<string, unknown>): Promise<RiskStatusData> => {
        const response = await api.get('analytics/risk-status/', { params });
        return RiskStatusSchema.parse(response.data);
    },
    getExecutionInsights: async (params?: Record<string, unknown>): Promise<ExecutionInsightsData> => {
        const response = await api.get('analytics/execution-insights/', { params });
        return response.data as ExecutionInsightsData;
    },
    simulateWhatIf: async (payload: Record<string, unknown>): Promise<WhatIfResultData> => {
        const response = await api.post('analytics/what-if/', payload);
        return response.data as WhatIfResultData;
    },
};

export const insightsService = {
    getExecutionInsights: analyticsService.getExecutionInsights,
    simulateWhatIf: analyticsService.simulateWhatIf,
};

export const mistakeService = {
    getMistakes: async (): Promise<MistakeTagData[]> => {
        const response = await api.get('mistakes/');
        return response.data as MistakeTagData[];
    },
    createMistake: async (payload: { name: string; category?: string; severity?: string; description?: string }): Promise<MistakeTagData> => {
        const response = await api.post('mistakes/', payload);
        return response.data as MistakeTagData;
    },
    deleteMistake: async (id: number) => {
        await api.delete(`mistakes/${id}/`);
    },
};

export const journalService = {
    getEntries: async (params?: { entry_date?: string }): Promise<DailyJournalEntryData[]> => {
        const response = await api.get('journal/', { params });
        return response.data as DailyJournalEntryData[];
    },
    upsertEntry: async (payload: Record<string, unknown>): Promise<DailyJournalEntryData> => {
        const response = await api.post('journal/upsert/', payload);
        return response.data as DailyJournalEntryData;
    },
    deleteEntry: async (id: number) => {
        await api.delete(`journal/${id}/`);
    },
};

export const importService = {
    importCsv: async (payload: FormData | Record<string, unknown>): Promise<CsvImportResultData> => {
        const response = await api.post('trades-import/', payload);
        return response.data as CsvImportResultData;
    },
    getBatches: async (): Promise<ImportBatchData[]> => {
        const response = await api.get('imports/');
        return response.data as ImportBatchData[];
    },
    rollbackBatch: async (id: number) => {
        const response = await api.post(`imports/${id}/rollback/`, {});
        return response.data as { deleted_count: number; status: string };
    },
};

export const economicEventService = {
    getEvents: async (params?: { currency?: string; impact?: string }): Promise<EconomicEventData[]> => {
        const response = await api.get('economic-events/', { params });
        return response.data as EconomicEventData[];
    },
    createEvent: async (payload: Record<string, unknown>): Promise<EconomicEventData> => {
        const response = await api.post('economic-events/', payload);
        return response.data as EconomicEventData;
    },
    deleteEvent: async (id: number) => {
        await api.delete(`economic-events/${id}/`);
    },
    importCsv: async (payload: FormData | { content: string }) => {
        const response = await api.post('economic-events/import-csv/', payload);
        return response.data as { created_count: number };
    },
};

export const notificationService = {
    getNotifications: async (): Promise<AlertNotificationData[]> => {
        const response = await api.get('notifications/');
        return response.data as AlertNotificationData[];
    },
    markRead: async (id: number): Promise<AlertNotificationData> => {
        const response = await api.post(`notifications/${id}/mark-read/`, {});
        return response.data as AlertNotificationData;
    },
    markAllRead: async () => {
        const response = await api.post('notifications/mark-all-read/', {});
        return response.data as { updated_count: number };
    },
    deleteNotification: async (id: number) => {
        await api.delete(`notifications/${id}/`);
    },
};

export const shareService = {
    getLinks: async (): Promise<ShareLinkData[]> => {
        const response = await api.get('share-links/');
        return response.data as ShareLinkData[];
    },
    createLink: async (payload: Record<string, unknown>): Promise<ShareLinkData> => {
        const response = await api.post('share-links/', payload);
        return response.data as ShareLinkData;
    },
    updateLink: async (id: number, payload: Record<string, unknown>): Promise<ShareLinkData> => {
        const response = await api.patch(`share-links/${id}/`, payload);
        return response.data as ShareLinkData;
    },
    deleteLink: async (id: number) => {
        await api.delete(`share-links/${id}/`);
    },
    getPublicShare: async (token: string): Promise<PublicSharePayload> => {
        const response = await api.get(`public/share/${encodeURIComponent(token)}/`);
        return response.data as PublicSharePayload;
    },
};

export const syncKeyService = {
    getKeys: async (): Promise<BrokerSyncKeyData[]> => {
        const response = await api.get('sync-keys/');
        return response.data as BrokerSyncKeyData[];
    },
    createKey: async (payload: { account: number; label: string }): Promise<BrokerSyncKeyData> => {
        const response = await api.post('sync-keys/', payload);
        return response.data as BrokerSyncKeyData;
    },
    deleteKey: async (id: number) => {
        await api.delete(`sync-keys/${id}/`);
    },
};

export const onboardingService = {
    seedSample: async () => {
        const response = await api.post('onboarding/sample/', {});
        return response.data as { created_trades: number; message: string };
    },
    clearSample: async () => {
        const response = await api.delete('onboarding/sample/');
        return response.data as { deleted_trades: number; message: string };
    },
    getBillingStatus: async () => {
        const response = await api.get('billing/status/');
        return response.data as {
            billing_enabled: boolean;
            has_sample_trades: boolean;
            subscription: { plan: string; status: string; updated_at: string };
        };
    },
};

export const accountService = {
    getAccounts: async () => {
        const response = await api.get('accounts/');
        return z.array(TradingAccountSchema).parse(response.data);
    },
    createAccount: async (data: Record<string, unknown>) => {
        const response = await api.post('accounts/', data);
        return TradingAccountSchema.parse(response.data);
    },
    updateAccount: async (id: number, data: Record<string, unknown>) => {
        const response = await api.patch(`accounts/${id}/`, data);
        return TradingAccountSchema.parse(response.data);
    },
    deleteAccount: async (id: number) => {
        const response = await api.delete(`accounts/${id}/`);
        return response.data;
    },
};

export const strategyService = {
    getStrategies: async (): Promise<StrategyPlaybookData[] | { results: StrategyPlaybookData[] }> => {
        const response = await api.get('strategies/');
        return response.data;
    },
    createStrategy: async (strategyData: { name: string; description?: string; category?: string; market_conditions?: string; rules?: string[] }) => {
        const response = await api.post('strategies/', strategyData);
        return response.data as StrategyPlaybookData;
    },
    updateStrategy: async (id: number, strategyData: Record<string, unknown>) => {
        const response = await api.patch(`strategies/${id}/`, strategyData);
        return response.data as StrategyPlaybookData;
    },
    deleteStrategy: async (id: number) => {
        await api.delete(`strategies/${id}/`);
    },
};

export const userService = {
    getProfile: async (): Promise<UserProfileData> => {
        const response = await api.get('user/');
        return UserProfileSchema.parse(response.data);
    },
    updateProfile: async (data: Record<string, unknown>): Promise<UserProfileData> => {
        const response = await api.patch('user/', data);
        return UserProfileSchema.parse(response.data);
    },
    exportData: async () => {
        const response = await api.get('user/export/');
        return response.data;
    },
};

export const backtestService = {
    searchSymbols: async (
        q: string,
        category?: string,
    ): Promise<{
        results: BacktestSymbolResult[];
        total_count?: number;
        categories?: BacktestSymbolCategory[];
        twelve_data_configured: boolean;
    }> => {
        const params: Record<string, string> = { q };
        if (category && category !== 'all') params.category = category;
        const response = await api.get('backtest/symbols/', { params });
        return response.data;
    },
    getArchives: async (): Promise<{ archives: BacktestArchiveItem[]; timeframes: string[] }> => {
        const response = await api.get('backtest/archive/');
        return response.data;
    },
    syncArchive: async (payload: {
        symbol: string;
        start_date: string;
        end_date?: string;
        source?: 'AUTO' | 'EXNESS' | 'BINANCE_VISION' | 'DUKASCOPY';
    }): Promise<{ archive: BacktestArchiveItem }> => {
        const response = await api.post('backtest/archive/sync/', payload, { timeout: 180000 });
        return response.data;
    },
    getDatasets: async (): Promise<BacktestDataset[]> => {
        const response = await api.get('backtest/datasets/');
        return response.data;
    },
    deleteDataset: async (id: number): Promise<void> => {
        await api.delete(`backtest/datasets/${id}/`);
    },
    fetchDataset: async (payload: {
        symbol: string;
        timeframe: string;
        provider?: string;
        outputsize?: number;
        start_date?: string;
        end_date?: string;
    }): Promise<{ dataset: BacktestDataset; from_cache: boolean }> => {
        const response = await api.post('backtest/datasets/fetch/', payload);
        return response.data;
    },
    uploadCsvDataset: async (formData: FormData): Promise<BacktestDataset> => {
        const response = await api.post('backtest/datasets/upload-csv/', formData, {
            headers: { 'Content-Type': 'multipart/form-data' },
        });
        return response.data;
    },
    getSessions: async (): Promise<BacktestSession[]> => {
        const response = await api.get('backtest/sessions/');
        return response.data;
    },
    createSession: async (payload: Record<string, unknown>): Promise<BacktestState> => {
        const response = await api.post('backtest/sessions/', payload, { timeout: 180000 });
        return response.data;
    },
    deleteSession: async (id: number): Promise<void> => {
        await api.delete(`backtest/sessions/${id}/`);
    },
    getState: async (id: number, displayTf?: string, htfTf?: string, fetchMtf?: boolean): Promise<BacktestState> => {
        const params: Record<string, string> = {};
        if (displayTf) params.display_tf = displayTf;
        if (htfTf) params.htf_tf = htfTf;
        if (fetchMtf) params.fetch_mtf = '1';
        const response = await api.get(`backtest/sessions/${id}/state/`, {
            params: Object.keys(params).length ? params : undefined,
        });
        return response.data;
    },
    loadMore: async (
        id: number,
        payload: { count?: number; display_tf?: string; htf_tf?: string; target_tf?: string; before_time?: number },
    ): Promise<BacktestLoadMoreResponse> => {
        const response = await api.post(`backtest/sessions/${id}/load-more/`, payload);
        return response.data;
    },
    jump: async (
        id: number,
        payload: { target_date?: string; target_time?: number; display_tf?: string; htf_tf?: string },
    ): Promise<BacktestState> => {
        const response = await api.post(`backtest/sessions/${id}/jump/`, payload);
        return response.data;
    },
    advance: async (id: number, payload: { steps?: number; target_index?: number; display_tf?: string; htf_tf?: string }): Promise<BacktestState> => {
        const response = await api.post(`backtest/sessions/${id}/advance/`, payload);
        return response.data;
    },
    rewind: async (id: number, payload: { steps?: number; target_index?: number; display_tf?: string; htf_tf?: string }): Promise<BacktestState> => {
        const response = await api.post(`backtest/sessions/${id}/rewind/`, payload);
        return response.data;
    },
    placeOrder: async (id: number, payload: Record<string, unknown>): Promise<BacktestState> => {
        const response = await api.post(`backtest/sessions/${id}/orders/`, payload);
        return response.data;
    },
    modifyOrder: async (id: number, orderId: number, payload: Record<string, unknown>): Promise<BacktestState> => {
        const response = await api.patch(`backtest/sessions/${id}/orders/${orderId}/`, payload);
        return response.data;
    },
    cancelOrder: async (id: number, orderId: number, displayTf?: string, htfTf?: string): Promise<BacktestState> => {
        const params: Record<string, string> = {};
        if (displayTf) params.display_tf = displayTf;
        if (htfTf) params.htf_tf = htfTf;
        const response = await api.delete(`backtest/sessions/${id}/orders/${orderId}/`, {
            params: Object.keys(params).length ? params : undefined,
        });
        return response.data;
    },
    closeOrder: async (id: number, orderId: number, payload: { close_lots?: number; display_tf?: string; htf_tf?: string }): Promise<BacktestState> => {
        const response = await api.post(`backtest/sessions/${id}/orders/${orderId}/close/`, payload);
        return response.data;
    },
};

export default api;
