from django.contrib import admin
from .models import HistoricAsset, Inspection, InspectionEvidence, InspectionSymptom, InspectionRecommendation


class InspectionEvidenceInline(admin.TabularInline):
    model = InspectionEvidence
    extra = 0
    fields = ('image', 'area_component', 'observation', 'captured_at')


class InspectionSymptomInline(admin.TabularInline):
    model = InspectionSymptom
    extra = 0


class InspectionRecommendationInline(admin.TabularInline):
    model = InspectionRecommendation
    extra = 0


@admin.register(HistoricAsset)
class HistoricAssetAdmin(admin.ModelAdmin):
    list_display = ('name', 'asset_type', 'location', 'historical_period', 'owner', 'created_at')
    list_filter = ('asset_type', 'owner', 'created_at')
    search_fields = ('name', 'location', 'historical_period', 'description')


@admin.register(Inspection)
class InspectionAdmin(admin.ModelAdmin):
    list_display = ('asset', 'inspector', 'inspection_date', 'overall_condition_score', 'condition_category')
    list_filter = ('condition_category', 'inspection_date', 'inspector')
    search_fields = ('asset__name', 'observations', 'additional_notes')
    inlines = [InspectionEvidenceInline, InspectionSymptomInline, InspectionRecommendationInline]


@admin.register(InspectionEvidence)
class InspectionEvidenceAdmin(admin.ModelAdmin):
    list_display = ('inspection', 'area_component', 'captured_at', 'created_at')
    list_filter = ('captured_at',)
    search_fields = ('area_component', 'observation', 'inspection__asset__name')


@admin.register(InspectionSymptom)
class InspectionSymptomAdmin(admin.ModelAdmin):
    list_display = ('inspection', 'symptom_type', 'severity', 'confidence_score')
    list_filter = ('symptom_type', 'severity')


@admin.register(InspectionRecommendation)
class InspectionRecommendationAdmin(admin.ModelAdmin):
    list_display = ('action_title', 'inspection', 'priority', 'target_symptom')
    list_filter = ('priority',)
