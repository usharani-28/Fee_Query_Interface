"""Language detection for native-script and romanized code-mixed queries.

Approach (honest, transparent, dependency-free):
1. Unicode script analysis separates native-script text (Telugu, Devanagari/Hindi,
   Tamil, Latin/English).
2. For Latin-script text we use curated romanized lexicon hits to recognise
   Telugu-English ("CSE fee entha?"), Hindi-English ("total fees kitna hai?")
   and Tamil-English ("tuition fee evlo?") code-mixing.
3. Exclusive English vocabulary and script ratios estimate confidence.

Limitations: romanized detection is lexicon-based. Rare transliterations or
spellings outside the lexicon are treated as English. Native-script detection
is Unicode-based and reliable.
"""
from __future__ import annotations

import re
from typing import Any

from multilingual.language_mapper import (
    SCRIPT_RANGES, SCRIPT_TO_LANGUAGE, get_language_info, get_response_language_name,
    normalize_language_code, script_of_char,
)

# Words/phrases commonly used in romanized Telugu fee queries.
ROMANIZED_LEXICON: dict[str, set[str]] = {
    "te": {
        "entha", "enta", "enthaa", "cheppu", "cheppandi", "cheppagalaru", "cheppu", "cheyyi", "cheyandi",
        "baki", "baaki", "baakī", "migilindi", "migili", "unnayi", "unnai", "undi", "unna", "unnaru",
        "naku", "naa", "na", "pampandi", "kalupu", "kattali", "kattaru", "kattaledu", "kattanu", "kattina",
        "eppudu", "eppati", "eppatiki", "varaku", "ela", "emiti", "enti", "emi", "evaru", "telusu", "kavali",
        "vachindi", "paadanu", "paडानु", "chala", "koncham", "kuda", "kooda", "ledu", "ledhu", "avunu",
        "kaadu", "kadu", "chestunnanu", "chestunna", "ippudu", "ippati", "vari", "ki", "ku", "lo", "lone",
        "meeru", "nuvvu", "nenu", "memu", "mana", "ma", "mee", "vidi", "vidu", "ame", "aame", "pillalu",
        "pilladu", "abbayi", "ammayi", "koduku", "kuthuru", "bava", "gurinchi", "gurinchi", "sambandhinchi",
        "chupinchu", "chupandi", "cheppu", "cheppava", "cheppandi", "ayyindi", "ayipoyindi", "padindi",
        "paduthundi", "kattavalasi", "kattavalsi", "kattavalasinadi", "mottam", "motham", "fee", "fees",
        "hostel", "bus", "exam", "semester", "first", "second", "third", "fourth", "year", "total",
        # added after held-out evaluation v1: ability/method/refund words
        "tho", "cheyyocha", "cheyyavacha", "cheyyochha", "kattocha", "kattavacha", "kattochha", "thirigi",
        "isthara", "istharu", "ivvaru", "istaru", "roju", "rojuki", "ekkada", "arhatha", "cheyyali",
        "avutundi", "untundi", "vastundi", "evvali", "ivvali", "kattalante", "kattadaniki",
    },
    "hi": {
        "kitna", "kitne", "kitni", "kitana", "hai", "hain", "baki", "baaki", "bakaya", "jama", "jamaa",
        "hua", "hui", "hue", "kya", "kyu", "kyon", "kaise", "kab", "tak", "aakhri", "akhri", "aakhiri",
        "tareekh", "tarikh", "batao", "bataiye", "bataye", "batado", "mera", "mere", "meri", "bacche",
        "bachche", "bachcha", "baccha", "beta", "beti", "ka", "ki", "ke", "kul", "chuka", "chuki", "chuke",
        "diya", "di", "bhugtan", "bhar", "bharna", "bhara", "gaya", "gayi", "gaye", "ho", "raha", "rahi",
        "chhath", "chhoot", "scholarship", "hostel", "pariksha", "exam", "shulk", "fees", "fee", "total",
        "kitab", "canteen", "varsh", "saal", "mahina", "kis", "kisne", "kaun", "kaunsa", "konsa", "kaunsi",
        "kitna", "zyada", "kam", "abhi", "ab", "jaldi", "baad", "pehle", "liye", "dena", "deni", "hoga",
        "hogi", "honge", "milta", "milte", "milta", "padhai", "college", "student", "chhatra", "chhatravritti",
        "sakte", "sakta", "sakti", "karna", "karni", "karein", "roz", "rozana", "prati", "chahiye", "wapas",
        "wapsi", "milega", "milegi", "kidhar", "kahan", "lagega", "lagegi", "lagta", "padega",
    },
    "ta": {
        "evlo", "evvalavu", "evlavu", "evvalo", "ethana", "ethanai", "evthanai", "kattanam", "kattanai",
        "katnam", "seluthi", "seluthiyathu", "seluthiyadhu", "seluthanum", "selutha", "seluthiyullathu",
        "vendum", "venum", "irukku", "iruku", "irukkum", "ulladhu", "ulathu", "ullathu", "baaki", "bakki",
        "meedhi", "meethi", "eppo", "eppothu", "eppodhu", "mudhal", "mudhala", "thethi", "thigathi",
        "thikathi", "sollunga", "sollu", "solli", "enna", "edhu", "ethu", "evaru", "yaar", "unga", "ungal",
        "ungaluku", "enakku", "enaku", "pillai", "kulantha", "kulandhai", "payyan", "magal", "padicha",
        "padichu", "kattiyathu", "kattiyadhu", "vaangi", "vaangiyathu", "vaangala", "illai", "illa", "illanga",
        "aama", "amaam", "seri", "sari", "ippo", "ippothu", "inniki", "naalai", "varaikkum", "varai", "kooda",
        "konjam", "romba", "migavum", "total", "motham", "moththam", "fee", "fees", "hostel", "bus", "exam",
        "semester", "first", "second", "third", "fourth", "year", "college", "student", "department",
        "thirumba", "thirumbi", "kidaikuma", "kidaikum", "kidaikkuma", "mudiyuma", "mudiyum", "panna",
        "pannalama", "kattalama", "selutthalama", "naal", "naalukku", "thamadham", "thamadha", "enga",
        "thaguthi", "tharuvanga", "tharuvaangala", "venuma", "aagum", "aaguma",
    },
}

# Very common English fee-domain words (used to measure code-mixing & English confidence).
ENGLISH_COMMON_WORDS: set[str] = {
    "a", "an", "the", "is", "are", "am", "was", "were", "be", "been", "being", "do", "does", "did",
    "what", "which", "who", "whom", "whose", "when", "where", "why", "how", "much", "many", "my", "our",
    "your", "his", "her", "their", "its", "this", "that", "these", "those", "i", "we", "you", "he", "she",
    "they", "me", "us", "him", "them", "of", "for", "to", "from", "in", "on", "at", "by", "with", "about",
    "and", "or", "but", "if", "then", "than", "so", "can", "could", "should", "would", "will", "shall",
    "may", "might", "must", "have", "has", "had", "not", "no", "yes", "please", "tell", "give", "show",
    "need", "want", "know", "details", "detail", "fee", "fees", "tuition", "examination", "exam", "hostel",
    "transport", "bus", "library", "lab", "admission", "total", "paid", "pay", "payment", "payments",
    "pending", "outstanding", "balance", "due", "dues", "amount", "deadline", "last", "date", "dates",
    "receipt", "receipts", "history", "status", "structure", "college", "student", "students", "roll",
    "number", "department", "semester", "year", "academic", "first", "second", "third", "fourth", "final",
    "scholarship", "refund", "late", "fine", "fine", "installment", "installments", "policy", "rules",
    "guidelines", "fee", "child", "children", "son", "daughter", "parent", "parents", "course", "program",
    "cse", "ece", "eee", "mech", "civil", "it", "mba", "bba", "btech", "mtech", "ug", "pg", "sem", "rs",
    "inr", "rupees", "lakh", "thousand", "when", "which", "there", "here", "now", "today", "tomorrow",
    "this", "current", "currently", "session", "term", "mess", "caution", "deposit", "development",
}

_WORD_RE = re.compile(r"[A-Za-z]+", re.UNICODE)
_NON_LATIN_LETTER_RE = re.compile(
    r"[\u0900-\u097F\u0B80-\u0BFF\u0C00-\u0C7F\u0980-\u09FF\u0C80-\u0CFF\u0D00-\u0D7F]"
)


def script_profile(text: str) -> dict[str, Any]:
    """Count letters per script and normalise to ratios over letter characters."""
    counts: dict[str, int] = {"latin": 0, "telugu": 0, "devanagari": 0, "tamil": 0, "other": 0}
    for ch in text:
        if ch.isdigit() or ch.isspace():
            continue
        script = script_of_char(ch)
        if script == "other":
            # Punctuation / symbols are ignored for language ratios.
            continue
        if script in SCRIPT_RANGES or script == "latin":
            # Restrict Latin to actual letters (avoid counting punctuation like '₹' or '।').
            if script == "latin" and not ch.isalpha():
                continue
            counts[script] = counts.get(script, 0) + 1
    total = sum(counts.values())
    ratios = {k: (round(v / total, 4) if total else 0.0) for k, v in counts.items()}
    return {"counts": counts, "ratios": ratios, "total_letters": total}


def _lexicon_hits(words: list[str]) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {"te": [], "hi": [], "ta": []}
    for word in words:
        for lang, lexicon in ROMANIZED_LEXICON.items():
            if word in lexicon:
                hits[lang].append(word)
    return hits


def _remove_duplicates(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for v in values:
        if v not in seen:
            seen.add(v)
            out.append(v)
    return out


def detect_language(text: str) -> dict[str, Any]:
    """Detect language / code-mixing of a query.

    Returns a dictionary with:
      language: 'en' | 'te' | 'hi' | 'ta' | 'mixed'
      base_language: primary language used for response templates ('en' always for English)
      is_code_mixed: bool
      is_romanized: bool (native language written in Latin script)
      confidence: 0..1
      script_ratios, mixed_languages, romanized_hits, reasoning
    """
    raw = (text or "").strip()
    if not raw:
        return _result("en", "en", False, False, 0.0, "Empty query.", {}, [], {}, "empty query")

    profile = script_profile(raw)
    counts = profile["counts"]
    ratios = profile["ratios"]

    native_counts = {k: counts[k] for k in ("telugu", "devanagari", "tamil") if counts[k] > 0}
    latin_words = [w.lower() for w in _WORD_RE.findall(raw)]
    # Exclude romanized words that are also common English words ("fee", "total", ...)
    # from language-specific hits only when they are not in that lexicon; lexicons
    # intentionally omit ambiguous pure-English words except where needed.
    hits = _lexicon_hits(latin_words)
    # "total", "fee", "fees", "hostel", "bus", "exam", "semester", "year", "first".. appear in
    # multiple lexicons; treat them as English evidence, not as a language signal.
    shared_english = {"fee", "fees", "total", "hostel", "bus", "exam", "semester", "first", "second", "third", "fourth", "year", "college", "student", "department", "scholarship"}
    for lang in hits:
        hits[lang] = [w for w in hits[lang] if w not in shared_english]
    english_words = [w for w in latin_words if w in ENGLISH_COMMON_WORDS]

    # --- Case 1: native script(s) present -------------------------------------
    if native_counts:
        native_sorted = sorted(native_counts.items(), key=lambda kv: kv[1], reverse=True)
        dominant_script, dominant_count = native_sorted[0]
        dominant_lang = SCRIPT_TO_LANGUAGE[dominant_script]
        native_letter_total = sum(native_counts.values())
        latin_letters = counts["latin"]
        total_letters = profile["total_letters"] or 1
        latin_ratio = latin_letters / total_letters

        # Other native scripts inside the query (e.g. Telugu + Devanagari).
        other_native_hits = [SCRIPT_TO_LANGUAGE[s] for s, c in native_sorted[1:] if c / native_letter_total >= 0.12]
        # Latin words of a *different* romanized language inside native-script text.
        other_romanized = [lang for lang, words in hits.items() if lang != dominant_lang and len(words) >= 1]
        mixed_languages = [dominant_lang]
        if latin_letters > 0 and (english_words or latin_letters >= 2):
            mixed_languages.append("en")
        mixed_languages.extend(other_native_hits)

        # Pure native sentence (no Latin letters) -> single language.
        is_mixed = bool(latin_letters > 0 and (english_words or other_romanized or other_native_hits))
        # Very short English fragments like "CSE" inside a native sentence still count as mixing.
        if latin_letters > 0 and not is_mixed and latin_ratio >= 0.10:
            is_mixed = True
        if other_native_hits or other_romanized:
            is_mixed = True

        if is_mixed:
            confidence = min(0.97, 0.70 + 0.25 * (max(ratios.values()) if ratios else 0.5))
            label = f"{get_language_info(dominant_lang)['name']}-English" if "en" in mixed_languages else "Mixed"
            return _result(
                "mixed", dominant_lang, True, False, round(confidence, 2),
                f"Detected {dominant_script} script with Latin-script words; treated as code-mixed.",
                ratios, _dedupe(mixed_languages), hits, f"native {dominant_script} dominant + Latin mixing",
                label=label, script_profile=profile,
            )
        confidence = min(0.99, 0.80 + 0.19 * (dominant_count / max(1, native_letter_total)) * 0.5 + 0.1)
        return _result(
            dominant_lang, dominant_lang, False, False, round(min(confidence, 0.99), 2),
            f"Single native script detected: {dominant_script}.",
            ratios, [dominant_lang], hits, f"native {dominant_script} only", script_profile=profile,
        )

    # --- Case 2: Latin script only (English or romanized Indian language) -----
    if not latin_words:
        return _result("en", "en", False, False, 0.3, "No alphabetic words found; defaulted to English.", ratios, ["en"], hits, "no words")

    scores = {lang: sum(1 + 0.35 * (len(w) - 3) for w in words) for lang, words in hits.items() if words}
    if scores:
        base_lang = max(scores.items(), key=lambda kv: kv[1])[0]
        base_hits = _unique(hits[base_lang])
        other_lang_hits = [lang for lang, words in hits.items() if lang != base_lang and words]
        english_ratio = len(english_words) / max(1, len(latin_words))
        # Is the sentence mainly English with only a stray look-alike word?
        non_english_evidence = scores[base_lang]
        english_evidence = len(english_words) + len(latin_words) * 0.35
        if english_ratio >= 0.75 and non_english_evidence < 1.5 and not other_lang_hits:
            is_mixed = False
            base_lang_effective = "en"
            base_hits = []
        else:
            base_lang_effective = base_lang

        if base_lang_effective == "en":
            confidence = round(min(0.95, 0.55 + 0.4 * english_ratio), 2)
            return _result(
                "en", "en", False, False, confidence,
                "Latin script with predominantly English vocabulary and no strong romanized-language signal.",
                ratios, ["en"], hits, "English vocabulary", script_profile=profile,
            )

        is_mixed = bool(english_words) or bool(other_lang_hits)
        # Pure romanized sentence with no English words -> base language, romanized.
        if is_mixed:
            mixed_langs = [base_lang_effective]
            if english_words:
                mixed_langs.append("en")
            mixed_langs.extend(other_lang_hits)
            confidence = min(0.95, 0.55 + 0.12 * len(base_hits) + 0.08 * len(other_lang_hits))
            base_name = get_language_info(base_lang_effective)["name"]
            return _result(
                "mixed", base_lang_effective, True, True, round(confidence, 2),
                f"Romanized {base_name} words mixed with English vocabulary.",
                ratios, _dedupe(mixed_langs), hits,
                f"romanized {base_lang_effective} hits: {', '.join(base_hits[:6])}",
                label=f"{base_name}-English (romanized)", script_profile=profile,
            )
        confidence = min(0.9, 0.5 + 0.1 * len(base_hits))
        return _result(
            base_lang_effective, base_lang_effective, False, True, round(confidence, 2),
            "Romanized words detected in Latin script.",
            ratios, [base_lang_effective], hits, f"romanized {base_lang_effective} hits: {', '.join(base_hits[:6])}",
            label=f"{get_language_info(base_lang_effective)['name']} (romanized)", script_profile=profile,
        )

    # Latin script, no romanized signal: English (confidence grows with known words).
    english_ratio = len(english_words) / max(1, len(latin_words))
    confidence = round(min(0.95, 0.45 + 0.5 * english_ratio), 2)
    return _result(
        "en", "en", False, False, confidence,
        "Latin script with no Telugu/Hindi/Tamil romanized lexicon hits.",
        ratios, ["en"], hits, "default English", script_profile=profile,
    )


def _dedupe(values: list[str]) -> list[str]:
    out: list[str] = []
    for v in values:
        if v not in out:
            out.append(v)
    return out


def _unique(values: list[str]) -> list[str]:
    return _dedupe(values)


def _result(language: str, base_language: str, is_code_mixed: bool, is_romanized: bool,
            confidence: float, reasoning: str, ratios: dict, mixed_languages: list[str],
            hits: dict, evidence: str, label: str | None = None, script_profile: dict | None = None) -> dict[str, Any]:
    info = get_language_info(base_language if language == "mixed" else language)
    if label is None:
        if language == "mixed":
            label = f"{get_language_info(base_language)['name']}-English"
        elif is_romanized:
            label = f"{info['name']} (romanized)"
        else:
            label = info["name"]
    return {
        "language": language,
        "base_language": base_language,
        "language_code": language,
        "label": label,
        "name": info["name"],
        "native_name": info["native_name"],
        "script": "Latin" if is_romanized else info["script"],
        "is_code_mixed": bool(is_code_mixed),
        "is_romanized": bool(is_romanized),
        "confidence": round(float(confidence), 2),
        "response_language_name": get_response_language_name(language, base_language),
        "script_ratios": {k: v for k, v in (ratios or {}).items() if v > 0},
        "mixed_languages": mixed_languages,
        "romanized_hits": {k: v for k, v in (hits or {}).items() if v},
        "reasoning": reasoning,
        "evidence": evidence,
        "script_profile": script_profile or {},
    }


__all__ = ["detect_language", "script_profile", "ROMANIZED_LEXICON", "ENGLISH_COMMON_WORDS"]
