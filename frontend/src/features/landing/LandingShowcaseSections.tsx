import { Link } from 'react-router-dom';
import { Check } from 'lucide-react';

const SUPPORTED_FORMATS = [
    'MetaTrader 4',
    'MetaTrader 5',
    'cTrader',
    'TradingView CSV',
    'Generic CSV',
    'TSV / Semicolon',
    'MT4/MT5 HTML',
    'Webhook Sync Key',
];

const CORE_CAPABILITIES = [
    {
        title: 'Timezone daily loss limits',
        body: 'Daily drawdown evaluates against your profile timezone and rollover hour (such as 17:00 America/New_York), never blind UTC midnight.',
        meta: 'Prop Risk Guard',
    },
    {
        title: 'Trailing & static drawdown',
        body: 'Track both high-water trailing floors and fixed starting balance limits backed by SQL window queries for predictable load times.',
        meta: 'Account rules',
    },
    {
        title: 'Consistency & lot caps',
        body: 'Monitor best-day share of profit, minimum trading days completed, and maximum lot size breaches per account.',
        meta: 'Evaluation checks',
    },
    {
        title: 'Mistake cost ranking',
        body: 'Tag executions with custom MistakeTag records to measure exact dollar losses by mistake, session, playbook, and news window.',
        meta: 'Execution Insights',
    },
    {
        title: 'MAE, MFE & realized R',
        body: 'Directional stop-loss and take-profit validation, explicit quote-to-account FX conversion for JPY crosses, and hold duration tracking.',
        meta: 'Decimal precision',
    },
    {
        title: '8-point habit audit',
        body: 'Automated backend checks covering SL/TP direction, quote FX rates, partial execution legs, adherence scores, and news windows.',
        meta: 'Habit audit API',
    },
];

const STEPS = [
    {
        num: '01',
        title: 'Import or push trades',
        body: 'Upload CSV, TSV, or MT4/MT5 HTML statements with dry-run preview, duplicate detection, and rollback—or send JSON payloads with a SHA-256 sync key.',
        detail: 'Formats: MT4 · MT5 · cTrader · TradingView · Webhook',
    },
    {
        num: '02',
        title: 'Compute exact metrics',
        body: 'Fixed-point decimal columns store entry, exit, lot size, commissions, and swaps without floating-point rounding drift across hundreds of trades.',
        detail: 'Weighted fills · Cross-pair FX · Directional SL/TP',
    },
    {
        num: '03',
        title: 'Audit & simulate changes',
        body: 'Review hour, weekday, and hold-duration breakdowns, inspect rule adherence, and exclude specific mistakes or sessions in the What-If simulator.',
        detail: 'Expectancy · Realized R · What-If curve',
    },
];

const WORKFLOW_ITEMS = [
    {
        title: 'Playbook checklists',
        body: 'Define market conditions and entry rules per strategy, then score adherence on every logged trade.',
        span: 'wide',
        checks: ['Session alignment confirmed', 'Stop loss below structure', 'Risk within account limit'],
    },
    {
        title: 'Risk alerts & webhooks',
        body: 'Deduplicated in-app notifications triggered on trade writes, plus HTTPS outbound webhooks for daily loss, drawdown, and lot limits.',
        span: 'narrow',
    },
    {
        title: 'Partial execution legs',
        body: 'Record scale-ins and partial exits. Weighted average entry, total lots, and commissions recalculate automatically.',
        span: 'narrow',
    },
    {
        title: 'Prop trading calendar',
        body: 'Monthly P&L calendar grid aggregated in SQL per account, timezone, and session.',
        span: 'wide',
    },
    {
        title: 'What-If simulator',
        body: 'Exclude specific mistake tags, trading sessions, or weekdays and compare actual versus simulated equity curves side by side.',
        span: 'full',
    },
];

export function BrokerMarquee() {
    return (
        <section className="ef-formats-band" aria-label="Supported import formats and webhook ingestion">
            <div className="ef-wrap ef-formats-inner">
                <span className="ef-formats-label">Supported formats</span>
                <div className="ef-formats-list">
                    {SUPPORTED_FORMATS.map((fmt) => (
                        <span key={fmt} className="ef-format-item">{fmt}</span>
                    ))}
                </div>
                <Link to="/import" className="ef-link-quiet">
                    Open importer
                </Link>
            </div>
        </section>
    );
}

export function RealRiskAndInsights() {
    return (
        <section className="ef-section" id="capabilities" aria-labelledby="cap-title">
            <div className="ef-wrap">
                <div className="ef-section-head">
                    <p className="ef-kicker">Core engine</p>
                    <h2 id="cap-title" className="ef-h2">Built around real trading rules.</h2>
                    <p className="ef-sub">
                        Every metric runs on SQL decimal fields, trader-timezone rollover logic, and explicit per-trade formulas.
                    </p>
                </div>

                <div className="ef-cap-grid">
                    {CORE_CAPABILITIES.map((item) => (
                        <article key={item.title} className="ef-cap-item">
                            <p className="ef-cap-meta">{item.meta}</p>
                            <h3 className="ef-h3">{item.title}</h3>
                            <p className="ef-body">{item.body}</p>
                        </article>
                    ))}
                </div>
            </div>
        </section>
    );
}

export function HowItWorks() {
    return (
        <section id="how" className="ef-section ef-section-bordered" aria-labelledby="how-title">
            <div className="ef-wrap">
                <div className="ef-section-head">
                    <p className="ef-kicker">How it works</p>
                    <h2 id="how-title" className="ef-h2">Import. Compute. Audit.</h2>
                    <p className="ef-sub">Three straightforward stages backed directly by the EdgeForge REST API.</p>
                </div>

                <ol className="ef-steps-grid">
                    {STEPS.map((step) => (
                        <li key={step.num} className="ef-step-card">
                            <span className="ef-step-num font-tabular">{step.num}</span>
                            <h3 className="ef-h3">{step.title}</h3>
                            <p className="ef-body">{step.body}</p>
                            <p className="ef-step-detail">{step.detail}</p>
                        </li>
                    ))}
                </ol>
            </div>
        </section>
    );
}

export function HorizontalShowcase() {
    return (
        <section id="workflow" className="ef-section ef-section-bordered" aria-labelledby="hs-title">
            <div className="ef-wrap">
                <div className="ef-section-head">
                    <p className="ef-kicker">Workflow</p>
                    <h2 id="hs-title" className="ef-h2">Log once. Audit every angle.</h2>
                    <p className="ef-sub">
                        Simulations evaluate historical logged trades only and do not constitute forecasts or financial advice.
                    </p>
                </div>

                <div className="ef-workflow-grid">
                    {WORKFLOW_ITEMS.map((item) => (
                        <article key={item.title} className={`ef-wf-card ef-wf-${item.span}`}>
                            <h3 className="ef-h3">{item.title}</h3>
                            <p className="ef-body">{item.body}</p>
                            {item.checks && (
                                <ul className="ef-wf-checks">
                                    {item.checks.map((c) => (
                                        <li key={c}>
                                            <Check size={13} aria-hidden="true" />
                                            <span>{c}</span>
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </article>
                    ))}
                </div>
            </div>
        </section>
    );
}
