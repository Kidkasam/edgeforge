import { useContext } from 'react';
import { ToastContext, type ToastContextValue } from '../context/contexts';

export const useToast = (): ToastContextValue => {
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
