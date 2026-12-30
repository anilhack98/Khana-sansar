from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify

from vendor.models import Vendor


class Category(models.Model):
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='categories')
    category_name = models.CharField(max_length=50)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.TextField(max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'category'
        verbose_name_plural = 'categories'
        unique_together = ('vendor', 'category_name')
        ordering = ('created_at',)

    def clean(self):
        if self.category_name:
            self.category_name = self.category_name.strip().title()

    def save(self, *args, **kwargs):
        if not self.slug and self.vendor_id:
            self.slug = f'{slugify(self.category_name)}-{self.vendor_id}'
        super().save(*args, **kwargs)

    def __str__(self):
        return self.category_name


class FoodItem(models.Model):
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='food_items')
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='fooditems')
    food_title = models.CharField(max_length=80)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(max_length=250, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    image = models.ImageField(upload_to='food_images')
    is_available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('vendor', 'food_title')
        ordering = ('food_title',)

    def clean(self):
        if self.price is not None and self.price < 0:
            raise ValidationError({'price': 'Price cannot be negative.'})

    def __str__(self):
        return self.food_title
