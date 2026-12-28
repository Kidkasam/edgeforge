import { useEffect, useRef, type CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { BarChart3, Check, Shield } from 'lucide-react';
import SplitHeading from './SplitHeading';
import { prefersReducedMotion, useInView } from './useInView';

// Exact formats supported by trades/services/csv_importer.py and BrokerWebhookIngestView
const SUPPORTED_FORMATS = [
    { mono: 'M4', name: 'MetaTrader 4' },
    { mono: 'M5', name: 'MetaTrader 5' },
    { mono: 'cT', name: 'cTrader' },
    { mono: 'TV', name: 'TradingView CSV' },
    { mono: 'CS', name: 'Generic CSV' },
    { mono: 'TS', name: 'TSV / Semicolon' },
    { mono: 'HT', name: 'MT4/MT5 HTML' },
    { mono: 'WH', name: 'Webhook Sync Key' },
];

export function BrokerMarquee() {
    const items = [...SUPPORTED_FORMATS, ...SUPPORTED_FORMATS, ...SUPPORTED_FORMATS];
    return (
        <section className="ef-logos-sec" aria-label="Supported import formats and webhook ingestion">
            <div className="ef-wrap">
                <p className="ef-logos-title">Supported statement formats &amp; ingest API</p>
            </div>
            <div className="ef-marquee">
                <div className="ef-logo-track">
                    {items.map((b, idx) => (
                        <span className="ef-lg-item" key={`${b.name}-${idx}`}>
                            <span className="ef-lg-mono">{b.mono}</span>
                            <span>{b.name}</span>
                        </span>
                    ))}
                </div>
            </div>
            <div className="ef-wrap" style={{ marginTop: 22 }}>
                <Link to="/import" className="ef-btn ef-btn-soft ef-btn-sm">
                    Open Statement Importer
                </Link>
            </div>
        </section>
    );
}

export function RealRiskAndInsights() {
    const { ref, inView } = useInView<HTMLDivElement>(0.06);
    const play = inView ? 'play' : '';

    return (
        <section className="ef-section" id="capabilities" aria-labelledby="cap-title">
            <div className="ef-wrap">
                <div className="ef-center">
                    <span className="ef-tag">Core engine</span>
                    <SplitHeading id="cap-title" text="Built around real trading rules." />
                    <p className="ef-sub">
                        Every metric on EdgeForge runs directly on PostgreSQL/SQL decimal fields, timezone-aware rollover logic, and explicit per-trade formulas.
                    </p>
                </div>

                <div ref={ref} className="ef-sus-grid" id="susGrid">
                    <article className={`ef-sus ${play}`} style={{ '--c': 0 } as CSSProperties}>
                        <h3>Timezone daily loss</h3>
                        <p>Daily drawdown resets on your profile timezone and rollover hour (e.g. 17:00 America/New_York), never blind UTC midnight.</p>
                        <div className="ef-sus-vis" aria-hidden="true">
                            <svg viewBox="0 0 300 150" preserveAspectRatio="none">
                                <polyline
                                    className="draw"
                                    pathLength={1}
                                    points="0,40 60,48 110,44 150,110 210,112 290,118"
                                    fill="none"
                                    stroke="var(--danger)"
                                    strokeWidth="3"
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                    vectorEffect="non-scaling-stroke"
                                />
                            </svg>
                            <span className="ef-rv-mark" style={{ left: '58%', '--d': '0.96s' } as CSSProperties} />
                            <span className="ef-rv-mark" style={{ left: '70%', '--d': '1.11s' } as CSSProperties} />
                            <span className="ef-rv-mark" style={{ left: '82%', '--d': '1.26s' } as CSSProperties} />
                            <span className="ef-rv-mark" style={{ left: '94%', '--d': '1.41s' } as CSSProperties} />
                        </div>
                    </article>

                    <article className={`ef-sus ${play}`} style={{ '--c': 1 } as CSSProperties}>
                        <h3>Consistency &amp; lot limits</h3>
                        <p>Track best-day percentage against consistency targets, minimum trading days completed, and max lot size breaches per account.</p>
                        <div className="ef-sus-vis" aria-hidden="true">
                            <svg viewBox="0 0 300 150" preserveAspectRatio="none">
                                {[30, 58, 42, 74, 36, 82, 48, 66, 38, 70, 52].map((h, i) => (
                                    <rect
                                        key={i}
                                        className="grow"
                                        style={{ '--d': i * 0.14 } as CSSProperties}
                                        x={8 + i * 26.5}
                                        y={150 - h}
                                        width="16"
                                        height={h}
                                        rx="3"
                                        fill={i === 5 ? 'var(--warning)' : 'var(--primary)'}
                                    />
                                ))}
                            </svg>
                        </div>
                    </article>

                    <article className={`ef-sus ${play}`} style={{ '--c': 2 } as CSSProperties}>
                        <h3>Mistake cost ranking</h3>
                        <p>Attach custom MistakeTag records to any trade and rank total net PnL impact and loss cost across your filtered account history.</p>
                        <div className="ef-sus-vis" aria-hidden="true">
                            <svg viewBox="0 0 300 150" preserveAspectRatio="none">
                                <rect className="grow" style={{ '--d': 0.2 } as CSSProperties} x="20" y="120" width="44" height="30" rx="3" fill="var(--warning)" />
                                <rect className="grow" style={{ '--d': 0.55 } as CSSProperties} x="90" y="95" width="44" height="55" rx="3" fill="var(--warning)" />
                                <rect className="grow" style={{ '--d': 0.9 } as CSSProperties} x="160" y="60" width="44" height="90" rx="3" fill="var(--danger)" />
                                <rect className="grow" style={{ '--d': 1.25 } as CSSProperties} x="230" y="16" width="44" height="134" rx="3" fill="var(--danger)" />
                            </svg>
                        </div>
                    </article>

                    <article className={`ef-sus ${play}`} style={{ '--c': 3 } as CSSProperties}>
                        <h3>Trailing &amp; static drawdown</h3>
                        <p>Evaluate both trailing high-water drawdown and static balance floors using SQL-backed equity windows for fast dashboard loads.</p>
                        <div className="ef-sus-vis" aria-hidden="true">
                            <svg viewBox="0 0 300 150" preserveAspectRatio="none">
                                <polygon className="hl-area" points="40,40 80,52 120,48 160,70 200,66 240,92 300,122 300,40" fill="var(--danger)" />
                                <line x1="0" y1="40" x2="300" y2="40" stroke="var(--text-muted)" strokeWidth="1.5" strokeDasharray="6 6" vectorEffect="non-scaling-stroke" />
                                <polyline
                                    className="draw"
                                    pathLength={1}
                                    points="0,34 40,40 80,52 120,48 160,70 200,66 240,92 300,122"
                                    fill="none"
                                    stroke="var(--danger)"
                                    strokeWidth="3"
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                    vectorEffect="non-scaling-stroke"
                                />
                            </svg>
                        </div>
                    </article>

                    <article className={`ef-sus ${play}`} style={{ '--c': 4 } as CSSProperties}>
                        <h3>MAE, MFE &amp; Realized R</h3>
                        <p>Directional SL/TP validation, explicit quote-to-account FX conversion for JPY crosses, MAE/MFE pips, and hold duration math.</p>
                        <div className="ef-sus-vis" aria-hidden="true">
                            <svg viewBox="0 0 300 150" preserveAspectRatio="none">
                                <defs>
                                    <linearGradient id="ef-wl-grad" x1="0" y1="0" x2="1" y2="0">
                                        <stop offset="0.45" stopColor="var(--success)" />
                                        <stop offset="0.72" stopColor="var(--danger)" />
                                    </linearGradient>
                                </defs>
                                <line x1="0" y1="90" x2="300" y2="90" stroke="var(--text-muted)" strokeWidth="1" strokeDasharray="3 5" vectorEffect="non-scaling-stroke" />
                                <polyline
                                    className="draw"
                                    pathLength={1}
                                    points="0,90 40,70 80,50 120,22 150,30 190,58 230,84 260,108 300,126"
                                    fill="none"
                                    stroke="url(#ef-wl-grad)"
                                    strokeWidth="3"
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                    vectorEffect="non-scaling-stroke"
                                />
                            </svg>
                        </div>
                    </article>

                    <article className={`ef-sus ${play}`} style={{ '--c': 5 } as CSSProperties}>
                        <div className="ef-fl-head">
                            <span>Audit checks included</span>
                            <span className="ef-fl-count">8 checks</span>
                        </div>
                        <h3>Execution integrity checks.</h3>
                        <ul className="ef-fl-list" aria-label="Backend execution audit checks">
                            {[
                                { n: 1, w: '82%' },
                                { n: 2, w: '68%' },
                                { n: 3, w: '76%' },
                                { n: 4, w: '60%' },
                                { n: 5, w: '72%' },
                            ].map((item, i) => (
                                <li key={item.n} style={{ '--i': i } as CSSProperties}>
                                    <span className="ef-fl-n">{item.n}</span>
                                    <span className="ef-fl-bar" style={{ width: item.w }} />
                                    <Shield size={12} style={{ marginLeft: 'auto' }} />
                                </li>
                            ))}
                        </ul>
                        <p>Directional SL/TP, quote FX rates, partial execution legs, rule adherence scores, and EconomicEvent news windows.</p>
                    </article>
                </div>
            </div>
        </section>
    );
}

export function HowItWorks() {
    const { ref, inView } = useInView<HTMLOListElement>(0.15);
    const play = inView ? 'play' : '';

    return (
        <section id="how" className="ef-section" aria-labelledby="how-title">
            <div className="ef-wrap">
                <div className="ef-center">
                    <span className="ef-tag">How it works</span>
                    <SplitHeading id="how-title" text="Import. Compute. Audit." />
                    <p className="ef-sub">Three steps mapped straight to the EdgeForge REST API.</p>
                </div>

                <ol ref={ref} className="ef-h3-grid">
                    <li className={`ef-h3c ${play}`}>
                        <div className="ef-h3-vis" aria-hidden="true">
                            <div className="ef-v1">
                                {[
                                    { bg: '#4f46e5', fg: '#ffffff', code: 'M5', name: 'MT4 / MT5 CSV or HTML', trades: 'Preset map' },
                                    { bg: '#e11d48', fg: '#ffffff', code: 'cT', name: 'cTrader / TradingView', trades: 'Dry-run preview' },
                                    { bg: '#0891b2', fg: '#ffffff', code: 'WH', name: 'Webhook Sync Key', trades: 'X-EdgeForge-Sync-Key' },
                                ].map((row, idx) => (
                                    <div className="ef-v1-row" style={{ '--i': idx } as CSSProperties} key={row.code}>
                                        <span className="ef-v1-lg" style={{ background: row.bg, color: row.fg }}>{row.code}</span>
                                        <span className="ef-v1-name">
                                            {row.name}
                                            <small>{row.trades}</small>
                                        </span>
                                        <span className="ef-v1-ok"><Check size={11} strokeWidth={3} /> Ready</span>
                                    </div>
                                ))}
                            </div>
                        </div>
                        <div className="ef-h3-txt">
                            <span className="ef-h3-n">1</span>
                            <h3>Import or push trades.</h3>
                            <p>Preview CSV/TSV/HTML statements with duplicate detection and batch rollback, or ingest via SHA-256 sync keys.</p>
                        </div>
                    </li>

                    <li className={`ef-h3c ${play}`}>
                        <div className="ef-h3-vis" aria-hidden="true">
                            <div className="ef-v2">
                                <span className="ef-ai-scan" />
                                <div className="ef-v2-ring">
                                    <svg viewBox="0 0 120 120">
                                        <circle cx="60" cy="60" r="50" fill="none" stroke="var(--surface-300)" strokeWidth="10" />
                                        <circle
                                            className="ef-v2-fg"
                                            cx="60"
                                            cy="60"
                                            r="50"
                                            fill="none"
                                            stroke="var(--primary)"
                                            strokeWidth="10"
                                            strokeLinecap="round"
                                            pathLength={1}
                                            transform="rotate(-90 60 60)"
                                        />
                                    </svg>
                                    <div className="ef-v2-txt">
                                        <b>Decimal</b>
                                        <span>precision</span>
                                    </div>
                                </div>
                                <ul className="ef-v2-list">
                                    {['Weighted fills', 'SL/TP direction', 'FX quote rates', 'MAE / MFE pips'].map((label, i) => (
                                        <li key={label} style={{ '--i': i } as CSSProperties}>
                                            <span className="ef-v2-tick"><Check size={10} strokeWidth={3} /></span>
                                            {label}
                                        </li>
                                    ))}
                                </ul>
                            </div>
                        </div>
                        <div className="ef-h3-txt">
                            <span className="ef-h3-n">2</span>
                            <h3>Compute exact metrics.</h3>
                            <p>Decimal columns prevent float drift across balances, commissions, swaps, partial execution legs, and prop limits.</p>
                        </div>
                    </li>

                    <li className={`ef-h3c ${play}`}>
                        <div className="ef-h3-vis" aria-hidden="true">
                            <div className="ef-v3">
                                <div className="ef-ai-insight">
                                    <BarChart3 size={14} style={{ color: 'var(--primary-light)', flexShrink: 0 }} />
                                    <span><b>Execution Insights:</b> Breakdown by tag, session &amp; news.</span>
                                </div>
                                {[
                                    { label: 'Mistake Cost', amt: 'Ranked $', pct: '82%', color: 'var(--danger)' },
                                    { label: 'Playbook Adherence', amt: 'Score %', pct: '64%', color: 'var(--primary-light)' },
                                    { label: 'What-If Simulator', amt: 'Delta $', pct: '48%', color: 'var(--success)' },
                                ].map((item, i) => (
                                    <div className="ef-v3-row" style={{ '--i': i } as CSSProperties} key={item.label}>
                                        <div className="ef-drow">
                                            <b>{item.label}</b>
                                            <b className="font-tabular" style={{ color: 'var(--text-secondary)' }}>{item.amt}</b>
                                        </div>
                                        <div className="ef-v3-bar">
                                            <i style={{ width: item.pct, background: item.color }} />
                                        </div>
                                    </div>
                                ))}
                                <span className="ef-v3-total">Exported via OpenAPI 3.1 /api/v1/</span>
                            </div>
                        </div>
                        <div className="ef-h3-txt">
                            <span className="ef-h3-n">3</span>
                            <h3>Audit &amp; simulate.</h3>
                            <p>Inspect hour, weekday, hold-duration, playbook adherence, and run What-If curve simulations directly against your logged history.</p>
                        </div>
                    </li>
                </ol>

                <p className="ef-fine" style={{ marginTop: 28 }}>
                    Jump to <Link to="/analytics" className="ef-link-accent">Execution Analytics</Link> or configure setups in <Link to="/playbooks" className="ef-link-accent">Playbooks &amp; Mistake Tags</Link>.
                </p>
            </div>
        </section>
    );
}

const CAL_DAYS: Array<{ n: number; cls: 'off' | 'g' | 'r' }> = [
    { n: 1, cls: 'off' }, { n: 2, cls: 'g' }, { n: 3, cls: 'r' }, { n: 4, cls: 'g' }, { n: 5, cls: 'g' }, { n: 6, cls: 'off' }, { n: 7, cls: 'off' },
    { n: 8, cls: 'g' }, { n: 9, cls: 'r' }, { n: 10, cls: 'g' }, { n: 11, cls: 'g' }, { n: 12, cls: 'r' }, { n: 13, cls: 'off' }, { n: 14, cls: 'off' },
    { n: 15, cls: 'g' }, { n: 16, cls: 'g' }, { n: 17, cls: 'r' }, { n: 18, cls: 'g' }, { n: 19, cls: 'g' }, { n: 20, cls: 'off' }, { n: 21, cls: 'off' },
    { n: 22, cls: 'r' }, { n: 23, cls: 'g' }, { n: 24, cls: 'g' }, { n: 25, cls: 'r' }, { n: 26, cls: 'g' }, { n: 27, cls: 'off' }, { n: 28, cls: 'off' },
];

export function HorizontalShowcase() {
    const pinRef = useRef<HTMLDivElement | null>(null);
    const trackRef = useRef<HTMLDivElement | null>(null);
    const { ref: headRef, inView: playCards } = useInView<HTMLDivElement>(0.1);

    // Scroll-pinned horizontal track driven by 0.38 scroll-chase easing from reference/motion/README.md
    useEffect(() => {
        if (prefersReducedMotion()) return;
        const pin = pinRef.current;
        const track = trackRef.current;
        if (!pin || !track) return;

        let easedX = 0;
        let raf = 0;

        const loop = () => {
            if (window.innerWidth > 960) {
                const rect = pin.getBoundingClientRect();
                const scrollable = Math.max(1, pin.offsetHeight - window.innerHeight);
                const progress = Math.min(1, Math.max(0, -rect.top / scrollable));
                const maxShift = Math.max(0, track.scrollWidth - window.innerWidth + 80);
                const targetX = -progress * maxShift;
                easedX += (targetX - easedX) * 0.38;
                track.style.transform = `translate3d(${easedX.toFixed(2)}px, 0, 0)`;
            } else {
                track.style.transform = '';
                easedX = 0;
            }
            raf = requestAnimationFrame(loop);
        };

        raf = requestAnimationFrame(loop);
        return () => cancelAnimationFrame(raf);
    }, []);

    const play = playCards ? 'play' : '';

    return (
        <div ref={pinRef} className="ef-hs-pin" id="hs">
            <section className="ef-hs-sticky" aria-labelledby="hs-title">
                <div ref={headRef} className="ef-wrap ef-hs-head">
                    <span className="ef-tag">End-to-end workflow</span>
                    <SplitHeading id="hs-title" dimPrefix="Log once." text="Audit every angle." />
                </div>

                <div className="ef-hs-wrap" id="hsWrap">
                    <div ref={trackRef} className="ef-hs-track" id="hsTrack">
                        <article className={`ef-hc ${play}`}>
                            <h3>Playbook checklists.</h3>
                            <p>Define market conditions and entry rules per strategy, then score adherence on every trade.</p>
                            <div className="ef-hc-vis" aria-hidden="true">
                                <div className="ef-ck">
                                    <div className="ef-ck-row ef-ck-mood">
                                        <span>Strategy check</span>
                                        <span className="ef-moods">
                                            <span className="ef-mood">Rules</span>
                                            <span className="ef-mood pick">Verified</span>
                                            <span className="ef-mood">Score</span>
                                        </span>
                                    </div>
                                    {['Session alignment confirmed', 'Stop loss below structure', 'Risk within account rule'].map((rule, idx) => (
                                        <div className="ef-ck-row" key={rule}>
                                            <span className="ef-ck-box" style={{ '--d': 0.5 + idx * 0.45 } as CSSProperties}>
                                                <Check size={12} strokeWidth={3.2} />
                                            </span>
                                            <span>{rule}</span>
                                        </div>
                                    ))}
                                </div>
                            </div>
                        </article>

                        <article className={`ef-hc ${play}`}>
                            <h3>Risk alerts &amp; webhooks.</h3>
                            <p>Deduplicated AlertNotification records fired on trade writes, plus SSRF-safe HTTPS webhook dispatch.</p>
                            <div className="ef-hc-vis" aria-hidden="true">
                                <div className="ef-notes">
                                    {[
                                        { when: 'Rule check', title: 'Daily loss buffer alert', body: 'Triggered inside your account timezone session.' },
                                        { when: 'Rule check', title: 'Max drawdown guard', body: 'Tracks both trailing and static account limits.' },
                                        { when: 'Rule check', title: 'Max lot limit check', body: 'Flags oversized positions automatically on save.' },
                                    ].map((n, i) => (
                                        <div className="ef-note" style={{ '--d': i } as CSSProperties} key={n.title}>
                                            <div className="ef-note-top">
                                                <span>AlertNotification</span>
                                                <span>{n.when}</span>
                                            </div>
                                            <b>{n.title}</b>
                                            <span className="t">{n.body}</span>
                                        </div>
                                    ))}
                                </div>
                            </div>
                        </article>

                        <article className={`ef-hc ${play}`}>
                            <h3>Partial execution legs.</h3>
                            <p>Record scale-ins and partial exits; weighted average prices, lots, and commissions recalculate automatically.</p>
                            <div className="ef-hc-vis" aria-hidden="true">
                                <div className="ef-bars">
                                    {[
                                        { h: '82%', c: 'var(--primary)' },
                                        { h: '64%', c: 'var(--primary-light)' },
                                        { h: '50%', c: 'var(--accent)' },
                                        { h: '36%', c: 'var(--success)' },
                                        { h: '22%', c: 'var(--success)' },
                                        { h: '14%', c: 'var(--success)' },
                                    ].map((bar, i) => (
                                        <i key={i} style={{ '--h': bar.h, '--c': bar.c } as CSSProperties} />
                                    ))}
                                </div>
                                <div className="ef-bars-lab">
                                    <span>Weighted leg allocation</span>
                                    <b>Auto-recomputed</b>
                                </div>
                            </div>
                        </article>

                        <article className={`ef-hc ${play}`}>
                            <h3>Prop trading calendar.</h3>
                            <p>Daily green/red session grid aggregated in SQL per account, timezone, and monthly view.</p>
                            <div className="ef-hc-vis" aria-hidden="true">
                                <div className="ef-cal-tag">
                                    <span>CalendarSummaryView</span>
                                    <b>Per month</b>
                                </div>
                                <div className="ef-cal">
                                    {CAL_DAYS.map((day, idx) => (
                                        <i key={day.n} className={day.cls} style={{ '--d': idx } as CSSProperties}>
                                            {day.n}
                                        </i>
                                    ))}
                                </div>
                            </div>
                        </article>

                        <article className={`ef-hc ${play}`}>
                            <h3>What-If simulator.</h3>
                            <p>Exclude specific mistake tags, sessions, or symbols and compare actual vs simulated equity curves.</p>
                            <div className="ef-hc-vis" aria-hidden="true">
                                <div className="ef-wi-tag">
                                    <span>WhatIfSimulatorView</span>
                                    <b>Actual vs Simulated</b>
                                </div>
                                <svg className="ef-wi-svg" viewBox="0 0 400 180" preserveAspectRatio="none">
                                    <polyline
                                        className="draw"
                                        pathLength={1}
                                        points="0,155 40,145 80,152 120,126 160,136 200,110 240,124 280,104 320,114 360,96 400,102"
                                        fill="none"
                                        stroke="var(--text-muted)"
                                        strokeWidth="2.5"
                                        strokeLinejoin="round"
                                        vectorEffect="non-scaling-stroke"
                                    />
                                    <polyline
                                        className="draw b"
                                        pathLength={1}
                                        points="0,155 40,142 80,144 120,114 160,116 200,88 240,92 280,64 320,68 360,40 400,28"
                                        fill="none"
                                        stroke="var(--success)"
                                        strokeWidth="3.2"
                                        strokeLinejoin="round"
                                        vectorEffect="non-scaling-stroke"
                                    />
                                </svg>
                            </div>
                        </article>
                    </div>
                </div>

                <p className="ef-wrap ef-fine">
                    Simulations analyze historical logged trades only. They are not forecasts or financial advice.
                </p>
            </section>
        </div>
    );
}
