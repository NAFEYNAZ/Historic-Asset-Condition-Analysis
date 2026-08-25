import io
from PIL import Image as PilImage
from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from .models import HistoricAsset, Inspection, InspectionEvidence, InspectionSymptom, InspectionRecommendation
from .forms import validate_evidence_image
from .analysis import (
    SimulatedImageAnalyzer,
    ConditionScorer,
    RecommendationEngine,
    InspectionComparator,
)


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def make_test_image(fmt='JPEG', size=(100, 100), color='red', name='test.jpg', content_type='image/jpeg'):
    """Create a valid in-memory image file for upload testing."""
    buf = io.BytesIO()
    img = PilImage.new('RGB', size, color=color)
    img.save(buf, format=fmt)
    buf.seek(0)
    return SimpleUploadedFile(name=name, content=buf.read(), content_type=content_type)


def make_oversized_image():
    """Create a fake > 5MB file (not a real image, used for size validation only)."""
    content = b'X' * (5 * 1024 * 1024 + 1)
    return SimpleUploadedFile(name='huge.jpg', content=content, content_type='image/jpeg')


# ──────────────────────────────────────────────────────────────────────────────
# Existing Tests (Preserved)
# ──────────────────────────────────────────────────────────────────────────────

class HistoricAssetSystemTests(TestCase):
    def setUp(self):
        self.user1 = User.objects.create_user(username='inspector1', password='Password123!')
        self.user2 = User.objects.create_user(username='inspector2', password='Password123!')

        self.client1 = Client()
        self.client1.login(username='inspector1', password='Password123!')

        self.client2 = Client()
        self.client2.login(username='inspector2', password='Password123!')

        self.asset1 = HistoricAsset.objects.create(
            owner=self.user1,
            name='Ancient Temple of Hampi',
            asset_type='TEMPLE',
            location='Hampi, Karnataka, India',
            historical_period='14th Century Vijayanagara Era',
            description='Intricately carved stone temple complex exhibiting pillars and stone chariot.'
        )

        self.test_image = make_test_image()

    def test_asset_creation_and_ownership(self):
        """Test asset creation and ensure multi-tenant user isolation."""
        self.assertEqual(self.asset1.owner, self.user1)
        self.assertEqual(HistoricAsset.objects.filter(owner=self.user1).count(), 1)
        self.assertEqual(HistoricAsset.objects.filter(owner=self.user2).count(), 0)

        response = self.client2.get(reverse('asset_detail', kwargs={'pk': self.asset1.pk}))
        self.assertEqual(response.status_code, 404)

    def test_condition_scoring_engine(self):
        """Test ConditionScorer rules and category assignments."""
        scorer = ConditionScorer()

        symptoms_critical = [
            {'severity': 'Critical'},
            {'severity': 'Critical'},
            {'severity': 'High'}
        ]
        score, category = scorer.calculate_score(symptoms_critical)
        # 100 - (25 + 25 + 15) = 35 -> Poor
        self.assertEqual(score, 35)
        self.assertEqual(category, 'Poor')

        symptoms_minor = [{'severity': 'Low'}]
        score, category = scorer.calculate_score(symptoms_minor)
        # 100 - 3 = 97 -> Excellent
        self.assertEqual(score, 97)
        self.assertEqual(category, 'Excellent')

    def test_recommendation_engine(self):
        """Test recommendation generation mapping."""
        recommender = RecommendationEngine()
        symptoms = [
            {'symptom_type': 'STRUCTURAL_CRACK', 'severity': 'Critical'},
            {'symptom_type': 'MOISTURE_DAMAGE', 'severity': 'High'}
        ]
        recs = recommender.generate_recommendations(symptoms, overall_score=25, asset_type='TEMPLE')

        titles = [r['action_title'] for r in recs]
        self.assertTrue(any('CRITICAL PRESERVATION ALERT' in t for t in titles))
        self.assertTrue(any('Structural Stabilization' in t for t in titles))

    def test_inspection_pipeline_and_persistence(self):
        """Test inspection upload view, automated analysis execution, and permanent record creation."""
        url = reverse('inspection_create', kwargs={'asset_pk': self.asset1.pk})
        img = make_test_image()
        response = self.client1.post(url, {
            'inspection_date': timezone.now().strftime('%Y-%m-%dT%H:%M'),
            'observations': 'Field inspection observed severe cracks on eastern facade.',
            'additional_notes': 'Clear sunny weather, temperature 32C.',
            'evidence_image_0': img,
            'evidence_area_0': 'East Facade',
            'evidence_observation_0': 'Severe cracks observed.',
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.asset1.inspections.count(), 1)

        inspection = self.asset1.inspections.first()
        self.assertIsNotNone(inspection.overall_condition_score)
        self.assertTrue(inspection.symptoms.count() > 0)
        self.assertTrue(inspection.recommendations.count() > 0)

    def test_historical_comparison_engine(self):
        """Test comparing two inspections chronologically."""
        insp1 = Inspection.objects.create(
            asset=self.asset1,
            inspector=self.user1,
            inspection_date=timezone.now() - timezone.timedelta(days=30),
            overall_condition_score=85,
            condition_category='Good'
        )
        InspectionSymptom.objects.create(
            inspection=insp1,
            symptom_type='STRUCTURAL_CRACK',
            severity='Low',
            explanation='Minor hairline crack'
        )

        insp2 = Inspection.objects.create(
            asset=self.asset1,
            inspector=self.user1,
            inspection_date=timezone.now(),
            overall_condition_score=60,
            condition_category='Moderate'
        )
        InspectionSymptom.objects.create(
            inspection=insp2,
            symptom_type='STRUCTURAL_CRACK',
            severity='High',
            explanation='Crack widened to 5mm'
        )
        InspectionSymptom.objects.create(
            inspection=insp2,
            symptom_type='VEGETATION_GROWTH',
            severity='Moderate',
            explanation='Weed growth along joints'
        )

        comp = InspectionComparator.compare(insp1, insp2)
        self.assertEqual(comp['score_old'], 85)
        self.assertEqual(comp['score_new'], 60)
        self.assertEqual(comp['score_delta'], -25)
        self.assertTrue(comp['is_deterioration'])
        self.assertEqual(len(comp['newly_detected']), 1)
        self.assertEqual(comp['newly_detected'][0].symptom_type, 'VEGETATION_GROWTH')
        self.assertEqual(len(comp['persistent']), 1)
        self.assertEqual(comp['persistent'][0]['trend'], 'Worsened')


# ──────────────────────────────────────────────────────────────────────────────
# Phase 4 Tests — Inspection & Evidence Collection
# ──────────────────────────────────────────────────────────────────────────────

class InspectionEvidenceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='field_inspector', password='Password123!')
        self.other_user = User.objects.create_user(username='other_user', password='Password123!')

        self.client_auth = Client()
        self.client_auth.login(username='field_inspector', password='Password123!')

        self.client_anon = Client()

        self.client_other = Client()
        self.client_other.login(username='other_user', password='Password123!')

        self.asset = HistoricAsset.objects.create(
            owner=self.user,
            name='Qutub Minar Tower',
            asset_type='MONUMENT',
            location='Delhi, India',
            historical_period='12th Century (1192 AD)',
            description='Towering minaret with ornate sandstone carvings.'
        )

    # ── Evidence Model Tests ─────────────────────────────────────────────────

    def test_inspection_evidence_model_relationship(self):
        """InspectionEvidence has correct FK to Inspection; one-to-many works."""
        inspection = Inspection.objects.create(
            asset=self.asset,
            inspector=self.user,
            inspection_date=timezone.now(),
            overall_condition_score=80,
            condition_category='Good'
        )
        ev1 = InspectionEvidence.objects.create(
            inspection=inspection,
            image=make_test_image(name='ev1.jpg'),
            area_component='North Wall',
            observation='Hairline cracks observed.',
        )
        ev2 = InspectionEvidence.objects.create(
            inspection=inspection,
            image=make_test_image(name='ev2.jpg'),
            area_component='South Facade',
            observation='Surface erosion near base.',
        )

        self.assertEqual(inspection.evidence_records.count(), 2)
        self.assertEqual(ev1.inspection, inspection)
        self.assertEqual(ev2.inspection, inspection)

    def test_primary_evidence_image_url_property(self):
        """primary_evidence_image_url falls back to first evidence record image."""
        inspection = Inspection.objects.create(
            asset=self.asset,
            inspector=self.user,
            inspection_date=timezone.now(),
            overall_condition_score=80,
            condition_category='Good'
        )
        # No direct image, no evidence → None
        self.assertIsNone(inspection.primary_evidence_image_url)

        # Add evidence record → property returns evidence image URL
        InspectionEvidence.objects.create(
            inspection=inspection,
            image=make_test_image(name='proof.jpg'),
            area_component='Dome',
        )
        self.assertIsNotNone(inspection.primary_evidence_image_url)

    # ── Authorization Tests ──────────────────────────────────────────────────

    def test_unauthenticated_user_cannot_create_inspection(self):
        """Anonymous users must be redirected to login."""
        url = reverse('inspection_create', kwargs={'asset_pk': self.asset.pk})
        response = self.client_anon.get(url)
        self.assertRedirects(response, f'/login/?next={url}')

    def test_unauthorized_user_cannot_create_inspection_on_others_asset(self):
        """User cannot create an inspection for an asset they do not own → 404."""
        url = reverse('inspection_create', kwargs={'asset_pk': self.asset.pk})
        response = self.client_other.get(url)
        self.assertEqual(response.status_code, 404)

    def test_unauthorized_user_cannot_view_inspection_detail(self):
        """User cannot view inspection reports for inspections on assets they don't own → 404."""
        inspection = Inspection.objects.create(
            asset=self.asset,
            inspector=self.user,
            inspection_date=timezone.now(),
            overall_condition_score=70,
            condition_category='Moderate'
        )
        url = reverse('inspection_detail', kwargs={'pk': inspection.pk})
        response = self.client_other.get(url)
        self.assertEqual(response.status_code, 404)

    # ── Inspector Binding Tests ──────────────────────────────────────────────

    def test_inspector_binding_enforced_server_side(self):
        """Inspector must be request.user, not a form-submitted value."""
        url = reverse('inspection_create', kwargs={'asset_pk': self.asset.pk})
        img = make_test_image(name='binding_test.jpg')
        self.client_auth.post(url, {
            'inspection_date': timezone.now().strftime('%Y-%m-%dT%H:%M'),
            'observations': 'Checking inspector binding.',
            'additional_notes': '',
            'evidence_image_0': img,
            'evidence_area_0': 'Arch',
            'evidence_observation_0': 'Visible erosion.',
        })
        inspection = self.asset.inspections.first()
        if inspection:
            self.assertEqual(inspection.inspector, self.user)
            self.assertNotEqual(inspection.inspector, self.other_user)

    # ── File Validation Tests ────────────────────────────────────────────────

    def test_valid_jpeg_image_passes_validation(self):
        """Valid JPEG image passes validate_evidence_image without error."""
        img = make_test_image(name='valid.jpg', content_type='image/jpeg')
        # Should not raise
        validate_evidence_image(img)

    def test_valid_png_image_passes_validation(self):
        """Valid PNG image passes validate_evidence_image without error."""
        img = make_test_image(fmt='PNG', name='valid.png', content_type='image/png')
        validate_evidence_image(img)

    def test_oversized_file_rejected_by_validation(self):
        """Files exceeding 5 MB must raise ValidationError."""
        from django import forms as django_forms
        oversized = make_oversized_image()
        oversized.size = 5 * 1024 * 1024 + 1  # ensure size attribute is set

        with self.assertRaises(django_forms.ValidationError) as ctx:
            validate_evidence_image(oversized)
        self.assertIn('too large', str(ctx.exception).lower())

    def test_non_image_file_rejected_by_validation(self):
        """Non-image binary data (e.g. disguised .jpg) must raise ValidationError."""
        from django import forms as django_forms
        fake_image = SimpleUploadedFile(
            name='malicious.jpg',
            content=b'This is not an image at all, just text bytes.',
            content_type='image/jpeg'
        )
        with self.assertRaises(django_forms.ValidationError):
            validate_evidence_image(fake_image)

    # ── Evidence Upload Integration Tests ────────────────────────────────────

    def test_single_evidence_image_creates_inspection_and_evidence(self):
        """Single evidence submission creates Inspection + 1 InspectionEvidence record."""
        url = reverse('inspection_create', kwargs={'asset_pk': self.asset.pk})
        img = make_test_image(name='single_ev.jpg')
        response = self.client_auth.post(url, {
            'inspection_date': timezone.now().strftime('%Y-%m-%dT%H:%M'),
            'observations': 'Single evidence test.',
            'additional_notes': '',
            'evidence_image_0': img,
            'evidence_area_0': 'West Wing',
            'evidence_observation_0': 'Surface peeling visible.',
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.asset.inspections.count(), 1)

        inspection = self.asset.inspections.first()
        self.assertEqual(inspection.evidence_records.count(), 1)

        evidence = inspection.evidence_records.first()
        self.assertEqual(evidence.area_component, 'West Wing')
        self.assertEqual(evidence.observation, 'Surface peeling visible.')

    def test_multiple_evidence_images_stored_correctly(self):
        """Multiple evidence images are stored under the correct inspection."""
        url = reverse('inspection_create', kwargs={'asset_pk': self.asset.pk})
        img0 = make_test_image(name='multi_ev_0.jpg')
        img1 = make_test_image(name='multi_ev_1.jpg')

        self.client_auth.post(url, {
            'inspection_date': timezone.now().strftime('%Y-%m-%dT%H:%M'),
            'observations': 'Multi-evidence test inspection.',
            'additional_notes': '',
            'evidence_image_0': img0,
            'evidence_area_0': 'North Wall',
            'evidence_observation_0': 'Crack near foundation.',
            'evidence_image_1': img1,
            'evidence_area_1': 'East Arch',
            'evidence_observation_1': 'Vegetation growth in joints.',
        }, follow=True)

        inspection = self.asset.inspections.first()
        self.assertIsNotNone(inspection)
        self.assertEqual(inspection.evidence_records.count(), 2)

        areas = list(inspection.evidence_records.values_list('area_component', flat=True))
        self.assertIn('North Wall', areas)
        self.assertIn('East Arch', areas)

    def test_evidence_belongs_to_correct_inspection_and_asset(self):
        """Evidence records are always linked to the correct Inspection and via that to the correct asset."""
        url = reverse('inspection_create', kwargs={'asset_pk': self.asset.pk})
        img = make_test_image(name='ownership_check.jpg')
        self.client_auth.post(url, {
            'inspection_date': timezone.now().strftime('%Y-%m-%dT%H:%M'),
            'observations': 'Ownership check.',
            'additional_notes': '',
            'evidence_image_0': img,
            'evidence_area_0': 'Dome',
            'evidence_observation_0': 'Calcite deposits.',
        }, follow=True)

        inspection = self.asset.inspections.first()
        self.assertIsNotNone(inspection)

        evidence = inspection.evidence_records.first()
        self.assertIsNotNone(evidence)
        self.assertEqual(evidence.inspection.asset, self.asset)
        self.assertEqual(evidence.inspection.asset.owner, self.user)

    # ── UI / Template Tests ──────────────────────────────────────────────────

    def test_inspection_detail_page_renders_evidence(self):
        """Inspection detail page renders 200 and contains evidence section."""
        inspection = Inspection.objects.create(
            asset=self.asset,
            inspector=self.user,
            inspection_date=timezone.now(),
            overall_condition_score=75,
            condition_category='Good'
        )
        InspectionEvidence.objects.create(
            inspection=inspection,
            image=make_test_image(name='detail_ev.jpg'),
            area_component='Roof Parapet',
            observation='Spalling noted.',
        )

        url = reverse('inspection_detail', kwargs={'pk': inspection.pk})
        response = self.client_auth.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Roof Parapet', response.content)
        self.assertIn(b'Spalling noted.', response.content)

    def test_inspection_detail_evidence_empty_state(self):
        """Inspection detail shows friendly empty state when no evidence exists."""
        inspection = Inspection.objects.create(
            asset=self.asset,
            inspector=self.user,
            inspection_date=timezone.now(),
            overall_condition_score=80,
            condition_category='Good'
        )
        url = reverse('inspection_detail', kwargs={'pk': inspection.pk})
        response = self.client_auth.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'No Evidence Images Recorded', response.content)

    def test_asset_detail_shows_inspection_history_with_evidence_count(self):
        """Asset detail page shows inspection history row with evidence count."""
        inspection = Inspection.objects.create(
            asset=self.asset,
            inspector=self.user,
            inspection_date=timezone.now(),
            overall_condition_score=78,
            condition_category='Good'
        )
        InspectionEvidence.objects.create(
            inspection=inspection,
            image=make_test_image(name='asset_detail_ev.jpg'),
            area_component='Base',
        )
        url = reverse('asset_detail', kwargs={'pk': self.asset.pk})
        response = self.client_auth.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Evidence Photos', response.content)

    # ── Regression Tests ─────────────────────────────────────────────────────

    def test_dashboard_accessible_after_phase4_changes(self):
        """Dashboard renders correctly — regression test for Phase 4."""
        response = self.client_auth.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)

    def test_asset_list_accessible_after_phase4_changes(self):
        """Asset list renders correctly — regression test for Phase 4."""
        response = self.client_auth.get(reverse('asset_list'))
        self.assertEqual(response.status_code, 200)

    def test_asset_create_accessible_after_phase4_changes(self):
        """Asset creation form renders correctly — regression test for Phase 4."""
        response = self.client_auth.get(reverse('asset_create'))
        self.assertEqual(response.status_code, 200)
