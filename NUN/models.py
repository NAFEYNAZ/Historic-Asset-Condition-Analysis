from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class HistoricAsset(models.Model):
    ASSET_TYPE_CHOICES = [
        ('MONUMENT', 'Monument'),
        ('TEMPLE', 'Temple'),
        ('FORT', 'Fort'),
        ('PALACE', 'Palace'),
        ('BUILDING', 'Historic Building'),
        ('SCULPTURE', 'Sculpture'),
        ('BRIDGE', 'Bridge'),
        ('OTHER', 'Other'),
    ]

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='historic_assets')
    name = models.CharField(max_length=255)
    asset_type = models.CharField(max_length=50, choices=ASSET_TYPE_CHOICES, default='MONUMENT')
    location = models.CharField(max_length=255)
    historical_period = models.CharField(max_length=100, help_text="e.g. 12th Century AD / Mughal Era / 1850")
    description = models.TextField()
    reference_image = models.ImageField(upload_to='asset_references/', null=True, blank=True)
    additional_notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} ({self.get_asset_type_display()})"

    @property
    def latest_inspection(self):
        return self.inspections.order_by('-inspection_date', '-created_at').first()

    @property
    def current_condition_score(self):
        latest = self.latest_inspection
        return latest.overall_condition_score if latest else None

    @property
    def current_condition_category(self):
        latest = self.latest_inspection
        return latest.condition_category if latest else 'Uninspected'

    @property
    def inspections_count(self):
        return self.inspections.count()


class Inspection(models.Model):
    CONDITION_CATEGORY_CHOICES = [
        ('Critical', 'Critical (0–30)'),
        ('Poor', 'Poor (31–50)'),
        ('Moderate', 'Moderate (51–70)'),
        ('Good', 'Good (71–85)'),
        ('Excellent', 'Excellent (86–100)'),
    ]

    asset = models.ForeignKey(HistoricAsset, on_delete=models.CASCADE, related_name='inspections')
    inspector = models.ForeignKey(User, on_delete=models.CASCADE, related_name='inspections')
    inspection_date = models.DateTimeField(default=timezone.now)
    image = models.ImageField(upload_to='inspection_images/', null=True, blank=True)
    observations = models.TextField(blank=True, default='')
    overall_condition_score = models.IntegerField(default=100)
    condition_category = models.CharField(max_length=50, choices=CONDITION_CATEGORY_CHOICES, default='Good')
    additional_notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-inspection_date', '-created_at']

    def __str__(self):
        return f"Inspection for {self.asset.name} on {self.inspection_date.strftime('%Y-%m-%d')}"

    @property
    def previous_inspection(self):
        return self.asset.inspections.filter(
            inspection_date__lt=self.inspection_date
        ).order_by('-inspection_date', '-created_at').first() or self.asset.inspections.exclude(pk=self.pk).order_by('-inspection_date', '-created_at').first()

    @property
    def primary_evidence_image_url(self):
        if self.image:
            return self.image.url
        first_ev = self.evidence_records.first()
        if first_ev and first_ev.image:
            return first_ev.image.url
        return None


class InspectionEvidence(models.Model):
    inspection = models.ForeignKey(Inspection, on_delete=models.CASCADE, related_name='evidence_records')
    image = models.ImageField(upload_to='inspection_evidence/')
    area_component = models.CharField(max_length=150, blank=True, default='', help_text="e.g. North Wall, Dome Archway, West Pillar Base")
    observation = models.TextField(blank=True, default='', help_text="Physical observations for this evidence photo")
    captured_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"Evidence ({self.area_component or 'General'}) for {self.inspection.asset.name}"



class InspectionSymptom(models.Model):
    SYMPTOM_CHOICES = [
        ('STRUCTURAL_CRACK', 'Structural Cracks'),
        ('SURFACE_EROSION', 'Surface Erosion'),
        ('DISCOLORATION', 'Discoloration'),
        ('MOISTURE_DAMAGE', 'Moisture or Water Damage'),
        ('VEGETATION_GROWTH', 'Vegetation Growth'),
        ('BIOLOGICAL_GROWTH', 'Biological / Fungal Growth'),
        ('SURFACE_PEELING', 'Surface Peeling'),
        ('BROKEN_ELEMENTS', 'Broken Architectural Elements'),
        ('MISSING_SECTIONS', 'Missing Sections'),
        ('GENERAL_DETERIORATION', 'General Surface Deterioration'),
    ]

    SEVERITY_CHOICES = [
        ('Low', 'Low'),
        ('Moderate', 'Moderate'),
        ('High', 'High'),
        ('Critical', 'Critical'),
    ]

    inspection = models.ForeignKey(Inspection, on_delete=models.CASCADE, related_name='symptoms')
    symptom_type = models.CharField(max_length=100, choices=SYMPTOM_CHOICES)
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES)
    confidence_score = models.FloatField(default=0.85)
    explanation = models.TextField(blank=True, default='')
    bounding_box = models.JSONField(null=True, blank=True, help_text="Dict with x, y, width, height in %")

    def __str__(self):
        return f"{self.get_symptom_type_display()} ({self.severity}) - {self.inspection.asset.name}"


class InspectionRecommendation(models.Model):
    PRIORITY_CHOICES = [
        ('Low', 'Low'),
        ('Medium', 'Medium'),
        ('High', 'High'),
        ('Urgent', 'Urgent'),
    ]

    inspection = models.ForeignKey(Inspection, on_delete=models.CASCADE, related_name='recommendations')
    action_title = models.CharField(max_length=255)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='Medium')
    description = models.TextField()
    target_symptom = models.ForeignKey(
        InspectionSymptom,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='recommendations'
    )

    def __str__(self):
        return f"[{self.priority}] {self.action_title}"
