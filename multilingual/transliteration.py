"""Rule-based romanization (native script -> Latin) and domain transliteration.

Two directions are supported:
  * romanize(native_text) -> readable Latin transliteration using Unicode offsets.
    Works for Telugu, Devanagari (Hindi), Tamil. Latin letters/digits pass through.
  * transliterate_roman_to_native(latin_text, language) -> best-effort native
    script for a curated fee-domain vocabulary (e.g. "fee entha" -> "ఫీజు ఎంత").

Honest limitations: romanization is a lossy academic transliteration (no
schwa-deletion rules for Hindi), and reverse transliteration is lexicon-based;
words outside the lexicon are preserved as-is rather than guessed.
"""
from __future__ import annotations

import re
from typing import Any

# ---------------------------------------------------------------------------
# Unicode offset tables
# ---------------------------------------------------------------------------
_DEVA = {
    "independent": {
        0x0905: "a", 0x0906: "aa", 0x0907: "i", 0x0908: "ii", 0x0909: "u", 0x090A: "uu",
        0x090B: "ri", 0x090D: "e", 0x090E: "ai", 0x090F: "e", 0x0910: "ai", 0x0911: "o",
        0x0912: "o", 0x0913: "o", 0x0914: "au",
    },
    "consonants": {
        0x0915: "k", 0x0916: "kh", 0x0917: "g", 0x0918: "gh", 0x0919: "ng", 0x091A: "ch",
        0x091B: "chh", 0x091C: "j", 0x091D: "jh", 0x091E: "ny", 0x091F: "t", 0x0920: "th",
        0x0921: "d", 0x0922: "dh", 0x0923: "n", 0x0924: "t", 0x0925: "th", 0x0926: "d",
        0x0927: "dh", 0x0928: "n", 0x0929: "n", 0x092A: "p", 0x092B: "ph", 0x092C: "b",
        0x092D: "bh", 0x092E: "m", 0x092F: "y", 0x0930: "r", 0x0931: "r", 0x0932: "l",
        0x0933: "l", 0x0934: "l", 0x0935: "v", 0x0936: "sh", 0x0937: "sh", 0x0938: "s", 0x0939: "h",
    },
    "matras": {
        0x093E: "aa", 0x093F: "i", 0x0940: "ii", 0x0941: "u", 0x0942: "uu", 0x0943: "ri",
        0x0944: "ri", 0x0945: "e", 0x0946: "e", 0x0947: "e", 0x0948: "ai", 0x0949: "o",
        0x094A: "o", 0x094B: "o", 0x094C: "au",
    },
    "virama": 0x094D,
    "signs": {0x0902: "n", 0x0903: "h", 0x093C: "", 0x093D: ""},
}

_TELUGU = {
    "independent": {
        0x0C05: "a", 0x0C06: "aa", 0x0C07: "i", 0x0C08: "ii", 0x0C09: "u", 0x0C0A: "uu",
        0x0C0B: "ru", 0x0C0C: "ruu", 0x0C0D: "lu", 0x0C0E: "luu", 0x0C0F: "e", 0x0C10: "ee",
        0x0C11: "ai", 0x0C12: "o", 0x0C13: "oo", 0x0C14: "au",
    },
    "consonants": {
        0x0C15: "k", 0x0C16: "kh", 0x0C17: "g", 0x0C18: "gh", 0x0C19: "ng", 0x0C1A: "ch",
        0x0C1B: "chh", 0x0C1C: "j", 0x0C1D: "jh", 0x0C1E: "ny", 0x0C1F: "t", 0x0C20: "th",
        0x0C21: "d", 0x0C22: "dh", 0x0C23: "n", 0x0C24: "t", 0x0C25: "th", 0x0C26: "d",
        0x0C27: "dh", 0x0C28: "n", 0x0C2A: "p", 0x0C2B: "ph", 0x0C2C: "b", 0x0C2D: "bh",
        0x0C2E: "m", 0x0C2F: "y", 0x0C30: "r", 0x0C31: "r", 0x0C32: "l", 0x0C33: "l",
        0x0C34: "l", 0x0C35: "v", 0x0C36: "sh", 0x0C37: "sh", 0x0C38: "s", 0x0C39: "h",
        0x0C3A: "l", 0x0C3B: "l", 0x0C3C: "r", 0x0C3D: "r",
    },
    "matras": {
        0x0C3E: "aa", 0x0C3F: "i", 0x0C40: "ii", 0x0C41: "u", 0x0C42: "uu", 0x0C43: "ru",
        0x0C44: "ruu", 0x0C46: "e", 0x0C47: "ee", 0x0C48: "ai", 0x0C49: "ai", 0x0C4A: "o",
        0x0C4B: "oo", 0x0C4C: "au",
    },
    "virama": 0x0C4D,
    "signs": {0x0C00: "a", 0x0C02: "n", 0x0C03: "h", 0x0C55: "", 0x0C56: ""},
}

_TAMIL = {
    "independent": {
        0x0B85: "a", 0x0B86: "aa", 0x0B87: "i", 0x0B88: "ii", 0x0B89: "u", 0x0B8A: "uu",
        0x0B8E: "e", 0x0B8F: "ee", 0x0B90: "ai", 0x0B92: "o", 0x0B93: "oo", 0x0B94: "au",
        0x0B83: "h",
    },
    "consonants": {
        0x0B95: "k", 0x0B99: "ng", 0x0B9A: "ch", 0x0B9C: "j", 0x0B9E: "ny", 0x0B9F: "t",
        0x0BA3: "n", 0x0BA4: "th", 0x0BA8: "n", 0x0BA9: "n", 0x0BAA: "p", 0x0BAE: "m",
        0x0BAF: "y", 0x0BB0: "r", 0x0BB1: "r", 0x0BB2: "l", 0x0BB3: "l", 0x0BB4: "l",
        0x0BB5: "v", 0x0BB6: "sh", 0x0BB7: "sh", 0x0BB8: "s", 0x0BB9: "h",
    },
    "matras": {
        0x0BBE: "aa", 0x0BBF: "i", 0x0BC0: "ii", 0x0BC1: "u", 0x0BC2: "uu", 0x0BC6: "e",
        0x0BC7: "ee", 0x0BC8: "ai", 0x0BCA: "o", 0x0BCB: "oo", 0x0BCC: "au",
    },
    "virama": 0x0BCD,
    "signs": {0x0B82: "n"},
}

_TABLES = [_DEVA, _TELUGU, _TAMIL]


def _romanize_native(text: str) -> str:
    out: list[str] = []
    inherent_pending = False
    for ch in text:
        cp = ord(ch)
        table = None
        for candidate in _TABLES:
            if cp in candidate["consonants"] or cp in candidate["independent"] or cp in candidate["matras"] or cp == candidate["virama"] or cp in candidate["signs"]:
                table = candidate
                break
        if table is None:
            if inherent_pending:
                out.append("a")
                inherent_pending = False
            out.append(ch)
            continue
        if cp in table["consonants"]:
            if inherent_pending:
                out.append("a")
            out.append(table["consonants"][cp])
            inherent_pending = True
        elif cp in table["matras"]:
            out.append(table["matras"][cp])
            inherent_pending = False
        elif cp == table["virama"]:
            inherent_pending = False
        else:
            if inherent_pending:
                out.append("a")
                inherent_pending = False
            if cp in table["independent"]:
                out.append(table["independent"][cp])
            elif cp in table["signs"]:
                out.append(table["signs"][cp])
    if inherent_pending:
        out.append("a")
    return "".join(out)


def romanize(text: str) -> dict[str, Any]:
    """Transliterate native-script text to Latin characters (lowercase)."""
    original = text or ""
    romanized = _romanize_native(original).lower()
    romanized = re.sub(r"[ \t]+", " ", romanized).strip()
    changed = any(ord(c) > 0x0900 for c in original)
    return {
        "original": original,
        "romanized": romanized,
        "changed": changed,
        "method": "unicode_offset_rule_based",
    }


# ---------------------------------------------------------------------------
# Domain lexicon: romanized / English -> native script (best effort)
# ---------------------------------------------------------------------------
_ENGLISH_TO_NATIVE: dict[str, dict[str, str]] = {
    "te": {
        "fee": "ఫీజు", "fees": "ఫీజులు", "tuition": "ట్యూషన్", "total": "మొత్తం", "mottam": "మొత్తం",
        "hostel": "హాస్టల్", "exam": "పరీక్ష", "examination": "పరీక్ష", "transport": "రవాణా", "bus": "బస్సు",
        "library": "లైబ్రరీ", "semester": "సెమిస్టర్", "year": "సంవత్సరం", "first": "మొదటి", "second": "రెండవ",
        "third": "మూడవ", "fourth": "నాల్గవ", "paid": "చెల్లించారు", "pending": "బాకీ", "balance": "బాకీ",
        "deadline": "చివరి తేదీ", "date": "తేదీ", "last": "చివరి", "student": "విద్యార్థి", "college": "కళాశాల",
        "payment": "చెల్లింపు", "receipt": "రసీదు", "scholarship": "స్కాలర్‌షిప్", "refund": "రీఫండ్",
        "late": "ఆలస్యం", "fine": "జరిమానా", "entha": "ఎంత", "enta": "ఎంత", "cheppu": "చెప్పు",
        "cheppandi": "చెప్పండి", "baki": "బాకీ", "baaki": "బాకీ", "naku": "నాకు", "na": "నా", "my": "నా",
        "child": "పిల్లల", "children": "పిల్లల", "paid_amount": "చెల్లించిన మొత్తం", "when": "ఎప్పుడు",
        "eppudu": "ఎప్పుడు", "how": "ఎలా", "much": "ఎంత", "what": "ఏమిటి", "emi": "ఏమిటి", "total_fee": "మొత్తం ఫీజు",
    },
    "hi": {
        "fee": "फीस", "fees": "फीस", "tuition": "ट्यूशन", "total": "कुल", "kul": "कुल", "hostel": "हॉस्टल",
        "exam": "परीक्षा", "examination": "परीक्षा", "transport": "परिवहन", "bus": "बस", "library": "पुस्तकालय",
        "semester": "सेमेस्टर", "year": "वर्ष", "first": "पहला", "second": "दूसरा", "third": "तीसरा", "fourth": "चौथा",
        "paid": "जमा", "pending": "बाकी", "balance": "बकाया", "deadline": "अंतिम तारीख", "date": "तारीख",
        "last": "आखिरी", "student": "छात्र", "college": "कॉलेज", "payment": "भुगतान", "receipt": "रसीद",
        "scholarship": "छात्रवृत्ति", "refund": "रिफंड", "late": "विलंब", "fine": "जुर्माना", "kitna": "कितना",
        "kitne": "कितने", "kitni": "कितनी", "baki": "बाकी", "baaki": "बाकी", "jama": "जमा", "mera": "मेरा",
        "mere": "मेरे", "bacche": "बच्चे", "bachche": "बच्चे", "child": "बच्चा", "my": "मेरा", "hai": "है",
        "hain": "हैं", "batao": "बताओ", "kya": "क्या", "kab": "कब", "kaun": "कौन", "kaunsi": "कौन सी",
        "when": "कब", "how": "कैसे", "much": "कितना", "what": "क्या", "paid_amount": "जमा राशि",
    },
    "ta": {
        "fee": "கட்டணம்", "fees": "கட்டணம்", "tuition": "டியூஷன்", "total": "மொத்தம்", "motham": "மொத்தம்",
        "hostel": "விடுதி", "exam": "தேர்வு", "examination": "தேர்வு", "transport": "போக்குவரத்து", "bus": "பேருந்து",
        "library": "நூலகம்", "semester": "செமஸ்டர்", "year": "ஆண்டு", "first": "முதல்", "second": "இரண்டாம்",
        "third": "மூன்றாம்", "fourth": "நான்காம்", "paid": "செலுத்தப்பட்டது", "pending": "நிலுவை", "balance": "மீதம்",
        "deadline": "கடைசி தேதி", "date": "தேதி", "last": "கடைசி", "student": "மாணவர்", "college": "கல்லூரி",
        "payment": "செலுத்துதல்", "receipt": "ரசீது", "scholarship": "உதவித்தொகை", "refund": "திரும்பப் பெறுதல்",
        "late": "தாமதம்", "fine": "அபராதம்", "evlo": "எவ்வளவு", "evvalavu": "எவ்வளவு", "kattanam": "கட்டணம்",
        "seluthi": "செலுத்திய", "seluthiyathu": "செலுத்தியது", "baaki": "நிலுவை", "irukku": "உள்ளது",
        "sollunga": "சொல்லுங்கள்", "sollu": "சொல்", "en": "என்", "kulantha": "குழந்தை", "child": "குழந்தை",
        "my": "என்", "when": "எப்போது", "how": "எப்படி", "much": "எவ்வளவு", "what": "என்ன",
        "paid_amount": "செலுத்திய தொகை",
    },
}

_WORD_RE = re.compile(r"[A-Za-z]+")


def transliterate_roman_to_native(text: str, language: str) -> dict[str, Any]:
    """Best-effort word-level transliteration of romanized fee terms."""
    lang = (language or "en").lower()
    if lang == "mixed":
        lang = "te"  # caller should pass base_language; default to Telugu lexicon
    lexicon = _ENGLISH_TO_NATIVE.get(lang)
    if not lexicon:
        return {"original": text, "text": text, "transliterated": 0, "untouched": [], "method": "unsupported_language"}

    stats = {"transliterated": 0, "untouched": []}

    def _replace(match: re.Match[str]) -> str:
        word = match.group(0)
        mapped = lexicon.get(word.lower())
        if mapped:
            stats["transliterated"] += 1
            return mapped
        stats["untouched"].append(word)
        return word

    converted = _WORD_RE.sub(_replace, text or "")
    return {
        "original": text,
        "text": converted,
        "transliterated": stats["transliterated"],
        "untouched": stats["untouched"],
        "method": "curated_fee_domain_lexicon",
        "note": "Lexicon-based: words outside the fee-domain vocabulary are left unchanged.",
    }


def transliterate(text: str, target_language: str = "en") -> dict[str, Any]:
    """Unified helper: to 'en' = romanize; to te/hi/ta = lexicon transliteration."""
    if target_language in ("en", None, ""):
        return romanize(text)
    return transliterate_roman_to_native(text, target_language)


__all__ = ["romanize", "transliterate_roman_to_native", "transliterate"]
