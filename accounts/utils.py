from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.contrib.sites.shortcuts import get_current_site
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode


def detect_user_dashboard(user):
    """Return the URL name/path for a logged-in user's role."""
    if user.role == user.VENDOR:
        return 'vendorDashboard'
    if user.role == user.CUSTOMER:
        return 'customerDashboard'
    if user.is_superadmin or user.is_staff:
        return '/admin/'
    return 'home'


def send_account_email(request, user, subject, template_name):
    current_site = get_current_site(request)
    message = render_to_string(
        template_name,
        {
            'user': user,
            'domain': current_site.domain,
            'protocol': 'https' if request.is_secure() else 'http',
            'uid': urlsafe_base64_encode(force_bytes(user.pk)),
            'token': default_token_generator.make_token(user),
        },
    )
    mail = EmailMessage(
        subject=subject,
        body=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[user.email],
    )
    mail.content_subtype = 'html'
    mail.send()


def send_notification_email(subject, template_name, context, recipient_list):
    message = render_to_string(template_name, context)
    mail = EmailMessage(
        subject=subject,
        body=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipient_list,
    )
    mail.content_subtype = 'html'
    mail.send()
