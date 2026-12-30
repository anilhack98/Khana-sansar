from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User, UserProfile
from menu.models import Category, FoodItem
from orders.forms import OrderForm
from vendor.models import OpeningHour, Vendor
from .context_processors import cart_amounts, cart_counter, serialize_cart_amounts
from .models import Cart


def _check_ajax_customer(request):
    """Return a JSON error response if user isn't an authenticated customer, else None."""
    if not request.user.is_authenticated:
        return JsonResponse(
            {'status': 'login_required', 'message': 'Please log in to continue.'},
            status=401,
        )
    if request.user.role != User.CUSTOMER:
        return JsonResponse(
            {'status': 'access_denied', 'message': 'Only customer accounts can use the cart.'},
            status=403,
        )
    return None


def marketplace(request):
    vendors = (
        Vendor.objects.select_related('user_profile')
        .filter(is_approved=True, user__is_active=True)
        .order_by('vendor_name')
    )
    return render(
        request,
        'marketplace/listings.html',
        {'vendors': vendors, 'vendor_count': vendors.count()},
    )


def vendor_detail(request, vendor_slug):
    vendor = get_object_or_404(
        Vendor.objects.select_related('user_profile'),
        vendor_slug=vendor_slug,
        is_approved=True,
        user__is_active=True,
    )
    categories = (
        Category.objects.filter(vendor=vendor)
        .prefetch_related(
            Prefetch('fooditems', queryset=FoodItem.objects.filter(is_available=True))
        )
        .order_by('created_at')
    )
    opening_hours = OpeningHour.objects.filter(vendor=vendor).order_by('day', 'from_hour')
    today = timezone.localtime().isoweekday()
    current_opening_hours = opening_hours.filter(day=today)

    cart_qty_map = {}
    if request.user.is_authenticated and request.user.role == User.CUSTOMER:
        for item in Cart.objects.filter(user=request.user):
            cart_qty_map[item.fooditem_id] = item.quantity

    return render(
        request,
        'marketplace/vendor_detail.html',
        {
            'vendor': vendor,
            'categories': categories,
            'opening_hours': opening_hours,
            'current_opening_hours': current_opening_hours,
            'cart_qty_map': cart_qty_map,
        },
    )


@require_POST
def add_to_cart(request, food_id):
    error = _check_ajax_customer(request)
    if error:
        return error

    fooditem = FoodItem.objects.filter(id=food_id, is_available=True, vendor__is_approved=True).first()
    if not fooditem:
        return JsonResponse({'status': 'failed', 'message': 'This food item is not available.'}, status=404)

    cart_item, created = Cart.objects.get_or_create(
        user=request.user,
        fooditem=fooditem,
        defaults={'quantity': 1},
    )
    if not created:
        cart_item.quantity += 1
        cart_item.save(update_fields=['quantity', 'updated_at'])

    return JsonResponse({
        'status': 'success',
        'message': 'Added to cart.' if created else 'Increased cart quantity.',
        'cart_counter': cart_counter(request)['cart_count'],
        'qty': cart_item.quantity,
        'cart_amount': serialize_cart_amounts(cart_amounts(request)),
    })


@require_POST
def decrease_cart(request, food_id):
    error = _check_ajax_customer(request)
    if error:
        return error

    cart_item = Cart.objects.filter(user=request.user, fooditem_id=food_id).first()
    if not cart_item:
        return JsonResponse(
            {'status': 'failed', 'message': 'This item is not in your cart.', 'qty': 0},
            status=404,
        )

    if cart_item.quantity > 1:
        cart_item.quantity -= 1
        cart_item.save(update_fields=['quantity', 'updated_at'])
        new_qty = cart_item.quantity
    else:
        cart_item.delete()
        new_qty = 0

    return JsonResponse({
        'status': 'success',
        'message': 'Updated cart quantity.',
        'cart_counter': cart_counter(request)['cart_count'],
        'qty': new_qty,
        'cart_amount': serialize_cart_amounts(cart_amounts(request)),
    })


@require_POST
def delete_cart(request, cart_id):
    error = _check_ajax_customer(request)
    if error:
        return error

    cart_item = Cart.objects.filter(user=request.user, id=cart_id).first()
    if not cart_item:
        return JsonResponse({'status': 'failed', 'message': 'Cart item not found.'}, status=404)

    cart_item.delete()
    return JsonResponse({
        'status': 'success',
        'message': 'Cart item removed.',
        'cart_counter': cart_counter(request)['cart_count'],
        'cart_amount': serialize_cart_amounts(cart_amounts(request)),
    })


@login_required(login_url='login')
def cart(request):
    if request.user.role != User.CUSTOMER:
        messages.info(request, 'Cart is only available for customer accounts.')
        return redirect('myAccount')

    cart_items = (
        Cart.objects.select_related('fooditem', 'fooditem__vendor')
        .filter(user=request.user)
        .order_by('created_at')
    )
    return render(request, 'marketplace/cart.html', {'cart_items': cart_items})


def search(request):
    keyword = request.GET.get('keyword', '').strip()
    address = request.GET.get('address', '').strip()

    vendors = Vendor.objects.select_related('user_profile').filter(
        is_approved=True,
        user__is_active=True,
    )

    if keyword:
        matching_vendor_ids = FoodItem.objects.filter(
            food_title__icontains=keyword,
            is_available=True,
        ).values_list('vendor_id', flat=True)
        vendors = vendors.filter(
            Q(id__in=matching_vendor_ids) | Q(vendor_name__icontains=keyword)
        )

    if address:
        vendors = vendors.filter(
            Q(user_profile__address__icontains=address)
            | Q(user_profile__city__icontains=address)
            | Q(user_profile__state__icontains=address)
        )

    vendors = vendors.distinct().order_by('vendor_name')
    return render(
        request,
        'marketplace/listings.html',
        {
            'vendors': vendors,
            'vendor_count': vendors.count(),
            'keyword': keyword,
            'address': address,
        },
    )


@login_required(login_url='login')
def checkout(request):
    if request.user.role != User.CUSTOMER:
        messages.info(request, 'Only customers can proceed to checkout.')
        return redirect('myAccount')

    cart_items = (
        Cart.objects.select_related('fooditem', 'fooditem__vendor')
        .filter(user=request.user)
        .order_by('created_at')
    )
    if not cart_items.exists():
        messages.info(request, 'Your cart is empty.')
        return redirect('marketplace')

    user_profile = get_object_or_404(UserProfile, user=request.user)
    initial = {
        'first_name': request.user.first_name,
        'last_name': request.user.last_name,
        'phone': request.user.phone_number,
        'email': request.user.email,
        'address': user_profile.address,
        'country': user_profile.country,
        'state': user_profile.state,
        'city': user_profile.city,
        'pin_code': user_profile.pin_code,
    }
    form = OrderForm(initial=initial)
    return render(
        request,
        'marketplace/checkout.html',
        {'form': form, 'cart_items': cart_items},
    )
