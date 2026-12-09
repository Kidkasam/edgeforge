import React from 'react';

const ACCOUNT_CONFIGS = {
    PROP_FIRM: { bg: 'rgba(168, 85, 247, 0.12)', text: '#c084fc', border: 'rgba(168, 85, 247, 0.25)', label: 'Prop Firm', icon: '🏆' },
    DEMO: { bg: 'rgba(6, 182, 212, 0.12)', text: '#22d3ee', border: 'rgba(6, 182, 212, 0.25)', label: 'Demo Test', icon: '🧪' },
    CHALLENGE: { bg: 'rgba(245, 158, 11, 0.12)', text: '#fbbf24', border: 'rgba(245, 158, 11, 0.25)', label: 'Challenge', icon: '⚔️' },
    LIVE: { bg: 'rgba(16, 185, 129, 0.12)', text: '#34d399', border: 'rgba(16, 185, 129, 0.25)', label: 'Live', icon: '💎' },
};

const SESSION_CONFIGS = {
    ASIA: { bg: 'rgba(250, 204, 21, 0.12)', text: '#facc15', border: 'rgba(250, 204, 21, 0.25)', label: 'Asia' },
    LONDON: { bg: 'rgba(99, 102, 241, 0.12)', text: '#818cf8', border: 'rgba(99, 102, 241, 0.25)', label: 'London' },
    NY: { bg: 'rgba(6, 182, 212, 0.12)', text: '#22d3ee', border: 'rgba(6, 182, 212, 0.25)', label: 'New York' },
};

export const AccountBadge = ({ type, name }) => {
    const c = ACCOUNT_CONFIGS[type] || ACCOUNT_CONFIGS.PROP_FIRM;
    return (
        <span
            style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.35rem',
                padding: '0.2rem 0.55rem',
                borderRadius: '6px',
                fontSize: '0.7rem',
                fontWeight: '700',
                background: c.bg,
                color: c.text,
                border: `1px solid ${c.border}`,
                maxWidth: '130px',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
            }}
            title={name ? `${c.label}: ${name}` : c.label}
        >
            <span>{c.icon}</span>
            <span>{name || c.label}</span>
        </span>
    );
};

export const SessionBadge = ({ session }) => {
    const c = SESSION_CONFIGS[session] || {
        bg: 'rgba(148, 163, 184, 0.10)',
        text: '#94a3b8',
        border: 'rgba(148, 163, 184, 0.20)',
        label: session || 'Standard',
    };
    return (
        <span
            style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.35rem',
                padding: '0.25rem 0.6rem',
                borderRadius: '6px',
                fontSize: '0.7rem',
                fontWeight: '800',
                background: c.bg,
                color: c.text,
                border: `1px solid ${c.border}`,
            }}
        >
            <span style={{ width: '5px', height: '5px', borderRadius: '50%', background: c.text }} />
            {c.label}
        </span>
    );
};
