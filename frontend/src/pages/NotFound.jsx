import React from 'react';
import { Link } from 'react-router-dom';
import { Compass, ArrowLeft, LayoutDashboard } from 'lucide-react';

export default function NotFound() {
    return (
        <div className="auth-page-container" style={{ textAlign: 'center' }}>
            <div className="glass-card auth-card" style={{ maxWidth: '480px' }}>
                <div
                    style={{
                        width: '56px',
                        height: '56px',
                        borderRadius: 'var(--radius-md)',
                        background: 'var(--primary-glow-subtle)',
                        border: '1px solid rgba(99, 102, 241, 0.35)',
                        color: 'var(--primary-light)',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        margin: '0 auto 1.25rem',
                    }}
                >
                    <Compass size={28} />
                </div>
                <div style={{ fontSize: '0.74rem', fontWeight: '800', letterSpacing: '0.1em', textTransform: 'uppercase', color: 'var(--primary-light)', marginBottom: '0.4rem' }}>
                    Error 404
                </div>
                <h2 style={{ fontSize: '1.85rem', fontWeight: '900', letterSpacing: '-0.03em', marginBottom: '0.6rem', color: 'var(--text-primary)' }}>
                    Route Not Found
                </h2>
                <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', lineHeight: '1.6', marginBottom: '1.75rem' }}>
                    The ledger node or page you requested does not exist or has been relocated.
                </p>
                <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'center', flexWrap: 'wrap' }}>
                    <Link to="/" className="btn btn-primary" style={{ padding: '0.75rem 1.35rem' }}>
                        <LayoutDashboard size={16} /> Return Home
                    </Link>
                    <Link to="/trades" className="btn btn-glass" style={{ padding: '0.75rem 1.2rem' }}>
                        <ArrowLeft size={16} /> Trade Journal
                    </Link>
                </div>
            </div>
        </div>
    );
}
