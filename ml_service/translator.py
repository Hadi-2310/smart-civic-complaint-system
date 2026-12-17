"""Language detection and open-source translation for civic complaints."""
import re
from typing import Tuple

try:
    from langdetect import detect
except Exception:  # pragma: no cover
    detect = None

try:
    from deep_translator import GoogleTranslator
except Exception:  # pragma: no cover
    GoogleTranslator = None

MALAYALAM_RE = re.compile(r"[\u0D00-\u0D7F]")

MALAYALAM_FALLBACK_GLOSSARY = {
    "കുഴി": "pothole",
    "റോഡ്": "road",
    "തകർന്നു": "damaged",
    "അപകടം": "accident",
    "സ്കൂൾ": "school",
    "ആശുപത്രി": "hospital",
    "വെള്ളം": "water",
    "പൈപ്പ്": "pipe",
    "പൊട്ടി": "burst",
    "കുടിവെള്ളം": "drinking water",
    "മാലിന്യം": "garbage",
    "ചപ്പുചവറുകൾ": "waste garbage",
    "വൈദ്യുതി": "electricity",
    "കറന്റ്": "power electricity",
    "ട്രാൻസ്ഫോർമർ": "transformer",
    "വയർ": "live wire",
    "തെരുവുവിളക്ക്": "streetlight",
    "ഓട": "drain",
    "അഴുക്കുചാൽ": "sewage drain",
    "നിറഞ്ഞു": "overflowing",
    "മാൻഹോൾ": "manhole",
    "മരം": "tree",
    "വീണു": "fallen",
    "വെള്ളക്കെട്ട്": "waterlogging",
}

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
    for ml_word, en_word in MALAYALAM_FALLBACK_GLOSSARY.items():
        translated = translated.replace(ml_word, f" {en_word} ")
    cleaned = re.sub(r"[\u0D00-\u0D7F]+", " ", translated)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if cleaned else text


def translate_to_english(text: str) -> Tuple[str, str, bool]:
    """
    Detect language and translate non-English complaint text to English.
    Returns (translated_text, language_name, was_translated).
    """
    lang_code = detect_language(text)
    lang_name = LANGUAGE_NAMES.get(lang_code, lang_code)

    if lang_code == "en":
        return text.strip(), "English", False

    if GoogleTranslator is not None:
        try:
            translated = GoogleTranslator(source="auto", target="en").translate(text)
            if translated and translated.strip():
                return translated.strip(), lang_name, True
        except Exception:
            pass

    fallback = _glossary_fallback(text)
    return fallback, lang_name, True
