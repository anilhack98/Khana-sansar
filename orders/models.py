from decimal import Decimal

from django.db import models

from accounts.models import User
from menu.models import FoodItem
from vendor.models import Vendor


class Payment(models.Model):
    PAYMENT_METHODS = (
        ('PayPal', 'PayPal'),
        ('COD', 'Cash on Delivery'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='payments')
    transaction_id = models.CharField(max_length=100, unique=True)
    payment_method = models.CharField(choices=PAYMENT_METHODS, max_length=25)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=40)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.payment_method} - {self.transaction_id}'


class Order(models.Model):
    STATUS = (
        ('New', 'New'),
        ('Accepted', 'Accepted'),
        ('Completed', 'Completed'),
        ('Cancelled', 'Cancelled'),
    )

    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='orders')
    payment = models.ForeignKey(Payment, on_delete=models.SET_NULL, blank=True, null=True)
    vendors = models.ManyToManyField(Vendor, blank=True, related_name='orders')
    order_number = models.CharField(max_length=30, unique=True)

    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    phone = models.CharField(max_length=15, blank=True)
    email = models.EmailField(max_length=100)
    address = models.CharField(max_length=200)
    country = models.CharField(max_length=50, blank=True)
    state = models.CharField(max_length=50, blank=True)
    city = models.CharField(max_length=50)
    pin_code = models.CharField(max_length=10)

    total = models.DecimalField(max_digits=10, decimal_places=2)
    total_tax = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    # Native JSONB in PostgreSQL (no double json.dumps!)
    # tax_data: {"VAT": {"13.00": "65.00"}}
    tax_data = models.JSONField(blank=True, null=True, default=dict)
    # total_data: {"<vendor_id>": {"subtotal": "500.00", "tax_dict": {"VAT": {"13.00": "65.00"}}}}
    total_data = models.JSONField(blank=True, null=True, default=dict)

    payment_method = models.CharField(max_length=25)
    status = models.CharField(max_length=15, choices=STATUS, default='New')
    is_ordered = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-created_at',)

    @property
    def name(self):
        return f'{self.first_name} {self.last_name}'.strip()

    def order_placed_to(self):
        return ', '.join(v.vendor_name for v in self.vendors.all())

    def get_total_by_vendor(self, vendor):
        """Return subtotal, tax breakdown, and grand total for a single vendor."""
        subtotal = Decimal('0.00')
        tax_total = Decimal('0.00')
        tax_dict = {}

        if isinstance(self.total_data, dict):
            entry = self.total_data.get(str(vendor.id))
            if isinstance(entry, dict):
                subtotal = Decimal(str(entry.get('subtotal', '0.00')))
                raw_tax = entry.get('tax_dict', {})
                if isinstance(raw_tax, dict):
                    for tax_type, pct_map in raw_tax.items():
                        tax_dict[tax_type] = {}
                        for pct, amt in pct_map.items():
                            dec_amt = Decimal(str(amt))
                            tax_dict[tax_type][pct] = dec_amt
                            tax_total += dec_amt

        grand_total = (subtotal + tax_total).quantize(Decimal('0.01'))
        return {
            'subtotal': subtotal.quantize(Decimal('0.01')),
            'tax': tax_total.quantize(Decimal('0.01')),
            'tax_dict': tax_dict,
            'grand_total': grand_total,
        }

    def __str__(self):
        return self.order_number


class OrderedFood(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    payment = models.ForeignKey(Payment, on_delete=models.SET_NULL, blank=True, null=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    fooditem = models.ForeignKey(FoodItem, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.fooditem.food_title} x {self.quantity}'
