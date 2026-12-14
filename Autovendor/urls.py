from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('base.urls')),   # include your app routes
    path("payments/", include("payments.urls")),
    path("deals/", include("dealfinder.urls")),
     
]

# ✅ extend, don’t overwrite
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
 