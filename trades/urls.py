from django.urls import include, path
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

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
from .api.trades import StrategyViewSet, TradeViewSet

router = DefaultRouter()
router.register(r'trades', TradeViewSet)
router.register(r'strategies', StrategyViewSet)
router.register(r'accounts', TradingAccountViewSet)

urlpatterns = [
    path('', include(router.urls)),
    path('auth/register/', RegisterAPIView.as_view(), name='register'),
    path('auth/login/', LoginAPIView.as_view(), name='login'),
    path('auth/logout/', LogoutAPIView.as_view(), name='logout'),
    path('auth/forgot-password/', ForgotPasswordAPIView.as_view(), name='forgot-password'),
    path('auth/verify-reset-code/', VerifyResetCodeAPIView.as_view(), name='verify-reset-code'),
    path('auth/reset-password/', ResetPasswordAPIView.as_view(), name='reset-password'),
    path('auth/change-password/', ChangePasswordAPIView.as_view(), name='change-password'),
    path('auth/resend-verification/', ResendVerificationAPIView.as_view(), name='resend-verification'),
    path('auth/verify-email/<str:token>/', VerifyEmailAPIView.as_view(), name='verify-email'),
    path('auth/token/', obtain_auth_token, name='api-token'),
    path('auth/jwt/token/', TokenObtainPairView.as_view(), name='jwt-token-obtain'),
    path('auth/jwt/refresh/', TokenRefreshView.as_view(), name='jwt-token-refresh'),
    path('overview/', OverviewView.as_view(), name='overview'),
    path('statistics/', StatisticsView.as_view(), name='statistics'),
    path('accounts-summary/', AccountsSummaryView.as_view(), name='accounts-summary'),
    path('analytics/equity-curve/', EquityCurveView.as_view(), name='analytics-equity-curve'),
    path('analytics/calendar/', CalendarSummaryView.as_view(), name='analytics-calendar'),
    path('analytics/risk-status/', RiskStatusView.as_view(), name='analytics-risk-status'),
    path('user/', UserView.as_view(), name='user-profile'),
    path('user/export/', UserExportAPIView.as_view(), name='user-export'),
    path('user/delete-account/', DeleteAccountAPIView.as_view(), name='user-delete-account'),
]
