import { useEffect, useRef, useState } from 'react';

export function prefersReducedMotion(): boolean {
    if (typeof window === 'undefined' || !window.matchMedia) return false;
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

export function useInView<T extends HTMLElement>(threshold = 0.16) {
    const ref = useRef<T | null>(null);
    const [inView, setInView] = useState<boolean>(
        () => prefersReducedMotion() || typeof IntersectionObserver === 'undefined',
    );

    useEffect(() => {
        if (inView) return;
        const el = ref.current;
        if (!el || typeof IntersectionObserver === 'undefined') return;
        const obs = new IntersectionObserver(
            (entries) => {
                if (entries.some((entry) => entry.isIntersecting)) {
                    setInView(true);
                    obs.disconnect();
                }
            },
            { threshold, rootMargin: '0px 0px -40px 0px' },
        );
        obs.observe(el);
        return () => obs.disconnect();
    }, [inView, threshold]);

    return { ref, inView };
}
