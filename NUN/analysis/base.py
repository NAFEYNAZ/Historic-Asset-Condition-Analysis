from abc import ABC, abstractmethod
from typing import List, Dict, Any, Tuple


class BaseImageAnalyzer(ABC):
    """
    Abstract base class for historic asset image analysis.
    Implementations can be simulated detectors or deep learning vision models.
    """

    @abstractmethod
    def analyze_image(self, image_path: str, asset_type: str = '') -> List[Dict[str, Any]]:
        """
        Processes an image and returns a list of detected symptoms.
        Each symptom dict should contain:
          - 'symptom_type': str (e.g. 'STRUCTURAL_CRACK')
          - 'severity': str ('Low', 'Moderate', 'High', 'Critical')
          - 'confidence_score': float (0.0 to 1.0)
          - 'explanation': str
          - 'bounding_box': dict (optional x, y, width, height in %)
        """
        pass


class BaseConditionScorer(ABC):
    """
    Abstract base class for condition scoring.
    """

    @abstractmethod
    def calculate_score(self, symptoms: List[Dict[str, Any]]) -> Tuple[int, str]:
        """
        Returns (overall_score, condition_category).
        score: int (0 to 100)
        category: str ('Critical', 'Poor', 'Moderate', 'Good', 'Excellent')
        """
        pass


class BaseRecommendationEngine(ABC):
    """
    Abstract base class for recommendation generation.
    """

    @abstractmethod
    def generate_recommendations(
        self,
        symptoms: List[Dict[str, Any]],
        overall_score: int,
        asset_type: str = ''
    ) -> List[Dict[str, Any]]:
        """
        Returns a list of recommendation dicts:
          - 'action_title': str
          - 'priority': str ('Low', 'Medium', 'High', 'Urgent')
          - 'description': str
          - 'target_symptom_type': str or None
        """
        pass
