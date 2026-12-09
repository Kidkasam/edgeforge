from rest_framework import permissions, viewsets

from ..models import TradingAccount
from .auth import API_AUTH_CLASSES
from .serializers import TradingAccountSerializer


class TradingAccountViewSet(viewsets.ModelViewSet):
    """CRUD API for user trading accounts and per-account prop-firm risk rules."""

    queryset = TradingAccount.objects.all()
    serializer_class = TradingAccountSerializer
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = API_AUTH_CLASSES
    pagination_class = None

    def get_queryset(self):
        return TradingAccount.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
