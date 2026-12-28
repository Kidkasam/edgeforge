export interface PasswordStrengthResult {
    score: number;
    label: string;
    color: string;
}

export function evaluatePasswordStrength(password = ''): PasswordStrengthResult {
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
