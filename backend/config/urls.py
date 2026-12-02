from django.conf import settings
from django.contrib import admin
from django.http import FileResponse, Http404, JsonResponse
from django.urls import include, path, re_path
from django.views.static import serve


def health_check(request):
    """Lightweight health check endpoint for Render."""
    return JsonResponse({"status": "ok"})


def spa_index(request, *args, **kwargs):
    """Serve the built React app's index.html for client-side routes."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        raise Http404("Frontend not built. Run `npm run build` in frontend/.")
    return FileResponse(open(index, "rb"), content_type="text/html")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="health_check"),
    path("api/auth/", include("accounts.urls_auth")),
    path("api/", include("accounts.urls")),
    path("api/", include("academics.urls")),
    path("api/attendance/", include("attendance.urls")),
    path("api/notifications/", include("notifications.urls")),
    path("api/ai/", include("ai.urls")),
    # Uploaded files. There is no separate web server on Render, so Django serves them.
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    # Everything else that isn't an API/admin/static path goes to the React app.
    re_path(r"^(?!api/|admin/|media/|static/).*$", spa_index),
]
