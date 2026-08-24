from typing import List, Dict, Any
from .base import BaseRecommendationEngine


class RecommendationEngine(BaseRecommendationEngine):
    """
    Generates actionable preservation and conservation recommendations
    based on detected symptoms, severities, and asset type.
    """

    RECOMMENDATION_MAPPINGS = {
        'STRUCTURAL_CRACK': {
            'Urgent': {
                'title': 'Immediate Structural Stabilization & Shoring',
                'description': 'Commission an urgent structural engineer assessment. Install temporary timber or steel shoring to mitigate collapse risk before crack injection.',
            },
            'High': {
                'title': 'Professional Structural Inspection & Crack Monitoring',
                'description': 'Install tell-tale glass gauges across structural cracks to monitor movement over 90 days. Schedule pressure epoxy mortar injection.',
            },
            'Default': {
                'title': 'Mortar Joint Sealing & Regular Monitoring',
                'description': 'Clean out loose debris and repoint micro-cracks using breathable lime-based mortar compatible with historical masonry.',
            }
        },
        'SURFACE_EROSION': {
            'High': {
                'title': 'Detailed Stone Conservation Assessment & Consolidation',
                'description': 'Apply ethyl silicate-based stone consolidants to halt friable surface crumbling after laboratory porosity testing.',
            },
            'Default': {
                'title': 'Surface Weathering Protection & Water Repellent Coating',
                'description': 'Apply breathable silane/siloxane mineral coating to reduce wind and rain abrasion without trapping interior moisture.',
            }
        },
        'MOISTURE_DAMAGE': {
            'Urgent': {
                'title': 'Emergency Drainage & Water Infiltration Investigation',
                'description': 'Inspect roof flashing, gutters, and perimeter drains for blockages or leaks causing water ingress. Install damp-proof ventilation.',
            },
            'High': {
                'title': 'Rising Damp Remediation & Salt Desalination',
                'description': 'Apply sacrificial cellulose poultices to extract destructive soluble salts (efflorescence) from lower masonry walls.',
            },
            'Default': {
                'title': 'Improve Site Drainage & Ventilation',
                'description': 'Clear perimeter gravel channels and ensure adequate airflow around historical wall bases.',
            }
        },
        'VEGETATION_GROWTH': {
            'High': {
                'title': 'Controlled Biological & Deep Root Removal',
                'description': 'Apply targeted eco-friendly biocides, wait for root shrinkage, and carefully extract roots without damaging mortar joints.',
            },
            'Default': {
                'title': 'Manual Vegetation Clearing & Joint Repointing',
                'description': 'Manually trim surface weeds and repoint open masonry joints to prevent future seed germination.',
            }
        },
        'BIOLOGICAL_GROWTH': {
            'High': {
                'title': 'Biocide Treatment & Soft Mechanical Cleaning',
                'description': 'Apply quaternary ammonium biocide wash, allow reaction time, and gently brush using soft natural bristle brushes under low water pressure.',
            },
            'Default': {
                'title': 'Algae Cleaning & Shading Reduction',
                'description': 'Clean surface biofilms and trim adjacent tree branches to increase sunlight exposure and reduce surface moisture retention.',
            }
        },
        'DISCOLORATION': {
            'Default': {
                'title': 'Facade Cleaning & Atmospheric Pollution Removal',
                'description': 'Use gentle chemical poultices or low-pressure micro-abrasive cleaning to remove soot, carbon crusts, and rust stains.',
            }
        },
        'SURFACE_PEELING': {
            'Default': {
                'title': 'Plaster Stripping & Breathable Lime Render Re-application',
                'description': 'Remove non-breathable synthetic paint/render coats and apply traditional lime plaster to allow wall respiration.',
            }
        },
        'BROKEN_ELEMENTS': {
            'Urgent': {
                'title': 'Secure Loose Architectural Elements',
                'description': 'Dismantle or secure fractured cornices/sculptural elements with stainless steel pins to prevent falling hazard.',
            },
            'Default': {
                'title': 'Architectural Carving Restoration & Mortar Indenting',
                'description': 'Perform stone indenting or mortar repair matching original stone texture, color, and mineral composition.',
            }
        },
        'MISSING_SECTIONS': {
            'Urgent': {
                'title': 'Masonry Infilling & Core Protection',
                'description': 'Infill missing structural blocks with matched historical stone units to restore load path continuity.',
            },
            'Default': {
                'title': 'Re-pointing & Protective Capping',
                'description': 'Cap exposed wall tops with weather-shedding lime mortar to prevent rain penetration into wall core.',
            }
        },
        'GENERAL_DETERIORATION': {
            'Default': {
                'title': 'Comprehensive Conservation Plan & Preventive Maintenance',
                'description': 'Develop a cyclical 5-year maintenance blueprint including biannual condition audits and environmental monitoring.',
            }
        }
    }

    def generate_recommendations(
        self,
        symptoms: List[Dict[str, Any]],
        overall_score: int,
        asset_type: str = ''
    ) -> List[Dict[str, Any]]:
        recommendations = []
        seen_titles = set()

        # If overall score is critical, add emergency recommendation
        if overall_score <= 30:
            rec = {
                'action_title': 'CRITICAL PRESERVATION ALERT: Immediate Specialist Intervention',
                'priority': 'Urgent',
                'description': 'The asset condition has reached a critical threshold. Cease public access in vulnerable zones and mobilize a multidisciplinary team of structural engineers, stone conservators, and historical architects.',
                'target_symptom_type': None
            }
            recommendations.append(rec)
            seen_titles.add(rec['action_title'])

        for symptom in symptoms:
            sym_type = symptom.get('symptom_type', '')
            severity = symptom.get('severity', 'Low')

            mapping = self.RECOMMENDATION_MAPPINGS.get(sym_type, {})
            
            if severity in ['Critical', 'High'] and 'Urgent' in mapping:
                rec_data = mapping['Urgent']
                priority = 'Urgent'
            elif severity in ['High', 'Critical'] and 'High' in mapping:
                rec_data = mapping['High']
                priority = 'High'
            elif 'Default' in mapping:
                rec_data = mapping['Default']
                priority = 'Medium' if severity in ['High', 'Moderate'] else 'Low'
            else:
                continue

            title = rec_data['title']
            if title in seen_titles:
                continue
            seen_titles.add(title)

            recommendations.append({
                'action_title': title,
                'priority': priority,
                'description': rec_data['description'],
                'target_symptom_type': sym_type
            })

        return recommendations
