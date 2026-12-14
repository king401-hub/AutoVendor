from django import forms
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import UploadedFile
from .models import Car

# Get the custom user model
User = get_user_model()

class UserUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = [
            'first_name', 'last_name', 'email', 'profile_image', 
            'phone', 'address', 'job_title', 'bio'
        ]
        
    def __init__(self, *args, **kwargs):
        super(UserUpdateForm, self).__init__(*args, **kwargs)
        for field in self.fields:
            if field != 'profile_image':
                self.fields[field].widget.attrs.update({'class': 'form-control'})
        self.fields['bio'].widget.attrs.update({'rows': 4})

class NotificationSettingsForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['email_notifications', 'push_notifications', 'sms_notifications']
        
class PrivacySettingsForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['profile_visibility', 'contact_preference', 'data_collection', 'personalized_ads']
        
class AccountSettingsForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['two_factor_auth']
        
class AppearanceSettingsForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['theme_preference']

class CarForm(forms.ModelForm):
    class Meta:
        model = Car
        fields = ['name', 'brand', 'year', 'price', 'contact_phone', 'description', 'image']
        labels = {'name': 'Model', 'price': 'Price (₦)', 'contact_phone': 'Phone number', 'image': 'Photo'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['contact_phone'].required = True
        self.fields['year'].widget.attrs.update({'min': 1950, 'max': 2030})
        self.fields['price'].widget.attrs.update({'min': 1})

    def clean_price(self):
        price = self.cleaned_data['price']
        if price <= 0:
            raise forms.ValidationError('Enter a price above zero.')
        return price

    def clean_image(self):
        image = self.cleaned_data['image']
        # An edit that keeps the old photo has no new upload to check.
        if isinstance(image, UploadedFile) and image.size > 8 * 1024 * 1024:
            raise forms.ValidationError('Choose a photo smaller than 8 MB.')
        return image