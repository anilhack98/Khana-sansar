from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Sum

from .models import Cart, Tax


def _money(value):
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def cart_counter(request):
    count = 0
    if request.user.is_authenticated:
        result = Cart.objects.filter(user=request.user).aggregate(total=Sum('quantity'))
        count = result['total'] or 0
    return {'cart_count': count}


def cart_amounts(request):
    subtotal = Decimal('0.00')
    tax_total = Decimal('0.00')
    tax_dict = {}

    if request.user.is_authenticated:
        items = Cart.objects.select_related('fooditem').filter(user=request.user)
        for item in items:
            subtotal += item.fooditem.price * item.quantity

        subtotal = _money(subtotal)
        for tax in Tax.objects.filter(is_active=True):
            amount = _money((tax.tax_percentage * subtotal) / Decimal('100'))
            tax_dict[tax.tax_type] = {str(tax.tax_percentage): amount}
            tax_total += amount

    tax_total = _money(tax_total)
    grand_total = _money(subtotal + tax_total)
    return {
        'subtotal': subtotal,
        'tax': tax_total,
        'grand_total': grand_total,
        'tax_dict': tax_dict,
    }


def serialize_cart_amounts(amounts):
    """Convert Decimal values to strings for safe JSON responses."""
    return {
        'subtotal': str(amounts['subtotal']),
        'tax': str(amounts['tax']),
        'grand_total': str(amounts['grand_total']),
        'tax_dict': {
            tax_type: {pct: str(amt) for pct, amt in pct_map.items()}
            for tax_type, pct_map in amounts['tax_dict'].items()
        },
    }
