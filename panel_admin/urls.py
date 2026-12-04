from django.urls import path
from . import views

app_name = 'panel_admin'

urlpatterns = [
    path('', views.index, name='index'),
    path('stats/', views.stats, name='stats'),
    path('orders/', views.orders, name='orders'),
    path('settings/', views.settings_view, name='settings'),
    path('finance/', views.finance_report, name='finance'),
    path('sellers/', views.sellers_report, name='sellers'),
    path('user/<int:pk>/freeze/', views.freeze_user, name='freeze_user'),
    path('<str:kind>/', views.items, name='list'),
    path('<str:kind>/add/', views.edit, name='add'),
    path('<str:kind>/<int:pk>/edit/', views.edit, name='edit'),
    path('<str:kind>/<int:pk>/delete/', views.delete, name='delete'),
]