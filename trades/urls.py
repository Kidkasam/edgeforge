from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny
from rest_framework.routers import DefaultRouter

from .api.accounts import TradingAccountViewSet
from .api.analytics import (
    AccountsSummaryView,
    CalendarSummaryView,
    DashboardBootstrapView,
    EquityCurveView,
    ExecutionInsightsView,
    HabitAuditView,
    OverviewView,
    RiskStatusView,
    StatisticsView,
    WhatIfSimulatorView,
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
from .api.backtest import (
    BacktestArchiveListView,
    BacktestArchiveSyncView,
    BacktestDatasetDetailView,
    BacktestDatasetFetchView,
    BacktestDatasetListView,
    BacktestDatasetUploadCsvView,
    BacktestSessionAdvanceView,
    BacktestSessionDetailView,
    BacktestSessionJumpView,
    BacktestSessionListCreateView,
    BacktestSessionLoadMoreView,
    BacktestSessionOrderCloseView,
    BacktestSessionOrderCreateView,
    BacktestSessionOrderDetailView,
    BacktestSessionRewindView,
    BacktestSessionStateView,
    BacktestSymbolSearchView,
)
from .api.features import (
    AlertNotificationViewSet,
    BillingStatusView,
    BrokerSyncKeyViewSet,
    BrokerWebhookIngestView,
    DailyJournalEntryViewSet,
    EconomicEventViewSet,
    ImportBatchViewSet,
    MistakeTagViewSet,
    PublicShareView,
    SampleWorkspaceView,
    ShareLinkViewSet,
    StripeWebhookView,
    TradeCsvImportView,
)
from .api.trades import StrategyViewSet, TradeViewSet

router = DefaultRouter()
router.register(r'trades', TradeViewSet)
router.register(r'strategies', StrategyViewSet)
router.register(r'accounts', TradingAccountViewSet)
router.register(r'mistakes', MistakeTagViewSet, basename='mistake')
router.register(r'journal', DailyJournalEntryViewSet, basename='journal')
router.register(r'economic-events', EconomicEventViewSet, basename='economic-event')
router.register(r'notifications', AlertNotificationViewSet, basename='notification')
router.register(r'share-links', ShareLinkViewSet, basename='share-link')
router.register(r'sync-keys', BrokerSyncKeyViewSet, basename='sync-key')
router.register(r'imports', ImportBatchViewSet, basename='import-batch')

urlpatterns = [
    path('', include(router.urls)),
    path('schema/', SpectacularAPIView.as_view(permission_classes=[AllowAny]), name='schema'),
    path('schema/swagger-ui/', SpectacularSwaggerView.as_view(url_name='v1:schema', permission_classes=[AllowAny]), name='swagger-ui'),
    path('auth/register/', RegisterAPIView.as_view(), name='register'),
    path('auth/login/', LoginAPIView.as_view(), name='login'),
    path('auth/refresh/', RefreshTokenAPIView.as_view(), name='token-refresh'),
    path('auth/logout/', LogoutAPIView.as_view(), name='logout'),
    path('auth/forgot-password/', ForgotPasswordAPIView.as_view(), name='forgot-password'),
    path('auth/verify-reset-code/', VerifyResetCodeAPIView.as_view(), name='verify-reset-code'),
    path('auth/reset-password/', ResetPasswordAPIView.as_view(), name='reset-password'),
    path('auth/change-password/', ChangePasswordAPIView.as_view(), name='change-password'),
    path('auth/resend-verification/', ResendVerificationAPIView.as_view(), name='resend-verification'),
    path('auth/verify-email/<str:token>/', VerifyEmailAPIView.as_view(), name='verify-email'),
    path('dashboard/bootstrap/', DashboardBootstrapView.as_view(), name='dashboard-bootstrap'),
    path('overview/', OverviewView.as_view(), name='overview'),
    path('statistics/', StatisticsView.as_view(), name='statistics'),
    path('accounts-summary/', AccountsSummaryView.as_view(), name='accounts-summary'),
    path('analytics/equity-curve/', EquityCurveView.as_view(), name='analytics-equity-curve'),
    path('analytics/calendar/', CalendarSummaryView.as_view(), name='analytics-calendar'),
    path('analytics/risk-status/', RiskStatusView.as_view(), name='analytics-risk-status'),
    path('analytics/execution-insights/', ExecutionInsightsView.as_view(), name='analytics-execution-insights'),
    path('analytics/habit-audit/', HabitAuditView.as_view(), name='analytics-habit-audit'),
    path('analytics/what-if/', WhatIfSimulatorView.as_view(), name='analytics-what-if'),
    path('trades-import/', TradeCsvImportView.as_view(), name='trades-import-csv'),
    path('public/share/<str:token>/', PublicShareView.as_view(), name='public-share'),
    path('integrations/webhook/', BrokerWebhookIngestView.as_view(), name='integrations-webhook'),
    path('onboarding/sample/', SampleWorkspaceView.as_view(), name='onboarding-sample'),
    path('billing/status/', BillingStatusView.as_view(), name='billing-status'),
    path('billing/stripe-webhook/', StripeWebhookView.as_view(), name='stripe-webhook'),
    path('user/', UserView.as_view(), name='user-profile'),
    path('user/export/', UserExportAPIView.as_view(), name='user-export'),
    # FX Replay Backtesting (isolated from live Trade / PropRiskGuard)
    path('backtest/archive/', BacktestArchiveListView.as_view(), name='backtest-archive-list'),
    path('backtest/archive/sync/', BacktestArchiveSyncView.as_view(), name='backtest-archive-sync'),
    path('backtest/symbols/', BacktestSymbolSearchView.as_view(), name='backtest-symbols'),
    path('backtest/datasets/', BacktestDatasetListView.as_view(), name='backtest-datasets'),
    path('backtest/datasets/<int:pk>/', BacktestDatasetDetailView.as_view(), name='backtest-dataset-detail'),
    path('backtest/datasets/fetch/', BacktestDatasetFetchView.as_view(), name='backtest-dataset-fetch'),
    path('backtest/datasets/upload-csv/', BacktestDatasetUploadCsvView.as_view(), name='backtest-dataset-upload-csv'),
    path('backtest/sessions/', BacktestSessionListCreateView.as_view(), name='backtest-sessions'),
    path('backtest/sessions/<int:pk>/', BacktestSessionDetailView.as_view(), name='backtest-session-detail'),
    path('backtest/sessions/<int:pk>/state/', BacktestSessionStateView.as_view(), name='backtest-session-state'),
    path('backtest/sessions/<int:pk>/jump/', BacktestSessionJumpView.as_view(), name='backtest-session-jump'),
    path('backtest/sessions/<int:pk>/load-more/', BacktestSessionLoadMoreView.as_view(), name='backtest-session-load-more'),
    path('backtest/sessions/<int:pk>/advance/', BacktestSessionAdvanceView.as_view(), name='backtest-session-advance'),
    path('backtest/sessions/<int:pk>/rewind/', BacktestSessionRewindView.as_view(), name='backtest-session-rewind'),
    path('backtest/sessions/<int:pk>/orders/', BacktestSessionOrderCreateView.as_view(), name='backtest-session-orders'),
    path('backtest/sessions/<int:pk>/orders/<int:order_id>/', BacktestSessionOrderDetailView.as_view(), name='backtest-session-order-detail'),
    path('backtest/sessions/<int:pk>/orders/<int:order_id>/close/', BacktestSessionOrderCloseView.as_view(), name='backtest-session-order-close'),
]
