import React from 'react';

export function DashboardSkeleton() {
    return (
        <div className="dash-container skel-wrap" aria-busy="true" aria-label="Loading dashboard">
            <div className="skel-header-row">
                <div className="skel-stack">
                    <div className="skel-bar skel-title" />
                    <div className="skel-bar skel-sub" />
                </div>
                <div className="skel-actions">
                    <div className="skel-bar skel-btn" />
                    <div className="skel-bar skel-btn" />
                </div>
            </div>
            <div className="skel-strip" />
            <div className="skel-grid-main">
                <div className="skel-panel skel-tall" />
                <div className="skel-panel skel-tall" />
            </div>
            <div className="skel-grid-triple">
                <div className="skel-panel skel-med" />
                <div className="skel-panel skel-med" />
                <div className="skel-panel skel-med" />
            </div>
            <div className="skel-panel skel-table" />
        </div>
    );
}

export function PageSkeleton({ label = 'Loading...' }) {
    return (
        <div className="skel-page" aria-busy="true" aria-label={label}>
            <div className="skel-header-row">
                <div className="skel-stack">
                    <div className="skel-bar skel-title" />
                    <div className="skel-bar skel-sub" />
                </div>
                <div className="skel-actions">
                    <div className="skel-bar skel-btn" />
                </div>
            </div>
            <div className="skel-strip" />
            <div className="skel-grid-dual">
                <div className="skel-panel skel-med" />
                <div className="skel-panel skel-med" />
            </div>
            <div className="skel-panel skel-table" />
        </div>
    );
}
