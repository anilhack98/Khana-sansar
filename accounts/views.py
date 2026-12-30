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
    """Allow access only if the logged-in user is a vendor (restaurant owner)."""
    if user.is_authenticated and user.role == User.VENDOR:
        return True
    # Show the 403 "no permission" page if the user is not a vendor
    raise PermissionDenied


def check_role_customer(user):
    """Allow access only if the logged-in user is a customer."""
    if user.is_authenticated and user.role == User.CUSTOMER:
        return True
    # Show the 403 "no permission" page if the user is not a customer
    raise PermissionDenied


def register_user(request):
    """Create a new customer account and send an email link to activate it."""
    # If already logged in, send the user to their account page
    if request.user.is_authenticated:
        messages.info(request, 'You are already logged in.')
        return redirect('myAccount')

    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            # Save user and profile together so if one fails, nothing is saved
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
                user.is_active = False  # Turned on after clicking the email link
                user.save()

                # Save the address typed during signup on the user's profile
                profile, _ = UserProfile.objects.get_or_create(user=user)
                profile.address = form.cleaned_data.get('address', '')
                profile.save()

            # Send activation link (shows in terminal console during local dev)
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
        # Show an empty signup form when opening the page
        form = UserRegistrationForm()

    return render(request, 'accounts/register_user.html', {'form': form})


def register_vendor(request):
    """Create a new restaurant owner account and restaurant record."""
    # If already logged in, send the user to their account page
    if request.user.is_authenticated:
        messages.info(request, 'You are already logged in.')
        return redirect('myAccount')

    if request.method == 'POST':
        user_form = UserRegistrationForm(request.POST)
        vendor_form = VendorForm(request.POST, request.FILES)
        if user_form.is_valid() and vendor_form.is_valid():
            # Save user, profile, and restaurant together so everything stays in sync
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
                user.is_active = False  # Turned on after clicking the email link
                user.save()

                # Save the restaurant address on the user's profile
                profile, _ = UserProfile.objects.get_or_create(user=user)
                profile.address = user_form.cleaned_data.get('address', '')
                profile.save()

                # Link the new restaurant to the user and create a unique URL slug
                vendor = vendor_form.save(commit=False)
                vendor.user = user
                vendor.user_profile = profile
                vendor.vendor_slug = f"{slugify(vendor.vendor_name)}-{user.id}"
                vendor.save()

            # Send activation link (shows in terminal console during local dev)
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
        # Show empty forms when opening the page
        user_form = UserRegistrationForm()
        vendor_form = VendorForm()

    return render(
        request,
        'accounts/register_vendor.html',
        {'form': user_form, 'vendor_form': vendor_form},
    )


def activate(request, uidb64, token):
    """Turn on a user's account when they click the link from their email."""
    try:
        # Read the user ID from the link and look up the user
        uid = urlsafe_base64_decode(uidb64).decode()
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    # Check if the user exists and the link token is valid
    if user is not None and default_token_generator.check_token(user, token):
        user.is_active = True
        user.save(update_fields=['is_active'])
        messages.success(request, 'Your account has been activated. You can now log in.')
        return redirect('login')

    messages.error(request, 'Invalid or expired activation link.')
    return redirect('login')


def login_view(request):
    """Log a user in using their email and password."""
    # If already logged in, skip the login page
    if request.user.is_authenticated:
        return redirect('myAccount')

    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        # Check if the email and password match a real active user
        user = auth.authenticate(request, email=email, password=password)
        if user is not None:
            auth.login(request, user)
            messages.success(request, f'Welcome back, {user.first_name}!')
            # Send user back to the page they tried to open, or their dashboard
            next_url = request.POST.get('next') or request.GET.get('next')
            return redirect(next_url if next_url else 'myAccount')

        # Show a clearer message if the account exists but is not activated yet
        existing = User.objects.filter(email__iexact=email).first()
        if existing and not existing.is_active:
            messages.warning(request, 'Please activate your account using the link sent to your email.')
        else:
            messages.error(request, 'Invalid email or password.')
        return redirect('login')

    return render(request, 'accounts/login.html')


def logout_view(request):
    """Log the current user out and send them back to the login page."""
    auth.logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('login')


def forgot_password(request):
    """Send a password reset link if the email belongs to an account."""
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
        # Always show the same message so others cannot guess which emails exist
        messages.success(
            request,
            'If an account exists for that email, a password reset link has been sent (check console in dev).',
        )
        return redirect('login')

    return render(request, 'accounts/forgot_password.html')


def reset_password_validate(request, uidb64, token):
    """Check the reset link and save the user ID in session for the next step."""
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is not None and default_token_generator.check_token(user, token):
        # Remember which user is resetting their password
        request.session['reset_uid'] = user.pk
        messages.info(request, 'Please enter your new password.')
        return redirect('reset_password')

    messages.error(request, 'This password reset link is invalid or has expired.')
    return redirect('forgot_password')


def reset_password(request):
    """Save the user's new password after their reset link is checked."""
    uid = request.session.get('reset_uid')
    # Do not allow resetting without clicking a valid email link first
    if not uid:
        messages.warning(request, 'Please request a password reset link first.')
        return redirect('forgot_password')

    if request.method == 'POST':
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')
        # Check password length and make sure both inputs match
        if len(password) < 8:
            messages.error(request, 'Password must be at least 8 characters long.')
            return redirect('reset_password')
        if password != confirm_password:
            messages.error(request, 'Passwords do not match.')
            return redirect('reset_password')

        # Save the new password and remove the temporary session value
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
    """Send the logged-in user to the right dashboard for their role."""
    return redirect(detect_user_dashboard(request.user))


@login_required(login_url='login')
@user_passes_test(check_role_customer)
def customer_dashboard(request):
    """Show the customer's dashboard with total orders and the newest 5 orders."""
    orders = Order.objects.filter(user=request.user, is_ordered=True).order_by('-created_at')
    context = {
        'orders_count': orders.count(),
        'recent_orders': orders[:5],
    }
    return render(request, 'accounts/customer_dashboard.html', context)


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def vendor_dashboard(request):
    """Show the restaurant dashboard with order count, revenue, and recent orders."""
    vendor = get_object_or_404(Vendor, user=request.user)
    # Get all paid/confirmed orders that include food from this restaurant
    orders = (
        Order.objects.filter(vendors=vendor, is_ordered=True)
        .order_by('-created_at')
        .distinct()
    )

    # Filter orders placed in the current year and current month
    now = timezone.localtime()
    current_month_orders = orders.filter(
        created_at__year=now.year,
        created_at__month=now.month,
    )

    # Add up this restaurant's share of money across all orders and this month
    total_revenue = sum((o.get_total_by_vendor(vendor)['grand_total'] for o in orders), Decimal('0.00'))
    current_month_revenue = sum(
        (o.get_total_by_vendor(vendor)['grand_total'] for o in current_month_orders),
        Decimal('0.00'),
    )

    # Build a list of the newest 10 orders along with this restaurant's own total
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
