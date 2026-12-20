"""The 77 districts of Nepal with the position of their headquarters.

Forecasts are requested for the headquarters, so a farm's own location never
leaves KrishiOS. Coordinates come from Open-Meteo's geocoding service
(GeoNames data), except Kalikot and Darchula, which were placed by hand.
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class District:
    name: str
    name_ne: str
    headquarters: str
    lat: float
    lon: float


DISTRICTS = [District(*d) for d in [
    ("Achham", "अछाम", "Mangalsen", 29.143, 81.259),
    ("Arghakhanchi", "अर्घाखाँची", "Sandhikharka", 27.978, 83.130),
    ("Baglung", "बागलुङ", "Baglung", 28.267, 83.600),
    ("Baitadi", "बैतडी", "Baitadi", 29.571, 80.437),
    ("Bajhang", "बझाङ", "Chainpur", 29.556, 81.199),
    ("Bajura", "बाजुरा", "Martadi", 29.458, 81.480),
    ("Banke", "बाँके", "Nepalgunj", 28.050, 81.617),
    ("Bara", "बारा", "Kalaiya", 27.032, 85.003),
    ("Bardiya", "बर्दिया", "Gulariya", 28.206, 81.345),
    ("Bhaktapur", "भक्तपुर", "Bhaktapur", 27.673, 85.430),
    ("Bhojpur", "भोजपुर", "Bhojpur", 27.172, 87.046),
    ("Chitwan", "चितवन", "Bharatpur", 27.680, 84.436),
    ("Dadeldhura", "डडेलधुरा", "Amargadhi", 29.299, 80.583),
    ("Dailekh", "दैलेख", "Dailekh", 28.844, 81.710),
    ("Dang", "दाङ", "Ghorahi", 28.043, 82.486),
    ("Darchula", "दार्चुला", "Khalanga", 29.848, 80.543),
    ("Dhading", "धादिङ", "Dhading Besi", 27.913, 84.897),
    ("Dhankuta", "धनकुटा", "Dhankuta", 26.983, 87.333),
    ("Dhanusha", "धनुषा", "Janakpur", 26.729, 85.926),
    ("Dolakha", "दोलखा", "Charikot", 27.668, 86.052),
    ("Dolpa", "डोल्पा", "Dunai", 28.953, 82.894),
    ("Doti", "डोटी", "Dipayal", 29.261, 80.940),
    ("Gorkha", "गोरखा", "Gorkha", 28.002, 84.620),
    ("Gulmi", "गुल्मी", "Tamghas", 28.068, 83.246),
    ("Humla", "हुम्ला", "Simikot", 29.971, 81.820),
    ("Ilam", "इलाम", "Ilam", 26.909, 87.928),
    ("Jajarkot", "जाजरकोट", "Khalanga", 28.698, 82.196),
    ("Jhapa", "झापा", "Bhadrapur", 26.544, 88.094),
    ("Jumla", "जुम्ला", "Jumla", 29.275, 82.184),
    ("Kailali", "कैलाली", "Dhangadhi", 28.702, 80.590),
    ("Kalikot", "कालिकोट", "Manma", 29.150, 81.620),
    ("Kanchanpur", "कञ्चनपुर", "Mahendranagar", 28.964, 80.177),
    ("Kapilvastu", "कपिलवस्तु", "Taulihawa", 27.546, 83.054),
    ("Kaski", "कास्की", "Pokhara", 28.267, 83.969),
    ("Kathmandu", "काठमाडौँ", "Kathmandu", 27.702, 85.321),
    ("Kavrepalanchok", "काभ्रेपलाञ्चोक", "Dhulikhel", 27.622, 85.543),
    ("Khotang", "खोटाङ", "Diktel", 27.216, 86.794),
    ("Lalitpur", "ललितपुर", "Patan", 27.677, 85.314),
    ("Lamjung", "लमजुङ", "Besisahar", 28.231, 84.377),
    ("Mahottari", "महोत्तरी", "Jaleshwar", 26.649, 85.800),
    ("Makwanpur", "मकवानपुर", "Hetauda", 27.428, 85.032),
    ("Manang", "मनाङ", "Chame", 28.554, 84.251),
    ("Morang", "मोरङ", "Biratnagar", 26.455, 87.270),
    ("Mugu", "मुगु", "Gamgadhi", 29.548, 82.158),
    ("Mustang", "मुस्ताङ", "Jomsom", 28.784, 83.735),
    ("Myagdi", "म्याग्दी", "Beni", 28.347, 83.567),
    ("Nawalpur", "नवलपुर", "Kawasoti", 27.625, 84.109),
    ("Nuwakot", "नुवाकोट", "Bidur", 27.930, 85.158),
    ("Okhaldhunga", "ओखलढुङ्गा", "Okhaldhunga", 27.311, 86.505),
    ("Palpa", "पाल्पा", "Tansen", 27.867, 83.546),
    ("Panchthar", "पाँचथर", "Phidim", 27.146, 87.767),
    ("Parasi", "परासी", "Ramgram", 27.533, 83.667),
    ("Parbat", "पर्वत", "Kusma", 28.223, 83.683),
    ("Parsa", "पर्सा", "Birgunj", 27.017, 84.880),
    ("Pyuthan", "प्युठान", "Pyuthan", 28.089, 82.884),
    ("Ramechhap", "रामेछाप", "Manthali", 27.390, 86.062),
    ("Rasuwa", "रसुवा", "Dhunche", 28.113, 85.299),
    ("Rautahat", "रौतहट", "Gaur", 26.764, 85.277),
    ("Rolpa", "रोल्पा", "Liwang", 28.302, 82.637),
    ("Rukum East", "रुकुम पूर्व", "Rukumkot", 28.620, 82.617),
    ("Rukum West", "रुकुम पश्चिम", "Musikot", 28.630, 82.456),
    ("Rupandehi", "रूपन्देही", "Siddharthanagar", 27.500, 83.450),
    ("Salyan", "सल्यान", "Salyan", 28.379, 82.170),
    ("Sankhuwasabha", "सङ्खुवासभा", "Khandbari", 27.382, 87.208),
    ("Saptari", "सप्तरी", "Rajbiraj", 26.540, 86.748),
    ("Sarlahi", "सर्लाही", "Malangwa", 26.856, 85.560),
    ("Sindhuli", "सिन्धुली", "Sindhulimadhi", 27.212, 85.908),
    ("Sindhupalchok", "सिन्धुपाल्चोक", "Chautara", 27.776, 85.713),
    ("Siraha", "सिराहा", "Siraha", 26.654, 86.208),
    ("Solukhumbu", "सोलुखुम्बु", "Salleri", 27.504, 86.586),
    ("Sunsari", "सुनसरी", "Inaruwa", 26.607, 87.148),
    ("Surkhet", "सुर्खेत", "Birendranagar", 28.597, 81.617),
    ("Syangja", "स्याङ्जा", "Syangja", 28.099, 83.873),
    ("Tanahun", "तनहुँ", "Damauli", 27.978, 84.265),
    ("Taplejung", "ताप्लेजुङ", "Phungling", 27.362, 87.666),
    ("Terhathum", "तेह्रथुम", "Myanglung", 27.124, 87.543),
    ("Udayapur", "उदयपुर", "Gaighat", 26.792, 86.699),
]]

# Other common spellings. Plain "Rukum" and "Nawalparasi" are left out on
# purpose: each is now two districts, so the farm has to say which one.
ALIASES = {
    "chitawan": "Chitwan", "dhanusa": "Dhanusha", "kapilbastu": "Kapilvastu", "kavre": "Kavrepalanchok",
    "kabhrepalanchok": "Kavrepalanchok", "makawanpur": "Makwanpur", "sindhupalchowk": "Sindhupalchok",
    "tanahu": "Tanahun", "terathum": "Terhathum", "tehrathum": "Terhathum", "dolkha": "Dolakha",
    "nawalparasi east": "Nawalpur", "nawalparasi west": "Parasi", "eastern rukum": "Rukum East",
    "western rukum": "Rukum West", "काठमाडौं": "Kathmandu", "काभ्रे": "Kavrepalanchok",
}

_BY_KEY = {k.casefold(): d for d in DISTRICTS for k in (d.name, d.name_ne)}
_BY_KEY.update({k: _BY_KEY[v.casefold()] for k, v in ALIASES.items()})


def find(text: str) -> District | None:
    """The district a farm typed, whatever the case or a trailing 'district'."""
    key = re.sub(r"\s+(district|जिल्ला)$", "", " ".join((text or "").split()).casefold())
    return _BY_KEY.get(key)
