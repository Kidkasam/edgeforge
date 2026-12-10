import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
    Shield, Mail, KeyRound, Lock, ArrowRight, ArrowLeft,
    Eye, EyeOff, AlertCircle, CheckCircle2, RefreshCw,
} from 'lucide-react';
import Logo from '../components/Logo';
import PasswordStrengthBar from '../components/PasswordStrengthBar';
import { authService } from '../services/api';
import { useToast } from '../context/ToastContext';

export default function ForgotPassword() {
    const [step, setStep] = useState(1); // 1 = email, 2 = OTP + new password
    const [email, setEmail] = useState('');
    const [code, setCode] = useState('');
    const [newPassword, setNewPassword] = useState('');
    const [confirmPassword, setConfirmPassword] = useState('');
    const [showPassword, setShowPassword] = useState(false);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');
    const [cooldown, setCooldown] = useState(0);
    const navigate = useNavigate();
    const toast = useToast();

    useEffect(() => {
        if (cooldown <= 0) return;
        const timer = setInterval(() => {
            setCooldown((c) => Math.max(0, c - 1));
        }, 1000);
        return () => clearInterval(timer);
    }, [cooldown]);

    const handleSendCode = async (e) => {
        e?.preventDefault?.();
        setError('');
        setLoading(true);
        try {
            await authService.forgotPassword(email.trim());
            setStep(2);
            setCooldown(60);
            toast.info('If your email is registered, a reset code and link have been sent.');
        } catch (err) {
            const msg = err.response?.data?.detail || err.response?.data?.error || 'Unable to process request right now.';
            setError(msg);
        } finally {
            setLoading(false);
        }
    };

    const handleResetWithCode = async (e) => {
        e.preventDefault();
        setError('');

        if (code.trim().length !== 6) {
            setError('Enter the 6-digit security code from your email.');
            return;
        }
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
            await authService.resetPassword({
                email: email.trim(),
                code: code.trim(),
                new_password: newPassword,
            });
            toast.success('Password reset complete. You can now sign in.');
            navigate('/login');
        } catch (err) {
            const msg = err.response?.data?.error
                || err.response?.data?.new_password?.[0]
                || 'Invalid or expired security code.';
            setError(msg);
        } finally {
            setLoading(false);
        }
    };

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
                        <Shield size={13} /> Account Recovery
                    </div>
                    <h2 style={{ fontSize: '1.9rem', fontWeight: '900', letterSpacing: '-0.04em', marginBottom: '0.4rem', color: 'var(--text-primary)' }}>
                        {step === 1 ? 'Forgot Password?' : 'Verify & Reset'}
                    </h2>
                    <p style={{ color: 'var(--text-secondary)', fontSize: '0.88rem', lineHeight: '1.5' }}>
                        {step === 1
                            ? 'Enter your account email and we will send a 6-digit security code plus a direct reset link.'
                            : `Enter the 6-digit code sent to ${email} (or click the reset link inside the email).`}
                    </p>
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

                {step === 1 ? (
                    <form onSubmit={handleSendCode}>
                        <div className="input-group" style={{ marginBottom: '1.5rem' }}>
                            <Mail size={17} style={{ position: 'absolute', left: '1.15rem', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)', zIndex: 1 }} />
                            <input
                                className="input-field"
                                type="email"
                                placeholder="Registered Email Address"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                required
                                autoFocus
                                style={{ paddingLeft: '3rem', marginBottom: 0 }}
                            />
                        </div>

                        <button
                            type="submit"
                            disabled={loading}
                            className="btn btn-primary"
                            style={{ width: '100%', padding: '0.9rem', fontSize: '0.95rem', borderRadius: 'var(--radius-md)' }}
                        >
                            {loading ? 'Dispatching Security Email...' : 'Send Reset Instructions'} <ArrowRight size={17} />
                        </button>
                    </form>
                ) : (
                    <form onSubmit={handleResetWithCode}>
                        <div
                            style={{
                                display: 'flex',
                                alignItems: 'center',
                                gap: '0.55rem',
                                padding: '0.75rem 1rem',
                                borderRadius: 'var(--radius-md)',
                                background: 'rgba(16, 185, 129, 0.1)',
                                border: '1px solid rgba(16, 185, 129, 0.25)',
                                color: 'var(--success)',
                                fontSize: '0.8rem',
                                fontWeight: '600',
                                marginBottom: '1.25rem',
                            }}
                        >
                            <CheckCircle2 size={16} style={{ flexShrink: 0 }} />
                            <span>Check your inbox & spam folder. Code expires in 15 minutes.</span>
                        </div>

                        <div className="input-group">
                            <KeyRound size={17} style={{ position: 'absolute', left: '1.15rem', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)', zIndex: 1 }} />
                            <input
                                className="input-field font-tabular"
                                type="text"
                                inputMode="numeric"
                                maxLength={6}
                                placeholder="6-Digit Security Code"
                                value={code}
                                onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                                required
                                autoFocus
                                style={{ paddingLeft: '3rem', marginBottom: 0, letterSpacing: '0.2em', fontWeight: '700' }}
                            />
                        </div>

                        <div className="input-group">
                            <Lock size={17} style={{ position: 'absolute', left: '1.15rem', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)', zIndex: 1 }} />
                            <input
                                className="input-field"
                                type={showPassword ? 'text' : 'password'}
                                placeholder="New Password (min 8 chars)"
                                value={newPassword}
                                onChange={(e) => setNewPassword(e.target.value)}
                                required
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
                            {loading ? 'Updating Credentials...' : 'Reset Password'} <ArrowRight size={17} />
                        </button>

                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '1rem', fontSize: '0.8rem' }}>
                            <button
                                type="button"
                                onClick={() => { setStep(1); setError(''); }}
                                style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '0.3rem', padding: 0 }}
                            >
                                <ArrowLeft size={13} /> Change email
                            </button>
                            <button
                                type="button"
                                disabled={cooldown > 0 || loading}
                                onClick={() => handleSendCode()}
                                style={{
                                    background: 'transparent',
                                    border: 'none',
                                    color: cooldown > 0 ? 'var(--text-muted)' : 'var(--primary-light)',
                                    cursor: cooldown > 0 ? 'not-allowed' : 'pointer',
                                    display: 'inline-flex',
                                    alignItems: 'center',
                                    gap: '0.3rem',
                                    fontWeight: '700',
                                    padding: 0,
                                }}
                            >
                                <RefreshCw size={13} /> {cooldown > 0 ? `Resend in ${cooldown}s` : 'Resend Code'}
                            </button>
                        </div>
                    </form>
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
