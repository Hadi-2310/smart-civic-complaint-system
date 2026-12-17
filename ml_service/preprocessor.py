"""NLTK-based NLP preprocessing pipeline: tokenize, stopword removal, lemmatization."""
import re
from typing import List

import nltk
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer
from nltk.tokenize import word_tokenize

_NLTK_READY = False

BASIC_STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "this", "that", "these", "those",
    "it", "its", "there", "here", "very", "please", "kindly", "sir", "madam",
}


def ensure_nltk_data() -> None:
    """Download required NLTK corpora quietly if missing."""
    global _NLTK_READY
    if _NLTK_READY:
        return
    resources = [
        ("tokenizers/punkt", "punkt"),
        ("tokenizers/punkt_tab", "punkt_tab"),
        ("corpora/stopwords", "stopwords"),
        ("corpora/wordnet", "wordnet"),
        ("corpora/omw-1.4", "omw-1.4"),
    ]
    for path, pkg in resources:
        try:
            nltk.data.find(path)
        except LookupError:
            try:
                nltk.download(pkg, quiet=True)
            except Exception:
                pass
    _NLTK_READY = True


def _get_stopwords() -> set:
    ensure_nltk_data()
    try:
        return set(stopwords.words("english")) | {"please", "kindly", "sir", "madam"}
    except Exception:
        return BASIC_STOPWORDS


def _tokenize(text: str) -> List[str]:
    ensure_nltk_data()
    try:
        return word_tokenize(text)
    except Exception:
        return re.findall(r"[a-z0-9]+", text.lower())


def preprocess_text(text: str) -> str:
    """
    Strip HTML/markup, lowercase, tokenize, remove stopwords, and lemmatize tokens.
    """
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", cleaned).lower()
    stop_words = _get_stopwords()
    tokens = _tokenize(cleaned)

    lemmatizer = WordNetLemmatizer()
    lemmas: List[str] = []
    for tok in tokens:
        if len(tok) <= 1 or tok in stop_words or tok.isdigit():
            continue
        try:
            lemma = lemmatizer.lemmatize(tok)
        except Exception:
            lemma = tok
        lemmas.append(lemma)

    return " ".join(lemmas)
