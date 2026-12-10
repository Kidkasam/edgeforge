"""Backward-compatible re-exports from modular API package."""

from .api.accounts import TradingAccountViewSet
from .api.analytics import (
    AccountsSummaryView,
    CalendarSummaryView,
    EquityCurveView,
    OverviewView,
    RiskStatusView,
    StatisticsView,
)
from .api.auth import (
    ChangePasswordAPIView,
    CsrfExemptSessionAuthentication,
    DeleteAccountAPIView,
    ForgotPasswordAPIView,
    LoginAPIView,
    LogoutAPIView,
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
    'CsrfExemptSessionAuthentication',
    'CustomPagination',
    'TradeViewSet',
    'StrategyViewSet',
    'TradingAccountViewSet',
    'OverviewView',
    'StatisticsView',
    'AccountsSummaryView',
    'EquityCurveView',
    'CalendarSummaryView',
    'RiskStatusView',
    'RegisterAPIView',
    'LoginAPIView',
    'LogoutAPIView',
    'ForgotPasswordAPIView',
    'VerifyResetCodeAPIView',
    'ResetPasswordAPIView',
    'ChangePasswordAPIView',
    'ResendVerificationAPIView',
    'VerifyEmailAPIView',
    'UserView',
    'UserExportAPIView',
    'DeleteAccountAPIView',
]
