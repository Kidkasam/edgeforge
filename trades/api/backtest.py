from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import permissions, serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import BacktestCandle, BacktestDataset, BacktestOrder, BacktestSession, BacktestTrade
from ..services.backtest_engine import (
    advance_session_to,
    close_order_manual,
    get_session_analytics,
    get_session_candles,
    modify_order,
    place_order,
    rewind_session_to,
)
from ..services.market_data import (
    MarketDataError,
    aggregate_candles,
    fetch_or_get_dataset,
    normalize_timeframe,
    parse_ohlc_csv,
    prepend_earlier_candles,
    search_symbols,
    store_dataset_candles,
)
from .auth import API_AUTH_CLASSES


class BacktestDatasetSerializer(serializers.ModelSerializer):
    class Meta:
        model = BacktestDataset
        fields = ['id', 'provider', 'symbol', 'timeframe', 'label', 'start_time', 'end_time', 'candles_count', 'created_at']
        read_only_fields = fields


class BacktestOrderSerializer(serializers.ModelSerializer):
    class Meta:
        model = BacktestOrder
        fields = [
            'id', 'side', 'order_type', 'status', 'lot_size', 'initial_lot_size',
            'entry_price', 'stop_loss', 'take_profit', 'exit_price',
            'opened_at_time', 'closed_at_time', 'commission_paid', 'realized_pnl',
            'close_reason', 'risk_amount', 'realized_r', 'notes', 'created_at',
        ]
        read_only_fields = fields


class BacktestTradeSerializer(serializers.ModelSerializer):
    class Meta:
        model = BacktestTrade
        fields = [
            'id', 'order', 'symbol', 'side', 'lot_size', 'entry_price', 'exit_price',
            'stop_loss', 'take_profit', 'opened_at_time', 'closed_at_time', 'pips',
            'commission', 'profit_loss', 'realized_r', 'close_reason', 'outcome', 'created_at',
        ]
        read_only_fields = fields


class BacktestSessionSerializer(serializers.ModelSerializer):
    dataset_provider = serializers.CharField(source='dataset.provider', read_only=True)
    candles_count = serializers.IntegerField(source='dataset.candles_count', read_only=True)
    trades_count = serializers.SerializerMethodField()

    class Meta:
        model = BacktestSession
        fields = [
            'id', 'dataset', 'dataset_provider', 'name', 'symbol', 'base_timeframe',
            'starting_balance', 'current_balance', 'commission_per_lot', 'spread_pips',
            'quote_to_account_rate', 'contract_size_override', 'cursor_index',
            'candles_count', 'trades_count', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'current_balance', 'dataset_provider', 'candles_count', 'trades_count', 'created_at', 'updated_at']

    def get_trades_count(self, obj) -> int:
        return obj.trades.count()


def _parse_dec(val, default=None):
    if val in (None, ''):
        return default
    try:
        return Decimal(str(val))
    except (InvalidOperation, ValueError, TypeError):
        return default


def _build_state_payload(session: BacktestSession, display_tf: str | None = None, htf_tf: str | None = None) -> dict:
    candles = get_session_candles(session)
    total = len(candles)
    idx = max(0, min(total - 1, int(session.cursor_index))) if total else 0
    revealed = candles[: idx + 1] if total else []
    current_candle = candles[idx] if total else None

    raw_dicts = [
        {
            'time': int(c.time),
            'open': float(c.open),
            'high': float(c.high),
            'low': float(c.low),
            'close': float(c.close),
            'volume': float(c.volume),
        }
        for c in revealed
    ]
    tf = normalize_timeframe(display_tf or session.base_timeframe)
    chart_candles = aggregate_candles(raw_dicts, tf) if tf != session.base_timeframe else raw_dicts

    resolved_htf = normalize_timeframe(htf_tf) if htf_tf else None
    htf_candles = aggregate_candles(raw_dicts, resolved_htf) if resolved_htf else []

    open_orders = BacktestOrder.objects.filter(session=session, status='OPEN').order_by('-opened_at_time', '-id')
    pending_orders = BacktestOrder.objects.filter(session=session, status='PENDING').order_by('-created_at', '-id')
    trades = BacktestTrade.objects.filter(session=session).order_by('-closed_at_time', '-id')

    return {
        'session': BacktestSessionSerializer(session).data,
        'display_timeframe': tf,
        'htf_timeframe': resolved_htf,
        'cursor_index': idx,
        'total_candles': total,
        'can_advance': idx < total - 1,
        'can_rewind': idx > 0,
        'current_candle': raw_dicts[-1] if raw_dicts else None,
        'candles': chart_candles,
        'htf_candles': htf_candles,
        'open_orders': BacktestOrderSerializer(open_orders, many=True).data,
        'pending_orders': BacktestOrderSerializer(pending_orders, many=True).data,
        'trades': BacktestTradeSerializer(trades, many=True).data,
        'analytics': get_session_analytics(session, current_candle=current_candle),
    }


class BacktestSymbolSearchView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(
        parameters=[OpenApiParameter(name='q', type=OpenApiTypes.STR, required=False)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        q = request.query_params.get('q', '')
        return Response({
            'results': search_symbols(q),
            'twelve_data_configured': bool(getattr(settings, 'TWELVE_DATA_API_KEY', '').strip()),
        })


class BacktestDatasetListView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(responses=BacktestDatasetSerializer(many=True))
    def get(self, request):
        qs = BacktestDataset.objects.filter(user=request.user).order_by('-created_at')
        return Response(BacktestDatasetSerializer(qs, many=True).data)


class BacktestDatasetDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(responses={204: None})
    def delete(self, request, pk: int):
        ds = get_object_or_404(BacktestDataset, pk=pk, user=request.user)
        if ds.sessions.exists():
            return Response(
                {'error': 'Delete sessions using this dataset first.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        ds.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class BacktestDatasetFetchView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=OpenApiTypes.OBJECT, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        data = request.data or {}
        symbol = str(data.get('symbol') or '').strip()
        timeframe = str(data.get('timeframe') or '15min').strip()
        provider = str(data.get('provider') or 'AUTO').strip().upper()
        try:
            outputsize = int(data.get('outputsize') or 1500)
        except (TypeError, ValueError):
            outputsize = 1500
        start_date = (str(data.get('start_date')).strip() if data.get('start_date') else None)
        end_date = (str(data.get('end_date')).strip() if data.get('end_date') else None)

        if not symbol:
            return Response({'error': 'symbol is required.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            dataset, from_cache = fetch_or_get_dataset(
                request.user,
                symbol=symbol,
                timeframe=timeframe,
                provider=provider,
                outputsize=outputsize,
                start_date=start_date,
                end_date=end_date,
            )
        except MarketDataError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {'dataset': BacktestDatasetSerializer(dataset).data, 'from_cache': from_cache},
            status=status.HTTP_200_OK if from_cache else status.HTTP_201_CREATED,
        )


class BacktestDatasetUploadCsvView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(request=OpenApiTypes.OBJECT, responses={201: BacktestDatasetSerializer})
    def post(self, request):
        symbol = str(request.data.get('symbol') or 'CUSTOM').strip().upper()[:32]
        timeframe = str(request.data.get('timeframe') or '15min').strip()
        label = str(request.data.get('label') or '').strip()
        uploaded = request.FILES.get('file')
        if uploaded is not None:
            if uploaded.size > 15 * 1024 * 1024:
                return Response({'error': 'CSV file must be 15 MB or smaller.'}, status=status.HTTP_400_BAD_REQUEST)
            content = uploaded.read().decode('utf-8', errors='replace')
        else:
            content = str(request.data.get('content') or '')

        try:
            candles = parse_ohlc_csv(content)
            dataset = store_dataset_candles(request.user, 'CSV', symbol, timeframe, candles, label=label)
        except MarketDataError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(BacktestDatasetSerializer(dataset).data, status=status.HTTP_201_CREATED)


class BacktestSessionListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(responses=BacktestSessionSerializer(many=True))
    def get(self, request):
        qs = BacktestSession.objects.filter(user=request.user).select_related('dataset').order_by('-updated_at')
        return Response(BacktestSessionSerializer(qs, many=True).data)

    @extend_schema(request=OpenApiTypes.OBJECT, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        data = request.data or {}
        dataset_id = data.get('dataset_id') or data.get('dataset')
        if dataset_id:
            dataset = get_object_or_404(BacktestDataset, pk=dataset_id, user=request.user)
        else:
            symbol = str(data.get('symbol') or 'EUR/USD').strip()
            timeframe = str(data.get('timeframe') or '15min').strip()
            provider = str(data.get('provider') or 'AUTO').strip().upper()
            try:
                outputsize = int(data.get('outputsize') or 1500)
            except (TypeError, ValueError):
                outputsize = 1500
            try:
                dataset, _ = fetch_or_get_dataset(
                    request.user,
                    symbol=symbol,
                    timeframe=timeframe,
                    provider=provider,
                    outputsize=outputsize,
                    start_date=(str(data.get('start_date')).strip() if data.get('start_date') else None),
                    end_date=(str(data.get('end_date')).strip() if data.get('end_date') else None),
                )
            except MarketDataError as exc:
                return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        starting_bal = _parse_dec(data.get('starting_balance'), Decimal('100000.00'))
        if starting_bal is None or starting_bal <= 0:
            return Response({'error': 'starting_balance must be positive.'}, status=status.HTTP_400_BAD_REQUEST)

        total_bars = dataset.candles_count
        default_cursor = (
            min(max(0, total_bars - 1), max(120, min(220, total_bars // 3)))
            if total_bars >= 180
            else max(0, total_bars // 2)
        )
        raw_cursor = data.get('cursor_index')
        try:
            cursor_idx = max(0, min(max(0, total_bars - 1), int(raw_cursor))) if raw_cursor not in (None, '') else default_cursor
        except (TypeError, ValueError):
            cursor_idx = default_cursor

        name = str(data.get('name') or f'{dataset.symbol} {dataset.timeframe} Replay').strip()[:120]
        session = BacktestSession.objects.create(
            user=request.user,
            dataset=dataset,
            name=name,
            symbol=dataset.symbol,
            base_timeframe=dataset.timeframe,
            starting_balance=starting_bal,
            current_balance=starting_bal,
            commission_per_lot=max(Decimal('0.00'), _parse_dec(data.get('commission_per_lot'), Decimal('0.00'))),
            spread_pips=max(Decimal('0.00'), _parse_dec(data.get('spread_pips'), Decimal('0.00'))),
            quote_to_account_rate=max(Decimal('0.000001'), _parse_dec(data.get('quote_to_account_rate'), Decimal('1.000000'))),
            contract_size_override=_parse_dec(data.get('contract_size_override'), None),
            cursor_index=cursor_idx,
        )
        return Response(_build_state_payload(session, htf_tf=data.get('htf_tf')), status=status.HTTP_201_CREATED)


class BacktestSessionDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(responses=BacktestSessionSerializer)
    def get(self, request, pk: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        return Response(BacktestSessionSerializer(session).data)

    @extend_schema(request=OpenApiTypes.OBJECT, responses=BacktestSessionSerializer)
    def patch(self, request, pk: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        for field in ('name', 'commission_per_lot', 'spread_pips', 'quote_to_account_rate'):
            if field in request.data:
                if field == 'name':
                    session.name = str(request.data[field]).strip()[:120] or session.name
                else:
                    val = _parse_dec(request.data[field])
                    if val is not None and val >= 0:
                        setattr(session, field, val)
        session.save()
        return Response(BacktestSessionSerializer(session).data)

    @extend_schema(responses={204: None})
    def delete(self, request, pk: int):
        session = get_object_or_404(BacktestSession, pk=pk, user=request.user)
        session.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class BacktestSessionStateView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(
        parameters=[
            OpenApiParameter(name='display_tf', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='htf_tf', type=OpenApiTypes.STR, required=False),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request, pk: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        return Response(
            _build_state_payload(
                session,
                display_tf=request.query_params.get('display_tf'),
                htf_tf=request.query_params.get('htf_tf'),
            )
        )


class BacktestSessionLoadMoreView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, pk: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        data = request.data or {}
        try:
            count = int(data.get('count') or 1000)
        except (TypeError, ValueError):
            count = 1000
        try:
            added = prepend_earlier_candles(session, count=count)
        except MarketDataError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        payload = _build_state_payload(session, display_tf=data.get('display_tf'), htf_tf=data.get('htf_tf'))
        payload['added_candles'] = added
        return Response(payload)


class BacktestSessionAdvanceView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, pk: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        data = request.data or {}
        if 'target_index' in data and data['target_index'] not in (None, ''):
            target = int(data['target_index'])
        else:
            steps = max(1, min(500, int(data.get('steps') or 1)))
            target = session.cursor_index + steps
        try:
            advance_session_to(session, target)
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_build_state_payload(session, display_tf=data.get('display_tf'), htf_tf=data.get('htf_tf')))


class BacktestSessionRewindView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, pk: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        data = request.data or {}
        if 'target_index' in data and data['target_index'] not in (None, ''):
            target = int(data['target_index'])
        else:
            steps = max(1, min(500, int(data.get('steps') or 1)))
            target = session.cursor_index - steps
        try:
            rewind_session_to(session, target)
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_build_state_payload(session, display_tf=data.get('display_tf'), htf_tf=data.get('htf_tf')))


class BacktestSessionOrderCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=OpenApiTypes.OBJECT, responses={201: OpenApiTypes.OBJECT})
    def post(self, request, pk: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        candles = get_session_candles(session)
        if not candles:
            return Response({'error': 'Session dataset has no candles.'}, status=status.HTTP_400_BAD_REQUEST)
        current_candle = candles[max(0, min(len(candles) - 1, session.cursor_index))]
        data = request.data or {}
        try:
            order = place_order(
                session,
                side=str(data.get('side') or 'BUY'),
                order_type=str(data.get('order_type') or 'MARKET'),
                current_candle=current_candle,
                lot_size=_parse_dec(data.get('lot_size')),
                risk_pct=_parse_dec(data.get('risk_pct')),
                entry_price=_parse_dec(data.get('entry_price')),
                stop_loss=_parse_dec(data.get('stop_loss')),
                take_profit=_parse_dec(data.get('take_profit')),
                notes=str(data.get('notes') or ''),
            )
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        state = _build_state_payload(session, display_tf=data.get('display_tf'), htf_tf=data.get('htf_tf'))
        state['order'] = BacktestOrderSerializer(order).data
        return Response(state, status=status.HTTP_201_CREATED)


class BacktestSessionOrderDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def patch(self, request, pk: int, order_id: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        order = get_object_or_404(BacktestOrder, pk=order_id, session=session)
        data = request.data or {}
        try:
            modify_order(
                session,
                order,
                stop_loss=_parse_dec(data.get('stop_loss')) if 'stop_loss' in data else None,
                take_profit=_parse_dec(data.get('take_profit')) if 'take_profit' in data else None,
                breakeven=bool(data.get('breakeven')),
            )
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_build_state_payload(session, display_tf=data.get('display_tf'), htf_tf=data.get('htf_tf')))

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def delete(self, request, pk: int, order_id: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        order = get_object_or_404(BacktestOrder, pk=order_id, session=session)
        if order.status != 'PENDING':
            return Response({'error': 'Only PENDING orders can be cancelled.'}, status=status.HTTP_400_BAD_REQUEST)
        order.status = 'CANCELLED'
        order.save(update_fields=['status'])
        return Response(
            _build_state_payload(
                session,
                display_tf=request.query_params.get('display_tf'),
                htf_tf=request.query_params.get('htf_tf'),
            )
        )


class BacktestSessionOrderCloseView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, pk: int, order_id: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        order = get_object_or_404(BacktestOrder, pk=order_id, session=session)
        candles = get_session_candles(session)
        current_candle = candles[max(0, min(len(candles) - 1, session.cursor_index))]
        data = request.data or {}
        try:
            close_order_manual(
                session,
                order,
                current_candle,
                close_lots=_parse_dec(data.get('close_lots')),
            )
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_build_state_payload(session, display_tf=data.get('display_tf'), htf_tf=data.get('htf_tf')))
