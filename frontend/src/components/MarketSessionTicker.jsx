import React, { useState, useEffect } from 'react';
import { Globe, Clock } from 'lucide-react';

export default function MarketSessionTicker() {
    const [currentTime, setCurrentTime] = useState(new Date());

    useEffect(() => {
        const interval = setInterval(() => {
            setCurrentTime(new Date());
        }, 1000);
        return () => clearInterval(interval);
    }, []);

    const utcHours = currentTime.getUTCHours();
    const utcMinutes = currentTime.getUTCMinutes();
    const utcTimeStr = `${String(utcHours).padStart(2, '0')}:${String(utcMinutes).padStart(2, '0')} UTC`;

    // Determine active trading sessions based on standard UTC market hours
    // London: 08:00 - 16:00 UTC
    // New York: 13:00 - 21:00 UTC
    // Tokyo / Asia: 00:00 - 09:00 UTC
    // Overlap (London + NY): 13:00 - 16:00 UTC
    let activeSession = {
        name: 'Asia Session',
        color: '#facc15',
        bg: 'rgba(250, 204, 21, 0.12)',
        border: 'rgba(250, 204, 21, 0.25)',
        dot: '#facc15'
    };

    if (utcHours >= 13 && utcHours < 16) {
        activeSession = {
            name: 'NY ● London Overlap',
            color: '#34d399',
            bg: 'rgba(16, 185, 129, 0.15)',
            border: 'rgba(16, 185, 129, 0.35)',
            dot: '#10b981'
        };
    } else if (utcHours >= 13 && utcHours < 21) {
        activeSession = {
            name: 'New York Active',
            color: '#22d3ee',
            bg: 'rgba(6, 182, 212, 0.12)',
            border: 'rgba(6, 182, 212, 0.3)',
            dot: '#06b6d4'
        };
    } else if (utcHours >= 8 && utcHours < 16) {
        activeSession = {
            name: 'London Active',
            color: '#818cf8',
            bg: 'rgba(99, 102, 241, 0.12)',
            border: 'rgba(99, 102, 241, 0.3)',
            dot: '#6366f1'
        };
    } else if (utcHours >= 0 && utcHours < 9) {
        activeSession = {
            name: 'Asia / Tokyo Open',
            color: '#facc15',
            bg: 'rgba(250, 204, 21, 0.12)',
            border: 'rgba(250, 204, 21, 0.25)',
            dot: '#facc15'
        };
    } else {
        activeSession = {
            name: 'Sydney / Interbank',
            color: '#94a3b8',
            bg: 'rgba(148, 163, 184, 0.12)',
            border: 'rgba(148, 163, 184, 0.25)',
            dot: '#94a3b8'
        };
    }

    return (
        <div className="market-session-pill" style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '0.45rem',
            padding: '0.28rem 0.65rem',
            borderRadius: '9999px',
            background: activeSession.bg,
            border: `1px solid ${activeSession.border}`,
            fontSize: '0.72rem',
            fontWeight: '700',
            letterSpacing: '0.03em',
            color: activeSession.color,
            userSelect: 'none',
        }}>
            <span style={{
                width: '6px',
                height: '6px',
                borderRadius: '50%',
                background: activeSession.dot,
                boxShadow: `0 0 8px ${activeSession.dot}`,
                animation: 'pulseBeacon 2s infinite ease-in-out',
                display: 'inline-block'
            }} />
            <span>{activeSession.name}</span>
            <span style={{
                color: 'var(--text-muted)',
                fontWeight: '600',
                borderLeft: '1px solid var(--border-color)',
                paddingLeft: '0.4rem',
                fontSize: '0.68rem',
                fontFamily: "'JetBrains Mono', monospace"
            }}>
                {utcTimeStr}
            </span>
        </div>
    );
}
