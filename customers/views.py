from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import get_object_or_404, redirect, render

from accounts.forms import UserInfoForm, UserProfileForm
from accounts.models import UserProfile
from accounts.views import check_role_customer
from orders.models import Order


@login_required(login_url='login')
@user_passes_test(check_role_customer)
def cprofile(request):
    profile = get_object_or_404(UserProfile, user=request.user)
    if request.method == 'POST':
        profile_form = UserProfileForm(request.POST, request.FILES, instance=profile)
        user_form = UserInfoForm(request.POST, instance=request.user)
        if profile_form.is_valid() and user_form.is_valid():
            profile_form.save()
            user_form.save()
            messages.success(request, 'Profile updated successfully.')
            return redirect('cprofile')
    else:
        profile_form = UserProfileForm(instance=profile)
        user_form = UserInfoForm(instance=request.user)

    return render(
        request,
        'customers/cprofile.html',
        {'profile_form': profile_form, 'user_form': user_form, 'profile': profile},
    )


@login_required(login_url='login')
@user_passes_test(check_role_customer)
def my_orders(request):
    orders = Order.objects.filter(user=request.user, is_ordered=True).order_by('-created_at')
    return render(request, 'customers/my_orders.html', {'orders': orders})


@login_required(login_url='login')
@user_passes_test(check_role_customer)
def order_detail(request, order_number):
    order = get_object_or_404(Order, user=request.user, order_number=order_number, is_ordered=True)
    ordered_food = order.items.select_related('fooditem', 'fooditem__vendor').all()
    subtotal = sum((item.amount for item in ordered_food), Decimal('0.00'))

    return render(
        request,
        'customers/order_detail.html',
        {
            'order': order,
            'ordered_food': ordered_food,
            'subtotal': subtotal,
            'tax_data': order.tax_data or {},
        },
    )
