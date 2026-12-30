from django import forms

from accounts.validators import allow_only_images_validator
from .models import OpeningHour, Vendor


class VendorForm(forms.ModelForm):
    vendor_license = forms.ImageField(
        validators=[allow_only_images_validator],
        widget=forms.FileInput(attrs={'class': 'form-control'}),
    )

    class Meta:
        model = Vendor
        fields = ['vendor_name', 'vendor_license']
        widgets = {
            'vendor_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Restaurant name'}),
        }


class OpeningHourForm(forms.ModelForm):
    class Meta:
        model = OpeningHour
        fields = ['day', 'from_hour', 'to_hour', 'is_closed']
        widgets = {
            'day': forms.Select(attrs={'class': 'form-select'}),
            'from_hour': forms.Select(attrs={'class': 'form-select'}),
            'to_hour': forms.Select(attrs={'class': 'form-select'}),
            'is_closed': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
