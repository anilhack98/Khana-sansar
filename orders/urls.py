from django.urls import path

from . import views

urlpatterns = [
    path('place_order/', views.place_order, name='place_order'),
    path('payments/', views.payments, name='payments'),
    path('confirm_cod/<str:order_number>/', views.confirm_cod, name='confirm_cod'),
    path('order_complete/', views.order_complete, name='order_complete'),
]
