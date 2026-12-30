from decimal import Decimal

from django.contrib import auth, messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import urlsafe_base64_decode
from django.utils.text import slugify

from orders.models import Order
from vendor.forms import VendorForm
from vendor.models import Vendor
from .forms import UserRegistrationForm
from .models import User, UserProfile
from .utils import detect_user_dashboard, send_account_email


def check_role_vendor(user):
    if user.is_authenticated and user.role == User.VENDOR:
        return True
    raise PermissionDenied


def check_role_customer(user):
    if user.is_authenticated and user.role == User.CUSTOMER:
        return True
    raise PermissionDenied


def register_user(request):
    if request.user.is_authenticated:
        messages.info(request, 'You are already logged in.')
        return redirect('myAccount')

    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = User.objects.create_user(
                    first_name=form.cleaned_data['first_name'],
                    last_name=form.cleaned_data['last_name'],
                    username=form.cleaned_data['username'],
                    email=form.cleaned_data['email'],
                    password=form.cleaned_data['password'],
                )
                user.phone_number = form.cleaned_data.get('phone_number', '')
                user.role = User.CUSTOMER
                user.is_active = False  # Activated via email verification link
                user.save()

                profile, _ = UserProfile.objects.get_or_create(user=user)
                profile.address = form.cleaned_data.get('address', '')
                profile.save()

            send_account_email(
                request,
                user,
                subject='Activate your Khana Sansar account',
                template_name='accounts/emails/account_verification_email.html',
            )
            messages.success(
                request,
                'Account created! Please check your email (or terminal console in dev) to activate your account.',
            )
            return redirect('login')
    else:
        form = UserRegistrationForm()

    return render(request, 'accounts/register_user.html', {'form': form})


def register_vendor(request):
    if request.user.is_authenticated:
        messages.info(request, 'You are already logged in.')
        return redirect('myAccount')

    if request.method == 'POST':
        user_form = UserRegistrationForm(request.POST)
        vendor_form = VendorForm(request.POST, request.FILES)
        if user_form.is_valid() and vendor_form.is_valid():
            with transaction.atomic():
                user = User.objects.create_user(
                    first_name=user_form.cleaned_data['first_name'],
                    last_name=user_form.cleaned_data['last_name'],
                    username=user_form.cleaned_data['username'],
                    email=user_form.cleaned_data['email'],
                    password=user_form.cleaned_data['password'],
                )
                user.phone_number = user_form.cleaned_data.get('phone_number', '')
                user.role = User.VENDOR
                user.is_active = False
                user.save()

                profile, _ = UserProfile.objects.get_or_create(user=user)
                profile.address = user_form.cleaned_data.get('address', '')
                profile.save()

                vendor = vendor_form.save(commit=False)
                vendor.user = user
                vendor.user_profile = profile
                vendor.vendor_slug = f"{slugify(vendor.vendor_name)}-{user.id}"
                vendor.save()

            send_account_email(
                request,
                user,
                subject='Activate your Khana Sansar vendor account',
                template_name='accounts/emails/account_verification_email.html',
            )
            messages.success(
                request,
                'Restaurant registered! Activate your email (console in dev), then wait for admin approval.',
            )
            return redirect('login')
    else:
        user_form = UserRegistrationForm()
        vendor_form = VendorForm()

    return render(
        request,
        'accounts/register_vendor.html',
        {'form': user_form, 'vendor_form': vendor_form},
    )


def activate(request, uidb64, token):
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is not None and default_token_generator.check_token(user, token):
        user.is_active = True
        user.save(update_fields=['is_active'])
        messages.success(request, 'Your account has been activated. You can now log in.')
        return redirect('login')

    messages.error(request, 'Invalid or expired activation link.')
    return redirect('login')


def login_view(request):
    if request.user.is_authenticated:
        return redirect('myAccount')

    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        user = auth.authenticate(request, email=email, password=password)
        if user is not None:
            auth.login(request, user)
            messages.success(request, f'Welcome back, {user.first_name}!')
            next_url = request.POST.get('next') or request.GET.get('next')
            return redirect(next_url if next_url else 'myAccount')

        # Helpful feedback when user exists but is not yet activated
        existing = User.objects.filter(email__iexact=email).first()
        if existing and not existing.is_active:
            messages.warning(request, 'Please activate your account using the link sent to your email.')
        else:
            messages.error(request, 'Invalid email or password.')
        return redirect('login')

    return render(request, 'accounts/login.html')


def logout_view(request):
    auth.logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('login')


def forgot_password(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        user = User.objects.filter(email__iexact=email).first()
        if user:
            send_account_email(
                request,
                user,
                subject='Reset your Khana Sansar password',
                template_name='accounts/emails/reset_password_email.html',
            )
        # Always show generic message to avoid user enumeration
        messages.success(
            request,
            'If an account exists for that email, a password reset link has been sent (check console in dev).',
        )
        return redirect('login')

    return render(request, 'accounts/forgot_password.html')


def reset_password_validate(request, uidb64, token):
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is not None and default_token_generator.check_token(user, token):
        request.session['reset_uid'] = user.pk
        messages.info(request, 'Please enter your new password.')
        return redirect('reset_password')

    messages.error(request, 'This password reset link is invalid or has expired.')
    return redirect('forgot_password')


def reset_password(request):
    uid = request.session.get('reset_uid')
    if not uid:
        messages.warning(request, 'Please request a password reset link first.')
        return redirect('forgot_password')

    if request.method == 'POST':
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')
        if len(password) < 8:
            messages.error(request, 'Password must be at least 8 characters long.')
            return redirect('reset_password')
        if password != confirm_password:
            messages.error(request, 'Passwords do not match.')
            return redirect('reset_password')

        user = get_object_or_404(User, pk=uid)
        user.set_password(password)
        user.is_active = True
        user.save(update_fields=['password', 'is_active'])
        request.session.pop('reset_uid', None)
        messages.success(request, 'Password reset successfully. Please log in.')
        return redirect('login')

    return render(request, 'accounts/reset_password.html')


@login_required(login_url='login')
def my_account(request):
    return redirect(detect_user_dashboard(request.user))


@login_required(login_url='login')
@user_passes_test(check_role_customer)
def customer_dashboard(request):
    orders = Order.objects.filter(user=request.user, is_ordered=True).order_by('-created_at')
    context = {
        'orders_count': orders.count(),
        'recent_orders': orders[:5],
    }
    return render(request, 'accounts/customer_dashboard.html', context)


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def vendor_dashboard(request):
    vendor = get_object_or_404(Vendor, user=request.user)
    orders = (
        Order.objects.filter(vendors=vendor, is_ordered=True)
        .order_by('-created_at')
        .distinct()
    )

    now = timezone.localtime()
    current_month_orders = orders.filter(
        created_at__year=now.year,
        created_at__month=now.month,
    )

    total_revenue = sum((o.get_total_by_vendor(vendor)['grand_total'] for o in orders), Decimal('0.00'))
    current_month_revenue = sum(
        (o.get_total_by_vendor(vendor)['grand_total'] for o in current_month_orders),
        Decimal('0.00'),
    )

    recent_orders = []
    for order in orders[:10]:
        recent_orders.append({
            'order': order,
            'vendor_total': order.get_total_by_vendor(vendor)['grand_total'],
        })

    context = {
        'vendor': vendor,
        'orders_count': orders.count(),
        'recent_orders': recent_orders,
        'total_revenue': total_revenue,
        'current_month_revenue': current_month_revenue,
    }
    return render(request, 'accounts/vendor_dashboard.html', context)
