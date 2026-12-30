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
    """Check if the user is logged in and is a customer. Return an error if not."""
    # If the user is not logged in, tell them to log in
    if not request.user.is_authenticated:
        return JsonResponse(
            {'status': 'login_required', 'message': 'Please log in to continue.'},
            status=401,
        )
    # If the user is a vendor/admin (not a customer), block cart actions
    if request.user.role != User.CUSTOMER:
        return JsonResponse(
            {'status': 'access_denied', 'message': 'Only customer accounts can use the cart.'},
            status=403,
        )
    # Everything is OK, return nothing
    return None


def marketplace(request):
    """Show all approved restaurants whose owner account is active."""
    # Get approved restaurants and their profile info together, sorted by name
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
    """Show one restaurant page with its opening hours and available menu items."""
    # Find the restaurant by its slug; show "Page Not Found" if missing or not approved
    vendor = get_object_or_404(
        Vendor.objects.select_related('user_profile'),
        vendor_slug=vendor_slug,
        is_approved=True,
        user__is_active=True,
    )

    # Get this restaurant's categories and only the food items that are available
    categories = (
        Category.objects.filter(vendor=vendor)
        .prefetch_related(
            Prefetch('fooditems', queryset=FoodItem.objects.filter(is_available=True))
        )
        .order_by('created_at')
    )

    # Get all opening hours for the week and also filter today's hours
    opening_hours = OpeningHour.objects.filter(vendor=vendor).order_by('day', 'from_hour')
    today = timezone.localtime().isoweekday()  # 1 = Monday ... 7 = Sunday
    current_opening_hours = opening_hours.filter(day=today)

    # Save each food item's cart quantity so the page shows the right number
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


# Allow only POST requests so cart cannot be changed just by opening a link
@require_POST
def add_to_cart(request, food_id):
    """Add a food item to the cart, or add +1 if it is already in the cart."""
    error = _check_ajax_customer(request)
    if error:
        return error

    # Make sure the food exists, is available, and belongs to an approved restaurant
    fooditem = FoodItem.objects.filter(
        id=food_id,
        is_available=True,
        vendor__is_approved=True,
    ).first()
    if not fooditem:
        return JsonResponse({'status': 'failed', 'message': 'This food item is not available.'}, status=404)

    # Find the item in the user's cart; if not there, create it with quantity 1
    cart_item, created = Cart.objects.get_or_create(
        user=request.user,
        fooditem=fooditem,
        defaults={'quantity': 1},
    )
    if not created:
        # Already in cart, so increase quantity by 1 and save
        cart_item.quantity += 1
        cart_item.save(update_fields=['quantity', 'updated_at'])

    # Send updated cart count and prices back to the webpage
    return JsonResponse({
        'status': 'success',
        'message': 'Added to cart.' if created else 'Increased cart quantity.',
        'cart_counter': cart_counter(request)['cart_count'],
        'qty': cart_item.quantity,
        'cart_amount': serialize_cart_amounts(cart_amounts(request)),
    })


@require_POST
def decrease_cart(request, food_id):
    """Lower an item's quantity by 1, or remove it if quantity becomes 0."""
    error = _check_ajax_customer(request)
    if error:
        return error

    # Check if the item is in the user's cart
    cart_item = Cart.objects.filter(user=request.user, fooditem_id=food_id).first()
    if not cart_item:
        return JsonResponse(
            {'status': 'failed', 'message': 'This item is not in your cart.', 'qty': 0},
            status=404,
        )

    if cart_item.quantity > 1:
        # More than 1 item left, so subtract 1
        cart_item.quantity -= 1
        cart_item.save(update_fields=['quantity', 'updated_at'])
        new_qty = cart_item.quantity
    else:
        # Only 1 item left, so delete it from the cart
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
    """Remove one item completely from the customer's cart."""
    error = _check_ajax_customer(request)
    if error:
        return error

    # Make sure the cart item belongs to the logged-in customer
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
    """Show the customer's cart page with all added food items."""
    if request.user.role != User.CUSTOMER:
        messages.info(request, 'Cart is only available for customer accounts.')
        return redirect('myAccount')

    # Get all cart items of this customer along with food and restaurant info
    cart_items = (
        Cart.objects.select_related('fooditem', 'fooditem__vendor')
        .filter(user=request.user)
        .order_by('created_at')
    )
    return render(request, 'marketplace/cart.html', {'cart_items': cart_items})


def search(request):
    """Search approved restaurants by food/restaurant name or location."""
    keyword = request.GET.get('keyword', '').strip()
    address = request.GET.get('address', '').strip()

    # Start with all approved and active restaurants
    vendors = Vendor.objects.select_related('user_profile').filter(
        is_approved=True,
        user__is_active=True,
    )

    if keyword:
        # Find restaurants that have an available food matching the search word
        matching_vendor_ids = FoodItem.objects.filter(
            food_title__icontains=keyword,
            is_available=True,
        ).values_list('vendor_id', flat=True)

        # Match if the restaurant name OR one of its food items matches
        vendors = vendors.filter(
            Q(id__in=matching_vendor_ids) | Q(vendor_name__icontains=keyword)
        )

    if address:
        # Match if the typed text appears in address, city, or state
        vendors = vendors.filter(
            Q(user_profile__address__icontains=address)
            | Q(user_profile__city__icontains=address)
            | Q(user_profile__state__icontains=address)
        )

    # Remove duplicate restaurants and sort by name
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
    """Show the checkout page with the user's saved address already filled in."""
    if request.user.role != User.CUSTOMER:
        messages.info(request, 'Only customers can proceed to checkout.')
        return redirect('myAccount')

    cart_items = (
        Cart.objects.select_related('fooditem', 'fooditem__vendor')
        .filter(user=request.user)
        .order_by('created_at')
    )
    # If cart is empty, send the user back to the marketplace
    if not cart_items.exists():
        messages.info(request, 'Your cart is empty.')
        return redirect('marketplace')

    # Fill the form with the customer's saved name, email, phone, and address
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
