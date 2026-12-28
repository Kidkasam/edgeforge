import type { CSSProperties } from 'react';
import { useInView } from './useInView';

interface SplitHeadingProps {
    text: string;
    as?: 'h1' | 'h2';
    id?: string;
    dimPrefix?: string;
    className?: string;
    immediate?: boolean;
}

export default function SplitHeading({
    text,
    as = 'h2',
    id,
    dimPrefix,
    className = 'ef-h2',
    immediate = false,
}: SplitHeadingProps) {
    const { ref, inView } = useInView<HTMLHeadingElement>(0.15);
    const active = immediate || inView;
    const words = text.split(/\s+/).filter(Boolean);
    const Tag = as;

    return (
        <Tag
            ref={ref}
            id={id}
            aria-label={dimPrefix ? `${dimPrefix} ${text}` : text}
            className={`ef-split ${className} ${active ? 'in' : ''}`}
        >
            {dimPrefix && <span className="dim">{dimPrefix}</span>}
            {words.map((word, idx) => (
                <span className="w" aria-hidden="true" key={`${word}-${idx}`}>
                    <span className="wi" style={{ '--wi': idx } as CSSProperties}>
                        {word}
                    </span>
                </span>
            ))}
        </Tag>
    );
}
