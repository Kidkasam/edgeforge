"""Backward-compatible re-exports from modular API package."""

from .api.accounts import TradingAccountViewSet
from .api.analytics import (
    AccountsSummaryView,
    CalendarSummaryView,
    DashboardBootstrapView,
    EquityCurveView,
    OverviewView,
    RiskStatusView,
    StatisticsView,
)
from .api.auth import (
    ChangePasswordAPIView,
    ForgotPasswordAPIView,
    LoginAPIView,
    LogoutAPIView,
    RefreshTokenAPIView,
    RegisterAPIView,
    ResendVerificationAPIView,
    ResetPasswordAPIView,
    UserExportAPIView,
    UserView,
    VerifyEmailAPIView,
    VerifyResetCodeAPIView,
)
from .api.trades import CustomPagination, StrategyViewSet, TradeViewSet

__all__ = [
    'CustomPagination',
    'TradeViewSet',
    'StrategyViewSet',
    'TradingAccountViewSet',
    'DashboardBootstrapView',
    'OverviewView',
    'StatisticsView',
    'AccountsSummaryView',
    'EquityCurveView',
    'CalendarSummaryView',
    'RiskStatusView',
    'RegisterAPIView',
    'LoginAPIView',
    'RefreshTokenAPIView',
    'LogoutAPIView',
    'ForgotPasswordAPIView',
    'VerifyResetCodeAPIView',
    'ResetPasswordAPIView',
    'ChangePasswordAPIView',
    'ResendVerificationAPIView',
    'VerifyEmailAPIView',
    'UserView',
    'UserExportAPIView',
]
