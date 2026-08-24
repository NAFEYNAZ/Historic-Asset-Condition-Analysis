from typing import List, Dict, Any, Tuple
from .base import BaseConditionScorer


class ConditionScorer(BaseConditionScorer):
    """
    Configurable Condition Scoring Engine.
    Deducts weighted points based on detected symptoms and their severity levels.
    """

    SEVERITY_DEDUCTIONS = {
        'Critical': 25,
        'High': 15,
        'Moderate': 8,
        'Low': 3,
    }

    SCORE_RANGES = [
        (0, 30, 'Critical'),
        (31, 50, 'Poor'),
        (51, 70, 'Moderate'),
        (71, 85, 'Good'),
        (86, 100, 'Excellent'),
    ]

    def calculate_score(self, symptoms: List[Dict[str, Any]]) -> Tuple[int, str]:
        base_score = 100
        total_deduction = 0

        for symptom in symptoms:
            severity = symptom.get('severity', 'Low')
            deduction = self.SEVERITY_DEDUCTIONS.get(severity, 3)
            total_deduction += deduction

        final_score = max(0, min(100, base_score - total_deduction))
        category = self.get_category_for_score(final_score)

        return final_score, category

    @classmethod
    def get_category_for_score(cls, score: int) -> str:
        for min_val, max_val, category in cls.SCORE_RANGES:
            if min_val <= score <= max_val:
                return category
        return 'Critical' if score < 30 else 'Excellent'
