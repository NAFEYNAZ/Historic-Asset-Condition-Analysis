from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from .models import HistoricAsset, Inspection


class UserRegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True, help_text="Required. Enter a valid email address.")
    first_name = forms.CharField(max_length=50, required=False)
    last_name = forms.CharField(max_length=50, required=False)

    class Meta:
        model = User
        fields = ['username', 'email', 'first_name', 'last_name']


class AssetForm(forms.ModelForm):
    class Meta:
        model = HistoricAsset
        fields = [
            'name',
            'asset_type',
            'location',
            'historical_period',
            'description',
            'reference_image',
            'additional_notes',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Red Fort East Bastion'}),
            'asset_type': forms.Select(attrs={'class': 'form-control'}),
            'location': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Delhi, India'}),
            'historical_period': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 17th Century (1648 AD)'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Historical background and architectural significance...'}),
            'reference_image': forms.FileInput(attrs={'class': 'form-control-file', 'accept': 'image/*'}),
            'additional_notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Access requirements, ownership notes...'}),
        }


class InspectionForm(forms.ModelForm):
    class Meta:
        model = Inspection
        fields = [
            'image',
            'observations',
            'additional_notes',
        ]
        widgets = {
            'image': forms.FileInput(attrs={'class': 'form-control-file', 'accept': 'image/*', 'id': 'inspection-image-input'}),
            'observations': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Document physical observations, environmental conditions, visible distress...'}),
            'additional_notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Inspector credentials, weather condition, access tools used...'}),
        }


class AssetSearchForm(forms.Form):
    query = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Search by asset name or location...'}))
    asset_type = forms.ChoiceField(
        choices=[('', 'All Types')] + HistoricAsset.ASSET_TYPE_CHOICES,
        required=False,
        widget=forms.Select(attrs={'class': 'form-control'})
    )
    condition = forms.ChoiceField(
        choices=[
            ('', 'All Conditions'),
            ('Critical', 'Critical (0–30)'),
            ('Poor', 'Poor (31–50)'),
            ('Moderate', 'Moderate (51–70)'),
            ('Good', 'Good (71–85)'),
            ('Excellent', 'Excellent (86–100)'),
            ('Uninspected', 'Uninspected'),
        ],
        required=False,
        widget=forms.Select(attrs={'class': 'form-control'})
    )
