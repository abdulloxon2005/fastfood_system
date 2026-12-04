from django.urls import path
from . import views

app_name = 'seller'

urlpatterns = [
    path('', views.index, name='index'),
    path('order/', views.order_create, name='order_create'),
    path('orders/', views.orders, name='orders'),
    path('orders/<int:pk>/cancel/', views.cancel_order, name='cancel_order'),
    path('orders/<int:pk>/pay/', views.mark_paid, name='mark_paid'),
    path('orders/<int:pk>/receipt/', views.receipt, name='receipt'),
]