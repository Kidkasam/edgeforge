import { Link } from 'react-router-dom';
import { ArrowRight, Plus } from 'lucide-react';
import Logo from '../../components/Logo';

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

const BENTO_MODULES = [
    {
        title: 'OHLC trade replay',
        body: 'Attach OHLC candle JSON to any trade and inspect entry, exit, stop, and take-profit levels with TradingView Lightweight Charts.',
        span: 'span-2',
        meta: 'Backtest & replay',
    },
    {
        title: 'Rule alerts',
        body: 'Deduplicated in-app alerts plus SSRF-safe HTTPS webhooks covering daily loss, drawdown, lot caps, and consistency.',
        span: 'span-1',
        meta: 'Alerts',
    },
    {
        title: 'Streaming export',
        body: 'Chunked CSV and JSON exports designed for large trade histories without memory spikes.',
        span: 'span-1',
        meta: '/api/v1/user/export/',
    },
    {
        title: 'Webhook sync keys',
        body: 'SHA-256 hashed keys for ingest-only external scripts and EAs.',
        span: 'span-1',
        meta: 'Ingest API',
    },
    {
        title: 'Multi-account isolation',
        body: 'Separate prop firm, funded, demo, challenge, and personal accounts—or view them combined.',
        span: 'span-2',
        meta: 'Account matrix',
    },
    {
        title: 'CSV & HTML import',
        body: 'Dry-run preview, column mapping, duplicate checks, and batch rollback.',
        span: 'span-1',
        meta: 'Statement importer',
    },
    {
        title: 'Mistakes, images & notes',
        body: 'Validated chart image galleries, threaded review comments, and daily journal entries.',
        span: 'span-1',
        meta: 'Trade drawer',
    },
    {
        title: 'Public share links',
        body: 'Read-only track record snapshots with optional dollar-amount redaction.',
        span: 'span-1',
        meta: 'Verified snapshot',
    },
];

export function BentoFeatures() {
    return (
        <section id="features" className="ef-section ef-section-bordered" aria-labelledby="more-title">
            <div className="ef-wrap">
                <div className="ef-section-head">
                    <p className="ef-kicker">Modules</p>
                    <h2 id="more-title" className="ef-h2">Included in your workspace.</h2>
                    <p className="ef-sub">Every card below maps directly to a live backend module and route.</p>
                </div>

                <div className="ef-bento">
                    {BENTO_MODULES.map((mod) => (
                        <article key={mod.title} className={`ef-bt ${mod.span}`}>
                            <p className="ef-cap-meta">{mod.meta}</p>
                            <h3 className="ef-h3">{mod.title}</h3>
                            <p className="ef-body">{mod.body}</p>
                        </article>
                    ))}
                </div>
            </div>
        </section>
    );
}

export function FaqSection() {
    return (
        <section id="faq" className="ef-section ef-section-bordered" aria-labelledby="faq-title">
            <div className="ef-wrap">
                <div className="ef-faq">
                    <h2 id="faq-title" className="ef-h2">Questions</h2>
                    {FAQS.map((item) => (
                        <details key={item.q} className="ef-faq-item">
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
        <section className="ef-routes-strip" aria-label="Workspace routes">
            <div className="ef-wrap ef-tools-strip">
                <span className="ef-formats-label">Routes</span>
                <div className="ef-routes-links">
                    <Link to="/calendar" className="ef-link-quiet">Calendar</Link>
                    <Link to="/analytics" className="ef-link-quiet">Analytics</Link>
                    <Link to="/backtest" className="ef-link-quiet">Backtest</Link>
                    <Link to="/playbooks" className="ef-link-quiet">Playbooks</Link>
                    <Link to="/notebook" className="ef-link-quiet">Notebook</Link>
                    <Link to="/import" className="ef-link-quiet">Import</Link>
                </div>
            </div>
        </section>
    );
}

export function RadarCta() {
    return (
        <section className="ef-section ef-section-bordered ef-cta" aria-labelledby="cta-title">
            <div className="ef-wrap ef-cta-inner">
                <h2 id="cta-title" className="ef-h2">Ready to review your real edge?</h2>
                <p className="ef-sub">
                    Create your workspace, import a statement or load sample data, and audit every rule.
                </p>
                <div className="ef-hero-ctas">
                    <Link to="/register" className="btn btn-primary ef-hero-cta-primary">
                        Get started <ArrowRight size={15} />
                    </Link>
                    <Link to="/login" className="btn btn-glass ef-hero-cta-secondary">
                        Sign in
                    </Link>
                </div>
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
                    <div className="ef-ft-brand-block">
                        <Link to="/" className="ef-ft-brand-row">
                            <Logo size={24} />
                            <span>EdgeForge</span>
                        </Link>
                        <p className="ef-ft-desc">
                            Read-only trading journal, prop-firm risk engine, and execution analytics workspace.
                        </p>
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
                            <Link to="/calendar">Calendar</Link>
                            <Link to="/trades">Journal</Link>
                            <Link to="/analytics">Analytics</Link>
                            <Link to="/backtest">Backtest</Link>
                        </nav>
                        <nav className="ef-ft-col" aria-label="Tools">
                            <h4>Tools</h4>
                            <Link to="/playbooks">Playbooks</Link>
                            <Link to="/notebook">Notebook</Link>
                            <Link to="/import">Import</Link>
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
