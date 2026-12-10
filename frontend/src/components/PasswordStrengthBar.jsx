import React from 'react';

export function evaluatePasswordStrength(password = '') {
    let score = 0;
    if (password.length >= 8) score++;
    if (/[A-Z]/.test(password) && /[a-z]/.test(password)) score++;
    if (/\d/.test(password)) score++;
    if (/[^A-Za-z0-9]/.test(password)) score++;

    const levels = [
        { label: 'Too short', color: 'var(--danger)' },
        { label: 'Weak', color: 'var(--danger)' },
        { label: 'Fair', color: 'var(--warning)' },
        { label: 'Strong', color: 'var(--accent-light)' },
        { label: 'Institutional', color: 'var(--success)' },
    ];
    return { score, ...levels[score] };
}

export default function PasswordStrengthBar({ password }) {
    if (!password) return null;
    const { score, label, color } = evaluatePasswordStrength(password);

    return (
        <div style={{ marginTop: '0.45rem', marginBottom: '0.75rem' }}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '0.3rem', marginBottom: '0.3rem' }}>
                {[1, 2, 3, 4].map((idx) => (
                    <div
                        key={idx}
                        style={{
                            height: '4px',
                            borderRadius: '2px',
                            background: score >= idx ? color : 'var(--surface-200)',
                            transition: 'background 0.25s ease',
                        }}
                    />
                ))}
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.7rem', color: 'var(--text-muted)' }}>
                <span>Use 8+ chars, mixed case, number & symbol</span>
                <span style={{ color, fontWeight: '700' }}>{label}</span>
            </div>
        </div>
    );
}
