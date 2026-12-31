import React, { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { authService } from '../services/api';
import { useAuth } from '../hooks/useAuth';
import { ArrowRight, User, Mail, Lock, Eye, EyeOff, AlertCircle } from 'lucide-react';
import Logo from '../components/Logo';
import PasswordStrengthBar from '../components/PasswordStrengthBar';

const Register = () => {
    const [formData, setFormData] = useState({
        username: '',
        email: '',
        password: '',
        confirmPassword: '',
    });
    const [showPassword, setShowPassword] = useState(false);
    const [showConfirmPassword, setShowConfirmPassword] = useState(false);
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);
    const { setAuthSession } = useAuth();
    const navigate = useNavigate();

    const handleChange = (e) => {
        setFormData({ ...formData, [e.target.name]: e.target.value });
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');
        setLoading(true);

        if (formData.password !== formData.confirmPassword) {
            setError('Passwords do not match.');
            setLoading(false);
            return;
        }

        try {
            const res = await authService.register({
                username: formData.username,
                email: formData.email,
                password: formData.password,
            });
            if (res?.access) {
                setAuthSession(res.access, res.username || formData.username);
                navigate('/');
            } else {
                navigate('/login');
            }
        } catch (err) {
            console.error('Registration error:', err);
            let errorMsg = 'Unable to create account.';
            if (err.response && err.response.data) {
                errorMsg = typeof err.response.data === 'object'
                    ? Object.entries(err.response.data).map(([key, val]) => `${key}: ${val}`).join(', ')
                    : String(err.response.data);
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
                    <h1 className="auth-title">Create account</h1>
                    <p className="auth-subtitle">Start tracking trades and prop-firm risk limits.</p>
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
                            name="username"
                            type="text"
                            placeholder="Username"
                            aria-label="Username"
                            value={formData.username}
                            onChange={handleChange}
                            required
                        />
                    </div>

                    <div className="input-group">
                        <Mail size={16} className="auth-input-icon" />
                        <input
                            className="input-field auth-input-padded"
                            name="email"
                            type="email"
                            placeholder="Email address"
                            aria-label="Email address"
                            value={formData.email}
                            onChange={handleChange}
                            required
                        />
                    </div>

                    <div className="input-group">
                        <Lock size={16} className="auth-input-icon" />
                        <input
                            className="input-field auth-input-pw"
                            name="password"
                            type={showPassword ? 'text' : 'password'}
                            placeholder="Password"
                            aria-label="Password"
                            value={formData.password}
                            onChange={handleChange}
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

                    <PasswordStrengthBar password={formData.password} />

                    <div className="input-group">
                        <Lock size={16} className="auth-input-icon" />
                        <input
                            className="input-field auth-input-pw"
                            name="confirmPassword"
                            type={showConfirmPassword ? 'text' : 'password'}
                            placeholder="Confirm password"
                            aria-label="Confirm password"
                            value={formData.confirmPassword}
                            onChange={handleChange}
                            required
                        />
                        <button
                            type="button"
                            onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                            className="auth-pw-toggle"
                            aria-label={showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'}
                        >
                            {showConfirmPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                        </button>
                    </div>

                    <button
                        type="submit"
                        disabled={loading}
                        className="btn btn-primary auth-submit-btn"
                    >
                        {loading ? 'Creating account...' : 'Get started'} <ArrowRight size={15} />
                    </button>
                </form>

                <div className="auth-footer">
                    <p className="auth-footer-copy">
                        <span>Already have an account?</span>
                        <Link to="/login" className="auth-link">
                            Sign in
                        </Link>
                    </p>
                </div>
            </div>
        </div>
    );
};

export default Register;
