from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Case, Count, Q, Sum, When
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import permissions, status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from ..models import EmailVerification, Strategy, Trade, TradingAccount, UserProfile
from ..services.email import send_welcome_email
from ..services.password_reset import (
    PasswordResetError,
    confirm_password_reset,
    request_password_reset,
    verify_reset_credentials,
)
from .serializers import (
    ChangePasswordSerializer,
    DeleteAccountSerializer,
    ForgotPasswordSerializer,
    ResetPasswordSerializer,
    StrategySerializer,
    TradeSerializer,
    TradingAccountSerializer,
    UserProfileUpdateSerializer,
    UserRegisterSerializer,
    VerifyResetCodeSerializer,
)


class CsrfExemptSessionAuthentication(SessionAuthentication):
    def enforce_csrf(self, request):
        return


API_AUTH_CLASSES = [TokenAuthentication, JWTAuthentication, CsrfExemptSessionAuthentication]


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
        "updated_at": profile.updated_at,
        "stats": {
            "total_trades": total_trades,
            "total_accounts": TradingAccount.objects.filter(user=user).count(),
            "total_strategies": Strategy.objects.filter(user=user).count(),
            "lifetime_pnl": round(trade_stats['lifetime_pnl'] or 0.0, 2),
            "win_rate": win_rate,
        },
    }


@method_decorator(csrf_exempt, name='dispatch')
class RegisterAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'auth_burst'

    def post(self, request):
        try:
            serializer = UserRegisterSerializer(data=request.data)
            if serializer.is_valid():
                user = serializer.save()
                user.is_active = True
                user.save(update_fields=['is_active'])
                UserProfile.objects.get_or_create(user=user)

                token, _ = Token.objects.get_or_create(user=user)

                try:
                    verification, _ = EmailVerification.objects.get_or_create(user=user)
                    verify_url = f"{request.scheme}://{request.get_host()}/api/auth/verify-email/{verification.token}/"
                    send_welcome_email(
                        username=user.username,
                        to_email=user.email,
                        verify_url=verify_url,
                    )
                except Exception as e:
                    print(f"Non-blocking registration email note: {e}")

                return Response(
                    {
                        "message": "User registered successfully.",
                        "token": token.key,
                        "username": user.username,
                    },
                    status=status.HTTP_201_CREATED,
                )

            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response(
                {"error": f"Registration error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


@method_decorator(csrf_exempt, name='dispatch')
class LoginAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'auth_burst'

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

        if user_check and not user_check.is_active and user_check.check_password(password):
            user_check.is_active = True
            user_check.save(update_fields=['is_active'])

        auth_username = user_check.username if user_check else identifier
        user = authenticate(username=auth_username, password=password)
        if user:
            login(request, user)
            token, _ = Token.objects.get_or_create(user=user)
            return Response({
                "message": "Logged in successfully",
                "token": token.key,
                "username": user.username,
            })

        return Response({"error": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)


@method_decorator(csrf_exempt, name='dispatch')
class LogoutAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = API_AUTH_CLASSES

    def post(self, request):
        if request.user and request.user.is_authenticated:
            Token.objects.filter(user=request.user).delete()
        logout(request)
        return Response({"message": "Logged out successfully"})


@method_decorator(csrf_exempt, name='dispatch')
class ForgotPasswordAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'password_reset_request'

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


@method_decorator(csrf_exempt, name='dispatch')
class VerifyResetCodeAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'password_reset_confirm'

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


@method_decorator(csrf_exempt, name='dispatch')
class ResetPasswordAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'password_reset_confirm'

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

        Token.objects.filter(user=user).delete()
        new_token = Token.objects.create(user=user)
        return Response(
            {
                "message": "Password updated successfully.",
                "token": new_token.key,
                "username": user.username,
            },
            status=status.HTTP_200_OK,
        )


class VerifyEmailAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def _verify(self, token):
        try:
            verification = EmailVerification.objects.get(token=token, verified=False)
        except EmailVerification.DoesNotExist:
            return Response({"error": "Invalid or expired verification link."}, status=status.HTTP_400_BAD_REQUEST)

        verification.verified = True
        verification.save()
        user = verification.user
        user.is_active = True
        user.save()
        return Response({"message": "Email verified successfully."})

    def post(self, request, token):
        return self._verify(token)

    def get(self, request, token):
        return self._verify(token)


class ResendVerificationAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    throttle_scope = 'password_reset_request'

    def post(self, request):
        user = request.user
        verification, _ = EmailVerification.objects.get_or_create(user=user)
        if verification.verified:
            return Response({"message": "Email is already verified."})

        verify_url = f"{request.scheme}://{request.get_host()}/api/auth/verify-email/{verification.token}/"
        send_welcome_email(
            username=user.username,
            to_email=user.email,
            verify_url=verify_url,
        )
        return Response({"message": f"Verification email sent to {user.email}."})


class UserView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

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
        )
        changed = []
        for field in profile_fields:
            if field in data:
                setattr(profile, field, data[field])
                changed.append(field)
        if changed:
            profile.save(update_fields=changed + ['updated_at'])

        return Response(_serialize_user_profile(user))

    def put(self, request):
        return self._update(request)

    def patch(self, request):
        return self._update(request)


class UserExportAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    def get(self, request):
        user = request.user
        profile_data = _serialize_user_profile(user)
        accounts_data = TradingAccountSerializer(
            TradingAccount.objects.filter(user=user), many=True
        ).data
        strategies_data = StrategySerializer(
            Strategy.objects.filter(user=user), many=True
        ).data
        trades_data = TradeSerializer(
            Trade.objects.filter(user=user).select_related('account').prefetch_related('strategies').order_by('-trade_date', '-created_at'),
            many=True,
        ).data

        return Response({
            "profile": profile_data,
            "accounts": accounts_data,
            "strategies": strategies_data,
            "trades": trades_data,
        })


class DeleteAccountAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    @transaction.atomic
    def post(self, request):
        serializer = DeleteAccountSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = request.user
        if not user.check_password(serializer.validated_data['password']):
            return Response(
                {"error": "Password confirmation is incorrect."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        Token.objects.filter(user=user).delete()
        logout(request)
        user.delete()
        return Response({"message": "Account permanently deleted."}, status=status.HTTP_200_OK)
