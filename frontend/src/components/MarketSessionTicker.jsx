import React, { useState, useEffect } from 'react';

function getSessionLabel(utcHours) {
    if (utcHours >= 13 && utcHours < 16) return 'NY / London';
    if (utcHours >= 13 && utcHours < 21) return 'New York';
    if (utcHours >= 8 && utcHours < 16) return 'London';
    if (utcHours >= 0 && utcHours < 9) return 'Asia';
    return 'Sydney';
}

export default function MarketSessionTicker({ className = '' }) {
    const [now, setNow] = useState(() => new Date());

    useEffect(() => {
        let intervalId;
        const sync = () => setNow(new Date());
        const msToNextMinute = (60 - new Date().getUTCSeconds()) * 1000 - new Date().getUTCMilliseconds();
        const timeoutId = setTimeout(() => {
            sync();
            intervalId = setInterval(sync, 60000);
        }, Math.max(500, msToNextMinute));

        return () => {
            clearTimeout(timeoutId);
            if (intervalId) clearInterval(intervalId);
        };
    }, []);

    const utcHours = now.getUTCHours();
    const utcMinutes = now.getUTCMinutes();
    const utcTimeStr = `${String(utcHours).padStart(2, '0')}:${String(utcMinutes).padStart(2, '0')} UTC`;
    const session = getSessionLabel(utcHours);

    return (
        <span className={`session-clock-text font-tabular ${className}`}>
            {session} · {utcTimeStr}
        </span>
    );
}
