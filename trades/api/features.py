import csv
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
import hashlib
import hmac
import io
import json
import secrets
import time

from django.conf import settings
from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

MAX_ECONOMIC_CSV_BYTES = 2 * 1024 * 1024
MAX_ECONOMIC_CSV_ROWS = 2000
MAX_TRADE_IMPORT_BYTES = 10 * 1024 * 1024
STRIPE_REPLAY_TOLERANCE_SECONDS = 300
STRIPE_EVENT_TTL_SECONDS = 86400

from ..cache import bump_user_analytics_cache
from ..models import (
    AlertNotification,
    BrokerSyncKey,
    DailyJournalEntry,
    EconomicEvent,
    ImportBatch,
    MistakeTag,
    ShareLink,
    Trade,
    TradingAccount,
    UserSubscription,
)
from ..selectors.analytics import get_prop_risk_status, get_public_share_payload
from ..services.csv_importer import import_trades_from_text, rollback_import_batch
from ..services.notifications import evaluate_and_emit_risk_alerts
from ..services.sample_workspace import clear_sample_workspace, seed_sample_workspace
from .auth import API_AUTH_CLASSES
from .serializers import (
    AlertNotificationSerializer,
    BrokerSyncKeySerializer,
    DailyJournalEntrySerializer,
    EconomicEventSerializer,
    ImportBatchSerializer,
    MistakeTagSerializer,
    ShareLinkSerializer,
    TradeSerializer,
    UserSubscriptionSerializer,
)


def _hash_sync_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode('utf-8')).hexdigest()


class BrokerWebhookThrottle(SimpleRateThrottle):
    """Rate-limit broker webhook ingestion by hashed sync key (falling back to IP)."""

    scope = 'broker_webhook'

    def get_cache_key(self, request, view):
        raw_key = (request.headers.get('X-EdgeForge-Sync-Key') or '').strip()
        if raw_key:
            ident = f'key_{_hash_sync_key(raw_key)[:32]}'
        else:
            ident = self.get_ident(request)
        return self.cache_format % {'scope': self.scope, 'ident': ident}


class MistakeTagViewSet(viewsets.ModelViewSet):
    queryset = MistakeTag.objects.none()
    serializer_class = MistakeTagSerializer
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    pagination_class = None

    def get_queryset(self):
        return MistakeTag.objects.filter(user=self.request.user).order_by('name', 'id')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class DailyJournalEntryViewSet(viewsets.ModelViewSet):
    queryset = DailyJournalEntry.objects.none()
    serializer_class = DailyJournalEntrySerializer
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    pagination_class = None

    def get_queryset(self):
        qs = DailyJournalEntry.objects.filter(user=self.request.user).order_by('-entry_date')
        entry_date = self.request.query_params.get('entry_date')
        if entry_date:
            qs = qs.filter(entry_date=entry_date)
        return qs

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=False, methods=['post'], url_path='upsert')
    def upsert(self, request):
        entry_date = request.data.get('entry_date')
        if not entry_date:
            return Response({'entry_date': ['entry_date is required.']}, status=status.HTTP_400_BAD_REQUEST)
        existing = DailyJournalEntry.objects.filter(user=request.user, entry_date=entry_date).first()
        serializer = self.get_serializer(existing, data=request.data, partial=bool(existing))
        serializer.is_valid(raise_exception=True)
        instance = serializer.save(user=request.user)
        return Response(
            self.get_serializer(instance).data,
            status=status.HTTP_200_OK if existing else status.HTTP_201_CREATED,
        )


class EconomicEventViewSet(viewsets.ModelViewSet):
    queryset = EconomicEvent.objects.none()
    serializer_class = EconomicEventSerializer
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    pagination_class = None

    def get_queryset(self):
        qs = EconomicEvent.objects.filter(Q(user=self.request.user) | Q(user__isnull=True)).order_by('event_time', 'id')
        currency = self.request.query_params.get('currency')
        impact = self.request.query_params.get('impact')
        if currency:
            qs = qs.filter(currency__iexact=currency.strip())
        if impact:
            qs = qs.filter(impact__iexact=impact.strip())
        return qs

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def perform_update(self, serializer):
        if serializer.instance.user_id != self.request.user.id:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Global events are read-only.')
        serializer.save()

    def perform_destroy(self, instance):
        if instance.user_id != self.request.user.id:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Global events are read-only.')
        instance.delete()

    @action(detail=False, methods=['post'], url_path='import-csv')
    def import_csv(self, request):
        raw_text = ''
        uploaded = request.FILES.get('file')
        if uploaded:
            if uploaded.size > MAX_ECONOMIC_CSV_BYTES:
                return Response({'error': 'Economic event CSV must not exceed 2 MB.'}, status=status.HTTP_400_BAD_REQUEST)
            raw_bytes = uploaded.read(MAX_ECONOMIC_CSV_BYTES + 1)
            if len(raw_bytes) > MAX_ECONOMIC_CSV_BYTES:
                return Response({'error': 'Economic event CSV must not exceed 2 MB.'}, status=status.HTTP_400_BAD_REQUEST)
            raw_text = raw_bytes.decode('utf-8', errors='replace')
        else:
            raw_text = str(request.data.get('content') or '') if isinstance(request.data, dict) else ''
            if len(raw_text.encode('utf-8')) > MAX_ECONOMIC_CSV_BYTES:
                return Response({'error': 'Economic event CSV content must not exceed 2 MB.'}, status=status.HTTP_400_BAD_REQUEST)
        if not raw_text.strip():
            return Response({'error': 'Provide CSV file or content.'}, status=status.HTTP_400_BAD_REQUEST)

        reader = csv.DictReader(io.StringIO(raw_text.strip()))
        to_create = []
        row_count = 0
        for row in reader:
            row_count += 1
            if row_count > MAX_ECONOMIC_CSV_ROWS:
                return Response(
                    {'error': f'Economic event CSV must not exceed {MAX_ECONOMIC_CSV_ROWS} rows.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            title = (row.get('title') or row.get('event') or '').strip()
            currency = (row.get('currency') or 'USD').strip().upper()[:10]
            impact = (row.get('impact') or 'HIGH').strip().upper()
            if impact not in ('HIGH', 'MEDIUM', 'LOW'):
                impact = 'HIGH'
            raw_time = (row.get('event_time') or row.get('time') or row.get('date') or '').strip()
            if not title or not raw_time:
                continue
            try:
                dt = datetime.fromisoformat(raw_time.replace('Z', '+00:00'))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=dt_timezone.utc)
            except ValueError:
                continue
            try:
                buf_minutes = int(row.get('buffer_minutes') or 5)
            except (TypeError, ValueError):
                buf_minutes = 5
            buf_minutes = max(0, min(1440, buf_minutes))
            to_create.append(EconomicEvent(
                user=request.user,
                title=title[:160],
                currency=currency,
                impact=impact,
                event_time=dt,
                forecast=(row.get('forecast') or '')[:40],
                previous=(row.get('previous') or '')[:40],
                actual=(row.get('actual') or '')[:40],
                buffer_minutes=buf_minutes,
            ))
        if to_create:
            EconomicEvent.objects.bulk_create(to_create)
        return Response({'created_count': len(to_create)}, status=status.HTTP_201_CREATED)


class AlertNotificationViewSet(viewsets.ModelViewSet):
    queryset = AlertNotification.objects.none()
    serializer_class = AlertNotificationSerializer
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    pagination_class = None
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return AlertNotification.objects.filter(user=self.request.user).order_by('-created_at')

    @action(detail=True, methods=['post'], url_path='mark-read')
    def mark_read(self, request, pk=None):
        notif = self.get_object()
        notif.is_read = True
        notif.save(update_fields=['is_read'])
        return Response(self.get_serializer(notif).data)

    @action(detail=False, methods=['post'], url_path='mark-all-read')
    def mark_all_read(self, request):
        updated = self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({'updated_count': updated})


class ShareLinkViewSet(viewsets.ModelViewSet):
    queryset = ShareLink.objects.none()
    serializer_class = ShareLinkSerializer
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    pagination_class = None

    def get_queryset(self):
        return ShareLink.objects.filter(user=self.request.user).select_related('account').order_by('-created_at')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user, token=secrets.token_urlsafe(24))


class PublicShareView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'anon'

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request, token: str):
        link = ShareLink.objects.select_related('user', 'account').filter(token=token, is_active=True).first()
        if link is None:
            return Response({'error': 'Share link not found or revoked.'}, status=status.HTTP_404_NOT_FOUND)
        if link.expires_at and link.expires_at <= timezone.now():
            return Response({'error': 'Share link has expired.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(get_public_share_payload(link))


class BrokerSyncKeyViewSet(viewsets.ModelViewSet):
    queryset = BrokerSyncKey.objects.none()
    serializer_class = BrokerSyncKeySerializer
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    pagination_class = None
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return BrokerSyncKey.objects.filter(user=self.request.user).select_related('account').order_by('-created_at')

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw_key = f"ef_live_{secrets.token_urlsafe(24)}"
        instance = serializer.save(
            user=request.user,
            key_prefix=raw_key[:12],
            key_hash=_hash_sync_key(raw_key),
        )
        data = self.get_serializer(instance).data
        data['raw_key'] = raw_key
        return Response(data, status=status.HTTP_201_CREATED)


class BrokerWebhookIngestView(APIView):
    """Push closed trades directly from MT4/MT5 EA, cTrader bot, or script via revocable sync key."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [BrokerWebhookThrottle]

    @extend_schema(request=OpenApiTypes.OBJECT, responses={201: TradeSerializer})
    def post(self, request):
        raw_key = (request.headers.get('X-EdgeForge-Sync-Key') or '').strip()
        if not raw_key:
            return Response({'error': 'Missing X-EdgeForge-Sync-Key header.'}, status=status.HTTP_401_UNAUTHORIZED)

        sync_key = (
            BrokerSyncKey.objects.select_related('user', 'account')
            .filter(key_hash=_hash_sync_key(raw_key), is_active=True)
            .first()
        )
        if sync_key is None:
            return Response({'error': 'Invalid or revoked sync key.'}, status=status.HTTP_401_UNAUTHORIZED)

        if not isinstance(request.data, dict):
            return Response({'error': 'Request body must be a JSON object.'}, status=status.HTTP_400_BAD_REQUEST)

        payload = dict(request.data)
        raw_ticket = payload.get('external_ticket') if payload.get('external_ticket') is not None else payload.get('ticket')
        ticket = str(raw_ticket or '').strip()[:100]
        existing = (
            Trade.objects.filter(
                user=sync_key.user,
                account=sync_key.account,
                external_ticket=ticket,
            ).first()
            if ticket
            else None
        )
        payload.pop('account_id', None)
        payload.pop('strategies', None)
        payload.pop('mistakes', None)
        payload['external_ticket'] = ticket

        serializer = TradeSerializer(existing, data=payload, partial=bool(existing))
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        serializer.validated_data.pop('account_type', None)
        serializer.validated_data.pop('account_name', None)
        trade = serializer.save(user=sync_key.user, account=sync_key.account)
        sync_key.last_used_at = timezone.now()
        sync_key.save(update_fields=['last_used_at'])
        bump_user_analytics_cache(sync_key.user_id)

        try:
            risk = get_prop_risk_status(sync_key.user, account_id=sync_key.account_id)
            evaluate_and_emit_risk_alerts(sync_key.user, risk)
        except Exception:
            pass

        return Response(
            TradeSerializer(trade).data,
            status=status.HTTP_200_OK if existing else status.HTTP_201_CREATED,
        )


class ImportBatchViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ImportBatch.objects.none()
    serializer_class = ImportBatchSerializer
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    pagination_class = None

    def get_queryset(self):
        return ImportBatch.objects.filter(user=self.request.user).order_by('-created_at')

    @action(detail=True, methods=['post'], url_path='rollback')
    def rollback(self, request, pk=None):
        batch = self.get_object()
        deleted = rollback_import_batch(batch)
        return Response({'deleted_count': deleted, 'status': batch.status})


class TradeCsvImportView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        if not isinstance(request.data, dict):
            return Response({'error': 'Request body must be a JSON object.'}, status=status.HTTP_400_BAD_REQUEST)
        source_format = str(request.data.get('source_format') or 'GENERIC').upper()
        dry_run_raw = request.data.get('dry_run', False)
        dry_run = str(dry_run_raw).lower() in ('true', '1', 'yes') if isinstance(dry_run_raw, str) else bool(dry_run_raw)
        account_id = request.data.get('account_id')
        account = None
        if account_id not in (None, '', 'null'):
            try:
                parsed_account_id = int(account_id)
            except (TypeError, ValueError):
                return Response({'error': 'account_id must be a valid integer.'}, status=status.HTTP_400_BAD_REQUEST)
            account = TradingAccount.objects.filter(user=request.user, pk=parsed_account_id).first()
            if account is None:
                return Response({'error': 'Target trading account not found.'}, status=status.HTTP_404_NOT_FOUND)

        column_mapping = request.data.get('column_mapping') or None
        if isinstance(column_mapping, str):
            try:
                column_mapping = json.loads(column_mapping)
            except ValueError:
                column_mapping = None

        uploaded = request.FILES.get('file')
        if uploaded is not None:
            if uploaded.size > MAX_TRADE_IMPORT_BYTES:
                return Response({'error': 'Import file must not exceed 10 MB.'}, status=status.HTTP_400_BAD_REQUEST)
            raw_bytes = uploaded.read(MAX_TRADE_IMPORT_BYTES + 1)
            if len(raw_bytes) > MAX_TRADE_IMPORT_BYTES:
                return Response({'error': 'Import file must not exceed 10 MB.'}, status=status.HTTP_400_BAD_REQUEST)
            content = raw_bytes.decode('utf-8', errors='replace')
            filename = uploaded.name
        else:
            content = str(request.data.get('content') or '')
            if len(content.encode('utf-8')) > MAX_TRADE_IMPORT_BYTES:
                return Response({'error': 'Import content must not exceed 10 MB.'}, status=status.HTTP_400_BAD_REQUEST)
            filename = str(request.data.get('filename') or 'paste.csv')

        if not content.strip():
            return Response({'error': 'Upload a CSV/HTML statement file or paste statement rows.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            result = import_trades_from_text(
                user=request.user,
                content=content,
                source_format=source_format,
                account=account,
                filename=filename,
                column_mapping=column_mapping,
                dry_run=dry_run,
            )
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if not dry_run and result.imported_count > 0:
            try:
                risk = get_prop_risk_status(request.user, account_id=account.id if account else None)
                evaluate_and_emit_risk_alerts(request.user, risk)
            except Exception:
                pass

        return Response(
            {
                'batch_id': result.batch_id,
                'source_format': result.source_format,
                'dry_run': result.dry_run,
                'total_rows': result.total_rows,
                'imported_count': result.imported_count,
                'duplicate_count': result.duplicate_count,
                'error_count': result.error_count,
                'preview': result.preview,
                'errors': result.errors,
            },
            status=status.HTTP_200_OK if dry_run else status.HTTP_201_CREATED,
        )


class SampleWorkspaceView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=None, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        res = seed_sample_workspace(request.user)
        return Response(res, status=status.HTTP_201_CREATED)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def delete(self, request):
        deleted = clear_sample_workspace(request.user)
        return Response({'deleted_trades': deleted, 'message': f'Removed {deleted} sample demo trades.'})


class BillingStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        sub, _ = UserSubscription.objects.get_or_create(user=request.user)
        return Response({
            'billing_enabled': bool(getattr(settings, 'BILLING_ENABLED', False)),
            'subscription': UserSubscriptionSerializer(sub).data,
            'has_sample_trades': Trade.objects.filter(user=request.user, is_sample=True).exists(),
        })


class StripeWebhookView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'stripe_webhook'

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        secret = getattr(settings, 'STRIPE_WEBHOOK_SECRET', '')
        if not secret:
            return Response({'error': 'Stripe billing webhooks are not enabled.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        sig_header = request.headers.get('Stripe-Signature', '')
        timestamp_raw = ''
        v1_sigs: list[str] = []
        for raw_part in sig_header.split(','):
            part = raw_part.strip()
            if part.startswith('t='):
                timestamp_raw = part[2:].strip()
            elif part.startswith('v1='):
                sig_val = part[3:].strip()
                if sig_val:
                    v1_sigs.append(sig_val)

        if not timestamp_raw or not v1_sigs:
            return Response({'error': 'Missing Stripe-Signature components.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            timestamp_int = int(timestamp_raw)
        except ValueError:
            return Response({'error': 'Invalid Stripe-Signature timestamp.'}, status=status.HTTP_400_BAD_REQUEST)

        if abs(int(time.time()) - timestamp_int) > STRIPE_REPLAY_TOLERANCE_SECONDS:
            return Response({'error': 'Stripe-Signature timestamp outside replay tolerance.'}, status=status.HTTP_400_BAD_REQUEST)

        signed_payload = f"{timestamp_raw}.".encode('utf-8') + request.body
        expected = hmac.new(secret.encode('utf-8'), signed_payload, hashlib.sha256).hexdigest()
        if not any(hmac.compare_digest(expected, sig) for sig in v1_sigs):
            return Response({'error': 'Invalid webhook signature.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            event_payload = json.loads(request.body.decode('utf-8')) if request.body else {}
        except (UnicodeDecodeError, ValueError):
            return Response({'error': 'Invalid JSON webhook body.'}, status=status.HTTP_400_BAD_REQUEST)

        if isinstance(event_payload, dict):
            event_id = str(event_payload.get('id') or '').strip()
            if event_id:
                cache_key = f'edgeforge:stripe_evt:{hashlib.sha256(event_id.encode("utf-8")).hexdigest()[:32]}'
                if not cache.add(cache_key, 1, timeout=STRIPE_EVENT_TTL_SECONDS):
                    return Response({'received': True, 'duplicate': True}, status=status.HTTP_200_OK)

        return Response({'received': True})
