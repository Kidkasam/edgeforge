import React from 'react';

const ACCOUNT_LABELS = {
    PROP_FIRM: 'Prop Firm',
    DEMO: 'Demo',
    CHALLENGE: 'Challenge',
    LIVE: 'Live',
};

const SESSION_LABELS = {
    ASIA: 'Asia',
    LONDON: 'London',
    NY: 'New York',
};

export const AccountBadge = ({ type, name }) => {
    const label = ACCOUNT_LABELS[type] || 'Account';
    return (
        <span
            className="inline-meta-label"
            title={name ? `${label}: ${name}` : label}
        >
            {name || label}
        </span>
    );
};

export const SessionBadge = ({ session }) => {
    const label = SESSION_LABELS[session] || session || 'Standard';
    return <span className="inline-meta-label">{label}</span>;
};
