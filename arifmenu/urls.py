from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [path(settings.ADMIN_URL, admin.site.urls), path("", include("core.urls"))]
if not settings.USE_CLOUDINARY:  # serve uploads from disk when no cloud storage is configured
    urlpatterns += [re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT})]
