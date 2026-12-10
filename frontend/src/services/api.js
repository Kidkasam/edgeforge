import axios from 'axios';

const getBaseURL = () => {
    const host = window.location.hostname;
    if (host === 'localhost' || host === '127.0.0.1') {
        return 'http://localhost:8000/api/';
    }
    return 'https://edgeforge-ct0r.onrender.com/api/';
};

const api = axios.create({
    baseURL: getBaseURL(),
    timeout: 45000,
});

api.interceptors.response.use(
    (response) => response,
    (error) => {
        const status = error.response?.status;
        console.error('API Error:', {
            url: error.config?.url,
            method: error.config?.method,
            status,
            data: error.response?.data,
            message: error.message,
        });

        if (status === 401 || status === 403) {
            const hadToken = !!localStorage.getItem('token');
            const isLoginAttempt = error.config?.url?.includes('auth/login/') || error.config?.url?.includes('auth/token/');
            if (hadToken && !isLoginAttempt) {
                localStorage.removeItem('token');
                localStorage.removeItem('username');
                window.dispatchEvent(new CustomEvent('auth:expired'));
            }
        }

        return Promise.reject(error);
    }
);

api.interceptors.request.use(
    (config) => {
        const token = localStorage.getItem('token');
        if (token) {
            config.headers.Authorization = `Token ${token}`;
        }
        return config;
    },
    (error) => Promise.reject(error)
);

export const warmupBackend = () => {
    try {
        const rootUrl = getBaseURL().replace('/api/', '/');
        fetch(rootUrl, { mode: 'no-cors' }).catch(() => {});
    } catch (_) {}
};

export const authService = {
    login: async (username, password) => {
        const response = await api.post('auth/login/', { username, password });
        if (response.data.token) {
            localStorage.setItem('token', response.data.token);
        }
        return response.data;
    },
    logout: async () => {
        try {
            if (localStorage.getItem('token')) {
                await api.post('auth/logout/');
            }
        } catch (_) {
            // Proceed with local cleanup even if backend is unreachable
        } finally {
            localStorage.removeItem('token');
            localStorage.removeItem('username');
        }
    },
    register: async (userData) => {
        return api.post('auth/register/', userData);
    },
    resendVerification: async () => {
        const response = await api.post('auth/resend-verification/');
        return response.data;
    },
    forgotPassword: async (email) => {
        const response = await api.post('auth/forgot-password/', { email });
        return response.data;
    },
    verifyResetCode: async (payload) => {
        const response = await api.post('auth/verify-reset-code/', payload);
        return response.data;
    },
    resetPassword: async (payload) => {
        const response = await api.post('auth/reset-password/', payload);
        return response.data;
    },
    changePassword: async (payload) => {
        const response = await api.post('auth/change-password/', payload);
        return response.data;
    },
};

export const tradeService = {
    getOverview: async (params) => {
        const response = await api.get('overview/', { params });
        return response.data;
    },
    getStatistics: async (params) => {
        const response = await api.get('statistics/', { params });
        return response.data;
    },
    getAccountsSummary: async () => {
        const response = await api.get('accounts-summary/');
        return response.data;
    },
    getTrades: async (params) => {
        const response = await api.get('trades/', { params });
        return response.data;
    },
    createTrade: async (tradeData) => {
        const response = await api.post('trades/', tradeData);
        return response.data;
    },
    updateTrade: async (id, tradeData) => {
        const response = await api.patch(`trades/${id}/`, tradeData);
        return response.data;
    },
    deleteTrade: async (id) => {
        const response = await api.delete(`trades/${id}/`);
        return response.data;
    },
    bulkDeleteTrades: async (ids) => {
        const response = await api.post('trades/bulk-delete/', { ids });
        return response.data;
    },
};

export const analyticsService = {
    getOverview: async (params) => {
        const response = await api.get('overview/', { params });
        return response.data;
    },
    getStatistics: async (params) => {
        const response = await api.get('statistics/', { params });
        return response.data;
    },
    getEquityCurve: async (params) => {
        const response = await api.get('analytics/equity-curve/', { params });
        return response.data;
    },
    getCalendarSummary: async (params) => {
        const response = await api.get('analytics/calendar/', { params });
        return response.data;
    },
    getRiskStatus: async (params) => {
        const response = await api.get('analytics/risk-status/', { params });
        return response.data;
    },
};

export const accountService = {
    getAccounts: async () => {
        const response = await api.get('accounts/');
        return response.data;
    },
    createAccount: async (data) => {
        const response = await api.post('accounts/', data);
        return response.data;
    },
    updateAccount: async (id, data) => {
        const response = await api.patch(`accounts/${id}/`, data);
        return response.data;
    },
    deleteAccount: async (id) => {
        const response = await api.delete(`accounts/${id}/`);
        return response.data;
    },
};

export const strategyService = {
    getStrategies: async () => {
        const response = await api.get('strategies/');
        return response.data;
    },
    createStrategy: async (strategyData) => {
        const response = await api.post('strategies/', strategyData);
        return response.data;
    },
};

export const userService = {
    getProfile: async () => {
        const response = await api.get('user/');
        return response.data;
    },
    updateProfile: async (data) => {
        const response = await api.patch('user/', data);
        return response.data;
    },
    exportData: async () => {
        const response = await api.get('user/export/');
        return response.data;
    },
    deleteAccount: async (password) => {
        const response = await api.post('user/delete-account/', { password });
        return response.data;
    },
};

export default api;
