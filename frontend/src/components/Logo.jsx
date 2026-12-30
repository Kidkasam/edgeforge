import React from 'react';

const Logo = ({ size = 28, className = '' }) => (
    <span
        className={`brand-mark ${className}`}
        style={{ width: size, height: size }}
        aria-hidden="true"
    >
        <svg
            width={size}
            height={size}
            viewBox="0 0 32 32"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
        >
            <rect
                x="1"
                y="1"
                width="30"
                height="30"
                rx="6"
                fill="var(--surface-100)"
                stroke="var(--border-bright)"
                strokeWidth="1.5"
            />
            <path
                d="M9 9H23V12.2H12.6V14.4H21V17.6H12.6V19.8H23V23H9V9Z"
                fill="var(--text-primary)"
            />
            <rect x="19.5" y="14.4" width="3.5" height="3.2" fill="var(--primary)" />
        </svg>
    </span>
);

export default Logo;
