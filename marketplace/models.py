from django.db import models

from accounts.models import User
from menu.models import FoodItem


class Cart(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='cart_items')
    fooditem = models.ForeignKey(FoodItem, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'fooditem')
        ordering = ('created_at',)

    def __str__(self):
        return f'{self.user.email} - {self.fooditem.food_title} x {self.quantity}'

    @property
    def line_total(self):
        return self.fooditem.price * self.quantity


class Tax(models.Model):
    tax_type = models.CharField(max_length=30, unique=True)
    tax_percentage = models.DecimalField(decimal_places=2, max_digits=5, verbose_name='Tax Percentage (%)')
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = 'Taxes'

    def __str__(self):
        return f'{self.tax_type} ({self.tax_percentage}%)'
