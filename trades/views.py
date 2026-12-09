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
    CsrfExemptSessionAuthentication,
    LoginAPIView,
    LogoutAPIView,
    RegisterAPIView,
    UserView,
    VerifyEmailAPIView,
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
    'VerifyEmailAPIView',
    'UserView',
]
