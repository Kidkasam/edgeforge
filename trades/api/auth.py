import csv
from datetime import timedelta
import io
import json
import logging
import re
from urllib.parse import urlparse
import uuid

from django.conf import settings
from django.core.cache import cache
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.db.models import Case, Count, Q, Sum, When
from django.http import StreamingHttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import permissions, status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from ..cache import bump_user_analytics_cache
from ..models import EmailVerification, Strategy, Trade, TradingAccount, UserProfile
from ..services.email import send_welcome_email
from ..services.password_reset import (
    PasswordResetError,
    confirm_password_reset,
    request_password_reset,
    verify_reset_credentials,
)
from ..services.trade_service import ensure_user_defaults
from .schema_serializers import (
    AuthSessionResponseSerializer,
    LoginRequestSerializer,
    MessageResponseSerializer,
    RefreshResponseSerializer,
    UserProfileResponseSerializer,
    VerifyResetCodeResponseSerializer,
)
from .serializers import (
    ChangePasswordSerializer,
    ForgotPasswordSerializer,
    ResetPasswordSerializer,
    StrategySerializer,
    TradeSerializer,
    TradingAccountSerializer,
    UserProfileUpdateSerializer,
    UserRegisterSerializer,
    VerifyResetCodeSerializer,
)

logger = logging.getLogger(__name__)

API_AUTH_CLASSES = [JWTAuthentication]
EMAIL_VERIFICATION_TTL_HOURS = 24


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    max_age = int(settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds())
    response.set_cookie(
        key=settings.JWT_REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        httponly=settings.JWT_REFRESH_COOKIE_HTTPONLY,
        secure=settings.JWT_REFRESH_COOKIE_SECURE,
        samesite=settings.JWT_REFRESH_COOKIE_SAMESITE,
        path=settings.JWT_REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    paths = {settings.JWT_REFRESH_COOKIE_PATH, '/api/'}
    for path in paths:
        response.delete_cookie(
            key=settings.JWT_REFRESH_COOKIE_NAME,
            path=path,
            samesite=settings.JWT_REFRESH_COOKIE_SAMESITE,
        )


def _blacklist_all_refresh_tokens(user: User) -> None:
    for outstanding in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=outstanding)


def _is_allowed_cookie_origin(request) -> bool:
    """Validate Origin (or Referer when Origin is absent) against trusted frontend origins."""
    raw = (request.headers.get('Origin') or '').strip()
    if not raw:
        raw = (request.headers.get('Referer') or '').strip()
    if not raw:
        return True

    parsed = urlparse(raw)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        return False
    candidate = f"{parsed.scheme}://{parsed.netloc}".rstrip('/')

    allowed_origins = {o.rstrip('/') for o in getattr(settings, 'CORS_ALLOWED_ORIGINS', [])}
    if candidate in allowed_origins:
        return True

    for pattern in getattr(settings, 'CORS_ALLOWED_ORIGIN_REGEXES', []):
        if re.fullmatch(pattern, candidate):
            return True
    return False


def _sanitize_csv_cell(value):
    if value is None:
        return ''
    text = str(value)
    if text and text[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + text
    return text


def _issue_jwt_response(user: User, payload: dict, status_code: int = status.HTTP_200_OK) -> Response:
    refresh = RefreshToken.for_user(user)
    body = {
        **payload,
        'access': str(refresh.access_token),
        'username': user.username,
    }
    response = Response(body, status=status_code)
    _set_refresh_cookie(response, str(refresh))
    return response


def _serialize_user_profile(user: User) -> dict:
    profile, _ = UserProfile.objects.get_or_create(user=user)
    verification = EmailVerification.objects.filter(user=user).first()

    trade_stats = Trade.objects.filter(user=user).aggregate(
        total_trades=Count('id'),
        lifetime_pnl=Sum('profit_loss'),
        wins=Count(Case(When(profit_loss__gt=0, then=1))),
    )
    total_trades = trade_stats['total_trades'] or 0
    wins = trade_stats['wins'] or 0
    win_rate = round((wins / total_trades) * 100, 1) if total_trades else 0.0

    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "date_joined": user.date_joined,
        "last_login": user.last_login,
        "email_verified": bool(verification and verification.verified),
        "display_name": profile.display_name,
        "timezone": profile.timezone,
        "preferred_currency": profile.preferred_currency,
        "default_session": profile.default_session,
        "default_risk_pct": float(profile.default_risk_pct),
        "bio": profile.bio,
        "alert_webhook_url": profile.alert_webhook_url,
        "updated_at": profile.updated_at,
        "stats": {
            "total_trades": total_trades,
            "total_accounts": TradingAccount.objects.filter(user=user).count(),
            "total_strategies": Strategy.objects.filter(user=user).count(),
            "lifetime_pnl": round(float(trade_stats['lifetime_pnl'] or 0), 2),
            "win_rate": win_rate,
        },
    }


class RegisterAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'auth_burst'

    @extend_schema(request=UserRegisterSerializer, responses=AuthSessionResponseSerializer)
    def post(self, request):
        serializer = UserRegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            user = serializer.save()
            user.is_active = True
            user.save(update_fields=['is_active'])
            ensure_user_defaults(user)
            now = timezone.now()
            verification = EmailVerification.objects.create(
                user=user,
                token=str(uuid.uuid4()),
                expires_at=now + timedelta(hours=EMAIL_VERIFICATION_TTL_HOURS),
            )

        frontend_base = getattr(settings, 'FRONTEND_URL', 'https://edgeforge-nu.vercel.app').rstrip('/')
        verify_url = f"{frontend_base}/verify-email?token={verification.token}"
        try:
            send_welcome_email(
                username=user.username,
                to_email=user.email,
                verify_url=verify_url,
            )
        except Exception as exc:
            logger.warning("Non-blocking welcome email delivery failed for user=%s: %s", user.id, exc)

        return _issue_jwt_response(
            user,
            {"message": "User registered successfully."},
            status_code=status.HTTP_201_CREATED,
        )


class LoginAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'auth_burst'

    @extend_schema(request=LoginRequestSerializer, responses=AuthSessionResponseSerializer)
    def post(self, request):
        identifier = (request.data.get('username') or request.data.get('email') or '').strip()
        password = request.data.get('password') or ''

        if not identifier or not password:
            return Response(
                {"error": "Username/email and password are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user_check = User.objects.filter(
            Q(username__iexact=identifier) | Q(email__iexact=identifier)
        ).first()

        auth_username = user_check.username if user_check else identifier
        user = authenticate(username=auth_username, password=password)
        if user and user.is_active:
            login(request, user)
            return _issue_jwt_response(user, {"message": "Logged in successfully."})

        return Response({"error": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)


class RefreshTokenAPIView(APIView):
    """Issue a new short-lived access token from the HttpOnly refresh cookie and rotate."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'auth_burst'

    @extend_schema(request=None, responses=RefreshResponseSerializer)
    def post(self, request):
        if not _is_allowed_cookie_origin(request):
            return Response({"error": "Origin not allowed."}, status=status.HTTP_403_FORBIDDEN)

        raw_refresh = request.COOKIES.get(settings.JWT_REFRESH_COOKIE_NAME)
        if not raw_refresh:
            return Response({"error": "Refresh token missing."}, status=status.HTTP_401_UNAUTHORIZED)

        serializer = TokenRefreshSerializer(data={'refresh': raw_refresh})
        try:
            serializer.is_valid(raise_exception=True)
        except (TokenError, AuthenticationFailed, User.DoesNotExist):
            try:
                RefreshToken(raw_refresh).blacklist()
            except TokenError:
                pass
            response = Response(
                {"error": "Invalid or expired refresh session."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
            _clear_refresh_cookie(response)
            return response

        data = dict(serializer.validated_data)
        new_refresh = data.pop('refresh', None)
        access_str = data['access']
        token_payload = AccessToken(access_str)
        user_id = token_payload.get('user_id')
        user_obj = (
            User.objects.filter(pk=user_id).only('username', 'is_active').first()
            if user_id is not None
            else None
        )
        if user_obj is None or not user_obj.is_active:
            if new_refresh:
                try:
                    RefreshToken(new_refresh).blacklist()
                except TokenError:
                    pass
            response = Response(
                {"error": "Account is inactive or no longer exists."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
            _clear_refresh_cookie(response)
            return response

        response = Response({'access': access_str, 'username': user_obj.username}, status=status.HTTP_200_OK)
        if new_refresh:
            _set_refresh_cookie(response, new_refresh)
        return response


class LogoutAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=None, responses=MessageResponseSerializer)
    def post(self, request):
        if not _is_allowed_cookie_origin(request):
            return Response({"error": "Origin not allowed."}, status=status.HTTP_403_FORBIDDEN)

        raw_refresh = request.COOKIES.get(settings.JWT_REFRESH_COOKIE_NAME)
        if raw_refresh:
            try:
                token = RefreshToken(raw_refresh)
                token.blacklist()
            except TokenError:
                pass

        raw_logout_all = request.data.get('logout_all') if isinstance(request.data, dict) else None
        if raw_logout_all is None:
            raw_logout_all = request.query_params.get('logout_all')
        logout_all = str(raw_logout_all).lower() in ('true', '1', 'yes')

        if logout_all:
            try:
                auth_result = JWTAuthentication().authenticate(request)
                if auth_result is not None and auth_result[0].is_authenticated:
                    _blacklist_all_refresh_tokens(auth_result[0])
            except (TokenError, AuthenticationFailed):
                pass

        logout(request)
        response = Response({"message": "Logged out successfully"}, status=status.HTTP_200_OK)
        _clear_refresh_cookie(response)
        return response


class ForgotPasswordAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'password_reset_request'

    @extend_schema(request=ForgotPasswordSerializer, responses=MessageResponseSerializer)
    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        email = serializer.validated_data['email']
        origin = request.headers.get('Origin')
        request_password_reset(email=email, origin_header=origin)

        return Response(
            {
                "message": "If an account exists for that email, we have sent password reset instructions and a 6-digit security code."
            },
            status=status.HTTP_200_OK,
        )


class VerifyResetCodeAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'password_reset_confirm'

    @extend_schema(request=VerifyResetCodeSerializer, responses=VerifyResetCodeResponseSerializer)
    def post(self, request):
        serializer = VerifyResetCodeSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            record = verify_reset_credentials(
                token=serializer.validated_data.get('token'),
                email=serializer.validated_data.get('email'),
                code=serializer.validated_data.get('code'),
            )
            return Response(
                {
                    "valid": True,
                    "username": record.user.username,
                    "email": record.user.email,
                },
                status=status.HTTP_200_OK,
            )
        except PasswordResetError as exc:
            return Response({"valid": False, "error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class ResetPasswordAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'password_reset_confirm'

    @extend_schema(request=ResetPasswordSerializer, responses=MessageResponseSerializer)
    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        try:
            confirm_password_reset(
                new_password=data['new_password'],
                token=data.get('token'),
                email=data.get('email'),
                code=data.get('code'),
            )
            return Response(
                {"message": "Password reset successfully. You can now sign in with your new password."},
                status=status.HTTP_200_OK,
            )
        except PasswordResetError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except DjangoValidationError as exc:
            return Response({"error": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)


class ChangePasswordAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(request=ChangePasswordSerializer, responses=AuthSessionResponseSerializer)
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = request.user
        current_password = serializer.validated_data['current_password']
        new_password = serializer.validated_data['new_password']

        if not user.check_password(current_password):
            return Response(
                {"error": "Current password is incorrect."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            validate_password(new_password, user=user)
        except DjangoValidationError as exc:
            return Response({"error": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(new_password)
        user.save(update_fields=['password'])
        update_session_auth_hash(request, user)

        _blacklist_all_refresh_tokens(user)
        return _issue_jwt_response(
            user,
            {"message": "Password updated successfully."},
            status_code=status.HTTP_200_OK,
        )


class VerifyEmailAPIView(APIView):
    """POST-only email verification endpoint with 24-hour expiration check."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'auth_burst'

    @extend_schema(request=None, responses=MessageResponseSerializer)
    def post(self, request, token):
        verification = EmailVerification.objects.select_related('user').filter(
            token=token,
            verified=False,
        ).first()
        if verification is None:
            return Response(
                {"error": "Invalid or expired verification link."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        now = timezone.now()
        expiry = verification.expires_at or (
            verification.created_at + timedelta(hours=EMAIL_VERIFICATION_TTL_HOURS)
        )
        if expiry <= now:
            return Response(
                {"error": "Verification link has expired. Please request a new email."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        verification.verified = True
        verification.save(update_fields=['verified'])
        user = verification.user
        if not user.is_active:
            user.is_active = True
            user.save(update_fields=['is_active'])
        return Response({"message": "Email verified successfully."}, status=status.HTTP_200_OK)


class ResendVerificationAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    throttle_scope = 'password_reset_request'

    @extend_schema(request=None, responses=MessageResponseSerializer)
    def post(self, request):
        user = request.user
        now = timezone.now()
        verification, _ = EmailVerification.objects.get_or_create(user=user)
        if verification.verified:
            return Response({"message": "Email is already verified."})

        cooldown_key = f'edgeforge:resend_verify:{user.id}'
        if not cache.add(cooldown_key, 1, timeout=60):
            return Response(
                {"error": "Please wait 60 seconds before requesting another verification email."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        verification.token = str(uuid.uuid4())
        verification.expires_at = now + timedelta(hours=EMAIL_VERIFICATION_TTL_HOURS)
        verification.save(update_fields=['token', 'expires_at'])

        frontend_base = getattr(settings, 'FRONTEND_URL', 'https://edgeforge-nu.vercel.app').rstrip('/')
        verify_url = f"{frontend_base}/verify-email?token={verification.token}"
        send_welcome_email(
            username=user.username,
            to_email=user.email,
            verify_url=verify_url,
        )
        return Response({"message": f"Verification email sent to {user.email}."})


class UserView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(responses=UserProfileResponseSerializer)
    def get(self, request):
        return Response(_serialize_user_profile(request.user))

    @transaction.atomic
    def _update(self, request):
        user = request.user
        profile, _ = UserProfile.objects.get_or_create(user=user)
        serializer = UserProfileUpdateSerializer(data=request.data, partial=True, context={'user': user})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        if 'email' in data and data['email'] != user.email.lower():
            user.email = data['email']
            user.save(update_fields=['email'])
            EmailVerification.objects.filter(user=user).update(verified=False)

        profile_fields = (
            'display_name',
            'timezone',
            'preferred_currency',
            'default_session',
            'default_risk_pct',
            'bio',
            'alert_webhook_url',
        )
        changed = []
        for field in profile_fields:
            if field in data:
                setattr(profile, field, data[field])
                changed.append(field)
        if changed:
            profile.save(update_fields=changed + ['updated_at'])
            bump_user_analytics_cache(user.id)

        return Response(_serialize_user_profile(user))

    @extend_schema(request=UserProfileUpdateSerializer, responses=UserProfileResponseSerializer)
    def put(self, request):
        return self._update(request)

    @extend_schema(request=UserProfileUpdateSerializer, responses=UserProfileResponseSerializer)
    def patch(self, request):
        return self._update(request)


class UserExportAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @extend_schema(
        parameters=[
            OpenApiParameter(name='export_format', type=OpenApiTypes.STR, required=False),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        user = request.user
        export_format = (request.query_params.get('export_format') or 'json').lower()
        profile_data = _serialize_user_profile(user)
        accounts_data = TradingAccountSerializer(
            TradingAccount.objects.filter(user=user), many=True
        ).data
        strategies_data = StrategySerializer(
            Strategy.objects.filter(user=user), many=True
        ).data

        trades_qs = (
            Trade.objects.filter(user=user)
            .select_related('account')
            .prefetch_related('strategies')
            .order_by('-trade_date', '-created_at')
        )

        if export_format == 'csv':
            class _EchoBuffer:
                def write(self, value):
                    return value

            fieldnames = [
                'id', 'trade_date', 'executed_at', 'closed_at', 'account_name', 'market_pair',
                'buy_sell', 'entry_price', 'exit_price', 'stop_loss', 'take_profit',
                'lot_size', 'pips', 'commission', 'swap_fees', 'profit_loss', 'realized_r',
                'mae_pips', 'mfe_pips', 'hold_duration_minutes', 'trading_session', 'outcome',
                'adherence_score', 'external_ticket', 'reflection',
            ]

            def csv_stream():
                writer = csv.writer(_EchoBuffer())
                yield writer.writerow(fieldnames)
                for trade in trades_qs.iterator(chunk_size=500):
                    row = [
                        trade.id,
                        trade.trade_date,
                        trade.executed_at.isoformat() if trade.executed_at else '',
                        trade.closed_at.isoformat() if trade.closed_at else '',
                        trade.account.name if trade.account_id else '',
                        trade.market_pair,
                        trade.buy_sell,
                        trade.entry_price,
                        trade.exit_price,
                        trade.stop_loss if trade.stop_loss is not None else '',
                        trade.take_profit if trade.take_profit is not None else '',
                        trade.lot_size,
                        trade.pips,
                        trade.commission,
                        trade.swap_fees,
                        trade.profit_loss,
                        trade.realized_r if trade.realized_r is not None else '',
                        trade.mae_pips if trade.mae_pips is not None else '',
                        trade.mfe_pips if trade.mfe_pips is not None else '',
                        trade.hold_duration_minutes if trade.hold_duration_minutes is not None else '',
                        trade.trading_session,
                        trade.outcome,
                        trade.adherence_score if trade.adherence_score is not None else '',
                        trade.external_ticket or '',
                        trade.reflection or '',
                    ]
                    yield writer.writerow([_sanitize_csv_cell(c) for c in row])

            response = StreamingHttpResponse(csv_stream(), content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = 'attachment; filename="edgeforge_export.csv"'
            return response

        if export_format == 'ndjson':
            def ndjson_stream():
                yield json.dumps({"type": "profile", "data": profile_data}, cls=DjangoJSONEncoder) + "\n"
                for acct in accounts_data:
                    yield json.dumps({"type": "account", "data": acct}, cls=DjangoJSONEncoder) + "\n"
                for strat in strategies_data:
                    yield json.dumps({"type": "strategy", "data": strat}, cls=DjangoJSONEncoder) + "\n"
                for trade in trades_qs.iterator(chunk_size=500):
                    yield json.dumps({"type": "trade", "data": TradeSerializer(trade).data}, cls=DjangoJSONEncoder) + "\n"

            response = StreamingHttpResponse(ndjson_stream(), content_type='application/x-ndjson')
            response['Content-Disposition'] = 'attachment; filename="edgeforge_export.ndjson"'
            return response

        def json_stream():
            yield '{"profile":' + json.dumps(profile_data, cls=DjangoJSONEncoder)
            yield ',"accounts":' + json.dumps(accounts_data, cls=DjangoJSONEncoder)
            yield ',"strategies":' + json.dumps(strategies_data, cls=DjangoJSONEncoder)
            yield ',"trades":['
            first = True
            for trade in trades_qs.iterator(chunk_size=500):
                if not first:
                    yield ','
                first = False
                yield json.dumps(TradeSerializer(trade).data, cls=DjangoJSONEncoder)
            yield ']}'

        response = StreamingHttpResponse(json_stream(), content_type='application/json')
        response['Content-Disposition'] = 'attachment; filename="edgeforge_export.json"'
        return response
