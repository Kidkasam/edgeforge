import { Link } from 'react-router-dom';
import {
    ArrowRight, BarChart3, BookOpen, Calendar,
    History, Layers, LayoutDashboard, Play, Upload,
} from 'lucide-react';
import Logo from '../../components/Logo';

const DAILY_BARS = [
    { x: 10, h: 12, up: true },
    { x: 20, h: 18, up: false },
    { x: 30, h: 32, up: true },
    { x: 40, h: 20, up: true },
    { x: 50, h: 14, up: false },
    { x: 60, h: 28, up: true },
    { x: 70, h: 16, up: true },
    { x: 80, h: 42, up: true },
    { x: 90, h: 22, up: false },
    { x: 100, h: 26, up: true },
    { x: 110, h: 38, up: true },
    { x: 120, h: 15, up: true },
    { x: 130, h: 11, up: false },
    { x: 140, h: 46, up: true },
    { x: 150, h: 24, up: true },
    { x: 160, h: 19, up: false },
    { x: 170, h: 34, up: true },
    { x: 180, h: 52, up: true },
    { x: 190, h: 21, up: true },
    { x: 200, h: 13, up: false },
    { x: 210, h: 31, up: true },
    { x: 220, h: 48, up: true },
    { x: 230, h: 18, up: true },
    { x: 240, h: 14, up: false },
    { x: 250, h: 41, up: true },
    { x: 260, h: 35, up: true },
    { x: 270, h: 27, up: true },
    { x: 280, h: 54, up: true },
];

export default function LandingHero() {
    return (
        <header className="ef-hero" id="top" aria-labelledby="hero-title">
            <div className="ef-wrap ef-hero-copy">
                <p className="ef-kicker">Trading journal &amp; risk analytics</p>

                <h1 id="hero-title" className="ef-hero-title">
                    Track Every Rule. Keep Your Edge.
                </h1>

                <p className="ef-hero-sub">
                    Log executions with decimal precision, monitor timezone-aware prop-firm drawdown limits, import broker statements, and measure every mistake in dollars.
                </p>

                <div className="ef-hero-ctas">
                    <Link to="/register" className="btn btn-primary ef-hero-cta-primary">
                        Get started <ArrowRight size={15} />
                    </Link>
                    <Link to="/login" className="btn btn-glass ef-hero-cta-secondary">
                        Sign in
                    </Link>
                </div>

                <p className="ef-hero-proof">
                    Read-only journaling · Per-user isolation · Multi-account ready
                </p>
            </div>

            <div className="ef-wrap ef-frame-wrap">
                <div
                    className="ef-device"
                    role="img"
                    aria-label="Sample EdgeForge dashboard showing Net P&L, Win Rate, Profit Factor, Avg R, Daily Loss Buffer, and equity curve"
                >
                    <div className="ef-dbar">
                        <span>Workspace preview · Sample data</span>
                        <span className="font-tabular">NY / London · 17:00 rollover</span>
                    </div>

                    <div className="ef-ud">
                        <aside className="ef-ud-side">
                            <div className="ef-ud-brand">
                                <Logo size={20} />
                                <span>EdgeForge</span>
                            </div>
                            <div className="ef-ud-navs">
                                <span className="ef-ud-nav on"><LayoutDashboard size={13} /> Dashboard</span>
                                <span className="ef-ud-nav"><History size={13} /> Journal</span>
                                <span className="ef-ud-nav"><Calendar size={13} /> Calendar</span>
                                <span className="ef-ud-nav"><BarChart3 size={13} /> Analytics</span>
                                <span className="ef-ud-nav"><Play size={13} /> Backtest</span>
                                <span className="ef-ud-nav"><Layers size={13} /> Playbooks</span>
                                <span className="ef-ud-nav"><BookOpen size={13} /> Notebook</span>
                                <span className="ef-ud-nav"><Upload size={13} /> Import</span>
                            </div>
                        </aside>

                        <div className="ef-ud-main">
                            <div className="ef-ud-top">
                                <div>
                                    <div className="ef-ud-heading">Performance Overview</div>
                                    <div className="ef-ud-meta">All accounts · 24 trades logged</div>
                                </div>
                                <div className="ef-ud-scope">Prop Firm · Evaluation</div>
                            </div>

                            <div className="ef-ud-kpis">
                                <div className="ef-ud-kpi">
                                    <span className="ef-ud-k">Net P&amp;L</span>
                                    <span className="ef-ud-v font-tabular text-pos">+$4,820.50</span>
                                    <span className="ef-ud-s font-tabular">Best +$1,420 · Worst -$380</span>
                                </div>
                                <div className="ef-ud-kpi">
                                    <span className="ef-ud-k">Win Rate</span>
                                    <span className="ef-ud-v font-tabular">64.2%</span>
                                    <span className="ef-ud-s font-tabular">15W · 8L · 1BE</span>
                                </div>
                                <div className="ef-ud-kpi">
                                    <span className="ef-ud-k">Profit Factor</span>
                                    <span className="ef-ud-v font-tabular">2.48x</span>
                                    <span className="ef-ud-s font-tabular">Avg Win $410 · Avg Loss -$195</span>
                                </div>
                                <div className="ef-ud-kpi">
                                    <span className="ef-ud-k">Daily Loss Buffer</span>
                                    <span className="ef-ud-v font-tabular text-pos">$2,150.00</span>
                                    <span className="ef-ud-s font-tabular">Compliant · $2,500 limit</span>
                                </div>
                            </div>

                            <div className="ef-ud-charts">
                                <div className="ef-ud-panel">
                                    <div className="ef-ud-ch">
                                        <span>Account Equity Curve</span>
                                        <span className="font-tabular">Cumulative USD</span>
                                    </div>
                                    <svg className="ef-ud-svg" viewBox="0 0 320 120" preserveAspectRatio="none" aria-hidden="true">
                                        <line x1="0" y1="30" x2="320" y2="30" stroke="var(--border-color)" strokeWidth="1" />
                                        <line x1="0" y1="60" x2="320" y2="60" stroke="var(--border-color)" strokeWidth="1" />
                                        <line x1="0" y1="90" x2="320" y2="90" stroke="var(--border-color)" strokeWidth="1" />
                                        <path
                                            d="M0 94 L32 88 L64 92 L96 76 L128 80 L160 62 L192 54 L224 44 L256 36 L288 26 L320 20 L320 120 L0 120 Z"
                                            fill="var(--primary)"
                                            fillOpacity="0.09"
                                        />
                                        <path
                                            d="M0 94 L32 88 L64 92 L96 76 L128 80 L160 62 L192 54 L224 44 L256 36 L288 26 L320 20"
                                            fill="none"
                                            stroke="var(--primary)"
                                            strokeWidth="2"
                                        />
                                    </svg>
                                </div>

                                <div className="ef-ud-panel">
                                    <div className="ef-ud-ch">
                                        <span>Daily P&amp;L</span>
                                        <span className="font-tabular">28 sessions</span>
                                    </div>
                                    <svg className="ef-ud-svg" viewBox="0 0 296 120" preserveAspectRatio="none" aria-hidden="true">
                                        <line x1="0" y1="88" x2="296" y2="88" stroke="var(--border-bright)" strokeWidth="1" />
                                        {DAILY_BARS.map((bar) => (
                                            <rect
                                                key={bar.x}
                                                x={bar.x}
                                                y={bar.up ? 88 - bar.h : 88}
                                                width="6"
                                                height={bar.h}
                                                rx="1"
                                                fill={bar.up ? 'var(--success)' : 'var(--danger)'}
                                                fillOpacity="0.82"
                                            />
                                        ))}
                                    </svg>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </header>
    );
}
