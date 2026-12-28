import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, AlertCircle, Shield } from 'lucide-react';
import Logo from '../components/Logo';
import Loader from '../components/Loader';
import { authService } from '../services/api';

export default function VerifyEmail() {
    const [searchParams] = useSearchParams();
    const token = searchParams.get('token') || '';
    const [status, setStatus] = useState<'verifying' | 'success' | 'error'>('verifying');
    const [message, setMessage] = useState('');

    useEffect(() => {
        let active = true;
        const confirm = async () => {
            if (!token) {
                setStatus('error');
                setMessage('Verification token is missing.');
                return;
            }
            try {
                const res = await authService.verifyEmail(token);
                if (active) {
                    setStatus('success');
                    setMessage(res.message || 'Email verified successfully.');
                }
            } catch (err: unknown) {
                if (active) {
                    const msg =
                        (err as { response?: { data?: { error?: string } } })?.response?.data?.error ||
                        'Invalid or expired verification link.';
                    setStatus('error');
                    setMessage(msg);
                }
            }
        };
        confirm();
        return () => {
            active = false;
        };
    }, [token]);

    if (status === 'verifying') {
        return <Loader text="Confirming Email Verification" fullScreen />;
    }

    return (
        <div className="auth-page-container">
            <div className="glass-card auth-card">
                <div className="auth-card-head">
                    <div className="auth-logo-wrap">
                        <Logo size={42} />
                    </div>
                    <div className="auth-badge">
                        <Shield size={13} /> Email Verification
                    </div>
                    <h2 className="auth-heading">
                        {status === 'success' ? 'Email Verified' : 'Verification Failed'}
                    </h2>
                    <p className="auth-subtext">{message}</p>
                </div>

                <div className={`auth-status-banner ${status === 'success' ? 'is-success' : 'is-error'}`}>
                    {status === 'success' ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />}
                    <span>{message}</span>
                </div>

                <Link to="/login" className="btn btn-primary auth-full-btn">
                    Proceed to Sign In
                </Link>
            </div>
        </div>
    );
}
