from datetime import date
import logging

from django.db import OperationalError, ProgrammingError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from decimal import Decimal
from ..middleware import get_current_request_id
from ..selectors.analytics import (
    get_accounts_summary,
    get_calendar_summary,
    get_dashboard_bootstrap,
    get_equity_curve,
    get_execution_insights,
    get_habit_audit,
    get_overview_stats,
    get_prop_risk_status,
    get_statistics,
    simulate_what_if,
)
from .auth import API_AUTH_CLASSES
from .schema_serializers import (
    AccountsSummaryResponseSerializer,
    CalendarSummaryResponseSerializer,
    DashboardBootstrapResponseSerializer,
    EquityCurveResponseSerializer,
    OverviewResponseSerializer,
    RiskStatusResponseSerializer,
    StatisticsResponseSerializer,
)

ACCOUNT_FILTER_PARAMS = [
    OpenApiParameter(name='account_type', type=OpenApiTypes.STR, required=False),
    OpenApiParameter(name='account_name', type=OpenApiTypes.STR, required=False),
    OpenApiParameter(name='account_id', type=OpenApiTypes.INT, required=False),
]


def _extract_account_filters(request):
    account_id = request.query_params.get('account_id')
    try:
        parsed_id = int(account_id) if account_id else None
    except (TypeError, ValueError):
        parsed_id = None

    return {
        'account_type': request.query_params.get('account_type'),
        'account_name': request.query_params.get('account_name'),
        'account_id': parsed_id,
    }


class DashboardBootstrapView(APIView):
    """Single-request bootstrap payload replacing the 5-request dashboard waterfall."""

    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(
        parameters=[
            *ACCOUNT_FILTER_PARAMS,
            OpenApiParameter(name='timeframe', type=OpenApiTypes.STR, required=False),
        ],
        responses=DashboardBootstrapResponseSerializer,
    )
    def get(self, request):
        timeframe = request.query_params.get('timeframe', 'ALL')
        req_id = getattr(request, 'request_id', get_current_request_id())
        try:
            payload = get_dashboard_bootstrap(
                request.user,
                timeframe=timeframe,
                **_extract_account_filters(request),
            )
            return Response(payload)
        except (OperationalError, ProgrammingError) as exc:
            db_code = exc.args[0] if exc.args and isinstance(exc.args[0], int) else None
            logging.getLogger(__name__).error(
                'dashboard_bootstrap_db_unavailable request_id=%s error_type=%s db_code=%s',
                req_id,
                type(exc).__name__,
                db_code,
            )
            return Response(
                {
                    'error': 'Analytics schema is temporarily unavailable. Please retry shortly.',
                    'request_id': req_id,
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )


class OverviewView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(parameters=ACCOUNT_FILTER_PARAMS, responses=OverviewResponseSerializer)
    def get(self, request):
        return Response(get_overview_stats(request.user, **_extract_account_filters(request)))


class StatisticsView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(parameters=ACCOUNT_FILTER_PARAMS, responses=StatisticsResponseSerializer)
    def get(self, request):
        return Response(get_statistics(request.user, **_extract_account_filters(request)))


class AccountsSummaryView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(responses=AccountsSummaryResponseSerializer)
    def get(self, request):
        return Response(get_accounts_summary(request.user))


class EquityCurveView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(
        parameters=[
            *ACCOUNT_FILTER_PARAMS,
            OpenApiParameter(name='timeframe', type=OpenApiTypes.STR, required=False),
        ],
        responses=EquityCurveResponseSerializer,
    )
    def get(self, request):
        timeframe = request.query_params.get('timeframe', 'ALL')
        return Response(
            get_equity_curve(request.user, timeframe=timeframe, **_extract_account_filters(request))
        )


class CalendarSummaryView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(
        parameters=[
            *ACCOUNT_FILTER_PARAMS,
            OpenApiParameter(name='year', type=OpenApiTypes.INT, required=False),
            OpenApiParameter(name='month', type=OpenApiTypes.INT, required=False),
        ],
        responses=CalendarSummaryResponseSerializer,
    )
    def get(self, request):
        today = date.today()
        try:
            year = int(request.query_params.get('year', today.year))
            month = int(request.query_params.get('month', today.month))
            if not (1 <= month <= 12):
                raise ValueError('month out of range')
        except (TypeError, ValueError):
            return Response(
                {'error': 'Invalid year or month query parameter.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            get_calendar_summary(
                request.user,
                year=year,
                month=month,
                **_extract_account_filters(request),
            )
        )


class RiskStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(parameters=ACCOUNT_FILTER_PARAMS, responses=RiskStatusResponseSerializer)
    def get(self, request):
        return Response(get_prop_risk_status(request.user, **_extract_account_filters(request)))


class ExecutionInsightsView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(parameters=ACCOUNT_FILTER_PARAMS, responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response(get_execution_insights(request.user, **_extract_account_filters(request)))


class HabitAuditView(APIView):
    """Deterministic behavioral habit audit returning 8 execution checks and discipline grade."""

    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(
        parameters=[
            *ACCOUNT_FILTER_PARAMS,
            OpenApiParameter(name='max_daily_trades', type=OpenApiTypes.INT, required=False),
            OpenApiParameter(name='revenge_window_minutes', type=OpenApiTypes.INT, required=False),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        try:
            max_daily = int(request.query_params.get('max_daily_trades') or 5)
        except (TypeError, ValueError):
            max_daily = 5
        try:
            revenge_win = int(request.query_params.get('revenge_window_minutes') or 30)
        except (TypeError, ValueError):
            revenge_win = 30
        return Response(
            get_habit_audit(
                request.user,
                max_daily_trades=max_daily,
                revenge_window_minutes=revenge_win,
                **_extract_account_filters(request),
            )
        )


class WhatIfSimulatorView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        data = request.data or {}
        fixed_risk = data.get('fixed_risk_pct')
        try:
            fixed_risk_dec = Decimal(str(fixed_risk)) if fixed_risk not in (None, '', 0, '0') else None
        except Exception:
            fixed_risk_dec = None

        try:
            starting_bal = Decimal(str(data.get('starting_balance') or '100000.00'))
        except Exception:
            starting_bal = Decimal('100000.00')

        result = simulate_what_if(
            request.user,
            exclude_mistake_ids=data.get('exclude_mistake_ids') or [],
            exclude_pairs=data.get('exclude_pairs') or [],
            exclude_sessions=data.get('exclude_sessions') or [],
            exclude_weekdays=data.get('exclude_weekdays') or [],
            fixed_risk_pct=fixed_risk_dec,
            starting_balance=starting_bal,
            account_type=data.get('account_type'),
            account_name=data.get('account_name'),
            account_id=data.get('account_id'),
        )
        return Response(result)
