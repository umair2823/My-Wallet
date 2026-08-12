"""
URL configuration for config project.

Client -> API (thin views) -> Service layer -> Repository layer -> Database
"""
from django.contrib import admin
from django.urls import include, path

from .views import dashboard, login_page, register_page

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/', include('accounts.urls')),
    path('api/wallet/', include('wallets.urls')),
    path('api/admin/', include('admin_panel.urls')),
    path('', dashboard, name='dashboard'),
    path('login/', login_page, name='login'),
    path('register/', register_page, name='register'),
]
