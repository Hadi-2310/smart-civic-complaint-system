"""Language detection and open-source translation for civic complaints."""
import re
from functools import lru_cache
from typing import Tuple

try:
    from langdetect import detect
except Exception:  # pragma: no cover
    detect = None

try:
    from deep_translator import GoogleTranslator, MyMemoryTranslator
except Exception:  # pragma: no cover
    GoogleTranslator = None
    MyMemoryTranslator = None

MALAYALAM_RE = re.compile(r"[\u0D00-\u0D7F]")

# Phrase-first + inflected root glossary so offline fallback preserves true civic meaning
MALAYALAM_PHRASE_FALLBACK = [
    ("ഓട അടഞ്ഞിരിക്കുകയാണ്", "stormwater drain is blocked"),
    ("ഓട അടഞ്ഞിരിക്കുന്നു", "stormwater drain is blocked"),
    ("ഓട അടഞ്ഞു", "stormwater drain blocked"),
    ("വെള്ളം കെട്ടി നിൽക്കുന്നു", "waterlogging stagnant"),
    ("വെള്ളം കെട്ടിനിൽക്കുന്നു", "waterlogging stagnant"),
    ("വെള്ളം കെട്ടിക്കിടക്കുന്നു", "waterlogging stagnant"),
    ("വെള്ളം കെട്ടി", "waterlogging"),
    ("വെള്ളക്കെട്ട്", "waterlogging"),
    ("കുടിവെള്ള പൈപ്പ്", "drinking water pipe"),
    ("കുടിവെള്ളം", "drinking water"),
    ("വൈദ്യുതി ലൈൻ", "electricity live wire"),
    ("അഴുക്കുചാൽ", "sewage drain"),
    ("മാൻഹോൾ", "manhole"),
    ("ട്രാൻസ്ഫോർമർ", "transformer"),
    ("തെരുവുവിളക്ക്", "streetlight"),
    ("ചപ്പുചവറുകൾ", "garbage waste"),
    ("മാലിന്യം", "garbage waste"),
    ("റോഡിലൂടെ", "on road"),
    ("റോഡിൽ", "on road"),
    ("റോഡിന്റെ", "road"),
    ("റോഡിലെ", "road"),
    ("റോഡ്", "road"),
    ("പെയ്യുമ്പോൾ", "rains"),
    ("പെയ്യുന്നു", "raining"),
    ("മഴ", "rain"),
    ("കുഴി", "pothole"),
    ("തകർന്നു", "damaged"),
    ("അപകടം", "accident"),
    ("സ്കൂൾ", "school"),
    ("സ്കൂളിന്", "school"),
    ("ആശുപത്രി", "hospital"),
    ("പൈപ്പ്", "pipe"),
    ("പൊട്ടി", "burst"),
    ("വെള്ളം", "water"),
    ("വൈദ്യുതി", "electricity"),
    ("കറന്റ്", "electricity"),
    ("വയർ", "wire"),
    ("ഓടയിൽ", "in stormwater drain"),
    ("ഓട", "stormwater drain"),
    ("അടഞ്ഞിരിക്കുകയാണ്", "is blocked"),
    ("അടഞ്ഞിരിക്കുന്നു", "is blocked"),
    ("അടഞ്ഞു", "blocked"),
    ("നിറഞ്ഞു", "overflowing"),
    ("മരം", "tree"),
    ("വീണു", "fallen"),
]

# High-precision Malayalam civic phrases that online translators frequently mistranslate
# (e.g., MyMemory translates "ഓട" [drain] as "door").
MALAYALAM_DIRECT_MATCH = (
    ("ഓട അടഞ്ഞിരിക്കുകയാണ്", "The stormwater drain is blocked."),
    ("ഓട അടഞ്ഞിരിക്കുന്നു", "The stormwater drain is blocked."),
    ("ഓട അടഞ്ഞു", "The stormwater drain is blocked."),
)

LANGUAGE_NAMES = {
    "en": "English",
    "ml": "Malayalam",
    "hi": "Hindi",
    "ta": "Tamil",
}


def detect_language(text: str) -> str:
    """Detect input language code, prioritizing Malayalam Unicode range."""
    if not text or not text.strip():
        return "en"
    if MALAYALAM_RE.search(text):
        return "ml"
    if detect is not None:
        try:
            code = detect(text)
            if code in ("en", "ml", "hi", "ta"):
                return code
        except Exception:
            pass
    return "en"


def _glossary_fallback(text: str) -> str:
    translated = text
    for ml_phrase, en_phrase in MALAYALAM_PHRASE_FALLBACK:
        translated = translated.replace(ml_phrase, f" {en_phrase} ")
    cleaned = re.sub(r"[\u0D00-\u0D7F]+", " ", translated)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if cleaned else text


@lru_cache(maxsize=512)
def _cached_translate(text: str, lang_code: str) -> Tuple[str, bool]:
    """Cached online translation with direct civic pre-checks, MyMemory primary, and Google secondary."""
    if lang_code == "ml":
        for ml_phrase, en_exact in MALAYALAM_DIRECT_MATCH:
            if text.strip().rstrip(".!") == ml_phrase:
                return en_exact, True

    if lang_code == "ml" and MyMemoryTranslator is not None:
        try:
            res = MyMemoryTranslator(source="ml-IN", target="en-IN").translate(text)
            if res and res.strip() and not MALAYALAM_RE.search(res):
                return res.strip(), True
        except Exception:
            pass

    if GoogleTranslator is not None:
        try:
            res = GoogleTranslator(source="auto", target="en").translate(text)
            if res and res.strip():
                return res.strip(), True
        except Exception:
            pass

    return _glossary_fallback(text), True


def translate_to_english(text: str) -> Tuple[str, str, bool]:
    """
    Detect language and translate non-English complaint text to English.
    Returns (translated_text, language_name, was_translated).
    """
    cleaned = (text or "").strip()
    lang_code = detect_language(cleaned)
    lang_name = LANGUAGE_NAMES.get(lang_code, lang_code)

    if lang_code == "en" or not cleaned:
        return cleaned, "English", False

    translated_text, was_translated = _cached_translate(cleaned, lang_code)
    return translated_text, lang_name, was_translated
