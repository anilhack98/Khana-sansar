from django.shortcuts import render

from vendor.models import Vendor


def home(request):
    """Show the home page with up to 8 approved and active restaurants."""
    # Get the newest 8 restaurants that are approved and whose owner account is active
    vendors = (
        Vendor.objects.select_related('user_profile')
        .filter(is_approved=True, user__is_active=True)
        .order_by('-created_at')[:8]
    )
    # Send those restaurants to the home page template
    return render(request, 'home.html', {'vendors': vendors})
