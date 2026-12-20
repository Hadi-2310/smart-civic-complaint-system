"""HTTP client for the isolated Python ML intelligence microservice (Phase 2.1)."""
import os
import re
from typing import Dict

import requests

ML_SERVICE_URL = os.environ.get("ML_SERVICE_URL", "http://localhost:5001").rstrip("/")

FALLBACK_KEYWORDS = {
    "ELB": ("wire", "electric", "electricity", "transformer", "power", "outage", "streetlight", "voltage", "pole"),
    "WSB": ("water", "pipe", "pipeline", "tap", "drinking", "valve", "tank", "pump"),
    "SWA": ("sewage", "sewer", "drain", "drainage", "manhole", "sludge", "gutter", "septic"),
    "GMC": ("garbage", "waste", "trash", "dustbin", "dump", "litter", "carcass", "plastic"),
    "PWD": ("pothole", "road", "asphalt", "footpath", "bridge", "culvert", "highway", "sinkhole"),
}

DEPT_NAMES = {
    "PWD": "Roads (PWD)",
    "WSB": "Water Supply Board",
    "GMC": "Garbage (Municipal Corporation)",
    "ELB": "Electricity Board",
    "SWA": "Sewage Authority",
}


def _fallback_classify(text: str, threshold: float) -> Dict:
    lowered = text.lower()
    best_code = "PWD"
    best_hits = 0
    for code, kws in FALLBACK_KEYWORDS.items():
        hits = sum(1 for kw in kws if kw in lowered)
        if hits > best_hits:
            best_hits = hits
            best_code = code
    confidence = 0.72 if best_hits >= 2 else (0.58 if best_hits == 1 else 0.45)
    needs_review = best_hits == 0 or confidence < (0.5 + threshold * 0.25)
    return {
        "department_code": best_code,
        "department_name": DEPT_NAMES[best_code],
        "confidence": confidence,
        "margin": round(best_hits * 0.3, 4),
        "needs_review": needs_review,
        "language_detected": "Malayalam" if re.search(r"[\u0D00-\u0D7F]", text) else "English",
        "was_translated": bool(re.search(r"[\u0D00-\u0D7F]", text)),
        "translated_text": text,
        "preprocessed_text": "",
        "inference_ms": 1.0,
        "fallback_used": True,
    }


def classify_complaint(text: str, confidence_threshold: float = 0.25, clarification: str = "") -> Dict:
    """Call isolated ML service /classify endpoint; fall back gracefully if unavailable."""
    combined = f"{text}. {clarification}".strip() if clarification else text
    try:
        resp = requests.post(
            f"{ML_SERVICE_URL}/classify",
            json={
                "text": text,
                "clarification": clarification,
                "confidence_threshold": confidence_threshold,
            },
            timeout=15,
        )
        if resp.status_code == 200:
            return resp.json()
    except requests.RequestException:
        pass
    return _fallback_classify(combined, confidence_threshold)


def get_ml_metrics() -> Dict:
    """Fetch classifier evaluation metrics from the isolated ML service."""
    try:
        resp = requests.get(f"{ML_SERVICE_URL}/metrics", timeout=5)
        if resp.status_code == 200:
            return resp.json()
    except requests.RequestException:
        pass
    return {"error": "ML metrics unavailable (start ml_service on port 5001)"}


def transcribe_audio(audio_bytes: bytes, filename: str, language: str = "auto") -> tuple[Dict, int]:
    """Forward WAV audio to isolated ML service /transcribe endpoint."""
    try:
        resp = requests.post(
            f"{ML_SERVICE_URL}/transcribe",
            files={"audio": (filename or "recording.wav", audio_bytes, "audio/wav")},
            data={"language": language},
            timeout=15,
        )
        try:
            return resp.json(), resp.status_code
        except ValueError:
            return {"error": "Invalid response from transcription service"}, 502
    except requests.RequestException:
        return {"error": "ML transcription service is unavailable (ensure ml_service is running on port 5001)"}, 503


def find_text_duplicates(query: str, candidates: list, threshold: float = 0.55) -> list:
    """Call isolated ML service /similarity endpoint; fall back to Jaccard token overlap."""
    if not candidates:
        return []
    try:
        resp = requests.post(
            f"{ML_SERVICE_URL}/similarity",
            json={"query": query, "candidates": candidates, "threshold": threshold},
            timeout=10,
        )
        if resp.status_code == 200:
            return resp.json().get("matches", [])
    except requests.RequestException:
        pass

    q_tokens = set(re.findall(r"[a-z0-9]+", query.lower()))
    matches = []
    for cand in candidates:
        c_tokens = set(re.findall(r"[a-z0-9]+", str(cand.get("text") or "").lower()))
        if not q_tokens or not c_tokens:
            continue
        jaccard = len(q_tokens & c_tokens) / len(q_tokens | c_tokens)
        if jaccard >= threshold * 0.7:
            matches.append({"id": cand["id"], "ticket_no": cand.get("ticket_no"), "similarity": round(jaccard, 4)})
    return matches
