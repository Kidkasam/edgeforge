import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Shield, Lock, Eye, EyeOff, ArrowRight, ArrowLeft, AlertCircle } from 'lucide-react';
import Logo from '../components/Logo';
import Loader from '../components/Loader';
import PasswordStrengthBar from '../components/PasswordStrengthBar';
import { authService } from '../services/api';
import { useToast } from '../context/ToastContext';

export default function ResetPassword() {
    const [searchParams] = useSearchParams();
    const token = searchParams.get('token') || '';
    const navigate = useNavigate();
    const toast = useToast();

    const [checkingToken, setCheckingToken] = useState(true);
    const [tokenValid, setTokenValid] = useState(false);
    const [accountEmail, setAccountEmail] = useState('');
    const [newPassword, setNewPassword] = useState('');
    const [confirmPassword, setConfirmPassword] = useState('');
    const [showPassword, setShowPassword] = useState(false);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');

    useEffect(() => {
        let active = true;
        const verify = async () => {
            if (!token) {
                setCheckingToken(false);
                setTokenValid(false);
                setError('Missing password reset token.');
                return;
            }
            try {
                const res = await authService.verifyResetCode({ token });
                if (active) {
                    setTokenValid(Boolean(res?.valid));
                    setAccountEmail(res?.email || '');
                }
            } catch (err) {
                if (active) {
                    setTokenValid(false);
                    setError(err.response?.data?.error || 'This password reset link is invalid or has expired.');
                }
            } finally {
                if (active) setCheckingToken(false);
            }
        };
        verify();
        return () => { active = false; };
    }, [token]);

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');

        if (newPassword.length < 8) {
            setError('New password must be at least 8 characters long.');
            return;
        }
        if (newPassword !== confirmPassword) {
            setError('Passwords do not match.');
            return;
        }

        setLoading(true);
        try {
            await authService.resetPassword({ token, new_password: newPassword });
            toast.success('Password updated! Please sign in with your new password.');
            navigate('/login');
        } catch (err) {
            setError(err.response?.data?.error || 'Failed to reset password. Link may have expired.');
        } finally {
            setLoading(false);
        }
    };

    if (checkingToken) {
        return <Loader text="Validating Security Token" fullScreen />;
    }

    return (
        <div className="auth-page-container">
            <div className="glass-card auth-card">
                <div style={{ textAlign: 'center', marginBottom: '2rem' }}>
                    <div style={{ display: 'inline-flex', marginBottom: '1.1rem' }}>
                        <Logo size={42} />
                    </div>
                    <div
                        style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '0.4rem',
                            margin: '0 auto 1rem auto',
                            padding: '0.25rem 0.65rem',
                            borderRadius: 'var(--radius-sm)',
                            background: 'var(--primary-glow-subtle)',
                            color: 'var(--primary-light)',
                            fontSize: '0.72rem',
                            fontWeight: '700',
                            letterSpacing: '0.05em',
                            textTransform: 'uppercase',
                        }}
                    >
                        <Shield size={13} /> Credential Reset
                    </div>
                    <h2 style={{ fontSize: '1.9rem', fontWeight: '900', letterSpacing: '-0.04em', marginBottom: '0.4rem', color: 'var(--text-primary)' }}>
                        Set New Password
                    </h2>
                    {accountEmail && (
                        <p style={{ color: 'var(--text-secondary)', fontSize: '0.86rem' }}>
                            Resetting access for <strong>{accountEmail}</strong>
                        </p>
                    )}
                </div>

                {error && (
                    <div
                        style={{
                            background: 'var(--danger-bg)',
                            border: '1px solid rgba(244, 63, 94, 0.3)',
                            color: 'var(--danger)',
                            padding: '0.85rem 1rem',
                            borderRadius: 'var(--radius-md)',
                            marginBottom: '1.5rem',
                            fontSize: '0.84rem',
                            display: 'flex',
                            alignItems: 'center',
                            gap: '0.5rem',
                            fontWeight: '600',
                        }}
                    >
                        <AlertCircle size={16} style={{ flexShrink: 0 }} />
                        <span>{error}</span>
                    </div>
                )}

                {tokenValid ? (
                    <form onSubmit={handleSubmit}>
                        <div className="input-group">
                            <Lock size={17} style={{ position: 'absolute', left: '1.15rem', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)', zIndex: 1 }} />
                            <input
                                className="input-field"
                                type={showPassword ? 'text' : 'password'}
                                placeholder="New Password (min 8 chars)"
                                value={newPassword}
                                onChange={(e) => setNewPassword(e.target.value)}
                                required
                                autoFocus
                                style={{ paddingLeft: '3rem', paddingRight: '3rem', marginBottom: 0 }}
                            />
                            <button
                                type="button"
                                onClick={() => setShowPassword((s) => !s)}
                                style={{
                                    position: 'absolute',
                                    right: '1rem',
                                    top: '50%',
                                    transform: 'translateY(-50%)',
                                    background: 'transparent',
                                    border: 'none',
                                    color: 'var(--text-muted)',
                                    cursor: 'pointer',
                                    display: 'flex',
                                    padding: 0,
                                }}
                            >
                                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                            </button>
                        </div>

                        <PasswordStrengthBar password={newPassword} />

                        <div className="input-group" style={{ marginBottom: '1.5rem' }}>
                            <Lock size={17} style={{ position: 'absolute', left: '1.15rem', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)', zIndex: 1 }} />
                            <input
                                className="input-field"
                                type={showPassword ? 'text' : 'password'}
                                placeholder="Confirm New Password"
                                value={confirmPassword}
                                onChange={(e) => setConfirmPassword(e.target.value)}
                                required
                                style={{ paddingLeft: '3rem', marginBottom: 0 }}
                            />
                        </div>

                        <button
                            type="submit"
                            disabled={loading}
                            className="btn btn-primary"
                            style={{ width: '100%', padding: '0.9rem', fontSize: '0.95rem', borderRadius: 'var(--radius-md)' }}
                        >
                            {loading ? 'Updating Password...' : 'Confirm New Password'} <ArrowRight size={17} />
                        </button>
                    </form>
                ) : (
                    <div style={{ textAlign: 'center' }}>
                        <Link
                            to="/forgot-password"
                            className="btn btn-primary"
                            style={{ width: '100%', justifyContent: 'center', padding: '0.85rem', borderRadius: 'var(--radius-md)' }}
                        >
                            Request New Reset Link <ArrowRight size={16} />
                        </Link>
                    </div>
                )}

                <div style={{ marginTop: '2rem', textAlign: 'center', borderTop: '1px solid var(--border-color)', paddingTop: '1.5rem' }}>
                    <Link to="/login" style={{ color: 'var(--primary-light)', fontWeight: '700', fontSize: '0.85rem', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}>
                        <ArrowLeft size={14} /> Back to Login
                    </Link>
                </div>
            </div>
        </div>
    );
}
