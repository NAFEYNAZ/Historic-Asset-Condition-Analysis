import io
from PIL import Image
from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from .models import HistoricAsset, Inspection, InspectionSymptom, InspectionRecommendation
from .analysis import (
    SimulatedImageAnalyzer,
    ConditionScorer,
    RecommendationEngine,
    InspectionComparator,
)


class HistoricAssetSystemTests(TestCase):
    def setUp(self):
        # Create test users
        self.user1 = User.objects.create_user(username='inspector1', password='Password123!')
        self.user2 = User.objects.create_user(username='inspector2', password='Password123!')

        self.client1 = Client()
        self.client1.login(username='inspector1', password='Password123!')

        self.client2 = Client()
        self.client2.login(username='inspector2', password='Password123!')

        # Create sample asset for user 1
        self.asset1 = HistoricAsset.objects.create(
            owner=self.user1,
            name='Ancient Temple of Hampi',
            asset_type='TEMPLE',
            location='Hampi, Karnataka, India',
            historical_period='14th Century Vijayanagara Era',
            description='Intricately carved stone temple complex exhibiting pillars and stone chariot.'
        )

        # Create valid image for testing via Pillow
        img = Image.new('RGB', (100, 100), color='red')
        img_byte_arr = io.BytesIO()
        img.save(img_byte_arr, format='JPEG')
        img_byte_arr.seek(0)

        self.test_image = SimpleUploadedFile(
            name='test_inspection.jpg',
            content=img_byte_arr.read(),
            content_type='image/jpeg'
        )

    def test_asset_creation_and_ownership(self):
        """Test asset creation and ensure multi-tenant user isolation."""
        self.assertEqual(self.asset1.owner, self.user1)
        self.assertEqual(HistoricAsset.objects.filter(owner=self.user1).count(), 1)
        self.assertEqual(HistoricAsset.objects.filter(owner=self.user2).count(), 0)

        # User 2 should get 404 when trying to view User 1's asset detail page
        response = self.client2.get(reverse('asset_detail', kwargs={'pk': self.asset1.pk}))
        self.assertEqual(response.status_code, 404)

    def test_condition_scoring_engine(self):
        """Test ConditionScorer rules and category assignments."""
        scorer = ConditionScorer()

        # Test Critical severity deduction
        symptoms_critical = [
            {'severity': 'Critical'},
            {'severity': 'Critical'},
            {'severity': 'High'}
        ]
        score, category = scorer.calculate_score(symptoms_critical)
        # 100 - (25 + 25 + 15) = 35 -> Poor
        self.assertEqual(score, 35)
        self.assertEqual(category, 'Poor')

        # Test Excellent score with minor low severity symptom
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
        
        # Must generate urgent preservation alert due to score <= 30
        titles = [r['action_title'] for r in recs]
        self.assertTrue(any('CRITICAL PRESERVATION ALERT' in t for t in titles))
        self.assertTrue(any('Structural Stabilization' in t for t in titles))

    def test_inspection_pipeline_and_persistence(self):
        """Test inspection upload view, automated analysis execution, and permanent record creation."""
        url = reverse('inspection_create', kwargs={'asset_pk': self.asset1.pk})
        response = self.client1.post(url, {
            'image': self.test_image,
            'observations': 'Field inspection observed severe cracks on eastern facade.',
            'additional_notes': 'Clear sunny weather, temperature 32C.'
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
            image=self.test_image,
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
            image=self.test_image,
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
