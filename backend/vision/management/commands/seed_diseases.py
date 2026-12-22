"""Load the starter disease library for the five KrishiOS crops.

Labels follow the PlantVillage folder style "Crop___Disease" so they match the
class names produced by ml/train_disease_model.py. Guidance is general,
well-established practice; pesticide choice and dose must follow the
product label and the local Agriculture Knowledge Centre.
"""
from django.core.management.base import BaseCommand

from crops.models import Crop
from vision.models import Disease

SRC = "General extension guidance (starter text, review with a plant protection expert)"
CHEM = "If spraying is needed, use a fungicide registered in Nepal for this disease and follow the label dose and waiting period. Ask your local Agriculture Knowledge Centre."

DISEASES = [
    # crop, label, name, nepali, healthy, pathogen, severity, symptoms, management, prevention
    ("Tomato", "Tomato___healthy", "Healthy", "स्वस्थ", True, "", "low",
     "No disease symptoms detected on the leaf.", "Keep scouting the crop every few days.", "Continue good field hygiene."),
    ("Tomato", "Tomato___Early_blight", "Early blight", "अगौटे डढुवा", False, "Alternaria solani (fungus)", "medium",
     "Brown spots with dark concentric rings (target pattern), often with a yellow halo, starting on older lower leaves.",
     "Remove and destroy badly affected lower leaves. Avoid wetting leaves when watering. " + CHEM,
     "Rotate away from tomato, potato and other nightshades for 2–3 years. Mulch to stop soil splashing. Stake plants for air flow."),
    ("Tomato", "Tomato___Late_blight", "Late blight", "पछौटे डढुवा", False, "Phytophthora infestans (water mould)", "high",
     "Large, dark, water-soaked patches on leaves and stems, white fuzzy growth under leaves in humid weather. Spreads very fast in cool, wet weather.",
     "Act the same day: remove and bury or burn infected plants, do not compost them. " + CHEM,
     "Use healthy seedlings, avoid overhead irrigation, give wide spacing, and watch closely in cool foggy or rainy spells."),
    ("Tomato", "Tomato___Septoria_leaf_spot", "Septoria leaf spot", "", False, "Septoria lycopersici (fungus)", "medium",
     "Many small round spots with grey centres and dark edges, tiny black dots in the centre, on lower leaves first.",
     "Remove infected lower leaves and keep foliage dry. " + CHEM,
     "Crop rotation, remove crop debris after harvest, mulch, and control weeds of the nightshade family."),
    ("Tomato", "Tomato___Bacterial_spot", "Bacterial spot", "", False, "Xanthomonas spp. (bacteria)", "medium",
     "Small dark, greasy-looking spots on leaves and fruit, sometimes with yellow halos; spots may merge and leaves drop.",
     "Remove infected plants early, avoid working in the field when plants are wet. Copper sprays can slow spread; follow the label.",
     "Use clean, certified seed and healthy transplants. Rotate crops and avoid overhead watering."),
    ("Tomato", "Tomato___Leaf_Mold", "Leaf mould", "", False, "Passalora fulva (fungus)", "medium",
     "Pale yellow patches on the upper leaf surface with olive-green to brown velvety mould underneath. Common in tunnels.",
     "Improve ventilation in tunnels and reduce humidity. Remove affected leaves. " + CHEM,
     "Ventilate plastic houses, avoid dense planting, and water in the morning."),
    ("Tomato", "Tomato___Tomato_Yellow_Leaf_Curl_Virus", "Yellow leaf curl virus", "पात खुम्चिने भाइरस", False,
     "Begomovirus, spread by whiteflies", "high",
     "Young leaves curl upwards, turn yellow at the edges and stay small; plants are stunted and flower poorly.",
     "There is no cure. Pull out and destroy infected plants early and control whiteflies (yellow sticky traps, approved insecticides).",
     "Use tolerant varieties, insect-proof nursery net, and remove weeds that host whiteflies."),
    ("Tomato", "Tomato___Tomato_mosaic_virus", "Mosaic virus", "", False, "Tobamovirus", "medium",
     "Light and dark green mottling (mosaic) on leaves, leaves may be distorted or fern-like.",
     "No cure. Remove infected plants. Wash hands and tools with soap after handling them.",
     "Use clean seed, avoid tobacco use while handling plants, and disinfect tools."),
    ("Tomato", "Tomato___Target_Spot", "Target spot", "", False, "Corynespora cassiicola (fungus)", "medium",
     "Brown spots with light centres and rings on leaves, can also affect fruit.",
     "Remove affected leaves, improve air flow. " + CHEM, "Rotate crops and remove debris after harvest."),
    ("Tomato", "Tomato___Spider_mites Two-spotted_spider_mite", "Spider mites", "रातो माकुरो", False,
     "Tetranychus urticae (mite)", "medium",
     "Fine yellow speckles on leaves, fine webbing underneath; leaves turn bronze and dry in hot, dry weather.",
     "Spray water under leaves, remove badly infested leaves, use a registered miticide if needed.",
     "Avoid water stress and dusty conditions; encourage natural predators."),
    ("Potato", "Potato___healthy", "Healthy", "स्वस्थ", True, "", "low",
     "No disease symptoms detected on the leaf.", "Keep scouting, especially in cool wet weather.", "Continue good field hygiene."),
    ("Potato", "Potato___Early_blight", "Early blight", "अगौटे डढुवा", False, "Alternaria solani (fungus)", "medium",
     "Dark brown spots with concentric rings on older leaves; leaves yellow and die early.",
     "Keep plants well-fed (stress makes it worse). " + CHEM, "Rotate crops and remove volunteer potatoes and debris."),
    ("Potato", "Potato___Late_blight", "Late blight", "पछौटे डढुवा", False, "Phytophthora infestans (water mould)", "high",
     "Dark water-soaked patches on leaves with pale green edges, white mould under leaves in humid weather; tubers get brown rot.",
     "Act immediately; it can destroy a field in days. Remove infected plants. " + CHEM,
     "Plant certified seed tubers, earth up well, and remove haulms before harvest if the disease is present."),
    ("Cucumber", "Cucumber___healthy", "Healthy", "स्वस्थ", True, "", "low",
     "No disease symptoms detected on the leaf.", "Keep scouting the crop.", "Continue good field hygiene."),
    ("Cucumber", "Cucumber___Downy_mildew", "Downy mildew", "डाउनी मिल्ड्यु", False, "Pseudoperonospora cubensis", "high",
     "Angular yellow patches limited by leaf veins on the upper side, grey-purple fuzz underneath; leaves die quickly.",
     "Remove badly affected leaves, improve air flow and avoid evening irrigation. " + CHEM,
     "Trellis plants, use wider spacing and tolerant varieties, and water in the morning."),
    ("Cucumber", "Cucumber___Powdery_mildew", "Powdery mildew", "धुले ढुसी", False, "Podosphaera xanthii (fungus)", "medium",
     "White powdery patches on upper leaf surfaces and stems; leaves yellow and dry.",
     "Remove the worst leaves. " + CHEM, "Avoid excess nitrogen, give good spacing and sunlight."),
    ("Cucumber", "Cucumber___Anthracnose", "Anthracnose", "एन्थ्राक्नोज", False, "Colletotrichum orbiculare (fungus)", "medium",
     "Round to angular brown spots on leaves, often with a yellow edge; the centres dry and may fall out. Sunken spots on fruit.",
     "Remove and destroy affected leaves and fruit. " + CHEM,
     "Use clean seed, rotate away from cucurbits, avoid overhead watering and remove crop debris."),
    ("Cabbage", "Cabbage___Downy_mildew", "Downy mildew", "डाउनी मिल्ड्यु", False, "Hyaloperonospora parasitica", "medium",
     "Yellow patches on upper leaf surface with white-grey growth underneath, mostly on seedlings and young plants.",
     "Thin dense nursery beds and improve air flow. " + CHEM, "Avoid crowded, wet nurseries; water in the morning."),
    ("Cabbage", "Cabbage___healthy", "Healthy", "स्वस्थ", True, "", "low",
     "No disease symptoms detected on the leaf.", "Keep scouting the crop.", "Continue good field hygiene."),
    ("Cabbage", "Cabbage___Black_rot", "Black rot", "कालो कुहिने रोग", False, "Xanthomonas campestris pv. campestris (bacteria)", "high",
     "V-shaped yellow areas starting from leaf edges, with blackened veins.",
     "Remove and destroy infected plants and leaves; do not work in wet fields. Copper sprays may slow spread.",
     "Use disease-free seed (hot-water treated) and transplants, rotate away from cabbage-family crops for 2–3 years."),
    ("Cabbage", "Cabbage___Alternaria_leaf_spot", "Alternaria leaf spot", "", False, "Alternaria brassicae / brassicicola", "medium",
     "Round brown to black spots with concentric rings on outer leaves.",
     "Remove affected leaves. " + CHEM, "Rotate crops, use clean seed and remove crop debris."),
    ("Cauliflower", "Cauliflower___healthy", "Healthy", "स्वस्थ", True, "", "low",
     "No disease symptoms detected on the leaf.", "Keep scouting the crop.", "Continue good field hygiene."),
    ("Cauliflower", "Cauliflower___Black_rot", "Black rot", "कालो कुहिने रोग", False, "Xanthomonas campestris pv. campestris (bacteria)", "high",
     "V-shaped yellow areas from the leaf edge with black veins; curds may rot.",
     "Remove infected plants; avoid overhead irrigation. Copper sprays may slow spread.",
     "Use hot-water treated seed, healthy transplants and a 2–3 year rotation."),
    ("Cauliflower", "Cauliflower___Downy_mildew", "Downy mildew", "डाउनी मिल्ड्यु", False, "Hyaloperonospora parasitica", "medium",
     "Yellow patches on upper leaf surface with white-grey growth underneath, mostly on seedlings and young plants.",
     "Thin dense nursery beds and improve air flow. " + CHEM, "Avoid crowded, wet nurseries; water in the morning."),
]


class Command(BaseCommand):
    help = "Create or update the starter disease library."

    def handle(self, *args, **opts):
        crops = {c.name: c for c in Crop.objects.all()}
        n = 0
        for crop, label, name, ne, healthy, pathogen, sev, symptoms, mgmt, prev in DISEASES:
            Disease.objects.update_or_create(
                label=label,
                defaults=dict(crop=crops.get(crop), name=name, name_ne=ne, is_healthy=healthy, pathogen=pathogen,
                              severity=sev, symptoms=symptoms, management=mgmt, prevention=prev, source=SRC),
            )
            n += 1
        self.stdout.write(f"Disease library: {n} entries.")
