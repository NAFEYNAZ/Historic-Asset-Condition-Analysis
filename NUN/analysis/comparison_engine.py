from typing import Dict, Any, List


class InspectionComparator:
    """
    Compares two historic asset inspections chronologically and derives key change metrics:
    - Score delta & percentage deterioration
    - Newly detected symptoms
    - Resolved / removed symptoms
    - Severity changes in persistent symptoms
    """

    @staticmethod
    def compare(inspection_old, inspection_new) -> Dict[str, Any]:
        score_old = inspection_old.overall_condition_score
        score_new = inspection_new.overall_condition_score
        score_delta = score_new - score_old

        if score_old > 0:
            percentage_change = round(((score_new - score_old) / score_old) * 100.0, 1)
        else:
            percentage_change = 0.0

        is_deterioration = score_delta < 0
        percentage_deterioration = abs(percentage_change) if is_deterioration else 0.0

        # Group symptoms by symptom_type
        old_symptoms = {s.symptom_type: s for s in inspection_old.symptoms.all()}
        new_symptoms = {s.symptom_type: s for s in inspection_new.symptoms.all()}

        newly_detected = []
        resolved = []
        persistent = []

        severity_order = {'Low': 1, 'Moderate': 2, 'High': 3, 'Critical': 4}

        for sym_type, new_sym in new_symptoms.items():
            if sym_type not in old_symptoms:
                newly_detected.append(new_sym)
            else:
                old_sym = old_symptoms[sym_type]
                old_sev_rank = severity_order.get(old_sym.severity, 1)
                new_sev_rank = severity_order.get(new_sym.severity, 1)

                if new_sev_rank > old_sev_rank:
                    trend = 'Worsened'
                elif new_sev_rank < old_sev_rank:
                    trend = 'Improved'
                else:
                    trend = 'Unchanged'

                persistent.append({
                    'symptom_type': new_sym.get_symptom_type_display(),
                    'old_severity': old_sym.severity,
                    'new_severity': new_sym.severity,
                    'trend': trend,
                    'explanation': new_sym.explanation
                })

        for sym_type, old_sym in old_symptoms.items():
            if sym_type not in new_symptoms:
                resolved.append(old_sym)

        # Generate human-readable summary
        if score_delta < 0:
            summary = (
                f"Condition score decreased from {score_old} to {score_new} "
                f"({score_delta} points / {percentage_deterioration}% deterioration) "
                f"between the previous inspection ({inspection_old.inspection_date.strftime('%Y-%m-%d')}) "
                f"and current inspection ({inspection_new.inspection_date.strftime('%Y-%m-%d')})."
            )
        elif score_delta > 0:
            summary = (
                f"Condition score improved from {score_old} to {score_new} "
                f"(+{score_delta} points) between the previous inspection ({inspection_old.inspection_date.strftime('%Y-%m-%d')}) "
                f"and current inspection ({inspection_new.inspection_date.strftime('%Y-%m-%d')})."
            )
        else:
            summary = (
                f"Condition score remained stable at {score_new} between the previous inspection "
                f"({inspection_old.inspection_date.strftime('%Y-%m-%d')}) and current inspection "
                f"({inspection_new.inspection_date.strftime('%Y-%m-%d')})."
            )

        return {
            'inspection_old': inspection_old,
            'inspection_new': inspection_new,
            'score_old': score_old,
            'score_new': score_new,
            'score_delta': score_delta,
            'percentage_change': percentage_change,
            'is_deterioration': is_deterioration,
            'percentage_deterioration': percentage_deterioration,
            'newly_detected': newly_detected,
            'resolved': resolved,
            'persistent': persistent,
            'summary': summary
        }
