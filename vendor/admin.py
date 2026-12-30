from django.contrib import admin

from .models import OpeningHour, Vendor


@admin.register(Vendor)
class VendorAdmin(admin.ModelAdmin):
    list_display = ('vendor_name', 'user', 'is_approved', 'created_at')
    list_display_links = ('vendor_name', 'user')
    list_editable = ('is_approved',)
    search_fields = ('vendor_name', 'user__email')
    list_filter = ('is_approved',)


@admin.register(OpeningHour)
class OpeningHourAdmin(admin.ModelAdmin):
    list_display = ('vendor', 'day', 'from_hour', 'to_hour', 'is_closed')
    list_filter = ('day', 'is_closed')
