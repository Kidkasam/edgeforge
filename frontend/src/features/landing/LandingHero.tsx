import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import {
    ArrowRight, BarChart3, BookOpen, Calendar, Check, Clock,
    History, Layers, LayoutDashboard, ShieldCheck, Terminal, Upload,
} from 'lucide-react';
import Logo from '../../components/Logo';
import SplitHeading from './SplitHeading';
import { prefersReducedMotion } from './useInView';

const DAILY_BARS = [
    { x: 26.8, y: 103.4, h: 3.4, up: true },
    { x: 34.4, y: 106.8, h: 6.2, up: false },
    { x: 42.0, y: 84.0, h: 22.8, up: true },
    { x: 49.6, y: 93.3, h: 13.5, up: true },
    { x: 57.2, y: 106.8, h: 9.8, up: false },
    { x: 64.8, y: 85.4, h: 21.4, up: true },
    { x: 72.4, y: 96.2, h: 10.6, up: true },
    { x: 80.0, y: 74.0, h: 32.8, up: true },
    { x: 87.6, y: 106.8, h: 12.2, up: false },
    { x: 95.2, y: 89.2, h: 17.6, up: true },
    { x: 102.8, y: 78.6, h: 28.2, up: true },
    { x: 110.4, y: 98.1, h: 8.7, up: true },
    { x: 118.0, y: 106.8, h: 5.4, up: false },
    { x: 125.6, y: 69.5, h: 37.3, up: true },
    { x: 133.2, y: 86.2, h: 20.6, up: true },
    { x: 140.8, y: 106.8, h: 14.0, up: false },
    { x: 148.4, y: 77.2, h: 29.6, up: true },
    { x: 156.0, y: 62.0, h: 44.8, up: true },
    { x: 163.6, y: 91.5, h: 15.3, up: true },
    { x: 171.2, y: 106.8, h: 7.5, up: false },
    { x: 178.8, y: 82.0, h: 24.8, up: true },
    { x: 186.4, y: 58.2, h: 48.6, up: true },
    { x: 194.0, y: 94.0, h: 12.8, up: true },
    { x: 201.6, y: 106.8, h: 8.4, up: false },
    { x: 209.2, y: 71.0, h: 35.8, up: true },
    { x: 216.8, y: 65.4, h: 41.4, up: true },
    { x: 224.4, y: 88.2, h: 18.6, up: true },
    { x: 232.0, y: 106.8, h: 6.8, up: false },
    { x: 239.6, y: 52.0, h: 54.8, up: true },
    { x: 247.2, y: 79.6, h: 27.2, up: true },
    { x: 254.8, y: 68.4, h: 38.4, up: true },
    { x: 262.4, y: 83.4, h: 23.4, up: true },
    { x: 270.0, y: 47.0, h: 59.8, up: true },
    { x: 277.6, y: 76.0, h: 30.8, up: true },
    { x: 285.2, y: 64.0, h: 42.8, up: true },
];

function useCountUp(target: number, decimals: number, active: boolean, durationMs = 1200) {
    const [val, setVal] = useState<number>(() => (prefersReducedMotion() ? target : target * 0.837));
    const reduced = prefersReducedMotion();

    useEffect(() => {
        if (!active || reduced) return;
        const startVal = target * 0.837;
        const startAt = performance.now();
        let raf = 0;

        const tick = (now: number) => {
            const t = Math.min(1, (now - startAt) / durationMs);
            const eased = 1 - Math.pow(1 - t, 3);
            setVal(startVal + (target - startVal) * eased);
            if (t < 1) {
                raf = requestAnimationFrame(tick);
            }
        };
        raf = requestAnimationFrame(tick);
        return () => cancelAnimationFrame(raf);
    }, [active, durationMs, reduced, target]);

    const current = reduced ? target : val;
    return current.toLocaleString('en-US', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
    });
}

export default function LandingHero() {
    const heroRef = useRef<HTMLElement | null>(null);
    const spotRef = useRef<HTMLDivElement | null>(null);
    const frameRef = useRef<HTMLDivElement | null>(null);
    const floatsRef = useRef<HTMLDivElement | null>(null);
    const [mounted, setMounted] = useState(false);

    const netPnl = useCountUp(4820.50, 2, mounted);
    const winRate = useCountUp(64.20, 2, mounted);
    const avgRR = useCountUp(2.15, 2, mounted);
    const profitFactor = useCountUp(2.48, 2, mounted);
    const totalPips = useCountUp(318.4, 1, mounted);
    const bestTrade = useCountUp(1420.00, 2, mounted);
    const dailyBuffer = useCountUp(2150.00, 2, mounted);
    const maxDdBuffer = useCountUp(4620.00, 2, mounted);

    useEffect(() => {
        const id = requestAnimationFrame(() => setMounted(true));
        return () => cancelAnimationFrame(id);
    }, []);

    // Exact scroll-chase (0.38 per frame) and pointer parallax from reference/motion/README.md
    useEffect(() => {
        if (prefersReducedMotion()) return;
        const hero = heroRef.current;
        const spot = spotRef.current;
        const frame = frameRef.current;
        const floats = floatsRef.current;
        if (!hero || !spot || !frame || !floats) return;

        let targetScroll = window.scrollY;
        let easedScroll = window.scrollY;
        let targetMx = hero.clientWidth * 0.5;
        let targetMy = hero.clientHeight * 0.35;
        let easedMx = targetMx;
        let easedMy = targetMy;
        let targetRotY = 0;
        let easedRotY = 0;
        let raf = 0;

        const onScroll = () => {
            targetScroll = window.scrollY;
        };

        const onPointerMove = (e: PointerEvent) => {
            const rect = hero.getBoundingClientRect();
            targetMx = e.clientX - rect.left;
            targetMy = e.clientY - rect.top;
            const normX = (targetMx / Math.max(1, rect.width) - 0.5) * 2;
            targetRotY = normX * 2.1;
        };

        const loop = () => {
            easedScroll += (targetScroll - easedScroll) * 0.38;
            easedMx += (targetMx - easedMx) * 0.167;
            easedMy += (targetMy - easedMy) * 0.056;
            easedRotY += (targetRotY - easedRotY) * 0.12;

            spot.style.setProperty('--mx', `${easedMx.toFixed(1)}px`);
            spot.style.setProperty('--my', `${easedMy.toFixed(1)}px`);

            const progress = Math.min(1, Math.max(0, easedScroll / 520));
            const rotX = 18.67 * (1 - progress);
            const scale = 0.925 + 0.075 * progress;
            frame.style.transform = `translate3d(0, 0, 0) rotateY(${easedRotY.toFixed(3)}deg) rotateX(${rotX.toFixed(3)}deg) scale(${scale.toFixed(4)})`;

            const floatY = -Math.min(90, easedScroll * 0.18);
            const floatX = -easedRotY * 3.5;
            floats.style.transform = `translate3d(${floatX.toFixed(2)}px, ${floatY.toFixed(2)}px, 0)`;

            raf = requestAnimationFrame(loop);
        };

        window.addEventListener('scroll', onScroll, { passive: true });
        hero.addEventListener('pointermove', onPointerMove, { passive: true });
        raf = requestAnimationFrame(loop);

        return () => {
            cancelAnimationFrame(raf);
            window.removeEventListener('scroll', onScroll);
            hero.removeEventListener('pointermove', onPointerMove);
        };
    }, []);

    return (
        <header
            ref={heroRef}
            className={`ef-hero ${mounted ? 'mounted' : ''}`}
            id="top"
            aria-labelledby="hero-title"
        >
            <div className="ef-hgrid" aria-hidden="true" />
            <div ref={spotRef} className="ef-spot" aria-hidden="true" />

            {/* 4 Floating Parallax Cards mapped directly to real backend modules */}
            <div ref={floatsRef} className="ef-floats" aria-hidden="true">
                <div className="ef-fl ef-fl-1">
                    <div className="ef-fc-in" style={{ '--r': '-3deg', '--delay': '0s' } as CSSProperties}>
                        <div className="ef-fc-head">
                            <span className="ef-grade-badge">NY</span>
                            <div>
                                <div className="ef-fc-t">Prop Risk Guard</div>
                                <div className="ef-fc-k">17:00 timezone rollover</div>
                            </div>
                        </div>
                    </div>
                </div>

                <div className="ef-fl ef-fl-2">
                    <div className="ef-fc-in" style={{ '--r': '2deg', '--delay': '-3s' } as CSSProperties}>
                        <div className="ef-fc-ai-head">
                            <BarChart3 size={14} />
                            <span>Execution Insights</span>
                            <span className="ef-fc-ex">Sample</span>
                        </div>
                        <p className="ef-fc-type">
                            Mistake tags rank exact dollar loss by tag, playbook, session, and news window.
                        </p>
                    </div>
                </div>

                <div className="ef-fl ef-fl-3">
                    <div className="ef-fc-in" style={{ '--r': '3deg', '--delay': '-2s' } as CSSProperties}>
                        <div className="ef-fc-k">Risk Alert Engine</div>
                        <div className="ef-fc-big">Daily &amp; DD thresholds</div>
                        <div className="ef-fc-k">In-app + HTTPS webhook</div>
                    </div>
                </div>

                <div className="ef-fl ef-fl-4">
                    <div className="ef-fc-in" style={{ '--r': '-2deg', '--delay': '-4s' } as CSSProperties}>
                        <div className="ef-fc-k">Playbook Rules</div>
                        <div className="ef-fc-row">
                            <span className="ef-fc-check"><Check size={11} strokeWidth={3} /></span>
                            <span>Consistency target %</span>
                        </div>
                        <div className="ef-fc-row">
                            <span className="ef-fc-check"><Check size={11} strokeWidth={3} /></span>
                            <span>Minimum trading days</span>
                        </div>
                        <div className="ef-fc-row">
                            <span className="ef-fc-check"><Check size={11} strokeWidth={3} /></span>
                            <span>Max lot size cap</span>
                        </div>
                    </div>
                </div>
            </div>

            {/* Hero Copy */}
            <div className="ef-hero-copy">
                <div className="ef-hero-badge">
                    <Terminal size={13} />
                    <span>Trading Journal &amp; Prop Risk Engine</span>
                </div>

                <SplitHeading
                    as="h1"
                    id="hero-title"
                    text="Track Every Rule. Keep Your Edge."
                    className="ef-hero-title"
                    immediate={mounted}
                />

                <p className="ef-hero-sub">
                    Log executions with decimal precision, monitor timezone-aware prop-firm drawdown limits, import broker statements, and audit every mistake in dollars.
                </p>

                <div className="ef-hero-ctas">
                    <Link to="/register" className="ef-btn ef-btn-white ef-shine">
                        Get started <ArrowRight size={16} />
                    </Link>
                    <Link to="/login" className="ef-btn ef-btn-hero-ghost">
                        Sign in
                    </Link>
                </div>

                <p className="ef-hero-proof">
                    <ShieldCheck size={15} />
                    <span>Read-only journaling. Per-user isolation. Multi-account ready.</span>
                </p>
            </div>

            {/* 3D Perspective Dashboard Preview Frame reflecting actual EdgeForge routes & metrics */}
            <div className="ef-dev-wrap">
                <div ref={frameRef} className="ef-frame">
                    <div
                        className="ef-device"
                        role="img"
                        aria-label="Sample preview of the EdgeForge dashboard showing Net PnL, Win Rate, Avg R:R, Profit Factor, Total Pips, Daily Loss Buffer, and equity charts"
                    >
                        <div className="ef-dbar">
                            <span className="ef-durl">Sample workspace preview</span>
                        </div>

                        <div className="ef-ud">
                            <aside className="ef-ud-side">
                                <div className="ef-ud-brand">
                                    <Logo size={22} />
                                    <span>EdgeForge</span>
                                </div>
                                <span className="ef-ud-cta"><Upload size={13} /> Import CSV</span>
                                <span className="ef-ud-conn"><ShieldCheck size={13} /> Prop Risk Guard</span>
                                <div className="ef-ud-navs">
                                    <span className="ef-ud-nav on"><LayoutDashboard size={13} /> Dashboard</span>
                                    <span className="ef-ud-nav"><Calendar size={13} /> Prop Calendar</span>
                                    <span className="ef-ud-nav"><History size={13} /> Trade Journal</span>
                                    <span className="ef-ud-nav"><BarChart3 size={13} /> Analytics</span>
                                    <span className="ef-ud-nav"><Layers size={13} /> Playbooks</span>
                                    <span className="ef-ud-nav"><BookOpen size={13} /> Notebook</span>
                                </div>
                            </aside>

                            <div className="ef-ud-main">
                                <div className="ef-ud-top">
                                    <div className="ef-ud-filters">
                                        <span className="ef-ud-chip">Account Filter</span>
                                        <span className="ef-ud-chip">Rollover: 17:00 NY</span>
                                    </div>
                                    <div className="ef-ud-user">
                                        <span className="ef-ud-av">EF</span>
                                        <span>Sample Data</span>
                                    </div>
                                </div>

                                <div className="ef-ud-tabs">
                                    <span className="on">Overview</span>
                                    <span>Prop Risk</span>
                                    <span>Analytics</span>
                                    <span>Calendar</span>
                                    <em>Streak: <b>3W</b></em>
                                </div>

                                <div className="ef-ud-grid">
                                    <div className="ef-ud-m">
                                        <div>
                                            <div className="ef-ud-k">Net PnL</div>
                                            <div className="ef-ud-v up">${netPnl}</div>
                                        </div>
                                    </div>
                                    <div className="ef-ud-m">
                                        <div>
                                            <div className="ef-ud-k">Win Rate</div>
                                            <div className="ef-ud-v">{winRate}%</div>
                                        </div>
                                        <svg width="52" height="32" viewBox="0 0 64 40" aria-hidden="true">
                                            <path d="M8 34a24 24 0 0 1 48 0" fill="none" stroke="var(--danger)" strokeWidth="6" strokeLinecap="round" />
                                            <path d="M22 14a24 24 0 0 1 34 20" fill="none" stroke="var(--success)" strokeWidth="6" strokeLinecap="round" />
                                        </svg>
                                    </div>
                                    <div className="ef-ud-m">
                                        <div>
                                            <div className="ef-ud-k">Avg R:R</div>
                                            <div className="ef-ud-v">{avgRR}</div>
                                        </div>
                                        <svg width="30" height="30" viewBox="0 0 36 36" aria-hidden="true">
                                            <circle cx="18" cy="18" r="13" fill="none" stroke="var(--danger)" strokeWidth="4" />
                                            <circle cx="18" cy="18" r="13" fill="none" stroke="var(--success)" strokeWidth="4" strokeDasharray="57 82" transform="rotate(-90 18 18)" />
                                        </svg>
                                    </div>
                                    <div className="ef-ud-m">
                                        <div>
                                            <div className="ef-ud-k">Profit Factor</div>
                                            <div className="ef-ud-v">{profitFactor}</div>
                                        </div>
                                    </div>
                                    <div className="ef-ud-m">
                                        <div>
                                            <div className="ef-ud-k">Total Pips</div>
                                            <div className="ef-ud-v">+{totalPips}</div>
                                        </div>
                                    </div>
                                    <div className="ef-ud-m">
                                        <div>
                                            <div className="ef-ud-k">Avg Hold Time</div>
                                            <div className="ef-ud-v" style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 15 }}>
                                                <Clock size={13} /> 2h 18m
                                            </div>
                                        </div>
                                    </div>
                                    <div className="ef-ud-m">
                                        <div>
                                            <div className="ef-ud-k">Daily Loss Buffer</div>
                                            <div className="ef-ud-v up">${dailyBuffer}</div>
                                        </div>
                                    </div>
                                    <div className="ef-ud-m">
                                        <div>
                                            <div className="ef-ud-k">Max DD Buffer</div>
                                            <div className="ef-ud-v up">${maxDdBuffer}</div>
                                        </div>
                                    </div>
                                    <div className="ef-ud-m">
                                        <div>
                                            <div className="ef-ud-k">Best Trade</div>
                                            <div className="ef-ud-v up">+${bestTrade}</div>
                                        </div>
                                    </div>
                                </div>

                                <div className="ef-ud-charts">
                                    <div className="ef-ud-c">
                                        <div className="ef-ud-ch">
                                            <span>Equity Curve</span>
                                            <span>Cumulative</span>
                                        </div>
                                        <svg className="ef-ud-svg" viewBox="0 0 300 130" aria-hidden="true">
                                            <defs>
                                                <linearGradient id="ef-bal-grad" x1="0" y1="0" x2="0" y2="1">
                                                    <stop offset="0" stopColor="var(--primary)" stopOpacity="0.45" />
                                                    <stop offset="1" stopColor="var(--primary)" stopOpacity="0.02" />
                                                </linearGradient>
                                            </defs>
                                            <path className="ef-ud-area" d="M8 92 L40 86 L72 90 L108 74 L144 78 L180 62 L212 52 L248 38 L292 26 L292 128 L8 128 Z" fill="url(#ef-bal-grad)" />
                                            <path className="ef-ud-line" pathLength={1} d="M8 92 L40 86 L72 90 L108 74 L144 78 L180 62 L212 52 L248 38 L292 26" fill="none" stroke="var(--primary-light)" strokeWidth="2.2" />
                                        </svg>
                                    </div>

                                    <div className="ef-ud-c">
                                        <div className="ef-ud-ch">
                                            <span>What-If Comparison</span>
                                            <span style={{ color: 'var(--success)' }}>Simulated</span>
                                        </div>
                                        <svg className="ef-ud-svg" viewBox="0 0 300 130" aria-hidden="true">
                                            <defs>
                                                <linearGradient id="ef-fin-grad" x1="0" y1="0" x2="0" y2="1">
                                                    <stop offset="0" stopColor="var(--success)" stopOpacity="0.42" />
                                                    <stop offset="1" stopColor="var(--success)" stopOpacity="0.02" />
                                                </linearGradient>
                                            </defs>
                                            <line x1="8" x2="292" y1="92" y2="92" stroke="var(--border-bright)" strokeDasharray="4 4" />
                                            <path className="ef-ud-area" d="M8 96 L42 104 L76 88 L112 94 L148 76 L184 68 L220 46 L256 38 L292 22 L292 128 L8 128 Z" fill="url(#ef-fin-grad)" />
                                            <path className="ef-ud-line" pathLength={1} d="M8 96 L42 104 L76 88 L112 94 L148 76 L184 68 L220 46 L256 38 L292 22" fill="none" stroke="var(--success)" strokeWidth="2.2" />
                                        </svg>
                                    </div>

                                    <div className="ef-ud-c">
                                        <div className="ef-ud-ch">
                                            <span>Daily PnL</span>
                                            <span>Session bars</span>
                                        </div>
                                        <svg className="ef-ud-svg" viewBox="0 0 300 130" aria-hidden="true">
                                            {DAILY_BARS.map((bar, idx) => (
                                                <rect
                                                    key={idx}
                                                    className="ef-ud-bar"
                                                    style={{ '--i': idx } as CSSProperties}
                                                    x={bar.x}
                                                    y={bar.y}
                                                    width="4.8"
                                                    height={bar.h}
                                                    rx="1"
                                                    fill={bar.up ? 'var(--success)' : 'var(--danger)'}
                                                />
                                            ))}
                                        </svg>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </header>
    );
}
