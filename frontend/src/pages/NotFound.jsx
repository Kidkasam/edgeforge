import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, LayoutDashboard } from 'lucide-react';

export default function NotFound() {
    return (
        <div className="auth-page-container">
            <div className="auth-card">
                <div className="auth-header">
                    <p className="auth-kicker">Error 404</p>
                    <h1 className="auth-title">Page not found</h1>
                    <p className="auth-subtitle">
                        The page you requested does not exist or has been moved.
                    </p>
                </div>
                <div className="modal-actions-row">
                    <Link to="/trades" className="btn btn-glass">
                        <ArrowLeft size={14} /> Trade Journal
                    </Link>
                    <Link to="/" className="btn btn-primary">
                        <LayoutDashboard size={14} /> Dashboard
                    </Link>
                </div>
            </div>
        </div>
    );
}
