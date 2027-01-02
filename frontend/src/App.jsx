import React, { useEffect, useRef, useState, Suspense, lazy } from 'react';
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
import { PageSkeleton } from './components/Skeleton';
import AddTradeModal from './components/AddTradeModal';
import MarketSessionTicker from './components/MarketSessionTicker';
import NotificationsBell from './components/NotificationsBell';
import ErrorBoundary from './components/ErrorBoundary';
import { tradeService } from './services/api';
import { serializeTradePayload } from './lib/tradePayload';
import { invalidateTradingQueries, queryClient } from './lib/queryClient';
import {
  LayoutDashboard, History, LogOut, User,
  Menu, X, Sun, Moon, ChevronRight, Plus,
  Calendar, BarChart3, BookOpen, Layers, Upload, ChevronDown, Play,
} from 'lucide-react';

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
  if (isInitializing) return <PageSkeleton label="Signing you in..." />;
  return isAuthenticated ? children : <Navigate to="/login" replace />;
};

const Navigation = ({ onOpenAddTrade }) => {
  const { logout, isAuthenticated, username } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const [isToolsOpen, setIsToolsOpen] = useState(false);
  const [isUserMenuOpen, setIsUserMenuOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const toolsRef = useRef(null);
  const userMenuRef = useRef(null);
  const location = useLocation();

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 12);
    handleScroll();
    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  useEffect(() => {
    if (!isToolsOpen && !isUserMenuOpen) return undefined;
    const handleClickOutside = (e) => {
      if (isToolsOpen && toolsRef.current && !toolsRef.current.contains(e.target)) {
        setIsToolsOpen(false);
      }
      if (isUserMenuOpen && userMenuRef.current && !userMenuRef.current.contains(e.target)) {
        setIsUserMenuOpen(false);
      }
    };
    const handleEsc = (e) => {
      if (e.key === 'Escape') {
        setIsToolsOpen(false);
        setIsUserMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    window.addEventListener('keydown', handleEsc);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      window.removeEventListener('keydown', handleEsc);
    };
  }, [isToolsOpen, isUserMenuOpen]);

  useEffect(() => {
    const handleKeyDown = (e) => {
      if (isAuthenticated && (e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        onOpenAddTrade?.();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isAuthenticated, onOpenAddTrade]);

  const closeSidebar = () => setIsSidebarOpen(false);
  const userInitial = (username || 'T').slice(0, 1).toUpperCase();

  return (
    <>
      <nav className={`glass-nav ${scrolled ? 'scrolled' : ''}`}>
        <div className="nav-inner">
          <div className="nav-left-group">
            <Link to="/" className="nav-brand" onClick={closeSidebar}>
              <Logo size={26} />
              <span className="nav-brand-text">EdgeForge</span>
            </Link>

            <div className="desktop-only nav-desktop-links">
              {isAuthenticated ? (
                <>
                  <Link to="/" className={`nav-link ${location.pathname === '/' ? 'active' : ''}`}>
                    Dashboard
                  </Link>
                  <Link to="/trades" className={`nav-link ${location.pathname === '/trades' ? 'active' : ''}`}>
                    Journal
                  </Link>
                  <Link to="/calendar" className={`nav-link ${location.pathname === '/calendar' ? 'active' : ''}`}>
                    Calendar
                  </Link>
                  <Link to="/analytics" className={`nav-link ${location.pathname === '/analytics' ? 'active' : ''}`}>
                    Analytics
                  </Link>
                  <Link to="/backtest" className={`nav-link ${location.pathname === '/backtest' ? 'active' : ''}`}>
                    Backtest
                  </Link>
                  <div ref={toolsRef} className="nav-more-wrap">
                    <button
                      type="button"
                      className={`nav-link ${['/playbooks', '/notebook', '/import'].includes(location.pathname) ? 'active' : ''}`}
                      onClick={() => {
                        setIsToolsOpen((p) => !p);
                        setIsUserMenuOpen(false);
                      }}
                      aria-expanded={isToolsOpen}
                      aria-haspopup="menu"
                    >
                      Tools <ChevronDown size={14} />
                    </button>
                    {isToolsOpen && (
                      <div className="nav-more-menu" role="menu" onClick={() => setIsToolsOpen(false)}>
                        <Link to="/playbooks" className={`nav-link ${location.pathname === '/playbooks' ? 'active' : ''}`} role="menuitem">
                          <Layers size={14} /> Playbooks
                        </Link>
                        <Link to="/notebook" className={`nav-link ${location.pathname === '/notebook' ? 'active' : ''}`} role="menuitem">
                          <BookOpen size={14} /> Notebook
                        </Link>
                        <Link to="/import" className={`nav-link ${location.pathname === '/import' ? 'active' : ''}`} role="menuitem">
                          <Upload size={14} /> Import
                        </Link>
                      </div>
                    )}
                  </div>
                </>
              ) : (
                <>
                  <a href="#capabilities" className="nav-link">Capabilities</a>
                  <a href="#how" className="nav-link">How it works</a>
                  <a href="#features" className="nav-link">Modules</a>
                  <a href="#faq" className="nav-link">FAQ</a>
                </>
              )}
            </div>
          </div>

          <div className="nav-right-group">
            {isAuthenticated && (
              <button
                type="button"
                onClick={() => onOpenAddTrade?.()}
                className="btn btn-primary desktop-only nav-log-trade-btn"
                title="Log Trade (Ctrl+K)"
              >
                <Plus size={14} strokeWidth={2.25} />
                <span>Log Trade</span>
              </button>
            )}

            <button
              type="button"
              onClick={toggleTheme}
              className="theme-toggle"
              title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
              aria-label="Toggle Theme"
            >
              {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
            </button>

            {isAuthenticated && <NotificationsBell />}

            {isAuthenticated ? (
              <div ref={userMenuRef} className="nav-user-menu-wrap desktop-only">
                <button
                  type="button"
                  className="nav-avatar-btn"
                  onClick={() => {
                    setIsUserMenuOpen((p) => !p);
                    setIsToolsOpen(false);
                  }}
                  aria-expanded={isUserMenuOpen}
                  aria-haspopup="menu"
                  aria-label="Account menu"
                >
                  <span className="nav-avatar-initial">{userInitial}</span>
                  <ChevronDown size={13} className="nav-avatar-chevron" />
                </button>
                {isUserMenuOpen && (
                  <div className="nav-user-menu" role="menu">
                    <div className="nav-user-menu-head">
                      <span className="nav-user-menu-name">{username || 'Trader'}</span>
                      <MarketSessionTicker className="nav-user-menu-clock" />
                    </div>
                    <div className="nav-menu-divider" />
                    <Link
                      to="/profile"
                      className="nav-link nav-user-menu-item"
                      role="menuitem"
                      onClick={() => setIsUserMenuOpen(false)}
                    >
                      <User size={14} /> Profile
                    </Link>
                    <button
                      type="button"
                      className="nav-link nav-user-menu-item nav-user-menu-signout"
                      role="menuitem"
                      onClick={() => {
                        setIsUserMenuOpen(false);
                        logout();
                      }}
                    >
                      <LogOut size={14} /> Sign out
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <>
                <div className="desktop-only nav-desktop-auth">
                  <Link to="/login" className="btn btn-glass nav-auth-glass-btn">
                    Log in
                  </Link>
                  <Link to="/register" className="btn btn-primary nav-auth-primary-btn">
                    Get started
                  </Link>
                </div>
                <Link to="/login" className="btn btn-glass mobile-only nav-auth-mobile-btn">
                  Log in
                </Link>
              </>
            )}

            <button
              type="button"
              onClick={() => setIsSidebarOpen(true)}
              className="theme-toggle mobile-only"
              aria-label="Open Menu"
            >
              <Menu size={18} />
            </button>
          </div>
        </div>
      </nav>

      {isAuthenticated && (
        <nav className="mobile-bottom-nav" aria-label="Primary Mobile Navigation">
          <Link to="/" className={`mobile-bottom-item ${location.pathname === '/' ? 'active' : ''}`} onClick={closeSidebar}>
            <LayoutDashboard size={18} />
            <span>Home</span>
          </Link>
          <Link to="/calendar" className={`mobile-bottom-item ${location.pathname === '/calendar' ? 'active' : ''}`} onClick={closeSidebar}>
            <Calendar size={18} />
            <span>Calendar</span>
          </Link>
          <button
            type="button"
            onClick={() => { closeSidebar(); onOpenAddTrade?.(); }}
            className="mobile-bottom-item mobile-bottom-action"
            aria-label="Log Trade"
          >
            <span className="mobile-bottom-plus">
              <Plus size={18} strokeWidth={2.25} />
            </span>
            <span>Log</span>
          </button>
          <Link to="/trades" className={`mobile-bottom-item ${location.pathname === '/trades' ? 'active' : ''}`} onClick={closeSidebar}>
            <History size={18} />
            <span>Journal</span>
          </Link>
          <Link to="/profile" className={`mobile-bottom-item ${location.pathname === '/profile' ? 'active' : ''}`} onClick={closeSidebar}>
            <User size={18} />
            <span>Profile</span>
          </Link>
        </nav>
      )}

      {isSidebarOpen && (
        <>
          <div className="sidebar-overlay" onClick={closeSidebar} />
          <aside className="sidebar" aria-label="Navigation drawer">
            <div className="sidebar-header">
              <div className="sidebar-user-block">
                <div className="sidebar-avatar-box">
                  <span className="sidebar-avatar-letter">{userInitial}</span>
                </div>
                <div>
                  <div className="sidebar-username">{username || 'Trader'}</div>
                  <MarketSessionTicker className="sidebar-clock-meta" />
                </div>
              </div>
              <button type="button" onClick={closeSidebar} className="theme-toggle sidebar-close-btn" aria-label="Close Menu">
                <X size={18} />
              </button>
            </div>

            <div className="sidebar-nav-list">
              {isAuthenticated ? (
                <>
                  <button
                    type="button"
                    onClick={() => { closeSidebar(); onOpenAddTrade?.(); }}
                    className="btn btn-primary sidebar-quick-btn"
                  >
                    <Plus size={15} /> Log Trade
                  </button>
                  <Link to="/" className={`nav-link sidebar-nav-link ${location.pathname === '/' ? 'active' : ''}`} onClick={closeSidebar}>
                    <LayoutDashboard size={16} /><span>Dashboard</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </Link>
                  <Link to="/trades" className={`nav-link sidebar-nav-link ${location.pathname === '/trades' ? 'active' : ''}`} onClick={closeSidebar}>
                    <History size={16} /><span>Journal</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </Link>
                  <Link to="/calendar" className={`nav-link sidebar-nav-link ${location.pathname === '/calendar' ? 'active' : ''}`} onClick={closeSidebar}>
                    <Calendar size={16} /><span>Calendar</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </Link>
                  <Link to="/analytics" className={`nav-link sidebar-nav-link ${location.pathname === '/analytics' ? 'active' : ''}`} onClick={closeSidebar}>
                    <BarChart3 size={16} /><span>Analytics</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </Link>
                  <Link to="/backtest" className={`nav-link sidebar-nav-link ${location.pathname === '/backtest' ? 'active' : ''}`} onClick={closeSidebar}>
                    <Play size={16} /><span>Backtest</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </Link>
                  <Link to="/playbooks" className={`nav-link sidebar-nav-link ${location.pathname === '/playbooks' ? 'active' : ''}`} onClick={closeSidebar}>
                    <Layers size={16} /><span>Playbooks</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </Link>
                  <Link to="/notebook" className={`nav-link sidebar-nav-link ${location.pathname === '/notebook' ? 'active' : ''}`} onClick={closeSidebar}>
                    <BookOpen size={16} /><span>Notebook</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </Link>
                  <Link to="/import" className={`nav-link sidebar-nav-link ${location.pathname === '/import' ? 'active' : ''}`} onClick={closeSidebar}>
                    <Upload size={16} /><span>Import</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </Link>
                  <Link to="/profile" className={`nav-link sidebar-nav-link ${location.pathname === '/profile' ? 'active' : ''}`} onClick={closeSidebar}>
                    <User size={16} /><span>Profile</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </Link>
                </>
              ) : (
                <>
                  <a href="#capabilities" className="nav-link sidebar-nav-link" onClick={closeSidebar}>
                    <span>Capabilities</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </a>
                  <a href="#how" className="nav-link sidebar-nav-link" onClick={closeSidebar}>
                    <span>How it works</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </a>
                  <a href="#features" className="nav-link sidebar-nav-link" onClick={closeSidebar}>
                    <span>Modules</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </a>
                  <a href="#faq" className="nav-link sidebar-nav-link" onClick={closeSidebar}>
                    <span>FAQ</span>
                    <ChevronRight size={14} className="sidebar-chevron" />
                  </a>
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
                  <LogOut size={15} /> Sign out
                </button>
              ) : (
                <div className="sidebar-auth-stack">
                  <Link to="/login" onClick={closeSidebar} className="btn btn-glass sidebar-auth-btn">
                    Log in
                  </Link>
                  <Link to="/register" onClick={closeSidebar} className="btn btn-primary sidebar-auth-btn">
                    Get started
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
      toast.success('Trade saved.');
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
      <Suspense fallback={<PageSkeleton label="Loading..." />}>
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
  if (isInitializing) return <PageSkeleton label="Signing you in..." />;
  return isAuthenticated ? <Dashboard onOpenAddTrade={onOpenAddTrade} /> : <Landing />;
};

const RoutedAccountProvider = ({ children }) => {
  const location = useLocation();
  // On "/", Dashboard's bootstrap call populates accountsSummary in the query cache directly.
  const deferInitialSummary = location.pathname === '/';
  return (
    <AccountProvider deferInitialSummary={deferInitialSummary}>
      {children}
    </AccountProvider>
  );
};

function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <ThemeProvider>
            <ToastProvider>
              <Router>
                <RoutedAccountProvider>
                  <AppContent />
                </RoutedAccountProvider>
              </Router>
            </ToastProvider>
          </ThemeProvider>
        </AuthProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  );
}

export default App;
