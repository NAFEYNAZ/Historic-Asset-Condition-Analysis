from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.utils import timezone

from .models import HistoricAsset, Inspection, InspectionEvidence, InspectionSymptom, InspectionRecommendation
from .forms import (
    UserRegistrationForm,
    AssetForm,
    InspectionForm,
    InspectionEvidenceForm,
    AssetSearchForm,
)
from .analysis import (
    SimulatedImageAnalyzer,
    ConditionScorer,
    RecommendationEngine,
    InspectionComparator,
)


# ──────────────────────────────────────────────────────────────
# Auth Views
# ──────────────────────────────────────────────────────────────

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


# ──────────────────────────────────────────────────────────────
# Dashboard View
# ──────────────────────────────────────────────────────────────

@login_required
def dashboard_view(request):
    user_assets = HistoricAsset.objects.filter(owner=request.user)
    total_assets = user_assets.count()

    inspections_qs = Inspection.objects.filter(asset__owner=request.user)
    total_inspections = inspections_qs.count()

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


# ──────────────────────────────────────────────────────────────
# Historic Asset Views
# ──────────────────────────────────────────────────────────────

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

    # Annotate each inspection with its evidence count for the timeline
    inspections_with_evidence = []
    for insp in inspections:
        inspections_with_evidence.append({
            'inspection': insp,
            'evidence_count': insp.evidence_records.count(),
        })

    return render(request, 'assets/asset_detail.html', {
        'asset': asset,
        'inspections': inspections,
        'inspections_with_evidence': inspections_with_evidence,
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


# ──────────────────────────────────────────────────────────────
# Inspection Views
# ──────────────────────────────────────────────────────────────

@login_required
def inspection_create(request, asset_pk):
    """
    Creates an Inspection record with one or more InspectionEvidence images.

    Security:
      - Asset ownership enforced via get_object_or_404 with owner=request.user.
      - Inspector is bound to request.user server-side; the form cannot override this.
      - Each evidence image is validated server-side (format + 5 MB size) via Pillow.

    POST data:
      - Inspection metadata fields (inspection_date, observations, additional_notes)
      - Multiple evidence images submitted as files named 'evidence_image_N'
        with corresponding 'evidence_area_N', 'evidence_observation_N', 'evidence_captured_at_N'
    """
    asset = get_object_or_404(HistoricAsset, pk=asset_pk, owner=request.user)

    if request.method == 'POST':
        inspection_form = InspectionForm(request.POST)

        # Collect all evidence entries from POST data
        evidence_forms = []
        i = 0
        while f'evidence_image_{i}' in request.FILES:
            ef = InspectionEvidenceForm(
                data={
                    'area_component': request.POST.get(f'evidence_area_{i}', ''),
                    'observation': request.POST.get(f'evidence_observation_{i}', ''),
                    'captured_at': request.POST.get(f'evidence_captured_at_{i}', ''),
                },
                files={'image': request.FILES[f'evidence_image_{i}']},
                # No prefix: we manually extract fields from POST by index, so Django
                # must NOT rewrite the files key from 'image' to '{i}-image'.
            )
            evidence_forms.append(ef)
            i += 1

        inspection_form_valid = inspection_form.is_valid()
        evidence_forms_valid = all(ef.is_valid() for ef in evidence_forms)

        if inspection_form_valid and evidence_forms_valid:
            # Save the Inspection record — bind inspector and asset server-side
            inspection = inspection_form.save(commit=False)
            inspection.asset = asset
            inspection.inspector = request.user
            inspection.save()

            # Save each validated evidence record
            for ef in evidence_forms:
                ev_image = ef.cleaned_data['image']
                area = ef.cleaned_data.get('area_component', '')
                obs = ef.cleaned_data.get('observation', '')
                cap = ef.cleaned_data.get('captured_at') or timezone.now()

                InspectionEvidence.objects.create(
                    inspection=inspection,
                    image=ev_image,
                    area_component=area,
                    observation=obs,
                    captured_at=cap,
                )

            # ── Simulated Analysis Pipeline (Phase 3 carry-over) ─────────────────
            # NOTE: This uses the SimulatedImageAnalyzer which is explicitly labeled
            # as a simulation. It will be replaced in Phase 10 (AI/CV). It requires
            # at least one evidence image to operate; if none provided, score defaults.
            primary_evidence = inspection.evidence_records.first()
            if primary_evidence:
                try:
                    analyzer = SimulatedImageAnalyzer()
                    detected_symptoms = analyzer.analyze_image(
                        primary_evidence.image.path, asset.asset_type
                    )

                    scorer = ConditionScorer()
                    score, category = scorer.calculate_score(detected_symptoms)

                    inspection.overall_condition_score = score
                    inspection.condition_category = category
                    inspection.save()

                    symptom_objs = []
                    for sym_data in detected_symptoms:
                        sym_obj = InspectionSymptom.objects.create(
                            inspection=inspection,
                            symptom_type=sym_data['symptom_type'],
                            severity=sym_data['severity'],
                            confidence_score=sym_data['confidence_score'],
                            explanation=sym_data['explanation'],
                            bounding_box=sym_data.get('bounding_box'),
                        )
                        symptom_objs.append(sym_obj)

                    recommender = RecommendationEngine()
                    recs_data = recommender.generate_recommendations(
                        detected_symptoms, score, asset.asset_type
                    )

                    for rec in recs_data:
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
                            target_symptom=target_sym,
                        )

                    messages.success(
                        request,
                        f"Inspection recorded with {len(evidence_forms)} evidence image(s). "
                        f"Simulated condition score: {score} ({category})."
                    )

                except Exception as e:
                    # Analysis failure is non-fatal: inspection + evidence are preserved
                    messages.warning(
                        request,
                        f"Inspection and evidence saved. Simulated analysis could not run: {e}"
                    )
            else:
                messages.success(
                    request,
                    "Inspection recorded. Add evidence images to enable condition analysis."
                )

            return redirect('inspection_detail', pk=inspection.pk)

        else:
            # Form validation failed — surface errors to the user
            if not inspection_form_valid:
                messages.error(request, "Please correct the inspection form errors below.")
            if not evidence_forms_valid:
                messages.error(request, "One or more evidence images failed validation. Check errors below.")

    else:
        inspection_form = InspectionForm(initial={'inspection_date': timezone.now().strftime('%Y-%m-%dT%H:%M')})
        evidence_forms = []

    return render(request, 'inspections/inspection_form.html', {
        'inspection_form': inspection_form,
        'evidence_forms': evidence_forms,
        'asset': asset,
    })


@login_required
def inspection_detail(request, pk):
    inspection = get_object_or_404(Inspection, pk=pk, asset__owner=request.user)
    evidence_records = inspection.evidence_records.all()
    symptoms = inspection.symptoms.all()
    recommendations = inspection.recommendations.all()
    previous_inspection = inspection.previous_inspection

    comparison_data = None
    if previous_inspection:
        comparison_data = InspectionComparator.compare(previous_inspection, inspection)

    return render(request, 'inspections/inspection_detail.html', {
        'inspection': inspection,
        'evidence_records': evidence_records,
        'symptoms': symptoms,
        'recommendations': recommendations,
        'previous_inspection': previous_inspection,
        'comparison': comparison_data,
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
        'asset': old_insp.asset,
    })
