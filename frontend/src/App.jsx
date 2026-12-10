import React, { useEffect, useState, Suspense, lazy } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, Link, useLocation } from 'react-router-dom';
import { QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ThemeProvider, useTheme } from './context/ThemeContext';
import { AccountProvider } from './context/AccountContext';
import { ToastProvider, useToast } from './context/ToastContext';
import Footer from './components/Footer';
import Logo from './components/Logo';
import Loader from './components/Loader';
import AddTradeModal from './components/AddTradeModal';
import MarketSessionTicker from './components/MarketSessionTicker';
import ErrorBoundary from './components/ErrorBoundary';
import { tradeService, warmupBackend } from './services/api';
import { queryClient, invalidateTradingQueries } from './lib/queryClient';
import { serializeTradePayload } from './lib/tradePayload';
import {
  LayoutDashboard, History, LogOut, User,
  Menu, X, Sun, Moon, Zap, ChevronRight, Shield, Plus,
  TrendingUp, SlidersHorizontal, Calendar, Info
} from 'lucide-react';

// Code-split heavy page views so initial load is lightweight and instant
const Login = lazy(() => import('./pages/Login'));
const Register = lazy(() => import('./pages/Register'));
const ForgotPassword = lazy(() => import('./pages/ForgotPassword'));
const ResetPassword = lazy(() => import('./pages/ResetPassword'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const Trades = lazy(() => import('./pages/Trades'));
const Landing = lazy(() => import('./pages/Landing'));
const Profile = lazy(() => import('./pages/Profile'));
const CalendarPage = lazy(() => import('./pages/CalendarPage'));
const NotFound = lazy(() => import('./pages/NotFound'));

const PrivateRoute = ({ children }) => {
  const { isAuthenticated } = useAuth();
  return isAuthenticated ? children : <Navigate to="/login" replace />;
};

const Navigation = ({ onOpenAddTrade }) => {
  const { logout, isAuthenticated, username } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const location = useLocation();

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 20);
    window.addEventListener('scroll', handleScroll);
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  // Global keyboard shortcut to open trade logger anywhere
  useEffect(() => {
    const handleKeyDown = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        onOpenAddTrade?.();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onOpenAddTrade]);

  const closeSidebar = () => setIsSidebarOpen(false);

  return (
    <>
      <nav className={`glass-nav ${scrolled ? 'scrolled' : ''}`}>
        <div className="nav-inner">
          <div style={{ display: 'flex', alignItems: 'center', gap: '1.25rem' }}>
            <Link to="/" className="nav-brand" onClick={closeSidebar}>
              <Logo size={scrolled ? 30 : 34} />
              <h1>EdgeForge</h1>
            </Link>

            <div className="desktop-only" style={{ alignItems: 'center', gap: '0.4rem' }}>
              {isAuthenticated ? (
                <>
                  <Link to="/" className={`nav-link ${location.pathname === '/' ? 'active' : ''}`}>
                    <LayoutDashboard size={16} /> Dashboard
                  </Link>
                  <Link to="/calendar" className={`nav-link ${location.pathname === '/calendar' ? 'active' : ''}`}>
                    <Calendar size={16} /> Prop Calendar
                  </Link>
                  <Link to="/trades" className={`nav-link ${location.pathname === '/trades' ? 'active' : ''}`}>
                    <History size={16} /> Trade Journal
                  </Link>
                </>
              ) : (
                <>
                  <a href="#features" className="nav-link">Infrastructure</a>
                  <a href="#about" className="nav-link">Benchmark</a>
                </>
              )}
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            {/* Real-time Global Market Sessions Ticker */}
            <div className="desktop-only nav-ticker-wrap">
              <MarketSessionTicker />
            </div>

            <button onClick={toggleTheme} className="theme-toggle" title="Toggle Theme" aria-label="Toggle Theme">
              {theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}
            </button>

            {isAuthenticated ? (
              <>
                <button
                  onClick={() => onOpenAddTrade?.()}
                  className="btn btn-primary desktop-only"
                  style={{ padding: '0.45rem 1rem', fontSize: '0.82rem', gap: '0.45rem' }}
                  title="Quick Log Trade (Shortcut: Ctrl+K)"
                >
                  <Plus size={15} strokeWidth={2.5} />
                  <span>Log Trade</span>
                  <kbd style={{
                    fontSize: '0.64rem',
                    padding: '0.1rem 0.35rem',
                    borderRadius: '4px',
                    background: 'rgba(0, 0, 0, 0.25)',
                    border: '1px solid rgba(255, 255, 255, 0.2)',
                    marginLeft: '0.2rem',
                    fontFamily: 'monospace'
                  }}>⌘K</kbd>
                </button>

                <Link to="/profile" className="user-pill desktop-only" title="Profile & Settings">
                  <div className="user-avatar">
                    <User size={13} color="white" />
                  </div>
                  <span className="user-name">{username || 'Trader'}</span>
                </Link>

                <button
                  type="button"
                  onClick={() => logout()}
                  className="btn btn-glass desktop-only"
                  style={{
                    padding: '0.42rem 0.78rem',
                    fontSize: '0.8rem',
                    gap: '0.4rem',
                    color: 'var(--text-secondary)',
                  }}
                  title="Sign Out"
                >
                  <LogOut size={15} />
                  <span>Sign Out</span>
                </button>
              </>
            ) : (
              <>
                <div className="desktop-only" style={{ display: 'flex', gap: '0.65rem' }}>
                  <Link to="/login" className="btn btn-glass" style={{ padding: '0.45rem 1.15rem', fontSize: '0.85rem' }}>
                    Login
                  </Link>
                  <Link to="/register" className="btn btn-primary" style={{ padding: '0.45rem 1.35rem', fontSize: '0.85rem' }}>
                    Forge Access
                  </Link>
                </div>
                <Link to="/login" className="btn btn-glass mobile-only" style={{ padding: '0.35rem 0.75rem', fontSize: '0.78rem' }}>
                  Login
                </Link>
              </>
            )}

            <button onClick={() => setIsSidebarOpen(true)} className="theme-toggle mobile-only" aria-label="Open Menu">
              <Menu size={19} />
            </button>
          </div>
        </div>
      </nav>

      {isAuthenticated && (
        <nav className="mobile-bottom-nav" aria-label="Primary Mobile Navigation">
          <Link to="/" className={`mobile-bottom-item ${location.pathname === '/' ? 'active' : ''}`} onClick={closeSidebar}>
            <LayoutDashboard size={19} />
            <span>Home</span>
          </Link>
          <Link to="/calendar" className={`mobile-bottom-item ${location.pathname === '/calendar' ? 'active' : ''}`} onClick={closeSidebar}>
            <Calendar size={19} />
            <span>Calendar</span>
          </Link>
          <button
            type="button"
            onClick={() => { closeSidebar(); onOpenAddTrade?.(); }}
            className="mobile-bottom-item mobile-bottom-action"
            aria-label="Log Trade"
          >
            <span className="mobile-bottom-plus">
              <Plus size={19} strokeWidth={2.5} />
            </span>
            <span>Log</span>
          </button>
          <Link to="/trades" className={`mobile-bottom-item ${location.pathname === '/trades' ? 'active' : ''}`} onClick={closeSidebar}>
            <History size={19} />
            <span>Journal</span>
          </Link>
          <Link to="/profile" className={`mobile-bottom-item ${location.pathname === '/profile' ? 'active' : ''}`} onClick={closeSidebar}>
            <User size={19} />
            <span>Profile</span>
          </Link>
        </nav>
      )}

      {/* Mobile Sidebar */}
      {isSidebarOpen && (
        <>
          <div className="sidebar-overlay" onClick={closeSidebar} />
          <aside className="sidebar">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2.5rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
                <div style={{
                  width: '40px',
                  height: '40px',
                  borderRadius: 'var(--radius-md)',
                  background: 'linear-gradient(135deg, var(--primary), var(--accent))',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}>
                  <User size={20} color="white" />
                </div>
                <div>
                  <div style={{ fontWeight: '800', fontSize: '1rem', color: 'var(--text-primary)' }}>{username || 'Trader'}</div>
                  <div style={{ fontSize: '0.72rem', fontWeight: '700', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Trader Account</div>
                </div>
              </div>
              <button onClick={closeSidebar} className="theme-toggle" style={{ border: 'none' }}>
                <X size={19} />
              </button>
            </div>

            <div style={{ marginBottom: '1.5rem', display: 'flex', justifyContent: 'center' }}>
              <MarketSessionTicker />
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem', flex: 1 }}>
              {isAuthenticated ? (
                <>
                  <button
                    onClick={() => { closeSidebar(); onOpenAddTrade?.(); }}
                    className="btn btn-primary"
                    style={{ width: '100%', marginBottom: '1rem', padding: '0.75rem', justifyContent: 'center' }}
                  >
                    <Plus size={16} /> Quick Log Trade
                  </button>
                  <Link to="/" className={`nav-link ${location.pathname === '/' ? 'active' : ''}`} style={{ padding: '0.85rem 1rem' }} onClick={closeSidebar}>
                    <LayoutDashboard size={18} /><span>Dashboard</span>
                    <ChevronRight size={15} style={{ marginLeft: 'auto', opacity: 0.4 }} />
                  </Link>
                  <Link to="/calendar" className={`nav-link ${location.pathname === '/calendar' ? 'active' : ''}`} style={{ padding: '0.85rem 1rem' }} onClick={closeSidebar}>
                    <Calendar size={18} /><span>Prop Calendar</span>
                    <ChevronRight size={15} style={{ marginLeft: 'auto', opacity: 0.4 }} />
                  </Link>
                  <Link to="/trades" className={`nav-link ${location.pathname === '/trades' ? 'active' : ''}`} style={{ padding: '0.85rem 1rem' }} onClick={closeSidebar}>
                    <History size={18} /><span>Trade History</span>
                    <ChevronRight size={15} style={{ marginLeft: 'auto', opacity: 0.4 }} />
                  </Link>
                  <Link to="/profile" className={`nav-link ${location.pathname === '/profile' ? 'active' : ''}`} style={{ padding: '0.85rem 1rem' }} onClick={closeSidebar}>
                    <User size={18} /><span>Profile & Account</span>
                    <ChevronRight size={15} style={{ marginLeft: 'auto', opacity: 0.4 }} />
                  </Link>
                </>
              ) : (
                <>
                  <a href="#features" className="nav-link" style={{ padding: '0.85rem 1rem' }} onClick={closeSidebar}>
                    <Zap size={18} /><span>Infrastructure</span>
                    <ChevronRight size={15} style={{ marginLeft: 'auto', opacity: 0.4 }} />
                  </a>
                  <a href="#about" className="nav-link" style={{ padding: '0.85rem 1rem' }} onClick={closeSidebar}>
                    <Info size={18} /><span>Overview</span>
                    <ChevronRight size={15} style={{ marginLeft: 'auto', opacity: 0.4 }} />
                  </a>
                  <Link to="/login" className="nav-link" style={{ padding: '0.85rem 1rem' }} onClick={closeSidebar}>
                    <Shield size={18} /><span>Login Node</span>
                    <ChevronRight size={15} style={{ marginLeft: 'auto', opacity: 0.4 }} />
                  </Link>
                </>
              )}
            </div>

            <div style={{ borderTop: '1px solid var(--border-color)', paddingTop: '1.5rem', marginTop: 'auto' }}>
              {isAuthenticated ? (
                <button
                  onClick={() => { logout(); closeSidebar(); }}
                  className="btn"
                  style={{ width: '100%', background: 'var(--danger-bg)', color: 'var(--danger)', fontSize: '0.85rem', padding: '0.75rem', justifyContent: 'center' }}
                >
                  <LogOut size={16} /> Sign Out
                </button>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
                  <Link to="/login" onClick={closeSidebar} className="btn btn-glass" style={{ width: '100%', padding: '0.75rem', justifyContent: 'center' }}>
                    Login Node
                  </Link>
                  <Link to="/register" onClick={closeSidebar} className="btn btn-primary" style={{ width: '100%', padding: '0.75rem', justifyContent: 'center' }}>
                    Forge Access
                  </Link>
                </div>
              )}
            </div>
          </aside>
        </>
      )}
    </>
  );
};

const AppContent = () => {
  const { isAuthenticated } = useAuth();
  const toast = useToast();
  const [isGlobalModalOpen, setIsGlobalModalOpen] = useState(false);
  const [isSavingTrade, setIsSavingTrade] = useState(false);

  useEffect(() => {
    // Wake up backend immediately on visitor hit
    warmupBackend();
  }, []);

  const handleGlobalSaveTrade = async (tradeData) => {
    try {
      setIsSavingTrade(true);
      const dataToSend = serializeTradePayload(tradeData);
      await tradeService.createTrade(dataToSend);
      setIsGlobalModalOpen(false);
      await invalidateTradingQueries();
      toast.success('Trade logged to sovereign ledger.');
    } catch (err) {
      console.error('Failed to save trade:', err);
      const detail = err.response?.data ? Object.values(err.response.data).flat().join(' ') : '';
      toast.error(detail || 'Failed to save trade.');
    } finally {
      setIsSavingTrade(false);
    }
  };

  return (
    <div className={`main-content ${isAuthenticated ? 'has-mobile-bottom-nav' : ''}`}>
      <Navigation onOpenAddTrade={() => setIsGlobalModalOpen(true)} />
      <Suspense fallback={<Loader text="Synchronizing Node Interface" fullScreen />}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route path="/" element={<HomeLoader onOpenAddTrade={() => setIsGlobalModalOpen(true)} />} />
          <Route path="/calendar" element={<PrivateRoute><CalendarPage onOpenAddTrade={() => setIsGlobalModalOpen(true)} /></PrivateRoute>} />
          <Route path="/trades" element={<PrivateRoute><Trades onOpenAddTrade={() => setIsGlobalModalOpen(true)} /></PrivateRoute>} />
          <Route path="/profile" element={<PrivateRoute><Profile /></PrivateRoute>} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </Suspense>
      <Footer />

      {isAuthenticated && (
        <AddTradeModal
          isOpen={isGlobalModalOpen}
          onClose={() => setIsGlobalModalOpen(false)}
          onSave={handleGlobalSaveTrade}
          isSaving={isSavingTrade}
        />
      )}
    </div>
  );
};

const HomeLoader = ({ onOpenAddTrade }) => {
  const { isAuthenticated } = useAuth();
  return isAuthenticated ? <Dashboard onOpenAddTrade={onOpenAddTrade} /> : <Landing />;
};

function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <ThemeProvider>
            <ToastProvider>
              <AccountProvider>
                <Router>
                  <AppContent />
                </Router>
              </AccountProvider>
            </ToastProvider>
          </ThemeProvider>
        </AuthProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  );
}

export default App;
