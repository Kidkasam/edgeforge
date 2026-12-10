import React, { useState, useEffect } from 'react';
import { Server } from 'lucide-react';

const Loader = ({ text = 'Loading data', fullScreen = false }) => {
    const [isSlow, setIsSlow] = useState(false);

    useEffect(() => {
        const timer = setTimeout(() => {
            setIsSlow(true);
        }, 3500);
        return () => clearTimeout(timer);
    }, []);

    return (
        <div className={`loader-wrapper ${fullScreen ? 'loader-fullscreen' : ''}`}>
            <div className="sovereign-loader-container">
                <div className="sovereign-loader">
                    <div className="loader-inner-ring"></div>
                </div>
            </div>

            <div className="loader-text">{text}...</div>

            {isSlow && (
                <div className="loader-cold-start-tip">
                    <Server size={14} style={{ color: 'var(--warning)', flexShrink: 0 }} />
                    <span>Waking up backend server from idle state. Ready in moments...</span>
                </div>
            )}
        </div>
    );
};

export default Loader;
