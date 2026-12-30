from django.urls import include, path

from . import views

urlpatterns = [
    path('registerUser/', views.register_user, name='registerUser'),
    path('registerVendor/', views.register_vendor, name='registerVendor'),
    path('activate/<uidb64>/<token>/', views.activate, name='activate'),

    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('forgot_password/', views.forgot_password, name='forgot_password'),
    path('reset_password_validate/<uidb64>/<token>/', views.reset_password_validate, name='reset_password_validate'),
    path('reset_password/', views.reset_password, name='reset_password'),

    path('myAccount/', views.my_account, name='myAccount'),
    path('customerDashboard/', views.customer_dashboard, name='customerDashboard'),
    path('vendorDashboard/', views.vendor_dashboard, name='vendorDashboard'),

    path('vendor/', include('vendor.urls')),
    path('customer/', include('customers.urls')),
]
