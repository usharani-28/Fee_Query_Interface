"""Grounded response construction (intent detection, extractive fallback, localization).

When GEMINI_API_KEY is configured, the RAG chain asks Gemini to write the answer
strictly from the supplied context. Without a key, this module builds a
deterministic, strictly extractive answer:

  * Personal fee questions are answered only from the authorized PostgreSQL
    records of the selected student (amounts, paid, pending, deadlines).
  * Policy / general questions are answered only by quoting retrieved document
    passages (English source text) with page-level citations.
  * If neither source supports an answer, the exact localized "not found"
    sentence is returned. Nothing is invented.

The offline "translation" is template-based for the structured record answers;
document quotes stay in English with a localized extractive-mode note.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Any

from multilingual.translation import get_status_label, get_term, localize_category, t

# ---------------------------------------------------------------------------
# Localized answer templates (extractive fallback only)
# ---------------------------------------------------------------------------
ANSWER_TEMPLATES: dict[str, dict[str, str]] = {
    "pending": {
        "en": "The outstanding fee balance is {amount}.",
        "te": "బాకీ ఉన్న ఫీజు {amount}.",
        "hi": "बकाया शुल्क {amount} है।",
        "ta": "நிலுவைக் கட்டணம் {amount} ஆகும்.",
    },
    "paid": {
        "en": "The total fee paid so far is {amount}.",
        "te": "ఇప్పటివరకు చెల్లించిన మొత్తం ఫీజు {amount}.",
        "hi": "अब तक जमा किया गया कुल शुल्क {amount} है।",
        "ta": "இதுவரை செலுத்திய மொத்தக் கட்டணம் {amount}.",
    },
    "total": {
        "en": "The total fee recorded for this student is {amount}.",
        "te": "ఈ విద్యార్థికి నమోదైన మొత్తం ఫీజు {amount}.",
        "hi": "इस छात्र के लिए दर्ज कुल शुल्क {amount} है।",
        "ta": "இந்த மாணவருக்குப் பதிவான மொத்தக் கட்டணம் {amount}.",
    },
    "category": {
        "en": "The {category} recorded for this student is {amount}: {paid} paid and {pending} pending.",
        "te": "ఈ విద్యార్థికి {category} {amount} నమోదు కాగా, {paid} చెల్లించారు మరియు {pending} బాకీ ఉంది.",
        "hi": "इस छात्र के लिए {category} {amount} दर्ज है: {paid} जमा और {pending} बाकी है।",
        "ta": "இந்த மாணவருக்கு {category} {amount} பதிவாகியுள்ளது: {paid} செலுத்தப்பட்டு {pending} நிலுவையில் உள்ளது.",
    },
    "deadline": {
        "en": "The next fee deadline is {date} for {category}, with {outstanding} still outstanding.",
        "te": "తదుపరి ఫీజు చివరి తేదీ {date} ({category}), ఇంకా {outstanding} బాకీ ఉంది.",
        "hi": "अगली शुल्क अंतिम तारीख {date} ({category}) है, अभी {outstanding} बाकी है।",
        "ta": "அடுத்த கட்டணக் கடைசி தேதி {date} ({category}); இன்னும் {outstanding} நிலுவையில் உள்ளது.",
    },
    "deadline_overdue": {
        "en": "The fee deadline of {date} for {category} has passed, and {outstanding} is still outstanding.",
        "te": "{category} కి {date} చివరి తేదీ దాటిపోయింది, ఇంకా {outstanding} బాకీ ఉంది.",
        "hi": "{category} की {date} की अंतिम तारीख बीत चुकी है और अभी {outstanding} बाकी है।",
        "ta": "{category} கட்டணத்தின் கடைசி தேதி {date} கடந்துவிட்டது; இன்னும் {outstanding} நிலுவையில் உள்ளது.",
    },
    "payment_status": {
        "en": "The current fee status for this student is: {status}.",
        "te": "ఈ విద్యార్థికి ప్రస్తుత ఫీజు స్థితి: {status}.",
        "hi": "इस छात्र की वर्तमान शुल्क स्थिति है: {status}।",
        "ta": "இந்த மாணவரின் தற்போதைய கட்டண நிலை: {status}.",
    },
    "no_pending": {
        "en": "No fee payment is currently pending for this student; the recorded fee is fully paid.",
        "te": "ఈ విద్యార్థికి ప్రస్తుతం బాకీ ఫీజు లేదు; నమోదైన ఫీజు పూర్తిగా చెల్లించబడింది.",
        "hi": "इस छात्र की कोई शुल्क बाकी नहीं है; दर्ज शुल्क पूरा जमा हो चुका है।",
        "ta": "இந்த மாணவருக்கு தற்போது நிலுவைக் கட்டணம் இல்லை; பதிவான கட்டணம் முழுமையாகச் செலுத்தப்பட்டுள்ளது.",
    },
    "no_fee_structure": {
        "en": "No fee structure has been published for this student yet.",
        "te": "ఈ విద్యార్థికి ఇంకా ఫీజు నిర్మాణం విడుదల కాలేదు.",
        "hi": "इस छात्र के लिए अभी तक शुल्क संरचना प्रकाशित नहीं हुई है।",
        "ta": "இந்த மாணவருக்கு இன்னும் கட்டண அமைப்பு வெளியிடப்படவில்லை.",
    },
    "no_category": {
        "en": "No {category} is recorded for this student in the authorized fee records.",
        "te": "అధికృత ఫీజు రికార్డులలో ఈ విద్యార్థికి {category} నమోదు కాలేదు.",
        "hi": "अधिकृत शुल्क रिकॉर्ड में इस छात्र के लिए {category} दर्ज नहीं है।",
        "ta": "அதிகாரப்பூர்வ கட்டணப் பதிவுகளில் இந்த மாணவருக்கு {category} பதிவாகவில்லை.",
    },
    "greeting": {
        "en": "Hello! I can help with fee policies from official documents and your authorized fee records. Ask me about pending fees, tuition, hostel, transport, deadlines, receipts or refunds.",
        "te": "నమస్కారం! అధికారిక పత్రాలలోని ఫీజు విధానాలు మరియు మీ అధికృత ఫీజు రికార్డుల గురించి నేను సహాయం చేయగలను. బాకీ ఫీజు, ట్యూషన్, హాస్టల్, రవాణా, చివరి తేదీలు, రసీదులు లేదా రీఫండ్ గురించి అడగండి.",
        "hi": "नमस्ते! मैं आधिकारिक दस्तावेज़ों की शुल्क नीतियों और आपके अधिकृत शुल्क रिकॉर्ड के बारे में मदद कर सकता हूँ। बकाया शुल्क, ट्यूशन, हॉस्टल, परिवहन, अंतिम तारीख, रसीद या रिफंड के बारे में पूछें।",
        "ta": "வணக்கம்! அதிகாரப்பூர்வ ஆவணங்களின் கட்டணக் கொள்கைகள் மற்றும் உங்கள் அதிகாரப்பூர்வ கட்டணப் பதிவுகள் குறித்து நான் உதவ முடியும். நிலுவைக் கட்டணம், டியூஷன், விடுதி, போக்குவரத்து, கடைசி தேதிகள், ரசீதுகள் அல்லது திரும்பப் பெறுதல் பற்றி கேளுங்கள்.",
    },
    "thanks": {
        "en": "You're welcome! Feel free to ask if you need any other fee information.",
        "te": "స్వాగతం! మీకు మరేదైనా ఫీజు సమాచారం కావాలంటే అడగండి.",
        "hi": "आपका स्वागत है! यदि कोई अन्य शुल्क जानकारी चाहिए तो पूछें।",
        "ta": "வரவேற்கிறோம்! வேறு ஏதேனும் கட்டணத் தகவல் தேவைப்பட்டால் கேளுங்கள்.",
    },
    "history_empty": {
        "en": "No verified fee payment records are available for this student yet.",
        "te": "ఈ విద్యార్థికి ఇంకా ధృవీకరించిన ఫీజు చెల్లింపు రికార్డులు అందుబాటులో లేవు.",
        "hi": "इस छात्र के लिए अभी तक कोई सत्यापित शुल्क भुगतान रिकॉर्ड उपलब्ध नहीं है।",
        "ta": "இந்த மாணவருக்கு இன்னும் சரிபார்க்கப்பட்ட கட்டணச் செலுத்தல் பதிவுகள் இல்லை.",
    },
}

# Localized labels for the answer sections
SECTION_LABELS: dict[str, dict[str, str]] = {
    "direct_answer": {"en": "Direct answer", "te": "నేరుగా సమాధానం", "hi": "सीधा उत्तर", "ta": "நேரடி பதில்"},
    "fee_details": {"en": "Fee details", "te": "ఫీజు వివరాలు", "hi": "शुल्क विवरण", "ta": "கட்டண விவரங்கள்"},
    "recent_payments": {"en": "Recent verified payments", "te": "ఇటీవలి ధృవీకరించిన చెల్లింపులు", "hi": "हाल के सत्यापित भुगतान", "ta": "சமீபத்திய சரிபார்க்கப்பட்ட செலுத்துதல்கள்"},
}

LANGUAGE_NAMES = {"en": "English", "te": "Telugu", "hi": "Hindi", "ta": "Tamil"}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def format_inr(amount: float | Decimal | int | None) -> str:
    """Format an amount with Indian digit grouping, e.g. Rs 1,25,000.00."""
    value = Decimal(str(amount if amount is not None else 0)).quantize(Decimal("0.01"))
    sign = "-" if value < 0 else ""
    whole, frac = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        last3 = whole[-3:]
        rest = whole[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        whole = ",".join(groups + [last3])
    return f"₹{sign}{whole}.{frac}"


def format_date(iso_value: str | None) -> str:
    if not iso_value:
        return "N/A"
    try:
        d = date.fromisoformat(str(iso_value)[:10])
        return f"{d.day:02d} {MONTHS[d.month - 1]} {d.year}"
    except (ValueError, TypeError):
        return str(iso_value)


def _base_lang(language: str | None) -> str:
    return language if language in ("en", "te", "hi", "ta") else "en"


def answer_template(key: str, language: str | None, **kwargs: Any) -> str:
    lang = _base_lang(language)
    template = ANSWER_TEMPLATES.get(key, {}).get(lang) or ANSWER_TEMPLATES.get(key, {}).get("en", key)
    try:
        return template.format(**kwargs)
    except (KeyError, IndexError):
        return template


def section_label(key: str, language: str | None) -> str:
    lang = _base_lang(language)
    return SECTION_LABELS.get(key, {}).get(lang) or SECTION_LABELS.get(key, {}).get("en", key)


# ---------------------------------------------------------------------------
# Intent detection
# ---------------------------------------------------------------------------
GREETING_RE = re.compile(r"^\s*(hi|hello|hey|hai|namaste|namaskaram|namaskar|vanakkam|good\s+(?:morning|afternoon|evening))\b", re.IGNORECASE)
THANKS_RE = re.compile(r"\b(thanks|thank\s+you|dhanyavad|dhanyavadalu|dhanyavaad|nandri)\b", re.IGNORECASE)

DEADLINE_RE = re.compile(
    r"\b(?:last|final|due|closing|payment)\s+(?:date|day)\b|\bdeadlines?\b|\bwhen\s+(?:is|do|must|should)\b.*\b(?:pay|due|fee)\b|"
    r"\b(?:by\s+when|till\s+when|until\s+when)\b|\bdue\s+on\b|\bకడువు\b",
    re.IGNORECASE,
)
PENDING_RE = re.compile(
    r"\b(?:pending|outstanding|balance|unpaid|remaining|remains?|left|dues?|due\s+amount|to\s+be\s+paid)\b|"
    r"\bbak+i+\b|\bbakaya\b|నిలువ|బాకీ|బకాయి|మిగిలిన|మిగిలింది|बाकी|बकाया|நிலுவை|மீதம்|மீதி",
    re.IGNORECASE,
)
PAID_RE = re.compile(
    r"\b(?:paid|deposited|remitted|settled|amount\s+paid|total\s+paid|fees?\s+paid|"
    r"have\s+i\s+paid|did\s+i\s+pay|i\s+(?:have\s+)?paid|how\s+much\s+.*\bpay)\b|"
    r"చెల్లించ|చెల్లింపు|జమా|जमा|भुगतान|செலுத்த|செலுத்திய|செலுத்தப்பட்ட",
    re.IGNORECASE,
)
FEE_WORD_RE = re.compile(
    r"\b(?:fee|fees|amount|cost|charge|charges|paid|pay|payment|pending|balance|outstanding|due|total|how\s+much)\b|"
    r"ఫీజు|శుల్క|రుసుము|फीस|शुल्क|राशि|கட்டணம்|எவ்வளவு|ఎంత|कितन",
    re.IGNORECASE,
)
TOTAL_RE = re.compile(
    r"\b(?:total|overall|entire|full\s+fee|complete\s+fee|sum\s+of)\b|"
    r"\bmottam\b|\bmotham\b|\bkul\b|మొత్తం|कुल|மொத்த|மொத்தம்",
    re.IGNORECASE,
)
STATUS_RE = re.compile(
    r"\b(?:status|paid\s+or\s+not|dues?\s+cleared|no\s+dues?|all\s+paid|fully\s+paid)\b|"
    r"స్థితి|स्थिति|நிலை",
    re.IGNORECASE,
)
HISTORY_RE = re.compile(
    r"\b(?:payment\s+history|history|transactions?|receipts?|receipt\s+list|paid\s+list|list\s+of\s+payments|payments?\s+made)\b|"
    r"రసీదు|చరిత్ర|रसीद|इतिहास|रसीदें|ரசீது|வரலாறு",
    re.IGNORECASE,
)

CATEGORY_PATTERNS: dict[str, re.Pattern[str]] = {
    "tuition": re.compile(r"\btuition\b|ట్యూషన్|ట్యూషన|ट्यूशन|டியூஷன்", re.IGNORECASE),
    "exam": re.compile(r"\bexam(?:ination)?s?\b|పరీక్ష|परीक्षा|தேர்வு", re.IGNORECASE),
    "hostel": re.compile(r"\bhostel\b|\bhostels\b|హాస్టల్|హాస్టెల్|हॉस्टल|छात्रावास|விடுதி", re.IGNORECASE),
    "transport": re.compile(r"\btransport\b|\btransportation\b|\bbus\b|రవాణా|బస్సు|परिवहन|बस\b|போக்குவரத்து|பேருந்து", re.IGNORECASE),
    "library": re.compile(r"\blibrary\b|లైబ్రరీ|पुस्तकालय|நூலக", re.IGNORECASE),
    "lab": re.compile(r"\blab(?:oratory)?\b|ల్యాబ్|प्रयोगशाला|ஆய்வக", re.IGNORECASE),
    "admission": re.compile(r"\badmission\b|ప్రవేశ|प्रवेश|சேர்க்கை", re.IGNORECASE),
    "other": re.compile(r"\bother\s+(?:fee|fees|charges)\b|ఇతర\s*ఫీజు|अन्य\s+शुल्क|பிற\s+கட்டண", re.IGNORECASE),
}

DOC_INTENT_RE = re.compile(
    r"\b(?:refund|refunds|refundable|scholarship|scholarships|scholarship policy|late fee|late fees|late payment|"
    r"fine|fines|penalty|penalties|installment|installments|instalment|instalments|policy|policies|rules?|"
    r"guidelines?|withdraw|withdrawal|cancellation|cancel|concession|concessions|mess|caution deposit|"
    r"security deposit|deposit|fee structure|fee structures|breakdown|payment method|payment methods|"
    r"payment mode|payment modes|online payment|how\s+(?:to|can\s+i|do\s+i|should\s+i)\s+pay|"
    r"contact|office|timings?|routes?|required documents|academic calendar|important dates|brochure|"
    r"rules\s+and\s+regulations|regulation|registration fee|eligibility|scholarship eligibility)\b",
    re.IGNORECASE,
)

# Policy topics are institutional rules (documents), not the student's own balance,
# even when the question contains a payment word ("late fee for delayed payment").
POLICY_TOPIC_RE = re.compile(
    r"\blate\s+(?:fee|fees|payment|fine)\b|\bper\s+day\b|\bfine\b|\bpenalty\b|\brefund|\bscholarship|\bwaiver|"
    r"लेट\s*फीस|विलंब\s*शुल्क|देर\s+से\s+भुगतान|जुर्माना|रिफंड|वापसी|छात्रवृत्ति|"
    r"ఆలస్య|లేట్\s*ఫీజు|జరిమానా|రీఫండ్|వాపసు|స్కాలర్‌?షిప్|ఉపకార\s*వేతన|"
    r"தாமத|அபராத|திரும்பப்\s*பெற|உதவித்தொகை",
    re.IGNORECASE,
)
# "Can I pay by cheque / DD / card?" asks HOW fees are paid (payment guidelines),
# not how much this student has paid - even when it says "I" or "my".
PAYMENT_METHOD_RE = re.compile(
    r"\b(?:cheque|check|cheques|demand\s+drafts?|dd|cash|card|cards|debit|credit|upi|challan|net\s*banking|"
    r"online\s+payment|payment\s+(?:method|mode|option)s?|pay\s+(?:by|through|using|with|via|online)|"
    r"(?:can|could|may)\s+(?:i|we|parents?)\s+pay|how\s+(?:to|can\s+i|do\s+i|should\s+i)\s+pay)\b|"
    r"चेक|नकद|कैश|कार्ड|ड्राफ्ट|चालान|ऑनलाइन\s+भुगतान|చెక్|నగదు|క్యాష్|కార్డు|కార్డ్|డ్రాఫ్ట్|చలాన్|"
    r"காசோலை|செக்|ரொக்க|அட்டை|வரைவோலை",
    re.IGNORECASE,
)
# Fee sub-types that exist only in the institutional documents, never as a line in a
# student's own fee structure ("supplementary exam fee", "backlog fee per paper").
FEE_SUBTYPE_RE = re.compile(
    r"\b(?:supplementary|backlog|arrears?|re-?appear|revaluation|re-?evaluation|per\s+paper|late\s+exam(?:ination)?)\b|"
    r"సప్లిమెంటరీ|బ్యాక్‌?లాగ్|పునర్మూల్యాంకన|पूरक|सप्लीमेंटरी|बैकलॉग|पुनर्मूल्यांकन|துணைத்\s*தேர்வு|சப்ளிமெண்டரி|அரியர்",
    re.IGNORECASE,
)
PERSONAL_RE = re.compile(
    r"\b(?:my|mine|i|me|our|child'?s?|son'?s?|daughter'?s?|naa|na|mera|meri|mere|hamara|en|enoda)\b|"
    r"నా\b|నాకు|మా\b|మేము|मेरा|मेरी|मेरे|हमारा|हमारी|बच्चे|என்\b|என்னுடைய|எனது|குழந்தை",
    re.IGNORECASE,
)

DEPARTMENT_CODES: dict[str, str] = {
    "cse": "CSE", "ece": "ECE", "eee": "EEE", "mech": "MECH", "mechanical": "MECH", "civil": "CIVIL",
    "it": "IT", "aiml": "AIML", "ai&ml": "AIML", "ds": "DS", "csd": "CSD", "iot": "IOT", "mba": "MBA",
    "bba": "BBA", "bca": "BCA", "mca": "MCA", "btech": "BTECH", "mtech": "MTECH",
}
_DEPT_RE = re.compile(r"\b(" + "|".join(sorted((re.escape(k) for k in DEPARTMENT_CODES), key=len, reverse=True)) + r")\b", re.IGNORECASE)


def detect_intents(question: str, nlp_info: dict[str, Any], student=None) -> dict[str, Any]:
    """Detect fee intents from the normalized query + English term hint."""
    normalized = nlp_info.get("normalized") or question
    english_hint = (nlp_info.get("translation") or {}).get("english_hint") or ""
    combined = f"{normalized} {english_hint}".lower()

    greeting = bool(GREETING_RE.search(normalized))
    thanks = bool(THANKS_RE.search(combined)) or bool(THANKS_RE.search(normalized))
    categories = [code for code, pattern in CATEGORY_PATTERNS.items() if pattern.search(combined)]

    intents: dict[str, Any] = {
        "greeting": greeting and not any(k in combined for k in ("fee", "pending", "payment", "ఫీజు", "फीस", "கட்டணம்")),
        "thanks": thanks,
        "pending": bool(PENDING_RE.search(combined)),
        "paid": bool(PAID_RE.search(combined)),
        "total": bool(TOTAL_RE.search(combined)),
        "status": bool(STATUS_RE.search(combined)),
        "deadline": bool(DEADLINE_RE.search(combined)),
        "history": bool(HISTORY_RE.search(combined)),
        "categories": categories,
        "docs": bool(DOC_INTENT_RE.search(combined)),
        "other_department": False,
        "query_terms": [],
    }
    # Paid-history phrasing ("payment history") is a history request, not just a paid total.
    if intents["history"]:
        intents["paid"] = False

    # Deadlines are normally answered from the student's authorized due dates.
    # Generic policy deadlines (scholarship applications, refund withdrawal
    # windows, even/odd semester examination fee circular dates) come from documents.
    if intents["deadline"]:
        policy_deadline = bool(re.search(
            r"\b(?:scholarship|refund|withdraw(?:al|als|n)?|application|admission\s+deadline)\b", combined,
        )) or (
            bool(re.search(r"\bexam(?:ination)?\s+fee\b", combined))
            and bool(re.search(r"\b(?:even|odd)\s+semester\b|\bsemester\s+exam(?:ination)?\b", combined))
            and not re.search(r"\b(?:my|mine|our)\b", combined)
        )
        if policy_deadline:
            intents["deadline"] = False
            intents["docs"] = True
            # A policy deadline question (e.g. "last date for even semester exam fee")
            # is answered from documents, not from this student's fee categories.
            intents["categories"] = []
            categories = []
        else:
            intents["docs"] = False

    # Ask about a department that is not the selected student's own department -> document search.
    if student is not None:
        own_department = (student.department or "").lower()
        for match in _DEPT_RE.finditer(combined):
            code = DEPARTMENT_CODES.get(match.group(1).lower(), match.group(1).upper())
            own_matches = code.lower() in own_department or (
                code == "MECH" and "mechanical" in own_department
            ) or (code == "CSE" and "computer science" in own_department)
            if not own_matches:
                intents["other_department"] = True
                intents["docs"] = True
                break

    # Supplementary / backlog / revaluation fees are policy amounts, not the student's own lines.
    if FEE_SUBTYPE_RE.search(combined) and not intents["pending"] and not intents["history"]:
        intents["docs"] = True
        intents["categories"] = []
        categories = []
        for key in ("paid", "total", "status"):
            intents[key] = False

    # Payment-method questions are always answered from the payment guidelines.
    if PAYMENT_METHOD_RE.search(combined):
        intents["docs"] = True
        for key in ("paid", "total", "status", "history"):
            intents[key] = False

    # "What is the late fee per day?" / "देर से भुगतान पर लेट फीस?" -> policy document question.
    if POLICY_TOPIC_RE.search(combined) and not PERSONAL_RE.search(combined):
        intents["docs"] = True
        for key in ("paid", "total", "status"):
            intents[key] = False

    personal_intent = any(
        intents[key] for key in ("pending", "paid", "total", "status", "deadline", "history")
    )
    # A fee category word ("hostel", "library") refers to the student's records
    # only when the question is about money/fees. "Hostel curfew timing?" is a
    # policy/unknown question, not a request for the hostel fee amount.
    category_records = bool(categories) and bool(FEE_WORD_RE.search(combined))
    intents["records"] = personal_intent or category_records
    if intents.get("other_department"):
        intents["records"] = False

    # Query terms used for lexical sentence selection inside retrieved chunks.
    words = re.findall(r"[a-z]{3,}", f"{normalized} {english_hint}".lower())
    stop = {"the", "and", "for", "what", "how", "much", "many", "is", "are", "my", "our", "about", "does", "can", "you", "tell", "please", "with", "from", "this", "that", "there", "have", "has", "which", "when", "who", "why", "will", "would", "should", "could", "fee", "fees"}
    intents["query_terms"] = [w for w in dict.fromkeys(words) if w not in stop][:12]
    return intents


# ---------------------------------------------------------------------------
# Records context + answer builder
# ---------------------------------------------------------------------------
def build_records_context(summary: dict[str, Any] | None, payments: list[Any] | None = None) -> str:
    """Compact, factual context block for the LLM built only from DB rows."""
    if not summary:
        return ""
    student = summary["student"]
    lines = [
        f"STUDENT: {student['full_name']} | roll {student['roll_number']} | department {student['department']} | "
        f"academic year {student['academic_year']} | year of study {student['year_of_study']} | semester {student['semester']}",
    ]
    if not summary.get("has_fee_structure"):
        lines.append("No fee structure has been published for this student yet.")
        return "\n".join(lines)
    lines.extend([
        f"TOTAL FEE: {format_inr(summary['total_fee'])}",
        f"TOTAL PAID (verified fee-office records): {format_inr(summary['total_paid'])}",
        f"OUTSTANDING: {format_inr(summary['outstanding'])}",
        f"STATUS: {summary['status']}",
        f"AS OF: {summary.get('generated_on')}",
    ])
    next_due = summary.get("next_due_date")
    if next_due:
        lines.append(f"NEXT DEADLINE: {next_due.get('due_date')} for {next_due.get('category')} ({format_inr(next_due.get('outstanding'))} outstanding)")
    lines.append("FEE CATEGORIES:")
    for cat in summary.get("categories", []):
        lines.append(
            f"- {cat['category_name']} ({cat['category_code']}): amount {format_inr(cat['amount'])}, "
            f"paid {format_inr(cat['paid'])}, outstanding {format_inr(cat['outstanding'])}, "
            f"due {cat['due_date'] or 'not set'}, status {cat['status']}"
        )
    if payments:
        lines.append("RECENT VERIFIED PAYMENTS (most recent first):")
        for p in payments[:5]:
            lines.append(
                f"- {p.payment_date.isoformat()}: {format_inr(p.amount)} for "
                f"{p.category.name if p.category else 'General'}; method {p.payment_method}; "
                f"reference {p.reference_number}; status {p.status}"
            )
    else:
        lines.append("RECENT VERIFIED PAYMENTS: none recorded.")
    return "\n".join(lines)


def _details_lines(summary: dict[str, Any], lang: str, include_categories: list[dict[str, Any]] | None = None) -> list[str]:
    student = summary["student"]
    status = summary["status"]
    status_text = get_status_label(status if status in ("paid", "partial", "unpaid", "overdue") else "unpaid", lang)
    lines = [
        f"{t('for_student', lang)}: {student['full_name']} ({student['roll_number']})",
        f"{get_term('total_fee', lang)}: {format_inr(summary['total_fee'])}",
        f"{get_term('total_paid', lang)}: {format_inr(summary['total_paid'])}",
        f"{get_term('outstanding', lang)}: {format_inr(summary['outstanding'])}",
        f"{get_term('payment_status', lang)}: {status_text}",
    ]
    next_due = summary.get("next_due_date")
    if next_due:
        lines.append(
            f"{get_term('deadline', lang)}: {format_date(next_due['due_date'])} "
            f"({localize_category(next_due.get('category_code'), next_due.get('category'), lang)} - {format_inr(next_due.get('outstanding'))})"
        )
    for cat in include_categories or []:
        cat_label = localize_category(cat.get("category_code"), cat.get("category_name"), lang)
        status_label = get_status_label(cat.get("status", "unpaid"), lang)
        due = f" | {get_term('deadline', lang)}: {format_date(cat.get('due_date'))}" if cat.get("due_date") else ""
        lines.append(
            f"- {cat_label}: {format_inr(cat['amount'])} | {t('paid_label', lang)}: {format_inr(cat['paid'])} | "
            f"{t('pending_label', lang)}: {format_inr(cat['outstanding'])}{due} | {status_label}"
            + (" (OVERDUE)" if cat.get("overdue") else "")
        )
    return lines


def build_records_answer(summary: dict[str, Any] | None, intents: dict[str, Any], language: str,
                         payments: list[Any] | None = None) -> dict[str, Any] | None:
    """Deterministic answer built ONLY from authorized student fee records.

    Returns None when the records cannot answer (e.g. the requested fee category
    is not recorded for this student).
    """
    if not summary:
        return None
    lang = _base_lang(language)
    if not summary.get("has_fee_structure"):
        return {
            "text": "\n".join([
                f"{section_label('direct_answer', lang)}: {answer_template('no_fee_structure', lang)}",
                f"{t('source', lang)}: {t('records_source', lang)}",
            ]),
            "records_used": True, "used_passages": [], "kind": "no_fee_structure",
        }

    outstanding = Decimal(str(summary["outstanding"]))
    categories = summary.get("categories", [])
    matched_categories: list[dict[str, Any]] = []
    for code in intents.get("categories", []):
        matched_categories.extend([c for c in categories if (c.get("category_code") or "").lower() == code])
    # De-duplicate categories
    seen = set()
    matched_categories = [c for c in matched_categories if not (c["category_id"] in seen or seen.add(c["category_id"]))]

    direct_answer: str | None = None
    detail_categories: list[dict[str, Any]] = []
    kind = ""

    if intents.get("deadline"):
        next_due = summary.get("next_due_date")
        if not next_due:
            if outstanding <= 0:
                direct_answer = answer_template("no_pending", lang)
                kind = "no_pending"
            else:
                direct_answer = answer_template("pending", lang, amount=format_inr(outstanding))
                kind = "pending"
        else:
            overdue = bool(next_due.get("overdue"))
            direct_answer = answer_template(
                "deadline_overdue" if overdue else "deadline", lang,
                date=format_date(next_due.get("due_date")),
                category=localize_category(next_due.get("category_code"), next_due.get("category"), lang),
                outstanding=format_inr(next_due.get("outstanding")),
            )
            kind = "deadline"
        detail_categories = [c for c in categories if c["outstanding"] > 0][:6]
    elif intents.get("categories"):
        if not matched_categories:
            return None  # requested category not in this student's records -> try documents
        cat = matched_categories[0]
        cat_label = localize_category(cat.get("category_code"), cat.get("category_name"), lang)
        direct_answer = answer_template(
            "category", lang, category=cat_label, amount=format_inr(cat["amount"]),
            paid=format_inr(cat["paid"]), pending=format_inr(cat["outstanding"]),
        )
        kind = "category"
        detail_categories = matched_categories
    elif intents.get("pending"):
        if outstanding <= 0:
            direct_answer = answer_template("no_pending", lang)
            kind = "no_pending"
        else:
            direct_answer = answer_template("pending", lang, amount=format_inr(outstanding))
            kind = "pending"
        detail_categories = [c for c in categories if c["outstanding"] > 0][:6]
    elif intents.get("paid"):
        direct_answer = answer_template("paid", lang, amount=format_inr(summary["total_paid"]))
        kind = "paid"
        detail_categories = categories[:6]
    elif intents.get("total"):
        direct_answer = answer_template("total", lang, amount=format_inr(summary["total_fee"]))
        kind = "total"
        detail_categories = categories[:6]
    elif intents.get("status"):
        status = summary["status"]
        status_text = get_status_label(status if status in ("paid", "partial", "unpaid", "overdue") else "unpaid", lang)
        direct_answer = answer_template("payment_status", lang, status=status_text)
        kind = "status"
        detail_categories = [c for c in categories if c["outstanding"] > 0][:6]
    elif intents.get("history"):
        if not payments:
            direct_answer = answer_template("history_empty", lang)
        else:
            direct_answer = (
                f"{answer_template('paid', lang, amount=format_inr(summary['total_paid']))} "
                f"{section_label('recent_payments', lang)}:"
            )
        kind = "history"
        detail_categories = []
    else:
        return None

    lines: list[str] = []
    if kind == "history" and payments:
        lines.append(f"{section_label('direct_answer', lang)}: {direct_answer}")
        for p in payments[:5]:
            cat_label = localize_category(
                (p.category.code if p.category else None), (p.category.name if p.category else "General"), lang
            )
            lines.append(
                f"- {format_date(p.payment_date.isoformat())} | {cat_label} | {format_inr(p.amount)} | "
                f"{p.payment_method.replace('_', ' ')} | {p.reference_number} | {get_status_label('paid', lang)}"
            )
        lines.append(f"{get_term('total_paid', lang)}: {format_inr(summary['total_paid'])}")
    else:
        lines.append(f"{section_label('direct_answer', lang)}: {direct_answer}")
    lines.append(section_label("fee_details", lang) + ":")
    lines.extend(_details_lines(summary, lang, detail_categories if kind != "history" else []))
    lines.append(f"{t('source', lang)}: {t('records_source', lang)}")
    lines.append(t("payment_record_note", lang))

    return {
        "text": "\n".join(lines),
        "records_used": True,
        "used_passages": [],
        "kind": kind,
        "direct_answer": direct_answer,
        "outstanding": float(outstanding),
    }


# ---------------------------------------------------------------------------
# Document (extractive) answer builder
# ---------------------------------------------------------------------------
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+")
_DEMO_LABEL_SENT_RE = re.compile(r"^Fictional\b.*\b(?:academic project|demonstration data)\b", re.IGNORECASE)


def _clean_snippet_sentence(sentence: str) -> str:
    text = re.sub(r"\s+", " ", sentence or "").strip()
    text = re.sub(r"^EDUCATION FEE QUERY ASSISTANT\s*\|\s*DEMONSTRATION DOCUMENT \(FICTIONAL\)\s*", "", text,
                  flags=re.IGNORECASE)
    # PDF section headings get glued to the next sentence ("Hostel, Transport and Caution
    # Deposit Refunds Hostel fee is refunded ..."). Drop a leading Title Case run when a
    # normal sentence ("Hostel fee is ...") follows it.
    heading = _GLUED_HEADING_RE.match(text)
    if heading and len(text[heading.end():].split()) >= 6:
        text = text[heading.end():]
    return text.strip()


_GLUED_HEADING_RE = re.compile(
    r"^(?:\d+\.\s*)?(?:(?:[A-Z][a-z]+|and|of|for|the|&)(?:,)?\s+){1,7}(?=[A-Z][a-z]*\s+[a-z])"
)


_ABBREVIATION_RE = re.compile(r"\b(Rs|No|Dr|Mr|Mrs|Ms|Smt|Sri|Prof)\.", re.IGNORECASE)


def _split_sentences_keep_amounts(text: str) -> list[str]:
    """Sentence split that does not break "Rs. 90,000" or similar abbreviations."""
    protected = _ABBREVIATION_RE.sub(lambda m: m.group(1) + "<dot>", text)
    parts = [p.replace("<dot>", ".") for p in _SENTENCE_SPLIT_RE.split(protected) if p and p.strip()]
    return [p.strip() for p in parts]


_PHRASE_STOP = {"what", "is", "the", "a", "an", "of", "for", "to", "in", "on", "my", "how", "much", "are",
                "do", "does", "i", "can", "there", "any", "and", "or", "be", "will", "it", "this", "that",
                "when", "where", "which", "who", "if", "at", "by", "with", "from", "me", "we", "you", "should"}


def query_phrases(query_text: str | None) -> list[str]:
    """Adjacent word pairs of the (English-hint) question, e.g. 'late fee', 'per day'."""
    words = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", (query_text or "").lower())
    return [f"{a} {b}" for a, b in zip(words, words[1:])
            if a not in _PHRASE_STOP and b not in _PHRASE_STOP and len(a) + len(b) >= 5]


def _term_hit(term: str, sentence_low: str) -> bool:
    # light stemming: "required" matches "requires", "refund" matches "refundable"
    stem = term if len(term) <= 5 else term[: max(5, len(term) - 2)]
    return re.search(rf"\b{re.escape(stem)}", sentence_low) is not None


def _sentence_score(sentence_low: str, terms: list[str], phrases: list[str],
                    weights: dict[str, float] | None = None) -> float:
    """Matched query words weighted by rarity (IDF over candidate sentences) + 1 per matched phrase."""
    weights = weights or {}
    words = sum(weights.get(term, 1.0) for term in terms if _term_hit(term, sentence_low))
    return words + sum(1.0 for ph in phrases if ph in sentence_low)


def term_weights(texts: list[str], terms: list[str]) -> dict[str, float]:
    """IDF weights of query terms over the candidate sentences: rare words identify the answer."""
    import math

    sentences = [s.lower() for t in texts for s in _split_sentences_keep_amounts(re.sub(r"\s+", " ", t or ""))]
    n = max(1, len(sentences))
    return {term: 1.0 + math.log((n + 1) / (1 + sum(1 for s in sentences if _term_hit(term, s)))) for term in terms}


def _best_snippet(content: str, query_terms: list[str], max_chars: int = 420,
                  phrases: list[str] | None = None, weights: dict[str, float] | None = None) -> str:
    collapsed = re.sub(r"\s+", " ", content or "").strip()
    cleaned_sentences: list[str] = []
    for raw in _split_sentences_keep_amounts(collapsed):
        cleaned = _clean_snippet_sentence(raw)
        if not cleaned or _DEMO_LABEL_SENT_RE.match(cleaned):
            continue
        cleaned_sentences.append(cleaned)
    sentences = cleaned_sentences
    if not sentences:
        return ""
    terms = [term.lower() for term in (query_terms or []) if len(term) >= 3]
    ignore = {"fee", "fees", "student", "students", "college", "institute", "academic", "year"}
    terms = [t for t in terms if t not in ignore]

    # Short heading/title fragments ("1. Scope", "Fee Refund Policy 2026-2027")
    # make poor answers; prefer complete sentences with at least 6 words.
    informative = [i for i, s in enumerate(sentences) if len(s.split()) >= 6]
    pool = informative or list(range(len(sentences)))
    scored = []
    for pos, i in enumerate(pool):
        low = sentences[i].lower()
        overlap = _sentence_score(low, terms, phrases or [], weights)
        scored.append((overlap, -i, pos, i))
    best = max(scored)
    if best[0] > 0:
        idx = best[3]
        # Add the next informative sentence when it fits (keeps the quote contiguous).
        chosen = [idx]
        for j in range(idx + 1, len(sentences)):
            if j in pool:
                chosen.append(j)
                break
        text = " ".join(sentences[j] for j in chosen)
    else:
        text = " ".join(sentences[i] for i in pool[:2])
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0] + "…"
    return text


def _passage_overlap(passage: dict[str, Any], terms: list[str]) -> int:
    content = (passage.get("content") or "").lower()
    ignore = {"fee", "fees", "student", "students", "college", "institute", "academic", "year", "policy", "what", "much"}
    return sum(1 for term in terms if len(term) >= 3 and term not in ignore and term in content)


_RANK_IGNORE = {"fee", "fees", "student", "students", "college", "institute", "academic", "year", "policy", "what", "much"}


def _best_sentence_score(passage: dict[str, Any], terms: list[str], phrases: list[str],
                         weights: dict[str, float] | None = None) -> float:
    useful = [t for t in terms if len(t) >= 3 and t not in _RANK_IGNORE]
    collapsed = re.sub(r"\s+", " ", passage.get("content") or "")
    return max((_sentence_score(s.lower(), useful, phrases, weights) for s in _split_sentences_keep_amounts(collapsed)),
               default=0.0)


def build_docs_answer(passages: list[dict[str, Any]], language: str, query_terms: list[str] | None = None,
                      query_text: str | None = None) -> dict[str, Any] | None:
    """Quote retrieved document passages verbatim (no rewriting, no invention)."""
    if not passages:
        return None
    lang = _base_lang(language)
    terms = [t.lower() for t in (query_terms or [])]
    phrases = query_phrases(query_text)
    weights = term_weights([p.get("content") or "" for p in passages], [t for t in terms if t not in _RANK_IGNORE])
    # Pick the passage holding the single best-matching sentence (rare words such as
    # "CGPA" and phrases such as "per day" weigh most), then overlap, then semantic score.
    ranked = sorted(
        enumerate(passages),
        key=lambda pair: (round(_best_sentence_score(pair[1], terms, phrases, weights), 3), _passage_overlap(pair[1], terms),
                          float(pair[1].get("score") or 0.0), -pair[0]),
        reverse=True,
    )
    ordered = [p for _, p in ranked]
    primary_passage = ordered[0]
    primary = _best_snippet(primary_passage.get("content", ""), terms, phrases=phrases, weights=weights)
    if not primary:
        return None

    supporting: list[tuple[dict[str, Any], str]] = []
    seen_snippets = {primary}
    # Passages whose content shares none of the query's substantive terms
    # (e.g. only the generic word "policy") are not offered as extra detail.
    support_terms = [t for t in terms if t not in ("policy", "policies", "rule", "rules", "guideline", "guidelines")]
    if support_terms:
        for p in ordered[1:]:
            if len(supporting) >= 2:
                break
            if _passage_overlap(p, support_terms) == 0:
                continue
            snippet = _best_snippet(p.get("content", ""), terms, max_chars=300, phrases=phrases, weights=weights)
            if not snippet or snippet in seen_snippets:
                continue
            # Skip passages whose snippet is already contained in the primary answer.
            if snippet in primary or primary in snippet:
                continue
            seen_snippets.add(snippet)
            supporting.append((p, snippet))

    used_passages = [primary_passage] + [p for p, _ in supporting]
    lines: list[str] = [f"{section_label('direct_answer', lang)}: {primary}"]
    if lang != "en":
        lines.append(t("extractive_note", lang))
    if supporting:
        lines.append(f"{section_label('fee_details', lang)}:")
        for i, (p, snippet) in enumerate(supporting, start=2):
            lines.append(f"- {snippet} [Source D{i}: {p.get('source_label')}]")
    lines.append(f"{t('source', lang)}: " + "; ".join(
        f"[Source D{i}] {p.get('source_label')}" + (f" (similarity {p.get('score')})" if p.get("score") is not None else "")
        for i, p in enumerate(used_passages, start=1)
    ))
    return {"text": "\n".join(lines), "used_passages": used_passages, "primary_quote": primary}


def build_docs_sources(passages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, Any]] = set()
    sources: list[dict[str, Any]] = []
    for p in passages:
        key = (p.get("document_id"), p.get("source_label"))
        if key in seen:
            continue
        seen.add(key)
        sources.append({
            "type": "document", "label": p.get("source_label") or p.get("document_title") or "Fee document",
            "document_id": p.get("document_id"), "chunk_id": p.get("chunk_id"), "filename": p.get("filename"),
            "title": p.get("document_title"), "page": p.get("page_number"), "category": p.get("category"),
            "score": p.get("score"), "academic_year": p.get("academic_year"),
        })
    return sources


def build_records_source(summary: dict[str, Any], language: str) -> dict[str, Any]:
    student = summary["student"]
    return {
        "type": "records",
        "label": t("records_source", _base_lang(language)),
        "student_id": student["id"],
        "roll_number": student["roll_number"],
        "detail": f"{student['full_name']} ({student['roll_number']})",
    }


# ---------------------------------------------------------------------------
# Suggested questions (localized)
# ---------------------------------------------------------------------------
SUGGESTIONS: dict[str, list[str]] = {
    "en": ["How much fee is pending?", "What is my total fee and paid amount?", "What is the last date for fee payment?",
           "What is the refund policy?", "What is the late fee policy?"],
    "te": ["ఎంత ఫీజు బాకీ ఉంది?", "నా మొత్తం ఫీజు మరియు చెల్లించిన మొత్తం ఎంత?", "ఫీజు చెల్లింపు చివరి తేదీ ఎప్పుడు?",
           "రీఫండ్ విధానం ఏమిటి?", "ఆలస్యం ఫీజు విధానం ఏమిటి?"],
    "hi": ["कितनी फीस बाकी है?", "मेरी कुल फीस और जमा राशि कितनी है?", "फीस भुगतान की अंतिम तारीख कब है?",
           "रिफंड नीति क्या है?", "विलंब शुल्क नीति क्या है?"],
    "ta": ["எவ்வளவு கட்டணம் நிலுவையில் உள்ளது?", "என் மொத்தக் கட்டணமும் செலுத்திய தொகையும் என்ன?", "கட்டணம் செலுத்த கடைசி தேதி எப்போது?",
           "திரும்பப் பெறும் கொள்கை என்ன?", "தாமதக் கட்டணக் கொள்கை என்ன?"],
}


def suggested_questions(language: str | None) -> list[str]:
    return list(SUGGESTIONS.get(_base_lang(language), SUGGESTIONS["en"]))


def not_found_text(language: str | None) -> str:
    return t("not_found", _base_lang(language))


__all__ = [
    "detect_intents", "build_records_context", "build_records_answer", "build_docs_answer",
    "build_docs_sources", "build_records_source", "suggested_questions", "not_found_text",
    "format_inr", "format_date", "ANSWER_TEMPLATES", "SUGGESTIONS", "LANGUAGE_NAMES",
]
