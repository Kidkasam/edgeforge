import { useContext } from 'react';
import { AccountContext, type AccountContextValue } from '../context/contexts';

export const useAccount = (): AccountContextValue => {
    const context = useContext(AccountContext);
    if (!context) {
        throw new Error('useAccount must be used within an AccountProvider');
    }
    return context;
};
