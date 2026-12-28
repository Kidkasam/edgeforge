import type { CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Check, Plus, ShieldCheck, Upload, X } from 'lucide-react';
import Logo from '../../components/Logo';
import SplitHeading from './SplitHeading';
import { useInView } from './useInView';

const REPLAY_CANDLES = [
    { x: 20, y1: 208, y2: 226, y: 214, h: 6, up: true },
    { x: 48, y1: 193, y2: 225, y: 206, h: 8, up: true },
    { x: 76, y1: 197, y2: 219, y: 206, h: 6, up: false },
    { x: 104, y1: 188, y2: 224, y: 204, h: 8, up: true },
    { x: 132, y1: 192, y2: 218, y: 204, h: 6, up: false },
    { x: 160, y1: 198, y2: 223, y: 206, h: 4, up: true },
    { x: 188, y1: 185, y2: 215, y: 200, h: 6, up: true },
    { x: 216, y1: 181, y2: 214, y: 192, h: 8, up: true },
    { x: 244, y1: 177, y2: 202, y: 184, h: 8, up: true },
    { x: 272, y1: 162, y2: 190, y: 176, h: 8, up: true },
    { x: 300, y1: 156, y2: 187, y: 166, h: 10, up: true },
    { x: 328, y1: 152, y2: 173, y: 158, h: 8, up: true },
    { x: 356, y1: 137, y2: 170, y: 150, h: 8, up: true },
    { x: 384, y1: 133, y2: 158, y: 142, h: 8, up: true },
    { x: 412, y1: 118, y2: 155, y: 134, h: 8, up: true },
    { x: 440, y1: 114, y2: 143, y: 126, h: 8, up: true },
    { x: 468, y1: 110, y2: 140, y: 118, h: 8, up: true },
    { x: 496, y1: 95, y2: 128, y: 110, h: 8, up: true },
    { x: 524, y1: 93, y2: 116, y: 104, h: 6, up: true },
    { x: 552, y1: 91, y2: 115, y: 98, h: 6, up: true },
    { x: 580, y1: 84, y2: 115, y: 98, h: 10, up: false },
    { x: 608, y1: 98, y2: 128, y: 108, h: 8, up: false },
];

const FAQS = [
    {
        q: 'Can EdgeForge place trades on my broker account?',
        a: 'No. EdgeForge is strictly read-only journaling and risk analytics. It never executes orders, holds funds, or requests trading permissions.',
    },
    {
        q: 'Which statement formats can I import?',
        a: 'The importer supports CSV, TSV, semicolon-delimited files, and MT4/MT5 HTML tables with presets for MetaTrader 4/5, cTrader, TradingView, and generic custom columns—complete with dry-run preview, duplicate checks, and batch rollback.',
    },
    {
        q: 'How can I automate trade ingestion without giving broker credentials?',
        a: 'Create a BrokerSyncKey inside your workspace. EdgeForge stores only its SHA-256 hash and accepts trade payloads authenticated with the X-EdgeForge-Sync-Key header.',
    },
    {
        q: 'How does Prop Risk Guard calculate daily loss resets?',
        a: 'Daily drawdown limits evaluate against your UserProfile timezone and rollover hour (for example 17:00 America/New_York), alongside trailing or static max drawdown, consistency percentage, minimum trading days, and max lot limits.',
    },
    {
        q: 'Can I share performance without exposing dollar PnL?',
        a: 'Yes. Public share links let you toggle dollar-amount redaction so viewers see win rate, profit factor, R-multiples, and cumulative R curves only.',
    },
];

export function BentoFeatures() {
    const { ref, inView } = useInView<HTMLDivElement>(0.08);
    const play = inView ? 'play' : '';

    return (
        <section id="features" className="ef-section" aria-labelledby="more-title">
            <div className="ef-wrap">
                <div>
                    <span className="ef-tag">Implemented modules</span>
                    <SplitHeading id="more-title" text="Everything your backend powers." />
                </div>

                <div ref={ref} className="ef-bento">
                    <article className={`ef-bt s4r2 ${play}`} style={{ '--c': 0 } as CSSProperties}>
                        <h3 className="ef-bt-title">OHLC Trade Replay</h3>
                        <p className="ef-bt-body">
                            Attach OHLC JSON candles to any trade and inspect entry, exit, stop, and take-profit markers with TradingView Lightweight Charts.
                        </p>
                        <div className="ef-vis">
                            <div className="ef-rp-tagc">
                                <div className="ef-drow">
                                    <b>attach_ohlc endpoint</b>
                                    <b className="font-tabular" style={{ color: 'var(--success)' }}>Interactive</b>
                                </div>
                                <div className="ef-chips">
                                    <span className="on">Entry line</span>
                                    <span>Exit line</span>
                                    <span>SL / TP levels</span>
                                </div>
                                <div className="ef-drow" style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                                    <span>Chart engine</span>
                                    <b className="font-tabular" style={{ color: 'var(--text-primary)' }}>lightweight-charts v5</b>
                                </div>
                            </div>
                            <div className="ef-rp-chart" aria-hidden="true">
                                <svg className="ef-rp-svg" viewBox="0 0 640 260" preserveAspectRatio="none">
                                    <rect x="188" y="0" width="196" height="260" fill="var(--primary)" opacity="0.09" />
                                    {REPLAY_CANDLES.map((c) => (
                                        <g key={c.x}>
                                            <line
                                                x1={c.x}
                                                x2={c.x}
                                                y1={c.y1}
                                                y2={c.y2}
                                                stroke={c.up ? 'var(--success)' : 'var(--danger)'}
                                                strokeWidth="1.6"
                                                vectorEffect="non-scaling-stroke"
                                            />
                                            <rect
                                                x={c.x - 7}
                                                width="14"
                                                rx="1.5"
                                                y={c.y}
                                                height={c.h}
                                                fill={c.up ? 'var(--success)' : 'var(--danger)'}
                                            />
                                        </g>
                                    ))}
                                    <line x1="188" x2="640" y1="200" y2="200" stroke="var(--primary)" strokeWidth="1.8" strokeDasharray="6 6" vectorEffect="non-scaling-stroke" />
                                    <line x1="384" x2="640" y1="142" y2="142" stroke="var(--success)" strokeWidth="1.8" strokeDasharray="6 6" vectorEffect="non-scaling-stroke" />
                                </svg>
                                <span className="ef-rp-head" />
                            </div>
                        </div>
                    </article>

                    <article className={`ef-bt s2 ${play}`} style={{ '--c': 1 } as CSSProperties}>
                        <h3 className="ef-bt-title">Rule alerts</h3>
                        <p className="ef-bt-body">Deduplicated in-app alerts plus SSRF-safe HTTPS outbound webhooks.</p>
                        <div className="ef-vis">
                            <div className="ef-al-chart" aria-hidden="true">
                                <svg viewBox="0 0 300 90" width="100%" height="100%" preserveAspectRatio="none">
                                    <line x1="0" y1="20" x2="300" y2="20" stroke="var(--primary)" strokeWidth="1.5" strokeDasharray="5 5" vectorEffect="non-scaling-stroke" />
                                    <polyline
                                        className="ef-al-line"
                                        pathLength={1}
                                        points="0,82 32,74 62,78 96,60 128,64 162,48 196,52 232,34 268,26 294,20"
                                        fill="none"
                                        stroke="var(--text-primary)"
                                        strokeWidth="2.4"
                                        strokeLinejoin="round"
                                        vectorEffect="non-scaling-stroke"
                                    />
                                </svg>
                            </div>
                            <div className="ef-toast-mini">
                                <b style={{ display: 'block', color: 'var(--text-primary)' }}>AlertNotification</b>
                                <span style={{ color: 'var(--text-muted)' }}>Daily, DD, lot &amp; consistency</span>
                            </div>
                        </div>
                    </article>

                    <article className={`ef-bt s2 ${play}`} style={{ '--c': 2 } as CSSProperties}>
                        <h3 className="ef-bt-title">Streaming export</h3>
                        <p className="ef-bt-body">Chunked iterator export built to handle large trade histories safely.</p>
                        <div className="ef-vis">
                            <div className="ef-sheet">
                                <div className="ef-sh h"><span>Symbol</span><span>Side</span><span style={{ textAlign: 'right' }}>Status</span></div>
                                <div className="ef-sh" style={{ '--d': 0 } as CSSProperties}><span>EURUSD</span><span>BUY</span><span style={{ textAlign: 'right', color: 'var(--success)' }}>Chunked</span></div>
                                <div className="ef-sh" style={{ '--d': 1 } as CSSProperties}><span>XAUUSD</span><span>SELL</span><span style={{ textAlign: 'right', color: 'var(--success)' }}>Chunked</span></div>
                                <div className="ef-sh" style={{ '--d': 2 } as CSSProperties}><span>NAS100</span><span>BUY</span><span style={{ textAlign: 'right', color: 'var(--success)' }}>Chunked</span></div>
                            </div>
                            <div className="ef-file-row">
                                <span>/api/v1/user/export/</span>
                                <span className="ef-file-go">Stream</span>
                            </div>
                        </div>
                    </article>

                    <article className={`ef-bt s2 ${play}`} style={{ '--c': 3 } as CSSProperties}>
                        <h3 className="ef-bt-title">Webhook Sync Keys</h3>
                        <p className="ef-bt-body">SHA-256 hashed keys for ingest-only external scripts and EAs.</p>
                        <div className="ef-vis">
                            <div className="ef-ro-flow" aria-hidden="true">
                                <div className="ef-ro-node"><span className="ef-tl">EA</span><span>Client</span></div>
                                <div className="ef-ro-pipe">
                                    <i style={{ '--d': 0 } as CSSProperties} />
                                    <i style={{ '--d': 0.5 } as CSSProperties} />
                                    <i style={{ '--d': 1.0 } as CSSProperties} />
                                </div>
                                <div className="ef-ro-node"><span className="ef-tl" style={{ color: 'var(--primary-light)' }}>EF</span><span>Ingest</span></div>
                            </div>
                            <div className="ef-ro-rows">
                                <div><Check size={13} style={{ color: 'var(--success)' }} /> Record closed trades</div>
                                <div><X size={13} style={{ color: 'var(--danger)' }} /> Place or close orders</div>
                                <div><X size={13} style={{ color: 'var(--danger)' }} /> Move or withdraw funds</div>
                            </div>
                        </div>
                    </article>

                    <article className={`ef-bt s2 ${play}`} style={{ '--c': 4 } as CSSProperties}>
                        <h3 className="ef-bt-title">Multi-account matrix</h3>
                        <p className="ef-bt-body">Isolate personal, challenge, and funded accounts or view combined.</p>
                        <div className="ef-vis">
                            <div className="ef-arc" aria-hidden="true">
                                <span className="ef-arc-ring r1" />
                                <span className="ef-arc-ring r2" />
                                <div className="ef-arc-chips">
                                    {['EV', 'FD', 'PS', 'DM', 'SW'].map((code, i) => (
                                        <span
                                            key={code}
                                            className="ef-arc-chip"
                                            style={{
                                                '--d': i,
                                                background: i % 2 === 0 ? 'var(--surface-200)' : 'var(--primary-glow-subtle)',
                                                border: '1px solid var(--border-bright)',
                                                color: 'var(--text-primary)',
                                            } as CSSProperties}
                                        >
                                            {code}
                                        </span>
                                    ))}
                                </div>
                            </div>
                            <div className="ef-drow" style={{ fontSize: 12 }}>
                                <span style={{ color: 'var(--text-muted)' }}>Per-user scoped</span>
                                <b className="font-tabular">Normalized FK</b>
                            </div>
                            <div className="ef-xt-split" aria-hidden="true">
                                <i style={{ width: '46%', background: 'var(--primary)' }} />
                                <i style={{ width: '38%', background: 'var(--warning)' }} />
                                <i style={{ width: '16%', background: 'var(--success)' }} />
                            </div>
                        </div>
                    </article>

                    <article className={`ef-bt s2 ${play}`} style={{ '--c': 5 } as CSSProperties}>
                        <h3 className="ef-bt-title">CSV &amp; HTML import</h3>
                        <p className="ef-bt-body">Dry-run preview, column mapping, dedupe, and full batch rollback.</p>
                        <div className="ef-vis">
                            <div className="ef-fu-drop">
                                <Upload size={18} style={{ margin: '0 auto 6px', color: 'var(--primary-light)' }} />
                                <div><b style={{ color: 'var(--text-primary)' }}>MT4/MT5 · cTrader · TV</b></div>
                                <span>CSV, TSV, semicolon, or HTML</span>
                            </div>
                            <div className="ef-fu-status">
                                <span>ImportBatch tracking</span>
                                <span style={{ color: 'var(--success)', fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                    <Check size={12} /> Reversible
                                </span>
                            </div>
                        </div>
                    </article>

                    <article className={`ef-bt s2 ${play}`} style={{ '--c': 6 } as CSSProperties}>
                        <h3 className="ef-bt-title">Mistakes, images &amp; notes</h3>
                        <p className="ef-bt-body">5 MB validated image galleries, threaded comments, and daily journals.</p>
                        <div className="ef-vis">
                            <div className="ef-drow" style={{ fontSize: 12.5 }}>
                                <b>TradeDetailDrawer</b>
                                <b className="font-tabular" style={{ color: 'var(--primary-light)' }}>Full audit</b>
                            </div>
                            <div className="ef-chips" style={{ marginTop: 8 }}>
                                <span className="on">MistakeTag</span>
                                <span>TradeImage</span>
                                <span className="on">Comments</span>
                            </div>
                            <div className="ef-nt-note">
                                <span className="ef-nt-type">DailyJournalEntry upsert ready.</span>
                                <i className="ef-caret" />
                            </div>
                        </div>
                    </article>

                    <article className={`ef-bt s2 ${play}`} style={{ '--c': 7 } as CSSProperties}>
                        <h3 className="ef-bt-title">Sample workspace</h3>
                        <p className="ef-bt-body">Seed and clear isolated is_sample records with one click.</p>
                        <div className="ef-vis">
                            <div className="ef-drow" style={{ fontSize: 12, marginBottom: 6 }}>
                                <span style={{ color: 'var(--text-muted)' }}>onboarding/sample/</span>
                                <b className="font-tabular" style={{ color: 'var(--success)' }}>One-click</b>
                            </div>
                            <svg viewBox="0 0 300 60" width="100%" height="58" preserveAspectRatio="none" aria-hidden="true">
                                <defs>
                                    <linearGradient id="ef-pp-grad" x1="0" y1="0" x2="0" y2="1">
                                        <stop offset="0" stopColor="var(--success)" stopOpacity="0.32" />
                                        <stop offset="1" stopColor="var(--success)" stopOpacity="0" />
                                    </linearGradient>
                                </defs>
                                <polygon className="ef-pp-fill" points="0,52 40,48 70,50 110,38 140,42 180,28 210,32 250,18 300,10 300,60 0,60" fill="url(#ef-pp-grad)" />
                                <polyline className="ef-pp-line" pathLength={1} points="0,52 40,48 70,50 110,38 140,42 180,28 210,32 250,18 300,10" fill="none" stroke="var(--success)" strokeWidth="2.5" vectorEffect="non-scaling-stroke" />
                            </svg>
                        </div>
                    </article>

                    <article className={`ef-bt s2 ${play}`} style={{ '--c': 8 } as CSSProperties}>
                        <h3 className="ef-bt-title">Public share links</h3>
                        <p className="ef-bt-body">Share verified track records with optional dollar redaction.</p>
                        <div className="ef-vis">
                            <div className="ef-tpl" aria-hidden="true">
                                {[
                                    { label: 'Win %', r: '-8deg', d: 0.1 },
                                    { label: 'R Curve', r: '0deg', d: 0.35 },
                                    { label: 'PF', r: '8deg', d: 0.6 },
                                ].map((card) => (
                                    <div className="ef-tpl-card" style={{ '--r': card.r, '--d': card.d } as CSSProperties} key={card.label}>
                                        {card.label}
                                        <span className="ef-tpl-bar" />
                                        <span className="ef-tpl-bar" style={{ width: '75%' }} />
                                    </div>
                                ))}
                            </div>
                        </div>
                    </article>
                </div>
            </div>
        </section>
    );
}

export function FaqSection() {
    return (
        <section id="faq" className="ef-section" style={{ paddingTop: 48 }} aria-labelledby="faq-title">
            <div className="ef-wrap">
                <div className="ef-faq" style={{ marginTop: 0 }}>
                    <h3 id="faq-title">Questions</h3>
                    {FAQS.map((item) => (
                        <details key={item.q}>
                            <summary>
                                <span>{item.q}</span>
                                <span className="ef-faq-plus" aria-hidden="true"><Plus size={14} /></span>
                            </summary>
                            <p>{item.a}</p>
                        </details>
                    ))}
                </div>
            </div>
        </section>
    );
}

export function ToolsAndCompare() {
    return (
        <section className="ef-section" style={{ paddingTop: 12, paddingBottom: 42 }} aria-label="Workspace routes">
            <div className="ef-wrap ef-tools-strip">
                <p>
                    Open workspace routes directly:{' '}
                    <Link to="/calendar" className="ef-link-accent">Prop Calendar</Link>,{' '}
                    <Link to="/analytics" className="ef-link-accent">Execution Analytics</Link>,{' '}
                    <Link to="/playbooks" className="ef-link-accent">Playbooks</Link>,{' '}
                    <Link to="/notebook" className="ef-link-accent">Daily Notebook &amp; News</Link> and{' '}
                    <Link to="/import" className="ef-link-accent">Statement Importer</Link>.
                </p>
            </div>
        </section>
    );
}

export function RadarCta() {
    const { ref, inView } = useInView<HTMLElement>(0.15);

    return (
        <section ref={ref} className={`ef-cta ${inView ? 'in' : ''}`} aria-labelledby="cta-title">
            <div className="ef-radar" aria-hidden="true">
                <span className="ef-rd-ring" style={{ '--i': '0%' } as CSSProperties} />
                <span className="ef-rd-ring" style={{ '--i': '17%' } as CSSProperties} />
                <span className="ef-rd-ring" style={{ '--i': '34%' } as CSSProperties} />
                <span className="ef-rd-cross" />
                <span className="ef-rd-sweep" />
                <div className="ef-rd-core">
                    <Logo size={42} />
                </div>
                <span className="ef-rd-tag" style={{ left: '72%', top: '30%', '--d': '0.6s' } as CSSProperties}>
                    Daily Limit
                </span>
                <span className="ef-rd-tag" style={{ left: '62%', top: '72%', '--d': '1.7s' } as CSSProperties}>
                    Trailing DD
                </span>
                <span className="ef-rd-tag" style={{ left: '26%', top: '68%', '--d': '2.6s' } as CSSProperties}>
                    Max Lot
                </span>
                <span className="ef-rd-tag" style={{ left: '22%', top: '22%', '--d': '3.4s' } as CSSProperties}>
                    News Window
                </span>
            </div>

            <SplitHeading id="cta-title" text="Ready to audit your real edge?" className="ef-cta-title" />
            <p className="ef-sub">Create your workspace, import a statement or load the sample workspace, and review every rule.</p>

            <div className="ef-cta-actions">
                <Link to="/register" className="ef-btn ef-btn-primary">
                    Open EdgeForge <ArrowRight size={16} />
                </Link>
                <Link to="/login" className="ef-btn ef-btn-soft">
                    Sign in
                </Link>
            </div>
        </section>
    );
}

export function LandingFooter() {
    const scrollToTop = () => {
        window.scrollTo({ top: 0, behavior: 'smooth' });
    };

    return (
        <footer className="ef-ft">
            <div className="ef-wrap">
                <div className="ef-ft-top">
                    <div>
                        <Link to="/" className="ef-ft-brand-row">
                            <Logo size={28} />
                            <span>EdgeForge</span>
                        </Link>
                        <p style={{ maxWidth: 300, fontSize: 14, lineHeight: 1.55 }}>
                            Read-only trading journal, prop-firm risk engine, and execution analytics workspace.
                        </p>
                        <div style={{ marginTop: 14, display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, color: 'var(--text-muted)' }}>
                            <ShieldCheck size={14} /> OpenAPI 3.1 /api/v1/
                        </div>
                    </div>

                    <div className="ef-ft-cols">
                        <nav className="ef-ft-col" aria-label="Platform">
                            <h4>Platform</h4>
                            <a href="#capabilities">Capabilities</a>
                            <a href="#how">How it works</a>
                            <a href="#features">Modules</a>
                            <a href="#faq">FAQ</a>
                        </nav>
                        <nav className="ef-ft-col" aria-label="Workspace">
                            <h4>Workspace</h4>
                            <Link to="/calendar">Prop Calendar</Link>
                            <Link to="/trades">Trade Journal</Link>
                            <Link to="/analytics">Analytics</Link>
                            <Link to="/import">Import CSV</Link>
                        </nav>
                        <nav className="ef-ft-col" aria-label="Tools">
                            <h4>Tools</h4>
                            <Link to="/playbooks">Playbooks</Link>
                            <Link to="/notebook">Daily Notebook</Link>
                            <Link to="/profile">Profile</Link>
                        </nav>
                        <nav className="ef-ft-col" aria-label="Account">
                            <h4>Account</h4>
                            <Link to="/login">Sign in</Link>
                            <Link to="/register">Create account</Link>
                            <Link to="/forgot-password">Reset password</Link>
                        </nav>
                    </div>
                </div>

                <div className="ef-ft-bot">
                    <span>© 2026 EdgeForge</span>
                    <button type="button" className="ef-totop" onClick={scrollToTop}>
                        Back to top
                    </button>
                </div>

                <p className="ef-ft-disc">
                    EdgeForge is a personal trading journal and analytics application for reviewing trades executed elsewhere. It is not a broker or exchange, never holds funds, and does not provide financial advice.
                </p>
            </div>
        </footer>
    );
}
