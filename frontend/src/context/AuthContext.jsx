import React, { createContext, useContext, useState, useEffect } from 'react';
import { authService } from '../services/api';
import { queryClient } from '../lib/queryClient';

const AuthContext = createContext();

export const AuthProvider = ({ children }) => {
    const [token, setToken] = useState(localStorage.getItem('token'));
    const [username, setUsername] = useState(localStorage.getItem('username'));
    const [isAuthenticated, setIsAuthenticated] = useState(!!localStorage.getItem('token'));

    useEffect(() => {
        const handleExpired = () => {
            setToken(null);
            setUsername(null);
            setIsAuthenticated(false);
            queryClient.clear();
        };
        window.addEventListener('auth:expired', handleExpired);
        return () => window.removeEventListener('auth:expired', handleExpired);
    }, []);

    const login = async (usernameInput, password) => {
        const data = await authService.login(usernameInput, password);
        const resolvedUsername = data.username || usernameInput;
        setToken(data.token);
        setUsername(resolvedUsername);
        setIsAuthenticated(true);
        localStorage.setItem('username', resolvedUsername);
        queryClient.clear();
        return data;
    };

    const setAuthSession = (newToken, newUsername) => {
        if (newToken) localStorage.setItem('token', newToken);
        if (newUsername) localStorage.setItem('username', newUsername);
        setToken(newToken);
        setUsername(newUsername);
        setIsAuthenticated(!!newToken);
        queryClient.clear();
    };

    const logout = async () => {
        await authService.logout();
        setToken(null);
        setUsername(null);
        setIsAuthenticated(false);
        localStorage.removeItem('username');
        queryClient.clear();
    };

    const value = {
        token,
        username,
        isAuthenticated,
        login,
        setAuthSession,
        logout,
    };

    return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = () => {
    const context = useContext(AuthContext);
    if (!context) {
        throw new Error('useAuth must be used within an AuthProvider');
    }
    return context;
};
