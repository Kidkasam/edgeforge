from datetime import datetime
import math

from drf_spectacular.utils import extend_schema
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from ..filters import TradeFilter
from ..models import Strategy, Trade, TradeComment, TradeExecution, TradeImage
from ..services.executions import recalculate_trade_from_executions
from ..services.trade_service import create_trade_for_user, update_trade_for_user
from .auth import API_AUTH_CLASSES
from .schema_serializers import BulkDeleteRequestSerializer, BulkDeleteResponseSerializer
from .serializers import (
    StrategySerializer,
    TradeCommentSerializer,
    TradeExecutionSerializer,
    TradeImageSerializer,
    TradeSerializer,
)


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
    search_fields = ['market_pair', 'reflection', 'account__name']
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

    @extend_schema(request=BulkDeleteRequestSerializer, responses=BulkDeleteResponseSerializer)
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

    @action(detail=True, methods=['get', 'post'], url_path='executions')
    def executions(self, request, pk=None):
        trade = self.get_object()
        if request.method == 'GET':
            return Response(TradeExecutionSerializer(trade.executions.all(), many=True).data)
        serializer = TradeExecutionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(trade=trade)
        updated_trade = recalculate_trade_from_executions(trade)
        return Response(TradeSerializer(updated_trade).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['delete'], url_path=r'executions/(?P<exec_id>\d+)')
    def delete_execution(self, request, pk=None, exec_id=None):
        trade = self.get_object()
        deleted, _ = TradeExecution.objects.filter(trade=trade, pk=exec_id).delete()
        if not deleted:
            return Response({'error': 'Execution leg not found.'}, status=status.HTTP_404_NOT_FOUND)
        updated_trade = recalculate_trade_from_executions(trade)
        return Response(TradeSerializer(updated_trade).data)

    @action(detail=True, methods=['get', 'post'], url_path='images')
    def images(self, request, pk=None):
        trade = self.get_object()
        if request.method == 'GET':
            return Response(TradeImageSerializer(trade.images.all(), many=True).data)
        serializer = TradeImageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        img = serializer.save(trade=trade)
        return Response(TradeImageSerializer(img).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['delete'], url_path=r'images/(?P<img_id>\d+)')
    def delete_image(self, request, pk=None, img_id=None):
        trade = self.get_object()
        img = TradeImage.objects.filter(trade=trade, pk=img_id).first()
        if img is None:
            return Response({'error': 'Image not found.'}, status=status.HTTP_404_NOT_FOUND)
        img.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['get', 'post'], url_path='comments')
    def comments(self, request, pk=None):
        trade = self.get_object()
        if request.method == 'GET':
            return Response(TradeCommentSerializer(trade.comments.all(), many=True).data)
        serializer = TradeCommentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comment = serializer.save(
            trade=trade,
            author=request.user,
            author_label=serializer.validated_data.get('author_label') or request.user.username,
        )
        return Response(TradeCommentSerializer(comment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['delete'], url_path=r'comments/(?P<comment_id>\d+)')
    def delete_comment(self, request, pk=None, comment_id=None):
        trade = self.get_object()
        deleted, _ = TradeComment.objects.filter(trade=trade, pk=comment_id).delete()
        if not deleted:
            return Response({'error': 'Comment not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['post'], url_path='ohlc')
    def attach_ohlc(self, request, pk=None):
        trade = self.get_object()
        candles = request.data.get('candles') if isinstance(request.data, dict) else None
        if not isinstance(candles, list) or len(candles) > 2000:
            return Response(
                {'error': 'candles must be a list of up to 2000 OHLC objects.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        cleaned = []
        for idx, c in enumerate(candles):
            if not isinstance(c, dict):
                return Response(
                    {'error': f'Candle at index {idx} must be an object.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                raw_time = c['time']
                if isinstance(raw_time, bool):
                    raise ValueError('Boolean timestamp is invalid.')
                if isinstance(raw_time, (int, float)):
                    if not math.isfinite(raw_time) or raw_time < 0 or raw_time > 4_102_444_800_000:
                        raise ValueError('Timestamp out of supported range.')
                    t_val = int(raw_time)
                elif isinstance(raw_time, str):
                    t_str = raw_time.strip()
                    if not t_str or len(t_str) > 40:
                        raise ValueError('Invalid timestamp string.')
                    datetime.fromisoformat(t_str.replace('Z', '+00:00'))
                    t_val = t_str
                else:
                    raise ValueError('Unsupported timestamp type.')

                ohlc = {}
                for k in ('open', 'high', 'low', 'close'):
                    raw_px = c[k]
                    if isinstance(raw_px, bool):
                        raise ValueError(f'{k} must be a positive finite number.')
                    px = float(raw_px)
                    if not math.isfinite(px) or px <= 0:
                        raise ValueError(f'{k} must be a positive finite number.')
                    ohlc[k] = px

                if ohlc['high'] < max(ohlc['open'], ohlc['close'], ohlc['low']):
                    raise ValueError('high must be >= max(open, close, low).')
                if ohlc['low'] > min(ohlc['open'], ohlc['close'], ohlc['high']):
                    raise ValueError('low must be <= min(open, close, high).')

                cleaned.append({'time': t_val, **ohlc})
            except (KeyError, TypeError, ValueError) as exc:
                return Response(
                    {'error': f'Invalid OHLC candle at index {idx}: {exc}'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        trade.ohlc_data = cleaned
        trade.save(update_fields=['ohlc_data', 'updated_at'])
        return Response({'candles_count': len(cleaned)})


class StrategyViewSet(viewsets.ModelViewSet):
    queryset = Strategy.objects.all()
    serializer_class = StrategySerializer
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    def get_queryset(self):
        return Strategy.objects.filter(user=self.request.user).order_by('id')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
