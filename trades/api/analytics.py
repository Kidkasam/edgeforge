from datetime import date
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..selectors.analytics import (
    get_accounts_summary,
    get_calendar_summary,
    get_equity_curve,
    get_overview_stats,
    get_prop_risk_status,
    get_statistics,
)
from .auth import API_AUTH_CLASSES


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


class OverviewView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    def get(self, request):
        return Response(get_overview_stats(request.user, **_extract_account_filters(request)))


class StatisticsView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    def get(self, request):
        return Response(get_statistics(request.user, **_extract_account_filters(request)))


class AccountsSummaryView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    def get(self, request):
        return Response(get_accounts_summary(request.user))


class EquityCurveView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    def get(self, request):
        timeframe = request.query_params.get('timeframe', 'ALL')
        return Response(
            get_equity_curve(request.user, timeframe=timeframe, **_extract_account_filters(request))
        )


class CalendarSummaryView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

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

    def get(self, request):
        return Response(get_prop_risk_status(request.user, **_extract_account_filters(request)))
