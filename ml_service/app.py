"""Isolated Intelligence Layer: Flask ML Microservice (Phase 2.1: Preprocessing & Classification)."""
import io
import json
import os
import time
from typing import Any, Dict, Optional, Tuple

import joblib
import numpy as np
import speech_recognition as sr
from flask import Flask, jsonify, request
from flask_cors import CORS

from preprocessor import preprocess_text
from train_model import METRICS_PATH, MODEL_PATH, compute_confidence_margin, train_and_evaluate
from translator import translate_to_english

app = Flask(__name__)
CORS(app)

DEFAULT_CONFIDENCE_THRESHOLD = float(os.environ.get("CONFIDENCE_THRESHOLD", "0.25"))

_MODEL_PAYLOAD: Dict[str, Any] = {}


def load_model() -> Dict[str, Any]:
    """Load trained Linear SVM artifact, training it automatically if missing."""
    global _MODEL_PAYLOAD
    if not _MODEL_PAYLOAD:
        if not MODEL_PATH.exists():
            train_and_evaluate()
        _MODEL_PAYLOAD = joblib.load(MODEL_PATH)
    return _MODEL_PAYLOAD


@app.route("/health", methods=["GET"])
def health():
    payload = load_model()
    return jsonify(
        {
            "status": "ok",
            "service": "ml-intelligence-layer",
            "phase": "2.1",
            "classes": payload["classes"],
        }
    )


@app.route("/metrics", methods=["GET"])
def metrics():
    load_model()
    if METRICS_PATH.exists():
        return jsonify(json.loads(METRICS_PATH.read_text(encoding="utf-8")))
    return jsonify({"error": "Metrics file not found"}), 404


@app.route("/classify", methods=["POST"])
def classify():
    """
    Translate (if non-English), preprocess (NLTK), vectorize (TF-IDF),
    and classify with cost-sensitive Linear SVM.
    """
    data = request.get_json(silent=True) or {}
    raw_text = (data.get("text") or "").strip()
    if not raw_text:
        return jsonify({"error": "Complaint text is required"}), 400

    threshold = float(data.get("confidence_threshold", DEFAULT_CONFIDENCE_THRESHOLD))
    payload = load_model()
    pipeline = payload["pipeline"]
    departments = payload["departments"]
    classes = payload["classes"]

    t_trans_start = time.perf_counter()
    translated_text, language_detected, was_translated = translate_to_english(raw_text)
    translation_ms = (time.perf_counter() - t_trans_start) * 1000.0

    t_inf_start = time.perf_counter()
    cleaned_tokens_text = preprocess_text(translated_text)
    decision_scores = pipeline.decision_function([translated_text])[0]
    ranked_indices = np.argsort(decision_scores)[::-1]
    pred_idx = int(ranked_indices[0])
    second_idx = int(ranked_indices[1]) if len(ranked_indices) > 1 else pred_idx
    dept_code = classes[pred_idx]
    second_code = classes[second_idx]
    top1_score = float(decision_scores[pred_idx])
    margin = compute_confidence_margin(decision_scores)

    confidence_norm = float(1.0 / (1.0 + np.exp(-margin)))
    too_short = len(cleaned_tokens_text.split()) < 2
    low_margin = margin < threshold
    out_of_margin = top1_score < 0.0
    needs_review = bool(low_margin or too_short or out_of_margin)

    candidates = [
        {
            "department_code": classes[int(idx)],
            "department_name": departments.get(classes[int(idx)], classes[int(idx)]),
            "score": round(float(decision_scores[int(idx)]), 4),
        }
        for idx in ranked_indices[:2]
    ]

    clarification_prompt = None
    clarification_options = []
    lowered_en = translated_text.lower()
    if needs_review and ("rain" in lowered_en or "water" in lowered_en) and "road" in lowered_en:
        clarification_prompt = (
            "Rainwater on a road can be a Roads (PWD) surface issue or a blocked drain (Sewage Authority). "
            "Please clarify the root cause or submit for manual review:"
        )
        clarification_options = [
            {"label": "Damaged road / potholes (PWD)", "append": "due to uneven damaged road and potholes"},
            {"label": "Blocked roadside drain (SWA)", "append": "because the roadside stormwater drain is blocked"},
        ]

    if too_short:
        review_reason = "Insufficient descriptive keywords after preprocessing"
    elif low_margin:
        review_reason = (
            f"Ambiguous between {departments.get(dept_code, dept_code)} and "
            f"{departments.get(second_code, second_code)} (margin {margin:.3f} < {threshold})"
        )
    elif out_of_margin:
        review_reason = "Low decision certainty — needs clarification or manual review"
    else:
        review_reason = None

    inference_ms = (time.perf_counter() - t_inf_start) * 1000.0

    scores_map = {
        cls: round(float(score), 4)
        for cls, score in zip(classes, decision_scores)
    }

    return jsonify(
        {
            "department_code": dept_code,
            "department_name": departments.get(dept_code, dept_code),
            "confidence": round(confidence_norm, 3),
            "margin": round(margin, 4),
            "needs_review": needs_review,
            "review_reason": review_reason,
            "candidates": candidates,
            "clarification_prompt": clarification_prompt,
            "clarification_options": clarification_options,
            "language_detected": language_detected,
            "was_translated": was_translated,
            "translated_text": translated_text,
            "preprocessed_text": cleaned_tokens_text,
            "inference_ms": round(inference_ms, 2),
            "translation_ms": round(translation_ms, 2),
            "scores": scores_map,
        }
    )


def _recognize_lang(recognizer: sr.Recognizer, audio_data: sr.AudioData, lang: str) -> Tuple[Optional[str], float]:
    """Run speech recognition for a single BCP-47 language code, returning (transcript, confidence)."""
    try:
        raw = recognizer.recognize_google(audio_data, language=lang, show_all=True)
        if isinstance(raw, dict) and raw.get("alternative"):
            best = raw["alternative"][0]
            transcript = (best.get("transcript") or "").strip()
            conf = float(best.get("confidence", 0.75))
            if transcript:
                return transcript, conf
    except sr.UnknownValueError:
        return None, 0.0
    except sr.RequestError as exc:
        raise RuntimeError(f"Speech service error: {exc}") from exc
    return None, 0.0


@app.route("/transcribe", methods=["POST"])
def transcribe():
    """Transcribe uploaded WAV audio in Malayalam, English, or auto-detect mode."""
    audio_file = request.files.get("audio")
    if not audio_file:
        return jsonify({"error": "Audio WAV file is required"}), 400

    lang_mode = (request.form.get("language") or "auto").strip()
    audio_bytes = audio_file.read()
    if len(audio_bytes) < 44:
        return jsonify({"error": "Recorded audio is empty"}), 400

    recognizer = sr.Recognizer()
    try:
        with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
            audio_data = recognizer.record(source)
    except Exception:
        return jsonify({"error": "Invalid WAV audio format"}), 400

    try:
        if lang_mode == "auto":
            ml_text, ml_conf = _recognize_lang(recognizer, audio_data, "ml-IN")
            en_text, en_conf = _recognize_lang(recognizer, audio_data, "en-IN")
            if ml_text and (not en_text or ml_conf >= en_conf):
                transcript, detected_lang, conf = ml_text, "Malayalam", ml_conf
            elif en_text:
                transcript, detected_lang, conf = en_text, "English", en_conf
            else:
                return jsonify({"error": "Could not understand speech in Malayalam or English. Please speak clearly and try again."}), 422
        else:
            transcript, conf = _recognize_lang(recognizer, audio_data, lang_mode)
            if not transcript and lang_mode == "en-IN":
                transcript, conf = _recognize_lang(recognizer, audio_data, "en-US")
            if not transcript:
                return jsonify({"error": f"Could not recognize speech for {lang_mode}. Please speak clearly and try again."}), 422
            detected_lang = "Malayalam" if lang_mode.startswith("ml") else "English"
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 503

    translated_text, lang_name, was_translated = translate_to_english(transcript)
    return jsonify(
        {
            "transcript": transcript,
            "language_detected": lang_name if detected_lang == "Malayalam" else detected_lang,
            "was_translated": was_translated,
            "translated_text": translated_text,
            "confidence": round(conf, 3),
        }
    )


if __name__ == "__main__":
    load_model()
    port = int(os.environ.get("ML_PORT", "5001"))
    app.run(host="0.0.0.0", port=port, debug=False)
