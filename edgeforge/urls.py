from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import include, path


def home_view(request):
    return JsonResponse({
        "project": "EdgeForge Sovereign Performance Engine",
        "status": "Online",
        "admin_panel": "/admin/",
        "api_documentation": "/api/",
        "health_check": "/api/health/",
        "frontend": "https://edgeforge-nu.vercel.app",
    })


def health_view(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        db_ok = True
    except Exception:
        db_ok = False

    payload = {"status": "healthy" if db_ok else "degraded", "database": db_ok}
    if db_ok:
        try:
            from edgeforge.boot_migrations import get_schema_health

            payload.update(get_schema_health())
        except Exception:
            payload["schema_ok"] = False

    status_code = 200 if db_ok else 503
    return JsonResponse(payload, status=status_code)


urlpatterns = [
    path('', home_view, name='home'),
    path('api/health/', health_view, name='health-check'),
    path('admin/', admin.site.urls),
    path('api/v1/', include(('trades.urls', 'trades'), namespace='v1')),
    path('api/', include('trades.urls')),
]
