from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal, InvalidOperation
import io
import zipfile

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
    advance_archive_session_by,
    advance_session_to,
    close_order_manual,
    get_current_bar,
    get_session_analytics,
    get_session_candles,
    is_archive_session,
    jump_archive_session_to,
    modify_order,
    place_order,
    rewind_archive_session_by,
    rewind_session_to,
)
from ..services.market_archive import (
    ARCHIVE_TIMEFRAMES,
    canonical_symbol,
    count_archive_bounds,
    display_symbol,
    get_archive_meta,
    import_csv_to_archive,
    is_heavy_tick_symbol,
    is_likely_archive_symbol,
    list_archived_symbols,
    parse_date_to_utc,
    query_archive_candles,
    sync_archive_history,
)
from ..services.market_data import (
    MarketDataError,
    SYMBOL_CATEGORIES,
    fetch_or_get_dataset,
    get_mtf_candles_for_session,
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
    dataset_start_time = serializers.IntegerField(source='dataset.start_time', read_only=True, allow_null=True)
    dataset_end_time = serializers.IntegerField(source='dataset.end_time', read_only=True, allow_null=True)
    trades_count = serializers.SerializerMethodField()

    class Meta:
        model = BacktestSession
        fields = [
            'id', 'dataset', 'dataset_provider', 'name', 'symbol', 'base_timeframe',
            'starting_balance', 'current_balance', 'commission_per_lot', 'spread_pips',
            'quote_to_account_rate', 'contract_size_override', 'cursor_index', 'current_time',
            'dataset_start_time', 'dataset_end_time',
            'candles_count', 'trades_count', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'current_balance', 'dataset_provider', 'candles_count',
            'dataset_start_time', 'dataset_end_time', 'trades_count', 'created_at', 'updated_at',
        ]

    def get_trades_count(self, obj) -> int:
        return obj.trades.count()


MAX_BACKTEST_CSV_ZIP_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_BACKTEST_JSON_CONTENT_BYTES = 20 * 1024 * 1024
MAX_BACKTEST_ZIP_MEMBERS = 10
MAX_BACKTEST_ZIP_RATIO = 50
_ZIP_RATIO_FLOOR_BYTES = 4096


def _parse_dec(val, default=None):
    if val in (None, ''):
        return default
    if isinstance(val, bool):
        raise ValueError('Boolean value is not a valid number.')
    try:
        dec = Decimal(str(val))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f'Invalid numeric value: {val!r}') from exc
    if not dec.is_finite():
        raise ValueError('Numeric value must be finite.')
    return dec


def _parse_bool(val, default: bool = False) -> bool:
    if isinstance(val, bool):
        return val
    if val is None:
        return default
    if isinstance(val, str):
        norm = val.strip().lower()
        if norm in ('true', '1', 'yes', 'on'):
            return True
        if norm in ('false', '0', 'no', 'off', ''):
            return False
        return default
    if isinstance(val, (int, float)):
        return bool(val)
    return default


def _validate_sync_range(source: str, start_date: str, end_date: str | None) -> None:
    start_dt = parse_date_to_utc(start_date)
    end_dt = parse_date_to_utc(end_date, end_of_day=True) if end_date else datetime.now(tz=dt_timezone.utc)
    if end_dt < start_dt:
        raise MarketDataError('end_date must be after start_date.')
    max_days = 180 if source == 'DUKASCOPY' else 370
    if (end_dt - start_dt).days > max_days:
        raise MarketDataError(
            f'Web sync caps {source} ranges at {max_days} days per request. '
            'For multi-year backfills, run: python manage.py sync_history SYMBOL --from YYYY-MM-DD'
        )


def _build_state_payload(
    session: BacktestSession,
    display_tf: str | None = None,
    htf_tf: str | None = None,
    allow_mtf_fetch: bool = False,
    before_time: int | None = None,
    limit: int = 1500,
) -> dict:
    tf = normalize_timeframe(display_tf or session.base_timeframe)
    resolved_htf = normalize_timeframe(htf_tf) if htf_tf else None
    has_more_left = True
    htf_has_more_left = False

    if is_archive_session(session):
        meta = get_archive_meta(session.symbol) or {}
        if meta:
            if session.dataset.start_time != meta.get('start_time') or session.dataset.end_time != meta.get('end_time'):
                session.dataset.start_time = meta.get('start_time')
                session.dataset.end_time = meta.get('end_time')
                session.dataset.candles_count = int((meta.get('counts') or {}).get(meta.get('base_timeframe') or '1min', 0))
                session.dataset.save(update_fields=['start_time', 'end_time', 'candles_count'])

        cur_ts = int(session.current_time or session.dataset.start_time or 0)
        cur_bar = get_current_bar(session)
        chart_candles, has_more_left = query_archive_candles(
            session.symbol,
            tf,
            end_time=cur_ts,
            before_time=before_time,
            limit=limit,
            include_forming_from_base=(before_time is None),
        )
        chart_source = 'archive'
        if resolved_htf:
            htf_candles, htf_has_more_left = query_archive_candles(
                session.symbol,
                resolved_htf,
                end_time=cur_ts,
                limit=min(1000, int(limit or 500)),
                include_forming_from_base=True,
            )
            htf_source = 'archive'
        else:
            htf_candles, htf_source = [], 'none'

        can_rewind, can_advance = count_archive_bounds(session.symbol, tf, cur_ts)
        total = int((meta.get('counts') or {}).get(tf, session.dataset.candles_count or 0))
        idx = int(session.cursor_index)
        current_candle_dict = (
            {
                'time': int(cur_bar.time),
                'open': float(cur_bar.open),
                'high': float(cur_bar.high),
                'low': float(cur_bar.low),
                'close': float(cur_bar.close),
                'volume': float(cur_bar.volume),
            }
            if cur_bar is not None
            else None
        )
        analytics = get_session_analytics(session, current_candle=cur_bar)
        available_tfs = meta.get('available_timeframes') or list(ARCHIVE_TIMEFRAMES)
    else:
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
        chart_candles, chart_source = get_mtf_candles_for_session(
            session,
            tf,
            raw_dicts,
            allow_fetch=allow_mtf_fetch,
            target_bars=500,
        )
        htf_candles, htf_source = (
            get_mtf_candles_for_session(
                session,
                resolved_htf,
                raw_dicts,
                allow_fetch=allow_mtf_fetch,
                target_bars=500,
            )
            if resolved_htf
            else ([], 'none')
        )
        can_advance = idx < total - 1
        can_rewind = idx > 0
        current_candle_dict = raw_dicts[-1] if raw_dicts else None
        analytics = get_session_analytics(session, current_candle=current_candle)
        available_tfs = list(ARCHIVE_TIMEFRAMES)

    open_orders = BacktestOrder.objects.filter(session=session, status='OPEN').order_by('-opened_at_time', '-id')
    pending_orders = BacktestOrder.objects.filter(session=session, status='PENDING').order_by('-created_at', '-id')
    trades = BacktestTrade.objects.filter(session=session).order_by('-closed_at_time', '-id')

    return {
        'session': BacktestSessionSerializer(session).data,
        'display_timeframe': tf,
        'chart_source': chart_source,
        'available_timeframes': available_tfs,
        'has_more_left': has_more_left,
        'htf_timeframe': resolved_htf,
        'htf_source': htf_source,
        'htf_has_more_left': htf_has_more_left,
        'cursor_index': idx,
        'current_time': current_candle_dict['time'] if current_candle_dict else session.current_time,
        'total_candles': total,
        'can_advance': can_advance,
        'can_rewind': can_rewind,
        'current_candle': current_candle_dict,
        'candles': chart_candles,
        'htf_candles': htf_candles,
        'open_orders': BacktestOrderSerializer(open_orders, many=True).data,
        'pending_orders': BacktestOrderSerializer(pending_orders, many=True).data,
        'trades': BacktestTradeSerializer(trades, many=True).data,
        'analytics': analytics,
    }


class BacktestSymbolSearchView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(
        parameters=[
            OpenApiParameter(name='q', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='category', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='live', type=OpenApiTypes.BOOL, required=False),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        q = request.query_params.get('q', '')
        category = request.query_params.get('category', 'all')
        fetch_live = str(request.query_params.get('live', '1')).lower() not in ('0', 'false', 'no')
        results = search_symbols(q, category=category, fetch_live=fetch_live)
        return Response({
            'results': results,
            'total_count': len(results),
            'categories': list(SYMBOL_CATEGORIES),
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


class BacktestArchiveListView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response({'archives': list_archived_symbols(), 'timeframes': list(ARCHIVE_TIMEFRAMES)})


class BacktestArchiveSyncView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    throttle_scope = 'archive_sync'

    @extend_schema(request=OpenApiTypes.OBJECT, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        symbol = str(data.get('symbol') or '').strip()
        start_date = str(data.get('start_date') or '').strip()
        end_date = str(data.get('end_date') or '').strip() or None
        source = str(data.get('source') or 'AUTO').strip().upper()

        if not symbol or not start_date:
            return Response({'error': 'symbol and start_date (YYYY-MM-DD) are required.'}, status=status.HTTP_400_BAD_REQUEST)

        # Keep web sync calls bounded across all sources (including omitted end_date and BINANCE_VISION)
        try:
            _validate_sync_range(source, start_date, end_date)
            meta = sync_archive_history(symbol, start_date, end_date, source=source)
        except MarketDataError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'archive': meta}, status=status.HTTP_201_CREATED)


class BacktestDatasetUploadCsvView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(request=OpenApiTypes.OBJECT, responses={201: BacktestDatasetSerializer})
    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        symbol = str(data.get('symbol') or 'CUSTOM').strip().upper()[:32]
        timeframe = str(data.get('timeframe') or '15min').strip()
        label = str(data.get('label') or '').strip()
        save_to_archive = _parse_bool(data.get('save_to_archive'), False)
        uploaded = request.FILES.get('file')
        if uploaded is not None:
            if uploaded.size > 50 * 1024 * 1024:
                return Response({'error': 'CSV/ZIP file must be 50 MB or smaller.'}, status=status.HTTP_400_BAD_REQUEST)
            raw_bytes = uploaded.read(50 * 1024 * 1024 + 1)
            if len(raw_bytes) > 50 * 1024 * 1024:
                return Response({'error': 'CSV/ZIP file must be 50 MB or smaller.'}, status=status.HTTP_400_BAD_REQUEST)
            if (uploaded.name or '').lower().endswith('.zip'):
                try:
                    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                        members = [info for info in zf.infolist() if not info.is_dir()]
                        if len(members) > MAX_BACKTEST_ZIP_MEMBERS:
                            return Response(
                                {'error': f'ZIP file must not contain more than {MAX_BACKTEST_ZIP_MEMBERS} files.'},
                                status=status.HTTP_400_BAD_REQUEST,
                            )
                        for info in members:
                            fname = info.filename
                            if '\x00' in fname or fname.startswith(('/', '\\')) or '\\' in fname or '..' in fname.split('/'):
                                return Response({'error': 'ZIP file contains disallowed member path.'}, status=status.HTTP_400_BAD_REQUEST)
                        csv_infos = [
                            info for info in members
                            if info.filename.lower().endswith(('.csv', '.txt', '.tsv'))
                            and 'readme' not in info.filename.lower()
                        ]
                        if not csv_infos:
                            return Response({'error': 'ZIP file contains no CSV/TXT data file.'}, status=status.HTTP_400_BAD_REQUEST)
                        buf = io.BytesIO()
                        total_out = 0
                        comp_base = max(1, len(raw_bytes))
                        with zf.open(csv_infos[0], 'r') as src:
                            while True:
                                chunk = src.read(64 * 1024)
                                if not chunk:
                                    break
                                total_out += len(chunk)
                                if total_out > MAX_BACKTEST_CSV_ZIP_UNCOMPRESSED_BYTES:
                                    return Response(
                                        {'error': 'Extracted CSV must be 100 MB or smaller.'},
                                        status=status.HTTP_400_BAD_REQUEST,
                                    )
                                if total_out > _ZIP_RATIO_FLOOR_BYTES and total_out > comp_base * MAX_BACKTEST_ZIP_RATIO:
                                    return Response(
                                        {'error': 'ZIP archive exceeded maximum allowed compression ratio.'},
                                        status=status.HTTP_400_BAD_REQUEST,
                                    )
                                buf.write(chunk)
                        content = buf.getvalue().decode('utf-8', errors='replace')
                except zipfile.BadZipFile:
                    return Response({'error': 'Uploaded ZIP archive is invalid.'}, status=status.HTTP_400_BAD_REQUEST)
            else:
                content = raw_bytes.decode('utf-8', errors='replace')
        else:
            content = str(data.get('content') or '')
            if len(content.encode('utf-8')) > MAX_BACKTEST_JSON_CONTENT_BYTES:
                return Response({'error': 'CSV content must be 20 MB or smaller.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            if save_to_archive:
                meta = import_csv_to_archive(symbol, content, base_tf=timeframe)
                dataset, _ = BacktestDataset.objects.update_or_create(
                    user=request.user,
                    provider='ARCHIVE',
                    symbol=meta['symbol'],
                    timeframe=meta['base_timeframe'],
                    defaults={
                        'label': label or f"{meta['symbol']} Local Archive",
                        'start_time': meta['start_time'],
                        'end_time': meta['end_time'],
                        'candles_count': int((meta.get('counts') or {}).get(meta['base_timeframe'], 0)),
                    },
                )
            else:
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
        archive_symbol = str(data.get('archive_symbol') or '').strip()
        dataset_id = data.get('dataset_id') or data.get('dataset')
        initial_current_time = None
        requested_tf = normalize_timeframe(str(data.get('timeframe') or '15min'))

        if archive_symbol:
            try:
                canon = canonical_symbol(archive_symbol)
            except MarketDataError as exc:
                return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
            meta = get_archive_meta(canon)
            if not meta:
                return Response(
                    {'error': f'No local Parquet archive found for {archive_symbol}. Sync it first.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            sym_disp = display_symbol(canon)
            base_tf = meta.get('base_timeframe') or '1min'
            dataset, _ = BacktestDataset.objects.update_or_create(
                user=request.user,
                provider='ARCHIVE',
                symbol=sym_disp,
                timeframe=base_tf,
                defaults={
                    'label': f"{sym_disp} Local Archive ({meta.get('source', 'ARCHIVE')})",
                    'start_time': meta.get('start_time'),
                    'end_time': meta.get('end_time'),
                    'candles_count': int((meta.get('counts') or {}).get(base_tf, 0)),
                },
            )
            start_ts = int(meta.get('start_time') or 0)
            end_ts = int(meta.get('end_time') or 0)
            if data.get('start_date'):
                try:
                    req_dt = parse_date_to_utc(str(data['start_date']), end_of_day=False)
                    initial_current_time = max(start_ts, min(end_ts, int(req_dt.timestamp())))
                except MarketDataError as exc:
                    return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
            else:
                # Start ~70% through the archive so the chart has rich history left AND room to replay forward
                initial_current_time = start_ts + int((end_ts - start_ts) * 0.7) if end_ts > start_ts else start_ts
        elif dataset_id:
            dataset = get_object_or_404(BacktestDataset, pk=dataset_id, user=request.user)
            if dataset.provider == 'ARCHIVE':
                start_ts = int(dataset.start_time or 0)
                end_ts = int(dataset.end_time or 0)
                initial_current_time = start_ts + int((end_ts - start_ts) * 0.7) if end_ts > start_ts else start_ts
        else:
            symbol = str(data.get('symbol') or 'EUR/USD').strip()
            timeframe = str(data.get('timeframe') or '15min').strip()
            provider = str(data.get('provider') or 'AUTO').strip().upper()
            req_start = str(data.get('start_date')).strip() if data.get('start_date') else None
            req_end = str(data.get('end_date')).strip() if data.get('end_date') else None
            use_archive_first = provider in ('AUTO', 'ARCHIVE', 'EXNESS', 'BINANCE_VISION', 'DUKASCOPY') and is_likely_archive_symbol(symbol)

            dataset = None
            if use_archive_first:
                try:
                    canon = canonical_symbol(symbol)
                    meta = get_archive_meta(canon)
                    needs_sync = meta is None
                    if not needs_sync and req_start and meta.get('start_time'):
                        req_start_ts = int(parse_date_to_utc(req_start).timestamp())
                        if req_start_ts < int(meta['start_time']) - 86400:
                            needs_sync = True
                    if needs_sync:
                        now_utc = datetime.now(tz=dt_timezone.utc)
                        sync_end = req_end or now_utc.strftime('%Y-%m-%d')
                        if req_start:
                            sync_start = req_start
                        else:
                            default_days = 30 if is_heavy_tick_symbol(canon) else 60
                            sync_start = (now_utc - timedelta(days=default_days)).strftime('%Y-%m-%d')
                        sync_src = 'AUTO' if provider in ('AUTO', 'ARCHIVE') else provider
                        try:
                            _validate_sync_range(sync_src, sync_start, sync_end)
                        except MarketDataError as exc:
                            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
                        meta = sync_archive_history(symbol, sync_start, sync_end, source=sync_src)

                    sym_disp = display_symbol(canon)
                    base_tf = meta.get('base_timeframe') or '1min'
                    dataset, _ = BacktestDataset.objects.update_or_create(
                        user=request.user,
                        provider='ARCHIVE',
                        symbol=sym_disp,
                        timeframe=base_tf,
                        defaults={
                            'label': f"{sym_disp} Local Archive ({meta.get('source', 'ARCHIVE')})",
                            'start_time': meta.get('start_time'),
                            'end_time': meta.get('end_time'),
                            'candles_count': int((meta.get('counts') or {}).get(base_tf, 0)),
                        },
                    )
                    archive_symbol = sym_disp
                    start_ts = int(meta.get('start_time') or 0)
                    end_ts = int(meta.get('end_time') or 0)
                    if req_start:
                        req_dt = parse_date_to_utc(req_start, end_of_day=False)
                        initial_current_time = max(start_ts, min(end_ts, int(req_dt.timestamp())))
                    else:
                        initial_current_time = start_ts + int((end_ts - start_ts) * 0.7) if end_ts > start_ts else start_ts
                except MarketDataError:
                    # Fall back cleanly to Twelve Data / Binance REST when an exotic pair isn't in Exness/Binance Vision
                    dataset = None

            if dataset is None:
                try:
                    outputsize = int(data.get('outputsize') or 1500)
                except (TypeError, ValueError):
                    outputsize = 1500
                try:
                    fallback_provider = 'AUTO' if provider in ('ARCHIVE', 'EXNESS', 'BINANCE_VISION', 'DUKASCOPY') else provider
                    dataset, _ = fetch_or_get_dataset(
                        request.user,
                        symbol=symbol,
                        timeframe=timeframe,
                        provider=fallback_provider,
                        outputsize=outputsize,
                        start_date=req_start,
                        end_date=req_end,
                    )
                except MarketDataError as exc:
                    return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        try:
            starting_bal = _parse_dec(data.get('starting_balance'), Decimal('100000.00'))
            comm_per_lot = _parse_dec(data.get('commission_per_lot'), Decimal('0.00'))
            spread_pips = _parse_dec(data.get('spread_pips'), Decimal('0.00'))
            quote_rate = _parse_dec(data.get('quote_to_account_rate'), Decimal('1.000000'))
            contract_override = _parse_dec(data.get('contract_size_override'), None)
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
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

        name = str(data.get('name') or f'{dataset.symbol} {requested_tf if archive_symbol else dataset.timeframe} Replay').strip()[:120]
        session = BacktestSession.objects.create(
            user=request.user,
            dataset=dataset,
            name=name,
            symbol=dataset.symbol,
            base_timeframe=requested_tf if archive_symbol else dataset.timeframe,
            starting_balance=starting_bal,
            current_balance=starting_bal,
            commission_per_lot=max(Decimal('0.00'), comm_per_lot),
            spread_pips=max(Decimal('0.00'), spread_pips),
            quote_to_account_rate=max(Decimal('0.000001'), quote_rate),
            contract_size_override=contract_override,
            cursor_index=cursor_idx,
            current_time=initial_current_time,
        )
        return Response(
            _build_state_payload(session, display_tf=requested_tf if archive_symbol else None, htf_tf=data.get('htf_tf')),
            status=status.HTTP_201_CREATED,
        )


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
                    try:
                        val = _parse_dec(request.data[field])
                    except ValueError as exc:
                        return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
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
            OpenApiParameter(name='fetch_mtf', type=OpenApiTypes.BOOL, required=False),
            OpenApiParameter(name='before_time', type=OpenApiTypes.INT, required=False),
            OpenApiParameter(name='limit', type=OpenApiTypes.INT, required=False),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request, pk: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        fetch_mtf = str(request.query_params.get('fetch_mtf') or '').lower() in ('1', 'true', 'yes')
        raw_before = request.query_params.get('before_time')
        raw_limit = request.query_params.get('limit')
        try:
            before_time = int(raw_before) if raw_before not in (None, '') else None
        except (TypeError, ValueError):
            before_time = None
        try:
            limit = max(50, min(5000, int(raw_limit or 1500)))
        except (TypeError, ValueError):
            limit = 1500
        return Response(
            _build_state_payload(
                session,
                display_tf=request.query_params.get('display_tf'),
                htf_tf=request.query_params.get('htf_tf'),
                allow_mtf_fetch=fetch_mtf,
                before_time=before_time,
                limit=limit,
            )
        )


class BacktestSessionJumpView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, pk: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        data = request.data or {}
        raw_target = data.get('target_time') or data.get('target_date')
        if raw_target in (None, ''):
            return Response({'error': 'target_date or target_time is required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            target_ts = int(parse_date_to_utc(raw_target, end_of_day=(isinstance(raw_target, str) and len(raw_target.strip()) == 10)).timestamp())
        except MarketDataError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if is_archive_session(session):
            jump_archive_session_to(session, target_ts)
        else:
            candles = get_session_candles(session)
            if not candles:
                return Response({'error': 'Dataset has no candles.'}, status=status.HTTP_400_BAD_REQUEST)
            target_idx = 0
            for i, c in enumerate(candles):
                if int(c.time) <= target_ts:
                    target_idx = i
                else:
                    break
            if target_idx > session.cursor_index:
                advance_session_to(session, target_idx)
            elif target_idx < session.cursor_index:
                rewind_session_to(session, target_idx)

        return Response(_build_state_payload(session, display_tf=data.get('display_tf'), htf_tf=data.get('htf_tf')))


class BacktestSessionLoadMoreView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, pk: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        data = request.data or {}
        target_tf = data.get('target_tf') or data.get('display_tf') or session.base_timeframe
        try:
            count = int(data.get('count') or 1500)
        except (TypeError, ValueError):
            count = 1500

        if is_archive_session(session):
            raw_before = data.get('before_time')
            try:
                before_time = int(raw_before) if raw_before not in (None, '') else None
            except (TypeError, ValueError):
                before_time = None
            older, has_more = query_archive_candles(
                session.symbol,
                target_tf,
                end_time=int(session.current_time or session.dataset.end_time or 0),
                before_time=before_time,
                limit=max(100, min(5000, count)),
                include_forming_from_base=False,
            )
            return Response({
                'loaded_timeframe': normalize_timeframe(target_tf),
                'prepended_candles': older,
                'added_candles': len(older),
                'has_more_left': has_more,
            })

        try:
            added = prepend_earlier_candles(session, count=count, target_timeframe=target_tf)
        except MarketDataError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        payload = _build_state_payload(session, display_tf=data.get('display_tf'), htf_tf=data.get('htf_tf'))
        payload['added_candles'] = added
        payload['has_more_left'] = added > 0
        payload['loaded_timeframe'] = normalize_timeframe(target_tf)
        return Response(payload)


class BacktestSessionAdvanceView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, pk: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        data = request.data or {}
        steps = max(1, min(500, int(data.get('steps') or 1)))
        try:
            if is_archive_session(session):
                advance_archive_session_by(session, steps=steps, timeframe=data.get('display_tf') or session.base_timeframe)
            elif 'target_index' in data and data['target_index'] not in (None, ''):
                advance_session_to(session, int(data['target_index']))
            else:
                advance_session_to(session, session.cursor_index + steps)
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
        steps = max(1, min(500, int(data.get('steps') or 1)))
        try:
            if is_archive_session(session):
                rewind_archive_session_by(session, steps=steps, timeframe=data.get('display_tf') or session.base_timeframe)
            elif 'target_index' in data and data['target_index'] not in (None, ''):
                rewind_session_to(session, int(data['target_index']))
            else:
                rewind_session_to(session, session.cursor_index - steps)
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_build_state_payload(session, display_tf=data.get('display_tf'), htf_tf=data.get('htf_tf')))


class BacktestSessionOrderCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=OpenApiTypes.OBJECT, responses={201: OpenApiTypes.OBJECT})
    def post(self, request, pk: int):
        session = get_object_or_404(BacktestSession.objects.select_related('dataset'), pk=pk, user=request.user)
        current_candle = get_current_bar(session)
        if not current_candle:
            return Response({'error': 'Session dataset has no candles.'}, status=status.HTTP_400_BAD_REQUEST)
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
                breakeven=_parse_bool(data.get('breakeven'), False),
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
        current_candle = get_current_bar(session)
        if not current_candle:
            return Response({'error': 'Session dataset has no candles.'}, status=status.HTTP_400_BAD_REQUEST)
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
