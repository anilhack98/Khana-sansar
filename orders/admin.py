from django.contrib import admin

from .models import Order, OrderedFood, Payment


class OrderedFoodInline(admin.TabularInline):
    model = OrderedFood
    readonly_fields = ('order', 'payment', 'user', 'fooditem', 'quantity', 'price', 'amount')
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        'order_number',
        'name',
        'email',
        'total',
        'payment_method',
        'status',
        'order_placed_to',
        'is_ordered',
        'created_at',
    )
    list_filter = ('status', 'payment_method', 'is_ordered')
    search_fields = ('order_number', 'email', 'first_name', 'last_name')
    inlines = [OrderedFoodInline]


admin.site.register(Payment)
admin.site.register(OrderedFood)
