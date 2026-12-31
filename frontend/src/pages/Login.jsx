import React, { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { ArrowRight, User, Lock, Eye, EyeOff, AlertCircle, Shield } from 'lucide-react';
import Logo from '../components/Logo';

const Login = () => {
    const [username, setUsername] = useState('');
    const [password, setPassword] = useState('');
    const [showPassword, setShowPassword] = useState(false);
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);
    const { login } = useAuth();
    const navigate = useNavigate();

    const handleSubmit = async (e) => {
        e.preventDefault();
        setLoading(true);
        setError('');
        try {
            await login(username, password);
            navigate('/');
        } catch (err) {
            console.error('Login error:', err);
            let errorMsg = 'Invalid username or password.';

            if (err.response) {
                errorMsg = typeof err.response.data === 'object'
                    ? Object.entries(err.response.data).map(([key, val]) => `${key}: ${val}`).join(', ')
                    : `Server error: ${err.response.status}`;
            } else if (err.request) {
                errorMsg = 'No response from server. Check that the API is running.';
            }

            setError(errorMsg);
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="auth-page-container">
            <div className="auth-card">
                <div className="auth-header">
                    <div className="auth-logo-wrap">
                        <Logo size={36} />
                    </div>
                    <h1 className="auth-title">Sign in</h1>
                    <p className="auth-subtitle">Access your trading journal and risk limits.</p>
                </div>

                {error && (
                    <div className="auth-error" role="alert">
                        <AlertCircle size={15} className="auth-error-icon" />
                        <span>{error}</span>
                    </div>
                )}

                <form onSubmit={handleSubmit}>
                    <div className="input-group">
                        <User size={16} className="auth-input-icon" />
                        <input
                            className="input-field auth-input-padded"
                            type="text"
                            placeholder="Username or email"
                            aria-label="Username or email"
                            value={username}
                            onChange={(e) => setUsername(e.target.value)}
                            required
                        />
                    </div>

                    <div className="input-group">
                        <Lock size={16} className="auth-input-icon" />
                        <input
                            className="input-field auth-input-pw"
                            type={showPassword ? 'text' : 'password'}
                            placeholder="Password"
                            aria-label="Password"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            required
                        />
                        <button
                            type="button"
                            onClick={() => setShowPassword(!showPassword)}
                            className="auth-pw-toggle"
                            aria-label={showPassword ? 'Hide password' : 'Show password'}
                        >
                            {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                        </button>
                    </div>

                    <div className="auth-row-end">
                        <Link to="/forgot-password" className="auth-link">
                            Forgot password?
                        </Link>
                    </div>

                    <button
                        type="submit"
                        disabled={loading}
                        className="btn btn-primary auth-submit-btn"
                    >
                        {loading ? 'Signing in...' : 'Sign in'} <ArrowRight size={15} />
                    </button>

                    <div className="auth-demo-wrap">
                        <button
                            type="button"
                            onClick={() => {
                                setUsername('testuser123');
                                setPassword('password123');
                            }}
                            className="auth-demo-btn"
                        >
                            Autofill demo credentials
                        </button>
                    </div>
                </form>

                <div className="auth-footer">
                    <p className="auth-footer-copy">
                        <span>New to EdgeForge?</span>
                        <Link to="/register" className="auth-link">
                            Create an account
                        </Link>
                    </p>
                    <div className="auth-security-note">
                        <Shield size={12} />
                        <span>Protected with rotating HttpOnly session cookies</span>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default Login;
