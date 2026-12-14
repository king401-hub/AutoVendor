from django.contrib import admin
from django.urls import path, re_path, include
from django.conf import settings
from django.views.static import serve

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('base.urls')),   # include your app routes
    path("payments/", include("payments.urls")),
    path("deals/", include("dealfinder.urls")),
     
]

# Uploaded pictures. Deliberately limited to image files in the upload folders, so that code,
# the database and the secret key can never be downloaded.
urlpatterns += [
    re_path(
        r'^(?P<path>(?:cars|profile_pics)/[^\\]+\.(?i:jpe?g|png|gif|webp|bmp|avif))$',
        serve,
        {'document_root': settings.MEDIA_ROOT},
    ),
]
