"""Offline translation helpers for the fee domain + localized response templates.

Honest scope:
  * No large translation model is bundled. For arbitrary sentences we rely on
    Google Gemini (when GEMINI_API_KEY is configured) to translate/generate.
  * Offline, this module provides (a) a curated multilingual fee-term dictionary
    used for query expansion and (b) localized response templates used by the
    grounded extractive fallback so that amounts/statuses are still presented
    in Telugu, Hindi or Tamil.
"""
from __future__ import annotations

import re
from typing import Any

from multilingual.language_mapper import base_language_of, normalize_language_code

# ---------------------------------------------------------------------------
# Canonical domain terms -> en / te / hi / ta
# ---------------------------------------------------------------------------
TERM_TRANSLATIONS: dict[str, dict[str, str]] = {
    "tuition_fee": {"en": "Tuition fee", "te": "ట్యూషన్ ఫీజు", "hi": "ट्यूशन फीस", "ta": "டியூஷன் கட்டணம்"},
    "examination_fee": {"en": "Examination fee", "te": "పరీక్షల ఫీజు", "hi": "परीक्षा शुल्क", "ta": "தேர்வுக் கட்டணம்"},
    "hostel_fee": {"en": "Hostel fee", "te": "హాస్టల్ ఫీజు", "hi": "हॉस्टल शुल्क", "ta": "விடுதிக் கட்டணம்"},
    "transport_fee": {"en": "Transport fee", "te": "రవాణా ఫీజు", "hi": "परिवहन शुल्क", "ta": "போக்குவரத்துக் கட்டணம்"},
    "library_fee": {"en": "Library fee", "te": "లైబ్రరీ ఫీజు", "hi": "पुस्तकालय शुल्क", "ta": "நூலகக் கட்டணம்"},
    "lab_fee": {"en": "Laboratory fee", "te": "ల్యాబ్ ఫీజు", "hi": "प्रयोगशाला शुल्क", "ta": "ஆய்வகக் கட்டணம்"},
    "other_fee": {"en": "Other charges", "te": "ఇతర ఫీజులు", "hi": "अन्य शुल्क", "ta": "பிற கட்டணங்கள்"},
    "admission_fee": {"en": "Admission fee", "te": "ప్రవేశ ఫీజు", "hi": "प्रवेश शुल्क", "ta": "சேர்க்கைக் கட்டணம்"},
    "total_fee": {"en": "Total fee", "te": "మొత్తం ఫీజు", "hi": "कुल फीस", "ta": "மொத்தக் கட்டணம்"},
    "total_paid": {"en": "Total amount paid", "te": "చెల్లించిన మొత్తం", "hi": "कुल जमा राशि", "ta": "செலுத்திய மொத்தத் தொகை"},
    "outstanding": {"en": "Outstanding balance", "te": "బాకీ ఉన్న మొత్తం", "hi": "बकाया राशि", "ta": "நிலுவைத் தொகை"},
    "payment_status": {"en": "Payment status", "te": "చెల్లింపు స్థితి", "hi": "भुगतान की स्थिति", "ta": "செலுத்தும் நிலை"},
    "deadline": {"en": "Due date", "te": "చివరి తేదీ", "hi": "अंतिम तारीख", "ta": "கடைசி தேதி"},
    "payment_method": {"en": "Payment method", "te": "చెల్లింపు విధానం", "hi": "भुगतान का तरीका", "ta": "செலுத்தும் முறை"},
    "receipt": {"en": "Receipt", "te": "రసీదు", "hi": "रसीद", "ta": "ரசீது"},
}

STATUS_LABELS: dict[str, dict[str, str]] = {
    "paid": {"en": "Paid", "te": "చెల్లించబడింది", "hi": "भुगतान हो गया", "ta": "செலுத்தப்பட்டது"},
    "partial": {"en": "Partially paid", "te": "పాక్షికంగా చెల్లించబడింది", "hi": "आंशिक भुगतान", "ta": "பகுதியாகச் செலுத்தப்பட்டது"},
    "unpaid": {"en": "Unpaid", "te": "చెల్లించలేదు", "hi": "भुगतान बाकी", "ta": "செலுத்தப்படவில்லை"},
    "pending": {"en": "Pending", "te": "పెండింగ్", "hi": "लंबित", "ta": "நிலுவையில்"},
    "overdue": {"en": "Overdue", "te": "గడువు దాటింది", "hi": "अतिदेय", "ta": "தவணை கடந்தது"},
    "no_fee_structure": {
        "en": "No fee structure has been published for this student yet.",
        "te": "ఈ విద్యార్థికి ఇంకా ఫీజు నిర్మాణం విడుదల కాలేదు.",
        "hi": "इस छात्र के लिए अभी तक शुल्क संरचना प्रकाशित नहीं हुई है।",
        "ta": "இந்த மாணவருக்கு இன்னும் கட்டண அமைப்பு வெளியிடப்படவில்லை.",
    },
}

# ---------------------------------------------------------------------------
# Localized response templates / labels
# ---------------------------------------------------------------------------
RESPONSE_TEXTS: dict[str, dict[str, str]] = {
    "direct_answer": {"en": "Direct answer", "te": "నేరుగా సమాధానం", "hi": "सीधा उत्तर", "ta": "நேரடி பதில்"},
    "fee_details": {"en": "Relevant fee details", "te": "సంబంధిత ఫీజు వివరాలు", "hi": "संबंधित शुल्क विवरण", "ta": "தொடர்புடைய கட்டண விவரங்கள்"},
    "source": {"en": "Sources", "te": "మూలాలు", "hi": "स्रोत", "ta": "ஆதாரங்கள்"},
    "records_source": {"en": "Authorized student fee records (PostgreSQL)", "te": "అధికృత విద్యార్థి ఫీజు రికార్డులు (PostgreSQL)", "hi": "अधिकृत छात्र शुल्क रिकॉर्ड (PostgreSQL)", "ta": "அதிகாரப்பூர்வ மாணவர் கட்டணப் பதிவுகள் (PostgreSQL)"},
    "doc_source": {"en": "Institutional fee documents (FAISS retrieval)", "te": "సంస్థాగత ఫీజు పత్రాలు (FAISS శోధన)", "hi": "संस्थागत शुल्क दस्तावेज़ (FAISS खोज)", "ta": "நிறுவனக் கட்டண ஆவணங்கள் (FAISS தேடல்)"},
    "not_found": {
        "en": "I could not find this information in the available fee documents. Please contact the college administration.",
        "te": "అందుబాటులో ఉన్న ఫీజు పత్రాలలో ఈ సమాచారం నాకు కనిపించలేదు. దయచేసి కళాశాల పరిపాలనను సంప్రదించండి.",
        "hi": "उपलब्ध शुल्क दस्तावेज़ों में मुझे यह जानकारी नहीं मिली। कृपया कॉलेज प्रशासन से संपर्क करें।",
        "ta": "கிடைக்கக்கூடிய கட்டண ஆவணங்களில் இந்தத் தகவல் எனக்குக் கிடைக்கவில்லை. தயவுசெய்து கல்லூரி நிர்வாகத்தைத் தொடர்பு கொள்ளவும்.",
    },
    "no_records": {
        "en": "No fee records are available for this student in the authorized database. Please contact the college fee office.",
        "te": "ఈ విద్యార్థికి అధికృత డేటాబేస్‌లో ఫీజు రికార్డులు అందుబాటులో లేవు. దయచేసి కళాశాల ఫీజు కార్యాలయాన్ని సంప్రదించండి.",
        "hi": "अधिकृत डेटाबेस में इस छात्र के लिए कोई शुल्क रिकॉर्ड उपलब्ध नहीं है। कृपया कॉलेज शुल्क कार्यालय से संपर्क करें।",
        "ta": "அதிகாரப்பூர்வ தரவுத்தளத்தில் இந்த மாணவருக்கு கட்டணப் பதிவுகள் எதுவும் இல்லை. கல்லூரி கட்டண அலுவலகத்தைத் தொடர்பு கொள்ளவும்.",
    },
    "extractive_note": {
        "en": "Grounded extractive mode (Gemini API key not configured): the passage below is quoted from the retrieved document.",
        "te": "గ్రౌండెడ్ ఎక్స్‌ట్రాక్టివ్ మోడ్ (Gemini API కీ సెట్ చేయలేదు): క్రింది భాగం పొందిన పత్రం నుండి యథాతథంగా ఉద్ధరించబడింది (ఆంగ్లంలో).",
        "hi": "ग्राउंडेड एक्सट्रैक्टिव मोड (Gemini API कुंजी सेट नहीं है): नीचे दिया गया अंश प्राप्त दस्तावेज़ से यथावत उद्धृत है (अंग्रेज़ी में)।",
        "ta": "தரைப்படுத்தப்பட்ட எக்ஸ்ட்ராக்டிவ் பயன்முறை (Gemini API விசை அமைக்கப்படவில்லை): கீழே உள்ள பகுதி பெறப்பட்ட ஆவணத்திலிருந்து அப்படியே மேற்கோள் காட்டப்பட்டுள்ளது (ஆங்கிலத்தில்).",
    },
    "payment_record_note": {
        "en": "Note: payments shown are admin-verified fee records; no live online payment gateway is integrated.",
        "te": "గమనిక: చూపిన చెల్లింపులు అడ్మిన్ ధృవీకరించిన ఫీజు రికార్డులు; ఆన్‌లైన్ పేమెంట్ గేట్‌వే ఇంటిగ్రేట్ చేయబడలేదు.",
        "hi": "नोट: दिखाए गए भुगतान व्यवस्थापक-सत्यापित शुल्क रिकॉर्ड हैं; कोई लाइव ऑनलाइन भुगतान गेटवे एकीकृत नहीं है।",
        "ta": "குறிப்பு: காட்டப்பட்டுள்ள செலுத்துதல்கள் நிர்வாகியால் சரிபார்க்கப்பட்ட கட்டணப் பதிவுகள்; நேரடி ஆன்லைன் கட்டண நுழைவாயில் இணைக்கப்படவில்லை.",
    },
    "for_student": {"en": "For student", "te": "విద్యార్థి", "hi": "छात्र", "ta": "மாணவர்"},
    "roll_number": {"en": "Roll number", "te": "రోల్ నంబర్", "hi": "रोल नंबर", "ta": "ரோல் எண்"},
    "category": {"en": "Category", "te": "వర్గం", "hi": "श्रेणी", "ta": "வகை"},
    "amount": {"en": "Amount", "te": "మొత్తం", "hi": "राशि", "ta": "தொகை"},
    "paid_label": {"en": "Paid", "te": "చెల్లించినది", "hi": "जमा", "ta": "செலுத்தியது"},
    "pending_label": {"en": "Pending", "te": "బాకీ", "hi": "बाकी", "ta": "நிலுவை"},
    "upcoming_deadline": {"en": "Upcoming deadline", "te": "రాబోయే చివరి తేదీ", "hi": "आगामी अंतिम तारीख", "ta": "வரவிருக்கும் கடைசி தேதி"},
    "no_pending": {"en": "No pending dues", "te": "బాకీ ఫీజు లేదు", "hi": "कोई बकाया नहीं", "ta": "நிலுவைத் தொகை இல்லை"},
    "not_available": {"en": "Not available", "te": "అందుబాటులో లేదు", "hi": "उपलब्ध नहीं", "ta": "கிடைக்கவில்லை"},
    "greeting": {
        "en": "Hello! I can help with fee policies from official documents and your authorized fee records. Ask me about pending fees, tuition, hostel, transport, deadlines, receipts or refunds.",
        "te": "నమస్కారం! అధికారిక పత్రాలలోని ఫీజు విధానాలు మరియు మీ అధికృత ఫీజు రికార్డుల గురించి నేను సహాయం చేయగలను. బాకీ ఫీజు, ట్యూషన్, హాస్టల్, రవాణా, చివరి తేదీలు, రసీదులు లేదా రీఫండ్ గురించి అడగండి.",
        "hi": "नमस्ते! मैं आधिकारिक दस्तावेज़ों की शुल्क नीतियों और आपके अधिकृत शुल्क रिकॉर्ड के बारे में मदद कर सकता हूँ। बकाया शुल्क, ट्यूशन, हॉस्टल, परिवहन, अंतिम तारीख, रसीद या रिफंड के बारे में पूछें।",
        "ta": "வணக்கம்! அதிகாரப்பூர்வ ஆவணங்களின் கட்டணக் கொள்கைகள் மற்றும் உங்கள் அதிகாரப்பூர்வ கட்டணப் பதிவுகள் குறித்து நான் உதவ முடியும். நிலுவைக் கட்டணம், டியூஷன், விடுதி, போக்குவரத்து, கடைசி தேதிகள், ரசீதுகள் அல்லது திரும்பப் பெறுதல் பற்றி கேளுங்கள்.",
    },
    "student_specific_hint": {
        "en": "Showing fee information for the selected student only.",
        "te": "ఎంచుకున్న విద్యార్థి ఫీజు వివరాలు మాత్రమే చూపబడుతున్నాయి.",
        "hi": "केवल चयनित छात्र की शुल्क जानकारी दिखाई जा रही है।",
        "ta": "தேர்ந்தெடுக்கப்பட்ட மாணவரின் கட்டணத் தகவல் மட்டுமே காட்டப்படுகிறது.",
    },
}

# ---------------------------------------------------------------------------
# Query-term hints: surface form (native or romanized) -> English canonical
# ---------------------------------------------------------------------------
_ROMANIZED_HINTS: dict[str, dict[str, str]] = {
    "te": {
        "entha": "how much", "enta": "how much", "cheppu": "tell", "cheppandi": "tell",
        "baki": "pending", "baaki": "pending", "mottam": "total", "motham": "total",
        "kattali": "to pay", "kattaledu": "not paid", "kattaru": "paid", "kattina": "paid",
        "kattindi": "paid", "migilindi": "pending", "eppudu": "when", "eppati": "when",
        "varaku": "until", "cheppagalaru": "tell", "naku": "my", "naa": "my", "na": "my",
        "pillala": "child", "pillalu": "children", "vidyarthi": "student", "kalupu": "pay",
        "tho": "with", "cheyyocha": "can", "cheyyavacha": "can", "cheyyochha": "can", "kattocha": "can pay",
        "kattavacha": "can pay", "kattochha": "can pay", "thirigi": "refund", "isthara": "give", "istharu": "give",
        "ivvaru": "give", "roju": "day", "rojuki": "per day", "ekkada": "where", "arhatha": "eligibility",
    },
    "hi": {
        "kitna": "how much", "kitne": "how much", "kitni": "how much", "hai": "is", "hain": "are",
        "baki": "pending", "baaki": "pending", "bakaya": "pending", "jama": "paid", "jamaa": "paid",
        "mera": "my", "mere": "my", "meri": "my", "bacche": "child", "bachche": "child", "beta": "child",
        "beti": "child", "kul": "total", "batao": "tell", "bataiye": "tell", "aakhri": "last",
        "akhri": "last", "aakhiri": "last", "tareekh": "date", "tarikh": "date", "kab": "when",
        "tak": "until", "kya": "what", "kaun": "which", "kaunsi": "which", "chuka": "paid",
        "diya": "paid", "bhugtan": "payment", "bharna": "pay", "hoga": "will be", "hai": "is",
        "sakte": "can", "sakta": "can", "sakti": "can", "kaise": "how", "roz": "day", "din": "day",
        "prati": "per", "chahiye": "required", "wapas": "refund", "wapsi": "refund", "milega": "get",
        "milegi": "get", "kidhar": "where", "kahan": "where",
    },
    "ta": {
        "evlo": "how much", "evvalavu": "how much", "evlavu": "how much", "ethana": "how much",
        "kattanam": "fee", "katnam": "fee", "seluthi": "paid", "seluthiyathu": "paid",
        "seluthiyadhu": "paid", "seluthanum": "to pay", "baaki": "pending", "bakki": "pending",
        "meedhi": "pending", "irukku": "is", "iruku": "is", "ulladhu": "is", "en": "my",
        "enakku": "my", "enaku": "my", "kulantha": "child", "kulandhai": "child", "pillai": "child",
        "sollunga": "tell", "sollu": "tell", "eppo": "when", "eppothu": "when", "eppodhu": "when",
        "mudhal": "first", "mudhala": "first", "thethi": "date", "thigathi": "date", "varai": "until",
        "varaikkum": "until", "illai": "no", "illa": "no", "motham": "total", "moththam": "total",
        "thirumba": "refund", "thirumbi": "refund", "kidaikuma": "get", "kidaikum": "get", "kidaikkuma": "get",
        "mudiyuma": "can", "pannalama": "can", "kattalama": "can pay", "selutthalama": "can pay",
        "naal": "day", "naalukku": "per day", "thamadham": "late", "thamadha": "late", "enga": "where",
        "thaguthi": "eligibility", "tharuvanga": "give", "tharuvaangala": "give",
    },
}

_NATIVE_HINTS: dict[str, dict[str, str]] = {
    "te": {
        "ఫీజు": "fee", "ఫీజులు": "fees", "ఫీ": "fee", "ఎంత": "how much", "ఎంతమంది": "how many",
        "చెప్పు": "tell", "చెప్పండి": "tell", "చెప్పగలరు": "tell", "బాకీ": "pending", "బకాయి": "pending",
        "మొత్తం": "total", "చెల్లించారు": "paid", "చెల్లించింది": "paid", "చెల్లించాము": "paid",
        "చెల్లించలేదు": "not paid", "చెల్లించాలి": "to pay", "మిగిలింది": "pending", "మిగిలిన": "pending",
        "ఎప్పుడు": "when", "ఎప్పటివరకు": "until when", "చివరి": "last", "తేదీ": "date", "గడువు": "deadline",
        "హాస్టల్": "hostel", "వసతి": "hostel", "పరీక్ష": "exam", "పరీక్షల": "exam", "రవాణా": "transport",
        "బస్సు": "bus", "ట్యూషన్": "tuition", "స్కాలర్‌షిప్": "scholarship", "స్కాలర్షిప్": "scholarship",
        "రీఫండ్": "refund", "ఆలస్యం": "late", "జరిమానా": "fine", "రసీదు": "receipt", "చెల్లింపు": "payment",
        "నా": "my", "నాకు": "my", "పిల్లల": "child", "పిల్లలు": "children", "కుమారుడు": "child", "కుమార్తె": "child",
        "విద్యార్థి": "student", "కళాశాల": "college", "విభాగం": "department", "సెమిస్టర్": "semester",
        "సంవత్సరం": "year", "మొదటి": "first", "రెండవ": "second", "మూడవ": "third", "నాల్గవ": "fourth",
        "ఏమిటి": "what", "ఎలా": "how", "ఎందుకు": "why", "ఎవరు": "who", "ఉంది": "is", "ఉన్నాయి": "are",
        "నియమాలు": "rules", "విధానం": "policy", "వివరాలు": "details", "చూపించు": "show",
        "క్యాషన్": "caution", "కాషన్": "caution", "డిపాజిట్": "deposit", "డిపాజిట్టు": "deposit", "తిరిగి": "refund",
        "ఇస్తారా": "give", "ఇస్తారు": "give", "ఆలస్య": "late", "లేట్": "late", "రోజుకు": "per day", "రోజు": "day",
        "చెక్": "cheque", "చెక్కు": "cheque", "నగదు": "cash", "క్యాష్": "cash", "కార్డు": "card", "కార్డ్": "card",
        "డిమాండ్": "demand", "డ్రాఫ్ట్": "draft", "అడ్మిషన్": "admission", "ప్రవేశ": "admission", "లైబ్రరీ": "library",
        "గ్రంథాలయ": "library", "ల్యాబ్": "laboratory", "ప్రయోగశాల": "laboratory", "హాల్": "hall", "టికెట్": "ticket",
        "అర్హత": "eligibility", "ఆదాయం": "income", "ఉపకార": "scholarship", "కార్యాలయం": "office", "ఆఫీస్": "office",
        "సమయాలు": "timings", "సమయం": "time", "పద్ధతి": "method", "చేయవచ్చా": "can", "కట్టవచ్చా": "can pay",
        "కట్టాలి": "to pay", "శాతం": "percent", "ఎన్ని": "how many", "ఉపసంహరణ": "withdrawal",
    },
    "hi": {
        "फीस": "fee", "फ़ीस": "fee", "शुल्क": "fees", "कितना": "how much", "कितनी": "how much", "कितने": "how much",
        "बाकी": "pending", "बकाया": "pending", "जमा": "paid", "मेरा": "my", "मेरे": "my", "मेरी": "my",
        "बच्चा": "child", "बच्चे": "child", "बच्चों": "children", "बेटा": "child", "बेटी": "child", "कुल": "total",
        "बताओ": "tell", "बताइए": "tell", "बताएं": "tell", "आखिरी": "last", "अंतिम": "last", "तारीख": "date",
        "कब": "when", "तक": "until", "क्या": "what", "कौन": "which", "कौनसी": "which", "है": "is", "हैं": "are",
        "हॉस्टल": "hostel", "छात्रावास": "hostel", "परीक्षा": "exam", "परिवहन": "transport", "बस": "bus",
        "ट्यूशन": "tuition", "छात्रवृत्ति": "scholarship", "रिफंड": "refund", "वापसी": "refund", "देर": "late",
        "विलंब": "late", "जुर्माना": "fine", "रसीद": "receipt", "भुगतान": "payment", "छात्र": "student",
        "कॉलेज": "college", "महाविद्यालय": "college", "विभाग": "department", "सेमेस्टर": "semester", "वर्ष": "year",
        "पहला": "first", "पहली": "first", "दूसरा": "second", "तीसरा": "third", "चौथा": "fourth", "चुका": "paid",
        "दिया": "paid", "हुआ": "paid", "नियम": "rules", "नीति": "policy", "विवरण": "details", "दिखाओ": "show",
        "चेक": "cheque", "नकद": "cash", "कैश": "cash", "कार्ड": "card", "ड्राफ्ट": "draft", "डिमांड": "demand",
        "सकते": "can", "सकता": "can", "सकती": "can", "कैसे": "how", "प्रतिदिन": "per day", "रोज": "day",
        "दिन": "day", "प्रति": "per", "लेट": "late", "कॉशन": "caution", "कॉशन": "caution", "डिपॉजिट": "deposit",
        "जमानत": "deposit", "सिक्योरिटी": "security", "लाइब्रेरी": "library", "पुस्तकालय": "library",
        "प्रयोगशाला": "laboratory", "लैब": "laboratory", "प्रवेश": "admission", "एडमिशन": "admission",
        "पात्रता": "eligibility", "आय": "income", "प्रतिशत": "percent", "कार्यालय": "office", "ऑफिस": "office",
        "समय": "timings", "छूट": "waiver", "किराया": "fare", "हॉल": "hall", "टिकट": "ticket", "मिलेगा": "get",
    },
    "ta": {
        "கட்டணம்": "fee", "கட்டண": "fee", "எவ்வளவு": "how much", "எத்தனை": "how much", "சொல்லுங்கள்": "tell",
        "சொல்": "tell", "நிலுவை": "pending", "நிலுவையில்": "pending", "மீதம்": "pending", "மொத்தம்": "total",
        "மொத்த": "total", "செலுத்திய": "paid", "செலுத்தியது": "paid", "செலுத்தப்பட்டது": "paid",
        "செலுத்தவில்லை": "not paid", "செலுத்த": "to pay", "கடைசி": "last", "தேதி": "date", "எப்போது": "when",
        "வரை": "until", "வரைக்கும்": "until", "என்": "my", "எனது": "my", "எனக்கு": "my", "குழந்தை": "child",
        "குழந்தையின்": "child", "பிள்ளை": "child", "மகன்": "child", "மகள்": "child", "மாணவர்": "student",
        "மாணவியின்": "student", "கல்லூரி": "college", "விடுதி": "hostel", "தேர்வு": "exam", "போக்குவரத்து": "transport",
        "பேருந்து": "bus", "டியூஷன்": "tuition", "உதவித்தொகை": "scholarship", "திரும்ப": "refund",
        "தாமதம்": "late", "அபராதம்": "fine", "ரசீது": "receipt", "செலுத்துதல்": "payment", "துறை": "department",
        "செமஸ்டர்": "semester", "ஆண்டு": "year", "முதல்": "first", "இரண்டாம்": "second", "மூன்றாம்": "third",
        "நான்காம்": "fourth", "என்ன": "what", "எப்படி": "how", "ஏன்": "why", "யார்": "who", "உள்ளது": "is",
        "உள்ளன": "are", "விதிகள்": "rules", "கொள்கை": "policy", "விவரங்கள்": "details", "காட்டு": "show",
        "தாமத": "late", "நாளுக்கு": "per day", "நாள்": "day", "நாளைக்கு": "per day", "காசோலை": "cheque",
        "செக்": "cheque", "ரொக்கம்": "cash", "ரொக்க": "cash", "அட்டை": "card", "வைப்பு": "deposit",
        "டெபாசிட்": "deposit", "காஷன்": "caution", "நூலக": "library", "ஆய்வக": "laboratory", "சேர்க்கை": "admission",
        "தகுதி": "eligibility", "வருமான": "income", "சதவீத": "percent", "அலுவலக": "office", "நேர": "timings",
        "திரும்பப்": "refund", "பெற": "get", "கிடைக்குமா": "get", "முடியுமா": "can", "ஹால்": "hall",
        "டிக்கெட்": "ticket", "விலக": "withdraw",
    },
}

_ALL_HINTS: dict[str, dict[str, str]] = {}
for _lang in ("te", "hi", "ta"):
    merged = dict(_ROMANIZED_HINTS[_lang])
    merged.update(_NATIVE_HINTS[_lang])
    _ALL_HINTS[_lang] = merged

# Sort keys longest first so multi-character native words match before prefixes.
_COMPILED_HINTS = {
    lang: [(re.compile(r"(?<![\w\u0900-\u097F\u0B80-\u0BFF\u0C00-\u0C7F])" + re.escape(k) + r"(?![\w\u0900-\u097F\u0B80-\u0BFF\u0C00-\u0C7F])", re.IGNORECASE), v)
           for k, v in sorted(hints.items(), key=lambda kv: -len(kv[0]))]
    for lang, hints in _ALL_HINTS.items()
}


_NATIVE_WORD_RE = re.compile(r"[\u0900-\u097F\u0B80-\u0BFF\u0C00-\u0C7F\u200c\u200d]+")


def translate_query_terms(text: str, language: str | None = None) -> dict[str, Any]:
    """Produce an English 'hint' of a multilingual query via term substitution.

    This is not a full translation. It replaces known fee-domain terms (native
    or romanized) with their English canonical equivalents so that English
    document embeddings can match multilingual questions. Numerals, codes and
    unknown words are preserved.
    """
    from multilingual.language_detector import detect_language

    detection = detect_language(text)
    lang = normalize_language_code(language) if language else detection["language"]
    base = base_language_of(lang, detection.get("base_language"))
    if base == "en":
        return {"english_hint": text, "replacements": [], "coverage": 1.0, "base_language": "en", "method": "none_needed"}

    current = text or ""
    replacements: list[dict[str, str]] = []
    for pattern, english in _COMPILED_HINTS.get(base, []):
        def _sub(match: re.Match[str]) -> str:
            replacements.append({"source": match.group(0), "english": english})
            return english

        current = pattern.sub(_sub, current)
    # Second pass: Telugu/Tamil (and some Hindi) words carry case endings
    # ("தாமதக்", "குழந்தையின்"). A known native stem of >= 4 code points at the
    # start of a remaining native word counts as a match.
    stems = sorted((k for k in _NATIVE_HINTS.get(base, {}) if len(k) >= 4), key=len, reverse=True)

    def _stem_sub(match: re.Match[str]) -> str:
        word = match.group(0)
        for stem in stems:
            if word.startswith(stem):
                english = _NATIVE_HINTS[base][stem]
                replacements.append({"source": word, "english": english, "method": "stem_prefix"})
                return english
        return word

    current = _NATIVE_WORD_RE.sub(_stem_sub, current)
    current = re.sub(r"\s+", " ", current).strip()
    total_terms = len(re.findall(r"\w+", text or "", re.UNICODE))
    coverage = min(1.0, len(replacements) / max(1, total_terms))
    return {
        "english_hint": current,
        "replacements": replacements,
        "coverage": round(coverage, 3),
        "base_language": base,
        "method": "rule_based_term_dictionary",
        "note": "Partial translation only: replaces known fee-domain terms; unknown words stay as-is.",
    }


def translate_terms(english_terms: list[str], target_language: str | None) -> list[str]:
    """Translate canonical English labels to the target language (fallback English)."""
    lang = normalize_language_code(target_language)
    if lang == "mixed":
        lang = "te"
    out = []
    for term in english_terms:
        entry = TERM_TRANSLATIONS.get(term)
        out.append(entry.get(lang, entry.get("en", term)) if entry else term)
    return out


def get_term(key: str, language: str | None = None) -> str:
    lang = normalize_language_code(language)
    if lang not in ("en", "te", "hi", "ta"):
        lang = "en"
    entry = TERM_TRANSLATIONS.get(key)
    if entry:
        return entry.get(lang, entry["en"])
    return key.replace("_", " ").title()


def get_status_label(status: str, language: str | None = None) -> str:
    lang = normalize_language_code(language)
    if lang not in ("en", "te", "hi", "ta"):
        lang = "en"
    entry = STATUS_LABELS.get(status)
    if entry:
        return entry.get(lang, entry["en"])
    return status.replace("_", " ").title()


def t(key: str, language: str | None = None) -> str:
    """Localized response template lookup."""
    lang = normalize_language_code(language)
    if lang not in ("en", "te", "hi", "ta"):
        lang = "en"
    entry = RESPONSE_TEXTS.get(key)
    if not entry:
        return key
    return entry.get(lang, entry["en"])


def localize_category(category_code: str | None, category_name: str | None, language: str | None = None) -> str:
    """Category display name: localized label for known categories, else DB name."""
    lang = normalize_language_code(language)
    code = (category_code or "").lower()
    known = {
        "tuition": "tuition_fee", "exam": "examination_fee", "examination": "examination_fee",
        "hostel": "hostel_fee", "transport": "transport_fee", "library": "library_fee",
        "lab": "lab_fee", "laboratory": "lab_fee", "other": "other_fee", "admission": "admission_fee",
    }
    key = known.get(code)
    if key:
        return get_term(key, lang if lang != "mixed" else "en")
    return category_name or (category_code or "").title()


__all__ = [
    "translate_query_terms", "translate_terms", "get_term", "get_status_label", "t",
    "localize_category", "TERM_TRANSLATIONS", "RESPONSE_TEXTS", "STATUS_LABELS",
]
