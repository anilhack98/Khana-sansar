import csv
from datetime import date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import IntegrityError
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from accounts.forms import UserProfileForm
from accounts.models import UserProfile
from accounts.views import check_role_vendor
from menu.forms import CategoryForm, FoodItemForm
from menu.models import Category, FoodItem
from orders.models import Order, OrderedFood
from .forms import OpeningHourForm, VendorForm
from .models import DAYS, OpeningHour, Vendor


def get_vendor(request):
    """Get the restaurant owned by the logged-in vendor."""
    return get_object_or_404(Vendor, user=request.user)


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def vendor_profile(request):
    """Let the vendor view and update their restaurant and profile details."""
    profile = get_object_or_404(UserProfile, user=request.user)
    vendor = get_vendor(request)

    if request.method == 'POST':
        # Bind both forms with text data and uploaded images
        profile_form = UserProfileForm(request.POST, request.FILES, instance=profile)
        vendor_form = VendorForm(request.POST, request.FILES, instance=vendor)
        if profile_form.is_valid() and vendor_form.is_valid():
            profile_form.save()
            vendor_form.save()
            messages.success(request, 'Restaurant profile updated successfully.')
            return redirect('vendorprofile')
    else:
        # Show the forms pre-filled with the saved data
        profile_form = UserProfileForm(instance=profile)
        vendor_form = VendorForm(instance=vendor)

    return render(
        request,
        'vendor/vendor_profile.html',
        {
            'profile_form': profile_form,
            'vendor_form': vendor_form,
            'profile': profile,
            'vendor': vendor,
        },
    )


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def menu_builder(request):
    """Show all menu categories belonging to this restaurant."""
    vendor = get_vendor(request)
    categories = Category.objects.filter(vendor=vendor).order_by('created_at')
    return render(request, 'vendor/menu_builder.html', {'categories': categories})


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def fooditems_by_category(request, pk):
    """Show all food items inside one of this restaurant's categories."""
    vendor = get_vendor(request)
    # Check vendor=vendor so a vendor cannot view another restaurant's category
    category = get_object_or_404(Category, pk=pk, vendor=vendor)
    fooditems = FoodItem.objects.filter(vendor=vendor, category=category)
    return render(
        request,
        'vendor/fooditems_by_category.html',
        {'category': category, 'fooditems': fooditems},
    )


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def add_category(request):
    """Add a new food category for this restaurant."""
    vendor = get_vendor(request)
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            category = form.save(commit=False)
            category.vendor = vendor
            # Add vendor ID to the slug so two restaurants can share the same category name
            category.slug = f'{slugify(category.category_name)}-{vendor.id}'
            try:
                category.save()
                messages.success(request, 'Category added successfully.')
                return redirect('menu_builder')
            except IntegrityError:
                form.add_error('category_name', 'You already have a category with this name.')
    else:
        form = CategoryForm()
    return render(request, 'vendor/add_category.html', {'form': form})


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def edit_category(request, pk):
    """Edit one of this restaurant's existing categories."""
    vendor = get_vendor(request)
    category = get_object_or_404(Category, pk=pk, vendor=vendor)
    if request.method == 'POST':
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            updated = form.save(commit=False)
            updated.vendor = vendor
            updated.slug = f'{slugify(updated.category_name)}-{vendor.id}'
            try:
                updated.save()
                messages.success(request, 'Category updated successfully.')
                return redirect('menu_builder')
            except IntegrityError:
                form.add_error('category_name', 'You already have a category with this name.')
    else:
        form = CategoryForm(instance=category)
    return render(request, 'vendor/edit_category.html', {'form': form, 'category': category})


# Only allow POST so a category cannot be deleted just by opening a link
@login_required(login_url='login')
@user_passes_test(check_role_vendor)
@require_POST
def delete_category(request, pk):
    """Delete one of this restaurant's categories."""
    vendor = get_vendor(request)
    category = get_object_or_404(Category, pk=pk, vendor=vendor)
    category.delete()
    messages.success(request, 'Category deleted successfully.')
    return redirect('menu_builder')


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def add_food(request):
    """Add a new food item under one of this restaurant's categories."""
    vendor = get_vendor(request)
    if request.method == 'POST':
        form = FoodItemForm(request.POST, request.FILES)
        # Only allow picking categories owned by this restaurant
        form.fields['category'].queryset = Category.objects.filter(vendor=vendor)
        if form.is_valid():
            food = form.save(commit=False)
            food.vendor = vendor
            # Add vendor ID to the slug so two restaurants can sell the same dish name
            food.slug = f'{slugify(food.food_title)}-{vendor.id}'
            try:
                food.save()
                messages.success(request, 'Food item added successfully.')
                return redirect('fooditems_by_category', food.category.id)
            except IntegrityError:
                form.add_error('food_title', 'You already have a food item with this name.')
    else:
        form = FoodItemForm()
        form.fields['category'].queryset = Category.objects.filter(vendor=vendor)
    return render(request, 'vendor/add_food.html', {'form': form})


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def edit_food(request, pk):
    """Edit one of this restaurant's existing food items."""
    vendor = get_vendor(request)
    food = get_object_or_404(FoodItem, pk=pk, vendor=vendor)
    if request.method == 'POST':
        form = FoodItemForm(request.POST, request.FILES, instance=food)
        form.fields['category'].queryset = Category.objects.filter(vendor=vendor)
        if form.is_valid():
            updated = form.save(commit=False)
            updated.vendor = vendor
            updated.slug = f'{slugify(updated.food_title)}-{vendor.id}'
            try:
                updated.save()
                messages.success(request, 'Food item updated successfully.')
                return redirect('fooditems_by_category', updated.category.id)
            except IntegrityError:
                form.add_error('food_title', 'You already have a food item with this name.')
    else:
        form = FoodItemForm(instance=food)
        form.fields['category'].queryset = Category.objects.filter(vendor=vendor)
    return render(request, 'vendor/edit_food.html', {'form': form, 'food': food})


# Only allow POST so food cannot be deleted just by opening a link
@login_required(login_url='login')
@user_passes_test(check_role_vendor)
@require_POST
def delete_food(request, pk):
    """Delete one of this restaurant's food items."""
    vendor = get_vendor(request)
    food = get_object_or_404(FoodItem, pk=pk, vendor=vendor)
    category_id = food.category_id
    food.delete()
    messages.success(request, 'Food item deleted successfully.')
    return redirect('fooditems_by_category', category_id)


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def opening_hours(request):
    """Show the restaurant's opening hours page and the form to add a slot."""
    vendor = get_vendor(request)
    hours = OpeningHour.objects.filter(vendor=vendor)
    form = OpeningHourForm()
    return render(request, 'vendor/opening_hours.html', {'form': form, 'opening_hours': hours})


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
@require_POST
def add_opening_hours(request):
    """Save a new opening hour slot sent from the page without reloading."""
    vendor = get_vendor(request)
    day = request.POST.get('day', '').strip()
    from_hour = request.POST.get('from_hour', '').strip()
    to_hour = request.POST.get('to_hour', '').strip()
    is_closed = request.POST.get('is_closed', '').lower() in ('true', '1', 'on', 'yes')

    # Check required fields before saving
    if not day:
        return JsonResponse({'status': 'failed', 'message': 'Please select a day.'}, status=400)
    if not is_closed and (not from_hour or not to_hour):
        return JsonResponse({'status': 'failed', 'message': 'Please provide opening and closing times.'}, status=400)

    # Clear times if the restaurant is marked closed for that day
    if is_closed:
        from_hour = ''
        to_hour = ''

    try:
        hour = OpeningHour.objects.create(
            vendor=vendor,
            day=int(day),
            from_hour=from_hour,
            to_hour=to_hour,
            is_closed=is_closed,
        )
    except IntegrityError:
        return JsonResponse({'status': 'failed', 'message': 'That opening hour slot already exists.'}, status=400)
    except ValueError:
        return JsonResponse({'status': 'failed', 'message': 'Invalid day value.'}, status=400)

    # Send the saved day name and times back to show immediately in the table
    day_display = dict(DAYS).get(hour.day, str(hour.day))
    return JsonResponse({
        'status': 'success',
        'id': hour.id,
        'day': day_display,
        'from_hour': hour.from_hour,
        'to_hour': hour.to_hour,
        'is_closed': hour.is_closed,
    })


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
@require_POST
def remove_opening_hours(request, pk):
    """Remove an opening hour slot belonging to this restaurant."""
    vendor = get_vendor(request)
    hour = get_object_or_404(OpeningHour, id=pk, vendor=vendor)
    hour.delete()
    return JsonResponse({'status': 'success', 'id': pk})


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def my_orders(request):
    """Show all confirmed orders that include food from this restaurant."""
    vendor = get_vendor(request)
    orders_qs = Order.objects.filter(vendors=vendor, is_ordered=True).order_by('-created_at').distinct()
    # Pair each order with only this restaurant's money total
    orders_data = [
        {'order': order, 'vendor_total': order.get_total_by_vendor(vendor)['grand_total']}
        for order in orders_qs
    ]
    return render(request, 'vendor/my_orders.html', {'orders_data': orders_data})


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def order_detail(request, order_number):
    """Show one order's items for this restaurant and let the vendor update status."""
    vendor = get_vendor(request)
    order = get_object_or_404(Order, order_number=order_number, vendors=vendor, is_ordered=True)

    # Save the new order status when the vendor submits the dropdown form
    if request.method == 'POST':
        new_status = request.POST.get('status')
        valid_statuses = {choice[0] for choice in Order.STATUS}
        if new_status in valid_statuses:
            order.status = new_status
            order.save(update_fields=['status', 'updated_at'])
            messages.success(request, f'Order status updated to {new_status}.')
            return redirect('vendor_order_detail', order_number=order.order_number)

    # Show only the food items from this restaurant in the order
    ordered_food = OrderedFood.objects.select_related('fooditem').filter(
        order=order,
        fooditem__vendor=vendor,
    )
    totals = order.get_total_by_vendor(vendor)
    return render(
        request,
        'vendor/order_detail.html',
        {
            'order': order,
            'ordered_food': ordered_food,
            'subtotal': totals['subtotal'],
            'tax_data': totals['tax_dict'],
            'grand_total': totals['grand_total'],
            'status_choices': Order.STATUS,
        },
    )


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def earnings(request):
    """Show total, monthly, and last-7-days earnings for this restaurant."""
    vendor = get_vendor(request)
    orders = Order.objects.filter(vendors=vendor, is_ordered=True).order_by('-created_at').distinct()
    now = timezone.localtime()

    # Add up all-time earnings
    total_earnings = sum((o.get_total_by_vendor(vendor)['grand_total'] for o in orders), Decimal('0.00'))

    # Add up earnings for the current year and month only
    current_month_orders = orders.filter(created_at__year=now.year, created_at__month=now.month)
    current_month_earnings = sum(
        (o.get_total_by_vendor(vendor)['grand_total'] for o in current_month_orders),
        Decimal('0.00'),
    )

    # Add up earnings for each of the last 7 days
    daily_earnings = []
    for i in range(7):
        target_day = now.date() - timedelta(days=i)
        day_orders = orders.filter(created_at__date=target_day)
        day_total = sum((o.get_total_by_vendor(vendor)['grand_total'] for o in day_orders), Decimal('0.00'))
        daily_earnings.append({'date': target_day.strftime('%Y-%m-%d'), 'amount': day_total})

    # Build a month-by-month summary for the current year
    monthly_earnings = []
    for month in range(1, 13):
        month_orders = orders.filter(created_at__year=now.year, created_at__month=month)
        month_total = Decimal('0.00')
        order_numbers = []
        for order in month_orders:
            month_total += order.get_total_by_vendor(vendor)['grand_total']
            order_numbers.append(order.order_number)
        monthly_earnings.append({
            'month': month,
            'month_name': date(now.year, month, 1).strftime('%B'),
            'amount': month_total,
            'order_numbers': order_numbers,
            'order_count': len(order_numbers),
        })

    recent_orders = [
        {'order': order, 'vendor_total': order.get_total_by_vendor(vendor)['grand_total']}
        for order in orders[:10]
    ]

    return render(
        request,
        'vendor/earnings.html',
        {
            'total_earnings': total_earnings,
            'current_month_earnings': current_month_earnings,
            'daily_earnings': daily_earnings,
            'monthly_earnings': monthly_earnings,
            'orders_count': orders.count(),
            'recent_orders': recent_orders,
            'current_year': now.year,
        },
    )


@login_required(login_url='login')
@user_passes_test(check_role_vendor)
def statement(request):
    """Show a date-filtered order statement and let the vendor download it as CSV."""
    vendor = get_vendor(request)
    orders = Order.objects.filter(vendors=vendor, is_ordered=True).order_by('-created_at').distinct()

    # Filter orders if the user picked a start date or end date
    start_date = request.GET.get('start_date', '').strip()
    end_date = request.GET.get('end_date', '').strip()
    if start_date:
        orders = orders.filter(created_at__date__gte=start_date)
    if end_date:
        orders = orders.filter(created_at__date__lte=end_date)

    # If user clicked the CSV button, send a downloadable spreadsheet file
    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        filename = f"vendor_statement_{timezone.localdate().isoformat()}.csv"
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        writer = csv.writer(response)
        writer.writerow(['Order #', 'Date', 'Customer', 'Amount (Rs.)', 'Status', 'Payment Method'])
        for order in orders:
            writer.writerow([
                order.order_number,
                timezone.localtime(order.created_at).strftime('%Y-%m-%d %H:%M'),
                order.name,
                order.get_total_by_vendor(vendor)['grand_total'],
                order.status,
                order.payment_method,
            ])
        return response

    # Count total earnings, pending order amount, and completed orders
    total_earnings = Decimal('0.00')
    pending_payments = Decimal('0.00')
    completed_orders_count = 0
    rows = []

    for order in orders:
        amount = order.get_total_by_vendor(vendor)['grand_total']
        total_earnings += amount
        if order.status == 'Completed':
            completed_orders_count += 1
        elif order.status in ('New', 'Accepted'):
            pending_payments += amount
        rows.append({'order': order, 'vendor_total': amount})

    return render(
        request,
        'vendor/statement.html',
        {
            'rows': rows,
            'total_earnings': total_earnings,
            'pending_payments': pending_payments,
            'completed_orders_count': completed_orders_count,
            'current_date': timezone.localdate().isoformat(),
        },
    )
