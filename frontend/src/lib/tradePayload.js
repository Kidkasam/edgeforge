const IGNORED_FIELDS = new Set([
    'id', 'user', 'pips', 'profit_loss', 'risk_reward',
    'risk_amount', 'is_winner', 'outcome', 'created_at', 'updated_at',
]);

const NUMERIC_FIELDS = new Set([
    'entry_price', 'exit_price', 'stop_loss', 'take_profit',
    'lot_size', 'commission', 'swap_fees',
]);

/**
 * Serialize modal form values into either multipart FormData (when uploading a screenshot)
 * or a typed JSON payload for the Trade API.
 */
export function serializeTradePayload(tradeData) {
    const hasNewScreenshot = tradeData.screenshot instanceof File;

    if (hasNewScreenshot) {
        const formData = new FormData();
        for (const [key, value] of Object.entries(tradeData)) {
            if (IGNORED_FIELDS.has(key)) continue;

            if (key === 'strategies') {
                if (Array.isArray(value)) {
                    value.forEach((val) => formData.append('strategies', val));
                }
            } else if (key === 'screenshot') {
                if (value instanceof File) {
                    formData.append('screenshot', value);
                }
            } else if (value !== '' && value !== null && value !== undefined) {
                formData.append(key, value);
            } else if (value === '' && (key === 'commission' || key === 'swap_fees')) {
                formData.append(key, '0');
            }
        }
        return formData;
    }

    const jsonData = {};
    for (const [key, value] of Object.entries(tradeData)) {
        if (IGNORED_FIELDS.has(key) || key === 'screenshot') continue;

        if (key === 'strategies') {
            jsonData[key] = Array.isArray(value) ? value : [];
        } else if (NUMERIC_FIELDS.has(key)) {
            jsonData[key] = (value === '' || value === null || value === undefined) ? 0 : parseFloat(value);
        } else {
            jsonData[key] = value;
        }
    }
    return jsonData;
}
