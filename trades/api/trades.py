from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from ..filters import TradeFilter
from ..models import Strategy, Trade
from ..services.trade_service import create_trade_for_user, update_trade_for_user
from .auth import API_AUTH_CLASSES
from .serializers import StrategySerializer, TradeSerializer


class CustomPagination(PageNumberPagination):
    page_size_query_param = 'page_size'

    def get_paginated_response(self, data):
        total_count = self.page.paginator.count
        current_count = len(data)
        return Response({
            'count': total_count,
            'showing_text': f"{current_count} of {total_count} trades",
            'next': self.get_next_link(),
            'previous': self.get_previous_link(),
            'results': data,
        })


class TradeViewSet(viewsets.ModelViewSet):
    queryset = Trade.objects.all()
    serializer_class = TradeSerializer
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    pagination_class = CustomPagination

    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = TradeFilter
    search_fields = ['market_pair', 'reflection', 'account_name']
    ordering_fields = ['trade_date', 'profit_loss', 'pips', 'risk_reward', 'created_at']
    ordering = ['-trade_date', '-created_at']

    def get_queryset(self):
        return (
            Trade.objects.filter(user=self.request.user)
            .select_related('account')
            .prefetch_related('strategies')
        )

    def perform_create(self, serializer):
        create_trade_for_user(self.request.user, serializer)

    def perform_update(self, serializer):
        update_trade_for_user(self.request.user, serializer)

    @action(detail=False, methods=['post'], url_path='bulk-delete')
    def bulk_delete(self, request):
        trade_ids = request.data.get('ids', [])
        if not isinstance(trade_ids, list) or not trade_ids:
            return Response(
                {"error": "ids must be a non-empty list of trade IDs."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        deleted_count, _ = self.get_queryset().filter(id__in=trade_ids).delete()
        return Response(
            {
                "deleted_count": deleted_count,
                "message": f"Successfully deleted {deleted_count} trade records.",
            },
            status=status.HTTP_200_OK,
        )


class StrategyViewSet(viewsets.ModelViewSet):
    queryset = Strategy.objects.all()
    serializer_class = StrategySerializer
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    def get_queryset(self):
        return Strategy.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
