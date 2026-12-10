import React from 'react';
import Logo from './Logo';

const Footer = () => {
    return (
        <footer className="app-footer">
            <div className="app-footer-inner">
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                    <Logo size={28} />
                    <span style={{
                        fontSize: '1.5rem',
                        fontWeight: '900',
                        letterSpacing: '-0.05em',
                        background: 'linear-gradient(135deg, var(--text-primary), var(--primary))',
                        WebkitBackgroundClip: 'text',
                        WebkitTextFillColor: 'transparent'
                    }}>EdgeForge</span>
                </div>
                <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                    © 2026 EdgeForge. Built for surgical performance.
                </p>
            </div>
        </footer>
    );
};

export default Footer;
