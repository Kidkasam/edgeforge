import React, { createContext, useCallback, useContext, useMemo, useState } from 'react';
import { CheckCircle2, AlertCircle, Info, X } from 'lucide-react';

const ToastContext = createContext();

let nextToastId = 1;

export function ToastProvider({ children }) {
    const [toasts, setToasts] = useState([]);

    const dismiss = useCallback((id) => {
        setToasts((prev) => prev.filter((t) => t.id !== id));
    }, []);

    const push = useCallback((type, message, duration = 4200) => {
        if (!message) return;
        const id = nextToastId++;
        setToasts((prev) => [...prev.slice(-3), { id, type, message }]);
        if (duration > 0) {
            setTimeout(() => {
                setToasts((prev) => prev.filter((t) => t.id !== id));
            }, duration);
        }
    }, []);

    const toast = useMemo(() => ({
        success: (msg, duration) => push('success', msg, duration),
        error: (msg, duration) => push('error', msg, duration ?? 5500),
        info: (msg, duration) => push('info', msg, duration),
    }), [push]);

    return (
        <ToastContext.Provider value={toast}>
            {children}
            {toasts.length > 0 && (
                <div
                    role="region"
                    aria-label="Notifications"
                    style={{
                        position: 'fixed',
                        bottom: '1.5rem',
                        right: '1.5rem',
                        zIndex: 9999,
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '0.65rem',
                        maxWidth: '380px',
                        width: 'calc(100vw - 2rem)',
                        pointerEvents: 'none',
                    }}
                >
                    {toasts.map((t) => {
                        const palette = {
                            success: { bg: 'rgba(16, 185, 129, 0.16)', border: 'rgba(16, 185, 129, 0.4)', color: 'var(--success)', Icon: CheckCircle2 },
                            error: { bg: 'rgba(244, 63, 94, 0.16)', border: 'rgba(244, 63, 94, 0.45)', color: 'var(--danger)', Icon: AlertCircle },
                            info: { bg: 'rgba(99, 102, 241, 0.16)', border: 'rgba(99, 102, 241, 0.4)', color: 'var(--primary-light)', Icon: Info },
                        }[t.type] || { bg: 'rgba(99, 102, 241, 0.16)', border: 'rgba(99, 102, 241, 0.4)', color: 'var(--primary-light)', Icon: Info };

                        const { Icon } = palette;
                        return (
                            <div
                                key={t.id}
                                style={{
                                    pointerEvents: 'auto',
                                    display: 'flex',
                                    alignItems: 'flex-start',
                                    gap: '0.7rem',
                                    padding: '0.85rem 1rem',
                                    borderRadius: 'var(--radius-md)',
                                    background: 'var(--surface-100)',
                                    border: `1px solid ${palette.border}`,
                                    boxShadow: '0 14px 36px rgba(0, 0, 0, 0.45)',
                                    backdropFilter: 'blur(16px)',
                                    color: 'var(--text-primary)',
                                    fontSize: '0.85rem',
                                    fontWeight: '600',
                                    lineHeight: '1.45',
                                }}
                            >
                                <Icon size={17} style={{ color: palette.color, marginTop: '0.1rem', flexShrink: 0 }} />
                                <span style={{ flex: 1 }}>{t.message}</span>
                                <button
                                    type="button"
                                    onClick={() => dismiss(t.id)}
                                    aria-label="Dismiss notification"
                                    style={{
                                        background: 'transparent',
                                        border: 'none',
                                        color: 'var(--text-muted)',
                                        cursor: 'pointer',
                                        padding: 0,
                                        display: 'flex',
                                    }}
                                >
                                    <X size={15} />
                                </button>
                            </div>
                        );
                    })}
                </div>
            )}
        </ToastContext.Provider>
    );
}

export const useToast = () => {
    const ctx = useContext(ToastContext);
    if (!ctx) {
        return {
            success: () => {},
            error: () => {},
            info: () => {},
        };
    }
    return ctx;
};
