from django.shortcuts import render

from vendor.models import Vendor


def home(request):
    vendors = (
        Vendor.objects.select_related('user_profile')
        .filter(is_approved=True, user__is_active=True)
        .order_by('-created_at')[:8]
    )
    return render(request, 'home.html', {'vendors': vendors})
