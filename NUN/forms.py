import io

from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from PIL import Image as PilImage

from .models import HistoricAsset, Inspection, InspectionEvidence

# ────────────────────────────────────────────────
# Constants
# ────────────────────────────────────────────────
MAX_EVIDENCE_SIZE_BYTES = 5 * 1024 * 1024          # 5 MB per image
ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP', 'BMP', 'TIFF'}


def validate_evidence_image(file):
    """
    Server-side evidence image validation.
    1. Checks file size (<= 5 MB).
    2. Uses Pillow to verify the file is a real image (not just a renamed file).
    3. Checks the format is in the allowed list.
    Raises forms.ValidationError on failure.
    """
    if file.size > MAX_EVIDENCE_SIZE_BYTES:
        raise forms.ValidationError(
            f"Evidence image is too large ({file.size / 1024 / 1024:.1f} MB). "
            f"Maximum allowed size is 5 MB."
        )

    try:
        # Read file into memory for Pillow verification without consuming the upload
        file.seek(0)
        image_data = file.read()
        file.seek(0)

        img = PilImage.open(io.BytesIO(image_data))
        img.verify()  # Raises if file is corrupted or not a valid image

        # Re-open after verify (verify() closes the file handle internally)
        img = PilImage.open(io.BytesIO(image_data))
        fmt = img.format  # e.g. 'JPEG', 'PNG', 'WEBP'

        if fmt not in ALLOWED_IMAGE_FORMATS:
            raise forms.ValidationError(
                f"Unsupported image format '{fmt}'. "
                f"Accepted formats: JPEG, PNG, WebP, BMP, TIFF."
            )
    except forms.ValidationError:
        raise
    except Exception:
        raise forms.ValidationError(
            "The uploaded file is not a valid image or is corrupted. "
            "Please upload a valid JPEG, PNG, or WebP photo."
        )

    return file


# ────────────────────────────────────────────────
# Auth Forms
# ────────────────────────────────────────────────

class UserRegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True, help_text="Required. Enter a valid email address.")
    first_name = forms.CharField(max_length=50, required=False)
    last_name = forms.CharField(max_length=50, required=False)

    class Meta:
        model = User
        fields = ['username', 'email', 'first_name', 'last_name']


# ────────────────────────────────────────────────
# Asset Forms
# ────────────────────────────────────────────────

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


# ────────────────────────────────────────────────
# Inspection Forms
# ────────────────────────────────────────────────

class InspectionForm(forms.ModelForm):
    """
    Captures the top-level inspection metadata.
    Inspector and asset are bound server-side in the view — NOT here.
    The image field on Inspection is now optional; evidence images are
    handled separately via InspectionEvidenceForm sets.
    """
    class Meta:
        model = Inspection
        fields = [
            'inspection_date',
            'observations',
            'additional_notes',
        ]
        widgets = {
            'inspection_date': forms.DateTimeInput(
                attrs={'class': 'form-control', 'type': 'datetime-local'},
                format='%Y-%m-%dT%H:%M'
            ),
            'observations': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Document physical observations, environmental conditions, visible distress...',
            }),
            'additional_notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Inspector credentials, weather condition, access tools used...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Pre-format the initial datetime value for datetime-local input
        if self.instance and self.instance.pk and self.instance.inspection_date:
            self.initial['inspection_date'] = self.instance.inspection_date.strftime('%Y-%m-%dT%H:%M')


class InspectionEvidenceForm(forms.Form):
    """
    Represents one piece of evidence submitted alongside an inspection.
    Includes server-side image validation via Pillow.
    """
    image = forms.ImageField(
        required=True,
        widget=forms.FileInput(attrs={
            'class': 'evidence-file-input',
            'accept': 'image/jpeg,image/png,image/webp,image/bmp,image/tiff',
        }),
        error_messages={'required': 'Please select an image for this evidence entry.'}
    )
    area_component = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. North Wall, Dome Base, East Pillar...',
        }),
        help_text="Describe the structural area or component this photo covers."
    )
    observation = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 2,
            'placeholder': 'Specific observation for this photo...',
        }),
    )
    captured_at = forms.DateTimeField(
        required=False,
        widget=forms.DateTimeInput(
            attrs={'class': 'form-control', 'type': 'datetime-local'},
            format='%Y-%m-%dT%H:%M'
        ),
        help_text="When this photo was taken on-site (optional, defaults to now)."
    )

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if image:
            validate_evidence_image(image)
        return image


# ────────────────────────────────────────────────
# Search Form
# ────────────────────────────────────────────────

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
