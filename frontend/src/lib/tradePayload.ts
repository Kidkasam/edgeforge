const IGNORED_FIELDS = new Set([
    'id', 'user', 'pips', 'profit_loss', 'risk_reward',
    'risk_amount', 'is_winner', 'outcome', 'created_at', 'updated_at',
    'realized_r', 'mae_pips', 'mfe_pips', 'hold_duration_minutes', 'adherence_score',
    'executions', 'images', 'comments', 'import_batch', 'is_sample', 'ohlc_data',
]);

const NUMERIC_FIELDS = new Set([
    'entry_price', 'exit_price', 'stop_loss', 'take_profit',
    'lot_size', 'commission', 'swap_fees',
    'contract_size', 'quote_to_account_rate', 'manual_pnl_override',
    'mae_price', 'mfe_price',
]);

const NULLABLE_NUMERIC_FIELDS = new Set([
    'contract_size', 'quote_to_account_rate', 'manual_pnl_override',
    'mae_price', 'mfe_price',
]);

export interface TradeFormPayloadInput {
    [key: string]: unknown;
    screenshot?: File | string | null;
    strategies?: number[];
}

/**
 * Serialize modal form values into either multipart FormData (when uploading a screenshot)
 * or a strongly typed JSON payload for the Trade API.
 */
export function serializeTradePayload(tradeData: TradeFormPayloadInput): FormData | Record<string, unknown> {
    const hasNewScreenshot = tradeData.screenshot instanceof File;

    if (hasNewScreenshot) {
        const formData = new FormData();
        for (const [key, value] of Object.entries(tradeData)) {
            if (IGNORED_FIELDS.has(key)) continue;

            if (key === 'strategies' || key === 'mistakes') {
                if (Array.isArray(value)) {
                    value.forEach((val) => formData.append(key, String(val)));
                }
            } else if (key === 'rule_checks') {
                formData.append(key, JSON.stringify(value || {}));
            } else if (key === 'screenshot') {
                if (value instanceof File) {
                    formData.append('screenshot', value);
                }
            } else if (key === 'allow_trailed_sl') {
                formData.append(key, value ? 'true' : 'false');
            } else if (value !== '' && value !== null && value !== undefined) {
                formData.append(key, String(value));
            } else if (value === '' && (key === 'commission' || key === 'swap_fees')) {
                formData.append(key, '0');
            }
        }
        return formData;
    }

    const jsonData: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(tradeData)) {
        if (IGNORED_FIELDS.has(key) || key === 'screenshot') continue;

        if (key === 'strategies' || key === 'mistakes') {
            jsonData[key] = Array.isArray(value) ? value : [];
        } else if (key === 'rule_checks') {
            jsonData[key] = value && typeof value === 'object' ? value : {};
        } else if (key === 'closed_at') {
            jsonData[key] = value ? value : null;
        } else if (key === 'allow_trailed_sl') {
            jsonData[key] = Boolean(value);
        } else if (NUMERIC_FIELDS.has(key)) {
            if (value === '' || value === null || value === undefined) {
                jsonData[key] = NULLABLE_NUMERIC_FIELDS.has(key) ? null : 0;
            } else {
                const parsed = typeof value === 'number' ? value : parseFloat(String(value));
                jsonData[key] = Number.isFinite(parsed) ? parsed : (NULLABLE_NUMERIC_FIELDS.has(key) ? null : 0);
            }
        } else {
            jsonData[key] = value;
        }
    }
    return jsonData;
}
