from datetime import datetime, time

from django.db import models
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import User, UserProfile


DAYS = [
    (1, 'Monday'),
    (2, 'Tuesday'),
    (3, 'Wednesday'),
    (4, 'Thursday'),
    (5, 'Friday'),
    (6, 'Saturday'),
    (7, 'Sunday'),
]

HOUR_OF_DAY_24 = [
    (time(h, m).strftime('%I:%M %p'), time(h, m).strftime('%I:%M %p'))
    for h in range(0, 24)
    for m in (0, 30)
]


class Vendor(models.Model):
    user = models.OneToOneField(User, related_name='vendor', on_delete=models.CASCADE)
    user_profile = models.OneToOneField(UserProfile, related_name='vendor_profile', on_delete=models.CASCADE)
    vendor_name = models.CharField(max_length=80)
    vendor_slug = models.SlugField(max_length=120, unique=True)
    vendor_license = models.ImageField(upload_to='vendor/licenses')
    is_approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    modified_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.vendor_slug:
            self.vendor_slug = f'{slugify(self.vendor_name)}-{self.user_id}'
        super().save(*args, **kwargs)

    def __str__(self):
        return self.vendor_name

    def is_open(self):
        now_local = timezone.localtime()
        today = now_local.isoweekday()
        current_time = now_local.time()

        slots = OpeningHour.objects.filter(vendor=self, day=today)
        if not slots.exists():
            return False

        for slot in slots:
            if slot.is_closed or not slot.from_hour or not slot.to_hour:
                continue
            try:
                start = datetime.strptime(slot.from_hour, '%I:%M %p').time()
                end = datetime.strptime(slot.to_hour, '%I:%M %p').time()
            except ValueError:
                continue
            if start <= end:
                if start <= current_time < end:
                    return True
            else:
                # Handles overnight schedules (e.g., 6:00 PM - 2:00 AM)
                if current_time >= start or current_time < end:
                    return True
        return False


class OpeningHour(models.Model):
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='opening_hours')
    day = models.IntegerField(choices=DAYS)
    from_hour = models.CharField(max_length=10, choices=HOUR_OF_DAY_24, blank=True, default='')
    to_hour = models.CharField(max_length=10, choices=HOUR_OF_DAY_24, blank=True, default='')
    is_closed = models.BooleanField(default=False)

    class Meta:
        ordering = ('day', 'from_hour')
        unique_together = ('vendor', 'day', 'from_hour', 'to_hour')

    def __str__(self):
        return self.get_day_display()
