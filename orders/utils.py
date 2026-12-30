import uuid
from decimal import Decimal, ROUND_HALF_UP

from django.utils import timezone


def generate_order_number(pk):
    timestamp = timezone.localtime().strftime('%Y%m%d%H%M%S')
    return f'{timestamp}{pk}'


def generate_cod_transaction_id(order_number):
    short = uuid.uuid4().hex[:8].upper()
    return f'COD-{order_number}-{short}'


def calculate_vendor_totals(cart_items, active_taxes):
    """Build native JSON-serializable per-vendor subtotal + tax breakdown."""
    vendor_subtotals = {}
    vendor_ids = []

    for item in cart_items:
        vendor_id = item.fooditem.vendor_id
        if vendor_id not in vendor_ids:
            vendor_ids.append(vendor_id)
        line_total = item.fooditem.price * item.quantity
        vendor_subtotals[vendor_id] = vendor_subtotals.get(vendor_id, Decimal('0.00')) + line_total

    total_data = {}
    for vendor_id, subtotal in vendor_subtotals.items():
        subtotal = subtotal.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        tax_dict = {}
        for tax in active_taxes:
            tax_amt = ((tax.tax_percentage * subtotal) / Decimal('100')).quantize(
                Decimal('0.01'), rounding=ROUND_HALF_UP
            )
            tax_dict[tax.tax_type] = {str(tax.tax_percentage): str(tax_amt)}
        total_data[str(vendor_id)] = {
            'subtotal': str(subtotal),
            'tax_dict': tax_dict,
        }

    return vendor_ids, total_data
