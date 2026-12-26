// Nepali for text the Django API sends in English: statuses, seeded crops, tasks
// and diseases, and messages. Anything not listed here is shown as it arrived.
import { bsLabel } from "../bs";
import { ne } from "./ne";

const CHEM_EN =
  "If spraying is needed, use a fungicide registered in Nepal for this disease and follow the label dose and waiting period. Ask your local Agriculture Knowledge Centre.";
const CHEM_NE =
  "विषादी छर्नैपरे यो रोगका लागि नेपालमा दर्ता भएको ढुसीनाशक प्रयोग गर्नुहोस्, लेबलमा लेखिएको मात्रा र पर्खनुपर्ने अवधि पालना गर्नुहोस्। नजिकको कृषि ज्ञान केन्द्रमा सोध्नुहोस्।";

export const neServer: Record<string, string> = {
  // Statuses, roles, seasons, drivers
  planned: ne.Planned,
  growing: ne.Growing,
  harvesting: ne.Harvesting,
  closed: ne.Closed,
  draft: "मस्यौदा",
  approved: "स्वीकृत",
  archived: "अभिलेखमा",
  ready: "तयार",
  processing: "तयार हुँदै",
  failed: "भएन",
  uncertain: ne.unsure,
  confident: ne.Confident,
  owner: "मालिक",
  manager: "व्यवस्थापक",
  worker: "कामदार",
  admin: "एडमिन",
  member: "सदस्य",
  Owner: "मालिक",
  Manager: "व्यवस्थापक",
  Worker: "कामदार",
  Admin: "एडमिन",
  Member: "सदस्य",
  winter: "हिउँदे",
  spring: "वसन्ते",
  summer: "गर्मी/वर्षे",
  low: ne.Low,
  medium: ne.Medium,
  high: ne.High,
  price: "मूल्य",
  yield: "उत्पादन",
  cost: "लागत",
  create: "थपियो",
  update: "सच्याइयो",
  delete: "मेटाइयो",
  seed: ne.Seed,
  fertilizer: ne.Fertilizer,
  pesticide: ne.Pesticide,
  tool: ne.Tool,
  produce: ne.Produce,
  other: ne.Other,

  // Stock units
  kg: "केजी",
  litre: "लिटर",
  packet: "प्याकेट",

  // Record types in the change log
  plan: "योजना",
  task: "काम",
  expense: "खर्च",
  sale: "बिक्री",
  harvest: "टिपाइ",
  field: "खेत",
  farm: "फार्म",
  activity: "दैनिक काम",
  membership: "सदस्यता",
  cropcycle: "बाली चक्र",
  inventoryitem: "भण्डारको सामान",
  stockmovement: "सामान आउने–जाने",
  inspection: "पात जाँच",
  knowledgedocument: "कागजात",

  // Crops (seed_crops)
  Tomato: "गोलभेडा",
  Potato: "आलु",
  Cucumber: "काँक्रो",
  Cabbage: "बन्दा",
  Cauliflower: "काउली",

  // Standard tasks (seed_crops)
  "Prepare nursery beds": "नर्सरी ब्याड तयार गर्ने",
  "Prepare nursery": "नर्सरी तयार गर्ने",
  "Prepare field": "खेत तयार गर्ने",
  "Prepare field and apply compost": "खेत तयार गर्ने र कम्पोस्ट मल हाल्ने",
  "Prepare field and pits": "खेत र खाडल तयार गर्ने",
  "Transplant seedlings": "बेर्ना सार्ने",
  "Stake plants": "बोटलाई थाँक्रा दिने",
  "Top-dress fertilizer": "थप मल (टप ड्रेस) दिने",
  "Scout for blight and pests": "डढुवा र किरा लागे–नलागेको हेर्ने",
  "Scout for late blight": "पछौटे डढुवा लागे–नलागेको हेर्ने",
  "Scout for downy mildew": "डाउनी मिल्ड्यु लागे–नलागेको हेर्ने",
  "Scout for diamondback moth": "इँटाबुट्टे पुतली लागे–नलागेको हेर्ने",
  "Start harvest": "टिप्न सुरु गर्ने",
  Harvest: "बाली टिप्ने",
  "Plant seed tubers": "बीउ आलु रोप्ने",
  "Earth up": "उकेरा दिने",
  "Sow seeds": "बीउ छर्ने",
  "Set up trellis": "थाँक्रो लगाउने",
  "Harvest heads": "बन्दा टिप्ने",
  "Blanch curds": "काउलीको फूल पातले छोप्ने",
  "Harvest curds": "काउली टिप्ने",

  // Diseases (seed_diseases)
  Healthy: "स्वस्थ",
  "Early blight": "अगौटे डढुवा",
  "Late blight": "पछौटे डढुवा",
  "Septoria leaf spot": "सेप्टोरिया थोप्ले रोग",
  "Bacterial spot": "ब्याक्टेरियाको थोप्ले रोग",
  "Leaf mould": "पातको ढुसी रोग",
  "Yellow leaf curl virus": "पात पहेँलिने र खुम्चिने भाइरस",
  "Mosaic virus": "मोजाइक भाइरस",
  "Target spot": "टार्गेट स्पट (गोलो थोप्ले रोग)",
  "Spider mites": "रातो माकुरो (सुलसुले)",
  "Downy mildew": "डाउनी मिल्ड्यु",
  "Powdery mildew": "धुले ढुसी",
  "Black rot": "कालो कुहिने रोग",
  "Alternaria leaf spot": "अल्टरनेरिया थोप्ले रोग",
  Anthracnose: "एन्थ्राक्नोज",
  "Round to angular brown spots on leaves, often with a yellow edge; the centres dry and may fall out. Sunken spots on fruit.":
    "पातमा गोलो वा कुने खैरा दाग, प्रायः पहेँलो किनारासहित; बीचको भाग सुकेर झर्न सक्छ। फलमा गडेका दाग।",
  "Remove and destroy affected leaves and fruit.": "रोग लागेका पात र फल हटाएर नष्ट गर्नुहोस्।",
  "Use clean seed, rotate away from cucurbits, avoid overhead watering and remove crop debris.":
    "सफा बिउ प्रयोग गर्नुहोस्, फर्सी जातका बाली नदोहोर्‍याउनुहोस्, माथिबाट पानी नछर्कनुहोस् र बालीका अवशेष हटाउनुहोस्।",

  "No disease symptoms detected on the leaf.": "पातमा रोगको लक्षण देखिएन।",
  "Keep scouting the crop every few days.": "केही-केही दिनमा बाली हेर्दै गर्नुहोस्।",
  "Keep scouting the crop.": "बाली हेर्दै गर्नुहोस्।",
  "Keep scouting, especially in cool wet weather.": "बाली हेर्दै गर्नुहोस्, खासगरी चिसो र ओसिलो मौसममा।",
  "Continue good field hygiene.": "खेत सफा राख्दै जानुहोस्।",

  "Brown spots with dark concentric rings (target pattern), often with a yellow halo, starting on older lower leaves.":
    "तलका पुराना पातबाट सुरु भएर भित्र-भित्र गोलो घेरा भएका खैरा दाग, प्रायः वरिपरि पहेँलो घेरासहित।",
  "Remove and destroy badly affected lower leaves. Avoid wetting leaves when watering.":
    "धेरै रोग लागेका तलका पात हटाएर नष्ट गर्नुहोस्। पानी हाल्दा पात नभिजाउनुहोस्।",
  "Rotate away from tomato, potato and other nightshades for 2–3 years. Mulch to stop soil splashing. Stake plants for air flow.":
    "२–३ वर्ष गोलभेडा, आलु र त्यही परिवारका बाली नलगाउनुहोस्। माटो उछिट्टिन नदिन छापो हाल्नुहोस्। हावा खेल्न बोटलाई थाँक्रा दिनुहोस्।",
  "Large, dark, water-soaked patches on leaves and stems, white fuzzy growth under leaves in humid weather. Spreads very fast in cool, wet weather.":
    "पात र डाँठमा पानीले भिजेजस्ता ठूला काला दाग, ओसिलो मौसममा पातमुनि सेतो भुवादार ढुसी। चिसो र ओसिलो मौसममा धेरै छिटो फैलिन्छ।",
  "Act the same day: remove and bury or burn infected plants, do not compost them.":
    "त्यही दिन काम गर्नुहोस्: रोगी बोट उखेलेर गाड्नुहोस् वा जलाउनुहोस्, कम्पोस्टमा नहाल्नुहोस्।",
  "Use healthy seedlings, avoid overhead irrigation, give wide spacing, and watch closely in cool foggy or rainy spells.":
    "स्वस्थ बेर्ना लगाउनुहोस्, माथिबाट पानी नहाल्नुहोस्, बोटको दूरी बढी राख्नुहोस्, र चिसो, कुहिरो वा झरीमा राम्ररी हेर्नुहोस्।",
  "Many small round spots with grey centres and dark edges, tiny black dots in the centre, on lower leaves first.":
    "पहिले तलका पातमा बीचमा खरानी रङ र किनारा गाढा भएका धेरै साना गोला दाग, बीचमा मसिना काला थोप्ला।",
  "Remove infected lower leaves and keep foliage dry.": "रोग लागेका तलका पात हटाउनुहोस् र पात सुक्खा राख्नुहोस्।",
  "Crop rotation, remove crop debris after harvest, mulch, and control weeds of the nightshade family.":
    "बाली चक्र अपनाउनुहोस्, टिपेपछि बालीका अवशेष हटाउनुहोस्, छापो हाल्नुहोस्, र गोलभेडा परिवारका झार नियन्त्रण गर्नुहोस्।",
  "Small dark, greasy-looking spots on leaves and fruit, sometimes with yellow halos; spots may merge and leaves drop.":
    "पात र फलमा साना, गाढा, चिल्लो देखिने दाग, कहिलेकाहीँ पहेँलो घेरासहित; दाग जोडिन र पात झर्न सक्छ।",
  "Remove infected plants early, avoid working in the field when plants are wet. Copper sprays can slow spread; follow the label.":
    "रोगी बोट चाँडै हटाउनुहोस्, बोट भिजेको बेला खेतमा काम नगर्नुहोस्। कपरयुक्त विषादीले फैलिन ढिलो गराउन सक्छ; लेबल पालना गर्नुहोस्।",
  "Use clean, certified seed and healthy transplants. Rotate crops and avoid overhead watering.":
    "सफा, प्रमाणित बीउ र स्वस्थ बेर्ना लगाउनुहोस्। बाली फेर्नुहोस् र माथिबाट पानी नहाल्नुहोस्।",
  "Pale yellow patches on the upper leaf surface with olive-green to brown velvety mould underneath. Common in tunnels.":
    "पातको माथिल्लो भागमा फिका पहेँला दाग र मुनि हरियो-खैरो मखमली ढुसी। टनेलमा धेरै देखिन्छ।",
  "Improve ventilation in tunnels and reduce humidity. Remove affected leaves.":
    "टनेलमा हावा खेल्ने बनाउनुहोस् र ओस घटाउनुहोस्। रोगी पात हटाउनुहोस्।",
  "Ventilate plastic houses, avoid dense planting, and water in the morning.":
    "प्लास्टिक घरमा हावा खेलाउनुहोस्, बाक्लो नरोप्नुहोस्, र बिहान पानी हाल्नुहोस्।",
  "Young leaves curl upwards, turn yellow at the edges and stay small; plants are stunted and flower poorly.":
    "कलिला पात माथितिर खुम्चिन्छन्, किनारा पहेँलो हुन्छ र साना रहन्छन्; बोट बढ्दैन र फूल कम लाग्छ।",
  "There is no cure. Pull out and destroy infected plants early and control whiteflies (yellow sticky traps, approved insecticides).":
    "यसको उपचार छैन। रोगी बोट चाँडै उखेलेर नष्ट गर्नुहोस् र सेतो झिँगा नियन्त्रण गर्नुहोस् (पहेँलो टाँसिने पासो, स्वीकृत कीटनाशक)।",
  "Use tolerant varieties, insect-proof nursery net, and remove weeds that host whiteflies.":
    "रोग सहने जात र नर्सरीमा किरा नछिर्ने जाली प्रयोग गर्नुहोस्, र सेतो झिँगा बस्ने झार हटाउनुहोस्।",
  "Light and dark green mottling (mosaic) on leaves, leaves may be distorted or fern-like.":
    "पातमा हल्का र गाढा हरियो छिरबिरे दाग, पात बाङ्गिने वा उन्युजस्तो हुन सक्छ।",
  "No cure. Remove infected plants. Wash hands and tools with soap after handling them.":
    "उपचार छैन। रोगी बोट हटाउनुहोस्। छोएपछि हात र औजार साबुनले धुनुहोस्।",
  "Use clean seed, avoid tobacco use while handling plants, and disinfect tools.":
    "सफा बीउ लगाउनुहोस्, बोट छुँदा सुर्ती प्रयोग नगर्नुहोस्, र औजार निर्मलीकरण गर्नुहोस्।",
  "Brown spots with light centres and rings on leaves, can also affect fruit.":
    "पातमा बीचमा हल्का रङ र घेरा भएका खैरा दाग, फलमा पनि लाग्न सक्छ।",
  "Remove affected leaves, improve air flow.": "रोगी पात हटाउनुहोस्, हावा खेल्ने बनाउनुहोस्।",
  "Rotate crops and remove debris after harvest.": "बाली फेर्नुहोस् र टिपेपछि अवशेष हटाउनुहोस्।",
  "Fine yellow speckles on leaves, fine webbing underneath; leaves turn bronze and dry in hot, dry weather.":
    "पातमा मसिना पहेँला थोप्ला, मुनि मसिनो जालो; गर्मी र सुक्खामा पात खैरो भएर सुक्छ।",
  "Spray water under leaves, remove badly infested leaves, use a registered miticide if needed.":
    "पातमुनि पानी छर्नुहोस्, धेरै लागेका पात हटाउनुहोस्, चाहिए दर्ता भएको सुलसुले नाशक प्रयोग गर्नुहोस्।",
  "Avoid water stress and dusty conditions; encourage natural predators.":
    "पानीको कमी र धुलो हुन नदिनुहोस्; मित्रजीवलाई जोगाउनुहोस्।",
  "Dark brown spots with concentric rings on older leaves; leaves yellow and die early.":
    "पुराना पातमा भित्र-भित्र घेरा भएका गाढा खैरा दाग; पात पहेँलो भई चाँडै मर्छ।",
  "Keep plants well-fed (stress makes it worse).": "बोटलाई पर्याप्त मल दिनुहोस् (कमजोर बोटमा रोग बढ्छ)।",
  "Rotate crops and remove volunteer potatoes and debris.": "बाली फेर्नुहोस्, आफैँ उम्रेका आलु र अवशेष हटाउनुहोस्।",
  "Dark water-soaked patches on leaves with pale green edges, white mould under leaves in humid weather; tubers get brown rot.":
    "पातमा किनारा फिका हरियो भएका, पानीले भिजेजस्ता काला दाग, ओसिलो मौसममा पातमुनि सेतो ढुसी; आलुको दाना खैरो भई कुहिन्छ।",
  "Act immediately; it can destroy a field in days. Remove infected plants.":
    "तुरुन्तै काम गर्नुहोस्; केही दिनमै पूरै खेत नष्ट हुन सक्छ। रोगी बोट हटाउनुहोस्।",
  "Plant certified seed tubers, earth up well, and remove haulms before harvest if the disease is present.":
    "प्रमाणित बीउ आलु रोप्नुहोस्, राम्ररी उकेरा दिनुहोस्, र रोग लागेको भए खन्नुअघि बोट काटेर हटाउनुहोस्।",
  "Angular yellow patches limited by leaf veins on the upper side, grey-purple fuzz underneath; leaves die quickly.":
    "पातको माथिल्लो भागमा नसाले छेकिएका कुना परेका पहेँला दाग, मुनि खैरो-प्याजी भुवा; पात छिट्टै मर्छ।",
  "Remove badly affected leaves, improve air flow and avoid evening irrigation.":
    "धेरै रोग लागेका पात हटाउनुहोस्, हावा खेल्ने बनाउनुहोस् र साँझ पानी नहाल्नुहोस्।",
  "Trellis plants, use wider spacing and tolerant varieties, and water in the morning.":
    "थाँक्रो लगाउनुहोस्, दूरी बढी राख्नुहोस्, रोग सहने जात लगाउनुहोस्, र बिहान पानी हाल्नुहोस्।",
  "White powdery patches on upper leaf surfaces and stems; leaves yellow and dry.":
    "पातको माथिल्लो भाग र डाँठमा सेतो धुलोजस्ता दाग; पात पहेँलो भई सुक्छ।",
  "Remove the worst leaves.": "सबैभन्दा धेरै रोग लागेका पात हटाउनुहोस्।",
  "Avoid excess nitrogen, give good spacing and sunlight.": "नाइट्रोजन मल बढी नहाल्नुहोस्, राम्रो दूरी र घाम पुग्ने बनाउनुहोस्।",
  "V-shaped yellow areas starting from leaf edges, with blackened veins.": "पातको किनारबाट सुरु हुने V आकारका पहेँला भाग, नसा कालो।",
  "Remove and destroy infected plants and leaves; do not work in wet fields. Copper sprays may slow spread.":
    "रोगी बोट र पात हटाएर नष्ट गर्नुहोस्; भिजेको खेतमा काम नगर्नुहोस्। कपरयुक्त विषादीले फैलिन ढिलो गराउन सक्छ।",
  "Use disease-free seed (hot-water treated) and transplants, rotate away from cabbage-family crops for 2–3 years.":
    "रोगमुक्त (तातो पानीले उपचार गरेको) बीउ र बेर्ना लगाउनुहोस्, २–३ वर्ष बन्दा परिवारका बाली नलगाउनुहोस्।",
  "Round brown to black spots with concentric rings on outer leaves.": "बाहिरी पातमा भित्र-भित्र घेरा भएका गोला, खैरा वा काला दाग।",
  "Remove affected leaves.": "रोगी पात हटाउनुहोस्।",
  "Rotate crops, use clean seed and remove crop debris.": "बाली फेर्नुहोस्, सफा बीउ लगाउनुहोस् र बालीका अवशेष हटाउनुहोस्।",
  "V-shaped yellow areas from the leaf edge with black veins; curds may rot.":
    "पातको किनारबाट V आकारका पहेँला भाग, नसा कालो; काउलीको फूल कुहिन सक्छ।",
  "Remove infected plants; avoid overhead irrigation. Copper sprays may slow spread.":
    "रोगी बोट हटाउनुहोस्; माथिबाट पानी नहाल्नुहोस्। कपरयुक्त विषादीले फैलिन ढिलो गराउन सक्छ।",
  "Use hot-water treated seed, healthy transplants and a 2–3 year rotation.":
    "तातो पानीले उपचार गरेको बीउ र स्वस्थ बेर्ना लगाउनुहोस्, र २–३ वर्षको बाली चक्र अपनाउनुहोस्।",
  "Yellow patches on upper leaf surface with white-grey growth underneath, mostly on seedlings and young plants.":
    "पातको माथिल्लो भागमा पहेँला दाग र मुनि सेतो-खरानी ढुसी, प्रायः बेर्ना र साना बोटमा।",
  "Thin dense nursery beds and improve air flow.": "बाक्लो नर्सरी ब्याड पातलो बनाउनुहोस् र हावा खेल्ने बनाउनुहोस्।",
  "Avoid crowded, wet nurseries; water in the morning.": "नर्सरी बाक्लो र भिजेको नबनाउनुहोस्; बिहान पानी हाल्नुहोस्।",
  "General extension guidance (starter text, review with a plant protection expert)":
    "सामान्य कृषि प्रसार सल्लाह (सुरुको पाठ, बाली संरक्षण विज्ञसँग जाँच्नुपर्ने)",

  // Photo checks
  "The photo is very small. Take it closer, at full resolution.": "फोटो धेरै सानो छ। नजिकबाट, पूरा गुणस्तरमा खिच्नुहोस्।",
  "The photo is too dark. Take it in daylight.": "फोटो धेरै अँध्यारो छ। दिनको उज्यालोमा खिच्नुहोस्।",
  "The photo is over-exposed. Avoid direct sun or flash.": "फोटो धेरै चम्किलो छ। सिधा घाम वा फ्ल्यासबाट बच्नुहोस्।",
  "The photo looks blurry. Hold the phone steady and tap to focus on the leaf.":
    "फोटो धमिलो छ। फोन नहल्लाई समात्नुहोस् र पातमा फोकस गर्न छुनुहोस्।",
  "Little leaf area is visible. Fill the frame with one affected leaf.": "पात थोरै मात्र देखिन्छ। रोग लागेको एउटा पातले फोटो भर्नुहोस्।",
  "The file is not a readable image.": "यो फाइल फोटोको रूपमा पढ्न सकिएन।",
  "Model not available.": "मोडेल उपलब्ध छैन।",
  "No trained model found in ml_models/ (disease_model.pt and labels.json).": "ml_models/ मा तालिम दिइएको मोडेल भेटिएन (disease_model.pt र labels.json)।",
  "Two diagnoses are almost equally likely.": "दुई वटा रोग उस्तै सम्भावित देखिन्छन्।",
  "The photo quality is poor.": "फोटोको गुणस्तर कमजोर छ।",

  // Planner, finance and reports
  "Crop data is inactive.": "यो बालीको विवरण अहिले प्रयोगमा छैन।",
  "Needs irrigation, and no field is irrigated.": "सिँचाइ चाहिन्छ, तर कुनै खेतमा सिँचाइ छैन।",
  "Shares the irrigated land with other irrigated crops.": "सिञ्चित जग्गा अरू बालीसँग बाँड्छ।",
  "Left out by the farmer.": "किसानले नै हटाएको।",
  "Optimal plan found.": "सबैभन्दा राम्रो योजना भेटियो।",
  "No crop is expected to make a profit with these assumptions, so the best plan is to plant nothing.":
    "यी अनुमानमा कुनै बालीबाट नाफा हुने देखिँदैन, त्यसैले केही नलगाउनु नै राम्रो हुन्छ।",
  "Every crop mix can lose money in a bad season. This one loses the least for what it can earn. Planting a smaller area is safer still.":
    "नराम्रो सिजनमा जुनसुकै बाली मिश्रणमा पनि घाटा हुन सक्छ। कमाइको तुलनामा सबैभन्दा कम घाटा हुने यही हो। अझ कम जग्गामा लगाउनु झन् सुरक्षित हुन्छ।",
  "Every crop mix loses money in a bad season with these assumptions, so the safest plan is to plant nothing.":
    "यी अनुमानमा नराम्रो मौसममा हरेक बाली मिश्रणले घाटा दिन्छ, त्यसैले केही नलगाउनु नै सबैभन्दा सुरक्षित हो।",
  "No plan fits these limits. Lower the minimum areas or raise budget, water or labour.":
    "यी सीमाभित्र कुनै योजना मिलेन। न्यूनतम क्षेत्रफल घटाउनुहोस् वा बजेट, पानी वा श्रम बढाउनुहोस्।",
  "The solver result broke a resource limit, so it was rejected.": "हिसाबको नतिजाले स्रोतको सीमा नाघ्यो, त्यसैले अस्वीकार गरियो।",
  "Scenario analysis of this plan's assumptions, not a prediction of future prices.":
    "यो योजनाका अनुमानको विश्लेषण हो, भविष्यको मूल्यको भविष्यवाणी होइन।",
  "Actual profit uses recorded sales minus expenses linked to each crop cycle, plus stock used on it at its purchase price. Farm-wide expenses not linked to a crop are listed separately.":
    "वास्तविक नाफा राखिएको बिक्रीबाट हरेक बाली चक्रसँग जोडिएको खर्च र त्यसमा प्रयोग भएको मौज्दातको किनेको मूल्य घटाएर निकालिएको हो। बालीसँग नजोडिएको पूरै फार्मको खर्च छुट्टै देखाइएको छ।",
  "Paid amount cannot be negative.": "तिरेको रकम ऋणात्मक हुन सक्दैन।",
  "Interest must be between 0% and 60% a year.": "ब्याज वार्षिक ०% देखि ६०% बीच हुनुपर्छ।",
  "The due date cannot be before the loan date.": "तिर्ने मिति ऋण लिएको मितिभन्दा अघि हुन सक्दैन।",
  "A repayment cannot be before the loan date.": "किस्ता ऋण लिएको मितिभन्दा अघि हुन सक्दैन।",
  "Seed, labour and drip pipes": "बिउ, ज्याला र थोपा सिँचाइ पाइप",
  "After the spring harvest": "वसन्तको बाली टिपेपछि",
  "Vegetable seed and plastic tunnel subsidy": "तरकारी बिउ र प्लास्टिक टनेल अनुदान",

  // Copilot steps
  "Read farm overview": "फार्मको विवरण हेरियो",
  "Checked tasks": "काम हेरियो",
  "Checked weather": "मौसम हेरियो",
  "Checked market prices": "बजार मूल्य हेरियो",

  // Varieties as Kalimati market lists them
  "Tomato Big(Indian)": "गोलभेडा ठूलो (भारतीय)",
  "Tomato Big(Nepali)": "गोलभेडा ठूलो (नेपाली)",
  "Tomato Small(Local)": "गोलभेडा सानो (लोकल)",
  "Tomato Small(Tunnel)": "गोलभेडा सानो (टनेल)",
  "Tomato Small(Terai)": "गोलभेडा सानो (तराई)",
  "Tomato Small(Indian)": "गोलभेडा सानो (भारतीय)",
  "Potato Red": "आलु रातो",
  "Potato Red(Long)": "आलु रातो (लाम्चो)",
  "Potato Red(Round)": "आलु रातो (गोलो)",
  "Potato Red(Indian)": "आलु रातो (भारतीय)",
  "Potato White": "आलु सेतो",
  "Cabbage(Local)": "बन्दा (लोकल)",
  "Cabbage(Terai)": "बन्दा (तराई)",
  "Cauli Local": "काउली (स्थानीय)",
  "Cauli Local(Jyapu)": "काउली स्थानीय (ज्यापु)",
  "Cauli Terai": "काउली (तराई)",
  "Cucumber(Local)": "काँक्रो (लोकल)",
  "Cucumber(Hybrid)": "काँक्रो (हाइब्रिड)",
  "Cucumber(LocalCross)": "काँक्रो (लोकल क्रस)",
  "Checked expenses": "खर्च हेरियो",
  "Checked crop profitability": "बालीको नाफा हेरियो",
  "Checked season budget": "सिजनको बजेट हेरियो",
  "Checked crop budget": "बालीको बजेट हेरियो",
  "Checked inventory": "भण्डार हेरियो",
  "Checked sales": "बिक्री हेरियो",
  "This crop already has such an alert. Change that one.": "यो बालीको यस्तो खबर पहिल्यै छ। त्यसैलाई बदल्नुहोस्।",
  "The reading in wet soil must differ from the one in dry soil.": "भिजेको माटोको नाप सुक्खा माटोको भन्दा फरक हुनुपर्छ।",
  "This crop cycle is on another farm.": "यो बाली चक्र अर्को फार्मको हो।",
  "A valid integer is required.": "पूर्ण संख्या लेख्नुहोस्।",
  "Invalid input.": "लेखिएको कुरा मिलेन।",
  "Not a valid string.": "लेखिएको कुरा मिलेन।",
  "No file was submitted.": "फाइल छानिएको छैन।",
  "The submitted file is empty.": "यो फाइल खाली छ।",
  "This list may not be empty.": "कम्तीमा एउटा छान्नुहोस्।",
  "A server error occurred.": "सर्भरमा समस्या आयो। केही बेरपछि फेरि प्रयास गर्नुहोस्।",
  "Upload a valid image. The file you uploaded was either not an image or a corrupted image.": "यो फाइल फोटो होइन वा बिग्रिएको छ। अर्को फोटो राख्नुहोस्।",
  "Authentication credentials were not provided.": "पहिले साइन इन गर्नुहोस्।",
  "Upload a PDF/text file or paste the text.": "PDF वा टेक्स्ट फाइल राख्नुहोस्, वा पाठ टाँस्नुहोस्।",
  "File must be smaller than 20 MB.": "फाइल २० MB भन्दा सानो हुनुपर्छ।",
  "This photo could not be read. Take another one.": "यो फोटो पढ्न सकिएन। अर्को फोटो खिच्नुहोस्।",
  "This browser's alerts are not supported.": "यो ब्राउजरको सूचना सुविधा मिल्दैन।",
  "Checked money owed": "लिनु र तिर्नु पर्ने रकम हेरियो",
  "Checked the harvest forecast": "अझै आउन सक्ने फसल हेरियो",
  "Counted plants for the area": "जग्गामा अट्ने बिरुवा गनियो",
  "Checked disease photos": "रोगका फोटो हेरियो",
  "Searched knowledge base": "ज्ञान भण्डार खोजियो",
  "Proposed a task": "काम प्रस्ताव गरियो",
  "Proposed an expense": "खर्च प्रस्ताव गरियो",
  "Filled in a harvest": "टिपेको बाली भरियो",
  "Filled in a sale": "बिक्री भरियो",
  "Filled in daily work": "दैनिक काम भरियो",
  "Filled in a price alert": "मूल्यको खबर भरियो",
  "Filled in a stock movement": "मौज्दातको हिसाब भरियो",
  "No text found (scanned PDFs need OCR first).": "पाठ भेटिएन (स्क्यान गरिएको PDF लाई पहिले OCR चाहिन्छ)।",

  // Errors
  "This field is required.": "यो भर्नैपर्छ।",
  "This field may not be blank.": "यो खाली छोड्न मिल्दैन।",
  "This field may not be null.": "यो खाली छोड्न मिल्दैन।",
  "A valid number is required.": "सही अङ्क राख्नुहोस्।",
  "Enter a valid email address.": "सही इमेल राख्नुहोस्।",
  "This username is taken.": "यो प्रयोगकर्ता नाम अरूले लिइसकेको छ।",
  "This password is too common.": "यो पासवर्ड धेरै सामान्य छ।",
  "This password is entirely numeric.": "पासवर्डमा अङ्क मात्र छ।",
  "This password is too short. It must contain at least 8 characters.": "पासवर्ड धेरै छोटो छ। कम्तीमा ८ अक्षर चाहिन्छ।",
  "Not found.": "भेटिएन।",
  "You do not have permission to perform this action.": "तपाईंलाई यो काम गर्ने अनुमति छैन।",
  "Approved plans cannot be deleted. Archive them instead.": "स्वीकृत योजना मेटाउन मिल्दैन। बरु अभिलेखमा राख्नुहोस्।",
  "This date is in the future. Check the year.": "यो मिति अझै आएको छैन। साल जाँच्नुहोस्।",
  "This date is too long ago. Check the year.": "यो मिति धेरै पुरानो छ। साल जाँच्नुहोस्।",
  "This cannot be less than zero.": "यो शून्यभन्दा कम हुन सक्दैन।",
  "The end date cannot be before the start date.": "सकिने मिति सुरु मितिभन्दा अघि हुन सक्दैन।",
  "You already have an item with this name.": "यो नामको सामान पहिल्यै छ।",
  "You already have a worker with this name.": "यो नामको कामदार पहिल्यै छ।",
  "This order is closed.": "यो अर्डर बन्द छ।",
  "Used from the store": "गोदामबाट प्रयोग",
  "Record the harvest first. Without it there is nothing to review.": "पहिले उब्जनी लेख्नुहोस्। त्यसविना समीक्षा गर्न मिल्दैन।",
  "This number is too big.": "यो अङ्क धेरै ठूलो भयो।",
  "Choose a crop cycle of the crop that was ordered.": "मागिएकै बालीको बाली चक्र छान्नुहोस्।",
  "Part of this order is already delivered. Close it instead.": "यो अर्डरको केही भाग पुर्‍याइसकिएको छ। मेटाउनुको सट्टा बन्द गर्नुहोस्।",
  "Part of this order is already delivered, so its crop cannot change.": "यो अर्डरको केही भाग पुर्‍याइसकिएको छ, त्यसैले बाली फेर्न मिल्दैन।",
  "Check the year of this date.": "यो मितिको वर्ष जाँच्नुहोस्।",
  "The code is not right. Wait for the next one on your phone.": "कोड मिलेन। फोनमा अर्को कोड आउन पर्खनुहोस्।",
  "Two-step sign-in is already on.": "दुई चरणको साइन इन पहिल्यै खुला छ।",
  "Two-step sign-in is not on for this person.": "यो व्यक्तिको दुई चरणको साइन इन खुला छैन।",
  "This cannot be done for another platform admin.": "अर्को प्लेटफर्म एडमिनका लागि यो गर्न मिल्दैन।",
  "Switch off your own two-step sign-in under My account.": "आफ्नो दुई चरणको साइन इन मेरो खाताबाट बन्द गर्नुहोस्।",
  "Fill in at least one number from the soil test.": "माटो परीक्षणको कम्तीमा एउटा अङ्क लेख्नुहोस्।",
  "This person has recorded work. Switch them off instead, so that the costs stay.": "यो व्यक्तिको काम लेखिएको छ। लागत नहराओस् भन्नाका लागि मेटाउनुको सट्टा काममा छैन भनेर राख्नुहोस्।",
  "Part of this day is already paid, so it cannot be deleted.": "यो दिनको केही ज्याला तिरिसकिएको छ, त्यसैले मेटाउन मिल्दैन।",
  "Choose each worker of this farm once.": "यो फार्मका हरेक कामदारलाई एक पटक मात्र छान्नुहोस्।",
  "Joined the disease warnings of the district": "जिल्लाको रोग सूचनामा सहभागी भयो",
  "Left the disease warnings of the district": "जिल्लाको रोग सूचनाबाट बाहिरियो",
  "Made a page for buyers": "ग्राहकका लागि पृष्ठ बनायो",
  "Removed the page for buyers": "ग्राहकको पृष्ठ हटायो",
  "Part of this stock is already used, so it cannot be moved to another item.": "यो मौज्दातको केही भाग प्रयोग भइसक्यो, त्यसैले अर्को सामानमा सार्न मिल्दैन।",
  "Part of this stock is already used, so this record cannot be deleted.": "यो मौज्दातको केही भाग प्रयोग भइसक्यो, त्यसैले यो रेकर्ड मेटाउन मिल्दैन।",
  "This purchase is also in Expenses. Keep it as stock in with a unit cost, or delete the expense first.": "यो खरिद खर्चमा पनि छ। यसलाई एकाइ मूल्यसहित मौज्दात भित्र नै राख्नुहोस्, वा पहिले खर्च मेटाउनुहोस्।",
  "This purchase is also in Expenses. Delete the expense first, then this record.": "यो खरिद खर्चमा पनि छ। पहिले खर्च मेटाउनुहोस्, त्यसपछि यो रेकर्ड।",
  "A repayment was already recorded before this date.": "यो मितिभन्दा अघि नै किस्ता राखिएको छ।",
  "More than this is already repaid on this loan. Correct the repayments first.": "यो ऋणमा यसभन्दा बढी तिरिसकिएको छ। पहिले किस्ता सच्याउनुहोस्।",
  "With the later repayments, this is more than was owed on the loan. Check them first.": "पछिका किस्तासमेत जोड्दा यो ऋणमा बाँकी रकमभन्दा बढी हुन्छ। पहिले ती जाँच्नुहोस्।",
  "You can only change records you made yourself.": "तपाईंले आफैंले राखेको रेकर्ड मात्र बदल्न सक्नुहुन्छ।",
  "This crop cycle has harvests or sales, and they would be lost. Set its status to Closed, or delete those records first.": "यो बाली चक्रमा टिपाइ वा बिक्री छन्, ती पनि मेटिने थिए। यसको अवस्था बन्द राख्नुहोस्, वा पहिले ती रेकर्ड मेटाउनुहोस्।",
  "Records cannot be moved to another farm.": "रेकर्ड अर्को फार्ममा सार्न मिल्दैन।",
  "This person is already on the list. Change their role there.": "यो व्यक्ति सूचीमा पहिल्यै छ। भूमिका त्यहीँ बदल्नुहोस्।",
  "Someone else already uses this username. Choose another one, or leave the password empty if you want to invite that person.": "यो प्रयोगकर्ता नाम अरू कसैको हो। अर्को नाम छान्नुहोस्, वा त्यही व्यक्तिलाई बोलाउने हो भने पासवर्ड खाली छोड्नुहोस्।",
  "Enter a valid username. This value may contain only letters, numbers, and @/./+/-/_ characters.": "प्रयोगकर्ता नाममा अक्षर, अङ्क र @ . + - _ मात्र राख्न मिल्छ, खाली ठाउँ मिल्दैन।",
  "This plan plants nothing, so there is nothing to approve.": "यो योजनामा केही रोपिँदैन, त्यसैले स्वीकृत गर्नुपर्ने केही छैन।",
  "None of these crops can be planted on this farm in this season, see the reason for each crop below.": "यो मौसममा यो फार्ममा यीमध्ये कुनै बाली लगाउन मिल्दैन, हरेक बालीको कारण तल हेर्नुहोस्।",
  "There is no budget, water, labour or irrigated land to plant with, so the plan is empty. Check your limits.": "लगाउनका लागि बजेट, पानी, श्रम वा सिँचित जग्गा छैन, त्यसैले योजना खाली छ। आफ्ना सीमा जाँच्नुहोस्।",
  "Only draft plans can be approved.": "मस्यौदा योजना मात्र स्वीकृत गर्न मिल्छ।",
  "Each crop can appear only once.": "हरेक बाली एक पटक मात्र राख्न मिल्छ।",
  "This belongs to a different farm.": "यो अर्को फार्मको हो।",
  "This person is not a member of this farm's organization.": "यो मानिस यस फार्म व्यवसायको सदस्य होइन।",
  "Amount must be more than zero.": "रकम शून्यभन्दा बढी हुनुपर्छ।",
  "Area must be more than zero.": "क्षेत्रफल शून्यभन्दा बढी हुनुपर्छ।",
  "Quantity must be more than zero.": "परिमाण शून्यभन्दा बढी हुनुपर्छ।",
  "Quantity and price must be more than zero.": "परिमाण र मूल्य शून्यभन्दा बढी हुनुपर्छ।",
  "Only stock in with a unit cost can be recorded as an expense.": "प्रति एकाइ मूल्य राखेर आएको सामान मात्र खर्चमा थप्न मिल्छ।",
  "Workers can only change a task's status and notes.": "कामदारले कामको अवस्था र टिपोट मात्र बदल्न सक्छन्।",
  "This task is assigned to someone else.": "यो काम अरूलाई दिइएको छ।",
  "You can only change activities you recorded.": "आफूले राखेको काम मात्र बदल्न सक्नुहुन्छ।",
  "This person is already invited and has not answered yet.": "यो व्यक्तिलाई पहिल्यै बोलाइएको छ, जवाफ आएको छैन।",
  "Choose your own password first. Your farm owner knows the current one.": "पहिले आफ्नै पासवर्ड राख्नुहोस्। अहिलेको पासवर्ड तपाईंको फार्म मालिकलाई थाहा छ।",
  "You are the only owner. Make someone else an owner first.": "तपाईं एक्लो मालिक हुनुहुन्छ। पहिले अरू कसैलाई मालिक बनाउनुहोस्।",
  "This is not your current password.": "यो तपाईंको अहिलेको पासवर्ड होइन।",
  "Choose a password different from the current one.": "अहिलेकोभन्दा फरक पासवर्ड राख्नुहोस्।",
  "current password": ne["Current password"],
  "new password": ne["New password"],
  invitation: "निमन्त्रणा",
  organization: ne["Farm business"],
  "The username or the code is not right, or the code is too old. Ask for a new code.": "प्रयोगकर्ता नाम वा कोड मिलेन, वा कोड पुरानो भयो। नयाँ कोड माग्नुहोस्।",
  "Only a platform admin can reset this person's password.": "यो व्यक्तिको पासवर्ड प्लेटफर्म एडमिनले मात्र रिसेट गर्न सक्छन्।",
  "Nobody uses this username.": "यो प्रयोगकर्ता नाम कसैको छैन।",
  "A platform admin's password cannot be reset here.": "प्लेटफर्म एडमिनको पासवर्ड यहाँबाट रिसेट गर्न मिल्दैन।",
  "You are not a member of this organization.": "तपाईं यस फार्म व्यवसायको सदस्य हुनुहुन्न।",
  "You are no longer a member of this farm.": "तपाईं अब यस फार्मको सदस्य हुनुहुन्न।",
  "Set a password for the new account.": "नयाँ खाताका लागि पासवर्ड राख्नुहोस्।",
  "You cannot change your own membership.": "आफ्नै सदस्यता बदल्न मिल्दैन।",
  "Photo must be smaller than 8 MB.": "फोटो ८ MB भन्दा सानो हुनुपर्छ।",
  "Only platform admins can manage shared documents.": "साझा कागजात प्लेटफर्म एडमिनले मात्र चलाउन सक्छन्।",
  "Type a question.": "प्रश्न लेख्नुहोस्।",
  "Please keep questions under 2000 characters.": "प्रश्न २००० अक्षरभन्दा छोटो राख्नुहोस्।",
  "This proposal was already handled.": "यो प्रस्ताव पहिल्यै टुङ्गिसक्यो।",

  // Deleting a business or an account
  "Type the exact name of the business.": "व्यवसायको नाम ठ्याक्कै उस्तै लेख्नुहोस्।",
  "A payment is waiting to be checked. Cancel it first, or wait for the answer.": "एउटा भुक्तानी जाँच्न बाँकी छ। पहिले रद्द गर्नुहोस् वा जवाफ पर्खनुहोस्।",
  "A platform admin's account cannot be deleted here.": "प्लेटफर्म एडमिनको खाता यहाँबाट मेटाउन मिल्दैन।",
  "You are the only owner of a farm business. Delete the business or make someone else an owner first.": "एउटा फार्म व्यवसायको मालिक तपाईं मात्र हुनुहुन्छ। पहिले व्यवसाय मेटाउनुहोस् वा अरूलाई मालिक बनाउनुहोस्।",

  // Plans and payments
  Free: "नि:शुल्क",
  Grower: "किसान",
  Business: "व्यवसाय",
  "A payment is already waiting to be checked.": "एउटा भुक्तानी पहिल्यै जाँच्न बाँकी छ।",
  "This payment was already checked.": "यो भुक्तानी जाँचिसकिएको छ।",
  "This transaction code was already sent.": "यो कारोबार कोड पहिल्यै पठाइएको छ।",
  "This plan has no price for that period.": "यो अवधिका लागि प्याकेजको मूल्य राखिएको छैन।",
  "Write why, so the farmer knows what to do.": "किसानलाई थाहा होस् भनेर कारण लेख्नुहोस्।",
  "Choose a plan.": "प्याकेज छान्नुहोस्।",
  "Enter 1 to 3650 days.": "१ देखि ३६५० दिनसम्म राख्नुहोस्।",
  "The Free plan cannot have a price.": "नि:शुल्क प्याकेजको मूल्य राख्न मिल्दैन।",
  "Platform admins only.": ne["Platform admins only."],
  reference: ne["Transaction code"],
  tier: ne["Subscription plan"],
  days: ne.Days,
  reason: ne.Reason,

  // Form field names used in front of an error
  username: ne.Username,
  password: ne.Password,
  email: "इमेल",
  name: ne.Name,
  title: ne.Title,
  date: ne.Date,
  crop: ne.Crop,
  cycle: ne["Crop cycle"],
  quantity: ne.Quantity,
  "quantity kg": ne.Quantity,
  "amount npr": ne.Amount,
  "area ha": ne.Area,
  "start date": ne["Start date"],
  "assigned to": ne["Assign to"],
  "organization name": ne["Farm business name"],
  role: ne.Role,
  image: ne.Photo,
  message: "प्रश्न",
  "This photo has too many pixels. Choose a smaller size in the camera settings.": "यो फोटोमा धेरै पिक्सेल छन्। क्यामेराको सेटिङमा सानो आकार छान्नुहोस्।",
  "Sign in again.": "फेरि साइन इन गर्नुहोस्।",
  "This request came from another website.": "यो अनुरोध अर्को वेबसाइटबाट आएको हो।",
  status: "अवस्था",
  category: "वर्ग",
  description: "विवरण",
  notes: "टिपोट",
  buyer: "किन्ने",
  supplier: "बेच्ने पसल",
  grade: "ग्रेड",
  "paid npr": "तिरेको रकम",
  "price npr per kg": "मूल्य (रु/केजी)",
  "unit cost npr": "प्रति एकाइ मूल्य",
  "due date": "गर्ने मिति",
  "completed at": "सकिएको समय",
  "expected end date": "सकिने अनुमानित मिति",
  "labour hours": "काम गरेको घण्टा",
  "low stock level": "कम मौज्दातको सीमा",
  "Made together with the seasons after it, with crop rotation.": "बाली फेरबदल मिलाएर, अरू सिजनसँगै बनाइएको।",
  "Add your fields first. Rotation is planned field by field.": ne["Add your fields first. Rotation is planned field by field."],
  "KrishiOS could not work out a rotation in time. Try 3 seasons.": "KrishiOS ले समयमै बाली फेरबदल योजना बनाउन सकेन। १ वर्षको योजना बनाएर हेर्नुहोस्।",
};

type Translate = (groups: string[], td: (text: string) => string) => string;

/** Messages with names or numbers in them. The first match wins. */
export const nePatterns: [RegExp, Translate][] = [
  // "<disease advice> <the standard spraying advice>"
  [new RegExp(`^(.+) ${CHEM_EN.replace(/\./g, "\\.")}$`), ([advice], td) => `${td(advice)} ${CHEM_NE}`],
  // Model labels after labelize(): "Tomato · Early blight"
  [/^(Tomato|Potato|Cucumber|Cabbage|Cauliflower) · (.+)$/, ([crop, disease], td) => `${td(crop)} · ${td(LABEL_NAMES[disease] ?? disease)}`],

  [/^Bought (\S+) (\S+) (.+)$/, ([n, unit, item], td) => `${item} ${n} ${td(unit)} किनेको`],
  [/^Only ([\d,.]+) kg of this crop is harvested and not yet sold\. Record the harvest first\.$/, ([n]) => `यो बालीको ${n} kg मात्र टिपिएको र बेच्न बाँकी छ। पहिले टिपाइ राख्नुहोस्।`],
  [/^([\d,.]+) kg of this crop is already sold, so the harvest cannot be less than that\. Correct the sale first\.$/, ([n]) => `यो बालीको ${n} kg बिक्री भइसक्यो, टिपाइ त्योभन्दा कम हुन सक्दैन। पहिले बिक्री सच्याउनुहोस्।`],
  [/^(\S+) (.+) of this stock is already used\.$/, ([n, unit]) => `यो मौज्दातको ${n} ${unit} प्रयोग भइसक्यो।`],
  [/^Only Rs ([\d,]+) is owed on this loan on that date\.$/, ([n]) => `त्यो मितिमा यो ऋणमा रु ${n} मात्र बाँकी छ।`],
  [/^Only Rs ([\d,.]+) is owed\.$/, ([n]) => `रु ${n} मात्र तिर्न बाँकी छ।`],
  [/^(.+) already has ([\d.]+) days recorded on this date\.$/, ([name, n]) => `${name} को यो मितिमा ${n} दिन पहिल्यै लेखिएको छ।`],
  [/^Paid Rs ([\d,.]+) to (.+)$/, ([n, name]) => `${name} लाई रु ${n} तिरेको`],
  [/^Paid amount cannot be more than the total \(Rs ([\d,]+)\)\.$/, ([n]) => `तिरेको रकम जम्माभन्दा (रु ${n}) बढी हुन सक्दैन।`],
  [/^(\d+(?:\.\d+)?) kg (Tomato|Potato|Cucumber|Cabbage|Cauliflower)$/, ([n, crop], td) => `${td(crop)} ${n} kg`],

  [/^Not usually grown in the (\w+) season\.$/, ([season], td) => `${td(season)} सिजनमा प्रायः लगाइँदैन।`],
  [/^(.+) is not suitable here, so it cannot have a minimum area\.$/, ([crop], td) => `${td(crop)} यहाँ मिल्दैन, त्यसैले न्यूनतम क्षेत्रफल राख्न मिल्दैन।`],
  [/^(.+): minimum area is larger than the allowed maximum\.$/, ([crop], td) => `${td(crop)}: न्यूनतम क्षेत्रफल अधिकतमभन्दा ठूलो छ।`],
  // Tasks created from a plan: "Cabbage: Transplant seedlings"
  [/^(Tomato|Potato|Cucumber|Cabbage|Cauliflower): (.+)$/, ([crop, task], td) => `${td(crop)}: ${td(task)}`],

  [/^The model is only (\S+) sure \(needs (\S+)\)\.$/, ([got, need]) => `मोडेल ${got} मात्र पक्का छ (${need} चाहिन्छ)।`],
  [/^The disease model does not cover (.+) yet\.$/, ([crop], td) => `रोग पहिचान मोडेलले ${td(crop)} अझै समेट्दैन।`],
  [/^This does not look much like (.+) to the model\.$/, ([crop], td) => `मोडेललाई यो ${td(crop)} जस्तो धेरै लाग्दैन।`],
  [/^The model thinks this is (.+), but you selected (.+)\.$/, ([a, b], td) => `मोडेललाई यो ${td(a)} जस्तो लाग्छ, तर तपाईंले ${td(b)} छान्नुभएको छ।`],

  [
    /^(.+) yield was (\S+) (below|above) plan \((\S+) vs (\S+) kg\/ha\)\. Use (\S+) kg\/ha in the next plan\.$/,
    ([crop, pct, dir, got, plan, use], td) =>
      `${td(crop)}को उत्पादन योजनाभन्दा ${pct} ${dir === "below" ? "कम" : "बढी"} भयो (योजना ${plan}, वास्तविक ${got} केजी/हेक्टर)। अर्को योजनामा ${use} केजी/हेक्टर राख्नुहोस्।`,
  ],
  [/^(.+) lost money \((\S+) NPR\)\. Check costs and price before planting it again\.$/, ([crop, n], td) => `${td(crop)}मा घाटा भयो (रु ${n})। फेरि लगाउनुअघि लागत र मूल्य जाँच्नुहोस्।`],
  [
    /^(\S+) kg of (.+) was harvested but not recorded as sold\. Record sales, damage or home use so profit is accurate\.$/,
    ([n, crop], td) => `${n} केजी ${td(crop)} टिपियो तर बिक्रीमा राखिएको छैन। नाफा सही देखिन बिक्री, बिग्रेको वा घरमा खाएको राख्नुहोस्।`,
  ],
  [/^(.+) earned the most per hectare \(NPR (\S+)\/ha\)\.$/, ([crop, n], td) => `${td(crop)}ले प्रति हेक्टर सबैभन्दा बढी कमायो (रु ${n}/हेक्टर)।`],

  [/^Only (\S+) (.+) in stock\.$/, ([n, unit]) => `मौज्दात ${n} ${unit} मात्र छ।`],
  [/^Your plan allows (\d+) farms\. Upgrade to add another\.$/, ([n]) => `तपाईंको प्याकेजमा ${n} फार्म मात्र मिल्छ। अर्को थप्न ठूलो प्याकेज लिनुहोस्।`],
  [/^Your plan allows (\d+) people, including open invitations\. Upgrade to add another\.$/, ([n]) => `तपाईंको प्याकेजमा निमन्त्रणासहित ${n} जना मात्र मिल्छ। अर्को थप्न ठूलो प्याकेज लिनुहोस्।`],
  [/^Your plan allows (\d+) private documents\. Upgrade to add another\.$/, ([n]) => `तपाईंको प्याकेजमा ${n} निजी कागजात मात्र मिल्छ। अर्को थप्न ठूलो प्याकेज लिनुहोस्।`],
  [/^Your business has used its (\d+) leaf photo checks for this month\. Upgrade for more\.$/, ([n]) => `तपाईंको व्यवसायको यो महिनाको ${n} फोटो जाँच सकियो। थप चाहिए ठूलो प्याकेज लिनुहोस्।`],
  [/^Your business has used its (\d+) AI questions for this month\. Upgrade for more\.$/, ([n]) => `तपाईंको व्यवसायको यो महिनाको ${n} AI प्रश्न सकियो। थप चाहिए ठूलो प्याकेज लिनुहोस्।`],
  [/^You already own (\d+) businesses on the Free plan\. Upgrade one of them to open another\.$/, ([n]) => `नि:शुल्क प्याकेजमा तपाईंका ${n} व्यवसाय भइसके। अर्को खोल्न एउटाको प्याकेज बढाउनुहोस्।`],
  [/^Request was throttled\.(?: Expected available in (\d+) seconds?\.)?$/, ([n]) => (n ? `धेरै पटक प्रयास भयो। ${n} सेकेन्डपछि फेरि गर्नुहोस्।` : "धेरै पटक प्रयास भयो। केही बेरपछि फेरि गर्नुहोस्।")],
  [/^Your role \((\w+)\) cannot do this\.$/, ([role], td) => `तपाईंको भूमिका (${td(role)}) ले यो गर्न मिल्दैन।`],
  [/^Ensure this field has no more than (\d+) characters\.$/, ([n]) => `${n} अक्षरभन्दा लामो नलेख्नुहोस्।`],
  [/^Ensure this field has at least (\d+) characters\.$/, ([n]) => `कम्तीमा ${n} अक्षर लेख्नुहोस्।`],
  [/^Ensure this field has no more than (\d+) elements\.$/, ([n]) => `${n} वटाभन्दा बढी राख्न मिल्दैन।`],
  [/^Ensure this value is greater than or equal to (\S+)\.$/, ([n]) => `${n} वा त्योभन्दा बढी हुनुपर्छ।`],
  [/^Ensure this value is less than or equal to (\S+)\.$/, ([n]) => `${n} वा त्योभन्दा कम हुनुपर्छ।`],
  [/^Ensure that there are no more than (\d+) decimal places\.$/, ([n]) => `दशमलवपछि ${n} अंकसम्म मात्र लेख्नुहोस्।`],
  [/^Ensure that there are no more than \d+ digits (?:in total|before the decimal point)\.$/, () => "यो संख्या धेरै ठूलो भयो।"],
  [/^Ensure this filename has at most \d+ characters \(it has \d+\)\.$/, () => "फाइलको नाम धेरै लामो छ। छोटो नाम राखेर फेरि पठाउनुहोस्।"],
  [/^Date has wrong format\. Use one of these formats instead: .+\.$/, () => "मिति मिलेन। फेरि छान्नुहोस्।"],
  [/^Invalid pk "\d+" - object does not exist\.$/, () => "छानिएको कुरा अब छैन। पेज फेरि खोल्नुहोस्।"],
  [/^row (\d+)$/, ([n]) => `लाइन ${n}`],
  [/^The password is too similar to the (.+)\.$/, () => "पासवर्ड तपाईंको नाम वा इमेलसँग धेरै मिल्छ।"],

  [/^Add task “(.+?)”(?: due (\S+))?$/, ([title, due], td) => `काम थप्ने: “${td(title)}”${due ? `, म्याद ${bsLabel(due)}` : ""}`],
  [/^Record expense NPR (\S+) \((\w+)\)(?: for (.+))?$/, ([n, cat, crop], td) => `खर्च राख्ने: रु ${n} (${EXPENSE_NAMES[cat] ?? td(cat)})${crop ? `, ${td(crop)}` : ""}`],
];

const EXPENSE_NAMES: Record<string, string> = {
  seed: ne["Seeds and seedlings"],
  fertilizer: ne["Fertilizer and compost"],
  labour: ne.Labour,
  irrigation: ne.Irrigation,
  equipment: ne["Equipment and tools"],
  transport: ne.Transport,
};

// Class names from the model that differ from the disease library's names.
const LABEL_NAMES: Record<string, string> = {
  healthy: "Healthy",
  "Leaf Mold": "Leaf mould",
  "Target Spot": "Target spot",
  "Tomato Yellow Leaf Curl Virus": "Yellow leaf curl virus",
  "Tomato mosaic virus": "Mosaic virus",
  "Spider mites Two-spotted spider mite": "Spider mites",
};
