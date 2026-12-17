"""Isolated Intelligence Layer: Flask ML Microservice (Phase 2.1: Preprocessing & Classification)."""
import json
import os
import time
from typing import Any, Dict

import joblib
import numpy as np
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
    pred_idx = int(np.argmax(decision_scores))
    dept_code = classes[pred_idx]
    margin = compute_confidence_margin(decision_scores)

    confidence_norm = float(1.0 / (1.0 + np.exp(-margin)))
    needs_review = bool(margin < threshold or len(cleaned_tokens_text.split()) < 2)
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
            "language_detected": language_detected,
            "was_translated": was_translated,
            "translated_text": translated_text,
            "preprocessed_text": cleaned_tokens_text,
            "inference_ms": round(inference_ms, 2),
            "translation_ms": round(translation_ms, 2),
            "scores": scores_map,
        }
    )


if __name__ == "__main__":
    load_model()
    port = int(os.environ.get("ML_PORT", "5001"))
    app.run(host="0.0.0.0", port=port, debug=False)
