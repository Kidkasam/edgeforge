import React, { useEffect, useState, Suspense, lazy } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, Link, useLocation } from 'react-router-dom';
import { QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import { AccountProvider } from './context/AccountContext';
import { ToastProvider } from './context/ToastContext';
import { useAuth } from './hooks/useAuth';
import { useTheme } from './hooks/useTheme';
import { useToast } from './hooks/useToast';
import Footer from './components/Footer';
import Logo from './components/Logo';
import Loader from './components/Loader';
import AddTradeModal from './components/AddTradeModal';
import MarketSessionTicker from './components/MarketSessionTicker';
import NotificationsBell from './components/NotificationsBell';
import ErrorBoundary from './components/ErrorBoundary';
import { tradeService } from './services/api';
import { serializeTradePayload } from './lib/tradePayload';
import { invalidateTradingQueries, queryClient } from './lib/queryClient';
import {
  LayoutDashboard, History, LogOut, User,
  Menu, X, Sun, Moon, Zap, ChevronRight, Shield, Plus,
  Calendar, Info, BarChart3, BookOpen, Layers, Upload, ChevronDown, Play
} from 'lucide-react';

// Code-split heavy page views so initial load is lightweight and instant
const Login = lazy(() => import('./pages/Login'));
const Register = lazy(() => import('./pages/Register'));
const VerifyEmail = lazy(() => import('./pages/VerifyEmail'));
const ForgotPassword = lazy(() => import('./pages/ForgotPassword'));
const ResetPassword = lazy(() => import('./pages/ResetPassword'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const Trades = lazy(() => import('./pages/Trades'));
const Landing = lazy(() => import('./pages/Landing'));
const Profile = lazy(() => import('./pages/Profile'));
const CalendarPage = lazy(() => import('./pages/CalendarPage'));
const ExecutionAnalyticsPage = lazy(() => import('./pages/ExecutionAnalyticsPage'));
const PlaybooksPage = lazy(() => import('./pages/PlaybooksPage'));
const NotebookPage = lazy(() => import('./pages/NotebookPage'));
const ImportPage = lazy(() => import('./pages/ImportPage'));
const BacktestPage = lazy(() => import('./pages/BacktestPage'));
const PublicSharePage = lazy(() => import('./pages/PublicSharePage'));
const NotFound = lazy(() => import('./pages/NotFound'));

const PrivateRoute = ({ children }) => {
  const { isAuthenticated, isInitializing } = useAuth();
  if (isInitializing) return <Loader text="Restoring Secure Session" fullScreen />;
  return isAuthenticated ? children : <Navigate to="/login" replace />;
};

const Navigation = ({ onOpenAddTrade }) => {
  const { logout, isAuthenticated, username } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const [isToolsOpen, setIsToolsOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [navInk, setNavInk] = useState({ opacity: 0, width: 0, x: 0 });
  const navLinksRef = React.useRef(null);
  const toolsRef = React.useRef(null);
  const location = useLocation();

  const moveNavInk = (target) => {
    const container = navLinksRef.current;
    if (!target || !container) {
      setNavInk((prev) => ({ ...prev, opacity: 0 }));
      return;
    }
    const tRect = target.getBoundingClientRect();
    const cRect = container.getBoundingClientRect();
    setNavInk({ opacity: 1, width: tRect.width, x: tRect.left - cRect.left });
  };

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 20);
    window.addEventListener('scroll', handleScroll);
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  useEffect(() => {
    if (!isToolsOpen) return undefined;
    const handleClickOutside = (e) => {
      if (toolsRef.current && !toolsRef.current.contains(e.target)) {
        setIsToolsOpen(false);
      }
    };
    const handleEsc = (e) => {
      if (e.key === 'Escape') setIsToolsOpen(false);
    };
    document.addEventListener('mousedown', handleClickOutside);
    window.addEventListener('keydown', handleEsc);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      window.removeEventListener('keydown', handleEsc);
    };
  }, [isToolsOpen]);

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
          <div className="nav-left-group">
            <Link to="/" className="nav-brand" onClick={closeSidebar}>
              <Logo size={scrolled ? 30 : 34} />
              <h1>EdgeForge</h1>
            </Link>

            <div
              ref={navLinksRef}
              className="desktop-only nav-desktop-links"
              onMouseLeave={() => moveNavInk(null)}
            >
              {isAuthenticated ? (
                <>
                  <Link to="/" className={`nav-link ${location.pathname === '/' ? 'active' : ''}`}>
                    <LayoutDashboard size={15} /> Dashboard
                  </Link>
                  <Link to="/calendar" className={`nav-link ${location.pathname === '/calendar' ? 'active' : ''}`}>
                    <Calendar size={15} /> Calendar
                  </Link>
                  <Link to="/trades" className={`nav-link ${location.pathname === '/trades' ? 'active' : ''}`}>
                    <History size={15} /> Journal
                  </Link>
                  <Link to="/analytics" className={`nav-link ${location.pathname === '/analytics' ? 'active' : ''}`}>
                    <BarChart3 size={15} /> Analytics
                  </Link>
                  <Link to="/backtest" className={`nav-link ${location.pathname === '/backtest' ? 'active' : ''}`}>
                    <Play size={15} /> Backtest
                  </Link>
                  <div ref={toolsRef} className="nav-more-wrap">
                    <button
                      type="button"
                      className={`nav-link ${['/playbooks', '/notebook', '/import'].includes(location.pathname) ? 'active' : ''}`}
                      onClick={() => setIsToolsOpen((p) => !p)}
                      aria-expanded={isToolsOpen}
                      aria-haspopup="menu"
                    >
                      Tools <ChevronDown size={14} />
                    </button>
                    {isToolsOpen && (
                      <div className="nav-more-menu" role="menu" onClick={() => setIsToolsOpen(false)}>
                        <Link to="/playbooks" className={`nav-link ${location.pathname === '/playbooks' ? 'active' : ''}`} role="menuitem"><Layers size={15} /> Playbooks</Link>
                        <Link to="/notebook" className={`nav-link ${location.pathname === '/notebook' ? 'active' : ''}`} role="menuitem"><BookOpen size={15} /> Notebook</Link>
                        <Link to="/import" className={`nav-link ${location.pathname === '/import' ? 'active' : ''}`} role="menuitem"><Upload size={15} /> Import CSV</Link>
                      </div>
                    )}
                  </div>
                </>
              ) : (
                <>
                  <a href="#capabilities" className="nav-link" onMouseEnter={(e) => moveNavInk(e.currentTarget)} onFocus={(e) => moveNavInk(e.currentTarget)}>Capabilities</a>
                  <a href="#how" className="nav-link" onMouseEnter={(e) => moveNavInk(e.currentTarget)} onFocus={(e) => moveNavInk(e.currentTarget)}>How it works</a>
                  <a href="#features" className="nav-link" onMouseEnter={(e) => moveNavInk(e.currentTarget)} onFocus={(e) => moveNavInk(e.currentTarget)}>Modules</a>
                  <a href="#faq" className="nav-link" onMouseEnter={(e) => moveNavInk(e.currentTarget)} onFocus={(e) => moveNavInk(e.currentTarget)}>FAQ</a>
                  <span
                    className="nav-ink"
                    aria-hidden="true"
                    style={{
                      opacity: navInk.opacity,
                      width: `${navInk.width}px`,
                      transform: `translateX(${navInk.x}px)`,
                    }}
                  />
                </>
              )}
            </div>
          </div>

          <div className="nav-right-group">
            {/* Real-time Global Market Sessions Ticker */}
            <div className="desktop-only nav-ticker-wrap">
              <MarketSessionTicker />
            </div>

            <button type="button" onClick={toggleTheme} className="theme-toggle" title="Toggle Theme" aria-label="Toggle Theme">
              {theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}
            </button>

            {isAuthenticated && <NotificationsBell />}

            {isAuthenticated ? (
              <>
                <button
                  type="button"
                  onClick={() => onOpenAddTrade?.()}
                  className="btn btn-primary desktop-only nav-log-trade-btn"
                  title="Quick Log Trade (Shortcut: Ctrl+K)"
                >
                  <Plus size={15} strokeWidth={2.5} />
                  <span className="nav-log-trade-label">Log Trade</span>
                  <kbd className="nav-kbd-hint">Ctrl+K</kbd>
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
                  className="btn btn-glass desktop-only nav-signout-btn"
                  title="Sign Out"
                  aria-label="Sign Out"
                >
                  <LogOut size={15} />
                  <span className="nav-signout-label">Sign Out</span>
                </button>
              </>
            ) : (
              <>
                <div className="desktop-only nav-desktop-auth">
                  <Link to="/login" className="btn btn-glass nav-auth-glass-btn">
                    Login
                  </Link>
                  <Link to="/register" className="btn btn-primary nav-auth-primary-btn">
                    Forge Access
                  </Link>
                </div>
                <Link to="/login" className="btn btn-glass mobile-only nav-auth-mobile-btn">
                  Login
                </Link>
              </>
            )}

            <button type="button" onClick={() => setIsSidebarOpen(true)} className="theme-toggle mobile-only" aria-label="Open Menu">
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
            <div className="sidebar-header">
              <div className="sidebar-user-block">
                <div className="sidebar-avatar-box">
                  <User size={20} color="white" />
                </div>
                <div>
                  <div className="sidebar-username">{username || 'Trader'}</div>
                  <div className="sidebar-role-badge">Trader Account</div>
                </div>
              </div>
              <button type="button" onClick={closeSidebar} className="theme-toggle sidebar-close-btn" aria-label="Close Menu">
                <X size={19} />
              </button>
            </div>

            <div className="sidebar-ticker-row">
              <MarketSessionTicker />
            </div>

            <div className="sidebar-nav-list">
              {isAuthenticated ? (
                <>
                  <button
                    type="button"
                    onClick={() => { closeSidebar(); onOpenAddTrade?.(); }}
                    className="btn btn-primary sidebar-quick-btn"
                  >
                    <Plus size={16} /> Quick Log Trade
                  </button>
                  <Link to="/" className={`nav-link sidebar-nav-link ${location.pathname === '/' ? 'active' : ''}`} onClick={closeSidebar}>
                    <LayoutDashboard size={18} /><span>Dashboard</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </Link>
                  <Link to="/calendar" className={`nav-link sidebar-nav-link ${location.pathname === '/calendar' ? 'active' : ''}`} onClick={closeSidebar}>
                    <Calendar size={18} /><span>Prop Calendar</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </Link>
                  <Link to="/trades" className={`nav-link sidebar-nav-link ${location.pathname === '/trades' ? 'active' : ''}`} onClick={closeSidebar}>
                    <History size={18} /><span>Trade History</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </Link>
                  <Link to="/analytics" className={`nav-link sidebar-nav-link ${location.pathname === '/analytics' ? 'active' : ''}`} onClick={closeSidebar}>
                    <BarChart3 size={18} /><span>Execution Analytics</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </Link>
                  <Link to="/backtest" className={`nav-link sidebar-nav-link ${location.pathname === '/backtest' ? 'active' : ''}`} onClick={closeSidebar}>
                    <Play size={18} /><span>FX Replay Backtest</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </Link>
                  <Link to="/playbooks" className={`nav-link sidebar-nav-link ${location.pathname === '/playbooks' ? 'active' : ''}`} onClick={closeSidebar}>
                    <Layers size={18} /><span>Playbooks & Mistakes</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </Link>
                  <Link to="/notebook" className={`nav-link sidebar-nav-link ${location.pathname === '/notebook' ? 'active' : ''}`} onClick={closeSidebar}>
                    <BookOpen size={18} /><span>Daily Notebook & News</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </Link>
                  <Link to="/import" className={`nav-link sidebar-nav-link ${location.pathname === '/import' ? 'active' : ''}`} onClick={closeSidebar}>
                    <Upload size={18} /><span>Import Broker CSV</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </Link>
                  <Link to="/profile" className={`nav-link sidebar-nav-link ${location.pathname === '/profile' ? 'active' : ''}`} onClick={closeSidebar}>
                    <User size={18} /><span>Profile & Account</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </Link>
                </>
              ) : (
                <>
                  <a href="#capabilities" className="nav-link sidebar-nav-link" onClick={closeSidebar}>
                    <Zap size={18} /><span>Capabilities</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </a>
                  <a href="#how" className="nav-link sidebar-nav-link" onClick={closeSidebar}>
                    <Info size={18} /><span>How it works</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </a>
                  <a href="#features" className="nav-link sidebar-nav-link" onClick={closeSidebar}>
                    <Layers size={18} /><span>Modules</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </a>
                  <a href="#faq" className="nav-link sidebar-nav-link" onClick={closeSidebar}>
                    <BarChart3 size={18} /><span>FAQ</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </a>
                  <Link to="/login" className="nav-link sidebar-nav-link" onClick={closeSidebar}>
                    <Shield size={18} /><span>Sign In</span>
                    <ChevronRight size={15} className="sidebar-chevron" />
                  </Link>
                </>
              )}
            </div>

            <div className="sidebar-footer">
              {isAuthenticated ? (
                <button
                  type="button"
                  onClick={() => { logout(); closeSidebar(); }}
                  className="btn sidebar-signout-btn"
                >
                  <LogOut size={16} /> Sign Out
                </button>
              ) : (
                <div className="sidebar-auth-stack">
                  <Link to="/login" onClick={closeSidebar} className="btn btn-glass sidebar-auth-btn">
                    Login Node
                  </Link>
                  <Link to="/register" onClick={closeSidebar} className="btn btn-primary sidebar-auth-btn">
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
  const location = useLocation();
  const toast = useToast();
  const [isGlobalModalOpen, setIsGlobalModalOpen] = useState(false);
  const [isSavingTrade, setIsSavingTrade] = useState(false);
  const isLandingRoute = !isAuthenticated && location.pathname === '/';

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
    <div className={`main-content ${isAuthenticated ? 'has-mobile-bottom-nav' : ''} ${isLandingRoute ? 'is-landing-bleed' : ''}`}>
      <Navigation onOpenAddTrade={() => setIsGlobalModalOpen(true)} />
      <Suspense fallback={<Loader text="Synchronizing Node Interface" fullScreen />}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/verify-email" element={<VerifyEmail />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route path="/" element={<HomeLoader onOpenAddTrade={() => setIsGlobalModalOpen(true)} />} />
          <Route path="/calendar" element={<PrivateRoute><CalendarPage onOpenAddTrade={() => setIsGlobalModalOpen(true)} /></PrivateRoute>} />
          <Route path="/trades" element={<PrivateRoute><Trades onOpenAddTrade={() => setIsGlobalModalOpen(true)} /></PrivateRoute>} />
          <Route path="/analytics" element={<PrivateRoute><ExecutionAnalyticsPage /></PrivateRoute>} />
          <Route path="/playbooks" element={<PrivateRoute><PlaybooksPage /></PrivateRoute>} />
          <Route path="/notebook" element={<PrivateRoute><NotebookPage /></PrivateRoute>} />
          <Route path="/import" element={<PrivateRoute><ImportPage /></PrivateRoute>} />
          <Route path="/backtest" element={<PrivateRoute><BacktestPage /></PrivateRoute>} />
          <Route path="/share/:token" element={<PublicSharePage />} />
          <Route path="/profile" element={<PrivateRoute><Profile /></PrivateRoute>} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </Suspense>
      {!isLandingRoute && <Footer />}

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
  const { isAuthenticated, isInitializing } = useAuth();
  if (isInitializing) return <Loader text="Restoring Secure Session" fullScreen />;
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
