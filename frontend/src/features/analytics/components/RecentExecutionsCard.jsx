import React from 'react';
import { Link } from 'react-router-dom';
import { Calendar as CalendarIcon, ChevronRight, Plus } from 'lucide-react';
import { motion } from 'framer-motion';
import { SessionBadge } from '../../trades/components/Badges';

const MotionDiv = motion.div;

export default function RecentExecutionsCard({ recentTrades = [], onOpenAddTrade }) {
    return (
        <MotionDiv
            className="glass-card dash-journal-card"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35 }}
        >
            <div className="dash-box-header" style={{ marginBottom: '1rem' }}>
                <div>
                    <h3 className="dash-box-title">Recent Executions</h3>
                    <p className="dash-box-subtitle">Latest recorded trades from your sovereign journal</p>
                </div>
                <Link to="/trades" className="btn btn-glass btn-sm-action">
                    View Full Journal <ChevronRight size={14} />
                </Link>
            </div>

            <div className="dash-journal-table">
                {recentTrades.filter(Boolean).slice(0, 5).map((trade, tIdx) => {
                    const isWin = trade.outcome === 'WIN' || Number(trade.profit_loss) > 0;
                    const isLoss = trade.outcome === 'LOSS' || Number(trade.profit_loss) < 0;
                    const isBuy = trade.buy_sell === 'BUY';
                    const pnlPos = Number(trade.profit_loss || 0) >= 0;

                    return (
                        <div key={trade.id || tIdx} className="dash-journal-row">
                            <div className="dash-j-col-pair">
                                <span className={`dash-j-side-pill ${isBuy ? 'side-buy' : 'side-sell'}`}>
                                    {trade.buy_sell}
                                </span>
                                <div>
                                    <span className="dash-j-pair font-bold">{trade.market_pair}</span>
                                    <span className="dash-j-date font-tabular">
                                        {trade.trade_date ? new Date(trade.trade_date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : '—'}
                                    </span>
                                </div>
                            </div>

                            <div className="dash-j-col-session">
                                {trade.trading_session && <SessionBadge session={trade.trading_session} />}
                            </div>

                            <div className="dash-j-col-pnl font-tabular">
                                <span className={`dash-j-pnl-val ${pnlPos ? 'text-pos' : 'text-neg'}`}>
                                    {pnlPos ? '+' : ''}${Number(trade.profit_loss || 0).toLocaleString('en-US', { minimumFractionDigits: 2 })}
                                </span>
                                <span className="dash-j-pips-sub">
                                    {trade.pips != null ? `${trade.pips} pips` : '—'}
                                </span>
                            </div>

                            <div className="dash-j-col-badge">
                                <span className={`dash-j-outcome-pill ${isWin ? 'pill-pos' : isLoss ? 'pill-neg' : 'pill-amber'}`}>
                                    {trade.outcome || (pnlPos ? 'WIN' : 'LOSS')}
                                </span>
                            </div>
                        </div>
                    );
                })}

                {recentTrades.length === 0 && (
                    <div
                        className="dash-empty-onboarding"
                        style={{
                            padding: '3rem 1.5rem',
                            textAlign: 'center',
                            display: 'flex',
                            flexDirection: 'column',
                            alignItems: 'center',
                            background: 'var(--surface-50)',
                            border: '1px dashed var(--border-bright)',
                            borderRadius: 'var(--radius-lg)',
                            margin: '0.75rem 0',
                        }}
                    >
                        <div
                            style={{
                                width: '50px',
                                height: '50px',
                                borderRadius: '14px',
                                background: 'var(--primary-glow-subtle)',
                                border: '1px solid rgba(99, 102, 241, 0.3)',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                color: 'var(--primary-light)',
                                marginBottom: '1rem',
                            }}
                        >
                            <Plus size={22} strokeWidth={2.5} />
                        </div>
                        <h4 style={{ fontSize: '1.15rem', fontWeight: '800', color: 'var(--text-primary)', marginBottom: '0.4rem' }}>
                            Ledger Node Ready for Execution
                        </h4>
                        <p style={{ color: 'var(--text-secondary)', fontSize: '0.86rem', maxWidth: '440px', lineHeight: '1.55', marginBottom: '1.5rem' }}>
                            No trades recorded in this environment yet. Log your first execution to trigger real-time equity curves, win-rate analytics, and prop risk compliance tracking.
                        </p>
                        <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', justifyContent: 'center' }}>
                            <button
                                onClick={() => onOpenAddTrade?.()}
                                className="btn btn-primary"
                                style={{ padding: '0.6rem 1.35rem', fontSize: '0.86rem' }}
                            >
                                <Plus size={15} strokeWidth={2.5} /> Log First Trade (⌘K)
                            </button>
                            <Link to="/calendar" className="btn btn-glass" style={{ padding: '0.6rem 1.2rem', fontSize: '0.86rem' }}>
                                <CalendarIcon size={15} /> Open Prop Calendar
                            </Link>
                        </div>
                    </div>
                )}
            </div>
        </MotionDiv>
    );
}
