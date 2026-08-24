import hashlib
import os
from typing import List, Dict, Any
from .base import BaseImageAnalyzer

try:
    from PIL import Image
except ImportError:
    Image = None


class SimulatedImageAnalyzer(BaseImageAnalyzer):
    """
    Simulated Image Analyzer for Historic Asset Condition Monitoring.
    Generates realistic, deterministic deterioration symptom reports based on
    image file characteristics, metadata, and asset type.

    Designed for drop-in replacement with actual PyTorch/YOLO/TensorFlow computer vision models.
    """

    SYMPTOM_CATALOG = {
        'STRUCTURAL_CRACK': {
            'name': 'Structural Cracks',
            'explanations': {
                'Critical': 'Major vertical and diagonal masonry fractures exceeding 8mm width observed across primary load-bearing section. Indicates ongoing structural settlement.',
                'High': 'Deep shear cracking along stress joints. Requires structural shoring and epoxy injection evaluation.',
                'Moderate': 'Hairline and medium cracking detected along mortar joints. Needs moisture sealing and monitoring.',
                'Low': 'Minor superficial hairline micro-cracks detected on surface rendering.',
            },
            'box_presets': [
                {'x': 20, 'y': 15, 'width': 35, 'height': 25},
                {'x': 50, 'y': 40, 'width': 30, 'height': 30},
            ]
        },
        'SURFACE_EROSION': {
            'name': 'Surface Erosion',
            'explanations': {
                'Critical': 'Severe wind and rain weathering resulting in complete loss of intricate stone carvings and details.',
                'High': 'Extensive stone powdering and flaking due to salt crystallization and atmospheric abrasion.',
                'Moderate': 'Moderate surface weathering with softened architectural contours and localized stone softening.',
                'Low': 'Slight atmospheric surface weathering consistent with age exposure.',
            },
            'box_presets': [
                {'x': 10, 'y': 30, 'width': 40, 'height': 35},
                {'x': 55, 'y': 20, 'width': 35, 'height': 40},
            ]
        },
        'MOISTURE_DAMAGE': {
            'name': 'Moisture or Water Damage',
            'explanations': {
                'Critical': 'Active water seepage with heavy efflorescence, sub-florescence salt crusts, and masonry softening.',
                'High': 'Widespread dampness patches and capillary rising damp causing plaster degradation.',
                'Moderate': 'Localized moisture staining and water streaks below guttering/drainage points.',
                'Low': 'Minor surface damp discoloration near ground level foundation lines.',
            },
            'box_presets': [
                {'x': 15, 'y': 55, 'width': 45, 'height': 35},
                {'x': 60, 'y': 50, 'width': 30, 'height': 40},
            ]
        },
        'VEGETATION_GROWTH': {
            'name': 'Vegetation Growth',
            'explanations': {
                'Critical': 'Deep-rooted shrubs and invasive saplings penetrating masonry wall core, creating structural destabilization.',
                'High': 'Extensive root penetration in open mortar joints displacing face stones.',
                'Moderate': 'Moderate moss, lichen, and weed infestation along ledges and parapets.',
                'Low': 'Superficial wild weed growth along lower steps and outer paving gaps.',
            },
            'box_presets': [
                {'x': 30, 'y': 10, 'width': 40, 'height': 25},
                {'x': 15, 'y': 40, 'width': 25, 'height': 30},
            ]
        },
        'BIOLOGICAL_GROWTH': {
            'name': 'Biological / Fungal Growth',
            'explanations': {
                'Critical': 'Dense black fungal biofilms and algae crust covering over 60% of facade, trapping destructive moisture.',
                'High': 'Dark lichen patches producing organic acids that chemically erode limestone/sandstone surfaces.',
                'Moderate': 'Green algae accumulation on shaded north-facing masonry surfaces.',
                'Low': 'Sparse lichen spots visible under magnification.',
            },
            'box_presets': [
                {'x': 40, 'y': 25, 'width': 50, 'height': 45},
            ]
        },
        'DISCOLORATION': {
            'name': 'Discoloration',
            'explanations': {
                'Critical': 'Heavy carbon crusting, soot deposits, and severe chemical staining altering original stone hue.',
                'High': 'Noticeable staining from rusted iron clamps and polluted rainwater runoff.',
                'Moderate': 'Patches of atmospheric pollution discoloration across stone surfaces.',
                'Low': 'Mild uneven patina appropriate for historical aging.',
            },
            'box_presets': [
                {'x': 25, 'y': 35, 'width': 45, 'height': 30},
            ]
        },
        'SURFACE_PEELING': {
            'name': 'Surface Peeling',
            'explanations': {
                'Critical': 'Widespread delamination and spalling of protective lime wash layers exposing bare historic brick/stone.',
                'High': 'Flaking and detachment of plaster coats due to moisture trapped behind synthetic paints.',
                'Moderate': 'Blistering and localized peeling of exterior rendering coats.',
                'Low': 'Minor flaking of superficial paint coats.',
            },
            'box_presets': [
                {'x': 45, 'y': 50, 'width': 35, 'height': 35},
            ]
        },
        'BROKEN_ELEMENTS': {
            'name': 'Broken Architectural Elements',
            'explanations': {
                'Critical': 'Fractured structural lintels, broken cornices, or cracked columns threatening partial collapse.',
                'High': 'Severely chipped or fractured decorative relief carvings and balustrades.',
                'Moderate': 'Broken decorative brackets or corner stone fractures.',
                'Low': 'Minor chips and small impact abrasions on steps or column bases.',
            },
            'box_presets': [
                {'x': 50, 'y': 15, 'width': 30, 'height': 35},
            ]
        },
        'MISSING_SECTIONS': {
            'name': 'Missing Sections',
            'explanations': {
                'Critical': 'Complete loss of structural stone blocks, facing masonry, or primary roof tiles.',
                'High': 'Missing decorative trim, brackets, or carved frieze panels.',
                'Moderate': 'Missing mortar pointing across large areas allowing water entry.',
                'Low': 'Small missing decorative inlay pieces or boundary mortar fragments.',
            },
            'box_presets': [
                {'x': 10, 'y': 10, 'width': 30, 'height': 30},
            ]
        },
        'GENERAL_DETERIORATION': {
            'name': 'General Surface Deterioration',
            'explanations': {
                'Critical': 'Advanced decay of masonry core due to combined environmental, thermal, and biological factors.',
                'High': 'Significant surface degradation impairing structural integrity and aesthetic value.',
                'Moderate': 'General age-related weathering requiring routine conservation maintenance.',
                'Low': 'Normal light weathering appropriate to structure age.',
            },
            'box_presets': [
                {'x': 20, 'y': 20, 'width': 60, 'height': 60},
            ]
        }
    }

    def analyze_image(self, image_path: str, asset_type: str = '') -> List[Dict[str, Any]]:
        """
        Calculates deterministic hash of image file to select realistic, consistent
        symptoms for the given image.
        """
        # Create deterministic seed from file content or filename
        seed_value = 0
        if os.path.exists(image_path):
            try:
                with open(image_path, 'rb') as f:
                    content = f.read(1024 * 64)
                    seed_value = int(hashlib.md5(content).hexdigest(), 16)
            except Exception:
                seed_value = int(hashlib.md5(image_path.encode()).hexdigest(), 16)
        else:
            seed_value = int(hashlib.md5(image_path.encode()).hexdigest(), 16)

        # Select symptoms based on seed
        symptom_keys = list(self.SYMPTOM_CATALOG.keys())
        
        # Determine number of symptoms (1 to 4)
        num_symptoms = (seed_value % 4) + 1

        selected_symptoms = []
        used_indices = set()

        # Asset type influence
        type_upper = asset_type.upper() if asset_type else ''
        if 'FORT' in type_upper or 'MONUMENT' in type_upper:
            priority_symptoms = ['STRUCTURAL_CRACK', 'SURFACE_EROSION', 'MISSING_SECTIONS']
        elif 'TEMPLE' in type_upper or 'SCULPTURE' in type_upper:
            priority_symptoms = ['BIOLOGICAL_GROWTH', 'DISCOLORATION', 'BROKEN_ELEMENTS']
        else:
            priority_symptoms = ['MOISTURE_DAMAGE', 'VEGETATION_GROWTH', 'SURFACE_PEELING']

        for i in range(num_symptoms):
            idx = (seed_value + i * 7) % len(symptom_keys)
            
            # Use priority symptom for first iteration if applicable
            if i == 0 and priority_symptoms:
                sym_key = priority_symptoms[(seed_value) % len(priority_symptoms)]
            else:
                sym_key = symptom_keys[idx]

            if sym_key in used_indices:
                continue
            used_indices.add(sym_key)

            symptom_data = self.SYMPTOM_CATALOG[sym_key]

            # Determine severity deterministically
            sev_idx = (seed_value + i * 13) % 100
            if sev_idx < 15:
                severity = 'Critical'
            elif sev_idx < 45:
                severity = 'High'
            elif sev_idx < 80:
                severity = 'Moderate'
            else:
                severity = 'Low'

            # Confidence score between 0.78 and 0.98
            conf_score = round(0.78 + ((seed_value + i * 17) % 20) / 100.0, 2)

            explanation = symptom_data['explanations'].get(
                severity,
                f"Detected {symptom_data['name']} with {severity} impact during visual inspection."
            )

            box_list = symptom_data['box_presets']
            box = box_list[(seed_value + i) % len(box_list)]

            selected_symptoms.append({
                'symptom_type': sym_key,
                'severity': severity,
                'confidence_score': conf_score,
                'explanation': explanation,
                'bounding_box': box
            })

        return selected_symptoms
