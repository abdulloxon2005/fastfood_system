import os
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from core.views import home, login_view

urlpatterns = [
    path('', home, name='home'),
    path('login/', login_view, name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('admin/', admin.site.urls),
    path('seller/', include('seller.urls')),
    path('panel/', include('panel_admin.urls')),
]

from django.conf import settings
from django.conf.urls.static import static

if settings.DEBUG or os.environ.get('SERVE_MEDIA') == '1':
    # Lokal rejimda yoki nginx bo'lmasa (SERVE_MEDIA=1): yuklangan rasmlarni Django o'zi beradi
    from django.urls import re_path
    from django.views.static import serve
    urlpatterns += [re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT})]
