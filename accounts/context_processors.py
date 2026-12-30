from django.conf import settings

from .models import UserProfile
from vendor.models import Vendor


def account_context(request):
    vendor = None
    user_profile = None
    if request.user.is_authenticated:
        vendor = Vendor.objects.filter(user=request.user).first()
        user_profile = UserProfile.objects.filter(user=request.user).first()
    return {
        'current_vendor': vendor,
        'user_profile': user_profile,
        'GOOGLE_API_KEY': settings.GOOGLE_API_KEY,
        'PAYPAL_CLIENT_ID': settings.PAYPAL_CLIENT_ID,
        'PAYPAL_CURRENCY': settings.PAYPAL_CURRENCY,
    }
