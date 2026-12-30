from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.utils import send_notification_email
from marketplace.context_processors import cart_amounts
from marketplace.models import Cart, Tax
from .forms import OrderForm
from .models import Order, OrderedFood, Payment
from .utils import (
    calculate_vendor_totals,
    generate_cod_transaction_id,
    generate_order_number,
)


def _finalize_order(order, user, transaction_id, payment_method, payment_status):
    """Save the payment, copy cart items into the order, and empty the cart."""
    cart_items = list(Cart.objects.select_related('fooditem', 'fooditem__vendor').filter(user=user))
    # Do all database updates together so nothing is half-saved if an error happens
    with transaction.atomic():
        # Create the payment record
        payment = Payment.objects.create(
            user=user,
            transaction_id=transaction_id,
            payment_method=payment_method,
            amount=order.total,
            status=payment_status,
        )
        # Mark the order as placed and attach the payment
        order.payment = payment
        order.is_ordered = True
        order.save(update_fields=['payment', 'is_ordered', 'updated_at'])

        # Copy each cart item into OrderedFood so old order prices never change later
        for item in cart_items:
            OrderedFood.objects.create(
                order=order,
                payment=payment,
                user=user,
                fooditem=item.fooditem,
                quantity=item.quantity,
                price=item.fooditem.price,
                amount=(item.fooditem.price * item.quantity).quantize(Decimal('0.01')),
            )

        # Clear the user's cart now that the order is placed
        Cart.objects.filter(user=user).delete()

    # Send order confirmation email (shows in terminal console during local dev)
    send_notification_email(
        subject=f'Order Confirmed: #{order.order_number}',
        template_name='orders/emails/order_confirmation_email.html',
        context={'order': order, 'ordered_food': order.items.select_related('fooditem', 'fooditem__vendor').all()},
        recipient_list=[order.email],
    )
    return payment


@login_required(login_url='login')
def place_order(request):
    """Create an unpaid order from the checkout form and show the payment page."""
    if request.user.role != User.CUSTOMER:
        messages.info(request, 'Only customers can place orders.')
        return redirect('myAccount')

    cart_items = list(
        Cart.objects.select_related('fooditem', 'fooditem__vendor')
        .filter(user=request.user)
        .order_by('created_at')
    )
    # Go back to marketplace if the cart is empty
    if not cart_items:
        return redirect('marketplace')

    # Get subtotal, tax, and grand total from the helper function
    amounts = cart_amounts(request)
    subtotal = amounts['subtotal']
    total_tax = amounts['tax']
    grand_total = amounts['grand_total']
    tax_dict = amounts['tax_dict']

    if request.method == 'POST':
        form = OrderForm(request.POST)
        payment_method = request.POST.get('payment_method', '').strip()
        # Only accept PayPal or Cash on Delivery
        if payment_method not in ('PayPal', 'COD'):
            messages.error(request, 'Please select a valid payment method (PayPal or Cash on Delivery).')
            return redirect('checkout')

        if form.is_valid():
            # Split the subtotal and tax by restaurant for multi-restaurant orders
            active_taxes = list(Tax.objects.filter(is_active=True))
            vendor_ids, total_data = calculate_vendor_totals(cart_items, active_taxes)
            tax_data_json = {
                tax_type: {pct: str(amt) for pct, amt in pct_map.items()}
                for tax_type, pct_map in tax_dict.items()
            }

            with transaction.atomic():
                order = form.save(commit=False)
                order.user = request.user
                order.total = grand_total
                order.total_tax = total_tax
                order.tax_data = tax_data_json
                order.total_data = total_data
                order.payment_method = payment_method
                # Save a temporary unique order number first so we can get order.id
                order.order_number = f'TMP-{request.user.id}-{int(grand_total * 100)}'
                order.save()

                # Now create the real order number and link all involved restaurants
                order.order_number = generate_order_number(order.id)
                order.vendors.set(vendor_ids)
                order.save(update_fields=['order_number'])

            return render(
                request,
                'orders/place_order.html',
                {
                    'order': order,
                    'cart_items': cart_items,
                    'subtotal': subtotal,
                    'tax_dict': tax_dict,
                    'grand_total': grand_total,
                },
            )
        messages.error(request, 'Please fix the errors in your billing details.')
        return render(request, 'marketplace/checkout.html', {'form': form, 'cart_items': cart_items})

    # If the user refreshes this page with GET, show their latest unpaid order
    order = Order.objects.filter(user=request.user, is_ordered=False).first()
    if not order:
        return redirect('checkout')

    return render(
        request,
        'orders/place_order.html',
        {
            'order': order,
            'cart_items': cart_items,
            'subtotal': subtotal,
            'tax_dict': tax_dict,
            'grand_total': grand_total,
        },
    )


@login_required(login_url='login')
@require_POST
def payments(request):
    """Save a finished PayPal payment and complete the order."""
    order_number = request.POST.get('order_number', '').strip()
    transaction_id = request.POST.get('transaction_id', '').strip()
    status = request.POST.get('status', 'COMPLETED').strip()

    # Make sure both order number and PayPal transaction ID were sent
    if not order_number or not transaction_id:
        return JsonResponse({'status': 'failed', 'message': 'Missing order or transaction ID.'}, status=400)

    # Find this customer's unpaid order
    order = get_object_or_404(Order, user=request.user, order_number=order_number, is_ordered=False)
    if not Cart.objects.filter(user=request.user).exists():
        return JsonResponse({'status': 'failed', 'message': 'Cart is empty.'}, status=400)

    # Save payment, copy food items, and clear the cart
    _finalize_order(
        order=order,
        user=request.user,
        transaction_id=transaction_id,
        payment_method='PayPal',
        payment_status=status,
    )

    # Send the receipt page link back to the webpage
    redirect_url = f"{reverse('order_complete')}?order_no={order.order_number}&trans_id={transaction_id}"
    return JsonResponse({
        'status': 'success',
        'order_number': order.order_number,
        'transaction_id': transaction_id,
        'redirect_url': redirect_url,
    })


@login_required(login_url='login')
@require_POST
def confirm_cod(request, order_number):
    """Complete a Cash on Delivery order without online payment."""
    order = get_object_or_404(Order, user=request.user, order_number=order_number, is_ordered=False)
    if not Cart.objects.filter(user=request.user).exists():
        messages.error(request, 'Your cart is empty.')
        return redirect('marketplace')

    # Make a unique COD transaction ID, save the order, and clear the cart
    transaction_id = generate_cod_transaction_id(order.order_number)
    _finalize_order(
        order=order,
        user=request.user,
        transaction_id=transaction_id,
        payment_method='COD',
        payment_status='Pending (COD)',
    )
    messages.success(request, f'Order #{order.order_number} placed! Pay cash upon delivery.')
    return redirect(f"{reverse('order_complete')}?order_no={order.order_number}&trans_id={transaction_id}")


@login_required(login_url='login')
def order_complete(request):
    """Show the order receipt page after payment or COD confirmation."""
    order_number = request.GET.get('order_no', '').strip()
    transaction_id = request.GET.get('trans_id', '').strip()

    # Only let the customer who placed the order view its receipt
    order = Order.objects.filter(
        user=request.user,
        order_number=order_number,
        payment__transaction_id=transaction_id,
        is_ordered=True,
    ).select_related('payment').first()

    if not order:
        messages.warning(request, 'Order receipt not found.')
        return redirect('home')

    # Get all ordered food items and add up their subtotal
    ordered_food = order.items.select_related('fooditem', 'fooditem__vendor').all()
    subtotal = sum((item.amount for item in ordered_food), Decimal('0.00'))

    return render(
        request,
        'orders/order_complete.html',
        {
            'order': order,
            'ordered_food': ordered_food,
            'subtotal': subtotal,
            'tax_data': order.tax_data or {},
        },
    )
