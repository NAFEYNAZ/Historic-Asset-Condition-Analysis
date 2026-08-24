from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Avg, Q, Count
from django.http import Http404
from django.utils import timezone

from .models import HistoricAsset, Inspection, InspectionSymptom, InspectionRecommendation
from .forms import UserRegistrationForm, AssetForm, InspectionForm, AssetSearchForm
from .analysis import (
    SimulatedImageAnalyzer,
    ConditionScorer,
    RecommendationEngine,
    InspectionComparator,
)


def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"Welcome to Historic Asset Analysis, {user.username}!")
            return redirect('dashboard')
        else:
            messages.error(request, "Registration failed. Please correct the errors below.")
    else:
        form = UserRegistrationForm()

    return render(request, 'auth/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            user = authenticate(username=username, password=password)
            if user is not None:
                login(request, user)
                messages.success(request, f"Welcome back, {username}!")
                next_url = request.GET.get('next', 'dashboard')
                return redirect(next_url)
            else:
                messages.error(request, "Invalid username or password.")
        else:
            messages.error(request, "Invalid login credentials.")
    else:
        form = AuthenticationForm()

    return render(request, 'auth/login.html', {'form': form})


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect('login')


@login_required
def dashboard_view(request):
    user_assets = HistoricAsset.objects.filter(owner=request.user)
    total_assets = user_assets.count()
    
    inspections_qs = Inspection.objects.filter(asset__owner=request.user)
    total_inspections = inspections_qs.count()

    # Asset condition distribution
    condition_counts = {
        'Critical': 0,
        'Poor': 0,
        'Moderate': 0,
        'Good': 0,
        'Excellent': 0,
        'Uninspected': 0
    }

    scores = []
    critical_assets = []
    attention_assets = []
    recently_deteriorating = []

    for asset in user_assets:
        cat = asset.current_condition_category
        condition_counts[cat] = condition_counts.get(cat, 0) + 1

        if cat == 'Critical':
            critical_assets.append(asset)
        if cat in ['Critical', 'Poor']:
            attention_assets.append(asset)

        latest_insp = asset.latest_inspection
        if latest_insp:
            scores.append(latest_insp.overall_condition_score)
            
            # Check deterioration across latest 2 inspections
            all_insps = list(asset.inspections.order_by('-inspection_date', '-created_at')[:2])
            if len(all_insps) >= 2:
                latest = all_insps[0]
                prev = all_insps[1]
                if latest.overall_condition_score < prev.overall_condition_score:
                    drop = prev.overall_condition_score - latest.overall_condition_score
                    recently_deteriorating.append({
                        'asset': asset,
                        'latest': latest,
                        'prev': prev,
                        'drop': drop
                    })

    avg_score = round(sum(scores) / len(scores), 1) if scores else None

    recently_inspected = inspections_qs.select_related('asset').order_by('-inspection_date', '-created_at')[:5]

    context = {
        'total_assets': total_assets,
        'total_inspections': total_inspections,
        'critical_count': len(critical_assets),
        'attention_count': len(attention_assets),
        'average_score': avg_score,
        'recently_inspected': recently_inspected,
        'recently_deteriorating': recently_deteriorating,
        'condition_counts': condition_counts,
    }
    return render(request, 'dashboard.html', context)


@login_required
def asset_list(request):
    search_form = AssetSearchForm(request.GET)
    assets = HistoricAsset.objects.filter(owner=request.user)

    if search_form.is_valid():
        query = search_form.cleaned_data.get('query')
        asset_type = search_form.cleaned_data.get('asset_type')
        condition = search_form.cleaned_data.get('condition')

        if query:
            assets = assets.filter(
                Q(name__icontains=query) |
                Q(location__icontains=query) |
                Q(historical_period__icontains=query) |
                Q(description__icontains=query)
            )

        if asset_type:
            assets = assets.filter(asset_type=asset_type)

        if condition:
            # Filter assets by condition category of latest inspection
            filtered_pks = []
            for asset in assets:
                if asset.current_condition_category == condition:
                    filtered_pks.append(asset.pk)
            assets = assets.filter(pk__in=filtered_pks)

    return render(request, 'assets/asset_list.html', {
        'assets': assets,
        'search_form': search_form
    })


@login_required
def asset_create(request):
    if request.method == 'POST':
        form = AssetForm(request.POST, request.FILES)
        if form.is_valid():
            asset = form.save(commit=False)
            asset.owner = request.user
            asset.save()
            messages.success(request, f"Historic asset '{asset.name}' created successfully!")
            return redirect('asset_detail', pk=asset.pk)
        else:
            messages.error(request, "Error creating asset. Please review the form entries.")
    else:
        form = AssetForm()

    return render(request, 'assets/asset_form.html', {'form': form, 'title': 'Add New Historic Asset'})


@login_required
def asset_detail(request, pk):
    asset = get_object_or_404(HistoricAsset, pk=pk, owner=request.user)
    inspections = asset.inspections.all().order_by('-inspection_date', '-created_at')
    latest = asset.latest_inspection

    # Prepare chart data for condition score timeline
    trend_labels = []
    trend_scores = []
    for insp in reversed(list(inspections)):
        trend_labels.append(insp.inspection_date.strftime('%Y-%m-%d'))
        trend_scores.append(insp.overall_condition_score)

    return render(request, 'assets/asset_detail.html', {
        'asset': asset,
        'inspections': inspections,
        'latest_inspection': latest,
        'trend_labels': trend_labels,
        'trend_scores': trend_scores,
    })


@login_required
def asset_edit(request, pk):
    asset = get_object_or_404(HistoricAsset, pk=pk, owner=request.user)

    if request.method == 'POST':
        form = AssetForm(request.POST, request.FILES, instance=asset)
        if form.is_valid():
            form.save()
            messages.success(request, f"Asset '{asset.name}' updated successfully.")
            return redirect('asset_detail', pk=asset.pk)
        else:
            messages.error(request, "Error updating asset. Please check the form errors.")
    else:
        form = AssetForm(instance=asset)

    return render(request, 'assets/asset_form.html', {'form': form, 'asset': asset, 'title': f'Edit {asset.name}'})


@login_required
def asset_delete(request, pk):
    asset = get_object_or_404(HistoricAsset, pk=pk, owner=request.user)
    if request.method == 'POST':
        asset_name = asset.name
        asset.delete()
        messages.success(request, f"Asset '{asset_name}' deleted successfully.")
        return redirect('asset_list')

    return render(request, 'assets/asset_confirm_delete.html', {'asset': asset})


@login_required
def inspection_create(request, asset_pk):
    asset = get_object_or_404(HistoricAsset, pk=asset_pk, owner=request.user)

    if request.method == 'POST':
        form = InspectionForm(request.POST, request.FILES)
        if form.is_valid():
            inspection = form.save(commit=False)
            inspection.asset = asset
            inspection.inspector = request.user
            inspection.save()  # Saves image file to disk

            # Validate uploaded file type
            allowed_extensions = ['.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tiff']
            ext = inspection.image.name.lower()
            if not any(ext.endswith(e) for e in allowed_extensions):
                inspection.delete()
                messages.error(request, "Unsupported image format. Please upload JPG, PNG, or WEBP.")
                return render(request, 'inspections/inspection_form.html', {'form': form, 'asset': asset})

            # Execute Modular Analysis Pipeline
            try:
                analyzer = SimulatedImageAnalyzer()
                detected_symptoms = analyzer.analyze_image(inspection.image.path, asset.asset_type)

                scorer = ConditionScorer()
                score, category = scorer.calculate_score(detected_symptoms)

                inspection.overall_condition_score = score
                inspection.condition_category = category
                inspection.save()

                # Save Detected Symptoms
                symptom_objs = []
                for sym_data in detected_symptoms:
                    sym_obj = InspectionSymptom.objects.create(
                        inspection=inspection,
                        symptom_type=sym_data['symptom_type'],
                        severity=sym_data['severity'],
                        confidence_score=sym_data['confidence_score'],
                        explanation=sym_data['explanation'],
                        bounding_box=sym_data.get('bounding_box')
                    )
                    symptom_objs.append(sym_obj)

                # Generate Recommendations
                recommender = RecommendationEngine()
                recs_data = recommender.generate_recommendations(detected_symptoms, score, asset.asset_type)

                for rec in recs_data:
                    # Find target symptom object if matched
                    target_sym = None
                    if rec['target_symptom_type']:
                        for s in symptom_objs:
                            if s.symptom_type == rec['target_symptom_type']:
                                target_sym = s
                                break

                    InspectionRecommendation.objects.create(
                        inspection=inspection,
                        action_title=rec['action_title'],
                        priority=rec['priority'],
                        description=rec['description'],
                        target_symptom=target_sym
                    )

                messages.success(request, f"Inspection completed! Condition score: {score} ({category}).")
                return redirect('inspection_detail', pk=inspection.pk)

            except Exception as e:
                inspection.delete()
                messages.error(request, f"Error processing condition analysis: {str(e)}")
                return render(request, 'inspections/inspection_form.html', {'form': form, 'asset': asset})
        else:
            messages.error(request, "Failed to initiate inspection. Please check uploaded image.")
    else:
        form = InspectionForm()

    return render(request, 'inspections/inspection_form.html', {'form': form, 'asset': asset})


@login_required
def inspection_detail(request, pk):
    inspection = get_object_or_404(Inspection, pk=pk, asset__owner=request.user)
    symptoms = inspection.symptoms.all()
    recommendations = inspection.recommendations.all()
    previous_inspection = inspection.previous_inspection

    comparison_data = None
    if previous_inspection:
        comparison_data = InspectionComparator.compare(previous_inspection, inspection)

    return render(request, 'inspections/inspection_detail.html', {
        'inspection': inspection,
        'symptoms': symptoms,
        'recommendations': recommendations,
        'previous_inspection': previous_inspection,
        'comparison': comparison_data
    })


@login_required
def inspection_compare(request, pk1, pk2):
    insp1 = get_object_or_404(Inspection, pk=pk1, asset__owner=request.user)
    insp2 = get_object_or_404(Inspection, pk=pk2, asset__owner=request.user)

    # Order chronologically
    if insp1.inspection_date <= insp2.inspection_date:
        old_insp, new_insp = insp1, insp2
    else:
        old_insp, new_insp = insp2, insp1

    comparison = InspectionComparator.compare(old_insp, new_insp)

    return render(request, 'inspections/inspection_compare.html', {
        'old_inspection': old_insp,
        'new_inspection': new_insp,
        'comparison': comparison,
        'asset': old_insp.asset
    })
