import React, { useEffect, useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
    ArrowRight, Sparkles, Activity, TrendingUp, Target, Database,
    Users, Shield, Check, Zap, BarChart3, Lock, Award, Flame,
    Clock, ChevronDown, CheckCircle2, XCircle, ArrowUpRight,
    HelpCircle, Layers, Scale, Play, Laptop
} from 'lucide-react';

const PROP_FIRMS = [
    { name: 'Topstep', type: 'Futures' },
    { name: 'FTMO', type: 'Forex / Indices' },
    { name: 'FundedNext', type: 'Multi-Asset' },
    { name: 'Apex Trader Funding', type: 'Futures' },
    { name: 'The Funded Trader', type: 'Forex' },
    { name: 'MyFundedFX', type: 'CFD' },
    { name: 'Alpha Capital', type: 'Zero Commission' },
    { name: 'MetaTrader 5', type: 'Platform' },
    { name: 'cTrader', type: 'Platform' },
    { name: 'TradingView', type: 'Charting' },
];

const FAQS = [
    {
        q: 'How does EdgeForge protect my prop firm challenge from breaching rules?',
        a: 'EdgeForge includes an automated Prop Risk & Drawdown Guard that dynamically tracks your Daily Loss Limit buffer and Trailing Maximum Drawdown in real time. You get instant alerts before you reach critical threshold boundaries, preserving your funded capital.'
    },
    {
        q: 'Can I segregate my demo forward-testing from my official prop accounts?',
        a: 'Yes. EdgeForge features a dual-layer Multi-Account Matrix. You can toggle between "Individual" (inspecting just your FTMO or GFT account) and "Together" (inspecting your entire trading portfolio combined), keeping test trades completely isolated from rule-strict accounts.'
    },
    {
        q: 'How are pips, lot sizes, and risk-to-reward calculated?',
        a: 'Our backend engine automatically computes exact pip distances, risk amount in dollars, reward in dollars, and realized R:R based on your market pair (Forex majors, Gold/XAUUSD, Indices/NAS100/US30, or Crypto).'
    },
    {
        q: 'Can I upload chart screenshots and attach strategy setups?',
        a: 'Every trade execution supports high-definition chart attachments and strategy fingerprinting. You can review your entry criteria and psychological reflections directly in the journal and Prop Calendar.'
    },
    {
        q: 'Is my execution data private and secure?',
        a: 'Your trading logs are encrypted in dedicated sovereign user nodes. EdgeForge never sells or shares your trade data with third parties or brokerages.'
    }
];

export default function Landing() {
    const navigate = useNavigate();
    const [activeFaq, setActiveFaq] = useState(null);
    const [demoChartPoint, setDemoChartPoint] = useState(3);

    useEffect(() => {
        window.scrollTo(0, 0);
    }, []);

    // Simulated interactive mini equity curve data for the hero preview
    const sampleEquityPoints = [
        { trade: '#1', pair: 'EURUSD', side: 'BUY', pnl: +420, equity: 100420, date: 'Nov 02' },
        { trade: '#2', pair: 'XAUUSD', side: 'SELL', pnl: +1150, equity: 101570, date: 'Nov 04' },
        { trade: '#3', pair: 'NAS100', side: 'BUY', pnl: -380, equity: 101190, date: 'Nov 06' },
        { trade: '#4', pair: 'GBPUSD', side: 'BUY', pnl: +890, equity: 102080, date: 'Nov 08' },
        { trade: '#5', pair: 'XAUUSD', side: 'BUY', pnl: +2100, equity: 104180, date: 'Nov 10' },
        { trade: '#6', pair: 'US30', side: 'SELL', pnl: +1420, equity: 105600, date: 'Nov 12' },
    ];

    const currentPoint = sampleEquityPoints[demoChartPoint] || sampleEquityPoints[sampleEquityPoints.length - 1];

    return (
        <div className="landing-wrapper" style={{ paddingBottom: '5rem' }}>
            <div className="landing-container" style={{ maxWidth: '1360px', margin: '0 auto', padding: '0 1.25rem' }}>

                {/* ─── Hero Section ─── */}
                <section className="hero-section" style={{
                    minHeight: '85vh',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'center',
                    alignItems: 'center',
                    textAlign: 'center',
                    padding: '4rem 1rem 3rem'
                }}>
                    {/* Live Terminal Pill */}
                    <div style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '0.5rem',
                        padding: '0.35rem 0.95rem',
                        borderRadius: '9999px',
                        background: 'var(--primary-glow-subtle)',
                        border: '1px solid rgba(99, 102, 241, 0.3)',
                        color: 'var(--primary-light)',
                        fontSize: '0.78rem',
                        fontWeight: '800',
                        letterSpacing: '0.06em',
                        textTransform: 'uppercase',
                        marginBottom: '1.75rem',
                        boxShadow: '0 0 20px rgba(99, 102, 241, 0.2)'
                    }}>
                        <Sparkles size={14} /> Institutional Performance Engine v2.4
                    </div>

                    <h1 className="hero-title text-shimmer" style={{
                        fontSize: 'clamp(2.5rem, 6.5vw, 5rem)',
                        fontWeight: 900,
                        lineHeight: 1.05,
                        letterSpacing: '-0.04em',
                        maxWidth: '960px',
                        margin: '0 auto 1.5rem'
                    }}>
                        Sovereign Analytics for Funded & Prop Traders
                    </h1>

                    <p style={{
                        maxWidth: '720px',
                        fontSize: 'clamp(1.05rem, 2vw, 1.25rem)',
                        color: 'var(--text-secondary)',
                        lineHeight: '1.6',
                        marginBottom: '2.5rem',
                        fontWeight: '400'
                    }}>
                        Stop guessing your edge. Track daily drawdown limits, analyze session heatmaps, and audit multi-account prop firm evaluations with microsecond clarity.
                    </p>

                    {/* CTA Buttons */}
                    <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', justifyContent: 'center', marginBottom: '3.5rem' }}>
                        <button
                            onClick={() => navigate('/register')}
                            className="btn btn-primary"
                            style={{ padding: '0.85rem 2.2rem', fontSize: '0.98rem', gap: '0.6rem' }}
                        >
                            Forge Access Free <ArrowRight size={18} />
                        </button>
                        <button
                            onClick={() => navigate('/login')}
                            className="btn btn-glass"
                            style={{ padding: '0.85rem 1.85rem', fontSize: '0.98rem' }}
                        >
                            Access Existing Node
                        </button>
                    </div>

                    {/* ─── LIVE INTERACTIVE TERMINAL PREVIEW WIDGET ─── */}
                    <div className="glass-card terminal-preview-card" style={{
                        width: '100%',
                        maxWidth: '1080px',
                        padding: '1.5rem',
                        border: '1px solid var(--border-bright)',
                        borderRadius: 'var(--radius-xl)',
                        background: 'linear-gradient(180deg, var(--surface-100) 0%, var(--surface-50) 100%)',
                        boxShadow: '0 30px 90px -20px rgba(0, 0, 0, 0.8), 0 0 40px rgba(99, 102, 241, 0.15)',
                        textAlign: 'left'
                    }}>
                        {/* Mock Terminal Header Bar */}
                        <div style={{
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                            paddingBottom: '1rem',
                            borderBottom: '1px solid var(--border-color)',
                            marginBottom: '1.25rem',
                            flexWrap: 'wrap',
                            gap: '0.75rem'
                        }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                                <div style={{ display: 'flex', gap: '6px' }}>
                                    <span style={{ width: '11px', height: '11px', borderRadius: '50%', background: '#f43f5e', display: 'inline-block' }} />
                                    <span style={{ width: '11px', height: '11px', borderRadius: '50%', background: '#f59e0b', display: 'inline-block' }} />
                                    <span style={{ width: '11px', height: '11px', borderRadius: '50%', background: '#10b981', display: 'inline-block' }} />
                                </div>
                                <span style={{ fontSize: '0.78rem', fontWeight: '800', color: 'var(--text-primary)', letterSpacing: '0.04em' }}>
                                    EDGEFORGE LIVE TERMINAL // 100K EVALUATION ACCOUNT
                                </span>
                            </div>

                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                                <span style={{
                                    display: 'inline-flex',
                                    alignItems: 'center',
                                    gap: '0.35rem',
                                    fontSize: '0.68rem',
                                    fontWeight: '800',
                                    padding: '0.15rem 0.55rem',
                                    borderRadius: '999px',
                                    background: 'rgba(16, 185, 129, 0.12)',
                                    color: 'var(--success)',
                                    border: '1px solid rgba(16, 185, 129, 0.25)'
                                }}>
                                    <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: 'var(--success)' }} />
                                    Phase 1: 100% Compliant
                                </span>
                                <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontFamily: "'JetBrains Mono', monospace" }}>
                                    Latency: 12ms
                                </span>
                            </div>
                        </div>

                        {/* Top 4 KPI Strip inside preview */}
                        <div style={{
                            display: 'grid',
                            gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                            gap: '0.85rem',
                            marginBottom: '1.25rem'
                        }}>
                            <div style={{ padding: '0.85rem 1rem', background: 'var(--surface-50)', borderRadius: 'var(--radius-md)', border: '1px solid var(--border-color)' }}>
                                <span style={{ fontSize: '0.68rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: '700' }}>Net Return</span>
                                <div style={{ fontSize: '1.4rem', fontWeight: '900', color: 'var(--success)' }} className="font-tabular">+$5,600.00</div>
                                <span style={{ fontSize: '0.66rem', color: 'var(--text-secondary)' }}>+5.6% On $100K Base</span>
                            </div>
                            <div style={{ padding: '0.85rem 1rem', background: 'var(--surface-50)', borderRadius: 'var(--radius-md)', border: '1px solid var(--border-color)' }}>
                                <span style={{ fontSize: '0.68rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: '700' }}>Win Ratio</span>
                                <div style={{ fontSize: '1.4rem', fontWeight: '900', color: 'var(--primary-light)' }} className="font-tabular">83.3%</div>
                                <span style={{ fontSize: '0.66rem', color: 'var(--text-secondary)' }}>5 Wins / 1 Loss</span>
                            </div>
                            <div style={{ padding: '0.85rem 1rem', background: 'var(--surface-50)', borderRadius: 'var(--radius-md)', border: '1px solid var(--border-color)' }}>
                                <span style={{ fontSize: '0.68rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: '700' }}>Profit Factor</span>
                                <div style={{ fontSize: '1.4rem', fontWeight: '900', color: 'var(--warning)' }} className="font-tabular">15.7x</div>
                                <span style={{ fontSize: '0.66rem', color: 'var(--text-secondary)' }}>Expectancy: +$933 / trade</span>
                            </div>
                            <div style={{ padding: '0.85rem 1rem', background: 'var(--surface-50)', borderRadius: 'var(--radius-md)', border: '1px solid var(--border-color)' }}>
                                <span style={{ fontSize: '0.68rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: '700' }}>Daily Loss Buffer</span>
                                <div style={{ fontSize: '1.4rem', fontWeight: '900', color: 'var(--accent-light)' }} className="font-tabular">$2,500.00</div>
                                <span style={{ fontSize: '0.66rem', color: 'var(--success)' }}>0% Breached Today</span>
                            </div>
                        </div>

                        {/* Interactive Curve & Details */}
                        <div style={{
                            display: 'grid',
                            gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
                            gap: '1rem',
                            padding: '1.15rem',
                            background: 'var(--surface-50)',
                            borderRadius: 'var(--radius-lg)',
                            border: '1px solid var(--border-color)'
                        }}>
                            {/* Interactive execution dots */}
                            <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: '1rem' }}>
                                <div>
                                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                                        <span style={{ fontSize: '0.74rem', fontWeight: '800', color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                                            Simulated Growth Trajectory (Click Node to Inspect)
                                        </span>
                                        <span style={{ fontSize: '0.7rem', color: 'var(--primary-light)', fontWeight: '700' }}>
                                            Inspecting {currentPoint.trade}
                                        </span>
                                    </div>

                                    {/* Interactive Node Buttons */}
                                    <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.5rem' }}>
                                        {sampleEquityPoints.map((pt, idx) => (
                                            <button
                                                key={idx}
                                                type="button"
                                                onClick={() => setDemoChartPoint(idx)}
                                                style={{
                                                    padding: '0.4rem 0.75rem',
                                                    borderRadius: '6px',
                                                    background: demoChartPoint === idx ? 'var(--primary)' : 'var(--surface-200)',
                                                    color: demoChartPoint === idx ? '#fff' : 'var(--text-secondary)',
                                                    border: `1px solid ${demoChartPoint === idx ? 'var(--primary-light)' : 'var(--border-color)'}`,
                                                    fontSize: '0.74rem',
                                                    fontWeight: '700',
                                                    cursor: 'pointer',
                                                    transition: 'all 0.2s ease',
                                                    display: 'flex',
                                                    alignItems: 'center',
                                                    gap: '0.35rem'
                                                }}
                                            >
                                                <span>{pt.pair}</span>
                                                <span style={{ color: pt.pnl > 0 ? (demoChartPoint === idx ? '#bbf7d0' : 'var(--success)') : (demoChartPoint === idx ? '#fecdd3' : 'var(--danger)') }}>
                                                    {pt.pnl > 0 ? `+${pt.pnl}` : pt.pnl}
                                                </span>
                                            </button>
                                        ))}
                                    </div>
                                </div>

                                {/* Current Selected Trade Box */}
                                <div style={{
                                    padding: '0.85rem 1rem',
                                    borderRadius: '8px',
                                    background: 'var(--surface-100)',
                                    border: '1px solid var(--border-color)',
                                    display: 'flex',
                                    justifyContent: 'space-between',
                                    alignItems: 'center'
                                }}>
                                    <div>
                                        <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', textTransform: 'uppercase' }}>Selected Execution</span>
                                        <div style={{ fontSize: '0.95rem', fontWeight: '800', color: 'var(--text-primary)' }}>
                                            {currentPoint.pair} ({currentPoint.side}) · {currentPoint.date}
                                        </div>
                                    </div>
                                    <div style={{ textAlign: 'right' }}>
                                        <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', textTransform: 'uppercase' }}>Resulting Equity</span>
                                        <div style={{ fontSize: '1.1rem', fontWeight: '900', color: 'var(--text-primary)' }} className="font-tabular">
                                            ${currentPoint.equity.toLocaleString()}
                                        </div>
                                    </div>
                                </div>
                            </div>

                            {/* Prop Risk Meter Box */}
                            <div style={{
                                padding: '1rem',
                                background: 'var(--surface-100)',
                                borderRadius: '8px',
                                border: '1px solid var(--border-color)',
                                display: 'flex',
                                flexDirection: 'column',
                                justifyContent: 'space-between',
                                gap: '0.85rem'
                            }}>
                                <div>
                                    <span style={{ fontSize: '0.72rem', fontWeight: '800', color: 'var(--primary-light)', textTransform: 'uppercase' }}>
                                        Institutional Challenge Engine
                                    </span>
                                    <h4 style={{ fontSize: '0.95rem', fontWeight: '800', color: 'var(--text-primary)', marginTop: '0.2rem' }}>
                                        Challenge Target Progress: $5,600 / $8,000
                                    </h4>
                                    <div style={{ height: '8px', width: '100%', background: 'var(--surface-200)', borderRadius: '999px', margin: '0.65rem 0', overflow: 'hidden' }}>
                                        <div style={{ height: '100%', width: '70%', background: 'linear-gradient(90deg, var(--primary), var(--accent))', borderRadius: '999px' }} />
                                    </div>
                                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.7rem', color: 'var(--text-secondary)' }}>
                                        <span>70% Milestone Reached</span>
                                        <span className="text-pos font-bold">$2,400 to Funded Node</span>
                                    </div>
                                </div>

                                <div style={{ display: 'flex', gap: '0.5rem' }}>
                                    <button
                                        onClick={() => navigate('/register')}
                                        className="btn btn-primary"
                                        style={{ flex: 1, padding: '0.5rem', fontSize: '0.8rem', justifyContent: 'center' }}
                                    >
                                        Log Live Trades Now
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>
                </section>

                {/* ─── Supported Prop Firms & Platforms Marquee ─── */}
                <section style={{ padding: '3.5rem 0 2rem', textAlign: 'center', borderTop: '1px solid var(--border-color)' }}>
                    <div style={{ color: 'var(--text-muted)', fontSize: '0.76rem', fontWeight: '800', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: '1.5rem' }}>
                        Engineered for High-Frequency Prop Firms & Institutional Desks
                    </div>

                    <div style={{
                        display: 'flex',
                        flexWrap: 'wrap',
                        gap: '0.85rem',
                        justifyContent: 'center',
                        alignItems: 'center'
                    }}>
                        {PROP_FIRMS.map((firm, i) => (
                            <div key={i} style={{
                                padding: '0.5rem 1.15rem',
                                borderRadius: '999px',
                                background: 'var(--surface-50)',
                                border: '1px solid var(--border-color)',
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '0.5rem',
                                fontSize: '0.82rem',
                                fontWeight: '700',
                                color: 'var(--text-secondary)',
                                transition: 'all 0.2s ease'
                            }}>
                                <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: 'var(--primary-light)' }} />
                                <span style={{ color: 'var(--text-primary)' }}>{firm.name}</span>
                                <span style={{ fontSize: '0.68rem', color: 'var(--text-muted)', borderLeft: '1px solid var(--border-color)', paddingLeft: '0.4rem' }}>{firm.type}</span>
                            </div>
                        ))}
                    </div>
                </section>

                {/* ─── 4 Core Analytical Pillars ─── */}
                <section id="features" style={{ padding: '5rem 0' }}>
                    <div style={{ textAlign: 'center', marginBottom: '3.5rem' }}>
                        <div style={{ color: 'var(--primary-light)', fontWeight: '800', textTransform: 'uppercase', letterSpacing: '0.15em', fontSize: '0.74rem', marginBottom: '0.65rem' }}>
                            Precision Architecture
                        </div>
                        <h2 style={{ fontSize: 'clamp(2rem, 4.5vw, 3rem)', fontWeight: '900', letterSpacing: '-0.04em' }}>
                            Forged for Traders Who Refuse to Blow Accounts
                        </h2>
                        <p style={{ color: 'var(--text-secondary)', maxWidth: '640px', margin: '0.75rem auto 0', fontSize: '0.98rem' }}>
                            Every metric, table, and gauge has been engineered to provide institutional clarity and enforce strict prop firm risk rules.
                        </p>
                    </div>

                    <div style={{
                        display: 'grid',
                        gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
                        gap: '1.5rem'
                    }}>
                        {/* Card 1 */}
                        <div className="glass-card" style={{ padding: '2rem', display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
                            <div style={{
                                width: '46px',
                                height: '46px',
                                borderRadius: '12px',
                                background: 'rgba(99, 102, 241, 0.15)',
                                border: '1px solid rgba(99, 102, 241, 0.3)',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                color: 'var(--primary-light)'
                            }}>
                                <Shield size={22} />
                            </div>
                            <div>
                                <span style={{ fontSize: '0.7rem', fontWeight: '800', color: 'var(--primary-light)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                                    Rule Enforcement
                                </span>
                                <h3 style={{ fontSize: '1.35rem', fontWeight: '800', margin: '0.35rem 0 0.5rem', color: 'var(--text-primary)' }}>
                                    Prop Risk & Drawdown Guard
                                </h3>
                                <p style={{ color: 'var(--text-secondary)', fontSize: '0.88rem', lineHeight: '1.6' }}>
                                    Automatic live monitoring of Daily Loss thresholds and Max Trailing Drawdown. Visual alerts keep you from breaching funded evaluation rules.
                                </p>
                            </div>
                            <div style={{ marginTop: 'auto', borderTop: '1px solid var(--border-color)', paddingTop: '1rem', display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                                <span>Daily Limit: Automated</span>
                                <span className="text-pos font-bold">100% Rule Safe</span>
                            </div>
                        </div>

                        {/* Card 2 */}
                        <div className="glass-card" style={{ padding: '2rem', display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
                            <div style={{
                                width: '46px',
                                height: '46px',
                                borderRadius: '12px',
                                background: 'rgba(6, 182, 212, 0.15)',
                                border: '1px solid rgba(6, 182, 212, 0.3)',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                color: 'var(--accent-light)'
                            }}>
                                <Scale size={22} />
                            </div>
                            <div>
                                <span style={{ fontSize: '0.7rem', fontWeight: '800', color: 'var(--accent-light)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                                    Account Segmentation
                                </span>
                                <h3 style={{ fontSize: '1.35rem', fontWeight: '800', margin: '0.35rem 0 0.5rem', color: 'var(--text-primary)' }}>
                                    Multi-Account Matrix
                                </h3>
                                <p style={{ color: 'var(--text-secondary)', fontSize: '0.88rem', lineHeight: '1.6' }}>
                                    Inspect your Prop Firms, Forward-Testing Demos, and Personal Live Accounts individually or merged together. Test setups without contaminating real stats.
                                </p>
                            </div>
                            <div style={{ marginTop: 'auto', borderTop: '1px solid var(--border-color)', paddingTop: '1rem', display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                                <span>Modes: Together & Solo</span>
                                <span className="text-cyan font-bold">Zero Cross-Bleed</span>
                            </div>
                        </div>

                        {/* Card 3 */}
                        <div className="glass-card" style={{ padding: '2rem', display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
                            <div style={{
                                width: '46px',
                                height: '46px',
                                borderRadius: '12px',
                                background: 'rgba(16, 185, 129, 0.15)',
                                border: '1px solid rgba(16, 185, 129, 0.3)',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                color: 'var(--success)'
                            }}>
                                <Activity size={22} />
                            </div>
                            <div>
                                <span style={{ fontSize: '0.7rem', fontWeight: '800', color: 'var(--success)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                                    Visual Consistency
                                </span>
                                <h3 style={{ fontSize: '1.35rem', fontWeight: '800', margin: '0.35rem 0 0.5rem', color: 'var(--text-primary)' }}>
                                    Prop Trading Calendar
                                </h3>
                                <p style={{ color: 'var(--text-secondary)', fontSize: '0.88rem', lineHeight: '1.6' }}>
                                    Calendar matrix highlighting daily green/red P&L, trade consistency, and weekly returns. Drill down into single days with 1 click.
                                </p>
                            </div>
                            <div style={{ marginTop: 'auto', borderTop: '1px solid var(--border-color)', paddingTop: '1rem', display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                                <span>Calendar: Monthly Heatmap</span>
                                <span className="text-pos font-bold">Daily Streak Guard</span>
                            </div>
                        </div>

                        {/* Card 4 */}
                        <div className="glass-card" style={{ padding: '2rem', display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
                            <div style={{
                                width: '46px',
                                height: '46px',
                                borderRadius: '12px',
                                background: 'rgba(245, 158, 11, 0.15)',
                                border: '1px solid rgba(245, 158, 11, 0.3)',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                color: 'var(--warning)'
                            }}>
                                <Target size={22} />
                            </div>
                            <div>
                                <span style={{ fontSize: '0.7rem', fontWeight: '800', color: 'var(--warning)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                                    Edge Fingerprinting
                                </span>
                                <h3 style={{ fontSize: '1.35rem', fontWeight: '800', margin: '0.35rem 0 0.5rem', color: 'var(--text-primary)' }}>
                                    Session & Setup Analytics
                                </h3>
                                <p style={{ color: 'var(--text-secondary)', fontSize: '0.88rem', lineHeight: '1.6' }}>
                                    Discover whether your true profitability lies in the London Open, New York Session, or Asian consolidation. Uncover high-expectancy setups.
                                </p>
                            </div>
                            <div style={{ marginTop: 'auto', borderTop: '1px solid var(--border-color)', paddingTop: '1rem', display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                                <span>Sessions: NY · London · Asia</span>
                                <span className="text-amber font-bold">Alpha Setup Detection</span>
                            </div>
                        </div>
                    </div>
                </section>

                {/* ─── Institutional Comparison Matrix ─── */}
                <section style={{ padding: '4rem 0', borderTop: '1px solid var(--border-color)' }}>
                    <div style={{ textAlign: 'center', marginBottom: '3rem' }}>
                        <span style={{ fontSize: '0.72rem', fontWeight: '800', color: 'var(--primary-light)', textTransform: 'uppercase', letterSpacing: '0.1em' }}>
                            Institutional Benchmark
                        </span>
                        <h2 style={{ fontSize: 'clamp(1.8rem, 4vw, 2.75rem)', fontWeight: '900', letterSpacing: '-0.03em', marginTop: '0.4rem' }}>
                            Why Prop Traders Upgrade to EdgeForge
                        </h2>
                    </div>

                    <div className="glass-card" style={{ padding: '0', overflow: 'hidden' }}>
                        <div style={{ overflowX: 'auto' }}>
                            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.88rem' }}>
                                <thead>
                                    <tr style={{ background: 'var(--surface-100)', borderBottom: '1px solid var(--border-color)' }}>
                                        <th style={{ padding: '1.1rem 1.5rem', color: 'var(--text-muted)', fontWeight: '700' }}>CAPABILITY</th>
                                        <th style={{ padding: '1.1rem 1.5rem', color: 'var(--text-muted)', fontWeight: '700' }}>EXCEL / NOTION</th>
                                        <th style={{ padding: '1.1rem 1.5rem', color: 'var(--text-muted)', fontWeight: '700' }}>GENERIC JOURNALS</th>
                                        <th style={{ padding: '1.1rem 1.5rem', color: 'var(--primary-light)', fontWeight: '800', background: 'var(--primary-glow-subtle)' }}>EDGEFORGE ENGINE</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {[
                                        { feature: 'Automated Pip & P&L Math', excel: 'Manual Formulas (Prone to Error)', basic: 'Basic Currencies Only', forge: 'Instant Forex, Metals & Indices' },
                                        { feature: 'Live Prop Daily Loss Guard', excel: 'None (Manual post-loss)', basic: 'Rare / Paid Add-on', forge: 'Real-Time Compliance Engine' },
                                        { feature: 'Multi-Account Segmentation', excel: 'Messy Tabs', basic: 'Single Feed Only', forge: 'Together vs Individual Matrix' },
                                        { feature: 'Prop Trading Heatmap Calendar', excel: 'None', basic: 'Static View', forge: 'Full Month Consistency Matrix' },
                                        { feature: 'CSV Ledger Export for Firms', excel: 'Manual Copying', basic: 'Watermarked / Paid', forge: '1-Click Clean CSV Download' },
                                        { feature: 'High-Res Chart Lightbox', excel: 'Broken Links', basic: 'Low Res Storage', forge: 'Instant HD Cloudinary Storage' },
                                    ].map((row, i) => (
                                        <tr key={i} style={{ borderBottom: '1px solid var(--border-color)' }}>
                                            <td style={{ padding: '1rem 1.5rem', fontWeight: '700', color: 'var(--text-primary)' }}>{row.feature}</td>
                                            <td style={{ padding: '1rem 1.5rem', color: 'var(--text-muted)' }}>{row.excel}</td>
                                            <td style={{ padding: '1rem 1.5rem', color: 'var(--text-secondary)' }}>{row.basic}</td>
                                            <td style={{ padding: '1rem 1.5rem', fontWeight: '800', color: 'var(--success)', background: 'rgba(99, 102, 241, 0.04)' }}>
                                                <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                                                    <Check size={16} color="var(--success)" strokeWidth={3} />
                                                    <span>{row.forge}</span>
                                                </div>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    </div>
                </section>

                {/* ─── Frequently Asked Questions Accordion ─── */}
                <section style={{ padding: '4rem 0', maxWidth: '840px', margin: '0 auto' }}>
                    <div style={{ textAlign: 'center', marginBottom: '2.5rem' }}>
                        <span style={{ fontSize: '0.72rem', fontWeight: '800', color: 'var(--primary-light)', textTransform: 'uppercase', letterSpacing: '0.1em' }}>
                            Questions & Answers
                        </span>
                        <h2 style={{ fontSize: '2.2rem', fontWeight: '900', letterSpacing: '-0.03em', marginTop: '0.35rem' }}>
                            Frequently Asked Questions
                        </h2>
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                        {FAQS.map((faq, idx) => {
                            const isOpen = activeFaq === idx;
                            return (
                                <div
                                    key={idx}
                                    className="glass-card"
                                    style={{
                                        padding: '1.25rem 1.5rem',
                                        cursor: 'pointer',
                                        transition: 'all 0.2s ease',
                                        border: isOpen ? '1px solid var(--border-bright)' : '1px solid var(--border-color)'
                                    }}
                                    onClick={() => setActiveFaq(isOpen ? null : idx)}
                                >
                                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '1rem' }}>
                                        <h4 style={{ fontSize: '0.98rem', fontWeight: '800', color: 'var(--text-primary)', margin: 0 }}>
                                            {faq.q}
                                        </h4>
                                        <ChevronDown size={18} style={{ transform: isOpen ? 'rotate(180deg)' : 'rotate(0deg)', transition: 'transform 0.25s ease', color: 'var(--text-muted)' }} />
                                    </div>
                                    {isOpen && (
                                        <p style={{ marginTop: '0.85rem', color: 'var(--text-secondary)', fontSize: '0.88rem', lineHeight: '1.6' }}>
                                            {faq.a}
                                        </p>
                                    )}
                                </div>
                            );
                        })}
                    </div>
                </section>

                {/* ─── Final Call To Action ─── */}
                <section style={{ padding: '4rem 0 2rem' }}>
                    <div className="glass-card" style={{
                        padding: '4rem 2rem',
                        textAlign: 'center',
                        background: 'linear-gradient(135deg, var(--surface-100) 0%, rgba(99, 102, 241, 0.12) 100%)',
                        border: '1px solid var(--border-bright)',
                        borderRadius: 'var(--radius-xl)'
                    }}>
                        <div style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '0.45rem',
                            padding: '0.3rem 0.85rem',
                            borderRadius: '999px',
                            background: 'var(--primary-glow-subtle)',
                            color: 'var(--primary-light)',
                            fontSize: '0.76rem',
                            fontWeight: '800',
                            textTransform: 'uppercase',
                            letterSpacing: '0.06em',
                            marginBottom: '1.5rem'
                        }}>
                            <Flame size={14} /> Start Forging Your Edge
                        </div>

                        <h2 style={{ fontSize: 'clamp(2.2rem, 5vw, 3.5rem)', fontWeight: '900', letterSpacing: '-0.04em', marginBottom: '1rem' }}>
                            Ready to Pass Your Next Funded Challenge?
                        </h2>
                        <p style={{ color: 'var(--text-secondary)', maxWidth: '600px', margin: '0 auto 2.5rem', fontSize: '1.05rem', lineHeight: '1.6' }}>
                            Join hundreds of sovereign traders tracking millions in prop executions. Free access. No credit card required.
                        </p>

                        <div style={{ display: 'flex', gap: '1rem', justifyContent: 'center', flexWrap: 'wrap' }}>
                            <button
                                onClick={() => navigate('/register')}
                                className="btn btn-primary"
                                style={{ padding: '0.9rem 2.5rem', fontSize: '1rem' }}
                            >
                                Forge Free Account <ArrowRight size={18} />
                            </button>
                            <button
                                onClick={() => navigate('/login')}
                                className="btn btn-glass"
                                style={{ padding: '0.9rem 2rem', fontSize: '1rem' }}
                            >
                                Login Node
                            </button>
                        </div>
                    </div>
                </section>
            </div>
        </div>
    );
}
