from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import permissions, status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from ..models import EmailVerification
from .serializers import UserRegisterSerializer


class CsrfExemptSessionAuthentication(SessionAuthentication):
    def enforce_csrf(self, request):
        return


API_AUTH_CLASSES = [TokenAuthentication, JWTAuthentication, CsrfExemptSessionAuthentication]


@method_decorator(csrf_exempt, name='dispatch')
class RegisterAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        try:
            serializer = UserRegisterSerializer(data=request.data)
            if serializer.is_valid():
                user = serializer.save()
                user.is_active = True
                user.save()

                token, _ = Token.objects.get_or_create(user=user)

                if getattr(settings, 'EMAIL_HOST_USER', None):
                    try:
                        verification, _ = EmailVerification.objects.get_or_create(user=user)
                        verify_url = f"{request.scheme}://{request.get_host()}/api/auth/verify-email/{verification.token}/"
                        send_mail(
                            'Welcome to Edgeforge',
                            f'Welcome to Edgeforge! Your account is active. Link: {verify_url}',
                            settings.DEFAULT_FROM_EMAIL,
                            [user.email],
                            fail_silently=True,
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

    def post(self, request):
        username = request.data.get('username')
        password = request.data.get('password')

        user_check = User.objects.filter(username=username).first()
        if user_check and not user_check.is_active and user_check.check_password(password):
            user_check.is_active = True
            user_check.save()

        user = authenticate(username=username, password=password)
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


class UserView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES

    def get(self, request):
        user = request.user
        return Response({
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "date_joined": user.date_joined,
        })

    def put(self, request):
        user = request.user
        user.email = request.data.get('email', user.email)
        user.save()
        return Response({"message": "Profile updated successfully"})
