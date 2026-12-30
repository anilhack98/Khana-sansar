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
    """Create Payment, move Cart items into OrderedFood, mark Order paid, and clear Cart."""
    cart_items = list(Cart.objects.select_related('fooditem', 'fooditem__vendor').filter(user=user))
    with transaction.atomic():
        payment = Payment.objects.create(
            user=user,
            transaction_id=transaction_id,
            payment_method=payment_method,
            amount=order.total,
            status=payment_status,
        )
        order.payment = payment
        order.is_ordered = True
        order.save(update_fields=['payment', 'is_ordered', 'updated_at'])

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

        Cart.objects.filter(user=user).delete()

    # Send confirmation email to customer (console backend in dev)
    send_notification_email(
        subject=f'Order Confirmed: #{order.order_number}',
        template_name='orders/emails/order_confirmation_email.html',
        context={'order': order, 'ordered_food': order.items.select_related('fooditem', 'fooditem__vendor').all()},
        recipient_list=[order.email],
    )
    return payment


@login_required(login_url='login')
def place_order(request):
    if request.user.role != User.CUSTOMER:
        messages.info(request, 'Only customers can place orders.')
        return redirect('myAccount')

    cart_items = list(
        Cart.objects.select_related('fooditem', 'fooditem__vendor')
        .filter(user=request.user)
        .order_by('created_at')
    )
    if not cart_items:
        return redirect('marketplace')

    amounts = cart_amounts(request)
    subtotal = amounts['subtotal']
    total_tax = amounts['tax']
    grand_total = amounts['grand_total']
    tax_dict = amounts['tax_dict']

    if request.method == 'POST':
        form = OrderForm(request.POST)
        payment_method = request.POST.get('payment_method', '').strip()
        if payment_method not in ('PayPal', 'COD'):
            messages.error(request, 'Please select a valid payment method (PayPal or Cash on Delivery).')
            return redirect('checkout')

        if form.is_valid():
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
                # Temporary unique placeholder before we have order.id
                order.order_number = f'TMP-{request.user.id}-{int(grand_total * 100)}'
                order.save()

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

    # On GET, show the latest unfinished order if one exists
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
    """Record a captured PayPal payment and finalize the order."""
    order_number = request.POST.get('order_number', '').strip()
    transaction_id = request.POST.get('transaction_id', '').strip()
    status = request.POST.get('status', 'COMPLETED').strip()

    if not order_number or not transaction_id:
        return JsonResponse({'status': 'failed', 'message': 'Missing order or transaction ID.'}, status=400)

    order = get_object_or_404(Order, user=request.user, order_number=order_number, is_ordered=False)
    if not Cart.objects.filter(user=request.user).exists():
        return JsonResponse({'status': 'failed', 'message': 'Cart is empty.'}, status=400)

    _finalize_order(
        order=order,
        user=request.user,
        transaction_id=transaction_id,
        payment_method='PayPal',
        payment_status=status,
    )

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
    """Confirm a Cash on Delivery order without external payment capture."""
    order = get_object_or_404(Order, user=request.user, order_number=order_number, is_ordered=False)
    if not Cart.objects.filter(user=request.user).exists():
        messages.error(request, 'Your cart is empty.')
        return redirect('marketplace')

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
    order_number = request.GET.get('order_no', '').strip()
    transaction_id = request.GET.get('trans_id', '').strip()

    order = Order.objects.filter(
        user=request.user,
        order_number=order_number,
        payment__transaction_id=transaction_id,
        is_ordered=True,
    ).select_related('payment').first()

    if not order:
        messages.warning(request, 'Order receipt not found.')
        return redirect('home')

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
