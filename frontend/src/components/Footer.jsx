import React from 'react';
import Logo from './Logo';

const Footer = () => (
    <footer className="app-footer">
        <div className="app-footer-inner">
            <div className="app-footer-brand">
                <Logo size={24} />
                <span className="app-footer-wordmark">EdgeForge</span>
            </div>
            <p className="app-footer-copy">
                © 2026 EdgeForge · Trading journal &amp; risk analytics.
            </p>
        </div>
    </footer>
);

export default Footer;
